import subprocess
import traceback

import ida_funcs
import ida_nalt
import idautils
import idc

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

OUTPUT = "/tmp/SilverPalace_IoStore_Provider_Lazy_Factory_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
MAX_INSTRUCTIONS = 2400
MAX_XREFS = 240
MAX_PSEUDOCODE_CHARS = 85000

TRACE_FUNCTIONS = (
    (0x1010EAF70, "cleanup callback registered for the provider singleton by its static initializer"),
    (0x1010ECB74, "only non-accessor function referencing the provider singleton pointer storage; inspect for lazy construction or retrieval"),
    (0x109E6D790, "additional provider singleton initializer/cleanup path that clears the global pointer"),
    (0x109E6D61C, "primary provider singleton static initializer"),
    (0x1010EAF38, "guarded provider singleton accessor"),
    (0x10237E650, "provider consumer that returns provider key material for a zero GUID"),
    (0x10238D078, "IoStore mount path that may request provider key material for a zero GUID"),
    (0x10110B414, "GUID/key registry constructor that calls provider vtable +0x38 and +0x60"),
)

DATA_TARGETS = (
    (0x10D1DF698, "provider singleton pointer storage"),
    (0x10D1DF6A0, "provider singleton adjacent state/flag"),
    (0x10D1DF418, "provider singleton static initialization guard"),
)

CALLSITES = (
    (0x1010ECBA0, "provider global pointer page reference inside sub_1010ECB74"),
    (0x1010ECBA8, "provider global pointer load inside sub_1010ECB74"),
    (0x1010ECBC8, "provider global pointer address reference inside sub_1010ECB74"),
    (0x1010ECBEC, "provider global pointer load inside sub_1010ECB74"),
    (0x1010ECC2C, "provider global pointer page reference inside sub_1010ECB74"),
    (0x109E6D638, "static initializer zeroes provider global pointer"),
    (0x109E6D640, "static initializer registers provider cleanup callback"),
    (0x109E6D7AC, "secondary initializer/cleanup path zeroes provider global pointer"),
)

lines = []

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
    return (start, func.end_ea, idc.get_func_name(start) or ("sub_%X" % start))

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

def dump_function(ea, label):
    add("=" * 104)
    add("TARGET: " + label)
    f = ida_funcs.get_func(ea)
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
    if ida_hexrays is not None:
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
    else:
        add("PSEUDOCODE=IDA_HEXRAYS_IMPORT_UNAVAILABLE")
    add("")

def dump_data_refs(ea, label):
    add("=" * 104)
    add("DATA TARGET: %s @ 0x%X" % (label, ea))
    try:
        refs = list(idautils.XrefsTo(ea))
    except Exception:
        refs = []
    add("XREF_COUNT=%d" % len(refs))
    function_starts = set()
    for xr in refs[:MAX_XREFS]:
        f = owner(xr.frm)
        if f:
            function_starts.add(f[0])
            add("  FROM 0x%X | FUNC 0x%X-0x%X %s | %s" % (
                xr.frm, f[0], f[1], clean(f[2]), disasm(xr.frm)
            ))
        else:
            add("  FROM 0x%X | %s | %s" % (
                xr.frm, idc.get_segm_name(xr.frm) or "?", disasm(xr.frm)
            ))
    add("REFERENCING_FUNCTION_STARTS=" + ",".join("0x%X" % x for x in sorted(function_starts)))
    add("")

def dump_callsite(ea, label):
    add("-" * 104)
    add("CALLSITE 0x%X | %s" % (ea, label))
    f = owner(ea)
    if f:
        add("OWNER=0x%X-0x%X %s" % (f[0], f[1], clean(f[2])))
    for off in range(-9, 10):
        here = ea + off * 4
        if here >= 0:
            add("  0x%X  %s" % (here, disasm(here)))
    add("")

def dump_pointer_writers():
    add("=" * 104)
    add("PROVIDER GLOBAL POINTER READ/WRITE CLASSIFICATION")
    try:
        refs = list(idautils.XrefsTo(0x10D1DF698))
    except Exception:
        refs = []
    add("ALL_XREFS=%d" % len(refs))
    for xr in refs:
        f = owner(xr.frm)
        line = disasm(xr.frm)
        if f:
            add("0x%X | %s | FUNC=0x%X %s" % (
                xr.frm, line, f[0], clean(f[2])
            ))
        else:
            add("0x%X | %s" % (xr.frm, line))
    add("NOTE: Inspect the exact instruction (LDR/STR/ADRL/ADRP) and surrounding sequence; address materialization alone is not a read or write.")
    add("")

def main():
    add("SILVER PALACE IOSTORE PROVIDER LAZY FACTORY TRACE")
    add("=" * 104)
    add("Database=%s" % clean(idc.get_root_filename(), 500))
    add("ImageBase=0x%X" % ida_nalt.get_imagebase())
    add("Read-only apart from report generation. No byte patches, process attachment, live-memory reads, or core scan.")
    add("Primary targets: provider cleanup callback, provider pointer consumers/writers, and the zero-GUID IoStore mount path.")
    add("")

    if ida_nalt.get_imagebase() != EXPECTED_IMAGEBASE:
        add("ABORT: expected ImageBase 0x%X; no analysis performed." % EXPECTED_IMAGEBASE)
    else:
        for ea, label in TRACE_FUNCTIONS:
            dump_function(ea, label)
        dump_pointer_writers()
        for ea, label in DATA_TARGETS:
            dump_data_refs(ea, label)
        for ea, label in CALLSITES:
            dump_callsite(ea, label)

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
    print("\n".join(lines[-48:]))

main()
