import re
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

OUTPUT = "/tmp/SilverPalace_SPMapStatus_Lua_Registration_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
MAX_INSTRUCTIONS = 700
MAX_PSEUDOCODE_CHARS = 30000
MAX_XREFS = 120
MAX_CALLERS = 80

EXPLICIT_FUNCTIONS = [
    (0x1074137B8, "USPMapStatus base/type initialization"),
    (0x1074139FC, "USPMapStatus Lua method registration"),
    (0x107415058, "Lua binding helper used for two-double setters"),
    (0x107414F1C, "Lua binding helper used for scalar setters"),
    (0x10742D264, "InitFunc_73225 global initializer"),
    (0x107419D4C, "Adjacent map-related type registration in InitFunc_73225"),
]

CALLBACKS = [
    (0x1073FA658, "SetMapType"),
    (0x1073FA660, "SetScaleMin"),
    (0x1073FA668, "SetScaleMax"),
    (0x1073FA670, "SetAlpha"),
    (0x1073FA678, "SetOffset"),
    (0x1073FA680, "SetMapImageOriginSize"),
    (0x1073FA688, "SetMapCenterPosInWorld"),
    (0x1073FA690, "SetPixelSizeRate"),
    (0x1073FA698, "SetScaleValue"),
    (0x1073FA6A0, "SetMaxOffset"),
    (0x1073FA6A8, "SetMinOffset"),
    (0x1073FA6B0, "SetMapWidgetSize"),
    (0x1073FA6B8, "SetMapSizeInWorld"),
    (0x1073FA6C0, "SetAlphaAtLocation"),
]

GLOBAL_OBJECTS = [
    (0x10D59E478, "global object passed to sub_1074137B8"),
    (0x10D59E480, "global object passed to sub_1074139FC"),
    (0x10D59E488, "adjacent global object passed to sub_107419D4C"),
    (0x10D45AEF0, "global 0.5/0.5 map-coordinate bias"),
]

METHOD_RE = re.compile(
    r"SetMapType|SetScaleMin|SetScaleMax|SetAlpha|SetOffset|"
    r"SetMapImageOriginSize|SetMapCenterPosInWorld|SetPixelSizeRate|"
    r"SetScaleValue|SetMaxOffset|SetMinOffset|SetMapWidgetSize|"
    r"SetMapSizeInWorld|SetAlphaAtLocation|USPMapStatus",
    re.IGNORECASE
)


def clean(value, limit=1800):
    try:
        text = str(value).replace("\r", " ").replace("\n", " ")
    except Exception:
        text = "<?>"
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[:limit] + "...<truncated>"
    return text


def add(value=""):
    lines.append(value)


def owner(ea):
    try:
        func = ida_funcs.get_func(ea)
        if func is None:
            return None
        return (
            func.start_ea,
            func.end_ea,
            idc.get_func_name(func.start_ea) or "sub_%X" % func.start_ea
        )
    except Exception:
        return None


def dump_xrefs(ea, label):
    add("")
    add("XREF TARGET 0x%X | %s" % (ea, label))
    try:
        refs = list(idautils.XrefsTo(ea, 0))
    except Exception:
        refs = []
        add("XREF_ENUMERATION_ERROR")
        add(traceback.format_exc())

    add("XREF_COUNT=%d" % len(refs))
    for ref in refs[:MAX_XREFS]:
        ref_owner = owner(ref.frm)
        disasm = idc.generate_disasm_line(ref.frm, 0) or ""
        if ref_owner:
            add("  REF 0x%X | FUNC=0x%X %s | type=%s | %s" % (
                ref.frm, ref_owner[0], clean(ref_owner[2], 400),
                getattr(ref, "type", "?"), clean(disasm, 500)
            ))
        else:
            add("  DATA_REF 0x%X | type=%s | %s" % (
                ref.frm, getattr(ref, "type", "?"), clean(disasm, 500)
            ))


def dump_function(requested_ea, label):
    func = ida_funcs.get_func(requested_ea)
    add("")
    add("=" * 108)
    if func is None:
        add("FUNCTION 0x%X | NOT_DEFINED | %s" % (requested_ea, label))
        return

    start = func.start_ea
    end = func.end_ea
    name = idc.get_func_name(start) or "sub_%X" % start
    add("FUNCTION 0x%X-0x%X | %s" % (start, end, clean(name)))
    add("REQUESTED_EA=0x%X" % requested_ea)
    add("LABEL=" + clean(label, 1000))

    callers = set()
    try:
        for ref in idautils.CodeRefsTo(start, False):
            ref_owner = owner(ref)
            if ref_owner:
                callers.add((ref_owner[0], ref_owner[2], ref))
    except Exception:
        pass

    add("CALLERS=%d" % len(callers))
    for caller_start, caller_name, call_ea in sorted(callers)[:MAX_CALLERS]:
        add("  CALLER 0x%X | at 0x%X | %s" % (
            caller_start, call_ea, clean(caller_name, 500)
        ))

    callees = {}
    count = 0
    add("DISASSEMBLY")
    try:
        for ea in idautils.FuncItems(start):
            disasm = idc.generate_disasm_line(ea, 0) or ""
            add("  0x%X  %s" % (ea, clean(disasm, 600)))
            count += 1
            try:
                mnem = idc.print_insn_mnem(ea).upper()
                if mnem in ("BL", "BLR", "B") or mnem.startswith("BL"):
                    for target in idautils.CodeRefsFrom(ea, False):
                        target_owner = owner(target)
                        if target_owner:
                            key = (target_owner[0], target_owner[2])
                            callees[key] = ea
            except Exception:
                pass
            if count >= MAX_INSTRUCTIONS:
                add("  DISASSEMBLY_TRUNCATED at %d instructions" % MAX_INSTRUCTIONS)
                break
    except Exception:
        add("DISASSEMBLY_ERROR")
        add(traceback.format_exc())

    add("DIRECT_CODE_TARGETS=%d" % len(callees))
    for (target_start, target_name), call_ea in sorted(callees.items()):
        add("  TARGET 0x%X | callsite=0x%X | %s" % (
            target_start, call_ea, clean(target_name, 500)
        ))

    if ida_hexrays is not None:
        add("HEX-RAYS")
        try:
            pseudocode = str(ida_hexrays.decompile(start))
            if len(pseudocode) > MAX_PSEUDOCODE_CHARS:
                pseudocode = pseudocode[:MAX_PSEUDOCODE_CHARS] + "\n...<pseudocode truncated>"
            add(pseudocode)
        except Exception as exc:
            add("DECOMPILE_ERROR: " + clean(exc))
    else:
        add("HEX-RAYS_UNAVAILABLE")


def main():
    add("SILVER PALACE SPMapStatus LUA REGISTRATION TRACE")
    add("================================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 500))
    imagebase = ida_nalt.get_imagebase()
    add("ImageBase=0x%X" % imagebase)
    add("Read-only IDA database analysis. No renames, patches, process attachment, live memory reads, or game writes.")
    add("Goal: resolve the USPMapStatus Lua type registration, the callback bridge, and global initializer references.")
    add("")

    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORT: expected ImageBase 0x%X, found 0x%X" % (
            EXPECTED_IMAGEBASE, imagebase
        ))
        return

    add("EXPLICIT FUNCTION TARGETS")
    add("-------------------------")
    for ea, label in EXPLICIT_FUNCTIONS + CALLBACKS:
        func = ida_funcs.get_func(ea)
        if func is None:
            add("TARGET 0x%X | NOT_DEFINED | %s" % (ea, label))
        else:
            add("TARGET 0x%X | START=0x%X END=0x%X | %s" % (
                ea, func.start_ea, func.end_ea, label
            ))

    add("")
    add("GLOBAL OBJECT REFERENCES")
    add("------------------------")
    for ea, label in GLOBAL_OBJECTS:
        dump_xrefs(ea, label)

    add("")
    add("SETTER CALLBACK REFERENCES")
    add("--------------------------")
    for ea, label in CALLBACKS:
        dump_xrefs(ea, label)

    add("")
    add("USPMapStatus METHOD STRINGS")
    add("---------------------------")
    string_hits = 0
    code_refs = 0
    try:
        all_strings = list(idautils.Strings())
    except Exception:
        all_strings = []
        add("STRING_ENUMERATION_ERROR")
        add(traceback.format_exc())

    for item in all_strings:
        try:
            value = str(item)
        except Exception:
            continue
        if not METHOD_RE.search(value):
            continue
        string_hits += 1
        try:
            refs = list(idautils.XrefsTo(item.ea, 0))
        except Exception:
            refs = []
        add("")
        add("STRING 0x%X | %s | xrefs=%d" % (
            item.ea, clean(value, 700), len(refs)
        ))
        for ref in refs[:MAX_XREFS]:
            ref_owner = owner(ref.frm)
            disasm = idc.generate_disasm_line(ref.frm, 0) or ""
            if ref_owner:
                code_refs += 1
                add("  XREF 0x%X | FUNC=0x%X %s | %s" % (
                    ref.frm, ref_owner[0], clean(ref_owner[2], 500),
                    clean(disasm, 500)
                ))
            else:
                add("  DATA_XREF 0x%X | %s" % (
                    ref.frm, clean(disasm, 500)
                ))

    add("")
    add("TARGET FUNCTION BODIES")
    add("----------------------")
    for ea, label in EXPLICIT_FUNCTIONS + CALLBACKS:
        dump_function(ea, label)

    add("")
    add("FINAL SUMMARY")
    add("-------------")
    add("Explicit type/bridge functions: %d" % len(EXPLICIT_FUNCTIONS))
    add("Setter callbacks: %d" % len(CALLBACKS))
    add("Global objects examined: %d" % len(GLOBAL_OBJECTS))
    add("MapStatus-related strings: %d" % string_hits)
    add("Code xrefs from those strings: %d" % code_refs)
    add("END OF TRACE")


lines = []
main()
report = "\n".join(lines) + "\n"

try:
    with open(OUTPUT, "w", encoding="utf-8") as handle:
        handle.write(report)
    saved = "YES"
except Exception as exc:
    saved = "NO: " + clean(exc)

try:
    subprocess.run(["/usr/bin/pbcopy"], input=report, text=True, check=True)
    clipboard = "YES"
except Exception as exc:
    clipboard = "NO: " + clean(exc)

print("Saved: " + OUTPUT + " | " + saved)
print("Clipboard: " + clipboard)
print("Report chars: %d" % len(report))
