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

OUTPUT = "/tmp/SilverPalace_IoStore_Registry_API_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
MAX_INSTRUCTIONS = 700
MAX_XREFS = 160
MAX_PSEUDOCODE_CHARS = 42000

RENAME_TARGETS = (
    (0x10110BC9C, "HYP_IAS_GuidKeyRegistry_GetSingleton",
     "Returns the guarded global object passed to the GUID/key insertion routine; exact class identity is unconfirmed."),
    (0x10110B55C, "HYP_IAS_GuidKeyRegistry_StoreAndNotify",
     "Uses a 16-byte GUID as a hash key, inserts the supplied value on a miss, and notifies registered objects through vtable +0x68."),
)

TRACE_FUNCTIONS = (
    (0x10110B414, "registry API caller of the GUID/key insertion helper"),
    (0x10110B55C, "GUID/key hash-table insertion and subscriber notification"),
    (0x10110B79C, "adjacent registry API"),
    (0x10110B93C, "registry lookup/API candidate"),
    (0x10110BC9C, "guarded singleton accessor for the GUID/key registry candidate"),
    (0x1010EAE64, "second guarded global accessor used by the IAS key handler"),
    (0x10112598C, "generic container insertion helper used by the GUID/key registry"),
    (0x10110ADEC, "adjacent registry/container caller A"),
    (0x10110AFA8, "adjacent registry/container caller B"),
    (0x104FF9480, "other caller of the second global accessor"),
)

DATA_TARGETS = (
    (0x10D1E4560, "global object returned by HYP_IAS_GuidKeyRegistry_GetSingleton"),
    (0x10D1E4168, "initialization guard for the GUID/key registry singleton"),
    (0x10D1DF708, "global object returned by sub_1010EAE64"),
    (0x10D1DF410, "initialization guard for the second global object"),
)

CALLSITES = (
    (0x1023BAA7C, "IAS GUID:key parser obtains the GUID/key registry singleton"),
    (0x1023BAA84, "IAS parser dispatches GUID and key into registry API"),
    (0x1023BAA8C, "IAS parser obtains the second global object"),
    (0x1023BAAE0, "subscriber virtual method at vtable offset +0x68"),
    (0x10110B6E8, "subscriber virtual method at vtable offset +0x68 inside registry insertion"),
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
        return clean(idc.generate_disasm_line(ea, 0) or "<no disasm>", 260)
    except Exception as exc:
        return "DISASM_ERROR=" + clean(exc)

def dump_rename_plan():
    add("=" * 96)
    add("GUARDED IDA FUNCTION RENAMES")
    add("Only exact auto-generated sub_<EA> names are eligible. Existing custom/user names are never overwritten.")
    add("All new names retain HYP_ until the full class/API semantics are independently confirmed.")
    imagebase = ida_nalt.get_imagebase()
    add("IMAGEBASE=0x%X EXPECTED=0x%X" % (imagebase, EXPECTED_IMAGEBASE))
    if imagebase != EXPECTED_IMAGEBASE:
        add("RENAME_ABORTED: wrong database/image base; no names changed.")
        add("")
        return

    for ea, new_name, reason in RENAME_TARGETS:
        func = ida_funcs.get_func(ea)
        if func is None or func.start_ea != ea:
            add("SKIP_NO_EXACT_FUNCTION 0x%X -> %s" % (ea, new_name))
            continue
        old_name = idc.get_name(ea) or ""
        default_name = "sub_%X" % ea
        if old_name == new_name:
            add("OK_ALREADY 0x%X | %s | %s" % (ea, new_name, reason))
        elif old_name.lower() != default_name.lower():
            add("SKIP_CUSTOM 0x%X | current=%s | proposed=%s | preserved | %s" % (
                ea, old_name, new_name, reason
            ))
        else:
            try:
                changed = idc.set_name(ea, new_name, idc.SN_CHECK)
                actual = idc.get_name(ea) or ""
                if changed and actual == new_name:
                    add("RENAMED 0x%X | %s -> %s | %s" % (ea, old_name, actual, reason))
                elif actual == new_name:
                    add("RENAMED_VERIFIED 0x%X | %s -> %s | %s" % (ea, old_name, actual, reason))
                else:
                    add("RENAME_FAILED 0x%X | old=%s | actual=%s | proposed=%s" % (
                        ea, old_name, actual, new_name
                    ))
            except Exception:
                add("RENAME_ERROR 0x%X | %s -> %s" % (ea, old_name, new_name))
                add(traceback.format_exc())
    add("")

def dump_refs_to(ea):
    try:
        refs = list(idautils.CodeRefsTo(ea, False))
    except Exception:
        refs = []
    add("CODE_CALLERS=%d" % len(refs))
    for ref in refs[:MAX_XREFS]:
        func = owner(ref)
        if func:
            add("  FROM 0x%X | FUNC 0x%X-0x%X %s | %s" % (
                ref, func[0], func[1], clean(func[2]), disasm(ref)
            ))
        else:
            add("  FROM 0x%X | %s" % (ref, disasm(ref)))

def dump_function(ea, label):
    add("=" * 96)
    add("TARGET: " + label)
    func = ida_funcs.get_func(ea)
    if func is None:
        add("FUNCTION_NOT_DEFINED_AT_0x%X" % ea)
        add("")
        return
    start, end = func.start_ea, func.end_ea
    name = idc.get_func_name(start) or ("sub_%X" % start)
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
        target_func = owner(target)
        if target_func:
            add("  0x%X | FUNC 0x%X-0x%X %s" % (
                target, target_func[0], target_func[1], clean(target_func[2])
            ))
        else:
            add("  0x%X | %s" % (target, disasm(target)))
    if ida_hexrays is not None:
        add("PSEUDOCODE")
        try:
            if ida_hexrays.init_hexrays_plugin():
                cfunc = ida_hexrays.decompile(start)
                if cfunc is None:
                    add("  DECOMPILE_RETURNED_NONE")
                else:
                    code = str(cfunc)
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
    add("=" * 96)
    add("DATA TARGET: %s @ 0x%X" % (label, ea))
    try:
        refs = list(idautils.XrefsTo(ea))
    except Exception:
        refs = []
    add("XREF_COUNT=%d" % len(refs))
    for xr in refs[:MAX_XREFS]:
        func = owner(xr.frm)
        if func:
            add("  FROM 0x%X | FUNC 0x%X-0x%X %s | %s" % (
                xr.frm, func[0], func[1], clean(func[2]), disasm(xr.frm)
            ))
        else:
            add("  FROM 0x%X | %s | %s" % (
                xr.frm, idc.get_segm_name(xr.frm) or "?", disasm(xr.frm)
            ))
    add("")

def dump_callsite(ea, label):
    add("-" * 96)
    add("CALLSITE 0x%X | %s" % (ea, label))
    func = owner(ea)
    if func:
        add("OWNER=0x%X-0x%X %s" % (func[0], func[1], clean(func[2])))
    for off in range(-5, 6):
        here = ea + off * 4
        if here >= 0:
            add("  0x%X  %s" % (here, disasm(here)))
    add("")

def main():
    add("SILVER PALACE IOSTORE REGISTRY API TRACE")
    add("=" * 96)
    add("Database=%s" % clean(idc.get_root_filename(), 500))
    add("ImageBase=0x%X" % ida_nalt.get_imagebase())
    add("Read-only apart from guarded IDB function-name updates. No byte patches, process attachment, live-memory reads, or core scan.")
    add("Purpose: determine the GUID/key registry API, its lookup behavior, and the subscriber objects receiving +0x68 callbacks.")
    add("")
    dump_rename_plan()
    for ea, label in TRACE_FUNCTIONS:
        dump_function(ea, label)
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
    print("\n".join(lines[-35:]))

main()
