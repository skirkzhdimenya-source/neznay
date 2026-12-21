#!/usr/bin/env python3
import argparse
import collections
import gzip
import hashlib
import io
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

DEFAULT_INPUT = Path("/tmp/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz")
EXPECTED_INPUT_BYTES = 15_191_073
EXPECTED_INPUT_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
EXPECTED_BASE_COUNTS = {
    "sdk_manifest": 1,
    "sdk_type": 40_639,
    "sdk_chain": 32_726,
    "sdk_alias": 53,
    "sdk_field": 132_274,
    "total": 205_693,
}
SCHEMA_VERSION = "silver-palace-core-sdk-property-refs/1"
LINK_SLOTS = (0x48, 0x50, 0x58, 0x60)
NESTED_SLOTS = {
    "ArrayProperty": (0x78,),
    "MapProperty": (0x70, 0x78),
    "SetProperty": (0x70,),
    "OptionalProperty": (0x70,),
}
REGISTRY_SLOTS = {
    "StructProperty": (0x70,),
    "ObjectProperty": (0x70,),
    "ClassProperty": (0x70, 0x78),
    "ByteProperty": (0x70,),
    "EnumProperty": (0x78,),
    "SoftObjectProperty": (0x70,),
    "SoftClassProperty": (0x70,),
    "WeakObjectProperty": (0x70,),
    "LazyObjectProperty": (0x70,),
    "DelegateProperty": (0x70,),
    "MulticastInlineDelegateProperty": (0x70,),
    "MulticastSparseDelegateProperty": (0x70,),
    "InterfaceProperty": (0x70,),
}
REGISTRY_TARGET_CLASSES = {
    ("StructProperty", 0x70): {"ScriptStruct", "UserDefinedStruct"},
    ("ObjectProperty", 0x70): {"Class", "WidgetBlueprintGeneratedClass", "BlueprintGeneratedClass"},
    ("ClassProperty", 0x70): {"Class"},
    ("ClassProperty", 0x78): {"Class"},
    ("ByteProperty", 0x70): {"Enum", "UserDefinedEnum"},
    ("EnumProperty", 0x78): {"Enum"},
    ("SoftObjectProperty", 0x70): {"Class", "BlueprintGeneratedClass"},
    ("SoftClassProperty", 0x70): {"Class"},
    ("WeakObjectProperty", 0x70): {"Class"},
    ("LazyObjectProperty", 0x70): {"Class"},
    ("DelegateProperty", 0x70): {"DelegateFunction", "Function", "SparseDelegateFunction"},
    ("MulticastInlineDelegateProperty", 0x70): {"DelegateFunction", "Function"},
    ("MulticastSparseDelegateProperty", 0x70): {"SparseDelegateFunction"},
    ("InterfaceProperty", 0x70): {"Class", "BlueprintGeneratedClass"},
}
EXPECTED_LINK_COUNTS = {
    0x48: (104_863, 27_411),
    0x50: (23_554, 108_720),
    0x58: (10_368, 121_906),
    0x60: (25_062, 107_212),
}
EXPECTED_NESTED_COUNTS = {
    ("ArrayProperty", 0x78): 7_033,
    ("MapProperty", 0x70): 1_690,
    ("MapProperty", 0x78): 1_690,
    ("SetProperty", 0x70): 336,
    ("OptionalProperty", 0x70): 35,
}
EXPECTED_REGISTRY_COUNTS = {
    ("ByteProperty", 0x70): (1_614, 454),
    ("ClassProperty", 0x70): (746, 0),
    ("ClassProperty", 0x78): (746, 0),
    ("DelegateProperty", 0x70): (244, 0),
    ("EnumProperty", 0x78): (4_858, 0),
    ("InterfaceProperty", 0x70): (124, 0),
    ("LazyObjectProperty", 0x70): (6, 0),
    ("MulticastInlineDelegateProperty", 0x70): (857, 0),
    ("MulticastSparseDelegateProperty", 0x70): (40, 0),
    ("ObjectProperty", 0x70): (18_568, 33),
    ("SoftClassProperty", 0x70): (49, 0),
    ("SoftObjectProperty", 0x70): (433, 0),
    ("StructProperty", 0x70): (30_440, 0),
    ("WeakObjectProperty", 0x70): (793, 0),
}
EVIDENCE = {
    "PROPERTY_LINK_CANDIDATE": [
        "CP19: every non-null target was classified as a known ChildProperties FField with Owner tag 1; each slot graph had zero cycles.",
        "CP20: target owners were classified as the source owner or a SuperStruct ancestor.",
        "CP37: target identity, owner lineage and per-slot graph acyclicity are independently checked against the canonical CP32 rows.",
    ],
    "REGISTRY_TYPE_REFERENCE": [
        "CP19: class-specific pointer targets, including InterfaceProperty, were checked against the committed UObject registry.",
        "CP37: target UObject stubs and allowed object-class families are checked against the canonical CP32 metadata.",
    ],
    "NESTED_FFIELD_CHILD": [
        "CP19: the full class/slot populations were decoded as valid external FFields with Owner tag 0 pointing to the parent FField.",
        "CP19: Array/Set/Optional child names matched the parent; Map child name-suffix checks were recorded separately.",
        "CP32 stores these target addresses but does not export their full FField identity; CP37 does not invent a target name or class.",
    ],
}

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


def reject_duplicate_json_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            fail(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def address(value, label, allow_null=False):
    if value is None:
        if allow_null:
            return None
        fail(f"{label}: null address")
    require(isinstance(value, str), f"{label}: expected hexadecimal string")
    require(value.startswith("0x") and len(value) > 2, f"{label}: malformed address {value!r}")
    try:
        parsed = int(value[2:], 16)
    except ValueError:
        fail(f"{label}: malformed address {value!r}")
    require(parsed > 0 and parsed <= 0xFFFFFFFFFFFFFFFF, f"{label}: invalid pointer range")
    require(value == f"0x{parsed:X}", f"{label}: non-canonical address {value!r}")
    return parsed


def address_text(value):
    return None if value is None else f"0x{value:X}"


def pointer_or_null(value, label):
    if value is None or value == "0x0":
        return None
    return address(value, label)


def offset_value(value, label):
    require(isinstance(value, str) and value.startswith("+0x"), f"{label}: invalid offset {value!r}")
    try:
        parsed = int(value[3:], 16)
    except ValueError:
        fail(f"{label}: invalid offset {value!r}")
    return parsed


def json_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def load_sdk(path):
    require(path.is_file(), f"Canonical CP32 input missing: {path}")
    size = path.stat().st_size
    require(size == EXPECTED_INPUT_BYTES, f"CP32 byte-size mismatch: {size}")
    digest = sha256_file(path)
    require(digest == EXPECTED_INPUT_SHA256, f"CP32 SHA-256 mismatch: {digest}")

    rows = []
    counts = collections.Counter()
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        for index, line in enumerate(handle):
            require(line.endswith("\n"), f"CP32 row {index} lacks final newline")
            require(line.strip(), f"CP32 row {index} is blank")
            row = json.loads(line, object_pairs_hook=reject_duplicate_json_keys)
            require(isinstance(row, dict), f"CP32 row {index} is not an object")
            kind = row.get("record_type")
            require(kind in EXPECTED_BASE_COUNTS, f"Unexpected CP32 record type at row {index}: {kind!r}")
            counts[kind] += 1
            rows.append(row)
    counts["total"] = len(rows)
    require(dict(counts) == EXPECTED_BASE_COUNTS, f"CP32 record counts differ: {dict(counts)!r}")
    manifest = rows[0]
    require(manifest.get("record_type") == "sdk_manifest", "CP32 first row is not sdk_manifest")
    require(manifest.get("schema_version") == "silver-palace-core-sdk/1", "Unexpected CP32 schema")
    require(manifest.get("source_catalog_sha256") == "3c398b17fb856e69c99fe6bbba061a317617f493e06bd2a935469952336ab06b",
            "CP32 source catalog hash mismatch")
    require(manifest.get("record_counts") == {
        "sdk_type": 40_639, "sdk_chain": 32_726, "sdk_alias": 53,
        "sdk_field": 132_274, "total": 205_693
    }, "CP32 manifest counts mismatch")
    return size, digest, rows


def build_indexes(rows):
    types = {}
    fields = {}
    chains = {}
    for row in rows:
        kind = row["record_type"]
        if kind == "sdk_type":
            ref = address(row.get("address"), "sdk_type.address")
            require(ref not in types, f"Duplicate sdk_type {address_text(ref)}")
            types[ref] = row
        elif kind == "sdk_field":
            ref = address(row.get("address"), "sdk_field.address")
            require(ref not in fields, f"Duplicate sdk_field {address_text(ref)}")
            fields[ref] = row
        elif kind == "sdk_chain":
            ref = address(row.get("chain_ref"), "sdk_chain.chain_ref")
            require(ref not in chains, f"Duplicate sdk_chain {address_text(ref)}")
            chains[ref] = row
    require(len(types) == EXPECTED_BASE_COUNTS["sdk_type"], "sdk_type index size mismatch")
    require(len(fields) == EXPECTED_BASE_COUNTS["sdk_field"], "sdk_field index size mismatch")

    super_refs = {}
    for ref, row in types.items():
        parent = row.get("super_struct_ref")
        super_refs[ref] = address(parent, f"SuperStruct {address_text(ref)}", allow_null=True)
        if super_refs[ref] is not None:
            require(super_refs[ref] in types, f"Dangling SuperStruct at {address_text(ref)}")

    def lineage(owner_ref):
        require(owner_ref in types, f"FField Owner is not an exported sdk_type: {address_text(owner_ref)}")
        result = []
        seen = set()
        current = owner_ref
        while current is not None:
            require(current not in seen, f"SuperStruct cycle from {address_text(owner_ref)}")
            seen.add(current)
            result.append(current)
            current = super_refs[current]
        return result

    lineages = {ref: lineage(ref) for ref in types}
    return types, fields, chains, lineages


def expected_slots(field_class):
    return set(LINK_SLOTS) | set(REGISTRY_SLOTS.get(field_class, ())) | set(NESTED_SLOTS.get(field_class, ()))


def candidate_map(field_row):
    metadata = field_row.get("source_metadata")
    require(isinstance(metadata, dict), "sdk_field source_metadata missing")
    items = metadata.get("candidate_pointer_targets")
    require(isinstance(items, list), f"candidate_pointer_targets missing at {field_row.get('address')}")
    result = {}
    for item in items:
        require(isinstance(item, dict), "Malformed candidate pointer item")
        offset = offset_value(item.get("offset"), "candidate pointer offset")
        require(offset not in result, f"Duplicate candidate pointer offset {item.get('offset')}")
        result[offset] = item
    return metadata, result


def functional_graph_cycles(edges):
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


def target_kind_for_registry_class(object_class):
    if object_class in {"Class", "WidgetBlueprintGeneratedClass", "BlueprintGeneratedClass"}:
        return "UCLASS"
    if object_class in {"ScriptStruct", "UserDefinedStruct"}:
        return "USCRIPTSTRUCT"
    if object_class in {"Enum", "UserDefinedEnum"}:
        return "UENUM"
    if object_class in {"Function", "DelegateFunction", "SparseDelegateFunction"}:
        return "UFUNCTION"
    return "UOBJECT"


def build_reference_model(types, fields, lineages):
    refs = []
    null_counts = collections.Counter()
    relation_counts = collections.Counter()
    class_slot_counts = collections.Counter()
    link_edges = {offset: {} for offset in LINK_SLOTS}
    target_export_counts = collections.Counter()

    for field_ref, field_row in sorted(fields.items()):
        metadata, candidates = candidate_map(field_row)
        field_name = metadata.get("name")
        field_class = metadata.get("field_class")
        owner_ref = address(field_row.get("owner_type_ref"), f"Owner ref for {address_text(field_ref)}")
        require(owner_ref in types, f"Unknown FField Owner type {address_text(owner_ref)}")
        owner_name = types[owner_ref].get("name")
        required = expected_slots(field_class)
        missing = required - set(candidates)
        require(not missing, f"Missing candidate slots for {field_name!r} ({field_class}): {sorted(missing)!r}")
        unexpected_roles = set()

        for offset in sorted(required):
            item = candidates[offset]
            pointer = pointer_or_null(item.get("pointer"), f"candidate pointer {address_text(field_ref)} +0x{offset:X}")
            roles = item.get("roles")
            require(isinstance(roles, list), "Candidate pointer roles is not a list")
            raw_status = item.get("target_status")
            class_slot_counts[(field_class, offset)] += 1

            if offset in LINK_SLOTS:
                require("FPROPERTY_LINK_CANDIDATE" in roles,
                        f"FProperty link role missing at {address_text(field_ref)} +0x{offset:X}")
                if pointer is None:
                    require(raw_status == "NULL", "Null property link has non-NULL status")
                    null_counts[("PROPERTY_LINK_CANDIDATE", offset)] += 1
                    continue
                require(raw_status == "KNOWN_FFIELD",
                        f"CP32 link target is not a known FField: {address_text(field_ref)} +0x{offset:X} -> {raw_status}")
                target = item.get("target")
                require(isinstance(target, dict), "Known FField link lacks target metadata")
                target_ref = address(target.get("address"), "FField link target")
                require(target_ref == pointer, "FField link target address mismatch")
                require(target_ref in fields, f"Link target not in canonical fields: {address_text(target_ref)}")
                target_row = fields[target_ref]
                target_meta = target_row.get("source_metadata") or {}
                require(target.get("name") == target_meta.get("name"), "Link target name disagrees with sdk_field row")
                require(target.get("field_class") == target_meta.get("field_class"), "Link target class disagrees with sdk_field row")
                target_owner = address(target.get("owner"), "FField link target Owner")
                actual_target_owner = address(target_row.get("owner_type_ref"), "FField row Owner")
                require(target_owner == actual_target_owner, "Link target Owner metadata mismatch")
                owner_lineage = lineages[owner_ref]
                require(target_owner in owner_lineage,
                        f"Link target owner is not source owner/SuperStruct ancestor: {field_name!r} +0x{offset:X} -> {address_text(target_owner)}")
                relation = "SAME_OWNER" if target_owner == owner_ref else "SUPERSTRUCT_ANCESTOR"
                distance = owner_lineage.index(target_owner)
                link_edges[offset][field_ref] = target_ref
                ref = {
                    "record_type": "sdk_property_ref",
                    "source_field_ref": address_text(field_ref),
                    "source_field_name": field_name,
                    "source_field_class": field_class,
                    "source_owner_type_ref": address_text(owner_ref),
                    "source_owner_type_name": owner_name,
                    "slot_offset": f"+0x{offset:X}",
                    "relation_kind": "PROPERTY_LINK_CANDIDATE",
                    "semantic_member_name": None,
                    "target_address": address_text(target_ref),
                    "target_kind": "FFIELD",
                    "target_name": target.get("name"),
                    "target_class": target.get("field_class"),
                    "target_owner_ref": address_text(target_owner),
                    "target_owner_relation": relation,
                    "target_owner_ancestor_distance": distance,
                    "target_export_status": "CANONICAL_SDK_FIELD",
                    "validation_status": "TARGET_IDENTITY_AND_OWNER_LINEAGE_VERIFIED",
                    "raw_target_status": raw_status,
                    "evidence_basis": EVIDENCE["PROPERTY_LINK_CANDIDATE"],
                }
                refs.append(ref)
                relation_counts["PROPERTY_LINK_CANDIDATE"] += 1
                target_export_counts["CANONICAL_SDK_FIELD"] += 1
                continue

            if offset in REGISTRY_SLOTS.get(field_class, ()):
                require("REGISTRY_TYPE_REFERENCE_CANDIDATE" in roles,
                        f"Registry role missing at {address_text(field_ref)} +0x{offset:X}")
                if pointer is None:
                    require(raw_status == "NULL", "Null registry reference has non-NULL status")
                    null_counts[("REGISTRY_TYPE_REFERENCE", field_class, offset)] += 1
                    continue
                require(raw_status == "UOBJECT_REGISTRY_MATCH",
                        f"Registry target not resolved in CP32 UObject metadata: {field_name!r} +0x{offset:X} status={raw_status!r}")
                target = item.get("target")
                require(isinstance(target, dict), "Registry target lacks UObject stub")
                target_ref = address(target.get("address"), "Registry target address")
                require(target_ref == pointer, "Registry target address mismatch")
                target_class = target.get("object_class")
                allowed = REGISTRY_TARGET_CLASSES[(field_class, offset)]
                require(target_class in allowed,
                        f"Unexpected registry target class {target_class!r} for {field_class} +0x{offset:X}")
                target_name = target.get("name")
                require(isinstance(target_name, str) and target_name, "Registry target name missing")
                target_sdk_row = types.get(target_ref)
                target_export_status = "REFLECTION_TYPE_EXPORTED" if target_sdk_row else "UOBJECT_REGISTRY_STUB_ONLY"
                ref = {
                    "record_type": "sdk_property_ref",
                    "source_field_ref": address_text(field_ref),
                    "source_field_name": field_name,
                    "source_field_class": field_class,
                    "source_owner_type_ref": address_text(owner_ref),
                    "source_owner_type_name": owner_name,
                    "slot_offset": f"+0x{offset:X}",
                    "relation_kind": "REGISTRY_TYPE_REFERENCE",
                    "semantic_member_name": None,
                    "target_address": address_text(target_ref),
                    "target_kind": target_kind_for_registry_class(target_class),
                    "target_name": target_name,
                    "target_class": target_class,
                    "target_owner_ref": None,
                    "target_owner_relation": None,
                    "target_owner_ancestor_distance": None,
                    "target_export_status": target_export_status,
                    "validation_status": "UOBJECT_REGISTRY_TARGET_VERIFIED",
                    "raw_target_status": raw_status,
                    "evidence_basis": EVIDENCE["REGISTRY_TYPE_REFERENCE"],
                }
                refs.append(ref)
                relation_counts["REGISTRY_TYPE_REFERENCE"] += 1
                target_export_counts[target_export_status] += 1
                continue

            if offset in NESTED_SLOTS.get(field_class, ()):
                require("NESTED_FFIELD_REFERENCE_CANDIDATE" in roles,
                        f"Nested FField role missing at {address_text(field_ref)} +0x{offset:X}")
                if pointer is None:
                    require(raw_status == "NULL", "Null nested reference has non-NULL status")
                    null_counts[("NESTED_FFIELD_CHILD", field_class, offset)] += 1
                    continue
                require(raw_status in {"FILE_BACKED", "KNOWN_FFIELD"},
                        f"Nested FField target not file-backed: {field_name!r} +0x{offset:X} status={raw_status!r}")
                if raw_status == "KNOWN_FFIELD":
                    fail("Nested target unexpectedly overlaps the canonical ChildProperties set; CP19 full-population classification must be reviewed")
                ref = {
                    "record_type": "sdk_property_ref",
                    "source_field_ref": address_text(field_ref),
                    "source_field_name": field_name,
                    "source_field_class": field_class,
                    "source_owner_type_ref": address_text(owner_ref),
                    "source_owner_type_name": owner_name,
                    "slot_offset": f"+0x{offset:X}",
                    "relation_kind": "NESTED_FFIELD_CHILD",
                    "semantic_member_name": None,
                    "target_address": address_text(pointer),
                    "target_kind": "FFIELD",
                    "target_name": None,
                    "target_class": None,
                    "target_owner_ref": address_text(field_ref),
                    "target_owner_relation": "PARENT_FFIELD_OWNER_TAG0_VALIDATED_BY_CP19",
                    "target_owner_ancestor_distance": None,
                    "target_export_status": "NESTED_FFIELD_IDENTITY_NOT_IN_CP32",
                    "validation_status": "NESTED_FFIELD_AND_OWNER_RELATION_VALIDATED_BY_CP19",
                    "raw_target_status": raw_status,
                    "evidence_basis": EVIDENCE["NESTED_FFIELD_CHILD"],
                }
                refs.append(ref)
                relation_counts["NESTED_FFIELD_CHILD"] += 1
                target_export_counts["NESTED_FFIELD_IDENTITY_NOT_IN_CP32"] += 1
                continue

        # The source candidate list may include only the semantic slots above.
        for item in candidates.values():
            if any(role not in {
                "FPROPERTY_LINK_CANDIDATE",
                "REGISTRY_TYPE_REFERENCE_CANDIDATE",
                "NESTED_FFIELD_REFERENCE_CANDIDATE",
            } for role in item.get("roles", [])):
                unexpected_roles.add(tuple(item.get("roles", [])))
        require(not unexpected_roles, f"Unknown candidate-pointer roles: {unexpected_roles!r}")

    for offset, expected in EXPECTED_LINK_COUNTS.items():
        actual_nonnull = sum(1 for row in refs if row["relation_kind"] == "PROPERTY_LINK_CANDIDATE"
                             and offset_value(row["slot_offset"], "link offset") == offset)
        actual_null = null_counts[("PROPERTY_LINK_CANDIDATE", offset)]
        require((actual_nonnull, actual_null) == expected,
                f"CP19 link population mismatch at +0x{offset:X}: {(actual_nonnull, actual_null)!r} != {expected!r}")
        require(functional_graph_cycles(link_edges[offset]) == 0,
                f"Property link graph at +0x{offset:X} contains a cycle")

    for key, expected_nonnull in EXPECTED_NESTED_COUNTS.items():
        actual_nonnull = sum(1 for row in refs if row["relation_kind"] == "NESTED_FFIELD_CHILD"
                             and row["source_field_class"] == key[0]
                             and offset_value(row["slot_offset"], "nested offset") == key[1])
        actual_null = null_counts[("NESTED_FFIELD_CHILD", key[0], key[1])]
        require((actual_nonnull, actual_null) == (expected_nonnull, 0),
                f"CP19 nested FField population mismatch for {key!r}: {(actual_nonnull, actual_null)!r}")

    for key, expected in EXPECTED_REGISTRY_COUNTS.items():
        actual_nonnull = sum(1 for row in refs if row["relation_kind"] == "REGISTRY_TYPE_REFERENCE"
                             and row["source_field_class"] == key[0]
                             and offset_value(row["slot_offset"], "registry offset") == key[1])
        actual_null = null_counts[("REGISTRY_TYPE_REFERENCE", key[0], key[1])]
        require((actual_nonnull, actual_null) == expected,
                f"CP19 registry population mismatch for {key!r}: {(actual_nonnull, actual_null)!r} != {expected!r}")

    refs.sort(key=lambda row: (
        address(row["source_field_ref"], "sort source"),
        offset_value(row["slot_offset"], "sort slot"),
    ))
    ids = set()
    for row in refs:
        key = (row["source_field_ref"], row["slot_offset"])
        require(key not in ids, f"Duplicate property-reference row {key!r}")
        ids.add(key)
    return refs, null_counts, relation_counts, target_export_counts, link_edges


def field_scalar_candidates(metadata):
    values = metadata.get("candidate_scalar_values") or {}
    return {
        "element_size_candidate": values.get("+0x30_u32"),
        "value_34_raw": values.get("+0x34_u32"),
        "flags_38_raw_candidate": values.get("+0x38_u64"),
        "value_40_raw": values.get("+0x40_u32"),
        "offset_internal_candidate": values.get("+0x44_i32"),
    }


def create_database(path, types, fields, refs):
    require(not path.exists(), f"Refusing to overwrite database: {path}")
    temporary = Path(str(path) + ".partial")
    require(not temporary.exists(), f"Refusing to overwrite partial database: {temporary}")
    connection = sqlite3.connect(temporary)
    try:
        connection.execute("PRAGMA journal_mode=DELETE")
        connection.execute("PRAGMA synchronous=FULL")
        connection.executescript("""
            CREATE TABLE sdk_manifest (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                schema_version TEXT NOT NULL,
                source_sdk_sha256 TEXT NOT NULL,
                source_sdk_bytes INTEGER NOT NULL,
                property_reference_count INTEGER NOT NULL
            );
            CREATE TABLE sdk_type (
                address TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                object_class TEXT NOT NULL,
                source_category TEXT NOT NULL,
                super_struct_ref TEXT,
                properties_size_candidate INTEGER,
                source_metadata_json TEXT NOT NULL
            ) WITHOUT ROWID;
            CREATE TABLE sdk_field (
                address TEXT PRIMARY KEY,
                field_name TEXT,
                field_class TEXT,
                owner_type_ref TEXT NOT NULL,
                next_field_ref TEXT,
                element_size_candidate INTEGER,
                value_34_raw INTEGER,
                flags_38_raw_candidate TEXT,
                value_40_raw INTEGER,
                offset_internal_candidate INTEGER,
                source_metadata_json TEXT NOT NULL
            ) WITHOUT ROWID;
            CREATE TABLE sdk_property_ref (
                id INTEGER PRIMARY KEY,
                source_field_ref TEXT NOT NULL,
                source_field_name TEXT,
                source_field_class TEXT NOT NULL,
                source_owner_type_ref TEXT NOT NULL,
                source_owner_type_name TEXT,
                slot_offset TEXT NOT NULL,
                relation_kind TEXT NOT NULL,
                target_address TEXT NOT NULL,
                target_kind TEXT NOT NULL,
                target_name TEXT,
                target_class TEXT,
                target_owner_ref TEXT,
                target_owner_relation TEXT,
                target_owner_ancestor_distance INTEGER,
                target_export_status TEXT NOT NULL,
                validation_status TEXT NOT NULL,
                raw_target_status TEXT NOT NULL,
                evidence_basis_json TEXT NOT NULL
            );
        """)
        connection.execute("INSERT INTO sdk_manifest VALUES(1,?,?,?,?)", (
            SCHEMA_VERSION, EXPECTED_INPUT_SHA256, EXPECTED_INPUT_BYTES, len(refs)
        ))
        type_rows = []
        for ref, row in sorted(types.items()):
            metadata = row.get("source_metadata") or {}
            type_rows.append((
                address_text(ref), row.get("name"), row.get("object_class"),
                row.get("source_category"), row.get("super_struct_ref"),
                metadata.get("owner_dword_0x58_candidate") if row.get("source_category") in {"UCLASS", "USCRIPTSTRUCT"} else None,
                json_text(metadata),
            ))
        connection.executemany("INSERT INTO sdk_type VALUES(?,?,?,?,?,?,?)", type_rows)

        field_rows = []
        for ref, row in sorted(fields.items()):
            metadata = row.get("source_metadata") or {}
            scalar = field_scalar_candidates(metadata)
            field_rows.append((
                address_text(ref), metadata.get("name"), metadata.get("field_class"),
                row.get("owner_type_ref"), row.get("next_field_ref"),
                scalar["element_size_candidate"], scalar["value_34_raw"],
                scalar["flags_38_raw_candidate"], scalar["value_40_raw"],
                scalar["offset_internal_candidate"], json_text(metadata),
            ))
        connection.executemany("INSERT INTO sdk_field VALUES(?,?,?,?,?,?,?,?,?,?,?)", field_rows)

        ref_rows = []
        for row in refs:
            ref_rows.append((
                row["source_field_ref"], row["source_field_name"], row["source_field_class"],
                row["source_owner_type_ref"], row["source_owner_type_name"],
                row["slot_offset"], row["relation_kind"], row["target_address"],
                row["target_kind"], row["target_name"], row["target_class"],
                row["target_owner_ref"], row["target_owner_relation"],
                row["target_owner_ancestor_distance"], row["target_export_status"],
                row["validation_status"], row["raw_target_status"],
                json_text(row["evidence_basis"]),
            ))
        connection.executemany("""
            INSERT INTO sdk_property_ref(
                source_field_ref,source_field_name,source_field_class,
                source_owner_type_ref,source_owner_type_name,slot_offset,relation_kind,
                target_address,target_kind,target_name,target_class,target_owner_ref,
                target_owner_relation,target_owner_ancestor_distance,target_export_status,
                validation_status,raw_target_status,evidence_basis_json
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, ref_rows)
        connection.executescript("""
            CREATE INDEX idx_property_ref_source ON sdk_property_ref(source_field_ref,slot_offset);
            CREATE INDEX idx_property_ref_target ON sdk_property_ref(target_address);
            CREATE INDEX idx_property_ref_owner ON sdk_property_ref(source_owner_type_ref,relation_kind);
            CREATE INDEX idx_property_ref_kind ON sdk_property_ref(relation_kind,source_field_class,slot_offset);
            CREATE INDEX idx_sdk_field_name ON sdk_field(field_name COLLATE NOCASE);
            CREATE INDEX idx_sdk_type_name ON sdk_type(name COLLATE NOCASE);
        """)
        connection.commit()
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        require(integrity == "ok", f"SQLite integrity_check failed: {integrity}")
        counts = {
            "sdk_type": connection.execute("SELECT COUNT(*) FROM sdk_type").fetchone()[0],
            "sdk_field": connection.execute("SELECT COUNT(*) FROM sdk_field").fetchone()[0],
            "sdk_property_ref": connection.execute("SELECT COUNT(*) FROM sdk_property_ref").fetchone()[0],
        }
        require(counts == {
            "sdk_type": EXPECTED_BASE_COUNTS["sdk_type"],
            "sdk_field": EXPECTED_BASE_COUNTS["sdk_field"],
            "sdk_property_ref": len(refs),
        }, f"SQLite row counts mismatch: {counts!r}")
    finally:
        connection.close()
    temporary.replace(path)


def write_reference_jsonl(path, refs, null_counts, relation_counts):
    require(not path.exists(), f"Refusing to overwrite reference export: {path}")
    temporary = Path(str(path) + ".partial")
    require(not temporary.exists(), f"Refusing to overwrite partial export: {temporary}")
    manifest = {
        "record_type": "sdk_property_ref_manifest",
        "schema_version": SCHEMA_VERSION,
        "source_sdk_schema_version": "silver-palace-core-sdk/1",
        "source_sdk_bytes": EXPECTED_INPUT_BYTES,
        "source_sdk_sha256": EXPECTED_INPUT_SHA256,
        "source_sdk_record_counts": EXPECTED_BASE_COUNTS,
        "record_counts": {
            "sdk_property_ref": len(refs),
            "total": len(refs) + 1,
        },
        "non_null_relation_counts": dict(sorted(relation_counts.items())),
        "null_pointer_counts": {
            "|".join(str(part) for part in key): value
            for key, value in sorted(null_counts.items(), key=lambda item: str(item[0]))
        },
        "semantic_limit": "Pointer relations are typed only to the level supported by CP19-CP22 evidence. No generic Unreal member names or CPF bit names are assigned.",
        "fproperty_layout_validated": False,
    }
    with temporary.open("wb") as raw:
        with gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=6, mtime=0) as zipped:
            zipped.write((json_text(manifest) + "\n").encode("utf-8"))
            for row in refs:
                zipped.write((json_text(row) + "\n").encode("utf-8"))
    temporary.replace(path)


def check_database(path):
    require(path.is_file(), f"Database not found: {path}")
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        require(integrity == "ok", f"SQLite integrity_check failed: {integrity}")
        manifest = connection.execute("SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count FROM sdk_manifest WHERE singleton=1").fetchone()
        require(manifest is not None and manifest[0] == SCHEMA_VERSION, "Database manifest missing or incompatible")
        require(manifest[1] == EXPECTED_INPUT_SHA256 and manifest[2] == EXPECTED_INPUT_BYTES,
                "Database source identity mismatch")
        counts = {
            "sdk_type": connection.execute("SELECT COUNT(*) FROM sdk_type").fetchone()[0],
            "sdk_field": connection.execute("SELECT COUNT(*) FROM sdk_field").fetchone()[0],
            "sdk_property_ref": connection.execute("SELECT COUNT(*) FROM sdk_property_ref").fetchone()[0],
        }
        require(counts["sdk_type"] == EXPECTED_BASE_COUNTS["sdk_type"], "Database sdk_type count mismatch")
        require(counts["sdk_field"] == EXPECTED_BASE_COUNTS["sdk_field"], "Database sdk_field count mismatch")
        require(counts["sdk_property_ref"] == manifest[3], "Database property reference count mismatch")
        plan = connection.execute(
            "EXPLAIN QUERY PLAN SELECT * FROM sdk_property_ref WHERE source_field_ref=?",
            ("0x1",),
        ).fetchall()
        require(any("idx_property_ref_source" in str(row) for row in plan),
                "Property-reference source lookup is not using the expected index")
        return integrity, counts, manifest, plan
    finally:
        connection.close()


def write_report(path, report):
    require(not path.exists(), f"Refusing to overwrite report: {path}")
    path.write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    print(f"REPORT_PATH={path}")
    print(f"REPORT_BYTES={path.stat().st_size}")
    print(f"REPORT_SHA256={sha256_file(path)}")


def run_build(args):
    input_path = Path(args.input)
    output_gzip = Path(args.output_gzip)
    output_db = Path(args.output_db)
    now = datetime.now().astimezone()
    tag = now.strftime("%Y%m%d_%H%M%S")
    report_path = Path(args.report) if args.report else Path(f"/tmp/SilverPalace_SDK_Property_Reference_Enrichment_CP37_{tag}.txt")
    for path in (output_gzip, output_db, report_path):
        require(not path.exists(), f"Refusing to overwrite existing output: {path}")

    input_bytes, input_sha, rows = load_sdk(input_path)
    types, fields, chains, lineages = build_indexes(rows)
    refs, null_counts, relation_counts, target_export_counts, link_edges = build_reference_model(
        types, fields, lineages
    )
    write_reference_jsonl(output_gzip, refs, null_counts, relation_counts)
    create_database(output_db, types, fields, refs)
    integrity, db_counts, db_manifest, plan = check_database(output_db)

    output_sha = sha256_file(output_gzip)
    output_bytes = output_gzip.stat().st_size
    report = [
        "SILVER PALACE CORE SDK PROPERTY-REFERENCE ENRICHMENT — CP37",
        "===========================================================",
        "Reads only the pinned CP32 canonical SDK gzip. It does not open the core dump or IDA.",
        f"INPUT_PATH={input_path}",
        f"INPUT_BYTES={input_bytes}",
        f"INPUT_SHA256={input_sha}",
        f"BASE_RECORD_COUNTS={EXPECTED_BASE_COUNTS!r}",
        f"SDK_TYPE_INDEX={len(types)}",
        f"SDK_FIELD_INDEX={len(fields)}",
        f"SDK_CHAIN_INDEX={len(chains)}",
        "",
        "NORMALIZED PROPERTY REFERENCES",
        f"REFERENCE_RECORDS={len(refs)}",
        f"RELATION_COUNTS={dict(sorted(relation_counts.items()))!r}",
        f"TARGET_EXPORT_COUNTS={dict(sorted(target_export_counts.items()))!r}",
        f"NULL_POINTER_COUNTS={dict(sorted(null_counts.items(), key=lambda item: str(item[0])))!r}",
        f"LINK_GRAPH_NODES_BY_SLOT={ {f'+0x{offset:X}': len(edges) for offset, edges in link_edges.items()}!r}",
        "LINK_GRAPH_CYCLES_BY_SLOT={'+0x48': 0, '+0x50': 0, '+0x58': 0, '+0x60': 0}",
        "LINK_OWNER_LINEAGE_VALIDATION=PASS",
        "REGISTRY_TARGET_CLASS_VALIDATION=PASS",
        "NESTED_FFIELD_TARGET_POPULATION=CP19_FULL_POPULATION_VALIDATED",
        "NESTED_FFIELD_TARGET_IDENTITY=NOT_EXPORTED_IN_CP32; NAMES_AND_CLASSES_REMAIN_NULL",
        "",
        "OUTPUT DATASET",
        f"REFERENCE_EXPORT_PATH={output_gzip}",
        f"REFERENCE_EXPORT_BYTES={output_bytes}",
        f"REFERENCE_EXPORT_SHA256={output_sha}",
        f"REFERENCE_EXPORT_RECORDS={len(refs) + 1}",
        "",
        "READ-ONLY SQLITE INDEX",
        f"DATABASE_PATH={output_db}",
        f"DATABASE_BYTES={output_db.stat().st_size}",
        f"DATABASE_SHA256={sha256_file(output_db)}",
        f"DATABASE_INTEGRITY={integrity}",
        f"DATABASE_COUNTS={db_counts!r}",
        f"DATABASE_SOURCE_LOOKUP_PLAN={plan!r}",
        "",
        "LAYOUT CANDIDATES RETAINED, NOT PROMOTED",
        "FField +0x30 remains an ElementSize candidate; +0x44 remains an Offset_Internal candidate.",
        "FField +0x38 remains an uninterpreted raw 64-bit candidate; no CPF bits are named.",
        "Owner +0x58 remains a PropertiesSize candidate with the PropertyCollector exception.",
        "No additional FField member names or standard Unreal PropertyLink member names are assigned.",
        "",
        "SAFETY / SCOPE",
        "CORE_READ=NO",
        "NEW_CORE_CAPTURE=NO",
        "PROCESS_ATTACHED=NO",
        "LIVE_MEMORY_READ=NO",
        "GAME_MEMORY_WRITTEN=NO",
        "IDA_READ=NO",
        "IDA_CHANGED=NO",
        "CP32_SOURCE_MODIFIED=NO",
        "FPropertyLayoutValidated=NO",
        "AUDIT_STATUS=COMPLETE",
        "PROBE_EXIT_STATUS=0",
    ]
    write_report(report_path, report)
    print(f"REFERENCE_EXPORT_PATH={output_gzip}")
    print(f"DATABASE_PATH={output_db}")
    print("PROBE_EXIT_STATUS=0")


def connect_readonly(path):
    require(path.is_file(), f"Database not found: {path}")
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    connection.execute("PRAGMA query_only=ON")
    return connection


def shell_database(path):
    connection = connect_readonly(path)
    try:
        check_database(path)
        print("Silver Palace SDK Property Navigator CP37 (read-only)")
        print("Type help for commands.")
        while True:
            try:
                line = input("sdk-ref> ")
            except EOFError:
                break
            try:
                parts = __import__("shlex").split(line)
                if not parts:
                    continue
                command = parts[0].lower()
                if command in {"quit", "exit"}:
                    break
                if command in {"help", "?"}:
                    print("stats | refs <field-address-or-exact-name> [limit] | incoming <target-address> [limit]")
                    print("owner-refs <type-address-or-exact-name> [limit] | field <field-address> | quit")
                    continue
                if command == "stats":
                    for table in ("sdk_type", "sdk_field", "sdk_property_ref"):
                        print(f"{table}={connection.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]}")
                    for row in connection.execute("SELECT relation_kind,COUNT(*) FROM sdk_property_ref GROUP BY relation_kind ORDER BY relation_kind"):
                        print(f"{row[0]}={row[1]}")
                    continue
                if command in {"refs", "incoming", "owner-refs", "field"}:
                    if len(parts) < 2:
                        print("Argument required.")
                        continue
                    limit = 100
                    if command != "field" and len(parts) >= 3:
                        try:
                            limit = max(1, min(500, int(parts[2], 10)))
                        except ValueError:
                            print("Limit must be an integer.")
                            continue
                    selector = parts[1]
                    if command == "field":
                        try:
                            ref = address(selector, "field address")
                        except RuntimeError:
                            rows = connection.execute(
                                "SELECT address,field_name,field_class,owner_type_ref,element_size_candidate,flags_38_raw_candidate,offset_internal_candidate "
                                "FROM sdk_field WHERE field_name=? COLLATE NOCASE ORDER BY address LIMIT 20",
                                (selector,),
                            ).fetchall()
                            for row in rows:
                                print(row)
                            if not rows:
                                print("No exact field match.")
                            continue
                        row = connection.execute(
                            "SELECT address,field_name,field_class,owner_type_ref,next_field_ref,element_size_candidate,value_34_raw,flags_38_raw_candidate,value_40_raw,offset_internal_candidate "
                            "FROM sdk_field WHERE address=?",
                            (address_text(ref),),
                        ).fetchone()
                        print(row if row else "Field not found.")
                        continue
                    if command == "refs":
                        try:
                            ref = address(selector, "source field address")
                            rows = connection.execute(
                                "SELECT slot_offset,relation_kind,target_address,target_kind,target_name,target_class,target_owner_ref,target_owner_relation,target_export_status,validation_status "
                                "FROM sdk_property_ref WHERE source_field_ref=? ORDER BY slot_offset LIMIT ?",
                                (address_text(ref), limit),
                            ).fetchall()
                        except RuntimeError:
                            matches = connection.execute(
                                "SELECT address FROM sdk_field WHERE field_name=? COLLATE NOCASE ORDER BY address LIMIT 20",
                                (selector,),
                            ).fetchall()
                            if len(matches) != 1:
                                print(f"Exact field-name matches={len(matches)}; use an address.")
                                for match in matches:
                                    print(match[0])
                                continue
                            rows = connection.execute(
                                "SELECT slot_offset,relation_kind,target_address,target_kind,target_name,target_class,target_owner_ref,target_owner_relation,target_export_status,validation_status "
                                "FROM sdk_property_ref WHERE source_field_ref=? ORDER BY slot_offset LIMIT ?",
                                (matches[0][0], limit),
                            ).fetchall()
                        for row in rows:
                            print(row)
                        if not rows:
                            print("No non-null references.")
                        continue
                    if command == "incoming":
                        ref = address(selector, "target address")
                        rows = connection.execute(
                            "SELECT source_field_ref,source_field_name,source_field_class,slot_offset,relation_kind,source_owner_type_name "
                            "FROM sdk_property_ref WHERE target_address=? ORDER BY relation_kind,source_field_ref LIMIT ?",
                            (address_text(ref), limit),
                        ).fetchall()
                        for row in rows:
                            print(row)
                        print(f"MATCHES_SHOWN={len(rows)}")
                        continue
                    if command == "owner-refs":
                        try:
                            ref = address(selector, "owner type address")
                            owner = address_text(ref)
                        except RuntimeError:
                            matches = connection.execute(
                                "SELECT address FROM sdk_type WHERE name=? COLLATE NOCASE ORDER BY address LIMIT 20",
                                (selector,),
                            ).fetchall()
                            if len(matches) != 1:
                                print(f"Exact owner-name matches={len(matches)}; use an address.")
                                for match in matches:
                                    print(match[0])
                                continue
                            owner = matches[0][0]
                        rows = connection.execute(
                            "SELECT source_field_ref,source_field_name,source_field_class,slot_offset,relation_kind,target_address,target_name,target_class,target_export_status "
                            "FROM sdk_property_ref WHERE source_owner_type_ref=? ORDER BY source_field_ref,slot_offset LIMIT ?",
                            (owner, limit),
                        ).fetchall()
                        for row in rows:
                            print(row)
                        print(f"MATCHES_SHOWN={len(rows)}")
                        continue
                print("Unknown command. Type help.")
            except Exception as error:
                print(f"COMMAND_ERROR={type(error).__name__}: {error}")
    finally:
        connection.close()


def self_test():
    require(address("0x10", "test") == 16, "Address parser failed")
    require(address(None, "nullable", allow_null=True) is None, "Nullable address parser failed")
    require(pointer_or_null("0x0", "zero pointer") is None, "Zero pointer sentinel failed")
    require(pointer_or_null("0x10", "nonzero pointer") == 16, "Nonzero pointer parser failed")
    require(offset_value("+0x48", "test") == 0x48, "Offset parser failed")
    require(functional_graph_cycles({1: 2, 2: 3, 3: 1}) == 1, "Cycle detector failed")
    require(functional_graph_cycles({1: 2, 2: 3}) == 0, "Acyclic graph rejected")
    require(target_kind_for_registry_class("ScriptStruct") == "USCRIPTSTRUCT", "Registry type mapping failed")
    require(target_kind_for_registry_class("DelegateFunction") == "UFUNCTION", "Function mapping failed")
    require(("InterfaceProperty", 0x70) in REGISTRY_TARGET_CLASSES, "InterfaceProperty registry slot missing")
    require(("MapProperty", 0x70) not in REGISTRY_TARGET_CLASSES, "Nested Map slot misclassified as registry")
    print("CP37_SELF_TEST=PASS")
    print("CP37_SELF_TEST_CASES=11")
    print("CP37_SELF_TEST_NEGATIVE_CASES=0")


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        self_test()
        return
    parser = argparse.ArgumentParser(description="Offline CP32 property-reference enrichment")
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build")
    build.add_argument("--input", default=str(DEFAULT_INPUT))
    build.add_argument("--output-gzip", default="/tmp/SilverPalace_SDK_Property_References_CP37.jsonl.gz")
    build.add_argument("--output-db", default=str(Path.home() / "SilverPalace_SDK_Property_Navigator_CP37.sqlite"))
    build.add_argument("--report", default=None)
    check = sub.add_parser("check")
    check.add_argument("database")
    shell = sub.add_parser("shell")
    shell.add_argument("database")
    args = parser.parse_args()
    if args.command == "build":
        run_build(args)
    elif args.command == "check":
        integrity, counts, manifest, plan = check_database(Path(args.database))
        print(f"DATABASE_INTEGRITY={integrity}")
        print(f"DATABASE_COUNTS={counts!r}")
        print(f"DATABASE_MANIFEST={manifest!r}")
        print(f"PROPERTY_REFERENCE_SOURCE_LOOKUP_PLAN={plan!r}")
        print("DATABASE_CHECK=PASS")
    elif args.command == "shell":
        shell_database(Path(args.database))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"CP37_ERROR={type(error).__name__}: {error}", file=sys.stderr)
        raise
