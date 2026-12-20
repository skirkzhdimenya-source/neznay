import re
import subprocess
import traceback

import ida_bytes
import ida_funcs
import ida_nalt
import idautils
import idc

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

OUTPUT = "/tmp/SilverPalace_SPMapStatus_Reflection_MapTile_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
MAX_INSTRUCTIONS = 500
MAX_PSEUDOCODE_CHARS = 14000
MAX_XREFS = 100

FUNCTIONS = [
    (0x101356400, "CreateMapStatus object-creation context helper"),
    (0x101418698, "CreateMapStatus helper receiving the NewObject diagnostic string"),
    (0x101415854, "CreateMapStatus object parameter/name helper"),
    (0x10141589C, "CreateMapStatus object construction helper"),
    (0x107421EE4, "CreateMapStatus status-map insertion helper"),
    (0x106159FC8, "SPMapStatus lazy Unreal class registration"),
    (0x106159E6C, "SPMapStatus class reflected initializer"),
    (0x106159F20, "SPMapStatus class metadata initializer"),
    (0x10615A070, "SPMapStatus class helper"),
    (0x10615A0AC, "SPMapStatus class helper"),
    (0x10615D2DC, "MapTile reflected type setup callback"),
    (0x10615D574, "MapTile type registration thunk"),
    (0x10481D208, "TileSize string code-xref owner"),
]

STRING_EAS = [
    (0x10A3D4ED2, "MapStatusMap"),
    (0x10A3D4EDF, "MapStatusMap_Key"),
    (0x10A3D5131, "MapTile"),
    (0x10AE1294C, "MapTile alternate string"),
    (0x10A268DD2, "TileSize"),
    (0x10A3CECD4, "TileSizeX"),
    (0x10A3CECDE, "TileSizeY"),
]

GLOBAL_EAS = [
    (0x10D597848, "qword_10D597848 SPMapStatus class"),
    (0x10D597818, "qword_10D597818 SPMapGrid class"),
    (0x10D597830, "qword_10D597830 SPMapMiniGrid class"),
    (0x10D426168, "qword_10D426168 MapTile registration"),
]

DATA_WINDOWS = [
    (0x10C4A95D0, 0x150, "USPMapSystem reflected property area near MapStatusMap"),
    (0x10C4ABA00, 0xA0, "MapTile reflected property area"),
    (0x10C4AAEC0, 0xA0, "TileSize data-reference area"),
    (0x10C46B7C0, 0xA0, "TileSizeX / TileSizeY data-reference area"),
]

CONFIG_STRINGS = [
    "C_MapTable",
    "C_MapRegionInfo_SP",
    "C_MapTile_SP",
    "C_MapLandmark",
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


def dump_xrefs(ea, label):
    try:
        refs = list(idautils.XrefsTo(ea, 0))
    except Exception:
        refs = []
    add("")
    add("XREF TARGET 0x%X | %s | COUNT=%d" % (ea, label, len(refs)))
    for ref in refs[:MAX_XREFS]:
        owner = get_owner(ref.frm)
        disasm = idc.generate_disasm_line(ref.frm, 0) or ""
        if owner:
            add("  CODE_XREF 0x%X | FUNC=0x%X %s | %s" % (
                ref.frm, owner[0], clean(owner[2], 350), clean(disasm, 350)
            ))
        else:
            add("  DATA_XREF 0x%X | %s" % (ref.frm, clean(disasm, 350)))


def main():
    add("SILVER PALACE SPMapStatus REFLECTION / MapTile TRACE")
    add("=====================================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 400))
    imagebase = ida_nalt.get_imagebase()
    add("ImageBase=0x%X" % imagebase)
    add("Read-only IDA analysis. No renames, patches, process attachment, live memory reads, or game writes.")
    add("Goal: inspect SPMapStatus reflected layout, MapStatusMap fields, and MapTile type metadata.")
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
    add("EXACT STRING XREFS")
    add("------------------")
    for ea, label in STRING_EAS:
        try:
            value = idc.get_strlit_contents(ea, -1, idc.STRTYPE_C)
            if isinstance(value, bytes):
                value = value.decode("utf-8", "replace")
            if value is None:
                value = "<string unavailable>"
        except Exception:
            value = "<string read error>"
        dump_xrefs(ea, "%s | %s" % (label, clean(value, 300)))

    add("")
    add("CLASS / TYPE GLOBAL XREFS")
    add("-------------------------")
    for ea, label in GLOBAL_EAS:
        dump_xrefs(ea, label)

    add("")
    add("CONFIG TABLE STRING SCAN")
    add("------------------------")
    config_hits = 0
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
        if any(term.lower() in value.lower() for term in CONFIG_STRINGS):
            config_hits += 1
            add("  STRING 0x%X | %s" % (item.ea, clean(value, 500)))
            try:
                refs = list(idautils.XrefsTo(item.ea, 0))
            except Exception:
                refs = []
            for ref in refs[:MAX_XREFS]:
                owner = get_owner(ref.frm)
                if owner:
                    add("    CODE_XREF 0x%X | FUNC=0x%X %s" % (
                        ref.frm, owner[0], clean(owner[2], 350)
                    ))
                else:
                    add("    DATA_XREF 0x%X" % ref.frm)
    add("CONFIG_TABLE_STRING_HITS=%d" % config_hits)

    add("")
    add("REFLECTION DATA WINDOWS")
    add("-----------------------")
    for ea, size, label in DATA_WINDOWS:
        try:
            raw = ida_bytes.get_bytes(ea, size)
            if raw is None:
                add("WINDOW 0x%X | %s | UNAVAILABLE" % (ea, label))
            else:
                add("WINDOW 0x%X | SIZE=0x%X | %s" % (ea, size, label))
                hexline = raw.hex()
                for offset in range(0, len(hexline), 128):
                    add("  +0x%04X %s" % (
                        (offset // 2), hexline[offset:offset + 128]
                    ))
        except Exception as exc:
            add("WINDOW 0x%X | ERROR: %s" % (ea, clean(exc)))

    add("")
    add("FUNCTION BODIES")
    add("---------------")
    for ea, label in FUNCTIONS:
        dump_function(ea, label)

    add("")
    add("FINAL SUMMARY")
    add("-------------")
    add("Explicit functions requested: %d" % len(FUNCTIONS))
    add("Exact string targets: %d" % len(STRING_EAS))
    add("Class/type globals: %d" % len(GLOBAL_EAS))
    add("Config table string hits: %d" % config_hits)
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
