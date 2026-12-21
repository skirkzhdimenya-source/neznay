#!/usr/bin/env python3
import mmap
import os
import struct
import sys
import time
import traceback
from pathlib import Path

import core_address_space_probe as core_reader
import fname_pool_candidate_layout_probe as cp2

CORE = core_reader.CORE
EXPECTED_CORE_BYTES = 11733532672
EXPECTED_IDA_UUID = "149022EB-5FDB-350F-8818-F8AB7AE9DAA0"
EXPECTED_IDA_SHA256 = "978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b"
EXPECTED_IDA_FILE_BYTES = 223521760
EXPECTED_IDA_BUNDLE_ID = "com.elementagames.silverpalace.apple"
EXPECTED_IDA_BUNDLE_SHORT_VERSION = "1001.0.1"
EXPECTED_IDA_BUNDLE_VERSION = "1"
LC_UUID = 0x1B
OUTPUT = Path(
    f"/tmp/SilverPalace_Core_IDA_Image_Identity_CP35_"
    f"{os.environ.get('SP_REPORT_TAG') or time.strftime('%Y%m%d_%H%M%S', time.gmtime())}.txt"
)

def parse_uuid_load_commands(data, commands_start, ncmds, sizeofcmds):
    if ncmds <= 0 or ncmds > core_reader.MAX_LOAD_COMMANDS:
        return "INVALID_COMMAND_COUNT", [], []
    if sizeofcmds <= 0 or sizeofcmds > core_reader.MAX_LOAD_COMMAND_BYTES:
        return "INVALID_COMMAND_BYTES", [], []
    commands_end = commands_start + sizeofcmds
    if commands_start < 0 or commands_end > len(data):
        return "COMMAND_RANGE_INVALID", [], []

    cursor = commands_start
    uuids = []
    command_ids = []
    for command_index in range(ncmds):
        if cursor + core_reader.LOAD_COMMAND.size > commands_end:
            return "COMMAND_HEADER_TRUNCATED", uuids, command_ids
        cmd, cmdsize = core_reader.LOAD_COMMAND.unpack_from(data, cursor)
        if cmdsize < core_reader.LOAD_COMMAND.size:
            return "COMMAND_SIZE_INVALID", uuids, command_ids
        if cursor + cmdsize > commands_end:
            return "COMMAND_OVERRUN", uuids, command_ids
        command_ids.append(cmd)
        if cmd == LC_UUID:
            if cmdsize != 24:
                return "LC_UUID_SIZE_INVALID", uuids, command_ids
            uuids.append(bytes(data[cursor + 8:cursor + 24]).hex().upper())
        cursor += cmdsize

    if cursor != commands_end:
        return "COMMAND_BYTES_MISMATCH", uuids, command_ids
    if len(uuids) == 0:
        return "LC_UUID_MISSING", uuids, command_ids
    if len(uuids) > 1:
        return "LC_UUID_DUPLICATE", uuids, command_ids
    return "OK", uuids, command_ids

def normalize_uuid(value):
    normalized = str(value).replace("-", "").upper()
    if len(normalized) != 32 or any(ch not in "0123456789ABCDEF" for ch in normalized):
        raise ValueError("UUID must contain exactly 32 hexadecimal digits")
    return normalized

def _invalid_uuid_rejected(value):
    try:
        normalize_uuid(value)
    except ValueError:
        return True
    return False

def self_test():
    sample_uuid = bytes.fromhex("149022EB5FDB350F8818F8AB7AE9DAA0")
    uuid_command = struct.pack("<II16s", LC_UUID, 24, sample_uuid)
    ordinary_command = struct.pack("<II", 0x19, 8)

    sample_hex = sample_uuid.hex().upper()
    sample_dashed = "149022EB-5FDB-350F-8818-F8AB7AE9DAA0"
    cases = [
        ("single_uuid", parse_uuid_load_commands(uuid_command, 0, 1, len(uuid_command))[0] == "OK"
         and parse_uuid_load_commands(uuid_command, 0, 1, len(uuid_command))[1] == [sample_hex]),
        ("missing_uuid", parse_uuid_load_commands(ordinary_command, 0, 1, len(ordinary_command))[0] == "LC_UUID_MISSING"),
        ("duplicate_uuid", parse_uuid_load_commands(uuid_command + uuid_command, 0, 2, 48)[0] == "LC_UUID_DUPLICATE"),
        ("invalid_command_size", parse_uuid_load_commands(struct.pack("<II", LC_UUID, 4), 0, 1, 8)[0] == "COMMAND_SIZE_INVALID"),
        ("trailing_command_bytes", parse_uuid_load_commands(ordinary_command + b"\\x00", 0, 1, 9)[0] == "COMMAND_BYTES_MISMATCH"),
        ("normalize_unhyphenated_uuid", normalize_uuid(sample_hex) == sample_hex),
        ("normalize_hyphenated_uuid", normalize_uuid(sample_dashed) == sample_hex),
        ("mixed_format_uuid_equality", normalize_uuid(sample_hex) == normalize_uuid(sample_dashed)),
        ("reject_invalid_uuid", _invalid_uuid_rejected("149022EB-INVALID") ),
    ]
    failed = [name for name, ok in cases if not ok]
    for name, ok in cases:
        print(f"CP35_SELF_TEST_CASE name={name} status={'PASS' if ok else 'FAIL'}")
    print(f"CP35_SELF_TEST_CASES={len(cases)}")
    print(f"CP35_SELF_TEST_FAILED={len(failed)}")
    print(f"CP35_SELF_TEST={'FAIL' if failed else 'PASS'}")
    if failed:
        print("CP35_SELF_TEST_FAILURES=" + ",".join(failed))
        return 2
    return 0

def run_probe():
    report = [
        "SILVER PALACE CORE / IDA EXECUTABLE IDENTITY PROBE — CP35",
        "==========================================================",
        "Purpose: compare the embedded main ARM64 executable Mach-O LC_UUID in the existing core with the exact IDA input UUID recorded by CP26.",
        "This is an offline, read-only identity gate. It does not infer a match from Info.plist version strings or file size.",
        f"CORE_PATH={CORE}",
        f"EXPECTED_CORE_BYTES={EXPECTED_CORE_BYTES}",
        f"EXPECTED_IDA_FILE_BYTES={EXPECTED_IDA_FILE_BYTES}",
        f"EXPECTED_IDA_SHA256_REFERENCE={EXPECTED_IDA_SHA256}",
        f"EXPECTED_IDA_UUID={EXPECTED_IDA_UUID}",
        f"EXPECTED_IDA_BUNDLE_ID={EXPECTED_IDA_BUNDLE_ID}",
        f"EXPECTED_IDA_BUNDLE_SHORT_VERSION={EXPECTED_IDA_BUNDLE_SHORT_VERSION}",
        f"EXPECTED_IDA_BUNDLE_VERSION={EXPECTED_IDA_BUNDLE_VERSION}",
        "IDA_SHA256_COMPARISON=NOT_POSSIBLE_FROM_LC_UUID_ONLY",
    ]
    identity_status = "FAILED"
    exit_status = 2

    try:
        if not CORE.is_file():
            raise RuntimeError(f"Existing core not found: {CORE}")
        file_size = CORE.stat().st_size
        report.append(f"CORE_FILE_BYTES={file_size}")
        report.append(f"CORE_FILE_SIZE_MATCH={'YES' if file_size == EXPECTED_CORE_BYTES else 'NO'}")

        fd = os.open(CORE, os.O_RDONLY)
        try:
            with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
                parsed = core_reader.parse_core_segments(data, file_size)
                segments = parsed["segments"]
                header = parsed["header"]
                report.extend([
                    f"CORE_MACH_MAGIC=0x{header['magic']:X}",
                    f"CORE_CPU_TYPE=0x{header['cpu']:X}",
                    f"CORE_FILE_TYPE={header['filetype']} (MH_CORE)",
                    f"CORE_SEGMENT_COMMANDS={len(segments)}",
                ])

                images = cp2.find_main_image_slide(data, segments)
                report.append(f"MAIN_IMAGE_CANDIDATE_COUNT={len(images)}")

                if len(images) == 1:
                    image_segment, image = images[0]
                    file_offset = image["file_offset"]
                    commands_start = file_offset + core_reader.MACH_HEADER_64.size
                    uuid_status, uuids, command_ids = parse_uuid_load_commands(
                        data,
                        commands_start,
                        image["ncmds"],
                        image["sizeofcmds"],
                    )
                    report.extend([
                        "MAIN_IMAGE_HEADER_STATUS=UNIQUE",
                        f"MAIN_IMAGE_HEADER_FILE_OFFSET=0x{file_offset:X}",
                        f"MAIN_IMAGE_HEADER_RUNTIME_VA=0x{image['runtime_header']:X}",
                        f"MAIN_IMAGE_PREFERRED_TEXT=0x{image['preferred_text']:X}",
                        f"MAIN_IMAGE_SLIDE=0x{image['slide']:X}",
                        f"MAIN_IMAGE_HEADER_SEGMENT_INDEX={image_segment.index}",
                        f"MAIN_IMAGE_LOAD_COMMAND_COUNT={image['ncmds']}",
                        f"MAIN_IMAGE_UUID_STATUS={uuid_status}",
                        f"MAIN_IMAGE_UUID_COUNT={len(uuids)}",
                        "MAIN_IMAGE_UUIDS=" + (",".join(uuids) if uuids else "<none>"),
                        f"MAIN_IMAGE_LOAD_COMMAND_IDS={','.join(hex(x) for x in command_ids)}",
                    ])
                    if uuid_status == "OK":
                        found_uuid = uuids[0]
                        found_uuid_normalized = normalize_uuid(found_uuid)
                        expected_uuid_normalized = normalize_uuid(EXPECTED_IDA_UUID)
                        matches = found_uuid_normalized == expected_uuid_normalized
                        report.append(f"MAIN_IMAGE_UUID_NORMALIZED={found_uuid_normalized}")
                        report.append(f"EXPECTED_IDA_UUID_NORMALIZED={expected_uuid_normalized}")
                        report.append(f"IDA_UUID_MATCH={'YES' if matches else 'NO'}")
                        if matches:
                            identity_status = "MATCH"
                            exit_status = 0
                        else:
                            identity_status = "MISMATCH"
                            exit_status = 3
                    else:
                        identity_status = "UNVERIFIED"
                        exit_status = 4
                elif len(images) > 1:
                    identity_status = "AMBIGUOUS"
                    exit_status = 4
                    report.append("MAIN_IMAGE_HEADER_STATUS=AMBIGUOUS")
                    for index, (segment, image) in enumerate(images, 1):
                        report.append(
                            f"MAIN_IMAGE_CANDIDATE index={index} "
                            f"fileoff=0x{image['file_offset']:X} "
                            f"runtime_header=0x{image['runtime_header']:X} "
                            f"slide=0x{image['slide']:X} segment={segment.index}"
                        )
                else:
                    identity_status = "UNVERIFIED"
                    exit_status = 4
                    report.append("MAIN_IMAGE_HEADER_STATUS=NOT_FOUND")
        finally:
            os.close(fd)

    except Exception as exc:
        identity_status = "FAILED"
        exit_status = 2
        report.extend([
            f"CP35_EXCEPTION={type(exc).__name__}: {exc}",
            traceback.format_exc(),
        ])

    report.extend([
        "",
        f"IDENTITY_STATUS={identity_status}",
        "CORE_ACCESS=READ_ONLY",
        "CORE_MODIFIED=NO",
        "NEW_CORE_CAPTURE=NO",
        "PROCESS_ATTACHED=NO",
        "LIVE_MEMORY_READ=NO",
        "GAME_MEMORY_WRITTEN=NO",
        "IDA_DATABASE_MODIFIED=NO",
        "FPropertyLayoutValidated=NO",
        f"PROBE_EXIT_STATUS={exit_status}",
    ])
    OUTPUT.write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    print(f"REPORT_PATH={OUTPUT}")
    print(f"REPORT_BYTES={OUTPUT.stat().st_size}")
    return exit_status

def main():
    if len(sys.argv) == 2 and sys.argv[1] == "--self-test":
        return self_test()
    if len(sys.argv) != 1:
        print("USAGE: python3 core_ida_image_identity_probe_cp35.py [--self-test]", file=sys.stderr)
        return 64
    return run_probe()

if __name__ == "__main__":
    raise SystemExit(main())
