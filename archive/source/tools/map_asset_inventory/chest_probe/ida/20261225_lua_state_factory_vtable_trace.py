# IDA Pro 9.4 / IDAPython 3
# Static-only trace of Lua VM wrapper factories, vtable, and UnLua-related globals.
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

FUNCTION_TARGETS = (
    (0x104D03340, "sub_104D03340", "Lua VM owner wrapper factory/accessor candidate A"),
    (0x104D0366C, "sub_104D0366C", "Context-sensitive Lua VM wrapper lookup/create candidate"),
    (0x104D03A14, "sub_104D03A14", "Lua VM owner wrapper factory/accessor candidate B"),
    (0x104CFE570, "sub_104CFE570", "Lua VM owner constructor"),
)

VTABLE_EA = 0x10BDD7BF0

GLOBAL_TARGETS = (
    (0x10D580020, "qword_10D580020", "UnLuaSettings reflected object/class global candidate"),
    (0x10D580228, "qword_10D580228", "UnLua-related global referenced during VM initialization"),
    (0x10D5802B8, "qword_10D5802B8", "UnLua-related global referenced during VM initialization"),
    (0x10D5802C8, "qword_10D5802C8", "UnLua-related global referenced during VM initialization"),
)

VTABLE_SLOTS = 28
MAX_XREFS_PER_TARGET = 80
MAX_DECOMP_CHARS = 14000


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
    return ida_funcs.get_func(ea)


def func_info(ea):
    f = func_at(ea)
    if f is None:
        return {
            "start_ea": None,
            "end_ea": None,
            "start": "NONE",
            "end": "NONE",
            "size": 0,
            "name": idc.get_func_name(ea) or ida_name.get_name(ea) or "NO_FUNCTION",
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


def context(site, start, end, before=5, after=6):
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
    for xr in idautils.XrefsTo(target_ea, 0):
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


def function_target_report(ea, label, purpose):
    info = func_info(ea)
    xrefs = collect_xrefs(ea)
    unique = {}
    for xr in xrefs:
        unique[xr["caller_start"]] = xr["caller"]
    return {
        "ea": ea,
        "label": label,
        "purpose": purpose,
        "info": info,
        "xrefs": xrefs,
        "unique_callers": unique,
    }


def global_report(ea, label, purpose):
    loaded = bool(ida_bytes.is_loaded(ea))
    value = None
    if loaded:
        try:
            value = ida_bytes.get_qword(ea)
        except Exception:
            value = None
    return {
        "ea": ea,
        "label": label,
        "purpose": purpose,
        "loaded": loaded,
        "value": value,
        "xrefs": collect_xrefs(ea),
    }


def vtable_report():
    result = []
    for index in range(VTABLE_SLOTS):
        slot_ea = VTABLE_EA + index * 8
        if not ida_bytes.is_loaded(slot_ea):
            result.append({
                "index": index,
                "slot_ea": slot_ea,
                "loaded": False,
                "value": None,
                "function": None,
                "xrefs": [],
            })
            continue

        try:
            value = ida_bytes.get_qword(slot_ea)
        except Exception:
            value = None

        if value in (None, 0, idaapi.BADADDR):
            target_info = None
            xrefs = []
        else:
            target_info = func_info(value)
            xrefs = collect_xrefs(value)

        result.append({
            "index": index,
            "slot_ea": slot_ea,
            "loaded": True,
            "value": value,
            "function": target_info,
            "xrefs": xrefs,
        })
    return result


def append_function_section(lines, title, ea, purpose=None, include_xrefs=True):
    info = func_info(ea)
    lines.extend([
        "",
        "## " + title,
        "PURPOSE=" + str(purpose or ""),
        "FUNCTION start=%s end=%s size=0x%X name=%s"
        % (info["start"], info["end"], info["size"], info["name"]),
    ])

    if info["start_ea"] is None:
        lines.append("FUNCTION_NOT_FOUND")
        return

    if include_xrefs:
        xrefs = collect_xrefs(ea)
        lines.append("XREF_COUNT=%d" % len(xrefs))
        unique = sorted(set(x["caller_start"] for x in xrefs))
        lines.append("UNIQUE_CALLER_FUNCTIONS=%d" % len(unique))
        for xr in xrefs[:MAX_XREFS_PER_TARGET]:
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
            lines.extend(xr["context"])
        if len(xrefs) > MAX_XREFS_PER_TARGET:
            lines.append("XREFS_OMITTED=%d" % (len(xrefs) - MAX_XREFS_PER_TARGET))

    lines.extend(["", "DECOMPILATION", decompile_text(info["start_ea"])])


def main():
    os.makedirs(REPORT_DIR, exist_ok=True)

    function_reports = [
        function_target_report(ea, label, purpose)
        for ea, label, purpose in FUNCTION_TARGETS
    ]
    global_reports = [
        global_report(ea, label, purpose)
        for ea, label, purpose in GLOBAL_TARGETS
    ]
    vtable = vtable_report()

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = os.path.join(
        REPORT_DIR,
        "IDA_LuaStateFactoryAndVTableTrace_%s.txt" % stamp,
    )

    lines = [
        "SILVER PALACE LUA STATE FACTORY AND VTABLE TRACE",
        "MODE=READ_ONLY_STATIC_IDA_DATABASE",
        "TIMESTAMP=" + datetime.datetime.now().astimezone().isoformat(),
        "PURPOSE=Trace caller chains of Lua VM wrapper factories and inspect their shared vtable and UnLua globals.",
        "",
        "INPUT_PATH=" + str(ida_nalt.get_input_file_path()),
        "IDA_VERSION=" + str(idaapi.get_kernel_version()),
        "IDA_IMAGEBASE=" + fmt_ea(ida_nalt.get_imagebase()),
        "VTABLE_EA=" + fmt_ea(VTABLE_EA),
        "IDB_MODIFIED=NO",
        "PROCESS_ATTACHED=NO",
        "LIVE_MEMORY_READ=NO",
        "LUA_API_CALLED=NO",
        "",
    ]

    for item in function_reports:
        append_function_section(
            lines,
            "%s (%s)" % (item["label"], fmt_ea(item["ea"])),
            item["ea"],
            item["purpose"],
            True,
        )

    lines.extend(["", "## SHARED VTABLE", "VTABLE=%s" % fmt_ea(VTABLE_EA)])
    if not ida_bytes.is_loaded(VTABLE_EA):
        lines.append("VTABLE_NOT_LOADED")
    else:
        for slot in vtable:
            value = slot["value"]
            target = slot["function"]
            lines.append(
                "SLOT index=%02d ea=%s loaded=%s value=%s target=%s target_name=%s target_range=%s..%s"
                % (
                    slot["index"],
                    fmt_ea(slot["slot_ea"]),
                    int(slot["loaded"]),
                    fmt_ea(value),
                    "FUNCTION" if target and target["start_ea"] is not None else "NON_FUNCTION_OR_NULL",
                    target["name"] if target else "NONE",
                    target["start"] if target else "NONE",
                    target["end"] if target else "NONE",
                )
            )
            if target and target["start_ea"] is not None:
                lines.append(
                    "  SLOT_XREFS=%d UNIQUE_CALLERS=%d"
                    % (
                        len(slot["xrefs"]),
                        len(set(x["caller_start"] for x in slot["xrefs"])),
                    )
                )

    for item in global_reports:
        lines.extend([
            "",
            "## GLOBAL %s (%s)" % (item["label"], fmt_ea(item["ea"])),
            "PURPOSE=" + item["purpose"],
            "LOADED=%s VALUE=%s"
            % (
                int(item["loaded"]),
                fmt_ea(item["value"]) if item["value"] is not None else "UNAVAILABLE",
            ),
            "XREF_COUNT=%d" % len(item["xrefs"]),
            "UNIQUE_CALLER_FUNCTIONS=%d"
            % len(set(x["caller_start"] for x in item["xrefs"])),
        ])
        for xr in item["xrefs"][:MAX_XREFS_PER_TARGET]:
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
                "DISASM=" + clean_disasm(xr["from"]),
            ])
        if len(item["xrefs"]) > MAX_XREFS_PER_TARGET:
            lines.append("XREFS_OMITTED=%d" % (len(item["xrefs"]) - MAX_XREFS_PER_TARGET))

    lines.extend([
        "",
        "## SUMMARY",
        "FUNCTION_TARGETS=%d" % len(function_reports),
        "FUNCTION_XREFS=%d" % sum(len(x["xrefs"]) for x in function_reports),
        "GLOBAL_TARGETS=%d" % len(global_reports),
        "GLOBAL_XREFS=%d" % sum(len(x["xrefs"]) for x in global_reports),
        "VTABLE_SLOTS=%d" % len(vtable),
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
    print("=== LUA STATE FACTORY AND VTABLE TRACE ===")
    for item in function_reports:
        print(
            "FUNCTION=%s EA=%s XREFS=%d CALLER_FUNCTIONS=%d"
            % (
                item["label"],
                fmt_ea(item["ea"]),
                len(item["xrefs"]),
                len(item["unique_callers"]),
            )
        )
    for item in global_reports:
        print(
            "GLOBAL=%s EA=%s LOADED=%s XREFS=%d"
            % (item["label"], fmt_ea(item["ea"]), item["loaded"], len(item["xrefs"]))
        )
    print("VTABLE=%s SLOTS=%d" % (fmt_ea(VTABLE_EA), len(vtable)))
    print("REPORT_TXT=%s" % report_path)
    print("IDB_MODIFIED=NO")
    print("LUA_API_CALLED=NO")
    print("=== TRACE COMPLETE ===")
    ida_kernwin.msg("Lua state factory/vtable trace saved: %s\n" % report_path)


try:
    main()
except Exception:
    print("LUA_STATE_FACTORY_TRACE_FAILED")
    traceback.print_exc()
    raise
