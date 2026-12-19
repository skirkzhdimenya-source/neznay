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

OUTPUT = "/tmp/SilverPalace_MapProperty_InnerDescriptors_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000

FUNCTIONS = [
    (0x10615A0AC, "SPMapStatus class reference initializer"),
    (0x10615737C, "SPMapGrid property type initializer candidate"),
    (0x106157BEC, "SPMapMiniGrid class initializer candidate A"),
    (0x106157CA0, "SPMapMiniGrid class initializer candidate B"),
    (0x106157D48, "SPMapMiniGrid lazy class registration"),
    (0x106157E00, "SPMapMiniGrid reflected class initializer"),
    (0x106157168, "SPMapGrid lazy class registration"),
    (0x10615721C, "SPMapGrid reflected class initializer"),
    (0x1061572C4, "SPMapGrid class registration helper"),
    (0x10615D5C4, "MapTile descriptor tail callback"),
    (0x10615D5F4, "MapTile method metadata callback"),
    (0x10615D600, "MapTile method metadata callback"),
]

STRING_EAS = [
    (0x10A3D4ED2, "MapStatusMap"),
    (0x10A3D4EDF, "MapStatusMap_Key"),
    (0x10A3D4EF0, "MapGridIDCounter"),
    (0x10A3D4F01, "MapGridMap"),
    (0x10A3D4F0C, "MapGridMap_Key"),
    (0x10A3D4F1B, "MapMiniGridIDCounter"),
    (0x10A3D4F30, "MapMiniGridMap"),
    (0x10A3D4F3F, "MapMiniGridMap_Key"),
    (0x10A3D5131, "MapTile"),
]

GLOBALS = [
    (0x10D597848, "SPMapStatus UClass"),
    (0x10D597818, "SPMapGrid UClass"),
    (0x10D597830, "SPMapMiniGrid UClass"),
]

WINDOWS = [
    (0x10C4A95D0, 0x420, "USPMapSystem map-property descriptors and counters"),
    (0x10C4AB900, 0x200, "MapTile four inner property descriptors"),
]

INNER_DESCRIPTORS = [
    (0x10C4AB910, 0x38, "MapTile inner descriptor 0"),
    (0x10C4AB948, 0x38, "MapTile inner descriptor 1"),
    (0x10C4AB980, 0x40, "MapTile inner descriptor 2"),
    (0x10C4AB9C0, 0x40, "MapTile inner descriptor 3"),
    (0x10C4ABA20, 0x80, "MapTile aggregate descriptor"),
]

STRING_RANGE = (0x10A3D4D00, 0x10A3D5200)
MAX_INSTRUCTIONS = 220
MAX_CALLERS = 35

lines = []


def add(value=""):
    lines.append(str(value))


def owner(ea):
    try:
        f = ida_funcs.get_func(ea)
        if f is None:
            return None
        return f.start_ea, f.end_ea, idc.get_func_name(f.start_ea) or ("sub_%X" % f.start_ea)
    except Exception:
        return None


def read_ascii(ea):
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
            if STRING_RANGE[0] <= value < STRING_RANGE[1]:
                string = read_ascii(value)
                if string:
                    parts.append("string=%r" % string[:180])
    except Exception:
        pass
    return "; ".join(parts) if parts else "unresolved"


def dump_xrefs(ea, label):
    try:
        refs = list(idautils.XrefsTo(ea, 0))
    except Exception:
        refs = []
    add("XREF 0x%X | %s | COUNT=%d" % (ea, label, len(refs)))
    for ref in refs[:MAX_CALLERS]:
        f = owner(ref.frm)
        line = idc.generate_disasm_line(ref.frm, 0) or ""
        if f:
            add("  0x%X | 0x%X %s | %s" % (ref.frm, f[0], f[2], line))
        else:
            add("  0x%X | %s" % (ref.frm, line))


def dump_window(ea, size, label):
    add("")
    add("=" * 96)
    add("WINDOW 0x%X SIZE=0x%X | %s" % (ea, size, label))
    for off in range(0, size, 16):
        addr = ea + off
        raw = ida_bytes.get_bytes(addr, min(16, size - off))
        if raw is None:
            add("  +0x%04X <unmapped>" % off)
        else:
            add("  +0x%04X %s" % (off, raw.hex()))
    add("POINTER / QWORD VIEW")
    for off in range(0, size - 7, 8):
        addr = ea + off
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
    callers = []
    try:
        for ref in idautils.CodeRefsTo(start, False):
            fcaller = owner(ref)
            if fcaller:
                callers.append((ref, fcaller))
    except Exception:
        pass
    add("CALLERS=%d" % len(callers))
    for ref, caller in callers[:MAX_CALLERS]:
        add("  0x%X | 0x%X %s" % (ref, caller[0], caller[2]))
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
            add(pseudo[:9000] + ("\n...<truncated>" if len(pseudo) > 9000 else ""))
        except Exception as exc:
            add("DECOMPILE_ERROR=" + str(exc))


def dump_strings():
    add("")
    add("REFLECTION STRINGS")
    add("------------------")
    lo, hi = STRING_RANGE
    for item in idautils.Strings():
        ea = int(item.ea)
        if lo <= ea < hi:
            add("  0x%X %r" % (ea, str(item)))


def main():
    add("SILVER PALACE MAP PROPERTY / INNER DESCRIPTOR TRACE")
    add("===================================================")
    add("Database=" + str(ida_nalt.get_root_filename()))
    imagebase = ida_nalt.get_imagebase()
    add("ImageBase=0x%X" % imagebase)
    add("Read-only IDA analysis. No renames, patches, process attachment, live memory reads, or game writes.")
    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORT: expected ImageBase 0x%X" % EXPECTED_IMAGEBASE)
        return

    add("")
    add("PROPERTY NAME XREFS")
    add("-------------------")
    for ea, label in STRING_EAS:
        dump_xrefs(ea, label)

    add("")
    add("CLASS GLOBAL XREFS")
    add("------------------")
    for ea, label in GLOBALS:
        dump_xrefs(ea, label)

    for ea, size, label in WINDOWS:
        dump_window(ea, size, label)

    add("")
    add("MAPTILE INNER DESCRIPTOR BLOCKS")
    add("--------------------------------")
    for ea, size, label in INNER_DESCRIPTORS:
        dump_window(ea, size, label)

    dump_strings()

    add("")
    add("RELATED INITIALIZER / CALLBACK FUNCTIONS")
    add("-----------------------------------------")
    seen = set()
    for ea, label in FUNCTIONS:
        f = ida_funcs.get_func(ea)
        if f is None or f.start_ea in seen:
            continue
        seen.add(f.start_ea)
        dump_function(ea, label)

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
    cp = subprocess.run(["/usr/bin/pbcopy"], input=report, text=True, capture_output=True, check=False)
    add("CLIPBOARD_COPY_EXIT=" + str(cp.returncode))
except Exception as exc:
    add("CLIPBOARD_COPY_ERROR=" + str(exc))
print(report)
print("REPORT_PATH=" + OUTPUT)
