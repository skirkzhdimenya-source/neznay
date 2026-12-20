#!/usr/bin/env python3
import mmap
import os
import struct
import subprocess
import sys
import traceback
from collections import Counter
from pathlib import Path

import core_address_space_probe as core_reader
import guobjectarray_discovery_probe as discovery

CORE = Path.home() / "sp.multikey.core"
OUTPUT = Path("/tmp/SilverPalace_UObject_Name_Class_Sample_Probe.txt")
EXPECTED_CORE_BYTES = 11_733_532_672
PREFERRED_ARRAY_ADDRESS = 0x10D535EB8
HISTORICAL_RUNTIME_ARRAY_ADDRESS = 0x10DA05EB8
NAME_REGISTRY = 0x10D6BDE00
ALLOCATOR = NAME_REGISTRY + 0xC0
BLOCKS_OFFSET = 0x10
CHUNK_SIZE = 65_536
ITEM_STRIDE = 0x18
MAX_CHUNKS = 16
SAMPLES_PER_CHUNK = 32
NAME_BLOCK_BYTES = 0x20000
MAX_NAME_LENGTH = 0x3FF
CONTROL_OBJECTS = (
    ("MapType1", 0x7849BA590, 372937, 373074, "SPMapStatus"),
    ("MapType2", 0x786B23850, 290643, 373074, "SPMapStatus"),
    ("MapType3", 0x7692CD190, 291017, 373074, "SPMapStatus"),
    ("UnconfiguredMapType0", 0x788B10B50, 45911, 1711570, "Default__SPMapStatus"),
)
REPORT = [
    "SILVER PALACE UObject NAME + CLASS SAMPLE PROBE",
    "===============================================",
    "Purpose: resolve actual sampled UObject names and ClassPrivate-object names through the validated FNameEntryId mapping.",
    "Scope: 32 evenly spaced item indices per active chunk, plus the four known control objects.",
    "FName word +0x00 is resolved as the entry ID; the following FName word is preserved raw and is NOT interpreted.",
    "Object names are base FNameEntry strings only; no numeric suffix is synthesized.",
    "Mode: existing core only, read-only mmap; no capture, process attach, live memory, game write or IDA operation.",
]


def fail(message):
    raise RuntimeError(message)


def read_exact(space, address, size):
    result = space.read(address, size)
    if result.status != "OK" or len(result.data) != size:
        return None, result
    return result.data, result


def pointer_status(space, value):
    if value == 0:
        return "NULL"
    status, _ = space.classify(value)
    return status


def decode_name(space, entry_id, block_pointers, current_block, current_cursor, cache):
    if entry_id in cache:
        return cache[entry_id]

    block_index = entry_id >> 16
    offset_units = entry_id & 0xFFFF
    offset_bytes = offset_units * 2
    result = {
        "entry_id": entry_id,
        "block": block_index,
        "offset_units": offset_units,
        "offset_bytes": offset_bytes,
        "status": "UNRESOLVED",
        "text": "",
        "wide": None,
        "length": None,
    }

    if block_index > current_block or block_index >= len(block_pointers):
        result["status"] = "BLOCK_GT_CURRENT"
        cache[entry_id] = result
        return result

    block_pointer = block_pointers[block_index]
    result["block_pointer"] = block_pointer
    if pointer_status(space, block_pointer) != "FILE_BACKED":
        result["status"] = "BLOCK_NOT_FILE_BACKED"
        cache[entry_id] = result
        return result

    if offset_bytes + 2 > NAME_BLOCK_BYTES:
        result["status"] = "HEADER_OUTSIDE_BLOCK_ENCODING_RANGE"
        cache[entry_id] = result
        return result
    if block_index == current_block and offset_bytes >= current_cursor:
        result["status"] = "AT_OR_AFTER_CURRENT_CURSOR"
        cache[entry_id] = result
        return result

    header_raw, header_read = read_exact(space, block_pointer + offset_bytes, 2)
    if header_raw is None:
        result["status"] = "HEADER_" + header_read.status
        cache[entry_id] = result
        return result

    header = struct.unpack("<H", header_raw)[0]
    wide = bool(header & 1)
    length = header >> 6
    result.update({"header": header, "wide": wide, "length": length})
    if length <= 0 or length > MAX_NAME_LENGTH:
        result["status"] = "INVALID_LENGTH"
        cache[entry_id] = result
        return result

    payload_size = length * (2 if wide else 1)
    entry_end = offset_bytes + 2 + payload_size
    if entry_end > NAME_BLOCK_BYTES:
        result["status"] = "ENTRY_OVERRUN_BLOCK_ENCODING_RANGE"
        cache[entry_id] = result
        return result
    if block_index == current_block and entry_end > current_cursor:
        result["status"] = "ENTRY_OVERRUN_CURRENT_CURSOR"
        cache[entry_id] = result
        return result

    payload_raw, payload_read = read_exact(space, block_pointer + offset_bytes + 2, payload_size)
    if payload_raw is None:
        result["status"] = "PAYLOAD_" + payload_read.status
        cache[entry_id] = result
        return result

    try:
        text_value = payload_raw.decode("utf-16le" if wide else "utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        result["status"] = "DECODE_ERROR"
        result["decode_error"] = str(exc)
        result["raw"] = (header_raw + payload_raw).hex()
        cache[entry_id] = result
        return result

    result.update({
        "status": "OK",
        "text": text_value,
        "printable": all(ch.isprintable() or ch in "\t\r\n" for ch in text_value),
        "raw": (header_raw + payload_raw).hex(),
        "next_offset": (entry_end + 1) & ~1,
    })
    cache[entry_id] = result
    return result


def decode_object_header(space, address):
    raw, result = read_exact(space, address, 0x28)
    if raw is None:
        return None, result
    value = {
        "raw": raw,
        "vtable": struct.unpack_from("<Q", raw, 0x00)[0],
        "object_flags": struct.unpack_from("<I", raw, 0x08)[0],
        "internal_index": struct.unpack_from("<i", raw, 0x0C)[0],
        "class_private": struct.unpack_from("<Q", raw, 0x10)[0],
        "fname_id": struct.unpack_from("<I", raw, 0x18)[0],
        "fname_word1_raw": struct.unpack_from("<I", raw, 0x1C)[0],
        "outer": struct.unpack_from("<Q", raw, 0x20)[0],
    }
    value["vtable_status"] = pointer_status(space, value["vtable"])
    value["class_status"] = pointer_status(space, value["class_private"])
    value["outer_status"] = pointer_status(space, value["outer"])
    return value, result


def build_sample_indices(num_elements, num_chunks):
    selected = set()
    for chunk_index in range(num_chunks):
        start = chunk_index * CHUNK_SIZE
        active_count = min(CHUNK_SIZE, num_elements - start)
        if active_count <= 0:
            continue
        for sample_index in range(SAMPLES_PER_CHUNK):
            local_index = (sample_index * (active_count - 1)) // (SAMPLES_PER_CHUNK - 1)
            selected.add(start + local_index)
    for _, _, object_index, _, _ in CONTROL_OBJECTS:
        selected.add(object_index)
    return sorted(selected)


def run():
    if not CORE.is_file():
        fail(f"Existing core not found: {CORE}")
    file_size = CORE.stat().st_size
    REPORT.extend([f"Core={CORE}", f"CoreBytes={file_size}"])
    if file_size != EXPECTED_CORE_BYTES:
        fail(f"Core size mismatch: expected={EXPECTED_CORE_BYTES} actual={file_size}; refusing to use a different snapshot")

    fd = os.open(CORE, os.O_RDONLY)
    try:
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed = core_reader.parse_core_segments(data, file_size)
            space = core_reader.CoreAddressSpace(data, parsed["segments"], file_size)
            images = discovery.find_main_image_slide(data, parsed["segments"])
            REPORT.extend([
                f"MachFileType={parsed['header']['filetype']}",
                f"MachCPUType=0x{parsed['header']['cpu']:X}",
                f"SegmentCount={len(parsed['segments'])}",
                f"EmbeddedMainImageMatches={len(images)}",
            ])
            if len(images) != 1:
                fail(f"Expected exactly one embedded main image, found {len(images)}")
            _, image = images[0]
            slide = image["slide"]
            runtime_array = PREFERRED_ARRAY_ADDRESS + slide
            REPORT.extend([
                f"EmbeddedImageRuntimeHeader=0x{image['runtime_header']:X}",
                f"EmbeddedImagePreferredText=0x{image['preferred_text']:X}",
                f"ComputedSlide=0x{slide:X}",
                f"RuntimeArrayAddress=0x{runtime_array:X}",
            ])
            if runtime_array != HISTORICAL_RUNTIME_ARRAY_ADDRESS:
                fail("Computed runtime array address differs from the previously validated snapshot")

            array_raw, array_read = read_exact(space, runtime_array, 0x20)
            if array_raw is None:
                fail(f"Array header read failed: {array_read.status}")
            objects_pointer, preallocated, max_elements, num_elements, max_chunks, num_chunks = struct.unpack("<QQIIII", array_raw)
            expected_array = (0x78B3777B0, 0, 1_048_576, 379_591, 16, 6)
            actual_array = (objects_pointer, preallocated, max_elements, num_elements, max_chunks, num_chunks)
            REPORT.append("ARRAY_HEADER=" + ",".join(f"0x{x:X}" for x in actual_array))
            if actual_array != expected_array:
                fail(f"Array header differs from the validated snapshot: {actual_array!r}")

            chunk_table_raw, chunk_table_read = read_exact(space, objects_pointer, MAX_CHUNKS * 8)
            if chunk_table_raw is None:
                fail(f"Chunk pointer table read failed: {chunk_table_read.status}")
            chunk_pointers = []
            for index in range(MAX_CHUNKS):
                pointer = struct.unpack_from("<Q", chunk_table_raw, index * 8)[0]
                status = pointer_status(space, pointer)
                REPORT.append(f"CHUNK index={index} pointer=0x{pointer:X} status={status}")
                chunk_pointers.append(pointer)
                if index < num_chunks and status != "FILE_BACKED":
                    fail(f"Active object chunk {index} is not file-backed: {status}")
                if index >= num_chunks and pointer != 0:
                    fail(f"Inactive object chunk slot {index} is unexpectedly non-null")
            if len(set(chunk_pointers[:num_chunks])) != num_chunks:
                fail("Active object chunk pointers are not unique")

            allocator_raw, allocator_read = read_exact(space, ALLOCATOR, 0x20)
            if allocator_raw is None:
                fail(f"Name allocator header read failed: {allocator_read.status}")
            current_block = struct.unpack_from("<I", allocator_raw, 8)[0]
            current_cursor = struct.unpack_from("<I", allocator_raw, 12)[0]
            if (current_block, current_cursor) != (174, 0x9348):
                fail(f"Name allocator state differs from the validated snapshot: block={current_block} cursor=0x{current_cursor:X}")
            REPORT.extend([
                f"NameRegistryVA=0x{NAME_REGISTRY:X}",
                f"AllocatorVA=0x{ALLOCATOR:X}",
                f"CurrentBlock={current_block}",
                f"CurrentByteCursor=0x{current_cursor:X}",
            ])

            name_block_pointers = []
            for block_index in range(current_block + 1):
                slot_raw, slot_read = read_exact(space, ALLOCATOR + BLOCKS_OFFSET + block_index * 8, 8)
                if slot_raw is None:
                    fail(f"Name block slot {block_index} read failed: {slot_read.status}")
                pointer = struct.unpack("<Q", slot_raw)[0]
                status = pointer_status(space, pointer)
                if status != "FILE_BACKED":
                    fail(f"Name block slot {block_index} is not file-backed: 0x{pointer:X} {status}")
                name_block_pointers.append(pointer)
            if len(set(name_block_pointers)) != current_block + 1:
                fail("Name block pointers are not unique")
            REPORT.append(f"NameBlocksInitialized={len(name_block_pointers)} unique=1")
            lookahead_nonzero = []
            for block_index in range(current_block + 1, current_block + 9):
                slot_raw, slot_read = read_exact(space, ALLOCATOR + BLOCKS_OFFSET + block_index * 8, 8)
                if slot_raw is None:
                    fail(f"Name block look-ahead slot {block_index} read failed: {slot_read.status}")
                pointer = struct.unpack("<Q", slot_raw)[0]
                if pointer != 0:
                    lookahead_nonzero.append((block_index, pointer, pointer_status(space, pointer)))
            REPORT.append(f"NameBlockLookaheadNonzero={len(lookahead_nonzero)} values={lookahead_nonzero!r}")
            if lookahead_nonzero:
                fail("Name block look-ahead slots after CurrentBlock are no longer all NULL")

            name_cache = {}
            known_checks = (
                (373074, "SPMapStatus"),
                (1711570, "Default__SPMapStatus"),
            )
            REPORT.append("")
            REPORT.append("KNOWN FNAME ENTRY CROSS-CHECKS")
            for entry_id, expected_text in known_checks:
                decoded = decode_name(space, entry_id, name_block_pointers, current_block, current_cursor, name_cache)
                REPORT.append(
                    f"KNOWN_NAME id={entry_id} hex=0x{entry_id:08X} expected={expected_text!r} "
                    f"status={decoded['status']} actual={decoded.get('text', '')!r} match={int(decoded['status'] == 'OK' and decoded.get('text') == expected_text)}"
                )
                if decoded["status"] != "OK" or decoded.get("text") != expected_text:
                    fail(f"Known FName entry {entry_id} failed exact cross-check")

            sample_indices = build_sample_indices(num_elements, num_chunks)
            if len(sample_indices) > 256:
                fail(f"Sample count exceeds safety cap: {len(sample_indices)}")
            REPORT.extend(["", "SAMPLED OBJECT NAME + CLASS RECORDS", f"SampleIndices={len(sample_indices)}", ""])

            counts = Counter()
            unique_name_ids = set()
            unique_class_ids = set()
            unique_object_names = set()
            unique_class_names = set()
            control_results = {}
            class_header_cache = {}

            for object_index in sample_indices:
                chunk_index = object_index // CHUNK_SIZE
                local_index = object_index % CHUNK_SIZE
                item_va = chunk_pointers[chunk_index] + local_index * ITEM_STRIDE
                item_raw, item_read = read_exact(space, item_va, ITEM_STRIDE)
                if item_raw is None:
                    counts["item_read_failed"] += 1
                    REPORT.append(f"SAMPLE index={object_index} status=ITEM_{item_read.status} itemVA=0x{item_va:X}")
                    continue

                object_pointer = struct.unpack_from("<Q", item_raw, 0)[0]
                if object_pointer == 0:
                    counts["null_item"] += 1
                    REPORT.append(f"SAMPLE index={object_index} status=NULL_ITEM itemVA=0x{item_va:X}")
                    continue
                if pointer_status(space, object_pointer) != "FILE_BACKED":
                    counts["object_pointer_not_file_backed"] += 1
                    REPORT.append(f"SAMPLE index={object_index} status=OBJECT_POINTER_NOT_FILE_BACKED objectVA=0x{object_pointer:X}")
                    continue

                obj, obj_read = decode_object_header(space, object_pointer)
                if obj is None:
                    counts["object_header_read_failed"] += 1
                    REPORT.append(f"SAMPLE index={object_index} status=OBJECT_HEADER_{obj_read.status} objectVA=0x{object_pointer:X}")
                    continue
                if obj["internal_index"] != object_index:
                    counts["internal_index_mismatch"] += 1
                    REPORT.append(
                        f"SAMPLE index={object_index} status=INTERNAL_INDEX_MISMATCH objectVA=0x{object_pointer:X} observed={obj['internal_index']}"
                    )
                    continue
                if obj["vtable_status"] != "FILE_BACKED" or obj["class_status"] != "FILE_BACKED":
                    counts["object_metadata_pointer_invalid"] += 1
                    REPORT.append(
                        f"SAMPLE index={object_index} status=OBJECT_METADATA_POINTER_INVALID "
                        f"vtable={obj['vtable_status']} class={obj['class_status']}"
                    )
                    continue

                counts["reciprocal_objects"] += 1
                unique_name_ids.add(obj["fname_id"])
                object_name = decode_name(space, obj["fname_id"], name_block_pointers, current_block, current_cursor, name_cache)
                if object_name["status"] == "OK":
                    counts["object_names_decoded"] += 1
                    unique_object_names.add(object_name["text"])
                else:
                    counts["object_name_decode_failed"] += 1

                class_pointer = obj["class_private"]
                if class_pointer not in class_header_cache:
                    class_obj, class_read = decode_object_header(space, class_pointer)
                    if class_obj is None:
                        class_header_cache[class_pointer] = {"status": "HEADER_" + class_read.status}
                    else:
                        class_index = class_obj["internal_index"]
                        if 0 <= class_index < num_elements:
                            class_chunk = class_index // CHUNK_SIZE
                            class_local = class_index % CHUNK_SIZE
                            class_item_va = chunk_pointers[class_chunk] + class_local * ITEM_STRIDE
                            class_item_raw, class_item_read = read_exact(space, class_item_va, 8)
                            class_registry_match = (
                                class_item_raw is not None
                                and struct.unpack("<Q", class_item_raw)[0] == class_pointer
                            )
                            class_obj["registry_match"] = class_registry_match
                            class_obj["registry_item_va"] = class_item_va
                            class_obj["registry_item_status"] = class_item_read.status
                        else:
                            class_obj["registry_match"] = False
                            class_obj["registry_item_va"] = 0
                            class_obj["registry_item_status"] = "CLASS_INDEX_OUT_OF_RANGE"
                        class_header_cache[class_pointer] = class_obj
                class_obj = class_header_cache[class_pointer]
                if "status" in class_obj:
                    counts["class_header_read_failed"] += 1
                    REPORT.append(
                        f"OBJECT index={object_index} objectVA=0x{object_pointer:X} "
                        f"nameStatus={object_name['status']} classVA=0x{class_pointer:X} classStatus={class_obj['status']}"
                    )
                    continue
                if (
                    not class_obj["registry_match"]
                    or class_obj["vtable_status"] != "FILE_BACKED"
                    or class_obj["class_status"] != "FILE_BACKED"
                ):
                    counts["class_registry_validation_failed"] += 1
                else:
                    counts["class_registry_valid"] += 1

                unique_class_ids.add(class_obj["fname_id"])
                class_name = decode_name(space, class_obj["fname_id"], name_block_pointers, current_block, current_cursor, name_cache)
                if class_name["status"] == "OK":
                    counts["class_names_decoded"] += 1
                    unique_class_names.add(class_name["text"])
                else:
                    counts["class_name_decode_failed"] += 1

                row_status = (
                    "OK"
                    if object_name["status"] == "OK"
                    and class_name["status"] == "OK"
                    and class_obj["registry_match"]
                    and class_obj["vtable_status"] == "FILE_BACKED"
                    and class_obj["class_status"] == "FILE_BACKED"
                    else "PARTIAL"
                )
                REPORT.append(
                    f"OBJECT index={object_index} chunk={chunk_index} local={local_index} "
                    f"objectVA=0x{object_pointer:X} internalIndex={obj['internal_index']} "
                    f"nameID=0x{obj['fname_id']:08X} nameWord1Raw=0x{obj['fname_word1_raw']:08X} "
                    f"objectNameStatus={object_name['status']} objectName={object_name.get('text', '')!r} "
                    f"classVA=0x{class_pointer:X} classInternalIndex={class_obj['internal_index']} "
                    f"classRegistryMatch={int(class_obj['registry_match'])} classRegistryItemVA=0x{class_obj['registry_item_va']:X} "
                    f"classNameID=0x{class_obj['fname_id']:08X} classNameWord1Raw=0x{class_obj['fname_word1_raw']:08X} "
                    f"classNameStatus={class_name['status']} className={class_name.get('text', '')!r} "
                    f"outerVA=0x{obj['outer']:X} rowStatus={row_status}"
                )

                for label, expected_va, expected_index, expected_name_id, expected_name in CONTROL_OBJECTS:
                    if object_index == expected_index:
                        control_results[label] = (
                            object_pointer == expected_va
                            and obj["fname_id"] == expected_name_id
                            and object_name["status"] == "OK"
                            and object_name.get("text") == expected_name
                        )

            REPORT.extend(["", "SUMMARY"])
            for key in sorted(counts):
                REPORT.append(f"{key}={counts[key]}")
            REPORT.extend([
                f"UniqueObjectNameIDs={len(unique_name_ids)}",
                f"UniqueClassNameIDs={len(unique_class_ids)}",
                f"UniqueDecodedObjectNames={len(unique_object_names)}",
                f"UniqueDecodedClassNames={len(unique_class_names)}",
                f"KnownControlObjectsVerified={sum(control_results.values())}/{len(CONTROL_OBJECTS)}",
                "SampleStrategy=32 evenly spaced indices per active chunk plus four control indices",
                "FNameEntryIdFormula=block=entry_id>>16; byte_offset=(entry_id&0xFFFF)*2",
                "FNameBaseNameOnly=YES",
                "FNameSecondWordInterpretation=NONE_RAW_ONLY",
                "FullRegistryEnumeration=NO",
                "CoreAccess=read-only",
                "CoreModified=NO",
                "NewCoreCapture=NO",
                "ProcessAttached=NO",
                "LiveMemoryRead=NO",
                "GameMemoryWritten=NO",
                "IDAChanged=NO",
                f"ReadRequests={space.read_requests}",
                f"ReadSuccesses={space.read_successes}",
                f"ReadFailures={space.read_failures}",
                f"BytesReturned={space.bytes_returned}",
            ])
            expected_rows = len(sample_indices) - counts["null_item"]
            successful_rows = sum(1 for line in REPORT if line.startswith("OBJECT ") and "rowStatus=OK" in line)
            if control_results and sum(control_results.values()) == len(CONTROL_OBJECTS) and successful_rows >= max(1, int(expected_rows * 0.80)):
                REPORT.append("UOBJECT_NAME_CLASS_SAMPLE_STATUS=VALIDATED_SAMPLE")
            else:
                REPORT.append("UOBJECT_NAME_CLASS_SAMPLE_STATUS=PARTIAL_REVIEW_REQUIRED")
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
        failure_text = "\n".join(REPORT + [
            "UOBJECT_NAME_CLASS_SAMPLE_STATUS=FAILED",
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
        ]) + "\n"
        try:
            OUTPUT.write_text(failure_text, encoding="utf-8")
        except Exception:
            pass
        print(failure_text, file=sys.stderr, end="")
        print(f"REPORT_PATH={OUTPUT}", file=sys.stderr)
        try:
            subprocess.run(["/usr/bin/pbcopy"], input=failure_text, text=True, capture_output=True, check=False)
        except Exception:
            pass
        raise SystemExit(1)
