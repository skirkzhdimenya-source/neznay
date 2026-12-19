import os
import re
import subprocess
import traceback

import ida_funcs
import ida_nalt
import idautils
import idc

OUTPUT = "/tmp/SilverPalace_DefaultAES_Callback_IDA.txt"
STRONG_PATTERN = re.compile(
    r"(pak.?encrypt|encrypt.?pak|encryption.?key|key.?chain|named.?aes|"
    r"io.?store|aes.?key|decrypt.?data|crypto.?key|"
    r"failed to find requested encryption key)",
    re.IGNORECASE
)
DEFAULT_PATTERN = re.compile(r"\bdefault\b", re.IGNORECASE)
IMPORT_PATTERN = re.compile(
    r"(crypt|aes|keychain|security|secitem|commoncrypto|cccrypt|"
    r"pak|io.?store|encryption)",
    re.IGNORECASE
)
NAME_PATTERN = re.compile(
    r"(pak.*encrypt|encrypt.*pak|key.?chain|named.?aes|"
    r"io.?store|aes.*key|key.*aes|crypto)",
    re.IGNORECASE
)

lines = []
def add(value=""):
    lines.append(str(value))

def safe_text(value, limit=320):
    value = str(value).replace("\r", " ").replace("\n", " ")
    return value if len(value) <= limit else value[:limit] + "...[TRUNCATED]"

def function_label(ea):
    func = ida_funcs.get_func(ea)
    if func is None:
        return None
    start = func.start_ea
    return (start, idc.get_func_name(start) or "sub_%X" % start)

def main():
    add("SILVER PALACE DEFAULT AES CALLBACK STATIC XREF REPORT")
    add("=====================================================")
    add("Database=" + safe_text(ida_nalt.get_root_filename(), 500))
    add("ImageBase=0x%X" % ida_nalt.get_imagebase())
    add("This script is read-only. It does not rename or patch IDA items.")
    add("")

    function_refs = {}
    strong_count = 0
    default_count = 0
    all_strings = 0

    try:
        string_items = list(idautils.Strings())
    except Exception:
        string_items = []
        add("STRING_ENUMERATION_ERROR")
        add(traceback.format_exc())

    strong_records = []
    default_records = []

    for item in string_items:
        all_strings += 1
        ea = item.ea
        try:
            value = str(item)
        except Exception:
            continue

        is_strong = bool(STRONG_PATTERN.search(value))
        is_default = bool(DEFAULT_PATTERN.search(value))
        if not is_strong and not is_default:
            continue

        try:
            xrefs = list(idautils.XrefsTo(ea))
        except Exception:
            xrefs = []

        record = (ea, value, xrefs)
        if is_strong:
            strong_records.append(record)
            strong_count += 1
        elif is_default:
            default_records.append(record)
            default_count += 1

        for xref in xrefs:
            label = function_label(xref.frm)
            if label is None:
                continue
            start, name = label
            bucket = function_refs.setdefault(start, {"name": name, "strings": set()})
            bucket["strings"].add(value)

    add("STRING INVENTORY")
    add("-----------------")
    add("Total IDA strings enumerated=" + str(all_strings))
    add("Strong Pak/AES/KeyChain strings=" + str(strong_count))
    add("Default strings=" + str(default_count))
    add("")

    add("STRONG STRING XREFS (first 400)")
    add("--------------------------------")
    for ea, value, xrefs in strong_records[:400]:
        add("STRING 0x%X | xrefs=%d | %s" % (ea, len(xrefs), safe_text(value)))
        for xref in xrefs[:16]:
            label = function_label(xref.frm)
            if label:
                add("  FUNC 0x%X | %s | REF=0x%X" % (label[0], safe_text(label[1], 180), xref.frm))
            else:
                add("  NONFUNC_REF=0x%X" % xref.frm)
    if len(strong_records) > 400:
        add("STRONG_STRINGS_TRUNCATED at 400")
    add("")

    add("DEFAULT STRING XREFS (first 120)")
    add("---------------------------------")
    for ea, value, xrefs in default_records[:120]:
        add("STRING 0x%X | xrefs=%d | %s" % (ea, len(xrefs), safe_text(value)))
        for xref in xrefs[:8]:
            label = function_label(xref.frm)
            if label:
                add("  FUNC 0x%X | %s | REF=0x%X" % (label[0], safe_text(label[1], 180), xref.frm))
            else:
                add("  NONFUNC_REF=0x%X" % xref.frm)
    if len(default_records) > 120:
        add("DEFAULT_STRINGS_TRUNCATED at 120")
    add("")

    add("FUNCTIONS REFERENCING STRONG STRINGS")
    add("-------------------------------------")
    ranked_functions = sorted(
        function_refs.items(),
        key=lambda pair: (-len(pair[1]["strings"]), pair[0])
    )
    add("Unique functions=" + str(len(ranked_functions)))
    for start, info in ranked_functions[:250]:
        add("FUNC 0x%X | %s | matched_strings=%d" % (
            start, safe_text(info["name"], 180), len(info["strings"])
        ))
        for value in sorted(info["strings"], key=str.lower)[:12]:
            add("  STR " + safe_text(value))
    if len(ranked_functions) > 250:
        add("FUNCTIONS_TRUNCATED at 250")
    add("")

    add("IMPORTS MATCHING CRYPTO / KEY / PAK TERMS")
    add("-----------------------------------------")
    import_records = []
    try:
        module_count = ida_nalt.get_import_module_qty()
        for module_index in range(module_count):
            module_name = ida_nalt.get_import_module_name(module_index) or ""
            def import_callback(ea, name, ordinal):
                imported_name = name or ""
                if IMPORT_PATTERN.search(imported_name) or IMPORT_PATTERN.search(module_name):
                    import_records.append((ea, module_name, imported_name, ordinal))
                return True
            ida_nalt.enum_import_names(module_index, import_callback)
    except Exception:
        add("IMPORT_ENUMERATION_ERROR")
        add(traceback.format_exc())

    add("Matched imports=" + str(len(import_records)))
    for ea, module_name, imported_name, ordinal in import_records[:300]:
        add("IMPORT 0x%X | %s | %s | ordinal=%s" % (
            ea, safe_text(module_name, 120), safe_text(imported_name, 180), ordinal
        ))
    if len(import_records) > 300:
        add("IMPORTS_TRUNCATED at 300")
    add("")

    add("NAMED FUNCTIONS MATCHING CRYPTO / KEY / PAK TERMS")
    add("-------------------------------------------------")
    named_records = []
    for ea, name in idautils.Names():
        if NAME_PATTERN.search(name or ""):
            label = function_label(ea)
            if label:
                named_records.append(label)
            else:
                named_records.append((ea, name))
    named_records = sorted(set(named_records))
    add("Matched named functions/symbols=" + str(len(named_records)))
    for ea, name in named_records[:300]:
        add("NAME 0x%X | %s" % (ea, safe_text(name, 220)))
    if len(named_records) > 300:
        add("NAMES_TRUNCATED at 300")
    add("")

    report = "\n".join(lines) + "\n"
    with open(OUTPUT, "w", encoding="utf-8") as output_file:
        output_file.write(report)

    try:
        process = subprocess.Popen(
            ["/usr/bin/pbcopy"],
            stdin=subprocess.PIPE
        )
        process.communicate(report.encode("utf-8"))
        clipboard = "YES" if process.returncode == 0 else "NO"
    except Exception as exc:
        clipboard = "NO: " + safe_text(exc)

    print("Saved: " + OUTPUT)
    print("Clipboard: " + clipboard)
    print("Strings: %d | strong matches: %d | default matches: %d" % (
        all_strings, strong_count, default_count
    ))
    print("Functions referencing strong strings: %d" % len(ranked_functions))
    print("Matching imports: %d | named functions/symbols: %d" % (
        len(import_records), len(named_records)
    ))

main()
