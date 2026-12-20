import subprocess
import traceback

import ida_bytes
import ida_funcs
import ida_hexrays
import ida_nalt
import idautils
import idc

OUTPUT = "/tmp/SilverPalace_WorldRegion_QueryMapIDByWorldPosition_Impl_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
MAX_INSTRUCTIONS = 520
MAX_PSEUDOCODE_CHARS = 22000
MAX_XREFS = 160
TARGETS = [
    (0x106406A24, "QueryMapIDByWorldPosition reflected execution thunk"),
    (0x107868348, "direct native call target of QueryMapIDByWorldPosition thunk"),
    (0x107867FBC, "comparison target used by UpdateSubRegionInstanceState thunk"),
    (0x10786715C, "USPWorldSubRegionSystem Init implementation for class context"),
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


def read_string(ea):
    try:
        raw = idc.get_strlit_contents(ea, -1, idc.STRTYPE_C)
        if isinstance(raw, bytes):
            return raw.decode("utf-8", "replace")
        if raw:
            return str(raw)
    except Exception:
        pass
    return None


def describe_pointer(value):
    if value == 0:
        return "NULL"
    if value < 0x100000000:
        return "small scalar"
    result = []
    try:
        if ida_bytes.is_loaded(value):
            name = idc.get_name(value)
            if name:
                result.append("name=" + clean(name, 160))
            func = owner(value)
            if func:
                result.append("func=0x%X-0x%X %s" % (
                    func[0], func[1], clean(func[2], 160)
                ))
            string = read_string(value)
            if string:
                result.append("string=%r" % clean(string, 180))
    except Exception:
        pass
    return "; ".join(result) if result else "unresolved pointer"


def dump_xrefs(ea):
    add("")
    add("XREFS TO 0x%X" % ea)
    try:
        refs = list(idautils.XrefsTo(ea, 0))
    except Exception as exc:
        add("XREF_ERROR=" + clean(exc))
        return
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
    if func:
        start, end, name = func
        add("FUNCTION=0x%X-0x%X | %s | TARGET_OFFSET=0x%X" % (
            start, end, clean(name), ea - start
        ))
        dump_start = start
        dump_end = end
    else:
        add("FUNCTION=NOT_DEFINED_AT_TARGET")
        dump_start = ea
        dump_end = ea + 0x600

    add("DISASSEMBLY")
    cursor = dump_start
    count = 0
    while cursor != idc.BADADDR and cursor < dump_end and count < MAX_INSTRUCTIONS:
        text = idc.generate_disasm_line(cursor, 0) or ""
        if text:
            add("  0x%X  %s" % (cursor, clean(text, 300)))
            count += 1
        next_ea = idc.next_head(cursor, dump_end)
        if next_ea == idc.BADADDR or next_ea <= cursor:
            break
        if not func and count > 4 and idc.print_insn_mnem(cursor).upper() in ("RET", "BRK"):
            break
        cursor = next_ea
    add("INSTRUCTIONS_PRINTED=%d" % count)
    if count >= MAX_INSTRUCTIONS:
        add("DISASSEMBLY_TRUNCATED=instruction limit")

    if func:
        add("HEX-RAYS")
        try:
            pseudocode = str(ida_hexrays.decompile(func[0]))
            if len(pseudocode) > MAX_PSEUDOCODE_CHARS:
                pseudocode = pseudocode[:MAX_PSEUDOCODE_CHARS] + "\n...<PSEUDOCODE_TRUNCATED>"
            add(pseudocode)
        except Exception as exc:
            add("DECOMPILATION_ERROR=" + clean(exc, 1000))
    else:
        add("HEX-RAYS=SKIPPED_NO_FUNCTION")

    dump_xrefs(ea)


def dump_metadata():
    add("")
    add("=" * 104)
    add("REFLECTED METADATA WINDOW")
    add("BASE=0x%X SIZE=0x%X" % (METADATA_BASE, METADATA_SIZE))
    for offset in range(0, METADATA_SIZE, 8):
        ea = METADATA_BASE + offset
        try:
            value = ida_bytes.get_qword(ea)
        except Exception:
            value = 0
        add("  +0x%03X [0x%X] = 0x%016X | %s" % (
            offset, ea, value, describe_pointer(value)
        ))


def main():
    imagebase = ida_nalt.get_imagebase()
    add("SILVER PALACE WORLDSUBREGION QUERY IMPLEMENTATION TRACE")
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

    add("")
    add("FINAL NOTES")
    add("-----------")
    add("0x106406A24 is the reflected execution thunk identified from the QueryMapIDByWorldPosition metadata.")
    add("0x107868348 is the direct call target observed at 0x106406AE8; its implementation and callers must be verified from this report.")
    add("0x107867FBC is included only as a comparison target for a different reflected method.")
    add("No function is created and no IDA names or database contents are modified.")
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
