import subprocess
import traceback

import ida_funcs
import ida_hexrays
import ida_nalt
import idautils
import idc

OUTPUT = "/tmp/SilverPalace_WorldRegion_QueryRecord_Layout_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
MAX_INSTRUCTIONS = 700
MAX_PSEUDOCODE_CHARS = 26000
MAX_XREFS = 180
TARGETS = [
    (0x107868670, "record/config reader called with format tag Q"),
    (0x107866E30, "record materialization/copy helper inside map-region query"),
    (0x107884108, "hash/index lookup helper used by map-region query"),
    (0x107884610, "dynamic array growth helper used for 0x58-byte query records"),
    (0x107868348, "complete QueryMapIDByWorldPosition implementation"),
    (0x10786715C, "WorldSubRegionSystem initialization and data loading"),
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


def get_owner(ea):
    try:
        func = ida_funcs.get_func(ea)
        if func is None:
            return None
        name = idc.get_func_name(func.start_ea) or ("sub_%X" % func.start_ea)
        return func.start_ea, func.end_ea, name
    except Exception:
        return None


def dump_xrefs(ea):
    add("")
    add("XREFS TO 0x%X" % ea)
    try:
        refs = list(idautils.XrefsTo(ea, 0))
    except Exception as exc:
        add("XREF_ENUMERATION_ERROR=" + clean(exc))
        refs = []
    add("XREF_COUNT=%d" % len(refs))
    for ref in refs[:MAX_XREFS]:
        ref_owner = get_owner(ref.frm)
        disasm = idc.generate_disasm_line(ref.frm, 0) or ""
        if ref_owner:
            add("  CODE 0x%X | OWNER=0x%X-0x%X %s | TYPE=%s | %s" % (
                ref.frm, ref_owner[0], ref_owner[1], clean(ref_owner[2], 180),
                clean(getattr(ref, "type", "?")), clean(disasm, 300)
            ))
        else:
            add("  DATA 0x%X | TYPE=%s | %s" % (
                ref.frm, clean(getattr(ref, "type", "?")), clean(disasm, 300)
            ))
    if len(refs) > MAX_XREFS:
        add("XREFS_OMITTED=%d" % (len(refs) - MAX_XREFS))

    try:
        callers = list(idautils.CodeRefsTo(ea, 0))
    except Exception:
        callers = []
    add("DIRECT_CODE_CALLERS=%d" % len(callers))
    for call_ea in callers[:MAX_XREFS]:
        caller = get_owner(call_ea)
        add("  CALL 0x%X | OWNER=%s | %s" % (
            call_ea,
            ("0x%X %s" % (caller[0], caller[2])) if caller else "none",
            clean(idc.generate_disasm_line(call_ea, 0) or "", 300)
        ))


def dump_function(ea, label):
    add("")
    add("=" * 108)
    add("TARGET 0x%X | %s" % (ea, label))
    func = get_owner(ea)
    if func is None:
        add("FUNCTION_NOT_DEFINED_AT_TARGET")
        dump_xrefs(ea)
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
            add("  0x%X  %s" % (cursor, clean(instruction, 320)))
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
        add("DECOMPILATION_ERROR=" + clean(exc, 1200))

    dump_xrefs(ea)

    add("DIRECT_CALLEES_FROM_FUNCTION")
    call_count = 0
    cursor = start
    while cursor != idc.BADADDR and cursor < end:
        mnemonic = (idc.print_insn_mnem(cursor) or "").upper()
        if mnemonic in ("BL", "BLR"):
            target = idc.get_operand_value(cursor, 0)
            target_owner = get_owner(target) if target else None
            if target_owner:
                add("  0x%X -> 0x%X %s" % (
                    cursor, target_owner[0], clean(target_owner[2], 180)
                ))
            elif target:
                add("  0x%X -> 0x%X %s" % (
                    cursor, target, clean(idc.get_name(target) or "", 180)
                ))
            else:
                add("  0x%X -> indirect/unknown" % cursor)
            call_count += 1
        next_ea = idc.next_head(cursor, end)
        if next_ea == idc.BADADDR or next_ea <= cursor:
            break
        cursor = next_ea
    add("CALL_INSTRUCTIONS=%d" % call_count)


def main():
    imagebase = ida_nalt.get_imagebase()
    add("SILVER PALACE WORLDSUBREGION QUERY RECORD LAYOUT TRACE")
    add("=" * 66)
    add("Database=" + clean(idc.get_root_filename(), 240))
    add("ImageBase=0x%X" % imagebase)
    add("ExpectedImageBase=0x%X" % EXPECTED_IMAGEBASE)
    add("Read-only IDA analysis. No renames, patches, function creation, process attachment, live memory reads, or game writes.")
    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORTED: unexpected image base")
        return

    for ea, label in TARGETS:
        dump_function(ea, label)

    add("")
    add("KNOWN FIELD ACCESS PATTERN FROM QUERY FUNCTION")
    add("------------------------------------------------")
    add("Query record array stride observed in sub_107868348: 0x58 bytes.")
    add("Outer record accesses observed at offsets +0x00, +0x08, +0x10, +0x18, +0x20, +0x30, +0x38, +0x48, +0x54.")
    add("Nested region-box array stride observed: 0x38 bytes (seven 8-byte values).")
    add("Outer bounds checked by query: X against +0x18/+0x30, Y against +0x20/+0x38.")
    add("Nested bounds checked: X against nested +0x00/+0x18, Y against nested +0x08/+0x20.")
    add("The numeric meaning and source serialization of these fields remain to be verified.")
    add("")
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
