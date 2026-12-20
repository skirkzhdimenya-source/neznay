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

OUTPUT = "/tmp/SilverPalace_IoStore_Provider_Callback_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
TARGET_CALLBACK = 0x107D14EBC
STATIC_INITIALIZER = 0x107D15AF8
MAX_INSTRUCTIONS = 2400
MAX_PSEUDOCODE_CHARS = 52000
MAX_REFS = 100
MAX_CALLEE_FUNCTIONS = 64
MAX_DATA_TARGETS = 100

lines = []
data_refs = {}
direct_targets = set()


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


def dump_callers(ea):
    try:
        refs = list(idautils.CodeRefsTo(ea, False))
    except Exception:
        refs = []
    add("CODE_CALLERS=%d" % len(refs))
    for ref in refs[:MAX_REFS]:
        f = owner(ref)
        if f:
            add("  FROM 0x%X | FUNC 0x%X-0x%X %s | %s" % (
                ref, f[0], f[1], clean(f[2]), disasm(ref)
            ))
        else:
            add("  FROM 0x%X | %s" % (ref, disasm(ref)))


def record_data_refs(insn_ea):
    try:
        refs = list(idautils.DataRefsFrom(insn_ea))
    except Exception:
        refs = []
    for target in refs:
        data_refs.setdefault(target, []).append((insn_ea, disasm(insn_ea)))


def dump_function(ea, label, with_pseudocode=True, collect=True):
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
    dump_callers(start)
    add("DISASSEMBLY")
    count = 0
    local_targets = set()
    for insn_ea in idautils.FuncItems(start):
        if count >= MAX_INSTRUCTIONS:
            add("  ... DISASSEMBLY_TRUNCATED at %d instructions" % MAX_INSTRUCTIONS)
            break
        mnemonic = (idc.print_insn_mnem(insn_ea) or "").upper()
        add("  0x%X  %s" % (insn_ea, disasm(insn_ea)))
        count += 1
        if collect:
            record_data_refs(insn_ea)
        if mnemonic in ("BL", "B"):
            try:
                for target in idautils.CodeRefsFrom(insn_ea, False):
                    tf = owner(target)
                    if tf and tf[0] != start:
                        local_targets.add(tf[0])
            except Exception:
                pass
    add("DIRECT_CALL_OR_TAIL_TARGETS=%d" % len(local_targets))
    for target in sorted(local_targets):
        tf = owner(target)
        if tf:
            add("  0x%X | FUNC 0x%X-0x%X %s" % (
                target, tf[0], tf[1], clean(tf[2])
            ))
            if collect:
                direct_targets.add(tf[0])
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


def dump_data_target(ea):
    add("-" * 104)
    name = idc.get_name(ea) or "<unnamed>"
    add("DATA_REFERENCE_TARGET=0x%X | %s | SEG=%s" % (
        ea, clean(name), idc.get_segm_name(ea) or "?"
    ))
    try:
        s = idc.get_strlit_contents(ea, -1, idc.STRTYPE_C)
        if s:
            if isinstance(s, bytes):
                try:
                    decoded = s.decode("utf-8")
                except Exception:
                    decoded = s.decode("latin-1", "replace")
            else:
                decoded = str(s)
            add("STRING_C=" + clean(decoded, 1200))
    except Exception:
        pass
    if ida_bytes.is_loaded(ea) and ida_bytes.is_loaded(ea + 7):
        try:
            add("QWORD_AT_TARGET=0x%016X" % idc.get_qword(ea))
        except Exception:
            pass
    if ida_bytes.is_loaded(ea):
        try:
            raw = ida_bytes.get_bytes(ea, 32)
            if raw:
                add("BYTES_32=" + raw.hex())
        except Exception:
            pass
    refs = data_refs.get(ea, [])
    add("REFERENCED_FROM=%d" % len(refs))
    for frm, text in refs[:MAX_REFS]:
        f = owner(frm)
        if f:
            add("  FROM 0x%X | FUNC 0x%X %s | %s" % (
                frm, f[0], clean(f[2]), text
            ))
        else:
            add("  FROM 0x%X | %s" % (frm, text))
    add("")


def dump_xrefs_to_function(ea, label):
    add("=" * 104)
    add("FUNCTION XREF SUMMARY: %s @ 0x%X" % (label, ea))
    dump_callers(ea)
    try:
        refs = list(idautils.XrefsTo(ea))
    except Exception:
        refs = []
    add("ALL_XREFS_TO=%d" % len(refs))
    for xr in refs[:MAX_REFS]:
        add("  FROM 0x%X TYPE=%s | %s" % (
            xr.frm, getattr(xr, "type", "?"), disasm(xr.frm)
        ))
    add("")


def main():
    add("SILVER PALACE IOSTORE PROVIDER CALLBACK TRACE")
    add("=" * 104)
    add("Database=%s" % clean(idc.get_root_filename(), 500))
    add("ImageBase=0x%X" % ida_nalt.get_imagebase())
    add("Read-only apart from report generation. No IDB function renames, byte patches, process attachment, live-memory reads, or core scan.")
    add("Goal: trace the exact callback stored at provider-wrapper offset +0x18 and invoked by final-vtable method +0x60.")
    add("Callback EA=0x%X | passed by InitFunc_83958 as sub_107D14EBC" % TARGET_CALLBACK)
    add("")

    if ida_nalt.get_imagebase() != EXPECTED_IMAGEBASE:
        add("ABORT: expected ImageBase 0x%X; no analysis performed." % EXPECTED_IMAGEBASE)
    else:
        dump_function(STATIC_INITIALIZER, "static initializer that passes the callback into the wrapper")
        dump_function(TARGET_CALLBACK, "concrete zero-GUID 32-byte key-material callback")

        dump_xrefs_to_function(TARGET_CALLBACK, "provider callback")

        callees = sorted(direct_targets)
        add("=" * 104)
        add("DIRECT CALLEE FUNCTION DETAILS")
        add("CALLEE_COUNT=%d" % len(callees))
        for target in callees[:MAX_CALLEE_FUNCTIONS]:
            dump_function(target, "direct callee of provider callback", with_pseudocode=True, collect=True)
        if len(callees) > MAX_CALLEE_FUNCTIONS:
            add("CALLEE_DUMP_TRUNCATED=%d" % (len(callees) - MAX_CALLEE_FUNCTIONS))

        add("=" * 104)
        add("DATA / STRING REFERENCES DISCOVERED")
        targets = sorted(data_refs)
        add("DATA_TARGET_COUNT=%d" % len(targets))
        for target in targets[:MAX_DATA_TARGETS]:
            dump_data_target(target)
        if len(targets) > MAX_DATA_TARGETS:
            add("DATA_TARGET_DUMP_TRUNCATED=%d" % (len(targets) - MAX_DATA_TARGETS))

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
    print("\n".join(lines[-72:]))


main()
