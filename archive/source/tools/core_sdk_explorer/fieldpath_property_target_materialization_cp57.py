#!/usr/bin/env python3
import argparse
import collections
import hashlib
import json
import sqlite3
import struct
import sys
import traceback
from pathlib import Path

import ffield_full_chain_validation_probe as cp15

cp14 = cp15.cp14
RUN_TAG = "UNSET"
REPORT = []

CP37_PATH = Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"
CP37_BYTES = 998_715_392
CP37_SHA256 = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP32_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP32_BYTES = 15_191_073
CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
EXPECTED_TYPES = 40_639
EXPECTED_FIELDS = 132_274
EXPECTED_REFS = 234_149
EXPECTED_FIELD_PATHS = 12
EXPECTED_UNIQUE_TARGETS = 3
POINTER_OFFSET = 0x70
# 31 non-None descriptor names observed in the CP15 full-chain report.
# The two base descriptors below were not present as ordinary ChildProperties nodes.
KNOWN_FFIELDCLASS_NAMES = {
    "ArrayProperty", "BoolProperty", "ByteProperty", "ClassProperty",
    "DelegateProperty", "DoubleProperty", "EnumProperty", "FieldPathProperty",
    "FloatProperty", "Int16Property", "Int64Property", "Int8Property",
    "IntProperty", "InterfaceProperty", "LazyObjectProperty", "MapProperty",
    "MulticastInlineDelegateProperty", "MulticastSparseDelegateProperty",
    "NameProperty", "ObjectProperty", "OptionalProperty", "SetProperty",
    "SoftClassProperty", "SoftObjectProperty", "StrProperty", "StructProperty",
    "TextProperty", "UInt16Property", "UInt32Property", "UInt64Property",
    "WeakObjectProperty",
}

# Candidate FFieldClass descriptor signatures observed for the two base names.
# The +0x08/+0x10 member interpretations remain candidates, not promoted offsets.
BASE_FFIELDCLASS_SIGNATURES = {
    "Field": (0x1, 0x1),
    "Property": (0x8000, 0x8001),
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_address(value, label="address"):
    if value is None:
        return None
    if isinstance(value, bool):
        raise RuntimeError(f"{label}: boolean is not an address")
    if isinstance(value, int):
        return value
    if not isinstance(value, str):
        raise RuntimeError(f"{label}: invalid type {type(value).__name__}")
    value = value.strip()
    if not value:
        return None
    try:
        return int(value, 0)
    except ValueError:
        return int(value, 10)


def parse_offset(value):
    if isinstance(value, bool):
        raise RuntimeError("Boolean is not a field offset")
    if isinstance(value, int):
        return value
    require(isinstance(value, str), "Field offset must be text or integer")
    text = value.strip().lower().replace("+", "")
    require(text.startswith("0x"), f"Unexpected field offset: {value!r}")
    return int(text, 16)


def address_text(value):
    return None if value is None else f"0x{value:X}"


def open_readonly(path):
    path = Path(path).expanduser()
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1,
            f"SQLite query_only is not enabled: {path}")
    return db


def verify_cp37(path):
    path = Path(path).expanduser()
    require(path.is_file(), f"CP37 database missing: {path}")
    require(path.stat().st_size == CP37_BYTES,
            f"CP37 size mismatch: {path.stat().st_size}")
    actual_sha = sha256_file(path)
    require(actual_sha == CP37_SHA256, f"CP37 SHA-256 mismatch: {actual_sha}")
    db = open_readonly(path)
    manifest = db.execute(
        "SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count "
        "FROM sdk_manifest WHERE singleton=1"
    ).fetchone()
    require(manifest is not None, "CP37 manifest row missing")
    require(manifest["schema_version"] == CP37_SCHEMA, "CP37 schema mismatch")
    require(manifest["source_sdk_sha256"] == CP32_SHA256,
            "CP37 source SDK SHA-256 provenance mismatch")
    require(manifest["source_sdk_bytes"] == CP32_BYTES,
            "CP37 source SDK byte-count provenance mismatch")
    require(manifest["property_reference_count"] == EXPECTED_REFS,
            "CP37 typed-reference manifest count mismatch")
    counts = {
        "sdk_type": db.execute("SELECT COUNT(*) FROM sdk_type").fetchone()[0],
        "sdk_field": db.execute("SELECT COUNT(*) FROM sdk_field").fetchone()[0],
        "sdk_property_ref": db.execute("SELECT COUNT(*) FROM sdk_property_ref").fetchone()[0],
    }
    require(counts == {
        "sdk_type": EXPECTED_TYPES,
        "sdk_field": EXPECTED_FIELDS,
        "sdk_property_ref": EXPECTED_REFS,
    }, f"CP37 table counts mismatch: {counts!r}")
    require(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok",
            "CP37 SQLite integrity_check failed")
    return db, actual_sha, counts


def validate_source_metadata(row, metadata):
    require(isinstance(metadata, dict), "FieldPathProperty source metadata must be an object")
    require(row["field_class"] == metadata.get("field_class"),
            f"FieldClass metadata mismatch at {row['address']}")
    if row["field_name"] is not None and metadata.get("name") is not None:
        require(row["field_name"] == metadata.get("name"),
                f"Field name metadata mismatch at {row['address']}")
    return True


def load_source_rows(db):
    rows = db.execute(
        "SELECT address,field_name,field_class,owner_type_ref,source_metadata_json "
        "FROM sdk_field WHERE field_class='FieldPathProperty' ORDER BY address"
    ).fetchall()
    require(len(rows) == EXPECTED_FIELD_PATHS,
            f"FieldPathProperty source count mismatch: {len(rows)}")
    result = []
    seen = set()
    for row in rows:
        source = parse_address(row["address"], "FieldPathProperty source")
        require(source and source not in seen, "Invalid or duplicate FieldPathProperty source")
        seen.add(source)
        metadata = json.loads(row["source_metadata_json"])
        validate_source_metadata(row, metadata)
        result.append({
            "source": source,
            "field_name": row["field_name"],
            "owner": parse_address(row["owner_type_ref"], "CP37 Owner"),
        })
    typed_ref_rows = db.execute(
        "SELECT slot_offset FROM sdk_property_ref WHERE source_field_class='FieldPathProperty'"
    ).fetchall()
    typed_refs = [row[0] for row in typed_ref_rows if parse_offset(row[0]) == POINTER_OFFSET]
    require(not typed_refs,
            f"FieldPathProperty +0x70 unexpectedly already exists as typed relation: {typed_refs!r}")
    return result


def base_fieldclass_signature_status(name, raw_id, raw_cast_flags):
    expected = BASE_FFIELDCLASS_SIGNATURES.get(name)
    if expected is None:
        return "NOT_APPLICABLE"
    if (raw_id, raw_cast_flags) == expected:
        return "MATCH"
    return "MISMATCH"


def is_known_fieldclass_descriptor_name(name, raw_id, raw_cast_flags):
    if name in KNOWN_FFIELDCLASS_NAMES:
        return True
    return base_fieldclass_signature_status(name, raw_id, raw_cast_flags) == "MATCH"


def decode_descriptor(space, address, blocks, current_block, current_cursor, name_cache):
    pointer_status = cp14.pointer_status(space, address)
    result = {
        "address": address_text(address),
        "pointer_status": pointer_status,
        "read_status": None,
        "name_id": None,
        "name_number_raw": None,
        "name": None,
        "name_status": None,
        "known_field_class_name": False,
        "fieldclass_base_signature_status": "NOT_DECODED",
        "fieldclass_id_candidate": None,
        "fieldclass_cast_flags_candidate": None,
        "descriptor_bytes_0x20": None,
        "raw_u64_at_0x08": None,
        "raw_u64_at_0x10": None,
        "raw_u64_at_0x18": None,
    }
    if pointer_status != "FILE_BACKED":
        result["read_status"] = "SKIPPED_NON_FILE_BACKED"
        return result
    raw, rr = cp14.read_exact(space, address, 0x20)
    if raw is None:
        result["read_status"] = rr.status
        return result
    name_id = struct.unpack_from("<I", raw, 0)[0]
    decoded = cp15.decode_name(
        space, name_id, blocks, current_block, current_cursor, name_cache
    )
    name = cp15.safe_name(decoded)
    raw_id = struct.unpack_from("<Q", raw, 8)[0]
    raw_cast_flags = struct.unpack_from("<Q", raw, 16)[0]
    base_signature_status = base_fieldclass_signature_status(
        name, raw_id, raw_cast_flags
    )
    result.update({
        "read_status": "OK",
        "name_id": name_id,
        "name_number_raw": struct.unpack_from("<I", raw, 4)[0],
        "name": name,
        "name_status": decoded["status"],
        "known_field_class_name": is_known_fieldclass_descriptor_name(
            name, raw_id, raw_cast_flags
        ),
        "fieldclass_base_signature_status": base_signature_status,
        "fieldclass_id_candidate": address_text(raw_id),
        "fieldclass_cast_flags_candidate": address_text(raw_cast_flags),
        "descriptor_bytes_0x20": raw.hex(),
        "raw_u64_at_0x08": address_text(raw_id),
        "raw_u64_at_0x10": address_text(raw_cast_flags),
        "raw_u64_at_0x18": address_text(struct.unpack_from("<Q", raw, 24)[0]),
    })
    return result


def self_test():
    require(parse_address("0x10D6EB710") == 0x10D6EB710, "Hex address parse test failed")
    require(parse_address(16) == 16, "Integer address parse test failed")
    require(parse_offset("+0x70") == 0x70, "Signed hex offset parse test failed")
    require(parse_offset("0x70") == 0x70, "Hex offset parse test failed")
    require(parse_address(None) is None, "Null pointer parse test failed")
    good_row = {
        "address": "0x10",
        "field_class": "FieldPathProperty",
        "field_name": "Property",
    }
    good_metadata = {"field_class": "FieldPathProperty", "name": "Property"}
    require(validate_source_metadata(good_row, good_metadata),
            "CP37 source metadata validation test failed")
    bad_class = dict(good_metadata, field_class="ObjectProperty")
    try:
        validate_source_metadata(good_row, bad_class)
    except RuntimeError:
        pass
    else:
        raise RuntimeError("Mismatched metadata FieldClass was not rejected")
    bad_name = dict(good_metadata, name="DifferentName")
    try:
        validate_source_metadata(good_row, bad_name)
    except RuntimeError:
        pass
    else:
        raise RuntimeError("Mismatched metadata FName was not rejected")
    require("FieldPathProperty" in KNOWN_FFIELDCLASS_NAMES,
            "FieldPathProperty descriptor-name set is incomplete")
    require("ObjectProperty" in KNOWN_FFIELDCLASS_NAMES,
            "ObjectProperty descriptor-name set is incomplete")
    require("Int16Property" in KNOWN_FFIELDCLASS_NAMES,
            "CP15 Int16Property descriptor name was omitted")
    require(len(KNOWN_FFIELDCLASS_NAMES) == 31,
            "Unexpected CP15 observed FFieldClass name count")
    require(base_fieldclass_signature_status("Field", 0x1, 0x1) == "MATCH",
            "Field base descriptor signature test failed")
    require(base_fieldclass_signature_status("Property", 0x8000, 0x8001) == "MATCH",
            "Property base descriptor signature test failed")
    require(base_fieldclass_signature_status("Field", 0x1, 0x0) == "MISMATCH",
            "Invalid Field base descriptor signature was accepted")
    require(base_fieldclass_signature_status("Property", 0x8000, 0x8000) == "MISMATCH",
            "Invalid Property base descriptor signature was accepted")
    require(is_known_fieldclass_descriptor_name("Field", 0x1, 0x1),
            "Valid Field base descriptor name was rejected")
    require(is_known_fieldclass_descriptor_name("Property", 0x8000, 0x8001),
            "Valid Property base descriptor name was rejected")
    require(not is_known_fieldclass_descriptor_name("Unknown", 0x1, 0x1),
            "Unknown descriptor name was accepted")
    print("CP57_SELF_TEST=PASS")
    print("CP57_SELF_TEST_CASES=16")


def run_audit(args):
    global RUN_TAG, REPORT
    RUN_TAG = args.tag
    report_path = Path(args.report).expanduser()
    require(not report_path.exists(), f"Refusing to overwrite report: {report_path}")
    db, db_sha, table_counts = verify_cp37(args.cp37_db)
    fd = None
    data = None
    try:
        source_rows = load_source_rows(db)
        REPORT = [
            "SILVER PALACE FIELDPATHPROPERTY +0x70 TARGET MATERIALIZATION — CP57",
            f"CP57_TAG={RUN_TAG}",
            "ROADMAP_ITEM=2_FField_FProperty",
            "MODE=OFFLINE_CP37_SQLITE_QUERY_ONLY_AND_TARGETED_EXISTING_CORE_READS",
            f"CP37_BYTES={Path(args.cp37_db).expanduser().stat().st_size}",
            f"CP37_SHA256={db_sha}",
            f"CP37_MANIFEST_COUNTS={table_counts!r}",
            f"FIELDPATHPROPERTY_SOURCE_ROWS={len(source_rows)}",
            "SOURCE_SCOPE=Only the 12 CP37 FieldPathProperty addresses, names and Owners",
            "TARGET_SCOPE=Values read directly at source+0x70 for those 12 known source addresses; target addresses are not taken from SQLite",
            "CP37_POINTER_SLOT_COVERAGE=NOT_EXPECTED; +0x70 is an opaque raw slot and is intentionally not required in candidate_pointer_targets",
            "CORE=Existing ~/sp.multikey.core opened read-only by the existing CP15 initializer",
            "POINTER_FOLLOWING=NO; no target tail pointer is followed",
            "LIVE_PROCESS=NO; NEW_CORE_CAPTURE=NO; IDA_ACCESS=NO; GAME_MEMORY_WRITE=NO",
        ]
        cp15.REPORT = REPORT
        cp14.REPORT = REPORT
        fd, data, space, objects, groups, chunks, blocks, current_block, current_cursor = cp15.initialize_core()
        REPORT.extend([
            f"CORE_EXPECTED_BYTES={cp14.EXPECTED_CORE_BYTES}",
            f"CORE_SEGMENTS={len(space.segments)}",
            f"CORE_INITIAL_READ_REQUESTS={space.read_requests}",
            f"UOBJECT_REGISTRY_OBJECTS={len(objects)}",
            f"FNAME_CURRENT_BLOCK={current_block}",
            f"FNAME_CURRENT_CURSOR=0x{current_cursor:X}",
        ])
        name_cache = {}
        descriptor_cache = {}
        source_records = []
        source_failures = []
        source_slot_reads = 0
        source_nonzero_pointers = 0
        target_references = collections.defaultdict(list)

        for row in source_rows:
            source = row["source"]
            field, status = cp15.read_field(
                space, source, objects, source, blocks, current_block,
                current_cursor, name_cache, descriptor_cache
            )
            record = {
                "source_address": address_text(source),
                "field_name_cp37": row["field_name"],
                "owner_cp37": address_text(row["owner"]),
                "raw_slot_offset": "+0x70",
                "field_header_status": status,
            }
            source_failed = False
            if field is None:
                source_failed = True
            else:
                record.update({
                    "field_class_from_header": field["class_name"],
                    "field_class_name_status": field["class_name_status"],
                    "field_name_from_header": field["name"],
                    "field_name_status": field["name_status"],
                    "field_class_descriptor_address": address_text(field["class_pointer"]),
                    "owner_tag": field["owner_tag"],
                    "owner_pointer_from_header": address_text(field["owner_pointer"]),
                    "owner_pointer_status": field["owner_pointer_status"],
                    "field_header_hex": field["raw"].hex(),
                    "source_fieldclass_descriptor_hex": field["class_descriptor_raw"],
                })
                if field["class_name"] != "FieldPathProperty":
                    source_failed = True
                if field["class_name_status"] != "OK" or field["name_status"] != "OK":
                    source_failed = True
                if row["field_name"] is not None and field["name"] != row["field_name"]:
                    source_failed = True
                if row["owner"] is not None and (
                    field["owner_tag"] != 1 or field["owner_pointer"] != row["owner"]
                ):
                    source_failed = True

            raw, rr = cp14.read_exact(space, source + POINTER_OFFSET, 8)
            if raw is None:
                record["raw_slot_read_status"] = rr.status
                source_failed = True
            else:
                pointer = struct.unpack("<Q", raw)[0]
                source_slot_reads += 1
                record["raw_slot_qword_hex"] = raw.hex()
                record["raw_target_pointer"] = address_text(pointer)
                record["raw_slot_read_status"] = "OK"
                if pointer == 0:
                    record["raw_target_status"] = "NULL"
                    source_failed = True
                else:
                    source_nonzero_pointers += 1
                    target_references[pointer].append(record["source_address"])
                    record["raw_target_status"] = cp14.pointer_status(space, pointer)
            record["source_validation_pass"] = not source_failed
            if source_failed:
                source_failures.append(record)
            source_records.append(record)

        targets = sorted(target_references)
        canonical_matches = set()
        type_matches = set()
        if targets:
            placeholders = ",".join("?" for _ in targets)
            canonical_query = db.execute(
                f"SELECT address FROM sdk_field WHERE address IN ({placeholders})",
                tuple(address_text(value) for value in targets)
            ).fetchall()
            canonical_matches = {parse_address(row[0]) for row in canonical_query}
            type_query = db.execute(
                f"SELECT address FROM sdk_type WHERE address IN ({placeholders})",
                tuple(address_text(value) for value in targets)
            ).fetchall()
            type_matches = {parse_address(row[0]) for row in type_query}

        target_descriptors = []
        target_failures = []
        for target in targets:
            descriptor = decode_descriptor(
                space, target, blocks, current_block, current_cursor, name_cache
            )
            descriptor["referencing_source_addresses"] = sorted(target_references[target])
            descriptor["is_uobject_registry_entry"] = target in objects
            descriptor["is_cp37_canonical_ffield"] = target in canonical_matches
            descriptor["is_cp37_exported_type"] = target in type_matches
            if (
                descriptor["pointer_status"] != "FILE_BACKED"
                or descriptor["read_status"] != "OK"
                or descriptor["name_status"] != "OK"
                or not descriptor["name"]
                or not descriptor["known_field_class_name"]
                or descriptor["is_uobject_registry_entry"]
                or descriptor["is_cp37_canonical_ffield"]
                or descriptor["is_cp37_exported_type"]
            ):
                target_failures.append(descriptor)
            target_descriptors.append(descriptor)

        descriptor_name_counts = collections.Counter(
            row["name"] for row in target_descriptors if row["name"]
        )
        descriptor_passes = sum(
            1 for row in target_descriptors
            if row["pointer_status"] == "FILE_BACKED"
            and row["read_status"] == "OK"
            and row["name_status"] == "OK"
            and row["name"]
            and row["known_field_class_name"]
            and not row["is_uobject_registry_entry"]
            and not row["is_cp37_canonical_ffield"]
            and not row["is_cp37_exported_type"]
        )
        source_complete = (
            len(source_rows) == EXPECTED_FIELD_PATHS
            and source_slot_reads == EXPECTED_FIELD_PATHS
            and source_nonzero_pointers == EXPECTED_FIELD_PATHS
            and not source_failures
        )
        target_complete = (
            len(targets) == EXPECTED_UNIQUE_TARGETS
            and descriptor_passes == EXPECTED_UNIQUE_TARGETS
            and not target_failures
        )
        read_count = space.read_requests
        REPORT.extend([
            "",
            "SOURCE_FIELDPATHPROPERTY_ROWS_JSONL",
        ])
        for record in source_records:
            REPORT.append(json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
        REPORT.extend([
            "",
            "TARGET_FFIELDCLASS_DESCRIPTOR_ROWS_JSONL",
        ])
        for record in target_descriptors:
            REPORT.append(json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
        REPORT.extend([
            "",
            "CP57_SUMMARY",
            f"CP57_SOURCE_FIELDS_VALIDATED={len(source_rows)-len(source_failures)}",
            f"CP57_SOURCE_FAILURE_ROWS={len(source_failures)}",
            f"CP57_SOURCE_SLOT_READS_OK={source_slot_reads}",
            f"CP57_SOURCE_NONZERO_POINTERS={source_nonzero_pointers}",
            f"CP57_UNIQUE_TARGETS={len(targets)}",
            f"CP57_TARGET_DESCRIPTORS_KNOWN_FFIELDCLASS={descriptor_passes}",
            f"CP57_TARGET_BASE_CLASS_CANDIDATES={sum(1 for row in target_descriptors if row['fieldclass_base_signature_status'] == 'MATCH')}",
            "CP57_FFIELDCLASS_NAME_EVIDENCE=CP15_31_OBSERVED_NAMES_PLUS_TWO_BASE_SIGNATURES",
            f"CP57_TARGET_DESCRIPTOR_NAME_HISTOGRAM={dict(sorted(descriptor_name_counts.items()))!r}",
            f"CP57_TARGETS_IN_CP37_CANONICAL_FFIELD_INDEX={len(canonical_matches)}",
            f"CP57_TARGETS_IN_CP37_EXPORTED_TYPE_INDEX={len(type_matches)}",
            f"CP57_TARGETS_IN_UOBJECT_REGISTRY={sum(1 for row in target_descriptors if row['is_uobject_registry_entry'])}",
            f"CP57_FAILURE_ROWS={len(source_failures)+len(target_failures)}",
            "CP57_PROPERTYCLASS_INTERPRETATION=SUPPORTED_CANDIDATE_ONLY; API MEMBER NAME NOT PROMOTED",
            "FPropertyLayoutValidated=NO",
            "UFUNCTION_STAGE=NOT_STARTED",
            f"CORE_READ_REQUESTS_TOTAL={read_count}",
            f"CORE_READ_FAILURES={space.read_failures}",
            f"CORE_BYTES_RETURNED={space.bytes_returned}",
            "CORE_ACCESS=READ_ONLY",
            "CORE_MODIFIED=NO; NEW_CORE_CAPTURE=NO; PROCESS_ATTACHED=NO",
            "LIVE_MEMORY_READ=NO; GAME_MEMORY_WRITTEN=NO; IDA_CHANGED=NO",
        ])
        final_pass = source_complete and target_complete
        if source_failures or target_failures or not final_pass:
            REPORT.extend(["", "FAILURE_ROWS_JSONL"])
            for record in source_failures:
                REPORT.append(json.dumps({"kind": "SOURCE", **record}, ensure_ascii=False, sort_keys=True))
            for record in target_failures:
                REPORT.append(json.dumps({"kind": "TARGET", **record}, ensure_ascii=False, sort_keys=True))
        report_text = "\n".join(REPORT) + "\n"
        report_path.write_text(report_text, encoding="utf-8")
        print(report_text, end="")
        print(f"REPORT_PATH={report_path}")
        print(f"REPORT_BYTES={report_path.stat().st_size}")
        print(f"REPORT_SHA256={sha256_file(report_path)}")
        print(f"CP57_CONSISTENCY_STATUS={'PASS' if final_pass else 'FAIL'}")
        print(f"CP57_STATUS={'FIELD_PATHPROPERTY_PLUS_0X70_FFIELDCLASS_TARGETS_VALIDATED' if final_pass else 'INCOMPLETE_OR_FAILED'}")
        return 0 if final_pass else 1
    finally:
        if data is not None:
            data.close()
        if fd is not None:
            import os
            os.close(fd)
        db.close()


def main():
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    test_parser = subparsers.add_parser("self-test")
    audit_parser = subparsers.add_parser("audit")
    audit_parser.add_argument("--cp37-db", default=str(CP37_PATH))
    audit_parser.add_argument("--report", required=True)
    audit_parser.add_argument("--tag", required=True)
    args = parser.parse_args()
    if args.command == "self-test":
        self_test()
        return 0
    if args.command == "audit":
        try:
            return run_audit(args)
        except Exception as exc:
            print(f"CP57_ERROR={type(exc).__name__}: {exc}", file=sys.stderr)
            traceback.print_exc()
            report_path = Path(args.report).expanduser()
            if not report_path.exists():
                report_path.write_text(
                    "\n".join([
                        "SILVER PALACE FIELDPATHPROPERTY +0x70 TARGET MATERIALIZATION — CP57",
                        f"CP57_TAG={args.tag}",
                        "CP57_STATUS=AUDIT_FAILED",
                        f"ERROR={type(exc).__name__}: {exc}",
                        "FPropertyLayoutValidated=NO",
                        "CORE_ACCESS=READ_ONLY_OR_NOT_STARTED",
                        "NEW_CORE_CAPTURE=NO; LIVE_PROCESS=NO; IDA_ACCESS=NO; GAME_MEMORY_WRITE=NO",
                    ]) + "\n",
                    encoding="utf-8",
                )
            return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
