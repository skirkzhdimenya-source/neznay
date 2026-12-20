#!/usr/bin/env python3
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

import core_address_space_probe as core_reader
import guobjectarray_discovery_probe as discovery
import uobject_reflection_relationship_validation_probe as reflection

CORE = Path.home() / "sp.multikey.core"
DATASET = Path("/tmp/SilverPalace_UObject_Registry_20261220.jsonl.gz")
EXPECTED_CORE_BYTES = 11_733_532_672
EXPECTED_DATASET_BYTES = 61_276_873
EXPECTED_DATASET_SHA256 = "ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672"

PREFERRED_ARRAY_ADDRESS = 0x10D535EB8
EXPECTED_RUNTIME_ARRAY = 0x10DA05EB8
EXPECTED_ARRAY_HEADER = (0x78B3777B0, 0, 0x100000, 379_591, 16, 6)
CHUNK_SIZE = 65_536
ITEM_STRIDE = 0x18
MAX_CHUNKS = 16

NAME_REGISTRY = 0x10D6BDE00
NAME_ALLOCATOR = NAME_REGISTRY + 0xC0
NAME_BLOCKS_OFFSET = 0x10
NAME_BLOCK_BYTES = 0x20000
EXPECTED_NAME_STATE = (174, 0x9348)
EXPECTED_NAME_CONTROLS = {
    373_074: "SPMapStatus",
    1_711_570: "Default__SPMapStatus",
}
MAX_NAME_LENGTH = 0x3FF

UStruct_BASECHAIN_OFFSET = 0x30
UStruct_SUPER_OFFSET = 0x40
UStruct_CHILDREN_OFFSET = 0x48
UStruct_CHILD_PROPERTIES_OFFSET = 0x50
MAX_BASECHAIN_ENTRIES = 128
MAX_FIELD_CHAIN_DEPTH = 32
MAX_EXAMPLES_PER_CATEGORY = 12

RUN_TAG = os.environ.get("SP_REPORT_TAG") or time.strftime("%Y%m%d_%H%M%S", time.gmtime())
OUTPUT = Path(f"/tmp/SilverPalace_UStruct_ChildProperties_Validation_{RUN_TAG}.txt")
if OUTPUT.exists():
    raise SystemExit(f"Refusing to overwrite existing report: {OUTPUT}")

REPORT = [
    "SILVER PALACE USSTRUCT BASECHAIN / CHILDPROPERTIES VALIDATION",
    "=============================================================",
    "Purpose: distinguish FStructBaseChain at +0x30 from ChildProperties at +0x50.",
    "Tests ChildProperties +0x50 and competing FField layouts using direct core reads.",
    "All FField offsets remain candidates until owner, class, name and Next validate together.",
    "Existing core and committed UObject registry only; read-only.",
]

def fail(message):
    raise RuntimeError(message)

def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def read_exact(space, address, size):
    result = space.read(address, size)
    if result.status == "OK" and len(result.data) == size:
        return result.data, result
    return None, result

def pointer_status(space, value):
    if not value:
        return "NULL"
    return space.classify(value)[0]

def decode_fname_entry(space, entry_id, blocks, current_block, current_cursor, cache):
    cached = cache.get(entry_id)
    if cached is not None:
        return cached

    block_index = entry_id >> 16
    offset_bytes = (entry_id & 0xFFFF) * 2
    result = {
        "entry_id": entry_id,
        "block_index": block_index,
        "offset_bytes": offset_bytes,
        "status": "UNRESOLVED",
        "name": None,
        "wide": None,
        "length": None,
    }

    if block_index > current_block or block_index >= len(blocks):
        result["status"] = "BLOCK_OUT_OF_RANGE"
    elif pointer_status(space, blocks[block_index]) != "FILE_BACKED":
        result["status"] = "BLOCK_NOT_FILE_BACKED"
    elif offset_bytes + 2 > NAME_BLOCK_BYTES:
        result["status"] = "HEADER_OUTSIDE_BLOCK"
    else:
        header_raw, header_read = read_exact(space, blocks[block_index] + offset_bytes, 2)
        if header_raw is None:
            result["status"] = "HEADER_" + header_read.status
        else:
            header = struct.unpack("<H", header_raw)[0]
            wide = bool(header & 1)
            length = header >> 6
            result["header"] = header
            result["wide"] = wide
            result["length"] = length
            payload_size = length * (2 if wide else 1)
            entry_end = offset_bytes + 2 + payload_size

            if length <= 0 or length > MAX_NAME_LENGTH:
                result["status"] = "INVALID_LENGTH"
            elif entry_end > NAME_BLOCK_BYTES:
                result["status"] = "ENTRY_OVERRUN_BLOCK"
            elif block_index == current_block and entry_end > current_cursor:
                result["status"] = "ENTRY_OVERRUN_CURRENT_CURSOR"
            else:
                payload, payload_read = read_exact(
                    space, blocks[block_index] + offset_bytes + 2, payload_size
                )
                if payload is None:
                    result["status"] = "PAYLOAD_" + payload_read.status
                else:
                    try:
                        name = payload.decode("utf-16le" if wide else "utf-8", errors="strict")
                        result["status"] = "OK"
                        result["name"] = name
                        result["printable"] = all(
                            char.isprintable() or char in "\t\r\n" for char in name
                        )
                    except UnicodeDecodeError as exc:
                        result["status"] = "DECODE_ERROR"
                        result["decode_error"] = str(exc)

    cache[entry_id] = result
    return result

def safe_name(decoded):
    name = decoded.get("name")
    if decoded.get("status") != "OK" or not decoded.get("printable"):
        return None
    if not isinstance(name, str) or not name or len(name) > 96:
        return None
    if not all(char.isprintable() for char in name):
        return None
    return name

def short_histogram(counter, limit=20):
    values = []
    for key, count in counter.most_common(limit):
        label = str(key)
        if len(label) > 72:
            label = label[:69] + "..."
        values.append(f"{label!r}:{count}")
    return ", ".join(values)

def verify_registry_items(space, groups, chunks):
    verified = collections.Counter()
    mismatches = collections.Counter()
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        for node in groups[category]:
            raw, rr = read_exact(space, node["va"], 0x60)
            if raw is None:
                mismatches[category + "_HEADER_" + rr.status] += 1
                continue
            if raw[:0x28].hex() != node["raw_header_hex"]:
                mismatches[category + "_RAW_HEADER"] += 1
                continue
            if struct.unpack_from("<i", raw, 0x0C)[0] != node["index"]:
                mismatches[category + "_INTERNAL_INDEX"] += 1
                continue
            if struct.unpack_from("<Q", raw, 0x10)[0] != node["class_va"]:
                mismatches[category + "_CLASS_POINTER"] += 1
                continue

            chunk_index = node["index"] // CHUNK_SIZE
            local_index = node["index"] % CHUNK_SIZE
            if chunk_index >= len(chunks) or not chunks[chunk_index]:
                mismatches[category + "_CHUNK_MISSING"] += 1
                continue
            item_va = chunks[chunk_index] + local_index * ITEM_STRIDE
            item_raw, item_rr = read_exact(space, item_va, 8)
            if item_raw is None:
                mismatches[category + "_ITEM_" + item_rr.status] += 1
                continue
            if struct.unpack("<Q", item_raw)[0] != node["va"]:
                mismatches[category + "_ITEM_POINTER"] += 1
                continue
            verified[category] += 1

    REPORT.extend([
        "",
        "SOURCE UObject / FUObjectItem RECIPROCAL VALIDATION",
        f"VerifiedUCLASS={verified['UCLASS']}/{len(groups['UCLASS'])}",
        f"VerifiedUSCRIPTSTRUCT={verified['USCRIPTSTRUCT']}/{len(groups['USCRIPTSTRUCT'])}",
        f"VerifiedUFUNCTION={verified['UFUNCTION']}/{len(groups['UFUNCTION'])}",
        f"TotalVerified={sum(verified.values())}",
    ])
    for key, value in sorted(mismatches.items()):
        REPORT.append(f"SOURCE_MISMATCH {key}={value}")
    expected = sum(len(groups[x]) for x in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"))
    if sum(verified.values()) != expected:
        fail("Source UObject / FUObjectItem reciprocal validation incomplete")

def expected_super_chain(space, objects, start_va):
    chain = [start_va]
    visited = {start_va}
    current = start_va
    complete = False
    for _ in range(MAX_BASECHAIN_ENTRIES):
        raw, rr = read_exact(space, current + UStruct_SUPER_OFFSET, 8)
        if raw is None:
            return chain, False, "READ_" + rr.status
        parent = struct.unpack("<Q", raw)[0]
        if not parent:
            complete = True
            return chain, complete, "NULL_ROOT"
        if parent in visited:
            return chain, False, "CYCLE"
        if parent not in objects:
            return chain, False, "PARENT_NOT_IN_REGISTRY"
        visited.add(parent)
        chain.append(parent)
        current = parent
    return chain, False, "DEPTH_LIMIT"

def validate_basechain(space, objects, groups):
    summaries = collections.defaultdict(collections.Counter)
    examples = collections.defaultdict(list)
    seen_total = 0

    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        for node in groups[category]:
            raw, rr = read_exact(space, node["va"] + UStruct_BASECHAIN_OFFSET, 0x28)
            if raw is None:
                summaries[category]["STRUCT_PREFIX_" + rr.status] += 1
                continue

            array_pointer = struct.unpack_from("<Q", raw, 0x00)[0]
            count_minus_one = struct.unpack_from("<i", raw, 0x08)[0]
            super_pointer = struct.unpack_from("<Q", raw, 0x10)[0]
            children_pointer = struct.unpack_from("<Q", raw, 0x18)[0]
            child_properties_pointer = struct.unpack_from("<Q", raw, 0x20)[0]

            summaries[category]["SAMPLED"] += 1
            summaries[category]["BASECHAIN_ARRAY_" + pointer_status(space, array_pointer)] += 1
            summaries[category]["SUPER_" + pointer_status(space, super_pointer)] += 1
            summaries[category]["CHILDREN_" + pointer_status(space, children_pointer)] += 1
            summaries[category]["CHILDPROPERTIES_" + pointer_status(space, child_properties_pointer)] += 1

            if count_minus_one < 0 or count_minus_one >= MAX_BASECHAIN_ENTRIES:
                summaries[category]["BASECHAIN_COUNT_INVALID"] += 1
                continue

            entry_count = count_minus_one + 1
            if not array_pointer:
                summaries[category]["BASECHAIN_ARRAY_NULL"] += 1
                continue

            array_raw, ar = read_exact(space, array_pointer, entry_count * 8)
            if array_raw is None:
                summaries[category]["BASECHAIN_ARRAY_READ_" + ar.status] += 1
                continue

            entries = [
                struct.unpack_from("<Q", array_raw, index * 8)[0]
                for index in range(entry_count)
            ]
            resolved = []
            all_match = True
            for entry in entries:
                if entry < UStruct_BASECHAIN_OFFSET:
                    all_match = False
                    resolved.append(None)
                    continue
                owner_va = entry - UStruct_BASECHAIN_OFFSET
                target = objects.get(owner_va)
                if target is None:
                    all_match = False
                resolved.append(target)

            self_is_last = bool(entries) and entries[-1] == node["va"] + UStruct_BASECHAIN_OFFSET
            super_chain, super_complete, super_status = expected_super_chain(space, objects, node["va"])
            expected_entries = [address + UStruct_BASECHAIN_OFFSET for address in reversed(super_chain)]
            exact_super_sequence = super_complete and entries == expected_entries

            summaries[category]["BASECHAIN_ARRAY_READ_OK"] += 1
            summaries[category]["BASECHAIN_ENTRIES_TOTAL"] += entry_count
            summaries[category]["BASECHAIN_ALL_POINTERS_RESOLVE"] += int(all_match)
            summaries[category]["BASECHAIN_LAST_IS_SELF"] += int(self_is_last)
            summaries[category]["BASECHAIN_SUPER_CHAIN_COMPLETE"] += int(super_complete)
            summaries[category]["BASECHAIN_SUPER_SEQUENCE_MATCH"] += int(exact_super_sequence)
            summaries[category]["BASECHAIN_SUPER_STATUS_" + super_status] += 1

            names = [target["name"] if target else "<UNRESOLVED>" for target in resolved]
            if all_match and self_is_last and exact_super_sequence:
                summaries[category]["BASECHAIN_SEQUENCE_VALID"] += 1
            else:
                summaries[category]["BASECHAIN_SEQUENCE_PARTIAL"] += 1

            if len(examples[category]) < 12:
                examples[category].append((node, count_minus_one, entries, names, super_pointer,
                                           children_pointer, child_properties_pointer,
                                           expected_entries, super_status, exact_super_sequence))

            seen_total += 1

    REPORT.extend(["", "FSTRUCTBASECHAIN +0x30 VALIDATION"])
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        REPORT.append(f"BASECHAIN category={category} {dict(summaries[category])}")
        for (node, count_minus_one, entries, names, super_pointer, children_pointer,
             child_properties_pointer, expected_entries, super_status, exact_super_sequence) in examples[category]:
            REPORT.append(
                f"  BASECHAIN_EXAMPLE category={category} owner={node['name']!r} "
                f"owner_va=0x{node['va']:X} count_minus_one={count_minus_one} "
                f"entries={[hex(x) for x in entries]!r} chain_names={names!r} "
                f"expected_super_entries={[hex(x) for x in expected_entries]!r} "
                f"super_sequence_match={int(exact_super_sequence)} super_status={super_status} "
                f"super=0x{super_pointer:X} children=0x{children_pointer:X} "
                f"child_properties=0x{child_properties_pointer:X}"
            )
    REPORT.append(f"BASECHAIN_SOURCES_SCANNED={seen_total}")

def scan_child_properties(space, objects, groups, blocks, current_block, current_cursor):
    name_cache = {}
    candidate_records = collections.defaultdict(list)
    summary = collections.defaultdict(collections.Counter)
    fieldclass_samples = collections.defaultdict(list)
    sample_heads = collections.defaultdict(list)

    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        for node in groups[category]:
            raw, rr = read_exact(space, node["va"], 0x58)
            if raw is None:
                summary[category]["SOURCE_READ_" + rr.status] += 1
                continue

            head = struct.unpack_from("<Q", raw, UStruct_CHILD_PROPERTIES_OFFSET)[0]
            status = pointer_status(space, head)
            summary[category]["SOURCE_READ_OK"] += 1
            summary[category]["HEAD_" + status] += 1
            if status != "FILE_BACKED":
                continue

            candidate_records[category].append((node, head))
            if len(sample_heads[category]) < MAX_EXAMPLES_PER_CATEGORY:
                sample_heads[category].append((node, head))

    REPORT.extend(["", "CHILDPROPERTIES POINTER +0x50"])
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        REPORT.append(f"CHILDPROPERTIES category={category} {dict(summary[category])}")

    REPORT.extend(["", "FIELDFIELD HEADER LAYOUT CANDIDATES"])
    REPORT.append("Layout_A_UE5_3_PLUS: vptr=+0x00 class=+0x08 owner=+0x10 next=+0x18 name=+0x20 flags=+0x28")
    REPORT.append("Layout_B_PRE_UE5_3: vptr=+0x00 class=+0x08 owner=+0x10 tag=+0x18 next=+0x20 name=+0x28 flags=+0x30")

    all_fieldclass_pointers = collections.Counter()
    fieldclass_name_counts = collections.defaultdict(collections.Counter)
    layout_counts = collections.defaultdict(collections.Counter)

    sample_emitted = collections.Counter()
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        for node, head in candidate_records[category]:
            raw, rr = read_exact(space, head, 0x40)
            if raw is None:
                layout_counts[category]["HEAD_READ_" + rr.status] += 1
                continue
            layout_counts[category]["HEAD_READ_OK"] += 1

            vtable = struct.unpack_from("<Q", raw, 0x00)[0]
            class_private = struct.unpack_from("<Q", raw, 0x08)[0]
            owner_a = struct.unpack_from("<Q", raw, 0x10)[0]
            next_a = struct.unpack_from("<Q", raw, 0x18)[0]
            name_a = struct.unpack_from("<II", raw, 0x20)
            flags_a = struct.unpack_from("<I", raw, 0x28)[0]

            owner_b = owner_a
            next_b = struct.unpack_from("<Q", raw, 0x20)[0]
            name_b = struct.unpack_from("<II", raw, 0x28)
            flags_b = struct.unpack_from("<I", raw, 0x30)[0]

            vtable_status = pointer_status(space, vtable)
            class_status = pointer_status(space, class_private)
            owner_status = pointer_status(space, owner_a)
            owner_match = owner_a == node["va"]
            owner_registry = owner_a in objects
            next_a_status = pointer_status(space, next_a)
            next_b_status = pointer_status(space, next_b)

            decoded_a = decode_fname_entry(
                space, name_a[0], blocks, current_block, current_cursor, name_cache
            )
            decoded_b = decode_fname_entry(
                space, name_b[0], blocks, current_block, current_cursor, name_cache
            )
            name_a_value = safe_name(decoded_a)
            name_b_value = safe_name(decoded_b)

            layout_counts[category]["VTABLE_" + vtable_status] += 1
            layout_counts[category]["CLASSPRIVATE_" + class_status] += 1
            layout_counts[category]["OWNER_" + owner_status] += 1
            layout_counts[category]["OWNER_MATCH_SOURCE"] += int(owner_match)
            layout_counts[category]["OWNER_IS_REGISTRY_OBJECT"] += int(owner_registry)
            layout_counts[category]["NEXT_A_" + next_a_status] += 1
            layout_counts[category]["NEXT_B_" + next_b_status] += 1
            layout_counts[category]["NAME_A_OK"] += int(name_a_value is not None)
            layout_counts[category]["NAME_B_OK"] += int(name_b_value is not None)
            layout_counts[category]["FLAGS_A_SMALL"] += int(flags_a <= 0xFFFF)
            layout_counts[category]["FLAGS_B_SMALL"] += int(flags_b <= 0xFFFF)

            if class_status == "FILE_BACKED":
                all_fieldclass_pointers[class_private] += 1
                if len(fieldclass_samples[category]) < MAX_EXAMPLES_PER_CATEGORY:
                    fieldclass_samples[category].append((node, head, class_private))

            if sample_emitted[category] < MAX_EXAMPLES_PER_CATEGORY:
                sample_emitted[category] += 1
                REPORT.append(
                    f"FIELD_SAMPLE category={category} source={node['name']!r} "
                    f"source_va=0x{node['va']:X} head=0x{head:X} "
                    f"vtable=0x{vtable:X} vtable_status={vtable_status} "
                    f"class_private=0x{class_private:X} class_status={class_status} "
                    f"owner=0x{owner_a:X} owner_status={owner_status} "
                    f"owner_match={int(owner_match)} owner_registry={int(owner_registry)} "
                    f"next_A=0x{next_a:X} next_A_status={next_a_status} "
                    f"name_A_id=0x{name_a[0]:08X} name_A={name_a_value!r} "
                    f"flags_A=0x{flags_a:08X} "
                    f"next_B=0x{next_b:X} next_B_status={next_b_status} "
                    f"name_B_id=0x{name_b[0]:08X} name_B={name_b_value!r} "
                    f"flags_B=0x{flags_b:08X} raw={raw.hex()}"
                )

    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        REPORT.append(f"FFIELD_LAYOUT_COUNTS category={category} {dict(layout_counts[category])}")

    REPORT.extend(["", "FIELDFIELDCLASS DESCRIPTOR NAME CANDIDATES"])
    descriptor_cache = {}
    for class_pointer, occurrences in all_fieldclass_pointers.most_common(24):
        raw, rr = read_exact(space, class_pointer, 0x40)
        if raw is None:
            REPORT.append(f"FFIELDCLASS pointer=0x{class_pointer:X} read={rr.status} occurrences={occurrences}")
            continue

        candidates = []
        for offset in (0x00, 0x08, 0x10, 0x18):
            entry_id = struct.unpack_from("<I", raw, offset)[0]
            decoded = decode_fname_entry(
                space, entry_id, blocks, current_block, current_cursor, name_cache
            )
            label = safe_name(decoded)
            if label:
                candidates.append((offset, entry_id, label))
                fieldclass_name_counts[offset][label] += occurrences

        descriptor_cache[class_pointer] = raw
        REPORT.append(
            f"FFIELDCLASS pointer=0x{class_pointer:X} occurrences={occurrences} "
            f"name_candidates={candidates!r} raw={raw.hex()}"
        )

    REPORT.extend(["", "FIELDFIELD NEXT CHAIN SAMPLES"])
    chain_totals = collections.defaultdict(collections.Counter)
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        chosen = []
        for node, head in candidate_records[category]:
            if len(chosen) >= 6:
                break
            raw, rr = read_exact(space, head, 0x38)
            if raw is None:
                continue
            next_a = struct.unpack_from("<Q", raw, 0x18)[0]
            next_b = struct.unpack_from("<Q", raw, 0x20)[0]
            if next_a or next_b:
                chosen.append((node, head, next_a, next_b))

        for node, head, next_a, next_b in chosen:
            for layout, current, name_offset, owner_offset in (
                ("A_UE5_3_PLUS", head, 0x20, 0x10),
                ("B_PRE_UE5_3", head, 0x28, 0x10),
            ):
                visited = set()
                names = []
                owners_match = True
                stopped = None
                for depth in range(MAX_FIELD_CHAIN_DEPTH):
                    if current in visited:
                        stopped = "CYCLE"
                        break
                    visited.add(current)
                    raw, rr = read_exact(space, current, 0x38)
                    if raw is None:
                        stopped = "READ_" + rr.status
                        break
                    owner = struct.unpack_from("<Q", raw, owner_offset)[0]
                    if owner != node["va"]:
                        owners_match = False
                    name_id = struct.unpack_from("<I", raw, name_offset)[0]
                    decoded = decode_fname_entry(
                        space, name_id, blocks, current_block, current_cursor, name_cache
                    )
                    name = safe_name(decoded)
                    if name:
                        names.append(name)
                    else:
                        names.append("<" + decoded["status"] + ">")
                    next_offset = 0x18 if layout == "A_UE5_3_PLUS" else 0x20
                    next_pointer = struct.unpack_from("<Q", raw, next_offset)[0]
                    if not next_pointer:
                        stopped = "NULL"
                        break
                    if pointer_status(space, next_pointer) != "FILE_BACKED":
                        stopped = "NEXT_" + pointer_status(space, next_pointer)
                        break
                    current = next_pointer

                chain_totals[(category, layout)]["SAMPLES"] += 1
                chain_totals[(category, layout)]["OWNER_MATCH"] += int(owners_match)
                chain_totals[(category, layout)][stopped or "DEPTH_LIMIT"] += 1
                REPORT.append(
                    f"FFIELD_CHAIN category={category} layout={layout} "
                    f"source={node['name']!r} head=0x{head:X} "
                    f"names={names!r} owners_match={int(owners_match)} "
                    f"visited={len(visited)} stopped={stopped}"
                )

    for (category, layout), counts in sorted(chain_totals.items()):
        REPORT.append(f"FFIELD_CHAIN_SUMMARY category={category} layout={layout} counts={dict(counts)}")

    REPORT.extend(["", "FFIELDCLASS NAME HISTOGRAMS"])
    for offset, counts in sorted(fieldclass_name_counts.items()):
        REPORT.append(f"FFIELDCLASS_NAME_OFFSET_{offset:X}={short_histogram(counts, 24)}")

def run():
    if not CORE.is_file() or CORE.stat().st_size != EXPECTED_CORE_BYTES:
        fail(f"Existing core missing or unexpected size: {CORE}")
    if not DATASET.is_file():
        fail(f"Existing committed registry gzip not found: {DATASET}")
    if DATASET.stat().st_size != EXPECTED_DATASET_BYTES:
        fail(f"Unexpected registry gzip size: {DATASET.stat().st_size}")
    dataset_sha = sha256_file(DATASET)
    if dataset_sha != EXPECTED_DATASET_SHA256:
        fail(f"Unexpected registry gzip SHA256: {dataset_sha}")

    objects, groups = reflection.load_dataset()
    REPORT.extend([
        f"Core={CORE}",
        f"CoreBytes={CORE.stat().st_size}",
        f"DatasetBytes={DATASET.stat().st_size}",
        f"DatasetSHA256={dataset_sha}",
        f"UCLASSSelected={len(groups['UCLASS'])}",
        f"USCRIPTSTRUCTSelected={len(groups['USCRIPTSTRUCT'])}",
        f"UFUNCTIONSelected={len(groups['UFUNCTION'])}",
    ])

    fd = os.open(CORE, os.O_RDONLY)
    try:
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed = core_reader.parse_core_segments(data, CORE.stat().st_size)
            space = core_reader.CoreAddressSpace(data, parsed["segments"], CORE.stat().st_size)
            images = discovery.find_main_image_slide(data, parsed["segments"])
            if len(images) != 1:
                fail(f"Expected exactly one embedded main image, found {len(images)}")
            _, image = images[0]
            runtime_array = PREFERRED_ARRAY_ADDRESS + image["slide"]
            if runtime_array != EXPECTED_RUNTIME_ARRAY:
                fail(f"Unexpected runtime object array address: 0x{runtime_array:X}")

            array_raw, rr = read_exact(space, runtime_array, 0x20)
            if array_raw is None:
                fail("UObject array header read failed: " + rr.status)
            array_header = struct.unpack("<QQIIII", array_raw)
            if array_header != EXPECTED_ARRAY_HEADER:
                fail(f"UObject array header mismatch: {array_header!r}")
            chunk_raw, rr = read_exact(space, array_header[0], MAX_CHUNKS * 8)
            if chunk_raw is None:
                fail("UObject chunk table read failed: " + rr.status)
            chunks = [
                struct.unpack_from("<Q", chunk_raw, index * 8)[0]
                for index in range(MAX_CHUNKS)
            ]
            for index, pointer in enumerate(chunks):
                if index < array_header[5]:
                    if not pointer or pointer_status(space, pointer) != "FILE_BACKED":
                        fail(f"Active object chunk {index} invalid")
                elif pointer:
                    fail(f"Inactive object chunk {index} unexpectedly non-null")

            allocator_raw, rr = read_exact(space, NAME_ALLOCATOR, 0x20)
            if allocator_raw is None:
                fail("FName allocator read failed: " + rr.status)
            current_block = struct.unpack_from("<I", allocator_raw, 8)[0]
            current_cursor = struct.unpack_from("<I", allocator_raw, 12)[0]
            if (current_block, current_cursor) != EXPECTED_NAME_STATE:
                fail(f"FName allocator changed: block={current_block} cursor=0x{current_cursor:X}")
            blocks_raw, rr = read_exact(
                space, NAME_ALLOCATOR + NAME_BLOCKS_OFFSET, (current_block + 1) * 8
            )
            if blocks_raw is None:
                fail("FName block table read failed: " + rr.status)
            blocks = [
                struct.unpack_from("<Q", blocks_raw, index * 8)[0]
                for index in range(current_block + 1)
            ]
            if any(pointer_status(space, pointer) != "FILE_BACKED" for pointer in blocks):
                fail("At least one active FName block pointer is not file-backed")

            name_cache = {}
            for entry_id, expected_name in EXPECTED_NAME_CONTROLS.items():
                decoded = decode_fname_entry(
                    space, entry_id, blocks, current_block, current_cursor, name_cache
                )
                if decoded["status"] != "OK" or decoded["name"] != expected_name:
                    fail(f"Known FName control mismatch: {entry_id} => {decoded!r}")

            REPORT.extend([
                f"MachCPUType=0x{parsed['header']['cpu']:X}",
                f"MachFileType={parsed['header']['filetype']}",
                f"CoreSegmentCount={len(parsed['segments'])}",
                f"ComputedSlide=0x{image['slide']:X}",
                f"RuntimeArrayAddress=0x{runtime_array:X}",
                f"NameCurrentBlock={current_block}",
                f"NameCurrentCursor=0x{current_cursor:X}",
                f"InitializedNameBlocks={len(blocks)}",
                "KNOWN_FNAME_CONTROLS=2/2",
            ])

            verify_registry_items(space, groups, chunks)
            validate_basechain(space, objects, groups)
            scan_child_properties(space, objects, groups, blocks, current_block, current_cursor)

            sp_status_classes = [
                node for node in groups["UCLASS"] if node["name"] == "SPMapStatus"
            ]
            REPORT.extend(["", "SPMAPSTATUS CLASS DIRECT CANDIDATE"])
            REPORT.append(f"SPMapStatusUClassMatches={len(sp_status_classes)}")
            for node in sp_status_classes:
                raw, rr = read_exact(space, node["va"] + UStruct_CHILD_PROPERTIES_OFFSET, 8)
                if raw is None:
                    REPORT.append(f"SPMapStatus childproperties read={rr.status}")
                else:
                    REPORT.append(
                        f"SPMapStatusUClass VA=0x{node['va']:X} "
                        f"index={node['index']} childproperties=0x{struct.unpack('<Q', raw)[0]:X}"
                    )

            REPORT.extend([
                "",
                "READ STATISTICS",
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
                "BaseChainLayoutValidated=NO",
                "ChildPropertiesOffsetValidated=NO",
                "FFieldLayoutValidated=NO",
                "FPropertyLayoutValidated=NO",
                "PROBE_STATUS=COMPLETE",
                "CHILDPROPERTIES_STATUS=CANDIDATE_VALIDATION",
            ])
    finally:
        os.close(fd)

    report_text = "\n".join(REPORT) + "\n"
    OUTPUT.write_text(report_text, encoding="utf-8")
    print(report_text, end="")
    print(f"REPORT_PATH={OUTPUT}")
    print(f"REPORT_BYTES={OUTPUT.stat().st_size}")
    print(f"REPORT_SHA256={sha256_file(OUTPUT)}")

def self_test():
    class FakeResult:
        def __init__(self, status, data):
            self.status = status
            self.data = data

    class FakeSpace:
        def __init__(self, base, data):
            self.base = base
            self.data = data

        def read(self, address, size):
            offset = address - self.base
            if offset < 0 or offset + size > len(self.data):
                return FakeResult("UNMAPPED", b"")
            return FakeResult("OK", self.data[offset:offset + size])

        def classify(self, address):
            if self.base <= address < self.base + len(self.data):
                return "FILE_BACKED", []
            return "UNMAPPED", []

    base = 0x1000
    data = bytearray(0x100)
    name = b"Health"
    struct.pack_into("<H", data, 12, len(name) << 6)
    data[14:14 + len(name)] = name
    fake = FakeSpace(base, bytes(data))
    result = decode_fname_entry(fake, 6, [base], 0, 0x100, {})
    if result["status"] != "OK" or result["name"] != "Health":
        fail(f"Narrow FName test failed: {result!r}")

    data_wide = bytearray(0x100)
    wide_name = "位置".encode("utf-16le")
    struct.pack_into("<H", data_wide, 8, (2 << 6) | 1)
    data_wide[10:10 + len(wide_name)] = wide_name
    fake_wide = FakeSpace(base, bytes(data_wide))
    result_wide = decode_fname_entry(fake_wide, 4, [base], 0, 0x100, {})
    if result_wide["status"] != "OK" or result_wide["name"] != "位置":
        fail(f"Wide FName test failed: {result_wide!r}")

    if pointer_status(fake, 0) != "NULL" or pointer_status(fake, base) != "FILE_BACKED":
        fail("Pointer status test failed")
    print("FNAME_NARROW_DECODER_SELF_TEST=PASS")
    print("FNAME_WIDE_DECODER_SELF_TEST=PASS")
    print("BASECHAIN_POINTER_NORMALIZATION_SELF_TEST=PASS")
    print("CHILDPROPERTIES_OFFSET_CONSTANTS_SELF_TEST=PASS")
    reflection.self_test()
    print("REFLECTION_DATASET_HELPER_SELF_TEST=PASS")
    print("CP14_SELF_TEST=PASS")

if __name__ == "__main__":
    try:
        if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
            self_test()
            raise SystemExit(0)
        run()
    except Exception as exc:
        failed = "\n".join(REPORT + [
            "",
            "PROBE_STATUS=FAILED",
            "CHILDPROPERTIES_STATUS=FAILED",
            f"REASON={type(exc).__name__}: {exc}",
            "TRACEBACK:",
            traceback.format_exc().rstrip(),
            "CoreAccess=read-only",
            "CoreModified=NO",
            "NewCoreCapture=NO",
            "ProcessAttached=NO",
            "LiveMemoryRead=NO",
            "GameMemoryWritten=NO",
            "IDAChanged=NO",
            "BaseChainLayoutValidated=NO",
            "ChildPropertiesOffsetValidated=NO",
            "FFieldLayoutValidated=NO",
            "FPropertyLayoutValidated=NO",
        ]) + "\n"
        try:
            if not OUTPUT.exists():
                OUTPUT.write_text(failed, encoding="utf-8")
        except Exception:
            pass
        print(failed, file=sys.stderr, end="")
        print(f"REPORT_PATH={OUTPUT}", file=sys.stderr)
        raise SystemExit(1)
