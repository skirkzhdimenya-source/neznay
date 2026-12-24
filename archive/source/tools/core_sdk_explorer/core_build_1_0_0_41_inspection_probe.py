#!/usr/bin/env python3
import argparse
import mmap
import os
import struct
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import core_address_space_probe as core_reader
import guobjectarray_discovery_probe as image_discovery

DEFAULT_CORE = Path.home() / "sp.multikey_1.0.0.41_full.core"
REPORT_ROOT = Path("archive/reports/probes")
LC_UUID = 0x1B
LC_BUILD_VERSION = 0x32
LC_VERSION_MIN_IPHONEOS = 0x25


def fail(message):
    raise RuntimeError(message)


def format_version(value):
    return f"{(value >> 16) & 0xFFFF}.{(value >> 8) & 0xFF}.{value & 0xFF}"


def inspect_image_identity(data, file_offset, segment):
    header = core_reader.MACH_HEADER_64.unpack_from(data, file_offset)
    ncmds = header[4]
    sizeofcmds = header[5]
    cursor = file_offset + core_reader.MACH_HEADER_64.size
    end = cursor + sizeofcmds
    result = {
        "ncmds": ncmds,
        "sizeofcmds": sizeofcmds,
        "uuid": None,
        "build_versions": [],
        "minimum_ios": None,
    }
    if end > segment.fileoff + segment.filesize:
        fail("Embedded executable load commands exceed their core segment")
    for _ in range(ncmds):
        if cursor + core_reader.LOAD_COMMAND.size > end:
            fail("Embedded executable load-command header is truncated")
        command, command_size = core_reader.LOAD_COMMAND.unpack_from(data, cursor)
        if command_size < core_reader.LOAD_COMMAND.size or cursor + command_size > end:
            fail("Embedded executable contains an invalid load command")
        if command == LC_UUID and command_size >= 24:
            raw_uuid = bytes(data[cursor + 8:cursor + 24])
            result["uuid"] = raw_uuid.hex()
        elif command == LC_BUILD_VERSION and command_size >= 24:
            _, _, platform, minos, sdk, tool_count = struct.unpack_from("<6I", data, cursor)
            if 24 + tool_count * 8 <= command_size:
                result["build_versions"].append({
                    "platform": platform,
                    "minimum": format_version(minos),
                    "sdk": format_version(sdk),
                })
        elif command == LC_VERSION_MIN_IPHONEOS and command_size >= 16:
            _, _, minimum, sdk = struct.unpack_from("<4I", data, cursor)
            result["minimum_ios"] = {
                "minimum": format_version(minimum),
                "sdk": format_version(sdk),
            }
        cursor += command_size
    if cursor != end:
        fail("Embedded executable load-command cursor mismatch")
    return result


def self_test():
    image_offset = 0x100
    command_size = core_reader.SEGMENT_COMMAND_64.size
    data = bytearray(image_offset + core_reader.MACH_HEADER_64.size + command_size)
    core_reader.MACH_HEADER_64.pack_into(
        data,
        image_offset,
        core_reader.MH_MAGIC_64,
        core_reader.CPU_TYPE_ARM64,
        0,
        2,
        1,
        command_size,
        0,
        0,
    )
    core_reader.SEGMENT_COMMAND_64.pack_into(
        data,
        image_offset + core_reader.MACH_HEADER_64.size,
        core_reader.LC_SEGMENT_64,
        command_size,
        b"__TEXT",
        image_discovery.PREFERRED_IMAGE_BASE,
        0x1000,
        0,
        0x1000,
        7,
        5,
        0,
        0,
    )
    segment = SimpleNamespace(
        vmaddr=0x800000000,
        fileoff=0,
        filesize=len(data),
        initprot=4,
    )
    found = image_discovery.find_main_image_slide(data, [segment])
    if len(found) != 1:
        fail(f"Self-test expected one embedded executable, found {len(found)}")
    _, image = found[0]
    expected_runtime = segment.vmaddr + image_offset
    if image["runtime_header"] != expected_runtime:
        fail("Self-test runtime image address mismatch")
    if image["preferred_text"] != image_discovery.PREFERRED_IMAGE_BASE:
        fail("Self-test preferred image base mismatch")
    if image["slide"] != expected_runtime - image_discovery.PREFERRED_IMAGE_BASE:
        fail("Self-test image slide mismatch")
    print("SELF_TEST=PASS")
    print("EMBEDDED_IMAGE_DISCOVERY=PASS")
    print("RUNTIME_SLIDE_CALCULATION=PASS")


def inspect(core_path, report_path):
    started = time.perf_counter()
    lines = [
        "SILVER PALACE CORE BUILD INSPECTION",
        "===================================",
        "Purpose: read-only validation of the 1.0.0.41 full core and embedded main executable image.",
        "EXPECTED_BUILD=1.0.0.41",
        "BUILD_VERSION_INDEPENDENTLY_PROVEN_BY_CORE_HEADER=NO",
        f"CORE_PATH={core_path}",
    ]
    if not core_path.is_file():
        fail(f"Core file not found: {core_path}")
    fd = os.open(core_path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        before = os.fstat(fd)
        lines.append(f"CORE_BYTES={before.st_size}")
        if before.st_size <= 0:
            fail("Core file is empty")
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed = core_reader.parse_core_segments(data, before.st_size)
            header = parsed["header"]
            segments = parsed["segments"]
            space = core_reader.CoreAddressSpace(data, segments, before.st_size)
            file_backed_bytes = sum(segment.filesize for segment in segments)
            virtual_bytes = sum(segment.vmsize for segment in segments)
            lines.extend([
                f"MACH_MAGIC=0x{header['magic']:08X}",
                f"MACH_CPU_TYPE=0x{header['cpu']:08X}",
                f"MACH_FILE_TYPE={header['filetype']}",
                f"MACH_LOAD_COMMANDS={header['ncmds']}",
                f"MACH_LOAD_COMMAND_BYTES={header['sizeofcmds']}",
                f"CORE_SEGMENT_COUNT={len(segments)}",
                f"CORE_FILE_BACKED_SEGMENTS={sum(1 for segment in segments if segment.filesize > 0)}",
                f"CORE_VMSIZE_BYTES={virtual_bytes}",
                f"CORE_FILE_BACKED_BYTES={file_backed_bytes}",
                f"CORE_VIRTUAL_OVERLAP_COUNT={space.virtual_overlap_count}",
                f"CORE_FILE_BACKED_OVERLAP_COUNT={space.file_overlap_count}",
            ])
            largest = sorted(segments, key=lambda segment: segment.filesize, reverse=True)[:12]
            lines.append("LARGEST_CORE_SEGMENTS:")
            for segment in largest:
                lines.append(
                    f"SEGMENT index={segment.index} name={segment.name or '<anonymous>'} "
                    f"vmaddr=0x{segment.vmaddr:X} vmsize=0x{segment.vmsize:X} "
                    f"fileoff=0x{segment.fileoff:X} filesize=0x{segment.filesize:X} "
                    f"initprot=0x{segment.initprot:X}"
                )

            images = image_discovery.find_main_image_slide(data, segments)
            lines.append(f"EMBEDDED_MAIN_IMAGE_MATCHES={len(images)}")
            for index, (segment, image) in enumerate(images):
                identity = inspect_image_identity(data, image["file_offset"], segment)
                lines.extend([
                    f"MAIN_IMAGE_{index}_CORE_SEGMENT={segment.index}",
                    f"MAIN_IMAGE_{index}_FILE_OFFSET=0x{image['file_offset']:X}",
                    f"MAIN_IMAGE_{index}_RUNTIME_HEADER=0x{image['runtime_header']:X}",
                    f"MAIN_IMAGE_{index}_PREFERRED_TEXT=0x{image['preferred_text']:X}",
                    f"MAIN_IMAGE_{index}_SLIDE=0x{image['slide']:X}",
                    f"MAIN_IMAGE_{index}_LOAD_COMMANDS={identity['ncmds']}",
                    f"MAIN_IMAGE_{index}_UUID={identity['uuid'] or 'NOT_PRESENT'}",
                ])
                for build in identity["build_versions"]:
                    lines.append(
                        f"MAIN_IMAGE_{index}_BUILD_VERSION platform={build['platform']} "
                        f"minimum={build['minimum']} sdk={build['sdk']}"
                    )
                if identity["minimum_ios"]:
                    lines.append(
                        f"MAIN_IMAGE_{index}_MINIMUM_IOS={identity['minimum_ios']['minimum']} "
                        f"SDK={identity['minimum_ios']['sdk']}"
                    )

            after = os.fstat(fd)
            unchanged = (
                before.st_dev == after.st_dev
                and before.st_ino == after.st_ino
                and before.st_size == after.st_size
                and before.st_mtime_ns == after.st_mtime_ns
            )
            lines.extend([
                "",
                "READ STATISTICS",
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
                f"ElapsedSeconds={time.perf_counter() - started:.3f}",
            ])
            if not unchanged:
                fail("Core file metadata changed during read-only inspection")
            if len(images) == 1:
                lines.append("MAIN_IMAGE_DISCOVERY=UNIQUE")
                lines.append("STATUS=PASS")
            else:
                lines.append("MAIN_IMAGE_DISCOVERY=UNRESOLVED")
                lines.append("STATUS=PARTIAL")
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
    tag = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = args.report or (
        REPORT_ROOT / f"SilverPalace_Core_Inspection_1.0.0.41_{tag}.txt"
    )
    try:
        inspect(args.core, report_path)
    except Exception as exc:
        failure = [
            "SILVER PALACE CORE BUILD INSPECTION",
            "EXPECTED_BUILD=1.0.0.41",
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
