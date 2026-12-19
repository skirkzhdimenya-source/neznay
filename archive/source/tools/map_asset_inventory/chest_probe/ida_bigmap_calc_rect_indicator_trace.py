import re
import subprocess
import traceback

import ida_funcs
import ida_nalt
import ida_segment
import idautils
import idc

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

OUTPUT = "/tmp/SilverPalace_BigMap_CalcRectIndicator_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
TARGET_EA = 0x1073FB0D8
MAX_FUNCTION_INSTRUCTIONS = 1400
MAX_PSEUDOCODE_CHARS = 50000
MAX_CALLERS = 100
MAX_CALLEES = 120
MAX_STRING_HITS = 100
MAX_STRING_XREFS = 60

RELATED_FUNCTIONS = (
    (0x1073FB0D8, "USPMapSystem_CalcRectIndicator — exact native indicator calculation"),
    (0x1073FA770, "USPMapStatus_PosWorldToMap — coordinate input used by CalcRectIndicator wrapper"),
    (0x1073FAA78, "USPMapStatus_GetCurMapFrameSize — map frame dimensions"),
    (0x107419D4C, "USPMapSystem_RegisterLuaType — related Lua registration table; compare with CppMapSystem registration"),
)

STRING_RE = re.compile(
    r"(CalcRectIndicator|CalcEllipseIndicator|CppMapSystem|"
    r"RectLengthRatio|RectWidthRatio|LongAxisRatio|MinorAxisRatio|"
    r"GetCurWidgetCenterPos|GetCurUserWidgetSize|PosWorldToMap|"
    r"MapViewMgr|FramePointer|Panel_Arrow)",
    re.IGNORECASE
)

lines = []


def add(value=""):
    lines.append(str(value))


def clean(value, limit=1800):
    try:
        text = str(value).replace("\\r", " ").replace("\\n", " ")
    except Exception:
        text = "<?>"
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[:limit] + "...<truncated>"
    return text


def func_owner(ea):
    try:
        func = ida_funcs.get_func(ea)
        if func is None:
            return None
        return (
            func.start_ea,
            func.end_ea,
            idc.get_func_name(func.start_ea) or ("sub_%X" % func.start_ea)
        )
    except Exception:
        return None


def segment_name(ea):
    try:
        seg = ida_segment.getseg(ea)
        if seg is None:
            return "NO_SEGMENT"
        return "%s 0x%X-0x%X" % (
            idc.get_segm_name(seg.start_ea) or "?",
            seg.start_ea,
            seg.end_ea
        )
    except Exception:
        return "SEGMENT_ERROR"


def disasm(ea):
    try:
        return clean(idc.generate_disasm_line(ea, 0), 700)
    except Exception:
        return "DISASM_ERROR"


def dump_call_context(call_ea, owner_start, radius=7):
    try:
        items = list(idautils.FuncItems(owner_start))
        if call_ea not in items:
            return
        idx = items.index(call_ea)
        add("  CALL_CONTEXT owner=0x%X call=0x%X" % (owner_start, call_ea))
        for ea in items[max(0, idx - radius):min(len(items), idx + radius + 1)]:
            marker = ">>" if ea == call_ea else "  "
            add("    %s 0x%X  %s" % (marker, ea, disasm(ea)))
    except Exception as exc:
        add("  CALL_CONTEXT_ERROR " + clean(exc))


def dump_function(requested_ea, label, full=True):
    func = ida_funcs.get_func(requested_ea)
    add("")
    add("=" * 120)
    if func is None:
        add("FUNCTION 0x%X | NOT_DEFINED | %s" % (requested_ea, label))
        return

    start = func.start_ea
    end = func.end_ea
    name = idc.get_func_name(start) or ("sub_%X" % start)
    add("FUNCTION 0x%X-0x%X | %s" % (start, end, clean(name)))
    add("REQUESTED_EA=0x%X" % requested_ea)
    add("LABEL=" + clean(label))
    add("SEGMENT=" + segment_name(start))
    try:
        add("TYPE=" + clean(idc.get_type(start) or "<no type info>", 4000))
    except Exception:
        add("TYPE=<query unavailable>")
    try:
        comment = ida_funcs.get_func_cmt(func, 0) or ""
        if comment:
            add("FUNCTION_COMMENT=" + clean(comment, 3000))
    except Exception:
        pass

    callers = set()
    try:
        for call_ea in idautils.CodeRefsTo(start, False):
            owner = func_owner(call_ea)
            if owner:
                callers.add((owner[0], owner[2], call_ea))
    except Exception as exc:
        add("CALLER_ENUMERATION_ERROR=" + clean(exc))

    add("DIRECT_CALLERS=%d" % len(callers))
    for caller_start, caller_name, call_ea in sorted(callers)[:MAX_CALLERS]:
        add("  CALLER 0x%X | at 0x%X | %s | %s" % (
            caller_start, call_ea, clean(caller_name), disasm(call_ea)
        ))
        dump_call_context(call_ea, caller_start, radius=5)

    data_refs = []
    try:
        data_refs = list(idautils.DataRefsTo(start))
    except Exception:
        pass
    add("DATA_REFS_TO_FUNCTION=%d" % len(data_refs))
    for ref in data_refs[:MAX_STRING_XREFS]:
        add("  DATA_REF 0x%X | owner=%s | %s" % (
            ref,
            clean(func_owner(ref)[2] if func_owner(ref) else "<data>"),
            disasm(ref)
        ))

    callees = {}
    count = 0
    add("DISASSEMBLY")
    try:
        for ea in idautils.FuncItems(start):
            line = idc.generate_disasm_line(ea, 0) or ""
            add("  0x%X  %s" % (ea, clean(line, 700)))
            count += 1
            mnemonic = idc.print_insn_mnem(ea).upper()
            if mnemonic in ("BL", "BLR", "B") or mnemonic.startswith("BL"):
                try:
                    for target in idautils.CodeRefsFrom(ea, False):
                        target_owner = func_owner(target)
                        if target_owner:
                            callees[(target_owner[0], target_owner[2])] = ea
                except Exception:
                    pass
            if count >= MAX_FUNCTION_INSTRUCTIONS:
                add("DISASSEMBLY_TRUNCATED=%d" % MAX_FUNCTION_INSTRUCTIONS)
                break
    except Exception:
        add("DISASSEMBLY_ERROR")
        add(traceback.format_exc())

    add("DIRECT_CODE_TARGETS=%d" % len(callees))
    for (target_start, target_name), call_ea in sorted(callees.items())[:MAX_CALLEES]:
        add("  TARGET 0x%X | callsite=0x%X | %s" % (
            target_start, call_ea, clean(target_name)
        ))

    if ida_hexrays is not None:
        add("HEX-RAYS")
        try:
            pseudo = str(ida_hexrays.decompile(start))
            if len(pseudo) > MAX_PSEUDOCODE_CHARS:
                pseudo = pseudo[:MAX_PSEUDOCODE_CHARS] + "\\n...<pseudocode truncated>"
            add(pseudo)
        except Exception as exc:
            add("DECOMPILE_ERROR: " + clean(exc))
    else:
        add("HEX-RAYS_UNAVAILABLE")


def dump_related_strings():
    add("")
    add("=" * 120)
    add("RELATED STRING XREFS")
    add("--------------------")
    try:
        strings = list(idautils.Strings())
    except Exception as exc:
        add("STRING_ENUMERATION_ERROR=" + clean(exc))
        return

    hits = 0
    xref_count = 0
    for item in strings:
        try:
            value = str(item)
        except Exception:
            continue
        if not STRING_RE.search(value):
            continue
        hits += 1
        try:
            refs = list(idautils.XrefsTo(item.ea))
        except Exception:
            refs = []
        add("")
        add("STRING 0x%X | xrefs=%d | %s" % (
            item.ea, len(refs), clean(value, 500)
        ))
        for ref in refs[:MAX_STRING_XREFS]:
            owner = func_owner(ref.frm)
            xref_count += 1
            add("  XREF 0x%X | owner=%s | %s" % (
                ref.frm,
                clean(owner[2] if owner else "<data>"),
                disasm(ref.frm)
            ))
        if hits >= MAX_STRING_HITS:
            add("STRING_HITS_TRUNCATED=%d" % MAX_STRING_HITS)
            break
    add("STRING_SUMMARY hits=%d xrefs=%d" % (hits, xref_count))


def main():
    add("SILVER PALACE BIGMAP RECTANGLE INDICATOR TRACE")
    add("==============================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 500))
    imagebase = ida_nalt.get_imagebase()
    add("ImageBase=0x%X" % imagebase)
    add("READ_ONLY: no renames, patches, IDB writes, process attachment, live-memory reads, or game writes.")
    add("Existing IDA names/comments are reused; the target is already named USPMapSystem_CalcRectIndicator.")
    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORT: expected imagebase 0x%X, found 0x%X" % (EXPECTED_IMAGEBASE, imagebase))
        return

    for ea, label in RELATED_FUNCTIONS:
        dump_function(ea, label, full=(ea == TARGET_EA))

    dump_related_strings()

    add("")
    add("FINAL SUMMARY")
    add("-------------")
    add("Primary native target: 0x%X (USPMapSystem_CalcRectIndicator)" % TARGET_EA)
    add("Purpose: recover the exact rectangle-boundary test, edge position, and TargetAngle returned to BigMap Lua.")
    add("Compare native body with Lua call contract: mapX,mapY,centerX,centerY,widgetWidth,widgetHeight,RectLengthRatio,RectWidthRatio -> bInRect,targetX,targetY,targetAngle.")
    add("END OF TRACE")


try:
    main()
except Exception:
    add("FATAL SCRIPT ERROR")
    add(traceback.format_exc())

report = "\\n".join(lines) + "\\n"
try:
    with open(OUTPUT, "w", encoding="utf-8") as handle:
        handle.write(report)
    saved = "YES"
except Exception as exc:
    saved = "NO: " + clean(exc)

try:
    subprocess.run(["/usr/bin/pbcopy"], input=report, text=True, check=True, capture_output=True)
    clipboard = "YES"
except Exception as exc:
    clipboard = "NO: " + clean(exc)

print("REPORT_SAVE=" + saved + " | " + OUTPUT)
print("CLIPBOARD_COPY=" + clipboard)
print("REPORT_CHARS=%d" % len(report))
print(report)
