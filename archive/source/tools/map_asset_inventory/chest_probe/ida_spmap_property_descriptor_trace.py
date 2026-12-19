import re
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

OUTPUT = "/tmp/SilverPalace_SPMap_Property_Descriptor_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
MAX_INSTRUCTIONS = 260
MAX_PSEUDOCODE_CHARS = 10000
MAX_XREFS = 80

FUNCTIONS = [
    (0x10615ADE4, "USPMapSystem reflected metadata callback A"),
    (0x10615AEB8, "USPMapSystem reflected metadata callback B"),
    (0x10615B0A4, "USPMapSystem reflected metadata callback C"),
    (0x10615B290, "USPMapSystem reflected metadata callback D"),
    (0x10615B4C4, "USPMapSystem reflected metadata callback E"),
    (0x10615B6F8, "USPMapSystem reflected metadata callback F / MapStatusMap"),
    (0x10615A0AC, "SPMapStatus class metadata helper"),
    (0x10615D2DC, "MapTile reflected type setup callback"),
    (0x10615D574, "MapTile type registration thunk"),
    (0x10141DE24, "generic reflected-struct descriptor registration"),
    (0x10607FD14, "MapTile type context provider"),
]

STRING_EAS = [
    (0x10A3D4ED2, "MapStatusMap"),
    (0x10A3D4EDF, "MapStatusMap_Key"),
    (0x10A3D5131, "MapTile primary name"),
    (0x10AE1294C, "MapTile alternate name"),
]

GLOBAL_EAS = [
    (0x10D426160, "qword_10D426160 MapTile descriptor type"),
    (0x10D426168, "qword_10D426168 MapTile registered type"),
    (0x10D597848, "qword_10D597848 SPMapStatus class"),
]

DATA_WINDOWS = [
    (0x10C4A95D0, 0x1A0, "USPMapSystem reflected metadata around MapStatusMap"),
    (0x10C4ABA00, 0x140, "MapTile reflected descriptor and adjacent metadata"),
    (0x10C4A8200, 0x100, "SPMapStatus class reflected metadata context"),
]

STRING_RANGES = [
    (0x10A3D4D00, 0x300, "USPMapSystem property and method names"),
    (0x10A3D5100, 0x100, "MapTile type names"),
]

lines = []


def clean(value, limit=900):
    try:
        text = str(value).replace("\r", " ").replace("\n", " ")
    except Exception:
        text = "<?>"
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[:limit] + "...<truncated>"


def add(value=""):
    lines.append(value)


def owner(ea):
    try:
        func = ida_funcs.get_func(ea)
        if func is None:
            return None
        return func.start_ea, func.end_ea, idc.get_func_name(func.start_ea) or ("sub_%X" % func.start_ea)
    except Exception:
        return None


def read_string(ea):
    for string_type_name in ("STRTYPE_C", "STRTYPE_C_16"):
        try:
            string_type = getattr(idc, string_type_name)
            value = idc.get_strlit_contents(ea, -1, string_type)
            if value:
                if isinstance(value, bytes):
                    if string_type_name == "STRTYPE_C_16":
                        try:
                            return value.decode("utf-16le", "replace")
                        except Exception:
                            pass
                    return value.decode("utf-8", "replace")
                return str(value)
        except Exception:
            pass
    return None


def pointer_description(value):
    if value == 0:
        return "NULL"
    parts = []
    try:
        if ida_bytes.is_loaded(value):
            name = idc.get_name(value)
            if name:
                parts.append("name=" + clean(name, 180))
            func = owner(value)
            if func:
                parts.append("func=0x%X-0x%X %s" % (func[0], func[1], clean(func[2], 180)))
            string = read_string(value)
            if string:
                parts.append("string=%r" % clean(string, 220))
    except Exception:
        pass
    return "; ".join(parts) if parts else "no symbol/string resolution"


def dump_xrefs(ea, label):
    try:
        refs = list(idautils.XrefsTo(ea, 0))
    except Exception:
        refs = []
    add("XREFS 0x%X | %s | COUNT=%d" % (ea, label, len(refs)))
    for ref in refs[:MAX_XREFS]:
        src_owner = owner(ref.frm)
        disasm = idc.generate_disasm_line(ref.frm, 0) or ""
        if src_owner:
            add("  CODE 0x%X | FUNC 0x%X %s | %s" % (ref.frm, src_owner[0], clean(src_owner[2], 180), clean(disasm, 260)))
        else:
            add("  DATA 0x%X | %s" % (ref.frm, clean(disasm, 260)))


def dump_function(ea, label):
    func = ida_funcs.get_func(ea)
    add("")
    add("=" * 100)
    if func is None:
        add("FUNCTION 0x%X | NOT_DEFINED | %s" % (ea, label))
        return
    start, end = func.start_ea, func.end_ea
    name = idc.get_func_name(start) or ("sub_%X" % start)
    add("FUNCTION 0x%X-0x%X | %s" % (start, end, clean(name)))
    add("REQUESTED_EA=0x%X | LABEL=%s" % (ea, clean(label, 300)))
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
        add("  0x%X at 0x%X %s" % (caller_start, call_ea, clean(caller_name, 180)))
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


def dump_window(base, size, label):
    add("")
    add("=" * 100)
    add("DATA WINDOW 0x%X SIZE=0x%X | %s" % (base, size, label))
    try:
        raw = ida_bytes.get_bytes(base, size)
    except Exception:
        raw = None
    if raw is None:
        add("UNREADABLE")
        return
    for offset in range(0, len(raw), 16):
        chunk = raw[offset:offset + 16]
        add("  +0x%04X %s" % (offset, chunk.hex()))
    add("QWORD INTERPRETATION")
    for offset in range(0, size - 7, 8):
        ea = base + offset
        try:
            value = ida_bytes.get_qword(ea)
        except Exception:
            continue
        desc = pointer_description(value) if value >= 0x100000000 else "scalar/small value"
        add("  +0x%04X [0x%X] = 0x%016X | %s" % (offset, ea, value, desc))


def dump_string_range(base, size, label):
    add("")
    add("STRING RANGE 0x%X-0x%X | %s" % (base, base + size, label))
    found = []
    try:
        for item in idautils.Strings():
            ea = int(item.ea)
            if base <= ea < base + size:
                found.append((ea, clean(str(item), 260)))
    except Exception:
        add("STRING_ENUMERATION_ERROR")
        add(traceback.format_exc())
    for ea, value in found:
        add("  0x%X %r" % (ea, value))
    add("STRING_COUNT=%d" % len(found))


def main():
    add("SILVER PALACE SPMapSystem / MapTile PROPERTY DESCRIPTOR TRACE")
    add("=============================================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 250))
    imagebase = ida_nalt.get_imagebase()
    add("ImageBase=0x%X" % imagebase)
    add("Read-only IDA analysis. No renames, patches, process attachment, live memory reads, or game writes.")
    add("Goal: decode the USPMapSystem metadata callbacks around MapStatusMap and the MapTile reflected descriptor.")
    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORT: expected ImageBase 0x%X, found 0x%X" % (EXPECTED_IMAGEBASE, imagebase))
        return

    add("")
    add("TARGET FUNCTIONS")
    add("----------------")
    for ea, label in FUNCTIONS:
        func = ida_funcs.get_func(ea)
        if func is None:
            add("  0x%X NOT_DEFINED | %s" % (ea, label))
        else:
            add("  0x%X -> 0x%X-0x%X %s | %s" % (ea, func.start_ea, func.end_ea, idc.get_func_name(func.start_ea), label))

    add("")
    add("STRING TARGET XREFS")
    add("-------------------")
    for ea, label in STRING_EAS:
        dump_xrefs(ea, label)

    add("")
    add("GLOBAL / DESCRIPTOR XREFS")
    add("-------------------------")
    for ea, label in GLOBAL_EAS:
        dump_xrefs(ea, label)
    dump_xrefs(0x10C4ABA20, "off_10C4ABA20 MapTile descriptor address")
    dump_xrefs(0x10C4A9628, "MapStatusMap metadata string pointer slot")
    dump_xrefs(0x10C4A9668, "MapStatusMap_Key metadata string pointer slot")
    dump_xrefs(0x10C4A96A0, "second MapStatusMap metadata string pointer slot")

    add("")
    add("REFLECTED DATA WINDOWS")
    add("----------------------")
    for base, size, label in DATA_WINDOWS:
        dump_window(base, size, label)

    add("")
    add("NEARBY REFLECTION STRINGS")
    add("-------------------------")
    for base, size, label in STRING_RANGES:
        dump_string_range(base, size, label)

    add("")
    add("TARGET FUNCTION BODIES")
    add("----------------------")
    seen = set()
    for ea, label in FUNCTIONS:
        func = ida_funcs.get_func(ea)
        if func is None or func.start_ea in seen:
            continue
        seen.add(func.start_ea)
        dump_function(ea, label)

    add("")
    add("FINAL NOTES")
    add("-----------")
    add("A descriptor pointer or function name is not treated as proof of a field type unless the initializer body or descriptor bytes support it.")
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
    subprocess_result = __import__("subprocess").run(["/usr/bin/pbcopy"], input=report, text=True, capture_output=True, check=False)
    add("CLIPBOARD_COPY_EXIT=" + str(subprocess_result.returncode))
except Exception as exc:
    add("CLIPBOARD_COPY_ERROR=" + clean(exc))
print(report)
print("REPORT_PATH=" + OUTPUT)
