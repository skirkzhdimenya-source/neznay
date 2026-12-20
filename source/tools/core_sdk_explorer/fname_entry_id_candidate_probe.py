#!/usr/bin/env python3
import mmap
import os
import struct
import subprocess
import sys
import traceback
from pathlib import Path

import core_address_space_probe as core_reader

CORE = Path.home() / "sp.multikey.core"
OUTPUT = Path("/tmp/SilverPalace_FNameEntryId_Candidate_Probe.txt")
NAME_REGISTRY = 0x10D6BDE00
ALLOCATOR = NAME_REGISTRY + 0xC0
BLOCKS_OFFSET = 0x10
OBJECTS = (
    ("MapType1", 0x7849BA590, 373074),
    ("MapType2", 0x786B23850, 373074),
    ("MapType3", 0x7692CD190, 373074),
    ("UnconfiguredMapType0", 0x788B10B50, 1711570),
)
OFFSET_BITS_CANDIDATES = tuple(range(12, 21))
OFFSET_MULTIPLIERS = (1, 2)
MAX_ENTRY_LENGTH = 0x3FF
MAX_CURRENT_BLOCK = 4096
MAX_CURRENT_CURSOR = 16 * 1024 * 1024
REPORT = [
    "SILVER PALACE FNAMEENTRYID CANDIDATE PROBE",
    "==========================================",
    "Purpose: compare candidate block/offset encodings against known UObject FName words.",
    "No assumed block/offset split or offset unit; no FName.Number interpretation.",
    "Mode: existing core, read-only mmap; no process attach or game access.",
]


def fail(message):
    raise RuntimeError(message)


def classify_pointer(space, pointer):
    if pointer == 0:
        return "NULL"
    status, _ = space.classify(pointer)
    return status


def decode_candidate(space, block_pointer, offset_bytes):
    entry_va = block_pointer + offset_bytes
    header_read = space.read(entry_va, 2)
    if header_read.status != "OK" or len(header_read.data) != 2:
        return {
            "status": "HEADER_" + header_read.status,
            "entry_va": entry_va,
            "detail": f"bytes={len(header_read.data)}/2 failureVA=0x{header_read.failure_address:X}",
        }
    header = struct.unpack("<H", header_read.data)[0]
    wide = bool(header & 1)
    length = header >> 6
    if length == 0:
        return {
            "status": "ZERO_LENGTH",
            "entry_va": entry_va,
            "header": header,
            "wide": wide,
            "length": length,
        }
    if length > MAX_ENTRY_LENGTH:
        return {
            "status": "LENGTH_GUARD",
            "entry_va": entry_va,
            "header": header,
            "wide": wide,
            "length": length,
        }
    payload_size = length * (2 if wide else 1)
    payload_va = entry_va + 2
    payload_read = space.read(payload_va, payload_size)
    if payload_read.status != "OK" or len(payload_read.data) != payload_size:
        return {
            "status": "PAYLOAD_" + payload_read.status,
            "entry_va": entry_va,
            "header": header,
            "wide": wide,
            "length": length,
            "detail": f"bytes={len(payload_read.data)}/{payload_size} failureVA=0x{payload_read.failure_address:X}",
        }
    try:
        text_value = payload_read.data.decode("utf-16le" if wide else "utf-8", errors="strict")
        decode_status = "OK"
    except UnicodeDecodeError:
        text_value = payload_read.data.hex(" ")
        decode_status = "DECODE_ERROR"
    printable = all(ch.isprintable() or ch in "\t\r\n" for ch in text_value)
    next_offset = (offset_bytes + 2 + payload_size + 1) & ~1
    return {
        "status": "OK",
        "entry_va": entry_va,
        "header": header,
        "wide": wide,
        "length": length,
        "payload_size": payload_size,
        "decode": decode_status,
        "printable": printable,
        "text": text_value,
        "next_offset": next_offset,
        "raw": header_read.data + payload_read.data,
    }


def run():
    if not CORE.is_file():
        fail(f"Existing core not found: {CORE}")
    file_size = CORE.stat().st_size
    REPORT.extend([f"Core={CORE}", f"CoreBytes={file_size}", f"NameRegistryVA=0x{NAME_REGISTRY:X}"])
    fd = os.open(CORE, os.O_RDONLY)
    try:
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed = core_reader.parse_core_segments(data, file_size)
            space = core_reader.CoreAddressSpace(data, parsed["segments"], file_size)
            header = parsed["header"]
            REPORT.extend([
                f"MachMagic=0x{header['magic']:X}",
                f"CPUType=0x{header['cpu']:X}",
                f"FileType={header['filetype']} (MH_CORE)",
            ])

            allocator = space.read(ALLOCATOR, 0x20)
            if allocator.status != "OK" or len(allocator.data) != 0x20:
                fail(f"allocator read failed: {allocator.status} bytes={len(allocator.data)}/32")
            current_block = struct.unpack_from("<I", allocator.data, 8)[0]
            current_cursor = struct.unpack_from("<I", allocator.data, 12)[0]
            if current_block >= MAX_CURRENT_BLOCK:
                fail(f"current block exceeds safety cap {MAX_CURRENT_BLOCK}: {current_block}")
            if current_cursor > MAX_CURRENT_CURSOR:
                fail(f"current cursor exceeds safety cap {MAX_CURRENT_CURSOR}: 0x{current_cursor:X}")
            REPORT.extend([
                f"CurrentBlock={current_block}",
                f"CurrentByteCursor=0x{current_cursor:X}",
                f"BlocksTableVA=0x{ALLOCATOR + BLOCKS_OFFSET:X}",
            ])

            unique_indices = {}
            control_read_count = 0
            for label, object_va, expected_index in OBJECTS:
                obj = space.read(object_va, 0x30)
                if obj.status != "OK" or len(obj.data) != 0x30:
                    REPORT.append(
                        f"CONTROL_OBJECT label={label} VA=0x{object_va:X} read={obj.status} bytes={len(obj.data)}/48"
                    )
                    continue
                control_read_count += 1
                words = struct.unpack_from("<4I", obj.data, 0x18)
                actual_index, raw_word1, raw_word2, raw_word3 = words
                REPORT.append(
                    f"CONTROL_OBJECT label={label} VA=0x{object_va:X} "
                    f"FNameWord0=0x{actual_index:08X} ({actual_index}) "
                    f"FNameWord1Raw=0x{raw_word1:08X} "
                    f"FollowingWordsRaw=0x{raw_word2:08X},0x{raw_word3:08X} "
                    f"HistoricalIndex={expected_index} match={int(actual_index == expected_index)}"
                )
                unique_indices.setdefault(actual_index, []).append(label)

            REPORT.append(f"ControlObjectsRead={control_read_count}/{len(OBJECTS)}")
            REPORT.append(f"UniqueFNameWord0Values={len(unique_indices)}")

            result_counts = {
                "tested": 0,
                "block_out_of_range": 0,
                "slot_unreadable": 0,
                "null_block": 0,
                "block_not_file_backed": 0,
                "entry_header_failures": 0,
                "entry_payload_failures": 0,
                "zero_length": 0,
                "decode_errors": 0,
                "printable_decodes": 0,
            }

            for name_index, labels in unique_indices.items():
                REPORT.append("")
                REPORT.append(
                    f"FNAME_INDEX_CANDIDATE value=0x{name_index:08X} decimal={name_index} source_objects={','.join(labels)}"
                )
                for offset_bits in OFFSET_BITS_CANDIDATES:
                    block_index = name_index >> offset_bits
                    offset_mask = (1 << offset_bits) - 1
                    raw_offset = name_index & offset_mask
                    if block_index > current_block:
                        result_counts["block_out_of_range"] += len(OFFSET_MULTIPLIERS)
                        for multiplier in OFFSET_MULTIPLIERS:
                            REPORT.append(
                                f"CANDIDATE offset_bits={offset_bits} block={block_index} "
                                f"offset_raw=0x{raw_offset:X} multiplier={multiplier} status=BLOCK_GT_CURRENT"
                            )
                        continue

                    slot_va = ALLOCATOR + BLOCKS_OFFSET + block_index * 8
                    slot = space.read(slot_va, 8)
                    if slot.status != "OK" or len(slot.data) != 8:
                        result_counts["slot_unreadable"] += len(OFFSET_MULTIPLIERS)
                        REPORT.append(
                            f"CANDIDATE offset_bits={offset_bits} block={block_index} "
                            f"slot_read={slot.status} bytes={len(slot.data)}/8"
                        )
                        continue
                    block_pointer = struct.unpack("<Q", slot.data)[0]
                    block_target = classify_pointer(space, block_pointer)
                    if block_target != "FILE_BACKED":
                        result_counts["null_block" if block_target == "NULL" else "block_not_file_backed"] += len(OFFSET_MULTIPLIERS)
                        REPORT.append(
                            f"CANDIDATE offset_bits={offset_bits} block={block_index} "
                            f"block_pointer=0x{block_pointer:016X} target={block_target}"
                        )
                        continue

                    for multiplier in OFFSET_MULTIPLIERS:
                        result_counts["tested"] += 1
                        offset_bytes = raw_offset * multiplier
                        candidate = decode_candidate(space, block_pointer, offset_bytes)
                        if candidate["status"].startswith("HEADER_"):
                            result_counts["entry_header_failures"] += 1
                        elif candidate["status"].startswith("PAYLOAD_"):
                            result_counts["entry_payload_failures"] += 1
                        elif candidate["status"] == "ZERO_LENGTH":
                            result_counts["zero_length"] += 1
                        elif candidate["status"] == "OK":
                            if candidate["decode"] != "OK":
                                result_counts["decode_errors"] += 1
                            if candidate["decode"] == "OK" and candidate["printable"]:
                                result_counts["printable_decodes"] += 1

                        fields = [
                            f"offset_bits={offset_bits}",
                            f"block={block_index}",
                            f"offset_raw=0x{raw_offset:X}",
                            f"multiplier={multiplier}",
                            f"offset_bytes=0x{offset_bytes:X}",
                            f"block_pointer=0x{block_pointer:X}",
                            f"entryVA=0x{candidate['entry_va']:X}",
                            f"status={candidate['status']}",
                        ]
                        if candidate["status"] == "OK":
                            fields.extend([
                                f"header=0x{candidate['header']:04X}",
                                f"length={candidate['length']}",
                                f"wide={int(candidate['wide'])}",
                                f"decode={candidate['decode']}",
                                f"printable={int(candidate['printable'])}",
                                f"next_block_offset=0x{candidate['next_offset']:X}",
                                f"text={candidate['text']!r}",
                                f"raw={candidate['raw'].hex(' ')}",
                            ])
                        elif "detail" in candidate:
                            fields.append(candidate["detail"])
                        elif "header" in candidate:
                            fields.extend([
                                f"header=0x{candidate['header']:04X}",
                                f"length={candidate['length']}",
                                f"wide={int(candidate['wide'])}",
                            ])
                        REPORT.append("CANDIDATE " + " ".join(fields))

            REPORT.extend([
                "",
                "CANDIDATE_RESULT_COUNTS",
                " ".join(f"{key}={value}" for key, value in result_counts.items()),
                "",
                "INTERPRETATION GUARDRAILS",
                "- FNameWord0 is tested as a candidate entry ID only because the archived control report labels it FNameIndex; raw object words are preserved above.",
                "- The second 32-bit FName word is shown as raw data only; it is not assumed to be Number, DisplayIndex, or any other field.",
                "- offset_bits candidates enumerate possible high-bit block / low-bit offset splits; multiplier tests byte offsets versus 2-byte-unit offsets.",
                "- A decoded printable string is evidence for one candidate formula, not by itself proof of the complete FNameEntryId or FName layout.",
                "- The probe does not scan blocks, export names, derive EName mappings, change IDA, or modify the core.",
                "",
                "READ STATISTICS",
                f"ReadRequests={space.read_requests}",
                f"ReadSuccesses={space.read_successes}",
                f"ReadFailures={space.read_failures}",
                f"BytesReturned={space.bytes_returned}",
                f"ControlObjectsRead={control_read_count}/{len(OBJECTS)}",
                "CoreAccess=read-only",
                "CoreModified=NO",
                "NewCoreCapture=NO",
                "ProcessAttached=NO",
                "GameMemoryWritten=NO",
                "IDAChanged=NO",
                "FNamePoolLayoutValidated=NO",
                "FNameDecodingPerformed=NO",
                "PROBE_STATUS=COMPLETE",
                "FNAME_ENTRY_ID_STATUS=UNRESOLVED",
            ])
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
            "PROBE_STATUS=FAILED",
            "FNAME_ENTRY_ID_STATUS=UNRESOLVED",
            f"REASON={type(exc).__name__}: {exc}",
            "TRACEBACK:",
            traceback.format_exc().rstrip(),
            "CoreModified=NO",
            "NewCoreCapture=NO",
            "ProcessAttached=NO",
            "GameMemoryWritten=NO",
            "IDAChanged=NO",
            "FNamePoolLayoutValidated=NO",
            "FNameDecodingPerformed=NO",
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
