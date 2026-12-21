#!/usr/bin/env python3
import argparse
import collections
import gzip
import hashlib
import io
import json
import os
import sqlite3
import struct
import sys
from datetime import datetime
from pathlib import Path

RUN_TAG = os.environ.get("SP_REPORT_TAG") or datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
os.environ["SP_REPORT_TAG"] = RUN_TAG

import ffield_full_chain_validation_probe as cp15
import ffield_property_layout_candidate_validation_probe as cp18
import ffield_property_semantic_relation_validation_probe as cp19

cp14 = cp15.cp14

CORE_BYTES = 11_733_532_672
REGISTRY_PATH = Path("/tmp/SilverPalace_UObject_Registry_20261220.jsonl.gz")
REGISTRY_BYTES = 61_276_873
REGISTRY_SHA256 = "ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672"

CP32_PATH = Path("/tmp/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz")
CP32_BYTES = 15_191_073
CP32_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"

CP37_PATH = Path("/tmp/SilverPalace_SDK_Property_References_CP37_20261221_093301.jsonl.gz")
CP37_BYTES = 6_157_162
CP37_SHA256 = "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673"

EXPECTED_CP32_COUNTS = {
    "sdk_manifest": 1,
    "sdk_type": 40_639,
    "sdk_chain": 32_726,
    "sdk_alias": 53,
    "sdk_field": 132_274,
    "total": 205_693,
}
EXPECTED_CP37_COUNTS = {
    "sdk_property_ref_manifest": 1,
    "sdk_property_ref": 234_149,
    "total": 234_150,
}
NESTED_SLOTS = {
    "ArrayProperty": (0x78,),
    "MapProperty": (0x70, 0x78),
    "SetProperty": (0x70,),
    "OptionalProperty": (0x70,),
}
EXPECTED_NESTED_COUNTS = {
    ("ArrayProperty", 0x78): 7_033,
    ("MapProperty", 0x70): 1_690,
    ("MapProperty", 0x78): 1_690,
    ("SetProperty", 0x70): 336,
    ("OptionalProperty", 0x70): 35,
}
EXPECTED_NAME_MATCHES = {
    ("ArrayProperty", 0x78): 7_033,
    ("MapProperty", 0x70): 1_683,
    ("MapProperty", 0x78): 7,
    ("SetProperty", 0x70): 336,
    ("OptionalProperty", 0x70): 35,
}
TOTAL_NESTED_REFERENCES = 10_784
SCHEMA_VERSION = "silver-palace-core-sdk-nested-ffield/1"
EXTENSION_SIZE = 0x60
POINTER_OFFSETS = tuple(range(0x48, 0x90, 8))
REGISTRY_SLOTS = dict(cp18.REGISTRY_POINTER_SLOTS)
REGISTRY_SLOTS["InterfaceProperty"] = (0x70,)

def fail(message):
    raise RuntimeError(message)


def require(condition, message):
    if not condition:
        fail(message)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_blob_sha(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def reject_duplicate_json_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            fail(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def read_jsonl_gzip(path):
    rows = []
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        for index, line in enumerate(handle):
            require(line.endswith("\n"), f"JSONL row {index} lacks final newline")
            require(line.strip(), f"JSONL row {index} is blank")
            row = json.loads(line, object_pairs_hook=reject_duplicate_json_keys)
            require(isinstance(row, dict), f"JSONL row {index} is not an object")
            rows.append(row)
    return rows


def parse_address(value, label):
    require(isinstance(value, str), f"{label}: expected hexadecimal string")
    require(value.startswith("0x") and len(value) > 2, f"{label}: malformed address {value!r}")
    try:
        number = int(value[2:], 16)
    except ValueError:
        fail(f"{label}: malformed address {value!r}")
    require(number > 0 and number <= 0xFFFFFFFFFFFFFFFF, f"{label}: pointer outside valid range")
    require(value == f"0x{number:X}", f"{label}: non-canonical address {value!r}")
    return number


def pointer_or_null(value, label):
    if value is None or value == "0x0":
        return None
    return parse_address(value, label)


def address_text(value):
    return f"0x{value:X}"


def parse_offset(value):
    require(isinstance(value, str) and value.startswith("+0x"), f"Malformed slot offset: {value!r}")
    try:
        return int(value[3:], 16)
    except ValueError:
        fail(f"Malformed slot offset: {value!r}")


def json_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def nested_name_rule(field_class, offset, parent_name, child_name):
    if field_class == "MapProperty":
        suffix = "_Key" if offset == 0x70 else "_Value"
        expected = parent_name + suffix
        return child_name == expected, expected
    return child_name == parent_name, parent_name


def expected_owner_relation(field, parent_address):
    return field.get("owner_tag") == 0 and field.get("owner_pointer") == parent_address


def group_nested_refs_by_target(refs):
    grouped = collections.defaultdict(list)
    for row in refs:
        target_ref = parse_address(row.get("target_address"), "Nested target")
        grouped[target_ref].append(row)
    for target_ref, rows in grouped.items():
        parents = {row.get("source_field_ref") for row in rows}
        require(len(parents) == 1,
                f"One nested FField address is referenced by multiple parents: {address_text(target_ref)}")
        slot_keys = {(row.get("source_field_ref"), row.get("slot_offset")) for row in rows}
        require(len(slot_keys) == len(rows),
                f"Duplicate nested parent/slot reference for {address_text(target_ref)}")
    return dict(grouped)


def validate_input_file(path, expected_bytes, expected_sha, label):
    require(path.is_file(), f"{label} missing: {path}")
    size = path.stat().st_size
    require(size == expected_bytes, f"{label} byte size mismatch: {size}")
    digest = sha256_file(path)
    require(digest == expected_sha, f"{label} SHA-256 mismatch: {digest}")
    return size, digest


def load_cp32_fields(path):
    rows = read_jsonl_gzip(path)
    counts = collections.Counter(row.get("record_type") for row in rows)
    counts["total"] = len(rows)
    require(dict(counts) == EXPECTED_CP32_COUNTS, f"CP32 counts mismatch: {dict(counts)!r}")
    manifest = rows[0]
    require(manifest.get("record_type") == "sdk_manifest", "CP32 manifest row missing")
    require(manifest.get("schema_version") == "silver-palace-core-sdk/1", "CP32 schema mismatch")
    require(manifest.get("source_catalog_sha256") ==
            "3c398b17fb856e69c99fe6bbba061a317617f493e06bd2a935469952336ab06b",
            "CP32 source catalog hash mismatch")
    fields = {}
    for row in rows:
        if row.get("record_type") != "sdk_field":
            continue
        address = parse_address(row.get("address"), "CP32 FField address")
        require(address not in fields, f"Duplicate CP32 FField address {address_text(address)}")
        metadata = row.get("source_metadata")
        require(isinstance(metadata, dict), f"Missing CP32 source metadata at {address_text(address)}")
        fields[address] = row
    require(len(fields) == EXPECTED_CP32_COUNTS["sdk_field"], "CP32 field index count mismatch")
    return fields, counts


def load_cp37_nested_refs(path, fields):
    rows = read_jsonl_gzip(path)
    counts = collections.Counter(row.get("record_type") for row in rows)
    counts["total"] = len(rows)
    require(dict(counts) == EXPECTED_CP37_COUNTS, f"CP37 reference counts mismatch: {dict(counts)!r}")
    manifest = rows[0]
    require(manifest.get("record_type") == "sdk_property_ref_manifest", "CP37 manifest missing")
    require(manifest.get("schema_version") == "silver-palace-core-sdk-property-refs/1",
            "CP37 reference schema mismatch")
    require(manifest.get("source_sdk_sha256") == CP32_SHA256, "CP37 source CP32 SHA mismatch")
    require(manifest.get("source_sdk_bytes") == CP32_BYTES, "CP37 source CP32 size mismatch")
    require(manifest.get("record_counts") == {
        "sdk_property_ref": 234_149, "total": 234_150
    }, "CP37 manifest record counts mismatch")
    required_relations = manifest.get("non_null_relation_counts")
    require(required_relations == {
        "NESTED_FFIELD_CHILD": 10_784,
        "PROPERTY_LINK_CANDIDATE": 163_847,
        "REGISTRY_TYPE_REFERENCE": 59_518,
    }, "CP37 relation manifest mismatch")

    refs = []
    by_target = {}
    by_source_slot = set()
    population = collections.Counter()
    for row in rows[1:]:
        if row.get("relation_kind") != "NESTED_FFIELD_CHILD":
            continue
        source_ref = parse_address(row.get("source_field_ref"), "Nested source field")
        target_ref = parse_address(row.get("target_address"), "Nested target field")
        offset = parse_offset(row.get("slot_offset"))
        field_class = row.get("source_field_class")
        require(field_class in NESTED_SLOTS and offset in NESTED_SLOTS[field_class],
                f"Unexpected nested slot {field_class!r} +0x{offset:X}")
        require(row.get("target_kind") == "FFIELD", "Nested target kind mismatch")
        require(row.get("target_owner_ref") == row.get("source_field_ref"),
                "CP37 nested target Owner reference does not point to source FField")
        require(row.get("target_owner_relation") == "PARENT_FFIELD_OWNER_TAG0_VALIDATED_BY_CP19",
                "CP37 nested Owner validation provenance mismatch")
        require(row.get("validation_status") == "NESTED_FFIELD_AND_OWNER_RELATION_VALIDATED_BY_CP19",
                "CP37 nested validation status mismatch")
        require(row.get("raw_target_status") == "FILE_BACKED",
                "CP37 nested target was not file-backed")
        require(row.get("target_name") is None and row.get("target_class") is None,
                "CP37 nested target unexpectedly contains unmaterialized identity")
        require(row.get("target_export_status") == "NESTED_FFIELD_IDENTITY_NOT_IN_CP32",
                "CP37 nested target status mismatch")
        require(source_ref in fields, f"Nested source not in CP32 sdk_field: {address_text(source_ref)}")
        require(target_ref not in fields, f"Nested target already present in canonical CP32 field set: {address_text(target_ref)}")
        parent = fields[source_ref]
        parent_meta = parent["source_metadata"]
        require(parent_meta.get("field_class") == field_class, "Nested source field class mismatch")
        require(parent_meta.get("name") == row.get("source_field_name"), "Nested source field name mismatch")
        pointer_values = parent_meta.get("candidate_pointer_values") or {}
        stored_pointer = pointer_or_null(pointer_values.get(f"+0x{offset:X}"),
                                         f"CP32 parent pointer {address_text(source_ref)} +0x{offset:X}")
        require(stored_pointer == target_ref, "CP37 target address differs from CP32 raw candidate pointer")

        identity = (source_ref, offset)
        require(identity not in by_source_slot, f"Duplicate nested source/slot {identity!r}")
        by_source_slot.add(identity)
        by_target.setdefault(target_ref, []).append(row)
        refs.append(row)
        population[(field_class, offset)] += 1

    require(len(refs) == TOTAL_NESTED_REFERENCES, f"Nested relation count mismatch: {len(refs)}")
    require(0 < len(by_target) <= TOTAL_NESTED_REFERENCES,
            "Unique nested target count is outside the valid range")
    require(dict(population) == EXPECTED_NESTED_COUNTS,
            f"Nested class/slot populations mismatch: {dict(population)!r}")
    grouped = group_nested_refs_by_target(refs)
    return refs, grouped, population


def pointer_details(space, pointer, objects):
    if pointer == 0:
        return {"address": "0x0", "status": "NULL", "uobject": None}
    status = cp14.pointer_status(space, pointer)
    uobject = cp18.object_meta(pointer, objects) if pointer in objects else None
    return {
        "address": address_text(pointer),
        "status": status,
        "uobject": uobject,
    }


def materialize_one(space, objects, blocks, current_block, current_cursor,
                    name_cache, descriptor_cache, rows, parent_fields, read_cache,
                    extension_cache):
    require(bool(rows), "Nested target has no incoming reference rows")
    row = rows[0]
    target_address = parse_address(row["target_address"], "Nested target")
    parent_address = parse_address(row["source_field_ref"], "Nested parent")
    require(all(parse_address(item["source_field_ref"], "Nested parent") == parent_address
                for item in rows),
            f"Nested address {address_text(target_address)} has more than one parent")
    parent_row = parent_fields[parent_address]
    parent_meta = parent_row["source_metadata"]
    parent_class = row["source_field_class"]
    parent_name = row["source_field_name"]

    field, status = cp19.candidate_field(
        space, target_address, objects, parent_address, blocks, current_block,
        current_cursor, name_cache, descriptor_cache, {}, read_cache
    )
    require(field is not None and status == "VALID_EXTERNAL_FFIELD",
            f"Nested target {address_text(target_address)} failed CP19 signature: {status}")
    require(field["vtable_status"] == "FILE_BACKED", "Nested FField vtable is not file-backed")
    require(field["class_status"] == "FILE_BACKED", "Nested FFieldClass descriptor is not file-backed")
    require(field["class_name"] and field["class_name_status"] == "OK",
            "Nested FFieldClass name did not decode cleanly")
    require(field["name"] and field["name_status"] == "OK",
            "Nested FField name did not decode cleanly")
    require(expected_owner_relation(field, parent_address),
            f"Nested FField Owner mismatch: target={address_text(target_address)} "
            f"tag={field['owner_tag']} owner={address_text(field['owner_pointer'])} "
            f"expected_parent={address_text(parent_address)}")
    require(field["owner_pointer_status"] == "FILE_BACKED",
            "Nested FField Owner pointer is not file-backed")

    require(field["class_name"] is not None, "Nested FField class missing")
    relation_rows = []
    for relation in rows:
        relation_class = relation["source_field_class"]
        relation_offset = parse_offset(relation["slot_offset"])
        relation_parent_name = relation["source_field_name"]
        require(relation_class == parent_class and relation_parent_name == parent_name,
                "Shared nested target has inconsistent parent metadata")
        relation_name_match, relation_expected_name = nested_name_rule(
            relation_class, relation_offset, relation_parent_name, field["name"]
        )
        relation_rows.append({
            "record_type": "sdk_nested_ffield_relation",
            "parent_field_ref": address_text(parent_address),
            "parent_field_name": relation_parent_name,
            "parent_field_class": relation_class,
            "slot_offset": f"+0x{relation_offset:X}",
            "nested_field_ref": address_text(target_address),
            "nested_field_name": field["name"],
            "nested_field_class": field["class_name"],
            "name_rule_expected": relation_expected_name,
            "name_rule_match": relation_name_match,
            "validation_status": "FFIELD_SIGNATURE_AND_OWNER_TAG0_PARENT_VERIFIED",
        })
    relation_offsets = sorted({item["slot_offset"] for item in relation_rows})
    relation_expected_names = sorted({item["name_rule_expected"] for item in relation_rows})
    name_match = all(item["name_rule_match"] for item in relation_rows)
    expected_name = " | ".join(relation_expected_names)

    raw_extension, read_result = cp14.read_exact(space, target_address + 0x30, EXTENSION_SIZE)
    extension = cp18.unpack_extension(raw_extension) if raw_extension is not None else None
    extension_status = "OK" if extension is not None else read_result.status

    pointer_slots = []
    registry_targets = []
    nested_candidates = []
    scalar_candidates = {
        "+0x30_i32": None,
        "+0x34_i32": None,
        "+0x38_u64_raw": None,
        "+0x40_u32": None,
        "+0x44_i32": None,
    }
    if extension is not None:
        for pointer_offset in POINTER_OFFSETS:
            value = extension[f"ptr_{pointer_offset:02X}".lower()]
            pointer_slots.append({
                "offset": f"+0x{pointer_offset:X}",
                **pointer_details(space, value, objects),
            })

        for pointer_offset in REGISTRY_SLOTS.get(field["class_name"], ()):
            value = extension[f"ptr_{pointer_offset:02X}".lower()]
            detail = pointer_details(space, value, objects)
            if value:
                detail["slot_role"] = "REGISTRY_TYPE_REFERENCE_CANDIDATE"
                detail["offset"] = f"+0x{pointer_offset:X}"
                registry_targets.append(detail)

        for pointer_offset in NESTED_SLOTS.get(field["class_name"], ()):
            value = extension[f"ptr_{pointer_offset:02X}".lower()]
            detail = pointer_details(space, value, objects)
            if value:
                detail["slot_role"] = "NESTED_FFIELD_REFERENCE_CANDIDATE"
                detail["offset"] = f"+0x{pointer_offset:X}"
                nested_candidates.append(detail)

        scalar_candidates = {
            "+0x30_i32": extension["value_30"],
            "+0x34_i32": extension["value_34"],
            "+0x38_u64_raw": f"0x{extension['flags_38']:X}",
            "+0x40_u32": extension["value_40"],
            "+0x44_i32": extension["offset_44"],
        }

    metadata = {
        "address": address_text(target_address),
        "field_name": field["name"],
        "field_name_id": field["name_id"],
        "field_name_number": field["name_number"],
        "field_name_status": field["name_status"],
        "field_class": field["class_name"],
        "field_class_descriptor": address_text(field["class_pointer"]),
        "field_class_descriptor_name_id": field["class_descriptor_name_id"],
        "field_class_descriptor_status": field["class_name_status"],
        "vtable": address_text(field["vtable"]),
        "vtable_status": field["vtable_status"],
        "owner_raw": address_text(field["owner_raw"]),
        "owner_tag": field["owner_tag"],
        "owner_parent_field_ref": address_text(field["owner_pointer"]),
        "owner_pointer_status": field["owner_pointer_status"],
        "next": address_text(field["next"]),
        "next_status": field["next_status"],
        "field_flags_0x28_raw": field["flags"],
        "candidate_scalar_values": scalar_candidates,
        "extension_read_status": extension_status,
        "pointer_slots_raw": pointer_slots,
        "registry_type_reference_candidates": registry_targets,
        "nested_child_pointer_candidates": nested_candidates,
        "raw_field_header_hex": field["raw"].hex(),
        "raw_extension_0x30_to_0x8F_hex": raw_extension.hex() if raw_extension is not None else None,
        "extension_window_bytes": EXTENSION_SIZE if raw_extension is not None else 0,
        "source_cp32_parent_field_ref": address_text(parent_address),
        "source_cp32_parent_field_name": parent_name,
        "source_cp32_parent_field_class": parent_class,
        "source_slot_offsets": relation_offsets,
        "parent_child_name_rule_expected": expected_name,
        "parent_child_name_rule_match": name_match,
        "validation_status": "FFIELD_SIGNATURE_AND_OWNER_TAG0_PARENT_VERIFIED",
        "identity_provenance": "CP19_VALIDATED_ADDRESS_MATERIALIZED_BY_CP38",
    }

    nested_row = {
        "record_type": "sdk_nested_ffield",
        "address": address_text(target_address),
        "field_name": field["name"],
        "field_class": field["class_name"],
        "owner_parent_field_ref": address_text(parent_address),
        "next_field_ref": address_text(field["next"]) if field["next"] else None,
        "owner_tag": field["owner_tag"],
        "name_match": name_match,
        "name_rule_expected": expected_name,
        "source_metadata": metadata,
    }
    return nested_row, relation_rows


def create_sqlite(path, nested_rows, relation_rows, source_hashes):
    require(not path.exists(), f"Refusing to overwrite SQLite database: {path}")
    temporary = Path(str(path) + ".partial")
    require(not temporary.exists(), f"Refusing to overwrite partial SQLite database: {temporary}")
    db = sqlite3.connect(temporary)
    try:
        db.execute("PRAGMA journal_mode=DELETE")
        db.execute("PRAGMA synchronous=FULL")
        db.executescript("""
            CREATE TABLE sdk_nested_manifest (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                schema_version TEXT NOT NULL,
                cp32_sha256 TEXT NOT NULL,
                cp37_sha256 TEXT NOT NULL,
                nested_field_count INTEGER NOT NULL,
                nested_relation_count INTEGER NOT NULL
            );
            CREATE TABLE sdk_nested_ffield (
                address TEXT PRIMARY KEY,
                field_name TEXT NOT NULL,
                field_class TEXT NOT NULL,
                owner_parent_field_ref TEXT NOT NULL,
                next_field_ref TEXT,
                owner_tag INTEGER NOT NULL,
                name_match INTEGER NOT NULL,
                source_metadata_json TEXT NOT NULL
            ) WITHOUT ROWID;
            CREATE TABLE sdk_nested_ffield_relation (
                parent_field_ref TEXT NOT NULL,
                slot_offset TEXT NOT NULL,
                nested_field_ref TEXT NOT NULL,
                parent_field_name TEXT NOT NULL,
                parent_field_class TEXT NOT NULL,
                nested_field_name TEXT NOT NULL,
                nested_field_class TEXT NOT NULL,
                name_rule_expected TEXT NOT NULL,
                name_rule_match INTEGER NOT NULL,
                validation_status TEXT NOT NULL,
                PRIMARY KEY(parent_field_ref,slot_offset)
            ) WITHOUT ROWID;
        """)
        db.execute("INSERT INTO sdk_nested_manifest VALUES(1,?,?,?,?,?)", (
            SCHEMA_VERSION, source_hashes["cp32_sha256"], source_hashes["cp37_sha256"],
            len(nested_rows), len(relation_rows),
        ))
        db.executemany("""
            INSERT INTO sdk_nested_ffield VALUES(?,?,?,?,?,?,?,?)
        """, [
            (
                row["address"], row["field_name"], row["field_class"],
                row["owner_parent_field_ref"], row["next_field_ref"],
                row["owner_tag"], int(row["name_match"]), json_text(row["source_metadata"]),
            )
            for row in nested_rows
        ])
        db.executemany("""
            INSERT INTO sdk_nested_ffield_relation VALUES(?,?,?,?,?,?,?,?,?,?)
        """, [
            (
                row["parent_field_ref"], row["slot_offset"], row["nested_field_ref"],
                row["parent_field_name"], row["parent_field_class"],
                row["nested_field_name"], row["nested_field_class"],
                row["name_rule_expected"], int(row["name_rule_match"]),
                row["validation_status"],
            )
            for row in relation_rows
        ])
        db.executescript("""
            CREATE INDEX idx_nested_field_name ON sdk_nested_ffield(field_name COLLATE NOCASE);
            CREATE INDEX idx_nested_field_class ON sdk_nested_ffield(field_class);
            CREATE INDEX idx_nested_field_parent ON sdk_nested_ffield(owner_parent_field_ref);
            CREATE INDEX idx_nested_relation_target ON sdk_nested_ffield_relation(nested_field_ref);
        """)
        db.commit()
        integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
        require(integrity == "ok", f"SQLite integrity_check failed: {integrity}")
        counts = {
            "sdk_nested_ffield": db.execute("SELECT COUNT(*) FROM sdk_nested_ffield").fetchone()[0],
            "sdk_nested_ffield_relation": db.execute("SELECT COUNT(*) FROM sdk_nested_ffield_relation").fetchone()[0],
        }
        require(counts == {
            "sdk_nested_ffield": len(nested_rows),
            "sdk_nested_ffield_relation": len(relation_rows),
        }, f"SQLite counts mismatch: {counts!r}")
    finally:
        db.close()
    temporary.replace(path)


def write_jsonl(path, manifest, nested_rows, relation_rows):
    require(not path.exists(), f"Refusing to overwrite sidecar: {path}")
    temporary = Path(str(path) + ".partial")
    require(not temporary.exists(), f"Refusing to overwrite partial sidecar: {temporary}")
    with temporary.open("wb") as raw:
        with gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=6, mtime=0) as zipped:
            zipped.write((json_text(manifest) + "\n").encode("utf-8"))
            for row in nested_rows:
                zipped.write((json_text(row) + "\n").encode("utf-8"))
            for row in relation_rows:
                zipped.write((json_text(row) + "\n").encode("utf-8"))
    temporary.replace(path)


def check_database(path):
    require(path.is_file(), f"SQLite database missing: {path}")
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        db.execute("PRAGMA query_only=ON")
        integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
        require(integrity == "ok", f"SQLite integrity_check failed: {integrity}")
        manifest = db.execute(
            "SELECT schema_version,cp32_sha256,cp37_sha256,nested_field_count,nested_relation_count "
            "FROM sdk_nested_manifest WHERE singleton=1"
        ).fetchone()
        require(manifest is not None and manifest[0] == SCHEMA_VERSION, "Nested SQLite manifest mismatch")
        require(manifest[1] == CP32_SHA256 and manifest[2] == CP37_SHA256, "Nested SQLite source hashes mismatch")
        field_count = db.execute("SELECT COUNT(*) FROM sdk_nested_ffield").fetchone()[0]
        relation_count = db.execute("SELECT COUNT(*) FROM sdk_nested_ffield_relation").fetchone()[0]
        require(0 < field_count == manifest[3] <= TOTAL_NESTED_REFERENCES,
                "Nested field table count mismatch")
        require(relation_count == manifest[4] == TOTAL_NESTED_REFERENCES, "Nested relation table count mismatch")
        plan = db.execute(
            "EXPLAIN QUERY PLAN SELECT * FROM sdk_nested_ffield WHERE address=?",
            ("0x1",),
        ).fetchall()
        return integrity, field_count, relation_count, manifest, plan
    finally:
        db.close()


def build(args):
    input_hashes = {}
    validate_input_file(CP32_PATH, CP32_BYTES, CP32_SHA256, "CP32 SDK")
    validate_input_file(CP37_PATH, CP37_BYTES, CP37_SHA256, "CP37 reference sidecar")
    validate_input_file(REGISTRY_PATH, REGISTRY_BYTES, REGISTRY_SHA256, "UObject registry")

    fields, cp32_counts = load_cp32_fields(CP32_PATH)
    refs, by_target, population = load_cp37_nested_refs(CP37_PATH, fields)
    input_hashes = {"cp32_sha256": CP32_SHA256, "cp37_sha256": CP37_SHA256}

    started = datetime.now().astimezone()
    tag = started.strftime("%Y%m%d_%H%M%S")
    output_gzip = Path(args.output_gzip)
    output_db = Path(args.output_db)
    report_path = Path(args.report)
    for path in (output_gzip, output_db, report_path):
        require(not path.exists(), f"Refusing to overwrite existing output: {path}")

    dependency_report = []
    for module in (cp14, cp15, cp18, cp19):
        module.REPORT = dependency_report

    fd, data, space, objects, groups, chunks, blocks, current_block, current_cursor = cp15.initialize_core()
    nested_rows = []
    relation_rows = []
    name_cache = {}
    descriptor_cache = {}
    read_cache = {}
    extension_cache = {}
    try:
        cp14.verify_registry_items(space, groups, chunks)
        for target_address in sorted(by_target):
            nested_row, generated_relations = materialize_one(
                space, objects, blocks, current_block, current_cursor,
                name_cache, descriptor_cache, by_target[target_address],
                fields, read_cache, extension_cache
            )
            nested_rows.append(nested_row)
            relation_rows.extend(generated_relations)
        require(len(nested_rows) == len(by_target), "Materialized unique nested field count mismatch")
        require(0 < len(nested_rows) <= TOTAL_NESTED_REFERENCES, "Unique nested field count outside valid range")
        require(len(relation_rows) == TOTAL_NESTED_REFERENCES, "Nested relationship row count mismatch")

        owner_matches = sum(1 for row in nested_rows if row["source_metadata"]["owner_tag"] == 0)
        require(owner_matches == len(nested_rows), "Not all unique nested Owner tag-0 checks passed")
        actual_name_matches = collections.Counter()
        class_histogram = collections.Counter()
        nested_subchild_candidates = collections.Counter()
        registry_resolutions = collections.Counter()
        extension_read_failures = 0
        for row in nested_rows:
            class_histogram[row["field_class"]] += 1
            metadata = row["source_metadata"]
            extension_read_failures += int(metadata["extension_read_status"] != "OK")
            for candidate in metadata["nested_child_pointer_candidates"]:
                nested_subchild_candidates[(row["field_class"], candidate["offset"])] += 1
            for candidate in metadata["registry_type_reference_candidates"]:
                registry_resolutions[(row["field_class"], candidate["offset"], candidate["status"])] += 1
        for relation in relation_rows:
            key = (relation["parent_field_class"], parse_offset(relation["slot_offset"]))
            actual_name_matches[key] += int(relation["name_rule_match"])

        require(dict(actual_name_matches) == EXPECTED_NAME_MATCHES,
                f"CP19 nested name-match counters changed: {dict(actual_name_matches)!r}")
        manifest = {
            "record_type": "sdk_nested_ffield_manifest",
            "schema_version": SCHEMA_VERSION,
            "cp32_sdk_bytes": CP32_BYTES,
            "cp32_sdk_sha256": CP32_SHA256,
            "cp37_reference_bytes": CP37_BYTES,
            "cp37_reference_sha256": CP37_SHA256,
            "core_bytes": CORE_BYTES,
            "uobject_registry_sha256": REGISTRY_SHA256,
            "record_counts": {
                "sdk_nested_ffield": len(nested_rows),
                "sdk_nested_ffield_relation": len(relation_rows),
                "total": len(nested_rows) + len(relation_rows) + 1,
            },
            "source_reference_count": len(refs),
            "unique_nested_field_addresses": len(by_target),
            "nested_class_slot_population": {
                f"{class_name}|+0x{offset:X}": count
                for (class_name, offset), count in sorted(population.items())
            },
            "nested_name_match_counts": {
                f"{class_name}|+0x{offset:X}": count
                for (class_name, offset), count in sorted(actual_name_matches.items())
            },
            "field_class_histogram": dict(sorted(class_histogram.items())),
            "extension_read_failures": extension_read_failures,
            "extension_payload_status": "COMPLETE" if extension_read_failures == 0 else "PARTIAL",
            "nested_child_candidates_for_future_expansion": {
                f"{class_name}|{offset}": count
                for (class_name, offset), count in sorted(nested_subchild_candidates.items())
            },
            "registry_slot_candidate_statuses": {
                f"{class_name}|{offset}|{status}": count
                for (class_name, offset, status), count in sorted(registry_resolutions.items())
            },
            "identity_provenance": "Every address originated in CP37 NESTED_FFIELD_CHILD and was re-read with CP15.read_field; owner tag 0 must point to its exact parent FField.",
            "scope_limit": "Only the 10,784 CP19-validated nested addresses are materialized. Any nested-child pointers discovered inside these rows are recorded as candidates and are not recursively followed by CP38.",
            "fproperty_layout_validated": False,
        }
        write_jsonl(output_gzip, manifest, nested_rows, relation_rows)
        create_sqlite(output_db, nested_rows, relation_rows, input_hashes)
        integrity, field_count, relation_count, sqlite_manifest, plan = check_database(output_db)

        report = [
            "SILVER PALACE SDK NESTED FFIELD MATERIALIZATION — CP38",
            "======================================================",
            "Reads only the CP19-validated 10,784 nested FField addresses from the existing core; no broad FField scan.",
            f"CP32_INPUT_BYTES={CP32_BYTES}",
            f"CP32_INPUT_SHA256={CP32_SHA256}",
            f"CP37_INPUT_BYTES={CP37_BYTES}",
            f"CP37_INPUT_SHA256={CP37_SHA256}",
            f"UOBJECT_REGISTRY_BYTES={REGISTRY_BYTES}",
            f"UOBJECT_REGISTRY_SHA256={REGISTRY_SHA256}",
            f"CP32_BASE_COUNTS={dict(cp32_counts)!r}",
            f"CP37_NESTED_REFERENCE_COUNT={len(refs)}",
            f"UNIQUE_NESTED_TARGET_ADDRESSES={len(by_target)}",
            f"MATERIALIZED_NESTED_FFIELDS={len(nested_rows)}",
            f"NESTED_RELATION_ROWS={len(relation_rows)}",
            f"NESTED_CLASS_SLOT_POPULATION={dict((f'{key[0]}|+0x{key[1]:X}', value) for key,value in sorted(population.items()))!r}",
            f"OWNER_TAG0_PARENT_MATCHES={owner_matches}/{len(nested_rows)}",
            f"NESTED_NAME_MATCH_COUNTS={dict((f'{key[0]}|+0x{key[1]:X}', value) for key,value in sorted(actual_name_matches.items()))!r}",
            f"NESTED_FFIELD_CLASS_HISTOGRAM={dict(sorted(class_histogram.items()))!r}",
            f"EXTENSION_READ_FAILURES={extension_read_failures}",
            f"EXTENSION_PAYLOAD_STATUS={'COMPLETE' if extension_read_failures == 0 else 'PARTIAL'}",
            f"FUTURE_NESTED_CHILD_CANDIDATES={dict((f'{key[0]}|{key[1]}', value) for key,value in sorted(nested_subchild_candidates.items()))!r}",
            f"REGISTRY_SLOT_CANDIDATE_STATUSES={dict((f'{key[0]}|{key[1]}|{key[2]}', value) for key,value in sorted(registry_resolutions.items()))!r}",
            "CP19_SIGNATURE_RULE_REUSED=PASS",
            "OWNER_TAG0_EXACT_PARENT_VALIDATION=PASS",
            "CP19_NAME_COUNTER_RECONCILIATION=PASS",
            "",
            "OUTPUT",
            f"NESTED_FFIELD_EXPORT_PATH={output_gzip}",
            f"NESTED_FFIELD_EXPORT_BYTES={output_gzip.stat().st_size}",
            f"NESTED_FFIELD_EXPORT_SHA256={sha256_file(output_gzip)}",
            f"NESTED_FFIELD_EXPORT_GIT_BLOB={git_blob_sha(output_gzip.read_bytes())}",
            f"NESTED_FFIELD_EXPORT_RECORDS={len(nested_rows) + len(relation_rows) + 1}",
            f"SQLITE_PATH={output_db}",
            f"SQLITE_BYTES={output_db.stat().st_size}",
            f"SQLITE_SHA256={sha256_file(output_db)}",
            f"SQLITE_INTEGRITY={integrity}",
            f"SQLITE_COUNTS={{'sdk_nested_ffield': {field_count}, 'sdk_nested_ffield_relation': {relation_count}}}",
            f"SQLITE_ADDRESS_LOOKUP_PLAN={plan!r}",
            "",
            "READ COUNTERS",
            f"CORE_READ_REQUESTS={space.read_requests}",
            f"CORE_READ_SUCCESSES={space.read_successes}",
            f"CORE_READ_FAILURES={space.read_failures}",
            f"CORE_BYTES_RETURNED={space.bytes_returned}",
            f"FIELD_NAME_CACHE_ENTRIES={len(name_cache)}",
            f"FFIELDCLASS_DESCRIPTOR_CACHE_ENTRIES={len(descriptor_cache)}",
            "",
            "SAFETY / LIMITS",
            "CORE_SOURCE=existing ~/sp.multikey.core",
            "CORE_ACCESS=read-only mmap",
            "CORE_MODIFIED=NO",
            "NEW_CORE_CAPTURE=NO",
            "PROCESS_ATTACHED=NO",
            "LIVE_MEMORY_READ=NO",
            "GAME_MEMORY_WRITTEN=NO",
            "IDA_READ=NO",
            "IDA_CHANGED=NO",
            "CP32_SOURCE_MODIFIED=NO",
            "CP37_SOURCE_MODIFIED=NO",
            "FPropertyLayoutValidated=NO",
            "AUDIT_STATUS=COMPLETE",
            "PROBE_EXIT_STATUS=0",
        ]
    finally:
        data.close()
        os.close(fd)

    report_path.write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    print(f"REPORT_PATH={report_path}")
    print(f"REPORT_BYTES={report_path.stat().st_size}")
    print(f"REPORT_SHA256={sha256_file(report_path)}")
    print(f"PROBE_EXIT_STATUS=0")


def self_test():
    require(parse_address("0x10", "test") == 16, "Address parser failed")
    require(pointer_or_null("0x0", "test") is None, "Zero pointer sentinel failed")
    require(pointer_or_null("0x10", "test") == 16, "Nonzero pointer parser failed")
    require(nested_name_rule("ArrayProperty", 0x78, "Items", "Items") == (True, "Items"),
            "Array exact-name rule failed")
    require(nested_name_rule("MapProperty", 0x70, "Map", "Map_Key") == (True, "Map_Key"),
            "Map key-name rule failed")
    require(nested_name_rule("MapProperty", 0x78, "Map", "Map_Value") == (True, "Map_Value"),
            "Map value-name rule failed")
    require(nested_name_rule("SetProperty", 0x70, "Set", "Set") == (True, "Set"),
            "Set exact-name rule failed")
    require(expected_owner_relation({"owner_tag": 0, "owner_pointer": 0x200}, 0x200),
            "Owner tag-0 parent relation failed")
    require(not expected_owner_relation({"owner_tag": 1, "owner_pointer": 0x200}, 0x200),
            "Owner tag-1 was incorrectly accepted")
    require(not expected_owner_relation({"owner_tag": 0, "owner_pointer": 0x201}, 0x200),
            "Wrong parent Owner was incorrectly accepted")
    require(sum(EXPECTED_NESTED_COUNTS.values()) == TOTAL_NESTED_REFERENCES,
            "Expected nested population total mismatch")
    require(len(EXPECTED_NAME_MATCHES) == len(EXPECTED_NESTED_COUNTS),
            "Name-match coverage keys mismatch")
    grouped = group_nested_refs_by_target([
        {"target_address":"0x10","source_field_ref":"0x20","slot_offset":"+0x70"},
        {"target_address":"0x10","source_field_ref":"0x20","slot_offset":"+0x78"},
    ])
    require(len(grouped[16]) == 2, "Same-parent nested target deduplication failed")
    cross_parent_rejected = False
    try:
        group_nested_refs_by_target([
            {"target_address":"0x10","source_field_ref":"0x20","slot_offset":"+0x70"},
            {"target_address":"0x10","source_field_ref":"0x30","slot_offset":"+0x70"},
        ])
    except RuntimeError:
        cross_parent_rejected = True
    require(cross_parent_rejected, "Cross-parent nested target reuse was not rejected")
    print("CP38_SELF_TEST=PASS")
    print("CP38_SELF_TEST_CASES=14")
    print("CP38_SELF_TEST_NEGATIVE_CASES=3")


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        self_test()
        return
    parser = argparse.ArgumentParser(description="Targeted CP19 nested FField materialization")
    sub = parser.add_subparsers(dest="command", required=True)
    build_parser = sub.add_parser("build")
    build_parser.add_argument("--output-gzip", default=f"/tmp/SilverPalace_SDK_Nested_FFields_CP38_{RUN_TAG}.jsonl.gz")
    build_parser.add_argument("--output-db", default=str(Path.home() / f"SilverPalace_SDK_Nested_FFields_CP38_{RUN_TAG}.sqlite"))
    build_parser.add_argument("--report", default=f"/tmp/SilverPalace_SDK_Nested_FFields_CP38_{RUN_TAG}.txt")
    check_parser = sub.add_parser("check")
    check_parser.add_argument("database")
    args = parser.parse_args()
    if args.command == "build":
        build(args)
    elif args.command == "check":
        integrity, fields, relations, manifest, plan = check_database(Path(args.database))
        print(f"SQLITE_INTEGRITY={integrity}")
        print(f"SQLITE_NESTED_FIELDS={fields}")
        print(f"SQLITE_NESTED_RELATIONS={relations}")
        print(f"SQLITE_MANIFEST={manifest!r}")
        print(f"SQLITE_ADDRESS_LOOKUP_PLAN={plan!r}")
        print("DATABASE_CHECK=PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"CP38_ERROR={type(error).__name__}: {error}", file=sys.stderr)
        raise
