#!/usr/bin/env python3
import collections
import gzip
import hashlib
import json
import mmap
import os
import struct
import sqlite3
import sys
import time
import traceback
from pathlib import Path

import uobject_reflection_relationship_validation_probe as relationship
import core_address_space_probe as core_reader
import guobjectarray_discovery_probe as discovery

CORE = Path.home() / "sp.multikey.core"
REGISTRY = relationship.DATASET
CP32_CANDIDATES = (
    Path("/tmp/SilverPalace_CP41_20261221_120103/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz"),
    Path("/tmp/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz"),
)
CP32_BYTES = 15_191_073
CP32_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP37_DB_CANDIDATES = (Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite",)
CP37_DB_BYTES = 998_715_392
CP37_DB_SHA256 = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP37_REF_ROWS = 234_149
RUN_TAG = os.environ.get("SP_REPORT_TAG") or time.strftime("%Y%m%d_%H%M%S", time.gmtime())
REPORT_PATH = Path(f"/tmp/SilverPalace_Reflection_Relationship_Exceptions_CP46_{RUN_TAG}.txt")
CORE_BYTES = 11_733_532_672
PREFERRED_ARRAY = 0x10D535EB8
RUNTIME_ARRAY = 0x10DA05EB8
ARRAY_HEADER = (0x78B3777B0, 0, 0x100000, 379_591, 16, 6)
FIELD_BASE_NAME = "Field"
MAX_CHAIN = 100_000

def fail(message):
    raise RuntimeError(message)

def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def ptr(value):
    return relationship.parse_pointer(value)

def read_exact(space, address, size):
    return relationship.read_exact(space, address, size)

def detect_cycles(edges):
    done = set()
    cycles = []
    for start in edges:
        if start in done:
            continue
        path = []
        positions = {}
        current = start
        while current in edges and current not in done and current not in positions:
            positions[current] = len(path)
            path.append(current)
            current = edges[current]
        if current in positions:
            cycles.append(path[positions[current]:] + [current])
        done.update(path)
    return cycles

def load_cp32():
    cp32 = next((path for path in CP32_CANDIDATES if path.is_file()), None)
    if cp32 is None:
        fail("Pinned CP32 dataset not found in either known path: " + " | ".join(map(str, CP32_CANDIDATES)))
    size = cp32.stat().st_size
    digest = sha256_file(cp32)
    if size != CP32_BYTES or digest != CP32_SHA256:
        fail(f"CP32 identity mismatch: bytes={size} sha256={digest}")
    types = {}
    counts = collections.Counter()
    manifest = None
    with gzip.open(cp32, "rt", encoding="utf-8", newline="") as handle:
        for line_no, line in enumerate(handle):
            if not line.endswith("\n"):
                fail(f"CP32 JSONL row {line_no} lacks final newline")
            row = json.loads(line)
            kind = row.get("record_type")
            counts[kind] += 1
            if line_no == 0:
                manifest = row
                if kind != "sdk_manifest" or row.get("schema_version") != "silver-palace-core-sdk/1":
                    fail("CP32 manifest/schema mismatch")
            elif kind == "sdk_type":
                address = ptr(row.get("address"))
                if not address or address in types:
                    fail(f"Invalid/duplicate CP32 type address at row {line_no}")
                types[address] = row
    expected = {
        "sdk_manifest": 1,
        "sdk_type": 40_639,
        "sdk_chain": 32_726,
        "sdk_alias": 53,
        "sdk_field": 132_274,
    }
    if dict(counts) != expected:
        fail(f"CP32 record counts mismatch: {dict(counts)!r}")
    if manifest.get("source_catalog_sha256") != "3c398b17fb856e69c99fe6bbba061a317617f493e06bd2a935469952336ab06b":
        fail("CP32 source catalog fingerprint mismatch")
    uclasses = {address: row for address, row in types.items() if row.get("source_category") == "UCLASS"}
    if len(uclasses) != 8_542:
        fail(f"Canonical UClass count mismatch: {len(uclasses)}")
    return cp32, types, uclasses, counts

def build_field_class_set(uclasses):
    named = [address for address, row in uclasses.items() if row.get("name") == FIELD_BASE_NAME]
    if len(named) != 1:
        fail(f"Expected exactly one UClass named {FIELD_BASE_NAME!r}, found {len(named)}")
    field_base = named[0]
    parents = {address: ptr(row.get("super_struct_ref")) for address, row in uclasses.items()}
    class_field = set()
    unresolved = []
    cycles = []
    for address in uclasses:
        path = []
        seen = set()
        current = address
        found = False
        while current:
            if current == field_base:
                found = True
                break
            if current in seen:
                cycles.append((address, current))
                break
            seen.add(current)
            path.append(current)
            if current not in parents:
                unresolved.append((address, current))
                break
            current = parents[current]
        if found:
            class_field.add(address)
    return field_base, parents, class_field, unresolved, cycles


def address_text(value):
    return f"0x{value:X}"


def generated_struct_relation_kind(name):
    if name == "AnimBlueprintGeneratedConstantData":
        return "UCLASS_STRUCT_POINTER"
    if name == "AnimBlueprintGeneratedMutableData":
        return "FSTRUCTPROPERTY_REFERENCE"
    return None


def load_cp37_database():
    path = next((candidate for candidate in CP37_DB_CANDIDATES if candidate.is_file()), None)
    if path is None:
        fail("Pinned CP37 SQLite database not found: " + " | ".join(map(str, CP37_DB_CANDIDATES)))
    size = path.stat().st_size
    digest = sha256_file(path)
    if size != CP37_DB_BYTES or digest != CP37_DB_SHA256:
        fail(f"CP37 database identity mismatch: bytes={size} sha256={digest}")
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    connection.execute("PRAGMA query_only=ON")
    integrity = connection.execute("PRAGMA quick_check").fetchone()[0]
    if integrity != "ok":
        connection.close()
        fail(f"CP37 database quick_check failed: {integrity!r}")
    manifest = connection.execute(
        "SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count "
        "FROM sdk_manifest WHERE singleton=1"
    ).fetchone()
    if not manifest or manifest[1] != CP32_SHA256 or manifest[2] != CP32_BYTES or manifest[3] != CP37_REF_ROWS:
        connection.close()
        fail(f"CP37 database manifest mismatch: {manifest!r}")
    counts = {
        "sdk_type": connection.execute("SELECT COUNT(*) FROM sdk_type").fetchone()[0],
        "sdk_field": connection.execute("SELECT COUNT(*) FROM sdk_field").fetchone()[0],
        "sdk_property_ref": connection.execute("SELECT COUNT(*) FROM sdk_property_ref").fetchone()[0],
    }
    expected = {"sdk_type": 40_639, "sdk_field": 132_274, "sdk_property_ref": CP37_REF_ROWS}
    if counts != expected:
        connection.close()
        fail(f"CP37 database row counts mismatch: {counts!r}")
    class_rows = connection.execute(
        "SELECT address,properties_size_candidate FROM sdk_type "
        "WHERE name='Class' AND source_category='UCLASS'"
    ).fetchall()
    if len(class_rows) != 1 or not class_rows[0][1]:
        connection.close()
        fail(f"CP37 UClass size candidate row missing/ambiguous: {class_rows!r}")
    size_candidate = int(class_rows[0][1])
    if size_candidate < 0x118 or size_candidate > 0x1000 or size_candidate % 8:
        connection.close()
        fail(f"Implausible CP37 UClass PropertiesSize candidate: 0x{size_candidate:X}")
    return path, connection, manifest[0], counts, class_rows[0][0], size_candidate


def audit_generated_struct_relations(space, objects, uclasses, missing_from_children, report):
    db_path, connection, schema_version, db_counts, db_class_address, class_size = load_cp37_database()
    try:
        class_va_rows = [address for address, row in uclasses.items() if row.get("name") == "Class"]
        if len(class_va_rows) != 1:
            fail(f"Expected one canonical UClass named Class, got {len(class_va_rows)}")
        class_va = class_va_rows[0]
        if db_class_address != address_text(class_va):
            fail(f"CP37 Class type address mismatch: db={db_class_address!r} core=0x{class_va:X}")
        class_size_raw, rr = read_exact(space, class_va + 0x58, 4)
        if class_size_raw is None:
            fail("Cannot read Class +0x58 size candidate: " + rr.status)
        class_size_core = struct.unpack("<i", class_size_raw)[0]
        if class_size_core != class_size:
            fail(f"Class +0x58 size candidate mismatch: CP37={class_size} core={class_size_core}")

        generated = {}
        owner_targets = collections.defaultdict(list)
        for target_va in sorted(missing_from_children):
            target = objects[target_va]
            owner_va = target.get("outer_va") or 0
            owner = objects.get(owner_va)
            if target.get("class_type") != "ScriptStruct":
                fail(f"Unexpected missing Child UField metaclass at 0x{target_va:X}: {target.get('class_type')!r}")
            if target.get("name") not in {"AnimBlueprintGeneratedConstantData", "AnimBlueprintGeneratedMutableData"}:
                fail(f"Unexpected generated ScriptStruct name at 0x{target_va:X}: {target.get('name')!r}")
            if owner_va not in uclasses or owner is None or owner.get("class_type") != "AnimBlueprintGeneratedClass":
                fail(f"Generated ScriptStruct Outer is not a canonical AnimBlueprintGeneratedClass: 0x{target_va:X}")
            type_row = connection.execute(
                "SELECT name,object_class,source_category FROM sdk_type WHERE address=?",
                (address_text(target_va),),
            ).fetchone()
            if type_row != (target.get("name"), "ScriptStruct", "USCRIPTSTRUCT"):
                fail(f"CP32 canonical type row mismatch for generated struct 0x{target_va:X}: {type_row!r}")
            generated[target_va] = {
                "name": target.get("name"),
                "owner_va": owner_va,
                "owner_name": owner.get("name"),
            }
            owner_targets[owner_va].append(target_va)

        all_targets = set(generated)
        constant_targets = {va for va, row in generated.items() if row["name"] == "AnimBlueprintGeneratedConstantData"}
        mutable_targets = {va for va, row in generated.items() if row["name"] == "AnimBlueprintGeneratedMutableData"}
        if (len(generated), len(owner_targets), len(constant_targets), len(mutable_targets)) != (58, 34, 34, 24):
            fail(
                "CP44 generated-struct population mismatch: "
                f"targets={len(generated)} owners={len(owner_targets)} "
                f"constant={len(constant_targets)} mutable={len(mutable_targets)}"
            )
        for owner_va, target_vas in owner_targets.items():
            owner_constant_count = sum(generated[va]["name"] == "AnimBlueprintGeneratedConstantData" for va in target_vas)
            owner_mutable_count = sum(generated[va]["name"] == "AnimBlueprintGeneratedMutableData" for va in target_vas)
            if owner_constant_count != 1 or owner_mutable_count > 1:
                fail(
                    f"Generated-struct per-owner multiplicity mismatch for 0x{owner_va:X}: "
                    f"constant={owner_constant_count} mutable={owner_mutable_count}"
                )
        property_refs = {}
        property_owner_matches = set()
        for target_va, row in generated.items():
            refs = connection.execute(
                "SELECT source_field_ref,source_field_name,source_field_class,source_owner_type_ref,"
                "source_owner_type_name,slot_offset,relation_kind,target_address,target_name,target_class,"
                "validation_status,target_export_status "
                "FROM sdk_property_ref WHERE target_address=? ORDER BY source_field_ref,slot_offset",
                (address_text(target_va),),
            ).fetchall()
            property_refs[target_va] = refs
            for ref in refs:
                if (
                    ref[2] == "StructProperty"
                    and ref[3] == address_text(row["owner_va"])
                    and ref[5] == "+0x70"
                    and ref[6] == "REGISTRY_TYPE_REFERENCE"
                    and ref[4] == row["owner_name"]
                    and ref[8] == row["name"]
                    and ref[9] == "ScriptStruct"
                    and ref[10] == "UOBJECT_REGISTRY_TARGET_VERIFIED"
                    and ref[11] == "REFLECTION_TYPE_EXPORTED"
                ):
                    property_owner_matches.add(target_va)

        class_object_bytes = {}
        owner_read_errors = []
        class_pointer_hits = collections.defaultdict(list)
        for owner_va in sorted(owner_targets):
            owner_node = objects[owner_va]
            raw, rr = read_exact(space, owner_va, class_size)
            if raw is None:
                owner_read_errors.append((owner_va, rr.status))
                continue
            if raw[:0x28].hex() != owner_node.get("raw_header_hex"):
                owner_read_errors.append((owner_va, "REGISTRY_HEADER_MISMATCH"))
                continue
            class_object_bytes[owner_va] = raw
            for offset in range(0x28, class_size - 7, 8):
                pointer = struct.unpack_from("<Q", raw, offset)[0]
                if pointer in all_targets:
                    class_pointer_hits[pointer].append((owner_va, offset))

        target_property_match = {}
        target_class_pointer_match = {}
        generated_rows = []
        mutable_source_fields = []
        unresolved = 0
        for target_va, row in sorted(generated.items()):
            refs = property_refs[target_va]
            own_refs = [
                ref for ref in refs
                if ref[2] == "StructProperty"
                and ref[3] == address_text(row["owner_va"])
                and ref[5] == "+0x70"
                and ref[6] == "REGISTRY_TYPE_REFERENCE"
                and ref[4] == row["owner_name"]
                and ref[8] == row["name"]
                and ref[9] == "ScriptStruct"
                and ref[10] == "UOBJECT_REGISTRY_TARGET_VERIFIED"
                and ref[11] == "REFLECTION_TYPE_EXPORTED"
            ]
            pointer_hits = [
                (owner_va, offset)
                for owner_va, offset in class_pointer_hits.get(target_va, [])
                if owner_va == row["owner_va"]
            ]
            target_property_match[target_va] = len(own_refs) == 1
            if row["name"] == "AnimBlueprintGeneratedMutableData" and len(own_refs) == 1:
                mutable_source_fields.append(own_refs[0][0])
            all_class_hits = class_pointer_hits.get(target_va, [])
            target_class_pointer_match[target_va] = len(pointer_hits) == 1 and len(all_class_hits) == 1
            relation = generated_struct_relation_kind(row["name"])
            if relation == "FSTRUCTPROPERTY_REFERENCE":
                resolved = target_property_match[target_va]
                relation = "SAME_OWNER_FSTRUCTPROPERTY_STRUCT_REFERENCE"
            elif relation == "UCLASS_STRUCT_POINTER":
                resolved = target_class_pointer_match[target_va]
                relation = "SAME_OWNER_UCLASS_QWORD_REFERENCE"
            else:
                resolved = False
                relation = "UNCLASSIFIED_GENERATED_STRUCT"
            if not resolved:
                unresolved += 1
            generated_rows.append((target_va, row, own_refs, pointer_hits, relation, resolved))
            report.append(
                f"GENERATED_STRUCT_RELATION target=0x{target_va:X} name={row['name']!r} "
                f"owner=0x{row['owner_va']:X} owner_name={row['owner_name']!r} "
                f"property_ref_count={len(refs)} same_owner_structproperty_plus70={len(own_refs)} "
                f"class_object_pointer_hits={len(pointer_hits)} relation={relation} resolved={int(resolved)}"
            )
            for ref in own_refs:
                report.append(
                    f"GENERATED_STRUCT_PROPERTY_REF target=0x{target_va:X} "
                    f"source_field=0x{int(ref[0], 16):X} source_name={ref[1]!r} "
                    f"source_class={ref[2]!r} source_owner=0x{int(ref[3], 16):X} "
                    f"source_owner_name={ref[4]!r} slot={ref[5]} target_class={ref[9]!r}"
                )
            for owner_va, offset in pointer_hits:
                report.append(
                    f"GENERATED_STRUCT_CLASS_POINTER target=0x{target_va:X} "
                    f"source_owner=0x{owner_va:X} source_owner_name={row['owner_name']!r} "
                    f"offset=+0x{offset:X}"
                )

        constant_offsets = collections.Counter()
        for target_va in constant_targets:
            owner_va = generated[target_va]["owner_va"]
            own_hits = [(source_owner, offset) for source_owner, offset in class_pointer_hits.get(target_va, []) if source_owner == owner_va]
            if len(own_hits) == 1:
                constant_offsets[own_hits[0][1]] += 1
        candidate_offsets = [offset for offset, count in constant_offsets.items() if count == len(constant_targets)]
        unique_constant_slot = len(candidate_offsets) == 1 and len(constant_targets) > 0
        global_slot_matches = 0
        global_slot_wrong_owner = 0
        if unique_constant_slot:
            slot = candidate_offsets[0]
            target_owner_map = {target_va: row["owner_va"] for target_va, row in generated.items() if target_va in constant_targets}
            for owner_va in uclasses:
                pointer_raw, rr = read_exact(space, owner_va + slot, 8)
                if pointer_raw is None:
                    fail(f"Cannot read candidate UClass slot +0x{slot:X} for 0x{owner_va:X}: {rr.status}")
                pointer = struct.unpack("<Q", pointer_raw)[0]
                if pointer in target_owner_map:
                    global_slot_matches += 1
                    if target_owner_map[pointer] != owner_va:
                        global_slot_wrong_owner += 1
        else:
            slot = None

        mutable_source_fields_unique = len(mutable_source_fields) == len(set(mutable_source_fields)) == len(mutable_targets)
        constant_valid = sum(
            1 for target_va in constant_targets
            if target_class_pointer_match.get(target_va, False)
        )
        mutable_valid = sum(
            1 for target_va in mutable_targets
            if target_property_match.get(target_va, False)
        )
        all_owner_targets_reciprocal = all(
            objects[va].get("outer_va") == owner_va
            for owner_va, targets in owner_targets.items()
            for va in targets
        )
        class_pointer_offset_counts = collections.Counter(
            offset for target_va in constant_targets
            for source_owner, offset in class_pointer_hits.get(target_va, [])
            if source_owner == generated[target_va]["owner_va"]
        )
        report.extend([
            "",
            "ANIMBLUEPRINT GENERATED STRUCT DEDICATED RELATIONSHIP AUDIT",
            f"CP37_DATABASE={db_path}",
            f"CP37_DATABASE_BYTES={CP37_DB_BYTES}",
            f"CP37_DATABASE_SHA256={CP37_DB_SHA256}",
            f"CP37_DATABASE_SCHEMA={schema_version!r}",
            f"CP37_DATABASE_COUNTS={db_counts!r}",
            f"UCLASS_CLASS_SIZE_CANDIDATE=0x{class_size:X}",
            f"UCLASS_CLASS_SIZE_RAW_MATCH={int(class_size_core == class_size)}",
            f"GENERATED_STRUCT_TARGETS={len(generated)}",
            f"GENERATED_STRUCT_OWNING_CLASSES={len(owner_targets)}",
            f"GENERATED_CONSTANT_DATA_TARGETS={len(constant_targets)}",
            f"GENERATED_MUTABLE_DATA_TARGETS={len(mutable_targets)}",
            f"GENERATED_STRUCT_SAME_OWNER_FSTRUCTPROPERTY_MATCHES={len(property_owner_matches)}",
            f"GENERATED_CONSTANT_DATA_CLASS_POINTER_MATCHES={constant_valid}",
            f"GENERATED_MUTABLE_DATA_PROPERTY_MATCHES={mutable_valid}",
            f"GENERATED_MUTABLE_DATA_SOURCE_FIELDS_UNIQUE={int(mutable_source_fields_unique)}",
            f"GENERATED_CONSTANT_DATA_CLASS_POINTER_SLOT_OFFSETS={dict(sorted(class_pointer_offset_counts.items()))!r}",
            f"GENERATED_CONSTANT_DATA_UNIQUE_COMMON_SLOT={int(unique_constant_slot)}",
            f"GENERATED_CONSTANT_DATA_COMMON_SLOT_OFFSET={('+0x' + format(slot, 'X')) if slot is not None else 'NONE'}",
            f"GENERATED_CONSTANT_DATA_COMMON_SLOT_GLOBAL_MATCHES={global_slot_matches}",
            f"GENERATED_CONSTANT_DATA_COMMON_SLOT_WRONG_OWNER={global_slot_wrong_owner}",
            f"GENERATED_STRUCT_OWNER_READ_ERRORS={len(owner_read_errors)}",
            f"GENERATED_STRUCT_UNRESOLVED={unresolved}",
            f"GENERATED_STRUCT_ALL_OUTER_RECIPROCAL={int(all_owner_targets_reciprocal)}",
        ])
        for owner_va, reason in owner_read_errors:
            report.append(f"GENERATED_STRUCT_OWNER_READ_ERROR owner=0x{owner_va:X} reason={reason}")
        report.append(f"GENERATED_STRUCT_RELATIONSHIP_CLOSURE={int(unresolved == 0 and not owner_read_errors and unique_constant_slot and global_slot_matches == len(constant_targets) and global_slot_wrong_owner == 0 and constant_valid == len(constant_targets) and mutable_valid == len(mutable_targets) and mutable_source_fields_unique and all_owner_targets_reciprocal)}")
        return {
            "unresolved": unresolved + len(owner_read_errors),
            "constant_valid": constant_valid,
            "mutable_valid": mutable_valid,
            "mutable_source_fields_unique": mutable_source_fields_unique,
            "unique_constant_slot": unique_constant_slot,
            "global_slot_matches": global_slot_matches,
            "global_slot_wrong_owner": global_slot_wrong_owner,
            "owner_read_errors": len(owner_read_errors),
            "all_outer_reciprocal": all_owner_targets_reciprocal,
            "closure": unresolved == 0 and not owner_read_errors and unique_constant_slot and global_slot_matches == len(constant_targets) and global_slot_wrong_owner == 0 and constant_valid == len(constant_targets) and mutable_valid == len(mutable_targets) and mutable_source_fields_unique and all_owner_targets_reciprocal,
        }
    finally:
        connection.close()

def run():
    started = time.perf_counter()
    if not CORE.is_file() or CORE.stat().st_size != CORE_BYTES:
        fail(f"Existing core missing or byte-size mismatch: {CORE}")
    cp32, types, uclasses, cp32_counts = load_cp32()
    objects, _ = relationship.load_dataset()
    if len(objects) != 375_561:
        fail(f"Registry object count mismatch: {len(objects)}")
    field_base, class_parents, field_class_descs, class_unresolved, class_cycles = build_field_class_set(uclasses)
    field_nodes = {
        address: node for address, node in objects.items()
        if node.get("class_va") in field_class_descs
    }
    if not field_nodes:
        fail("No UField-derived UObject instances found")

    fd = os.open(CORE, os.O_RDONLY)
    try:
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed = core_reader.parse_core_segments(data, CORE.stat().st_size)
            space = core_reader.CoreAddressSpace(data, parsed["segments"], CORE.stat().st_size)
            images = discovery.find_main_image_slide(data, parsed["segments"])
            if len(images) != 1:
                fail(f"Expected one embedded main image, found {len(images)}")
            image = images[0][1]
            runtime_array = PREFERRED_ARRAY + image["slide"]
            if runtime_array != RUNTIME_ARRAY:
                fail(f"Runtime UObject array mismatch: 0x{runtime_array:X}")
            array_raw, rr = read_exact(space, runtime_array, 0x20)
            if array_raw is None:
                fail("UObject array header read failed: " + rr.status)
            array_header = struct.unpack("<QQIIII", array_raw)
            if array_header != ARRAY_HEADER:
                fail(f"UObject array header mismatch: {array_header!r}")
            chunk_raw, rr = read_exact(space, array_header[0], 16 * 8)
            if chunk_raw is None:
                fail("UObject chunk table read failed: " + rr.status)
            chunks = [struct.unpack_from("<Q", chunk_raw, i * 8)[0] for i in range(16)]
            for index in range(16):
                if index < array_header[5]:
                    if not chunks[index] or space.classify(chunks[index])[0] != "FILE_BACKED":
                        fail(f"Active UObject chunk {index} is not file-backed")
                elif chunks[index]:
                    fail(f"Inactive UObject chunk {index} is non-NULL")

            report = [
                "SILVER PALACE REFLECTION RELATIONSHIP EXCEPTION DETAILS — CP46",
                "====================================================",
                f"CoreBytes={CORE.stat().st_size}",
                f"CoreSlide=0x{image['slide']:X}",
                f"RegistryObjects={len(objects)}",
                f"CP32Bytes={cp32.stat().st_size}",
                f"CP32SHA256={CP32_SHA256}",
                f"CP32TypeRows={len(types)}",
                f"CanonicalUClassRows={len(uclasses)}",
                f"UFieldBase=0x{field_base:X}",
                f"UFieldDerivedClassDescriptors={len(field_class_descs)}",
                f"UFieldDerivedRegistryObjects={len(field_nodes)}",
                f"UClassSuperGraphCycles={len(class_cycles)}",
                f"UClassSuperGraphUnresolved={len(class_unresolved)}",
            ]

            class_headers = {}
            class_children = {}
            cdo_stats = collections.Counter()
            within_stats = collections.Counter()
            cdo_rows = []
            cdo_null_rows = []
            within_rows = []
            header_errors = []
            cdo_targets = collections.Counter()

            for address, row in uclasses.items():
                node = objects.get(address)
                if node is None:
                    header_errors.append((address, "NOT_IN_REGISTRY"))
                    continue
                metadata = row.get("source_metadata") or {}
                expected_header = metadata.get("raw_header_hex")
                if not isinstance(expected_header, str) or len(expected_header) != 0x60 * 2:
                    header_errors.append((address, "CP32_HEADER_PREFIX_MISSING"))
                    continue
                raw, rr = read_exact(space, address, 0x118)
                if raw is None:
                    header_errors.append((address, "READ_" + rr.status))
                    continue
                if raw[:0x60].hex() != expected_header:
                    header_errors.append((address, "CP32_PREFIX_MISMATCH"))
                    continue
                if raw[:0x28].hex() != node.get("raw_header_hex"):
                    header_errors.append((address, "REGISTRY_PREFIX_MISMATCH"))
                    continue
                if struct.unpack_from("<i", raw, 0x0C)[0] != node["index"]:
                    header_errors.append((address, "INTERNAL_INDEX_MISMATCH"))
                    continue
                if struct.unpack_from("<Q", raw, 0x10)[0] != node["class_va"]:
                    header_errors.append((address, "CLASSPRIVATE_MISMATCH"))
                    continue
                chunk_index = node["index"] // relationship.CHUNK_SIZE
                local_index = node["index"] % relationship.CHUNK_SIZE
                if chunk_index >= len(chunks) or not chunks[chunk_index]:
                    header_errors.append((address, "CHUNK_INDEX_INVALID"))
                    continue
                item_raw, item_rr = read_exact(space, chunks[chunk_index] + local_index * relationship.ITEM_STRIDE, 8)
                if item_raw is None or struct.unpack("<Q", item_raw)[0] != address:
                    header_errors.append((address, "FUOBJECTITEM_RECIPROCAL_MISMATCH"))
                    continue
                class_headers[address] = raw
                super_ptr = struct.unpack_from("<Q", raw, 0x40)[0]
                if super_ptr != ptr(row.get("super_struct_ref")):
                    header_errors.append((address, "SUPERSTRUCT_CP32_MISMATCH"))
                    continue
                children_ptr = struct.unpack_from("<Q", raw, 0x48)[0]
                class_children[address] = children_ptr

                cdo_ptr = struct.unpack_from("<Q", raw, 0x110)[0]
                cdo_targets[cdo_ptr] += 1
                cdo = objects.get(cdo_ptr) if cdo_ptr else None
                if not cdo_ptr:
                    cdo_stats["NULL"] += 1
                    cdo_null_rows.append((address, node))
                elif cdo is None:
                    cdo_stats["NOT_IN_REGISTRY"] += 1
                    status = space.classify(cdo_ptr)[0]
                    cdo_stats["NONREGISTRY_" + status] += 1
                    cdo_rows.append((address, node, cdo_ptr, None, status))
                else:
                    class_match = cdo.get("class_va") == address
                    name_match = (cdo.get("name") or "").startswith("Default__")
                    outer_match = cdo.get("outer_va") == node.get("outer_va")
                    outer = objects.get(cdo.get("outer_va") or 0)
                    outer_package = bool(outer and outer.get("class_type") == "Package")
                    cdo_stats["REGISTRY_TARGET"] += 1
                    cdo_stats["CLASSPRIVATE_MATCH"] += int(class_match)
                    cdo_stats["DEFAULT_NAME_PREFIX"] += int(name_match)
                    cdo_stats["OUTER_SAME_AS_CLASS_OUTER"] += int(outer_match)
                    cdo_stats["OUTER_TARGET_PACKAGE"] += int(outer_package)
                    if class_match and name_match and outer_match and outer_package:
                        cdo_stats["FULL_RELATION_MATCH"] += 1
                    else:
                        reasons = []
                        if not class_match:
                            reasons.append("CLASSPRIVATE")
                        if not name_match:
                            reasons.append("NAME_PREFIX")
                        if not outer_match:
                            reasons.append("OUTER")
                        if not outer_package:
                            reasons.append("OUTER_NOT_PACKAGE")
                        cdo_rows.append((address, node, cdo_ptr, cdo, "+".join(reasons)))
                within_ptr = struct.unpack_from("<Q", raw, 0xE0)[0]
                within = objects.get(within_ptr) if within_ptr else None
                if not within_ptr:
                    within_stats["NULL"] += 1
                elif within is None:
                    within_stats["NOT_IN_REGISTRY"] += 1
                    within_stats["NONREGISTRY_" + space.classify(within_ptr)[0]] += 1
                    within_rows.append((address, node, within_ptr, None))
                else:
                    within_stats["REGISTRY_TARGET"] += 1
                    within_stats["TARGET_IS_CANONICAL_UCLASS"] += int(within_ptr in uclasses)
                    if within_ptr not in uclasses:
                        within_rows.append((address, node, within_ptr, within))

            report.extend([
                "",
                "UCLASS HEADER / CHILDREN / CDO VALIDATION",
                f"UCLASS_HEADERS_VALID={len(class_headers)}",
                f"UCLASS_HEADER_ERRORS={len(header_errors)}",
                f"UCLASS_CHILDREN_NON_NULL={sum(1 for value in class_children.values() if value)}",
                f"UCLASS_CHILDREN_NULL={sum(1 for value in class_children.values() if not value)}",
                f"UCLASS_CHILDREN_READABLE_CLASSES={len(class_children)}",
            ])
            for row in header_errors[:80]:
                report.append(f"UCLASS_HEADER_ERROR class=0x{row[0]:X} name={objects.get(row[0], {}).get('name')!r} reason={row[1]}")
            report.extend(["", "CLASSDEFAULTOBJECT COUNTS"])
            for key, value in sorted(cdo_stats.items()):
                report.append(f"CDO_{key}={value}")
            report.append(f"CDO_UNIQUE_TARGETS={sum(1 for address, count in cdo_targets.items() if address and count)}")
            report.append(f"CDO_SHARED_TARGET_GROUPS={sum(1 for address, count in cdo_targets.items() if address and count > 1)}")
            name_index = collections.defaultdict(list)
            for object_va, object_row in objects.items():
                name_index[object_row.get("name") or ""].append(object_va)
            for address, source in cdo_null_rows:
                expected_name = "Default__" + (source.get("name") or "")
                named_targets = name_index.get(expected_name, [])
                exact_class_targets = [target_va for target_va in named_targets if objects[target_va].get("class_va") == address]
                report.append(
                    f"CDO_NULL_CLASS class={source.get('name')!r} class_va=0x{address:X} "
                    f"expected_default_name={expected_name!r} name_matches={len(named_targets)} "
                    f"exact_class_matches={[f'0x{x:X}' for x in exact_class_targets]!r}"
                )

            cdo_target_owners = collections.defaultdict(list)
            for owner_va, owner_raw in class_headers.items():
                target_va = struct.unpack_from("<Q", owner_raw, 0x110)[0]
                if target_va:
                    cdo_target_owners[target_va].append(owner_va)
            report.extend(["", "CDO_NULL_REVERSE_TARGET_AUDIT"])
            cdo_null_reverse_valid = 0
            cdo_null_reverse_unmatched = 0
            for address, source in cdo_null_rows:
                inbound_owners = cdo_target_owners.get(address, [])
                source_meta = objects.get(source.get("class_va") or 0)
                source_outer = objects.get(source.get("outer_va") or 0)
                valid_owners = []
                for owner_va in inbound_owners:
                    owner = objects.get(owner_va) or {}
                    owner_outer = objects.get(owner.get("outer_va") or 0)
                    reciprocal = (
                        source.get("class_va") == owner_va
                        and source.get("name") == "Default__" + (owner.get("name") or "")
                        and source.get("outer_va") == owner.get("outer_va")
                        and source_outer is not None
                        and source_outer.get("class_type") == "Package"
                    )
                    if reciprocal:
                        valid_owners.append(owner_va)
                if len(valid_owners) == 1 and len(inbound_owners) == 1:
                    cdo_null_reverse_valid += 1
                else:
                    cdo_null_reverse_unmatched += 1
                report.append(
                    f"CDO_NULL_REVERSE class={source.get('name')!r} class_va=0x{address:X} "
                    f"classprivate={(source_meta or {}).get('name')!r} "
                    f"outer={(source_outer or {}).get('name')!r} "
                    f"inbound_cdo_owner_count={len(inbound_owners)} "
                    f"inbound_cdo_owners={[objects.get(x, {}).get('name') for x in inbound_owners]!r} "
                    f"reciprocal_owner_count={len(valid_owners)} "
                    f"reciprocal_owners={[objects.get(x, {}).get('name') for x in valid_owners]!r}"
                )
                for owner_va in inbound_owners:
                    owner = objects.get(owner_va) or {}
                    owner_outer = objects.get(owner.get("outer_va") or 0)
                    report.append(
                        f"CDO_NULL_INBOUND_OWNER target=0x{address:X} owner={owner.get('name')!r} "
                        f"owner_va=0x{owner_va:X} owner_classprivate={objects.get(owner.get('class_va') or 0, {}).get('name')!r} "
                        f"owner_outer={(owner_outer or {}).get('name')!r} "
                        f"classprivate_match={int(source.get('class_va') == owner_va)} "
                        f"default_name_match={int(source.get('name') == 'Default__' + (owner.get('name') or ''))} "
                        f"outer_match={int(source.get('outer_va') == owner.get('outer_va'))} "
                        f"outer_package={int(bool(source_outer and source_outer.get('class_type') == 'Package'))}"
                    )
            report.append(f"CDO_NULL_REVERSE_VALID_TARGETS={cdo_null_reverse_valid}")
            report.append(f"CDO_NULL_REVERSE_UNMATCHED={cdo_null_reverse_unmatched}")
            for address, source, target_va, target, reason in cdo_rows:
                outer = objects.get((target or {}).get("outer_va") or 0)
                class_obj = objects.get((target or {}).get("class_va") or 0)
                report.append(
                    f"CDO_EXCEPTION source={source.get('name')!r} source_va=0x{address:X} "
                    f"target_va=0x{target_va:X} reason={reason} "
                    f"target_name={(target or {}).get('name')!r} target_class={(class_obj or {}).get('name')!r} "
                    f"target_outer={(outer or {}).get('name')!r} target_outer_type={(outer or {}).get('class_type')!r}"
                )
            report.extend(["", "CLASSWITHIN COUNTS"])
            for key, value in sorted(within_stats.items()):
                report.append(f"CLASSWITHIN_{key}={value}")
            for address, source, target_va, target in within_rows:
                report.append(
                    f"CLASSWITHIN_EXCEPTION source={source.get('name')!r} source_va=0x{address:X} "
                    f"target_va=0x{target_va:X} target_name={(target or {}).get('name')!r} "
                    f"target_class={(target or {}).get('class_type')!r}"
                )

            next_ptrs = {}
            next_stats = collections.Counter()
            next_examples = []
            next_different_outer_targets = set()
            field_read_errors = []
            for address, node in field_nodes.items():
                raw = class_headers.get(address)
                if raw is None:
                    raw, rr = read_exact(space, address, 0x30)
                    if raw is None:
                        field_read_errors.append((address, "READ_" + rr.status))
                        continue
                    if raw[:0x28].hex() != node.get("raw_header_hex"):
                        field_read_errors.append((address, "REGISTRY_PREFIX_MISMATCH"))
                        continue
                    if struct.unpack_from("<i", raw, 0x0C)[0] != node["index"]:
                        field_read_errors.append((address, "INTERNAL_INDEX_MISMATCH"))
                        continue
                    if struct.unpack_from("<Q", raw, 0x10)[0] != node["class_va"]:
                        field_read_errors.append((address, "CLASSPRIVATE_MISMATCH"))
                        continue
                next_ptr = struct.unpack_from("<Q", raw, 0x28)[0]
                next_ptrs[address] = next_ptr
                if not next_ptr:
                    next_stats["NULL"] += 1
                elif next_ptr not in objects:
                    next_stats["NOT_IN_REGISTRY"] += 1
                    next_stats["NONREGISTRY_" + space.classify(next_ptr)[0]] += 1
                    if len(next_examples) < 80:
                        next_examples.append((address, next_ptr, "NOT_IN_REGISTRY"))
                elif next_ptr not in field_nodes:
                    next_stats["TARGET_NOT_UFIELD_DERIVED"] += 1
                    if len(next_examples) < 80:
                        next_examples.append((address, next_ptr, "TARGET_NOT_UFIELD_DERIVED"))
                else:
                    next_stats["UField_TARGET"] += 1
                    same_outer = objects[next_ptr].get("outer_va") == node.get("outer_va")
                    next_stats["SAME_OUTER" if same_outer else "DIFFERENT_OUTER"] += 1
                    if not same_outer:
                        next_different_outer_targets.add(next_ptr)
                        if len(next_examples) < 80:
                            next_examples.append((address, next_ptr, "DIFFERENT_OUTER"))

            next_edges = {
                source: target for source, target in next_ptrs.items()
                if target and target in field_nodes
            }
            cycles = detect_cycles(next_edges)
            indegree = collections.Counter(next_edges.values())
            report.extend([
                "",
                "UFIELD NEXT GRAPH",
                f"UFIELD_DERIVED_OBJECTS={len(field_nodes)}",
                f"UFIELD_HEADERS_READ={len(next_ptrs)}",
                f"UFIELD_HEADER_ERRORS={len(field_read_errors)}",
                f"UFIELD_NEXT_EDGES={len(next_edges)}",
                f"UFIELD_NEXT_CYCLES={len(cycles)}",
                f"UFIELD_NEXT_ROOTS={len(field_nodes) - len(indegree)}",
                f"UFIELD_NEXT_MULTIPLE_INDEGREE_TARGETS={sum(1 for value in indegree.values() if value > 1)}",
            ])
            for key, value in sorted(next_stats.items()):
                report.append(f"UFIELD_NEXT_{key}={value}")
            for row in field_read_errors[:80]:
                report.append(f"UFIELD_HEADER_ERROR address=0x{row[0]:X} name={objects[row[0]].get('name')!r} reason={row[1]}")
            for source_va, target_va, reason in next_examples:
                source = objects[source_va]
                target = objects.get(target_va)
                report.append(
                    f"UFIELD_NEXT_EXCEPTION source={source.get('name')!r} source_va=0x{source_va:X} "
                    f"source_class={source.get('class_type')!r} target_va=0x{target_va:X} "
                    f"target_name={(target or {}).get('name')!r} target_class={(target or {}).get('class_type')!r} reason={reason}"
                )
            for cycle in cycles[:20]:
                report.append("UFIELD_NEXT_CYCLE=" + " -> ".join(f"0x{x:X}" for x in cycle[:40]))

            child_stats = collections.Counter()
            child_lengths = []
            child_memberships = collections.Counter()
            child_outer_mismatches = []
            child_outer_mismatch_targets = set()
            child_errors = []
            child_chain_nodes = set()
            for class_va, head in class_children.items():
                if not head:
                    child_stats["NULL_HEAD"] += 1
                    continue
                child_stats["NON_NULL_HEAD"] += 1
                if head not in field_nodes:
                    child_stats["HEAD_NOT_UFIELD_DERIVED"] += 1
                    child_errors.append((class_va, head, "HEAD_NOT_UFIELD_DERIVED"))
                    continue
                current = head
                local = set()
                chain_count = 0
                while current:
                    if current in local:
                        child_stats["CYCLE"] += 1
                        child_errors.append((class_va, current, "CYCLE"))
                        break
                    if current not in field_nodes:
                        child_stats["TARGET_NOT_UFIELD_DERIVED"] += 1
                        child_errors.append((class_va, current, "TARGET_NOT_UFIELD_DERIVED"))
                        break
                    local.add(current)
                    chain_count += 1
                    child_memberships[current] += 1
                    child_chain_nodes.add(current)
                    child = objects[current]
                    if child.get("outer_va") == class_va:
                        child_stats["OUTER_MATCH"] += 1
                    else:
                        child_stats["OUTER_MISMATCH"] += 1
                        child_outer_mismatch_targets.add(current)
                        if len(child_outer_mismatches) < 100:
                            child_outer_mismatches.append((class_va, current))
                    nxt = next_ptrs.get(current)
                    if nxt is None:
                        child_stats["NEXT_UNREADABLE"] += 1
                        child_errors.append((class_va, current, "NEXT_UNREADABLE"))
                        break
                    if nxt and nxt not in field_nodes:
                        child_stats["NEXT_TARGET_OUTSIDE_UFIELD_SET"] += 1
                        child_errors.append((class_va, nxt, "NEXT_TARGET_OUTSIDE_UFIELD_SET"))
                        break
                    current = nxt
                    if chain_count > MAX_CHAIN:
                        child_stats["DEPTH_LIMIT"] += 1
                        child_errors.append((class_va, current, "DEPTH_LIMIT"))
                        break
                child_lengths.append(chain_count)
                child_stats["TERMINATED_AT_NULL"] += int(current == 0)
            expected_outer_members = {
                address for address, node in field_nodes.items()
                if node.get("outer_va") in uclasses
            }
            actual_class_members = {
                address for address in child_chain_nodes
                if objects[address].get("outer_va") in uclasses
            }
            missing_from_children = expected_outer_members - actual_class_members
            unowned_in_children = {
                address for address in child_chain_nodes
                if objects[address].get("outer_va") not in uclasses
            }

            generated_relation_result = audit_generated_struct_relations(
                space, objects, uclasses, missing_from_children, report
            )
            report.extend([
                "",
                "UCLASS CHILDREN / UFIELDS NEXT CHAIN AUDIT",
                f"UCLASS_CHILDREN_CHAINS={child_stats['NON_NULL_HEAD']}",
                f"UCLASS_CHILDREN_NULL_HEADS={child_stats['NULL_HEAD']}",
                f"UCLASS_CHILDREN_TOTAL_MEMBERS={len(child_chain_nodes)}",
                f"UCLASS_CHILDREN_TERMINATED_NULL={child_stats['TERMINATED_AT_NULL']}",
                f"UCLASS_CHILDREN_CYCLE_CHAINS={child_stats['CYCLE']}",
                f"UCLASS_CHILDREN_HEAD_NOT_UFIELD={child_stats['HEAD_NOT_UFIELD_DERIVED']}",
                f"UCLASS_CHILDREN_OUTER_MATCH={child_stats['OUTER_MATCH']}",
                f"UCLASS_CHILDREN_OUTER_MISMATCH={child_stats['OUTER_MISMATCH']}",
                f"UCLASS_CHILDREN_SHARED_MEMBERS={sum(1 for count in child_memberships.values() if count > 1)}",
                f"UFIELD_OBJECTS_OUTER_UCLASS={len(expected_outer_members)}",
                f"UFIELD_CLASS_OUTER_MISSING_FROM_CHILDREN={len(missing_from_children)}",
                f"UCLASS_CHILDREN_MEMBER_OUTER_NOT_UCLASS={len(unowned_in_children)}",
                f"UCLASS_CHILDREN_ERRORS={len(child_errors)}",
                f"UCLASS_CHILDREN_AVG_LENGTH={(sum(child_lengths) / len(child_lengths)) if child_lengths else 0:.3f}",
            ])
            for class_va, child_va in child_outer_mismatches:
                report.append(
                    f"CHILD_OUTER_MISMATCH class={objects[class_va].get('name')!r} class_va=0x{class_va:X} "
                    f"child={objects[child_va].get('name')!r} child_va=0x{child_va:X} "
                    f"child_class={objects[child_va].get('class_type')!r} child_outer=0x{objects[child_va].get('outer_va') or 0:X}"
                )
            for class_va, address, reason in child_errors[:100]:
                report.append(f"CHILD_CHAIN_ERROR class=0x{class_va:X} node=0x{address:X} reason={reason}")

            report.extend([
                "",
                "UCLASS_CHILDREN_MISSING_UFIELD_DETAILS",
                f"MISSING_UFIELD_COUNT={len(missing_from_children)}",
                f"MISSING_UFIELD_CLASS_TYPE_COUNTS={dict(collections.Counter(objects[x].get('class_type') for x in missing_from_children))!r}",
                f"MISSING_UFIELD_OWNER_CLASS_COUNTS={dict(collections.Counter(objects[(objects[x].get('outer_va') or 0)].get('name') for x in missing_from_children))!r}",
            ])
            for missing_va in sorted(missing_from_children):
                missing = objects[missing_va]
                owner_va = missing.get("outer_va") or 0
                owner = objects.get(owner_va)
                class_obj = objects.get(missing.get("class_va") or 0)
                next_va = next_ptrs.get(missing_va, 0)
                next_obj = objects.get(next_va) if next_va else None
                report.append(
                    f"MISSING_UFIELD address=0x{missing_va:X} name={missing.get('name')!r} "
                    f"class_type={missing.get('class_type')!r} class_object={(class_obj or {}).get('name')!r} "
                    f"outer_va=0x{owner_va:X} outer_name={(owner or {}).get('name')!r} "
                    f"outer_type={(owner or {}).get('class_type')!r} "
                    f"next_va=0x{next_va:X} next_name={(next_obj or {}).get('name')!r} "
                    f"next_type={(next_obj or {}).get('class_type')!r} "
                    f"next_outer=0x{(next_obj or {}).get('outer_va') or 0:X}"
                )
            report.extend([
                "",
                "UCLASS_CHILDREN_KNOWN_LUA_OVERRIDE_MEMBERS",
                f"UFIELD_NEXT_DIFFERENT_OUTER_TARGETS={len(next_different_outer_targets)}",
                f"CHILDREN_OUTER_MISMATCH_TARGETS={len(child_outer_mismatch_targets)}",
                f"NEXT_CHILD_EXCEPTION_TARGET_SET_MATCH={int(next_different_outer_targets == child_outer_mismatch_targets)}",
            ])
            known_lua_override_count = 0
            unknown_outer_mismatches = 0
            for class_va, child_va in child_outer_mismatches:
                owner = objects[class_va]
                child = objects[child_va]
                outer_obj = objects.get(child.get("outer_va") or 0)
                expected_wrapper_name = "LUA_OVERRIDES_" + (owner.get("name") or "")
                valid_wrapper = (
                    child.get("class_type") == "LuaOverridesClass"
                    and child.get("name") == expected_wrapper_name
                    and outer_obj is not None
                    and child_va in next_different_outer_targets
                )
                if valid_wrapper:
                    known_lua_override_count += 1
                else:
                    unknown_outer_mismatches += 1
                report.append(
                    f"LUA_OVERRIDE_CHILD class={owner.get('name')!r} child={child.get('name')!r} "
                    f"child_class={child.get('class_type')!r} child_outer_name={(outer_obj or {}).get('name')!r} "
                    f"child_outer_class={(outer_obj or {}).get('class_type')!r} valid_wrapper={int(valid_wrapper)}"
                )
            report.append(f"KNOWN_LUA_OVERRIDE_CHILDREN={known_lua_override_count}")
            report.append(f"UNKNOWN_CHILD_OUTER_MISMATCHES={unknown_outer_mismatches}")
            report.extend([
                "",
                "READ STATISTICS",
                f"ReadRequests={space.read_requests}",
                f"ReadSuccesses={space.read_successes}",
                f"ReadFailures={space.read_failures}",
                f"BytesReturned={space.bytes_returned}",
                f"ElapsedSeconds={time.perf_counter() - started:.3f}",
                "CoreAccess=read-only",
                "CoreModified=NO",
                "NewCoreCapture=NO",
                "ProcessAttached=NO",
                "LiveMemoryRead=NO",
                "GameMemoryWritten=NO",
                "IDARead=NO",
                "IDAChanged=NO",
            ])

            hard_errors = (
                header_errors or field_read_errors or class_unresolved or class_cycles or cycles
                or child_errors or next_stats["NOT_IN_REGISTRY"]
                or next_stats["TARGET_NOT_UFIELD_DERIVED"]
                or unknown_outer_mismatches or generated_relation_result["unresolved"]
                or not generated_relation_result["closure"]
                or cdo_null_reverse_unmatched != 0
                or cdo_null_reverse_valid != len(cdo_null_rows)
                or next_different_outer_targets != child_outer_mismatch_targets or cdo_rows
            )
            report.append("RELATIONSHIP_CLOSURE_STATUS=" + ("REVIEW_REQUIRED" if hard_errors else "COMPLETE"))
            report.append(f"REPORT_PATH={REPORT_PATH}")
            REPORT_PATH.write_text("\n".join(report) + "\n", encoding="utf-8")
            print("\n".join(report))
            print(f"REPORT_BYTES={REPORT_PATH.stat().st_size}")
    finally:
        os.close(fd)

def self_test():
    if generated_struct_relation_kind("AnimBlueprintGeneratedConstantData") != "UCLASS_STRUCT_POINTER":
        fail("Generated constant struct relation classifier failed")
    if generated_struct_relation_kind("AnimBlueprintGeneratedMutableData") != "FSTRUCTPROPERTY_REFERENCE":
        fail("Generated mutable struct relation classifier failed")
    if generated_struct_relation_kind("OtherScriptStruct") is not None:
        fail("Unknown generated struct name was incorrectly classified")
    edges = {1: 2, 2: 3, 4: 5}
    if detect_cycles(edges):
        fail("Acyclic graph self-test failed")
    cycle = detect_cycles({1: 2, 2: 3, 3: 1})
    if len(cycle) != 1:
        fail("Cycle graph self-test failed")
    cycle2 = detect_cycles({1: 2, 2: 1, 3: 4, 4: 3})
    if len(cycle2) != 2:
        fail("Multiple-cycle self-test failed")
    if len(CP32_CANDIDATES) != 2 or not CORE.name.endswith(".core"):
        fail("Pinned path self-test failed")
    print("CP46_SELF_TEST=PASS")
    print("FUNCTIONAL_GRAPH_CYCLE_TEST=PASS")
    print("MULTIPLE_CYCLE_TEST=PASS")
    print("READ_ONLY_SOURCE_GATES=PASS")

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        self_test()
    else:
        try:
            run()
        except Exception as exc:
            print(f"CP46_STATUS=FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
            print(traceback.format_exc(), file=sys.stderr)
            raise SystemExit(1)
