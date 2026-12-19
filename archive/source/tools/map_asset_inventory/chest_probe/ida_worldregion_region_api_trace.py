import subprocess
import traceback

import ida_bytes
import ida_funcs
import ida_hexrays
import ida_nalt
import idautils
import idc

OUTPUT = "/tmp/SilverPalace_WorldSubRegion_Region_API_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
MAX_INSTRUCTIONS = 520
MAX_PSEUDOCODE_CHARS = 18000
MAX_XREFS = 100
TARGETS = [
    (0x105F35ED8, "expected UDataTable row-struct accessor used by GetAllRows"),
    (0x107867A88, "GetSubRegionByPriority native implementation"),
    (0x1078689AC, "GetSubRegionsByRange native implementation"),
    (0x107868098, "GetCurrentSubRegionAverageGroundSurface native implementation"),
    (0x107868298, "GetCurrentWorldOceanHorizon native implementation"),
    (0x1078681EC, "GetWorldOceanHorizonByWorldID native implementation"),
    (0x1078846C4, "region-cache insertion helper called by OnWorldRegionConfigLoaded"),
    (0x106405DE0, "class accessor used to validate loaded WorldSubRegion asset"),
    (0x106405E90, "asset class metadata helper"),
    (0x106405EE0, "asset class metadata helper"),
    (0x106FB61C4, "loaded object resolution used by OnWorldRegionConfigLoaded"),
    (0x106FB99C0, "asset reference operation after loaded object resolution"),
    (0x1064068B0, "reflected Init thunk"),
    (0x1064069CC, "reflected OnWorldRegionConfigLoaded thunk"),
]
STRING_NAMES = [
    "aS_5047",
    "aQ_72",
    "aWorldsubregion_2",
    "aWorldsubregion",
    "aWorldsubregion_0",
]
lines = []


def add(value=""):
    lines.append(str(value))


def clean(value, limit=1200):
    try:
        text = str(value).replace("\r", " ").replace("\n", " ")
    except Exception:
        text = "<?>"
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[:limit] + "...<truncated>"
    return text


def owner(ea):
    try:
        func = ida_funcs.get_func(ea)
        if func is None:
            return None
        name = idc.get_func_name(func.start_ea) or ("sub_%X" % func.start_ea)
        return func.start_ea, func.end_ea, name
    except Exception:
        return None


def dump_xrefs(ea, label):
    add("")
    add("XREFS TO 0x%X | %s" % (ea, label))
    try:
        refs = list(idautils.XrefsTo(ea, 0))
    except Exception as exc:
        add("XREF_ERROR=" + clean(exc))
        refs = []
    add("XREF_COUNT=%d" % len(refs))
    for ref in refs[:MAX_XREFS]:
        ref_owner = owner(ref.frm)
        disasm = idc.generate_disasm_line(ref.frm, 0) or ""
        if ref_owner:
            add("  CODE 0x%X | OWNER=0x%X-0x%X %s | TYPE=%s | %s" % (
                ref.frm, ref_owner[0], ref_owner[1], clean(ref_owner[2], 160),
                clean(getattr(ref, "type", "?")), clean(disasm, 260)
            ))
        else:
            add("  DATA 0x%X | TYPE=%s | %s" % (
                ref.frm, clean(getattr(ref, "type", "?")), clean(disasm, 260)
            ))
    if len(refs) > MAX_XREFS:
        add("XREFS_OMITTED=%d" % (len(refs) - MAX_XREFS))
    try:
        callers = list(idautils.CodeRefsTo(ea, 0))
    except Exception:
        callers = []
    add("DIRECT_CODE_CALLERS=%d" % len(callers))
    for call_ea in callers[:MAX_XREFS]:
        call_owner = owner(call_ea)
        add("  CALL 0x%X | OWNER=%s | %s" % (
            call_ea,
            ("0x%X %s" % (call_owner[0], call_owner[2])) if call_owner else "none",
            clean(idc.generate_disasm_line(call_ea, 0) or "", 260)
        ))


def dump_function(ea, label):
    add("")
    add("=" * 104)
    add("TARGET 0x%X | %s" % (ea, label))
    func = owner(ea)
    if func is None:
        add("FUNCTION_NOT_DEFINED_AT_TARGET")
        dump_xrefs(ea, label)
        return
    start, end, name = func
    add("FUNCTION=0x%X-0x%X | %s | TARGET_OFFSET=0x%X" % (
        start, end, clean(name), ea - start
    ))
    add("DISASSEMBLY")
    cursor = start
    count = 0
    while cursor != idc.BADADDR and cursor < end and count < MAX_INSTRUCTIONS:
        instruction = idc.generate_disasm_line(cursor, 0) or ""
        if instruction:
            add("  0x%X  %s" % (cursor, clean(instruction, 300)))
            count += 1
        next_ea = idc.next_head(cursor, end)
        if next_ea == idc.BADADDR or next_ea <= cursor:
            break
        cursor = next_ea
    add("INSTRUCTIONS_PRINTED=%d" % count)
    if count >= MAX_INSTRUCTIONS:
        add("DISASSEMBLY_TRUNCATED=instruction limit")
    add("HEX-RAYS")
    try:
        pseudocode = str(ida_hexrays.decompile(start))
        if len(pseudocode) > MAX_PSEUDOCODE_CHARS:
            pseudocode = pseudocode[:MAX_PSEUDOCODE_CHARS] + "\n...<PSEUDOCODE_TRUNCATED>"
        add(pseudocode)
    except Exception as exc:
        add("DECOMPILATION_ERROR=" + clean(exc, 1000))
    dump_xrefs(ea, label)
    add("DIRECT_CALLEES_FROM_FUNCTION")
    call_count = 0
    cursor = start
    while cursor != idc.BADADDR and cursor < end:
        mnemonic = (idc.print_insn_mnem(cursor) or "").upper()
        if mnemonic in ("BL", "BLR"):
            target = idc.get_operand_value(cursor, 0)
            target_owner = owner(target) if target else None
            if target_owner:
                add("  0x%X -> 0x%X %s" % (
                    cursor, target_owner[0], clean(target_owner[2], 160)
                ))
            elif target:
                add("  0x%X -> 0x%X %s" % (
                    cursor, target, clean(idc.get_name(target) or "", 160)
                ))
            else:
                add("  0x%X -> indirect/unknown" % cursor)
            call_count += 1
        next_ea = idc.next_head(cursor, end)
        if next_ea == idc.BADADDR or next_ea <= cursor:
            break
        cursor = next_ea
    add("CALL_INSTRUCTIONS=%d" % call_count)


def dump_string_name(name):
    ea = idc.get_name_ea_simple(name)
    add("")
    add("STRING_NAME=%s | EA=%s" % (name, "0x%X" % ea if ea != idc.BADADDR else "NOT_FOUND"))
    if ea != idc.BADADDR:
        value = idc.get_strlit_contents(ea, -1, idc.STRTYPE_C)
        if isinstance(value, bytes):
            value = value.decode("utf-8", "replace")
        add("VALUE=%r" % clean(value, 400))
        dump_xrefs(ea, name)


def main():
    imagebase = ida_nalt.get_imagebase()
    add("SILVER PALACE WORLDSUBREGION REGION API TRACE")
    add("=" * 64)
    add("Database=" + clean(idc.get_root_filename(), 240))
    add("ImageBase=0x%X" % imagebase)
    add("ExpectedImageBase=0x%X" % EXPECTED_IMAGEBASE)
    add("Read-only IDA analysis. No renames, patches, function creation, process attachment, live memory reads, or game writes.")
    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORTED: unexpected image base")
        return
    for ea, label in TARGETS:
        dump_function(ea, label)
    for name in STRING_NAMES:
        dump_string_name(name)
    add("")
    add("FINAL NOTES")
    add("-----------")
    add("The common GetAllRows helper invokes the same expected-row-struct accessor in both callback and point-query paths.")
    add("The literal S/Q argument is also passed to the helper's diagnostic path; do not treat it as a row-struct declaration without further evidence.")
    add("Read-only analysis only.")
    add("END OF TRACE")


try:
    main()
except Exception:
    add("FATAL_ERROR")
    add(traceback.format_exc())

report = "\n".join(lines) + "\n"
with open(OUTPUT, "w", encoding="utf-8") as handle:
    handle.write(report)

copied = False
copy_error = None
try:
    subprocess.run(["/usr/bin/pbcopy"], input=report.encode("utf-8"), check=True)
    copied = True
except Exception as exc:
    copy_error = clean(exc, 500)

print("REPORT=" + OUTPUT)
print("REPORT_CHARS=%d" % len(report))
print("CLIPBOARD_COPIED=%s" % copied)
if copy_error:
    print("CLIPBOARD_ERROR=" + copy_error)
print(report)
