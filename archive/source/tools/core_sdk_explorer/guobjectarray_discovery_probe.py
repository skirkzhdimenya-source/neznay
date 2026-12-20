#!/usr/bin/env python3
import mmap
import os
import struct
import subprocess
import sys
import traceback
from pathlib import Path

import core_address_space_probe as core_reader

CORE = core_reader.CORE
OUTPUT = Path("/tmp/SilverPalace_GUObjectArray_Discovery_Probe.txt")
PREFERRED_IMAGE_BASE = 0x100000000
PREFERRED_CHUNK_TABLE_CANDIDATE = 0x10D535EB8
HISTORICAL_RUNTIME_CHUNK_TABLE_CANDIDATE = 0x10DA05EB8
HISTORICAL_OBJECT_TABLE_CANDIDATE = 0x78B3777B0
HISTORICAL_OBJECT_COUNT = 379591
HISTORICAL_CHUNK_COUNT = 6
IMAGE_SEARCH_LIMIT = 16 * 1024 * 1024
ROOT_WINDOW_SIZE = 0x100
TABLE_SLOT_SAMPLE_COUNT = 12
MAX_TABLE_CANDIDATES = 96
MAX_SHAPE_CANDIDATES_FOR_MATCH = 16
CHUNK_SIZE_CANDIDATES = (32768, 65536, 131072)
ITEM_STRIDE_CANDIDATES = (8, 16, 24, 32, 40, 48, 56, 64)
ITEM_POINTER_OFFSETS = (0, 8, 16, 24)

CONTROL_OBJECTS = (
    ("MapType1", 0x7849BA590, 372937),
    ("MapType2", 0x786B23850, 290643),
    ("MapType3", 0x7692CD190, 291017),
    ("UnconfiguredMapType0", 0x788B10B50, 45911),
)

REPORT = [
    "SILVER PALACE GUOBJECTARRAY DISCOVERY PROBE",
    "===========================================",
    "Purpose: bounded CP3 discovery; separate candidate global slot, object-array table, chunks, items and UObjects.",
    "No assumed FUObjectArray offsets, chunk size, FUObjectItem stride or item pointer offset.",
    "Only candidate chunk sizes/strides are tested against known UObject InternalIndex values.",
    "Mode: existing core, read-only mmap; no process attach, live memory, game write or IDA operation.",
    f"Core={CORE}",
    f"HistoricalObjectTableCandidate=0x{HISTORICAL_OBJECT_TABLE_CANDIDATE:X}",
    f"PreferredChunkTableCandidate=0x{PREFERRED_CHUNK_TABLE_CANDIDATE:X}",
    f"HistoricalRuntimeChunkTableCandidate=0x{HISTORICAL_RUNTIME_CHUNK_TABLE_CANDIDATE:X}",
    f"HistoricalObjectCountCandidate={HISTORICAL_OBJECT_COUNT}",
    f"HistoricalChunkCountCandidate={HISTORICAL_CHUNK_COUNT}",
]


def fail(message):
    raise RuntimeError(message)


def parse_embedded_image_header(data, core_segment, file_offset):
    if file_offset < core_segment.fileoff:
        return None
    if file_offset + core_reader.MACH_HEADER_64.size > core_segment.fileoff + core_segment.filesize:
        return None

    try:
        header = core_reader.MACH_HEADER_64.unpack_from(data, file_offset)
    except (ValueError, struct.error):
        return None

    magic, cpu, subtype, filetype, ncmds, sizeofcmds, flags, reserved = header
    if magic != core_reader.MH_MAGIC_64 or cpu != core_reader.CPU_TYPE_ARM64 or filetype != 2:
        return None
    if ncmds <= 0 or ncmds > core_reader.MAX_LOAD_COMMANDS:
        return None
    if sizeofcmds <= 0 or sizeofcmds > core_reader.MAX_LOAD_COMMAND_BYTES:
        return None

    commands_start = file_offset + core_reader.MACH_HEADER_64.size
    commands_end = commands_start + sizeofcmds
    if commands_end > core_segment.fileoff + core_segment.filesize:
        return None

    cursor = commands_start
    text_vmaddr = None
    for _ in range(ncmds):
        if cursor + core_reader.LOAD_COMMAND.size > commands_end:
            return None
        cmd, cmdsize = core_reader.LOAD_COMMAND.unpack_from(data, cursor)
        if cmdsize < core_reader.LOAD_COMMAND.size or cursor + cmdsize > commands_end:
            return None
        if cmd == core_reader.LC_SEGMENT_64:
            if cmdsize < core_reader.SEGMENT_COMMAND_64.size:
                return None
            raw = core_reader.SEGMENT_COMMAND_64.unpack_from(data, cursor)
            segment_name = raw[2].split(b"\0", 1)[0].decode("ascii", errors="replace")
            if segment_name == "__TEXT":
                if text_vmaddr is not None:
                    return None
                text_vmaddr = raw[3]
        cursor += cmdsize

    if cursor != commands_end or text_vmaddr is None:
        return None

    runtime_header = core_segment.vmaddr + (file_offset - core_segment.fileoff)
    return {
        "file_offset": file_offset,
        "runtime_header": runtime_header,
        "preferred_text": text_vmaddr,
        "slide": runtime_header - text_vmaddr,
    }


def find_main_image_slide(data, segments):
    magic = struct.pack("<I", core_reader.MH_MAGIC_64)
    found = {}
    for seg in segments:
        if not (seg.initprot & 0x4) or seg.filesize < core_reader.MACH_HEADER_64.size:
            continue
        search_end = min(
            seg.fileoff + seg.filesize,
            seg.fileoff + IMAGE_SEARCH_LIMIT,
        )
        cursor = seg.fileoff
        while cursor < search_end:
            hit = data.find(magic, cursor, search_end)
            if hit < 0:
                break
            image = parse_embedded_image_header(data, seg, hit)
            if image and image["preferred_text"] == PREFERRED_IMAGE_BASE:
                found[(image["runtime_header"], image["preferred_text"])] = (seg, image)
            cursor = hit + 4
    return list(found.values())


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


def add_candidate(candidates, address, reason):
    if address <= 0 or address > 0xFFFFFFFFFFFFFFFF or address % 8:
        return
    if address not in candidates:
        if len(candidates) >= MAX_TABLE_CANDIDATES:
            return
        candidates[address] = []
    if reason not in candidates[address]:
        candidates[address].append(reason)


def inspect_root(space, label, address, table_candidates):
    REPORT.append("")
    REPORT.append(f"ROOT label={label} VA=0x{address:X}")
    raw, result = read_exact(space, address, ROOT_WINDOW_SIZE)
    REPORT.append(f"  ReadStatus={result.status} Bytes={len(result.data)}/{ROOT_WINDOW_SIZE}")
    if raw is None:
        REPORT.append(f"  FailureVA=0x{result.failure_address:X} Detail={result.detail}")
        return

    add_candidate(table_candidates, address, f"root:{label}")
    for offset in range(0, 0x80, 8):
        add_candidate(table_candidates, address + offset, f"embedded-root-window:{label}+0x{offset:X}")

    for offset in range(0, ROOT_WINDOW_SIZE, 8):
        value = struct.unpack_from("<Q", raw, offset)[0]
        status = pointer_status(space, value)
        REPORT.append(
            f"  QWORD offset=0x{offset:02X} value=0x{value:016X} target={status}"
        )
        if value and status == "FILE_BACKED":
            add_candidate(table_candidates, value, f"qword-target:{label}+0x{offset:X}")

    for offset in range(0, 0x40, 4):
        value = struct.unpack_from("<I", raw, offset)[0]
        REPORT.append(f"  U32 offset=0x{offset:02X} value=0x{value:08X}")

    sampled = 0
    seen = set()
    for offset in range(0, ROOT_WINDOW_SIZE, 8):
        value = struct.unpack_from("<Q", raw, offset)[0]
        if value == 0 or value in seen or pointer_status(space, value) != "FILE_BACKED":
            continue
        seen.add(value)
        target_raw, target_result = read_exact(space, value, 0x30)
        REPORT.append(
            f"  TARGET_SAMPLE source_offset=0x{offset:X} target=0x{value:X} "
            f"status={target_result.status} bytes={len(target_result.data)}/48"
        )
        if target_raw is not None:
            words = struct.unpack_from("<6Q", target_raw, 0)
            REPORT.append("    QWORDS=" + ",".join(f"0x{x:X}" for x in words))
        sampled += 1
        if sampled >= 8:
            break


def inspect_table_candidate(space, address, reasons):
    raw, result = read_exact(space, address, TABLE_SLOT_SAMPLE_COUNT * 8)
    if raw is None:
        return None
    slots = []
    nonzero = 0
    mapped = 0
    unique = set()
    for index in range(TABLE_SLOT_SAMPLE_COUNT):
        value = struct.unpack_from("<Q", raw, index * 8)[0]
        status = pointer_status(space, value)
        slots.append((value, status))
        if value:
            nonzero += 1
            unique.add(value)
        if status == "FILE_BACKED":
            mapped += 1
    return {
        "address": address,
        "reasons": reasons,
        "slots": slots,
        "nonzero": nonzero,
        "mapped": mapped,
        "unique": len(unique),
    }


def validate_control_objects(space):
    valid = []
    REPORT.append("")
    REPORT.append("CONTROL UObject SAMPLES")
    REPORT.append("FieldOffsets: VTable=0x00 ObjectFlags=0x08 InternalIndex=0x0C ClassPrivate=0x10 FName=0x18 Outer=0x20")
    for label, address, expected_index in CONTROL_OBJECTS:
        raw, result = read_exact(space, address, 0x28)
        if raw is None:
            REPORT.append(
                f"CONTROL_OBJECT label={label} VA=0x{address:X} status={result.status} "
                f"bytes={len(result.data)}/40 failureVA=0x{result.failure_address:X}"
            )
            continue
        vtable = struct.unpack_from("<Q", raw, 0x00)[0]
        object_flags = struct.unpack_from("<I", raw, 0x08)[0]
        internal_index = struct.unpack_from("<i", raw, 0x0C)[0]
        class_private = struct.unpack_from("<Q", raw, 0x10)[0]
        fname_word0 = struct.unpack_from("<I", raw, 0x18)[0]
        fname_word1_raw = struct.unpack_from("<I", raw, 0x1C)[0]
        outer = struct.unpack_from("<Q", raw, 0x20)[0]
        match = internal_index == expected_index
        REPORT.append(
            f"CONTROL_OBJECT label={label} VA=0x{address:X} "
            f"VTable=0x{vtable:X} ClassPrivate=0x{class_private:X} "
            f"ObjectFlags=0x{object_flags:X} InternalIndex={internal_index} "
            f"ExpectedInternalIndex={expected_index} IndexMatch={int(match)} "
            f"FNameWord0=0x{fname_word0:08X} FNameWord1Raw=0x{fname_word1_raw:08X} "
            f"Outer=0x{outer:X} ClassStatus={pointer_status(space, class_private)} "
            f"OuterStatus={pointer_status(space, outer)}"
        )
        if match:
            valid.append({
                "label": label,
                "address": address,
                "index": internal_index,
            })
    REPORT.append(f"ControlObjectsReadWithExpectedIndex={len(valid)}/{len(CONTROL_OBJECTS)}")
    return valid


def test_table_against_controls(space, table, valid_controls):
    slots = table["slots"]
    results = []
    for chunk_size in CHUNK_SIZE_CANDIDATES:
        for stride in ITEM_STRIDE_CANDIDATES:
            for pointer_offset in ITEM_POINTER_OFFSETS:
                if pointer_offset + 8 > stride:
                    continue
                matches = []
                observations = []
                attempted = 0
                for control in valid_controls:
                    object_index = control["index"]
                    chunk_index = object_index // chunk_size
                    item_index = object_index % chunk_size
                    if chunk_index >= len(slots):
                        observations.append((control["label"], "CHUNK_SLOT_OUT_OF_SAMPLE", None, None))
                        continue
                    chunk_pointer, chunk_status = slots[chunk_index]
                    if chunk_status != "FILE_BACKED":
                        observations.append((control["label"], chunk_status, None, None))
                        continue
                    item_va = chunk_pointer + item_index * stride
                    field_va = item_va + pointer_offset
                    data, result = read_exact(space, field_va, 8)
                    attempted += 1
                    if data is None:
                        observations.append((control["label"], result.status, field_va, None))
                        continue
                    value = struct.unpack("<Q", data)[0]
                    matched = value == control["address"]
                    observations.append((control["label"], "MATCH" if matched else "MISMATCH", field_va, value))
                    if matched:
                        matches.append(control["label"])
                results.append({
                    "chunk_size": chunk_size,
                    "stride": stride,
                    "pointer_offset": pointer_offset,
                    "matches": len(matches),
                    "matched_labels": matches,
                    "observations": observations,
                    "attempted": attempted,
                })
    results.sort(
        key=lambda item: (
            item["matches"],
            len(item["matched_labels"]),
            item["attempted"],
        ),
        reverse=True,
    )
    return results


def run():
    if not CORE.is_file():
        fail(f"Existing core not found: {CORE}")
    file_size = CORE.stat().st_size
    REPORT.append(f"CoreBytes={file_size}")
    if file_size != core_reader.EXPECTED_CORE_BYTES:
        REPORT.append(
            f"WARNING: historical core size differs; expected={core_reader.EXPECTED_CORE_BYTES} actual={file_size}"
        )

    fd = os.open(CORE, os.O_RDONLY)
    try:
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed = core_reader.parse_core_segments(data, file_size)
            space = core_reader.CoreAddressSpace(data, parsed["segments"], file_size)
            REPORT.extend([
                f"MachMagic=0x{parsed['header']['magic']:X}",
                f"CPUType=0x{parsed['header']['cpu']:X}",
                f"FileType={parsed['header']['filetype']}",
                f"SegmentCount={len(parsed['segments'])}",
                f"VirtualOverlapCount={space.virtual_overlap_count}",
                f"FileBackedOverlapCount={space.file_overlap_count}",
            ])

            images = find_main_image_slide(data, parsed["segments"])
            REPORT.append(f"EmbeddedMainImageMatches={len(images)}")
            runtime_global_candidate = None
            if len(images) == 1:
                image_segment, image = images[0]
                runtime_global_candidate = PREFERRED_CHUNK_TABLE_CANDIDATE + image["slide"]
                REPORT.extend([
                    f"EmbeddedImageFileOffset=0x{image['file_offset']:X}",
                    f"EmbeddedImageRuntimeHeader=0x{image['runtime_header']:X}",
                    f"EmbeddedImagePreferredText=0x{image['preferred_text']:X}",
                    f"ComputedSlide=0x{image['slide']:X}",
                    f"ComputedRuntimeChunkTableCandidate=0x{runtime_global_candidate:X}",
                    f"HistoricalRuntimeCandidateMatchesComputed={int(runtime_global_candidate == HISTORICAL_RUNTIME_CHUNK_TABLE_CANDIDATE)}",
                ])
            else:
                REPORT.append("ComputedRuntimeChunkTableCandidate=UNRESOLVED")

            roots = [
                ("HistoricalObjectTableCandidate", HISTORICAL_OBJECT_TABLE_CANDIDATE),
                ("PreferredChunkTableCandidateRaw", PREFERRED_CHUNK_TABLE_CANDIDATE),
                ("HistoricalRuntimeChunkTableCandidate", HISTORICAL_RUNTIME_CHUNK_TABLE_CANDIDATE),
            ]
            if runtime_global_candidate is not None:
                roots.append(("ComputedRuntimeChunkTableCandidate", runtime_global_candidate))

            root_seen = set()
            unique_roots = []
            for label, address in roots:
                if address not in root_seen:
                    root_seen.add(address)
                    unique_roots.append((label, address))

            table_candidates = {}
            for label, address in unique_roots:
                inspect_root(space, label, address, table_candidates)

            REPORT.append("")
            REPORT.append("POINTER-TABLE SHAPE CANDIDATES")
            table_results = []
            for address, reasons in table_candidates.items():
                status, _ = space.classify(address)
                if status != "FILE_BACKED":
                    continue
                candidate = inspect_table_candidate(space, address, reasons)
                if candidate is None:
                    continue
                if candidate["mapped"] >= 3 and candidate["unique"] >= 3:
                    table_results.append(candidate)

            table_results.sort(
                key=lambda item: (item["mapped"], item["unique"], item["nonzero"]),
                reverse=True,
            )
            REPORT.append(f"CandidateAddressesTested={len(table_candidates)}")
            REPORT.append(f"PointerTableShapeCandidates={len(table_results)}")
            for candidate in table_results:
                REPORT.append(
                    f"TABLE_CANDIDATE VA=0x{candidate['address']:X} "
                    f"mapped={candidate['mapped']}/{TABLE_SLOT_SAMPLE_COUNT} "
                    f"nonzero={candidate['nonzero']} unique={candidate['unique']} "
                    f"reasons={';'.join(candidate['reasons'])}"
                )
                for index, (value, status) in enumerate(candidate["slots"]):
                    REPORT.append(
                        f"  TABLE_SLOT index={index} pointer=0x{value:X} target={status}"
                    )

            VALID_CONTROLS = validate_control_objects(space)
            matching_tables = [
                candidate for candidate in table_results
                if candidate["mapped"] >= 3 and candidate["unique"] >= 3
            ][:MAX_SHAPE_CANDIDATES_FOR_MATCH]

            REPORT.append("")
            REPORT.append("INTERNALINDEX-TO-CHUNK SLOT TESTS")
            best_global = []
            for table in matching_tables:
                results = test_table_against_controls(space, table, VALID_CONTROLS)
                best_global.extend(
                    (table["address"], item) for item in results[:3]
                )
            best_global.sort(
                key=lambda pair: pair[1]["matches"],
                reverse=True,
            )
            for table_address, item in best_global[:30]:
                REPORT.append(
                    f"ITEM_LAYOUT_CANDIDATE table=0x{table_address:X} "
                    f"chunk_size={item['chunk_size']} stride=0x{item['stride']:X} "
                    f"object_pointer_offset=0x{item['pointer_offset']:X} "
                    f"matches={item['matches']}/{len(VALID_CONTROLS)} "
                    f"attempted={item['attempted']} matched={','.join(item['matched_labels']) or 'NONE'}"
                )
                for label, status, field_va, value in item["observations"]:
                    if status == "MATCH" or item["matches"] >= 2:
                        field_text = "NA" if field_va is None else f"0x{field_va:X}"
                        value_text = "NA" if value is None else f"0x{value:X}"
                        REPORT.append(
                            f"  ITEM_CHECK object={label} status={status} "
                            f"fieldVA={field_text} observed={value_text}"
                        )

            maximum_matches = max(
                (item["matches"] for _, item in best_global),
                default=0,
            )
            REPORT.append(f"BestControlObjectItemMatches={maximum_matches}/{len(VALID_CONTROLS)}")
            REPORT.append(f"ControlObjectsForMatching={len(VALID_CONTROLS)}")
            REPORT.append("HistoricalObjectCountValidation=NOT_ESTABLISHED")
            REPORT.append("FUObjectArrayFieldOffsets=NOT_ESTABLISHED")
            REPORT.append("FNameEntryIdCrossCheck=NOT_PERFORMED")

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

            if maximum_matches == len(VALID_CONTROLS) and len(VALID_CONTROLS) == len(CONTROL_OBJECTS):
                REPORT.append("GUOBJECTARRAY_STATUS=FULL_CONTROL_POINTER_CHAIN_CANDIDATE")
            elif maximum_matches >= 2:
                REPORT.append("GUOBJECTARRAY_STATUS=PARTIAL_MULTI_OBJECT_POINTER_CHAIN")
            else:
                REPORT.append("GUOBJECTARRAY_STATUS=DISCOVERY_ONLY")
    finally:
        os.close(fd)

    report_text = "\n".join(REPORT) + "\n"
    OUTPUT.write_text(report_text, encoding="utf-8")
    print(report_text, end="")
    print(f"REPORT_PATH={OUTPUT}")

    try:
        result = subprocess.run(
            ["/usr/bin/pbcopy"],
            input=report_text,
            text=True,
            capture_output=True,
            check=False,
        )
        print(f"CLIPBOARD_STATUS=EXIT_{result.returncode}")
    except Exception as exc:
        print(f"CLIPBOARD_STATUS=ERROR_{type(exc).__name__}")


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        failed_report = "\n".join(REPORT + [
            "GUOBJECTARRAY_STATUS=FAILED",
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
            result = subprocess.run(
                ["/usr/bin/pbcopy"],
                input=failed_report,
                text=True,
                capture_output=True,
                check=False,
            )
            print(f"CLIPBOARD_STATUS=EXIT_{result.returncode}", file=sys.stderr)
        except Exception:
            pass
        raise SystemExit(1)
