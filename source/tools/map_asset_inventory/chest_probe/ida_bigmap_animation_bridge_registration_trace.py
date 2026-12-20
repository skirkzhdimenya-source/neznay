import os
import datetime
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

EXPECTED_IMAGEBASE = 0x100000000
OUTPUT = "/tmp/SilverPalace_IDA_BigMap_Animation_Bridge_Registration_Trace.txt"
MAX_INSTRUCTIONS = 450
MAX_PSEUDOCODE_CHARS = 14000
MAX_CALLERS = 32
MAX_CALLEES = 60
CONTEXT_RADIUS = 28

TARGET_FUNCTIONS = (
    (0x104D8A560, "Only direct caller of the large PlayAnimation reflection-registration routine"),
    (0x105867C74, "WidgetAnimationPlayerDataExtension registration callback"),
    (0x105867D08, "WidgetAnimationPlayerDataExtension registration callback"),
    (0x1037A99C8, "Generic object-extension lookup used by sub_1058710E4"),
    (0x10587105C, "Caller of WidgetAnimationPlayerDataExtension accessor"),
    (0x1058712A8, "Caller of WidgetAnimationPlayerDataExtension accessor"),
    (0x10587142C, "Caller of WidgetAnimationPlayerDataExtension accessor"),
    (0x105873518, "Caller of WidgetAnimationPlayerDataExtension accessor"),
    (0x1058738A4, "Caller of WidgetAnimationPlayerDataExtension accessor"),
)

STRING_CONTEXTS = (
    (0x104CD60C8, "PlayAnimationForward reflected-name setup in sub_104CB7374"),
    (0x104CD6328, "PlayAnimation reflected-name setup in sub_104CB7374"),
)

STRING_DATA = (
    (0x10A3493B8, "AnimationInfoByName"),
    (0x10A3493CC, "AnimationInfoByName secondary field/name"),
    (0x10A3493E4, "AnimationObjectByName"),
    (0x10A3493FA, "AnimationObjectByName secondary field/name"),
)

DATA_START = 0x10BFED2A0
DATA_END = 0x10BFED430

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

def owner(ea):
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
        "SILVER PALACE BIGMAP ANIMATION BRIDGE REGISTRATION TRACE",
        "========================================================",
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

def dump_context(ea, label, radius=CONTEXT_RADIUS):
    add("")
    add("=" * 112)
    add("INSTRUCTION_CONTEXT 0x%X | %s" % (ea, clean(label)))
    func = ida_funcs.get_func(ea)
    if func is None:
        add("NO_FUNCTION_OWNER")
        add("INSTRUCTION=" + disasm(ea))
        return
    start = func.start_ea
    end = func.end_ea
    name = idc.get_func_name(start) or ("sub_%X" % start)
    add("OWNER=0x%X-0x%X | %s" % (start, end, clean(name)))
    try:
        items = list(idautils.FuncItems(start))
        if ea not in items:
            add("TARGET_EA_NOT_IN_FUNCITEMS")
            add("INSTRUCTION=" + disasm(ea))
            return
        index = items.index(ea)
        add("INSTRUCTION_INDEX=%d | TOTAL=%d | RADIUS=%d" % (index, len(items), radius))
        for item_ea in items[max(0, index - radius):min(len(items), index + radius + 1)]:
            marker = ">>" if item_ea == ea else "  "
            add("  %s 0x%X  %s" % (marker, item_ea, disasm(item_ea)))
    except Exception:
        add("CONTEXT_ERROR")
        add(traceback.format_exc())

def dump_function(requested_ea, label):
    add("")
    add("=" * 112)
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
            call_owner = owner(call_ea)
            if call_owner:
                callers.add((call_owner[0], call_owner[2], call_ea))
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
        for index, item_ea in enumerate(items):
            if index >= MAX_INSTRUCTIONS:
                add("DISASSEMBLY_TRUNCATED_AFTER=%d" % MAX_INSTRUCTIONS)
                break
            add("  0x%X  %s" % (item_ea, disasm(item_ea)))
            mnemonic = (idc.print_insn_mnem(item_ea) or "").upper()
            if mnemonic in ("BL", "BLR", "B") or mnemonic.startswith("BL"):
                try:
                    for target_ea in idautils.CodeRefsFrom(item_ea, False):
                        target_owner = owner(target_ea)
                        if target_owner:
                            callees[(target_owner[0], target_owner[2])] = item_ea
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

def dump_data_region():
    add("")
    add("=" * 112)
    add("ANIMATION NAME MAP DATA REGION")
    add("DATA_RANGE=0x%X-0x%X SIZE=0x%X" % (DATA_START, DATA_END, DATA_END - DATA_START))
    try:
        raw = ida_bytes.get_bytes(DATA_START, DATA_END - DATA_START)
        if raw is None:
            add("DATA_READ_FAILED")
            return
        raw = bytes(raw)
        add("RAW_HEX (16 bytes per row)")
        for offset in range(0, len(raw), 16):
            chunk = raw[offset:offset + 16]
            add("  0x%X: %s" % (
                DATA_START + offset,
                " ".join("%02X" % b for b in chunk)
            ))
        add("QWORD_VIEW")
        for ea in range(DATA_START, DATA_END - 7, 8):
            try:
                value = idc.get_qword(ea)
                target_name = idc.get_name(value) if value else ""
                target_string = ""
                if value:
                    try:
                        s = idc.get_strlit_contents(value, -1, idc.STRTYPE_C)
                        if s:
                            target_string = clean(s.decode("utf-8", "replace"), 180)
                    except Exception:
                        pass
                add("  0x%X -> 0x%016X%s%s" % (
                    ea,
                    value,
                    (" | NAME=" + clean(target_name, 240)) if target_name else "",
                    (" | STRING=" + target_string) if target_string else ""
                ))
            except Exception as exc:
                add("  0x%X | QWORD_ERROR=%s" % (ea, clean(exc, 300)))
    except Exception:
        add("DATA_REGION_ERROR")
        add(traceback.format_exc())

def dump_string_xrefs():
    add("")
    add("=" * 112)
    add("ANIMATION INFO/OBJECT NAME XREFS")
    for string_ea, label in STRING_DATA:
        add("")
        add("STRING_EA=0x%X | %s | %s" % (
            string_ea, clean(label), clean(idc.get_name(string_ea) or "<unnamed>", 300)
        ))
        try:
            refs = list(idautils.XrefsTo(string_ea))
        except Exception as exc:
            add("XREF_ENUMERATION_ERROR=" + clean(exc))
            continue
        add("XREF_COUNT=%d" % len(refs))
        for ref in refs[:40]:
            ref_owner = owner(ref.frm)
            add("  XREF 0x%X type=%s | OWNER=%s | %s" % (
                ref.frm,
                ref.type,
                clean(ref_owner[2] if ref_owner else "<data/outside function>", 320),
                disasm(ref.frm)
            ))
            if ref_owner is None:
                for qea in range(max(DATA_START, ref.frm - 0x10), min(DATA_END - 7, ref.frm + 0x18), 8):
                    try:
                        value = idc.get_qword(qea)
                        name = idc.get_name(value) if value else ""
                        add("      DATA 0x%X -> 0x%016X%s" % (
                            qea, value, (" | " + clean(name, 240)) if name else ""
                        ))
                    except Exception:
                        pass
        if len(refs) > 40:
            add("  XREFS_TRUNCATED_AFTER=40")

def main():
    imagebase = ida_nalt.get_imagebase()
    add("EXPECTED_IMAGEBASE=0x%X" % EXPECTED_IMAGEBASE)
    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORT: expected imagebase 0x%X, found 0x%X" % (EXPECTED_IMAGEBASE, imagebase))
        return "ABORTED_IMAGEBASE_MISMATCH"

    add("TARGET_FUNCTIONS=%d" % len(TARGET_FUNCTIONS))
    add("TASK: inspect the registration caller, extension callbacks/accessors and their direct consumers; inspect the AnimationInfoByName/AnimationObjectByName data table.")
    add("No name/comment delta is included. This probe only reads the active IDB.")
    save_report("RUNNING")

    dump_context(0x104CD60C8, "PlayAnimationForward reflected-name setup")
    save_report("RUNNING_STRING_CONTEXT_1")
    dump_context(0x104CD6328, "PlayAnimation reflected-name setup")
    save_report("RUNNING_STRING_CONTEXT_2")

    for index, (ea, label) in enumerate(TARGET_FUNCTIONS, 1):
        try:
            dump_function(ea, label)
            save_report("RUNNING_FUNCTION_%d_OF_%d" % (index, len(TARGET_FUNCTIONS)))
        except Exception:
            add("FUNCTION_DUMP_FATAL 0x%X" % ea)
            add(traceback.format_exc())
            save_report("FUNCTION_ERROR_%d_OF_%d" % (index, len(TARGET_FUNCTIONS)))

    dump_string_xrefs()
    save_report("RUNNING_DATA_XREFS")
    dump_data_region()
    add("")
    add("SUMMARY")
    add("-------")
    add("The PlayAnimation name references are reflection-registration candidates; this trace tests their local setup and associated data, not runtime playback.")
    add("The extension field names are inspected as metadata/data xrefs; their presence alone does not establish a playback call.")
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
