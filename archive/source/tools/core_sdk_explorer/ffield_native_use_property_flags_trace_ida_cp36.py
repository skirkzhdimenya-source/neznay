#!/usr/bin/env python3
import datetime
import plistlib
import struct
import traceback
from pathlib import Path

import ida_bytes
import ida_funcs
import ida_hexrays
import ida_nalt
import ida_segment
import idautils
import idc

EXPECTED_IMAGEBASE = 0x100000000
EXPECTED_UUID_HEX = "149022EB5FDB350F8818F8AB7AE9DAA0"
TARGET_EA = 0x1013A3910
TARGET_STRING_EA = 0x10A9066B8
RELATED_STUBS = (
    (0x1013843C8, "FProperty_GetCPPType_PureVirtualFallback"),
    (0x10138441C, "FProperty_GetCPPTypeForwardDeclaration_PureVirtualFallback"),
    (0x101384470, "FProperty_Identical_PureVirtualFallback"),
    (0x1013844EC, "FProperty_ExportText_PureVirtualFallback"),
    (0x101384528, "FProperty_ImportText_PureVirtualFallback"),
    (0x101384588, "FObjectPropertyBase_GetCPPTypeCustom_PureVirtualFallback"),
)
TIMESTAMP = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
OUTPUT = Path(f"/tmp/SilverPalace_FProperty_Flags_Native_Trace_CP36_{TIMESTAMP}.txt")
MAX_XREFS = 300
MAX_NEIGHBOR_QWORDS = 20
MAX_INSTRUCTIONS = 500
MAX_PSEUDOCODE = 24000

REPORT = [
    "SILVER PALACE FPROPERTY FLAGS NATIVE TRACE — CP36",
    "================================================",
    "Purpose: resolve the native receiver/class provenance of the UE-rooted +0x38 bit-test function at 0x1013A3910.",
    "This is a narrow static IDA trace rooted in the existing UClass* string xref and FProperty pure-virtual fallback anchors.",
    "No broad displacement census, process attach, live-memory read, game write, byte patch, type mutation or IDB rename is performed.",
]

def add(value=""):
    REPORT.append(str(value))

def clean(value, limit=1200):
    text = " ".join(str(value).replace("\r", " ").replace("\n", " ").split())
    return text if len(text) <= limit else text[:limit] + "...<truncated>"

def safe_name(ea):
    try:
        return idc.get_name(int(ea)) or "<unnamed>"
    except Exception:
        return "<name-error>"

def function_info(ea):
    try:
        func = ida_funcs.get_func(int(ea))
    except Exception:
        func = None
    if func is None:
        return None
    start = int(func.start_ea)
    end = int(func.end_ea)
    return {
        "start": start,
        "end": end,
        "size": end - start,
        "name": idc.get_func_name(start) or safe_name(start),
    }

def input_uuid():
    path = Path(idc.get_input_file_path())
    with path.open("rb") as stream:
        header = stream.read(32)
        if len(header) != 32:
            raise RuntimeError("Input file is shorter than mach_header_64")
        magic, cpu, subtype, filetype, ncmds, sizeofcmds, flags, reserved = struct.unpack("<IiiIIIII", header)
        if magic != 0xFEEDFACF or cpu != 0x100000C or filetype != 2:
            raise RuntimeError(f"Unexpected input Mach-O header magic=0x{magic:X} cpu=0x{cpu:X} filetype={filetype}")
        if ncmds <= 0 or ncmds > 10000 or sizeofcmds <= 0 or sizeofcmds > 0x100000:
            raise RuntimeError("Input Mach-O load-command bounds are invalid")
        commands = stream.read(sizeofcmds)
    if len(commands) != sizeofcmds:
        raise RuntimeError("Input Mach-O load-command block is truncated")
    cursor = 0
    uuids = []
    for index in range(ncmds):
        if cursor + 8 > len(commands):
            raise RuntimeError("Input Mach-O command header is truncated")
        cmd, cmdsize = struct.unpack_from("<II", commands, cursor)
        if cmdsize < 8 or cursor + cmdsize > len(commands):
            raise RuntimeError("Input Mach-O command size is invalid")
        if cmd == 0x1B:
            if cmdsize != 24:
                raise RuntimeError("Input LC_UUID command has an invalid size")
            uuids.append(commands[cursor + 8:cursor + 24].hex().upper())
        cursor += cmdsize
    if cursor != sizeofcmds or len(uuids) != 1:
        raise RuntimeError(f"Expected one LC_UUID and exact command bounds; uuid_count={len(uuids)}")
    return path, uuids[0], filetype

def emit_function(ea, label):
    add("")
    add(f"FUNCTION_TARGET label={label} requested_ea=0x{ea:X} current_name={safe_name(ea)!r}")
    info = function_info(ea)
    if info is None or info["start"] != ea:
        add("FUNCTION_STATUS=NOT_FUNCTION_START")
        return
    add(f"FUNCTION=0x{info['start']:X}-0x{info['end']:X} size=0x{info['size']:X} name={info['name']!r}")
    emitted = 0
    current = info["start"]
    while current != idc.BADADDR and current < info["end"] and emitted < MAX_INSTRUCTIONS:
        if idc.is_code(idc.get_full_flags(current)):
            add(f"  0x{current:X}: {idc.generate_disasm_line(current, 0) or '<no-disassembly>'}")
            emitted += 1
        current = idc.next_head(current, info["end"])
    add(f"INSTRUCTIONS_SHOWN={emitted}")
    try:
        pseudocode = str(ida_hexrays.decompile(info["start"]))
        add("DECOMPILER_STATUS=OK")
        add("PSEUDOCODE_BEGIN")
        add(pseudocode[:MAX_PSEUDOCODE])
        if len(pseudocode) > MAX_PSEUDOCODE:
            add(f"PSEUDOCODE_TRUNCATED total={len(pseudocode)} shown={MAX_PSEUDOCODE}")
        add("PSEUDOCODE_END")
    except Exception as exc:
        add(f"DECOMPILER_STATUS=ERROR:{type(exc).__name__}:{exc}")
    try:
        refs = list(idautils.CodeRefsTo(info["start"], 0))
    except Exception:
        refs = []
    add(f"DIRECT_CODE_REFS_TO={len(refs)}")
    for frm in refs[:MAX_XREFS]:
        owner = function_info(frm)
        owner_text = f"function=0x{owner['start']:X}:{owner['name']}" if owner else "function=<none>"
        add(f"  CODE_REF from=0x{frm:X} {owner_text} insn={idc.generate_disasm_line(frm, 0) or ''}")

def emit_qword_neighborhood(cell, label):
    add("")
    add(f"DATA_NEIGHBORHOOD label={label} anchor_cell=0x{cell:X}")
    segment = ida_segment.getseg(cell)
    if segment is None:
        add("DATA_NEIGHBORHOOD_STATUS=NO_SEGMENT")
        return
    start = max(int(segment.start_ea), (cell - 0x50) & ~7)
    end = min(int(segment.end_ea), (cell + 0x58) & ~7)
    first = max(0, ((cell - start) // 8) - MAX_NEIGHBOR_QWORDS // 2)
    last = min((end - start) // 8, first + MAX_NEIGHBOR_QWORDS)
    first = max(0, last - MAX_NEIGHBOR_QWORDS)
    for index in range(first, last):
        ea = start + index * 8
        if not ida_bytes.is_loaded(ea) or not ida_bytes.is_loaded(ea + 7):
            continue
        value = int(ida_bytes.get_qword(ea)) & 0xFFFFFFFFFFFFFFFF
        target_info = function_info(value)
        target = (
            f"function=0x{target_info['start']:X}:{target_info['name']}"
            if target_info else f"name={safe_name(value)!r}"
        )
        marker = "=>" if ea == cell else "  "
        add(f"  {marker} qword ea=0x{ea:X} value=0x{value:X} {target}")

def emit_xrefs(ea, label):
    add("")
    add(f"XREFS_TO label={label} target=0x{ea:X} name={safe_name(ea)!r}")
    try:
        refs = list(idautils.XrefsTo(ea, 0))
    except Exception as exc:
        add(f"XREF_ENUM_ERROR={type(exc).__name__}:{exc}")
        return
    add(f"XREF_COUNT={len(refs)}")
    for xref in refs[:MAX_XREFS]:
        frm = int(xref.frm)
        owner = function_info(frm)
        owner_text = f"function=0x{owner['start']:X}:{owner['name']}" if owner else "function=<none>"
        add(
            f"XREF from=0x{frm:X} type={int(xref.type)} iscode={bool(xref.iscode)} "
            f"{owner_text} insn={idc.generate_disasm_line(frm, 0) or ''}"
        )
        if owner is None:
            emit_qword_neighborhood(frm & ~7, label + "_xref_" + format(frm, "X"))

def run():
    imagebase = int(ida_nalt.get_imagebase())
    add(f"EXPECTED_IMAGEBASE=0x{EXPECTED_IMAGEBASE:X}")
    add(f"ACTUAL_IMAGEBASE=0x{imagebase:X}")
    if imagebase != EXPECTED_IMAGEBASE:
        raise RuntimeError("IDA image base mismatch")

    input_path, uuid_hex, filetype = input_uuid()
    add(f"INPUT_FILE={input_path}")
    add(f"INPUT_FILE_UUID={uuid_hex}")
    add(f"EXPECTED_CORE_MATCHED_UUID={EXPECTED_UUID_HEX}")
    add(f"INPUT_UUID_MATCH={'YES' if uuid_hex == EXPECTED_UUID_HEX else 'NO'}")
    if uuid_hex != EXPECTED_UUID_HEX:
        raise RuntimeError("Active IDA input UUID does not match the CP35 core UUID")

    add("")
    add("A. TARGET FUNCTION BODY")
    emit_function(TARGET_EA, "UClass_pointer_type_string_candidate")

    add("")
    add("B. TARGET FUNCTION AND STRING XREFS")
    emit_xrefs(TARGET_EA, "target_0x1013A3910")
    emit_xrefs(TARGET_STRING_EA, "UClass_star_string_0x10A9066B8")

    add("")
    add("C. RELATED FPROPERTY PURE-VIRTUAL FALLBACK XREFS")
    for ea, label in RELATED_STUBS:
        emit_xrefs(ea, label)

    add("")
    add("D. TARGET FUNCTION SAFETY / INTERPRETATION")
    add("The +0x38 load is observed in the target function, but its receiver type is not established by this probe unless incoming references or adjacent vtable/type metadata prove it.")
    add("Do not label +0x38 PropertyFlags solely from the bit tests.")
    add("IDB_MODIFIED=NO")
    add("FUNCTION_RENAMES=0")
    add("COMMENTS_ADDED=0")
    add("BYTES_PATCHED=0")
    add("TYPE_INFO_CHANGED=NO")
    add("STRUCTURES_CHANGED=NO")
    add("PROCESS_ATTACHED=NO")
    add("LIVE_MEMORY_READ=NO")
    add("GAME_MEMORY_WRITTEN=NO")
    add("FPropertyLayoutValidated=NO")
    add("CP36_STATUS=READ_ONLY_TARGETED_XREF_TRACE_COMPLETE")

def main():
    try:
        run()
    except Exception as exc:
        add("CP36_STATUS=FAILED")
        add(f"ERROR={type(exc).__name__}:{exc}")
        add(traceback.format_exc().rstrip())
        add("IDB_MODIFIED=NO")
        add("FUNCTION_RENAMES=0")
        add("COMMENTS_ADDED=0")
        add("BYTES_PATCHED=0")
        add("TYPE_INFO_CHANGED=NO")
        add("PROCESS_ATTACHED=NO")
        add("LIVE_MEMORY_READ=NO")
        add("GAME_MEMORY_WRITTEN=NO")
        add("FPropertyLayoutValidated=NO")
    text = "\n".join(REPORT) + "\n"
    try:
        OUTPUT.write_text(text, encoding="utf-8")
    except Exception as exc:
        text += f"\nREPORT_WRITE_ERROR={type(exc).__name__}:{exc}\n"
    print(text, end="")
    try:
        import subprocess
        result = subprocess.run(["/usr/bin/pbcopy"], input=text, text=True, capture_output=True, check=False)
        print(f"CLIPBOARD_STATUS=EXIT_{result.returncode}")
    except Exception as exc:
        print(f"CLIPBOARD_STATUS=ERROR_{type(exc).__name__}")

if __name__ == "__main__":
    main()
