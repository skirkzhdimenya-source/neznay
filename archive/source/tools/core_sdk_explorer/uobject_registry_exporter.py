#!/usr/bin/env python3
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import struct
import sys
import tempfile
import time
import traceback
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import build_detector
import uobject_fname_scanner as scanner
from core_reader import CoreFile

PROJECT_ROOT = Path(__file__).resolve().parents[4]
DATASET_DIR = PROJECT_ROOT / "archive" / "data"
REPORT_DIR = PROJECT_ROOT / "archive" / "reports" / "probes"
DATASET_SCHEMA = "uobject_registry_entry/v1"
GZIP_LEVEL = 1
READ_BUFFER_BYTES = 1024 * 1024
LOOKAHEAD_SLOTS = 8
MAX_GIT_DATASET_BYTES_WITHOUT_APPROVAL = 50 * 1024 * 1024


class ExportError(RuntimeError):
    pass


def fail(message: str) -> None:
    raise ExportError(message)


def read_exact(space: Any, address: int, size: int) -> tuple[bytes | None, Any]:
    return scanner.read_exact(space, address, size)


def pointer_status(space: Any, value: int) -> str:
    return scanner.classify(space, value)


def decode_object_header(space: Any, address: int) -> tuple[dict[str, Any] | None, Any]:
    raw, result = read_exact(space, address, scanner.OBJECT_HEADER_SIZE)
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


def registry_item_address(array: dict[str, Any], object_index: int) -> tuple[int, int, int | None]:
    chunk_size = array["chunk_size"]
    chunk_index = object_index // chunk_size
    local_index = object_index % chunk_size
    if chunk_index >= len(array["chunks"]):
        return chunk_index, local_index, None
    item_va = array["chunks"][chunk_index] + local_index * array["item_stride"]
    return chunk_index, local_index, item_va


def resolve_name(
    space: Any,
    fname: dict[str, Any],
    entry_id: int,
    cache: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    cached = cache.get(entry_id)
    if cached is not None:
        return cached

    decoded = scanner.decode_fname_id(space, fname, entry_id)
    status_map = {
        "BLOCK_OUTSIDE_INITIALIZED_RANGE": "BLOCK_GT_CURRENT",
    }
    result: dict[str, Any] = {
        "entry_id": entry_id,
        "block_index": decoded["block_index"],
        "offset_bytes": decoded["offset_bytes"],
        "decode_status": status_map.get(decoded["status"], decoded["status"]),
        "base_name": None,
        "wide": decoded.get("wide"),
        "length": decoded.get("length"),
    }
    if "header" in decoded:
        result["header_raw"] = decoded["header"]
    if "read_status" in decoded:
        result["decode_status"] = decoded["status"].replace(
            "_READ_FAILED", "_" + str(decoded["read_status"])
        )
    if "error" in decoded:
        result["decode_error"] = decoded["error"]

    if decoded["status"] == "OK":
        result["base_name"] = decoded["value"]
        block_pointer = fname["blocks"][decoded["block_index"]]
        payload_size = decoded["length"] * (2 if decoded["wide"] else 1)
        raw_entry, entry_read = read_exact(
            space,
            block_pointer + decoded["offset_bytes"],
            2 + payload_size,
        )
        if raw_entry is None:
            result["decode_status"] = "ENTRY_RAW_READ_" + entry_read.status
        else:
            result.update({
                "decode_status": "OK",
                "printable": all(
                    character.isprintable() or character in "\t\r\n"
                    for character in decoded["value"]
                ),
                "raw_entry_hex": raw_entry.hex(),
                "next_offset_bytes": decoded["aligned_next_offset"],
            })
    cache[entry_id] = result
    return result


def resolve_class(
    space: Any,
    class_pointer: int,
    array: dict[str, Any],
    fname: dict[str, Any],
    name_cache: dict[int, dict[str, Any]],
    class_cache: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    cached = class_cache.get(class_pointer)
    if cached is not None:
        return cached

    result: dict[str, Any] = {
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

    class_object, class_read = decode_object_header(space, class_pointer)
    if class_object is None:
        result["header_status"] = class_read.status
        class_cache[class_pointer] = result
        return result

    result["header_status"] = "OK"
    result["object"] = class_object
    class_index = class_object["internal_index"]
    result["class_registry_index"] = class_index

    if not (0 <= class_index < array["num_elements"]):
        result["class_registry_status"] = "INDEX_OUT_OF_RANGE"
    else:
        _, _, class_item_base = registry_item_address(array, class_index)
        if class_item_base is None:
            result["class_registry_status"] = "ITEM_ADDRESS_UNAVAILABLE"
        else:
            class_item_va = class_item_base + array["item_pointer_offset"]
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
        fname,
        class_object["fname_entry_id"],
        name_cache,
    )
    class_cache[class_pointer] = result
    return result


def record_row(
    space: Any,
    object_index: int,
    array: dict[str, Any],
    fname: dict[str, Any],
    name_cache: dict[int, dict[str, Any]],
    class_cache: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    chunk_index, local_index, item_base = registry_item_address(array, object_index)
    row: dict[str, Any] = {
        "record_type": "uobject_registry_entry",
        "registry_index": object_index,
        "chunk_index": chunk_index,
        "chunk_local_index": local_index,
        "item_va": f"0x{item_base:X}" if item_base is not None else None,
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

    if item_base is None:
        row["item_read_status"] = "CHUNK_UNAVAILABLE"
        row["errors"].append("ITEM_CHUNK_UNAVAILABLE")
        row["row_status"] = "ITEM_READ_FAILED"
        return row

    item_raw, item_read = read_exact(space, item_base, array["item_stride"])
    if item_raw is None:
        row["item_read_status"] = item_read.status
        row["errors"].append("ITEM_READ_" + item_read.status)
        row["row_status"] = "ITEM_READ_FAILED"
        return row

    row["item_read_status"] = "OK"
    row["item_raw_hex"] = item_raw.hex()
    row["item_u32"] = [
        f"0x{value:08X}"
        for value in struct.unpack("<" + "I" * (len(item_raw) // 4), item_raw)
    ] if len(item_raw) % 4 == 0 else None
    object_pointer = struct.unpack_from(
        "<Q", item_raw, array["item_pointer_offset"]
    )[0]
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

    object_value, object_read = decode_object_header(space, object_pointer)
    if object_value is None:
        row["object_header_status"] = object_read.status
        row["errors"].append("OBJECT_HEADER_READ_" + object_read.status)
        row["row_status"] = "OBJECT_HEADER_READ_FAILED"
        return row

    row["object_header_status"] = "OK"
    index_match = object_value["internal_index"] == object_index
    object_value["internal_index_match"] = index_match
    object_value["name"] = resolve_name(
        space,
        fname,
        object_value["fname_entry_id"],
        name_cache,
    )
    row["object"] = object_value
    row["outer_va"] = f"0x{object_value['outer_va']:X}"
    row["outer_pointer_status"] = object_value["outer_status"]

    if not index_match:
        row["errors"].append("INTERNAL_INDEX_MISMATCH")
    if object_value["vtable_status"] != "FILE_BACKED":
        row["errors"].append("OBJECT_VTABLE_" + object_value["vtable_status"])
    if object_value["name"]["decode_status"] != "OK":
        row["errors"].append("OBJECT_NAME_" + object_value["name"]["decode_status"])
    if object_value["outer_va"] != 0 and object_value["outer_status"] != "FILE_BACKED":
        row["errors"].append("OUTER_POINTER_" + object_value["outer_status"])

    class_info = resolve_class(
        space,
        object_value["class_private_va"],
        array,
        fname,
        name_cache,
        class_cache,
    )
    row["class"] = class_info

    if class_info["pointer_status"] != "FILE_BACKED":
        row["errors"].append("CLASS_POINTER_" + class_info["pointer_status"])
    elif class_info["header_status"] != "OK":
        row["errors"].append("CLASS_HEADER_" + class_info["header_status"])
    else:
        class_object = class_info["object"]
        if class_object["vtable_status"] != "FILE_BACKED":
            row["errors"].append("CLASS_VTABLE_" + class_object["vtable_status"])
        if class_object["class_private_status"] != "FILE_BACKED":
            row["errors"].append("CLASS_META_POINTER_" + class_object["class_private_status"])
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


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(READ_BUFFER_BYTES)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def verify_jsonl_gzip(
    path: Path,
    expected_records: int,
    start_index: int = 0,
) -> tuple[int, Counter[str], int]:
    record_count = 0
    status_counts: Counter[str] = Counter()
    error_count = 0
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        for line_offset, line in enumerate(handle):
            expected_index = start_index + line_offset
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
            if not isinstance(record.get("errors"), list):
                fail(f"JSONL errors field is not an array at line {expected_index}")
            status = record.get("row_status")
            if not isinstance(status, str) or not status:
                fail(f"JSONL row_status is missing at line {expected_index}")
            status_counts[status] += 1
            if status not in ("OK", "NULL_ITEM"):
                error_count += 1
            record_count += 1
    if record_count != expected_records:
        fail(
            f"JSONL readback count mismatch: read={record_count} "
            f"expected={expected_records}"
        )
    return record_count, status_counts, error_count


def configure_scan(
    core: CoreFile,
    build_version: str,
    profiles_dir: Path,
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    if core.address_space is None:
        fail("Core Reader did not provide an address space")
    if core.image_infos.get("status") != "OK":
        fail(f"Core image inventory is not usable: {core.image_infos.get('status')}")
    profiles = build_detector.load_profiles(profiles_dir)
    image = build_detector.find_main_image(core)
    resolution = build_detector.resolve_profile(profiles, image, build_version)
    if resolution["status"] != "SELECTED_WITH_EXTERNAL_VERSION" or resolution["selected"] is None:
        fail(f"build profile not selected: {resolution['status']} {resolution['reason']}")
    profile = resolution["selected"]
    array_hint, fname_hint, controls = scanner.load_scanner_hints(profile)
    fname, fname_source, fname_attempts = scanner.discover_unique_fname(
        core.address_space, image, fname_hint
    )
    array, array_source, array_attempts = scanner.discover_unique_array(
        core.address_space, image, array_hint, fname, controls
    )
    control_results = scanner.validate_control_anchors(
        core.address_space, controls, array["num_elements"]
    )
    return (
        image,
        profile,
        control_results,
        {
            **fname,
            "candidate_source": fname_source,
            "candidate_attempts": fname_attempts,
        },
        {
            **array,
            "candidate_source": array_source,
            "candidate_attempts": array_attempts,
        },
    )


def export_registry(
    core_path: Path,
    build_version: str,
    profiles_dir: Path,
    dataset_path: Path,
    report_path: Path,
    golden_dataset: Path | None,
) -> list[str]:
    started = time.perf_counter()
    core_path = core_path.expanduser()
    dataset_path = dataset_path.expanduser()
    report_path = report_path.expanduser()
    golden_dataset = golden_dataset.expanduser() if golden_dataset else None
    dataset_partial = Path(str(dataset_path) + ".partial")
    report_partial = Path(str(report_path) + ".partial")
    for path in (dataset_path, dataset_partial, report_path, report_partial):
        if path.exists():
            fail(f"Refusing to overwrite an existing output: {path}")
    if golden_dataset is not None and not golden_dataset.is_file():
        fail(f"Golden dataset does not exist: {golden_dataset}")
    dataset_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        "SILVER PALACE UNIVERSAL UObject REGISTRY EXPORTER — U4",
        "=======================================================",
        f"RUN_LOCAL_TIME={datetime.now().astimezone().isoformat(timespec='seconds')}",
        f"CORE_PATH={core_path}",
        f"CONTENT_BUILD_VERSION_INPUT={build_version}",
        "CONTENT_BUILD_VERSION_SOURCE=CLI_SUPPLIED_NOT_READ_FROM_CORE",
        f"DATASET_SCHEMA={DATASET_SCHEMA}",
        "DATASET_FORMAT=GZIP_JSONL_UTF8",
        "DATASET_ROW_POLICY=ONE_ROW_PER_NUM_ELEMENTS_INDEX_INCLUDING_NULL_AND_ERRORS",
        "FNAME_NAME_POLICY=BASE_NAME_ONLY_NUMERIC_WORD_PRESERVED_RAW",
        "OUTER_POLICY=RAW_ADDRESS_AND_MAPPING_STATUS_ONLY",
    ]
    dataset_sha256 = None
    compressed_bytes = 0
    reused_golden = False
    record_count = 0
    exception_rows = 0
    status_counts: Counter[str] = Counter()
    chunk_counts: dict[int, Counter[str]] = defaultdict(Counter)
    error_code_counts: Counter[str] = Counter()
    per_chunk_error_counts: dict[int, Counter[str]] = defaultdict(Counter)
    object_name_ids: set[int] = set()
    class_name_ids: set[int] = set()
    decoded_object_names = 0
    decoded_class_names = 0
    name_cache: dict[int, dict[str, Any]] = {}
    class_cache: dict[int, dict[str, Any]] = {}

    try:
        with CoreFile(core_path) as core:
            image, profile, control_results, fname, array = configure_scan(
                core, build_version, profiles_dir
            )
            space = core.address_space
            if space is None:
                fail("Core Reader address space disappeared during export")
            lines.extend([
                f"CORE_BYTES={core.file_size}",
                f"CORE_MTIME_NS={core.initial_stat.st_mtime_ns if core.initial_stat else 0}",
                f"MAIN_EXECUTABLE_UUID={image['uuid']}",
                f"MAIN_EXECUTABLE_SLIDE=0x{image['slide']:X}",
                "BINARY_IDENTITY_STATUS=PASS",
                "PROFILE_STATUS=SELECTED_WITH_EXTERNAL_VERSION",
                f"SELECTED_PROFILE_ID={profile['profile_id']}",
                f"SELECTED_CONTENT_BUILD_VERSION={profile['content_build_version']}",
                f"FNAME_CANDIDATE_SOURCE={fname['candidate_source']}",
                f"FNAME_REGISTRY_VA=0x{fname['registry']:X}",
                f"FNAME_ALLOCATOR_VA=0x{fname['allocator']:X}",
                f"FNAME_CURRENT_BLOCK={fname['current_block']}",
                f"FNAME_CURRENT_CURSOR=0x{fname['current_cursor']:X}",
                f"FNAME_INITIALIZED_BLOCKS={len(fname['blocks'])}",
                f"FNAME_BLOCK_SIZE=0x{fname['block_size']:X}",
                f"FNAME_BLOCKS_FULL_RANGE_READABLE={fname['full_block_ranges']}/{len(fname['blocks'])}",
                f"FNAME_ACTIVE_CURSOR_EXACT={int(fname['active_walk']['next_offset'] == fname['current_cursor'])}",
                f"FNAME_LOOKAHEAD_NONNULL={fname['lookahead_nonnull']}",
                "FNAME_STATUS=CONFIRMED",
                f"UOBJECT_ARRAY_CANDIDATE_SOURCE={array['candidate_source']}",
                f"UOBJECT_ARRAY_HEADER_VA=0x{array['address']:X}",
                f"UOBJECT_CHUNK_TABLE_VA=0x{array['objects_pointer']:X}",
                f"UOBJECT_NUM_ELEMENTS={array['num_elements']}",
                f"UOBJECT_NUM_CHUNKS={array['num_chunks']}",
                f"UOBJECT_CHUNK_SIZE={array['chunk_size']}",
                f"UOBJECT_ITEM_STRIDE=0x{array['item_stride']:X}",
                f"UOBJECT_ITEM_POINTER_OFFSET=0x{array['item_pointer_offset']:X}",
                f"UOBJECT_U3_SAMPLE_FULL_VALID={array['layout']['full_valid']}/{array['layout']['attempted']}",
                f"UOBJECT_U3_VALIDATED_CHUNKS={array['layout']['validated_chunks']}/{array['num_chunks']}",
                "UOBJECT_ARRAY_STATUS=CONFIRMED",
                f"CONTROL_ANCHORS_PRESENT={len(control_results)}",
                f"CONTROL_ANCHORS_CONFIRMED={sum(1 for item in control_results if item['status'] == 'CONFIRMED')}",
                f"NUM_ELEMENTS_TO_EXPORT={array['num_elements']}",
                "EVERY_REGISTRY_INDEX_EMITTED=YES",
                "JSONL_COMPRESSION=gzip level=1 mtime=0 filename=empty",
                f"GOLDEN_DATASET_PATH={golden_dataset if golden_dataset else 'NONE'}",
            ])
            for attempt in fname["candidate_attempts"]:
                lines.append(f"FNAME_CANDIDATE_ATTEMPT={attempt}")
            for attempt in array["candidate_attempts"]:
                lines.append(f"UOBJECT_ARRAY_CANDIDATE_ATTEMPT={attempt}")
            for control in control_results:
                lines.append(
                    f"CONTROL_ANCHOR name={control['name']} object=0x{control['object_va']:X} "
                    f"expected_index={control['expected_internal_index']} "
                    f"observed_index={control['observed_internal_index']} status={control['status']}"
                )

            with dataset_partial.open("xb") as raw_file:
                with gzip.GzipFile(
                    fileobj=raw_file,
                    mode="wb",
                    compresslevel=GZIP_LEVEL,
                    mtime=0,
                    filename="",
                ) as compressed:
                    for object_index in range(array["num_elements"]):
                        chunk_index = object_index // array["chunk_size"]
                        try:
                            row = record_row(
                                space,
                                object_index,
                                array,
                                fname,
                                name_cache,
                                class_cache,
                            )
                        except Exception as exc:
                            exception_rows += 1
                            row = {
                                "record_type": "uobject_registry_entry",
                                "registry_index": object_index,
                                "chunk_index": chunk_index,
                                "chunk_local_index": object_index % array["chunk_size"],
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
                        status_counts[row["row_status"]] += 1
                        chunk_counts[chunk_index][row["row_status"]] += 1
                        for error_code in row.get("errors", []):
                            error_code_counts[error_code] += 1
                            per_chunk_error_counts[chunk_index][error_code] += 1

                        object_value = row.get("object")
                        if object_value:
                            object_name_ids.add(object_value["fname_entry_id"])
                            if object_value["name"]["decode_status"] == "OK":
                                decoded_object_names += 1
                        class_info = row.get("class")
                        if class_info and class_info.get("header_status") == "OK":
                            class_object = class_info["object"]
                            class_name_ids.add(class_object["fname_entry_id"])
                            if class_info["class_name"]["decode_status"] == "OK":
                                decoded_class_names += 1

                        if object_index and object_index % 50_000 == 0:
                            print(
                                f"PROGRESS records={record_count}/{array['num_elements']} "
                                f"last_index={object_index}",
                                flush=True,
                            )

            if record_count != array["num_elements"]:
                fail(
                    f"JSONL record count mismatch: wrote={record_count} "
                    f"expected={array['num_elements']}"
                )
            dataset_readback_records, readback_status_counts, error_rows = verify_jsonl_gzip(
                dataset_partial, array["num_elements"]
            )
            if readback_status_counts != status_counts:
                fail("JSONL readback row-status counts differ from the write-time counts")
            dataset_sha256 = sha256_file(dataset_partial)
            compressed_bytes = dataset_partial.stat().st_size
            golden_sha256 = sha256_file(golden_dataset) if golden_dataset else None
            core.verify_unchanged()
            if golden_dataset and dataset_sha256 == golden_sha256:
                dataset_partial.unlink()
                reused_golden = True
                dataset_path = golden_dataset
                compressed_bytes = dataset_path.stat().st_size
            else:
                os.replace(dataset_partial, dataset_path)

            run_status = (
                "COMPLETE" if error_rows == 0 and exception_rows == 0
                else "COMPLETE_WITH_RECORDED_ERRORS"
            )
            lines.extend([
                "",
                "EXPORT SUMMARY",
                f"RECORDS_WRITTEN={record_count}",
                f"EXPECTED_RECORDS={array['num_elements']}",
                f"RECORD_COUNT_MATCH={int(record_count == array['num_elements'])}",
                f"DATASET_JSONL_READBACK_RECORDS={dataset_readback_records}",
                "DATASET_JSONL_READBACK=PASS",
                f"ROW_ERROR_COUNT={error_rows}",
                f"OK_ROWS={status_counts['OK']}",
                f"NULL_ITEMS={status_counts['NULL_ITEM']}",
                f"PARTIAL_ROWS={status_counts['PARTIAL']}",
                f"INTERNAL_INDEX_MISMATCH_ROWS={status_counts['INTERNAL_INDEX_MISMATCH']}",
                f"OBJECT_POINTER_INVALID_ROWS={status_counts['OBJECT_POINTER_INVALID']}",
                f"OBJECT_HEADER_READ_FAILED_ROWS={status_counts['OBJECT_HEADER_READ_FAILED']}",
                f"ITEM_READ_FAILED_ROWS={status_counts['ITEM_READ_FAILED']}",
                f"ROW_EXCEPTION_COUNT={exception_rows}",
                f"OBJECT_NAMES_DECODED={decoded_object_names}",
                f"CLASS_NAMES_DECODED={decoded_class_names}",
                f"UNIQUE_OBJECT_NAME_ENTRY_IDS={len(object_name_ids)}",
                f"UNIQUE_CLASS_NAME_ENTRY_IDS={len(class_name_ids)}",
                f"CLASS_HEADER_CACHE_ENTRIES={len(class_cache)}",
                f"FNAME_ENTRY_CACHE_ENTRIES={len(name_cache)}",
                f"COMPRESSED_DATASET_BYTES={compressed_bytes}",
                f"DATASET_SHA256={dataset_sha256}",
                f"GOLDEN_DATASET_SHA256={golden_sha256 if golden_sha256 else 'NONE'}",
                f"GOLDEN_DATASET_BYTE_MATCH={int(reused_golden)}",
                f"DATASET_REUSED_GOLDEN={int(reused_golden)}",
                f"DATASET_PATH={dataset_path}",
                f"DATASET_UPLOAD_REQUIRES_APPROVAL={int(not reused_golden and compressed_bytes > MAX_GIT_DATASET_BYTES_WITHOUT_APPROVAL)}",
                "",
                "ERROR_CODE_COUNTS",
            ])
            for error_code in sorted(error_code_counts):
                lines.append(f"ERROR {error_code}={error_code_counts[error_code]}")
            lines.extend(["", "PER_CHUNK_STATUS_COUNTS"])
            for index in sorted(chunk_counts):
                summary = " ".join(
                    f"{key}={chunk_counts[index][key]}"
                    for key in sorted(chunk_counts[index])
                )
                lines.append(f"CHUNK index={index} {summary}")
                for error_code in sorted(per_chunk_error_counts[index]):
                    lines.append(
                        f"CHUNK_ERROR index={index} {error_code}="
                        f"{per_chunk_error_counts[index][error_code]}"
                    )

            lines.extend([
                "",
                "READ STATISTICS",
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
                "FULL_UOBJECT_REGISTRY_EXPORT=COMPLETE",
                "STAGE5_REFLECTION_EXPORT_AUTHORIZED=NO",
                f"RUN_STATUS={run_status}",
                f"U4_STATUS={'PASS' if run_status == 'COMPLETE' else 'COMPLETE_WITH_RECORDED_ERRORS'}",
                f"ELAPSED_SECONDS={time.perf_counter() - started:.3f}",
            ])
    except Exception:
        failure_lines = lines + [
            "",
            "RUN_STATUS=FAILED",
            "U4_STATUS=REJECTED",
            "TRACEBACK:",
            traceback.format_exc().rstrip(),
            "CORE_ACCESS=READ_ONLY_MMAP",
            "PROCESS_ATTACHED=NO",
            "LIVE_MEMORY_READ=NO",
            "GAME_MEMORY_WRITTEN=NO",
            "CORE_MODIFIED=NO",
            f"DATASET_PARTIAL_PATH={dataset_partial}",
            f"DATASET_PARTIAL_EXISTS={int(dataset_partial.exists())}",
            f"ELAPSED_SECONDS={time.perf_counter() - started:.3f}",
        ]
        if not report_path.exists() and not report_partial.exists():
            with report_partial.open("x", encoding="utf-8", newline="\n") as handle:
                handle.write("\n".join(failure_lines) + "\n")
            os.replace(report_partial, report_path)
        print("\n".join(failure_lines), file=sys.stderr)
        print(f"REPORT_PATH={report_path}", file=sys.stderr)
        raise
    if report_path.exists() or report_partial.exists():
        fail(f"Refusing to overwrite report path: {report_path}")
    with report_partial.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    os.replace(report_partial, report_path)
    print("\n".join(lines), flush=True)
    print(f"DATASET_PATH={dataset_path}")
    print(f"REPORT_PATH={report_path}")
    print(f"U4_STATUS={'PASS' if run_status == 'COMPLETE' else 'COMPLETE_WITH_RECORDED_ERRORS'}")
    return lines


class FakeAddressSpace:
    def __init__(self, base: int, data: bytes):
        self.base = base
        self.data = data

    def classify(self, address: int):
        if self.base <= address < self.base + len(self.data):
            return "FILE_BACKED", []
        return "UNMAPPED", []

    def read(self, address: int, size: int):
        if self.base <= address and address + size <= self.base + len(self.data):
            start = address - self.base
            return SimpleNamespace(status="OK", data=self.data[start:start + size])
        return SimpleNamespace(status="UNMAPPED", data=b"", failure_address=address)


def self_test() -> None:
    base = 0x1000
    item_stride = 0x18
    object_index = 5
    item_address = base + object_index * item_stride
    memory = bytearray(0x1000)
    item_raw = struct.pack("<Q", 0) + bytes(range(16))
    offset = item_address - base
    memory[offset:offset + item_stride] = item_raw
    fake = FakeAddressSpace(base, bytes(memory))
    array = {
        "chunks": [base],
        "chunk_size": 65536,
        "item_stride": item_stride,
        "item_pointer_offset": 0,
        "num_elements": 6,
    }
    chunk, local, computed = registry_item_address(array, object_index)
    if (chunk, local, computed) != (0, object_index, item_address):
        fail("SELF_TEST_REGISTRY_ITEM_ADDRESS_FAILED")
    row = record_row(fake, object_index, array, {}, {}, {})
    if row["row_status"] != "NULL_ITEM" or row["item_read_status"] != "OK":
        fail("SELF_TEST_NULL_ITEM_ROW_FAILED")
    if row["item_raw_hex"] != item_raw.hex() or row["registry_index"] != object_index:
        fail("SELF_TEST_NULL_ITEM_RAW_PRESERVATION_FAILED")
    encoded = json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
    if json.loads(encoded)["registry_index"] != object_index:
        fail("SELF_TEST_JSON_SERIALIZATION_FAILED")
    with tempfile.TemporaryDirectory() as temporary:
        path = Path(temporary) / "registry.jsonl.gz"
        with path.open("wb") as raw_file:
            with gzip.GzipFile(
                filename="",
                fileobj=raw_file,
                mode="wb",
                compresslevel=GZIP_LEVEL,
                mtime=0,
            ) as compressed:
                compressed.write(encoded.encode("utf-8"))
        count, status_counts, error_rows = verify_jsonl_gzip(
            path, 1, start_index=object_index
        )
        if count != 1 or status_counts["NULL_ITEM"] != 1 or error_rows != 0:
            fail("SELF_TEST_GZIP_JSONL_READBACK_FAILED")
    if DATASET_SCHEMA != "uobject_registry_entry/v1":
        fail("SELF_TEST_DATASET_SCHEMA_ID_FAILED")
    print("U4_SELF_TEST_PROFILE_DRIVEN_SCHEMA_ID=PASS")
    print("U4_SELF_TEST_REGISTRY_ITEM_ADDRESS=PASS")
    print("U4_SELF_TEST_NULL_ITEM_ROW=PASS")
    print("U4_SELF_TEST_RAW_ITEM_PRESERVATION=PASS")
    print("U4_SELF_TEST_JSON_SERIALIZATION=PASS")
    print("U4_SELF_TEST_GZIP_JSONL_READBACK=PASS")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Universal profile-driven read-only UObject registry JSONL exporter"
    )
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--core", type=Path)
    parser.add_argument("--build-version")
    parser.add_argument("--profiles-dir", type=Path, default=build_detector.DEFAULT_PROFILES_DIR)
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--golden-dataset", type=Path)
    args = parser.parse_args()
    if args.self_test:
        self_test()
        if args.core is None:
            return 0
    if args.core is None or args.build_version is None:
        parser.error("--core and --build-version are required unless --self-test is used")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    dataset_path = args.dataset or (
        DATASET_DIR / f"SilverPalace_UObject_Registry_U4_{args.build_version}_{stamp}.jsonl.gz"
    )
    report_path = args.report or (
        REPORT_DIR / f"SilverPalace_UObject_Registry_U4_{args.build_version}_{stamp}.txt"
    )
    try:
        export_registry(
            args.core,
            args.build_version,
            args.profiles_dir.expanduser(),
            dataset_path,
            report_path,
            args.golden_dataset,
        )
    except ExportError as exc:
        print(f"EXPORT_REJECTED={exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"EXPORT_FAILED={type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
