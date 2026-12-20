#!/usr/bin/env python3
import collections
import hashlib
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

RUN_TAG = os.environ.get("SP_REPORT_TAG") or time.strftime("%Y%m%d_%H%M%S", time.gmtime())
OUTPUT = Path(f"/tmp/SilverPalace_FField_ChildProperties_Candidate_Probe_{RUN_TAG}.txt")
MAX_CHAIN_SAMPLES_PER_CATEGORY = 8
MAX_CHAIN_DEPTH = 32
MAX_EXAMPLES_PER_CATEGORY = 10

REPORT = [
    "SILVER PALACE FFIELD / CHILDPROPERTIES CANDIDATE PROBE",
    "======================================================",
    "Purpose: test whether UStruct-like +0x30 heads reference FField nodes.",
    "All FField offsets below are candidate interpretations tested against this core, not assumed facts.",
    "Uses the existing core and committed UObject Registry only.",
    "Read-only; no process attach, live memory, game write, IDA write or new capture.",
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

def format_histogram(counter, limit=12):
    return ", ".join(f"{key!r}:{value}" for key, value in counter.most_common(limit))

def read_source_objects(space, objects, groups, chunks):
    heads = []
    verified = collections.Counter()
    mismatches = collections.Counter()
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        for node in groups[category]:
            raw, rr = read_exact(space, node["va"], 0x40)
            if raw is None:
                mismatches[category + "_HEADER_" + rr.status] += 1
                continue
            if raw[:0x28].hex() != node["raw_header_hex"]:
                mismatches[category + "_RAW_HEADER"] += 1
                continue
            internal_index = struct.unpack_from("<i", raw, 0x0C)[0]
            if internal_index != node["index"]:
                mismatches[category + "_INTERNAL_INDEX"] += 1
                continue
            class_pointer = struct.unpack_from("<Q", raw, 0x10)[0]
            if not node["class_va"] or class_pointer != node["class_va"]:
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
            head_pointer = struct.unpack_from("<Q", raw, 0x30)[0]
            heads.append({
                "category": category,
                "source_va": node["va"],
                "source_name": node["name"],
                "source_type": node["class_type"],
                "source_index": node["index"],
                "source_outer": node["outer_va"],
                "head_va": head_pointer,
                "head_status": pointer_status(space, head_pointer),
            })

    REPORT.extend([
        "",
        "SOURCE OBJECT / REGISTRY VALIDATION",
        f"VerifiedUCLASS={verified['UCLASS']}/{len(groups['UCLASS'])}",
        f"VerifiedUSCRIPTSTRUCT={verified['USCRIPTSTRUCT']}/{len(groups['USCRIPTSTRUCT'])}",
        f"VerifiedUFUNCTION={verified['UFUNCTION']}/{len(groups['UFUNCTION'])}",
        f"TotalVerified={sum(verified.values())}",
    ])
    for key, value in sorted(mismatches.items()):
        REPORT.append(f"SOURCE_MISMATCH {key}={value}")
    if sum(verified.values()) != sum(len(groups[x]) for x in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION")):
        fail("Source UObject / FUObjectItem revalidation was incomplete")

    return heads

def inspect_heads(space, objects, heads, blocks, current_block, current_cursor):
    name_cache = {}
    valid_by_category = collections.defaultdict(list)
    unique_head_sources = collections.defaultdict(list)
    for item in heads:
        if item["head_status"] == "FILE_BACKED":
            valid_by_category[item["category"]].append(item)
            unique_head_sources[item["head_va"]].append(item)

    REPORT.extend([
        "",
        "PLUS_0x30_HEAD POINTER STATUS",
        f"UniqueFieldHeadAddresses={len(unique_head_sources)}",
        f"DuplicateHeadAddresses={sum(1 for x in unique_head_sources.values() if len(x) > 1)}",
    ])

    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        category_items = [x for x in heads if x["category"] == category]
        head_statuses = collections.Counter(x["head_status"] for x in category_items)
        REPORT.append(
            f"FIELD_HEAD category={category} selected={len(category_items)} "
            + " ".join(f"{k}={v}" for k, v in sorted(head_statuses.items()))
        )

    aggregate = collections.defaultdict(collections.Counter)
    name_stats = collections.defaultdict(collections.Counter)
    raw_examples = collections.defaultdict(list)
    field_records = {}

    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        for item in valid_by_category[category]:
            raw, rr = read_exact(space, item["head_va"], 0x30)
            if raw is None:
                aggregate[category]["FIELD_HEADER_READ_" + rr.status] += 1
                continue
            field_class = struct.unpack_from("<Q", raw, 0x00)[0]
            owner = struct.unpack_from("<Q", raw, 0x08)[0]
            next_pointer = struct.unpack_from("<Q", raw, 0x18)[0]
            fname20 = struct.unpack_from("<II", raw, 0x20)
            flags28 = struct.unpack_from("<I", raw, 0x28)[0]
            tag_byte = raw[0x10]

            field_records[item["head_va"]] = {
                "raw": raw,
                "category": category,
                "source": item,
                "field_class": field_class,
                "owner": owner,
                "tag_byte": tag_byte,
                "next": next_pointer,
                "fname20": fname20,
                "flags28": flags28,
            }

            aggregate[category]["HEADER_OK"] += 1
            aggregate[category]["FIELDCLASS_" + pointer_status(space, field_class)] += 1
            aggregate[category]["OWNER_" + pointer_status(space, owner)] += 1
            aggregate[category]["OWNER_MATCH_SOURCE"] += int(owner == item["source_va"])
            aggregate[category]["OWNER_MATCH_SOURCE_OUTER"] += int(owner == item["source_outer"])
            aggregate[category]["OWNER_IS_UOBJECT"] += int(owner in objects)
            aggregate[category]["NEXT_" + pointer_status(space, next_pointer)] += 1
            aggregate[category]["NEXT_IS_UOBJECT"] += int(next_pointer in objects)
            aggregate[category]["TAG_BYTE_" + str(tag_byte)] += 1

            for offset in (0x18, 0x20, 0x28):
                candidate_id = struct.unpack_from("<I", raw, offset)[0]
                decoded = decode_fname_entry(
                    space, candidate_id, blocks, current_block, current_cursor, name_cache
                )
                name_stats[(category, offset)][decoded["status"]] += 1
                if decoded["status"] == "OK":
                    name_stats[(category, offset, "name")][decoded["name"]] += 1

            if len(raw_examples[category]) < MAX_EXAMPLES_PER_CATEGORY:
                raw_examples[category].append(item)

    REPORT.extend(["", "FIELD HEADER SLOT COUNTS"])
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        counts = aggregate[category]
        REPORT.append(
            f"FIELD_HEADER category={category} "
            f"headers={counts['HEADER_OK']} "
            f"fieldclass_file_backed={counts['FIELDCLASS_FILE_BACKED']} "
            f"owner_file_backed={counts['OWNER_FILE_BACKED']} "
            f"owner_match_source={counts['OWNER_MATCH_SOURCE']} "
            f"owner_match_source_outer={counts['OWNER_MATCH_SOURCE_OUTER']} "
            f"owner_is_uobject={counts['OWNER_IS_UOBJECT']} "
            f"next_file_backed={counts['NEXT_FILE_BACKED']} "
            f"next_null={counts['NEXT_NULL']} "
            f"next_is_uobject={counts['NEXT_IS_UOBJECT']}"
        )
        tag_values = collections.Counter()
        class_values = collections.Counter()
        fieldclass_objects = collections.Counter()
        for address, record in field_records.items():
            if record["category"] != category:
                continue
            tag_values[record["tag_byte"]] += 1
            class_values[record["field_class"]] += 1
            fieldclass_objects[pointer_status(space, record["field_class"])] += 1
        REPORT.append(f"  TAG_BYTE_HISTOGRAM={format_histogram(tag_values, 12)}")
        REPORT.append(f"  FIELDCLASS_TOP={format_histogram(class_values, 12)}")
        REPORT.append(f"  FIELDCLASS_STATUS={dict(fieldclass_objects)}")

    REPORT.extend(["", "CANDIDATE FNAME WINDOWS"])
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        for offset in (0x18, 0x20, 0x28):
            statuses = name_stats[(category, offset)]
            top_names = name_stats[(category, offset, "name")]
            decoded = statuses["OK"]
            REPORT.append(
                f"FNAME_CANDIDATE category={category} offset=0x{offset:X} "
                f"decoded={decoded} statuses={dict(statuses)} "
                f"top_names={format_histogram(top_names, 16)}"
            )

    REPORT.extend(["", "RAW FIELD HEADER EXAMPLES"])
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        for item in raw_examples[category]:
            record = field_records.get(item["head_va"])
            if not record:
                continue
            raw = record["raw"]
            decoded = decode_fname_entry(
                space, record["fname20"][0], blocks, current_block, current_cursor, name_cache
            )
            REPORT.append(
                f"FIELD_HEAD category={category} source={item['source_name']!r} "
                f"source_va=0x{item['source_va']:X} source_index={item['source_index']} "
                f"head=0x{item['head_va']:X} fieldclass=0x{record['field_class']:X} "
                f"owner=0x{record['owner']:X} owner_match={int(record['owner'] == item['source_va'])} "
                f"tag_byte=0x{record['tag_byte']:02X} next=0x{record['next']:X} "
                f"fname20_id=0x{record['fname20'][0]:08X} "
                f"fname20_word1_raw=0x{record['fname20'][1]:08X} "
                f"fname20_status={decoded['status']} fname20_name={decoded['name']!r} "
                f"flags28=0x{record['flags28']:08X} raw={raw.hex()}"
            )

    REPORT.extend(["", "NEXT-CHAIN SAMPLE VALIDATION"])
    chain_count = 0
    chain_cycle_count = 0
    chain_owner_mismatch_count = 0
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        samples = []
        for item in valid_by_category[category]:
            record = field_records.get(item["head_va"])
            if (
                record
                and record["source"]["source_va"] == item["source_va"]
                and record["next"]
                and pointer_status(space, record["next"]) == "FILE_BACKED"
            ):
                samples.append((item, record))
            if len(samples) >= MAX_CHAIN_SAMPLES_PER_CATEGORY:
                break

        for item, initial in samples:
            current = item["head_va"]
            visited = set()
            entries = []
            owner_all_match = True
            for depth in range(MAX_CHAIN_DEPTH):
                if current in visited:
                    chain_cycle_count += 1
                    entries.append("<CYCLE>")
                    break
                visited.add(current)
                record = field_records.get(current)
                if record is None:
                    raw, rr = read_exact(space, current, 0x30)
                    if raw is None:
                        entries.append("<READ_" + rr.status + ">")
                        break
                    record = {
                        "raw": raw,
                        "field_class": struct.unpack_from("<Q", raw, 0x00)[0],
                        "owner": struct.unpack_from("<Q", raw, 0x08)[0],
                        "tag_byte": raw[0x10],
                        "next": struct.unpack_from("<Q", raw, 0x18)[0],
                        "fname20": struct.unpack_from("<II", raw, 0x20),
                        "flags28": struct.unpack_from("<I", raw, 0x28)[0],
                    }
                owner_match = record["owner"] == item["source_va"]
                owner_all_match = owner_all_match and owner_match
                decoded = decode_fname_entry(
                    space, record["fname20"][0], blocks, current_block, current_cursor, name_cache
                )
                label = decoded["name"] if decoded["status"] == "OK" else f"FName_{decoded['status']}"
                entries.append(label)
                chain_count += 1
                if not owner_match:
                    chain_owner_mismatch_count += 1
                next_pointer = record["next"]
                if not next_pointer:
                    break
                if pointer_status(space, next_pointer) != "FILE_BACKED":
                    entries.append("<NEXT_" + pointer_status(space, next_pointer) + ">")
                    break
                current = next_pointer
            REPORT.append(
                f"FIELD_CHAIN category={category} owner={item['source_name']!r} "
                f"head=0x{item['head_va']:X} entries={entries!r} "
                f"all_owner_match={int(owner_all_match)} visited={len(visited)}"
            )

    REPORT.extend([
        f"CHAIN_NODE_READS={chain_count}",
        f"CHAIN_CYCLE_DETECTIONS={chain_cycle_count}",
        f"CHAIN_OWNER_MISMATCHES={chain_owner_mismatch_count}",
    ])

def inspect_class_metadata(space, objects, groups):
    within_names = collections.Counter()
    within_types = collections.Counter()
    within_unresolved = collections.Counter()
    cdo_counts = collections.Counter()
    cdo_examples = []
    function_next_targets = collections.Counter()
    function_next_anomalies = []

    for node in groups["UCLASS"]:
        raw, rr = read_exact(space, node["va"], 0x118)
        if raw is None:
            within_unresolved["READ_" + rr.status] += 1
            cdo_counts["READ_" + rr.status] += 1
            continue

        within_pointer = struct.unpack_from("<Q", raw, 0xE0)[0]
        within = objects.get(within_pointer)
        if not within_pointer:
            within_unresolved["NULL"] += 1
        elif within is None:
            within_unresolved["NOT_IN_REGISTRY"] += 1
        else:
            within_names[within["name"] or "<NO_NAME>"] += 1
            within_types[within["class_type"] or "<NO_TYPE>"] += 1

        cdo_pointer = struct.unpack_from("<Q", raw, 0x110)[0]
        cdo = objects.get(cdo_pointer)
        if not cdo_pointer:
            cdo_counts["NULL"] += 1
        elif cdo is None:
            cdo_counts["NOT_IN_REGISTRY"] += 1
        else:
            class_match = cdo["class_va"] == node["va"]
            name_prefix = (cdo["name"] or "").startswith("Default__")
            outer_same_as_class = cdo["outer_va"] == node["outer_va"]
            cdo_counts["REGISTRY_TARGET"] += 1
            cdo_counts["CLASSPRIVATE_MATCH"] += int(class_match)
            cdo_counts["DEFAULT_NAME_PREFIX"] += int(name_prefix)
            cdo_counts["OUTER_SAME_AS_CLASS_OUTER"] += int(outer_same_as_class)
            outer_node = objects.get(cdo["outer_va"])
            if outer_node is not None:
                cdo_counts["OUTER_TARGET_IS_PACKAGE"] += int(outer_node["class_type"] == "Package")
            if len(cdo_examples) < 16:
                cdo_examples.append((node, cdo, class_match, name_prefix, outer_same_as_class, outer_node))

    for node in groups["UFUNCTION"]:
        raw, rr = read_exact(space, node["va"], 0x30)
        if raw is None:
            continue
        next_pointer = struct.unpack_from("<Q", raw, 0x28)[0]
        if not next_pointer:
            continue
        target = objects.get(next_pointer)
        if target is not None and target["outer_va"] != node["outer_va"]:
            function_next_targets[target["class_type"] or "<NO_TYPE>"] += 1
            if len(function_next_anomalies) < 16:
                function_next_anomalies.append((node, target))

    REPORT.extend(["", "SUPPLEMENTAL CLASSWITHIN DISTRIBUTION"])
    REPORT.append("CLASSWITHIN_NAME_HISTOGRAM=" + format_histogram(within_names, max(1, len(within_names))))
    REPORT.append("CLASSWITHIN_TYPE_HISTOGRAM=" + format_histogram(within_types, max(1, len(within_types))))
    REPORT.append("CLASSWITHIN_UNRESOLVED=" + str(dict(within_unresolved)))
    REPORT.extend(["", "CORRECTED CLASSDEFAULTOBJECT OUTER CHECK"])
    for key, value in sorted(cdo_counts.items()):
        REPORT.append(f"CDO_CORRECTED {key}={value}")
    for source, cdo, class_match, name_prefix, outer_same, outer_node in cdo_examples:
        outer_type = outer_node["class_type"] if outer_node is not None else None
        REPORT.append(
            f"  CDO_EDGE class={source['name']!r} object={cdo['name']!r} "
            f"class_private_match={int(class_match)} default_name_prefix={int(name_prefix)} "
            f"outer_same_as_class_outer={int(outer_same)} "
            f"cdo_outer={cdo['outer_va']!r} class_outer={source['outer_va']!r} "
            f"outer_type={outer_type!r}"
        )
    REPORT.extend(["", "FUNCTION_NEXT DIFFERENT-OUTER TARGET TYPES"])
    REPORT.append("FUNCTION_NEXT_ANOMALY_TARGET_TYPES=" + str(dict(function_next_targets)))
    for source, target in function_next_anomalies:
        REPORT.append(
            f"  FUNCTION_NEXT_ANOMALY source={source['name']!r} "
            f"target={target['name']!r} target_type={target['class_type']!r} "
            f"source_outer=0x{source['outer_va']:X} target_outer=0x{target['outer_va']:X}"
        )

def run():
    if not CORE.is_file() or CORE.stat().st_size != EXPECTED_CORE_BYTES:
        fail(f"Existing core missing or unexpected size: {CORE}")
    if OUTPUT.exists():
        fail(f"Refusing to overwrite existing report: {OUTPUT}")

    objects, groups = reflection.load_dataset()
    actual_dataset_sha = sha256_file(DATASET)
    REPORT.extend([
        f"Core={CORE}",
        f"CoreBytes={CORE.stat().st_size}",
        f"DatasetBytes={DATASET.stat().st_size}",
        f"DatasetSHA256={actual_dataset_sha}",
        f"JSONLRecords={reflection.EXPECTED_RECORDS}",
        f"UCLASSSelected={len(groups['UCLASS'])}",
        f"USCRIPTSTRUCTSelected={len(groups['USCRIPTSTRUCT'])}",
        f"UFUNCTIONSelected={len(groups['UFUNCTION'])}",
    ])
    if actual_dataset_sha != EXPECTED_DATASET_SHA256:
        fail(f"Dataset SHA mismatch: {actual_dataset_sha}")
    if DATASET.stat().st_size != EXPECTED_DATASET_BYTES:
        fail("Dataset size mismatch")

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
                fail(f"Runtime object array address changed: 0x{runtime_array:X}")

            array_raw, rr = read_exact(space, runtime_array, 0x20)
            if array_raw is None:
                fail("UObject array header read failed: " + rr.status)
            array_header = struct.unpack("<QQIIII", array_raw)
            if array_header != EXPECTED_ARRAY_HEADER:
                fail(f"UObject array header changed: {array_header!r}")
            chunk_raw, rr = read_exact(space, array_header[0], MAX_CHUNKS * 8)
            if chunk_raw is None:
                fail("Chunk pointer table read failed: " + rr.status)
            chunks = [struct.unpack_from("<Q", chunk_raw, i * 8)[0] for i in range(MAX_CHUNKS)]
            for index, pointer in enumerate(chunks):
                if index < array_header[5]:
                    if not pointer or pointer_status(space, pointer) != "FILE_BACKED":
                        fail(f"Active object chunk {index} is not file-backed")
                elif pointer:
                    fail(f"Inactive object chunk {index} is not NULL")

            allocator_raw, rr = read_exact(space, NAME_ALLOCATOR, 0x20)
            if allocator_raw is None:
                fail("FName allocator read failed: " + rr.status)
            current_block = struct.unpack_from("<I", allocator_raw, 8)[0]
            current_cursor = struct.unpack_from("<I", allocator_raw, 12)[0]
            if (current_block, current_cursor) != EXPECTED_NAME_STATE:
                fail(f"FName allocator state changed: block={current_block} cursor=0x{current_cursor:X}")
            blocks_raw, rr = read_exact(
                space, NAME_ALLOCATOR + NAME_BLOCKS_OFFSET, (current_block + 1) * 8
            )
            if blocks_raw is None:
                fail("FName block pointer table read failed: " + rr.status)
            blocks = [
                struct.unpack_from("<Q", blocks_raw, index * 8)[0]
                for index in range(current_block + 1)
            ]
            if any(pointer_status(space, pointer) != "FILE_BACKED" for pointer in blocks):
                fail("At least one initialized FName block pointer is not file-backed")

            name_cache = {}
            for entry_id, expected_name in EXPECTED_NAME_CONTROLS.items():
                decoded = decode_fname_entry(
                    space, entry_id, blocks, current_block, current_cursor, name_cache
                )
                if decoded["status"] != "OK" or decoded["name"] != expected_name:
                    fail(f"Known FName control mismatch for {entry_id}: {decoded!r}")

            REPORT.extend([
                f"MachCPUType=0x{parsed['header']['cpu']:X}",
                f"MachFileType={parsed['header']['filetype']}",
                f"CoreSegmentCount={len(parsed['segments'])}",
                f"ComputedSlide=0x{image['slide']:X}",
                f"RuntimeArrayAddress=0x{runtime_array:X}",
                "ArrayHeader=" + ",".join(f"0x{x:X}" for x in array_header),
                f"NameRegistryVA=0x{NAME_REGISTRY:X}",
                f"NameCurrentBlock={current_block}",
                f"NameCurrentCursor=0x{current_cursor:X}",
                f"InitializedNameBlocks={len(blocks)}",
                "KNOWN_FNAME_CONTROLS=2/2",
            ])

            heads = read_source_objects(space, objects, groups, chunks)
            inspect_heads(space, objects, heads, blocks, current_block, current_cursor)
            inspect_class_metadata(space, objects, groups)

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
                "FFieldLayoutValidated=NO",
                "FPropertyLayoutValidated=NO",
                "PROBE_STATUS=COMPLETE",
                "FFIELD_STATUS=CANDIDATE_VALIDATION",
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
            self.failure_address = 0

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
    narrow = bytearray(0x100)
    name = b"Health"
    struct.pack_into("<H", narrow, 12, len(name) << 6)
    narrow[14:14 + len(name)] = name
    fake = FakeSpace(base, bytes(narrow))
    result = decode_fname_entry(fake, 6, [base], 0, 0x100, {})
    if result["status"] != "OK" or result["name"] != "Health":
        fail(f"Narrow FName self-test failed: {result!r}")

    wide = bytearray(0x100)
    wide_name = "位置".encode("utf-16le")
    struct.pack_into("<H", wide, 8, (2 << 6) | 1)
    wide[10:10 + len(wide_name)] = wide_name
    fake_wide = FakeSpace(base, bytes(wide))
    result_wide = decode_fname_entry(fake_wide, 4, [base], 0, 0x100, {})
    if result_wide["status"] != "OK" or result_wide["name"] != "位置":
        fail(f"Wide FName self-test failed: {result_wide!r}")

    print("FNAME_NARROW_DECODER_SELF_TEST=PASS")
    print("FNAME_WIDE_DECODER_SELF_TEST=PASS")
    reflection.self_test()
    print("SOURCE_REFLECTION_HELPERS_SELF_TEST=PASS")
    print("CP13_SELF_TEST=PASS")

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
            "FFIELD_STATUS=FAILED",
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
