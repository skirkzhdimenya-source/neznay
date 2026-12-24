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
    head_groups: dict[tuple[str, int], list[dict[str, Any]]] = collections.defaultdict(list)
    head_counts: dict[str, collections.Counter[str]] = {
        key: collections.Counter() for key in groups
    }

    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        for node in groups[category]:
            raw, result = registry_exporter.read_exact(space, node["va"] + 0x50, 8)
            if raw is None:
                chains[node["va"]] = {
                    "head": None,
                    "addresses": [],
                    "status": "HEAD_READ_" + result.status,
                }
                head_counts[category]["HEAD_READ_FAILED"] += 1
                continue
            head = struct.unpack("<Q", raw)[0]
            if not head:
                chains[node["va"]] = {
                    "head": 0,
                    "addresses": [],
                    "status": "NULL_HEAD",
                }
                head_counts[category]["NULL_HEAD"] += 1
                continue
            pointer_status = scanner.classify(space, head)
            if pointer_status != "FILE_BACKED":
                chains[node["va"]] = {
                    "head": head,
                    "addresses": [],
                    "status": "HEAD_" + pointer_status,
                }
                head_counts[category]["HEAD_" + pointer_status] += 1
                continue
            if head in objects:
                chains[node["va"]] = {
                    "head": head,
                    "addresses": [],
                    "status": "HEAD_IS_UOBJECT",
                }
                head_counts[category]["HEAD_IS_UOBJECT"] += 1
                continue
            head_groups[(category, head)].append(node)
            head_counts[category]["FILE_BACKED_HEAD"] += 1

    chain_counts: collections.Counter[str] = collections.Counter()
    for (category, head), sources in sorted(
        head_groups.items(), key=lambda item: (item[0][0], item[0][1])
    ):
        source = sources[0]
        first, first_status = read_field(
            space, head, objects, fname, name_cache, descriptor_cache
        )
        if first is None:
            status = first_status
            addresses: list[int] = []
        else:
            owner = first["owner_pointer"]
            current = head
            visited: set[int] = set()
            addresses = []
            status = "DEPTH_LIMIT"

            for _ in range(MAX_FIELD_CHAIN_DEPTH):
                if current in visited:
                    status = "CYCLE"
                    break
                visited.add(current)
                if current in fields:
                    status = "SHARED_FIELD_NODE"
                    break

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
                fields[current] = {
                    "field": field,
                    "ext": extension,
                    "raw_extension": extension_raw,
                    "extension_status": "OK" if extension_raw is not None else extension_result.status,
                    "owner": field["owner_pointer"],
                    "category": category,
                    "head": head,
                }
                addresses.append(current)

                if field["next"] == 0:
                    status = "NULL_TERMINATED"
                    break
                if field["next_status"] != "FILE_BACKED":
                    status = "NEXT_" + field["next_status"]
                    break
                current = field["next"]

        chain_counts[status] += 1
        for source_node in sources:
            chains[source_node["va"]] = {
                "head": head,
                "addresses": list(addresses),
                "status": status,
            }

    for node in groups["UCLASS"] + groups["USCRIPTSTRUCT"] + groups["UFUNCTION"]:
        info = chains.get(node["va"])
        if info is None:
            chains[node["va"]] = {"head": None, "addresses": [], "status": "NOT_SCANNED"}

    summary = {
        "head_counts": {key: dict(value) for key, value in head_counts.items()},
        "chain_status_counts": dict(chain_counts),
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
    owner_matches = 0
    owner_mismatches = 0
    field_partial = 0
    for field_address in chain_addresses:
        record = fields[field_address]
        field = record["field"]
        if field["owner_pointer"] == address and field["owner_tag"] == 1:
            owner_matches += 1
        else:
            owner_mismatches += 1
        field_partial += int(
            record["raw_extension"] is None
            or field["name"] is None
            or field["class_name"] is None
        )

    path, path_status = object_path(node, objects, path_cache)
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
        "child_properties": {
            "head": hexptr(child_head),
            "chain_status": chain["status"],
            "field_count": len(chain_addresses),
            "owner_tag1_and_owner_match": owner_matches,
            "owner_mismatch_or_other_tag": owner_mismatches,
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
    owner_node = objects.get(owner)
    owner_path = object_path(owner_node, objects, path_cache)[0] if owner_node else None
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
    return {
        "record_type": "reflected_field",
        "address": hexptr(address),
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
        "next": hexptr(field["next"]),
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
        "childproperties_source_category": record["category"],
        "row_status": row_status,
    }


def validate_catalog_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows or rows[0].get("record_type") != "reflection_catalog_manifest":
        fail("Catalog manifest must be the first JSONL record")
    if rows[0].get("catalog_schema") != ENGINE_SCHEMA:
        fail("Catalog schema identifier mismatch")

    indices = set()
    types: dict[str, dict[str, Any]] = {}
    fields: dict[str, dict[str, Any]] = {}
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

    manifest_counts = rows[0].get("record_counts", {})
    if manifest_counts.get("reflected_type") != len(types):
        fail("Manifest reflected_type count mismatch")
    if manifest_counts.get("reflected_field") != len(fields):
        fail("Manifest reflected_field count mismatch")
    return {
        "records": len(rows),
        "types": len(types),
        "fields": len(fields),
        "partial_rows": sum(1 for row in rows[1:] if row.get("row_status") != "OK"),
        "unique_type_addresses": len(types),
        "unique_field_addresses": len(fields),
    }


def verify_catalog_gzip(path: Path, expected_records: int) -> dict[str, Any]:
    manifest: dict[str, Any] | None = None
    type_addresses: set[str] = set()
    field_addresses: set[str] = set()
    child_references: list[str] = []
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
                partial_rows += int(row.get("row_status") != "OK")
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
    counts = manifest.get("record_counts", {})
    if counts.get("reflected_type") != len(type_addresses):
        fail("Manifest reflected_type count mismatch")
    if counts.get("reflected_field") != len(field_addresses):
        fail("Manifest reflected_field count mismatch")
    return {
        "records": record_count,
        "types": len(type_addresses),
        "fields": len(field_addresses),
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
        "row_status": "OK",
        "catalog_record_index": 2,
    }
    checked = validate_catalog_rows([manifest, type_row, field_row])
    if checked["types"] != 1 or checked["fields"] != 1:
        fail("catalog semantic integrity self-test failed")

    print("U5_SELF_TEST_CLASSIFIER_EXACT_ALLOWLIST=PASS")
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
        "REFLECTION_SCOPE=TYPE_OBJECTS_AND_PRIMARY_CHILDPROPERTIES_FFIELD_CHAINS",
        "NESTED_FFIELD_MATERIALIZATION=NOT_YET_IMPLEMENTED",
        "PROPERTY_LINK_GRAPH_AUDIT=NOT_YET_IMPLEMENTED",
        "U5_ACCEPTANCE=NOT_CLAIMED",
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
            fields, chains, field_summary = collect_fields(space, objects, groups, fname)

            path_cache: dict[int, tuple[str, str]] = {}
            type_counts = {key: len(groups[key]) for key in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION")}
            chain_counts = collections.Counter(info["status"] for info in chains.values())
            field_partial_count = sum(
                1 for record in fields.values()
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
                    fields[address]["raw_extension"] is None
                    or fields[address]["field"]["name"] is None
                    or fields[address]["field"]["class_name"] is None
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
                    "reflected_field": len(fields),
                },
                "validation_summary": {
                    "registry_type_objects": registry_verification,
                    "field_scan": field_summary,
                    "chain_status_counts": dict(chain_counts),
                    "partial_rows": all_partial,
                },
                "confidence_policy": (
                    "Observed relationships are serialized with evidence and raw bytes. "
                    "Unproven scalar, pointer and layout meanings remain candidates."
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
                            fields,
                            chains,
                            path_cache,
                        )
                        row["source_category"] = category
                        row["chain_status"] = chain_status
                        row["chain_complete"] = chain_status in ("NULL_HEAD", "NULL_TERMINATED")
                        yield row
                for address in sorted(fields):
                    yield serialize_field(
                        address, fields[address], objects, fields, space, path_cache
                    )

            output_partial = Path(str(output_path) + ".partial")
            written_records = write_catalog(output_partial, iter_catalog_rows())
            expected_records = 1 + sum(type_counts.values()) + len(fields)
            if written_records != expected_records:
                fail(f"Catalog write count mismatch: {written_records} != {expected_records}")
            readback = verify_catalog_gzip(output_partial, expected_records)
            catalog_sha256 = registry_exporter.sha256_file(output_partial)
            catalog_bytes = output_partial.stat().st_size
            core.verify_unchanged()
            os.replace(output_partial, output_path)

            integrity_status = "PASS"
            completeness_status = "PASS" if readback["partial_rows"] == 0 else "PARTIAL"
            u5_status = "BASELINE_ONLY"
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
                f"UNIQUE_FFIELD_RECORDS={len(fields)}",
                f"FIELD_HEAD_COUNTS={field_summary['head_counts']!r}",
                f"FIELD_CHAIN_STATUS_COUNTS={field_summary['chain_status_counts']!r}",
                f"FNAME_CACHE_ENTRIES={field_summary['fname_cache_entries']}",
                f"FFIELDCLASS_DESCRIPTOR_ENTRIES={field_summary['fieldclass_descriptor_entries']}",
                f"FIELDS_WITH_EXTENSION_READ_FAILURE={field_summary['fields_with_extension_read_failure']}",
                f"FIELDS_WITH_NAME_DECODE_FAILURE={field_summary['fields_with_name_decode_failure']}",
                f"FIELDS_WITH_CLASS_DECODE_FAILURE={field_summary['fields_with_class_decode_failure']}",
                "",
                "CATALOG VALIDATION",
                f"CATALOG_RECORDS={readback['records']}",
                f"CATALOG_TYPES={readback['types']}",
                f"CATALOG_FIELDS={readback['fields']}",
                f"CATALOG_PARTIAL_ROWS={readback['partial_rows']}",
                f"UNIQUE_TYPE_ADDRESSES={readback['unique_type_addresses']}",
                f"UNIQUE_FIELD_ADDRESSES={readback['unique_field_addresses']}",
                "CATALOG_JSONL_GZIP_READBACK=PASS",
                f"BASELINE_CATALOG_INTEGRITY={integrity_status}",
                f"CATALOG_COMPLETENESS={completeness_status}",
                "NESTED_FFIELD_MATERIALIZATION=NOT_YET_IMPLEMENTED",
                "PROPERTY_LINK_GRAPH_AUDIT=NOT_YET_IMPLEMENTED",
                "U5_ACCEPTANCE=NOT_CLAIMED",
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
            return lines, 2 if upload_requires_approval else 0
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
