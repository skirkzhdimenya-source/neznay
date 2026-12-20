import subprocess
import traceback

import ida_bytes
import ida_funcs
import ida_hexrays
import ida_nalt
import idautils
import idc

OUTPUT = "/tmp/SilverPalace_WorldSubRegion_Asset_Load_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
MAX_INSTRUCTIONS = 700
MAX_PSEUDOCODE_CHARS = 24000
MAX_XREFS = 160
TARGETS = [
    (0x107867590, "WorldSubRegion callback created during subsystem initialization"),
    (0x107868670, "UDataTable row enumeration helper used by QueryMapIDByWorldPosition"),
    (0x107866E30, "source-row to cached query-record materializer"),
    (0x106405EE8, "metadata accessor associated with WorldSubRegionDataMap"),
    (0x106262A10, "metadata accessor associated with WorldSubRegionSystemDataAsset"),
    (0x106406308, "GetCurrentSubRegionAverageGroundSurface reflected method"),
    (0x1064063F4, "GetCurrentWorldOceanHorizon reflected method"),
    (0x1064064D4, "GetCurSubRegionID reflected method"),
    (0x106406534, "GetSubRegionByPriority reflected method"),
    (0x106406610, "GetSubRegionsByRange reflected method"),
    (0x106406784, "GetWorldOceanHorizonByWorldID reflected method"),
]
STRINGS = [
    (0x10A40005A, "OnWorldRegionConfigLoaded"),
    (0x10A40008E, "TryUpdateCurrentSubRegion"),
    (0x10A4000AF, "UpdateSubRegionInstanceState"),
    (0x10A400010, "GetSubRegionByPriority"),
    (0x10A400027, "GetSubRegionsByRange"),
    (0x10A40003C, "GetWorldOceanHorizonByWorldID"),
    (0x10A4000CC, "WorldSubRegionSystemDataAsset"),
    (0x10A4000EA, "WorldSubRegionDataMap"),
]
METADATA_BASE = 0x10C66A698
METADATA_SIZE = 0x180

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
        add("XREF_ENUMERATION_ERROR=" + clean(exc))
        refs = []
    add("XREF_COUNT=%d" % len(refs))
    for ref in refs[:MAX_XREFS]:
        ref_owner = owner(ref.frm)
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
        call_owner = owner(call_ea)
        add("  CALL 0x%X | OWNER=%s | %s" % (
            call_ea,
            ("0x%X %s" % (call_owner[0], call_owner[2])) if call_owner else "none",
            clean(idc.generate_disasm_line(call_ea, 0) or "", 300)
        ))


def dump_function(ea, label):
    add("")
    add("=" * 108)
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


def dump_metadata():
    add("")
    add("=" * 108)
    add("REFLECTED METADATA WINDOW")
    add("BASE=0x%X SIZE=0x%X" % (METADATA_BASE, METADATA_SIZE))
    for offset in range(0, METADATA_SIZE, 8):
        ea = METADATA_BASE + offset
        value = ida_bytes.get_qword(ea)
        name = idc.get_name(value) if value else ""
        string = None
        if value:
            try:
                raw = idc.get_strlit_contents(value, -1, idc.STRTYPE_C)
                if isinstance(raw, bytes):
                    string = raw.decode("utf-8", "replace")
                elif raw:
                    string = str(raw)
            except Exception:
                pass
        func = owner(value) if value else None
        details = []
        if name:
            details.append("name=" + clean(name, 180))
        if func:
            details.append("func=0x%X-0x%X %s" % (
                func[0], func[1], clean(func[2], 180)
            ))
        if string:
            details.append("string=%r" % clean(string, 220))
        add("  +0x%03X [0x%X] = 0x%016X | %s" % (
            offset, ea, value, "; ".join(details) if details else "unresolved"
        ))


def main():
    imagebase = ida_nalt.get_imagebase()
    add("SILVER PALACE WORLDSUBREGION ASSET LOAD TRACE")
    add("=" * 64)
    add("Database=" + clean(idc.get_root_filename(), 240))
    add("ImageBase=0x%X" % imagebase)
    add("ExpectedImageBase=0x%X" % EXPECTED_IMAGEBASE)
    add("Read-only IDA analysis. No renames, patches, function creation, process attachment, live memory reads, or game writes.")
    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORTED: unexpected image base")
        return

    dump_metadata()
    for ea, label in TARGETS:
        dump_function(ea, label)
    for ea, label in STRINGS:
        dump_xrefs(ea, label)

    add("")
    add("FINAL NOTES")
    add("-----------")
    add("The target strings identify reflected methods and data-property metadata only.")
    add("Function bodies and xrefs are printed separately; do not infer source asset filenames from property names alone.")
    add("The report is read-only and does not change IDA database state.")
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
