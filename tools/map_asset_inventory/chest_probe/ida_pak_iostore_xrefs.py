import re
import struct
import subprocess
import traceback

import ida_bytes
import ida_funcs
import ida_nalt
import ida_segment
import idautils
import idc

OUTPUT = "/tmp/SilverPalace_Pak_IoStore_Xrefs_IDA.txt"

NAME_RE = re.compile(
    r"(pak|io.?store|encrypt|aes|key.?chain|named.?aes|"
    r"readpakencrypt|mount.?container|container.?key)",
    re.IGNORECASE
)
DIRECT_FUNCTIONS = (0x104A3DE18, 0x104A36CC0)
MAX_XREFS_PER_NAME = 200
MAX_DATA_BACKREFS = 100
MAX_FUNCTIONS = 90
MAX_INSTRUCTIONS_PER_FUNCTION = 360

lines = []
function_hits = {}
data_records_seen = set()
pointer_targets_seen = set()

def add(value=""):
    lines.append(str(value))

def clean(value, limit=320):
    value = str(value).replace("\r", " ").replace("\n", " ")
    return value if len(value) <= limit else value[:limit] + "...[TRUNCATED]"

def seg_name(ea):
    return idc.get_segm_name(ea) or "?"

def seg_range(ea):
    seg = ida_segment.getseg(ea)
    if seg is None:
        return "SEG=<none>"
    return "SEG=%s RANGE=0x%X-0x%X" % (
        seg_name(ea), seg.start_ea, seg.end_ea
    )

def owner(ea):
    func = ida_funcs.get_func(ea)
    if func is None:
        return None
    start = func.start_ea
    return (start, func.end_ea, idc.get_func_name(start) or ("sub_%X" % start))

def add_function(ea, via):
    func = owner(ea)
    if func is None:
        return None
    start, end, name = func
    item = function_hits.setdefault(start, {
        "end": end, "name": name, "via": set(), "refs": set()
    })
    item["via"].add(clean(via, 220))
    item["refs"].add(ea)
    return func

def disasm(ea):
    try:
        return clean(idc.generate_disasm_line(ea, 0) or "<no disasm>", 220)
    except Exception as exc:
        return "DISASM_ERROR=" + clean(exc)

def read_bytes(ea, size):
    try:
        return ida_bytes.get_bytes(ea, size)
    except Exception:
        return None

def read_string(ea):
    seg = seg_name(ea)
    raw = read_bytes(ea, 1024)
    if not raw:
        return "<unreadable>"
    if "ustring" in seg.lower():
        end = None
        for i in range(0, len(raw) - 1, 2):
            if raw[i:i + 2] == b"\x00\x00":
                end = i
                break
        if end is None:
            end = len(raw)
        try:
            return raw[:end].decode("utf-16-le", errors="replace")
        except Exception:
            return "<utf16-decode-error>"
    end = raw.find(b"\x00")
    if end < 0:
        end = len(raw)
    try:
        return raw[:end].decode("utf-8", errors="replace")
    except Exception:
        return "<string-decode-error>"

def qword_at(ea):
    try:
        return ida_bytes.get_qword(ea)
    except Exception:
        return None

def record_data_refs(record_ea, label):
    if record_ea in data_records_seen:
        return
    data_records_seen.add(record_ea)
    raw = read_bytes(record_ea, 0x20)
    if not raw or len(raw) < 0x20:
        add("  DATA_RECORD 0x%X | %s | <unreadable>" % (record_ea, label))
        return
    try:
        p0, n1, n2, p1, p2 = struct.unpack("<QIIQQ", raw)
    except Exception:
        add("  DATA_RECORD 0x%X | %s | BYTES=%s" % (
            record_ea, label, raw.hex()
        ))
        return

    add("  DATA_RECORD 0x%X | %s" % (record_ea, label))
    add("    +0x00=0x%X +0x08=%u +0x0C=%u +0x10=0x%X +0x18=0x%X" % (
        p0, n1, n2, p1, p2
    ))
    add("    RAW=" + raw.hex())

    for offset, value in ((0x00, p0), (0x10, p1), (0x18, p2)):
        if not value:
            continue
        target = value & ~0xF
        seg = ida_segment.getseg(target)
        if seg is None:
            continue
        if target not in pointer_targets_seen:
            pointer_targets_seen.add(target)
            add("    POINTER_TARGET +0x%X -> 0x%X | %s" % (
                offset, target, seg_range(target)
            ))
        try:
            refs = list(idautils.XrefsTo(target))
        except Exception:
            refs = []
        for xref in refs[:MAX_DATA_BACKREFS]:
            func = add_function(xref.frm, "data-pointer 0x%X +0x%X" % (
                record_ea, offset
            ))
            if func:
                add("      PTR_XREF 0x%X -> FUNC 0x%X %s | %s" % (
                    xref.frm, func[0], clean(func[2]), seg_range(xref.frm)
                ))
            else:
                add("      PTR_XREF 0x%X | %s | %s" % (
                    xref.frm, seg_range(xref.frm), disasm(xref.frm)
                ))

def inspect_xref(xref, symbol_ea, symbol_name, symbol_text):
    src = xref.frm
    func = add_function(src, "%s @0x%X" % (symbol_name, symbol_ea))
    if func:
        add("  XREF 0x%X | FUNC 0x%X-0x%X %s | %s | %s" % (
            src, func[0], func[1], clean(func[2]), seg_range(src), disasm(src)
        ))
        return

    add("  XREF 0x%X | NONFUNC | %s | %s" % (
        src, seg_range(src), disasm(src)
    ))
    try:
        backrefs = list(idautils.XrefsTo(src))
    except Exception:
        backrefs = []
    for back in backrefs[:MAX_DATA_BACKREFS]:
        back_func = add_function(back.frm, "backref from 0x%X for %s" % (
            src, symbol_name
        ))
        if back_func:
            add("    BACKREF 0x%X | FUNC 0x%X %s | %s" % (
                back.frm, back_func[0], clean(back_func[2]), disasm(back.frm)
            ))
        else:
            add("    BACKREF 0x%X | %s | %s" % (
                back.frm, seg_range(back.frm), disasm(back.frm)
            ))
    if "const" in seg_name(src).lower():
        record_data_refs(src, "%s -> %s" % (symbol_name, symbol_text[:100]))

def main():
    add("SILVER PALACE PAK / IOSTORE SYMBOL XREF TRACE")
    add("==============================================")
    add("Database=" + clean(ida_nalt.get_root_filename(), 500))
    add("ImageBase=0x%X" % ida_nalt.get_imagebase())
    add("Read-only: no renames, patches, process attachment, or core scan.")
    add("")

    symbols = []
    try:
        for ea, name in idautils.Names():
            if NAME_RE.search(name or ""):
                symbols.append((ea, name))
    except Exception:
        add("NAME_ENUMERATION_ERROR")
        add(traceback.format_exc())

    symbols = sorted(set(symbols))
    add("MATCHED SYMBOLS")
    add("----------------")
    add("Count=%d" % len(symbols))
    for ea, name in symbols:
        text_value = read_string(ea)
        add("SYMBOL 0x%X | %s | %s | TEXT=%s" % (
            ea, clean(name), seg_range(ea), clean(text_value, 500)
        ))
        try:
            refs = list(idautils.XrefsTo(ea))
        except Exception:
            refs = []
        add("  XREF_COUNT=%d" % len(refs))
        for xref in refs[:MAX_XREFS_PER_NAME]:
            inspect_xref(xref, ea, name, text_value)
        if len(refs) > MAX_XREFS_PER_NAME:
            add("  XREFS_TRUNCATED at %d" % MAX_XREFS_PER_NAME)
        add("")

    add("DIRECT ENGINE STARTUP FUNCTIONS")
    add("-------------------------------")
    for ea in DIRECT_FUNCTIONS:
        func = owner(ea)
        if func is None:
            add("FUNCTION 0x%X | NOT_DEFINED" % ea)
            continue
        start, end, name = func
        add("FUNCTION 0x%X-0x%X | %s | %s" % (
            start, end, clean(name), seg_range(start)
        ))
        add_function(start, "explicit startup candidate")
        count = 0
        for item_ea in idautils.FuncItems(start):
            add("  0x%X  %s" % (item_ea, disasm(item_ea)))
            count += 1
            if count >= MAX_INSTRUCTIONS_PER_FUNCTION:
                add("  INSTRUCTIONS_TRUNCATED at %d" % MAX_INSTRUCTIONS_PER_FUNCTION)
                break
        add("")

    add("FUNCTIONS REACHED FROM PAK / IOSTORE SYMBOL XREFS")
    add("-------------------------------------------------")
    ranked = sorted(
        function_hits.items(),
        key=lambda pair: (-len(pair[1]["via"]), pair[0])
    )
    add("Unique functions=%d" % len(ranked))
    for start, info in ranked[:MAX_FUNCTIONS]:
        add("FUNC 0x%X-0x%X | %s | routes=%d" % (
            start, info["end"], clean(info["name"]), len(info["via"])
        ))
        for via in sorted(info["via"], key=str.lower)[:30]:
            add("  VIA " + via)
        add("")

    add("FULL DISASSEMBLY OF XREF FUNCTIONS")
    add("-----------------------------------")
    for start, info in ranked[:MAX_FUNCTIONS]:
        add("FUNCTION 0x%X | %s" % (start, clean(info["name"])))
        count = 0
        for item_ea in idautils.FuncItems(start):
            add("  0x%X  %s" % (item_ea, disasm(item_ea)))
            count += 1
            if count >= MAX_INSTRUCTIONS_PER_FUNCTION:
                add("  INSTRUCTIONS_TRUNCATED at %d" % MAX_INSTRUCTIONS_PER_FUNCTION)
                break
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
    print("Matched symbols: %d | XREF functions: %d | data records: %d" % (
        len(symbols), len(ranked), len(data_records_seen)
    ))

main()
