import datetime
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
OUTPUT = OUTPUT_DIR / ("IDA_IoStorePath_ConfigSource_Trace_" + STAMP + ".txt")

MAX_CALLERS = 120
MAX_DATA_REFS = 100
MAX_INSTRUCTIONS = 700
MAX_PSEUDOCODE_CHARS = 30000

TARGET_FUNCTIONS = (
    (0x100F87120, "string append helper used by IoStore relative-path construction"),
    (0x100F84DBC, "string initialization helper used by IoStore relative-path construction"),
    (0x101071CF0, "lazy configuration-object initializer called by the config accessor"),
    (0x10112C7E8, "configuration string-setting lookup backend"),
    (0x104A3DE18, "configuration startup or IoStoreOnDemand initialization candidate"),
)

DATA_TARGETS = (
    (0x10D501384, "static object passed to the lazy configuration initializer"),
    (0x10D4E04F8, "lazy-initialization guard byte"),
    (0x10D4E04FA, "configuration object returned by the lazy accessor"),
    (0x10B60DC98, "initializer data referenced by the lazy configuration accessor"),
)

CONTEXT_RANGES = (
    (0x1023BA020, 0x1023BA0C0, "IoStoreOnDemand.ini / Cloud path construction and file read call site"),
    (0x1010C31DC, 0x1010C3218, "lazy configuration-object accessor"),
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


def dump_code_refs(ea):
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
    value = string_at(ea)
    if value is not None:
        add("STRING_VALUE=" + clean(value, 1200))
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
    add("SILVER PALACE — IOSTORE PATH / CONFIG SOURCE FOLLOW-UP TRACE")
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
    add("PURPOSE=Resolve the IoStore relative path composition and the configuration source used for Ias.* settings.")
    add("OUTPUT=" + str(OUTPUT))
    add("")
    if ida_nalt.get_imagebase() != EXPECTED_IMAGEBASE:
        add("ABORT: unexpected image base; no analysis performed.")
    elif not OUTPUT_DIR.is_dir():
        add("ABORT: established IDA report directory unavailable: " + str(OUTPUT_DIR))
    else:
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
        add("NOTE=Only newly targeted functions and callsite context were inspected; existing IDB names were read, not modified.")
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
