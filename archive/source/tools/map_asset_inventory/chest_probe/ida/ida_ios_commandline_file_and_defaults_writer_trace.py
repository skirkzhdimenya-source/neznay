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
OUTPUT = OUTPUT_DIR / ("IDA_IOS_CommandLine_File_And_Defaults_Writer_Trace_" + STAMP + ".txt")

MAX_CALLERS = 32
MAX_INSTRUCTIONS = 500
MAX_PSEUDOCODE_CHARS = 14000
MAX_CONTEXT_INSNS = 14
MAX_XREFS = 36

RENAME_DELTA = (
    (
        0x10107D44C,
        "IOS_UserDefaults_BuildSectionKey",
        "CONFIRMED",
        "The function creates an NSString by joining its first UTF-16 string argument, a slash separator, and its second UTF-16 string argument. The iOS command-line caller passes section I and setting names ReplacementCL/AppendCL, producing I/ReplacementCL and I/AppendCL.",
        None,
    ),
    (
        0x100F86CEC,
        "String_Append",
        "CONFIRMED",
        "The function moves/copies an FString-like string object into its output object and appends the supplied UTF-16 string via 0x100F84DC0. In the iOS command-line path it appends the slash separator to the app-bundle and Documents directory strings.",
        None,
    ),
)

TARGET_FUNCTIONS = (
    (0x10107D44C, "NSUserDefaults section/key string builder"),
    (0x10107D3DC, "NSUserDefaults section/key writer or updater"),
    (0x10107D4EC, "NSUserDefaults string lookup"),
    (0x100FB0328, "Unreal Engine identifiers setting load and persistence path"),
    (0x100FA705C, "follow-up helper after Unreal Engine identifiers setting lookup"),
    (0x1014899EC, "iOS command-line assembly and directory candidate construction"),
    (0x10148965C, "UIApplication URL callback and alternate command-line assembly"),
    (0x1014965A0, "command-line candidate path open/read/append routine"),
    (0x100F86CEC, "FString append wrapper used for path separator construction"),
    (0x100F84DC0, "underlying FString append primitive"),
    (0x101113C78, "settings persistence helper used by the identifier path"),
    (0x101115040, "comparison helper used by the identifier path"),
)

CALLSITE_CONTEXTS = (
    (0x101489CA4, "NSUserDefaults lookup of I/ReplacementCL"),
    (0x101489D14, "NSUserDefaults lookup of I/AppendCL"),
    (0x101489C48, "first candidate path passed to the command-line file reader"),
    (0x101489C58, "fallback candidate path passed to the command-line file reader"),
    (0x101496670, "UTF-16 path conversion before fopen"),
    (0x101496678, "fopen of the command-line candidate path"),
    (0x1014966D0, "fgets of the first command-line file line"),
    (0x1014967B4, "append of file contents to the global command line"),
    (0x100FB0398, "NSUserDefaults lookup of Unreal Engine/Identifiers/M"),
    (0x100FB0464, "identifier value writer call"),
)

DATA_TARGETS = (
    (0x10D1BD2B0, "cached Unreal Engine identifier state"),
    (0x10D57DD28, "global UTF-16 string assembled from process argv"),
    (0x10D57DD30, "metadata adjacent to the argv-derived global string"),
    (0x10D4E04F8, "global command-line initialization guard"),
    (0x10D4E04FA, "primary global UTF-16 command-line buffer"),
)

STRING_TERMS = (
    "ReplacementCL",
    "AppendCL",
    "Combined iOS Commandline",
    "Checking for command line in",
    "sandboxReceipt",
    "Unreal Engine/Identifiers",
    "AccountId",
    "Ias.EncryptionKey",
    "Ias.TocUrl",
)

SELECTOR_TERMS = (
    "fb_setObject",
    "fb_setString",
    "fb_removeObject",
    "fb_objectForKey",
    "standardUserDefaults",
    "setObject_forKey",
    "setValue_forKey",
)

IMPORT_TERMS = (
    "openssl_fopen",
    "fopen",
    "NSUserDefaults",
    "fb_setObject",
    "fb_objectForKey",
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
    seg = ida_segment.getseg(ea)
    if seg is None:
        return "SEG=<none>"
    return "SEG=%s RANGE=0x%X-0x%X" % (idc.get_segm_name(ea) or "?", seg.start_ea, seg.end_ea)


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
    marker = "[Silver Palace iOS file/defaults writer trace]"
    add("=" * 104)
    add("INCREMENTAL IDB RENAME DELTA")
    add("RENAME_DELTA_COUNT=%d" % len(RENAME_DELTA))
    for ea, desired, confidence, evidence, expected_old in RENAME_DELTA:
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
                    updated = [comment if marker in line else line for line in existing.splitlines()]
                    if idc.set_func_cmt(start, "\n".join(updated), True):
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
    add("RENAME_COUNTS=" + " ".join("%s:%d" % item for item in counts.items()))
    return counts


def dump_callers(ea):
    try:
        refs = list(idautils.CodeRefsTo(ea, False))
    except Exception:
        refs = []
    add("CALLERS=%d" % len(refs))
    for ref in refs[:MAX_CALLERS]:
        func = owner(ref)
        if func:
            add("  FROM 0x%X | FUNC 0x%X-0x%X %s | %s" % (
                ref, func[0], func[1], clean(func[2]), disasm(ref)
            ))
            discovered.add(func[0])
        else:
            add("  FROM 0x%X | %s" % (ref, disasm(ref)))
    if len(refs) > MAX_CALLERS:
        add("CALLERS_TRUNCATED=%d" % (len(refs) - MAX_CALLERS))


def dump_function(ea, label, with_pseudocode=True, with_callers=True):
    add("=" * 104)
    add("FUNCTION TARGET: " + label)
    add("REQUESTED_EA=0x%X" % ea)
    func = ida_funcs.get_func(ea)
    if func is None:
        add("FUNCTION_NOT_DEFINED")
        add(seginfo(ea))
        return
    start, end = func.start_ea, func.end_ea
    name = idc.get_func_name(start) or ("sub_%X" % start)
    add("FUNCTION=0x%X-0x%X | %s | %s" % (start, end, clean(name), seginfo(start)))
    discovered.add(start)
    if with_callers:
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
            discovered.add(target_func[0])
        else:
            add("  TARGET 0x%X | %s" % (target, disasm(target)))
    if with_pseudocode:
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
    func = owner(ea)
    if not func:
        add("CALLER_FUNCTION_NOT_DEFINED")
        return
    add("CALLER=0x%X-0x%X | %s" % (func[0], func[1], clean(func[2])))
    items = list(idautils.FuncItems(func[0]))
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
    for ref in refs[:MAX_XREFS]:
        func = owner(ref)
        if func:
            add("  REF 0x%X | FUNC 0x%X-0x%X %s | %s" % (
                ref, func[0], func[1], clean(func[2]), disasm(ref)
            ))
            discovered.add(func[0])
        else:
            add("  REF 0x%X | %s" % (ref, disasm(ref)))
    if len(refs) > MAX_XREFS:
        add("DATA_REFS_TRUNCATED=%d" % (len(refs) - MAX_XREFS))
    add("")


def dump_matching_strings():
    add("=" * 104)
    add("MATCHING STRINGS AND REFERENCES")
    add("TERMS=" + ", ".join(STRING_TERMS))
    found = 0
    try:
        strings = idautils.Strings()
        strings.setup()
        for item in strings:
            value = clean(str(item), 700)
            matches = [term for term in STRING_TERMS if term.lower() in value.lower()]
            if not matches:
                continue
            found += 1
            ea = int(item.ea)
            add("STRING 0x%X TERMS=%s VALUE=%s" % (ea, ",".join(matches), value))
            refs = list(idautils.DataRefsTo(ea))
            add("  XREF_COUNT=%d" % len(refs))
            for ref in refs[:MAX_XREFS]:
                func = owner(ref)
                if func:
                    add("  XREF 0x%X | FUNC 0x%X %s | %s" % (
                        ref, func[0], clean(func[2]), disasm(ref)
                    ))
                    discovered.add(func[0])
                else:
                    add("  XREF 0x%X | %s" % (ref, disasm(ref)))
    except Exception:
        add("STRING_ENUMERATION_ERROR")
        add(traceback.format_exc())
    add("MATCHING_STRING_COUNT=%d" % found)
    add("")


def dump_selector_refs():
    add("=" * 104)
    add("NSUserDefaults WRITER/READER SELECTOR AND IMPORT REFERENCES")
    add("TERMS=" + ", ".join(SELECTOR_TERMS))
    matches = []
    try:
        for ea, name in idautils.Names():
            if any(term.lower() in name.lower() for term in SELECTOR_TERMS):
                matches.append((ea, name))
    except Exception:
        add("NAME_ENUMERATION_ERROR")
        add(traceback.format_exc())
        return
    add("MATCHING_NAME_COUNT=%d" % len(matches))
    for ea, name in matches[:MAX_XREFS]:
        add("NAME 0x%X %s" % (ea, clean(name)))
        try:
            refs = list(idautils.XrefsTo(ea))
        except Exception:
            refs = []
        add("  XREF_COUNT=%d" % len(refs))
        for xref in refs[:MAX_XREFS]:
            func = owner(xref.frm)
            if func:
                add("  XREF 0x%X | FUNC 0x%X %s | %s" % (
                    xref.frm, func[0], clean(func[2]), disasm(xref.frm)
                ))
                discovered.add(func[0])
            else:
                add("  XREF 0x%X | %s" % (xref.frm, disasm(xref.frm)))
    add("")


def dump_import_names():
    add("=" * 104)
    add("FILE OPEN AND NSUSERDEFAULTS IMPORT NAME REFERENCES")
    add("TERMS=" + ", ".join(IMPORT_TERMS))
    matches = []
    try:
        for ea, name in idautils.Names():
            if any(term.lower() in name.lower() for term in IMPORT_TERMS):
                matches.append((ea, name))
    except Exception:
        add("NAME_ENUMERATION_ERROR")
        add(traceback.format_exc())
        return
    add("MATCHING_NAME_COUNT=%d" % len(matches))
    for ea, name in matches[:MAX_XREFS]:
        add("NAME 0x%X %s | %s" % (ea, seginfo(ea), clean(name)))
        try:
            refs = list(idautils.XrefsTo(ea))
        except Exception:
            refs = []
        add("  XREF_COUNT=%d" % len(refs))
        for xref in refs[:MAX_XREFS]:
            func = owner(xref.frm)
            if func:
                add("  XREF 0x%X | FUNC 0x%X %s | %s" % (
                    xref.frm, func[0], clean(func[2]), disasm(xref.frm)
                ))
                discovered.add(func[0])
            else:
                add("  XREF 0x%X | %s" % (xref.frm, disasm(xref.frm)))
    add("")


def main():
    add("SILVER PALACE — iOS COMMAND-LINE FILE AND USERDEFAULTS WRITER TRACE")
    add("====================================================================")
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
    add("PURPOSE=Trace the NSUserDefaults writer path and verify what fopen receives after iOS path composition.")
    add("OUTPUT=" + str(OUTPUT))
    if ida_nalt.get_imagebase() != EXPECTED_IMAGEBASE:
        add("ABORT: unexpected image base; no analysis performed.")
    elif not OUTPUT_DIR.is_dir():
        add("ABORT: established IDA report directory unavailable: " + str(OUTPUT_DIR))
    else:
        counts = apply_rename_delta()
        add("")
        for ea, label in TARGET_FUNCTIONS:
            with_pseudo = ea not in (0x1014899EC, 0x10148965C)
            with_callers = ea not in (0x100F86CEC, 0x100F84DC0)
            dump_function(ea, label, with_pseudo, with_callers)
        for ea, label in DATA_TARGETS:
            dump_data_refs(ea, label)
        for ea, label in CALLSITE_CONTEXTS:
            dump_callsite(ea, label)
        dump_matching_strings()
        dump_selector_refs()
        dump_import_names()
        add("=" * 104)
        add("SUMMARY")
        add("=" * 104)
        add("TARGET_FUNCTION_COUNT=%d" % len(TARGET_FUNCTIONS))
        add("CALLSITE_CONTEXT_COUNT=%d" % len(CALLSITE_CONTEXTS))
        add("DATA_TARGET_COUNT=%d" % len(DATA_TARGETS))
        add("DISCOVERED_FUNCTIONS=%d" % len(discovered))
        add("RENAME_DELTA_APPLIED=%d" % counts["RENAMED"])
        add("RENAME_DELTA_ALREADY_CORRECT=%d" % counts["ALREADY_CORRECT"])
        add("RENAME_COLLISIONS_PRESERVED=%d" % counts["COLLISION_PRESERVED"])
        add("RENAME_FAILED=%d" % counts["RENAME_FAILED"])
        add("COMMENT_FAILED=%d" % counts["COMMENT_FAILED"])
        add("NOTE=Only the two new confirmed key-builder/string-append names are in this delta. No historical manifest entries are reapplied.")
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
