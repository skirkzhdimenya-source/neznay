import datetime
import os
import re
import traceback
from pathlib import Path

import ida_bytes
import ida_funcs
import ida_nalt
import ida_segment
import idautils
import idc

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

EXPECTED_IMAGEBASE = 0x100000000
REPORT_DIR = Path.home() / "neznay" / "automap-transfer"
STAMP = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
OUTPUT = REPORT_DIR / ("SilverPalace_IoStoreOnDemand_SourceTrace_" + STAMP + ".txt")

MAX_XREFS = 120
MAX_INSTRUCTIONS = 1400
MAX_PSEUDOCODE_CHARS = 24000
MAX_MATCHING_STRINGS = 180
MAX_DIRECT_TARGETS = 100

TARGET_STRINGS = (
    (0x10A9A5E14, "IoStoreOnDemand.ini"),
    (0x10A9A5EC0, "Ias.EncryptionKey="),
    (0x10A9A5F64, "IoStoreOnDemand remotely disabled message"),
)

TARGET_FUNCTIONS = (
    (0x1023B9E18, "IoStoreOnDemand config / Ias.EncryptionKey consumer"),
    (0x1023BAC8C, "IoStoreOnDemand suspend/config gate"),
    (0x1023BA954, "Ias.EncryptionKey GUID:key parser and dispatcher"),
    (0x1023B8BEC, "Cloud entry parser / IoStoreOnDemand.ini loader"),
    (0x10112CCCC, "configuration string lookup"),
    (0x10112C7E8, "lower-level configuration string lookup"),
    (0x10110BC9C, "GUID/key registry accessor candidate"),
    (0x10110B55C, "GUID/key registry store-and-notify"),
    (0x1010CB598, "hexadecimal key-value decoder candidate"),
)

STRING_PATTERN = re.compile(
    r"(IoStoreOnDemand|Ias\.EncryptionKey|EncryptionKey|"
    r"KeyChain|FNamedAESKey|RegisterPakKey|"
    r"\bCloud\b|DistributedEndpoint|CDN)",
    re.IGNORECASE,
)

lines = []
function_targets = set()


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


def seg_info(ea):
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


def string_at(ea):
    for string_type in (idc.STRTYPE_C_16, idc.STRTYPE_C):
        try:
            raw = idc.get_strlit_contents(ea, -1, string_type)
            if raw:
                if isinstance(raw, bytes):
                    for encoding in ("utf-16-le", "utf-8", "latin-1"):
                        try:
                            value = raw.decode(encoding).rstrip("\x00")
                            if value:
                                return value
                        except Exception:
                            pass
                return clean(raw, 1200)
        except Exception:
            pass
    return "<unreadable>"


def dump_xrefs(ea, label):
    add("STRING 0x%X | %s | %s" % (ea, label, seg_info(ea)))
    add("  TEXT=" + clean(string_at(ea), 1200))
    try:
        refs = list(idautils.XrefsTo(ea))
    except Exception:
        refs = []
    add("  XREF_COUNT=%d" % len(refs))
    for xr in refs[:MAX_XREFS]:
        func = owner(xr.frm)
        if func:
            add("  REF 0x%X | FUNC 0x%X-0x%X %s | %s" % (
                xr.frm, func[0], func[1], clean(func[2]), disasm(xr.frm)
            ))
            function_targets.add(func[0])
        else:
            add("  REF 0x%X | %s | %s" % (
                xr.frm, seg_info(xr.frm), disasm(xr.frm)
            ))
    add("")


def dump_extra_strings():
    add("=" * 96)
    add("ADDITIONAL KEY / CLOUD / ON-DEMAND STRINGS")
    add("=" * 96)
    matches = []
    try:
        strings = list(idautils.Strings())
    except Exception:
        strings = []
        add("STRING_ENUMERATION_ERROR")
        add(traceback.format_exc())
        return

    for item in strings:
        try:
            value = str(item)
        except Exception:
            continue
        if STRING_PATTERN.search(value):
            matches.append((item.ea, value))

    add("ALL_IDA_STRINGS=%d" % len(strings))
    add("MATCHED_STRINGS=%d" % len(matches))
    for ea, value in matches[:MAX_MATCHING_STRINGS]:
        try:
            refs = list(idautils.XrefsTo(ea))
        except Exception:
            refs = []
        add("STRING 0x%X | XREFS=%d | %s" % (
            ea, len(refs), clean(value, 1000)
        ))
        for xr in refs[:30]:
            func = owner(xr.frm)
            if func:
                add("  REF 0x%X | FUNC 0x%X %s | %s" % (
                    xr.frm, func[0], clean(func[2]), disasm(xr.frm)
                ))
                function_targets.add(func[0])
            else:
                add("  REF 0x%X | %s" % (xr.frm, disasm(xr.frm)))
        if len(refs) > 30:
            add("  XREFS_TRUNCATED=YES")
        add("")
    if len(matches) > MAX_MATCHING_STRINGS:
        add("MATCHING_STRING_LIST_TRUNCATED=%d" % (
            len(matches) - MAX_MATCHING_STRINGS
        ))


def dump_function(ea, label):
    add("=" * 104)
    add("FUNCTION TARGET: " + label)
    add("REQUESTED_EA=0x%X" % ea)

    func = ida_funcs.get_func(ea)
    if func is None:
        add("FUNCTION_NOT_DEFINED")
        add("")
        return

    start, end = func.start_ea, func.end_ea
    name = idc.get_func_name(start) or ("sub_%X" % start)
    add("FUNCTION=0x%X-0x%X | %s | %s" % (
        start, end, clean(name), seg_info(start)
    ))
    function_targets.add(start)

    try:
        callers = list(idautils.CodeRefsTo(start, False))
    except Exception:
        callers = []
    add("CALLERS=%d" % len(callers))
    for ref in callers[:MAX_XREFS]:
        caller = owner(ref)
        if caller:
            add("  FROM 0x%X | FUNC 0x%X %s | %s" % (
                ref, caller[0], clean(caller[2]), disasm(ref)
            ))
            function_targets.add(caller[0])
        else:
            add("  FROM 0x%X | %s" % (ref, disasm(ref)))

    direct = {}
    add("DISASSEMBLY")
    count = 0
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
    for key in sorted(direct)[:MAX_DIRECT_TARGETS]:
        target, target_func = direct[key]
        if target_func:
            add("  TARGET 0x%X | FUNC 0x%X-0x%X %s" % (
                target, target_func[0], target_func[1], clean(target_func[2])
            ))
            function_targets.add(target_func[0])
        else:
            add("  TARGET 0x%X | %s" % (target, disasm(target)))
    if len(direct) > MAX_DIRECT_TARGETS:
        add("  DIRECT_TARGETS_TRUNCATED=YES")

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
                        body = body[:MAX_PSEUDOCODE_CHARS] + "\n/* PSEUDOCODE_TRUNCATED */"
                    add(body)
        except Exception:
            add("  DECOMPILE_ERROR")
            add(traceback.format_exc())
    add("")


def main():
    add("SILVER PALACE — IOSTORE ON-DEMAND / IAS KEY SOURCE TRACE")
    add("========================================================")
    add("DATABASE=" + clean(idc.get_root_filename(), 500))
    add("IMAGEBASE=0x%X" % ida_nalt.get_imagebase())
    add("READ_ONLY=YES")
    add("IDB_RENAMES=NO")
    add("BYTE_PATCHES=NO")
    add("PROCESS_ATTACH=NO")
    add("CORE_SCAN=NO")
    add("AES_KEY_BYTES_EXTRACTED=NO")
    add("OUTPUT=" + str(OUTPUT))
    add("")

    if ida_nalt.get_imagebase() != EXPECTED_IMAGEBASE:
        add("ABORT: unexpected image base; no analysis performed.")
    elif not REPORT_DIR.is_dir():
        add("ABORT: existing neznay/automap-transfer directory not found.")
    else:
        add("TARGET STRING REFERENCES")
        add("------------------------")
        for ea, label in TARGET_STRINGS:
            dump_xrefs(ea, label)

        dump_extra_strings()

        add("=" * 104)
        add("KEY SOURCE AND CONFIG FUNCTIONS")
        add("=" * 104)
        for ea, label in TARGET_FUNCTIONS:
            dump_function(ea, label)

        add("=" * 104)
        add("SUMMARY")
        add("=" * 104)
        add("TARGET_FUNCTION_COUNT=%d" % len(TARGET_FUNCTIONS))
        add("DISCOVERED_FUNCTIONS=%d" % len(function_targets))
        add("NOTE=HYP_ labels in the existing IDB remain hypotheses unless this trace confirms them.")

    report = "\n".join(lines) + "\n"
    try:
        with OUTPUT.open("x", encoding="utf-8") as handle:
            handle.write(report)
        print("REPORT_SAVED=" + str(OUTPUT))
        print("REPORT_BYTES=" + str(OUTPUT.stat().st_size))
        print("AES_KEY_BYTES_EXTRACTED=NO")
        print("IDB_MODIFIED=NO")
    except Exception:
        print("REPORT_SAVE_ERROR")
        print(traceback.format_exc())


main()
