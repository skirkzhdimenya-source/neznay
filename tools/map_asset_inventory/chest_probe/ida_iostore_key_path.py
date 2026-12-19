import os
import re
import subprocess
import traceback

import ida_bytes
import ida_funcs
import ida_nalt
import ida_segment
import idautils
import idc

OUTPUT = "/tmp/SilverPalace_IoStore_KeyPath_IDA.txt"

TARGET_STRING_RE = re.compile(
    r"(ReadPakEncryptionGuidDigits|GetPakEncryptionKey|GetRegisterEncryptionKey|"
    r"RegisterEncryptionKey|TryGetKey|ContainsKey|GetPrincipalEncryptionKey|FEncryptionKeyManager|FCoreDelegates|FNamedAESKey|"
    r"pak.?encrypt|encrypt.?pak|encryption.?key|io.?store|"
    r"aes.?256|aes.?128|aes.?key|cryptokey|decrypt.?data)",
    re.IGNORECASE
)
SOURCE_PATH_RE = re.compile(
    r"Runtime/(Core|PakFile|IoStore|Serialization|CoreUObject)/",
    re.IGNORECASE
)
SYMBOL_RE = re.compile(
    r"(GetPakEncryptionKeyDelegate|GetRegisterEncryptionKeyMulticastDelegate|"
    r"RegisterEncryptionKey|TryGetKey|ContainsKey|GetPrincipalEncryptionKey|FEncryptionKeyManager|FNamedAESKey|"
    r"ReadPakEncryptionGuidDigits|IoStore|PakFile|EncryptionKey|AES.?Key|"
    r"DecryptData|DecryptBuffer)",
    re.IGNORECASE
)
IMPORT_RE = re.compile(
    r"(CCCrypt|Cryptor|AES|CommonCrypto|CryptoKit|EVP_Decrypt|"
    r"SecItemCopyMatching|SecItemAdd|SecItemUpdate)",
    re.IGNORECASE
)

lines = []

def add(value=""):
    lines.append(str(value))

def clean(value, limit=280):
    value = str(value).replace("\r", " ").replace("\n", " ")
    return value if len(value) <= limit else value[:limit] + "...[TRUNCATED]"

def segment_info(ea):
    seg = ida_segment.getseg(ea)
    if seg is None:
        return "SEG=<none>"
    name = idc.get_segm_name(ea) or "?"
    cls = idc.get_segm_class(ea) or "?"
    return "SEG=%s CLASS=%s RANGE=0x%X-0x%X" % (
        name, cls, seg.start_ea, seg.end_ea
    )

def owner(ea):
    func = ida_funcs.get_func(ea)
    if func is None:
        return None
    start = func.start_ea
    return (start, func.end_ea, idc.get_func_name(start) or ("sub_%X" % start))

def flags_info(ea):
    try:
        flags = ida_bytes.get_flags(ea)
        if ida_bytes.is_code(flags):
            kind = "CODE"
        elif ida_bytes.is_data(flags):
            kind = "DATA"
        else:
            kind = "UNKNOWN"
        return "FLAGS=0x%X ITEM=%s ITEM_SIZE=%d" % (
            flags, kind, ida_bytes.get_item_size(ea)
        )
    except Exception as exc:
        return "FLAGS_ERROR=" + clean(exc)

def disasm(ea):
    try:
        return clean(idc.generate_disasm_line(ea, 0) or "<no disasm>", 220)
    except Exception as exc:
        return "DISASM_ERROR=" + clean(exc)

def hex_bytes(ea, count=24):
    try:
        value = ida_bytes.get_bytes(ea, count)
        return value.hex() if value else "<unmapped>"
    except Exception as exc:
        return "ERROR:" + clean(exc)

def xref_kind(xref):
    try:
        return "TYPE=%d" % int(xref.type)
    except Exception:
        return "TYPE=?"

def function_summary(start, end, name):
    callers = set()
    callees = set()
    refs = []
    try:
        for item_ea in idautils.FuncItems(start):
            for dest in idautils.CodeRefsFrom(item_ea, False):
                dest_owner = owner(dest)
                if dest_owner:
                    callees.add(dest_owner[0])
            for dest in idautils.DataRefsFrom(item_ea):
                refs.append(dest)
    except Exception:
        pass
    try:
        for src in idautils.CodeRefsTo(start, False):
            src_owner = owner(src)
            if src_owner:
                callers.add(src_owner[0])
    except Exception:
        pass
    return callers, callees, refs

def main():
    add("SILVER PALACE IOSTORE / AES KEY-PATH STATIC TRACE")
    add("=================================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 500))
    add("ImageBase=0x%X" % ida_nalt.get_imagebase())
    add("Read-only: no renames, patches, process attachment, or core scan.")
    add("")

    add("SEGMENTS")
    add("--------")
    for seg_ea in idautils.Segments():
        seg = ida_segment.getseg(seg_ea)
        if seg is None:
            continue
        name = idc.get_segm_name(seg_ea) or "?"
        cls = idc.get_segm_class(seg_ea) or "?"
        if cls.lower() in ("code", "data") or "text" in name.lower() or "const" in name.lower():
            add("0x%X-0x%X | %s | %s" % (
                seg.start_ea, seg.end_ea, name, cls
            ))
    add("")

    string_records = []
    targeted_count = 0
    source_path_count = 0
    try:
        strings = list(idautils.Strings())
    except Exception:
        strings = []
        add("STRING_ENUMERATION_ERROR")
        add(traceback.format_exc())

    for item in strings:
        try:
            value = str(item)
        except Exception:
            continue
        if not TARGET_STRING_RE.search(value) and not SOURCE_PATH_RE.search(value):
            continue
        ea = item.ea
        try:
            xrefs = list(idautils.XrefsTo(ea))
        except Exception:
            xrefs = []
        string_records.append((ea, value, xrefs))
        targeted_count += 1
        if SOURCE_PATH_RE.search(value):
            source_path_count += 1

    add("TARGET STRING INVENTORY")
    add("------------------------")
    add("All IDA strings=%d | targeted=%d | UE source paths=%d" % (
        len(strings), targeted_count, source_path_count
    ))
    add("The word 'Default' by itself is deliberately not a target.")
    add("")

    function_hits = {}
    nonfunction_refs = []

    for ea, value, xrefs in string_records:
        add("STRING 0x%X | xrefs=%d | %s" % (
            ea, len(xrefs), clean(value, 360)
        ))
        for xref in xrefs[:40]:
            src = xref.frm
            func = owner(src)
            ref_line = "  REF 0x%X | %s | %s | %s" % (
                src, xref_kind(xref), segment_info(src), flags_info(src)
            )
            if func:
                start, end, name = func
                add(ref_line + " | FUNC=0x%X-0x%X %s" % (start, end, clean(name)))
                bucket = function_hits.setdefault(start, {
                    "end": end, "name": name, "strings": set(), "refs": set()
                })
                bucket["strings"].add(value)
                bucket["refs"].add(src)
            else:
                add(ref_line)
                add("    DISASM " + disasm(src))
                add("    BYTES " + hex_bytes(src))
                nonfunction_refs.append((ea, src, value))
                try:
                    chain = list(idautils.XrefsTo(src))[:12]
                except Exception:
                    chain = []
                for item in chain:
                    chain_owner = owner(item.frm)
                    if chain_owner:
                        add("    BACKREF 0x%X | FUNC=0x%X %s | %s" % (
                            item.frm, chain_owner[0], clean(chain_owner[2]), xref_kind(item)
                        ))
                        bucket = function_hits.setdefault(chain_owner[0], {
                            "end": chain_owner[1], "name": chain_owner[2],
                            "strings": set(), "refs": set()
                        })
                        bucket["strings"].add("[xref-chain] " + value)
                        bucket["refs"].add(item.frm)
                    else:
                        add("    BACKREF 0x%X | %s | %s" % (
                            item.frm, xref_kind(item), segment_info(item.frm)
                        ))
        if len(xrefs) > 40:
            add("  XREFS_TRUNCATED at 40")
        add("")

    add("TARGETED SYMBOLS / FUNCTIONS")
    add("-----------------------------")
    symbols = []
    try:
        for ea, name in idautils.Names():
            if SYMBOL_RE.search(name or ""):
                func = owner(ea)
                if func:
                    symbols.append((func[0], func[1], func[2]))
                else:
                    symbols.append((ea, ea, name))
    except Exception:
        add("SYMBOL_ENUMERATION_ERROR")
        add(traceback.format_exc())
    symbols = sorted(set(symbols))
    add("Matched symbols=%d" % len(symbols))
    for start, end, name in symbols:
        add("SYMBOL 0x%X-0x%X | %s | %s" % (
            start, end, clean(name), segment_info(start)
        ))
    add("")

    add("CRYPTO IMPORT CALLSITES")
    add("------------------------")
    import_count = 0
    try:
        module_count = ida_nalt.get_import_module_qty()
        for module_index in range(module_count):
            module_name = ida_nalt.get_import_module_name(module_index) or ""
            def import_callback(ea, name, ordinal):
                nonlocal import_count
                import_name = name or ""
                if not IMPORT_RE.search(import_name) and not IMPORT_RE.search(module_name):
                    return True
                import_count += 1
                add("IMPORT 0x%X | %s | %s | ordinal=%s" % (
                    ea, clean(module_name, 160), clean(import_name, 200), ordinal
                ))
                try:
                    refs = list(idautils.XrefsTo(ea))
                except Exception:
                    refs = []
                for xref in refs[:30]:
                    func = owner(xref.frm)
                    if func:
                        add("  CALLSITE 0x%X | FUNC=0x%X %s | %s" % (
                            xref.frm, func[0], clean(func[2]), xref_kind(xref)
                        ))
                        bucket = function_hits.setdefault(func[0], {
                            "end": func[1], "name": func[2], "strings": set(), "refs": set()
                        })
                        bucket["strings"].add("[crypto-import] " + import_name)
                        bucket["refs"].add(xref.frm)
                    else:
                        add("  CALLSITE 0x%X | %s | %s | %s" % (
                            xref.frm, segment_info(xref.frm), flags_info(xref.frm), disasm(xref.frm)
                        ))
                return True
            ida_nalt.enum_import_names(module_index, import_callback)
    except Exception:
        add("IMPORT_ENUMERATION_ERROR")
        add(traceback.format_exc())
    add("Matched imports=%d" % import_count)
    add("")

    add("FUNCTION CROSS-REFERENCE GRAPH")
    add("-------------------------------")
    ranked = sorted(
        function_hits.items(),
        key=lambda pair: (-len(pair[1]["strings"]), pair[0])
    )
    add("Functions reached from targeted strings/imports/xref chains=%d" % len(ranked))
    for start, info in ranked[:160]:
        callers, callees, data_refs = function_summary(start, info["end"], info["name"])
        add("FUNC 0x%X-0x%X | %s | matched=%d callers=%d callees=%d" % (
            start, info["end"], clean(info["name"]), len(info["strings"]),
            len(callers), len(callees)
        ))
        for value in sorted(info["strings"], key=str.lower)[:20]:
            add("  VIA " + clean(value, 240))
        add("  CALLERS " + ", ".join("0x%X" % ea for ea in sorted(callers)[:24]))
        add("  CALLEES " + ", ".join("0x%X" % ea for ea in sorted(callees)[:32]))
        if len(callees) > 32:
            add("  CALLEES_TRUNCATED at 32")
    if len(ranked) > 160:
        add("FUNCTION_GRAPH_TRUNCATED at 160")
    add("")

    add("DISASSEMBLY OF TOP CANDIDATE FUNCTIONS")
    add("---------------------------------------")
    for start, info in ranked[:35]:
        add("FUNCTION 0x%X | %s" % (start, clean(info["name"])))
        count = 0
        try:
            for item_ea in idautils.FuncItems(start):
                add("  0x%X  %s" % (item_ea, disasm(item_ea)))
                count += 1
                if count >= 100:
                    add("  INSTRUCTIONS_TRUNCATED at 100")
                    break
        except Exception as exc:
            add("  DISASSEMBLY_ERROR " + clean(exc))
        add("")

    report = "\n".join(lines) + "\n"
    with open(OUTPUT, "w", encoding="utf-8") as output_file:
        output_file.write(report)

    try:
        process = subprocess.Popen(["/usr/bin/pbcopy"], stdin=subprocess.PIPE)
        process.communicate(report.encode("utf-8"))
        clipboard = "YES" if process.returncode == 0 else "NO"
    except Exception as exc:
        clipboard = "NO: " + clean(exc)

    print("Saved: " + OUTPUT)
    print("Clipboard: " + clipboard)
    print("Target strings: %d | source paths: %d" % (
        targeted_count, source_path_count
    ))
    print("Function candidates: %d | crypto imports: %d" % (
        len(ranked), import_count
    ))
    print("Non-function xrefs: %d" % len(nonfunction_refs))

main()
