#!/usr/bin/env python3
from __future__ import annotations

import argparse
import collections
import csv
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
        for key in ("cp32_jsonl_gz", "cp39_jsonl_gz", "cp84_callable_csv", "cp96_jsonl_gz"):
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




def parse_integer_candidate(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            return int(text, 0)
        except ValueError:
            try:
                return int(text, 10)
            except ValueError:
                return None
    return None


def decode_bool_property_descriptor(metadata: dict[str, Any]) -> dict[str, Any]:
    values = metadata.get("candidate_pointer_values")
    source = "CP37_CANDIDATE_POINTER_VALUES"
    raw_value = None

    if isinstance(values, dict):
        raw_value = values.get("+0x70")
        raw_qword = parse_integer_candidate(raw_value)
    else:
        extension_hex = metadata.get("raw_extension_0x30_to_0x8F_hex")
        if metadata.get("extension_read_status") != "OK" or not isinstance(extension_hex, str):
            return {"status": "MISSING_CP37_POINTER_VALUES_AND_CP38_EXTENSION"}
        try:
            extension = bytes.fromhex(extension_hex)
        except ValueError:
            return {"status": "INVALID_CP38_EXTENSION_HEX"}
        if len(extension) < 0x48:
            return {
                "extension_length": len(extension),
                "status": "CP38_EXTENSION_TOO_SHORT_FOR_PLUS_0X70",
            }
        raw_qword = int.from_bytes(extension[0x40:0x48], "little", signed=False)
        source = "CP38_NESTED_EXTENSION_BYTES"

    if raw_qword is None or raw_qword < 0 or raw_qword > 0xFFFFFFFFFFFFFFFF:
        return {
            "raw_qword_0x70_candidate": raw_value,
            "source": source,
            "status": "MISSING_OR_INVALID_RAW_QWORD",
        }

    raw = raw_qword.to_bytes(8, "little", signed=False)
    descriptor = raw[:4]
    field_size, byte_offset, byte_mask, field_mask = descriptor
    descriptor_hex = descriptor.hex().upper()
    if not 1 <= field_size <= 8:
        status = "INVALID_FIELD_SIZE"
        kind = "UNKNOWN"
    elif not 0 <= byte_offset <= 7:
        status = "INVALID_BYTE_OFFSET"
        kind = "UNKNOWN"
    elif byte_mask <= 0 or (byte_mask & (byte_mask - 1)) != 0:
        status = "INVALID_BYTE_MASK"
        kind = "UNKNOWN"
    elif field_mask == 0xFF and byte_mask == 1:
        status = "CP65_RULE_MATCH"
        kind = "NATIVE_BOOL"
    elif field_mask == byte_mask:
        status = "CP65_RULE_MATCH"
        kind = "BITFIELD"
    else:
        status = "INVALID_FIELD_MASK"
        kind = "UNKNOWN"

    return {
        "raw_qword_0x70_candidate": raw_qword,
        "descriptor_bytes_hex": descriptor_hex,
        "field_size": field_size,
        "byte_offset": byte_offset,
        "byte_mask": byte_mask,
        "field_mask": field_mask,
        "kind": kind,
        "status": status,
        "source": source,
        "semantic_basis": "CP65 full-population BoolProperty descriptor rule",
        "offset_internal_status": (
            "NOT_INTERPRETED_FOR_NESTED_PROPERTY"
            if source == "CP38_NESTED_EXTENSION_BYTES"
            else "CANDIDATE_NOT_PROMOTED"
        ),
    }


def property_header_candidates(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "value_0x34_raw_candidate": row.get("value_34_raw"),
        "property_flags_0x38_raw_candidate": row.get("flags_38_raw_candidate"),
        "value_0x40_raw_candidate": row.get("value_40_raw"),
        "status": "RAW_CANDIDATES_NOT_SEMANTICALLY_PROMOTED",
    }


def summarize_bool_properties(type_records: list[dict[str, Any]]) -> dict[str, Any]:
    records = [
        field
        for type_record in type_records
        for field in type_record.get("fields", [])
        if field.get("field_class") == "BoolProperty"
    ]
    nested_records = [
        child
        for type_record in type_records
        for field in type_record.get("fields", [])
        for child in field.get("nested_fields", [])
        if child.get("nested_field_class") == "BoolProperty"
    ]
    nested_kind_counts = collections.Counter(
        str((child.get("bool_property_descriptor") or {}).get("kind") or "UNKNOWN")
        for child in nested_records
    )
    nested_status_counts = collections.Counter(
        str((child.get("bool_property_descriptor") or {}).get("status") or "NOT_EXPORTED")
        for child in nested_records
    )
    kind_counts = collections.Counter()
    status_counts = collections.Counter()
    groups: dict[tuple[Any, Any], list[dict[str, Any]]] = collections.defaultdict(list)
    for field in records:
        descriptor = field.get("bool_property_descriptor") or {}
        kind_counts[str(descriptor.get("kind") or "UNKNOWN")] += 1
        status_counts[str(descriptor.get("status") or "NOT_EXPORTED")] += 1
        owner = field.get("owner_type_ref")
        offset = field.get("offset_internal_candidate")
        if owner is not None and offset is not None and descriptor.get("status") == "CP65_RULE_MATCH":
            groups[(owner, offset)].append(field)

    byte_mask_overlap_pairs = 0
    effective_mask_overlap_pairs = 0
    multi_groups = []
    for (owner, offset), members in groups.items():
        if len(members) < 2:
            continue
        byte_masks = [
            int((field.get("bool_property_descriptor") or {}).get("byte_mask") or 0)
            for field in members
        ]
        field_masks = [
            int((field.get("bool_property_descriptor") or {}).get("field_mask") or 0)
            for field in members
        ]
        for index, mask in enumerate(byte_masks):
            for other in byte_masks[index + 1:]:
                if mask & other:
                    byte_mask_overlap_pairs += 1
        for index, mask in enumerate(field_masks):
            for other in field_masks[index + 1:]:
                if mask & other:
                    effective_mask_overlap_pairs += 1
        if len(multi_groups) < 20:
            multi_groups.append({
                "owner_type_ref": owner,
                "offset_internal_candidate": offset,
                "fields": [
                    {
                        "name": field.get("name"),
                        "byte_mask": (field.get("bool_property_descriptor") or {}).get("byte_mask"),
                        "field_mask": (field.get("bool_property_descriptor") or {}).get("field_mask"),
                        "kind": (field.get("bool_property_descriptor") or {}).get("kind"),
                    }
                    for field in members
                ],
            })

    return {
        "bool_property_count": len(records),
        "nested_bool_property_count": len(nested_records),
        "total_bool_property_descriptor_count": len(records) + len(nested_records),
        "nested_descriptor_kind_counts": dict(sorted(nested_kind_counts.items())),
        "nested_descriptor_status_counts": dict(sorted(nested_status_counts.items())),
        "descriptor_kind_counts": dict(sorted(kind_counts.items())),
        "descriptor_status_counts": dict(sorted(status_counts.items())),
        "owner_offset_groups_with_verified_descriptors": len(groups),
        "multi_member_owner_offset_groups": sum(1 for members in groups.values() if len(members) > 1),
        "byte_mask_overlap_pairs_in_preview": byte_mask_overlap_pairs,
        "effective_field_mask_overlap_pairs_in_preview": effective_mask_overlap_pairs,
        "multi_member_group_samples": multi_groups,
        "offset_internal_status": "CANDIDATE_NOT_PROMOTED",
    }


def summarize_function_exec_targets(functions: list[dict[str, Any]]) -> dict[str, Any]:
    role_counts = collections.Counter(
        str(function.get("func_exec_target_role_candidate") or "UNKNOWN")
        for function in functions
    )
    by_pointer: dict[int, list[dict[str, Any]]] = collections.defaultdict(list)
    for function in functions:
        pointer = function.get("implementation_runtime_va_candidate")
        if isinstance(pointer, int) and pointer > 0:
            by_pointer[pointer].append(function)
    shared_groups = []
    for pointer, members in sorted(by_pointer.items()):
        if len(members) < 2:
            continue
        shared_groups.append({
            "runtime_va": fmt_address(pointer),
            "ida_ea_candidate": fmt_address(members[0].get("implementation_ida_ea_candidate")),
            "member_count": len(members),
            "func_native_counts": dict(collections.Counter(
                str(member.get("func_native_candidate"))
                for member in members
            )),
            "target_classifications": sorted({
                str(member.get("native_target_classification"))
                for member in members
            }),
            "sample_functions": [
                f"{member.get('owner_name')}::{member.get('name')}"
                for member in members[:20]
            ],
        })
    return {
        "function_count": len(functions),
        "exec_target_role_counts": dict(sorted(role_counts.items())),
        "shared_exec_target_groups": shared_groups,
    }


def summarize_function_parameters(functions: list[dict[str, Any]]) -> dict[str, Any]:
    parameters = [
        parameter
        for function in functions
        for parameter in function.get("parameters", [])
    ]
    return {
        "parameter_record_count": len(parameters),
        "parameter_type_unknown_count": sum(
            1 for parameter in parameters
            if not parameter.get("cpp_type_candidate")
            or "UNKNOWN" in str(parameter.get("cpp_type_candidate"))
        ),
        "return_value_name_candidates": sum(
            1 for parameter in parameters
            if parameter.get("name") == "ReturnValue"
        ),
        "parameter_role_status": "NOT_DECODED_FROM_RAW_PROPERTY_FLAGS",
    }


def annotate_function_target_roles(by_owner: dict[str, list[dict[str, Any]]]) -> None:
    by_pointer: dict[int, list[dict[str, Any]]] = collections.defaultdict(list)
    for owner_functions in by_owner.values():
        for function in owner_functions:
            pointer = function.get("implementation_runtime_va_candidate")
            if isinstance(pointer, int) and pointer > 0:
                by_pointer[pointer].append(function)

    for owner_functions in by_owner.values():
        for function in owner_functions:
            pointer = function.get("implementation_runtime_va_candidate")
            group_size = len(by_pointer.get(pointer, [])) if isinstance(pointer, int) else 0
            native_flag = function.get("func_native_candidate")
            if native_flag is True:
                role = (
                    "SHARED_NATIVE_EXEC_TARGET_CANDIDATE"
                    if group_size > 1 else "UNIQUE_NATIVE_EXEC_TARGET_CANDIDATE"
                )
            elif native_flag is False:
                role = (
                    "SHARED_NON_NATIVE_EXEC_TARGET_CANDIDATE"
                    if group_size > 1 else "NON_NATIVE_EXEC_TARGET_CANDIDATE"
                )
            elif pointer:
                role = "EXEC_TARGET_NATIVE_FLAG_UNKNOWN"
            else:
                role = "NOT_ESTABLISHED"
            function["func_exec_target_role_candidate"] = role
            function["func_exec_target_pointer_group_count"] = group_size
            function["func_exec_target_pointer_group_scope"] = "CP84_CANONICAL_CALLABLE_POPULATION"


CANONICAL_CALLABLE_EXPECTED_COUNT = 23_083
CANONICAL_CALLABLE_EXPECTED_OBJECT_CLASS_COUNTS = {
    "Function": 22_360,
    "DelegateFunction": 666,
    "SparseDelegateFunction": 42,
    "LuaFunction": 15,
}


def load_canonical_callable_inventory(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        fail(f"CP84_CANONICAL_CALLABLE_INVENTORY_NOT_FOUND={path}")
    rows: list[dict[str, str]] = []
    seen_addresses: set[int] = set()
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"UFunctionVA", "Name", "ObjectClass", "Role"}
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            fail(f"CP84_CALLABLE_CSV_SCHEMA_MISMATCH={reader.fieldnames}")
        for row in reader:
            if row.get("Role") != "CANONICAL_CALLABLE":
                continue
            address = parse_address(row.get("UFunctionVA"))
            if address is None:
                fail(f"CP84_CANONICAL_CALLABLE_ADDRESS_INVALID={row.get('UFunctionVA')}")
            if address in seen_addresses:
                fail(f"CP84_CANONICAL_CALLABLE_DUPLICATE_ADDRESS={row.get('UFunctionVA')}")
            seen_addresses.add(address)
            rows.append(dict(row))

    object_class_counts = collections.Counter(row.get("ObjectClass") or "UNKNOWN" for row in rows)
    if len(rows) != CANONICAL_CALLABLE_EXPECTED_COUNT:
        fail(
            "CP84_CANONICAL_CALLABLE_COUNT_MISMATCH "
            f"actual={len(rows)} expected={CANONICAL_CALLABLE_EXPECTED_COUNT}"
        )
    if dict(object_class_counts) != CANONICAL_CALLABLE_EXPECTED_OBJECT_CLASS_COUNTS:
        fail(
            "CP84_CANONICAL_CALLABLE_OBJECT_CLASS_COUNTS_MISMATCH "
            f"actual={dict(object_class_counts)} "
            f"expected={CANONICAL_CALLABLE_EXPECTED_OBJECT_CLASS_COUNTS}"
        )
    rows.sort(key=lambda row: parse_address(row.get("UFunctionVA")) or 0)
    return rows


def classify_canonical_callable_group(function: dict[str, Any]) -> str:
    object_class = str(function.get("object_class") or "UNKNOWN")
    outer_class = str(function.get("owner_object_class") or "NO_OUTER")

    if "AnimBlueprint" in outer_class:
        return "ANIM_BLUEPRINT"
    if "Blueprint" in outer_class:
        return "BLUEPRINT"
    if outer_class == "Package" and object_class in {"DelegateFunction", "SparseDelegateFunction"}:
        return "PACKAGE_DELEGATE"
    if outer_class == "LuaOverridesClass":
        return "LUA_OVERRIDES"
    if outer_class == "Class":
        return "NATIVE_UCLASS"
    return f"OTHER::{object_class}::{outer_class}"


def build_function_alias_record(
    alias_row: dict[str, Any],
    types: dict[str, dict[str, Any]],
    type_address_by_va: dict[int, str],
    callable_addresses: set[int],
) -> dict[str, Any]:
    alias_va = parse_address(alias_row.get("alias_type_ref"))
    canonical_va = parse_address(alias_row.get("canonical_type_ref"))
    chain_va = parse_address(alias_row.get("shared_chain_ref"))
    alias_outer_va = parse_address(alias_row.get("alias_outer_ref"))
    if None in {alias_va, canonical_va, chain_va, alias_outer_va}:
        fail(f"CP32_ALIAS_ADDRESS_INVALID={alias_row!r}")

    alias_address = type_address_by_va.get(alias_va)
    canonical_address = type_address_by_va.get(canonical_va)
    alias_type = types.get(alias_address) if alias_address else None
    canonical_type = types.get(canonical_address) if canonical_address else None
    if alias_type is None or canonical_type is None:
        fail(
            "CP32_ALIAS_TYPE_NOT_IN_CP37 "
            f"alias={alias_row.get('alias_type_ref')} canonical={alias_row.get('canonical_type_ref')}"
        )

    if (
        alias_type.get("source_category") != "UFUNCTION"
        or alias_type.get("object_class") != "LuaFunction"
        or canonical_type.get("source_category") != "UFUNCTION"
        or canonical_type.get("object_class") != "Function"
        or alias_row.get("alias_kind") != "LUA_OVERRIDES_SHARED_FUNCTION_CHAIN"
        or alias_row.get("alias_outer_class") != "LuaOverridesClass"
        or not str(alias_row.get("alias_outer_name") or "").startswith("LUA_OVERRIDES_")
        or alias_va in callable_addresses
        or canonical_va not in callable_addresses
        or alias_type.get("name") != canonical_type.get("name")
    ):
        fail(
            "CP32_ALIAS_RELATION_CONTRACT_MISMATCH "
            f"alias={alias_row.get('alias_type_ref')} canonical={alias_row.get('canonical_type_ref')}"
        )

    canonical_metadata = canonical_type.get("metadata", {})
    canonical_outer = (
        canonical_metadata.get("outer")
        if isinstance(canonical_metadata, dict) and isinstance(canonical_metadata.get("outer"), dict)
        else {}
    )
    return {
        "address": alias_address,
        "name": alias_type.get("name"),
        "object_class": alias_type.get("object_class"),
        "alias_of": canonical_address,
        "canonical_type_ref": canonical_address,
        "shared_chain_ref": alias_row.get("shared_chain_ref"),
        "alias_kind": alias_row.get("alias_kind"),
        "owner_ref": alias_row.get("alias_outer_ref"),
        "owner_name": alias_row.get("alias_outer_name"),
        "owner_object_class": alias_row.get("alias_outer_class"),
        "alias_group": "LUA_OVERRIDES",
        "canonical_target_is_callable": True,
        "canonical_owner_ref": canonical_outer.get("address"),
        "canonical_owner_name": canonical_outer.get("name"),
        "canonical_owner_object_class": canonical_outer.get("object_class"),
        "status": "CP32_CANONICAL_ALIAS; EXPORTED_SEPARATELY_NOT_COUNTED_AS_CALLABLE",
    }


def load_function_aliases(
    cp32_path: Path,
    types: dict[str, dict[str, Any]],
    type_address_by_va: dict[int, str],
    callable_addresses: set[int],
) -> list[dict[str, Any]]:
    if not cp32_path.is_file():
        fail(f"CP32_CANONICAL_EXPORT_NOT_FOUND={cp32_path}")
    aliases: list[dict[str, Any]] = []
    seen_alias_addresses: set[int] = set()
    with gzip.open(cp32_path, "rt", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as error:
                fail(f"CP32_JSON_INVALID line={line_no} error={error}")
            if not isinstance(row, dict):
                fail(f"CP32_ROW_NOT_OBJECT line={line_no}")
            if row.get("record_type") != "sdk_alias":
                continue
            alias_va = parse_address(row.get("alias_type_ref"))
            if alias_va is None or alias_va in seen_alias_addresses:
                fail(f"CP32_ALIAS_DUPLICATE_OR_INVALID_ADDRESS line={line_no}")
            seen_alias_addresses.add(alias_va)
            aliases.append(
                build_function_alias_record(row, types, type_address_by_va, callable_addresses)
            )

    if len(aliases) != 53:
        fail(f"CP32_LUA_OVERRIDES_ALIAS_COUNT_MISMATCH={len(aliases)}")
    aliases.sort(key=lambda item: (str(item.get("name") or ""), str(item.get("address") or "")))
    return aliases


def assign_function_owner(
    function: dict[str, Any],
    types: dict[str, dict[str, Any]],
    type_address_by_va: dict[int, str],
    by_owner: dict[str, list[dict[str, Any]]],
    detached: list[dict[str, Any]],
) -> None:
    owner_va = parse_address(function.get("owner_ref"))
    owner_key = type_address_by_va.get(owner_va) if owner_va is not None else None
    owner_type = types.get(owner_key) if owner_key is not None else None
    if owner_type and owner_type.get("source_category") == "UCLASS":
        function["owner_ref"] = owner_key
        function["render_scope"] = "UCLASS_MEMBER"
        by_owner[owner_key].append(function)
    else:
        function["render_scope"] = "DETACHED_OUTER"
        detached.append(function)


def load_functions(
    types: dict[str, dict[str, Any]],
    cp39_path: Path,
    cp84_callable_path: Path,
    cp32_alias_path: Path,
    runtime_slide: int,
) -> tuple[
    dict[str, list[dict[str, Any]]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
]:
    cp39_rows = read_jsonl_gzip(cp39_path, "CP39")
    headers = {
        parsed: row
        for row in cp39_rows
        if row.get("record_type") == "sdk_ufunction_header_candidate"
        and row.get("address")
        and (parsed := parse_address(row.get("address"))) is not None
    }

    ufunctions_by_va: dict[int, tuple[str, dict[str, Any]]] = {}
    type_address_by_va = {
        parsed: address
        for address in types
        if (parsed := parse_address(address)) is not None
    }
    for address, row in types.items():
        if row.get("source_category") != "UFUNCTION":
            continue
        parsed = parse_address(address)
        if parsed is None:
            continue
        if parsed in ufunctions_by_va:
            fail(f"CP37_DUPLICATE_UFUNCTION_ADDRESS={address}")
        ufunctions_by_va[parsed] = (address, row)

    callable_rows = load_canonical_callable_inventory(cp84_callable_path)
    by_owner: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    detached: list[dict[str, Any]] = []
    all_functions: list[dict[str, Any]] = []
    missing_cp37: list[str] = []

    for callable_row in callable_rows:
        address_va = parse_address(callable_row.get("UFunctionVA"))
        source_pair = ufunctions_by_va.get(address_va) if address_va is not None else None
        if source_pair is None:
            missing_cp37.append(str(callable_row.get("UFunctionVA")))
            continue

        address, row = source_pair
        expected_object_class = callable_row.get("ObjectClass")
        if expected_object_class and row.get("object_class") != expected_object_class:
            fail(
                "CP84_CP37_UFUNCTION_OBJECT_CLASS_MISMATCH "
                f"address={address} cp84={expected_object_class} cp37={row.get('object_class')}"
            )

        metadata = row.get("metadata", {})
        outer = metadata.get("outer") if isinstance(metadata, dict) else None
        if not isinstance(outer, dict):
            outer = {}
        owner_ref = outer.get("address")
        owner_name = outer.get("name")
        owner_object_class = outer.get("object_class")

        canonical_ref = metadata.get("canonical_type_ref")
        alias_ref = metadata.get("alias_of")
        if not alias_ref and canonical_ref:
            canonical_va = parse_address(canonical_ref)
            if canonical_va is not None and canonical_va != address_va:
                alias_ref = canonical_ref
        parameter_source_ref = address
        alias_va = parse_address(alias_ref)
        if alias_va is not None:
            parameter_source_ref = type_address_by_va.get(alias_va, alias_ref)

        header = headers.get(address_va)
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
            "owner_name": owner_name,
            "owner_object_class": owner_object_class,
            "alias_of": alias_ref,
            "canonical_type_ref": canonical_ref,
            "alias_kind": "LUA_OVERRIDES_SHARED_FUNCTION_CHAIN" if alias_ref else None,
            "parameter_source_ref": parameter_source_ref,
            "canonical_callable_role": callable_row.get("Role"),
            "callable_inventory": dict(callable_row),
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
        item["canonical_callable_group"] = classify_canonical_callable_group(item)
        assign_function_owner(item, types, type_address_by_va, by_owner, detached)
        all_functions.append(item)

    if missing_cp37:
        fail(
            "CP84_CANONICAL_CALLABLES_MISSING_FROM_CP37 "
            f"count={len(missing_cp37)} examples={missing_cp37[:12]}"
        )

    callable_addresses = {
        parse_address(function.get("address"))
        for function in all_functions
        if parse_address(function.get("address")) is not None
    }
    function_aliases = load_function_aliases(
        cp32_alias_path,
        types,
        type_address_by_va,
        callable_addresses,
    )

    annotate_function_target_roles({"__CANONICAL_CALLABLES__": all_functions})
    for items in by_owner.values():
        items.sort(key=lambda x: (str(x.get("name") or ""), str(x.get("address") or "")))
    detached.sort(key=lambda x: (str(x.get("owner_name") or ""), str(x.get("name") or ""), str(x.get("address") or "")))
    function_aliases.sort(key=lambda x: (str(x.get("name") or ""), str(x.get("address") or "")))
    return by_owner, detached, function_aliases, all_functions


def summarize_function_export(
    functions: list[dict[str, Any]],
    detached_functions: list[dict[str, Any]],
    function_aliases: list[dict[str, Any]],
) -> dict[str, Any]:
    object_class_counts = collections.Counter(
        str(function.get("object_class") or "UNKNOWN") for function in functions
    )
    outer_class_counts = collections.Counter(
        str(function.get("owner_object_class") or "NO_OUTER") for function in functions
    )
    group_counts = collections.Counter(
        classify_canonical_callable_group(function) for function in functions
    )
    detached_group_counts = collections.Counter(
        classify_canonical_callable_group(function) for function in detached_functions
    )
    render_scope_counts = collections.Counter(
        str(function.get("render_scope") or "UNKNOWN") for function in functions
    )
    alias_object_class_counts = collections.Counter(
        str(alias.get("object_class") or "UNKNOWN") for alias in function_aliases
    )
    alias_outer_class_counts = collections.Counter(
        str(alias.get("owner_object_class") or "NO_OUTER") for alias in function_aliases
    )
    return {
        "canonical_callable_count": len(functions),
        "canonical_callable_object_class_counts": dict(sorted(object_class_counts.items())),
        "outer_object_class_counts": dict(sorted(outer_class_counts.items())),
        "canonical_callable_group_counts": dict(sorted(group_counts.items())),
        "render_scope_counts": dict(sorted(render_scope_counts.items())),
        "attached_uclass_member_count": render_scope_counts.get("UCLASS_MEMBER", 0),
        "detached_canonical_callable_count": len(detached_functions),
        "detached_canonical_callable_group_counts": dict(sorted(detached_group_counts.items())),
        "function_alias_relation_count": len(function_aliases),
        "function_alias_object_class_counts": dict(sorted(alias_object_class_counts.items())),
        "function_alias_outer_object_class_counts": dict(sorted(alias_outer_class_counts.items())),
        "function_alias_expected_count": 53,
        "callable_inventory_source": "CP84R2_ROLE_CANONICAL_CALLABLE",
    }


def nested_pointer_records(nested: dict[str, Any]) -> list[dict[str, Any]]:
    metadata = nested.get("child_metadata")
    if not isinstance(metadata, dict):
        metadata = nested.get("metadata")
    if not isinstance(metadata, dict):
        return []

    slots = metadata.get("pointer_slots_raw")
    if not isinstance(slots, list):
        return []

    records = []
    for slot in slots:
        if not isinstance(slot, dict):
            continue
        uobject = slot.get("uobject")
        if not isinstance(uobject, dict):
            continue

        kind = uobject.get("class_type")
        name = uobject.get("name")
        if not isinstance(kind, str) or not kind:
            continue
        if not isinstance(name, str) or not name:
            continue

        records.append({
            "offset": slot.get("offset"),
            "kind": kind,
            "name": name,
            "va": uobject.get("va") or slot.get("address"),
            "status": slot.get("status"),
        })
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
        enum_slot = "+0x70" if field_class == "ByteProperty" else "+0x78"
        target = nested_type_target(nested, enum_slot, {"Enum", "UserDefinedEnum"})
        if target:
            return cpp_ident(target, "UNKNOWN_ENUM"), f"nested enum reference candidate at {enum_slot}={target}"
        return "uint8_t", f"nested enum type not resolved at candidate slot {enum_slot}"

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
        meta_targets = {
            str(ref.get("target_name"))
            for ref in refs
            if ref.get("slot_offset") == "+0x78"
            and ref.get("target_kind") == "UCLASS"
            and ref.get("target_name")
        }
        if len(meta_targets) == 1:
            meta_target = next(iter(meta_targets))
            return (
                f"TSubclassOf<{cpp_ident(meta_target, 'UObject')}>",
                f"ClassProperty MetaClass reference at +0x78={meta_target}",
            )
        return "UClass*", "ClassProperty MetaClass at +0x78 not uniquely resolved; generic UClass retained"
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


def choose_all_types(types: dict[str, dict[str, Any]], category: str) -> list[dict[str, Any]]:
    selected = [
        row for row in types.values()
        if row.get("source_category") == category
    ]
    selected.sort(key=lambda row: (str(row.get("name") or "").casefold(), str(row.get("address") or "")))
    return selected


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
    limit: int | None,
    required_names: list[str] | None = None,
) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    rows = read_jsonl_gzip(path, "CP96")
    enums = [
        row for row in rows
        if isinstance(row.get("enum"), str) and isinstance(row.get("entries"), list)
    ]
    enums.sort(key=lambda row: row["enum"].casefold())
    if required_names is None:
        return (enums if limit is None else enums[:limit]), [], []

    by_name: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for row in enums:
        by_name[str(row["enum"]).casefold()].append(row)

    missing = []
    ambiguous = []
    for name in sorted(set(required_names), key=str.casefold):
        matches = by_name.get(name.casefold(), [])
        if not matches:
            missing.append(name)
        elif len(matches) > 1:
            ambiguous.append(name)
    required_folded = {name.casefold() for name in required_names}
    selected = enums if limit is None else [row for row in enums if row["enum"].casefold() in required_folded]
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
                    if target.get("kind") in {"Enum", "UserDefinedEnum"} and target.get("name"):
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
    field_class = row.get("field_class")
    name = cpp_ident(field_name, f"Unnamed_{str(address)[-6:]}")
    notes = [f"FField={address}"]
    notes.append(f"Offset_Internal candidate +0x44={hex(offset) if offset is not None else 'UNKNOWN'}")
    notes.append(f"ElementSize +0x30={hex(element_size) if element_size is not None else 'UNKNOWN'}")
    notes.append(f"ArrayDim +0x2C={array_dim if array_dim is not None else 'UNKNOWN'} [{array_status}]")
    notes.append(f"FField allocation size={hex(layout.get('allocation_size')) if layout.get('allocation_size') else 'UNKNOWN'}")
    header_candidates = property_header_candidates(row)
    bool_descriptor = None
    if field_class == "BoolProperty":
        bool_descriptor = decode_bool_property_descriptor(row.get("metadata", {}))
        bool_descriptor["element_size_candidate"] = element_size
        bool_descriptor["element_size_matches_field_size"] = (
            bool_descriptor.get("field_size") == element_size
            if bool_descriptor.get("field_size") is not None and element_size is not None
            else None
        )
        if bool_descriptor["status"] == "CP65_RULE_MATCH" and bool_descriptor["element_size_matches_field_size"] is False:
            bool_descriptor["status"] = "ELEMENT_SIZE_MISMATCH"
        notes.append(
            "BoolProperty descriptor +0x70="
            f"{bool_descriptor.get('descriptor_bytes_hex', 'UNKNOWN')} "
            f"kind={bool_descriptor.get('kind', 'UNKNOWN')} "
            f"FieldSize={bool_descriptor.get('field_size', 'UNKNOWN')} "
            f"ByteOffset={bool_descriptor.get('byte_offset', 'UNKNOWN')} "
            f"ByteMask={bool_descriptor.get('byte_mask', 'UNKNOWN')} "
            f"FieldMask={bool_descriptor.get('field_mask', 'UNKNOWN')} "
            f"status={bool_descriptor.get('status')}"
        )
    notes.append(
        "raw property header candidates +0x34/+0x38/+0x40="
        f"{header_candidates['value_0x34_raw_candidate']!r}/"
        f"{header_candidates['property_flags_0x38_raw_candidate']!r}/"
        f"{header_candidates['value_0x40_raw_candidate']!r} "
        f"[{header_candidates['status']}]"
    )
    if field_name in (None, "", "None"):
        notes.append(f"original field name={field_name!r}")
    if type_note:
        notes.append(type_note)
    nested = []
    for child in row.get("nested", []):
        child_record = dict(child)
        child_name = child.get("nested_field_name")
        child_class = child.get("nested_field_class")
        notes.append(f"nested +{child.get('slot_offset')}={child_name} ({child_class}); {child.get('validation_status')}")
        if child_class == "BoolProperty":
            child_metadata = child.get("child_metadata", {})
            nested_bool_descriptor = decode_bool_property_descriptor(child_metadata)
            scalar_values = child_metadata.get("candidate_scalar_values", {})
            nested_element_size = parse_integer_candidate(
                scalar_values.get("+0x30_i32") if isinstance(scalar_values, dict) else None
            )
            nested_bool_descriptor["element_size_candidate"] = nested_element_size
            nested_bool_descriptor["element_size_matches_field_size"] = (
                nested_bool_descriptor.get("field_size") == nested_element_size
                if nested_bool_descriptor.get("field_size") is not None and nested_element_size is not None
                else None
            )
            if (
                nested_bool_descriptor.get("status") == "CP65_RULE_MATCH"
                and nested_bool_descriptor["element_size_matches_field_size"] is False
            ):
                nested_bool_descriptor["status"] = "ELEMENT_SIZE_MISMATCH"
            child_record["bool_property_descriptor"] = nested_bool_descriptor
            notes.append(
                "nested BoolProperty descriptor +0x70="
                f"{nested_bool_descriptor.get('descriptor_bytes_hex', 'UNKNOWN')} "
                f"kind={nested_bool_descriptor.get('kind', 'UNKNOWN')} "
                f"FieldSize={nested_bool_descriptor.get('field_size', 'UNKNOWN')} "
                f"ByteOffset={nested_bool_descriptor.get('byte_offset', 'UNKNOWN')} "
                f"ByteMask={nested_bool_descriptor.get('byte_mask', 'UNKNOWN')} "
                f"FieldMask={nested_bool_descriptor.get('field_mask', 'UNKNOWN')} "
                f"status={nested_bool_descriptor.get('status')}; not a class storage member"
            )
        nested.append(child_record)
    declaration = f"    {field_type} {name}; // " + "; ".join(comment_text(x) for x in notes)
    record = {
        "address": address,
        "name": field_name,
        "cpp_name_candidate": name,
        "field_class": field_class,
        "cpp_type_candidate": field_type,
        "owner_type_ref": row.get("owner_type_ref"),
        "offset_internal_candidate": offset,
        "element_size_candidate": element_size,
        "array_dim_candidate": array_dim,
        "array_dim_status": array_status,
        "ffield_allocation_size": layout.get("allocation_size"),
        "property_header_candidates": header_candidates,
        "references": row.get("references", []),
        "nested_fields": nested,
    }
    if bool_descriptor is not None:
        record["bool_property_descriptor"] = bool_descriptor
    return declaration, record


def render_function(function: dict[str, Any], parameter_fields: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
    name = cpp_ident(function.get("name"), f"Function_{str(function.get('address'))[-6:]}")
    params = []
    for row in parameter_fields:
        layout = row.get("layout", {})
        parameter_type, parameter_type_note = field_cpp_type(row)
        params.append({
            "name": row.get("field_name"),
            "field_class": row.get("field_class"),
            "cpp_type_candidate": parameter_type,
            "cpp_type_note_candidate": parameter_type_note or None,
            "offset_internal_candidate": parse_int_candidate(layout.get("offset_0x44_raw_candidate")),
            "element_size_candidate": parse_int_candidate(layout.get("element_size_0x30")),
            "array_dim_candidate": layout.get("array_dim_candidate"),
            "property_header_candidates": property_header_candidates(row),
        })
    comment = [
        f"UFunction object={function.get('address')}",
        f"FUNC_Native={function.get('func_native_candidate')}",
        f"raw +0xD8={fmt_address(function.get('func_pointer_raw_candidate'))}",
        f"exec target runtime VA candidate={fmt_address(function.get('implementation_runtime_va_candidate'))}",
        f"IDA EA candidate={fmt_address(function.get('implementation_ida_ea_candidate'))}",
        f"target={function.get('native_target_classification')}",
        f"exec target role candidate={function.get('func_exec_target_role_candidate')}",
        f"exec target pointer group size across CP37 population={function.get('func_exec_target_pointer_group_count')}",
        f"canonical callable role={function.get('canonical_callable_role')}; object class={function.get('object_class')}",
        f"Outer={function.get('owner_name')} [{function.get('owner_object_class')}] @ {function.get('owner_ref')}",
        f"+0xD8 sidecar={function.get('d8_sidecar_consistency')}",
        f"address status={function.get('implementation_address_status')}",
        f"parameter records={len(params)}; typed candidates are stored in JSON",
        "placeholder only: return/out/const roles and callable ABI are not reconstructed",
    ]
    if function.get("alias_of"):
        comment.append(f"alias_of={function.get('alias_of')}")
    declaration = f"    void {name}(); // " + "; ".join(comment_text(x) for x in comment)
    record = {**function, "parameters": params}
    return declaration, record



def render_detached_functions(
    functions: list[dict[str, Any]],
    fields_by_owner: dict[str, list[dict[str, Any]]],
) -> tuple[list[str], list[dict[str, Any]]]:
    if not functions:
        return [], []
    lines = [
        "",
        "// DETACHED CANONICAL UFUNCTION INVENTORY",
        "// Unique placeholders preserve canonical callable objects whose Outer is not an exported UCLASS.",
        "// These are inventory stubs; callable ABI and delegate macro forms remain unconfirmed.",
        "namespace SPDetachedCallables {",
    ]
    records = []
    for function in functions:
        parameter_fields = fields_by_owner.get(
            function.get("parameter_source_ref") or function.get("address"), []
        )
        _, record = render_function(function, parameter_fields)
        address_va = parse_address(function.get("address"))
        suffix = f"{address_va & 0xFFFFFF:06X}" if address_va is not None else "UNKNOWN"
        name = cpp_ident(function.get("name"), "UnknownCallable")
        unique_name = f"{name}_UObject_{suffix}"
        lines.append(
            "    // "
            + comment_text(
                f"UFunction={function.get('address')}; object_class={function.get('object_class')}; "
                f"group={function.get('canonical_callable_group')}; "
                f"Outer={function.get('owner_name')} [{function.get('owner_object_class')}] "
                f"@ {function.get('owner_ref')}; parameter source={function.get('parameter_source_ref')}"
            )
        )
        lines.append(f"    void {unique_name}();")
        record["detached_cpp_declaration_candidate"] = unique_name
        records.append(record)
    lines.append("}")
    return lines, records

def render_type(
    type_row: dict[str, Any], fields: list[dict[str, Any]], functions: list[dict[str, Any]],
    fields_by_owner: dict[str, list[dict[str, Any]]], types: dict[str, dict[str, Any]],
    profile: dict[str, Any], root: bool, full_export: bool = False,
    excluded_member_note: str | None = None, excluded_field_count: int = 0,
) -> tuple[list[str], dict[str, Any]]:
    category = type_row.get("source_category")
    is_struct = category == "USCRIPTSTRUCT"
    keyword = "struct" if is_struct else "class"
    name = cpp_ident(type_row.get("name"), f"Type_{str(type_row.get('address'))[-6:]}")
    parent = types.get(type_row.get("super_struct_ref"))
    parent_name = cpp_ident(parent.get("name"), "UNKNOWN_PARENT") if parent else None
    size = parse_int_candidate(type_row.get("properties_size_candidate"))
    lines = []
    if root:
        root_label = "FULL EXPORT TYPE" if full_export else "PREVIEW ROOT"
        lines.append(f"// {root_label}: {type_row.get('name')} ({type_row.get('address')})")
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
    if excluded_member_note:
        lines.append(f"    // {comment_text(excluded_member_note)}")
    elif not fields:
        lines.append("    // No local FField rows found for this owner in CP37.")
    field_records = []
    for row in fields:
        declaration, record = render_field(row)
        lines.append(declaration)
        field_records.append(record)
    function_records = []
    for function in functions:
        param_fields = fields_by_owner.get(function.get("parameter_source_ref") or function.get("address"), [])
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
        "is_export_root": root,
        "is_preview_root": root and not full_export,
        "member_render_status": "OMITTED_KNOWN_SYNTHETIC_EXCEPTION" if excluded_member_note else "RENDERED",
        "excluded_field_count": excluded_field_count,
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
        if args.full:
            class_roots = choose_all_types(types, "UCLASS")
            struct_roots = choose_all_types(types, "USCRIPTSTRUCT")
        else:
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
        functions_by_owner, detached_functions, function_aliases, all_functions = load_functions(
            types,
            Path(required_paths["cp39_jsonl_gz"]).expanduser(),
            Path(required_paths["cp84_callable_csv"]).expanduser(),
            Path(required_paths["cp32_jsonl_gz"]).expanduser(),
            slide,
        )
        required_enum_names = collect_required_enum_names(selected_type_rows, fields_by_owner)
        enum_rows, missing_enum_names, ambiguous_enum_names = build_enum_rows(
            Path(required_paths["cp96_jsonl_gz"]).expanduser(),
            None if args.full else args.limit_enums,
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

        known_exceptions_by_address = {record["address"]: record for record in known_exception_records}
        generated = [
            "// Silver Palace SDK full export" if args.full else "// Silver Palace SDK preview",
            f"// Target build: {profile['build_version']}",
            "// Generated from saved reflection metadata; UNKNOWN/CANDIDATE labels are intentional.",
            "// This header is a reconstruction artifact, not yet a compiler-validated SDK.",
            "// Known CP101 synthetic owner exceptions are retained as types but omitted from storage members.",
            "#pragma once",
            "",
        ]
        type_records = []
        all_root_refs = class_root_refs | struct_root_refs
        for row in selected_type_rows:
            raw_fields = fields_by_owner.get(row["address"], [])
            exception = known_exceptions_by_address.get(row["address"])
            fields = [] if exception else raw_fields
            excluded_note = (
                f"CP101 known synthetic owner exception: {exception['field_count']} synthetic linked FFields omitted from ordinary storage members."
                if exception else None
            )
            funcs = functions_by_owner.get(row["address"], []) if row["source_category"] == "UCLASS" else []
            lines, record = render_type(
                row, fields, funcs, fields_by_owner, types, profile,
                row["address"] in all_root_refs,
                full_export=args.full,
                excluded_member_note=excluded_note,
                excluded_field_count=len(raw_fields) if exception else 0,
            )
            generated.extend(lines)
            generated.append("")
            type_records.append(record)
        detached_to_render = detached_functions if args.full else []
        detached_lines, detached_function_records = render_detached_functions(
            detached_to_render, fields_by_owner
        )
        generated.extend(detached_lines)
        if args.full and function_aliases:
            generated.extend([
                "",
                "// LUA OVERRIDES FUNCTION ALIASES",
                "// Alias relationships share the canonical Function ChildProperties chain; they are not extra FField owners.",
            ])
            for alias in function_aliases:
                generated.append(
                    "// " + comment_text(
                        f"{alias.get('name')} [{alias.get('address')}] -> {alias.get('alias_of')} "
                        f"Outer={alias.get('owner_name')} [{alias.get('owner_object_class')}]"
                    )
                )
        enum_lines, enum_records = render_enums(enum_rows)
        generated.extend(enum_lines)

        tag = dt.datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
        artifact_kind = "Full" if args.full else "Preview"
        out_base = f"SilverPalace_SDK_{artifact_kind}_{profile['build_version']}_{tag}"
        output_dir = Path(args.output_dir).expanduser() if args.output_dir else Path(config.REPORT_DIR)
        output_dir.mkdir(parents=True, exist_ok=True)
        header_path = output_dir / (f"{out_base}.hpp.gz" if args.full else f"{out_base}.hpp")
        json_path = output_dir / (f"{out_base}.json.gz" if args.full else f"{out_base}.json")
        report_path = output_dir / f"{out_base}.txt"
        for path in (header_path, json_path, report_path):
            if path.exists():
                fail(f"REFUSING_TO_OVERWRITE={path}")

        detached_to_render = detached_functions if args.full else []
        selected_functions = [
            fn
            for owner in functions_by_owner.values()
            for fn in owner
            if fn.get("owner_ref") in seen
        ] + detached_to_render
        if args.full:
            selected_addresses = {
                parse_address(function.get("address"))
                for function in selected_functions
            }
            all_function_addresses = {
                parse_address(function.get("address"))
                for function in all_functions
            }
            if (
                len(selected_functions) != CANONICAL_CALLABLE_EXPECTED_COUNT
                or selected_addresses != all_function_addresses
            ):
                fail(
                    "FULL_CANONICAL_CALLABLE_POPULATION_MISMATCH "
                    f"selected={len(selected_functions)} all={len(all_functions)} "
                    f"expected={CANONICAL_CALLABLE_EXPECTED_COUNT}"
                )
        aliases_to_export = function_aliases if args.full else []
        bool_property_summary = summarize_bool_properties(type_records)
        function_exec_target_summary = summarize_function_exec_targets(selected_functions)
        rendered_functions = [
            function
            for type_record in type_records
            for function in type_record.get("functions", [])
        ]
        rendered_functions.extend(detached_function_records)
        if len(rendered_functions) != len(selected_functions):
            fail(
                "RENDERED_CANONICAL_CALLABLE_COUNT_MISMATCH "
                f"rendered={len(rendered_functions)} selected={len(selected_functions)}"
            )
        function_parameter_summary = summarize_function_parameters(rendered_functions)
        function_export_summary = summarize_function_export(
            selected_functions, detached_to_render, aliases_to_export
        )
        known_follow_up_items = [
            "Confirm PropertiesSize +0x58 before treating it as a definitive allocation extent.",
            "Promote Offset_Internal +0x44 and ArrayDim +0x2C only after target-build semantic validation.",
            "Confirm UEnum underlying integer types and review duplicate enumerator aliases.",
            "Decode function parameter return/out/const roles and reconstruct callable signatures and ABI.",
            "Complete FProperty physical-layout validation for compiler-accurate member layout.",
            "Review recursively nested container-child descriptors and extension-read gaps.",
            "Add compiler validation and any needed forward declarations for the generated header.",
        ]
        data = {
            "target_build": profile["build_version"],
            "export_mode": "FULL_SDK" if args.full else "REVIEW_PREVIEW",
            "preview": not args.full,
            "types": type_records,
            "enums": enum_records,
            "required_enum_names": required_enum_names,
            "missing_enum_names": missing_enum_names,
            "ambiguous_enum_names": ambiguous_enum_names,
            "referenced_type_dependency_count": len(dependency_type_rows),
            "unresolved_type_dependencies": unresolved_type_dependencies,
            "known_synthetic_owner_exceptions": known_exception_records,
            "bool_property_summary": bool_property_summary,
            "function_exec_target_summary": function_exec_target_summary,
            "function_parameter_summary": function_parameter_summary,
            "function_export_summary": function_export_summary,
            "detached_functions": detached_function_records,
            "function_aliases": aliases_to_export,
            "known_follow_up_items": known_follow_up_items,
            "notes": [
                "PropertiesSize +0x58 is a candidate, not confirmed allocation extent.",
                "Offset_Internal +0x44 is supported but not promoted to confirmed target-build member identity.",
                "ArrayDim +0x2C is supported but not promoted; raw header value is preserved as a candidate.",
                "FProperty physical layout is not claimed as fully validated.",
                "BoolProperty +0x70 descriptors are decoded by the CP65 full-population rule; Offset_Internal remains a candidate.",
                "Nested BoolProperty descriptors are decoded from CP38 extension bytes when the extension read succeeds; nested child offsets are not promoted to class storage offsets.",
                "Function exec-target pointer groups are measured across the CP84R2 canonical callable population for this export.",
                "ClassProperty MetaClass candidates use the validated CP37 registry reference at +0x78 when unique.",
                "Enum underlying type remains unknown; signed int64 values are preserved verbatim.",
                "Canonical callable objects are selected from the CP84R2 CANONICAL_CALLABLE inventory; Outer ownership is preserved for Blueprint, AnimBlueprint, Package delegates, and LuaOverridesClass.",
                "Detached Package-level callable declarations are unique inventory placeholders; they do not assert a reconstructed C++ ABI or delegate macro form.",
                "LuaOverridesClass shared-chain aliases are retained in function_aliases and are not counted as duplicate FField owners.",
                "Function +0xD8 values are executable targets supported by the CP39 sidecar; a shared non-native target is not an individual C++ function body.",
                "Function parameter types and +0x38 property flags are candidates only; return/out/const roles and ABI are not reconstructed.",
            ],
            "config": {
                "image": profile.get("image"),
                "globals": profile.get("globals"),
                "offsets": profile.get("offsets"),
            },
        }
        if args.full:
            with gzip.open(header_path, "wt", encoding="utf-8", compresslevel=6) as handle:
                handle.write("\n".join(generated) + "\n")
            with gzip.open(json_path, "wt", encoding="utf-8", compresslevel=6) as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
        else:
            header_path.write_text("\n".join(generated) + "\n", encoding="utf-8")
            json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        report_lines = [
            "SILVER PALACE SDK STAGE 5 — FULL EXPORT" if args.full else "SILVER PALACE SDK STAGE 5 — FIRST PREVIEW",
            f"EXPORT_MODE={'FULL_SDK' if args.full else 'REVIEW_PREVIEW'}",
            f"TARGET_BUILD={profile['build_version']}",
            "INPUTS_OPENED_READ_ONLY=YES",
            "INPUT_SQLITE_WRITES=0",
            f"CP37_TYPES={len(types)}",
            f"CP37_FIELDS={model['field_rows']}",
            f"CP38_NESTED_FIELDS={len(model['nested_by_address'])}",
            f"CP80_FIELD_LAYOUT_ROWS={len(model['layouts'])}",
            f"EXPORTED_UCLASS_TYPES={len(class_roots)}",
            f"EXPORTED_USCRIPTSTRUCT_TYPES={len(struct_roots)}",
            f"EXPORTED_TYPES_TOTAL={len(type_records)}",
            f"EXPORTED_FIELDS={sum(len(record['fields']) for record in type_records)}",
            f"EXCLUDED_KNOWN_SYNTHETIC_FIELDS={sum(record.get('excluded_field_count', 0) for record in type_records)}",
            f"FUNCTIONS_FOR_INCLUDED_TYPES={len(selected_functions)}",
            f"CANONICAL_CALLABLES_EXPORTED={function_export_summary['canonical_callable_count']}",
            f"FUNCTION_EXPORT_SUMMARY={function_export_summary}",
            f"FUNCTION_PARAMETER_SUMMARY={function_parameter_summary}",
            f"FUNCTION_EXEC_TARGET_SUMMARY={function_exec_target_summary}",
            f"BOOL_PROPERTY_SUMMARY={bool_property_summary}",
            f"ENUMS_EXPORTED={len(enum_records)}",
            f"ENUM_ENTRIES_EXPORTED={sum(len(x['entries']) for x in enum_records)}",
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
            f"REPORT_OUTPUT={report_path}",
            "", "LIMITATIONS",
            "PropertiesSize +0x58: candidate only.",
            "Offset_Internal +0x44: supported candidate, not promoted.",
            "ArrayDim +0x2C: supported candidate, not promoted.",
            "Enum underlying type: UNKNOWN; values retained as signed int64.",
            "Function +0xD8 executable targets are emitted only when the CP39 sidecar agrees; shared non-native pointers are explicitly grouped.",
            "Function parameters contain type candidates and raw +0x38 property flags; return/out/const roles remain unconfirmed.",
            "BoolProperty descriptors are decoded under the CP65 rule; physical offsets remain candidates.",
            "", "KNOWN_FOLLOW_UP_ITEMS",
            *[f"{index + 1}. {item}" for index, item in enumerate(known_follow_up_items)],
        ]
        report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
        print("\n".join(report_lines))
    finally:
        for db in databases.values():
            db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="First practical Silver Palace SDK exporter")
    parser.add_argument("--profile", default=config.ACTIVE_PROFILE)
    parser.add_argument("--full", action="store_true", help="Export all UCLASS, USCRIPTSTRUCT, UFUNCTION and CP96 UENUM records.")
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

        class_property_fixture = {
            "field_class": "ClassProperty",
            "references": [
                {"slot_offset": "+0x70", "target_kind": "UCLASS", "target_name": "Class"},
                {"slot_offset": "+0x78", "target_kind": "UCLASS", "target_name": "Controller"},
            ],
        }
        if field_cpp_type(class_property_fixture)[0] != "TSubclassOf<Controller>":
            fail("SELF_TEST_CLASS_PROPERTY_METACLASS_FAILED")

        native_bool_descriptor = decode_bool_property_descriptor({
            "candidate_pointer_values": {"+0x70": "0xFF010001"}
        })
        if (
            native_bool_descriptor.get("kind") != "NATIVE_BOOL"
            or native_bool_descriptor.get("descriptor_bytes_hex") != "010001FF"
            or native_bool_descriptor.get("status") != "CP65_RULE_MATCH"
        ):
            fail("SELF_TEST_NATIVE_BOOL_DESCRIPTOR_FAILED")

        bitfield_bool_descriptor = decode_bool_property_descriptor({
            "candidate_pointer_values": {"+0x70": "0x04040001"}
        })
        if (
            bitfield_bool_descriptor.get("kind") != "BITFIELD"
            or bitfield_bool_descriptor.get("descriptor_bytes_hex") != "01000404"
            or bitfield_bool_descriptor.get("status") != "CP65_RULE_MATCH"
        ):
            fail("SELF_TEST_BITFIELD_BOOL_DESCRIPTOR_FAILED")

        invalid_bool_descriptor = decode_bool_property_descriptor({
            "candidate_pointer_values": {"+0x70": "0x00000000"}
        })
        if invalid_bool_descriptor.get("status") == "CP65_RULE_MATCH":
            fail("SELF_TEST_INVALID_BOOL_DESCRIPTOR_ACCEPTED")

        nested_bool_raw = bytearray(0x60)
        nested_bool_raw[0x40:0x48] = bytes([1, 0, 1, 255, 0, 0, 0, 0])
        nested_bool_metadata = {
            "extension_read_status": "OK",
            "raw_extension_0x30_to_0x8F_hex": nested_bool_raw.hex(),
            "candidate_scalar_values": {"+0x30_i32": 1},
        }
        nested_bool_field_fixture = {
            "address": "0xTEST",
            "field_name": "Container",
            "field_class": "IntProperty",
            "layout": {},
            "nested": [{
                "nested_field_name": "Container_Value",
                "nested_field_class": "BoolProperty",
                "slot_offset": "+0x78",
                "validation_status": "SELF_TEST",
                "child_metadata": nested_bool_metadata,
            }],
        }
        _, nested_bool_record = render_field(nested_bool_field_fixture)
        nested_bool_result = nested_bool_record["nested_fields"][0]["bool_property_descriptor"]
        nested_bool_summary = summarize_bool_properties([{"fields": [nested_bool_record]}])
        if (
            nested_bool_result.get("source") != "CP38_NESTED_EXTENSION_BYTES"
            or nested_bool_result.get("kind") != "NATIVE_BOOL"
            or nested_bool_result.get("status") != "CP65_RULE_MATCH"
            or nested_bool_summary.get("nested_bool_property_count") != 1
            or nested_bool_summary.get("nested_descriptor_kind_counts") != {"NATIVE_BOOL": 1}
        ):
            fail("SELF_TEST_NESTED_BOOL_DESCRIPTOR_FAILED")

        function_target_fixture = {
            "Owner": [
                {"implementation_runtime_va_candidate": 0x100, "func_native_candidate": False},
                {"implementation_runtime_va_candidate": 0x100, "func_native_candidate": False},
                {"implementation_runtime_va_candidate": 0x200, "func_native_candidate": True},
            ]
        }
        annotate_function_target_roles(function_target_fixture)
        target_roles = [item["func_exec_target_role_candidate"] for item in function_target_fixture["Owner"]]
        if target_roles != [
            "SHARED_NON_NATIVE_EXEC_TARGET_CANDIDATE",
            "SHARED_NON_NATIVE_EXEC_TARGET_CANDIDATE",
            "UNIQUE_NATIVE_EXEC_TARGET_CANDIDATE",
        ]:
            fail("SELF_TEST_FUNCTION_EXEC_TARGET_ROLE_FAILED")

        parameter_fixture = {
            "address": "0x3",
            "field_name": "EntryPoint",
            "field_class": "IntProperty",
            "flags_38_raw_candidate": "0x80",
            "layout": {
                "offset_0x44_raw_candidate": 0,
                "element_size_0x30": 4,
                "array_dim_candidate": 1,
            },
            "references": [],
            "nested": [],
        }
        _, parameter_test_record = render_function(
            {
                "address": "0x4",
                "name": "ExecuteTest",
                "func_native_candidate": True,
                "implementation_runtime_va_candidate": 0x300,
                "implementation_ida_ea_candidate": 0x200,
                "native_target_classification": "MAIN_IMAGE_EXEC:__TEXT",
                "func_exec_target_role_candidate": "UNIQUE_NATIVE_EXEC_TARGET_CANDIDATE",
                "func_exec_target_pointer_group_count": 1,
                "d8_sidecar_consistency": "MATCH",
                "implementation_address_status": "SUPPORTED_BY_CP39_SIDECAR_AND_EXEC_SEGMENT",
            },
            [parameter_fixture],
        )
        if parameter_test_record["parameters"][0].get("cpp_type_candidate") != "int32_t":
            fail("SELF_TEST_FUNCTION_PARAMETER_TYPE_FAILED")
        if parameter_test_record["parameters"][0].get("property_header_candidates", {}).get("property_flags_0x38_raw_candidate") != "0x80":
            fail("SELF_TEST_FUNCTION_PARAMETER_FLAGS_PRESERVATION_FAILED")

        callable_owner_types = {
            "0x10": {"address": "0x10", "source_category": "UCLASS", "object_class": "BlueprintGeneratedClass"},
            "0x20": {"address": "0x20", "source_category": "UCLASS", "object_class": "AnimBlueprintGeneratedClass"},
        }
        callable_owner_index = {0x10: "0x10", 0x20: "0x20"}
        callable_by_owner = collections.defaultdict(list)
        detached_callable_test = []
        assign_function_owner(
            {"address": "0x100", "owner_ref": "0x10"},
            callable_owner_types, callable_owner_index, callable_by_owner, detached_callable_test,
        )
        assign_function_owner(
            {"address": "0x200", "owner_ref": "0x20"},
            callable_owner_types, callable_owner_index, callable_by_owner, detached_callable_test,
        )
        assign_function_owner(
            {"address": "0x300", "owner_ref": "0x30", "owner_object_class": "Package"},
            callable_owner_types, callable_owner_index, callable_by_owner, detached_callable_test,
        )
        if (
            len(callable_by_owner["0x10"]) != 1
            or len(callable_by_owner["0x20"]) != 1
            or len(detached_callable_test) != 1
            or detached_callable_test[0].get("render_scope") != "DETACHED_OUTER"
        ):
            fail("SELF_TEST_FUNCTION_OUTER_OWNERSHIP_ROUTING_FAILED")

        generated_owner_fixture = {
            "0x10": {"address": "0x10", "name": "BP_Test_C", "source_category": "UCLASS", "object_class": "BlueprintGeneratedClass"},
            "0x20": {"address": "0x20", "name": "ABP_Test_C", "source_category": "UCLASS", "object_class": "AnimBlueprintGeneratedClass"},
            "0x30": {"address": "0x30", "name": "Native_Test", "source_category": "UCLASS", "object_class": "Class"},
        }
        selected_generated_owners = choose_all_types(generated_owner_fixture, "UCLASS")
        if {row["name"] for row in selected_generated_owners} != {"BP_Test_C", "ABP_Test_C", "Native_Test"}:
            fail("SELF_TEST_GENERATED_UCLASS_INCLUSION_FAILED")

        function_group_test = summarize_function_export(
            [
                {"object_class": "Function", "owner_object_class": "BlueprintGeneratedClass", "render_scope": "UCLASS_MEMBER"},
                {"object_class": "Function", "owner_object_class": "AnimBlueprintGeneratedClass", "render_scope": "UCLASS_MEMBER"},
                {"object_class": "DelegateFunction", "owner_object_class": "Package", "render_scope": "DETACHED_OUTER"},
                {"object_class": "SparseDelegateFunction", "owner_object_class": "Package", "render_scope": "DETACHED_OUTER"},
                {"object_class": "LuaFunction", "owner_object_class": "LuaOverridesClass", "render_scope": "UCLASS_MEMBER"},
            ],
            [{"object_class": "DelegateFunction"}],
            [{"object_class": "LuaFunction", "alias_of": "0x1"}],
        )
        if function_group_test.get("canonical_callable_group_counts") != {
            "ANIM_BLUEPRINT": 1,
            "BLUEPRINT": 1,
            "LUA_OVERRIDES": 1,
            "PACKAGE_DELEGATE": 2,
        }:
            fail("SELF_TEST_CANONICAL_CALLABLE_GROUP_SUMMARY_FAILED")
        if classify_canonical_callable_group({
            "object_class": "LuaFunction",
            "owner_object_class": "Class",
        }) != "NATIVE_UCLASS":
            fail("SELF_TEST_LUAFUNCTION_NOT_OVERRIDDEN_BY_OBJECT_CLASS")
        if classify_canonical_callable_group({
            "object_class": "Function",
            "owner_object_class": "ControlRigBlueprintGeneratedClass",
        }) != "BLUEPRINT":
            fail("SELF_TEST_BLUEPRINT_GENERATED_SUBCLASS_GROUP_FAILED")

        alias_fixture_types = {
            "0x100": {
                "address": "0x100",
                "name": "OnTest",
                "source_category": "UFUNCTION",
                "object_class": "LuaFunction",
            },
            "0x200": {
                "address": "0x200",
                "name": "OnTest",
                "source_category": "UFUNCTION",
                "object_class": "Function",
                "metadata": {"outer": {
                    "address": "0x300",
                    "name": "BP_Test_C",
                    "object_class": "BlueprintGeneratedClass",
                }},
            },
        }
        alias_fixture = build_function_alias_record(
            {
                "record_type": "sdk_alias",
                "alias_type_ref": "0x100",
                "canonical_type_ref": "0x200",
                "shared_chain_ref": "0x400",
                "alias_kind": "LUA_OVERRIDES_SHARED_FUNCTION_CHAIN",
                "alias_outer_ref": "0x500",
                "alias_outer_name": "LUA_OVERRIDES_BP_Test_C",
                "alias_outer_class": "LuaOverridesClass",
            },
            alias_fixture_types,
            {0x100: "0x100", 0x200: "0x200"},
            {0x200},
        )
        if (
            alias_fixture.get("object_class") != "LuaFunction"
            or alias_fixture.get("alias_of") != "0x200"
            or alias_fixture.get("owner_object_class") != "LuaOverridesClass"
            or not alias_fixture.get("canonical_target_is_callable")
        ):
            fail("SELF_TEST_CP32_LUA_OVERRIDE_ALIAS_FAILED")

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
