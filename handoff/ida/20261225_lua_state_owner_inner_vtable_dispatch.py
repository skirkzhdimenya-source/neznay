# IDA Pro 9.4 / IDAPython 3
# Static-only trace of the inner Lua owner vtable and factory dispatch tables.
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

# Constructor writes this vptr at inner object address (outer allocation + 0x10).
INNER_OWNER_VTABLE = 0x10BDCE858

# These functions have data references from the two table entries listed below.
FACTORY_TARGETS = (
    (0x104D03340, "sub_104D03340", "Factory/accessor A; data reference at 0x10BDCA588"),
    (0x104D0366C, "sub_104D0366C", "Context-sensitive factory/accessor; data reference at 0x10BDCA8C0"),
    (0x104D03A14, "sub_104D03A14", "Fallback factory/accessor B"),
    (0x104CFE570, "sub_104CFE570", "Inner Lua owner constructor"),
)

# Constructor performs (*vptr + 0x40)(this) to obtain the lua_newstate allocator.
ALLOCATOR_VIRTUAL_SLOT_INDEX = 8

# Table cells referencing the factory functions. These are inspection anchors, not
# assumptions that either surrounding region is a C++ vtable.
DISPATCH_REFERENCE_SITES = (
    (0x10BDCA588, "factory A data-reference site"),
    (0x10BDCA8C0, "context factory data-reference site"),
)

VTABLE_SLOTS = 32
DISPATCH_QWORDS_BEFORE = 16
DISPATCH_QWORDS_AFTER = 24
MAX_XREFS = 100
MAX_DECOMP_CHARS = 10000


def fmt_ea(ea):
    if ea is None or ea == idaapi.BADADDR:
        return "NONE"
    return "0x%X" % int(ea)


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
            "name": ida_name.get_name(ea) or idc.get_func_name(ea) or "NO_FUNCTION",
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
        result = str(cfunc)
        if len(result) > MAX_DECOMP_CHARS:
            return result[:MAX_DECOMP_CHARS] + "\n... DECOMPILATION_TRUNCATED ..."
        return result
    except Exception as exc:
        return "DECOMPILATION_ERROR: %s" % exc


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
        })
    result.sort(key=lambda item: (item["caller_start"], item["from"]))
    return result


def append_xrefs(lines, target_ea, limit=MAX_XREFS):
    xrefs = collect_xrefs(target_ea)
    lines.append("XREF_COUNT=%d" % len(xrefs))
    lines.append("UNIQUE_CALLER_FUNCTIONS=%d" % len(set(item["caller_start"] for item in xrefs)))
    for xr in xrefs[:limit]:
        caller = xr["caller"]
        lines.append(
            "XREF from=%s type=%d iscode=%d caller_start=%s caller_end=%s caller_name=%s DISASM=%s"
            % (
                fmt_ea(xr["from"]), xr["type"], int(xr["iscode"]),
                caller["start"], caller["end"], caller["name"],
                clean_disasm(xr["from"]),
            )
        )
    if len(xrefs) > limit:
        lines.append("XREFS_OMITTED=%d" % (len(xrefs) - limit))


def append_function_section(lines, ea, label, purpose, with_decomp=True):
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
    append_xrefs(lines, info["start_ea"])
    if with_decomp:
        lines.extend(["", "DECOMPILATION", decompile_text(info["start_ea"])])


def vtable_slot_records(vtable_ea, count):
    records = []
    for index in range(count):
        slot_ea = vtable_ea + index * 8
        if not ida_bytes.is_loaded(slot_ea):
            records.append((index, slot_ea, None, None, []))
            continue
        try:
            value = ida_bytes.get_qword(slot_ea)
        except Exception:
            value = None
        target = func_info(value) if value not in (None, 0, idaapi.BADADDR) else None
        xrefs = collect_xrefs(value) if target and target["start_ea"] is not None else []
        records.append((index, slot_ea, value, target, xrefs))
    return records


def append_vtable(lines, vtable_ea, label, count):
    lines.extend([
        "",
        "## VTABLE " + label,
        "VTABLE_EA=" + fmt_ea(vtable_ea),
        "SLOT_COUNT=%d" % count,
        "PTR_SIZE=8",
    ])
    if not ida_bytes.is_loaded(vtable_ea):
        lines.append("VTABLE_NOT_LOADED")
        return

    records = vtable_slot_records(vtable_ea, count)
    for index, slot_ea, value, target, xrefs in records:
        if target is None:
            lines.append(
                "SLOT index=%02d ea=%s loaded=%d value=%s target=NON_FUNCTION_OR_NULL"
                % (index, fmt_ea(slot_ea), int(ida_bytes.is_loaded(slot_ea)), fmt_ea(value))
            )
            continue
        lines.append(
            "SLOT index=%02d ea=%s value=%s target=%s range=%s..%s xrefs=%d unique_callers=%d"
            % (
                index, fmt_ea(slot_ea), fmt_ea(value), target["name"],
                target["start"], target["end"], len(xrefs),
                len(set(item["caller_start"] for item in xrefs)),
            )
        )
    return records


def append_dispatch_window(lines, site, label):
    lines.extend([
        "",
        "## DISPATCH DATA WINDOW " + label,
        "REFERENCE_SITE=" + fmt_ea(site),
        "WINDOW_BEFORE_QWORDS=%d" % DISPATCH_QWORDS_BEFORE,
        "WINDOW_AFTER_QWORDS=%d" % DISPATCH_QWORDS_AFTER,
    ])
    if not ida_bytes.is_loaded(site):
        lines.append("REFERENCE_SITE_NOT_LOADED")
        return

    first = site - DISPATCH_QWORDS_BEFORE * 8
    last = site + DISPATCH_QWORDS_AFTER * 8
    for ea in range(first, last + 1, 8):
        if not ida_bytes.is_loaded(ea):
            lines.append("CELL ea=%s value=UNLOADED" % fmt_ea(ea))
            continue
        value = ida_bytes.get_qword(ea)
        target = func_info(value) if value not in (0, idaapi.BADADDR) else None
        marker = " <== REFERENCE" if ea == site else ""
        if target and target["start_ea"] is not None:
            lines.append(
                "CELL ea=%s value=%s function=%s range=%s..%s%s"
                % (fmt_ea(ea), fmt_ea(value), target["name"], target["start"], target["end"], marker)
            )
        else:
            lines.append("CELL ea=%s value=%s%s" % (fmt_ea(ea), fmt_ea(value), marker))

    lines.append("REFERENCE_SITE_XREFS")
    append_xrefs(lines, site)


def append_indirect_call_context(lines, function_ea, label):
    info = func_info(function_ea)
    lines.extend([
        "",
        "## INDIRECT CALL CONTEXT " + label,
        "FUNCTION=%s..%s" % (info["start"], info["end"]),
    ])
    if info["start_ea"] is None:
        lines.append("FUNCTION_NOT_FOUND")
        return

    f = func_at(info["start_ea"])
    blr_sites = []
    ea = f.start_ea
    while ea != idaapi.BADADDR and ea < f.end_ea:
        mnem = (idc.print_insn_mnem(ea) or "").upper()
        if mnem in ("BLR", "BR"):
            blr_sites.append(ea)
        next_ea = ida_bytes.next_head(ea, f.end_ea)
        if next_ea == idaapi.BADADDR or next_ea <= ea:
            break
        ea = next_ea

    lines.append("INDIRECT_BRANCH_COUNT=%d" % len(blr_sites))
    for site in blr_sites:
        lines.append("")
        lines.append("INDIRECT_BRANCH_AT=" + fmt_ea(site))
        prev = []
        cursor = site
        for _ in range(8):
            p = ida_bytes.prev_head(cursor, f.start_ea)
            if p == idaapi.BADADDR or p >= cursor or p < f.start_ea:
                break
            prev.append(p)
            cursor = p
        prev.reverse()
        nxt = []
        cursor = site
        for _ in range(5):
            n = ida_bytes.next_head(cursor, f.end_ea)
            if n == idaapi.BADADDR or n <= cursor or n >= f.end_ea:
                break
            nxt.append(n)
            cursor = n
        for item in prev + [site] + nxt:
            marker = "=>" if item == site else "  "
            lines.append("%s %s  %s" % (marker, fmt_ea(item), clean_disasm(item)))


def main():
    os.makedirs(REPORT_DIR, exist_ok=True)

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = os.path.join(
        REPORT_DIR,
        "IDA_LuaStateOwnerInnerVTableDispatch_%s.txt" % stamp,
    )

    lines = [
        "SILVER PALACE LUA STATE OWNER INNER VTABLE AND DISPATCH TRACE",
        "MODE=READ_ONLY_STATIC_IDA_DATABASE",
        "TIMESTAMP=" + datetime.datetime.now().astimezone().isoformat(),
        "PURPOSE=Inspect the vtable installed by the Lua owner constructor, its allocator virtual slot, and static factory dispatch data.",
        "",
        "INPUT_PATH=" + str(ida_nalt.get_input_file_path()),
        "IDA_VERSION=" + str(idaapi.get_kernel_version()),
        "IDA_IMAGEBASE=" + fmt_ea(ida_nalt.get_imagebase()),
        "INNER_OWNER_VTABLE=" + fmt_ea(INNER_OWNER_VTABLE),
        "ALLOCATOR_VIRTUAL_SLOT_INDEX=%d" % ALLOCATOR_VIRTUAL_SLOT_INDEX,
        "ALLOCATOR_VIRTUAL_SLOT_EA=" + fmt_ea(INNER_OWNER_VTABLE + ALLOCATOR_VIRTUAL_SLOT_INDEX * 8),
        "IDB_MODIFIED=NO",
        "PROCESS_ATTACHED=NO",
        "LIVE_MEMORY_READ=NO",
        "LUA_API_CALLED=NO",
        "",
    ]

    append_function_section(
        lines, 0x104CFE570, "sub_104CFE570",
        "Constructor for inner object at outer allocation + 0x10; stores its Lua state at this+8.",
        True,
    )
    for ea, name, purpose in FACTORY_TARGETS[:3]:
        append_function_section(lines, ea, name, purpose, True)

    inner_records = append_vtable(
        lines, INNER_OWNER_VTABLE, "INNER LUA OWNER VTABLE", VTABLE_SLOTS
    )
    if inner_records:
        slot = inner_records[ALLOCATOR_VIRTUAL_SLOT_INDEX]
        index, slot_ea, value, target, xrefs = slot
        lines.extend([
            "",
            "## ALLOCATOR VIRTUAL METHOD",
            "CALL_FORM=(*(*(this) + 0x40))(this)",
            "SLOT_INDEX=%d" % index,
            "SLOT_EA=" + fmt_ea(slot_ea),
            "TARGET_EA=" + fmt_ea(value),
        ])
        if target and target["start_ea"] is not None:
            lines.append("TARGET_FUNCTION=%s %s..%s" % (target["name"], target["start"], target["end"]))
            append_xrefs(lines, target["start_ea"])
            lines.extend(["", "DECOMPILATION", decompile_text(target["start_ea"])])
        else:
            lines.append("TARGET_FUNCTION_NOT_RESOLVED")

    append_indirect_call_context(
        lines, 0x104CFE570, "constructor virtual calls (including allocator retrieval)"
    )

    for site, label in DISPATCH_REFERENCE_SITES:
        append_dispatch_window(lines, site, label)

    lines.extend([
        "",
        "## INNER VTABLE POINTER XREFS",
        "TARGET=" + fmt_ea(INNER_OWNER_VTABLE),
    ])
    append_xrefs(lines, INNER_OWNER_VTABLE)

    lines.extend([
        "",
        "## SUMMARY",
        "INNER_VTABLE_SLOTS=%d" % VTABLE_SLOTS,
        "DISPATCH_REFERENCE_SITES=%d" % len(DISPATCH_REFERENCE_SITES),
        "FUNCTION_TARGETS=%d" % (1 + len(FACTORY_TARGETS[:3])),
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
    print("=== LUA STATE OWNER INNER VTABLE / DISPATCH TRACE ===")
    print("INNER_OWNER_VTABLE=%s" % fmt_ea(INNER_OWNER_VTABLE))
    print("ALLOCATOR_SLOT=%d EA=%s" % (
        ALLOCATOR_VIRTUAL_SLOT_INDEX,
        fmt_ea(INNER_OWNER_VTABLE + ALLOCATOR_VIRTUAL_SLOT_INDEX * 8),
    ))
    print("DISPATCH_REFERENCE_SITES=%d" % len(DISPATCH_REFERENCE_SITES))
    print("REPORT_TXT=%s" % report_path)
    print("IDB_MODIFIED=NO")
    print("PROCESS_ATTACHED=NO")
    print("LIVE_MEMORY_READ=NO")
    print("LUA_API_CALLED=NO")
    print("RUN_STATUS=PASS")
    print("=== TRACE COMPLETE ===")
    ida_kernwin.msg("Lua owner inner-vtable/dispatch trace saved: %s\n" % report_path)


try:
    main()
except Exception:
    print("LUA_OWNER_INNER_VTABLE_TRACE_FAILED")
    traceback.print_exc()
    raise
