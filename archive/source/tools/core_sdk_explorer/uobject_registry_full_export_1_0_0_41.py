#!/usr/bin/env python3
import gzip
import hashlib
import json
import mmap
import os
import struct
import subprocess
import sys
import time
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

import core_address_space_probe as core_reader
import core_all_image_infos_probe as image_infos_reader
import guobjectarray_discovery_probe as discovery

RUN_TAG = time.strftime("%Y%m%d_%H%M%S")
CORE = Path.home() / "sp.multikey_1.0.0.41_full.core"
DATASET = Path("archive/data") / f"SilverPalace_UObject_Registry_1.0.0.41_{RUN_TAG}.jsonl.gz"
DATASET_PARTIAL = Path(str(DATASET) + ".partial")
REPORT = Path("archive/reports/probes") / f"SilverPalace_UObject_Registry_1.0.0.41_{RUN_TAG}.txt"
REPORT_PARTIAL = Path(str(REPORT) + ".partial")

EXPECTED_CORE_BYTES = 11_599_642_624
EXPECTED_MAIN_UUID = "149022eb5fdb350f8818f8ab7ae9daa0"
EXPECTED_RUNTIME_SLIDE = 0x75C000
PREFERRED_ARRAY_ADDRESS = 0x10D535EB8
HISTORICAL_RUNTIME_ARRAY_ADDRESS = 0x10DC91EB8
EXPECTED_ARRAY_HEADER = (0x9BAB961D0, 0, 0x100000, 385_051, 16, 6)

NAME_REGISTRY = 0x10D949E00
ALLOCATOR = NAME_REGISTRY + 0xC0
BLOCKS_OFFSET = 0x10
EXPECTED_NAME_STATE = (163, 0x1372A)
EXPECTED_NAME_LOOKAHEAD = 8

CHUNK_SIZE = 65_536
ITEM_STRIDE = 0x18
ITEM_POINTER_OFFSET = 0
MAX_CHUNKS = 16
NAME_BLOCK_BYTES = 0x20000
MAX_NAME_LENGTH = 0x3FF
READ_BUFFER_BYTES = 1024 * 1024
GZIP_LEVEL = 1

CONTROL_OBJECTS = {
    0: (0x9BAB96270, 2224, "/Script/CoreUObject"),
    1: (0x10EFFC970, 523, "Object"),
    2: (0x9BAB96310, 26276, "/Script/Engine"),
    3: (0x9B7B70810, 531, "Actor"),
}

REPORT_LINES = [
    "SILVER PALACE 1.0.0.41 FULL UObject REGISTRY EXPORT",
    "===================================================",
    "Every NumElements index is emitted once to gzip JSONL, including NULL and error rows.",
    "FName word 0 is treated as the validated entry ID; FName word 1 is preserved raw without interpretation.",
    "Object and class names are base FNameEntry strings only; no numeric suffix is synthesized.",
    "Outer is preserved as an address/status link for later hierarchy reconstruction.",
    "Only the 1.0.0.41 full core and globals proven by its read-only registry validation are used.",
    "Mode: read-only mmap; no process attach, live memory, game write or IDA operation.",
]


def fail(message):
    raise RuntimeError(message)


def read_exact(space, address, size):
    result = space.read(address, size)
    if result.status == "OK" and len(result.data) == size:
        return result.data, result
    return None, result


def pointer_status(space, value):
    if value == 0:
        return "NULL"
    return space.classify(value)[0]


def resolve_name(space, entry_id, block_pointers, current_block, current_cursor, cache):
    cached = cache.get(entry_id)
    if cached is not None:
        return cached

    block_index = entry_id >> 16
    offset_units = entry_id & 0xFFFF
    offset_bytes = offset_units * 2
    result = {
        "entry_id": entry_id,
        "block_index": block_index,
        "offset_bytes": offset_bytes,
        "decode_status": "UNRESOLVED",
        "base_name": None,
        "wide": None,
        "length": None,
    }

    if block_index > current_block or block_index >= len(block_pointers):
        result["decode_status"] = "BLOCK_GT_CURRENT"
    elif pointer_status(space, block_pointers[block_index]) != "FILE_BACKED":
        result["decode_status"] = "BLOCK_NOT_FILE_BACKED"
    elif offset_bytes + 2 > NAME_BLOCK_BYTES:
        result["decode_status"] = "HEADER_OUTSIDE_BLOCK"
    elif block_index == current_block and offset_bytes >= current_cursor:
        result["decode_status"] = "AT_OR_AFTER_CURRENT_CURSOR"
    else:
        header_raw, header_read = read_exact(
            space,
            block_pointers[block_index] + offset_bytes,
            2,
        )
        if header_raw is None:
            result["decode_status"] = "HEADER_" + header_read.status
        else:
            header = struct.unpack("<H", header_raw)[0]
            wide = bool(header & 1)
            length = header >> 6
            result.update({
                "header_raw": header,
                "wide": wide,
                "length": length,
            })
            if length <= 0 or length > MAX_NAME_LENGTH:
                result["decode_status"] = "INVALID_LENGTH"
            else:
                payload_size = length * (2 if wide else 1)
                entry_end = offset_bytes + 2 + payload_size
                if entry_end > NAME_BLOCK_BYTES:
                    result["decode_status"] = "ENTRY_OVERRUN_BLOCK"
                elif block_index == current_block and entry_end > current_cursor:
                    result["decode_status"] = "ENTRY_OVERRUN_CURRENT_CURSOR"
                else:
                    payload_raw, payload_read = read_exact(
                        space,
                        block_pointers[block_index] + offset_bytes + 2,
                        payload_size,
                    )
                    if payload_raw is None:
                        result["decode_status"] = "PAYLOAD_" + payload_read.status
                    else:
                        try:
                            value = payload_raw.decode(
                                "utf-16le" if wide else "utf-8",
                                errors="strict",
                            )
                            result.update({
                                "decode_status": "OK",
                                "base_name": value,
                                "printable": all(
                                    char.isprintable() or char in "\t\r\n"
                                    for char in value
                                ),
                                "raw_entry_hex": (header_raw + payload_raw).hex(),
                                "next_offset_bytes": (entry_end + 1) & ~1,
                            })
                        except UnicodeDecodeError as exc:
                            result.update({
                                "decode_status": "DECODE_ERROR",
                                "decode_error": str(exc),
                                "raw_entry_hex": (header_raw + payload_raw).hex(),
                            })

    cache[entry_id] = result
    return result


def decode_object_header(space, address):
    raw, result = read_exact(space, address, 0x28)
    if raw is None:
        return None, result
    value = {
        "vtable_va": struct.unpack_from("<Q", raw, 0x00)[0],
        "object_flags": struct.unpack_from("<I", raw, 0x08)[0],
        "internal_index": struct.unpack_from("<i", raw, 0x0C)[0],
        "class_private_va": struct.unpack_from("<Q", raw, 0x10)[0],
        "fname_entry_id": struct.unpack_from("<I", raw, 0x18)[0],
        "fname_word1_raw": struct.unpack_from("<I", raw, 0x1C)[0],
        "outer_va": struct.unpack_from("<Q", raw, 0x20)[0],
        "raw_header_hex": raw.hex(),
    }
    value["vtable_status"] = pointer_status(space, value["vtable_va"])
    value["class_private_status"] = pointer_status(space, value["class_private_va"])
    value["outer_status"] = pointer_status(space, value["outer_va"])
    return value, result


def registry_item_address(chunk_pointers, object_index):
    chunk_index = object_index // CHUNK_SIZE
    local_index = object_index % CHUNK_SIZE
    if chunk_index >= len(chunk_pointers):
        return chunk_index, local_index, None
    return (
        chunk_index,
        local_index,
        chunk_pointers[chunk_index] + local_index * ITEM_STRIDE,
    )


def resolve_class(space, class_pointer, chunk_pointers, num_elements, name_blocks,
                  current_block, current_cursor, name_cache, class_cache):
    cached = class_cache.get(class_pointer)
    if cached is not None:
        return cached

    result = {
        "class_va": class_pointer,
        "pointer_status": pointer_status(space, class_pointer),
        "header_status": "NOT_READ",
        "class_registry_match": None,
        "class_registry_status": "NOT_CHECKED",
        "class_name": None,
    }
    if result["pointer_status"] != "FILE_BACKED":
        result["header_status"] = "SKIPPED_POINTER_" + result["pointer_status"]
        class_cache[class_pointer] = result
        return result

    class_obj, class_read = decode_object_header(space, class_pointer)
    if class_obj is None:
        result["header_status"] = class_read.status
        class_cache[class_pointer] = result
        return result

    result["header_status"] = "OK"
    result["object"] = class_obj
    class_index = class_obj["internal_index"]
    result["class_registry_index"] = class_index

    if not (0 <= class_index < num_elements):
        result["class_registry_status"] = "INDEX_OUT_OF_RANGE"
    else:
        _, _, class_item_va = registry_item_address(chunk_pointers, class_index)
        item_raw, item_read = read_exact(space, class_item_va, 8)
        result["class_registry_item_va"] = class_item_va
        if item_raw is None:
            result["class_registry_status"] = "ITEM_READ_" + item_read.status
        else:
            registered_pointer = struct.unpack("<Q", item_raw)[0]
            result["registered_object_va"] = registered_pointer
            result["class_registry_match"] = registered_pointer == class_pointer
            result["class_registry_status"] = (
                "MATCH" if result["class_registry_match"] else "POINTER_MISMATCH"
            )

    result["class_name"] = resolve_name(
        space,
        class_obj["fname_entry_id"],
        name_blocks,
        current_block,
        current_cursor,
        name_cache,
    )
    class_cache[class_pointer] = result
    return result


def record_row(space, object_index, chunk_pointers, num_elements, name_blocks,
               current_block, current_cursor, name_cache, class_cache):
    chunk_index, local_index, item_va = registry_item_address(chunk_pointers, object_index)
    row = {
        "record_type": "uobject_registry_entry",
        "registry_index": object_index,
        "chunk_index": chunk_index,
        "chunk_local_index": local_index,
        "item_va": f"0x{item_va:X}",
        "item_read_status": "NOT_READ",
        "item_raw_hex": None,
        "item_u32": None,
        "object_va": None,
        "object_pointer_status": None,
        "object_header_status": "NOT_READ",
        "object": None,
        "class": None,
        "outer_va": None,
        "outer_pointer_status": None,
        "row_status": "UNRESOLVED",
        "errors": [],
    }

    item_raw, item_read = read_exact(space, item_va, ITEM_STRIDE)
    if item_raw is None:
        row["item_read_status"] = item_read.status
        row["errors"].append("ITEM_READ_" + item_read.status)
        row["row_status"] = "ITEM_READ_FAILED"
        return row

    row["item_read_status"] = "OK"
    row["item_raw_hex"] = item_raw.hex()
    row["item_u32"] = [
        f"0x{value:08X}" for value in struct.unpack("<6I", item_raw)
    ]
    object_pointer = struct.unpack_from("<Q", item_raw, ITEM_POINTER_OFFSET)[0]
    row["object_va"] = f"0x{object_pointer:X}"
    object_status = pointer_status(space, object_pointer)
    row["object_pointer_status"] = object_status

    if object_pointer == 0:
        row["row_status"] = "NULL_ITEM"
        return row
    if object_status != "FILE_BACKED":
        row["errors"].append("OBJECT_POINTER_" + object_status)
        row["row_status"] = "OBJECT_POINTER_INVALID"
        return row

    obj, object_read = decode_object_header(space, object_pointer)
    if obj is None:
        row["object_header_status"] = object_read.status
        row["errors"].append("OBJECT_HEADER_READ_" + object_read.status)
        row["row_status"] = "OBJECT_HEADER_READ_FAILED"
        return row

    row["object_header_status"] = "OK"
    index_match = obj["internal_index"] == object_index
    obj["internal_index_match"] = index_match
    obj["name"] = resolve_name(
        space,
        obj["fname_entry_id"],
        name_blocks,
        current_block,
        current_cursor,
        name_cache,
    )
    row["object"] = obj
    row["outer_va"] = f"0x{obj['outer_va']:X}"
    row["outer_pointer_status"] = obj["outer_status"]

    if not index_match:
        row["errors"].append("INTERNAL_INDEX_MISMATCH")
    if obj["vtable_status"] != "FILE_BACKED":
        row["errors"].append("OBJECT_VTABLE_" + obj["vtable_status"])
    if obj["name"]["decode_status"] != "OK":
        row["errors"].append("OBJECT_NAME_" + obj["name"]["decode_status"])
    if obj["outer_va"] != 0 and obj["outer_status"] != "FILE_BACKED":
        row["errors"].append("OUTER_POINTER_" + obj["outer_status"])

    class_info = resolve_class(
        space,
        obj["class_private_va"],
        chunk_pointers,
        num_elements,
        name_blocks,
        current_block,
        current_cursor,
        name_cache,
        class_cache,
    )
    row["class"] = class_info

    if class_info["pointer_status"] != "FILE_BACKED":
        row["errors"].append("CLASS_POINTER_" + class_info["pointer_status"])
    elif class_info["header_status"] != "OK":
        row["errors"].append("CLASS_HEADER_" + class_info["header_status"])
    else:
        class_obj = class_info["object"]
        if class_obj["vtable_status"] != "FILE_BACKED":
            row["errors"].append("CLASS_VTABLE_" + class_obj["vtable_status"])
        if class_obj["class_private_status"] != "FILE_BACKED":
            row["errors"].append("CLASS_META_POINTER_" + class_obj["class_private_status"])
        if class_info["class_registry_status"] != "MATCH":
            row["errors"].append("CLASS_REGISTRY_" + class_info["class_registry_status"])
        if class_info["class_name"]["decode_status"] != "OK":
            row["errors"].append("CLASS_NAME_" + class_info["class_name"]["decode_status"])

    if row["errors"]:
        if "INTERNAL_INDEX_MISMATCH" in row["errors"]:
            row["row_status"] = "INTERNAL_INDEX_MISMATCH"
        else:
            row["row_status"] = "PARTIAL"
    else:
        row["row_status"] = "OK"
    return row


def verify_main_image_infos(data, expected_slide):
    parsed = image_infos_reader.parse_core_notes(data)
    note = parsed["all_image_infos_note"]
    info = image_infos_reader.parse_image_infos_payload(data, note["offset"], note["size"])
    exact = [
        row for row in info["entries"]
        if row["uuid"] == EXPECTED_MAIN_UUID
        and row["path"]
        and Path(row["path"]).name == "SilverPalaceClient"
    ]
    uuid_matches = [row for row in info["entries"] if row["uuid"] == EXPECTED_MAIN_UUID]
    if len(exact) != 1 or len(uuid_matches) != 1:
        fail(f"Main image identity is not unique: exact={len(exact)} uuid={len(uuid_matches)}")
    main = exact[0]
    text_segments = [row for row in main["segments"] if row["name"] == "__TEXT"]
    if len(text_segments) != 1:
        fail(f"Main image __TEXT count is {len(text_segments)}")
    runtime_text = text_segments[0]["vmaddr"]
    slide = runtime_text - 0x100000000
    if slide != expected_slide:
        fail(f"Main image slide mismatch: expected=0x{expected_slide:X} actual=0x{slide:X}")
    if main["load_address"] != runtime_text or main["currently_executing"] != 1:
        fail("Main image load address/execution state mismatch")
    return main, info["image_count"]


def verify_known_names(space, name_blocks, current_block, current_cursor, cache):
    tests = (
        (0, "None"),
        (531, "Actor"),
    )
    results = []
    REPORT_LINES.append("")
    REPORT_LINES.append("NEW BUILD FNAME ENTRY CROSS-CHECKS")
    for entry_id, expected in tests:
        decoded = resolve_name(
            space, entry_id, name_blocks, current_block, current_cursor, cache
        )
        matched = decoded["decode_status"] == "OK" and decoded["base_name"] == expected
        REPORT_LINES.append(
            f"KNOWN_NAME id={entry_id} expected={expected!r} "
            f"actual={decoded.get('base_name')!r} status={decoded['decode_status']} "
            f"match={int(matched)}"
        )
        results.append(matched)
    if not all(results):
        fail("One or more 1.0.0.41 FName cross-checks failed")
    return len(results)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(READ_BUFFER_BYTES)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def verify_jsonl_gzip(path, expected_records):
    records = 0
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        for expected_index, line in enumerate(handle):
            if not line.endswith("\n"):
                fail(f"JSONL record {expected_index} has no terminating newline")
            record = json.loads(line)
            if record.get("record_type") != "uobject_registry_entry":
                fail(f"Unexpected record type at JSONL line {expected_index}")
            if record.get("registry_index") != expected_index:
                fail(
                    f"JSONL index/order mismatch at line {expected_index}: "
                    f"observed={record.get('registry_index')!r}"
                )
            records += 1
    if records != expected_records:
        fail(
            f"JSONL readback count mismatch: read={records} "
            f"expected={expected_records}"
        )
    return records


class FakeAddressSpace:
    def __init__(self, base, data):
        self.base = base
        self.data = data

    def classify(self, address):
        if self.base <= address < self.base + len(self.data):
            return "FILE_BACKED", []
        return "UNMAPPED", []

    def read(self, address, size):
        if self.base <= address and address + size <= self.base + len(self.data):
            start = address - self.base
            return SimpleNamespace(status="OK", data=bytes(self.data[start:start + size]))
        return SimpleNamespace(status="UNMAPPED", data=b"")


def run_self_test():
    base = 0x1000
    block = bytearray(NAME_BLOCK_BYTES)
    narrow = "SPMapStatus".encode("utf-8")
    struct.pack_into("<H", block, 0, len(narrow) << 6)
    block[2:2 + len(narrow)] = narrow

    wide_text = "Серебро"
    wide = wide_text.encode("utf-16le")
    wide_offset = 0x40
    struct.pack_into("<H", block, wide_offset, (len(wide_text) << 6) | 1)
    block[wide_offset + 2:wide_offset + 2 + len(wide)] = wide

    fake = FakeAddressSpace(base, block)
    cache = {}
    narrow_result = resolve_name(fake, 0, [base], 0, 0x100, cache)
    wide_entry_id = wide_offset // 2
    wide_result = resolve_name(fake, wide_entry_id, [base], 0, 0x100, cache)

    if narrow_result["decode_status"] != "OK" or narrow_result["base_name"] != "SPMapStatus":
        fail(f"Self-test narrow name failed: {narrow_result!r}")
    if wide_result["decode_status"] != "OK" or wide_result["base_name"] != wide_text:
        fail(f"Self-test wide name failed: {wide_result!r}")
    if PREFERRED_ARRAY_ADDRESS + EXPECTED_RUNTIME_SLIDE != HISTORICAL_RUNTIME_ARRAY_ADDRESS:
        fail("1.0.0.41 UObject array slide translation self-test failed")
    if EXPECTED_ARRAY_HEADER[2] != EXPECTED_ARRAY_HEADER[4] * CHUNK_SIZE:
        fail("1.0.0.41 UObject array capacity self-test failed")
    if (EXPECTED_ARRAY_HEADER[3] + CHUNK_SIZE - 1) // CHUNK_SIZE != EXPECTED_ARRAY_HEADER[5]:
        fail("1.0.0.41 UObject active chunk count self-test failed")
    if NAME_REGISTRY + 0xC0 != ALLOCATOR or ALLOCATOR + BLOCKS_OFFSET != NAME_REGISTRY + 0xD0:
        fail("1.0.0.41 FName allocator address self-test failed")
    if len(CONTROL_OBJECTS) != 4 or set(CONTROL_OBJECTS) != {0, 1, 2, 3}:
        fail("1.0.0.41 sample control set self-test failed")
    print("SELF_TEST=PASS")
    print("NARROW_NAME=SPMapStatus")
    print(f"WIDE_NAME={wide_text}")
    print("FNAME_NAME_CACHE=PASS")
    print("BUILD_1_0_0_41_PROFILE_SELF_TEST=PASS")


def write_report(status, started, extra_lines=None):
    lines = list(REPORT_LINES)
    lines.extend(extra_lines or [])
    lines.extend([
        "",
        f"RUN_STATUS={status}",
        f"ElapsedSeconds={time.perf_counter() - started:.3f}",
    ])
    report_partial = REPORT_PARTIAL
    with report_partial.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    os.replace(report_partial, REPORT)


def run_export():
    started = time.perf_counter()
    if not CORE.is_file():
        fail(f"Existing core not found: {CORE}")
    core_size = CORE.stat().st_size
    REPORT_LINES.extend([f"Core={CORE}", f"CoreBytes={core_size}"])
    if core_size != EXPECTED_CORE_BYTES:
        fail(
            f"Core size mismatch: expected={EXPECTED_CORE_BYTES} "
            f"actual={core_size}; refusing to use a different snapshot"
        )

    DATASET.parent.mkdir(parents=True, exist_ok=True)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    for output_path in (DATASET, DATASET_PARTIAL, REPORT, REPORT_PARTIAL):
        if output_path.exists():
            fail(f"Refusing to overwrite an existing output: {output_path}")

    fd = os.open(CORE, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    core_stat = os.fstat(fd)
    if core_stat.st_size != EXPECTED_CORE_BYTES:
        os.close(fd)
        fail(f"Opened core size mismatch: {core_stat.st_size}")
    run_status = "FAILED"
    dataset_sha256 = None
    compressed_bytes = 0
    record_count = 0
    counts = Counter()
    chunk_counts = defaultdict(Counter)
    object_name_ids = set()
    class_name_ids = set()
    decoded_object_names = 0
    decoded_class_names = 0
    class_cache = {}
    name_cache = {}
    exception_rows = 0
    error_code_counts = Counter()
    per_chunk_error_counts = defaultdict(Counter)
    control_checks = {}

    try:
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed = core_reader.parse_core_segments(data, core_size)
            space = core_reader.CoreAddressSpace(data, parsed["segments"], core_size)
            images = discovery.find_main_image_slide(data, parsed["segments"])
            REPORT_LINES.extend([
                f"MachFileType={parsed['header']['filetype']}",
                f"MachCPUType=0x{parsed['header']['cpu']:X}",
                f"SegmentCount={len(parsed['segments'])}",
                f"EmbeddedMainImageMatches={len(images)}",
            ])
            if len(images) != 1:
                fail(f"Expected exactly one embedded main image, found {len(images)}")
            _, image = images[0]
            if image["slide"] != EXPECTED_RUNTIME_SLIDE:
                fail(
                    f"Main image slide mismatch: expected=0x{EXPECTED_RUNTIME_SLIDE:X} "
                    f"actual=0x{image['slide']:X}"
                )
            main_image_info, image_count = verify_main_image_infos(data, EXPECTED_RUNTIME_SLIDE)
            runtime_array = PREFERRED_ARRAY_ADDRESS + image["slide"]
            REPORT_LINES.extend([
                f"EmbeddedImageRuntimeHeader=0x{image['runtime_header']:X}",
                f"EmbeddedImagePreferredText=0x{image['preferred_text']:X}",
                f"ComputedSlide=0x{image['slide']:X}",
                f"AllImageInfosCount={image_count}",
                f"MainImagePath={main_image_info['path']}",
                f"MainImageUUID={main_image_info['uuid']}",
                f"MainImageCurrentlyExecuting={main_image_info['currently_executing']}",
                f"RuntimeArrayAddress=0x{runtime_array:X}",
            ])
            if runtime_array != HISTORICAL_RUNTIME_ARRAY_ADDRESS:
                fail(
                    f"Runtime array address mismatch: expected=0x{HISTORICAL_RUNTIME_ARRAY_ADDRESS:X} "
                    f"actual=0x{runtime_array:X}"
                )

            header_raw, header_read = read_exact(space, runtime_array, 0x20)
            if header_raw is None:
                fail("Cannot read validated UObject array header: " + header_read.status)
            array_header = struct.unpack("<QQIIII", header_raw)
            REPORT_LINES.append(
                "ARRAY_HEADER=" + ",".join(f"0x{value:X}" for value in array_header)
            )
            if array_header != EXPECTED_ARRAY_HEADER:
                fail(f"UObject array header mismatch: {array_header!r}")

            objects_pointer, _, max_elements, num_elements, max_chunks, num_chunks = array_header
            if max_elements != max_chunks * CHUNK_SIZE:
                fail("MaxElements no longer matches MaxChunks * 65536")
            if num_chunks != (num_elements + CHUNK_SIZE - 1) // CHUNK_SIZE:
                fail("NumChunks no longer matches ceiling(NumElements / 65536)")
            if num_elements != EXPECTED_ARRAY_HEADER[3] or num_chunks > MAX_CHUNKS:
                fail("Registry count/chunk count outside validated bounds")

            table_raw, table_read = read_exact(space, objects_pointer, MAX_CHUNKS * 8)
            if table_raw is None:
                fail("Cannot read UObject chunk pointer table: " + table_read.status)
            chunk_pointers = []
            for index in range(MAX_CHUNKS):
                pointer = struct.unpack_from("<Q", table_raw, index * 8)[0]
                status = pointer_status(space, pointer)
                REPORT_LINES.append(
                    f"OBJECT_CHUNK index={index} pointer=0x{pointer:X} status={status}"
                )
                chunk_pointers.append(pointer)
                if index < num_chunks and status != "FILE_BACKED":
                    fail(f"Active object chunk {index} is not FILE_BACKED")
                if index >= num_chunks and pointer != 0:
                    fail(f"Inactive object chunk {index} is not NULL")
            if len(set(chunk_pointers[:num_chunks])) != num_chunks:
                fail("Active object chunk pointers are not unique")

            allocator_raw, allocator_read = read_exact(space, ALLOCATOR, 0x20)
            if allocator_raw is None:
                fail("Cannot read FName allocator state: " + allocator_read.status)
            current_block, current_cursor = struct.unpack_from("<II", allocator_raw, 8)
            REPORT_LINES.extend([
                f"NameRegistryVA=0x{NAME_REGISTRY:X}",
                f"AllocatorVA=0x{ALLOCATOR:X}",
                f"CurrentBlock={current_block}",
                f"CurrentByteCursor=0x{current_cursor:X}",
            ])
            if (current_block, current_cursor) != EXPECTED_NAME_STATE:
                fail(
                    f"FName allocator mismatch: block={current_block} "
                    f"cursor=0x{current_cursor:X}"
                )

            name_blocks = []
            for block_index in range(current_block + 1):
                slot_raw, slot_read = read_exact(
                    space,
                    ALLOCATOR + BLOCKS_OFFSET + block_index * 8,
                    8,
                )
                if slot_raw is None:
                    fail(
                        f"FName block pointer {block_index} unreadable: "
                        f"{slot_read.status}"
                    )
                pointer = struct.unpack("<Q", slot_raw)[0]
                block_status = pointer_status(space, pointer)
                if block_status != "FILE_BACKED":
                    fail(f"FName block {block_index} is not FILE_BACKED")
                last_byte_status = pointer_status(space, pointer + NAME_BLOCK_BYTES - 1)
                if last_byte_status != "FILE_BACKED":
                    fail(f"FName block {block_index} full range is not FILE_BACKED")
                name_blocks.append(pointer)
            if len(set(name_blocks)) != current_block + 1:
                fail("FName block pointers are not unique")
            REPORT_LINES.append(
                f"NameBlocksInitialized={len(name_blocks)} unique=1"
            )

            lookahead_nonzero = []
            for block_index in range(
                current_block + 1,
                current_block + 1 + EXPECTED_NAME_LOOKAHEAD,
            ):
                slot_raw, slot_read = read_exact(
                    space,
                    ALLOCATOR + BLOCKS_OFFSET + block_index * 8,
                    8,
                )
                if slot_raw is None:
                    fail(
                        f"FName look-ahead slot {block_index} unreadable: "
                        f"{slot_read.status}"
                    )
                pointer = struct.unpack("<Q", slot_raw)[0]
                if pointer != 0:
                    lookahead_nonzero.append((block_index, pointer))
            REPORT_LINES.append(
                f"NameBlockLookaheadNonzero={len(lookahead_nonzero)} "
                f"values={lookahead_nonzero!r}"
            )
            if lookahead_nonzero:
                fail("FName look-ahead slots after CurrentBlock are not NULL")

            verified_known_names = verify_known_names(
                space,
                name_blocks,
                current_block,
                current_cursor,
                name_cache,
            )
            REPORT_LINES.extend([
                f"KnownFNameChecks={verified_known_names}/2",
                f"DatasetPartialPath={DATASET_PARTIAL}",
                f"DatasetFinalPath={DATASET}",
                f"NumElementsToExport={num_elements}",
                f"ChunkSize={CHUNK_SIZE}",
                f"ItemStride=0x{ITEM_STRIDE:X}",
                "JSONLCompression=gzip level=1 mtime=0",
                "EveryRegistryIndexEmitted=YES",
            ])

            with DATASET_PARTIAL.open("xb") as raw_file:
                with gzip.GzipFile(
                    fileobj=raw_file,
                    mode="wb",
                    compresslevel=GZIP_LEVEL,
                    mtime=0,
                    filename="",
                ) as compressed:
                    for object_index in range(num_elements):
                        chunk_index = object_index // CHUNK_SIZE
                        try:
                            row = record_row(
                                space,
                                object_index,
                                chunk_pointers,
                                num_elements,
                                name_blocks,
                                current_block,
                                current_cursor,
                                name_cache,
                                class_cache,
                            )
                        except Exception as exc:
                            exception_rows += 1
                            row = {
                                "record_type": "uobject_registry_entry",
                                "registry_index": object_index,
                                "chunk_index": chunk_index,
                                "chunk_local_index": object_index % CHUNK_SIZE,
                                "row_status": "ROW_EXCEPTION",
                                "errors": [f"{type(exc).__name__}: {exc}"],
                            }

                        encoded = (
                            json.dumps(
                                row,
                                ensure_ascii=False,
                                separators=(",", ":"),
                            ) + "\n"
                        ).encode("utf-8")
                        compressed.write(encoded)
                        record_count += 1
                        counts[row["row_status"]] += 1
                        chunk_counts[chunk_index][row["row_status"]] += 1
                        for error_code in row.get("errors", []):
                            error_code_counts[error_code] += 1
                            per_chunk_error_counts[chunk_index][error_code] += 1

                        obj = row.get("object")
                        if obj:
                            object_name_ids.add(obj["fname_entry_id"])
                            if obj["name"]["decode_status"] == "OK":
                                decoded_object_names += 1
                            if object_index in CONTROL_OBJECTS:
                                expected_va, expected_id, expected_name = CONTROL_OBJECTS[object_index]
                                control_checks[object_index] = (
                                    row.get("object_va") == f"0x{expected_va:X}"
                                    and obj["fname_entry_id"] == expected_id
                                    and obj["name"]["decode_status"] == "OK"
                                    and obj["name"]["base_name"] == expected_name
                                )

                        class_info = row.get("class")
                        if class_info and class_info.get("header_status") == "OK":
                            class_obj = class_info["object"]
                            class_name_ids.add(class_obj["fname_entry_id"])
                            if class_info["class_name"]["decode_status"] == "OK":
                                decoded_class_names += 1

                        if object_index and object_index % 50_000 == 0:
                            print(
                                f"PROGRESS records={record_count}/{num_elements} "
                                f"last_index={object_index}",
                                flush=True,
                            )

            if record_count != num_elements:
                fail(
                    f"JSONL record count mismatch: wrote={record_count} "
                    f"expected={num_elements}"
                )
            if set(control_checks) != set(CONTROL_OBJECTS):
                fail(
                    "Not all four control objects were encountered: "
                    f"found={sorted(control_checks)}"
                )
            if not all(control_checks.values()):
                fail("One or more control-object name cross-checks failed")

            os.replace(DATASET_PARTIAL, DATASET)
            dataset_readback_records = verify_jsonl_gzip(DATASET, num_elements)
            compressed_bytes = DATASET.stat().st_size
            dataset_sha256 = sha256_file(DATASET)
            error_rows = sum(
                value for key, value in counts.items()
                if key != "OK" and key != "NULL_ITEM"
            )
            run_status = (
                "COMPLETE" if error_rows == 0 and exception_rows == 0
                else "COMPLETE_WITH_RECORDED_ERRORS"
            )

            REPORT_LINES.extend([
                "",
                "EXPORT SUMMARY",
                "BuildVersion=1.0.0.41",
                f"UObjectArrayPreferredVA=0x{PREFERRED_ARRAY_ADDRESS:X}",
                f"UObjectArrayRuntimeVA=0x{runtime_array:X}",
                f"FNameRegistryRuntimeVA=0x{NAME_REGISTRY:X}",
                f"FNameAllocatorRuntimeVA=0x{ALLOCATOR:X}",
                f"FNameCurrentBlock={current_block}",
                f"FNameCurrentCursor=0x{current_cursor:X}",
                f"RecordsWritten={record_count}",
                f"ExpectedRecords={num_elements}",
                f"RecordCountMatches={int(record_count == num_elements)}",
                f"DatasetJSONLReadbackRecords={dataset_readback_records}",
                "DatasetJSONLReadback=PASS",
                f"ErrorRows={error_rows}",
                f"OKRows={counts['OK']}",
                f"NullItems={counts['NULL_ITEM']}",
                f"PartialRows={counts['PARTIAL']}",
                f"InternalIndexMismatchRows={counts['INTERNAL_INDEX_MISMATCH']}",
                f"ObjectPointerInvalidRows={counts['OBJECT_POINTER_INVALID']}",
                f"ObjectHeaderReadFailedRows={counts['OBJECT_HEADER_READ_FAILED']}",
                f"ItemReadFailedRows={counts['ITEM_READ_FAILED']}",
                f"RowExceptionCount={exception_rows}",
                f"ObjectNamesDecoded={decoded_object_names}",
                f"ClassNamesDecoded={decoded_class_names}",
                f"UniqueObjectNameEntryIds={len(object_name_ids)}",
                f"UniqueClassNameEntryIds={len(class_name_ids)}",
                f"ClassHeaderCacheEntries={len(class_cache)}",
                f"FNameEntryCacheEntries={len(name_cache)}",
                f"ControlObjectsVerified={sum(control_checks.values())}/4",
                "ControlObjectSource=1.0.0.41 validation sample",
                f"CompressedDatasetBytes={compressed_bytes}",
                f"DatasetSHA256={dataset_sha256}",
                "",
                "ERROR_CODE_COUNTS",
            ])
            for error_code in sorted(error_code_counts):
                REPORT_LINES.append(f"ERROR {error_code}={error_code_counts[error_code]}")

            REPORT_LINES.extend(["", "PER_CHUNK_STATUS_COUNTS"])
            for chunk_index in sorted(chunk_counts):
                summary = " ".join(
                    f"{key}={chunk_counts[chunk_index][key]}"
                    for key in sorted(chunk_counts[chunk_index])
                )
                REPORT_LINES.append(f"CHUNK index={chunk_index} {summary}")
                if per_chunk_error_counts[chunk_index]:
                    for error_code in sorted(per_chunk_error_counts[chunk_index]):
                        REPORT_LINES.append(
                            f"CHUNK_ERROR index={chunk_index} {error_code}="
                            f"{per_chunk_error_counts[chunk_index][error_code]}"
                        )

            after = os.fstat(fd)
            core_unchanged = (
                after.st_dev == core_stat.st_dev
                and after.st_ino == core_stat.st_ino
                and after.st_size == core_stat.st_size
                and after.st_mtime_ns == core_stat.st_mtime_ns
            )
            if not core_unchanged:
                fail("Core file metadata changed during export")
            REPORT_LINES.extend([
                "",
                "READ STATISTICS",
                f"CORE_FILE_METADATA_UNCHANGED={int(core_unchanged)}",
                f"ReadRequests={space.read_requests}",
                f"ReadSuccesses={space.read_successes}",
                f"ReadFailures={space.read_failures}",
                f"BytesReturned={space.bytes_returned}",
                "CoreAccess=read-only",
                "CoreModified=NO",
                "NewCoreCapture=NO",
                "ProcessAttached=NO",
                "LiveMemoryRead=NO",
                "GameMemoryWritten=NO",
                "IDAChanged=NO",
                f"Dataset={DATASET}",
                f"DatasetExists={int(DATASET.is_file())}",
                f"DatasetBytes={compressed_bytes}",
                f"DatasetSHA256={dataset_sha256}",
            ])
    finally:
        os.close(fd)

    write_report(run_status, started)
    print("\n".join(REPORT_LINES), flush=True)
    print(f"DATASET_PATH={DATASET}")
    print(f"REPORT_PATH={REPORT}")
    print(f"RUN_STATUS={run_status}")
    try:
        clip = subprocess.run(
            ["/usr/bin/pbcopy"],
            input=str(DATASET) + "\n" + str(REPORT),
            text=True,
            capture_output=True,
            check=False,
        )
        print(f"CLIPBOARD_STATUS=EXIT_{clip.returncode}")
    except Exception as exc:
        print(f"CLIPBOARD_STATUS=ERROR_{type(exc).__name__}")


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        run_self_test()
        return
    started = time.perf_counter()
    try:
        run_export()
    except Exception as exc:
        failure_lines = list(REPORT_LINES) + [
            "",
            "RUN_STATUS=FAILED",
            f"REASON={type(exc).__name__}: {exc}",
            "TRACEBACK:",
            traceback.format_exc().rstrip(),
            f"DatasetPartialExists={int(DATASET_PARTIAL.exists())}",
            f"DatasetPartialPath={DATASET_PARTIAL}",
            "CoreAccess=read-only",
            "CoreModified=NO",
            "NewCoreCapture=NO",
            "ProcessAttached=NO",
            "LiveMemoryRead=NO",
            "GameMemoryWritten=NO",
            "IDAChanged=NO",
            f"ElapsedSeconds={time.perf_counter() - started:.3f}",
        ]
        try:
            if not REPORT.exists() and not REPORT_PARTIAL.exists():
                with REPORT_PARTIAL.open("x", encoding="utf-8", newline="\n") as handle:
                    handle.write("\n".join(failure_lines) + "\n")
                os.replace(REPORT_PARTIAL, REPORT)
        except Exception:
            pass
        print("\n".join(failure_lines), file=sys.stderr, flush=True)
        print(f"REPORT_PATH={REPORT}", file=sys.stderr)
        if DATASET_PARTIAL.exists():
            print(f"PARTIAL_DATASET_PATH={DATASET_PARTIAL}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
