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
OUTPUT = OUTPUT_DIR / ("IDA_IoStoreCommandLine_Source_Trace_" + STAMP + ".txt")

MAX_CALLERS = 180
MAX_INSTRUCTIONS = 1400
MAX_PSEUDOCODE_CHARS = 42000
MAX_CONTEXT_INSNS = 18

RENAME_DELTA = (
    (
        0x1010CB790,
        "CommandLine_SetGlobalBuffers",
        "CONFIRMED",
        "Copies the supplied UTF-16 command-line text into the global command-line buffers at 0x10D4E84FA/0x10D4F84FA/0x10D4E04FA/0x10D4F04FA, runs command-line switch processing, and sets guard byte 0x10D4E04F8. Its error path explicitly reports 'Command-line contains an invalid' character and 'Cmdline = {0}'.",
        None,
    ),
    (
        0x1010C31DC,
        "CommandLine_GetGlobalTextBuffer",
        "CONFIRMED",
        "Returns the global UTF-16 command-line text object at 0x10D4E04FA. The guard byte 0x10D4E04F8 is set by CommandLine_SetGlobalBuffers at 0x1010CB790; the getter routes to fatal-error handling if the buffer is requested before initialization.",
        "HYP_Config_GetGlobalTextBuffer",
    ),
)

TARGET_FUNCTIONS = (
    (0x104A3ADC8, "iOS engine startup function that calls CommandLine_SetGlobalBuffers"),
    (0x1014899EC, "second caller family of CommandLine_SetGlobalBuffers"),
    (0x1010CB790, "CommandLine_SetGlobalBuffers implementation"),
    (0x1010CBAF0, "command-line switch/filter-list rebuild helper"),
    (0x1010CBE1C, "command-line switch/filter-list parser"),
    (0x1010F5AB8, "callback used while rebuilding command-line filter strings"),
    (0x101130930, "string transform/append helper used while rebuilding command-line buffers"),
    (0x1010DF4D0, "FConfigCacheIni initialization routine that reads command-line overrides"),
    (0x1023B9E18, "IoStoreOnDemand configuration consumer that queries Ias.* values"),
    (0x10112CCCC, "string-setting query wrapper used by IoStoreOnDemand"),
    (0x10112C7E8, "UTF-16 command-line text key/value parser"),
)

DATA_TARGETS = (
    (0x10D4E04F8, "command-line global-buffer initialization guard"),
    (0x10D4E04FA, "primary global UTF-16 command-line buffer"),
    (0x10D4E84FA, "secondary global UTF-16 command-line buffer"),
    (0x10D4F04FA, "third global UTF-16 command-line buffer"),
    (0x10D4F84FA, "fourth global UTF-16 command-line buffer"),
)

COMMANDLINE_SET_CALLS = (
    0x104A3AE88,
    0x104A3AEE8,
    0x104A3B138,
    0x104A3BCD4,
    0x104A3BD18,
    0x101489A14,
    0x101489D68,
)

CONTEXT_RANGES = (
    (0x104A3AE50, 0x104A3AF18, "first startup command-line initialization call"),
    (0x104A3B100, 0x104A3B170, "startup command-line initialization call with alternate source"),
    (0x104A3BC90, 0x104A3BD58, "later startup command-line initialization calls"),
    (0x1014899EC, 0x101489E8C, "second CommandLine_SetGlobalBuffers caller"),
    (0x1023B9E18, 0x1023BA0D0, "IoStoreOnDemand Ias.* queries and Cloud config file handling"),
)

lines = []
discovered = set()


def add(value=""):
    lines.append(str(value))


def clean(value, limit=500):
    value = str(value).replace("\r", " ").replace("\n", " ")
    return value if len(value) <= limit else value[:limit] + "...[TRUNCATED]"


def owner(ea):
    f = ida_funcs.get_func(ea)
    if f is None:
        return None
    return (f.start_ea, f.end_ea, idc.get_func_name(f.start_ea) or ("sub_%X" % f.start_ea))


def seginfo(ea):
    s = ida_segment.getseg(ea)
    if s is None:
        return "SEG=<none>"
    return "SEG=%s RANGE=0x%X-0x%X" % (idc.get_segm_name(ea) or "?", s.start_ea, s.end_ea)


def disasm(ea):
    try:
        return clean(idc.generate_disasm_line(ea, 0) or "<no disassembly>", 340)
    except Exception as exc:
        return "DISASM_ERROR=" + clean(exc, 200)


def apply_rename_delta():
    counts = {
        "RENAMED": 0,
        "ALREADY_CORRECT": 0,
        "CORRECTED_OWN_HYPOTHESIS": 0,
        "COLLISION_PRESERVED": 0,
        "FUNCTION_MISSING": 0,
        "RENAME_FAILED": 0,
        "COMMENTS_ADDED": 0,
        "COMMENTS_UPDATED": 0,
        "COMMENTS_PRESENT": 0,
        "COMMENT_FAILED": 0,
    }
    marker = "[Silver Palace IoStore command-line source trace]"
    add("=" * 104)
    add("INCREMENTAL IDB RENAME DELTA")
    add("RENAME_DELTA_COUNT=%d" % len(RENAME_DELTA))
    for ea, desired, confidence, evidence, expected_old in RENAME_DELTA:
        f = ida_funcs.get_func(ea)
        if f is None:
            counts["FUNCTION_MISSING"] += 1
            add("FUNCTION_MISSING 0x%X DESIRED=%s" % (ea, desired))
            continue
        start = f.start_ea
        current = idc.get_func_name(start) or ""
        status = ""
        if current == desired:
            status = "ALREADY_CORRECT"
            counts["ALREADY_CORRECT"] += 1
        elif expected_old and current == expected_old:
            if ida_name.set_name(start, desired, ida_name.SN_CHECK) and idc.get_func_name(start) == desired:
                status = "CORRECTED_OWN_HYPOTHESIS"
                counts["CORRECTED_OWN_HYPOTHESIS"] += 1
            else:
                status = "RENAME_FAILED"
                counts["RENAME_FAILED"] += 1
        elif re.match(r"^(?:j_)?sub_[0-9A-Fa-f]+$", current) or not current:
            if ida_name.set_name(start, desired, ida_name.SN_CHECK) and idc.get_func_name(start) == desired:
                status = "RENAMED"
                counts["RENAMED"] += 1
            else:
                status = "RENAME_FAILED"
                counts["RENAME_FAILED"] += 1
        else:
            status = "COLLISION_PRESERVED"
            counts["COLLISION_PRESERVED"] += 1
        comment = "%s %s | EA=0x%X | %s" % (marker, confidence, start, evidence)
        if status in ("RENAMED", "ALREADY_CORRECT", "CORRECTED_OWN_HYPOTHESIS"):
            try:
                existing = idc.get_func_cmt(start, True) or ""
                if marker in existing:
                    new_lines = []
                    replaced = False
                    for line in existing.splitlines():
                        if marker in line:
                            new_lines.append(comment)
                            replaced = True
                        else:
                            new_lines.append(line)
                    if idc.set_func_cmt(start, "\n".join(new_lines), True):
                        if replaced:
                            counts["COMMENTS_UPDATED"] += 1
                    else:
                        counts["COMMENT_FAILED"] += 1
                else:
                    preserved = [
                        line for line in existing.splitlines()
                        if "[Silver Palace IoStore config-buffer trace]" not in line
                    ]
                    base_comment = "\n".join(preserved).rstrip()
                    combined = (base_comment + "\n" if base_comment else "") + comment
                    if idc.set_func_cmt(start, combined, True):
                        counts["COMMENTS_ADDED"] += 1
                    else:
                        counts["COMMENT_FAILED"] += 1
            except Exception:
                counts["COMMENT_FAILED"] += 1
                add(traceback.format_exc())
        else:
            pass
        add("%s 0x%X CURRENT=%s DESIRED=%s CONFIDENCE=%s" % (
            status, start, current or "<unnamed>", desired, confidence
        ))
    add("RENAME_COUNTS=" + " ".join("%s:%d" % x for x in counts.items()))
    return counts


def dump_callers(ea):
    try:
        refs = list(idautils.CodeRefsTo(ea, False))
    except Exception:
        refs = []
    add("CALLERS=%d" % len(refs))
    for ref in refs[:MAX_CALLERS]:
        f = owner(ref)
        if f:
            add("  FROM 0x%X | FUNC 0x%X-0x%X %s | %s" % (
                ref, f[0], f[1], clean(f[2]), disasm(ref)
            ))
            discovered.add(f[0])
        else:
            add("  FROM 0x%X | %s" % (ref, disasm(ref)))
    if len(refs) > MAX_CALLERS:
        add("CALLERS_TRUNCATED=%d" % (len(refs) - MAX_CALLERS))


def dump_function(ea, label):
    add("=" * 104)
    add("FUNCTION TARGET: " + label)
    add("REQUESTED_EA=0x%X" % ea)
    f = ida_funcs.get_func(ea)
    if f is None:
        add("FUNCTION_NOT_DEFINED")
        add(seginfo(ea))
        return
    start, end = f.start_ea, f.end_ea
    name = idc.get_func_name(start) or ("sub_%X" % start)
    add("FUNCTION=0x%X-0x%X | %s | %s" % (start, end, clean(name), seginfo(start)))
    discovered.add(start)
    dump_callers(start)
    add("DISASSEMBLY")
    count = 0
    direct = {}
    for insn in idautils.FuncItems(start):
        if count >= MAX_INSTRUCTIONS:
            add("  INSTRUCTIONS_TRUNCATED=%d" % MAX_INSTRUCTIONS)
            break
        add("  0x%X  %s" % (insn, disasm(insn)))
        count += 1
        mnem = (idc.print_insn_mnem(insn) or "").upper()
        if mnem in ("BL", "B"):
            try:
                for target in idautils.CodeRefsFrom(insn, False):
                    tf = owner(target)
                    key = tf[0] if tf else target
                    direct[key] = (target, tf)
            except Exception:
                pass
    add("DIRECT_BRANCH_CALL_TARGETS=%d" % len(direct))
    for key in sorted(direct):
        target, tf = direct[key]
        if tf:
            add("  TARGET 0x%X | FUNC 0x%X-0x%X %s" % (target, tf[0], tf[1], clean(tf[2])))
            discovered.add(tf[0])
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


def dump_callsite(ea, label):
    add("=" * 104)
    add("CALLSITE CONTEXT: " + label)
    add("CALL_EA=0x%X | %s" % (ea, disasm(ea)))
    f = owner(ea)
    if not f:
        add("CALLER_FUNCTION_NOT_DEFINED")
        return
    add("CALLER=0x%X-0x%X | %s" % (f[0], f[1], clean(f[2])))
    add("INSTRUCTION_WINDOW")
    items = list(idautils.FuncItems(f[0]))
    try:
        idx = items.index(ea)
    except ValueError:
        idx = min(range(len(items)), key=lambda n: abs(items[n] - ea)) if items else 0
    lo = max(0, idx - MAX_CONTEXT_INSNS)
    hi = min(len(items), idx + 3)
    for insn in items[lo:hi]:
        add("  0x%X  %s" % (insn, disasm(insn)))
    add("")


def dump_data_refs(ea, label):
    add("=" * 104)
    add("DATA TARGET: " + label)
    add("REQUESTED_EA=0x%X | %s | NAME=%s" % (ea, seginfo(ea), idc.get_name(ea) or "<unnamed>"))
    try:
        refs = list(idautils.DataRefsTo(ea))
    except Exception:
        refs = []
    add("DATA_REFS_TO=%d" % len(refs))
    for ref in refs[:MAX_CALLERS]:
        f = owner(ref)
        if f:
            add("  REF 0x%X | FUNC 0x%X %s | %s" % (ref, f[0], clean(f[2]), disasm(ref)))
            discovered.add(f[0])
        else:
            add("  REF 0x%X | %s" % (ref, disasm(ref)))
    if len(refs) > MAX_CALLERS:
        add("DATA_REFS_TRUNCATED=%d" % (len(refs) - MAX_CALLERS))
    add("")


def dump_context(start_ea, end_ea, label):
    add("=" * 104)
    add("INSTRUCTION CONTEXT: " + label)
    add("RANGE=0x%X-0x%X" % (start_ea, end_ea))
    f = ida_funcs.get_func(start_ea)
    if not f:
        add("CONTAINING_FUNCTION_NOT_DEFINED")
        return
    add("CONTAINING_FUNCTION=0x%X-0x%X | %s" % (
        f.start_ea, f.end_ea, idc.get_func_name(f.start_ea) or ("sub_%X" % f.start_ea)
    ))
    for insn in idautils.FuncItems(f.start_ea):
        if start_ea <= insn < end_ea:
            add("  0x%X  %s" % (insn, disasm(insn)))
    add("")


def main():
    add("SILVER PALACE — IOSTORE COMMAND-LINE SOURCE TRACE")
    add("================================================")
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
    add("PURPOSE=Trace the source passed into the global command-line buffers that supply Ias.* values to IoStoreOnDemand.")
    add("OUTPUT=" + str(OUTPUT))
    if ida_nalt.get_imagebase() != EXPECTED_IMAGEBASE:
        add("ABORT: unexpected image base; no analysis performed.")
    elif not OUTPUT_DIR.is_dir():
        add("ABORT: established IDA report directory unavailable: " + str(OUTPUT_DIR))
    else:
        counts = apply_rename_delta()
        add("")
        for ea, label in TARGET_FUNCTIONS:
            dump_function(ea, label)
        for ea, label in DATA_TARGETS:
            dump_data_refs(ea, label)
        for ea in COMMANDLINE_SET_CALLS:
            dump_callsite(ea, "caller argument/source window for CommandLine_SetGlobalBuffers")
        for a, b, label in CONTEXT_RANGES:
            dump_context(a, b, label)
        add("=" * 104)
        add("SUMMARY")
        add("=" * 104)
        add("TARGET_FUNCTION_COUNT=%d" % len(TARGET_FUNCTIONS))
        add("DATA_TARGET_COUNT=%d" % len(DATA_TARGETS))
        add("CALLSITE_CONTEXT_COUNT=%d" % len(COMMANDLINE_SET_CALLS))
        add("CONTEXT_RANGE_COUNT=%d" % len(CONTEXT_RANGES))
        add("DISCOVERED_FUNCTIONS=%d" % len(discovered))
        add("RENAME_DELTA_APPLIED=%d" % counts["RENAMED"])
        add("RENAME_DELTA_CORRECTED_OWN_HYPOTHESIS=%d" % counts["CORRECTED_OWN_HYPOTHESIS"])
        add("RENAME_DELTA_ALREADY_CORRECT=%d" % counts["ALREADY_CORRECT"])
        add("RENAME_COLLISIONS_PRESERVED=%d" % counts["COLLISION_PRESERVED"])
        add("NOTE=Only the two new/corrected command-line names are in this delta. No historical manifest entries are reapplied.")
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
