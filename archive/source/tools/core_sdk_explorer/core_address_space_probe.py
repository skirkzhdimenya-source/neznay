#!/usr/bin/env python3
import bisect
import mmap
import os
import struct
import subprocess
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path

CORE = Path.home() / "sp.multikey.core"
OUTPUT = Path("/tmp/SilverPalace_Core_AddressSpace_Probe.txt")
EXPECTED_CORE_BYTES = 11_733_532_672

MH_MAGIC_64 = 0xFEEDFACF
MH_CORE = 4
CPU_TYPE_ARM64 = 0x0100000C
LC_SEGMENT_64 = 0x19
VM_PROT_READ = 1

MACH_HEADER_64 = struct.Struct("<IiiIIIII")
LOAD_COMMAND = struct.Struct("<II")
SEGMENT_COMMAND_64 = struct.Struct("<II16sQQQQiiII")
U64_MAX = (1 << 64) - 1
MAX_LOAD_COMMANDS = 100_000
MAX_LOAD_COMMAND_BYTES = 64 * 1024 * 1024
MAX_OVERLAP_EXAMPLES = MAX_LOAD_COMMANDS

CONTROL_OBJECTS = (
    {
        "address": 0x7849BA590,
        "class_pointer": 0x78B5A6C10,
        "vtable_pointer": 0x10C977FE8,
        "object_flags": 0x0,
        "internal_index": 372937,
        "fname_comparison_index": 373074,
        "label": "configured MapType 1",
    },
    {
        "address": 0x786B23850,
        "class_pointer": 0x78B5A6C10,
        "vtable_pointer": 0x10C977FE8,
        "object_flags": 0x0,
        "internal_index": 290643,
        "fname_comparison_index": 373074,
        "label": "configured MapType 2",
    },
    {
        "address": 0x7692CD190,
        "class_pointer": 0x78B5A6C10,
        "vtable_pointer": 0x10C977FE8,
        "object_flags": 0x0,
        "internal_index": 291017,
        "fname_comparison_index": 373074,
        "label": "configured MapType 3",
    },
    {
        "address": 0x788B10B50,
        "class_pointer": 0x78B5A6C10,
        "vtable_pointer": 0x10C977FE8,
        "object_flags": 0x31,
        "internal_index": 45911,
        "fname_comparison_index": 1711570,
        "label": "unconfigured MapType 0",
    },
)

REPORT = [
    "SILVER PALACE CORE ADDRESS-SPACE PROBE",
    "======================================",
    "Purpose: CP1 only; validate Mach-O core VA-to-file mapping.",
    "Mode: read-only mmap; no process attach, no game access, no core writes.",
    f"Core={CORE}",
    f"ExpectedHistoricalCoreBytes={EXPECTED_CORE_BYTES}",
    "",
]


@dataclass(frozen=True)
class Segment:
    index: int
    name: str
    vmaddr: int
    vmsize: int
    fileoff: int
    filesize: int
    maxprot: int
    initprot: int
    flags: int

    @property
    def vm_end(self):
        return self.vmaddr + self.vmsize

    @property
    def file_vm_end(self):
        return self.vmaddr + self.filesize

    @property
    def file_end(self):
        return self.fileoff + self.filesize


@dataclass(frozen=True)
class AddressRange:
    start: int
    end: int
    segment: Segment


@dataclass
class ReadResult:
    status: str
    data: bytes
    requested_address: int
    requested_size: int
    failure_address: int = 0
    detail: str = ""


def fail(message):
    raise RuntimeError(message)


def clean_segment_name(raw):
    return raw.split(b"\0", 1)[0].decode("ascii", errors="replace")


def parse_core_segments(data, file_size):
    if file_size < MACH_HEADER_64.size:
        fail("Core is smaller than mach_header_64")

    header = MACH_HEADER_64.unpack_from(data, 0)
    magic, cpu, subtype, filetype, ncmds, sizeofcmds, flags, reserved = header

    if magic != MH_MAGIC_64:
        fail(f"Unexpected Mach-O magic: 0x{magic:X}")
    if cpu != CPU_TYPE_ARM64:
        fail(f"Expected ARM64 CPU type 0x{CPU_TYPE_ARM64:X}, got 0x{cpu:X}")
    if filetype != MH_CORE:
        fail(f"Expected MH_CORE filetype {MH_CORE}, got {filetype}")
    if ncmds <= 0 or ncmds > MAX_LOAD_COMMANDS:
        fail(f"Invalid load command count: {ncmds}")
    if sizeofcmds <= 0 or sizeofcmds > MAX_LOAD_COMMAND_BYTES:
        fail(f"Invalid load command byte size: {sizeofcmds}")

    commands_start = MACH_HEADER_64.size
    commands_end = commands_start + sizeofcmds
    if commands_end > file_size:
        fail("Mach-O load-command area extends beyond the core file")

    segments = []
    offset = commands_start
    segment_index = 0

    for command_index in range(ncmds):
        if offset + LOAD_COMMAND.size > commands_end:
            fail(f"Load command {command_index} header exceeds sizeofcmds")

        cmd, cmdsize = LOAD_COMMAND.unpack_from(data, offset)
        if cmdsize < LOAD_COMMAND.size or offset + cmdsize > commands_end:
            fail(f"Malformed load command {command_index}: cmdsize={cmdsize}")

        if cmd == LC_SEGMENT_64:
            if cmdsize < SEGMENT_COMMAND_64.size:
                fail(f"Short LC_SEGMENT_64 at load command {command_index}")

            raw = SEGMENT_COMMAND_64.unpack_from(data, offset)
            if raw[0] != LC_SEGMENT_64 or raw[1] != cmdsize:
                fail(f"Invalid LC_SEGMENT_64 header at command {command_index}")

            seg = Segment(
                index=segment_index,
                name=clean_segment_name(raw[2]),
                vmaddr=raw[3],
                vmsize=raw[4],
                fileoff=raw[5],
                filesize=raw[6],
                maxprot=raw[7],
                initprot=raw[8],
                flags=raw[10],
            )
            segment_index += 1

            if seg.vmaddr > U64_MAX or seg.vmsize > U64_MAX:
                fail(f"Out-of-range VM values in segment {seg.index}")
            if seg.vmaddr + seg.vmsize > U64_MAX + 1:
                fail(f"Virtual range overflow in segment {seg.index}")
            if seg.filesize > seg.vmsize:
                fail(
                    f"Segment {seg.index} filesize exceeds vmsize: "
                    f"0x{seg.filesize:X} > 0x{seg.vmsize:X}"
                )
            if seg.fileoff + seg.filesize > file_size:
                fail(
                    f"Segment {seg.index} file range exceeds core: "
                    f"0x{seg.fileoff:X}+0x{seg.filesize:X} > 0x{file_size:X}"
                )

            segments.append(seg)

        offset += cmdsize

    if offset != commands_end:
        fail(
            f"Load-command cursor mismatch: parsed_end=0x{offset:X}, "
            f"declared_end=0x{commands_end:X}"
        )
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
        },
        "segments": segments,
    }


def build_ranges(segments, use_file_backed):
    ranges = []
    for seg in segments:
        length = seg.filesize if use_file_backed else seg.vmsize
        if length:
            ranges.append(AddressRange(seg.vmaddr, seg.vmaddr + length, seg))
    ranges.sort(key=lambda item: (item.start, item.end, item.segment.index))
    return ranges


def build_prefix_max_end(ranges):
    maximum = 0
    prefix = []
    for item in ranges:
        maximum = max(maximum, item.end)
        prefix.append(maximum)
    return prefix


def find_covering(ranges, starts, prefix_max_end, address):
    right = bisect.bisect_right(starts, address)
    found = []
    index = right - 1

    while index >= 0 and prefix_max_end[index] > address:
        item = ranges[index]
        if item.start <= address < item.end:
            found.append(item)
        index -= 1

    return found


def overlap_summary(ranges):
    maximum_end = -1
    maximum_owner = None
    overlapping_ranges = 0
    examples = []

    for item in ranges:
        if item.start < maximum_end:
            overlapping_ranges += 1
            examples.append((maximum_owner, item))
        if item.end > maximum_end:
            maximum_end = item.end
            maximum_owner = item

    return overlapping_ranges, examples


def interval_gaps(ranges):
    gaps = []
    if not ranges:
        return gaps

    maximum_end = ranges[0].end
    for item in ranges[1:]:
        if item.start > maximum_end:
            gaps.append((maximum_end, item.start))
        if item.end > maximum_end:
            maximum_end = item.end
    return gaps


class CoreAddressSpace:
    def __init__(self, data, segments, file_size):
        self.data = data
        self.file_size = file_size
        self.segments = segments
        self.virtual_ranges = build_ranges(segments, False)
        self.file_ranges = build_ranges(segments, True)
        self.virtual_starts = [item.start for item in self.virtual_ranges]
        self.file_starts = [item.start for item in self.file_ranges]
        self.virtual_prefix_max_end = build_prefix_max_end(self.virtual_ranges)
        self.file_prefix_max_end = build_prefix_max_end(self.file_ranges)

        self.virtual_overlap_count, self.virtual_overlap_examples = overlap_summary(
            self.virtual_ranges
        )
        self.file_overlap_count, self.file_overlap_examples = overlap_summary(
            self.file_ranges
        )

        self.read_requests = 0
        self.read_successes = 0
        self.read_failures = 0
        self.bytes_returned = 0

    def covering_virtual(self, address):
        return find_covering(
            self.virtual_ranges,
            self.virtual_starts,
            self.virtual_prefix_max_end,
            address,
        )

    def classify(self, address):
        matches = self.covering_virtual(address)
        if len(matches) > 1:
            return "AMBIGUOUS", matches
        if not matches:
            return "UNMAPPED", []
        seg = matches[0].segment
        if address < seg.vmaddr + seg.filesize:
            file_matches = find_covering(
                self.file_ranges,
                self.file_starts,
                self.file_prefix_max_end,
                address,
            )
            if len(file_matches) > 1:
                return "AMBIGUOUS", file_matches
            if len(file_matches) == 1 and file_matches[0].segment.index == seg.index:
                return "FILE_BACKED", matches
        return "NOT_FILE_BACKED", matches

    def legacy_linear_read(self, address, size):
        output = bytearray()
        current = address
        remaining = size
        while remaining:
            matches = [
                seg for seg in self.segments
                if seg.vmaddr <= current < seg.vmaddr + seg.filesize
            ]
            if len(matches) != 1:
                return None, "AMBIGUOUS" if matches else "UNMAPPED"
            seg = matches[0]
            count = min(remaining, seg.vmaddr + seg.filesize - current)
            file_offset = seg.fileoff + (current - seg.vmaddr)
            file_end = file_offset + count
            if file_offset < 0 or file_end > self.file_size:
                return None, "FILE_RANGE_INVALID"
            output.extend(self.data[file_offset:file_end])
            current += count
            remaining -= count
        return bytes(output), "OK"

    def read(self, address, size):
        self.read_requests += 1
        if address < 0 or size < 0 or address > U64_MAX or address + size > U64_MAX + 1:
            self.read_failures += 1
            return ReadResult("INVALID_RANGE", b"", address, size, address, "address/size outside uint64 range")
        if size == 0:
            self.read_successes += 1
            return ReadResult("OK", b"", address, size)

        output = bytearray()
        current = address
        remaining = size

        while remaining:
            virtual_matches = self.covering_virtual(current)
            if len(virtual_matches) > 1:
                self.read_failures += 1
                return ReadResult(
                    "AMBIGUOUS",
                    bytes(output),
                    address,
                    size,
                    current,
                    f"{len(virtual_matches)} virtual segments cover this address",
                )
            if not virtual_matches:
                self.read_failures += 1
                return ReadResult(
                    "UNMAPPED",
                    bytes(output),
                    address,
                    size,
                    current,
                    "no LC_SEGMENT_64 vmsize range covers this address",
                )

            seg = virtual_matches[0].segment
            if current >= seg.vmaddr + seg.filesize:
                self.read_failures += 1
                return ReadResult(
                    "NOT_FILE_BACKED",
                    bytes(output),
                    address,
                    size,
                    current,
                    f"address is inside segment {seg.index} vmsize but outside its filesize",
                )

            file_matches = find_covering(
                self.file_ranges,
                self.file_starts,
                self.file_prefix_max_end,
                current,
            )
            if len(file_matches) != 1 or file_matches[0].segment.index != seg.index:
                self.read_failures += 1
                return ReadResult(
                    "AMBIGUOUS",
                    bytes(output),
                    address,
                    size,
                    current,
                    "file-backed index does not uniquely resolve to the virtual segment",
                )

            available = seg.vmaddr + seg.filesize - current
            count = min(remaining, available)
            file_offset = seg.fileoff + (current - seg.vmaddr)
            file_end = file_offset + count

            if file_offset < 0 or file_end > self.file_size:
                self.read_failures += 1
                return ReadResult(
                    "FILE_RANGE_INVALID",
                    bytes(output),
                    address,
                    size,
                    current,
                    f"file offset 0x{file_offset:X}..0x{file_end:X} is outside file",
                )

            output.extend(self.data[file_offset:file_end])
            current += count
            remaining -= count

        result = bytes(output)
        self.read_successes += 1
        self.bytes_returned += len(result)
        return ReadResult("OK", result, address, size)


def append_segment_line(lines, item):
    seg = item.segment
    lines.append(
        f"  segment={seg.index} name={seg.name or '<anonymous>'} "
        f"vm=0x{seg.vmaddr:X} vmsize=0x{seg.vmsize:X} "
        f"fileoff=0x{seg.fileoff:X} filesize=0x{seg.filesize:X} "
        f"initprot=0x{seg.initprot:X}"
    )


def verify_control_object(space, spec, lines):
    address = spec["address"]
    read = space.read(address, 0x28)
    lines.append(f"CONTROL_OBJECT {spec['label']} @ 0x{address:X}")
    lines.append(f"  ReadStatus={read.status} BytesReturned={len(read.data)}/40")

    if read.status != "OK":
        lines.append(f"  FailureVA=0x{read.failure_address:X} Detail={read.detail}")
        lines.append("  Validation=UNREADABLE")
        return False

    raw = read.data
    legacy_raw, legacy_status = space.legacy_linear_read(address, 0x28)
    legacy_match = legacy_status == "OK" and legacy_raw == raw
    lines.append(f"  LegacyLinearParity={legacy_status} Match={'YES' if legacy_match else 'NO'}")

    vtable = struct.unpack_from("<Q", raw, 0x00)[0]
    flags = struct.unpack_from("<I", raw, 0x08)[0]
    internal_index = struct.unpack_from("<i", raw, 0x0C)[0]
    class_pointer = struct.unpack_from("<Q", raw, 0x10)[0]
    name_words = struct.unpack_from("<II", raw, 0x18)

    lines.append(f"  VTable=0x{vtable:X} expected=0x{spec['vtable_pointer']:X}")
    lines.append(f"  ObjectFlags=0x{flags:X} expected=0x{spec['object_flags']:X}")
    lines.append(f"  InternalIndex={internal_index} expected={spec['internal_index']}")
    lines.append(f"  ClassPrivate=0x{class_pointer:X} expected=0x{spec['class_pointer']:X}")
    lines.append(
        f"  NameRawWords=({name_words[0]},{name_words[1]}) "
        f"historical_first_word={spec['fname_comparison_index']}"
    )

    checks = [
        vtable == spec["vtable_pointer"],
        flags == spec["object_flags"],
        internal_index == spec["internal_index"],
        class_pointer == spec["class_pointer"],
        name_words[0] == spec["fname_comparison_index"],
        legacy_match,
    ]

    for label, pointer in (
        ("ClassPrivate", class_pointer),
        ("VTable", vtable),
    ):
        status, _ = space.classify(pointer)
        target_read = space.read(pointer, 8)
        target_ok = status == "FILE_BACKED" and target_read.status == "OK"
        lines.append(
            f"  {label}TargetMapping={status} target=0x{pointer:X} "
            f"Read8={target_read.status}"
        )
        checks.append(target_ok)

    valid = all(checks)
    lines.append(
        "  Validation=" + ("MATCHES_ARCHIVED_CONTROL_VALUES" if valid else "MISMATCH")
    )
    return valid


def verify_special_ranges(space, lines):
    lines.append("SPECIAL_READER_TESTS")

    status, _ = space.classify(U64_MAX)
    lines.append(f"  HighInvalidVA=0x{U64_MAX:X} Classification={status}")
    invalid_ok = status == "UNMAPPED"

    tail_test = "NOT_AVAILABLE"
    for item in space.virtual_ranges:
        seg = item.segment
        if seg.vmsize <= seg.filesize:
            continue
        candidate = seg.vmaddr + seg.filesize
        matches = space.covering_virtual(candidate)
        if len(matches) != 1 or matches[0].segment.index != seg.index:
            continue
        test = space.read(candidate, 1)
        tail_test = test.status
        lines.append(
            f"  VMSIZE_ONLY_VA=0x{candidate:X} segment={seg.index} "
            f"ReadStatus={test.status}"
        )
        break

    if tail_test == "NOT_AVAILABLE":
        lines.append("  VMSIZE_ONLY_VA=NO_UNAMBIGUOUS_FILELESS_TAIL_AVAILABLE")
        virtual_tail_ok = True
    else:
        virtual_tail_ok = tail_test == "NOT_FILE_BACKED"

    boundary_test = "NOT_AVAILABLE"
    ordered = sorted(space.file_ranges, key=lambda x: (x.start, x.end))
    for left, right in zip(ordered, ordered[1:]):
        if left.end != right.start:
            continue
        left_cover = space.covering_virtual(left.end - 1)
        right_cover = space.covering_virtual(right.start)
        if (
            len(left_cover) != 1
            or left_cover[0].segment.index != left.segment.index
            or len(right_cover) != 1
            or right_cover[0].segment.index != right.segment.index
        ):
            continue
        start = left.end - 8
        result = space.read(start, 16)
        boundary_test = result.status
        lines.append(
            f"  CONTIGUOUS_BOUNDARY_TEST left_segment={left.segment.index} "
            f"right_segment={right.segment.index} start=0x{start:X} "
            f"status={result.status} bytes={len(result.data)}/16"
        )
        break

    if boundary_test == "NOT_AVAILABLE":
        lines.append("  CONTIGUOUS_BOUNDARY_TEST=NO_UNAMBIGUOUS_ADJACENT_RANGES")
        boundary_ok = True
    else:
        boundary_ok = boundary_test == "OK"

    special_ok = invalid_ok and virtual_tail_ok and boundary_ok
    lines.append("  SpecialTests=" + ("PASS" if special_ok else "PARTIAL"))
    return special_ok


def run():
    if not CORE.is_file():
        fail(f"Existing core not found: {CORE}")
    file_size = CORE.stat().st_size
    REPORT.append(f"CoreBytes={file_size}")
    if file_size != EXPECTED_CORE_BYTES:
        REPORT.append(
            f"WARNING: historical size differs; expected={EXPECTED_CORE_BYTES} actual={file_size}"
        )

    fd = os.open(CORE, os.O_RDONLY)
    try:
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed = parse_core_segments(data, file_size)
            header = parsed["header"]
            segments = parsed["segments"]

            REPORT.extend([
                f"MachMagic=0x{header['magic']:X}",
                f"CPUType=0x{header['cpu']:X}",
                f"FileType={header['filetype']} (MH_CORE)",
                f"LoadCommands={header['ncmds']}",
                f"LoadCommandBytes={header['sizeofcmds']}",
                f"SegmentCommands={len(segments)}",
                f"FileBackedSegments={sum(1 for seg in segments if seg.filesize > 0)}",
                f"VMSIZEOnlySegments={sum(1 for seg in segments if seg.vmsize > seg.filesize)}",
                f"TotalVMSIZEBytes={sum(seg.vmsize for seg in segments)}",
                f"TotalFileBackedBytes={sum(seg.filesize for seg in segments)}",
            ])

            space = CoreAddressSpace(data, segments, file_size)

            virtual_overlap_count, virtual_overlap_examples = space.virtual_overlap_count, space.virtual_overlap_examples
            file_overlap_count, file_overlap_examples = space.file_overlap_count, space.file_overlap_examples

            virtual_gaps = interval_gaps(space.virtual_ranges)
            file_gaps = interval_gaps(space.file_ranges)
            vmsize_tails = [seg for seg in segments if seg.vmsize > seg.filesize]

            REPORT.extend([
                "",
                "INDEX",
                f"VirtualRanges={len(space.virtual_ranges)}",
                f"FileBackedRanges={len(space.file_ranges)}",
                "Lookup=bisection over sorted starts + prefix-max-end disambiguation",
                f"VirtualRangesWithOverlap={virtual_overlap_count}",
                f"FileBackedRangesWithOverlap={file_overlap_count}",
            ])
            REPORT.extend([
                f"VirtualUnionGaps={len(virtual_gaps)}",
                f"FileBackedVAUnionGaps={len(file_gaps)}",
                f"VMSIZEOnlySegmentTails={len(vmsize_tails)}",
            ])

            if virtual_gaps:
                REPORT.append("VirtualUnionGapRanges:")
                for start, end in virtual_gaps:
                    REPORT.append(f"  [0x{start:X},0x{end:X}) bytes=0x{end-start:X}")
            if file_gaps:
                REPORT.append("FileBackedVAUnionGapRanges:")
                for start, end in file_gaps:
                    REPORT.append(f"  [0x{start:X},0x{end:X}) bytes=0x{end-start:X}")
            if vmsize_tails:
                REPORT.append("VMSIZEOnlySegmentTails:")
                for seg in vmsize_tails:
                    REPORT.append(
                        f"  segment={seg.index} VA=[0x{seg.vmaddr + seg.filesize:X},"
                        f"0x{seg.vm_end:X}) bytes=0x{seg.vmsize-seg.filesize:X}"
                    )

            if virtual_overlap_examples:
                REPORT.append("VirtualOverlapExamples:")
                for left, right in virtual_overlap_examples:
                    REPORT.append(
                        f"  seg{left.segment.index} [0x{left.start:X},0x{left.end:X}) "
                        f"overlaps seg{right.segment.index} "
                        f"[0x{right.start:X},0x{right.end:X})"
                    )
            if file_overlap_examples:
                REPORT.append("FileBackedOverlapExamples:")
                for left, right in file_overlap_examples:
                    REPORT.append(
                        f"  seg{left.segment.index} [0x{left.start:X},0x{left.end:X}) "
                        f"overlaps seg{right.segment.index} "
                        f"[0x{right.start:X},0x{right.end:X})"
                    )

            REPORT.append("")
            REPORT.append("CONTROL OBJECT VALIDATION")
            control_results = [
                verify_control_object(space, spec, REPORT)
                for spec in CONTROL_OBJECTS
            ]

            REPORT.append("")
            special_ok = verify_special_ranges(space, REPORT)

            REPORT.extend([
                "",
                "READ STATISTICS",
                f"ReadRequests={space.read_requests}",
                f"ReadSuccesses={space.read_successes}",
                f"ReadFailures={space.read_failures}",
                f"BytesReturned={space.bytes_returned}",
                f"ControlObjectsMatching={sum(1 for result in control_results if result)}/{len(control_results)}",
                f"SpecialReaderTests={'PASS' if special_ok else 'PARTIAL'}",
                f"VirtualOverlapAmbiguities={virtual_overlap_count}",
                f"FileBackedOverlapAmbiguities={file_overlap_count}",
                "CoreAccess=read-only",
                "CoreModified=NO",
                "NewCoreCapture=NO",
                "ProcessAttached=NO",
                "GameMemoryWritten=NO",
                "IDAChanged=NO",
            ])

            all_controls_ok = all(control_results)
            no_file_overlap = space.file_overlap_count == 0
            status = "COMPLETE" if all_controls_ok and special_ok and no_file_overlap else "PARTIAL"
            REPORT.append(f"STATUS={status}")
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
            "STATUS=FAILED",
            f"REASON={type(exc).__name__}: {exc}",
            "TRACEBACK:",
            traceback.format_exc().rstrip(),
            "CoreModified=NO",
            "NewCoreCapture=NO",
            "ProcessAttached=NO",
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
