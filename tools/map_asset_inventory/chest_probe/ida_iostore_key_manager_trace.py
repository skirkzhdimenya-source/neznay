import subprocess
import traceback

import ida_funcs
import ida_nalt
import idautils
import idc

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

OUTPUT = "/tmp/SilverPalace_IoStore_KeyManager_Trace.txt"
EXPECTED_IMAGEBASE = 0x100000000
MAX_INSTRUCTIONS = 900
MAX_XREFS = 100
MAX_PSEUDOCODE_CHARS = 50000
MAX_MATCHING_STRINGS = 250

RENAME_TARGETS = (
    (0x1023BA954, "HYP_IAS_ParseAndDispatchGuidKey",
     "Parses a GUID:key value, validates a nonzero GUID and 32-byte key, then dispatches it to registered objects. Exact manager semantics unconfirmed."),
    (0x1023B9E18, "HYP_IoStoreOnDemand_ProcessConfig",
     "Reads IAS TOC/encryption settings and processes IoStoreOnDemand configuration. Exact lifecycle role unconfirmed."),
    (0x1023B8BEC, "HYP_IoStoreOnDemand_ParseConfigEntry",
     "Parses a Cloud entry from IoStoreOnDemand.ini, including URL fields and an optional C key value."),
    (0x1023BAC8C, "HYP_IoStoreOnDemand_CheckSuspendAndProcessConfig",
     "Checks a global suspend/disable flag; otherwise branches to the IoStoreOnDemand config routine. Flag semantics partly inferred."),
    (0x10112CCCC, "HYP_Config_QueryStringSetting",
     "Looks up a named setting and copies the resulting string to the caller's output. Exact backing config object not yet identified."),
)

TRACE_FUNCTIONS = (
    (0x1023BA954, "IAS GUID:key parser and dispatcher"),
    (0x1023B9E18, "IoStoreOnDemand IAS config consumer"),
    (0x1023B8BEC, "IoStoreOnDemand.ini Cloud-entry parser"),
    (0x1023BAC8C, "IoStoreOnDemand suspend/config gate"),
    (0x10112CCCC, "configuration string lookup helper"),
    (0x10112C7E8, "lower-level string/config lookup called by the helper"),
    (0x10110BC9C, "key-dispatch helper A"),
    (0x10110B55C, "key-dispatch helper B"),
    (0x1010EAE64, "global registry/manager accessor candidate"),
    (0x100F9F588, "registry/manager update helper candidate"),
    (0x101115040, "GUID parsing helper candidate"),
    (0x1010CB598, "hex/key parsing helper candidate"),
)

TARGET_CALLSITES = (
    (0x1023BAAE0, "Indirect virtual call at object vtable offset +0x68; receives parsed GUID and 32-byte key"),
    (0x1023BAA7C, "Entry into registration/dispatch helper chain"),
    (0x1023BAA84, "Call that receives the parsed GUID and 32-byte key"),
)

STRING_TOKENS = (
    "FEncryptionKeyManager",
    "GetPakEncryptionKeyDelegate",
    "TryGetKey",
    "RegisterEncryptionKey",
    "EncryptionKeyGuid",
    "ReadPakEncryptionGuidDigits",
    "KeyChain",
    "IoStoreOnDemand",
    "Ias.EncryptionKey",
)

lines = []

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
        return clean(idc.generate_disasm_line(ea, 0) or "<no disasm>", 260)
    except Exception as exc:
        return "DISASM_ERROR=" + clean(exc)

def dump_rename_plan():
    add("=" * 96)
    add("GUARDED IDA FUNCTION RENAMES")
    add("Only exact auto-generated sub_<EA> names are eligible. Existing custom names are never overwritten.")
    add("HYP_ remains in every new name because these semantic labels are not fully confirmed.")
    add("")

    imagebase = ida_nalt.get_imagebase()
    add("IMAGEBASE=0x%X EXPECTED=0x%X" % (imagebase, EXPECTED_IMAGEBASE))
    if imagebase != EXPECTED_IMAGEBASE:
        add("RENAME_ABORTED: wrong database/image base; no names changed.")
        add("")
        return

    for ea, new_name, reason in RENAME_TARGETS:
        func = ida_funcs.get_func(ea)
        if func is None or func.start_ea != ea:
            add("SKIP 0x%X -> %s | function start not found exactly | %s" % (
                ea, new_name, reason
            ))
            continue

        old_name = idc.get_name(ea) or ""
        default_name = "sub_%X" % ea

        if old_name == new_name:
            add("OK_ALREADY 0x%X | %s | %s" % (ea, new_name, reason))
            continue

        if old_name.lower() != default_name.lower():
            add("SKIP_CUSTOM 0x%X | current=%s | proposed=%s | existing name preserved | %s" % (
                ea, old_name, new_name, reason
            ))
            continue

        try:
            changed = idc.set_name(ea, new_name, idc.SN_CHECK)
            actual = idc.get_name(ea) or ""
            if changed and actual == new_name:
                add("RENAMED 0x%X | %s -> %s | %s" % (
                    ea, old_name, actual, reason
                ))
            elif actual == new_name:
                add("RENAMED_VERIFIED 0x%X | %s -> %s | %s" % (
                    ea, old_name, actual, reason
                ))
            else:
                add("RENAME_FAILED 0x%X | old=%s | actual=%s | proposed=%s" % (
                    ea, old_name, actual, new_name
                ))
        except Exception:
            add("RENAME_ERROR 0x%X | old=%s | proposed=%s" % (
                ea, old_name, new_name
            ))
            add(traceback.format_exc())

    add("")

def dump_callers(start):
    try:
        refs = list(idautils.CodeRefsTo(start, False))
    except Exception:
        refs = []
    add("CALLERS/XREFS_TO_START=%d" % len(refs))
    for ref in refs[:MAX_XREFS]:
        func = owner(ref)
        if func:
            add("  FROM 0x%X | FUNC 0x%X-0x%X %s | %s" % (
                ref, func[0], func[1], clean(func[2]), disasm(ref)
            ))
        else:
            add("  FROM 0x%X | %s" % (ref, disasm(ref)))

def dump_function(ea, label):
    add("=" * 96)
    add("TARGET: " + label)
    func = ida_funcs.get_func(ea)
    if func is None or func.start_ea != ea:
        func = ida_funcs.get_func(ea)
    if func is None:
        add("FUNCTION_NOT_DEFINED_AT_0x%X" % ea)
        add("")
        return

    start, end = func.start_ea, func.end_ea
    name = idc.get_func_name(start) or ("sub_%X" % start)
    add("FUNCTION 0x%X-0x%X | %s" % (start, end, clean(name)))
    dump_callers(start)

    call_targets = set()
    count = 0
    add("DISASSEMBLY")
    for insn_ea in idautils.FuncItems(start):
        if count >= MAX_INSTRUCTIONS:
            add("  ... DISASSEMBLY_TRUNCATED at %d instructions" % MAX_INSTRUCTIONS)
            break
        add("  0x%X  %s" % (insn_ea, disasm(insn_ea)))
        count += 1
        try:
            for target in idautils.CodeRefsFrom(insn_ea, False):
                call_targets.add(target)
        except Exception:
            pass

    add("DIRECT_CODE_TARGETS=%d" % len(call_targets))
    for target in sorted(call_targets):
        target_func = owner(target)
        if target_func:
            add("  0x%X | FUNC 0x%X-0x%X %s" % (
                target, target_func[0], target_func[1], clean(target_func[2])
            ))
        else:
            add("  0x%X | %s" % (target, disasm(target)))

    if ida_hexrays is not None:
        add("PSEUDOCODE")
        try:
            if ida_hexrays.init_hexrays_plugin():
                cfunc = ida_hexrays.decompile(start)
                if cfunc is None:
                    add("  DECOMPILE_RETURNED_NONE")
                else:
                    code = str(cfunc)
                    if len(code) > MAX_PSEUDOCODE_CHARS:
                        code = code[:MAX_PSEUDOCODE_CHARS] + "\n/* PSEUDOCODE_TRUNCATED */"
                    add(code)
            else:
                add("  HEXRAYS_PLUGIN_NOT_INITIALIZED")
        except Exception:
            add("  DECOMPILE_ERROR")
            add(traceback.format_exc())
    else:
        add("PSEUDOCODE: IDA_HEXRAYS_IMPORT_UNAVAILABLE")
    add("")

def dump_callsite(ea, label):
    add("-" * 96)
    add("CALLSITE 0x%X | %s" % (ea, label))
    func = owner(ea)
    if func:
        add("OWNER=0x%X-0x%X %s" % (func[0], func[1], clean(func[2])))
    for off in range(-5, 5):
        here = ea + off * 4
        if here >= 0:
            add("  0x%X  %s" % (here, disasm(here)))
    add("")

def dump_relevant_strings():
    add("=" * 96)
    add("RELEVANT STRINGS AND THEIR XREFS")
    add("Tokens: " + ", ".join(STRING_TOKENS))
    matches = 0
    try:
        string_items = idautils.Strings()
        string_items.setup(strtypes=[idc.STRTYPE_C, idc.STRTYPE_C_16], minlen=4)
        for item in string_items:
            value = str(item)
            low = value.lower()
            if not any(token.lower() in low for token in STRING_TOKENS):
                continue
            matches += 1
            if matches > MAX_MATCHING_STRINGS:
                add("STRING_MATCH_LIMIT_REACHED=%d" % MAX_MATCHING_STRINGS)
                break
            add("STRING 0x%X | %s" % (item.ea, clean(value, 500)))
            try:
                refs = list(idautils.XrefsTo(item.ea))
            except Exception:
                refs = []
            add("  XREF_COUNT=%d" % len(refs))
            for xr in refs[:30]:
                func = owner(xr.frm)
                if func:
                    add("  FROM 0x%X | FUNC 0x%X %s | %s" % (
                        xr.frm, func[0], clean(func[2]), disasm(xr.frm)
                    ))
                else:
                    add("  FROM 0x%X | %s" % (xr.frm, disasm(xr.frm)))
    except Exception:
        add("STRING_ENUMERATION_ERROR")
        add(traceback.format_exc())
    add("MATCHING_STRINGS_REPORTED=%d" % min(matches, MAX_MATCHING_STRINGS))
    add("")

def dump_names():
    add("=" * 96)
    add("EXISTING SYMBOL NAMES MATCHING KEY/PAK/IOSTORE TERMS")
    terms = ("encryption", "aes", "keychain", "key_chain", "iostore", "pak", "guid")
    found = 0
    try:
        for ea, name in idautils.Names():
            low = name.lower()
            if not any(term in low for term in terms):
                continue
            found += 1
            if found <= 500:
                func = ida_funcs.get_func(ea)
                kind = "FUNC" if func and func.start_ea == ea else "DATA/OTHER"
                add("  0x%X | %s | %s" % (ea, kind, clean(name, 300)))
    except Exception:
        add("NAME_ENUMERATION_ERROR")
        add(traceback.format_exc())
    add("MATCHING_NAMES=%d" % found)
    add("")

def main():
    add("SILVER PALACE IOSTORE KEY MANAGER / ZERO-GUID TRACE")
    add("=" * 96)
    add("Database=%s" % clean(idc.get_root_filename(), 500))
    add("ImageBase=0x%X" % ida_nalt.get_imagebase())
    add("Read-only apart from guarded IDB function-name updates. No byte patches, process attachment, live-memory reads, or core scan.")
    add("Primary goal: identify the registry/manager behind IAS GUID:key dispatch and the separate zero-GUID Default-key route.")
    add("")

    dump_rename_plan()

    for ea, label in TRACE_FUNCTIONS:
        dump_function(ea, label)

    for ea, label in TARGET_CALLSITES:
        dump_callsite(ea, label)

    dump_relevant_strings()
    dump_names()

    report = "\n".join(lines) + "\n"
    try:
        with open(OUTPUT, "w", encoding="utf-8") as handle:
            handle.write(report)
        add("REPORT_SAVED=" + OUTPUT)
    except Exception:
        add("REPORT_SAVE_ERROR")
        add(traceback.format_exc())

    try:
        subprocess.run(["pbcopy"], input=report, text=True, check=True)
        add("CLIPBOARD=YES")
    except Exception as exc:
        add("CLIPBOARD=NO: " + clean(exc))

    print("\n".join(lines[-30:]))

main()
