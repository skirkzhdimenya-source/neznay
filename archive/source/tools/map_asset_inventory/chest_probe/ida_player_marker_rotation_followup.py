import traceback
import subprocess

import ida_bytes
import ida_funcs
import ida_nalt
import ida_segment
import idautils
import idc

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

OUTPUT = "/tmp/SilverPalace_Player_Marker_Rotation_Followup.txt"
EXPECTED_IMAGEBASE = 0x100000000
MAX_INSTRUCTIONS = 220
MAX_CALLERS = 80
MAX_WINDOW_RADIUS = 0x60
MAX_PSEUDOCODE_CHARS = 18000

DATA_WINDOWS = [
    ("Actor class table / GetActorRotation candidate A", 0x10BA6E370),
    ("Actor reflected table / GetActorRotation candidate B", 0x10BA6C388),
    ("Actor table nearby GetComponentRotation", 0x10BA6E380),
    ("SceneComponent method table A / K2_GetComponentRotation", 0x10BA2DEE0),
    ("SceneComponent method table B / K2_GetComponentRotation", 0x10BA2EBF8),
    ("PlayerController reflected record / GetControlRotation", 0x10BB45A48),
    ("PlayerController method table / GetControlRotation", 0x10BB46820),
    ("PlayerController secondary method table / GetControlRotation", 0x10BB46C58),
    ("PlayerCameraManager method table A / GetViewRotation", 0x10B87B5A0),
    ("PlayerCameraManager method table B / GetViewRotation", 0x10B87B6A0),
    ("ActorRotation property descriptor", 0x10C207B28),
    ("CtrlRotation property descriptor", 0x10C2B4338),
    ("ViewRotation property descriptor", 0x10C348D68),
    ("WorldRotation property descriptor", 0x10C342E00),
    ("RelativeRotation property descriptor", 0x10C536680),
]

STRING_EAS = [
    ("K2_GetActorRotation", 0x10A2B668F),
    ("K2_GetComponentRotation", 0x10A2AD7F3),
    ("GetControlRotation", 0x10A2CC940),
    ("GetDesiredRotation", 0x10A2CC953),
    ("GetPlayerViewPoint", 0x10A2CC966),
    ("GetViewRotation", 0x10A27F062),
    ("GetActorForwardVector", 0x10A2B614E),
    ("GetForwardVector", 0x10A2AD556),
    ("ActorRotation", 0x10A38834B),
    ("CtrlRotation", 0x10A395DD7),
    ("ViewRotation", 0x10A287B71),
    ("WorldRotation", 0x10A3ACDE1),
    ("RelativeRotation", 0x10A2A049F),
]

TARGETS = [
    ("Actor K2_GetActorRotation candidate A", 0x103A6E53C),
    ("Actor K2_GetActorRotation candidate B", 0x103A6E580),
    ("Actor-side K2_GetComponentRotation candidate A", 0x103A6E69C),
    ("Actor-side K2_GetComponentRotation candidate B", 0x103A6E6E0),
    ("SceneComponent K2_GetComponentRotation candidate A", 0x103A1B1E0),
    ("SceneComponent K2_GetComponentRotation candidate B", 0x103A1B218),
    ("PlayerController GetControlRotation candidate A", 0x103E4FB1C),
    ("PlayerController GetControlRotation candidate B", 0x103E4FB5C),
    ("PlayerController GetDesiredRotation candidate", 0x103E4FBE0),
    ("PlayerController GetPlayerViewPoint candidate", 0x103E4FC24),
    ("PlayerCameraManager GetViewRotation candidate A", 0x103727E48),
    ("PlayerCameraManager GetViewRotation candidate B", 0x103727E90),
    ("Actor GetActorForwardVector candidate", 0x103A69970),
    ("SceneComponent GetForwardVector candidate A", 0x1040B9C10),
    ("SceneComponent GetForwardVector candidate B", 0x1040B9BCC),
]

lines = []


def add(value=""):
    lines.append(str(value))


def clean(value, limit=1400):
    try:
        value = str(value).replace("\r", " ").replace("\n", " ")
    except Exception:
        value = "<?>"
    value = " ".join(value.split())
    if len(value) > limit:
        value = value[:limit] + "...<truncated>"
    return value


def function_owner(ea):
    try:
        func = ida_funcs.get_func(ea)
        if func is None:
            return None
        return func.start_ea, func.end_ea, idc.get_func_name(func.start_ea) or ("sub_%X" % func.start_ea)
    except Exception:
        return None


def dump_data_window(label, ref_ea):
    seg = ida_segment.getseg(ref_ea)
    add("")
    add("=" * 96)
    add("DATA WINDOW | %s | REF=0x%X" % (label, ref_ea))
    if seg is None:
        add("SEGMENT_NOT_FOUND")
        return
    radius = MAX_WINDOW_RADIUS
    start = max(seg.start_ea, (ref_ea & ~7) - radius)
    end = min(seg.end_ea, (ref_ea & ~7) + radius + 8)
    ea = start
    while ea < end:
        try:
            value = idc.get_qword(ea)
            name = idc.get_name(value) if value != idc.BADADDR else ""
            owner = function_owner(value) if value != idc.BADADDR else None
            note = ""
            if owner and owner[0] == value:
                note = " | FUNCTION=0x%X %s" % (owner[0], clean(owner[2], 180))
            elif name:
                note = " | NAME=" + clean(name, 180)
            disasm = idc.generate_disasm_line(ea, 0) or ""
            add("0x%X | QWORD=0x%016X%s | %s" % (
                ea, value & 0xFFFFFFFFFFFFFFFF, note, clean(disasm, 260)
            ))
        except Exception as exc:
            add("0x%X | READ_ERROR=%s" % (ea, clean(exc, 300)))
        ea += 8


def dump_string_refs(label, ea):
    add("")
    add("=" * 96)
    add("STRING XREFS | %s | EA=0x%X" % (label, ea))
    if not ida_bytes.is_loaded(ea):
        add("STRING_ADDRESS_NOT_LOADED")
        return
    try:
        raw = ida_bytes.get_strlit_contents(ea, -1, idc.STRTYPE_C)
        add("STRING_VALUE=" + clean(raw.decode("utf-8", "replace") if raw else "", 500))
    except Exception as exc:
        add("STRING_READ_ERROR=" + clean(exc, 300))
    try:
        refs = list(idautils.XrefsTo(ea))
    except Exception as exc:
        add("XREF_ENUMERATION_ERROR=" + clean(exc, 300))
        return
    add("XREF_COUNT=%d" % len(refs))
    for ref in refs[:120]:
        own = function_owner(ref.frm)
        disasm = idc.generate_disasm_line(ref.frm, 0) or ""
        if own:
            add("CODE_XREF 0x%X | FUNC=0x%X-0x%X %s | %s" % (
                ref.frm, own[0], own[1], clean(own[2], 220), clean(disasm, 360)
            ))
        else:
            add("DATA_XREF 0x%X | %s" % (ref.frm, clean(disasm, 360)))


def dump_function(label, requested_ea):
    add("")
    add("#" * 104)
    add("TARGET | %s | REQUESTED_EA=0x%X" % (label, requested_ea))
    func = ida_funcs.get_func(requested_ea)
    if func is None:
        add("FUNCTION_NOT_DEFINED_AT_TARGET")
        return
    start = func.start_ea
    end = func.end_ea
    name = idc.get_func_name(start) or ("sub_%X" % start)
    add("FUNCTION=0x%X-0x%X | NAME=%s" % (start, end, clean(name, 260)))
    try:
        add("TYPE=" + clean(idc.get_type(start) or "<none>", 1200))
    except Exception as exc:
        add("TYPE_READ_ERROR=" + clean(exc, 300))
    try:
        raw = ida_bytes.get_bytes(start, min(96, end - start))
        add("FIRST_BYTES=" + (raw.hex() if raw else "<unavailable>"))
    except Exception as exc:
        add("BYTES_READ_ERROR=" + clean(exc, 300))

    callers = set()
    try:
        for ref in idautils.CodeRefsTo(start, False):
            own = function_owner(ref)
            if own:
                callers.add((own[0], ref, own[2]))
    except Exception as exc:
        add("CALLER_ENUMERATION_ERROR=" + clean(exc, 300))
    add("CALLERS=%d" % len(callers))
    for caller, call_ea, caller_name in sorted(callers)[:MAX_CALLERS]:
        add("CALLER 0x%X | AT=0x%X | %s" % (
            caller, call_ea, clean(caller_name, 260)
        ))

    direct_targets = {}
    count = 0
    add("DISASSEMBLY")
    try:
        for ea in idautils.FuncItems(start):
            disasm = idc.generate_disasm_line(ea, 0) or ""
            add("0x%X  %s" % (ea, clean(disasm, 440)))
            mnem = (idc.print_insn_mnem(ea) or "").upper()
            if mnem in ("BL", "BLR", "B") or mnem.startswith("BL"):
                for target in idautils.CodeRefsFrom(ea, False):
                    own = function_owner(target)
                    if own:
                        direct_targets[(own[0], own[2])] = ea
            count += 1
            if count >= MAX_INSTRUCTIONS:
                add("DISASSEMBLY_TRUNCATED=%d" % MAX_INSTRUCTIONS)
                break
    except Exception as exc:
        add("DISASSEMBLY_ERROR=" + clean(exc, 500))
        add(traceback.format_exc())

    add("DIRECT_CODE_TARGETS=%d" % len(direct_targets))
    for (target_ea, target_name), call_ea in sorted(direct_targets.items()):
        add("CALLEE 0x%X | CALLSITE=0x%X | %s" % (
            target_ea, call_ea, clean(target_name, 260)
        ))

    if ida_hexrays is not None:
        add("HEX-RAYS")
        try:
            pseudocode = str(ida_hexrays.decompile(start))
            if len(pseudocode) > MAX_PSEUDOCODE_CHARS:
                pseudocode = pseudocode[:MAX_PSEUDOCODE_CHARS] + "\n...<pseudocode truncated>"
            add(pseudocode)
        except Exception as exc:
            add("DECOMPILE_ERROR=" + clean(exc, 700))
    else:
        add("HEX-RAYS_UNAVAILABLE")


def main():
    add("SILVER PALACE PLAYER MARKER ROTATION FOLLOW-UP")
    add("==============================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 500))
    imagebase = ida_nalt.get_imagebase()
    add("ImageBase=0x%X" % imagebase)
    add("Read-only: no IDA renames/comments, patches, app modification, process attachment, live memory reads, or core scan.")
    add("Scope: directly inspect candidate Actor/SceneComponent/Controller/CameraManager rotation and forward-vector handlers.")
    add("No object offset, quaternion layout, yaw convention, or sprite heading is assumed.")
    add("")

    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORT: expected ImageBase 0x%X, found 0x%X" % (EXPECTED_IMAGEBASE, imagebase))
    else:
        for label, ea in DATA_WINDOWS:
            dump_data_window(label, ea)
        for label, ea in STRING_EAS:
            dump_string_refs(label, ea)
        for label, ea in TARGETS:
            dump_function(label, ea)

    add("")
    add("FINAL SUMMARY")
    add("-------------")
    add("Data windows requested=%d" % len(DATA_WINDOWS))
    add("String xrefs requested=%d" % len(STRING_EAS))
    add("Target functions requested=%d" % len(TARGETS))
    add("No renames/comments were applied; the follow-up is evidence collection only.")
    add("END OF FOLLOW-UP")

    report = "\n".join(lines) + "\n"
    try:
        with open(OUTPUT, "w", encoding="utf-8") as handle:
            handle.write(report)
        saved = "YES"
    except Exception as exc:
        saved = "NO: " + clean(exc, 800)
    try:
        subprocess.run(["/usr/bin/pbcopy"], input=report, text=True, check=True)
        clipboard = "YES"
    except Exception as exc:
        clipboard = "NO: " + clean(exc, 800)

    print("Saved: " + OUTPUT + " | " + saved)
    print("Clipboard: " + clipboard)
    print("Report chars: %d" % len(report))


main()
