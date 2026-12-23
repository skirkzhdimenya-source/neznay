#!/usr/bin/env python3
from __future__ import annotations

import collections
import datetime as dt
import hashlib
import json
import os
import pathlib
import sqlite3
import subprocess
import sys
import time

REPO = "skirkzhdimenya-source/neznay"
BRANCH = "main"
EXPECTED_J_BLOB = "14e89f27bdb478bc3e0357b42366823d5b2cc785"
KNOWN_ROOT_DUPLICATE = "SilverPalace_FFieldClass_Registration_Callback_Flow_CP77_20261223_090620_63079.txt"
KNOWN_ROOT_DUPLICATE_BLOB = "c628dec75007983065035ddc8c4024a05e53d310"
CP37_PATH = pathlib.Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"
CP38_PATH = pathlib.Path.home() / "SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite"
CP37_BYTES = 998715392
CP37_SHA256 = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP38_BYTES = 53800960
CP38_SHA256 = "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd"
CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
CP38_SCHEMA = "silver-palace-core-sdk-nested-ffield/1"
CP32_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP37_SIDECAR_SHA256 = "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673"
TAG = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S") + f"_{os.getpid()}"
TMP = pathlib.Path("/tmp")
REPORT = TMP / f"SilverPalace_CP37_CP38_SQLite_Recon_CP81_{TAG}.txt"
TERMINAL = TMP / f"SilverPalace_CP37_CP38_SQLite_Recon_CP81_Terminal_{TAG}.txt"
RECEIPT = TMP / f"SilverPalace_CP37_CP38_SQLite_Recon_CP81_Finalization_{TAG}.txt"
EVENTS: list[str] = []
ARCHIVE_RECORDS: list[dict[str, object]] = []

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
    "sdk_manifest": {"singleton": "INTEGER", "schema_version": "TEXT", "source_sdk_sha256": "TEXT", "source_sdk_bytes": "INTEGER", "property_reference_count": "INTEGER"},
    "sdk_type": {"address": "TEXT", "name": "TEXT", "object_class": "TEXT", "source_category": "TEXT", "super_struct_ref": "TEXT", "properties_size_candidate": "INTEGER", "source_metadata_json": "TEXT"},
    "sdk_field": {"address": "TEXT", "field_name": "TEXT", "field_class": "TEXT", "owner_type_ref": "TEXT", "next_field_ref": "TEXT", "element_size_candidate": "INTEGER", "value_34_raw": "INTEGER", "flags_38_raw_candidate": "TEXT", "value_40_raw": "INTEGER", "offset_internal_candidate": "INTEGER", "source_metadata_json": "TEXT"},
    "sdk_property_ref": {"id": "INTEGER", "source_field_ref": "TEXT", "source_field_name": "TEXT", "source_field_class": "TEXT", "source_owner_type_ref": "TEXT", "source_owner_type_name": "TEXT", "slot_offset": "TEXT", "relation_kind": "TEXT", "target_address": "TEXT", "target_kind": "TEXT", "target_name": "TEXT", "target_class": "TEXT", "target_owner_ref": "TEXT", "target_owner_relation": "TEXT", "target_owner_ancestor_distance": "INTEGER", "target_export_status": "TEXT", "validation_status": "TEXT", "raw_target_status": "TEXT", "evidence_basis_json": "TEXT"},
}
CP38_TYPES = {
    "sdk_nested_manifest": {"singleton": "INTEGER", "schema_version": "TEXT", "cp32_sha256": "TEXT", "cp37_sha256": "TEXT", "nested_field_count": "INTEGER", "nested_relation_count": "INTEGER"},
    "sdk_nested_ffield": {"address": "TEXT", "field_name": "TEXT", "field_class": "TEXT", "owner_parent_field_ref": "TEXT", "next_field_ref": "TEXT", "owner_tag": "INTEGER", "name_match": "INTEGER", "source_metadata_json": "TEXT"},
    "sdk_nested_ffield_relation": {"parent_field_ref": "TEXT", "slot_offset": "TEXT", "nested_field_ref": "TEXT", "parent_field_name": "TEXT", "parent_field_class": "TEXT", "nested_field_name": "TEXT", "nested_field_class": "TEXT", "name_rule_expected": "TEXT", "name_rule_match": "INTEGER", "validation_status": "TEXT"},
}
EXPECTED_CP37_COUNTS = {"sdk_type": 40639, "sdk_field": 132274, "sdk_property_ref": 234149}
EXPECTED_CP38_COUNTS = {"sdk_nested_ffield": 10784, "sdk_nested_ffield_relation": 10784}
SAMPLE_CLASSES = ("ArrayProperty", "MapProperty", "SetProperty", "OptionalProperty", "BoolProperty", "StructProperty", "FieldPathProperty", "ByteProperty")

def emit(value: object = "") -> None:
    line = str(value)
    EVENTS.append(line)
    print(line, flush=True)

def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)

def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()

def type_name(value: object) -> str:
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

def json_value_no_dupes(text: str, label: str) -> object:
    def hook(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            require(key not in result, f"{label}: duplicate JSON key {key!r}")
            result[key] = value
        return result
    return json.loads(text, object_pairs_hook=hook)

def json_no_dupes(text: str, label: str) -> dict[str, object]:
    value = json_value_no_dupes(text, label)
    require(isinstance(value, dict), f"{label}: JSON root is not an object")
    return value

def connect_readonly(path: pathlib.Path, label: str, expected_bytes: int, expected_sha: str):
    require(path.is_file(), f"{label} database missing: {path}")
    size = path.stat().st_size
    require(size == expected_bytes, f"{label} byte size mismatch: {size} != {expected_bytes}")
    digest = sha256_file(path)
    require(digest == expected_sha, f"{label} SHA-256 mismatch: {digest} != {expected_sha}")
    uri = "file:" + str(path.resolve()).replace("?", "%3F") + "?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1, f"{label} query_only is not enabled")
    integrity = db.execute("PRAGMA quick_check").fetchone()[0]
    require(integrity == "ok", f"{label} quick_check failed: {integrity}")
    identity = {"path": str(path), "bytes": size, "sha256": digest, "quick_check": integrity, "query_only": 1}
    return db, identity

def inspect_schema(db: sqlite3.Connection, expected_columns: dict[str, set[str]], expected_types: dict[str, dict[str, str]], label: str) -> tuple[list[str], dict[str, int]]:
    objects = [dict(r) for r in db.execute(
        "SELECT type,name,tbl_name,sql FROM sqlite_master WHERE type IN ('table','index') ORDER BY type,name"
    )]
    tables = sorted(r["name"] for r in objects if r["type"] == "table" and not r["name"].startswith("sqlite_"))
    emit(f"{label}_SQLITE_MASTER_OBJECTS={len(objects)}")
    for item in objects:
        emit(f"{label}_SQLITE_MASTER={json.dumps(item, ensure_ascii=False, sort_keys=True)}")
    counts: dict[str, int] = {}
    for table in tables:
        info = [dict(r) for r in db.execute(f"PRAGMA table_info('{table}')")]
        actual_names = {r["name"] for r in info}
        actual_types = {r["name"]: r["type"].upper() for r in info}
        emit(f"{label}_TABLE_INFO_{table}={json.dumps(info, ensure_ascii=False, sort_keys=True)}")
        indexes = [dict(r) for r in db.execute(f"PRAGMA index_list('{table}')")]
        index_details = []
        for index in indexes:
            index_name = index["name"].replace("'", "''")
            cols = [dict(r) for r in db.execute(f"PRAGMA index_info('{index_name}')")]
            index_details.append({"index": index, "columns": cols})
        emit(f"{label}_INDEXES_{table}={json.dumps(index_details, ensure_ascii=False, sort_keys=True)}")
        counts[table] = db.execute(f"SELECT COUNT(*) FROM '{table}'").fetchone()[0]
        emit(f"{label}_ROW_COUNT_{table}={counts[table]}")
        if table in expected_columns:
            require(actual_names == expected_columns[table],
                    f"{label}.{table} columns differ: missing={sorted(expected_columns[table]-actual_names)} extra={sorted(actual_names-expected_columns[table])}")
            require(actual_types == expected_types[table],
                    f"{label}.{table} declared types differ: {actual_types!r}")
    require(set(expected_columns).issubset(set(tables)), f"{label}: required tables are missing")
    return tables, counts

def add_path_stat(stats: dict[str, object], path: str, value: object) -> None:
    item = stats.setdefault(path, {"types": collections.Counter(), "examples": {}})
    item["types"][type_name(value)] += 1
    examples = item["examples"]
    t = type_name(value)
    if t not in examples:
        if isinstance(value, str):
            examples[t] = value[:180]
        elif isinstance(value, (int, float, bool)) or value is None:
            examples[t] = value
        elif isinstance(value, list):
            examples[t] = {"length": len(value)}
        elif isinstance(value, dict):
            examples[t] = {"keys": sorted(value.keys())[:40]}
        else:
            examples[t] = str(value)[:180]

def walk_json(value: object, path: str, stats: dict[str, object], depth: int = 0) -> None:
    add_path_stat(stats, path, value)
    if depth >= 5:
        return
    if isinstance(value, dict):
        for key, child in value.items():
            walk_json(child, f"{path}.{key}", stats, depth + 1)
    elif isinstance(value, list):
        for child in value[:24]:
            walk_json(child, f"{path}[]", stats, depth + 1)

def summarize_json_column(db: sqlite3.Connection, table: str, key_column: str, json_column: str, label: str) -> tuple[dict[str, object], dict[str, dict[str, object]]]:
    top_presence: collections.Counter[str] = collections.Counter()
    top_types: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    paths: dict[str, object] = {}
    samples: dict[str, dict[str, object]] = {}
    count = 0
    for row in db.execute(f"SELECT {key_column},{json_column} FROM {table} ORDER BY {key_column}"):
        count += 1
        address = row[key_column]
        metadata = json_no_dupes(row[json_column], f"{label} {address}")
        for key, value in metadata.items():
            top_presence[key] += 1
            top_types[key][type_name(value)] += 1
            if key not in samples and key in (
                "name", "field_name", "field_class", "name_entry_id", "field_name_id",
                "name_number_raw", "field_name_number", "field_class_descriptor",
                "field_flags_0x28_raw", "candidate_scalar_values", "raw_field_header_hex",
                "raw_extension_0x30_to_0x8F_hex", "extension_read_status",
                "extension_read_window_bytes", "extension_window_bytes",
                "pointer_slots_raw", "owner_raw", "owner_tag", "owner_parent_field_ref",
                "validation_status", "parent_child_name_rule_match",
            ):
                samples[key] = {"address": address, "value": value}
        walk_json(metadata, "$", paths)
    summary = {
        "row_count": count,
        "top_level_keys": {
            key: {
                "present_rows": top_presence[key],
                "missing_rows": count - top_presence[key],
                "types": dict(top_types[key]),
            }
            for key in sorted(top_presence)
        },
        "nested_path_types": {
            path: {
                "types": dict(info["types"]),
                "examples": info["examples"],
            }
            for path, info in sorted(paths.items())
        },
    }
    emit(f"{label}_JSON_SUMMARY={json.dumps(summary, ensure_ascii=False, sort_keys=True, separators=(',', ':'))}")
    for key, sample in sorted(samples.items()):
        emit(f"{label}_ACTUAL_SAMPLE_KEY_{key}={json.dumps(sample, ensure_ascii=False, sort_keys=True, separators=(',', ':'))}")
    return summary, samples

def inspect_metadata_values(db: sqlite3.Connection, table: str, key_column: str, json_column: str,
                            label: str, top_keys: tuple[str, ...], scalar_object: str,
                            scalar_keys: tuple[str, ...]) -> None:
    total = 0
    top_stats: dict[str, dict[str, object]] = {
        key: {"present": 0, "missing": 0, "types": collections.Counter(), "values": collections.Counter()}
        for key in top_keys
    }
    scalar_stats: dict[str, dict[str, object]] = {
        key: {"present": 0, "missing": 0, "types": collections.Counter(), "values": collections.Counter()}
        for key in scalar_keys
    }
    def value_key(value: object) -> str:
        if isinstance(value, str):
            return value
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    for row in db.execute(f"SELECT {key_column},{json_column} FROM {table} ORDER BY {key_column}"):
        total += 1
        meta = json_no_dupes(row[json_column], f"{label} value census {row[key_column]}")
        for key, stats in top_stats.items():
            if key not in meta:
                stats["missing"] += 1
                continue
            value = meta[key]
            stats["present"] += 1
            stats["types"][type_name(value)] += 1
            stats["values"][value_key(value)] += 1
        scalar = meta.get(scalar_object)
        if isinstance(scalar, dict):
            for key, stats in scalar_stats.items():
                if key not in scalar:
                    stats["missing"] += 1
                    continue
                value = scalar[key]
                stats["present"] += 1
                stats["types"][type_name(value)] += 1
                stats["values"][value_key(value)] += 1
        else:
            for stats in scalar_stats.values():
                stats["missing"] += 1
    for collection_name, stats_map in (("top", top_stats), ("nested_"+scalar_object, scalar_stats)):
        for key, stats in stats_map.items():
            emit(f"{label}_VALUE_CENSUS_{collection_name}_{key}=" + json.dumps({
                "rows": total,
                "present": stats["present"],
                "missing": stats["missing"],
                "types": dict(stats["types"]),
                "distinct_values": len(stats["values"]),
                "most_common_values": stats["values"].most_common(12),
            }, ensure_ascii=False, sort_keys=True))

def metadata_examples_by_class(db: sqlite3.Connection, table: str, address_col: str, class_col: str, name_col: str, metadata_col: str, label: str) -> list[dict[str, object]]:
    examples = []
    actual_classes = [r[0] for r in db.execute(f"SELECT DISTINCT {class_col} FROM {table} ORDER BY {class_col}")]
    emit(f"{label}_DISTINCT_CLASSES={json.dumps(actual_classes, ensure_ascii=False)}")
    for field_class in actual_classes:
        row = db.execute(
            f"SELECT {address_col},{name_col},{class_col},{metadata_col} FROM {table} WHERE {class_col}=? ORDER BY {address_col} LIMIT 1",
            (field_class,),
        ).fetchone()
        if row is None:
            emit(f"{label}_SAMPLE_{field_class}=ABSENT")
            continue
        metadata = json_no_dupes(row[metadata_col], f"{label} {row[address_col]}")
        sample = {"address": row[address_col], "name": row[name_col], "field_class": row[class_col], "metadata": metadata}
        examples.append(sample)
        emit(f"{label}_REAL_ROW_SAMPLE_{field_class}={json.dumps(sample, ensure_ascii=False, sort_keys=True, separators=(',', ':'))}")
    return examples

def inspect_cp37_relations(db: sqlite3.Connection) -> None:
    group_sets = {
        "relation_kind": "SELECT relation_kind,COUNT(*) n FROM sdk_property_ref GROUP BY relation_kind ORDER BY relation_kind",
        "target_kind": "SELECT target_kind,COUNT(*) n FROM sdk_property_ref GROUP BY target_kind ORDER BY target_kind",
        "target_export_status": "SELECT target_export_status,COUNT(*) n FROM sdk_property_ref GROUP BY target_export_status ORDER BY target_export_status",
        "validation_status": "SELECT validation_status,COUNT(*) n FROM sdk_property_ref GROUP BY validation_status ORDER BY validation_status",
        "raw_target_status": "SELECT raw_target_status,COUNT(*) n FROM sdk_property_ref GROUP BY raw_target_status ORDER BY raw_target_status",
        "source_field_class": "SELECT source_field_class,COUNT(*) n FROM sdk_property_ref GROUP BY source_field_class ORDER BY source_field_class",
        "slot_offset": "SELECT slot_offset,COUNT(*) n FROM sdk_property_ref GROUP BY slot_offset ORDER BY slot_offset",
        "relation_class_slot": "SELECT source_field_class,slot_offset,relation_kind,COUNT(*) n FROM sdk_property_ref GROUP BY source_field_class,slot_offset,relation_kind ORDER BY source_field_class,slot_offset,relation_kind",
    }
    for name, query in group_sets.items():
        rows = [dict(r) for r in db.execute(query)]
        emit(f"CP37_PROPERTY_REF_GROUP_{name}={json.dumps(rows, ensure_ascii=False, sort_keys=True)}")
    for kind in ("NESTED_FFIELD_CHILD", "PROPERTY_LINK_CANDIDATE", "REGISTRY_TYPE_REFERENCE"):
        row = db.execute(
            "SELECT * FROM sdk_property_ref WHERE relation_kind=? ORDER BY id LIMIT 1", (kind,)
        ).fetchone()
        require(row is not None, f"CP37: relation kind has no real example: {kind}")
        example = dict(row)
        example["evidence_basis_json_parsed"] = json_value_no_dupes(example["evidence_basis_json"], f"CP37 evidence {kind}")
        emit(f"CP37_REAL_PROPERTY_REFERENCE_{kind}={json.dumps(example, ensure_ascii=False, sort_keys=True, separators=(',', ':'))}")

def inspect_cp38_pointer_slots(db: sqlite3.Connection) -> None:
    slot_counts: collections.Counter[str] = collections.Counter()
    shape_counts: collections.Counter[str] = collections.Counter()
    status_counts: collections.Counter[str] = collections.Counter()
    uobject_presence: collections.Counter[str] = collections.Counter()
    uobject_field_types: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    uobject_value_counts: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    uobject_distinct_values: dict[str, set[str]] = collections.defaultdict(set)
    slot_key_shapes: collections.Counter[str] = collections.Counter()
    missing_required_slot_keys: list[dict[str, object]] = []
    samples: dict[str, dict[str, object]] = {}
    total = 0
    per_row_slot_sets: collections.Counter[tuple[str, ...]] = collections.Counter()
    incomplete_rows: list[dict[str, object]] = []
    for row in db.execute("SELECT address,field_name,field_class,source_metadata_json FROM sdk_nested_ffield ORDER BY address"):
        meta = json_no_dupes(row["source_metadata_json"], f"CP38 {row['address']}")
        slots = meta.get("pointer_slots_raw")
        require(isinstance(slots, list), f"CP38 {row['address']}: pointer_slots_raw is not a list")
        row_offsets = [item.get("offset") for item in slots if isinstance(item, dict)]
        row_offset_set = tuple(sorted(x for x in row_offsets if isinstance(x, str)))
        per_row_slot_sets[row_offset_set] += 1
        string_offsets = {x for x in row_offsets if isinstance(x, str)}
        if len(row_offsets) != 9 or len(string_offsets) != len(row_offsets) or string_offsets != {f"+0x{x:X}" for x in range(0x48, 0x90, 8)}:
            if len(incomplete_rows) < 20:
                incomplete_rows.append({
                    "field_address": row["address"],
                    "field_name": row["field_name"],
                    "field_class": row["field_class"],
                    "slot_count": len(row_offsets),
                    "offsets": row_offsets,
                })
        for item in slots:
            total += 1
            require(isinstance(item, dict), f"CP38 {row['address']}: pointer slot item is not an object")
            item_keys = set(item)
            slot_key_shapes[",".join(sorted(item_keys))] += 1
            required_item_keys = {"offset", "address", "status", "uobject"}
            missing_item_keys = sorted(required_item_keys - item_keys)
            if missing_item_keys and len(missing_required_slot_keys) < 20:
                missing_required_slot_keys.append({
                    "field_address": row["address"],
                    "slot_item": item,
                    "missing_keys": missing_item_keys,
                })
            offset = item.get("offset")
            status = item.get("status")
            address = item.get("address")
            uobject = item.get("uobject")
            offset_key = offset if isinstance(offset, str) else f"<{type_name(offset)}>"
            status_key = status if isinstance(status, str) else f"<{type_name(status)}>"
            slot_counts[offset_key] += 1
            status_counts[status_key] += 1
            uobject_key = "DICT" if isinstance(uobject, dict) else type_name(uobject).upper()
            uobject_presence[uobject_key] += 1
            uobject_shape = tuple(sorted(uobject.keys())) if isinstance(uobject, dict) else ()
            shape = "|".join((offset_key, status_key, type_name(address), uobject_key, ",".join(uobject_shape)))
            shape_counts[shape] += 1
            if shape not in samples:
                samples[shape] = {
                    "field_address": row["address"],
                    "field_name": row["field_name"],
                    "field_class": row["field_class"],
                    "slot": item,
                }
            if isinstance(uobject, dict):
                for key, value in uobject.items():
                    uobject_field_types[key][type_name(value)] += 1
                    rendered = json.dumps(value, ensure_ascii=False, sort_keys=True) if not isinstance(value, str) else value
                    uobject_value_counts[key][rendered] += 1
                    uobject_distinct_values[key].add(rendered)
    emit(f"CP38_POINTER_SLOT_TOTAL={total}")
    emit(f"CP38_POINTER_SLOT_ITEM_KEY_SHAPES={json.dumps(dict(slot_key_shapes), ensure_ascii=False, sort_keys=True)}")
    emit(f"CP38_POINTER_SLOT_ITEMS_MISSING_REQUIRED_KEYS={json.dumps(missing_required_slot_keys, ensure_ascii=False, sort_keys=True)}")
    emit(f"CP38_POINTER_SLOT_COUNT_BY_OFFSET={json.dumps(dict(slot_counts), ensure_ascii=False, sort_keys=True)}")
    emit(f"CP38_POINTER_SLOT_STATUS_COUNTS={json.dumps(dict(status_counts), ensure_ascii=False, sort_keys=True)}")
    emit(f"CP38_POINTER_SLOT_UBOJECT_PRESENCE={json.dumps(dict(uobject_presence), ensure_ascii=False, sort_keys=True)}")
    emit(f"CP38_UBOJECT_FIELD_TYPES={json.dumps({k:dict(v) for k,v in sorted(uobject_field_types.items())}, ensure_ascii=False, sort_keys=True)}")
    emit(f"CP38_UBOJECT_VALUE_CENSUS={json.dumps({k:{'distinct_values':len(uobject_distinct_values[k]),'most_common_values':uobject_value_counts[k].most_common(12)} for k in sorted(uobject_value_counts)}, ensure_ascii=False, sort_keys=True)}")
    emit(f"CP38_POINTER_SLOT_SHAPE_COUNTS={json.dumps(dict(shape_counts), ensure_ascii=False, sort_keys=True)}")
    emit(f"CP38_POINTER_SLOT_SETS_PER_FIELD={json.dumps({','.join(map(str,k)):v for k,v in sorted(per_row_slot_sets.items())}, ensure_ascii=False, sort_keys=True)}")
    emit(f"CP38_FIELDS_WITH_INCOMPLETE_POINTER_SLOT_SET={json.dumps(incomplete_rows, ensure_ascii=False, sort_keys=True)}")
    for shape, sample in sorted(samples.items()):
        emit(f"CP38_POINTER_SLOT_REAL_SAMPLE_{shape}={json.dumps(sample, ensure_ascii=False, sort_keys=True, separators=(',', ':'))}")
    required = {f"+0x{x:X}" for x in range(0x48, 0x90, 8)}
    require(set(slot_counts) == required, f"CP38 pointer offsets differ from CP80 consumer requirement: {sorted(slot_counts)}")
    require(not incomplete_rows and len(per_row_slot_sets) == 1 and next(iter(per_row_slot_sets)) == tuple(sorted(required))
            and sum(per_row_slot_sets.values()) == 10784,
            "CP38: not every real sdk_nested_ffield record has exactly the nine CP80 pointer slots")
    require(not missing_required_slot_keys,
            "CP38: at least one real pointer_slots_raw item is missing offset/address/status/uobject key(s)")

def inspect_relations(db: sqlite3.Connection) -> None:
    for name, query in {
        "parent_class_slot": "SELECT parent_field_class,slot_offset,COUNT(*) n FROM sdk_nested_ffield_relation GROUP BY parent_field_class,slot_offset ORDER BY parent_field_class,slot_offset",
        "validation_status": "SELECT validation_status,COUNT(*) n FROM sdk_nested_ffield_relation GROUP BY validation_status ORDER BY validation_status",
        "name_rule_match": "SELECT name_rule_match,COUNT(*) n FROM sdk_nested_ffield_relation GROUP BY name_rule_match ORDER BY name_rule_match",
    }.items():
        rows = [dict(r) for r in db.execute(query)]
        emit(f"CP38_RELATION_GROUP_{name}={json.dumps(rows, ensure_ascii=False, sort_keys=True)}")
    for row in db.execute("""
        SELECT parent_field_ref,slot_offset,nested_field_ref,parent_field_name,parent_field_class,
               nested_field_name,nested_field_class,name_rule_expected,name_rule_match,validation_status
        FROM sdk_nested_ffield_relation
        ORDER BY parent_field_class,slot_offset,parent_field_ref LIMIT 12
    """):
        emit(f"CP38_REAL_NESTED_RELATION_SAMPLE={json.dumps(dict(row), ensure_ascii=False, sort_keys=True)}")

def validate_manifests(db37: sqlite3.Connection, db38: sqlite3.Connection) -> tuple[dict[str, object], dict[str, object]]:
    m37 = dict(db37.execute("SELECT * FROM sdk_manifest WHERE singleton=1").fetchone())
    m38 = dict(db38.execute("SELECT * FROM sdk_nested_manifest WHERE singleton=1").fetchone())
    emit(f"CP37_MANIFEST={json.dumps(m37, ensure_ascii=False, sort_keys=True)}")
    emit(f"CP38_MANIFEST={json.dumps(m38, ensure_ascii=False, sort_keys=True)}")
    require(m37 == {
        "singleton": 1, "schema_version": CP37_SCHEMA, "source_sdk_sha256": CP32_SHA256,
        "source_sdk_bytes": 15191073, "property_reference_count": 234149
    }, f"CP37 manifest differs from pinned producer output: {m37!r}")
    require(m38 == {
        "singleton": 1, "schema_version": CP38_SCHEMA, "cp32_sha256": CP32_SHA256,
        "cp37_sha256": CP37_SIDECAR_SHA256, "nested_field_count": 10784, "nested_relation_count": 10784
    }, f"CP38 manifest differs from pinned producer output: {m38!r}")
    return m37, m38

def repo_gh(args: list[str], label: str, check: bool = True):
    result = subprocess.run(["gh", "api", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
    if result.returncode:
        error = result.stderr.decode("utf-8", "replace").strip()
        emit(f"{label}_EXIT={result.returncode}")
        if error:
            emit(f"{label}_ERROR={error}")
        if check:
            raise RuntimeError(f"{label} failed: {error}")
        return None, result.returncode, error
    return result.stdout, 0, ""

def repository_state(label: str) -> dict[str, object]:
    root_raw, rc, error = repo_gh([f"repos/{REPO}/contents?ref={BRANCH}"], label+"_ROOT", False)
    require(rc == 0, f"{label}: cannot read repository root: {error}")
    j_raw, rc, error = repo_gh([f"repos/{REPO}/contents/j.txt?ref={BRANCH}"], label+"_J_TXT", False)
    require(rc == 0, f"{label}: cannot read j.txt: {error}")
    tree_raw, rc, error = repo_gh([f"repos/{REPO}/git/trees/{BRANCH}?recursive=1"], label+"_TREE", False)
    require(rc == 0, f"{label}: cannot read recursive tree: {error}")
    root = json.loads(root_raw)
    j = json.loads(j_raw)
    tree = json.loads(tree_raw)
    names = sorted(x["name"] for x in root)
    expected_a = ["archive", "j.txt"]
    expected_b = sorted([KNOWN_ROOT_DUPLICATE, "archive", "j.txt"])
    require(names in (expected_a, expected_b), f"{label}: unexpected root entries {names!r}")
    require(j.get("sha") == EXPECTED_J_BLOB, f"{label}: j.txt blob changed: {j.get('sha')}")
    require(tree.get("truncated") is False, f"{label}: recursive tree is truncated")
    if KNOWN_ROOT_DUPLICATE in names:
        root_item = next(x for x in root if x["name"] == KNOWN_ROOT_DUPLICATE)
        require(root_item.get("sha") == KNOWN_ROOT_DUPLICATE_BLOB, f"{label}: known CP77 root copy changed")
        archived, rc, error = repo_gh(
            [f"repos/{REPO}/contents/archive/reports/probes/{KNOWN_ROOT_DUPLICATE}?ref={BRANCH}"],
            label+"_CP77_ARCHIVE_COPY", False
        )
        require(rc == 0, f"{label}: canonical archived CP77 copy missing: {error}")
        require(json.loads(archived).get("sha") == KNOWN_ROOT_DUPLICATE_BLOB,
                f"{label}: CP77 root/archive copies differ")
    state = {"root_entries": names, "j_txt_blob": j["sha"], "tree_entries": len(tree.get("tree", []))}
    emit(f"{label}_ROOT_ENTRIES={names}")
    emit(f"{label}_J_TXT_BLOB={state['j_txt_blob']}")
    emit(f"{label}_TREE_ENTRIES={state['tree_entries']}")
    emit(f"{label}_TREE_TRUNCATED=false")
    emit(f"{label}_INVARIANTS=PASS")
    return state

def archive_file(path: pathlib.Path, remote: str, label: str) -> dict[str, object]:
    data = path.read_bytes()
    blob = git_blob(data)
    existence, rc, error = repo_gh(
        [f"repos/{REPO}/contents/{remote}?ref={BRANCH}"], label+"_EXISTENCE", False
    )
    if rc == 0:
        require(json.loads(existence).get("sha") == blob,
                f"{label}: existing remote path has a different Git blob")
        raw, rc, error = repo_gh(
            ["-H", "Accept: application/vnd.github.raw", f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],
            label+"_READBACK", False
        )
        require(rc == 0 and raw == data, f"{label}: existing remote bytes differ")
        commit = "ALREADY_PRESENT_IDENTICAL"
    else:
        require("404" in error, f"{label}: existence lookup failed unexpectedly: {error}")
        payload = {
            "message": f"Archive CP81 {path.name}",
            "content": __import__("base64").b64encode(data).decode("ascii"),
            "branch": BRANCH,
        }
        payload_path = TMP / f"cp81_{label.lower()}_payload_{TAG}.json"
        payload_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        uploaded, _, _ = repo_gh(
            ["--method", "PUT", f"repos/{REPO}/contents/{remote}", "--input", str(payload_path)],
            label+"_UPLOAD", True
        )
        response = json.loads(uploaded)
        require(response.get("content", {}).get("sha") == blob, f"{label}: uploaded Git blob mismatch")
        raw = None
        for attempt in range(1, 6):
            raw, rc, error = repo_gh(
                ["-H", "Accept: application/vnd.github.raw", f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],
                label+f"_READBACK_{attempt}", False
            )
            if rc == 0:
                break
            if "404" not in error or attempt == 5:
                break
            time.sleep(0.2)
        require(rc == 0 and raw == data, f"{label}: byte-for-byte GitHub readback failed: {error}")
        commit = response.get("commit", {}).get("sha", "UNKNOWN")
    record = {"path": remote, "blob": blob, "bytes": len(data), "sha256": sha256_bytes(data), "commit": commit}
    ARCHIVE_RECORDS.append(record)
    emit(f"{label}_ARCHIVE_PATH={remote}")
    emit(f"{label}_ARCHIVE_BLOB={blob}")
    emit(f"{label}_ARCHIVE_BYTES={len(data)}")
    emit(f"{label}_ARCHIVE_STATUS=VERIFIED")
    return record

def inspect_cross_database_join_contract(db37: sqlite3.Connection, db38: sqlite3.Connection) -> None:
    cp37_uri = "file:" + str(CP37_PATH.resolve()).replace("?", "%3F") + "?mode=ro"
    db38.execute("ATTACH DATABASE ? AS cp37", (cp37_uri,))
    attached = {r["name"]: r["file"] for r in db38.execute("PRAGMA database_list")}
    require(attached.get("cp37") == str(CP37_PATH.resolve()),
            f"CP37 is not attached at the pinned read-only path: {attached!r}")
    require(db38.execute("PRAGMA query_only").fetchone()[0] == 1,
            "Cross-database CP37/CP38 connection is not query_only")
    attached_tables = {r["name"] for r in db38.execute("SELECT name FROM cp37.sqlite_master WHERE type='table'")}
    require(set(CP37_COLUMNS).issubset(attached_tables),
            f"Attached CP37 tables missing: {sorted(set(CP37_COLUMNS)-attached_tables)!r}")
    emit(f"CP81_ATTACHED_DATABASES={json.dumps(attached, ensure_ascii=False, sort_keys=True)}")
    emit(f"CP81_CP37_ATTACHED_TABLES={json.dumps(sorted(attached_tables), ensure_ascii=False)}")

    checks = {
        "canonical_owner_type_orphans": db37.execute("""
            SELECT COUNT(*) FROM sdk_field f
            LEFT JOIN sdk_type t ON t.address=f.owner_type_ref
            WHERE t.address IS NULL
        """).fetchone()[0],
        "canonical_next_field_orphans": db37.execute("""
            SELECT COUNT(*) FROM sdk_field f
            LEFT JOIN sdk_field n ON n.address=f.next_field_ref
            WHERE f.next_field_ref IS NOT NULL AND n.address IS NULL
        """).fetchone()[0],
        "canonical_next_owner_mismatches": db37.execute("""
            SELECT COUNT(*) FROM sdk_field f
            JOIN sdk_field n ON n.address=f.next_field_ref
            WHERE f.owner_type_ref!=n.owner_type_ref
        """).fetchone()[0],
        "nested_parent_orphans": db38.execute("""
            SELECT COUNT(*) FROM main.sdk_nested_ffield n
            LEFT JOIN cp37.sdk_field p ON p.address=n.owner_parent_field_ref
            WHERE p.address IS NULL
        """).fetchone()[0],
        "nested_relation_identity_mismatches": db38.execute("""
            SELECT COUNT(*) FROM main.sdk_nested_ffield_relation r
            LEFT JOIN cp37.sdk_field p ON p.address=r.parent_field_ref
            LEFT JOIN main.sdk_nested_ffield n ON n.address=r.nested_field_ref
            WHERE p.address IS NULL OR n.address IS NULL
               OR p.field_name IS NOT r.parent_field_name OR p.field_class IS NOT r.parent_field_class
               OR n.field_name IS NOT r.nested_field_name OR n.field_class IS NOT r.nested_field_class
               OR n.owner_parent_field_ref IS NOT r.parent_field_ref
        """).fetchone()[0],
        "property_reference_source_orphans": db37.execute("""
            SELECT COUNT(*) FROM sdk_property_ref r
            LEFT JOIN sdk_field f ON f.address=r.source_field_ref
            WHERE f.address IS NULL
        """).fetchone()[0],
        "property_reference_source_identity_mismatches": db37.execute("""
            SELECT COUNT(*) FROM sdk_property_ref r
            JOIN sdk_field f ON f.address=r.source_field_ref
            WHERE r.source_field_class IS NOT f.field_class OR r.source_owner_type_ref IS NOT f.owner_type_ref
        """).fetchone()[0],
        "property_reference_ffield_target_orphans": db38.execute("""
            SELECT COUNT(*) FROM cp37.sdk_property_ref p
            LEFT JOIN cp37.sdk_field f ON f.address=p.target_address
            LEFT JOIN main.sdk_nested_ffield n ON n.address=p.target_address
            WHERE p.target_kind='FFIELD' AND f.address IS NULL AND n.address IS NULL
        """).fetchone()[0],
        "cp37_nested_reference_missing_from_cp38": db38.execute("""
            SELECT COUNT(*) FROM cp37.sdk_property_ref p
            LEFT JOIN main.sdk_nested_ffield_relation n
              ON n.parent_field_ref=p.source_field_ref
             AND n.slot_offset=p.slot_offset
             AND n.nested_field_ref=p.target_address
            WHERE p.relation_kind='NESTED_FFIELD_CHILD' AND n.parent_field_ref IS NULL
        """).fetchone()[0],
        "cp38_nested_relation_missing_from_cp37": db38.execute("""
            SELECT COUNT(*) FROM main.sdk_nested_ffield_relation n
            LEFT JOIN cp37.sdk_property_ref p
              ON p.source_field_ref=n.parent_field_ref
             AND p.slot_offset=n.slot_offset
             AND p.target_address=n.nested_field_ref
             AND p.relation_kind='NESTED_FFIELD_CHILD'
            WHERE p.id IS NULL
        """).fetchone()[0],
    }
    relation_kind_counts = {
        r["relation_kind"]: r["n"]
        for r in db37.execute("SELECT relation_kind,COUNT(*) AS n FROM sdk_property_ref GROUP BY relation_kind")
    }
    emit(f"CP37_PROPERTY_REFERENCE_RELATION_KIND_COUNTS={json.dumps(relation_kind_counts, ensure_ascii=False, sort_keys=True)}")
    emit(f"CP81_CROSS_DATABASE_JOIN_CHECKS={json.dumps(checks, ensure_ascii=False, sort_keys=True)}")
    expected_relation_counts = {
        "NESTED_FFIELD_CHILD": 10784,
        "PROPERTY_LINK_CANDIDATE": 163847,
        "REGISTRY_TYPE_REFERENCE": 59518,
    }
    require(relation_kind_counts == expected_relation_counts,
            f"CP37 relation-kind populations differ from CP80's exact input contract: {relation_kind_counts!r}")
    nonzero = {key: value for key, value in checks.items() if value != 0}
    require(not nonzero, f"CP37/CP38 relationship contract has nonzero mismatches: {nonzero!r}")

def make_report(cp37_identity: dict[str, object], cp38_identity: dict[str, object],
                cp37_tables: list[str], cp38_tables: list[str],
                cp37_counts: dict[str, int], cp38_counts: dict[str, int]) -> None:
    lines = [
        "SILVER PALACE CP37/CP38 SQLITE CONTRACT RECONNAISSANCE — CP81",
        f"CP81_TAG={TAG}",
        "CP81_STATUS=COMPLETE",
        "PURPOSE=READ_ONLY_INPUT_CONTRACT_RECONNAISSANCE_FOR_CP80_REPAIR",
        f"CP37_IDENTITY={json.dumps(cp37_identity, ensure_ascii=False, sort_keys=True)}",
        f"CP38_IDENTITY={json.dumps(cp38_identity, ensure_ascii=False, sort_keys=True)}",
        f"CP37_TABLES={json.dumps(cp37_tables, ensure_ascii=False)}",
        f"CP38_TABLES={json.dumps(cp38_tables, ensure_ascii=False)}",
        f"CP37_ROW_COUNTS={json.dumps(cp37_counts, ensure_ascii=False, sort_keys=True)}",
        f"CP38_ROW_COUNTS={json.dumps(cp38_counts, ensure_ascii=False, sort_keys=True)}",
        "PRODUCER_CP37=archive/source/tools/core_sdk_explorer/reflection_catalog_property_reference_enrichment_cp37.py",
        "PRODUCER_CP38=archive/source/tools/core_sdk_explorer/reflection_catalog_nested_ffield_materialization_cp38.py",
        "UPSTREAM_CP37=archive/source/tools/core_sdk_explorer/reflection_catalog_canonical_sdk_export_cp32.py; CP32 source_metadata copies CP29 reflected_field fields excluding record_type/catalog_record_index/address/owner/next.",
        "UPSTREAM_CP38=CP38 metadata is built by materialize_one(); pointer slot details come from pointer_details(); nested UObject summary comes from CP18 object_meta().",
        "CP37_METADATA_CONTRACT=source_metadata_json is the serialized CP32 sdk_field source_metadata object; actual per-key coverage and real values are recorded below.",
        "CP38_METADATA_CONTRACT=source_metadata_json is the producer metadata dict built in CP38 materialize_one(); actual per-key coverage and real pointer/uobject variants are recorded below.",
        "CP38_POINTER_SLOT_PRODUCER=each pointer_slots_raw item is {offset,address,status,uobject}; uobject is null or CP18 object_meta() dict with va,name,class_type,class_name,outer_name,index; runtime report below verifies actual database variants.",
        "NO_INFERRED_FIELD_NAMES=YES",
        "SQLITE_MODE=mode=ro; PRAGMA query_only=ON",
        "CORE_READS=NO",
        "LIVE_PROCESS_ACCESS=NO",
        "IDA_ACCESS=NO",
        "SQLITE_WRITES=NO",
        "NEW_CORE_CAPTURE=NO",
        "",
        "ACTUAL TERMINAL RECONNAISSANCE LOG",
        *EVENTS,
    ]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")

def main() -> None:
    before = repository_state("REPOSITORY_BEFORE")
    db37 = db38 = None
    try:
        db37, id37 = connect_readonly(CP37_PATH, "CP37", CP37_BYTES, CP37_SHA256)
        db38, id38 = connect_readonly(CP38_PATH, "CP38", CP38_BYTES, CP38_SHA256)
        emit(f"CP37_IDENTITY={json.dumps(id37, sort_keys=True)}")
        emit(f"CP38_IDENTITY={json.dumps(id38, sort_keys=True)}")
        cp37_tables, cp37_counts = inspect_schema(db37, CP37_COLUMNS, CP37_TYPES, "CP37")
        cp38_tables, cp38_counts = inspect_schema(db38, CP38_COLUMNS, CP38_TYPES, "CP38")
        require(set(cp37_tables) == set(CP37_COLUMNS), f"CP37 table set differs from actual CP37 producer DDL: {cp37_tables!r}")
        require(set(cp38_tables) == set(CP38_COLUMNS), f"CP38 table set differs from actual CP38 producer DDL: {cp38_tables!r}")
        require({k: cp37_counts[k] for k in EXPECTED_CP37_COUNTS} == EXPECTED_CP37_COUNTS,
                f"CP37 row counts differ: {cp37_counts!r}")
        require({k: cp38_counts[k] for k in EXPECTED_CP38_COUNTS} == EXPECTED_CP38_COUNTS,
                f"CP38 row counts differ: {cp38_counts!r}")
        validate_manifests(db37, db38)
        emit("CP37_SCHEMA_CONTRACT=PASS")
        emit("CP38_SCHEMA_CONTRACT=PASS")
        _, _ = summarize_json_column(db37, "sdk_field", "address", "source_metadata_json", "CP37_SDK_FIELD")
        inspect_metadata_values(
            db37, "sdk_field", "address", "source_metadata_json", "CP37",
            ("name", "name_entry_id", "name_number_raw", "field_class", "field_class_descriptor",
             "field_flags_0x28_raw", "raw_field_header_hex", "raw_extension_0x30_to_0x8F_hex",
             "extension_read_status", "extension_read_window_bytes"),
            "candidate_scalar_values",
            ("+0x30_u32", "+0x34_u32", "+0x38_u64", "+0x40_u32", "+0x44_i32"),
        )
        metadata_examples_by_class(
            db37, "sdk_field", "address", "field_class", "field_name", "source_metadata_json", "CP37"
        )
        _, _ = summarize_json_column(db38, "sdk_nested_ffield", "address", "source_metadata_json", "CP38_NESTED_FFIELD")
        inspect_metadata_values(
            db38, "sdk_nested_ffield", "address", "source_metadata_json", "CP38",
            ("address", "field_name", "field_name_id", "field_name_number", "field_class",
             "field_class_descriptor", "owner_raw", "owner_tag", "owner_parent_field_ref", "next",
             "field_flags_0x28_raw", "extension_read_status", "extension_window_bytes",
             "validation_status", "pointer_slots_raw", "raw_field_header_hex",
             "raw_extension_0x30_to_0x8F_hex", "parent_child_name_rule_match"),
            "candidate_scalar_values",
            ("+0x30_i32", "+0x34_i32", "+0x38_u64_raw", "+0x40_u32", "+0x44_i32"),
        )
        metadata_examples_by_class(
            db38, "sdk_nested_ffield", "address", "field_class", "field_name", "source_metadata_json", "CP38"
        )
        inspect_cp37_relations(db37)
        inspect_cp38_pointer_slots(db38)
        inspect_relations(db38)
        inspect_cross_database_join_contract(db37, db38)
        emit("CP37_REQUIRED_JSON_FIELDS=raw_field_header_hex,field_class_descriptor,field_flags_0x28_raw,candidate_scalar_values,raw_extension_0x30_to_0x8F_hex,extension_read_status,extension_read_window_bytes")
        emit("CP37_SCALAR_JSON_KEYS=+0x30_u32,+0x34_u32,+0x38_u64,+0x40_u32,+0x44_i32")
        emit("CP38_SCALAR_JSON_KEYS=+0x30_i32,+0x34_i32,+0x38_u64_raw,+0x40_u32,+0x44_i32")
        emit("CP38_REQUIRED_POINTER_OFFSETS=+0x48,+0x50,+0x58,+0x60,+0x68,+0x70,+0x78,+0x80,+0x88")
        emit("CP80_REQUIRED_RELATION_KINDS=NESTED_FFIELD_CHILD,PROPERTY_LINK_CANDIDATE,REGISTRY_TYPE_REFERENCE")
        emit("CP81_STATUS=COMPLETE")
        emit("NEXT_GATE=REVIEW_THIS_REPORT_AND_FIX_CP80_CONSUMER_ONLY_AFTER_ACTUAL_JSON_SHAPES_ARE_CONFIRMED")
        emit("CP80_INTEGRATION_STATUS=NOT_RUN_BY_CP81")
        emit("FPropertyLayoutValidated=NO")
        emit("PROBE_EXIT_STATUS=0")
        make_report(id37, id38, cp37_tables, cp38_tables, cp37_counts, cp38_counts)
        terminal_text = "\n".join(EVENTS) + "\n"
        TERMINAL.write_text(terminal_text, encoding="utf-8")
        archive_file(REPORT, f"archive/reports/probes/{REPORT.name}", "REPORT")
        archive_file(TERMINAL, f"archive/reports/probes/{TERMINAL.name}", "TERMINAL")
        after = repository_state("REPOSITORY_AFTER")
        require(after["root_entries"] == before["root_entries"], "Repository root entries changed")
        require(after["j_txt_blob"] == before["j_txt_blob"], "j.txt blob changed")
        receipt_lines = [
            "SILVER PALACE CP81 FINALIZATION RECEIPT",
            f"CP81_TAG={TAG}",
            "CP81_STATUS=COMPLETE",
            f"REPORT_ARCHIVE=archive/reports/probes/{REPORT.name}",
            f"TERMINAL_ARCHIVE=archive/reports/probes/{TERMINAL.name}",
            *[f"ARCHIVE_RECORD={json.dumps(item, sort_keys=True)}" for item in ARCHIVE_RECORDS],
            f"REPOSITORY_ROOT_ENTRIES={after['root_entries']}",
            f"J_TXT_BLOB_UNCHANGED={after['j_txt_blob']}",
            "RECURSIVE_TREE_TRUNCATED=false",
            "CP80_INTEGRATION_STATUS=NOT_RUN_BY_CP81",
            "FPropertyLayoutValidated=NO",
            "PROBE_EXIT_STATUS=0",
        ]
        RECEIPT.write_text("\n".join(receipt_lines) + "\n", encoding="utf-8")
        archive_file(RECEIPT, f"archive/reports/probes/{RECEIPT.name}", "RECEIPT")
        final = repository_state("REPOSITORY_FINAL")
        require(final["root_entries"] == before["root_entries"] and final["j_txt_blob"] == before["j_txt_blob"],
                "Final repository invariants differ from pre-run state")
        emit("GITHUB_ARCHIVE_STATUS=SUCCESS")
        emit("CP81_REPORT_PATH=" + str(REPORT))
        emit("CP81_TERMINAL_PATH=" + str(TERMINAL))
        emit("CP81_RECEIPT_PATH=" + str(RECEIPT))
    finally:
        if db37 is not None:
            db37.close()
        if db38 is not None:
            db38.close()

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        emit("CP81_STATUS=FAILED")
        emit(f"ERROR={type(exc).__name__}: {exc}")
        emit("FPropertyLayoutValidated=NO")
        emit("CORE_READS=NO")
        emit("IDA_ACCESS=NO")
        emit("LIVE_PROCESS_ACCESS=NO")
        failure_report = TMP / f"SilverPalace_CP37_CP38_SQLite_Recon_CP81_FAILURE_{TAG}.txt"
        failure_report.write_text("\n".join(EVENTS) + "\n", encoding="utf-8")
        try:
            repository_state("REPOSITORY_FAILURE")
            archive_file(failure_report, f"archive/reports/probes/{failure_report.name}", "FAILURE_REPORT")
        except Exception as archive_exc:
            emit(f"FAILURE_ARCHIVE_ERROR={type(archive_exc).__name__}: {archive_exc}")
        raise
