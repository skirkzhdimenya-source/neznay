import datetime
import re
import traceback
from pathlib import Path

import ida_funcs
import ida_name
import ida_nalt
import ida_segment
import idautils
import idc

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

EXPECTED_IMAGEBASE = 0x100000000
OUTPUT_DIR = Path.home() / "SilverPalaceMapInventory" / "ida_map_recon"
STAMP = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
OUTPUT = OUTPUT_DIR / ("IDA_IoStoreConfigBuffer_Population_Trace_" + STAMP + ".txt")

MAX_CALLERS = 140
MAX_DATA_REFS = 140
MAX_INSTRUCTIONS = 700
MAX_PSEUDOCODE_CHARS = 30000

RENAME_DELTA = (
    (
        0x100F87120,
        "String_AppendPathSegment",
        "CONFIRMED",
        "The body appends a UTF-16 segment and inserts '/' when adjacent path strings do not already provide a slash or backslash separator. Used by the IoStore relative-path builder.",
    ),
    (
        0x1011373A0,
        "String_JoinPathSegments",
        "CONFIRMED",
        "The body initializes an output string from the first segment and appends the remaining segments using String_AppendPathSegment. The IoStore caller supplies Cloud and IoStoreOnDemand.ini.",
    ),
    (
        0x10112C7E8,
        "ConfigText_FindSettingValue",
        "CONFIRMED",
        "The body scans a UTF-16 text buffer for a case-normalized setting key, handles quoted text and value delimiters, and copies the matching value to the caller's output buffer.",
    ),
    (
        0x1010C31DC,
        "HYP_Config_GetGlobalTextBuffer",
        "HYPOTHESIS",
        "The function returns the global UTF-16 string object at 0x10D4E04FA after checking guard byte 0x10D4E04F8. If the guard is clear, it calls 0x101071CF0. The object is used as the source text by HYP_Config_QueryStringSetting; the actual population routine remains unresolved.",
    ),
    (
        0x101071CF0,
        "HYP_FatalErrorReporter",
        "HYPOTHESIS",
        "The body passes the literal Fatal error: to the error-formatting helper at 0x1010C3CC0 and then invokes 0x1010C479C. The exact fatal/termination contract of the final callee remains to be confirmed.",
    ),
)

TARGET_FUNCTIONS = (
    (0x1010C3214, "configuration global-text helper adjacent to guarded accessor"),
    (0x1010C3290, "configuration global-text object operation candidate A"),
    (0x1010C3708, "configuration global-text object operation candidate B"),
    (0x1010C4224, "configuration global-text object operation candidate C"),
    (0x1010C4554, "configuration global-text reset or replacement candidate A"),
    (0x1010C4674, "configuration global-text reset or replacement candidate B"),
    (0x1010CB758, "configuration global-text initialization guard helper"),
    (0x1010CB790, "configuration global-text population candidate"),
    (0x1010CBAF0, "configuration global-text object mutation candidate"),
    (0x1010D2D18, "configuration global-text lifecycle helper"),
    (0x1010DF4D0, "FConfigCacheIni initialization wrapper candidate"),
    (0x1010E1194, "post-FConfigCacheIni initialization routine"),
    (0x1010C3CC0, "fatal-error formatting helper"),
    (0x1010C479C, "fatal-error reporting or termination sink"),
    (0x1010C31DC, "guarded global-text accessor"),
    (0x101071CF0, "fatal-error reporter candidate"),
)

DATA_TARGETS = (
    (0x10D4E04F8, "guard byte protecting the global text object"),
    (0x10D4E04FA, "global UTF-16 text object returned by the guarded accessor"),
    (0x10D501384, "static object passed to the fatal-error reporter"),
    (0x10B60DC98, "static descriptor passed with the fatal-error context"),
)

CONTEXT_RANGES = (
    (0x104A3DF48, 0x104A3DFD0, "FConfigCacheIni initialization and IoStoreOnDemand startup sequence"),
    (0x1010C31DC, 0x1010C3214, "guarded global-text accessor and fatal-error branch"),
)

lines = []
discovered_functions = set()


def add(value=""):
    lines.append(str(value))


def clean(value, limit=500):
    value = str(value).replace("\r", " ").replace("\n", " ")
    return value if len(value) <= limit else value[:limit] + "...[TRUNCATED]"


def owner(ea):
    func = ida_funcs.get_func(ea)
    if func is None:
        return None
    start = func.start_ea
    return (start, func.end_ea, idc.get_func_name(start) or ("sub_%X" % start))


def segment_info(ea):
    seg = ida_segment.getseg(ea)
    if seg is None:
        return "SEG=<none>"
    return "SEG=%s RANGE=0x%X-0x%X" % (
        idc.get_segm_name(ea) or "?",
        seg.start_ea,
        seg.end_ea,
    )


def disasm(ea):
    try:
        return clean(idc.generate_disasm_line(ea, 0) or "<no disassembly>", 280)
    except Exception as exc:
        return "DISASM_ERROR=" + clean(exc)


def generic_name(name, ea):
    return bool(re.match(r"^(?:j_)?sub_[0-9A-Fa-f]+$", name or "")) or not name


def apply_rename_delta():
    counts = {
        "RENAMED": 0,
        "ALREADY_CORRECT": 0,
        "COLLISION_PRESERVED": 0,
        "FUNCTION_MISSING": 0,
        "RENAME_FAILED": 0,
        "COMMENTS_ADDED": 0,
        "COMMENTS_PRESENT": 0,
        "COMMENT_FAILED": 0,
    }
    marker = "[Silver Palace IoStore config-buffer trace]"
    add("=" * 104)
    add("INCREMENTAL IDB RENAME DELTA")
    add("RENAME_DELTA_COUNT=%d" % len(RENAME_DELTA))
    for ea, desired, confidence, evidence in RENAME_DELTA:
        func = ida_funcs.get_func(ea)
        if func is None:
            counts["FUNCTION_MISSING"] += 1
            add("FUNCTION_MISSING 0x%X DESIRED=%s" % (ea, desired))
            continue
        start = func.start_ea
        current = idc.get_func_name(start) or ""
        if current == desired:
            status = "ALREADY_CORRECT"
            counts["ALREADY_CORRECT"] += 1
        elif generic_name(current, start):
            try:
                ok = ida_name.set_name(start, desired, ida_name.SN_CHECK)
            except Exception:
                ok = False
            if ok and idc.get_func_name(start) == desired:
                status = "RENAMED"
                counts["RENAMED"] += 1
            else:
                status = "RENAME_FAILED"
                counts["RENAME_FAILED"] += 1
        else:
            status = "COLLISION_PRESERVED"
            counts["COLLISION_PRESERVED"] += 1
        comment = "%s %s | EA=0x%X | %s" % (marker, confidence, start, evidence)
        if status in ("RENAMED", "ALREADY_CORRECT"):
            try:
                existing = idc.get_func_cmt(start, True) or ""
                if marker in existing:
                    counts["COMMENTS_PRESENT"] += 1
                    comment_status = "COMMENT_PRESENT"
                else:
                    combined = (existing.rstrip() + "\n" if existing else "") + comment
                    if idc.set_func_cmt(start, combined, True):
                        counts["COMMENTS_ADDED"] += 1
                        comment_status = "COMMENT_ADDED"
                    else:
                        counts["COMMENT_FAILED"] += 1
                        comment_status = "COMMENT_FAILED"
            except Exception as exc:
                counts["COMMENT_FAILED"] += 1
                comment_status = "COMMENT_ERROR=" + clean(exc, 200)
        else:
            comment_status = "COMMENT_NOT_TOUCHED"
        add("%s 0x%X CURRENT=%s DESIRED=%s CONFIDENCE=%s %s" % (
            status, start, current or "<unnamed>", desired, confidence, comment_status
        ))
    add("RENAME_COUNTS=" + " ".join("%s:%d" % item for item in counts.items()))
    return counts


def dump_code_refs(start):
    try:
        refs = list(idautils.CodeRefsTo(start, False))
    except Exception:
        refs = []
    add("CALLERS=%d" % len(refs))
    for ref in refs[:MAX_CALLERS]:
        func = owner(ref)
        if func:
            add("  FROM 0x%X | FUNC 0x%X-0x%X %s | %s" % (
                ref, func[0], func[1], clean(func[2]), disasm(ref)
            ))
            discovered_functions.add(func[0])
        else:
            add("  FROM 0x%X | %s | %s" % (ref, segment_info(ref), disasm(ref)))
    if len(refs) > MAX_CALLERS:
        add("  CALLERS_TRUNCATED=%d" % (len(refs) - MAX_CALLERS))


def dump_function(ea, label):
    add("=" * 104)
    add("FUNCTION TARGET: " + label)
    add("REQUESTED_EA=0x%X" % ea)
    func = ida_funcs.get_func(ea)
    if func is None:
        add("FUNCTION_NOT_DEFINED")
        add(segment_info(ea))
        add("")
        return
    start, end = func.start_ea, func.end_ea
    name = idc.get_func_name(start) or ("sub_%X" % start)
    add("FUNCTION=0x%X-0x%X | %s | %s" % (
        start, end, clean(name), segment_info(start)
    ))
    discovered_functions.add(start)
    dump_code_refs(start)
    add("DISASSEMBLY")
    count = 0
    direct = {}
    for insn_ea in idautils.FuncItems(start):
        if count >= MAX_INSTRUCTIONS:
            add("  INSTRUCTIONS_TRUNCATED=%d" % MAX_INSTRUCTIONS)
            break
        add("  0x%X  %s" % (insn_ea, disasm(insn_ea)))
        count += 1
        mnemonic = (idc.print_insn_mnem(insn_ea) or "").upper()
        if mnemonic in ("BL", "B"):
            try:
                for target in idautils.CodeRefsFrom(insn_ea, False):
                    target_func = owner(target)
                    key = target_func[0] if target_func else target
                    direct[key] = (target, target_func)
            except Exception:
                pass
    add("DIRECT_BRANCH_CALL_TARGETS=%d" % len(direct))
    for key in sorted(direct):
        target, target_func = direct[key]
        if target_func:
            add("  TARGET 0x%X | FUNC 0x%X-0x%X %s" % (
                target, target_func[0], target_func[1], clean(target_func[2])
            ))
            discovered_functions.add(target_func[0])
        else:
            add("  TARGET 0x%X | %s" % (target, disasm(target)))
    if ida_hexrays is None:
        add("PSEUDOCODE=IDA_HEXRAYS_IMPORT_UNAVAILABLE")
    else:
        add("PSEUDOCODE")
        try:
            if not ida_hexrays.init_hexrays_plugin():
                add("  HEXRAYS_PLUGIN_NOT_INITIALIZED")
            else:
                pseudocode = ida_hexrays.decompile(start)
                if pseudocode is None:
                    add("  DECOMPILE_RETURNED_NONE")
                else:
                    body = str(pseudocode)
                    if len(body) > MAX_PSEUDOCODE_CHARS:
                        body = body[:MAX_PSEUDOCODE_CHARS] + "\n[PSEUDOCODE_TRUNCATED]"
                    add(body)
        except Exception:
            add("  DECOMPILE_ERROR")
            add(traceback.format_exc())
    add("")


def dump_data_target(ea, label):
    add("=" * 104)
    add("DATA TARGET: " + label)
    add("REQUESTED_EA=0x%X | %s | NAME=%s" % (
        ea, segment_info(ea), idc.get_name(ea) or "<unnamed>"
    ))
    try:
        refs = list(idautils.DataRefsTo(ea))
    except Exception:
        refs = []
    add("DATA_REFS_TO=%d" % len(refs))
    for ref in refs[:MAX_DATA_REFS]:
        func = owner(ref)
        if func:
            add("  REF 0x%X | FUNC 0x%X %s | %s" % (
                ref, func[0], clean(func[2]), disasm(ref)
            ))
            discovered_functions.add(func[0])
        else:
            add("  REF 0x%X | %s | %s" % (ref, segment_info(ref), disasm(ref)))
    if len(refs) > MAX_DATA_REFS:
        add("  DATA_REFS_TRUNCATED=%d" % (len(refs) - MAX_DATA_REFS))
    add("")


def dump_context(start_ea, end_ea, label):
    add("=" * 104)
    add("INSTRUCTION CONTEXT: " + label)
    add("RANGE=0x%X-0x%X" % (start_ea, end_ea))
    func = ida_funcs.get_func(start_ea)
    if func is None:
        add("CONTAINING_FUNCTION_NOT_DEFINED")
        add("")
        return
    add("CONTAINING_FUNCTION=0x%X-0x%X | %s" % (
        func.start_ea, func.end_ea,
        idc.get_func_name(func.start_ea) or ("sub_%X" % func.start_ea)
    ))
    for insn_ea in idautils.FuncItems(func.start_ea):
        if start_ea <= insn_ea < end_ea:
            add("  0x%X  %s" % (insn_ea, disasm(insn_ea)))
    add("")


def main():
    add("SILVER PALACE — IOSTORE CONFIG GLOBAL-BUFFER POPULATION TRACE")
    add("===========================================================")
    add("DATABASE=" + clean(idc.get_root_filename(), 500))
    add("IMAGEBASE=0x%X" % ida_nalt.get_imagebase())
    add("READ_ONLY_BINARY=YES")
    add("IDB_RENAMES=INCREMENTAL_DELTA_ONLY")
    add("IDB_COMMENTS=INCREMENTAL_DELTA_ONLY")
    add("BYTE_PATCHES=NO")
    add("PROCESS_ATTACH=NO")
    add("LIVE_MEMORY_READ=NO")
    add("CORE_SCAN=NO")
    add("AES_KEY_BYTES_EXTRACTED=NO")
    add("PURPOSE=Find which routine populates the guarded global text buffer used by Ias.* setting lookups.")
    add("OUTPUT=" + str(OUTPUT))
    add("")
    if ida_nalt.get_imagebase() != EXPECTED_IMAGEBASE:
        add("ABORT: unexpected image base; no analysis performed.")
    elif not OUTPUT_DIR.is_dir():
        add("ABORT: established IDA report directory unavailable: " + str(OUTPUT_DIR))
    else:
        rename_counts = apply_rename_delta()
        add("")
        for ea, label in TARGET_FUNCTIONS:
            dump_function(ea, label)
        for ea, label in DATA_TARGETS:
            dump_data_target(ea, label)
        for start_ea, end_ea, label in CONTEXT_RANGES:
            dump_context(start_ea, end_ea, label)
        add("=" * 104)
        add("SUMMARY")
        add("=" * 104)
        add("TARGET_FUNCTION_COUNT=%d" % len(TARGET_FUNCTIONS))
        add("DATA_TARGET_COUNT=%d" % len(DATA_TARGETS))
        add("CONTEXT_RANGE_COUNT=%d" % len(CONTEXT_RANGES))
        add("DISCOVERED_FUNCTIONS=%d" % len(discovered_functions))
        add("RENAME_DELTA_APPLIED=%d" % rename_counts["RENAMED"])
        add("RENAME_DELTA_ALREADY_CORRECT=%d" % rename_counts["ALREADY_CORRECT"])
        add("RENAME_COLLISIONS_PRESERVED=%d" % rename_counts["COLLISION_PRESERVED"])
        add("NOTE=Only this probe's five new naming entries are considered. No historical manifest entries are reapplied.")
    report = "\n".join(lines) + "\n"
    try:
        with OUTPUT.open("x", encoding="utf-8") as handle:
            handle.write(report)
        print("REPORT_SAVED=" + str(OUTPUT))
        print("REPORT_BYTES=" + str(OUTPUT.stat().st_size))
        print("AES_KEY_BYTES_EXTRACTED=NO")
        print("IDB_RENAMES=INCREMENTAL_DELTA_ONLY")
    except Exception:
        print("REPORT_SAVE_ERROR")
        print(traceback.format_exc())


main()
