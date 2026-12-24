#!/usr/bin/env python3
from __future__ import annotations

import collections
import gzip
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
import uenum_cpp_type_fname_data_recon_cp91 as cp91

CORE = cp88.CORE
DATASET = cp88.DATASET
ARCHIVE = cp88.ARCHIVE
REPORT_DIR = cp88.REPORT_DIR
DATA_DIR = ARCHIVE / "archive" / "data"
TAG = os.environ.get("SP_REPORT_TAG") or time.strftime("%Y%m%d_%H%M%S")
REPORT_PATH = REPORT_DIR / f"SilverPalace_UEnum_TArray_FName_Int64_Recon_CP92_{TAG}.txt"
EXPORT_PATH = DATA_DIR / f"SilverPalace_UEnum_TArray_FName_Int64_CP92_{TAG}.jsonl.gz"

EXPECTED_CORE_BYTES = cp88.EXPECTED_CORE_BYTES
EXPECTED_DATASET_BYTES = cp88.EXPECTED_DATASET_BYTES
EXPECTED_DATASET_SHA256 = cp88.EXPECTED_DATASET_SHA256
EXPECTED_UENUM_OBJECTS = cp88.EXPECTED_UENUM_OBJECTS

CPP_TYPE_OFFSET = 0x30
NAMES_ARRAY_OFFSET = 0x40
READ_BYTES = 0x30
MAX_ARRAY_NUM = 4096
MAX_ARRAY_MAX = 65536
MAX_ARRAY_BYTES = 16 * 1024 * 1024
MAX_SAMPLES = 20

CPP_FORM_NAMES = {
    0: "Regular",
    1: "Namespaced",
    2: "EnumClass",
}

SELECTED_ENUMS = {
    "EComponentPhysicsStateChange",
    "EConstraintType",
    "EControlRigDrawHierarchyMode",
    "EPhysBodyOp",
    "EStreamingSourcePriority",
}

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def parse_tarray_header(raw, offset=0):
    if offset < 0 or offset + 16 > len(raw):
        return None
    data, num, maximum = struct.unpack_from("<QII", raw, offset)
    return {"data": data, "num": num, "max": maximum}

def decode_pair_array(raw, count, resolver):
    if count < 0 or len(raw) != count * 16:
        return {"status": "SIZE_MISMATCH", "entries": []}
    entries = []
    statuses = collections.Counter()
    values = []
    for index in range(count):
        entry_id, number = struct.unpack_from("<II", raw, index * 16)
        value = struct.unpack_from("<q", raw, index * 16 + 8)[0]
        decoded = resolver(entry_id)
        name_status = decoded.get("decode_status", "MISSING_STATUS")
        statuses[name_status] += 1
        name = decoded.get("base_name")
        values.append(value)
        entries.append({
            "index": index,
            "entry_id": entry_id,
            "fname_number_raw": number,
            "name_status": name_status,
            "name": name,
            "value_signed": value,
            "value_hex": f"0x{(value & 0xFFFFFFFFFFFFFFFF):016X}",
        })
    all_names_valid = (
        len(entries) == count
        and statuses.get("OK", 0) == count
        and all(
            isinstance(item["name"], str)
            and bool(item["name"])
            and all(ch.isprintable() or ch in "\\t\\r\\n" for ch in item["name"])
            for item in entries
        )
    )
    distinct = len(set(values))
    sequential_zero = values == list(range(count))
    powers_of_two = bool(values) and all(
        value > 0 and (value & (value - 1)) == 0 for value in values
    )
    return {
        "status": "ALL_PAIR_NAMES_VALID" if all_names_valid else "PAIR_NAMES_PARTIAL_OR_INVALID",
        "all_names_valid": all_names_valid,
        "name_status_counts": dict(statuses),
        "entries": entries,
        "value_count": len(values),
        "value_unique_count": distinct,
        "value_duplicate_occurrences": len(values) - distinct,
        "value_min": min(values) if values else None,
        "value_max": max(values) if values else None,
        "all_values_int32": all(-(1 << 31) <= value < (1 << 31) for value in values),
        "all_values_abs_le_1m": all(-1_000_000 <= value <= 1_000_000 for value in values),
        "values_sequential_zero_based": sequential_zero,
        "values_all_powers_of_two": powers_of_two,
    }

def decode_cpp_form(value):
    return CPP_FORM_NAMES.get(value, "INVALID")

def git_blob_bytes(raw):
    return hashlib.sha1(f"blob {len(raw)}\\0".encode("ascii") + raw).hexdigest()

def write_gzip_jsonl(path, records):
    with path.open("xb") as raw_file:
        with gzip.GzipFile(fileobj=raw_file, mode="wb", mtime=0) as compressed:
            for record in records:
                line = json.dumps(
                    record,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8") + b"\\n"
                compressed.write(line)

def run_self_test():
    sample = bytearray(0x30)
    struct.pack_into("<QII", sample, 0, 0x1000, 16, 32)
    struct.pack_into("<QII", sample, 0x10, 0x2000, 3, 21)
    struct.pack_into("<I", sample, 0x20, 2)
    require(parse_tarray_header(sample, 0x10) == {
        "data": 0x2000,
        "num": 3,
        "max": 21,
    }, "SELF_TEST_TARRAY_HEADER_FAILED")
    require(struct.unpack_from("<I", sample, 0x20)[0] == 2,
            "SELF_TEST_CPP_FORM_OFFSET_FAILED")
    names = {7: "Alpha", 8: "Beta"}
    raw = struct.pack("<IIqIIq", 7, 0, 0, 8, 0, 7)
    decoded = decode_pair_array(
        raw,
        2,
        lambda entry_id: {
            "decode_status": "OK" if entry_id in names else "NOT_FOUND",
            "base_name": names.get(entry_id),
        },
    )
    require(decoded["all_names_valid"], "SELF_TEST_PAIR_NAMES_FAILED")
    require([item["value_signed"] for item in decoded["entries"]] == [0, 7],
            "SELF_TEST_PAIR_VALUES_FAILED")
    require(decoded["values_sequential_zero_based"] is False,
            "SELF_TEST_VALUE_METRIC_FAILED")
    require(decode_cpp_form(0) == "Regular"
            and decode_cpp_form(1) == "Namespaced"
            and decode_cpp_form(2) == "EnumClass",
            "SELF_TEST_CPP_FORM_NAMES_FAILED")
    print("CP92_SELF_TEST=PASS")
    print("CP92_SELF_TEST_CASES=5")

def run():
    started = time.perf_counter()
    require(not REPORT_PATH.exists(), f"REFUSING_TO_OVERWRITE={REPORT_PATH}")
    require(not EXPORT_PATH.exists(), f"REFUSING_TO_OVERWRITE={EXPORT_PATH}")
    require(CORE.is_file(), f"EXISTING_CORE_MISSING={CORE}")
    core_size = CORE.stat().st_size
    require(core_size == EXPECTED_CORE_BYTES,
            f"CORE_SIZE_MISMATCH expected={EXPECTED_CORE_BYTES} actual={core_size}")

    rows = cp88.load_registry()
    dataset_before = (DATASET.stat().st_size, sha256_file(DATASET))
    require(dataset_before == (EXPECTED_DATASET_BYTES, EXPECTED_DATASET_SHA256),
            f"REGISTRY_IDENTITY_MISMATCH={dataset_before!r}")

    fd = os.open(CORE, os.O_RDONLY)
    try:
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed = cp88.core_reader.parse_core_segments(data, core_size)
            require(parsed["header"]["filetype"] == cp88.core_reader.MH_CORE,
                    "CORE_NOT_MH_CORE")
            require(parsed["header"]["cpu"] == cp88.core_reader.CPU_TYPE_ARM64,
                    "CORE_NOT_ARM64")
            space = cp88.core_reader.CoreAddressSpace(
                data, parsed["segments"], core_size
            )

            images = cp88.discovery.find_main_image_slide(
                data, parsed["segments"]
            )
            require(len(images) == 1,
                    f"EMBEDDED_MAIN_IMAGE_MATCHES={len(images)}")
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
            require(
                max_elements == 0x100000
                and num_elements == cp88.EXPECTED_REGISTRY_RECORDS
                and max_chunks == cp88.MAX_CHUNKS
                and num_chunks == 6,
                f"UOBJECT_ARRAY_COUNTS_MISMATCH={array_header!r}",
            )

            chunk_raw, chunk_read = cp88.read_exact(
                space, objects_pointer, cp88.MAX_CHUNKS * 8
            )
            require(chunk_raw is not None,
                    f"UOBJECT_CHUNK_TABLE_READ_FAILED={chunk_read.status}")
            chunk_pointers = list(
                struct.unpack("<" + "Q" * cp88.MAX_CHUNKS, chunk_raw)
            )
            require(sum(pointer != 0 for pointer in chunk_pointers) == 6,
                    "UOBJECT_ACTIVE_CHUNK_COUNT_MISMATCH")
            for index, pointer in enumerate(chunk_pointers):
                if index < num_chunks:
                    require(
                        cp88.pointer_status(space, pointer) == "FILE_BACKED",
                        f"UOBJECT_CHUNK_NOT_FILE_BACKED_{index}=0x{pointer:X}",
                    )
                else:
                    require(pointer == 0,
                            f"UOBJECT_INACTIVE_CHUNK_NON_NULL_{index}")

            blocks, current_block, current_cursor, name_cache = cp88.read_name_pool(space)

            verified_rows = cp88.verify_object_registry(
                space, rows, chunk_pointers, num_elements
            )

            def resolver(entry_id):
                return cp88.registry_producer.resolve_name(
                    space,
                    entry_id,
                    blocks,
                    current_block,
                    current_cursor,
                    name_cache,
                )

            cpp_statuses = collections.Counter()
            cpp_exact_name = 0
            cpp_form_counts = collections.Counter()
            cpp_form_invalid = 0
            array_statuses = collections.Counter()
            array_class_statuses = collections.defaultdict(collections.Counter)
            num_counts = collections.Counter()
            max_counts = collections.Counter()
            name_status_counts = collections.Counter()
            data_pointer_counts = collections.Counter()
            data_pointer_count_sets = collections.defaultdict(collections.Counter)
            total_pairs = 0
            all_pair_names_valid_rows = 0
            all_pair_rows_with_values = 0
            numeric_int32_rows = 0
            numeric_small_rows = 0
            sequential_rows = 0
            power_of_two_rows = 0
            selected = {}
            records = []
            read_failures = collections.Counter()

            for row in verified_rows:
                raw, raw_read = cp88.read_exact(
                    space, row["object_va"] + CPP_TYPE_OFFSET, READ_BYTES
                )
                if raw is None:
                    read_failures[raw_read.status] += 1
                    continue

                cpp_header = cp91.parse_fstring_header(raw, 0)
                tarray_header = parse_tarray_header(
                    raw, NAMES_ARRAY_OFFSET - CPP_TYPE_OFFSET
                )
                require(cpp_header is not None, "CPP_TYPE_HEADER_BOUNDS")
                require(tarray_header is not None, "TARRAY_HEADER_BOUNDS")

                cpp = cp91.decode_cpp_type(space, cpp_header)
                cpp_statuses[cpp["status"]] += 1
                if cpp.get("value") == row["name"]:
                    cpp_exact_name += 1

                data_pointer = tarray_header["data"]
                num = tarray_header["num"]
                maximum = tarray_header["max"]
                cpp_form_raw = struct.unpack_from(
                    "<I", raw, 0x50 - CPP_TYPE_OFFSET
                )[0]
                enum_flags_raw = struct.unpack_from(
                    "<I", raw, 0x54 - CPP_TYPE_OFFSET
                )[0]
                display_name_fn_raw = struct.unpack_from(
                    "<Q", raw, 0x58 - CPP_TYPE_OFFSET
                )[0]

                cpp_form_name = decode_cpp_form(cpp_form_raw)
                cpp_form_counts[cpp_form_name] += 1
                if cpp_form_name == "INVALID":
                    cpp_form_invalid += 1

                num_counts[num] += 1
                max_counts[maximum] += 1
                data_pointer_counts[data_pointer] += 1
                data_pointer_count_sets[data_pointer][num] += 1

                item = {
                    "enum": row["name"],
                    "class": row["class_name"],
                    "registry_index": row["registry_index"],
                    "object_va": f"0x{row['object_va']:X}",
                    "object_flags": row["object_flags"],
                    "is_cdo": bool(row["object_flags"] & 0x10),
                    "cpp_type_status": cpp["status"],
                    "cpp_type": cpp.get("value"),
                    "cpp_type_exact_object_name_match": cpp.get("value") == row["name"],
                    "names_array_data": f"0x{data_pointer:X}",
                    "names_array_num": num,
                    "names_array_max": maximum,
                    "cpp_form_raw": cpp_form_raw,
                    "cpp_form": cpp_form_name,
                    "enum_flags_candidate_raw": enum_flags_raw,
                    "enum_display_name_fn_candidate_raw": f"0x{display_name_fn_raw:X}",
                    "pair_array_status": "NOT_TESTED",
                    "entries": [],
                }

                if num == 0:
                    item["pair_array_status"] = "EMPTY_ARRAY"
                elif num > maximum:
                    item["pair_array_status"] = "NUM_EXCEEDS_MAX"
                elif maximum > MAX_ARRAY_MAX or num > MAX_ARRAY_NUM or num * 16 > MAX_ARRAY_BYTES:
                    item["pair_array_status"] = "ARRAY_SIZE_GUARD"
                elif data_pointer == 0:
                    item["pair_array_status"] = "NULL_DATA_POINTER"
                else:
                    pointer_status = cp88.pointer_status(space, data_pointer)
                    item["names_array_pointer_status"] = pointer_status
                    item["names_array_alignment_mod_8"] = data_pointer & 7
                    if pointer_status != "FILE_BACKED":
                        item["pair_array_status"] = "DATA_POINTER_" + pointer_status
                    elif data_pointer & 7:
                        item["pair_array_status"] = "DATA_POINTER_UNALIGNED"
                    else:
                        pair_raw, pair_read = cp88.read_exact(
                            space, data_pointer, num * 16
                        )
                        if pair_raw is None:
                            item["pair_array_status"] = "ARRAY_READ_" + pair_read.status
                        else:
                            decoded = decode_pair_array(pair_raw, num, resolver)
                            item.update({
                                "pair_array_status": decoded["status"],
                                "pair_names_valid": decoded["all_names_valid"],
                                "pair_name_status_counts": decoded["name_status_counts"],
                                "value_count": decoded["value_count"],
                                "value_unique_count": decoded["value_unique_count"],
                                "value_duplicate_occurrences": decoded["value_duplicate_occurrences"],
                                "value_min": decoded["value_min"],
                                "value_max": decoded["value_max"],
                                "all_values_int32": decoded["all_values_int32"],
                                "all_values_abs_le_1m": decoded["all_values_abs_le_1m"],
                                "values_sequential_zero_based": decoded["values_sequential_zero_based"],
                                "values_all_powers_of_two": decoded["values_all_powers_of_two"],
                                "entries": decoded["entries"],
                            })
                            for status, count in decoded["name_status_counts"].items():
                                name_status_counts[status] += count
                            total_pairs += num
                            all_pair_rows_with_values += 1
                            if decoded["all_names_valid"]:
                                all_pair_names_valid_rows += 1
                            if decoded["all_values_int32"]:
                                numeric_int32_rows += 1
                            if decoded["all_values_abs_le_1m"]:
                                numeric_small_rows += 1
                            if decoded["values_sequential_zero_based"]:
                                sequential_rows += 1
                            if decoded["values_all_powers_of_two"]:
                                power_of_two_rows += 1

                array_statuses[item["pair_array_status"]] += 1
                array_class_statuses[row["class_name"]][item["pair_array_status"]] += 1
                records.append(item)

                if row["name"] in SELECTED_ENUMS:
                    selected[row["name"]] = item

            dataset_after = (DATASET.stat().st_size, sha256_file(DATASET))
            require(dataset_after == dataset_before,
                    "REGISTRY_DATASET_CHANGED_DURING_SCAN")

            write_gzip_jsonl(EXPORT_PATH, records)

            report = [
                "SILVER PALACE UENUM TArray<FName,int64> RECONNAISSANCE — CP92",
                "==================================================================",
                "Tests the candidate UEnum layout: FString CppType at +0x30; TArray<TPair<FName,int64>> Names at +0x40; ECppForm candidate at +0x50.",
                "This is a target-core validation probe, not a generic-offset assumption. The +0x48 word is parsed as Num/Max, not as a pointer.",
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
                f"UENUM_TAIL_READ_FAILURES={dict(read_failures)!r}",
                f"FNAME_CURRENT_BLOCK={current_block}",
                f"FNAME_CURRENT_CURSOR=0x{current_cursor:X}",
                "FNAME_DECODER_SOURCE=uobject_registry_full_export.resolve_name",
                "CPP_TYPE_CANDIDATE_OFFSET=+0x30",
                "CPP_TYPE_CANDIDATE_SHAPE=<data:u64,num:u32,max:u32>",
                f"CPP_TYPE_STATUS_COUNTS={dict(cpp_statuses)!r}",
                f"CPP_TYPE_EXACT_OBJECT_NAME_MATCHES={cpp_exact_name}/{len(verified_rows)}",
                "NAMES_ARRAY_CANDIDATE_OFFSET=+0x40",
                "NAMES_ARRAY_CANDIDATE_SHAPE=<data:u64,num:u32,max:u32>",
                f"NAMES_ARRAY_NUM_COUNTS={dict(num_counts.most_common(24))!r}",
                f"NAMES_ARRAY_MAX_COUNTS={dict(max_counts.most_common(24))!r}",
                f"CPP_FORM_CANDIDATE_OFFSET=+0x50",
                f"CPP_FORM_COUNTS={dict(cpp_form_counts)!r}",
                f"CPP_FORM_INVALID_ROWS={cpp_form_invalid}",
                f"PAIR_ARRAY_STATUS_COUNTS={dict(array_statuses)!r}",
                f"PAIR_ARRAY_CLASS_STATUS_COUNTS={ {k: dict(v) for k,v in array_class_statuses.items()}!r}",
                f"PAIR_ARRAY_READ_ROWS={all_pair_rows_with_values}/{len(verified_rows)}",
                f"PAIR_ARRAY_ALL_NAMES_VALID_ROWS={all_pair_names_valid_rows}/{len(verified_rows)}",
                f"PAIR_ARRAY_TOTAL_ENTRIES_READ={total_pairs}",
                f"PAIR_ENTRY_NAME_DECODE_STATUS_COUNTS={dict(name_status_counts)!r}",
                f"ROWS_ALL_VALUES_INT32={numeric_int32_rows}/{all_pair_rows_with_values}",
                f"ROWS_ALL_VALUES_ABS_LE_1M={numeric_small_rows}/{all_pair_rows_with_values}",
                f"ROWS_VALUES_SEQUENTIAL_ZERO_BASED={sequential_rows}/{all_pair_rows_with_values}",
                f"ROWS_VALUES_ALL_POWERS_OF_TWO={power_of_two_rows}/{all_pair_rows_with_values}",
                f"UNIQUE_NAMES_ARRAY_DATA_POINTERS={len(data_pointer_counts)}",
                f"COMMON_NAMES_ARRAY_DATA_POINTERS={[(f'0x{k:X}', v, dict(data_pointer_count_sets[k])) for k,v in data_pointer_counts.most_common(20)]!r}",
                "CP91_CORRECTION",
                "CP91 MASK_LOW3_ALIGNMENT_DIAGNOSTIC_ONLY passed 7 to clear_low_bits(pointer, bit_count); this clears seven low bits, not three. CP92 does not reuse that mode.",
                "CP91 +0x48 TaggedValues interpretation is superseded as a candidate: the same 64-bit word is parsed here as TArray Num/Max.",
                f"NAMES_EXPORT_PATH={EXPORT_PATH}",
                f"NAMES_EXPORT_BYTES={EXPORT_PATH.stat().st_size}",
                f"NAMES_EXPORT_SHA256={sha256_file(EXPORT_PATH)}",
                f"NAMES_EXPORT_GIT_BLOB={git_blob_bytes(EXPORT_PATH.read_bytes())}",
                "",
                "SELECTED_ENUM_DETAILS",
            ]
            for name in sorted(selected):
                report.append(
                    "SELECTED_ENUM="
                    + json.dumps(selected[name], ensure_ascii=False, sort_keys=True)
                )

            cpp_form_match_rows = 0
            cpp_form_compare_rows = 0
            for item in records:
                cpp_type = item.get("cpp_type")
                cpp_form = item.get("cpp_form")
                if isinstance(cpp_type, str):
                    cpp_form_compare_rows += 1
                    if cpp_form == "Namespaced" and "::" in cpp_type:
                        cpp_form_match_rows += 1
                    elif cpp_form == "Regular" and "::" not in cpp_type:
                        cpp_form_match_rows += 1
                    elif cpp_form == "EnumClass" and "::" not in cpp_type:
                        cpp_form_match_rows += 1
            report.extend([
                f"CPP_FORM_AND_CPP_TYPE_SHAPE_MATCHES={cpp_form_match_rows}/{cpp_form_compare_rows}",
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
                "SQLITE_OPENED=NO",
                "REGISTRY_DATASET_MODIFIED=NO",
                "UOBJECT_ALLOCATION_EXTENT=NOT_VALIDATED",
                "TARRAY_TPAIR_MEMBER_NAME=UNPROMOTED_CANDIDATE",
                "CPP_FORM_MEMBER_NAME=UNPROMOTED_CANDIDATE",
                "ENUM_NUMERIC_VALUES=RAW_INT64_READS_ONLY_NOT_SEMANTICALLY_PROMOTED",
                f"REGISTRY_BYTES_AFTER={dataset_after[0]}",
                f"REGISTRY_SHA256_AFTER={dataset_after[1]}",
                "CP92_STATUS=RECONNAISSANCE_COMPLETE",
            ])

    finally:
        os.close(fd)

    report_text = "\\n".join(report) + "\\n"
    with REPORT_PATH.open("x", encoding="utf-8", newline="\\n") as handle:
        handle.write(report_text)

    print(report_text, end="")
    print(f"CP92_REPORT_PATH={REPORT_PATH}")
    print(f"CP92_REPORT_BYTES={REPORT_PATH.stat().st_size}")
    print(f"CP92_REPORT_SHA256={sha256_file(REPORT_PATH)}")
    print(f"CP92_EXPORT_PATH={EXPORT_PATH}")
    print(f"CP92_EXPORT_BYTES={EXPORT_PATH.stat().st_size}")
    print(f"CP92_EXPORT_SHA256={sha256_file(EXPORT_PATH)}")
    print("CP92_FINAL_STATUS=PASS")
    print(f"CP92_ELAPSED_SECONDS={time.perf_counter() - started:.3f}")

def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        run_self_test()
        return
    try:
        run()
    except Exception as exc:
        failure = [
            "SILVER PALACE UENUM TArray<FName,int64> RECONNAISSANCE — CP92",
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
            REPORT_PATH.write_text("\\n".join(failure) + "\\n", encoding="utf-8")
        print("\\n".join(failure), file=sys.stderr, flush=True)
        if REPORT_PATH.exists():
            print(f"CP92_REPORT_PATH={REPORT_PATH}", file=sys.stderr)
        raise SystemExit(1)

if __name__ == "__main__":
    main()
