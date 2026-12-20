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
OUTPUT = Path("/tmp/SilverPalace_FNamePool_Active_Block_Validation_Probe.txt")
NAME_REGISTRY = 0x10D6BDE00
ALLOCATOR = NAME_REGISTRY + 0xC0
CURRENT_BLOCK_OFFSET = 0x08
CURRENT_CURSOR_OFFSET = 0x0C
BLOCKS_OFFSET = 0x10
LOOKAHEAD_SLOTS = 8
BLOCK_PREFIX_BYTES = 512
MAX_ACTIVE_CURSOR = 16 * 1024 * 1024
MAX_BLOCKS = 4096
MAX_ENTRY_LENGTH = 0x3FF
MAX_RECORDED_WIDE = 24
MAX_RECORDED_TAIL = 16
REPORT = [
    "SILVER PALACE FNAMEPOOL ACTIVE BLOCK VALIDATION PROBE",
    "======================================================",
    "Purpose: CP2 bounded validation of active-block cursor and narrow/wide entry decoding.",
    "No bulk name export, no assumed block capacity/size, no FName index decoding.",
    "Mode: existing core, read-only mmap; no process attach or game access.",
]


def fail(message):
    raise RuntimeError(message)


def classify_pointer(space, pointer):
    if pointer == 0:
        return "NULL"
    status, _ = space.classify(pointer)
    return status


def decode_payload(payload, wide):
    try:
        value = payload.decode("utf-16le" if wide else "utf-8", errors="strict")
        return "OK", value
    except UnicodeDecodeError:
        return "DECODE_ERROR", payload.hex(" ")


def walk_entries(data, base_va, label, record_examples):
    pos = 0
    entry_count = 0
    narrow_count = 0
    wide_count = 0
    decode_errors = 0
    zero_length_headers = 0
    wide_examples = []
    tail_entries = []
    first_entries = []
    stop_reason = "REACHED_SAMPLE_END"
    stop_header = None

    while pos < len(data):
        remaining = len(data) - pos
        if remaining < 2:
            stop_reason = "INSUFFICIENT_HEADER_BYTES"
            break
        header = struct.unpack_from("<H", data, pos)[0]
        wide = bool(header & 1)
        length = header >> 6
        if length == 0:
            zero_length_headers += 1
            stop_reason = "ZERO_LENGTH_HEADER"
            stop_header = header
            break
        if length > MAX_ENTRY_LENGTH:
            stop_reason = "LENGTH_GUARD"
            stop_header = header
            break
        width = 2 if wide else 1
        payload_start = pos + 2
        payload_end = payload_start + length * width
        if payload_end > len(data):
            stop_reason = "SAMPLE_TRUNCATED"
            stop_header = header
            break
        payload = data[payload_start:payload_end]
        decode_status, value = decode_payload(payload, wide)
        if decode_status != "OK":
            decode_errors += 1
        entry = {
            "index": entry_count,
            "offset": pos,
            "header": header,
            "length": length,
            "wide": wide,
            "decode": decode_status,
            "text": value,
            "payload_end": payload_end,
        }
        if wide:
            wide_count += 1
            if len(wide_examples) < MAX_RECORDED_WIDE:
                wide_examples.append(entry)
        else:
            narrow_count += 1
        if len(first_entries) < 8:
            first_entries.append(entry)
        tail_entries.append(entry)
        if len(tail_entries) > MAX_RECORDED_TAIL:
            tail_entries.pop(0)
        entry_count += 1
        next_pos = (payload_end + 1) & ~1
        if next_pos <= pos:
            stop_reason = "NON_ADVANCING_OFFSET"
            stop_header = header
            break
        pos = next_pos

    if pos == len(data):
        stop_reason = "EXACT_END_BOUNDARY"
    result = {
        "entries": entry_count,
        "narrow": narrow_count,
        "wide": wide_count,
        "decode_errors": decode_errors,
        "zero_length": zero_length_headers,
        "next_offset": pos,
        "stop_reason": stop_reason,
        "stop_header": stop_header,
        "first": first_entries,
        "tail": tail_entries,
        "wide_examples": wide_examples,
    }
    if record_examples:
        REPORT.append(f"ENTRY_WALK label={label} base=0x{base_va:X} bytes={len(data)}")
        REPORT.append(
            f"ENTRY_WALK_SUMMARY entries={entry_count} narrow={narrow_count} wide={wide_count} decode_errors={decode_errors} next_offset=0x{pos:X} stop={stop_reason}"
        )
        if stop_header is not None:
            REPORT.append(f"ENTRY_WALK_STOP_HEADER=0x{stop_header:04X}")
        REPORT.append("FIRST_ENTRIES")
        for entry in first_entries:
            REPORT.append(format_entry(entry))
        if wide_examples:
            REPORT.append("WIDE_ENTRIES")
            for entry in wide_examples:
                REPORT.append(format_entry(entry))
        REPORT.append("LAST_ENTRIES")
        for entry in tail_entries:
            REPORT.append(format_entry(entry))
    return result


def format_entry(entry):
    return (
        f"  ENTRY index={entry['index']} offset=0x{entry['offset']:X} "
        f"header=0x{entry['header']:04X} length={entry['length']} "
        f"wide={int(entry['wide'])} decode={entry['decode']} "
        f"text={entry['text']!r} payload_end=0x{entry['payload_end']:X}"
    )


def run():
    if not CORE.is_file():
        fail(f"Existing core not found: {CORE}")
    file_size = CORE.stat().st_size
    REPORT.extend([f"Core={CORE}", f"CoreBytes={file_size}"])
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

            allocator_read = space.read(ALLOCATOR, 0x20)
            if allocator_read.status != "OK" or len(allocator_read.data) != 0x20:
                fail(
                    f"allocator header read failed: {allocator_read.status} "
                    f"bytes={len(allocator_read.data)}/32 failureVA=0x{allocator_read.failure_address:X}"
                )
            current_block = struct.unpack_from("<I", allocator_read.data, CURRENT_BLOCK_OFFSET)[0]
            current_cursor = struct.unpack_from("<I", allocator_read.data, CURRENT_CURSOR_OFFSET)[0]
            REPORT.extend([
                f"CurrentBlockCandidate={current_block}",
                f"CurrentByteCursorCandidate=0x{current_cursor:X} ({current_cursor})",
                f"BlocksPointerTableVA=0x{ALLOCATOR + BLOCKS_OFFSET:X}",
            ])
            if current_block >= MAX_BLOCKS:
                fail(f"current block exceeds safety cap {MAX_BLOCKS}: {current_block}")
            if current_cursor == 0 or current_cursor > MAX_ACTIVE_CURSOR:
                fail(f"cursor outside accepted safety range: 0x{current_cursor:X}")

            lookahead_counts = {"NULL": 0, "FILE_BACKED": 0, "UNMAPPED": 0, "NOT_FILE_BACKED": 0, "AMBIGUOUS": 0, "OTHER": 0}
            REPORT.append(f"POINTER_TABLE_LOOKAHEAD range={current_block + 1}..{current_block + LOOKAHEAD_SLOTS}")
            for index in range(current_block + 1, current_block + LOOKAHEAD_SLOTS + 1):
                slot_va = ALLOCATOR + BLOCKS_OFFSET + index * 8
                slot = space.read(slot_va, 8)
                if slot.status != "OK" or len(slot.data) != 8:
                    lookahead_counts["OTHER"] += 1
                    REPORT.append(
                        f"LOOKAHEAD_SLOT index={index} slotVA=0x{slot_va:X} read={slot.status} bytes={len(slot.data)}/8 failureVA=0x{slot.failure_address:X}"
                    )
                    continue
                pointer = struct.unpack("<Q", slot.data)[0]
                target = classify_pointer(space, pointer)
                lookahead_counts[target if target in lookahead_counts else "OTHER"] += 1
                REPORT.append(
                    f"LOOKAHEAD_SLOT index={index} slotVA=0x{slot_va:X} pointer=0x{pointer:016X} target={target}"
                )
            REPORT.append("LOOKAHEAD_COUNTS " + " ".join(f"{key}={value}" for key, value in lookahead_counts.items()))

            active_slot_va = ALLOCATOR + BLOCKS_OFFSET + current_block * 8
            active_slot_read = space.read(active_slot_va, 8)
            if active_slot_read.status != "OK" or len(active_slot_read.data) != 8:
                fail(f"active slot read failed: {active_slot_read.status}")
            active_pointer = struct.unpack("<Q", active_slot_read.data)[0]
            active_target = classify_pointer(space, active_pointer)
            REPORT.extend([
                f"ActiveSlotIndex={current_block}",
                f"ActiveSlotVA=0x{active_slot_va:X}",
                f"ActiveBlockPointer=0x{active_pointer:016X}",
                f"ActiveBlockTarget={active_target}",
            ])
            if active_target != "FILE_BACKED":
                fail(f"active block pointer is not file-backed: {active_target}")

            active_read = space.read(active_pointer, current_cursor)
            REPORT.extend([
                f"ACTIVE_STREAM_READ_STATUS={active_read.status}",
                f"ActiveStreamRequestedBytes={current_cursor}",
                f"ActiveStreamReturnedBytes={len(active_read.data)}",
            ])
            if active_read.status == "OK" and len(active_read.data) == current_cursor:
                parsed_stream = walk_entries(active_read.data, active_pointer, "ACTIVE_BLOCK_0_TO_CURSOR", True)
                REPORT.extend([
                    f"ACTIVE_CURSOR_BOUNDARY_STATUS={'EXACT' if parsed_stream['next_offset'] == current_cursor and parsed_stream['stop_reason'] == 'EXACT_END_BOUNDARY' else 'NOT_EXACT'}",
                    f"ACTIVE_CURSOR_NEXT_OFFSET=0x{parsed_stream['next_offset']:X}",
                    f"ACTIVE_CURSOR_EXPECTED=0x{current_cursor:X}",
                    f"ACTIVE_CURSOR_ENTRY_COUNT={parsed_stream['entries']}",
                    f"ACTIVE_CURSOR_NARROW_COUNT={parsed_stream['narrow']}",
                    f"ACTIVE_CURSOR_WIDE_COUNT={parsed_stream['wide']}",
                    f"ACTIVE_CURSOR_DECODE_ERRORS={parsed_stream['decode_errors']}",
                ])
            else:
                REPORT.append("ACTIVE_CURSOR_BOUNDARY_STATUS=UNTESTABLE_STREAM_READ_FAILED")

            cursor_address = active_pointer + current_cursor
            cursor_after = space.read(cursor_address, 64)
            REPORT.extend([
                f"CursorAddress=0x{cursor_address:X}",
                f"CursorAfterReadStatus={cursor_after.status}",
                f"CursorAfterReadBytes={len(cursor_after.data)}/64",
                f"CursorAfterHex={cursor_after.data.hex(' ')}",
            ])

            block_scan_counts = {
                "blocks_requested": current_block + 1,
                "blocks_read": 0,
                "blocks_unreadable": 0,
                "parsed_entries": 0,
                "wide_entries": 0,
                "decode_errors": 0,
                "sample_truncated": 0,
                "other_stops": 0,
            }
            wide_examples = []
            REPORT.append(f"BLOCK_PREFIX_SCAN bytes_per_block={BLOCK_PREFIX_BYTES} blocks=0..{current_block}")
            for index in range(current_block + 1):
                slot_va = ALLOCATOR + BLOCKS_OFFSET + index * 8
                slot = space.read(slot_va, 8)
                if slot.status != "OK" or len(slot.data) != 8:
                    block_scan_counts["blocks_unreadable"] += 1
                    continue
                pointer = struct.unpack("<Q", slot.data)[0]
                if classify_pointer(space, pointer) != "FILE_BACKED":
                    block_scan_counts["blocks_unreadable"] += 1
                    continue
                sample = space.read(pointer, BLOCK_PREFIX_BYTES)
                if sample.status != "OK" or len(sample.data) != BLOCK_PREFIX_BYTES:
                    block_scan_counts["blocks_unreadable"] += 1
                    REPORT.append(
                        f"BLOCK_PREFIX_UNREADABLE index={index} pointer=0x{pointer:X} status={sample.status} bytes={len(sample.data)}/{BLOCK_PREFIX_BYTES}"
                    )
                    continue
                block_scan_counts["blocks_read"] += 1
                parsed_prefix = walk_entries(sample.data, pointer, f"BLOCK_{index}_PREFIX", False)
                block_scan_counts["parsed_entries"] += parsed_prefix["entries"]
                block_scan_counts["wide_entries"] += parsed_prefix["wide"]
                block_scan_counts["decode_errors"] += parsed_prefix["decode_errors"]
                if parsed_prefix["stop_reason"] == "SAMPLE_TRUNCATED":
                    block_scan_counts["sample_truncated"] += 1
                elif parsed_prefix["stop_reason"] != "EXACT_END_BOUNDARY":
                    block_scan_counts["other_stops"] += 1
                for entry in parsed_prefix["wide_examples"]:
                    if len(wide_examples) < MAX_RECORDED_WIDE:
                        wide_examples.append((index, pointer, entry))
            REPORT.append("BLOCK_PREFIX_SCAN_COUNTS " + " ".join(f"{key}={value}" for key, value in block_scan_counts.items()))
            REPORT.append(f"WIDE_ENTRY_EXAMPLES={len(wide_examples)}")
            for index, pointer, entry in wide_examples:
                REPORT.append(f"BLOCK_INDEX={index} BLOCK_POINTER=0x{pointer:X}")
                REPORT.append(format_entry(entry))

            REPORT.extend([
                "INTERPRETATION GUARDRAILS",
                "- ACTIVE_CURSOR_BOUNDARY_STATUS=EXACT means the candidate header/length/encoding/alignment walk ends exactly at the stored cursor; it does not alone identify the owning C++ type.",
                "- Cursor-after bytes are outside the walked [0, CurrentByteCursor) range and are not assumed to be another entry.",
                "- Block prefix scan is limited to 512 bytes per initialized slot; SAMPLE_TRUNCATED is a sample-window boundary, not a malformed-entry verdict.",
                "- Wide-entry examples are accepted only when the header-declared UTF-16LE payload decodes strictly.",
                "- No FNameEntryId bit packing, FName.Number, EName mapping, bulk extraction, or IDA association is performed.",
                "",
                "READ STATISTICS",
                f"ReadRequests={space.read_requests}",
                f"ReadSuccesses={space.read_successes}",
                f"ReadFailures={space.read_failures}",
                f"BytesReturned={space.bytes_returned}",
                f"WideEntryExamples={len(wide_examples)}",
                "CoreAccess=read-only",
                "CoreModified=NO",
                "NewCoreCapture=NO",
                "ProcessAttached=NO",
                "GameMemoryWritten=NO",
                "IDAChanged=NO",
                "FNamePoolLayoutValidated=NO",
                "FNameDecodingPerformed=NO",
                "PROBE_STATUS=COMPLETE",
                "ACTIVE_CURSOR_STATUS=PROVISIONAL",
                "WIDE_ENTRY_STATUS=PROVISIONAL",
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
            "ACTIVE_CURSOR_STATUS=UNRESOLVED",
            "WIDE_ENTRY_STATUS=UNRESOLVED",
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
