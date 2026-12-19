import math
import struct
import subprocess
import traceback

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

OUTPUT = "/tmp/SilverPalace_SPMapView_Parameters_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
GLOBAL_BIAS_EA = 0x10D45AEF0
MAX_INSTRUCTIONS = 900
MAX_PSEUDOCODE_CHARS = 18000
MAX_CALLERS = 60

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
    (0x1073FA730, "CalcScaleValueByAlpha"),
    (0x1073FA744, "CalcAlphaByScaleValue"),
    (0x1073FA758, "SetScaleValueByAlpha"),
    (0x1073FA770, "PosWorldToMap"),
    (0x1073FA7CC, "PosMapToWorld"),
    (0x1073FA830, "SizeMapToWorld"),
    (0x1073FA868, "SizeWorldToMap"),
    (0x1073FA898, "CalcOffsetMoveToViewPos"),
    (0x1073FA8F8, "WorldPosToMapOffset"),
    (0x1073FA930, "ClampOffset"),
    (0x1073FA98C, "CalcArrangeBackgroundParam"),
    (0x1073FA9E0, "WorldPosToMapLocation"),
    (0x1073FAA5C, "WidgetPosToMapLocation"),
    (0x1073FAA78, "GetCurMapFrameSize"),
    (0x1073FAA94, "GetNearPointToTarget"),
    (0x1073FAB20, "WorldPosToMapOriginPos"),
    (0x1073FAB78, "CalcDuctMapPoints"),
]

CALLER_FUNCTIONS = [
    (0x106158FE4, "caller of PosWorldToMap"),
    (0x106159940, "caller of WorldPosToMapLocation"),
    (0x106159B10, "caller of WorldPosToMapOffset"),
    (0x106159770, "caller of WidgetPosToMapLocation"),
    (0x106158A2C, "caller of GetCurMapFrameSize"),
    (0x1061593D0, "caller of SizeMapToWorld"),
    (0x1061595A0, "caller of SizeWorldToMap"),
    (0x10742D264, "USPMapStatus initialization"),
]

lines = []


def add(value=""):
    lines.append(str(value))


def clean(value, limit=1200):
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
            idc.get_func_name(func.start_ea) or "sub_%X" % func.start_ea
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
        return clean(idc.generate_disasm_line(ea, 0), 500)
    except Exception:
        return "DISASM_ERROR"


def dump_global():
    add("")
    add("=" * 96)
    add("GLOBAL MAP BIAS CONSTANT")
    add("=========================")
    add("EA=0x%X | %s" % (GLOBAL_BIAS_EA, segment_name(GLOBAL_BIAS_EA)))
    try:
        raw = ida_bytes.get_bytes(GLOBAL_BIAS_EA, 16)
    except Exception:
        raw = None
    if raw is None or len(raw) != 16:
        add("READ_ERROR: IDA database returned no 16-byte value")
    else:
        add("RAW_HEX=" + raw.hex())
        try:
            values = struct.unpack("<2d", raw)
            add("AS_2_DOUBLES=%.17g, %.17g" % values)
        except Exception as exc:
            add("DOUBLE_DECODE_ERROR=" + clean(exc))
        try:
            values = struct.unpack("<4f", raw)
            add("AS_4_FLOATS=" + ", ".join("%.9g" % v for v in values))
        except Exception as exc:
            add("FLOAT_DECODE_ERROR=" + clean(exc))
        add("FINITE_2_DOUBLES=" + str(all(math.isfinite(v) for v in struct.unpack("<2d", raw))))
    add("SYMBOL=" + clean(idc.get_name(GLOBAL_BIAS_EA) or "<unnamed>"))
    try:
        xrefs = list(idautils.XrefsTo(GLOBAL_BIAS_EA))
    except Exception:
        xrefs = []
    add("XREFS_TO_GLOBAL=%d" % len(xrefs))
    for ref in xrefs[:MAX_CALLERS]:
        ref_owner = owner(ref.frm)
        if ref_owner:
            add("  XREF 0x%X | FUNC=0x%X-0x%X %s | %s" % (
                ref.frm, ref_owner[0], ref_owner[1], clean(ref_owner[2]), disasm(ref.frm)
            ))
        else:
            add("  DATA_XREF 0x%X | %s" % (ref.frm, disasm(ref.frm)))


def dump_function(start, label):
    func = ida_funcs.get_func(start)
    add("")
    add("=" * 96)
    if func is None:
        add("FUNCTION 0x%X | NOT_DEFINED | %s" % (start, label))
        return
    name = idc.get_func_name(func.start_ea) or "sub_%X" % func.start_ea
    add("FUNCTION 0x%X-0x%X | %s" % (func.start_ea, func.end_ea, clean(name)))
    add("LABEL=" + clean(label))
    add("SEGMENT=" + segment_name(start))
    try:
        callers = list(idautils.CodeRefsTo(func.start_ea, False))
    except Exception:
        callers = []
    add("CALLER_SITES=%d" % len(callers))
    for call_ea in callers[:MAX_CALLERS]:
        ref_owner = owner(call_ea)
        if ref_owner:
            add("  CALLER 0x%X | at 0x%X | %s | %s" % (
                ref_owner[0], call_ea, clean(ref_owner[2]), disasm(call_ea)
            ))
        else:
            add("  CALLER_SITE 0x%X | %s" % (call_ea, disasm(call_ea)))

    add("DISASSEMBLY")
    count = 0
    try:
        for ea in idautils.FuncItems(func.start_ea):
            add("  0x%X  %s" % (ea, disasm(ea)))
            count += 1
            if count >= MAX_INSTRUCTIONS:
                add("  DISASSEMBLY_TRUNCATED at %d instructions" % MAX_INSTRUCTIONS)
                break
    except Exception:
        add("DISASSEMBLY_ERROR")
        add(traceback.format_exc())

    if ida_hexrays is not None:
        add("HEX-RAYS")
        try:
            pseudocode = str(ida_hexrays.decompile(func.start_ea))
            if len(pseudocode) > MAX_PSEUDOCODE_CHARS:
                pseudocode = pseudocode[:MAX_PSEUDOCODE_CHARS] + "\n...<pseudocode truncated>"
            add(pseudocode)
        except Exception as exc:
            add("DECOMPILE_ERROR: " + clean(exc))
    else:
        add("HEX-RAYS_UNAVAILABLE")


def main():
    add("SILVER PALACE SPMapView PARAMETER AND CALLER TRACE")
    add("==================================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 500))
    imagebase = ida_nalt.get_imagebase()
    add("ImageBase=0x%X" % imagebase)
    add("Read-only: database bytes/disassembly only; no renames, patches, process attachment, live memory reads, or core scan.")
    add("Purpose: decode the transform bias, inspect USPMapStatus setters, and trace the native map-position call sites.")
    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORT: expected ImageBase 0x%X, found 0x%X" % (EXPECTED_IMAGEBASE, imagebase))
        return

    dump_global()

    add("")
    add("=" * 96)
    add("USPMapStatus CALLBACK IMPLEMENTATIONS")
    add("======================================")
    for ea, label in CALLBACKS:
        dump_function(ea, label)

    add("")
    add("=" * 96)
    add("NATIVE TRANSFORM CALLERS")
    add("========================")
    seen = set()
    for ea, label in CALLER_FUNCTIONS:
        func = ida_funcs.get_func(ea)
        start = func.start_ea if func else ea
        if start in seen:
            continue
        seen.add(start)
        dump_function(start, label)

    add("")
    add("FINAL SUMMARY")
    add("-------------")
    add("USPMapStatus callbacks requested: %d" % len(CALLBACKS))
    add("Native caller/init functions requested: %d" % len(seen))
    add("Global bias EA: 0x%X" % GLOBAL_BIAS_EA)
    add("END OF TRACE")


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
print("Report chars: %d | callbacks: %d | caller/init funcs: %d" % (
    len(report), len(CALLBACKS), len(seen) if "seen" in globals() else 0
))
