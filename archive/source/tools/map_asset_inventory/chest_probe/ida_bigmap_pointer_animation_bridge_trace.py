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
CHECKPOINT_EVERY_CHUNKS = 8
OUTPUT_PATH = "/tmp/SilverPalace_IDA_BigMap_Pointer_Animation_Bridge_Trace_20261220.txt"

def clean(value):
    return str(value).replace("\\", "/").replace("\n", " ").replace("\r", " ")

def function_for(ea):
    func = ida_funcs.get_func(ea)
    if func is None:
        return None
    name = ida_name.get_name(func.start_ea) or idc.get_func_name(func.start_ea)
    return func.start_ea, name or "<?>"

def write_report(lines):
    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    report = "\n".join(lines) + "\n"
    with open(OUTPUT_PATH, "w", encoding="utf-8") as handle:
        handle.write(report)
        handle.flush()
    return report

def main():
    image_base = idaapi.get_imagebase()
    header = [
        "SILVER PALACE BIGMAP POINTER ANIMATION NATIVE BRIDGE TRACE",
        "==========================================================",
        "READ_ONLY: no IDB renames, comments, patches, process attachment, live-memory reads, or game writes.",
        "Database: " + clean(idaapi.get_root_filename()),
        "ImageBase: 0x%X" % image_base,
        "Generated: " + datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "Search encodings: ASCII and UTF-16LE",
        "Search terms: " + ", ".join(TOKENS),
        "Raw segment scan chunk size: 0x%X" % CHUNK_SIZE,
        "Output: " + OUTPUT_PATH,
        "",
    ]
    raw_hits = {token: [] for token in TOKENS}
    segment_info = []
    unreadable_chunks = 0
    scanned_bytes = 0
    scanned_chunks = 0
    completed_segments = 0
    readable_segments = []
    segment_starts = list(idautils.Segments())
    for seg_start in segment_starts:
        seg = ida_segment.getseg(seg_start)
        if seg is not None and (seg.perm & ida_segment.SEGPERM_READ):
            readable_segments.append(seg)

    total_chunks = sum(
        (seg.end_ea - seg.start_ea + CHUNK_SIZE - 1) // CHUNK_SIZE
        for seg in readable_segments
    )

    def checkpoint(status):
        lines = list(header)
        lines.extend([
            "SCAN_STATUS: " + status,
            "Readable segments: %d / %d" % (len(readable_segments), len(segment_starts)),
            "Completed segments: %d" % completed_segments,
            "Chunks scanned: %d / %d" % (scanned_chunks, total_chunks),
            "Bytes returned by get_bytes: %d" % scanned_bytes,
            "Unreadable chunks: %d" % unreadable_chunks,
            "CURRENT STRING HIT COUNTS",
            "-------------------------",
        ])
        for token in TOKENS:
            lines.append("%s: %d" % (token, len(raw_hits[token])))
        lines.append("")
        return write_report(lines)

    checkpoint("RUNNING")

    for seg in readable_segments:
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
                scanned_chunks += 1
                if scanned_chunks % CHECKPOINT_EVERY_CHUNKS == 0:
                    checkpoint("RUNNING")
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
            scanned_chunks += 1
            if scanned_chunks % CHECKPOINT_EVERY_CHUNKS == 0:
                checkpoint("RUNNING")
        completed_segments += 1
        checkpoint("RUNNING")

    checkpoint("BUILDING_XREFS_AND_NAME_LIST")

    lines = list(header)
    lines.extend([
        "SCAN_STATUS: COMPLETE",
        "Readable segment count: %d" % len(segment_info),
        "Readable segment candidates: %d" % len(segment_starts),
    ])
    for name, start, end, size in segment_info:
        lines.append("%s 0x%X-0x%X size=0x%X" % (name, start, end, size))
    lines.append("Bytes returned by get_bytes: %d" % scanned_bytes)
    lines.append("Chunks scanned: %d / %d" % (scanned_chunks, total_chunks))
    lines.append("Unreadable chunks: %d" % unreadable_chunks)
    lines.extend(["", "RAW STRING HITS", "---------------"])
    for token in TOKENS:
        hits = sorted(set(raw_hits[token]))
        lines.append("%s: %d hit(s) recorded%s" % (
            token,
            len(hits),
            " (cap reached)" if len(hits) >= MAX_HITS_PER_TOKEN else ""
        ))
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
                    lines.append("    XREF 0x%X type=%s function=0x%X %s | %s" % (
                        xref.frm, xref.type, caller[0], clean(caller[1]), clean(disasm)
                    ))
            if len(xrefs) > 25:
                lines.append("    omitted xrefs: %d" % (len(xrefs) - 25))
        lines.append("")
        write_report(lines)

    name_hits = []
    name_scan_count = 0
    for ea, name in idautils.Names():
        name_scan_count += 1
        lower_name = name.lower()
        matched = [token for token in TOKENS if token.lower() in lower_name]
        if matched:
            name_hits.append((ea, name, matched))
        if name_scan_count % 5000 == 0:
            progress_lines = list(lines)
            progress_lines.extend([
                "NAME_SCAN_STATUS: RUNNING",
                "IDA names checked: %d" % name_scan_count,
                "Matching names found: %d" % len(name_hits),
            ])
            write_report(progress_lines)

    lines.extend(["", "MATCHING IDA NAMES", "------------------"])
    lines.append("IDA names checked: %d" % name_scan_count)
    lines.append("Matching names: %d" % len(name_hits))
    for ea, name, matched in name_hits[:500]:
        caller = function_for(ea)
        lines.append("0x%X %s tokens=%s%s" % (
            ea,
            clean(name),
            ",".join(matched),
            (" function=0x%X" % caller[0]) if caller else ""
        ))
    if len(name_hits) > 500:
        lines.append("omitted matching names: %d" % (len(name_hits) - 500))
    lines.extend(["", "END OF READ-ONLY TRACE"])
    report = write_report(lines)
    print(report)
    try:
        subprocess.run(["/usr/bin/pbcopy"], input=report, text=True, check=True, capture_output=True)
        print("CLIPBOARD: copied report text")
    except Exception as exc:
        print("CLIPBOARD_ERROR: " + clean(exc))
    print("REPORT_SAVE: " + OUTPUT_PATH)

try:
    main()
except Exception:
    error_text = traceback.format_exc()
    print("PROBE_ERROR")
    print(error_text)
    try:
        os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
        with open(OUTPUT_PATH, "a", encoding="utf-8") as handle:
            handle.write("\nSCAN_STATUS: ERROR\n")
            handle.write(error_text)
            handle.flush()
        print("ERROR_REPORT_SAVE: " + OUTPUT_PATH)
    except Exception:
        print("ERROR_REPORT_WRITE_FAILED")
        traceback.print_exc()
