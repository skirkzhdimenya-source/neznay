# IDA Pro 9.4 / IDAPython 3
# Static-only trace of the UnLua LuaState-owner registry and allocator internals.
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

REGISTRY_GLOBAL = 0x10D580228
OWNER_VTABLE = 0x10BDCE858
OWNER_VTABLE_METHOD_COUNT = 9

FUNCTIONS = (
    (0x104D7DE20, "sub_104D7DE20", "Constructor-side registration of Lua state and owner"),
    (0x104D7E678, "sub_104D7E678", "Destructor-side removal of Lua state from registry"),
    (0x104D10164, "sub_104D10164", "Registry-dependent helper called during Lua script/object binding"),
    (0x104D02AD0, "sub_104D02AD0", "Lua allocator callback returned by owner vtable slot 8"),
    (0x100FF3C8C, "sub_100FF3C8C", "Underlying reallocation path used by the Lua allocator"),
    (0x100FEB818, "sub_100FEB818", "Underlying allocation path used by the Lua allocator"),
    (0x104D0026C, "sub_104D0026C", "Full Lua owner destructor including lua_close and registry removal"),
    (0x104D009AC, "sub_104D009AC", "Lua environment/object script binding helper"),
)

MAX_XREFS = 70
MAX_GENERAL_DECOMP = 14000
MAX_DESTRUCTOR_DECOMP = 26000
MAX_CALL_CONTEXT = 10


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


def instruction_context(site, start, end, before=MAX_CALL_CONTEXT, after=MAX_CALL_CONTEXT):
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
    limit = MAX_DESTRUCTOR_DECOMP if ea == 0x104D0026C else MAX_GENERAL_DECOMP
    lines.extend(["", "DECOMPILATION", decompile(info["start_ea"], limit)])


def append_call_sites(lines, containing_function, target, label):
    f = get_func(containing_function)
    lines.extend([
        "",
        "## DIRECT CALL SITES " + label,
        "CONTAINER=%s TARGET=%s" % (fmt_ea(containing_function), fmt_ea(target)),
    ])
    if f is None:
        lines.append("CONTAINER_FUNCTION_NOT_FOUND")
        return

    sites = []
    ea = f.start_ea
    while ea != idaapi.BADADDR and ea < f.end_ea:
        mnem = (idc.print_insn_mnem(ea) or "").upper()
        if mnem in ("BL", "B") and idc.get_operand_value(ea, 0) == target:
            sites.append(ea)
        nxt = ida_bytes.next_head(ea, f.end_ea)
        if nxt == idaapi.BADADDR or nxt <= ea:
            break
        ea = nxt

    lines.append("SITE_COUNT=%d" % len(sites))
    for site in sites:
        lines.append("")
        lines.extend(instruction_context(site, f.start_ea, f.end_ea, 12, 12))


def append_global(lines):
    loaded = bool(ida_bytes.is_loaded(REGISTRY_GLOBAL))
    value = int(ida_bytes.get_qword(REGISTRY_GLOBAL)) if loaded else None
    lines.extend([
        "",
        "## REGISTRY GLOBAL",
        "EA=" + fmt_ea(REGISTRY_GLOBAL),
        "LOADED=%d VALUE=%s" % (int(loaded), fmt_ea(value) if value is not None else "UNAVAILABLE"),
        "OWNER_VTABLE=" + fmt_ea(OWNER_VTABLE),
        "OWNER_VTABLE_METHOD_COUNT=%d" % OWNER_VTABLE_METHOD_COUNT,
    ])
    append_xrefs(lines, REGISTRY_GLOBAL)


def main():
    os.makedirs(REPORT_DIR, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = os.path.join(
        REPORT_DIR,
        "IDA_LuaStateOwnerRegistryAndAllocator_%s.txt" % stamp,
    )

    lines = [
        "SILVER PALACE LUA STATE OWNER REGISTRY AND ALLOCATOR TRACE",
        "MODE=READ_ONLY_STATIC_IDA_DATABASE",
        "TIMESTAMP=" + datetime.datetime.now().astimezone().isoformat(),
        "PURPOSE=Resolve the LuaState-to-owner registration lifecycle and inspect the allocator implementation.",
        "",
        "INPUT_PATH=" + str(ida_nalt.get_input_file_path()),
        "IDA_VERSION=" + str(idaapi.get_kernel_version()),
        "IDA_IMAGEBASE=" + fmt_ea(ida_nalt.get_imagebase()),
        "REGISTRY_GLOBAL=" + fmt_ea(REGISTRY_GLOBAL),
        "OWNER_VTABLE=" + fmt_ea(OWNER_VTABLE),
        "IDB_MODIFIED=NO",
        "PROCESS_ATTACHED=NO",
        "LIVE_MEMORY_READ=NO",
        "LUA_API_CALLED=NO",
        "",
    ]

    for ea, label, purpose in FUNCTIONS:
        append_function(lines, ea, label, purpose)

    append_call_sites(
        lines, 0x104CFE570, 0x104D7DE20,
        "constructor -> registry add",
    )
    append_call_sites(
        lines, 0x104D0026C, 0x104D7E678,
        "destructor -> registry remove",
    )
    append_global(lines)

    lines.extend([
        "",
        "## SUMMARY",
        "FUNCTION_TARGETS=%d" % len(FUNCTIONS),
        "REGISTRY_GLOBAL=" + fmt_ea(REGISTRY_GLOBAL),
        "OWNER_VTABLE_METHOD_COUNT=%d" % OWNER_VTABLE_METHOD_COUNT,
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
    print("=== LUA STATE OWNER REGISTRY / ALLOCATOR TRACE ===")
    print("REPORT_TXT=%s" % report_path)
    print("REGISTRY_GLOBAL=%s" % fmt_ea(REGISTRY_GLOBAL))
    print("FUNCTION_TARGETS=%d" % len(FUNCTIONS))
    print("IDB_MODIFIED=NO")
    print("PROCESS_ATTACHED=NO")
    print("LIVE_MEMORY_READ=NO")
    print("LUA_API_CALLED=NO")
    print("RUN_STATUS=PASS")
    print("=== TRACE COMPLETE ===")
    ida_kernwin.msg("Lua state owner registry/allocator trace saved: %s\n" % report_path)


try:
    main()
except Exception:
    print("LUA_STATE_OWNER_REGISTRY_ALLOCATOR_FAILED")
    traceback.print_exc()
    raise
