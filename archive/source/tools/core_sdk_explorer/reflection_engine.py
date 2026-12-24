#!/usr/bin/env python3
from __future__ import annotations

import argparse
import collections
import gzip
import hashlib
import json
import os
import struct
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any

import uobject_fname_scanner as scanner
import uobject_registry_exporter as registry_exporter
from core_reader import CoreFile

PROJECT_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_PROFILES_DIR = Path(__file__).resolve().parent / "build_profiles"
DATASET_DIR = PROJECT_ROOT / "archive" / "data"
REPORT_DIR = PROJECT_ROOT / "archive" / "reports" / "probes"
ENGINE_SCHEMA = "silverpalace_reflection_catalog/v1"
REGISTRY_SCHEMA = "uobject_registry_entry/v1"
TYPE_HEADER_SIZE = 0x60
FFIELD_HEADER_SIZE = 0x30
FFIELD_EXTENSION_SIZE = 0x60
MAX_FIELD_CHAIN_DEPTH = 2048
MAX_OBJECT_PATH_DEPTH = 64
MAX_GIT_DATASET_BYTES_WITHOUT_APPROVAL = 50 * 1024 * 1024
GZIP_LEVEL = 1

UCLASS_TYPES = {
    "Class", "BlueprintGeneratedClass", "WidgetBlueprintGeneratedClass",
    "AnimBlueprintGeneratedClass", "ControlRigBlueprintGeneratedClass",
    "RigVMBlueprintGeneratedClass", "MVVMViewModelGeneratedClass",
    "MVVMInstancedViewModelGeneratedClass",
}
USCRIPTSTRUCT_TYPES = {
    "ScriptStruct", "UserDefinedStruct", "AnimBlueprintGeneratedStruct", "Struct",
}
UFUNCTION_TYPES = {
    "Function", "DelegateFunction", "SparseDelegateFunction", "LuaFunction",
    "LinkerPlaceholderFunction",
}

LINK_SLOTS = (0x48, 0x50, 0x58, 0x60)
NESTED_PROPERTY_SLOTS = {
    "ArrayProperty": (0x78,),
    "MapProperty": (0x70, 0x78),
    "SetProperty": (0x70,),
    "OptionalProperty": (0x70,),
}
REGISTRY_POINTER_SLOTS = {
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


class ReflectionError(RuntimeError):
    pass


def fail(message: str) -> None:
    raise ReflectionError(message)


def parse_pointer(value: Any, label: str = "pointer") -> int:
    if isinstance(value, bool):
        fail(f"{label} is boolean, not an address")
    if isinstance(value, int):
        if value < 0:
            fail(f"{label} is negative")
        return value
    if isinstance(value, str):
        try:
            parsed = int(value, 16) if value.lower().startswith("0x") else int(value, 10)
        except ValueError:
            fail(f"{label} is not an integer address: {value!r}")
        if parsed < 0:
            fail(f"{label} is negative")
        return parsed
    if value is None:
        return 0
    fail(f"{label} is not an integer address: {value!r}")


def hexptr(value: int | None) -> str | None:
    return None if value is None else f"0x{value:X}"


def classify_source(class_type: str | None) -> str | None:
    if class_type in UCLASS_TYPES:
        return "UCLASS"
    if class_type in USCRIPTSTRUCT_TYPES:
        return "USCRIPTSTRUCT"
    if class_type in UFUNCTION_TYPES:
        return "UFUNCTION"
    return None


def safe_name(decoded: dict[str, Any]) -> str | None:
    value = decoded.get("value")
    if decoded.get("status") != "OK":
        return None
    if not isinstance(value, str) or not value or len(value) > 96:
        return None
    if not all(char.isprintable() for char in value):
        return None
    return value


def resolve_fname(
    space: Any,
    fname: dict[str, Any],
    entry_id: int,
    cache: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    cached = cache.get(entry_id)
    if cached is not None:
        return cached
    decoded = scanner.decode_fname_id(space, fname, entry_id)
    decoded["base_name"] = safe_name(decoded)
    cache[entry_id] = decoded
    return decoded


def unpack_extension(raw: bytes) -> dict[str, int]:
    if len(raw) != FFIELD_EXTENSION_SIZE:
        fail(f"FField extension must be 0x60 bytes, got {len(raw):#x}")
    return {
        "value_30": struct.unpack_from("<i", raw, 0x00)[0],
        "value_34": struct.unpack_from("<i", raw, 0x04)[0],
        "flags_38": struct.unpack_from("<Q", raw, 0x08)[0],
        "value_40": struct.unpack_from("<I", raw, 0x10)[0],
        "offset_44": struct.unpack_from("<i", raw, 0x14)[0],
        "ptr_48": struct.unpack_from("<Q", raw, 0x18)[0],
        "ptr_50": struct.unpack_from("<Q", raw, 0x20)[0],
        "ptr_58": struct.unpack_from("<Q", raw, 0x28)[0],
        "ptr_60": struct.unpack_from("<Q", raw, 0x30)[0],
        "ptr_68": struct.unpack_from("<Q", raw, 0x38)[0],
        "ptr_70": struct.unpack_from("<Q", raw, 0x40)[0],
        "ptr_78": struct.unpack_from("<Q", raw, 0x48)[0],
        "ptr_80": struct.unpack_from("<Q", raw, 0x50)[0],
        "ptr_88": struct.unpack_from("<Q", raw, 0x58)[0],
    }


def read_field(
    space: Any,
    address: int,
    objects: dict[int, dict[str, Any]],
    fname: dict[str, Any],
    name_cache: dict[int, dict[str, Any]],
    descriptor_cache: dict[int, dict[str, Any]],
) -> tuple[dict[str, Any] | None, str]:
    raw, result = registry_exporter.read_exact(space, address, FFIELD_HEADER_SIZE)
    if raw is None:
        return None, "FIELD_READ_" + getattr(result, "status", "UNKNOWN")

    vtable = struct.unpack_from("<Q", raw, 0x00)[0]
    class_pointer = struct.unpack_from("<Q", raw, 0x08)[0]
    owner_raw = struct.unpack_from("<Q", raw, 0x10)[0]
    next_pointer = struct.unpack_from("<Q", raw, 0x18)[0]
    name_id, name_number = struct.unpack_from("<II", raw, 0x20)
    flags = struct.unpack_from("<I", raw, 0x28)[0]

    name_result = resolve_fname(space, fname, name_id, name_cache)
    descriptor = descriptor_cache.get(class_pointer)
    if descriptor is None:
        descriptor = {
            "status": "UNRESOLVED",
            "name": None,
            "name_id": None,
            "raw": None,
        }
        descriptor_status = scanner.classify(space, class_pointer)
        if descriptor_status != "FILE_BACKED":
            descriptor["status"] = "DESCRIPTOR_" + descriptor_status
        else:
            descriptor_raw, descriptor_read = registry_exporter.read_exact(space, class_pointer, 0x20)
            if descriptor_raw is None:
                descriptor["status"] = "DESCRIPTOR_READ_" + getattr(descriptor_read, "status", "UNKNOWN")
            else:
                descriptor_id = struct.unpack_from("<I", descriptor_raw, 0x00)[0]
                decoded = resolve_fname(space, fname, descriptor_id, name_cache)
                descriptor.update({
                    "name_id": descriptor_id,
                    "name": decoded.get("base_name"),
                    "status": decoded.get("status"),
                    "raw": descriptor_raw.hex(),
                })
        descriptor_cache[class_pointer] = descriptor

    owner_pointer = owner_raw & ~1
    owner_tag = owner_raw & 1
    field = {
        "address": address,
        "raw": raw,
        "vtable": vtable,
        "vtable_status": scanner.classify(space, vtable),
        "class_pointer": class_pointer,
        "class_status": scanner.classify(space, class_pointer),
        "class_name": descriptor.get("name"),
        "class_name_status": descriptor.get("status"),
        "class_descriptor_name_id": descriptor.get("name_id"),
        "class_descriptor_raw": descriptor.get("raw"),
        "owner_raw": owner_raw,
        "owner_tag": owner_tag,
        "owner_pointer": owner_pointer,
        "owner_pointer_status": scanner.classify(space, owner_pointer),
        "owner_registry": owner_pointer in objects,
        "next": next_pointer,
        "next_status": scanner.classify(space, next_pointer),
        "name_id": name_id,
        "name_number": name_number,
        "name": name_result.get("base_name"),
        "name_status": name_result.get("status"),
        "flags": flags,
    }
    return field, "OK"


def load_registry_dataset(
    path: Path,
    expected_records: int,
) -> tuple[dict[int, dict[str, Any]], dict[str, list[dict[str, Any]]], dict[str, Any]]:
    if not path.is_file():
        fail(f"Registry dataset does not exist: {path}")
    record_count, status_counts, error_count = registry_exporter.verify_jsonl_gzip(
        path, expected_records
    )
    if error_count:
        fail(f"Registry contains {error_count} non-OK/non-NULL rows: {dict(status_counts)!r}")

    objects: dict[int, dict[str, Any]] = {}
    groups: dict[str, list[dict[str, Any]]] = {
        "UCLASS": [],
        "USCRIPTSTRUCT": [],
        "UFUNCTION": [],
    }
    null_rows = 0
    malformed_rows = 0

    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        for expected_index, line in enumerate(handle):
            row = json.loads(line)
            if row.get("registry_index") != expected_index:
                fail(f"Registry index changed during load at {expected_index}")
            if row.get("row_status") == "NULL_ITEM":
                null_rows += 1
                continue
            if row.get("row_status") != "OK":
                fail(f"Registry row {expected_index} is not OK: {row.get('row_status')!r}")

            object_value = row.get("object")
            class_value = row.get("class")
            if not isinstance(object_value, dict) or not isinstance(class_value, dict):
                malformed_rows += 1
                continue
            object_name = object_value.get("name")
            class_name = class_value.get("class_name")
            if not isinstance(object_name, dict) or not isinstance(class_name, dict):
                malformed_rows += 1
                continue

            address = parse_pointer(row.get("object_va"), "registry object VA")
            class_address = parse_pointer(class_value.get("class_va"), "registry class VA")
            outer_address = parse_pointer(row.get("outer_va"), "registry outer VA")
            node = {
                "index": expected_index,
                "va": address,
                "name": object_name.get("base_name"),
                "class_type": class_name.get("base_name"),
                "class_va": class_address,
                "outer_va": outer_address,
                "raw_header_hex": object_value.get("raw_header_hex"),
                "row": row,
            }
            if not address or address in objects:
                fail(f"Invalid or duplicate UObject VA at registry index {expected_index}")
            if not class_address or not isinstance(node["raw_header_hex"], str):
                malformed_rows += 1
                continue
            objects[address] = node
            category = classify_source(node["class_type"])
            if category:
                groups[category].append(node)

    if record_count != expected_records:
        fail(f"Registry record count changed: {record_count} != {expected_records}")
    if malformed_rows:
        fail(f"Registry has {malformed_rows} malformed reflected-object rows")
    if not objects:
        fail("Registry contains no usable UObject records")
    if any(not groups[key] for key in groups):
        fail("Registry is missing one or more reflected UObject categories")

    metadata = {
        "path": str(path),
        "bytes": path.stat().st_size,
        "sha256": registry_exporter.sha256_file(path),
        "records": record_count,
        "objects": len(objects),
        "null_items": null_rows,
        "status_counts": dict(status_counts),
        "category_counts": {key: len(value) for key, value in groups.items()},
    }
    return objects, groups, metadata


def verify_registry_type_objects(
    space: Any,
    array: dict[str, Any],
    groups: dict[str, list[dict[str, Any]]],
) -> tuple[dict[str, Any], dict[int, bytes]]:
    verified = collections.Counter()
    raw_headers: dict[int, bytes] = {}
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        for node in groups[category]:
            raw, result = registry_exporter.read_exact(space, node["va"], TYPE_HEADER_SIZE)
            if raw is None:
                fail(f"{category} header read failed at 0x{node['va']:X}: {result.status}")
            if raw[:0x28].hex() != node["raw_header_hex"]:
                fail(f"{category} Registry/core raw-header mismatch at index {node['index']}")
            if struct.unpack_from("<i", raw, 0x0C)[0] != node["index"]:
                fail(f"{category} InternalIndex mismatch at index {node['index']}")
            if struct.unpack_from("<Q", raw, 0x10)[0] != node["class_va"]:
                fail(f"{category} class pointer mismatch at index {node['index']}")

            chunk_index = node["index"] // array["chunk_size"]
            local_index = node["index"] % array["chunk_size"]
            if chunk_index >= len(array["chunks"]):
                fail(f"{category} index {node['index']} points outside active chunks")
            item_address = array["chunks"][chunk_index] + local_index * array["item_stride"]
            item_raw, item_result = registry_exporter.read_exact(
                space, item_address, array["item_stride"]
            )
            if item_raw is None:
                fail(f"{category} FUObjectItem read failed at index {node['index']}: {item_result.status}")
            object_pointer = struct.unpack_from("<Q", item_raw, array["item_pointer_offset"])[0]
            if object_pointer != node["va"]:
                fail(f"{category} FUObjectItem reciprocity mismatch at index {node['index']}")
            verified[category] += 1
            raw_headers[node["va"]] = raw

    expected = {key: len(groups[key]) for key in groups}
    observed = dict(verified)
    if observed != expected:
        fail(f"Reflected UObject verification incomplete: {observed!r} != {expected!r}")
    return {"verified": observed, "selected": expected}, raw_headers


def collect_fields(
    space: Any,
    objects: dict[int, dict[str, Any]],
    groups: dict[str, list[dict[str, Any]]],
    fname: dict[str, Any],
) -> tuple[dict[int, dict[str, Any]], dict[int, dict[str, Any]], dict[str, Any]]:
    name_cache: dict[int, dict[str, Any]] = {}
    descriptor_cache: dict[int, dict[str, Any]] = {}
    fields: dict[int, dict[str, Any]] = {}
    chains: dict[int, dict[str, Any]] = {}
    head_counts = {
        key: collections.Counter() for key in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION")
    }
    chain_status_counts = {
        key: collections.Counter() for key in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION")
    }
    owner_relation_counts = {
        key: collections.Counter() for key in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION")
    }

    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        for node in groups[category]:
            source_address = node["va"]
            raw, result = registry_exporter.read_exact(
                space, source_address + 0x50, 8
            )
            if raw is None:
                status = "HEAD_READ_" + result.status
                chains[source_address] = {
                    "head": None,
                    "addresses": [],
                    "status": status,
                    "owner_matches": 0,
                    "owner_mismatches": 0,
                }
                head_counts[category]["READ_FAILED"] += 1
                chain_status_counts[category][status] += 1
                continue

            head = struct.unpack("<Q", raw)[0]
            if not head:
                chains[source_address] = {
                    "head": 0,
                    "addresses": [],
                    "status": "NULL_HEAD",
                    "owner_matches": 0,
                    "owner_mismatches": 0,
                }
                head_counts[category]["NULL_HEAD"] += 1
                chain_status_counts[category]["NULL_HEAD"] += 1
                continue

            head_status = scanner.classify(space, head)
            if head_status != "FILE_BACKED":
                status = "HEAD_" + head_status
                chains[source_address] = {
                    "head": head,
                    "addresses": [],
                    "status": status,
                    "owner_matches": 0,
                    "owner_mismatches": 0,
                }
                head_counts[category][status] += 1
                chain_status_counts[category][status] += 1
                continue
            if head in objects:
                chains[source_address] = {
                    "head": head,
                    "addresses": [],
                    "status": "HEAD_IS_UOBJECT",
                    "owner_matches": 0,
                    "owner_mismatches": 0,
                }
                head_counts[category]["HEAD_IS_UOBJECT"] += 1
                chain_status_counts[category]["HEAD_IS_UOBJECT"] += 1
                continue

            head_counts[category]["FILE_BACKED_HEAD"] += 1
            current = head
            visited: set[int] = set()
            addresses: list[int] = []
            owner_matches = 0
            owner_mismatches = 0
            status = "DEPTH_LIMIT"

            for _ in range(MAX_FIELD_CHAIN_DEPTH):
                if current in visited:
                    status = "CYCLE"
                    break
                visited.add(current)
                if current in objects:
                    status = "TARGET_IS_UOBJECT"
                    break

                record = fields.get(current)
                if record is None:
                    field, field_status = read_field(
                        space, current, objects, fname, name_cache, descriptor_cache
                    )
                    if field is None:
                        status = field_status
                        break
                    extension_raw, extension_result = registry_exporter.read_exact(
                        space, current + FFIELD_HEADER_SIZE, FFIELD_EXTENSION_SIZE
                    )
                    extension = unpack_extension(extension_raw) if extension_raw is not None else {}
                    record = {
                        "field": field,
                        "ext": extension,
                        "raw_extension": extension_raw,
                        "extension_status": (
                            "OK" if extension_raw is not None else extension_result.status
                        ),
                        "owner": field["owner_pointer"],
                        "category": category,
                        "head": head,
                        "discovery_kind": "PRIMARY_CHILDPROPERTIES",
                        "source_refs": [],
                    }
                    fields[current] = record
                if source_address not in record["source_refs"]:
                    record["source_refs"].append(source_address)

                addresses.append(current)
                field = record["field"]
                if field["owner_tag"] == 1 and field["owner_pointer"] == source_address:
                    owner_matches += 1
                    owner_relation_counts[category]["OWNER_TAG1_MATCH_SOURCE"] += 1
                else:
                    owner_mismatches += 1
                    owner_relation_counts[category]["OWNER_MISMATCH_OR_OTHER_TAG"] += 1

                if field["next"] == 0:
                    status = "NULL_TERMINATED"
                    break
                if field["next_status"] != "FILE_BACKED":
                    status = "NEXT_" + field["next_status"]
                    break
                current = field["next"]

            chains[source_address] = {
                "head": head,
                "addresses": addresses,
                "status": status,
                "owner_matches": owner_matches,
                "owner_mismatches": owner_mismatches,
            }
            chain_status_counts[category][status] += 1

    summary = {
        "head_counts": {key: dict(value) for key, value in head_counts.items()},
        "chain_status_counts": {key: dict(value) for key, value in chain_status_counts.items()},
        "owner_relation_counts": {key: dict(value) for key, value in owner_relation_counts.items()},
        "unique_field_nodes": len(fields),
        "fname_cache_entries": len(name_cache),
        "fieldclass_descriptor_entries": len(descriptor_cache),
        "fields_with_extension_read_failure": sum(
            1 for value in fields.values() if value["raw_extension"] is None
        ),
        "fields_with_name_decode_failure": sum(
            1 for value in fields.values() if value["field"]["name"] is None
        ),
        "fields_with_class_decode_failure": sum(
            1 for value in fields.values() if value["field"]["class_name"] is None
        ),
    }
    return fields, chains, summary


def nested_name_rule(
    field_class: str | None,
    offset: int,
    parent_name: str | None,
    child_name: str | None,
) -> tuple[bool | None, str | None]:
    if not parent_name or not child_name:
        return None, None
    if field_class == "MapProperty":
        suffix = "_Key" if offset == 0x70 else "_Value"
        expected = parent_name + suffix
    else:
        expected = parent_name
    return child_name == expected, expected


def materialize_nested_fields(
    space: Any,
    objects: dict[int, dict[str, Any]],
    primary_fields: dict[int, dict[str, Any]],
    fname: dict[str, Any],
) -> tuple[dict[int, dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    nested_fields: dict[int, dict[str, Any]] = {}
    relations: list[dict[str, Any]] = []
    name_cache: dict[int, dict[str, Any]] = {}
    descriptor_cache: dict[int, dict[str, Any]] = {}
    target_sources: dict[int, set[int]] = collections.defaultdict(set)
    slot_counts: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    class_slot_counts: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)

    for parent_address in sorted(primary_fields):
        parent_record = primary_fields[parent_address]
        parent = parent_record["field"]
        field_class = parent["class_name"]
        for offset in NESTED_PROPERTY_SLOTS.get(field_class, ()):
            key = f"{field_class}|+0x{offset:X}"
            pointer = parent_record["ext"].get(f"ptr_{offset:02X}".lower())
            if not pointer:
                slot_counts[key]["NULL"] += 1
                class_slot_counts[field_class]["NULL"] += 1
                continue

            slot_counts[key]["NON_NULL"] += 1
            class_slot_counts[field_class]["NON_NULL"] += 1
            target_sources[pointer].add(parent_address)
            relation: dict[str, Any] = {
                "record_type": "reflected_field_relation",
                "relation_kind": "NESTED_FFIELD_CHILD",
                "source_field_ref": hexptr(parent_address),
                "source_field_name": parent["name"],
                "source_field_class": field_class,
                "target_field_ref": hexptr(pointer),
                "slot_offset": f"+0x{offset:X}",
                "target_status": "UNRESOLVED",
                "target_field_name": None,
                "target_field_class": None,
                "owner_tag": None,
                "owner_parent_match": None,
                "name_rule_expected": None,
                "name_rule_match": None,
                "validation_status": "CANDIDATE",
                "target_materialized": False,
            }

            target_record = primary_fields.get(pointer) or nested_fields.get(pointer)
            if target_record is not None:
                target_field = target_record["field"]
                relation.update({
                    "target_status": "ALREADY_EXPORTED_FFIELD",
                    "target_field_name": target_field["name"],
                    "target_field_class": target_field["class_name"],
                    "owner_tag": target_field["owner_tag"],
                    "owner_parent_match": (
                        target_field["owner_tag"] == 0
                        and target_field["owner_pointer"] == parent_address
                    ),
                    "target_materialized": True,
                })
                name_match, expected_name = nested_name_rule(
                    field_class, offset, parent["name"], target_field["name"]
                )
                relation["name_rule_expected"] = expected_name
                relation["name_rule_match"] = name_match
                relation["validation_status"] = (
                    "TARGET_ALREADY_EXPORTED_AND_OWNER_NAME_VALIDATED"
                    if relation["owner_parent_match"] and name_match
                    else "TARGET_ALREADY_EXPORTED_RELATION_ANOMALY"
                )
                slot_counts[key][relation["validation_status"]] += 1
                relations.append(relation)
                continue

            pointer_status = scanner.classify(space, pointer)
            if pointer_status != "FILE_BACKED":
                relation["target_status"] = pointer_status
                relation["validation_status"] = "TARGET_" + pointer_status
                slot_counts[key][relation["validation_status"]] += 1
                relations.append(relation)
                continue
            if pointer in objects:
                relation["target_status"] = "TARGET_IS_UOBJECT"
                relation["validation_status"] = "TARGET_IS_UOBJECT"
                slot_counts[key]["TARGET_IS_UOBJECT"] += 1
                relations.append(relation)
                continue

            field, field_status = read_field(
                space, pointer, objects, fname, name_cache, descriptor_cache
            )
            if field is None:
                relation["target_status"] = field_status
                relation["validation_status"] = field_status
                slot_counts[key][field_status] += 1
                relations.append(relation)
                continue

            signature_ok = (
                field["vtable_status"] == "FILE_BACKED"
                and field["class_status"] == "FILE_BACKED"
                and field["class_name"] is not None
                and field["class_name_status"] == "OK"
                and field["name"] is not None
                and field["name_status"] == "OK"
            )
            owner_match = (
                field["owner_tag"] == 0
                and field["owner_pointer"] == parent_address
                and field["owner_pointer_status"] == "FILE_BACKED"
            )
            name_match, expected_name = nested_name_rule(
                field_class, offset, parent["name"], field["name"]
            )
            extension_raw, extension_result = registry_exporter.read_exact(
                space, pointer + FFIELD_HEADER_SIZE, FFIELD_EXTENSION_SIZE
            )
            extension = unpack_extension(extension_raw) if extension_raw is not None else {}
            nested_record = {
                "field": field,
                "ext": extension,
                "raw_extension": extension_raw,
                "extension_status": (
                    "OK" if extension_raw is not None else extension_result.status
                ),
                "owner": field["owner_pointer"],
                "category": parent_record["category"],
                "head": None,
                "discovery_kind": "NESTED_REFERENCE",
                "source_refs": [parent_address],
                "nested_parent": parent_address,
                "nested_slot_offset": offset,
                "nested_signature_ok": signature_ok,
                "nested_owner_match": owner_match,
                "nested_name_match": name_match,
            }
            if signature_ok and owner_match:
                nested_fields[pointer] = nested_record

            relation.update({
                "target_status": "VALID_EXTERNAL_FFIELD" if signature_ok else "FIELD_SIGNATURE_INCOMPLETE",
                "target_field_name": field["name"],
                "target_field_class": field["class_name"],
                "owner_tag": field["owner_tag"],
                "owner_parent_match": owner_match,
                "name_rule_expected": expected_name,
                "name_rule_match": name_match,
                "target_materialized": bool(signature_ok and owner_match),
            })
            if not signature_ok:
                relation["validation_status"] = "FIELD_SIGNATURE_INCOMPLETE"
            elif not owner_match:
                relation["validation_status"] = "OWNER_TAG0_PARENT_MISMATCH"
            elif name_match is False:
                relation["validation_status"] = "OWNER_VALID_NAME_RULE_MISMATCH"
            elif name_match is None:
                relation["validation_status"] = "OWNER_VALID_NAME_UNRESOLVED"
            else:
                relation["validation_status"] = "OWNER_TAG0_PARENT_AND_NAME_VALIDATED"
            slot_counts[key][relation["validation_status"]] += 1
            relations.append(relation)

    multi_parent_targets = {
        address for address, parents in target_sources.items() if len(parents) > 1
    }
    if multi_parent_targets:
        for relation in relations:
            target = parse_pointer(relation["target_field_ref"], "nested target")
            if target in multi_parent_targets:
                relation["validation_status"] = "MULTIPLE_PARENT_REFERENCES"
                relation["target_materialized"] = False
                nested_fields.pop(target, None)

    nested_class_histogram: collections.Counter[str] = collections.Counter()
    future_nested_candidates: collections.Counter[str] = collections.Counter()
    for nested_address, record in nested_fields.items():
        field_class = record["field"]["class_name"] or "UNRESOLVED"
        nested_class_histogram[field_class] += 1
        for offset in NESTED_PROPERTY_SLOTS.get(field_class, ()):
            pointer = record["ext"].get(f"ptr_{offset:02X}".lower())
            if pointer:
                future_nested_candidates[f"{field_class}|+0x{offset:X}"] += 1

    summary = {
        "nested_field_count": len(nested_fields),
        "relation_count": len(relations),
        "slot_counts": {key: dict(value) for key, value in sorted(slot_counts.items())},
        "class_counts": {key: dict(value) for key, value in sorted(class_slot_counts.items())},
        "nested_field_class_histogram": dict(sorted(nested_class_histogram.items())),
        "future_nested_child_candidates": dict(sorted(future_nested_candidates.items())),
        "future_nested_child_candidate_count": sum(future_nested_candidates.values()),
        "unique_target_addresses": len(target_sources),
        "multiple_parent_targets": len(multi_parent_targets),
        "owner_parent_mismatches": sum(
            1 for row in relations if row.get("owner_parent_match") is False
        ),
        "name_rule_mismatches": sum(
            1 for row in relations if row.get("name_rule_match") is False
        ),
        "unresolved_relations": sum(
            1 for row in relations
            if row["validation_status"] not in (
                "OWNER_TAG0_PARENT_AND_NAME_VALIDATED",
                "TARGET_ALREADY_EXPORTED_AND_OWNER_NAME_VALIDATED",
            )
        ),
    }
    return nested_fields, relations, summary


def count_graph_cycles(edges: dict[int, int]) -> tuple[int, list[list[int]]]:
    done: set[int] = set()
    cycles = 0
    examples: list[list[int]] = []
    for start in edges:
        if start in done:
            continue
        path: list[int] = []
        position: dict[int, int] = {}
        current = start
        while current in edges and current not in done:
            if current in position:
                cycles += 1
                if len(examples) < 8:
                    examples.append(path[position[current]:] + [current])
                break
            position[current] = len(path)
            path.append(current)
            current = edges[current]
        done.update(path)
    return cycles, examples


def audit_property_link_graphs(
    space: Any,
    objects: dict[int, dict[str, Any]],
    primary_fields: dict[int, dict[str, Any]],
    all_fields: dict[int, dict[str, Any]],
    fname: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    name_cache: dict[int, dict[str, Any]] = {}
    descriptor_cache: dict[int, dict[str, Any]] = {}
    external_cache: dict[int, tuple[dict[str, Any] | None, str]] = {}
    rows: list[dict[str, Any]] = []
    slot_counts: dict[str, collections.Counter[str]] = {
        f"+0x{offset:X}": collections.Counter() for offset in LINK_SLOTS
    }
    graph_edges: dict[int, dict[int, int]] = {
        f"+0x{offset:X}": {} for offset in LINK_SLOTS
    }

    for parent_address in sorted(primary_fields):
        parent_record = primary_fields[parent_address]
        parent = parent_record["field"]
        owner = parent["owner_pointer"]
        for offset in LINK_SLOTS:
            slot = f"+0x{offset:X}"
            pointer = parent_record["ext"].get(f"ptr_{offset:02X}".lower())
            if not pointer:
                slot_counts[slot]["NULL"] += 1
                continue

            pointer_state = scanner.classify(space, pointer)
            candidate: dict[str, Any] | None = None
            target_status = "TARGET_" + pointer_state
            if pointer in all_fields:
                candidate = all_fields[pointer]["field"]
                target_status = (
                    "KNOWN_PRIMARY_CHILDPROPERTY"
                    if pointer in primary_fields
                    else "KNOWN_NESTED_FFIELD"
                )
            elif pointer in objects:
                target_status = "TARGET_IS_UOBJECT"
            elif pointer_state == "FILE_BACKED":
                cached = external_cache.get(pointer)
                if cached is None:
                    cached = read_field(
                        space, pointer, objects, fname, name_cache, descriptor_cache
                    )
                    external_cache[pointer] = cached
                candidate, candidate_status = cached
                if candidate is None:
                    target_status = candidate_status
                elif (
                    candidate["vtable_status"] == "FILE_BACKED"
                    and candidate["class_status"] == "FILE_BACKED"
                    and candidate["class_name"] is not None
                    and candidate["class_name_status"] == "OK"
                    and candidate["name"] is not None
                    and candidate["name_status"] == "OK"
                ):
                    target_status = "VALID_EXTERNAL_FFIELD"
                else:
                    target_status = "FIELD_SIGNATURE_INCOMPLETE"

            owner_relation = "UNRESOLVED"
            if candidate is not None:
                target_owner = candidate["owner_pointer"]
                target_tag = candidate["owner_tag"]
                if target_tag == 1 and target_owner == owner:
                    owner_relation = "OWNER_TAG1_SAME_UOBJECT"
                elif target_tag == 1:
                    owner_relation = "OWNER_TAG1_DIFFERENT_UOBJECT"
                elif target_tag == 0 and target_owner == parent_address:
                    owner_relation = "OWNER_TAG0_IS_PARENT_FFIELD"
                else:
                    owner_relation = "OWNER_TAG0_OTHER_FFIELD"

            slot_counts[slot][target_status] += 1
            if candidate is not None:
                slot_counts[slot][owner_relation] += 1
            if pointer in primary_fields:
                graph_edges[slot][parent_address] = pointer

            rows.append({
                "record_type": "reflected_pointer_candidate",
                "candidate_role": "FPROPERTY_LINK_CANDIDATE",
                "semantic_status": "CANDIDATE_NOT_PROMOTED",
                "source_field_ref": hexptr(parent_address),
                "source_field_name": parent["name"],
                "source_field_class": parent["class_name"],
                "slot_offset": slot,
                "target_address": hexptr(pointer),
                "target_status": target_status,
                "target_field_name": candidate["name"] if candidate else None,
                "target_field_class": candidate["class_name"] if candidate else None,
                "target_owner_tag": candidate["owner_tag"] if candidate else None,
                "target_owner": hexptr(candidate["owner_pointer"]) if candidate else None,
                "owner_relation": owner_relation,
                "target_in_primary_childproperties_set": pointer in primary_fields,
                "target_in_exported_field_set": pointer in all_fields,
                "equals_ffield_next": pointer == parent["next"],
            })

    cycle_summary = {}
    for slot, edges in graph_edges.items():
        cycles, examples = count_graph_cycles(edges)
        cycle_summary[slot] = {
            "nodes": len(edges),
            "cycles": cycles,
            "examples": [[hexptr(value) for value in cycle] for cycle in examples],
        }
    summary = {
        "slot_counts": {key: dict(value) for key, value in slot_counts.items()},
        "graph_cycles": cycle_summary,
        "candidate_rows": len(rows),
        "external_field_cache_entries": len(external_cache),
        "external_valid_ffield_targets": sum(
            1 for field, status in external_cache.values()
            if field is not None
            and field["vtable_status"] == "FILE_BACKED"
            and field["class_status"] == "FILE_BACKED"
            and field["class_name"] is not None
            and field["class_name_status"] == "OK"
            and field["name"] is not None
            and field["name_status"] == "OK"
        ),
    }
    return rows, summary


def collect_registry_reference_candidates(
    space: Any,
    objects: dict[int, dict[str, Any]],
    primary_fields: dict[int, dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    slot_counts: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    for address in sorted(primary_fields):
        record = primary_fields[address]
        field = record["field"]
        field_class = field["class_name"]
        for offset in REGISTRY_POINTER_SLOTS.get(field_class, ()):
            pointer = record["ext"].get(f"ptr_{offset:02X}".lower())
            if not pointer:
                slot_counts[f"{field_class}|+0x{offset:X}"]["NULL"] += 1
                continue
            if pointer in objects:
                target = objects[pointer]
                status = "UOBJECT_REGISTRY_MATCH"
                target_name = target["name"]
                target_class = target["class_type"]
            else:
                status = scanner.classify(space, pointer)
                target_name = None
                target_class = None
            slot_counts[f"{field_class}|+0x{offset:X}"][status] += 1
            rows.append({
                "record_type": "reflected_pointer_candidate",
                "candidate_role": "REGISTRY_TYPE_REFERENCE_CANDIDATE",
                "semantic_status": "CANDIDATE_NOT_PROMOTED",
                "source_field_ref": hexptr(address),
                "source_field_name": field["name"],
                "source_field_class": field_class,
                "slot_offset": f"+0x{offset:X}",
                "target_address": hexptr(pointer),
                "target_status": status,
                "target_object_name": target_name,
                "target_object_class": target_class,
            })
    return rows, {
        "candidate_rows": len(rows),
        "slot_counts": {key: dict(value) for key, value in sorted(slot_counts.items())},
    }


def super_struct_null_status(*, direct_pointer_present: bool) -> str:
    return "NULL_TERMINATED" if direct_pointer_present else "NO_DIRECT_SUPER"


def collect_super_struct_relationships(
    space: Any,
    objects: dict[int, dict[str, Any]],
    groups: dict[str, list[dict[str, Any]]],
    raw_type_headers: dict[int, bytes],
) -> tuple[dict[int, dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    chains: dict[int, dict[str, Any]] = {}
    relations: list[dict[str, Any]] = []
    status_counts: collections.Counter[str] = collections.Counter()
    max_depth = 256

    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        for node in groups[category]:
            raw = raw_type_headers.get(node["va"])
            if raw is None or len(raw) < 0x48:
                chains[node["va"]] = {"addresses": [], "status": "TYPE_HEADER_UNAVAILABLE"}
                status_counts["TYPE_HEADER_UNAVAILABLE"] += 1
                continue
            direct_super = struct.unpack_from("<Q", raw, 0x40)[0]
            chain_addresses: list[int] = []
            if direct_super == 0:
                status = super_struct_null_status(direct_pointer_present=False)
            elif direct_super not in objects:
                status = "SUPER_NOT_IN_UOBJECT_REGISTRY"
            else:
                status = "DEPTH_LIMIT"
                current = direct_super
                visited = {node["va"]}
                for _ in range(max_depth):
                    if current in visited:
                        status = "CYCLE"
                        break
                    parent_node = objects.get(current)
                    if parent_node is None:
                        status = "SUPER_NOT_IN_UOBJECT_REGISTRY"
                        break
                    visited.add(current)
                    chain_addresses.append(current)
                    parent_raw, parent_read = registry_exporter.read_exact(
                        space, current + 0x40, 8
                    )
                    if parent_raw is None:
                        status = "SUPER_READ_" + parent_read.status
                        break
                    next_super = struct.unpack("<Q", parent_raw)[0]
                    if next_super == 0:
                        status = super_struct_null_status(direct_pointer_present=True)
                        break
                    current = next_super

            chains[node["va"]] = {
                "direct_super": direct_super,
                "addresses": chain_addresses,
                "status": status,
            }
            status_counts[status] += 1
            if direct_super:
                parent = objects.get(direct_super)
                relations.append({
                    "record_type": "reflected_type_relation",
                    "relation_kind": "SUPER_STRUCT",
                    "source_type_ref": hexptr(node["va"]),
                    "source_type_name": node["name"],
                    "source_type_class": node["class_type"],
                    "target_type_ref": hexptr(direct_super),
                    "target_type_name": parent["name"] if parent else None,
                    "target_type_class": parent["class_type"] if parent else None,
                    "target_status": (
                        "UOBJECT_REGISTRY_MATCH" if parent else scanner.classify(space, direct_super)
                    ),
                    "direct": True,
                    "chain_status": status,
                })

    return chains, relations, {
        "chain_status_counts": dict(status_counts),
        "super_relation_rows": len(relations),
        "max_chain_depth": max(
            (len(value["addresses"]) for value in chains.values()), default=0
        ),
    }


def object_stub(objects: dict[int, dict[str, Any]], address: int) -> dict[str, Any] | None:
    if not address:
        return None
    node = objects.get(address)
    if node is None:
        return {"address": hexptr(address), "status": "NOT_IN_UOBJECT_REGISTRY"}
    return {
        "address": hexptr(address),
        "registry_index": node["index"],
        "name": node["name"],
        "object_class": node["class_type"],
    }


def object_path(
    node: dict[str, Any],
    objects: dict[int, dict[str, Any]],
    cache: dict[int, tuple[str, str]],
) -> tuple[str, str]:
    address = node["va"]
    if address in cache:
        return cache[address]
    parts: list[str] = []
    visited: set[int] = set()
    current = node
    status = "ROOT"
    for _ in range(MAX_OBJECT_PATH_DEPTH):
        current_address = current["va"]
        if current_address in visited:
            status = "CYCLE"
            break
        visited.add(current_address)
        parts.append(current.get("name") or f"<unnamed@{current_address:X}>")
        outer = current.get("outer_va") or 0
        if not outer:
            status = "ROOT"
            break
        parent = objects.get(outer)
        if parent is None:
            status = "OUTER_NOT_IN_REGISTRY"
            parts.append(f"<outer@{outer:X}>")
            break
        current = parent
    else:
        status = "DEPTH_LIMIT"
    result = ("/".join(reversed(parts)), status)
    cache[address] = result
    return result


def field_pointer_candidates(
    record: dict[str, Any],
    objects: dict[int, dict[str, Any]],
    fields: dict[int, dict[str, Any]],
    space: Any,
) -> list[dict[str, Any]]:
    field = record["field"]
    field_class = field["class_name"]
    extension = record["ext"]
    slots = set(LINK_SLOTS)
    slots.update(REGISTRY_POINTER_SLOTS.get(field_class, ()))
    slots.update(NESTED_PROPERTY_SLOTS.get(field_class, ()))
    result = []
    for offset in sorted(slots):
        pointer = extension.get(f"ptr_{offset:02X}".lower())
        if pointer is None:
            continue
        roles = []
        if offset in LINK_SLOTS:
            roles.append("FPROPERTY_LINK_CANDIDATE")
        if offset in REGISTRY_POINTER_SLOTS.get(field_class, ()):
            roles.append("REGISTRY_TYPE_REFERENCE_CANDIDATE")
        if offset in NESTED_PROPERTY_SLOTS.get(field_class, ()):
            roles.append("NESTED_FFIELD_REFERENCE_CANDIDATE")
        item: dict[str, Any] = {
            "offset": f"+0x{offset:X}",
            "pointer": hexptr(pointer),
            "roles": roles,
        }
        if not pointer:
            item["target_status"] = "NULL"
        elif pointer in objects:
            item["target"] = object_stub(objects, pointer)
            item["target_status"] = "UOBJECT_REGISTRY_MATCH"
        elif pointer in fields:
            target_field = fields[pointer]["field"]
            item["target"] = {
                "address": hexptr(pointer),
                "name": target_field["name"],
                "field_class": target_field["class_name"],
                "owner": hexptr(target_field["owner_pointer"]),
            }
            item["target_status"] = "KNOWN_FFIELD"
        else:
            item["target_status"] = scanner.classify(space, pointer)
        result.append(item)
    return result


def serialize_type(
    node: dict[str, Any],
    raw: bytes | None,
    objects: dict[int, dict[str, Any]],
    fields: dict[int, dict[str, Any]],
    chains: dict[int, dict[str, Any]],
    super_chains: dict[int, dict[str, Any]],
    path_cache: dict[int, tuple[str, str]],
) -> tuple[dict[str, Any], str]:
    address = node["va"]
    if raw is None:
        return ({
            "record_type": "reflected_type",
            "registry_index": node["index"],
            "address": hexptr(address),
            "name": node["name"],
            "object_class": node["class_type"],
            "raw_header_status": "READ_FAILED",
            "row_status": "PARTIAL",
        }, "TYPE_HEADER_READ_FAILED")

    super_pointer = struct.unpack_from("<Q", raw, 0x40)[0]
    child_head = struct.unpack_from("<Q", raw, 0x50)[0]
    base_chain_pointer = struct.unpack_from("<Q", raw, 0x30)[0]
    class_children_pointer = struct.unpack_from("<Q", raw, 0x48)[0]
    owner_size_candidate, owner_alignment_candidate = struct.unpack_from("<II", raw, 0x58)
    function_next_candidate = struct.unpack_from("<Q", raw, 0x28)[0]
    chain = chains[address]
    chain_addresses = chain["addresses"]
    field_partial = sum(
        1 for field_address in chain_addresses
        if fields[field_address]["raw_extension"] is None
        or fields[field_address]["field"]["name"] is None
        or fields[field_address]["field"]["class_name"] is None
    )
    path, path_status = object_path(node, objects, path_cache)
    super_info = super_chains.get(address, {"addresses": [], "status": "NOT_SCANNED"})
    row_status = (
        "OK"
        if chain["status"] in ("NULL_HEAD", "NULL_TERMINATED") and field_partial == 0
        else "PARTIAL"
    )
    row = {
        "record_type": "reflected_type",
        "registry_index": node["index"],
        "address": hexptr(address),
        "name": node["name"],
        "object_class": node["class_type"],
        "class_object": object_stub(objects, node["class_va"]),
        "outer": object_stub(objects, node["outer_va"]),
        "object_path": path,
        "outer_path_status": path_status,
        "super_struct": object_stub(objects, super_pointer),
        "super_struct_chain": {
            "status": super_info["status"],
            "addresses": [hexptr(value) for value in super_info["addresses"]],
        },
        "child_properties": {
            "head": hexptr(child_head),
            "chain_status": chain["status"],
            "field_count": len(chain_addresses),
            "owner_tag1_and_owner_match": chain["owner_matches"],
            "owner_mismatch_or_other_tag": chain["owner_mismatches"],
            "field_addresses": [hexptr(value) for value in chain_addresses],
        },
        "base_chain_raw_pointer_candidate": hexptr(base_chain_pointer),
        "class_children_head_candidate": hexptr(class_children_pointer),
        "owner_dword_0x58_candidate": owner_size_candidate,
        "owner_dword_0x5C_candidate": owner_alignment_candidate,
        "raw_qword_0x28_candidate": hexptr(function_next_candidate),
        "raw_header_hex": raw.hex(),
        "raw_header_read_window_bytes": TYPE_HEADER_SIZE,
        "raw_header_extent_note": "0x60-byte read window; not a claim about the full UObject allocation size.",
        "raw_header_status": "OK",
        "row_status": row_status,
    }
    return row, chain["status"]


def serialize_field(
    address: int,
    record: dict[str, Any],
    objects: dict[int, dict[str, Any]],
    fields: dict[int, dict[str, Any]],
    space: Any,
    path_cache: dict[int, tuple[str, str]],
) -> dict[str, Any]:
    field = record["field"]
    owner = field["owner_pointer"]
    next_pointer = field["next"]
    if next_pointer == 0:
        next_target_status = "NULL"
    elif next_pointer in fields:
        next_target_status = "EXPORTED_FFIELD"
    elif next_pointer in objects:
        next_target_status = "UOBJECT_REGISTRY_MATCH"
    else:
        next_target_status = scanner.classify(space, next_pointer)
    owner_node = objects.get(owner)
    owner_path = object_path(owner_node, objects, path_cache)[0] if owner_node else None
    discovery_kind = record.get("discovery_kind", "PRIMARY_CHILDPROPERTIES")
    source_references = []
    for source_address in record.get("source_refs", ()):
        if discovery_kind == "NESTED_REFERENCE":
            source_references.append({
                "kind": "PARENT_FFIELD",
                "address": hexptr(source_address),
            })
        else:
            source_node = objects.get(source_address)
            source_references.append({
                "kind": "UOBJECT_CHILDPROPERTIES_SOURCE",
                "address": hexptr(source_address),
                "registry_index": source_node["index"] if source_node else None,
                "name": source_node["name"] if source_node else None,
                "object_class": source_node["class_type"] if source_node else None,
            })
    extension = record["ext"]
    scalar_map = {
        "value_30": "+0x30_i32",
        "value_34": "+0x34_i32",
        "flags_38": "+0x38_u64",
        "value_40": "+0x40_u32",
        "offset_44": "+0x44_i32",
    }
    scalar_candidates: dict[str, Any] = {}
    for source, label in scalar_map.items():
        if source in extension:
            value = extension[source]
            scalar_candidates[label] = hex(value) if source == "flags_38" else value
    pointer_candidates = {
        f"+0x{int(key[4:], 16):X}": hexptr(value)
        for key, value in extension.items()
        if key.startswith("ptr_")
    }
    row_status = (
        "OK"
        if record["raw_extension"] is not None
        and field["name"] is not None
        and field["class_name"] is not None
        else "PARTIAL"
    )
    row = {
        "record_type": "reflected_field",
        "address": hexptr(address),
        "discovery_kind": record.get("discovery_kind", "PRIMARY_CHILDPROPERTIES"),
        "source_category": record.get("category"),
        "source_references": source_references,
        "parent_field_ref": hexptr(record.get("nested_parent")),
        "nested_slot_offset": (
            f"+0x{record['nested_slot_offset']:X}"
            if record.get("nested_slot_offset") is not None else None
        ),
        "name": field["name"],
        "name_entry_id": field["name_id"],
        "name_number_raw": field["name_number"],
        "field_class": field["class_name"],
        "field_class_descriptor": hexptr(field["class_pointer"]),
        "owner": {
            "address": hexptr(owner),
            "tag": field["owner_tag"],
            "object": object_stub(objects, owner),
            "object_path": owner_path,
        },
        "next": hexptr(next_pointer),
        "next_target_status": next_target_status,
        "next_target": (
            {
                "address": hexptr(next_pointer),
                "name": fields[next_pointer]["field"]["name"],
                "field_class": fields[next_pointer]["field"]["class_name"],
            }
            if next_target_status == "EXPORTED_FFIELD" else
            object_stub(objects, next_pointer)
            if next_target_status == "UOBJECT_REGISTRY_MATCH" else None
        ),
        "field_flags_0x28_raw": hex(field["flags"]),
        "candidate_scalar_values": scalar_candidates,
        "candidate_pointer_values": pointer_candidates,
        "candidate_pointer_targets": field_pointer_candidates(record, objects, fields, space),
        "raw_field_header_hex": field["raw"].hex(),
        "raw_extension_0x30_to_0x8F_hex": (
            record["raw_extension"].hex() if record["raw_extension"] is not None else None
        ),
        "extension_read_window_bytes": FFIELD_EXTENSION_SIZE,
        "extension_extent_note": (
            "Allocation extent is not independently validated; bytes are retained as a raw candidate window."
        ),
        "extension_read_status": record["extension_status"],
        "nested_validation": (
            {
                "signature_ok": record.get("nested_signature_ok"),
                "owner_tag0_parent_match": record.get("nested_owner_match"),
                "name_rule_match": record.get("nested_name_match"),
            }
            if record.get("discovery_kind") == "NESTED_REFERENCE" else None
        ),
        "childproperties_source_category": record["category"],
        "row_status": row_status,
    }
    return row


def validate_catalog_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows or rows[0].get("record_type") != "reflection_catalog_manifest":
        fail("Catalog manifest must be the first JSONL record")
    if rows[0].get("catalog_schema") != ENGINE_SCHEMA:
        fail("Catalog schema identifier mismatch")

    indices = set()
    types: dict[str, dict[str, Any]] = {}
    fields: dict[str, dict[str, Any]] = {}
    type_relations = []
    field_relations = []
    pointer_candidates = []
    for expected_index, row in enumerate(rows):
        if row.get("catalog_record_index") != expected_index:
            fail(f"Catalog record index mismatch at {expected_index}")
        if expected_index in indices:
            fail(f"Duplicate catalog record index: {expected_index}")
        indices.add(expected_index)
        record_type = row.get("record_type")
        if record_type == "reflection_catalog_manifest":
            if expected_index != 0:
                fail("Catalog manifest appears more than once")
        elif record_type == "reflected_type":
            address = row.get("address")
            if not isinstance(address, str) or address in types:
                fail(f"Missing or duplicate reflected type address: {address!r}")
            if not isinstance(row.get("registry_index"), int):
                fail(f"Reflected type has no registry index: {address}")
            types[address] = row
        elif record_type == "reflected_field":
            address = row.get("address")
            if not isinstance(address, str) or address in fields:
                fail(f"Missing or duplicate reflected field address: {address!r}")
            fields[address] = row
        elif record_type == "reflected_type_relation":
            type_relations.append(row)
        elif record_type == "reflected_field_relation":
            field_relations.append(row)
        elif record_type == "reflected_pointer_candidate":
            pointer_candidates.append(row)
        else:
            fail(f"Unexpected catalog record type: {record_type!r}")

    for address, row in types.items():
        child = row.get("child_properties")
        if not isinstance(child, dict):
            fail(f"Reflected type has no ChildProperties object: {address}")
        addresses = child.get("field_addresses")
        if not isinstance(addresses, list) or child.get("field_count") != len(addresses):
            fail(f"ChildProperties field count mismatch: {address}")
        for field_address in addresses:
            if field_address not in fields:
                fail(f"ChildProperties points outside exported field set: {address} -> {field_address}")

    for row in type_relations:
        source = row.get("source_type_ref")
        if source not in types:
            fail(f"Type relationship source is not exported: {source!r}")
    for row in field_relations:
        source = row.get("source_field_ref")
        if source not in fields:
            fail(f"Field relationship source is not exported: {source!r}")
        target = row.get("target_field_ref")
        if row.get("target_materialized") and target not in fields:
            fail(f"Materialized nested target is not exported: {target!r}")
    for address, row in fields.items():
        next_pointer = row.get("next")
        if row.get("next_target_status") == "EXPORTED_FFIELD" and next_pointer not in fields:
            fail(f"FField Next target is not exported: {address} -> {next_pointer}")
        if row.get("discovery_kind") == "NESTED_REFERENCE":
            parent = row.get("parent_field_ref")
            if parent not in fields:
                fail(f"Nested FField parent is not exported: {address} -> {parent}")
        for source in row.get("source_references", ()):
            source_address = source.get("address")
            if source.get("kind") == "UOBJECT_CHILDPROPERTIES_SOURCE" and source_address not in types:
                fail(f"FField ChildProperties source is not exported: {address} -> {source_address}")
            if source.get("kind") == "PARENT_FFIELD" and source_address not in fields:
                fail(f"Nested FField source is not exported: {address} -> {source_address}")
    for row in pointer_candidates:
        source = row.get("source_field_ref")
        if source not in fields:
            fail(f"Pointer candidate source is not exported: {source!r}")
        target = row.get("target_address")
        if row.get("target_in_exported_field_set") and target not in fields:
            fail(f"Pointer candidate target is not exported: {target!r}")

    manifest_counts = rows[0].get("record_counts", {})
    expected_counts = {
        "reflected_type": len(types),
        "reflected_field": len(fields),
        "reflected_type_relation": len(type_relations),
        "reflected_field_relation": len(field_relations),
        "reflected_pointer_candidate": len(pointer_candidates),
    }
    if any(manifest_counts.get(key) != value for key, value in expected_counts.items()):
        fail("Manifest record counts differ from observed catalog records")
    return {
        "records": len(rows),
        "types": len(types),
        "fields": len(fields),
        "type_relations": len(type_relations),
        "field_relations": len(field_relations),
        "pointer_candidates": len(pointer_candidates),
        "partial_rows": sum(1 for row in rows[1:] if row.get("row_status") != "OK"),
        "unique_type_addresses": len(types),
        "unique_field_addresses": len(fields),
    }


def verify_catalog_gzip(path: Path, expected_records: int) -> dict[str, Any]:
    manifest: dict[str, Any] | None = None
    type_addresses: set[str] = set()
    field_addresses: set[str] = set()
    child_references: list[str] = []
    type_relation_sources: list[str] = []
    field_relation_sources: list[str] = []
    materialized_nested_targets: list[str] = []
    pointer_candidate_sources: list[str] = []
    pointer_candidate_targets: list[str] = []
    next_field_targets: list[tuple[str, str]] = []
    nested_parent_targets: list[tuple[str, str]] = []
    uobject_source_refs: list[tuple[str, str]] = []
    parent_ffield_source_refs: list[tuple[str, str]] = []
    relation_counts: collections.Counter[str] = collections.Counter()
    partial_rows = 0
    record_count = 0

    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        for expected_index, line in enumerate(handle):
            if not line.endswith("\n"):
                fail(f"Catalog JSONL record {expected_index} lacks final newline")
            row = json.loads(line)
            if not isinstance(row, dict):
                fail(f"Catalog JSONL row {expected_index} is not an object")
            if row.get("catalog_record_index") != expected_index:
                fail(f"Catalog JSONL index mismatch at {expected_index}")
            record_type = row.get("record_type")
            if expected_index == 0:
                if record_type != "reflection_catalog_manifest":
                    fail("Catalog manifest is not the first record")
                if row.get("catalog_schema") != ENGINE_SCHEMA:
                    fail("Catalog schema identifier mismatch")
                manifest = row
            elif record_type == "reflected_type":
                address = row.get("address")
                if not isinstance(address, str) or address in type_addresses:
                    fail(f"Missing or duplicate reflected type address: {address!r}")
                if not isinstance(row.get("registry_index"), int):
                    fail(f"Reflected type has no registry index: {address}")
                child = row.get("child_properties")
                if not isinstance(child, dict):
                    fail(f"Reflected type has no ChildProperties object: {address}")
                addresses = child.get("field_addresses")
                if not isinstance(addresses, list) or child.get("field_count") != len(addresses):
                    fail(f"ChildProperties field count mismatch: {address}")
                if any(not isinstance(value, str) for value in addresses):
                    fail(f"ChildProperties contains a malformed field address: {address}")
                child_references.extend(addresses)
                type_addresses.add(address)
                partial_rows += int(row.get("row_status") != "OK")
            elif record_type == "reflected_field":
                address = row.get("address")
                if not isinstance(address, str) or address in field_addresses:
                    fail(f"Missing or duplicate reflected field address: {address!r}")
                field_addresses.add(address)
                if row.get("next_target_status") == "EXPORTED_FFIELD":
                    next_pointer = row.get("next")
                    if not isinstance(next_pointer, str):
                        fail(f"FField Next target address missing at {address}")
                    next_field_targets.append((address, next_pointer))
                if row.get("discovery_kind") == "NESTED_REFERENCE":
                    parent = row.get("parent_field_ref")
                    if not isinstance(parent, str):
                        fail(f"Nested FField parent address missing at {address}")
                    nested_parent_targets.append((address, parent))
                for source in row.get("source_references", ()):
                    source_address = source.get("address")
                    if source.get("kind") == "UOBJECT_CHILDPROPERTIES_SOURCE":
                        if not isinstance(source_address, str):
                            fail(f"UObject source address missing for FField {address}")
                        uobject_source_refs.append((address, source_address))
                    elif source.get("kind") == "PARENT_FFIELD":
                        if not isinstance(source_address, str):
                            fail(f"Parent FField source address missing for {address}")
                        parent_ffield_source_refs.append((address, source_address))
                partial_rows += int(row.get("row_status") != "OK")
            elif record_type == "reflected_type_relation":
                source = row.get("source_type_ref")
                if not isinstance(source, str):
                    fail("Type relationship has no source address")
                type_relation_sources.append(source)
                relation_counts["reflected_type_relation"] += 1
            elif record_type == "reflected_field_relation":
                source = row.get("source_field_ref")
                if not isinstance(source, str):
                    fail("Field relationship has no source address")
                field_relation_sources.append(source)
                if row.get("target_materialized"):
                    target = row.get("target_field_ref")
                    if not isinstance(target, str):
                        fail("Materialized field relationship has no target address")
                    materialized_nested_targets.append(target)
                relation_counts["reflected_field_relation"] += 1
            elif record_type == "reflected_pointer_candidate":
                source = row.get("source_field_ref")
                if not isinstance(source, str):
                    fail("Pointer candidate has no source address")
                pointer_candidate_sources.append(source)
                target = row.get("target_address")
                if row.get("target_in_exported_field_set"):
                    if not isinstance(target, str):
                        fail("Exported-field pointer candidate has no target address")
                    pointer_candidate_targets.append(target)
                relation_counts["reflected_pointer_candidate"] += 1
            else:
                fail(f"Unexpected catalog record type: {record_type!r}")
            record_count += 1

    if record_count != expected_records:
        fail(f"Catalog readback mismatch: {record_count} != {expected_records}")
    if manifest is None:
        fail("Catalog manifest is missing")
    unresolved = [value for value in child_references if value not in field_addresses]
    if unresolved:
        fail(f"ChildProperties references {len(unresolved)} fields outside the catalog")
    if any(source not in type_addresses for source in type_relation_sources):
        fail("Type relationship contains a source outside the type catalog")
    if any(source not in field_addresses for source in field_relation_sources):
        fail("Field relationship contains a source outside the field catalog")
    if any(target not in field_addresses for target in materialized_nested_targets):
        fail("Materialized nested relationship points outside the field catalog")
    if any(source not in field_addresses for source in pointer_candidate_sources):
        fail("Pointer candidate source is outside the field catalog")
    if any(target not in field_addresses for target in pointer_candidate_targets):
        fail("Pointer candidate claims an exported-field target outside the catalog")
    for source, target in next_field_targets:
        if target not in field_addresses:
            fail(f"FField Next target is outside the catalog: {source} -> {target}")
    for source, parent in nested_parent_targets:
        if parent not in field_addresses:
            fail(f"Nested FField parent is outside the catalog: {source} -> {parent}")
    for source, owner_type in uobject_source_refs:
        if owner_type not in type_addresses:
            fail(f"FField ChildProperties source is outside the type catalog: {source} -> {owner_type}")
    for source, parent_field in parent_ffield_source_refs:
        if parent_field not in field_addresses:
            fail(f"Nested FField source is outside the field catalog: {source} -> {parent_field}")

    counts = manifest.get("record_counts", {})
    observed_counts = {
        "reflected_type": len(type_addresses),
        "reflected_field": len(field_addresses),
        "reflected_type_relation": relation_counts["reflected_type_relation"],
        "reflected_field_relation": relation_counts["reflected_field_relation"],
        "reflected_pointer_candidate": relation_counts["reflected_pointer_candidate"],
    }
    for key, observed in observed_counts.items():
        if counts.get(key) != observed:
            fail(f"Manifest {key} count mismatch: {counts.get(key)!r} != {observed}")
    return {
        "records": record_count,
        "types": len(type_addresses),
        "fields": len(field_addresses),
        "type_relations": relation_counts["reflected_type_relation"],
        "field_relations": relation_counts["reflected_field_relation"],
        "pointer_candidates": relation_counts["reflected_pointer_candidate"],
        "partial_rows": partial_rows,
        "unique_type_addresses": len(type_addresses),
        "unique_field_addresses": len(field_addresses),
    }


def validate_registry_identity(
    profile: dict[str, Any],
    registry_path: Path,
    metadata: dict[str, Any],
    expected_records: int,
) -> None:
    expected = profile.get("registry_dataset")
    if not isinstance(expected, dict):
        fail("Selected build profile has no registry_dataset identity")
    if expected.get("content_build_version") != profile.get("content_build_version"):
        fail("Registry dataset build marker differs from selected core profile")
    if expected.get("schema") != REGISTRY_SCHEMA:
        fail("Registry dataset schema differs from the supported U4 schema")
    expected_path = (PROJECT_ROOT / str(expected.get("path", ""))).resolve()
    if registry_path.expanduser().resolve() != expected_path:
        fail(f"Registry dataset path does not match the selected profile: {expected_path}")
    comparisons = {
        "bytes": metadata["bytes"],
        "sha256": metadata["sha256"],
        "records": metadata["records"],
        "objects": metadata["objects"],
        "null_items": metadata["null_items"],
    }
    for key, observed in comparisons.items():
        if expected.get(key) != observed:
            fail(
                f"Registry dataset {key} mismatch for {profile['content_build_version']}: "
                f"observed={observed!r} expected={expected.get(key)!r}"
            )
    if metadata["records"] != expected_records:
        fail("Registry dataset record count does not match the current UObject Array")


def write_catalog(path: Path, rows: Any) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("xb") as raw_file:
        with gzip.GzipFile(
            fileobj=raw_file,
            mode="wb",
            compresslevel=GZIP_LEVEL,
            mtime=0,
            filename="",
        ) as compressed:
            for index, row in enumerate(rows):
                row["catalog_record_index"] = index
                encoded = (
                    json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
                ).encode("utf-8")
                compressed.write(encoded)
                count += 1
    return count


def self_test() -> None:
    classifier_cases = {
        "Class": "UCLASS",
        "BlueprintGeneratedClass": "UCLASS",
        "ScriptStruct": "USCRIPTSTRUCT",
        "Function": "UFUNCTION",
        "SoundClass": None,
        "BlackboardKeyType_Class": None,
        "LuaOverridesClass": None,
        "LinkerPlaceholderClass": None,
        "StaticMesh": None,
    }
    for class_name, expected in classifier_cases.items():
        observed = classify_source(class_name)
        if observed != expected:
            fail(f"classifier self-test failed: {class_name!r} => {observed!r}, expected {expected!r}")

    if parse_pointer("0x20", "test") != 0x20 or parse_pointer(12, "test") != 12:
        fail("pointer parser self-test failed")
    if safe_name({"status": "OK", "value": "Actor"}) != "Actor":
        fail("safe FName self-test failed")
    if safe_name({"status": "DECODE_ERROR", "value": "Actor"}) is not None:
        fail("FName status rejection self-test failed")

    raw_extension = bytearray(FFIELD_EXTENSION_SIZE)
    struct.pack_into("<iiQIi", raw_extension, 0, -4, 8, 0x1234, 16, -24)
    struct.pack_into("<Q", raw_extension, 0x18, 0x48)
    parsed_extension = unpack_extension(bytes(raw_extension))
    if parsed_extension["value_30"] != -4 or parsed_extension["ptr_48"] != 0x48:
        fail("FField extension decoder self-test failed")

    fake_fields = {
        0x10: {"field": {"next": 0x20}},
        0x20: {"field": {"next": 0}},
        0x30: {"field": {"next": 0x30}},
    }
    chain, status = walk_field_chain(0, fake_fields)
    if chain or status != "NULL_HEAD":
        fail("NULL ChildProperties self-test failed")
    chain, status = walk_field_chain(0x10, fake_fields)
    if chain != [0x10, 0x20] or status != "NULL_TERMINATED":
        fail("terminated FField chain self-test failed")
    chain, status = walk_field_chain(0x30, fake_fields)
    if chain != [0x30] or status != "CYCLE":
        fail("FField cycle self-test failed")
    chain, status = walk_field_chain(0x40, fake_fields)
    if chain or status != "TARGET_NOT_IN_EXPORTED_FIELD_SET":
        fail("missing FField target self-test failed")

    object_nodes = {
        0x100: {"va": 0x100, "name": "Child", "outer_va": 0x200},
        0x200: {"va": 0x200, "name": "Root", "outer_va": 0},
    }
    path, status = object_path(object_nodes[0x100], object_nodes, {})
    if path != "Root/Child" or status != "ROOT":
        fail("outer path self-test failed")
    object_nodes[0x200]["outer_va"] = 0x100
    path, status = object_path(object_nodes[0x100], object_nodes, {})
    if status != "CYCLE":
        fail("outer cycle self-test failed")

    manifest = {
        "record_type": "reflection_catalog_manifest",
        "catalog_schema": ENGINE_SCHEMA,
        "record_counts": {"reflected_type": 1, "reflected_field": 1},
        "catalog_record_index": 0,
    }
    type_row = {
        "record_type": "reflected_type",
        "address": "0x100",
        "registry_index": 1,
        "row_status": "OK",
        "child_properties": {
            "field_count": 1,
            "field_addresses": ["0x200"],
        },
        "catalog_record_index": 1,
    }
    field_row = {
        "record_type": "reflected_field",
        "address": "0x200",
        "next": "0x200",
        "next_target_status": "EXPORTED_FFIELD",
        "source_references": [{
            "kind": "UOBJECT_CHILDPROPERTIES_SOURCE",
            "address": "0x100",
        }],
        "row_status": "OK",
        "catalog_record_index": 2,
    }
    manifest["record_counts"].update({
        "reflected_type_relation": 1,
        "reflected_field_relation": 1,
        "reflected_pointer_candidate": 1,
    })
    type_relation = {
        "record_type": "reflected_type_relation",
        "relation_kind": "SUPER_STRUCT",
        "source_type_ref": "0x100",
        "target_type_ref": "0x100",
        "catalog_record_index": 3,
    }
    field_relation = {
        "record_type": "reflected_field_relation",
        "relation_kind": "NESTED_FFIELD_CHILD",
        "source_field_ref": "0x200",
        "target_field_ref": "0x200",
        "target_materialized": True,
        "catalog_record_index": 4,
    }
    pointer_candidate = {
        "record_type": "reflected_pointer_candidate",
        "candidate_role": "FPROPERTY_LINK_CANDIDATE",
        "source_field_ref": "0x200",
        "target_address": "0x200",
        "target_in_exported_field_set": True,
        "catalog_record_index": 5,
    }
    checked = validate_catalog_rows([
        manifest, type_row, field_row, type_relation, field_relation, pointer_candidate
    ])
    if (
        checked["types"] != 1
        or checked["fields"] != 1
        or checked["type_relations"] != 1
        or checked["field_relations"] != 1
        or checked["pointer_candidates"] != 1
    ):
        fail("catalog semantic integrity self-test failed")
    if nested_name_rule("MapProperty", 0x70, "Value", "Value_Key") != (True, "Value_Key"):
        fail("MapProperty key-name rule self-test failed")
    if nested_name_rule("MapProperty", 0x78, "Value", "Value_Value") != (True, "Value_Value"):
        fail("MapProperty value-name rule self-test failed")
    if nested_name_rule("ArrayProperty", 0x78, "Elements", "Elements") != (True, "Elements"):
        fail("ArrayProperty element-name rule self-test failed")
    if nested_name_rule("MapProperty", 0x70, "Value", "Wrong") != (False, "Value_Key"):
        fail("nested-name mismatch self-test failed")
    cycles, _ = count_graph_cycles({1: 2, 2: 1, 3: 4})
    if cycles != 1:
        fail("property link graph cycle self-test failed")

    if (
        super_struct_null_status(direct_pointer_present=False) != "NO_DIRECT_SUPER"
        or super_struct_null_status(direct_pointer_present=True) != "NULL_TERMINATED"
    ):
        fail("SuperStruct null-status semantics self-test failed")

    print("U5_SELF_TEST_SUPER_STRUCT_STATUS_SEMANTICS=PASS")
    print("U5_SELF_TEST_CLASSIFIER_EXACT_ALLOWLIST=PASS")
    print("U5_SELF_TEST_NESTED_NAME_RULES=PASS")
    print("U5_SELF_TEST_PROPERTY_LINK_GRAPH_CYCLE=PASS")
    print("U5_SELF_TEST_RELATION_RECORDS=PASS")
    print("U5_SELF_TEST_SUFFIX_ONLY_CLASS_EXCLUSION=PASS")
    print("U5_SELF_TEST_POINTER_PARSER=PASS")
    print("U5_SELF_TEST_FNAME_STATUS=PASS")
    print("U5_SELF_TEST_FFIELD_EXTENSION=PASS")
    print("U5_SELF_TEST_CHAIN_NULL_AND_TERMINATION=PASS")
    print("U5_SELF_TEST_CHAIN_CYCLE_AND_MISSING_TARGET=PASS")
    print("U5_SELF_TEST_OUTER_PATH_AND_CYCLE=PASS")
    print("U5_SELF_TEST_CATALOG_SCHEMA_AND_RELATIONS=PASS")
    print("U5_SELF_TEST=PASS")


def walk_field_chain(
    head: int,
    fields: dict[int, dict[str, Any]],
    max_depth: int = MAX_FIELD_CHAIN_DEPTH,
) -> tuple[list[int], str]:
    if not head:
        return [], "NULL_HEAD"
    current = head
    visited: set[int] = set()
    addresses: list[int] = []
    for _ in range(max_depth):
        if current in visited:
            return addresses, "CYCLE"
        visited.add(current)
        record = fields.get(current)
        if record is None:
            return addresses, "TARGET_NOT_IN_EXPORTED_FIELD_SET"
        addresses.append(current)
        next_pointer = record["field"]["next"]
        if not next_pointer:
            return addresses, "NULL_TERMINATED"
        current = next_pointer
    return addresses, "DEPTH_LIMIT"


def export_reflection_catalog(
    core_path: Path,
    build_version: str,
    registry_path: Path,
    profiles_dir: Path,
    output_path: Path | None = None,
    report_path: Path | None = None,
) -> tuple[list[str], int]:
    started = time.perf_counter()
    timestamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S_%f")
    output_path = output_path or (
        DATASET_DIR / f"SilverPalace_Reflection_Catalog_U5_{build_version}_{timestamp}.jsonl.gz"
    )
    report_path = report_path or (
        REPORT_DIR / f"SilverPalace_Reflection_Catalog_U5_{build_version}_{timestamp}.txt"
    )
    for path in (output_path, Path(str(output_path) + ".partial"), report_path):
        if path.exists():
            fail(f"Refusing to overwrite existing output: {path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        "SILVER PALACE UNIVERSAL REFLECTION ENGINE / CATALOG EXPORTER — U5",
        "==================================================================",
        f"RUN_LOCAL_TIME={datetime.now().astimezone().isoformat(timespec='seconds')}",
        f"CORE_PATH={core_path.expanduser()}",
        f"CONTENT_BUILD_VERSION_INPUT={build_version}",
        "CONTENT_BUILD_VERSION_SOURCE=CLI_SUPPLIED_NOT_READ_FROM_CORE",
        f"REGISTRY_PATH={registry_path}",
        f"CATALOG_SCHEMA={ENGINE_SCHEMA}",
        f"REGISTRY_SCHEMA={REGISTRY_SCHEMA}",
        "REFLECTION_RUNTIME_IMPORTS_LEGACY_CP_MODULES=NO",
        "RUNTIME_MONKEY_PATCHING=NO",
        "CAPTURE_SPECIFIC_EXPECTED_COUNTS_IN_ENGINE=NO",
        "UNKNOWN_SCALAR_AND_POINTER_MEANINGS=RAW_CANDIDATES",
        "UCLASS_CLASSIFIER=EXPLICIT_ALLOWLIST_NO_SUFFIX_FALLBACK",
        "HISTORICAL_CP27_CLASSIFIER_DIFFERENCE=PRE_2026_12_21_SUFFIX_FALLBACK_INCLUDED",
        "REFLECTION_SCOPE=TYPE_OBJECTS_PRIMARY_NESTED_FFIELDS_AND_RELATION_CANDIDATES",
        "NESTED_FFIELD_MATERIALIZATION=IMPLEMENTED_OWNER_TAG0_AND_NAME_RULE_CHECKS",
        "PROPERTY_LINK_GRAPH_AUDIT=IMPLEMENTED_AS_CANDIDATE_GRAPHS",
        "SUPER_STRUCT_TRAVERSAL=IMPLEMENTED",
        "U5_ACCEPTANCE=NOT_CLAIMED_PENDING_DUAL_CORE_RUN",
    ]

    try:
        with CoreFile(core_path.expanduser()) as core:
            image, profile, controls, fname, array = registry_exporter.configure_scan(
                core, build_version, profiles_dir
            )
            if core.address_space is None:
                fail("Core Reader has no address space")
            space = core.address_space
            objects, groups, registry_meta = load_registry_dataset(
                registry_path, array["num_elements"]
            )
            validate_registry_identity(profile, registry_path, registry_meta, array["num_elements"])
            registry_verification, raw_type_headers = verify_registry_type_objects(space, array, groups)
            primary_fields, chains, field_summary = collect_fields(space, objects, groups, fname)
            nested_fields, nested_relations, nested_summary = materialize_nested_fields(
                space, objects, primary_fields, fname
            )
            all_fields = dict(primary_fields)
            all_fields.update(nested_fields)
            link_rows, link_summary = audit_property_link_graphs(
                space, objects, primary_fields, all_fields, fname
            )
            registry_pointer_rows, registry_pointer_summary = collect_registry_reference_candidates(
                space, objects, primary_fields
            )
            pointer_rows = link_rows + registry_pointer_rows
            super_chains, type_relations, super_summary = collect_super_struct_relationships(
                space, objects, groups, raw_type_headers
            )

            path_cache: dict[int, tuple[str, str]] = {}
            type_counts = {
                key: len(groups[key]) for key in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION")
            }
            chain_counts = collections.Counter(info["status"] for info in chains.values())
            field_partial_count = sum(
                1 for record in all_fields.values()
                if record["raw_extension"] is None
                or record["field"]["name"] is None
                or record["field"]["class_name"] is None
            )
            type_partial_count = 0
            for node in groups["UCLASS"] + groups["USCRIPTSTRUCT"] + groups["UFUNCTION"]:
                chain = chains[node["va"]]
                if raw_type_headers.get(node["va"]) is None or chain["status"] not in ("NULL_HEAD", "NULL_TERMINATED"):
                    type_partial_count += 1
                    continue
                if any(
                    all_fields[address]["raw_extension"] is None
                    or all_fields[address]["field"]["name"] is None
                    or all_fields[address]["field"]["class_name"] is None
                    for address in chain["addresses"]
                ):
                    type_partial_count += 1
            all_partial = type_partial_count + field_partial_count

            manifest = {
                "record_type": "reflection_catalog_manifest",
                "catalog_schema": ENGINE_SCHEMA,
                "schema_version": 1,
                "generator": "reflection_engine.py",
                "generator_version": 1,
                "build_identity": {
                    "profile_id": profile["profile_id"],
                    "content_build_version": profile["content_build_version"],
                    "content_build_version_source": "CLI_SUPPLIED_NOT_READ_FROM_CORE",
                    "executable_uuid": image["uuid"],
                    "executable_basename": Path(image.get("path") or "").name,
                    "preferred_text_base": image["preferred_text_base"],
                    "runtime_slide": image["slide"],
                },
                "source_core": {
                    "path": str(core_path.expanduser()),
                    "bytes": core.file_size,
                    "mtime_ns": core.initial_stat.st_mtime_ns if core.initial_stat else None,
                    "read_only": True,
                },
                "source_registry": {
                    **registry_meta,
                    "schema": REGISTRY_SCHEMA,
                    "build_version_source": "SELECTED_PROFILE_DATASET_IDENTITY",
                },
                "record_counts": {
                    "reflected_type": sum(type_counts.values()),
                    "reflected_field": len(all_fields),
                    "reflected_type_relation": len(type_relations),
                    "reflected_field_relation": len(nested_relations),
                    "reflected_pointer_candidate": len(pointer_rows),
                },
                "validation_summary": {
                    "registry_type_objects": registry_verification,
                    "primary_field_scan": field_summary,
                    "nested_field_scan": nested_summary,
                    "property_link_graph_audit": link_summary,
                    "registry_pointer_candidates": registry_pointer_summary,
                    "super_struct_audit": super_summary,
                    "chain_status_counts": dict(chain_counts),
                    "partial_rows": all_partial,
                },
                "confidence_policy": (
                    "Observed relationships are serialized with evidence and raw bytes. "
                    "Nested owner/name rules are separately validated. Link slots and registry "
                    "references remain candidates; scalar, pointer and layout meanings are not "
                    "promoted without additional evidence."
                ),
            }

            def iter_catalog_rows():
                yield manifest
                for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
                    for node in sorted(groups[category], key=lambda item: item["index"]):
                        row, chain_status = serialize_type(
                            node,
                            raw_type_headers.get(node["va"]),
                            objects,
                            primary_fields,
                            chains,
                            super_chains,
                            path_cache,
                        )
                        row["source_category"] = category
                        row["chain_status"] = chain_status
                        row["chain_complete"] = chain_status in ("NULL_HEAD", "NULL_TERMINATED")
                        yield row
                for address in sorted(all_fields):
                    yield serialize_field(
                        address, all_fields[address], objects, all_fields, space, path_cache
                    )
                for relation in type_relations:
                    yield relation
                for relation in nested_relations:
                    yield relation
                for candidate in pointer_rows:
                    yield candidate

            output_partial = Path(str(output_path) + ".partial")
            expected_records = (
                1
                + sum(type_counts.values())
                + len(all_fields)
                + len(type_relations)
                + len(nested_relations)
                + len(pointer_rows)
            )
            written_records = write_catalog(output_partial, iter_catalog_rows())
            if written_records != expected_records:
                fail(f"Catalog write count mismatch: {written_records} != {expected_records}")
            readback = verify_catalog_gzip(output_partial, expected_records)
            catalog_sha256 = registry_exporter.sha256_file(output_partial)
            catalog_bytes = output_partial.stat().st_size
            core.verify_unchanged()
            os.replace(output_partial, output_path)

            integrity_status = "PASS"
            completeness_status = "PASS" if readback["partial_rows"] == 0 else "PARTIAL"
            u5_status = "IMPLEMENTED_PENDING_DUAL_CORE_VALIDATION"
            upload_requires_approval = catalog_bytes > MAX_GIT_DATASET_BYTES_WITHOUT_APPROVAL

            lines.extend([
                "",
                "SOURCE VALIDATION",
                f"CORE_BYTES={core.file_size}",
                f"CORE_MTIME_NS={core.initial_stat.st_mtime_ns if core.initial_stat else 0}",
                f"MAIN_EXECUTABLE_UUID={image['uuid']}",
                f"MAIN_EXECUTABLE_SLIDE=0x{image['slide']:X}",
                f"SELECTED_PROFILE_ID={profile['profile_id']}",
                f"SELECTED_CONTENT_BUILD_VERSION={profile['content_build_version']}",
                f"UOBJECT_NUM_ELEMENTS={array['num_elements']}",
                f"UOBJECT_NUM_CHUNKS={array['num_chunks']}",
                f"UOBJECT_CHUNK_SIZE={array['chunk_size']}",
                f"UOBJECT_ITEM_STRIDE=0x{array['item_stride']:X}",
                f"UOBJECT_ITEM_POINTER_OFFSET=0x{array['item_pointer_offset']:X}",
                f"FNAME_REGISTRY_VA=0x{fname['registry']:X}",
                f"FNAME_CURRENT_BLOCK={fname['current_block']}",
                f"FNAME_CURRENT_CURSOR=0x{fname['current_cursor']:X}",
                f"REGISTRY_BYTES={registry_meta['bytes']}",
                f"REGISTRY_SHA256={registry_meta['sha256']}",
                f"REGISTRY_RECORDS={registry_meta['records']}",
                f"REGISTRY_OBJECTS={registry_meta['objects']}",
                f"REGISTRY_NULL_ITEMS={registry_meta['null_items']}",
                f"REGISTRY_TYPE_OBJECTS_VERIFIED={registry_verification['verified']!r}",
                "",
                "REFLECTION SCAN",
                f"UCLASS_RECORDS={type_counts['UCLASS']}",
                f"USCRIPTSTRUCT_RECORDS={type_counts['USCRIPTSTRUCT']}",
                f"UFUNCTION_RECORDS={type_counts['UFUNCTION']}",
                f"REFLECTED_TYPE_RECORDS={sum(type_counts.values())}",
                f"PRIMARY_FFIELD_RECORDS={len(primary_fields)}",
                f"NESTED_FFIELD_RECORDS={len(nested_fields)}",
                f"TOTAL_REFLECTED_FIELD_RECORDS={len(all_fields)}",
                f"FIELD_HEAD_COUNTS={field_summary['head_counts']!r}",
                f"FIELD_CHAIN_STATUS_COUNTS={field_summary['chain_status_counts']!r}",
                f"FIELD_OWNER_RELATION_COUNTS={field_summary['owner_relation_counts']!r}",
                f"NESTED_RELATION_COUNTS={nested_summary['slot_counts']!r}",
                f"NESTED_RELATION_ROWS={len(nested_relations)}",
                f"NESTED_OWNER_PARENT_MISMATCHES={nested_summary['owner_parent_mismatches']}",
                f"NESTED_NAME_RULE_MISMATCHES={nested_summary['name_rule_mismatches']}",
                f"NESTED_MULTIPLE_PARENT_TARGETS={nested_summary['multiple_parent_targets']}",
                f"NESTED_FFIELD_CLASS_HISTOGRAM={nested_summary['nested_field_class_histogram']!r}",
                f"FUTURE_NESTED_CHILD_CANDIDATES={nested_summary['future_nested_child_candidates']!r}",
                f"FUTURE_NESTED_CHILD_CANDIDATE_COUNT={nested_summary['future_nested_child_candidate_count']}",
                f"NESTED_UNRESOLVED_RELATIONS={nested_summary['unresolved_relations']}",
                f"PROPERTY_LINK_SLOT_COUNTS={link_summary['slot_counts']!r}",
                f"PROPERTY_LINK_GRAPH_CYCLES={link_summary['graph_cycles']!r}",
                f"PROPERTY_LINK_CANDIDATE_ROWS={len(link_rows)}",
                f"REGISTRY_POINTER_CANDIDATE_ROWS={len(registry_pointer_rows)}",
                f"SUPER_STRUCT_STATUS_COUNTS={super_summary['chain_status_counts']!r}",
                f"SUPER_STRUCT_RELATION_ROWS={len(type_relations)}",
                f"FNAME_CACHE_ENTRIES={field_summary['fname_cache_entries']}",
                f"FFIELDCLASS_DESCRIPTOR_ENTRIES={field_summary['fieldclass_descriptor_entries']}",
                f"FIELDS_WITH_EXTENSION_READ_FAILURE={field_summary['fields_with_extension_read_failure'] + sum(1 for value in nested_fields.values() if value['raw_extension'] is None)}",
                f"FIELDS_WITH_NAME_DECODE_FAILURE={field_summary['fields_with_name_decode_failure'] + sum(1 for value in nested_fields.values() if value['field']['name'] is None)}",
                f"FIELDS_WITH_CLASS_DECODE_FAILURE={field_summary['fields_with_class_decode_failure'] + sum(1 for value in nested_fields.values() if value['field']['class_name'] is None)}",
                "",
                "CATALOG VALIDATION",
                f"CATALOG_RECORDS={readback['records']}",
                f"CATALOG_TYPES={readback['types']}",
                f"CATALOG_FIELDS={readback['fields']}",
                f"CATALOG_TYPE_RELATIONS={readback['type_relations']}",
                f"CATALOG_FIELD_RELATIONS={readback['field_relations']}",
                f"CATALOG_POINTER_CANDIDATES={readback['pointer_candidates']}",
                f"CATALOG_PARTIAL_ROWS={readback['partial_rows']}",
                f"UNIQUE_TYPE_ADDRESSES={readback['unique_type_addresses']}",
                f"UNIQUE_FIELD_ADDRESSES={readback['unique_field_addresses']}",
                "CATALOG_JSONL_GZIP_READBACK=PASS",
                f"SEMANTIC_INTEGRITY={integrity_status}",
                f"CATALOG_COMPLETENESS={completeness_status}",
                "NESTED_FFIELD_MATERIALIZATION=IMPLEMENTED",
                "PROPERTY_LINK_GRAPH_AUDIT=IMPLEMENTED_CANDIDATES_ONLY",
                "SUPER_STRUCT_TRAVERSAL=IMPLEMENTED",
                "U5_ACCEPTANCE=NOT_CLAIMED_PENDING_DUAL_CORE_RUN",
                f"CATALOG_BYTES={catalog_bytes}",
                f"CATALOG_SHA256={catalog_sha256}",
                f"DATASET_UPLOAD_REQUIRES_APPROVAL={int(upload_requires_approval)}",
                "",
                "SAFETY AND READ STATISTICS",
                f"CORE_READ_REQUESTS={space.read_requests}",
                f"CORE_READ_SUCCESSES={space.read_successes}",
                f"CORE_READ_FAILURES={space.read_failures}",
                f"CORE_BYTES_READ={space.bytes_returned}",
                "CORE_ACCESS=READ_ONLY_MMAP",
                "PROCESS_ATTACHED=NO",
                "LIVE_MEMORY_READ=NO",
                "GAME_MEMORY_WRITTEN=NO",
                "CORE_MODIFIED=NO",
                "CORE_FILE_METADATA_UNCHANGED=YES",
                "NEW_CORE_CAPTURE=NO",
                "IDA_CHANGED=NO",
                "LEGACY_CP_IMPORTED=NO",
                "RUNTIME_MONKEY_PATCHING=NO",
                "STAGE5_SDK_EXPORT_AUTHORIZED=NO",
                f"ELAPSED_SECONDS={time.perf_counter() - started:.3f}",
                f"U5_STATUS={u5_status}",
                f"DATASET_PATH={output_path}",
                f"REPORT_PATH={report_path}",
            ])
            report_text = "\n".join(lines) + "\n"
            report_path.write_text(report_text, encoding="utf-8")
            print(report_text, end="", flush=True)
            print(f"DATASET_SHA256={catalog_sha256}")
            print(f"U5_STATUS={u5_status}")
            return lines, 0
    except Exception:
        lines.extend([
            "",
            "RUN_STATUS=FAILED",
            "U5_STATUS=REJECTED",
            "TRACEBACK:",
            traceback.format_exc().rstrip(),
            "CORE_ACCESS=READ_ONLY_MMAP",
            "PROCESS_ATTACHED=NO",
            "LIVE_MEMORY_READ=NO",
            "GAME_MEMORY_WRITTEN=NO",
            "CORE_MODIFIED=NO",
            "STAGE5_SDK_EXPORT_AUTHORIZED=NO",
        ])
        if not report_path.exists():
            report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines), file=sys.stderr, flush=True)
        print(f"REPORT_PATH={report_path}", file=sys.stderr)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description="Universal Silver Palace Reflection Engine / Catalog Exporter")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--core", type=Path)
    parser.add_argument("--build-version")
    parser.add_argument("--registry", type=Path)
    parser.add_argument("--profiles-dir", type=Path, default=DEFAULT_PROFILES_DIR)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return 0
    if args.core is None or not args.build_version or args.registry is None:
        parser.error("--core, --build-version and --registry are required unless --self-test is used")
    _, status_code = export_reflection_catalog(
        args.core,
        args.build_version,
        args.registry,
        args.profiles_dir,
        args.output,
        args.report,
    )
    return status_code


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"U5_FAILED={exc}", file=sys.stderr)
        traceback.print_exc()
        raise SystemExit(1)
