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

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ffield_full_chain_validation_probe as cp15
import ffield_property_layout_candidate_validation_probe as cp18

cp14 = cp15.cp14

CORE_BYTES = 11_733_532_672
CP37_SIZE = 998_715_392
CP37_SHA256 = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP37_SIDECAR_SHA256 = "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673"
CP38_SIZE = 53_800_960
CP38_SHA256 = "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd"
CP32_SIZE = 15_191_073
CP32_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
CP38_SCHEMA = "silver-palace-core-sdk-nested-ffield/1"
EXPECTED_TYPES = 40_639
EXPECTED_FIELDS = 132_274
EXPECTED_REFS = 234_149
EXPECTED_NESTED = 10_784
EXPECTED_NESTED_REFS = 10_784
EXPECTED_NESTED_ENUM = 405
EXPECTED_NESTED_BYTE = 139
EXPECTED_NESTED_ENUM_NON_NULL = 405
EXPECTED_NESTED_BYTE_NON_NULL = 45
EXPECTED_NESTED_BYTE_NULL = 94
POINTER_OFFSETS = {
    "EnumProperty": 0x78,
    "ByteProperty": 0x70,
}
REPORT = []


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


def verify_db_file(path, expected_size, expected_sha, label):
    path = Path(path).expanduser()
    require(path.is_file(), f"{label} missing: {path}")
    require(path.stat().st_size == expected_size,
            f"{label} size mismatch: {path.stat().st_size}")
    actual = sha256_file(path)
    require(actual == expected_sha, f"{label} SHA-256 mismatch: {actual}")
    return actual


def verify_manifests(db37, db38):
    m37 = db37.execute(
        "SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count "
        "FROM sdk_manifest WHERE singleton=1"
    ).fetchone()
    require(m37 is not None and m37["schema_version"] == CP37_SCHEMA,
            "CP37 manifest/schema mismatch")
    require(m37["source_sdk_sha256"] == CP32_SHA256 and
            m37["source_sdk_bytes"] == CP32_SIZE, "CP37 CP32 provenance mismatch")
    require(m37["property_reference_count"] == EXPECTED_REFS,
            "CP37 reference count mismatch")

    m38 = db38.execute(
        "SELECT schema_version,cp32_sha256,cp37_sha256,nested_field_count,nested_relation_count "
        "FROM sdk_nested_manifest WHERE singleton=1"
    ).fetchone()
    require(m38 is not None and m38["schema_version"] == CP38_SCHEMA,
            "CP38 manifest/schema mismatch")
    require(m38["cp32_sha256"] == CP32_SHA256, "CP38 CP32 provenance mismatch")
    require(m38["cp37_sha256"] == CP37_SIDECAR_SHA256,
            "CP38 CP37 sidecar provenance mismatch")
    require(m38["nested_field_count"] == EXPECTED_NESTED and
            m38["nested_relation_count"] == EXPECTED_NESTED_REFS,
            "CP38 nested population mismatch")

    counts = {
        "sdk_type": db37.execute("SELECT COUNT(*) FROM sdk_type").fetchone()[0],
        "sdk_field": db37.execute("SELECT COUNT(*) FROM sdk_field").fetchone()[0],
        "sdk_property_ref": db37.execute("SELECT COUNT(*) FROM sdk_property_ref").fetchone()[0],
        "sdk_nested_ffield": db38.execute("SELECT COUNT(*) FROM sdk_nested_ffield").fetchone()[0],
        "sdk_nested_ffield_relation": db38.execute(
            "SELECT COUNT(*) FROM sdk_nested_ffield_relation"
        ).fetchone()[0],
    }
    expected = {
        "sdk_type": EXPECTED_TYPES,
        "sdk_field": EXPECTED_FIELDS,
        "sdk_property_ref": EXPECTED_REFS,
        "sdk_nested_ffield": EXPECTED_NESTED,
        "sdk_nested_ffield_relation": EXPECTED_NESTED_REFS,
    }
    require(counts == expected, f"CP37/CP38 table-count mismatch: {counts!r}")
    require(db37.execute("PRAGMA integrity_check").fetchone()[0] == "ok",
            "CP37 integrity check failed")
    require(db38.execute("PRAGMA integrity_check").fetchone()[0] == "ok",
            "CP38 integrity check failed")
    return counts


def get_slot(metadata, key, offset):
    rows = metadata.get(key)
    if not isinstance(rows, list):
        return None
    for item in rows:
        if not isinstance(item, dict):
            continue
        try:
            if isinstance(item.get("offset"), str) and item["offset"].startswith("+0x"):
                if int(item["offset"][3:], 16) == offset:
                    return item
        except (ValueError, TypeError):
            continue
    return None


def saved_slot_comparison(slot, pointer):
    if slot is None:
        return {"status": "SAVED_SLOT_MISSING", "saved_address": None, "matches": None}
    saved = parse_address(slot.get("address"), "CP38 saved pointer")
    if saved is None:
        return {
            "status": slot.get("status") or "SAVED_SLOT_ADDRESS_MISSING",
            "saved_address": None,
            "matches": None,
        }
    return {
        "status": slot.get("status") or "NO_SAVED_STATUS",
        "saved_address": address_text(saved),
        "matches": pointer is not None and saved == pointer,
    }


def classify_target(pointer, objects, canonical_fields, nested_fields, exported_types, status):
    if pointer is None or pointer == 0:
        return "NULL"
    if pointer in objects:
        return "UENUM_REGISTRY" if objects[pointer].get("class_type") == "Enum" else "UOBJECT_OTHER_CLASS"
    if pointer in canonical_fields:
        return "CANONICAL_FFIELD_UNEXPECTED"
    if pointer in nested_fields:
        return "NESTED_FFIELD_UNEXPECTED"
    if pointer in exported_types:
        return "EXPORTED_REFLECTION_TYPE_UNEXPECTED"
    if status == "FILE_BACKED":
        return "FILE_BACKED_UNRESOLVED"
    return status or "UNRESOLVED"


def compare_saved_uobject(saved, current):
    if saved is None:
        return "SAVED_UOBJECT_MISSING"
    if current is None:
        return "CURRENT_UOBJECT_MISSING"
    keys = ("va", "name", "class_type", "class_name", "outer_name", "index")
    for key in keys:
        left = saved.get(key)
        right = current.get(key)
        if key == "va":
            try:
                left = parse_address(left, "saved UObject VA")
                right = parse_address(right, "current UObject VA")
            except Exception:
                return "MISMATCH"
        if left != right:
            return "MISMATCH"
    return "MATCH"


def load_source_rows(db38):
    rows = [dict(row) for row in db38.execute(
        "SELECT address,field_name,field_class,owner_parent_field_ref,source_metadata_json "
        "FROM sdk_nested_ffield WHERE field_class IN ('EnumProperty','ByteProperty') "
        "ORDER BY field_class,address"
    )]
    enums = [row for row in rows if row["field_class"] == "EnumProperty"]
    bytes_ = [row for row in rows if row["field_class"] == "ByteProperty"]
    require(len(enums) == EXPECTED_NESTED_ENUM,
            f"Nested EnumProperty population mismatch: {len(enums)}")
    require(len(bytes_) == EXPECTED_NESTED_BYTE,
            f"Nested ByteProperty population mismatch: {len(bytes_)}")
    return rows, enums, bytes_


def load_indexes(db37, db38):
    canonical = {
        parse_address(row["address"], "canonical FField address")
        for row in db37.execute("SELECT address FROM sdk_field")
    }
    nested = {
        parse_address(row["address"], "nested FField address")
        for row in db38.execute("SELECT address FROM sdk_nested_ffield")
    }
    types = {
        parse_address(row["address"], "exported Reflection type address")
        for row in db37.execute("SELECT address FROM sdk_type")
    }
    require(None not in canonical and 0 not in canonical, "Invalid canonical FField address index")
    require(None not in nested and 0 not in nested, "Invalid nested FField address index")
    require(None not in types and 0 not in types, "Invalid exported type address index")
    return canonical, nested, types


def object_summary(pointer, objects):
    if pointer not in objects:
        return None
    return cp18.object_meta(pointer, objects)


def self_test():
    require(parse_address("0x10") == 16, "Hex address parse failed")
    require(parse_address("16") == 16, "Decimal address parse failed")
    require(parse_address(None) is None, "NULL address parse failed")
    require(get_slot({"pointer_slots_raw": [
        {"offset": "+0x78", "address": "0x1234", "status": "FILE_BACKED"}
    ]}, "pointer_slots_raw", 0x78)["address"] == "0x1234",
        "CP38 +0x78 slot lookup failed")
    require(get_slot({"pointer_slots_raw": [
        {"offset": "+0x70", "address": "0x1234"}
    ]}, "pointer_slots_raw", 0x78) is None,
        "Wrong slot offset was accepted")
    require(saved_slot_comparison(
        {"address": "0x1234", "status": "FILE_BACKED"}, 0x1234
    )["matches"] is True, "Saved pointer match failed")
    require(saved_slot_comparison(
        {"address": "0x1235", "status": "FILE_BACKED"}, 0x1234
    )["matches"] is False, "Saved pointer mismatch was not detected")
    require(saved_slot_comparison(
        {"address": "0x0", "status": "NULL"}, 0
    )["matches"] is True, "Saved NULL comparison failed")
    objects = {
        0x1000: {"class_type": "Enum"},
        0x2000: {"class_type": "Class"},
    }
    require(classify_target(0x1000, objects, set(), set(), set(), "FILE_BACKED") ==
            "UENUM_REGISTRY", "UEnum identity classification failed")
    require(classify_target(0x2000, objects, set(), set(), set(), "FILE_BACKED") ==
            "UOBJECT_OTHER_CLASS", "Other UObject classification failed")
    require(classify_target(0x3000, {}, {0x3000}, set(), set(), "FILE_BACKED") ==
            "CANONICAL_FFIELD_UNEXPECTED", "Canonical FField fallback failed")
    require(classify_target(0x4000, {}, set(), {0x4000}, set(), "FILE_BACKED") ==
            "NESTED_FFIELD_UNEXPECTED", "Nested FField fallback failed")
    require(classify_target(0x5000, {}, set(), set(), {0x5000}, "FILE_BACKED") ==
            "EXPORTED_REFLECTION_TYPE_UNEXPECTED", "SDK type fallback failed")
    require(classify_target(0x6000, {}, set(), set(), set(), "FILE_BACKED") ==
            "FILE_BACKED_UNRESOLVED", "File-backed unresolved classification failed")
    require(classify_target(0x7000, {}, set(), set(), set(), "UNMAPPED") == "UNMAPPED",
            "Unmapped classification failed")
    require(classify_target(0, {}, set(), set(), set(), "NULL") == "NULL",
            "NULL classification failed")
    saved = {"va": "0x1000", "name": "EExample", "class_type": "Enum",
             "class_name": "Enum", "outer_name": "/Script/Test", "index": 10}
    current = dict(saved)
    require(compare_saved_uobject(saved, current) == "MATCH",
            "Saved UObject identity match failed")
    current["name"] = "EDifferent"
    require(compare_saved_uobject(saved, current) == "MISMATCH",
            "Saved UObject identity mismatch was not detected")
    require(compare_saved_uobject(None, None) == "SAVED_UOBJECT_MISSING",
            "Missing saved UObject identity was not detected")
    print("CP52_SELF_TEST=PASS")
    print("CP52_SELF_TEST_CASES=15")


def run_audit(args):
    global REPORT
    report_path = Path(args.report).expanduser()
    require(not report_path.exists(), f"Refusing to overwrite report: {report_path}")
    p37 = Path(args.cp37_db).expanduser()
    p38 = Path(args.cp38_db).expanduser()
    sha37 = verify_db_file(p37, CP37_SIZE, CP37_SHA256, "CP37 SQLite")
    sha38 = verify_db_file(p38, CP38_SIZE, CP38_SHA256, "CP38 SQLite")
    db37 = open_readonly(p37)
    db38 = open_readonly(p38)
    fd = None
    data = None
    try:
        counts = verify_manifests(db37, db38)
        source_rows, enum_rows, byte_rows = load_source_rows(db38)
        canonical_fields, nested_fields, exported_types = load_indexes(db37, db38)
        REPORT = [
            "SILVER PALACE NESTED ENUM/BYTE UOBJECT REFERENCE VALIDATION — CP52",
            f"CP52_TAG={args.tag}",
            "ROADMAP_ITEM=2_FField_FProperty",
            "CP52_MODE=TARGETED_READ_ONLY_EXISTING_CORE",
            f"CP37_SQLITE={p37} BYTES={p37.stat().st_size} SHA256={sha37}",
            f"CP38_SQLITE={p38} BYTES={p38.stat().st_size} SHA256={sha38}",
            f"CP37_CP38_COUNTS={counts!r}",
            f"CANONICAL_FFIELD_INDEX={len(canonical_fields)}",
            f"NESTED_FFIELD_INDEX={len(nested_fields)}",
            f"EXPORTED_REFLECTION_TYPE_INDEX={len(exported_types)}",
            f"NESTED_ENUMPROPERTY_SOURCES={len(enum_rows)}",
            f"NESTED_BYTEPROPERTY_SOURCES={len(byte_rows)}",
            "SOURCE_SCOPE=CP38 nested EnumProperty +0x78 and ByteProperty +0x70 only",
            "SOURCE_QWORD_READ=Exactly one qword per known source field and configured slot",
            "TARGET_FOLLOWING=No target object fields are read; identities are checked against the exact existing UObject registry",
            "CORE_ACCESS=Existing ~/sp.multikey.core via read-only mmap",
            "LIVE_PROCESS=NO; NEW_CORE_CAPTURE=NO; IDA_ACCESS=NO; GAME_MEMORY_WRITE=NO",
        ]

        cp15.REPORT = REPORT
        cp14.REPORT = REPORT
        cp18.REPORT = REPORT
        fd, data, space, objects, groups, chunks, blocks, current_block, current_cursor = cp15.initialize_core()
        cp14.verify_registry_items(space, groups, chunks)
        REPORT.append(f"UOBJECT_REGISTRY_OBJECTS={len(objects)}")
        REPORT.append(f"CORE_EXPECTED_BYTES={CORE_BYTES}")

        source_records = []
        target_references = collections.defaultdict(list)
        read_status_counts = collections.Counter()
        saved_slot_status_counts = collections.Counter()
        saved_slot_match_counts = collections.Counter()
        per_population = collections.defaultdict(collections.Counter)
        target_identity_counts = collections.Counter()
        target_class_type_counts = collections.Counter()
        saved_uobject_match_counts = collections.Counter()

        for row in source_rows:
            population = row["field_class"]
            offset = POINTER_OFFSETS[population]
            source_address = parse_address(row["address"], "nested source address")
            require(source_address is not None and source_address != 0,
                    "Invalid nested source address")
            metadata = json.loads(row["source_metadata_json"])
            require(isinstance(metadata, dict), "Nested source metadata is not an object")
            slot = get_slot(metadata, "pointer_slots_raw", offset)

            raw, rr = cp14.read_exact(space, source_address + offset, 8)
            pointer = struct.unpack("<Q", raw)[0] if raw is not None else None
            read_status = "OK" if raw is not None else rr.status
            saved_comparison = saved_slot_comparison(slot, pointer)
            saved_uobject = slot.get("uobject") if isinstance(slot, dict) else None

            target_status = (
                cp14.pointer_status(space, pointer)
                if pointer is not None and pointer != 0 else
                "NULL" if pointer == 0 else "NOT_READ"
            )
            identity = classify_target(
                pointer, objects, canonical_fields, nested_fields, exported_types, target_status
            )
            current_uobject = object_summary(pointer, objects) if pointer not in (None, 0) else None
            saved_identity_status = compare_saved_uobject(saved_uobject, current_uobject)

            record = {
                "population": population,
                "source_address": address_text(source_address),
                "source_name": row["field_name"],
                "source_class": population,
                "owner_parent_field_ref": row["owner_parent_field_ref"],
                "slot_offset": f"+0x{offset:X}",
                "read_status": read_status,
                "raw_qword_hex": raw.hex() if raw is not None else None,
                "target_address": address_text(pointer) if pointer not in (None, 0) else None,
                "target_pointer_status": target_status,
                "saved_slot": {
                    "status": slot.get("status") if isinstance(slot, dict) else "SAVED_SLOT_MISSING",
                    "address": slot.get("address") if isinstance(slot, dict) else None,
                    "matches_direct_read": saved_comparison["matches"],
                    "saved_uobject": saved_uobject,
                    "saved_uobject_identity_comparison": saved_identity_status,
                },
                "target_identity": identity,
                "target_uobject": current_uobject,
            }
            source_records.append(record)
            read_status_counts[read_status] += 1
            saved_slot_status_counts[saved_comparison["status"]] += 1
            saved_slot_match_counts[str(saved_comparison["matches"])] += 1
            per_population[population]["SOURCES"] += 1
            per_population[population][f"READ_{read_status}"] += 1
            if pointer in (None, 0):
                per_population[population]["NULL"] += 1
            else:
                per_population[population]["NON_NULL"] += 1
                target_references[pointer].append(record)
            target_identity_counts[identity] += 1
            if current_uobject:
                target_class_type_counts[current_uobject["class_type"] or "<NULL>"] += 1
                saved_uobject_match_counts[saved_identity_status] += 1

        target_records = []
        for pointer in sorted(target_references):
            refs = target_references[pointer]
            detail = object_summary(pointer, objects)
            target_records.append({
                "target_address": address_text(pointer),
                "reference_count": len(refs),
                "source_populations": dict(sorted(collections.Counter(
                    row["population"] for row in refs
                ).items())),
                "source_addresses": sorted(row["source_address"] for row in refs),
                "target_pointer_status": cp14.pointer_status(space, pointer),
                "target_identity": classify_target(
                    pointer, objects, canonical_fields, nested_fields, exported_types,
                    cp14.pointer_status(space, pointer)
                ),
                "uobject": detail,
            })

        enum_sources = [r for r in source_records if r["population"] == "EnumProperty"]
        byte_sources = [r for r in source_records if r["population"] == "ByteProperty"]
        enum_valid = (
            len(enum_sources) == EXPECTED_NESTED_ENUM
            and all(r["read_status"] == "OK" and r["target_identity"] == "UENUM_REGISTRY"
                    and r["saved_slot"]["matches_direct_read"] is True
                    and r["saved_slot"]["saved_uobject_identity_comparison"] == "MATCH"
                    for r in enum_sources)
        )
        byte_nonnull = [r for r in byte_sources if r["target_address"] is not None]
        byte_null = [r for r in byte_sources if r["target_address"] is None]
        byte_valid = (
            len(byte_sources) == EXPECTED_NESTED_BYTE
            and len(byte_nonnull) == EXPECTED_NESTED_BYTE_NON_NULL
            and len(byte_null) == EXPECTED_NESTED_BYTE_NULL
            and all(r["read_status"] == "OK" and r["target_identity"] == "UENUM_REGISTRY"
                    and r["saved_slot"]["matches_direct_read"] is True
                    and r["saved_slot"]["saved_uobject_identity_comparison"] == "MATCH"
                    for r in byte_nonnull)
            and all(r["read_status"] == "OK" and r["target_identity"] == "NULL"
                    and r["saved_slot"]["matches_direct_read"] is True
                    for r in byte_null)
        )

        REPORT.extend([
            "",
            "SOURCE RECONCILIATION SUMMARY",
            f"SOURCE_ROWS={len(source_records)}",
            f"SOURCE_READ_STATUS_COUNTS={dict(sorted(read_status_counts.items()))!r}",
            f"SAVED_SLOT_STATUS_COUNTS={dict(sorted(saved_slot_status_counts.items()))!r}",
            f"SAVED_SLOT_MATCH_COUNTS={dict(sorted(saved_slot_match_counts.items()))!r}",
            f"PER_POPULATION_COUNTS={{{', '.join(repr(k)+': '+repr(dict(v)) for k,v in sorted(per_population.items()))}}}",
            "",
            "TARGET IDENTITY SUMMARY",
            f"UNIQUE_NON_NULL_TARGETS={len(target_records)}",
            f"NON_NULL_TARGET_REFERENCES={sum(len(v) for v in target_references.values())}",
            f"TARGET_IDENTITY_COUNTS={dict(sorted(target_identity_counts.items()))!r}",
            f"TARGET_UOBJECT_CLASS_TYPE_COUNTS={dict(sorted(target_class_type_counts.items()))!r}",
            f"SAVED_UOBJECT_IDENTITY_COMPARISON_COUNTS={dict(sorted(saved_uobject_match_counts.items()))!r}",
            f"NESTED_ENUMPROPERTY_PLUS_0x78_UENUM_IDENTITY_VALIDATED={'YES' if enum_valid else 'NO'}",
            f"NESTED_BYTEPROPERTY_PLUS_0x70_UENUM_IDENTITY_VALIDATED={'YES' if byte_valid else 'NO'}",
        ])
        for record in source_records:
            REPORT.append("SOURCE_ROW=" + json.dumps(
                record, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ))
        for record in target_records:
            REPORT.append("TARGET_ROW=" + json.dumps(
                record, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ))
        REPORT.extend([
            "",
            "FINAL COUNTERS",
            f"CORE_READ_REQUESTS={space.read_requests}",
            f"CORE_READ_SUCCESSES={space.read_successes}",
            f"CORE_READ_FAILURES={space.read_failures}",
            f"CORE_BYTES_RETURNED={space.bytes_returned}",
            "CoreAccess=read-only",
            "CoreModified=NO",
            "NewCoreCapture=NO",
            "ProcessAttached=NO",
            "LiveMemoryRead=NO",
            "GameMemoryWritten=NO",
            "IDAChanged=NO",
            "SecondaryPointersFollowed=NO",
            "FPropertyLayoutValidated=NO",
            "CP52_STATUS=COMPLETE",
        ])
    finally:
        if data is not None:
            data.close()
        if fd is not None:
            import os
            os.close(fd)
        db37.close()
        db38.close()

    report_path.write_text("\n".join(REPORT) + "\n", encoding="utf-8")
    print("CP52_STATUS=COMPLETE")
    print(f"CP52_TAG={args.tag}")
    print(f"NESTED_ENUMPROPERTY_SOURCES={EXPECTED_NESTED_ENUM}")
    print(f"NESTED_BYTEPROPERTY_SOURCES={EXPECTED_NESTED_BYTE}")
    print(f"UNIQUE_NON_NULL_TARGETS={len(target_records)}")
    print(f"TARGET_IDENTITY_COUNTS={dict(sorted(target_identity_counts.items()))!r}")
    print(f"NESTED_ENUMPROPERTY_PLUS_0x78_UENUM_IDENTITY_VALIDATED={'YES' if enum_valid else 'NO'}")
    print(f"NESTED_BYTEPROPERTY_PLUS_0x70_UENUM_IDENTITY_VALIDATED={'YES' if byte_valid else 'NO'}")
    print(f"REPORT_PATH={report_path}")
    print(f"REPORT_BYTES={report_path.stat().st_size}")
    print(f"REPORT_SHA256={sha256_file(report_path)}")


def main():
    parser = argparse.ArgumentParser(description="Validate nested EnumProperty/ByteProperty UEnum references")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("self-test")
    audit = sub.add_parser("audit")
    audit.add_argument("--cp37-db", default=str(
        Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"
    ))
    audit.add_argument("--cp38-db", default=str(
        Path.home() / "SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite"
    ))
    audit.add_argument("--report", required=True)
    audit.add_argument("--tag", required=True)
    args = parser.parse_args()
    if args.command == "self-test":
        self_test()
    elif args.command == "audit":
        try:
            run_audit(args)
        except Exception as exc:
            failure = REPORT + [
                "",
                "CP52_STATUS=FAILED",
                "FPropertyLayoutValidated=NO",
                f"ERROR={type(exc).__name__}: {exc}",
                "TRACEBACK:",
                traceback.format_exc().rstrip(),
                "CoreAccess=read-only",
                "CoreModified=NO",
                "NewCoreCapture=NO",
                "ProcessAttached=NO",
                "LiveMemoryRead=NO",
                "GameMemoryWritten=NO",
                "IDAChanged=NO",
            ]
            report_path = Path(args.report).expanduser()
            if not report_path.exists():
                report_path.write_text("\n".join(failure) + "\n", encoding="utf-8")
            print(f"CP52_STATUS=FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
            print(f"REPORT_PATH={report_path}", file=sys.stderr)
            raise


if __name__ == "__main__":
    main()
