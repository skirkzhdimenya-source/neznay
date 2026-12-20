#!/usr/bin/env python3
import collections
import datetime
import plistlib
import subprocess
import traceback
from pathlib import Path

import ida_funcs
import ida_nalt
import ida_ua
import idautils
import idc

EXPECTED_IMAGEBASE = 0x100000000
TIMESTAMP = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
OUTPUT = Path(f"/tmp/SilverPalace_Reflection_Anchors_IDA_{TIMESTAMP}.txt")
STRING_NEEDLES = (
    "fproperty", "ffield", "ustruct", "uclass", "ufunction",
    "childproperties", "propertylink", "property_link",
    "fobjectproperty", "fstructproperty", "farrayproperty",
    "fmapproperty", "fsetproperty", "fbyteproperty", "fenumproperty",
    "offset_internal", "elementsize", "arraydim",
    "containerptrtovalueptr", "findfproperty", "castfield",
    "getoffset_forinternal", "propertyflags", "fnameref",
)
NAME_NEEDLES = (
    "fproperty", "ffield", "ustruct", "uclass", "ufunction",
    "childproperties", "propertylink", "findfproperty", "castfield",
    "offset_internal", "elementsize", "arraydim",
    "uobject", "namepool", "engine_field",
)
CP23_CANDIDATE_EAS = (
    0x108A6B280, 0x10849CE80, 0x10153FC50, 0x1058FA2AC, 0x101ADADB0,
    0x1015B6634, 0x103372714, 0x102D1A2F0, 0x1015730F0, 0x102776FF4,
)
MAX_STRING_ROWS = 500
MAX_XREFS_PER_STRING = 8
MAX_ANCHOR_FUNCTIONS = 100
MAX_NAME_ROWS = 300
MAX_INSN_WINDOWS_PER_FUNCTION = 10
WINDOW_BEFORE = 8
WINDOW_AFTER = 10
CALL_LIMIT = 40
MAX_PSEUDOCODE_CHARS = 14000
MAX_DECOMPILES = 35
CALL_MNEMONICS = {"BL", "BLR", "BLRAA", "BLRAB", "BLRAAZ", "BLRABZ"}
TAIL_MNEMONICS = {"B", "BR"}

REPORT = [
    "SILVER PALACE UNREAL REFLECTION ANCHOR IDA PROBE — CP24",
    "=======================================================",
    "Purpose: find UE Reflection-specific string/name anchors and inspect their exact xrefs, functions and call context.",
    "This probe does not repeat the broad CP23 offset scan and does not infer a field member from a displacement alone.",
    "Static IDA database only; no process attach, live-memory read, game write, patch, rename, comment or type mutation.",
    f"ExpectedImageBase=0x{EXPECTED_IMAGEBASE:X}",
]


def add(line=""):
    REPORT.append(str(line))


def safe_name(ea):
    try:
        return idc.get_name(ea) or "<unnamed>"
    except Exception:
        return "<name-error>"


def safe_func_name(ea):
    try:
        return idc.get_func_name(ea) or safe_name(ea)
    except Exception:
        return safe_name(ea)


def safe_disasm(ea):
    try:
        return idc.generate_disasm_line(ea, 0) or "<no-disassembly>"
    except Exception as exc:
        return f"<disassembly-error:{type(exc).__name__}:{exc}>"


def get_function(ea):
    try:
        return ida_funcs.get_func(int(ea))
    except Exception:
        return None


def function_info(ea):
    function = get_function(ea)
    if function is None:
        return None
    start = int(function.start_ea)
    end = int(function.end_ea)
    return {
        "start": start,
        "end": end,
        "name": safe_func_name(start),
        "size": end - start,
    }


def input_identity():
    try:
        input_path = Path(idc.get_input_file_path())
    except Exception as exc:
        add(f"INPUT_PATH_STATUS=ERROR:{type(exc).__name__}:{exc}")
        return
    add(f"INPUT_FILE={input_path}")
    try:
        stat = input_path.stat()
        add(f"INPUT_FILE_SIZE={stat.st_size}")
        add(f"INPUT_FILE_MTIME_NS={stat.st_mtime_ns}")
    except Exception as exc:
        add(f"INPUT_FILE_STAT=ERROR:{type(exc).__name__}:{exc}")

    info_path = input_path.parent / "Info.plist"
    if not info_path.is_file():
        add(f"BUNDLE_INFO_STATUS=NOT_FOUND:{info_path}")
        return
    try:
        with info_path.open("rb") as stream:
            info = plistlib.load(stream)
        add(f"BUNDLE_INFO_PATH={info_path}")
        for key in ("CFBundleIdentifier", "CFBundleName", "CFBundleShortVersionString", "CFBundleVersion"):
            add(f"{key}={info.get(key)!r}")
        add("BUNDLE_INFO_STATUS=READ_ONLY_OK")
    except Exception as exc:
        add(f"BUNDLE_INFO_STATUS=ERROR:{type(exc).__name__}:{exc}")


def string_matches(value):
    lowered = value.lower()
    return [needle for needle in STRING_NEEDLES if needle in lowered]


def name_score(name):
    lowered = name.lower()
    hits = [needle for needle in NAME_NEEDLES if needle in lowered]
    return len(hits), hits


def collect_string_anchors():
    rows = []
    function_counts = collections.Counter()
    function_string_eas = collections.defaultdict(list)
    try:
        for string_item in idautils.Strings():
            try:
                value = str(string_item)
                ea = int(string_item.ea)
            except Exception:
                continue
            hits = string_matches(value)
            if not hits:
                continue
            try:
                xrefs = list(idautils.XrefsTo(ea, 0))
            except Exception as exc:
                rows.append({
                    "ea": ea, "value": value, "hits": hits,
                    "xrefs": [], "error": f"{type(exc).__name__}:{exc}",
                })
                continue
            refs = []
            for xref in xrefs:
                frm = int(xref.frm)
                info = function_info(frm)
                refs.append({
                    "from": frm,
                    "type": int(xref.type),
                    "function": info,
                    "instruction": safe_disasm(frm),
                })
                if info is not None:
                    function_counts[info["start"]] += 1
                    if ea not in function_string_eas[info["start"]]:
                        function_string_eas[info["start"]].append(ea)
            rows.append({
                "ea": ea, "value": value, "hits": hits,
                "xrefs": refs, "error": None,
            })
    except Exception as exc:
        add(f"STRING_ENUM_STATUS=ERROR:{type(exc).__name__}:{exc}")
        return [], {}, {}

    rows.sort(key=lambda row: (len(row["xrefs"]) == 0, -len(row["hits"]), -len(row["xrefs"]), row["ea"]))
    add("STRING_ENUM_STATUS=COMPLETE")
    add(f"STRINGS_MATCHING_REFLECTION_NEEDLES={len(rows)}")
    add(f"STRING_XREF_FUNCTIONS={len(function_counts)}")
    for row in rows[:MAX_STRING_ROWS]:
        add(
            f"STRING_ANCHOR ea=0x{row['ea']:X} hits={row['hits']!r} "
            f"xrefs={len(row['xrefs'])} value={row['value'][:320]!r}"
        )
        if row["error"]:
            add(f"  STRING_XREF_ERROR={row['error']}")
        for ref in row["xrefs"][:MAX_XREFS_PER_STRING]:
            info = ref["function"]
            owner = f"function=0x{info['start']:X}:{info['name']}" if info else "function=<none>"
            add(
                f"  STRING_XREF from=0x{ref['from']:X} type={ref['type']} "
                f"{owner} instruction={ref['instruction']}"
            )
        if len(row["xrefs"]) > MAX_XREFS_PER_STRING:
            add(f"  STRING_XREFS_TRUNCATED shown={MAX_XREFS_PER_STRING} total={len(row['xrefs'])}")
    if len(rows) > MAX_STRING_ROWS:
        add(f"STRING_ANCHORS_TRUNCATED shown={MAX_STRING_ROWS} total={len(rows)}")
    return rows, function_counts, function_string_eas


def collect_named_functions():
    rows = []
    try:
        for ea, name in idautils.Names():
            score, hits = name_score(str(name))
            if score == 0:
                continue
            info = function_info(int(ea))
            if info is None:
                continue
            rows.append((score, int(ea), str(name), hits, info))
    except Exception as exc:
        add(f"NAME_ENUM_STATUS=ERROR:{type(exc).__name__}:{exc}")
    rows.sort(key=lambda row: (-row[0], row[1]))
    add(f"EXISTING_REFLECTION_RELATED_FUNCTION_NAMES={len(rows)}")
    for score, ea, name, hits, info in rows[:MAX_NAME_ROWS]:
        add(
            f"RELATED_FUNCTION_NAME ea=0x{ea:X} name={name!r} score={score} hits={hits!r} "
            f"function_start=0x{info['start']:X} function_name={info['name']!r}"
        )
    if len(rows) > MAX_NAME_ROWS:
        add(f"RELATED_FUNCTION_NAMES_TRUNCATED shown={MAX_NAME_ROWS} total={len(rows)}")
    return rows


def emit_window(function, center_ea, before=WINDOW_BEFORE, after=WINDOW_AFTER):
    start = function["start"]
    end = function["end"]
    heads = list(idautils.Heads(start, end))
    if not heads:
        add("  DISASM_WINDOW=NO_HEADS")
        return
    index = min(range(len(heads)), key=lambda i: abs(heads[i] - center_ea))
    left = max(0, index - before)
    right = min(len(heads), index + after + 1)
    for ea in heads[left:right]:
        marker = "=>" if ea == center_ea else "  "
        add(f"  {marker} 0x{ea:X}: {safe_disasm(ea)}")


def collect_calls(function):
    callers = set()
    callees = set()
    call_sites = []
    try:
        for frm_value in idautils.CodeRefsTo(function["start"], 0):
            frm = int(frm_value)
            mnemonic = (idc.print_insn_mnem(frm) or "").upper()
            if mnemonic not in CALL_MNEMONICS and mnemonic not in TAIL_MNEMONICS:
                continue
            caller = function_info(frm)
            if caller:
                callers.add(caller["start"])
    except Exception as exc:
        add(f"  CALLER_ENUM_ERROR={type(exc).__name__}:{exc}")

    try:
        for ea_value in idautils.FuncItems(function["start"]):
            ea = int(ea_value)
            mnemonic = (idc.print_insn_mnem(ea) or "").upper()
            if mnemonic not in CALL_MNEMONICS:
                continue
            targets = []
            try:
                targets = [int(x) for x in idautils.CodeRefsFrom(ea, 0)]
            except Exception:
                pass
            target_infos = []
            for target in targets:
                target_info = function_info(target)
                if target_info and target_info["start"] not in callees:
                    callees.add(target_info["start"])
                    target_infos.append(target_info)
            call_sites.append((ea, mnemonic, safe_disasm(ea), target_infos))
    except Exception as exc:
        add(f"  CALLEE_ENUM_ERROR={type(exc).__name__}:{exc}")

    add(f"  DIRECT_CALLERS={len(callers)}")
    for ea in sorted(callers)[:CALL_LIMIT]:
        add(f"    CALLER 0x{ea:X} {safe_func_name(ea)}")
    if len(callers) > CALL_LIMIT:
        add(f"    CALLERS_TRUNCATED shown={CALL_LIMIT} total={len(callers)}")
    add(f"  DIRECT_CALLEE_FUNCTIONS={len(callees)}")
    for ea in sorted(callees)[:CALL_LIMIT]:
        add(f"    CALLEE 0x{ea:X} {safe_func_name(ea)}")
    if len(callees) > CALL_LIMIT:
        add(f"    CALLEES_TRUNCATED shown={CALL_LIMIT} total={len(callees)}")
    for ea, mnemonic, disasm, infos in call_sites[:CALL_LIMIT]:
        target_text = ",".join(f"0x{x['start']:X}:{x['name']}" for x in infos) or "<indirect-or-unresolved>"
        add(f"  CALL_SITE ea=0x{ea:X} mnemonic={mnemonic} instruction={disasm} targets={target_text}")


def emit_offset_sites(function):
    selected = []
    for ea_value in idautils.FuncItems(function["start"]):
        ea = int(ea_value)
        insn = ida_ua.insn_t()
        try:
            if int(ida_ua.decode_insn(insn, ea)) <= 0:
                continue
        except Exception:
            continue
        mnemonic = (idc.print_insn_mnem(ea) or "").upper()
        for index in range(8):
            try:
                op = insn.ops[index]
                if int(op.type) == int(ida_ua.o_void):
                    break
                if int(op.type) != int(ida_ua.o_displ):
                    continue
                displacement = int(op.addr)
            except Exception:
                continue
            if displacement in (0x30, 0x38, 0x40, 0x44, 0x48, 0x50, 0x58, 0x60, 0x68, 0x70, 0x78, 0x80, 0x88):
                selected.append((ea, mnemonic, displacement, index))
    add(f"  EXACT_REFLECTION_CANDIDATE_DISPLACEMENTS={len(selected)}")
    windows = []
    for row in selected:
        ea = row[0]
        if any(abs(ea - previous[0]) <= 0x30 for previous in windows):
            continue
        windows.append(row)
        if len(windows) >= MAX_INSN_WINDOWS_PER_FUNCTION:
            break
    for ea, mnemonic, displacement, operand_index in windows:
        add(f"  OFFSET_SITE ea=0x{ea:X} mnemonic={mnemonic} offset=+0x{displacement:X} operand={operand_index}")
        emit_window(function, ea, before=4, after=6)


def decompile_function(function, enabled):
    if not enabled:
        return
    try:
        import ida_hexrays
        if not ida_hexrays.init_hexrays_plugin():
            add("  DECOMPILER_STATUS=UNAVAILABLE")
            return
        cfunc = ida_hexrays.decompile(function["start"])
        if cfunc is None:
            add("  DECOMPILER_STATUS=NO_PSEUDOCODE")
            return
        pseudocode = str(cfunc)
        add("  DECOMPILER_STATUS=OK")
        add("  PSEUDOCODE_BEGIN")
        clipped = pseudocode[:MAX_PSEUDOCODE_CHARS]
        for line in clipped.splitlines():
            add("    " + line)
        if len(pseudocode) > MAX_PSEUDOCODE_CHARS:
            add(f"  PSEUDOCODE_TRUNCATED total_chars={len(pseudocode)} shown={MAX_PSEUDOCODE_CHARS}")
        add("  PSEUDOCODE_END")
    except Exception as exc:
        add(f"  DECOMPILER_STATUS=ERROR:{type(exc).__name__}:{exc}")


def inspect_function(function, reason, string_eas=(), do_decompile=False):
    add("")
    add(
        f"FUNCTION_INSPECTION reason={reason} start=0x{function['start']:X} end=0x{function['end']:X} "
        f"size=0x{function['size']:X} name={function['name']!r}"
    )
    try:
        add(f"  FUNCTION_COMMENT={idc.get_func_cmt(function['start'], False)!r}")
        add(f"  REPEATABLE_COMMENT={idc.get_func_cmt(function['start'], True)!r}")
    except Exception:
        pass
    emit_offset_sites(function)
    for string_ea in list(string_eas)[:8]:
        xrefs = []
        try:
            xrefs = [int(x.frm) for x in idautils.XrefsTo(int(string_ea), 0)]
        except Exception:
            pass
        for xref_ea in [x for x in xrefs if function["start"] <= x < function["end"]][:4]:
            add(f"  STRING_XREF_CONTEXT string_ea=0x{string_ea:X} xref_ea=0x{xref_ea:X}")
            emit_window(function, xref_ea, before=6, after=8)
    collect_calls(function)
    decompile_function(function, do_decompile)


def run():
    imagebase = int(ida_nalt.get_imagebase())
    add(f"ActualImageBase=0x{imagebase:X}")
    if imagebase != EXPECTED_IMAGEBASE:
        raise RuntimeError(f"Unexpected image base 0x{imagebase:X}; refusing all address-based inspection")
    input_identity()

    string_rows, string_function_counts, function_string_eas = collect_string_anchors()
    name_rows = collect_named_functions()

    selected = {}
    for start, count in string_function_counts.items():
        info = function_info(start)
        if info:
            selected[start] = {
                "function": info,
                "reason": f"STRING_XREFS={count}",
                "score": count * 100,
            }
    for score, ea, name, hits, info in name_rows:
        row = selected.setdefault(info["start"], {"function": info, "reason": "EXISTING_NAME", "score": 0})
        row["score"] += score * 20
        row["reason"] += f"+NAME:{name}"
    for ea in CP23_CANDIDATE_EAS:
        info = function_info(ea)
        if info:
            row = selected.setdefault(info["start"], {"function": info, "reason": "CP23_TRIAGE_ONLY", "score": 0})
            row["reason"] += f"+CP23:0x{ea:X}"

    ordered = sorted(selected.values(), key=lambda row: (-row["score"], row["function"]["start"]))
    add("")
    add(f"SELECTED_FUNCTIONS_FOR_CONTEXT={len(ordered)}")
    add(f"CP23_CANDIDATE_EAS_PRESENT={sum(1 for ea in CP23_CANDIDATE_EAS if function_info(ea))}/{len(CP23_CANDIDATE_EAS)}")
    for index, row in enumerate(ordered[:MAX_ANCHOR_FUNCTIONS]):
        info = row["function"]
        inspect_function(
            info,
            row["reason"],
            function_string_eas.get(info["start"], ()),
            do_decompile=(index < MAX_DECOMPILES),
        )
    if len(ordered) > MAX_ANCHOR_FUNCTIONS:
        add(f"FUNCTION_INSPECTIONS_TRUNCATED shown={MAX_ANCHOR_FUNCTIONS} total={len(ordered)}")

    add("")
    add("SUMMARY")
    add(f"ReflectionStringAnchors={len(string_rows)}")
    add(f"FunctionsReferencedByReflectionStrings={len(string_function_counts)}")
    add(f"ExistingRelatedFunctionNames={len(name_rows)}")
    add(f"FunctionsInspected={min(len(ordered), MAX_ANCHOR_FUNCTIONS)}")
    add("IDB_MODIFIED=NO")
    add("FUNCTION_RENAMES=0")
    add("COMMENTS_ADDED=0")
    add("BYTES_PATCHED=0")
    add("TYPE_INFO_CHANGED=NO")
    add("PROCESS_ATTACHED=NO")
    add("LIVE_MEMORY_READ=NO")
    add("GAME_MEMORY_WRITTEN=NO")
    add("FPropertyLayoutValidated=NO")
    add("REFLECTION_ANCHOR_STATUS=READ_ONLY_STATIC_IDA_SCAN_COMPLETE")


def main():
    try:
        run()
    except Exception as exc:
        add("REFLECTION_ANCHOR_STATUS=FAILED")
        add(f"REASON={type(exc).__name__}:{exc}")
        add("TRACEBACK:")
        add(traceback.format_exc().rstrip())
        add("IDB_MODIFIED=NO")
        add("FUNCTION_RENAMES=0")
        add("COMMENTS_ADDED=0")
        add("BYTES_PATCHED=0")
        add("TYPE_INFO_CHANGED=NO")
        add("PROCESS_ATTACHED=NO")
        add("LIVE_MEMORY_READ=NO")
        add("GAME_MEMORY_WRITTEN=NO")
        add("FPropertyLayoutValidated=NO")

    report_text = "\n".join(REPORT) + "\n"
    try:
        OUTPUT.write_text(report_text, encoding="utf-8")
    except Exception as exc:
        report_text += f"\nREPORT_WRITE_ERROR={type(exc).__name__}:{exc}\n"
    print(report_text, end="")
    try:
        result = subprocess.run(
            ["/usr/bin/pbcopy"],
            input=report_text,
            text=True,
            capture_output=True,
            check=False,
        )
        print(f"CLIPBOARD_STATUS=EXIT_{result.returncode}")
    except Exception as exc:
        print(f"CLIPBOARD_STATUS=ERROR_{type(exc).__name__}")


if __name__ == "__main__":
    main()
