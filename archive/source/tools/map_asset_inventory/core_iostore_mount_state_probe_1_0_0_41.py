#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime as dt
import os
import struct
import sys
from pathlib import Path
from typing import Any

EXPECTED_CORE_BYTES = 11_599_642_624
EXPECTED_CORE_MTIME_NS = 1_798_125_447_057_859_436
EXPECTED_MAIN_UUID = "149022eb5fdb350f8818f8ab7ae9daa0"
EXPECTED_SLIDE = 0x75C000
GUID_FIELD_OFFSET = 0x24
READER_GUID_OFFSET = 0xC0
READER_OBJECT_SIZE = 0x360
MANAGER_RECORD_SIZE = 0x40
MAX_FSTRING_CHARS = 8192
VM_PROT_WRITE = 0x2
TARGETS = (
    {
        "label": "UTOC_27BB",
        "guid": "3455B7BA4BBC2BC46365C39BE37765EB",
        "folder": "Normal-1.0.0.17-001",
        "utoc": "pakchunk27bb-artresenvopenworldstaticmesh-iosclient_7_p.utoc",
        "pak": "pakchunk27bb-artresenvopenworldstaticmesh-iosclient_7_p.pak",
    },
    {
        "label": "UTOC_27AB",
        "guid": "37866CFC47150995B7423487A04AF9E9",
        "folder": "Normal-1.0.0.10-001",
        "utoc": "pakchunk27ab-artresenvopenworldstaticmeshpoiitoq-iosclient_1_p.utoc",
        "pak": "pakchunk27ab-artresenvopenworldstaticmeshpoiitoq-iosclient_1_p.pak",
    },
)


def fail(message: str) -> None:
    raise RuntimeError(message)


def guid_memory_bytes(guid: str) -> bytes:
    words = [int(guid[i:i + 8], 16) for i in range(0, 32, 8)]
    return struct.pack("<4I", *words)


def read_fstring(space: Any, address: int) -> dict[str, Any]:
    header = space.read(address, 16)
    if header.status != "OK":
        return {"status": "HEADER_" + header.status}
    pointer, num, capacity = struct.unpack("<Qii", header.data)
    if num == 0:
        return {"status": "EMPTY", "value": ""}
    if pointer == 0 or num < 0 or num > MAX_FSTRING_CHARS or capacity < num:
        return {
            "status": "INVALID_HEADER",
            "pointer": pointer,
            "num": num,
            "capacity": capacity,
        }
    payload = space.read(pointer, num * 2)
    if payload.status != "OK":
        return {
            "status": "PAYLOAD_" + payload.status,
            "pointer": pointer,
            "num": num,
            "capacity": capacity,
        }
    try:
        decoded = payload.data.decode("utf-16le", errors="strict")
    except UnicodeDecodeError:
        return {
            "status": "UTF16_DECODE_ERROR",
            "pointer": pointer,
            "num": num,
            "capacity": capacity,
        }
    value = decoded.split("\0", 1)[0]
    if any(ord(ch) < 0x20 and ch not in "\t\r\n" for ch in value):
        return {
            "status": "CONTROL_CHARACTERS",
            "pointer": pointer,
            "num": num,
            "capacity": capacity,
        }
    return {
        "status": "OK",
        "value": value,
        "pointer": pointer,
        "num": num,
        "capacity": capacity,
    }


def parse_manager_record(space: Any, base: int, expected_guid: bytes) -> dict[str, Any]:
    raw_result = space.read(base, MANAGER_RECORD_SIZE)
    if raw_result.status != "OK":
        return {"status": "RECORD_" + raw_result.status}
    raw = raw_result.data
    guid = raw[GUID_FIELD_OFFSET:GUID_FIELD_OFFSET + 16]
    if guid != expected_guid:
        return {"status": "GUID_MISMATCH"}
    path = read_fstring(space, base)
    mount_point = read_fstring(space, base + 0x10)
    pak_order = struct.unpack_from("<i", raw, 0x20)[0]
    state_word = struct.unpack_from("<I", raw, 0x34)[0]
    return {
        "status": "PARSED",
        "path": path,
        "mount_point": mount_point,
        "pak_order": pak_order,
        "state_word_raw": state_word,
        "tail_hex": raw[0x38:0x40].hex(),
    }


def target_path_match(path_value: str, target: dict[str, str]) -> tuple[bool, bool]:
    normalized = path_value.replace("\\", "/").lower()
    basename_match = normalized.rsplit("/", 1)[-1] == target["pak"].lower()
    folder_match = f"/{target['folder'].lower()}/" in f"/{normalized.strip('/')}/"
    return basename_match, folder_match


def image_ranges(main_image: dict[str, Any]) -> list[dict[str, Any]]:
    slide = int(main_image["slide"])
    result = []
    for segment in main_image["segments"]:
        result.append({
            "name": segment["name"],
            "start": int(segment["vmaddr"]) + slide,
            "end": int(segment["vmaddr"]) + slide + int(segment["vmsize"]),
            "file_end": int(segment["vmaddr"]) + slide + int(segment["filesize"]),
        })
    return result


def pointer_in_main_image(pointer: int, ranges: list[dict[str, Any]], text_only: bool = False) -> bool:
    for item in ranges:
        if item["start"] <= pointer < item["file_end"]:
            if not text_only or item["name"] == "__TEXT":
                return True
    return False


def inspect_reader_object(
    space: Any,
    base: int,
    expected_guid: bytes,
    main_ranges: list[dict[str, Any]],
) -> dict[str, Any] | None:
    if base <= 0 or base % 16:
        return None
    raw_result = space.read(base, READER_OBJECT_SIZE)
    if raw_result.status != "OK":
        return None
    raw = raw_result.data
    if raw[READER_GUID_OFFSET:READER_GUID_OFFSET + 16] != expected_guid:
        return None
    vtable = struct.unpack_from("<Q", raw, 0)[0]
    refcount = struct.unpack_from("<I", raw, 8)[0]
    if refcount > 1_000_000 or not pointer_in_main_image(vtable, main_ranges):
        return None
    vtable_result = space.read(vtable, 4 * 8)
    if vtable_result.status != "OK":
        return None
    vtable_entries = struct.unpack("<4Q", vtable_result.data)
    executable_entries = sum(
        1 for value in vtable_entries
        if pointer_in_main_image(value, main_ranges, text_only=True)
    )
    if executable_entries == 0:
        return None
    mount_point = read_fstring(space, base + 0xE0)
    return {
        "base": base,
        "vtable": vtable,
        "refcount": refcount,
        "vtable_executable_entries": executable_entries,
        "byte_2E9": raw[0x2E9],
        "dword_2F0_raw": struct.unpack_from("<I", raw, 0x2F0)[0],
        "byte_351": raw[0x351],
        "mount_point": mount_point,
    }


def scan_guid_in_writable_segments(core: Any, pattern: bytes) -> tuple[list[int], int, int]:
    hits: set[int] = set()
    bytes_scanned = 0
    segments_scanned = 0
    for segment in core.parsed["segments"]:
        if not (segment.initprot & VM_PROT_WRITE) or segment.filesize <= 0:
            continue
        start = segment.fileoff
        end = start + segment.filesize
        bytes_scanned += segment.filesize
        segments_scanned += 1
        cursor = start
        while True:
            found = core.data.find(pattern, cursor, end)
            if found < 0:
                break
            hits.add(segment.vmaddr + (found - segment.fileoff))
            cursor = found + 1
    return sorted(hits), bytes_scanned, segments_scanned


def collect_target_results(core: Any, target: dict[str, str], main: dict[str, Any]) -> dict[str, Any]:
    expected_guid = guid_memory_bytes(target["guid"])
    space = core.address_space
    main_ranges = image_ranges(main)
    hits, scanned_bytes, scanned_segments = scan_guid_in_writable_segments(core, expected_guid)
    record_candidates = []
    reader_candidates = []
    for guid_address in hits:
        record_base = guid_address - GUID_FIELD_OFFSET
        record_candidate = None
        if record_base > 0 and record_base % 8 == 0 and space.classify(record_base)[0] == "FILE_BACKED":
            parsed = parse_manager_record(space, record_base, expected_guid)
            if parsed["status"] == "PARSED":
                path_value = parsed["path"].get("value", "") if parsed["path"]["status"] == "OK" else ""
                basename_match, folder_match = target_path_match(path_value, target) if path_value else (False, False)
                record_candidate = {
                    "guid_va": guid_address,
                    "record_base": record_base,
                    "path_basename_match": basename_match,
                    "path_expected_folder_match": folder_match,
                    **parsed,
                }
                record_candidates.append(record_candidate)
        reader_base = guid_address - READER_GUID_OFFSET
        reader = inspect_reader_object(space, reader_base, expected_guid, main_ranges)
        if reader is not None:
            reader_candidates.append({
                "guid_va": guid_address,
                **reader,
            })
    exact_records = [
        item for item in record_candidates
        if item["path_basename_match"] and item["path_expected_folder_match"]
    ]
    return {
        "guid": target["guid"],
        "folder": target["folder"],
        "utoc": target["utoc"],
        "pak": target["pak"],
        "guid_hits_in_writable_segments": len(hits),
        "bytes_scanned": scanned_bytes,
        "writable_segments_scanned": scanned_segments,
        "manager_record_candidates": record_candidates,
        "exact_manager_path_records": exact_records,
        "reader_object_candidates": reader_candidates,
    }


def render_report(core_path: Path, core_size: int, core_mtime_ns: int, main: dict[str, Any], results: list[dict[str, Any]]) -> str:
    lines = [
        "SILVER PALACE 1.0.0.41 — EXISTING CORE IoStore / PAK RUNTIME STATE PROBE",
        "===========================================================================",
        f"Generated: {dt.datetime.now().astimezone().isoformat()}",
        f"CORE_PATH={core_path}",
        f"CORE_BYTES={core_size}",
        f"CORE_MTIME_NS={core_mtime_ns}",
        "CORE_OPEN_MODE=O_RDONLY",
        "CORE_MMAP_ACCESS=ACCESS_READ",
        "NEW_CORE_CAPTURE=NO",
        "PROCESS_ATTACH=NO",
        "LIVE_MEMORY_READ=NO",
        "GAME_MEMORY_WRITTEN=NO",
        "CORE_MODIFIED=NO",
        f"MAIN_IMAGE_PATH={main.get('path')}",
        f"MAIN_IMAGE_UUID={main.get('uuid')}",
        f"MAIN_IMAGE_SLIDE=0x{main.get('slide', 0):X}",
        f"MAIN_IMAGE_CURRENTLY_EXECUTING={int(bool(main.get('currently_executing')))}",
        "",
        "LAYOUT BASIS",
        "------------",
        "The existing IDA disassembly of sub_10238D078 shows a 0x360-byte reader-side object with EncryptionKeyGuid at +0xC0.",
        "The same function writes 0x40-byte mount-manager result records: path FString at +0x00, mount-point FString at +0x10, PakOrder at +0x20, GUID at +0x24, and an uninterpreted status dword at +0x34.",
        "A manager record proves the game mount manager processed/tracked that PAK path; it does NOT alone prove successful IoStore mount or actual package reads.",
        "The +0x34 dword and reader fields +0x2E9/+0x2F0/+0x351 are reported raw and are not semantically interpreted by this probe.",
        "",
    ]
    for result in results:
        lines.extend([
            f"TARGET {result['pak']}",
            f"  GUID={result['guid']}",
            f"  VERSION_FOLDER={result['folder']}",
            f"  GUID_HITS_IN_WRITABLE_SEGMENTS={result['guid_hits_in_writable_segments']}",
            f"  WRITABLE_SEGMENTS_SCANNED={result['writable_segments_scanned']}",
            f"  WRITABLE_FILE_BACKED_BYTES_SCANNED={result['bytes_scanned']}",
            f"  MANAGER_RECORD_CANDIDATES={len(result['manager_record_candidates'])}",
            f"  EXACT_MANAGER_PATH_RECORDS={len(result['exact_manager_path_records'])}",
            f"  VALID_READER_OBJECT_CANDIDATES={len(result['reader_object_candidates'])}",
        ])
        for index, record in enumerate(result["manager_record_candidates"], 1):
            path_result = record["path"]
            mount_result = record["mount_point"]
            lines.extend([
                f"  MANAGER_RECORD_CANDIDATE_{index}",
                f"    RECORD_BASE=0x{record['record_base']:X}",
                f"    GUID_VA=0x{record['guid_va']:X}",
                f"    PATH_STATUS={path_result['status']}",
                f"    PATH={path_result.get('value', '<unreadable>')}",
                f"    MOUNT_POINT_STATUS={mount_result['status']}",
                f"    MOUNT_POINT={mount_result.get('value', '<unreadable>')}",
                f"    PATH_BASENAME_MATCH={int(record['path_basename_match'])}",
                f"    PATH_EXPECTED_FOLDER_MATCH={int(record['path_expected_folder_match'])}",
                f"    PAK_ORDER={record['pak_order']}",
                f"    STATUS_DWORD_RAW_0x34=0x{record['state_word_raw']:08X}",
                f"    RECORD_TAIL_0x38={record['tail_hex']}",
            ])
        for index, reader in enumerate(result["reader_object_candidates"], 1):
            mount = reader["mount_point"]
            lines.extend([
                f"  READER_OBJECT_CANDIDATE_{index}",
                f"    OBJECT_BASE=0x{reader['base']:X}",
                f"    GUID_VA=0x{reader['guid_va']:X}",
                f"    VTABLE=0x{reader['vtable']:X}",
                f"    REFCOUNT_RAW={reader['refcount']}",
                f"    VTABLE_EXECUTABLE_ENTRIES={reader['vtable_executable_entries']}",
                f"    BYTE_0x2E9_RAW=0x{reader['byte_2E9']:02X}",
                f"    DWORD_0x2F0_RAW=0x{reader['dword_2F0_raw']:08X}",
                f"    BYTE_0x351_RAW=0x{reader['byte_351']:02X}",
                f"    MOUNT_POINT_STATUS={mount['status']}",
                f"    MOUNT_POINT={mount.get('value', '<unreadable>')}",
            ])
        if result["exact_manager_path_records"]:
            lines.append("  ASSESSMENT=GAME_MOUNT_MANAGER_TRACKED_EXACT_TARGET_PAK_PATH")
            lines.append("  SUCCESSFUL_IOSTORE_MOUNT=NOT_PROVEN_BY_MANAGER_RECORD_ALONE")
        elif result["reader_object_candidates"]:
            lines.append("  ASSESSMENT=STRUCTURALLY_VALID_IOSTORE_READER_OBJECT_WITH_TARGET_GUID")
            lines.append("  EXACT_MANAGER_PAK_PATH=NOT_CONFIRMED")
            lines.append("  SUCCESSFUL_IOSTORE_MOUNT=NOT_PROVEN")
        elif result["guid_hits_in_writable_segments"]:
            lines.append("  ASSESSMENT=GUID_BYTES_FOUND_BUT_NO_EXACT_MANAGER_RECORD_OR_VALID_READER_OBJECT")
        else:
            lines.append("  ASSESSMENT=NO_GUID_HITS_IN_SCANNED_WRITABLE_FILE_BACKED_MEMORY")
            lines.append("  NEGATIVE_SCOPE=WRITABLE_FILE_BACKED_SEGMENTS_ONLY; DOES_NOT_PROVE_CONTAINER_WAS_NEVER_USED")
        lines.append("")
    lines.extend([
        "OVERALL INTERPRETATION",
        "----------------------",
        "Exact manager path record = direct evidence that this game build's mount manager processed/tracked the target _p.pak/IoStore pair.",
        "A manager record can also represent a deferred mount (the static code has a DeferredMissingEncryptionKey branch that still records the entry).",
        "A structurally valid reader object corroborates that a reader-side object exists for the GUID, but without an exact path or decoded status it is not proof of successful mount.",
        "This probe does not claim that an asset was actually read. Proving content use requires package-read/request evidence or a confirmed mounted state plus path-specific read activity.",
        "",
        "STATUS=COMPLETED_READ_ONLY",
    ])
    return "\n".join(lines) + "\n"


def run_self_tests() -> None:
    class Result:
        def __init__(self, status: str, data: bytes):
            self.status = status
            self.data = data

    class FixtureSpace:
        def __init__(self, start: int, size: int):
            self.start = start
            self.data = bytearray(size)

        def write(self, address: int, value: bytes) -> None:
            offset = address - self.start
            self.data[offset:offset + len(value)] = value

        def read(self, address: int, size: int) -> Result:
            offset = address - self.start
            if offset < 0 or size < 0 or offset + size > len(self.data):
                return Result("UNMAPPED", b"")
            return Result("OK", bytes(self.data[offset:offset + size]))

    def put_fstring(space: FixtureSpace, field: int, data_address: int, value: str) -> None:
        encoded = (value + "\0").encode("utf-16le")
        space.write(field, struct.pack("<Qii", data_address, len(encoded) // 2, len(encoded) // 2))
        space.write(data_address, encoded)

    start = 0x100000
    base = start + 0x100
    guid = guid_memory_bytes(TARGETS[0]["guid"])
    fixture = FixtureSpace(start, 0x3000)
    record = bytearray(MANAGER_RECORD_SIZE)
    struct.pack_into("<i", record, 0x20, 17)
    record[0x24:0x34] = guid
    struct.pack_into("<I", record, 0x34, 1)
    fixture.write(base, record)
    put_fstring(fixture, base, start + 0x1000, "/Documents/Paks/Normal-1.0.0.17-001/" + TARGETS[0]["pak"])
    put_fstring(fixture, base + 0x10, start + 0x1800, "SilverPalace/Content/ArtRes/")
    parsed = parse_manager_record(fixture, base, guid)
    if parsed["status"] != "PARSED":
        fail("SELF_TEST_MANAGER_RECORD_PARSE_FAILED")
    if parsed["pak_order"] != 17 or parsed["state_word_raw"] != 1:
        fail("SELF_TEST_MANAGER_RECORD_FIELDS_FAILED")
    basename, folder = target_path_match(parsed["path"]["value"], TARGETS[0])
    if not basename or not folder:
        fail("SELF_TEST_TARGET_PATH_MATCH_FAILED")
    wrong_guid = guid_memory_bytes(TARGETS[1]["guid"])
    if parse_manager_record(fixture, base, wrong_guid)["status"] != "GUID_MISMATCH":
        fail("SELF_TEST_GUID_GUARD_FAILED")
    empty = FixtureSpace(start, 0x100)
    empty.write(start + 8, struct.pack("<Qii", 0, 0, 0))
    if read_fstring(empty, start + 8)["status"] != "EMPTY":
        fail("SELF_TEST_EMPTY_FSTRING_FAILED")
    print("SELF_TEST_MANAGER_RECORD_PARSE=PASS")
    print("SELF_TEST_TARGET_PAK_PATH_MATCH=PASS")
    print("SELF_TEST_GUID_GUARD=PASS")
    print("SELF_TEST_EMPTY_FSTRING=PASS")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--core", type=Path, default=Path.home() / "sp.multikey_1.0.0.41_full.core")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        run_self_tests()
        return 0
    if args.report is None:
        parser.error("--report is required unless --self-test is used")
    core_path = args.core.expanduser().resolve()
    report_path = args.report.expanduser()
    if not core_path.is_file():
        fail(f"CORE_NOT_FOUND={core_path}")
    st = core_path.stat()
    if st.st_size != EXPECTED_CORE_BYTES:
        fail(f"CORE_SIZE_MISMATCH expected={EXPECTED_CORE_BYTES} actual={st.st_size}")
    if st.st_mtime_ns != EXPECTED_CORE_MTIME_NS:
        fail(f"CORE_MTIME_MISMATCH expected={EXPECTED_CORE_MTIME_NS} actual={st.st_mtime_ns}")
    if report_path.exists():
        fail(f"REFUSING_REPORT_OVERWRITE={report_path}")
    if not report_path.parent.is_dir():
        fail(f"REPORT_DIRECTORY_MISSING={report_path.parent}")
    source_dir = Path(__file__).resolve().parents[1] / "core_sdk_explorer"
    if not (source_dir / "core_reader.py").is_file():
        fail(f"CORE_READER_MISSING={source_dir / 'core_reader.py'}")
    sys.path.insert(0, str(source_dir))
    import core_reader

    with core_reader.CoreFile(core_path) as core:
        if core.file_size != EXPECTED_CORE_BYTES or core.initial_stat is None:
            fail("CORE_IDENTITY_CHECK_FAILED")
        if core.initial_stat.st_mtime_ns != EXPECTED_CORE_MTIME_NS:
            fail("CORE_MTIME_CHANGED_DURING_OPEN")
        main_images = [
            item for item in core.embedded_images
            if item.get("identity_status") == "PASS"
            and item.get("uuid", "").lower() == EXPECTED_MAIN_UUID
            and str(item.get("path", "")).endswith("/SilverPalaceClient")
            and item.get("currently_executing")
        ]
        if len(main_images) != 1:
            fail(f"EXPECTED_ONE_EXECUTING_SILVERPALACECLIENT_IMAGE_FOUND={len(main_images)}")
        main = main_images[0]
        if main.get("slide") != EXPECTED_SLIDE:
            fail(f"MAIN_IMAGE_SLIDE_MISMATCH expected=0x{EXPECTED_SLIDE:X} actual=0x{main.get('slide', 0):X}")
        results = [collect_target_results(core, target, main) for target in TARGETS]
        report_text = render_report(
            core_path,
            core.file_size,
            core.initial_stat.st_mtime_ns,
            main,
            results,
        )
        core.verify_unchanged()
    report_path.write_text(report_text, encoding="utf-8")
    print("PROBE_STATUS=COMPLETED_READ_ONLY")
    print(f"CORE={core_path}")
    print(f"REPORT={report_path}")
    print(f"REPORT_BYTES={report_path.stat().st_size}")
    print("CORE_MODIFIED=NO")
    print("NEW_CORE_CAPTURE=NO")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"PROBE_ERROR={type(exc).__name__}:{exc}", file=sys.stderr)
        raise
