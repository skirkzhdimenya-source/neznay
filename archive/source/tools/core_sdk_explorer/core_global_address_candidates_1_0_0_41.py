#!/usr/bin/env python3
import argparse
import mmap
import os
import struct
import subprocess
import sys
import traceback
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import core_address_space_probe as core_reader

DEFAULT_CORE = Path.home() / "sp.multikey_1.0.0.41_full.core"
REPORT_ROOT = Path("archive/reports/probes")
EXPECTED_CORE_BYTES = 11_599_642_624
EXPECTED_MAIN_UUID = "149022eb5fdb350f8818f8ab7ae9daa0"
EXPECTED_MAIN_BASENAME = "SilverPalaceClient"
PREFERRED_TEXT_BASE = 0x100000000
EXPECTED_SLIDE = 0x75C000

OLD_BUILD_SLIDE = 0x4D0000
OLD_UOBJECT_ARRAY_PREFERRED_VA = 0x10D535EB8
OLD_FNAME_REGISTRY_RUNTIME_VA = 0x10D6BDE00
OLD_FNAME_REGISTRY_PREFERRED_VA = OLD_FNAME_REGISTRY_RUNTIME_VA - OLD_BUILD_SLIDE

CANDIDATES = (
    {
        "name": "UOBJECT_ARRAY_HEADER",
        "preferred_va": OLD_UOBJECT_ARRAY_PREFERRED_VA,
        "provenance": "Historical preferred VA from the 1.0.0.31 captured-build config; candidate only",
    },
    {
        "name": "FNAME_NAME_REGISTRY",
        "preferred_va": OLD_FNAME_REGISTRY_PREFERRED_VA,
        "provenance": (
            "Historical runtime VA 0x10D6BDE00 minus historical slide 0x4D0000; "
            "preferred-VA candidate only"
        ),
    },
)

MH_CORE = 4
CPU_TYPE_ARM64 = 0x0100000C
LC_NOTE = 0x31
MAX_LOAD_COMMANDS = 100_000
MAX_LOAD_COMMAND_BYTES = 64 * 1024 * 1024
MAX_IMAGE_COUNT = 20_000
MAX_SEGMENT_COUNT = 1_000
MAX_PATH_BYTES = 16 * 1024
WINDOW_SIZE = 0x100
POINTER_SAMPLE_LIMIT = 12

NOTE_COMMAND_64 = struct.Struct("<II16sQQ")
ALL_IMAGE_INFOS_HEADER = struct.Struct("<IIQII")
IMAGE_ENTRY = struct.Struct("<Q16sQQII")
IMAGE_SEGMENT = struct.Struct("<16sQQ")


def fail(message):
    raise RuntimeError(message)


def clean_fixed(raw):
    return raw.split(b"\0", 1)[0].decode("ascii", errors="replace")


def read_c_string(data, offset, end):
    if offset == (1 << 64) - 1:
        return None
    if offset < 0 or offset >= end:
        fail(f"C-string offset 0x{offset:X} is outside the note")
    limit = min(end, offset + MAX_PATH_BYTES)
    terminator = data.find(b"\0", offset, limit)
    if terminator < 0:
        fail(f"C-string at 0x{offset:X} is not terminated within bounds")
    return bytes(data[offset:terminator]).decode("utf-8", errors="replace")


def parse_all_image_infos(data):
    parsed = core_reader.parse_core_segments(data, len(data))
    header = parsed["header"]
    if header["filetype"] != MH_CORE or header["cpu"] != CPU_TYPE_ARM64:
        fail("Core is not ARM64 MH_CORE")

    notes = []
    cursor = core_reader.MACH_HEADER_64.size
    command_end = cursor + header["sizeofcmds"]
    for command_index in range(header["ncmds"]):
        command, command_size = core_reader.LOAD_COMMAND.unpack_from(data, cursor)
        if command_size < core_reader.LOAD_COMMAND.size or cursor + command_size > command_end:
            fail(f"Malformed load command {command_index}")
        if command == LC_NOTE:
            if command_size < NOTE_COMMAND_64.size:
                fail(f"Short LC_NOTE command {command_index}")
            _, _, owner_raw, note_offset, note_size = NOTE_COMMAND_64.unpack_from(data, cursor)
            owner = clean_fixed(owner_raw)
            if note_offset + note_size > len(data):
                fail(f"LC_NOTE {owner!r} extends beyond core file")
            notes.append({
                "owner": owner,
                "offset": note_offset,
                "size": note_size,
                "command_index": command_index,
            })
        cursor += command_size
    if cursor != command_end:
        fail("Load-command cursor mismatch")

    matches = [note for note in notes if note["owner"] == "all image infos"]
    if len(matches) != 1:
        fail(f"Expected one all image infos LC_NOTE, found {len(matches)}")
    note = matches[0]
    note_end = note["offset"] + note["size"]
    if note["size"] < ALL_IMAGE_INFOS_HEADER.size:
        fail("all image infos note is too small")
    version, image_count, entries_offset, entry_size, unused = (
        ALL_IMAGE_INFOS_HEADER.unpack_from(data, note["offset"])
    )
    if version != 1:
        fail(f"Unsupported all image infos version {version}")
    if image_count <= 0 or image_count > MAX_IMAGE_COUNT:
        fail(f"Invalid image count {image_count}")
    if entry_size != IMAGE_ENTRY.size:
        fail(f"Unexpected image entry size {entry_size}")
    expected_entries_offset = note["offset"] + ALL_IMAGE_INFOS_HEADER.size
    if entries_offset != expected_entries_offset:
        fail("Unexpected image entries offset")
    entries_end = entries_offset + image_count * entry_size
    if entries_end > note_end:
        fail("Image entries extend beyond note")

    entries = []
    for index in range(image_count):
        entry_offset = entries_offset + index * entry_size
        filepath_offset, uuid_raw, load_address, segment_array_offset, segment_count, executing = (
            IMAGE_ENTRY.unpack_from(data, entry_offset)
        )
        if segment_count > MAX_SEGMENT_COUNT:
            fail(f"Image {index} has implausible segment count")
        path = read_c_string(data, filepath_offset, note_end)
        if executing not in (0, 1):
            fail(f"Image {index} executing flag is not boolean")
        segments = []
        if segment_count:
            segment_bytes = segment_count * IMAGE_SEGMENT.size
            if segment_array_offset < entries_end or segment_array_offset + segment_bytes > note_end:
                fail(f"Image {index} segment array is outside note")
            for segment_index in range(segment_count):
                offset = segment_array_offset + segment_index * IMAGE_SEGMENT.size
                name_raw, vmaddr, unused_segment = IMAGE_SEGMENT.unpack_from(data, offset)
                segments.append({
                    "name": clean_fixed(name_raw),
                    "vmaddr": vmaddr,
                })
        entries.append({
            "index": index,
            "path": path,
            "uuid": uuid_raw.hex(),
            "load_address": load_address,
            "segment_count": segment_count,
            "executing": executing,
            "segments": segments,
        })

    exact = [
        entry for entry in entries
        if entry["uuid"] == EXPECTED_MAIN_UUID
        and entry["path"]
        and Path(entry["path"]).name == EXPECTED_MAIN_BASENAME
    ]
    uuid_matches = [entry for entry in entries if entry["uuid"] == EXPECTED_MAIN_UUID]
    path_matches = [
        entry for entry in entries
        if entry["path"] and Path(entry["path"]).name == EXPECTED_MAIN_BASENAME
    ]
    if len(exact) != 1 or len(uuid_matches) != 1 or len(path_matches) != 1:
        fail(
            "Main executable is not unique in all image infos: "
            f"exact={len(exact)} uuid={len(uuid_matches)} path={len(path_matches)}"
        )
    main = exact[0]
    text_segments = [segment for segment in main["segments"] if segment["name"] == "__TEXT"]
    if len(text_segments) != 1:
        fail(f"Expected one main __TEXT segment, found {len(text_segments)}")
    slide = text_segments[0]["vmaddr"] - PREFERRED_TEXT_BASE
    if slide != EXPECTED_SLIDE:
        fail(f"Main image slide changed: expected=0x{EXPECTED_SLIDE:X} actual=0x{slide:X}")
    if main["load_address"] != text_segments[0]["vmaddr"]:
        fail("Main image load address and __TEXT address disagree")
    return {
        "note": note,
        "image_count": image_count,
        "entries": entries,
        "main": main,
        "slide": slide,
    }


def image_segment_for(image, address, size=1):
    ordered = sorted(image["segments"], key=lambda segment: segment["vmaddr"])
    for index, segment in enumerate(ordered):
        start = segment["vmaddr"]
        end = ordered[index + 1]["vmaddr"] if index + 1 < len(ordered) else None
        if address < start:
            continue
        if end is not None and address + size > end:
            continue
        if end is None or address < end:
            return segment["name"]
    return None


def describe_core_mapping(space, address, size=1):
    status, ranges = space.classify(address)
    if not ranges:
        return status
    segment = ranges[0].segment
    end = address + size
    if end > segment.vmaddr + segment.vmsize:
        return "CROSSES_CORE_SEGMENT_BOUNDARY"
    if end > segment.vmaddr + segment.filesize:
        return "NOT_FILE_BACKED"
    return (
        f"{status} core_segment={segment.index} "
        f"vm=[0x{segment.vmaddr:X},0x{segment.vmaddr + segment.vmsize:X}) "
        f"fileoff=0x{segment.fileoff:X}"
    )


def dump_hex(lines, prefix, raw, base):
    for offset in range(0, len(raw), 16):
        lines.append(f"{prefix} 0x{base + offset:X}: {raw[offset:offset + 16].hex(' ')}")


def inspect_candidate(space, image, candidate, slide, lines):
    runtime_address = candidate["preferred_va"] + slide
    lines.extend([
        "",
        f"CANDIDATE {candidate['name']}",
        f"  PROVENANCE={candidate['provenance']}",
        f"  HISTORICAL_PREFERRED_VA=0x{candidate['preferred_va']:X}",
        f"  NEW_RUNTIME_CANDIDATE=0x{runtime_address:X}",
        f"  IMAGE_SEGMENT={image_segment_for(image, runtime_address, WINDOW_SIZE) or 'NOT_IN_MAIN_IMAGE_SEGMENT_RANGE'}",
        f"  CORE_MAPPING={describe_core_mapping(space, runtime_address, WINDOW_SIZE)}",
    ])
    result = space.read(runtime_address, WINDOW_SIZE)
    lines.append(f"  READ_STATUS={result.status} BYTES={len(result.data)}/{WINDOW_SIZE}")
    if result.status != "OK":
        lines.append(f"  FAILURE_VA=0x{result.failure_address:X} DETAIL={result.detail}")
        return

    dump_hex(lines, "  HEX", result.data, runtime_address)
    lines.append("  RAW_QWORDS")
    targets = []
    seen = set()
    for offset in range(0, WINDOW_SIZE, 8):
        value = struct.unpack_from("<Q", result.data, offset)[0]
        if 0x100000000 <= value < 0x0001000000000000 and value % 8 == 0:
            target_status = space.classify(value)[0]
            lines.append(f"    +0x{offset:03X}=0x{value:016X} target={target_status}")
            if target_status == "FILE_BACKED" and value not in seen and len(targets) < POINTER_SAMPLE_LIMIT:
                seen.add(value)
                targets.append(value)
        else:
            lines.append(f"    +0x{offset:03X}=0x{value:016X} target=NOT_POINTER_LIKE")

    lines.append("  RAW_DWORDS")
    for offset in range(0, 0x40, 4):
        value = struct.unpack_from("<I", result.data, offset)[0]
        lines.append(f"    +0x{offset:02X}=0x{value:08X} ({value})")

    lines.append("  POINTER_TARGET_SAMPLES")
    if not targets:
        lines.append("    NONE")
    for target in targets:
        target_result = space.read(target, 0x30)
        lines.append(
            f"    TARGET=0x{target:X} STATUS={target_result.status} "
            f"BYTES={len(target_result.data)}/48"
        )
        if target_result.status == "OK":
            qwords = struct.unpack("<6Q", target_result.data)
            lines.append("      QWORDS=" + ",".join(f"0x{value:X}" for value in qwords))


def self_test():
    core_size = 0x1000
    note_offset = 0x400
    path = b"/probe/SilverPalaceClient\\0"
    entries_offset = note_offset + ALL_IMAGE_INFOS_HEADER.size
    segment_offset = entries_offset + IMAGE_ENTRY.size
    path_offset = segment_offset + IMAGE_SEGMENT.size
    note_size = path_offset + len(path) - note_offset
    segment_command_size = core_reader.SEGMENT_COMMAND_64.size
    note_command_size = NOTE_COMMAND_64.size
    load_command_bytes = segment_command_size + note_command_size
    data = bytearray(core_size)

    core_reader.MACH_HEADER_64.pack_into(
        data, 0, core_reader.MH_MAGIC_64, CPU_TYPE_ARM64, 0,
        MH_CORE, 2, load_command_bytes, 0, 0
    )
    core_reader.SEGMENT_COMMAND_64.pack_into(
        data, core_reader.MACH_HEADER_64.size,
        core_reader.LC_SEGMENT_64, segment_command_size,
        b"__TEXT", 0x1000, 0x1000, 0x200, 0x800, 7, 5, 0, 0
    )
    note_command_offset = core_reader.MACH_HEADER_64.size + segment_command_size
    NOTE_COMMAND_64.pack_into(
        data, note_command_offset, LC_NOTE, note_command_size,
        b"all image infos", note_offset, note_size
    )

    ALL_IMAGE_INFOS_HEADER.pack_into(
        data, note_offset, 1, 1, entries_offset, IMAGE_ENTRY.size, 0
    )
    IMAGE_ENTRY.pack_into(
        data, entries_offset, path_offset,
        bytes.fromhex(EXPECTED_MAIN_UUID), 0x10075C000,
        segment_offset, 1, 1
    )
    IMAGE_SEGMENT.pack_into(data, segment_offset, b"__TEXT", 0x10075C000, 0)
    data[path_offset:path_offset + len(path)] = path

    parsed = parse_all_image_infos(data)
    if parsed["image_count"] != 1 or len(parsed["entries"]) != 1:
        fail("Self-test image inventory count mismatch")
    main = parsed["main"]
    if main["path"] != "/probe/SilverPalaceClient":
        fail("Self-test main image path mismatch")
    if main["uuid"] != EXPECTED_MAIN_UUID or main["executing"] != 1:
        fail("Self-test UUID/executing flag mismatch")
    if parsed["slide"] != EXPECTED_SLIDE:
        fail("Self-test main image slide mismatch")
    if OLD_FNAME_REGISTRY_PREFERRED_VA + OLD_BUILD_SLIDE != OLD_FNAME_REGISTRY_RUNTIME_VA:
        fail("Self-test historical FName VA conversion mismatch")
    if OLD_UOBJECT_ARRAY_PREFERRED_VA + EXPECTED_SLIDE != 0x10DC91EB8:
        fail("Self-test UObject candidate conversion mismatch")
    print("BUILD_IDENTITY_AND_SLIDE_SELF_TEST=PASS")
    print("ALL_IMAGE_INFOS_NOTE_PARSER_SELF_TEST=PASS")
    print("PREFERRED_VA_TRANSLATION_SELF_TEST=PASS")


def inspect(core_path, report_path):
    if not core_path.is_file():
        fail(f"Core file not found: {core_path}")
    fd = os.open(core_path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        before = os.fstat(fd)
        if before.st_size != EXPECTED_CORE_BYTES:
            fail(f"Core size mismatch: expected={EXPECTED_CORE_BYTES} actual={before.st_size}")
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed = core_reader.parse_core_segments(data, before.st_size)
            info = parse_all_image_infos(data)
            space = core_reader.CoreAddressSpace(data, parsed["segments"], before.st_size)
            main = info["main"]
            lines = [
                "SILVER PALACE 1.0.0.41 GLOBAL ADDRESS CANDIDATE INSPECTION",
                "===========================================================",
                "Purpose=Read-only inspection of translated historical static-address candidates",
                f"CORE_PATH={core_path}",
                f"CORE_BYTES={before.st_size}",
                f"ALL_IMAGE_INFOS_COUNT={info['image_count']}",
                f"MAIN_IMAGE_PATH={main['path']}",
                f"MAIN_IMAGE_UUID={main['uuid']}",
                f"MAIN_IMAGE_INDEX={main['index']}",
                f"MAIN_IMAGE_CURRENTLY_EXECUTING={main['executing']}",
                f"MAIN_IMAGE_SLIDE=0x{info['slide']:X}",
                "CANDIDATE_POLICY=Historical preferred VAs are hypotheses only; no UObject controls or old counts are reused.",
                "UOBJECT_REGISTRY_EXPORT=NOT_RUN",
                "FNAME_DECODING=NOT_RUN",
                "",
                "MAIN_IMAGE_SEGMENTS",
            ]
            for segment in main["segments"]:
                lines.append(
                    f"  {segment['name'] or '<anonymous>'}=0x{segment['vmaddr']:X}"
                )
            for candidate in CANDIDATES:
                inspect_candidate(space, main, candidate, info["slide"], lines)

            after = os.fstat(fd)
            unchanged = (
                before.st_dev == after.st_dev
                and before.st_ino == after.st_ino
                and before.st_size == after.st_size
                and before.st_mtime_ns == after.st_mtime_ns
            )
            lines.extend([
                "",
                "READ_STATISTICS",
                f"ReadRequests={space.read_requests}",
                f"ReadSuccesses={space.read_successes}",
                f"ReadFailures={space.read_failures}",
                f"BytesReturned={space.bytes_returned}",
                f"CORE_FILE_METADATA_UNCHANGED={int(unchanged)}",
                "CORE_OPEN_MODE=O_RDONLY",
                "CORE_MAPPING_MODE=ACCESS_READ",
                "CoreModified=NO",
                "ProcessAttached=NO",
                "LiveMemoryRead=NO",
                "GameMemoryWritten=NO",
                "IDAChanged=NO",
                "SQLiteOpened=NO",
                "STATUS=COMPLETE" if unchanged else "STATUS=FAILED",
            ])
            if not unchanged:
                fail("Core file metadata changed during inspection")
    finally:
        os.close(fd)

    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"REPORT_PATH={report_path}")
    try:
        result = subprocess.run(
            ["/usr/bin/pbcopy"], input="\n".join(lines) + "\n",
            text=True, capture_output=True, check=False
        )
        print(f"CLIPBOARD_STATUS=EXIT_{result.returncode}")
    except Exception as exc:
        print(f"CLIPBOARD_STATUS=ERROR_{type(exc).__name__}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--core", type=Path, default=DEFAULT_CORE)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = args.report or (
        REPORT_ROOT / f"SilverPalace_Global_Address_Candidates_1.0.0.41_{stamp}.txt"
    )
    try:
        inspect(args.core, report_path)
    except Exception as exc:
        failure = [
            "SILVER PALACE 1.0.0.41 GLOBAL ADDRESS CANDIDATE INSPECTION",
            f"CORE_PATH={args.core}",
            "STATUS=FAILED",
            f"REASON={type(exc).__name__}: {exc}",
            "CoreModified=NO",
            "ProcessAttached=NO",
            "GameMemoryWritten=NO",
            "IDAChanged=NO",
            "SQLiteOpened=NO",
            "TRACEBACK:",
            traceback.format_exc().rstrip(),
        ]
        if not report_path.exists():
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text("\n".join(failure) + "\n", encoding="utf-8")
        print("\n".join(failure), file=sys.stderr)
        print(f"REPORT_PATH={report_path}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
