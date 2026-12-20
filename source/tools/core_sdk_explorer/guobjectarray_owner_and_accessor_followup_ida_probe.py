#!/usr/bin/env python3
import subprocess
import sys
import traceback
from pathlib import Path

import ida_bytes
import ida_funcs
import ida_nalt
import idautils
import idc

EXPECTED_IMAGEBASE = 0x100000000
ARRAY_EA = 0x10D535EB8
ANCHOR_EA = 0x10D535EA8
EXTENSION_WORD_EA = 0x10D535F20
NEARBY_EAS = (
    ("anchor", ANCHOR_EA),
    ("array_objects", ARRAY_EA),
    ("preallocated", ARRAY_EA + 0x08),
    ("max_elements", ARRAY_EA + 0x10),
    ("num_elements", ARRAY_EA + 0x14),
    ("max_chunks", ARRAY_EA + 0x18),
    ("num_chunks", ARRAY_EA + 0x1C),
    ("extension_word_candidate", EXTENSION_WORD_EA),
    ("extension_word_next", EXTENSION_WORD_EA + 4),
)
FUNCTIONS = (
    ("item_lookup_flag_path_A", 0x1011F8D50),
    ("item_lookup_flag_path_B", 0x1011F9458),
    ("item_lookup_flag_path_C", 0x1011F9664),
    ("item_lookup_flag_path_D", 0x1011FB25C),
    ("array_capacity_path_A", 0x10132D628),
    ("array_capacity_path_B", 0x10132D704),
)
MAX_XREFS_PER_TARGET = 256
OUTPUT = Path("/tmp/SilverPalace_GUObjectArray_Owner_And_Accessor_Followup_IDA_Probe.txt")

REPORT = [
    "SILVER PALACE GUOBJECTARRAY OWNER AND ACCESSOR FOLLOW-UP IDA PROBE",
    "=================================================================",
    "Purpose: read-only follow-up on array anchor, +0x68 adjacent word, and selected code paths.",
    "No IDA names, comments, types, bytes, instructions, structures or database metadata are modified.",
    f"ExpectedImageBase=0x{EXPECTED_IMAGEBASE:X}",
    f"ArrayPreferredEA=0x{ARRAY_EA:X}",
    f"AnchorPreferredEA=0x{ANCHOR_EA:X}",
    f"ExtensionWordCandidateEA=0x{EXTENSION_WORD_EA:X}",
]


def add(line=""):
    REPORT.append(str(line))


def safe_name(ea):
    try:
        value = idc.get_name(ea)
        return value if value else "<unnamed>"
    except Exception:
        return "<name-error>"


def bytes_hex(ea, size):
    try:
        raw = ida_bytes.get_bytes(ea, size)
    except Exception as exc:
        return f"ERROR:{type(exc).__name__}"
    return "UNAVAILABLE" if raw is None else bytes(raw).hex()


def segment_info(ea):
    try:
        start = idc.get_segm_start(ea)
        end = idc.get_segm_end(ea)
        name = idc.get_segm_name(ea) or "<none>"
        loaded = int(ida_bytes.is_loaded(ea))
        return f"segment={name} start=0x{start:X} end=0x{end:X} loaded={loaded}"
    except Exception as exc:
        return f"segment-info-error={type(exc).__name__}:{exc}"


def function_for(ea):
    function = ida_funcs.get_func(ea)
    if function is None:
        return None
    name = idc.get_func_name(function.start_ea) or "<unnamed>"
    return function, name


def emit_xrefs(label, ea):
    try:
        xrefs = list(idautils.XrefsTo(ea, 0))
    except Exception as exc:
        add(f"XREF_TARGET label={label} ea=0x{ea:X} status=ERROR error={type(exc).__name__}:{exc}")
        return
    add(f"XREF_TARGET label={label} ea=0x{ea:X} count={len(xrefs)}")
    for xref in xrefs[:MAX_XREFS_PER_TARGET]:
        frm = int(xref.frm)
        try:
            kind = idautils.XrefTypeName(int(xref.type))
        except Exception:
            kind = str(int(xref.type))
        fn = function_for(frm)
        if fn:
            function, name = fn
            owner = f"function=0x{function.start_ea:X}..0x{function.end_ea:X}:{name}"
        else:
            owner = "function=<none>"
        try:
            line = idc.generate_disasm_line(frm, 0) or "<no-disassembly>"
        except Exception:
            line = "<disassembly-error>"
        add(
            f"  XREF from=0x{frm:X} type={kind} sourceName={safe_name(frm)} "
            f"{owner} instruction={line}"
        )
    if len(xrefs) > MAX_XREFS_PER_TARGET:
        add(f"  XREFS_TRUNCATED shown={MAX_XREFS_PER_TARGET} total={len(xrefs)}")


def emit_function(label, ea):
    add("")
    add(f"FUNCTION_DUMP label={label} requestedEA=0x{ea:X}")
    found = function_for(ea)
    if found is None:
        add("  STATUS=NO_FUNCTION")
        return
    function, name = found
    add(f"  start=0x{function.start_ea:X} end=0x{function.end_ea:X} size=0x{function.end_ea-function.start_ea:X} name={name}")
    try:
        cmt = idc.get_func_cmt(function.start_ea, False)
    except Exception:
        cmt = None
    try:
        repeatable = idc.get_func_cmt(function.start_ea, True)
    except Exception:
        repeatable = None
    add(f"  comment={cmt!r}")
    add(f"  repeatableComment={repeatable!r}")
    count = 0
    for head in idautils.Heads(function.start_ea, function.end_ea):
        try:
            disasm = idc.generate_disasm_line(head, 0)
        except Exception:
            disasm = None
        if disasm:
            add(f"  0x{head:X}: {disasm}")
            count += 1
    add(f"  DisassemblyLines={count}")


def run():
    imagebase = int(ida_nalt.get_imagebase())
    add(f"ActualImageBase=0x{imagebase:X}")
    if imagebase != EXPECTED_IMAGEBASE:
        raise RuntimeError(f"Unexpected image base 0x{imagebase:X}; refusing all address queries")

    add("")
    add("NEARBY DATA ITEMS")
    for label, ea in NEARBY_EAS:
        add(
            f"DATA label={label} ea=0x{ea:X} name={safe_name(ea)} "
            f"{segment_info(ea)} bytes={bytes_hex(ea, 8)}"
        )

    add("")
    add("EXACT XREFS")
    for label, ea in NEARBY_EAS:
        emit_xrefs(label, ea)

    add("")
    add("SELECTED FUNCTION DISASSEMBLY")
    for label, ea in FUNCTIONS:
        emit_function(label, ea)

    add("")
    add("SUMMARY")
    add(f"SelectedFunctionCount={len(FUNCTIONS)}")
    add(f"ExactDataTargetCount={len(NEARBY_EAS)}")
    add("IDB_MODIFIED=NO")
    add("FUNCTION_RENAMES=0")
    add("COMMENTS_ADDED=0")
    add("BYTES_PATCHED=0")
    add("TYPE_INFO_CHANGED=NO")
    add("PROCESS_ATTACHED=NO")
    add("LIVE_MEMORY_READ=NO")
    add("GUOBJECTARRAY_OWNER_FOLLOWUP_STATUS=READ_ONLY_TRACE_COMPLETE")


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

    text = "\n".join(REPORT) + "\n"
    try:
        OUTPUT.write_text(text, encoding="utf-8")
    except Exception as exc:
        text += f"\nREPORT_WRITE_ERROR={type(exc).__name__}:{exc}\n"
    print(text, end="")
    try:
        result = subprocess.run(
            ["/usr/bin/pbcopy"],
            input=text,
            text=True,
            capture_output=True,
            check=False,
        )
        print(f"CLIPBOARD_STATUS=EXIT_{result.returncode}")
    except Exception as exc:
        print(f"CLIPBOARD_STATUS=ERROR_{type(exc).__name__}")


if __name__ == "__main__":
    main()
