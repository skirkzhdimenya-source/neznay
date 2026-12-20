#!/usr/bin/env python3
import mmap
import math
import os
import struct
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

CORE = Path.home() / "sp.multikey.core"
EXPECTED_CORE_BYTES = 11_733_532_672
OUTPUT = Path("/tmp/SilverPalace_Core_MapStatus_Probe.txt")

IDA_IMAGE_BASE = 0x100000000
IDA_SP_MAP_STATUS_UCLASS_SLOT = 0x10D597848
UOBJECT_CLASS_PRIVATE_OFFSET = 0x10
SP_MAP_STATUS_READ_SIZE = 0xE0

MH_MAGIC_64 = 0xFEEDFACF
MH_CORE = 4
MH_EXECUTE = 2
CPU_TYPE_ARM64 = 0x0100000C
LC_SEGMENT_64 = 0x19
VM_PROT_READ = 1

MACH_HEADER_64 = struct.Struct("<IiiIIIII")
LOAD_COMMAND = struct.Struct("<II")
SEGMENT_COMMAND_64 = struct.Struct("<II16sQQQQiiII")


@dataclass(frozen=True)
class Segment:
    name: str
    vmaddr: int
    vmsize: int
    fileoff: int
    filesize: int
    maxprot: int
    initprot: int
    flags: int

    @property
    def vm_end_file_backed(self):
        return self.vmaddr + self.filesize

    @property
    def file_end(self):
        return self.fileoff + self.filesize


def clean_name(raw):
    return raw.split(b"\0", 1)[0].decode("ascii", errors="replace")


def parse_load_commands(data, base, ncmds, sizeofcmds, file_size,
                        require_core_segments=False, validate_file_ranges=True):
    if ncmds <= 0 or ncmds > 100_000:
        raise ValueError(f"Invalid Mach-O ncmds={ncmds}")
    if sizeofcmds <= 0 or sizeofcmds > 64 * 1024 * 1024:
        raise ValueError(f"Invalid Mach-O sizeofcmds={sizeofcmds}")
    if base < 0 or base + sizeofcmds > file_size:
        raise ValueError("Mach-O load-command area is outside the file")

    segments = []
    offset = base
    limit = base + sizeofcmds
    for index in range(ncmds):
        if offset + LOAD_COMMAND.size > limit:
            raise ValueError(f"Load command {index} exceeds sizeofcmds")
        cmd, cmdsize = LOAD_COMMAND.unpack_from(data, offset)
        if cmdsize < LOAD_COMMAND.size or offset + cmdsize > limit:
            raise ValueError(f"Malformed load command {index}: cmdsize={cmdsize}")
        if cmd == LC_SEGMENT_64:
            if cmdsize < SEGMENT_COMMAND_64.size:
                raise ValueError(f"Short LC_SEGMENT_64 at command {index}")
            raw = SEGMENT_COMMAND_64.unpack_from(data, offset)
            if raw[0] != LC_SEGMENT_64 or raw[1] != cmdsize:
                raise ValueError(f"Invalid LC_SEGMENT_64 header at command {index}")
            seg = Segment(
                name=clean_name(raw[2]), vmaddr=raw[3], vmsize=raw[4],
                fileoff=raw[5], filesize=raw[6], maxprot=raw[7],
                initprot=raw[8], flags=raw[10]
            )
            if seg.vmsize and seg.vmaddr + seg.vmsize < seg.vmaddr:
                raise ValueError(f"Virtual range overflow in segment {seg.name}")
            if seg.filesize:
                if validate_file_ranges and (
                    seg.fileoff + seg.filesize < seg.fileoff or seg.file_end > file_size
                ):
                    raise ValueError(f"File range outside mapped file for segment {seg.name}")
                segments.append(seg)
        offset += cmdsize
    if offset > limit:
        raise ValueError("Load commands exceed declared area")
    if require_core_segments and not segments:
        raise ValueError("No file-backed LC_SEGMENT_64 commands found in core")
    return segments


def parse_embedded_main_image(data, core_segment, header_file_offset):
    if core_segment.filesize < MACH_HEADER_64.size:
        return None
    if header_file_offset < core_segment.fileoff:
        return None
    if header_file_offset + MACH_HEADER_64.size > core_segment.file_end:
        return None
    try:
        header = MACH_HEADER_64.unpack_from(data, header_file_offset)
    except (ValueError, struct.error):
        return None
    magic, cpu, subtype, filetype, ncmds, sizeofcmds, flags, reserved = header
    if magic != MH_MAGIC_64 or cpu != CPU_TYPE_ARM64 or filetype != MH_EXECUTE:
        return None
    try:
        command_base = header_file_offset + MACH_HEADER_64.size
        if command_base + sizeofcmds > core_segment.file_end:
            return None
        image_segments = parse_load_commands(
            data, command_base, ncmds, sizeofcmds, len(data), False, False
        )
    except Exception:
        return None
    text_segments = [s for s in image_segments if s.name == "__TEXT"]
    if len(text_segments) != 1:
        return None
    preferred_text = text_segments[0].vmaddr
    if preferred_text != IDA_IMAGE_BASE:
        return None
    runtime_header = core_segment.vmaddr + (header_file_offset - core_segment.fileoff)
    return {
        "preferred_text": preferred_text,
        "runtime_header": runtime_header,
        "header_file_offset": header_file_offset,
        "filetype": filetype,
        "ncmds": ncmds,
        "cpu": cpu,
    }


def find_embedded_main_image(data, segments):
    magic_bytes = struct.pack("<I", MH_MAGIC_64)
    found = {}
    inspected = 0
    search_bytes = 16 * 1024 * 1024

    for seg in segments:
        if not (seg.initprot & 0x4):
            continue
        if seg.filesize < MACH_HEADER_64.size:
            continue
        search_end = min(seg.file_end, seg.fileoff + search_bytes)
        pos = seg.fileoff
        while pos < search_end:
            hit = data.find(magic_bytes, pos, search_end)
            if hit < 0:
                break
            inspected += 1
            embedded = parse_embedded_main_image(data, seg, hit)
            if embedded is not None:
                key = (embedded["runtime_header"], embedded["preferred_text"])
                found[key] = (seg, embedded)
            pos = hit + 4

    return list(found.values()), inspected


def read_virtual(data, segments, address, size):
    if size <= 0:
        return b""
    output = bytearray()
    current = address
    remaining = size
    while remaining:
        matches = [s for s in segments if s.vmaddr <= current < s.vm_end_file_backed]
        if not matches:
            return None
        segment = matches[0]
        count = min(remaining, segment.vm_end_file_backed - current)
        file_offset = segment.fileoff + (current - segment.vmaddr)
        output.extend(data[file_offset:file_offset + count])
        current += count
        remaining -= count
    return bytes(output)


def format_pair(data, offset):
    x, y = struct.unpack_from("<2d", data, offset)
    return (x, y)


def sane_number(value):
    return math.isfinite(value) and abs(value) < 1.0e15


def describe_candidate(address, raw, class_pointer, hit_count):
    map_type = struct.unpack_from("<I", raw, 0x28)[0]
    object_flags = struct.unpack_from("<I", raw, 0x08)[0]
    internal_index = struct.unpack_from("<i", raw, 0x0C)[0]
    fname_index, fname_number = struct.unpack_from("<II", raw, 0x18)
    outer = struct.unpack_from("<Q", raw, 0x20)[0]

    scale_min = struct.unpack_from("<d", raw, 0x30)[0]
    scale_max = struct.unpack_from("<d", raw, 0x38)[0]
    alpha = struct.unpack_from("<d", raw, 0x40)[0]
    offset = format_pair(raw, 0x48)
    image_size = format_pair(raw, 0x58)
    world_center = format_pair(raw, 0x68)
    pixel_size_rate = struct.unpack_from("<d", raw, 0x78)[0]
    scale_value = struct.unpack_from("<d", raw, 0x80)[0]
    max_offset = format_pair(raw, 0x88)
    min_offset = format_pair(raw, 0x98)
    widget_size = format_pair(raw, 0xA8)
    world_size = format_pair(raw, 0xB8)
    duct_pos = struct.unpack_from("<Q", raw, 0xC8)[0]
    duct_dir = struct.unpack_from("<Q", raw, 0xD8)[0]

    numeric_groups = [
        (scale_min, scale_max, alpha), offset, image_size, world_center,
        (pixel_size_rate, scale_value), max_offset, min_offset, widget_size, world_size
    ]
    all_finite = all(sane_number(v) for group in numeric_groups for v in group)
    score = 0
    if map_type <= 32:
        score += 1
    if all_finite:
        score += 2
    if 1.0 <= image_size[0] <= 1_000_000 and 1.0 <= image_size[1] <= 1_000_000:
        score += 5
    if 1.0 <= world_size[0] <= 1.0e12 and 1.0 <= world_size[1] <= 1.0e12:
        score += 5
    if 0.0 <= scale_value <= 1000.0:
        score += 1
    if 0.0 <= widget_size[0] <= 100_000 and 0.0 <= widget_size[1] <= 100_000:
        score += 1

    return {
        "address": address,
        "vtable_pointer": struct.unpack_from("<Q", raw, 0x00)[0],
        "class_pointer": struct.unpack_from("<Q", raw, UOBJECT_CLASS_PRIVATE_OFFSET)[0],
        "class_pointer_expected": class_pointer,
        "hits": hit_count,
        "map_type": map_type,
        "score": score,
        "object_flags": object_flags,
        "internal_index": internal_index,
        "fname_index": fname_index,
        "fname_number": fname_number,
        "outer": outer,
        "scale_min": scale_min,
        "scale_max": scale_max,
        "alpha": alpha,
        "offset": offset,
        "image_size": image_size,
        "world_center": world_center,
        "pixel_size_rate": pixel_size_rate,
        "scale_value": scale_value,
        "max_offset": max_offset,
        "min_offset": min_offset,
        "widget_size": widget_size,
        "world_size": world_size,
        "duct_pos_array": duct_pos,
        "duct_dir_array": duct_dir,
    }


def fmt_float_pair(pair):
    return f"({pair[0]:.9g}, {pair[1]:.9g})"


def candidate_lines(item):
    return [
        f"Object=0x{item['address']:X} | MapType={item['map_type']} | score={item['score']} | class_hits={item['hits']}",
        f"  UObject: VTable=0x{item['vtable_pointer']:X} ClassPrivate=0x{item['class_pointer']:X} ObjectFlags=0x{item['object_flags']:X} InternalIndex={item['internal_index']} FName=({item['fname_index']},{item['fname_number']}) Outer=0x{item['outer']:X}",
        f"  ScaleMin={item['scale_min']:.9g} ScaleMax={item['scale_max']:.9g} Alpha={item['alpha']:.9g}",
        f"  Offset={fmt_float_pair(item['offset'])} ImageSize={fmt_float_pair(item['image_size'])}",
        f"  WorldCenter={fmt_float_pair(item['world_center'])} PixelSizeRate={item['pixel_size_rate']:.9g} ScaleValue={item['scale_value']:.9g}",
        f"  MaxOffset={fmt_float_pair(item['max_offset'])} MinOffset={fmt_float_pair(item['min_offset'])}",
        f"  WidgetSize={fmt_float_pair(item['widget_size'])} WorldSize={fmt_float_pair(item['world_size'])}",
        f"  DuctMapPosList.Data=0x{item['duct_pos_array']:X} DuctMapDirList.Data=0x{item['duct_dir_array']:X}",
    ]


REPORT_LINES = []


def run():
    global REPORT_LINES
    lines = REPORT_LINES = [
        "SILVER PALACE EXISTING CORE — SPMapStatus INSTANCE PROBE",
        "=========================================================",
        f"Core: {CORE}",
        "Access: read-only mmap; no process attach, no memory writes, no new core capture.",
        "Target: resolve IDA global qword_10D597848 and find UObject instances whose ClassPrivate is that UClass.",
        "Reads only the 0xE0-byte prefix needed for the known fields through +0xD8; this is not a class-size claim. Core segments are anonymous, so the embedded executable header is found by scanning executable segment contents, not by requiring a core segment name of __TEXT.",
        "",
    ]

    if not CORE.is_file():
        raise RuntimeError(f"Existing core not found: {CORE}")
    actual_size = CORE.stat().st_size
    lines.append(f"CoreBytes={actual_size}")
    if actual_size != EXPECTED_CORE_BYTES:
        raise RuntimeError(
            f"Core size differs from the recorded snapshot size ({EXPECTED_CORE_BYTES}); refusing to scan an unexpected file."
        )

    fd = os.open(CORE, os.O_RDONLY)
    try:
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            if len(data) < MACH_HEADER_64.size:
                raise RuntimeError("File is too small to contain a 64-bit Mach-O header")
            magic, cpu, subtype, filetype, ncmds, sizeofcmds, flags, reserved = MACH_HEADER_64.unpack_from(data, 0)
            lines.append(f"MachHeader: magic=0x{magic:X} cpu=0x{cpu:X} filetype={filetype} ncmds={ncmds} sizeofcmds={sizeofcmds}")
            if magic != MH_MAGIC_64 or filetype != MH_CORE or cpu != CPU_TYPE_ARM64:
                raise RuntimeError("Snapshot is not the expected little-endian ARM64 MH_CORE Mach-O file")

            segments = parse_load_commands(data, MACH_HEADER_64.size, ncmds, sizeofcmds, len(data), True)
            lines.append(f"FileBackedSegments={len(segments)}")
            lines.append("Segment inventory (first 80):")
            for seg in segments[:80]:
                lines.append(
                    f"  {seg.name or '<anonymous>':16s} vm=0x{seg.vmaddr:X} vmsize=0x{seg.vmsize:X} "
                    f"fileoff=0x{seg.fileoff:X} filesize=0x{seg.filesize:X} prot=0x{seg.initprot:X}"
                )
            if len(segments) > 80:
                lines.append(f"  ... {len(segments) - 80} additional segments omitted from inventory")

            main_candidates, header_hits = find_embedded_main_image(data, segments)
            lines.append(f"ExecutableSegmentHeaderCandidatesInspected={header_hits}")
            lines.append(f"EmbeddedSilverPalaceClientImages={len(main_candidates)}")
            if len(main_candidates) != 1:
                raise RuntimeError(
                    "Could not identify exactly one embedded ARM64 MH_EXECUTE image with IDA __TEXT base 0x100000000 in executable core memory; refusing to guess the ASLR slide."
                )

            main_seg, image = main_candidates[0]
            slide = image["runtime_header"] - image["preferred_text"]
            lines.append(f"MainImageHeaderRuntime=0x{image['runtime_header']:X}")
            lines.append(f"MainImageHeaderFileOffset=0x{image['header_file_offset']:X}")
            lines.append(f"CoreSegmentVMStart=0x{main_seg.vmaddr:X}")
            lines.append(f"IDAImageBase=0x{IDA_IMAGE_BASE:X}")
            lines.append(f"ASLRSlide=0x{slide:X}")
            runtime_slot = IDA_SP_MAP_STATUS_UCLASS_SLOT + slide
            lines.append(f"SPMapStatusUClassGlobalIDA=0x{IDA_SP_MAP_STATUS_UCLASS_SLOT:X}")
            lines.append(f"SPMapStatusUClassGlobalRuntime=0x{runtime_slot:X}")

            slot_raw = read_virtual(data, segments, runtime_slot, 8)
            if slot_raw is None:
                raise RuntimeError("SPMapStatus UClass global slot is not present in the captured core")
            class_pointer = struct.unpack("<Q", slot_raw)[0]
            lines.append(f"SPMapStatusUClassPointer=0x{class_pointer:X}")
            if class_pointer < 0x100000000 or class_pointer >= 0x0001000000000000 or class_pointer & 7:
                raise RuntimeError("SPMapStatus UClass global is null or not a plausible aligned user-space pointer")
            if read_virtual(data, segments, class_pointer, 8) is None:
                raise RuntimeError("SPMapStatus UClass pointer does not point into captured file-backed memory")

            needle = struct.pack("<Q", class_pointer)
            occurrences = {}
            scanned_bytes = 0
            scanned_segments = 0
            for seg in segments:
                if not (seg.initprot & VM_PROT_READ):
                    continue
                if seg.filesize < 8:
                    continue
                scanned_segments += 1
                scanned_bytes += seg.filesize
                pos = seg.fileoff
                end = seg.file_end
                while pos < end:
                    hit = data.find(needle, pos, end)
                    if hit < 0:
                        break
                    hit_vmaddr = seg.vmaddr + (hit - seg.fileoff)
                    object_address = hit_vmaddr - UOBJECT_CLASS_PRIVATE_OFFSET
                    if object_address >= 0 and object_address % 8 == 0:
                        occurrences[object_address] = occurrences.get(object_address, 0) + 1
                    pos = hit + 1

            lines.append(f"PointerScanSegments={scanned_segments}")
            lines.append(f"PointerScanBytes={scanned_bytes}")
            lines.append(f"UClassPointerOccurrences={sum(occurrences.values())}")
            lines.append(f"UniqueClassPrivateObjectCandidates={len(occurrences)}")
            lines.append("")

            candidates = []
            for object_address, hit_count in occurrences.items():
                raw = read_virtual(data, segments, object_address, SP_MAP_STATUS_READ_SIZE)
                if raw is None:
                    continue
                if struct.unpack_from("<Q", raw, UOBJECT_CLASS_PRIVATE_OFFSET)[0] != class_pointer:
                    continue
                vtable_pointer = struct.unpack_from("<Q", raw, 0x00)[0]
                if vtable_pointer < 0x100000000 or vtable_pointer & 7:
                    continue
                if read_virtual(data, segments, vtable_pointer, 8) is None:
                    continue
                fname_index = struct.unpack_from("<I", raw, 0x18)[0]
                if fname_index == 0:
                    continue
                candidates.append(describe_candidate(object_address, raw, class_pointer, hit_count))

            candidates.sort(key=lambda x: (-x["score"], x["map_type"], x["address"]))
            lines.append(f"ValidatedSPMapStatusInstances={len(candidates)}")
            if candidates:
                lines.append("Candidates ranked by map-field sanity (not by MapType meaning):")
                for item in candidates:
                    lines.extend(candidate_lines(item))
                    lines.append("")
            else:
                lines.append("No readable SPMapStatus candidates with the required 0xE0-byte field prefix were found.")

            lines.append("Interpretation notes:")
            lines.append("- MapType is reported as a raw integer; enum meanings are not assumed.")
            lines.append("- ImageSize, WorldCenter, Offset, ScaleValue, WidgetSize and WorldSize are read from the established object offsets.")
            lines.append("- Candidate filter requires a mapped UObject vtable and nonzero FName index to reject coincidental global-slot matches.")
            lines.append("- A candidate can be a default/template object; runtime ownership and active MapID are not inferred by this scan.")
            lines.append("- The probe is read-only and does not change the core or the running game.")
            lines.append("STATUS=COMPLETE")
    finally:
        os.close(fd)

    report = "\n".join(lines) + "\n"
    OUTPUT.write_text(report, encoding="utf-8")
    print(report)
    print(f"REPORT_PATH={OUTPUT}")
    try:
        cp = subprocess.run(["/usr/bin/pbcopy"], input=report, text=True, capture_output=True, check=False)
        print(f"CLIPBOARD_STATUS=EXIT_{cp.returncode}")
    except Exception as exc:
        print(f"CLIPBOARD_STATUS=ERROR_{type(exc).__name__}")


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        report = "\n".join(REPORT_LINES + [
            "STATUS=ABORTED",
            f"REASON={type(exc).__name__}: {exc}",
            f"Core={CORE}",
            "No core modifications or new captures were performed.",
        ]) + "\n"
        try:
            OUTPUT.write_text(report, encoding="utf-8")
        except Exception:
            pass
        print(report, file=sys.stderr)
        print(f"REPORT_PATH={OUTPUT}", file=sys.stderr)
        try:
            cp = subprocess.run(["/usr/bin/pbcopy"], input=report, text=True, capture_output=True, check=False)
            print(f"CLIPBOARD_STATUS=EXIT_{cp.returncode}", file=sys.stderr)
        except Exception as copy_exc:
            print(f"CLIPBOARD_STATUS=ERROR_{type(copy_exc).__name__}", file=sys.stderr)
        raise SystemExit(1)
