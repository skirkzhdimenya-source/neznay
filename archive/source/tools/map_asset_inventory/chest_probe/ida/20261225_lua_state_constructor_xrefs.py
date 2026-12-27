# IDA Pro 9.4 / IDAPython 3
# Static-only xref report for Lua state constructor functions.
# Output is written to ~/SilverPalaceMapInventory/ida_map_recon/IDA_*.txt
# so ~/SilverPalaceMapInventory/ida_scripts/send_ida_report.sh can transfer it.
# No renames, patches, debugger, runtime memory reads, or Lua API calls.

import datetime
import os
import traceback

import idaapi
import ida_bytes
import ida_funcs
import ida_kernwin
import ida_lines
import ida_name
import ida_nalt
import idautils
import idc

TARGETS = (
    ("luaL_newstate", 0x100D68C80, "Lua auxiliary library state constructor"),
    ("lua_newstate", 0x100D83B88, "Lua core state constructor"),
)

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


def function_info(ea):
    func = ida_funcs.get_func(ea)
    if func is None:
        return {
            "start": "NONE",
            "end": "NONE",
            "name": idc.get_func_name(ea) or "NO_FUNCTION",
            "size": 0,
        }
    return {
        "start": fmt_ea(func.start_ea),
        "end": fmt_ea(func.end_ea),
        "name": ida_name.get_name(func.start_ea) or idc.get_func_name(func.start_ea),
        "size": int(func.end_ea - func.start_ea),
        "start_ea": func.start_ea,
        "end_ea": func.end_ea,
    }


def context_lines(site, start, end, before=5, after=4):
    prev = []
    cursor = site
    for _ in range(before):
        ea = ida_bytes.prev_head(cursor, start)
        if ea == idaapi.BADADDR or ea >= cursor or ea < start:
            break
        prev.append(ea)
        cursor = ea
    prev.reverse()

    following = []
    cursor = site
    for _ in range(after):
        ea = ida_bytes.next_head(cursor, end)
        if ea == idaapi.BADADDR or ea <= cursor or ea >= end:
            break
        following.append(ea)
        cursor = ea

    result = []
    for ea in prev + [site] + following:
        marker = "=>" if ea == site else "  "
        result.append("%s %s  %s" % (marker, fmt_ea(ea), disasm(ea)))
    return result


def collect(target_name, target_ea, purpose):
    item = {
        "name": target_name,
        "ea": target_ea,
        "purpose": purpose,
        "loaded": bool(ida_bytes.is_loaded(target_ea)),
        "symbol": ida_name.get_name(target_ea) or "NONE",
        "function": function_info(target_ea),
        "xrefs": [],
    }

    for xr in idautils.XrefsTo(target_ea, 0):
        frm = int(xr.frm)
        caller = function_info(frm)
        func = ida_funcs.get_func(frm)
        if func is not None:
            context = context_lines(frm, func.start_ea, func.end_ea)
            caller_key = func.start_ea
        else:
            context = ["=> %s  %s" % (fmt_ea(frm), disasm(frm))]
            caller_key = frm

        item["xrefs"].append({
            "from": frm,
            "xref_type": int(xr.type),
            "is_code": bool(xr.iscode),
            "caller_key": caller_key,
            "caller": caller,
            "disasm": disasm(frm),
            "context": context,
        })

    item["xrefs"].sort(key=lambda x: (x["caller_key"], x["from"]))
    return item


def write_report(report):
    os.makedirs(REPORT_DIR, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(REPORT_DIR, "IDA_LuaStateConstructorXrefs_%s.txt" % stamp)

    lines = [
        "SILVER PALACE LUA STATE CONSTRUCTOR XREF REPORT",
        "MODE=READ_ONLY_STATIC_IDA_DATABASE",
        "TIMESTAMP=" + datetime.datetime.now().astimezone().isoformat(),
        "PURPOSE=Find static callers of luaL_newstate and lua_newstate.",
        "",
        "INPUT_PATH=" + str(ida_nalt.get_input_file_path()),
        "IDA_VERSION=" + str(idaapi.get_kernel_version()),
        "IDA_IMAGEBASE=" + fmt_ea(ida_nalt.get_imagebase()),
        "IDB_MODIFIED=NO",
        "PROCESS_ATTACHED=NO",
        "LIVE_MEMORY_READ=NO",
        "LUA_API_CALLED=NO",
        "",
    ]

    for item in report:
        lines.extend([
            "TARGET name=%s ea=%s loaded=%s symbol=%s"
            % (
                item["name"],
                fmt_ea(item["ea"]),
                int(item["loaded"]),
                item["symbol"],
            ),
            "  PURPOSE=" + item["purpose"],
            "  FUNCTION start=%s end=%s size=0x%X name=%s"
            % (
                item["function"]["start"],
                item["function"]["end"],
                item["function"]["size"],
                item["function"]["name"],
            ),
            "  XREF_COUNT=%d" % len(item["xrefs"]),
        ])

        unique_callers = {}
        for xr in item["xrefs"]:
            unique_callers[xr["caller_key"]] = xr["caller"]
        lines.append("  UNIQUE_CALLER_FUNCTIONS=%d" % len(unique_callers))

        for index, xr in enumerate(item["xrefs"], 1):
            lines.extend([
                "",
                "  XREF[%d] from=%s type=%d iscode=%s"
                % (
                    index,
                    fmt_ea(xr["from"]),
                    xr["xref_type"],
                    int(xr["is_code"]),
                ),
                "    CALLER start=%s end=%s size=0x%X name=%s"
                % (
                    xr["caller"]["start"],
                    xr["caller"]["end"],
                    xr["caller"]["size"],
                    xr["caller"]["name"],
                ),
                "    DISASM=" + xr["disasm"],
                "    CONTEXT:",
            ])
            lines.extend(["      " + line for line in xr["context"]])

        lines.extend(["", "END_TARGET", ""])

    lines.extend([
        "SUMMARY",
        "TARGET_COUNT=%d" % len(report),
        "TOTAL_XREFS=%d" % sum(len(x["xrefs"]) for x in report),
        "TOTAL_UNIQUE_CALLER_FUNCTIONS=%d"
        % sum(len(set(xr["caller_key"] for xr in x["xrefs"])) for x in report),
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

    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path, len(lines)


def main():
    report = [collect(name, ea, purpose) for name, ea, purpose in TARGETS]
    output_path, line_count = write_report(report)

    print("")
    print("=== LUA STATE CONSTRUCTOR XREF PROBE ===")
    print("INPUT_PATH=%s" % ida_nalt.get_input_file_path())
    print("IDA_IMAGEBASE=%s" % fmt_ea(ida_nalt.get_imagebase()))
    for item in report:
        callers = set(xr["caller_key"] for xr in item["xrefs"])
        print(
            "TARGET=%s EA=%s LOADED=%s XREFS=%d CALLER_FUNCTIONS=%d"
            % (
                item["name"],
                fmt_ea(item["ea"]),
                item["loaded"],
                len(item["xrefs"]),
                len(callers),
            )
        )
    print("REPORT_DIR=%s" % REPORT_DIR)
    print("REPORT_TXT=%s" % output_path)
    print("REPORT_LINES=%d" % line_count)
    print("IDB_MODIFIED=NO")
    print("LUA_API_CALLED=NO")
    print("=== PROBE COMPLETE ===")
    ida_kernwin.msg("Lua constructor Xref report saved: %s\n" % output_path)


try:
    main()
except Exception:
    print("LUA_STATE_XREF_PROBE_FAILED")
    traceback.print_exc()
    raise
