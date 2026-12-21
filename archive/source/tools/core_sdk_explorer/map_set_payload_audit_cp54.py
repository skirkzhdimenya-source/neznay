#!/usr/bin/env python3
import argparse
import collections
import hashlib
import json
import sqlite3
from pathlib import Path
from urllib.parse import quote

CP37_SIZE = 998_715_392
CP37_SHA256 = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP38_SIZE = 53_800_960
CP38_SHA256 = "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd"
CP32_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP37_SIDECAR_SHA256 = "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673"
CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
CP38_SCHEMA = "silver-palace-core-sdk-nested-ffield/1"
EXPECTED_CP37 = {"sdk_type": 40_639, "sdk_field": 132_274, "sdk_property_ref": 234_149}
EXPECTED_CP38 = {"sdk_nested_ffield": 10_784, "sdk_nested_ffield_relation": 10_784}
EXPECTED_PARENT_COUNTS = {"MapProperty": 1_690, "SetProperty": 336}
EXPECTED_RELATIONS = {("MapProperty", "+0x70"): 1_690, ("MapProperty", "+0x78"): 1_690, ("SetProperty", "+0x70"): 336}
CHILD_SLOTS = {"MapProperty": ("+0x70", "+0x78"), "SetProperty": ("+0x70",)}
PAYLOAD_SLOTS = {"MapProperty": ("+0x80", "+0x88"), "SetProperty": ("+0x78", "+0x80", "+0x88")}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def as_int(value):
    if value is None:
        return None
    if isinstance(value, bool):
        raise RuntimeError("Boolean encountered where integer expected")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return None
        return int(value, 16) if value.lower().startswith("0x") else int(value, 10)
    raise RuntimeError(f"Unsupported integer type: {type(value).__name__}")


def split_u64(value):
    parsed = as_int(value)
    if parsed is None:
        return None
    require(0 <= parsed <= 0xFFFFFFFFFFFFFFFF, "Raw qword outside uint64 range")
    return parsed & 0xFFFFFFFF, (parsed >> 32) & 0xFFFFFFFF


def parse_json(value, label):
    result = json.loads(value) if isinstance(value, str) else value
    require(isinstance(result, dict), f"{label} must be a JSON object")
    return result


def scalar(metadata, key):
    return as_int((metadata.get("candidate_scalar_values") or {}).get(key))


def raw_qword(metadata, slot, label):
    values = metadata.get("candidate_pointer_values") or {}
    require(slot in values, f"candidate_pointer_values missing {slot} at {label}")
    return as_int(values[slot])


def target_role(metadata, slot, expected_role):
    items = metadata.get("candidate_pointer_targets") or []
    found = [item for item in items if isinstance(item, dict) and item.get("offset") == slot]
    require(len(found) <= 1, f"Duplicate candidate target {slot}")
    return bool(found and expected_role in (found[0].get("roles") or []))


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_file(path, expected_size, expected_hash, label):
    require(path.is_file(), f"{label} SQLite file missing: {path}")
    require(path.stat().st_size == expected_size, f"{label} byte size mismatch: {path.stat().st_size}")
    actual = sha256_file(path)
    require(actual == expected_hash, f"{label} SHA-256 mismatch: {actual}")
    return actual


def open_readonly(path, label):
    uri = f"file:{quote(str(path.resolve()), safe='/')}?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1, f"{label} query_only not enabled")
    return db


def verify_manifests(db37, db38):
    m37 = db37.execute("SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count FROM sdk_manifest WHERE singleton=1").fetchone()
    require(m37 is not None, "CP37 manifest missing")
    require(tuple(m37) == (CP37_SCHEMA, CP32_SHA256, 15_191_073, 234_149), f"CP37 manifest mismatch: {tuple(m37)!r}")
    c37 = {name: db37.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0] for name in EXPECTED_CP37}
    require(c37 == EXPECTED_CP37, f"CP37 counts mismatch: {c37!r}")
    m38 = db38.execute("SELECT schema_version,cp32_sha256,cp37_sha256,nested_field_count,nested_relation_count FROM sdk_nested_manifest WHERE singleton=1").fetchone()
    require(m38 is not None, "CP38 manifest missing")
    require(tuple(m38) == (CP38_SCHEMA, CP32_SHA256, CP37_SIDECAR_SHA256, 10_784, 10_784), f"CP38 manifest mismatch: {tuple(m38)!r}")
    c38 = {name: db38.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0] for name in EXPECTED_CP38}
    require(c38 == EXPECTED_CP38, f"CP38 counts mismatch: {c38!r}")
    return c37, c38


def payload_slots_for(field_class):
    require(field_class in PAYLOAD_SLOTS, f"Unexpected class: {field_class}")
    return PAYLOAD_SLOTS[field_class]


def comparison_targets(parent_size, child_slots):
    child_sizes = [v.get("element_size_candidate") for v in child_slots.values() if v.get("element_size_candidate") is not None]
    result = {"parent_size": parent_size}
    for slot, info in child_slots.items():
        result[f"child_{slot}"] = info.get("element_size_candidate")
    result["children_sum"] = sum(child_sizes) if child_sizes else None
    result["children_max"] = max(child_sizes) if child_sizes else None
    return result


def validate_and_collect(db37, db38):
    fields = db37.execute(
        "SELECT address,field_name,field_class,owner_type_ref,element_size_candidate,source_metadata_json "
        "FROM sdk_field WHERE field_class IN ('MapProperty','SetProperty') ORDER BY address"
    ).fetchall()
    require(len(fields) == sum(EXPECTED_PARENT_COUNTS.values()), f"Map/Set parent count mismatch: {len(fields)}")
    parent_by_addr = {row["address"]: row for row in fields}
    require(len(parent_by_addr) == len(fields), "Duplicate Map/Set parent address")
    parent_counts = collections.Counter(row["field_class"] for row in fields)
    require(dict(parent_counts) == EXPECTED_PARENT_COUNTS, f"Map/Set class counts mismatch: {dict(parent_counts)!r}")

    nested_rows = db38.execute(
        "SELECT address,field_name,field_class,owner_parent_field_ref,next_field_ref,owner_tag,source_metadata_json "
        "FROM sdk_nested_ffield ORDER BY address"
    ).fetchall()
    nested_by_addr = {row["address"]: row for row in nested_rows}
    require(len(nested_by_addr) == len(nested_rows) == EXPECTED_CP38["sdk_nested_ffield"], "CP38 nested row identity mismatch")

    relations = db38.execute(
        "SELECT parent_field_ref,slot_offset,nested_field_ref,parent_field_name,parent_field_class,nested_field_name,nested_field_class,name_rule_expected,name_rule_match,validation_status "
        "FROM sdk_nested_ffield_relation WHERE parent_field_class IN ('MapProperty','SetProperty') "
        "ORDER BY parent_field_ref,slot_offset"
    ).fetchall()
    relation_counts = collections.Counter((row["parent_field_class"], row["slot_offset"]) for row in relations)
    require(dict(relation_counts) == EXPECTED_RELATIONS, f"Map/Set nested relation counts mismatch: {dict(relation_counts)!r}")

    relation_by_parent = collections.defaultdict(dict)
    failures = []
    for rel in relations:
        parent_addr = rel["parent_field_ref"]
        slot = rel["slot_offset"]
        if slot in relation_by_parent[parent_addr]:
            failures.append((parent_addr, slot, "DUPLICATE_RELATION"))
            continue
        relation_by_parent[parent_addr][slot] = rel
        parent = parent_by_addr.get(parent_addr)
        child = nested_by_addr.get(rel["nested_field_ref"])
        if parent is None or child is None:
            failures.append((parent_addr, slot, "PARENT_OR_CHILD_MISSING"))
            continue
        if parent["field_class"] != rel["parent_field_class"] or parent["field_name"] != rel["parent_field_name"]:
            failures.append((parent_addr, slot, "PARENT_IDENTITY_MISMATCH"))
        if child["field_class"] != rel["nested_field_class"] or child["field_name"] != rel["nested_field_name"]:
            failures.append((parent_addr, slot, "CHILD_IDENTITY_MISMATCH"))
        child_addr = as_int(rel["nested_field_ref"])
        parent_md = parse_json(parent["source_metadata_json"], f"Map/Set parent {parent_addr}")
        child_md = parse_json(child["source_metadata_json"], f"nested child {child['address']}")
        raw = raw_qword(parent_md, slot, parent_addr)
        require(raw is not None, f"Nested child slot unexpectedly NULL: {parent_addr} {slot}")
        if raw != child_addr:
            failures.append((parent_addr, slot, "PARENT_RAW_SLOT_MISMATCH"))
        if not target_role(parent_md, slot, "NESTED_FFIELD_REFERENCE_CANDIDATE"):
            failures.append((parent_addr, slot, "PARENT_CANDIDATE_ROLE_MISMATCH"))
        if child["owner_parent_field_ref"] != parent_addr or child["owner_tag"] != 0:
            failures.append((parent_addr, slot, "OWNER_PARENT_OR_TAG_MISMATCH"))
        if child_md.get("owner_parent_field_ref") != parent_addr:
            failures.append((parent_addr, slot, "SAVED_OWNER_PARENT_MISMATCH"))
        if rel["validation_status"] != "FFIELD_SIGNATURE_AND_OWNER_TAG0_PARENT_VERIFIED":
            failures.append((parent_addr, slot, "NESTED_VALIDATION_STATUS_MISMATCH"))

    records = []
    payload_counts = collections.defaultdict(collections.Counter)
    payload_unique = collections.defaultdict(set)
    half_unique = collections.defaultdict(lambda: {"low": set(), "high": set()})
    correlations = collections.defaultdict(collections.Counter)
    qword_tuple_counts = collections.defaultdict(collections.Counter)
    name_rule_counts = collections.Counter()

    for parent in fields:
        addr = parent["address"]
        fc = parent["field_class"]
        expected_slots = set(CHILD_SLOTS[fc])
        actual_relations = relation_by_parent.get(addr, {})
        if set(actual_relations) != expected_slots:
            failures.append((addr, "CHILD_SLOT_SET_MISMATCH", tuple(sorted(actual_relations)), tuple(sorted(expected_slots))))
        parent_md = parse_json(parent["source_metadata_json"], f"parent {addr}")
        parent_size = as_int(parent["element_size_candidate"])
        child_slots = {}
        for slot in CHILD_SLOTS[fc]:
            rel = actual_relations.get(slot)
            if rel is None:
                continue
            child = nested_by_addr.get(rel["nested_field_ref"])
            if child is None:
                continue
            child_md = parse_json(child["source_metadata_json"], f"nested child {child['address']}")
            child_size = scalar(child_md, "+0x30_i32")
            child_slots[slot] = {
                "address": child["address"],
                "field_name": child["field_name"],
                "field_class": child["field_class"],
                "owner_tag": child["owner_tag"],
                "element_size_candidate": child_size,
                "name_rule_expected": bool(rel["name_rule_expected"]),
                "name_rule_match": bool(rel["name_rule_match"]),
            }
            name_rule_counts[(fc, slot, bool(rel["name_rule_match"]))] += 1

        targets = comparison_targets(parent_size, child_slots)
        payload = {}
        tuple_parts = [parent_size]
        for slot in PAYLOAD_SLOTS[fc]:
            raw = raw_qword(parent_md, slot, addr)
            halves = split_u64(raw)
            if halves is None:
                low = high = None
            else:
                low, high = halves
            payload[slot] = {
                "raw_u64": raw,
                "raw_hex": None if raw is None else f"0x{raw:X}",
                "low_u32": low,
                "high_u32": high,
            }
            payload_counts[(fc, slot)]["rows"] += 1
            if raw is None:
                payload_counts[(fc, slot)]["null"] += 1
            else:
                payload_counts[(fc, slot)]["nonzero"] += int(raw != 0)
                payload_counts[(fc, slot)]["zero"] += int(raw == 0)
                payload_unique[(fc, slot)].add(raw)
            half_unique[(fc, slot)]["low"].add(low)
            half_unique[(fc, slot)]["high"].add(high)
            for side, part in (("low", low), ("high", high)):
                if part is None:
                    continue
                for target_name, target in targets.items():
                    if target is not None:
                        correlations[(fc, slot, side, target_name)]["compared"] += 1
                        correlations[(fc, slot, side, target_name)]["equal"] += int(part == target)
            tuple_parts.extend((raw, low, high))
        qword_tuple_counts[fc][tuple(tuple_parts)] += 1
        records.append({
            "parent_address": addr,
            "field_name": parent["field_name"],
            "owner_type_ref": parent["owner_type_ref"],
            "field_class": fc,
            "parent_element_size_candidate": parent_size,
            "children_by_relation_slot": child_slots,
            "payload_raw_qwords_split_u32": payload,
            "numeric_equality_targets_only": targets,
        })

    require(not failures, f"Map/Set relation validation failures: {failures[:10]!r}")
    require(len(records) == sum(EXPECTED_PARENT_COUNTS.values()), "Map/Set per-parent record count mismatch")
    return {
        "fields": fields,
        "relations": relations,
        "records": records,
        "payload_counts": payload_counts,
        "payload_unique": payload_unique,
        "half_unique": half_unique,
        "correlations": correlations,
        "tuple_counts": qword_tuple_counts,
        "name_rule_counts": name_rule_counts,
        "parent_counts": parent_counts,
        "relation_counts": relation_counts,
        "failures": failures,
    }


def format_counter(counter, limit=20):
    return repr(counter.most_common(limit))


def build_report(args, sha37, sha38, manifests, result):
    records = result["records"]
    map_sizes = collections.Counter(r["parent_element_size_candidate"] for r in records if r["field_class"] == "MapProperty")
    set_sizes = collections.Counter(r["parent_element_size_candidate"] for r in records if r["field_class"] == "SetProperty")
    lines = [
        "SILVER PALACE MAP/SET PAYLOAD CORRELATION AUDIT — CP54",
        f"CP54_TAG={args.tag}",
        "ROADMAP_ITEM=2_FField_FProperty",
        "MODE=OFFLINE_CP37_CP38_SQLITE_ONLY",
        f"CP37_SQLITE_BYTES={CP37_SIZE} SHA256={sha37}",
        f"CP38_SQLITE_BYTES={CP38_SIZE} SHA256={sha38}",
        f"CP37_MANIFEST_COUNTS={manifests[0]!r}",
        f"CP38_MANIFEST_COUNTS={manifests[1]!r}",
        "CORE_READS=0", "LIVE_PROCESS_ACCESS=NO", "IDA_ACCESS=NO", "GAME_MEMORY_WRITES=NO", "NEW_CORE_CAPTURE=NO",
        "SEMANTIC_PROMOTIONS=0", "FPropertyLayoutValidated=NO",
        f"MAP_PARENT_ROWS={sum(1 for r in records if r['field_class'] == 'MapProperty')}",
        f"SET_PARENT_ROWS={sum(1 for r in records if r['field_class'] == 'SetProperty')}",
        f"NESTED_RELATION_ROWS={len(result['relations'])}",
        f"MAP_PARENT_ELEMENT_SIZE_PROFILE={dict(sorted(map_sizes.items(), key=lambda kv: (kv[0] is None, kv[0])))}",
        f"SET_PARENT_ELEMENT_SIZE_PROFILE={dict(sorted(set_sizes.items(), key=lambda kv: (kv[0] is None, kv[0])))}",
        f"MAP_SET_RELATION_COUNTS={dict(result['relation_counts'])!r}",
        f"MAP_SET_NAME_RULE_COUNTS={dict(result['name_rule_counts'])!r}",
        "PAYLOAD_QWORD_DISTRIBUTIONS",
    ]
    for key in sorted(result["payload_counts"]):
        counts = result["payload_counts"][key]
        lines.append(
            f"{key[0]} {key[1]} ROWS={counts['rows']} NONZERO={counts['nonzero']} ZERO={counts['zero']} NULL={counts['null']} "
            f"UNIQUE_RAW={len(result['payload_unique'][key])} LOW32_UNIQUE={len(result['half_unique'][key]['low'])} HIGH32_UNIQUE={len(result['half_unique'][key]['high'])}"
        )
        raw_counter = collections.Counter(
            rec["payload_raw_qwords_split_u32"][key[1]]["raw_hex"]
            for rec in records if rec["field_class"] == key[0]
        )
        low_counter = collections.Counter(
            rec["payload_raw_qwords_split_u32"][key[1]]["low_u32"]
            for rec in records if rec["field_class"] == key[0]
        )
        high_counter = collections.Counter(
            rec["payload_raw_qwords_split_u32"][key[1]]["high_u32"]
            for rec in records if rec["field_class"] == key[0]
        )
        lines.append(f"  RAW_QWORD_TOP={format_counter(raw_counter)}")
        lines.append(f"  LOW32_TOP={format_counter(low_counter)}")
        lines.append(f"  HIGH32_TOP={format_counter(high_counter)}")
    lines.extend(["", "RAW_HALF_NUMERIC_EQUALITY_AUDIT", "NOTE=Equality comparisons only; a matching half is not assigned a C++ member name or layout role."])
    for key in sorted(result["correlations"]):
        counts = result["correlations"][key]
        lines.append(f"{key[0]} {key[1]} {key[2].upper()}_HALF vs {key[3]} EQUAL={counts['equal']} / COMPARED={counts['compared']}")
    lines.extend(["", "UNIQUE_RAW_TUPLE_FREQUENCIES"])
    for fc in ("MapProperty", "SetProperty"):
        counter = result["tuple_counts"][fc]
        lines.append(f"{fc} UNIQUE_TUPLES={len(counter)} TOP20={format_counter(counter)}")
    lines.extend(["", "PER_PARENT_ROWS_JSONL"])
    for record in records:
        lines.append(json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    lines.extend([
        "", "CP54_RELATION_VALIDATION_FAILURES=0",
        "CP54_CONSISTENCY_STATUS=PASS",
        "CP54_STATUS=OFFLINE_MAP_SET_PAYLOAD_AUDIT_COMPLETE",
        "FPropertyLayoutValidated=NO",
        "UFUNCTION_STAGE=NOT_STARTED",
    ])
    return "\n".join(lines) + "\n"


def run_self_tests():
    checks = [
        as_int("0x10") == 16,
        as_int("32") == 32,
        as_int(None) is None,
        split_u64("0x2000000010") == (16, 32),
        split_u64("0x2800000024") == (36, 40),
        split_u64("0x800000004") == (4, 8),
        split_u64(None) is None,
        payload_slots_for("MapProperty") == ("+0x80", "+0x88"),
        payload_slots_for("SetProperty") == ("+0x78", "+0x80", "+0x88"),
        comparison_targets(80, {"+0x70": {"element_size_candidate": 4}, "+0x78": {"element_size_candidate": 16}})
        == {"parent_size": 80, "child_+0x70": 4, "child_+0x78": 16, "children_sum": 20, "children_max": 16},
    ]
    require(all(checks), f"Self-test failure indexes: {[i for i, ok in enumerate(checks, 1) if not ok]}")
    return len(checks)


def audit(args):
    p37 = Path(args.cp37_db).expanduser()
    p38 = Path(args.cp38_db).expanduser()
    sha37 = verify_file(p37, CP37_SIZE, CP37_SHA256, "CP37 SQLite")
    sha38 = verify_file(p38, CP38_SIZE, CP38_SHA256, "CP38 SQLite")
    db37 = open_readonly(p37, "CP37")
    db38 = open_readonly(p38, "CP38")
    try:
        manifests = verify_manifests(db37, db38)
        result = validate_and_collect(db37, db38)
        report = build_report(args, sha37, sha38, manifests, result)
        report_path = Path(args.report).expanduser()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(report, encoding="utf-8")
        print("CP54_STATUS=OFFLINE_MAP_SET_PAYLOAD_AUDIT_COMPLETE")
        print(f"MAP_PARENT_ROWS={EXPECTED_PARENT_COUNTS['MapProperty']}")
        print(f"SET_PARENT_ROWS={EXPECTED_PARENT_COUNTS['SetProperty']}")
        print(f"MAP_SET_RELATION_ROWS={len(result['relations'])}")
        print("CP54_RELATION_VALIDATION_FAILURES=0")
        print("CP54_CONSISTENCY_STATUS=PASS")
        print(f"REPORT_PATH={report_path}")
        print(f"REPORT_BYTES={report_path.stat().st_size}")
        print(f"REPORT_SHA256={sha256_file(report_path)}")
        return 0
    finally:
        db37.close()
        db38.close()


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("self-test")
    ap = sub.add_parser("audit")
    ap.add_argument("--cp37-db", default="~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite")
    ap.add_argument("--cp38-db", default="~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite")
    ap.add_argument("--report", required=True)
    ap.add_argument("--tag", required=True)
    args = parser.parse_args()
    if args.command == "self-test":
        count = run_self_tests()
        print(f"CP54_SELF_TEST_CASES={count}")
        print("CP54_SELF_TEST=PASS")
        return 0
    return audit(args)


if __name__ == "__main__":
    raise SystemExit(main())
