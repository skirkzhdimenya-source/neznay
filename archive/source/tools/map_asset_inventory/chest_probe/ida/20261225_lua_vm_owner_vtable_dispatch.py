# IDA Pro 9.4 / IDAPython 3
# Static-only trace of the actual UnLua VM owner vtable and factory dispatch tables.
# Report output is compatible with send_ida_report.sh.
# No debugger, live process reads, renames, patches, or Lua API calls.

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

OWNER_VTABLE_EA = 0x10BDCE858
OWNER_VTABLE_SLOTS = 48

FACTORY_TABLE_CELLS = (
    (0x10BDCA588, "Factory dispatch data near sub_104D03340"),
    (0x10BDCA8C0, "Factory dispatch data near sub_104D0366C"),
)

FUNCTION_TARGETS = (
    (0x104D03340, "sub_104D03340", "Default VM wrapper accessor/factory"),
    (0x104D0366C, "sub_104D0366C", "Context-sensitive VM wrapper lookup/create"),
    (0x104D03A14, "sub_104D03A14", "Fallback VM wrapper accessor/factory"),
    (0x104CFE570, "sub_104CFE570", "VM owner constructor; writes owner vtable and Lua state at +8"),
)

TABLE_RADIUS = 12
MAX_XREFS = 32
MAX_DECOMP_FUNCTIONS = 18
MAX_DECOMP_CHARS = 6500


def fmt_ea(ea):
    if ea is None or ea == idaapi.BADADDR:
        return "NONE"
    return "0x%X" % ea


def clean_disasm(ea):
    try:
        return ida_lines.tag_remove(idc.generate_disasm_line(ea, 0) or "")
    except Exception:
        return ""


def func_at(ea):
    try:
        return ida_funcs.get_func(ea)
    except Exception:
        return None


def func_info(ea):
    f = func_at(ea)
    if f is None:
        return {
            "start_ea": None,
            "end_ea": None,
            "start": "NONE",
            "end": "NONE",
            "size": 0,
            "name": ida_name.get_name(ea) or idc.get_name(ea) or "NO_FUNCTION",
        }
    return {
        "start_ea": int(f.start_ea),
        "end_ea": int(f.end_ea),
        "start": fmt_ea(f.start_ea),
        "end": fmt_ea(f.end_ea),
        "size": int(f.end_ea - f.start_ea),
        "name": ida_name.get_name(f.start_ea) or idc.get_func_name(f.start_ea),
    }


def decompile_text(ea):
    try:
        cfunc = ida_hexrays.decompile(ea)
        if cfunc is None:
            return "DECOMPILATION_UNAVAILABLE"
        text = str(cfunc)
        if len(text) > MAX_DECOMP_CHARS:
            return text[:MAX_DECOMP_CHARS] + "\n... DECOMPILATION_TRUNCATED ..."
        return text
    except Exception as exc:
        return "DECOMPILATION_ERROR: %s" % exc


def context(site, start, end, before=4, after=5):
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
        marker = "=>" if ea == site else "  "
        result.append("%s %s  %s" % (marker, fmt_ea(ea), clean_disasm(ea)))
    return result


def collect_xrefs(target_ea):
    result = []
    try:
        refs = idautils.XrefsTo(target_ea, 0)
    except Exception:
        refs = []
    for xr in refs:
        frm = int(xr.frm)
        f = func_at(frm)
        result.append({
            "from": frm,
            "type": int(xr.type),
            "iscode": bool(xr.iscode),
            "caller": func_info(frm),
            "caller_start": int(f.start_ea) if f else frm,
            "context": context(frm, f.start_ea, f.end_ea) if f else [
                "=> %s  %s" % (fmt_ea(frm), clean_disasm(frm))
            ],
        })
    result.sort(key=lambda x: (x["caller_start"], x["from"]))
    return result


def qword_at(ea):
    if not ida_bytes.is_loaded(ea):
        return None
    try:
        return int(ida_bytes.get_qword(ea))
    except Exception:
        return None


def table_window(center, label):
    rows = []
    for index in range(-TABLE_RADIUS, TABLE_RADIUS + 1):
        ea = center + index * 8
        value = qword_at(ea)
        target = func_info(value) if value not in (None, 0, idaapi.BADADDR) else None
        rows.append({
            "index": index,
            "ea": ea,
            "value": value,
            "name": ida_name.get_name(ea) or idc.get_name(ea) or "",
            "target": target,
            "target_xrefs": collect_xrefs(value) if target and target["start_ea"] is not None else [],
        })
    return {"center": center, "label": label, "rows": rows}


def vtable_report():
    result = []
    for index in range(OWNER_VTABLE_SLOTS):
        slot_ea = OWNER_VTABLE_EA + index * 8
        value = qword_at(slot_ea)
        target = func_info(value) if value not in (None, 0, idaapi.BADADDR) else None
        xrefs = collect_xrefs(value) if target and target["start_ea"] is not None else []
        result.append({
            "index": index,
            "slot_ea": slot_ea,
            "value": value,
            "target": target,
            "xrefs": xrefs,
        })
    return result


def append_function_section(lines, ea, label, purpose):
    info = func_info(ea)
    lines.extend([
        "",
        "## FUNCTION %s (%s)" % (label, fmt_ea(ea)),
        "PURPOSE=" + purpose,
        "FUNCTION start=%s end=%s size=0x%X name=%s"
        % (info["start"], info["end"], info["size"], info["name"]),
    ])
    if info["start_ea"] is None:
        lines.append("FUNCTION_NOT_FOUND")
        return

    xrefs = collect_xrefs(info["start_ea"])
    lines.append("XREF_COUNT=%d" % len(xrefs))
    lines.append("UNIQUE_XREF_CONTAINERS=%d" % len(set(x["caller_start"] for x in xrefs)))
    for xr in xrefs[:MAX_XREFS]:
        lines.extend([
            "",
            "XREF from=%s type=%d iscode=%s"
            % (fmt_ea(xr["from"]), xr["type"], int(xr["iscode"])),
            "CONTAINER start=%s end=%s size=0x%X name=%s"
            % (
                xr["caller"]["start"],
                xr["caller"]["end"],
                xr["caller"]["size"],
                xr["caller"]["name"],
            ),
        ])
        lines.extend(xr["context"])
    if len(xrefs) > MAX_XREFS:
        lines.append("XREFS_OMITTED=%d" % (len(xrefs) - MAX_XREFS))
    lines.extend(["", "DECOMPILATION", decompile_text(info["start_ea"])])


def main():
    os.makedirs(REPORT_DIR, exist_ok=True)

    vtable = vtable_report()
    windows = [
        table_window(ea, label)
        for ea, label in FACTORY_TABLE_CELLS
    ]

    unique_methods = {}
    for slot in vtable:
        target = slot["target"]
        if target and target["start_ea"] is not None:
            unique_methods[target["start_ea"]] = target

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = os.path.join(
        REPORT_DIR,
        "IDA_LuaVmOwnerVTableDispatch_%s.txt" % stamp,
    )

    lines = [
        "SILVER PALACE UNLUA VM OWNER VTABLE AND FACTORY DISPATCH TRACE",
        "MODE=READ_ONLY_STATIC_IDA_DATABASE",
        "TIMESTAMP=" + datetime.datetime.now().astimezone().isoformat(),
        "PURPOSE=Inspect the vtable actually written by sub_104CFE570 and the data tables referencing VM factory methods.",
        "",
        "INPUT_PATH=" + str(ida_nalt.get_input_file_path()),
        "IDA_VERSION=" + str(idaapi.get_kernel_version()),
        "IDA_IMAGEBASE=" + fmt_ea(ida_nalt.get_imagebase()),
        "OWNER_VTABLE_EA=" + fmt_ea(OWNER_VTABLE_EA),
        "OWNER_VTABLE_SLOTS=%d" % OWNER_VTABLE_SLOTS,
        "IDB_MODIFIED=NO",
        "PROCESS_ATTACHED=NO",
        "LIVE_MEMORY_READ=NO",
        "LUA_API_CALLED=NO",
        "",
    ]

    for ea, label, purpose in FUNCTION_TARGETS:
        append_function_section(lines, ea, label, purpose)

    lines.extend(["", "## ACTUAL VM OWNER VTABLE", "VTABLE=%s" % fmt_ea(OWNER_VTABLE_EA)])
    if not ida_bytes.is_loaded(OWNER_VTABLE_EA):
        lines.append("OWNER_VTABLE_NOT_LOADED")
    else:
        for slot in vtable:
            target = slot["target"]
            lines.append(
                "SLOT index=%02d ea=%s value=%s target=%s target_name=%s target_range=%s..%s xrefs=%d"
                % (
                    slot["index"],
                    fmt_ea(slot["slot_ea"]),
                    fmt_ea(slot["value"]),
                    "FUNCTION" if target and target["start_ea"] is not None else "NON_FUNCTION_OR_NULL",
                    target["name"] if target else "NONE",
                    target["start"] if target else "NONE",
                    target["end"] if target else "NONE",
                    len(slot["xrefs"]),
                )
            )
            if target and target["start_ea"] is not None:
                lines.append(
                    "  UNIQUE_XREF_CONTAINERS=%d"
                    % len(set(x["caller_start"] for x in slot["xrefs"]))
                )

    for window in windows:
        lines.extend([
            "",
            "## FACTORY DISPATCH TABLE WINDOW",
            "LABEL=" + window["label"],
            "CENTER=" + fmt_ea(window["center"]),
            "RADIUS_QWORDS=%d" % TABLE_RADIUS,
        ])
        for row in window["rows"]:
            target = row["target"]
            lines.append(
                "ENTRY relative=%+d ea=%s name=%s value=%s target=%s target_name=%s target_range=%s..%s target_xrefs=%d"
                % (
                    row["index"],
                    fmt_ea(row["ea"]),
                    row["name"] or "NONE",
                    fmt_ea(row["value"]),
                    "FUNCTION" if target and target["start_ea"] is not None else "NON_FUNCTION_OR_NULL",
                    target["name"] if target else "NONE",
                    target["start"] if target else "NONE",
                    target["end"] if target else "NONE",
                    len(row["target_xrefs"]),
                )
            )

    lines.extend(["", "## UNIQUE VM OWNER VTABLE METHOD DECOMPILATIONS"])
    lines.append("UNIQUE_METHOD_COUNT=%d" % len(unique_methods))
    for index, (ea, info) in enumerate(sorted(unique_methods.items())):
        if index >= MAX_DECOMP_FUNCTIONS:
            lines.append("METHOD_DECOMPILATIONS_OMITTED=%d" % (len(unique_methods) - index))
            break
        lines.extend([
            "",
            "### METHOD %s (%s)" % (info["name"], fmt_ea(ea)),
            "FUNCTION start=%s end=%s size=0x%X"
            % (info["start"], info["end"], info["size"]),
            "XREF_COUNT=%d" % len(collect_xrefs(ea)),
            "DECOMPILATION",
            decompile_text(ea),
        ])

    lines.extend([
        "",
        "## SUMMARY",
        "FUNCTION_TARGETS=%d" % len(FUNCTION_TARGETS),
        "OWNER_VTABLE_SLOTS=%d" % len(vtable),
        "UNIQUE_OWNER_VTABLE_METHODS=%d" % len(unique_methods),
        "FACTORY_TABLE_WINDOWS=%d" % len(windows),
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
    print("=== LUA VM OWNER VTABLE DISPATCH TRACE ===")
    print("OWNER_VTABLE=%s SLOTS=%d UNIQUE_METHODS=%d"
          % (fmt_ea(OWNER_VTABLE_EA), len(vtable), len(unique_methods)))
    for window in windows:
        print("FACTORY_TABLE_CENTER=%s LABEL=%s"
              % (fmt_ea(window["center"]), window["label"]))
    print("REPORT_TXT=%s" % report_path)
    print("IDB_MODIFIED=NO")
    print("LUA_API_CALLED=NO")
    print("=== TRACE COMPLETE ===")
    ida_kernwin.msg("Lua VM owner vtable dispatch trace saved: %s\n" % report_path)


try:
    main()
except Exception:
    print("LUA_VM_OWNER_VTABLE_DISPATCH_FAILED")
    traceback.print_exc()
    raise
