#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import struct
import sys
import traceback
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

import build_detector
from core_reader import CoreFile

U64_MAX = (1 << 64) - 1
OBJECT_HEADER_SIZE = 0x28
ARRAY_HEADER_SIZE = 0x20
DEFAULT_CHUNK_SIZES = (32768, 65536, 131072)
ITEM_STRIDES = (8, 16, 24, 32, 40, 48, 56, 64)
ITEM_POINTER_OFFSETS = (0, 8, 16, 24)
LOCAL_SAMPLE_INDICES = (
    0, 1, 2, 3, 7, 15, 31, 127, 1023, 4095,
    16383, 32767, 49151, 65534, 65535,
)
LOOKAHEAD_SLOTS = 8
MAX_FNAME_BLOCKS = 4096
MAX_FNAME_ENTRY_LENGTH = 0x3FF
MAX_FNAME_PAYLOAD_BYTES = 4096
MAX_DISCOVERY_SCAN_BYTES = 256 * 1024 * 1024
DISCOVERY_WINDOW_BYTES = 1024 * 1024
MAX_DISCOVERY_CANDIDATES = 64
MAX_SAMPLE_INDICES = 256
REPORT_ROOT = build_detector.REPORT_DIR


class ScannerError(RuntimeError):
    pass


def fail(message: str) -> None:
    raise ScannerError(message)


def parse_integer(value: Any, label: str) -> int:
    if isinstance(value, bool):
        fail(f"{label} must be an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value, 0)
        except ValueError:
            pass
    fail(f"{label} must be an integer or base-prefixed integer string")


def read_exact(space: Any, address: int, size: int) -> tuple[bytes | None, Any]:
    if address < 0 or address > U64_MAX or size < 0 or address + size > U64_MAX + 1:
        return None, None
    result = space.read(address, size)
    if result.status != "OK" or len(result.data) != size:
        return None, result
    return result.data, result


def classify(space: Any, address: int) -> str:
    if address == 0:
        return "NULL"
    return space.classify(address)[0]


def is_executable_target(space: Any, address: int) -> bool:
    status, ranges = space.classify(address)
    if status != "FILE_BACKED" or not ranges:
        return False
    return bool(ranges[0].segment.initprot & 0x4)


def parse_object_header(raw: bytes) -> dict[str, int] | None:
    if len(raw) != OBJECT_HEADER_SIZE:
        return None
    return {
        "vtable": struct.unpack_from("<Q", raw, 0x00)[0],
        "flags": struct.unpack_from("<I", raw, 0x08)[0],
        "internal_index": struct.unpack_from("<i", raw, 0x0C)[0],
        "class_private": struct.unpack_from("<Q", raw, 0x10)[0],
        "fname_entry_id": struct.unpack_from("<I", raw, 0x18)[0],
        "fname_number_raw": struct.unpack_from("<I", raw, 0x1C)[0],
        "outer": struct.unpack_from("<Q", raw, 0x20)[0],
    }


def decode_fname_entry_bytes(raw: bytes, max_available: int) -> dict[str, Any]:
    if len(raw) < 2:
        return {"status": "SHORT_HEADER"}
    header = struct.unpack_from("<H", raw, 0)[0]
    wide = bool(header & 1)
    length = header >> 6
    if length <= 0 or length > MAX_FNAME_ENTRY_LENGTH:
        return {"status": "INVALID_LENGTH", "header": header, "length": length}
    payload_size = length * (2 if wide else 1)
    entry_size = 2 + payload_size
    if entry_size > len(raw) or entry_size > max_available:
        return {
            "status": "OUT_OF_BOUNDS",
            "header": header,
            "length": length,
            "payload_size": payload_size,
            "entry_size": entry_size,
        }
    if payload_size > MAX_FNAME_PAYLOAD_BYTES:
        return {"status": "ENTRY_TOO_LARGE", "header": header, "length": length}
    payload = raw[2:entry_size]
    try:
        value = payload.decode("utf-16le" if wide else "utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        return {"status": "DECODE_ERROR", "header": header, "length": length, "error": str(exc)}
    return {
        "status": "OK",
        "header": header,
        "length": length,
        "wide": wide,
        "value": value,
        "entry_size": entry_size,
        "aligned_size": (entry_size + 1) & ~1,
    }


def decode_fname_id(space: Any, fname: dict[str, Any], entry_id: int) -> dict[str, Any]:
    block_index = entry_id >> 16
    offset_bytes = (entry_id & 0xFFFF) * 2
    result: dict[str, Any] = {
        "entry_id": entry_id,
        "block_index": block_index,
        "offset_bytes": offset_bytes,
        "status": "UNRESOLVED",
        "value": None,
    }
    if block_index > fname["current_block"] or block_index >= len(fname["blocks"]):
        result["status"] = "BLOCK_OUTSIDE_INITIALIZED_RANGE"
        return result
    if offset_bytes + 2 > fname["block_size"]:
        result["status"] = "HEADER_OUTSIDE_BLOCK"
        return result
    if block_index == fname["current_block"] and offset_bytes >= fname["current_cursor"]:
        result["status"] = "AT_OR_AFTER_CURRENT_CURSOR"
        return result
    block = fname["blocks"][block_index]
    raw_header, header_result = read_exact(space, block + offset_bytes, 2)
    if raw_header is None:
        result["status"] = "HEADER_READ_FAILED"
        result["read_status"] = getattr(header_result, "status", "UNKNOWN")
        return result
    header = struct.unpack("<H", raw_header)[0]
    length = header >> 6
    wide = bool(header & 1)
    if length <= 0 or length > MAX_FNAME_ENTRY_LENGTH:
        result.update({"status": "INVALID_LENGTH", "header": header, "length": length})
        return result
    payload_size = length * (2 if wide else 1)
    entry_end = offset_bytes + 2 + payload_size
    if entry_end > fname["block_size"]:
        result["status"] = "ENTRY_OVERRUN_BLOCK"
        return result
    if block_index == fname["current_block"] and entry_end > fname["current_cursor"]:
        result["status"] = "ENTRY_OVERRUN_CURRENT_CURSOR"
        return result
    if payload_size > MAX_FNAME_PAYLOAD_BYTES:
        result["status"] = "ENTRY_TOO_LARGE"
        return result
    payload, payload_result = read_exact(space, block + offset_bytes + 2, payload_size)
    if payload is None:
        result["status"] = "PAYLOAD_READ_FAILED"
        result["read_status"] = getattr(payload_result, "status", "UNKNOWN")
        return result
    try:
        value = payload.decode("utf-16le" if wide else "utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        result.update({"status": "DECODE_ERROR", "header": header, "length": length, "error": str(exc)})
        return result
    result.update({
        "status": "OK",
        "header": header,
        "length": length,
        "wide": wide,
        "value": value,
        "aligned_next_offset": (entry_end + 1) & ~1,
    })
    return result


def walk_fname_block(raw: bytes, stop_offset: int | None = None, limit: int = 0) -> dict[str, Any]:
    boundary = len(raw) if stop_offset is None else stop_offset
    if boundary < 0 or boundary > len(raw):
        return {"status": "INVALID_BOUNDARY", "entries": 0, "next_offset": 0}
    pos = 0
    count = 0
    narrow = 0
    wide = 0
    decode_errors = 0
    examples: list[dict[str, Any]] = []
    while pos < boundary and (limit <= 0 or count < limit):
        if boundary - pos < 2:
            return {
                "status": "SHORT_HEADER_AT_BOUNDARY", "entries": count,
                "next_offset": pos, "narrow": narrow, "wide": wide,
                "decode_errors": decode_errors, "examples": examples,
            }
        decoded = decode_fname_entry_bytes(raw[pos:], boundary - pos)
        if decoded["status"] != "OK":
            return {
                "status": decoded["status"], "entries": count,
                "next_offset": pos, "narrow": narrow, "wide": wide,
                "decode_errors": decode_errors, "examples": examples,
            }
        if decoded["wide"]:
            wide += 1
        else:
            narrow += 1
        value = decoded["value"]
        if any(not (ch.isprintable() or ch in "\t\r\n") for ch in value):
            decode_errors += 1
        if len(examples) < 24:
            examples.append({
                "index": count,
                "offset": pos,
                "header": decoded["header"],
                "length": decoded["length"],
                "wide": decoded["wide"],
                "value": value,
            })
        next_pos = pos + decoded["aligned_size"]
        if next_pos <= pos or next_pos > boundary:
            return {
                "status": "NON_ADVANCING_OR_OVERRUN",
                "entries": count, "next_offset": pos,
                "narrow": narrow, "wide": wide,
                "decode_errors": decode_errors, "examples": examples,
            }
        pos = next_pos
        count += 1
    return {
        "status": "EXACT_BOUNDARY" if pos == boundary else "SAMPLE_LIMIT",
        "entries": count,
        "next_offset": pos,
        "narrow": narrow,
        "wide": wide,
        "decode_errors": decode_errors,
        "examples": examples,
    }


def validate_fname_candidate(space: Any, registry: int, layout: dict[str, int]) -> dict[str, Any]:
    allocator_offset = layout["allocator_offset"]
    blocks_offset = layout["blocks_offset"]
    block_size = layout["block_size"]
    if registry <= 0 or registry % 8:
        fail("FName registry candidate is not a positive 8-byte-aligned VA")
    if block_size not in (0x10000, 0x20000, 0x40000):
        fail(f"Unsupported FName block-size variant: 0x{block_size:X}")
    allocator = registry + allocator_offset
    allocator_raw, allocator_result = read_exact(space, allocator, 0x20)
    if allocator_raw is None:
        fail(f"allocator header read failed: {getattr(allocator_result, 'status', 'UNKNOWN')}")
    current_block, current_cursor = struct.unpack_from("<II", allocator_raw, 8)
    if current_block >= MAX_FNAME_BLOCKS:
        fail(f"current block exceeds safety limit: {current_block}")
    if current_cursor <= 0 or current_cursor > block_size:
        fail(f"current cursor outside block: 0x{current_cursor:X}")
    initialized = current_block + 1
    slot_count = initialized + LOOKAHEAD_SLOTS
    if slot_count > MAX_FNAME_BLOCKS + LOOKAHEAD_SLOTS:
        fail("FName block pointer table exceeds safety limit")
    table_raw, table_result = read_exact(space, registry + blocks_offset, slot_count * 8)
    if table_raw is None:
        fail(f"block pointer table read failed: {getattr(table_result, 'status', 'UNKNOWN')}")
    blocks = [struct.unpack_from("<Q", table_raw, index * 8)[0] for index in range(initialized)]
    lookahead = [
        struct.unpack_from("<Q", table_raw, (initialized + index) * 8)[0]
        for index in range(LOOKAHEAD_SLOTS)
    ]
    if any(pointer == 0 or pointer % 8 for pointer in blocks):
        fail("active FName block pointer is null or unaligned")
    if len(set(blocks)) != len(blocks):
        fail("active FName block pointers are not unique")
    full_ranges = 0
    for index, pointer in enumerate(blocks):
        raw_block, block_result = read_exact(space, pointer, block_size)
        if raw_block is None:
            fail(
                f"FName block {index} is not fully readable: "
                f"{getattr(block_result, 'status', 'UNKNOWN')}"
            )
        full_ranges += 1
    for index, pointer in enumerate(lookahead):
        if pointer and classify(space, pointer) != "FILE_BACKED":
            fail(f"lookahead block pointer {index} is not file-backed")
    fname_state = {
        "registry": registry,
        "allocator": allocator,
        "allocator_offset": allocator_offset,
        "blocks_offset": blocks_offset,
        "block_size": block_size,
        "current_block": current_block,
        "current_cursor": current_cursor,
        "blocks": blocks,
        "lookahead": lookahead,
    }
    none_entry = decode_fname_id(space, fname_state, 0)
    if none_entry["status"] != "OK" or none_entry["value"] != "None":
        fail(f"FName ID zero did not decode to None: {none_entry['status']}")
    first_block, first_result = read_exact(space, blocks[0], min(block_size, 0x400))
    if first_block is None:
        fail(f"FName block zero prefix read failed: {getattr(first_result, 'status', 'UNKNOWN')}")
    first_walk = walk_fname_block(first_block, limit=24)
    if first_walk["entries"] < 8 or first_walk["decode_errors"] != 0:
        fail("FName block zero initial entry sequence is not structurally valid")
    active_block, active_result = read_exact(
        space, blocks[current_block], current_cursor
    )
    if active_block is None:
        fail(f"active FName block read failed: {getattr(active_result, 'status', 'UNKNOWN')}")
    active_walk = walk_fname_block(active_block, stop_offset=current_cursor)
    if active_walk["status"] != "EXACT_BOUNDARY" or active_walk["decode_errors"] != 0:
        fail(
            f"active FName stream does not end exactly at cursor: "
            f"{active_walk['status']} next=0x{active_walk['next_offset']:X} "
            f"cursor=0x{current_cursor:X}"
        )
    fname_state.update({
        "none_entry": none_entry,
        "first_walk": first_walk,
        "active_walk": active_walk,
        "full_block_ranges": full_ranges,
        "lookahead_nonnull": sum(1 for pointer in lookahead if pointer),
    })
    return fname_state


def iter_data_windows(space: Any, image: dict[str, Any]):
    scanned = 0
    slide = image["slide"]
    data_segments = [
        segment for segment in image["segments"]
        if segment["name"].startswith(("__DATA", "__AUTH"))
        and segment.get("filesize", 0) > 0
    ]
    for segment in data_segments:
        start = segment["vmaddr"] + slide
        length = min(segment["filesize"], segment["vmsize"])
        offset = 0
        while offset < length and scanned < MAX_DISCOVERY_SCAN_BYTES:
            amount = min(DISCOVERY_WINDOW_BYTES, length - offset, MAX_DISCOVERY_SCAN_BYTES - scanned)
            raw, result = read_exact(space, start + offset, amount)
            if raw is not None:
                yield start + offset, raw
            offset += amount
            scanned += amount
        if scanned >= MAX_DISCOVERY_SCAN_BYTES:
            break


def discover_fname_candidates(space: Any, image: dict[str, Any], layout: dict[str, int]) -> list[int]:
    found: set[int] = set()
    field_delta = layout["allocator_offset"] + 8
    block_size = layout["block_size"]
    for base, raw in iter_data_windows(space, image):
        start_offset = (-base) & 7
        max_offset = len(raw) - 8
        for offset in range(start_offset, max_offset + 1, 8):
            packed = struct.unpack_from("<Q", raw, offset)[0]
            current_block = packed & 0xFFFFFFFF
            current_cursor = packed >> 32
            if not (1 <= current_block < MAX_FNAME_BLOCKS):
                continue
            if not (0 < current_cursor <= block_size):
                continue
            registry = base + offset - field_delta
            if registry <= 0 or registry % 8:
                continue
            found.add(registry)
            if len(found) >= MAX_DISCOVERY_CANDIDATES:
                return sorted(found)
    return sorted(found)


def validate_array_header(space: Any, address: int, hint: dict[str, Any]) -> dict[str, Any]:
    if address <= 0 or address % 8:
        fail("UObject Array candidate is not a positive 8-byte-aligned VA")
    raw, result = read_exact(space, address, ARRAY_HEADER_SIZE)
    if raw is None:
        fail(f"UObject Array header read failed: {getattr(result, 'status', 'UNKNOWN')}")
    objects_pointer, preallocated_pointer, max_elements, num_elements, max_chunks, num_chunks = struct.unpack(
        "<QQIIII", raw
    )
    if not (0 < max_chunks <= 4096 and 0 < num_chunks <= max_chunks):
        fail("UObject Array chunk counts are outside safety limits")
    if not (0 < num_elements <= max_elements <= 0x7FFFFFFF):
        fail("UObject Array element counts are implausible")
    if max_elements % max_chunks:
        fail("max_elements is not evenly divisible by max_chunks")
    chunk_size = max_elements // max_chunks
    if chunk_size not in DEFAULT_CHUNK_SIZES:
        fail(f"unsupported inferred UObject chunk size: {chunk_size}")
    expected_chunks = (num_elements + chunk_size - 1) // chunk_size
    if num_chunks != expected_chunks:
        fail("num_chunks does not equal ceil(num_elements / inferred chunk_size)")
    if classify(space, objects_pointer) != "FILE_BACKED":
        fail("UObject chunk table pointer is not file-backed")
    if preallocated_pointer and classify(space, preallocated_pointer) != "FILE_BACKED":
        fail("preallocated UObject pointer is neither null nor file-backed")
    table_raw, table_result = read_exact(space, objects_pointer, max_chunks * 8)
    if table_raw is None:
        fail(f"UObject chunk table read failed: {getattr(table_result, 'status', 'UNKNOWN')}")
    chunks = [struct.unpack_from("<Q", table_raw, index * 8)[0] for index in range(max_chunks)]
    active = chunks[:num_chunks]
    inactive = chunks[num_chunks:]
    if any(pointer == 0 or pointer % 8 for pointer in active):
        fail("an active UObject chunk pointer is null or unaligned")
    if len(set(active)) != len(active):
        fail("active UObject chunk pointers are not unique")
    if any(classify(space, pointer) != "FILE_BACKED" for pointer in active):
        fail("an active UObject chunk pointer is not file-backed")
    if any(pointer != 0 for pointer in inactive):
        fail("inactive UObject chunk slots are not null")
    return {
        "address": address,
        "raw": raw,
        "objects_pointer": objects_pointer,
        "preallocated_pointer": preallocated_pointer,
        "max_elements": max_elements,
        "num_elements": num_elements,
        "max_chunks": max_chunks,
        "num_chunks": num_chunks,
        "chunk_size": chunk_size,
        "chunks": active,
        "inactive_null": True,
        "profile_chunk_size_hint": hint.get("chunk_size"),
        "profile_item_stride_hint": hint.get("item_stride"),
        "profile_pointer_offset_hint": hint.get("pointer_offset"),
    }


def build_sample_indices(array: dict[str, Any], controls: list[dict[str, Any]]) -> list[int]:
    selected: set[int] = set()
    chunk_size = array["chunk_size"]
    num_elements = array["num_elements"]
    for chunk_index in range(array["num_chunks"]):
        start = chunk_index * chunk_size
        active = min(chunk_size, max(0, num_elements - start))
        for local in LOCAL_SAMPLE_INDICES:
            if local < active:
                selected.add(start + local)
    for control in controls:
        index = control["internal_index"]
        for delta in range(-2, 3):
            candidate = index + delta
            if 0 <= candidate < num_elements:
                selected.add(candidate)
    if len(selected) > MAX_SAMPLE_INDICES:
        fail(f"bounded UObject sample exceeds safety cap: {len(selected)}")
    return sorted(selected)


def read_object_header(space: Any, address: int, cache: dict[int, Any]) -> dict[str, int] | None:
    if address in cache:
        return cache[address]
    if address <= 0 or address % 8 or classify(space, address) != "FILE_BACKED":
        cache[address] = None
        return None
    raw, result = read_exact(space, address, OBJECT_HEADER_SIZE)
    header = parse_object_header(raw) if raw is not None else None
    cache[address] = header
    return header


def inspect_vtable(space: Any, address: int, cache: dict[int, Any]) -> tuple[bool, int]:
    if address in cache:
        return cache[address]
    raw, result = read_exact(space, address, 4 * 8)
    if raw is None:
        cache[address] = (False, 0)
        return cache[address]
    targets = [struct.unpack_from("<Q", raw, index * 8)[0] for index in range(4)]
    executable = sum(1 for target in targets if is_executable_target(space, target))
    cache[address] = (executable > 0, executable)
    return cache[address]


def evaluate_item_layout(
    space: Any,
    array: dict[str, Any],
    fname: dict[str, Any],
    controls: list[dict[str, Any]],
    samples: list[int],
) -> list[dict[str, Any]]:
    object_cache: dict[int, Any] = {}
    class_cache: dict[int, Any] = {}
    vtable_cache: dict[int, Any] = {}
    fname_cache: dict[int, Any] = {}
    ranked: list[dict[str, Any]] = []
    chunk_size = array["chunk_size"]
    for stride in ITEM_STRIDES:
        for pointer_offset in ITEM_POINTER_OFFSETS:
            if pointer_offset + 8 > stride:
                continue
            counts = Counter()
            chunk_matches: Counter[int] = Counter()
            valid_samples: list[dict[str, Any]] = []
            for index in samples:
                counts["attempted"] += 1
                chunk_index = index // chunk_size
                local_index = index % chunk_size
                item_address = array["chunks"][chunk_index] + local_index * stride + pointer_offset
                pointer_raw, pointer_result = read_exact(space, item_address, 8)
                if pointer_raw is None:
                    counts["item_read_failed"] += 1
                    continue
                counts["item_readable"] += 1
                object_address = struct.unpack("<Q", pointer_raw)[0]
                if object_address == 0:
                    counts["null_items"] += 1
                    continue
                counts["nonnull_items"] += 1
                if classify(space, object_address) != "FILE_BACKED":
                    counts["object_pointer_unmapped"] += 1
                    continue
                header = read_object_header(space, object_address, object_cache)
                if header is None:
                    counts["object_header_invalid"] += 1
                    continue
                counts["object_readable"] += 1
                if header["internal_index"] != index:
                    counts["index_mismatch"] += 1
                    continue
                counts["index_matches"] += 1
                chunk_matches[chunk_index] += 1
                vtable_ok, executable_slots = inspect_vtable(space, header["vtable"], vtable_cache)
                if vtable_ok:
                    counts["vtable_executable"] += 1
                class_header = read_object_header(space, header["class_private"], class_cache)
                class_valid = (
                    class_header is not None
                    and 0 <= class_header["internal_index"] < array["num_elements"]
                    and inspect_vtable(space, class_header["vtable"], vtable_cache)[0]
                )
                if class_valid:
                    counts["class_headers_valid"] += 1
                entry_id = header["fname_entry_id"]
                if entry_id not in fname_cache:
                    fname_cache[entry_id] = decode_fname_id(space, fname, entry_id)
                decoded_name = fname_cache[entry_id]
                if decoded_name["status"] == "OK" and decoded_name["value"]:
                    counts["fname_decoded"] += 1
                outer_status = classify(space, header["outer"])
                outer_valid = outer_status in ("NULL", "FILE_BACKED")
                if outer_valid:
                    counts["outer_valid"] += 1
                full_valid = (
                    vtable_ok
                    and class_valid
                    and decoded_name["status"] == "OK"
                    and bool(decoded_name["value"])
                    and outer_valid
                )
                if full_valid:
                    counts["full_valid"] += 1
                    valid_samples.append({
                        "index": index,
                        "chunk": chunk_index,
                        "item_va": item_address,
                        "object_va": object_address,
                        "internal_index": header["internal_index"],
                        "vtable": header["vtable"],
                        "vtable_exec_slots": executable_slots,
                        "class_va": header["class_private"],
                        "class_index": class_header["internal_index"],
                        "fname_entry_id": entry_id,
                        "fname_name": decoded_name["value"],
                        "fname_number_raw": header["fname_number_raw"],
                        "outer": header["outer"],
                    })
            ranked.append({
                "stride": stride,
                "pointer_offset": pointer_offset,
                "attempted": counts["attempted"],
                "item_readable": counts["item_readable"],
                "nonnull_items": counts["nonnull_items"],
                "object_readable": counts["object_readable"],
                "index_matches": counts["index_matches"],
                "vtable_executable": counts["vtable_executable"],
                "class_headers_valid": counts["class_headers_valid"],
                "fname_decoded": counts["fname_decoded"],
                "outer_valid": counts["outer_valid"],
                "full_valid": counts["full_valid"],
                "chunk_matches": dict(chunk_matches),
                "validated_chunks": len(chunk_matches),
                "samples": valid_samples[:24],
            })
    ranked.sort(
        key=lambda item: (
            item["full_valid"],
            item["index_matches"],
            item["class_headers_valid"],
            item["fname_decoded"],
        ),
        reverse=True,
    )
    return ranked


def select_unique_layout(ranked: list[dict[str, Any]], num_chunks: int) -> dict[str, Any]:
    if not ranked:
        fail("no UObject item-layout candidates were evaluated")
    best = ranked[0]
    minimum = max(12, best["attempted"] // 5)
    required_chunks = min(3, num_chunks)
    if best["full_valid"] < minimum or best["validated_chunks"] < required_chunks:
        fail(
            f"no item layout reached acceptance threshold: full_valid={best['full_valid']} "
            f"minimum={minimum} chunks={best['validated_chunks']}/{num_chunks}"
        )
    if len(ranked) > 1:
        second = ranked[1]
        if second["full_valid"] == best["full_valid"]:
            fail("AMBIGUOUS_ITEM_LAYOUT: top candidates have equal full-valid sample counts")
        if second["full_valid"] >= max(1, int(best["full_valid"] * 0.90)):
            fail("AMBIGUOUS_ITEM_LAYOUT: second candidate is within 90 percent of the best")
    return best


def discover_array_candidates(space: Any, image: dict[str, Any]) -> list[int]:
    found: set[int] = set()
    for base, raw in iter_data_windows(space, image):
        start_offset = (-base) & 7
        max_offset = len(raw) - ARRAY_HEADER_SIZE
        for offset in range(start_offset, max_offset + 1, 8):
            objects_pointer, preallocated, max_elements, num_elements, max_chunks, num_chunks = struct.unpack_from(
                "<QQIIII", raw, offset
            )
            if objects_pointer == 0 or objects_pointer % 8:
                continue
            if not (0 < max_chunks <= 4096 and 0 < num_chunks <= max_chunks):
                continue
            if not (0 < num_elements <= max_elements <= 0x7FFFFFFF):
                continue
            if max_elements % max_chunks:
                continue
            if max_elements // max_chunks not in DEFAULT_CHUNK_SIZES:
                continue
            if classify(space, objects_pointer) != "FILE_BACKED":
                continue
            found.add(base + offset)
            if len(found) >= MAX_DISCOVERY_CANDIDATES:
                return sorted(found)
    return sorted(found)


def confirm_array_candidate(
    space: Any,
    address: int,
    hint: dict[str, Any],
    fname: dict[str, Any],
    controls: list[dict[str, Any]],
) -> dict[str, Any]:
    array = validate_array_header(space, address, hint)
    samples = build_sample_indices(array, controls)
    ranked = evaluate_item_layout(space, array, fname, controls, samples)
    selected = select_unique_layout(ranked, array["num_chunks"])
    array.update({
        "samples_attempted": len(samples),
        "layout_ranking": ranked,
        "item_stride": selected["stride"],
        "item_pointer_offset": selected["pointer_offset"],
        "layout": selected,
        "status": "CONFIRMED",
    })
    return array


def load_scanner_hints(profile: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    hints = profile.get("scanner_hints", {})
    if not isinstance(hints, dict):
        fail("profile scanner_hints must be an object")
    array_hint = hints.get("uobject_array", {})
    fname_hint = hints.get("fname_pool", {})
    if not isinstance(array_hint, dict) or not isinstance(fname_hint, dict):
        fail("profile uobject_array and fname_pool hints must be objects")
    controls = array_hint.get("control_anchors", [])
    if not isinstance(controls, list):
        fail("control_anchors must be an array")
    for item in controls:
        if not isinstance(item, dict):
            fail("control anchor must be an object")
        for key in ("name", "object_va", "internal_index"):
            if key not in item:
                fail(f"control anchor is missing {key}")
        item["object_va"] = parse_integer(item["object_va"], "control object VA")
        item["internal_index"] = parse_integer(item["internal_index"], "control InternalIndex")
    return array_hint, fname_hint, controls


def discover_unique_fname(
    space: Any,
    image: dict[str, Any],
    hint: dict[str, Any],
) -> tuple[dict[str, Any], str, list[str]]:
    layout = {
        "allocator_offset": parse_integer(hint.get("allocator_offset", 0xC0), "allocator_offset"),
        "blocks_offset": parse_integer(hint.get("blocks_offset", 0xD0), "blocks_offset"),
        "block_size": parse_integer(hint.get("block_size", 0x20000), "block_size"),
    }
    attempted: list[str] = []
    valid: list[dict[str, Any]] = []
    hint_address = hint.get("registry_runtime_va")
    if hint_address is not None:
        hint_address = parse_integer(hint_address, "fname_pool.registry_runtime_va")
        attempted.append(f"HINT:0x{hint_address:X}")
        try:
            valid.append(validate_fname_candidate(space, hint_address, layout))
        except ScannerError as exc:
            attempted.append(f"HINT_REJECTED:{exc}")
    if not valid:
        discovered = discover_fname_candidates(space, image, layout)
        for address in discovered:
            if address == hint_address:
                continue
            attempted.append(f"DISCOVERED:0x{address:X}")
            try:
                valid.append(validate_fname_candidate(space, address, layout))
            except ScannerError:
                continue
            if len(valid) > 1:
                break
    unique = {item["registry"]: item for item in valid}
    if not unique:
        fail("FNAME_CANDIDATE_NOT_CONFIRMED")
    if len(unique) != 1:
        fail("AMBIGUOUS_FNAME_CANDIDATES")
    selected = next(iter(unique.values()))
    status = "CONFIRMED_FROM_HINT" if selected["registry"] == hint_address else "CONFIRMED_FROM_DISCOVERY"
    return selected, status, attempted


def discover_unique_array(
    space: Any,
    image: dict[str, Any],
    hint: dict[str, Any],
    fname: dict[str, Any],
    controls: list[dict[str, Any]],
) -> tuple[dict[str, Any], str, list[str]]:
    attempted: list[str] = []
    valid: list[dict[str, Any]] = []
    hint_address = hint.get("runtime_va")
    if hint_address is not None:
        hint_address = parse_integer(hint_address, "uobject_array.runtime_va")
        attempted.append(f"HINT:0x{hint_address:X}")
        try:
            valid.append(confirm_array_candidate(space, hint_address, hint, fname, controls))
        except ScannerError as exc:
            attempted.append(f"HINT_REJECTED:{exc}")
    if not valid:
        discovered = discover_array_candidates(space, image)
        for address in discovered:
            if address == hint_address:
                continue
            attempted.append(f"DISCOVERED:0x{address:X}")
            try:
                valid.append(confirm_array_candidate(space, address, hint, fname, controls))
            except ScannerError:
                continue
            if len(valid) > 1:
                break
    unique = {item["address"]: item for item in valid}
    if not unique:
        fail("UOBJECT_ARRAY_CANDIDATE_NOT_CONFIRMED")
    if len(unique) != 1:
        fail("AMBIGUOUS_UOBJECT_ARRAY_CANDIDATES")
    selected = next(iter(unique.values()))
    status = "CONFIRMED_FROM_HINT" if selected["address"] == hint_address else "CONFIRMED_FROM_DISCOVERY"
    return selected, status, attempted


def validate_control_anchors(space: Any, controls: list[dict[str, Any]], num_elements: int) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    cache: dict[int, Any] = {}
    for control in controls:
        address = control["object_va"]
        header = read_object_header(space, address, cache)
        valid = (
            header is not None
            and header["internal_index"] == control["internal_index"]
            and 0 <= control["internal_index"] < num_elements
            and classify(space, header["vtable"]) == "FILE_BACKED"
            and classify(space, header["class_private"]) == "FILE_BACKED"
        )
        results.append({
            "name": control["name"],
            "object_va": address,
            "expected_internal_index": control["internal_index"],
            "observed_internal_index": None if header is None else header["internal_index"],
            "status": "CONFIRMED" if valid else "REJECTED",
        })
    return results


def scan_core(core_path: Path, build_version: str, profiles_dir: Path) -> tuple[list[str], dict[str, Any]]:
    lines = [
        "SILVER PALACE UNIVERSAL UObject/FName SCANNER — U3",
        "==================================================",
        f"RUN_LOCAL_TIME={datetime.now().astimezone().isoformat(timespec='seconds')}",
        f"CORE_PATH={core_path.expanduser()}",
        f"CONTENT_BUILD_VERSION_INPUT={build_version}",
        "CONTENT_BUILD_VERSION_SOURCE=CLI_SUPPLIED_NOT_READ_FROM_CORE",
    ]
    result_summary: dict[str, Any] = {}
    profiles = build_detector.load_profiles(profiles_dir)
    with CoreFile(core_path) as core:
        image = build_detector.find_main_image(core)
        resolution = build_detector.resolve_profile(profiles, image, build_version)
        lines.extend([
            f"CORE_BYTES={core.file_size}",
            f"MAIN_EXECUTABLE_UUID={image['uuid']}",
            f"MAIN_EXECUTABLE_SLIDE=0x{image['slide']:X}",
            f"BINARY_IDENTITY_STATUS={image['identity_status']}",
            f"PROFILE_STATUS={resolution['status']}",
        ])
        if resolution["status"] != "SELECTED_WITH_EXTERNAL_VERSION" or resolution["selected"] is None:
            fail(f"build profile not selected: {resolution['status']} {resolution['reason']}")
        profile = resolution["selected"]
        array_hint, fname_hint, controls = load_scanner_hints(profile)
        lines.append(f"SELECTED_PROFILE_ID={profile['profile_id']}")
        lines.append(f"SELECTED_CONTENT_BUILD_VERSION={profile['content_build_version']}")
        lines.append(f"UOBJECT_ARRAY_HINT_VA={array_hint.get('runtime_va', 'NONE')}")
        lines.append(f"FNAME_REGISTRY_HINT_VA={fname_hint.get('registry_runtime_va', 'NONE')}")

        fname, fname_source, fname_attempts = discover_unique_fname(core.address_space, image, fname_hint)
        lines.extend([
            f"FNAME_CANDIDATE_SOURCE={fname_source}",
            f"FNAME_REGISTRY_VA=0x{fname['registry']:X}",
            f"FNAME_ALLOCATOR_VA=0x{fname['allocator']:X}",
            f"FNAME_CURRENT_BLOCK={fname['current_block']}",
            f"FNAME_CURRENT_CURSOR=0x{fname['current_cursor']:X}",
            f"FNAME_INITIALIZED_BLOCKS={len(fname['blocks'])}",
            f"FNAME_BLOCK_SIZE=0x{fname['block_size']:X}",
            f"FNAME_BLOCKS_FULL_RANGE_READABLE={fname['full_block_ranges']}/{len(fname['blocks'])}",
            f"FNAME_UNIQUE_BLOCK_POINTERS={int(len(set(fname['blocks'])) == len(fname['blocks']))}",
            f"FNAME_ID_ZERO={fname['none_entry']['value']!r}",
            f"FNAME_BLOCK_ZERO_PREFIX_ENTRIES={fname['first_walk']['entries']}",
            f"FNAME_ACTIVE_BLOCK_ENTRIES={fname['active_walk']['entries']}",
            f"FNAME_ACTIVE_BLOCK_CURSOR_END=0x{fname['active_walk']['next_offset']:X}",
            f"FNAME_ACTIVE_CURSOR_EXACT={int(fname['active_walk']['next_offset'] == fname['current_cursor'])}",
            f"FNAME_LOOKAHEAD_NONNULL={fname['lookahead_nonnull']}",
            f"FNAME_STATUS=CONFIRMED",
        ])
        for attempt in fname_attempts:
            lines.append(f"FNAME_CANDIDATE_ATTEMPT={attempt}")
        for entry in fname["first_walk"]["examples"][:12]:
            lines.append(
                f"FNAME_PREFIX_ENTRY index={entry['index']} offset=0x{entry['offset']:X} "
                f"wide={int(entry['wide'])} value={entry['value']!r}"
            )

        array, array_source, array_attempts = discover_unique_array(
            core.address_space, image, array_hint, fname, controls
        )
        control_results = validate_control_anchors(
            core.address_space, controls, array["num_elements"]
        )
        lines.extend([
            f"UOBJECT_ARRAY_CANDIDATE_SOURCE={array_source}",
            f"UOBJECT_ARRAY_HEADER_VA=0x{array['address']:X}",
            f"UOBJECT_CHUNK_TABLE_VA=0x{array['objects_pointer']:X}",
            f"UOBJECT_MAX_ELEMENTS={array['max_elements']}",
            f"UOBJECT_NUM_ELEMENTS={array['num_elements']}",
            f"UOBJECT_MAX_CHUNKS={array['max_chunks']}",
            f"UOBJECT_NUM_CHUNKS={array['num_chunks']}",
            f"UOBJECT_CHUNK_SIZE={array['chunk_size']}",
            f"UOBJECT_ACTIVE_CHUNKS_FILE_BACKED={array['num_chunks']}/{array['num_chunks']}",
            f"UOBJECT_INACTIVE_CHUNKS_NULL={int(array['inactive_null'])}",
            f"UOBJECT_ITEM_STRIDE=0x{array['item_stride']:X}",
            f"UOBJECT_ITEM_POINTER_OFFSET=0x{array['item_pointer_offset']:X}",
            f"UOBJECT_SAMPLE_ATTEMPTS={array['layout']['attempted']}",
            f"UOBJECT_SAMPLE_FULL_VALID={array['layout']['full_valid']}",
            f"UOBJECT_SAMPLE_INDEX_MATCHES={array['layout']['index_matches']}",
            f"UOBJECT_SAMPLE_FNAME_DECODES={array['layout']['fname_decoded']}",
            f"UOBJECT_SAMPLE_VALIDATED_CHUNKS={array['layout']['validated_chunks']}/{array['num_chunks']}",
            f"UOBJECT_LAYOUT_RANKING_COUNT={len(array['layout_ranking'])}",
            f"UOBJECT_ARRAY_STATUS=CONFIRMED",
        ])
        for attempt in array_attempts:
            lines.append(f"UOBJECT_ARRAY_CANDIDATE_ATTEMPT={attempt}")
        lines.extend([
            f"CONTROL_ANCHORS_PRESENT={len(control_results)}",
            f"CONTROL_ANCHORS_CONFIRMED={sum(1 for item in control_results if item['status'] == 'CONFIRMED')}",
            f"CONTROL_ANCHORS_STATUS={'CONFIRMED' if control_results and all(item['status'] == 'CONFIRMED' for item in control_results) else ('PARTIAL' if control_results else 'NOT_SUPPLIED')}",
        ])
        for control in control_results:
            lines.append(
                f"CONTROL_ANCHOR name={control['name']} object=0x{control['object_va']:X} "
                f"expected_index={control['expected_internal_index']} "
                f"observed_index={control['observed_internal_index']} status={control['status']}"
            )
        for rank, candidate in enumerate(array["layout_ranking"][:8], start=1):
            lines.append(
                f"ITEM_LAYOUT_RANK rank={rank} stride=0x{candidate['stride']:X} "
                f"pointer_offset=0x{candidate['pointer_offset']:X} "
                f"attempted={candidate['attempted']} index_matches={candidate['index_matches']} "
                f"full_valid={candidate['full_valid']} chunks={candidate['validated_chunks']}"
            )
        for sample in array["layout"]["samples"]:
            lines.append(
                f"VALIDATED_OBJECT index={sample['index']} chunk={sample['chunk']} "
                f"object=0x{sample['object_va']:X} name={sample['fname_name']!r} "
                f"class=0x{sample['class_va']:X} class_index={sample['class_index']} "
                f"vtable_exec_slots={sample['vtable_exec_slots']}"
            )

        core.verify_unchanged()
        space = core.address_space
        lines.extend([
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
            "FULL_UOBJECT_REGISTRY_EXPORT=NOT_RUN",
            "STAGE5_EXPORT_AUTHORIZED=NO",
            "U3_STATUS=PASS",
        ])
        result_summary = {
            "profile_id": profile["profile_id"],
            "content_build_version": profile["content_build_version"],
            "fname_registry": fname["registry"],
            "fname_current_block": fname["current_block"],
            "fname_current_cursor": fname["current_cursor"],
            "uobject_array": array["address"],
            "uobject_count": array["num_elements"],
            "chunk_size": array["chunk_size"],
            "item_stride": array["item_stride"],
            "item_pointer_offset": array["item_pointer_offset"],
            "full_valid_samples": array["layout"]["full_valid"],
        }
    return lines, result_summary


def self_test() -> None:
    narrow = decode_fname_entry_bytes(struct.pack("<H", (4 << 6)) + b"None", 6)
    if narrow["status"] != "OK" or narrow["value"] != "None" or narrow["wide"]:
        fail("SELF_TEST_FNAME_NARROW_DECODE_FAILED")
    wide_payload = "Test".encode("utf-16le")
    wide = decode_fname_entry_bytes(struct.pack("<H", (4 << 6) | 1) + wide_payload, 10)
    if wide["status"] != "OK" or wide["value"] != "Test" or not wide["wide"]:
        fail("SELF_TEST_FNAME_WIDE_DECODE_FAILED")
    if decode_fname_entry_bytes(b"\x00\x00", 2)["status"] != "INVALID_LENGTH":
        fail("SELF_TEST_FNAME_ZERO_LENGTH_REJECTED_FAILED")
    if decode_fname_entry_bytes(struct.pack("<H", 2 << 6) + b"A", 3)["status"] != "OUT_OF_BOUNDS":
        fail("SELF_TEST_FNAME_BOUNDS_REJECTION_FAILED")
    if ((0x0005B152 >> 16), (0x0005B152 & 0xFFFF) * 2) != (5, 0x162A4):
        fail("SELF_TEST_FNAME_ID_SPLIT_FAILED")
    best = {"stride": 24, "pointer_offset": 0, "attempted": 89, "full_valid": 89, "index_matches": 89, "class_headers_valid": 89, "fname_decoded": 89, "validated_chunks": 6}
    second = {"stride": 48, "pointer_offset": 0, "attempted": 89, "full_valid": 6, "index_matches": 6, "class_headers_valid": 69, "fname_decoded": 69, "validated_chunks": 6}
    chosen = select_unique_layout([best, second], 6)
    if chosen["stride"] != 24:
        fail("SELF_TEST_UNIQUE_LAYOUT_SELECTION_FAILED")
    try:
        select_unique_layout([best, dict(best)], 6)
    except ScannerError as exc:
        if "AMBIGUOUS_ITEM_LAYOUT" not in str(exc):
            raise
    else:
        fail("SELF_TEST_AMBIGUOUS_LAYOUT_REJECTION_FAILED")
    profiles = build_detector.load_profiles(build_detector.DEFAULT_PROFILES_DIR)
    by_version = {item["content_build_version"]: item for item in profiles}
    for version in ("1.0.0.31", "1.0.0.41"):
        profile = by_version.get(version)
        if profile is None or not isinstance(profile.get("scanner_hints"), dict):
            fail(f"SELF_TEST_PROFILE_SCANNER_HINTS_FAILED_{version}")
        array_hint = profile["scanner_hints"].get("uobject_array", {})
        fname_hint = profile["scanner_hints"].get("fname_pool", {})
        if not array_hint.get("runtime_va") or not fname_hint.get("registry_runtime_va"):
            fail(f"SELF_TEST_PROFILE_HINT_VALUES_FAILED_{version}")
        if (
            parse_integer(array_hint.get("chunk_size"), "chunk_size") != 65536
            or parse_integer(array_hint.get("item_stride"), "item_stride") != 24
            or parse_integer(array_hint.get("pointer_offset"), "pointer_offset") != 0
            or parse_integer(fname_hint.get("allocator_offset"), "allocator_offset") != 0xC0
            or parse_integer(fname_hint.get("blocks_offset"), "blocks_offset") != 0xD0
            or parse_integer(fname_hint.get("block_size"), "block_size") != 0x20000
        ):
            fail(f"SELF_TEST_PROFILE_LAYOUT_HINTS_FAILED_{version}")
    empty_array, empty_fname, empty_controls = load_scanner_hints({"profile_id": "no-hints"})
    if empty_array or empty_fname or empty_controls:
        fail("SELF_TEST_OPTIONAL_HINTS_FAILED")
    print("U3_SELF_TEST_FNAME_NARROW_DECODE=PASS")
    print("U3_SELF_TEST_FNAME_WIDE_DECODE=PASS")
    print("U3_SELF_TEST_FNAME_ZERO_LENGTH_REJECTION=PASS")
    print("U3_SELF_TEST_FNAME_BOUNDS_REJECTION=PASS")
    print("U3_SELF_TEST_FNAME_ID_SPLIT=PASS")
    print("U3_SELF_TEST_UNIQUE_LAYOUT_SELECTION=PASS")
    print("U3_SELF_TEST_AMBIGUOUS_LAYOUT_REJECTION=PASS")
    print("U3_SELF_TEST_BOTH_PROFILE_HINTS=PASS")
    print("U3_SELF_TEST_PROFILE_LAYOUT_HINTS=PASS")
    print("U3_SELF_TEST_OPTIONAL_HINTS=PASS")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--core", type=Path, required=False)
    parser.add_argument("--build-version", required=False)
    parser.add_argument("--profiles-dir", type=Path, default=build_detector.DEFAULT_PROFILES_DIR)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    if args.core is None or args.build_version is None:
        parser.error("--core and --build-version are required unless --self-test is used")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    report_path = args.report or (
        REPORT_ROOT / f"SilverPalace_UObject_FName_Scanner_U3_{args.build_version}_{stamp}.txt"
    )
    try:
        lines, summary = scan_core(args.core, args.build_version, args.profiles_dir)
    except Exception as exc:
        lines = [
            "SILVER PALACE UNIVERSAL UObject/FName SCANNER — U3",
            f"CORE_PATH={args.core.expanduser()}",
            f"CONTENT_BUILD_VERSION_INPUT={args.build_version}",
            "CONTENT_BUILD_VERSION_SOURCE=CLI_SUPPLIED_NOT_READ_FROM_CORE",
            "UOBJECT_ARRAY_STATUS=UNKNOWN",
            "FNAME_STATUS=UNKNOWN",
            "CORE_ACCESS=READ_ONLY_MMAP",
            "PROCESS_ATTACHED=NO",
            "LIVE_MEMORY_READ=NO",
            "GAME_MEMORY_WRITTEN=NO",
            "CORE_MODIFIED=NO",
            "U3_STATUS=REJECTED",
            f"REASON={type(exc).__name__}: {exc}",
            "TRACEBACK:",
            traceback.format_exc().rstrip(),
        ]
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines), file=sys.stderr)
        print(f"REPORT_PATH={report_path}", file=sys.stderr)
        raise SystemExit(2)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"REPORT_PATH={report_path}")
    print("SCANNER_SUMMARY_JSON=" + json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
