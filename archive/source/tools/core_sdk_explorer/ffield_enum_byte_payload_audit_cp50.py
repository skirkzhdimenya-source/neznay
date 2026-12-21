#!/usr/bin/env python3
import argparse
import collections
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

CP37_SIZE = 998_715_392
CP37_SQLITE_SHA256 = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP37_SIDECAR_SHA256 = "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673"
CP38_SIZE = 53_800_960
CP38_SHA = "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd"
CP32_SHA = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP32_BYTES = 15_191_073
CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
CP38_SCHEMA = "silver-palace-core-sdk-nested-ffield/1"
EXPECTED_TYPES, EXPECTED_FIELDS, EXPECTED_REFS = 40_639, 132_274, 234_149
EXPECTED_NESTED, EXPECTED_NESTED_REFS = 10_784, 10_784
EXPECTED_ENUM_FIELDS, EXPECTED_BYTE_FIELDS = 4_858, 2_068
EXPECTED_BYTE_ENUM_REFS, EXPECTED_BYTE_ENUM_NULLS = 1_614, 454
NUMERIC_FIELD_CLASSES = {
    "ByteProperty", "Int8Property", "Int16Property", "IntProperty", "Int64Property",
    "UInt16Property", "UInt32Property", "UInt64Property", "FloatProperty", "DoubleProperty"
}

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def require_manifest_value(row, key, expected, label):
    actual = row[key]
    require(actual == expected, f"{label}: {actual!r}")
    return actual

def sha256_file(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def verify_file(path, size, digest, label):
    require(path.is_file(), f"{label} missing: {path}")
    require(path.stat().st_size == size, f"{label} byte-size mismatch")
    actual = sha256_file(path)
    require(actual == digest, f"{label} SHA-256 mismatch: {actual}")
    return actual

def open_readonly(path):
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1, "SQLite query_only is not enabled")
    return db

def parse_address(value):
    if value is None:
        return None
    if isinstance(value, int):
        return value or None
    require(isinstance(value, str), f"Invalid address type: {type(value).__name__}")
    value = value.strip()
    if not value:
        return None
    try:
        result = int(value, 0)
    except ValueError:
        result = int(value, 10)
    return result or None

def parse_offset(value):
    require(isinstance(value, str) and value.startswith("+0x"), f"Invalid slot offset: {value!r}")
    return int(value[3:], 16)

def load_json(value, label):
    result = json.loads(value)
    require(isinstance(result, dict), f"{label} is not a JSON object")
    return result

def get_slot(metadata, offset, key):
    rows = metadata.get(key)
    if not isinstance(rows, list):
        return None
    for item in rows:
        if isinstance(item, dict):
            try:
                if parse_offset(item.get("offset")) == offset:
                    return item
            except Exception:
                pass
    return None

def target_identity(pointer, raw_target, fields, nested, types):
    if pointer is not None and pointer in fields:
        row = fields[pointer]
        return ("CANONICAL_FFIELD", row["field_class"], row["field_name"])
    if pointer is not None and pointer in nested:
        row = nested[pointer]
        return ("NESTED_FFIELD", row["field_class"], row["field_name"])
    if pointer is not None and pointer in types:
        row = types[pointer]
        return ("REFLECTION_TYPE", row["object_class"], row["name"])
    raw = raw_target if isinstance(raw_target, dict) else {}
    cls = raw.get("field_class") or raw.get("object_class") or raw.get("class_name")
    name = raw.get("name") or raw.get("field_name")
    if cls:
        return ("RAW_CANDIDATE_METADATA", cls, name)
    return ("UNRESOLVED_ADDRESS" if pointer is not None else "NULL", None, None)

def summarize(rows, offset, metadata_key, fields, nested, types):
    statuses = collections.Counter()
    identities = collections.Counter()
    classes = collections.Counter()
    sizes_by_class = collections.defaultdict(collections.Counter)
    unresolved, samples = collections.Counter(), []
    nonnull = nulls = missing = 0
    for row in rows:
        meta = load_json(row["source_metadata_json"], f"metadata {row['address']}")
        slot = get_slot(meta, offset, metadata_key)
        if slot is None:
            missing += 1
            continue
        if metadata_key == "candidate_pointer_targets":
            ptr = parse_address(slot.get("pointer"))
            status, raw = slot.get("target_status") or "NO_TARGET_STATUS", slot.get("target")
        else:
            ptr = parse_address(slot.get("address"))
            status, raw = slot.get("status") or "NO_STATUS", slot.get("uobject")
        statuses[status] += 1
        if ptr is None:
            nulls += 1
        else:
            nonnull += 1
        kind, cls, name = target_identity(ptr, raw, fields, nested, types)
        identities[kind] += 1
        if cls:
            classes[cls] += 1
            if row["field_class"] == "EnumProperty" and row.get("element_size_candidate") is not None:
                sizes_by_class[cls][str(row["element_size_candidate"])] += 1
        if kind == "UNRESOLVED_ADDRESS" and ptr is not None:
            unresolved[f"0x{ptr:X}"] += 1
        if len(samples) < 20 and (ptr is not None or status != "NULL"):
            samples.append({
                "source": row["address"], "name": row["field_name"], "class": row["field_class"],
                "slot": f"+0x{offset:X}", "pointer": f"0x{ptr:X}" if ptr is not None else None,
                "raw_status": status, "identity_kind": kind, "target_class": cls, "target_name": name,
            })
    return {
        "rows": len(rows), "nonnull": nonnull, "null": nulls, "missing_slot": missing,
        "raw_status_counts": dict(sorted(statuses.items())),
        "identity_kind_counts": dict(sorted(identities.items())),
        "target_class_counts": dict(sorted(classes.items())),
        "enum_element_size_by_target_class": {
            k: dict(sorted(v.items())) for k, v in sorted(sizes_by_class.items())
        },
        "unresolved_unique_addresses": len(unresolved),
        "unresolved_address_samples": [
            {"address": a, "field_count": n} for a, n in unresolved.most_common(50)
        ],
        "samples": samples,
    }

def verify_manifests(db37, db38):
    m37 = db37.execute(
        "SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count "
        "FROM sdk_manifest WHERE singleton=1"
    ).fetchone()
    require(m37 is not None and m37["schema_version"] == CP37_SCHEMA, "CP37 manifest/schema mismatch")
    require(m37["source_sdk_sha256"] == CP32_SHA and m37["source_sdk_bytes"] == CP32_BYTES,
            "CP37 CP32 provenance mismatch")
    require(m37["property_reference_count"] == EXPECTED_REFS, "CP37 reference count mismatch")
    m38 = db38.execute(
        "SELECT schema_version,cp32_sha256,cp37_sha256,nested_field_count,nested_relation_count "
        "FROM sdk_nested_manifest WHERE singleton=1"
    ).fetchone()
    require(m38 is not None and m38["schema_version"] == CP38_SCHEMA, "CP38 manifest/schema mismatch")
    require(m38["cp32_sha256"] == CP32_SHA, "CP38 CP32 provenance mismatch")
    require_manifest_value(
        m38, "cp37_sha256", CP37_SIDECAR_SHA256,
        "CP38 CP37 sidecar provenance mismatch"
    )
    require(m38["nested_field_count"] == EXPECTED_NESTED and m38["nested_relation_count"] == EXPECTED_NESTED_REFS,
            "CP38 nested manifest count mismatch")
    counts = {
        "sdk_type": db37.execute("SELECT COUNT(*) FROM sdk_type").fetchone()[0],
        "sdk_field": db37.execute("SELECT COUNT(*) FROM sdk_field").fetchone()[0],
        "sdk_property_ref": db37.execute("SELECT COUNT(*) FROM sdk_property_ref").fetchone()[0],
        "sdk_nested_ffield": db38.execute("SELECT COUNT(*) FROM sdk_nested_ffield").fetchone()[0],
        "sdk_nested_ffield_relation": db38.execute("SELECT COUNT(*) FROM sdk_nested_ffield_relation").fetchone()[0],
    }
    expected = {
        "sdk_type": EXPECTED_TYPES, "sdk_field": EXPECTED_FIELDS, "sdk_property_ref": EXPECTED_REFS,
        "sdk_nested_ffield": EXPECTED_NESTED, "sdk_nested_ffield_relation": EXPECTED_NESTED_REFS
    }
    require(counts == expected, f"CP37/CP38 table-count mismatch: {counts!r}")
    require(db37.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "CP37 integrity check failed")
    require(db38.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "CP38 integrity check failed")
    return counts

def run(args):
    p37, p38 = Path(args.cp37_db).expanduser(), Path(args.cp38_db).expanduser()
    sha37 = verify_file(p37, CP37_SIZE, CP37_SQLITE_SHA256, "CP37 SQLite")
    sha38 = verify_file(p38, CP38_SIZE, CP38_SHA, "CP38 SQLite")
    db37, db38 = open_readonly(p37), open_readonly(p38)
    try:
        counts = verify_manifests(db37, db38)
        canonical = [dict(r) for r in db37.execute(
            "SELECT address,field_name,field_class,owner_type_ref,element_size_candidate,source_metadata_json "
            "FROM sdk_field WHERE field_class IN ('EnumProperty','ByteProperty') ORDER BY field_class,address"
        )]
        nested_rows = [dict(r) for r in db38.execute(
            "SELECT address,field_name,field_class,owner_parent_field_ref,source_metadata_json "
            "FROM sdk_nested_ffield WHERE field_class IN ('EnumProperty','ByteProperty') ORDER BY field_class,address"
        )]
        types = {int(r["address"], 0): r for r in db37.execute("SELECT address,name,object_class FROM sdk_type")}
        fields = {int(r["address"], 0): r for r in db37.execute(
            "SELECT address,field_name,field_class,owner_type_ref FROM sdk_field"
        )}
        nested = {int(r["address"], 0): r for r in db38.execute(
            "SELECT address,field_name,field_class,owner_parent_field_ref FROM sdk_nested_ffield"
        )}
        enums = [r for r in canonical if r["field_class"] == "EnumProperty"]
        bytes_ = [r for r in canonical if r["field_class"] == "ByteProperty"]
        nested_enums = [r for r in nested_rows if r["field_class"] == "EnumProperty"]
        nested_bytes = [r for r in nested_rows if r["field_class"] == "ByteProperty"]
        require(len(enums) == EXPECTED_ENUM_FIELDS, f"Canonical EnumProperty count mismatch: {len(enums)}")
        require(len(bytes_) == EXPECTED_BYTE_FIELDS, f"Canonical ByteProperty count mismatch: {len(bytes_)}")
        require(len(nested_enums) == 405, f"Nested EnumProperty count mismatch: {len(nested_enums)}")
        require(len(nested_bytes) == 139, f"Nested ByteProperty count mismatch: {len(nested_bytes)}")

        enum_refs = db37.execute(
            "SELECT source_field_ref,target_address,target_name,target_class,target_export_status "
            "FROM sdk_property_ref WHERE relation_kind='REGISTRY_TYPE_REFERENCE' "
            "AND source_field_class='EnumProperty' AND slot_offset='+0x78'"
        ).fetchall()
        byte_refs = db37.execute(
            "SELECT source_field_ref,target_address,target_name,target_class,target_export_status "
            "FROM sdk_property_ref WHERE relation_kind='REGISTRY_TYPE_REFERENCE' "
            "AND source_field_class='ByteProperty' AND slot_offset='+0x70'"
        ).fetchall()
        require(len(enum_refs) == EXPECTED_ENUM_FIELDS, f"EnumProperty +0x78 refs mismatch: {len(enum_refs)}")
        require(len(byte_refs) == EXPECTED_BYTE_ENUM_REFS, f"ByteProperty +0x70 refs mismatch: {len(byte_refs)}")
        enum_ref_map = {int(r["source_field_ref"], 0): r for r in enum_refs}
        byte_ref_map = {int(r["source_field_ref"], 0): r for r in byte_refs}
        require(len(enum_ref_map) == len(enum_refs) and len(byte_ref_map) == len(byte_refs),
                "Duplicate Enum/Byte source reference")
        enum_classes = collections.Counter(r["target_class"] for r in enum_refs)
        byte_classes = collections.Counter(r["target_class"] for r in byte_refs)
        require(set(enum_classes).issubset({"Enum"}), f"Unexpected EnumProperty target class: {dict(enum_classes)!r}")
        require(set(byte_classes).issubset({"Enum", "UserDefinedEnum"}),
                f"Unexpected ByteProperty target class: {dict(byte_classes)!r}")

        report = [
            "SILVER PALACE FFIELD/FPROPERTY ENUM/BYTE PAYLOAD AUDIT — CP50",
            "CP50_MODE=OFFLINE_CP37_CP38_SQLITE_RECONCILIATION",
            "ROADMAP_ITEM=2_FField_FProperty",
            f"CP37_DB={p37} BYTES={CP37_SIZE} SHA256={sha37}",
            f"CP38_DB={p38} BYTES={CP38_SIZE} SHA256={sha38}",
            f"CP37_CP38_COUNTS={counts!r}",
            f"CANONICAL_ENUMPROPERTY_ROWS={len(enums)}",
            f"CANONICAL_BYTEPROPERTY_ROWS={len(bytes_)}",
            f"NESTED_ENUMPROPERTY_ROWS={len(nested_enums)}",
            f"NESTED_BYTEPROPERTY_ROWS={len(nested_bytes)}",
            f"ENUMPROPERTY_PLUS_0x78_TARGET_CLASS_COUNTS={dict(enum_classes)!r}",
            f"ENUMPROPERTY_PLUS_0x78_EXPORT_STATUS_COUNTS={dict(collections.Counter(r['target_export_status'] for r in enum_refs))!r}",
            f"BYTEPROPERTY_PLUS_0x70_TARGET_CLASS_COUNTS={dict(byte_classes)!r}",
            f"BYTEPROPERTY_PLUS_0x70_EXPORT_STATUS_COUNTS={dict(collections.Counter(r['target_export_status'] for r in byte_refs))!r}",
        ]

        summaries = [
            ("CANONICAL_ENUMPROPERTY_PLUS_0x70_UNDERLYING_CANDIDATE",
             summarize(enums, 0x70, "candidate_pointer_targets", fields, nested, types)),
            ("CANONICAL_ENUMPROPERTY_PLUS_0x78_ENUM_REFERENCE",
             summarize(enums, 0x78, "candidate_pointer_targets", fields, nested, types)),
            ("CANONICAL_BYTEPROPERTY_PLUS_0x70_OPTIONAL_ENUM",
             summarize(bytes_, 0x70, "candidate_pointer_targets", fields, nested, types)),
            ("NESTED_ENUMPROPERTY_PLUS_0x70_UNDERLYING_CANDIDATE",
             summarize(nested_enums, 0x70, "pointer_slots_raw", fields, nested, types)),
            ("NESTED_ENUMPROPERTY_PLUS_0x78_ENUM_REFERENCE",
             summarize(nested_enums, 0x78, "pointer_slots_raw", fields, nested, types)),
            ("NESTED_BYTEPROPERTY_PLUS_0x70_OPTIONAL_ENUM",
             summarize(nested_bytes, 0x70, "pointer_slots_raw", fields, nested, types)),
        ]
        for label, summary in summaries:
            report.append(f"{label}={json.dumps(summary,ensure_ascii=False,sort_keys=True,separators=(',',':'))}")

        # Reconcile every canonical registry target with the raw pointer in its source metadata.
        for field in enums:
            source = int(field["address"], 0)
            meta = load_json(field["source_metadata_json"], f"EnumProperty {field['address']}")
            slot = get_slot(meta, 0x78, "candidate_pointer_targets")
            require(slot is not None, f"EnumProperty +0x78 candidate missing at {field['address']}")
            ptr = parse_address(slot.get("pointer"))
            ref = enum_ref_map.get(source)
            require(ptr is not None and ref is not None and ptr == int(ref["target_address"], 0),
                    f"EnumProperty +0x78 pointer/reference mismatch at {field['address']}")
            require(slot.get("target_status") == "UOBJECT_REGISTRY_MATCH" and ref["target_class"] == "Enum",
                    f"EnumProperty +0x78 target validation mismatch at {field['address']}")
        byte_nulls = 0
        for field in bytes_:
            source = int(field["address"], 0)
            meta = load_json(field["source_metadata_json"], f"ByteProperty {field['address']}")
            slot = get_slot(meta, 0x70, "candidate_pointer_targets")
            require(slot is not None, f"ByteProperty +0x70 candidate missing at {field['address']}")
            ptr = parse_address(slot.get("pointer"))
            ref = byte_ref_map.get(source)
            if ptr is None:
                byte_nulls += 1
                require(ref is None, f"NULL ByteProperty enum has registry ref at {field['address']}")
            else:
                require(ref is not None and ptr == int(ref["target_address"], 0),
                        f"ByteProperty +0x70 pointer/reference mismatch at {field['address']}")
                require(slot.get("target_status") == "UOBJECT_REGISTRY_MATCH",
                        f"ByteProperty +0x70 target status mismatch at {field['address']}")
        require(byte_nulls == EXPECTED_BYTE_ENUM_NULLS, f"ByteProperty NULL enum count mismatch: {byte_nulls}")
        report.extend([
            "CANONICAL_ENUMPROPERTY_PLUS_0x78_POINTER_REF_MISMATCHES=0",
            "CANONICAL_BYTEPROPERTY_PLUS_0x70_POINTER_REF_MISMATCHES=0",
            f"CANONICAL_BYTEPROPERTY_PLUS_0x70_NULL_ENUMS={byte_nulls}",
            f"CANONICAL_ENUMPROPERTY_PLUS_0x70_NUMERIC_CLASS_MATCHES={sum(v for k,v in summaries[0][1]['target_class_counts'].items() if k in NUMERIC_FIELD_CLASSES)}",
            f"CANONICAL_ENUMPROPERTY_PLUS_0x70_UNRESOLVED_UNIQUE={summaries[0][1]['unresolved_unique_addresses']}",
            "CORE_READS=0", "LIVE_PROCESS_ACCESS=NO", "IDA_ACCESS=NO", "GAME_MEMORY_WRITES=NO",
            "SQLITE_OPEN_MODE=READ_ONLY", "SQLITE_QUERY_ONLY=1", "SEMANTIC_PROMOTIONS=0",
            "FPropertyLayoutValidated=NO", "CP50_STATUS=OFFLINE_ENUM_BYTE_AUDIT_COMPLETE",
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
    require(parse_address("0x10") == 16, "hex address parsing failed")
    require(parse_address("16") == 16, "decimal address parsing failed")
    require(parse_address("0x0") is None and parse_address(None) is None, "NULL pointer parsing failed")
    require(parse_offset("+0x78") == 0x78, "slot offset parsing failed")
    counts = collections.Counter(["A", "A", "B"])
    require(counts == {"A": 2, "B": 1}, "counter behavior failed")
    require("ByteProperty" in NUMERIC_FIELD_CLASSES and "EnumProperty" not in NUMERIC_FIELD_CLASSES,
            "numeric class set failed")
    require(CP37_SQLITE_SHA256 != CP37_SIDECAR_SHA256 and len(CP37_SIDECAR_SHA256) == 64,
            "CP37 SQLite/sidecar provenance identities must remain distinct")
    test_db = sqlite3.connect(":memory:")
    test_db.row_factory = sqlite3.Row
    try:
        test_row = test_db.execute(
            "SELECT ? AS cp37_sha256", (CP37_SIDECAR_SHA256,)
        ).fetchone()
        require_manifest_value(
            test_row, "cp37_sha256", CP37_SIDECAR_SHA256,
            "sqlite3.Row matching manifest value failed"
        )
        try:
            require_manifest_value(
                test_row, "cp37_sha256", "0" * 64,
                "sqlite3.Row mismatch diagnostic failed"
            )
        except RuntimeError as exc:
            require(CP37_SIDECAR_SHA256 in str(exc),
                    "sqlite3.Row mismatch diagnostic omitted the actual value")
        else:
            require(False, "sqlite3.Row mismatch was not rejected")
    finally:
        test_db.close()
    test_fields = {0x10: {"field_class":"IntProperty","field_name":"N"}}
    canonical_meta = {"candidate_pointer_targets": [{
        "offset": "+0x70", "pointer": "0x10", "target_status": "FILE_BACKED",
        "target": {"field_class":"IntProperty","name":"N"}
    }]}
    canonical_summary = summarize([{
        "address": "0x20", "field_name": "Value", "field_class": "EnumProperty",
        "element_size_candidate": 4, "source_metadata_json": json.dumps(canonical_meta)
    }], 0x70, "candidate_pointer_targets", test_fields, {}, {})
    require(canonical_summary["enum_element_size_by_target_class"] == {"IntProperty": {"4": 1}},
            "canonical EnumProperty ElementSize-by-class aggregation failed")
    nested_meta = {"pointer_slots_raw": [{
        "offset": "+0x70", "address": "0x10", "status": "FILE_BACKED",
        "uobject": {"field_class":"IntProperty","name":"N"}
    }]}
    nested_summary = summarize([{
        "address": "0x30", "field_name": "NestedValue", "field_class": "EnumProperty",
        "source_metadata_json": json.dumps(nested_meta)
    }], 0x70, "pointer_slots_raw", test_fields, {}, {})
    require(nested_summary["enum_element_size_by_target_class"] == {},
            "nested EnumProperty without an ElementSize field must not invent a size")
    require(target_identity(0x10, None, test_fields, {}, {})[0] == "CANONICAL_FFIELD",
            "canonical target resolution failed")
    print("CP50_SELF_TEST=PASS")
    print("CP50_SELF_TEST_CASES=12")

def main():
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        return
    parser = argparse.ArgumentParser(description="Offline EnumProperty/ByteProperty candidate payload audit")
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
        print(f"CP50_ERROR={type(exc).__name__}: {exc}", file=sys.stderr)
        raise
