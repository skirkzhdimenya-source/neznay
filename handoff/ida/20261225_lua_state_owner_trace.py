# IDA Pro 9.4 / IDAPython 3
# Static-only trace of the unique application-side lua_newstate caller.
# Output is written to ~/SilverPalaceMapInventory/ida_map_recon/IDA_*.txt
# No debugger, process attachment, live memory reads, renames, patches, or Lua calls.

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

TARGET_EA = 0x104CFE570
TARGET_NAME = "HYP_LuaStateOwner_104CFE570"
LUA_NEWSTATE_EA = 0x100D83B88
REPORT_DIR = os.path.expanduser("~/SilverPalaceMapInventory/ida_map_recon")


def fmt_ea(ea):
    if ea is None or ea == idaapi.BADADDR:
        return "NONE"
    return "0x%X" % ea


def disasm(ea):
    try:
        return ida_lines.tag_remove(idc.generate_disasm_line(ea, 0) or "")
    except Exception:
        return ""


def get_func(ea):
    return ida_funcs.get_func(ea)


def func_info(ea):
    f = get_func(ea)
    if f is None:
        return {
            "start": "NONE",
            "end": "NONE",
            "size": 0,
            "name": idc.get_func_name(ea) or "NO_FUNCTION",
        }
    return {
        "start": fmt_ea(f.start_ea),
        "end": fmt_ea(f.end_ea),
        "size": f.end_ea - f.start_ea,
        "name": ida_name.get_name(f.start_ea) or idc.get_func_name(f.start_ea),
        "start_ea": f.start_ea,
        "end_ea": f.end_ea,
    }


def decompile(ea):
    try:
        cfunc = ida_hexrays.decompile(ea)
        if cfunc is None:
            return "DECOMPILATION_UNAVAILABLE"
        return str(cfunc)
    except Exception as exc:
        return "DECOMPILATION_ERROR: %s" % exc


def prev_next_context(site, start, end, before=6, after=8):
    prev = []
    cur = site
    for _ in range(before):
        ea = ida_bytes.prev_head(cur, start)
        if ea == idaapi.BADADDR or ea >= cur or ea < start:
            break
        prev.append(ea)
        cur = ea
    prev.reverse()

    nxt = []
    cur = site
    for _ in range(after):
        ea = ida_bytes.next_head(cur, end)
        if ea == idaapi.BADADDR or ea <= cur or ea >= end:
            break
        nxt.append(ea)
        cur = ea

    result = []
    for ea in prev + [site] + nxt:
        marker = "=>" if ea == site else "  "
        result.append("%s %s  %s" % (marker, fmt_ea(ea), disasm(ea)))
    return result


def direct_call_inventory(func):
    rows = []
    for ea in idautils.FuncItems(func.start_ea):
        mnem = (idc.print_insn_mnem(ea) or "").upper()
        if mnem not in ("BL", "BLR"):
            continue

        refs = list(idautils.CodeRefsFrom(ea, False))
        if refs:
            for dest in refs:
                rows.append({
                    "site": ea,
                    "mnem": mnem,
                    "dest": dest,
                    "name": ida_name.get_name(dest) or idc.get_func_name(dest) or "NO_NAME",
                    "operand": idc.print_operand(ea, 0),
                })
        else:
            rows.append({
                "site": ea,
                "mnem": mnem,
                "dest": None,
                "name": "INDIRECT_OR_UNRESOLVED",
                "operand": idc.print_operand(ea, 0),
            })
    return rows


def xrefs_to_function(ea):
    result = []
    for xr in idautils.XrefsTo(ea, 0):
        frm = int(xr.frm)
        f = get_func(frm)
        result.append({
            "from": frm,
            "type": int(xr.type),
            "iscode": bool(xr.iscode),
            "caller": func_info(frm),
            "caller_start": f.start_ea if f else frm,
        })
    result.sort(key=lambda x: (x["caller_start"], x["from"]))
    return result


def data_strings_for_function(func):
    found = []
    seen = set()
    for ea in idautils.FuncItems(func.start_ea):
        for target in idautils.DataRefsFrom(ea):
            if target in seen:
                continue
            seen.add(target)
            try:
                value = idc.get_strlit_contents(target, -1, idc.STRTYPE_C)
            except Exception:
                value = None
            if value:
                try:
                    value = value.decode("utf-8", "replace")
                except Exception:
                    value = str(value)
                found.append((target, value))
    return found


def append_function(lines, label, ea):
    f = get_func(ea)
    info = func_info(ea)
    lines.extend([
        "",
        "## %s" % label,
        "FUNCTION start=%s end=%s size=0x%X name=%s"
        % (info["start"], info["end"], info["size"], info["name"]),
    ])

    if f is None:
        lines.append("FUNCTION_NOT_FOUND")
        return

    lines.extend(["", "DISASSEMBLY_CALL_INVENTORY"])
    calls = direct_call_inventory(f)
    for call in calls:
        lines.append(
            "  %s %s -> %s %s"
            % (
                fmt_ea(call["site"]),
                call["mnem"],
                fmt_ea(call["dest"]) if call["dest"] is not None else "INDIRECT",
                call["name"],
            )
        )
        if call["mnem"] == "BLR":
            lines.append("    OPERAND=" + str(call["operand"]))

    strings = data_strings_for_function(f)
    lines.extend(["", "REFERENCED_STRINGS count=%d" % len(strings)])
    for string_ea, value in strings:
        lines.append("  %s %r" % (fmt_ea(string_ea), value))

    lines.extend(["", "DECOMPILATION", decompile(f.start_ea)])


def main():
    os.makedirs(REPORT_DIR, exist_ok=True)

    target_func = get_func(TARGET_EA)
    if target_func is None or target_func.start_ea != TARGET_EA:
        raise RuntimeError(
            "Expected function at %s; got %s"
            % (fmt_ea(TARGET_EA), func_info(TARGET_EA))
        )

    xrefs = xrefs_to_function(TARGET_EA)
    callers = {}
    for xr in xrefs:
        callers[xr["caller_start"]] = xr["caller"]

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = os.path.join(
        REPORT_DIR,
        "IDA_LuaStateOwnerTrace_%s.txt" % stamp,
    )

    lines = [
        "SILVER PALACE LUA STATE OWNER TRACE",
        "MODE=READ_ONLY_STATIC_IDA_DATABASE",
        "TIMESTAMP=" + datetime.datetime.now().astimezone().isoformat(),
        "PURPOSE=Trace the unique application-side lua_newstate caller and its owning object call chain.",
        "",
        "INPUT_PATH=" + str(ida_nalt.get_input_file_path()),
        "IDA_VERSION=" + str(idaapi.get_kernel_version()),
        "IDA_IMAGEBASE=" + fmt_ea(ida_nalt.get_imagebase()),
        "TARGET_FUNCTION=" + fmt_ea(TARGET_EA),
        "TARGET_SYMBOL=" + (ida_name.get_name(TARGET_EA) or "NONE"),
        "LUA_NEWSTATE=" + fmt_ea(LUA_NEWSTATE_EA),
        "XREFS_TO_TARGET=%d" % len(xrefs),
        "UNIQUE_CALLER_FUNCTIONS=%d" % len(callers),
        "IDB_MODIFIED=NO",
        "PROCESS_ATTACHED=NO",
        "LIVE_MEMORY_READ=NO",
        "LUA_API_CALLED=NO",
        "",
    ]

    append_function(lines, "Candidate lua_State owner / constructor", TARGET_EA)

    lines.extend(["", "## XREFS TO CANDIDATE"])
    for xr in xrefs:
        lines.extend([
            "",
            "XREF from=%s type=%d iscode=%s"
            % (fmt_ea(xr["from"]), xr["type"], int(xr["iscode"])),
            "CALLER start=%s end=%s size=0x%X name=%s"
            % (
                xr["caller"]["start"],
                xr["caller"]["end"],
                xr["caller"]["size"],
                xr["caller"]["name"],
            ),
        ])
        f = get_func(xr["from"])
        if f:
            lines.extend(prev_next_context(xr["from"], f.start_ea, f.end_ea))

    for caller_start in sorted(callers):
        append_function(
            lines,
            "Immediate caller of candidate at %s" % fmt_ea(caller_start),
            caller_start,
        )

    lines.extend(["", "## INTERPRETATION NOTES"])
    lines.extend([
        "The candidate calls lua_newstate directly and stores X0 at object offset +0x8.",
        "A virtual call through vtable slot +0x40 immediately precedes lua_newstate and may supply the lua_Alloc callback in X0.",
        "Confirm the owning object type and lifecycle from callers and destructor paths before treating this as the primary game Lua VM.",
        "Static references do not prove the function executes in the current game session.",
        "",
        "SUMMARY",
        "TARGET_XREFS=%d" % len(xrefs),
        "CALLER_FUNCTIONS=%d" % len(callers),
        "FUNCTION_RENAMES=0",
        "COMMENTS_ADDED=0",
        "BYTES_PATCHED=0",
        "TYPE_INFO_CHANGED=NO",
        "PROCESS_ATTACHED=NO",
        "LIVE_MEMORY_READ=NO",
        "LUA_API_CALLED=NO",
        "RUN_STATUS=PASS",
        "",
    ])

    with open(report_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))

    print("")
    print("=== LUA STATE OWNER TRACE ===")
    print("TARGET=%s" % fmt_ea(TARGET_EA))
    print("XREFS_TO_TARGET=%d" % len(xrefs))
    print("UNIQUE_CALLER_FUNCTIONS=%d" % len(callers))
    print("REPORT_TXT=%s" % report_path)
    print("IDB_MODIFIED=NO")
    print("LUA_API_CALLED=NO")
    print("=== TRACE COMPLETE ===")
    ida_kernwin.msg("Lua state owner trace saved: %s\n" % report_path)


try:
    main()
except Exception:
    print("LUA_STATE_OWNER_TRACE_FAILED")
    traceback.print_exc()
    raise
