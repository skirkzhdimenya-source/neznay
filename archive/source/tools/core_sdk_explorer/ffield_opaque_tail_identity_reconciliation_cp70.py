#!/usr/bin/env python3
"""Read-only CP70 identity reconciliation for opaque FProperty tail qwords."""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote

CP37_SIZE = 998_715_392
CP37_SHA256 = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP38_SIZE = 53_800_960
CP38_SHA256 = "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd"
CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
CP38_SCHEMA = "silver-palace-core-sdk-nested-ffield/1"
CP32_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP37_SIDECAR_SHA256 = "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673"

# Residual set from the CP68 matrix. Do not silently add neighboring slots.
RESIDUAL_SLOTS = {
    "BoolProperty": ("+0x78", "+0x80"),
    "ByteProperty": ("+0x78", "+0x80"),
    "EnumProperty": ("+0x80", "+0x88"),
    "FloatProperty": ("+0x70", "+0x78"),
    "IntProperty": ("+0x70", "+0x78"),
    "NameProperty": ("+0x70", "+0x78"),
    "ObjectProperty": ("+0x78", "+0x80"),
    "StructProperty": ("+0x78", "+0x80"),
    "TextProperty": ("+0x70", "+0x78"),
}
ALL_QWORD_SLOTS = tuple(f"+0x{x:X}" for x in range(0x48, 0x90, 8))
CP38_UOBJECT_KEYS = {"va", "name", "class_type", "class_name", "outer_name", "index"}
EXPECTED_CP37 = {"sdk_type": 40_639, "sdk_field": 132_274, "sdk_property_ref": 234_149}
EXPECTED_CP38 = {"sdk_nested_ffield": 10_784, "sdk_nested_ffield_relation": 10_784}
EXPECTED_NESTED_RELATIONS = {
    ("ArrayProperty", "+0x78"): 7_033,
    ("MapProperty", "+0x70"): 1_690,
    ("MapProperty", "+0x78"): 1_690,
    ("SetProperty", "+0x70"): 336,
    ("OptionalProperty", "+0x70"): 35,
}
# CP53 computed its opaque residual matrix from canonical CP37 sdk_field rows.
# These are canonical-only nonzero-row / unique-value invariants, not nested counts.
EXPECTED_CANONICAL_OPAQUE = {
    ("BoolProperty", "+0x78"): (118, 118),
    ("BoolProperty", "+0x80"): (117, 117),
    ("ByteProperty", "+0x78"): (71, 71),
    ("ByteProperty", "+0x80"): (49, 49),
    ("EnumProperty", "+0x80"): (28, 28),
    ("EnumProperty", "+0x88"): (27, 27),
    ("FloatProperty", "+0x70"): (84, 84),
    ("FloatProperty", "+0x78"): (81, 81),
    ("IntProperty", "+0x70"): (23, 23),
    ("IntProperty", "+0x78"): (24, 24),
    ("NameProperty", "+0x70"): (1, 1),
    ("NameProperty", "+0x78"): (1, 1),
    ("ObjectProperty", "+0x78"): (5, 5),
    ("ObjectProperty", "+0x80"): (3, 3),
    ("StructProperty", "+0x78"): (134, 134),
    ("StructProperty", "+0x80"): (125, 125),
    ("TextProperty", "+0x70"): (17, 17),
    ("TextProperty", "+0x78"): (16, 16),
}

CP37_COLUMNS = {
    "sdk_manifest": {"singleton", "schema_version", "source_sdk_sha256", "source_sdk_bytes", "property_reference_count"},
    "sdk_type": {"address", "name", "object_class", "source_category", "super_struct_ref", "properties_size_candidate", "source_metadata_json"},
    "sdk_field": {"address", "field_name", "field_class", "owner_type_ref", "next_field_ref", "element_size_candidate", "value_34_raw", "flags_38_raw_candidate", "value_40_raw", "offset_internal_candidate", "source_metadata_json"},
    "sdk_property_ref": {"id", "source_field_ref", "source_field_name", "source_field_class", "source_owner_type_ref", "source_owner_type_name", "slot_offset", "relation_kind", "target_address", "target_kind", "target_name", "target_class", "target_owner_ref", "target_owner_relation", "target_owner_ancestor_distance", "target_export_status", "validation_status", "raw_target_status", "evidence_basis_json"},
}
CP38_COLUMNS = {
    "sdk_nested_manifest": {"singleton", "schema_version", "cp32_sha256", "cp37_sha256", "nested_field_count", "nested_relation_count"},
    "sdk_nested_ffield": {"address", "field_name", "field_class", "owner_parent_field_ref", "next_field_ref", "owner_tag", "name_match", "source_metadata_json"},
    "sdk_nested_ffield_relation": {"parent_field_ref", "slot_offset", "nested_field_ref", "parent_field_name", "parent_field_class", "nested_field_name", "nested_field_class", "name_rule_expected", "name_rule_match", "validation_status"},
}
CP37_TYPES = {
    "sdk_manifest": {"singleton":"INTEGER","schema_version":"TEXT","source_sdk_sha256":"TEXT","source_sdk_bytes":"INTEGER","property_reference_count":"INTEGER"},
    "sdk_type": {"address":"TEXT","name":"TEXT","object_class":"TEXT","source_category":"TEXT","super_struct_ref":"TEXT","properties_size_candidate":"INTEGER","source_metadata_json":"TEXT"},
    "sdk_field": {"address":"TEXT","field_name":"TEXT","field_class":"TEXT","owner_type_ref":"TEXT","next_field_ref":"TEXT","element_size_candidate":"INTEGER","value_34_raw":"INTEGER","flags_38_raw_candidate":"TEXT","value_40_raw":"INTEGER","offset_internal_candidate":"INTEGER","source_metadata_json":"TEXT"},
    "sdk_property_ref": {"id":"INTEGER","source_field_ref":"TEXT","source_field_name":"TEXT","source_field_class":"TEXT","source_owner_type_ref":"TEXT","source_owner_type_name":"TEXT","slot_offset":"TEXT","relation_kind":"TEXT","target_address":"TEXT","target_kind":"TEXT","target_name":"TEXT","target_class":"TEXT","target_owner_ref":"TEXT","target_owner_relation":"TEXT","target_owner_ancestor_distance":"INTEGER","target_export_status":"TEXT","validation_status":"TEXT","raw_target_status":"TEXT","evidence_basis_json":"TEXT"},
}
CP38_TYPES = {
    "sdk_nested_manifest": {"singleton":"INTEGER","schema_version":"TEXT","cp32_sha256":"TEXT","cp37_sha256":"TEXT","nested_field_count":"INTEGER","nested_relation_count":"INTEGER"},
    "sdk_nested_ffield": {"address":"TEXT","field_name":"TEXT","field_class":"TEXT","owner_parent_field_ref":"TEXT","next_field_ref":"TEXT","owner_tag":"INTEGER","name_match":"INTEGER","source_metadata_json":"TEXT"},
    "sdk_nested_ffield_relation": {"parent_field_ref":"TEXT","slot_offset":"TEXT","nested_field_ref":"TEXT","parent_field_name":"TEXT","parent_field_class":"TEXT","nested_field_name":"TEXT","nested_field_class":"TEXT","name_rule_expected":"TEXT","name_rule_match":"INTEGER","validation_status":"TEXT"},
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def parse_address(value, label="address", allow_null=False):
    if isinstance(value, bool):
        raise RuntimeError(f"{label} is boolean, not an address")
    if value is None or value == 0 or value == "0x0":
        if allow_null:
            return None
        raise RuntimeError(f"{label} is NULL")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str):
        s = value.strip()
        if not s:
            if allow_null:
                return None
            raise RuntimeError(f"{label} is empty")
        parsed = int(s, 16) if s.lower().startswith("0x") else int(s, 10)
    else:
        raise RuntimeError(f"{label} has unsupported type {type(value).__name__}")
    require(0 < parsed <= 0xFFFFFFFFFFFFFFFF, f"{label} outside uint64 range")
    return parsed


def address_text(value):
    return None if value is None else f"0x{value:X}"


def parse_json_object(value, label):
    def no_dupes(pairs):
        out = {}
        for k, v in pairs:
            require(k not in out, f"Duplicate JSON key {k!r} in {label}")
            out[k] = v
        return out
    result = json.loads(value, object_pairs_hook=no_dupes) if isinstance(value, str) else value
    require(isinstance(result, dict), f"{label} must be a JSON object")
    return result


def metadata_field_descriptor(metadata, label):
    raw = metadata.get("raw_field_header_hex")
    descriptor = metadata.get("field_class_descriptor")
    raw_descriptor = None
    if raw is not None:
        require(isinstance(raw, str) and len(raw) == 96,
                f"{label}: raw_field_header_hex must be the producer's exact 0x30-byte/96-hex-character header")
        try:
            raw_bytes = bytes.fromhex(raw)
        except ValueError as exc:
            raise RuntimeError(f"{label}: malformed raw header hex: {exc}") from exc
        raw_descriptor = int.from_bytes(raw_bytes[8:16], "little")
    if descriptor is not None:
        descriptor_value = parse_address(descriptor, f"{label} field_class_descriptor")
        if raw_descriptor is not None:
            require(descriptor_value == raw_descriptor,
                    f"{label}: descriptor disagrees with raw header (+0x08)")
        return descriptor_value
    require(raw_descriptor is not None and raw_descriptor != 0,
            f"{label}: no validated FFieldClass descriptor in metadata/header")
    return raw_descriptor


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def open_readonly(path, label):
    path = Path(path)
    require(path.is_file(), f"{label} database missing: {path}")
    uri = f"file:{quote(str(path.resolve()), safe='/')}?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1, f"{label}: query_only is not enabled")
    return db


def verify_columns(db, expected, expected_types, label):
    for table, required_columns in expected.items():
        rows = list(db.execute(f"PRAGMA table_info({table})"))
        found = {row["name"] for row in rows}
        require(found, f"{label}: table missing: {table}")
        missing = required_columns - found
        extra = found - required_columns
        require(not missing and not extra,
                f"{label}: {table} columns differ; missing={sorted(missing)} extra={sorted(extra)}")
        actual_types = {row["name"]: str(row["type"]).upper() for row in rows}
        require(actual_types == expected_types[table],
                f"{label}: {table} declared types differ: {actual_types!r}")


def add_identity(index, address, family, name, class_name, source, label):
    key = parse_address(address, f"{label} address")
    record = (str(name) if name is not None else None,
              str(class_name) if class_name is not None else None)
    index[key][family].add(record)


def get_candidate_pointer(metadata, slot, label):
    values = metadata.get("candidate_pointer_values")
    require(isinstance(values, dict), f"{label}: candidate_pointer_values missing")
    require(slot in values, f"{label}: candidate pointer {slot} missing")
    return parse_address(values[slot], f"{label} {slot}", allow_null=True), "PRESENT"


def get_nested_pointer(metadata, slot, label):
    raw = metadata.get("pointer_slots_raw")
    require(isinstance(raw, list), f"{label}: pointer_slots_raw missing or malformed")
    require(all(isinstance(item, dict) for item in raw),
            f"{label}: pointer_slots_raw contains a non-object item")
    offsets = [item.get("offset") for item in raw]
    require(len(offsets) == len(set(offsets)), f"{label}: duplicate pointer_slots_raw offsets")
    found = [item for item in raw if isinstance(item, dict) and item.get("offset") == slot]
    require(len(found) <= 1, f"{label}: duplicate pointer_slots_raw entry for {slot}")
    if not found:
        require(metadata.get("extension_read_status") not in (None, "OK"),
                f"{label} {slot}: extension is marked OK but pointer slot is absent")
        return None, "SLOT_NOT_CAPTURED"
    item = found[0]
    value = parse_address(item.get("address"), f"{label} {slot}", allow_null=True)
    status = item.get("status")
    if value is None:
        require(status == "NULL", f"{label} {slot}: zero address without NULL status")
    else:
        require(status not in (None, "NULL"), f"{label} {slot}: nonzero address with NULL status")
    return value, str(status or "STATUS_MISSING")


def index_nested_pointer_identities(index, metadata, label):
    """Validate CP38/CP18 pointer slots and index complete nested UObject identities."""
    raw = metadata.get("pointer_slots_raw")
    require(isinstance(raw, list), f"{label}: pointer_slots_raw missing or malformed")
    require(all(isinstance(item, dict) for item in raw),
            f"{label}: pointer_slots_raw contains a non-object item")
    offsets = [item.get("offset") for item in raw]
    require(len(offsets) == len(set(offsets)), f"{label}: duplicate pointer_slots_raw offsets")
    require(set(offsets) <= set(ALL_QWORD_SLOTS),
            f"{label}: unexpected pointer slot offsets {sorted(set(offsets) - set(ALL_QWORD_SLOTS))!r}")
    if metadata.get("extension_read_status") == "OK":
        require(set(offsets) == set(ALL_QWORD_SLOTS),
                f"{label}: complete extension does not contain all nine producer qword slots")
    counts = collections.Counter()
    for item in raw:
        offset = item.get("offset")
        pointer_address = parse_address(item.get("address"), f"{label} {offset} raw pointer", allow_null=True)
        status = item.get("status")
        if pointer_address is None:
            require(status == "NULL", f"{label} {offset}: zero raw address without NULL status")
            counts[(offset, "RAW_NULL")] += 1
        else:
            require(status not in (None, "NULL"),
                    f"{label} {offset}: nonzero raw address with missing/NULL status")
            counts[(offset, "RAW_NONZERO")] += 1
        uobject = item.get("uobject")
        if uobject is None:
            counts[(offset, "UOBJECT_ABSENT")] += 1
            continue
        require(isinstance(uobject, dict), f"{label} {offset}: nested UObject metadata is not an object")
        require(pointer_address is not None, f"{label} {offset}: UObject metadata exists for a NULL raw pointer")
        require(set(uobject) == CP38_UOBJECT_KEYS,
                f"{label} {offset}: CP18 UObject metadata keys differ; "
                f"missing={sorted(CP38_UOBJECT_KEYS - set(uobject))}, "
                f"extra={sorted(set(uobject) - CP38_UOBJECT_KEYS)}")
        uobject_address = parse_address(uobject.get("va"), f"{label} {offset} UObject va")
        require(pointer_address == uobject_address, f"{label} {offset}: raw pointer/UObject va mismatch")
        for key in ("name", "class_type"):
            require(isinstance(uobject.get(key), str) and uobject[key], f"{label} {offset}: UObject {key} missing")
        for key in ("class_name", "outer_name"):
            require(isinstance(uobject.get(key), str), f"{label} {offset}: UObject {key} must be a string")
        require(isinstance(uobject.get("index"), int) and not isinstance(uobject.get("index"), bool),
                f"{label} {offset}: UObject index must be an integer")
        add_identity(index, uobject_address, "UOBJECT", uobject["name"], uobject["class_type"],
                     "sdk_nested_ffield.source_metadata_json", "nested raw pointer UObject")
        counts[(offset, "RAW_VA_MATCH_COMPLETE_IDENTITY")] += 1
    return counts


def verify_manifests(db37, db38, fixture=False):
    m37 = db37.execute("SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count FROM sdk_manifest WHERE singleton=1").fetchone()
    require(m37 is not None, "CP37 manifest missing")
    m38 = db38.execute("SELECT schema_version,cp32_sha256,cp37_sha256,nested_field_count,nested_relation_count FROM sdk_nested_manifest WHERE singleton=1").fetchone()
    require(m38 is not None, "CP38 manifest missing")
    if fixture:
        require(m37["schema_version"] == CP37_SCHEMA, "CP37 fixture schema version mismatch")
        require(m38["schema_version"] == CP38_SCHEMA, "CP38 fixture schema version mismatch")
        return
    require(tuple(m37) == (CP37_SCHEMA, CP32_SHA256, 15_191_073, 234_149),
            f"CP37 manifest mismatch: {tuple(m37)!r}")
    require(tuple(m38) == (CP38_SCHEMA, CP32_SHA256, CP37_SIDECAR_SHA256, 10_784, 10_784),
            f"CP38 manifest mismatch: {tuple(m38)!r}")
    c37 = {t: db37.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in EXPECTED_CP37}
    c38 = {t: db38.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in EXPECTED_CP38}
    require(c37 == EXPECTED_CP37, f"CP37 row counts mismatch: {c37!r}")
    require(c38 == EXPECTED_CP38, f"CP38 row counts mismatch: {c38!r}")
    require(m37["property_reference_count"] == c37["sdk_property_ref"], "CP37 reference manifest count mismatch")
    require(m38["nested_field_count"] == c38["sdk_nested_ffield"], "CP38 nested field manifest count mismatch")
    require(m38["nested_relation_count"] == c38["sdk_nested_ffield_relation"], "CP38 nested relation manifest count mismatch")


def build_identity_index(db37, db38):
    index = collections.defaultdict(lambda: collections.defaultdict(set))
    canonical = {}
    nested = {}
    owners = set()
    nested_pointer_contract_counts = collections.Counter()

    for row in db37.execute("SELECT address,name,object_class,source_metadata_json FROM sdk_type ORDER BY address"):
        require(isinstance(row["name"], str) and row["name"], f"sdk_type {row['address']} name missing")
        require(isinstance(row["object_class"], str) and row["object_class"], f"sdk_type {row['address']} class missing")
        add_identity(index, row["address"], "UOBJECT", row["name"], row["object_class"], "sdk_type", "sdk_type")
        owners.add(parse_address(row["address"], "sdk_type.address"))

    for row in db37.execute("SELECT address,field_name,field_class,owner_type_ref,source_metadata_json FROM sdk_field ORDER BY address"):
        addr = parse_address(row["address"], "sdk_field.address")
        require(addr not in canonical, f"Duplicate canonical FField address {row['address']}")
        owner = parse_address(row["owner_type_ref"], f"sdk_field {row['address']} owner")
        require(owner in owners, f"Dangling canonical FField Owner {row['address']} -> {row['owner_type_ref']}")
        metadata = parse_json_object(row["source_metadata_json"], f"sdk_field {row['address']} metadata")
        require(metadata.get("field_class") == row["field_class"], f"{row['address']}: field_class column/metadata mismatch")
        require(metadata.get("name") == row["field_name"], f"{row['address']}: field_name column/metadata mismatch")
        descriptor = metadata_field_descriptor(metadata, f"sdk_field {row['address']}")
        add_identity(index, row["address"], "CANONICAL_FFIELD", row["field_name"], row["field_class"], "sdk_field", "sdk_field")
        add_identity(index, descriptor, "FFIELDCLASS_DESCRIPTOR", row["field_class"], "FFieldClass", "sdk_field +0x08", "sdk_field descriptor")
        canonical[addr] = {"name": row["field_name"], "class": row["field_class"], "owner": owner, "metadata": metadata}

    for row in db38.execute("SELECT address,field_name,field_class,owner_parent_field_ref,owner_tag,source_metadata_json FROM sdk_nested_ffield ORDER BY address"):
        addr = parse_address(row["address"], "sdk_nested_ffield.address")
        require(addr not in nested, f"Duplicate nested FField address {row['address']}")
        parent = parse_address(row["owner_parent_field_ref"], f"nested {row['address']} parent")
        require(parent in canonical, f"Nested FField parent missing from canonical index: {row['address']} -> {row['owner_parent_field_ref']}")
        require(row["owner_tag"] == 0, f"Nested FField Owner tag is not zero: {row['address']}")
        metadata = parse_json_object(row["source_metadata_json"], f"sdk_nested_ffield {row['address']} metadata")
        require(parse_address(metadata.get("address"), "nested metadata address") == addr,
                f"{row['address']}: metadata address mismatch")
        require(metadata.get("field_class") == row["field_class"], f"{row['address']}: nested field_class mismatch")
        require(metadata.get("field_name") == row["field_name"], f"{row['address']}: nested field_name mismatch")
        require(metadata.get("field_name_status") == "OK",
                f"{row['address']}: CP38 field name was not decoded cleanly")
        require(metadata.get("field_class_descriptor_status") == "OK",
                f"{row['address']}: CP38 FFieldClass descriptor was not decoded cleanly")
        require(parse_address(metadata.get("owner_parent_field_ref"), "nested metadata parent") == parent,
                f"{row['address']}: metadata parent mismatch")
        descriptor = metadata_field_descriptor(metadata, f"sdk_nested_ffield {row['address']}")
        add_identity(index, row["address"], "NESTED_FFIELD", row["field_name"], row["field_class"], "sdk_nested_ffield", "nested field")
        add_identity(index, descriptor, "FFIELDCLASS_DESCRIPTOR", row["field_class"], "FFieldClass", "sdk_nested_ffield +0x08", "nested descriptor")
        nested_pointer_contract_counts.update(index_nested_pointer_identities(index, metadata, f"nested {row['address']}"))
        nested[addr] = {"name": row["field_name"], "class": row["field_class"], "parent": parent, "metadata": metadata}

    for row in db37.execute("""
        SELECT target_address,target_kind,target_name,target_class,target_export_status,validation_status,raw_target_status
        FROM sdk_property_ref
        WHERE relation_kind='REGISTRY_TYPE_REFERENCE'
        ORDER BY target_address
    """):
        require(row["validation_status"] == "UOBJECT_REGISTRY_TARGET_VERIFIED",
                f"Unvalidated UObject registry relation at {row['target_address']}")
        require(row["raw_target_status"] == "UOBJECT_REGISTRY_MATCH",
                f"UObject registry raw target not matched at {row['target_address']}")
        expected_kind = (
            "UCLASS" if row["target_class"] in {"Class", "WidgetBlueprintGeneratedClass", "BlueprintGeneratedClass"}
            else "USCRIPTSTRUCT" if row["target_class"] in {"ScriptStruct", "UserDefinedStruct"}
            else "UENUM" if row["target_class"] in {"Enum", "UserDefinedEnum"}
            else "UFUNCTION" if row["target_class"] in {"Function", "DelegateFunction", "SparseDelegateFunction"}
            else "UOBJECT"
        )
        require(row["target_kind"] == expected_kind,
                f"UObject registry target_kind mismatch at {row['target_address']}: "
                f"class={row['target_class']!r} kind={row['target_kind']!r} expected={expected_kind!r}")
        require(row["target_export_status"] in {"REFLECTION_TYPE_EXPORTED", "UOBJECT_REGISTRY_STUB_ONLY"},
                f"Unexpected UObject registry export status at {row['target_address']}: {row['target_export_status']!r}")
        addr = parse_address(row["target_address"], "registry target")
        require(isinstance(row["target_name"], str) and row["target_name"], f"Registry target name missing at {row['target_address']}")
        require(isinstance(row["target_class"], str) and row["target_class"], f"Registry target class missing at {row['target_address']}")
        # Conflicting metadata for one address is retained as ambiguity, not fatal.
        add_identity(index, addr, "UOBJECT", row["target_name"], row["target_class"], "sdk_property_ref", "registry target")

    # Every descriptor address must identify one class name across canonical + nested rows.
    descriptor_names = collections.defaultdict(set)
    for addr, families in index.items():
        for name, cls in families.get("FFIELDCLASS_DESCRIPTOR", set()):
            descriptor_names[addr].add(name)
    descriptor_conflicts = {address_text(a): sorted(names) for a, names in descriptor_names.items() if len(names) != 1}
    nested_canonical_overlap = set(canonical).intersection(nested)
    nested_canonical_overlap_matches = sum(
        canonical[address]["name"] == nested[address]["name"]
        and canonical[address]["class"] == nested[address]["class"]
        for address in nested_canonical_overlap
    )
    overlap_summary = {
        "address_count": len(nested_canonical_overlap),
        "identity_matches": nested_canonical_overlap_matches,
        "identity_mismatches": len(nested_canonical_overlap) - nested_canonical_overlap_matches,
    }
    return index, canonical, nested, descriptor_conflicts, nested_pointer_contract_counts, overlap_summary


def verify_nested_relations(db37, db38, canonical, nested):
    counts = collections.Counter()
    referenced_children = set()
    for rel in db38.execute("""
        SELECT parent_field_ref,slot_offset,nested_field_ref,parent_field_name,parent_field_class,
               nested_field_name,nested_field_class,validation_status
        FROM sdk_nested_ffield_relation ORDER BY parent_field_ref,slot_offset
    """):
        parent = parse_address(rel["parent_field_ref"], "nested relation parent")
        child = parse_address(rel["nested_field_ref"], "nested relation child")
        referenced_children.add(child)
        require(parent in canonical, f"Nested relation parent not canonical: {rel['parent_field_ref']}")
        require(child in nested, f"Nested relation target not materialized: {rel['nested_field_ref']}")
        prow = canonical[parent]
        crow = nested[child]
        require(rel["validation_status"] == "FFIELD_SIGNATURE_AND_OWNER_TAG0_PARENT_VERIFIED",
                f"Nested relation validation status mismatch at {rel['parent_field_ref']} {rel['slot_offset']}")
        require(prow["name"] == rel["parent_field_name"] and prow["class"] == rel["parent_field_class"],
                f"Nested relation parent identity mismatch at {rel['parent_field_ref']}")
        require(crow["name"] == rel["nested_field_name"] and crow["class"] == rel["nested_field_class"],
                f"Nested relation child identity mismatch at {rel['nested_field_ref']}")
        require(crow["parent"] == parent, f"Nested relation child Owner mismatch at {rel['nested_field_ref']}")
        meta = prow["metadata"]
        values = meta.get("candidate_pointer_values")
        require(isinstance(values, dict) and rel["slot_offset"] in values,
                f"Nested parent raw slot missing at {rel['parent_field_ref']} {rel['slot_offset']}")
        require(parse_address(values[rel["slot_offset"]], "nested parent raw pointer") == child,
                f"Nested parent raw pointer mismatch at {rel['parent_field_ref']} {rel['slot_offset']}")
        counts[(rel["parent_field_class"], rel["slot_offset"])] += 1
    require(referenced_children == set(nested),
            f"Nested relation/identity set mismatch: referenced={len(referenced_children)} materialized={len(nested)}")
    return counts


def classify_identity(families):
    if not families:
        return "UNRESOLVED"
    family_names = sorted(families)
    if len(family_names) > 1:
        return "AMBIGUOUS_CROSS_FAMILY"
    family = family_names[0]
    identities = families[family]
    if len(identities) > 1:
        return "AMBIGUOUS_WITHIN_FAMILY"
    return "KNOWN_" + family


def run_audit(db37_path, db38_path, report_path, tag, fixture=False):
    if not fixture:
        require(Path(db37_path).stat().st_size == CP37_SIZE, "CP37 byte-size mismatch")
        require(Path(db38_path).stat().st_size == CP38_SIZE, "CP38 byte-size mismatch")
        require(sha256_file(db37_path) == CP37_SHA256, "CP37 SHA-256 mismatch")
        require(sha256_file(db38_path) == CP38_SHA256, "CP38 SHA-256 mismatch")

    db37 = open_readonly(db37_path, "CP37")
    db38 = open_readonly(db38_path, "CP38")
    try:
        verify_columns(db37, CP37_COLUMNS, CP37_TYPES, "CP37")
        verify_columns(db38, CP38_COLUMNS, CP38_TYPES, "CP38")
        verify_manifests(db37, db38, fixture)
        quick37 = db37.execute("PRAGMA quick_check").fetchone()[0]
        quick38 = db38.execute("PRAGMA quick_check").fetchone()[0]
        require(quick37 == "ok" and quick38 == "ok", f"SQLite quick_check: CP37={quick37}, CP38={quick38}")

        identity_index, canonical, nested, descriptor_conflicts, nested_pointer_contract_counts, overlap_summary = build_identity_index(db37, db38)
        nested_relations = verify_nested_relations(db37, db38, canonical, nested)
        if not fixture:
            require(dict(nested_relations) == EXPECTED_NESTED_RELATIONS,
                    f"CP38 nested relation population mismatch: {dict(nested_relations)!r}")

        slot_counts = collections.Counter()
        class_slot_counts = collections.Counter()
        statuses = collections.Counter()
        value_frequencies = collections.Counter()
        samples = collections.defaultdict(list)
        extension_statuses = collections.Counter()
        canonical_opaque_rows = collections.Counter()
        canonical_opaque_values = collections.defaultdict(set)
        canonical_candidate_metadata = collections.Counter()

        for row in db37.execute("SELECT address,field_class,source_metadata_json FROM sdk_field ORDER BY address"):
            field_class = row["field_class"]
            for slot in RESIDUAL_SLOTS.get(field_class, ()):
                label = f"canonical {row['address']} {field_class} {slot}"
                meta = canonical[parse_address(row["address"])]["metadata"]
                value, state = get_candidate_pointer(meta, slot, label)
                slot_counts[(field_class, slot)] += 1
                class_slot_counts[(field_class, slot, "CANONICAL", state)] += 1
                if value is None:
                    statuses[(field_class, slot, "CANONICAL", "NULL")] += 1
                    continue
                candidate_targets = meta.get("candidate_pointer_targets") or []
                require(isinstance(candidate_targets, list),
                        f"{label}: candidate_pointer_targets is not a list")
                require(all(isinstance(item, dict) for item in candidate_targets),
                        f"{label}: candidate_pointer_targets contains a non-object item")
                candidate_rows = [item for item in candidate_targets if item.get("offset") == slot]
                require(len(candidate_rows) <= 1,
                        f"{label}: duplicate candidate_pointer_targets entries for {slot}")
                if candidate_rows:
                    canonical_candidate_metadata[(field_class, slot)] += 1
                    prefix = "CANDIDATE_METADATA_"
                else:
                    canonical_opaque_rows[(field_class, slot)] += 1
                    canonical_opaque_values[(field_class, slot)].add(value)
                    prefix = ""
                value_frequencies[(field_class, slot, "CANONICAL", value)] += 1
                family = classify_identity(identity_index.get(value, {}))
                status = prefix + family
                statuses[(field_class, slot, "CANONICAL", status)] += 1
                if len(samples[(field_class, slot, "CANONICAL", status)]) < 8:
                    samples[(field_class, slot, "CANONICAL", status)].append((row["address"], address_text(value)))

        for row in db38.execute("SELECT address,field_class,source_metadata_json FROM sdk_nested_ffield ORDER BY address"):
            field_class = row["field_class"]
            if field_class not in RESIDUAL_SLOTS:
                continue
            label = f"nested {row['address']} {field_class}"
            meta = nested[parse_address(row["address"])]["metadata"]
            extension_statuses[(field_class, str(meta.get("extension_read_status")))] += 1
            for slot in RESIDUAL_SLOTS[field_class]:
                value, state = get_nested_pointer(meta, slot, label)
                slot_counts[(field_class, slot)] += 1
                class_slot_counts[(field_class, slot, "NESTED", state)] += 1
                if state == "SLOT_NOT_CAPTURED":
                    statuses[(field_class, slot, "NESTED", "UNAVAILABLE_" + str(meta.get("extension_read_status")))] += 1
                    continue
                if value is None:
                    statuses[(field_class, slot, "NESTED", "NULL")] += 1
                    continue
                value_frequencies[(field_class, slot, "NESTED", value)] += 1
                family = classify_identity(identity_index.get(value, {}))
                statuses[(field_class, slot, "NESTED", family)] += 1
                if len(samples[(field_class, slot, "NESTED", family)]) < 8:
                    samples[(field_class, slot, "NESTED", family)].append((row["address"], address_text(value)))

        if not fixture:
            actual = {
                key: (canonical_opaque_rows[key], len(canonical_opaque_values[key]))
                for key in EXPECTED_CANONICAL_OPAQUE
            }
            require(actual == EXPECTED_CANONICAL_OPAQUE,
                    f"CP53 canonical opaque population drift: {actual!r}")
            unexpected = {
                key: count for key, count in canonical_opaque_rows.items()
                if key not in EXPECTED_CANONICAL_OPAQUE and count
            }
            require(not unexpected, f"Unexpected canonical opaque residual slots: {unexpected!r}")

        lines = [
            "SILVER PALACE FPROPERTY OPAQUE-TAIL IDENTITY RECONCILIATION — CP70",
            f"CP70_TAG={tag}",
            "ROADMAP_ITEM=2_FField_FProperty",
            "MODE=OFFLINE_CP37_CP38_SQLITE_READ_ONLY",
            f"CANONICAL_FFIELD_IDENTITIES={len(canonical)}",
            f"NESTED_FFIELD_IDENTITIES={len(nested)}",
            f"IDENTITY_ADDRESS_KEYS={len(identity_index)}",
            f"FFIELDCLASS_DESCRIPTOR_CONFLICTS={len(descriptor_conflicts)}",
            f"NESTED_CANONICAL_ADDRESS_OVERLAP={overlap_summary!r}",
            f"NESTED_POINTER_SLOT_CONTRACT_COUNTS={dict((f'{k[0]}|{k[1]}',v) for k,v in sorted(nested_pointer_contract_counts.items()))!r}",
            f"NESTED_UOBJECT_IDENTITIES_INDEXED={sum(v for (offset,state),v in nested_pointer_contract_counts.items() if state == 'RAW_VA_MATCH_COMPLETE_IDENTITY')}",
            f"NESTED_RELATION_POPULATIONS={dict((f'{k[0]}|{k[1]}',v) for k,v in sorted(nested_relations.items()))!r}",
            "",
            "CP53_CANONICAL_OPAQUE_POPULATION_RECONCILIATION",
        ]
        for (fc, slot), expected in sorted(EXPECTED_CANONICAL_OPAQUE.items()):
            actual = (canonical_opaque_rows[(fc, slot)], len(canonical_opaque_values[(fc, slot)]))
            lines.append(f"{fc} {slot} NONZERO_ROWS={actual[0]} UNIQUE_VALUES={actual[1]} EXPECTED={expected!r}")
        lines.extend([
            f"CANONICAL_CANDIDATE_METADATA_COUNTS={dict((f'{k[0]}|{k[1]}',v) for k,v in sorted(canonical_candidate_metadata.items()))!r}",
            "",
            "CLASS_SLOT_STATUS_COUNTS",
        ])
        for (fc, slot, population, status), count in sorted(statuses.items()):
            lines.append(f"{fc} {slot} {population} {status}={count}")
        lines.extend(["", "NESTED_EXTENSION_READ_STATUS"])
        for (fc, state), count in sorted(extension_statuses.items()):
            lines.append(f"{fc} {state}={count}")
        lines.extend(["", "CANONICAL_NESTED_CAPTURE_COUNTS"])
        for (fc, slot, population, state), count in sorted(class_slot_counts.items()):
            lines.append(f"{fc} {slot} {population} {state}={count}")
        lines.extend(["", "NONZERO_VALUE_FREQUENCIES"])
        for (fc, slot, population, value), count in sorted(value_frequencies.items(), key=lambda x: (x[0][0], x[0][1], x[0][2], x[0][3])):
            lines.append(f"{fc} {slot} {population} {address_text(value)} ROWS={count}")
        lines.extend(["", "SAMPLE_MATCHES_MAX_8_PER_CLASS_SLOT_STATUS"])
        for (fc, slot, population, status), items in sorted(samples.items()):
            lines.append(f"{fc} {slot} {population} {status}: " + "; ".join(f"source={s} value={v}" for s, v in items))
        lines.extend(["", "FFIELDCLASS_DESCRIPTOR_CONFLICT_DETAILS"])
        for addr, names in sorted(descriptor_conflicts.items()):
            lines.append(f"{addr} CLASS_NAMES={names!r}")
        lines.extend([
            "",
            "SAFETY_AND_LIMITS",
            "CP37_OPEN_MODE=ro",
            "CP38_OPEN_MODE=ro",
            "SQLITE_QUERY_ONLY=1",
            "CORE_READS=0",
            "LIVE_PROCESS_ACCESS=NO",
            "IDA_ACCESS=NO",
            "GAME_MEMORY_WRITES=NO",
            "DATABASE_WRITES=NO",
            "SEMANTIC_MEMBER_NAMES_PROMOTED=NO",
            "POINTER_ROLE_PROMOTED=NO",
            "FPropertyLayoutValidated=NO",
            "CP70_STATUS=OFFLINE_OPAQUE_TAIL_IDENTITY_RECONCILIATION_COMPLETE",
            "PROBE_EXIT_STATUS=0",
        ])
        output = Path(report_path)
        require(not output.exists(), f"Refusing to overwrite report: {output}")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    finally:
        db37.close()
        db38.close()
    print("\n".join(lines))
    print(f"REPORT_PATH={output}")
    print(f"REPORT_BYTES={output.stat().st_size}")
    print(f"PROBE_EXIT_STATUS=0")


def create_fixture_db(path37, path38, defect=None):
    """Build compact schema-exact disposable test databases."""
    d37 = sqlite3.connect(path37)
    d38 = sqlite3.connect(path38)
    d37.executescript("""
      CREATE TABLE sdk_manifest(singleton INTEGER PRIMARY KEY,schema_version TEXT,source_sdk_sha256 TEXT,source_sdk_bytes INTEGER,property_reference_count INTEGER);
      CREATE TABLE sdk_type(address TEXT PRIMARY KEY,name TEXT,object_class TEXT,source_category TEXT,super_struct_ref TEXT,properties_size_candidate INTEGER,source_metadata_json TEXT);
      CREATE TABLE sdk_field(address TEXT PRIMARY KEY,field_name TEXT,field_class TEXT,owner_type_ref TEXT,next_field_ref TEXT,element_size_candidate INTEGER,value_34_raw INTEGER,flags_38_raw_candidate TEXT,value_40_raw INTEGER,offset_internal_candidate INTEGER,source_metadata_json TEXT);
      CREATE TABLE sdk_property_ref(id INTEGER PRIMARY KEY,source_field_ref TEXT,source_field_name TEXT,source_field_class TEXT,source_owner_type_ref TEXT,source_owner_type_name TEXT,slot_offset TEXT,relation_kind TEXT,target_address TEXT,target_kind TEXT,target_name TEXT,target_class TEXT,target_owner_ref TEXT,target_owner_relation TEXT,target_owner_ancestor_distance INTEGER,target_export_status TEXT,validation_status TEXT,raw_target_status TEXT,evidence_basis_json TEXT);
    """)
    d38.executescript("""
      CREATE TABLE sdk_nested_manifest(singleton INTEGER PRIMARY KEY,schema_version TEXT,cp32_sha256 TEXT,cp37_sha256 TEXT,nested_field_count INTEGER,nested_relation_count INTEGER);
      CREATE TABLE sdk_nested_ffield(address TEXT PRIMARY KEY,field_name TEXT,field_class TEXT,owner_parent_field_ref TEXT,next_field_ref TEXT,owner_tag INTEGER,name_match INTEGER,source_metadata_json TEXT);
      CREATE TABLE sdk_nested_ffield_relation(parent_field_ref TEXT,slot_offset TEXT,nested_field_ref TEXT,parent_field_name TEXT,parent_field_class TEXT,nested_field_name TEXT,nested_field_class TEXT,name_rule_expected TEXT,name_rule_match INTEGER,validation_status TEXT,PRIMARY KEY(parent_field_ref,slot_offset));
    """)
    header = (0xA000).to_bytes(8,"little") + (0xF000).to_bytes(8,"little") + b"\0"*32
    d37.execute("INSERT INTO sdk_manifest VALUES(1,?,?,?,?)",(CP37_SCHEMA,CP32_SHA256,15191073,1))
    d38.execute("INSERT INTO sdk_nested_manifest VALUES(1,?,?,?,?,?)",(CP38_SCHEMA,CP32_SHA256,CP37_SIDECAR_SHA256,1,1))
    d37.execute("INSERT INTO sdk_type VALUES(?,?,?,?,?,?,?)",("0x1000","Owner","ScriptStruct","USCRIPTSTRUCT",None,64,"{}"))
    d37.execute("INSERT INTO sdk_type VALUES(?,?,?,?,?,?,?)",("0x9000","Widget","Class","UCLASS",None,64,"{}"))
    def field_meta(name, cls, value78="0x0", value80="0x0", owner="0x1000", descriptor=None, value70="0x0"):
        descriptor = descriptor or {"BoolProperty":"0xF000","ArrayProperty":"0xF001"}.get(cls, "0xF002")
        raw = bytearray(header)
        raw[8:16] = int(descriptor,16).to_bytes(8,"little")
        return json.dumps({"name":name,"field_class":cls,"field_class_descriptor":descriptor,
            "raw_field_header_hex":bytes(raw).hex(),"candidate_pointer_values":{
              "+0x48":"0x0","+0x50":"0x0","+0x58":"0x0","+0x60":"0x0",
              "+0x68":"0x0","+0x70":value70,"+0x78":value78,"+0x80":value80,"+0x88":"0x0"}})
    if defect == "malformed_metadata":
        meta = "{broken"
    elif defect == "duplicate_json_key":
        meta = '{"name":"bA","field_class":"BoolProperty","field_class":"ByteProperty","field_class_descriptor":"0xF000","raw_field_header_hex":""}'
    else:
        bool_target = "0x1100" if defect == "duplicate_identity" else ("0x3000" if defect == "uobject_identity_conflict" else "0x2100")
        bool_value80 = "0xF000" if defect == "descriptor_conflict" else "0x3000"
        meta = field_meta("bA","BoolProperty",bool_target,bool_value80)
        if defect == "missing_slot":
            md = json.loads(meta); md["candidate_pointer_values"].pop("+0x78"); meta = json.dumps(md)
        if defect == "raw_header_descriptor_mismatch":
            md = json.loads(meta); md["field_class_descriptor"] = "0xF009"; meta = json.dumps(md)
    owner_ref = "0xDEAD" if defect == "dangling_owner" else "0x1000"
    d37.execute("INSERT INTO sdk_field VALUES(?,?,?,?,?,?,?,?,?,?,?)",("0x1100","bA","BoolProperty",owner_ref,None,1,0,"0",0,0,meta))
    array_target = "0x1100" if defect == "duplicate_identity" else "0x2100"
    array_meta = field_meta("Items","ArrayProperty",array_target,"0x0")
    d37.execute("INSERT INTO sdk_field VALUES(?,?,?,?,?,?,?,?,?,?,?)",("0x1101","Items","ArrayProperty","0x1000",None,8,0,"0",0,0,array_meta))
    int_meta = field_meta("Health","IntProperty","0x0","0x0",value70="0xDEAD")
    d37.execute("INSERT INTO sdk_field VALUES(?,?,?,?,?,?,?,?,?,?,?)",("0x1102","Health","IntProperty","0x1000",None,4,0,"0",0,0,int_meta))
    d37.execute("INSERT INTO sdk_type VALUES(?,?,?,?,?,?,?)",("0x3000","KnownWidget","Class","UCLASS",None,64,"{}"))
    d37.execute("INSERT INTO sdk_property_ref VALUES(1,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("0x1100","bA","BoolProperty","0x1000","Owner","+0x70","REGISTRY_TYPE_REFERENCE","0x3000","UCLASS","KnownWidget","Class",None,None,None,"UOBJECT_REGISTRY_STUB_ONLY","UOBJECT_REGISTRY_TARGET_VERIFIED","UOBJECT_REGISTRY_MATCH","{}"))
    if defect == "uobject_identity_conflict":
        d37.execute("INSERT INTO sdk_property_ref VALUES(2,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("0x1100","bA","BoolProperty","0x1000","Owner","+0x78","REGISTRY_TYPE_REFERENCE","0x3000","UCLASS","ConflictingWidget","Class",None,None,None,"UOBJECT_REGISTRY_STUB_ONLY","UOBJECT_REGISTRY_TARGET_VERIFIED","UOBJECT_REGISTRY_MATCH","{}"))
    if defect == "descriptor_conflict":
        byte_meta = field_meta("Bytes","ByteProperty","0x0","0x0",descriptor="0xF000")
        d37.execute("INSERT INTO sdk_field VALUES(?,?,?,?,?,?,?,?,?,?,?)",("0x1103","Bytes","ByteProperty","0x1000",None,1,0,"0",0,0,byte_meta))
    nested_slots = [{"offset":off,"address":"0x0","status":"NULL","uobject":None} for off in ALL_QWORD_SLOTS]
    extension_status = "OK"
    if defect == "nested_extension_unreadable":
        nested_slots = [item for item in nested_slots if item["offset"] != "+0x78"]
        extension_status = "UNMAPPED"
    if defect == "nested_slot_coverage":
        nested_slots = [item for item in nested_slots if item["offset"] != "+0x88"]
    if defect == "nested_slot_duplicate":
        nested_slots.append(dict(next(item for item in nested_slots if item["offset"] == "+0x78")))
    if defect == "nested_slot_status_mismatch":
        next(item for item in nested_slots if item["offset"] == "+0x48")["status"] = "FILE_BACKED"
    if defect in {"nested_uobject", "nested_uobject_mismatch", "nested_uobject_conflict", "nested_uobject_bad_shape"}:
        raw_address = "0x3000" if defect == "nested_uobject_conflict" else "0x5000"
        metadata_address = "0x5001" if defect == "nested_uobject_mismatch" else raw_address
        nested_slots = [
            {"offset":item["offset"], "address":raw_address, "status":"FILE_BACKED",
             "uobject":(
                 {"address":metadata_address,"name":"NestedOnlyObject","object_class":"Class"}
                 if defect == "nested_uobject_bad_shape"
                 else {"va":metadata_address,
                       "name":"NestedConflict" if defect == "nested_uobject_conflict" else "NestedOnlyObject",
                       "class_type":"Class", "class_name":"Class", "outer_name":"Package", "index":999}
             )}
            if item["offset"] == "+0x78" else item
            for item in nested_slots
        ]
    nested_address = "0x1100" if defect == "duplicate_identity" else "0x2100"
    nested_meta = {"address":nested_address,"field_name":"Inner","field_name_status":"OK",
      "field_class":"BoolProperty","field_class_descriptor":"0xF000","field_class_descriptor_status":"OK",
      "raw_field_header_hex":(0xA001).to_bytes(8,"little").hex()+(0xF000).to_bytes(8,"little").hex()+("00"*32),
      "owner_parent_field_ref":"0x1101","owner_tag":0,"owner_pointer_status":"FILE_BACKED",
      "extension_read_status":extension_status,"pointer_slots_raw":nested_slots}
    d38.execute("INSERT INTO sdk_nested_ffield VALUES(?,?,?,?,?,?,?,?)",
        (nested_address,"Inner","BoolProperty","0x1101",None,0,1,json.dumps(nested_meta)))
    relation_parent = "0xDEAD" if defect == "nested_parent_failure" else "0x1101"
    d38.execute("INSERT INTO sdk_nested_ffield_relation VALUES(?,?,?,?,?,?,?,?,?,?)",
        (relation_parent,"+0x78",nested_address,"Items","ArrayProperty","Inner","BoolProperty","Inner",1,"FFIELD_SIGNATURE_AND_OWNER_TAG0_PARENT_VERIFIED"))
    if defect == "missing_column":
        d37.execute("ALTER TABLE sdk_field RENAME TO sdk_field_old")
        d37.execute("CREATE TABLE sdk_field(address TEXT PRIMARY KEY,field_name TEXT,field_class TEXT,owner_type_ref TEXT,source_metadata_json TEXT)")
        d37.execute("INSERT INTO sdk_field SELECT address,field_name,field_class,owner_type_ref,source_metadata_json FROM sdk_field_old")
        d37.execute("DROP TABLE sdk_field_old")
    d37.commit(); d38.commit(); d37.close(); d38.close()


def self_test():
    require(parse_address("0x10") == 16, "hex address parser")
    require(parse_address("16") == 16, "decimal address parser")
    require(parse_address("0x0", allow_null=True) is None, "null pointer parser")
    bool_address_rejected = False
    try:
        parse_address(False, "boolean fixture")
    except RuntimeError:
        bool_address_rejected = True
    require(bool_address_rejected, "boolean False was incorrectly treated as a NULL address")
    require(classify_identity({}) == "UNRESOLVED", "unresolved classification")
    require(classify_identity({"CANONICAL_FFIELD":{("x","BoolProperty","sdk_field")}}) == "KNOWN_CANONICAL_FFIELD", "canonical classification")
    require(classify_identity({"CANONICAL_FFIELD":{("x","BoolProperty","sdk_field")},"UOBJECT":{("y","Class","sdk_property_ref")}}) == "AMBIGUOUS_CROSS_FAMILY", "cross-family ambiguity")
    require(classify_identity({"CANONICAL_FFIELD":{("x","BoolProperty"),("y","BoolProperty")}}) == "AMBIGUOUS_WITHIN_FAMILY", "within-family ambiguity")
    report_count = 0
    with tempfile.TemporaryDirectory(prefix="cp70_selftest_") as tmp:
        root = Path(tmp)
        p37, p38 = root/"a.sqlite", root/"b.sqlite"
        create_fixture_db(p37,p38)
        out = root/"ok.txt"
        cmd = [sys.executable, "-S", str(Path(__file__).resolve()), "audit", "--cp37", str(p37), "--cp38", str(p38), "--report", str(out), "--tag", "FIXTURE", "--test-fixture"]
        test_env = dict(os.environ, CP70_SELF_TEST_MODE="1")
        fixture_hash_before = (sha256_file(p37), sha256_file(p38))
        proc = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=test_env)
        require(proc.returncode == 0 and out.is_file(), "CLI integration success failed: "+proc.stdout[-2000:])
        require(fixture_hash_before == (sha256_file(p37), sha256_file(p38)),
                "SQLite fixture bytes changed during read-only CLI audit")
        contents = out.read_text()
        require("KNOWN_CANONICAL_FFIELD=1" in contents or "KNOWN_NESTED_FFIELD=1" in contents or "KNOWN_UOBJECT=1" in contents,
                "CLI integration expected known identity missing")
        require("SQLITE_QUERY_ONLY=1" in contents and "DATABASE_WRITES=NO" in contents, "read-only safety report missing")
        require("IntProperty +0x70 CANONICAL UNRESOLVED=1" in contents, "unresolved value was not preserved")
        require("IntProperty +0x78 CANONICAL NULL=1" in contents, "NULL value was not preserved")
        report_count += 1
        # The production report must not overwrite an existing report.
        proc2 = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=test_env)
        require(proc2.returncode != 0 and "Refusing to overwrite report" in proc2.stdout,
                "CLI overwrite refusal not enforced")
        report_count += 1
        # Negative SQLite fixtures: malformed JSON, dangling owner, nested parent failure, missing column.
        for defect in ("malformed_metadata","duplicate_json_key","dangling_owner","nested_parent_failure","missing_column","missing_slot","raw_header_descriptor_mismatch","nested_uobject_mismatch","nested_uobject_bad_shape","nested_slot_status_mismatch","nested_slot_coverage","nested_slot_duplicate"):
            x37,x38 = root/f"{defect}37.sqlite",root/f"{defect}38.sqlite"
            create_fixture_db(x37,x38,defect=defect)
            xo = root/f"{defect}.txt"
            badcmd = [sys.executable,"-S",str(Path(__file__).resolve()),"audit","--cp37",str(x37),"--cp38",str(x38),"--report",str(xo),"--tag",defect,"--test-fixture"]
            bad = subprocess.run(badcmd,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=test_env)
            require(bad.returncode != 0, f"{defect}: malformed fixture unexpectedly passed")
            require(not xo.exists(), f"{defect}: failure left a success report")
            report_count += 1
        missing_out = root/"missing_input.txt"
        missing_cmd = [sys.executable,"-S",str(Path(__file__).resolve()),"audit","--cp37",str(root/"absent.sqlite"),"--cp38",str(p38),"--report",str(missing_out),"--tag","missing","--test-fixture"]
        missing = subprocess.run(missing_cmd,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=test_env)
        require(missing.returncode != 0 and not missing_out.exists(), "missing input did not fail cleanly")
        report_count += 1
        for defect, expected_text in (("uobject_identity_conflict", "BoolProperty +0x78 CANONICAL AMBIGUOUS_WITHIN_FAMILY=1"),
                                      ("descriptor_conflict", "BoolProperty +0x80 CANONICAL AMBIGUOUS_WITHIN_FAMILY=1")):
            x37,x38 = root/f"{defect}37.sqlite",root/f"{defect}38.sqlite"
            create_fixture_db(x37,x38,defect=defect)
            xo = root/f"{defect}.txt"
            ambcmd = [sys.executable,"-S",str(Path(__file__).resolve()),"audit","--cp37",str(x37),"--cp38",str(x38),"--report",str(xo),"--tag",defect,"--test-fixture"]
            amb = subprocess.run(ambcmd,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=test_env)
            require(amb.returncode == 0 and expected_text in xo.read_text(),
                    f"{defect}: conflicting identity not preserved as ambiguous: "+amb.stdout[-1000:])
            report_count += 1
        for defect, expected_text in (("nested_uobject", "BoolProperty +0x78 NESTED KNOWN_UOBJECT=1"),
                                      ("nested_uobject_conflict", "BoolProperty +0x78 NESTED AMBIGUOUS_WITHIN_FAMILY=1")):
            x37,x38 = root/f"{defect}37.sqlite",root/f"{defect}38.sqlite"
            create_fixture_db(x37,x38,defect=defect)
            xo = root/f"{defect}.txt"
            uobjcmd = [sys.executable,"-S",str(Path(__file__).resolve()),"audit","--cp37",str(x37),"--cp38",str(x38),"--report",str(xo),"--tag",defect,"--test-fixture"]
            uobj = subprocess.run(uobjcmd,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=test_env)
            require(uobj.returncode == 0 and expected_text in xo.read_text(),
                    f"{defect}: nested UObject identity not classified: "+uobj.stdout[-1000:])
            report_count += 1
        x37,x38 = root/"nested_unreadable37.sqlite",root/"nested_unreadable38.sqlite"
        create_fixture_db(x37,x38,defect="nested_extension_unreadable")
        xo = root/"nested_unreadable.txt"
        unreadable_cmd = [sys.executable,"-S",str(Path(__file__).resolve()),"audit","--cp37",str(x37),"--cp38",str(x38),"--report",str(xo),"--tag","nested_unreadable","--test-fixture"]
        unreadable = subprocess.run(unreadable_cmd,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=test_env)
        require(unreadable.returncode == 0 and "BoolProperty +0x78 NESTED UNAVAILABLE_UNMAPPED=1" in xo.read_text(),
                "unreadable nested extension was not preserved as unavailable: "+unreadable.stdout[-1000:])
        report_count += 1
        x37,x38 = root/"duplicate37.sqlite",root/"duplicate38.sqlite"
        create_fixture_db(x37,x38,defect="duplicate_identity")
        xo = root/"duplicate.txt"
        dupcmd = [sys.executable,"-S",str(Path(__file__).resolve()),"audit","--cp37",str(x37),"--cp38",str(x38),"--report",str(xo),"--tag","duplicate_identity","--test-fixture"]
        dup = subprocess.run(dupcmd,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=test_env)
        require(dup.returncode == 0 and "AMBIGUOUS_CROSS_FAMILY=1" in xo.read_text(),
                "database duplicate identity was not retained as ambiguous: "+dup.stdout[-1000:])
        report_count += 1
        # Duplicate identity classification and NULL preservation.
        require(classify_identity({"FFIELDCLASS_DESCRIPTOR":{("BoolProperty","FFieldClass"),("ByteProperty","FFieldClass")}}) == "AMBIGUOUS_WITHIN_FAMILY",
                "conflicting descriptor identity not ambiguous")
        report_count += 1
        # SQLite mode is truly read-only.
        try:
            db=open_readonly(p37,"fixture")
            try:
                db.execute("CREATE TABLE forbidden(x)")
                raise RuntimeError("read-only SQLite accepted a write")
            except sqlite3.OperationalError:
                pass
            finally:
                db.close()
        except RuntimeError:
            raise
        report_count += 1
    print(f"CP70_SELF_TEST=PASS")
    print(f"CP70_SELF_TEST_CASES={report_count+7}")
    print(f"CP70_SELF_TEST_NEGATIVE_CASES=12")
    print(f"CP70_SELF_TEST_AMBIGUITY_CASES=4")
    print(f"CP70_CLI_INTEGRATION=PASS")


def main():
    parser = argparse.ArgumentParser(description="Offline read-only CP37/CP38 opaque FProperty tail identity reconciliation")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("self-test")
    audit = sub.add_parser("audit")
    audit.add_argument("--cp37", required=True)
    audit.add_argument("--cp38", required=True)
    audit.add_argument("--report", required=True)
    audit.add_argument("--tag", required=True)
    audit.add_argument("--test-fixture", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.command == "self-test":
        self_test()
    elif args.command == "audit":
        require(not args.test_fixture or os.environ.get("CP70_SELF_TEST_MODE") == "1",
                "--test-fixture is restricted to the self-test environment")
        run_audit(args.cp37,args.cp38,args.report,args.tag,fixture=args.test_fixture)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"CP70_ERROR={type(exc).__name__}: {exc}",file=sys.stderr)
        raise
