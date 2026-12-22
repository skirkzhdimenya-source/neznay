#!/usr/bin/env python3
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import pathlib
import re
import sqlite3
import struct
import sys
from urllib.parse import quote

CP37_DEFAULT = pathlib.Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"
CP38_DEFAULT = pathlib.Path.home() / "SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite"
CP37_BYTES = 998715392
CP37_SHA256 = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP38_BYTES = 53800960
CP38_SHA256 = "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd"
RUNTIME_SLIDE = 0x4D0000
EXPECTED_CP37_COUNTS = {"sdk_type": 40639, "sdk_field": 132274, "sdk_property_ref": 234149}
EXPECTED_CP38_COUNTS = {"sdk_nested_ffield": 10784, "sdk_nested_ffield_relation": 10784}
CP37_KEYS = {
    "candidate_pointer_targets", "candidate_pointer_values", "candidate_scalar_values",
    "childproperties_source_category", "extension_extent_note", "extension_read_status",
    "extension_read_window_bytes", "field_class", "field_class_descriptor",
    "field_flags_0x28_raw", "name", "name_entry_id", "name_number_raw",
    "raw_extension_0x30_to_0x8F_hex", "raw_field_header_hex", "row_status",
}
CP38_KEYS = {
    "address", "candidate_scalar_values", "extension_read_status", "extension_window_bytes",
    "field_class", "field_class_descriptor", "field_class_descriptor_name_id",
    "field_class_descriptor_status", "field_flags_0x28_raw", "field_name", "field_name_id",
    "field_name_number", "field_name_status", "identity_provenance", "nested_child_pointer_candidates",
    "next", "next_status", "owner_parent_field_ref", "owner_pointer_status", "owner_raw",
    "owner_tag", "parent_child_name_rule_expected", "parent_child_name_rule_match",
    "pointer_slots_raw", "raw_extension_0x30_to_0x8F_hex", "raw_field_header_hex",
    "registry_type_reference_candidates", "source_cp32_parent_field_class",
    "source_cp32_parent_field_name", "source_cp32_parent_field_ref", "source_slot_offsets",
    "validation_status", "vtable", "vtable_status",
}
CP37_COLUMNS = [
    "address", "field_name", "field_class", "owner_type_ref", "next_field_ref",
    "element_size_candidate", "value_34_raw", "flags_38_raw_candidate", "value_40_raw",
    "offset_internal_candidate", "source_metadata_json",
]
CP38_COLUMNS = [
    "address", "field_name", "field_class", "owner_parent_field_ref",
    "next_field_ref", "owner_tag", "name_match", "source_metadata_json",
]


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha256_file(path):
    digest = hashlib.sha256()
    with pathlib.Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key: " + repr(key))
        result[key] = value
    return result


def json_object(raw, label):
    value = json.loads(raw, object_pairs_hook=unique_object)
    require(isinstance(value, dict), label + ": expected JSON object")
    return value


def parse_pointer(value, label):
    require(isinstance(value, str), label + ": expected hexadecimal string")
    require(re.fullmatch(r"0x[0-9A-F]+", value) is not None, label + ": non-canonical address " + repr(value))
    parsed = int(value[2:], 16)
    require(0 < parsed <= 0xFFFFFFFFFFFFFFFF, label + ": pointer outside uint64 range")
    require(value == "0x%X" % parsed, label + ": non-canonical uppercase address")
    return parsed


def parse_raw_header(value, label):
    require(isinstance(value, str), label + ": raw header is not a string")
    require(len(value) == 96 and re.fullmatch(r"[0-9a-fA-F]{96}", value) is not None,
            label + ": raw header must be exactly 0x30 bytes")
    raw = bytes.fromhex(value)
    vtable, descriptor = struct.unpack_from("<QQ", raw, 0)
    return vtable, descriptor, raw


def address_text(value):
    return "0x%X" % value


def connect_readonly(path, label):
    path = pathlib.Path(path).expanduser().resolve()
    require(path.is_file(), label + " SQLite file missing: " + str(path))
    uri = "file:" + quote(path.as_posix(), safe="/:") + "?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    query_only = db.execute("PRAGMA query_only").fetchone()[0]
    require(query_only == 1, label + " SQLite query_only is not enabled")
    return path, db


def table_columns(db, table):
    return [row["name"] for row in db.execute("PRAGMA table_info(" + table + ")")]


def verify_schema(db, label, expected):
    for table, columns in expected.items():
        actual = table_columns(db, table)
        require(actual == columns, label + "." + table + " schema mismatch: " + repr(actual))


def manifest(db, table):
    row = db.execute("SELECT * FROM " + table + " WHERE singleton=1").fetchone()
    require(row is not None, table + " singleton manifest is missing")
    return dict(row)


def inventory_tables(db):
    return [row["name"] for row in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    )]


def inspect_cp37(path, lines):
    path, db = connect_readonly(path, "CP37")
    before = {"bytes": path.stat().st_size, "sha256": sha256_file(path)}
    require(before["bytes"] == CP37_BYTES, "CP37 byte-size mismatch: " + str(before["bytes"]))
    require(before["sha256"] == CP37_SHA256, "CP37 SHA-256 mismatch: " + before["sha256"])
    try:
        verify_schema(db, "CP37", {"sdk_field": CP37_COLUMNS})
        tables = inventory_tables(db)
        require(set(("sdk_manifest", "sdk_type", "sdk_field", "sdk_property_ref")).issubset(tables),
                "CP37 required tables are missing")
        mf = manifest(db, "sdk_manifest")
        require(mf["schema_version"] == "silver-palace-core-sdk-property-refs/1",
                "CP37 manifest schema_version mismatch")
        counts = {name: db.execute("SELECT COUNT(*) FROM " + name).fetchone()[0]
                  for name in EXPECTED_CP37_COUNTS}
        require(counts == EXPECTED_CP37_COUNTS, "CP37 row counts mismatch: " + repr(counts))
        groups = {}
        class_rows = collections.Counter()
        vtable_rows = 0
        for row in db.execute(
            "SELECT address,field_class,source_metadata_json FROM sdk_field ORDER BY field_class,address"
        ):
            field_address = parse_pointer(row["address"], "CP37 sdk_field.address")
            field_class = row["field_class"]
            require(isinstance(field_class, str) and field_class, "CP37 field_class is empty")
            meta = json_object(row["source_metadata_json"], "CP37 source_metadata_json")
            require(set(meta) == CP37_KEYS, "CP37 metadata keyset mismatch at " + row["address"])
            require(meta["field_class"] == field_class, "CP37 metadata field_class mismatch at " + row["address"])
            vtable, descriptor, raw = parse_raw_header(meta["raw_field_header_hex"], "CP37 " + row["address"])
            saved_descriptor = parse_pointer(meta["field_class_descriptor"], "CP37 field_class_descriptor")
            require(descriptor == saved_descriptor,
                    "CP37 header +0x08 descriptor mismatch at " + row["address"])
            require(vtable != 0, "CP37 zero vtable at " + row["address"])
            key = (field_class, vtable, descriptor)
            item = groups.setdefault(key, {
                "field_class": field_class, "vtable": vtable, "descriptor": descriptor,
                "cp37_rows": 0, "cp38_rows": 0, "sample_family": "CP37",
                "sample_field_address": field_address, "sample_raw_header_hex": raw.hex(),
                "cp38_vtable_status": None,
            })
            item["cp37_rows"] += 1
            class_rows[field_class] += 1
            vtable_rows += 1
        require(sum(class_rows.values()) == EXPECTED_CP37_COUNTS["sdk_field"],
                "CP37 field population aggregation mismatch")
    finally:
        db.close()
    after = {"bytes": path.stat().st_size, "sha256": sha256_file(path)}
    require(before == after, "CP37 input changed during read-only reconnaissance")
    lines.extend([
        "CP37_PATH=" + str(path),
        "CP37_BYTES=" + str(before["bytes"]),
        "CP37_SHA256=" + before["sha256"],
        "CP37_TABLES=" + json.dumps(tables),
        "CP37_COUNTS=" + json.dumps(counts, sort_keys=True),
        "CP37_FIELD_CLASSES=" + str(len(class_rows)),
        "CP37_DISTINCT_FIELD_CLASS_VTABLE_DESCRIPTOR_TRIPLES=" + str(len(groups)),
        "CP37_VTABLE_ROW_COUNT=" + str(vtable_rows),
        "CP37_READ_ONLY_INTEGRITY=PASS",
        "",
    ])
    return groups, class_rows, before


def inspect_cp38(path, groups, lines):
    path, db = connect_readonly(path, "CP38")
    before = {"bytes": path.stat().st_size, "sha256": sha256_file(path)}
    require(before["bytes"] == CP38_BYTES, "CP38 byte-size mismatch: " + str(before["bytes"]))
    require(before["sha256"] == CP38_SHA256, "CP38 SHA-256 mismatch: " + before["sha256"])
    try:
        verify_schema(db, "CP38", {"sdk_nested_ffield": CP38_COLUMNS})
        tables = inventory_tables(db)
        require(set(("sdk_nested_manifest", "sdk_nested_ffield", "sdk_nested_ffield_relation")).issubset(tables),
                "CP38 required tables are missing")
        mf = manifest(db, "sdk_nested_manifest")
        require(mf["schema_version"] == "silver-palace-core-sdk-nested-ffield/1",
                "CP38 manifest schema_version mismatch")
        counts = {name: db.execute("SELECT COUNT(*) FROM " + name).fetchone()[0]
                  for name in EXPECTED_CP38_COUNTS}
        require(counts == EXPECTED_CP38_COUNTS, "CP38 row counts mismatch: " + repr(counts))
        class_rows = collections.Counter()
        vtable_rows = 0
        for row in db.execute(
            "SELECT address,field_class,source_metadata_json FROM sdk_nested_ffield ORDER BY field_class,address"
        ):
            field_address = parse_pointer(row["address"], "CP38 sdk_nested_ffield.address")
            field_class = row["field_class"]
            require(isinstance(field_class, str) and field_class, "CP38 field_class is empty")
            meta = json_object(row["source_metadata_json"], "CP38 source_metadata_json")
            require(set(meta) == CP38_KEYS, "CP38 metadata keyset mismatch at " + row["address"])
            require(meta["field_class"] == field_class, "CP38 metadata field_class mismatch at " + row["address"])
            vtable, descriptor, raw = parse_raw_header(meta["raw_field_header_hex"], "CP38 " + row["address"])
            saved_vtable = parse_pointer(meta["vtable"], "CP38 vtable")
            saved_descriptor = parse_pointer(meta["field_class_descriptor"], "CP38 field_class_descriptor")
            require(vtable == saved_vtable, "CP38 header vtable mismatch at " + row["address"])
            require(descriptor == saved_descriptor,
                    "CP38 header +0x08 descriptor mismatch at " + row["address"])
            require(vtable != 0, "CP38 zero vtable at " + row["address"])
            key = (field_class, vtable, descriptor)
            item = groups.setdefault(key, {
                "field_class": field_class, "vtable": vtable, "descriptor": descriptor,
                "cp37_rows": 0, "cp38_rows": 0, "sample_family": "CP38",
                "sample_field_address": field_address, "sample_raw_header_hex": raw.hex(),
                "cp38_vtable_status": meta["vtable_status"],
            })
            item["cp38_rows"] += 1
            if item["cp38_vtable_status"] is None:
                item["cp38_vtable_status"] = meta["vtable_status"]
            class_rows[field_class] += 1
            vtable_rows += 1
        require(sum(class_rows.values()) == EXPECTED_CP38_COUNTS["sdk_nested_ffield"],
                "CP38 field population aggregation mismatch")
    finally:
        db.close()
    after = {"bytes": path.stat().st_size, "sha256": sha256_file(path)}
    require(before == after, "CP38 input changed during read-only reconnaissance")
    lines.extend([
        "CP38_PATH=" + str(path),
        "CP38_BYTES=" + str(before["bytes"]),
        "CP38_SHA256=" + before["sha256"],
        "CP38_TABLES=" + json.dumps(tables),
        "CP38_COUNTS=" + json.dumps(counts, sort_keys=True),
        "CP38_FIELD_CLASSES=" + str(len(class_rows)),
        "CP38_DISTINCT_FIELD_CLASS_VTABLE_DESCRIPTOR_TRIPLES=" + str(len({
            key for key in groups if groups[key]["cp38_rows"] > 0
        })),
        "CP38_VTABLE_ROW_COUNT=" + str(vtable_rows),
        "CP38_READ_ONLY_INTEGRITY=PASS",
        "",
    ])
    return class_rows, before


def render_inventory(groups):
    lines = [
        "ALL_DISTINCT_CLASS_VTABLES",
        "field_class|vtable_runtime|vtable_ida_ea_candidate|field_class_descriptor_runtime|descriptor_ida_ea_candidate|cp37_rows|cp38_rows|sample_family|sample_field_address|cp38_vtable_status|raw_field_header_hex",
    ]
    for key in sorted(groups):
        item = groups[key]
        vtable = item["vtable"]
        descriptor = item["descriptor"]
        vtable_tag = "TOP_BYTE_NONZERO" if (vtable >> 56) else "UNTAGGED"
        descriptor_tag = "TOP_BYTE_NONZERO" if (descriptor >> 56) else "UNTAGGED"
        vtable_ea = vtable - RUNTIME_SLIDE if vtable >= RUNTIME_SLIDE and not (vtable >> 56) else None
        descriptor_ea = descriptor - RUNTIME_SLIDE if descriptor >= RUNTIME_SLIDE and not (descriptor >> 56) else None
        lines.append("|".join([
            item["field_class"], address_text(vtable), address_text(vtable_ea) if vtable_ea else "UNRESOLVED_TAG_OR_RANGE",
            address_text(descriptor), address_text(descriptor_ea) if descriptor_ea else "UNRESOLVED_TAG_OR_RANGE",
            str(item["cp37_rows"]), str(item["cp38_rows"]), item["sample_family"],
            address_text(item["sample_field_address"]), str(item["cp38_vtable_status"]),
            item["sample_raw_header_hex"],
        ]))
    return lines


def run_self_tests():
    require(len(CP37_SHA256) == 64 and all(ch in "0123456789abcdef" for ch in CP37_SHA256) and
            len(CP38_SHA256) == 64 and all(ch in "0123456789abcdef" for ch in CP38_SHA256),
            "pinned SHA-256 length/hex test failed")
    require(parse_pointer("0x10D6EBB10", "test") == 0x10D6EBB10, "pointer parse test failed")
    require(parse_pointer("0x1", "test") == 1, "small pointer parse test failed")
    try:
        parse_pointer("0x010", "test")
        raise RuntimeError("non-canonical pointer unexpectedly accepted")
    except RuntimeError as exc:
        require("non-canonical" in str(exc), "unexpected pointer rejection")
    try:
        parse_raw_header("00" * 47, "test")
        raise RuntimeError("short raw header unexpectedly accepted")
    except RuntimeError as exc:
        require("exactly 0x30 bytes" in str(exc), "unexpected raw-header rejection")
    require((0x10D6EBB10 - RUNTIME_SLIDE) == 0x10D21BB10, "runtime slide test failed")
    print("CP69_SQLITE_VTABLE_RECON_SELF_TESTS=PASS")
    print("CP69_SQLITE_VTABLE_RECON_SELF_TEST_CASES=6")


def main():
    parser = argparse.ArgumentParser(description="Read-only CP69 vtable inventory from existing CP37/CP38 SQLite")
    parser.add_argument("--cp37", default=str(CP37_DEFAULT))
    parser.add_argument("--cp38", default=str(CP38_DEFAULT))
    parser.add_argument("--report")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        run_self_tests()
        return 0
    require(bool(args.report), "--report is required unless --self-test is used")
    report = pathlib.Path(args.report).expanduser()
    require(not report.exists(), "Refusing to overwrite existing report: " + str(report))
    lines = [
        "SILVER PALACE CP69 READ-ONLY SQLITE VTABLE INVENTORY",
        "MODE=CP37_CP38_SQLITE_READ_ONLY",
        "PURPOSE=EXTRACT_REAL_VTABLE_AND_CLASS_DESCRIPTOR_VALUES_FOR_IDA_STATIC_PROBE",
        "CORE_READS=0",
        "IDA_ACCESS=NO",
        "LIVE_PROCESS_ACCESS=NO",
        "GAME_MEMORY_WRITES=NO",
        "DATABASE_WRITES=NO",
        "RUNTIME_SLIDE=0x%X" % RUNTIME_SLIDE,
        "POINTER_TAG_POLICY=NO_MASKING; preserve tagged or noncanonical values as unresolved",
        "",
    ]
    groups, cp37_classes, cp37_identity = inspect_cp37(args.cp37, lines)
    cp38_classes, cp38_identity = inspect_cp38(args.cp38, groups, lines)
    lines.extend(render_inventory(groups))
    lines.extend([
        "",
        "SUMMARY",
        "COMBINED_FIELD_CLASS_COUNT=" + str(len({key[0] for key in groups})),
        "COMBINED_CLASS_VTABLE_DESCRIPTOR_TRIPLES=" + str(len(groups)),
        "CP37_ONLY_VTABLE_TRIPLES=" + str(sum(1 for item in groups.values() if item["cp37_rows"] and not item["cp38_rows"])),
        "CP38_ONLY_VTABLE_TRIPLES=" + str(sum(1 for item in groups.values() if item["cp38_rows"] and not item["cp37_rows"])),
        "SHARED_CANONICAL_NESTED_VTABLE_TRIPLES=" + str(sum(1 for item in groups.values() if item["cp37_rows"] and item["cp38_rows"])),
        "CP37_READ_ONLY_INPUT_INTEGRITY=PASS",
        "CP38_READ_ONLY_INPUT_INTEGRITY=PASS",
        "SCOUT_STATUS=COMPLETE",
        "NEXT_STEP=BUILD_CP69_IDA_STATIC_PROBE_ONLY_AFTER_REVIEWING_EVERY_REAL_CLASS_VTABLE_ROW",
    ])
    report.parent.mkdir(parents=True, exist_ok=True)
    data = "\n".join(lines) + "\n"
    report.write_text(data, encoding="utf-8")
    print(data, end="")
    print("CP69_SQLITE_VTABLE_REPORT=" + str(report))
    print("CP69_SQLITE_VTABLE_REPORT_BYTES=" + str(report.stat().st_size))
    print("CP69_SQLITE_VTABLE_REPORT_SHA256=" + sha256_file(report))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print("CP69_SQLITE_VTABLE_RECON_ERROR=%s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        raise
