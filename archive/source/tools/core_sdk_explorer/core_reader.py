#!/usr/bin/env python3
from __future__ import annotations

import argparse
import mmap
import os
import stat
import struct
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MH_MAGIC_64 = 0xFEEDFACF
MH_CORE = 4
CPU_TYPE_ARM64 = 0x0100000C
LC_SEGMENT_64 = 0x19
LC_UUID = 0x1B
LC_NOTE = 0x31
U64_MAX = (1 << 64) - 1
MAX_LOAD_COMMANDS = 100_000
MAX_LOAD_COMMAND_BYTES = 64 * 1024 * 1024
MAX_IMAGE_COUNT = 20_000
MAX_SEGMENT_COUNT = 1_000
MAX_PATH_BYTES = 16 * 1024

MACH_HEADER_64 = struct.Struct("<IiiIIIII")
LOAD_COMMAND = struct.Struct("<II")
SEGMENT_COMMAND_64 = struct.Struct("<II16sQQQQiiII")
NOTE_COMMAND_64 = struct.Struct("<II16sQQ")
UUID_COMMAND = struct.Struct("<II16s")
ALL_IMAGE_INFOS_HEADER = struct.Struct("<IIQII")
IMAGE_ENTRY = struct.Struct("<Q16sQQII")
SEGMENT_VMADDR = struct.Struct("<16sQQ")


class CoreFormatError(ValueError):
    pass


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
    def vm_end(self) -> int:
        return self.vmaddr + self.vmsize

    @property
    def file_vm_end(self) -> int:
        return self.vmaddr + self.filesize

    @property
    def file_end(self) -> int:
        return self.fileoff + self.filesize


@dataclass(frozen=True)
class AddressRange:
    start: int
    end: int
    segment: Segment


@dataclass(frozen=True)
class ReadResult:
    status: str
    data: bytes
    requested_address: int
    requested_size: int
    failure_address: int = 0
    detail: str = ""


def fail(message: str) -> None:
    raise CoreFormatError(message)


def clean_fixed(raw: bytes) -> str:
    return raw.split(b"\0", 1)[0].decode("ascii", errors="replace")


def _validate_command_area(data: Any, file_size: int) -> tuple[tuple[int, ...], int, int]:
    if file_size < 0 or len(data) != file_size:
        fail("Mapped data length does not match the declared core file size")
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
    return header, commands_start, commands_end


def parse_macho_core(data: Any, file_size: int) -> dict[str, Any]:
    header, commands_start, commands_end = _validate_command_area(data, file_size)
    magic, cpu, subtype, filetype, ncmds, sizeofcmds, flags, reserved = header
    segments: list[Segment] = []
    notes: list[dict[str, Any]] = []
    uuids: list[str] = []
    command_counts: Counter[int] = Counter()
    unknown_commands: Counter[int] = Counter()
    cursor = commands_start

    for command_index in range(ncmds):
        if cursor + LOAD_COMMAND.size > commands_end:
            fail(f"Load command {command_index} header exceeds sizeofcmds")
        command, command_size = LOAD_COMMAND.unpack_from(data, cursor)
        if command_size < LOAD_COMMAND.size or cursor + command_size > commands_end:
            fail(f"Malformed load command {command_index}: cmdsize={command_size}")
        command_counts[command] += 1

        if command == LC_SEGMENT_64:
            if command_size < SEGMENT_COMMAND_64.size:
                fail(f"Short LC_SEGMENT_64 at load command {command_index}")
            raw = SEGMENT_COMMAND_64.unpack_from(data, cursor)
            if raw[0] != LC_SEGMENT_64 or raw[1] != command_size:
                fail(f"Invalid LC_SEGMENT_64 header at command {command_index}")
            segment = Segment(
                index=len(segments),
                name=clean_fixed(raw[2]),
                vmaddr=raw[3],
                vmsize=raw[4],
                fileoff=raw[5],
                filesize=raw[6],
                maxprot=raw[7],
                initprot=raw[8],
                flags=raw[10],
            )
            if segment.vmaddr + segment.vmsize > U64_MAX + 1:
                fail(f"Virtual range overflow in segment {segment.index}")
            if segment.filesize > segment.vmsize:
                fail(f"Segment {segment.index} filesize exceeds vmsize")
            if segment.fileoff + segment.filesize > file_size:
                fail(f"Segment {segment.index} file range exceeds the core file")
            minimum_command_size = SEGMENT_COMMAND_64.size + raw[9] * 80
            if command_size < minimum_command_size:
                fail(f"Section table exceeds cmdsize in segment {segment.index}")
            segments.append(segment)

        elif command == LC_NOTE:
            if command_size < NOTE_COMMAND_64.size:
                fail(f"Short LC_NOTE command {command_index}")
            _, _, owner_raw, note_offset, note_size = NOTE_COMMAND_64.unpack_from(data, cursor)
            if note_offset > file_size or note_size > file_size - note_offset:
                fail(f"LC_NOTE {clean_fixed(owner_raw)!r} payload exceeds core file")
            notes.append({
                "owner": clean_fixed(owner_raw),
                "offset": note_offset,
                "size": note_size,
                "command_index": command_index,
            })

        elif command == LC_UUID:
            if command_size < UUID_COMMAND.size:
                fail(f"Short LC_UUID command {command_index}")
            _, _, uuid_raw = UUID_COMMAND.unpack_from(data, cursor)
            uuids.append(uuid_raw.hex())

        else:
            unknown_commands[command] += 1

        cursor += command_size

    if cursor != commands_end:
        fail("Mach-O load-command cursor does not match sizeofcmds")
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
        "command_counts": dict(command_counts),
        "unknown_commands": dict(unknown_commands),
    }


def parse_all_image_infos(data: Any, notes: list[dict[str, Any]]) -> dict[str, Any]:
    matching = [note for note in notes if note["owner"] == "all image infos"]
    if not matching:
        return {"status": "NOT_PRESENT", "entries": [], "image_count": 0}
    if len(matching) != 1:
        return {
            "status": "AMBIGUOUS",
            "entries": [],
            "image_count": 0,
            "note_count": len(matching),
        }

    note = matching[0]
    note_offset = note["offset"]
    note_size = note["size"]
    file_size = len(data)
    note_end = note_offset + note_size
    if note_offset < 0 or note_size < 0 or note_end > file_size:
        fail("all image infos note range is outside the core file")
    if note_size < ALL_IMAGE_INFOS_HEADER.size:
        fail("all image infos note is shorter than its header")

    version, image_count, entries_offset, entry_size, unused = (
        ALL_IMAGE_INFOS_HEADER.unpack_from(data, note_offset)
    )
    if version != 1:
        fail(f"Unsupported all image infos payload version: {version}")
    if image_count > MAX_IMAGE_COUNT:
        fail(f"Implausible image count: {image_count}")
    if entry_size != IMAGE_ENTRY.size:
        fail(f"Unexpected image_entry size: {entry_size}")

    # LLDB's all-image-infos format stores absolute core-file offsets in the
    # header and image entries. Validate referenced records against the whole
    # core file, not merely against the LC_NOTE range.
    expected_entries_offset = note_offset + ALL_IMAGE_INFOS_HEADER.size
    if entries_offset != expected_entries_offset:
        fail("Unexpected all image infos entries_fileoff")
    entries_bytes = image_count * entry_size
    if entries_offset > file_size or entries_bytes > file_size - entries_offset:
        fail(
            "Image-entry array extends beyond core file: "
            f"count={image_count} entry_size={entry_size} "
            f"entries_offset=0x{entries_offset:X} file_size=0x{file_size:X}"
        )
    entries_end = entries_offset + entries_bytes

    entries: list[dict[str, Any]] = []
    total_segments = 0
    paths_unavailable = 0
    for index in range(image_count):
        entry_offset = entries_offset + index * entry_size
        filepath_offset, uuid_raw, load_address, segment_array_offset, segment_count, executing = (
            IMAGE_ENTRY.unpack_from(data, entry_offset)
        )
        if segment_count > MAX_SEGMENT_COUNT:
            fail(f"Image {index} has implausible segment count {segment_count}")

        path = None
        if filepath_offset != U64_MAX:
            if filepath_offset < entries_end or filepath_offset >= file_size:
                fail(f"Image {index} path offset is outside core file")
            path_end = min(file_size, filepath_offset + MAX_PATH_BYTES)
            terminator = data.find(b"\0", filepath_offset, path_end)
            if terminator < 0:
                fail(f"Image {index} path is not terminated within core-file bounds")
            path = bytes(data[filepath_offset:terminator]).decode("utf-8", errors="replace")
        else:
            paths_unavailable += 1

        image_segments: list[dict[str, Any]] = []
        if segment_count:
            segment_bytes = segment_count * SEGMENT_VMADDR.size
            if segment_array_offset == U64_MAX:
                fail(f"Image {index} has segments but no segment-array offset")
            if (
                segment_array_offset < entries_end
                or segment_array_offset > file_size
                or segment_bytes > file_size - segment_array_offset
            ):
                fail(f"Image {index} segment array is outside core-file bounds")
            for segment_index in range(segment_count):
                segment_offset = segment_array_offset + segment_index * SEGMENT_VMADDR.size
                name_raw, vmaddr, segment_unused = SEGMENT_VMADDR.unpack_from(data, segment_offset)
                image_segments.append({
                    "name": clean_fixed(name_raw),
                    "vmaddr": vmaddr,
                    "unused": segment_unused,
                })
        elif segment_array_offset not in (0, U64_MAX):
            if segment_array_offset < entries_end or segment_array_offset > file_size:
                fail(f"Image {index} empty segment-array offset is outside core file")

        if executing not in (0, 1):
            fail(f"Image {index} has non-boolean currently_executing={executing}")
        entries.append({
            "index": index,
            "path": path,
            "uuid": uuid_raw.hex(),
            "load_address": load_address,
            "segment_count": segment_count,
            "currently_executing": executing,
            "segments": image_segments,
        })
        total_segments += segment_count

    return {
        "status": "OK",
        "version": version,
        "image_count": image_count,
        "entry_size": entry_size,
        "total_segments": total_segments,
        "paths_unavailable": paths_unavailable,
        "entries": entries,
        "note_count": 1,
    }

def parse_optional_image_infos(data: Any, notes: list[dict[str, Any]]) -> dict[str, Any]:
    try:
        return parse_all_image_infos(data, notes)
    except CoreFormatError as exc:
        matching = [note for note in notes if note["owner"] == "all image infos"]
        return {
            "status": "UNSUPPORTED",
            "entries": [],
            "image_count": 0,
            "note_count": len(matching),
            "error": str(exc),
            "notes": matching,
        }


def build_ranges(segments: list[Segment], file_backed: bool) -> list[AddressRange]:
    ranges = []
    for segment in segments:
        length = segment.filesize if file_backed else segment.vmsize
        if length:
            ranges.append(AddressRange(segment.vmaddr, segment.vmaddr + length, segment))
    ranges.sort(key=lambda item: (item.start, item.end, item.segment.index))
    return ranges


def build_prefix_max_end(ranges: list[AddressRange]) -> list[int]:
    maximum = 0
    prefix = []
    for item in ranges:
        maximum = max(maximum, item.end)
        prefix.append(maximum)
    return prefix


def find_covering(
    ranges: list[AddressRange],
    starts: list[int],
    prefix_max_end: list[int],
    address: int,
) -> list[AddressRange]:
    import bisect

    right = bisect.bisect_right(starts, address)
    found = []
    index = right - 1
    while index >= 0 and prefix_max_end[index] > address:
        item = ranges[index]
        if item.start <= address < item.end:
            found.append(item)
        index -= 1
    return found


def overlap_summary(ranges: list[AddressRange]) -> tuple[int, list[tuple[AddressRange, AddressRange]]]:
    maximum_end = -1
    maximum_owner = None
    overlap_count = 0
    examples = []
    for item in ranges:
        if item.start < maximum_end:
            overlap_count += 1
            if maximum_owner is not None:
                examples.append((maximum_owner, item))
        if item.end > maximum_end:
            maximum_end = item.end
            maximum_owner = item
    return overlap_count, examples


def interval_gaps(ranges: list[AddressRange]) -> list[tuple[int, int]]:
    if not ranges:
        return []
    gaps = []
    maximum_end = ranges[0].end
    for item in ranges[1:]:
        if item.start > maximum_end:
            gaps.append((maximum_end, item.start))
        maximum_end = max(maximum_end, item.end)
    return gaps


class CoreAddressSpace:
    def __init__(self, data: Any, segments: list[Segment], file_size: int):
        self.data = data
        self.file_size = file_size
        self.segments = segments
        self.virtual_ranges = build_ranges(segments, False)
        self.file_ranges = build_ranges(segments, True)
        self.virtual_starts = [item.start for item in self.virtual_ranges]
        self.file_starts = [item.start for item in self.file_ranges]
        self.virtual_prefix_max_end = build_prefix_max_end(self.virtual_ranges)
        self.file_prefix_max_end = build_prefix_max_end(self.file_ranges)
        self.virtual_overlap_count, self.virtual_overlap_examples = overlap_summary(self.virtual_ranges)
        self.file_overlap_count, self.file_overlap_examples = overlap_summary(self.file_ranges)
        self.read_requests = 0
        self.read_successes = 0
        self.read_failures = 0
        self.bytes_returned = 0

    def covering_virtual(self, address: int) -> list[AddressRange]:
        return find_covering(
            self.virtual_ranges,
            self.virtual_starts,
            self.virtual_prefix_max_end,
            address,
        )

    def classify(self, address: int) -> tuple[str, list[AddressRange]]:
        matches = self.covering_virtual(address)
        if len(matches) > 1:
            return "AMBIGUOUS", matches
        if not matches:
            return "UNMAPPED", []
        segment = matches[0].segment
        if address < segment.vmaddr + segment.filesize:
            file_matches = find_covering(
                self.file_ranges,
                self.file_starts,
                self.file_prefix_max_end,
                address,
            )
            if len(file_matches) > 1:
                return "AMBIGUOUS", file_matches
            if len(file_matches) == 1 and file_matches[0].segment.index == segment.index:
                return "FILE_BACKED", matches
        return "NOT_FILE_BACKED", matches

    def read(self, address: int, size: int) -> ReadResult:
        self.read_requests += 1
        if (
            isinstance(address, bool) or isinstance(size, bool)
            or not isinstance(address, int) or not isinstance(size, int)
            or address < 0 or size < 0
            or address > U64_MAX or address + size > U64_MAX + 1
        ):
            self.read_failures += 1
            return ReadResult(
                "INVALID_RANGE", b"", address if isinstance(address, int) else 0,
                size if isinstance(size, int) else 0, 0,
                "address/size outside uint64 range or not integer",
            )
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
                    "AMBIGUOUS", bytes(output), address, size, current,
                    f"{len(virtual_matches)} virtual segments cover this address",
                )
            if not virtual_matches:
                self.read_failures += 1
                return ReadResult(
                    "UNMAPPED", bytes(output), address, size, current,
                    "no LC_SEGMENT_64 vmsize range covers this address",
                )

            segment = virtual_matches[0].segment
            if current >= segment.vmaddr + segment.filesize:
                self.read_failures += 1
                return ReadResult(
                    "NOT_FILE_BACKED", bytes(output), address, size, current,
                    f"address is inside segment {segment.index} vmsize but outside its filesize",
                )

            file_matches = find_covering(
                self.file_ranges, self.file_starts, self.file_prefix_max_end, current
            )
            if len(file_matches) != 1 or file_matches[0].segment.index != segment.index:
                self.read_failures += 1
                return ReadResult(
                    "AMBIGUOUS", bytes(output), address, size, current,
                    "file-backed index does not uniquely resolve to the virtual segment",
                )

            count = min(remaining, segment.vmaddr + segment.filesize - current)
            file_offset = segment.fileoff + (current - segment.vmaddr)
            file_end = file_offset + count
            if file_offset < 0 or file_end > self.file_size:
                self.read_failures += 1
                return ReadResult(
                    "FILE_RANGE_INVALID", bytes(output), address, size, current,
                    f"file offset 0x{file_offset:X}..0x{file_end:X} is outside file",
                )
            output.extend(self.data[file_offset:file_end])
            current += count
            remaining -= count

        result = bytes(output)
        self.read_successes += 1
        self.bytes_returned += len(result)
        return ReadResult("OK", result, address, size)


def parse_embedded_image_identity(space: CoreAddressSpace, image: dict[str, Any]) -> dict[str, Any]:
    runtime_header = image["load_address"]
    first = space.read(runtime_header, MACH_HEADER_64.size)
    if first.status != "OK":
        fail(f"Cannot read embedded image header at 0x{runtime_header:X}: {first.status}")
    header = MACH_HEADER_64.unpack(first.data)
    magic, cpu, subtype, filetype, ncmds, sizeofcmds, flags, reserved = header
    if magic != MH_MAGIC_64:
        fail(f"Image at 0x{runtime_header:X} has invalid Mach-O magic 0x{magic:X}")
    if cpu != CPU_TYPE_ARM64:
        fail(f"Image at 0x{runtime_header:X} is not ARM64: 0x{cpu:X}")
    if ncmds <= 0 or ncmds > MAX_LOAD_COMMANDS:
        fail("Embedded image has invalid load command count")
    if sizeofcmds <= 0 or sizeofcmds > MAX_LOAD_COMMAND_BYTES:
        fail("Embedded image has invalid load command byte size")
    command_bytes = space.read(runtime_header + MACH_HEADER_64.size, sizeofcmds)
    if command_bytes.status != "OK":
        fail(f"Cannot read embedded image load commands: {command_bytes.status}")

    cursor = 0
    segments: list[dict[str, Any]] = []
    uuids: list[str] = []
    for command_index in range(ncmds):
        if cursor + LOAD_COMMAND.size > sizeofcmds:
            fail(f"Embedded image command {command_index} header exceeds sizeofcmds")
        command, command_size = LOAD_COMMAND.unpack_from(command_bytes.data, cursor)
        if command_size < LOAD_COMMAND.size or cursor + command_size > sizeofcmds:
            fail(f"Malformed embedded image command {command_index}")
        if command == LC_SEGMENT_64:
            if command_size < SEGMENT_COMMAND_64.size:
                fail(f"Short embedded LC_SEGMENT_64 at command {command_index}")
            raw = SEGMENT_COMMAND_64.unpack_from(command_bytes.data, cursor)
            minimum = SEGMENT_COMMAND_64.size + raw[9] * 80
            if command_size < minimum:
                fail(f"Embedded image section table exceeds command {command_index}")
            segments.append({
                "name": clean_fixed(raw[2]),
                "vmaddr": raw[3],
                "vmsize": raw[4],
                "filesize": raw[6],
            })
        elif command == LC_UUID:
            if command_size < UUID_COMMAND.size:
                fail(f"Short embedded LC_UUID at command {command_index}")
            _, _, uuid_raw = UUID_COMMAND.unpack_from(command_bytes.data, cursor)
            uuids.append(uuid_raw.hex())
        cursor += command_size
    if cursor != sizeofcmds:
        fail("Embedded image command cursor does not match sizeofcmds")

    text_segments = [segment for segment in segments if segment["name"] == "__TEXT"]
    if len(text_segments) != 1:
        fail(f"Expected one embedded __TEXT segment, found {len(text_segments)}")
    if len(uuids) != 1:
        fail(f"Expected one embedded LC_UUID, found {len(uuids)}")

    preferred_text = text_segments[0]["vmaddr"]
    slide = runtime_header - preferred_text
    if slide < 0:
        fail("Computed runtime slide is negative")
    info_text_segments = [
        segment for segment in image["segments"] if segment["name"] == "__TEXT"
    ]
    if len(info_text_segments) != 1:
        fail(f"all_image_infos has {len(info_text_segments)} __TEXT entries for image")
    runtime_text = info_text_segments[0]["vmaddr"]
    if preferred_text + slide != runtime_text:
        fail("Embedded __TEXT address does not match all_image_infos runtime mapping")

    return {
        "path": image.get("path"),
        "uuid": uuids[0],
        "cpu": cpu,
        "filetype": filetype,
        "runtime_header": runtime_header,
        "preferred_text_base": preferred_text,
        "runtime_text_base": runtime_text,
        "slide": slide,
        "segments": segments,
    }


def select_image_header_candidates(
    space: CoreAddressSpace,
    images: list[dict[str, Any]],
) -> list[tuple[dict[str, Any], str]]:
    candidates: list[tuple[dict[str, Any], str]] = []
    seen_addresses: set[int] = set()
    for image in images:
        address = image["load_address"]
        mapping_status, _ = space.classify(address)
        executing = image["currently_executing"] == 1
        if not executing and mapping_status != "FILE_BACKED":
            continue
        if address in seen_addresses:
            continue
        seen_addresses.add(address)
        candidates.append((image, mapping_status))
    return candidates


class CoreFile:
    def __init__(self, path: str | os.PathLike[str]):
        self.path = Path(path).expanduser()
        self.fd: int | None = None
        self.data: mmap.mmap | None = None
        self.file_size = 0
        self.initial_stat: os.stat_result | None = None
        self.parsed: dict[str, Any] | None = None
        self.address_space: CoreAddressSpace | None = None
        self.image_infos: dict[str, Any] = {"status": "NOT_OPEN", "entries": []}
        self.embedded_images: list[dict[str, Any]] = []

    def __enter__(self) -> CoreFile:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        self.fd = os.open(self.path, flags)
        try:
            self.initial_stat = os.fstat(self.fd)
            if not stat.S_ISREG(self.initial_stat.st_mode):
                fail("Core path is not a regular file")
            self.file_size = self.initial_stat.st_size
            if self.file_size <= 0:
                fail("Core file is empty")
            self.data = mmap.mmap(self.fd, 0, access=mmap.ACCESS_READ)
            self.parsed = parse_macho_core(self.data, self.file_size)
            self.address_space = CoreAddressSpace(
                self.data, self.parsed["segments"], self.file_size
            )
            self.image_infos = parse_optional_image_infos(
                self.data, self.parsed["notes"]
            )
            if self.image_infos["status"] == "OK":
                candidates = select_image_header_candidates(
                    self.address_space, self.image_infos["entries"]
                )
                for image, mapping_status in candidates:
                    executing = image["currently_executing"] == 1
                    try:
                        identity = parse_embedded_image_identity(self.address_space, image)
                        identity["image_index"] = image["index"]
                        identity["currently_executing"] = executing
                        identity["header_mapping_status"] = mapping_status
                        identity["identity_status"] = "PASS"
                        self.embedded_images.append(identity)
                    except (CoreFormatError, KeyError) as exc:
                        self.embedded_images.append({
                            "image_index": image["index"],
                            "path": image.get("path"),
                            "uuid": image.get("uuid"),
                            "currently_executing": executing,
                            "header_mapping_status": mapping_status,
                            "identity_status": "UNRESOLVED",
                            "error": str(exc),
                        })
            self.verify_unchanged()
            return self
        except Exception:
            self.close()
            raise

    def verify_unchanged(self) -> None:
        if self.fd is None or self.initial_stat is None:
            fail("Core file is not open")
        current = os.fstat(self.fd)
        fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
        if any(getattr(current, field) != getattr(self.initial_stat, field) for field in fields):
            fail("Core file metadata changed while it was being inspected")

    def close(self) -> None:
        if self.data is not None:
            self.data.close()
            self.data = None
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        try:
            if exc_type is None and self.fd is not None:
                self.verify_unchanged()
        finally:
            self.close()


def inspect_core(path: str | os.PathLike[str]) -> list[str]:
    lines: list[str] = []
    with CoreFile(path) as core:
        assert core.parsed is not None
        assert core.address_space is not None
        header = core.parsed["header"]
        segments: list[Segment] = core.parsed["segments"]
        space = core.address_space
        lines.extend([
            f"CORE_PATH={core.path}",
            f"CORE_BYTES={core.file_size}",
            f"CORE_MTIME_NS={core.initial_stat.st_mtime_ns if core.initial_stat else 0}",
            f"MACH_MAGIC=0x{header['magic']:X}",
            f"CPU_TYPE=0x{header['cpu']:X}",
            f"FILE_TYPE={header['filetype']}",
            f"LOAD_COMMANDS={header['ncmds']}",
            f"SEGMENT_COUNT={len(segments)}",
            f"FILE_BACKED_SEGMENTS={sum(1 for item in segments if item.filesize > 0)}",
            f"VMSIZE_ONLY_SEGMENTS={sum(1 for item in segments if item.vmsize > item.filesize)}",
            f"VIRTUAL_OVERLAP_RANGES={space.virtual_overlap_count}",
            f"FILE_BACKED_OVERLAP_RANGES={space.file_overlap_count}",
            f"VIRTUAL_GAPS={len(interval_gaps(space.virtual_ranges))}",
            f"FILE_BACKED_GAPS={len(interval_gaps(space.file_ranges))}",
            f"ALL_IMAGE_INFOS_STATUS={core.image_infos['status']}",
            f"ALL_IMAGE_INFOS_COUNT={core.image_infos.get('image_count', 0)}",
            f"ALL_IMAGE_INFOS_NOTE_COUNT={core.image_infos.get('note_count', 0)}",
            *([f"ALL_IMAGE_INFOS_ERROR={core.image_infos['error']}"] if core.image_infos.get("error") else []),
            f"EXECUTING_IMAGE_COUNT={sum(1 for item in core.image_infos.get('entries', []) if item.get('currently_executing') == 1)}",
            f"IMAGE_HEADER_PROBE_CANDIDATE_COUNT={len(core.embedded_images)}",
            f"IMAGE_IDENTITY_PASS_COUNT={sum(1 for item in core.embedded_images if item.get('identity_status') == 'PASS')}",
            f"IMAGE_IDENTITY_UNRESOLVED_COUNT={sum(1 for item in core.embedded_images if item.get('identity_status') == 'UNRESOLVED')}",
        ])
        for image in core.embedded_images:
            if image.get("identity_status") == "UNRESOLVED":
                lines.append(
                    f"IMAGE_IDENTITY index={image['image_index']} status=UNRESOLVED "
                    f"currently_executing={int(image['currently_executing'])} "
                    f"header_mapping={image['header_mapping_status']} "
                    f"uuid={image.get('uuid')} error={image.get('error')}"
                )
            else:
                lines.append(
                    f"IMAGE_IDENTITY index={image['image_index']} status=PASS "
                    f"currently_executing={int(image['currently_executing'])} "
                    f"header_mapping={image['header_mapping_status']} "
                    f"uuid={image['uuid']} preferred_text=0x{image['preferred_text_base']:X} "
                    f"runtime_text=0x{image['runtime_text_base']:X} slide=0x{image['slide']:X} "
                    f"path={image.get('path')}"
                )
        lines.extend([
            f"READ_REQUESTS={space.read_requests}",
            f"READ_SUCCESSES={space.read_successes}",
            f"READ_FAILURES={space.read_failures}",
            f"BYTES_RETURNED={space.bytes_returned}",
            "CORE_ACCESS=READ_ONLY_MMAP",
            "PROCESS_ATTACHED=NO",
            "LIVE_MEMORY_READ=NO",
            "GAME_MEMORY_WRITTEN=NO",
            "CORE_MODIFIED=NO",
            "STATUS=" + ("PARSED" if core.image_infos["status"] in ("OK", "NOT_PRESENT") else "PARSED_WITH_OPTIONAL_NOTE_WARNING"),
        ])
    return lines


def _self_test_fixture() -> tuple[bytearray, list[Segment]]:
    file_size = 0x200
    data = bytearray(file_size)
    command = SEGMENT_COMMAND_64.pack(
        LC_SEGMENT_64,
        SEGMENT_COMMAND_64.size,
        b"__TEXT\0".ljust(16, b"\0"),
        0x1000,
        0x40,
        0x100,
        0x20,
        7,
        5,
        0,
        0,
    )
    header = MACH_HEADER_64.pack(
        MH_MAGIC_64, CPU_TYPE_ARM64, 0, MH_CORE, 1, len(command), 0, 0
    )
    data[:len(header)] = header
    data[len(header):len(header) + len(command)] = command
    data[0x100:0x120] = bytes(range(0x20))
    parsed = parse_macho_core(data, file_size)
    return data, parsed["segments"]


def self_test() -> None:
    data, segments = _self_test_fixture()
    space = CoreAddressSpace(data, segments, len(data))
    if len(segments) != 1 or segments[0].name != "__TEXT":
        fail("SELF_TEST_SEGMENT_PARSE_FAILED")
    if space.classify(0x1000)[0] != "FILE_BACKED":
        fail("SELF_TEST_FILE_BACKED_CLASSIFY_FAILED")
    if space.classify(0x1020)[0] != "NOT_FILE_BACKED":
        fail("SELF_TEST_VMSIZE_TAIL_CLASSIFY_FAILED")
    if space.read(0x1008, 8).data != bytes(range(8, 16)):
        fail("SELF_TEST_VA_TO_FILE_READ_FAILED")
    if space.read(0x1020, 1).status != "NOT_FILE_BACKED":
        fail("SELF_TEST_VMSIZE_TAIL_READ_FAILED")
    if space.read(0x2000, 1).status != "UNMAPPED":
        fail("SELF_TEST_UNMAPPED_READ_FAILED")
    if space.read(U64_MAX, 2).status != "INVALID_RANGE":
        fail("SELF_TEST_OVERFLOW_READ_FAILED")

    invalid = bytearray(data)
    struct.pack_into("<I", invalid, 0, 0)
    try:
        parse_macho_core(invalid, len(invalid))
    except CoreFormatError:
        pass
    else:
        fail("SELF_TEST_INVALID_MAGIC_ACCEPTED")

    invalid_range = bytearray(data)
    struct.pack_into("<Q", invalid_range, MACH_HEADER_64.size + 24, U64_MAX)
    try:
        parse_macho_core(invalid_range, len(invalid_range))
    except CoreFormatError:
        pass
    else:
        fail("SELF_TEST_OVERFLOW_SEGMENT_ACCEPTED")

    valid_note_offset = 0x40
    empty_note = bytearray(0x100)
    struct.pack_into(
        "<IIQII", empty_note, valid_note_offset,
        1, 0, valid_note_offset + ALL_IMAGE_INFOS_HEADER.size,
        IMAGE_ENTRY.size, 0,
    )
    empty_infos = parse_optional_image_infos(empty_note, [{
        "owner": "all image infos",
        "offset": valid_note_offset,
        "size": ALL_IMAGE_INFOS_HEADER.size,
    }])
    if empty_infos["status"] != "OK" or empty_infos["image_count"] != 0:
        fail("SELF_TEST_EMPTY_IMAGE_INFOS_FAILED")

    external_payload = bytearray(0x240)
    entries_offset = valid_note_offset + ALL_IMAGE_INFOS_HEADER.size
    segment_array_offset = 0x100
    filepath_offset = 0x180
    struct.pack_into(
        "<IIQII", external_payload, valid_note_offset,
        1, 1, entries_offset, IMAGE_ENTRY.size, 0,
    )
    external_payload[entries_offset:entries_offset + IMAGE_ENTRY.size] = IMAGE_ENTRY.pack(
        filepath_offset,
        bytes(range(16)),
        0x1000,
        segment_array_offset,
        1,
        1,
    )
    external_payload[segment_array_offset:segment_array_offset + SEGMENT_VMADDR.size] = (
        SEGMENT_VMADDR.pack(b"__TEXT".ljust(16, b"\0"), 0x1000, 0)
    )
    test_path = b"/tmp/core-reader-test-image\0"
    external_payload[filepath_offset:filepath_offset + len(test_path)] = test_path
    external_infos = parse_optional_image_infos(external_payload, [{
        "owner": "all image infos",
        "offset": valid_note_offset,
        "size": ALL_IMAGE_INFOS_HEADER.size,
    }])
    if (
        external_infos["status"] != "OK"
        or external_infos["image_count"] != 1
        or external_infos["entries"][0]["path"] != "/tmp/core-reader-test-image"
        or external_infos["entries"][0]["segments"][0]["name"] != "__TEXT"
    ):
        fail("SELF_TEST_IMAGE_INFOS_ABSOLUTE_FILE_OFFSETS_FAILED")

    invalid_offsets = bytearray(0x100)
    struct.pack_into(
        "<IIQII", invalid_offsets, valid_note_offset,
        1, 1, entries_offset, IMAGE_ENTRY.size, 0,
    )
    invalid_offsets[entries_offset:entries_offset + IMAGE_ENTRY.size] = IMAGE_ENTRY.pack(
        len(invalid_offsets),
        bytes(16),
        0x1000,
        U64_MAX,
        0,
        1,
    )
    optional_infos = parse_optional_image_infos(invalid_offsets, [{
        "owner": "all image infos",
        "offset": valid_note_offset,
        "size": ALL_IMAGE_INFOS_HEADER.size,
    }])
    if optional_infos["status"] != "UNSUPPORTED" or optional_infos["entries"]:
        fail("SELF_TEST_IMAGE_INFOS_OUT_OF_FILE_OFFSET_REJECTED_FAILED")

    selected = select_image_header_candidates(space, [
        {"index": 0, "load_address": 0x1000, "currently_executing": 0},
        {"index": 1, "load_address": 0x2000, "currently_executing": 0},
        {"index": 2, "load_address": 0x2000, "currently_executing": 1},
    ])
    if [image["index"] for image, _ in selected] != [0, 2]:
        fail("SELF_TEST_IMAGE_HEADER_SELECTION_IGNORES_EXECUTING_FLAG_FAILED")

    print("CORE_READER_MACHO_SELF_TEST=PASS")
    print("CORE_READER_ADDRESS_SPACE_SELF_TEST=PASS")
    print("CORE_READER_BOUNDS_SELF_TEST=PASS")
    print("CORE_READER_IMAGE_INFOS_OPTIONAL_SELF_TEST=PASS")
    print("CORE_READER_IMAGE_INFOS_ABSOLUTE_OFFSETS_SELF_TEST=PASS")
    print("CORE_READER_IMAGE_HEADER_SELECTION_SELF_TEST=PASS")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Version-independent read-only ARM64 Mach-O core reader"
    )
    parser.add_argument("cores", nargs="*", help="Explicit path(s) to core files")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
    if not args.cores:
        if not args.self_test:
            parser.error("Pass one or more core paths, or use --self-test")
        return

    report_lines = [
        "SILVER PALACE UNIVERSAL CORE READER — U1",
        "========================================",
        f"RUN_LOCAL_TIME={time.strftime('%Y-%m-%d %H:%M:%S %z')}",
        f"CORE_COUNT={len(args.cores)}",
        "",
    ]
    for index, core_path in enumerate(args.cores):
        report_lines.append(f"[CORE_{index}]")
        report_lines.extend(inspect_core(core_path))
        report_lines.append("")

    report_dir = Path("archive/reports/probes")
    report_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    report_path = report_dir / f"SilverPalace_Core_Reader_U1_{stamp}.txt"
    with report_path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(report_lines) + "\n")
    print("\n".join(report_lines))
    print(f"REPORT_PATH={report_path}")


if __name__ == "__main__":
    main()
