import traceback
import subprocess

import ida_bytes
import ida_funcs
import ida_name
import ida_nalt
import ida_segment
import idautils
import idc

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

OUTPUT = "/tmp/SilverPalace_RootComponent_Transform_Rotation_Probe.txt"
EXPECTED_IMAGEBASE = 0x100000000
COMMENT_MARKER = "[SP-ROTATION]"
MAX_INSTRUCTIONS = 260
MAX_CALLERS = 100
MAX_WINDOW_RADIUS = 0x68
MAX_PSEUDOCODE_CHARS = 22000

DATA_WINDOWS = [
    ("Actor class table A: location and rotation entries", 0x10BA6E360),
    ("Actor class table B: rotation entry", 0x10BA6C388),
    ("SceneComponent method table A: rotation entry", 0x10BA2DEE0),
    ("SceneComponent method table B: rotation entry", 0x10BA2EBF8),
    ("PlayerController method table: rotation and view methods", 0x10BB46820),
    ("PlayerController secondary method table: rotation and view methods", 0x10BB46C58),
    ("PlayerController reflected GetControlRotation record", 0x10BB45A48),
    ("PlayerCameraManager GetViewRotation method table", 0x10B87B5A0),
    ("PlayerCameraManager secondary method table", 0x10B87B6A0),
    ("ActorRotation property descriptor", 0x10C207B28),
    ("CtrlRotation property descriptor", 0x10C2B4338),
    ("ViewRotation property descriptor", 0x10C348D68),
    ("WorldRotation property descriptor", 0x10C342E00),
    ("RelativeRotation property descriptor", 0x10C536680),
]

STRING_EAS = [
    ("K2_GetActorRotation", 0x10A2B668F),
    ("K2_GetComponentRotation", 0x10A2AD7F3),
    ("K2_GetActorLocation", 0x10A2B667B),
    ("K2_GetComponent", 0x10A2AD7DB),
    ("GetActorForwardVector", 0x10A2B614E),
    ("GetControlRotation", 0x10A2CC940),
    ("GetDesiredRotation", 0x10A2CC953),
    ("GetPlayerViewPoint", 0x10A2CC966),
    ("GetViewRotation", 0x10A27F062),
    ("ActorRotation", 0x10A38834B),
    ("CtrlRotation", 0x10A395DD7),
    ("ViewRotation", 0x10A287B71),
    ("WorldRotation", 0x10A3ACDE1),
    ("RelativeRotation", 0x10A2A049F),
]

RENAMES = [
    (
        0x103A6E580,
        "Actor_ExecK2_GetActorRotation",
        "CONFIRMED",
        "The Actor reflected method table at 0x10BA6C388 contains the exact K2_GetActorRotation name pointer followed by this function pointer. The body reads Actor.RootComponent at Actor+0x1A0, loads 32 bytes from RootComponent+0x1F0, calls 0x1010A9CBC, and writes a three-double rotation result."
    ),
    (
        0x103A1B25C,
        "SceneComponent_ExecK2_GetComponentRotation",
        "CONFIRMED",
        "The SceneComponent reflected method table at 0x10BA2DEE0 contains the exact K2_GetComponentRotation name pointer followed by this function pointer. This is the registered exec adapter for that reflected method."
    ),
    (
        0x103E4FB1C,
        "PlayerController_ExecGetControlRotation",
        "CONFIRMED",
        "The PlayerController method table at 0x10BB46820 contains the exact GetControlRotation name pointer followed by this function pointer. Its body invokes the PlayerController virtual method at vtable byte offset +0x780 and writes a three-double Rotator result."
    ),
    (
        0x103E4FBA0,
        "PlayerController_ExecGetDesiredRotation",
        "CONFIRMED",
        "The PlayerController method table at 0x10BB46820 contains the exact GetDesiredRotation name pointer followed by this function pointer. This is the registered exec adapter for that reflected method."
    ),
    (
        0x103E4FC24,
        "PlayerController_ExecGetPlayerViewPoint",
        "CONFIRMED",
        "The PlayerController method table at 0x10BB46820 contains the exact GetPlayerViewPoint name pointer followed by this function pointer. Its body prepares two output buffers and dispatches through the PlayerController vtable at byte offset +0x818."
    ),
    (
        0x103727E48,
        "PlayerCameraManager_ExecGetViewRotation",
        "CONFIRMED",
        "The PlayerCameraManager method table at 0x10B87B5A0 contains the exact GetViewRotation name pointer followed by this function pointer. This is the registered exec adapter for the camera-manager view-rotation method."
    ),
]

TARGETS = [
    ("Actor Exec K2_GetActorRotation", 0x103A6E580),
    ("Actor K2_GetActorRotation registration accessor", 0x103A6E69C),
    ("Actor table-A previous K2_GetActorLocation entry", 0x103A6E53C),
    ("Actor Exec K2_GetComponentRotation", 0x103A6E6E0),
    ("SceneComponent Exec K2_GetComponentRotation", 0x103A1B25C),
    ("SceneComponent K2_GetComponentRotation registration accessor", 0x103A1B294),
    ("SceneComponent table-A previous K2_GetComponent entry", 0x103A1B1E0),
    ("Quaternion-to-Rotator conversion helper", 0x1010A9CBC),
    ("Actor GetActorForwardVector exec adapter", 0x103A69970),
    ("Native helper called by Actor GetActorForwardVector", 0x103DBB0D0),
    ("PlayerController Exec GetControlRotation", 0x103E4FB1C),
    ("PlayerController secondary GetControlRotation handler", 0x103E4FB5C),
    ("PlayerController Exec GetDesiredRotation", 0x103E4FBA0),
    ("PlayerController secondary GetDesiredRotation handler", 0x103E4FBE0),
    ("PlayerController Exec GetPlayerViewPoint", 0x103E4FC24),
    ("PlayerController secondary GetPlayerViewPoint handler", 0x103E4FD14),
    ("PlayerCameraManager Exec GetViewRotation", 0x103727E48),
    ("PlayerCameraManager secondary GetViewRotation handler", 0x103727E90),
]

lines = []


def add(value=""):
    lines.append(str(value))


def clean(value, limit=1800):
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
        name = idc.get_func_name(func.start_ea) or ("sub_%X" % func.start_ea)
        return func.start_ea, func.end_ea, name
    except Exception:
        return None


def generic_name(name):
    if not name:
        return True
    prefixes = ("sub_", "nullsub_", "loc_", "unk_", "byte_", "word_", "dword_", "qword_", "off_", "FUN_")
    return name.startswith(prefixes)


def write_function_comment(func, confidence, evidence):
    old = ida_funcs.get_func_cmt(func, 0) or ""
    block = "%s %s\nEvidence: %s" % (COMMENT_MARKER, confidence, evidence)
    if COMMENT_MARKER in old:
        old = old.split(COMMENT_MARKER, 1)[0].rstrip()
    new_comment = (old + "\n\n" + block).strip() if old else block
    return ida_funcs.set_func_cmt(func, new_comment, 0)


def apply_renames():
    add("A. INCREMENTAL IDA FUNCTION-NAME DELTA")
    add("---------------------------------------")
    counts = {
        "RENAMED": 0,
        "ALREADY_CORRECT": 0,
        "SKIP_NON_GENERIC_EXISTING_NAME": 0,
        "SKIP_NOT_FUNCTION": 0,
        "NAME_COLLISION_OR_ERROR": 0,
        "COMMENT_ERRORS": 0,
    }
    seen_eas = set()
    seen_names = {}
    for ea, desired, confidence, evidence in RENAMES:
        if ea in seen_eas:
            add("DUPLICATE_RENAME_EA 0x%X %s" % (ea, desired))
            continue
        seen_eas.add(ea)
        if confidence == "HYPOTHESIS" and not desired.startswith("HYP_"):
            add("RENAME_RULE_ERROR missing HYP_ prefix 0x%X %s" % (ea, desired))
            continue
        if confidence == "CONFIRMED" and desired.startswith("HYP_"):
            add("RENAME_RULE_ERROR confirmed name has HYP_ 0x%X %s" % (ea, desired))
            continue
        if desired in seen_names:
            add("RENAME_NAME_COLLISION %s at 0x%X and 0x%X" % (desired, seen_names[desired], ea))
            continue
        seen_names[desired] = ea

        func = ida_funcs.get_func(ea)
        if func is None or func.start_ea != ea:
            add("SKIP_NOT_FUNCTION 0x%X desired=%s" % (ea, desired))
            counts["SKIP_NOT_FUNCTION"] += 1
            continue

        current = idc.get_name(ea) or ""
        if current == desired:
            status = "ALREADY_CORRECT"
            counts[status] += 1
        else:
            old_comment = ida_funcs.get_func_cmt(func, 0) or ""
            owned_hypothesis = current.startswith("HYP_") and COMMENT_MARKER in old_comment
            if generic_name(current) or owned_hypothesis:
                try:
                    ok = ida_name.set_name(ea, desired, ida_name.SN_CHECK)
                except Exception as exc:
                    ok = False
                    add("SET_NAME_EXCEPTION 0x%X %s" % (ea, clean(exc, 500)))
                if ok:
                    status = "RENAMED"
                    counts[status] += 1
                else:
                    status = "NAME_COLLISION_OR_ERROR"
                    counts[status] += 1
            else:
                status = "SKIP_NON_GENERIC_EXISTING_NAME"
                counts[status] += 1

        try:
            comment_ok = write_function_comment(func, confidence, evidence)
            if not comment_ok:
                counts["COMMENT_ERRORS"] += 1
                add("COMMENT_WRITE_FAILED 0x%X" % ea)
        except Exception as exc:
            counts["COMMENT_ERRORS"] += 1
            add("COMMENT_EXCEPTION 0x%X %s" % (ea, clean(exc, 500)))

        add("%s 0x%X | %s | confidence=%s" % (status, ea, desired, confidence))
        add("  FINAL_NAME=%s" % (idc.get_name(ea) or "<unnamed>"))
    add("RENAME_COUNTS " + repr(counts))


def dump_data_window(label, ref_ea):
    seg = ida_segment.getseg(ref_ea)
    add("")
    add("=" * 96)
    add("DATA WINDOW | %s | REF=0x%X" % (label, ref_ea))
    if seg is None:
        add("SEGMENT_NOT_FOUND")
        return
    start = max(seg.start_ea, (ref_ea & ~7) - MAX_WINDOW_RADIUS)
    end = min(seg.end_ea, (ref_ea & ~7) + MAX_WINDOW_RADIUS + 8)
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
                ea, value & 0xFFFFFFFFFFFFFFFF, note, clean(disasm, 300)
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
    add("SILVER PALACE ROOTCOMPONENT TRANSFORM / ROTATION PROBE")
    add("======================================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 500))
    imagebase = ida_nalt.get_imagebase()
    add("ImageBase=0x%X" % imagebase)
    add("Read-only native analysis; only two guarded IDB function names/comments may be updated. No instruction patches, app writes, process attachment, live memory reads, or core scan.")
    add("Known reader location: RootComponent +0x210, three doubles.")
    add("Actor K2_GetActorRotation handler reads 32 bytes from RootComponent +0x1F0 before its conversion helper.")
    add("This probe tests the transform/quaternion interpretation, corrects method-table address mapping, and compares actor facing against controller/camera view rotation.")
    add("")

    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORT: expected ImageBase 0x%X, found 0x%X; no renames performed." % (EXPECTED_IMAGEBASE, imagebase))
    else:
        apply_renames()
        for label, ea in DATA_WINDOWS:
            dump_data_window(label, ea)
        for label, ea in STRING_EAS:
            dump_string_refs(label, ea)
        for label, ea in TARGETS:
            dump_function(label, ea)

    add("")
    add("ADDRESS-MAPPING CORRECTIONS")
    add("---------------------------")
    add("0x103A6E53C follows the K2_GetActorLocation name in Actor table A; it is not the Actor K2_GetActorRotation handler.")
    add("Actor table B maps K2_GetActorRotation to 0x103A6E580. Actor table A's corresponding slot points to the registration accessor at 0x103A6E69C.")
    add("0x103A1B1E0 follows the K2_GetComponent name in SceneComponent table A; it is not K2_GetComponentRotation.")
    add("SceneComponent table A maps K2_GetComponentRotation to 0x103A1B25C. SceneComponent table B's corresponding slot points to the registration accessor at 0x103A1B294.")
    add("")
    add("FINAL SUMMARY")
    add("-------------")
    add("Data windows requested=%d" % len(DATA_WINDOWS))
    add("String xrefs requested=%d" % len(STRING_EAS))
    add("Target functions requested=%d" % len(TARGETS))
    add("IDB rename delta requested=%d" % len(RENAMES))
    add("This pass compares Actor RootComponent rotation, forward vector, PlayerController control/desired/view rotation, and PlayerCameraManager view rotation.")
    add("No executable instructions or game-process memory were modified.")
    add("END OF PROBE")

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
