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
SUPPORT_EAS = (0x1013EFC04, 0x10129CFCC)
MAX_TARGET_INSTRUCTIONS = 520
MAX_CALLERS = 32
MAX_CODE_XREFS = 160
MAX_DATA_XREFS = 32
MAX_CALLEE_ROWS = 32
MAX_CONTEXT_CALLERS = 40
MAX_PSEUDOCODE_CHARS = 24000
CALL_MNEMONICS = {"BL"}
INDIRECT_MNEMONICS = {"BLR", "BLRAA", "BLRAB", "BLRAAZ", "BLRABZ"}
TIMESTAMP = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
OUTPUT = Path(f"/tmp/SilverPalace_UFunction_D8_Dispatch_Trace_IDA_CP42_{TIMESTAMP}.txt")
REPORT = [
    "SILVER PALACE UFUNCTION +0xD8 DOMINANT TARGET TRACE — CP42",
    "===========================================================",
    "Purpose: inspect the CP41 dominant +0xD8 target at IDA EA 0x1013EFAE8 and bounded static call/xref context.",
    "Static read-only inspection of the existing IDA database. No broad scan and no IDB mutation.",
    "CP41 population context: 3,784 rows (3,756 canonical + 28 aliases). Dispatch semantics remain unclassified.",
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

def emit_disassembly(info, label, limit):
    rows = heads(info)
    add("")
    add(f"FUNCTION label={label} start=0x{info['start']:X} end=0x{info['end']:X} size=0x{info['size']:X} name={info['name']!r} instructions={len(rows)}")
    if len(rows) <= limit:
        selected = rows
    else:
        first = max(1, limit - 80)
        selected = rows[:first] + rows[-80:]
        add(f"DISASSEMBLY_TRUNCATED total={len(rows)} shown={len(selected)} omitted={len(rows)-len(selected)}")
    for index, ea in enumerate(selected):
        if len(rows) > limit and index == len(selected) - 80:
            add("... MIDDLE INSTRUCTIONS OMITTED ...")
        add(f"  0x{ea:X}: {insn(ea)}")
    return rows

def emit_decompile(info, label, limit=MAX_PSEUDOCODE_CHARS):
    if ida_hexrays is None:
        add(f"DECOMPILER_STATUS=UNAVAILABLE label={label}")
        return
    try:
        text = str(ida_hexrays.decompile(info["start"]))
        add(f"DECOMPILER_STATUS=OK label={label} chars={len(text)}")
        add("PSEUDOCODE_BEGIN")
        add(text[:limit])
        if len(text) > limit:
            add(f"PSEUDOCODE_TRUNCATED total={len(text)} shown={limit}")
        add("PSEUDOCODE_END")
    except Exception as exc:
        add(f"DECOMPILER_STATUS=ERROR label={label} error={type(exc).__name__}:{exc}")

def emit_call_context(info, call_ea, before=8, after=4):
    row_heads = heads(info)
    try:
        index = row_heads.index(int(call_ea))
    except ValueError:
        add(f"CALL_CONTEXT_STATUS=CALLSITE_NOT_IN_PARENT ea=0x{call_ea:X}")
        return
    left = max(0, index - before)
    right = min(len(row_heads), index + after + 1)
    for ea in row_heads[left:right]:
        marker = "=>" if ea == call_ea else "  "
        add(f"    {marker} 0x{ea:X}: {insn(ea)}")

def emit_incoming_refs(info):
    add("")
    add("INCOMING_CODE_REFERENCES_TO_TARGET")
    try:
        refs = sorted(set(int(x) for x in idautils.CodeRefsTo(info["start"], 0)))
    except Exception as exc:
        refs = []
        add(f"CODE_REFS_TO_ERROR={type(exc).__name__}:{exc}")
    add(f"CODE_REFS_TO_COUNT={len(refs)}")
    caller_functions = {}
    sampled_refs = refs[:MAX_CODE_XREFS]
    for frm in sampled_refs:
        parent = function_info(frm)
        if parent is None:
            add(f"CODE_XREF from=0x{frm:X} function=<none> insn={insn(frm)}")
        else:
            caller_functions[parent["start"]] = parent
            add(f"CODE_XREF from=0x{frm:X} caller=0x{parent['start']:X}:{parent['name']} insn={insn(frm)}")
    if len(refs) > MAX_CODE_XREFS:
        add(f"CODE_XREFS_TRUNCATED shown={MAX_CODE_XREFS} total={len(refs)}")
    add(f"UNIQUE_CALLER_FUNCTIONS_IN_SAMPLE={len(caller_functions)}")
    for caller_ea in sorted(caller_functions)[:MAX_CALLERS]:
        caller = caller_functions[caller_ea]
        callsites = [frm for frm in sampled_refs if function_info(frm) and function_info(frm)["start"] == caller_ea]
        add(f"CALLER_CONTEXT function=0x{caller_ea:X}:{caller['name']} callsites={len(callsites)}")
        for call_ea in callsites[:3]:
            emit_call_context(caller, call_ea)
    if len(caller_functions) > MAX_CALLERS:
        add(f"CALLER_CONTEXTS_TRUNCATED shown={MAX_CALLERS} total={len(caller_functions)}")

    add("")
    add("INCOMING_DATA_REFERENCES_TO_TARGET")
    try:
        data_refs = sorted(set(int(x) for x in idautils.DataRefsTo(info["start"])))
    except Exception as exc:
        data_refs = []
        add(f"DATA_REFS_TO_ERROR={type(exc).__name__}:{exc}")
    add(f"DATA_REFS_TO_COUNT={len(data_refs)}")
    for ea in data_refs[:MAX_DATA_XREFS]:
        seg = ida_segment.getseg(ea)
        add(f"DATA_XREF cell=0x{ea:X} segment={idc.get_segm_name(ea) if seg else '<no-segment>'!r}")
    if len(data_refs) > MAX_DATA_XREFS:
        add(f"DATA_XREFS_TRUNCATED shown={MAX_DATA_XREFS} total={len(data_refs)}")

def emit_direct_callees(info):
    counts = collections.Counter()
    direct_sites = []
    indirect_sites = []
    for ea in heads(info):
        mnem = mnemonic(ea)
        if mnem not in CALL_MNEMONICS and mnem not in INDIRECT_MNEMONICS:
            continue
        targets = []
        if mnem in CALL_MNEMONICS:
            try:
                targets = [int(x) for x in idautils.CodeRefsFrom(ea, 0)]
            except Exception:
                targets = []
        resolved = []
        for target in targets:
            callee = function_info(target)
            if callee is not None:
                counts[callee["start"]] += 1
                resolved.append(callee)
        if resolved:
            direct_sites.append((ea, resolved))
        if mnem in INDIRECT_MNEMONICS:
            indirect_sites.append(ea)
    add("")
    add("TARGET_CALL_GRAPH")
    add(f"DIRECT_CALLEE_FUNCTIONS={len(counts)} DIRECT_CALL_INSTRUCTIONS={sum(counts.values())}")
    for ea, count in counts.most_common(MAX_CALLEE_ROWS):
        callee = function_info(ea)
        add(f"CALLEE ea=0x{ea:X} calls={count} name={callee['name'] if callee else safe_name(ea)!r}")
    add(f"DIRECT_CALL_SITES={len(direct_sites)} INDIRECT_CALL_SITES={len(indirect_sites)}")
    for ea, targets in direct_sites[:MAX_CONTEXT_CALLERS]:
        names = ",".join(f"0x{x['start']:X}:{x['name']}" for x in targets)
        add(f"DIRECT_CALL_SITE ea=0x{ea:X} targets={names} insn={insn(ea)}")
    for ea in indirect_sites[:MAX_CONTEXT_CALLERS]:
        add(f"INDIRECT_CALL_SITE ea=0x{ea:X} insn={insn(ea)}")
        emit_call_context(info, ea, before=10, after=3)
    if len(indirect_sites) > MAX_CONTEXT_CALLERS:
        add(f"INDIRECT_CALL_CONTEXTS_TRUNCATED shown={MAX_CONTEXT_CALLERS} total={len(indirect_sites)}")
    return counts

def emit_support_function(ea):
    add("")
    add(f"SUPPORT_ADDRESS_REQUESTED=0x{ea:X}")
    info = function_info(ea)
    if info is None:
        add("SUPPORT_FUNCTION_STATUS=NO_IDA_FUNCTION")
        return
    add(f"SUPPORT_FUNCTION_EXACT_ENTRY={info['start'] == ea}")
    if info["start"] != ea:
        add("SUPPORT_FUNCTION_STATUS=NOT_EXACT_ENTRY")
        return
    emit_disassembly(info, f"support_0x{ea:X}", 180)
    emit_decompile(info, f"support_0x{ea:X}", 9000)

def run():
    identity_gate()
    target = function_info(TARGET_EA)
    add("")
    add(f"TARGET_EA=0x{TARGET_EA:X}")
    if target is None:
        raise RuntimeError("Target EA does not belong to an IDA function")
    if target["start"] != TARGET_EA:
        raise RuntimeError(f"Target EA is not an exact IDA function start: start=0x{target['start']:X}")
    seg = ida_segment.getseg(TARGET_EA)
    add(f"TARGET_FUNCTION_START=0x{target['start']:X}")
    add(f"TARGET_FUNCTION_END=0x{target['end']:X}")
    add(f"TARGET_FUNCTION_SIZE=0x{target['size']:X}")
    add(f"TARGET_FUNCTION_NAME={target['name']!r}")
    add(f"TARGET_SEGMENT={idc.get_segm_name(TARGET_EA) if seg else '<none>'!r}")
    add("CP41_POPULATION_CONTEXT=3784_ROWS_3756_CANONICAL_28_ALIASES")
    emit_disassembly(target, "dominant_plus_0xD8_target", MAX_TARGET_INSTRUCTIONS)
    emit_decompile(target, "dominant_plus_0xD8_target")
    emit_incoming_refs(target)
    counts = emit_direct_callees(target)
    selected_helpers = []
    for ea in SUPPORT_EAS:
        item = function_info(ea)
        emit_support_function(ea)
        if item and item["start"] == ea:
            selected_helpers.append(item)
    add("")
    add("SELECTED_DIRECT_CALLEE_DETAILS")
    emitted = {x["start"] for x in selected_helpers}
    for ea, count in counts.most_common(8):
        if ea in emitted:
            continue
        info = function_info(ea)
        if info is None:
            continue
        add(f"CALLEE_DETAIL start=0x{info['start']:X} end=0x{info['end']:X} size=0x{info['size']:X} calls={count} name={info['name']!r}")
        emit_disassembly(info, f"callee_0x{ea:X}", 140)
        emit_decompile(info, f"callee_0x{ea:X}", 10000)
    add("")
    add("CP42_INTERPRETATION_LIMITS")
    add("This report establishes only the static IDA body/xref/call context of the exact +0xD8 dominant target and listed immediate helpers.")
    add("A function-pointer target shared by many UFunction objects does not alone identify UFunction::Func or prove native thunk, exec thunk, Blueprint VM, Lua adapter or generic parameter dispatcher semantics.")
    add("Register/stack setup and receiver types must be read from the emitted call contexts and pseudocode; indirect BLR calls are not automatically treated as UFunction dispatch.")
    add("No global displacement search, process attachment, live-memory read, game write, instruction patch, rename, comment, type-info change or structure change is performed.")
    add("FUNCTION_RENAMES=0")
    add("COMMENTS_ADDED=0")
    add("BYTES_PATCHED=0")
    add("TYPE_INFO_CHANGED=NO")
    add("STRUCTURES_CHANGED=NO")
    add("PROCESS_ATTACHED=NO")
    add("LIVE_MEMORY_READ=NO")
    add("GAME_MEMORY_WRITTEN=NO")
    add("CP32_CP39_CP41_DATASETS_MODIFIED=NO")
    add("UFunctionMemberNamesPromoted=NO")
    add("CPFBitNamesPromoted=NO")
    add("NumParmsValidated=NO")
    add("ParmsSizeValidated=NO")
    add("ReturnValueOffsetValidated=NO")
    add("UFunctionFuncMemberNamePromoted=NO")
    add("NativeFuncClassificationValidated=NO")
    add("FPropertyLayoutValidated=NO")
    add("CP42_STATUS=READ_ONLY_STATIC_IDA_TRACE_COMPLETE")

def main():
    try:
        run()
    except Exception as exc:
        add("CP42_STATUS=FAILED")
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
        OUTPUT.write_text(report_text, encoding="utf-8")
        saved = "YES"
    except Exception as exc:
        saved = f"NO:{type(exc).__name__}:{exc}"
    print(report_text, end="")
    print(f"REPORT_PATH={OUTPUT}")
    print(f"REPORT_SAVED={saved}")
    print(f"REPORT_BYTES={OUTPUT.stat().st_size if OUTPUT.is_file() else 0}")
    try:
        result = subprocess.run(["/usr/bin/pbcopy"], input=report_text, text=True, capture_output=True, check=False)
        print(f"CLIPBOARD_STATUS=EXIT_{result.returncode}")
    except Exception as exc:
        print(f"CLIPBOARD_STATUS=ERROR_{type(exc).__name__}")
    print("CP42_SCRIPT_FINISHED=YES")

if __name__ == "__main__":
    main()
