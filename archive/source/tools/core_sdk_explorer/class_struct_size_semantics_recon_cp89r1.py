#!/usr/bin/env python3
from __future__ import annotations

import collections
import hashlib
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

DB = Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"
EXPECTED_BYTES = 998_715_392
EXPECTED_SHA256 = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
EXPECTED_CP32_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
SCHEMA_VERSION = "silver-palace-core-sdk-property-refs/1"
EXPECTED_COUNTS = {"sdk_type": 40_639, "sdk_field": 132_274, "sdk_property_ref": 234_149}
EXPECTED_CATEGORIES = {"UCLASS": 8_542, "USCRIPTSTRUCT": 8_956, "UFUNCTION": 23_141}
EXPECTED_TABLES = {"sdk_manifest", "sdk_type", "sdk_field", "sdk_property_ref"}
EXPECTED_COLUMNS = {
    "sdk_manifest": {
        "singleton": "INTEGER", "schema_version": "TEXT",
        "source_sdk_sha256": "TEXT", "source_sdk_bytes": "INTEGER",
        "property_reference_count": "INTEGER",
    },
    "sdk_type": {
        "address": "TEXT", "name": "TEXT", "object_class": "TEXT",
        "source_category": "TEXT", "super_struct_ref": "TEXT",
        "properties_size_candidate": "INTEGER", "source_metadata_json": "TEXT",
    },
    "sdk_field": {
        "address": "TEXT", "field_name": "TEXT", "field_class": "TEXT",
        "owner_type_ref": "TEXT", "next_field_ref": "TEXT",
        "element_size_candidate": "INTEGER", "value_34_raw": "INTEGER",
        "flags_38_raw_candidate": "TEXT", "value_40_raw": "INTEGER",
        "offset_internal_candidate": "INTEGER", "source_metadata_json": "TEXT",
    },
    "sdk_property_ref": {
        "id": "INTEGER", "source_field_ref": "TEXT", "source_field_name": "TEXT",
        "source_field_class": "TEXT", "source_owner_type_ref": "TEXT",
        "source_owner_type_name": "TEXT", "slot_offset": "TEXT",
        "relation_kind": "TEXT", "target_address": "TEXT", "target_kind": "TEXT",
        "target_name": "TEXT", "target_class": "TEXT", "target_owner_ref": "TEXT",
        "target_owner_relation": "TEXT", "target_owner_ancestor_distance": "INTEGER",
        "target_export_status": "TEXT", "validation_status": "TEXT",
        "raw_target_status": "TEXT", "evidence_basis_json": "TEXT",
    },
}
CATEGORY_SET = {"UCLASS", "USCRIPTSTRUCT"}


def fail(message: str) -> None:
    raise RuntimeError(message)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def parse_address(value, label: str, allow_null: bool = False):
    if value is None:
        if allow_null:
            return None
        fail(f"{label}: NULL address")
    if isinstance(value, bool):
        fail(f"{label}: boolean is not an address")
    if isinstance(value, int):
        result = value
    elif isinstance(value, str) and value.startswith("0x"):
        try:
            result = int(value, 16)
        except ValueError:
            fail(f"{label}: malformed hexadecimal address {value!r}")
    else:
        fail(f"{label}: unsupported address representation {value!r}")
    if result < 0 or result > 0xFFFFFFFFFFFFFFFF:
        fail(f"{label}: address outside uint64")
    return result


def parse_integer(value, label: str):
    if isinstance(value, bool) or not isinstance(value, int):
        fail(f"{label}: expected an integer, got {type(value).__name__}")
    return value


def parse_json_object(value, label: str):
    def no_duplicates(pairs):
        result = {}
        for key, item in pairs:
            if key in result:
                fail(f"{label}: duplicate JSON key {key!r}")
            result[key] = item
        return result

    result = json.loads(value, object_pairs_hook=no_duplicates)
    if not isinstance(result, dict):
        fail(f"{label}: expected a JSON object")
    return result


def cycle_count(edges):
    state = {}
    cycles = 0
    for start in edges:
        if state.get(start, 0):
            continue
        path = []
        positions = {}
        current = start
        while current in edges and state.get(current, 0) == 0:
            if current in positions:
                cycles += 1
                break
            positions[current] = len(path)
            path.append(current)
            current = edges[current]
        for node in path:
            state[node] = 2
    return cycles


def raw_dword(raw: bytes, offset: int) -> int:
    return int.from_bytes(raw[offset:offset + 4], "little", signed=False)


def self_test() -> None:
    raw = bytearray(0x60)
    raw[0x58:0x5C] = (0x1234).to_bytes(4, "little")
    raw[0x5C:0x60] = (0x20).to_bytes(4, "little")
    if raw_dword(raw, 0x58) != 0x1234 or raw_dword(raw, 0x5C) != 0x20:
        fail("Little-endian dword parser self-test failed")
    if parse_address("0x1234", "self-test") != 0x1234:
        fail("Address parser self-test failed")
    if cycle_count({1: 2, 2: 3, 3: 1}) != 1:
        fail("Cycle detector positive self-test failed")
    if cycle_count({1: 2, 2: 3}) != 0:
        fail("Cycle detector acyclic self-test failed")
    fixture_types = {
        0x100: {
            "category": "UCLASS", "parent": 0x200,
            "address_text": "0x100", "name": "Child",
            "candidate": 64, "max_own_end": 48,
        },
        0x200: {
            "category": "UCLASS", "parent": None,
            "address_text": "0x200", "name": "Base",
            "candidate": 32, "max_own_end": 24,
        },
        0x300: {
            "category": "USCRIPTSTRUCT", "parent": 0x100,
            "address_text": "0x300", "name": "CrossCategory",
            "candidate": 16, "max_own_end": 8,
        },
    }
    hierarchy = analyze_hierarchy(fixture_types)
    expected_mismatch = [
        ("0x300", "USCRIPTSTRUCT", "0x100", "UCLASS")
    ]
    if hierarchy[3] != 0 or hierarchy[-1] != expected_mismatch:
        fail("Hierarchy mismatch collection/return self-test failed")
    print("CP89R1R1_SELF_TEST=PASS")
    print("CP89R1R1_SELF_TEST_CASES=6")


def validate_database(connection):
    tables = {
        row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }
    if tables != EXPECTED_TABLES:
        fail(f"CP37 table set mismatch: {sorted(tables)!r}")

    for table, expected in EXPECTED_COLUMNS.items():
        rows = connection.execute(f"PRAGMA table_info({table})").fetchall()
        actual = {row[1]: row[2].upper() for row in rows}
        if actual != expected:
            fail(
                f"CP37 schema mismatch in {table}: "
                f"missing={sorted(set(expected)-set(actual))!r}, "
                f"extra={sorted(set(actual)-set(expected))!r}, types={actual!r}"
            )

    manifest = connection.execute(
        "SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count "
        "FROM sdk_manifest WHERE singleton=1"
    ).fetchone()
    expected_manifest = (
        SCHEMA_VERSION, EXPECTED_CP32_SHA256, 15_191_073, 234_149
    )
    if manifest is None or tuple(manifest) != expected_manifest:
        fail(f"CP37 manifest mismatch: {tuple(manifest) if manifest else None!r}")

    counts = {
        table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in ("sdk_type", "sdk_field", "sdk_property_ref")
    }
    if counts != EXPECTED_COUNTS:
        fail(f"CP37 row counts mismatch: {counts!r}")

    indexes = {
        row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='index'"
        )
    }
    required_indexes = {
        "idx_property_ref_source", "idx_property_ref_target",
        "idx_property_ref_owner", "idx_property_ref_kind",
    }
    if not required_indexes.issubset(indexes):
        fail(f"CP37 required indexes missing: {sorted(required_indexes-indexes)!r}")
    return manifest, counts, indexes


def load_types(connection):
    types = {}
    categories = collections.Counter()
    raw58 = collections.Counter()
    raw5c = collections.Counter()
    candidate_values = collections.Counter()
    raw_header_status = collections.Counter()
    examples = []

    for row in connection.execute("""
        SELECT address,name,object_class,source_category,super_struct_ref,
               properties_size_candidate,source_metadata_json
        FROM sdk_type ORDER BY address
    """):
        address = parse_address(row["address"], "sdk_type.address")
        if address in types:
            fail(f"Duplicate sdk_type address {row['address']}")
        category = row["source_category"]
        if category not in EXPECTED_CATEGORIES:
            fail(f"Unexpected sdk_type source category {category!r}")
        categories[category] += 1
        metadata = parse_json_object(
            row["source_metadata_json"], f"sdk_type {row['address']} metadata"
        )
        if metadata.get("source_category") != category:
            fail(f"sdk_type category metadata mismatch at {row['address']}")
        if metadata.get("object_class") != row["object_class"]:
            fail(f"sdk_type object_class metadata mismatch at {row['address']}")

        candidate = row["properties_size_candidate"]
        if category in CATEGORY_SET:
            if candidate is None:
                fail(f"Missing +0x58 candidate for {category} {row['address']}")
            candidate = parse_integer(candidate, f"{row['address']} +0x58 candidate")
            raw_hex = metadata.get("raw_header_hex")
            if not isinstance(raw_hex, str) or len(raw_hex) != 0x60 * 2:
                fail(f"{row['address']}: raw_header_hex is not the producer's 0x60-byte window")
            try:
                raw = bytes.fromhex(raw_hex)
            except ValueError as exc:
                fail(f"{row['address']}: malformed raw_header_hex: {exc}")
            if len(raw) != 0x60:
                fail(f"{row['address']}: decoded raw type window has wrong length")
            if metadata.get("raw_header_read_window_bytes") != 0x60:
                fail(f"{row['address']}: raw header window metadata mismatch")
            if metadata.get("raw_header_status") != "OK":
                fail(f"{row['address']}: raw header status is not OK")
            stored58 = parse_integer(
                metadata.get("owner_dword_0x58_candidate"),
                f"{row['address']} metadata +0x58"
            )
            stored5c = parse_integer(
                metadata.get("owner_dword_0x5C_candidate"),
                f"{row['address']} metadata +0x5C"
            )
            actual58 = raw_dword(raw, 0x58)
            actual5c = raw_dword(raw, 0x5C)
            if candidate != stored58 or candidate != actual58:
                fail(f"{row['address']}: CP37/CP32/raw +0x58 provenance mismatch")
            if stored5c != actual5c:
                fail(f"{row['address']}: CP32/raw +0x5C provenance mismatch")
            raw58[actual58] += 1
            raw5c[actual5c] += 1
            candidate_values[actual58] += 1
            raw_header_status[metadata.get("raw_header_extent_note")] += 1
            if len(examples) < 12:
                examples.append((
                    row["address"], row["name"], category, actual58, actual5c,
                    metadata.get("raw_header_extent_note")
                ))
        elif candidate is not None:
            fail(f"UFUNCTION {row['address']} unexpectedly has a PropertiesSize candidate")

        parent = parse_address(
            row["super_struct_ref"], f"{row['address']} SuperStruct", allow_null=True
        )
        types[address] = {
            "address": address,
            "address_text": row["address"],
            "name": row["name"],
            "object_class": row["object_class"],
            "category": category,
            "parent": parent,
            "candidate": candidate,
            "metadata": metadata,
            "own_field_count": 0,
            "max_own_end": None,
        }

    if dict(categories) != EXPECTED_CATEGORIES:
        fail(f"sdk_type source-category counts mismatch: {dict(categories)!r}")
    return types, categories, raw58, raw5c, candidate_values, raw_header_status, examples


def load_fields(connection, types):
    counts = collections.Counter()
    invalid = collections.Counter()
    bound_examples = collections.defaultdict(list)
    for row in connection.execute("""
        SELECT address,field_name,field_class,owner_type_ref,
               element_size_candidate,offset_internal_candidate,source_metadata_json
        FROM sdk_field ORDER BY address
    """):
        field_address = row["address"]
        owner = parse_address(row["owner_type_ref"], f"{field_address} Owner")
        if owner not in types:
            fail(f"FField {field_address} has unknown sdk_type Owner {row['owner_type_ref']}")
        metadata = parse_json_object(
            row["source_metadata_json"], f"sdk_field {field_address} metadata"
        )
        scalars = metadata.get("candidate_scalar_values")
        if not isinstance(scalars, dict):
            fail(f"FField {field_address}: candidate_scalar_values missing")
        if "+0x30_u32" not in scalars or "+0x44_i32" not in scalars:
            fail(f"FField {field_address}: producer scalar keys missing")
        element = parse_integer(scalars["+0x30_u32"], f"{field_address} +0x30")
        offset = parse_integer(scalars["+0x44_i32"], f"{field_address} +0x44")
        if row["element_size_candidate"] != element:
            fail(f"FField {field_address}: SQLite/JSON +0x30 mismatch")
        if row["offset_internal_candidate"] != offset:
            fail(f"FField {field_address}: SQLite/JSON +0x44 mismatch")

        extension_hex = metadata.get("raw_extension_0x30_to_0x8F_hex")
        if not isinstance(extension_hex, str) or len(extension_hex) != 0x60 * 2:
            fail(f"FField {field_address}: raw 0x60-byte extension missing")
        try:
            extension = bytes.fromhex(extension_hex)
        except ValueError as exc:
            fail(f"FField {field_address}: malformed raw extension: {exc}")
        if len(extension) != 0x60:
            fail(f"FField {field_address}: extension decoded to wrong length")
        raw_element = int.from_bytes(extension[0:4], "little", signed=False)
        raw_offset = int.from_bytes(extension[0x14:0x18], "little", signed=True)
        if raw_element != element or raw_offset != offset:
            fail(f"FField {field_address}: scalar candidates disagree with captured raw bytes")

        owner_record = types[owner]
        counts[(owner_record["category"], "DIRECT_FIELDS")] += 1
        owner_record["own_field_count"] += 1

        if owner_record["category"] not in CATEGORY_SET:
            continue
        if element <= 0:
            invalid[(owner_record["category"], "NON_POSITIVE_ELEMENT_SIZE")] += 1
            continue
        if offset < 0:
            invalid[(owner_record["category"], "NEGATIVE_OFFSET")] += 1
            continue

        single_end = offset + element
        if single_end > 0xFFFFFFFF:
            fail(f"FField {field_address}: candidate end overflows uint32")
        previous = owner_record["max_own_end"]
        owner_record["max_own_end"] = single_end if previous is None else max(previous, single_end)
        counts[(owner_record["category"], "USABLE_SINGLE_ELEMENT_END")] += 1
        if len(bound_examples[owner_record["category"]]) < 12:
            bound_examples[owner_record["category"]].append((
                owner_record["address_text"], owner_record["name"],
                row["field_name"], row["field_class"], offset, element, single_end
            ))

    return counts, invalid, bound_examples


def analyze_hierarchy(types):
    relevant = {
        address: record for address, record in types.items()
        if record["category"] in CATEGORY_SET
    }
    edges = {}
    parent_category = collections.Counter()
    missing_parent = []
    for address, record in relevant.items():
        parent = record["parent"]
        if parent is None:
            parent_category[(record["category"], "ROOT")] += 1
            continue
        if parent not in types:
            fail(f"SuperStruct target is outside sdk_type population: {record['address_text']}")
        target = types[parent]
        parent_category[(record["category"], target["category"])] += 1
        if target["category"] != record["category"]:
            missing_parent.append((record["address_text"], record["category"],
                                   target["address_text"], target["category"]))
            continue
        edges[address] = parent

    cycles = cycle_count(edges)
    if cycles:
        fail(f"UClass/UStruct SuperStruct graph has {cycles} cycles")

    inheritance = collections.Counter()
    monotonic_examples = []
    inherited_bound = collections.Counter()
    inherited_examples = []
    inherited_size_bound = collections.Counter()
    inherited_size_examples = []
    cache = {}

    def lineage(address):
        if address in cache:
            return cache[address]
        result = []
        current = edges.get(address)
        seen = set()
        while current is not None:
            if current in seen:
                fail(f"Cycle encountered while expanding lineage for 0x{address:X}")
            seen.add(current)
            result.append(current)
            current = edges.get(current)
        cache[address] = result
        return result

    for address, record in relevant.items():
        parent = edges.get(address)
        if parent is not None:
            parent_record = types[parent]
            child_size = record["candidate"]
            parent_size = parent_record["candidate"]
            if child_size is None or parent_size is None:
                inheritance["EDGE_WITH_MISSING_SIZE"] += 1
            elif child_size < parent_size:
                inheritance["CHILD_CANDIDATE_LT_PARENT"] += 1
                if len(monotonic_examples) < 20:
                    monotonic_examples.append((
                        record["address_text"], record["name"], child_size,
                        parent_record["address_text"], parent_record["name"], parent_size
                    ))
            elif child_size == parent_size:
                inheritance["CHILD_CANDIDATE_EQ_PARENT"] += 1
            else:
                inheritance["CHILD_CANDIDATE_GT_PARENT"] += 1

        ancestors = lineage(address)
        inherited_end_values = [
            types[parent_address]["max_own_end"]
            for parent_address in ancestors
            if types[parent_address]["max_own_end"] is not None
        ]
        inherited_size_values = [
            types[parent_address]["candidate"]
            for parent_address in ancestors
            if types[parent_address]["candidate"] is not None
        ]
        record["max_ancestor_single_end"] = (
            max(inherited_end_values) if inherited_end_values else None
        )
        record["max_ancestor_candidate"] = (
            max(inherited_size_values) if inherited_size_values else None
        )
        child_size = record["candidate"]
        ancestor_end = record["max_ancestor_single_end"]
        if child_size is None:
            inherited_bound["NO_CANDIDATE_SIZE"] += 1
        elif ancestor_end is None:
            inherited_bound["NO_ANCESTOR_FIELD_END"] += 1
        elif child_size < ancestor_end:
            inherited_bound["CHILD_BELOW_ANCESTOR_SINGLE_ELEMENT_END"] += 1
            if len(inherited_examples) < 20:
                inherited_examples.append((
                    record["address_text"], record["name"], child_size, ancestor_end
                ))
        else:
            inherited_bound["CHILD_COVERS_ANCESTOR_SINGLE_ELEMENT_END"] += 1

        ancestor_size = record["max_ancestor_candidate"]
        if child_size is None:
            inherited_size_bound["NO_CHILD_CANDIDATE"] += 1
        elif ancestor_size is None:
            inherited_size_bound["NO_ANCESTOR_CANDIDATE"] += 1
        elif child_size < ancestor_size:
            inherited_size_bound["CHILD_BELOW_MAX_ANCESTOR_CANDIDATE"] += 1
            if len(inherited_size_examples) < 20:
                inherited_size_examples.append((
                    record["address_text"], record["name"], child_size, ancestor_size
                ))
        else:
            inherited_size_bound["CHILD_COVERS_MAX_ANCESTOR_CANDIDATE"] += 1

    return (
        relevant, edges, parent_category, cycles, inheritance,
        monotonic_examples, inherited_bound, inherited_examples,
        inherited_size_bound, inherited_size_examples, missing_parent
    )


def run():
    tag = os.environ.get("SP_REPORT_TAG") or time.strftime("%Y%m%d_%H%M%S", time.localtime())
    archive_root = Path.home() / "SilverPalace_Core_SDK_Archive"
    report_dir = archive_root / "archive" / "reports" / "probes"
    report_dir.mkdir(parents=True, exist_ok=True)
    report = report_dir / f"SilverPalace_Class_Struct_Size_Semantics_Recon_CP89R1_{tag}.txt"
    if report.exists():
        fail(f"Refusing to overwrite existing report: {report}")
    if not DB.is_file():
        fail(f"CP37 database missing: {DB}")
    before_size = DB.stat().st_size
    before_sha = sha256_file(DB)
    if before_size != EXPECTED_BYTES or before_sha != EXPECTED_SHA256:
        fail("CP37 database identity differs from the pinned input")

    uri = "file:" + str(DB.resolve()).replace("?", "%3F") + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA query_only=ON")
        if connection.execute("PRAGMA query_only").fetchone()[0] != 1:
            fail("SQLite query_only is not enabled")
        quick_check = connection.execute("PRAGMA quick_check").fetchone()[0]
        if quick_check != "ok":
            fail(f"CP37 quick_check failed: {quick_check}")
        manifest, table_counts, indexes = validate_database(connection)
        (
            types, categories, raw58, raw5c, candidate_values,
            raw_header_status, header_examples
        ) = load_types(connection)
        field_counts, invalid_fields, field_examples = load_fields(connection, types)
        (
            relevant, edges, parent_categories, cycles, inheritance,
            monotonic_examples, inherited_bound, inherited_examples,
            inherited_size_bound, inherited_size_examples, missing_parent
        ) = analyze_hierarchy(types)

        direct_bound = collections.Counter()
        direct_bound_examples = []
        for record in relevant.values():
            if record["own_field_count"] == 0:
                direct_bound["NO_DIRECT_FIELDS"] += 1
            elif record["max_own_end"] is None:
                direct_bound["NO_USABLE_SINGLE_ELEMENT_END"] += 1
            elif record["candidate"] is None:
                direct_bound["NO_CANDIDATE_SIZE"] += 1
            elif record["candidate"] < record["max_own_end"]:
                direct_bound["CANDIDATE_BELOW_OWN_SINGLE_ELEMENT_END"] += 1
                if len(direct_bound_examples) < 20:
                    direct_bound_examples.append((
                        record["address_text"], record["name"], record["category"],
                        record["candidate"], record["max_own_end"], record["own_field_count"]
                    ))
            else:
                direct_bound["CANDIDATE_COVERS_OWN_SINGLE_ELEMENT_END"] += 1

        zero_candidates = {
            category: sum(
                1 for record in relevant.values()
                if record["category"] == category and record["candidate"] == 0
            )
            for category in sorted(CATEGORY_SET)
        }
        candidate_stats = {}
        for category in sorted(CATEGORY_SET):
            values = [
                record["candidate"] for record in relevant.values()
                if record["category"] == category and record["candidate"] is not None
            ]
            candidate_stats[category] = {
                "rows": len(values),
                "unique_values": len(set(values)),
                "min": min(values) if values else None,
                "max": max(values) if values else None,
                "zero": zero_candidates[category],
            }

        after_size = DB.stat().st_size
        after_sha = sha256_file(DB)
        if (after_size, after_sha) != (before_size, before_sha):
            fail("CP37 database changed during read-only reconnaissance")
    finally:
        connection.close()

    lines = [
        "SILVER PALACE CP89R1 — UCLASS / USCRIPTSTRUCT +0x58 SEMANTICS RECONNAISSANCE",
        "===========================================================================",
        "Read-only analysis of the existing CP37 SQLite model. No core, IDA or live-process access.",
        f"CP37_PATH={DB}",
        f"CP37_BYTES={before_size}",
        f"CP37_SHA256={before_sha}",
        f"CP37_QUICK_CHECK={quick_check}",
        f"CP37_MANIFEST={tuple(manifest)!r}",
        f"CP37_TABLE_COUNTS={table_counts!r}",
        f"CP37_REQUIRED_INDEXES_PRESENT={sorted(indexes)!r}",
        f"TYPE_CATEGORY_COUNTS={dict(categories)!r}",
        f"UCLASS_USCRIPTSTRUCT_ROWS={len(relevant)}",
        f"TYPE_RAW_HEADER_EXTENT_NOTE_COUNTS={dict(raw_header_status)!r}",
        f"RAW_PLUS_0X58_DWORD_DISTRIBUTION={dict(raw58.most_common(24))!r}",
        f"RAW_PLUS_0X5C_DWORD_DISTRIBUTION={dict(raw5c.most_common(16))!r}",
        f"PLUS_0X58_CANDIDATE_STATS={candidate_stats!r}",
        f"PLUS_0X58_HEADER_PROVENANCE_EXAMPLES={header_examples!r}",
        f"SUPERSTRUCT_PARENT_CATEGORY_COUNTS={dict(parent_categories)!r}",
        f"UCLASS_USCRIPTSTRUCT_SUPERSTRUCT_EDGES={len(edges)}",
        f"UCLASS_USCRIPTSTRUCT_SUPERSTRUCT_CYCLES={cycles}",
        f"SUPERSTRUCT_CATEGORY_MISMATCHES={len(missing_parent)}",
        f"SUPERSTRUCT_CATEGORY_MISMATCH_EXAMPLES={missing_parent[:12]!r}",
        f"DIRECT_FFIELD_COUNTS_BY_OWNER_CATEGORY={dict(field_counts)!r}",
        f"INVALID_FIELD_SCALAR_COUNTS={dict(invalid_fields)!r}",
        f"DIRECT_OWNER_SINGLE_ELEMENT_BOUND_COUNTS={dict(direct_bound)!r}",
        f"DIRECT_OWNER_BOUND_FAILURE_EXAMPLES={direct_bound_examples!r}",
        f"FIELD_END_EXAMPLES_BY_CATEGORY={dict(field_examples)!r}",
        f"INHERITANCE_SIZE_MONOTONICITY_COUNTS={dict(inheritance)!r}",
        f"CHILD_SIZE_BELOW_PARENT_EXAMPLES={monotonic_examples!r}",
        f"INHERITED_SINGLE_ELEMENT_LOWER_BOUND_COUNTS={dict(inherited_bound)!r}",
        f"INHERITED_LOWER_BOUND_FAILURE_EXAMPLES={inherited_examples!r}",
        f"INHERITED_SIZE_CANDIDATE_COVERAGE_COUNTS={dict(inherited_size_bound)!r}",
        f"INHERITED_SIZE_CANDIDATE_FAILURE_EXAMPLES={inherited_size_examples!r}",
        "ARRAY_DIM_STATUS=UNAVAILABLE_IN_CP37_METADATA; CP87_FOUND_NO_ARRAYDIM_LIKE_KEYS",
        "FPROPERTY_PLUS_0X30_STATUS=ELEMENTSIZE_CONFIRMED_BY_CP80",
        "FPROPERTY_PLUS_0X44_STATUS=OFFSET_INTERNAL_CANDIDATE_ONLY; EXACT_MEMBER_NAME_NOT_PROMOTED",
        "CP89R1_BUGFIX=analyze_hierarchy returns missing_parent and run unpacks it explicitly.",
        "PLUS_0X58_STATUS=RAW_DWORD_CANDIDATE; CP37_PROPERTIES_SIZE_COLUMN_IS_A_DIRECT_COPY",
        "PLUS_0X5C_STATUS=RAW_DWORD_ONLY; SEMANTICS_NOT_PROMOTED",
        "SEMANTIC_LIMIT=Single-element field ends are lower bounds only; they do not prove complete class size or account for unknown array dimensions/padding.",
        "SEMANTIC_LIMIT=Field +0x44 is an unpromoted Offset_Internal candidate; inherited field-end comparisons assume a common absolute offset coordinate and are diagnostic only.",
        "SEMANTIC_LIMIT=Monotonicity and owner-bound correlations are consistency evidence, not direct proof of a C++ member name or allocation extent.",
        f"CP37_BYTES_AFTER={after_size}",
        f"CP37_SHA256_AFTER={after_sha}",
        "SQLITE_OPEN_MODE=READ_ONLY",
        "SQLITE_QUERY_ONLY=1",
        "SQLITE_WRITES=0",
        "CORE_READ=NO",
        "NEW_CORE_CAPTURE=NO",
        "LIVE_PROCESS_ACCESS=NO",
        "IDA_ACCESS=NO",
        "IDA_CHANGED=NO",
        "GAME_MEMORY_WRITTEN=NO",
        "CP37_INPUT_MODIFIED=NO",
        "CP89R1_STATUS=RECONNAISSANCE_COMPLETE",
        "PLUS_0X58_PROPERTIES_SIZE_VALIDATED=NO",
    ]
    text = "\n".join(lines) + "\n"
    with report.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    print(text, end="")
    print(f"CP89R1_REPORT_PATH={report}")
    print(f"CP89R1_REPORT_BYTES={report.stat().st_size}")
    print(f"CP89R1_REPORT_SHA256={sha256_file(report)}")
    print("CP89R1_FINAL_STATUS=PASS")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        self_test()
    else:
        try:
            run()
        except Exception as exc:
            print(f"CP89R1_STATUS=FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
            raise SystemExit(1)
