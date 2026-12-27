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
OUTPUT = OUTPUT_DIR / ("IDA_IOS_CommandLine_Config_Provenance_Trace_" + STAMP + ".txt")

MAX_CALLERS = 160
MAX_INSTRUCTIONS = 1100
MAX_PSEUDOCODE_CHARS = 30000
MAX_CONTEXT_INSNS = 24

RENAME_DELTA = (
    (
        0x1014899EC,
        "IOS_AssembleCommandLine",
        "CONFIRMED",
        "The function creates the iOS command-line string: it starts from an empty UTF-16 value, obtains mainBundle.bundlePath and the Documents directory, queries the keys ReplacementCL and AppendCL through 0x10107D4EC, applies replacement/append behavior, adds supplied argument strings and qword_10D57DD28, then logs 'Combined iOS Commandline: %s'.",
        None,
    ),
)

TARGET_FUNCTIONS = (
    (0x104A39F88, "process entrypoint that calls the iOS command-line builder"),
    (0x104A36B78, "caller that passes the resulting command line to engine PreInit"),
    (0x1014899EC, "iOS command-line assembly routine"),
    (0x10148965C, "UIApplication URL callback that also invokes the command-line assembly routine"),
    (0x10107D4EC, "lookup helper used for ReplacementCL and AppendCL"),
    (0x1010CBDCC, "helper that appends text to the active global command line"),
    (0x1014965A0, "helper called while validating the appStoreReceipt sandbox path"),
    (0x104A3ADC8, "engine PreInit routine that consumes the iOS command line"),
)

DATA_TARGETS = (
    (0x10D57DD28, "global UTF-16 string appended by the iOS command-line builder"),
    (0x10D57DD30, "length/capacity metadata adjacent to the appended global string"),
    (0x10D4E04F8, "command-line global-buffer initialization guard"),
    (0x10D4E04FA, "primary global UTF-16 command-line buffer"),
)

CALLSITE_CONTEXTS = (
    (0x104A3A0F8, "process entrypoint call into the iOS command-line builder"),
    (0x104A36B8C, "engine PreInit caller and command-line argument handoff"),
    (0x1014897F8, "UIApplication URL callback first command-line builder call"),
    (0x1014899AC, "UIApplication URL callback second command-line builder call"),
    (0x101489CA4, "ReplacementCL lookup call"),
    (0x101489D14, "AppendCL lookup call"),
    (0x101489D78, "iOS command-line append helper first use"),
    (0x101489E20, "append of the global qword_10D57DD28 string"),
)

STRING_TERMS = (
    "ReplacementCL",
    "AppendCL",
    "Combined iOS Commandline",
    "sandboxReceipt",
    "Ias.EncryptionKey",
    "Ias.TocUrl",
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
        "COLLISION_PRESERVED": 0,
        "FUNCTION_MISSING": 0,
        "RENAME_FAILED": 0,
        "COMMENTS_ADDED": 0,
        "COMMENTS_UPDATED": 0,
        "COMMENT_FAILED": 0,
    }
    marker = "[Silver Palace iOS command-line provenance trace]"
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
        if current == desired:
            status = "ALREADY_CORRECT"
            counts["ALREADY_CORRECT"] += 1
        elif expected_old and current == expected_old:
            if ida_name.set_name(start, desired, ida_name.SN_CHECK) and idc.get_func_name(start) == desired:
                status = "CORRECTED_OWN_HYPOTHESIS"
                counts.setdefault("CORRECTED_OWN_HYPOTHESIS", 0)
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
        if status in ("RENAMED", "ALREADY_CORRECT", "CORRECTED_OWN_HYPOTHESIS"):
            comment = "%s %s | EA=0x%X | %s" % (marker, confidence, start, evidence)
            try:
                existing = idc.get_func_cmt(start, True) or ""
                if marker in existing:
                    new_lines = [
                        comment if marker in line else line
                        for line in existing.splitlines()
                    ]
                    if idc.set_func_cmt(start, "\n".join(new_lines), True):
                        counts["COMMENTS_UPDATED"] += 1
                    else:
                        counts["COMMENT_FAILED"] += 1
                else:
                    combined = (existing.rstrip() + "\n" if existing else "") + comment
                    if idc.set_func_cmt(start, combined, True):
                        counts["COMMENTS_ADDED"] += 1
                    else:
                        counts["COMMENT_FAILED"] += 1
            except Exception:
                counts["COMMENT_FAILED"] += 1
                add(traceback.format_exc())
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
        if (idc.print_insn_mnem(insn) or "").upper() in ("BL", "B"):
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
            add("  TARGET 0x%X | FUNC 0x%X-0x%X %s" % (
                target, tf[0], tf[1], clean(tf[2])
            ))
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
    items = list(idautils.FuncItems(f[0]))
    try:
        idx = items.index(ea)
    except ValueError:
        idx = min(range(len(items)), key=lambda n: abs(items[n] - ea)) if items else 0
    lo = max(0, idx - MAX_CONTEXT_INSNS)
    hi = min(len(items), idx + 3)
    add("INSTRUCTION_WINDOW")
    for insn in items[lo:hi]:
        add("  0x%X  %s" % (insn, disasm(insn)))
    add("")


def dump_data_refs(ea, label):
    add("=" * 104)
    add("DATA TARGET: " + label)
    add("REQUESTED_EA=0x%X | %s | NAME=%s" % (
        ea, seginfo(ea), idc.get_name(ea) or "<unnamed>"
    ))
    try:
        refs = list(idautils.DataRefsTo(ea))
    except Exception:
        refs = []
    add("DATA_REFS_TO=%d" % len(refs))
    for ref in refs[:MAX_CALLERS]:
        f = owner(ref)
        if f:
            add("  REF 0x%X | FUNC 0x%X-0x%X %s | %s" % (
                ref, f[0], f[1], clean(f[2]), disasm(ref)
            ))
            discovered.add(f[0])
        else:
            add("  REF 0x%X | %s" % (ref, disasm(ref)))
    if len(refs) > MAX_CALLERS:
        add("DATA_REFS_TRUNCATED=%d" % (len(refs) - MAX_CALLERS))
    add("")


def dump_matching_strings():
    add("=" * 104)
    add("STRING REFERENCES")
    add("TERMS=" + ", ".join(STRING_TERMS))
    found = 0
    try:
        strings = idautils.Strings()
        strings.setup()
        for item in strings:
            value = clean(str(item), 800)
            matches = [term for term in STRING_TERMS if term.lower() in value.lower()]
            if not matches:
                continue
            found += 1
            ea = int(item.ea)
            add("STRING 0x%X TERMS=%s VALUE=%s" % (ea, ",".join(matches), value))
            refs = list(idautils.DataRefsTo(ea))
            add("  XREF_COUNT=%d" % len(refs))
            for ref in refs[:50]:
                f = owner(ref)
                if f:
                    add("  XREF 0x%X | FUNC 0x%X %s | %s" % (
                        ref, f[0], clean(f[2]), disasm(ref)
                    ))
                    discovered.add(f[0])
                else:
                    add("  XREF 0x%X | %s" % (ref, disasm(ref)))
    except Exception:
        add("STRING_ENUMERATION_ERROR")
        add(traceback.format_exc())
    add("MATCHING_STRING_COUNT=%d" % found)
    add("")


def main():
    add("SILVER PALACE — iOS COMMAND-LINE CONFIG PROVENANCE TRACE")
    add("=======================================================")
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
    add("PURPOSE=Trace where iOS ReplacementCL/AppendCL and the global appended command line originate.")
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
        for ea, label in CALLSITE_CONTEXTS:
            dump_callsite(ea, label)
        dump_matching_strings()
        add("=" * 104)
        add("SUMMARY")
        add("=" * 104)
        add("TARGET_FUNCTION_COUNT=%d" % len(TARGET_FUNCTIONS))
        add("DATA_TARGET_COUNT=%d" % len(DATA_TARGETS))
        add("CALLSITE_CONTEXT_COUNT=%d" % len(CALLSITE_CONTEXTS))
        add("DISCOVERED_FUNCTIONS=%d" % len(discovered))
        add("RENAME_DELTA_APPLIED=%d" % counts["RENAMED"])
        add("RENAME_DELTA_ALREADY_CORRECT=%d" % counts["ALREADY_CORRECT"])
        add("RENAME_COLLISIONS_PRESERVED=%d" % counts["COLLISION_PRESERVED"])
        add("NOTE=Only the newly confirmed IOS_AssembleCommandLine name is in this delta. No historical manifest entries are reapplied.")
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
