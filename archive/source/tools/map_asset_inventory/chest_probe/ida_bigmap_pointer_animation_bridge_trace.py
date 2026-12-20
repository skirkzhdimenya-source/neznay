import os
import datetime
import traceback
import subprocess
import idaapi
import ida_bytes
import ida_funcs
import ida_name
import ida_segment
import idautils
import idc

TOKENS = (
    "SPUserWidgetBase",
    "WidgetAnimationPlayerDataExtension",
    "WidgetAnimation",
    "PlayAnimation",
    "PlayAnimationForward",
    "PlayAnimationReverse",
    "StopAnimation",
    "AnimationInfoByName",
    "AnimationObjectByName",
    "Map_Loop",
    "Track_In",
    "Track_Out",
)
CHUNK_SIZE = 0x800000
MAX_HITS_PER_TOKEN = 100
OUTPUT_PATH = "/tmp/SilverPalace_IDA_BigMap_Pointer_Animation_Bridge_Trace_20261220.txt"

def clean(value):
    return str(value).replace("\\", "/").replace("\n", " ").replace("\r", " ")

def function_for(ea):
    func = ida_funcs.get_func(ea)
    if func is None:
        return None
    name = ida_name.get_name(func.start_ea) or idc.get_func_name(func.start_ea)
    return func.start_ea, name or "<?>"

def main():
    image_base = idaapi.get_imagebase()
    lines = [
        "SILVER PALACE BIGMAP POINTER ANIMATION NATIVE BRIDGE TRACE",
        "==========================================================",
        "READ_ONLY: no IDB renames, comments, patches, process attachment, live-memory reads, or game writes.",
        "Database: " + clean(idaapi.get_root_filename()),
        "ImageBase: 0x%X" % image_base,
        "Generated: " + datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "Search encodings: ASCII and UTF-16LE",
        "Search terms: " + ", ".join(TOKENS),
        "Raw segment scan chunk size: 0x%X" % CHUNK_SIZE,
        "",
    ]
    raw_hits = {token: [] for token in TOKENS}
    segment_info = []
    unreadable_chunks = 0
    scanned_bytes = 0
    for seg_start in idautils.Segments():
        seg = ida_segment.getseg(seg_start)
        if seg is None or not (seg.perm & ida_segment.SEGPERM_READ):
            continue
        seg_name = ida_segment.get_segm_name(seg.start_ea)
        seg_size = seg.end_ea - seg.start_ea
        segment_info.append((seg_name, seg.start_ea, seg.end_ea, seg_size))
        offset = 0
        while offset < seg_size:
            request_size = min(CHUNK_SIZE + 128, seg_size - offset)
            data = ida_bytes.get_bytes(seg.start_ea + offset, request_size)
            if not data:
                unreadable_chunks += 1
                offset += CHUNK_SIZE
                continue
            data = bytes(data)
            scanned_bytes += len(data)
            lower = data.lower()
            for token in TOKENS:
                if len(raw_hits[token]) >= MAX_HITS_PER_TOKEN:
                    continue
                encodings = (("ASCII", token.encode("ascii")), ("UTF16LE", token.encode("utf-16le")))
                for encoding, needle in encodings:
                    needle = needle.lower()
                    pos = 0
                    while len(raw_hits[token]) < MAX_HITS_PER_TOKEN:
                        found = lower.find(needle, pos)
                        if found < 0:
                            break
                        if found < CHUNK_SIZE or offset + CHUNK_SIZE >= seg_size:
                            ea = seg.start_ea + offset + found
                            raw_hits[token].append((ea, encoding, seg_name))
                        pos = found + 1
            offset += CHUNK_SIZE
    lines.extend(["SEGMENTS", "--------", "Readable segment count: %d" % len(segment_info)])
    for name, start, end, size in segment_info:
        lines.append("%s 0x%X-0x%X size=0x%X" % (name, start, end, size))
    lines.append("Bytes returned by get_bytes: %d" % scanned_bytes)
    lines.append("Unreadable chunks: %d" % unreadable_chunks)
    lines.extend(["", "RAW STRING HITS", "---------------"])
    for token in TOKENS:
        hits = sorted(set(raw_hits[token]))
        lines.append("%s: %d hit(s) recorded%s" % (token, len(hits), " (cap reached)" if len(hits) >= MAX_HITS_PER_TOKEN else ""))
        for ea, encoding, seg_name in hits:
            lines.append("  %s 0x%X %s" % (encoding, ea, seg_name))
            xrefs = list(idautils.XrefsTo(ea))
            if not xrefs:
                lines.append("    XREFS: none defined at exact address")
            for xref in xrefs[:25]:
                caller = function_for(xref.frm)
                if caller is None:
                    lines.append("    XREF 0x%X type=%s outside function" % (xref.frm, xref.type))
                else:
                    disasm = idc.generate_disasm_line(xref.frm, 0) or ""
                    lines.append("    XREF 0x%X type=%s function=0x%X %s | %s" % (xref.frm, xref.type, caller[0], clean(caller[1]), clean(disasm)))
            if len(xrefs) > 25:
                lines.append("    omitted xrefs: %d" % (len(xrefs) - 25))
        lines.append("")
    name_hits = []
    for ea, name in idautils.Names():
        lower_name = name.lower()
        matched = [token for token in TOKENS if token.lower() in lower_name]
        if matched:
            name_hits.append((ea, name, matched))
    lines.extend(["MATCHING IDA NAMES", "------------------"])
    lines.append("Matching names: %d" % len(name_hits))
    for ea, name, matched in name_hits[:500]:
        caller = function_for(ea)
        lines.append("0x%X %s tokens=%s%s" % (ea, clean(name), ",".join(matched), (" function=0x%X" % caller[0]) if caller else ""))
    if len(name_hits) > 500:
        lines.append("omitted matching names: %d" % (len(name_hits) - 500))
    lines.extend(["", "END OF READ-ONLY TRACE"])
    report = "\n".join(lines) + "\n"
    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as handle:
        handle.write(report)
    print(report)
    subprocess.run(["/usr/bin/pbcopy"], input=report, text=True, check=True, capture_output=True)
    print("REPORT_SAVE: " + OUTPUT_PATH + " | copied to clipboard")

try:
    main()
except Exception:
    print("PROBE_ERROR")
    traceback.print_exc()
