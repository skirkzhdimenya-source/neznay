#!/usr/bin/env python3
import argparse
import collections
import gzip
import hashlib
import json
import os
import sqlite3
import struct
import sys
import time
from pathlib import Path

RUN_TAG = os.environ.get("SP_REPORT_TAG") or time.strftime("%Y%m%d_%H%M%S", time.gmtime())
os.environ["SP_REPORT_TAG"] = RUN_TAG

import ffield_full_chain_validation_probe as cp15

cp14 = cp15.cp14
core_reader = cp14.core_reader
discovery = cp14.discovery

CORE_BYTES = 11_733_532_672
REGISTRY_PATH = Path("/tmp/SilverPalace_UObject_Registry_20261220.jsonl.gz")
REGISTRY_BYTES = 61_276_873
REGISTRY_SHA256 = "ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672"

CP32_PATH = Path("/tmp/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz")
CP32_BYTES = 15_191_073
CP32_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP32_CATALOG_SHA256 = "3c398b17fb856e69c99fe6bbba061a317617f493e06bd2a935469952336ab06b"

EXPECTED_CP32_COUNTS = {
    "sdk_manifest": 1,
    "sdk_type": 40_639,
    "sdk_chain": 32_726,
    "sdk_alias": 53,
    "sdk_field": 132_274,
    "total": 205_693,
}
EXPECTED_UFUNCTION_TYPES = 23_141
EXPECTED_UFUNCTION_CHILD_FIELDS = 53_057
EXPECTED_UFUNCTION_NEXT = {
    "SAME_OUTER": 20_213,
    "DIFFERENT_OUTER": 11,
}
UFUNCTION_CLASSES = {
    "Function",
    "DelegateFunction",
    "SparseDelegateFunction",
    "LuaFunction",
    "LinkerPlaceholderFunction",
}

HEADER_WINDOW_BYTES = 0xE0
HEADER_SCAN_START = 0x60
U32_OFFSETS = tuple(range(HEADER_SCAN_START, HEADER_WINDOW_BYTES - 3, 4))
U16_OFFSETS = tuple(range(HEADER_SCAN_START, HEADER_WINDOW_BYTES - 1, 2))
U8_OFFSETS = tuple(range(HEADER_SCAN_START, HEADER_WINDOW_BYTES))
QWORD_OFFSETS = tuple(range(HEADER_SCAN_START, HEADER_WINDOW_BYTES - 7, 8))

SCHEMA_VERSION = "silver-palace-core-sdk-ufunction-header-survey/1"
OUTPUT_GZ = Path(f"/tmp/SilverPalace_SDK_UFunction_Header_Survey_CP39_{RUN_TAG}.jsonl.gz")
OUTPUT_REPORT = Path(f"/tmp/SilverPalace_SDK_UFunction_Header_Survey_CP39_{RUN_TAG}.txt")

REPORT = [
    "SILVER PALACE SDK UFUNCTION HEADER / PARAMETER CANDIDATE SURVEY — CP39",
    "=====================================================================",
    "Surveys only the 23,141 UFUNCTION objects already present in CP32 and the committed UObject registry.",
    "Reads a bounded 0xE0-byte window per UFunction from the existing core; this is not an allocation-size claim.",
    "Correlates raw header candidates with canonical ChildProperties FFields and their raw scalar/flag candidates.",
    "No UFunction member names or CPF bit names are promoted by this survey.",
    "Read-only existing core; no process attach, live-memory read, game write or IDA operation.",
]


def fail(message):
    raise RuntimeError(message)


def require(condition, message):
    if not condition:
        fail(message)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_blob_sha(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def json_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def parse_address(value, label, allow_null=False):
    if value is None:
        if allow_null:
            return 0
        fail(f"{label}: null address")
    if isinstance(value, int):
        number = value
    elif isinstance(value, str):
        if value == "0x0" and allow_null:
            return 0
        if not value.startswith("0x") or len(value) <= 2:
            fail(f"{label}: malformed address {value!r}")
        try:
            number = int(value[2:], 16)
        except ValueError:
            fail(f"{label}: malformed address {value!r}")
    else:
        fail(f"{label}: unsupported address type {type(value).__name__}")
    require(0 <= number <= 0xFFFFFFFFFFFFFFFF, f"{label}: address outside uint64")
    if number == 0 and not allow_null:
        fail(f"{label}: unexpected null address")
    return number


def parse_candidate_int(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value, 0)
        except ValueError:
            return None
    return None


def read_jsonl_gzip(path):
    rows = []
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        for index, line in enumerate(handle):
            require(line.endswith("\n"), f"JSONL row {index} lacks final newline")
            require(line.strip(), f"JSONL row {index} is blank")
            row = json.loads(line)
            require(isinstance(row, dict), f"JSONL row {index} is not an object")
            rows.append(row)
    return rows


def validate_input_file(path, expected_bytes, expected_sha, label):
    require(path.is_file(), f"{label} missing: {path}")
    size = path.stat().st_size
    require(size == expected_bytes, f"{label} size mismatch: {size}")
    digest = sha256_file(path)
    require(digest == expected_sha, f"{label} SHA-256 mismatch: {digest}")
    return size, digest


def load_cp32(path):
    rows = read_jsonl_gzip(path)
    counts = collections.Counter(row.get("record_type") for row in rows)
    counts["total"] = len(rows)
    require(dict(counts) == EXPECTED_CP32_COUNTS, f"CP32 row counts mismatch: {dict(counts)!r}")

    manifest = rows[0]
    require(manifest.get("record_type") == "sdk_manifest", "CP32 manifest missing")
    require(manifest.get("schema_version") == "silver-palace-core-sdk/1", "CP32 schema mismatch")
    require(manifest.get("source_catalog_sha256") == CP32_CATALOG_SHA256,
            "CP32 source catalog hash mismatch")
    require(manifest.get("source_catalog_bytes") == 15_676_358,
            "CP32 source catalog byte count mismatch")

    types = {}
    chains = {}
    fields = {}
    aliases = {}

    for row in rows[1:]:
        kind = row.get("record_type")
        if kind == "sdk_type":
            address = parse_address(row.get("address"), "CP32 type address")
            require(address not in types, f"Duplicate CP32 type address 0x{address:X}")
            types[address] = row
        elif kind == "sdk_chain":
            address = parse_address(row.get("chain_ref"), "CP32 chain address")
            require(address not in chains, f"Duplicate CP32 chain address 0x{address:X}")
            chains[address] = row
        elif kind == "sdk_field":
            address = parse_address(row.get("address"), "CP32 field address")
            require(address not in fields, f"Duplicate CP32 field address 0x{address:X}")
            fields[address] = row
        elif kind == "sdk_alias":
            alias_address = parse_address(row.get("alias_type_ref"), "CP32 alias address")
            canonical_address = parse_address(row.get("canonical_type_ref"), "CP32 canonical alias address")
            require(alias_address not in aliases, f"Duplicate CP32 alias 0x{alias_address:X}")
            aliases[alias_address] = canonical_address

    require(len(types) == EXPECTED_CP32_COUNTS["sdk_type"], "CP32 type count mismatch")
    require(len(chains) == EXPECTED_CP32_COUNTS["sdk_chain"], "CP32 chain count mismatch")
    require(len(fields) == EXPECTED_CP32_COUNTS["sdk_field"], "CP32 field count mismatch")
    require(len(aliases) == EXPECTED_CP32_COUNTS["sdk_alias"], "CP32 alias count mismatch")
    require(len(aliases) == 53, "CP32 Function/LuaFunction alias population changed")

    ufunctions = {
        address: row for address, row in types.items()
        if row.get("source_category") == "UFUNCTION"
    }
    require(len(ufunctions) == EXPECTED_UFUNCTION_TYPES,
            f"CP32 UFUNCTION count mismatch: {len(ufunctions)}")

    fields_by_owner = collections.defaultdict(list)
    for address, row in fields.items():
        owner = parse_address(row.get("owner_type_ref"), "CP32 FField owner")
        fields_by_owner[owner].append((address, row))

    field_refs_by_function = {}
    canonical_functions = {}
    alias_rows = []

    for address, row in sorted(ufunctions.items()):
        canonical_ref = parse_address(row.get("canonical_type_ref"), "Canonical UFunction ref")
        require(canonical_ref in types, f"UFunction canonical ref missing at 0x{address:X}")
        require(types[canonical_ref].get("source_category") == "UFUNCTION",
                f"UFunction canonical ref has wrong category at 0x{address:X}")
        if address == canonical_ref:
            canonical_functions[address] = row
        else:
            require(aliases.get(address) == canonical_ref,
                    f"UFunction alias map mismatch at 0x{address:X}")
            alias_rows.append(row)

        child_chain_ref = parse_address(row.get("child_chain_ref"), "UFunction ChildProperties ref", True)
        metadata = row.get("source_metadata") or {}
        child_meta = metadata.get("child_properties") or {}
        field_count = child_meta.get("field_count")
        require(isinstance(field_count, int) and field_count >= 0,
                f"UFunction ChildProperties count missing at 0x{address:X}")

        if not child_chain_ref:
            require(field_count == 0, f"UFunction 0x{address:X} has fields but no chain")
            field_refs_by_function[address] = []
            continue

        chain = chains.get(child_chain_ref)
        require(chain is not None, f"UFunction chain missing at 0x{address:X}")
        sources = [parse_address(value, "UFunction chain source") for value in chain.get("source_type_refs", [])]
        require(address in sources, f"UFunction 0x{address:X} not listed in its chain sources")
        require(parse_address(chain.get("canonical_owner_type_ref"), "Chain canonical owner") == canonical_ref,
                f"UFunction canonical owner mismatch at 0x{address:X}")
        chain_fields = [parse_address(value, "UFunction chain field ref") for value in chain.get("field_refs", [])]
        require(len(chain_fields) == field_count, f"UFunction chain field count mismatch at 0x{address:X}")

        if address == canonical_ref:
            owner_fields = fields_by_owner.get(canonical_ref, [])
            owner_refs = {field_address for field_address, _ in owner_fields}
            require(owner_refs == set(chain_fields),
                    f"UFunction CP32 owner fields differ from ChildProperties chain at 0x{address:X}")
            field_refs_by_function[address] = [fields[field_address] for field_address in chain_fields]
        else:
            canonical_chain_ref = parse_address(types[canonical_ref].get("child_chain_ref"),
                                                "Canonical UFunction chain ref", True)
            require(canonical_chain_ref == child_chain_ref,
                    f"LuaFunction alias chain does not match canonical Function at 0x{address:X}")
            field_refs_by_function[address] = [fields[field_address] for field_address in chain_fields]

    canonical_field_total = sum(len(fields_by_owner.get(address, [])) for address in canonical_functions)
    require(canonical_field_total == EXPECTED_UFUNCTION_CHILD_FIELDS,
            f"Canonical UFunction direct ChildProperties fields mismatch: {canonical_field_total}")

    return rows, types, chains, fields, aliases, ufunctions, canonical_functions, fields_by_owner, field_refs_by_function, counts


def parse_embedded_image_ranges(data, image):
    file_offset = image["file_offset"]
    header = core_reader.MACH_HEADER_64.unpack_from(data, file_offset)
    magic, cpu, subtype, filetype, ncmds, sizeofcmds, flags, reserved = header
    require(magic == core_reader.MH_MAGIC_64, "Embedded image Mach-O magic mismatch")
    require(cpu == core_reader.CPU_TYPE_ARM64 and filetype == 2,
            "Embedded image is not the expected ARM64 executable")
    require(0 < ncmds <= core_reader.MAX_LOAD_COMMANDS, "Embedded image load-command count invalid")
    command_start = file_offset + core_reader.MACH_HEADER_64.size
    command_end = command_start + sizeofcmds
    require(command_end <= len(data), "Embedded image commands exceed core bytes")
    cursor = command_start
    all_ranges = []
    exec_ranges = []
    for index in range(ncmds):
        require(cursor + core_reader.LOAD_COMMAND.size <= command_end,
                f"Embedded image command {index} header outside command area")
        cmd, cmdsize = core_reader.LOAD_COMMAND.unpack_from(data, cursor)
        require(cmdsize >= core_reader.LOAD_COMMAND.size and cursor + cmdsize <= command_end,
                f"Embedded image command {index} size invalid")
        if cmd == core_reader.LC_SEGMENT_64:
            require(cmdsize >= core_reader.SEGMENT_COMMAND_64.size,
                    f"Embedded image segment command {index} is truncated")
            raw = core_reader.SEGMENT_COMMAND_64.unpack_from(data, cursor)
            name = core_reader.clean_segment_name(raw[2])
            vmaddr = raw[3]
            vmsize = raw[4]
            maxprot = raw[7]
            initprot = raw[8]
            if vmsize:
                start = vmaddr + image["slide"]
                end = start + vmsize
                require(end > start, f"Embedded image segment {name} has invalid range")
                all_ranges.append((start, end, name, initprot, maxprot))
                if initprot & 0x4:
                    exec_ranges.append((start, end, name))
        cursor += cmdsize
    require(cursor == command_end, "Embedded image command cursor mismatch")
    require(exec_ranges, "No executable segment found in embedded main image")
    return all_ranges, exec_ranges


def in_ranges(address, ranges):
    for start, end, name, *rest in ranges:
        if start <= address < end:
            return name
    return None


def pointer_classification(space, objects, types, fields, address, all_ranges, exec_ranges):
    if address == 0:
        return "NULL"
    exec_name = in_ranges(address, exec_ranges)
    if exec_name is not None:
        return "MAIN_IMAGE_EXEC:" + exec_name
    image_name = in_ranges(address, all_ranges)
    if image_name is not None:
        return "MAIN_IMAGE_NONEXEC:" + image_name
    if address in types:
        return "SDK_TYPE"
    if address in fields:
        return "CANONICAL_FFIELD"
    if address in objects:
        return "UOBJECT_REGISTRY"
    status = cp14.pointer_status(space, address)
    return status


def field_candidate(row):
    metadata = row.get("source_metadata") or {}
    values = metadata.get("candidate_scalar_values") or {}
    return {
        "element_size": parse_candidate_int(values.get("+0x30_u32")),
        "flags_38": parse_candidate_int(values.get("+0x38_u64")),
        "offset_internal": parse_candidate_int(values.get("+0x44_i32")),
        "field_flags_28_raw": metadata.get("field_flags_0x28_raw"),
        "raw_candidate_values": values,
    }


def build_function_field_metrics(field_rows):
    bit_counts = [0] * 64
    flag_fields = []
    extent_rows = []
    field_class_counts = collections.Counter()
    valid_offsets = 0
    valid_sizes = 0
    max_end = None
    max_offset = None
    size_sum = 0

    for ordinal, row in enumerate(field_rows):
        metadata = row.get("source_metadata") or {}
        field_class = metadata.get("field_class")
        field_name = metadata.get("name")
        candidate = field_candidate(row)
        flags = candidate["flags_38"]
        offset = candidate["offset_internal"]
        element_size = candidate["element_size"]
        field_class_counts[field_class or "<NULL>"] += 1

        if flags is not None and flags >= 0:
            flag_fields.append({
                "address": row["address"],
                "name": field_name,
                "field_class": field_class,
                "flags_38": flags,
                "offset_internal": offset,
                "element_size": element_size,
            })
            for bit in range(64):
                if flags & (1 << bit):
                    bit_counts[bit] += 1

        if offset is not None and 0 <= offset <= 0xFFFF:
            valid_offsets += 1
            if max_offset is None or offset > max_offset:
                max_offset = offset
        if element_size is not None and 0 < element_size <= 0x10000:
            valid_sizes += 1
            size_sum += element_size
        if (
            offset is not None and 0 <= offset <= 0xFFFF
            and element_size is not None and 0 < element_size <= 0x10000
        ):
            end = offset + element_size
            extent_rows.append({
                "address": row["address"],
                "name": field_name,
                "field_class": field_class,
                "offset_internal": offset,
                "element_size": element_size,
                "end_candidate": end,
            })
            if max_end is None or end > max_end:
                max_end = end

    return {
        "field_count": len(field_rows),
        "flag_candidate_fields": flag_fields,
        "flag_bit_counts": bit_counts,
        "field_class_counts": field_class_counts,
        "valid_offset_count": valid_offsets,
        "valid_element_size_count": valid_sizes,
        "extent_fields": extent_rows,
        "parameter_block_end_candidate": max_end,
        "max_offset_candidate": max_offset,
        "sum_element_size_candidate": size_sum if valid_sizes == len(field_rows) else None,
    }


def summarize_counter(counter, limit=8):
    return [(value, count) for value, count in counter.most_common(limit)]


def candidate_header_summaries(function_records):
    u32_stats = {}
    u16_stats = {}
    u8_stats = {}
    qword_stats = {}

    for offset in U32_OFFSETS:
        counter = collections.Counter()
        for row in function_records:
            raw = row["raw"]
            if raw is not None:
                counter[struct.unpack_from("<I", raw, offset)[0]] += 1
        u32_stats[offset] = {
            "counter": counter,
            "valid": sum(counter.values()),
            "nonzero": sum(count for value, count in counter.items() if value),
            "unique": len(counter),
            "maximum": max(counter) if counter else None,
            "le_ffff": sum(count for value, count in counter.items() if value <= 0xFFFF),
            "le_ffffff": sum(count for value, count in counter.items() if value <= 0xFFFFFF),
        }

    for offset in U16_OFFSETS:
        counter = collections.Counter()
        for row in function_records:
            raw = row["raw"]
            if raw is not None:
                counter[struct.unpack_from("<H", raw, offset)[0]] += 1
        u16_stats[offset] = {
            "counter": counter,
            "valid": sum(counter.values()),
            "nonzero": sum(count for value, count in counter.items() if value),
            "unique": len(counter),
            "maximum": max(counter) if counter else None,
        }

    for offset in U8_OFFSETS:
        counter = collections.Counter()
        for row in function_records:
            raw = row["raw"]
            if raw is not None:
                counter[raw[offset]] += 1
        u8_stats[offset] = {
            "counter": counter,
            "valid": sum(counter.values()),
            "nonzero": sum(count for value, count in counter.items() if value),
            "unique": len(counter),
            "maximum": max(counter) if counter else None,
        }

    for offset in QWORD_OFFSETS:
        statuses = collections.Counter()
        targets = collections.Counter()
        for row in function_records:
            raw = row["raw"]
            if raw is None:
                continue
            value = struct.unpack_from("<Q", raw, offset)[0]
            status = row["pointer_classes"].get(offset)
            statuses[status] += 1
            if value:
                targets[value] += 1
        qword_stats[offset] = {
            "statuses": statuses,
            "targets": targets,
            "valid": sum(statuses.values()),
        }

    return u32_stats, u16_stats, u8_stats, qword_stats


def compare_header_words_to_extents(function_records, u16_stats):
    results = []
    for offset in U16_OFFSETS:
        equal_end = 0
        below_end = 0
        comparable = 0
        equal_max_offset = 0
        equal_sum = 0
        for row in function_records:
            raw = row["raw"]
            metrics = row["field_metrics"]
            if raw is None:
                continue
            value = struct.unpack_from("<H", raw, offset)[0]
            end = metrics["parameter_block_end_candidate"]
            max_offset = metrics["max_offset_candidate"]
            size_sum = metrics["sum_element_size_candidate"]
            if end is not None:
                comparable += 1
                equal_end += int(value == end)
                below_end += int(value >= end)
            if max_offset is not None:
                equal_max_offset += int(value == max_offset)
            if size_sum is not None:
                equal_sum += int(value == size_sum)
        results.append({
            "offset": offset,
            "comparable": comparable,
            "equal_end": equal_end,
            "greater_or_equal_end": below_end,
            "equal_max_offset": equal_max_offset,
            "equal_sum_elements": equal_sum,
        })
    return sorted(results, key=lambda row: (
        row["equal_end"], row["greater_or_equal_end"], row["equal_max_offset"]
    ), reverse=True)


def select_numparm_byte_candidates(function_records, u8_stats):
    scored = []
    for offset, stats in u8_stats.items():
        comparable = 0
        le_field_count = 0
        equal_field_count = 0
        for row in function_records:
            raw = row["raw"]
            if raw is None:
                continue
            count = row["field_metrics"]["field_count"]
            value = raw[offset]
            comparable += 1
            if value <= count:
                le_field_count += 1
            if value == count:
                equal_field_count += 1
        nonzero = stats["nonzero"]
        if comparable and nonzero:
            scored.append({
                "offset": offset,
                "comparable": comparable,
                "value_le_child_field_count": le_field_count,
                "equal_child_field_count": equal_field_count,
                "nonzero": nonzero,
                "unique": stats["unique"],
                "maximum": stats["maximum"],
            })
    return sorted(scored, key=lambda row: (
        row["value_le_child_field_count"],
        row["equal_child_field_count"],
        -row["unique"],
    ), reverse=True)[:16]


def compare_candidate_parameter_count_bits(function_records, byte_candidates):
    results = []
    canonical = [row for row in function_records if row["canonical"]]
    for byte_candidate in byte_candidates:
        offset = byte_candidate["offset"]
        for bit in range(64):
            comparable = 0
            matches = 0
            for row in canonical:
                raw = row["raw"]
                if raw is None:
                    continue
                count = row["field_metrics"]["field_count"]
                flag_count = row["field_metrics"]["flag_bit_counts"][bit]
                value = raw[offset]
                comparable += 1
                matches += int(value == flag_count)
            if comparable:
                results.append({
                    "header_byte_offset": offset,
                    "field_flags_38_bit_candidate": bit,
                    "matches": matches,
                    "comparable": comparable,
                    "rate": matches / comparable,
                })
    return sorted(results, key=lambda row: (
        row["matches"], row["rate"]
    ), reverse=True)


def compare_return_offset_bits(function_records, u16_stats):
    canonical = [row for row in function_records if row["canonical"] and row["raw"] is not None]
    bit_return_data = {}
    for bit in range(64):
        per_function = {}
        functions_one = 0
        functions_multiple = 0
        for row in canonical:
            flagged = [
                field for field in row["field_metrics"]["flag_candidate_fields"]
                if field["flags_38"] & (1 << bit)
            ]
            if len(flagged) == 1:
                functions_one += 1
                per_function[row["address"]] = flagged[0]["offset_internal"]
            elif len(flagged) > 1:
                functions_multiple += 1
        if functions_one >= 20 and functions_multiple < max(5, functions_one // 10):
            bit_return_data[bit] = {
                "per_function": per_function,
                "one": functions_one,
                "multiple": functions_multiple,
            }

    results = []
    for bit, candidate in bit_return_data.items():
        for offset in U16_OFFSETS:
            matches = 0
            comparable = 0
            for row in canonical:
                expected = candidate["per_function"].get(row["address"])
                if expected is None:
                    continue
                value = struct.unpack_from("<H", row["raw"], offset)[0]
                comparable += 1
                matches += int(value == expected)
            if comparable:
                results.append({
                    "field_flags_38_bit_candidate": bit,
                    "header_u16_offset": offset,
                    "matches": matches,
                    "comparable": comparable,
                    "functions_with_one_flagged_field": candidate["one"],
                    "functions_with_multiple_flagged_fields": candidate["multiple"],
                    "rate": matches / comparable,
                })
    return sorted(results, key=lambda row: (
        row["matches"], row["rate"]
    ), reverse=True)


def build_sidecar_rows(function_records, child_field_rows, manifest):
    yield manifest
    for row in function_records:
        field_metrics = row["field_metrics"]
        candidate_pointers = []
        if row["raw"] is not None:
            for offset in QWORD_OFFSETS:
                value = struct.unpack_from("<Q", row["raw"], offset)[0]
                candidate_pointers.append({
                    "offset": f"+0x{offset:X}",
                    "value": f"0x{value:X}",
                    "target_classification": row["pointer_classes"].get(offset),
                })
        yield {
            "record_type": "sdk_ufunction_header_candidate",
            "address": row["address"],
            "name": row["name"],
            "object_class": row["object_class"],
            "registry_index": row["registry_index"],
            "outer_ref": row["outer_ref"],
            "super_struct_ref": row["super_struct_ref"],
            "canonical_type_ref": row["canonical_type_ref"],
            "alias_of": row["alias_of"],
            "child_chain_ref": row["child_chain_ref"],
            "child_chain_role": row["child_chain_role"],
            "direct_child_field_count": field_metrics["field_count"],
            "field_flags_38_candidate_bit_counts": field_metrics["flag_bit_counts"],
            "element_size_candidate_valid_count": field_metrics["valid_element_size_count"],
            "offset_internal_candidate_valid_count": field_metrics["valid_offset_count"],
            "parameter_block_end_candidate": field_metrics["parameter_block_end_candidate"],
            "max_offset_candidate": field_metrics["max_offset_candidate"],
            "header_window_bytes": HEADER_WINDOW_BYTES if row["raw"] is not None else 0,
            "header_read_status": row["read_status"],
            "raw_header_0xE0_hex": row["raw"].hex() if row["raw"] is not None else None,
            "qword_pointer_slot_candidates": candidate_pointers,
            "prefix_cross_checks": row["prefix_checks"],
            "u_field_next_plus_0x28_candidate": row["u_field_next_plus_0x28"],
        }
    for row in child_field_rows:
        yield row


def write_jsonl_gzip(path, rows):
    partial = Path(str(path) + ".partial")
    require(not path.exists(), f"Refusing to overwrite existing output: {path}")
    require(not partial.exists(), f"Refusing to overwrite partial output: {partial}")
    with partial.open("wb") as raw:
        with gzip.GzipFile(filename="", fileobj=raw, mode="wb", compresslevel=6, mtime=0) as zipped:
            for row in rows:
                zipped.write((json_text(row) + "\n").encode("utf-8"))
    partial.replace(path)


def readback_counts(path):
    counts = collections.Counter()
    total = 0
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        for index, line in enumerate(handle):
            require(line.endswith("\n"), f"Sidecar row {index} lacks newline")
            row = json.loads(line)
            counts[row.get("record_type")] += 1
            total += 1
    return total, counts


def build(args):
    validate_input_file(CP32_PATH, CP32_BYTES, CP32_SHA256, "CP32 SDK")
    validate_input_file(REGISTRY_PATH, REGISTRY_BYTES, REGISTRY_SHA256, "UObject registry")

    (
        cp32_rows, types, chains, fields, aliases, ufunctions,
        canonical_functions, fields_by_owner, field_refs_by_function, cp32_counts
    ) = load_cp32(CP32_PATH)

    output_gzip = Path(args.output_gzip)
    report_path = Path(args.report)
    require(not output_gzip.exists(), f"Refusing to overwrite output: {output_gzip}")
    require(not report_path.exists(), f"Refusing to overwrite report: {report_path}")

    dependency_report = []
    cp14.REPORT = dependency_report
    cp15.REPORT = dependency_report

    fd, data, space, objects, groups, chunks, blocks, current_block, current_cursor = cp15.initialize_core()
    function_records = []
    read_failures = collections.Counter()
    prefix_checks = collections.Counter()
    outer_next_counts = collections.Counter()
    object_class_counts = collections.Counter()
    field_class_counts = collections.Counter()
    total_direct_fields = 0
    child_field_rows = []
    canonical_field_metrics = {}

    try:
        cp14.verify_registry_items(space, groups, chunks)
        registry_functions = {node["va"]: node for node in groups["UFUNCTION"]}
        require(len(registry_functions) == EXPECTED_UFUNCTION_TYPES,
                f"Registry UFunction count mismatch: {len(registry_functions)}")

        parsed = core_reader.parse_core_segments(data, CORE_BYTES)
        images = discovery.find_main_image_slide(data, parsed["segments"])
        require(len(images) == 1, f"Expected exactly one embedded main image, found {len(images)}")
        _, image = images[0]
        all_image_ranges, exec_image_ranges = parse_embedded_image_ranges(data, image)

        canonical_refs_seen = set()
        for address, type_row in sorted(ufunctions.items()):
            metadata = type_row.get("source_metadata") or {}
            node = registry_functions.get(address)
            if node is None:
                fail(f"CP32 UFunction not found in registry group: 0x{address:X}")
            require(type_row.get("name") == node.get("name"),
                    f"CP32/registry UFunction name mismatch at 0x{address:X}")
            require(type_row.get("object_class") == node.get("class_type"),
                    f"CP32/registry UFunction object class mismatch at 0x{address:X}")
            require(type_row.get("object_class") in UFUNCTION_CLASSES,
                    f"Unexpected UFunction metaclass at 0x{address:X}: {type_row.get('object_class')!r}")
            require(metadata.get("registry_index") == node.get("index"),
                    f"CP32/registry UFunction index mismatch at 0x{address:X}")
            object_class_counts[type_row.get("object_class")] += 1

            canonical_ref = parse_address(type_row.get("canonical_type_ref"), "UFunction canonical ref")
            canonical = canonical_ref == address
            if canonical:
                require(address in canonical_functions, f"Canonical UFunction index missing at 0x{address:X}")
                canonical_refs_seen.add(address)

            child_chain_ref = parse_address(type_row.get("child_chain_ref"), "UFunction child chain ref", True)
            field_rows = field_refs_by_function.get(address, [])
            if canonical:
                field_metrics = build_function_field_metrics(field_rows)
                canonical_field_metrics[address] = field_metrics
                total_direct_fields += len(field_rows)
                field_class_counts.update(field_metrics["field_class_counts"])
                for ordinal, field_row in enumerate(field_rows):
                    field_meta = field_row.get("source_metadata") or {}
                    candidate = field_candidate(field_row)
                    child_field_rows.append({
                        "record_type": "sdk_ufunction_child_field_candidate",
                        "function_ref": f"0x{address:X}",
                        "field_ref": field_row["address"],
                        "ordinal": ordinal,
                        "field_name": field_meta.get("name"),
                        "field_class": field_meta.get("field_class"),
                        "element_size_candidate": candidate["element_size"],
                        "flags_38_raw_candidate": candidate["raw_candidate_values"].get("+0x38_u64"),
                        "offset_internal_candidate": candidate["offset_internal"],
                        "field_flags_0x28_raw": candidate["field_flags_28_raw"],
                    })
            else:
                canonical_field = canonical_field_metrics.get(canonical_ref)
                if canonical_field is None:
                    canonical_field = build_function_field_metrics(field_refs_by_function.get(canonical_ref, []))
                field_metrics = canonical_field

            raw, rr = cp14.read_exact(space, address, HEADER_WINDOW_BYTES)
            read_status = "OK" if raw is not None else rr.status
            if raw is None:
                read_failures[rr.status] += 1
            else:
                expected_prefix = metadata.get("raw_header_hex")
                require(isinstance(expected_prefix, str) and len(expected_prefix) == 0x60 * 2,
                        f"CP32 raw header prefix missing at 0x{address:X}")
                require(raw[:0x60].hex() == expected_prefix,
                        f"CP32 raw header prefix differs from core at 0x{address:X}")
                prefix_checks["MATCH"] += 1
                next_candidate = struct.unpack_from("<Q", raw, 0x28)[0]
                expected_next = parse_address(metadata.get("raw_qword_0x28_candidate"),
                                               "CP32 UField.Next +0x28 candidate", True)
                require(next_candidate == expected_next,
                        f"CP32 +0x28 candidate differs from core at 0x{address:X}")
                super_pointer = struct.unpack_from("<Q", raw, 0x40)[0]
                expected_super = parse_address(type_row.get("super_struct_ref"),
                                               "CP32 SuperStruct", True)
                require(super_pointer == expected_super,
                        f"CP32 SuperStruct +0x40 differs from core at 0x{address:X}")
                child_pointer = struct.unpack_from("<Q", raw, 0x50)[0]
                require(child_pointer == child_chain_ref,
                        f"CP32 ChildProperties +0x50 differs from core at 0x{address:X}")
                prefix_checks["SUPERSTRUCT_PLUS_0x40"] += 1
                prefix_checks["CHILDPROPERTIES_PLUS_0x50"] += 1

                outer_address = node.get("outer_va") or 0
                next_target = objects.get(next_candidate) if next_candidate else None
                if not next_candidate:
                    outer_next_counts["NULL"] += 1
                elif next_target is None:
                    outer_next_counts["NOT_IN_REGISTRY"] += 1
                elif next_target.get("outer_va") == outer_address:
                    outer_next_counts["SAME_OUTER"] += 1
                else:
                    outer_next_counts["DIFFERENT_OUTER"] += 1

            pointer_classes = {}
            if raw is not None:
                for offset in QWORD_OFFSETS:
                    value = struct.unpack_from("<Q", raw, offset)[0]
                    pointer_classes[offset] = pointer_classification(
                        space, objects, types, fields, value, all_image_ranges, exec_image_ranges
                    )

            row = {
                "address": f"0x{address:X}",
                "name": type_row.get("name"),
                "object_class": type_row.get("object_class"),
                "registry_index": metadata.get("registry_index"),
                "outer_ref": (
                    f"0x{node['outer_va']:X}" if node.get("outer_va") else None
                ),
                "super_struct_ref": type_row.get("super_struct_ref"),
                "canonical_type_ref": type_row.get("canonical_type_ref"),
                "alias_of": type_row.get("alias_of"),
                "canonical": canonical,
                "child_chain_ref": type_row.get("child_chain_ref"),
                "child_chain_role": type_row.get("child_chain_role"),
                "field_metrics": field_metrics,
                "raw": raw,
                "read_status": read_status,
                "pointer_classes": pointer_classes,
                "prefix_checks": "MATCH" if raw is not None else read_status,
                "u_field_next_plus_0x28": {
                    "value": f"0x{struct.unpack_from('<Q', raw, 0x28)[0]:X}" if raw is not None else None,
                    "outer_relation": (
                        "NULL" if raw is not None and struct.unpack_from("<Q", raw, 0x28)[0] == 0
                        else "NOT_IN_REGISTRY" if raw is not None and struct.unpack_from("<Q", raw, 0x28)[0] not in objects
                        else "SAME_OUTER" if raw is not None and objects[struct.unpack_from("<Q", raw, 0x28)[0]].get("outer_va") == node.get("outer_va")
                        else "DIFFERENT_OUTER" if raw is not None
                        else read_status
                    ),
                },
            }
            function_records.append(row)

        require(len(canonical_refs_seen) == len(canonical_functions),
                "Not all canonical UFunction records were visited")
        require(total_direct_fields == EXPECTED_UFUNCTION_CHILD_FIELDS,
                f"UFunction direct ChildProperties field count changed: {total_direct_fields}")
        require(prefix_checks["MATCH"] + sum(read_failures.values()) == EXPECTED_UFUNCTION_TYPES,
                "UFunction header scan accounting mismatch")
        for relation, expected_count in EXPECTED_UFUNCTION_NEXT.items():
            require(outer_next_counts[relation] == expected_count,
                    f"UFunction +0x28 Outer-relation baseline changed for {relation}: "
                    f"{outer_next_counts[relation]} != {expected_count}")

        u32_stats, u16_stats, u8_stats, qword_stats = candidate_header_summaries(function_records)
        numparm_byte_candidates = select_numparm_byte_candidates(function_records, u8_stats)
        numparm_flag_matches = compare_candidate_parameter_count_bits(function_records, numparm_byte_candidates)
        return_offset_matches = compare_return_offset_bits(function_records, u16_stats)
        extent_matches = compare_header_words_to_extents(function_records, u16_stats)

        field_flag_totals = [0] * 64
        fields_with_flag_data = 0
        functions_with_flag_data = 0
        for address, metrics in canonical_field_metrics.items():
            has_data = False
            for bit, count in enumerate(metrics["flag_bit_counts"]):
                field_flag_totals[bit] += count
                has_data = has_data or count > 0
            if metrics["flag_candidate_fields"]:
                fields_with_flag_data += len(metrics["flag_candidate_fields"])
                functions_with_flag_data += int(has_data)

        manifest = {
            "record_type": "sdk_ufunction_header_survey_manifest",
            "schema_version": SCHEMA_VERSION,
            "cp32_sdk_bytes": CP32_BYTES,
            "cp32_sdk_sha256": CP32_SHA256,
            "cp32_catalog_sha256": CP32_CATALOG_SHA256,
            "uobject_registry_bytes": REGISTRY_BYTES,
            "uobject_registry_sha256": REGISTRY_SHA256,
            "core_bytes": CORE_BYTES,
            "ufunction_type_count": len(function_records),
            "canonical_ufunction_count": len(canonical_functions),
            "ufunction_alias_count": len(aliases),
            "ufunction_direct_child_field_count": total_direct_fields,
            "header_window_bytes": HEADER_WINDOW_BYTES,
            "header_scan_start": f"+0x{HEADER_SCAN_START:X}",
            "record_counts": {
                "sdk_ufunction_header_candidate": len(function_records),
                "sdk_ufunction_child_field_candidate": len(child_field_rows),
                "total": len(function_records) + len(child_field_rows) + 1,
            },
            "semantics_policy": "All UFunction offsets, header values, property flag bits and Func pointer slots remain raw candidates until independent population/field/native-use validation.",
            "fproperty_layout_validated": False,
        }

        write_jsonl_gzip(
            output_gzip,
            build_sidecar_rows(function_records, child_field_rows, manifest)
        )
        output_total, output_counts = readback_counts(output_gzip)
        expected_output_counts = {
            "sdk_ufunction_header_survey_manifest": 1,
            "sdk_ufunction_header_candidate": EXPECTED_UFUNCTION_TYPES,
            "sdk_ufunction_child_field_candidate": EXPECTED_UFUNCTION_CHILD_FIELDS,
        }
        require(dict(output_counts) == expected_output_counts,
                f"UFunction JSONL readback counts mismatch: {dict(output_counts)!r}")
        require(output_total == 1 + EXPECTED_UFUNCTION_TYPES + EXPECTED_UFUNCTION_CHILD_FIELDS,
                f"UFunction JSONL total readback mismatch: {output_total}")

        report = [
            "SILVER PALACE SDK UFUNCTION HEADER / PARAMETER CANDIDATE SURVEY — CP39",
            "=====================================================================",
            "Surveyed only CP32's existing UFUNCTION rows. No broad UObject or FField scan was run.",
            f"CP32_INPUT_BYTES={CP32_BYTES}",
            f"CP32_INPUT_SHA256={CP32_SHA256}",
            f"UOBJECT_REGISTRY_BYTES={REGISTRY_BYTES}",
            f"UOBJECT_REGISTRY_SHA256={REGISTRY_SHA256}",
            f"CP32_BASE_COUNTS={dict(cp32_counts)!r}",
            f"UFUNCTION_TYPES={len(function_records)}",
            f"CANONICAL_UFUNCTIONS={len(canonical_functions)}",
            f"UFUNCTION_ALIASES={len(aliases)}",
            f"UFUNCTION_CLASS_COUNTS={dict(sorted(object_class_counts.items()))!r}",
            f"UFUNCTION_DIRECT_CHILD_FIELDS={total_direct_fields}",
            f"UFUNCTION_CHILD_FIELD_CLASS_COUNTS={dict(sorted(field_class_counts.items()))!r}",
            f"UFUNCTION_HEADER_WINDOW_BYTES=0x{HEADER_WINDOW_BYTES:X}",
            f"UFUNCTION_HEADER_READ_FAILURES={dict(read_failures)!r}",
            f"UFUNCTION_PREFIX_MATCHES={prefix_checks['MATCH']}/{EXPECTED_UFUNCTION_TYPES}",
            f"UFUNCTION_SUPERSTRUCT_CHILDPROPERTIES_CHECKS={dict(prefix_checks)!r}",
            f"UFUNCTION_NEXT_PLUS_0x28_OUTER_RELATIONS={dict(outer_next_counts)!r}",
            f"UFUNCTION_NEXT_PLUS_0x28_BASELINE_EXPECTED={EXPECTED_UFUNCTION_NEXT!r}",
            "UFUNCTION_NEXT_PLUS_0x28_BASELINE_RECONCILIATION=PASS",
            "",
            "UFUNCTION +0xE0 RAW U32 CANDIDATE WINDOWS",
        ]

        for offset, stats in sorted(u32_stats.items()):
            report.append(
                f"U32_CANDIDATE offset=+0x{offset:X} valid={stats['valid']} "
                f"nonzero={stats['nonzero']} unique={stats['unique']} "
                f"max={'NONE' if stats['maximum'] is None else hex(stats['maximum'])} le_ffff={stats['le_ffff']} "
                f"le_ffffff={stats['le_ffffff']} top={summarize_counter(stats['counter'], 8)!r}"
            )

        report.extend(["", "UFUNCTION +0xE0 RAW U8 CANDIDATE WINDOWS"])
        for offset, stats in sorted(u8_stats.items()):
            report.append(
                f"U8_CANDIDATE offset=+0x{offset:X} valid={stats['valid']} "
                f"nonzero={stats['nonzero']} unique={stats['unique']} "
                f"max={stats['maximum']} top={summarize_counter(stats['counter'], 6)!r}"
            )

        report.extend(["", "UFUNCTION QWORD / POINTER-TARGET CANDIDATES"])
        for offset, stats in sorted(qword_stats.items()):
            report.append(
                f"QWORD_CANDIDATE offset=+0x{offset:X} statuses={dict(sorted(stats['statuses'].items()))!r} "
                f"unique_nonzero_targets={len(stats['targets'])} "
                f"top_targets={summarize_counter(stats['targets'], 6)!r}"
            )

        report.extend(["", "UFUNCTION U16 VS PROPERTY-EXTENT CANDIDATES"])
        for item in extent_matches[:24]:
            report.append(
                f"U16_EXTENT_MATCH offset=+0x{item['offset']:X} comparable={item['comparable']} "
                f"equal_end={item['equal_end']} greater_or_equal_end={item['greater_or_equal_end']} "
                f"equal_max_offset={item['equal_max_offset']} equal_sum_elements={item['equal_sum_elements']}"
            )

        report.extend(["", "UFUNCTION U8 VS DIRECT CHILD FIELD COUNT CANDIDATES"])
        for item in numparm_byte_candidates:
            report.append(
                f"U8_FIELDCOUNT_CANDIDATE offset=+0x{item['offset']:X} comparable={item['comparable']} "
                f"value_le_child_fields={item['value_le_child_field_count']} "
                f"equal_child_field_count={item['equal_child_field_count']} "
                f"nonzero={item['nonzero']} unique={item['unique']} max={item['maximum']}"
            )

        report.extend(["", "CROSS-CORRELATION: HEADER BYTE VS +0x38 RAW FLAG BIT CANDIDATES"])
        for item in numparm_flag_matches[:32]:
            report.append(
                f"BYTE_FLAG_COUNT_MATCH header_byte=+0x{item['header_byte_offset']:X} "
                f"field_flag_bit_candidate={item['field_flags_38_bit_candidate']} "
                f"matches={item['matches']}/{item['comparable']} rate={item['rate']:.6f}"
            )

        report.extend(["", "CROSS-CORRELATION: U16 HEADER SLOT VS SINGLE-FLAGGED-FIELD OFFSET CANDIDATES"])
        for item in return_offset_matches[:32]:
            report.append(
                f"U16_SINGLE_FIELD_OFFSET_MATCH field_flag_bit_candidate={item['field_flags_38_bit_candidate']} "
                f"header_u16=+0x{item['header_u16_offset']:X} "
                f"matches={item['matches']}/{item['comparable']} rate={item['rate']:.6f} "
                f"functions_with_one={item['functions_with_one_flagged_field']} "
                f"functions_with_multiple={item['functions_with_multiple_flagged_fields']}"
            )

        report.extend(["", "DIRECT UFUNCTION FIELD +0x38 FLAG BIT POPULATIONS"])
        for bit, count in enumerate(field_flag_totals):
            if count:
                report.append(
                    f"FIELD_FLAGS_38_BIT_CANDIDATE bit={bit} field_occurrences={count} "
                    f"canonical_functions_with_bit={sum(1 for metrics in canonical_field_metrics.values() if metrics['flag_bit_counts'][bit])}"
                )

        report.extend(["", "SAMPLE UFUNCTION CHILD FIELD CHAINS"])
        samples = sorted(
            (row for row in function_records if row["canonical"] and row["field_metrics"]["field_count"]),
            key=lambda row: (-row["field_metrics"]["field_count"], row["name"] or ""),
        )[:16]
        for row in samples:
            metrics = row["field_metrics"]
            report.append(
                f"UFUNCTION_FIELD_SAMPLE name={row['name']!r} class={row['object_class']!r} "
                f"address={row['address']} fields={metrics['field_count']} "
                f"max_end_candidate={metrics['parameter_block_end_candidate']} "
                f"max_offset_candidate={metrics['max_offset_candidate']} "
                f"flag_candidates={sum(1 for value in metrics['flag_bit_counts'] if value)}"
            )
            for field in metrics["flag_candidate_fields"][:24]:
                report.append(
                    f"  CHILD_FIELD ref={field['address']} name={field['name']!r} "
                    f"class={field['field_class']!r} flags_38_raw=0x{field['flags_38']:X} "
                    f"offset_44_candidate={field['offset_internal']!r} "
                    f"element_size_30_candidate={field['element_size']!r}"
                )

        report.extend([
            "",
            "OUTPUT",
            f"UFUNCTION_SIDECAR_PATH={output_gzip}",
            f"UFUNCTION_SIDECAR_BYTES={output_gzip.stat().st_size}",
            f"UFUNCTION_SIDECAR_SHA256={sha256_file(output_gzip)}",
            f"UFUNCTION_SIDECAR_GIT_BLOB={git_blob_sha(output_gzip.read_bytes())}",
            f"UFUNCTION_SIDECAR_RECORDS={output_total}",
            "",
            "READ COUNTERS",
            f"CORE_READ_REQUESTS={space.read_requests}",
            f"CORE_READ_SUCCESSES={space.read_successes}",
            f"CORE_READ_FAILURES={space.read_failures}",
            f"CORE_BYTES_RETURNED={space.bytes_returned}",
            "",
            "SAFETY / SEMANTIC LIMITS",
            "CORE_SOURCE=existing ~/sp.multikey.core",
            "CORE_ACCESS=read-only mmap",
            "CORE_MODIFIED=NO",
            "NEW_CORE_CAPTURE=NO",
            "PROCESS_ATTACHED=NO",
            "LIVE_MEMORY_READ=NO",
            "GAME_MEMORY_WRITTEN=NO",
            "IDA_READ=NO",
            "IDA_CHANGED=NO",
            "CP32_SOURCE_MODIFIED=NO",
            "UFunctionMemberNamesPromoted=NO",
            "CPFBitNamesPromoted=NO",
            "FunctionFlagsValidated=NO",
            "ParmsSizeValidated=NO",
            "NumParmsValidated=NO",
            "ReturnValueOffsetValidated=NO",
            "NativeFuncClassificationValidated=NO",
            "FPropertyLayoutValidated=NO",
            f"PROBE_STATUS={'COMPLETE' if not read_failures else 'PARTIAL'}",
        ])
    finally:
        data.close()
        os.close(fd)

    report_path.write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    print(f"REPORT_PATH={report_path}")
    print(f"REPORT_BYTES={report_path.stat().st_size}")
    print(f"REPORT_SHA256={sha256_file(report_path)}")
    print("PROBE_EXIT_STATUS=0")


def self_test():
    require(parse_address("0x10", "test") == 16, "Address parser failed")
    require(parse_address("0x0", "test", True) == 0, "Null address parser failed")
    require(parse_candidate_int("0x80") == 128, "Hex candidate parser failed")
    require(parse_candidate_int(-1) == -1, "Signed candidate parser failed")
    require(parse_candidate_int("invalid") is None, "Invalid candidate parser failed")

    raw = bytearray(HEADER_WINDOW_BYTES)
    struct.pack_into("<I", raw, 0x60, 0x1234)
    struct.pack_into("<H", raw, 0x64, 0x55)
    struct.pack_into("<Q", raw, 0x68, 0x100001234)
    require(struct.unpack_from("<I", raw, 0x60)[0] == 0x1234, "U32 window test failed")
    require(struct.unpack_from("<H", raw, 0x64)[0] == 0x55, "U16 window test failed")
    require(struct.unpack_from("<Q", raw, 0x68)[0] == 0x100001234, "Qword window test failed")

    sample_fields = [
        {
            "address": "0x100",
            "source_metadata": {
                "name": "A",
                "field_class": "IntProperty",
                "candidate_scalar_values": {
                    "+0x30_u32": 4,
                    "+0x38_u64": "0x180",
                    "+0x44_i32": 0,
                },
            },
        },
        {
            "address": "0x110",
            "source_metadata": {
                "name": "B",
                "field_class": "BoolProperty",
                "candidate_scalar_values": {
                    "+0x30_u32": 1,
                    "+0x38_u64": "0x480",
                    "+0x44_i32": 4,
                },
            },
        },
    ]
    metrics = build_function_field_metrics(sample_fields)
    require(metrics["field_count"] == 2, "Field metrics count test failed")
    require(metrics["parameter_block_end_candidate"] == 5, "Field extent test failed")
    require(metrics["flag_bit_counts"][7] == 2, "Flag bit count test failed")
    require(metrics["flag_bit_counts"][10] == 1, "Return-like flag bit count test failed")

    pointer_rows = [
        {"raw": bytes(raw), "pointer_classes": {}},
        {"raw": bytes(raw), "pointer_classes": {}},
    ]
    stats = candidate_header_summaries(pointer_rows)
    require(stats[0][0x60]["counter"][0x1234] == 2, "U32 summary test failed")
    require(stats[1][0x64]["counter"][0x55] == 2, "U16 summary test failed")
    require(stats[2][0x60]["counter"][raw[0x60]] == 2, "U8 summary test failed")
    require(stats[3][0x68]["statuses"]["None"] == 2, "Qword pointer summary test failed")

    require(in_ranges(0x105, [(0x100, 0x110, "test", 0, 0)]) == "test",
            "Image range membership test failed")
    require(in_ranges(0x200, [(0x100, 0x110, "test", 0, 0)]) is None,
            "Image range exclusion test failed")

    print("CP39_SELF_TEST=PASS")
    print("CP39_SELF_TEST_CASES=17")
    print("CP39_SELF_TEST_NEGATIVE_CASES=1")


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        self_test()
        return
    parser = argparse.ArgumentParser(description="Survey raw UFunction metadata and child parameter-field candidates")
    sub = parser.add_subparsers(dest="command", required=True)
    build_parser = sub.add_parser("build")
    build_parser.add_argument("--output-gzip", default=str(OUTPUT_GZ))
    build_parser.add_argument("--report", default=str(OUTPUT_REPORT))
    args = parser.parse_args()
    if args.command == "build":
        build(args)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"CP39_ERROR={type(error).__name__}: {error}", file=sys.stderr)
        raise
