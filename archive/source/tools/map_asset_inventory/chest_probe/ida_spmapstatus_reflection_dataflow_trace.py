import re
import struct
import traceback
import subprocess

import ida_bytes
import ida_funcs
import ida_name
import ida_nalt
import idautils
import idc

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

OUTPUT = "/tmp/SilverPalace_SPMapStatus_Reflection_Dataflow_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
COMMENT_MARKER = "[SPMAP-RE-NAME]"
MAX_XREFS = 100
MAX_INSTRUCTIONS = 500
MAX_PSEUDOCODE = 18000

# Property-name data references observed in the previous consolidated trace.
# These are references to string literals, not yet assumed to be complete
# FProperty descriptors. This script decodes the surrounding metadata.
PROPERTY_STRINGS = [
    (0x10A3D4CCF, "ScaleMin"),
    (0x10A3D4CD8, "ScaleMax"),
    (0x10A3D4CE1, "MapImageOriginSize"),
    (0x10A3D4CF4, "MapCenterPosInWorld"),
    (0x10A3D4D08, "PixelSizeRate"),
    (0x10A2E23F3, "ScaleValue"),
    (0x10A3D4D16, "MaxOffset"),
    (0x10A3D4D20, "MinOffset"),
    (0x10A3D4D2A, "MapWidgetSize"),
    (0x10A3D4D38, "MapSizeInWorld"),
    (0x10A3D4C26, "SetScaleValueByAlpha"),
    (0x10A43CD1B, "SetMapImageOriginSize"),
    (0x10A43CD31, "SetMapCenterPosInWorld"),
    (0x10A43CD48, "SetPixelSizeRate"),
    (0x10A43CD92, "SetMapSizeInWorld"),
]

# All static metadata references for ScaleValue seen in the last report.
ADDITIONAL_PROPERTY_REFS = [
    (0x10C4A7A18, "ScaleMin property metadata"),
    (0x10C4A7A50, "ScaleMax property metadata"),
    (0x10C4A7B00, "MapImageOriginSize property metadata"),
    (0x10C4A7B40, "MapCenterPosInWorld property metadata"),
    (0x10C4A7B80, "PixelSizeRate property metadata"),
    (0x10BC64348, "ScaleValue additional data reference A"),
    (0x10C4A7BB8, "ScaleValue property metadata"),
    (0x10C640DF8, "ScaleValue additional data reference B"),
    (0x10C709248, "ScaleValue additional data reference C"),
    (0x10C4A7BF0, "MaxOffset property metadata"),
    (0x10C7C5A80, "MaxOffset additional data reference"),
    (0x10C4A7C30, "MinOffset property metadata"),
    (0x10C4A7C70, "MapWidgetSize property metadata"),
    (0x10C4A7CB0, "MapSizeInWorld property metadata"),
]

DATA_WINDOWS = [
    (0x10C4A7800, 0x700, "SPMapStatus reflected property metadata cluster"),
    (0x10BC64308, 0xA0, "ScaleValue external metadata reference A"),
    (0x10C640DB8, 0xA0, "ScaleValue external metadata reference B"),
    (0x10C709208, 0xA0, "ScaleValue external metadata reference C"),
    (0x10C7C5A40, 0xA0, "MaxOffset external metadata reference"),
    (0x10CB3ADB0, 0xA0, "ScaleMin and ScaleMax second metadata cluster"),
]

FUNCTIONS = [
    (0x1074139FC, "USPMapStatus Lua type registration"),
    (0x107414390, "HYP property-registration helper for MapType"),
    (0x107414624, "HYP scalar reflected-property registration helper"),
    (0x1074148B8, "HYP pair/vector reflected-property registration helper"),
    (0x107414B4C, "HYP array reflected-property registration helper"),
    (0x107414DE0, "HYP SetMapType method-registration bridge"),
    (0x107414F1C, "HYP scalar method-registration bridge"),
    (0x107415058, "HYP pair method-registration bridge"),
    (0x107416E64, "HYP scalar method dispatch target"),
    (0x107417294, "HYP pair method dispatch target"),
    (0x106159E6C, "SPMapStatus reflected class initializer"),
    (0x106159FC8, "SPMapStatus lazy UClass registration"),
    (0x10615A070, "SPMapStatus object initialization callback"),
    (0x10615A0AC, "SPMapStatus class reference initializer"),
    (0x10742D264, "global initializer that registers map Lua types"),
    (0x1073FB218, "USPMapSystem CreateMapStatus"),
    (0x107419D4C, "USPMapSystem Lua type registration"),
    (0x10615A86C, "CreateMapStatus Lua argument adapter"),
    (0x10615ADE4, "GetMapStatus Lua argument adapter"),
]

# Search broad but map-specific string groups. Results are filtered by exact
# semantic terms and xrefs, avoiding generic substring matches like setOffset:.
MAP_STRING_RE = re.compile(
    r"(?:^|[^A-Za-z0-9_])(?:C_)?(?:MapTable|MapRegionInfo|MapTile|MapLandmark|"
    r"MapStatus|MapGrid|MapMiniGrid|MapCenterPosInWorld|PixelSizeRate|"
    r"MapImageOriginSize|MapWidgetSize|MapSizeInWorld|ScaleValue|"
    r"TileRowNum|TileColNum|RegionInfo|Landmark|WorldPosToMap|"
    r"PosWorldToMap|PosMapToWorld|SetMapCenterPosInWorld|"
    r"SetMapSizeInWorld|SetPixelSizeRate|SetMapImageOriginSize)(?:[^A-Za-z0-9_]|$)",
    re.IGNORECASE
)
LUA_HINT_RE = re.compile(r"(?:map|world|tile|region|landmark|scale|offset)", re.IGNORECASE)

lines = []


def add(value=""):
    lines.append(str(value))


def clean(value, limit=1200):
    try:
        text = str(value).replace("\r", " ").replace("\n", " ")
    except Exception:
        text = "<?>"
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit] + "...<truncated>"


def owner(ea):
    try:
        f = ida_funcs.get_func(ea)
        if f is None:
            return None
        return f
    except Exception:
        return None


def read_string(ea):
    for typ in (getattr(idc, "STRTYPE_C", 0), getattr(idc, "STRTYPE_C_16", -1)):
        try:
            raw = idc.get_strlit_contents(ea, -1, typ)
            if raw:
                if isinstance(raw, bytes):
                    if typ == getattr(idc, "STRTYPE_C_16", -999):
                        return raw.decode("utf-16le", "replace")
                    return raw.decode("utf-8", "replace")
                return str(raw)
        except Exception:
            pass
    return None


def describe_qword(value):
    if value == 0:
        return "NULL"
    parts = []
    try:
        if ida_bytes.is_loaded(value):
            name = idc.get_name(value)
            if name:
                parts.append("name=" + clean(name, 180))
            f = owner(value)
            if f:
                parts.append("function=0x%X-%0X %s" % (
                    f.start_ea, f.end_ea, clean(idc.get_func_name(f.start_ea), 180)
                ))
            string = read_string(value)
            if string:
                parts.append("string=%r" % clean(string, 180))
    except Exception:
        pass
    return "; ".join(parts) if parts else "unresolved"


def dump_xrefs(ea, label, max_refs=MAX_XREFS):
    try:
        refs = list(idautils.XrefsTo(ea, 0))
    except Exception as exc:
        add("XREF_ERROR 0x%X %s" % (ea, clean(exc)))
        return []
    add("XREF 0x%X | %s | COUNT=%d" % (ea, label, len(refs)))
    for ref in refs[:max_refs]:
        f = owner(ref.frm)
        dis = idc.generate_disasm_line(ref.frm, 0) or ""
        if f:
            name = idc.get_func_name(f.start_ea) or ("sub_%X" % f.start_ea)
            add("  CODE 0x%X | FUNC=0x%X %s | %s" % (
                ref.frm, f.start_ea, clean(name, 200), clean(dis, 350)
            ))
        else:
            add("  DATA 0x%X | %s" % (ref.frm, clean(dis, 350)))
    if len(refs) > max_refs:
        add("  TRUNCATED=%d" % (len(refs) - max_refs))
    return refs


def dump_window(base, size, label):
    add("")
    add("=" * 104)
    add("DATA WINDOW 0x%X SIZE=0x%X | %s" % (base, size, label))
    try:
        raw = ida_bytes.get_bytes(base, size)
    except Exception:
        raw = None
    if raw is None:
        add("UNREADABLE")
        return
    for off in range(0, len(raw), 16):
        add("  +0x%04X %s" % (off, raw[off:off + 16].hex()))
    add("QWORD VIEW")
    for off in range(0, len(raw) - 7, 8):
        ea = base + off
        value = ida_bytes.get_qword(ea)
        if value >= 0x100000000:
            desc = describe_qword(value)
        else:
            desc = "scalar"
        add("  +0x%04X [0x%X] 0x%016X | %s" % (
            off, ea, value, desc
        ))


def dump_function(ea, label):
    f = ida_funcs.get_func(ea)
    add("")
    add("=" * 104)
    if f is None:
        add("FUNCTION 0x%X NOT_DEFINED | %s" % (ea, label))
        return
    start, end = f.start_ea, f.end_ea
    name = idc.get_func_name(start) or ("sub_%X" % start)
    add("FUNCTION 0x%X-0x%X %s | %s" % (
        start, end, clean(name, 200), label
    ))
    callers = set()
    try:
        for ref in idautils.CodeRefsTo(start, False):
            caller = owner(ref)
            if caller:
                callers.add((caller.start_ea, ref, idc.get_func_name(caller.start_ea)))
    except Exception:
        pass
    add("CALLERS=%d" % len(callers))
    for cstart, call_ea, cname in sorted(callers)[:MAX_XREFS]:
        add("  0x%X at 0x%X %s" % (cstart, call_ea, clean(cname, 180)))
    add("DISASSEMBLY")
    count = 0
    try:
        for item in idautils.FuncItems(start):
            dis = idc.generate_disasm_line(item, 0) or ""
            add("  0x%X %s" % (item, clean(dis, 400)))
            count += 1
            if count >= MAX_INSTRUCTIONS:
                add("  TRUNCATED_AFTER=%d" % MAX_INSTRUCTIONS)
                break
    except Exception:
        add("DISASSEMBLY_ERROR")
        add(traceback.format_exc())
    if ida_hexrays is not None:
        add("HEX-RAYS")
        try:
            pseudo = str(ida_hexrays.decompile(start))
            add(pseudo[:MAX_PSEUDOCODE] + (
                "\n...<truncated>" if len(pseudo) > MAX_PSEUDOCODE else ""
            ))
        except Exception as exc:
            add("DECOMPILE_ERROR=" + clean(exc))


def dump_property_refs():
    add("")
    add("A. REFLECTED PROPERTY STRING REFERENCES")
    add("---------------------------------------")
    for ea, name in PROPERTY_STRINGS:
        refs = dump_xrefs(ea, name)
        for ref in refs:
            if owner(ref.frm) is None:
                # The address is a data slot holding a string pointer.
                # Dump a bounded context to identify its owning descriptor.
                dump_xrefs(ref.frm, name + " data-slot xrefs", max_refs=30)


def discover_map_strings():
    add("")
    add("B. WIDER MAP / LUA / CONFIG STRING SEARCH")
    add("-----------------------------------------")
    try:
        all_strings = list(idautils.Strings())
    except Exception as exc:
        add("STRING_ENUMERATION_ERROR=" + clean(exc))
        return
    map_hits = []
    lua_hits = []
    for item in all_strings:
        value = clean(str(item), 260)
        ea = int(item.ea)
        if MAP_STRING_RE.search(value):
            map_hits.append((ea, value))
        elif LUA_HINT_RE.search(value) and (
            "map" in value.lower() or "tile" in value.lower()
        ):
            lua_hits.append((ea, value))
    add("MAP_SEMANTIC_STRINGS=%d" % len(map_hits))
    for ea, value in map_hits[:500]:
        add("STRING 0x%X %r" % (ea, value))
        dump_xrefs(ea, value, max_refs=20)
    add("SECONDARY_LUA_OR_RESOURCE_HINT_STRINGS=%d" % len(lua_hits))
    for ea, value in lua_hits[:100]:
        add("STRING 0x%X %r" % (ea, value))
        dump_xrefs(ea, value, max_refs=8)
    if len(map_hits) > 500:
        add("MAP_STRING_LIST_TRUNCATED=%d" % (len(map_hits) - 500))
    if len(lua_hits) > 100:
        add("SECONDARY_STRING_LIST_TRUNCATED=%d" % (len(lua_hits) - 100))


def audit_metadata_addresses():
    add("")
    add("C. REFERENCE SLOTS AND THEIR NEIGHBORHOODS")
    add("------------------------------------------")
    seen = set()
    for ea, label in ADDITIONAL_PROPERTY_REFS:
        add("")
        add("REFERENCE_SLOT 0x%X | %s | segment=%s" % (
            ea, label, idc.get_segm_name(ea) or "?"
        ))
        dump_xrefs(ea, label + " address xrefs", max_refs=40)
        base = ea - 0x40
        if base not in seen:
            seen.add(base)
            dump_window(base, 0xA0, label + " context")


def inspect_map_status_registration():
    add("")
    add("D. USPMapStatus REFLECTION REGISTRATION FUNCTIONS")
    add("-------------------------------------------------")
    for ea, label in FUNCTIONS:
        dump_function(ea, label)


def apply_new_hypothesis_names():
    add("")
    add("E. NEW FUNCTION NAMES / HYPOTHESES")
    add("----------------------------------")
    # This helper is paired with SetMapType in the Lua registration sequence,
    # but its complete generic bridge behavior is not yet established.
    entries = [
        (0x107414DE0, "HYP_USPMapStatus_RegisterMapTypeMethodBridge",
         "HYPOTHESIS",
         "Called while registering the SetMapType native method; exact generic bridge behavior still needs complete reconstruction.")
    ]
    for ea, desired, confidence, evidence in entries:
        f = ida_funcs.get_func(ea)
        if f is None or f.start_ea != ea:
            add("SKIP_NOT_FUNCTION 0x%X %s" % (ea, desired))
            continue
        current = idc.get_name(ea) or ""
        if current == desired:
            status = "ALREADY_CORRECT"
        else:
            old_comment = ida_funcs.get_func_cmt(f, 0) or ""
            own_hyp = current.startswith("HYP_") and COMMENT_MARKER in old_comment
            generic = (not current) or current.startswith((
                "sub_", "nullsub_", "loc_", "unk_", "byte_", "word_",
                "dword_", "qword_", "off_", "FUN_"
            ))
            if generic or own_hyp:
                try:
                    status = "RENAMED" if ida_name.set_name(ea, desired, ida_name.SN_CHECK) else "NAME_COLLISION_OR_ERROR"
                except Exception as exc:
                    status = "SET_NAME_ERROR " + clean(exc)
            else:
                status = "SKIP_NON_GENERIC_EXISTING_NAME"
        old = ida_funcs.get_func_cmt(f, 0) or ""
        note = "%s %s\nEvidence: %s" % (COMMENT_MARKER, confidence, evidence)
        if COMMENT_MARKER in old:
            old = old.split(COMMENT_MARKER, 1)[0].rstrip()
        new_comment = (old + "\n\n" + note).strip() if old else note
        cmt_ok = ida_funcs.set_func_cmt(f, new_comment, 0)
        add("%s 0x%X | %s | comment_ok=%s | %s" % (
            status, ea, idc.get_name(ea), cmt_ok, evidence
        ))


def main():
    add("SILVER PALACE SPMapStatus REFLECTION DATAFLOW TRACE")
    add("==================================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 300))
    imagebase = ida_nalt.get_imagebase()
    add("ImageBase=0x%X" % imagebase)
    add("Static IDA database analysis. No process attachment, live memory reads, binary patches, or game writes.")
    add("This pass inspects reflected property metadata and registration helpers; it does not infer a table-to-setter path without evidence.")
    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORT: expected ImageBase 0x%X; no renames performed." % EXPECTED_IMAGEBASE)
        return
    dump_property_refs()
    discover_map_strings()
    audit_metadata_addresses()
    for base, size, label in DATA_WINDOWS:
        dump_window(base, size, label)
    inspect_map_status_registration()
    apply_new_hypothesis_names()
    add("")
    add("END OF TRACE")


try:
    main()
except Exception:
    add("FATAL_ERROR")
    add(traceback.format_exc())

report = "\n".join(lines) + "\n"
try:
    with open(OUTPUT, "w", encoding="utf-8") as handle:
        handle.write(report)
    save_status = "OK"
except Exception as exc:
    save_status = "ERROR " + clean(exc)
try:
    cp = subprocess.run(["/usr/bin/pbcopy"], input=report, text=True,
                        capture_output=True, check=False)
    clipboard_status = "EXIT=%s" % cp.returncode
except Exception as exc:
    clipboard_status = "ERROR " + clean(exc)
print(report)
print("REPORT_PATH=" + OUTPUT)
print("SAVE_STATUS=" + save_status)
print("CLIPBOARD_STATUS=" + clipboard_status)
