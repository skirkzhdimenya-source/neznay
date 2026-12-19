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

OUTPUT = "/tmp/SilverPalace_Player_Marker_Rotation_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
MAX_STRING_HITS = 180
MAX_XREFS_PER_STRING = 80
MAX_DATA_WINDOW = 0x48
MAX_TARGET_FUNCTIONS = 36
MAX_INSTRUCTIONS = 360
MAX_PSEUDOCODE_CHARS = 24000

METHOD_RE = re.compile(
    r"^(?:K2_GetActorRotation|GetActorRotation|K2_GetComponentRotation|"
    r"GetComponentRotation|SetActorRotation|GetControlRotation|"
    r"SetControlRotation|GetViewRotation|GetWorldRotation|"
    r"GetComponentTransform|GetActorTransform|K2_GetActorTransform|"
    r"K2_GetActorLocation|GetActorLocation|GetForwardVector|"
    r"GetActorForwardVector|GetRootComponent|"
    r"RelativeRotation|ComponentToWorld|ActorRotation|ControlRotation|"
    r"WorldRotation|Rotation|FTransform|FQuat|Quat)$",
    re.IGNORECASE
)

lines = []
target_functions = {}
string_hit_count = 0
xref_count = 0
data_window_count = 0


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


def owner(ea):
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


def add_function(ea, reason):
    func = ida_funcs.get_func(ea)
    if func is None:
        return
    start = func.start_ea
    if start not in target_functions:
        target_functions[start] = []
    if reason not in target_functions[start]:
        target_functions[start].append(reason)


def dump_data_window(ref_ea, label):
    global data_window_count
    seg = ida_segment.getseg(ref_ea)
    if seg is None or not (seg.start_ea <= ref_ea < seg.end_ea):
        return
    base = ref_ea & ~7
    add("")
    add("DATA WINDOW | REF=0x%X | %s | SEG=%s" % (
        ref_ea, clean(label, 300), clean(idc.get_segm_name(ref_ea), 100)
    ))
    start = max(seg.start_ea, base - MAX_DATA_WINDOW)
    end = min(seg.end_ea, base + MAX_DATA_WINDOW + 8)
    ea = start
    while ea < end:
        value = idc.get_qword(ea)
        name = idc.get_name(value) if value != idc.BADADDR else ""
        target = ida_funcs.get_func(value) if value != idc.BADADDR else None
        target_note = ""
        if target is not None and target.start_ea == value:
            target_name = idc.get_func_name(target.start_ea) or ("sub_%X" % target.start_ea)
            target_note = " | FUNCTION=0x%X %s" % (target.start_ea, clean(target_name, 180))
            add_function(value, "qword in reflection/data window at 0x%X near %s" % (ea, label))
        elif name:
            target_note = " | NAME=" + clean(name, 180)
        disasm = idc.generate_disasm_line(ea, 0) or ""
        add("  0x%X | QWORD=0x%016X%s | %s" % (
            ea, value & 0xFFFFFFFFFFFFFFFF, target_note, clean(disasm, 300)
        ))
        ea += 8
    data_window_count += 1


def dump_function(start):
    func = ida_funcs.get_func(start)
    if func is None:
        return
    start = func.start_ea
    end = func.end_ea
    name = idc.get_func_name(start) or ("sub_%X" % start)

    add("")
    add("=" * 104)
    add("FUNCTION 0x%X-0x%X | %s" % (start, end, clean(name)))
    add("EVIDENCE:")
    for reason in target_functions.get(start, []):
        add("  - " + clean(reason, 1200))

    callers = set()
    try:
        for ref in idautils.CodeRefsTo(start, False):
            ref_owner = owner(ref)
            if ref_owner:
                callers.add((ref_owner[0], ref, ref_owner[2]))
    except Exception:
        pass
    add("CALLERS=%d" % len(callers))
    for caller_start, call_ea, caller_name in sorted(callers)[:100]:
        add("  CALLER 0x%X | at 0x%X | %s" % (
            caller_start, call_ea, clean(caller_name, 300)
        ))

    callees = {}
    count = 0
    add("DISASSEMBLY")
    try:
        for ea in idautils.FuncItems(start):
            disasm = idc.generate_disasm_line(ea, 0) or ""
            add("  0x%X  %s" % (ea, clean(disasm, 500)))
            mnem = idc.print_insn_mnem(ea).upper()
            if mnem in ("BL", "BLR", "B") or mnem.startswith("BL"):
                for target in idautils.CodeRefsFrom(ea, False):
                    target_owner = owner(target)
                    if target_owner:
                        key = (target_owner[0], target_owner[2])
                        callees[key] = ea
            count += 1
            if count >= MAX_INSTRUCTIONS:
                add("  DISASSEMBLY_TRUNCATED at %d instructions" % MAX_INSTRUCTIONS)
                break
    except Exception:
        add("DISASSEMBLY_ERROR")
        add(traceback.format_exc())

    add("DIRECT_CODE_TARGETS=%d" % len(callees))
    for (target_start, target_name), call_ea in sorted(callees.items())[:120]:
        add("  TARGET 0x%X | callsite=0x%X | %s" % (
            target_start, call_ea, clean(target_name, 300)
        ))

    if ida_hexrays is not None:
        add("HEX-RAYS")
        try:
            pseudocode = str(ida_hexrays.decompile(start))
            if len(pseudocode) > MAX_PSEUDOCODE_CHARS:
                pseudocode = pseudocode[:MAX_PSEUDOCODE_CHARS] + "\n...<pseudocode truncated>"
            add(pseudocode)
        except Exception as exc:
            add("DECOMPILE_ERROR: " + clean(exc, 1000))
    else:
        add("HEX-RAYS_UNAVAILABLE")


def main():
    global string_hit_count, xref_count
    add("SILVER PALACE PLAYER MARKER ROTATION TRACE")
    add("==========================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 500))
    imagebase = ida_nalt.get_imagebase()
    add("ImageBase=0x%X" % imagebase)
    add("Read-only: no renames, patches, process attachment, live memory reads, or core scan.")
    add("Goal: resolve reflected actor/component rotation getters and their native data offsets.")
    add("Known working reader chain ends at RootComponent +0x210 for XYZ translation.")
    add("No rotation offset is assumed by this probe.")
    add("")

    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORT: expected ImageBase 0x%X, found 0x%X" % (EXPECTED_IMAGEBASE, imagebase))
        return

    try:
        all_strings = list(idautils.Strings())
    except Exception:
        all_strings = []
        add("STRING_ENUMERATION_ERROR")
        add(traceback.format_exc())
        all_strings = []

    add("REFLECTED ROTATION / TRANSFORM STRING XREFS")
    add("-------------------------------------------")
    for item in all_strings:
        try:
            value = str(item)
        except Exception:
            continue
        if not METHOD_RE.search(value):
            continue

        string_hit_count += 1
        if string_hit_count > MAX_STRING_HITS:
            add("STRING_HIT_LIMIT_REACHED=%d" % MAX_STRING_HITS)
            break

        try:
            refs = list(idautils.XrefsTo(item.ea))
        except Exception:
            refs = []

        add("")
        add("STRING 0x%X | xrefs=%d | %s" % (
            item.ea, len(refs), clean(value, 600)
        ))

        for ref in refs[:MAX_XREFS_PER_STRING]:
            xref_count += 1
            ref_owner = owner(ref.frm)
            disasm = idc.generate_disasm_line(ref.frm, 0) or ""
            if ref_owner is None:
                add("  DATA_XREF 0x%X | %s" % (ref.frm, clean(disasm, 500)))
                dump_data_window(ref.frm, value)
                continue

            start, end, name = ref_owner
            add("  CODE_XREF 0x%X | FUNC=0x%X-0x%X %s | %s" % (
                ref.frm, start, end, clean(name, 300), clean(disasm, 500)
            ))
            add_function(start, "code xref to string 0x%X (%s) at 0x%X" % (
                item.ea, value, ref.frm
            ))
            dump_data_window(ref.frm, value)

    add("")
    add("TARGET FUNCTION ADDRESS MAP")
    add("---------------------------")
    add("Unique functions discovered from direct code xrefs / reflection windows: %d" % len(target_functions))
    for start in sorted(target_functions):
        func = ida_funcs.get_func(start)
        if func is None:
            continue
        name = idc.get_func_name(start) or ("sub_%X" % start)
        add("TARGET 0x%X-0x%X | %s | reasons=%d" % (
            start, func.end_ea, clean(name), len(target_functions[start])
        ))

    for start in sorted(target_functions)[:MAX_TARGET_FUNCTIONS]:
        dump_function(start)

    add("")
    add("FINAL SUMMARY")
    add("-------------")
    add("IDA strings enumerated: %d" % len(all_strings))
    add("Rotation/transform string hits: %d" % string_hit_count)
    add("Xrefs enumerated: %d" % xref_count)
    add("Reflection/data windows: %d" % data_window_count)
    add("Unique target functions: %d" % len(target_functions))
    add("Functions dumped: %d" % min(len(target_functions), MAX_TARGET_FUNCTIONS))
    add("END OF TRACE")


main()
report = "\n".join(lines) + "\n"

try:
    with open(OUTPUT, "w", encoding="utf-8") as handle:
        handle.write(report)
    saved = "YES"
except Exception as exc:
    saved = "NO: " + clean(exc, 1000)

try:
    subprocess.run(["/usr/bin/pbcopy"], input=report, text=True, check=True)
    clipboard = "YES"
except Exception as exc:
    clipboard = "NO: " + clean(exc, 1000)

print("Saved: " + OUTPUT + " | " + saved)
print("Clipboard: " + clipboard)
print("Report chars: %d | unique functions: %d" % (len(report), len(target_functions)))
