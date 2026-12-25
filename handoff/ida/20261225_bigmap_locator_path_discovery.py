# IDA Pro 9.4 / IDAPython 3
# Focused read-only discovery of BigMap-related code and LuaEnvLocator dispatch callers.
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

STRING_TERMS = (
    "bigmap",
    "big map",
    "s_csm_m_map",
    "isneedrefreshtag",
    "showinbigmap",
    "collectionobject",
    "collection_object",
    "maptag",
    "map_tag",
    "regional_box",
    "regionalbox",
    "mailbox",
    "lockpicking",
    "lockedchest",
    "chest",
)

FUNCTION_NAME_TERMS = (
    "bigmap",
    "big_map",
    "maptag",
    "map_tag",
    "collection",
    "chest",
    "mailbox",
    "worldmap",
)

LOCATOR_VTABLES = (
    (0x10BDCA2C8, "LuaEnvLocator"),
    (0x10BDCA600, "LuaEnvLocator_ByGameInstance"),
)

LOCATOR_METHODS = (
    (0x104D03340, "sub_104D03340", "Base locator slot 88: default owner getter/factory"),
    (0x104D0366C, "sub_104D0366C", "GameInstance locator slot 88: context-aware owner getter/factory"),
    (0x104D03A14, "sub_104D03A14", "GameInstance locator fallback/default owner getter"),
    (0x104D03CA8, "sub_104D03CA8", "GameInstance locator cache maintenance method"),
    (0x104D8A5C8, "sub_104D8A5C8", "Engine/UnLua locator selection path"),
)

MAX_MATCHED_STRINGS = 220
MAX_XREFS_PER_STRING = 18
MAX_RELATED_FUNCTIONS = 24
MAX_DECOMP_CHARS = 6500
MAX_CALL_CONTEXTS = 120
MAX_CONTEXT_BEFORE = 7
MAX_CONTEXT_AFTER = 9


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


def instruction_context(site, start, end, before=MAX_CONTEXT_BEFORE, after=MAX_CONTEXT_AFTER):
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

    result = []
    for ea in prev + [site] + nxt:
        result.append("%s %s  %s" % (
            "=>" if ea == site else "  ",
            fmt_ea(ea),
            clean_disasm(ea),
        ))
    return result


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


def collect_string_matches():
    matches = []
    for item in idautils.Strings():
        try:
            value = str(item)
            folded = value.casefold()
            terms = [term for term in STRING_TERMS if term in folded]
            if terms:
                matches.append({
                    "ea": int(item.ea),
                    "length": int(item.length),
                    "value": value,
                    "terms": terms,
                })
        except Exception:
            continue
    matches.sort(key=lambda x: (x["ea"], x["value"]))
    return matches


def xrefs_to(ea):
    refs = []
    try:
        iterator = idautils.XrefsTo(ea, 0)
    except Exception:
        iterator = []
    for xr in iterator:
        frm = int(xr.frm)
        f = get_func(frm)
        refs.append({
            "from": frm,
            "type": int(xr.type),
            "iscode": bool(xr.iscode),
            "func": func_info(frm),
            "func_start": int(f.start_ea) if f else frm,
            "context": instruction_context(frm, f.start_ea, f.end_ea, 5, 6) if f else [
                "=> %s  %s" % (fmt_ea(frm), clean_disasm(frm))
            ],
        })
    refs.sort(key=lambda x: (x["func_start"], x["from"]))
    return refs


def scan_locator_dispatches():
    matches = []
    seen = set()
    for function_ea in idautils.Functions():
        f = get_func(function_ea)
        if f is None:
            continue
        ea = f.start_ea
        while ea != idaapi.BADADDR and ea < f.end_ea:
            text = clean_disasm(ea)
            upper = text.upper().replace(" ", "")
            if "#0X2C0" in upper or "#704" in upper:
                look = []
                cursor = ea
                saw_blr = False
                for _ in range(5):
                    if cursor == idaapi.BADADDR or cursor >= f.end_ea:
                        break
                    line = clean_disasm(cursor)
                    look.append((cursor, line))
                    if "BLR" in line.upper():
                        saw_blr = True
                    nxt = ida_bytes.next_head(cursor, f.end_ea)
                    if nxt == idaapi.BADADDR or nxt <= cursor:
                        break
                    cursor = nxt
                if saw_blr and (f.start_ea, ea) not in seen:
                    seen.add((f.start_ea, ea))
                    matches.append({
                        "site": ea,
                        "function": func_info(f.start_ea),
                        "context": instruction_context(ea, f.start_ea, f.end_ea, 9, 12),
                        "lookahead": look,
                    })
            nxt = ida_bytes.next_head(ea, f.end_ea)
            if nxt == idaapi.BADADDR or nxt <= ea:
                break
            ea = nxt
    matches.sort(key=lambda x: (x["function"]["start"], x["site"]))
    return matches


def append_string_section(lines, matches):
    lines.extend(["", "## BIGMAP-RELATED STRING MATCHES", ""])
    lines.append("MATCH_COUNT=%d" % len(matches))
    related = {}
    for item in matches[:MAX_MATCHED_STRINGS]:
        refs = xrefs_to(item["ea"])
        lines.extend([
            "",
            "STRING EA=%s LENGTH=%d TERMS=%s" % (
                fmt_ea(item["ea"]), item["length"], ",".join(item["terms"])
            ),
            "VALUE=" + item["value"].replace("\n", "\\n").replace("\r", "\\r"),
            "XREF_COUNT=%d UNIQUE_CALLER_FUNCTIONS=%d" % (
                len(refs), len(set(x["func_start"] for x in refs))
            ),
        ])
        for xr in refs[:MAX_XREFS_PER_STRING]:
            f = xr["func"]
            lines.append(
                "XREF from=%s type=%d iscode=%d caller=%s name=%s" % (
                    fmt_ea(xr["from"]), xr["type"], int(xr["iscode"]),
                    f["start"], f["name"],
                )
            )
            for context_line in xr["context"]:
                lines.append("  " + context_line)
            if f["start_ea"] is not None:
                key = f["start_ea"]
                related[key] = related.get(key, 0) + 1
        if len(refs) > MAX_XREFS_PER_STRING:
            lines.append("XREFS_OMITTED=%d" % (len(refs) - MAX_XREFS_PER_STRING))
    if len(matches) > MAX_MATCHED_STRINGS:
        lines.append("STRING_MATCHES_OMITTED=%d" % (len(matches) - MAX_MATCHED_STRINGS))
    ranked = sorted(related.items(), key=lambda x: (-x[1], x[0]))
    return ranked


def append_related_function_section(lines, ranked):
    lines.extend(["", "## FUNCTIONS REFERENCING MATCHED STRINGS", ""])
    lines.append("RELATED_FUNCTION_COUNT=%d" % len(ranked))
    selected = ranked[:MAX_RELATED_FUNCTIONS]
    for ea, count in selected:
        info = func_info(ea)
        lines.extend([
            "",
            "### FUNCTION %s (%s)" % (info["name"], info["start"]),
            "STRING_XREF_COUNT=%d SIZE=0x%X" % (count, info["size"]),
            "DECOMPILATION",
            decompile(ea),
        ])
    if len(ranked) > len(selected):
        lines.append("RELATED_FUNCTIONS_OMITTED=%d" % (len(ranked) - len(selected)))


def append_locator_vtable_section(lines):
    lines.extend(["", "## LOCATOR VTABLE METHOD REFERENCES", ""])
    for base, label in LOCATOR_VTABLES:
        lines.append("VTABLE %s EA=%s" % (label, fmt_ea(base)))
        for index in (88, 89, 90):
            slot = base + index * 8
            if not ida_bytes.is_loaded(slot):
                lines.append("SLOT index=%d UNLOADED" % index)
                continue
            target = int(ida_bytes.get_qword(slot))
            lines.append(
                "SLOT index=%d offset=0x%X target=%s name=%s" % (
                    index, index * 8, fmt_ea(target),
                    ida_name.get_name(target) or idc.get_name(target) or "NO_NAME",
                )
            )
            refs = xrefs_to(target)
            lines.append(
                "  TARGET_XREFS=%d UNIQUE_CALLERS=%d" % (
                    len(refs), len(set(x["func_start"] for x in refs))
                )
            )
    for ea, name, purpose in LOCATOR_METHODS:
        info = func_info(ea)
        lines.extend([
            "",
            "### LOCATOR METHOD %s (%s)" % (name, fmt_ea(ea)),
            "PURPOSE=" + purpose,
            "FUNCTION start=%s end=%s size=0x%X" % (
                info["start"], info["end"], info["size"]
            ),
            "DECOMPILATION",
            decompile(ea) if info["start_ea"] is not None else "FUNCTION_NOT_FOUND",
        ])


def append_dispatch_section(lines, matches):
    lines.extend(["", "## VIRTUAL CALLS THROUGH OFFSET +0x2C0", ""])
    lines.append("DISPATCH_MATCH_COUNT=%d" % len(matches))
    for item in matches[:MAX_CALL_CONTEXTS]:
        info = item["function"]
        lines.extend([
            "",
            "DISPATCH site=%s function=%s name=%s size=0x%X" % (
                fmt_ea(item["site"]), info["start"], info["name"], info["size"]
            ),
        ])
        lines.extend(item["context"])
    if len(matches) > MAX_CALL_CONTEXTS:
        lines.append("DISPATCH_CONTEXTS_OMITTED=%d" % (len(matches) - MAX_CALL_CONTEXTS))


def append_name_section(lines):
    lines.extend(["", "## FUNCTION NAMES MATCHING MAP TERMS", ""])
    matches = []
    for ea in idautils.Functions():
        name = ida_name.get_name(ea) or idc.get_func_name(ea) or ""
        folded = name.casefold()
        terms = [term for term in FUNCTION_NAME_TERMS if term in folded]
        if terms:
            info = func_info(ea)
            matches.append((ea, name, info["size"], terms))
    lines.append("MATCH_COUNT=%d" % len(matches))
    for ea, name, size, terms in matches[:160]:
        lines.append(
            "FUNCTION ea=%s name=%s size=0x%X terms=%s" % (
                fmt_ea(ea), name, size, ",".join(terms)
            )
        )


def main():
    os.makedirs(REPORT_DIR, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = os.path.join(
        REPORT_DIR,
        "IDA_BigMapLocatorPathDiscovery_%s.txt" % stamp,
    )

    lines = [
        "SILVER PALACE BIGMAP / LOCATOR PATH DISCOVERY",
        "MODE=READ_ONLY_STATIC_IDA_DATABASE",
        "TIMESTAMP=" + datetime.datetime.now().astimezone().isoformat(),
        "PURPOSE=Find BigMap-related native/Lua references and all code sites dispatching through LuaEnvLocator virtual slot +0x2C0.",
        "",
        "INPUT_PATH=" + str(ida_nalt.get_input_file_path()),
        "IDA_VERSION=" + str(idaapi.get_kernel_version()),
        "IDA_IMAGEBASE=" + fmt_ea(ida_nalt.get_imagebase()),
        "BASE_LOCATOR_VTABLE=0x10BDCA2C8",
        "GAMEINSTANCE_LOCATOR_VTABLE=0x10BDCA600",
        "LOCATOR_SLOT_OFFSET=0x2C0",
        "IDB_MODIFIED=NO",
        "PROCESS_ATTACHED=NO",
        "LIVE_MEMORY_READ=NO",
        "LUA_API_CALLED=NO",
        "",
    ]

    string_matches = collect_string_matches()
    ranked_functions = append_string_section(lines, string_matches)
    append_related_function_section(lines, ranked_functions)
    append_locator_vtable_section(lines)
    dispatches = scan_locator_dispatches()
    append_dispatch_section(lines, dispatches)
    append_name_section(lines)

    lines.extend([
        "",
        "## SUMMARY",
        "BIGMAP_STRING_MATCHES=%d" % len(string_matches),
        "RELATED_STRING_CALLER_FUNCTIONS=%d" % len(ranked_functions),
        "LOCATOR_SLOT_0x2C0_DISPATCHES=%d" % len(dispatches),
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
    print("=== BIGMAP / LOCATOR PATH DISCOVERY ===")
    print("REPORT_TXT=%s" % report_path)
    print("BIGMAP_STRING_MATCHES=%d" % len(string_matches))
    print("RELATED_STRING_CALLER_FUNCTIONS=%d" % len(ranked_functions))
    print("LOCATOR_SLOT_0x2C0_DISPATCHES=%d" % len(dispatches))
    print("IDB_MODIFIED=NO")
    print("PROCESS_ATTACHED=NO")
    print("LIVE_MEMORY_READ=NO")
    print("LUA_API_CALLED=NO")
    print("RUN_STATUS=PASS")
    print("=== DISCOVERY COMPLETE ===")
    ida_kernwin.msg("BigMap/locator path discovery saved: %s\n" % report_path)


try:
    main()
except Exception:
    print("BIGMAP_LOCATOR_PATH_DISCOVERY_FAILED")
    traceback.print_exc()
    raise
