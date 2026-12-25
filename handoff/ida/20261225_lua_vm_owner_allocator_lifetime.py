# IDA Pro 9.4 / IDAPython 3
# Static-only analysis of UnLua VM owner allocation, lifetime, and factory dispatch.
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

OWNER_VTABLE = 0x10BDCE858
OWNER_VTABLE_METHOD_COUNT = 9

FUNCTIONS = (
    (0x104CFE570, "sub_104CFE570", "Owner constructor; creates lua_State at owner+8"),
    (0x104D02AC4, "sub_104D02AC4", "Virtual slot 8 getter returning the allocator callback"),
    (0x104D02AD0, "sub_104D02AD0", "Allocator callback returned by owner vtable slot 8"),
    (0x104D0026C, "sub_104D0026C", "Owner destruction body reached through vtable slot 0"),
    (0x104D009AC, "sub_104D009AC", "Factory helper called after owner creation"),
    (0x104D035D4, "sub_104D035D4", "Factory A adjacent dispatch method"),
    (0x104D035EC, "sub_104D035EC", "Factory A adjacent dispatch method"),
    (0x104D03CA8, "sub_104D03CA8", "Context factory adjacent dispatch method"),
    (0x104D03E88, "sub_104D03E88", "Context factory adjacent dispatch method"),
    (0x104D02318, "sub_104D02318", "Lua execution helper used by HotReload wrapper"),
)

GLOBALS = (
    (0x10D57FF18, "qword_10D57FF18", "Data pointer adjacent to context-factory registration"),
    (0x10D57FF30, "qword_10D57FF30", "Data pointer adjacent to context-factory registration"),
    (0x10D580228, "qword_10D580228", "UnLua global registration/context structure"),
)

MAX_XREFS = 60
MAX_GENERAL_DECOMP = 6500
MAX_CONSTRUCTOR_DECOMP = 30000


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
            "start": "NONE", "end": "NONE", "size": 0,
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


def decompile(ea, limit):
    try:
        cfunc = ida_hexrays.decompile(ea)
        if cfunc is None:
            return "DECOMPILATION_UNAVAILABLE"
        result = str(cfunc)
        if len(result) > limit:
            return result[:limit] + "\n... DECOMPILATION_TRUNCATED ..."
        return result
    except Exception as exc:
        return "DECOMPILATION_ERROR: %s" % exc


def instruction_context(site, start, end, before=5, after=6):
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
        result.append("%s %s  %s" % ("=>" if ea == site else "  ", fmt_ea(ea), clean_disasm(ea)))
    return result


def xrefs_to(ea):
    result = []
    for xr in idautils.XrefsTo(ea, 0):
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


def append_xrefs(lines, ea):
    xrefs = xrefs_to(ea)
    lines.append("XREF_COUNT=%d" % len(xrefs))
    lines.append("UNIQUE_CALLER_FUNCTIONS=%d" % len(set(item["caller_start"] for item in xrefs)))
    for xr in xrefs[:MAX_XREFS]:
        c = xr["caller"]
        lines.extend([
            "",
            "XREF from=%s type=%d iscode=%d"
            % (fmt_ea(xr["from"]), xr["type"], int(xr["iscode"])),
            "CALLER start=%s end=%s size=0x%X name=%s"
            % (c["start"], c["end"], c["size"], c["name"]),
        ])
        lines.extend(xr["context"])
    if len(xrefs) > MAX_XREFS:
        lines.append("XREFS_OMITTED=%d" % (len(xrefs) - MAX_XREFS))


def append_function(lines, ea, label, purpose):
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
    limit = MAX_CONSTRUCTOR_DECOMP if ea == 0x104CFE570 else MAX_GENERAL_DECOMP
    lines.extend(["", "DECOMPILATION", decompile(info["start_ea"], limit)])


def append_tail_disassembly(lines, ea, instruction_count=80):
    info = func_info(ea)
    if info["start_ea"] is None:
        return
    f = get_func(info["start_ea"])
    addresses = []
    cursor = f.start_ea
    while cursor != idaapi.BADADDR and cursor < f.end_ea:
        addresses.append(cursor)
        nxt = ida_bytes.next_head(cursor, f.end_ea)
        if nxt == idaapi.BADADDR or nxt <= cursor:
            break
        cursor = nxt
    lines.extend([
        "",
        "## FUNCTION TAIL DISASSEMBLY",
        "FUNCTION=" + info["name"],
        "LAST_INSTRUCTIONS=%d" % min(instruction_count, len(addresses)),
    ])
    for ea_i in addresses[-instruction_count:]:
        lines.append("%s  %s" % (fmt_ea(ea_i), clean_disasm(ea_i)))


def append_vtable(lines):
    lines.extend([
        "",
        "## CONFIRMED OWNER VTABLE BOUNDARY",
        "VTABLE=" + fmt_ea(OWNER_VTABLE),
        "METHOD_COUNT=%d" % OWNER_VTABLE_METHOD_COUNT,
        "NOTE=Only the nine entries at indices 0..8 are treated as methods; following qwords are not assumed to be vtable entries.",
    ])
    for index in range(OWNER_VTABLE_METHOD_COUNT):
        slot_ea = OWNER_VTABLE + index * 8
        if not ida_bytes.is_loaded(slot_ea):
            lines.append("SLOT index=%d ea=%s UNLOADED" % (index, fmt_ea(slot_ea)))
            continue
        value = int(ida_bytes.get_qword(slot_ea))
        info = func_info(value) if value else None
        lines.append(
            "SLOT index=%d byte_offset=0x%X ea=%s value=%s target=%s range=%s..%s"
            % (
                index, index * 8, fmt_ea(slot_ea), fmt_ea(value),
                info["name"] if info and info["start_ea"] is not None else "NON_FUNCTION_OR_NULL",
                info["start"] if info else "NONE",
                info["end"] if info else "NONE",
            )
        )


def append_global(lines, ea, label, purpose):
    loaded = bool(ida_bytes.is_loaded(ea))
    value = int(ida_bytes.get_qword(ea)) if loaded else None
    lines.extend([
        "",
        "## GLOBAL " + label,
        "EA=" + fmt_ea(ea),
        "PURPOSE=" + purpose,
        "LOADED=%d VALUE=%s" % (int(loaded), fmt_ea(value) if value is not None else "UNAVAILABLE"),
    ])
    append_xrefs(lines, ea)


def main():
    os.makedirs(REPORT_DIR, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = os.path.join(
        REPORT_DIR,
        "IDA_LuaVmOwnerAllocatorAndLifetime_%s.txt" % stamp,
    )

    lines = [
        "SILVER PALACE LUA VM OWNER ALLOCATOR AND LIFETIME TRACE",
        "MODE=READ_ONLY_STATIC_IDA_DATABASE",
        "TIMESTAMP=" + datetime.datetime.now().astimezone().isoformat(),
        "PURPOSE=Resolve the allocator callback, constructor return semantics, owner destruction, and adjacent factory dispatch methods.",
        "",
        "INPUT_PATH=" + str(ida_nalt.get_input_file_path()),
        "IDA_VERSION=" + str(idaapi.get_kernel_version()),
        "IDA_IMAGEBASE=" + fmt_ea(ida_nalt.get_imagebase()),
        "OWNER_VTABLE=" + fmt_ea(OWNER_VTABLE),
        "OWNER_VTABLE_METHOD_COUNT=%d" % OWNER_VTABLE_METHOD_COUNT,
        "IDB_MODIFIED=NO",
        "PROCESS_ATTACHED=NO",
        "LIVE_MEMORY_READ=NO",
        "LUA_API_CALLED=NO",
        "",
    ]

    for ea, label, purpose in FUNCTIONS:
        append_function(lines, ea, label, purpose)

    append_tail_disassembly(lines, 0x104CFE570, 100)
    append_vtable(lines)

    for ea, label, purpose in GLOBALS:
        append_global(lines, ea, label, purpose)

    lines.extend([
        "",
        "## SUMMARY",
        "FUNCTION_TARGETS=%d" % len(FUNCTIONS),
        "GLOBAL_TARGETS=%d" % len(GLOBALS),
        "OWNER_VTABLE_METHOD_COUNT=%d" % OWNER_VTABLE_METHOD_COUNT,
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
    print("=== LUA VM OWNER ALLOCATOR / LIFETIME TRACE ===")
    print("REPORT_TXT=%s" % report_path)
    print("OWNER_VTABLE=%s METHOD_COUNT=%d" % (fmt_ea(OWNER_VTABLE), OWNER_VTABLE_METHOD_COUNT))
    print("IDB_MODIFIED=NO")
    print("PROCESS_ATTACHED=NO")
    print("LIVE_MEMORY_READ=NO")
    print("LUA_API_CALLED=NO")
    print("RUN_STATUS=PASS")
    print("=== TRACE COMPLETE ===")
    ida_kernwin.msg("Lua VM owner allocator/lifetime trace saved: %s\n" % report_path)


try:
    main()
except Exception:
    print("LUA_VM_OWNER_ALLOCATOR_LIFETIME_FAILED")
    traceback.print_exc()
    raise
