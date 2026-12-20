#!/usr/bin/env python3
import mmap
import struct
import subprocess
import traceback
from pathlib import Path

import core_address_space_probe as core_reader

CORE = Path.home() / "sp.multikey.core"
OUTPUT = Path("/tmp/SilverPalace_GUObjectArray_Plus68_Core_Field_Probe.txt")
EXPECTED_CORE_BYTES = 11_733_532_672
RUNTIME_ARRAY_ADDRESS = 0x10DA05EB8
RUNTIME_EXTENSION_ADDRESS = 0x10DA05F20
EXPECTED_ARRAY_HEADER = (0x78B3777B0, 0, 1_048_576, 379_591, 16, 6)
NEIGHBOR_OFFSETS = (0x50, 0x58, 0x60, 0x68, 0x6C, 0x70, 0x78, 0x80, 0x88)
REPORT = [
    "SILVER PALACE GUOBJECTARRAY +0x68 CORE FIELD PROBE",
    "================================================",
    "Purpose: read raw runtime bytes around the already validated chunk-array header and the adjacent +0x68 word.",
    "Mode: existing core only, read-only mmap; no new capture, process attach, live memory, game write or IDA operation.",
    f"Core={CORE}",
    f"ExpectedCoreBytes={EXPECTED_CORE_BYTES}",
    f"RuntimeArrayAddress=0x{RUNTIME_ARRAY_ADDRESS:X}",
    f"RuntimeExtensionWordAddress=0x{RUNTIME_EXTENSION_ADDRESS:X}",
]


def add(line=""):
    REPORT.append(str(line))


def fail(message):
    raise RuntimeError(message)


def read_exact(space, address, size):
    result = space.read(address, size)
    if result.status != "OK" or len(result.data) != size:
        return None, result
    return result.data, result


def inspect(space):
    header_raw, header_result = read_exact(space, RUNTIME_ARRAY_ADDRESS, 0x20)
    add("")
    add("VALIDATED ARRAY HEADER CROSS-CHECK")
    if header_raw is None:
        add(f"ARRAY_HEADER_READ_STATUS={header_result.status} bytes={len(header_result.data)}/32 failureVA=0x{header_result.failure_address:X} detail={header_result.detail}")
        fail("Could not re-read the previously validated 0x20-byte array header")
    values = struct.unpack("<QQIIII", header_raw)
    labels = ("ObjectsPointer", "PreAllocatedObjects", "MaxElements", "NumElements", "MaxChunks", "NumChunks")
    for label, value in zip(labels, values):
        add(f"  {label}=0x{value:X} ({value})")
    add(f"  Raw={header_raw.hex()}")
    matched = values == EXPECTED_ARRAY_HEADER
    add(f"  MatchesPriorValidatedHeader={'YES' if matched else 'NO'}")
    if not matched:
        fail("Array header no longer matches the prior validated snapshot; refusing interpretation of +0x68")
    add("")
    add("NEIGHBOR FIELD READS (offsets relative to the Objects-array field at 0x10DA05EB8)")
    for offset in NEIGHBOR_OFFSETS:
        address = RUNTIME_ARRAY_ADDRESS + offset
        raw, result = read_exact(space, address, 8)
        if raw is None:
            add(f"  OFFSET=+0x{offset:X} VA=0x{address:X} STATUS={result.status} bytes={len(result.data)}/8 failureVA=0x{result.failure_address:X} detail={result.detail}")
            continue
        qword = struct.unpack_from("<Q", raw, 0)[0]
        low, high = struct.unpack("<II", raw)
        add(f"  OFFSET=+0x{offset:X} VA=0x{address:X} RAW={raw.hex()} QWORD=0x{qword:016X} U32_LO=0x{low:08X} U32_HI=0x{high:08X}")
    extension_raw, extension_result = read_exact(space, RUNTIME_EXTENSION_ADDRESS, 4)
    add("")
    if extension_raw is None:
        add(f"EXTENSION_WORD_STATUS={extension_result.status} bytes={len(extension_result.data)}/4 failureVA=0x{extension_result.failure_address:X} detail={extension_result.detail}")
    else:
        extension_value = struct.unpack("<I", extension_raw)[0]
        add(f"EXTENSION_WORD_PLUS_68 raw={extension_raw.hex()} u32=0x{extension_value:08X} ({extension_value})")
        add("NOTE=This is only the snapshot value at the xref target; its semantic field name and enclosing owner remain unresolved.")


def main():
    try:
        if not CORE.is_file():
            fail(f"Existing core not found at {CORE}; no capture will be attempted")
        file_size = CORE.stat().st_size
        add(f"ActualCoreBytes={file_size}")
        if file_size != EXPECTED_CORE_BYTES:
            fail(f"Core size differs from the previously validated file ({EXPECTED_CORE_BYTES}); refusing to continue")
        with CORE.open("rb") as handle:
            with mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as mapped:
                parsed = core_reader.parse_core_segments(mapped, file_size)
                space = core_reader.CoreAddressSpace(mapped, parsed["segments"], file_size)
                header = parsed["header"]
                add(f"MachOFileType={header['filetype']} CPU=0x{header['cpu']:X} LoadCommands={header['ncmds']} Segments={len(parsed['segments'])}")
                inspect(space)
                add("")
                add(f"ReadRequests={space.read_requests} ReadSuccesses={space.read_successes} ReadFailures={space.read_failures} BytesReturned={space.bytes_returned}")
        add("CORE_MODIFIED=NO")
        add("NEW_CORE_CAPTURE=NO")
        add("PROCESS_ATTACHED=NO")
        add("LIVE_MEMORY_READ=NO")
        add("GAME_MEMORY_WRITTEN=NO")
        add("IDA_CHANGED=NO")
        add("PLUS68_CORE_FIELD_STATUS=READ_ONLY_COMPLETE")
    except Exception as exc:
        add("STATUS=FAILED")
        add(f"REASON={type(exc).__name__}: {exc}")
        add("TRACEBACK:")
        add(traceback.format_exc().rstrip())
        add("CORE_MODIFIED=NO")
        add("NEW_CORE_CAPTURE=NO")
        add("PROCESS_ATTACHED=NO")
        add("LIVE_MEMORY_READ=NO")
        add("GAME_MEMORY_WRITTEN=NO")
        add("IDA_CHANGED=NO")
    report_text = "\n".join(REPORT) + "\n"
    try:
        OUTPUT.write_text(report_text, encoding="utf-8")
    except Exception as exc:
        report_text += f"\nREPORT_WRITE_ERROR={type(exc).__name__}:{exc}\n"
    print(report_text, end="")
    try:
        result = subprocess.run(["/usr/bin/pbcopy"], input=report_text, text=True, capture_output=True, check=False)
        print(f"CLIPBOARD_STATUS=EXIT_{result.returncode}")
    except Exception as exc:
        print(f"CLIPBOARD_STATUS=ERROR_{type(exc).__name__}")


if __name__ == "__main__":
    main()
