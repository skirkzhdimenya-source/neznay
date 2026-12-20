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
OUTPUT = Path("/tmp/SilverPalace_FNamePool_Allocator_Layout_Probe.txt")
NAME_REGISTRY = 0x10D6BDE00
ALLOCATOR = NAME_REGISTRY + 0xC0
CURRENT_BLOCK_OFFSET = 0x08
CURRENT_CURSOR_OFFSET = 0x0C
BLOCKS_OFFSET = 0x10
MAX_ACTIVE_BLOCK = 4096
SAMPLE_BYTES = 256
MAX_ENTRY_SAMPLES = 16
MAX_ENTRY_LENGTH = 1024
REPORT = [
    "SILVER PALACE FNAMEPOOL ALLOCATOR LAYOUT PROBE",
    "==============================================",
    "Purpose: CP2 hypothesis test; inspect allocator-shaped substructure and bounded name-entry samples.",
    "No bulk scan, no FName index decoding, no assumed block capacity or block size.",
    "Mode: existing core, read-only mmap; no process attach or game access.",
]


def fail(message):
    raise RuntimeError(message)


def classify_pointer(space, pointer):
    if pointer == 0:
        return "NULL", None
    status, matches = space.classify(pointer)
    if status == "FILE_BACKED" and matches:
        seg = matches[0].segment
        return status, f"segment={seg.index} vm=[0x{seg.vmaddr:X},0x{seg.file_vm_end:X}) fileoff=0x{seg.fileoff:X}"
    return status, None


def decode_entry_samples(data, base, label, lines):
    lines.append(f"ENTRY_SEQUENCE label={label} base=0x{base:X} sample_bytes={len(data)}")
    pos = 0
    decoded = 0
    for index in range(MAX_ENTRY_SAMPLES):
        if pos + 2 > len(data):
            lines.append(f"  STOP offset=0x{pos:X} reason=INSUFFICIENT_HEADER_BYTES")
            break
        header = struct.unpack_from("<H", data, pos)[0]
        wide = bool(header & 1)
        length = header >> 6
        width = 2 if wide else 1
        payload_start = pos + 2
        payload_end = payload_start + length * width
        if length == 0 or length > MAX_ENTRY_LENGTH:
            lines.append(
                f"  STOP offset=0x{pos:X} header=0x{header:04X} length={length} reason=IMPLAUSIBLE_LENGTH"
            )
            break
        if payload_end > len(data):
            lines.append(
                f"  STOP offset=0x{pos:X} header=0x{header:04X} length={length} wide={int(wide)} reason=SAMPLE_TRUNCATED payload_end=0x{payload_end:X}"
            )
            break
        payload = data[payload_start:payload_end]
        decode_status = "OK"
        try:
            text_value = payload.decode("utf-16le" if wide else "utf-8", errors="strict")
            if any(not (ch.isprintable() or ch in "\t\r\n") for ch in text_value):
                decode_status = "NONPRINTABLE"
        except UnicodeDecodeError:
            text_value = payload.hex(" ")
            decode_status = "DECODE_ERROR"
        next_aligned = (payload_end + 1) & ~1
        padding = data[payload_end:next_aligned]
        padding_text = padding.hex(" ") if padding else "NONE"
        lines.append(
            f"  ENTRY index={index} offset=0x{pos:X} header=0x{header:04X} length={length} wide={int(wide)} decode={decode_status} text={text_value!r} payload_end=0x{payload_end:X} next_aligned=0x{next_aligned:X} padding={padding_text}"
        )
        decoded += 1
        if next_aligned <= pos or next_aligned > len(data):
            lines.append(f"  STOP offset=0x{next_aligned:X} reason=NEXT_OFFSET_OUT_OF_SAMPLE")
            break
        pos = next_aligned
    lines.append(f"ENTRY_SEQUENCE_RESULT decoded_entries={decoded} next_offset=0x{pos:X}")
    return decoded, pos


def run():
    if not CORE.is_file():
        fail(f"Existing core not found: {CORE}")
    file_size = CORE.stat().st_size
    REPORT.append(f"Core={CORE}")
    REPORT.append(f"CoreBytes={file_size}")
    REPORT.append(f"NameRegistryVA=0x{NAME_REGISTRY:X}")
    REPORT.append(f"AllocatorCandidateVA=0x{ALLOCATOR:X}")

    fd = os.open(CORE, os.O_RDONLY)
    try:
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed = core_reader.parse_core_segments(data, file_size)
            segments = parsed["segments"]
            header = parsed["header"]
            space = core_reader.CoreAddressSpace(data, segments, file_size)
            REPORT.extend([
                f"MachMagic=0x{header['magic']:X}",
                f"CPUType=0x{header['cpu']:X}",
                f"FileType={header['filetype']} (MH_CORE)",
                f"SegmentCommands={len(segments)}",
            ])

            allocator_read = space.read(ALLOCATOR, 0x20)
            if allocator_read.status != "OK" or len(allocator_read.data) != 0x20:
                REPORT.append(
                    f"ALLOCATOR_HEADER_STATUS={allocator_read.status} bytes={len(allocator_read.data)}/32 failureVA=0x{allocator_read.failure_address:X} detail={allocator_read.detail}"
                )
                fail("Allocator candidate header is not fully readable")
            raw = allocator_read.data
            lock_word = struct.unpack_from("<Q", raw, 0)[0]
            current_block = struct.unpack_from("<I", raw, CURRENT_BLOCK_OFFSET)[0]
            current_cursor = struct.unpack_from("<I", raw, CURRENT_CURSOR_OFFSET)[0]
            REPORT.extend([
                "ALLOCATOR_HEADER_STATUS=READABLE",
                f"AllocatorHeaderHex={raw.hex(' ')}",
                f"LockSizedQword=0x{lock_word:016X}",
                f"CurrentBlockCandidate=0x{current_block:X} ({current_block})",
                f"CurrentByteCursorCandidate=0x{current_cursor:X} ({current_cursor})",
                f"BlocksPointerTableCandidateVA=0x{ALLOCATOR + BLOCKS_OFFSET:X}",
            ])

            if current_block > MAX_ACTIVE_BLOCK:
                REPORT.append(
                    f"POINTER_TABLE_STATUS=SKIPPED current_block_candidate_exceeds_cap={MAX_ACTIVE_BLOCK}"
                )
                slot_count = 0
            else:
                slot_count = current_block + 1
                REPORT.append(f"PointerSlotsToInspect={slot_count} range=0..{current_block}")

            pointers = {}
            counts = {"NULL": 0, "FILE_BACKED": 0, "UNMAPPED": 0, "NOT_FILE_BACKED": 0, "AMBIGUOUS": 0, "OTHER": 0}
            seen = {}
            if slot_count:
                for index in range(slot_count):
                    slot_va = ALLOCATOR + BLOCKS_OFFSET + index * 8
                    slot_read = space.read(slot_va, 8)
                    if slot_read.status != "OK" or len(slot_read.data) != 8:
                        status = slot_read.status
                        counts["OTHER"] += 1
                        REPORT.append(
                            f"BLOCK_SLOT index={index} slotVA=0x{slot_va:X} read={status} bytes={len(slot_read.data)}/8 failureVA=0x{slot_read.failure_address:X}"
                        )
                        continue
                    pointer = struct.unpack("<Q", slot_read.data)[0]
                    pointers[index] = pointer
                    status, mapping = classify_pointer(space, pointer)
                    counts[status if status in counts else "OTHER"] += 1
                    duplicate_of = seen.get(pointer) if pointer else None
                    if pointer and duplicate_of is None:
                        seen[pointer] = index
                    duplicate_text = f" duplicate_of={duplicate_of}" if duplicate_of is not None else ""
                    mapping_text = f" {mapping}" if mapping else ""
                    REPORT.append(
                        f"BLOCK_SLOT index={index} slotVA=0x{slot_va:X} pointer=0x{pointer:016X} target={status}{mapping_text}{duplicate_text}"
                    )

            unique_nonzero = len({value for value in pointers.values() if value})
            REPORT.extend([
                "POINTER_TABLE_COUNTS",
                f"SlotsRead={len(pointers)}",
                f"NullPointers={counts['NULL']}",
                f"FileBackedTargets={counts['FILE_BACKED']}",
                f"UnmappedTargets={counts['UNMAPPED']}",
                f"NotFileBackedTargets={counts['NOT_FILE_BACKED']}",
                f"AmbiguousTargets={counts['AMBIGUOUS']}",
                f"OtherSlotFailures={counts['OTHER']}",
                f"UniqueNonzeroPointers={unique_nonzero}",
            ])

            sample_indices = list(range(min(6, slot_count)))
            if slot_count and current_block not in sample_indices:
                sample_indices.append(current_block)
            sample_successes = 0
            sample_parse_counts = []
            for index in sample_indices:
                pointer = pointers.get(index, 0)
                if not pointer:
                    REPORT.append(f"BLOCK_SAMPLE index={index} status=NULL_OR_UNREADABLE")
                    continue
                pointer_status, mapping = classify_pointer(space, pointer)
                if pointer_status != "FILE_BACKED":
                    REPORT.append(f"BLOCK_SAMPLE index={index} pointer=0x{pointer:X} status={pointer_status}")
                    continue
                sample = space.read(pointer, SAMPLE_BYTES)
                if sample.status != "OK" or len(sample.data) != SAMPLE_BYTES:
                    REPORT.append(
                        f"BLOCK_SAMPLE index={index} pointer=0x{pointer:X} status={sample.status} bytes={len(sample.data)}/{SAMPLE_BYTES} failureVA=0x{sample.failure_address:X}"
                    )
                    continue
                sample_successes += 1
                REPORT.append(
                    f"BLOCK_SAMPLE index={index} pointer=0x{pointer:X} mapping={mapping} read=OK bytes={len(sample.data)}"
                )
                for offset in range(0, 64, 16):
                    REPORT.append(
                        f"  HEX +0x{offset:03X}: {sample.data[offset:offset + 16].hex(' ')}"
                    )
                decoded, next_offset = decode_entry_samples(
                    sample.data, pointer, f"Blocks[{index}]", REPORT
                )
                sample_parse_counts.append(decoded)

            active_pointer = pointers.get(current_block, 0) if slot_count else 0
            REPORT.extend([
                "ACTIVE_BLOCK_CURSOR_CANDIDATE",
                f"ActiveSlotIndexCandidate={current_block}",
                f"ActiveSlotPointer=0x{active_pointer:016X}",
            ])
            if active_pointer:
                active_status, active_mapping = classify_pointer(space, active_pointer)
                REPORT.append(f"ActiveSlotTarget={active_status} {active_mapping or ''}".rstrip())
                if active_status == "FILE_BACKED":
                    before_size = min(64, current_cursor)
                    before_address = active_pointer + current_cursor - before_size
                    before = space.read(before_address, before_size)
                    REPORT.append(
                        f"CursorPrecedingRead VA=0x{before_address:X} size={before_size} status={before.status} bytes={len(before.data)}/{before_size}"
                    )
                    if before.status == "OK":
                        REPORT.append(f"CursorPrecedingHex={before.data.hex(' ')}")
                    at_address = active_pointer + current_cursor
                    at_cursor = space.read(at_address, 64)
                    REPORT.append(
                        f"CursorAtRead VA=0x{at_address:X} size=64 status={at_cursor.status} bytes={len(at_cursor.data)}/64 failureVA=0x{at_cursor.failure_address:X}"
                    )
                    if at_cursor.status == "OK":
                        REPORT.append(f"CursorAtHex={at_cursor.data.hex(' ')}")
            else:
                REPORT.append("ActiveSlotTarget=NOT_AVAILABLE")

            REPORT.extend([
                "INTERPRETATION GUARDRAILS",
                "- CurrentBlockCandidate and CurrentByteCursorCandidate are field-position hypotheses until pointer slot and cursor checks agree.",
                "- BlocksPointerTableCandidate is tested only through slot 0..CurrentBlockCandidate; no capacity or maximum block count is assumed.",
                "- Sample decoder tests uint16 header, length=header>>6, wide=(header&1), and 2-byte next-entry alignment; it does not establish FNameEntryId indexing.",
                "- A parse stop or invalid string is reported as evidence; no bytes are skipped or replaced with zeros.",
                "- No full block dump, block-size assumption, bulk name extraction, or FName value decoding is performed.",
                "",
                "READ STATISTICS",
                f"ReadRequests={space.read_requests}",
                f"ReadSuccesses={space.read_successes}",
                f"ReadFailures={space.read_failures}",
                f"BytesReturned={space.bytes_returned}",
                f"SampleBlocksRead={sample_successes}",
                f"SampleBlocksDecodedCounts={sample_parse_counts}",
                "CoreAccess=read-only",
                "CoreModified=NO",
                "NewCoreCapture=NO",
                "ProcessAttached=NO",
                "GameMemoryWritten=NO",
                "IDAChanged=NO",
                "FNamePoolLayoutValidated=NO",
                "FNameDecodingPerformed=NO",
                "PROBE_STATUS=COMPLETE",
                "ALLOCATOR_LAYOUT_STATUS=PROVISIONAL",
                "ENTRY_HEADER_STATUS=PROVISIONAL",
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
            "ALLOCATOR_LAYOUT_STATUS=UNRESOLVED",
            "ENTRY_HEADER_STATUS=UNRESOLVED",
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
