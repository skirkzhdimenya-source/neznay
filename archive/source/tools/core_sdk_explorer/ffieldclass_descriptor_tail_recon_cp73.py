#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import struct
import subprocess
import sys
import time
import traceback
from pathlib import Path

import ffield_full_chain_validation_probe as cp15

CONTRACT_PATH = "archive/docs/CP73_FFIELDCLASS_DESCRIPTOR_TAIL_RECON_CONTRACT.md"
CONTRACT_BLOB = "ba04a90b83f0b78ac47cf08e86dfc482ca06e1c1"
REGISTRY_ARCHIVE_COMMIT = "92013e72c32d1b0b3019f35b95677de80eb7f8b0"
REGISTRY_ARCHIVE_PATH = "archive/data/SilverPalace_UObject_Registry_20261220.jsonl.gz"
REGISTRY_ARCHIVE_BLOB = "6fb7d26285cf26c56af9b535167f11fe40437300"
REGISTRY_BYTES = 61_276_873
REGISTRY_SHA256 = "ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672"
CP69_INVENTORY_PATH = "archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Recon_CP69_20261222_171315_19005.txt"
CP69_INVENTORY_BLOB = "0a0421f7c5f6f00abf53602a5b66517cc3e003c2"
CP15_REPORT_PATH = "archive/reports/probes/SilverPalace_FField_Full_Chain_Validation_20261220_122450.txt"
CP15_REPORT_BLOB = "76c2ba7a9f849aea21cb3e86c488468c83f29d2f"
CP15_SOURCE_BLOB = "a7d8212da067a503290b2f38f96cb7b2656da1ae"
CP14_SOURCE_BLOB = "2baaf1dc62175827f23c89dff91f288f6d42b409"
DEPENDENCY_COMMIT = "4473c89422e52eaa0e2eda2469b7a13e20c71c8c"
DEPENDENCY_BLOBS = {
    "core_address_space_probe.py": "f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147",
    "guobjectarray_discovery_probe.py": "4bb17b8beb7ac35745a1a78aff1e6d4628077838",
    "uobject_reflection_relationship_validation_probe.py": "183eff7e3d98f88ed36b8a88d598b4f7a3437ce6",
    "ustruct_childproperties_validation_probe.py": CP14_SOURCE_BLOB,
    "ffield_full_chain_validation_probe.py": CP15_SOURCE_BLOB,
}

DESCRIPTORS = (
    ("EnumProperty", 0x10D6EA640),
    ("FieldPathProperty", 0x10D6EA6C0),
    ("ArrayProperty", 0x10D6EB750),
    ("BoolProperty", 0x10D6EBB10),
    ("ByteProperty", 0x10D6EBB50),
    ("ClassProperty", 0x10D6EBB90),
    ("DelegateProperty", 0x10D6EBBD0),
    ("InterfaceProperty", 0x10D6EBC10),
    ("LazyObjectProperty", 0x10D6EBC50),
    ("MapProperty", 0x10D6EBC90),
    ("MulticastInlineDelegateProperty", 0x10D6EBD10),
    ("MulticastSparseDelegateProperty", 0x10D6EBD50),
    ("NameProperty", 0x10D6EBD90),
    ("Int8Property", 0x10D6EBE10),
    ("Int16Property", 0x10D6EBE50),
    ("IntProperty", 0x10D6EBE90),
    ("Int64Property", 0x10D6EBED0),
    ("UInt16Property", 0x10D6EBF10),
    ("UInt32Property", 0x10D6EBF50),
    ("UInt64Property", 0x10D6EBF90),
    ("FloatProperty", 0x10D6EBFD0),
    ("DoubleProperty", 0x10D6EC010),
    ("ObjectProperty", 0x10D6EC090),
    ("OptionalProperty", 0x10D6EC0D0),
    ("SetProperty", 0x10D6EC110),
    ("SoftClassProperty", 0x10D6EC150),
    ("SoftObjectProperty", 0x10D6EC190),
    ("StructProperty", 0x10D6EC1D0),
    ("WeakObjectProperty", 0x10D6EC210),
    ("StrProperty", 0x10D6ECDF0),
    ("TextProperty", 0x10D6ECE30),
)

RAW_PREFIX_CONTROLS = {
    "ArrayProperty": (
        0x10D6EB750,
        "4000000000000000000020000000000001802000000000000000000000000000",
    ),
    "ByteProperty": (
        0x10D6EBB50,
        "0300000000000000400000000000000041800001000000000000000000000000",
    ),
    "IntProperty": (
        0x10D6EBE90,
        "0a00000000000000800000000000000081800001000000000000000000000000",
    ),
    "ObjectProperty": (
        0x10D6EC090,
        "2000000000000000000001000000000001800104000000000000000000000000",
    ),
    "StructProperty": (
        0x10D6EC1D0,
        "4800000000000000000010000000000001801000000000000000000000000000",
    ),
}

PREFIX_BYTES = 0x20
MAX_TOTAL_WINDOW_BYTES = 0x40
MAX_TAIL_BYTES = MAX_TOTAL_WINDOW_BYTES - PREFIX_BYTES
RUN_TAG = os.environ.get("SP_REPORT_TAG") or time.strftime("%Y%m%d_%H%M%S", time.gmtime())
DEFAULT_OUTPUT = Path(f"/tmp/SilverPalace_FFieldClass_Descriptor_Tail_CP73_{RUN_TAG}.txt")

REPORT = [
    "SILVER PALACE FFIELDCLASS DESCRIPTOR-TAIL RAW RECONNAISSANCE — CP73",
    "Purpose: inspect only the bounded, previously unread tail of 31 CP69-inventoried runtime descriptors.",
    "All descriptor-tail bytes/qwords are raw observations; no member or allocation semantics are assigned.",
    "Source: existing core + existing read-only registry helper; no IDA, SQLite or live process access.",
    f"CP73_TAG={RUN_TAG}",
    f"CONTRACT_PATH={CONTRACT_PATH}",
    f"CONTRACT_BLOB={CONTRACT_BLOB}",
    f"REGISTRY_ARCHIVE_COMMIT={REGISTRY_ARCHIVE_COMMIT}",
    f"REGISTRY_ARCHIVE_PATH={REGISTRY_ARCHIVE_PATH}",
    f"REGISTRY_ARCHIVE_BLOB={REGISTRY_ARCHIVE_BLOB}",
    f"REGISTRY_EXPECTED_BYTES={REGISTRY_BYTES}",
    f"REGISTRY_EXPECTED_SHA256={REGISTRY_SHA256}",
    f"CP69_INVENTORY_PATH={CP69_INVENTORY_PATH}",
    f"CP69_INVENTORY_BLOB={CP69_INVENTORY_BLOB}",
    f"CP15_REPORT_PATH={CP15_REPORT_PATH}",
    f"CP15_REPORT_BLOB={CP15_REPORT_BLOB}",
    f"CP15_SOURCE_BLOB={CP15_SOURCE_BLOB}",
    f"CP14_SOURCE_BLOB={CP14_SOURCE_BLOB}",
    f"DEPENDENCY_COMMIT={DEPENDENCY_COMMIT}",
    f"EXPECTED_DESCRIPTOR_COUNT={len(DESCRIPTORS)}",
]
BASE_REPORT = tuple(REPORT)

def fail(message: str) -> None:
    raise RuntimeError(message)


def validate_descriptor_matrix(rows=DESCRIPTORS) -> None:
    if tuple(rows) != DESCRIPTORS:
        fail("Descriptor matrix differs from the exact pinned CP69 producer list")
    if len(rows) != 31:
        fail(f"Descriptor matrix count mismatch: {len(rows)} != 31")
    names = [name for name, _ in rows]
    addresses = [address for _, address in rows]
    if len(set(names)) != 31:
        fail("Descriptor expected names are not unique")
    if len(set(addresses)) != 31:
        fail("Descriptor runtime addresses are not unique")
    if addresses != sorted(addresses):
        fail("Descriptor runtime addresses are not strictly ascending")
    for name, address in rows:
        if not isinstance(name, str) or not name:
            fail("Descriptor expected name is invalid")
        if not isinstance(address, int) or address <= 0 or address > 0xFFFFFFFFFFFFFFFF:
            fail(f"Descriptor address is outside uint64 range: {address!r}")
        if address & 7:
            fail(f"Descriptor address is not qword aligned: 0x{address:X}")


def segment_identity(segment):
    return (
        getattr(segment, "index", None),
        getattr(segment, "name", None),
        getattr(segment, "vmaddr", None),
        getattr(segment, "vmsize", None),
        getattr(segment, "fileoff", None),
        getattr(segment, "filesize", None),
    )


def segment_description(segment) -> str:
    return (
        f"index={segment.index} name={segment.name or '<anonymous>'} "
        f"vm=0x{segment.vmaddr:X} vmsize=0x{segment.vmsize:X} "
        f"fileoff=0x{segment.fileoff:X} filesize=0x{segment.filesize:X} "
        f"file_vm_end=0x{segment.vmaddr + segment.filesize:X}"
    )


def resolve_file_backed_segment(space, address):
    matches = space.covering_virtual(address)
    if len(matches) != 1:
        return None, "AMBIGUOUS" if matches else "UNMAPPED"
    segment = matches[0].segment
    status, _ = space.classify(address)
    if status != "FILE_BACKED":
        return segment, status
    return segment, "FILE_BACKED"


def next_descriptor_in_segment(space, address, segment, rows=DESCRIPTORS):
    identity = segment_identity(segment)
    for _, candidate in rows:
        if candidate <= address:
            continue
        matches = space.covering_virtual(candidate)
        if len(matches) != 1:
            continue
        if segment_identity(matches[0].segment) == identity:
            return candidate
    return None


def calculate_window(space, address, segment, rows=DESCRIPTORS):
    tail_start = address + PREFIX_BYTES
    segment_end = segment.vmaddr + segment.filesize
    limits = [
        (address + MAX_TOTAL_WINDOW_BYTES, "MAX_TOTAL_WINDOW_CAP"),
        (segment_end, "SEGMENT_FILE_BACKED_END"),
    ]
    next_address = next_descriptor_in_segment(space, address, segment, rows)
    if next_address is not None:
        limits.append((next_address, "NEXT_KNOWN_DESCRIPTOR_SAME_SEGMENT"))
    window_end = min(bound for bound, _ in limits)
    reasons = [reason for bound, reason in limits if bound == window_end]
    if window_end < tail_start:
        fail(
            f"Calculated tail end precedes tail start for 0x{address:X}: "
            f"0x{window_end:X} < 0x{tail_start:X}"
        )
    tail_size = window_end - tail_start
    if tail_size > MAX_TAIL_BYTES:
        fail(f"Tail cap exceeded for 0x{address:X}: 0x{tail_size:X}")
    return {
        "tail_start": tail_start,
        "window_end": window_end,
        "tail_size": tail_size,
        "next_descriptor": next_address,
        "stop_reason": "+".join(reasons),
    }


def classify_qword(space, value):
    if value == 0:
        return "NULL"
    try:
        status, _ = space.classify(value)
    except Exception as exc:
        return "CLASSIFY_ERROR:" + type(exc).__name__
    return status


def append_qword_rows(lines, space, descriptor_name, descriptor_address, tail):
    complete = len(tail) // 8
    for index in range(complete):
        offset = PREFIX_BYTES + index * 8
        value = struct.unpack_from("<Q", tail, index * 8)[0]
        address_class = classify_qword(space, value)
        lines.append(
            f"  RAW_QWORD descriptor={descriptor_name} descriptor_va=0x{descriptor_address:X} "
            f"offset=+0x{offset:X} value=0x{value:016X} "
            f"address_space_classification_if_pointer={address_class}"
        )
    remainder = tail[complete * 8:]
    if remainder:
        lines.append(
            f"  RAW_TAIL_REMAINDER descriptor={descriptor_name} "
            f"offset=+0x{PREFIX_BYTES + complete * 8:X} hex={remainder.hex()}"
        )


def read_exact(cp14, space, address, size):
    data, result = cp14.read_exact(space, address, size)
    if data is None or len(data) != size:
        status = getattr(result, "status", "UNKNOWN")
        return None, status
    return data, "OK"


def inspect_one_descriptor(
    cp14, space, blocks, current_block, current_cursor, name_cache,
    expected_name, descriptor_address, rows=DESCRIPTORS
):
    lines = []
    segment, segment_status = resolve_file_backed_segment(space, descriptor_address)
    lines.append(
        f"DESCRIPTOR name={expected_name} va=0x{descriptor_address:X} "
        f"segment_status={segment_status}"
    )
    if segment is None or segment_status != "FILE_BACKED":
        lines.append("  PREFIX_READ_STATUS=SKIPPED_SEGMENT_NOT_UNIQUELY_FILE_BACKED")
        return lines, False
    lines.append("  SEGMENT " + segment_description(segment))
    segment_end = segment.vmaddr + segment.filesize
    if descriptor_address + PREFIX_BYTES > segment_end:
        lines.append("  PREFIX_READ_STATUS=SKIPPED_PREFIX_CROSSES_FILE_BACKED_SEGMENT_END")
        return lines, False

    prefix, prefix_status = read_exact(cp14, space, descriptor_address, PREFIX_BYTES)
    lines.append(f"  PREFIX_READ_STATUS={prefix_status}")
    if prefix is None:
        return lines, False

    name_id, name_number = struct.unpack_from("<II", prefix, 0)
    decoded = cp15.decode_name(
        space, name_id, blocks, current_block, current_cursor, name_cache
    )
    decoded_name = cp15.safe_name(decoded)
    name_status = decoded.get("status", "UNKNOWN")
    name_match = name_status == "OK" and decoded_name == expected_name
    lines.extend([
        f"  PREFIX_RAW_0x20={prefix.hex()}",
        f"  FNAME_ID={name_id} FNAME_NUMBER={name_number} "
        f"DECODE_STATUS={name_status} DECODED_NAME={decoded_name!r}",
        f"  EXPECTED_NAME={expected_name!r} NAME_MATCH={'YES' if name_match else 'NO'}",
    ])

    control = RAW_PREFIX_CONTROLS.get(expected_name)
    if control:
        control_address, expected_hex = control
        control_match = descriptor_address == control_address and prefix.hex() == expected_hex
        lines.append(
            f"  RAW_PREFIX_CONTROL=REQUIRED expected_va=0x{control_address:X} "
            f"match={'YES' if control_match else 'NO'}"
        )
    else:
        control_match = True
        lines.append("  RAW_PREFIX_CONTROL=NOT_APPLICABLE")

    if not name_match or not control_match:
        lines.append("  TAIL_READ_STATUS=SKIPPED_PREFIX_IDENTITY_GATE")
        return lines, False

    try:
        window = calculate_window(space, descriptor_address, segment, rows)
    except Exception as exc:
        lines.append(f"  TAIL_READ_STATUS=SKIPPED_WINDOW_ERROR:{type(exc).__name__}:{exc}")
        return lines, False

    lines.append(
        f"  TAIL_WINDOW_START=0x{window['tail_start']:X} "
        f"TAIL_WINDOW_END=0x{window['window_end']:X} "
        f"TAIL_WINDOW_BYTES={window['tail_size']} "
        f"NEXT_DESCRIPTOR_SAME_SEGMENT={('0x%X' % window['next_descriptor']) if window['next_descriptor'] else 'NONE'} "
        f"STOP_REASON={window['stop_reason']}"
    )
    if window["tail_size"] == 0:
        lines.append("  TAIL_READ_STATUS=EMPTY_AT_VALID_BOUNDARY TAIL_RAW_HEX=")
        return lines, True

    tail, tail_status = read_exact(
        cp14, space, window["tail_start"], window["tail_size"]
    )
    lines.append(f"  TAIL_READ_STATUS={tail_status}")
    if tail is None:
        return lines, False
    lines.append(f"  TAIL_RAW_HEX={tail.hex()}")
    append_qword_rows(lines, space, expected_name, descriptor_address, tail)
    return lines, True


def copy_to_clipboard(report_text: str) -> str:
    try:
        process = subprocess.run(
            ["pbcopy"],
            input=report_text.encode("utf-8"),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            check=False,
        )
        return "OK" if process.returncode == 0 else "FAILED"
    except Exception:
        return "UNAVAILABLE"


def run(report_path: Path | None = None, clipboard: bool = True) -> tuple[str, str]:
    validate_descriptor_matrix()
    REPORT[:] = BASE_REPORT
    REPORT[4] = f"CP73_TAG={RUN_TAG}"
    output = Path(report_path) if report_path else DEFAULT_OUTPUT
    if output.exists():
        fail(f"Refusing to overwrite existing report: {output}")

    cp15.REPORT = REPORT
    cp14 = cp15.cp14
    cp14.REPORT = REPORT
    fd, data, space, objects, groups, chunks, blocks, current_block, current_cursor = cp15.initialize_core()
    successful = 0
    failed = 0
    name_cache = {}
    try:
        cp14.verify_registry_items(space, groups, chunks)
        REPORT.extend([
            "",
            "DESCRIPTOR INPUT MATRIX",
            f"DESCRIPTOR_INPUT_ROWS={len(DESCRIPTORS)}",
            f"DESCRIPTOR_UNIQUE_ADDRESSES={len({address for _, address in DESCRIPTORS})}",
            f"DESCRIPTOR_UNIQUE_NAMES={len({name for name, _ in DESCRIPTORS})}",
            f"MAX_TOTAL_WINDOW_BYTES=0x{MAX_TOTAL_WINDOW_BYTES:X}",
            f"MAX_TAIL_BYTES_PER_DESCRIPTOR=0x{MAX_TAIL_BYTES:X}",
            f"MAX_TOTAL_TAIL_BYTES=0x{len(DESCRIPTORS) * MAX_TAIL_BYTES:X}",
            "",
            "RAW DESCRIPTOR TAIL OBSERVATIONS",
        ])
        for name, address in DESCRIPTORS:
            lines, ok = inspect_one_descriptor(
                cp14, space, blocks, current_block, current_cursor,
                name_cache, name, address, DESCRIPTORS
            )
            REPORT.extend(lines)
            successful += int(ok)
            failed += int(not ok)

        status = "COMPLETE" if successful == len(DESCRIPTORS) and failed == 0 else "PARTIAL"
        REPORT.extend([
            "",
            "FINAL SUMMARY",
            f"DESCRIPTORS_TOTAL={len(DESCRIPTORS)}",
            f"DESCRIPTORS_COMPLETE={successful}",
            f"DESCRIPTORS_WITH_LIMITATIONS={failed}",
            f"CP73_STATUS={status}",
            f"CoreReadRequests={space.read_requests}",
            f"CoreReadSuccesses={space.read_successes}",
            f"CoreReadFailures={space.read_failures}",
            f"CoreBytesReturned={space.bytes_returned}",
            "CORE_ACCESS=READ_ONLY",
            "CORE_MODIFIED=NO",
            "NEW_CORE_CAPTURE=NO",
            "PROCESS_ATTACHED=NO",
            "LIVE_MEMORY_READ=NO",
            "DEBUGGER_USED=NO",
            "GAME_MEMORY_WRITTEN=NO",
            "IDA_ACCESSED=NO",
            "SQLITE_ACCESSED=NO",
            "FIELDCLASS_REGISTRY_IDENTIFIED=NO",
            "CONSTRUCTFN_IDENTIFIED=NO",
            "ALLOCATION_SIZE_IDENTIFIED=NO",
            "GETFIELDSIZE_IDENTIFIED=NO",
            "FPropertyLayoutValidated=NO",
            "STAGE_2=OPEN",
            "STAGE_3_UFUNCTION=BLOCKED",
        ])
    finally:
        data.close()
        os.close(fd)

    report_text = "\n".join(REPORT) + "\n"
    with output.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(report_text)
    clipboard_status = copy_to_clipboard(report_text) if clipboard else "SKIPPED"
    return report_text, clipboard_status


def self_test() -> None:
    validate_descriptor_matrix()
    if len(RAW_PREFIX_CONTROLS) != 5:
        fail("Expected five raw-prefix controls")
    for name, (_, raw_hex) in RAW_PREFIX_CONTROLS.items():
        raw = bytes.fromhex(raw_hex)
        if len(raw) != PREFIX_BYTES:
            fail(f"Raw-prefix control length invalid for {name}")
    try:
        validate_descriptor_matrix(DESCRIPTORS[:-1])
    except RuntimeError:
        pass
    else:
        fail("Missing descriptor row was not rejected")
    duplicate = list(DESCRIPTORS)
    duplicate[-1] = (duplicate[-1][0], duplicate[0][1])
    try:
        validate_descriptor_matrix(tuple(duplicate))
    except RuntimeError:
        pass
    else:
        fail("Duplicate descriptor address was not rejected")
    sample_segment = type(
        "Segment",
        (),
        {"index": 1, "name": "__DATA", "vmaddr": 0x1000,
         "vmsize": 0x1000, "fileoff": 0x2000, "filesize": 0x800},
    )()
    sample_range = type("Range", (), {"segment": sample_segment})()
    class SampleSpace:
        def covering_virtual(self, address):
            if sample_segment.vmaddr <= address < sample_segment.vmaddr + sample_segment.vmsize:
                return [sample_range]
            return []
        def classify(self, address):
            if sample_segment.vmaddr <= address < sample_segment.vmaddr + sample_segment.filesize:
                return "FILE_BACKED", [sample_range]
            return "NOT_FILE_BACKED", [sample_range]
    window = calculate_window(SampleSpace(), 0x1100, sample_segment, (("A", 0x1100), ("B", 0x1140)))
    if window["tail_size"] != 0x20 or window["window_end"] != 0x1140:
        fail("Next-descriptor clipping self-test failed")
    if classify_qword(SampleSpace(), 0) != "NULL":
        fail("NULL qword classification self-test failed")
    if classify_qword(SampleSpace(), 0x1100) != "FILE_BACKED":
        fail("File-backed qword classification self-test failed")
    print("CP73_SELF_TEST=PASS")
    print("CP73_SELF_TEST_CASES=5")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--report")
    parser.add_argument("--tag")
    args = parser.parse_args(argv)
    if args.tag:
        global RUN_TAG
        RUN_TAG = args.tag
    if args.self_test:
        self_test()
        return 0
    output = Path(args.report) if args.report else DEFAULT_OUTPUT
    try:
        report_text, clipboard_status = run(output, clipboard=True)
        print(report_text, end="")
        print(f"REPORT_PATH={output}")
        print(f"REPORT_BYTES={output.stat().st_size}")
        print(f"CLIPBOARD_STATUS={clipboard_status}")
        return 0 if "CP73_STATUS=COMPLETE" in report_text else 2
    except Exception as exc:
        failure = "\n".join(REPORT + [
            "",
            "CP73_STATUS=FAILED",
            f"ERROR={type(exc).__name__}: {exc}",
            "CORE_ACCESS=READ_ONLY_OR_NOT_STARTED",
            "CORE_MODIFIED=NO",
            "NEW_CORE_CAPTURE=NO",
            "PROCESS_ATTACHED=NO",
            "LIVE_MEMORY_READ=NO",
            "DEBUGGER_USED=NO",
            "GAME_MEMORY_WRITTEN=NO",
            "IDA_ACCESSED=NO",
            "SQLITE_ACCESSED=NO",
            "FIELDCLASS_REGISTRY_IDENTIFIED=NO",
            "CONSTRUCTFN_IDENTIFIED=NO",
            "ALLOCATION_SIZE_IDENTIFIED=NO",
            "GETFIELDSIZE_IDENTIFIED=NO",
            "FPropertyLayoutValidated=NO",
            "STAGE_2=OPEN",
            "STAGE_3_UFUNCTION=BLOCKED",
            "TRACEBACK:",
            traceback.format_exc().rstrip(),
        ]) + "\n"
        if not output.exists():
            try:
                with output.open("x", encoding="utf-8", newline="\n") as handle:
                    handle.write(failure)
            except Exception:
                pass
        print(failure, file=sys.stderr, end="")
        print(f"REPORT_PATH={output}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
