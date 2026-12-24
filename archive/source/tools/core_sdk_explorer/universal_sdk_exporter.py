#!/usr/bin/env python3
from __future__ import annotations

import argparse
import collections
import gzip
import hashlib
import json
import struct
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any

import build_detector
import stage5_sdk_export as stage5
import universal_uenum_inventory as uenum_inventory

PROJECT_ROOT = Path(__file__).resolve().parents[4]
DATASET_DIR = PROJECT_ROOT / "archive" / "data"
REPORT_DIR = PROJECT_ROOT / "archive" / "reports" / "probes"
PROFILES_DIR = Path(__file__).resolve().parent / "build_profiles"
CATALOG_SCHEMA = "silverpalace_reflection_catalog/v1"
UENUM_SCHEMA = "silverpalace_uenum_inventory/v1"
SDK_SCHEMA = "silver-palace-core-sdk-u6/1"
U5_CATALOG_DEFAULTS = {
    "1.0.0.31": {
        "path": "archive/data/SilverPalace_Reflection_Catalog_U5_1.0.0.31_20261224_191028_829206.jsonl.gz",
        "bytes": 36753885,
        "sha256": "6026b5d0adbf9ecf08c1d8bb948a0278a2ca1f87e1b7e960b6106114fb0d7292",
    },
    "1.0.0.41": {
        "path": "archive/data/SilverPalace_Reflection_Catalog_U5_1.0.0.41_20261224_191115_107510.jsonl.gz",
        "bytes": 36352898,
        "sha256": "5300368debbe137164f9fda3c3eec4f8c7fc737407f147e8d6a4c1fc7df43399",
    },
}
REFERENCE_KIND_BY_CLASS_SLOT = {
    "StructProperty": {"+0x70": "USCRIPTSTRUCT"},
    "ObjectProperty": {"+0x70": "UCLASS"},
    "ClassProperty": {"+0x70": "UCLASS", "+0x78": "UCLASS"},
    "ByteProperty": {"+0x70": "UENUM"},
    "EnumProperty": {"+0x78": "UENUM"},
    "SoftObjectProperty": {"+0x70": "UCLASS"},
    "SoftClassProperty": {"+0x70": "UCLASS"},
    "WeakObjectProperty": {"+0x70": "UCLASS"},
    "LazyObjectProperty": {"+0x70": "UCLASS"},
    "InterfaceProperty": {"+0x70": "UCLASS"},
    "DelegateProperty": {"+0x70": "UFUNCTION"},
    "MulticastInlineDelegateProperty": {"+0x70": "UFUNCTION"},
    "MulticastSparseDelegateProperty": {"+0x70": "UFUNCTION"},
}
NESTED_VALIDATION_FOR_RENDERER = "FFIELD_SIGNATURE_AND_OWNER_TAG0_PARENT_VERIFIED"
UNKNOWN_FUNCTION_STATUS = "NOT_CAPTURED_IN_U5_CATALOG"


class ExportError(RuntimeError):
    pass


def fail(message: str) -> None:
    raise ExportError(message)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalize_address(value: Any) -> str | None:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return f"0x{value:X}"
    if isinstance(value, str):
        try:
            return f"0x{int(value, 16):X}"
        except ValueError:
            return None
    return None


def expected_fname_display_name_candidate(base_name: str, number: int) -> str:
    return base_name if number == 0 else f"{base_name}_{number - 1}"


def valid_fuobject_layout(stride: Any, pointer_offset: Any, chunk_size: Any) -> bool:
    return (
        isinstance(stride, int)
        and stride > 0
        and isinstance(pointer_offset, int)
        and pointer_offset >= 0
        and pointer_offset + 8 <= stride
        and isinstance(chunk_size, int)
        and chunk_size > 0
    )


def pointer_target_kind(field_class: str, offset: str, target: dict[str, Any] | None) -> str | None:
    expected = REFERENCE_KIND_BY_CLASS_SLOT.get(field_class, {}).get(offset)
    if expected is None:
        return None
    if not isinstance(target, dict):
        return expected
    target_class = target.get("object_class")
    if expected == "UCLASS" and target_class == "Class":
        return expected
    if expected == "USCRIPTSTRUCT" and target_class == "ScriptStruct":
        return expected
    if expected == "UENUM" and target_class in {"Enum", "UserDefinedEnum"}:
        return expected
    if expected == "UFUNCTION" and target_class in {"Function", "DelegateFunction", "SparseDelegateFunction", "LuaFunction"}:
        return expected
    return None


def build_reference_rows(field_row: dict[str, Any]) -> list[dict[str, Any]]:
    result = []
    field_class = str(field_row.get("field_class") or "UNKNOWN_FIELD_CLASS")
    for candidate in field_row.get("candidate_pointer_targets", []):
        if not isinstance(candidate, dict):
            continue
        target = candidate.get("target")
        if not isinstance(target, dict):
            target = None
        offset = str(candidate.get("offset") or "")
        kind = pointer_target_kind(field_class, offset, target)
        target_address = target.get("address") if target else candidate.get("pointer")
        target_name = target.get("name") if target else None
        target_status = candidate.get("target_status")
        result.append({
            "slot_offset": offset,
            "target_address": normalize_address(target_address),
            "target_name": target_name,
            "target_kind": kind,
            "target_object_class": target.get("object_class") if target else None,
            "target_status": target_status,
            "target_export_status": (
                "UOBJECT_REGISTRY_MATCH_CANDIDATE_NOT_PROMOTED"
                if target_status == "UOBJECT_REGISTRY_MATCH"
                else "UNRESOLVED_CANDIDATE"
            ),
            "candidate_roles": candidate.get("roles", []),
            "semantic_status": "CANDIDATE_NOT_PROMOTED",
        })
    result.sort(key=lambda item: (item["slot_offset"], item["target_address"] or ""))
    return result


def build_nested_pointer_slots(field_row: dict[str, Any]) -> list[dict[str, Any]]:
    result = []
    for candidate in field_row.get("candidate_pointer_targets", []):
        if not isinstance(candidate, dict):
            continue
        target = candidate.get("target")
        if not isinstance(target, dict) or not target.get("object_class") or not target.get("name"):
            continue
        result.append({
            "offset": candidate.get("offset"),
            "status": candidate.get("target_status"),
            "uobject": {
                "class_type": target.get("object_class"),
                "name": target.get("name"),
                "va": target.get("address"),
            },
        })
    return result


def build_legacy_field(
    source: dict[str, Any],
    owner_type_address: str,
    nested_by_parent: dict[str, list[dict[str, Any]]],
    raw_fields_by_address: dict[str, dict[str, Any]],
    recursion_stack: set[str] | None = None,
) -> dict[str, Any]:
    scalar = source.get("candidate_scalar_values", {})
    if not isinstance(scalar, dict):
        scalar = {}
    address = source["address"]
    if recursion_stack is None:
        recursion_stack = set()
    nested_rows = []
    if address not in recursion_stack:
        next_stack = set(recursion_stack)
        next_stack.add(address)
        for relation in sorted(
            nested_by_parent.get(address, []),
            key=lambda row: (str(row.get("slot_offset")), str(row.get("target_field_ref"))),
        ):
            target_address = normalize_address(relation.get("target_field_ref"))
            target_row = raw_fields_by_address.get(target_address or "")
            if not relation.get("target_materialized") or not relation.get("owner_parent_match") or relation.get("owner_tag") != 0:
                continue
            if target_row is None or target_address in next_stack:
                continue
            actual_status = relation.get("validation_status")
            nested_child = {
                "nested_field_ref": target_address,
                "nested_field_name": target_row.get("name") or relation.get("target_field_name"),
                "nested_field_class": target_row.get("field_class") or relation.get("target_field_class"),
                "slot_offset": relation.get("slot_offset"),
                "validation_status": NESTED_VALIDATION_FOR_RENDERER,
                "u5_validation_status": actual_status,
                "owner_tag": relation.get("owner_tag"),
                "owner_parent_match": relation.get("owner_parent_match"),
                "name_rule_expected": relation.get("name_rule_expected"),
                "name_rule_match": relation.get("name_rule_match"),
                "name_rule_anomaly": actual_status == "OWNER_VALID_NAME_RULE_MISMATCH",
                "child_metadata": (
                    {}
                    if target_row.get("field_class") == "BoolProperty"
                    else {
                        "pointer_slots_raw": build_nested_pointer_slots(target_row),
                        "candidate_pointer_values": target_row.get("candidate_pointer_values", {}),
                        "candidate_scalar_values": target_row.get("candidate_scalar_values", {}),
                        "raw_extension_0x30_to_0x8F_hex": target_row.get("raw_extension_0x30_to_0x8F_hex"),
                        "extension_read_status": target_row.get("extension_read_status"),
                        "nested_validation": target_row.get("nested_validation"),
                    }
                ),
                "u5_source_evidence": make_u5_field_evidence(target_row),
                "nested_children": [],
            }
            nested_child["nested_children"] = build_legacy_field(
                target_row,
                owner_type_address,
                nested_by_parent,
                raw_fields_by_address,
                next_stack,
            )["nested"]
            nested_rows.append(nested_child)

    references = build_reference_rows(source)
    raw_extension = source.get("raw_extension_0x30_to_0x8F_hex")
    return {
        "address": address,
        "field_name": source.get("name"),
        "field_class": source.get("field_class"),
        "owner_type_ref": owner_type_address,
        "owner_field_ref": source.get("owner", {}).get("address"),
        "owner_tag": source.get("owner", {}).get("tag"),
        "next_field_ref": source.get("next"),
        "source_references": source.get("source_references", []),
        "layout": {
            "offset_0x44_raw_candidate": scalar.get("+0x44_i32"),
            "element_size_0x30": scalar.get("+0x30_i32"),
            "array_dim_candidate": None,
            "array_dim_status": "NOT_EXPORTED_BY_U5_CATALOG",
            "allocation_size": None,
        },
        "value_34_raw": scalar.get("+0x34_i32"),
        "flags_38_raw_candidate": scalar.get("+0x38_u64"),
        "value_40_raw": scalar.get("+0x40_u32"),
        "metadata": (
            {}
            if source.get("field_class") == "BoolProperty"
            else {
                "candidate_pointer_values": source.get("candidate_pointer_values", {}),
                "candidate_scalar_values": scalar,
                "raw_field_header_hex": source.get("raw_field_header_hex"),
                "raw_extension_0x30_to_0x8F_hex": raw_extension,
                "extension_read_status": source.get("extension_read_status"),
                "extension_read_window_bytes": source.get("extension_read_window_bytes"),
                "extension_extent_note": source.get("extension_extent_note"),
                "nested_validation": source.get("nested_validation"),
            }
        ),
        "references": references,
        "nested": nested_rows,
        "u5_source_evidence": {
            "discovery_kind": source.get("discovery_kind"),
            "source_category": source.get("source_category"),
            "owner": source.get("owner"),
            "source_references": source.get("source_references", []),
            "parent_field_ref": source.get("parent_field_ref"),
            "nested_slot_offset": source.get("nested_slot_offset"),
            "next": source.get("next"),
            "next_target_status": source.get("next_target_status"),
            "field_flags_0x28_raw": source.get("field_flags_0x28_raw"),
            "candidate_pointer_values": source.get("candidate_pointer_values", {}),
            "candidate_pointer_targets": source.get("candidate_pointer_targets", []),
            "raw_field_header_hex": source.get("raw_field_header_hex"),
            "raw_extension_0x30_to_0x8F_hex": raw_extension,
            "extension_read_status": source.get("extension_read_status"),
            "extension_extent_note": source.get("extension_extent_note"),
            "nested_validation": source.get("nested_validation"),
        },
    }


def build_field_models(
    field_rows: dict[str, dict[str, Any]],
    type_rows: dict[str, dict[str, Any]],
    field_relations: list[dict[str, Any]],
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    nested_by_parent: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for relation in field_relations:
        if relation.get("relation_kind") == "NESTED_FFIELD_CHILD":
            source = normalize_address(relation.get("source_field_ref"))
            if source:
                nested_by_parent[source].append(relation)
    legacy_by_source: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    legacy_by_address: dict[str, dict[str, Any]] = {}
    for type_address, type_row in type_rows.items():
        child = type_row.get("child_properties") or {}
        addresses = child.get("field_addresses", [])
        legacy_rows = []
        for address_value in addresses:
            address = normalize_address(address_value)
            source = field_rows.get(address or "")
            if source is None:
                fail(f"TYPE_CHILD_FIELD_MISSING={type_address}:{address}")
            legacy = build_legacy_field(
                source, type_address, nested_by_parent, field_rows
            )
            legacy_rows.append(legacy)
            legacy_by_address.setdefault(address, legacy)
        legacy_by_source[type_address] = legacy_rows
    return dict(legacy_by_source), legacy_by_address, dict(nested_by_parent)


def source_type_record(row: dict[str, Any]) -> dict[str, Any]:
    outer = row.get("outer") if isinstance(row.get("outer"), dict) else {}
    parent = row.get("super_struct") if isinstance(row.get("super_struct"), dict) else {}
    return {
        "address": normalize_address(row.get("address")),
        "registry_index": row.get("registry_index"),
        "name": row.get("name"),
        "source_category": row.get("source_category"),
        "object_class": row.get("object_class"),
        "outer": outer,
        "object_path": row.get("object_path"),
        "super_struct_ref": normalize_address(parent.get("address")),
        "super_struct_name": parent.get("name"),
        "properties_size_candidate": row.get("owner_dword_0x58_candidate"),
        "child_properties": row.get("child_properties"),
        "u5_source_evidence": {
            "raw_header_hex": row.get("raw_header_hex"),
            "raw_header_read_window_bytes": row.get("raw_header_read_window_bytes"),
            "raw_header_status": row.get("raw_header_status"),
            "outer_path_status": row.get("outer_path_status"),
            "super_struct_chain": row.get("super_struct_chain"),
            "base_chain_raw_pointer_candidate": row.get("base_chain_raw_pointer_candidate"),
            "class_children_head_candidate": row.get("class_children_head_candidate"),
            "owner_dword_0x58_candidate": row.get("owner_dword_0x58_candidate"),
            "owner_dword_0x5C_candidate": row.get("owner_dword_0x5C_candidate"),
            "raw_qword_0x28_candidate": row.get("raw_qword_0x28_candidate"),
            "child_properties": row.get("child_properties"),
            "chain_status": row.get("chain_status"),
            "chain_complete": row.get("chain_complete"),
        },
    }


def function_group(function_row: dict[str, Any]) -> str:
    outer_class = function_row.get("owner_object_class")
    if outer_class == "LuaOverridesClass":
        return "LUA_OVERRIDES"
    if outer_class == "Package":
        return "PACKAGE_OUTER"
    if isinstance(outer_class, str) and "AnimBlueprint" in outer_class:
        return "ANIM_BLUEPRINT"
    if isinstance(outer_class, str) and "Blueprint" in outer_class:
        return "BLUEPRINT"
    if outer_class == "Class":
        return "NATIVE_UCLASS"
    return "OTHER_OUTER"


def make_function_record(row: dict[str, Any]) -> dict[str, Any]:
    outer = row.get("outer") if isinstance(row.get("outer"), dict) else {}
    return {
        "address": normalize_address(row.get("address")),
        "name": row.get("name"),
        "object_class": row.get("object_class"),
        "owner_ref": normalize_address(outer.get("address")),
        "owner_name": outer.get("name"),
        "owner_object_class": outer.get("object_class"),
        "parameter_source_ref": normalize_address(row.get("address")),
        "canonical_callable_role": "REFLECTED_UFUNCTION_OBJECT",
        "canonical_callable_group": None,
        "func_native_candidate": None,
        "func_exec_target_role_candidate": "NOT_ESTABLISHED",
        "func_exec_target_pointer_group_count": None,
        "implementation_runtime_va_candidate": None,
        "implementation_ida_ea_candidate": None,
        "native_target_classification": UNKNOWN_FUNCTION_STATUS,
        "d8_sidecar_consistency": UNKNOWN_FUNCTION_STATUS,
        "implementation_address_status": UNKNOWN_FUNCTION_STATUS,
        "parameter_semantics_status": "NOT_DECODED_FROM_RAW_PROPERTY_FLAGS",
        "u5_source_evidence": {
            "registry_index": row.get("registry_index"),
            "raw_header_hex": row.get("raw_header_hex"),
            "raw_header_read_window_bytes": row.get("raw_header_read_window_bytes"),
            "child_properties": row.get("child_properties"),
            "super_struct": row.get("super_struct"),
            "outer": outer,
            "object_path": row.get("object_path"),
        },
    }


def detect_function_aliases(
    functions: list[dict[str, Any]],
    source_type_rows: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    canonical_by_signature: dict[tuple[str, tuple[str, ...]], list[dict[str, Any]]] = collections.defaultdict(list)
    source_by_address = {normalize_address(row.get("address")): row for row in source_type_rows.values()}
    for function in functions:
        source = source_by_address.get(function["address"])
        if source is None:
            continue
        child = source.get("child_properties") or {}
        field_addresses = tuple(normalize_address(value) for value in child.get("field_addresses", []))
        if not field_addresses:
            continue
        outer = source.get("outer") if isinstance(source.get("outer"), dict) else {}
        if function.get("object_class") != "LuaFunction" and outer.get("object_class") != "LuaOverridesClass":
            canonical_by_signature[(str(function.get("name")), field_addresses)].append(function)
    canonical = []
    aliases = []
    for function in functions:
        source = source_by_address.get(function["address"])
        outer = source.get("outer") if isinstance(source and source.get("outer"), dict) else {}
        child = source.get("child_properties") if source else {}
        field_addresses = tuple(
            normalize_address(value)
            for value in (child or {}).get("field_addresses", [])
        )
        match = []
        if (
            function.get("object_class") == "LuaFunction"
            and outer.get("object_class") == "LuaOverridesClass"
            and field_addresses
        ):
            match = canonical_by_signature.get((str(function.get("name")), field_addresses), [])
        if len(match) == 1:
            function["canonical_callable_role"] = "LUA_OVERRIDE_ALIAS_CANDIDATE"
            function["canonical_callable_group"] = "LUA_OVERRIDES"
            function["alias_of"] = match[0]["address"]
            function["alias_validation_status"] = "IDENTICAL_NAME_AND_CHILDPROPERTIES_ADDRESS_SEQUENCE"
            aliases.append(function)
        else:
            function["canonical_callable_group"] = function_group(function)
            if function.get("object_class") == "LuaFunction" and outer.get("object_class") == "LuaOverridesClass":
                function["alias_validation_status"] = (
                    "NO_UNIQUE_IDENTICAL_CANONICAL_CHAIN_MATCH"
                )
            canonical.append(function)
    return canonical, aliases


def attach_function_parameters(
    function: dict[str, Any],
    fields_by_owner: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    parameters = fields_by_owner.get(function.get("parameter_source_ref") or function.get("address"), [])
    _, record = stage5.render_function(function, parameters)
    for parameter, field in zip(record.get("parameters", []), parameters):
        parameter["field_address"] = field.get("address")
        parameter["u5_source_evidence"] = field.get("u5_source_evidence")
    record["u5_function_evidence"] = function.get("u5_source_evidence")
    return record


def select_unambiguous_enum_rows(
    enums: list[dict[str, Any]],
    include_all_unique: bool,
    required_names: list[str] | None,
) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    enums = sorted(
        enums,
        key=lambda row: (
            str(row.get("enum") or "").casefold(),
            str(row.get("object_va") or ""),
        ),
    )
    by_name: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for row in enums:
        name = row.get("enum")
        if isinstance(name, str) and name:
            by_name[name.casefold()].append(row)

    ambiguous_by_key = {
        name: str(matches[0].get("enum") or name)
        for name, matches in by_name.items()
        if len(matches) > 1
    }
    required_by_key: dict[str, str] = {}
    for name in required_names or []:
        required_by_key.setdefault(name.casefold(), name)
    required = sorted(required_by_key.values(), key=str.casefold)
    missing = [name for name in required if not by_name.get(name.casefold())]
    for name in required:
        if len(by_name.get(name.casefold(), [])) > 1:
            ambiguous_by_key[name.casefold()] = name
    ambiguous = sorted(ambiguous_by_key.values(), key=str.casefold)
    if include_all_unique:
        selected = [
            matches[0]
            for name, matches in sorted(by_name.items())
            if len(matches) == 1
        ]
    else:
        selected = [
            by_name[name.casefold()][0]
            for name in required
            if len(by_name.get(name.casefold(), [])) == 1
        ]
    selected.sort(key=lambda row: (
        str(row.get("enum") or "").casefold(),
        str(row.get("object_va") or ""),
    ))
    return selected, missing, ambiguous


def build_enum_rows_from_inventory(
    enum_path: Path,
    include_all_unique: bool,
    required_names: list[str] | None,
) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    rows = stage5.read_jsonl_gzip(enum_path, "U6_UENUM_INVENTORY")
    enums = [
        row for row in rows
        if row.get("record_type") == "uenum"
        and isinstance(row.get("enum"), str)
        and isinstance(row.get("entries"), list)
    ]
    return select_unambiguous_enum_rows(enums, include_all_unique, required_names)

def catalog_fixture_validation(
    path: Path,
    build_version: str,
    catalog_bytes: int,
    digest: str,
) -> str:
    fixture = U5_CATALOG_DEFAULTS.get(build_version)
    if fixture is None:
        return "NO_PINNED_GOLDEN_FIXTURE"
    canonical_path = (PROJECT_ROOT / fixture["path"]).resolve()
    if path.expanduser().resolve() != canonical_path:
        return "REBUILT_DATASET_SEMANTIC_VALIDATION"
    if catalog_bytes != fixture["bytes"]:
        fail(f"U5_CATALOG_FIXTURE_SIZE_MISMATCH={catalog_bytes}!={fixture['bytes']}")
    if digest != fixture["sha256"]:
        fail(f"U5_CATALOG_FIXTURE_SHA256_MISMATCH={digest}!={fixture['sha256']}")
    return "CANONICAL_GOLDEN_BYTE_MATCH"


def validate_catalog(
    path: Path,
    build_version: str,
    profile: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, dict[str, Any]], dict[str, dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    if not path.is_file():
        fail(f"U5_CATALOG_MISSING={path}")
    catalog_bytes = path.stat().st_size
    if catalog_bytes <= 0:
        fail("U5_CATALOG_EMPTY")
    digest = sha256_file(path)
    fixture_validation = catalog_fixture_validation(
        path, build_version, catalog_bytes, digest
    )

    manifest = None
    type_rows: dict[str, dict[str, Any]] = {}
    field_rows: dict[str, dict[str, Any]] = {}
    type_relations = []
    field_relations = []
    pointer_candidates = []
    counts: collections.Counter[str] = collections.Counter()
    partial_rows = 0
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        for expected_index, line in enumerate(handle):
            if not line.endswith("\n"):
                fail(f"U5_CATALOG_MISSING_NEWLINE={expected_index}")
            row = json.loads(line)
            if not isinstance(row, dict) or row.get("catalog_record_index") != expected_index:
                fail(f"U5_CATALOG_RECORD_INDEX_MISMATCH={expected_index}")
            record_type = row.get("record_type")
            counts[str(record_type)] += 1
            if expected_index == 0:
                if record_type != "reflection_catalog_manifest" or row.get("catalog_schema") != CATALOG_SCHEMA:
                    fail("U5_CATALOG_MANIFEST_OR_SCHEMA_MISMATCH")
                manifest = row
            elif record_type == "reflected_type":
                address = normalize_address(row.get("address"))
                if not address or address in type_rows:
                    fail(f"U5_CATALOG_DUPLICATE_OR_INVALID_TYPE={address!r}")
                type_rows[address] = row
                partial_rows += int(row.get("row_status") != "OK")
            elif record_type == "reflected_field":
                address = normalize_address(row.get("address"))
                if not address or address in field_rows:
                    fail(f"U5_CATALOG_DUPLICATE_OR_INVALID_FIELD={address!r}")
                field_rows[address] = row
                partial_rows += int(row.get("row_status") != "OK")
            elif record_type == "reflected_type_relation":
                type_relations.append(row)
            elif record_type == "reflected_field_relation":
                field_relations.append(row)
            elif record_type == "reflected_pointer_candidate":
                pointer_candidates.append(row)
            else:
                fail(f"U5_CATALOG_UNKNOWN_RECORD_TYPE={record_type!r}")
    if manifest is None:
        fail("U5_CATALOG_MANIFEST_MISSING")
    identity = manifest.get("build_identity") or {}
    registry = manifest.get("source_registry") or {}
    source_core = manifest.get("source_core") or {}
    expected_registry = profile.get("registry_dataset") or {}
    if source_core.get("read_only") is not True or not isinstance(source_core.get("bytes"), int) or source_core["bytes"] <= 0:
        fail("U5_CATALOG_SOURCE_CORE_IDENTITY_INVALID")
    if identity.get("content_build_version") != build_version:
        fail("U5_CATALOG_BUILD_VERSION_MISMATCH")
    if identity.get("profile_id") != profile.get("profile_id"):
        fail("U5_CATALOG_PROFILE_ID_MISMATCH")
    if identity.get("executable_uuid") != profile.get("binary_identity", {}).get("uuid"):
        fail("U5_CATALOG_EXECUTABLE_UUID_MISMATCH")
    expected_text_base = build_detector.parse_integer(
        profile.get("binary_identity", {}).get("preferred_text_base"),
        "profile preferred_text_base",
    )
    if identity.get("preferred_text_base") != expected_text_base:
        fail("U5_CATALOG_PREFERRED_TEXT_BASE_MISMATCH")
    if not isinstance(identity.get("runtime_slide"), int) or identity["runtime_slide"] < 0:
        fail("U5_CATALOG_RUNTIME_SLIDE_INVALID")
    if registry.get("schema") != expected_registry.get("schema"):
        fail("U5_CATALOG_REGISTRY_SCHEMA_MISMATCH")
    if expected_registry.get("content_build_version") != build_version:
        fail("U5_PROFILE_REGISTRY_BUILD_VERSION_MISMATCH")
    if registry.get("sha256") != expected_registry.get("sha256"):
        fail("U5_CATALOG_REGISTRY_SHA256_MISMATCH")
    if registry.get("bytes") != expected_registry.get("bytes"):
        fail("U5_CATALOG_REGISTRY_BYTES_MISMATCH")
    expected_registry_path = (PROJECT_ROOT / str(expected_registry.get("path", ""))).resolve()
    observed_registry_path = Path(str(registry.get("path", ""))).expanduser()
    if not observed_registry_path.is_absolute():
        observed_registry_path = PROJECT_ROOT / observed_registry_path
    if observed_registry_path.resolve() != expected_registry_path:
        fail("U5_CATALOG_REGISTRY_PATH_MISMATCH")

    advertised = manifest.get("record_counts") or {}
    count_checks = {
        "reflected_type": len(type_rows),
        "reflected_field": len(field_rows),
        "reflected_type_relation": len(type_relations),
        "reflected_field_relation": len(field_relations),
        "reflected_pointer_candidate": len(pointer_candidates),
    }
    for key, observed in count_checks.items():
        if advertised.get(key) != observed:
            fail(f"U5_CATALOG_MANIFEST_COUNT_MISMATCH_{key}={advertised.get(key)!r}!={observed}")
    if partial_rows:
        fail(f"U5_CATALOG_HAS_PARTIAL_ROWS={partial_rows}")

    child_field_refs = []
    for address, row in type_rows.items():
        if row.get("source_category") not in {"UCLASS", "USCRIPTSTRUCT", "UFUNCTION"}:
            fail(f"U5_CATALOG_INVALID_TYPE_CATEGORY={address}")
        child = row.get("child_properties")
        if not isinstance(child, dict) or not isinstance(child.get("field_addresses"), list):
            fail(f"U5_CATALOG_CHILD_PROPERTIES_MISSING={address}")
        for field_address in child["field_addresses"]:
            normalized = normalize_address(field_address)
            if normalized not in field_rows:
                fail(f"U5_CATALOG_CHILD_FIELD_MISSING={address}:{field_address}")
            child_field_refs.append(normalized)
    if any(not isinstance(row.get("source_type_ref"), str) or normalize_address(row.get("source_type_ref")) not in type_rows for row in type_relations):
        fail("U5_CATALOG_TYPE_RELATION_SOURCE_MISSING")
    for relation in field_relations:
        source = normalize_address(relation.get("source_field_ref"))
        target = normalize_address(relation.get("target_field_ref"))
        if source not in field_rows:
            fail(f"U5_CATALOG_FIELD_RELATION_SOURCE_MISSING={source}")
        if relation.get("target_materialized") and target not in field_rows:
            fail(f"U5_CATALOG_MATERIALIZED_NESTED_TARGET_MISSING={target}")
        if relation.get("target_materialized") and (
            relation.get("owner_tag") != 0 or relation.get("owner_parent_match") is not True
        ):
            fail(f"U5_CATALOG_NESTED_OWNER_GATE_MISMATCH={source}:{target}")
    for field_address, field_row in field_rows.items():
        if field_row.get("next_target_status") == "EXPORTED_FFIELD":
            if normalize_address(field_row.get("next")) not in field_rows:
                fail(f"U5_CATALOG_NEXT_TARGET_MISSING={field_address}")
        if field_row.get("discovery_kind") == "NESTED_REFERENCE":
            if normalize_address(field_row.get("parent_field_ref")) not in field_rows:
                fail(f"U5_CATALOG_NESTED_PARENT_MISSING={field_address}")
        for source in field_row.get("source_references", []):
            source_address = normalize_address(source.get("address"))
            if source.get("kind") == "UOBJECT_CHILDPROPERTIES_SOURCE" and source_address not in type_rows:
                fail(f"U5_CATALOG_FIELD_SOURCE_TYPE_MISSING={field_address}:{source_address}")
            if source.get("kind") == "PARENT_FFIELD" and source_address not in field_rows:
                fail(f"U5_CATALOG_FIELD_PARENT_SOURCE_MISSING={field_address}:{source_address}")
    for candidate in pointer_candidates:
        source_address = normalize_address(candidate.get("source_field_ref"))
        if source_address not in field_rows:
            fail(f"U5_CATALOG_POINTER_CANDIDATE_SOURCE_MISSING={source_address}")
        target_address = normalize_address(candidate.get("target_address"))
        if candidate.get("target_in_exported_field_set") and target_address not in field_rows:
            fail(f"U5_CATALOG_POINTER_CANDIDATE_TARGET_MISSING={target_address}")
    if len(set(child_field_refs)) == 0:
        fail("U5_CATALOG_CHILD_FIELD_POPULATION_EMPTY")

    category_counts = dict(collections.Counter(
        str(row.get("source_category")) for row in type_rows.values()
    ))
    summary = {
        "path": str(path),
        "bytes": catalog_bytes,
        "sha256": digest,
        "fixture_validation": fixture_validation,
        "schema": CATALOG_SCHEMA,
        "profile_id": identity.get("profile_id"),
        "content_build_version": identity.get("content_build_version"),
        "source_core": source_core,
        "registry_sha256": registry.get("sha256"),
        "record_counts": count_checks,
        "category_counts": category_counts,
        "child_field_references": len(child_field_refs),
        "unique_child_field_references": len(set(child_field_refs)),
        "partial_rows": partial_rows,
        "nested_name_rule_anomalies": sum(
            1 for row in field_relations
            if row.get("validation_status") == "OWNER_VALID_NAME_RULE_MISMATCH"
        ),
        "property_link_candidate_rows": sum(
            1 for row in pointer_candidates if row.get("candidate_role") == "FPROPERTY_LINK_CANDIDATE"
        ),
        "registry_pointer_candidate_rows": sum(
            1 for row in pointer_candidates if row.get("candidate_role") == "REGISTRY_TYPE_REFERENCE_CANDIDATE"
        ),
    }
    return manifest, type_rows, field_rows, type_relations, field_relations, pointer_candidates, summary


def validate_enum_inventory(
    path: Path,
    build_version: str,
    catalog_manifest: dict[str, Any],
    profile: dict[str, Any],
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    if not path.is_file():
        fail(f"UENUM_INVENTORY_MISSING={path}")
    manifest = None
    rows = []
    indices = set()
    names = set()
    object_addresses = set()
    pair_entries = 0
    class_counts: collections.Counter[str] = collections.Counter()
    cpp_status_counts: collections.Counter[str] = collections.Counter()
    pair_status_counts: collections.Counter[str] = collections.Counter()
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        for expected_index, line in enumerate(handle):
            if not line.endswith("\n"):
                fail(f"UENUM_INVENTORY_MISSING_NEWLINE={expected_index}")
            row = json.loads(line)
            if not isinstance(row, dict) or row.get("catalog_record_index") != expected_index:
                fail(f"UENUM_INVENTORY_INDEX_MISMATCH={expected_index}")
            if expected_index == 0:
                if row.get("record_type") != "uenum_inventory_manifest" or row.get("schema") != UENUM_SCHEMA:
                    fail("UENUM_INVENTORY_MANIFEST_OR_SCHEMA_MISMATCH")
                manifest = row
                continue
            if row.get("record_type") != "uenum":
                fail(f"UENUM_INVENTORY_UNKNOWN_RECORD_TYPE={row.get('record_type')!r}")
            enum_name = row.get("enum")
            index = row.get("registry_index")
            enum_class = row.get("class")
            if enum_class not in {"Enum", "UserDefinedEnum"}:
                fail(f"UENUM_INVENTORY_INVALID_CLASS={enum_class!r}")
            if not uenum_inventory.enum_tail_matches_record(row):
                fail(f"UENUM_INVENTORY_RAW_TAIL_FIELD_MISMATCH={row.get('enum')!r}")
            object_address = normalize_address(row.get("object_va"))
            if not isinstance(enum_name, str) or not enum_name:
                fail(f"UENUM_INVENTORY_INVALID_NAME={enum_name!r}")
            if row.get("registry_item_verification") != "VERIFIED":
                fail(f"UENUM_INVENTORY_REGISTRY_RECIPROCITY_MISSING={enum_name}")
            try:
                header_raw = bytes.fromhex(row.get("registry_object_header_raw_hex") or "")
                item_raw = bytes.fromhex(row.get("fuobject_item_raw_hex") or "")
            except ValueError:
                fail(f"UENUM_INVENTORY_REGISTRY_RAW_BYTES_INVALID={enum_name}")
            if len(header_raw) != 0x28:
                fail(f"UENUM_INVENTORY_REGISTRY_HEADER_SIZE_INVALID={enum_name}")
            item_stride = row.get("item_stride")
            item_pointer_offset = row.get("item_pointer_offset")
            if not isinstance(item_stride, int) or len(item_raw) != item_stride:
                fail(f"UENUM_INVENTORY_FUOBJECT_ITEM_SIZE_INVALID={enum_name}")
            if not isinstance(item_pointer_offset, int) or item_pointer_offset < 0 or item_pointer_offset + 8 > item_stride:
                fail(f"UENUM_INVENTORY_FUOBJECT_POINTER_OFFSET_INVALID={enum_name}")
            try:
                class_address = int(str(row.get("class_va")), 16)
                object_va = int(str(row.get("object_va")), 16)
            except ValueError:
                fail(f"UENUM_INVENTORY_OBJECT_POINTER_FORMAT_INVALID={enum_name}")
            if struct.unpack_from("<i", header_raw, 0x0C)[0] != index:
                fail(f"UENUM_INVENTORY_REGISTRY_HEADER_INDEX_MISMATCH={enum_name}")
            if struct.unpack_from("<I", header_raw, 0x08)[0] != row.get("object_flags"):
                fail(f"UENUM_INVENTORY_REGISTRY_HEADER_FLAGS_MISMATCH={enum_name}")
            if struct.unpack_from("<Q", header_raw, 0x10)[0] != class_address:
                fail(f"UENUM_INVENTORY_REGISTRY_HEADER_CLASS_MISMATCH={enum_name}")
            if struct.unpack_from("<I", header_raw, 0x18)[0] != row.get("fname_entry_id"):
                fail(f"UENUM_INVENTORY_REGISTRY_HEADER_FNAME_ID_MISMATCH={enum_name}")
            if struct.unpack_from("<I", header_raw, 0x1C)[0] != row.get("fname_number_raw"):
                fail(f"UENUM_INVENTORY_REGISTRY_HEADER_FNAME_NUMBER_MISMATCH={enum_name}")
            try:
                outer_address = int(str(row.get("outer_va") or "0"), 16)
            except ValueError:
                fail(f"UENUM_INVENTORY_OUTER_POINTER_FORMAT_INVALID={enum_name}")
            if struct.unpack_from("<Q", header_raw, 0x20)[0] != outer_address:
                fail(f"UENUM_INVENTORY_REGISTRY_HEADER_OUTER_MISMATCH={enum_name}")
            if struct.unpack_from("<Q", item_raw, item_pointer_offset)[0] != object_va:
                fail(f"UENUM_INVENTORY_FUOBJECT_POINTER_MISMATCH={enum_name}")
            if not isinstance(index, int) or index in indices:
                fail(f"UENUM_INVENTORY_DUPLICATE_OR_INVALID_REGISTRY_INDEX={index!r}")
            if not object_address or object_address in object_addresses:
                fail(f"UENUM_INVENTORY_DUPLICATE_OR_INVALID_OBJECT_ADDRESS={object_address!r}")
            object_fname_hex = row.get("enum_fname_raw_entry_hex")
            if row.get("enum_fname_decode_status") != "OK" or not isinstance(object_fname_hex, str):
                fail(f"UENUM_INVENTORY_OBJECT_FNAME_EVIDENCE_MISSING={enum_name}")
            object_fname = uenum_inventory.decode_raw_fname_entry(object_fname_hex)
            if object_fname.get("status") != "OK" or object_fname.get("value") != enum_name:
                fail(f"UENUM_INVENTORY_OBJECT_FNAME_RAW_MISMATCH={enum_name}")
            expected_object_display = expected_fname_display_name_candidate(
                enum_name, row.get("fname_number_raw", -1)
            )
            if row.get("enum_display_name_candidate") != expected_object_display:
                fail(f"UENUM_INVENTORY_OBJECT_FNAME_DISPLAY_CANDIDATE_MISMATCH={enum_name}")
            names.add(enum_name.casefold())
            indices.add(index)
            object_addresses.add(object_address)
            class_counts[enum_class] += 1
            cpp_type_status = row.get("cpp_type_status")
            pair_status = row.get("pair_array_status")
            cpp_header = row.get("cpp_type_header") or {}
            cpp_num = cpp_header.get("num")
            if not isinstance(cpp_type_status, str) or not cpp_type_status:
                fail(f"UENUM_INVENTORY_CPP_TYPE_STATUS_MISSING={enum_name}")
            if cpp_type_status == "DECODED_UTF16":
                raw_cpp = row.get("cpp_type_raw_hex")
                if not isinstance(cpp_num, int) or cpp_num <= 0 or not isinstance(raw_cpp, str):
                    fail(f"UENUM_INVENTORY_CPP_TYPE_RAW_MISSING={enum_name}")
                try:
                    cpp_bytes = bytes.fromhex(raw_cpp)
                    cpp_decoded = cpp_bytes.decode("utf-16le", errors="strict")
                except (ValueError, UnicodeDecodeError):
                    fail(f"UENUM_INVENTORY_CPP_TYPE_RAW_INVALID={enum_name}")
                if len(cpp_bytes) != cpp_num * 2 or not cpp_decoded.endswith("\x00"):
                    fail(f"UENUM_INVENTORY_CPP_TYPE_RAW_LENGTH_OR_TERMINATOR_MISMATCH={enum_name}")
                if cpp_decoded[:-1] != row.get("cpp_type"):
                    fail(f"UENUM_INVENTORY_CPP_TYPE_TEXT_MISMATCH={enum_name}")
            elif row.get("cpp_type") is not None:
                fail(f"UENUM_INVENTORY_CPP_TYPE_STATUS_VALUE_MISMATCH={enum_name}")
            cpp_form_raw = row.get("cpp_form_raw")
            expected_cpp_form = {0: "Regular", 1: "Namespaced", 2: "EnumClass"}.get(cpp_form_raw)
            if row.get("cpp_form") != expected_cpp_form:
                fail(f"UENUM_INVENTORY_CPP_FORM_RAW_MISMATCH={enum_name}")
            cpp_status_counts[cpp_type_status] += 1
            pair_status_counts[str(pair_status)] += 1
            entries = row.get("entries")
            if not isinstance(entries, list):
                fail(f"UENUM_INVENTORY_ENTRIES_NOT_LIST={enum_name}")
            if pair_status == "ALL_PAIR_NAMES_VALID":
                if len(entries) != row.get("names_array_num"):
                    fail(f"UENUM_INVENTORY_ENTRY_COUNT_MISMATCH={enum_name}")
                for entry_index, entry in enumerate(entries):
                    if entry.get("index") != entry_index:
                        fail(f"UENUM_INVENTORY_PAIR_INDEX_MISMATCH={enum_name}:{entry_index}")
                    if entry.get("name_status") != "OK":
                        fail(f"UENUM_INVENTORY_PAIR_NAME_STATUS_MISMATCH={enum_name}:{entry_index}")
                    raw_fname_hex = entry.get("fname_raw_entry_hex")
                    if not isinstance(raw_fname_hex, str) or not raw_fname_hex:
                        fail(f"UENUM_INVENTORY_RAW_FNAME_ENTRY_MISSING={enum_name}:{entry_index}")
                    decoded_fname = uenum_inventory.decode_raw_fname_entry(raw_fname_hex)
                    if decoded_fname.get("status") != "OK":
                        fail(f"UENUM_INVENTORY_RAW_FNAME_ENTRY_INVALID={enum_name}:{entry_index}")
                    if decoded_fname.get("value") != entry.get("name"):
                        fail(f"UENUM_INVENTORY_RAW_FNAME_NAME_MISMATCH={enum_name}:{entry_index}")
                    base_name = entry.get("name")
                    entry_id = entry.get("entry_id")
                    number = entry.get("fname_number_raw")
                    value = entry.get("value_signed")
                    if not isinstance(base_name, str) or not base_name:
                        fail(f"UENUM_INVENTORY_PAIR_NAME_INVALID={enum_name}:{entry_index}")
                    if not isinstance(entry_id, int) or not 0 <= entry_id <= 0xFFFFFFFF:
                        fail(f"UENUM_INVENTORY_PAIR_ENTRY_ID_INVALID={enum_name}:{entry_index}")
                    if not isinstance(number, int) or not 0 <= number <= 0xFFFFFFFF:
                        fail(f"UENUM_INVENTORY_PAIR_NUMBER_INVALID={enum_name}:{entry_index}")
                    if not isinstance(value, int):
                        fail(f"UENUM_INVENTORY_PAIR_VALUE_INVALID={enum_name}:{entry_index}")
                    raw_hex = entry.get("raw_pair_bytes_hex")
                    if not isinstance(raw_hex, str) or len(raw_hex) != 32:
                        fail(f"UENUM_INVENTORY_RAW_PAIR_BYTES_MISSING={enum_name}:{entry_index}")
                    try:
                        raw_pair = bytes.fromhex(raw_hex)
                    except ValueError:
                        fail(f"UENUM_INVENTORY_RAW_PAIR_HEX_INVALID={enum_name}:{entry_index}")
                    if (
                        int.from_bytes(raw_pair[0:4], "little") != entry_id
                        or int.from_bytes(raw_pair[4:8], "little") != number
                        or int.from_bytes(raw_pair[8:16], "little", signed=True) != value
                    ):
                        fail(f"UENUM_INVENTORY_RAW_PAIR_DECODE_MISMATCH={enum_name}:{entry_index}")
                    expected_hex = f"0x{(value & 0xFFFFFFFFFFFFFFFF):016X}"
                    if entry.get("value_hex") != expected_hex:
                        fail(f"UENUM_INVENTORY_PAIR_VALUE_HEX_MISMATCH={enum_name}:{entry_index}")
                    expected_display = expected_fname_display_name_candidate(base_name, number)
                    if entry.get("fname_display_name_candidate") != expected_display:
                        fail(f"UENUM_INVENTORY_DISPLAY_NAME_CANDIDATE_MISMATCH={enum_name}:{entry_index}")
                pair_entries += len(entries)
            elif pair_status == "EMPTY_ARRAY":
                if row.get("names_array_num") != 0 or entries:
                    fail(f"UENUM_INVENTORY_EMPTY_ARRAY_CONTRACT={enum_name}")
            else:
                fail(f"UENUM_INVENTORY_PAIR_ARRAY_NOT_VALID={enum_name}:{pair_status}")
            rows.append(row)
    if manifest is None:
        fail("UENUM_INVENTORY_MANIFEST_MISSING")
    identity = manifest.get("build_identity") or {}
    registry = manifest.get("source_registry") or {}
    inventory_core = manifest.get("source_core") or {}
    validation_summary = manifest.get("validation_summary") or {}
    catalog_identity = catalog_manifest.get("build_identity") or {}
    catalog_registry = catalog_manifest.get("source_registry") or {}
    catalog_core = catalog_manifest.get("source_core") or {}
    if inventory_core.get("read_only") is not True or catalog_core.get("read_only") is not True:
        fail("UENUM_INVENTORY_SOURCE_CORE_NOT_READ_ONLY")
    if inventory_core.get("bytes") != catalog_core.get("bytes"):
        fail("UENUM_INVENTORY_SOURCE_CORE_SIZE_MISMATCH")
    if inventory_core.get("mtime_ns") != catalog_core.get("mtime_ns"):
        fail("UENUM_INVENTORY_SOURCE_CORE_MTIME_MISMATCH")
    inventory_core_path = Path(str(inventory_core.get("resolved_path") or inventory_core.get("path") or "")).expanduser()
    catalog_core_path = Path(str(catalog_core.get("path") or "")).expanduser()
    if not inventory_core_path.is_absolute() or not catalog_core_path.is_absolute():
        fail("UENUM_INVENTORY_SOURCE_CORE_PATH_NOT_ABSOLUTE")
    if inventory_core_path.resolve() != catalog_core_path.resolve():
        fail("UENUM_INVENTORY_SOURCE_CORE_PATH_MISMATCH")
    if validation_summary.get("registry_header_and_item_verified") != len(rows):
        fail("UENUM_INVENTORY_REGISTRY_RECIPROCITY_COUNT_MISMATCH")
    if validation_summary.get("core_read_failures") != 0:
        fail("UENUM_INVENTORY_CORE_READ_FAILURES_NOT_ZERO")
    item_stride = validation_summary.get("fuobject_item_stride")
    item_pointer_offset = validation_summary.get("fuobject_item_pointer_offset")
    chunk_size = validation_summary.get("registry_chunk_size")
    if not valid_fuobject_layout(item_stride, item_pointer_offset, chunk_size):
        fail("UENUM_INVENTORY_FUOBJECT_LAYOUT_INVALID")
    if any(
        row.get("item_stride") != item_stride
        or row.get("item_pointer_offset") != item_pointer_offset
        or row.get("registry_chunk_size") != chunk_size
        for row in rows
    ):
        fail("UENUM_INVENTORY_FUOBJECT_LAYOUT_ROW_MISMATCH")
    if identity.get("content_build_version") != build_version:
        fail("UENUM_INVENTORY_BUILD_VERSION_MISMATCH")
    if identity.get("profile_id") != profile.get("profile_id"):
        fail("UENUM_INVENTORY_PROFILE_ID_MISMATCH")
    expected_text_base = build_detector.parse_integer(
        profile.get("binary_identity", {}).get("preferred_text_base"),
        "profile preferred_text_base",
    )
    if (
        identity.get("preferred_text_base") != expected_text_base
        or catalog_identity.get("preferred_text_base") != expected_text_base
    ):
        fail("UENUM_INVENTORY_PREFERRED_TEXT_BASE_MISMATCH")
    if identity.get("executable_uuid") != catalog_identity.get("executable_uuid"):
        fail("UENUM_INVENTORY_EXECUTABLE_UUID_MISMATCH")
    if identity.get("runtime_slide") != catalog_identity.get("runtime_slide"):
        fail("UENUM_INVENTORY_RUNTIME_SLIDE_MISMATCH")
    expected_registry_path = (
        PROJECT_ROOT / str(profile.get("registry_dataset", {}).get("path", ""))
    ).resolve()
    for source_registry in (registry, catalog_registry):
        observed_path = Path(str(source_registry.get("path", ""))).expanduser()
        if not observed_path.is_absolute():
            observed_path = PROJECT_ROOT / observed_path
        if observed_path.resolve() != expected_registry_path:
            fail("UENUM_INVENTORY_REGISTRY_PATH_MISMATCH")
    if (
        registry.get("sha256") != catalog_registry.get("sha256")
        or registry.get("bytes") != catalog_registry.get("bytes")
    ):
        fail("UENUM_INVENTORY_REGISTRY_IDENTITY_MISMATCH")
    advertised = manifest.get("record_counts") or {}
    if advertised.get("uenum") != len(rows) or advertised.get("entries") != pair_entries:
        fail("UENUM_INVENTORY_MANIFEST_COUNTS_MISMATCH")
    observed_summary = {
        "class_counts": dict(sorted(class_counts.items())),
        "cpp_type_status_counts": dict(sorted(cpp_status_counts.items())),
        "pair_array_status_counts": dict(sorted(pair_status_counts.items())),
    }
    manifest_summary = manifest.get("validation_summary") or {}
    for key, observed in observed_summary.items():
        if manifest_summary.get(key) != observed:
            fail(f"UENUM_INVENTORY_SUMMARY_MISMATCH_{key}")
    summary = {
        "path": str(path),
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
        "schema": UENUM_SCHEMA,
        "profile_id": identity.get("profile_id"),
        "content_build_version": identity.get("content_build_version"),
        "source_core": inventory_core,
        "registry_sha256": registry.get("sha256"),
        "records": len(rows),
        "entries": pair_entries,
        "unique_names_casefold": len(names),
        "duplicate_enum_name_rows": len(rows) - len(names),
        "unique_registry_indices": len(indices),
        "unique_object_addresses": len(object_addresses),
        "cpp_type_status_counts": observed_summary["cpp_type_status_counts"],
        "pair_array_status_counts": observed_summary["pair_array_status_counts"],
        "pair_array_invalid_rows": [],
    }
    return manifest, rows, summary



def make_u5_field_evidence(field: dict[str, Any]) -> dict[str, Any]:
    nested = field.get("u5_source_evidence")
    if isinstance(nested, dict) and nested:
        return nested
    keys = (
        "discovery_kind",
        "source_category",
        "source_references",
        "parent_field_ref",
        "nested_slot_offset",
        "owner",
        "next",
        "next_target_status",
        "field_flags_0x28_raw",
        "candidate_pointer_values",
        "candidate_pointer_targets",
        "raw_field_header_hex",
        "raw_extension_0x30_to_0x8F_hex",
        "extension_read_status",
        "extension_read_window_bytes",
        "extension_extent_note",
        "nested_validation",
    )
    return {key: field.get(key) for key in keys}


def add_field_evidence_to_rendered_records(
    type_record: dict[str, Any],
    source_fields: list[dict[str, Any]],
    fields_by_address: dict[str, dict[str, Any]],
    parameter_fields_by_address: dict[str, dict[str, Any]],
) -> None:
    source_by_address = {
        normalize_address(field.get("address")): field
        for field in source_fields
    }
    for field_record in type_record.get("fields", []):
        address = normalize_address(field_record.get("address"))
        source = source_by_address.get(address)
        if source:
            field_record["u5_source_evidence"] = make_u5_field_evidence(source)
    for function in type_record.get("functions", []):
        for parameter in function.get("parameters", []):
            address = normalize_address(parameter.get("field_address"))
            source = parameter_fields_by_address.get(address or "")
            if source:
                parameter["u5_source_evidence"] = make_u5_field_evidence(source)
    for field_record in type_record.get("fields", []):
        for nested_record in field_record.get("nested_fields", []):
            target_address = normalize_address(nested_record.get("address") or nested_record.get("nested_field_ref"))
            source = fields_by_address.get(target_address or "")
            if source:
                nested_record["u5_source_evidence"] = make_u5_field_evidence(source)


def known_synthetic_exception(
    type_row: dict[str, Any],
    fields: list[dict[str, Any]],
    build_version: str,
) -> tuple[str | None, int]:
    exception = stage5.config.KNOWN_SYNTHETIC_OWNER_EXCEPTIONS.get(str(type_row.get("name") or ""))
    if not exception:
        return None, 0
    if build_version not in exception.get("profiles", []):
        return None, 0
    if exception.get("category") != type_row.get("source_category"):
        return None, 0
    if len(fields) != exception.get("expected_field_count"):
        return None, 0
    if type_row.get("properties_size_candidate") != exception.get("expected_properties_size_candidate"):
        return None, 0
    return exception.get("reason"), len(fields)


def enrich_function_model(
    source_type_rows: dict[str, dict[str, Any]],
    fields_by_owner: dict[str, list[dict[str, Any]]],
    reflected_types: dict[str, dict[str, Any]],
) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    functions = [
        make_function_record(row)
        for row in source_type_rows.values()
        if row.get("source_category") == "UFUNCTION"
    ]
    canonical, aliases = detect_function_aliases(functions, source_type_rows)
    functions_by_owner: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    detached = []
    for function in canonical:
        function["canonical_callable_group"] = function_group(function)
        owner_ref = normalize_address(function.get("owner_ref"))
        if (
            owner_ref in reflected_types
            and reflected_types[owner_ref].get("source_category") in {"UCLASS", "USCRIPTSTRUCT"}
        ):
            functions_by_owner[owner_ref].append(function)
        else:
            detached.append(function)
    for owner in functions_by_owner:
        functions_by_owner[owner].sort(
            key=lambda item: (str(item.get("name") or "").casefold(), str(item.get("address") or ""))
        )
    detached.sort(key=lambda item: (str(item.get("name") or "").casefold(), str(item.get("address") or "")))
    aliases.sort(key=lambda item: (str(item.get("name") or "").casefold(), str(item.get("address") or "")))
    summary = {
        "reflected_ufunction_objects": len(functions),
        "canonical_callable_objects": len(canonical),
        "lua_override_alias_candidates": len(aliases),
        "detached_canonical_callables": len(detached),
        "canonical_outer_class_counts": dict(sorted(collections.Counter(
            str(item.get("owner_object_class") or "UNKNOWN") for item in canonical
        ).items())),
        "canonical_callable_group_counts": dict(sorted(collections.Counter(
            str(item.get("canonical_callable_group") or "UNKNOWN") for item in canonical
        ).items())),
        "render_scope_counts": {
            "TYPE_MEMBER_UCLASS_OR_USCRIPTSTRUCT": sum(len(values) for values in functions_by_owner.values()),
            "DETACHED_OUTER": len(detached),
        },
        "alias_status": "EXACT_NAME_AND_CHILDPROPERTIES_ADDRESS_SEQUENCE_ONLY",
        "function_flags_status": UNKNOWN_FUNCTION_STATUS,
        "parameter_roles_status": "NOT_DECODED_FROM_RAW_PROPERTY_FLAGS",
        "function_abi_status": "NOT_RECONSTRUCTED",
        "d8_pointer_member_semantics": "NOT_CAPTURED_IN_U5_CATALOG",
    }
    return dict(functions_by_owner), detached, aliases, summary


def attach_function_record_evidence(
    record: dict[str, Any],
    function: dict[str, Any],
    fields_by_owner: dict[str, list[dict[str, Any]]],
) -> None:
    source_fields = fields_by_owner.get(function.get("parameter_source_ref") or function.get("address"), [])
    for parameter, source in zip(record.get("parameters", []), source_fields):
        parameter["field_address"] = source.get("address")
        parameter["u5_source_evidence"] = make_u5_field_evidence(source)
    record["u5_function_evidence"] = function.get("u5_source_evidence")


def render_type_block(
    type_row: dict[str, Any],
    all_fields_for_type: list[dict[str, Any]],
    functions: list[dict[str, Any]],
    fields_by_owner: dict[str, list[dict[str, Any]]],
    types: dict[str, dict[str, Any]],
    root_addresses: set[str],
    build_version: str,
    full_export: bool,
    fields_by_address: dict[str, dict[str, Any]],
) -> tuple[list[str], dict[str, Any]]:
    exception_note, excluded_count = known_synthetic_exception(type_row, all_fields_for_type, build_version)
    fields_for_render = [] if exception_note else all_fields_for_type
    lines, record = stage5.render_type(
        type_row,
        fields_for_render,
        functions,
        fields_by_owner,
        types,
        {"build_version": build_version},
        type_row.get("address") in root_addresses,
        full_export=full_export,
        excluded_member_note=exception_note,
        excluded_field_count=excluded_count,
    )
    lines = [
        line.replace("CP37", "the U5 Reflection Catalog")
        for line in lines
    ]
    add_field_evidence_to_rendered_records(
        record, fields_for_render, fields_by_address, fields_by_address
    )
    function_models = {
        normalize_address(function.get("address")): function
        for function in functions
    }
    for function_record in record.get("functions", []):
        function_address = normalize_address(function_record.get("address"))
        function_model = function_models.get(function_address)
        if function_model is None:
            continue
        parameter_models = fields_by_owner.get(
            function_model.get("parameter_source_ref") or function_address, []
        )
        for parameter, field_model in zip(
            function_record.get("parameters", []), parameter_models
        ):
            parameter["field_address"] = field_model.get("address")
            parameter["u5_source_evidence"] = field_model.get("u5_source_evidence")
    record["u5_source_evidence"] = type_row.get("u5_source_evidence")
    record["known_synthetic_exception"] = (
        {
            "status": "PROFILE_SCOPED_EXCEPTION",
            "reason": exception_note,
            "excluded_field_count": excluded_count,
        }
        if exception_note else None
    )
    return lines, record


def audit_cpp_identifier_collisions(
    type_records: list[dict[str, Any]],
    enum_records: list[dict[str, Any]],
) -> dict[str, Any]:
    type_groups: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    field_groups: dict[tuple[str, str], list[dict[str, Any]]] = collections.defaultdict(list)
    function_groups: dict[tuple[str, str], list[dict[str, Any]]] = collections.defaultdict(list)
    enum_groups: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)

    for type_row in type_records:
        identifier = type_row.get("cpp_name_candidate") or stage5.cpp_ident(
            type_row.get("name"), "UNKNOWN_TYPE"
        )
        type_groups[identifier].append({
            "name": type_row.get("name"),
            "address": type_row.get("address"),
            "source_category": type_row.get("source_category"),
        })
        owner = normalize_address(type_row.get("address")) or ""
        for field in type_row.get("fields", []):
            field_identifier = field.get("cpp_name_candidate") or stage5.cpp_ident(
                field.get("name"), "UNKNOWN_FIELD"
            )
            field_groups[(owner, field_identifier)].append({
                "name": field.get("name"),
                "address": field.get("address"),
            })
        for function in type_row.get("functions", []):
            function_identifier = stage5.cpp_ident(
                function.get("name"), "UNKNOWN_FUNCTION"
            )
            function_groups[(owner, function_identifier)].append({
                "name": function.get("name"),
                "address": function.get("address"),
            })
    for enum in enum_records:
        identifier = stage5.cpp_ident(enum.get("name"), "UNKNOWN_ENUM")
        enum_groups[identifier].append({
            "name": enum.get("name"),
            "address": enum.get("address"),
        })

    type_collisions = [
        {"cpp_identifier": identifier, "objects": values}
        for identifier, values in sorted(type_groups.items())
        if len(values) > 1
    ]
    field_collisions = [
        {"owner_address": owner, "cpp_identifier": identifier, "fields": values}
        for (owner, identifier), values in sorted(field_groups.items())
        if len(values) > 1
    ]
    function_collisions = [
        {"owner_address": owner, "cpp_identifier": identifier, "functions": values}
        for (owner, identifier), values in sorted(function_groups.items())
        if len(values) > 1
    ]
    enum_collisions = [
        {"cpp_identifier": identifier, "enums": values}
        for identifier, values in sorted(enum_groups.items())
        if len(values) > 1
    ]
    return {
        "type_identifier_collision_groups": type_collisions,
        "field_identifier_collision_groups": field_collisions,
        "function_identifier_collision_groups": function_collisions,
        "enum_identifier_collision_groups": enum_collisions,
        "type_identifier_collision_count": len(type_collisions),
        "field_identifier_collision_count": len(field_collisions),
        "function_identifier_collision_count": len(function_collisions),
        "enum_identifier_collision_count": len(enum_collisions),
        "status": (
            "COLLISIONS_PRESENT_REQUIRES_NAMESPACE_OR_SUFFIX_POLICY"
            if any((type_collisions, field_collisions, function_collisions, enum_collisions))
            else "NO_COLLISIONS_IN_EXPORTED_SCOPE"
        ),
    }


def build_function_records(
    owners: list[dict[str, Any]],
    functions_by_owner: dict[str, list[dict[str, Any]]],
    fields_by_owner: dict[str, list[dict[str, Any]]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    records = []
    for owner in owners:
        for function in functions_by_owner.get(owner.get("address"), []):
            record = attach_function_parameters(function, fields_by_owner)
            attach_function_record_evidence(record, function, fields_by_owner)
            records.append(record)
    summary = {
        "rendered_function_records": len(records),
        "parameter_record_count": sum(len(item.get("parameters", [])) for item in records),
    }
    return records, summary


def write_json_output(path: Path, payload: dict[str, Any], compressed: bool) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    if compressed:
        with path.open("xb") as raw_file:
            with gzip.GzipFile(
                fileobj=raw_file,
                mode="wb",
                compresslevel=1,
                mtime=0,
                filename="",
            ) as handle:
                handle.write((json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8"))
    else:
        path.write_text(
            json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    return path.stat().st_size


def write_text_output(path: Path, text: str, compressed: bool) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = text.encode("utf-8")
    if compressed:
        with path.open("xb") as raw_file:
            with gzip.GzipFile(
                fileobj=raw_file,
                mode="wb",
                compresslevel=1,
                mtime=0,
                filename="",
            ) as handle:
                handle.write(raw)
    else:
        path.write_bytes(raw)
    return path.stat().st_size


def read_json_output(path: Path) -> dict[str, Any]:
    if path.suffix == ".gz":
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            value = json.load(handle)
    else:
        with path.open("r", encoding="utf-8") as handle:
            value = json.load(handle)
    if not isinstance(value, dict):
        fail("SDK_JSON_READBACK_NOT_OBJECT")
    return value


def validate_output_readback(
    path: Path,
    expected_build: str,
    expected_mode: str,
    expected_profile_id: str,
    expected_catalog_sha256: str,
    expected_enum_sha256: str,
    valid_catalog_type_addresses: set[str],
    valid_catalog_field_addresses: set[str],
) -> dict[str, Any]:
    payload = read_json_output(path)
    if payload.get("schema") != SDK_SCHEMA:
        fail("SDK_JSON_SCHEMA_READBACK_MISMATCH")
    if payload.get("target_build") != expected_build:
        fail("SDK_JSON_BUILD_READBACK_MISMATCH")
    if payload.get("profile_id") != expected_profile_id:
        fail("SDK_JSON_PROFILE_READBACK_MISMATCH")
    if payload.get("export_mode") != expected_mode:
        fail("SDK_JSON_MODE_READBACK_MISMATCH")
    input_identity = payload.get("input_identity") or {}
    catalog_identity = input_identity.get("reflection_catalog") or {}
    enum_identity = input_identity.get("uenum_inventory") or {}
    registry_identity = input_identity.get("registry") or {}
    if catalog_identity.get("sha256") != expected_catalog_sha256:
        fail("SDK_JSON_REFLECTION_CATALOG_IDENTITY_READBACK_MISMATCH")
    if enum_identity.get("sha256") != expected_enum_sha256:
        fail("SDK_JSON_UENUM_INVENTORY_IDENTITY_READBACK_MISMATCH")
    catalog_core = catalog_identity.get("source_core") or {}
    enum_core = enum_identity.get("source_core") or {}
    try:
        catalog_core_path = Path(str(catalog_core.get("path") or "")).expanduser().resolve()
        enum_core_path = Path(str(enum_core.get("resolved_path") or enum_core.get("path") or "")).expanduser().resolve()
    except (OSError, RuntimeError):
        fail("SDK_JSON_SOURCE_CORE_PATH_READBACK_INVALID")
    if (
        catalog_core.get("read_only") is not True
        or enum_core.get("read_only") is not True
        or catalog_core_path != enum_core_path
        or catalog_core.get("bytes") != enum_core.get("bytes")
        or catalog_core.get("mtime_ns") != enum_core.get("mtime_ns")
    ):
        fail("SDK_JSON_SOURCE_CORE_IDENTITY_READBACK_MISMATCH")
    if (
        catalog_identity.get("registry_sha256") != registry_identity.get("sha256")
        or enum_identity.get("registry_sha256") != registry_identity.get("sha256")
    ):
        fail("SDK_JSON_REGISTRY_IDENTITY_READBACK_MISMATCH")
    types = payload.get("types", [])
    type_addresses = [item.get("address") for item in types]
    if len(type_addresses) != len(set(type_addresses)):
        fail("SDK_JSON_DUPLICATE_TYPE_ADDRESS")
    type_address_set = {
        normalize_address(address)
        for address in type_addresses
        if normalize_address(address)
    }
    if not type_address_set.issubset(valid_catalog_type_addresses):
        fail("SDK_JSON_TYPE_OUTSIDE_U5_CATALOG")
    field_memberships: set[tuple[str, str]] = set()
    field_addresses: set[str] = set()
    field_occurrences = 0
    nested_occurrences = 0
    parameter_occurrences = 0

    def validate_nested_records(parent_address: str, nested_records: list[dict[str, Any]]) -> None:
        nonlocal nested_occurrences
        for nested in nested_records:
            nested_address = normalize_address(
                nested.get("nested_field_ref") or nested.get("address")
            )
            if not nested_address or nested_address not in valid_catalog_field_addresses:
                fail(f"SDK_JSON_NESTED_FIELD_OUTSIDE_U5_CATALOG={nested_address!r}")
            if nested.get("owner_tag") != 0 or nested.get("owner_parent_match") is not True:
                fail(f"SDK_JSON_NESTED_FIELD_OWNER_GATE_MISMATCH={nested_address}")
            if nested.get("u5_validation_status") not in {
                "OWNER_TAG0_PARENT_AND_NAME_VALIDATED",
                "OWNER_VALID_NAME_RULE_MISMATCH",
            }:
                fail(f"SDK_JSON_NESTED_FIELD_VALIDATION_STATUS_UNKNOWN={nested_address}")
            nested_evidence = nested.get("u5_source_evidence") or {}
            nested_parent = normalize_address(nested_evidence.get("parent_field_ref"))
            nested_sources = {
                normalize_address(source.get("address"))
                for source in nested_evidence.get("source_references", [])
                if isinstance(source, dict) and source.get("kind") == "PARENT_FFIELD"
            }
            if nested_parent != parent_address or parent_address not in nested_sources:
                fail(f"SDK_JSON_NESTED_FIELD_PARENT_SOURCE_EVIDENCE_MISMATCH={parent_address}:{nested_address}")
            nested_occurrences += 1
            children = nested.get("nested_children", [])
            if children:
                validate_nested_records(nested_address, children)

    for type_row in types:
        owner_address = normalize_address(type_row.get("address"))
        for field in type_row.get("fields", []):
            field_address = normalize_address(field.get("address"))
            if not field_address or field_address not in valid_catalog_field_addresses:
                fail(f"SDK_JSON_FIELD_OUTSIDE_U5_CATALOG={field_address!r}")
            if normalize_address(field.get("owner_type_ref")) != owner_address:
                fail(f"SDK_JSON_FIELD_OWNER_MISMATCH={owner_address}:{field_address}")
            membership = (owner_address or "", field_address)
            if membership in field_memberships:
                fail(f"SDK_JSON_DUPLICATE_FIELD_MEMBERSHIP={membership!r}")
            field_memberships.add(membership)
            field_addresses.add(field_address)
            field_occurrences += 1
            evidence = field.get("u5_source_evidence") or {}
            source_refs = evidence.get("source_references") or []
            source_addresses = {
                normalize_address(source.get("address"))
                for source in source_refs
                if isinstance(source, dict)
            }
            if owner_address not in source_addresses:
                fail(f"SDK_JSON_FIELD_SOURCE_REFERENCE_MISSING={owner_address}:{field_address}")
            validate_nested_records(field_address, field.get("nested_fields", []))
    enum_names = [str(item.get("name") or "").casefold() for item in payload.get("enums", [])]
    if len(enum_names) != len(set(enum_names)):
        fail("SDK_JSON_DUPLICATE_ENUM_NAME_CASEFOLD")
    if any(not isinstance(item.get("entries"), list) for item in payload.get("enums", [])):
        fail("SDK_JSON_ENUM_ENTRIES_MISSING")
    raw_enum_rows = payload.get("enum_inventory_rows", [])
    if not isinstance(raw_enum_rows, list) or len(raw_enum_rows) != payload.get("uenum_inventory_record_count"):
        fail("SDK_JSON_RAW_UENUM_INVENTORY_COUNT_MISMATCH")
    enum_registry_indices = set()
    enum_object_addresses = set()
    raw_enum_entry_count = 0
    enum_row_names = set()
    for enum_row in raw_enum_rows:
        enum_name = enum_row.get("enum")
        enum_index = enum_row.get("registry_index")
        enum_address = normalize_address(enum_row.get("object_va"))
        if not isinstance(enum_name, str) or not enum_name:
            fail("SDK_JSON_RAW_UENUM_NAME_INVALID")
        object_fname_hex = enum_row.get("enum_fname_raw_entry_hex")
        if enum_row.get("enum_fname_decode_status") != "OK" or not isinstance(object_fname_hex, str):
            fail(f"SDK_JSON_RAW_UENUM_OBJECT_FNAME_MISSING={enum_name}")
        object_fname = uenum_inventory.decode_raw_fname_entry(object_fname_hex)
        if object_fname.get("status") != "OK" or object_fname.get("value") != enum_name:
            fail(f"SDK_JSON_RAW_UENUM_OBJECT_FNAME_MISMATCH={enum_name}")
        expected_object_display = expected_fname_display_name_candidate(
            enum_name, enum_row.get("fname_number_raw", -1)
        )
        if enum_row.get("enum_display_name_candidate") != expected_object_display:
            fail(f"SDK_JSON_RAW_UENUM_OBJECT_FNAME_DISPLAY_MISMATCH={enum_name}")
        if not isinstance(enum_index, int) or enum_index in enum_registry_indices:
            fail(f"SDK_JSON_RAW_UENUM_REGISTRY_INDEX_DUPLICATE={enum_index!r}")
        if not enum_address or enum_address in enum_object_addresses:
            fail(f"SDK_JSON_RAW_UENUM_OBJECT_ADDRESS_DUPLICATE={enum_address!r}")
        if enum_row.get("registry_item_verification") != "VERIFIED":
            fail(f"SDK_JSON_RAW_UENUM_REGISTRY_RECIPROCITY_MISSING={enum_name}")
        if not uenum_inventory.enum_tail_matches_record(enum_row):
            fail(f"SDK_JSON_RAW_UENUM_TAIL_FIELD_MISMATCH={enum_name}")
        if not isinstance(enum_row.get("registry_object_header_raw_hex"), str) or len(enum_row["registry_object_header_raw_hex"]) != 80:
            fail(f"SDK_JSON_RAW_UENUM_OBJECT_HEADER_MISSING={enum_name}")
        if not isinstance(enum_row.get("fuobject_item_raw_hex"), str):
            fail(f"SDK_JSON_RAW_UENUM_FUOBJECTITEM_MISSING={enum_name}")
        enum_registry_indices.add(enum_index)
        enum_object_addresses.add(enum_address)
        enum_row_names.add(enum_name.casefold())
        entries = enum_row.get("entries")
        if not isinstance(entries, list):
            fail(f"SDK_JSON_RAW_UENUM_ENTRIES_MISSING={enum_name}")
        pair_status = enum_row.get("pair_array_status")
        if pair_status == "ALL_PAIR_NAMES_VALID":
            if len(entries) != enum_row.get("names_array_num"):
                fail(f"SDK_JSON_RAW_UENUM_ENTRY_COUNT_MISMATCH={enum_name}")
            for entry_index, entry in enumerate(entries):
                raw_hex = entry.get("raw_pair_bytes_hex")
                if entry.get("index") != entry_index or not isinstance(raw_hex, str) or len(raw_hex) != 32:
                    fail(f"SDK_JSON_RAW_UENUM_ENTRY_RAW_MISSING={enum_name}:{entry_index}")
                raw_pair = bytes.fromhex(raw_hex)
                entry_id = entry.get("entry_id")
                number = entry.get("fname_number_raw")
                value = entry.get("value_signed")
                if (
                    not isinstance(entry_id, int)
                    or not isinstance(number, int)
                    or not isinstance(value, int)
                    or int.from_bytes(raw_pair[:4], "little") != entry_id
                    or int.from_bytes(raw_pair[4:8], "little") != number
                    or int.from_bytes(raw_pair[8:16], "little", signed=True) != value
                ):
                    fail(f"SDK_JSON_RAW_UENUM_ENTRY_DECODE_MISMATCH={enum_name}:{entry_index}")
            raw_enum_entry_count += len(entries)
        elif pair_status == "EMPTY_ARRAY":
            if enum_row.get("names_array_num") != 0 or entries:
                fail(f"SDK_JSON_RAW_UENUM_EMPTY_ARRAY_INVALID={enum_name}")
        else:
            fail(f"SDK_JSON_RAW_UENUM_PAIR_STATUS_INVALID={enum_name}:{pair_status}")
    rendered_enum_addresses = {
        normalize_address(item.get("address"))
        for item in payload.get("enums", [])
    }
    if not rendered_enum_addresses.issubset(enum_object_addresses):
        fail("SDK_JSON_RENDERED_ENUM_NOT_IN_RAW_INVENTORY")
    enum_inventory_summary = enum_identity
    observed_enum_counts = {
        "records": len(raw_enum_rows),
        "entries": raw_enum_entry_count,
        "unique_names_casefold": len(enum_row_names),
        "duplicate_enum_name_rows": len(raw_enum_rows) - len(enum_row_names),
        "unique_registry_indices": len(enum_registry_indices),
        "unique_object_addresses": len(enum_object_addresses),
    }
    for key, observed in observed_enum_counts.items():
        if enum_inventory_summary.get(key) != observed:
            fail(f"SDK_JSON_RAW_UENUM_SUMMARY_MISMATCH_{key}")
    detached_functions = payload.get("detached_functions", [])
    all_function_records = [
        function
        for type_row in types
        for function in type_row.get("functions", [])
    ] + detached_functions + payload.get("function_aliases", [])
    function_addresses = {
        normalize_address(function.get("address"))
        for function in all_function_records
        if normalize_address(function.get("address"))
    }
    allowed_type_relation_sources = type_address_set | function_addresses
    for relation in payload.get("inheritance_relations", []):
        source = normalize_address(relation.get("source_type_ref"))
        if source not in allowed_type_relation_sources:
            fail(f"SDK_JSON_TYPE_RELATION_SOURCE_OUTSIDE_SELECTED_SET={source}")
    for relation in payload.get("nested_field_relationships", []):
        source = normalize_address(relation.get("source_field_ref"))
        target = normalize_address(relation.get("target_field_ref"))
        if not source or source not in valid_catalog_field_addresses:
            fail(f"SDK_JSON_FIELD_RELATION_SOURCE_OUTSIDE_U5_CATALOG={source}")
        if relation.get("target_materialized") and target not in valid_catalog_field_addresses:
            fail(f"SDK_JSON_FIELD_RELATION_TARGET_OUTSIDE_U5_CATALOG={target}")
    pointer_candidate_rows = payload.get("u5_pointer_candidate_records", [])
    for candidate in pointer_candidate_rows:
        source = normalize_address(candidate.get("source_field_ref"))
        target = normalize_address(candidate.get("target_address"))
        if not source or source not in valid_catalog_field_addresses:
            fail(f"SDK_JSON_POINTER_CANDIDATE_SOURCE_OUTSIDE_U5_CATALOG={source}")
        if candidate.get("target_in_exported_field_set") and target not in valid_catalog_field_addresses:
            fail(f"SDK_JSON_POINTER_CANDIDATE_TARGET_OUTSIDE_U5_CATALOG={target}")
    relationship_summary = payload.get("u5_relationship_readback") or {}
    if (
        relationship_summary.get("type_relation_records") != len(payload.get("inheritance_relations", []))
        or relationship_summary.get("field_relation_records") != len(payload.get("nested_field_relationships", []))
        or relationship_summary.get("pointer_candidate_records") != len(pointer_candidate_rows)
    ):
        fail("SDK_JSON_RELATIONSHIP_READBACK_COUNT_MISMATCH")
    expected_identifier_audit = audit_cpp_identifier_collisions(
        types, payload.get("enums", [])
    )
    if payload.get("cpp_identifier_audit") != expected_identifier_audit:
        fail("SDK_JSON_CPP_IDENTIFIER_AUDIT_MISMATCH")
    for function in all_function_records:
        function_address = normalize_address(function.get("address"))
        for parameter in function.get("parameters", []):
            parameter_address = normalize_address(parameter.get("field_address"))
            if not parameter_address or parameter_address not in valid_catalog_field_addresses:
                fail(f"SDK_JSON_FUNCTION_PARAMETER_OUTSIDE_U5_CATALOG={parameter_address!r}")
            evidence = parameter.get("u5_source_evidence")
            if not evidence:
                fail(f"SDK_JSON_FUNCTION_PARAMETER_SOURCE_EVIDENCE_MISSING={parameter_address}")
            source_addresses = {
                normalize_address(source.get("address"))
                for source in evidence.get("source_references", [])
                if isinstance(source, dict) and source.get("kind") == "UOBJECT_CHILDPROPERTIES_SOURCE"
            }
            if function_address not in source_addresses:
                fail(f"SDK_JSON_FUNCTION_PARAMETER_SOURCE_OWNER_MISMATCH={function_address}:{parameter_address}")
            parameter_occurrences += 1
    if payload.get("selected_type_count") != len(types):
        fail("SDK_JSON_TYPE_POPULATION_SUMMARY_MISMATCH")
    if payload.get("field_count") != field_occurrences:
        fail("SDK_JSON_FIELD_POPULATION_SUMMARY_MISMATCH")
    if payload.get("uenum_inventory_record_count") != len(raw_enum_rows):
        fail("SDK_JSON_UENUM_POPULATION_SUMMARY_MISMATCH")
    if payload.get("unresolved_type_dependency_count") != len(payload.get("unresolved_type_dependencies", [])):
        fail("SDK_JSON_UNRESOLVED_DEPENDENCY_SUMMARY_MISMATCH")
    if payload.get("selected_enum_count") != len(payload.get("enums", [])):
        fail("SDK_JSON_ENUM_POPULATION_SUMMARY_MISMATCH")
    function_summary = payload.get("function_export_summary") or {}
    if (
        function_summary.get("rendered_member_functions")
        != sum(len(item.get("functions", [])) for item in types)
        or function_summary.get("rendered_detached_functions") != len(detached_functions)
        or function_summary.get("rendered_alias_records") != len(payload.get("function_aliases", []))
    ):
        fail("SDK_JSON_FUNCTION_POPULATION_SUMMARY_MISMATCH")
    parameter_summary = payload.get("function_parameter_summary") or {}
    if parameter_summary.get("parameter_record_count") != parameter_occurrences:
        fail("SDK_JSON_FUNCTION_PARAMETER_SUMMARY_MISMATCH")
    return {
        "types": len(types),
        "fields": field_occurrences,
        "unique_field_addresses": len(field_addresses),
        "shared_field_membership_occurrences": field_occurrences - len(field_addresses),
        "nested_field_memberships": nested_occurrences,
        "function_parameter_memberships": parameter_occurrences,
        "enums": len(enum_names),
        "raw_enum_objects": len(raw_enum_rows),
        "raw_enum_entries": raw_enum_entry_count,
        "raw_enum_unique_names_casefold": len(enum_row_names),
        "raw_enum_duplicate_name_rows": len(raw_enum_rows) - len(enum_row_names),
        "functions": sum(len(item.get("functions", [])) for item in types)
            + len(detached_functions),
        "aliases": len(payload.get("function_aliases", [])),
        "unresolved_dependencies": len(payload.get("unresolved_type_dependencies", [])),
        "type_relationships": len(payload.get("inheritance_relations", [])),
        "field_relationships": len(payload.get("nested_field_relationships", [])),
        "pointer_candidates": len(pointer_candidate_rows),
        "cpp_identifier_collisions": expected_identifier_audit,
    }


def collect_selected_source_field_addresses(
    selected_type_addresses: set[str],
    functions_by_owner: dict[str, list[dict[str, Any]]],
    detached_functions: list[dict[str, Any]],
    function_aliases: list[dict[str, Any]],
    source_types: dict[str, dict[str, Any]],
    field_relations: list[dict[str, Any]],
    full_export: bool,
) -> set[str]:
    selected_fields: set[str] = set()

    def add_child_fields(type_address: str) -> None:
        source_type = source_types.get(normalize_address(type_address) or "")
        if source_type is None:
            return
        child = source_type.get("child_properties") or {}
        for address in child.get("field_addresses", []):
            normalized = normalize_address(address)
            if normalized:
                selected_fields.add(normalized)

    for address in selected_type_addresses:
        add_child_fields(address)

    selected_functions = [
        function
        for owner in selected_type_addresses
        for function in functions_by_owner.get(owner, [])
    ]
    if full_export:
        selected_functions.extend(detached_functions)
    selected_functions.extend(
        function for function in function_aliases
        if full_export or normalize_address(function.get("owner_ref")) in selected_type_addresses
    )
    for function in selected_functions:
        function_address = normalize_address(function.get("address"))
        if function_address:
            add_child_fields(function_address)

    nested_by_parent: dict[str, list[str]] = collections.defaultdict(list)
    for relation in field_relations:
        source = normalize_address(relation.get("source_field_ref"))
        target = normalize_address(relation.get("target_field_ref"))
        if source and target and relation.get("target_materialized"):
            nested_by_parent[source].append(target)
    pending = list(selected_fields)
    while pending:
        source = pending.pop()
        for target in nested_by_parent.get(source, []):
            if target not in selected_fields:
                selected_fields.add(target)
                pending.append(target)
    return selected_fields


def export_sdk(
    build_version: str,
    catalog_path: Path,
    enum_path: Path,
    full_export: bool,
    limit_classes: int,
    limit_structs: int,
    max_fields: int,
    class_names: list[str] | None,
    struct_names: list[str] | None,
    output_dir: Path,
) -> list[str]:
    started = time.perf_counter()
    profiles = build_detector.load_profiles(PROFILES_DIR)
    profile = next(
        (item for item in profiles if item.get("content_build_version") == build_version),
        None,
    )
    if profile is None:
        fail(f"BUILD_PROFILE_NOT_FOUND={build_version}")
    manifest, source_types, source_fields, type_relations, field_relations, pointer_candidates, catalog_summary = validate_catalog(
        catalog_path, build_version, profile
    )
    enum_manifest, enum_rows, enum_summary = validate_enum_inventory(
        enum_path, build_version, manifest, profile
    )
    stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S_%f")
    mode = "FULL" if full_export else "PREVIEW"
    suffix = "Full" if full_export else "Preview"
    header_path = output_dir / f"SilverPalace_SDK_U6_{suffix}_{build_version}_{stamp}.hpp"
    json_path = output_dir / (
        f"SilverPalace_SDK_U6_{suffix}_{build_version}_{stamp}.json.gz"
        if full_export else f"SilverPalace_SDK_U6_{suffix}_{build_version}_{stamp}.json"
    )
    report_path = output_dir / f"SilverPalace_SDK_U6_{suffix}_{build_version}_{stamp}.txt"
    for path in (header_path, json_path, report_path):
        if path.exists():
            fail(f"REFUSING_TO_OVERWRITE={path}")
    output_dir.mkdir(parents=True, exist_ok=True)

    reflected_types = {
        address: source_type_record(row)
        for address, row in source_types.items()
    }
    for address, type_row in reflected_types.items():
        if not type_row["address"]:
            fail(f"U5_TYPE_ADDRESS_INVALID={address}")
    fields_by_owner, legacy_fields_by_address, nested_by_parent = build_field_models(
        source_fields, reflected_types, field_relations
    )
    fields_by_address = {
        address: build_legacy_field(
            row,
            normalize_address((row.get("source_references") or [{}])[0].get("address")) or "0x0",
            nested_by_parent,
            source_fields,
        )
        for address, row in source_fields.items()
    }
    functions_by_owner, detached_functions, function_aliases, function_summary = enrich_function_model(
        source_types, fields_by_owner, reflected_types
    )

    if full_export:
        class_roots = stage5.choose_all_types(reflected_types, "UCLASS")
        struct_roots = stage5.choose_all_types(reflected_types, "USCRIPTSTRUCT")
    else:
        class_roots = stage5.choose_types(
            reflected_types, fields_by_owner, "UCLASS", limit_classes, max_fields,
            build_version, class_names,
        )
        struct_roots = stage5.choose_types(
            reflected_types, fields_by_owner, "USCRIPTSTRUCT", limit_structs, max_fields,
            build_version, struct_names,
        )
    class_types, class_root_addresses = stage5.add_parent_chain(class_roots, reflected_types)
    struct_types, struct_root_addresses = stage5.add_parent_chain(struct_roots, reflected_types)
    selected_type_map = {row["address"]: row for row in class_types + struct_types}
    dependency_by_address: dict[str, dict[str, Any]] = {}
    unresolved_by_key: dict[tuple[str, str, str, str, str], dict[str, Any]] = {}

    while True:
        selected_addresses = set(selected_type_map)
        selected_function_models = [
            function
            for owner in selected_addresses
            for function in functions_by_owner.get(owner, [])
        ]
        if full_export:
            selected_function_models.extend(detached_functions)
        selected_function_models.extend(
            function
            for function in function_aliases
            if full_export or normalize_address(function.get("owner_ref")) in selected_addresses
        )
        selected_function_addresses = {
            normalize_address(function.get("address"))
            for function in selected_function_models
            if normalize_address(function.get("address"))
        }
        selected_function_source_rows = [
            source_types[address]
            for address in sorted(selected_function_addresses)
            if address in source_types
        ]
        dependency_scan_rows = list(selected_type_map.values()) + selected_function_source_rows
        new_dependencies, unresolved_rows = stage5.collect_referenced_type_rows(
            dependency_scan_rows, fields_by_owner, reflected_types
        )
        unresolved_by_key = {
            (
                str(row.get("owner_type")),
                str(row.get("field_name")),
                str(row.get("target_category")),
                str(row.get("target_name")),
                str(row.get("target_address")),
            ): row
            for row in unresolved_rows
        }
        added = 0
        for dependency in new_dependencies:
            address = normalize_address(dependency.get("address"))
            if address and address not in selected_type_map:
                selected_type_map[address] = dependency
                dependency_by_address[address] = dependency
                added += 1
        if added == 0:
            break

    dependency_rows = sorted(
        dependency_by_address.values(),
        key=lambda row: (
            0 if row.get("source_category") == "UCLASS" else 1,
            str(row.get("name") or "").casefold(),
            str(row.get("address") or ""),
        ),
    )
    unresolved_dependencies = sorted(
        unresolved_by_key.values(),
        key=lambda row: (
            str(row.get("owner_type") or "").casefold(),
            str(row.get("field_name") or "").casefold(),
            str(row.get("target_category") or ""),
            str(row.get("target_name") or "").casefold(),
            str(row.get("target_address") or ""),
        ),
    )
    selected_types = sorted(
        selected_type_map.values(),
        key=lambda row: (
            0 if row.get("source_category") == "UCLASS" else 1,
            str(row.get("name") or "").casefold(),
            str(row.get("address") or ""),
        ),
    )
    selected_addresses = set(selected_type_map)
    selected_function_models = [
        function
        for owner in selected_addresses
        for function in functions_by_owner.get(owner, [])
    ]
    if full_export:
        selected_function_models.extend(detached_functions)
    selected_function_models.extend(
        function
        for function in function_aliases
        if full_export or normalize_address(function.get("owner_ref")) in selected_addresses
    )
    selected_function_addresses = {
        normalize_address(function.get("address"))
        for function in selected_function_models
        if normalize_address(function.get("address"))
    }
    selected_function_source_rows = [
        source_types[address]
        for address in sorted(selected_function_addresses)
        if address in source_types
    ]
    required_enum_names = stage5.collect_required_enum_names(
        selected_types + selected_function_source_rows, fields_by_owner
    )
    selected_enums, missing_enum_names, ambiguous_enum_names = build_enum_rows_from_inventory(
        enum_path,
        full_export,
        required_enum_names,
    )

    selected_source_field_addresses = collect_selected_source_field_addresses(
        selected_addresses,
        functions_by_owner,
        detached_functions,
        function_aliases,
        source_types,
        field_relations,
        full_export,
    )
    relation_source_types = selected_addresses | selected_function_addresses
    type_relations_for_export = [
        row for row in type_relations
        if full_export or normalize_address(row.get("source_type_ref")) in relation_source_types
    ]
    field_relations_for_export = [
        row for row in field_relations
        if full_export or normalize_address(row.get("source_field_ref")) in selected_source_field_addresses
    ]
    pointer_candidates_for_export = [
        row for row in pointer_candidates
        if full_export or normalize_address(row.get("source_field_ref")) in selected_source_field_addresses
    ]

    header_lines = [
        "// SILVER PALACE UNIVERSAL SDK EXPORTER — U6",
        f"// Target build: {build_version}",
        f"// Profile: {profile.get('profile_id')}",
        f"// Mode: {mode}; output is a reconstruction artifact, not a compiler-validated Unreal SDK.",
        "// Unknown member semantics, offsets, UFunction ABI and enum underlying types remain candidates or unknown.",
        "// UEnum declarations below are comment-only candidates; no underlying type is established.",
        "#pragma once",
    ]
    type_records = []
    for type_row in selected_types:
        fields = fields_by_owner.get(type_row["address"], [])
        functions = functions_by_owner.get(type_row["address"], [])
        lines, record = render_type_block(
            type_row,
            fields,
            functions,
            fields_by_owner,
            reflected_types,
            class_root_addresses | struct_root_addresses,
            build_version,
            full_export,
            fields_by_address,
        )
        type_records.append(record)
        header_lines.extend(lines)

    detached_lines, detached_records = stage5.render_detached_functions(
        detached_functions if full_export else [],
        fields_by_owner,
    )
    for function, record in zip(
        (detached_functions if full_export else []), detached_records
    ):
        attach_function_record_evidence(record, function, fields_by_owner)
    header_lines.extend(detached_lines)

    selected_alias_models = [
        alias for alias in function_aliases
        if full_export or normalize_address(alias.get("owner_ref")) in selected_addresses
    ]
    alias_records = []
    for alias in selected_alias_models:
        alias_records.append(attach_function_parameters(alias, fields_by_owner))
        attach_function_record_evidence(alias_records[-1], alias, fields_by_owner)
    if selected_alias_models:
        header_lines.extend([
            "",
            "// LUA OVERRIDE UFUNCTION ALIAS CANDIDATES",
            "// These records are preserved as aliases; no duplicate callable declaration is emitted.",
        ])
        for alias in selected_alias_models:
            header_lines.append(
                "// "
                + stage5.comment_text(
                    f"Lua override alias candidate {alias.get('name')} @ {alias.get('address')} "
                    f"alias_of={alias.get('alias_of')}; validation={alias.get('alias_validation_status')}"
                )
            )

    enum_lines, rendered_enum_records = stage5.render_enums(selected_enums)
    header_lines.extend(enum_lines)
    header_lines = [
        line.replace("CP37", "the U5 Reflection Catalog")
            .replace("ElementSize +0x30=", "Raw i32 candidate +0x30=")
        for line in header_lines
    ]
    identifier_audit = audit_cpp_identifier_collisions(
        type_records, rendered_enum_records
    )
    header_lines.extend([
        "",
        "// C++ IDENTIFIER COLLISION AUDIT",
        f"// Types: {identifier_audit['type_identifier_collision_count']}",
        f"// Fields: {identifier_audit['field_identifier_collision_count']}",
        f"// Functions: {identifier_audit['function_identifier_collision_count']}",
        f"// Enums: {identifier_audit['enum_identifier_collision_count']}",
        "// Collisions are reported, not silently renamed; HPP is a reconstruction artifact.",
    ])
    header_text = "\n".join(header_lines) + "\n"
    json_payload = {
        "schema": SDK_SCHEMA,
        "schema_version": 1,
        "generator": "universal_sdk_exporter.py",
        "generator_version": 1,
        "target_build": build_version,
        "profile_id": profile.get("profile_id"),
        "export_mode": mode,
        "input_identity": {
            "reflection_catalog": catalog_summary,
            "uenum_inventory": enum_summary,
            "registry": manifest.get("source_registry"),
            "source_core": manifest.get("source_core"),
            "build_identity": manifest.get("build_identity"),
        },
        "catalog_record_counts": catalog_summary["record_counts"],
        "uenum_inventory_record_count": len(enum_rows),
        "type_category_counts_total": catalog_summary["category_counts"],
        "selected_type_count": len(type_records),
        "selected_class_roots": len(class_roots),
        "selected_struct_roots": len(struct_roots),
        "dependency_type_count": len(dependency_rows),
        "unresolved_type_dependency_count": len(unresolved_dependencies),
        "field_count": sum(len(item.get("fields", [])) for item in type_records),
        "selected_enum_count": len(rendered_enum_records),
        "function_export_summary": {
            **function_summary,
            "rendered_member_functions": sum(len(item.get("functions", [])) for item in type_records),
            "rendered_detached_functions": len(detached_records),
            "rendered_alias_records": len(alias_records),
        },
        "function_parameter_summary": {
            "parameter_record_count": sum(
                len(function.get("parameters", []))
                for type_record in type_records
                for function in type_record.get("functions", [])
            ) + sum(len(function.get("parameters", [])) for function in detached_records)
                + sum(len(function.get("parameters", [])) for function in alias_records),
            "parameter_roles_status": "NOT_DECODED_FROM_RAW_PROPERTY_FLAGS",
            "function_abi_status": "NOT_RECONSTRUCTED",
        },
        "types": type_records,
        "detached_functions": detached_records,
        "function_aliases": alias_records,
        "enums": rendered_enum_records,
        "enum_inventory_rows": enum_rows,
        "required_enum_names": required_enum_names,
        "missing_enum_names": missing_enum_names,
        "ambiguous_enum_names": ambiguous_enum_names,
        "unresolved_type_dependencies": unresolved_dependencies,
        "inheritance_relations": type_relations_for_export,
        "nested_field_relationships": field_relations_for_export,
        "u5_pointer_candidate_records": pointer_candidates_for_export,
        "u5_relationship_readback": {
            "type_relation_records": len(type_relations_for_export),
            "field_relation_records": len(field_relations_for_export),
            "pointer_candidate_records": len(pointer_candidates_for_export),
            "selected_source_field_addresses": len(selected_source_field_addresses),
        },
        "cpp_identifier_audit": identifier_audit,
        "known_synthetic_exceptions": [
            item["known_synthetic_exception"]
            | {"type_name": item["name"], "type_address": item["address"]}
            for item in type_records if item.get("known_synthetic_exception")
        ],
        "confidence_statuses": {
            "properties_size_0x58": "CANDIDATE_NOT_PROMOTED",
            "offset_internal_0x44": "CANDIDATE_NOT_PROMOTED",
            "array_dim_0x2C": "NOT_EXPORTED_BY_U5_CATALOG",
            "element_size_0x30": "U5_RAW_I32_CANDIDATE",
            "bool_property_descriptor": "RAW_CANDIDATES_ONLY_NOT_REDECODED_BY_U6",
            "property_reference_slots": "CANDIDATE_NOT_PROMOTED",
            "nested_map_name_anomalies": "PRESERVED_AS_RELATIONSHIP_ANOMALIES",
            "enum_numeric_values": "RAW_SIGNED_INT64_OBSERVATIONS_ONLY",
            "enum_underlying_type": "UNKNOWN",
            "enum_cpp_form": "CANDIDATE",
            "uenum_header_declarations": "COMMENTED_CANDIDATES_ONLY_NOT_ACTIVE",
            "enum_flags_plus_0x54": "UNKNOWN_CANDIDATE",
            "enum_display_name_function_plus_0x58": "UNKNOWN_CANDIDATE",
            "ufunction_flags": UNKNOWN_FUNCTION_STATUS,
            "ufunction_plus_0xD8_member_semantics": UNKNOWN_FUNCTION_STATUS,
            "ufunction_parameter_roles": "NOT_DECODED_FROM_RAW_PROPERTY_FLAGS",
            "ufunction_abi": "NOT_RECONSTRUCTED",
        },
        "limitations": [
            "The U5 Reflection Catalog is the sole reflected type/FField source; no CP37/CP38/CP80 SQLite databases are opened.",
            "The UEnum inventory is read from the same content build and matching Registry identity as the Reflection Catalog.",
            "UFunction declarations are void placeholders; return/out/const roles and callable ABI are not reconstructed.",
            "Unknown scalar/pointer meanings and FProperty reference offsets remain candidates unless independently validated.",
            "PropertiesSize +0x58 and Offset_Internal +0x44 remain candidates, not confirmed allocation/member layout.",
            "ArrayDim +0x2C is not exported by the U5 Catalog.",
            "UEnum values are raw signed int64 observations; C++ underlying type and enum flag semantics remain unknown.",
            "UEnum C++ forms are emitted as comment-only candidates in HPP; active enum declarations are withheld until underlying types are proven.",
            "The generated header is not compiler-validated against Unreal headers or the target SDK.",
            "STAGE5_SDK_EXPORT_AUTHORIZED remains NO; this is a U6 reconstruction/validation artifact.",
        ],
        "export_authorization": "U6_RECONSTRUCTION_TEST_NOT_FINAL_STAGE5_SDK_AUTHORIZATION",
    }

    header_bytes = write_text_output(header_path, header_text, compressed=False)
    json_bytes = write_json_output(json_path, json_payload, compressed=full_export)
    header_sha256 = sha256_file(header_path)
    json_sha256 = sha256_file(json_path)
    readback = validate_output_readback(
        json_path,
        build_version,
        mode,
        profile["profile_id"],
        catalog_summary["sha256"],
        enum_summary["sha256"],
        set(source_types),
        set(source_fields),
    )
    header_readback = (
        gzip.open(header_path, "rt", encoding="utf-8").read()
        if header_path.suffix == ".gz"
        else header_path.read_text(encoding="utf-8")
    )
    if not header_readback.startswith("// SILVER PALACE UNIVERSAL SDK EXPORTER — U6\n"):
        fail("SDK_HEADER_READBACK_SIGNATURE_MISMATCH")
    expected_header_audit = (
        "// C++ IDENTIFIER COLLISION AUDIT",
        f"// Types: {identifier_audit['type_identifier_collision_count']}",
        f"// Fields: {identifier_audit['field_identifier_collision_count']}",
        f"// Functions: {identifier_audit['function_identifier_collision_count']}",
        f"// Enums: {identifier_audit['enum_identifier_collision_count']}",
    )
    if (
        f"// Target build: {build_version}" not in header_readback
        or f"// Profile: {profile.get('profile_id')}" not in header_readback
        or "#pragma once" not in header_readback
        or "UEnum declarations below are comment-only candidates" not in header_readback
        or any(line not in header_readback for line in expected_header_audit)
    ):
        fail("SDK_HEADER_READBACK_CONTENT_OR_CONFIDENCE_MISMATCH")
    if sha256_file(header_path) != header_sha256 or sha256_file(json_path) != json_sha256:
        fail("SDK_OUTPUT_HASH_CHANGED_AFTER_WRITE")
    input_core_identity = manifest.get("source_core", {})
    summary = {
        "catalog": catalog_summary,
        "uenum_inventory": enum_summary,
        "catalog_type_counts": catalog_summary["category_counts"],
        "selected_types": len(type_records),
        "selected_fields": readback["fields"],
        "selected_functions": readback["functions"],
        "function_aliases": readback["aliases"],
        "selected_enums": len(rendered_enum_records),
        "enum_entries": sum(len(item.get("entries", [])) for item in rendered_enum_records),
        "unresolved_type_dependencies": len(unresolved_dependencies),
        "missing_enum_names": len(missing_enum_names),
        "ambiguous_enum_names": len(ambiguous_enum_names),
        "retained_type_relation_rows": len(type_relations_for_export),
        "retained_field_relation_rows": len(field_relations_for_export),
        "retained_pointer_candidate_rows": len(pointer_candidates_for_export),
        "cpp_identifier_audit": identifier_audit,
        "nested_name_rule_anomalies": catalog_summary["nested_name_rule_anomalies"],
        "property_link_candidate_rows": catalog_summary["property_link_candidate_rows"],
        "registry_pointer_candidate_rows": catalog_summary["registry_pointer_candidate_rows"],
    }
    report_lines = [
        "SILVER PALACE UNIVERSAL SDK EXPORTER — U6",
        "========================================",
        f"RUN_LOCAL_TIME={datetime.now().astimezone().isoformat(timespec='seconds')}",
        f"TARGET_BUILD={build_version}",
        f"PROFILE_ID={profile.get('profile_id')}",
        f"EXPORT_MODE={mode}",
        "SDK_OUTPUT_KIND=U6_RECONSTRUCTION_TEST_NOT_FINAL_STAGE5_SDK",
        "INPUTS_OPENED_READ_ONLY=YES",
        "SQLITE_OPENED=NO",
        "CP37_REQUIRED=NO",
        "CP38_REQUIRED=NO",
        "CP80_REQUIRED=NO",
        "",
        "INPUT IDENTITY",
        f"U5_CATALOG_PATH={catalog_summary['path']}",
        f"U5_CATALOG_BYTES={catalog_summary['bytes']}",
        f"U5_CATALOG_SHA256={catalog_summary['sha256']}",
        f"U5_CATALOG_FIXTURE_VALIDATION={catalog_summary['fixture_validation']}",
        f"U5_CATALOG_SCHEMA={catalog_summary['schema']}",
        f"UENUM_INVENTORY_PATH={enum_summary['path']}",
        f"UENUM_INVENTORY_BYTES={enum_summary['bytes']}",
        f"UENUM_INVENTORY_SHA256={enum_summary['sha256']}",
        f"UENUM_INVENTORY_SCHEMA={enum_summary['schema']}",
        f"REGISTRY_SHA256={catalog_summary['registry_sha256']}",
        f"CORE_PATH={input_core_identity.get('path')}",
        f"CORE_BYTES={input_core_identity.get('bytes')}",
        f"CORE_MTIME_NS={input_core_identity.get('mtime_ns')}",
        f"UENUM_CORE_PATH={(enum_manifest.get('source_core') or {}).get('resolved_path')}",
        f"UENUM_CORE_MTIME_NS={(enum_manifest.get('source_core') or {}).get('mtime_ns')}",
        f"EXECUTABLE_UUID={manifest['build_identity'].get('executable_uuid')}",
        f"RUNTIME_SLIDE=0x{manifest['build_identity'].get('runtime_slide', 0):X}",
        "",
        "REFLECTION CATALOG",
        f"CATALOG_TYPE_COUNTS={catalog_summary['category_counts']}",
        f"CATALOG_RECORD_COUNTS={catalog_summary['record_counts']}",
        f"CHILD_FIELD_REFERENCES={catalog_summary['child_field_references']}",
        f"UNIQUE_CHILD_FIELD_REFERENCES={catalog_summary['unique_child_field_references']}",
        f"CATALOG_PARTIAL_ROWS={catalog_summary['partial_rows']}",
        f"NESTED_NAME_RULE_ANOMALIES={catalog_summary['nested_name_rule_anomalies']}",
        f"PROPERTY_LINK_CANDIDATE_ROWS={catalog_summary['property_link_candidate_rows']}",
        f"REGISTRY_POINTER_CANDIDATE_ROWS={catalog_summary['registry_pointer_candidate_rows']}",
        "",
        "UENUM INVENTORY",
        f"UENUM_OBJECTS={enum_summary['records']}",
        f"UENUM_UNIQUE_NAMES={enum_summary['unique_names_casefold']}",
        f"UENUM_DUPLICATE_NAME_ROWS={enum_summary['duplicate_enum_name_rows']}",
        f"UENUM_PAIR_ENTRIES={enum_summary['entries']}",
        f"UENUM_PAIR_ARRAY_INVALID_ROWS={len(enum_summary['pair_array_invalid_rows'])}",
        f"UENUM_CPP_TYPE_STATUS_COUNTS={enum_summary['cpp_type_status_counts']}",
        f"UENUM_PAIR_ARRAY_STATUS_COUNTS={enum_summary['pair_array_status_counts']}",
        "",
        "SDK OUTPUT",
        f"SELECTED_CLASS_ROOTS={len(class_roots)}",
        f"SELECTED_STRUCT_ROOTS={len(struct_roots)}",
        f"SELECTED_TYPES={len(type_records)}",
        f"DEPENDENCY_TYPES={len(dependency_rows)}",
        f"UNRESOLVED_TYPE_DEPENDENCIES={len(unresolved_dependencies)}",
        f"RENDERED_FIELDS={readback['fields']}",
        f"RENDERED_MEMBER_FUNCTIONS={sum(len(item.get('functions', [])) for item in type_records)}",
        f"RENDERED_DETACHED_FUNCTIONS={len(detached_records)}",
        f"FUNCTION_ALIAS_CANDIDATES={len(alias_records)}",
        f"UFUNCTION_INVENTORY_SUMMARY={function_summary}",
        f"UFUNCTION_PARAMETER_ROLES=NOT_DECODED_FROM_RAW_PROPERTY_FLAGS",
        f"UFUNCTION_ABI=NOT_RECONSTRUCTED",
        f"REQUIRED_ENUM_NAMES={len(required_enum_names)}",
        f"RENDERED_ENUMS={len(rendered_enum_records)}",
        "UENUM_HEADER_DECLARATIONS=COMMENTED_CANDIDATES_ONLY_NOT_ACTIVE",
        f"MISSING_ENUM_NAMES={missing_enum_names}",
        f"AMBIGUOUS_ENUM_NAMES={ambiguous_enum_names}",
        f"RETAINED_TYPE_RELATION_ROWS={len(type_relations_for_export)}",
        f"RETAINED_FIELD_RELATION_ROWS={len(field_relations_for_export)}",
        f"RETAINED_POINTER_CANDIDATE_ROWS={len(pointer_candidates_for_export)}",
        f"SELECTED_SOURCE_FIELD_ADDRESSES={len(selected_source_field_addresses)}",
        f"CPP_TYPE_IDENTIFIER_COLLISIONS={identifier_audit['type_identifier_collision_count']}",
        f"CPP_FIELD_IDENTIFIER_COLLISIONS={identifier_audit['field_identifier_collision_count']}",
        f"CPP_FUNCTION_IDENTIFIER_COLLISIONS={identifier_audit['function_identifier_collision_count']}",
        f"CPP_ENUM_IDENTIFIER_COLLISIONS={identifier_audit['enum_identifier_collision_count']}",
        f"CPP_IDENTIFIER_AUDIT_STATUS={identifier_audit['status']}",
        "",
        "OUTPUT READBACK",
        f"HEADER_PATH={header_path}",
        f"HEADER_BYTES={header_bytes}",
        f"HEADER_SHA256={header_sha256}",
        f"HEADER_READBACK=PASS",
        f"JSON_PATH={json_path}",
        f"JSON_BYTES={json_bytes}",
        f"JSON_SHA256={json_sha256}",
        f"JSON_READBACK={readback}",
        "JSON_SCHEMA_AND_POPULATION_READBACK=PASS",
        "",
        "CONFIDENCE / LIMITATIONS",
        "BOOL_PROPERTY_DESCRIPTOR=RAW_CANDIDATES_ONLY_NOT_REDECODED_BY_U6",
        "PROPERTIES_SIZE_0x58=CANDIDATE_NOT_PROMOTED",
        "OFFSET_INTERNAL_0x44=CANDIDATE_NOT_PROMOTED",
        "ARRAY_DIM_0x2C=NOT_EXPORTED_BY_U5_CATALOG",
        "ENUM_UNDERLYING_TYPE=UNKNOWN",
        "ENUM_NUMERIC_VALUES=RAW_SIGNED_INT64_OBSERVATIONS_ONLY",
        "UFUNCTION_PLUS_0xD8_MEMBER_SEMANTICS=NOT_CAPTURED_IN_U5_CATALOG",
        "PARAMETER_RETURN_OUT_CONST_ROLES=NOT_DECODED",
        "FUNCTION_ABI=NOT_RECONSTRUCTED",
        "GENERATED_HEADER_COMPILER_VALIDATION=NOT_RUN",
        "STAGE5_SDK_EXPORT_AUTHORIZED=NO",
        "",
        "U6_RUN_STATUS=PASS",
        "U6_DUAL_BUILD_ACCEPTANCE=PENDING_OTHER_BUILD_AND_ARCHIVE_READBACK",
        "STAGE5_SDK_EXPORT_AUTHORIZED=NO",
        f"ELAPSED_SECONDS={time.perf_counter() - started:.3f}",
        f"REPORT_PATH={report_path}",
    ]
    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(report_lines))
    print(f"HEADER_PATH={header_path}")
    print(f"JSON_PATH={json_path}")
    print(f"REPORT_PATH={report_path}")
    return report_lines


def self_test() -> None:
    golden_fixture = U5_CATALOG_DEFAULTS["1.0.0.31"]
    golden_path = PROJECT_ROOT / golden_fixture["path"]
    if catalog_fixture_validation(
        golden_path,
        "1.0.0.31",
        golden_fixture["bytes"],
        golden_fixture["sha256"],
    ) != "CANONICAL_GOLDEN_BYTE_MATCH":
        fail("SELF_TEST_CANONICAL_CATALOG_FIXTURE_GATE_FAILED")
    rebuilt_path = PROJECT_ROOT / "archive" / "data" / "U6_CATALOG_FIXTURE_SELF_TEST.jsonl.gz"
    if catalog_fixture_validation(
        rebuilt_path,
        "1.0.0.31",
        1,
        "0" * 64,
    ) != "REBUILT_DATASET_SEMANTIC_VALIDATION":
        fail("SELF_TEST_REBUILT_CATALOG_FIXTURE_SCOPE_FAILED")
    if catalog_fixture_validation(
        rebuilt_path,
        "9.9.9.9",
        1,
        "0" * 64,
    ) != "NO_PINNED_GOLDEN_FIXTURE":
        fail("SELF_TEST_UNKNOWN_BUILD_FIXTURE_SCOPE_FAILED")
    try:
        catalog_fixture_validation(
            golden_path,
            "1.0.0.31",
            golden_fixture["bytes"] + 1,
            golden_fixture["sha256"],
        )
    except ExportError:
        pass
    else:
        fail("SELF_TEST_CANONICAL_CATALOG_SIZE_PIN_NOT_ENFORCED")
    if normalize_address("0x10") != "0x10" or normalize_address(16) != "0x10":
        fail("SELF_TEST_ADDRESS_NORMALIZATION_FAILED")
    if not valid_fuobject_layout(0x18, 0, 65536):
        fail("SELF_TEST_FUOBJECT_LAYOUT_ZERO_POINTER_OFFSET_FAILED")
    if valid_fuobject_layout(0x18, 0x14, 65536):
        fail("SELF_TEST_FUOBJECT_LAYOUT_OUT_OF_BOUNDS_OFFSET_FAILED")
    if expected_fname_display_name_candidate("Alpha", 0) != "Alpha":
        fail("SELF_TEST_FNAME_DISPLAY_ZERO_FAILED")
    if expected_fname_display_name_candidate("Alpha", 1) != "Alpha_0":
        fail("SELF_TEST_FNAME_DISPLAY_SUFFIX_FAILED")
    if pointer_target_kind("StructProperty", "+0x70", {"object_class": "ScriptStruct"}) != "USCRIPTSTRUCT":
        fail("SELF_TEST_STRUCT_REFERENCE_KIND_FAILED")
    if pointer_target_kind("ByteProperty", "+0x70", {"object_class": "Enum"}) != "UENUM":
        fail("SELF_TEST_ENUM_REFERENCE_KIND_FAILED")
    enum_fixture_rows = [
        {"enum": "EConflict", "object_va": "0x10", "entries": []},
        {"enum": "econflict", "object_va": "0x20", "entries": []},
        {"enum": "EUnique", "object_va": "0x30", "entries": []},
    ]
    selected_preview, missing_preview, ambiguous_preview = select_unambiguous_enum_rows(
        enum_fixture_rows, False, ["EConflict", "EMissing", "EUnique"]
    )
    if (
        [row["enum"] for row in selected_preview] != ["EUnique"]
        or missing_preview != ["EMissing"]
        or ambiguous_preview != ["EConflict"]
    ):
        fail("SELF_TEST_ENUM_NAME_AMBIGUITY_GATE_FAILED")
    selected_full, missing_full, ambiguous_full = select_unambiguous_enum_rows(
        enum_fixture_rows, True, ["EConflict", "EMissing", "EUnique"]
    )
    if (
        [row["enum"] for row in selected_full] != ["EUnique"]
        or missing_full != ["EMissing"]
        or ambiguous_full != ["EConflict"]
    ):
        fail("SELF_TEST_ENUM_FULL_NAME_AMBIGUITY_GATE_FAILED")
    sample_field = {
        "address": "0x200",
        "name": "Items",
        "field_class": "ArrayProperty",
        "candidate_scalar_values": {"+0x30_i32": 8, "+0x44_i32": 16},
        "candidate_pointer_values": {"+0x78": "0x300"},
        "candidate_pointer_targets": [],
        "raw_field_header_hex": "00",
        "raw_extension_0x30_to_0x8F_hex": "00",
        "extension_read_status": "OK",
        "source_references": [],
        "owner": {"address": "0x100", "tag": 1},
        "next": "0x0",
    }
    nested_by_parent = {
        "0x200": [{
            "relation_kind": "NESTED_FFIELD_CHILD",
            "source_field_ref": "0x200",
            "target_field_ref": "0x300",
            "target_materialized": True,
            "target_field_name": "Items",
            "target_field_class": "IntProperty",
            "slot_offset": "+0x78",
            "owner_tag": 0,
            "owner_parent_match": True,
            "name_rule_match": True,
            "validation_status": "OWNER_TAG0_PARENT_AND_NAME_VALIDATED",
        }]
    }
    raw_fields = {
        "0x200": sample_field,
        "0x300": {
            **sample_field,
            "address": "0x300",
            "name": "Items",
            "field_class": "IntProperty",
            "owner": {"address": "0x200", "tag": 0},
        },
    }
    converted = build_legacy_field(sample_field, "0x100", nested_by_parent, raw_fields)
    if len(converted["nested"]) != 1 or converted["nested"][0]["validation_status"] != NESTED_VALIDATION_FOR_RENDERER:
        fail("SELF_TEST_NESTED_FIELD_RELATION_CONVERSION_FAILED")
    if converted["layout"]["array_dim_status"] != "NOT_EXPORTED_BY_U5_CATALOG":
        fail("SELF_TEST_UNEXPORTED_ARRAY_DIM_STATUS_FAILED")
    nested_byte_enum = {
        "nested_field_class": "ByteProperty",
        "validation_status": NESTED_VALIDATION_FOR_RENDERER,
        "child_metadata": {
            "pointer_slots_raw": [{
                "offset": "+0x70",
                "status": "UOBJECT_REGISTRY_MATCH",
                "uobject": {
                    "class_type": "UserDefinedEnum",
                    "name": "EByteMode",
                    "va": "0x700",
                },
            }],
        },
    }
    nested_byte_type, nested_byte_note = stage5.nested_field_cpp_type(nested_byte_enum)
    if nested_byte_type != "EByteMode" or "+0x70" not in nested_byte_note:
        fail("SELF_TEST_NESTED_BYTE_ENUM_SLOT_FAILED")
    alias_type_rows = {
        "0x400": {
            "address": "0x400", "name": "DoThing", "source_category": "UFUNCTION",
            "object_class": "Function", "outer": {"address": "0x100", "object_class": "Class"},
            "child_properties": {"field_addresses": ["0x500"]},
        },
        "0x401": {
            "address": "0x401", "name": "DoThing", "source_category": "UFUNCTION",
            "object_class": "LuaFunction", "outer": {"address": "0x600", "object_class": "LuaOverridesClass"},
            "child_properties": {"field_addresses": ["0x500"]},
        },
    }
    synthetic_functions = [make_function_record(row) for row in alias_type_rows.values()]
    canonical, aliases = detect_function_aliases(synthetic_functions, alias_type_rows)
    if len(canonical) != 1 or len(aliases) != 1 or aliases[0].get("alias_of") != "0x400":
        fail("SELF_TEST_FUNCTION_ALIAS_EVIDENCE_FAILED")
    struct_function_rows = {
        "0x800": {
            "address": "0x800",
            "name": "StructCallable",
            "source_category": "UFUNCTION",
            "object_class": "Function",
            "outer": {"address": "0x900", "name": "FExample", "object_class": "ScriptStruct"},
            "child_properties": {"field_addresses": []},
        },
    }
    struct_function_types = {
        "0x900": {
            "address": "0x900",
            "name": "FExample",
            "source_category": "USCRIPTSTRUCT",
        },
    }
    struct_functions_by_owner, struct_detached, struct_aliases, _ = enrich_function_model(
        struct_function_rows, {}, struct_function_types
    )
    if len(struct_functions_by_owner.get("0x900", [])) != 1 or struct_detached or struct_aliases:
        fail("SELF_TEST_USCRIPTSTRUCT_OWNED_UFUNCTION_SCOPE_FAILED")
    parameter_source = {
        "address": "0x500",
        "discovery_kind": "PRIMARY_CHILDPROPERTIES",
        "source_category": "UFUNCTION",
        "source_references": [{
            "kind": "UOBJECT_CHILDPROPERTIES_SOURCE",
            "address": "0x400",
            "registry_index": 1,
            "name": "DoThing",
            "object_class": "Function",
        }],
        "parent_field_ref": None,
        "owner": {"address": "0x400", "tag": 1},
    }
    collision_audit = audit_cpp_identifier_collisions(
        [
            {
                "name": "My-Type",
                "address": "0xA",
                "source_category": "UCLASS",
                "fields": [
                    {"name": "Field-A", "address": "0xA1", "cpp_name_candidate": "Field_A"},
                    {"name": "Field_A", "address": "0xA2", "cpp_name_candidate": "Field_A"},
                ],
                "functions": [
                    {"name": "Run-It", "address": "0xA3"},
                    {"name": "Run It", "address": "0xA4"},
                ],
            },
            {
                "name": "My Type",
                "address": "0xB",
                "source_category": "USCRIPTSTRUCT",
                "fields": [],
                "functions": [],
            },
        ],
        [{"name": "E-Mode"}, {"name": "E_Mode"}],
    )
    if (
        collision_audit["type_identifier_collision_count"] != 1
        or collision_audit["field_identifier_collision_count"] != 1
        or collision_audit["function_identifier_collision_count"] != 1
        or collision_audit["enum_identifier_collision_count"] != 1
    ):
        fail("SELF_TEST_CPP_IDENTIFIER_COLLISION_AUDIT_FAILED")
    parameter_record = {"parameters": [{"name": "Value"}]}
    attach_function_record_evidence(
        parameter_record,
        {"parameter_source_ref": "0x400", "u5_source_evidence": {"raw_header_hex": "00"}},
        {"0x400": [parameter_source]},
    )
    if (
        parameter_record["parameters"][0].get("field_address") != "0x500"
        or parameter_record["parameters"][0].get("u5_source_evidence", {}).get("source_references", [{}])[0].get("address") != "0x400"
    ):
        fail("SELF_TEST_DETACHED_PARAMETER_SOURCE_EVIDENCE_FAILED")
    nested_source_evidence = make_u5_field_evidence({
        "address": "0x300",
        "discovery_kind": "NESTED_REFERENCE",
        "source_references": [{"kind": "PARENT_FFIELD", "address": "0x200"}],
        "parent_field_ref": "0x200",
        "nested_slot_offset": "+0x78",
        "owner": {"address": "0x200", "tag": 0},
    })
    if (
        nested_source_evidence.get("parent_field_ref") != "0x200"
        or nested_source_evidence.get("source_references", [{}])[0].get("address") != "0x200"
    ):
        fail("SELF_TEST_NESTED_FIELD_SOURCE_EVIDENCE_FAILED")
    print("U6_SELF_TEST_CATALOG_GOLDEN_FIXTURE_PATH_SCOPE=PASS")
    print("U6_SELF_TEST_ADDRESS_NORMALIZATION=PASS")
    print("U6_SELF_TEST_FUOBJECT_LAYOUT_ZERO_POINTER_OFFSET=PASS")
    print("U6_SELF_TEST_FNAME_DISPLAY_CANDIDATE=PASS")
    print("U6_SELF_TEST_REFERENCE_KIND_GATES=PASS")
    print("U6_SELF_TEST_ENUM_NAME_AMBIGUITY_GATE=PASS")
    print("U6_SELF_TEST_NESTED_RELATION_CONVERSION=PASS")
    print("U6_SELF_TEST_NESTED_BYTE_ENUM_SLOT=PASS")
    print("U6_SELF_TEST_UNKNOWN_LAYOUT_STATUS=PASS")
    print("U6_SELF_TEST_FUNCTION_ALIAS_EVIDENCE=PASS")
    print("U6_SELF_TEST_USCRIPTSTRUCT_OWNED_UFUNCTION_SCOPE=PASS")
    print("U6_SELF_TEST_DETACHED_PARAMETER_SOURCE_EVIDENCE=PASS")
    print("U6_SELF_TEST_NESTED_FIELD_SOURCE_EVIDENCE=PASS")
    print("U6_SELF_TEST_CPP_IDENTIFIER_COLLISION_AUDIT=PASS")
    print("U6_SELF_TEST=PASS")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build-specific Universal SDK exporter using the U5 Reflection Catalog and matched UEnum inventory"
    )
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--build-version")
    parser.add_argument("--catalog", type=Path)
    parser.add_argument("--enum-inventory", type=Path)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--limit-classes", type=int, default=5)
    parser.add_argument("--limit-structs", type=int, default=5)
    parser.add_argument("--max-fields", type=int, default=80)
    parser.add_argument("--class-names", nargs="*")
    parser.add_argument("--struct-names", nargs="*")
    parser.add_argument("--output-dir", type=Path, default=REPORT_DIR)
    args = parser.parse_args()
    if args.self_test:
        self_test()
        if args.build_version is None:
            return 0
    if args.build_version is None or args.enum_inventory is None:
        parser.error("--build-version and --enum-inventory are required unless --self-test is used")
    pin = U5_CATALOG_DEFAULTS.get(args.build_version)
    if args.catalog is not None:
        catalog_path = args.catalog
    elif pin is not None:
        catalog_path = PROJECT_ROOT / pin["path"]
    else:
        parser.error("--catalog is required for builds without a pinned U5 fixture")
    try:
        export_sdk(
            args.build_version,
            catalog_path.expanduser(),
            args.enum_inventory.expanduser(),
            args.full,
            args.limit_classes,
            args.limit_structs,
            args.max_fields,
            args.class_names,
            args.struct_names,
            args.output_dir.expanduser(),
        )
    except Exception as exc:
        print(f"U6_EXPORT_ERROR={type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
