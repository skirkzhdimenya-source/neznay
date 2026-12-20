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

OUTPUT = "/tmp/SilverPalace_SPMapView_Config_Application_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000

MAX_OFFSET_CANDIDATES = 32
MAX_STRING_CANDIDATES = 24
MAX_INSTRUCTIONS_PER_FUNCTION = 220
MAX_PSEUDOCODE_CHARS = 14000
MAX_CALLERS = 40
MAX_CALLEES = 60

FIELD_OFFSETS = {
    0x28: "MapType",
    0x30: "ScaleMin",
    0x38: "ScaleMax",
    0x40: "Alpha",
    0x48: "Offset",
    0x58: "MapImageOriginSize",
    0x68: "MapCenterPosInWorld",
    0x78: "PixelSizeRate",
    0x80: "ScaleValue",
    0x88: "MaxOffset",
    0x98: "MinOffset",
    0xA8: "MapWidgetSize",
    0xB8: "MapSizeInWorld",
    0xC8: "DuctMapPosList",
    0xD8: "DuctMapDirList",
}

EXPLICIT_FUNCTIONS = [
    (0x1074139FC, "USPMapStatus method registration"),
    (0x10742D264, "USPMapStatus initialization"),
    (0x1073FA678, "SetOffset"),
    (0x1073FA680, "SetMapImageOriginSize"),
    (0x1073FA688, "SetMapCenterPosInWorld"),
    (0x1073FA690, "SetPixelSizeRate"),
    (0x1073FA698, "SetScaleValue"),
    (0x1073FA6A0, "SetMaxOffset"),
    (0x1073FA6A8, "SetMinOffset"),
    (0x1073FA6B0, "SetMapWidgetSize"),
    (0x1073FA6B8, "SetMapSizeInWorld"),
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
    (0x1073FAB20, "WorldPosToMapOriginPos"),
    (0x106B8373C, "USPMapView AddTile message handler"),
]

STRING_RE = re.compile(
    r"(USPMapView|SPMapView|SetTileSize|SetMapSize|AddTile|RemoveTile|"
    r"GetTileMaterialInstance|SetAllMaterialVectorParam|"
    r"PixelSizeRate|MapSizeInWorld|MapImageOriginSize|"
    r"MapCenterPosInWorld|MapWidgetSize|WorldPosToMap|"
    r"PosWorldToMap|PosMapToWorld|MapOffset|MapOrigin|"
    r"MapTile|TileRowNum|TileColNum|TileSize|C_MapTile_SP|"
    r"C_MapRegionInfo_SP)",
    re.IGNORECASE
)

MEMORY_OPERAND_RE = re.compile(r"\[[^\]]+\]", re.IGNORECASE)
OFFSET_TOKEN_RE = re.compile(r"(?:#|\+)(0x[0-9a-f]+|[0-9a-f]+h?)", re.IGNORECASE)


def clean(value, limit=1600):
    try:
        text = str(value).replace("\r", " ").replace("\n", " ")
    except Exception:
        text = "<?>"
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[:limit] + "...<truncated>"
    return text


def add(value=""):
    lines.append(str(value))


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


def parse_offset_token(token):
    token = token.lower()
    if token.endswith("h"):
        token = token[:-1]
    if token.startswith("0x"):
        token = token[2:]
    try:
        return int(token, 16)
    except Exception:
        return None


def field_refs_in_line(text):
    if not MEMORY_OPERAND_RE.search(text):
        return []
    found = []
    for token in OFFSET_TOKEN_RE.findall(text):
        value = parse_offset_token(token)
        if value in FIELD_OFFSETS:
            found.append(value)
    return sorted(set(found))


def function_start(ea):
    try:
        func = ida_funcs.get_func(ea)
        return func.start_ea if func else None
    except Exception:
        return None


def collect_string_candidates():
    candidates = {}
    try:
        strings = list(idautils.Strings())
    except Exception:
        add("STRING_ENUMERATION_ERROR")
        add(traceback.format_exc())
        return candidates, 0, 0

    hits = 0
    xref_sites = 0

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

        for ref in refs:
            start = function_start(ref.frm)
            if start is None:
                continue
            xref_sites += 1
            entry = candidates.setdefault(start, {
                "score": 0,
                "strings": set(),
                "sites": set(),
                "fields": set(),
                "field_count": 0,
            })
            entry["score"] += 4
            entry["strings"].add(value)
            entry["sites"].add(ref.frm)

    return candidates, hits, xref_sites


def collect_offset_candidates():
    candidates = {}
    scanned_functions = 0
    scanned_instructions = 0

    try:
        function_list = list(idautils.Functions())
    except Exception:
        add("FUNCTION_ENUMERATION_ERROR")
        add(traceback.format_exc())
        return candidates, 0, 0

    for start in function_list:
        scanned_functions += 1
        try:
            func = ida_funcs.get_func(start)
            if func is None:
                continue
            refs = []
            distinct = set()

            for ea in idautils.FuncItems(func.start_ea):
                scanned_instructions += 1
                text = idc.generate_disasm_line(ea, 0) or ""
                offsets = field_refs_in_line(text)
                if not offsets:
                    continue
                refs.append((ea, text, offsets))
                distinct.update(offsets)

            if not refs:
                continue

            score = len(distinct) * 10 + len(refs)
            if 0x106F00000 <= func.start_ea <= 0x107500000:
                score += 12

            candidates[func.start_ea] = {
                "score": score,
                "strings": set(),
                "sites": set(ea for ea, text, offsets in refs),
                "fields": distinct,
                "field_count": len(refs),
                "refs": refs,
            }
        except Exception:
            continue

    return candidates, scanned_functions, scanned_instructions


def merge_candidates(offset_candidates, string_candidates):
    merged = {}
    for source in (offset_candidates, string_candidates):
        for start, info in source.items():
            current = merged.setdefault(start, {
                "score": 0,
                "strings": set(),
                "sites": set(),
                "fields": set(),
                "field_count": 0,
                "refs": [],
            })
            current["score"] += info.get("score", 0)
            current["strings"].update(info.get("strings", set()))
            current["sites"].update(info.get("sites", set()))
            current["fields"].update(info.get("fields", set()))
            current["field_count"] += info.get("field_count", 0)
            current["refs"].extend(info.get("refs", []))
    return merged


def dump_function(start, label, evidence, max_instruction_count=MAX_INSTRUCTIONS_PER_FUNCTION):
    func = ida_funcs.get_func(start)
    add("")
    add("=" * 108)

    if func is None:
        add("FUNCTION 0x%X | NOT_DEFINED | %s" % (start, label))
        return

    start = func.start_ea
    end = func.end_ea
    name = idc.get_func_name(start) or "sub_%X" % start

    add("FUNCTION 0x%X-0x%X | %s" % (start, end, clean(name)))
    add("LABEL=" + clean(label, 1000))
    add("SEGMENT=" + segment_name(start))
    add("EVIDENCE=" + clean(evidence, 6000))

    callers = set()
    try:
        for call_ea in idautils.CodeRefsTo(start, False):
            call_owner = owner(call_ea)
            if call_owner:
                callers.add((call_owner[0], call_owner[2], call_ea))
    except Exception:
        pass

    add("CALLERS=%d" % len(callers))
    for caller_start, caller_name, call_ea in sorted(callers)[:MAX_CALLERS]:
        add("  CALLER 0x%X | at 0x%X | %s | %s" % (
            caller_start, call_ea, clean(caller_name), disasm(call_ea)
        ))

    callees = {}
    instruction_count = 0
    add("DISASSEMBLY")
    try:
        for ea in idautils.FuncItems(start):
            text = idc.generate_disasm_line(ea, 0) or ""
            offsets = field_refs_in_line(text)
            is_call = idc.print_insn_mnem(ea).upper() in ("BL", "BLR", "B")
            if offsets or is_call:
                labels = []
                for off in offsets:
                    labels.append("%s(+0x%X)" % (FIELD_OFFSETS[off], off))
                add("  0x%X  %s%s" % (
                    ea,
                    clean(text, 500),
                    ("  ; " + ", ".join(labels)) if labels else ""
                ))
                instruction_count += 1

                if is_call:
                    try:
                        for target in idautils.CodeRefsFrom(ea, False):
                            target_owner = owner(target)
                            if target_owner:
                                callees[(target_owner[0], target_owner[2])] = ea
                    except Exception:
                        pass

                if instruction_count >= max_instruction_count:
                    add("  SELECTED_INSTRUCTIONS_TRUNCATED at %d" % max_instruction_count)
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
    add("SILVER PALACE SPMapView CONFIGURATION APPLICATION TRACE")
    add("=======================================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 500))
    imagebase = ida_nalt.get_imagebase()
    add("ImageBase=0x%X" % imagebase)
    add("Read-only IDA database analysis. No renames, patches, process attachment, live memory reads, or game writes.")
    add("Goal: find where config PixelSizeRate / TileSize / grid dimensions become native map-world dimensions and tile placement.")
    add("USPMapStatus offsets: " + ", ".join(
        "0x%X=%s" % (off, name) for off, name in sorted(FIELD_OFFSETS.items())
    ))
    add("")

    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORT: expected ImageBase 0x%X, found 0x%X" % (
            EXPECTED_IMAGEBASE, imagebase
        ))
        return

    add("SCANNING FUNCTIONS FOR USPMapStatus FIELD OFFSETS")
    add("------------------------------------------------")
    offset_candidates, scanned_functions, scanned_instructions = collect_offset_candidates()
    add("Functions scanned=%d | instructions scanned=%d | functions with candidate field refs=%d" % (
        scanned_functions, scanned_instructions, len(offset_candidates)
    ))

    add("")
    add("SCANNING STRINGS AND THEIR XREF OWNERS")
    add("--------------------------------------")
    string_candidates, string_hits, string_xrefs = collect_string_candidates()
    add("Related strings=%d | code xref sites=%d | functions reached=%d" % (
        string_hits, string_xrefs, len(string_candidates)
    ))

    merged = merge_candidates(offset_candidates, string_candidates)

    for ea, label in EXPLICIT_FUNCTIONS:
        start = function_start(ea)
        if start is None:
            start = ea
        entry = merged.setdefault(start, {
            "score": 0,
            "strings": set(),
            "sites": set(),
            "fields": set(),
            "field_count": 0,
            "refs": [],
        })
        entry["score"] += 1000
        entry.setdefault("explicit", []).append(label)

    ranked = sorted(
        merged.items(),
        key=lambda pair: (
            -pair[1]["score"],
            -len(pair[1]["fields"]),
            -pair[1]["field_count"],
            pair[0]
        )
    )

    add("")
    add("RANKED FUNCTION CANDIDATES")
    add("--------------------------")
    add("Unique candidates=%d" % len(ranked))

    for start, info in ranked[:MAX_OFFSET_CANDIDATES + MAX_STRING_CANDIDATES]:
        func = ida_funcs.get_func(start)
        name = idc.get_func_name(func.start_ea) if func else "NOT_DEFINED"
        fields = ",".join(
            "%s@0x%X" % (FIELD_OFFSETS[x], x) for x in sorted(info["fields"])
        )
        add("CANDIDATE 0x%X | %s | score=%d | field_refs=%d | fields=%s | strings=%d | explicit=%s" % (
            start,
            clean(name or "sub_%X" % start, 300),
            info["score"],
            info["field_count"],
            fields or "<none>",
            len(info["strings"]),
            " || ".join(info.get("explicit", [])) or "<no>"
        ))

    chosen = []
    seen = set()

    for ea, label in EXPLICIT_FUNCTIONS:
        start = function_start(ea) or ea
        if start not in seen:
            chosen.append((start, "explicit: " + label, merged.get(start, {})))
            seen.add(start)

    offset_ranked = sorted(
        offset_candidates.items(),
        key=lambda pair: (
            -pair[1]["score"],
            -len(pair[1]["fields"]),
            pair[0]
        )
    )

    for start, info in offset_ranked[:MAX_OFFSET_CANDIDATES]:
        if start in seen:
            continue
        chosen.append((start, "ranked USPMapStatus field-offset references", info))
        seen.add(start)

    string_ranked = sorted(
        string_candidates.items(),
        key=lambda pair: (-pair[1]["score"], pair[0])
    )

    for start, info in string_ranked[:MAX_STRING_CANDIDATES]:
        if start in seen:
            continue
        chosen.append((start, "related map string xref owner", info))
        seen.add(start)

    add("")
    add("FUNCTION DISASSEMBLY AND HEX-RAYS")
    add("---------------------------------")
    add("Functions selected=%d" % len(chosen))

    for start, label, info in chosen:
        field_names = ", ".join(
            "%s@0x%X" % (FIELD_OFFSETS[x], x)
            for x in sorted(info.get("fields", set()))
        )
        strings = " || ".join(sorted(info.get("strings", set())))
        sites = ", ".join("0x%X" % x for x in sorted(info.get("sites", set()))[:80])
        evidence = (
            "fields=" + (field_names or "<none>") +
            " | string_xrefs=" + (strings or "<none>") +
            " | ref_sites=" + (sites or "<none>") +
            " | explicit=" + " || ".join(info.get("explicit", []))
        )
        dump_function(start, label, evidence)

    add("")
    add("FINAL SUMMARY")
    add("-------------")
    add("IDA image base: 0x%X" % imagebase)
    add("Functions scanned: %d" % scanned_functions)
    add("Instructions scanned: %d" % scanned_instructions)
    add("Functions with USPMapStatus offset-looking operands: %d" % len(offset_candidates))
    add("Related strings: %d" % string_hits)
    add("String xref sites: %d" % string_xrefs)
    add("Functions dumped: %d" % len(chosen))
    add("Report path: " + OUTPUT)
    add("END OF TRACE")


lines = []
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
    subprocess.run(["/usr/bin/pbcopy"], input=report, text=True, check=True)
    clipboard = "YES"
except Exception as exc:
    clipboard = "NO: " + clean(exc)

print("Saved: " + OUTPUT + " | " + saved)
print("Clipboard: " + clipboard)
print("Report chars: %d" % len(report))
