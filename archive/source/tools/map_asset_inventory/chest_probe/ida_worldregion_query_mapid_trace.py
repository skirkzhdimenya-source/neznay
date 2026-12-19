import re
import subprocess
import traceback

import ida_bytes
import ida_funcs
import ida_nalt
import idautils
import idc

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

OUTPUT = "/tmp/SilverPalace_WorldRegion_QueryMapIDByWorldPosition_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
MAX_XREFS = 120
MAX_INSTRUCTIONS = 450
MAX_PSEUDOCODE_CHARS = 16000
MAX_SCANNED_STRINGS = 160
TARGET_STRING = (0x10A400074, "QueryMapIDByWorldPosition")
DATA_REFS = [
    (0x10C66A510, "QueryMapIDByWorldPosition metadata reference A"),
    (0x10C66A718, "QueryMapIDByWorldPosition metadata reference B"),
    (0x10C66AA18, "QueryMapIDByWorldPosition metadata reference C"),
]
STRING_RE = re.compile(
    r"QueryMapIDByWorldPosition|WorldSubRegion|WorldRegionSystem|"
    r"USPWorldRegionSystem|CurrentWorldSubRegion|WorldSubRegionConfig",
    re.IGNORECASE
)

lines = []
function_queue = {}


def clean(value, limit=1200):
    try:
        text = str(value).replace("\r", " ").replace("\n", " ")
    except Exception:
        text = "<?>"
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[:limit] + "...<truncated>"
    return text


def add(value=""):
    lines.append(str(value))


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


def pointer_description(value):
    if value == 0:
        return "NULL"
    if value < 0x100000000:
        return "small scalar"
    parts = []
    try:
        if ida_bytes.is_loaded(value):
            name = idc.get_name(value)
            if name:
                parts.append("name=" + clean(name, 180))
            func = owner(value)
            if func:
                parts.append("func=0x%X-0x%X %s" % (
                    func[0], func[1], clean(func[2], 180)
                ))
                function_queue[func[0]] = func[2]
            string = read_string(value)
            if string:
                parts.append("string=%r" % clean(string, 220))
    except Exception:
        pass
    return "; ".join(parts) if parts else "unresolved pointer"


def dump_xrefs(ea, label):
    add("")
    add("XREF TARGET 0x%X | %s" % (ea, label))
    try:
        refs = list(idautils.XrefsTo(ea, 0))
    except Exception as exc:
        add("XREF_ENUMERATION_ERROR=" + clean(exc))
        return
    add("XREF_COUNT=%d" % len(refs))
    for ref in refs[:MAX_XREFS]:
        src_owner = owner(ref.frm)
        disasm = idc.generate_disasm_line(ref.frm, 0) or ""
        if src_owner:
            function_queue[src_owner[0]] = src_owner[2]
            add("  CODE 0x%X | FUNC=0x%X-0x%X %s | TYPE=%s | %s" % (
                ref.frm, src_owner[0], src_owner[1], clean(src_owner[2], 180),
                clean(getattr(ref, "type", "?")), clean(disasm, 300)
            ))
        else:
            add("  DATA 0x%X | TYPE=%s | %s" % (
                ref.frm, clean(getattr(ref, "type", "?")), clean(disasm, 300)
            ))
    if len(refs) > MAX_XREFS:
        add("XREFS_TRUNCATED=%d" % (len(refs) - MAX_XREFS))


def dump_window(base, size, label):
    add("")
    add("=" * 104)
    add("DATA WINDOW 0x%X SIZE=0x%X | %s" % (base, size, label))
    try:
        raw = ida_bytes.get_bytes(base, size)
    except Exception:
        raw = None
    if raw is None:
        add("UNREADABLE")
        return
    for offset in range(0, len(raw), 16):
        add("  +0x%04X %s" % (offset, raw[offset:offset + 16].hex()))
    add("QWORD INTERPRETATION")
    for offset in range(0, len(raw) - 7, 8):
        ea = base + offset
        try:
            value = ida_bytes.get_qword(ea)
        except Exception:
            continue
        desc = pointer_description(value)
        add("  +0x%04X [0x%X] = 0x%016X | %s" % (
            offset, ea, value, desc
        ))


def dump_function(ea, label):
    func = ida_funcs.get_func(ea)
    add("")
    add("=" * 104)
    if func is None:
        add("FUNCTION 0x%X | NOT_DEFINED | %s" % (ea, label))
        return
    start, end = func.start_ea, func.end_ea
    name = idc.get_func_name(start) or ("sub_%X" % start)
    add("FUNCTION 0x%X-0x%X | %s | %s" % (
        start, end, clean(name), clean(label, 300)
    ))
    callers = set()
    try:
        for ref in idautils.CodeRefsTo(start, False):
            src_owner = owner(ref)
            if src_owner:
                callers.add((src_owner[0], src_owner[2], ref))
    except Exception:
        pass
    add("CALLERS=%d" % len(callers))
    for caller_start, caller_name, call_ea in sorted(callers)[:MAX_XREFS]:
        add("  0x%X at 0x%X %s" % (
            caller_start, call_ea, clean(caller_name, 180)
        ))
    add("DISASSEMBLY")
    count = 0
    try:
        for item_ea in idautils.FuncItems(start):
            disasm = idc.generate_disasm_line(item_ea, 0) or ""
            add("  0x%X  %s" % (item_ea, clean(disasm, 320)))
            count += 1
            if count >= MAX_INSTRUCTIONS:
                add("  DISASSEMBLY_TRUNCATED=%d" % MAX_INSTRUCTIONS)
                break
    except Exception:
        add("DISASSEMBLY_ERROR")
        add(traceback.format_exc())
    if ida_hexrays is not None:
        add("HEX-RAYS")
        try:
            pseudocode = str(ida_hexrays.decompile(start))
            if len(pseudocode) > MAX_PSEUDOCODE_CHARS:
                pseudocode = pseudocode[:MAX_PSEUDOCODE_CHARS] + "\n...<truncated>"
            add(pseudocode)
        except Exception as exc:
            add("DECOMPILE_ERROR=" + clean(exc))


def scan_related_strings():
    add("")
    add("=" * 104)
    add("RELATED IDA STRINGS")
    matched = []
    try:
        for item in idautils.Strings():
            value = str(item)
            if STRING_RE.search(value):
                matched.append((int(item.ea), value))
                if len(matched) >= MAX_SCANNED_STRINGS:
                    break
    except Exception:
        add("STRING_SCAN_ERROR")
        add(traceback.format_exc())
        return
    add("MATCHED_STRING_COUNT=%d" % len(matched))
    for ea, value in matched:
        add("STRING 0x%X | %r" % (ea, clean(value, 350)))
        try:
            refs = list(idautils.XrefsTo(ea, 0))
        except Exception:
            refs = []
        add("  XREF_COUNT=%d" % len(refs))
        for ref in refs[:30]:
            src_owner = owner(ref.frm)
            disasm = idc.generate_disasm_line(ref.frm, 0) or ""
            if src_owner:
                function_queue[src_owner[0]] = src_owner[2]
                add("  CODE 0x%X | FUNC=0x%X %s | %s" % (
                    ref.frm, src_owner[0], clean(src_owner[2], 180),
                    clean(disasm, 260)
                ))
            else:
                add("  DATA 0x%X | %s" % (
                    ref.frm, clean(disasm, 260)
                ))


def main():
    add("SILVER PALACE WORLDREGION / QUERY MAP ID BY POSITION TRACE")
    add("==========================================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 250))
    imagebase = ida_nalt.get_imagebase()
    add("ImageBase=0x%X" % imagebase)
    add("Read-only IDA analysis. No renames, patches, process attachment, live memory reads, or game writes.")
    add("Goal: resolve the QueryMapIDByWorldPosition metadata references and their owning native functions.")
    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORT: expected ImageBase 0x%X, found 0x%X" % (
            EXPECTED_IMAGEBASE, imagebase
        ))
        return

    string_ea, string_label = TARGET_STRING
    dump_xrefs(string_ea, string_label)

    for ea, label in DATA_REFS:
        dump_xrefs(ea, label)
        dump_window(ea - 0x80, 0x180, label + " surrounding metadata")

    scan_related_strings()

    add("")
    add("=" * 104)
    add("CODE FUNCTIONS DISCOVERED FROM XREFS / POINTERS")
    queued = sorted(function_queue.items())
    add("FUNCTION_COUNT=%d" % len(queued))
    for ea, name in queued[:80]:
        dump_function(ea, name)

    add("")
    add("FINAL NOTES")
    add("-----------")
    add("The three DATA_XREF locations are observed metadata references, not assumed function bodies.")
    add("A native function name is only assigned when a code pointer, registration entry, or function body supports it.")
    add("END OF TRACE")


try:
    main()
except Exception:
    add("FATAL ERROR")
    add(traceback.format_exc())

report = "\n".join(lines) + "\n"
try:
    with open(OUTPUT, "w", encoding="utf-8") as handle:
        handle.write(report)
except Exception:
    pass
try:
    result = subprocess.run(
        ["/usr/bin/pbcopy"],
        input=report,
        text=True,
        capture_output=True,
        check=False
    )
    add("CLIPBOARD_COPY_EXIT=" + str(result.returncode))
except Exception as exc:
    add("CLIPBOARD_COPY_ERROR=" + clean(exc))
print(report)
print("REPORT_PATH=" + OUTPUT)
