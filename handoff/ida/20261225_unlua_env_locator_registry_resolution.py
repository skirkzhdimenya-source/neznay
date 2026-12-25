# IDA Pro 9.4 / IDAPython 3
# Static-only trace of UnLua environment locators and LuaState-owner registry lookup.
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

GLOBALS = (
    (0x10D57FF18, "qword_10D57FF18", "Reflected /Script/UnLua.LuaEnvLocator singleton"),
    (0x10D57FF30, "qword_10D57FF30", "Reflected /Script/UnLua.LuaEnvLocator_ByGameInstance singleton"),
    (0x10D580228, "qword_10D580228", "LuaState-to-owner registry"),
)

FUNCTIONS = (
    (0x104CB02DC, "sub_104CB02DC", "Lazy reflected registration/accessor for LuaEnvLocator"),
    (0x104CB02A8, "sub_104CB02A8", "LuaEnvLocator reflected construction callback"),
    (0x104CB0384, "sub_104CB0384", "Second LuaEnvLocator registration/accessor path"),
    (0x104CB05E4, "sub_104CB05E4", "Lazy reflected registration/accessor for LuaEnvLocator_ByGameInstance"),
    (0x104CB0594, "sub_104CB0594", "LuaEnvLocator_ByGameInstance reflected construction callback"),
    (0x104D16128, "sub_104D16128", "Caller that resolves and stores LuaEnvLocator"),
    (0x104D8A5C8, "sub_104D8A5C8", "Engine/UnLua path consulting LuaEnvLocator"),
    (0x104D7DE20, "sub_104D7DE20", "LuaState-owner registry insertion"),
    (0x104D7E678, "sub_104D7E678", "LuaState-owner registry removal"),
    (0x104D7E07C, "sub_104D7E07C", "Registry free-slot/index allocator helper"),
    (0x104D7E190, "sub_104D7E190", "Registry growth/rehash helper"),
    (0x104D10164, "sub_104D10164", "Lookup-dependent UObject-to-Lua binding helper"),
)

MAX_XREFS = 55
MAX_DECOMP_CHARS = 10000
MAX_CONTEXT_BEFORE = 7
MAX_CONTEXT_AFTER = 7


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


def instruction_context(site, start, end):
    prev = []
    cursor = site
    for _ in range(MAX_CONTEXT_BEFORE):
        ea = ida_bytes.prev_head(cursor, start)
        if ea == idaapi.BADADDR or ea >= cursor or ea < start:
            break
        prev.append(ea)
        cursor = ea
    prev.reverse()

    nxt = []
    cursor = site
    for _ in range(MAX_CONTEXT_AFTER):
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
    refs = xrefs_to(ea)
    lines.append("XREF_COUNT=%d" % len(refs))
    lines.append("UNIQUE_CALLER_FUNCTIONS=%d" % len(set(item["caller_start"] for item in refs)))
    for xr in refs[:MAX_XREFS]:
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
    if len(refs) > MAX_XREFS:
        lines.append("XREFS_OMITTED=%d" % (len(refs) - MAX_XREFS))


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


def append_global(lines, ea, label, purpose):
    loaded = bool(ida_bytes.is_loaded(ea))
    value = int(ida_bytes.get_qword(ea)) if loaded else None
    lines.extend([
        "",
        "## GLOBAL " + label,
        "EA=" + fmt_ea(ea),
        "PURPOSE=" + purpose,
        "LOADED=%d VALUE=%s" % (
            int(loaded), fmt_ea(value) if value is not None else "UNAVAILABLE"
        ),
    ])
    append_xrefs(lines, ea)


def append_direct_calls(lines, function_ea, target_ea, label):
    f = get_func(function_ea)
    lines.extend([
        "",
        "## DIRECT CALL SITES " + label,
        "CONTAINER=%s TARGET=%s" % (fmt_ea(function_ea), fmt_ea(target_ea)),
    ])
    if f is None:
        lines.append("CONTAINER_FUNCTION_NOT_FOUND")
        return

    sites = []
    ea = f.start_ea
    while ea != idaapi.BADADDR and ea < f.end_ea:
        mnem = (idc.print_insn_mnem(ea) or "").upper()
        if mnem in ("BL", "B") and idc.get_operand_value(ea, 0) == target_ea:
            sites.append(ea)
        nxt = ida_bytes.next_head(ea, f.end_ea)
        if nxt == idaapi.BADADDR or nxt <= ea:
            break
        ea = nxt

    lines.append("SITE_COUNT=%d" % len(sites))
    for site in sites:
        lines.append("")
        lines.extend(instruction_context(site, f.start_ea, f.end_ea))


def main():
    os.makedirs(REPORT_DIR, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = os.path.join(
        REPORT_DIR,
        "IDA_UnLuaEnvLocatorAndRegistryResolution_%s.txt" % stamp,
    )

    lines = [
        "SILVER PALACE UNLUA ENVIRONMENT LOCATOR AND REGISTRY RESOLUTION TRACE",
        "MODE=READ_ONLY_STATIC_IDA_DATABASE",
        "TIMESTAMP=" + datetime.datetime.now().astimezone().isoformat(),
        "PURPOSE=Trace default and GameInstance environment locators, registry ownership lookup, and registry growth helpers.",
        "",
        "INPUT_PATH=" + str(ida_nalt.get_input_file_path()),
        "IDA_VERSION=" + str(idaapi.get_kernel_version()),
        "IDA_IMAGEBASE=" + fmt_ea(ida_nalt.get_imagebase()),
        "REGISTRY_GLOBAL=0x10D580228",
        "OWNER_VTABLE=0x10BDCE858",
        "OWNER_VTABLE_METHOD_COUNT=9",
        "IDB_MODIFIED=NO",
        "PROCESS_ATTACHED=NO",
        "LIVE_MEMORY_READ=NO",
        "LUA_API_CALLED=NO",
        "",
    ]

    for ea, label, purpose in FUNCTIONS:
        append_function(lines, ea, label, purpose)

    for ea, label, purpose in GLOBALS:
        append_global(lines, ea, label, purpose)

    append_direct_calls(lines, 0x104CFE570, 0x104D7DE20, "owner constructor registers Lua state")
    append_direct_calls(lines, 0x104D0026C, 0x104D7E678, "owner destructor unregisters Lua state")

    lines.extend([
        "",
        "## SUMMARY",
        "FUNCTION_TARGETS=%d" % len(FUNCTIONS),
        "GLOBAL_TARGETS=%d" % len(GLOBALS),
        "OWNER_VTABLE_METHOD_COUNT=9",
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
    print("=== UNLUA ENV LOCATOR / REGISTRY RESOLUTION TRACE ===")
    print("REPORT_TXT=%s" % report_path)
    print("FUNCTION_TARGETS=%d" % len(FUNCTIONS))
    print("GLOBAL_TARGETS=%d" % len(GLOBALS))
    print("IDB_MODIFIED=NO")
    print("PROCESS_ATTACHED=NO")
    print("LIVE_MEMORY_READ=NO")
    print("LUA_API_CALLED=NO")
    print("RUN_STATUS=PASS")
    print("=== TRACE COMPLETE ===")
    ida_kernwin.msg("UnLua environment locator/registry trace saved: %s\n" % report_path)


try:
    main()
except Exception:
    print("UNLUA_ENV_LOCATOR_REGISTRY_TRACE_FAILED")
    traceback.print_exc()
    raise
