#!/usr/bin/env python3
import argparse
import collections
import hashlib
import json
import mmap
import os
import struct
from pathlib import Path

import core_address_space_probe as core_reader

EXPECTED_CORE_BYTES = 11_733_532_672
EXPECTED_CP54_REPORT_BYTES = 1_771_171
EXPECTED_CP54_REPORT_SHA256 = "df7c2f1ec8ffff2dd69192a89d05239936913a3b69e02b9e650e5b846a990875"
EXPECTED_CP54_REPORT_GIT_BLOB = "17286f0d8a243b62e4e3c48230851b737d6b71f8"
EXPECTED_CP54_TAG = "20261221_181508_47519"
EXPECTED_MAP_ROWS = 1_690
CORE = Path.home() / "sp.multikey.core"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def git_blob_sha(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def as_int(value, label):
    if isinstance(value, bool):
        raise RuntimeError(f"{label} is boolean, not integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        value = value.strip()
        if value.lower().startswith("0x"):
            return int(value, 16)
        return int(value, 10)
    raise RuntimeError(f"{label} has unsupported value {value!r}")


def align_up(value, alignment):
    require(isinstance(value, int) and value >= 0, "Alignment input must be non-negative integer")
    require(isinstance(alignment, int) and alignment > 0, "Alignment must be positive")
    return ((value + alignment - 1) // alignment) * alignment


def split_qword(raw):
    require(isinstance(raw, bytes) and len(raw) == 8, "Qword read must be exactly 8 bytes")
    return struct.unpack("<II", raw)


def load_cp54_map_rows(report_path):
    require(report_path.is_file(), f"CP54 report missing: {report_path}")
    size = report_path.stat().st_size
    require(size == EXPECTED_CP54_REPORT_BYTES, f"CP54 report size mismatch: {size}")
    digest = sha256_file(report_path)
    require(digest == EXPECTED_CP54_REPORT_SHA256, f"CP54 report SHA-256 mismatch: {digest}")
    data = report_path.read_bytes()
    blob = git_blob_sha(data)
    require(blob == EXPECTED_CP54_REPORT_GIT_BLOB, f"CP54 report Git blob mismatch: {blob}")
    text = data.decode("utf-8", "strict")
    require(f"CP54_TAG={EXPECTED_CP54_TAG}" in text, "CP54 report tag mismatch")
    require("CP54_CONSISTENCY_STATUS=PASS" in text, "CP54 report was not a clean consistency pass")
    marker = "PER_PARENT_ROWS_JSONL\n"
    require(text.count(marker) == 1, "CP54 JSONL parent section marker missing or duplicated")
    jsonl = text.split(marker, 1)[1]
    rows = []
    for line in jsonl.splitlines():
        if line.startswith("{"):
            row = json.loads(line)
            if row.get("field_class") == "MapProperty":
                rows.append(row)
        elif rows and line.startswith("CP54_"):
            break
    require(len(rows) == EXPECTED_MAP_ROWS, f"CP54 MapProperty row count mismatch: {len(rows)}")
    addresses = [row.get("parent_address") for row in rows]
    require(all(isinstance(value, str) and value.startswith("0x") for value in addresses), "Invalid parent address in CP54 report")
    require(len(set(addresses)) == EXPECTED_MAP_ROWS, "Duplicate MapProperty source address")
    return rows, {
        "bytes": size,
        "sha256": digest,
        "git_blob": blob,
    }


def validate_report_row(row):
    require(row.get("field_class") == "MapProperty", "Non-MapProperty row passed to validator")
    children = row.get("children_by_relation_slot") or {}
    key = children.get("+0x70")
    value = children.get("+0x78")
    require(isinstance(key, dict) and isinstance(value, dict), f"Map child relation missing at {row.get('parent_address')}")
    key_size = as_int(key.get("element_size_candidate"), "Key ElementSize")
    value_size = as_int(value.get("element_size_candidate"), "Value ElementSize")
    payload = row.get("payload_raw_qwords_split_u32") or {}
    map_payload = payload.get("+0x80")
    set_payload = payload.get("+0x88")
    require(isinstance(map_payload, dict) and isinstance(set_payload, dict), "Map layout candidate qwords missing")
    return {
        "parent_address": row["parent_address"],
        "field_name": row.get("field_name"),
        "key_class": key.get("field_class"),
        "value_class": value.get("field_class"),
        "key_element_size": key_size,
        "value_element_size": value_size,
        "value_offset": as_int(map_payload.get("low_u32"), "MapLayout ValueOffset candidate"),
        "hash_next_id_offset": as_int(map_payload.get("high_u32"), "HashNextIdOffset candidate"),
        "hash_index_offset": as_int(set_payload.get("low_u32"), "HashIndexOffset candidate"),
        "set_layout_size": as_int(set_payload.get("high_u32"), "SetLayout Size candidate"),
    }


def audit(report_path, output_path):
    rows, report_identity = load_cp54_map_rows(report_path)
    expected_rows = [validate_report_row(row) for row in rows]
    require(CORE.is_file(), f"Existing core missing: {CORE}")
    core_size = CORE.stat().st_size
    require(core_size == EXPECTED_CORE_BYTES, f"Existing core size mismatch: {core_size}")

    fd = os.open(CORE, os.O_RDONLY)
    try:
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed = core_reader.parse_core_segments(data, core_size)
            space = core_reader.CoreAddressSpace(data, parsed["segments"], core_size)
            alignment_counts = collections.Counter()
            formula_counts = collections.Counter()
            status_counts = collections.Counter()
            padding_counts = collections.Counter()
            records = []
            failures = []
            bytes_requested = 0

            for expected in expected_rows:
                parent = int(expected["parent_address"], 16)
                slot_address = parent + 0x90
                mapping_status, _ = space.classify(slot_address)
                status_counts[mapping_status] += 1
                if mapping_status != "FILE_BACKED":
                    failures.append({
                        "parent_address": expected["parent_address"],
                        "slot_address": f"0x{slot_address:X}",
                        "failure": "SOURCE_QWORD_NOT_FILE_BACKED",
                        "mapping_status": mapping_status,
                    })
                    continue

                read = space.read(slot_address, 8)
                bytes_requested += 8
                if read.status != "OK" or len(read.data) != 8:
                    failures.append({
                        "parent_address": expected["parent_address"],
                        "slot_address": f"0x{slot_address:X}",
                        "failure": "SOURCE_QWORD_READ_FAILED",
                        "read_status": read.status,
                        "bytes_returned": len(read.data),
                        "detail": read.detail,
                    })
                    continue

                alignment, sparse_array_size = split_qword(read.data)
                hash_next = expected["hash_next_id_offset"]
                hash_index = expected["hash_index_offset"]
                set_size = expected["set_layout_size"]
                value_offset = expected["value_offset"]
                value_end = value_offset + expected["value_element_size"]
                expected_hash_next = align_up(value_end, alignment) if alignment else None
                expected_set_size = align_up(hash_next + 8, alignment) if alignment else None

                checks = {
                    "alignment_power_of_two_at_least_4": alignment >= 4 and alignment & (alignment - 1) == 0,
                    "hash_next_id_offset_formula": expected_hash_next == hash_next,
                    "hash_index_offset_formula": hash_index == hash_next + 4,
                    "set_layout_size_formula": expected_set_size == set_size,
                    "sparse_array_size_duplicates_set_size": sparse_array_size == set_size,
                }
                failed = [name for name, passed in checks.items() if not passed]
                for name, passed in checks.items():
                    formula_counts[name] += int(passed)
                alignment_counts[alignment] += 1
                padding_counts[hash_next - value_end] += 1

                record = {
                    **expected,
                    "source_slot_address": f"0x{slot_address:X}",
                    "raw_qword": f"0x{int.from_bytes(read.data, 'little'):016X}",
                    "alignment": alignment,
                    "sparse_array_size": sparse_array_size,
                    "expected_hash_next_id_offset": expected_hash_next,
                    "expected_set_layout_size": expected_set_size,
                    "hash_next_padding_bytes": hash_next - value_end,
                    "checks": checks,
                    "status": "PASS" if not failed else "FAIL",
                    "failed_checks": failed,
                }
                records.append(record)
                if failed:
                    failures.append(record)

            require(space.read_requests == EXPECTED_MAP_ROWS, f"Unexpected core read request count: {space.read_requests}")
            require(space.read_successes + space.read_failures == EXPECTED_MAP_ROWS, "Core read statistics do not cover all targeted qwords")
            require(bytes_requested == EXPECTED_MAP_ROWS * 8, f"Unexpected number of bytes requested: {bytes_requested}")
            require(len(records) + len([x for x in failures if x.get("failure") in {"SOURCE_QWORD_NOT_FILE_BACKED", "SOURCE_QWORD_READ_FAILED"}]) == EXPECTED_MAP_ROWS, "Not all MapProperty rows produced a record or read failure")

            all_checks_pass = (
                len(records) == EXPECTED_MAP_ROWS
                and not failures
                and all(formula_counts[name] == EXPECTED_MAP_ROWS for name in (
                    "alignment_power_of_two_at_least_4",
                    "hash_next_id_offset_formula",
                    "hash_index_offset_formula",
                    "set_layout_size_formula",
                    "sparse_array_size_duplicates_set_size",
                ))
            )

            lines = [
                "SILVER PALACE MAP LAYOUT SPARSE ARRAY TAIL VALIDATION — CP55",
                f"CP55_TAG={args.tag}",
                "ROADMAP_ITEM=2_FField_FProperty",
                "MODE=FINITE_KNOWN_SOURCE_READ_ONLY_CORE_QWORD",
                f"CP54_REPORT_BYTES={report_identity['bytes']}",
                f"CP54_REPORT_SHA256={report_identity['sha256']}",
                f"CP54_REPORT_GIT_BLOB={report_identity['git_blob']}",
                f"CP54_MAP_PARENT_ROWS={EXPECTED_MAP_ROWS}",
                f"CORE_PATH={CORE}",
                f"CORE_BYTES={core_size}",
                f"CORE_MACH_MAGIC=0x{parsed['header']['magic']:X}",
                f"CORE_CPU_TYPE=0x{parsed['header']['cpu']:X}",
                f"CORE_FILE_TYPE={parsed['header']['filetype']}",
                f"CORE_SEGMENT_COUNT={len(parsed['segments'])}",
                f"CORE_READS={space.read_requests}",
                f"CORE_READ_SUCCESSES={space.read_successes}",
                f"CORE_READ_FAILURES={space.read_failures}",
                f"CORE_READ_BYTES={space.bytes_returned}",
                f"CORE_QWORD_BYTES_REQUESTED={bytes_requested}",
                f"SOURCE_MAPPING_STATUS_COUNTS={dict(status_counts)!r}",
                f"MAP_SPARSE_ARRAY_ALIGNMENT_COUNTS={dict(sorted(alignment_counts.items()))!r}",
                f"MAP_HASH_NEXT_PADDING_COUNTS={dict(sorted(padding_counts.items()))!r}",
                f"CP55_FORMULA_PASS_COUNTS={dict(formula_counts)!r}",
                f"CP55_VALIDATED_ROWS={len(records)}",
                f"CP55_FAILURE_ROWS={len(failures)}",
                "PER_PARENT_ROWS_JSONL",
            ]
            for record in records:
                lines.append(json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
            if failures:
                lines.extend(["", "FAILURE_ROWS_JSONL"])
                for failure in failures:
                    lines.append(json.dumps(failure, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
            lines.extend([
                "",
                f"CP55_CONSISTENCY_STATUS={'PASS' if all_checks_pass else 'FAIL'}",
                f"CP55_STATUS={'MAP_SPARSE_LAYOUT_TAIL_VALIDATED' if all_checks_pass else 'MAP_SPARSE_LAYOUT_TAIL_MISMATCH'}",
                "CORE_ACCESS=READ_ONLY_MMAP",
                "CORE_MODIFIED=NO",
                "NEW_CORE_CAPTURE=NO",
                "LIVE_PROCESS_ACCESS=NO",
                "IDA_ACCESS=NO",
                "GAME_MEMORY_WRITES=NO",
                "FPropertyLayoutValidated=NO",
                "UFUNCTION_STAGE=NOT_STARTED",
            ])
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            print(f"CP55_STATUS={'MAP_SPARSE_LAYOUT_TAIL_VALIDATED' if all_checks_pass else 'MAP_SPARSE_LAYOUT_TAIL_MISMATCH'}")
            print(f"CP55_CONSISTENCY_STATUS={'PASS' if all_checks_pass else 'FAIL'}")
            print(f"MAP_PARENT_ROWS={len(records)}")
            print(f"CORE_READS={space.read_requests}")
            print(f"CORE_READ_SUCCESSES={space.read_successes}")
            print(f"CORE_READ_FAILURES={space.read_failures}")
            print(f"CORE_READ_BYTES={space.bytes_returned}")
            print(f"CP55_FAILURE_ROWS={len(failures)}")
            print(f"REPORT_PATH={output_path}")
            print(f"REPORT_BYTES={output_path.stat().st_size}")
            print(f"REPORT_SHA256={sha256_file(output_path)}")
            return 0 if all_checks_pass else 1
    finally:
        os.close(fd)


def run_self_tests():
    checks = [
        align_up(5, 4) == 8,
        align_up(12, 8) == 16,
        align_up(16, 16) == 16,
        align_up(17, 16) == 32,
        split_qword(struct.pack("<Q", 0x0000001000000008)) == (8, 16),
        as_int("0x10", "test") == 16,
        as_int(24, "test") == 24,
        git_blob_sha(b"hello") == "b6fc4c620b67d95f953a5c1c1230aaab5db5a1b0",
        align_up(192 + 8, 16) == 208,
        align_up(1 + 1, 4) == 4,
    ]
    require(all(checks), f"Self-test failures: {[i for i, ok in enumerate(checks, 1) if not ok]}")
    return len(checks)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("self-test")
    ap = sub.add_parser("audit")
    ap.add_argument("--cp54-report", required=True)
    ap.add_argument("--report", required=True)
    ap.add_argument("--tag", required=True)
    args = parser.parse_args()
    if args.command == "self-test":
        count = run_self_tests()
        print(f"CP55_SELF_TEST_CASES={count}")
        print("CP55_SELF_TEST=PASS")
        return 0
    return audit(Path(args.cp54_report).expanduser(), Path(args.report).expanduser())


if __name__ == "__main__":
    import argparse
    raise SystemExit(main())
