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

OUTPUT = "/tmp/SilverPalace_SPMapView_Coordinate_Methods.txt"
EXPECTED_IMAGEBASE = 0x100000000
MAX_INSTRUCTIONS = 900
MAX_PSEUDOCODE_CHARS = 42000
MAX_CALLERS = 80
MAX_CALLEES = 100
MAX_DYNAMIC_METHODS = 24

EXPLICIT_FUNCTIONS = (
    (0x1074139FC, "USPMapStatus method-registration function"),
    (0x1073FA770, "PosWorldToMap"),
    (0x1073FA7CC, "PosMapToWorld"),
    (0x1073FA830, "SizeMapToWorld"),
    (0x1073FA868, "SizeWorldToMap"),
    (0x1073FA8F8, "WorldPosToMapOffset"),
    (0x1073FA9E0, "WorldPosToMapLocation"),
    (0x1073FAA5C, "WidgetPosToMapLocation"),
    (0x1073FAA78, "GetCurMapFrameSize"),
    (0x106B8373C, "USPMapView::AddTile message handler"),
)

METHOD_STRING_RE = re.compile(
    r"(USPMapView::(AddTile|RemoveTile|SetTileSize|SetMapSize|"
    r"GetTileMaterialInstance|SetAllMaterialVectorParam)|"
    r"SPMapView::(AddTile|RemoveTile|SetTileSize|SetMapSize)|"
    r"WorldPosToMap|PosWorldToMap|PosMapToWorld|"
    r"SizeWorldToMap|SizeMapToWorld|WorldPosToMapOffset|"
    r"WorldPosToMapLocation|WidgetPosToMapLocation|"
    r"GetCurMapFrameSize|SetMapSizeInWorld|MapCenterPosInWorld|"
    r"MapImageOriginSize|MapWidgetSize|PixelSizeRate|MapSizeInWorld)",
    re.IGNORECASE
)


def clean(value, limit=1600):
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


def dump_function(start, label, evidence):
    func = ida_funcs.get_func(start)
    if func is None:
        add("")
        add("FUNCTION 0x%X | NOT_DEFINED | %s" % (start, label))
        return

    start = func.start_ea
    end = func.end_ea
    name = idc.get_func_name(start) or "sub_%X" % start

    add("")
    add("=" * 104)
    add("FUNCTION 0x%X-0x%X | %s" % (start, end, clean(name)))
    add("LABEL=" + clean(label, 1000))
    add("REQUESTED_EA=0x%X" % requested_addresses.get(start, start))
    add("EVIDENCE=" + clean(evidence, 6000))

    callers = set()
    try:
        for ref in idautils.CodeRefsTo(start, False):
            ref_owner = owner(ref)
            if ref_owner:
                callers.add((ref_owner[0], ref_owner[2], ref))
    except Exception:
        pass

    add("CALLERS=%d" % len(callers))
    for caller_start, caller_name, call_ea in sorted(callers)[:MAX_CALLERS]:
        add("  CALLER 0x%X | at 0x%X | %s" % (
            caller_start, call_ea, clean(caller_name)
        ))

    callees = {}
    count = 0
    add("DISASSEMBLY")
    try:
        for ea in idautils.FuncItems(start):
            disasm = idc.generate_disasm_line(ea, 0) or ""
            add("  0x%X  %s" % (ea, clean(disasm, 600)))
            count += 1
            try:
                mnem = idc.print_insn_mnem(ea).upper()
                if mnem in ("BL", "BLR", "B") or mnem.startswith("BL"):
                    for target in idautils.CodeRefsFrom(ea, False):
                        target_owner = owner(target)
                        if target_owner:
                            key = (target_owner[0], target_owner[2])
                            callees[key] = ea
            except Exception:
                pass
            if count >= MAX_INSTRUCTIONS:
                add("  DISASSEMBLY_TRUNCATED at %d instructions" % MAX_INSTRUCTIONS)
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
            pseudocode = str(ida_hexrays.decompile(start))
            if len(pseudocode) > MAX_PSEUDOCODE_CHARS:
                pseudocode = pseudocode[:MAX_PSEUDOCODE_CHARS] + "\n...<pseudocode truncated>"
            add(pseudocode)
        except Exception as exc:
            add("DECOMPILE_ERROR: " + clean(exc))
    else:
        add("HEX-RAYS_UNAVAILABLE")


def main():
    add("SILVER PALACE SPMapView COORDINATE METHOD TRACE")
    add("===============================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 500))
    imagebase = ida_nalt.get_imagebase()
    add("ImageBase=0x%X" % imagebase)
    add("Read-only: no renames, patches, process attachment, live memory reads, or core scan.")
    add("Target: exact USPMapStatus conversion callbacks and native USPMapView methods.")
    add("")

    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORT: expected ImageBase 0x%X, found 0x%X" % (
            EXPECTED_IMAGEBASE, imagebase
        ))
        return

    targets = {}
    for ea, label in EXPLICIT_FUNCTIONS:
        targets[ea] = {
            "label": label,
            "evidence": ["explicit callback address from USPMapStatus registration"],
        }

    try:
        all_strings = list(idautils.Strings())
    except Exception:
        all_strings = []
        add("STRING_ENUMERATION_ERROR")
        add(traceback.format_exc())

    hits = 0
    dynamic_refs = 0
    add("NATIVE METHOD STRING XREFS")
    add("--------------------------")

    for item in all_strings:
        try:
            value = str(item)
        except Exception:
            continue
        if not METHOD_STRING_RE.search(value):
            continue

        hits += 1
        try:
            xrefs = list(idautils.XrefsTo(item.ea))
        except Exception:
            xrefs = []

        add("")
        add("STRING 0x%X | xrefs=%d | %s" % (
            item.ea, len(xrefs), clean(value, 700)
        ))

        for ref in xrefs[:100]:
            ref_owner = owner(ref.frm)
            if ref_owner is None:
                add("  DATA_XREF 0x%X | %s" % (ref.frm, clean(idc.generate_disasm_line(ref.frm, 0), 400)))
                continue

            start, end, name = ref_owner
            add("  XREF 0x%X | FUNC=0x%X-0x%X %s | %s" % (
                ref.frm, start, end, clean(name),
                clean(idc.generate_disasm_line(ref.frm, 0), 400)
            ))

            if start not in targets and len(targets) < len(EXPLICIT_FUNCTIONS) + MAX_DYNAMIC_METHODS:
                targets[start] = {
                    "label": "native method / diagnostic owner reached from string",
                    "evidence": [],
                }
            if start in targets:
                targets[start]["evidence"].append(
                    "string 0x%X %s referenced at 0x%X" % (item.ea, clean(value, 250), ref.frm)
                )
            dynamic_refs += 1

    add("")
    add("SUMMARY OF STRING SEARCH")
    add("-------------------------")
    add("IDA strings enumerated: %d" % len(all_strings))
    add("Method-related string hits: %d" % hits)
    add("Code xrefs from method strings: %d" % dynamic_refs)
    add("Total target functions: %d" % len(targets))
    add("")

    add("TARGET FUNCTION ADDRESS MAP")
    add("---------------------------")
    for ea, info in sorted(targets.items()):
        func = ida_funcs.get_func(ea)
        if func is None:
            add("TARGET 0x%X | NOT_DEFINED | %s" % (ea, info["label"]))
        else:
            add("TARGET 0x%X | START=0x%X END=0x%X | %s" % (
                ea, func.start_ea, func.end_ea, info["label"]
            ))

    requested_addresses.clear()
    for ea in targets:
        func = ida_funcs.get_func(ea)
        if func is not None:
            requested_addresses[func.start_ea] = ea

    for ea, info in sorted(targets.items()):
        evidence = " || ".join(info["evidence"])
        dump_function(ea, info["label"], evidence)

    add("")
    add("FINAL SUMMARY")
    add("-------------")
    add("Explicit conversion callbacks requested: %d" % len(EXPLICIT_FUNCTIONS))
    add("Target function entries: %d" % len(targets))
    add("END OF TRACE")


lines = []
requested_addresses = {}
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
print("Report chars: %d | targets: %d" % (len(report), len(requested_addresses)))
