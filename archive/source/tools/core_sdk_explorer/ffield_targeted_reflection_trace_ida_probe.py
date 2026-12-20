#!/usr/bin/env python3
import collections
import datetime
import plistlib
import subprocess
import traceback
from pathlib import Path

import ida_bytes
import ida_funcs
import ida_nalt
import ida_segment
import idautils
import idc

EXPECTED_IMAGEBASE = 0x100000000
TIMESTAMP = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
OUTPUT = Path(f"/tmp/SilverPalace_Reflection_Targeted_Trace_IDA_{TIMESTAMP}.txt")

TARGET_FUNCTIONS = (
    (0x1036244BC, "HYP_UStruct_FindFieldByName"),
    (0x103624234, "caller_of_HYP_UStruct_FindFieldByName"),
    (0x103CE544C, "caller_of_HYP_UStruct_FindFieldByName"),
    (0x103CE5744, "caller_of_HYP_UStruct_FindFieldByName"),
    (0x103CE5838, "caller_of_HYP_UStruct_FindFieldByName"),
    (0x1047B04C4, "caller_of_HYP_UStruct_FindFieldByName"),
    (0x1036795AC, "callee_of_HYP_UStruct_FindFieldByName"),
    (0x10139C710, "FArrayProperty_registration_thunk"),
    (0x10139C768, "FObjectPropertyBase_registration_thunk"),
    (0x10132AE30, "FFieldPathProperty_registration_thunk"),
    (0x1012D6800, "FProperty_class_registration_dispatcher"),
    (0x1012D9708, "FFieldPathProperty_registration_dispatcher"),
    (0x10137B0E8, "FArrayProperty_initializer_callback"),
    (0x101382050, "FObjectPropertyBase_initializer_callback"),
    (0x1012DB9E4, "FFieldPathProperty_initializer_callback"),
)

DATA_ANCHORS = (
    (0x10B62EC78, "pointer_cell_for_FField_AddCppProperty_string"),
)
DATA_RADIUS = 0x80
MAX_FUNCTION_INSTRUCTIONS = 700
MAX_CALL_ROWS = 80
MAX_PSEUDOCODE_CHARS = 26000
MAX_OFFSET_ROWS = 160
CANDIDATE_OFFSETS = (0x18, 0x30, 0x38, 0x40, 0x44, 0x48, 0x50, 0x58, 0x60, 0x68, 0x70, 0x78, 0x80, 0x88)
CALL_MNEMONICS = {"BL", "BLR", "BLRAA", "BLRAB", "BLRAAZ", "BLRABZ"}
TAIL_MNEMONICS = {"B", "BR"}

REPORT = [
    "SILVER PALACE TARGETED UNREAL REFLECTION TRACE — CP25",
    "====================================================",
    "Purpose: resolve the exact ChildProperties lookup path, its callers/callee, property registration thunks and AddCppProperty data-table context.",
    "This probe does not perform a broad offset census and does not infer a field member from a displacement alone.",
    "Static IDA database only; no process attach, live-memory read, game write, patch, rename, comment or type mutation.",
    f"ExpectedImageBase=0x{EXPECTED_IMAGEBASE:X}",
]


def add(line=""):
    REPORT.append(str(line))


def safe_name(ea):
    try:
        return idc.get_name(int(ea)) or "<unnamed>"
    except Exception:
        return "<name-error>"


def safe_func_name(ea):
    try:
        return idc.get_func_name(int(ea)) or safe_name(ea)
    except Exception:
        return safe_name(ea)


def safe_disasm(ea):
    try:
        return idc.generate_disasm_line(int(ea), 0) or "<no-disassembly>"
    except Exception as exc:
        return f"<disassembly-error:{type(exc).__name__}:{exc}>"


def function_info(ea):
    try:
        function = ida_funcs.get_func(int(ea))
    except Exception:
        function = None
    if function is None:
        return None
    start = int(function.start_ea)
    end = int(function.end_ea)
    return {
        "start": start,
        "end": end,
        "size": end - start,
        "name": safe_func_name(start),
    }


def input_identity():
    try:
        input_path = Path(idc.get_input_file_path())
    except Exception as exc:
        add(f"INPUT_PATH_STATUS=ERROR:{type(exc).__name__}:{exc}")
        return
    add(f"INPUT_FILE={input_path}")
    try:
        stat = input_path.stat()
        add(f"INPUT_FILE_SIZE={stat.st_size}")
        add(f"INPUT_FILE_MTIME_NS={stat.st_mtime_ns}")
    except Exception as exc:
        add(f"INPUT_FILE_STAT=ERROR:{type(exc).__name__}:{exc}")
    info_path = input_path.parent / "Info.plist"
    if not info_path.is_file():
        add(f"BUNDLE_INFO_STATUS=NOT_FOUND:{info_path}")
        return
    try:
        with info_path.open("rb") as stream:
            info = plistlib.load(stream)
        add(f"BUNDLE_INFO_PATH={info_path}")
        for key in ("CFBundleIdentifier", "CFBundleName", "CFBundleShortVersionString", "CFBundleVersion"):
            add(f"{key}={info.get(key)!r}")
        add("BUNDLE_INFO_STATUS=READ_ONLY_OK")
    except Exception as exc:
        add(f"BUNDLE_INFO_STATUS=ERROR:{type(exc).__name__}:{exc}")


def string_at(ea):
    try:
        value = idc.get_strlit_contents(int(ea), -1, idc.STRTYPE_C)
        if value is None:
            return ""
        if isinstance(value, bytes):
            return value.decode("utf-8", errors="replace")
        return str(value)
    except Exception:
        return ""


def emit_data_anchor(ea, label):
    add("")
    add(f"DATA_ANCHOR label={label} ea=0x{ea:X}")
    try:
        segment = ida_segment.getseg(ea)
    except Exception:
        segment = None
    if segment is None:
        add("  SEGMENT_STATUS=NOT_MAPPED")
        return
    seg_start = int(segment.start_ea)
    seg_end = int(segment.end_ea)
    try:
        seg_name = ida_segment.get_segm_name(segment)
    except Exception:
        seg_name = "<segment-name-unavailable>"
    add(f"  SEGMENT name={seg_name!r} start=0x{seg_start:X} end=0x{seg_end:X}")
    qword_start = max(seg_start, (ea - DATA_RADIUS) & ~7)
    qword_end = min(seg_end, (ea + DATA_RADIUS + 8) & ~7)
    add(f"  QWORD_WINDOW_START=0x{qword_start:X} END=0x{qword_end:X}")
    add("  QWORD_NEIGHBORS")
    for cell in range(qword_start, qword_end, 8):
        if not ida_bytes.is_loaded(cell) or not ida_bytes.is_loaded(cell + 7):
            continue
        try:
            value = int(ida_bytes.get_qword(cell)) & 0xFFFFFFFFFFFFFFFF
        except Exception as exc:
            add(f"    QWORD_ERROR cell=0x{cell:X} error={type(exc).__name__}:{exc}")
            continue
        marker = "=>" if cell == ea else "  "
        target_name = safe_name(value)
        target_string = string_at(value) if seg_start <= value < seg_end or ida_bytes.is_loaded(value) else ""
        if len(target_string) > 160:
            target_string = target_string[:160]
        add(
            f"    {marker} cell=0x{cell:X} value=0x{value:X} "
            f"target_name={target_name!r} target_string={target_string!r}"
        )
        try:
            xrefs = list(idautils.XrefsTo(cell, 0))
        except Exception:
            xrefs = []
        for xref in xrefs[:8]:
            frm = int(xref.frm)
            info = function_info(frm)
            owner = f"function=0x{info['start']:X}:{info['name']}" if info else "function=<none>"
            add(
                f"      CELL_XREF from=0x{frm:X} type={int(xref.type)} "
                f"{owner} instruction={safe_disasm(frm)}"
            )
        if len(xrefs) > 8:
            add(f"      CELL_XREFS_TRUNCATED shown=8 total={len(xrefs)}")
        if ida_bytes.is_loaded(value):
            try:
                value_xrefs = list(idautils.XrefsTo(value, 0))
            except Exception:
                value_xrefs = []
            for xref in value_xrefs[:4]:
                frm = int(xref.frm)
                info = function_info(frm)
                owner = f"function=0x{info['start']:X}:{info['name']}" if info else "function=<none>"
                add(
                    f"      TARGET_XREF from=0x{frm:X} type={int(xref.type)} "
                    f"{owner} instruction={safe_disasm(frm)}"
                )
            if len(value_xrefs) > 4:
                add(f"      TARGET_XREFS_TRUNCATED shown=4 total={len(value_xrefs)}")

    try:
        source_xrefs = list(idautils.XrefsTo(ea, 0))
    except Exception:
        source_xrefs = []
    add(f"  ANCHOR_STRING_POINTER_XREFS={len(source_xrefs)}")
    for xref in source_xrefs[:MAX_CALL_ROWS]:
        frm = int(xref.frm)
        info = function_info(frm)
        owner = f"function=0x{info['start']:X}:{info['name']}" if info else "function=<none>"
        add(
            f"    ANCHOR_XREF from=0x{frm:X} type={int(xref.type)} "
            f"{owner} instruction={safe_disasm(frm)}"
        )


def emit_full_disassembly(function):
    add(f"  DISASSEMBLY_BEGIN start=0x{function['start']:X} end=0x{function['end']:X}")
    items = []
    try:
        items = [int(ea) for ea in idautils.FuncItems(function["start"])]
    except Exception as exc:
        add(f"  DISASSEMBLY_ENUM_ERROR={type(exc).__name__}:{exc}")
        return
    count = 0
    offset_hits = []
    for ea in items:
        if count >= MAX_FUNCTION_INSTRUCTIONS:
            break
        disasm = safe_disasm(ea)
        add(f"    0x{ea:X}: {disasm}")
        count += 1
        try:
            insn = __import__("ida_ua").insn_t()
            if int(__import__("ida_ua").decode_insn(insn, ea)) > 0:
                for index in range(8):
                    op = insn.ops[index]
                    if int(op.type) == int(__import__("ida_ua").o_void):
                        break
                    if int(op.type) == int(__import__("ida_ua").o_displ):
                        offset = int(op.addr)
                        if offset in CANDIDATE_OFFSETS:
                            offset_hits.append((ea, offset, index, disasm))
        except Exception:
            pass
    add(f"  DISASSEMBLY_INSTRUCTIONS_SHOWN={count}")
    if len(items) > count:
        add(f"  DISASSEMBLY_TRUNCATED total={len(items)} shown={count}")
    add(f"  CANDIDATE_DISPLACEMENT_OPERANDS={len(offset_hits)}")
    for ea, offset, index, disasm in offset_hits[:MAX_OFFSET_ROWS]:
        add(f"    OFFSET_OPERAND ea=0x{ea:X} offset=+0x{offset:X} operand={index} instruction={disasm}")
    if len(offset_hits) > MAX_OFFSET_ROWS:
        add(f"  OFFSET_OPERANDS_TRUNCATED shown={MAX_OFFSET_ROWS} total={len(offset_hits)}")
    add("  DISASSEMBLY_END")


def emit_call_graph(function):
    callers = set()
    callees = set()
    sites = []
    try:
        for frm_value in idautils.CodeRefsTo(function["start"], 0):
            frm = int(frm_value)
            mnemonic = (idc.print_insn_mnem(frm) or "").upper()
            if mnemonic not in CALL_MNEMONICS and mnemonic not in TAIL_MNEMONICS:
                continue
            info = function_info(frm)
            if info:
                callers.add(info["start"])
    except Exception as exc:
        add(f"  CALLER_ENUM_ERROR={type(exc).__name__}:{exc}")
    try:
        for ea_value in idautils.FuncItems(function["start"]):
            ea = int(ea_value)
            mnemonic = (idc.print_insn_mnem(ea) or "").upper()
            if mnemonic not in CALL_MNEMONICS:
                continue
            try:
                targets = [int(x) for x in idautils.CodeRefsFrom(ea, 0)]
            except Exception:
                targets = []
            target_infos = []
            for target in targets:
                info = function_info(target)
                if info:
                    callees.add(info["start"])
                    target_infos.append(info)
            sites.append((ea, mnemonic, safe_disasm(ea), target_infos))
    except Exception as exc:
        add(f"  CALLEE_ENUM_ERROR={type(exc).__name__}:{exc}")

    add(f"  DIRECT_CALLERS={len(callers)}")
    for ea in sorted(callers)[:MAX_CALL_ROWS]:
        add(f"    CALLER ea=0x{ea:X} name={safe_func_name(ea)}")
    if len(callers) > MAX_CALL_ROWS:
        add(f"  CALLERS_TRUNCATED shown={MAX_CALL_ROWS} total={len(callers)}")
    add(f"  DIRECT_CALLEE_FUNCTIONS={len(callees)}")
    for ea in sorted(callees)[:MAX_CALL_ROWS]:
        add(f"    CALLEE ea=0x{ea:X} name={safe_func_name(ea)}")
    if len(callees) > MAX_CALL_ROWS:
        add(f"  CALLEES_TRUNCATED shown={MAX_CALL_ROWS} total={len(callees)}")
    for ea, mnemonic, disasm, infos in sites[:MAX_CALL_ROWS]:
        target_text = ",".join(f"0x{x['start']:X}:{x['name']}" for x in infos) or "<indirect-or-unresolved>"
        add(f"  CALL_SITE ea=0x{ea:X} mnemonic={mnemonic} instruction={disasm} targets={target_text}")


def emit_decompilation(function):
    try:
        import ida_hexrays
        if not ida_hexrays.init_hexrays_plugin():
            add("  DECOMPILER_STATUS=UNAVAILABLE")
            return
        cfunc = ida_hexrays.decompile(function["start"])
        if cfunc is None:
            add("  DECOMPILER_STATUS=NO_PSEUDOCODE")
            return
        pseudo = str(cfunc)
        add("  DECOMPILER_STATUS=OK")
        add("  PSEUDOCODE_BEGIN")
        clipped = pseudo[:MAX_PSEUDOCODE_CHARS]
        for line in clipped.splitlines():
            add("    " + line)
        if len(pseudo) > MAX_PSEUDOCODE_CHARS:
            add(f"  PSEUDOCODE_TRUNCATED total_chars={len(pseudo)} shown={MAX_PSEUDOCODE_CHARS}")
        add("  PSEUDOCODE_END")
    except Exception as exc:
        add(f"  DECOMPILER_STATUS=ERROR:{type(exc).__name__}:{exc}")


def inspect_function(ea, role):
    function = function_info(ea)
    add("")
    if function is None:
        add(f"FUNCTION_TARGET role={role} ea=0x{ea:X} status=NOT_A_DEFINED_FUNCTION name={safe_name(ea)!r}")
        return
    add(
        f"FUNCTION_TARGET role={role} start=0x{function['start']:X} end=0x{function['end']:X} "
        f"size=0x{function['size']:X} name={function['name']!r}"
    )
    try:
        add(f"  FUNCTION_COMMENT={idc.get_func_cmt(function['start'], False)!r}")
        add(f"  REPEATABLE_COMMENT={idc.get_func_cmt(function['start'], True)!r}")
    except Exception:
        pass
    emit_full_disassembly(function)
    emit_call_graph(function)
    emit_decompilation(function)


def run():
    imagebase = int(ida_nalt.get_imagebase())
    add(f"ActualImageBase=0x{imagebase:X}")
    if imagebase != EXPECTED_IMAGEBASE:
        raise RuntimeError(f"Unexpected image base 0x{imagebase:X}; refusing all address-based inspection")
    input_identity()
    add(f"TARGET_FUNCTION_COUNT={len(TARGET_FUNCTIONS)}")
    for ea, role in TARGET_FUNCTIONS:
        inspect_function(ea, role)
    for ea, label in DATA_ANCHORS:
        emit_data_anchor(ea, label)
    add("")
    add("SUMMARY")
    add(f"FunctionsRequested={len(TARGET_FUNCTIONS)}")
    add(f"DataAnchorsRequested={len(DATA_ANCHORS)}")
    add("IDB_MODIFIED=NO")
    add("FUNCTION_RENAMES=0")
    add("COMMENTS_ADDED=0")
    add("BYTES_PATCHED=0")
    add("TYPE_INFO_CHANGED=NO")
    add("PROCESS_ATTACHED=NO")
    add("LIVE_MEMORY_READ=NO")
    add("GAME_MEMORY_WRITTEN=NO")
    add("FPropertyLayoutValidated=NO")
    add("TARGETED_REFLECTION_TRACE_STATUS=READ_ONLY_STATIC_IDA_SCAN_COMPLETE")


def main():
    try:
        run()
    except Exception as exc:
        add("TARGETED_REFLECTION_TRACE_STATUS=FAILED")
        add(f"REASON={type(exc).__name__}:{exc}")
        add("TRACEBACK:")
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

    report_text = "\n".join(REPORT) + "\n"
    try:
        OUTPUT.write_text(report_text, encoding="utf-8")
    except Exception as exc:
        report_text += f"\nREPORT_WRITE_ERROR={type(exc).__name__}:{exc}\n"
    print(report_text, end="")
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
    main()
