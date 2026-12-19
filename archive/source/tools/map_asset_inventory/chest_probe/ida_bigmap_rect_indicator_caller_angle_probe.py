import re
import subprocess
import traceback

import ida_funcs
import ida_nalt
import ida_name
import ida_segment
import idautils
import idc

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

OUTPUT = "/tmp/SilverPalace_BigMap_RectIndicator_Caller_Angle_Probe.txt"
EXPECTED_IMAGEBASE = 0x100000000
TARGETS = (
    (0x10615A338, "sole direct caller of USPMapSystem_CalcRectIndicator; inspect argument setup and upstream values"),
    (0x100FAE7B4, "angle helper called by USPMapSystem_CalcRectIndicator; determine exact mathematical operation and axis convention"),
    (0x1073FB0D8, "USPMapSystem_CalcRectIndicator; inspect exact helper callsite and native argument/output handling"),
)
MAX_INSTRUCTIONS = 1800
MAX_PSEUDOCODE_CHARS = 42000
MAX_CALLERS = 80
MAX_CALLEES = 100
MAX_STRING_HITS = 80
MAX_STRING_XREFS = 24
COMMENT_MARKER = "[SPMAP-RE-NAME]"
NAME_DELTA = (
    0x100FAE7B4,
    "HYP_CalcRectIndicator_ComputeAngleRadians",
    "HYPOTHESIS",
    "Called by USPMapSystem_CalcRectIndicator at 0x1073FB0D8; its returned scalar is multiplied by 57.296 and written to the TargetAngle output. This supports a radians-valued edge-angle helper. The exact formula, input axes, sign, and zero reference remain unverified."
)

STRING_RE = re.compile(
    r"(CalcRectIndicator|RectLengthRatio|RectWidthRatio|BigMap|Big_Map|"
    r"FramePointer|Panel_Arrow|Img_BigMap|Pointer|Arrow|"
    r"GetCurWidgetCenterPos|GetCurUserWidgetSize|PosWorldToMap)",
    re.IGNORECASE
)

lines = []


def add(value=""):
    lines.append(str(value))


def clean(value, limit=1800):
    try:
        text = str(value).replace("\r", " ").replace("\n", " ")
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


def disasm(ea):
    try:
        return clean(idc.generate_disasm_line(ea, 0), 700)
    except Exception:
        return "DISASM_ERROR"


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



def generic_name(name):
    if not name:
        return True
    prefixes = ("sub_", "nullsub_", "loc_", "unk_", "byte_", "word_", "dword_", "qword_", "off_", "unk", "FUN_")
    return name.startswith(prefixes)


def apply_name_delta():
    ea, desired, confidence, evidence = NAME_DELTA
    add("")
    add("=" * 124)
    add("INCREMENTAL IDA NAME/COMMENT DELTA")
    add("TARGET=0x%X | DESIRED=%s | CONFIDENCE=%s" % (ea, desired, confidence))
    counts = {
        "RENAMED": 0,
        "ALREADY_CORRECT": 0,
        "SKIP_NON_GENERIC_EXISTING_NAME": 0,
        "SKIP_NOT_FUNCTION": 0,
        "NAME_COLLISION_OR_ERROR": 0,
        "COMMENT_ERRORS": 0,
        "VERIFIED": 0
    }

    f = ida_funcs.get_func(ea)
    if f is None or f.start_ea != ea:
        counts["SKIP_NOT_FUNCTION"] += 1
        add("SKIP_NOT_FUNCTION 0x%X" % ea)
        add("NAME_DELTA_COUNTS " + repr(counts))
        return counts

    current = idc.get_name(ea) or ""
    old_comment = ida_funcs.get_func_cmt(f, 0) or ""
    owned_hypothesis = current.startswith("HYP_") and COMMENT_MARKER in old_comment

    if current == desired:
        status = "ALREADY_CORRECT"
        counts[status] += 1
    elif generic_name(current) or owned_hypothesis:
        try:
            ok = ida_name.set_name(ea, desired, ida_name.SN_CHECK)
        except Exception as exc:
            ok = False
            add("SET_NAME_EXCEPTION=" + clean(exc, 700))
        if ok:
            status = "RENAMED"
            counts[status] += 1
        else:
            status = "NAME_COLLISION_OR_ERROR"
            counts[status] += 1
    else:
        status = "SKIP_NON_GENERIC_EXISTING_NAME"
        counts[status] += 1

    final_name = idc.get_name(ea) or ""
    if final_name == desired:
        old_comment = ida_funcs.get_func_cmt(f, 0) or ""
        if COMMENT_MARKER in old_comment:
            old_comment = old_comment.split(COMMENT_MARKER, 1)[0].rstrip()
        block = "%s %s\nEvidence: %s" % (COMMENT_MARKER, confidence, evidence)
        new_comment = (old_comment + "\n\n" + block).strip() if old_comment else block
        try:
            comment_ok = ida_funcs.set_func_cmt(f, new_comment, 0)
        except Exception as exc:
            comment_ok = False
            add("COMMENT_WRITE_EXCEPTION=" + clean(exc, 700))
        if not comment_ok:
            counts["COMMENT_ERRORS"] += 1
    else:
        add("COMMENT_NOT_WRITTEN: desired name was not applied; existing name preserved.")

    final_name = idc.get_name(ea) or ""
    final_comment = ida_funcs.get_func_cmt(f, 0) or ""
    if final_name == desired and COMMENT_MARKER in final_comment and evidence in final_comment:
        counts["VERIFIED"] += 1
        add("VERIFIED_NAME_AND_COMMENT 0x%X | %s" % (ea, final_name))
    else:
        add("VERIFY_FAILED 0x%X | FINAL_NAME=%s | HAS_MARKER=%s" % (
            ea, final_name, COMMENT_MARKER in final_comment
        ))
    add("STATUS=%s | EVIDENCE=%s" % (status, evidence))
    add("NAME_DELTA_COUNTS " + repr(counts))
    return counts

def dump_call_context(call_ea, owner_start, radius=12):
    try:
        items = list(idautils.FuncItems(owner_start))
        if call_ea not in items:
            add("CALL_CONTEXT_NOT_IN_OWNER 0x%X owner=0x%X" % (call_ea, owner_start))
            return
        idx = items.index(call_ea)
        add("CALL_CONTEXT owner=0x%X call=0x%X radius=%d" % (owner_start, call_ea, radius))
        for ea in items[max(0, idx - radius):min(len(items), idx + radius + 1)]:
            marker = ">>" if ea == call_ea else "  "
            add("  %s 0x%X  %s" % (marker, ea, disasm(ea)))
    except Exception as exc:
        add("CALL_CONTEXT_ERROR " + clean(exc))


def dump_function(requested_ea, label, dump_callers=True):
    func = ida_funcs.get_func(requested_ea)
    add("")
    add("=" * 124)
    add("REQUESTED_FUNCTION 0x%X | %s" % (requested_ea, clean(label)))
    if func is None:
        add("FUNCTION_NOT_DEFINED_AT_TARGET")
        return

    start = func.start_ea
    end = func.end_ea
    name = idc.get_func_name(start) or ("sub_%X" % start)
    add("FUNCTION=0x%X-0x%X | %s" % (start, end, clean(name)))
    add("SEGMENT=" + segment_name(start))
    try:
        add("TYPE=" + clean(idc.get_type(start) or "<no type info>", 6000))
    except Exception as exc:
        add("TYPE_READ_ERROR=" + clean(exc))
    try:
        cmt = ida_funcs.get_func_cmt(func, 0) or ""
        add("FUNCTION_COMMENT=" + clean(cmt, 3500) if cmt else "FUNCTION_COMMENT=<none>")
    except Exception as exc:
        add("FUNCTION_COMMENT_READ_ERROR=" + clean(exc))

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
        add("  CALLER 0x%X | AT=0x%X | %s | %s" % (
            caller_start, call_ea, clean(caller_name, 320), disasm(call_ea)
        ))
        if dump_callers:
            dump_call_context(call_ea, caller_start, radius=14)
    if len(callers) > MAX_CALLERS:
        add("CALLERS_TRUNCATED_AFTER=%d" % MAX_CALLERS)

    callees = {}
    count = 0
    add("DISASSEMBLY")
    try:
        for ea in idautils.FuncItems(start):
            add("  0x%X  %s" % (ea, disasm(ea)))
            mnemonic = (idc.print_insn_mnem(ea) or "").upper()
            if mnemonic in ("BL", "BLR", "B") or mnemonic.startswith("BL"):
                try:
                    for target in idautils.CodeRefsFrom(ea, False):
                        own = func_owner(target)
                        if own:
                            callees[(own[0], own[2])] = ea
                except Exception:
                    pass
            count += 1
            if count >= MAX_INSTRUCTIONS:
                add("DISASSEMBLY_TRUNCATED=%d" % MAX_INSTRUCTIONS)
                break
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
            add("DECOMPILE_ERROR=" + clean(exc, 1000))
    else:
        add("HEX-RAYS_UNAVAILABLE")


def dump_related_strings():
    add("")
    add("=" * 124)
    add("RELATED STRINGS AND XREFS")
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
        add("STRING 0x%X | XREFS=%d | %s" % (
            item.ea, len(refs), clean(value, 700)
        ))
        for ref in refs[:MAX_STRING_XREFS]:
            owner = func_owner(ref.frm)
            xref_count += 1
            add("  XREF 0x%X | OWNER=%s | %s" % (
                ref.frm,
                clean(owner[2] if owner else "<data>", 320),
                disasm(ref.frm)
            ))
        if len(refs) > MAX_STRING_XREFS:
            add("  XREFS_TRUNCATED_AFTER=%d" % MAX_STRING_XREFS)
        if hits >= MAX_STRING_HITS:
            add("STRING_HITS_TRUNCATED=%d" % MAX_STRING_HITS)
            break
    add("STRING_SUMMARY hits=%d listed_xrefs=%d" % (hits, xref_count))


def main():
    add("SILVER PALACE BIGMAP RECTANGLE INDICATOR CALLER + ANGLE HELPER PROBE")
    add("====================================================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 500))
    imagebase = ida_nalt.get_imagebase()
    add("ImageBase=0x%X" % imagebase)
    add("IDB_METADATA_ONLY: one evidence-supported HYP_ name/comment delta is attempted; no code patches, process attachment, live-memory reads, core scans, or game writes.")
    add("Existing persistent IDA names/comments are read and preserved; only NAME_DELTA for 0x100FAE7B4 is considered. No historical rename manifest is replayed.")
    add("Question A: exact register/stack argument setup at the only direct call to USPMapSystem_CalcRectIndicator.")
    add("Question B: exact operation, inputs, output axis convention, and sign of the angle helper at 0x100FAE7B4.")
    add("Question C: how native CalcRectIndicator consumes the helper result and returns TargetAngle.")
    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORT: expected imagebase 0x%X, found 0x%X" % (EXPECTED_IMAGEBASE, imagebase))
        return

    apply_name_delta()
\n    for ea, label in TARGETS:
        dump_function(ea, label, dump_callers=(ea != 0x100FAE7B4))

    add("")
    add("=" * 124)
    add("EXPLICIT CALLSITE CHECKS")
    for owner_ea, target_ea, label in (
        (0x10615A338, 0x1073FB0D8, "the only known direct caller -> native CalcRectIndicator"),
        (0x1073FB0D8, 0x100FAE7B4, "native CalcRectIndicator -> angle helper"),
    ):
        owner = ida_funcs.get_func(owner_ea)
        add("")
        add("CHECK | %s | owner=0x%X target=0x%X" % (label, owner_ea, target_ea))
        if owner is None:
            add("OWNER_NOT_DEFINED")
            continue
        matches = []
        for ea in idautils.FuncItems(owner.start_ea):
            mnem = (idc.print_insn_mnem(ea) or "").upper()
            if mnem not in ("BL", "BLR", "B") and not mnem.startswith("BL"):
                continue
            refs = list(idautils.CodeRefsFrom(ea, False))
            if any((ida_funcs.get_func(ref) is not None and ida_funcs.get_func(ref).start_ea == target_ea) or ref == target_ea for ref in refs):
                matches.append(ea)
        add("MATCHING_CALLSITES=%d" % len(matches))
        for call_ea in matches:
            dump_call_context(call_ea, owner.start_ea, radius=18)

    dump_related_strings()

    add("")
    add("FINAL SUMMARY")
    add("-------------")
    add("Targets requested=%d" % len(TARGETS))
    add("The report includes one guarded HYP_ name/comment delta; no executable code is modified.")
    add("END OF PROBE")


try:
    main()
except Exception:
    add("FATAL SCRIPT ERROR")
    add(traceback.format_exc())

report = "\n".join(lines) + "\n"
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
