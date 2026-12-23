#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import os
import re
import struct
import subprocess
import sys
import traceback
from pathlib import Path

import ffield_full_chain_validation_probe as cp15

CP73_REPORT_BYTES = 45_067
CP73_REPORT_SHA256 = "7b3cad15b122f4187e3e3a570f4f37bc02a86f5d140e84b9b173b71c6d303f39"
CP73_REPORT_GIT_BLOB = "8ea8d4d03e4c699c5585de1309adf7d4dd92e1ec"
CP73_REPORT_PATH = "archive/reports/probes/SilverPalace_FFieldClass_Descriptor_Tail_CP73_20261223_054153_20021.txt"
CP73_REPORT_COMMIT = "dd5dc4fa361d465e91ba361c89ebf81ddea980c6"
CONTRACT_PATH = "archive/docs/CP74_FFIELDCLASS_PARENT_TARGET_AND_CALLBACK_POINTER_RECON_CONTRACT.md"
CONTRACT_BLOB = "ba04a90b83f0b78ac47cf08e86dfc482ca06e1c1"
CORE_BYTES = 11_733_532_672
VM_PROT_EXECUTE = 0x4
PREFIX_BYTES = 0x20
CODE_WINDOW_BYTES = 0x10

SOURCE_ROWS = (
    ("EnumProperty", 0x10D6EA640, 0x10D6EB710, 0x1017A6654),
    ("FieldPathProperty", 0x10D6EA6C0, 0x10D6EB710, 0x1017AB9E4),
    ("ArrayProperty", 0x10D6EB750, 0x10D6EB710, 0x10184B0E8),
    ("BoolProperty", 0x10D6EBB10, 0x10D6EB710, 0x10186ECCC),
    ("ByteProperty", 0x10D6EBB50, 0x10D6EBDD0, 0x101870634),
    ("ClassProperty", 0x10D6EBB90, 0x10D6EC090, 0x101872DF0),
    ("DelegateProperty", 0x10D6EBBD0, 0x10D6EB710, 0x101873C50),
    ("InterfaceProperty", 0x10D6EBC10, 0x10D6EB710, 0x101875B74),
    ("LazyObjectProperty", 0x10D6EBC50, 0x10D6EB790, 0x101876AF0),
    ("MapProperty", 0x10D6EBC90, 0x10D6EB710, 0x101878FD0),
    ("MulticastInlineDelegateProperty", 0x10D6EBD10, 0x10D6EBCD0, 0x101883A38),
    ("MulticastSparseDelegateProperty", 0x10D6EBD50, 0x10D6EBCD0, 0x101884334),
    ("NameProperty", 0x10D6EBD90, 0x10D6EB710, 0x1018843F0),
    ("Int8Property", 0x10D6EBE10, 0x10D6EBDD0, 0x101884CF0),
    ("Int16Property", 0x10D6EBE50, 0x10D6EBDD0, 0x101884E18),
    ("IntProperty", 0x10D6EBE90, 0x10D6EBDD0, 0x101884F40),
    ("Int64Property", 0x10D6EBED0, 0x10D6EBDD0, 0x101885068),
    ("UInt16Property", 0x10D6EBF10, 0x10D6EBDD0, 0x101885190),
    ("UInt32Property", 0x10D6EBF50, 0x10D6EBDD0, 0x1018852B8),
    ("UInt64Property", 0x10D6EBF90, 0x10D6EBDD0, 0x1018853E0),
    ("FloatProperty", 0x10D6EBFD0, 0x10D6EBDD0, 0x101885508),
    ("DoubleProperty", 0x10D6EC010, 0x10D6EBDD0, 0x101885630),
    ("ObjectProperty", 0x10D6EC090, 0x10D6EB790, 0x101886914),
    ("OptionalProperty", 0x10D6EC0D0, 0x10D6EB710, 0x10188838C),
    ("SetProperty", 0x10D6EC110, 0x10D6EB710, 0x1018920A8),
    ("SoftClassProperty", 0x10D6EC150, 0x10D6EC190, 0x101896630),
    ("SoftObjectProperty", 0x10D6EC190, 0x10D6EB790, 0x101896FA0),
    ("StructProperty", 0x10D6EC1D0, 0x10D6EB710, 0x101898ACC),
    ("WeakObjectProperty", 0x10D6EC210, 0x10D6EB790, 0x10189C130),
    ("StrProperty", 0x10D6ECDF0, 0x10D6EB710, 0x1018D293C),
    ("TextProperty", 0x10D6ECE30, 0x10D6EB710, 0x1018D45FC),
)

PARENT_TARGETS = (
    (0x10D6EB710, None, 13),
    (0x10D6EB790, None, 4),
    (0x10D6EBDD0, None, 10),
    (0x10D6EBCD0, None, 2),
    (0x10D6EC090, "ObjectProperty", 1),
    (0x10D6EC190, "SoftObjectProperty", 1),
)

HEADER_RE = re.compile(r"^DESCRIPTOR name=(\S+) va=(0x[0-9A-Fa-f]+) segment_status=(\S+)$")
QWORD_RE = re.compile(
    r"^\s+RAW_QWORD descriptor=(\S+) descriptor_va=(0x[0-9A-Fa-f]+) "
    r"offset=(\+0x[0-9A-Fa-f]+) value=(0x[0-9A-Fa-f]+) "
)
NAME_RE = re.compile(r"^\s+EXPECTED_NAME='([^']+)' NAME_MATCH=(\S+)$")

REPORT_BASE = [
    "SILVER PALACE FFIELDCLASS PARENT-TARGET / CALLBACK-POINTER RECONNAISSANCE — CP74",
    "Purpose: resolve only the six raw +0x20 targets and characterize the 31 raw +0x30 targets.",
    "All qword meanings remain unassigned; executable mapping is not proof of function identity.",
    f"CP73_REPORT_PATH={CP73_REPORT_PATH}",
    f"CP73_REPORT_COMMIT={CP73_REPORT_COMMIT}",
    f"CP73_REPORT_GIT_BLOB={CP73_REPORT_GIT_BLOB}",
    f"CONTRACT_PATH={CONTRACT_PATH}",
    f"CONTRACT_BLOB={CONTRACT_BLOB}",
]
REPORT: list[str] = []


def fail(message: str) -> None:
    raise RuntimeError(message)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_blob_sha(data: bytes) -> str:
    header = b"blob " + str(len(data)).encode("ascii") + b"\0"
    return hashlib.sha1(header + data).hexdigest()


def expected_rows() -> tuple[tuple[str, int, int, int], ...]:
    return SOURCE_ROWS


def parse_cp73_report_text(report_text: str) -> list[dict]:
    rows: list[dict] = []
    current = None
    status_complete = "CP73_STATUS=COMPLETE" in report_text.splitlines()
    for line in report_text.splitlines():
        match = HEADER_RE.match(line)
        if match:
            if current is not None:
                rows.append(current)
            current = {
                "name": match.group(1),
                "va": int(match.group(2), 16),
                "segment_status": match.group(3),
                "qwords": {},
                "decoded_name": None,
                "name_match": None,
            }
            continue
        if current is None:
            continue
        match = QWORD_RE.match(line)
        if match:
            if match.group(1) != current["name"] or int(match.group(2), 16) != current["va"]:
                fail("CP73 report qword is detached from its descriptor header")
            offset = match.group(3)
            if offset in current["qwords"]:
                fail(f"Duplicate CP73 qword offset {offset} for {current['name']}")
            current["qwords"][offset] = int(match.group(4), 16)
            continue
        match = NAME_RE.match(line)
        if match:
            current["decoded_name"] = match.group(1)
            current["name_match"] = match.group(2)
    if current is not None:
        rows.append(current)
    if not status_complete:
        fail("Pinned CP73 report does not state CP73_STATUS=COMPLETE")
    if len(rows) != len(SOURCE_ROWS):
        fail(f"Expected 31 CP73 descriptors, got {len(rows)}")
    expected = []
    for name, address, parent, code in SOURCE_ROWS:
        expected.append((name, address, parent, code))
    actual = []
    for row in rows:
        for offset in ("+0x20", "+0x28", "+0x30", "+0x38"):
            if offset not in row["qwords"]:
                fail(f"CP73 row {row['name']} missing raw qword {offset}")
        if row["qwords"]["+0x28"] != 0 or row["qwords"]["+0x38"] != 0:
            fail(f"CP73 null-qword control changed for {row['name']}")
        if row["segment_status"] != "FILE_BACKED":
            fail(f"CP73 descriptor is not FILE_BACKED: {row['name']}")
        if row["decoded_name"] != row["name"] or row["name_match"] != "YES":
            fail(f"CP73 descriptor-name control mismatch: {row['name']}")
        actual.append((
            row["name"], row["va"], row["qwords"]["+0x20"], row["qwords"]["+0x30"]
        ))
    if tuple(actual) != tuple(expected):
        fail("CP73 descriptor/qword matrix differs from the pinned CP74 contract")
    if len({row["va"] for row in rows}) != 31:
        fail("CP73 source descriptor addresses are not unique")
    if len({row["qwords"]["+0x30"] for row in rows}) != 31:
        fail("CP73 +0x30 values are not 31 unique targets")
    observed_parents = {}
    for row in rows:
        target = row["qwords"]["+0x20"]
        observed_parents[target] = observed_parents.get(target, 0) + 1
    expected_parents = {address: count for address, _, count in PARENT_TARGETS}
    if observed_parents != expected_parents:
        fail(f"CP73 +0x20 target frequency mismatch: {observed_parents!r}")
    return rows


def validate_cp73_report(path: Path) -> tuple[list[dict], bytes]:
    if not path.is_file():
        fail(f"Pinned CP73 report file is missing: {path}")
    raw = path.read_bytes()
    if len(raw) != CP73_REPORT_BYTES:
        fail(f"Unexpected CP73 report byte count: {len(raw)}")
    if sha256_bytes(raw) != CP73_REPORT_SHA256:
        fail("CP73 report SHA-256 mismatch")
    if git_blob_sha(raw) != CP73_REPORT_GIT_BLOB:
        fail("CP73 report Git blob mismatch")
    try:
        text = raw.decode("utf-8", "strict")
    except UnicodeDecodeError as exc:
        fail(f"CP73 report is not strict UTF-8: {exc}")
    return parse_cp73_report_text(text), raw


def describe_segment(segment) -> str:
    return (
        f"index={segment.index} name={segment.name} vm=0x{segment.vmaddr:X} "
        f"vmsize=0x{segment.vmsize:X} fileoff=0x{segment.fileoff:X} "
        f"filesize=0x{segment.filesize:X} maxprot=0x{segment.maxprot:X} "
        f"initprot=0x{segment.initprot:X}"
    )


def inspect_parent_target(
    cp14, cp15, space, target: int, expected_name: str | None,
    blocks, current_block: int, current_cursor: int, name_cache: dict,
) -> dict:
    status, matches = space.classify(target)
    result = {
        "target": target,
        "expected_name": expected_name,
        "status": status,
        "raw": None,
        "fname_id": None,
        "decoded_name": None,
        "decode_status": "NOT_RUN",
        "segment": None,
    }
    if status != "FILE_BACKED" or len(matches) != 1:
        result["status"] = "MAP_" + status
        return result
    segment = matches[0].segment
    result["segment"] = describe_segment(segment)
    if target + PREFIX_BYTES > segment.file_vm_end:
        result["status"] = "WINDOW_CROSSES_FILE_BACKED_SEGMENT_END"
        return result
    raw, rr = cp14.read_exact(space, target, PREFIX_BYTES)
    if raw is None or len(raw) != PREFIX_BYTES:
        result["status"] = "READ_" + rr.status
        return result
    fname_id = struct.unpack_from("<I", raw, 0)[0]
    decoded = cp15.decode_name(
        space, fname_id, blocks, current_block, current_cursor, name_cache
    )
    name = cp15.safe_name(decoded)
    result.update({
        "raw": raw,
        "fname_id": fname_id,
        "decoded_name": name,
        "decode_status": decoded.get("status", "UNKNOWN"),
    })
    if decoded.get("status") != "OK" or not name:
        result["status"] = "FNAME_" + str(decoded.get("status", "UNKNOWN"))
    elif expected_name is not None and name != expected_name:
        result["status"] = "KNOWN_NAME_MISMATCH"
    else:
        result["status"] = "OK"
    return result


def inspect_code_target(cp14, space, target: int) -> dict:
    status, matches = space.classify(target)
    result = {
        "target": target,
        "status": status,
        "segment": None,
        "executable_protection": None,
        "raw": None,
    }
    if status != "FILE_BACKED" or len(matches) != 1:
        result["status"] = "MAP_" + status
        return result
    segment = matches[0].segment
    result["segment"] = describe_segment(segment)
    result["executable_protection"] = bool(segment.initprot & VM_PROT_EXECUTE)
    if target + CODE_WINDOW_BYTES > segment.file_vm_end:
        result["status"] = "WINDOW_CROSSES_FILE_BACKED_SEGMENT_END"
        return result
    raw, rr = cp14.read_exact(space, target, CODE_WINDOW_BYTES)
    if raw is None or len(raw) != CODE_WINDOW_BYTES:
        result["status"] = "READ_" + rr.status
        return result
    result["raw"] = raw
    result["status"] = "OK"
    return result


def build_mock_cp73_report() -> str:
    lines = ["CP73_STATUS=COMPLETE", "DESCRIPTORS_TOTAL=31", "DESCRIPTORS_COMPLETE=31"]
    for name, address, parent, code in SOURCE_ROWS:
        lines.extend([
            f"DESCRIPTOR name={name} va=0x{address:X} segment_status=FILE_BACKED",
            f"  EXPECTED_NAME='{name}' NAME_MATCH=YES",
            f"  RAW_QWORD descriptor={name} descriptor_va=0x{address:X} offset=+0x20 value=0x{parent:016X} address_space_classification_if_pointer=FILE_BACKED",
            f"  RAW_QWORD descriptor={name} descriptor_va=0x{address:X} offset=+0x28 value=0x0000000000000000 address_space_classification_if_pointer=NULL",
            f"  RAW_QWORD descriptor={name} descriptor_va=0x{address:X} offset=+0x30 value=0x{code:016X} address_space_classification_if_pointer=FILE_BACKED",
            f"  RAW_QWORD descriptor={name} descriptor_va=0x{address:X} offset=+0x38 value=0x0000000000000000 address_space_classification_if_pointer=NULL",
        ])
    return "\n".join(lines) + "\n"


def self_test() -> None:
    parsed = parse_cp73_report_text(build_mock_cp73_report())
    if len(parsed) != 31:
        fail("Synthetic CP73 matrix did not parse 31 rows")
    if len({row["qwords"]["+0x20"] for row in parsed}) != 6:
        fail("Synthetic +0x20 target set should contain six addresses")
    if len({row["qwords"]["+0x30"] for row in parsed}) != 31:
        fail("Synthetic +0x30 target set should contain 31 addresses")
    broken = build_mock_cp73_report().replace(
        "offset=+0x20 value=0x000000010D6EC090",
        "offset=+0x20 value=0x000000010D6EC091",
        1,
    )
    try:
        parse_cp73_report_text(broken)
    except RuntimeError:
        pass
    else:
        fail("Altered parent-target matrix was not rejected")
    broken = build_mock_cp73_report().replace(
        "offset=+0x30 value=0x00000001017A6654",
        "offset=+0x30 value=0x00000001017A6658",
        1,
    )
    try:
        parse_cp73_report_text(broken)
    except RuntimeError:
        pass
    else:
        fail("Altered +0x30 target matrix was not rejected")
    print("CP74_SELF_TEST=PASS")
    print("CP74_SELF_TEST_CASES=4")


def copy_to_clipboard(report_text: str) -> str:
    try:
        process = subprocess.run(
            ["pbcopy"], input=report_text.encode("utf-8"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
        )
        return "OK" if process.returncode == 0 else f"FAILED_EXIT_{process.returncode}"
    except Exception as exc:
        return "FAILED_" + type(exc).__name__


def run(cp73_report: Path, report_path: Path, tag: str, clipboard: bool = True):
    rows, _ = validate_cp73_report(cp73_report)
    if report_path.exists():
        fail(f"Refusing to overwrite existing report: {report_path}")
    report = list(REPORT_BASE)
    report.append(f"CP74_TAG={tag}")
    report.extend([
        f"CP73_REPORT_BYTES={CP73_REPORT_BYTES}",
        f"CP73_REPORT_SHA256={CP73_REPORT_SHA256}",
        f"CP73_REPORT_GIT_BLOB={CP73_REPORT_GIT_BLOB}",
        f"CORE_EXPECTED_BYTES={CORE_BYTES}",
        f"SOURCE_DESCRIPTOR_ROWS={len(rows)}",
        f"PARENT_TARGETS_UNIQUE={len(PARENT_TARGETS)}",
        "CODE_TARGETS_EXPECTED=31",
        "NO_IDA_SLIDE_CONVERSION=YES",
        "NO_FUNCTION_SEMANTICS_ASSIGNED=YES",
    ])
    cp15.REPORT = report
    cp14 = cp15.cp14
    cp14.REPORT = report
    fd, data, space, objects, groups, chunks, blocks, current_block, current_cursor = cp15.initialize_core()
    parent_results = {}
    code_results = {}
    name_cache = {}
    try:
        cp14.verify_registry_items(space, groups, chunks)
        print("CP74_CORE_AND_REGISTRY_VALIDATION=PASS", flush=True)
        for target, expected_name, count in PARENT_TARGETS:
            result = inspect_parent_target(
                cp14, cp15, space, target, expected_name,
                blocks, current_block, current_cursor, name_cache,
            )
            parent_results[target] = result
        for target, expected_name, count in PARENT_TARGETS:
            result = parent_results[target]
            report.extend([
                "",
                f"PARENT_TARGET va=0x{target:X} source_rows={count} expected_name={expected_name or 'UNSPECIFIED'}",
                f"  TARGET_STATUS={result['status']}",
                f"  TARGET_SEGMENT={result['segment'] or 'NONE'}",
                f"  FNAME_ID={('0x%08X' % result['fname_id']) if result['fname_id'] is not None else 'NONE'}",
                f"  FNAME_DECODE_STATUS={result['decode_status']}",
                f"  DECODED_NAME={result['decoded_name'] or 'UNRESOLVED'}",
                f"  RAW_PREFIX_0x20={result['raw'].hex() if result['raw'] is not None else 'UNREAD'}",
            ])
        report.extend(["", "RAW +0x20 LINKS — NO MEMBER SEMANTICS ASSIGNED"])
        for row in rows:
            target = row["qwords"]["+0x20"]
            result = parent_results[target]
            report.append(
                f"RAW_LINK source={row['name']} source_va=0x{row['va']:X} "
                f"offset=+0x20 target_va=0x{target:X} "
                f"target_name={result['decoded_name'] or 'UNRESOLVED'} "
                f"target_status={result['status']}"
            )
        print("CP74_PARENT_TARGETS_READ=" + str(sum(r["status"] == "OK" for r in parent_results.values())), flush=True)
        for name, address, parent, code in SOURCE_ROWS:
            code_results[code] = inspect_code_target(cp14, space, code)
        report.extend(["", "RAW +0x30 TARGET SEGMENT / BYTE OBSERVATIONS"])
        for name, address, parent, code in SOURCE_ROWS:
            result = code_results[code]
            report.extend([
                f"CODE_TARGET source={name} source_va=0x{address:X} offset=+0x30 target_va=0x{code:X}",
                f"  TARGET_STATUS={result['status']}",
                f"  SEGMENT={result['segment'] or 'NONE'}",
                f"  VM_PROT_EXECUTE={'YES' if result['executable_protection'] else 'NO' if result['executable_protection'] is not None else 'UNKNOWN'}",
                f"  RAW_FIRST_0x10={result['raw'].hex() if result['raw'] is not None else 'UNREAD'}",
            ])
        parent_ok = sum(r["status"] == "OK" for r in parent_results.values())
        code_ok = sum(r["status"] == "OK" for r in code_results.values())
        exec_count = sum(r["executable_protection"] is True for r in code_results.values())
        report.extend([
            "",
            "FINAL SUMMARY",
            f"PARENT_TARGETS_TOTAL={len(PARENT_TARGETS)}",
            f"PARENT_TARGETS_COMPLETE={parent_ok}",
            f"CODE_TARGETS_TOTAL={len(code_results)}",
            f"CODE_TARGETS_COMPLETE={code_ok}",
            f"CODE_TARGETS_IN_EXECUTABLE_SEGMENT={exec_count}",
            f"CP74_STATUS={'COMPLETE' if parent_ok == len(PARENT_TARGETS) and code_ok == 31 else 'PARTIAL'}",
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
    report_text = "\n".join(report) + "\n"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(report_text)
    clipboard_status = copy_to_clipboard(report_text) if clipboard else "SKIPPED"
    return report_text, clipboard_status


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cp73-report", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--tag", default="CP74")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        self_test()
        return 0
    if args.cp73_report is None or args.report is None:
        parser.error("--cp73-report and --report are required")
    try:
        report_text, clipboard = run(args.cp73_report, args.report, args.tag)
        print(report_text, end="")
        print(f"REPORT_PATH={args.report}")
        print(f"REPORT_BYTES={args.report.stat().st_size}")
        print(f"REPORT_SHA256={sha256_bytes(args.report.read_bytes())}")
        print(f"REPORT_GIT_BLOB={git_blob_sha(args.report.read_bytes())}")
        print(f"CLIPBOARD_STATUS={clipboard}")
        return 0
    except Exception as exc:
        failed = list(REPORT_BASE) + [
            f"CP74_TAG={args.tag}",
            "CP74_STATUS=FAILED",
            f"ERROR={type(exc).__name__}: {exc}",
            "TRACEBACK:",
            traceback.format_exc().rstrip(),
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
        ]
        if args.report and not args.report.exists():
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text("\n".join(failed) + "\n", encoding="utf-8")
        print("\n".join(failed), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
