#!/usr/bin/env python3
import subprocess
import traceback
from collections import Counter
from pathlib import Path

import ida_bytes
import ida_funcs
import ida_nalt
import idautils
import idc

EXPECTED_IMAGEBASE = 0x100000000
ARRAY_EA = 0x10D535EB8
EXTENSION_WORD_EA = 0x10D535F20
DATA_TARGETS = (("objects_array", ARRAY_EA), ("extension_word_plus_68", EXTENSION_WORD_EA))
FUNCTIONS = (
    ("extension_reader_A", 0x1012E07AC),
    ("extension_reader_B", 0x10131D5D8),
    ("extension_reader_C", 0x106C6D50C),
    ("array_capacity_path_A", 0x10132D628),
    ("array_capacity_path_B", 0x10132D704),
)
CALL_MNEMONICS = {"bl", "blr", "blraa", "blrab", "blraaz", "blrabz"}
TAIL_MNEMONICS = {"b", "br"}
MAX_XREFS = 256
MAX_CALL_EDGES = 256
OUTPUT = Path("/tmp/SilverPalace_GUObjectArray_Plus68_Accessor_IDA_Probe.txt")
REPORT = [
    "SILVER PALACE GUOBJECTARRAY +0x68 ACCESSOR IDA PROBE",
    "===================================================",
    "Purpose: trace the three remaining +0x68 readers and direct callers/callees of the two capacity paths.",
    "Mode: static IDA database only; no process attach, live-memory read, game write, patch or IDB modification.",
    f"ExpectedImageBase=0x{EXPECTED_IMAGEBASE:X}",
    f"ObjectsArrayPreferredEA=0x{ARRAY_EA:X}",
    f"ExtensionWordPreferredEA=0x{EXTENSION_WORD_EA:X}",
]


def add(line=""):
    REPORT.append(str(line))


def safe_name(ea):
    try:
        name = idc.get_name(ea)
        return name if name else "<unnamed>"
    except Exception:
        return "<name-error>"


def disasm(ea):
    try:
        return idc.generate_disasm_line(ea, 0) or "<no-disassembly>"
    except Exception as exc:
        return f"<disassembly-error:{type(exc).__name__}:{exc}>"


def get_function(ea):
    return ida_funcs.get_func(ea)


def function_label(ea):
    function = get_function(ea)
    if function is None:
        return "<no-function>"
    name = idc.get_func_name(function.start_ea) or "<unnamed>"
    return f"0x{function.start_ea:X}:{name}"


def emit_xrefs(label, ea):
    add("")
    try:
        xrefs = list(idautils.XrefsTo(ea, 0))
    except Exception as exc:
        add(f"XREF_TARGET label={label} ea=0x{ea:X} STATUS=ERROR error={type(exc).__name__}:{exc}")
        return
    add(f"XREF_TARGET label={label} ea=0x{ea:X} count={len(xrefs)}")
    for xref in xrefs[:MAX_XREFS]:
        frm = int(xref.frm)
        add(
            f"  XREF from=0x{frm:X} type={idautils.XrefTypeName(int(xref.type))} "
            f"sourceFunction={function_label(frm)} instruction={disasm(frm)}"
        )
    if len(xrefs) > MAX_XREFS:
        add(f"  XREFS_TRUNCATED shown={MAX_XREFS} total={len(xrefs)}")


def emit_function(label, ea):
    add("")
    add(f"FUNCTION_DUMP label={label} requestedEA=0x{ea:X}")
    function = get_function(ea)
    if function is None:
        add("  STATUS=NO_FUNCTION")
        return
    name = idc.get_func_name(function.start_ea) or "<unnamed>"
    add(f"  start=0x{function.start_ea:X} end=0x{function.end_ea:X} size=0x{function.end_ea-function.start_ea:X} name={name}")
    try:
        comment = idc.get_func_cmt(function.start_ea, False)
        repeatable = idc.get_func_cmt(function.start_ea, True)
    except Exception as exc:
        comment = f"<error:{type(exc).__name__}:{exc}>"
        repeatable = comment
    add(f"  comment={comment!r}")
    add(f"  repeatableComment={repeatable!r}")
    count = 0
    for head in idautils.Heads(function.start_ea, function.end_ea):
        line = disasm(head)
        if line and not line.startswith("<no-disassembly>"):
            add(f"  0x{head:X}: {line}")
            count += 1
    add(f"  DisassemblyLines={count}")


def emit_pseudocode(label, ea):
    add("")
    add(f"PSEUDOCODE label={label} requestedEA=0x{ea:X}")
    try:
        import ida_hexrays
        if not ida_hexrays.init_hexrays_plugin():
            add("  STATUS=HEX-RAYS-UNAVAILABLE")
            return
        cfunc = ida_hexrays.decompile(ea)
        if cfunc is None:
            add("  STATUS=DECOMPILE_RETURNED_NONE")
            return
        pseudocode = str(cfunc).splitlines()
        for line in pseudocode:
            add("  " + line)
        add(f"  PseudocodeLines={len(pseudocode)}")
    except Exception as exc:
        add(f"  STATUS=ERROR error={type(exc).__name__}:{exc}")


def emit_call_graph(label, ea):
    add("")
    add(f"CALL_GRAPH label={label} requestedEA=0x{ea:X}")
    function = get_function(ea)
    if function is None:
        add("  STATUS=NO_FUNCTION")
        return
    start = function.start_ea
    name = idc.get_func_name(start) or "<unnamed>"
    add(f"  FUNCTION=0x{start:X}:{name} range=0x{start:X}..0x{function.end_ea:X}")
    callers = []
    try:
        for xref in idautils.CodeRefsTo(start, 0):
            source = int(xref)
            mnemonic = (idc.print_insn_mnem(source) or "").lower()
            if mnemonic in CALL_MNEMONICS:
                callers.append((source, mnemonic, function_label(source)))
    except Exception as exc:
        add(f"  CALLER_SCAN_ERROR={type(exc).__name__}:{exc}")
    add(f"  DIRECT_CALLER_COUNT={len(callers)}")
    for source, mnemonic, source_function in callers[:MAX_CALL_EDGES]:
        add(f"    CALLER site=0x{source:X} mnemonic={mnemonic} function={source_function} instruction={disasm(source)}")
    if len(callers) > MAX_CALL_EDGES:
        add(f"    CALLERS_TRUNCATED shown={MAX_CALL_EDGES} total={len(callers)}")
    edges = []
    tail_edges = []
    try:
        for head in idautils.Heads(function.start_ea, function.end_ea):
            mnemonic = (idc.print_insn_mnem(head) or "").lower()
            if mnemonic not in CALL_MNEMONICS and mnemonic not in TAIL_MNEMONICS:
                continue
            for target in idautils.CodeRefsFrom(head, 0):
                target = int(target)
                target_function = get_function(target)
                if target_function is None or target_function.start_ea == function.start_ea:
                    continue
                target_name = idc.get_func_name(target_function.start_ea) or "<unnamed>"
                row = (int(head), mnemonic, int(target_function.start_ea), target_name, disasm(head))
                if mnemonic in CALL_MNEMONICS:
                    edges.append(row)
                else:
                    tail_edges.append(row)
    except Exception as exc:
        add(f"  CALLEE_SCAN_ERROR={type(exc).__name__}:{exc}")
    edge_counts = Counter((row[2], row[3]) for row in edges)
    add(f"  DIRECT_CALLEE_EDGE_COUNT={len(edges)} DISTINCT_TARGETS={len(edge_counts)}")
    for target, count in sorted(edge_counts.items(), key=lambda item: (item[0][1], item[0][0])):
        add(f"    CALLEE_TARGET ea=0x{target[0]:X} name={target[1]} callSites={count}")
    for site, mnemonic, target_ea, target_name, instruction in edges[:MAX_CALL_EDGES]:
        add(f"    CALLEE_SITE site=0x{site:X} mnemonic={mnemonic} target=0x{target_ea:X}:{target_name} instruction={instruction}")
    if len(edges) > MAX_CALL_EDGES:
        add(f"    CALLEE_SITES_TRUNCATED shown={MAX_CALL_EDGES} total={len(edges)}")
    add(f"  TAIL_BRANCH_EDGE_COUNT={len(tail_edges)}")
    for site, mnemonic, target_ea, target_name, instruction in tail_edges[:MAX_CALL_EDGES]:
        add(f"    TAIL_EDGE site=0x{site:X} mnemonic={mnemonic} target=0x{target_ea:X}:{target_name} instruction={instruction}")
    if len(tail_edges) > MAX_CALL_EDGES:
        add(f"    TAIL_EDGES_TRUNCATED shown={MAX_CALL_EDGES} total={len(tail_edges)}")


def run():
    imagebase = int(ida_nalt.get_imagebase())
    add(f"ActualImageBase=0x{imagebase:X}")
    if imagebase != EXPECTED_IMAGEBASE:
        raise RuntimeError(f"Unexpected image base 0x{imagebase:X}; refusing all address queries")
    add("")
    add("DATA TARGETS")
    for label, ea in DATA_TARGETS:
        try:
            seg_start = idc.get_segm_start(ea)
            seg_end = idc.get_segm_end(ea)
            seg_name = idc.get_segm_name(ea) or "<none>"
            loaded = int(ida_bytes.is_loaded(ea))
            raw = ida_bytes.get_bytes(ea, 8)
            raw_hex = "UNAVAILABLE" if raw is None else bytes(raw).hex()
            add(f"DATA label={label} ea=0x{ea:X} name={safe_name(ea)} segment={seg_name} range=0x{seg_start:X}..0x{seg_end:X} loaded={loaded} bytes={raw_hex}")
        except Exception as exc:
            add(f"DATA label={label} ea=0x{ea:X} STATUS=ERROR error={type(exc).__name__}:{exc}")
    add("")
    add("EXACT DATA XREFS")
    for label, ea in DATA_TARGETS:
        emit_xrefs(label, ea)
    add("")
    add("REMAINING EXTENSION READERS AND CAPACITY FUNCTIONS")
    for label, ea in FUNCTIONS:
        emit_function(label, ea)
        emit_pseudocode(label, ea)
    add("")
    add("CALL GRAPH FOR CAPACITY FUNCTIONS")
    for label, ea in FUNCTIONS[-2:]:
        emit_call_graph(label, ea)
    add("")
    add("SUMMARY")
    add(f"SelectedFunctionCount={len(FUNCTIONS)}")
    add(f"DataTargetCount={len(DATA_TARGETS)}")
    add("RENAME_DELTA_COUNT=0 (no semantic role is assumed before this trace)")
    add("IDB_MODIFIED=NO")
    add("FUNCTION_RENAMES=0")
    add("COMMENTS_ADDED=0")
    add("BYTES_PATCHED=0")
    add("TYPE_INFO_CHANGED=NO")
    add("PROCESS_ATTACHED=NO")
    add("LIVE_MEMORY_READ=NO")
    add("PLUS68_ACCESSOR_TRACE_STATUS=READ_ONLY")


def main():
    try:
        run()
    except Exception as exc:
        add("STATUS=FAILED")
        add(f"REASON={type(exc).__name__}: {exc}")
        add("TRACEBACK:")
        add(traceback.format_exc().rstrip())
        add("IDB_MODIFIED=NO")
        add("FUNCTION_RENAMES=0")
        add("COMMENTS_ADDED=0")
        add("BYTES_PATCHED=0")
        add("TYPE_INFO_CHANGED=NO")
        add("PROCESS_ATTACHED=NO")
        add("LIVE_MEMORY_READ=NO")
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
