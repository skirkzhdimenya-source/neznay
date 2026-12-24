#!/usr/bin/env python3
import argparse
import mmap
import os
import struct
import subprocess
import sys
import traceback
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import core_address_space_probe as core_reader
import core_all_image_infos_probe as image_infos_reader

DEFAULT_CORE = Path.home() / "sp.multikey_1.0.0.41_full.core"
REPORT_ROOT = Path("archive/reports/probes")
EXPECTED_CORE_BYTES = 11_599_642_624
EXPECTED_MAIN_UUID = "149022eb5fdb350f8818f8ab7ae9daa0"
EXPECTED_MAIN_BASENAME = "SilverPalaceClient"
PREFERRED_TEXT_BASE = 0x100000000
EXPECTED_SLIDE = 0x75C000

UOBJECT_ARRAY_CANDIDATE = 0x10DC91EB8
EXPECTED_ARRAY_HEADER = (0x9BAB961D0, 0, 0x100000, 385051, 16, 6)
FNAME_REGISTRY_CANDIDATE = 0x10D949E00
FNAME_ALLOCATOR_OFFSET = 0xC0
FNAME_BLOCKS_OFFSET = 0xD0
FNAME_BLOCK_BYTES_CANDIDATE = 0x20000
FNAME_LOOKAHEAD_SLOTS = 8

ITEM_STRIDES = (8, 16, 24, 32, 40, 48, 56, 64)
ITEM_POINTER_OFFSETS = (0, 8, 16, 24)
LOCAL_SAMPLE_INDICES = (
    0, 1, 2, 3, 7, 15, 31, 127, 1023, 4095,
    16383, 32767, 49151, 65534, 65535,
)
OBJECT_HEADER_SIZE = 0x28
VTABLE_SAMPLE_COUNT = 4
MAX_FNAME_LENGTH = 0x3FF
MAX_DECODED_NAME_BYTES = 4096

U64_MAX = (1 << 64) - 1


def fail(message):
    raise RuntimeError(message)


def parse_object_header(raw):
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


def parse_fname_entry_bytes(raw, max_available):
    if len(raw) < 2:
        return {"status": "SHORT_HEADER"}
    header = struct.unpack_from("<H", raw, 0)[0]
    wide = bool(header & 1)
    length = header >> 6
    if length <= 0 or length > MAX_FNAME_LENGTH:
        return {"status": "INVALID_LENGTH", "header": header, "length": length}
    payload_size = length * (2 if wide else 1)
    entry_size = 2 + payload_size
    aligned_size = (entry_size + 1) & ~1
    if entry_size > len(raw) or entry_size > max_available:
        return {
            "status": "OUT_OF_BOUNDS",
            "header": header,
            "length": length,
            "payload_size": payload_size,
            "entry_size": entry_size,
        }
    payload = raw[2:entry_size]
    try:
        value = payload.decode("utf-16le" if wide else "utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        return {
            "status": "DECODE_ERROR",
            "header": header,
            "length": length,
            "wide": wide,
            "error": str(exc),
        }
    return {
        "status": "OK",
        "header": header,
        "length": length,
        "wide": wide,
        "value": value,
        "entry_size": entry_size,
        "aligned_size": aligned_size,
        "raw_hex": raw[:entry_size].hex(),
    }


def decode_fname_id(space, blocks, current_block, current_cursor, entry_id):
    block_index = entry_id >> 16
    offset_units = entry_id & 0xFFFF
    offset_bytes = offset_units * 2
    result = {
        "entry_id": entry_id,
        "block_index": block_index,
        "offset_bytes": offset_bytes,
        "status": "UNRESOLVED",
        "value": None,
        "wide": None,
        "length": None,
    }
    if block_index > current_block or block_index >= len(blocks):
        result["status"] = "BLOCK_OUTSIDE_INITIALIZED_RANGE"
        return result
    if offset_bytes + 2 > FNAME_BLOCK_BYTES_CANDIDATE:
        result["status"] = "HEADER_OUTSIDE_BLOCK"
        return result
    if block_index == current_block and offset_bytes >= current_cursor:
        result["status"] = "AT_OR_AFTER_CURRENT_CURSOR"
        return result
    block = blocks[block_index]
    status, ranges = space.classify(block)
    if status != "FILE_BACKED" or not ranges:
        result["status"] = "BLOCK_NOT_FILE_BACKED"
        return result
    header_read = space.read(block + offset_bytes, 2)
    if header_read.status != "OK":
        result["status"] = "HEADER_" + header_read.status
        return result
    header = struct.unpack("<H", header_read.data)[0]
    length = header >> 6
    wide = bool(header & 1)
    if length <= 0 or length > MAX_FNAME_LENGTH:
        result.update({
            "status": "INVALID_LENGTH",
            "header": header,
            "length": length,
            "wide": wide,
        })
        return result
    payload_size = length * (2 if wide else 1)
    entry_end = offset_bytes + 2 + payload_size
    if entry_end > FNAME_BLOCK_BYTES_CANDIDATE:
        result["status"] = "ENTRY_OVERRUN_BLOCK"
        return result
    if block_index == current_block and entry_end > current_cursor:
        result["status"] = "ENTRY_OVERRUN_CURRENT_CURSOR"
        return result
    if payload_size > MAX_DECODED_NAME_BYTES:
        result["status"] = "ENTRY_TOO_LARGE"
        return result
    payload_read = space.read(block + offset_bytes + 2, payload_size)
    if payload_read.status != "OK":
        result["status"] = "PAYLOAD_" + payload_read.status
        return result
    try:
        value = payload_read.data.decode("utf-16le" if wide else "utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        result.update({
            "status": "DECODE_ERROR",
            "header": header,
            "length": length,
            "wide": wide,
            "error": str(exc),
        })
        return result
    result.update({
        "status": "OK",
        "header": header,
        "length": length,
        "wide": wide,
        "value": value,
        "aligned_next_offset": ((entry_end + 1) & ~1),
    })
    return result


def segment_for_address(space, address, size=1):
    status, ranges = space.classify(address)
    if status != "FILE_BACKED" or not ranges:
        return status, None
    segment = ranges[0].segment
    end = address + size
    if end > segment.vmaddr + segment.filesize:
        return "NOT_FULL_RANGE_FILE_BACKED", segment
    return status, segment


def is_executable_target(space, address):
    status, segment = segment_for_address(space, address, 4)
    return status == "FILE_BACKED" and segment is not None and bool(segment.initprot & 0x4)


def inspect_main_image(data):
    parsed = image_infos_reader.parse_core_notes(data)
    note = parsed["all_image_infos_note"]
    info = image_infos_reader.parse_image_infos_payload(
        data, note["offset"], note["size"]
    )
    matches = [
        entry for entry in info["entries"]
        if entry["uuid"] == EXPECTED_MAIN_UUID
        and entry["path"]
        and Path(entry["path"]).name == EXPECTED_MAIN_BASENAME
    ]
    if len(matches) != 1:
        fail(f"Main image identity is not unique: {len(matches)}")
    main = matches[0]
    text_segments = [
        segment for segment in main["segments"]
        if segment["name"] == "__TEXT"
    ]
    if len(text_segments) != 1:
        fail(f"Main image __TEXT count is {len(text_segments)}")
    slide = text_segments[0]["vmaddr"] - PREFERRED_TEXT_BASE
    if slide != EXPECTED_SLIDE:
        fail(f"Main image slide mismatch: 0x{slide:X}")
    if main["load_address"] != text_segments[0]["vmaddr"]:
        fail("Main image load address and __TEXT address disagree")
    return main, slide, info["image_count"]


def inspect_fname_allocator(space):
    allocator_address = FNAME_REGISTRY_CANDIDATE + FNAME_ALLOCATOR_OFFSET
    raw_read = space.read(allocator_address, 0x20)
    if raw_read.status != "OK":
        fail(f"FName allocator candidate unreadable: {raw_read.status}")
    raw = raw_read.data
    current_block, current_cursor = struct.unpack_from("<II", raw, 8)
    if current_block > 0x1FFF:
        fail(f"Implausible FName current block {current_block}")
    if current_cursor <= 0 or current_cursor > FNAME_BLOCK_BYTES_CANDIDATE:
        fail(f"FName current cursor outside candidate block: 0x{current_cursor:X}")
    initialized_count = current_block + 1
    slot_count = initialized_count + FNAME_LOOKAHEAD_SLOTS
    table_read = space.read(
        FNAME_REGISTRY_CANDIDATE + FNAME_BLOCKS_OFFSET,
        slot_count * 8,
    )
    if table_read.status != "OK":
        fail(f"FName block pointer table unreadable: {table_read.status}")
    blocks = [
        struct.unpack_from("<Q", table_read.data, index * 8)[0]
        for index in range(initialized_count)
    ]
    lookahead = [
        struct.unpack_from("<Q", table_read.data, (initialized_count + index) * 8)[0]
        for index in range(FNAME_LOOKAHEAD_SLOTS)
    ]
    statuses = [space.classify(pointer)[0] if pointer else "NULL" for pointer in blocks]
    unique_blocks = len(set(blocks)) == len(blocks)
    aligned_blocks = all(pointer % 8 == 0 for pointer in blocks)
    all_mapped = all(status == "FILE_BACKED" for status in statuses)
    full_ranges = []
    for pointer in blocks:
        status, segment = segment_for_address(
            space, pointer, FNAME_BLOCK_BYTES_CANDIDATE
        )
        full_ranges.append(
            status == "FILE_BACKED"
            and segment is not None
            and pointer + FNAME_BLOCK_BYTES_CANDIDATE <= segment.vmaddr + segment.filesize
        )
    none_entry = decode_fname_id(space, blocks, current_block, current_cursor, 0)
    return {
        "registry": FNAME_REGISTRY_CANDIDATE,
        "allocator": allocator_address,
        "allocator_raw": raw,
        "current_block": current_block,
        "current_cursor": current_cursor,
        "blocks": blocks,
        "block_statuses": statuses,
        "unique_blocks": unique_blocks,
        "aligned_blocks": aligned_blocks,
        "all_mapped": all_mapped,
        "full_block_ranges": full_ranges,
        "lookahead": lookahead,
        "none_entry": none_entry,
    }


def read_object_header(space, address, cache):
    cached = cache.get(address)
    if cached is not None:
        return cached
    status, _ = space.classify(address)
    if status != "FILE_BACKED" or address % 8:
        cache[address] = None
        return None
    result = space.read(address, OBJECT_HEADER_SIZE)
    if result.status != "OK":
        cache[address] = None
        return None
    header = parse_object_header(result.data)
    cache[address] = header
    return header


def inspect_vtable(space, vtable, cache):
    cached = cache.get(vtable)
    if cached is not None:
        return cached
    status, _ = space.classify(vtable)
    if status != "FILE_BACKED" or vtable % 8:
        cache[vtable] = (False, 0, [])
        return cache[vtable]
    result = space.read(vtable, VTABLE_SAMPLE_COUNT * 8)
    if result.status != "OK":
        cache[vtable] = (False, 0, [])
        return cache[vtable]
    targets = [
        struct.unpack_from("<Q", result.data, index * 8)[0]
        for index in range(VTABLE_SAMPLE_COUNT)
    ]
    executable = sum(1 for target in targets if is_executable_target(space, target))
    info = (True, executable, targets)
    cache[vtable] = info
    return info


def build_sample_indices(num_elements, chunk_size, num_chunks):
    samples = []
    for chunk_index in range(num_chunks):
        chunk_start = chunk_index * chunk_size
        chunk_count = min(chunk_size, max(0, num_elements - chunk_start))
        if chunk_count <= 0:
            continue
        locals_for_chunk = [value for value in LOCAL_SAMPLE_INDICES if value < chunk_count]
        locals_for_chunk.extend((0, max(0, chunk_count - 1)))
        seen = set()
        for local_index in locals_for_chunk:
            if local_index in seen:
                continue
            seen.add(local_index)
            samples.append((chunk_index, local_index, chunk_start + local_index))
    return samples


def evaluate_item_layout(space, chunks, num_elements, chunk_size, stride, pointer_offset,
                         fname_info, object_cache, class_cache, vtable_cache):
    sample_indices = build_sample_indices(num_elements, chunk_size, len(chunks))
    by_chunk = Counter()
    result = {
        "stride": stride,
        "pointer_offset": pointer_offset,
        "attempted": 0,
        "item_readable": 0,
        "nonnull": 0,
        "object_readable": 0,
        "object_index_matches": 0,
        "vtable_mapped": 0,
        "vtable_executable_slots": 0,
        "class_mapped": 0,
        "class_header_valid": 0,
        "fname_decoded": 0,
        "outer_mapped_or_null": 0,
        "full_valid": 0,
        "chunk_matches": Counter(),
        "matched_samples": [],
        "fname_failures": Counter(),
    }
    for chunk_index, local_index, object_index in sample_indices:
        result["attempted"] += 1
        item_address = chunks[chunk_index] + local_index * stride
        pointer_result = space.read(item_address + pointer_offset, 8)
        if pointer_result.status != "OK":
            continue
        result["item_readable"] += 1
        object_address = struct.unpack("<Q", pointer_result.data)[0]
        if object_address == 0:
            continue
        result["nonnull"] += 1
        header = read_object_header(space, object_address, object_cache)
        if header is None:
            continue
        result["object_readable"] += 1

        index_match = header["internal_index"] == object_index
        if index_match:
            result["object_index_matches"] += 1
            by_chunk[chunk_index] += 1

        vtable_ok, executable_slots, vtable_targets = inspect_vtable(
            space, header["vtable"], vtable_cache
        )
        if vtable_ok:
            result["vtable_mapped"] += 1
            result["vtable_executable_slots"] += executable_slots

        class_status, _ = space.classify(header["class_private"])
        class_ok = class_status == "FILE_BACKED"
        if class_ok:
            result["class_mapped"] += 1
            class_header = read_object_header(space, header["class_private"], class_cache)
            class_header_ok = (
                class_header is not None
                and 0 <= class_header["internal_index"] < num_elements
                and class_header["vtable"] != 0
            )
            if class_header_ok:
                result["class_header_valid"] += 1
        else:
            class_header = None
            class_header_ok = False

        fname = decode_fname_id(
            space,
            fname_info["blocks"],
            fname_info["current_block"],
            fname_info["current_cursor"],
            header["fname_entry_id"],
        )
        if fname["status"] == "OK":
            result["fname_decoded"] += 1
        else:
            result["fname_failures"][fname["status"]] += 1

        outer_status = "NULL" if header["outer"] == 0 else space.classify(header["outer"])[0]
        outer_ok = outer_status in ("NULL", "FILE_BACKED")
        if outer_ok:
            result["outer_mapped_or_null"] += 1

        full_valid = (
            index_match
            and vtable_ok
            and executable_slots >= 1
            and class_ok
            and class_header_ok
            and fname["status"] == "OK"
            and outer_ok
        )
        if full_valid:
            result["full_valid"] += 1
            result["matched_samples"].append({
                "chunk": chunk_index,
                "index": object_index,
                "object": object_address,
                "vtable": header["vtable"],
                "vtable_exec_slots": executable_slots,
                "flags": header["flags"],
                "class": header["class_private"],
                "class_index": class_header["internal_index"],
                "fname_id": header["fname_entry_id"],
                "fname_number_raw": header["fname_number_raw"],
                "name": fname["value"],
                "outer": header["outer"],
            })
    result["chunk_matches"] = by_chunk
    return result


def run_self_tests():
    object_bytes = struct.pack(
        "<QI i Q II Q",
        0x100000100,
        0x31,
        123,
        0x200000100,
        77,
        0xFFFFFFFF,
        0x300000100,
    )
    parsed_header = parse_object_header(object_bytes)
    if parsed_header is None or parsed_header["internal_index"] != 123:
        fail("Object-header parser self-test failed")

    fname_none = parse_fname_entry_bytes(b"\x1e\x01None", 6)
    if fname_none["status"] != "OK" or fname_none["value"] != "None":
        fail("FName None entry self-test failed")
    fname_wide = parse_fname_entry_bytes(
        struct.pack("<H", (4 << 6) | 1) + "Тест".encode("utf-16le"),
        10,
    )
    if fname_wide["status"] != "OK" or fname_wide["value"] != "Тест":
        fail("Wide FName entry self-test failed")

    if (EXPECTED_ARRAY_HEADER[2] // EXPECTED_ARRAY_HEADER[4]) != 65536:
        fail("UObject chunk-size arithmetic self-test failed")
    if (EXPECTED_ARRAY_HEADER[3] + 65535) // 65536 != EXPECTED_ARRAY_HEADER[5]:
        fail("UObject active-chunk arithmetic self-test failed")
    if FNAME_REGISTRY_CANDIDATE + FNAME_ALLOCATOR_OFFSET + 0x10 != FNAME_REGISTRY_CANDIDATE + FNAME_BLOCKS_OFFSET:
        fail("FName block-table offset self-test failed")

    print("OBJECT_HEADER_PARSER_SELF_TEST=PASS")
    print("FNAME_ENTRY_DECODER_SELF_TEST=PASS")
    print("UOBJECT_CHUNK_ARITHMETIC_SELF_TEST=PASS")
    print("FNAME_BLOCK_TABLE_OFFSET_SELF_TEST=PASS")


def inspect(core_path, report_path):
    if not core_path.is_file():
        fail(f"Core file not found: {core_path}")
    fd = os.open(core_path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        before = os.fstat(fd)
        if before.st_size != EXPECTED_CORE_BYTES:
            fail(f"Core size mismatch: expected={EXPECTED_CORE_BYTES} actual={before.st_size}")
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed_core = core_reader.parse_core_segments(data, before.st_size)
            main, slide, image_count = inspect_main_image(data)
            space = core_reader.CoreAddressSpace(
                data, parsed_core["segments"], before.st_size
            )
            lines = [
                "SILVER PALACE 1.0.0.41 OBJECT ARRAY AND FNAME CANDIDATE VALIDATION",
                "====================================================================",
                "Purpose=Validate new-build UObject array/chunk/item and FName pool candidates without historical UObject controls.",
                f"CORE_PATH={core_path}",
                f"CORE_BYTES={before.st_size}",
                f"ALL_IMAGE_INFOS_COUNT={image_count}",
                f"MAIN_IMAGE_PATH={main['path']}",
                f"MAIN_IMAGE_UUID={main['uuid']}",
                f"MAIN_IMAGE_SLIDE=0x{slide:X}",
                "OLD_CONTROL_OBJECTS_USED=NO",
                "OLD_OBJECT_COUNT_USED=NO",
                "OLD_FNAME_ENTRY_IDS_USED=NO",
                "OLD_SQLITE_INPUTS_OPENED=NO",
                "PROCESS_ATTACHED=NO",
                "LIVE_MEMORY_READ=NO",
                "",
                "FNAME_ALLOCATOR_CANDIDATE",
            ]

            fname_info = inspect_fname_allocator(space)
            initialized_count = len(fname_info["blocks"])
            fname_blocks_ok = (
                fname_info["unique_blocks"]
                and fname_info["aligned_blocks"]
                and fname_info["all_mapped"]
                and all(fname_info["full_block_ranges"])
            )
            lookahead_null = all(pointer == 0 for pointer in fname_info["lookahead"])
            none_ok = (
                fname_info["none_entry"]["status"] == "OK"
                and fname_info["none_entry"]["value"] == "None"
            )
            lines.extend([
                f"FNAME_REGISTRY_CANDIDATE=0x{fname_info['registry']:X}",
                f"FNAME_ALLOCATOR_CANDIDATE=0x{fname_info['allocator']:X}",
                f"FNAME_ALLOCATOR_RAW={fname_info['allocator_raw'].hex()}",
                f"FNAME_CURRENT_BLOCK={fname_info['current_block']}",
                f"FNAME_CURRENT_CURSOR=0x{fname_info['current_cursor']:X}",
                f"FNAME_INITIALIZED_BLOCKS={initialized_count}",
                f"FNAME_UNIQUE_BLOCK_POINTERS={int(fname_info['unique_blocks'])}",
                f"FNAME_ALIGNED_BLOCK_POINTERS={int(fname_info['aligned_blocks'])}",
                f"FNAME_ALL_BLOCK_POINTERS_FILE_BACKED={int(fname_info['all_mapped'])}",
                f"FNAME_FULL_BLOCK_RANGES_FILE_BACKED={sum(fname_info['full_block_ranges'])}/{initialized_count}",
                f"FNAME_LOOKAHEAD_SLOTS={len(fname_info['lookahead'])}",
                f"FNAME_LOOKAHEAD_ALL_NULL={int(lookahead_null)}",
                f"FNAME_ID_ZERO_STATUS={fname_info['none_entry']['status']}",
                f"FNAME_ID_ZERO_DECODED={fname_info['none_entry'].get('value')!r}",
                f"FNAME_ID_ZERO_HEADER=0x{fname_info['none_entry'].get('header', 0):04X}",
                f"FNAME_BLOCK_SIZE_CANDIDATE=0x{FNAME_BLOCK_BYTES_CANDIDATE:X}",
                f"FNAME_ALLOCATOR_STRUCTURE_CANDIDATE={'PASS' if fname_blocks_ok else 'PARTIAL'}",
                f"FNAME_NONE_ENTRY_CROSSCHECK={'PASS' if none_ok else 'FAIL'}",
                "FNAME_BLOCK_POINTERS",
            ])
            for index, (pointer, status) in enumerate(zip(
                fname_info["blocks"], fname_info["block_statuses"]
            )):
                lines.append(
                    f"  BLOCK index={index} pointer=0x{pointer:X} status={status} "
                    f"full_range={int(fname_info['full_block_ranges'][index])}"
                )
            lines.append("FNAME_LOOKAHEAD")
            for index, pointer in enumerate(fname_info["lookahead"]):
                lines.append(f"  SLOT index={initialized_count + index} pointer=0x{pointer:X}")

            lines.extend(["", "FNAME_BLOCK_ZERO_INITIAL_ENTRIES"])
            offset = 0
            block_zero = fname_info["blocks"][0]
            for index in range(24):
                header_read = space.read(block_zero + offset, 2)
                if header_read.status != "OK":
                    lines.append(f"  ENTRY index={index} offset=0x{offset:X} status={header_read.status}")
                    break
                header = struct.unpack("<H", header_read.data)[0]
                length = header >> 6
                wide = bool(header & 1)
                payload_size = length * (2 if wide else 1)
                if length <= 0 or length > MAX_FNAME_LENGTH or payload_size > MAX_DECODED_NAME_BYTES:
                    lines.append(
                        f"  ENTRY index={index} offset=0x{offset:X} "
                        f"header=0x{header:04X} status=INVALID_HEADER"
                    )
                    break
                raw = space.read(block_zero + offset, 2 + payload_size)
                parsed_entry = parse_fname_entry_bytes(
                    raw.data if raw.status == "OK" else b"",
                    FNAME_BLOCK_BYTES_CANDIDATE - offset,
                )
                if parsed_entry["status"] != "OK":
                    lines.append(
                        f"  ENTRY index={index} offset=0x{offset:X} "
                        f"header=0x{header:04X} status={parsed_entry['status']}"
                    )
                    break
                lines.append(
                    f"  ENTRY index={index} offset=0x{offset:X} "
                    f"header=0x{header:04X} wide={int(wide)} "
                    f"length={length} name={parsed_entry['value']!r}"
                )
                offset += parsed_entry["aligned_size"]
                if offset >= fname_info["current_cursor"]:
                    break

            lines.extend(["", "UOBJECT_ARRAY_HEADER_CANDIDATE"])
            array_read = space.read(UOBJECT_ARRAY_CANDIDATE, 0x20)
            if array_read.status != "OK":
                fail(f"UObject array candidate unreadable: {array_read.status}")
            array_header = struct.unpack("<QQIIII", array_read.data)
            (objects_pointer, preallocated, max_elements, num_elements,
             max_chunks, num_chunks) = array_header
            lines.extend([
                f"UOBJECT_ARRAY_HEADER_VA=0x{UOBJECT_ARRAY_CANDIDATE:X}",
                f"ARRAY_HEADER_RAW={array_read.data.hex()}",
                f"OBJECTS_POINTER=0x{objects_pointer:X}",
                f"PREALLOCATED_OBJECTS=0x{preallocated:X}",
                f"MAX_ELEMENTS={max_elements}",
                f"NUM_ELEMENTS={num_elements}",
                f"MAX_CHUNKS={max_chunks}",
                f"NUM_CHUNKS={num_chunks}",
                f"EXPECTED_ARRAY_HEADER_MATCH={int(array_header == EXPECTED_ARRAY_HEADER)}",
            ])

            arithmetic_ok = (
                max_chunks > 0
                and max_elements % max_chunks == 0
                and (num_elements + (max_elements // max_chunks) - 1) // (max_elements // max_chunks) == num_chunks
                and max_elements == max_chunks * (max_elements // max_chunks)
                and 0 <= num_elements <= max_elements
                and num_chunks <= max_chunks
            )
            chunk_size = max_elements // max_chunks if max_chunks else 0
            lines.extend([
                f"INFERRED_CHUNK_SIZE={chunk_size}",
                f"CHUNK_CAPACITY_ARITHMETIC={'PASS' if arithmetic_ok else 'FAIL'}",
                f"PREALLOCATED_POINTER_NULL={int(preallocated == 0)}",
            ])
            if not arithmetic_ok or chunk_size <= 0:
                fail("UObject array candidate header arithmetic failed")

            table_read = space.read(objects_pointer, max_chunks * 8)
            if table_read.status != "OK":
                fail(f"UObject chunk table unreadable: {table_read.status}")
            chunk_pointers = [
                struct.unpack_from("<Q", table_read.data, index * 8)[0]
                for index in range(max_chunks)
            ]
            active_chunks = chunk_pointers[:num_chunks]
            inactive_chunks = chunk_pointers[num_chunks:]
            chunk_statuses = [
                space.classify(pointer)[0] if pointer else "NULL"
                for pointer in active_chunks
            ]
            active_unique = len(set(active_chunks)) == len(active_chunks)
            active_mapped = all(status == "FILE_BACKED" for status in chunk_statuses)
            inactive_null = all(pointer == 0 for pointer in inactive_chunks)
            lines.extend([
                f"CHUNK_TABLE_VA=0x{objects_pointer:X}",
                f"CHUNK_TABLE_SLOTS={len(chunk_pointers)}",
                f"ACTIVE_CHUNK_POINTERS={len(active_chunks)}",
                f"ACTIVE_CHUNKS_UNIQUE={int(active_unique)}",
                f"ACTIVE_CHUNKS_ALL_FILE_BACKED={int(active_mapped)}",
                f"INACTIVE_CHUNKS_ALL_NULL={int(inactive_null)}",
                "CHUNK_POINTERS",
            ])
            for index, pointer in enumerate(chunk_pointers):
                status = (
                    space.classify(pointer)[0] if pointer else "NULL"
                )
                lines.append(
                    f"  CHUNK index={index} pointer=0x{pointer:X} status={status}"
                )

            if not active_unique or not active_mapped or not inactive_null:
                fail("UObject chunk pointer table did not pass basic pointer checks")

            object_cache = {}
            class_cache = {}
            vtable_cache = {}
            layout_results = []
            for stride in ITEM_STRIDES:
                for pointer_offset in ITEM_POINTER_OFFSETS:
                    if pointer_offset + 8 > stride:
                        continue
                    evaluated = evaluate_item_layout(
                        space, active_chunks, num_elements, chunk_size,
                        stride, pointer_offset, fname_info,
                        object_cache, class_cache, vtable_cache
                    )
                    layout_results.append(evaluated)
            layout_results.sort(
                key=lambda item: (
                    item["full_valid"],
                    item["object_index_matches"],
                    item["fname_decoded"],
                    item["class_header_valid"],
                    item["vtable_executable_slots"],
                ),
                reverse=True,
            )
            lines.extend(["", "ITEM_LAYOUT_CANDIDATE_RANKING"])
            for index, item in enumerate(layout_results[:20]):
                chunk_match_text = ",".join(
                    f"{chunk}:{count}" for chunk, count in sorted(item["chunk_matches"].items())
                )
                lines.append(
                    f"  RANK={index + 1} stride=0x{item['stride']:X} "
                    f"pointer_offset=0x{item['pointer_offset']:X} "
                    f"attempted={item['attempted']} object_readable={item['object_readable']} "
                    f"index_matches={item['object_index_matches']} "
                    f"vtable_mapped={item['vtable_mapped']} "
                    f"vtable_exec_slots={item['vtable_executable_slots']} "
                    f"class_headers={item['class_header_valid']} "
                    f"fname_decoded={item['fname_decoded']} "
                    f"full_valid={item['full_valid']} "
                    f"chunk_matches=[{chunk_match_text}]"
                )

            best = layout_results[0] if layout_results else None
            best_unique = (
                best is not None
                and best["full_valid"] >= 12
                and len(best["chunk_matches"]) >= 4
                and (
                    len(layout_results) == 1
                    or best["full_valid"] > layout_results[1]["full_valid"]
                    or (
                        best["full_valid"] == layout_results[1]["full_valid"]
                        and best["object_index_matches"] > layout_results[1]["object_index_matches"]
                    )
                )
            )
            if best is not None:
                lines.extend([
                    "",
                    "BEST_ITEM_LAYOUT_CANDIDATE",
                    f"CHUNK_SIZE={chunk_size}",
                    f"ITEM_STRIDE=0x{best['stride']:X}",
                    f"OBJECT_POINTER_OFFSET=0x{best['pointer_offset']:X}",
                    f"SAMPLED_OBJECTS={best['attempted']}",
                    f"OBJECT_INDEX_MATCHES={best['object_index_matches']}",
                    f"FNAME_DECODES={best['fname_decoded']}",
                    f"CLASS_HEADERS_VALID={best['class_header_valid']}",
                    f"VTABLE_EXECUTABLE_SLOTS_TOTAL={best['vtable_executable_slots']}",
                    f"FULL_VALID_SAMPLES={best['full_valid']}",
                    f"VALIDATED_CHUNK_COUNT={len(best['chunk_matches'])}",
                    f"LAYOUT_UNIQUE_BY_SAMPLE={'YES' if best_unique else 'NO'}",
                    "VALIDATED_OBJECT_SAMPLES",
                ])
                for sample in best["matched_samples"][:40]:
                    lines.append(
                        f"  chunk={sample['chunk']} index={sample['index']} "
                        f"object=0x{sample['object']:X} vtable=0x{sample['vtable']:X} "
                        f"vtable_exec_slots={sample['vtable_exec_slots']} "
                        f"flags=0x{sample['flags']:X} "
                        f"class=0x{sample['class']:X} class_index={sample['class_index']} "
                        f"fname_id={sample['fname_id']} "
                        f"fname_number_raw=0x{sample['fname_number_raw']:08X} "
                        f"name={sample['name']!r} outer=0x{sample['outer']:X}"
                    )

            fname_good = fname_blocks_ok and none_ok and lookahead_null
            array_good = (
                arithmetic_ok
                and active_unique
                and active_mapped
                and inactive_null
            )
            if best_unique:
                item_status = "UNIQUE_MULTI_CHUNK_INTERNALINDEX_AND_CLASS_FNAME_VALIDATION"
            elif best is not None and best["object_index_matches"] >= 4:
                item_status = "PARTIAL_INTERNALINDEX_LAYOUT_CANDIDATE"
            else:
                item_status = "UNRESOLVED"

            after = os.fstat(fd)
            unchanged = (
                before.st_dev == after.st_dev
                and before.st_ino == after.st_ino
                and before.st_size == after.st_size
                and before.st_mtime_ns == after.st_mtime_ns
            )
            lines.extend([
                "",
                "VALIDATION_SUMMARY",
                f"FNAME_ALLOCATOR_VALIDATION={'PASS' if fname_good else 'PARTIAL'}",
                f"UOBJECT_ARRAY_HEADER_VALIDATION={'PASS' if array_good else 'PARTIAL'}",
                f"UOBJECT_ITEM_LAYOUT_VALIDATION={item_status}",
                f"CORE_FILE_METADATA_UNCHANGED={int(unchanged)}",
                f"ReadRequests={space.read_requests}",
                f"ReadSuccesses={space.read_successes}",
                f"ReadFailures={space.read_failures}",
                f"BytesReturned={space.bytes_returned}",
                "CORE_OPEN_MODE=O_RDONLY",
                "CORE_MAPPING_MODE=ACCESS_READ",
                "CoreModified=NO",
                "ProcessAttached=NO",
                "LiveMemoryRead=NO",
                "GameMemoryWritten=NO",
                "IDAChanged=NO",
                "SQLiteOpened=NO",
                "FULL_UOBJECT_REGISTRY_EXPORT=NOT_RUN",
                "STAGE5_CONFIG_CHANGED=NO",
            ])
            if not unchanged:
                fail("Core file metadata changed during validation")
            if fname_good and array_good and best_unique:
                lines.append("STATUS=PASS")
            else:
                lines.append("STATUS=PARTIAL")
    finally:
        os.close(fd)

    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    report_text = "\n".join(lines) + "\n"
    print(report_text, end="")
    print(f"REPORT_PATH={report_path}")
    try:
        result = subprocess.run(
            ["/usr/bin/pbcopy"], input=report_text,
            text=True, capture_output=True, check=False
        )
        print(f"CLIPBOARD_STATUS=EXIT_{result.returncode}")
    except Exception as exc:
        print(f"CLIPBOARD_STATUS=ERROR_{type(exc).__name__}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--core", type=Path, default=DEFAULT_CORE)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.self_test:
        run_self_tests()
        return
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = args.report or (
        REPORT_ROOT / f"SilverPalace_Registry_Candidate_Validation_1.0.0.41_{stamp}.txt"
    )
    try:
        inspect(args.core, report_path)
    except Exception as exc:
        failure = [
            "SILVER PALACE 1.0.0.41 OBJECT ARRAY AND FNAME CANDIDATE VALIDATION",
            f"CORE_PATH={args.core}",
            "STATUS=FAILED",
            f"REASON={type(exc).__name__}: {exc}",
            "CoreModified=NO",
            "ProcessAttached=NO",
            "LiveMemoryRead=NO",
            "GameMemoryWritten=NO",
            "IDAChanged=NO",
            "SQLiteOpened=NO",
            "TRACEBACK:",
            traceback.format_exc().rstrip(),
        ]
        if not report_path.exists():
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text("\n".join(failure) + "\n", encoding="utf-8")
        print("\n".join(failure), file=sys.stderr)
        print(f"REPORT_PATH={report_path}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
