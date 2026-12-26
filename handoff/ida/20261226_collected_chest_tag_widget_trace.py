# IDA Pro 9.4 / IDAPython 3
# Focused read-only trace for per-tag map widget ownership and opacity.
# No debugger, live process reads, IDB writes, renames, patches, or game writes.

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

TARGET_FUNCTIONS = (
    (0x106B7E3F4, "SMapTagPanel_init", "Native SMapTagPanel construction and setup"),
    (0x106B7E8E8, "SMapTagPanel_init_helper", "SMapTagPanel initialization helper"),
    (0x106B815E0, "SMapTagPanel_init_helper_2", "SMapTagPanel initialization helper"),
    (0x106BAD950, "UMapTagPanel_register", "Registers UMapTagPanel callbacks"),
    (0x106BADAA0, "UMapTagPanel_bind_add", "Binds AddTagChildWidget"),
    (0x106BADBDC, "UMapTagPanel_bind_remove", "Binds RemoveTagChildWidget"),
    (0x106BADD18, "UMapTagPanel_bind_pool_size", "Binds SetSlotPoolNum"),
    (0x106B7D030, "SMapTagPanel_AddTagChildWidget", "Native callback for adding a map-tag widget"),
    (0x106B7D6B0, "SMapTagPanel_RemoveTagChildWidget", "Native callback for removing a map-tag widget"),
    (0x106B7D808, "SMapTagPanel_SetSlotPoolNum", "Native callback for map-tag widget slot-pool size"),
    (0x106B80AC8, "MapTagPanelSlot_register", "Registers MapTagPanelSlot reflected type"),
    (0x106B80C34, "MapTagPanelSlot_getter_1", "MapTagPanelSlot reflected helper"),
    (0x106B80C84, "MapTagPanelSlot_getter_2", "MapTagPanelSlot reflected helper"),
)

EXACT_STRINGS = (
    "SMapTagPanel",
    "UMapTagPanel",
    "MapTagPanelSlot",
    "AddTagChildWidget",
    "RemoveTagChildWidget",
    "SetSlotPoolNum",
    "SetRenderOpacity",
    "SetImageColorAndOpacity",
    "SetColorAndOpacity",
    "RenderOpacity",
)

MAX_XREFS = 80
MAX_CALLS = 160
MAX_STRING_XREFS = 50
MAX_DECOMP_CHARS = 18000
MAX_CONTEXT_BEFORE = 8
MAX_CONTEXT_AFTER = 10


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


def collect_refs(ea, code_only=False):
    refs = []
    iterators = []
    try:
        iterators.append(("CODE", list(idautils.CodeRefsTo(ea, False))))
    except Exception:
        pass
    if not code_only:
        try:
            iterators.append(("DATA", list(idautils.DataRefsTo(ea))))
        except Exception:
            pass
    seen = set()
    for ref_kind, values in iterators:
        for frm in values:
            frm = int(frm)
            if (ref_kind, frm) in seen:
                continue
            seen.add((ref_kind, frm))
            f = get_func(frm)
            refs.append({
                "kind": ref_kind,
                "from": frm,
                "func": func_info(f.start_ea if f else frm),
                "func_start": int(f.start_ea) if f else frm,
                "context": instruction_context(frm, f.start_ea, f.end_ea, 5, 6) if f else [
                    "=> %s  %s" % (fmt_ea(frm), clean_disasm(frm))
                ],
            })
    refs.sort(key=lambda x: (x["func_start"], x["from"], x["kind"]))
    return refs


def append_refs(lines, ea):
    refs = collect_refs(ea)
    lines.append("REFERENCES=%d" % len(refs))
    for ref in refs[:MAX_XREFS]:
        f = ref["func"]
        lines.append(
            "REF kind=%s from=%s owner=%s owner_name=%s" % (
                ref["kind"], fmt_ea(ref["from"]), f["start"], f["name"]
            )
        )
        lines.extend(ref["context"])
    if len(refs) > MAX_XREFS:
        lines.append("REFERENCES_OMITTED=%d" % (len(refs) - MAX_XREFS))


def append_function(lines, ea, label, purpose):
    info = func_info(ea)
    lines.extend([
        "",
        "=" * 100,
        "FUNCTION %s (%s)" % (label, fmt_ea(ea)),
        "PURPOSE=" + purpose,
        "START=%s END=%s SIZE=0x%X NAME=%s" % (
            info["start"], info["end"], info["size"], info["name"]
        ),
    ])
    if info["start_ea"] is None:
        lines.append("FUNCTION_NOT_FOUND")
        return

    append_refs(lines, info["start_ea"])
    lines.extend(["", "HEX-RAYS", decompile(info["start_ea"])])

    f = get_func(info["start_ea"])
    if f is None:
        return

    calls = []
    ea2 = f.start_ea
    while ea2 != idaapi.BADADDR and ea2 < f.end_ea:
        mnem = (idc.print_insn_mnem(ea2) or "").upper()
        if mnem in ("BL", "B"):
            target = idc.get_operand_value(ea2, 0)
            target_info = func_info(target)
            calls.append((ea2, target, target_info["name"], target_info["start"]))
        nxt = ida_bytes.next_head(ea2, f.end_ea)
        if nxt == idaapi.BADADDR or nxt <= ea2:
            break
        ea2 = nxt

    lines.append("")
    lines.append("DIRECT_CALLS=%d" % len(calls))
    for site, target, target_name, target_start in calls[:MAX_CALLS]:
        lines.append(
            "CALL site=%s target=%s name=%s function=%s" % (
                fmt_ea(site), fmt_ea(target), target_name, target_start
            )
        )
        if target_start != "NONE":
            lines.extend(instruction_context(site, f.start_ea, f.end_ea, 3, 4))
    if len(calls) > MAX_CALLS:
        lines.append("CALLS_OMITTED=%d" % (len(calls) - MAX_CALLS))


def collect_exact_strings():
    matches = []
    wanted = tuple(value.casefold() for value in EXACT_STRINGS)
    for item in idautils.Strings():
        try:
            value = str(item)
            folded = value.casefold()
            if any(term in folded for term in wanted):
                matches.append((int(item.ea), int(item.length), value))
        except Exception:
            continue
    matches.sort(key=lambda x: x[0])
    return matches


def append_string(lines, ea, length, value):
    refs = collect_refs(ea)
    lines.extend([
        "",
        "STRING ea=%s length=%d value=%s" % (
            fmt_ea(ea), length, value.replace("\n", "\\n").replace("\r", "\\r")
        ),
        "STRING_REFERENCES=%d" % len(refs),
    ])
    for ref in refs[:MAX_STRING_XREFS]:
        f = ref["func"]
        lines.append(
            "STRING_REF kind=%s from=%s owner=%s owner_name=%s" % (
                ref["kind"], fmt_ea(ref["from"]), f["start"], f["name"]
            )
        )
        lines.extend(ref["context"])
    if len(refs) > MAX_STRING_XREFS:
        lines.append("STRING_REFERENCES_OMITTED=%d" % (len(refs) - MAX_STRING_XREFS))


def main():
    os.makedirs(REPORT_DIR, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = os.path.join(
        REPORT_DIR,
        "IDA_CollectedChestTagWidgetTrace_%s.txt" % stamp,
    )

    lines = [
        "SILVER PALACE COLLECTED CHEST TAG WIDGET / OPACITY TRACE",
        "MODE=READ_ONLY_STATIC_IDA_DATABASE",
        "TIMESTAMP=" + datetime.datetime.now().astimezone().isoformat(),
        "PURPOSE=Resolve SMapTagPanel add/remove callback ABI, widget ownership, slot-pool behavior, and opacity API call sites for per-tag ghost markers.",
        "",
        "INPUT_PATH=" + str(ida_nalt.get_input_file_path()),
        "IDA_VERSION=" + str(idaapi.get_kernel_version()),
        "IDA_IMAGEBASE=" + fmt_ea(ida_nalt.get_imagebase()),
        "NO_DEBUGGER=YES",
        "PROCESS_ATTACHED=NO",
        "LIVE_MEMORY_READ=NO",
        "IDB_MODIFIED=NO",
        "RENAMES_OR_PATCHES=NO",
        "",
    ]

    strings = collect_exact_strings()
    lines.extend(["## EXACT MAP TAG / OPACITY STRINGS", ""])
    lines.append("MATCHED_STRINGS=%d" % len(strings))
    for ea, length, value in strings:
        append_string(lines, ea, length, value)

    lines.extend(["", "## TARGET FUNCTIONS", ""])
    lines.append("TARGET_FUNCTIONS=%d" % len(TARGET_FUNCTIONS))
    for ea, label, purpose in TARGET_FUNCTIONS:
        append_function(lines, ea, label, purpose)

    lines.extend([
        "",
        "## SUMMARY",
        "MATCHED_STRINGS=%d" % len(strings),
        "TARGET_FUNCTIONS=%d" % len(TARGET_FUNCTIONS),
        "NO_DEBUGGER=YES",
        "PROCESS_ATTACHED=NO",
        "LIVE_MEMORY_READ=NO",
        "IDB_MODIFIED=NO",
        "RENAMES_OR_PATCHES=NO",
        "RUN_STATUS=PASS",
        "",
    ])

    with open(report_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))

    print("")
    print("=== COLLECTED CHEST TAG WIDGET TRACE ===")
    print("REPORT_TXT=%s" % report_path)
    print("MATCHED_STRINGS=%d" % len(strings))
    print("TARGET_FUNCTIONS=%d" % len(TARGET_FUNCTIONS))
    print("RUN_STATUS=PASS")
    print("=== TRACE COMPLETE ===")
    ida_kernwin.msg("Collected chest tag widget trace saved: %s\n" % report_path)


try:
    main()
except Exception:
    print("COLLECTED_CHEST_TAG_WIDGET_TRACE_FAILED")
    traceback.print_exc()
    raise
