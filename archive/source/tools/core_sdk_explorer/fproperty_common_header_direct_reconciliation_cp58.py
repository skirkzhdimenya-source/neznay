#!/usr/bin/env python3
import argparse
import collections
import hashlib
import json
import os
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
CP38_PATH = Path.home() / "SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite"
CP37_BYTES = 998_715_392
CP37_SHA256 = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP38_BYTES = 53_800_960
CP38_SHA256 = "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd"
CP32_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP32_BYTES = 15_191_073
CP37_SIDE_CAR_SHA256 = "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673"
CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
CP38_SCHEMA = "silver-palace-core-sdk-nested-ffield/1"
EXPECTED_TYPES = 40_639
EXPECTED_CANONICAL_FIELDS = 132_274
EXPECTED_PROPERTY_REFS = 234_149
EXPECTED_NESTED_FIELDS = 10_784
EXPECTED_NESTED_RELATIONS = 10_784
EXPECTED_OWNER_BOUNDS = {"PASS": 12_845, "FAIL": 1, "NO_SIZE": 19_880}
PROPERTY_COLLECTOR = "0x79136B9D0"
SCALAR_SIZE = 0x18


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_address(value, label="address", allow_null=False):
    if value is None:
        if allow_null:
            return None
        raise RuntimeError(f"{label}: null address")
    if isinstance(value, bool):
        raise RuntimeError(f"{label}: boolean is not an address")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            if allow_null:
                return None
            raise RuntimeError(f"{label}: empty address")
        try:
            parsed = int(text, 0)
        except ValueError:
            parsed = int(text, 16) if all(c in "0123456789abcdefABCDEF" for c in text) else -1
    else:
        raise RuntimeError(f"{label}: unsupported type {type(value).__name__}")
    require(0 < parsed <= 0xFFFFFFFFFFFFFFFF, f"{label}: invalid pointer value {value!r}")
    return parsed


def parse_integer(value, label="integer", allow_null=False):
    if value is None:
        if allow_null:
            return None
        raise RuntimeError(f"{label}: null value")
    if isinstance(value, bool):
        raise RuntimeError(f"{label}: boolean is not an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            if allow_null:
                return None
            raise RuntimeError(f"{label}: empty value")
        try:
            return int(text, 0)
        except ValueError:
            return int(text, 10)
    raise RuntimeError(f"{label}: unsupported type {type(value).__name__}")


def open_readonly(path, label):
    path = Path(path).expanduser()
    require(path.is_file(), f"{label} database missing: {path}")
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1,
            f"{label} SQLite query_only is not enabled")
    require(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok",
            f"{label} SQLite integrity_check failed")
    return db


def verify_input_file(path, expected_bytes, expected_sha, label):
    path = Path(path).expanduser()
    require(path.is_file(), f"{label} missing: {path}")
    require(path.stat().st_size == expected_bytes,
            f"{label} size mismatch: {path.stat().st_size}")
    actual = sha256_file(path)
    require(actual == expected_sha, f"{label} SHA-256 mismatch: {actual}")
    return actual


def load_databases(cp37_path, cp38_path):
    sha37 = verify_input_file(cp37_path, CP37_BYTES, CP37_SHA256, "CP37 database")
    sha38 = verify_input_file(cp38_path, CP38_BYTES, CP38_SHA256, "CP38 database")
    db37 = open_readonly(cp37_path, "CP37")
    db38 = open_readonly(cp38_path, "CP38")
    try:
        m37 = db37.execute(
            "SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count "
            "FROM sdk_manifest WHERE singleton=1"
        ).fetchone()
        require(m37 is not None, "CP37 manifest row missing")
        require(m37["schema_version"] == CP37_SCHEMA, "CP37 schema mismatch")
        require(m37["source_sdk_sha256"] == CP32_SHA256, "CP37 CP32 provenance hash mismatch")
        require(m37["source_sdk_bytes"] == CP32_BYTES, "CP37 CP32 provenance byte count mismatch")
        require(m37["property_reference_count"] == EXPECTED_PROPERTY_REFS,
                "CP37 property-reference manifest count mismatch")
        c37 = {
            "sdk_type": db37.execute("SELECT COUNT(*) FROM sdk_type").fetchone()[0],
            "sdk_field": db37.execute("SELECT COUNT(*) FROM sdk_field").fetchone()[0],
            "sdk_property_ref": db37.execute("SELECT COUNT(*) FROM sdk_property_ref").fetchone()[0],
        }
        require(c37 == {
            "sdk_type": EXPECTED_TYPES,
            "sdk_field": EXPECTED_CANONICAL_FIELDS,
            "sdk_property_ref": EXPECTED_PROPERTY_REFS,
        }, f"CP37 table counts mismatch: {c37!r}")

        m38 = db38.execute(
            "SELECT schema_version,cp32_sha256,cp37_sha256,nested_field_count,nested_relation_count "
            "FROM sdk_nested_manifest WHERE singleton=1"
        ).fetchone()
        require(m38 is not None, "CP38 manifest row missing")
        require(m38["schema_version"] == CP38_SCHEMA, "CP38 schema mismatch")
        require(m38["cp32_sha256"] == CP32_SHA256, "CP38 CP32 provenance hash mismatch")
        require(m38["cp37_sha256"] == CP37_SIDE_CAR_SHA256, "CP38 CP37 sidecar provenance hash mismatch")
        require(m38["nested_field_count"] == EXPECTED_NESTED_FIELDS,
                "CP38 nested-field manifest count mismatch")
        require(m38["nested_relation_count"] == EXPECTED_NESTED_RELATIONS,
                "CP38 nested-relation manifest count mismatch")
        c38 = {
            "sdk_nested_ffield": db38.execute("SELECT COUNT(*) FROM sdk_nested_ffield").fetchone()[0],
            "sdk_nested_ffield_relation": db38.execute(
                "SELECT COUNT(*) FROM sdk_nested_ffield_relation"
            ).fetchone()[0],
        }
        require(c38 == {
            "sdk_nested_ffield": EXPECTED_NESTED_FIELDS,
            "sdk_nested_ffield_relation": EXPECTED_NESTED_RELATIONS,
        }, f"CP38 table counts mismatch: {c38!r}")
        return db37, db38, {
            "cp37_sha256": sha37,
            "cp38_sha256": sha38,
            "cp37_counts": c37,
            "cp38_counts": c38,
        }
    except Exception:
        db37.close()
        db38.close()
        raise


def candidate_value(values, keys):
    for key in keys:
        if key in values and values[key] is not None:
            return values[key]
    return None


def canonical_candidate_values(row, metadata):
    values = metadata.get("candidate_scalar_values") or {}
    return {
        "plus30": parse_integer(candidate_value(values, ["+0x30_u32", "+0x30_i32"])
                                if candidate_value(values, ["+0x30_u32", "+0x30_i32"]) is not None
                                else row["element_size_candidate"], "CP37 +0x30", True),
        "plus34": parse_integer(candidate_value(values, ["+0x34_u32", "+0x34_i32"])
                                if candidate_value(values, ["+0x34_u32", "+0x34_i32"]) is not None
                                else row["value_34_raw"], "CP37 +0x34", True),
        "plus38": parse_integer(candidate_value(values, ["+0x38_u64", "+0x38_u64_raw"])
                                if candidate_value(values, ["+0x38_u64", "+0x38_u64_raw"]) is not None
                                else row["flags_38_raw_candidate"], "CP37 +0x38", True),
        "plus40": parse_integer(candidate_value(values, ["+0x40_u32"])
                                if candidate_value(values, ["+0x40_u32"]) is not None
                                else row["value_40_raw"], "CP37 +0x40", True),
        "plus44": parse_integer(candidate_value(values, ["+0x44_i32"])
                                if candidate_value(values, ["+0x44_i32"]) is not None
                                else row["offset_internal_candidate"], "CP37 +0x44", True),
    }


def nested_candidate_values(metadata):
    values = metadata.get("candidate_scalar_values") or {}
    return {
        "plus30": parse_integer(candidate_value(values, ["+0x30_i32", "+0x30_u32"]), "CP38 +0x30", True),
        "plus34": parse_integer(candidate_value(values, ["+0x34_i32", "+0x34_u32"]), "CP38 +0x34", True),
        "plus38": parse_integer(candidate_value(values, ["+0x38_u64_raw", "+0x38_u64"]), "CP38 +0x38", True),
        "plus40": parse_integer(candidate_value(values, ["+0x40_u32"]), "CP38 +0x40", True),
        "plus44": parse_integer(candidate_value(values, ["+0x44_i32"]), "CP38 +0x44", True),
    }


def decode_scalars(raw):
    require(len(raw) == SCALAR_SIZE, "Scalar payload length is not 0x18")
    return {
        "plus30": struct.unpack_from("<I", raw, 0x00)[0],
        "plus34": struct.unpack_from("<i", raw, 0x04)[0],
        "plus38": struct.unpack_from("<Q", raw, 0x08)[0],
        "plus40": struct.unpack_from("<I", raw, 0x10)[0],
        "plus44": struct.unpack_from("<i", raw, 0x14)[0],
        "raw_hex": raw.hex(),
    }


def compare_candidate_values(expected, actual, label, failures, coverage):
    for key in ("plus30", "plus34", "plus38", "plus40", "plus44"):
        saved = expected.get(key)
        if saved is None:
            coverage[key]["missing"] += 1
        else:
            coverage[key]["compared"] += 1
            if saved != actual[key]:
                failures.append(
                    f"{label}: {key} mismatch saved={saved!r} core={actual[key]!r}"
                )


def verify_field_identity(field, row, kind, failures):
    label = f"{kind} {row['address']}"
    expected_class = row["field_class"]
    expected_name = row["field_name"]
    if field["class_name_status"] != "OK" or field["class_name"] != expected_class:
        failures.append(
            f"{label}: FieldClass expected={expected_class!r} actual={field['class_name']!r} status={field['class_name_status']}"
        )
    if expected_name is not None and field["name"] != expected_name:
        failures.append(f"{label}: FName expected={expected_name!r} actual={field['name']!r}")
    if field["name_status"] != "OK":
        failures.append(f"{label}: FName decode status={field['name_status']}")
    owner_key = "owner_type_ref" if kind == "CANONICAL" else "owner_parent_field_ref"
    expected_owner = parse_address(row[owner_key], f"{label} expected Owner")
    expected_tag = 1 if kind == "CANONICAL" else 0
    if field["owner_tag"] != expected_tag or field["owner_pointer"] != expected_owner:
        failures.append(
            f"{label}: Owner mismatch tag={field['owner_tag']} pointer={field['owner_pointer']!r} expected_tag={expected_tag} expected_owner=0x{expected_owner:X}"
        )


def add_scalar_histograms(values, counters):
    fc = values["field_class"]
    counters["class_counts"][fc] += 1
    counters["size_by_class"][fc][values["plus30"]] += 1
    counters["offset_by_class"][fc][values["plus44"]] += 1
    counters["flags_by_class"][fc][values["plus38"]] += 1
    for bit in range(64):
        if values["plus38"] & (1 << bit):
            counters["flag_bit_counts"][bit] += 1
            counters["flag_bit_by_class"][fc][bit] += 1
    for slot in ("plus34", "plus40"):
        if values[slot] == 0:
            counters[f"{slot}_zero"] += 1
        else:
            counters[f"{slot}_nonzero"] += 1
    if values["plus30"] > 0:
        counters["positive_plus30"] += 1
    else:
        counters["nonpositive_plus30"] += 1
    if values["plus44"] < 0:
        counters["negative_plus44"] += 1
    else:
        counters["nonnegative_plus44"] += 1


def owner_bounds(db37, canonical_rows):
    type_rows = db37.execute(
        "SELECT address,name,properties_size_candidate FROM sdk_type ORDER BY address"
    ).fetchall()
    type_by_address = {
        row["address"]: {
            "name": row["name"],
            "properties_size": parse_integer(row["properties_size_candidate"], "PropertiesSize", True),
        }
        for row in type_rows
    }
    max_ends = {}
    for row in canonical_rows:
        size = parse_integer(row["element_size_candidate"], "ElementSize candidate", True)
        offset = parse_integer(row["offset_internal_candidate"], "Offset_Internal candidate", True)
        if size is None or offset is None:
            continue
        end = offset + size
        owner = row["owner_type_ref"]
        max_ends[owner] = max(max_ends.get(owner, -1), end)
    profile = collections.Counter()
    exceptions = []
    for owner, end in max_ends.items():
        info = type_by_address.get(owner)
        require(info is not None, f"Owner type row missing in CP37: {owner}")
        properties_size = info["properties_size"]
        if properties_size is None:
            status = "NO_SIZE"
        elif properties_size >= end:
            status = "PASS"
        else:
            status = "FAIL"
        profile[status] += 1
        if status != "PASS":
            exceptions.append({
                "owner": owner,
                "owner_name": info["name"],
                "properties_size": properties_size,
                "max_property_end": end,
                "status": status,
            })
    return dict(profile), exceptions


def run_audit(args):
    global RUN_TAG, REPORT
    RUN_TAG = args.tag
    report_path = Path(args.report).expanduser()
    require(not report_path.exists(), f"Refusing to overwrite report: {report_path}")
    db37, db38, db_info = load_databases(args.cp37_db, args.cp38_db)
    fd = None
    data = None
    try:
        canonical_rows = []
        for raw_row in db37.execute(
            "SELECT address,field_name,field_class,owner_type_ref,next_field_ref,"
            "element_size_candidate,value_34_raw,flags_38_raw_candidate,value_40_raw,"
            "offset_internal_candidate,source_metadata_json FROM sdk_field ORDER BY address"
        ):
            row = dict(raw_row)
            row["source_metadata"] = json.loads(row["source_metadata_json"])
            row["kind"] = "CANONICAL"
            canonical_rows.append(row)

        nested_rows = []
        for raw_row in db38.execute(
            "SELECT address,field_name,field_class,owner_parent_field_ref,owner_tag,source_metadata_json "
            "FROM sdk_nested_ffield ORDER BY address"
        ):
            row = dict(raw_row)
            row["source_metadata"] = json.loads(row["source_metadata_json"])
            row["kind"] = "NESTED"
            nested_rows.append(row)

        require(len(canonical_rows) == EXPECTED_CANONICAL_FIELDS,
                f"Canonical field rows loaded mismatch: {len(canonical_rows)}")
        require(len(nested_rows) == EXPECTED_NESTED_FIELDS,
                f"Nested field rows loaded mismatch: {len(nested_rows)}")

        REPORT = [
            "SILVER PALACE FPROPERTY COMMON HEADER — CP58",
            f"CP58_TAG={RUN_TAG}",
            "ROADMAP_ITEM=2_FField_FProperty",
            "SCOPE=ALL_KNOWN_CANONICAL_AND_NESTED_FFIELDS",
            "MODE=READ_ONLY_CP37_CP38_SQLITE_AND_EXACT_EXISTING_CORE_ADDRESSES",
            f"CP37_BYTES={Path(args.cp37_db).expanduser().stat().st_size}",
            f"CP37_SHA256={db_info['cp37_sha256']}",
            f"CP37_COUNTS={db_info['cp37_counts']!r}",
            f"CP38_BYTES={Path(args.cp38_db).expanduser().stat().st_size}",
            f"CP38_SHA256={db_info['cp38_sha256']}",
            f"CP38_COUNTS={db_info['cp38_counts']!r}",
            f"CANONICAL_FIELD_ROWS={len(canonical_rows)}",
            f"NESTED_FIELD_ROWS={len(nested_rows)}",
            "ENGINE_REFERENCE=UE5.4_OR_UE5.5_APPROXIMATE_USER_ESTIMATE_NOT_VERIFIED",
            "ENGINE_REFERENCE_USAGE=CONTEXT_ONLY; NO MEMBER OFFSETS ARE PROMOTED FROM VERSION ASSUMPTION",
            "CORE=Existing ~/sp.multikey.core opened read-only by the existing CP15 initializer",
            "NO_NEW_CORE_CAPTURE=YES; LIVE_PROCESS=NO; IDA_ACCESS=NO; GAME_MEMORY_WRITE=NO",
            "READ_SCOPE=For each known field address only: established 0x30-byte FField header and exact 0x18-byte scalar window at field+0x30",
            "POINTER_FOLLOWING=NO beyond the existing FName/FFieldClass decode path used by CP15",
            "",
            "OFFICIAL_API_CONTEXT=Epic UE5.5 FProperty docs list ArrayDim, ElementSize, PropertyFlags, RepIndex and RepNotifyFunc; this probe tests captured bytes without copying API field order into offsets",
            "",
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
            "",
        ])

        counters = {
            "class_counts": collections.Counter(),
            "size_by_class": collections.defaultdict(collections.Counter),
            "offset_by_class": collections.defaultdict(collections.Counter),
            "flags_by_class": collections.defaultdict(collections.Counter),
            "flag_bit_counts": collections.Counter(),
            "flag_bit_by_class": collections.defaultdict(collections.Counter),
            "plus34_zero": 0,
            "plus34_nonzero": 0,
            "plus40_zero": 0,
            "plus40_nonzero": 0,
            "positive_plus30": 0,
            "nonpositive_plus30": 0,
            "negative_plus44": 0,
            "nonnegative_plus44": 0,
        }
        compare_coverage = collections.defaultdict(
            lambda: {"compared": 0, "missing": 0}
        )
        failures = []
        identity_checked = 0
        scalar_reads = 0
        scalar_read_failures = 0
        canonical_zeroes = {"plus34": 0, "plus40": 0}
        nested_zeroes = {"plus34": 0, "plus40": 0}
        source_records = []
        all_rows = [(row, "CANONICAL") for row in canonical_rows]
        all_rows.extend((row, "NESTED") for row in nested_rows)
        total_expected = EXPECTED_CANONICAL_FIELDS + EXPECTED_NESTED_FIELDS
        name_cache = {}
        descriptor_cache = {}

        for index, (row, kind) in enumerate(all_rows, start=1):
            address = parse_address(row["address"], f"{kind} field address")
            field, status = cp15.read_field(
                space, address, objects, address, blocks, current_block,
                current_cursor, name_cache, descriptor_cache
            )
            if field is None:
                failures.append(f"{kind} 0x{address:X}: FField header read failed: {status}")
                continue
            verify_field_identity(field, row, kind, failures)
            identity_checked += 1

            raw, rr = cp14.read_exact(space, address + 0x30, SCALAR_SIZE)
            if raw is None:
                scalar_read_failures += 1
                failures.append(f"{kind} 0x{address:X}: scalar read failed: {rr.status}")
                continue
            scalar_reads += 1
            values = decode_scalars(raw)
            if kind == "CANONICAL":
                row["_core_values"] = values
            saved = (canonical_candidate_values(row, row["source_metadata"])
                     if kind == "CANONICAL"
                     else nested_candidate_values(row["source_metadata"]))
            compare_candidate_values(
                saved, values, f"{kind} 0x{address:X} {row['field_class']} {row['field_name']}",
                failures, compare_coverage
            )

            values["address"] = f"0x{address:X}"
            values["field_class"] = row["field_class"]
            values["field_name"] = row["field_name"]
            values["kind"] = kind
            add_scalar_histograms(values, counters)

            if kind == "CANONICAL":
                canonical_zeroes["plus34"] += int(values["plus34"] == 0)
                canonical_zeroes["plus40"] += int(values["plus40"] == 0)
                row["_core_values"] = values
            else:
                nested_zeroes["plus34"] += int(values["plus34"] == 0)
                nested_zeroes["plus40"] += int(values["plus40"] == 0)

            if values["plus34"] != 0:
                failures.append(f"{kind} 0x{address:X}: +0x34 is nonzero: {values['plus34']}")
            if values["plus40"] != 0:
                failures.append(f"{kind} 0x{address:X}: +0x40 is nonzero: {values['plus40']}")
            if len(source_records) < 20:
                source_records.append({
                    "kind": kind,
                    "address": values["address"],
                    "class": row["field_class"],
                    "name": row["field_name"],
                    "plus30": values["plus30"],
                    "plus34": values["plus34"],
                    "plus38_hex": f"0x{values['plus38']:016X}",
                    "plus40": values["plus40"],
                    "plus44": values["plus44"],
                    "raw_window": values["raw_hex"],
                })
            if index % 20_000 == 0:
                REPORT.append(
                    f"PROGRESS={index}/{total_expected} identity_checked={identity_checked} "
                    f"scalar_reads={scalar_reads} failures={len(failures)}"
                )

        bound_profile, bound_exceptions = owner_bounds(db37, canonical_rows)
        if bound_profile != EXPECTED_OWNER_BOUNDS:
            failures.append(
                f"Owner-bound profile changed: actual={bound_profile!r} expected={EXPECTED_OWNER_BOUNDS!r}"
            )
        if not any(item["owner"] == PROPERTY_COLLECTOR and item["status"] == "FAIL"
                   for item in bound_exceptions):
            failures.append("PropertyCollector exception was not reproduced")
        if identity_checked != total_expected:
            failures.append(f"FField identity count mismatch: {identity_checked} != {total_expected}")
        if scalar_reads != total_expected or scalar_read_failures:
            failures.append(
                f"Scalar read population mismatch: reads={scalar_reads} failures={scalar_read_failures} expected={total_expected}"
            )

        REPORT.extend([
            "",
            "DIRECT_CORE_RECONCILIATION",
            f"TOTAL_FIELDS_EXPECTED={total_expected}",
            f"FIELD_IDENTITY_CHECKED={identity_checked}",
            f"SCALAR_WINDOW_READS={scalar_reads}",
            f"SCALAR_WINDOW_READ_FAILURES={scalar_read_failures}",
            f"CANONICAL_PLUS34_ZERO={canonical_zeroes['plus34']}/{EXPECTED_CANONICAL_FIELDS}",
            f"NESTED_PLUS34_ZERO={nested_zeroes['plus34']}/{EXPECTED_NESTED_FIELDS}",
            f"CANONICAL_PLUS40_ZERO={canonical_zeroes['plus40']}/{EXPECTED_CANONICAL_FIELDS}",
            f"NESTED_PLUS40_ZERO={nested_zeroes['plus40']}/{EXPECTED_NESTED_FIELDS}",
            f"PLUS34_ZERO_TOTAL={canonical_zeroes['plus34'] + nested_zeroes['plus34']}/{total_expected}",
            f"PLUS40_ZERO_TOTAL={canonical_zeroes['plus40'] + nested_zeroes['plus40']}/{total_expected}",
            f"SCALAR_SAVED_VALUE_COVERAGE={dict(compare_coverage)!r}",
            f"PLUS30_POSITIVE={counters['positive_plus30']}",
            f"PLUS30_NONPOSITIVE={counters['nonpositive_plus30']}",
            f"PLUS44_NONNEGATIVE={counters['nonnegative_plus44']}",
            f"PLUS44_NEGATIVE={counters['negative_plus44']}",
            f"OWNER_BOUND_PROFILE={bound_profile}",
            f"OWNER_BOUND_EXPECTED_PROFILE={EXPECTED_OWNER_BOUNDS}",
            f"CORE_TOTAL_READ_REQUESTS={space.read_requests}",
            "",
            "ELEMENT_SIZE_CANDIDATE_HISTOGRAM_BY_CLASS",
        ])
        for fc in sorted(counters["size_by_class"]):
            REPORT.append(f"{fc}: {dict(counters['size_by_class'][fc].most_common(20))}")
        REPORT.extend(["", "RAW_FLAGS_CANDIDATE_BIT_FREQUENCIES"])
        for bit, count in sorted(counters["flag_bit_counts"].items()):
            REPORT.append(f"BIT_{bit}={count}")
        REPORT.extend(["", "RAW_FLAGS_CANDIDATE_HISTOGRAM_BY_CLASS"])
        for fc in sorted(counters["flags_by_class"]):
            top = counters["flags_by_class"][fc].most_common(8)
            REPORT.append(f"{fc}: " + ", ".join(f"0x{value:016X}={count}" for value, count in top))
        REPORT.extend(["", "OFFSET_INTERNAL_CANDIDATE_HISTOGRAM_BY_CLASS"])
        for fc in sorted(counters["offset_by_class"]):
            REPORT.append(f"{fc}: {dict(counters['offset_by_class'][fc].most_common(16))}")
        REPORT.extend(["", "KNOWN_OWNER_BOUND_EXCEPTIONS"])
        for item in bound_exceptions:
            REPORT.append(json.dumps(item, sort_keys=True))
        REPORT.extend(["", "RAW_SAMPLE_ROWS"])
        for item in source_records:
            REPORT.append(json.dumps(item, sort_keys=True))
        REPORT.extend([
            "",
            "INTERPRETATION_BOUNDARY",
            "The exact raw scalar windows at all CP37/CP38-known addresses were reread from the existing core and reconciled with saved candidate metadata wherever those saved values exist.",
            "The +0x34 and +0x40 zero patterns are directly reconfirmed; zero alone does not establish a member name.",
            "The +0x38 64-bit values and bit frequencies remain raw flags candidates; no CPF names or bit meanings are promoted.",
            "The +0x30 values remain ElementSize-like candidates; class-specific payload evidence from CP54/CP55 is corroborating evidence, not a universal proof of the C++ member name.",
            "The +0x44 values remain Offset_Internal candidates; owner-size consistency is rechecked, not treated as proof of the exact API member spelling.",
            "UE5.4/UE5.5 is only the approximate working reference supplied by the user; no offsets are selected from that estimate.",
            "",
            f"CP58_FAILURE_ROWS={len(failures)}",
        ])
        for failure in failures[:100]:
            REPORT.append("FAILURE " + failure)
        final_pass = not failures
        REPORT.extend([
            f"CP58_CONSISTENCY_STATUS={'PASS' if final_pass else 'FAIL'}",
            f"CP58_STATUS={'COMMON_HEADER_RAW_RECONCILIATION_PASS' if final_pass else 'INCOMPLETE_OR_FAILED'}",
            "FPropertyLayoutValidated=NO",
            "UFUNCTION_STAGE_STARTED=NO",
            "CORE_ACCESS=READ_ONLY",
            "CORE_MODIFIED=NO",
            "NEW_CORE_CAPTURE=NO",
            "LIVE_PROCESS_ACCESS=NO",
            "IDA_ACCESS=NO",
            "GAME_MEMORY_WRITES=NO",
            f"REPORT_LOCAL={report_path}",
        ])
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text("\n".join(REPORT) + "\n", encoding="utf-8")
        print("\n".join(REPORT))
        return 0 if final_pass else 1
    finally:
        if data is not None:
            data.close()
        if fd is not None:
            os.close(fd)
        db37.close()
        db38.close()


def self_test():
    require(parse_address("0x10D6EB710") == 0x10D6EB710, "Hex address parse failed")
    require(parse_address(16) == 16, "Integer address parse failed")
    require(parse_address(None, allow_null=True) is None, "Null address parse failed")
    require(parse_integer("0x8000000000000") == 0x8000000000000, "Hex integer parse failed")
    require(parse_integer("132274") == 132274, "Decimal integer parse failed")
    require(parse_integer(None, allow_null=True) is None, "Null integer parse failed")
    raw = struct.pack("<IiQIi", 16, 0, 0x10000000000200, 0, 24)
    values = decode_scalars(raw)
    require(values["plus30"] == 16, "Scalar +0x30 decode failed")
    require(values["plus34"] == 0, "Scalar +0x34 decode failed")
    require(values["plus38"] == 0x10000000000200, "Scalar +0x38 decode failed")
    require(values["plus40"] == 0, "Scalar +0x40 decode failed")
    require(values["plus44"] == 24, "Scalar +0x44 decode failed")
    coverage = collections.defaultdict(lambda: {"compared": 0, "missing": 0})
    failures = []
    compare_candidate_values(
        {"plus30": 16, "plus34": 0, "plus38": 0x10000000000200, "plus40": 0, "plus44": 24},
        values, "self-test", failures, coverage
    )
    require(not failures, f"Candidate equality test failed: {failures!r}")
    failures = []
    compare_candidate_values(
        {"plus30": 8, "plus34": 0, "plus38": 0x10000000000200, "plus40": 0, "plus44": 24},
        values, "self-test-negative", failures, coverage
    )
    require(len(failures) == 1, "Candidate mismatch negative test failed")
    counters = {
        "class_counts": collections.Counter(),
        "size_by_class": collections.defaultdict(collections.Counter),
        "offset_by_class": collections.defaultdict(collections.Counter),
        "flags_by_class": collections.defaultdict(collections.Counter),
        "flag_bit_counts": collections.Counter(),
        "flag_bit_by_class": collections.defaultdict(collections.Counter),
        "plus34_zero": 0, "plus34_nonzero": 0,
        "plus40_zero": 0, "plus40_nonzero": 0,
        "positive_plus30": 0, "nonpositive_plus30": 0,
        "negative_plus44": 0, "nonnegative_plus44": 0,
    }
    values["field_class"] = "ArrayProperty"
    add_scalar_histograms(values, counters)
    require(counters["flag_bit_counts"][9] == 1 and counters["flag_bit_counts"][52] == 1,
            "Flag bit counter failed")
    require(counters["positive_plus30"] == 1 and counters["nonnegative_plus44"] == 1,
            "Scalar sign counters failed")
    print("CP58_SELF_TEST=PASS")
    print("CP58_SELF_TEST_CASES=18")
    print("CP58_SELF_TEST_NEGATIVE_CASES=1")


def main():
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("self-test")
    audit_parser = subparsers.add_parser("audit")
    audit_parser.add_argument("--cp37-db", default=str(CP37_PATH))
    audit_parser.add_argument("--cp38-db", default=str(CP38_PATH))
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
            print(f"CP58_ERROR={type(exc).__name__}: {exc}", file=sys.stderr)
            traceback.print_exc()
            report_path = Path(args.report).expanduser()
            if not report_path.exists():
                report_path.parent.mkdir(parents=True, exist_ok=True)
                report_path.write_text(
                    "\n".join([
                        "SILVER PALACE FPROPERTY COMMON HEADER — CP58",
                        f"CP58_TAG={args.tag}",
                        "CP58_STATUS=AUDIT_FAILED",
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
