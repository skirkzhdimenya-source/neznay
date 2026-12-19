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

OUTPUT = "/tmp/SilverPalace_SPMapSystem_Lua_Factory_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
MAX_INSTRUCTIONS = 500
MAX_PSEUDOCODE_CHARS = 14000
MAX_XREFS = 80
MAX_STRING_HITS = 180

FUNCTIONS = [
    (0x107419D4C, "USPMapSystem Lua type registration; method-to-callback mapping"),
    (0x10741BB00, "Lua closure callback registered for CreateMapStatus"),
    (0x10741BB64, "Lua closure callback registered for GetMapStatus"),
    (0x106159FC8, "Object factory invoked by CreateMapStatus"),
    (0x1061572C4, "Object factory invoked by CreateMapGrid"),
    (0x106157D48, "Object factory invoked by CreateMapMiniGrid"),
    (0x10615A86C, "Native caller adapter for CreateMapStatus"),
    (0x10615ADE4, "Native caller adapter for GetMapStatus"),
    (0x10615AB78, "Native caller adapter for DestroyMapStatus"),
    (0x10615A77C, "Native caller adapter for CreateMapGrid"),
    (0x10615AC3C, "Native caller adapter for GetMapGrid"),
    (0x10615A9F0, "Native caller adapter for DestroyMapGrid"),
    (0x10615A7F4, "Native caller adapter for CreateMapMiniGrid"),
    (0x10615AD10, "Native caller adapter for GetMapMiniGrid"),
    (0x10615AAB4, "Native caller adapter for DestroyMapMiniGrid"),
    (0x10615D574, "Code xref owner for MapTile string"),
]

STRING_TERMS = [
    "USPMapSystem",
    "USPMapStatus",
    "C_MapTable",
    "C_MapRegionInfo_SP",
    "C_MapTile_SP",
    "C_MapLandmark",
    "MapCenterPosInWorld",
    "MapSizeInWorld",
    "MapImageOriginSize",
    "PixelSizeRate",
    "SetMapCenterPosInWorld",
    "SetMapSizeInWorld",
    "SetPixelSizeRate",
    "MapType",
    "CreateMapStatus",
    "GetMapStatus",
    "DestroyMapStatus",
    "MapTile",
    "TileSize",
    "MiniMapTileSize",
    "MapTable",
    "MapStatus",
    "ConvertMapType",
    "WorldPosToMapLocation",
]


def clean(value, limit=1200):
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


def dump_function(ea, label):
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
    add("LABEL=" + clean(label, 700))

    callers = set()
    try:
        for ref in idautils.CodeRefsTo(start, False):
            owner = get_owner(ref)
            if owner:
                callers.add((owner[0], owner[2], ref))
    except Exception:
        pass

    add("CALLERS=%d" % len(callers))
    for caller_start, caller_name, call_ea in sorted(callers)[:MAX_XREFS]:
        add("  CALLER 0x%X | at 0x%X | %s" % (
            caller_start, call_ea, clean(caller_name, 350)
        ))

    targets = {}
    add("DISASSEMBLY")
    count = 0
    try:
        for item_ea in idautils.FuncItems(start):
            line = idc.generate_disasm_line(item_ea, 0) or ""
            add("  0x%X  %s" % (item_ea, clean(line, 450)))
            count += 1
            try:
                mnem = idc.print_insn_mnem(item_ea).upper()
                if mnem == "BL" or mnem.startswith("BL"):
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
            target_start, call_ea, clean(target_name, 350)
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
    add("SILVER PALACE SPMapSystem LUA / FACTORY TRACE")
    add("==============================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 400))
    imagebase = ida_nalt.get_imagebase()
    add("ImageBase=0x%X" % imagebase)
    add("Read-only IDA analysis. No renames, patches, process attachment, live memory reads, or game writes.")
    add("Goal: map Lua callbacks to native methods, inspect object factories and map-system callers.")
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
    add("TARGET STRING XREFS")
    add("-------------------")
    string_hits = 0
    code_refs = 0
    owners = {}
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
            item.ea, clean(value, 600), len(refs)
        ))
        for ref in refs[:MAX_XREFS]:
            owner = get_owner(ref.frm)
            disasm = idc.generate_disasm_line(ref.frm, 0) or ""
            if owner:
                code_refs += 1
                owners[owner[0]] = owner[2]
                add("  CODE_XREF 0x%X | FUNC=0x%X %s | %s" % (
                    ref.frm, owner[0], clean(owner[2], 350), clean(disasm, 350)
                ))
            else:
                add("  DATA_XREF 0x%X | %s" % (ref.frm, clean(disasm, 350)))
        if string_hits >= MAX_STRING_HITS:
            add("STRING_SCAN_TRUNCATED at %d hits" % MAX_STRING_HITS)
            break

    add("")
    add("STRING OWNER FUNCTIONS")
    add("-----------------------")
    add("UNIQUE_OWNER_FUNCTIONS=%d" % len(owners))
    for owner_ea, owner_name in sorted(owners.items()):
        add("  OWNER 0x%X | %s" % (owner_ea, clean(owner_name, 400)))

    add("")
    add("FUNCTION BODIES")
    add("---------------")
    for ea, label in FUNCTIONS:
        dump_function(ea, label)

    add("")
    add("FINAL SUMMARY")
    add("-------------")
    add("Explicit functions requested: %d" % len(FUNCTIONS))
    add("Target strings matched: %d" % string_hits)
    add("Code xrefs from target strings: %d" % code_refs)
    add("Unique string-owner functions: %d" % len(owners))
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
