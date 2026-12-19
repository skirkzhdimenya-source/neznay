#!/usr/bin/env python3
import hashlib
import importlib
import math
import re
import struct
import sys
from pathlib import Path

CORE = Path.home() / "sp.multikey.core"
BASE_PROBE = Path("/tmp/ProbeCoreMapStatus.py")
BASE_REPORT = Path("/tmp/SilverPalace_Core_MapStatus_Probe.txt")
EXPECTED_CORE_BYTES = 11_733_532_672
EXPECTED_BASE_PROBE_BLOB = "17cba81e09ca117d12ce3732334175569776c356"
EXPECTED_ASLR_SLIDE = "ASLRSlide=0x4D0000"
EXPECTED_UCLASS_POINTER = "SPMapStatusUClassPointer=0x78B5A6C10"
IDA_IMAGE_BASE = 0x100000000
IDA_UCLASS_SLOT = 0x10D597848
CLASS_PRIVATE_OFFSET = 0x10
VTABLE_SLOTS_TO_CHECK = 8
MIN_EXECUTABLE_VTABLE_ENTRIES = 1

VM_PROT_READ = 1
VM_PROT_WRITE = 2
VM_PROT_EXECUTE = 4

OBJECT_LINE = re.compile(r"^Object=(0x[0-9A-Fa-f]+)\s+\|\s+MapType=(\d+)", re.MULTILINE)


def fail(message):
    raise RuntimeError(message)


def in_segment(address, segment, slide, use_vmsize=False):
    start = segment.vmaddr + slide
    length = segment.vmsize if use_vmsize else segment.filesize
    return start <= address < start + length


def find_segment(address, segments, slide, predicate):
    for segment in segments:
        if predicate(segment) and in_segment(address, segment, slide):
            return segment
    return None


def main():
    if not CORE.is_file():
        fail(f"Existing core not found: {CORE}")
    if CORE.stat().st_size != EXPECTED_CORE_BYTES:
        fail(f"Core size mismatch: expected {EXPECTED_CORE_BYTES}, got {CORE.stat().st_size}")
    if not BASE_PROBE.is_file():
        fail(f"Missing verified base helper: {BASE_PROBE}")
    base_bytes = BASE_PROBE.read_bytes()
    actual_base_blob = hashlib.sha1(b"blob " + str(len(base_bytes)).encode() + b"\0" + base_bytes).hexdigest()
    if actual_base_blob != EXPECTED_BASE_PROBE_BLOB:
        fail(f"Unexpected base helper Git blob: {actual_base_blob}")
    if not BASE_REPORT.is_file():
        fail(f"Missing completed report from the previous probe: {BASE_REPORT}")

    sys.path.insert(0, str(BASE_PROBE.parent))
    probe = importlib.import_module("ProbeCoreMapStatus")

    report_text = BASE_REPORT.read_text(encoding="utf-8")
    if "STATUS=COMPLETE" not in report_text:
        fail("The previous SPMapStatus report is not complete")
    if EXPECTED_ASLR_SLIDE not in report_text or EXPECTED_UCLASS_POINTER not in report_text:
        fail("The previous report does not match the verified core image/USPMapStatus instance scan")
    matches = OBJECT_LINE.findall(report_text)
    if not matches:
        fail("No candidate Object= lines were found in the previous report")

    candidate_map = {}
    for address_text, map_type_text in matches:
        candidate_map[int(address_text, 16)] = int(map_type_text)
    candidate_addresses = sorted(candidate_map)

    with CORE.open("rb") as core_file:
        import mmap
        with mmap.mmap(core_file.fileno(), 0, access=mmap.ACCESS_READ) as data:
            header = probe.MACH_HEADER_64.unpack_from(data, 0)
            magic, cpu, subtype, filetype, ncmds, sizeofcmds, flags, reserved = header
            if magic != probe.MH_MAGIC_64 or cpu != probe.CPU_TYPE_ARM64 or filetype != probe.MH_CORE:
                fail("The input is not the expected ARM64 MH_CORE file")

            core_segments = probe.parse_load_commands(
                data, probe.MACH_HEADER_64.size, ncmds, sizeofcmds, len(data), True
            )
            image_candidates, header_hits = probe.find_embedded_main_image(data, core_segments)
            if len(image_candidates) != 1:
                fail(f"Expected one embedded main image, found {len(image_candidates)}")
            core_image_segment, image = image_candidates[0]
            slide = image["runtime_header"] - image["preferred_text"]
            if image["preferred_text"] != IDA_IMAGE_BASE:
                fail(f"Unexpected preferred image base: 0x{image['preferred_text']:X}")

            image_header = probe.MACH_HEADER_64.unpack_from(data, image["header_file_offset"])
            image_ncmds, image_sizeofcmds = image_header[4], image_header[5]
            image_command_base = image["header_file_offset"] + probe.MACH_HEADER_64.size
            image_segments = probe.parse_load_commands(
                data, image_command_base, image_ncmds, image_sizeofcmds,
                len(data), False, False
            )

            runtime_slot = IDA_UCLASS_SLOT + slide
            slot_bytes = probe.read_virtual(data, core_segments, runtime_slot, 8)
            if slot_bytes is None:
                fail(f"UClass slot is not captured: 0x{runtime_slot:X}")
            class_pointer = struct.unpack("<Q", slot_bytes)[0]
            if class_pointer == 0 or class_pointer & 7:
                fail(f"UClass pointer is invalid: 0x{class_pointer:X}")

            image_data_segments = [
                seg for seg in image_segments
                if not (seg.initprot & VM_PROT_EXECUTE) and seg.filesize > 0
            ]
            image_executable = [
                seg for seg in image_segments
                if (seg.initprot & VM_PROT_EXECUTE)
                and seg.filesize > 0
            ]
            if not image_data_segments or not image_executable:
                fail("Embedded image did not expose both file-backed data and executable segments")

            validated = []
            rejected = []
            for address in candidate_addresses:
                raw = probe.read_virtual(data, core_segments, address, probe.SP_MAP_STATUS_READ_SIZE)
                if raw is None:
                    rejected.append((address, "object prefix is not fully captured"))
                    continue

                actual_class = struct.unpack_from("<Q", raw, CLASS_PRIVATE_OFFSET)[0]
                if actual_class != class_pointer:
                    rejected.append((address, "ClassPrivate no longer matches UClass slot"))
                    continue

                vtable_pointer = struct.unpack_from("<Q", raw, 0)[0]
                if not vtable_pointer or vtable_pointer & 7:
                    rejected.append((address, "unaligned/null vtable"))
                    continue

                vtable_image_segment = find_segment(
                    vtable_pointer,
                    image_data_segments,
                    slide,
                    lambda segment: True
                )
                if vtable_image_segment is None:
                    rejected.append((address, f"vtable 0x{vtable_pointer:X} is not in a main-image data segment"))
                    continue
                vtable_core_segment = find_segment(
                    vtable_pointer,
                    core_segments,
                    0,
                    lambda segment: (segment.initprot & VM_PROT_READ)
                    and not (segment.initprot & (VM_PROT_WRITE | VM_PROT_EXECUTE))
                )
                if vtable_core_segment is None:
                    rejected.append((address, "vtable is not currently mapped read-only in the core"))
                    continue

                vtable_raw = probe.read_virtual(
                    data, core_segments, vtable_pointer, VTABLE_SLOTS_TO_CHECK * 8
                )
                if vtable_raw is None:
                    rejected.append((address, "vtable entries are not fully captured"))
                    continue

                entries = struct.unpack("<" + "Q" * VTABLE_SLOTS_TO_CHECK, vtable_raw)
                executable_entries = []
                for entry in entries:
                    function_segment = find_segment(
                        entry,
                        image_executable,
                        slide,
                        lambda segment: True
                    )
                    core_code_segment = find_segment(
                        entry,
                        core_segments,
                        0,
                        lambda segment: (segment.initprot & VM_PROT_EXECUTE) != 0
                    )
                    if function_segment is not None and core_code_segment is not None:
                        executable_entries.append((entry, function_segment.name))

                internal_index = struct.unpack_from("<i", raw, 0x0C)[0]
                fname_index = struct.unpack_from("<I", raw, 0x18)[0]
                object_flags = struct.unpack_from("<I", raw, 0x08)[0]
                if internal_index <= 0:
                    rejected.append((address, f"InternalIndex={internal_index} is not positive"))
                    continue
                if len(executable_entries) < MIN_EXECUTABLE_VTABLE_ENTRIES:
                    rejected.append((address, "vtable has no entry into main-image executable code"))
                    continue

                map_type = struct.unpack_from("<I", raw, 0x28)[0]
                image_size = struct.unpack_from("<2d", raw, 0x58)
                world_size = struct.unpack_from("<2d", raw, 0xB8)
                world_center = struct.unpack_from("<2d", raw, 0x68)
                pixel_size_rate = struct.unpack_from("<d", raw, 0x78)[0]
                numeric_values = (*image_size, *world_size, *world_center, pixel_size_rate)
                finite = all(math.isfinite(value) for value in numeric_values)
                configured = (
                    finite
                    and 1.0 <= image_size[0] <= 1_000_000
                    and 1.0 <= image_size[1] <= 1_000_000
                    and 1.0 <= world_size[0] <= 1.0e12
                    and 1.0 <= world_size[1] <= 1.0e12
                    and 0.000001 <= pixel_size_rate <= 1.0e9
                    and map_type > 0
                )

                validated.append({
                    "address": address,
                    "map_type": map_type,
                    "vtable": vtable_pointer,
                    "vtable_segment": vtable_image_segment.name,
                    "vtable_core_protection": vtable_core_segment.initprot,
                    "vtable_exec_entries": executable_entries,
                    "internal_index": internal_index,
                    "fname_index": fname_index,
                    "object_flags": object_flags,
                    "configured": configured,
                    "image_size": image_size,
                    "world_size": world_size,
                    "world_center": world_center,
                    "pixel_size_rate": pixel_size_rate,
                })

            print("SILVER PALACE SPMapStatus CANDIDATE VERIFICATION")
            print("================================================")
            print(f"Core={CORE}")
            print(f"CoreBytes={CORE.stat().st_size}")
            print("Access=read-only mmap; no full pointer rescan; no process attach")
            print(f"ExecutableSegmentHeaderCandidatesInspected={header_hits}")
            print(f"ASLRSlide=0x{slide:X}")
            print(f"SPMapStatusUClassPointer=0x{class_pointer:X}")
            print(f"PreviousReportCandidates={len(candidate_addresses)}")
            print(f"MainImageDataSegments={len(image_data_segments)}")
            print(f"MainImageExecutableSegments={len(image_executable)}")
            print(f"StrictValidatedUObjects={len(validated)}")
            print(f"ConfiguredMapObjects={sum(1 for item in validated if item['configured'])}")
            print("")

            for item in sorted(validated, key=lambda value: (not value["configured"], value["map_type"], value["address"])):
                entries = ", ".join(f"0x{value:X}" for value, _ in item["vtable_exec_entries"])
                print(
                    f"Object=0x{item['address']:X} | MapType={item['map_type']} | "
                    f"Configured={'YES' if item['configured'] else 'NO'} | "
                    f"VTable=0x{item['vtable']:X} ({item['vtable_segment']}, core prot=0x{item['vtable_core_protection']:X}) | "
                    f"ExecutableVTableEntries={len(item['vtable_exec_entries'])}/{VTABLE_SLOTS_TO_CHECK}"
                )
                print(
                    f"  InternalIndex={item['internal_index']} FNameIndex={item['fname_index']} "
                    f"ObjectFlags=0x{item['object_flags']:X}"
                )
                print(
                    f"  ImageSize=({item['image_size'][0]:.9g}, {item['image_size'][1]:.9g}) "
                    f"WorldSize=({item['world_size'][0]:.9g}, {item['world_size'][1]:.9g}) "
                    f"WorldCenter=({item['world_center'][0]:.9g}, {item['world_center'][1]:.9g}) "
                    f"PixelSizeRate={item['pixel_size_rate']:.9g}"
                )
                print(f"  VTableCodePointers={entries}")

            print("")
            print(f"RejectedCandidates={len(rejected)}")
            for address, reason in rejected:
                print(f"REJECT 0x{address:X}: {reason}")
            print("STATUS=COMPLETE")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"STATUS=ABORTED\nREASON={type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
