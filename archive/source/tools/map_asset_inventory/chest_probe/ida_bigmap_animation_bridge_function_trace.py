import os
import datetime
import traceback
import subprocess

import ida_funcs
import ida_nalt
import idautils
import idc

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

EXPECTED_IMAGEBASE = 0x100000000
OUTPUT = "/tmp/SilverPalace_IDA_BigMap_Animation_Bridge_Function_Trace.txt"
MAX_INSTRUCTIONS = 1400
MAX_PSEUDOCODE_CHARS = 22000
MAX_CALLERS = 40
MAX_CALLEES = 80

TARGETS = (
    (0x104CB7374, "Function referencing PlayAnimationForward and PlayAnimation UTF-16LE names"),
    (0x105867BC4, "Function referencing WidgetAnimationPlayerDataExtension"),
    (0x105867D10, "Function referencing WidgetAnimationPlayerDataExtension"),
    (0x1058710E4, "Function referencing WidgetAnimationPlayerDataExtension"),
    (0x1063D8AF8, "Function referencing SPUserWidgetBase"),
    (0x1063D8BB4, "Function referencing SPUserWidgetBase"),
)

lines = []

def add(value=""):
    lines.append(str(value))

def clean(value, limit=1800):
    try:
        result = str(value).replace("\r", " ").replace("\n", " ")
    except Exception:
        result = "<?>"
    result = " ".join(result.split())
    if len(result) > limit:
        result = result[:limit] + "...<truncated>"
    return result

def function_owner(ea):
    try:
        func = ida_funcs.get_func(ea)
        if func is None:
            return None
        name = idc.get_func_name(func.start_ea) or ("sub_%X" % func.start_ea)
        return func.start_ea, func.end_ea, name
    except Exception:
        return None

def disasm(ea):
    try:
        return clean(idc.generate_disasm_line(ea, 0), 700)
    except Exception as exc:
        return "DISASM_ERROR: " + clean(exc, 500)

def save_report(status):
    header = [
        "SILVER PALACE BIGMAP ANIMATION BRIDGE FUNCTION TRACE",
        "====================================================",
        "READ_ONLY: no IDB renames, comments, patches, process attachment, live-memory reads, or game writes.",
        "Database: " + clean(ida_nalt.get_root_filename()),
        "ImageBase: 0x%X" % ida_nalt.get_imagebase(),
        "Generated: " + datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "Output: " + OUTPUT,
        "Status: " + status,
        "",
    ]
    report = "\n".join(header + lines) + "\n"
    with open(OUTPUT, "w", encoding="utf-8") as handle:
        handle.write(report)
        handle.flush()
    return report

def dump_function(requested_ea, label):
    add("")
    add("=" * 116)
    add("REQUESTED_FUNCTION 0x%X | %s" % (requested_ea, clean(label)))
    func = ida_funcs.get_func(requested_ea)
    if func is None:
        add("FUNCTION_NOT_DEFINED_AT_TARGET")
        return
    start = func.start_ea
    end = func.end_ea
    name = idc.get_func_name(start) or ("sub_%X" % start)
    add("FUNCTION=0x%X-0x%X | %s | SIZE=0x%X" % (start, end, clean(name), end - start))
    try:
        add("TYPE=" + clean(idc.get_type(start) or "<no type info>", 6000))
    except Exception as exc:
        add("TYPE_READ_ERROR=" + clean(exc))
    try:
        comment = ida_funcs.get_func_cmt(func, 0) or ""
        add("FUNCTION_COMMENT=" + clean(comment, 3000) if comment else "FUNCTION_COMMENT=<none>")
    except Exception as exc:
        add("FUNCTION_COMMENT_READ_ERROR=" + clean(exc))

    callers = set()
    try:
        for call_ea in idautils.CodeRefsTo(start, False):
            owner = function_owner(call_ea)
            if owner:
                callers.add((owner[0], owner[2], call_ea))
    except Exception as exc:
        add("CALLER_ENUMERATION_ERROR=" + clean(exc))
    add("DIRECT_CALLERS=%d" % len(callers))
    for caller_start, caller_name, call_ea in sorted(callers)[:MAX_CALLERS]:
        add("  CALLER 0x%X | AT=0x%X | %s | %s" % (
            caller_start, call_ea, clean(caller_name, 320), disasm(call_ea)
        ))
    if len(callers) > MAX_CALLERS:
        add("CALLERS_TRUNCATED_AFTER=%d" % MAX_CALLERS)

    callees = {}
    add("DISASSEMBLY")
    try:
        items = list(idautils.FuncItems(start))
        add("INSTRUCTION_COUNT=%d" % len(items))
        for index, ea in enumerate(items):
            if index >= MAX_INSTRUCTIONS:
                add("DISASSEMBLY_TRUNCATED_AFTER=%d" % MAX_INSTRUCTIONS)
                break
            add("  0x%X  %s" % (ea, disasm(ea)))
            mnemonic = (idc.print_insn_mnem(ea) or "").upper()
            if mnemonic in ("BL", "BLR", "B") or mnemonic.startswith("BL"):
                try:
                    for target in idautils.CodeRefsFrom(ea, False):
                        owner = function_owner(target)
                        if owner:
                            callees[(owner[0], owner[2])] = ea
                except Exception:
                    pass
    except Exception:
        add("DISASSEMBLY_ERROR")
        add(traceback.format_exc())

    add("DIRECT_CODE_TARGETS=%d" % len(callees))
    for (target_start, target_name), call_ea in sorted(callees.items())[:MAX_CALLEES]:
        add("  CALLEE 0x%X | CALLSITE=0x%X | %s" % (
            target_start, call_ea, clean(target_name, 320)
        ))

    if ida_hexrays is not None:
        add("HEX-RAYS")
        try:
            pseudo = str(ida_hexrays.decompile(start))
            if len(pseudo) > MAX_PSEUDOCODE_CHARS:
                pseudo = pseudo[:MAX_PSEUDOCODE_CHARS] + "\n...<pseudocode truncated>"
            add(pseudo)
        except Exception as exc:
            add("DECOMPILE_ERROR=" + clean(exc, 1200))
    else:
        add("HEX-RAYS_UNAVAILABLE")

def main():
    imagebase = ida_nalt.get_imagebase()
    add("EXPECTED_IMAGEBASE=0x%X" % EXPECTED_IMAGEBASE)
    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORT: expected imagebase 0x%X, found 0x%X" % (EXPECTED_IMAGEBASE, imagebase))
        return "ABORTED_IMAGEBASE_MISMATCH"

    add("TARGET_FUNCTIONS=%d" % len(TARGETS))
    add("Purpose: inspect the native methods that reference the exact reflection/registration strings from the completed bridge scan.")
    add("No name/comment delta is included. Existing IDB names and comments are only read.")
    save_report("RUNNING")

    for index, (ea, label) in enumerate(TARGETS, 1):
        try:
            dump_function(ea, label)
            save_report("RUNNING_FUNCTION_%d_OF_%d" % (index, len(TARGETS)))
        except Exception:
            add("FUNCTION_DUMP_FATAL 0x%X" % ea)
            add(traceback.format_exc())
            save_report("FUNCTION_ERROR_%d_OF_%d" % (index, len(TARGETS)))

    add("")
    add("=" * 116)
    add("STRING XREF INSTRUCTION CHECKS")
    string_xrefs = (
        (0x104CD60C8, "PlayAnimationForward string reference"),
        (0x104CD6328, "PlayAnimation string reference"),
        (0x105867C30, "WidgetAnimationPlayerDataExtension string reference"),
        (0x105867D7C, "WidgetAnimationPlayerDataExtension string reference"),
        (0x105871158, "WidgetAnimationPlayerDataExtension string reference"),
        (0x105871228, "WidgetAnimationPlayerDataExtension string reference"),
        (0x1063D8B60, "SPUserWidgetBase string reference"),
        (0x1063D8C20, "SPUserWidgetBase string reference"),
    )
    for ea, label in string_xrefs:
        owner = function_owner(ea)
        add("XREF_SITE 0x%X | %s | OWNER=%s | %s" % (
            ea, label, clean(owner[2] if owner else "<outside function>", 320), disasm(ea)
        ))
    add("")
    add("SUMMARY")
    add("-------")
    add("Requested functions=%d" % len(TARGETS))
    add("This is static IDB analysis only; xrefs to strings are not themselves proof of runtime calls to play animations.")
    add("END OF READ-ONLY TRACE")
    return "COMPLETE"

status = "NOT_STARTED"
try:
    status = main()
except Exception:
    status = "ERROR"
    add("FATAL_SCRIPT_ERROR")
    add(traceback.format_exc())

try:
    report = save_report(status)
    try:
        subprocess.run(["/usr/bin/pbcopy"], input=report, text=True, check=True, capture_output=True)
        print("CLIPBOARD_COPY=YES")
    except Exception as exc:
        print("CLIPBOARD_COPY=NO: " + clean(exc))
    print("REPORT_SAVE=" + OUTPUT)
    print("REPORT_CHARS=%d" % len(report))
    print(report)
except Exception:
    print("FINAL_REPORT_WRITE_FAILED")
    traceback.print_exc()
