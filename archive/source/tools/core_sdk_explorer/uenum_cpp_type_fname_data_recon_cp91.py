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
REPORT_PATH = REPORT_DIR / f"SilverPalace_UEnum_CppType_FNameData_Recon_CP91_{TAG}.txt"

EXPECTED_CORE_BYTES = cp88.EXPECTED_CORE_BYTES
EXPECTED_DATASET_BYTES = cp88.EXPECTED_DATASET_BYTES
EXPECTED_DATASET_SHA256 = cp88.EXPECTED_DATASET_SHA256
EXPECTED_UENUM_OBJECTS = cp88.EXPECTED_UENUM_OBJECTS

CPP_TYPE_OFFSET = 0x30
FNAME_DATA_OFFSET = 0x40
READ_BYTES = 0x40
MAX_CPP_TYPE_UNITS = 4096
MAX_VALUES = 4096
MAX_ARRAY_BYTES = 16 * 1024 * 1024
MAX_SAMPLES = 8
MASK_MODES = (
    ("RAW", 0),
    ("MASK_LOW1_DOCUMENTED", 1),
    ("MASK_LOW3_ALIGNMENT_DIAGNOSTIC_ONLY", 7),
)
SELECTED_ENUMS = {
    "EStreamingSourcePriority",
    "EConstraintType",
    "EComponentPhysicsStateChange",
    "EControlRigDrawHierarchyMode",
    "EPhysBodyOp",
}

REPORT = [
    "SILVER PALACE UENUM CppType / FNameData FIELD RECONNAISSANCE — CP91",
    "=====================================================================",
    "Bounded read-only validation of the candidate FString at +0x30 and FNameData record at +0x40.",
    "The documented low-bit-0 mask is tested separately from an alignment-only low-3 diagnostic; the latter is not assumed to be an Unreal rule.",
    "No target-build member names, offsets, pointer masks or UObject allocation extent are promoted by this probe.",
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

def clear_low_bits(pointer, bit_count):
    return pointer & ~((1 << bit_count) - 1)

def parse_fstring_header(raw, offset=0):
    if offset < 0 or offset + 16 > len(raw):
        return None
    data, num, maximum = struct.unpack_from("<QII", raw, offset)
    return {"data": data, "num": num, "max": maximum}

def parse_fname_data_header(raw, offset=0):
    if offset < 0 or offset + 20 > len(raw):
        return None
    names, values, num_values = struct.unpack_from("<QQI", raw, offset)
    return {
        "tagged_names": names,
        "tagged_values": values,
        "num_values": num_values,
        "record_bytes": 20,
    }

def decode_cpp_type(space, header):
    result = {
        "status": "NOT_TESTED",
        "data": header["data"],
        "num": header["num"],
        "max": header["max"],
    }
    pointer = header["data"]
    count = header["num"]
    maximum = header["max"]
    if pointer == 0:
        result["status"] = "NULL_DATA_POINTER"
        return result
    if count == 0:
        result["status"] = "EMPTY_STRING"
        return result
    if count > maximum:
        result["status"] = "NUM_EXCEEDS_MAX"
        return result
    if maximum > MAX_CPP_TYPE_UNITS or count > MAX_CPP_TYPE_UNITS:
        result["status"] = "STRING_SIZE_GUARD"
        return result
    result["pointer_alignment_mod_2"] = pointer & 1
    pointer_status = cp88.pointer_status(space, pointer)
    result["pointer_status"] = pointer_status
    if pointer_status != "FILE_BACKED":
        result["status"] = "DATA_POINTER_" + pointer_status
        return result
    raw, read_result = cp88.read_exact(space, pointer, count * 2)
    if raw is None:
        result["status"] = "READ_" + read_result.status
        return result
    try:
        decoded = raw.decode("utf-16le", errors="strict")
    except UnicodeDecodeError:
        result["status"] = "INVALID_UTF16"
        result["raw_hex"] = raw[:96].hex()
        return result

    terminated = decoded.endswith("\x00")
    value = decoded[:-1] if terminated else decoded
    embedded_nul = "\x00" in value
    printable = bool(value) and all(ch.isprintable() or ch in "\t\r\n" for ch in value)
    result.update({
        "status": "DECODED_UTF16" if printable and not embedded_nul else "NONPRINTABLE_OR_EMBEDDED_NUL",
        "value": value,
        "decoded_units": len(decoded),
        "trailing_nul_in_num": terminated,
        "embedded_nul": embedded_nul,
        "printable": printable,
        "raw_hex": raw[:96].hex(),
    })

    if count < maximum:
        extended, extended_read = cp88.read_exact(space, pointer, (count + 1) * 2)
        if extended is not None:
            result["next_unit_u16"] = struct.unpack_from("<H", extended, count * 2)[0]
        else:
            result["next_unit_read_status"] = extended_read.status
    return result

def decode_fname_array(raw, count, resolver):
    if count <= 0 or len(raw) != count * 8:
        return {"status": "SIZE_MISMATCH", "entries": []}
    entries = []
    statuses = collections.Counter()
    for index in range(count):
        entry_id, number = struct.unpack_from("<II", raw, index * 8)
        decoded = resolver(entry_id)
        status = decoded.get("decode_status", "MISSING_STATUS")
        statuses[status] += 1
        name = decoded.get("base_name")
        entries.append({
            "index": index,
            "entry_id": entry_id,
            "number_raw": number,
            "name_status": status,
            "name": name,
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
        "status": "ALL_FNAME_NAMES_DECODED" if all_valid else "PARTIAL_OR_INVALID_FNAME_NAMES",
        "all_names_valid": all_valid,
        "decode_status_counts": dict(statuses),
        "entries": entries,
    }

def decode_int64_array(raw, count):
    if count <= 0 or len(raw) != count * 8:
        return {"status": "SIZE_MISMATCH", "values": []}
    values = []
    for index in range(count):
        value = struct.unpack_from("<q", raw, index * 8)[0]
        values.append({
            "index": index,
            "signed": value,
            "hex": f"0x{(value & 0xFFFFFFFFFFFFFFFF):016X}",
        })
    numeric = [item["signed"] for item in values]
    return {
        "status": "READ_AS_INT64",
        "values": values,
        "unique_values": len(set(numeric)),
        "duplicate_occurrences": len(numeric) - len(set(numeric)),
        "min": min(numeric),
        "max": max(numeric),
    }

def inspect_fname_data_mode(space, row, header, mask_bits, resolver):
    mode_name = next(name for name, bits in MASK_MODES if bits == mask_bits)
    raw_names = header["tagged_names"]
    raw_values = header["tagged_values"]
    names_ptr = clear_low_bits(raw_names, mask_bits)
    values_ptr = clear_low_bits(raw_values, mask_bits)
    count = header["num_values"]

    result = {
        "enum": row["name"],
        "class": row["class_name"],
        "registry_index": row["registry_index"],
        "object_va": row["object_va"],
        "mode": mode_name,
        "mask_bits": mask_bits,
        "tagged_names_raw": f"0x{raw_names:X}",
        "tagged_values_raw": f"0x{raw_values:X}",
        "names_ptr": f"0x{names_ptr:X}",
        "values_ptr": f"0x{values_ptr:X}",
        "names_low3_raw": raw_names & 7,
        "values_low3_raw": raw_values & 7,
        "names_alignment_mod_8": names_ptr & 7,
        "values_alignment_mod_8": values_ptr & 7,
        "num_values": count,
    }

    if count == 0:
        result["status"] = "ZERO_COUNT"
        return result
    if count > MAX_VALUES or count * 8 > MAX_ARRAY_BYTES:
        result["status"] = "COUNT_GUARD"
        return result
    if names_ptr == 0:
        result["status"] = "NULL_NAMES_POINTER"
        return result
    if values_ptr == 0:
        result["status"] = "NULL_VALUES_POINTER"
        return result
    if names_ptr == values_ptr:
        result["status"] = "SHARED_ARRAY_POINTER"
        return result

    names_status = cp88.pointer_status(space, names_ptr)
    values_status = cp88.pointer_status(space, values_ptr)
    result["names_pointer_status"] = names_status
    result["values_pointer_status"] = values_status

    if names_status != "FILE_BACKED":
        result["status"] = "NAMES_POINTER_" + names_status
        return result
    if values_status != "FILE_BACKED":
        result["status"] = "VALUES_POINTER_" + values_status
        return result

    names_raw_bytes, names_read = cp88.read_exact(space, names_ptr, count * 8)
    if names_raw_bytes is None:
        result["status"] = "NAMES_READ_" + names_read.status
        return result
    values_raw_bytes, values_read = cp88.read_exact(space, values_ptr, count * 8)
    if values_raw_bytes is None:
        result["status"] = "VALUES_READ_" + values_read.status
        return result

    decoded_names = decode_fname_array(names_raw_bytes, count, resolver)
    decoded_values = decode_int64_array(values_raw_bytes, count)
    result.update({
        "status": "BOTH_ARRAYS_READ",
        "name_decode_status": decoded_names["status"],
        "all_names_valid": decoded_names["all_names_valid"],
        "name_decode_status_counts": decoded_names["decode_status_counts"],
        "entries": decoded_names["entries"],
        "value_decode_status": decoded_values["status"],
        "values": decoded_values["values"],
        "unique_values": decoded_values["unique_values"],
        "value_duplicate_occurrences": decoded_values["duplicate_occurrences"],
        "value_min": decoded_values["min"],
        "value_max": decoded_values["max"],
        "raw_names_hex": names_raw_bytes[:min(len(names_raw_bytes), 64)].hex(),
        "raw_values_hex": values_raw_bytes[:min(len(values_raw_bytes), 64)].hex(),
    })
    if not decoded_names["all_names_valid"]:
        result["status"] = "BOTH_ARRAYS_READ_NAMES_PARTIAL"
    elif (names_ptr & 7) or (values_ptr & 7):
        result["status"] = "BOTH_ARRAYS_READ_BUT_UNALIGNED"
    else:
        result["status"] = "BOTH_ARRAYS_READ_ALIGNED_NAMES_VALID"
    return result

def run_self_test():
    sample = bytearray(0x40)
    struct.pack_into("<QII", sample, 0, 0x1000, 25, 32)
    fstring = parse_fstring_header(sample, 0)
    require(fstring == {"data": 0x1000, "num": 25, "max": 32},
            "SELF_TEST_FSTRING_HEADER_FAILED")

    struct.pack_into("<QQI", sample, 0x10, 0x2000, 0x3001, 3)
    fdata = parse_fname_data_header(sample, 0x10)
    require(fdata == {
        "tagged_names": 0x2000,
        "tagged_values": 0x3001,
        "num_values": 3,
        "record_bytes": 20,
    }, "SELF_TEST_FNAME_DATA_HEADER_FAILED")

    require(clear_low_bits(0x3001, 1) == 0x3000,
            "SELF_TEST_DOCUMENTED_TAG_MASK_FAILED")
    require(clear_low_bits(0x3003, 3) == 0x3000,
            "SELF_TEST_LOW3_DIAGNOSTIC_MASK_FAILED")
    require(clear_low_bits(0x3005, 1) == 0x3004,
            "SELF_TEST_LOW1_PRESERVES_OTHER_BITS_FAILED")
    require(clear_low_bits(0x3005, 3) == 0x3000,
            "SELF_TEST_LOW3_CLEARS_ALIGNMENT_BITS_FAILED")

    name_bytes = bytearray(16)
    struct.pack_into("<II", name_bytes, 0, 7, 0)
    struct.pack_into("<II", name_bytes, 8, 8, 2)
    name_map = {7: "Alpha", 8: "Beta"}
    decoded = decode_fname_array(
        bytes(name_bytes), 2,
        lambda entry_id: {
            "decode_status": "OK" if entry_id in name_map else "NOT_FOUND",
            "base_name": name_map.get(entry_id),
        },
    )
    require(decoded["all_names_valid"], "SELF_TEST_FNAME_DECODER_FAILED")

    values = struct.pack("<qq", -1, 42)
    decoded_values = decode_int64_array(values, 2)
    require(decoded_values["values"][0]["hex"] == "0xFFFFFFFFFFFFFFFF"
            and decoded_values["values"][1]["hex"] == "0x000000000000002A",
            "SELF_TEST_INT64_DECODE_FAILED")
    require(decoded_values["unique_values"] == 2,
            "SELF_TEST_INT64_UNIQUENESS_FAILED")

    print("CP91_SELF_TEST=PASS")
    print("CP91_SELF_TEST_CASES=9")

def run():
    started = time.perf_counter()
    require(not REPORT_PATH.exists(), f"REFUSING_TO_OVERWRITE={REPORT_PATH}")
    require(CORE.is_file(), f"EXISTING_CORE_MISSING={CORE}")
    core_size = CORE.stat().st_size
    require(core_size == EXPECTED_CORE_BYTES,
            f"CORE_SIZE_MISMATCH expected={EXPECTED_CORE_BYTES} actual={core_size}")
    rows = cp88.load_registry()
    dataset_before = (DATASET.stat().st_size, sha256_file(DATASET))
    require(dataset_before == (EXPECTED_DATASET_BYTES, EXPECTED_DATASET_SHA256),
            f"REGISTRY_IDENTITY_MISMATCH={dataset_before!r}")

    fd = os.open(CORE, os.O_RDONLY)
    run_status = "FAILED"
    try:
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed = cp88.core_reader.parse_core_segments(data, core_size)
            require(parsed["header"]["filetype"] == cp88.core_reader.MH_CORE,
                    "CORE_NOT_MH_CORE")
            require(parsed["header"]["cpu"] == cp88.core_reader.CPU_TYPE_ARM64,
                    "CORE_NOT_ARM64")
            space = cp88.core_reader.CoreAddressSpace(data, parsed["segments"], core_size)

            images = cp88.discovery.find_main_image_slide(data, parsed["segments"])
            require(len(images) == 1, f"EMBEDDED_MAIN_IMAGE_MATCHES={len(images)}")
            _, image_meta = images[0]
            runtime_array = cp88.PREFERRED_ARRAY_ADDRESS + image_meta["slide"]
            require(runtime_array == cp88.EXPECTED_RUNTIME_ARRAY_ADDRESS,
                    f"RUNTIME_ARRAY_ADDRESS_MISMATCH=0x{runtime_array:X}")

            array_raw, array_read = cp88.read_exact(space, runtime_array, 0x20)
            require(array_raw is not None,
                    f"UOBJECT_ARRAY_HEADER_READ_FAILED={array_read.status}")
            array_header = struct.unpack("<QQIIII", array_raw)
            require(array_header == cp88.EXPECTED_ARRAY_HEADER,
                    f"UOBJECT_ARRAY_HEADER_MISMATCH={array_header!r}")
            objects_pointer, _, max_elements, num_elements, max_chunks, num_chunks = array_header
            require(max_elements == 0x100000 and num_elements == cp88.EXPECTED_REGISTRY_RECORDS
                    and max_chunks == cp88.MAX_CHUNKS and num_chunks == 6,
                    f"UOBJECT_ARRAY_COUNTS_MISMATCH={array_header!r}")

            chunk_raw, chunk_read = cp88.read_exact(space, objects_pointer, cp88.MAX_CHUNKS * 8)
            require(chunk_raw is not None,
                    f"UOBJECT_CHUNK_TABLE_READ_FAILED={chunk_read.status}")
            chunk_pointers = list(struct.unpack("<" + "Q" * cp88.MAX_CHUNKS, chunk_raw))
            require(sum(pointer != 0 for pointer in chunk_pointers) == 6,
                    "UOBJECT_ACTIVE_CHUNK_COUNT_MISMATCH")
            for index, pointer in enumerate(chunk_pointers):
                if index < num_chunks:
                    require(cp88.pointer_status(space, pointer) == "FILE_BACKED",
                            f"UOBJECT_CHUNK_NOT_FILE_BACKED_{index}=0x{pointer:X}")
                else:
                    require(pointer == 0,
                            f"UOBJECT_INACTIVE_CHUNK_NON_NULL_{index}")

            blocks, current_block, current_cursor, name_cache = cp88.read_name_pool(space)
            verified_rows = cp88.verify_object_registry(
                space, rows, chunk_pointers, num_elements
            )

            def resolver(entry_id):
                return cp88.registry_producer.resolve_name(
                    space, entry_id, blocks, current_block, current_cursor, name_cache
                )

            cpp_statuses = collections.Counter()
            cpp_exact_name = 0
            cpp_samples = []
            fname_headers = []
            read_failures = collections.Counter()
            raw_value_pointer_counts = collections.Counter()
            raw_name_pointer_counts = collections.Counter()
            mask_stats = {
                name: {
                    "status_counts": collections.Counter(),
                    "class_status_counts": collections.defaultdict(collections.Counter),
                    "all_names_valid_rows": 0,
                    "both_arrays_read_rows": 0,
                    "both_arrays_aligned_rows": 0,
                    "values_pointer_alignment_counts": collections.Counter(),
                    "names_pointer_alignment_counts": collections.Counter(),
                    "values_pointer_counts": collections.Counter(),
                    "samples": [],
                }
                for name, _ in MASK_MODES
            }
            selected_detail = {}
            total_tail_reads = 0

            for row in verified_rows:
                raw, raw_read = cp88.read_exact(
                    space, row["object_va"] + CPP_TYPE_OFFSET, READ_BYTES
                )
                if raw is None:
                    read_failures[raw_read.status] += 1
                    continue
                total_tail_reads += 1

                cpp_header = parse_fstring_header(raw, 0)
                fname_header = parse_fname_data_header(
                    raw, FNAME_DATA_OFFSET - CPP_TYPE_OFFSET
                )
                require(cpp_header is not None, "CPP_TYPE_HEADER_BOUNDS")
                require(fname_header is not None, "FNAME_DATA_HEADER_BOUNDS")
                raw_name_pointer_counts[fname_header["tagged_names"]] += 1
                raw_value_pointer_counts[fname_header["tagged_values"]] += 1

                cpp = decode_cpp_type(space, cpp_header)
                cpp_statuses[cpp["status"]] += 1
                if cpp.get("value") == row["name"]:
                    cpp_exact_name += 1
                if row["name"] in SELECTED_ENUMS and row["name"] not in selected_detail:
                    selected_detail[row["name"]] = {
                        "row": row,
                        "raw_window_hex": raw.hex(),
                        "cpp_type": cpp,
                        "fname_data": {
                            "tagged_names_raw": f"0x{fname_header['tagged_names']:X}",
                            "tagged_values_raw": f"0x{fname_header['tagged_values']:X}",
                            "num_values": fname_header["num_values"],
                            "names_low3_raw": fname_header["tagged_names"] & 7,
                            "values_low3_raw": fname_header["tagged_values"] & 7,
                        },
                    }

                for mode_name, mask_bits in MASK_MODES:
                    item = inspect_fname_data_mode(
                        space, row, fname_header, mask_bits, resolver
                    )
                    bucket = mask_stats[mode_name]
                    bucket["status_counts"][item["status"]] += 1
                    bucket["class_status_counts"][row["class_name"]][item["status"]] += 1
                    if item.get("all_names_valid"):
                        bucket["all_names_valid_rows"] += 1
                    if item["status"] in (
                        "BOTH_ARRAYS_READ_ALIGNED_NAMES_VALID",
                        "BOTH_ARRAYS_READ_BUT_UNALIGNED",
                    ):
                        bucket["both_arrays_read_rows"] += 1
                        if item["status"] == "BOTH_ARRAYS_READ_ALIGNED_NAMES_VALID":
                            bucket["both_arrays_aligned_rows"] += 1
                    bucket["names_pointer_alignment_counts"][item["names_alignment_mod_8"]] += 1
                    bucket["values_pointer_alignment_counts"][item["values_alignment_mod_8"]] += 1
                    bucket["values_pointer_counts"][item["values_ptr"]] += 1
                    if row["name"] in SELECTED_ENUMS:
                        detail = selected_detail.get(row["name"])
                        if detail is not None:
                            detail.setdefault("mask_modes", {})[mode_name] = item
                    if item.get("all_names_valid") and len(bucket["samples"]) < MAX_SAMPLES:
                        bucket["samples"].append(item)

            dataset_after = (DATASET.stat().st_size, sha256_file(DATASET))
            require(dataset_after == dataset_before,
                    "REGISTRY_DATASET_CHANGED_DURING_SCAN")

            output = [
                "SILVER PALACE UENUM CppType / FNameData FIELD RECONNAISSANCE — CP91",
                "=====================================================================",
                f"CORE_PATH={CORE}",
                f"CORE_BYTES={core_size}",
                f"CORE_SEGMENTS={len(parsed['segments'])}",
                f"EMBEDDED_MAIN_IMAGE_SLIDE=0x{image_meta['slide']:X}",
                f"UOBJECT_ARRAY_RUNTIME_ADDRESS=0x{runtime_array:X}",
                f"UOBJECT_ARRAY_HEADER={array_header!r}",
                f"UENUM_REGISTRY_ROWS={len(rows)}",
                f"UENUM_OBJECT_HEADER_AND_ITEM_VERIFIED={len(verified_rows)}/{len(rows)}",
                f"UENUM_TAIL_READ_BASE=+0x{CPP_TYPE_OFFSET:X}",
                f"UENUM_TAIL_READ_BYTES=0x{READ_BYTES:X}",
                f"UENUM_TAIL_READ_RANGE=+0x{CPP_TYPE_OFFSET:X}..+0x{CPP_TYPE_OFFSET + READ_BYTES - 1:X}",
                f"UENUM_TAIL_READS={total_tail_reads}",
                f"UENUM_TAIL_READ_FAILURES={dict(read_failures)!r}",
                f"FNAME_CURRENT_BLOCK={current_block}",
                f"FNAME_CURRENT_CURSOR=0x{current_cursor:X}",
                "FNAME_DECODER_SOURCE=uobject_registry_full_export.resolve_name",
                "CPP_TYPE_CANDIDATE_OFFSET=+0x30",
                "CPP_TYPE_CANDIDATE_SHAPE=<data:u64,num:u32,max:u32>",
                f"CPP_TYPE_STATUS_COUNTS={dict(cpp_statuses)!r}",
                f"CPP_TYPE_EXACT_OBJECT_NAME_MATCHES={cpp_exact_name}/{len(verified_rows)}",
                "FNAME_DATA_CANDIDATE_OFFSET=+0x40",
                "FNAME_DATA_CANDIDATE_SHAPE=<TaggedNames:u64,TaggedValues:u64,NumValues:u32>",
                "DOCUMENTED_POINTER_MASK=~0x1",
                "LOW3_POINTER_MASK=DIAGNOSTIC_ONLY_NOT_PROMOTED",
                f"RAW_TAGGED_NAMES_TOP={[(f'0x{k:X}',v) for k,v in raw_name_pointer_counts.most_common(16)]!r}",
                f"RAW_TAGGED_VALUES_TOP={[(f'0x{k:X}',v) for k,v in raw_value_pointer_counts.most_common(16)]!r}",
            ]

            for mode_name, _ in MASK_MODES:
                bucket = mask_stats[mode_name]
                output.extend([
                    "",
                    f"MODE_{mode_name}",
                    f"MODE_{mode_name}_STATUS_COUNTS={dict(bucket['status_counts'])!r}",
                    f"MODE_{mode_name}_CLASS_STATUS_COUNTS={ {k: dict(v) for k,v in bucket['class_status_counts'].items()}!r}",
                    f"MODE_{mode_name}_ALL_NAMES_VALID_ROWS={bucket['all_names_valid_rows']}/{len(verified_rows)}",
                    f"MODE_{mode_name}_BOTH_ARRAYS_READ_ROWS={bucket['both_arrays_read_rows']}/{len(verified_rows)}",
                    f"MODE_{mode_name}_BOTH_ARRAYS_ALIGNED_ROWS={bucket['both_arrays_aligned_rows']}/{len(verified_rows)}",
                    f"MODE_{mode_name}_NAMES_ALIGNMENT_MOD8_COUNTS={dict(bucket['names_pointer_alignment_counts'])!r}",
                    f"MODE_{mode_name}_VALUES_ALIGNMENT_MOD8_COUNTS={dict(bucket['values_pointer_alignment_counts'])!r}",
                    f"MODE_{mode_name}_COMMON_VALUES_POINTERS={[(k,v) for k,v in bucket['values_pointer_counts'].most_common(20)]!r}",
                    f"MODE_{mode_name}_SAMPLES={json.dumps(bucket['samples'], ensure_ascii=False, sort_keys=True)}",
                ])

            output.extend([
                "",
                "SELECTED_ENUM_RAW_FIELD_DETAILS",
            ])
            for name in sorted(selected_detail):
                output.append(
                    "SELECTED_ENUM="
                    + json.dumps(selected_detail[name], ensure_ascii=False, sort_keys=True)
                )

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
                "CPP_TYPE_MEMBER_NAME=UNPROMOTED_CANDIDATE",
                "FNAME_DATA_MEMBER_NAME=UNPROMOTED_CANDIDATE",
                "VALUES_ARRAY_SEMANTICS=UNVALIDATED",
                f"REGISTRY_BYTES_AFTER={dataset_after[0]}",
                f"REGISTRY_SHA256_AFTER={dataset_after[1]}",
                "CP91_STATUS=RECONNAISSANCE_COMPLETE",
            ])
            run_status = "PASS"

    finally:
        os.close(fd)

    report_text = "\n".join(output) + "\n"
    with REPORT_PATH.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(report_text)

    print(report_text, end="")
    print(f"CP91_REPORT_PATH={REPORT_PATH}")
    print(f"CP91_REPORT_BYTES={REPORT_PATH.stat().st_size}")
    print(f"CP91_REPORT_SHA256={sha256_file(REPORT_PATH)}")
    print("CP91_FINAL_STATUS=PASS")
    print(f"CP91_ELAPSED_SECONDS={time.perf_counter() - started:.3f}")

def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        run_self_test()
        return
    try:
        run()
    except Exception as exc:
        failure = [
            "SILVER PALACE UENUM CppType / FNameData FIELD RECONNAISSANCE — CP91",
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
            print(f"CP91_REPORT_PATH={REPORT_PATH}", file=sys.stderr)
        raise SystemExit(1)

if __name__ == "__main__":
    main()
