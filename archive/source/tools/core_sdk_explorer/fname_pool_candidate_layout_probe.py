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
OUTPUT = Path("/tmp/SilverPalace_FNamePool_Candidate_Layout_Probe.txt")

NAME_REGISTRY_CANDIDATE = 0x10D6BDE00
PREFERRED_IMAGE_BASE = 0x100000000
HISTORICAL_SLIDE_FALLBACK = 0x4D0000
WINDOW_SIZE = 0x100
POINTER_SAMPLE_LIMIT = 24
EXECUTABLE_HEADER_SEARCH_LIMIT = 16 * 1024 * 1024

REPORT = [
    "SILVER PALACE FNAMEPOOL CANDIDATE LAYOUT PROBE",
    "==============================================",
    "Purpose: CP2 discovery only; inspect candidate address interpretations.",
    "No assumed FNamePool/FNameEntry layout; no string decoding or bulk scan.",
    "Mode: existing core, read-only mmap; no process attach or game access.",
    f"Core={CORE}",
    f"NameRegistryCandidateRaw=0x{NAME_REGISTRY_CANDIDATE:X}",
]


def fail(message):
    raise RuntimeError(message)


def parse_embedded_image_header(data, core_segment, file_offset):
    if file_offset < core_segment.fileoff:
        return None
    if file_offset + core_reader.MACH_HEADER_64.size > core_segment.file_end:
        return None

    try:
        header = core_reader.MACH_HEADER_64.unpack_from(data, file_offset)
    except (ValueError, struct.error):
        return None

    magic, cpu, subtype, filetype, ncmds, sizeofcmds, flags, reserved = header
    if magic != core_reader.MH_MAGIC_64:
        return None
    if cpu != core_reader.CPU_TYPE_ARM64:
        return None
    if filetype != 2:
        return None
    if ncmds <= 0 or ncmds > core_reader.MAX_LOAD_COMMANDS:
        return None
    if sizeofcmds <= 0 or sizeofcmds > core_reader.MAX_LOAD_COMMAND_BYTES:
        return None

    commands_start = file_offset + core_reader.MACH_HEADER_64.size
    commands_end = commands_start + sizeofcmds
    if commands_end > core_segment.file_end:
        return None

    cursor = commands_start
    text_vmaddr = None

    for command_index in range(ncmds):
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
        "ncmds": ncmds,
        "sizeofcmds": sizeofcmds,
    }


def find_main_image_slide(data, segments):
    magic = struct.pack("<I", core_reader.MH_MAGIC_64)
    found = {}

    for seg in segments:
        if not (seg.initprot & 0x4) or seg.filesize < core_reader.MACH_HEADER_64.size:
            continue
        search_end = min(seg.file_end, seg.fileoff + EXECUTABLE_HEADER_SEARCH_LIMIT)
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


def find_segment_for_classification(space, address):
    status, ranges = space.classify(address)
    if ranges:
        seg = ranges[0].segment
        return status, seg
    return status, None


def describe_mapping(space, address):
    status, seg = find_segment_for_classification(space, address)
    if seg is None:
        return f"{status} segment=<none>"
    return (
        f"{status} segment={seg.index} name={seg.name or '<anonymous>'} "
        f"vm=[0x{seg.vmaddr:X},0x{seg.vm_end:X}) "
        f"fileoff=0x{seg.fileoff:X} filesize=0x{seg.filesize:X}"
    )


def dump_hex(lines, prefix, data, base):
    for offset in range(0, len(data), 16):
        chunk = data[offset:offset + 16]
        lines.append(f"{prefix} 0x{base + offset:X}: {chunk.hex(' ')}")


def inspect_candidate(space, address, label, lines):
    lines.append("")
    lines.append(f"CANDIDATE_WINDOW {label}")
    lines.append(f"  VA=0x{address:X}")
    lines.append(f"  Mapping={describe_mapping(space, address)}")

    result = space.read(address, WINDOW_SIZE)
    lines.append(f"  ReadStatus={result.status} BytesReturned={len(result.data)}/{WINDOW_SIZE}")
    if result.status != "OK":
        lines.append(
            f"  FailureVA=0x{result.failure_address:X} Detail={result.detail}"
        )
        return []

    dump_hex(lines, "  HEX", result.data, address)
    pointer_targets = []
    seen = set()

    lines.append("  QWORD_VIEW")
    for offset in range(0, WINDOW_SIZE, 8):
        value = struct.unpack_from("<Q", result.data, offset)[0]
        low = value & 0xFFFFFFFF
        high = (value >> 32) & 0xFFFFFFFF
        pointer_status = "NOT_POINTER_CANDIDATE"
        if 0x100000000 <= value < 0x0001000000000000 and (value & 7) == 0:
            pointer_status = describe_mapping(space, value)
            if value not in seen and len(pointer_targets) < POINTER_SAMPLE_LIMIT:
                seen.add(value)
                pointer_targets.append(value)
        lines.append(
            f"  +0x{offset:03X} qword=0x{value:016X} "
            f"low32=0x{low:08X} high32=0x{high:08X} target={pointer_status}"
        )

    return pointer_targets


def inspect_pointer_targets(space, targets, lines):
    lines.append("")
    lines.append("POINTER_TARGET_SAMPLES")
    if not targets:
        lines.append("  No aligned canonical user-space qword targets in the inspected windows.")
        return

    for target in targets:
        lines.append(f"  TARGET=0x{target:X}")
        lines.append(f"    Mapping={describe_mapping(space, target)}")
        result = space.read(target, 0x30)
        lines.append(f"    ReadStatus={result.status} BytesReturned={len(result.data)}/48")
        if result.status == "OK":
            dump_hex(lines, "    HEX", result.data, target)
            qwords = [
                struct.unpack_from("<Q", result.data, offset)[0]
                for offset in range(0, len(result.data) - 7, 8)
            ]
            lines.append(
                "    QWORDS=" + ", ".join(f"0x{value:X}" for value in qwords)
            )
        else:
            lines.append(
                f"    FailureVA=0x{result.failure_address:X} Detail={result.detail}"
            )


def run():
    if not CORE.is_file():
        fail(f"Existing core not found: {CORE}")
    file_size = CORE.stat().st_size
    REPORT.append(f"CoreBytes={file_size}")

    fd = os.open(CORE, os.O_RDONLY)
    try:
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed = core_reader.parse_core_segments(data, file_size)
            segments = parsed["segments"]
            header = parsed["header"]
            space = core_reader.CoreAddressSpace(data, segments, file_size)

            REPORT.extend([
                f"MachMagic=0x{header['magic']:X}",
                f"CPUType=0x{header['cpu']:X}",
                f"FileType={header['filetype']} (MH_CORE)",
                f"SegmentCommands={len(segments)}",
                f"FileBackedRanges={len(space.file_ranges)}",
            ])

            images = find_main_image_slide(data, segments)
            if len(images) == 1:
                image_segment, image = images[0]
                slide = image["slide"]
                REPORT.extend([
                    "MainImageSlideSource=EMBEDDED_MACHO_HEADER",
                    f"MainImagePreferredText=0x{image['preferred_text']:X}",
                    f"MainImageRuntimeHeader=0x{image['runtime_header']:X}",
                    f"MainImageSlide=0x{slide:X}",
                    f"MainImageHeaderFileOffset=0x{image['file_offset']:X}",
                    f"MainImageHeaderSegment={image_segment.index}",
                ])
                if slide != HISTORICAL_SLIDE_FALLBACK:
                    REPORT.append(
                        f"WARNING: computed slide differs from historical 0x{HISTORICAL_SLIDE_FALLBACK:X}"
                    )
                preferred_as_runtime = NAME_REGISTRY_CANDIDATE + slide
                preferred_label = "CANDIDATE_AS_IDA_PREFERRED_VA_PLUS_COMPUTED_SLIDE"
            elif len(images) > 1:
                slide = None
                preferred_as_runtime = None
                preferred_label = None
                REPORT.append(f"MainImageSlideStatus=AMBIGUOUS matches={len(images)}")
                for image_segment, image in images:
                    REPORT.append(
                        f"  candidate slide=0x{image['slide']:X} "
                        f"runtime_header=0x{image['runtime_header']:X} "
                        f"fileoff=0x{image['file_offset']:X} segment={image_segment.index}"
                    )
            else:
                slide = None
                preferred_as_runtime = None
                preferred_label = None
                REPORT.append("MainImageSlideStatus=NOT_FOUND")

            REPORT.append(
                f"HistoricalSlideFallback=0x{HISTORICAL_SLIDE_FALLBACK:X} "
                "used_for_address_generation=NO"
            )

            targets = []
            targets.extend(
                inspect_candidate(
                    space,
                    NAME_REGISTRY_CANDIDATE,
                    "CANDIDATE_AS_ALREADY_RUNTIME_CORE_VA",
                    REPORT,
                )
            )

            if preferred_as_runtime is not None:
                REPORT.append(
                    f"PreferredVAInterpretation=0x{NAME_REGISTRY_CANDIDATE:X} "
                    f"+ slide 0x{slide:X} = 0x{preferred_as_runtime:X}"
                )
                targets.extend(
                    inspect_candidate(
                        space,
                        preferred_as_runtime,
                        preferred_label,
                        REPORT,
                    )
                )
            else:
                fallback_address = NAME_REGISTRY_CANDIDATE + HISTORICAL_SLIDE_FALLBACK
                REPORT.append(
                    f"UnverifiedHistoricalAlternative=0x{fallback_address:X} "
                    "(historical slide only; inspect separately, do not treat as verified preferred-VA translation)"
                )
                targets.extend(
                    inspect_candidate(
                        space,
                        fallback_address,
                        "CANDIDATE_AS_IDA_PREFERRED_VA_PLUS_HISTORICAL_SLIDE_UNVERIFIED",
                        REPORT,
                    )
                )

            inspect_pointer_targets(space, list(dict.fromkeys(targets)), REPORT)

            REPORT.extend([
                "",
                "INTERPRETATION GUARDRAILS",
                "- This probe does not assume either candidate window is an FNamePool.",
                "- This probe does not decode FNameEntry headers, strings, block indices, or FName values.",
                "- Qword values are shown as raw data plus address-map classifications; a mapped pointer is not proof of semantic role.",
                "- No pointer authentication/tag stripping is attempted; raw pointer words are preserved.",
                "- If the candidate lies in a VA gap or an unreadable interval, that is an explicit negative result, not zero-filled data.",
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
                "GameMemoryWritten=NO",
                "IDAChanged=NO",
                "FNamePoolLayoutValidated=NO",
                "FNameDecodingPerformed=NO",
                "PROBE_STATUS=COMPLETE",
                "CANDIDATE_STATUS=UNRESOLVED",
            ])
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
            "PROBE_STATUS=FAILED",
            "CANDIDATE_STATUS=UNRESOLVED",
            f"REASON={type(exc).__name__}: {exc}",
            "TRACEBACK:",
            traceback.format_exc().rstrip(),
            "CoreModified=NO",
            "NewCoreCapture=NO",
            "ProcessAttached=NO",
            "GameMemoryWritten=NO",
            "IDAChanged=NO",
            "FNamePoolLayoutValidated=NO",
            "FNameDecodingPerformed=NO",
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
