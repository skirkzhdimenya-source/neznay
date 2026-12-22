#!/usr/bin/env python3
import argparse
import collections
import hashlib
import json
import re
import sqlite3
import struct
import sys
import traceback
from pathlib import Path

CP37_BYTES = 998_715_392
CP37_SHA256 = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP38_BYTES = 53_800_960
CP38_SHA256 = "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd"
CP32_BYTES = 15_191_073
CP32_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP37_SIDE_CAR_SHA256 = "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673"
CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
CP38_SCHEMA = "silver-palace-core-sdk-nested-ffield/1"
CP37_COUNTS = {"sdk_type": 40_639, "sdk_field": 132_274, "sdk_property_ref": 234_149}
CP38_COUNTS = {"sdk_nested_ffield": 10_784, "sdk_nested_ffield_relation": 10_784}
UPSTREAM_COMMIT = "57158df66100894d30bfab1ef1050c8ca62b4707"
UPSTREAM_BLOBS = {
    "UnrealType.h": "6390b9fba64668ba1123cc6667759b5e9a5ed885",
    "NameTypes.h": "5d87c755ad6e036c37207175c564bc8f5bacd6c9",
    "ObjectMacros.h": "4356a27f915d034143c55e2be691a0823c7ffdb5",
    "UhtProperty.cs": "222bac7ca0fb06b849a3ffe5d0ff1fcd32e80f84",
    "Property.cpp": "309d43fd659a98057f424c7045c8e6ed9879a910",
    "DataReplication.cpp": "346305269f69fd67463965796120ced62feaa0c7",
    "RepLayout.cpp": "04340381f6c4a13c3739e8ac4ecf9d6aa750916f",
}
REP_NOTIFY_MASK = 1 << 32
CPF_NET_MASK = 1 << 5
FFIELD_OWNER_OFFSET = 0x10
FFIELD_NAME_OFFSET = 0x20
NAMEPOOL_CURRENT_BLOCK = 174
NAMEPOOL_CURRENT_CURSOR = 0x9348
RUN_TAG = "UNSET"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def parse_int(value, label="integer", allow_null=False):
    if value is None:
        if allow_null:
            return None
        raise RuntimeError(f"{label}: null")
    if isinstance(value, bool):
        raise RuntimeError(f"{label}: boolean is not an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            if allow_null:
                return None
            raise RuntimeError(f"{label}: empty")
        try:
            return int(text, 0)
        except ValueError:
            try:
                return int(text, 10)
            except ValueError as exc:
                raise RuntimeError(f"{label}: invalid value {value!r}") from exc
    raise RuntimeError(f"{label}: unsupported type {type(value).__name__}")


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def open_readonly(path, label):
    path = Path(path).expanduser()
    require(path.is_file(), f"{label} database missing: {path}")
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1,
            f"{label} query_only is not enabled")
    integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
    require(integrity == "ok", f"{label} integrity_check failed: {integrity}")
    return db, path


def verify_table_columns(db, table, expected, label):
    require(table.isidentifier(), f"{label}: unsafe table identifier")
    rows = db.execute(f"PRAGMA table_info({table})").fetchall()
    actual = [row["name"] for row in rows]
    require(actual == expected,
            f"{label} schema mismatch: actual={actual!r}; expected={expected!r}")
    return actual


def verify_input(path, expected_bytes, expected_sha, label):
    actual_bytes = path.stat().st_size
    require(actual_bytes == expected_bytes,
            f"{label} bytes mismatch: {actual_bytes} != {expected_bytes}")
    actual_sha = sha256_file(path)
    require(actual_sha == expected_sha,
            f"{label} SHA-256 mismatch: {actual_sha} != {expected_sha}")
    return actual_sha


def load_manifest(db, label):
    if label == "CP37":
        manifest = db.execute(
            "SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count "
            "FROM sdk_manifest WHERE singleton=1"
        ).fetchone()
        require(manifest is not None, "CP37 manifest missing")
        expected = (CP37_SCHEMA, CP32_SHA256, CP32_BYTES, CP37_COUNTS["sdk_property_ref"])
        require(tuple(manifest) == expected, f"CP37 manifest mismatch: {tuple(manifest)!r}")
        counts = {
            "sdk_type": db.execute("SELECT COUNT(*) FROM sdk_type").fetchone()[0],
            "sdk_field": db.execute("SELECT COUNT(*) FROM sdk_field").fetchone()[0],
            "sdk_property_ref": db.execute("SELECT COUNT(*) FROM sdk_property_ref").fetchone()[0],
        }
        require(counts == CP37_COUNTS, f"CP37 counts mismatch: {counts!r}")
        return dict(manifest), counts

    manifest = db.execute(
        "SELECT schema_version,cp32_sha256,cp37_sha256,nested_field_count,nested_relation_count "
        "FROM sdk_nested_manifest WHERE singleton=1"
    ).fetchone()
    require(manifest is not None, "CP38 manifest missing")
    expected = (CP38_SCHEMA, CP32_SHA256, CP37_SIDE_CAR_SHA256,
                CP38_COUNTS["sdk_nested_ffield"], CP38_COUNTS["sdk_nested_ffield_relation"])
    require(tuple(manifest) == expected, f"CP38 manifest mismatch: {tuple(manifest)!r}")
    counts = {
        "sdk_nested_ffield": db.execute("SELECT COUNT(*) FROM sdk_nested_ffield").fetchone()[0],
        "sdk_nested_ffield_relation": db.execute(
            "SELECT COUNT(*) FROM sdk_nested_ffield_relation"
        ).fetchone()[0],
    }
    require(counts == CP38_COUNTS, f"CP38 counts mismatch: {counts!r}")
    return dict(manifest), counts


def json_dict(value, label):
    try:
        result = json.loads(value)
    except Exception as exc:
        raise RuntimeError(f"{label} JSON invalid: {exc}") from exc
    require(isinstance(result, dict), f"{label} JSON is not an object")
    return result


def bytes_from_hex(value, label, expected_length=None):
    require(isinstance(value, str), f"{label}: hex string missing")
    try:
        raw = bytes.fromhex(value)
    except ValueError as exc:
        raise RuntimeError(f"{label}: invalid hex: {exc}") from exc
    if expected_length is not None:
        require(len(raw) == expected_length,
                f"{label}: byte length {len(raw)} != {expected_length}")
    return raw


def fname_pair(raw, offset, label):
    require(len(raw) >= offset + 8, f"{label}: raw header too short for FName at +0x{offset:X}")
    return struct_pair(raw[offset:offset + 8])


def struct_pair(raw8):
    require(len(raw8) == 8, "FName pair must be exactly eight bytes")
    return (int.from_bytes(raw8[:4], "little"), int.from_bytes(raw8[4:], "little"))


def metadata_pair(meta, id_key, second_key, label):
    entry_id = parse_int(meta.get(id_key), f"{label}.{id_key}")
    second = parse_int(meta.get(second_key), f"{label}.{second_key}")
    require(0 <= entry_id <= 0xFFFFFFFF, f"{label}: FName ID outside uint32")
    require(0 <= second <= 0xFFFFFFFF, f"{label}: FName second word outside uint32")
    return (entry_id, second)


def decode_name_id_candidate(entry_id):
    block_index = (entry_id >> 16) & 0xFFFF
    offset_units = entry_id & 0xFFFF
    offset_bytes = offset_units * 2
    in_known_block_range = block_index <= NAMEPOOL_CURRENT_BLOCK
    active_cursor_ok = block_index != NAMEPOOL_CURRENT_BLOCK or offset_bytes < NAMEPOOL_CURRENT_CURSOR
    return {
        "block_index": block_index,
        "offset_units": offset_units,
        "offset_bytes": offset_bytes,
        "within_observed_block_index_range": in_known_block_range,
        "within_active_block_cursor": active_cursor_ok,
    }


def verify_upstream_sources(directory):
    directory = Path(directory)
    expected_markers = {
        "UnrealType.h": [
            re.compile(r"\bFName\s+RepNotifyFunc\s*;"),
            re.compile(r"\bFProperty\s*:\s*public\s+FField"),
            re.compile(r"\bFProperty\s*\*\s*PostConstructLinkNext"),
        ],
        "NameTypes.h": [
            re.compile(r"struct\s+FNameEntryId"),
            re.compile(r"class\s+FName"),
            re.compile(r"FNameEntryId\s+ComparisonIndex"),
        ],
        "ObjectMacros.h": [
            re.compile(r"CPF_RepNotify\s*=\s*0x0000000100000000"),
            re.compile(r"CPF_Net\s*=\s*0x0000000000000020"),
        ],
        "UhtProperty.cs": [
            re.compile(r"RepNotifyFuncUTF8.*property\.RepNotifyName"),
        ],
        "Property.cpp": [
            re.compile(r"Ar\s*<<\s*RepNotifyFunc\s*;"),
            re.compile(r"RepNotifyFunc\s*=\s*Source\.RepNotifyFunc\s*;"),
        ],
        "DataReplication.cpp": [
            re.compile(r"HasAnyPropertyFlags\(CPF_RepNotify\)"),
            re.compile(r"FindFunctionChecked\(Property->RepNotifyFunc\)"),
        ],
        "RepLayout.cpp": [
            re.compile(r"FindFunction\(RepProperty->RepNotifyFunc\)"),
        ],
    }
    results = {}
    for filename, markers in expected_markers.items():
        path = directory / filename
        require(path.is_file(), f"Pinned source file missing: {filename}")
        content = path.read_text(encoding="utf-8")
        missing = [rx.pattern for rx in markers if not rx.search(content)]
        require(not missing, f"{filename}: required source contract markers missing: {missing!r}")
        results[filename] = {"bytes": path.stat().st_size, "markers": len(markers)}
    return results


def validate_field_header(meta, field_class, address, nested=False):
    raw = bytes_from_hex(meta.get("raw_field_header_hex"),
                         f"FField raw header {address}", 0x30)
    actual = fname_pair(raw, FFIELD_NAME_OFFSET, f"FField {address}")
    if nested:
        saved = metadata_pair(meta, "field_name_id", "field_name_number", f"nested {address}")
    else:
        saved = metadata_pair(meta, "name_entry_id", "name_number_raw", f"canonical {address}")
    require(actual == saved,
            f"FField Name/header mismatch at {address} ({field_class}): raw={actual!r} saved={saved!r}")
    return raw, actual


def read_repnotify_qword(meta, address, nested=False):
    if nested:
        extension = bytes_from_hex(meta.get("raw_extension_0x30_to_0x8F_hex"),
                                   f"nested extension {address}", 0x60)
        return int.from_bytes(extension[0x68 - 0x30:0x70 - 0x30], "little"), extension
    extension = bytes_from_hex(meta.get("raw_extension_0x30_to_0x8F_hex"),
                               f"canonical extension {address}", 0x60)
    qword = int.from_bytes(extension[0x68 - 0x30:0x70 - 0x30], "little")
    pointers = meta.get("candidate_pointer_values")
    require(isinstance(pointers, dict),
            f"canonical {address}: candidate_pointer_values missing")
    candidate = pointers.get("+0x68")
    if candidate is not None:
        require(parse_int(candidate, f"{address} candidate +0x68") == qword,
                f"canonical {address}: +0x68 raw extension and pointer candidate differ")
    return qword, extension


def resolve_root_owner(field_address, canonical_owner, nested_parent):
    current = field_address
    seen = set()
    for _ in range(64):
        if current in seen:
            return None, "PARENT_CYCLE"
        seen.add(current)
        if current in canonical_owner:
            return canonical_owner[current], "CANONICAL_OWNER"
        parent = nested_parent.get(current)
        if parent is None:
            return None, "PARENT_NOT_IN_CP37_CP38"
        current = parent
    return None, "PARENT_DEPTH_LIMIT"


def owner_ancestry(owner_address, super_by_address):
    result = []
    visited = set()
    current = owner_address
    for _ in range(128):
        if current is None or current in visited:
            break
        visited.add(current)
        result.append(current)
        current = super_by_address.get(current)
    return result


def classify_matches(matches, ancestry):
    if not matches:
        return "NO_EXPORTED_UFUNCTION_NAME_MATCH"
    owner_set = set(ancestry)
    direct = [item for item in matches if item["outer"] == ancestry[0]]
    inherited = [item for item in matches if item["outer"] in owner_set and item["outer"] != ancestry[0]]
    unrelated = [item for item in matches if item["outer"] not in owner_set]
    if direct:
        return "DIRECT_OWNER_UFUNCTION_MATCH" if len(direct) == 1 else "DIRECT_OWNER_AMBIGUOUS"
    if inherited:
        return "INHERITED_OWNER_UFUNCTION_MATCH" if len(inherited) == 1 else "INHERITED_OWNER_AMBIGUOUS"
    if unrelated:
        return "GLOBAL_NAME_MATCH_OTHER_OWNER"
    return "UFUNCTION_NAME_MATCH_WITHOUT_OUTER"


def audit_database(db37, db38, upstream_info):
    verify_table_columns(db37, "sdk_type", [
        "address", "name", "object_class", "source_category", "super_struct_ref",
        "properties_size_candidate", "source_metadata_json",
    ], "CP37 sdk_type")
    verify_table_columns(db37, "sdk_field", [
        "address", "field_name", "field_class", "owner_type_ref", "next_field_ref",
        "element_size_candidate", "value_34_raw", "flags_38_raw_candidate",
        "value_40_raw", "offset_internal_candidate", "source_metadata_json",
    ], "CP37 sdk_field")
    verify_table_columns(db38, "sdk_nested_ffield", [
        "address", "field_name", "field_class", "owner_parent_field_ref", "next_field_ref",
        "owner_tag", "name_match", "source_metadata_json",
    ], "CP38 sdk_nested_ffield")
    verify_table_columns(db38, "sdk_nested_ffield_relation", [
        "parent_field_ref", "slot_offset", "nested_field_ref", "parent_field_name",
        "parent_field_class", "nested_field_name", "nested_field_class",
        "name_rule_expected", "name_rule_match", "validation_status",
    ], "CP38 sdk_nested_ffield_relation")
    type_rows = db37.execute(
        "SELECT address,name,object_class,source_category,super_struct_ref,source_metadata_json "
        "FROM sdk_type ORDER BY address"
    ).fetchall()
    field_rows = db37.execute(
        "SELECT address,field_name,field_class,owner_type_ref,flags_38_raw_candidate,source_metadata_json "
        "FROM sdk_field ORDER BY address"
    ).fetchall()
    nested_rows = db38.execute(
        "SELECT address,field_name,field_class,owner_parent_field_ref,owner_tag,source_metadata_json "
        "FROM sdk_nested_ffield ORDER BY address"
    ).fetchall()
    relations = db38.execute(
        "SELECT parent_field_ref,slot_offset,nested_field_ref,validation_status "
        "FROM sdk_nested_ffield_relation ORDER BY parent_field_ref,slot_offset"
    ).fetchall()

    require(len(type_rows) == CP37_COUNTS["sdk_type"], "sdk_type row count mismatch in audit")
    require(len(field_rows) == CP37_COUNTS["sdk_field"], "sdk_field row count mismatch in audit")
    require(len(nested_rows) == CP38_COUNTS["sdk_nested_ffield"], "nested FField row count mismatch")
    require(len(relations) == CP38_COUNTS["sdk_nested_ffield_relation"], "nested relation row count mismatch")

    type_by_address = {}
    super_by_address = {}
    function_by_name_pair = collections.defaultdict(list)
    type_name_raw_pairs = {}
    outer_resolved = 0
    function_rows = 0
    for row in type_rows:
        address = row["address"]
        require(address not in type_by_address, f"duplicate sdk_type address {address}")
        meta = json_dict(row["source_metadata_json"], f"sdk_type {address}")
        raw_header = bytes_from_hex(meta.get("raw_header_hex"), f"sdk_type header {address}", 0x60)
        pair = fname_pair(raw_header, 0x18, f"sdk_type {address}")
        outer_meta = meta.get("outer")
        outer = None
        if isinstance(outer_meta, dict) and outer_meta.get("address") is not None:
            outer = str(outer_meta["address"])
            outer_resolved += 1
        super_ref = row["super_struct_ref"]
        super_by_address[address] = super_ref
        item = {
            "address": address, "name": row["name"], "object_class": row["object_class"],
            "source_category": row["source_category"], "outer": outer,
            "name_pair": pair,
        }
        type_by_address[address] = item
        type_name_raw_pairs[address] = pair
        if row["source_category"] == "UFUNCTION":
            function_rows += 1
            function_by_name_pair[pair].append(item)

    canonical_owner = {}
    nested_parent = {}
    class_histogram = collections.Counter()
    owner_category_histogram = collections.Counter()
    flags_histogram = collections.Counter()
    pointer_nonzero_histogram = collections.Counter()
    repnotify_flags_by_class = collections.Counter()
    net_flags_by_class = collections.Counter()
    source_pointer_matches = 0
    source_pointer_missing = 0
    header_name_validated = 0
    repnotify_present = 0
    repnotify_zero = 0
    flagged_zero = []
    unflagged_nonzero = []
    name_id_range_invalid = 0
    name_id_range_checked = 0
    function_match_histogram = collections.Counter()
    global_function_name_matches = 0
    direct_matches = 0
    inherited_matches = 0
    unrelated_matches = 0
    unresolved_matches = 0
    ambiguous_matches = 0
    net_and_repnotify = 0
    repnotify_without_net = 0
    repnotify_examples = []
    unresolved_examples = []
    class_payload = collections.Counter()
    canonical_count = 0
    nested_count = 0
    failures = []

    for row in field_rows:
        address = row["address"]
        field_class = row["field_class"]
        meta = json_dict(row["source_metadata_json"], f"canonical FField {address}")
        _, field_name_pair = validate_field_header(meta, field_class, address, nested=False)
        header_name_validated += 1
        saved_name = row["field_name"]
        if not saved_name:
            failures.append((address, "CANONICAL_FIELD_NAME_MISSING"))
        owner = row["owner_type_ref"]
        require(owner in type_by_address, f"canonical {address}: owner type missing {owner}")
        canonical_owner[address] = owner
        owner_category_histogram[type_by_address[owner]["source_category"]] += 1
        class_histogram[("CANONICAL", field_class)] += 1
        class_payload[(field_class, "CANONICAL")] += 1
        qword, extension = read_repnotify_qword(meta, address, nested=False)
        flags = parse_int(row["flags_38_raw_candidate"], f"canonical flags +0x38 {address}")
        flags_from_extension = int.from_bytes(extension[0x08:0x10], "little")
        require(flags == flags_from_extension,
                f"canonical {address}: saved +0x38 candidate does not match raw extension")
        flags_histogram[("CANONICAL", bool(flags & REP_NOTIFY_MASK))] += 1
        repnotify_flag = bool(flags & REP_NOTIFY_MASK)
        net_flag = bool(flags & CPF_NET_MASK)
        if repnotify_flag:
            repnotify_flags_by_class[field_class] += 1
        if net_flag:
            net_flags_by_class[field_class] += 1
        if repnotify_flag and net_flag:
            net_and_repnotify += 1
        if repnotify_flag and not net_flag:
            repnotify_without_net += 1
        pointer_nonzero_histogram[(field_class, "NONZERO" if qword else "ZERO")] += 1
        if qword:
            repnotify_present += 1
            pair = struct_pair(qword.to_bytes(8, "little"))
            decoded = decode_name_id_candidate(pair[0])
            name_id_range_checked += 1
            if (not decoded["within_observed_block_index_range"] or
                    not decoded["within_active_block_cursor"]):
                name_id_range_invalid += 1
            if repnotify_flag:
                pass
            else:
                unflagged_nonzero.append({"address": address, "name": saved_name,
                                          "field_class": field_class, "qword": f"0x{qword:016X}"})
            if len(repnotify_examples) < 80:
                repnotify_examples.append({
                    "field": address, "field_name": saved_name, "field_class": field_class,
                    "owner": owner, "repnotify_flag": repnotify_flag, "net_flag": net_flag,
                    "fname_id": f"0x{pair[0]:08X}", "second_word_raw": f"0x{pair[1]:08X}",
                    "block": decoded["block_index"], "offset_bytes": f"0x{decoded['offset_bytes']:X}",
                })
        else:
            repnotify_zero += 1
            if repnotify_flag:
                flagged_zero.append({"address": address, "name": saved_name, "field_class": field_class,
                                     "owner": owner, "flags": f"0x{flags:016X}"})

    for row in nested_rows:
        address = row["address"]
        field_class = row["field_class"]
        meta = json_dict(row["source_metadata_json"], f"nested FField {address}")
        _, name_pair = validate_field_header(meta, field_class, address, nested=True)
        header_name_validated += 1
        nested_count += 1
        nested_parent[address] = row["owner_parent_field_ref"]
        class_histogram[("NESTED", field_class)] += 1
        class_payload[(field_class, "NESTED")] += 1
        require(row["owner_tag"] == 0, f"nested {address}: Owner tag is not zero")
        qword, extension = read_repnotify_qword(meta, address, nested=True)
        flags = int.from_bytes(extension[0x08:0x10], "little")
        flags_histogram[("NESTED", bool(flags & REP_NOTIFY_MASK))] += 1
        repnotify_flag = bool(flags & REP_NOTIFY_MASK)
        net_flag = bool(flags & CPF_NET_MASK)
        if repnotify_flag:
            repnotify_flags_by_class[field_class] += 1
        if net_flag:
            net_flags_by_class[field_class] += 1
        if repnotify_flag and net_flag:
            net_and_repnotify += 1
        if repnotify_flag and not net_flag:
            repnotify_without_net += 1
        pointer_nonzero_histogram[(field_class, "NONZERO" if qword else "ZERO")] += 1
        if qword:
            repnotify_present += 1
            pair = struct_pair(qword.to_bytes(8, "little"))
            decoded = decode_name_id_candidate(pair[0])
            name_id_range_checked += 1
            if (not decoded["within_observed_block_index_range"] or
                    not decoded["within_active_block_cursor"]):
                name_id_range_invalid += 1
            if not repnotify_flag:
                unflagged_nonzero.append({"address": address, "name": row["field_name"],
                                          "field_class": field_class, "qword": f"0x{qword:016X}"})
            if len(repnotify_examples) < 80:
                repnotify_examples.append({
                    "field": address, "field_name": row["field_name"], "field_class": field_class,
                    "owner_parent": row["owner_parent_field_ref"], "repnotify_flag": repnotify_flag,
                    "net_flag": net_flag, "fname_id": f"0x{pair[0]:08X}",
                    "second_word_raw": f"0x{pair[1]:08X}", "block": decoded["block_index"],
                    "offset_bytes": f"0x{decoded['offset_bytes']:X}",
                })
        else:
            repnotify_zero += 1
            if repnotify_flag:
                flagged_zero.append({"address": address, "name": row["field_name"],
                                     "field_class": field_class, "flags": f"0x{flags:016X}"})

    require(header_name_validated == len(field_rows) + len(nested_rows),
            "FField name/header cross-check population mismatch")
    canonical_count = len(field_rows)
    require(nested_count == len(nested_rows), "nested processing count mismatch")

    require(set(canonical_owner).isdisjoint(set(nested_parent)),
            "Canonical and nested FField address sets overlap")
    relation_children = set()
    relation_keys = set()
    for rel in relations:
        key = (rel["parent_field_ref"], rel["slot_offset"])
        require(key not in relation_keys, f"duplicate CP38 relation {key!r}")
        relation_keys.add(key)
        require(rel["validation_status"] == "FFIELD_SIGNATURE_AND_OWNER_TAG0_PARENT_VERIFIED",
                f"CP38 relation validation status changed at {key!r}")
        child = rel["nested_field_ref"]
        require(nested_parent.get(child) == rel["parent_field_ref"],
                f"CP38 relation parent does not match nested Owner at {key!r}")
        relation_children.add(child)
    require(relation_children == set(nested_parent),
            "CP38 nested fields and validated relation child set differ")

    nested_owner_resolution = collections.Counter()
    all_field_addresses = set(canonical_owner) | set(nested_parent)
    for address in nested_parent:
        owner, status = resolve_root_owner(address, canonical_owner, nested_parent)
        nested_owner_resolution[status] += 1
        if owner is None:
            failures.append((address, f"NESTED_ROOT_OWNER_{status}"))

    # Resolve each nonzero +0x68 FName pair only against exported UFunction objects.
    field_records = []
    for row in field_rows:
        meta = json_dict(row["source_metadata_json"], f"canonical FField target pass {row['address']}")
        qword, _ = read_repnotify_qword(meta, row["address"], nested=False)
        if not qword:
            continue
        pair = struct_pair(qword.to_bytes(8, "little"))
        field_records.append((row["address"], row["field_name"], row["field_class"], row["owner_type_ref"], pair))
    for row in nested_rows:
        meta = json_dict(row["source_metadata_json"], f"nested FField target pass {row['address']}")
        qword, _ = read_repnotify_qword(meta, row["address"], nested=True)
        if not qword:
            continue
        owner, status = resolve_root_owner(row["address"], canonical_owner, nested_parent)
        if owner is not None:
            field_records.append((row["address"], row["field_name"], row["field_class"], owner,
                                  struct_pair(qword.to_bytes(8, "little"))))

    for address, field_name, field_class, owner, pair in field_records:
        matches = function_by_name_pair.get(pair, [])
        global_function_name_matches += int(bool(matches))
        ancestry = owner_ancestry(owner, super_by_address) if owner else []
        classification = classify_matches(matches, ancestry) if ancestry else (
            "OWNER_UNRESOLVED_WITH_GLOBAL_MATCH" if matches else "OWNER_AND_FUNCTION_UNRESOLVED"
        )
        function_match_histogram[classification] += 1
        if classification.startswith("DIRECT_OWNER"):
            direct_matches += 1
        elif classification.startswith("INHERITED_OWNER"):
            inherited_matches += 1
        elif classification.startswith("GLOBAL_NAME"):
            unrelated_matches += 1
        elif classification.startswith("NO_EXPORTED") or classification == "OWNER_AND_FUNCTION_UNRESOLVED":
            unresolved_matches += 1
        elif classification.endswith("AMBIGUOUS"):
            ambiguous_matches += 1
        if len(unresolved_examples) < 40 and classification in {
            "NO_EXPORTED_UFUNCTION_NAME_MATCH", "GLOBAL_NAME_MATCH_OTHER_OWNER",
            "DIRECT_OWNER_AMBIGUOUS", "INHERITED_OWNER_AMBIGUOUS",
            "OWNER_UNRESOLVED_WITH_GLOBAL_MATCH", "OWNER_AND_FUNCTION_UNRESOLVED"
        }:
            unresolved_examples.append({
                "field": address, "field_name": field_name, "field_class": field_class,
                "owner": owner, "fname_id": f"0x{pair[0]:08X}",
                "second_word_raw": f"0x{pair[1]:08X}", "classification": classification,
                "candidate_functions": [
                    {"address": item["address"], "name": item["name"], "outer": item["outer"]}
                    for item in matches[:8]
                ],
            })

    total_rows = canonical_count + nested_count
    nonzero_flagged = repnotify_present - len(unflagged_nonzero)
    report = [
        "SILVER PALACE FPROPERTY +0x68 REPNOTIFY FNAME AUDIT — CP66",
        f"CP66_TAG={RUN_TAG}",
        "ROADMAP_ITEM=2_FField_FProperty",
        "SCOPE=READ_ONLY_CP37_CP38_SQLITE_ONLY",
        "CORE_READS=0",
        "NEW_CORE_CAPTURE=NO",
        "LIVE_PROCESS_ACCESS=NO",
        "IDA_ACCESS=NO",
        "GAME_MEMORY_WRITES=NO",
        "DATABASE_WRITES=NO",
        f"UPSTREAM_COMMIT={UPSTREAM_COMMIT}",
        f"UPSTREAM_SOURCE_CONTRACTS={json.dumps(upstream_info, sort_keys=True)}",
        f"CP37_COUNTS={CP37_COUNTS!r}",
        f"CP38_COUNTS={CP38_COUNTS!r}",
        "",
        "CAPTURED_POPULATION_AND_FNAME_HEADER_CROSSCHECK",
        f"CANONICAL_FFIELDS={canonical_count}",
        f"NESTED_FFIELDS={nested_count}",
        f"TOTAL_FFIELDS={total_rows}",
        f"Ffield_NAME_HEADER_PAIR_MATCHES={header_name_validated}/{total_rows}",
        "FFIELD_NAME_OFFSET=+0x20; FFIELD_OWNER_OFFSET=+0x10 (not an FName)",
        f"CP38_VALIDATED_RELATION_ROWS={len(relations)}",
        f"NESTED_ROOT_OWNER_RESOLUTION={dict(nested_owner_resolution)!r}",
        "",
        "PINNED_SOURCE_MEMBER_SEMANTICS",
        "FProperty::RepNotifyFunc is declared as FName after the four FProperty link members in UnrealType.h.",
        "UHT writes RepNotifyFuncUTF8 from RepNotifyName; Property.cpp serializes and copies RepNotifyFunc.",
        "DataReplication.cpp checks CPF_RepNotify before resolving Property->RepNotifyFunc; RepLayout.cpp resolves the same FName.",
        "The pinned upstream declarations do not alone prove that the target fork preserves the same physical offset.",
        "CAPTURED_SLOT_TESTED=field-relative +0x68, sourced from raw CP37/CP38 extension bytes, not followed as a pointer.",
        "",
        "CPF_REPNOTIFY FLAG CORRELATION",
        f"CPF_REPNOTIFY_MASK=0x{REP_NOTIFY_MASK:016X}",
        f"CPF_NET_MASK=0x{CPF_NET_MASK:016X}",
        f"REPNOTIFY_FLAGGED_ROWS={sum(v for (kind, flag), v in flags_histogram.items() if flag)}",
        f"REPNOTIFY_NONZERO_FNAME_ROWS={repnotify_present}",
        f"REPNOTIFY_ZERO_FNAME_ROWS={repnotify_zero}",
        f"FLAGGED_WITH_ZERO_FNAME={len(flagged_zero)}",
        f"NONZERO_FNAME_WITHOUT_REPNOTIFY_FLAG={len(unflagged_nonzero)}",
        f"CPF_NET_AND_REPNOTIFY_ROWS={net_and_repnotify}",
        f"CPF_REPNOTIFY_WITHOUT_CPF_NET_ROWS={repnotify_without_net}",
        f"FLAGGED_ZERO_EXAMPLES={json.dumps(flagged_zero[:40], ensure_ascii=False, sort_keys=True)}",
        f"UNFLAGGED_NONZERO_EXAMPLES={json.dumps(unflagged_nonzero[:40], ensure_ascii=False, sort_keys=True)}",
        "",
        "FNAME_ENTRY_ID CANDIDATE RANGE CHECK",
        f"NONZERO_FNAME_ID_COUNT={name_id_range_checked}",
        f"ID_OUTSIDE_OBSERVED_BLOCK_OR_CURSOR_RANGE={name_id_range_invalid}",
        f"NAMEPOOL_CURRENT_BLOCK_CANDIDATE={NAMEPOOL_CURRENT_BLOCK}",
        f"NAMEPOOL_CURRENT_CURSOR_CANDIDATE=0x{NAMEPOOL_CURRENT_CURSOR:X}",
        "ID_FORMULA=BlockIndex=EntryId>>16; OffsetBytes=(EntryId&0xFFFF)*2; confirmed only as high-confidence snapshot candidate for sampled IDs.",
        "The +0x68 second uint32 is retained as RAW; this audit does not name it Number or DisplayIndex.",
        "",
        "EXPORTED UFUNCTION NAME / OUTER MATCHING",
        f"EXPORTED_UFUNCTION_ROWS={function_rows}",
        f"FUNCTION_NAME_GLOBAL_MATCHES={global_function_name_matches}",
        f"DIRECT_OWNER_UFUNCTION_MATCHES={direct_matches}",
        f"INHERITED_OWNER_UFUNCTION_MATCHES={inherited_matches}",
        f"GLOBAL_NAME_MATCH_OTHER_OWNER={unrelated_matches}",
        f"FUNCTION_NAME_UNRESOLVED={unresolved_matches}",
        f"FUNCTION_NAME_AMBIGUOUS={ambiguous_matches}",
        f"FUNCTION_MATCH_CLASSIFICATION_HISTOGRAM={dict(sorted(function_match_histogram.items()))!r}",
        f"FUNCTION_UNRESOLVED_OR_AMBIGUOUS_EXAMPLES={json.dumps(unresolved_examples, ensure_ascii=False, sort_keys=True)}",
        "",
        "FIELDCLASS COVERAGE",
        f"FIELDCLASS_POPULATION={dict(sorted((f'{kind}:{fc}', n) for (kind, fc), n in class_histogram.items()))!r}",
        f"REPNOTIFY_FLAGS_BY_FIELDCLASS={dict(sorted(repnotify_flags_by_class.items()))!r}",
        f"CPF_NET_FLAGS_BY_FIELDCLASS={dict(sorted(net_flags_by_class.items()))!r}",
        f"PLUS_0X68_ZERO_NONZERO_BY_FIELDCLASS={dict(sorted(((fc, state), n) for (fc, state), n in pointer_nonzero_histogram.items()))!r}",
        "",
        "INTERPRETATION",
        "CP66 validates saved FField-name ID/second-word pairs against the raw FField header at +0x20; +0x10 is the Owner pointer, not FName.",
        "The +0x68 value is treated as an opaque 64-bit FName candidate; only its low uint32 is tested against saved FNameEntryId-based UFunction identities.",
        "UFunction matches are classified using exact Name pair plus direct owner / super-struct ancestry. No FunctionFlags, ParmsSize or UFunction physical layout is inspected.",
        "REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED",
        "FNAME_SECOND_WORD_STATUS=RAW_UNINTERPRETED",
        "FNAMEPOOL_FULL_LAYOUT_STATUS=NOT_VALIDATED",
        "FPropertyLayoutValidated=NO",
        "UFUNCTION_STAGE_STARTED=NO",
        f"CP66_FAILURE_ROWS={len(failures)}",
        f"CP66_FAILURE_EXAMPLES={json.dumps(failures[:50], ensure_ascii=False, sort_keys=True)}",
        "CP66_CONSISTENCY_STATUS=PASS" if not failures else "CP66_CONSISTENCY_STATUS=FAIL",
        "CP66_STATUS=FPROPERTY_PLUS0X68_REPNOTIFY_FNAME_AUDIT_COMPLETE",
    ]
    return report, {
        "canonical": canonical_count,
        "nested": nested_count,
        "total": total_rows,
        "header_matches": header_name_validated,
        "repnotify_flagged": sum(v for (kind, flag), v in flags_histogram.items() if flag),
        "repnotify_nonzero": repnotify_present,
        "flagged_zero": len(flagged_zero),
        "unflagged_nonzero": len(unflagged_nonzero),
        "direct": direct_matches,
        "inherited": inherited_matches,
        "global_other": unrelated_matches,
        "unresolved": unresolved_matches,
        "ambiguous": ambiguous_matches,
        "failures": len(failures),
        "class_histogram": dict(sorted((f"{kind}:{fc}", n) for (kind, fc), n in class_histogram.items())),
        "function_histogram": dict(sorted(function_match_histogram.items())),
    }


def self_test():
    tests = 0
    require(struct_pair(bytes.fromhex("78563412EFCDAB90")) == (0x12345678, 0x90ABCDEF),
            "FName pair little-endian")
    tests += 1
    require(struct_pair((0).to_bytes(8, "little")) == (0, 0), "NAME_None raw pair")
    tests += 1
    require(decode_name_id_candidate(0x0005B152)["offset_bytes"] == 0x162A4,
            "sample CP2 FNameEntryId formula")
    tests += 1
    sample = decode_name_id_candidate(0x001A1DD2)
    require(sample["block_index"] == 26 and sample["offset_bytes"] == 0x3BA4,
            "second CP2 FNameEntryId sample")
    tests += 1
    require(decode_name_id_candidate((174 << 16) | 0x1000)["within_active_block_cursor"],
            "active block in-cursor")
    tests += 1
    require(not decode_name_id_candidate((174 << 16) | 0x5000)["within_active_block_cursor"],
            "active block cursor bound")
    tests += 1
    require(classify_matches([{"outer":"0x10"}], ["0x10"]) == "DIRECT_OWNER_UFUNCTION_MATCH",
            "direct owner function match")
    tests += 1
    require(classify_matches([{"outer":"0x20"}], ["0x10","0x20"]) == "INHERITED_OWNER_UFUNCTION_MATCH",
            "inherited owner function match")
    tests += 1
    require(classify_matches([{"outer":"0x30"}], ["0x10"]) == "GLOBAL_NAME_MATCH_OTHER_OWNER",
            "unrelated owner function match")
    tests += 1
    require(classify_matches([], ["0x10"]) == "NO_EXPORTED_UFUNCTION_NAME_MATCH",
            "missing function-name match")
    tests += 1
    require(resolve_root_owner("n1", {"c1":"owner"}, {"n1":"c1"}) == ("owner","CANONICAL_OWNER"),
            "nested root owner resolution")
    tests += 1
    require(resolve_root_owner("n1", {}, {"n1":"n1"})[1] == "PARENT_CYCLE",
            "nested owner cycle rejection")
    tests += 1
    schema_db = sqlite3.connect(":memory:")
    schema_db.row_factory = sqlite3.Row
    schema_db.execute("CREATE TABLE sdk_type(address TEXT, name TEXT, object_class TEXT, source_category TEXT, super_struct_ref TEXT, properties_size_candidate INTEGER, source_metadata_json TEXT)")
    verify_table_columns(schema_db, "sdk_type", [
        "address", "name", "object_class", "source_category", "super_struct_ref",
        "properties_size_candidate", "source_metadata_json",
    ], "CP66 self-test schema")
    tests += 1
    schema_db.execute("CREATE TABLE sdk_field(address TEXT, field_name TEXT, field_class TEXT, owner_type_ref TEXT, next_field_ref TEXT, element_size_candidate INTEGER, value_34_raw INTEGER, flags_38_raw_candidate TEXT, value_40_raw INTEGER, offset_internal_candidate INTEGER, source_metadata_json TEXT)")
    verify_table_columns(schema_db, "sdk_field", [
        "address", "field_name", "field_class", "owner_type_ref", "next_field_ref",
        "element_size_candidate", "value_34_raw", "flags_38_raw_candidate",
        "value_40_raw", "offset_internal_candidate", "source_metadata_json",
    ], "CP66 self-test sdk_field schema")
    tests += 1
    schema_db.execute("CREATE TABLE sdk_nested_ffield(address TEXT, field_name TEXT, field_class TEXT, owner_parent_field_ref TEXT, next_field_ref TEXT, owner_tag INTEGER, name_match INTEGER, source_metadata_json TEXT)")
    verify_table_columns(schema_db, "sdk_nested_ffield", [
        "address", "field_name", "field_class", "owner_parent_field_ref", "next_field_ref",
        "owner_tag", "name_match", "source_metadata_json",
    ], "CP66 self-test nested schema")
    tests += 1
    schema_db.execute("CREATE TABLE sdk_nested_ffield_relation(parent_field_ref TEXT, slot_offset TEXT, nested_field_ref TEXT, parent_field_name TEXT, parent_field_class TEXT, nested_field_name TEXT, nested_field_class TEXT, name_rule_expected TEXT, name_rule_match INTEGER, validation_status TEXT)")
    verify_table_columns(schema_db, "sdk_nested_ffield_relation", [
        "parent_field_ref", "slot_offset", "nested_field_ref", "parent_field_name",
        "parent_field_class", "nested_field_name", "nested_field_class",
        "name_rule_expected", "name_rule_match", "validation_status",
    ], "CP66 self-test relation schema")
    tests += 1
    try:
        verify_table_columns(schema_db, "sdk_type", ["address", "canonical_type_ref"],
                             "CP66 self-test negative schema")
        raise RuntimeError("nonexistent canonical_type_ref accepted")
    except RuntimeError as exc:
        require("schema mismatch" in str(exc), "missing-column schema rejection")
    tests += 1
    schema_db.close()
    require(metadata_pair({"id":123,"second":456},"id","second","self") == (123,456),
            "saved FName pair parsing")
    tests += 1
    raw_header = bytearray(0x30)
    raw_header[FFIELD_OWNER_OFFSET:FFIELD_OWNER_OFFSET + 8] = bytes.fromhex("1122334455667788")
    raw_header[FFIELD_NAME_OFFSET:FFIELD_NAME_OFFSET + 8] = bytes.fromhex("78563412EFCDAB90")
    require(fname_pair(bytes(raw_header),FFIELD_NAME_OFFSET,"self") == (0x12345678,0x90ABCDEF),
            "FField header FName extraction at +0x20")
    require(fname_pair(bytes(raw_header),FFIELD_OWNER_OFFSET,"self") == (0x44332211,0x88776655),
            "FField +0x10 is Owner pointer, not FName")
    tests += 1
    raw_ext = bytearray(0x60)
    raw_ext[0x38:0x40] = bytes.fromhex("78563412EFCDAB90")
    qword = int.from_bytes(raw_ext[0x38:0x40],"little")
    require(struct_pair(qword.to_bytes(8,"little")) == (0x12345678,0x90ABCDEF),
            "RepNotify FName candidate extraction")
    tests += 1
    print("CP66_SELF_TEST=PASS")
    print(f"CP66_SELF_TEST_CASES={tests}")
    print("CP66_SELF_TEST_NEGATIVE_CASES=3")
    return 0


def run_audit(args):
    global RUN_TAG
    RUN_TAG = args.tag
    report_path = Path(args.report).expanduser()
    require(not report_path.exists(), f"Refusing to overwrite report: {report_path}")
    cp37_path = Path(args.cp37_db).expanduser()
    cp38_path = Path(args.cp38_db).expanduser()
    cp37_hash = verify_input(cp37_path, CP37_BYTES, CP37_SHA256, "CP37")
    cp38_hash = verify_input(cp38_path, CP38_BYTES, CP38_SHA256, "CP38")
    db37, cp37_path = open_readonly(cp37_path, "CP37")
    db38, cp38_path = open_readonly(cp38_path, "CP38")
    try:
        manifest37, counts37 = load_manifest(db37, "CP37")
        manifest38, counts38 = load_manifest(db38, "CP38")
        upstream_info = verify_upstream_sources(args.upstream_dir)
        report, result = audit_database(db37, db38, upstream_info)
        header = [
            f"CP66_TAG={RUN_TAG}",
            f"CP37_BYTES={cp37_path.stat().st_size}",
            f"CP37_SHA256={cp37_hash}",
            f"CP37_SCHEMA={manifest37['schema_version']}",
            f"CP37_COUNTS={counts37!r}",
            f"CP38_BYTES={cp38_path.stat().st_size}",
            f"CP38_SHA256={cp38_hash}",
            f"CP38_SCHEMA={manifest38['schema_version']}",
            f"CP38_COUNTS={counts38!r}",
            "",
        ]
        report[1:1] = header
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text("\n".join(report) + "\n", encoding="utf-8")
        print(f"CP66_CANONICAL_FFIELDS={result['canonical']}")
        print(f"CP66_NESTED_FFIELDS={result['nested']}")
        print(f"CP66_TOTAL_FFIELDS={result['total']}")
        print(f"CP66_FFIELD_NAME_HEADER_MATCHES={result['header_matches']}")
        print(f"CP66_REPNOTIFY_FLAGGED_ROWS={result['repnotify_flagged']}")
        print(f"CP66_REPNOTIFY_NONZERO_FNAME_ROWS={result['repnotify_nonzero']}")
        print(f"CP66_FLAGGED_ZERO_FNAME={result['flagged_zero']}")
        print(f"CP66_UNFLAGGED_NONZERO_FNAME={result['unflagged_nonzero']}")
        print(f"CP66_DIRECT_OWNER_UFUNCTION_MATCHES={result['direct']}")
        print(f"CP66_INHERITED_OWNER_UFUNCTION_MATCHES={result['inherited']}")
        print(f"CP66_GLOBAL_OTHER_OWNER_MATCHES={result['global_other']}")
        print(f"CP66_UNRESOLVED_FUNCTION_NAMES={result['unresolved']}")
        print(f"CP66_AMBIGUOUS_FUNCTION_NAMES={result['ambiguous']}")
        print(f"CP66_FAILURE_ROWS={result['failures']}")
        print("CP66_REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED")
        print("CP66_CONSISTENCY_STATUS=PASS" if result["failures"] == 0 else "CP66_CONSISTENCY_STATUS=FAIL")
        print("CP66_STATUS=FPROPERTY_PLUS0X68_REPNOTIFY_FNAME_AUDIT_COMPLETE")
        return 0 if result["failures"] == 0 else 1
    finally:
        db37.close()
        db38.close()


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "self-test":
        return self_test()
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    audit = sub.add_parser("audit")
    audit.add_argument("--report", required=True)
    audit.add_argument("--tag", required=True)
    audit.add_argument("--cp37-db", default=str(
        Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"
    ))
    audit.add_argument("--cp38-db", default=str(
        Path.home() / "SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite"
    ))
    audit.add_argument("--upstream-dir", required=True)
    args = parser.parse_args()
    if args.command == "audit":
        try:
            return run_audit(args)
        except Exception as exc:
            print(f"CP66_AUDIT_ERROR={type(exc).__name__}: {exc}")
            for line in traceback.format_exc().rstrip().splitlines():
                print(line)
            return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
