#!/usr/bin/env python3
import argparse
import collections
import hashlib
import json
import sqlite3
import sys
from pathlib import Path
from urllib.parse import quote

CP32_SHA = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP37_SHA = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP38_SHA = "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd"
CP37_SIZE = 998715392
CP38_SIZE = 53800960
CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
CP38_SCHEMA = "silver-palace-core-sdk-nested-ffield/1"
CP37_SIDECAR_SHA = "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673"
EXPECTED_CP37 = {"sdk_type": 40639, "sdk_field": 132274, "sdk_property_ref": 234149}
EXPECTED_CP38 = {"sdk_nested_ffield": 10784, "sdk_nested_ffield_relation": 10784}
EXPECTED_BOOL = 20576
EXPECTED_NESTED_BOOL = 96

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def verify_file(path, expected_size, expected_sha, label):
    require(path.is_file(), f"{label} missing: {path}")
    require(path.stat().st_size == expected_size,
            f"{label} size mismatch: {path.stat().st_size} != {expected_size}")
    actual = sha256_file(path)
    require(actual == expected_sha, f"{label} SHA-256 mismatch: {actual}")
    return actual

def open_readonly(path):
    uri = "file:" + quote(str(path.resolve())) + "?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    mode = db.execute("PRAGMA query_only").fetchone()[0]
    require(mode == 1, f"SQLite query_only not enabled: {path}")
    return db

def as_int(value):
    if value is None:
        return None
    if isinstance(value, int):
        return value
    text = str(value).strip()
    if not text:
        return None
    return int(text, 16) if text.lower().startswith("0x") else int(text, 10)

def json_load(value, label):
    try:
        result = json.loads(value)
    except Exception as exc:
        raise RuntimeError(f"Invalid JSON in {label}: {exc}") from exc
    require(isinstance(result, dict), f"{label} is not a JSON object")
    return result

def raw_slot(metadata, slot):
    values = metadata.get("candidate_pointer_values")
    require(isinstance(values, dict), f"candidate_pointer_values missing at {metadata.get('address')}")
    return as_int(values.get(slot))

def qword_bytes(value):
    require(isinstance(value, int) and 0 <= value <= 0xFFFFFFFFFFFFFFFF, "qword outside uint64 range")
    return value.to_bytes(8, "little", signed=False)

def power_of_two(value):
    return isinstance(value, int) and value > 0 and (value & (value - 1)) == 0

def descriptor_valid(data):
    require(len(data) >= 4, "descriptor must contain at least four bytes")
    size, byte_offset, byte_mask, field_mask = data[:4]
    return size == 1 and byte_offset == 0 and power_of_two(byte_mask) and field_mask in (0xFF, byte_mask)

def align_up(value, alignment=8):
    require(isinstance(value, int) and value >= 0, "alignment input must be nonnegative")
    require(power_of_two(alignment), "alignment must be a positive power of two")
    return (value + alignment - 1) & ~(alignment - 1)

def verify_manifests(db37, db38):
    m37 = db37.execute(
        "SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count "
        "FROM sdk_manifest WHERE singleton=1"
    ).fetchone()
    require(m37 is not None, "CP37 manifest missing")
    require(tuple(m37) == (CP37_SCHEMA, CP32_SHA, 15191073, 234149),
            f"CP37 manifest mismatch: {tuple(m37)!r}")
    c37 = {table: db37.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in EXPECTED_CP37}
    require(c37 == EXPECTED_CP37, f"CP37 table counts mismatch: {c37!r}")
    m38 = db38.execute(
        "SELECT schema_version,cp32_sha256,cp37_sha256,nested_field_count,nested_relation_count "
        "FROM sdk_nested_manifest WHERE singleton=1"
    ).fetchone()
    require(m38 is not None, "CP38 manifest missing")
    require(tuple(m38) == (CP38_SCHEMA, CP32_SHA, CP37_SIDECAR_SHA, 10784, 10784),
            f"CP38 manifest mismatch: {tuple(m38)!r}")
    c38 = {table: db38.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in EXPECTED_CP38}
    require(c38 == EXPECTED_CP38, f"CP38 table counts mismatch: {c38!r}")
    return c37, c38

def audit_bool_groups(db37, db38, report):
    report.extend(["", "BOOLPROPERTY_OWNER_OFFSET_MASK_GROUP_AUDIT"])
    rows = db37.execute(
        "SELECT address,field_name,owner_type_ref,element_size_candidate,offset_internal_candidate,source_metadata_json "
        "FROM sdk_field WHERE field_class='BoolProperty' ORDER BY address"
    ).fetchall()
    require(len(rows) == EXPECTED_BOOL, f"Canonical BoolProperty count mismatch: {len(rows)}")
    combos = collections.Counter()
    groups = collections.defaultdict(list)
    malformed = []
    for row in rows:
        md = json_load(row["source_metadata_json"], f"BoolProperty {row['address']}")
        value = raw_slot(md, "+0x70")
        require(value is not None, f"BoolProperty +0x70 missing: {row['address']}")
        data = qword_bytes(value)
        descriptor = tuple(data[:4])
        combos[descriptor] += 1
        owner = row["owner_type_ref"]
        offset = row["offset_internal_candidate"]
        if owner is None or offset is None:
            malformed.append((row["address"], owner, offset, descriptor))
        else:
            groups[(owner, int(offset))].append({
                "address": row["address"],
                "name": row["field_name"],
                "size": row["element_size_candidate"],
                "descriptor": descriptor
            })
    valid_count = sum(count for descriptor, count in combos.items() if descriptor_valid(bytes(descriptor)))
    report.extend([
        f"CANONICAL_BOOL_ROWS={len(rows)}",
        f"DESCRIPTOR_COMBINATIONS={dict(combos)!r}",
        f"DESCRIPTOR_VALID_ROWS={valid_count}",
        f"DESCRIPTOR_INVALID_ROWS={len(rows)-valid_count}",
        f"OWNER_OFFSET_GROUPS={len(groups)}",
        f"OWNER_OFFSET_GROUPS_MULTI_FIELD={sum(1 for values in groups.values() if len(values)>1)}",
        f"BOOL_ROWS_WITH_MISSING_OWNER_OR_OFFSET={len(malformed)}"
    ])
    group_counts = collections.Counter()
    overlap_pairs = []
    multi_samples = []
    for (owner, offset), values in groups.items():
        if len(values) < 2:
            continue
        masks = [item["descriptor"][2] for item in values]
        pairs = []
        for i in range(len(masks)):
            for j in range(i + 1, len(masks)):
                if masks[i] & masks[j]:
                    pairs.append((i, j, masks[i], masks[j]))
        distinct = len(set(masks)) == len(masks)
        disjoint = len(pairs) == 0
        group_counts["MULTI_FIELD_GROUPS"] += 1
        group_counts["PAIRWISE_DISJOINT_GROUPS"] += int(disjoint)
        group_counts["DUPLICATE_MASK_GROUPS"] += int(not distinct)
        group_counts["GROUPS_WITH_MASK_OVERLAP"] += int(bool(pairs))
        group_counts["OVERLAPPING_MASK_PAIRS"] += len(pairs)
        if pairs:
            overlap_pairs.extend([(owner, offset, values[i]["address"], values[j]["address"], a, b)
                                  for i, j, a, b in pairs[:20]])
        if len(multi_samples) < 60:
            multi_samples.append({
                "owner": owner,
                "offset": offset,
                "field_count": len(values),
                "masks": masks,
                "field_masks": [item["descriptor"][3] for item in values],
                "pairwise_disjoint": disjoint,
                "fields": values[:12]
            })
    report.append(f"GROUP_MASK_RESULTS={dict(group_counts)!r}")
    report.append(f"GROUP_MASK_OVERLAP_SAMPLES={multi_samples!r}")
    report.append(f"GROUP_MASK_OVERLAP_PAIR_SAMPLES={overlap_pairs[:100]!r}")

    nested_rows = db38.execute(
        "SELECT address,field_name,owner_parent_field_ref,source_metadata_json "
        "FROM sdk_nested_ffield WHERE field_class='BoolProperty' ORDER BY address"
    ).fetchall()
    require(len(nested_rows) == EXPECTED_NESTED_BOOL,
            f"Nested BoolProperty count mismatch: {len(nested_rows)}")
    nested = collections.Counter()
    for row in nested_rows:
        md = json_load(row["source_metadata_json"], f"nested BoolProperty {row['address']}")
        raw_hex = md.get("raw_extension_0x30_to_0x8F_hex")
        require(isinstance(raw_hex, str), f"nested extension missing: {row['address']}")
        raw = bytes.fromhex(raw_hex)
        require(len(raw) == 0x60, f"nested extension size mismatch: {row['address']}")
        nested[tuple(raw[0x70-0x30:0x74-0x30])] += 1
    report.extend([
        f"NESTED_BOOL_ROWS={len(nested_rows)}",
        f"NESTED_BOOL_DESCRIPTOR_COMBINATIONS={dict(nested)!r}",
        f"NESTED_BOOL_ALL_DESCRIPTORS_VALID={int(all(descriptor_valid(bytes((*d,0,0,0,0))) for d in nested))}"
    ])

def audit_struct_target_extents(db37, report):
    report.extend(["", "STRUCTPROPERTY_TARGET_CHILD_EXTENT_AUDIT"])
    targets = db37.execute("""
        SELECT DISTINCT t.address,t.name,t.object_class,t.source_category,t.super_struct_ref,
               t.properties_size_candidate,t.source_metadata_json
        FROM sdk_property_ref AS p
        JOIN sdk_type AS t ON t.address=p.target_address
        WHERE p.relation_kind='REGISTRY_TYPE_REFERENCE'
          AND p.source_field_class='StructProperty'
          AND p.slot_offset='+0x70'
          AND p.target_address IN (
              SELECT p2.target_address
              FROM sdk_property_ref AS p2
              JOIN sdk_field AS f2 ON f2.address=p2.source_field_ref
              JOIN sdk_type AS t2 ON t2.address=p2.target_address
              WHERE p2.relation_kind='REGISTRY_TYPE_REFERENCE'
                AND p2.source_field_class='StructProperty'
                AND p2.slot_offset='+0x70'
                AND f2.element_size_candidate != t2.properties_size_candidate
          )
        ORDER BY t.address
    """).fetchall()
    require(len(targets) > 0, "No non-equal StructProperty target types found")
    report.append(f"UNIQUE_NON_EQUAL_TARGET_TYPES={len(targets)}")
    for target in targets:
        target_ref = target["address"]
        size = target["properties_size_candidate"]
        fields = db37.execute(
            "SELECT address,field_name,field_class,offset_internal_candidate,element_size_candidate "
            "FROM sdk_field WHERE owner_type_ref=? ORDER BY address",
            (target_ref,)
        ).fetchall()
        counts = collections.Counter(row["field_class"] for row in fields)
        valid = []
        missing = 0
        for row in fields:
            offset = row["offset_internal_candidate"]
            elem = row["element_size_candidate"]
            if offset is None or elem is None:
                missing += 1
            else:
                valid.append((int(offset) + int(elem), row))
        max_end = max((item[0] for item in valid), default=None)
        max_rows = [
            {"address": row["address"], "name": row["field_name"], "class": row["field_class"],
             "offset": row["offset_internal_candidate"], "element_size": row["element_size_candidate"],
             "end": end}
            for end, row in valid if end == max_end
        ]
        references = db37.execute(
            "SELECT f.element_size_candidate,f.address,f.field_name,f.owner_type_ref "
            "FROM sdk_property_ref AS p JOIN sdk_field AS f ON f.address=p.source_field_ref "
            "WHERE p.target_address=? AND p.relation_kind='REGISTRY_TYPE_REFERENCE' "
            "AND p.source_field_class='StructProperty' AND p.slot_offset='+0x70' "
            "ORDER BY f.address",
            (target_ref,)
        ).fetchall()
        ref_sizes = collections.Counter(row["element_size_candidate"] for row in references)
        rounded = align_up(int(size), 8) if size is not None else None
        metadata = json_load(target["source_metadata_json"], f"target type {target_ref}")
        outer = metadata.get("outer")
        detail = {
            "target": target_ref,
            "name": target["name"],
            "object_class": target["object_class"],
            "source_category": target["source_category"],
            "super_struct_ref": target["super_struct_ref"],
            "outer": outer,
            "properties_size_candidate": size,
            "properties_size_rounded_8": rounded,
            "child_field_count": len(fields),
            "child_field_class_counts": dict(counts),
            "child_fields_missing_offset_or_size": missing,
            "child_fields_with_extent": len(valid),
            "max_child_field_end": max_end,
            "max_end_minus_properties_size": (max_end - int(size)) if max_end is not None and size is not None else None,
            "max_end_fields": max_rows,
            "structproperty_reference_count": len(references),
            "referencing_element_size_candidates": dict(ref_sizes)
        }
        report.append("TARGET_EXTENT=" + json.dumps(detail, ensure_ascii=False, sort_keys=True, separators=(",", ":")))

def run(args):
    db37_path = Path(args.cp37_db).expanduser()
    db38_path = Path(args.cp38_db).expanduser()
    sha37 = verify_file(db37_path, CP37_SIZE, CP37_SHA, "CP37 SQLite")
    sha38 = verify_file(db38_path, CP38_SIZE, CP38_SHA, "CP38 SQLite")
    db37 = open_readonly(db37_path)
    db38 = open_readonly(db38_path)
    try:
        counts37, counts38 = verify_manifests(db37, db38)
        report = [
            "SILVER PALACE FFIELD/FPROPERTY BOOL MASK + STRUCT EXTENT AUDIT — CP49",
            f"CP49_MODE=OFFLINE_CP37_CP38_SQLITE_RECONCILIATION",
            f"ROADMAP_ITEM=2_FField_FProperty",
            f"CP37_DB={db37_path} BYTES={CP37_SIZE} SHA256={sha37}",
            f"CP38_DB={db38_path} BYTES={CP38_SIZE} SHA256={sha38}",
            f"CP37_MANIFEST_COUNTS={counts37!r}",
            f"CP38_MANIFEST_COUNTS={counts38!r}",
            "CP32_PROVENANCE=PINNED_BY_CP37_AND_CP38_MANIFESTS"
        ]
        audit_bool_groups(db37, db38, report)
        audit_struct_target_extents(db37, report)
        report.extend([
            "",
            "PROPERTYCOLLECTOR_STATUS=UNRESOLVED_FROM_CP48; RETAIN_ALL_30_FIELDS",
            "CORE_READS=0",
            "LIVE_PROCESS_ACCESS=NO",
            "IDA_ACCESS=NO",
            "GAME_MEMORY_WRITES=NO",
            "SQLITE_OPEN_MODE=READ_ONLY",
            "SQLITE_QUERY_ONLY=1",
            "SEMANTIC_PROMOTIONS=0",
            "FPropertyLayoutValidated=NO",
            "CP49_STATUS=OFFLINE_TARGETED_AUDIT_COMPLETE"
        ])
        out = Path(args.report).expanduser()
        require(not out.exists(), f"Refusing to overwrite report: {out}")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(report) + "\n", encoding="utf-8")
        print("\n".join(report))
        print(f"REPORT_PATH={out}")
        print(f"REPORT_BYTES={out.stat().st_size}")
        print(f"REPORT_SHA256={sha256_file(out)}")
    finally:
        db37.close()
        db38.close()

def self_test():
    require(qword_bytes(0xFF010001) == bytes((1,0,1,255,0,0,0,0)), "little-endian qword decode failed")
    require(descriptor_valid(bytes((1,0,1,255))), "four-byte Bool descriptor failed")
    require(descriptor_valid(bytes((1,0,1,255,0,0,0,0))), "full-byte Bool descriptor failed")
    require(descriptor_valid(bytes((1,0,128,128,0,0,0,0))), "bit-mask Bool descriptor failed")
    require(not descriptor_valid(bytes((1,1,1,1,0,0,0,0))), "nonzero byte offset should not pass this descriptor test")
    require(align_up(44,8)==48 and align_up(200,8)==200, "alignment test failed")
    require((1 & 2)==0 and (1 & 1)!=0, "bit-mask overlap test failed")
    print("CP49_SELF_TEST=PASS")
    print("CP49_SELF_TEST_CASES=7")

def main():
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        return
    parser = argparse.ArgumentParser(description="Offline BoolProperty owner/offset grouping and StructProperty target extent audit")
    sub = parser.add_subparsers(dest="command", required=True)
    audit = sub.add_parser("audit")
    audit.add_argument("--cp37-db", default=str(Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"))
    audit.add_argument("--cp38-db", default=str(Path.home() / "SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite"))
    audit.add_argument("--report", required=True)
    args = parser.parse_args()
    if args.command == "audit":
        run(args)

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"CP49_ERROR={type(exc).__name__}: {exc}", file=sys.stderr)
        raise
