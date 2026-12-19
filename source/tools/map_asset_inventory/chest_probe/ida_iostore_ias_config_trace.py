import subprocess
import traceback

import ida_bytes
import ida_funcs
import ida_nalt
import ida_segment
import idautils
import idc

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

OUTPUT = "/tmp/SilverPalace_IoStore_IAS_Config_Trace.txt"
TARGET_FUNCTIONS = (
    (0x1023B9E18, "IoStoreOnDemand config / Ias.EncryptionKey consumer"),
    (0x1023BAC8C, "IoStoreOnDemand suspend-state message path"),
)
TARGET_STRINGS = (
    (0x10A9A5E14, "IoStoreOnDemand.ini"),
    (0x10A9A5EC0, "Ias.EncryptionKey="),
    (0x10A9A5F64, "IoStoreOnDemand remotely disabled message"),
)
MAX_INSTRUCTIONS = 1400
MAX_CALL_TARGETS = 100
MAX_PSEUDOCODE_CHARS = 60000

lines = []

def add(value=""):
    lines.append(str(value))

def clean(value, limit=500):
    value = str(value).replace("\r", " ").replace("\n", " ")
    return value if len(value) <= limit else value[:limit] + "...[TRUNCATED]"

def seg_name(ea):
    return idc.get_segm_name(ea) or "?"

def seg_info(ea):
    seg = ida_segment.getseg(ea)
    if seg is None:
        return "SEG=<none>"
    return "SEG=%s RANGE=0x%X-0x%X" % (
        seg_name(ea), seg.start_ea, seg.end_ea
    )

def owner(ea):
    func = ida_funcs.get_func(ea)
    if func is None:
        return None
    start = func.start_ea
    return (start, func.end_ea, idc.get_func_name(start) or ("sub_%X" % start))

def disasm(ea):
    try:
        return clean(idc.generate_disasm_line(ea, 0) or "<no disasm>", 260)
    except Exception as exc:
        return "DISASM_ERROR=" + clean(exc)

def read_wide_string(ea):
    try:
        raw = idc.get_strlit_contents(ea, -1, idc.STRTYPE_C_16)
        if raw:
            return raw.decode("utf-16-le", errors="replace")
    except Exception:
        pass
    return "<unreadable>"

def dump_references(ea, label):
    add("STRING 0x%X | %s | %s | TEXT=%s" % (
        ea, label, seg_info(ea), clean(read_wide_string(ea), 1000)
    ))
    try:
        refs = list(idautils.XrefsTo(ea))
    except Exception:
        refs = []
    add("  XREF_COUNT=%d" % len(refs))
    for xr in refs[:200]:
        func = owner(xr.frm)
        if func:
            add("  XREF 0x%X | FUNC 0x%X-0x%X %s | %s" % (
                xr.frm, func[0], func[1], clean(func[2]), disasm(xr.frm)
            ))
        else:
            add("  XREF 0x%X | %s | %s" % (
                xr.frm, seg_info(xr.frm), disasm(xr.frm)
            ))
    add("")

def dump_pseudocode(start, label):
    add("PSEUDOCODE: " + label)
    if ida_hexrays is None:
        add("  IDA_HEXRAYS_IMPORT_UNAVAILABLE")
        add("")
        return
    try:
        if not ida_hexrays.init_hexrays_plugin():
            add("  HEXRAYS_PLUGIN_NOT_INITIALIZED")
            add("")
            return
        cfunc = ida_hexrays.decompile(start)
        if cfunc is None:
            add("  DECOMPILE_RETURNED_NONE")
        else:
            code = str(cfunc)
            if len(code) > MAX_PSEUDOCODE_CHARS:
                code = code[:MAX_PSEUDOCODE_CHARS] + "\n/* PSEUDOCODE_TRUNCATED */"
            add(code)
    except Exception:
        add("  DECOMPILE_ERROR")
        add(traceback.format_exc())
    add("")

def dump_function(ea, label):
    func = owner(ea)
    add("=" * 90)
    add("TARGET: " + label)
    if func is None:
        add("FUNCTION_NOT_DEFINED_AT_0x%X" % ea)
        add("")
        return
    start, end, name = func
    add("FUNCTION 0x%X-0x%X | %s | %s" % (
        start, end, clean(name), seg_info(start)
    ))
    add("REQUESTED_EA=0x%X" % ea)

    try:
        refs = list(idautils.XrefsTo(start))
    except Exception:
        refs = []
    add("CALLERS / XREFS_TO_FUNCTION_START=%d" % len(refs))
    for xr in refs[:200]:
        caller = owner(xr.frm)
        if caller:
            add("  FROM 0x%X | FUNC 0x%X %s | %s" % (
                xr.frm, caller[0], clean(caller[2]), disasm(xr.frm)
            ))
        else:
            add("  FROM 0x%X | %s | %s" % (
                xr.frm, seg_info(xr.frm), disasm(xr.frm)
            ))

    call_targets = {}
    count = 0
    add("DISASSEMBLY")
    for item_ea in idautils.FuncItems(start):
        add("  0x%X  %s" % (item_ea, disasm(item_ea)))
        count += 1
        mnemonic = (idc.print_insn_mnem(item_ea) or "").upper()
        if mnemonic in ("BL", "B"):
            try:
                for target in idautils.CodeRefsFrom(item_ea, False):
                    dst = owner(target)
                    key = dst[0] if dst else target
                    call_targets[key] = (target, dst)
            except Exception:
                pass
        if count >= MAX_INSTRUCTIONS:
            add("  INSTRUCTIONS_TRUNCATED at %d" % MAX_INSTRUCTIONS)
            break

    add("DIRECT_BRANCH / CALL TARGETS=%d" % len(call_targets))
    for key in sorted(call_targets)[:MAX_CALL_TARGETS]:
        target, dst = call_targets[key]
        if dst:
            add("  TARGET 0x%X | FUNC 0x%X-0x%X %s" % (
                target, dst[0], dst[1], clean(dst[2])
            ))
        else:
            add("  TARGET 0x%X | %s" % (target, seg_info(target)))
    if len(call_targets) > MAX_CALL_TARGETS:
        add("  TARGETS_TRUNCATED at %d" % MAX_CALL_TARGETS)
    add("")

    dump_pseudocode(start, label)

def main():
    add("SILVER PALACE IOSTORE ON-DEMAND IAS CONFIG TRACE")
    add("================================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 500))
    add("ImageBase=0x%X" % ida_nalt.get_imagebase())
    add("Read-only: no renames, patches, process attachment, or core scan.")
    add("Purpose: inspect the function referencing IoStoreOnDemand.ini and Ias.EncryptionKey=.")
    add("")

    add("TARGET STRING REFERENCES")
    add("------------------------")
    for ea, label in TARGET_STRINGS:
        dump_references(ea, label)

    for ea, label in TARGET_FUNCTIONS:
        dump_function(ea, label)

    report = "\n".join(lines) + "\n"
    with open(OUTPUT, "w", encoding="utf-8") as output_file:
        output_file.write(report)
    try:
        process = subprocess.Popen(["/usr/bin/pbcopy"], stdin=subprocess.PIPE)
        process.communicate(report.encode("utf-8"))
        clipboard = "YES" if process.returncode == 0 else "NO"
    except Exception as exc:
        clipboard = "NO: " + clean(exc)

    print("Saved: " + OUTPUT)
    print("Clipboard: " + clipboard)
    print("Target functions: %d | chars: %d" % (
        len(TARGET_FUNCTIONS), len(report)
    ))

main()
