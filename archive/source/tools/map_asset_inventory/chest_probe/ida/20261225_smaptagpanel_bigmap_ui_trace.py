# IDA Pro 9.4 / IDAPython 3
# Focused read-only trace of native SMapTagPanel/UMapTagPanel and map UI class names.
# Report output is compatible with ~/SilverPalaceMapInventory/ida_scripts/send_ida_report.sh.
# No debugger, live process reads, Lua API calls, IDB writes, renames, or patches.

import datetime
import os
import traceback

import idaapi
import ida_bytes
import ida_funcs
import ida_hexrays
import ida_kernwin
import ida_lines
import ida_name
import ida_nalt
import idautils
import idc

REPORT_DIR = os.path.expanduser("~/SilverPalaceMapInventory/ida_map_recon")

TARGET_FUNCTIONS = (
    (0x106B7E3F4, "sub_106B7E3F4", "SMapTagPanel native UI component initialization"),
    (0x106BAD950, "sub_106BAD950", "UMapTagPanel class registration and callback binding"),
    (0x106BADAA0, "sub_106BADAA0", "UMapTagPanel AddTagChildWidget binding helper"),
    (0x106BADBDC, "sub_106BADBDC", "UMapTagPanel RemoveTagChildWidget binding helper"),
    (0x106B7D030, "sub_106B7D030", "SMapTagPanel AddTagChildWidget callback"),
    (0x106B7D6B0, "sub_106B7D6B0", "SMapTagPanel RemoveTagChildWidget callback"),
    (0x106B7E8E8, "sub_106B7E8E8", "SMapTagPanel initialization helper"),
    (0x106B815E0, "sub_106B815E0", "SMapTagPanel initialization helper"),
)

EXACT_STRINGS = (
    "SMapTagPanel",
    "UMapTagPanel",
    "MapTagPanelSlot",
    "BigMapPanel",
    "ESPSystemSubFunctionType::BigMapPanel",
)

MAP_CLASS_TERMS = (
    "bigmap",
    "worldmap",
    "maptagpanel",
    "smap",
    "umap",
    "spmap",
    "mapwidget",
    "mappanel",
    "mapview",
    "maplayer",
    "mapicon",
    "maptag",
    "mapmark",
    "mapregion",
    "mapui",
)

MAX_CLASS_STRINGS = 450
MAX_STRING_XREFS = 24
MAX_FUNCTION_XREFS = 80
MAX_CALLS_PER_FUNCTION = 100
MAX_DECOMP_CHARS = 18000
MAX_EXACT_DISPATCHES = 160


def fmt_ea(ea):
    if ea is None or ea == idaapi.BADADDR:
        return "NONE"
    return "0x%X" % int(ea)


def clean_disasm(ea):
    try:
        return ida_lines.tag_remove(idc.generate_disasm_line(ea, 0) or "")
    except Exception:
        return ""


def get_func(ea):
    try:
        return ida_funcs.get_func(ea)
    except Exception:
        return None


def func_info(ea):
    f = get_func(ea)
    if f is None:
        return {
            "start": "NONE",
            "end": "NONE",
            "size": 0,
            "start_ea": None,
            "name": ida_name.get_name(ea) or idc.get_name(ea) or "NO_FUNCTION",
        }
    return {
        "start": fmt_ea(f.start_ea),
        "end": fmt_ea(f.end_ea),
        "size": int(f.end_ea - f.start_ea),
        "start_ea": int(f.start_ea),
        "name": ida_name.get_name(f.start_ea) or idc.get_func_name(f.start_ea),
    }


def instruction_context(site, start, end, before=7, after=9):
    prev = []
    cursor = site
    for _ in range(before):
        ea = ida_bytes.prev_head(cursor, start)
        if ea == idaapi.BADADDR or ea >= cursor or ea < start:
            break
        prev.append(ea)
        cursor = ea
    prev.reverse()
    nxt = []
    cursor = site
    for _ in range(after):
        ea = ida_bytes.next_head(cursor, end)
        if ea == idaapi.BADADDR or ea <= cursor or ea >= end:
            break
        nxt.append(ea)
        cursor = ea
    return [
        "%s %s  %s" % ("=>" if ea == site else "  ", fmt_ea(ea), clean_disasm(ea))
        for ea in prev + [site] + nxt
    ]


def decompile(ea):
    try:
        cfunc = ida_hexrays.decompile(ea)
        if cfunc is None:
            return "DECOMPILATION_UNAVAILABLE"
        result = str(cfunc)
        if len(result) > MAX_DECOMP_CHARS:
            return result[:MAX_DECOMP_CHARS] + "\n... DECOMPILATION_TRUNCATED ..."
        return result
    except Exception as exc:
        return "DECOMPILATION_ERROR: %s" % exc


def xrefs_to(ea):
    result = []
    try:
        refs = idautils.XrefsTo(ea, 0)
    except Exception:
        refs = []
    for xr in refs:
        frm = int(xr.frm)
        f = get_func(frm)
        result.append({
            "from": frm,
            "type": int(xr.type),
            "iscode": bool(xr.iscode),
            "func": func_info(frm),
            "func_start": int(f.start_ea) if f else frm,
            "context": instruction_context(frm, f.start_ea, f.end_ea, 5, 6) if f else [
                "=> %s  %s" % (fmt_ea(frm), clean_disasm(frm))
            ],
        })
    result.sort(key=lambda x: (x["func_start"], x["from"]))
    return result


def append_xrefs(lines, ea, limit=MAX_FUNCTION_XREFS):
    refs = xrefs_to(ea)
    lines.append("XREF_COUNT=%d UNIQUE_CALLERS=%d" % (
        len(refs), len(set(x["func_start"] for x in refs))
    ))
    for xr in refs[:limit]:
        f = xr["func"]
        lines.append(
            "XREF from=%s type=%d iscode=%d caller=%s name=%s" % (
                fmt_ea(xr["from"]), xr["type"], int(xr["iscode"]),
                f["start"], f["name"]
            )
        )
        lines.extend(xr["context"])
    if len(refs) > limit:
        lines.append("XREFS_OMITTED=%d" % (len(refs) - limit))


def append_function(lines, ea, name, purpose):
    info = func_info(ea)
    lines.extend([
        "",
        "## FUNCTION %s (%s)" % (name, fmt_ea(ea)),
        "PURPOSE=" + purpose,
        "FUNCTION start=%s end=%s size=0x%X name=%s" % (
            info["start"], info["end"], info["size"], info["name"]
        ),
    ])
    if info["start_ea"] is None:
        lines.append("FUNCTION_NOT_FOUND")
        return
    append_xrefs(lines, info["start_ea"])
    lines.extend(["", "DECOMPILATION", decompile(info["start_ea"])])

    f = get_func(info["start_ea"])
    if f is None:
        return
    calls = []
    ea2 = f.start_ea
    while ea2 != idaapi.BADADDR and ea2 < f.end_ea:
        mnem = (idc.print_insn_mnem(ea2) or "").upper()
        if mnem in ("BL", "B"):
            target = idc.get_operand_value(ea2, 0)
            target_info = func_info(target)
            calls.append((ea2, target, target_info["name"], target_info["start"]))
        nxt = ida_bytes.next_head(ea2, f.end_ea)
        if nxt == idaapi.BADADDR or nxt <= ea2:
            break
        ea2 = nxt
    lines.append("")
    lines.append("DIRECT_CALLS=%d" % len(calls))
    for site, target, target_name, target_start in calls[:MAX_CALLS_PER_FUNCTION]:
        lines.append(
            "CALL site=%s target=%s name=%s function=%s" % (
                fmt_ea(site), fmt_ea(target), target_name, target_start
            )
        )
        if target_start != "NONE" and target_name.lower().startswith(("sub_106b", "sub_106a", "sub_106c")):
            lines.extend(instruction_context(site, f.start_ea, f.end_ea, 3, 3))
    if len(calls) > MAX_CALLS_PER_FUNCTION:
        lines.append("CALLS_OMITTED=%d" % (len(calls) - MAX_CALLS_PER_FUNCTION))


def collect_map_strings():
    exact = []
    classes = []
    exact_fold = tuple(x.casefold() for x in EXACT_STRINGS)
    for item in idautils.Strings():
        try:
            value = str(item)
            folded = value.casefold()
            if any(term in folded for term in exact_fold):
                exact.append((int(item.ea), int(item.length), value))
            if any(term in folded for term in MAP_CLASS_TERMS):
                classes.append((int(item.ea), int(item.length), value))
        except Exception:
            continue
    exact.sort(key=lambda x: x[0])
    classes.sort(key=lambda x: x[0])
    return exact, classes


def append_string(lines, ea, length, value, exact=False):
    refs = xrefs_to(ea)
    lines.extend([
        "",
        ("EXACT_STRING" if exact else "MAP_CLASS_STRING") +
        " ea=%s length=%d value=%s" % (
            fmt_ea(ea), length, value.replace("\n", "\\n").replace("\r", "\\r")
        ),
        "XREF_COUNT=%d UNIQUE_CALLERS=%d" % (
            len(refs), len(set(x["func_start"] for x in refs))
        ),
    ])
    for xr in refs[:MAX_STRING_XREFS]:
        f = xr["func"]
        lines.append(
            "XREF from=%s caller=%s name=%s type=%d iscode=%d" % (
                fmt_ea(xr["from"]), f["start"], f["name"],
                xr["type"], int(xr["iscode"])
            )
        )
        lines.extend(xr["context"])
    if len(refs) > MAX_STRING_XREFS:
        lines.append("XREFS_OMITTED=%d" % (len(refs) - MAX_STRING_XREFS))


def scan_exact_locator_dispatches():
    matches = []
    for function_ea in idautils.Functions():
        f = get_func(function_ea)
        if f is None:
            continue
        heads = []
        ea = f.start_ea
        while ea != idaapi.BADADDR and ea < f.end_ea:
            heads.append(ea)
            nxt = ida_bytes.next_head(ea, f.end_ea)
            if nxt == idaapi.BADADDR or nxt <= ea:
                break
            ea = nxt

        for idx, site in enumerate(heads):
            line = clean_disasm(site).upper().replace(" ", "")
            if not line.startswith("LDR") or "#0X2C0" not in line:
                continue
            operands = line.split(",", 1)
            if len(operands) != 2:
                continue
            dest = operands[0].replace("LDR", "").replace("W", "").replace("X", "")
            # Require the immediately following BLR to use the loaded destination register.
            for j in range(idx + 1, min(idx + 7, len(heads))):
                next_line = clean_disasm(heads[j]).upper().replace(" ", "")
                if next_line.startswith("BLR"):
                    reg = next_line[3:]
                    if reg and reg == ("X" + dest if dest.isdigit() else dest):
                        matches.append({
                            "site": site,
                            "blr": heads[j],
                            "function": func_info(f.start_ea),
                            "context": instruction_context(site, f.start_ea, f.end_ea, 8, 10),
                        })
                    break
                if next_line.startswith(("RET", "B ", "BR")):
                    break
    matches.sort(key=lambda x: (x["function"]["start"], x["site"]))
    return matches


def main():
    os.makedirs(REPORT_DIR, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = os.path.join(
        REPORT_DIR,
        "IDA_SMapTagPanelAndBigMapUITrace_%s.txt" % stamp,
    )

    lines = [
        "SILVER PALACE SMAPTAGPANEL / BIGMAP UI TRACE",
        "MODE=READ_ONLY_STATIC_IDA_DATABASE",
        "TIMESTAMP=" + datetime.datetime.now().astimezone().isoformat(),
        "PURPOSE=Trace SMapTagPanel and UMapTagPanel initialization, callbacks, references, related map UI class strings, and exact locator slot +0x2C0 dispatches.",
        "",
        "INPUT_PATH=" + str(ida_nalt.get_input_file_path()),
        "IDA_VERSION=" + str(idaapi.get_kernel_version()),
        "IDA_IMAGEBASE=" + fmt_ea(ida_nalt.get_imagebase()),
        "TARGET_SMapTagPanel_CONSTRUCTOR=0x106B7E3F4",
        "TARGET_UMapTagPanel_REGISTRATION=0x106BAD950",
        "IDB_MODIFIED=NO",
        "PROCESS_ATTACHED=NO",
        "LIVE_MEMORY_READ=NO",
        "LUA_API_CALLED=NO",
        "",
    ]

    exact_strings, map_strings = collect_map_strings()
    lines.extend(["## EXACT MAP UI STRING REFERENCES", ""])
    lines.append("EXACT_STRING_COUNT=%d" % len(exact_strings))
    for ea, length, value in exact_strings:
        append_string(lines, ea, length, value, True)

    lines.extend(["", "## MAP CLASS / WIDGET STRING CANDIDATES", ""])
    lines.append("MAP_CLASS_STRING_COUNT=%d" % len(map_strings))
    for ea, length, value in map_strings[:MAX_CLASS_STRINGS]:
        append_string(lines, ea, length, value, False)
    if len(map_strings) > MAX_CLASS_STRINGS:
        lines.append("MAP_CLASS_STRINGS_OMITTED=%d" % (len(map_strings) - MAX_CLASS_STRINGS))

    for ea, name, purpose in TARGET_FUNCTIONS:
        append_function(lines, ea, name, purpose)

    dispatches = scan_exact_locator_dispatches()
    lines.extend(["", "## EXACT LOCATOR SLOT +0x2C0 CALLS", ""])
    lines.append("EXACT_DISPATCH_COUNT=%d" % len(dispatches))
    for item in dispatches[:MAX_EXACT_DISPATCHES]:
        f = item["function"]
        lines.extend([
            "",
            "DISPATCH function=%s name=%s site=%s blr=%s size=0x%X" % (
                f["start"], f["name"], fmt_ea(item["site"]),
                fmt_ea(item["blr"]), f["size"]
            ),
        ])
        lines.extend(item["context"])
    if len(dispatches) > MAX_EXACT_DISPATCHES:
        lines.append("DISPATCHES_OMITTED=%d" % (len(dispatches) - MAX_EXACT_DISPATCHES))

    lines.extend([
        "",
        "## SUMMARY",
        "EXACT_MAP_UI_STRINGS=%d" % len(exact_strings),
        "MAP_CLASS_WIDGET_STRINGS=%d" % len(map_strings),
        "TARGET_FUNCTIONS=%d" % len(TARGET_FUNCTIONS),
        "EXACT_LOCATOR_SLOT_0x2C0_CALLS=%d" % len(dispatches),
        "IDB_MODIFIED=NO",
        "PROCESS_ATTACHED=NO",
        "LIVE_MEMORY_READ=NO",
        "LUA_API_CALLED=NO",
        "RUN_STATUS=PASS",
        "",
    ])

    with open(report_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))

    print("")
    print("=== SMAPTAGPANEL / BIGMAP UI TRACE ===")
    print("REPORT_TXT=%s" % report_path)
    print("EXACT_MAP_UI_STRINGS=%d" % len(exact_strings))
    print("MAP_CLASS_WIDGET_STRINGS=%d" % len(map_strings))
    print("TARGET_FUNCTIONS=%d" % len(TARGET_FUNCTIONS))
    print("EXACT_LOCATOR_SLOT_0x2C0_CALLS=%d" % len(dispatches))
    print("IDB_MODIFIED=NO")
    print("PROCESS_ATTACHED=NO")
    print("LIVE_MEMORY_READ=NO")
    print("LUA_API_CALLED=NO")
    print("RUN_STATUS=PASS")
    print("=== UI TRACE COMPLETE ===")
    ida_kernwin.msg("SMapTagPanel/BigMap UI trace saved: %s\n" % report_path)


try:
    main()
except Exception:
    print("SMAPTAGPANEL_BIGMAP_UI_TRACE_FAILED")
    traceback.print_exc()
    raise
