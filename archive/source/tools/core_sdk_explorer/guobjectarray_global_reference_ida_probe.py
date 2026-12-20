#!/usr/bin/env python3
import os
import subprocess
import traceback
from pathlib import Path

import ida_bytes
import ida_funcs
import ida_nalt
import idautils
import idc

EXPECTED_IMAGEBASE = 0x100000000
TARGET_EA = 0x10D535EB8
TARGET_SIZE = 0x20
TARGET_PAGE = TARGET_EA & ~0xFFF
FIELD_OFFSETS = (0x00, 0x08, 0x10, 0x14, 0x18, 0x1C)
MAX_PAGE_XREFS = 256
MAX_NAMES = 200
CONTEXT_BEFORE = 0x18
CONTEXT_AFTER = 0x20
OUTPUT = Path("/tmp/SilverPalace_GUObjectArray_Global_Reference_IDA_Probe.txt")

REPORT = [
    "SILVER PALACE GUOBJECTARRAY GLOBAL REFERENCE IDA PROBE",
    "======================================================",
    "Purpose: read-only inspection of IDA references/names around the preferred-image FChunkedFixedUObjectArray candidate.",
    "No IDA names, comments, types, bytes, instructions or database structures are modified.",
    f"ExpectedImageBase=0x{EXPECTED_IMAGEBASE:X}",
    f"TargetPreferredEA=0x{TARGET_EA:X}",
    f"TargetRuntimeCoreVA=0x{TARGET_EA + 0x4D0000:X}",
    f"TargetPageEA=0x{TARGET_PAGE:X}",
]


def add(line=""):
    REPORT.append(str(line))


def safe_name(ea):
    try:
        value = idc.get_name(ea)
        return value if value else "<unnamed>"
    except Exception:
        return "<name-error>"


def safe_type_name(type_code):
    try:
        return idautils.XrefTypeName(type_code)
    except Exception:
        return f"type_{type_code}"


def format_bytes(ea, size):
    try:
        raw = ida_bytes.get_bytes(ea, size)
    except Exception as exc:
        return f"ERROR:{type(exc).__name__}"
    if raw is None:
        return "UNAVAILABLE"
    return bytes(raw).hex()


def describe_function(ea):
    try:
        function = ida_funcs.get_func(ea)
    except Exception:
        function = None
    if function is None:
        return None
    try:
        name = ida_funcs.get_func_name(function.start_ea)
    except Exception:
        name = safe_name(function.start_ea)
    return function.start_ea, function.end_ea, name or "<unnamed>"


def emit_context(reference_ea):
    function = describe_function(reference_ea)
    if function:
        start, end, name = function
        add(f"  FUNCTION start=0x{start:X} end=0x{end:X} name={name}")
        left = max(start, reference_ea - CONTEXT_BEFORE)
        right = min(end, reference_ea + CONTEXT_AFTER)
    else:
        add("  FUNCTION=<none>")
        left = max(0, reference_ea - CONTEXT_BEFORE)
        right = reference_ea + CONTEXT_AFTER

    try:
        heads = list(idautils.Heads(left, right))
    except Exception:
        heads = []
    for ea in heads[:32]:
        try:
            text = idc.generate_disasm_line(ea, 0)
        except Exception:
            text = None
        if text:
            marker = "=>" if ea == reference_ea else "  "
            add(f"  {marker} 0x{ea:X}: {text}")


def collect_xrefs(ea):
    try:
        return list(idautils.XrefsTo(ea, 0))
    except Exception as exc:
        add(f"XREF_ENUM_ERROR ea=0x{ea:X} error={type(exc).__name__}:{exc}")
        return []


def emit_xrefs(label, ea, include_context):
    xrefs = collect_xrefs(ea)
    add(f"XREF_TARGET label={label} ea=0x{ea:X} count={len(xrefs)}")
    for xref in xrefs[:MAX_PAGE_XREFS]:
        frm = int(xref.frm)
        to = int(xref.to)
        type_code = int(xref.type)
        type_name = safe_type_name(type_code)
        try:
            is_code = bool(xref.iscode)
        except Exception:
            is_code = type_code >= 16
        add(
            f"  XREF from=0x{frm:X} to=0x{to:X} "
            f"type={type_code}:{type_name} iscode={int(is_code)} "
            f"sourceName={safe_name(frm)}"
        )
        if include_context:
            emit_context(frm)
    if len(xrefs) > MAX_PAGE_XREFS:
        add(f"  XREFS_TRUNCATED shown={MAX_PAGE_XREFS} total={len(xrefs)}")
    return xrefs


def run():
    imagebase = int(ida_nalt.get_imagebase())
    add(f"ActualImageBase=0x{imagebase:X}")
    if imagebase != EXPECTED_IMAGEBASE:
        raise RuntimeError(
            f"Unexpected IDA image base: expected 0x{EXPECTED_IMAGEBASE:X}, got 0x{imagebase:X}; refusing address queries"
        )

    segment_start = idc.get_segm_start(TARGET_EA)
    segment_end = idc.get_segm_end(TARGET_EA)
    segment_name = idc.get_segm_name(TARGET_EA)
    add(
        f"TARGET_SEGMENT name={segment_name or '<none>'} "
        f"start=0x{segment_start:X} end=0x{segment_end:X}"
    )
    if segment_start == idc.BADADDR or segment_end == idc.BADADDR:
        raise RuntimeError("Target EA is not inside a defined IDA segment")

    add(f"TargetName={safe_name(TARGET_EA)}")
    add(f"TargetBytes={format_bytes(TARGET_EA, TARGET_SIZE)}")
    add(f"TargetLoaded={int(ida_bytes.is_loaded(TARGET_EA))}")

    add("")
    add("FIELD NAMES AND BYTES")
    for offset in FIELD_OFFSETS:
        ea = TARGET_EA + offset
        add(
            f"FIELD offset=0x{offset:02X} ea=0x{ea:X} "
            f"name={safe_name(ea)} bytes={format_bytes(ea, min(4, TARGET_SIZE - offset))} "
            f"loaded={int(ida_bytes.is_loaded(ea))}"
        )

    add("")
    add("EXACT FIELD XREFS")
    exact_xrefs = []
    for offset in FIELD_OFFSETS:
        ea = TARGET_EA + offset
        refs = emit_xrefs(f"field_0x{offset:X}", ea, True)
        exact_xrefs.extend((int(ref.frm), int(ref.to), int(ref.type)) for ref in refs)

    add("")
    add("PAGE XREFS")
    page_xrefs = emit_xrefs("target_page", TARGET_PAGE, True)

    add("")
    add("RELATED EXISTING NAMES")
    matched_names = []
    needles = (
        "guobjectarray", "fuobjectarray", "fchunkedfixeduobjectarray",
        "objobjects", "objectarray", "gobjects", "objavailablelist",
        "preallocatedobjects", "numchunks", "numelements",
    )
    try:
        all_names = idautils.Names()
        for ea, name in all_names:
            lowered = str(name).lower()
            if any(needle in lowered for needle in needles):
                matched_names.append((int(ea), str(name)))
    except Exception as exc:
        add(f"NAME_ENUM_ERROR={type(exc).__name__}:{exc}")
        matched_names = []

    add(f"RelatedNameCount={len(matched_names)}")
    for ea, name in matched_names[:MAX_NAMES]:
        add(f"  NAME ea=0x{ea:X} name={name}")
    if len(matched_names) > MAX_NAMES:
        add(f"  NAMES_TRUNCATED shown={MAX_NAMES} total={len(matched_names)}")

    add("")
    add("SUMMARY")
    add(f"ExactFieldXrefCount={len(exact_xrefs)}")
    add(f"PageXrefCount={len(page_xrefs)}")
    add(f"RelatedNameCount={len(matched_names)}")
    add("IDB_MODIFIED=NO")
    add("FUNCTION_RENAMES=0")
    add("COMMENTS_ADDED=0")
    add("BYTES_PATCHED=0")
    add("TYPE_INFO_CHANGED=NO")
    add("PROCESS_ATTACHED=NO")
    add("LIVE_MEMORY_READ=NO")
    add("GUOBJECTARRAY_GLOBAL_REFERENCE_STATUS=READ_ONLY_XREF_SCAN_COMPLETE")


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
