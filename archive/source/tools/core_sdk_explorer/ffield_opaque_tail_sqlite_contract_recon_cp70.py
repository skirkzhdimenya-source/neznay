#!/usr/bin/env python3
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
from urllib.parse import quote

CP37_DEFAULT = pathlib.Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"
CP38_DEFAULT = pathlib.Path.home() / "SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite"
RESIDUAL_CLASSES = {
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
EXPECTED_COUNTS = {
    "CP37": {
        "sdk_type": 40639,
        "sdk_field": 132274,
        "sdk_property_ref": 234149,
    },
    "CP38": {
        "sdk_nested_ffield": 10784,
        "sdk_nested_ffield_relation": 10784,
    },
}
EXPECTED_CP37_MANIFEST = {
    "schema_version": "silver-palace-core-sdk-property-refs/1",
    "source_sdk_sha256": "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478",
    "source_sdk_bytes": 15191073,
    "property_reference_count": 234149,
}
EXPECTED_CP38_MANIFEST = {
    "schema_version": "silver-palace-core-sdk-nested-ffield/1",
    "cp32_sha256": "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478",
    "cp37_sha256": "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673",
    "nested_field_count": 10784,
    "nested_relation_count": 10784,
}
MAX_EXAMPLES = 3
EXPECTED_NESTED_RELATIONS = {
    ("ArrayProperty", "+0x78"): 7033,
    ("MapProperty", "+0x70"): 1690,
    ("MapProperty", "+0x78"): 1690,
    ("SetProperty", "+0x70"): 336,
    ("OptionalProperty", "+0x70"): 35,
}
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


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def json_object(raw, label):
    value = json.loads(raw, object_pairs_hook=unique_object)
    require(isinstance(value, dict), f"{label}: expected JSON object")
    return value


def value_type(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def json_types(value):
    if isinstance(value, dict):
        return {key: value_type(item) for key, item in sorted(value.items())}
    return value_type(value)


def parse_address_state(value):
    if isinstance(value, bool):
        return "INVALID_BOOLEAN", None
    if value is None or value == 0 or value == "0x0":
        return "NULL_AS_CONSUMER", None
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str):
        raw = value.strip()
        if not raw:
            return "INVALID_EMPTY_STRING", None
        try:
            parsed = int(raw, 16) if raw.lower().startswith("0x") else int(raw, 10)
        except ValueError:
            return "INVALID_NUMERIC_STRING", None
    else:
        return "INVALID_TYPE_" + value_type(value).upper(), None
    if not 0 < parsed <= 0xFFFFFFFFFFFFFFFF:
        return "INVALID_UINT64_RANGE", parsed
    return "VALID_UINT64", parsed


def hash_file(path):
    digest = hashlib.sha256()
    with pathlib.Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def open_readonly(path, label):
    path = pathlib.Path(path).expanduser()
    require(path.is_file(), f"{label} SQLite file missing: {path}")
    uri = f"file:{quote(str(path.resolve()), safe='/')}?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1,
            f"{label}: SQLite query_only is not enabled")
    return path, db


def emit(lines, value=""):
    lines.append(str(value))


def schema_inventory(lines, db, label):
    emit(lines, f"--- {label} SQLITE MASTER ---")
    objects = list(db.execute(
        "SELECT type,name,tbl_name,sql FROM sqlite_master "
        "WHERE type IN ('table','index','view','trigger') ORDER BY type,name"
    ))
    for row in objects:
        emit(lines, f"SQLITE_MASTER type={row['type']} name={row['name']} "
                    f"table={row['tbl_name']} sql={row['sql']!r}")
    tables = [row["name"] for row in objects if row["type"] == "table"]
    for table in tables:
        safe = table.replace('"', '""')
        emit(lines, f"TABLE {table}")
        for row in db.execute(f'PRAGMA table_info("{safe}")'):
            emit(lines, f"  COLUMN cid={row['cid']} name={row['name']} "
                        f"type={row['type']!r} notnull={row['notnull']} "
                        f"default={row['dflt_value']!r} pk={row['pk']}")
        for index in db.execute(f'PRAGMA index_list("{safe}")'):
            index_name = index["name"]
            safe_index = index_name.replace('"', '""')
            columns = [
                dict(item)
                for item in db.execute(f'PRAGMA index_info("{safe_index}")')
            ]
            emit(lines, f"  INDEX name={index_name} unique={index['unique']} "
                        f"origin={index['origin']} partial={index['partial']} "
                        f"columns={columns!r}")


def database_header(lines, path, db, label):
    stat = path.stat()
    digest = hash_file(path)
    emit(lines, f"--- {label} DATABASE IDENTITY ---")
    emit(lines, f"PATH={path}")
    emit(lines, f"BYTES={stat.st_size}")
    emit(lines, f"MTIME_NS={stat.st_mtime_ns}")
    emit(lines, f"SHA256={digest}")
    emit(lines, f"SQLITE_VERSION={sqlite3.sqlite_version}")
    emit(lines, f"QUERY_ONLY={db.execute('PRAGMA query_only').fetchone()[0]}")
    emit(lines, f"JOURNAL_MODE={db.execute('PRAGMA journal_mode').fetchone()[0]}")
    emit(lines, f"QUICK_CHECK={db.execute('PRAGMA quick_check').fetchone()[0]}")
    return digest


def row_counts(lines, db, label, expected):
    emit(lines, f"--- {label} ROW COUNTS ---")
    actual = {}
    for table, wanted in expected.items():
        exists = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
            (table,),
        ).fetchone()
        if not exists:
            emit(lines, f"TABLE_COUNT {table}=MISSING expected={wanted}")
            continue
        count = db.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        actual[table] = count
        emit(lines, f"TABLE_COUNT {table}={count} expected={wanted} "
                    f"match={count == wanted}")
    return actual


def manifest_report(lines, db, table, label, expected=None):
    emit(lines, f"--- {label} MANIFEST ---")
    exists = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    ).fetchone()
    if not exists:
        emit(lines, f"MANIFEST_TABLE={table} MISSING")
        return None
    rows = [dict(row) for row in db.execute(f'SELECT * FROM "{table}"')]
    emit(lines, f"MANIFEST_ROWS={json.dumps(rows, sort_keys=True, default=str)}")
    if expected is not None:
        if len(rows) != 1:
            emit(lines, f"MANIFEST_EXPECTED_MATCH=NO expected_singleton=1 actual_rows={len(rows)}")
        else:
            for key, wanted in expected.items():
                actual = rows[0].get(key)
                emit(lines, f"MANIFEST_FIELD {key} actual={actual!r} expected={wanted!r} match={actual == wanted}")
    return rows


def counter_line(lines, heading, counter):
    emit(lines, heading)
    for key, count in sorted(counter.items(), key=lambda item: repr(item[0])):
        emit(lines, f"  {key!r}={count}")


def cp37_metadata_report(lines, db):
    emit(lines, "--- CP37 SDK_FIELD SOURCE_METADATA_JSON ---")
    top_keys = collections.Counter()
    key_types = collections.defaultdict(collections.Counter)
    class_rows = collections.Counter()
    class_keysets = collections.defaultdict(collections.Counter)
    descriptor_types = collections.Counter()
    raw_header_types = collections.Counter()
    raw_header_lengths = collections.Counter()
    candidate_map_types = collections.Counter()
    candidate_value_stats = collections.Counter()
    candidate_unique = collections.defaultdict(set)
    canonical_opaque_rows = collections.Counter()
    canonical_opaque_values = collections.defaultdict(set)
    candidate_metadata_rows = collections.Counter()
    candidate_target_contract_states = collections.Counter()
    target_item_types = collections.Counter()
    target_keys = collections.Counter()
    target_offsets = collections.Counter()
    target_samples = collections.defaultdict(list)
    malformed = 0
    malformed_samples = []
    top_samples = {}
    candidate_examples = collections.defaultdict(list)
    candidate_address_parse_states = collections.Counter()
    descriptor_raw_consistency = collections.Counter()
    column_metadata_mismatches = collections.Counter()
    canonical_addresses = set()
    canonical_address_parse_states = collections.Counter()

    query = """
        SELECT address,field_name,field_class,source_metadata_json
        FROM sdk_field ORDER BY address
    """
    for row in db.execute(query):
        cls = row["field_class"] or "<NULL_CLASS>"
        class_rows[cls] += 1
        address_state, parsed_field_address = parse_address_state(row["address"])
        canonical_address_parse_states[address_state] += 1
        if parsed_field_address is not None and address_state == "VALID_UINT64":
            canonical_addresses.add(parsed_field_address)
        try:
            meta = json_object(row["source_metadata_json"], f"CP37 {row['address']}")
        except Exception as exc:
            malformed += 1
            if len(malformed_samples) < MAX_EXAMPLES:
                malformed_samples.append((row["address"], str(exc)))
            continue
        keyset = tuple(sorted(meta))
        class_keysets[cls][keyset] += 1
        if meta.get("field_class") != row["field_class"]:
            column_metadata_mismatches[(cls, "field_class")] += 1
        if meta.get("name") != row["field_name"]:
            column_metadata_mismatches[(cls, "field_name_vs_name")] += 1
        for key, value in meta.items():
            top_keys[key] += 1
            key_types[key][value_type(value)] += 1
        if cls in RESIDUAL_CLASSES and cls not in top_samples:
            top_samples[cls] = {
                "address": row["address"],
                "field_name_column": row["field_name"],
                "field_class_column": row["field_class"],
                "metadata_keys": sorted(meta),
                "metadata_key_types": json_types(meta),
                "field_class_descriptor": meta.get("field_class_descriptor"),
                "raw_field_header_hex": meta.get("raw_field_header_hex"),
                "residual_candidate_pointer_values": {
                    slot: (meta.get("candidate_pointer_values") or {}).get(slot)
                    for slot in RESIDUAL_CLASSES[cls]
                } if isinstance(meta.get("candidate_pointer_values"), dict) else meta.get("candidate_pointer_values"),
            }
        descriptor = meta.get("field_class_descriptor")
        descriptor_types[(cls, value_type(descriptor))] += 1
        raw_header = meta.get("raw_field_header_hex")
        raw_header_types[(cls, value_type(raw_header))] += 1
        if isinstance(raw_header, str):
            raw_header_lengths[(cls, len(raw_header))] += 1
        raw_descriptor = None
        raw_header_error = None
        if isinstance(raw_header, str):
            try:
                raw_bytes = bytes.fromhex(raw_header)
                if len(raw_bytes) >= 16:
                    raw_descriptor = int.from_bytes(raw_bytes[8:16], "little")
            except ValueError as exc:
                raw_header_error = str(exc)
        descriptor_number = None
        try:
            if isinstance(descriptor, bool):
                raise ValueError("boolean descriptor")
            if isinstance(descriptor, int):
                descriptor_number = descriptor
            elif isinstance(descriptor, str):
                text = descriptor.strip()
                descriptor_number = int(text[2:], 16) if text.lower().startswith("0x") else int(text, 10)
        except (ValueError, TypeError):
            pass
        if raw_descriptor is None:
            descriptor_raw_consistency[(cls, "RAW_DESCRIPTOR_UNAVAILABLE")] += 1
        elif descriptor_number is None:
            descriptor_raw_consistency[(cls, "METADATA_DESCRIPTOR_UNPARSEABLE")] += 1
        elif raw_descriptor == descriptor_number:
            descriptor_raw_consistency[(cls, "MATCH")] += 1
        else:
            descriptor_raw_consistency[(cls, "MISMATCH")] += 1
        candidates = meta.get("candidate_pointer_values")
        candidate_map_types[(cls, value_type(candidates))] += 1
        if isinstance(candidates, dict):
            for slot in RESIDUAL_CLASSES.get(cls, ()):
                if slot not in candidates:
                    candidate_value_stats[(cls, slot, "MISSING")] += 1
                    continue
                value = candidates[slot]
                address_state, parsed_value = parse_address_state(value)
                candidate_address_parse_states[(cls, slot, address_state)] += 1
                category = address_state
                candidate_value_stats[(cls, slot, category)] += 1
                if len(candidate_examples[(cls, slot, category)]) < MAX_EXAMPLES:
                    candidate_examples[(cls, slot, category)].append({
                        "field_address": row["address"],
                        "field_name": row["field_name"],
                        "value": value,
                        "field_class_descriptor": descriptor,
                        "raw_header_descriptor": f"0x{raw_descriptor:X}" if raw_descriptor is not None else None,
                        "raw_header_error": raw_header_error,
                    })
                if category == "VALID_UINT64":
                    candidate_unique[(cls, slot)].add(str(value))
        targets = meta.get("candidate_pointer_targets")
        target_item_types[(cls, value_type(targets))] += 1
        if isinstance(targets, list):
            for item in targets:
                if isinstance(item, dict):
                    for key in item:
                        target_keys[(cls, key)] += 1
                    offset = item.get("offset")
                    target_offsets[(cls, str(offset))] += 1
                    if cls in RESIDUAL_CLASSES and offset in RESIDUAL_CLASSES[cls]:
                        if len(target_samples[(cls, str(offset))]) < MAX_EXAMPLES:
                            target_samples[(cls, str(offset))].append(item)
        if cls in RESIDUAL_CLASSES and isinstance(candidates, dict):
            for slot in RESIDUAL_CLASSES[cls]:
                if slot not in candidates:
                    candidate_target_contract_states[(cls, slot, "CANDIDATE_VALUE_MISSING")] += 1
                    continue
                raw_state, raw_value = parse_address_state(candidates[slot])
                if raw_state != "VALID_UINT64":
                    candidate_target_contract_states[(cls, slot, "RAW_" + raw_state)] += 1
                    continue
                if not isinstance(targets, list):
                    candidate_target_contract_states[(cls, slot, "TARGET_LIST_NOT_LIST")] += 1
                    continue
                if not all(isinstance(item, dict) for item in targets):
                    candidate_target_contract_states[(cls, slot, "TARGET_LIST_HAS_NON_OBJECT")] += 1
                    continue
                matches = [item for item in targets if item.get("offset") == slot]
                if len(matches) == 0:
                    canonical_opaque_rows[(cls, slot)] += 1
                    canonical_opaque_values[(cls, slot)].add(raw_value)
                    candidate_target_contract_states[(cls, slot, "CANONICAL_OPAQUE_NO_TARGET_ENTRY")] += 1
                elif len(matches) == 1:
                    candidate_metadata_rows[(cls, slot)] += 1
                    candidate_target_contract_states[(cls, slot, "CANDIDATE_TARGET_ENTRY_PRESENT")] += 1
                else:
                    candidate_target_contract_states[(cls, slot, "DUPLICATE_TARGET_ENTRIES")] += 1

    counter_line(lines, "CP37_FIELD_CLASS_ROW_COUNTS", class_rows)
    counter_line(lines, "CP37_METADATA_TOP_LEVEL_KEY_COUNTS", top_keys)
    for key, counter in sorted(key_types.items()):
        counter_line(lines, f"CP37_METADATA_VALUE_TYPES key={key}", counter)
    counter_line(lines, "CP37_FIELD_CLASS_KEYSET_COUNTS",
                 collections.Counter({
                     (cls, keys): count
                     for cls, values in class_keysets.items()
                     for keys, count in values.items()
                 }))
    counter_line(lines, "CP37_DESCRIPTOR_VALUE_TYPES", descriptor_types)
    counter_line(lines, "CP37_RAW_HEADER_DESCRIPTOR_CONSISTENCY", descriptor_raw_consistency)
    counter_line(lines, "CP37_RAW_HEADER_VALUE_TYPES", raw_header_types)
    counter_line(lines, "CP37_RAW_HEADER_HEX_LENGTHS", raw_header_lengths)
    counter_line(lines, "CP37_COLUMN_VS_METADATA_MISMATCHES", column_metadata_mismatches)
    counter_line(lines, "CP37_CANDIDATE_POINTER_MAP_TYPES", candidate_map_types)
    counter_line(lines, "CP37_CANDIDATE_POINTER_ADDRESS_PARSE_STATES", candidate_address_parse_states)
    counter_line(lines, "CP37_CANDIDATE_POINTER_VALUE_STATES", candidate_value_stats)
    counter_line(lines, "CP37_CANONICAL_FIELD_ADDRESS_PARSE_STATES", canonical_address_parse_states)
    for key, values in sorted(candidate_unique.items()):
        emit(lines, f"CP37_CANDIDATE_POINTER_UNIQUE_VALUES {key!r} "
                    f"count={len(values)} samples={sorted(values)[:MAX_EXAMPLES]!r}")
    emit(lines, f"CP37_CANDIDATE_POINTER_EXAMPLES={json.dumps({str(k):v for k,v in candidate_examples.items()}, sort_keys=True, default=str)}")
    counter_line(lines, "CP37_CANDIDATE_POINTER_TARGET_LIST_TYPES", target_item_types)
    counter_line(lines, "CP37_CANDIDATE_TARGET_CONTRACT_STATES", candidate_target_contract_states)
    for key, expected in sorted(EXPECTED_CANONICAL_OPAQUE.items()):
        actual = (canonical_opaque_rows[key], len(canonical_opaque_values[key]))
        emit(lines, f"CP37_CANONICAL_OPAQUE class={key[0]} slot={key[1]} rows={actual[0]} unique_values={actual[1]} expected={expected!r} match={actual == expected}")
    counter_line(lines, "CP37_CANDIDATE_METADATA_SLOT_COUNTS", candidate_metadata_rows)
    counter_line(lines, "CP37_CANDIDATE_POINTER_TARGET_KEYS", target_keys)
    counter_line(lines, "CP37_CANDIDATE_POINTER_TARGET_OFFSETS", target_offsets)
    emit(lines, f"CP37_MALFORMED_METADATA_ROWS={malformed}")
    emit(lines, f"CP37_MALFORMED_METADATA_SAMPLES={malformed_samples!r}")
    emit(lines, f"CP37_RESIDUAL_CLASS_METADATA_EXAMPLES={json.dumps(top_samples, sort_keys=True)}")
    emit(lines, f"CP37_RESIDUAL_POINTER_TARGET_EXAMPLES={json.dumps({str(k):v for k,v in target_samples.items()}, sort_keys=True, default=str)}")
    return canonical_addresses


def cp37_identity_reference_report(lines, db):
    emit(lines, "--- CP37 SDK_TYPE AND SDK_PROPERTY_REF IDENTITY INPUTS ---")
    type_rows = collections.Counter()
    type_metadata_keys = collections.Counter()
    type_examples = []
    type_addresses = set()
    type_address_states = collections.Counter()
    type_identities = collections.defaultdict(set)
    for row in db.execute("SELECT address,name,object_class,source_metadata_json FROM sdk_type ORDER BY address"):
        type_rows[(value_type(row["address"]), value_type(row["name"]), value_type(row["object_class"]))] += 1
        state, parsed = parse_address_state(row["address"])
        type_address_states[state] += 1
        if state == "VALID_UINT64":
            type_addresses.add(parsed)
            type_identities[parsed].add((row["name"], row["object_class"]))
        try:
            meta = json_object(row["source_metadata_json"], f"CP37 sdk_type {row['address']}")
            for key in meta:
                type_metadata_keys[key] += 1
        except Exception:
            type_metadata_keys["<MALFORMED_JSON>"] += 1
        if len(type_examples) < MAX_EXAMPLES:
            type_examples.append({
                "address": row["address"],
                "name": row["name"],
                "object_class": row["object_class"],
                "source_metadata_json": row["source_metadata_json"],
            })
    counter_line(lines, "CP37_SDK_TYPE_IDENTITY_TYPES", type_rows)
    counter_line(lines, "CP37_SDK_TYPE_ADDRESS_PARSE_STATES", type_address_states)
    counter_line(lines, "CP37_SDK_TYPE_METADATA_KEYS", type_metadata_keys)
    emit(lines, f"CP37_SDK_TYPE_EXAMPLES={json.dumps(type_examples, sort_keys=True)}")
    owner_states = collections.Counter()
    owner_examples = collections.defaultdict(list)
    for row in db.execute("SELECT address,field_class,owner_type_ref FROM sdk_field ORDER BY address"):
        owner_state, owner_address = parse_address_state(row["owner_type_ref"])
        if owner_state == "VALID_UINT64":
            owner_state = "OWNER_RESOLVED" if owner_address in type_addresses else "OWNER_DANGLING"
        owner_states[owner_state] += 1
        if owner_state != "OWNER_RESOLVED" and len(owner_examples[owner_state]) < MAX_EXAMPLES:
            owner_examples[owner_state].append({
                "field_address": row["address"],
                "field_class": row["field_class"],
                "owner_type_ref": row["owner_type_ref"],
            })
    counter_line(lines, "CP37_CANONICAL_OWNER_RESOLUTION", owner_states)
    emit(lines, f"CP37_CANONICAL_OWNER_EXCEPTION_EXAMPLES={json.dumps(dict(owner_examples), sort_keys=True)}")

    ref_states = collections.Counter()
    ref_targets = collections.Counter()
    ref_target_key_conflicts = collections.defaultdict(set)
    ref_identity_map = collections.defaultdict(set)
    for row in db.execute("""
        SELECT target_address,target_name,target_class,validation_status,raw_target_status
        FROM sdk_property_ref
        WHERE relation_kind='REGISTRY_TYPE_REFERENCE'
        ORDER BY target_address
    """):
        ref_states[(row["validation_status"], row["raw_target_status"])] += 1
        ref_targets[(row["target_name"], row["target_class"])] += 1
        ref_target_key_conflicts[row["target_address"]].add((row["target_name"], row["target_class"]))
        ref_state, ref_address = parse_address_state(row["target_address"])
        if ref_state == "VALID_UINT64":
            ref_identity_map[ref_address].add((row["target_name"], row["target_class"]))
    counter_line(lines, "CP37_REGISTRY_TYPE_REFERENCE_STATUS", ref_states)
    counter_line(lines, "CP37_REGISTRY_TARGET_NAME_CLASS_COUNTS", ref_targets)
    conflicts = {
        address: sorted(values, key=repr)
        for address, values in ref_target_key_conflicts.items()
        if len(values) > 1
    }
    emit(lines, f"CP37_REGISTRY_TARGET_CONFLICT_ADDRESS_COUNT={len(conflicts)}")
    emit(lines, f"CP37_REGISTRY_TARGET_CONFLICT_SAMPLES={list(conflicts.items())[:MAX_EXAMPLES]!r}")
    cross_source_states = collections.Counter()
    cross_source_examples = collections.defaultdict(list)
    for address in set(type_identities) | set(ref_identity_map):
        typed = type_identities.get(address, set())
        referenced = ref_identity_map.get(address, set())
        if not typed:
            state = "REGISTRY_REFERENCE_ONLY"
        elif not referenced:
            state = "SDK_TYPE_ONLY"
        elif typed == referenced:
            state = "EXACT_IDENTITY_MATCH"
        else:
            state = "IDENTITY_SET_DIFFERENCE"
        cross_source_states[state] += 1
        if state != "EXACT_IDENTITY_MATCH" and len(cross_source_examples[state]) < MAX_EXAMPLES:
            cross_source_examples[state].append({
                "address": f"0x{address:X}",
                "sdk_type_identities": sorted(typed, key=repr),
                "registry_reference_identities": sorted(referenced, key=repr),
            })
    counter_line(lines, "CP37_SDK_TYPE_VS_REGISTRY_REFERENCE_IDENTITY", cross_source_states)
    emit(lines, f"CP37_SDK_TYPE_VS_REGISTRY_REFERENCE_EXCEPTION_EXAMPLES={json.dumps(dict(cross_source_examples), sort_keys=True)}")


def cp38_metadata_report(lines, db, canonical_addresses):
    emit(lines, "--- CP38 SDK_NESTED_FFIELD SOURCE_METADATA_JSON ---")
    class_rows = collections.Counter()
    top_keys = collections.Counter()
    key_types = collections.defaultdict(collections.Counter)
    class_keysets = collections.defaultdict(collections.Counter)
    extension_states = collections.Counter()
    pointer_list_types = collections.Counter()
    pointer_offsets = collections.Counter()
    pointer_statuses = collections.Counter()
    pointer_address_types = collections.Counter()
    pointer_address_parse_states = collections.Counter()
    pointer_status_address_consistency = collections.Counter()
    pointer_item_key_counts = collections.Counter()
    pointer_item_value_types = collections.defaultdict(collections.Counter)
    pointer_non_object_items = collections.Counter()
    pointer_duplicate_offsets = collections.Counter()
    pointer_duplicate_examples = collections.defaultdict(list)
    residual_slot_missing_examples = collections.defaultdict(list)
    uobject_presence = collections.Counter()
    uobject_contract_states = collections.Counter()
    uobject_contract_examples = collections.defaultdict(list)
    residual_slot_presence = collections.Counter()
    uobject_keysets = collections.Counter()
    uobject_key_types = collections.defaultdict(collections.Counter)
    uobject_examples = collections.defaultdict(list)
    pointer_slot_examples = collections.defaultdict(list)
    descriptor_raw_consistency = collections.Counter()
    metadata_examples = {}
    malformed = 0
    malformed_samples = []
    column_metadata_mismatches = collections.Counter()
    nested_parent_resolution = collections.Counter()
    nested_address_parse_states = collections.Counter()
    nested_addresses = set()

    for row in db.execute("""
        SELECT address,field_name,field_class,owner_parent_field_ref,owner_tag,name_match,source_metadata_json
        FROM sdk_nested_ffield ORDER BY address
    """):
        cls = row["field_class"] or "<NULL_CLASS>"
        class_rows[cls] += 1
        nested_state, nested_address = parse_address_state(row["address"])
        nested_address_parse_states[nested_state] += 1
        if nested_state == "VALID_UINT64":
            nested_addresses.add(nested_address)
        parent_state, parent_address = parse_address_state(row["owner_parent_field_ref"])
        if parent_state == "VALID_UINT64":
            parent_state = "PARENT_CANONICAL" if parent_address in canonical_addresses else "PARENT_DANGLING"
        nested_parent_resolution[(parent_state, row["owner_tag"])] += 1
        try:
            meta = json_object(row["source_metadata_json"], f"CP38 {row['address']}")
        except Exception as exc:
            malformed += 1
            if len(malformed_samples) < MAX_EXAMPLES:
                malformed_samples.append((row["address"], str(exc)))
            continue
        keys = tuple(sorted(meta))
        class_keysets[cls][keys] += 1
        if meta.get("field_class") != row["field_class"]:
            column_metadata_mismatches[(cls, "field_class")] += 1
        if meta.get("field_name") != row["field_name"]:
            column_metadata_mismatches[(cls, "field_name")] += 1
        if meta.get("owner_parent_field_ref") != row["owner_parent_field_ref"]:
            column_metadata_mismatches[(cls, "owner_parent_field_ref")] += 1
        if meta.get("owner_tag") != row["owner_tag"]:
            column_metadata_mismatches[(cls, "owner_tag")] += 1
        for key, value in meta.items():
            top_keys[key] += 1
            key_types[key][value_type(value)] += 1
        if cls in RESIDUAL_CLASSES and cls not in metadata_examples:
            metadata_examples[cls] = {
                "address": row["address"],
                "field_name_column": row["field_name"],
                "field_class_column": row["field_class"],
                "owner_parent_field_ref_column": row["owner_parent_field_ref"],
                "owner_tag_column": row["owner_tag"],
                "name_match_column": row["name_match"],
                "metadata_keys": sorted(meta),
                "metadata_key_types": json_types(meta),
                "field_class_descriptor": meta.get("field_class_descriptor"),
                "raw_field_header_hex": meta.get("raw_field_header_hex"),
                "extension_read_status": meta.get("extension_read_status"),
                "owner_parent_field_ref": meta.get("owner_parent_field_ref"),
                "owner_tag": meta.get("owner_tag"),
            }
        raw_header = meta.get("raw_field_header_hex")
        descriptor = meta.get("field_class_descriptor")
        raw_descriptor = None
        if isinstance(raw_header, str):
            try:
                raw_bytes = bytes.fromhex(raw_header)
                if len(raw_bytes) >= 16:
                    raw_descriptor = int.from_bytes(raw_bytes[8:16], "little")
            except ValueError:
                raw_descriptor = None
        descriptor_number = None
        try:
            if isinstance(descriptor, bool):
                raise ValueError("boolean descriptor")
            if isinstance(descriptor, int):
                descriptor_number = descriptor
            elif isinstance(descriptor, str):
                text = descriptor.strip()
                descriptor_number = int(text[2:], 16) if text.lower().startswith("0x") else int(text, 10)
        except (ValueError, TypeError):
            descriptor_number = None
        if raw_descriptor is None:
            descriptor_raw_consistency[(cls, "RAW_DESCRIPTOR_UNAVAILABLE")] += 1
        elif descriptor_number is None:
            descriptor_raw_consistency[(cls, "METADATA_DESCRIPTOR_UNPARSEABLE")] += 1
        elif raw_descriptor == descriptor_number:
            descriptor_raw_consistency[(cls, "MATCH")] += 1
        else:
            descriptor_raw_consistency[(cls, "MISMATCH")] += 1
        extension_states[(cls, str(meta.get("extension_read_status")))] += 1
        slots = meta.get("pointer_slots_raw")
        pointer_list_types[(cls, value_type(slots))] += 1
        if isinstance(slots, list):
            all_offsets = [item.get("offset") for item in slots if isinstance(item, dict)]
            for duplicate in {value for value in all_offsets if all_offsets.count(value) > 1}:
                pointer_duplicate_offsets[(cls, str(duplicate))] += 1
                if len(pointer_duplicate_examples[(cls, str(duplicate))]) < MAX_EXAMPLES:
                    pointer_duplicate_examples[(cls, str(duplicate))].append(row["address"])
            pointer_non_object_items[(cls, "ALL_POINTER_SLOT_ITEMS")] += sum(not isinstance(item, dict) for item in slots)
        if cls in RESIDUAL_CLASSES:
            if not isinstance(slots, list):
                for expected_slot in RESIDUAL_CLASSES[cls]:
                    unavailable = str(meta.get("extension_read_status"))
                    state = "SLOT_LIST_MISSING_EXTENSION_" + unavailable
                    residual_slot_presence[(cls, expected_slot, state)] += 1
                    if len(residual_slot_missing_examples[(cls, expected_slot, state)]) < MAX_EXAMPLES:
                        residual_slot_missing_examples[(cls, expected_slot, state)].append(row["address"])
            else:
                for expected_slot in RESIDUAL_CLASSES[cls]:
                    matches = [item for item in slots if isinstance(item, dict) and item.get("offset") == expected_slot]
                    if len(matches) > 1:
                        state = "DUPLICATE_SLOT"
                    elif not matches:
                        state = "SLOT_NOT_CAPTURED_EXTENSION_" + str(meta.get("extension_read_status"))
                        if meta.get("extension_read_status") in (None, "OK"):
                            state = "MISSING_WITH_EXTENSION_OK"
                    else:
                        state = "SLOT_PRESENT"
                    residual_slot_presence[(cls, expected_slot, state)] += 1
                    if state != "SLOT_PRESENT" and len(residual_slot_missing_examples[(cls, expected_slot, state)]) < MAX_EXAMPLES:
                        residual_slot_missing_examples[(cls, expected_slot, state)].append(row["address"])
        if not isinstance(slots, list):
            continue
        for item in slots:
            if not isinstance(item, dict):
                pointer_item_key_counts[(cls, "<NON_OBJECT_ITEM>")] += 1
                pointer_non_object_items[(cls, value_type(item))] += 1
                continue
            offset = str(item.get("offset"))
            pointer_offsets[(cls, offset)] += 1
            slot_status = item.get("status")
            pointer_statuses[(cls, offset, str(slot_status))] += 1
            raw_address = item.get("address")
            pointer_address_types[(cls, offset, value_type(raw_address))] += 1
            raw_state, raw_value = parse_address_state(raw_address)
            pointer_address_parse_states[(cls, offset, raw_state)] += 1
            if raw_state == "NULL_AS_CONSUMER":
                consistency = "MATCH" if slot_status == "NULL" else "STATUS_ADDRESS_MISMATCH"
            elif raw_state == "VALID_UINT64":
                consistency = "MATCH" if slot_status not in (None, "NULL") else "STATUS_ADDRESS_MISMATCH"
            else:
                consistency = "INVALID_RAW_ADDRESS_" + raw_state
            pointer_status_address_consistency[(cls, offset, consistency)] += 1
            target = item.get("uobject")
            uobject_presence[(cls, offset, value_type(target))] += 1
            if isinstance(target, dict):
                va_state, va_value = parse_address_state(target.get("va"))
                if raw_state != "VALID_UINT64":
                    identity_state = "RAW_POINTER_" + raw_state
                elif va_state != "VALID_UINT64":
                    identity_state = "UOBJECT_VA_" + va_state
                elif raw_value != va_value:
                    identity_state = "RAW_VA_MISMATCH"
                elif not isinstance(target.get("name"), str) or not target.get("name"):
                    identity_state = "UOBJECT_NAME_MISSING_OR_INVALID"
                elif not isinstance(target.get("class_type"), str) or not target.get("class_type"):
                    identity_state = "UOBJECT_CLASS_TYPE_MISSING_OR_INVALID"
                else:
                    identity_state = "RAW_VA_MATCH_COMPLETE_IDENTITY"
            elif target is None:
                identity_state = "UOBJECT_ABSENT"
            else:
                identity_state = "UOBJECT_NON_OBJECT"
            uobject_contract_states[(cls, offset, identity_state)] += 1
            if identity_state != "RAW_VA_MATCH_COMPLETE_IDENTITY" and len(uobject_contract_examples[(cls, offset, identity_state)]) < MAX_EXAMPLES:
                uobject_contract_examples[(cls, offset, identity_state)].append({
                    "field_address": row["address"],
                    "raw_address": raw_address,
                    "status": slot_status,
                    "uobject": target,
                })
            if cls in RESIDUAL_CLASSES and offset in RESIDUAL_CLASSES[cls]:
                state_key = (cls, offset, str(slot_status), value_type(target))
                if len(pointer_slot_examples[state_key]) < MAX_EXAMPLES:
                    pointer_slot_examples[state_key].append({
                        "field_address": row["address"],
                        "raw_slot": item,
                    })
            for key, value in item.items():
                pointer_item_key_counts[(cls, key)] += 1
                pointer_item_value_types[(cls, key)][value_type(value)] += 1
            if isinstance(target, dict):
                keyset = tuple(sorted(target))
                uobject_keysets[(cls, offset, keyset)] += 1
                for key, value in target.items():
                    uobject_key_types[(cls, offset, key)][value_type(value)] += 1
                sample_key = (cls, offset, keyset)
                if len(uobject_examples[sample_key]) < MAX_EXAMPLES:
                    uobject_examples[sample_key].append({
                        "field_address": row["address"],
                        "raw_slot": item,
                        "uobject": target,
                    })

    counter_line(lines, "CP38_FIELD_CLASS_ROW_COUNTS", class_rows)
    counter_line(lines, "CP38_METADATA_TOP_LEVEL_KEY_COUNTS", top_keys)
    for key, counter in sorted(key_types.items()):
        counter_line(lines, f"CP38_METADATA_VALUE_TYPES key={key}", counter)
    counter_line(lines, "CP38_FIELD_CLASS_KEYSET_COUNTS",
                 collections.Counter({
                     (cls, keys): count
                     for cls, values in class_keysets.items()
                     for keys, count in values.items()
                 }))
    counter_line(lines, "CP38_COLUMN_VS_METADATA_MISMATCHES", column_metadata_mismatches)
    counter_line(lines, "CP38_NESTED_FIELD_ADDRESS_PARSE_STATES", nested_address_parse_states)
    counter_line(lines, "CP38_NESTED_PARENT_CANONICAL_RESOLUTION", nested_parent_resolution)
    counter_line(lines, "CP38_RAW_HEADER_DESCRIPTOR_CONSISTENCY", descriptor_raw_consistency)
    counter_line(lines, "CP38_EXTENSION_READ_STATUS", extension_states)
    counter_line(lines, "CP38_POINTER_SLOTS_LIST_TYPES", pointer_list_types)
    counter_line(lines, "CP38_POINTER_SLOT_OFFSETS", pointer_offsets)
    counter_line(lines, "CP38_POINTER_SLOT_STATUS", pointer_statuses)
    counter_line(lines, "CP38_POINTER_SLOT_ADDRESS_TYPES", pointer_address_types)
    counter_line(lines, "CP38_POINTER_SLOT_ADDRESS_PARSE_STATES", pointer_address_parse_states)
    counter_line(lines, "CP38_POINTER_STATUS_ADDRESS_CONSISTENCY", pointer_status_address_consistency)
    counter_line(lines, "CP38_RESIDUAL_SLOT_PRESENCE", residual_slot_presence)
    emit(lines, f"CP38_RESIDUAL_SLOT_MISSING_EXAMPLES={json.dumps({str(k):v for k,v in residual_slot_missing_examples.items()}, sort_keys=True)}")
    counter_line(lines, "CP38_POINTER_SLOT_ITEM_KEYS", pointer_item_key_counts)
    counter_line(lines, "CP38_POINTER_NON_OBJECT_ITEMS", pointer_non_object_items)
    counter_line(lines, "CP38_POINTER_DUPLICATE_OFFSETS", pointer_duplicate_offsets)
    emit(lines, f"CP38_POINTER_DUPLICATE_OFFSET_EXAMPLES={json.dumps(dict(pointer_duplicate_examples), sort_keys=True)}")
    counter_line(lines, "CP38_NESTED_UOBJECT_RAW_VA_CONTRACT", uobject_contract_states)
    emit(lines, f"CP38_NESTED_UOBJECT_RAW_VA_EXCEPTION_EXAMPLES={json.dumps({str(k):v for k,v in uobject_contract_examples.items()}, sort_keys=True)}")
    for key, counter in sorted(pointer_item_value_types.items()):
        counter_line(lines, f"CP38_POINTER_SLOT_ITEM_VALUE_TYPES key={key}", counter)
    counter_line(lines, "CP38_NESTED_UOBJECT_PRESENCE_TYPES", uobject_presence)
    emit(lines, f"CP38_RESIDUAL_POINTER_SLOT_EXAMPLES={json.dumps({str(k):v for k,v in pointer_slot_examples.items()}, sort_keys=True)}")
    counter_line(lines, "CP38_NESTED_UOBJECT_KEYSETS",
                 collections.Counter({
                     (cls, offset, keyset): count
                     for (cls, offset, keyset), count in uobject_keysets.items()
                 }))
    for (cls, offset, key), counter in sorted(uobject_key_types.items()):
        counter_line(lines, f"CP38_NESTED_UOBJECT_VALUE_TYPES class={cls} slot={offset} key={key}", counter)
    emit(lines, f"CP38_RESIDUAL_CLASS_METADATA_EXAMPLES={json.dumps(metadata_examples, sort_keys=True)}")
    emit(lines, f"CP38_NESTED_UOBJECT_EXAMPLES={json.dumps({str(k):v for k,v in uobject_examples.items()}, sort_keys=True, default=str)}")
    emit(lines, f"CP38_MALFORMED_METADATA_ROWS={malformed}")
    emit(lines, f"CP38_MALFORMED_METADATA_SAMPLES={malformed_samples!r}")
    return nested_addresses


def cp38_relation_report(lines, db, db37, canonical_addresses, nested_addresses):
    emit(lines, "--- CP38 NESTED RELATION INPUTS ---")
    counts = collections.Counter()
    class_slot_counts = collections.Counter()
    examples = collections.defaultdict(list)
    contract_states = collections.Counter()
    relation_examples = collections.defaultdict(list)
    referenced_children = set()
    for row in db.execute("""
        SELECT parent_field_ref,slot_offset,nested_field_ref,parent_field_name,parent_field_class,
               nested_field_name,nested_field_class,name_rule_expected,name_rule_match,validation_status
        FROM sdk_nested_ffield_relation
        ORDER BY parent_field_class,slot_offset,parent_field_ref
    """):
        key = (
            row["parent_field_class"],
            row["slot_offset"],
            row["name_rule_match"],
            row["validation_status"],
        )
        counts[key] += 1
        group = (row["parent_field_class"], row["slot_offset"])
        class_slot_counts[group] += 1
        if len(examples[group]) < MAX_EXAMPLES:
            examples[group].append(dict(row))
        parent_state, parent_address = parse_address_state(row["parent_field_ref"])
        child_state, child_address = parse_address_state(row["nested_field_ref"])
        referenced_children.add(child_address if child_state == "VALID_UINT64" else None)
        parent_row = db37.execute(
            "SELECT field_name,field_class,source_metadata_json FROM sdk_field WHERE address=?",
            (row["parent_field_ref"],),
        ).fetchone()
        child_row = db.execute(
            "SELECT field_name,field_class,owner_parent_field_ref,source_metadata_json FROM sdk_nested_ffield WHERE address=?",
            (row["nested_field_ref"],),
        ).fetchone()
        states = []
        states.append("PARENT_CANONICAL" if parent_state == "VALID_UINT64" and parent_address in canonical_addresses else "PARENT_MISSING_OR_DANGLING")
        states.append("CHILD_MATERIALIZED" if child_state == "VALID_UINT64" and child_address in nested_addresses else "CHILD_MISSING_OR_DANGLING")
        states.append("STATUS_VALID" if row["validation_status"] == "FFIELD_SIGNATURE_AND_OWNER_TAG0_PARENT_VERIFIED" else "STATUS_MISMATCH")
        if parent_row is None:
            states.append("PARENT_ROW_MISSING")
            parent_values = None
        else:
            if (parent_row["field_name"], parent_row["field_class"]) == (row["parent_field_name"], row["parent_field_class"]):
                states.append("PARENT_IDENTITY_MATCH")
            else:
                states.append("PARENT_IDENTITY_MISMATCH")
            parent_meta = json_object(parent_row["source_metadata_json"], f"CP37 relation parent {row['parent_field_ref']}")
            parent_values = parent_meta.get("candidate_pointer_values")
        if child_row is None:
            states.append("CHILD_ROW_MISSING")
        else:
            if (child_row["field_name"], child_row["field_class"]) == (row["nested_field_name"], row["nested_field_class"]):
                states.append("CHILD_IDENTITY_MATCH")
            else:
                states.append("CHILD_IDENTITY_MISMATCH")
            if child_row["owner_parent_field_ref"] == row["parent_field_ref"]:
                states.append("CHILD_OWNER_MATCH")
            else:
                states.append("CHILD_OWNER_MISMATCH")
        if isinstance(parent_values, dict) and row["slot_offset"] in parent_values and child_state == "VALID_UINT64":
            pointer_state, pointer_address = parse_address_state(parent_values[row["slot_offset"]])
            if pointer_state == "VALID_UINT64" and pointer_address == child_address:
                states.append("PARENT_POINTER_MATCH")
            else:
                states.append("PARENT_POINTER_MISMATCH")
        else:
            states.append("PARENT_POINTER_MISSING")
        contract_key = tuple(states)
        contract_states[contract_key] += 1
        if len(relation_examples[group]) < MAX_EXAMPLES:
            relation_examples[group].append({
                "parent_field_ref": row["parent_field_ref"],
                "slot_offset": row["slot_offset"],
                "nested_field_ref": row["nested_field_ref"],
                "contract_states": states,
                "parent_pointer_value": parent_values.get(row["slot_offset"]) if isinstance(parent_values, dict) else None,
            })
    counter_line(lines, "CP38_RELATION_CLASS_SLOT_STATUS_COUNTS", counts)
    counter_line(lines, "CP38_RELATION_CLASS_SLOT_COUNTS", class_slot_counts)
    for key, wanted in sorted(EXPECTED_NESTED_RELATIONS.items()):
        actual = class_slot_counts.get(key, 0)
        emit(lines, f"CP38_EXPECTED_RELATION class={key[0]} slot={key[1]} actual={actual} expected={wanted} match={actual == wanted}")
    counter_line(lines, "CP38_RELATION_CONTRACT_STATES", contract_states)
    emit(lines, f"CP38_RELATION_CHILD_SET_MATCH={referenced_children == nested_addresses}")
    emit(lines, f"CP38_RELATION_EXAMPLES={json.dumps({str(k):v for k,v in examples.items()}, sort_keys=True)}")
    emit(lines, f"CP38_RELATION_CONTRACT_EXAMPLES={json.dumps({str(k):v for k,v in relation_examples.items()}, sort_keys=True)}")


def inspect_cp37(lines, path):
    resolved, db = open_readonly(path, "CP37")
    try:
        digest = database_header(lines, resolved, db, "CP37")
        schema_inventory(lines, db, "CP37")
        manifest_report(lines, db, "sdk_manifest", "CP37", EXPECTED_CP37_MANIFEST)
        actual = row_counts(lines, db, "CP37", EXPECTED_COUNTS["CP37"])
        canonical_addresses = cp37_metadata_report(lines, db)
        cp37_identity_reference_report(lines, db)
        return {
            "path": str(resolved),
            "bytes": resolved.stat().st_size,
            "sha256": digest,
            "counts": actual,
            "canonical_field_addresses": sorted(canonical_addresses),
        }
    finally:
        db.close()


def inspect_cp38(lines, path, cp37_path, canonical_addresses):
    resolved, db = open_readonly(path, "CP38")
    db37 = None
    try:
        db37_path, db37 = open_readonly(cp37_path, "CP37_RELATIONS")
        digest = database_header(lines, resolved, db, "CP38")
        schema_inventory(lines, db, "CP38")
        manifest_report(lines, db, "sdk_nested_manifest", "CP38", EXPECTED_CP38_MANIFEST)
        actual = row_counts(lines, db, "CP38", EXPECTED_COUNTS["CP38"])
        nested_addresses = cp38_metadata_report(lines, db, set(canonical_addresses))
        cp38_relation_report(lines, db, db37, set(canonical_addresses), nested_addresses)
        return {
            "path": str(resolved),
            "bytes": resolved.stat().st_size,
            "sha256": digest,
            "counts": actual,
        }
    finally:
        if db37 is not None:
            db37.close()
        db.close()


def verify_readonly_input_unchanged(lines, label, identity):
    path = pathlib.Path(identity["path"])
    size_after = path.stat().st_size
    sha_after = hash_file(path)
    emit(lines, f"{label}_POST_READ_BYTES={size_after}")
    emit(lines, f"{label}_POST_READ_SHA256={sha_after}")
    unchanged = size_after == identity["bytes"] and sha_after == identity["sha256"]
    emit(lines, f"{label}_READ_ONLY_INPUT_INTEGRITY={'PASS' if unchanged else 'FAIL'}")
    require(unchanged, f"{label} SQLite file changed during reconnaissance")


def run_self_tests():
    valid = json_object('{"va":"0x10","name":"X","class_type":"Class"}', "fixture")
    require(valid["va"] == "0x10" and valid["class_type"] == "Class",
            "valid JSON object self-test failed")
    duplicate_rejected = False
    try:
        json_object('{"va":"0x10","va":"0x20"}', "duplicate fixture")
    except RuntimeError:
        duplicate_rejected = True
    require(duplicate_rejected, "duplicate JSON key self-test failed")
    require(value_type(None) == "null" and value_type(True) == "bool"
            and value_type({"x": 1}) == "object" and value_type([1]) == "list",
            "JSON value type self-test failed")
    require(parse_address_state(False) == ("INVALID_BOOLEAN", None)
            and parse_address_state(True) == ("INVALID_BOOLEAN", None)
            and parse_address_state(None) == ("NULL_AS_CONSUMER", None)
            and parse_address_state("0x0") == ("NULL_AS_CONSUMER", None),
            "pointer address NULL/boolean self-test failed")

    with tempfile.TemporaryDirectory(prefix="cp70_sqlite_recon_test_") as tmp:
        root = pathlib.Path(tmp)
        readonly_path = root / "readonly.sqlite"
        writer = sqlite3.connect(readonly_path)
        writer.executescript("""
            CREATE TABLE sample(address TEXT, metadata_json TEXT);
            CREATE INDEX idx_sample_address ON sample(address);
            INSERT INTO sample VALUES('0x10','{"va":"0x10"}');
        """)
        writer.commit()
        writer.close()
        original = readonly_path.read_bytes()
        db_path, reader = open_readonly(readonly_path, "SELF_TEST")
        try:
            require(reader.execute("SELECT COUNT(*) FROM sample").fetchone()[0] == 1,
                    "read-only fixture query failed")
            blocked = False
            try:
                reader.execute("CREATE TABLE forbidden(x)")
            except sqlite3.OperationalError:
                blocked = True
            require(blocked, "query_only did not reject a write")
            schema_lines = []
            schema_inventory(schema_lines, reader, "SELF_TEST")
            schema_text = "\n".join(schema_lines)
            require("idx_sample_address" in schema_text and "metadata_json" in schema_text,
                    "schema/index inventory failed")
            require(reader.execute("PRAGMA quick_check").fetchone()[0] == "ok",
                    "fixture quick_check failed")
        finally:
            reader.close()
        require(readonly_path.read_bytes() == original,
                "read-only fixture database bytes changed")

        def raw_header(descriptor):
            raw = bytearray(0x30)
            raw[8:16] = int(descriptor).to_bytes(8, "little")
            return raw.hex()

        cp37 = root / "cp37.sqlite"
        d37 = sqlite3.connect(cp37)
        d37.executescript("""
            CREATE TABLE sdk_manifest(singleton INTEGER PRIMARY KEY,schema_version TEXT,source_sdk_sha256 TEXT,source_sdk_bytes INTEGER,property_reference_count INTEGER);
            CREATE TABLE sdk_type(address TEXT PRIMARY KEY,name TEXT,object_class TEXT,source_category TEXT,super_struct_ref TEXT,properties_size_candidate INTEGER,source_metadata_json TEXT);
            CREATE TABLE sdk_field(address TEXT PRIMARY KEY,field_name TEXT,field_class TEXT,owner_type_ref TEXT,next_field_ref TEXT,element_size_candidate INTEGER,value_34_raw INTEGER,flags_38_raw_candidate TEXT,value_40_raw INTEGER,offset_internal_candidate INTEGER,source_metadata_json TEXT);
            CREATE TABLE sdk_property_ref(id INTEGER PRIMARY KEY,source_field_ref TEXT,source_field_name TEXT,source_field_class TEXT,source_owner_type_ref TEXT,source_owner_type_name TEXT,slot_offset TEXT,relation_kind TEXT,target_address TEXT,target_kind TEXT,target_name TEXT,target_class TEXT,target_owner_ref TEXT,target_owner_relation TEXT,target_owner_ancestor_distance INTEGER,target_export_status TEXT,validation_status TEXT,raw_target_status TEXT,evidence_basis_json TEXT);
            CREATE INDEX idx_property_ref_source ON sdk_property_ref(source_field_ref,slot_offset);
        """)
        d37.execute("INSERT INTO sdk_manifest VALUES(1,?,?,?,?)", (
            EXPECTED_CP37_MANIFEST["schema_version"],
            EXPECTED_CP37_MANIFEST["source_sdk_sha256"],
            EXPECTED_CP37_MANIFEST["source_sdk_bytes"],
            EXPECTED_CP37_MANIFEST["property_reference_count"],
        ))
        d37.execute("INSERT INTO sdk_type VALUES(?,?,?,?,?,?,?)", (
            "0x1000", "Owner", "ScriptStruct", "USCRIPTSTRUCT", None, 64, "{}"
        ))
        cp37_meta = {
            "field_class": "ArrayProperty",
            "name": "Array",
            "field_class_descriptor": "0x2000",
            "raw_field_header_hex": raw_header(0x2000),
            "candidate_pointer_values": {"+0x78": "0x5000"},
            "candidate_pointer_targets": [
                {"offset": "+0x78", "address": "0x5000", "status": "FILE_BACKED"}
            ],
        }
        d37.execute("INSERT INTO sdk_field VALUES(?,?,?,?,?,?,?,?,?,?,?)", (
            "0x1100", "Array", "ArrayProperty", "0x1000", None,
            16, 0, "0", 0, 0, json.dumps(cp37_meta, separators=(",", ":"))
        ))
        bool_meta = {
            "field_class": "BoolProperty",
            "name": "bEnabled",
            "field_class_descriptor": "0x2100",
            "raw_field_header_hex": raw_header(0x2100),
            "candidate_pointer_values": {"+0x78": "0x7100", "+0x80": "0x0"},
            "candidate_pointer_targets": [],
        }
        d37.execute("INSERT INTO sdk_field VALUES(?,?,?,?,?,?,?,?,?,?,?)", (
            "0x1104", "bEnabled", "BoolProperty", "0x1000", None,
            1, 0, "0", 0, 0, json.dumps(bool_meta, separators=(",", ":"))
        ))
        d37.execute("INSERT INTO sdk_type VALUES(?,?,?,?,?,?,?)", (
            "0x7000", "SomeObject", "Class", "UCLASS", None, 128, "{}"
        ))
        d37.execute("""
            INSERT INTO sdk_property_ref(
                id,source_field_ref,source_field_name,source_field_class,source_owner_type_ref,
                source_owner_type_name,slot_offset,relation_kind,target_address,target_kind,
                target_name,target_class,target_owner_ref,target_owner_relation,
                target_owner_ancestor_distance,target_export_status,validation_status,
                raw_target_status,evidence_basis_json
            ) VALUES(1,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            "0x1100", "Array", "ArrayProperty", "0x1000", "Owner", "+0x78",
            "REGISTRY_TYPE_REFERENCE", "0x7000", "UOBJECT", "SomeObject", "Class",
            None, None, None, "VERIFIED", "UOBJECT_REGISTRY_TARGET_VERIFIED",
            "UOBJECT_REGISTRY_MATCH", "{}"
        ))
        d37.commit()
        d37.close()

        cp38 = root / "cp38.sqlite"
        d38 = sqlite3.connect(cp38)
        d38.executescript("""
            CREATE TABLE sdk_nested_manifest(singleton INTEGER PRIMARY KEY,schema_version TEXT,cp32_sha256 TEXT,cp37_sha256 TEXT,nested_field_count INTEGER,nested_relation_count INTEGER);
            CREATE TABLE sdk_nested_ffield(address TEXT PRIMARY KEY,field_name TEXT,field_class TEXT,owner_parent_field_ref TEXT,next_field_ref TEXT,owner_tag INTEGER,name_match INTEGER,source_metadata_json TEXT);
            CREATE TABLE sdk_nested_ffield_relation(parent_field_ref TEXT,slot_offset TEXT,nested_field_ref TEXT,parent_field_name TEXT,parent_field_class TEXT,nested_field_name TEXT,nested_field_class TEXT,name_rule_expected TEXT,name_rule_match INTEGER,validation_status TEXT,PRIMARY KEY(parent_field_ref,slot_offset));
            CREATE INDEX idx_nested_field_name ON sdk_nested_ffield(field_name COLLATE NOCASE);
        """)
        d38.execute("INSERT INTO sdk_nested_manifest VALUES(1,?,?,?,?,?)", (
            EXPECTED_CP38_MANIFEST["schema_version"],
            EXPECTED_CP38_MANIFEST["cp32_sha256"],
            EXPECTED_CP38_MANIFEST["cp37_sha256"], 1, 1
        ))
        slots = []
        for offset in range(0x48, 0x90, 8):
            if offset == 0x70:
                target = {
                    "va": "0xB000", "name": "DeliberateMismatch", "class_type": "Class",
                    "class_name": "Class", "outer_name": "Package", "index": 13,
                }
                address, status = "0xA000", "FILE_BACKED"
            elif offset == 0x78:
                target = {
                    "va": "0x9000", "name": "Default__Owner", "class_type": "Class",
                    "class_name": "Class", "outer_name": "Package", "index": 12,
                }
                address, status = "0x9000", "FILE_BACKED"
            else:
                target = None
                address, status = "0x0", "NULL"
            slots.append({
                "offset": "+0x%X" % offset,
                "address": address,
                "status": status,
                "uobject": target,
            })
        cp38_meta = {
            "field_name": "InnerBool",
            "field_class": "BoolProperty",
            "field_class_descriptor": "0x3000",
            "raw_field_header_hex": raw_header(0x3000),
            "owner_tag": 0,
            "owner_parent_field_ref": "0x1100",
            "extension_read_status": "OK",
            "pointer_slots_raw": slots,
        }
        d38.execute("INSERT INTO sdk_nested_ffield VALUES(?,?,?,?,?,?,?,?)", (
            "0x5000", "InnerBool", "BoolProperty", "0x1100", None, 0, 1,
            json.dumps(cp38_meta, separators=(",", ":"))
        ))
        d38.execute("INSERT INTO sdk_nested_ffield_relation VALUES(?,?,?,?,?,?,?,?,?,?)", (
            "0x1100", "+0x78", "0x5000", "Array", "ArrayProperty",
            "InnerBool", "BoolProperty", "Inner", 1,
            "FFIELD_SIGNATURE_AND_OWNER_TAG0_PARENT_VERIFIED"
        ))
        d38.commit()
        d38.close()

        lines = []
        cp37_result = inspect_cp37(lines, cp37)
        counts37 = cp37_result["counts"]
        counts38 = inspect_cp38(
            lines, cp38, cp37_result["path"],
            set(cp37_result["canonical_field_addresses"])
        )["counts"]
        report = "\n".join(lines)
        require(counts37 == {"sdk_type": 2, "sdk_field": 2, "sdk_property_ref": 1},
                "CP37 fixture integration counts mismatch")
        require(counts38 == {"sdk_nested_ffield": 1, "sdk_nested_ffield_relation": 1},
                "CP38 fixture integration counts mismatch")
        require("CP38_NESTED_UOBJECT_RAW_VA_CONTRACT" in report,
                "nested UObject raw-va contract report missing")
        require("RAW_VA_MATCH_COMPLETE_IDENTITY" in report,
                "valid nested UObject raw-va match not recognized")
        require("RAW_VA_MISMATCH" in report,
                "nested UObject raw-va mismatch was not recognized")
        require("CP38_EXPECTED_RELATION class=ArrayProperty slot=+0x78 actual=1 expected=7033 match=False" in report,
                "CP38 expected relation count comparison is not functioning")
        require("CP38_RELATION_CHILD_SET_MATCH=True" in report,
                "nested relation child-set cross-check did not match fixture")
        require("CP37_CANONICAL_OPAQUE class=BoolProperty slot=+0x78 rows=1 unique_values=1 expected=(118, 118) match=False" in report,
                "CP37 canonical opaque versus candidate-target accounting failed")
        require("CP38_RESIDUAL_SLOT_PRESENCE" in report,
                "CP38 residual slot presence report missing")
        for marker in (
            "CP37_COLUMN_VS_METADATA_MISMATCHES",
            "CP37_RAW_HEADER_DESCRIPTOR_CONSISTENCY",
            "CP37_CANDIDATE_POINTER_EXAMPLES",
            "CP37_CANONICAL_OPAQUE",
            "CP37_SDK_TYPE_VS_REGISTRY_REFERENCE_IDENTITY",
            "CP38_COLUMN_VS_METADATA_MISMATCHES",
            "CP38_RAW_HEADER_DESCRIPTOR_CONSISTENCY",
            "CP38_RESIDUAL_POINTER_SLOT_EXAMPLES",
            "CP38_POINTER_DUPLICATE_OFFSETS",
            "CP38_NESTED_UOBJECT_EXAMPLES",
            "CP38_RELATION_EXAMPLES",
        ):
            require(marker in report, f"producer-shaped report integration missing {marker}")

        hash37 = hash_file(cp37)
        hash38 = hash_file(cp38)
        cli_report = root / "cli_integration_report.txt"
        cli_command = [
            sys.executable, "-S", str(pathlib.Path(__file__).resolve()),
            "--cp37", str(cp37), "--cp38", str(cp38), "--report", str(cli_report),
        ]
        cli = subprocess.run(cli_command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
        require(cli.returncode == 0, "full CLI integration failed: " + cli.stdout.decode("utf-8", "replace")[-3000:])
        require(cli_report.is_file(), "full CLI integration did not create its report")
        cli_text = cli_report.read_text(encoding="utf-8")
        require("SCOUT_STATUS=COMPLETE" in cli_text and "CP37_IDENTITY=" in cli_text and "CP38_IDENTITY=" in cli_text,
                "full CLI report is missing final CP37/CP38 contract sections")
        require("CP37_READ_ONLY_INPUT_INTEGRITY=PASS" in cli_text
                and "CP38_READ_ONLY_INPUT_INTEGRITY=PASS" in cli_text,
                "full CLI did not verify both SQLite inputs remained unchanged")
        require(hash_file(cp37) == hash37 and hash_file(cp38) == hash38,
                "full CLI integration modified one of its SQLite inputs")
    print("CP70_SQLITE_RECON_SELF_TESTS=PASS")
    print("CP70_SQLITE_RECON_SELF_TEST_CASES=9")


def main():
    parser = argparse.ArgumentParser(
        description="Read-only CP37/CP38 SQLite schema and real metadata reconnaissance"
    )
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
    require(not report.exists(), f"Refusing to overwrite existing report: {report}")
    lines = [
        "SILVER PALACE CP70 INPUT CONTRACT RECONNAISSANCE",
        "MODE=CP37_CP38_SQLITE_READ_ONLY",
        "PURPOSE=DISCOVER_ACTUAL_SCHEMA_AND_JSON_CONTRACT_BEFORE_MAIN_ANALYZER",
        "NO_DATABASE_WRITES=YES",
        "NO_CORE_READS=YES",
        "NO_IDA_ACCESS=YES",
        "NO_LIVE_PROCESS_ACCESS=YES",
        "NO_GAME_MEMORY_WRITES=YES",
        "RESIDUAL_CLASSES=" + json.dumps(RESIDUAL_CLASSES, sort_keys=True),
        "",
    ]
    cp37 = inspect_cp37(lines, args.cp37)
    emit(lines, "")
    cp38 = inspect_cp38(lines, args.cp38, cp37["path"], set(cp37["canonical_field_addresses"]))
    emit(lines, "")
    emit(lines, "--- READ-ONLY INPUT INTEGRITY AFTER RECONNAISSANCE ---")
    verify_readonly_input_unchanged(lines, "CP37", cp37)
    verify_readonly_input_unchanged(lines, "CP38", cp38)
    emit(lines, "")
    emit(lines, "--- INPUT CONTRACT SUMMARY ---")
    emit(lines, f"CP37_IDENTITY={json.dumps(cp37, sort_keys=True)}")
    emit(lines, f"CP38_IDENTITY={json.dumps(cp38, sort_keys=True)}")
    for label, item, expected in (
        ("CP37", cp37, EXPECTED_COUNTS["CP37"]),
        ("CP38", cp38, EXPECTED_COUNTS["CP38"]),
    ):
        for table, count in expected.items():
            actual = item["counts"].get(table)
            emit(lines, f"{label}_EXPECTED_COUNT {table} actual={actual} expected={count} match={actual == count}")
    emit(lines, "SCOUT_STATUS=COMPLETE")
    emit(lines, "NEXT_STEP=REVIEW_THIS_REPORT_AND_FIX_THE_CP70_INPUT_CONTRACT_BEFORE_WRITING_OR_RUNNING_THE_MAIN_ANALYZER")
    report.parent.mkdir(parents=True, exist_ok=True)
    data = "\n".join(lines) + "\n"
    report.write_text(data, encoding="utf-8")
    print(data, end="")
    print(f"CP70_SQLITE_RECON_REPORT={report}")
    print(f"CP70_SQLITE_RECON_REPORT_BYTES={report.stat().st_size}")
    print(f"CP70_SQLITE_RECON_REPORT_SHA256={hash_file(report)}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"CP70_SQLITE_RECON_ERROR={type(exc).__name__}: {exc}", file=sys.stderr)
        raise
