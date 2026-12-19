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

OUTPUT = "/tmp/SilverPalace_IoStore_Provider_Init_Consumers.txt"
EXPECTED_IMAGEBASE = 0x100000000
MAX_INSTRUCTIONS = 1400
MAX_XREFS = 160
MAX_PSEUDOCODE_CHARS = 52000

RENAME_TARGETS = (
    (0x107C06444, "HYP_IAS_KeyMaterialProvider_StaticInitThunk",
     "One-instruction static-initialization thunk called by the guarded accessor for the object supplying the zero-GUID 32-byte value."),
    (0x1010EAE64, "HYP_IAS_KeySubscriberList_GetSingleton",
     "Returns the global subscriber collection iterated by GUID/key update and registration paths."),
    (0x10110B79C, "HYP_IAS_GuidKeyRegistry_RegisterObserver",
     "Builds an observer wrapper around a callback and stores it in the registry's observer list."),
)

TRACE_FUNCTIONS = (
    (0x107C06444, "static initialization thunk for the key-material provider singleton"),
    (0x107C06440, "adjacent static initialization thunk for the subscriber-list singleton"),
    (0x109E6D5C8, "known static initializer for the adjacent subscriber-list singleton; compare object construction pattern"),
    (0x109E6D61C, "candidate adjacent initializer for the key-material provider singleton"),
    (0x10237E650, "first non-constructor caller of the key-material provider accessor"),
    (0x10238D078, "second non-constructor caller of the key-material provider accessor; also calls the GUID/key registry accessor"),
    (0x1023819AC, "another caller of the GUID/key registry accessor"),
    (0x10238A4D4, "another caller of the GUID/key registry accessor"),
    (0x1023B1870, "additional GUID/key registry accessor caller"),
    (0x10110B414, "GUID/key registry constructor that consumes the provider's 32-byte output"),
    (0x10110B79C, "observer registration helper used by the registry constructor"),
    (0x1010EAF38, "guarded accessor for the provider singleton"),
    (0x1010EAE64, "guarded accessor for the subscriber list"),
)

DATA_TARGETS = (
    (0x10D1DF698, "provider singleton storage returned by HYP_IAS_KeyMaterialProvider_GetSingleton"),
    (0x10D1DF418, "provider singleton initialization guard"),
    (0x10D1DF708, "subscriber-list singleton object"),
    (0x10D1DF410, "subscriber-list initialization guard"),
    (0x10D1E4560, "GUID/key registry singleton object"),
    (0x10D1E4168, "GUID/key registry initialization guard"),
)

CALLSITES = (
    (0x1010EAF5C, "provider accessor invokes provider static initializer"),
    (0x107C06444, "provider static initializer thunk branch"),
    (0x10237E6F4, "first external provider accessor call"),
    (0x10237E718, "first caller's second provider accessor call"),
    (0x10238D6DC, "second caller's provider accessor call"),
    (0x10238D700, "second caller's second provider accessor call"),
)

THUNK_ROOTS = (0x107C06444, 0x107C06440, 0x107C06660)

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
    for off in range(-6, 8):
        here = ea + off * 4
        if here >= 0:
            add("  0x%X  %s" % (here, disasm(here)))
    add("")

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

def dump_dynamic_thunk_targets():
    add("=" * 96)
    add("DYNAMIC THUNK TARGET FOLLOW-UP")
    seen = set()
    for root in THUNK_ROOTS:
        add("THUNK_ROOT=0x%X | %s" % (root, disasm(root)))
        try:
            targets = list(idautils.CodeRefsFrom(root, False))
        except Exception:
            targets = []
        for target in targets:
            func = owner(target)
            if func:
                key = func[0]
                add("  TARGET=0x%X | OWNER=0x%X-0x%X %s" % (
                    target, func[0], func[1], clean(func[2])
                ))
                if key not in seen and key not in [x[0] for x in TRACE_FUNCTIONS]:
                    seen.add(key)
            else:
                add("  TARGET=0x%X | %s" % (target, disasm(target)))
    add("DISCOVERED_OWNER_STARTS=" + ",".join("0x%X" % x for x in sorted(seen)))
    for start in sorted(seen):
        dump_function(start, "dynamically discovered static-initializer target")
    add("")

def main():
    add("SILVER PALACE IOSTORE PROVIDER INITIALIZER AND CONSUMERS TRACE")
    add("=" * 96)
    add("Database=%s" % clean(idc.get_root_filename(), 500))
    add("ImageBase=0x%X" % ida_nalt.get_imagebase())
    add("Read-only apart from guarded IDB function-name updates. No byte patches, process attachment, live-memory reads, or core scan.")
    add("Goal: resolve the static initializer behind provider singleton 0x10D1DF698, its concrete object setup, and its non-constructor callers.")
    add("")
    dump_rename_plan()
    for ea, label in TRACE_FUNCTIONS:
        dump_function(ea, label)
    dump_dynamic_thunk_targets()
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
