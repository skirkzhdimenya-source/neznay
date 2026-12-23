#!/usr/bin/env python3
import collections
import datetime
import hashlib
import struct
import subprocess
import traceback
from pathlib import Path

import ida_funcs
import ida_nalt
import ida_segment
import idautils
import idc

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

EXPECTED_IMAGEBASE = 0x100000000
EXPECTED_INPUT_BYTES = 223521760
EXPECTED_INPUT_SHA256 = "978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b"
EXPECTED_UUID = "149022EB5FDB350F8818F8AB7AE9DAA0"
TARGET_EA = 0x1013EFAE8
EXPECTED_DATA_REFS = (0x10129D108, 0x1013EF350)
MAX_CONTEXT_BEFORE = 22
MAX_CONTEXT_AFTER = 18
MAX_FULL_FUNCTION_INSTRUCTIONS = 240
MAX_PSEUDOCODE_CHARS = 18000
TIMESTAMP = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
ARCHIVE_ROOT = Path.home() / "SilverPalace_Core_SDK_Archive"
OUTPUT_DIR = ARCHIVE_ROOT / "archive" / "reports" / "ida"
OUTPUT = OUTPUT_DIR / f"SilverPalace_UFunction_D8_DataRef_Trace_IDA_CP85_{TIMESTAMP}.txt"
REPORT = [
    "SILVER PALACE UFUNCTION +0xD8 DATA-REFERENCE TRACE — CP85",
    "===========================================================",
    "Purpose: resolve the two CP42 incoming data-reference source addresses to containing IDA functions and bounded local context.",
    "Static read-only inspection of the existing IDA database. No broad scan and no IDB mutation.",
    "Target: dominant CP41 +0xD8 function at IDA EA 0x1013EFAE8.",
]

def add(value=""):
    REPORT.append(str(value))

def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while True:
            block = stream.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()

def input_uuid(path):
    with Path(path).open("rb") as stream:
        header = stream.read(32)
        if len(header) != 32:
            raise RuntimeError("Input file is shorter than mach_header_64")
        magic, cpu, subtype, filetype, ncmds, sizeofcmds, flags, reserved = struct.unpack("<IiiIIIII", header)
        if magic != 0xFEEDFACF or cpu != 0x100000C or filetype != 2:
            raise RuntimeError(f"Unexpected Mach-O header: magic=0x{magic:X}, cpu=0x{cpu:X}, filetype={filetype}")
        if ncmds <= 0 or ncmds > 10000 or sizeofcmds <= 0 or sizeofcmds > 0x100000:
            raise RuntimeError("Mach-O load-command bounds are invalid")
        commands = stream.read(sizeofcmds)
    if len(commands) != sizeofcmds:
        raise RuntimeError("Mach-O load-command block is truncated")
    cursor = 0
    uuids = []
    for _ in range(ncmds):
        if cursor + 8 > len(commands):
            raise RuntimeError("Mach-O command header is truncated")
        cmd, cmdsize = struct.unpack_from("<II", commands, cursor)
        if cmdsize < 8 or cursor + cmdsize > len(commands):
            raise RuntimeError("Mach-O command size is invalid")
        if cmd == 0x1B:
            if cmdsize != 24:
                raise RuntimeError("LC_UUID command has an invalid size")
            uuids.append(commands[cursor + 8:cursor + 24].hex().upper())
        cursor += cmdsize
    if cursor != sizeofcmds or len(uuids) != 1:
        raise RuntimeError(f"Expected one LC_UUID and exact command bounds; uuid_count={len(uuids)}")
    return uuids[0]

def identity_gate():
    imagebase = int(ida_nalt.get_imagebase())
    add(f"ACTUAL_IMAGEBASE=0x{imagebase:X}")
    if imagebase != EXPECTED_IMAGEBASE:
        raise RuntimeError(f"Image base mismatch: 0x{imagebase:X}")
    input_path = Path(idc.get_input_file_path())
    add(f"INPUT_FILE={input_path}")
    if not input_path.is_file():
        raise RuntimeError("IDA input file is not accessible")
    size = input_path.stat().st_size
    add(f"INPUT_FILE_BYTES={size}")
    if size != EXPECTED_INPUT_BYTES:
        raise RuntimeError(f"IDA input byte size mismatch: {size}")
    digest = sha256_file(input_path)
    add(f"INPUT_FILE_SHA256={digest}")
    if digest != EXPECTED_INPUT_SHA256:
        raise RuntimeError("IDA input SHA-256 does not match the CP26/CP35 executable")
    uuid_hex = input_uuid(input_path)
    add(f"INPUT_FILE_UUID={uuid_hex}")
    if uuid_hex != EXPECTED_UUID:
        raise RuntimeError("IDA input LC_UUID does not match the CP35 core executable UUID")
    add("IDA_CORE_IMAGE_IDENTITY=EXACT_SHA256_AND_UUID_MATCH")
    add("IDA_IMAGEBASE_CHECK=PASS")

def safe_name(ea):
    try:
        return idc.get_name(int(ea)) or "<unnamed>"
    except Exception:
        return "<name-error>"

def segment_name(ea):
    try:
        segment = ida_segment.getseg(int(ea))
        return idc.get_segm_name(int(ea)) if segment else "<no-segment>"
    except Exception:
        return "<segment-error>"

def function_info(ea):
    try:
        function = ida_funcs.get_func(int(ea))
    except Exception:
        function = None
    if function is None:
        return None
    start = int(function.start_ea)
    end = int(function.end_ea)
    return {"start": start, "end": end, "size": end - start, "name": safe_name(start)}

def heads(info):
    try:
        return [int(ea) for ea in idautils.FuncItems(info["start"])]
    except Exception:
        return []

def insn(ea):
    try:
        return idc.generate_disasm_line(int(ea), 0) or "<no-disassembly>"
    except Exception as exc:
        return f"<disassembly-error:{type(exc).__name__}>"

def mnemonic(ea):
    try:
        return (idc.print_insn_mnem(int(ea)) or "").upper()
    except Exception:
        return ""

def emit_operand_details(ea):
    rows = []
    for index in range(8):
        try:
            operand = idc.print_operand(int(ea), index)
            operand_type = int(idc.get_operand_type(int(ea), index))
            if not operand and operand_type == 0:
                continue
            try:
                value = int(idc.get_operand_value(int(ea), index))
                value_text = f"0x{value:X}"
            except Exception:
                value_text = "<unavailable>"
            rows.append(f"OPERAND index={index} type={operand_type} text={operand!r} value={value_text}")
        except Exception as exc:
            rows.append(f"OPERAND index={index} error={type(exc).__name__}:{exc}")
            break
    if not rows:
        add("OPERANDS=<none>")
    else:
        for row in rows:
            add(row)

def emit_xrefs_from(ea):
    add(f"XREFS_FROM_EA=0x{ea:X}")
    try:
        refs = list(idautils.XrefsFrom(int(ea), 0))
    except Exception as exc:
        add(f"XREFS_FROM_STATUS=ERROR:{type(exc).__name__}:{exc}")
        return
    add(f"XREFS_FROM_COUNT={len(refs)}")
    for ref in refs[:24]:
        try:
            add(
                f"XREF_FROM source=0x{int(ref.frm):X} target=0x{int(ref.to):X} "
                f"type={int(ref.type)} iscode={bool(ref.iscode)} user={bool(ref.user)}"
            )
        except Exception as exc:
            add(f"XREF_FROM_ROW_ERROR={type(exc).__name__}:{exc}")

def emit_target_refs_from(ea):
    for label, fn in (
        ("DATA_REFS_FROM", idautils.DataRefsFrom),
        ("CODE_REFS_FROM", idautils.CodeRefsFrom),
    ):
        try:
            refs = sorted(set(int(x) for x in fn(int(ea), 0)))
            add(f"{label}_COUNT={len(refs)}")
            for target in refs[:24]:
                add(f"{label}_TARGET target=0x{target:X} name={safe_name(target)!r} segment={segment_name(target)!r}")
        except Exception as exc:
            add(f"{label}_STATUS=ERROR:{type(exc).__name__}:{exc}")

def emit_context(info, source_ea):
    rows = heads(info)
    try:
        index = rows.index(int(source_ea))
    except ValueError:
        add(f"LOCAL_CONTEXT_STATUS=SOURCE_NOT_IN_FUNCTION_ITEMS ea=0x{source_ea:X}")
        return False
    left = max(0, index - MAX_CONTEXT_BEFORE)
    right = min(len(rows), index + MAX_CONTEXT_AFTER + 1)
    add(
        f"LOCAL_CONTEXT function=0x{info['start']:X}:{info['name']} "
        f"source=0x{source_ea:X} before={index-left} after={right-index-1}"
    )
    for ea in rows[left:right]:
        marker = "=>" if ea == source_ea else "  "
        add(f"  {marker} 0x{ea:X}: {insn(ea)}")
    emit_operand_details(source_ea)
    emit_xrefs_from(source_ea)
    emit_target_refs_from(source_ea)
    return True

def emit_function_body(info, label):
    rows = heads(info)
    add("")
    add(
        f"CONTAINING_FUNCTION label={label} start=0x{info['start']:X} "
        f"end=0x{info['end']:X} size=0x{info['size']:X} "
        f"name={info['name']!r} instructions={len(rows)}"
    )
    if len(rows) <= MAX_FULL_FUNCTION_INSTRUCTIONS:
        selected = rows
    else:
        selected = rows[:80] + rows[-40:]
        add(
            f"FUNCTION_DISASSEMBLY_TRUNCATED total={len(rows)} "
            f"shown={len(selected)} omitted={len(rows)-len(selected)}"
        )
    for index, ea in enumerate(selected):
        if len(rows) > MAX_FULL_FUNCTION_INSTRUCTIONS and index == 80:
            add("... MIDDLE FUNCTION INSTRUCTIONS OMITTED ...")
        add(f"  0x{ea:X}: {insn(ea)}")
    if ida_hexrays is None:
        add(f"DECOMPILER_STATUS=UNAVAILABLE label={label}")
    else:
        try:
            pseudocode = str(ida_hexrays.decompile(info["start"]))
            add(f"DECOMPILER_STATUS=OK label={label} chars={len(pseudocode)}")
            add("PSEUDOCODE_BEGIN")
            add(pseudocode[:MAX_PSEUDOCODE_CHARS])
            if len(pseudocode) > MAX_PSEUDOCODE_CHARS:
                add(f"PSEUDOCODE_TRUNCATED total={len(pseudocode)} shown={MAX_PSEUDOCODE_CHARS}")
            add("PSEUDOCODE_END")
        except Exception as exc:
            add(f"DECOMPILER_STATUS=ERROR label={label} error={type(exc).__name__}:{exc}")

    direct_callees = collections.Counter()
    indirect_sites = []
    for ea in rows:
        mnem = mnemonic(ea)
        if mnem == "BL":
            try:
                for target in idautils.CodeRefsFrom(ea, 0):
                    callee = function_info(int(target))
                    if callee is not None and callee["start"] == int(target):
                        direct_callees[callee["start"]] += 1
            except Exception:
                pass
        elif mnem in {"BLR", "BLRAA", "BLRAB", "BLRAAZ", "BLRABZ"}:
            indirect_sites.append(ea)
    add(f"DIRECT_CALLEE_FUNCTIONS={len(direct_callees)}")
    for target, count in direct_callees.most_common(16):
        callee = function_info(target)
        add(f"DIRECT_CALLEE ea=0x{target:X} calls={count} name={callee['name'] if callee else safe_name(target)!r}")
    add(f"INDIRECT_CALL_SITES={len(indirect_sites)}")
    for ea in indirect_sites[:24]:
        add(f"INDIRECT_CALL ea=0x{ea:X} insn={insn(ea)}")

def inspect_data_ref(source_ea, data_refs):
    add("")
    add(f"DATA_REFERENCE_SOURCE=0x{source_ea:X}")
    add(f"DATA_REFERENCE_SOURCE_SEGMENT={segment_name(source_ea)!r}")
    add(f"DATA_REFERENCE_TO_TARGET_CURRENTLY_PRESENT={source_ea in data_refs}")
    parent = function_info(source_ea)
    if parent is None:
        add("CONTAINING_FUNCTION_STATUS=NO_IDA_FUNCTION")
        add(f"SOURCE_INSTRUCTION={insn(source_ea)}")
        emit_operand_details(source_ea)
        emit_xrefs_from(source_ea)
        emit_target_refs_from(source_ea)
        return None
    add(f"CONTAINING_FUNCTION_START=0x{parent['start']:X}")
    add(f"CONTAINING_FUNCTION_END=0x{parent['end']:X}")
    add(f"CONTAINING_FUNCTION_NAME={parent['name']!r}")
    add(f"SOURCE_IS_FUNCTION_ENTRY={parent['start'] == source_ea}")
    context_ok = emit_context(parent, source_ea)
    add(f"LOCAL_CONTEXT_RESOLVED={context_ok}")
    emit_function_body(parent, f"source_0x{source_ea:X}")
    return (parent, context_ok)

def run():
    identity_gate()
    target = function_info(TARGET_EA)
    add("")
    add(f"TARGET_EA=0x{TARGET_EA:X}")
    if target is None:
        raise RuntimeError("Dominant +0xD8 target does not belong to an IDA function")
    if target["start"] != TARGET_EA:
        raise RuntimeError(f"Target EA is not an exact IDA function start: start=0x{target['start']:X}")
    add(f"TARGET_FUNCTION_START=0x{target['start']:X}")
    add(f"TARGET_FUNCTION_END=0x{target['end']:X}")
    add(f"TARGET_FUNCTION_NAME={target['name']!r}")
    add(f"TARGET_FUNCTION_SEGMENT={segment_name(TARGET_EA)!r}")

    try:
        data_refs = sorted(set(int(x) for x in idautils.DataRefsTo(TARGET_EA)))
    except Exception as exc:
        data_refs = []
        add(f"DATA_REFS_TO_STATUS=ERROR:{type(exc).__name__}:{exc}")
    expected = set(EXPECTED_DATA_REFS)
    actual = set(data_refs)
    add(f"DATA_REFS_TO_TARGET_COUNT={len(data_refs)}")
    add(f"DATA_REFS_TO_TARGET_MATCH_EXPECTED={actual == expected}")
    for ea in data_refs:
        add(f"DATA_REF_TO_TARGET ea=0x{ea:X} segment={segment_name(ea)!r}")
    for ea in EXPECTED_DATA_REFS:
        add(f"EXPECTED_DATA_REF ea=0x{ea:X} present={ea in actual} segment={segment_name(ea)!r}")

    parent_functions = {}
    resolved_source_count = 0
    context_source_count = 0
    for source_ea in EXPECTED_DATA_REFS:
        resolved = inspect_data_ref(source_ea, actual)
        if resolved is not None:
            parent, context_ok = resolved
            parent_functions[parent["start"]] = parent
            resolved_source_count += 1
            if context_ok:
                context_source_count += 1

    add("")
    add("CP85_INTERPRETATION_LIMITS")
    add("This report resolves only the two exact CP42 data-reference source addresses and their containing functions, bounded local disassembly, xref edges and available pseudocode.")
    add("A reference from __text may be an address-materialization instruction or another static reference; its meaning must be established from the emitted instruction sequence and containing function, not from the EA label alone.")
    add("No function-pointer receiver, UFunction member name, native thunk, exec thunk, Blueprint VM, Lua adapter or dispatch category is promoted by this probe.")
    add("No global scan, core read, process attachment, live-memory read, game write, IDB rename/comment, patch, type-info change or structure change is performed.")
    add("FUNCTION_RENAMES=0")
    add("COMMENTS_ADDED=0")
    add("BYTES_PATCHED=0")
    add("TYPE_INFO_CHANGED=NO")
    add("STRUCTURES_CHANGED=NO")
    add("PROCESS_ATTACHED=NO")
    add("LIVE_MEMORY_READ=NO")
    add("GAME_MEMORY_WRITTEN=NO")
    add("UFunctionMemberNamesPromoted=NO")
    add("UFunctionFuncMemberNamePromoted=NO")
    add("NativeFuncClassificationValidated=NO")
    add("ReturnValueOffsetValidated=NO")
    add(f"RESOLVED_SOURCE_FUNCTION_COUNT={resolved_source_count}/{len(EXPECTED_DATA_REFS)}")
    add(f"LOCAL_CONTEXT_RESOLVED_COUNT={context_source_count}/{len(EXPECTED_DATA_REFS)}")
    add(f"UNIQUE_CONTAINING_FUNCTION_COUNT={len(parent_functions)}")
    if (
        actual == expected
        and resolved_source_count == len(EXPECTED_DATA_REFS)
        and context_source_count == len(EXPECTED_DATA_REFS)
    ):
        add("CP85_STATUS=READ_ONLY_STATIC_IDA_TRACE_COMPLETE")
    else:
        add("CP85_STATUS=READ_ONLY_STATIC_IDA_TRACE_REVIEW_REQUIRED")
        add(f"EXPECTED_REFERENCE_SET={','.join(f'0x{x:X}' for x in EXPECTED_DATA_REFS)}")
        add(f"ACTUAL_REFERENCE_SET={','.join(f'0x{x:X}' for x in data_refs)}")
        add(f"RESOLVED_CONTAINING_FUNCTIONS={len(parent_functions)}")

def main():
    try:
        run()
    except Exception as exc:
        add("CP85_STATUS=FAILED")
        add(f"ERROR={type(exc).__name__}:{exc}")
        add(traceback.format_exc().rstrip())
        add("FUNCTION_RENAMES=0")
        add("COMMENTS_ADDED=0")
        add("BYTES_PATCHED=0")
        add("PROCESS_ATTACHED=NO")
        add("LIVE_MEMORY_READ=NO")
        add("GAME_MEMORY_WRITTEN=NO")

    report_text = "\n".join(REPORT) + "\n"
    try:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        with OUTPUT.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(report_text)
        saved = "YES"
        report_bytes = OUTPUT.stat().st_size
        report_sha256 = sha256_file(OUTPUT)
    except Exception as exc:
        saved = f"NO:{type(exc).__name__}:{exc}"
        report_bytes = 0
        report_sha256 = "NOT_COMPUTED"

    print(report_text, end="")
    print(f"REPORT_PATH={OUTPUT}")
    print(f"REPORT_SAVED={saved}")
    print(f"REPORT_BYTES={report_bytes}")
    print(f"REPORT_SHA256={report_sha256}")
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
    print("REPORT_LOCAL_ARCHIVE_ROOT=~/SilverPalace_Core_SDK_Archive")
    print("CP85_SCRIPT_FINISHED=YES")

if __name__ == "__main__":
    main()
