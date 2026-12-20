#!/usr/bin/env python3
import gzip
import hashlib
import json
import mmap
import os
import struct
import sys
import time
import traceback
from collections import Counter, defaultdict
from pathlib import Path

import core_address_space_probe as core_reader
import guobjectarray_discovery_probe as discovery

CORE = Path.home() / "sp.multikey.core"
DATASET = Path("/tmp/SilverPalace_UObject_Registry_20261220.jsonl.gz")
OUTPUT = Path("/tmp/SilverPalace_UStruct_Layout_Candidate_Probe_Corrected_20261220.txt")

EXPECTED_CORE_BYTES = 11_733_532_672
EXPECTED_DATASET_BYTES = 61_276_873
EXPECTED_DATASET_SHA256 = "ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672"
EXPECTED_RECORDS = 379_591
EXPECTED_OBJECTS = 375_561

PREFERRED_ARRAY_ADDRESS = 0x10D535EB8
HISTORICAL_RUNTIME_ARRAY_ADDRESS = 0x10DA05EB8
EXPECTED_ARRAY_HEADER = (0x78B3777B0, 0, 0x100000, 379_591, 16, 6)

OBJECT_HEADER_SIZE = 0x28
SCAN_SIZE = 0x200
ITEM_STRIDE = 0x18
CHUNK_SIZE = 65_536
MAX_CHUNKS = 16
SLOT_START = 0x28
SLOT_STEP = 8
MAX_EXAMPLES_PER_SLOT = 8
MAX_SLOTS_PER_GROUP = 64

UCLASS_TYPES = {
    "Class",
    "BlueprintGeneratedClass",
    "WidgetBlueprintGeneratedClass",
    "AnimBlueprintGeneratedClass",
    "ControlRigBlueprintGeneratedClass",
    "RigVMBlueprintGeneratedClass",
    "MVVMViewModelBlueprintGeneratedClass",
    "MVVMInstancedViewModelGeneratedClass",
}
USCRIPTSTRUCT_TYPES = {
    "ScriptStruct",
    "UserDefinedStruct",
    "AnimBlueprintGeneratedStruct",
    "Struct",
}
UFUNCTION_TYPES = {
    "Function",
    "DelegateFunction",
    "SparseDelegateFunction",
    "LuaFunction",
    "LinkerPlaceholderFunction",
}
UENUM_TYPES = {
    "Enum",
    "UserDefinedEnum",
}

REPORT_LINES = [
    "SILVER PALACE USTRUCT / UCLASS STRUCTURAL SLOT CANDIDATE PROBE",
    "===============================================================",
    "Scans post-UObject-header bytes and classifies aligned qwords by exact UObject registry target.",
    "All offsets remain candidates only; no generic Unreal layout offsets are assumed.",
    "UObject header bytes must match the JSONL export exactly before an object is scanned.",
    "No process attach, live memory read, game write, IDA write or new core capture.",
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
    if value == 0:
        return "NULL"
    return space.classify(value)[0]


def parse_pointer(value):
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.startswith("0x"):
        return int(value, 16)
    return 0


def classify_source(class_type):
    if class_type in UCLASS_TYPES or class_type.endswith("Class"):
        return "UCLASS"
    if class_type in USCRIPTSTRUCT_TYPES:
        return "USCRIPTSTRUCT"
    if class_type in UFUNCTION_TYPES:
        return "UFUNCTION"
    if class_type in UENUM_TYPES:
        return "UENUM"
    return None


def load_registry():
    if not DATASET.is_file():
        fail(f"Dataset not found: {DATASET}")
    size = DATASET.stat().st_size
    if size != EXPECTED_DATASET_BYTES:
        fail(f"Dataset size mismatch: expected={EXPECTED_DATASET_BYTES} actual={size}")
    digest = sha256_file(DATASET)
    if digest != EXPECTED_DATASET_SHA256:
        fail(f"Dataset SHA256 mismatch: expected={EXPECTED_DATASET_SHA256} actual={digest}")

    objects_by_va = {}
    selected = defaultdict(list)
    row_statuses = Counter()
    count = 0
    null_count = 0
    malformed = 0

    with gzip.open(DATASET, "rt", encoding="utf-8", newline="") as handle:
        for expected_index, line in enumerate(handle):
            if not line.endswith("\n"):
                fail(f"JSONL row {expected_index} lacks terminating newline")
            row = json.loads(line)
            if row.get("record_type") != "uobject_registry_entry":
                fail(f"Unexpected JSONL record type at row {expected_index}")
            if row.get("registry_index") != expected_index:
                fail(
                    f"JSONL index mismatch at row {expected_index}: "
                    f"{row.get('registry_index')!r}"
                )
            count += 1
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
            object_va = row.get("object_va")
            if not isinstance(object_va, str) or not object_va.startswith("0x"):
                malformed += 1
                continue
            class_type = (cls.get("class_name") or {}).get("base_name")
            object_name = (obj.get("name") or {}).get("base_name")
            node = {
                "index": expected_index,
                "va": object_va,
                "name": object_name,
                "class_type": class_type,
                "class_va": cls.get("class_va"),
                "class_registry_match": cls.get("class_registry_match"),
                "raw_header_hex": obj.get("raw_header_hex"),
                "internal_index": obj.get("internal_index"),
                "fname_entry_id": obj.get("fname_entry_id"),
            }
            if object_va in objects_by_va:
                fail(f"Duplicate object address in dataset: {object_va}")
            objects_by_va[object_va] = node

            category = classify_source(class_type or "")
            if category:
                selected[category].append(node)

    if count != EXPECTED_RECORDS:
        fail(f"JSONL row count mismatch: read={count} expected={EXPECTED_RECORDS}")
    if len(objects_by_va) != EXPECTED_OBJECTS:
        fail(
            f"Object address count mismatch: read={len(objects_by_va)} "
            f"expected={EXPECTED_OBJECTS}"
        )
    if malformed:
        fail(f"Malformed non-null registry rows: {malformed}")
    if null_count != 4_030:
        fail(f"NULL item count changed from validated snapshot: {null_count}")

    REPORT_LINES.extend([
        f"DatasetBytes={size}",
        f"DatasetSHA256={digest}",
        f"JSONLRecords={count}",
        f"UniqueObjectAddresses={len(objects_by_va)}",
        f"NullItems={null_count}",
        f"MalformedRows={malformed}",
    ])
    for category in sorted(selected):
        REPORT_LINES.append(f"SELECTED category={category} count={len(selected[category])}")
    return objects_by_va, selected, row_statuses


def make_slot_stats():
    return {
        "read_objects": 0,
        "zero": 0,
        "nonzero": 0,
        "aligned_nonzero": 0,
        "unaligned_nonzero": 0,
        "registry_pointer": 0,
        "file_backed_non_registry_pointer": 0,
        "other_pointer_status": Counter(),
        "target_class_types": Counter(),
        "target_class_names": Counter(),
        "target_source_categories": Counter(),
        "examples": [],
        "raw_values": [],
    }


def scan_group(space, category, nodes, objects_by_va, chunk_pointers):
    offsets = range(SLOT_START, SCAN_SIZE, SLOT_STEP)
    stats = {offset: make_slot_stats() for offset in offsets}
    header_ok = 0
    header_mismatch = 0
    raw_header_mismatch = 0
    internal_index_mismatch = 0
    class_pointer_mismatch = 0
    header_read_fail = 0
    registry_item_verified = 0
    registry_item_read_fail = 0
    registry_item_pointer_mismatch = 0
    read_bytes = 0

    for node in nodes:
        object_va = parse_pointer(node["va"])
        header_and_tail, result = read_exact(space, object_va, SCAN_SIZE)
        if header_and_tail is None:
            header_read_fail += 1
            continue

        read_bytes += len(header_and_tail)
        if header_and_tail[:OBJECT_HEADER_SIZE].hex() != node["raw_header_hex"]:
            raw_header_mismatch += 1
            header_mismatch += 1
            continue
        internal_index = struct.unpack_from("<i", header_and_tail, 0x0C)[0]
        if internal_index != node["index"]:
            internal_index_mismatch += 1
            header_mismatch += 1
            continue
        class_pointer = struct.unpack_from("<Q", header_and_tail, 0x10)[0]
        expected_class_pointer = parse_pointer(node["class_va"])
        if expected_class_pointer == 0 or class_pointer != expected_class_pointer:
            class_pointer_mismatch += 1
            header_mismatch += 1
            continue

        header_ok += 1
        chunk_index = node["index"] // CHUNK_SIZE
        local_index = node["index"] % CHUNK_SIZE
        if chunk_index >= len(chunk_pointers) or chunk_pointers[chunk_index] == 0:
            registry_item_read_fail += 1
            continue
        item_va = chunk_pointers[chunk_index] + local_index * ITEM_STRIDE
        item_pointer_raw, item_pointer_read = read_exact(space, item_va, 8)
        if item_pointer_raw is None:
            registry_item_read_fail += 1
            continue
        if struct.unpack("<Q", item_pointer_raw)[0] != object_va:
            registry_item_pointer_mismatch += 1
            continue
        registry_item_verified += 1

        for offset in offsets:
            value = struct.unpack_from("<Q", header_and_tail, offset)[0]
            bucket = stats[offset]
            bucket["read_objects"] += 1
            if value == 0:
                bucket["zero"] += 1
                continue

            bucket["nonzero"] += 1
            if value & 7:
                bucket["unaligned_nonzero"] += 1
                continue

            bucket["aligned_nonzero"] += 1
            target = objects_by_va.get(f"0x{value:X}")
            if target is not None:
                bucket["registry_pointer"] += 1
                bucket["target_class_types"][target["class_type"]] += 1
                bucket["target_class_names"][target["name"]] += 1
                target_category = classify_source(target["class_type"] or "")
                bucket["target_source_categories"][target_category or "OTHER"] += 1
                if len(bucket["examples"]) < MAX_EXAMPLES_PER_SLOT:
                    bucket["examples"].append({
                        "source_index": node["index"],
                        "source_name": node["name"],
                        "source_class_type": node["class_type"],
                        "target_index": target["index"],
                        "target_name": target["name"],
                        "target_class_type": target["class_type"],
                        "value": f"0x{value:X}",
                    })
            elif value > 0x100000000:
                status = pointer_status(space, value)
                if status == "FILE_BACKED":
                    bucket["file_backed_non_registry_pointer"] += 1
                    if len(bucket["examples"]) < MAX_EXAMPLES_PER_SLOT:
                        bucket["examples"].append({
                            "source_index": node["index"],
                            "source_name": node["name"],
                            "source_class_type": node["class_type"],
                            "target_index": None,
                            "target_name": None,
                            "target_class_type": "NON_UOBJECT_FILE_BACKED",
                            "value": f"0x{value:X}",
                        })
                else:
                    bucket["other_pointer_status"][status] += 1

    REPORT_LINES.extend([
        "",
        f"GROUP {category}",
        f"ObjectsSelected={len(nodes)}",
        f"ObjectHeadersVerified={header_ok}",
        f"ObjectHeaderReadFailures={header_read_fail}",
        f"ObjectHeaderMismatches={header_mismatch}",
        f"RawHeaderHexMismatches={raw_header_mismatch}",
        f"InternalIndexMismatches={internal_index_mismatch}",
        f"ClassPointerMismatches={class_pointer_mismatch}",
        f"RegistryItemsVerified={registry_item_verified}",
        f"RegistryItemReadFailures={registry_item_read_fail}",
        f"RegistryItemPointerMismatches={registry_item_pointer_mismatch}",
        f"ReadBytes={read_bytes}",
        "SLOT_OFFSET_SUMMARY",
    ])

    ranked = []
    for offset, bucket in stats.items():
        pointer_hits = (
            bucket["registry_pointer"]
            + bucket["file_backed_non_registry_pointer"]
        )
        denominator = bucket["read_objects"] or 1
        ratio = pointer_hits / denominator
        if pointer_hits >= 3 or ratio >= 0.01:
            ranked.append((pointer_hits, ratio, offset, bucket))

    ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)
    for pointer_hits, ratio, offset, bucket in ranked[:MAX_SLOTS_PER_GROUP]:
        target_types = ", ".join(
            f"{name}:{count}"
            for name, count in bucket["target_class_types"].most_common(8)
        )
        target_categories = ", ".join(
            f"{name}:{count}"
            for name, count in bucket["target_source_categories"].most_common(6)
        )
        nonregistry_status = ", ".join(
            f"{name}:{count}"
            for name, count in bucket["other_pointer_status"].most_common(4)
        )
        REPORT_LINES.append(
            f"OFFSET=0x{offset:03X} reads={bucket['read_objects']} "
            f"zero={bucket['zero']} nonzero={bucket['nonzero']} "
            f"aligned={bucket['aligned_nonzero']} unaligned={bucket['unaligned_nonzero']} "
            f"registry={bucket['registry_pointer']} "
            f"file_backed_non_registry={bucket['file_backed_non_registry_pointer']} "
            f"pointer_hit_ratio={ratio:.4f} "
            f"target_types=[{target_types}] target_categories=[{target_categories}] "
            f"other_status=[{nonregistry_status}]"
        )
        for example in bucket["examples"][:5]:
            REPORT_LINES.append(
                "  EDGE "
                f"source_idx={example['source_index']} "
                f"source_class={example['source_class_type']} "
                f"source_name={example['source_name']!r} "
                f"value={example['value']} "
                f"target_class={example['target_class_type']} "
                f"target_idx={example['target_index']} "
                f"target_name={example['target_name']!r}"
            )

    if not ranked:
        REPORT_LINES.append("No aligned pointer-like slot reached the reporting threshold.")

    REPORT_LINES.append("")


def find_named_examples(selected):
    desired = {
        ("UCLASS", "Object"),
        ("UCLASS", "Actor"),
        ("UCLASS", "ActorComponent"),
        ("UCLASS", "ScriptStruct"),
        ("UCLASS", "Function"),
        ("USCRIPTSTRUCT", "Vector"),
        ("USCRIPTSTRUCT", "Transform"),
        ("UFUNCTION", "GetOwner"),
        ("UFUNCTION", "K2_GetActorLocation"),
    }
    by_key = {}
    for category, nodes in selected.items():
        for node in nodes:
            key = (category, node["name"])
            if key in desired and key not in by_key:
                by_key[key] = node
    REPORT_LINES.extend(["", "CONTROL OBJECTS", "----------------"])
    for key in sorted(desired):
        node = by_key.get(key)
        if node is None:
            REPORT_LINES.append(f"MISSING category={key[0]} name={key[1]}")
        else:
            REPORT_LINES.append(
                f"CONTROL category={key[0]} index={node['index']} "
                f"va={node['va']} class_type={node['class_type']} name={node['name']!r}"
            )


def run():
    started = time.perf_counter()
    if not CORE.is_file():
        fail(f"Existing core not found: {CORE}")
    core_size = CORE.stat().st_size
    if core_size != EXPECTED_CORE_BYTES:
        fail(f"Core size mismatch: expected={EXPECTED_CORE_BYTES} actual={core_size}")
    if OUTPUT.exists():
        fail(f"Refusing to overwrite existing output: {OUTPUT}")

    objects_by_va, selected, _ = load_registry()
    for expected in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        if not selected.get(expected):
            fail(f"No objects selected for required scan group {expected}")

    fd = os.open(CORE, os.O_RDONLY)
    try:
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed = core_reader.parse_core_segments(data, core_size)
            space = core_reader.CoreAddressSpace(data, parsed["segments"], core_size)
            images = discovery.find_main_image_slide(data, parsed["segments"])
            if len(images) != 1:
                fail(f"Expected one embedded main image, found {len(images)}")
            _, image = images[0]
            runtime_array = PREFERRED_ARRAY_ADDRESS + image["slide"]
            REPORT_LINES.extend([
                f"Core={CORE}",
                f"CoreBytes={core_size}",
                f"MachFileType={parsed['header']['filetype']}",
                f"MachCPUType=0x{parsed['header']['cpu']:X}",
                f"SegmentCount={len(parsed['segments'])}",
                f"EmbeddedImageRuntimeHeader=0x{image['runtime_header']:X}",
                f"ComputedSlide=0x{image['slide']:X}",
                f"RuntimeArrayAddress=0x{runtime_array:X}",
            ])
            if runtime_array != HISTORICAL_RUNTIME_ARRAY_ADDRESS:
                fail(
                    f"Runtime array mismatch: expected=0x{HISTORICAL_RUNTIME_ARRAY_ADDRESS:X} "
                    f"actual=0x{runtime_array:X}"
                )

            header_raw, header_read = read_exact(space, runtime_array, 0x20)
            if header_raw is None:
                fail("UObject array header read failed: " + header_read.status)
            array_header = struct.unpack("<QQIIII", header_raw)
            REPORT_LINES.append(
                "ARRAY_HEADER=" + ",".join(f"0x{value:X}" for value in array_header)
            )
            if array_header != EXPECTED_ARRAY_HEADER:
                fail(f"UObject array header changed: {array_header!r}")

            objects_pointer = array_header[0]
            chunk_table_raw, chunk_table_read = read_exact(
                space, objects_pointer, MAX_CHUNKS * 8
            )
            if chunk_table_raw is None:
                fail("UObject chunk table read failed: " + chunk_table_read.status)
            chunk_pointers = []
            for chunk_index in range(MAX_CHUNKS):
                pointer = struct.unpack_from("<Q", chunk_table_raw, chunk_index * 8)[0]
                status = pointer_status(space, pointer)
                REPORT_LINES.append(
                    f"OBJECT_CHUNK index={chunk_index} pointer=0x{pointer:X} status={status}"
                )
                chunk_pointers.append(pointer)
                if chunk_index < array_header[5] and status != "FILE_BACKED":
                    fail(f"Active object chunk {chunk_index} is not FILE_BACKED")
                if chunk_index >= array_header[5] and pointer != 0:
                    fail(f"Inactive object chunk {chunk_index} is not NULL")
            if len(set(chunk_pointers[:array_header[5]])) != array_header[5]:
                fail("Active object chunk pointers are not unique")

            REPORT_LINES.extend([
                f"ObjectHeaderSize=0x{OBJECT_HEADER_SIZE:X}",
                f"ScanSize=0x{SCAN_SIZE:X}",
                f"FirstCandidateSlot=0x{SLOT_START:X}",
                f"SlotStep=0x{SLOT_STEP:X}",
                "CandidateInterpretation=NONE; address/type correlation only",
                "ObjectAllocationExtent=UNKNOWN; slots may extend beyond an object's true allocation",
                "AdjacentAllocationNoise=REVIEW_REQUIRED for high offsets until class sizes are established",
                "FNameSecondWordInterpretation=NONE_RAW_ONLY",
            ])

            find_named_examples(selected)
            for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION", "UENUM"):
                nodes = selected.get(category, [])
                if nodes:
                    scan_group(space, category, nodes, objects_by_va, chunk_pointers)

            REPORT_LINES.extend([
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
                f"ElapsedSeconds={time.perf_counter() - started:.3f}",
            ])
    finally:
        os.close(fd)

    OUTPUT.write_text("\n".join(REPORT_LINES) + "\n", encoding="utf-8")
    print("\n".join(REPORT_LINES[:160]))
    print(f"REPORT_PATH={OUTPUT}")
    print(f"REPORT_BYTES={OUTPUT.stat().st_size}")


def self_test():
    if classify_source("Class") != "UCLASS":
        fail("UClass category self-test failed")
    if classify_source("WidgetBlueprintGeneratedClass") != "UCLASS":
        fail("Generated UClass category self-test failed")
    if classify_source("ScriptStruct") != "USCRIPTSTRUCT":
        fail("UScriptStruct category self-test failed")
    if classify_source("Function") != "UFUNCTION":
        fail("UFunction category self-test failed")
    if classify_source("DelegateFunction") != "UFUNCTION":
        fail("DelegateFunction category self-test failed")
    if classify_source("Enum") != "UENUM":
        fail("UEnum category self-test failed")
    if classify_source("StaticMesh") is not None:
        fail("Ordinary UObject exclusion self-test failed")
    sample = struct.pack("<QQQQ", 0, 0x1000, 0x2000, 0x3008)
    values = struct.unpack("<4Q", sample)
    if values != (0, 0x1000, 0x2000, 0x3008):
        fail("Aligned qword extraction self-test failed")
    if parse_pointer(0x78CE62C10) != 0x78CE62C10:
        fail("Integer class-pointer normalization self-test failed")
    if parse_pointer("0x78CE62C10") != 0x78CE62C10:
        fail("Hex-string class-pointer normalization self-test failed")
    print("SELF_TEST=PASS")
    print("UCLASS_CATEGORY=PASS")
    print("USCRIPTSTRUCT_CATEGORY=PASS")
    print("UFUNCTION_CATEGORY=PASS")
    print("UENUM_CATEGORY=PASS")
    print("ORDINARY_OBJECT_EXCLUSION=PASS")
    print("QWORD_SLOT_READ=PASS")
    print("CLASS_POINTER_INTEGER_AND_HEX_NORMALIZATION=PASS")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        self_test()
    else:
        try:
            run()
        except Exception as exc:
            print(f"PROBE_STATUS=FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
            print(traceback.format_exc(), file=sys.stderr)
            raise SystemExit(1)
