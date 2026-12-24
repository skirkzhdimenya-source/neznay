#!/usr/bin/env python3
from __future__ import annotations

import collections
import hashlib
import json
import mmap
import os
import struct
import sys
import time
import traceback
from pathlib import Path

import uenum_tail_storage_recon_cp88 as cp88

CORE = cp88.CORE
DATASET = cp88.DATASET
REPORT_DIR = cp88.REPORT_DIR
TAG = os.environ.get("SP_REPORT_TAG") or time.strftime("%Y%m%d_%H%M%S")
REPORT_PATH = REPORT_DIR / f"SilverPalace_UEnum_Split_FName_Value_Recon_CP90R1_{TAG}.txt"

EXPECTED_CORE_BYTES = cp88.EXPECTED_CORE_BYTES
EXPECTED_DATASET_BYTES = cp88.EXPECTED_DATASET_BYTES
EXPECTED_DATASET_SHA256 = cp88.EXPECTED_DATASET_SHA256
EXPECTED_UENUM_OBJECTS = cp88.EXPECTED_UENUM_OBJECTS

TAIL_BASE = 0x28
TAIL_BYTES = 0x60
CANDIDATE_STARTS = tuple(range(0x28, 0x61, 8))
MAX_VALUES = 4096
MAX_ARRAY_BYTES = 16 * 1024 * 1024
MAX_SAMPLES_PER_CANDIDATE = 4
MAX_SUCCESS_SAMPLES = 8

REPORT = [
    "SILVER PALACE UENUM SPLIT FNAME/VALUE STORAGE RECONNAISSANCE — CP90R1",
    "=====================================================================",
    "Read-only scan of the existing core. Tests data-driven candidates for separate FName and int64 arrays with a shared count.",
    "UE FNameData documentation is treated only as a candidate shape; no target-build member offset or name is assumed.",
    "No object allocation extent is inferred from this bounded early-tail window.",
]

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def clear_low_tag(pointer):
    return pointer & ~1

def parse_candidate_record(raw, local_offset, layout):
    if layout == "PTR_PTR_COUNT_20":
        fmt = "<QQI"
    elif layout == "PTR_COUNT_PTR_20":
        fmt = "<QIQ"
    elif layout == "PTR_COUNT_AUX_PTR":
        fmt = "<QIIQ"
    elif layout == "PTR_PTR_COUNT_AUX":
        fmt = "<QQII"
    else:
        raise ValueError(f"unknown candidate layout {layout!r}")
    record_bytes = struct.calcsize(fmt)
    if local_offset < 0 or local_offset + record_bytes > len(raw):
        return None
    fields = struct.unpack_from(fmt, raw, local_offset)
    if layout == "PTR_PTR_COUNT_20":
        ptr_a, ptr_b, count = fields
        aux = None
    elif layout == "PTR_COUNT_PTR_20":
        ptr_a, count, ptr_b = fields
        aux = None
    elif layout == "PTR_COUNT_AUX_PTR":
        ptr_a, count, aux, ptr_b = fields
    else:
        ptr_a, ptr_b, count, aux = fields
    return {
        "ptr_a_raw": ptr_a,
        "ptr_b_raw": ptr_b,
        "count": count,
        "aux_raw": aux,
        "record_bytes": record_bytes,
    }

def decode_split_arrays(names_raw, values_raw, count, resolver):
    if count <= 0 or len(names_raw) != count * 8 or len(values_raw) != count * 8:
        return {"status": "SIZE_MISMATCH", "entries": []}
    entries = []
    statuses = collections.Counter()
    for index in range(count):
        entry_id, number_raw = struct.unpack_from("<II", names_raw, index * 8)
        value = struct.unpack_from("<q", values_raw, index * 8)[0]
        decoded = resolver(entry_id)
        status = decoded.get("decode_status", "MISSING_STATUS")
        statuses[status] += 1
        name = decoded.get("base_name")
        entries.append({
            "index": index,
            "entry_id": entry_id,
            "fname_number_raw": number_raw,
            "name_status": status,
            "name": name,
            "value": value,
        })
    all_valid = (
        len(entries) == count
        and statuses.get("OK", 0) == count
        and all(
            isinstance(item["name"], str)
            and bool(item["name"])
            and all(ch.isprintable() or ch in "\t\r\n" for ch in item["name"])
            for item in entries
        )
    )
    return {
        "status": "ALL_NAMES_VALID" if all_valid else "PARTIAL_OR_INVALID_NAMES",
        "all_names_valid": all_valid,
        "decode_status_counts": dict(statuses),
        "entries": entries,
    }

def evaluate_candidate(space, row, raw_tail, start, layout, orientation, pointer_mode, resolver):
    local_offset = start - TAIL_BASE
    parsed = parse_candidate_record(raw_tail, local_offset, layout)
    base = {
        "enum": row["name"],
        "class": row["class_name"],
        "registry_index": row["registry_index"],
        "object_va": row["object_va"],
        "start": start,
        "layout": layout,
        "orientation": orientation,
        "pointer_mode": pointer_mode,
    }
    if parsed is None:
        return {**base, "status": "RECORD_OUT_OF_BOUNDS"}

    ptr_a_raw = parsed["ptr_a_raw"]
    ptr_b_raw = parsed["ptr_b_raw"]
    if pointer_mode == "RAW":
        ptr_a = ptr_a_raw
        ptr_b = ptr_b_raw
    elif pointer_mode == "CLEAR_LOW_BIT0":
        ptr_a = clear_low_tag(ptr_a_raw)
        ptr_b = clear_low_tag(ptr_b_raw)
    else:
        return {**base, "status": "UNKNOWN_POINTER_MODE"}

    if orientation == "A_NAMES_B_VALUES":
        names_raw_ptr, values_raw_ptr = ptr_a_raw, ptr_b_raw
        names_ptr, values_ptr = ptr_a, ptr_b
    else:
        names_raw_ptr, values_raw_ptr = ptr_b_raw, ptr_a_raw
        names_ptr, values_ptr = ptr_b, ptr_a

    count = parsed["count"]
    base.update({
        "ptr_a_raw": f"0x{ptr_a_raw:X}",
        "ptr_b_raw": f"0x{ptr_b_raw:X}",
        "names_ptr_raw": f"0x{names_raw_ptr:X}",
        "values_ptr_raw": f"0x{values_raw_ptr:X}",
        "names_ptr": f"0x{names_ptr:X}",
        "values_ptr": f"0x{values_ptr:X}",
        "names_tag_bit0": names_raw_ptr & 1,
        "values_tag_bit0": values_raw_ptr & 1,
        "count": count,
        "aux_raw": None if parsed["aux_raw"] is None else f"0x{parsed['aux_raw']:X}",
        "record_bytes": parsed["record_bytes"],
    })

    if count == 0:
        return {**base, "status": "ZERO_COUNT"}
    if count > MAX_VALUES or count * 8 > MAX_ARRAY_BYTES:
        return {**base, "status": "COUNT_GUARD"}
    if names_ptr == 0:
        return {**base, "status": "NULL_NAMES_POINTER"}
    if values_ptr == 0:
        return {**base, "status": "NULL_VALUES_POINTER"}
    if names_ptr == values_ptr:
        return {**base, "status": "SHARED_ARRAY_POINTER"}

    names_status = cp88.pointer_status(space, names_ptr)
    values_status = cp88.pointer_status(space, values_ptr)
    if names_status != "FILE_BACKED":
        return {**base, "status": "NAMES_POINTER_" + names_status}
    if values_status != "FILE_BACKED":
        return {**base, "status": "VALUES_POINTER_" + values_status}

    names_bytes, names_read = cp88.read_exact(space, names_ptr, count * 8)
    if names_bytes is None:
        return {**base, "status": "NAMES_READ_" + names_read.status}
    values_bytes, values_read = cp88.read_exact(space, values_ptr, count * 8)
    if values_bytes is None:
        return {**base, "status": "VALUES_READ_" + values_read.status}

    decoded = decode_split_arrays(names_bytes, values_bytes, count, resolver)
    entries = decoded.get("entries", [])
    values = [entry["value"] for entry in entries]
    names = [entry["name"] for entry in entries if isinstance(entry.get("name"), str)]
    base.update({
        "status": decoded["status"],
        "decode_status_counts": decoded.get("decode_status_counts", {}),
        "all_names_valid": decoded.get("all_names_valid", False),
        "unique_decoded_names": len(set(names)),
        "duplicate_name_occurrences": len(names) - len(set(names)),
        "value_min": min(values) if values else None,
        "value_max": max(values) if values else None,
        "value_duplicate_occurrences": len(values) - len(set(values)),
        "entries": entries,
    })
    return base

def candidate_key(item):
    return (
        item["start"],
        item["layout"],
        item["orientation"],
        item["pointer_mode"],
    )

def run_self_test():
    sample = bytearray(0x60)
    struct.pack_into("<QIIQ", sample, 0x08, 0x1000, 2, 0xA5A5, 0x2000)
    parsed_a = parse_candidate_record(sample, 0x08, "PTR_COUNT_AUX_PTR")
    require(parsed_a == {
        "ptr_a_raw": 0x1000,
        "ptr_b_raw": 0x2000,
        "count": 2,
        "aux_raw": 0xA5A5,
        "record_bytes": 24,
    }, "SELF_TEST_LAYOUT_A_FAILED")

    struct.pack_into("<QQII", sample, 0x20, 0x3000, 0x4000, 2, 0x55AA)
    parsed_b = parse_candidate_record(sample, 0x20, "PTR_PTR_COUNT_AUX")
    require(parsed_b == {
        "ptr_a_raw": 0x3000,
        "ptr_b_raw": 0x4000,
        "count": 2,
        "aux_raw": 0x55AA,
        "record_bytes": 24,
    }, "SELF_TEST_LAYOUT_B_FAILED")

    struct.pack_into("<QQI", sample, 0x30, 0x5000, 0x6000, 2)
    parsed_c = parse_candidate_record(sample, 0x30, "PTR_PTR_COUNT_20")
    require(parsed_c == {
        "ptr_a_raw": 0x5000,
        "ptr_b_raw": 0x6000,
        "count": 2,
        "aux_raw": None,
        "record_bytes": 20,
    }, "SELF_TEST_LAYOUT_C_FAILED")

    struct.pack_into("<QIQ", sample, 0x40, 0x7000, 2, 0x8000)
    parsed_d = parse_candidate_record(sample, 0x40, "PTR_COUNT_PTR_20")
    require(parsed_d == {
        "ptr_a_raw": 0x7000,
        "ptr_b_raw": 0x8000,
        "count": 2,
        "aux_raw": None,
        "record_bytes": 20,
    }, "SELF_TEST_LAYOUT_D_FAILED")

    require(clear_low_tag(0x1001) == 0x1000, "SELF_TEST_TAG_MASK_FAILED")
    require(clear_low_tag(0x1000) == 0x1000, "SELF_TEST_UNTAGGED_POINTER_FAILED")

    names = bytearray(16)
    values = bytearray(16)
    struct.pack_into("<II", names, 0, 7, 0)
    struct.pack_into("<II", names, 8, 8, 3)
    struct.pack_into("<q", values, 0, -4)
    struct.pack_into("<q", values, 8, 42)
    name_map = {7: "Alpha", 8: "Beta"}
    decoded = decode_split_arrays(
        bytes(names),
        bytes(values),
        2,
        lambda entry_id: {
            "decode_status": "OK" if entry_id in name_map else "NOT_FOUND",
            "base_name": name_map.get(entry_id),
        },
    )
    require(decoded["status"] == "ALL_NAMES_VALID", "SELF_TEST_SPLIT_DECODE_FAILED")
    require([entry["value"] for entry in decoded["entries"]] == [-4, 42],
            "SELF_TEST_INT64_VALUES_FAILED")
    require([entry["fname_number_raw"] for entry in decoded["entries"]] == [0, 3],
            "SELF_TEST_FNAME_NUMBER_FAILED")
    print("CP90R1_SELF_TEST=PASS")
    print("CP90R1_SELF_TEST_CASES=9")

def run():
    started = time.perf_counter()
    require(not REPORT_PATH.exists(), f"REFUSING_TO_OVERWRITE={REPORT_PATH}")
    require(CORE.is_file(), f"EXISTING_CORE_MISSING={CORE}")
    require(CORE.stat().st_size == EXPECTED_CORE_BYTES,
            f"CORE_SIZE_MISMATCH={CORE.stat().st_size}")
    require(DATASET.is_file(), f"REGISTRY_DATASET_MISSING={DATASET}")
    dataset_before_size = DATASET.stat().st_size
    dataset_before_sha = sha256_file(DATASET)
    require(dataset_before_size == EXPECTED_DATASET_BYTES,
            f"REGISTRY_SIZE_MISMATCH={dataset_before_size}")
    require(dataset_before_sha == EXPECTED_DATASET_SHA256,
            f"REGISTRY_SHA256_MISMATCH={dataset_before_sha}")

    rows = cp88.load_registry()
    fd = os.open(CORE, os.O_RDONLY)
    try:
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed = cp88.core_reader.parse_core_segments(data, CORE.stat().st_size)
            require(parsed["header"]["filetype"] == cp88.core_reader.MH_CORE,
                    "CORE_NOT_MH_CORE")
            require(parsed["header"]["cpu"] == cp88.core_reader.CPU_TYPE_ARM64,
                    "CORE_NOT_ARM64")
            space = cp88.core_reader.CoreAddressSpace(data, parsed["segments"], CORE.stat().st_size)

            images = cp88.discovery.find_main_image_slide(data, parsed["segments"])
            require(len(images) == 1, f"EMBEDDED_MAIN_IMAGE_MATCHES={len(images)}")
            _, image_meta = images[0]
            runtime_array = cp88.PREFERRED_ARRAY_ADDRESS + image_meta["slide"]
            require(runtime_array == cp88.EXPECTED_RUNTIME_ARRAY_ADDRESS,
                    f"RUNTIME_ARRAY_ADDRESS_MISMATCH=0x{runtime_array:X}")

            array_raw, array_read = cp88.read_exact(space, runtime_array, 0x20)
            require(array_raw is not None, f"UOBJECT_ARRAY_HEADER_READ_FAILED={array_read.status}")
            array_header = struct.unpack("<QQIIII", array_raw)
            require(array_header == cp88.EXPECTED_ARRAY_HEADER,
                    f"UOBJECT_ARRAY_HEADER_MISMATCH={array_header!r}")
            objects_pointer, _, max_elements, num_elements, max_chunks, num_chunks = array_header
            require(max_elements == 0x100000 and num_elements == cp88.EXPECTED_REGISTRY_RECORDS
                    and max_chunks == cp88.MAX_CHUNKS and num_chunks == 6,
                    f"UOBJECT_ARRAY_COUNTS_MISMATCH={array_header!r}")

            chunk_raw, chunk_read = cp88.read_exact(space, objects_pointer, cp88.MAX_CHUNKS * 8)
            require(chunk_raw is not None, f"UOBJECT_CHUNK_TABLE_READ_FAILED={chunk_read.status}")
            chunk_pointers = list(struct.unpack("<" + "Q" * cp88.MAX_CHUNKS, chunk_raw))
            require(sum(pointer != 0 for pointer in chunk_pointers) == 6,
                    "UOBJECT_ACTIVE_CHUNK_COUNT_MISMATCH")
            for index, pointer in enumerate(chunk_pointers):
                if index < num_chunks:
                    require(cp88.pointer_status(space, pointer) == "FILE_BACKED",
                            f"UOBJECT_CHUNK_NOT_FILE_BACKED_{index}=0x{pointer:X}")
                else:
                    require(pointer == 0, f"UOBJECT_INACTIVE_CHUNK_NON_NULL_{index}")

            blocks, current_block, current_cursor, name_cache = cp88.read_name_pool(space)
            verified_rows = cp88.verify_object_registry(space, rows, chunk_pointers, num_elements)

            def resolver(entry_id):
                return cp88.registry_producer.resolve_name(
                    space, entry_id, blocks, current_block, current_cursor, name_cache
                )

            stats = {}
            total_tail_reads = 0
            tail_read_failures = collections.Counter()
            candidate_evaluations = 0
            successful_samples = collections.defaultdict(list)
            failure_samples = collections.defaultdict(list)

            layouts = (
                "PTR_PTR_COUNT_20",
                "PTR_COUNT_PTR_20",
                "PTR_COUNT_AUX_PTR",
                "PTR_PTR_COUNT_AUX",
            )
            orientations = ("A_NAMES_B_VALUES", "B_NAMES_A_VALUES")

            for row in verified_rows:
                tail_raw, tail_read = cp88.read_exact(
                    space, row["object_va"] + TAIL_BASE, TAIL_BYTES
                )
                if tail_raw is None:
                    tail_read_failures[tail_read.status] += 1
                    continue
                total_tail_reads += 1

                for start in CANDIDATE_STARTS:
                    local_offset = start - TAIL_BASE
                    for layout in layouts:
                        parsed_candidate = parse_candidate_record(tail_raw, local_offset, layout)
                        if parsed_candidate is None:
                            continue
                        ptr_a = parsed_candidate["ptr_a_raw"]
                        ptr_b = parsed_candidate["ptr_b_raw"]
                        modes = ["RAW"]
                        if (ptr_a & 1) or (ptr_b & 1):
                            modes.append("CLEAR_LOW_BIT0")

                        for orientation in orientations:
                            for pointer_mode in modes:
                                item = evaluate_candidate(
                                    space, row, tail_raw, start, layout,
                                    orientation, pointer_mode, resolver
                                )
                                key = candidate_key(item)
                                if key not in stats:
                                    stats[key] = {
                                        "status_counts": collections.Counter(),
                                        "class_status_counts": collections.defaultdict(collections.Counter),
                                        "cdo_status_counts": collections.defaultdict(collections.Counter),
                                        "valid_rows": 0,
                                        "evaluated_rows": 0,
                                        "clear_low_bit_evaluations": 0,
                                    }
                                bucket = stats[key]
                                bucket["evaluated_rows"] += 1
                                if pointer_mode == "CLEAR_LOW_BIT0":
                                    bucket["clear_low_bit_evaluations"] += 1
                                bucket["status_counts"][item["status"]] += 1
                                bucket["class_status_counts"][row["class_name"]][item["status"]] += 1
                                class_key = "CDO" if row["object_flags"] & 0x10 else "NON_CDO"
                                bucket["cdo_status_counts"][class_key][item["status"]] += 1
                                candidate_evaluations += 1

                                if item["status"] == "ALL_NAMES_VALID":
                                    bucket["valid_rows"] += 1
                                    if len(successful_samples[key]) < MAX_SUCCESS_SAMPLES:
                                        successful_samples[key].append({
                                            "enum": row["name"],
                                            "class": row["class_name"],
                                            "registry_index": row["registry_index"],
                                            "object_va": f"0x{row['object_va']:X}",
                                            "start": f"+0x{start:X}",
                                            "layout": layout,
                                            "orientation": orientation,
                                            "pointer_mode": pointer_mode,
                                            "names_ptr_raw": item["names_ptr_raw"],
                                            "values_ptr_raw": item["values_ptr_raw"],
                                            "names_ptr": item["names_ptr"],
                                            "values_ptr": item["values_ptr"],
                                            "tag_bits": [item["names_tag_bit0"], item["values_tag_bit0"]],
                                            "count": item["count"],
                                            "aux_raw": item["aux_raw"],
                                            "entries": item["entries"][:8],
                                        })
                                elif len(failure_samples[key]) < MAX_SAMPLES_PER_CANDIDATE:
                                    failure_samples[key].append({
                                        "enum": row["name"],
                                        "class": row["class_name"],
                                        "object_va": f"0x{row['object_va']:X}",
                                        "status": item["status"],
                                        "start": f"+0x{start:X}",
                                        "layout": layout,
                                        "orientation": orientation,
                                        "pointer_mode": pointer_mode,
                                        "ptr_a_raw": item.get("ptr_a_raw"),
                                        "ptr_b_raw": item.get("ptr_b_raw"),
                                        "count": item.get("count"),
                                        "aux_raw": item.get("aux_raw"),
                                    })

            ordered = sorted(
                stats.items(),
                key=lambda pair: (
                    pair[1]["valid_rows"],
                    pair[1]["status_counts"].get("ALL_NAMES_VALID", 0),
                ),
                reverse=True,
            )

            output = [
                "SILVER PALACE UENUM SPLIT FNAME/VALUE STORAGE RECONNAISSANCE — CP90R1",
                "=====================================================================",
                f"CORE_PATH={CORE}",
                f"CORE_BYTES={CORE.stat().st_size}",
                f"CORE_SEGMENTS={len(parsed['segments'])}",
                f"EMBEDDED_MAIN_IMAGE_SLIDE=0x{image_meta['slide']:X}",
                f"UOBJECT_ARRAY_RUNTIME_ADDRESS=0x{runtime_array:X}",
                f"UOBJECT_ARRAY_HEADER={array_header!r}",
                f"UENUM_REGISTRY_ROWS={len(rows)}",
                f"UENUM_OBJECT_HEADER_AND_ITEM_VERIFIED={len(verified_rows)}/{len(rows)}",
                f"UENUM_TAIL_READ_BASE=+0x{TAIL_BASE:X}",
                f"UENUM_TAIL_READ_BYTES=0x{TAIL_BYTES:X}",
                f"UENUM_TAIL_READ_RANGE=+0x{TAIL_BASE:X}..+0x{TAIL_BASE + TAIL_BYTES - 1:X}",
                f"UENUM_CANDIDATE_STARTS={[f'+0x{x:X}' for x in CANDIDATE_STARTS]!r}",
                f"UENUM_TAIL_READS={total_tail_reads}",
                f"UENUM_TAIL_READ_FAILURES={dict(tail_read_failures)!r}",
                f"FNAME_CURRENT_BLOCK={current_block}",
                f"FNAME_CURRENT_CURSOR=0x{current_cursor:X}",
                "FNAME_DECODER_SOURCE=uobject_registry_full_export.resolve_name",
                "POINTER_TAG_TEST=raw plus low-bit-0-cleared candidate; raw values and tag bit are preserved",
                "POINTER_TAG_MASK_IS_A_TARGET_BUILD_FACT=NO",
                "LAYOUT_A=ptr_a:u64,ptr_b:u64,count:u32 (20-byte field footprint)",
                "LAYOUT_B=ptr_a:u64,count:u32,ptr_b:u64 (20-byte field footprint)",
                "LAYOUT_C=ptr_a:u64,count:u32,aux:u32,ptr_b:u64 (24-byte candidate)",
                "LAYOUT_D=ptr_a:u64,ptr_b:u64,count:u32,aux:u32 (24-byte candidate)",
                "FNAME_DATA_PUBLIC_SHAPE=TaggedNames pointer, TaggedValues pointer, NumValues int32 (UE5.8 API documentation; candidate shape only)",
                "ORIENTATIONS=A_NAMES_B_VALUES and B_NAMES_A_VALUES",
                "ARRAY_ELEMENT_SHAPES=FName stride 8 bytes; int64 stride 8 bytes",
                f"MAX_VALUES={MAX_VALUES}",
                f"CANDIDATE_EVALUATIONS={candidate_evaluations}",
                f"CANDIDATE_LAYOUT_COUNT={len(stats)}",
            ]

            for index, (key, bucket) in enumerate(ordered, 1):
                start, layout, orientation, pointer_mode = key
                output.extend([
                    "",
                    f"CANDIDATE_{index}_KEY=(+0x{start:X},{layout},{orientation},{pointer_mode})",
                    f"CANDIDATE_{index}_VALID_ENUM_ROWS={bucket['valid_rows']}/{bucket['evaluated_rows']}",
                    f"CANDIDATE_{index}_EVALUATED_ROWS={bucket['evaluated_rows']}",
                    f"CANDIDATE_{index}_CLEAR_LOW_BIT_EVALUATIONS={bucket['clear_low_bit_evaluations']}",
                    f"CANDIDATE_{index}_ALL_VERIFIED_UENUM_ROWS={len(verified_rows)}",
                    f"CANDIDATE_{index}_STATUS_COUNTS={dict(bucket['status_counts'])!r}",
                    f"CANDIDATE_{index}_CLASS_STATUS_COUNTS={ {k: dict(v) for k,v in bucket['class_status_counts'].items()}!r}",
                    f"CANDIDATE_{index}_CDO_STATUS_COUNTS={ {k: dict(v) for k,v in bucket['cdo_status_counts'].items()}!r}",
                    f"CANDIDATE_{index}_SUCCESS_SAMPLES={json.dumps(successful_samples[key], ensure_ascii=False, sort_keys=True)}",
                    f"CANDIDATE_{index}_FAILURE_SAMPLES={json.dumps(failure_samples[key], ensure_ascii=False, sort_keys=True)}",
                ])

            dataset_after_size = DATASET.stat().st_size
            dataset_after_sha = sha256_file(DATASET)
            require((dataset_after_size, dataset_after_sha) ==
                    (dataset_before_size, dataset_before_sha),
                    "REGISTRY_DATASET_CHANGED_DURING_SCAN")

            output.extend([
                "",
                "SAFETY_AND_LIMITS",
                "CORE_OPEN_MODE=O_RDONLY",
                "CORE_MMAP_ACCESS=ACCESS_READ",
                "CORE_MODIFIED=NO",
                "NEW_CORE_CAPTURE=NO",
                "PROCESS_ATTACHED=NO",
                "LIVE_PROCESS_MEMORY_READ=NO",
                "GAME_MEMORY_WRITTEN=NO",
                "IDA_OPENED=NO",
                "IDA_MODIFIED=NO",
                "REGISTRY_DATASET_MODIFIED=NO",
                "SQLITE_OPENED=NO",
                "UOBJECT_ALLOCATION_EXTENT=NOT_VALIDATED",
                "MEMBER_OFFSETS=UNPROMOTED_CANDIDATES_ONLY",
                "SEMANTIC_PROMOTION=NO",
                f"REGISTRY_BYTES_AFTER={dataset_after_size}",
                f"REGISTRY_SHA256_AFTER={dataset_after_sha}",
                "CP90R1_STATUS=RECONNAISSANCE_COMPLETE",
            ])

    finally:
        os.close(fd)

    report_text = "\n".join(output) + "\n"
    with REPORT_PATH.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(report_text)

    print(report_text, end="")
    print(f"CP90R1_REPORT_PATH={REPORT_PATH}")
    print(f"CP90R1_REPORT_BYTES={REPORT_PATH.stat().st_size}")
    print(f"CP90R1_REPORT_SHA256={sha256_file(REPORT_PATH)}")
    print("CP90R1_FINAL_STATUS=PASS")
    print(f"CP90R1_ELAPSED_SECONDS={time.perf_counter() - started:.3f}")

def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        run_self_test()
        return
    try:
        run()
    except Exception as exc:
        failure = [
            "SILVER PALACE UENUM SPLIT FNAME/VALUE STORAGE RECONNAISSANCE — CP90R1",
            "RUN_STATUS=FAILED",
            f"REASON={type(exc).__name__}: {exc}",
            "TRACEBACK:",
            traceback.format_exc().rstrip(),
            f"CORE_PATH={CORE}",
            "CORE_MODIFIED=NO",
            "NEW_CORE_CAPTURE=NO",
            "PROCESS_ATTACHED=NO",
            "LIVE_PROCESS_MEMORY_READ=NO",
            "GAME_MEMORY_WRITTEN=NO",
            "IDA_MODIFIED=NO",
            "REGISTRY_DATASET_MODIFIED=NO",
        ]
        if REPORT_DIR.is_dir() and not REPORT_PATH.exists():
            REPORT_PATH.write_text("\n".join(failure) + "\n", encoding="utf-8")
        print("\n".join(failure), file=sys.stderr, flush=True)
        if REPORT_PATH.exists():
            print(f"CP90R1_REPORT_PATH={REPORT_PATH}", file=sys.stderr)
        raise SystemExit(1)

if __name__ == "__main__":
    main()
