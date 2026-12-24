#!/usr/bin/env python3
import mmap
import os
import struct
import subprocess
import sys
import traceback
from collections import Counter
from datetime import datetime
from pathlib import Path

CORE = Path.home() / "sp.multikey_1.0.0.41_full.core"
EXPECTED_CORE_BYTES = 11_599_642_624
REPORT_DIR = Path.home() / "neznay" / "archive" / "reports" / "probes"

MH_MAGIC_64 = 0xFEEDFACF
MH_CORE = 4
CPU_TYPE_ARM64 = 0x0100000C
LC_SEGMENT_64 = 0x19
LC_UUID = 0x1B
LC_NOTE = 0x31
MACH_HEADER_64 = struct.Struct("<IiiIIIII")
LOAD_COMMAND = struct.Struct("<II")
SEGMENT_COMMAND_64 = struct.Struct("<II16sQQQQiiII")
NOTE_COMMAND_64 = struct.Struct("<II16sQQ")
UUID_COMMAND = struct.Struct("<II16s")
U64_MAX = (1 << 64) - 1
MAX_LOAD_COMMANDS = 100_000
MAX_LOAD_COMMAND_BYTES = 64 * 1024 * 1024
COMMAND_NAMES = {
    0x1: "LC_SEGMENT",
    0x2: "LC_SYMTAB",
    0x4: "LC_THREAD",
    0x5: "LC_UNIXTHREAD",
    0x6: "LC_LOADFVMLIB",
    0x7: "LC_IDFVMLIB",
    0x8: "LC_IDENT",
    0x9: "LC_FVMFILE",
    0xA: "LC_PREPAGE",
    0xB: "LC_DYSYMTAB",
    0xC: "LC_LOAD_DYLIB",
    0xD: "LC_ID_DYLIB",
    0xE: "LC_LOAD_DYLINKER",
    0xF: "LC_ID_DYLINKER",
    0x10: "LC_PREBOUND_DYLIB",
    0x11: "LC_ROUTINES",
    0x12: "LC_SUB_FRAMEWORK",
    0x13: "LC_SUB_UMBRELLA",
    0x14: "LC_SUB_CLIENT",
    0x15: "LC_SUB_LIBRARY",
    0x16: "LC_TWOLEVEL_HINTS",
    0x17: "LC_PREBIND_CKSUM",
    0x19: "LC_SEGMENT_64",
    0x1A: "LC_ROUTINES_64",
    0x1B: "LC_UUID",
    0x1D: "LC_CODE_SIGNATURE",
    0x1E: "LC_SEGMENT_SPLIT_INFO",
    0x20: "LC_LAZY_LOAD_DYLIB",
    0x21: "LC_ENCRYPTION_INFO",
    0x22: "LC_DYLD_INFO",
    0x24: "LC_VERSION_MIN_MACOSX",
    0x25: "LC_VERSION_MIN_IPHONEOS",
    0x26: "LC_FUNCTION_STARTS",
    0x27: "LC_DYLD_ENVIRONMENT",
    0x28: "LC_MAIN",
    0x29: "LC_DATA_IN_CODE",
    0x2A: "LC_SOURCE_VERSION",
    0x2B: "LC_DYLIB_CODE_SIGN_DRS",
    0x2C: "LC_ENCRYPTION_INFO_64",
    0x2D: "LC_LINKER_OPTION",
    0x2E: "LC_LINKER_OPTIMIZATION_HINT",
    0x2F: "LC_VERSION_MIN_TVOS",
    0x30: "LC_VERSION_MIN_WATCHOS",
    0x31: "LC_NOTE",
    0x32: "LC_BUILD_VERSION",
    0x33: "LC_DYLD_EXPORTS_TRIE",
    0x34: "LC_DYLD_CHAINED_FIXUPS",
    0x35: "LC_FILESET_ENTRY",
    0x80000018: "LC_LOAD_WEAK_DYLIB",
    0x8000001C: "LC_RPATH",
    0x8000001F: "LC_REEXPORT_DYLIB",
    0x80000022: "LC_DYLD_INFO_ONLY",
    0x80000023: "LC_LOAD_UPWARD_DYLIB",
}


def fail(message):
    raise RuntimeError(message)


def decode_fixed(raw):
    return raw.split(b"\0", 1)[0].decode("ascii", errors="replace")


def parse_core_commands(data, file_size):
    if file_size < MACH_HEADER_64.size:
        fail("Core is smaller than mach_header_64")
    magic, cpu, subtype, filetype, ncmds, sizeofcmds, flags, reserved = MACH_HEADER_64.unpack_from(data, 0)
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
    offset = commands_start
    segments = []
    notes = []
    uuids = []
    command_counts = Counter()
    unknown_commands = Counter()
    for command_index in range(ncmds):
        if offset + LOAD_COMMAND.size > commands_end:
            fail(f"Load command {command_index} header exceeds sizeofcmds")
        cmd, cmdsize = LOAD_COMMAND.unpack_from(data, offset)
        if cmdsize < LOAD_COMMAND.size or offset + cmdsize > commands_end:
            fail(f"Malformed load command {command_index}: cmdsize={cmdsize}")
        command_counts[cmd] += 1
        if cmd not in COMMAND_NAMES:
            unknown_commands[cmd] += 1
        if cmd == LC_SEGMENT_64:
            if cmdsize < SEGMENT_COMMAND_64.size:
                fail(f"Short LC_SEGMENT_64 at command {command_index}")
            raw = SEGMENT_COMMAND_64.unpack_from(data, offset)
            if raw[1] != cmdsize:
                fail(f"LC_SEGMENT_64 cmdsize mismatch at command {command_index}")
            seg = {
                "index": len(segments),
                "name": decode_fixed(raw[2]),
                "vmaddr": raw[3],
                "vmsize": raw[4],
                "fileoff": raw[5],
                "filesize": raw[6],
                "maxprot": raw[7],
                "initprot": raw[8],
                "nsects": raw[9],
                "flags": raw[10],
            }
            if seg["vmaddr"] + seg["vmsize"] > U64_MAX + 1:
                fail(f"Virtual address overflow in segment {seg['index']}")
            if seg["filesize"] > seg["vmsize"]:
                fail(f"filesize exceeds vmsize in segment {seg['index']}")
            if seg["fileoff"] + seg["filesize"] > file_size:
                fail(f"File range exceeds core in segment {seg['index']}")
            minimum_cmdsize = SEGMENT_COMMAND_64.size + seg["nsects"] * 80
            if cmdsize < minimum_cmdsize:
                fail(f"Section table exceeds cmdsize in segment {seg['index']}")
            segments.append(seg)
        elif cmd == LC_NOTE:
            if cmdsize < NOTE_COMMAND_64.size:
                fail(f"Short LC_NOTE at command {command_index}")
            _, _, owner_raw, note_offset, note_size = NOTE_COMMAND_64.unpack_from(data, offset)
            if note_size and note_offset + note_size > file_size:
                fail(f"LC_NOTE payload exceeds core at command {command_index}")
            notes.append({"owner": decode_fixed(owner_raw), "offset": note_offset, "size": note_size})
        elif cmd == LC_UUID:
            if cmdsize < UUID_COMMAND.size:
                fail(f"Short LC_UUID at command {command_index}")
            _, _, uuid_raw = UUID_COMMAND.unpack_from(data, offset)
            uuids.append(uuid_raw.hex())
        offset += cmdsize
    if offset != commands_end:
        fail(f"Load-command cursor mismatch: 0x{offset:X} != 0x{commands_end:X}")
    if not segments:
        fail("No LC_SEGMENT_64 commands found")
    return {
        "header": {
            "magic": magic,
            "cpu": cpu,
            "subtype": subtype,
            "filetype": filetype,
            "ncmds": ncmds,
            "sizeofcmds": sizeofcmds,
            "flags": flags,
            "reserved": reserved,
        },
        "segments": segments,
        "notes": notes,
        "uuids": uuids,
        "command_counts": command_counts,
        "unknown_commands": unknown_commands,
    }


def summarize_ranges(segments, key_size):
    import heapq
    ranges = [(s["vmaddr"], s["vmaddr"] + s[key_size], s) for s in segments if s[key_size] > 0]
    ranges.sort(key=lambda item: (item[0], item[1], item[2]["index"]))
    gaps = []
    overlap_pairs = 0
    active_ends = []
    max_end = None
    for start, end, seg in ranges:
        while active_ends and active_ends[0] <= start:
            heapq.heappop(active_ends)
        overlap_pairs += len(active_ends)
        heapq.heappush(active_ends, end)
        if max_end is not None and start > max_end:
            gaps.append((max_end, start))
        max_end = end if max_end is None else max(max_end, end)
    return ranges, gaps, overlap_pairs


def self_test():
    file_size = 0x1100
    buffer = bytearray(file_size)
    command = SEGMENT_COMMAND_64.pack(
        LC_SEGMENT_64, SEGMENT_COMMAND_64.size, b"__TEXT\0".ljust(16, b"\0"),
        0x1000, 0x1000, 0x100, 0x1000, 7, 5, 0, 0,
    )
    header = MACH_HEADER_64.pack(MH_MAGIC_64, CPU_TYPE_ARM64, 0, MH_CORE, 1, len(command), 0, 0)
    buffer[:len(header)] = header
    buffer[len(header):len(header) + len(command)] = command
    parsed = parse_core_commands(buffer, file_size)
    if parsed["header"]["filetype"] != MH_CORE or len(parsed["segments"]) != 1:
        fail("Self-test valid fixture did not parse")
    segment = parsed["segments"][0]
    if segment["name"] != "__TEXT" or segment["vmaddr"] != 0x1000 or segment["filesize"] != 0x1000:
        fail("Self-test segment fields do not match fixture")
    invalid = bytearray(buffer)
    struct.pack_into("<I", invalid, 0, 0)
    try:
        parse_core_commands(invalid, file_size)
    except RuntimeError:
        pass
    else:
        fail("Self-test malformed magic was accepted")
    print("CORE_BUILD_IDENTITY_SELF_TEST=PASS")


def run_probe():
    if not CORE.is_file():
        fail(f"Full 1.0.0.41 core not found: {CORE}")
    file_size = CORE.stat().st_size
    if file_size != EXPECTED_CORE_BYTES:
        fail(f"Core size mismatch: expected={EXPECTED_CORE_BYTES} actual={file_size}")
    fd = os.open(CORE, os.O_RDONLY)
    try:
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed = parse_core_commands(data, file_size)
    finally:
        os.close(fd)
    header = parsed["header"]
    segments = parsed["segments"]
    file_ranges, file_gaps, file_overlaps = summarize_ranges(segments, "filesize")
    virtual_ranges, virtual_gaps, virtual_overlaps = summarize_ranges(segments, "vmsize")
    names = Counter(s["name"] or "<anonymous>" for s in segments)
    file_backed = [s for s in segments if s["filesize"] > 0]
    vmsize_tails = [s for s in segments if s["vmsize"] > s["filesize"]]
    lines = [
        "SILVER PALACE CORE HEADER AND SEGMENT PROBE",
        "============================================",
        "Purpose=Read-only structural validation of the 1.0.0.41 full Mach-O core",
        "CoreAccess=read-only mmap",
        "ProcessAttached=NO",
        "LiveMemoryRead=NO",
        "GameMemoryWritten=NO",
        "CoreModified=NO",
        "IDAChanged=NO",
        f"CorePath={CORE}",
        f"CoreBytes={file_size}",
        f"MachMagic=0x{header['magic']:X}",
        f"CPUType=0x{header['cpu']:X}",
        f"CPUSubtype={header['subtype']}",
        f"FileType={header['filetype']} (MH_CORE)",
        f"LoadCommands={header['ncmds']}",
        f"LoadCommandBytes={header['sizeofcmds']}",
        f"SegmentCommands={len(segments)}",
        f"FileBackedSegments={len(file_backed)}",
        f"VMSIZEOnlySegments={len(vmsize_tails)}",
        f"TotalVMSIZEBytes={sum(s['vmsize'] for s in segments)}",
        f"TotalFileBackedBytes={sum(s['filesize'] for s in segments)}",
        f"FileBackedVAOverlapPairs={file_overlaps}",
        f"VirtualRangeOverlapPairs={virtual_overlaps}",
        f"FileBackedVAGaps={len(file_gaps)}",
        f"VirtualGaps={len(virtual_gaps)}",
        f"LC_UUID_Count={len(parsed['uuids'])}",
        f"LC_NOTE_Count={len(parsed['notes'])}",
        "",
        "LOAD_COMMAND_COUNTS",
    ]
    for command, count in sorted(parsed["command_counts"].items()):
        lines.append(f"  {COMMAND_NAMES.get(command, f'UNKNOWN_0x{command:X}')}={count}")
    if parsed["unknown_commands"]:
        lines.extend(["", "UNKNOWN_LOAD_COMMANDS"])
        for command, count in sorted(parsed["unknown_commands"].items()):
            lines.append(f"  command=0x{command:X} count={count}")
    if parsed["uuids"]:
        lines.extend(["", "IMAGE_UUID_COMMANDS"])
        for value in parsed["uuids"]:
            lines.append(f"  UUID={value}")
    if parsed["notes"]:
        lines.extend(["", "NOTE_COMMANDS"])
        for note in parsed["notes"]:
            lines.append(f"  owner={note['owner']!r} offset=0x{note['offset']:X} size=0x{note['size']:X}")
    lines.extend(["", "SEGMENT_NAME_COUNTS"])
    for name, count in names.most_common():
        lines.append(f"  {name}={count}")
    lines.extend(["", "LARGEST_FILE_BACKED_SEGMENTS"])
    for seg in sorted(file_backed, key=lambda x: x["filesize"], reverse=True)[:40]:
        lines.append(
            f"  index={seg['index']} name={seg['name'] or '<anonymous>'} "
            f"vm=0x{seg['vmaddr']:X} vmsize=0x{seg['vmsize']:X} "
            f"fileoff=0x{seg['fileoff']:X} filesize=0x{seg['filesize']:X} "
            f"initprot=0x{seg['initprot']:X}"
        )
    lines.extend([
        "",
        "BUILD_DISCOVERY",
        "ImageIdentity=NOT_YET_ESTABLISHED",
        "RuntimeSlide=NOT_YET_ESTABLISHED",
        "UObjectArrayGlobals=NOT_SCANNED",
        "FNameGlobals=NOT_SCANNED",
        "SDKExport=NOT_RUN",
        "STATUS=COMPLETE",
    ])
    report = "\n".join(lines) + "\n"
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"SilverPalace_Core_Header_Segments_1.0.0.41_{stamp}.txt"
    with report_path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(report)
    print(report, end="")
    print(f"REPORT_PATH={report_path}")
    try:
        result = subprocess.run(["/usr/bin/pbcopy"], input=report, text=True, capture_output=True, check=False)
        print(f"CLIPBOARD_STATUS=EXIT_{result.returncode}")
    except Exception as exc:
        print(f"CLIPBOARD_STATUS=ERROR_{type(exc).__name__}")


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        self_test()
        return
    try:
        run_probe()
    except Exception as exc:
        failed = "\n".join([
            "SILVER PALACE CORE HEADER AND SEGMENT PROBE",
            "STATUS=FAILED",
            f"REASON={type(exc).__name__}: {exc}",
            "CoreAccess=read-only",
            "CoreModified=NO",
            "ProcessAttached=NO",
            "GameMemoryWritten=NO",
            "IDAChanged=NO",
            "TRACEBACK:",
            traceback.format_exc().rstrip(),
        ]) + "\n"
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_path = REPORT_DIR / f"SilverPalace_Core_Header_Segments_1.0.0.41_{stamp}.txt"
        with report_path.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(failed)
        print(failed, file=sys.stderr, end="")
        print(f"REPORT_PATH={report_path}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
