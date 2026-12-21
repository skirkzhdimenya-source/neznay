#!/usr/bin/env python3
import argparse
import collections
import hashlib
import json
import sqlite3
import struct
from pathlib import Path
from urllib.parse import quote

CP37_DEFAULT = Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"
CP37_BYTES = 998_715_392
CP37_SHA256 = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP32_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
CP37_COUNTS = {"sdk_type": 40_639, "sdk_field": 132_274, "sdk_property_ref": 234_149}
CP49_BYTES = 43_842
CP49_SHA256 = "f74e8fe9bf43996d15a5a8cb6ea4ab5cd59f4a0bd23ea53350a739bbb7ac875d"
CP49_GIT_BLOB = "b00693a4be9a24108840cd35285c2d5d5df3313e"
PROPERTY_COLLECTOR = "0x79136B9D0"
EXPECTED_PC_CLASSES = {
    "StructProperty": 23, "EnumProperty": 2, "BoolProperty": 1,
    "ObjectProperty": 2, "IntProperty": 1, "StrProperty": 1,
}
EXPECTED_PC_REFERENCE_COUNTS = {"+0x70": 25, "+0x78": 2}
UNLUA_COMMIT = "3f112e8689405eaad79bd1f8f0bc8d598c8f7fc1"
UNLUA_HEADER_BLOB = "49d624278f4ecf327b6f5bb7f2af5e1354b21163"
UNLUA_REGISTRY_BLOB = "58cdab1ee4bc00d8002d56c36cad80f39a78ccbd"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def as_int(value, label):
    if value is None:
        return None
    if isinstance(value, bool):
        raise RuntimeError(f"{label} is boolean, not an integer")
    if isinstance(value, int):
        return value
    text = str(value).strip()
    if not text:
        return None
    return int(text, 16) if text.lower().startswith("0x") else int(text, 10)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_blob_sha(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def power_of_two(value):
    return isinstance(value, int) and value > 0 and (value & (value - 1)) == 0


def align_up(value, alignment):
    require(isinstance(value, int) and value >= 0, "Alignment input must be non-negative")
    require(power_of_two(alignment), f"Alignment is not a positive power of two: {alignment!r}")
    return (value + alignment - 1) & ~(alignment - 1)


def raw_header_dword(metadata, offset):
    raw_hex = metadata.get("raw_header_hex")
    if not isinstance(raw_hex, str):
        return None
    try:
        raw = bytes.fromhex(raw_hex)
    except ValueError as exc:
        raise RuntimeError(f"Invalid raw_header_hex: {exc}") from exc
    if len(raw) < offset + 4:
        return None
    return struct.unpack_from("<I", raw, offset)[0]


def owner_dword(metadata, offset, label):
    key = f"owner_dword_0x{offset:02X}_candidate"
    candidate = as_int(metadata.get(key), f"{label} {key}")
    raw_value = raw_header_dword(metadata, offset)
    if candidate is not None and raw_value is not None:
        require(candidate == raw_value,
                f"{label} {key} disagrees with raw header: {candidate} != {raw_value}")
    return candidate if candidate is not None else raw_value


def parse_cp49_targets(report_path):
    require(report_path.is_file(), f"CP49 report missing: {report_path}")
    raw = report_path.read_bytes()
    require(len(raw) == CP49_BYTES, f"CP49 report bytes mismatch: {len(raw)}")
    digest = hashlib.sha256(raw).hexdigest()
    require(digest == CP49_SHA256, f"CP49 report SHA-256 mismatch: {digest}")
    blob = git_blob_sha(raw)
    require(blob == CP49_GIT_BLOB, f"CP49 report Git blob mismatch: {blob}")
    text = raw.decode("utf-8", "strict")
    require("CP49_STATUS=OFFLINE_TARGETED_AUDIT_COMPLETE" in text,
            "CP49 report is not a completed audit")
    require("STRUCTPROPERTY_TARGET_CHILD_EXTENT_AUDIT" in text,
            "CP49 StructProperty extent section missing")
    targets = []
    for line in text.splitlines():
        if line.startswith("TARGET_EXTENT="):
            row = json.loads(line.split("=", 1)[1])
            targets.append(row)
    require(len(targets) == 12, f"CP49 target extent row count mismatch: {len(targets)}")
    addresses = [row.get("target") for row in targets]
    require(all(isinstance(x, str) and x.startswith("0x") for x in addresses),
            "CP49 target address missing")
    require(len(set(addresses)) == len(addresses), "Duplicate CP49 unique target")
    require(sum(as_int(row.get("structproperty_reference_count"), "reference count") for row in targets) == 15,
            "CP49 total referencing StructProperty count is not 15")
    return targets, {
        "bytes": len(raw), "sha256": digest, "git_blob": blob,
    }


def open_cp37_readonly(path):
    require(path.is_file(), f"CP37 SQLite database missing: {path}")
    size = path.stat().st_size
    require(size == CP37_BYTES, f"CP37 SQLite byte size mismatch: {size}")
    digest = sha256_file(path)
    require(digest == CP37_SHA256, f"CP37 SQLite SHA-256 mismatch: {digest}")
    uri = f"file:{quote(str(path.resolve()), safe='/')}?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1,
            "CP37 SQLite query_only was not enabled")
    return db, {"bytes": size, "sha256": digest}


def verify_cp37_manifest(db):
    manifest = db.execute(
        "SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count "
        "FROM sdk_manifest WHERE singleton=1"
    ).fetchone()
    require(manifest is not None, "CP37 manifest missing")
    expected = (CP37_SCHEMA, CP32_SHA256, 15_191_073, 234_149)
    require(tuple(manifest) == expected, f"CP37 manifest mismatch: {tuple(manifest)!r}")
    counts = {
        table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in CP37_COUNTS
    }
    require(counts == CP37_COUNTS, f"CP37 table counts mismatch: {counts!r}")
    return counts


def query_type(db, address):
    row = db.execute(
        "SELECT address,name,object_class,source_category,super_struct_ref,"
        "properties_size_candidate,source_metadata_json FROM sdk_type WHERE address=?",
        (address,)
    ).fetchone()
    require(row is not None, f"CP37 sdk_type target missing: {address}")
    return row


def verify_target_children(db, target):
    rows = db.execute(
        "SELECT address,field_name,field_class,element_size_candidate,offset_internal_candidate "
        "FROM sdk_field WHERE owner_type_ref=? ORDER BY address",
        (target["target"],)
    ).fetchall()
    missing = [row["address"] for row in rows
               if row["element_size_candidate"] is None or row["offset_internal_candidate"] is None]
    ends = [
        int(row["offset_internal_candidate"]) + int(row["element_size_candidate"])
        for row in rows
        if row["element_size_candidate"] is not None and row["offset_internal_candidate"] is not None
    ]
    max_end = max(ends) if ends else None
    require(len(rows) == as_int(target["child_field_count"], "CP49 child field count"),
            f"Target child count mismatch at {target['target']}: {len(rows)}")
    require(not missing, f"Target has child fields missing offset/size: {target['target']}")
    require(max_end == as_int(target["properties_size_candidate"], "CP49 PropertiesSize"),
            f"Target child extent != PropertiesSize at {target['target']}: {max_end}")
    require(as_int(target["max_end_minus_properties_size"], "CP49 max-end delta") == 0,
            f"CP49 recorded nonzero child extent delta at {target['target']}")
    return {
        "child_field_count": len(rows),
        "missing_offset_or_size": len(missing),
        "max_child_field_end": max_end,
        "max_end_equals_properties_size": True,
    }


def query_struct_references(db, target_address):
    return db.execute(
        "SELECT r.source_field_ref,r.slot_offset,r.target_address,r.target_name,"
        "r.validation_status,f.element_size_candidate,"
        "f.owner_type_ref AS source_owner_type_ref "
        "FROM sdk_property_ref AS r "
        "JOIN sdk_field AS f ON f.address=r.source_field_ref "
        "WHERE r.relation_kind='REGISTRY_TYPE_REFERENCE' "
        "AND r.source_field_class='StructProperty' AND r.slot_offset='+0x70' "
        "AND r.target_address=? ORDER BY r.source_field_ref",
        (target_address,)
    ).fetchall()


def audit_property_collector(db):
    owner = query_type(db, PROPERTY_COLLECTOR)
    metadata = json.loads(owner["source_metadata_json"])
    alignment = owner_dword(metadata, 0x5C, "PropertyCollector")
    properties_size = as_int(owner["properties_size_candidate"], "PropertyCollector PropertiesSize")
    raw_properties_size = owner_dword(metadata, 0x58, "PropertyCollector")
    require(owner["name"] == "PropertyCollector", "PropertyCollector name mismatch")
    require(owner["object_class"] == "ScriptStruct", "PropertyCollector class mismatch")
    require(owner["source_category"] == "USCRIPTSTRUCT", "PropertyCollector source category mismatch")
    require(owner["super_struct_ref"] is None, "PropertyCollector unexpectedly has a SuperStruct")
    require(metadata.get("object_path") == "/Script/UnLua/PropertyCollector",
            "PropertyCollector object path mismatch")
    require(properties_size == 1 and raw_properties_size == 1,
            f"PropertyCollector +0x58 mismatch: {properties_size}/{raw_properties_size}")
    require(alignment == 1, f"PropertyCollector +0x5C alignment candidate mismatch: {alignment}")
    fields = db.execute(
        "SELECT address,field_name,field_class,element_size_candidate,offset_internal_candidate "
        "FROM sdk_field WHERE owner_type_ref=? ORDER BY address",
        (PROPERTY_COLLECTOR,)
    ).fetchall()
    counts = collections.Counter(row["field_class"] for row in fields)
    require(len(fields) == 30, f"PropertyCollector field count mismatch: {len(fields)}")
    require(dict(counts) == EXPECTED_PC_CLASSES,
            f"PropertyCollector field class distribution mismatch: {dict(counts)!r}")
    unnamed = all(row["field_name"] in (None, "None") for row in fields)
    zero_offsets = all(row["offset_internal_candidate"] == 0 for row in fields)
    require(unnamed, "PropertyCollector fields are not all unnamed")
    require(zero_offsets, "PropertyCollector fields are not all offset-zero")
    refs = db.execute(
        "SELECT slot_offset,COUNT(*) AS n FROM sdk_property_ref "
        "WHERE source_owner_type_ref=? AND relation_kind='REGISTRY_TYPE_REFERENCE' "
        "GROUP BY slot_offset ORDER BY slot_offset",
        (PROPERTY_COLLECTOR,)
    ).fetchall()
    ref_counts = {row["slot_offset"]: row["n"] for row in refs}
    require(ref_counts == EXPECTED_PC_REFERENCE_COUNTS,
            f"PropertyCollector typed-ref distribution mismatch: {ref_counts!r}")
    return {
        "address": owner["address"],
        "name": owner["name"],
        "object_class": owner["object_class"],
        "source_category": owner["source_category"],
        "object_path": metadata.get("object_path"),
        "super_struct_ref": owner["super_struct_ref"],
        "properties_size_candidate": properties_size,
        "min_alignment_candidate": alignment,
        "field_count": len(fields),
        "field_class_counts": dict(sorted(counts.items())),
        "all_names_none": unnamed,
        "all_offset_internal_zero": zero_offsets,
        "typed_reference_counts": ref_counts,
        "matches_upstream_empty_uscriptstruct_fingerprint": True,
    }


def audit(cp49_report_path, cp37_db_path, output_path, tag):
    targets, report_identity = parse_cp49_targets(cp49_report_path)
    db, db_identity = open_cp37_readonly(cp37_db_path)
    try:
        manifest_counts = verify_cp37_manifest(db)
        records = []
        failures = []
        alignment_counts = collections.Counter()
        reference_rows_total = 0
        formula_passes = 0
        extent_passes = 0
        for target in targets:
            row = query_type(db, target["target"])
            metadata = json.loads(row["source_metadata_json"])
            properties_size = as_int(row["properties_size_candidate"], "CP37 PropertiesSize")
            raw_properties_size = owner_dword(metadata, 0x58, row["address"])
            alignment = owner_dword(metadata, 0x5C, row["address"])
            expected_properties_size = as_int(target["properties_size_candidate"], "CP49 PropertiesSize")
            refs = query_struct_references(db, target["target"])
            expected_ref_count = as_int(target["structproperty_reference_count"], "CP49 ref count")
            expected_hist = {
                str(as_int(size, "CP49 ElementSize key")): int(count)
                for size, count in (target.get("referencing_element_size_candidates") or {}).items()
            }
            actual_hist = collections.Counter()
            ref_details = []
            for ref in refs:
                size = as_int(ref["element_size_candidate"], "StructProperty ElementSize")
                require(size is not None, f"Missing referring ElementSize for {ref['source_field_ref']}")
                actual_hist[str(size)] += 1
                ref_details.append({
                    "source_field_ref": ref["source_field_ref"],
                    "source_owner_type_ref": ref["source_owner_type_ref"],
                    "slot_offset": ref["slot_offset"],
                    "element_size_candidate": size,
                    "validation_status": ref["validation_status"],
                })
            child_extent = verify_target_children(db, target)
            size_match = properties_size == expected_properties_size
            raw_size_match = raw_properties_size == properties_size
            name_match = row["name"] == target.get("name")
            object_class_match = row["object_class"] == target.get("object_class")
            source_category_match = row["source_category"] == target.get("source_category")
            super_struct_match = row["super_struct_ref"] == target.get("super_struct_ref")
            ref_count_match = len(refs) == expected_ref_count
            ref_hist_match = dict(actual_hist) == expected_hist
            alignment_valid = power_of_two(alignment)
            expected_structure_size = align_up(properties_size, alignment) if alignment_valid and properties_size is not None else None
            formula_checks = [
                alignment_valid,
                size_match,
                raw_size_match,
                name_match,
                object_class_match,
                source_category_match,
                super_struct_match,
                ref_count_match,
                ref_hist_match,
                all(as_int(k, "ElementSize histogram key") == expected_structure_size for k in actual_hist),
            ]
            formula_passes += int(all(formula_checks))
            extent_passes += int(child_extent["max_end_equals_properties_size"])
            alignment_counts[alignment] += 1
            reference_rows_total += len(refs)
            failed = [
                label for label, passed in zip(
                    ("alignment_power_of_two", "properties_size_matches_cp49",
                     "raw_plus_0x58_matches_properties_size", "target_name_matches_cp49",
                     "target_object_class_matches_cp49", "target_source_category_matches_cp49",
                     "target_super_struct_matches_cp49", "reference_count_matches_cp49",
                     "reference_element_size_histogram_matches_cp49",
                     "all_referring_element_sizes_equal_aligned_structure_size"),
                    formula_checks
                ) if not passed
            ]
            if not child_extent["max_end_equals_properties_size"]:
                failed.append("child_extent_matches_properties_size")
            record = {
                "target": target["target"],
                "name": row["name"],
                "object_class": row["object_class"],
                "source_category": row["source_category"],
                "super_struct_ref": row["super_struct_ref"],
                "properties_size": properties_size,
                "raw_owner_dword_0x58": raw_properties_size,
                "raw_owner_dword_0x5C": alignment,
                "min_alignment_candidate": alignment,
                "expected_structure_size_align": expected_structure_size,
                "cp49_ref_count": expected_ref_count,
                "sqlite_ref_count": len(refs),
                "cp49_element_size_histogram": expected_hist,
                "sqlite_element_size_histogram": dict(sorted(actual_hist.items())),
                "child_extent": child_extent,
                "formula_checks": {
                    "alignment_power_of_two": alignment_valid,
                    "properties_size_matches_cp49": size_match,
                    "raw_plus_0x58_matches_properties_size": raw_size_match,
                    "target_name_matches_cp49": name_match,
                    "target_object_class_matches_cp49": object_class_match,
                    "target_source_category_matches_cp49": source_category_match,
                    "target_super_struct_matches_cp49": super_struct_match,
                    "reference_count_matches_cp49": ref_count_match,
                    "reference_element_size_histogram_matches_cp49": ref_hist_match,
                    "all_referring_element_sizes_equal_aligned_structure_size":
                        all(as_int(k, "ElementSize histogram key") == expected_structure_size for k in actual_hist),
                },
                "references": ref_details,
                "status": "PASS" if not failed else "FAIL",
                "failed_checks": failed,
            }
            records.append(record)
            if failed:
                failures.append(record)

        pc = audit_property_collector(db)
        all_pass = (
            len(records) == 12
            and reference_rows_total == 15
            and formula_passes == 12
            and extent_passes == 12
            and not failures
            and pc["field_count"] == 30
        )
        lines = [
            "SILVER PALACE PROPERTYCOLLECTOR / USCRIPTSTRUCT ALIGNMENT AUDIT — CP56",
            f"CP56_TAG={tag}",
            "ROADMAP_ITEM=2_FField_FProperty",
            "MODE=OFFLINE_CP37_SQLITE_QUERY_ONLY",
            f"CP49_REPORT_BYTES={report_identity['bytes']}",
            f"CP49_REPORT_SHA256={report_identity['sha256']}",
            f"CP49_REPORT_GIT_BLOB={report_identity['git_blob']}",
            f"CP37_DB_BYTES={db_identity['bytes']}",
            f"CP37_DB_SHA256={db_identity['sha256']}",
            f"CP37_MANIFEST_COUNTS={manifest_counts!r}",
            f"CP56_UNIQUE_STRUCT_TARGETS={len(records)}",
            f"CP56_STRUCTPROPERTY_REFERENCES={reference_rows_total}",
            f"CP56_ALIGNMENT_CANDIDATE_COUNTS={dict(sorted(alignment_counts.items(), key=lambda item: (-1 if item[0] is None else item[0])))!r}",
            f"CP56_TARGET_FORMULA_PASS={formula_passes}",
            f"CP56_CHILD_EXTENT_PASS={extent_passes}",
            f"CP56_FAILURE_ROWS={len(failures)}",
            "PER_TARGET_ROWS_JSONL",
        ]
        for record in records:
            lines.append(json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
        if failures:
            lines.extend(["", "FAILURE_ROWS_JSONL"])
            for record in failures:
                lines.append(json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
        lines.extend([
            "",
            "PROPERTYCOLLECTOR_AUDIT",
            "PROPERTYCOLLECTOR_ROW_JSON=" + json.dumps(pc, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
            "PROPERTYCOLLECTOR_STRUCTURAL_INTERPRETATION=UPSTREAM_UNLUA_PATTERN_MATCHES_EMPTY_NOEXPORT_USCRIPTSTRUCT_USED_AS_SYNTHETIC_FPROPERTY_OWNER",
            "PROPERTYCOLLECTOR_UPSTREAM_UNLUA_HEADER_COMMIT=" + UNLUA_COMMIT,
            "PROPERTYCOLLECTOR_UPSTREAM_UNLUA_HEADER_BLOB=" + UNLUA_HEADER_BLOB,
            "PROPERTYCOLLECTOR_UPSTREAM_UNLUA_REGISTRY_BLOB=" + UNLUA_REGISTRY_BLOB,
            "PROPERTYCOLLECTOR_UPSTREAM_SOURCE_VERSION_MATCH=NOT_ESTABLISHED",
            "PROPERTYCOLLECTOR_BOUNDS_EXCEPTION=STRONGLY_EXPLAINED_BY_SYNTHETIC_TRANSIENT_PROPERTIES_NOT_IN_EMPTY_STRUCT_STORAGE; EXACT_SHIPPED_UNLUA_COMMIT_UNVERIFIED",
            "",
            "ALIGNMENT_INTERPRETATION=+0x5C_IS_A_MINALIGNMENT_CANDIDATE",
            "STRUCTURE_SIZE_FORMULA=Align(PropertiesSize,MinAlignment)",
            f"CP56_CONSISTENCY_STATUS={'PASS' if all_pass else 'FAIL'}",
            f"CP56_STATUS={'PROPERTYCOLLECTOR_AND_STRUCT_ALIGNMENT_RECONCILED' if all_pass else 'PROPERTYCOLLECTOR_OR_ALIGNMENT_AUDIT_INCOMPLETE'}",
            "CORE_READS=0",
            "CORE_ACCESS=NO",
            "NEW_CORE_CAPTURE=NO",
            "LIVE_PROCESS_ACCESS=NO",
            "IDA_ACCESS=NO",
            "GAME_MEMORY_WRITES=NO",
            "SQLITE_OPEN_MODE=READ_ONLY",
            "SQLITE_QUERY_ONLY=1",
            "FPropertyLayoutValidated=NO",
            "UFUNCTION_STAGE=NOT_STARTED",
        ])
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"CP56_STATUS={'PROPERTYCOLLECTOR_AND_STRUCT_ALIGNMENT_RECONCILED' if all_pass else 'PROPERTYCOLLECTOR_OR_ALIGNMENT_AUDIT_INCOMPLETE'}")
        print(f"CP56_CONSISTENCY_STATUS={'PASS' if all_pass else 'FAIL'}")
        print(f"CP56_UNIQUE_STRUCT_TARGETS={len(records)}")
        print(f"CP56_STRUCTPROPERTY_REFERENCES={reference_rows_total}")
        print(f"CP56_TARGET_FORMULA_PASS={formula_passes}")
        print(f"CP56_CHILD_EXTENT_PASS={extent_passes}")
        print(f"PROPERTYCOLLECTOR_FIELDS={pc['field_count']}")
        print(f"PROPERTYCOLLECTOR_ALIGNMENT={pc['min_alignment_candidate']}")
        print(f"CP56_FAILURE_ROWS={len(failures)}")
        print(f"REPORT_PATH={output_path}")
        print(f"REPORT_BYTES={output_path.stat().st_size}")
        print(f"REPORT_SHA256={sha256_file(output_path)}")
        return 0 if all_pass else 1
    finally:
        db.close()


def run_self_tests():
    checks = [
        align_up(200, 16) == 208,
        align_up(113, 8) == 120,
        align_up(121, 8) == 128,
        align_up(1, 1) == 1,
        align_up(25, 8) == 32,
        power_of_two(16),
        power_of_two(1),
        not power_of_two(0),
        not power_of_two(6),
        git_blob_sha(b"hello") == "b6fc4c620b67d95f953a5c1c1230aaab5db5a1b0",
        as_int("0x10", "self-test") == 16,
        struct.unpack_from("<I", bytes.fromhex("0100000010000000"), 4)[0] == 16,
    ]
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    try:
        db.executescript("""
            CREATE TABLE sdk_property_ref (
                source_field_ref TEXT, slot_offset TEXT, target_address TEXT,
                target_name TEXT, validation_status TEXT, relation_kind TEXT,
                source_field_class TEXT
            );
            CREATE TABLE sdk_field (
                address TEXT, element_size_candidate INTEGER, owner_type_ref TEXT
            );
            INSERT INTO sdk_field VALUES ('0xF1', 208, '0xOWNER');
            INSERT INTO sdk_property_ref VALUES (
                '0xF1', '+0x70', '0xTARGET', 'TestStruct',
                'UOBJECT_REGISTRY_TARGET_VERIFIED',
                'REGISTRY_TYPE_REFERENCE', 'StructProperty'
            );
        """)
        query_rows = query_struct_references(db, "0xTARGET")
        checks.append(
            len(query_rows) == 1
            and query_rows[0]["element_size_candidate"] == 208
            and query_rows[0]["source_owner_type_ref"] == "0xOWNER"
        )
    finally:
        db.close()
    require(all(checks), f"CP56 self-test failures: {[i for i, ok in enumerate(checks, 1) if not ok]}")
    return len(checks)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("self-test")
    ap = sub.add_parser("audit")
    ap.add_argument("--cp49-report", required=True)
    ap.add_argument("--cp37-db", default=str(CP37_DEFAULT))
    ap.add_argument("--report", required=True)
    ap.add_argument("--tag", required=True)
    args = parser.parse_args()
    if args.command == "self-test":
        count = run_self_tests()
        print(f"CP56_SELF_TEST_CASES={count}")
        print("CP56_SELF_TEST=PASS")
        return 0
    return audit(
        Path(args.cp49_report).expanduser(),
        Path(args.cp37_db).expanduser(),
        Path(args.report).expanduser(),
        args.tag,
    )


if __name__ == "__main__":
    raise SystemExit(main())
