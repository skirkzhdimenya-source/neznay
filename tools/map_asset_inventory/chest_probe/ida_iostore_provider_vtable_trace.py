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

OUTPUT = "/tmp/SilverPalace_IoStore_Provider_VTable_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
MAX_INSTRUCTIONS = 1400
MAX_PSEUDOCODE_CHARS = 42000
MAX_XREFS = 160
VTABLE_SLOTS = 18

TRACE_FUNCTIONS = (
    (0x107D15AF8, "static initializer InitFunc_83958 that calls the provider wrapper initializer"),
    (0x1010ECB74, "provider wrapper registration and object construction"),
    (0x100F8F154, "helper called while constructing the provider wrapper payload"),
    (0x100F832A0, "storage initialization helper used by the provider wrapper"),
    (0x1010EAF70, "provider wrapper cleanup callback"),
)

VTABLES = (
    (0x10B60ED38, "final provider wrapper vtable; virtual calls at object vtable offsets +0x38 and +0x60"),
    (0x10B60EDB8, "temporary provider wrapper vtable installed during construction"),
)

DATA_TARGETS = (
    (0x10D1DF698, "provider wrapper pointer storage"),
    (0x10D1DF6A0, "provider wrapper state"),
    (0x10A6220E0, "constant copied into GUID/key registry object during initialization"),
)

lines = []
function_queue = set()
renames = []

def add(value=""):
    lines.append(str(value))

def clean(value, limit=500):
    value = str(value).replace("\r", " ").replace("\n", " ")
    return value if len(value) <= limit else value[:limit] + "...[TRUNCATED]"

def owner(ea):
    func = ida_funcs.get_func(ea)
    if func is None:
        return None
    start = func.start_ea
    end = func.end_ea
    name = idc.get_func_name(start) or ("sub_%X" % start)
    return (start, end, name)

def disasm(ea):
    try:
        return clean(idc.generate_disasm_line(ea, 0) or "<no disasm>", 300)
    except Exception as exc:
        return "DISASM_ERROR=" + clean(exc)

def dump_refs_to(ea):
    try:
        refs = list(idautils.CodeRefsTo(ea, False))
    except Exception:
        refs = []
    add("CODE_CALLERS=%d" % len(refs))
    for ref in refs[:MAX_XREFS]:
        f = owner(ref)
        if f:
            add("  FROM 0x%X | FUNC 0x%X-0x%X %s | %s" % (
                ref, f[0], f[1], clean(f[2]), disasm(ref)
            ))
        else:
            add("  FROM 0x%X | %s" % (ref, disasm(ref)))

def dump_function(ea, label, with_pseudocode=True):
    f = ida_funcs.get_func(ea)
    add("=" * 104)
    add("TARGET: " + label)
    if f is None:
        add("FUNCTION_NOT_DEFINED_AT_0x%X" % ea)
        add("")
        return
    start, end = f.start_ea, f.end_ea
    name = idc.get_func_name(start) or ("sub_%X" % start)
    add("REQUESTED_EA=0x%X" % ea)
    add("FUNCTION 0x%X-0x%X | %s" % (start, end, clean(name)))
    dump_refs_to(start)
    add("DISASSEMBLY")
    count = 0
    code_targets = set()
    for insn_ea in idautils.FuncItems(start):
        if count >= MAX_INSTRUCTIONS:
            add("  ... DISASSEMBLY_TRUNCATED at %d instructions" % MAX_INSTRUCTIONS)
            break
        add("  0x%X  %s" % (insn_ea, disasm(insn_ea)))
        count += 1
        try:
            for target in idautils.CodeRefsFrom(insn_ea, False):
                code_targets.add(target)
        except Exception:
            pass
    add("DIRECT_CODE_TARGETS=%d" % len(code_targets))
    for target in sorted(code_targets):
        tf = owner(target)
        if tf:
            add("  0x%X | FUNC 0x%X-0x%X %s" % (
                target, tf[0], tf[1], clean(tf[2])
            ))
        else:
            add("  0x%X | %s" % (target, disasm(target)))
    if with_pseudocode and ida_hexrays is not None:
        add("PSEUDOCODE")
        try:
            if ida_hexrays.init_hexrays_plugin():
                pseudocode = ida_hexrays.decompile(start)
                if pseudocode is None:
                    add("  DECOMPILE_RETURNED_NONE")
                else:
                    code = str(pseudocode)
                    if len(code) > MAX_PSEUDOCODE_CHARS:
                        code = code[:MAX_PSEUDOCODE_CHARS] + "\n/* PSEUDOCODE_TRUNCATED */"
                    add(code)
            else:
                add("  HEXRAYS_PLUGIN_NOT_INITIALIZED")
        except Exception:
            add("  DECOMPILE_ERROR")
            add(traceback.format_exc())
    add("")

def dump_data_refs(ea, label):
    add("=" * 104)
    add("DATA TARGET: %s @ 0x%X" % (label, ea))
    try:
        refs = list(idautils.XrefsTo(ea))
    except Exception:
        refs = []
    add("XREF_COUNT=%d" % len(refs))
    for xr in refs[:MAX_XREFS]:
        f = owner(xr.frm)
        if f:
            add("  FROM 0x%X | FUNC 0x%X-0x%X %s | %s" % (
                xr.frm, f[0], f[1], clean(f[2]), disasm(xr.frm)
            ))
        else:
            add("  FROM 0x%X | %s | %s" % (
                xr.frm, idc.get_segm_name(xr.frm) or "?", disasm(xr.frm)
            ))
    add("")

def dump_vtable(ea, label):
    add("=" * 104)
    add("VTABLE: %s @ 0x%X" % (label, ea))
    add("Expected virtual method offsets: +0x38 (slot 7), +0x60 (slot 12)")
    try:
        refs = list(idautils.XrefsTo(ea))
    except Exception:
        refs = []
    add("VTABLE_XREF_COUNT=%d" % len(refs))
    for xr in refs[:MAX_XREFS]:
        f = owner(xr.frm)
        if f:
            add("  XREF 0x%X | FUNC 0x%X %s | %s" % (
                xr.frm, f[0], clean(f[2]), disasm(xr.frm)
            ))
        else:
            add("  XREF 0x%X | %s" % (xr.frm, disasm(xr.frm)))
    for slot in range(VTABLE_SLOTS):
        entry_ea = ea + slot * 8
        if not ida_bytes.is_loaded(entry_ea) or not ida_bytes.is_loaded(entry_ea + 7):
            add("  SLOT[%02d] @ 0x%X | NOT_LOADED" % (slot, entry_ea))
            break
        target = idc.get_qword(entry_ea)
        target_owner = owner(target) if target else None
        if target_owner:
            text = "FUNC 0x%X-0x%X %s" % (
                target_owner[0], target_owner[1], clean(target_owner[2])
            )
            function_queue.add(target_owner[0])
        elif target:
            text = "NO_FUNCTION | %s" % disasm(target)
        else:
            text = "NULL"
        marker = ""
        if slot == 7:
            marker = "  <== virtual +0x38: zero-GUID provider availability check"
        elif slot == 12:
            marker = "  <== virtual +0x60: 32-byte key-material output"
        add("  SLOT[%02d] @ 0x%X -> 0x%X | %s%s" % (
            slot, entry_ea, target, text, marker
        ))
    add("")

def dump_callers_of_func(ea):
    dump_refs_to(ea)

def dump_callsite(ea, label):
    add("-" * 104)
    add("CALLSITE 0x%X | %s" % (ea, label))
    f = owner(ea)
    if f:
        add("OWNER=0x%X-0x%X %s" % (f[0], f[1], clean(f[2])))
        for insn_ea in idautils.FuncItems(f[0]):
            if ea - 0x30 <= insn_ea <= ea + 0x30:
                add("  0x%X  %s" % (insn_ea, disasm(insn_ea)))
    else:
        add("NO_FUNCTION_OWNER")
    add("")

def main():
    add("SILVER PALACE IOSTORE PROVIDER VTABLE TRACE")
    add("=" * 104)
    add("Database=%s" % clean(idc.get_root_filename(), 500))
    add("ImageBase=0x%X" % ida_nalt.get_imagebase())
    add("Read-only apart from report generation and guarded HYP_ function labels. No byte patches, process attachment, live-memory reads, or core scan.")
    add("Goal: resolve the provider wrapper vtable methods called at object offsets +0x38 and +0x60, and identify the static initializer argument/source object.")
    add("")

    if ida_nalt.get_imagebase() != EXPECTED_IMAGEBASE:
        add("ABORT: expected ImageBase 0x%X; no analysis performed." % EXPECTED_IMAGEBASE)
    else:
        for ea, label in TRACE_FUNCTIONS:
            dump_function(ea, label)
        for ea, label in VTABLES:
            dump_vtable(ea, label)
        for ea, label in DATA_TARGETS:
            dump_data_refs(ea, label)
        dump_callers_of_func(0x1010ECB74)
        dump_callsite(0x107D15B34, "static initializer calls sub_1010ECB74")
        dump_callsite(0x1010ECBEC, "provider wrapper installs final vtable and payload")
        dump_callsite(0x10237E710, "zero-GUID consumer invokes vtable +0x38 then +0x60")
        dump_callsite(0x10238D6F8, "IoStore mount invokes vtable +0x38")
        add("=" * 104)
        add("VIRTUAL METHOD IMPLEMENTATION FUNCTIONS")
        for start in sorted(function_queue):
            f = ida_funcs.get_func(start)
            if f:
                dump_function(start, "vtable implementation discovered from off_10B60ED38/off_10B60EDB8")
        add("")

    report = "\n".join(lines) + "\n"
    try:
        with open(OUTPUT, "w", encoding="utf-8") as handle:
            handle.write(report)
        add("REPORT_SAVED=" + OUTPUT)
    except Exception:
        add("REPORT_SAVE_ERROR")
        add(traceback.format_exc())
    try:
        subprocess.run(["pbcopy"], input=report, text=True, check=True)
        add("CLIPBOARD=YES")
    except Exception as exc:
        add("CLIPBOARD=NO: " + clean(exc))
    print("\n".join(lines[-56:]))

main()
