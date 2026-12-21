#!/usr/bin/env python3
import argparse
import collections
import hashlib
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

CP37_SIZE = 998_715_392
CP37_SHA = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP38_SIZE = 53_800_960
CP38_SHA = "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd"
CP32_SHA = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
CP38_SCHEMA = "silver-palace-core-sdk-nested-ffield/1"
CP37_SIDECAR_SHA = "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673"
EXPECTED_CP37 = {"sdk_type": 40_639, "sdk_field": 132_274, "sdk_property_ref": 234_149}
EXPECTED_CP38 = {"sdk_nested_ffield": 10_784, "sdk_nested_ffield_relation": 10_784}
EXPECTED_BOOL = 20_576
EXPECTED_NESTED_BOOL = 96
PROPERTY_COLLECTOR = "0x79136B9D0"

def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def sha256_file(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def verify_file(path, expected_size, expected_sha, label):
    require(path.is_file(), f"{label} missing: {path}")
    require(path.stat().st_size == expected_size, f"{label} byte-size mismatch")
    actual = sha256_file(path)
    require(actual == expected_sha, f"{label} SHA-256 mismatch: {actual}")
    return actual

def open_readonly(path):
    require(path.is_file(), f"SQLite database missing: {path}")
    uri = f"file:{quote(str(path.resolve()), safe='/')}?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1, "SQLite query_only was not enabled")
    return db

def as_int(value):
    if value is None:
        return None
    if isinstance(value, bool):
        raise RuntimeError("Boolean unexpectedly used as numeric pointer")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        return int(s, 16) if s.lower().startswith("0x") else int(s, 10)
    raise RuntimeError(f"Unsupported numeric value type: {type(value).__name__}")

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

def target_status(metadata, slot):
    rows = metadata.get("candidate_pointer_targets") or []
    require(isinstance(rows, list), "candidate_pointer_targets is not a list")
    found = [row for row in rows if isinstance(row, dict) and row.get("offset") == slot]
    if not found:
        return "NO_TARGET_ROW"
    if len(found) != 1:
        return f"DUPLICATE_TARGET_ROWS:{len(found)}"
    row = found[0]
    return str(row.get("target_status", row.get("status", "UNKNOWN")))

def qword_bytes(value):
    require(isinstance(value, int) and 0 <= value <= 0xFFFFFFFFFFFFFFFF, "qword outside uint64 range")
    return value.to_bytes(8, "little", signed=False)

def align_up(value, alignment):
    require(isinstance(value, int) and value >= 0, "alignment input must be nonnegative")
    require(alignment > 0 and alignment & (alignment - 1) == 0, "alignment must be a power of two")
    return (value + alignment - 1) & ~(alignment - 1)

def short_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

def verify_manifests(db37, db38):
    m37 = db37.execute(
        "SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count "
        "FROM sdk_manifest WHERE singleton=1"
    ).fetchone()
    require(m37 is not None, "CP37 manifest missing")
    require(tuple(m37) == (CP37_SCHEMA, CP32_SHA, 15_191_073, 234_149),
            f"CP37 manifest mismatch: {tuple(m37)!r}")
    c37 = {table: db37.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in EXPECTED_CP37}
    require(c37 == EXPECTED_CP37, f"CP37 table counts mismatch: {c37!r}")

    m38 = db38.execute(
        "SELECT schema_version,cp32_sha256,cp37_sha256,nested_field_count,nested_relation_count "
        "FROM sdk_nested_manifest WHERE singleton=1"
    ).fetchone()
    require(m38 is not None, "CP38 manifest missing")
    require(tuple(m38) == (CP38_SCHEMA, CP32_SHA, CP37_SIDECAR_SHA, 10_784, 10_784),
            f"CP38 manifest mismatch: {tuple(m38)!r}")
    c38 = {table: db38.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in EXPECTED_CP38}
    require(c38 == EXPECTED_CP38, f"CP38 table counts mismatch: {c38!r}")
    return c37, c38

def audit_bool_payload(db37, db38, report):
    report.extend(["", "BOOLPROPERTY_PLUS_0x70_PAYLOAD_AUDIT"])
    rows = db37.execute(
        "SELECT address,field_name,owner_type_ref,element_size_candidate,offset_internal_candidate,"
        "flags_38_raw_candidate,source_metadata_json "
        "FROM sdk_field WHERE field_class='BoolProperty' ORDER BY address"
    ).fetchall()
    require(len(rows) == EXPECTED_BOOL, f"Canonical BoolProperty count mismatch: {len(rows)}")

    main_qwords = collections.Counter()
    main_bytes = [collections.Counter() for _ in range(8)]
    main_status = collections.Counter()
    main_samples = collections.defaultdict(list)
    null_main = 0
    for row in rows:
        md = json_load(row["source_metadata_json"], f"CP37 BoolProperty {row['address']}")
        value = raw_slot(md, "+0x70")
        main_status[target_status(md, "+0x70")] += 1
        if value is None or value == 0:
            null_main += 1
            continue
        data = qword_bytes(value)
        main_qwords[value] += 1
        for index, byte in enumerate(data):
            main_bytes[index][byte] += 1
        if len(main_samples[value]) < 5:
            main_samples[value].append((row["address"], row["field_name"], row["owner_type_ref"]))

    nested_rows = db38.execute(
        "SELECT address,field_name,owner_parent_field_ref,source_metadata_json "
        "FROM sdk_nested_ffield WHERE field_class='BoolProperty' ORDER BY address"
    ).fetchall()
    require(len(nested_rows) == EXPECTED_NESTED_BOOL,
            f"Nested BoolProperty count mismatch: {len(nested_rows)}")
    nested_qwords = collections.Counter()
    nested_bytes = [collections.Counter() for _ in range(8)]
    nested_samples = collections.defaultdict(list)
    for row in nested_rows:
        md = json_load(row["source_metadata_json"], f"CP38 nested BoolProperty {row['address']}")
        raw_hex = md.get("raw_extension_0x30_to_0x8F_hex")
        require(isinstance(raw_hex, str), f"Nested BoolProperty raw extension missing: {row['address']}")
        raw = bytes.fromhex(raw_hex)
        require(len(raw) == 0x60, f"Nested BoolProperty extension length mismatch: {row['address']}")
        start = 0x70 - 0x30
        data = raw[start:start + 8]
        require(len(data) == 8, "Nested BoolProperty +0x70 qword is incomplete")
        value = int.from_bytes(data, "little")
        nested_qwords[value] += 1
        for index, byte in enumerate(data):
            nested_bytes[index][byte] += 1
        if len(nested_samples[value]) < 5:
            nested_samples[value].append((row["address"], row["field_name"], row["owner_parent_field_ref"]))

    exact_overlap = sum(min(count, nested_qwords.get(value, 0)) for value, count in main_qwords.items())
    nested_values_seen_in_main = sum(1 for value in nested_qwords if value in main_qwords)
    report.extend([
        f"CANONICAL_BOOL_ROWS={len(rows)}",
        f"CANONICAL_BOOL_PLUS_0x70_NULL_OR_ZERO={null_main}",
        f"CANONICAL_BOOL_PLUS_0x70_TARGET_STATUS={dict(main_status)}",
        f"CANONICAL_BOOL_PLUS_0x70_UNIQUE_QWORDS={len(main_qwords)}",
        f"CANONICAL_BOOL_PLUS_0x70_TOP_QWORDS={main_qwords.most_common(24)!r}",
        f"NESTED_BOOL_ROWS={len(nested_rows)}",
        f"NESTED_BOOL_PLUS_0x70_UNIQUE_QWORDS={len(nested_qwords)}",
        f"NESTED_BOOL_PLUS_0x70_QWORDS={dict(nested_qwords)!r}",
        f"EXACT_QWORD_POPULATION_OVERLAP_COUNT={exact_overlap}",
        f"NESTED_UNIQUE_QWORDS_ALSO_IN_CANONICAL={nested_values_seen_in_main}/{len(nested_qwords)}",
        "CANONICAL_BOOL_BYTE_DISTRIBUTIONS (+0x70 through +0x77):"
    ])
    for index, counter in enumerate(main_bytes):
        report.append(f"  +0x{0x70 + index:02X}={dict(counter.most_common())!r}")
    report.append("NESTED_BOOL_BYTE_DISTRIBUTIONS (+0x70 through +0x77):")
    for index, counter in enumerate(nested_bytes):
        report.append(f"  +0x{0x70 + index:02X}={dict(counter.most_common())!r}")
    report.append(f"CANONICAL_BOOL_QWORD_SAMPLES={dict(main_samples)!r}")
    report.append(f"NESTED_BOOL_QWORD_SAMPLES={dict(nested_samples)!r}")
    report.append("BOOL_LAYOUT_SEMANTICS_PROMOTED=NO")

def audit_property_collector(db37, report):
    report.extend(["", "PROPERTYCOLLECTOR_FULL_METADATA_AUDIT"])
    owners = db37.execute(
        "SELECT address,name,object_class,source_category,super_struct_ref,properties_size_candidate,source_metadata_json "
        "FROM sdk_type WHERE name='PropertyCollector' ORDER BY address"
    ).fetchall()
    require(len(owners) == 1, f"PropertyCollector exact-name population changed: {len(owners)}")
    require(owners[0]["address"] == PROPERTY_COLLECTOR, f"PropertyCollector address mismatch: {owners[0]['address']}")
    owner = owners[0]
    owner_ref = owner["address"]
    owner_md = json_load(owner["source_metadata_json"], "PropertyCollector sdk_type metadata")
    report.append(
        "OWNER_ROW=" + short_json({
            "address": owner_ref, "name": owner["name"], "object_class": owner["object_class"],
            "source_category": owner["source_category"], "super_struct_ref": owner["super_struct_ref"],
            "properties_size_candidate": owner["properties_size_candidate"]
        })
    )
    report.append("OWNER_SOURCE_METADATA=" + short_json(owner_md))

    fields = db37.execute(
        "SELECT address,field_name,field_class,owner_type_ref,next_field_ref,element_size_candidate,"
        "value_34_raw,flags_38_raw_candidate,value_40_raw,offset_internal_candidate,source_metadata_json "
        "FROM sdk_field WHERE owner_type_ref=? ORDER BY address",
        (owner_ref,)
    ).fetchall()
    require(len(fields) == 30, f"PropertyCollector field count changed: {len(fields)}")
    field_refs = {row["address"] for row in fields}
    class_counts = collections.Counter(row["field_class"] for row in fields)
    report.extend([
        f"FIELD_COUNT={len(fields)}",
        f"FIELD_CLASS_COUNTS={dict(class_counts)!r}",
        "FIELDS_RAW_METADATA:"
    ])
    for row in fields:
        md = json_load(row["source_metadata_json"], f"PropertyCollector FField {row['address']}")
        ptr_values = md.get("candidate_pointer_values") or {}
        report.append("  FIELD=" + short_json({
            "address": row["address"], "name": row["field_name"], "class": row["field_class"],
            "next": row["next_field_ref"], "element_size_candidate": row["element_size_candidate"],
            "value_34_raw": row["value_34_raw"], "flags_38_raw_candidate": row["flags_38_raw_candidate"],
            "value_40_raw": row["value_40_raw"], "offset_internal_candidate": row["offset_internal_candidate"],
            "candidate_pointer_values": ptr_values,
            "candidate_pointer_targets": md.get("candidate_pointer_targets")
        }))

    refs = db37.execute(
        "SELECT source_field_ref,slot_offset,relation_kind,target_address,target_kind,target_name,target_class,"
        "target_owner_ref,target_owner_relation,target_export_status,validation_status,raw_target_status "
        "FROM sdk_property_ref WHERE source_owner_type_ref=? ORDER BY source_field_ref,slot_offset,relation_kind",
        (owner_ref,)
    ).fetchall()
    require(all(row["source_field_ref"] in field_refs for row in refs),
            "PropertyCollector relation row points outside the 30 canonical fields")
    relation_counts = collections.Counter((row["relation_kind"], row["slot_offset"]) for row in refs)
    report.append(f"PROPERTY_REFERENCE_ROWS={len(refs)}")
    report.append(f"PROPERTY_REFERENCE_COUNTS={dict(relation_counts)!r}")
    for row in refs:
        report.append("  REF=" + short_json(dict(row)))

def audit_struct_alignment(db37, report):
    report.extend(["", "STRUCTPROPERTY_TARGET_SIZE_ALIGNMENT_AUDIT"])
    rows = db37.execute("""
        SELECT f.address AS field_address, f.field_name, f.owner_type_ref,
               f.element_size_candidate, f.offset_internal_candidate,
               p.target_address, p.target_name, p.target_class,
               t.object_class AS target_object_class, t.source_category AS target_source_category,
               t.properties_size_candidate AS target_properties_size
        FROM sdk_property_ref AS p
        JOIN sdk_field AS f ON f.address=p.source_field_ref
        LEFT JOIN sdk_type AS t ON t.address=p.target_address
        WHERE p.relation_kind='REGISTRY_TYPE_REFERENCE'
          AND p.source_field_class='StructProperty'
          AND p.slot_offset='+0x70'
        ORDER BY f.address
    """).fetchall()
    require(len(rows) == 30_440, f"StructProperty target relation count changed: {len(rows)}")

    counts = collections.Counter()
    target_classes = collections.Counter()
    exceptions = []
    for row in rows:
        element_size = row["element_size_candidate"]
        target_size = row["target_properties_size"]
        if row["target_address"] is None or target_size is None or element_size is None:
            counts["MISSING_SIZE_OR_TARGET"] += 1
            exceptions.append(dict(row))
            continue
        rounded = align_up(target_size, 8)
        if element_size == target_size:
            counts["EXACT_TARGET_SIZE"] += 1
        elif element_size == rounded:
            counts["ROUND_UP_TO_8_BYTES"] += 1
            exceptions.append({**dict(row), "rounded_target_size_8": rounded, "delta": element_size - target_size})
        else:
            counts["OTHER_DIFFERENCE"] += 1
            exceptions.append({**dict(row), "rounded_target_size_8": rounded, "delta": element_size - target_size})
        target_classes[(row["target_object_class"], row["target_source_category"])] += 1

    report.extend([
        f"ROWS={len(rows)}",
        f"RELATION_RESULT_COUNTS={dict(counts)!r}",
        f"TARGET_OBJECT_CLASS_COUNTS={dict(target_classes)!r}",
        f"ALL_ROWS_EQUAL_OR_ROUND_UP_TO_8={int(counts['MISSING_SIZE_OR_TARGET']==0 and counts['OTHER_DIFFERENCE']==0)}",
        f"NON_EQUAL_ROWS={len(exceptions)}",
        "NON_EQUAL_OR_MISSING_ROWS:"
    ])
    for row in exceptions:
        report.append("  EXCEPTION=" + short_json(row))
    report.append("ALIGNMENT_RELATION_IS_A_CANDIDATE_NOT_A_PROMOTED_MEMBER_NAME")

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
            "SILVER PALACE FFIELD/FPROPERTY TARGETED PAYLOAD RECONCILIATION — CP48",
            f"RUN_TAG={datetime.now().astimezone().strftime('%Y%m%d_%H%M%S_%z')}",
            "ROADMAP_ITEM=2_FField_FProperty",
            "MODE=OFFLINE_CP37_CP38_SQLITE_RECONCILIATION",
            f"CP37_DB={db37_path} BYTES={CP37_SIZE} SHA256={sha37}",
            f"CP38_DB={db38_path} BYTES={CP38_SIZE} SHA256={sha38}",
            f"CP37_MANIFEST_COUNTS={counts37!r}",
            f"CP38_MANIFEST_COUNTS={counts38!r}",
            "CP32_PROVENANCE=PINNED_BY_CP37_AND_CP38_MANIFESTS",
        ]
        audit_bool_payload(db37, db38, report)
        audit_property_collector(db37, report)
        audit_struct_alignment(db37, report)
        report.extend([
            "",
            "SCOPE",
            "CORE_READS=0",
            "LIVE_PROCESS_ACCESS=NO",
            "IDA_ACCESS=NO",
            "GAME_MEMORY_WRITES=NO",
            "SQLITE_OPEN_MODE=READ_ONLY",
            "SQLITE_QUERY_ONLY=1",
            "SEMANTIC_PROMOTIONS=0",
            "FPropertyLayoutValidated=NO",
            "CP48_STATUS=OFFLINE_TARGETED_RECONCILIATION_COMPLETE",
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
    require(as_int("0xFF010001") == 0xFF010001, "hex integer parse failed")
    require(as_int("255") == 255 and as_int(None) is None, "decimal/null parse failed")
    q = qword_bytes(0xFF010001)
    require(q[:4] == bytes((1, 0, 1, 255)) and q[4:] == bytes(4), "little-endian Bool payload parse failed")
    require(align_up(44, 8) == 48 and align_up(25, 8) == 32 and align_up(48, 8) == 48,
            "8-byte alignment self-test failed")
    require(align_up(113, 8) == 120 and align_up(200, 8) == 200,
            "8-byte alignment boundary self-test failed")
    print("CP48_SELF_TEST=PASS")
    print("CP48_SELF_TEST_CASES=5")

def main():
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        return
    parser = argparse.ArgumentParser(description="Targeted offline BoolProperty, PropertyCollector and StructProperty payload audit")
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
        print(f"CP48_ERROR={type(exc).__name__}: {exc}", file=sys.stderr)
        raise
