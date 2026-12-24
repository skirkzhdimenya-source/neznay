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

import build_detector
import uobject_fname_scanner as scanner
import uobject_registry_exporter as registry_exporter
import reflection_engine as reflection
from core_reader import CoreFile

PROJECT_ROOT = Path(__file__).resolve().parents[4]
DATASET_DIR = PROJECT_ROOT / "archive" / "data"
REPORT_DIR = PROJECT_ROOT / "archive" / "reports" / "probes"
INVENTORY_SCHEMA = "silverpalace_uenum_inventory/v1"
UENUM_CLASS_NAMES = {"Enum", "UserDefinedEnum"}
CPP_FORM_NAMES = {0: "Regular", 1: "Namespaced", 2: "EnumClass"}
MAX_CPP_TYPE_UNITS = 4096
MAX_CPP_TYPE_CAPACITY = 65536
MAX_ENUM_ENTRIES = 4096
MAX_ENUM_ARRAY_CAPACITY = 65536
MAX_ENUM_ARRAY_BYTES = 16 * 1024 * 1024
GZIP_LEVEL = 1


class InventoryError(RuntimeError):
    pass


def fail(message: str) -> None:
    raise InventoryError(message)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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


def parse_tarray_header(raw: bytes, offset: int = 0) -> dict[str, int] | None:
    if offset < 0 or offset + 16 > len(raw):
        return None
    data, num, maximum = struct.unpack_from("<QII", raw, offset)
    return {"data": data, "num": num, "max": maximum}


def render_fname_display_name_candidate(base_name: str, internal_number: int) -> str:
    if internal_number == 0:
        return base_name
    return f"{base_name}_{internal_number - 1}"


def decode_cpp_type(
    space: Any,
    data_pointer: int,
    num: int,
    maximum: int,
) -> dict[str, Any]:
    result = {
        "status": "NOT_TESTED",
        "value": None,
        "raw_hex": None,
        "read_bytes": 0,
    }
    if data_pointer == 0:
        result["status"] = "NULL_DATA_POINTER"
        return result
    if num <= 0:
        result["status"] = "EMPTY_STRING"
        return result
    if num > maximum:
        result["status"] = "NUM_EXCEEDS_MAX"
        return result
    if num > MAX_CPP_TYPE_UNITS or maximum > MAX_CPP_TYPE_CAPACITY:
        result["status"] = "COUNT_GUARD"
        return result
    target_status = scanner.classify(space, data_pointer)
    if target_status != "FILE_BACKED":
        result["status"] = "DATA_POINTER_" + target_status
        return result
    raw, read_result = registry_exporter.read_exact(space, data_pointer, num * 2)
    if raw is None:
        result["status"] = "READ_" + read_result.status
        return result
    result["raw_hex"] = raw.hex()
    result["read_bytes"] = len(raw)
    try:
        text = raw.decode("utf-16le", errors="strict")
    except UnicodeDecodeError:
        result["status"] = "UTF16_DECODE_FAILED"
        return result
    if not text.endswith("\x00") or "\x00" in text[:-1]:
        result["status"] = "UTF16_TERMINATOR_INVALID"
        return result
    value = text[:-1]
    if not value or any(not (character.isprintable() or character in "\t\r\n") for character in value):
        result["status"] = "UTF16_TEXT_NOT_PRINTABLE"
        return result
    result["status"] = "DECODED_UTF16"
    result["value"] = value
    return result


def decode_raw_fname_entry(raw_hex: str) -> dict[str, Any]:
    try:
        raw = bytes.fromhex(raw_hex)
    except ValueError:
        return {"status": "INVALID_HEX"}
    if len(raw) < 2:
        return {"status": "SHORT_HEADER"}
    header = int.from_bytes(raw[:2], "little")
    wide = bool(header & 1)
    length = header >> 6
    payload = raw[2:]
    expected_size = length * (2 if wide else 1)
    if length <= 0 or len(payload) != expected_size:
        return {
            "status": "SIZE_MISMATCH",
            "header": header,
            "wide": wide,
            "length": length,
            "payload_bytes": len(payload),
            "expected_payload_bytes": expected_size,
        }
    try:
        value = payload.decode("utf-16le" if wide else "utf-8", errors="strict")
    except UnicodeDecodeError:
        return {"status": "DECODE_FAILED", "header": header}
    return {
        "status": "OK",
        "header": header,
        "wide": wide,
        "length": length,
        "value": value,
    }


def decode_pair_array(
    raw: bytes,
    count: int,
    resolver: Any,
) -> dict[str, Any]:
    if count < 0 or len(raw) != count * 16:
        return {"status": "SIZE_MISMATCH", "entries": [], "all_names_valid": False}
    entries = []
    statuses: collections.Counter[str] = collections.Counter()
    values = []
    for index in range(count):
        entry_id, number = struct.unpack_from("<II", raw, index * 16)
        value = struct.unpack_from("<q", raw, index * 16 + 8)[0]
        decoded = resolver(entry_id)
        name_status = decoded.get("decode_status", "MISSING_STATUS")
        name = decoded.get("base_name")
        statuses[name_status] += 1
        values.append(value)
        item = {
            "index": index,
            "entry_id": entry_id,
            "fname_number_raw": number,
            "name_status": name_status,
            "name": name,
            "fname_block_index": decoded.get("block_index"),
            "fname_offset_bytes": decoded.get("offset_bytes"),
            "fname_raw_entry_hex": decoded.get("raw_entry_hex"),
            "value_signed": value,
            "value_hex": f"0x{(value & 0xFFFFFFFFFFFFFFFF):016X}",
            "raw_pair_bytes_hex": raw[index * 16:(index + 1) * 16].hex(),
        }
        if name_status == "OK" and isinstance(name, str) and name:
            item["fname_display_name_candidate"] = render_fname_display_name_candidate(name, number)
            item["fname_display_suffix_candidate"] = None if number == 0 else number - 1
        entries.append(item)
    all_names_valid = (
        len(entries) == count
        and statuses.get("OK", 0) == count
        and all(
            isinstance(item["name"], str)
            and bool(item["name"])
            and all(character.isprintable() or character in "\t\r\n" for character in item["name"])
            for item in entries
        )
    )
    distinct_values = len(set(values))
    return {
        "status": "ALL_PAIR_NAMES_VALID" if all_names_valid else "PAIR_NAMES_PARTIAL_OR_INVALID",
        "all_names_valid": all_names_valid,
        "name_status_counts": dict(sorted(statuses.items())),
        "entries": entries,
        "value_count": len(values),
        "value_unique_count": distinct_values,
        "value_duplicate_occurrences": len(values) - distinct_values,
        "value_min": min(values) if values else None,
        "value_max": max(values) if values else None,
        "all_values_int32": all(-(1 << 31) <= value < (1 << 31) for value in values),
        "values_sequential_zero_based": values == list(range(count)),
    }


def decode_enum_pairs(
    space: Any,
    data_pointer: int,
    num: int,
    maximum: int,
    fname: dict[str, Any],
    name_cache: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    result = {
        "status": "NOT_TESTED",
        "entries": [],
        "all_names_valid": False,
        "data_pointer_status": scanner.classify(space, data_pointer) if data_pointer else "NULL",
    }
    if data_pointer == 0 and num == 0:
        result["status"] = "EMPTY_ARRAY"
        return result
    if num == 0:
        result["status"] = "EMPTY_ARRAY"
        return result
    if num > maximum:
        result["status"] = "NUM_EXCEEDS_MAX"
        return result
    if maximum > MAX_ENUM_ARRAY_CAPACITY or num > MAX_ENUM_ENTRIES:
        result["status"] = "ARRAY_CAPACITY_GUARD"
        return result
    if num * 16 > MAX_ENUM_ARRAY_BYTES:
        result["status"] = "ARRAY_SIZE_GUARD"
        return result
    if data_pointer == 0:
        result["status"] = "NULL_DATA_POINTER"
        return result
    if result["data_pointer_status"] != "FILE_BACKED":
        result["status"] = "DATA_POINTER_" + result["data_pointer_status"]
        return result
    raw, read_result = registry_exporter.read_exact(space, data_pointer, num * 16)
    if raw is None:
        result["status"] = "ARRAY_READ_" + read_result.status
        return result

    def resolve(entry_id: int) -> dict[str, Any]:
        return registry_exporter.resolve_name(space, fname, entry_id, name_cache)

    decoded = decode_pair_array(raw, num, resolve)
    result.update(decoded)
    return result


def verify_enum_registry_item(
    space: Any,
    node: dict[str, Any],
    array: dict[str, Any],
) -> dict[str, Any]:
    row = node["row"]
    object_value = row["object"]
    raw, result = registry_exporter.read_exact(space, node["va"], scanner.OBJECT_HEADER_SIZE)
    if raw is None:
        fail(f"UENUM_OBJECT_HEADER_READ_FAILED index={node['index']} status={result.status}")
    if raw.hex() != node["raw_header_hex"]:
        fail(f"UENUM_OBJECT_HEADER_REGISTRY_MISMATCH index={node['index']}")
    internal_index = struct.unpack_from("<i", raw, 0x0C)[0]
    class_pointer = struct.unpack_from("<Q", raw, 0x10)[0]
    fname_entry_id = struct.unpack_from("<I", raw, 0x18)[0]
    outer_pointer = struct.unpack_from("<Q", raw, 0x20)[0]
    object_flags = struct.unpack_from("<I", raw, 0x08)[0]
    if internal_index != node["index"]:
        fail(f"UENUM_INTERNAL_INDEX_MISMATCH index={node['index']} observed={internal_index}")
    if class_pointer != node["class_va"]:
        fail(f"UENUM_CLASS_POINTER_MISMATCH index={node['index']}")
    if fname_entry_id != int(object_value.get("fname_entry_id", -1)):
        fail(f"UENUM_FNAME_ENTRY_ID_MISMATCH index={node['index']}")
    if outer_pointer != node["outer_va"]:
        fail(f"UENUM_OUTER_POINTER_MISMATCH index={node['index']}")
    if object_flags != int(object_value.get("object_flags", -1)):
        fail(f"UENUM_OBJECT_FLAGS_MISMATCH index={node['index']}")

    chunk_index = node["index"] // array["chunk_size"]
    local_index = node["index"] % array["chunk_size"]
    if chunk_index >= len(array["chunks"]):
        fail(f"UENUM_REGISTRY_INDEX_OUTSIDE_CHUNKS index={node['index']}")
    item_va = array["chunks"][chunk_index] + local_index * array["item_stride"]
    item_raw, item_result = registry_exporter.read_exact(space, item_va, array["item_stride"])
    if item_raw is None:
        fail(f"UENUM_FUOBJECTITEM_READ_FAILED index={node['index']} status={item_result.status}")
    object_pointer = struct.unpack_from("<Q", item_raw, array["item_pointer_offset"])[0]
    if object_pointer != node["va"]:
        fail(f"UENUM_FUOBJECTITEM_POINTER_MISMATCH index={node['index']}")
    return {
        "status": "VERIFIED",
        "registry_index": node["index"],
        "item_va": f"0x{item_va:X}",
        "object_va": f"0x{node['va']:X}",
        "class_va": f"0x{node['class_va']:X}",
        "raw_header_hex": raw.hex(),
        "item_raw_hex": item_raw.hex(),
        "item_stride": array["item_stride"],
        "item_pointer_offset": array["item_pointer_offset"],
    }


def read_enum_record(
    space: Any,
    node: dict[str, Any],
    fname: dict[str, Any],
    name_cache: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    raw, read_result = registry_exporter.read_exact(space, node["va"] + 0x30, 0x30)
    if raw is None:
        fail(f"UENUM_TAIL_READ_FAILED index={node['index']} status={read_result.status}")
    cpp_pointer, cpp_num, cpp_max = struct.unpack_from("<QII", raw, 0)
    names_pointer, names_num, names_max = struct.unpack_from("<QII", raw, 0x10)
    cpp_type = decode_cpp_type(space, cpp_pointer, cpp_num, cpp_max)
    pairs = decode_enum_pairs(space, names_pointer, names_num, names_max, fname, name_cache)
    cpp_form_raw = struct.unpack_from("<I", raw, 0x20)[0]
    enum_flags_raw = struct.unpack_from("<I", raw, 0x24)[0]
    display_name_fn_raw = struct.unpack_from("<Q", raw, 0x28)[0]
    registry_row = node["row"]
    object_value = registry_row["object"]
    fname_number_raw = int(object_value.get("fname_word1_raw", 0))
    enum_fname = registry_exporter.resolve_name(
        space, fname, int(object_value.get("fname_entry_id", -1)), name_cache
    )
    if enum_fname.get("decode_status") != "OK" or enum_fname.get("base_name") != node["name"]:
        fail(f"UENUM_OBJECT_FNAME_CORE_MISMATCH index={node['index']}")
    return {
        "record_type": "uenum",
        "enum": node["name"],
        "enum_display_name_candidate": render_fname_display_name_candidate(node["name"], fname_number_raw),
        "enum_fname_decode_status": enum_fname.get("decode_status"),
        "enum_fname_raw_entry_hex": enum_fname.get("raw_entry_hex"),
        "enum_fname_block_index": enum_fname.get("block_index"),
        "enum_fname_offset_bytes": enum_fname.get("offset_bytes"),
        "class": node["class_type"],
        "registry_index": node["index"],
        "object_va": f"0x{node['va']:X}",
        "class_va": f"0x{node['class_va']:X}",
        "outer_va": f"0x{node['outer_va']:X}" if node["outer_va"] else None,
        "object_flags": int(object_value.get("object_flags", 0)),
        "fname_entry_id": int(object_value.get("fname_entry_id", -1)),
        "fname_number_raw": fname_number_raw,
        "is_cdo_candidate": bool(int(object_value.get("object_flags", 0)) & 0x10),
        "cpp_type": cpp_type["value"],
        "cpp_type_status": cpp_type["status"],
        "cpp_type_header": {"data": f"0x{cpp_pointer:X}", "num": cpp_num, "max": cpp_max},
        "cpp_type_raw_hex": cpp_type["raw_hex"],
        "cpp_type_object_name_match": (
            cpp_type["value"] == node["name"] if cpp_type["value"] is not None else None
        ),
        "cpp_form": CPP_FORM_NAMES.get(cpp_form_raw),
        "cpp_form_raw": cpp_form_raw,
        "cpp_form_status": "DECODED_CANDIDATE" if cpp_form_raw in CPP_FORM_NAMES else "UNKNOWN_RAW",
        "enum_flags_candidate_raw": enum_flags_raw,
        "enum_display_name_fn_candidate_raw": f"0x{display_name_fn_raw:X}",
        "names_array_header": {
            "data": f"0x{names_pointer:X}",
            "num": names_num,
            "max": names_max,
        },
        "names_array_num": names_num,
        "names_array_max": names_max,
        "pair_array_status": pairs["status"],
        "pair_array_data_pointer_status": pairs.get("data_pointer_status"),
        "entries": pairs["entries"],
        "pair_array_validation": {
            "all_names_valid": pairs.get("all_names_valid", False),
            "name_status_counts": pairs.get("name_status_counts", {}),
            "value_count": pairs.get("value_count", 0),
            "value_unique_count": pairs.get("value_unique_count", 0),
            "value_duplicate_occurrences": pairs.get("value_duplicate_occurrences", 0),
            "value_min": pairs.get("value_min"),
            "value_max": pairs.get("value_max"),
            "all_values_int32": pairs.get("all_values_int32"),
            "values_sequential_zero_based": pairs.get("values_sequential_zero_based"),
        },
        "raw_enum_tail_0x30_to_0x5F_hex": raw.hex(),
        "enum_numeric_values_semantics": "RAW_SIGNED_INT64_OBSERVATIONS_ONLY",
        "fname_number_semantics": "RAW_SECOND_FNAME_WORD; DISPLAY_SUFFIX_IS_CANDIDATE",
        "member_names_and_offsets": "CANDIDATE_OR_UNKNOWN_NOT_PROMOTED",
    }


def write_inventory(path: Path, manifest: dict[str, Any], rows: list[dict[str, Any]]) -> int:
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
            for index, row in enumerate([manifest, *rows]):
                record = dict(row)
                record["catalog_record_index"] = index
                encoded = (
                    json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
                ).encode("utf-8")
                compressed.write(encoded)
                count += 1
    return count


def enum_tail_matches_record(row: dict[str, Any]) -> bool:
    try:
        raw = bytes.fromhex(row.get("raw_enum_tail_0x30_to_0x5F_hex") or "")
        if len(raw) != 0x30:
            return False
        cpp_pointer, cpp_num, cpp_max = struct.unpack_from("<QII", raw, 0)
        names_pointer, names_num, names_max = struct.unpack_from("<QII", raw, 0x10)
        cpp_form_raw, enum_flags_raw = struct.unpack_from("<II", raw, 0x20)
        display_pointer = struct.unpack_from("<Q", raw, 0x28)[0]
        cpp_header = row.get("cpp_type_header") or {}
        names_header = row.get("names_array_header") or {}
        return (
            cpp_header.get("data") == f"0x{cpp_pointer:X}"
            and cpp_header.get("num") == cpp_num
            and cpp_header.get("max") == cpp_max
            and names_header.get("data") == f"0x{names_pointer:X}"
            and names_header.get("num") == names_num
            and names_header.get("max") == names_max
            and row.get("names_array_num") == names_num
            and row.get("names_array_max") == names_max
            and row.get("cpp_form_raw") == cpp_form_raw
            and row.get("enum_flags_candidate_raw") == enum_flags_raw
            and row.get("enum_display_name_fn_candidate_raw") == f"0x{display_pointer:X}"
        )
    except (TypeError, ValueError, struct.error):
        return False


def verify_inventory(path: Path, expected_count: int, build_version: str) -> dict[str, Any]:
    manifest = None
    names = set()
    registry_indices = set()
    object_addresses = set()
    class_counts: collections.Counter[str] = collections.Counter()
    cpp_status_counts: collections.Counter[str] = collections.Counter()
    pair_status_counts: collections.Counter[str] = collections.Counter()
    row_layouts: list[tuple[Any, Any, Any]] = []
    entry_count = 0
    row_count = 0
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        for expected_index, line in enumerate(handle):
            if not line.endswith("\n"):
                fail(f"UENUM_INVENTORY_MISSING_NEWLINE index={expected_index}")
            row = json.loads(line)
            if row.get("catalog_record_index") != expected_index:
                fail(f"UENUM_INVENTORY_INDEX_MISMATCH expected={expected_index}")
            if expected_index == 0:
                if row.get("record_type") != "uenum_inventory_manifest":
                    fail("UENUM_INVENTORY_MANIFEST_MISSING")
                if row.get("schema") != INVENTORY_SCHEMA:
                    fail("UENUM_INVENTORY_SCHEMA_MISMATCH")
                if row.get("build_identity", {}).get("content_build_version") != build_version:
                    fail("UENUM_INVENTORY_BUILD_VERSION_MISMATCH")
                manifest = row
                continue
            if row.get("record_type") != "uenum":
                fail(f"UENUM_INVENTORY_UNEXPECTED_RECORD_TYPE index={expected_index}")
            row_layouts.append((
                row.get("item_stride"),
                row.get("item_pointer_offset"),
                row.get("registry_chunk_size"),
            ))
            name = row.get("enum")
            registry_index = row.get("registry_index")
            object_address = row.get("object_va")
            enum_fname_hex = row.get("enum_fname_raw_entry_hex")
            if row.get("enum_fname_decode_status") != "OK" or not isinstance(enum_fname_hex, str):
                fail(f"UENUM_INVENTORY_OBJECT_FNAME_EVIDENCE_MISSING={name!r}")
            enum_fname = decode_raw_fname_entry(enum_fname_hex)
            if enum_fname.get("status") != "OK" or enum_fname.get("value") != name:
                fail(f"UENUM_INVENTORY_OBJECT_FNAME_RAW_MISMATCH={name!r}")
            expected_enum_display = render_fname_display_name_candidate(name, row.get("fname_number_raw", -1))
            if row.get("enum_display_name_candidate") != expected_enum_display:
                fail(f"UENUM_INVENTORY_OBJECT_FNAME_DISPLAY_CANDIDATE_MISMATCH={name!r}")
            enum_class = row.get("class")
            cpp_type_status = row.get("cpp_type_status")
            pair_status = row.get("pair_array_status")
            if enum_class not in UENUM_CLASS_NAMES:
                fail(f"UENUM_INVENTORY_INVALID_CLASS={enum_class!r}")
            if not isinstance(cpp_type_status, str) or not cpp_type_status:
                fail(f"UENUM_INVENTORY_CPP_TYPE_STATUS_MISSING={name!r}")
            if pair_status not in {"ALL_PAIR_NAMES_VALID", "EMPTY_ARRAY"}:
                fail(f"UENUM_INVENTORY_PAIR_ARRAY_NOT_VALID={name}:{pair_status}")
            class_counts[enum_class] += 1
            cpp_status_counts[cpp_type_status] += 1
            pair_status_counts[pair_status] += 1
            if row.get("registry_item_verification") != "VERIFIED":
                fail(f"UENUM_INVENTORY_REGISTRY_RECIPROCITY_MISSING={name!r}")
            if not enum_tail_matches_record(row):
                fail(f"UENUM_INVENTORY_RAW_TAIL_FIELD_MISMATCH={name!r}")
            cpp_header = row.get("cpp_type_header") or {}
            cpp_num = cpp_header.get("num")
            if cpp_type_status == "DECODED_UTF16":
                try:
                    cpp_raw = bytes.fromhex(row.get("cpp_type_raw_hex") or "")
                    cpp_text = cpp_raw.decode("utf-16le", errors="strict")
                except (ValueError, UnicodeDecodeError):
                    fail(f"UENUM_INVENTORY_CPP_TYPE_RAW_INVALID={name!r}")
                if (
                    not isinstance(cpp_num, int)
                    or len(cpp_raw) != cpp_num * 2
                    or not cpp_text.endswith("\x00")
                    or cpp_text[:-1] != row.get("cpp_type")
                ):
                    fail(f"UENUM_INVENTORY_CPP_TYPE_RAW_MISMATCH={name!r}")
            elif row.get("cpp_type") is not None or row.get("cpp_type_raw_hex") is not None:
                fail(f"UENUM_INVENTORY_CPP_TYPE_STATUS_VALUE_MISMATCH={name!r}")
            try:
                header_raw = bytes.fromhex(row.get("registry_object_header_raw_hex") or "")
                item_raw = bytes.fromhex(row.get("fuobject_item_raw_hex") or "")
            except ValueError:
                fail(f"UENUM_INVENTORY_REGISTRY_RAW_BYTES_INVALID={name!r}")
            if len(header_raw) != scanner.OBJECT_HEADER_SIZE:
                fail(f"UENUM_INVENTORY_REGISTRY_HEADER_SIZE_INVALID={name!r}")
            item_stride = row.get("item_stride")
            item_pointer_offset = row.get("item_pointer_offset")
            if not isinstance(item_stride, int) or len(item_raw) != item_stride:
                fail(f"UENUM_INVENTORY_FUOBJECT_ITEM_SIZE_INVALID={name!r}")
            if not isinstance(item_pointer_offset, int) or item_pointer_offset < 0 or item_pointer_offset + 8 > item_stride:
                fail(f"UENUM_INVENTORY_FUOBJECT_POINTER_OFFSET_INVALID={name!r}")
            object_va = int(object_address, 16) if isinstance(object_address, str) else -1
            class_va = int(row.get("class_va", "0"), 16)
            if struct.unpack_from("<i", header_raw, 0x0C)[0] != registry_index:
                fail(f"UENUM_INVENTORY_REGISTRY_HEADER_INDEX_MISMATCH={name!r}")
            if struct.unpack_from("<I", header_raw, 0x08)[0] != row.get("object_flags"):
                fail(f"UENUM_INVENTORY_REGISTRY_HEADER_FLAGS_MISMATCH={name!r}")
            if struct.unpack_from("<Q", header_raw, 0x10)[0] != class_va:
                fail(f"UENUM_INVENTORY_REGISTRY_HEADER_CLASS_MISMATCH={name!r}")
            if struct.unpack_from("<I", header_raw, 0x18)[0] != row.get("fname_entry_id"):
                fail(f"UENUM_INVENTORY_REGISTRY_HEADER_FNAME_ID_MISMATCH={name!r}")
            if struct.unpack_from("<I", header_raw, 0x1C)[0] != row.get("fname_number_raw"):
                fail(f"UENUM_INVENTORY_REGISTRY_HEADER_FNAME_NUMBER_MISMATCH={name!r}")
            try:
                outer_va = int(str(row.get("outer_va") or "0"), 16)
            except ValueError:
                fail(f"UENUM_INVENTORY_OUTER_POINTER_INVALID={name!r}")
            if struct.unpack_from("<Q", header_raw, 0x20)[0] != outer_va:
                fail(f"UENUM_INVENTORY_REGISTRY_HEADER_OUTER_MISMATCH={name!r}")
            if struct.unpack_from("<Q", item_raw, item_pointer_offset)[0] != object_va:
                fail(f"UENUM_INVENTORY_FUOBJECT_POINTER_MISMATCH={name!r}")
            if not isinstance(name, str) or not name:
                fail(f"UENUM_INVENTORY_INVALID_NAME={name!r}")
            if not isinstance(registry_index, int) or registry_index in registry_indices:
                fail(f"UENUM_INVENTORY_DUPLICATE_OR_INVALID_INDEX={registry_index!r}")
            if not isinstance(object_address, str) or not object_address or object_address in object_addresses:
                fail(f"UENUM_INVENTORY_DUPLICATE_OR_INVALID_OBJECT_ADDRESS={object_address!r}")
            if row.get("pair_array_status") == "ALL_PAIR_NAMES_VALID":
                entries = row.get("entries")
                if not isinstance(entries, list) or len(entries) != row.get("names_array_num"):
                    fail(f"UENUM_INVENTORY_ENTRY_COUNT_MISMATCH={name}")
                for entry_index, entry in enumerate(entries):
                    if entry.get("index") != entry_index or not isinstance(entry.get("value_signed"), int):
                        fail(f"UENUM_INVENTORY_ENTRY_INVALID={name}:{entry_index}")
                    fname_raw_hex = entry.get("fname_raw_entry_hex")
                    if not isinstance(fname_raw_hex, str) or not fname_raw_hex:
                        fail(f"UENUM_INVENTORY_RAW_FNAME_ENTRY_MISSING={name}:{entry_index}")
                    fname_decoded = decode_raw_fname_entry(fname_raw_hex)
                    if fname_decoded.get("status") != "OK":
                        fail(f"UENUM_INVENTORY_RAW_FNAME_ENTRY_INVALID={name}:{entry_index}")
                    if fname_decoded.get("value") != entry.get("name"):
                        fail(f"UENUM_INVENTORY_RAW_FNAME_NAME_MISMATCH={name}:{entry_index}")
                    raw_hex = entry.get("raw_pair_bytes_hex")
                    if not isinstance(raw_hex, str) or len(raw_hex) != 32:
                        fail(f"UENUM_INVENTORY_RAW_PAIR_MISSING={name}:{entry_index}")
                    try:
                        raw_pair = bytes.fromhex(raw_hex)
                    except ValueError:
                        fail(f"UENUM_INVENTORY_RAW_PAIR_HEX_INVALID={name}:{entry_index}")
                    entry_id = entry.get("entry_id")
                    number = entry.get("fname_number_raw")
                    value = entry.get("value_signed")
                    if not isinstance(entry_id, int) or not isinstance(number, int) or not isinstance(value, int):
                        fail(f"UENUM_INVENTORY_RAW_PAIR_VALUES_INVALID={name}:{entry_index}")
                    if (
                        int.from_bytes(raw_pair[0:4], "little") != entry_id
                        or int.from_bytes(raw_pair[4:8], "little") != number
                        or int.from_bytes(raw_pair[8:16], "little", signed=True) != value
                    ):
                        fail(f"UENUM_INVENTORY_RAW_PAIR_DECODE_MISMATCH={name}:{entry_index}")
                    if entry.get("value_hex") != f"0x{(value & 0xFFFFFFFFFFFFFFFF):016X}":
                        fail(f"UENUM_INVENTORY_VALUE_HEX_MISMATCH={name}:{entry_index}")
                    if entry.get("fname_display_name_candidate") != render_fname_display_name_candidate(
                        entry.get("name") or "", number
                    ):
                        fail(f"UENUM_INVENTORY_FNAME_DISPLAY_CANDIDATE_MISMATCH={name}:{entry_index}")
                entry_count += len(entries)
            elif row.get("pair_array_status") == "EMPTY_ARRAY":
                if row.get("names_array_num") != 0 or row.get("entries"):
                    fail(f"UENUM_INVENTORY_EMPTY_ARRAY_CONTRACT={name}")
            else:
                fail(f"UENUM_INVENTORY_PAIR_ARRAY_NOT_VALID={name}:{row.get('pair_array_status')}")
            names.add(name.casefold())
            registry_indices.add(registry_index)
            object_addresses.add(object_address)
            row_count += 1
    if row_count != expected_count:
        fail(f"UENUM_INVENTORY_ROW_COUNT_MISMATCH={row_count}!={expected_count}")
    if manifest is None or manifest.get("record_counts", {}).get("uenum") != row_count:
        fail("UENUM_INVENTORY_MANIFEST_COUNT_MISMATCH")
    if manifest.get("record_counts", {}).get("entries") != entry_count:
        fail("UENUM_INVENTORY_MANIFEST_ENTRY_COUNT_MISMATCH")
    summary = manifest.get("validation_summary") or {}
    item_stride = summary.get("fuobject_item_stride")
    item_pointer_offset = summary.get("fuobject_item_pointer_offset")
    chunk_size = summary.get("registry_chunk_size")
    if not valid_fuobject_layout(item_stride, item_pointer_offset, chunk_size):
        fail("UENUM_INVENTORY_MANIFEST_FUOBJECT_LAYOUT_INVALID")
    if any(layout != (item_stride, item_pointer_offset, chunk_size) for layout in row_layouts):
        fail("UENUM_INVENTORY_ROW_FUOBJECT_LAYOUT_MISMATCH")
    for key, observed in (
        ("registry_header_and_item_verified", row_count),
        ("fuobject_item_stride", item_stride),
        ("fuobject_item_pointer_offset", item_pointer_offset),
        ("registry_chunk_size", chunk_size),
        ("class_counts", dict(sorted(class_counts.items()))),
        ("cpp_type_status_counts", dict(sorted(cpp_status_counts.items()))),
        ("pair_array_status_counts", dict(sorted(pair_status_counts.items()))),
        ("core_read_failures", 0),
    ):
        if summary.get(key) != observed:
            fail(f"UENUM_INVENTORY_MANIFEST_SUMMARY_MISMATCH_{key}")
    return {
        "records": row_count,
        "entries": entry_count,
        "unique_names_casefold": len(names),
        "unique_registry_indices": len(registry_indices),
        "unique_object_addresses": len(object_addresses),
        "duplicate_enum_name_rows": row_count - len(names),
    }


def self_test() -> None:
    header = bytearray(0x30)
    struct.pack_into("<QII", header, 0x00, 0x1000, 5, 8)
    struct.pack_into("<QII", header, 0x10, 0x2000, 2, 4)
    struct.pack_into("<I", header, 0x20, 2)
    if parse_tarray_header(bytes(header), 0x10) != {"data": 0x2000, "num": 2, "max": 4}:
        fail("SELF_TEST_TARRAY_HEADER_FAILED")
    if render_fname_display_name_candidate("Alpha", 0) != "Alpha":
        fail("SELF_TEST_FNAME_NUMBER_ZERO_FAILED")
    if render_fname_display_name_candidate("Alpha", 1) != "Alpha_0":
        fail("SELF_TEST_FNAME_NUMBER_ONE_FAILED")
    if render_fname_display_name_candidate("Alpha", 257) != "Alpha_256":
        fail("SELF_TEST_FNAME_NUMBER_257_FAILED")
    if decode_raw_fname_entry("400041") != {
        "status": "OK", "header": 0x40, "wide": False, "length": 1, "value": "A"
    }:
        fail("SELF_TEST_RAW_NARROW_FNAME_ENTRY_FAILED")
    if decode_raw_fname_entry("41004200") != {
        "status": "OK", "header": 0x41, "wide": True, "length": 1, "value": "B"
    }:
        fail("SELF_TEST_RAW_WIDE_FNAME_ENTRY_FAILED")
    if decode_raw_fname_entry("40004100").get("status") != "SIZE_MISMATCH":
        fail("SELF_TEST_RAW_FNAME_ENTRY_SIZE_GUARD_FAILED")
    if not valid_fuobject_layout(0x18, 0, 65536):
        fail("SELF_TEST_FUOBJECT_LAYOUT_ZERO_OFFSET_FAILED")
    if valid_fuobject_layout(0x18, 0x14, 65536):
        fail("SELF_TEST_FUOBJECT_LAYOUT_BOUNDS_FAILED")
    raw = struct.pack("<IIqIIq", 7, 0, 0, 8, 1, -1)
    decoded = decode_pair_array(raw, 2, lambda entry_id: {
        "decode_status": "OK",
        "base_name": {7: "A", 8: "B"}[entry_id],
        "raw_entry_hex": {7: "400041", 8: "400042"}[entry_id],
        "block_index": 0,
        "offset_bytes": entry_id * 2,
    })
    if not decoded["all_names_valid"] or [x["value_signed"] for x in decoded["entries"]] != [0, -1]:
        fail("SELF_TEST_PAIR_DECODER_FAILED")
    if any(len(x["raw_pair_bytes_hex"]) != 32 for x in decoded["entries"]):
        fail("SELF_TEST_RAW_PAIR_PRESERVATION_FAILED")
    if any(not x.get("fname_raw_entry_hex") for x in decoded["entries"]):
        fail("SELF_TEST_RAW_FNAME_PRESERVATION_FAILED")
    invalid = decode_pair_array(raw[:-1], 2, lambda entry_id: {"decode_status": "OK", "base_name": "A"})
    if invalid["status"] != "SIZE_MISMATCH":
        fail("SELF_TEST_PAIR_SIZE_GUARD_FAILED")
    tail = bytearray(0x30)
    struct.pack_into("<QII", tail, 0x00, 0x1000, 2, 4)
    struct.pack_into("<QII", tail, 0x10, 0x2000, 3, 5)
    struct.pack_into("<II", tail, 0x20, 2, 0x1234)
    struct.pack_into("<Q", tail, 0x28, 0x3000)
    tail_row = {
        "raw_enum_tail_0x30_to_0x5F_hex": tail.hex(),
        "cpp_type_header": {"data": "0x1000", "num": 2, "max": 4},
        "names_array_header": {"data": "0x2000", "num": 3, "max": 5},
        "names_array_num": 3,
        "names_array_max": 5,
        "cpp_form_raw": 2,
        "enum_flags_candidate_raw": 0x1234,
        "enum_display_name_fn_candidate_raw": "0x3000",
    }
    if not enum_tail_matches_record(tail_row):
        fail("SELF_TEST_RAW_ENUM_TAIL_CONSISTENCY_FAILED")
    tail_row["names_array_num"] = 4
    if enum_tail_matches_record(tail_row):
        fail("SELF_TEST_RAW_ENUM_TAIL_MISMATCH_GUARD_FAILED")
    print("UENUM_U6_SELF_TEST_TARRAY_HEADER=PASS")
    print("UENUM_U6_SELF_TEST_FNAME_NUMBER_CANDIDATE=PASS")
    print("UENUM_U6_SELF_TEST_RAW_FNAME_ENTRY=PASS")
    print("UENUM_U6_SELF_TEST_FUOBJECT_LAYOUT_ZERO_OFFSET=PASS")
    print("UENUM_U6_SELF_TEST_SIGNED_INT64_AND_RAW_PAIR=PASS")
    print("UENUM_U6_SELF_TEST_PAIR_SIZE_GUARD=PASS")
    print("UENUM_U6_SELF_TEST_RAW_ENUM_TAIL=PASS")
    print("UENUM_U6_SELF_TEST=PASS")


def export_inventory(
    core_path: Path,
    build_version: str,
    profiles_dir: Path,
    output_path: Path,
    report_path: Path,
) -> list[str]:
    started = time.perf_counter()
    for path in (output_path, Path(str(output_path) + ".partial"), report_path, Path(str(report_path) + ".partial")):
        if path.exists():
            fail(f"REFUSING_TO_OVERWRITE={path}")
    profile_dir = profiles_dir.expanduser()
    registry_path: Path | None = None
    lines = [
        "SILVER PALACE UNIVERSAL UENUM INVENTORY EXPORTER — U6",
        "======================================================",
        f"RUN_LOCAL_TIME={datetime.now().astimezone().isoformat(timespec='seconds')}",
        f"CORE_PATH={core_path.expanduser()}",
        f"CONTENT_BUILD_VERSION_INPUT={build_version}",
        "CONTENT_BUILD_VERSION_SOURCE=CLI_SUPPLIED_NOT_READ_FROM_CORE",
        f"INVENTORY_SCHEMA={INVENTORY_SCHEMA}",
        "PAIR_LAYOUT=16_BYTE_TPAIR_FNAME_INT64_CANDIDATE_VALIDATED_IN_CAPTURE",
        "ENUM_VALUE_SEMANTICS=RAW_SIGNED_INT64_OBSERVATIONS_ONLY",
    ]
    try:
        with CoreFile(core_path.expanduser()) as core:
            image, profile, controls, fname, array = registry_exporter.configure_scan(
                core, build_version, profile_dir
            )
            registry_path = (PROJECT_ROOT / profile["registry_dataset"]["path"]).resolve()
            objects, groups, registry_meta = reflection.load_registry_dataset(
                registry_path, array["num_elements"]
            )
            reflection.validate_registry_identity(
                profile, registry_path, registry_meta, array["num_elements"]
            )
            space = core.address_space
            if space is None:
                fail("CORE_ADDRESS_SPACE_UNAVAILABLE")
            enum_nodes = sorted(
                (node for node in objects.values() if node["class_type"] in UENUM_CLASS_NAMES),
                key=lambda node: node["index"],
            )
            if not enum_nodes:
                fail("UENUM_REGISTRY_POPULATION_EMPTY")
            name_cache: dict[int, dict[str, Any]] = {}
            rows = []
            class_counts: collections.Counter[str] = collections.Counter()
            cpp_status_counts: collections.Counter[str] = collections.Counter()
            pair_status_counts: collections.Counter[str] = collections.Counter()
            verified = 0
            pair_entries = 0
            read_failures_before = space.read_failures
            for node in enum_nodes:
                registry_verification = verify_enum_registry_item(space, node, array)
                verified += 1
                row = read_enum_record(space, node, fname, name_cache)
                row["registry_item_verification"] = "VERIFIED"
                row["registry_object_header_raw_hex"] = registry_verification["raw_header_hex"]
                row["fuobject_item_raw_hex"] = registry_verification["item_raw_hex"]
                row["item_stride"] = array["item_stride"]
                row["item_pointer_offset"] = array["item_pointer_offset"]
                row["registry_chunk_size"] = array["chunk_size"]
                rows.append(row)
                class_counts[node["class_type"]] += 1
                cpp_status_counts[row["cpp_type_status"]] += 1
                pair_status_counts[row["pair_array_status"]] += 1
                pair_entries += len(row["entries"])
            read_failures = space.read_failures - read_failures_before
            if read_failures != 0:
                fail(f"UENUM_CORE_READ_FAILURES={read_failures}")
            manifest = {
                "record_type": "uenum_inventory_manifest",
                "schema": INVENTORY_SCHEMA,
                "schema_version": 1,
                "generator": "universal_uenum_inventory.py",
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
                    "resolved_path": str(core_path.expanduser().resolve()),
                    "bytes": core.file_size,
                    "mtime_ns": core.initial_stat.st_mtime_ns if core.initial_stat else None,
                    "read_only": True,
                },
                "source_registry": {
                    **registry_meta,
                    "schema": "uobject_registry_entry/v1",
                },
                "record_counts": {
                    "uenum": len(rows),
                    "entries": pair_entries,
                },
                "validation_summary": {
                    "registry_header_and_item_verified": verified,
                    "fuobject_item_stride": array["item_stride"],
                    "fuobject_item_pointer_offset": array["item_pointer_offset"],
                    "registry_chunk_size": array["chunk_size"],
                    "class_counts": dict(sorted(class_counts.items())),
                    "cpp_type_status_counts": dict(sorted(cpp_status_counts.items())),
                    "pair_array_status_counts": dict(sorted(pair_status_counts.items())),
                    "fname_cache_entries": len(name_cache),
                    "core_read_failures": read_failures,
                },
                "confidence_policy": (
                    "CppType UTF-16 strings and TPair<FName,int64> records are decoded from this "
                    "build's read-only core. Enum values remain raw signed int64 observations; "
                    "UEnum member names, C++ underlying type, EnumFlags and offsets not proven "
                    "by this scan remain candidates or unknown."
                ),
            }
            output_path.parent.mkdir(parents=True, exist_ok=True)
            partial = Path(str(output_path) + ".partial")
            record_count = write_inventory(partial, manifest, rows)
            readback = verify_inventory(partial, len(rows), build_version)
            digest = sha256_file(partial)
            size = partial.stat().st_size
            core.verify_unchanged()
            os.replace(partial, output_path)
            lines.extend([
                "",
                "SOURCE VALIDATION",
                f"CORE_BYTES={core.file_size}",
                f"MAIN_EXECUTABLE_UUID={image['uuid']}",
                f"MAIN_EXECUTABLE_SLIDE=0x{image['slide']:X}",
                f"SELECTED_PROFILE_ID={profile['profile_id']}",
                f"SELECTED_CONTENT_BUILD_VERSION={profile['content_build_version']}",
                f"UOBJECT_NUM_ELEMENTS={array['num_elements']}",
                f"UOBJECT_ITEM_STRIDE=0x{array['item_stride']:X}",
                f"FNAME_REGISTRY_VA=0x{fname['registry']:X}",
                f"FNAME_CURRENT_BLOCK={fname['current_block']}",
                f"FNAME_CURRENT_CURSOR=0x{fname['current_cursor']:X}",
                f"REGISTRY_BYTES={registry_meta['bytes']}",
                f"REGISTRY_SHA256={registry_meta['sha256']}",
                f"REGISTRY_RECORDS={registry_meta['records']}",
                "",
                "UENUM SCAN",
                f"UENUM_OBJECTS={len(rows)}",
                f"UENUM_OBJECT_HEADER_AND_ITEM_VERIFIED={verified}/{len(rows)}",
                f"UENUM_CLASS_COUNTS={dict(sorted(class_counts.items()))}",
                f"CPP_TYPE_STATUS_COUNTS={dict(sorted(cpp_status_counts.items()))}",
                f"PAIR_ARRAY_STATUS_COUNTS={dict(sorted(pair_status_counts.items()))}",
                f"PAIR_ENTRIES_EXPORTED={pair_entries}",
                f"FNAME_CACHE_ENTRIES={len(name_cache)}",
                "PAIR_RECORD_STRIDE=0x10",
                "RAW_PAIR_BYTES_PRESERVED_FOR_EVERY_ENTRY=YES",
                "CPP_TYPE_OFFSET=+0x30_CANDIDATE",
                "NAMES_ARRAY_OFFSET=+0x40_CAPTURE_VALIDATED",
                "CPP_FORM_OFFSET=+0x50_CANDIDATE",
                "ENUM_FLAGS_OFFSET=+0x54_UNKNOWN_CANDIDATE",
                "ENUM_DISPLAY_NAME_FUNCTION_OFFSET=+0x58_UNKNOWN_CANDIDATE",
                "",
                "CATALOG VALIDATION",
                f"INVENTORY_RECORDS={record_count}",
                f"READBACK_UENUM_ROWS={readback['records']}",
                f"READBACK_ENTRIES={readback['entries']}",
                f"UNIQUE_ENUM_NAMES_CASEFOLD={readback['unique_names_casefold']}",
                f"DUPLICATE_ENUM_NAME_ROWS={readback['duplicate_enum_name_rows']}",
                f"UNIQUE_REGISTRY_INDICES={readback['unique_registry_indices']}",
                f"UNIQUE_OBJECT_ADDRESSES={readback['unique_object_addresses']}",
                "GZIP_JSONL_READBACK=PASS",
                "SEMANTIC_LIMITS_PRESERVED=YES",
                f"INVENTORY_BYTES={size}",
                f"INVENTORY_SHA256={digest}",
                f"INVENTORY_UPLOAD_REQUIRES_APPROVAL={int(size > 50 * 1024 * 1024)}",
                "",
                "SAFETY",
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
                "SQLITE_OPENED=NO",
                "U6_UENUM_STATUS=PASS",
                f"ELAPSED_SECONDS={time.perf_counter() - started:.3f}",
                f"INVENTORY_PATH={output_path}",
                f"REPORT_PATH={report_path}",
            ])
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        print("\n".join(lines))
        print(f"INVENTORY_PATH={output_path}")
        print(f"REPORT_PATH={report_path}")
        return lines
    except Exception:
        lines.extend([
            "",
            "U6_UENUM_STATUS=FAILED",
            "CORE_ACCESS=READ_ONLY_MMAP",
            "PROCESS_ATTACHED=NO",
            "LIVE_MEMORY_READ=NO",
            "GAME_MEMORY_WRITTEN=NO",
            "CORE_MODIFIED=NO",
            "TRACEBACK:",
            traceback.format_exc().rstrip(),
        ])
        if not report_path.exists():
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        raise


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build-specific read-only UEnum inventory exporter for Universal SDK U6"
    )
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--core", type=Path)
    parser.add_argument("--build-version")
    parser.add_argument("--profiles-dir", type=Path, default=build_detector.DEFAULT_PROFILES_DIR)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.self_test:
        self_test()
        if args.core is None:
            return 0
    if args.core is None or args.build_version is None:
        parser.error("--core and --build-version are required unless --self-test is used")
    stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S_%f")
    output = args.output or (
        DATASET_DIR / f"SilverPalace_UEnum_Inventory_U6_{args.build_version}_{stamp}.jsonl.gz"
    )
    report = args.report or (
        REPORT_DIR / f"SilverPalace_UEnum_Inventory_U6_{args.build_version}_{stamp}.txt"
    )
    try:
        export_inventory(args.core, args.build_version, args.profiles_dir, output, report)
    except Exception as exc:
        print(f"U6_UENUM_EXPORT_ERROR={type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
