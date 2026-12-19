import traceback
import subprocess

import ida_bytes
import ida_funcs
import ida_nalt
import idautils
import idc

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

OUTPUT = "/tmp/SilverPalace_SPMapStatus_Parameter_Source_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000

SETTERS = [
    (0x1073FA678, "SetOffset"),
    (0x1073FA680, "SetMapImageOriginSize"),
    (0x1073FA688, "SetMapCenterPosInWorld"),
    (0x1073FA690, "SetPixelSizeRate"),
    (0x1073FA698, "SetScaleValue"),
    (0x1073FA6A0, "SetMaxOffset"),
    (0x1073FA6A8, "SetMinOffset"),
    (0x1073FA6B0, "SetMapWidgetSize"),
    (0x1073FA6B8, "SetMapSizeInWorld"),
]

RELATED_FUNCTIONS = [
    (0x1074139FC, "USPMapStatus Lua type registration"),
    (0x107415058, "MapStatus pair-setter registration helper"),
    (0x107416E64, "MapStatus scalar-setter dispatch target"),
    (0x107417294, "MapStatus pair-setter dispatch target"),
    (0x1073FB218, "USPMapSystem CreateMapStatus"),
    (0x1073FB3B4, "USPMapSystem GetMapStatus"),
    (0x1073FA770, "USPMapStatus PosWorldToMap"),
    (0x1073FA7CC, "USPMapStatus PosMapToWorld"),
    (0x1073FA830, "USPMapStatus SizeMapToWorld"),
    (0x1073FA868, "USPMapStatus SizeWorldToMap"),
    (0x1073FA8F8, "USPMapStatus WorldPosToMapOffset"),
    (0x1073FA9E0, "USPMapStatus WorldPosToMapLocation"),
    (0x1073FAA5C, "USPMapStatus WidgetPosToMapLocation"),
    (0x1073FAB20, "USPMapStatus WorldPosToMapOriginPos"),
]

STRING_HINTS = [
    "SetOffset",
    "SetMapImageOriginSize",
    "SetMapCenterPosInWorld",
    "SetPixelSizeRate",
    "SetScaleValue",
    "SetMaxOffset",
    "SetMinOffset",
    "SetMapWidgetSize",
    "SetMapSizeInWorld",
    "MapCenterPosInWorld",
    "PixelSizeRate",
    "MapImageOriginSize",
    "MapWidgetSize",
    "MapSizeInWorld",
    "ScaleMin",
    "ScaleMax",
    "MinOffset",
    "MaxOffset",
    "CreateMapStatus",
    "GetMapStatus",
    "USPMapStatus",
]

MAX_XREFS = 60
MAX_FUNCTIONS = 36
MAX_INSTRUCTIONS = 260
MAX_DECOMPILE_CHARS = 14000
DESCRIPTOR_CONTEXT = 0x30

lines = []


def add(value=""):
    lines.append(str(value))


def owner(ea):
    try:
        f = ida_funcs.get_func(ea)
        if f is None:
            return None
        name = idc.get_func_name(f.start_ea) or ("sub_%X" % f.start_ea)
        return f.start_ea, f.end_ea, name
    except Exception:
        return None


def read_string(ea):
    try:
        value = idc.get_strlit_contents(ea, -1, idc.STRTYPE_C)
        if isinstance(value, bytes):
            return value.decode("utf-8", "replace")
        return str(value) if value else None
    except Exception:
        return None


def describe(value):
    if value == 0:
        return "NULL"
    parts = []
    try:
        if ida_bytes.is_loaded(value):
            name = idc.get_name(value)
            if name:
                parts.append("name=" + name)
            f = owner(value)
            if f:
                parts.append("func=0x%X-0x%X %s" % (f[0], f[1], f[2]))
            string = read_string(value)
            if string:
                parts.append("string=%r" % string[:160])
    except Exception:
        pass
    return "; ".join(parts) if parts else "unresolved"


def dump_xrefs(ea, label, collect_functions=None):
    try:
        refs = list(idautils.XrefsTo(ea, 0))
    except Exception:
        refs = []
    add("XREF 0x%X | %s | COUNT=%d" % (ea, label, len(refs)))
    for ref in refs[:MAX_XREFS]:
        f = owner(ref.frm)
        line = idc.generate_disasm_line(ref.frm, 0) or ""
        if f:
            add("  0x%X | owner=0x%X %s | %s" % (ref.frm, f[0], f[2], line))
            if collect_functions is not None:
                collect_functions.add(f[0])
        else:
            add("  0x%X | %s | %s" % (ref.frm, idc.get_segm_name(ref.frm) or "no-segment", line))
    return refs


def dump_window(ea, size, label):
    start = max(0, ea - (ea % 8))
    add("")
    add("-" * 88)
    add("DATA CONTEXT 0x%X SIZE=0x%X | %s" % (start, size, label))
    for off in range(0, size, 16):
        addr = start + off
        raw = ida_bytes.get_bytes(addr, min(16, size - off))
        if raw is None:
            add("  +0x%04X <unmapped>" % off)
            continue
        add("  +0x%04X %s" % (off, raw.hex()))
    add("QWORDS")
    for off in range(0, size - 7, 8):
        addr = start + off
        if not ida_bytes.is_loaded(addr) or not ida_bytes.is_loaded(addr + 7):
            continue
        value = ida_bytes.get_qword(addr)
        add("  +0x%04X [0x%X] 0x%016X | %s" % (off, addr, value, describe(value)))


def dump_function(ea, label):
    f = ida_funcs.get_func(ea)
    add("")
    add("=" * 96)
    if f is None:
        add("FUNCTION 0x%X NOT_DEFINED | %s" % (ea, label))
        return
    start, end = f.start_ea, f.end_ea
    add("FUNCTION 0x%X-0x%X %s | %s" % (start, end, idc.get_func_name(start), label))
    try:
        callers = list(idautils.CodeRefsTo(start, False))
    except Exception:
        callers = []
    add("CODE_CALLERS=%d" % len(callers))
    for ref in callers[:MAX_XREFS]:
        caller = owner(ref)
        if caller:
            add("  0x%X | caller=0x%X %s" % (ref, caller[0], caller[2]))
        else:
            add("  0x%X" % ref)
    add("DISASSEMBLY")
    count = 0
    for item in idautils.FuncItems(start):
        line = idc.generate_disasm_line(item, 0) or ""
        add("  0x%X %s" % (item, line))
        count += 1
        if count >= MAX_INSTRUCTIONS:
            add("  TRUNCATED_AT=%d instructions" % MAX_INSTRUCTIONS)
            break
    if ida_hexrays is not None:
        add("HEX-RAYS")
        try:
            pseudo = str(ida_hexrays.decompile(start))
            add(pseudo[:MAX_DECOMPILE_CHARS] +
                ("\n...<truncated>" if len(pseudo) > MAX_DECOMPILE_CHARS else ""))
        except Exception as exc:
            add("DECOMPILE_ERROR=" + str(exc))


def find_relevant_strings():
    found = []
    needles = [x.lower() for x in STRING_HINTS]
    try:
        string_items = idautils.Strings()
        for item in string_items:
            value = str(item)
            low = value.lower()
            matched = [STRING_HINTS[i] for i, needle in enumerate(needles) if needle in low]
            if matched:
                found.append((int(item.ea), value, matched))
    except Exception as exc:
        add("STRING_SCAN_ERROR=" + str(exc))
    return found


def main():
    add("SILVER PALACE SPMapStatus PARAMETER SOURCE TRACE")
    add("===============================================")
    add("Database=" + str(ida_nalt.get_root_filename()))
    imagebase = ida_nalt.get_imagebase()
    add("ImageBase=0x%X" % imagebase)
    add("Read-only IDA analysis. No renames, patches, process attachment, live memory reads, or game writes.")
    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORT: expected ImageBase 0x%X" % EXPECTED_IMAGEBASE)
        return

    candidate_functions = set()
    descriptor_contexts = set()

    add("")
    add("A. DIRECT XREFS TO USPMapStatus SETTERS")
    add("---------------------------------------")
    for ea, name in SETTERS:
        refs = dump_xrefs(ea, name, candidate_functions)
        for ref in refs:
            if ida_bytes.is_loaded(ref.frm) and ida_funcs.get_func(ref.frm) is None:
                descriptor_contexts.add(ref.frm)

    add("")
    add("B. RELATED REGISTRATION / FACTORY / PROJECTION FUNCTIONS")
    add("--------------------------------------------------------")
    for ea, label in RELATED_FUNCTIONS:
        f = ida_funcs.get_func(ea)
        if f:
            candidate_functions.add(f.start_ea)
        dump_xrefs(ea, label, candidate_functions)

    add("")
    add("C. REFLECTION / CONFIG STRING SEARCH")
    add("------------------------------------")
    strings = find_relevant_strings()
    add("MATCHED_STRINGS=%d" % len(strings))
    for ea, value, matched in strings:
        add("STRING 0x%X %r | MATCH=%s" % (ea, value[:180], ",".join(matched)))
        refs = dump_xrefs(ea, "string " + value[:100], candidate_functions)
        for ref in refs:
            if ida_bytes.is_loaded(ref.frm) and ida_funcs.get_func(ref.frm) is None:
                descriptor_contexts.add(ref.frm)

    add("")
    add("D. DATA DESCRIPTOR CONTEXTS")
    add("---------------------------")
    for ref_ea in sorted(descriptor_contexts)[:48]:
        dump_window(max(0, ref_ea - DESCRIPTOR_CONTEXT), 0x70,
                    "xref source around 0x%X" % ref_ea)

    add("")
    add("E. FUNCTIONS TO INSPECT")
    add("-----------------------")
    function_labels = {}
    for ea, label in RELATED_FUNCTIONS:
        f = ida_funcs.get_func(ea)
        if f:
            function_labels[f.start_ea] = label
    for ea, label in SETTERS:
        f = ida_funcs.get_func(ea)
        if f:
            function_labels[f.start_ea] = "setter " + label
    for ea, value, matched in strings:
        try:
            refs = idautils.XrefsTo(ea, 0)
            for ref in refs:
                f = owner(ref.frm)
                if f:
                    function_labels.setdefault(f[0], "xref to " + value[:70])
        except Exception:
            pass

    ordered = []
    for ea in sorted(candidate_functions):
        ordered.append((ea, function_labels.get(ea, "caller discovered from xrefs")))
    for ea, label in ordered[:MAX_FUNCTIONS]:
        dump_function(ea, label)
    if len(ordered) > MAX_FUNCTIONS:
        add("FUNCTION_LIST_TRUNCATED=%d (printed %d)" % (len(ordered), MAX_FUNCTIONS))

    add("")
    add("END OF TRACE")


try:
    main()
except Exception:
    add("FATAL ERROR")
    add(traceback.format_exc())

report = "\n".join(lines) + "\n"
with open(OUTPUT, "w", encoding="utf-8") as handle:
    handle.write(report)
try:
    cp = subprocess.run(["/usr/bin/pbcopy"], input=report, text=True,
                        capture_output=True, check=False)
    add("CLIPBOARD_COPY_EXIT=" + str(cp.returncode))
except Exception as exc:
    add("CLIPBOARD_COPY_ERROR=" + str(exc))
print(report)
print("REPORT_PATH=" + OUTPUT)
