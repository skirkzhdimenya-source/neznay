#!/usr/bin/env python3
import argparse
import mmap
import os
import struct
import sys
import traceback
from collections import Counter
from datetime import datetime
from pathlib import Path

DEFAULT_CORE = Path.home() / "sp.multikey_1.0.0.41_full.core"
REPORT_ROOT = Path("archive/reports/probes")
EXPECTED_CORE_BYTES = 11_599_642_624
EXPECTED_MAIN_UUID = "149022eb5fdb350f8818f8ab7ae9daa0"
EXPECTED_MAIN_BASENAME = "SilverPalaceClient"
PREFERRED_TEXT_BASE = 0x100000000
EXPECTED_RUNTIME_HEADER = 0x10075C000
EXPECTED_RUNTIME_SLIDE = 0x75C000

MH_MAGIC_64 = 0xFEEDFACF
MH_CORE = 4
CPU_TYPE_ARM64 = 0x0100000C
LC_NOTE = 0x31
U64_MAX = (1 << 64) - 1
MAX_LOAD_COMMANDS = 100_000
MAX_LOAD_COMMAND_BYTES = 64 * 1024 * 1024
MAX_IMAGE_COUNT = 20_000
MAX_SEGMENT_COUNT = 1_000
MAX_PATH_BYTES = 16 * 1024

MACH_HEADER_64 = struct.Struct("<IiiIIIII")
LOAD_COMMAND = struct.Struct("<II")
NOTE_COMMAND_64 = struct.Struct("<II16sQQ")
ALL_IMAGE_INFOS_HEADER = struct.Struct("<IIQII")
IMAGE_ENTRY = struct.Struct("<Q16sQQII")
SEGMENT_VMADDR = struct.Struct("<16sQQ")


def fail(message):
    raise RuntimeError(message)


def clean_fixed(raw):
    return raw.split(b"\0", 1)[0].decode("ascii", errors="replace")


def read_c_string(data, offset, end):
    if offset == U64_MAX:
        return None
    if offset < 0 or offset >= end:
        fail(f"C-string offset 0x{offset:X} is outside the image-info note")
    limit = min(end, offset + MAX_PATH_BYTES)
    terminator = data.find(b"\0", offset, limit)
    if terminator < 0:
        fail(f"C-string at 0x{offset:X} is not terminated within bounds")
    return bytes(data[offset:terminator]).decode("utf-8", errors="replace")


def parse_image_infos_payload(data, note_offset, note_size):
    note_end = note_offset + note_size
    if note_size < ALL_IMAGE_INFOS_HEADER.size or note_end > len(data):
        fail("all image infos note range is invalid")
    version, image_count, entries_offset, entry_size, unused = (
        ALL_IMAGE_INFOS_HEADER.unpack_from(data, note_offset)
    )
    if version != 1:
        fail(f"Unsupported all image infos payload version: {version}")
    if image_count > MAX_IMAGE_COUNT:
        fail(f"Implausible image count: {image_count}")
    if entry_size != IMAGE_ENTRY.size:
        fail(
            f"Unexpected image_entry size: {entry_size}; "
            f"expected {IMAGE_ENTRY.size}"
        )
    expected_entries_offset = note_offset + ALL_IMAGE_INFOS_HEADER.size
    if entries_offset != expected_entries_offset:
        fail(
            f"Unexpected entries_fileoff: 0x{entries_offset:X}; "
            f"expected 0x{expected_entries_offset:X}"
        )
    entries_end = entries_offset + image_count * entry_size
    if entries_end > note_end:
        fail("Image-entry array extends beyond all image infos note")

    entries = []
    total_segments = 0
    path_unavailable = 0
    for index in range(image_count):
        entry_offset = entries_offset + index * entry_size
        filepath_offset, uuid_raw, load_address, seg_addrs_offset, segment_count, currently_executing = (
            IMAGE_ENTRY.unpack_from(data, entry_offset)
        )
        if segment_count > MAX_SEGMENT_COUNT:
            fail(f"Image {index} has implausible segment count {segment_count}")
        path = read_c_string(data, filepath_offset, note_end)
        if path is None:
            path_unavailable += 1

        segments = []
        if segment_count:
            segment_bytes = segment_count * SEGMENT_VMADDR.size
            if seg_addrs_offset == U64_MAX:
                fail(f"Image {index} has segments but no segment-array offset")
            if seg_addrs_offset < entries_end or seg_addrs_offset + segment_bytes > note_end:
                fail(f"Image {index} segment array is outside the note payload")
            for segment_index in range(segment_count):
                segment_offset = seg_addrs_offset + segment_index * SEGMENT_VMADDR.size
                name_raw, vmaddr, segment_unused = SEGMENT_VMADDR.unpack_from(data, segment_offset)
                segments.append({
                    "name": clean_fixed(name_raw),
                    "vmaddr": vmaddr,
                    "unused": segment_unused,
                })
        elif seg_addrs_offset not in (0, U64_MAX):
            if seg_addrs_offset < entries_end or seg_addrs_offset > note_end:
                fail(f"Image {index} empty segment-array offset is outside the note")

        if currently_executing not in (0, 1):
            fail(f"Image {index} has non-boolean currently_executing={currently_executing}")

        entries.append({
            "index": index,
            "filepath_offset": filepath_offset,
            "path": path,
            "uuid": uuid_raw.hex(),
            "load_address": load_address,
            "seg_addrs_offset": seg_addrs_offset,
            "segment_count": segment_count,
            "currently_executing": currently_executing,
            "segments": segments,
        })
        total_segments += segment_count

    return {
        "version": version,
        "image_count": image_count,
        "entries_offset": entries_offset,
        "entry_size": entry_size,
        "unused": unused,
        "entries_end": entries_end,
        "total_segments": total_segments,
        "path_unavailable": path_unavailable,
        "entries": entries,
    }


def parse_core_notes(data):
    file_size = len(data)
    if file_size < MACH_HEADER_64.size:
        fail("Core is smaller than mach_header_64")
    magic, cpu, subtype, filetype, ncmds, sizeofcmds, flags, reserved = (
        MACH_HEADER_64.unpack_from(data, 0)
    )
    if magic != MH_MAGIC_64:
        fail(f"Unexpected Mach-O magic 0x{magic:X}")
    if cpu != CPU_TYPE_ARM64:
        fail(f"Expected ARM64 CPU type 0x{CPU_TYPE_ARM64:X}, got 0x{cpu:X}")
    if filetype != MH_CORE:
        fail(f"Expected MH_CORE filetype {MH_CORE}, got {filetype}")
    if ncmds <= 0 or ncmds > MAX_LOAD_COMMANDS:
        fail(f"Invalid load command count {ncmds}")
    if sizeofcmds <= 0 or sizeofcmds > MAX_LOAD_COMMAND_BYTES:
        fail(f"Invalid load command byte size {sizeofcmds}")
    commands_start = MACH_HEADER_64.size
    commands_end = commands_start + sizeofcmds
    if commands_end > file_size:
        fail("Load-command area extends beyond core file")

    notes = []
    cursor = commands_start
    for command_index in range(ncmds):
        if cursor + LOAD_COMMAND.size > commands_end:
            fail(f"Load command {command_index} header exceeds sizeofcmds")
        command, command_size = LOAD_COMMAND.unpack_from(data, cursor)
        if command_size < LOAD_COMMAND.size or cursor + command_size > commands_end:
            fail(f"Malformed load command {command_index}")
        if command == LC_NOTE:
            if command_size < NOTE_COMMAND_64.size:
                fail(f"Short LC_NOTE command {command_index}")
            _, _, owner_raw, note_offset, note_size = NOTE_COMMAND_64.unpack_from(data, cursor)
            owner = clean_fixed(owner_raw)
            if note_offset + note_size > file_size:
                fail(f"LC_NOTE {owner!r} payload exceeds core file")
            notes.append({
                "owner": owner,
                "offset": note_offset,
                "size": note_size,
                "command_index": command_index,
            })
        cursor += command_size

    if cursor != commands_end:
        fail("Load-command cursor does not match sizeofcmds")
    matching_notes = [note for note in notes if note["owner"] == "all image infos"]
    if len(matching_notes) != 1:
        fail(f"Expected one all image infos LC_NOTE, found {len(matching_notes)}")
    return {
        "header": {
            "cpu": cpu,
            "subtype": subtype,
            "filetype": filetype,
            "ncmds": ncmds,
        },
        "notes": notes,
        "all_image_infos_note": matching_notes[0],
    }


def self_test():
    note_offset = 0x40
    path_bytes = b"/test/SilverPalaceClient\0"
    note_size = ALL_IMAGE_INFOS_HEADER.size + IMAGE_ENTRY.size + SEGMENT_VMADDR.size + len(path_bytes)
    data = bytearray(note_offset + note_size)
    entries_offset = note_offset + ALL_IMAGE_INFOS_HEADER.size
    segment_offset = entries_offset + IMAGE_ENTRY.size
    path_offset = segment_offset + SEGMENT_VMADDR.size
    ALL_IMAGE_INFOS_HEADER.pack_into(
        data, note_offset, 1, 1, entries_offset, IMAGE_ENTRY.size, 0
    )
    IMAGE_ENTRY.pack_into(
        data,
        entries_offset,
        path_offset,
        bytes.fromhex(EXPECTED_MAIN_UUID),
        EXPECTED_RUNTIME_HEADER,
        segment_offset,
        1,
        1,
    )
    SEGMENT_VMADDR.pack_into(
        data, segment_offset, b"__TEXT", EXPECTED_RUNTIME_HEADER, 0
    )
    data[path_offset:path_offset + len(path_bytes)] = path_bytes
    parsed = parse_image_infos_payload(data, note_offset, note_size)
    if parsed["image_count"] != 1 or parsed["total_segments"] != 1:
        fail("Self-test image or segment count mismatch")
    entry = parsed["entries"][0]
    if entry["path"] != "/test/SilverPalaceClient":
        fail("Self-test filepath mismatch")
    if entry["uuid"] != EXPECTED_MAIN_UUID:
        fail("Self-test UUID mismatch")
    if entry["segments"][0]["name"] != "__TEXT":
        fail("Self-test segment name mismatch")
    if entry["segments"][0]["vmaddr"] - PREFERRED_TEXT_BASE != EXPECTED_RUNTIME_SLIDE:
        fail("Self-test slide calculation mismatch")
    print("ALL_IMAGE_INFOS_SELF_TEST=PASS")
    print("IMAGE_ENTRY_LAYOUT=PASS")
    print("PATH_UUID_SEGMENT_CROSSCHECK=PASS")


def inspect(core_path, report_path):
    if not core_path.is_file():
        fail(f"Core file not found: {core_path}")
    fd = os.open(core_path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        before = os.fstat(fd)
        if before.st_size != EXPECTED_CORE_BYTES:
            fail(
                f"Core size mismatch: expected={EXPECTED_CORE_BYTES} "
                f"actual={before.st_size}"
            )
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed_core = parse_core_notes(data)
            note = parsed_core["all_image_infos_note"]
            infos = parse_image_infos_payload(data, note["offset"], note["size"])
            entries = infos["entries"]

            uuid_matches = [entry for entry in entries if entry["uuid"] == EXPECTED_MAIN_UUID]
            path_matches = [
                entry for entry in entries
                if entry["path"] and Path(entry["path"]).name == EXPECTED_MAIN_BASENAME
            ]
            exact_matches = [
                entry for entry in entries
                if entry["uuid"] == EXPECTED_MAIN_UUID
                and entry["path"]
                and Path(entry["path"]).name == EXPECTED_MAIN_BASENAME
            ]

            main = exact_matches[0] if len(exact_matches) == 1 else None
            main_text = None
            computed_slide = None
            if main is not None:
                text_segments = [segment for segment in main["segments"] if segment["name"] == "__TEXT"]
                if len(text_segments) == 1:
                    main_text = text_segments[0]["vmaddr"]
                    computed_slide = main_text - PREFERRED_TEXT_BASE

            consistency = (
                main is not None
                and len(uuid_matches) == 1
                and len(path_matches) == 1
                and main["load_address"] == EXPECTED_RUNTIME_HEADER
                and main_text == EXPECTED_RUNTIME_HEADER
                and computed_slide == EXPECTED_RUNTIME_SLIDE
            )

            all_paths = [entry["path"] for entry in entries if entry["path"]]
            basename_counts = Counter(Path(path).name for path in all_paths)
            silver_palace_paths = sorted(
                path for path in all_paths if "silverpalace" in path.lower()
            )
            executing_count = sum(entry["currently_executing"] for entry in entries)
            total_segments = infos["total_segments"]
            after = os.fstat(fd)
            unchanged = (
                before.st_dev == after.st_dev
                and before.st_ino == after.st_ino
                and before.st_size == after.st_size
                and before.st_mtime_ns == after.st_mtime_ns
            )

            lines = [
                "SILVER PALACE ALL IMAGE INFOS PROBE",
                "===================================",
                "Purpose=Decode the LLDB Mach-O core LC_NOTE all image infos inventory",
                f"CORE_PATH={core_path}",
                f"CORE_BYTES={before.st_size}",
                f"LC_NOTE_COMMAND_INDEX={note['command_index']}",
                f"LC_NOTE_FILE_OFFSET=0x{note['offset']:X}",
                f"LC_NOTE_SIZE=0x{note['size']:X}",
                f"ALL_IMAGE_INFOS_VERSION={infos['version']}",
                f"IMAGE_COUNT={infos['image_count']}",
                f"IMAGE_ENTRY_SIZE={infos['entry_size']}",
                f"IMAGE_ENTRIES_FILE_OFFSET=0x{infos['entries_offset']:X}",
                f"IMAGE_ENTRIES_END=0x{infos['entries_end']:X}",
                f"IMAGE_PATHS_UNAVAILABLE={infos['path_unavailable']}",
                f"TOTAL_IMAGE_SEGMENTS={total_segments}",
                f"IMAGES_CURRENTLY_EXECUTING={executing_count}",
                f"EXPECTED_MAIN_UUID={EXPECTED_MAIN_UUID}",
                f"EXPECTED_MAIN_BASENAME={EXPECTED_MAIN_BASENAME}",
                f"MAIN_UUID_MATCH_COUNT={len(uuid_matches)}",
                f"MAIN_PATH_MATCH_COUNT={len(path_matches)}",
                f"MAIN_EXACT_MATCH_COUNT={len(exact_matches)}",
            ]

            if main is not None:
                lines.extend([
                    "",
                    "MAIN_EXECUTABLE",
                    f"IMAGE_INDEX={main['index']}",
                    f"PATH={main['path']}",
                    f"UUID={main['uuid']}",
                    f"LOAD_ADDRESS=0x{main['load_address']:X}",
                    f"SEGMENT_COUNT={main['segment_count']}",
                    f"CURRENTLY_EXECUTING={main['currently_executing']}",
                    f"SEGMENT_ARRAY_FILE_OFFSET=0x{main['seg_addrs_offset']:X}",
                    f"TEXT_SEGMENT_COUNT={sum(1 for segment in main['segments'] if segment['name'] == '__TEXT')}",
                    f"TEXT_RUNTIME_ADDRESS={'UNKNOWN' if main_text is None else f'0x{main_text:X}'}",
                    f"PREFERRED_TEXT_BASE=0x{PREFERRED_TEXT_BASE:X}",
                    f"COMPUTED_RUNTIME_SLIDE={'UNKNOWN' if computed_slide is None else f'0x{computed_slide:X}'}",
                    f"EXPECTED_RUNTIME_HEADER=0x{EXPECTED_RUNTIME_HEADER:X}",
                    f"EXPECTED_RUNTIME_SLIDE=0x{EXPECTED_RUNTIME_SLIDE:X}",
                    "MAIN_SEGMENTS:",
                ])
                for segment in main["segments"]:
                    lines.append(
                        f"  SEGMENT name={segment['name'] or '<anonymous>'} "
                        f"vmaddr=0x{segment['vmaddr']:X}"
                    )

            lines.extend(["", "SILVER_PALACE_PATHS"])
            if silver_palace_paths:
                for path in silver_palace_paths:
                    lines.append(f"  {path}")
            else:
                lines.append("  NONE")

            lines.extend([
                "",
                "INVENTORY_SUMMARY",
                f"UNIQUE_BASENAMES={len(basename_counts)}",
                f"IMAGES_WITH_PATHS={len(all_paths)}",
                f"IMAGES_WITHOUT_PATHS={infos['path_unavailable']}",
                f"CORE_FILE_METADATA_UNCHANGED={int(unchanged)}",
                "CORE_OPEN_MODE=O_RDONLY",
                "CORE_MAPPING_MODE=ACCESS_READ",
                "CoreModified=NO",
                "ProcessAttached=NO",
                "LiveMemoryRead=NO",
                "GameMemoryWritten=NO",
                "IDAChanged=NO",
            ])
            if not unchanged:
                fail("Core file metadata changed during read-only inspection")
            lines.append(f"MAIN_IMAGE_IDENTITY_CROSSCHECK={'PASS' if consistency else 'PARTIAL'}")
            lines.append(f"STATUS={'PASS' if consistency else 'PARTIAL'}")

    finally:
        os.close(fd)

    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"REPORT_PATH={report_path}")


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
        REPORT_ROOT / f"SilverPalace_All_Image_Infos_1.0.0.41_{stamp}.txt"
    )
    try:
        inspect(args.core, report_path)
    except Exception as exc:
        failure = [
            "SILVER PALACE ALL IMAGE INFOS PROBE",
            f"CORE_PATH={args.core}",
            "STATUS=FAILED",
            f"REASON={type(exc).__name__}: {exc}",
            "CoreModified=NO",
            "ProcessAttached=NO",
            "GameMemoryWritten=NO",
            "IDAChanged=NO",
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
