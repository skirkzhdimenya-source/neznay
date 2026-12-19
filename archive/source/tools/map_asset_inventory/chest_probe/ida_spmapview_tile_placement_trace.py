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

OUTPUT = "/tmp/SilverPalace_SPMapView_Tile_Placement_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
MAX_INSTRUCTIONS = 700
MAX_PSEUDOCODE_CHARS = 26000
MAX_CALLERS = 80
MAX_CALLEES = 100
MAX_STRING_XREFS = 100

TARGETS = [
    (0x106B82CB4, "caller / tile setup path for AddTile"),
    (0x10615BE24, "map-view caller of AddTile"),
    (0x106B8373C, "AddTile native handler"),
    (0x104618848, "tile image/widget construction helper"),
    (0x1041EDA14, "final tile placement / sizing helper"),
    (0x106BB96BC, "map-view tile event or queue helper"),
    (0x10153F9A0, "caller of large map-status handling function"),
    (0x10153FA34, "second caller of large map-status handling function"),
]

STRING_RE = re.compile(
    r"(AddTile|RemoveTile|SetTileSize|SetMapSize|SPMapView|USPMapView|"
    r"MapTile|MapView|TileSize|TileRowNum|TileColNum|"
    r"MapImageOriginSize|MapSizeInWorld|PixelSizeRate)",
    re.IGNORECASE
)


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
        return clean(idc.generate_disasm_line(ea, 0), 600)
    except Exception:
        return "DISASM_ERROR"


def dump_function(requested_ea, label):
    func = ida_funcs.get_func(requested_ea)
    add("")
    add("=" * 112)

    if func is None:
        add("FUNCTION 0x%X | NOT_DEFINED | %s" % (requested_ea, label))
        return set()

    start = func.start_ea
    end = func.end_ea
    name = idc.get_func_name(start) or "sub_%X" % start

    add("FUNCTION 0x%X-0x%X | %s" % (start, end, clean(name)))
    add("REQUESTED_EA=0x%X" % requested_ea)
    add("LABEL=" + clean(label, 1000))
    add("SEGMENT=" + segment_name(start))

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
    count = 0
    add("DISASSEMBLY")
    try:
        for ea in idautils.FuncItems(start):
            text = idc.generate_disasm_line(ea, 0) or ""
            mnem = idc.print_insn_mnem(ea).upper()
            is_call = mnem in ("BL", "BLR", "B") or mnem.startswith("BL")
            if is_call:
                count += 1
                add("  0x%X  %s" % (ea, clean(text, 600)))
                try:
                    for target in idautils.CodeRefsFrom(ea, False):
                        target_owner = owner(target)
                        if target_owner:
                            key = (target_owner[0], target_owner[2])
                            callees[key] = ea
                except Exception:
                    pass

            elif re.search(
                r"\[(?:X|W)\d+,\s*#(?:0x[0-9A-Fa-f]+|\d+)\]",
                text
            ):
                count += 1
                add("  0x%X  %s" % (ea, clean(text, 600)))

            if count >= MAX_INSTRUCTIONS:
                add("SELECTED_INSTRUCTIONS_TRUNCATED at %d" % MAX_INSTRUCTIONS)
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

    return set(ea for ea, name in callees)


def dump_string_xrefs():
    add("")
    add("=" * 112)
    add("MAP / TILE RELATED STRINGS AND XREFS")
    add("====================================")

    try:
        strings = list(idautils.Strings())
    except Exception:
        add("STRING_ENUMERATION_ERROR")
        add(traceback.format_exc())
        return

    hits = 0
    refs_total = 0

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

        add("")
        add("STRING 0x%X | xrefs=%d | %s" % (
            item.ea, len(refs), clean(value, 800)
        ))

        for ref in refs[:MAX_STRING_XREFS]:
            ref_owner = owner(ref.frm)
            refs_total += 1
            if ref_owner:
                add("  XREF 0x%X | FUNC=0x%X %s | %s" % (
                    ref.frm, ref_owner[0], clean(ref_owner[2]), disasm(ref.frm)
                ))
            else:
                add("  DATA_XREF 0x%X | %s" % (ref.frm, disasm(ref.frm)))

    add("")
    add("STRING SUMMARY: hits=%d xref_sites=%d" % (hits, refs_total))


def main():
    add("SILVER PALACE SPMapView TILE PLACEMENT TRACE")
    add("============================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 500))
    imagebase = ida_nalt.get_imagebase()
    add("ImageBase=0x%X" % imagebase)
    add("Read-only IDA database analysis. No renames, patches, process attachment, live memory reads, or game writes.")
    add("Goal: follow AddTile arguments through tile construction and final widget placement.")
    add("")

    if imagebase != EXPECTED_IMAGEBASE:
        add("ABORT: expected ImageBase 0x%X, found 0x%X" % (
            EXPECTED_IMAGEBASE, imagebase
        ))
        return

    seen = set()
    for ea, label in TARGETS:
        func = ida_funcs.get_func(ea)
        key = func.start_ea if func else ea
        if key in seen:
            continue
        seen.add(key)
        dump_function(ea, label)

    dump_string_xrefs()

    add("")
    add("FINAL SUMMARY")
    add("-------------")
    add("Explicit requested entries: %d" % len(TARGETS))
    add("Unique functions dumped: %d" % len(seen))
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
