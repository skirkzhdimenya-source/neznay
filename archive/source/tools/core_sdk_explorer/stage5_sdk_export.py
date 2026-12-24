#!/usr/bin/env python3
from __future__ import annotations

import argparse
import collections
import datetime as dt
import gzip
import json
import re
import sqlite3
import struct
import sys
from pathlib import Path
from typing import Any

import stage5_target_config as config


def fail(message: str) -> None:
    raise RuntimeError(message)


def parse_address(value: Any) -> int | None:
    if value in (None, "", "0", "0x0", 0):
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, str):
        try:
            return int(value, 16) if value.lower().startswith("0x") else int(value, 10)
        except ValueError:
            return None
    return None


def fmt_address(value: Any) -> str:
    parsed = parse_address(value)
    return "UNKNOWN" if parsed is None else f"0x{parsed:X}"


def cpp_ident(value: Any, fallback: str) -> str:
    raw = str(value or "")
    text = re.sub(r"[^0-9A-Za-z_]", "_", raw)
    text = re.sub(r"_+", "_", text).strip("_")
    if not text:
        text = fallback
    if text[0].isdigit():
        text = "_" + text
    return text


def comment_text(value: Any) -> str:
    return str(value if value is not None else "UNKNOWN").replace("*/", "* /").replace("\r", " ").replace("\n", " ")


def json_value(value: Any, label: str) -> Any:
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except json.JSONDecodeError as error:
        fail(f"{label}: invalid JSON: {error}")


def json_object(value: Any, label: str) -> dict[str, Any]:
    parsed = json_value(value, label)
    return parsed if isinstance(parsed, dict) else {}


def read_jsonl_gzip(path: Path, label: str) -> list[dict[str, Any]]:
    if not path.is_file():
        fail(f"{label}_NOT_FOUND={path}")
    rows: list[dict[str, Any]] = []
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row, dict):
                fail(f"{label}_ROW_NOT_OBJECT={line_no}")
            rows.append(row)
    return rows


def open_ro(path: Path, label: str) -> sqlite3.Connection:
    if not path.is_file():
        fail(f"{label}_NOT_FOUND={path}")
    uri = f"file:{path.resolve()}?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    mode = db.execute("PRAGMA query_only").fetchone()[0]
    if mode != 1:
        db.close()
        fail(f"{label}_QUERY_ONLY_NOT_ENABLED")
    return db


def table_columns(db: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in db.execute(f"PRAGMA table_info({table})")}


def require_columns(db: sqlite3.Connection, table: str, required: set[str], label: str) -> None:
    available = table_columns(db, table)
    missing = required - available
    if missing:
        fail(f"{label}_SCHEMA_MISMATCH table={table} missing={sorted(missing)} available={sorted(available)}")


def open_inputs(profile: dict[str, Any]) -> tuple[dict[str, sqlite3.Connection], dict[str, Any]]:
    paths = profile["inputs"]
    databases: dict[str, sqlite3.Connection] = {}
    try:
        databases["cp37"] = open_ro(Path(paths["cp37_db"]).expanduser(), "CP37")
        databases["cp38"] = open_ro(Path(paths["cp38_db"]).expanduser(), "CP38")
        databases["cp80"] = open_ro(Path(paths["cp80_db"]).expanduser(), "CP80")
        require_columns(databases["cp37"], "sdk_type", {
            "address", "name", "object_class", "source_category", "super_struct_ref",
            "properties_size_candidate", "source_metadata_json",
        }, "CP37")
        require_columns(databases["cp37"], "sdk_field", {
            "address", "field_name", "field_class", "owner_type_ref", "next_field_ref",
            "element_size_candidate", "offset_internal_candidate", "source_metadata_json",
        }, "CP37")
        require_columns(databases["cp37"], "sdk_property_ref", {
            "source_field_ref", "slot_offset", "relation_kind", "target_address", "target_kind",
            "target_name", "target_export_status", "validation_status", "evidence_basis_json",
        }, "CP37")
        require_columns(databases["cp38"], "sdk_nested_ffield", {
            "address", "field_name", "field_class", "owner_parent_field_ref", "next_field_ref",
            "owner_tag", "name_match", "source_metadata_json",
        }, "CP38")
        require_columns(databases["cp38"], "sdk_nested_ffield_relation", {
            "parent_field_ref", "slot_offset", "nested_field_ref", "nested_field_name",
            "nested_field_class", "validation_status",
        }, "CP38")
        require_columns(databases["cp80"], "ffield_layout", {
            "address", "population", "field_name", "field_class", "owner_ref", "next_field_ref",
            "element_size_0x30", "offset_0x44_raw_candidate", "allocation_size",
            "unknown_header_tail_0x2C_raw_hex", "raw_field_header_hex",
        }, "CP80")
        require_columns(databases["cp80"], "property_class_layout", {
            "field_class", "allocation_size", "allocation_size_hex",
        }, "CP80")
        manifest = {}
        if "layout_manifest" in {
            row[0] for row in databases["cp80"].execute("SELECT name FROM sqlite_master WHERE type='table'")
        }:
            row = databases["cp80"].execute("SELECT * FROM layout_manifest WHERE singleton=1").fetchone()
            if row:
                manifest = dict(row)
        for key in ("cp39_jsonl_gz", "cp96_jsonl_gz"):
            if not Path(paths[key]).expanduser().is_file():
                fail(f"{key.upper()}_NOT_FOUND={paths[key]}")
        return databases, manifest
    except Exception:
        for db in databases.values():
            db.close()
        raise


def array_dim_candidate(tail_hex: Any) -> tuple[int | None, str]:
    if not isinstance(tail_hex, str):
        return None, "UNKNOWN_RAW"
    try:
        raw = bytes.fromhex(tail_hex)
    except ValueError:
        return None, "MALFORMED_RAW"
    if len(raw) != 4:
        return None, "UNKNOWN_RAW"
    value = struct.unpack("<i", raw)[0]
    if value <= 0:
        return value, "INVALID_NONPOSITIVE_CANDIDATE"
    return value, "SUPPORTED_NOT_PROMOTED"


def load_model(databases: dict[str, sqlite3.Connection]) -> dict[str, Any]:
    db37, db38, db80 = databases["cp37"], databases["cp38"], databases["cp80"]
    types: dict[str, dict[str, Any]] = {}
    for raw in db37.execute("SELECT * FROM sdk_type"):
        row = dict(raw)
        row["metadata"] = json_object(row.get("source_metadata_json"), f"sdk_type {row.get('address')}")
        types[row["address"]] = row

    layouts: dict[str, dict[str, Any]] = {}
    for raw in db80.execute("SELECT address, population, field_name, field_class, owner_ref, element_size_0x30, offset_0x44_raw_candidate, allocation_size, unknown_header_tail_0x2C_raw_hex FROM ffield_layout"):
        row = dict(raw)
        dim, dim_status = array_dim_candidate(row.get("unknown_header_tail_0x2C_raw_hex"))
        row["array_dim_candidate"] = dim
        row["array_dim_status"] = dim_status
        layouts[row["address"]] = row

    refs_by_field: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for raw in db37.execute("SELECT source_field_ref, slot_offset, relation_kind, target_address, target_kind, target_name, target_export_status, validation_status, evidence_basis_json FROM sdk_property_ref"):
        row = dict(raw)
        row["evidence_basis"] = json_value(row.get("evidence_basis_json"), "sdk_property_ref evidence")
        refs_by_field[row["source_field_ref"]].append(row)

    nested_by_address: dict[str, dict[str, Any]] = {}
    for raw in db38.execute("SELECT * FROM sdk_nested_ffield"):
        row = dict(raw)
        row["metadata"] = json_object(row.get("source_metadata_json"), f"sdk_nested_ffield {row.get('address')}")
        nested_by_address[row["address"]] = row

    nested_by_parent: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for raw in db38.execute("SELECT * FROM sdk_nested_ffield_relation"):
        row = dict(raw)
        child = nested_by_address.get(row["nested_field_ref"], {})
        row["child_metadata"] = child.get("metadata", {})
        nested_by_parent[row["parent_field_ref"]].append(row)

    for relations in nested_by_parent.values():
        for relation in relations:
            relation["nested_children"] = sorted(
                nested_by_parent.get(relation["nested_field_ref"], []),
                key=lambda x: str(x.get("slot_offset")),
            )

    fields_by_owner: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    field_rows = 0
    for raw in db37.execute("SELECT * FROM sdk_field"):
        row = dict(raw)
        row["metadata"] = json_object(row.get("source_metadata_json"), f"sdk_field {row.get('address')}")
        row["layout"] = layouts.get(row["address"], {})
        row["references"] = refs_by_field.get(row["address"], [])
        row["nested"] = sorted(nested_by_parent.get(row["address"], []), key=lambda x: str(x.get("slot_offset")))
        fields_by_owner[row["owner_type_ref"]].append(row)
        field_rows += 1

    for items in fields_by_owner.values():
        items.sort(key=lambda x: (
            parse_int_candidate(x.get("layout", {}).get("offset_0x44_raw_candidate")) is None,
            parse_int_candidate(x.get("layout", {}).get("offset_0x44_raw_candidate")) or 0,
            str(x.get("field_name") or ""),
            str(x.get("address") or ""),
        ))

    return {
        "types": types,
        "fields_by_owner": fields_by_owner,
        "layouts": layouts,
        "nested_by_address": nested_by_address,
        "nested_by_parent": nested_by_parent,
        "field_rows": field_rows,
    }


def parse_int_candidate(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def load_functions(types: dict[str, dict[str, Any]], cp39_path: Path, runtime_slide: int) -> dict[str, list[dict[str, Any]]]:
    cp39_rows = read_jsonl_gzip(cp39_path, "CP39")
    headers = {
        row.get("address"): row
        for row in cp39_rows
        if row.get("record_type") == "sdk_ufunction_header_candidate" and row.get("address")
    }
    by_owner: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for address, row in types.items():
        if row.get("source_category") != "UFUNCTION":
            continue
        metadata = row.get("metadata", {})
        outer = metadata.get("outer") if isinstance(metadata, dict) else None
        if not isinstance(outer, dict):
            continue
        owner_ref = outer.get("address")
        if not owner_ref:
            continue
        header = headers.get(address)
        flags = None
        func = None
        classification = "HEADER_MISSING"
        sidecar_status = "NOT_AVAILABLE"
        if isinstance(header, dict):
            raw_hex = header.get("raw_header_0xE0_hex")
            try:
                raw = bytes.fromhex(raw_hex) if isinstance(raw_hex, str) else b""
            except ValueError:
                raw = b""
            if len(raw) == 0xE0:
                flags = struct.unpack_from("<I", raw, 0xB0)[0]
                func = struct.unpack_from("<Q", raw, 0xD8)[0]
                candidates = header.get("qword_pointer_slot_candidates")
                if isinstance(candidates, list):
                    matches = [x for x in candidates if isinstance(x, dict) and x.get("offset") == "+0xD8"]
                    if len(matches) == 1:
                        sidecar_status = "MATCH" if parse_address(matches[0].get("value")) == (func or None) else "MISMATCH"
                        classification = str(matches[0].get("target_classification") or "UNKNOWN")
                    else:
                        classification = "D8_CLASSIFICATION_UNKNOWN"
                if func == 0:
                    classification = "NULL"
        native_flag = None if flags is None else bool(flags & 0x400)
        pointer_consistent = sidecar_status == "MATCH"
        pointer_executable = classification == "MAIN_IMAGE_EXEC:__TEXT"
        implementation_va = func if func and pointer_consistent and pointer_executable else None
        ida_ea = None if implementation_va is None or implementation_va < runtime_slide else implementation_va - runtime_slide
        item = {
            "address": address,
            "name": row.get("name"),
            "object_class": row.get("object_class"),
            "owner_ref": owner_ref,
            "owner_name": outer.get("name"),
            "alias_of": metadata.get("alias_of"),
            "canonical_type_ref": metadata.get("canonical_type_ref"),
            "function_flags_raw": flags,
            "func_native_candidate": native_flag,
            "func_pointer_raw_candidate": func,
            "implementation_runtime_va_candidate": implementation_va,
            "implementation_ida_ea_candidate": ida_ea,
            "native_target_classification": classification,
            "d8_sidecar_consistency": sidecar_status,
            "implementation_address_status": (
                "SUPPORTED_BY_CP39_SIDECAR_AND_EXEC_SEGMENT"
                if implementation_va is not None else "NOT_ESTABLISHED"
            ),
            "header_available": isinstance(header, dict),
        }
        by_owner[owner_ref].append(item)
    for items in by_owner.values():
        items.sort(key=lambda x: (str(x.get("name") or ""), str(x.get("address") or "")))
    return by_owner


def nested_pointer_records(nested: dict[str, Any]) -> list[dict[str, Any]]:
    metadata = nested.get("child_metadata") or {}
    records = []
    for slot in metadata.get("pointer_slots_raw", []):
        if not isinstance(slot, dict):
            continue
        uobject = slot.get("uobject")
        if isinstance(uobject, dict) and uobject.get("name"):
            records.append({
                "offset": slot.get("offset"),
                "kind": uobject.get("class_type") or uobject.get("class_name"),
                "name": uobject.get("name"),
                "va": uobject.get("va"),
            })
    for candidate in metadata.get("registry_type_reference_candidates", []):
        if not isinstance(candidate, dict):
            continue
        uobject = candidate.get("uobject")
        if isinstance(uobject, dict) and uobject.get("name"):
            record = {
                "offset": candidate.get("offset"),
                "kind": uobject.get("class_type") or uobject.get("class_name"),
                "name": uobject.get("name"),
                "va": uobject.get("va"),
            }
            if record not in records:
                records.append(record)
    return records


def nested_type_target(nested: dict[str, Any], offset: str, kinds: set[str]) -> str | None:
    matches = {
        str(record["name"])
        for record in nested_pointer_records(nested)
        if record.get("offset") == offset and record.get("kind") in kinds and record.get("name")
    }
    return next(iter(matches)) if len(matches) == 1 else None


def nested_field_cpp_type(nested: dict[str, Any], depth: int = 0) -> tuple[str, str]:
    if depth > 16:
        return "UNKNOWN_TYPE", "nested FField recursion depth exceeded"
    field_class = str(nested.get("nested_field_class") or "UNKNOWN_FIELD_CLASS")
    validation = nested.get("validation_status")
    if validation != "FFIELD_SIGNATURE_AND_OWNER_TAG0_PARENT_VERIFIED":
        return "UNKNOWN_TYPE", f"nested FField relation not validated: {validation}"

    native = {
        "BoolProperty": "bool",
        "Int8Property": "int8_t",
        "Int16Property": "int16_t",
        "IntProperty": "int32_t",
        "Int64Property": "int64_t",
        "UInt16Property": "uint16_t",
        "UInt32Property": "uint32_t",
        "UInt64Property": "uint64_t",
        "FloatProperty": "float",
        "DoubleProperty": "double",
        "NameProperty": "FName",
        "StrProperty": "FString",
        "TextProperty": "FText",
    }
    if field_class in native:
        return native[field_class], ""

    if field_class in {"ByteProperty", "EnumProperty"}:
        target = nested_type_target(nested, "+0x78", {"Enum"})
        if target:
            return cpp_ident(target, "UNKNOWN_ENUM"), f"nested enum reference={target}"
        return "uint8_t", "nested enum type not resolved"

    if field_class == "StructProperty":
        target = nested_type_target(nested, "+0x70", {"ScriptStruct"})
        if target:
            return cpp_ident(target, "UNKNOWN_STRUCT"), f"nested struct reference={target}"
        return "UNKNOWN_STRUCT", "nested struct type not resolved"

    if field_class in {"ObjectProperty", "WeakObjectProperty", "SoftObjectProperty", "LazyObjectProperty"}:
        target = nested_type_target(nested, "+0x70", {"Class"})
        target_name = cpp_ident(target, "UObject") if target else "UObject"
        wrappers = {
            "ObjectProperty": "{0}*",
            "WeakObjectProperty": "TWeakObjectPtr<{0}>",
            "SoftObjectProperty": "TSoftObjectPtr<{0}>",
            "LazyObjectProperty": "TLazyObjectPtr<{0}>",
        }
        note = f"nested class reference={target}" if target else "nested class reference not resolved"
        return wrappers[field_class].format(target_name), note

    if field_class in {"ClassProperty", "SoftClassProperty"}:
        target = nested_type_target(nested, "+0x78", {"Class"})
        if field_class == "ClassProperty":
            if target:
                return f"TSubclassOf<{cpp_ident(target, 'UObject')}>", f"nested class reference={target}"
            return "UClass*", "nested class property meta-type retained as generic"
        target_name = cpp_ident(target, "UObject") if target else "UObject"
        note = f"nested class reference={target}" if target else "nested class reference not resolved"
        return f"TSoftClassPtr<{target_name}>", note

    if field_class == "InterfaceProperty":
        target = nested_type_target(nested, "+0x70", {"Class"})
        if target:
            return f"TScriptInterface<I{cpp_ident(target, 'UNKNOWN_INTERFACE')}>", f"nested interface reference={target}"
        return "TScriptInterface<IUNKNOWN>", "nested interface reference not resolved"

    nested_children = nested.get("nested_children", [])
    nested_by_slot = {
        str(child.get("slot_offset")): child
        for child in nested_children
    }

    def resolve_slot(slot: str) -> tuple[str, str]:
        child = nested_by_slot.get(slot)
        if child is None:
            return "UNKNOWN_ELEMENT", f"nested child at {slot} not found"
        return nested_field_cpp_type(child, depth + 1)

    if field_class == "ArrayProperty":
        element, detail = resolve_slot("+0x78")
        return f"TArray<{element}>", detail
    if field_class == "SetProperty":
        element, detail = resolve_slot("+0x70")
        return f"TSet<{element}>", detail
    if field_class == "MapProperty":
        key_type, key_note = resolve_slot("+0x70")
        value_type, value_note = resolve_slot("+0x78")
        details = "; ".join(x for x in (key_note, value_note) if x)
        return f"TMap<{key_type}, {value_type}>", details
    if field_class == "OptionalProperty":
        value_type, detail = resolve_slot("+0x70")
        return f"TOptional<{value_type}>", detail

    if field_class == "MulticastInlineDelegateProperty":
        return "FMulticastScriptDelegate", ""
    if field_class == "MulticastSparseDelegateProperty":
        return "FMulticastSparseDelegate", ""
    if field_class == "DelegateProperty":
        return "FScriptDelegate", ""
    if field_class == "FieldPathProperty":
        return "FFieldPath", ""
    return "UNKNOWN_TYPE", f"nested field type mapping unknown for {field_class}"


def iter_nested_tree(nested_rows: list[dict[str, Any]], seen: set[str] | None = None, depth: int = 0):
    if seen is None:
        seen = set()
    if depth > 16:
        return
    for nested in nested_rows:
        identity = str(nested.get("nested_field_ref") or nested.get("address") or id(nested))
        if identity in seen:
            continue
        seen.add(identity)
        yield nested
        yield from iter_nested_tree(nested.get("nested_children", []), seen, depth + 1)


def field_cpp_type(row: dict[str, Any]) -> tuple[str, str]:
    field_class = str(row.get("field_class") or "UNKNOWN_FIELD_CLASS")
    refs = row.get("references", [])
    valid_refs = [
        ref for ref in refs
        if ref.get("target_name")
        and ref.get("target_kind") in {"UCLASS", "USCRIPTSTRUCT", "UENUM"}
    ]
    target_ref = valid_refs[0] if valid_refs else None
    target = target_ref.get("target_name") if target_ref else None
    target_kind = target_ref.get("target_kind") if target_ref else None

    native = {
        "BoolProperty": "bool",
        "ByteProperty": "uint8_t",
        "Int8Property": "int8_t",
        "Int16Property": "int16_t",
        "IntProperty": "int32_t",
        "Int64Property": "int64_t",
        "UInt16Property": "uint16_t",
        "UInt32Property": "uint32_t",
        "UInt64Property": "uint64_t",
        "FloatProperty": "float",
        "DoubleProperty": "double",
        "NameProperty": "FName",
        "StrProperty": "FString",
        "TextProperty": "FText",
    }
    if field_class in native:
        if field_class == "ByteProperty" and target_kind == "UENUM":
            return cpp_ident(target, "uint8_t"), f"enum reference={target} ({target_ref.get('target_export_status')})"
        return native[field_class], ""

    if field_class == "ObjectProperty":
        return (f"{cpp_ident(target, 'UObject')}*" if target else "UObject*",
                f"target={target} ({target_kind}, {target_ref.get('target_export_status')})" if target_ref else "target class not resolved")
    if field_class == "ClassProperty":
        return "UClass*", "class meta-type retained as generic"
    if field_class == "StructProperty":
        return (cpp_ident(target, "UNKNOWN_STRUCT") if target and target_kind == "USCRIPTSTRUCT" else "UNKNOWN_STRUCT",
                f"target={target} ({target_kind}, {target_ref.get('target_export_status')})" if target_ref else "target struct not resolved")
    if field_class == "EnumProperty":
        return (cpp_ident(target, "uint8_t") if target and target_kind == "UENUM" else "uint8_t",
                f"target={target} ({target_kind}, {target_ref.get('target_export_status')})" if target_ref else "target enum not resolved")
    if field_class in {"SoftObjectProperty", "SoftClassProperty", "WeakObjectProperty", "LazyObjectProperty"}:
        target_name = cpp_ident(target, "UObject") if target and target_kind == "UCLASS" else "UObject"
        wrappers = {
            "SoftObjectProperty": "TSoftObjectPtr",
            "SoftClassProperty": "TSoftClassPtr",
            "WeakObjectProperty": "TWeakObjectPtr",
            "LazyObjectProperty": "TLazyObjectPtr",
        }
        return f"{wrappers[field_class]}<{target_name}>", (
            f"target={target} ({target_kind}, {target_ref.get('target_export_status')})"
            if target_ref else "target class not resolved"
        )
    if field_class == "InterfaceProperty":
        return (f"TScriptInterface<I{cpp_ident(target, 'UNKNOWN_INTERFACE')}>" if target else "TScriptInterface<IUNKNOWN>",
                f"target={target} ({target_kind}, {target_ref.get('target_export_status')})" if target_ref else "target interface not resolved")

    nested_by_slot = {
        str(child.get("slot_offset")): child
        for child in row.get("nested", [])
    }

    def resolve_slot(slot: str) -> tuple[str, str]:
        child = nested_by_slot.get(slot)
        if child is None:
            return "UNKNOWN_ELEMENT", f"nested child at {slot} not found"
        return nested_field_cpp_type(child)

    if field_class == "ArrayProperty":
        element, detail = resolve_slot("+0x78")
        return f"TArray<{element}>", detail
    if field_class == "SetProperty":
        element, detail = resolve_slot("+0x70")
        return f"TSet<{element}>", detail
    if field_class == "MapProperty":
        key_type, key_note = resolve_slot("+0x70")
        value_type, value_note = resolve_slot("+0x78")
        details = "; ".join(x for x in (key_note, value_note) if x)
        return f"TMap<{key_type}, {value_type}>", details
    if field_class == "OptionalProperty":
        value_type, detail = resolve_slot("+0x70")
        return f"TOptional<{value_type}>", detail

    if field_class == "MulticastInlineDelegateProperty":
        return "FMulticastScriptDelegate", ""
    if field_class == "MulticastSparseDelegateProperty":
        return "FMulticastSparseDelegate", ""
    if field_class == "DelegateProperty":
        return "FScriptDelegate", ""
    if field_class == "FieldPathProperty":
        return "FFieldPath", ""
    return "UNKNOWN_TYPE", f"field type mapping unknown for {field_class}"




def choose_types(types: dict[str, dict[str, Any]], fields_by_owner: dict[str, list[dict[str, Any]]], category: str, limit: int, max_fields: int, profile_name: str, requested_names: list[str] | None = None) -> list[dict[str, Any]]:
    if requested_names is not None:
        names = [name.strip() for name in requested_names]
        if not names or any(not name for name in names):
            fail("INVALID_EXPLICIT_TYPE_NAMES")
        if len(names) > limit:
            fail("EXPLICIT_TYPE_NAMES_EXCEED_LIMIT")
        if len({name.casefold() for name in names}) != len(names):
            fail("DUPLICATE_EXPLICIT_TYPE_NAMES")
        by_name = {}
        for row in types.values():
            if row.get("source_category") == category:
                by_name.setdefault(str(row.get("name") or "").casefold(), []).append(row)
        selected = []
        for name in names:
            matches = by_name.get(name.casefold(), [])
            if len(matches) != 1:
                fail(f"REQUESTED_TYPE_NOT_UNIQUE_OR_MISSING: {category}::{name}; matches={len(matches)}")
            row = matches[0]
            field_count = len(fields_by_owner.get(row["address"], []))
            exception = config.KNOWN_SYNTHETIC_OWNER_EXCEPTIONS.get(str(row.get("name") or ""))
            if (
                exception
                and profile_name in exception.get("profiles", [])
                and exception.get("category") == category
                and field_count == exception.get("expected_field_count")
                and row.get("properties_size_candidate") == exception.get("expected_properties_size_candidate")
            ):
                fail(f"REQUESTED_TYPE_IS_KNOWN_SYNTHETIC_EXCEPTION: {name}")
            if field_count <= 0 or field_count > max_fields:
                fail(f"REQUESTED_TYPE_FIELD_COUNT_OUT_OF_RANGE: {name}; fields={field_count}; max={max_fields}")
            if category == "UCLASS" and row.get("object_class") != "Class":
                fail(f"REQUESTED_TYPE_IS_NOT_UCLASS: {name}")
            selected.append(row)
        return selected

    candidates = []
    for row in types.values():
        if row.get("source_category") != category:
            continue
        field_count = len(fields_by_owner.get(row["address"], []))
        exception = config.KNOWN_SYNTHETIC_OWNER_EXCEPTIONS.get(str(row.get("name") or ""))
        if (
            exception
            and profile_name in exception.get("profiles", [])
            and exception.get("category") == category
            and field_count == exception.get("expected_field_count")
            and row.get("properties_size_candidate") == exception.get("expected_properties_size_candidate")
        ):
            continue
        if field_count <= 0 or field_count > max_fields:
            continue
        if category == "UCLASS" and row.get("object_class") != "Class":
            continue
        candidates.append((field_count, str(row.get("name") or ""), row))
    candidates.sort(key=lambda item: (-item[0], item[1].casefold(), item[2]["address"]))
    if not candidates:
        for row in types.values():
            if row.get("source_category") != category:
                continue
            field_count = len(fields_by_owner.get(row["address"], []))
            exception = config.KNOWN_SYNTHETIC_OWNER_EXCEPTIONS.get(str(row.get("name") or ""))
            if (
                exception
                and profile_name in exception.get("profiles", [])
                and exception.get("category") == category
                and field_count == exception.get("expected_field_count")
                and row.get("properties_size_candidate") == exception.get("expected_properties_size_candidate")
            ):
                continue
            candidates.append((field_count, str(row.get("name") or ""), row))
        candidates.sort(key=lambda item: (-item[0], item[1].casefold(), item[2]["address"]))
    return [item[2] for item in candidates[:limit]]


def add_parent_chain(selected: list[dict[str, Any]], types: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], set[str]]:
    ordered: list[dict[str, Any]] = []
    included: set[str] = set()
    roots = {row["address"] for row in selected}
    for root in selected:
        chain: list[dict[str, Any]] = []
        current = root
        seen = {root["address"]}
        while current.get("super_struct_ref"):
            parent_ref = current["super_struct_ref"]
            if parent_ref in seen:
                break
            seen.add(parent_ref)
            parent = types.get(parent_ref)
            if parent is None:
                break
            chain.append(parent)
            current = parent
        for row in reversed(chain):
            if row["address"] not in included:
                ordered.append(row)
                included.add(row["address"])
        if root["address"] not in included:
            ordered.append(root)
            included.add(root["address"])
    return ordered, roots


def build_enum_rows(
    path: Path,
    limit: int,
    required_names: list[str] | None = None,
) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    rows = read_jsonl_gzip(path, "CP96")
    enums = [
        row for row in rows
        if isinstance(row.get("enum"), str) and isinstance(row.get("entries"), list)
    ]
    enums.sort(key=lambda row: row["enum"].casefold())
    if required_names is None:
        return enums[:limit], [], []

    by_name: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for row in enums:
        by_name[str(row["enum"]).casefold()].append(row)

    selected = []
    missing = []
    ambiguous = []
    for name in sorted(set(required_names), key=str.casefold):
        matches = by_name.get(name.casefold(), [])
        if len(matches) == 1:
            selected.append(matches[0])
        elif not matches:
            missing.append(name)
        else:
            ambiguous.append(name)
    return selected, missing, ambiguous



def collect_required_enum_names(type_rows: list[dict[str, Any]], fields_by_owner: dict[str, list[dict[str, Any]]]) -> list[str]:
    names = set()
    for type_row in type_rows:
        for field in fields_by_owner.get(type_row.get("address"), []):
            for ref in field.get("references", []):
                if ref.get("target_kind") == "UENUM" and ref.get("target_name"):
                    names.add(str(ref["target_name"]))
            for child in iter_nested_tree(field.get("nested", [])):
                for target in nested_pointer_records(child):
                    if target.get("kind") == "Enum" and target.get("name"):
                        names.add(str(target["name"]))
    return sorted(names, key=str.casefold)


def _normalized_type_address(value: Any) -> str | None:
    parsed = parse_address(value)
    return f"0x{parsed:X}" if parsed is not None else None


def collect_referenced_type_rows(
    type_rows: list[dict[str, Any]],
    fields_by_owner: dict[str, list[dict[str, Any]]],
    types: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    by_address = {
        _normalized_type_address(row.get("address")): row
        for row in types.values()
        if _normalized_type_address(row.get("address")) is not None
    }
    by_name: dict[str, dict[str, list[dict[str, Any]]]] = collections.defaultdict(
        lambda: collections.defaultdict(list)
    )
    for row in types.values():
        category = row.get("source_category")
        name = str(row.get("name") or "").casefold()
        if category in {"UCLASS", "USCRIPTSTRUCT"} and name:
            by_name[category][name].append(row)

    included = {row.get("address") for row in type_rows}
    pending = list(type_rows)
    processed = set()
    dependencies: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    unresolved_seen = set()

    while pending:
        owner = pending.pop(0)
        owner_address = owner.get("address")
        if owner_address in processed:
            continue
        processed.add(owner_address)

        candidates: list[tuple[Any, Any, str, Any]] = []
        for field in fields_by_owner.get(owner_address, []):
            field_name = field.get("field_name")

            for ref in field.get("references", []):
                category = ref.get("target_kind")
                name = ref.get("target_name")
                if category in {"UCLASS", "USCRIPTSTRUCT"} and name and str(name) != "Class":
                    candidates.append((ref.get("target_address"), name, category, field_name))

            for child in iter_nested_tree(field.get("nested", [])):
                for pointer in nested_pointer_records(child):
                    name = pointer.get("name")
                    kind = pointer.get("kind")
                    if not name or name == "Class":
                        continue
                    if kind == "Class":
                        candidates.append((pointer.get("va"), name, "UCLASS", field_name))
                    elif kind == "ScriptStruct":
                        candidates.append((pointer.get("va"), name, "USCRIPTSTRUCT", field_name))

        for address, name, category, field_name in candidates:
            address_key = _normalized_type_address(address)
            target_row = by_address.get(address_key) if address_key else None
            if target_row is not None and target_row.get("source_category") != category:
                target_row = None
            if target_row is None:
                matches = by_name.get(category, {}).get(str(name).casefold(), [])
                target_row = matches[0] if len(matches) == 1 else None

            if target_row is None:
                key = (owner.get("name"), field_name, category, str(name), str(address))
                if key not in unresolved_seen:
                    unresolved_seen.add(key)
                    unresolved.append({
                        "owner_type": owner.get("name"),
                        "field_name": field_name,
                        "target_category": category,
                        "target_name": name,
                        "target_address": address,
                        "status": "UNRESOLVED_OR_AMBIGUOUS",
                    })
                continue

            chain, _ = add_parent_chain([target_row], types)
            for dependency in chain:
                dependency_address = dependency.get("address")
                if dependency_address in included:
                    continue
                included.add(dependency_address)
                dependencies.append(dependency)
                pending.append(dependency)

    return dependencies, unresolved



def render_field(row: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    layout = row.get("layout", {})
    offset = parse_int_candidate(layout.get("offset_0x44_raw_candidate"))
    element_size = parse_int_candidate(layout.get("element_size_0x30"))
    array_dim = layout.get("array_dim_candidate")
    array_status = layout.get("array_dim_status", "UNKNOWN_RAW")
    field_type, type_note = field_cpp_type(row)
    address = row.get("address")
    field_name = row.get("field_name")
    name = cpp_ident(field_name, f"Unnamed_{str(address)[-6:]}")
    notes = [f"FField={address}"]
    notes.append(f"Offset_Internal candidate +0x44={hex(offset) if offset is not None else 'UNKNOWN'}")
    notes.append(f"ElementSize +0x30={hex(element_size) if element_size is not None else 'UNKNOWN'}")
    notes.append(f"ArrayDim +0x2C={array_dim if array_dim is not None else 'UNKNOWN'} [{array_status}]")
    notes.append(f"FField allocation size={hex(layout.get('allocation_size')) if layout.get('allocation_size') else 'UNKNOWN'}")
    if field_name in (None, "", "None"):
        notes.append(f"original field name={field_name!r}")
    if type_note:
        notes.append(type_note)
    nested = row.get("nested", [])
    for child in nested:
        child_name = child.get("nested_field_name")
        notes.append(f"nested +{child.get('slot_offset')}={child_name} ({child.get('nested_field_class')}); {child.get('validation_status')}")
    declaration = f"    {field_type} {name}; // " + "; ".join(comment_text(x) for x in notes)
    record = {
        "address": address,
        "name": field_name,
        "cpp_name_candidate": name,
        "field_class": row.get("field_class"),
        "cpp_type_candidate": field_type,
        "owner_type_ref": row.get("owner_type_ref"),
        "offset_internal_candidate": offset,
        "element_size_candidate": element_size,
        "array_dim_candidate": array_dim,
        "array_dim_status": array_status,
        "ffield_allocation_size": layout.get("allocation_size"),
        "references": row.get("references", []),
        "nested_fields": nested,
    }
    return declaration, record


def render_function(function: dict[str, Any], parameter_fields: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
    name = cpp_ident(function.get("name"), f"Function_{str(function.get('address'))[-6:]}")
    params = []
    for row in parameter_fields:
        layout = row.get("layout", {})
        params.append({
            "name": row.get("field_name"),
            "field_class": row.get("field_class"),
            "offset_internal_candidate": parse_int_candidate(layout.get("offset_0x44_raw_candidate")),
        })
    comment = [
        f"UFunction object={function.get('address')}",
        f"FUNC_Native={function.get('func_native_candidate')}",
        f"raw +0xD8={fmt_address(function.get('func_pointer_raw_candidate'))}",
        f"implementation runtime VA={fmt_address(function.get('implementation_runtime_va_candidate'))}",
        f"IDA EA candidate={fmt_address(function.get('implementation_ida_ea_candidate'))}",
        f"target={function.get('native_target_classification')}",
        f"+0xD8 sidecar={function.get('d8_sidecar_consistency')}",
        f"address status={function.get('implementation_address_status')}",
        f"parameters={len(params)}",
    ]
    if function.get("alias_of"):
        comment.append(f"alias_of={function.get('alias_of')}")
    declaration = f"    void {name}(); // " + "; ".join(comment_text(x) for x in comment)
    record = {**function, "parameters": params}
    return declaration, record


def render_type(type_row: dict[str, Any], fields: list[dict[str, Any]], functions: list[dict[str, Any]], fields_by_owner: dict[str, list[dict[str, Any]]], types: dict[str, dict[str, Any]], profile: dict[str, Any], root: bool) -> tuple[list[str], dict[str, Any]]:
    category = type_row.get("source_category")
    is_struct = category == "USCRIPTSTRUCT"
    keyword = "struct" if is_struct else "class"
    name = cpp_ident(type_row.get("name"), f"Type_{str(type_row.get('address'))[-6:]}")
    parent = types.get(type_row.get("super_struct_ref"))
    parent_name = cpp_ident(parent.get("name"), "UNKNOWN_PARENT") if parent else None
    size = parse_int_candidate(type_row.get("properties_size_candidate"))
    lines = []
    if root:
        lines.append(f"// PREVIEW ROOT: {type_row.get('name')} ({type_row.get('address')})")
    else:
        lines.append(f"// INHERITANCE DEPENDENCY: {type_row.get('name')} ({type_row.get('address')})")
    head = f"{keyword} {name}"
    if parent_name:
        head += f" : public {parent_name}"
    head += " {"
    lines.append(head)
    if size is not None:
        lines.append(f"    // PropertiesSize candidate +0x58 = 0x{size:X}; not promoted to confirmed allocation extent.")
    else:
        lines.append("    // PropertiesSize candidate +0x58 = UNKNOWN.")
    lines.append(f"    // Type address = {type_row.get('address')}; source category = {category}; object class = {type_row.get('object_class')}.")
    if type_row.get("super_struct_ref") and parent is None:
        lines.append(f"    // SUPER STRUCT UNRESOLVED: {type_row.get('super_struct_ref')}; base declaration intentionally omitted.")
    if not fields:
        lines.append("    // No local FField rows found for this owner in CP37.")
    field_records = []
    for row in fields:
        declaration, record = render_field(row)
        lines.append(declaration)
        field_records.append(record)
    function_records = []
    for function in functions:
        param_fields = fields_by_owner.get(function.get("address"), [])
        declaration, record = render_function(function, param_fields)
        lines.append(declaration)
        function_records.append(record)
    lines.append("};")
    type_record = {
        "address": type_row.get("address"),
        "name": type_row.get("name"),
        "cpp_name_candidate": name,
        "source_category": category,
        "object_class": type_row.get("object_class"),
        "super_struct_ref": type_row.get("super_struct_ref"),
        "super_struct_name": parent.get("name") if parent else None,
        "properties_size_candidate": size,
        "properties_size_status": "CANDIDATE_NOT_PROMOTED",
        "is_preview_root": root,
        "fields": field_records,
        "functions": function_records,
    }
    return lines, type_record


def render_enums(enums: list[dict[str, Any]]) -> tuple[list[str], list[dict[str, Any]]]:
    lines = ["", "// ENUM INVENTORY", "// Values below are preserved as signed int64; target underlying type remains UNKNOWN."]
    records = []
    for enum in enums:
        name = cpp_ident(enum.get("enum"), "UNKNOWN_ENUM")
        entries = []
        lines.append("")
        lines.append(f"/* enum {name} @ {enum.get('object_va')} | CppForm={enum.get('cpp_form')} [{enum.get('cpp_form')} is a candidate]")
        lines.append("enum " + name + " {")
        for entry in enum.get("entries", []):
            member_name = entry.get("fname_display_name_candidate") or entry.get("name") or f"Value_{entry.get('index', 0)}"
            member_ident = cpp_ident(member_name, f"Value_{entry.get('index', 0)}")
            value = entry.get("value_signed")
            value_text = str(value) if isinstance(value, int) else "UNKNOWN_VALUE"
            lines.append(f"    {member_ident} = {value_text}, // FName id={entry.get('entry_id')} number={entry.get('fname_number_raw')}; displayed name is a candidate")
            entries.append({
                "index": entry.get("index"),
                "name": member_name,
                "base_name": entry.get("name"),
                "fname_entry_id": entry.get("entry_id"),
                "fname_number_raw": entry.get("fname_number_raw"),
                "value_signed_int64": value,
            })
        lines.append("}; */")
        records.append({
            "name": enum.get("enum"),
            "address": enum.get("object_va"),
            "class": enum.get("class"),
            "cpp_type_candidate": enum.get("cpp_type"),
            "cpp_type_status": enum.get("cpp_type_status"),
            "cpp_form_candidate": enum.get("cpp_form"),
            "entries": entries,
        })
    return lines, records


def render_compatibility(old_db_path: Path, new_db_path: Path, old_profile: dict[str, Any], new_profile: dict[str, Any]) -> list[str]:
    old = open_ro(old_db_path, "OLD_CP80")
    new = open_ro(new_db_path, "NEW_LAYOUT")
    try:
        required = {"field_class", "allocation_size", "element_size_0x30", "offset_0x44_raw_candidate", "unknown_header_tail_0x2C_raw_hex"}
        require_columns(old, "ffield_layout", required, "OLD_CP80")
        require_columns(new, "ffield_layout", required, "NEW_LAYOUT")
        old_sizes = {r[0]: r[1] for r in old.execute("SELECT field_class,allocation_size FROM property_class_layout")}
        new_sizes = {r[0]: r[1] for r in new.execute("SELECT field_class,allocation_size FROM property_class_layout")}
        old_classes = {r[0] for r in old.execute("SELECT DISTINCT field_class FROM ffield_layout")}
        new_classes = {r[0] for r in new.execute("SELECT DISTINCT field_class FROM ffield_layout")}
        lines = ["STAGE5_LAYOUT_COMPATIBILITY", f"OLD_CP80={old_db_path}", f"NEW_LAYOUT={new_db_path}"]
        for section in ("image", "globals", "offsets"):
            old_values = old_profile.get(section, {}) or {}
            new_values = new_profile.get(section, {}) or {}
            for key in sorted(old_values.keys() | new_values.keys()):
                left = old_values.get(key)
                right = new_values.get(key)
                if isinstance(left, dict):
                    left = left.get("value")
                if isinstance(right, dict):
                    right = right.get("value")
                if right is None:
                    status = "NEW_PROFILE_NOT_CONFIGURED"
                elif left == right:
                    status = "UNCHANGED"
                else:
                    status = "CHANGED"
                if status != "UNCHANGED":
                    lines.append(f"CONFIG_{section.upper()}_{key}={status}: old={left!r}; new={right!r}")
        lines.append(f"FIELD_CLASSES_ADDED={sorted(new_classes-old_classes)}")
        lines.append(f"FIELD_CLASSES_MISSING={sorted(old_classes-new_classes)}")
        size_changes = {k: (old_sizes.get(k), new_sizes.get(k)) for k in old_sizes.keys() | new_sizes.keys() if old_sizes.get(k) != new_sizes.get(k)}
        lines.append(f"FFIELD_ALLOCATION_SIZE_CHANGES={size_changes}")
        for column, title in (("element_size_0x30", "ELEMENT_SIZE_VALUE_CHANGES"), ("offset_0x44_raw_candidate", "OFFSET_0x44_VALUE_CHANGES"), ("unknown_header_tail_0x2C_raw_hex", "ARRAYDIM_0x2C_RAW_VALUE_CHANGES")):
            old_values = collections.Counter((str(r[0]), str(r[1])) for r in old.execute(f"SELECT field_class,{column} FROM ffield_layout"))
            new_values = collections.Counter((str(r[0]), str(r[1])) for r in new.execute(f"SELECT field_class,{column} FROM ffield_layout"))
            changed = {}
            for field_class in sorted(old_classes | new_classes):
                left = collections.Counter({value: count for (kind, value), count in old_values.items() if kind == field_class})
                right = collections.Counter({value: count for (kind, value), count in new_values.items() if kind == field_class})
                if left != right:
                    old_only = left - right
                    new_only = right - left
                    changed[field_class] = {
                        "old_unique": len(left),
                        "new_unique": len(right),
                        "old_rows": sum(left.values()),
                        "new_rows": sum(right.values()),
                        "values_removed": old_only.most_common(12),
                        "values_added": new_only.most_common(12),
                    }
            lines.append(f"{title}={changed}")
        lines.extend([
            "NOTE=Differences are diagnostic only. Field populations and exact value counts are not launch gates.",
            "NOTE=This compares saved layout-model databases; it does not inspect a live process or core by itself.",
        ])
        return lines
    finally:
        old.close()
        new.close()


def run_export(args: argparse.Namespace) -> None:
    profile = config.BUILD_PROFILES.get(args.profile)
    if profile is None:
        fail(f"UNKNOWN_BUILD_PROFILE={args.profile}")
    required_paths = profile.get("inputs", {})
    if not required_paths:
        fail(f"PROFILE_INPUTS_NOT_CONFIGURED={args.profile}")

    databases, layout_manifest = open_inputs(profile)
    try:
        model = load_model(databases)
        types = model["types"]
        fields_by_owner = model["fields_by_owner"]
        class_roots = choose_types(types, fields_by_owner, "UCLASS", args.limit_classes, args.max_fields, args.profile, args.class_names)
        struct_roots = choose_types(types, fields_by_owner, "USCRIPTSTRUCT", args.limit_structs, args.max_fields, args.profile, args.struct_names)
        class_types, class_root_refs = add_parent_chain(class_roots, types)
        struct_types, struct_root_refs = add_parent_chain(struct_roots, types)
        selected_type_rows = []
        seen = set()
        for row in class_types + struct_types:
            if row["address"] not in seen:
                seen.add(row["address"])
                selected_type_rows.append(row)

        dependency_type_rows, unresolved_type_dependencies = collect_referenced_type_rows(
            selected_type_rows, fields_by_owner, types
        )
        for row in dependency_type_rows:
            if row["address"] not in seen:
                seen.add(row["address"])
                selected_type_rows.append(row)

        slide = profile.get("image", {}).get("runtime_slide")
        if not isinstance(slide, int):
            fail(f"RUNTIME_SLIDE_NOT_CONFIGURED={args.profile}")
        functions_by_owner = load_functions(types, Path(required_paths["cp39_jsonl_gz"]).expanduser(), slide)
        required_enum_names = collect_required_enum_names(selected_type_rows, fields_by_owner)
        enum_rows, missing_enum_names, ambiguous_enum_names = build_enum_rows(
            Path(required_paths["cp96_jsonl_gz"]).expanduser(),
            args.limit_enums,
            required_enum_names,
        )

        class_names = [r.get("name") for r in class_roots]
        struct_names = [r.get("name") for r in struct_roots]
        known_exception_records = []
        for type_row in types.values():
            exception = config.KNOWN_SYNTHETIC_OWNER_EXCEPTIONS.get(str(type_row.get("name") or ""))
            exception_matches = (
                exception
                and args.profile in exception.get("profiles", [])
                and exception.get("category") == type_row.get("source_category")
                and len(fields_by_owner.get(type_row.get("address"), [])) == exception.get("expected_field_count")
                and type_row.get("properties_size_candidate") == exception.get("expected_properties_size_candidate")
            )
            if exception_matches:
                known_exception_records.append({
                    "address": type_row.get("address"),
                    "name": type_row.get("name"),
                    "category": type_row.get("source_category"),
                    "properties_size_candidate": type_row.get("properties_size_candidate"),
                    "field_count": len(fields_by_owner.get(type_row.get("address"), [])),
                    "status": exception["status"],
                    "reason": exception["reason"],
                })

        generated = [
            "// Silver Palace SDK preview",
            f"// Target build: {profile['build_version']}",
            "// Generated from saved reflection metadata. This is a reviewable reconstruction, not a fully confirmed compiler header.",
            "// UNKNOWN/CANDIDATE labels are intentional and must not be silently promoted.",
            "// Known CP101 synthetic owner exceptions are not rendered as ordinary storage fields.",
            "#pragma once",
            "",
        ]
        type_records = []
        all_root_refs = class_root_refs | struct_root_refs
        for row in selected_type_rows:
            fields = fields_by_owner.get(row["address"], [])
            funcs = functions_by_owner.get(row["address"], []) if row["source_category"] == "UCLASS" else []
            lines, record = render_type(row, fields, funcs, fields_by_owner, types, profile, row["address"] in all_root_refs)
            generated.extend(lines)
            generated.append("")
            type_records.append(record)
        enum_lines, enum_records = render_enums(enum_rows)
        generated.extend(enum_lines)

        tag = dt.datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
        out_base = f"SilverPalace_SDK_Preview_{profile['build_version']}_{tag}"
        output_dir = Path(args.output_dir).expanduser() if args.output_dir else Path(config.REPORT_DIR)
        output_dir.mkdir(parents=True, exist_ok=True)
        header_path = output_dir / f"{out_base}.hpp"
        json_path = output_dir / f"{out_base}.json"
        report_path = output_dir / f"{out_base}.txt"
        for path in (header_path, json_path, report_path):
            if path.exists():
                fail(f"REFUSING_TO_OVERWRITE={path}")

        selected_functions = [fn for owner in functions_by_owner.values() for fn in owner if fn.get("owner_ref") in seen]
        data = {
            "target_build": profile["build_version"],
            "preview": True,
            "types": type_records,
            "enums": enum_records,
            "required_enum_names": required_enum_names,
            "missing_enum_names": missing_enum_names,
            "ambiguous_enum_names": ambiguous_enum_names,
            "referenced_type_dependency_count": len(dependency_type_rows),
            "unresolved_type_dependencies": unresolved_type_dependencies,
            "known_synthetic_owner_exceptions": known_exception_records,
            "notes": [
                "PropertiesSize +0x58 is a candidate, not confirmed allocation extent.",
                "Offset_Internal +0x44 is supported but not promoted to confirmed target-build member identity.",
                "ArrayDim +0x2C is supported but not promoted; raw header value is preserved as a candidate.",
                "FProperty physical layout is not claimed as fully validated.",
                "Enum underlying type remains unknown; signed int64 values are preserved verbatim.",
                "Function implementation addresses are emitted only when CP39 +0xD8 sidecar agrees and classifies as MAIN_IMAGE_EXEC:__TEXT.",
            ],
            "config": {
                "image": profile.get("image"),
                "globals": profile.get("globals"),
                "offsets": profile.get("offsets"),
            },
        }
        header_path.write_text("\n".join(generated) + "\n", encoding="utf-8")
        json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        report_lines = [
            "SILVER PALACE SDK STAGE 5 — FIRST PREVIEW",
            f"TARGET_BUILD={profile['build_version']}",
            "INPUTS_OPENED_READ_ONLY=YES",
            "INPUT_SQLITE_WRITES=0",
            f"CP37_TYPES={len(types)}",
            f"CP37_FIELDS={model['field_rows']}",
            f"CP38_NESTED_FIELDS={len(model['nested_by_address'])}",
            f"CP80_FIELD_LAYOUT_ROWS={len(model['layouts'])}",
            f"PREVIEW_CLASS_ROOTS={len(class_roots)}",
            f"PREVIEW_CLASS_NAMES={class_names}",
            f"PREVIEW_STRUCT_ROOTS={len(struct_roots)}",
            f"PREVIEW_STRUCT_NAMES={struct_names}",
            f"TYPES_INCLUDING_PARENT_AND_REFERENCED_DEPENDENCIES={len(type_records)}",
            f"FUNCTIONS_FOR_INCLUDED_TYPES={len(selected_functions)}",
            f"ENUMS_PREVIEWED={len(enum_records)}",
            f"ENUM_ENTRIES_PREVIEWED={sum(len(x['entries']) for x in enum_records)}",
            f"ENUMS_REQUIRED_BY_REFERENCES={required_enum_names}",
            f"ENUMS_MISSING_FROM_CP96={missing_enum_names}",
            f"ENUMS_AMBIGUOUS_IN_CP96={ambiguous_enum_names}",
            f"REFERENCED_TYPE_DEPENDENCIES_ADDED={len(dependency_type_rows)}",
            f"REFERENCED_TYPE_DEPENDENCIES_UNRESOLVED={unresolved_type_dependencies}",
            f"KNOWN_SYNTHETIC_EXCEPTIONS_EXCLUDED_FROM_MEMBER_RENDERING={known_exception_records}",
            f"IMAGE_PREFERRED_BASE={fmt_address(profile['image'].get('preferred_base'))}",
            f"RUNTIME_SLIDE={fmt_address(slide)}",
            f"UOBJECT_ARRAY_PREFERRED_VA={fmt_address(profile['globals'].get('uobject_array_preferred_va'))}",
            f"UOBJECT_ARRAY_RUNTIME_VA={fmt_address(profile['globals'].get('uobject_array_runtime_va'))}",
            f"FNAME_NAME_REGISTRY_RUNTIME_VA={fmt_address(profile['globals'].get('fname_name_registry_runtime_va'))}",
            f"CP80_FPROPERTY_LAYOUT_VALIDATED={layout_manifest.get('fproperty_layout_validated', 'UNKNOWN')}",
            f"HEADER_OUTPUT={header_path}",
            f"JSON_OUTPUT={json_path}",
            "", "LIMITATIONS",
            "PropertiesSize +0x58: candidate only.",
            "Offset_Internal +0x44: supported candidate, not promoted.",
            "ArrayDim +0x2C: supported candidate, not promoted.",
            "Enum underlying type: UNKNOWN; values retained as signed int64.",
            "Function implementation addresses are emitted only when CP39 +0xD8 sidecar agrees and classifies as MAIN_IMAGE_EXEC:__TEXT.",
            "This run is intentionally limited to a small review sample; it is not the full SDK export.",
        ]
        report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
        print("\n".join(report_lines))
    finally:
        for db in databases.values():
            db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="First practical Silver Palace SDK exporter")
    parser.add_argument("--profile", default=config.ACTIVE_PROFILE)
    parser.add_argument("--limit-classes", type=int, default=config.DEFAULT_LIMIT_CLASSES)
    parser.add_argument("--limit-structs", type=int, default=config.DEFAULT_LIMIT_STRUCTS)
    parser.add_argument("--class-names", nargs="+", default=None)
    parser.add_argument("--struct-names", nargs="+", default=None)
    parser.add_argument("--limit-enums", type=int, default=config.DEFAULT_LIMIT_ENUMS)
    parser.add_argument("--max-fields", type=int, default=config.MAX_PREVIEW_FIELDS_PER_TYPE)
    parser.add_argument("--output-dir", default=None)
    parser.add_argument("--compare-layout-db", default=None, help="Compare a newly generated layout DB against the 1.0.0.31 baseline; diagnostic only.")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        if array_dim_candidate("02000000") != (2, "SUPPORTED_NOT_PROMOTED"):
            fail("SELF_TEST_ARRAYDIM_CANDIDATE_FAILED")
        if array_dim_candidate("00000000")[1] != "INVALID_NONPOSITIVE_CANDIDATE":
            fail("SELF_TEST_ARRAYDIM_ZERO_FAILED")
        if parse_address("0x10") != 16 or parse_address("0x0") is not None:
            fail("SELF_TEST_ADDRESS_FAILED")
        fake = {
            "0x1": {"address": "0x1", "super_struct_ref": "0x2"},
            "0x2": {"address": "0x2", "super_struct_ref": "0x3"},
            "0x3": {"address": "0x3", "super_struct_ref": None},
        }
        ordered, roots = add_parent_chain([fake["0x1"]], fake)
        if [row["address"] for row in ordered] != ["0x3", "0x2", "0x1"] or roots != {"0x1"}:
            fail("SELF_TEST_PARENT_ORDER_FAILED")
        if json_value('[{"status":"ok"}]', "self-test") != [{"status": "ok"}]:
            fail("SELF_TEST_JSON_LIST_FAILED")

        valid_nested_status = "FFIELD_SIGNATURE_AND_OWNER_TAG0_PARENT_VERIFIED"
        array_fixture = {
            "field_class": "ArrayProperty",
            "nested": [{
                "slot_offset": "+0x78",
                "nested_field_class": "IntProperty",
                "validation_status": valid_nested_status,
                "child_metadata": {"pointer_slots_raw": []},
                "nested_children": [],
            }],
        }
        if field_cpp_type(array_fixture)[0] != "TArray<int32_t>":
            fail("SELF_TEST_NESTED_ARRAY_TYPE_FAILED")

        map_fixture = {
            "field_class": "MapProperty",
            "nested": [
                {
                    "slot_offset": "+0x70",
                    "nested_field_class": "IntProperty",
                    "validation_status": valid_nested_status,
                    "child_metadata": {"pointer_slots_raw": []},
                    "nested_children": [],
                },
                {
                    "slot_offset": "+0x78",
                    "nested_field_class": "StructProperty",
                    "validation_status": valid_nested_status,
                    "child_metadata": {
                        "pointer_slots_raw": [{
                            "offset": "+0x70",
                            "uobject": {"class_type": "ScriptStruct", "name": "SPTestRow", "va": "0x2"},
                        }]
                    },
                    "nested_children": [],
                },
            ],
        }
        if field_cpp_type(map_fixture)[0] != "TMap<int32_t, SPTestRow>":
            fail("SELF_TEST_NESTED_MAP_TYPE_FAILED")

        set_fixture = {
            "field_class": "SetProperty",
            "nested": [{
                "slot_offset": "+0x70",
                "nested_field_class": "EnumProperty",
                "validation_status": valid_nested_status,
                "child_metadata": {
                    "pointer_slots_raw": [{
                        "offset": "+0x78",
                        "uobject": {"class_type": "Enum", "name": "ESPTest"},
                    }]
                },
                "nested_children": [],
            }],
        }
        if field_cpp_type(set_fixture)[0] != "TSet<ESPTest>":
            fail("SELF_TEST_NESTED_SET_ENUM_TYPE_FAILED")

        direct_enum_fixture = {
            "field_class": "EnumProperty",
            "references": [{
                "target_kind": "UENUM",
                "target_name": "ESPTest",
                "target_export_status": "UOBJECT_REGISTRY_STUB_ONLY",
            }],
        }
        if field_cpp_type(direct_enum_fixture)[0] != "ESPTest":
            fail("SELF_TEST_DIRECT_ENUM_TYPE_FAILED")

        required_enum_test = collect_required_enum_names(
            [{"address": "0x1"}],
            {"0x1": [{
                "references": direct_enum_fixture["references"],
                "nested": [],
            }]},
        )
        if required_enum_test != ["ESPTest"]:
            fail("SELF_TEST_REQUIRED_ENUM_DISCOVERY_FAILED")

        dependency_types = {
            "0x1": {
                "address": "0x1", "name": "Owner",
                "source_category": "USCRIPTSTRUCT", "super_struct_ref": None,
            },
            "0x2": {
                "address": "0x2", "name": "Dependency",
                "source_category": "USCRIPTSTRUCT", "super_struct_ref": None,
            },
        }
        dependency_fields = {
            "0x1": [{
                "field_class": "StructProperty",
                "field_name": "NestedValue",
                "references": [{
                    "target_kind": "USCRIPTSTRUCT",
                    "target_name": "Dependency",
                    "target_address": "0x2",
                }],
                "nested": [],
            }],
            "0x2": [],
        }
        dependency_types["0x3"] = {
            "address": "0x3", "name": "ReferencedComponent",
            "source_category": "UCLASS", "super_struct_ref": None,
        }
        dependency_fields["0x1"][0]["references"].append({
            "target_kind": "UCLASS",
            "target_name": "ReferencedComponent",
            "target_address": "0x3",
        })
        dependency_rows, unresolved_rows = collect_referenced_type_rows(
            [dependency_types["0x1"]], dependency_fields, dependency_types
        )
        if [row["name"] for row in dependency_rows] != ["Dependency", "ReferencedComponent"] or unresolved_rows:
            fail("SELF_TEST_REFERENCED_TYPE_DEPENDENCY_CLOSURE_FAILED")

        print("STAGE5_CONTAINER_ENUM_AND_TYPE_DEPENDENCY_TESTS=PASS")
        print("STAGE5_SELF_TEST=PASS")
        return

    if args.compare_layout_db:
        profile = config.BUILD_PROFILES[args.profile]
        old_profile = config.BUILD_PROFILES["1.0.0.31"]
        lines = render_compatibility(
            Path(old_profile["inputs"]["cp80_db"]).expanduser(),
            Path(args.compare_layout_db).expanduser(),
            old_profile,
            profile,
        )
        print("\n".join(lines))
        return

    if args.limit_classes < 0 or args.limit_structs < 0 or args.limit_enums < 0 or args.max_fields < 1:
        fail("INVALID_PREVIEW_LIMIT")
    run_export(args)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"STAGE5_EXPORT_ERROR={type(error).__name__}: {error}", file=sys.stderr)
        raise
