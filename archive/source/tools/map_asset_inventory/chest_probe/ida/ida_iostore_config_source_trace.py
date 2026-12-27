import datetime
import re
import traceback
from pathlib import Path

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
OUTPUT_DIR = Path.home() / "SilverPalaceMapInventory" / "ida_map_recon"
STAMP = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
OUTPUT = OUTPUT_DIR / ("IDA_IoStore_ConfigSource_Trace_" + STAMP + ".txt")

MAX_CALLERS = 160
MAX_INSTRUCTIONS = 900
MAX_PSEUDOCODE_CHARS = 28000
MAX_DIRECT_TARGETS = 100
MAX_STRING_MATCHES = 220
MAX_STRING_XREFS = 50

TARGET_FUNCTIONS = (
    (0x1010C31DC, "configuration source object accessor candidate"),
    (0x10107C8E0, "IoStoreOnDemand config helper candidate A"),
    (0x10107C3E8, "IoStoreOnDemand config helper candidate B"),
    (0x1011373A0, "configuration-related helper candidate"),
    (0x1010CB438, "string decoder called by the AES key parser"),
    (0x1010CB598, "decoded-size wrapper called by IAS and Pak key parsing"),
    (0x1010CE904, "configuration entry parser initialization"),
    (0x1010D1B5C, "configuration section/data parser"),
    (0x1010D65E8, "configuration value lookup"),
    (0x1010D69AC, "configuration value lookup variant"),
)

STRING_PATTERN = re.compile(
    r"(IoStoreOnDemand|Ias\.|EncryptionKey|"
    r"\.ini\b|ConfigCache|ConfigFile|ConfigSection|"
    r"LoadGlobalIni|GetConfigFilename|"
    r"DistributionUrl|FallbackUrl|ServiceUrl|"
    r"\bCloud\b|Base64|b64)",
    re.IGNORECASE,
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


def disasm(ea):
    try:
        return clean(idc.generate_disasm_line(ea, 0) or "<no disassembly>", 280)
    except Exception as exc:
        return "DISASM_ERROR=" + clean(exc)


def segment_info(ea):
    seg = ida_segment.getseg(ea)
    if seg is None:
        return "SEG=<none>"
    return "SEG=%s RANGE=0x%X-0x%X" % (
        idc.get_segm_name(ea) or "?",
        seg.start_ea,
        seg.end_ea,
    )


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
    return None


def dump_callers(start):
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
            add("  FROM 0x%X | %s | %s" % (
                ref, segment_info(ref), disasm(ref)
            ))
    if len(refs) > MAX_CALLERS:
        add("  CALLERS_TRUNCATED=%d" % (len(refs) - MAX_CALLERS))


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
        start, end, clean(name), segment_info(start)
    ))
    discovered_functions.add(start)
    dump_callers(start)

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
            discovered_functions.add(target_func[0])
        else:
            add("  TARGET 0x%X | %s" % (target, disasm(target)))
    if len(direct) > MAX_DIRECT_TARGETS:
        add("  DIRECT_TARGETS_TRUNCATED=%d" % (len(direct) - MAX_DIRECT_TARGETS))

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


def dump_config_strings():
    add("=" * 104)
    add("CONFIG / INI / DECODER STRING REFERENCES")
    add("=" * 104)
    try:
        strings = list(idautils.Strings())
    except Exception:
        add("STRING_ENUMERATION_ERROR")
        add(traceback.format_exc())
        return

    matches = []
    for item in strings:
        try:
            value = str(item)
        except Exception:
            continue
        if STRING_PATTERN.search(value):
            matches.append((item.ea, value))

    add("ALL_IDA_STRINGS=%d" % len(strings))
    add("MATCHED_STRINGS=%d" % len(matches))
    for ea, value in matches[:MAX_STRING_MATCHES]:
        try:
            refs = list(idautils.XrefsTo(ea))
        except Exception:
            refs = []
        add("STRING 0x%X | XREFS=%d | %s" % (
            ea, len(refs), clean(value, 1200)
        ))
        for xr in refs[:MAX_STRING_XREFS]:
            func = owner(xr.frm)
            if func:
                add("  REF 0x%X | FUNC 0x%X %s | %s" % (
                    xr.frm, func[0], clean(func[2]), disasm(xr.frm)
                ))
                discovered_functions.add(func[0])
            else:
                add("  REF 0x%X | %s | %s" % (
                    xr.frm, segment_info(xr.frm), disasm(xr.frm)
                ))
        if len(refs) > MAX_STRING_XREFS:
            add("  XREFS_TRUNCATED=%d" % (len(refs) - MAX_STRING_XREFS))
        add("")
    if len(matches) > MAX_STRING_MATCHES:
        add("MATCHED_STRING_LIST_TRUNCATED=%d" % (
            len(matches) - MAX_STRING_MATCHES
        ))


def main():
    add("SILVER PALACE — IOSTORE CONFIG SOURCE / INI / DECODER TRACE")
    add("===========================================================")
    add("DATABASE=" + clean(idc.get_root_filename(), 500))
    add("IMAGEBASE=0x%X" % ida_nalt.get_imagebase())
    add("READ_ONLY=YES")
    add("IDB_RENAMES=NO")
    add("IDB_COMMENTS=NO")
    add("BYTE_PATCHES=NO")
    add("PROCESS_ATTACH=NO")
    add("LIVE_MEMORY_READ=NO")
    add("CORE_SCAN=NO")
    add("AES_KEY_BYTES_EXTRACTED=NO")
    add("PURPOSE=Resolve the config source and IoStoreOnDemand.ini loading path; inspect the decoder contract without extracting key material.")
    add("OUTPUT=" + str(OUTPUT))
    add("")

    if ida_nalt.get_imagebase() != EXPECTED_IMAGEBASE:
        add("ABORT: unexpected image base; no analysis performed.")
    elif not OUTPUT_DIR.is_dir():
        add("ABORT: established IDA report directory unavailable: " + str(OUTPUT_DIR))
    else:
        for ea, label in TARGET_FUNCTIONS:
            dump_function(ea, label)
        dump_config_strings()
        add("=" * 104)
        add("SUMMARY")
        add("=" * 104)
        add("TARGET_FUNCTION_COUNT=%d" % len(TARGET_FUNCTIONS))
        add("DISCOVERED_FUNCTIONS=%d" % len(discovered_functions))
        add("NOTE=No function names/comments were modified. Existing IDB names are shown exactly as stored.")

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
