# IDA Pro 9.4 / IDAPython 3
# Static-only comparison of LuaEnvLocator and LuaEnvLocator_ByGameInstance vtables.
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

VTABLES = (
    (0x10BDCA2C8, "LuaEnvLocator base vtable"),
    (0x10BDCA600, "LuaEnvLocator_ByGameInstance vtable"),
)

FUNCTIONS = (
    (0x104D8A5C8, "sub_104D8A5C8", "Engine path that selects and constructs the configured locator class"),
    (0x104D16128, "sub_104D16128", "UnLua subsystem setup that stores the base LuaEnvLocator class"),
    (0x104CB02A8, "sub_104CB02A8", "LuaEnvLocator reflected construction callback"),
    (0x104CB02D4, "sub_104CB02D4", "LuaEnvLocator reflected destruction callback"),
    (0x104CB0594, "sub_104CB0594", "LuaEnvLocator_ByGameInstance reflected construction callback"),
    (0x104CB05DC, "sub_104CB05DC", "LuaEnvLocator_ByGameInstance reflected destruction callback"),
)

MAX_VTABLE_SLOTS = 112
MAX_XREFS = 18
MAX_DECOMP_CHARS = 8500
MAX_METHOD_DECOMPILATIONS = 10
VIRTUAL_OFFSETS = (0x20, 0x2C0)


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


def instruction_context(site, start, end, before=6, after=6):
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
            "caller": func_info(frm),
            "caller_start": int(f.start_ea) if f else frm,
            "context": instruction_context(frm, f.start_ea, f.end_ea) if f else [
                "=> %s  %s" % (fmt_ea(frm), clean_disasm(frm))
            ],
        })
    result.sort(key=lambda item: (item["caller_start"], item["from"]))
    return result


def append_xrefs(lines, ea, limit=MAX_XREFS):
    refs = xrefs_to(ea)
    lines.append("XREF_COUNT=%d" % len(refs))
    lines.append("UNIQUE_CALLER_FUNCTIONS=%d" % len(set(item["caller_start"] for item in refs)))
    for xr in refs[:limit]:
        c = xr["caller"]
        lines.extend([
            "",
            "XREF from=%s type=%d iscode=%d" % (
                fmt_ea(xr["from"]), xr["type"], int(xr["iscode"])
            ),
            "CALLER start=%s end=%s size=0x%X name=%s" % (
                c["start"], c["end"], c["size"], c["name"]
            ),
        ])
        lines.extend(xr["context"])
    if len(refs) > limit:
        lines.append("XREFS_OMITTED=%d" % (len(refs) - limit))


def append_function(lines, ea, label, purpose):
    info = func_info(ea)
    lines.extend([
        "",
        "## FUNCTION %s (%s)" % (label, fmt_ea(ea)),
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


def read_vtable(base, label):
    items = []
    invalid_streak = 0
    for index in range(MAX_VTABLE_SLOTS):
        slot_ea = base + index * 8
        if not ida_bytes.is_loaded(slot_ea):
            break
        target = int(ida_bytes.get_qword(slot_ea))
        f = get_func(target)
        name = ida_name.get_name(target) or idc.get_name(target) or "NO_NAME"
        if f is None:
            invalid_streak += 1
            items.append({
                "index": index,
                "slot_ea": slot_ea,
                "target": target,
                "func_start": None,
                "name": name,
                "size": 0,
            })
            if invalid_streak >= 3 and index > 88:
                break
        else:
            invalid_streak = 0
            items.append({
                "index": index,
                "slot_ea": slot_ea,
                "target": target,
                "func_start": int(f.start_ea),
                "name": ida_name.get_name(f.start_ea) or idc.get_func_name(f.start_ea),
                "size": int(f.end_ea - f.start_ea),
            })
    return items


def append_vtable(lines, base, label):
    lines.extend([
        "",
        "## VTABLE " + label,
        "VTABLE_EA=" + fmt_ea(base),
        "EXPECTED_VIRTUAL_OFFSET_0x20_SLOT=4",
        "EXPECTED_VIRTUAL_OFFSET_0x2C0_SLOT=88",
    ])
    append_xrefs(lines, base, 24)
    items = read_vtable(base, label)
    lines.append("SLOTS_READ=%d" % len(items))
    for item in items:
        lines.append(
            "SLOT index=%d offset=0x%X entry=%s target=%s function=%s size=0x%X" % (
                item["index"],
                item["index"] * 8,
                fmt_ea(item["slot_ea"]),
                fmt_ea(item["target"]),
                item["name"],
                item["size"],
            )
        )
        if item["func_start"] is not None:
            append_target = item["func_start"]
            refs = xrefs_to(append_target)
            lines.append(
                "  TARGET_XREFS=%d TARGET_CALLER_FUNCTIONS=%d" % (
                    len(refs), len(set(x["caller_start"] for x in refs))
                )
            )
    return items


def append_virtual_call_context(lines, function_ea):
    f = get_func(function_ea)
    lines.extend([
        "",
        "## VIRTUAL CALL / OFFSET CONTEXTS",
        "FUNCTION=" + fmt_ea(function_ea),
    ])
    if f is None:
        lines.append("FUNCTION_NOT_FOUND")
        return
    matches = []
    ea = f.start_ea
    while ea != idaapi.BADADDR and ea < f.end_ea:
        text = clean_disasm(ea)
        upper = text.upper()
        if "BLR" in upper or "#0X2C0" in upper or "#0X20" in upper:
            matches.append(ea)
        nxt = ida_bytes.next_head(ea, f.end_ea)
        if nxt == idaapi.BADADDR or nxt <= ea:
            break
        ea = nxt
    lines.append("MATCH_COUNT=%d" % len(matches))
    for site in matches[:35]:
        lines.append("")
        lines.extend(instruction_context(site, f.start_ea, f.end_ea, 8, 8))


def main():
    os.makedirs(REPORT_DIR, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = os.path.join(
        REPORT_DIR,
        "IDA_UnLuaLocatorVTableMethods_%s.txt" % stamp,
    )

    lines = [
        "SILVER PALACE UNLUA LOCATOR VTABLE / METHOD TRACE",
        "MODE=READ_ONLY_STATIC_IDA_DATABASE",
        "TIMESTAMP=" + datetime.datetime.now().astimezone().isoformat(),
        "PURPOSE=Compare LuaEnvLocator base and LuaEnvLocator_ByGameInstance virtual methods, especially vtable slots +0x20 and +0x2C0 used by the Engine locator setup path.",
        "",
        "INPUT_PATH=" + str(ida_nalt.get_input_file_path()),
        "IDA_VERSION=" + str(idaapi.get_kernel_version()),
        "IDA_IMAGEBASE=" + fmt_ea(ida_nalt.get_imagebase()),
        "BASE_LOCATOR_VTABLE=0x10BDCA2C8",
        "GAMEINSTANCE_LOCATOR_VTABLE=0x10BDCA600",
        "LOCATOR_CALLSITE_FUNCTION=0x104D8A5C8",
        "LOCATOR_VIRTUAL_METHOD_OFFSET=0x2C0",
        "IDB_MODIFIED=NO",
        "PROCESS_ATTACHED=NO",
        "LIVE_MEMORY_READ=NO",
        "LUA_API_CALLED=NO",
        "",
    ]

    vtables = {}
    all_targets = {}
    for base, label in VTABLES:
        items = append_vtable(lines, base, label)
        vtables[base] = items
        for item in items:
            if item["func_start"] is not None:
                all_targets[item["func_start"]] = item

    base_items = {x["index"]: x for x in vtables.get(0x10BDCA2C8, [])}
    gi_items = {x["index"]: x for x in vtables.get(0x10BDCA600, [])}

    lines.extend(["", "## VTABLE COMPARISON", ""])
    differing = []
    for index in sorted(set(base_items) | set(gi_items)):
        left = base_items.get(index)
        right = gi_items.get(index)
        left_target = left["target"] if left else None
        right_target = right["target"] if right else None
        if left_target != right_target:
            differing.append(index)
            lines.append(
                "DIFF slot=%d offset=0x%X base=%s (%s) gameinstance=%s (%s)" % (
                    index, index * 8,
                    fmt_ea(left_target) if left else "MISSING",
                    left["name"] if left else "MISSING",
                    fmt_ea(right_target) if right else "MISSING",
                    right["name"] if right else "MISSING",
                )
            )
    lines.append("DIFFERING_SLOT_COUNT=%d" % len(differing))
    lines.append("SLOT_4_OFFSET_0x20_BASE=%s GAMEINSTANCE=%s" % (
        fmt_ea(base_items[4]["target"]) if 4 in base_items else "MISSING",
        fmt_ea(gi_items[4]["target"]) if 4 in gi_items else "MISSING",
    ))
    lines.append("SLOT_88_OFFSET_0x2C0_BASE=%s GAMEINSTANCE=%s" % (
        fmt_ea(base_items[88]["target"]) if 88 in base_items else "MISSING",
        fmt_ea(gi_items[88]["target"]) if 88 in gi_items else "MISSING",
    ))

    method_targets = set()
    for index in (4, 88):
        for table in (base_items, gi_items):
            item = table.get(index)
            if item and item["func_start"] is not None:
                method_targets.add(item["func_start"])
    for index in differing:
        for table in (base_items, gi_items):
            item = table.get(index)
            if item and item["func_start"] is not None:
                method_targets.add(item["func_start"])
        if len(method_targets) >= MAX_METHOD_DECOMPILATIONS:
            break

    lines.extend(["", "## SELECTED VIRTUAL METHOD IMPLEMENTATIONS", ""])
    for target in sorted(method_targets)[:MAX_METHOD_DECOMPILATIONS]:
        info = func_info(target)
        lines.extend([
            "",
            "### METHOD %s (%s)" % (info["name"], fmt_ea(target)),
            "SIZE=0x%X" % info["size"],
        ])
        append_xrefs(lines, target, 14)
        lines.extend(["", "DECOMPILATION", decompile(target)])

    for ea, label, purpose in FUNCTIONS:
        append_function(lines, ea, label, purpose)

    append_virtual_call_context(lines, 0x104D8A5C8)

    lines.extend([
        "",
        "## SUMMARY",
        "VTABLE_TARGETS=%d" % len(VTABLES),
        "BASE_VTABLE_SLOTS_READ=%d" % len(vtables.get(0x10BDCA2C8, [])),
        "GAMEINSTANCE_VTABLE_SLOTS_READ=%d" % len(vtables.get(0x10BDCA600, [])),
        "DIFFERING_VTABLE_SLOTS=%d" % len(differing),
        "METHOD_IMPLEMENTATIONS_DECOMPILED=%d" % min(len(method_targets), MAX_METHOD_DECOMPILATIONS),
        "FUNCTION_TARGETS=%d" % len(FUNCTIONS),
        "FUNCTION_RENAMES=0",
        "COMMENTS_ADDED=0",
        "BYTES_PATCHED=0",
        "TYPE_INFO_CHANGED=NO",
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
    print("=== UNLUA LOCATOR VTABLE / METHOD TRACE ===")
    print("REPORT_TXT=%s" % report_path)
    print("VTABLE_TARGETS=%d" % len(VTABLES))
    print("BASE_VTABLE_SLOTS_READ=%d" % len(vtables.get(0x10BDCA2C8, [])))
    print("GAMEINSTANCE_VTABLE_SLOTS_READ=%d" % len(vtables.get(0x10BDCA600, [])))
    print("DIFFERING_VTABLE_SLOTS=%d" % len(differing))
    print("METHOD_IMPLEMENTATIONS_DECOMPILED=%d" % min(len(method_targets), MAX_METHOD_DECOMPILATIONS))
    print("IDB_MODIFIED=NO")
    print("PROCESS_ATTACHED=NO")
    print("LIVE_MEMORY_READ=NO")
    print("LUA_API_CALLED=NO")
    print("RUN_STATUS=PASS")
    print("=== TRACE COMPLETE ===")
    ida_kernwin.msg("UnLua locator vtable/method trace saved: %s\n" % report_path)


try:
    main()
except Exception:
    print("UNLUA_LOCATOR_VTABLE_TRACE_FAILED")
    traceback.print_exc()
    raise
