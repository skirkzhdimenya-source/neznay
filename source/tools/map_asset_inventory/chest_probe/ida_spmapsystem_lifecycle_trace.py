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

OUTPUT = "/tmp/SilverPalace_SPMapSystem_Lifecycle_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
MAX_INSTRUCTIONS = 450
MAX_PSEUDOCODE_CHARS = 18000
MAX_XREFS = 100
MAX_OWNER_FUNCTIONS = 30

FUNCTIONS = [
    (0x1073FB218, "USPMapSystem CreateMapStatus callback"),
    (0x1073FB3B4, "USPMapSystem GetMapStatus callback"),
    (0x1073FB448, "USPMapSystem DestroyMapStatus callback"),
    (0x1073FB580, "USPMapSystem CreateMapGrid callback"),
    (0x1073FB6EC, "USPMapSystem GetMapGrid callback"),
    (0x1073FB780, "USPMapSystem DestroyMapGrid callback"),
    (0x1073FB8B8, "USPMapSystem DestroyAllMapGrid callback"),
    (0x1073FB914, "USPMapSystem QueryTagsData callback"),
    (0x1073FBAD0, "USPMapSystem SetTagToGrid callback"),
    (0x1073FBBC4, "USPMapSystem BuildMapGrid callback"),
    (0x1073FBCA0, "USPMapSystem CreateMapMiniGrid callback"),
    (0x1073FBE0C, "USPMapSystem GetMapMiniGrid callback"),
    (0x1073FBE80, "USPMapSystem DestroyMapMiniGrid callback"),
    (0x1073FBF8C, "USPMapSystem DestroyAllMapMiniGrid callback"),
    (0x1073FBFE8, "USPMapSystem QueryMapMiniGridTagsData callback"),
    (0x1073FC158, "USPMapSystem SetTagToMapMiniGrid callback"),
    (0x1073FC228, "USPMapSystem RemoveTagFromMiniGrid callback"),
    (0x107417294, "Lua bridge closure used by two-double setter bindings"),
    (0x107416E64, "Lua bridge closure used by scalar setter bindings"),
    (0x107415194, "Lua bridge registration helper for SetAlphaAtLocation"),
    (0x1074148B8, "USPMapStatus two-double property registration helper"),
    (0x107414624, "USPMapStatus scalar property registration helper"),
    (0x10741A308, "USPMapSystem CreateMapStatus method registration helper"),
    (0x10741A444, "USPMapSystem GetMapStatus method registration helper"),
]

STRING_TERMS = [
    "C_MapTable",
    "C_MapRegionInfo",
    "C_MapTile",
    "C_MapLandmark",
    "MapTable",
    "MapRegionInfo",
    "MapTile",
    "MapLandmark",
    "CreateMapStatus",
    "GetMapStatus",
    "SetMapSizeInWorld",
    "MapSizeInWorld",
    "MapCenterPosInWorld",
    "MapImageOriginSize",
    "PixelSizeRate",
    "MapType",
    "MapID",
    "MapId",
]

FUNCTION_NAME_TERMS = re.compile(
    r"map|grid|status|tile|region|landmark|worldpos|datatable",
    re.IGNORECASE
)


def clean(value, limit=1400):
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


def get_owner(ea):
    try:
        func = ida_funcs.get_func(ea)
        if func is None:
            return None
        name = idc.get_func_name(func.start_ea) or "sub_%X" % func.start_ea
        return func.start_ea, func.end_ea, name
    except Exception:
        return None


def dump_function(ea, label, include_callers=True):
    func = ida_funcs.get_func(ea)
    add("")
    add("=" * 108)
    if func is None:
        add("FUNCTION 0x%X | NOT_DEFINED | %s" % (ea, label))
        return

    start = func.start_ea
    end = func.end_ea
    name = idc.get_func_name(start) or "sub_%X" % start
    add("FUNCTION 0x%X-0x%X | %s" % (start, end, clean(name)))
    add("REQUESTED_EA=0x%X" % ea)
    add("LABEL=" + clean(label, 800))

    callers = set()
    if include_callers:
        try:
            for ref in idautils.CodeRefsTo(start, False):
                ref_owner = get_owner(ref)
                if ref_owner:
                    callers.add((ref_owner[0], ref_owner[2], ref))
        except Exception:
            pass

    add("CALLERS=%d" % len(callers))
    for caller_start, caller_name, call_ea in sorted(callers)[:MAX_XREFS]:
        add("  CALLER 0x%X | at 0x%X | %s" % (
            caller_start, call_ea, clean(caller_name, 400)
        ))

    targets = {}
    add("DISASSEMBLY")
    count = 0
    try:
        for item_ea in idautils.FuncItems(start):
            disasm = idc.generate_disasm_line(item_ea, 0) or ""
            add("  0x%X  %s" % (item_ea, clean(disasm, 500)))
            count += 1
            try:
                mnem = idc.print_insn_mnem(item_ea).upper()
                if mnem in ("BL", "B") or mnem.startswith("BL"):
                    for target in idautils.CodeRefsFrom(item_ea, False):
                        target_owner = get_owner(target)
                        if target_owner:
                            targets[(target_owner[0], target_owner[2])] = item_ea
            except Exception:
                pass
            if count >= MAX_INSTRUCTIONS:
                add("  DISASSEMBLY_TRUNCATED at %d instructions" % MAX_INSTRUCTIONS)
                break
    except Exception:
        add("DISASSEMBLY_ERROR")
        add(traceback.format_exc())

    add("DIRECT_CODE_TARGETS=%d" % len(targets))
    for (target_start, target_name), call_ea in sorted(targets.items()):
        add("  TARGET 0x%X | callsite=0x%X | %s" % (
            target_start, call_ea, clean(target_name, 400)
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
    add("SILVER PALACE SPMapSystem LIFECYCLE TRACE")
    add("========================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 500))
    imagebase = ida_nalt.get_imagebase()
    add("ImageBase=0x%X" % imagebase)
    add("Read-only IDA database analysis. No renames, patches, process attachment, live memory reads, or game writes.")
    add("Goal: resolve CreateMapStatus/GetMapStatus implementation, map-grid linkage, and config-table references.")
    add("")

    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORT: expected ImageBase 0x%X, found 0x%X" % (
            EXPECTED_IMAGEBASE, imagebase
        ))
        return

    add("TARGET FUNCTIONS")
    add("----------------")
    for ea, label in FUNCTIONS:
        func = ida_funcs.get_func(ea)
        if func is None:
            add("TARGET 0x%X | NOT_DEFINED | %s" % (ea, label))
        else:
            add("TARGET 0x%X | START=0x%X END=0x%X | %s" % (
                ea, func.start_ea, func.end_ea, label
            ))

    add("")
    add("STRING REFERENCES")
    add("-----------------")
    string_hits = 0
    code_refs = 0
    owner_functions = {}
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
        if not any(term.lower() in value.lower() for term in STRING_TERMS):
            continue

        string_hits += 1
        try:
            refs = list(idautils.XrefsTo(item.ea, 0))
        except Exception:
            refs = []

        add("")
        add("STRING 0x%X | %s | XREFS=%d" % (
            item.ea, clean(value, 800), len(refs)
        ))

        for ref in refs[:MAX_XREFS]:
            ref_owner = get_owner(ref.frm)
            disasm = idc.generate_disasm_line(ref.frm, 0) or ""
            if ref_owner:
                code_refs += 1
                owner_functions[ref_owner[0]] = ref_owner[2]
                add("  XREF 0x%X | FUNC=0x%X %s | %s" % (
                    ref.frm, ref_owner[0], clean(ref_owner[2], 400),
                    clean(disasm, 450)
                ))
            else:
                add("  DATA_XREF 0x%X | %s" % (
                    ref.frm, clean(disasm, 450)
                ))

    add("")
    add("STRING XREF OWNER FUNCTIONS")
    add("---------------------------")
    ordered_owners = sorted(owner_functions.items())
    add("UNIQUE_OWNER_FUNCTIONS=%d" % len(ordered_owners))
    for owner_ea, owner_name in ordered_owners[:MAX_OWNER_FUNCTIONS]:
        add("  OWNER 0x%X | %s" % (owner_ea, clean(owner_name, 500)))

    add("")
    add("FUNCTION BODIES")
    add("---------------")
    for ea, label in FUNCTIONS:
        dump_function(ea, label)

    add("")
    add("FINAL SUMMARY")
    add("-------------")
    add("Explicit functions requested: %d" % len(FUNCTIONS))
    add("Config/map strings matched: %d" % string_hits)
    add("Code xrefs from matched strings: %d" % code_refs)
    add("Unique owner functions: %d" % len(owner_functions))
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
