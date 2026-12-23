#!/usr/bin/env python3
import base64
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
from datetime import datetime
from pathlib import Path

import core_address_space_probe as core_reader
import guobjectarray_discovery_probe as discovery
import uobject_registry_full_export as registry_producer

CORE = Path.home() / "sp.multikey.core"
ARCHIVE = Path.home() / "SilverPalace_Core_SDK_Archive"
DATASET = ARCHIVE / "archive" / "data" / "SilverPalace_UObject_Registry_20261220.jsonl.gz"
REPORT_DIR = ARCHIVE / "archive" / "reports" / "probes"
TAG = os.environ.get("SP_REPORT_TAG") or datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
REPORT_PATH = REPORT_DIR / f"SilverPalace_UEnum_Tail_Storage_Recon_CP88_{TAG}.txt"

REPO = "skirkzhdimenya-source/neznay"
BRANCH = "main"

EXPECTED_CORE_BYTES = 11_733_532_672
EXPECTED_DATASET_BYTES = 61_276_873
EXPECTED_DATASET_SHA256 = "ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672"
EXPECTED_REGISTRY_RECORDS = 379_591
EXPECTED_REGISTRY_OBJECTS = 375_561
EXPECTED_NULL_ITEMS = 4_030
EXPECTED_UENUM_OBJECTS = 3_243
EXPECTED_UENUM_CLASSES = {"Enum": 3_232, "UserDefinedEnum": 11}
EXPECTED_UENUM_CDO_COUNT = 2

PREFERRED_ARRAY_ADDRESS = 0x10D535EB8
EXPECTED_RUNTIME_ARRAY_ADDRESS = 0x10DA05EB8
EXPECTED_ARRAY_HEADER = (0x78B3777B0, 0, 0x100000, 379_591, 16, 6)
CHUNK_SIZE = 65_536
ITEM_STRIDE = 0x18
MAX_CHUNKS = 16

NAME_REGISTRY = 0x10D6BDE00
ALLOCATOR = NAME_REGISTRY + 0xC0
BLOCKS_OFFSET = 0x10
EXPECTED_NAME_STATE = (174, 0x9348)
NAME_BLOCK_BYTES = 0x20000
MAX_NAME_LENGTH = 0x3FF

UENUM_TYPES = {"Enum", "UserDefinedEnum"}
TAIL_CANDIDATE_OFFSETS = (0x30, 0x40)
MAX_ARRAY_NUM = 4_096
MAX_ARRAY_MAX = 65_536
MAX_ARRAY_BYTES = 16 * 1024 * 1024
MAX_STRING_UNITS = 4_096
MAX_STRING_MAX = 65_536
MAX_SAMPLES = 12

REPORT = [
    "SILVER PALACE UENUM TAIL STORAGE RECONNAISSANCE — CP88",
    "=======================================================",
    "Tests only CP10-observed UEnum low-tail pointer slots +0x30 and +0x40.",
    "All offsets and member names remain hypotheses; no generic Unreal layout offsets are assumed.",
    "The existing core is opened read-only. No process attach, live read, game write or IDA operation.",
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

def git_blob(data):
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()

def parse_address(value):
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.startswith("0x"):
        try:
            return int(value, 16)
        except ValueError:
            return 0
    return 0

def read_exact(space, address, size):
    result = space.read(address, size)
    if result.status == "OK" and len(result.data) == size:
        return result.data, result
    return None, result

def pointer_status(space, value):
    if value == 0:
        return "NULL"
    return space.classify(value)[0]

def parse_tarray_header(raw, offset=0):
    if offset < 0 or offset + 16 > len(raw):
        return None
    pointer, num, maximum = struct.unpack_from("<QII", raw, offset)
    return {"data": pointer, "num": num, "max": maximum}

def decode_name_value_pairs(raw, count, resolver):
    if count < 0 or len(raw) != count * 16:
        return {"status": "SIZE_MISMATCH", "entries": []}
    entries = []
    statuses = Counter()
    for index in range(count):
        entry_id, number = struct.unpack_from("<II", raw, index * 16)
        value = struct.unpack_from("<q", raw, index * 16 + 8)[0]
        decoded = resolver(entry_id)
        status = decoded.get("decode_status", "MISSING_STATUS")
        statuses[status] += 1
        entries.append({
            "entry_id": entry_id,
            "fname_number_raw": number,
            "name_status": status,
            "name": decoded.get("base_name"),
            "value": value,
        })
    all_ok = len(entries) > 0 and statuses.get("OK", 0) == len(entries)
    printable = all_ok and all(
        isinstance(item["name"], str)
        and bool(item["name"])
        and all(ch.isprintable() or ch in "\\t\\r\\n" for ch in item["name"])
        for item in entries
    )
    return {
        "status": "ALL_NAMES_VALID" if printable else "PARTIAL_OR_INVALID_NAMES",
        "all_names_valid": printable,
        "decode_status_counts": dict(statuses),
        "entries": entries,
    }

def decode_string_array(space, pointer, count):
    if count <= 0 or count > MAX_STRING_UNITS:
        return {"status": "COUNT_GUARD"}
    candidates = []
    raw16, read16 = read_exact(space, pointer, count * 2)
    if raw16 is not None:
        try:
            text16 = raw16.decode("utf-16le", errors="strict")
            if text16.endswith("\\x00") and "\\x00" not in text16[:-1]:
                value = text16[:-1]
                if all(ch.isprintable() or ch in "\\t\\r\\n" for ch in value):
                    candidates.append(("UTF16LE_NUL_TERMINATED", value, raw16.hex()))
        except UnicodeDecodeError:
            pass
    raw8, read8 = read_exact(space, pointer, count)
    if raw8 is not None:
        try:
            text8 = raw8.decode("utf-8", errors="strict")
            if text8.endswith("\\x00") and "\\x00" not in text8[:-1]:
                value = text8[:-1]
                if all(ch.isprintable() or ch in "\\t\\r\\n" for ch in value):
                    candidates.append(("UTF8_NUL_TERMINATED", value, raw8.hex()))
        except UnicodeDecodeError:
            pass
    if candidates:
        encoding, value, raw_hex = candidates[0]
        return {"status": "DECODED", "encoding": encoding, "value": value, "raw_hex": raw_hex}
    statuses = []
    if raw16 is None:
        statuses.append("UTF16_READ_" + read16.status)
    if raw8 is None:
        statuses.append("UTF8_READ_" + read8.status)
    return {"status": "NOT_DECODED", "read_statuses": statuses}

def load_registry():
    require(DATASET.is_file(), f"MISSING_INPUT_UOBJECT_REGISTRY={DATASET}")
    size = DATASET.stat().st_size
    require(size == EXPECTED_DATASET_BYTES, f"REGISTRY_SIZE_MISMATCH={size}")
    digest = sha256_file(DATASET)
    require(digest == EXPECTED_DATASET_SHA256, f"REGISTRY_SHA256_MISMATCH={digest}")

    enum_rows = []
    row_statuses = Counter()
    class_counts = Counter()
    null_count = 0
    object_count = 0
    malformed = 0

    import gzip
    with gzip.open(DATASET, "rt", encoding="utf-8", newline="") as handle:
        for expected_index, line in enumerate(handle):
            require(line.endswith("\\n"), f"REGISTRY_MISSING_NEWLINE_ROW={expected_index}")
            row = json.loads(line)
            require(row.get("record_type") == "uobject_registry_entry",
                    f"REGISTRY_RECORD_TYPE_MISMATCH_ROW={expected_index}")
            require(row.get("registry_index") == expected_index,
                    f"REGISTRY_INDEX_MISMATCH_ROW={expected_index}")
            status = row.get("row_status", "MISSING")
            row_statuses[status] += 1
            if status == "NULL_ITEM":
                null_count += 1
                continue
            obj = row.get("object")
            cls = row.get("class")
            if not isinstance(obj, dict) or not isinstance(cls, dict):
                malformed += 1
                continue
            object_count += 1
            class_name = ((cls.get("class_name") or {}).get("base_name"))
            if class_name not in UENUM_TYPES:
                continue
            object_name = ((obj.get("name") or {}).get("base_name"))
            require(isinstance(object_name, str) and object_name,
                    f"UENUM_OBJECT_NAME_MISSING_INDEX={expected_index}")
            enum_rows.append({
                "registry_index": expected_index,
                "object_va": parse_address(row.get("object_va")),
                "outer_va": parse_address(row.get("outer_va")),
                "class_va": parse_address(cls.get("class_va")),
                "class_name": class_name,
                "name": object_name,
                "object_flags": int(obj.get("object_flags", 0)),
                "fname_entry_id": int(obj.get("fname_entry_id", -1)),
                "internal_index": int(obj.get("internal_index", -1)),
                "raw_header_hex": obj.get("raw_header_hex"),
                "name_decode_status": (obj.get("name") or {}).get("decode_status"),
            })
            class_counts[class_name] += 1

    require(expected_index + 1 == EXPECTED_REGISTRY_RECORDS,
            f"REGISTRY_ROW_COUNT_MISMATCH={expected_index + 1}")
    require(object_count == EXPECTED_REGISTRY_OBJECTS,
            f"REGISTRY_OBJECT_COUNT_MISMATCH={object_count}")
    require(null_count == EXPECTED_NULL_ITEMS,
            f"REGISTRY_NULL_COUNT_MISMATCH={null_count}")
    require(malformed == 0, f"REGISTRY_MALFORMED_ROWS={malformed}")
    require(len(enum_rows) == EXPECTED_UENUM_OBJECTS,
            f"UENUM_COUNT_MISMATCH={len(enum_rows)}")
    require(dict(class_counts) == EXPECTED_UENUM_CLASSES,
            f"UENUM_CLASS_COUNTS_MISMATCH={dict(class_counts)}")
    cdo_count = sum(bool(row["object_flags"] & 0x10) for row in enum_rows)
    require(cdo_count == EXPECTED_UENUM_CDO_COUNT,
            f"UENUM_CDO_COUNT_MISMATCH={cdo_count}")
    names = [row["name"] for row in enum_rows]
    require(len(names) == len(set(names)), "UENUM_DUPLICATE_OBJECT_NAMES")

    REPORT.extend([
        f"REGISTRY_PATH={DATASET}",
        f"REGISTRY_BYTES={size}",
        f"REGISTRY_SHA256={digest}",
        f"REGISTRY_ROWS={expected_index + 1}",
        f"REGISTRY_OBJECTS={object_count}",
        f"REGISTRY_NULL_ITEMS={null_count}",
        f"REGISTRY_MALFORMED_ROWS={malformed}",
        f"REGISTRY_ROW_STATUS_COUNTS={dict(row_statuses)}",
        f"UENUM_OBJECTS={len(enum_rows)}",
        f"UENUM_CLASS_COUNTS={dict(class_counts)}",
        f"UENUM_CDO_FLAGS_BIT_0x10={cdo_count}",
        f"UENUM_UNIQUE_NAMES={len(set(names))}",
    ])
    return enum_rows

def read_name_pool(space):
    allocator_raw, allocator_read = read_exact(space, ALLOCATOR, 0x20)
    require(allocator_raw is not None,
            f"FNAME_ALLOCATOR_READ_FAILED={allocator_read.status}")
    current_block, current_cursor = struct.unpack_from("<II", allocator_raw, 8)
    require((current_block, current_cursor) == EXPECTED_NAME_STATE,
            f"FNAME_ALLOCATOR_STATE_MISMATCH={(current_block, current_cursor)!r}")
    blocks = []
    for index in range(current_block + 1):
        slot_raw, slot_read = read_exact(
            space, ALLOCATOR + BLOCKS_OFFSET + index * 8, 8
        )
        require(slot_raw is not None,
                f"FNAME_BLOCK_POINTER_READ_FAILED_{index}={slot_read.status}")
        pointer = struct.unpack("<Q", slot_raw)[0]
        require(pointer_status(space, pointer) == "FILE_BACKED",
                f"FNAME_BLOCK_NOT_FILE_BACKED_{index}=0x{pointer:X}")
        blocks.append(pointer)
    require(len(set(blocks)) == len(blocks), "FNAME_BLOCK_POINTERS_NOT_UNIQUE")
    cache = {}
    controls = ((373074, "SPMapStatus"), (1711570, "Default__SPMapStatus"))
    for entry_id, expected in controls:
        decoded = registry_producer.resolve_name(
            space, entry_id, blocks, current_block, current_cursor, cache
        )
        require(decoded.get("decode_status") == "OK"
                and decoded.get("base_name") == expected,
                f"FNAME_CONTROL_MISMATCH_{entry_id}={decoded!r}")
    REPORT.extend([
        f"FNAME_NAME_REGISTRY_VA=0x{NAME_REGISTRY:X}",
        f"FNAME_CURRENT_BLOCK={current_block}",
        f"FNAME_CURRENT_CURSOR=0x{current_cursor:X}",
        f"FNAME_BLOCKS_VERIFIED={len(blocks)}",
        "FNAME_KNOWN_CONTROLS=2/2",
        "FNAME_DECODER_SOURCE=uobject_registry_full_export.resolve_name",
    ])
    return blocks, current_block, current_cursor, cache

def verify_object_registry(space, rows, chunk_pointers, num_elements):
    counts = Counter()
    verified_rows = []
    failures = []
    for row in rows:
        index = row["registry_index"]
        address = row["object_va"]
        if address == 0 or not (0 <= index < num_elements):
            counts["INVALID_REGISTRY_IDENTITY"] += 1
            failures.append((row["name"], "INVALID_REGISTRY_IDENTITY"))
            continue
        chunk_index = index // CHUNK_SIZE
        local_index = index % CHUNK_SIZE
        if chunk_index >= len(chunk_pointers) or chunk_pointers[chunk_index] == 0:
            counts["ITEM_CHUNK_UNAVAILABLE"] += 1
            failures.append((row["name"], "ITEM_CHUNK_UNAVAILABLE"))
            continue
        header, header_read = read_exact(space, address, 0x28)
        if header is None:
            counts["HEADER_READ_" + header_read.status] += 1
            failures.append((row["name"], "HEADER_READ_" + header_read.status))
            continue
        expected_raw = row["raw_header_hex"]
        if not isinstance(expected_raw, str) or header.hex() != expected_raw:
            counts["RAW_HEADER_MISMATCH"] += 1
            failures.append((row["name"], "RAW_HEADER_MISMATCH"))
            continue
        flags = struct.unpack_from("<I", header, 8)[0]
        internal_index = struct.unpack_from("<i", header, 0x0C)[0]
        class_pointer = struct.unpack_from("<Q", header, 0x10)[0]
        name_id = struct.unpack_from("<I", header, 0x18)[0]
        outer_pointer = struct.unpack_from("<Q", header, 0x20)[0]
        if internal_index != index:
            counts["INTERNAL_INDEX_MISMATCH"] += 1
            failures.append((row["name"], "INTERNAL_INDEX_MISMATCH"))
            continue
        if class_pointer != row["class_va"]:
            counts["CLASS_POINTER_MISMATCH"] += 1
            failures.append((row["name"], "CLASS_POINTER_MISMATCH"))
            continue
        if name_id != row["fname_entry_id"]:
            counts["FNAME_ID_MISMATCH"] += 1
            failures.append((row["name"], "FNAME_ID_MISMATCH"))
            continue
        if outer_pointer != row["outer_va"]:
            counts["OUTER_POINTER_MISMATCH"] += 1
            failures.append((row["name"], "OUTER_POINTER_MISMATCH"))
            continue
        if flags != row["object_flags"]:
            counts["OBJECT_FLAGS_MISMATCH"] += 1
            failures.append((row["name"], "OBJECT_FLAGS_MISMATCH"))
            continue
        item_va = chunk_pointers[chunk_index] + local_index * ITEM_STRIDE
        item_raw, item_read = read_exact(space, item_va, 8)
        if item_raw is None:
            counts["ITEM_READ_" + item_read.status] += 1
            failures.append((row["name"], "ITEM_READ_" + item_read.status))
            continue
        item_pointer = struct.unpack("<Q", item_raw)[0]
        if item_pointer != address:
            counts["ITEM_POINTER_MISMATCH"] += 1
            failures.append((row["name"], "ITEM_POINTER_MISMATCH"))
            continue
        counts["VERIFIED"] += 1
        verified_rows.append(row)
    REPORT.extend([
        f"UENUM_OBJECT_HEADER_AND_ITEM_VERIFIED={counts['VERIFIED']}/{len(rows)}",
        f"UENUM_OBJECT_VALIDATION_COUNTS={dict(counts)}",
        f"UENUM_OBJECT_VALIDATION_FAILURE_EXAMPLES={failures[:20]!r}",
    ])
    require(counts["VERIFIED"] == len(rows),
            f"UENUM_OBJECT_VALIDATION_INCOMPLETE={dict(counts)}")
    return verified_rows

def inspect_pair_array(space, row, header, resolver):
    result = {
        "row": row,
        "header": header,
        "status": "NOT_TESTED",
        "entries": [],
    }
    pointer = header["data"]
    count = header["num"]
    maximum = header["max"]
    if pointer == 0:
        result["status"] = "NULL_DATA_POINTER"
        return result
    if count == 0:
        result["status"] = "EMPTY_ARRAY"
        return result
    if count > maximum:
        result["status"] = "NUM_EXCEEDS_MAX"
        return result
    if maximum > MAX_ARRAY_MAX:
        result["status"] = "MAX_CAPACITY_GUARD"
        return result
    if count > MAX_ARRAY_NUM or count * 16 > MAX_ARRAY_BYTES:
        result["status"] = "ARRAY_SIZE_GUARD"
        return result
    target_status = pointer_status(space, pointer)
    if target_status != "FILE_BACKED":
        result["status"] = "DATA_POINTER_" + target_status
        return result
    raw, raw_read = read_exact(space, pointer, count * 16)
    if raw is None:
        result["status"] = "ARRAY_READ_" + raw_read.status
        return result
    decoded = decode_name_value_pairs(raw, count, resolver)
    result.update(decoded)
    result["status"] = decoded["status"]
    return result

def inspect_string_array(space, row, header):
    result = {"row": row, "header": header, "status": "NOT_TESTED"}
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
    if maximum > MAX_STRING_MAX:
        result["status"] = "MAX_CAPACITY_GUARD"
        return result
    if count > MAX_STRING_UNITS:
        result["status"] = "STRING_SIZE_GUARD"
        return result
    target_status = pointer_status(space, pointer)
    if target_status != "FILE_BACKED":
        result["status"] = "DATA_POINTER_" + target_status
        return result
    decoded = decode_string_array(space, pointer, count)
    result.update(decoded)
    result["status"] = decoded["status"]
    return result

def summarize_candidate(label, results, category_key):
    status_counts = Counter(item["status"] for item in results)
    class_status = defaultdict(Counter)
    valid = []
    name_number_counts = Counter()
    name_counts = Counter()
    numeric_values = []
    string_equal = 0
    string_nonempty = 0
    max_counts = Counter()
    num_counts = Counter()
    for item in results:
        row = item["row"]
        class_status[row["class_name"]][item["status"]] += 1
        header = item["header"]
        num_counts[header["num"]] += 1
        max_counts[header["max"]] += 1
        if item["status"] == "ALL_NAMES_VALID":
            valid.append(item)
            for entry in item["entries"]:
                name_number_counts[entry["fname_number_raw"]] += 1
                name_counts[entry["name"]] += 1
                numeric_values.append(entry["value"])
        if item["status"] == "DECODED":
            value = item.get("value", "")
            if value:
                string_nonempty += 1
            if value == row["name"]:
                string_equal += 1
    status_samples = defaultdict(list)
    for item in results:
        status = item["status"]
        if len(status_samples[status]) < 4:
            status_samples[status].append({
                "enum": item["row"]["name"],
                "class": item["row"]["class_name"],
                "registry_index": item["row"]["registry_index"],
                "data_va": f"0x{item['header']['data']:X}",
                "num": item["header"]["num"],
                "max": item["header"]["max"],
            })
    REPORT.extend([
        "",
        label,
        f"{label}_STATUS_COUNTS={dict(status_counts)}",
        f"{label}_CLASS_STATUS_COUNTS={ {key: dict(value) for key, value in class_status.items()} }",
        f"{label}_FULLY_VALID_ROWS={len(valid)}/{len(results)}",
        f"{label}_NUM_TOP={num_counts.most_common(16)}",
        f"{label}_MAX_TOP={max_counts.most_common(16)}",
        f"{label}_STATUS_SAMPLES={dict(status_samples)}",
    ])
    if valid:
        REPORT.extend([
            f"{label}_TOTAL_DECODED_PAIRS={sum(len(item['entries']) for item in valid)}",
            f"{label}_UNIQUE_DECODED_NAMES={len(name_counts)}",
            f"{label}_DUPLICATE_NAME_OCCURRENCES={sum(v - 1 for v in name_counts.values() if v > 1)}",
            f"{label}_FNAME_NUMBER_RAW_COUNTS={dict(name_number_counts)}",
            f"{label}_NUMERIC_VALUE_MIN={min(numeric_values)}",
            f"{label}_NUMERIC_VALUE_MAX={max(numeric_values)}",
            f"{label}_NUMERIC_VALUE_DUPLICATE_OCCURRENCES={len(numeric_values) - len(set(numeric_values))}",
        ])
        for item in valid[:MAX_SAMPLES]:
            REPORT.append(
                "VALID_ENUM_ARRAY_SAMPLE="
                + json.dumps({
                    "enum": item["row"]["name"],
                    "class": item["row"]["class_name"],
                    "registry_index": item["row"]["registry_index"],
                    "object_va": f"0x{item['row']['object_va']:X}",
                    "data_va": f"0x{item['header']['data']:X}",
                    "num": item["header"]["num"],
                    "max": item["header"]["max"],
                    "entries": item["entries"][:8],
                }, ensure_ascii=False, sort_keys=True)
            )
    else:
        REPORT.append(f"{label}_NO_FULLY_VALID_ARRAY_ROWS=YES")
    return {
        "status_counts": status_counts,
        "fully_valid": len(valid),
        "numeric_values": numeric_values,
        "valid_rows": valid,
    }

def summarize_strings(results):
    status_counts = Counter(item["status"] for item in results)
    class_status = defaultdict(Counter)
    decoded = []
    for item in results:
        class_status[item["row"]["class_name"]][item["status"]] += 1
        if item["status"] == "DECODED":
            decoded.append(item)
    REPORT.extend([
        "",
        "CANDIDATE_SLOT_0x40_STRING_BUFFER_TEST",
        f"CANDIDATE_SLOT_0x40_STATUS_COUNTS={dict(status_counts)}",
        f"CANDIDATE_SLOT_0x40_CLASS_STATUS_COUNTS={ {key: dict(value) for key, value in class_status.items()} }",
        f"CANDIDATE_SLOT_0x40_DECODED_ROWS={len(decoded)}/{len(results)}",
        f"CANDIDATE_SLOT_0x40_OBJECT_NAME_EQUAL_ROWS={sum(item.get('value') == item['row']['name'] for item in decoded)}",
    ])
    for item in decoded[:MAX_SAMPLES]:
        REPORT.append(
            "DECODED_STRING_SAMPLE="
            + json.dumps({
                "enum": item["row"]["name"],
                "class": item["row"]["class_name"],
                "value": item.get("value"),
                "encoding": item.get("encoding"),
                "num": item["header"]["num"],
                "max": item["header"]["max"],
                "data_va": f"0x{item['header']['data']:X}",
            }, ensure_ascii=False, sort_keys=True)
        )
    return status_counts

def gh_json(endpoint, method=None, fields=None):
    command = ["gh", "api"]
    if method:
        command.extend(["--method", method])
    command.append(endpoint)
    for key, value in (fields or {}).items():
        command.extend(["-f", f"{key}={value}"])
    completed = subprocess.run(command, text=True, capture_output=True)
    require(completed.returncode == 0,
            f"GH_API_FAILED endpoint={endpoint} stderr={completed.stderr.strip()}")
    return json.loads(completed.stdout)

def repository_state():
    branch = gh_json(f"repos/{REPO}/branches/{BRANCH}")
    head = branch["commit"]["sha"]
    tree_sha = branch["commit"]["commit"]["tree"]["sha"]
    root = gh_json(f"repos/{REPO}/contents/")
    root_names = sorted(item["name"] for item in root)
    j_items = [item for item in root if item["name"] == "j.txt"]
    require(len(j_items) == 1, f"REPOSITORY_J_TXT_ENTRY_COUNT={len(j_items)}")
    tree = gh_json(f"repos/{REPO}/git/trees/{tree_sha}?recursive=1")
    require(tree.get("truncated") is False, "REPOSITORY_RECURSIVE_TREE_TRUNCATED")
    return {
        "head": head,
        "root_names": root_names,
        "j_txt_blob": j_items[0]["sha"],
        "tree_count": len(tree.get("tree", [])),
    }

def archive_report(path):
    data = path.read_bytes()
    local_blob = git_blob(data)
    remote_path = f"archive/reports/probes/{path.name}"
    uploaded = gh_json(
        f"repos/{REPO}/contents/{remote_path}",
        method="PUT",
        fields={
            "message": f"Archive UEnum Tail Storage Recon CP88 {TAG}",
            "branch": BRANCH,
            "content": base64.b64encode(data).decode("ascii"),
        },
    )
    remote_blob = uploaded["content"]["sha"]
    require(remote_blob == local_blob,
            f"GITHUB_GIT_BLOB_MISMATCH local={local_blob} remote={remote_blob}")
    readback = gh_json(f"repos/{REPO}/contents/{remote_path}?ref={BRANCH}")
    remote_bytes = base64.b64decode(readback["content"].replace("\\n", ""))
    require(readback["sha"] == local_blob and remote_bytes == data,
            "GITHUB_BYTE_READBACK_MISMATCH")
    return remote_path, local_blob, remote_blob, uploaded["commit"]["sha"]

def run_self_test():
    raw = bytearray(32)
    struct.pack_into("<QII", raw, 0, 0x1000, 2, 4)
    header = parse_tarray_header(raw, 0)
    require(header == {"data": 0x1000, "num": 2, "max": 4},
            "SELF_TEST_TARRAY_HEADER_FAILED")
    pairs = bytearray(32)
    struct.pack_into("<IIq", pairs, 0, 7, 0, -1)
    struct.pack_into("<IIq", pairs, 16, 8, 2, 42)
    names = {7: "Alpha", 8: "Beta"}
    decoded = decode_name_value_pairs(
        bytes(pairs), 2,
        lambda entry_id: {
            "decode_status": "OK" if entry_id in names else "NOT_FOUND",
            "base_name": names.get(entry_id),
        }
    )
    require(decoded["all_names_valid"]
            and [item["value"] for item in decoded["entries"]] == [-1, 42],
            "SELF_TEST_FNAME_VALUE_PAIR_FAILED")
    require(decoded["entries"][1]["fname_number_raw"] == 2,
            "SELF_TEST_FNAME_NUMBER_RAW_FAILED")
    print("CP88_SELF_TEST=PASS")
    print("CP88_SELF_TEST_CASES=3")

def run():
    started = time.perf_counter()
    require(REPORT_DIR.is_dir(), f"LOCAL_ARCHIVE_REPORT_DIRECTORY_MISSING={REPORT_DIR}")
    require(not REPORT_PATH.exists(), f"REFUSING_TO_OVERWRITE={REPORT_PATH}")
    require(CORE.is_file(), f"EXISTING_CORE_MISSING={CORE}")
    core_size = CORE.stat().st_size
    require(core_size == EXPECTED_CORE_BYTES,
            f"CORE_SIZE_MISMATCH expected={EXPECTED_CORE_BYTES} actual={core_size}")
    rows = load_registry()
    before = repository_state()

    fd = os.open(CORE, os.O_RDONLY)
    run_status = "FAILED"
    try:
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed = core_reader.parse_core_segments(data, core_size)
            require(parsed["header"]["filetype"] == core_reader.MH_CORE,
                    "CORE_NOT_MH_CORE")
            require(parsed["header"]["cpu"] == core_reader.CPU_TYPE_ARM64,
                    "CORE_NOT_ARM64")
            space = core_reader.CoreAddressSpace(data, parsed["segments"], core_size)

            images = discovery.find_main_image_slide(data, parsed["segments"])
            require(len(images) == 1, f"EMBEDDED_MAIN_IMAGE_MATCHES={len(images)}")
            _, image = images[0]
            runtime_array = PREFERRED_ARRAY_ADDRESS + image["slide"]
            require(runtime_array == EXPECTED_RUNTIME_ARRAY_ADDRESS,
                    f"RUNTIME_ARRAY_ADDRESS_MISMATCH=0x{runtime_array:X}")
            array_raw, array_read = read_exact(space, runtime_array, 0x20)
            require(array_raw is not None,
                    f"UOBJECT_ARRAY_HEADER_READ_FAILED={array_read.status}")
            array_header = struct.unpack("<QQIIII", array_raw)
            require(array_header == EXPECTED_ARRAY_HEADER,
                    f"UOBJECT_ARRAY_HEADER_MISMATCH={array_header!r}")
            objects_pointer, _, max_elements, num_elements, max_chunks, num_chunks = array_header
            require(max_elements == 0x100000 and num_elements == EXPECTED_REGISTRY_RECORDS
                    and max_chunks == MAX_CHUNKS and num_chunks == 6,
                    f"UOBJECT_ARRAY_COUNTS_MISMATCH={array_header!r}")
            chunk_raw, chunk_read = read_exact(space, objects_pointer, MAX_CHUNKS * 8)
            require(chunk_raw is not None,
                    f"UOBJECT_CHUNK_TABLE_READ_FAILED={chunk_read.status}")
            chunk_pointers = list(struct.unpack("<" + "Q" * MAX_CHUNKS, chunk_raw))
            require(sum(pointer != 0 for pointer in chunk_pointers) == 6,
                    "UOBJECT_ACTIVE_CHUNK_COUNT_MISMATCH")
            for index, pointer in enumerate(chunk_pointers):
                if index < num_chunks:
                    require(pointer_status(space, pointer) == "FILE_BACKED",
                            f"UOBJECT_CHUNK_NOT_FILE_BACKED_{index}=0x{pointer:X}")
                else:
                    require(pointer == 0, f"UOBJECT_INACTIVE_CHUNK_NON_NULL_{index}")

            blocks, current_block, current_cursor, name_cache = read_name_pool(space)
            verified_rows = verify_object_registry(space, rows, chunk_pointers, num_elements)

            pair_results = []
            string_results = []
            read_failures = Counter()
            tail_read_count = 0
            for row in verified_rows:
                tail_raw, tail_read = read_exact(space, row["object_va"] + 0x30, 0x20)
                if tail_raw is None:
                    read_failures[tail_read.status] += 1
                    continue
                tail_read_count += 1
                for offset in TAIL_CANDIDATE_OFFSETS:
                    local_offset = offset - 0x30
                    header = parse_tarray_header(tail_raw, local_offset)
                    if header is None:
                        read_failures["TAIL_HEADER_BOUNDS"] += 1
                        continue
                    if offset == 0x30:
                        resolver = lambda entry_id: registry_producer.resolve_name(
                            space, entry_id, blocks, current_block, current_cursor, name_cache
                        )
                        pair_results.append(inspect_pair_array(space, row, header, resolver))
                    else:
                        string_results.append(inspect_string_array(space, row, header))

            REPORT.extend([
                "",
                f"CORE_PATH={CORE}",
                f"CORE_BYTES={core_size}",
                f"CORE_SEGMENTS={len(parsed['segments'])}",
                f"EMBEDDED_MAIN_IMAGE_SLIDE=0x{image['slide']:X}",
                f"UOBJECT_ARRAY_RUNTIME_ADDRESS=0x{runtime_array:X}",
                f"UOBJECT_ARRAY_HEADER={array_header!r}",
                f"UOBJECT_CHUNKS_ACTIVE={num_chunks}/{max_chunks}",
                f"UENUM_SOURCE_ROWS_VERIFIED={len(verified_rows)}/{len(rows)}",
                f"UENUM_TAIL_WINDOW_READS={tail_read_count}",
                f"UENUM_TAIL_READ_FAILURES={dict(read_failures)}",
                "UENUM_TAIL_WINDOW_RANGE=+0x30..+0x4F",
                "UENUM_TAIL_EXTENT_WARNING=UObject allocation size is not yet validated; +0x40 remains a candidate and must not be used as an object-size boundary.",
                "CANDIDATE_HEADER_SHAPE=<pointer:u64, num:u32, max:u32>",
                "CANDIDATE_0x30_ELEMENT_SHAPE_TEST=<FName words:u32,u32; value:i64; stride:16>",
                "CANDIDATE_0x40_STRING_SHAPE_TEST=<TCHAR array; UTF-16LE and UTF-8 NUL-terminated probes>",
            ])

            pair_summary = summarize_candidate(
                "CANDIDATE_SLOT_0x30_FNAME_VALUE_ARRAY_TEST",
                pair_results,
                "class_name"
            )
            string_summary = summarize_strings(string_results)
            REPORT.extend([
                "",
                "SCOPE_AND_SAFETY",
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
                "FNAME_POOL_WRITE=NO",
                "SQLITE_OPENED=NO",
                "CP88_STATUS=UENUM_TAIL_RECON_COMPLETE",
                f"CP88_PAIR_ARRAY_VALID_ROWS={pair_summary['fully_valid']}",
                f"CP88_STRING_ARRAY_DECODED_ROWS={string_summary.get('DECODED', 0)}",
            ])
            run_status = "PASS"

    finally:
        os.close(fd)

    REPORT.extend([
        "",
        f"CP88_FINAL_STATUS={run_status}",
        f"ELAPSED_SECONDS={time.perf_counter() - started:.3f}",
    ])
    report_bytes = ("\n".join(REPORT) + "\n").encode("utf-8")
    with REPORT_PATH.open("xb") as handle:
        handle.write(report_bytes)
    local_sha = hashlib.sha256(report_bytes).hexdigest()
    local_blob = git_blob(report_bytes)
    remote_path, remote_blob_local, remote_blob, commit = archive_report(REPORT_PATH)
    after = repository_state()
    require(after["root_names"] == before["root_names"], "REPOSITORY_ROOT_ENTRIES_CHANGED")
    require(after["j_txt_blob"] == before["j_txt_blob"], "J_TXT_BLOB_CHANGED")
    REPORT.extend([])
    print(f"CP88_REPORT_PATH={REPORT_PATH}")
    print(f"CP88_REPORT_BYTES={len(report_bytes)}")
    print(f"CP88_REPORT_SHA256={local_sha}")
    print(f"CP88_REPORT_GIT_BLOB={local_blob}")
    print(f"CP88_GITHUB_PATH={remote_path}")
    print(f"CP88_GITHUB_COMMIT={commit}")
    print(f"CP88_GITHUB_BLOB={remote_blob}")
    print("CP88_GITHUB_BYTE_READBACK=VERIFIED")
    print(f"CP88_REPOSITORY_ROOT_ENTRIES={after['root_names']}")
    print(f"CP88_REPOSITORY_J_TXT_BLOB_UNCHANGED={after['j_txt_blob']}")
    print(f"CP88_RECURSIVE_TREE_COUNT={after['tree_count']}")
    print("CP88_RECURSIVE_TREE_TRUNCATED=false")
    print("CP88_GITHUB_ARCHIVE=VERIFIED")
    print("CP88_FINAL_STATUS=PASS")

def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        run_self_test()
        return
    try:
        started = time.perf_counter()
        run()
    except Exception as exc:
        failure = [
            "SILVER PALACE UENUM TAIL STORAGE RECONNAISSANCE — CP88",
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
            print(f"CP88_REPORT_PATH={REPORT_PATH}", file=sys.stderr)
        raise SystemExit(1)

if __name__ == "__main__":
    main()
