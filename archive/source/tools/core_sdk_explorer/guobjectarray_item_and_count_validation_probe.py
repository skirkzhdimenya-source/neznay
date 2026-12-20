#!/usr/bin/env python3
import mmap
import os
import struct
import subprocess
import sys
import traceback
from collections import Counter, defaultdict
from pathlib import Path

import core_address_space_probe as core_reader
import guobjectarray_discovery_probe as discovery

CORE = core_reader.CORE
OUTPUT = Path("/tmp/SilverPalace_GUObjectArray_Item_And_Count_Validation_Probe.txt")
PREFERRED_ARRAY_ADDRESS = discovery.PREFERRED_CHUNK_TABLE_CANDIDATE
HISTORICAL_RUNTIME_ARRAY_ADDRESS = discovery.HISTORICAL_RUNTIME_CHUNK_TABLE_CANDIDATE
EXPECTED_CORE_BYTES = core_reader.EXPECTED_CORE_BYTES
CHUNK_SIZE_CANDIDATE = 65536
ITEM_STRIDE_CANDIDATE = 0x18
OBJECT_POINTER_OFFSET_CANDIDATE = 0
CHUNK_TABLE_SLOT_COUNT = 16
BASE_LOCAL_INDICES = (0, 1, 2, 3, 7, 15, 31, 63, 127, 255, 1023, 4095, 16383, 32767, 49151, 65534, 65535)
ANCHOR_RADIUS = 8
TAIL_WINDOW = 32
MAX_SAMPLE_INDICES = 256
CONTROL_OBJECTS = (
    ("MapType1", 0x7849BA590, 372937),
    ("MapType2", 0x786B23850, 290643),
    ("MapType3", 0x7692CD190, 291017),
    ("UnconfiguredMapType0", 0x788B10B50, 45911),
)
REPORT = [
    "SILVER PALACE GUOBJECTARRAY ITEM AND COUNT VALIDATION PROBE",
    "===========================================================",
    "Purpose: bounded validation of the 0x18-byte item candidate, reciprocal UObject InternalIndex values, and raw array count/capacity fields.",
    "No complete registry walk; no assumed meaning for item fields beyond the UObject pointer candidate at +0x00.",
    "Mode: existing core, read-only mmap; no process attach, live memory, game write or IDA operation.",
    f"Core={CORE}",
    f"PreferredArrayAddressCandidate=0x{PREFERRED_ARRAY_ADDRESS:X}",
    f"HistoricalRuntimeArrayAddressCandidate=0x{HISTORICAL_RUNTIME_ARRAY_ADDRESS:X}",
    f"ChunkSizeCandidate={CHUNK_SIZE_CANDIDATE}",
    f"ItemStrideCandidate=0x{ITEM_STRIDE_CANDIDATE:X}",
    f"ObjectPointerOffsetCandidate=0x{OBJECT_POINTER_OFFSET_CANDIDATE:X}",
]


def fail(message):
    raise RuntimeError(message)


def read_exact(space, address, size):
    result = space.read(address, size)
    if result.status != "OK" or len(result.data) != size:
        return None, result
    return result.data, result


def classify(space, address):
    if address == 0:
        return "NULL"
    status, _ = space.classify(address)
    return status


def decode_object_header(space, object_address):
    raw, result = read_exact(space, object_address, 0x28)
    if raw is None:
        return None, result
    values = {
        "raw": raw,
        "vtable": struct.unpack_from("<Q", raw, 0x00)[0],
        "flags": struct.unpack_from("<I", raw, 0x08)[0],
        "internal_index": struct.unpack_from("<i", raw, 0x0C)[0],
        "class_private": struct.unpack_from("<Q", raw, 0x10)[0],
        "fname0": struct.unpack_from("<I", raw, 0x18)[0],
        "fname1": struct.unpack_from("<I", raw, 0x1C)[0],
        "outer": struct.unpack_from("<Q", raw, 0x20)[0],
    }
    values["vtable_status"] = classify(space, values["vtable"])
    values["class_status"] = classify(space, values["class_private"])
    values["outer_status"] = classify(space, values["outer"])
    return values, result


def item_address(chunk_slots, object_index):
    chunk_index = object_index // CHUNK_SIZE_CANDIDATE
    local_index = object_index % CHUNK_SIZE_CANDIDATE
    if chunk_index >= len(chunk_slots):
        return chunk_index, local_index, None
    chunk_pointer, chunk_status = chunk_slots[chunk_index]
    if chunk_status != "FILE_BACKED":
        return chunk_index, local_index, None
    return chunk_index, local_index, chunk_pointer + local_index * ITEM_STRIDE_CANDIDATE


def make_sample_indices(num_elements, num_chunks, controls):
    selected = set()
    for chunk_index in range(min(num_chunks, CHUNK_TABLE_SLOT_COUNT)):
        start = chunk_index * CHUNK_SIZE_CANDIDATE
        active = min(CHUNK_SIZE_CANDIDATE, max(0, num_elements - start))
        for local_index in BASE_LOCAL_INDICES:
            if local_index < active:
                selected.add(start + local_index)
    for _, _, object_index in controls:
        for delta in range(-ANCHOR_RADIUS, ANCHOR_RADIUS + 1):
            index = object_index + delta
            if 0 <= index < num_elements:
                selected.add(index)
    for index in range(max(0, num_elements - TAIL_WINDOW), num_elements):
        selected.add(index)
    if len(selected) > MAX_SAMPLE_INDICES:
        fail(f"Bounded sample unexpectedly exceeded cap: {len(selected)} > {MAX_SAMPLE_INDICES}")
    return sorted(selected)


def append_item_record(label, object_index, chunk_index, local_index, item_va, raw, object_pointer):
    words = struct.unpack("<6I", raw)
    REPORT.append(
        f"{label} index={object_index} chunk={chunk_index} local={local_index} "
        f"itemVA=0x{item_va:X} objectVA=0x{object_pointer:X} "
        f"raw={raw.hex()} u32=" + ",".join(f"0x{x:08X}" for x in words)
    )


def validate_control_items(space, chunk_slots, valid_controls):
    REPORT.append("")
    REPORT.append("CONTROL ITEM RECORDS")
    results = []
    for label, object_address, expected_index in CONTROL_OBJECTS:
        control = next((item for item in valid_controls if item["label"] == label), None)
        if control is None:
            REPORT.append(f"CONTROL_ITEM label={label} status=CONTROL_OBJECT_INVALID")
            results.append(False)
            continue
        chunk_index, local_index, item_va = item_address(chunk_slots, expected_index)
        if item_va is None:
            REPORT.append(f"CONTROL_ITEM label={label} status=CHUNK_NOT_FILE_BACKED chunk={chunk_index}")
            results.append(False)
            continue
        raw, result = read_exact(space, item_va, ITEM_STRIDE_CANDIDATE)
        if raw is None:
            REPORT.append(f"CONTROL_ITEM label={label} status={result.status} itemVA=0x{item_va:X}")
            results.append(False)
            continue
        object_pointer = struct.unpack_from("<Q", raw, OBJECT_POINTER_OFFSET_CANDIDATE)[0]
        matched = object_pointer == object_address
        append_item_record("CONTROL_ITEM", expected_index, chunk_index, local_index, item_va, raw, object_pointer)
        REPORT.append(f"  label={label} expectedObject=0x{object_address:X} pointerMatch={int(matched)}")
        results.append(matched)
    REPORT.append(f"ControlItemPointerMatches={sum(results)}/{len(CONTROL_OBJECTS)}")
    return results


def inspect_bounded_samples(space, chunk_slots, sample_indices):
    REPORT.append("")
    REPORT.append("BOUNDED RECIPROCAL OBJECT SAMPLES")
    REPORT.append(f"SampleIndexCount={len(sample_indices)}")
    per_chunk = defaultdict(Counter)
    item_field_values = {offset: [] for offset in (0x08, 0x0C, 0x10, 0x14)}
    examples = defaultdict(list)
    anomalies = []
    reciprocal_total = 0

    for object_index in sample_indices:
        chunk_index, local_index, item_va = item_address(chunk_slots, object_index)
        counts = per_chunk[chunk_index]
        counts["attempted"] += 1
        if item_va is None:
            counts["chunk_unavailable"] += 1
            continue
        item_raw, item_result = read_exact(space, item_va, ITEM_STRIDE_CANDIDATE)
        if item_raw is None:
            counts["item_read_failed"] += 1
            if len(anomalies) < 16:
                anomalies.append(f"SAMPLE_ANOMALY index={object_index} itemStatus={item_result.status} itemVA=0x{item_va:X}")
            continue
        counts["item_read_ok"] += 1
        object_pointer = struct.unpack_from("<Q", item_raw, OBJECT_POINTER_OFFSET_CANDIDATE)[0]
        if object_pointer == 0:
            counts["null_object_pointer"] += 1
            continue
        object_status = classify(space, object_pointer)
        if object_status != "FILE_BACKED":
            counts["object_pointer_not_file_backed"] += 1
            if len(anomalies) < 16:
                anomalies.append(
                    f"SAMPLE_ANOMALY index={object_index} objectVA=0x{object_pointer:X} objectStatus={object_status}"
                )
            continue
        obj, object_result = decode_object_header(space, object_pointer)
        if obj is None:
            counts["object_header_read_failed"] += 1
            if len(anomalies) < 16:
                anomalies.append(
                    f"SAMPLE_ANOMALY index={object_index} objectVA=0x{object_pointer:X} headerStatus={object_result.status}"
                )
            continue
        counts["object_header_read_ok"] += 1
        if obj["internal_index"] != object_index:
            counts["internal_index_mismatch"] += 1
            if len(anomalies) < 16:
                anomalies.append(
                    f"SAMPLE_ANOMALY index={object_index} objectVA=0x{object_pointer:X} "
                    f"observedInternalIndex={obj['internal_index']}"
                )
            continue
        if obj["vtable_status"] != "FILE_BACKED" or obj["class_status"] != "FILE_BACKED":
            counts["index_match_but_class_or_vtable_unmapped"] += 1
            continue

        counts["reciprocal_valid"] += 1
        reciprocal_total += 1
        for offset in item_field_values:
            item_field_values[offset].append(struct.unpack_from("<I", item_raw, offset)[0])
        if len(examples[chunk_index]) < 4:
            examples[chunk_index].append((object_index, item_va, item_raw, object_pointer, obj))

    for chunk_index in sorted(per_chunk):
        counts = per_chunk[chunk_index]
        REPORT.append(
            f"CHUNK_SAMPLE_SUMMARY chunk={chunk_index} "
            + " ".join(f"{key}={counts[key]}" for key in (
                "attempted", "item_read_ok", "null_object_pointer", "object_pointer_not_file_backed",
                "object_header_read_failed", "object_header_read_ok", "internal_index_mismatch",
                "index_match_but_class_or_vtable_unmapped", "reciprocal_valid", "chunk_unavailable"
            ))
        )

    for chunk_index in sorted(examples):
        for object_index, item_va, item_raw, object_pointer, obj in examples[chunk_index]:
            words = struct.unpack("<6I", item_raw)
            REPORT.append(
                f"RECIPROCAL_SAMPLE chunk={chunk_index} index={object_index} "
                f"itemVA=0x{item_va:X} objectVA=0x{object_pointer:X} "
                f"itemU32=" + ",".join(f"0x{x:08X}" for x in words) +
                f" vtable=0x{obj['vtable']:X} flags=0x{obj['flags']:X} "
                f"class=0x{obj['class_private']:X} fnameRaw=0x{obj['fname0']:08X},0x{obj['fname1']:08X} "
                f"outer=0x{obj['outer']:X}"
            )

    for offset, values in item_field_values.items():
        counter = Counter(values)
        common = ",".join(f"0x{value:08X}:{count}" for value, count in counter.most_common(8))
        if not common:
            common = "NONE"
        REPORT.append(
            f"ITEM_RAW_FIELD offset=0x{offset:02X} validatedSamples={len(values)} "
            f"distinctValues={len(counter)} min={min(values) if values else 'NA'} "
            f"max={max(values) if values else 'NA'} mostCommon={common}"
        )

    for anomaly in anomalies:
        REPORT.append(anomaly)
    REPORT.append(f"ReciprocalObjectSamplesTotal={reciprocal_total}")
    REPORT.append(f"ChunksWithReciprocalSamples={sum(1 for counts in per_chunk.values() if counts['reciprocal_valid'])}")
    return reciprocal_total, per_chunk


def inspect_count_boundaries(space, chunk_slots, num_elements, max_elements):
    REPORT.append("")
    REPORT.append("COUNT CANDIDATE BOUNDARY CHECKS")
    indexes = []
    for index in (num_elements - 1, num_elements, num_elements + 1):
        if 0 <= index < max_elements:
            indexes.append(index)
    last_index_match = False
    for object_index in indexes:
        chunk_index, local_index, item_va = item_address(chunk_slots, object_index)
        if item_va is None:
            REPORT.append(
                f"COUNT_BOUNDARY index={object_index} active={int(object_index < num_elements)} "
                f"chunk={chunk_index} local={local_index} status=CHUNK_NOT_FILE_BACKED"
            )
            continue
        raw, result = read_exact(space, item_va, ITEM_STRIDE_CANDIDATE)
        if raw is None:
            REPORT.append(
                f"COUNT_BOUNDARY index={object_index} active={int(object_index < num_elements)} "
                f"itemVA=0x{item_va:X} status={result.status}"
            )
            continue
        object_pointer = struct.unpack_from("<Q", raw, 0)[0]
        ptr_status = classify(space, object_pointer)
        line = (
            f"COUNT_BOUNDARY index={object_index} active={int(object_index < num_elements)} "
            f"chunk={chunk_index} local={local_index} itemVA=0x{item_va:X} "
            f"objectVA=0x{object_pointer:X} objectStatus={ptr_status}"
        )
        if object_index < num_elements and ptr_status == "FILE_BACKED":
            obj, obj_result = decode_object_header(space, object_pointer)
            if obj is None:
                line += f" headerStatus={obj_result.status}"
            else:
                matched = obj["internal_index"] == object_index
                line += f" internalIndex={obj['internal_index']} indexMatch={int(matched)}"
                if object_index == num_elements - 1 and matched:
                    last_index_match = True
        elif object_index >= num_elements:
            line += " dereference=SKIPPED_OUTSIDE_COUNT_CANDIDATE"
        REPORT.append(line)
    return last_index_match


def inspect_preceding_window(space, address):
    REPORT.append("")
    REPORT.append("PRECEDING GLOBAL CANDIDATE WINDOW")
    start = address - 0x40
    raw, result = read_exact(space, start, 0x40)
    REPORT.append(f"PrecedingWindowVA=0x{start:X} status={result.status} bytes={len(result.data)}/64")
    if raw is None:
        return
    REPORT.append(f"PrecedingWindowRaw={raw.hex()}")
    for offset in range(0, 0x40, 8):
        value = struct.unpack_from("<Q", raw, offset)[0]
        REPORT.append(f"PRECEDING_QWORD va=0x{start + offset:X} value=0x{value:016X} target={classify(space, value)}")


def run():
    if not CORE.is_file():
        fail(f"Existing core not found: {CORE}")
    file_size = CORE.stat().st_size
    REPORT.append(f"CoreBytes={file_size}")
    if file_size != EXPECTED_CORE_BYTES:
        REPORT.append(f"WARNING: historical core size differs; expected={EXPECTED_CORE_BYTES} actual={file_size}")

    fd = os.open(CORE, os.O_RDONLY)
    try:
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed = core_reader.parse_core_segments(data, file_size)
            space = core_reader.CoreAddressSpace(data, parsed["segments"], file_size)
            images = discovery.find_main_image_slide(data, parsed["segments"])
            REPORT.extend([
                f"MachMagic=0x{parsed['header']['magic']:X}",
                f"CPUType=0x{parsed['header']['cpu']:X}",
                f"FileType={parsed['header']['filetype']}",
                f"SegmentCount={len(parsed['segments'])}",
                f"EmbeddedMainImageMatches={len(images)}",
            ])
            if len(images) != 1:
                fail(f"Expected exactly one embedded main image, found {len(images)}")
            _, image = images[0]
            runtime_address = PREFERRED_ARRAY_ADDRESS + image["slide"]
            REPORT.extend([
                f"EmbeddedImageFileOffset=0x{image['file_offset']:X}",
                f"EmbeddedImageRuntimeHeader=0x{image['runtime_header']:X}",
                f"EmbeddedImagePreferredText=0x{image['preferred_text']:X}",
                f"ComputedSlide=0x{image['slide']:X}",
                f"ComputedRuntimeArrayAddressCandidate=0x{runtime_address:X}",
                f"HistoricalRuntimeCandidateMatchesComputed={int(runtime_address == HISTORICAL_RUNTIME_ARRAY_ADDRESS)}",
            ])
            if runtime_address != HISTORICAL_RUNTIME_ARRAY_ADDRESS:
                fail("Computed runtime candidate differs from the previously validated candidate")

            header_raw, header_result = read_exact(space, runtime_address, 0x20)
            if header_raw is None:
                fail(f"Runtime array candidate read failed: {header_result.status}")
            objects_pointer, preallocated_pointer, max_elements, num_elements, max_chunks, num_chunks = struct.unpack(
                "<QQIIII", header_raw
            )
            REPORT.extend([
                f"ARRAY_HEADER_RAW={header_raw.hex()}",
                f"ObjectsPointerCandidate=0x{objects_pointer:X} status={classify(space, objects_pointer)}",
                f"PreAllocatedObjectsPointerRaw=0x{preallocated_pointer:X} status={classify(space, preallocated_pointer)}",
                f"MaxElementsCandidateRaw={max_elements}",
                f"NumElementsCandidateRaw={num_elements}",
                f"MaxChunksCandidateRaw={max_chunks}",
                f"NumChunksCandidateRaw={num_chunks}",
            ])
            if classify(space, objects_pointer) != "FILE_BACKED":
                fail("Objects pointer candidate is not file-backed")
            if not (0 < num_elements <= max_elements and 0 < num_chunks <= max_chunks <= CHUNK_TABLE_SLOT_COUNT):
                fail("Raw count/capacity values do not fit bounded validation limits")

            table_raw, table_result = read_exact(space, objects_pointer, CHUNK_TABLE_SLOT_COUNT * 8)
            if table_raw is None:
                fail(f"Chunk table read failed: {table_result.status}")
            chunk_slots = []
            for index in range(CHUNK_TABLE_SLOT_COUNT):
                pointer = struct.unpack_from("<Q", table_raw, index * 8)[0]
                status = classify(space, pointer)
                chunk_slots.append((pointer, status))
                REPORT.append(f"CHUNK_TABLE_SLOT index={index} pointer=0x{pointer:X} status={status}")

            expected_chunks = (num_elements + CHUNK_SIZE_CANDIDATE - 1) // CHUNK_SIZE_CANDIDATE
            expected_capacity = max_chunks * CHUNK_SIZE_CANDIDATE
            active_slots_ok = all(
                chunk_slots[index][1] == "FILE_BACKED"
                for index in range(min(num_chunks, CHUNK_TABLE_SLOT_COUNT))
            )
            active_slots_unique = len({chunk_slots[index][0] for index in range(num_chunks)}) == num_chunks
            shape_checks = {
                "MaxElementsEqualsMaxChunksTimesChunkSize": max_elements == expected_capacity,
                "NumChunksEqualsCeilingNumElementsOverChunkSize": num_chunks == expected_chunks,
                "NumElementsWithinMaxElements": num_elements <= max_elements,
                "AllCandidateActiveChunkSlotsFileBacked": active_slots_ok,
                "CandidateActiveChunkPointersUnique": active_slots_unique,
            }
            for name, ok in shape_checks.items():
                REPORT.append(f"ARRAY_SHAPE_CHECK {name}={int(ok)}")
            shape_consistent = all(shape_checks.values())
            REPORT.append(f"ArrayShapeArithmeticCandidate={'PASS' if shape_consistent else 'PARTIAL'}")

            inspect_preceding_window(space, runtime_address)

            REPORT.append("")
            REPORT.append("CONTROL UObject HEADER CROSS-CHECK")
            valid_controls = []
            for label, object_address, expected_index in CONTROL_OBJECTS:
                obj, result = decode_object_header(space, object_address)
                if obj is None:
                    REPORT.append(f"CONTROL_OBJECT label={label} status={result.status}")
                    continue
                matches = obj["internal_index"] == expected_index
                REPORT.append(
                    f"CONTROL_OBJECT label={label} VA=0x{object_address:X} "
                    f"internalIndex={obj['internal_index']} expected={expected_index} indexMatch={int(matches)} "
                    f"vtable=0x{obj['vtable']:X} vtableStatus={obj['vtable_status']} "
                    f"class=0x{obj['class_private']:X} classStatus={obj['class_status']} "
                    f"fnameRaw=0x{obj['fname0']:08X},0x{obj['fname1']:08X}"
                )
                if matches and obj["vtable_status"] == "FILE_BACKED" and obj["class_status"] == "FILE_BACKED":
                    valid_controls.append({"label": label, "address": object_address, "index": expected_index})
            REPORT.append(f"ControlObjectsValidated={len(valid_controls)}/{len(CONTROL_OBJECTS)}")

            control_item_results = validate_control_items(space, chunk_slots, valid_controls)
            sample_indices = make_sample_indices(num_elements, num_chunks, CONTROL_OBJECTS)
            reciprocal_total, per_chunk = inspect_bounded_samples(space, chunk_slots, sample_indices)
            last_index_match = inspect_count_boundaries(space, chunk_slots, num_elements, max_elements)

            REPORT.append("")
            REPORT.append("VALIDATION SUMMARY")
            REPORT.append(f"ControlItemPointerMatches={sum(control_item_results)}/{len(CONTROL_OBJECTS)}")
            REPORT.append(f"ReciprocalObjectSamplesTotal={reciprocal_total}")
            REPORT.append(f"ChunksWithReciprocalSamples={sum(1 for counts in per_chunk.values() if counts['reciprocal_valid'])}")
            REPORT.append(f"LastAllocatedIndexInternalIndexMatch={int(last_index_match)}")
            REPORT.append(f"ArrayShapeArithmeticCandidate={'PASS' if shape_consistent else 'PARTIAL'}")
            if shape_consistent and last_index_match:
                count_status = "STRUCTURAL_ARITHMETIC_PLUS_LAST_INDEX_MATCH"
            elif shape_consistent:
                count_status = "STRUCTURAL_ARITHMETIC_ONLY"
            else:
                count_status = "INCONCLUSIVE"
            REPORT.append(f"COUNT_CANDIDATE_STATUS={count_status}")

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
            ])
            if (
                len(valid_controls) == len(CONTROL_OBJECTS)
                and all(control_item_results)
                and reciprocal_total >= len(CONTROL_OBJECTS)
                and sum(1 for counts in per_chunk.values() if counts["reciprocal_valid"]) >= min(num_chunks, 4)
            ):
                REPORT.append("GUOBJECTARRAY_ITEM_VALIDATION_STATUS=RECIPROCAL_MULTI_CHUNK_VALIDATION")
            else:
                REPORT.append("GUOBJECTARRAY_ITEM_VALIDATION_STATUS=PARTIAL")
    finally:
        os.close(fd)

    report_text = "\n".join(REPORT) + "\n"
    OUTPUT.write_text(report_text, encoding="utf-8")
    print(report_text, end="")
    print(f"REPORT_PATH={OUTPUT}")
    try:
        result = subprocess.run(["/usr/bin/pbcopy"], input=report_text, text=True, capture_output=True, check=False)
        print(f"CLIPBOARD_STATUS=EXIT_{result.returncode}")
    except Exception as exc:
        print(f"CLIPBOARD_STATUS=ERROR_{type(exc).__name__}")


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        failed_report = "\n".join(REPORT + [
            "GUOBJECTARRAY_ITEM_VALIDATION_STATUS=FAILED",
            f"REASON={type(exc).__name__}: {exc}",
            "TRACEBACK:",
            traceback.format_exc().rstrip(),
            "CoreModified=NO",
            "NewCoreCapture=NO",
            "ProcessAttached=NO",
            "LiveMemoryRead=NO",
            "GameMemoryWritten=NO",
            "IDAChanged=NO",
        ]) + "\n"
        try:
            OUTPUT.write_text(failed_report, encoding="utf-8")
        except Exception:
            pass
        print(failed_report, file=sys.stderr, end="")
        print(f"REPORT_PATH={OUTPUT}", file=sys.stderr)
        try:
            result = subprocess.run(["/usr/bin/pbcopy"], input=failed_report, text=True, capture_output=True, check=False)
            print(f"CLIPBOARD_STATUS=EXIT_{result.returncode}", file=sys.stderr)
        except Exception:
            pass
        raise SystemExit(1)
