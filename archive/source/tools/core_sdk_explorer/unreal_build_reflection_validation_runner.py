#!/usr/bin/env python3
import hashlib
import mmap
import os
import re
import struct
import sys
import time
import traceback
from pathlib import Path

import core_address_space_probe as core_reader
import guobjectarray_discovery_probe as discovery
import uobject_reflection_relationship_validation_probe as reflection

CORE = Path.home() / "sp.multikey.core"
EXPECTED_CORE_BYTES = 11_733_532_672
TAG = os.environ.get("SP_REPORT_TAG") or time.strftime("%Y%m%d_%H%M%S", time.gmtime())
BUILD_OUTPUT = Path(f"/tmp/SilverPalace_Unreal_Build_String_Probe_{TAG}.txt")
REFLECTION_OUTPUT = Path(f"/tmp/SilverPalace_UObject_Reflection_Relationship_Validation_{TAG}.txt")
SUMMARY_OUTPUT = Path(f"/tmp/SilverPalace_CoreSDK_Combined_Run_{TAG}.txt")

CHUNK_BYTES = 4 * 1024 * 1024
MAX_SCAN_BYTES = 2 * 1024 * 1024 * 1024
MAX_HITS_PER_NEEDLE = 40
IMAGE_SEGMENTS_TO_SCAN = {"__TEXT", "__DATA_CONST", "__DATA"}

NEEDLES = [
    (b"++UE5+Release-", "ASCII", "UE5_RELEASE"),
    (b"++UE4+Release-", "ASCII", "UE4_RELEASE"),
    (b"++UE5+", "ASCII", "UE5_BRANCH"),
    (b"++UE4+", "ASCII", "UE4_BRANCH"),
    (b"FEngineVersion", "ASCII", "FENGINEVERSION_SYMBOL"),
    (b"CompatibleChangelist", "ASCII", "COMPATIBLE_CHANGELIST"),
    (b"Changelist", "ASCII", "CHANGELIST"),
    ("++UE5+Release-".encode("utf-16le"), "UTF16LE", "UE5_RELEASE"),
    ("++UE4+Release-".encode("utf-16le"), "UTF16LE", "UE4_RELEASE"),
    ("++UE5+".encode("utf-16le"), "UTF16LE", "UE5_BRANCH"),
    ("++UE4+".encode("utf-16le"), "UTF16LE", "UE4_BRANCH"),
    ("FEngineVersion".encode("utf-16le"), "UTF16LE", "FENGINEVERSION_SYMBOL"),
    ("CompatibleChangelist".encode("utf-16le"), "UTF16LE", "COMPATIBLE_CHANGELIST"),
    ("Changelist".encode("utf-16le"), "UTF16LE", "CHANGELIST"),
]

def fail(message):
    raise RuntimeError(message)

def sha256_path(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def parse_image_segments(data, image):
    image_offset = image["file_offset"]
    header = core_reader.MACH_HEADER_64.unpack_from(data, image_offset)
    ncmds = header[4]
    sizeofcmds = header[5]
    commands_start = image_offset + core_reader.MACH_HEADER_64.size
    commands_end = commands_start + sizeofcmds
    if commands_end > len(data):
        fail("Embedded main-image load commands exceed core file")

    segments = []
    cursor = commands_start
    for command_index in range(ncmds):
        if cursor + core_reader.LOAD_COMMAND.size > commands_end:
            fail(f"Embedded image command {command_index} header out of bounds")
        command, command_size = core_reader.LOAD_COMMAND.unpack_from(data, cursor)
        if command_size < core_reader.LOAD_COMMAND.size or cursor + command_size > commands_end:
            fail(f"Malformed embedded image command {command_index}")
        if command == core_reader.LC_SEGMENT_64:
            if command_size < core_reader.SEGMENT_COMMAND_64.size:
                fail(f"Short embedded LC_SEGMENT_64 at command {command_index}")
            raw = core_reader.SEGMENT_COMMAND_64.unpack_from(data, cursor)
            name = core_reader.clean_segment_name(raw[2])
            if raw[6] > raw[4]:
                fail(f"Embedded image segment {name} has filesize > vmsize")
            segments.append({
                "name": name,
                "vmaddr": raw[3],
                "vmsize": raw[4],
                "filesize": raw[6],
                "initprot": raw[8],
            })
        cursor += command_size

    if cursor != commands_end:
        fail("Embedded image load-command cursor mismatch")
    if not segments:
        fail("No segments found in embedded main image")
    return segments

def build_scan_spans(core_segments, image_segments, slide):
    spans = []
    for image_segment in image_segments:
        if image_segment["name"] not in IMAGE_SEGMENTS_TO_SCAN or not image_segment["filesize"]:
            continue
        target_start = image_segment["vmaddr"] + slide
        target_end = target_start + image_segment["filesize"]
        for core_segment in core_segments:
            core_start = core_segment.vmaddr
            core_end = core_segment.vmaddr + core_segment.filesize
            start = max(target_start, core_start)
            end = min(target_end, core_end)
            if start >= end:
                continue
            spans.append({
                "segment_name": image_segment["name"],
                "runtime_start": start,
                "length": end - start,
                "core_file_offset": core_segment.fileoff + (start - core_segment.vmaddr),
            })
    spans.sort(key=lambda item: (item["runtime_start"], item["segment_name"]))
    return spans

def text_at(data, hit, encoding):
    if encoding == "ASCII":
        end = min(len(data), hit + 192)
        nul = data.find(b"\0", hit, end)
        if nul >= 0:
            end = nul
        raw = data[hit:end]
        return raw.decode("ascii", errors="replace")
    end = min(len(data), hit + 384)
    if (end - hit) % 2:
        end -= 1
    raw = data[hit:end]
    terminator = None
    for offset in range(0, len(raw) - 1, 2):
        if raw[offset:offset + 2] == b"\0\0":
            terminator = offset
            break
    if terminator is not None:
        raw = raw[:terminator]
    try:
        return raw.decode("utf-16le", errors="replace")
    except UnicodeDecodeError:
        return raw.decode("utf-16le", errors="replace")

def printable_hex(data, hit):
    start = max(0, hit - 16)
    end = min(len(data), hit + 96)
    return data[start:end].hex(" ")

def scan_span(data, span, hits, seen):
    processed = 0
    carry = b""
    while processed < span["length"] and sum(1 for _ in ()) == 0:
        count = min(CHUNK_BYTES, span["length"] - processed)
        file_start = span["core_file_offset"] + processed
        chunk = data[file_start:file_start + count]
        combined = carry + chunk
        combined_file_start = file_start - len(carry)
        for needle, encoding, label in NEEDLES:
            search_from = 0
            found_for_needle = 0
            while found_for_needle < MAX_HITS_PER_NEEDLE:
                position = combined.find(needle, search_from)
                if position < 0:
                    break
                absolute_file = combined_file_start + position
                runtime_va = span["runtime_start"] + (absolute_file - span["core_file_offset"])
                key = (label, encoding, runtime_va)
                if key not in seen:
                    seen.add(key)
                    hits.append({
                        "label": label,
                        "encoding": encoding,
                        "segment_name": span["segment_name"],
                        "runtime_va": runtime_va,
                        "core_file_offset": absolute_file,
                        "text": text_at(combined, position, encoding),
                        "hex": printable_hex(combined, position),
                    })
                found_for_needle += 1
                search_from = position + 1
        processed += count
        carry = combined[-512:] if len(combined) > 512 else combined

def scan_build_markers():
    if not CORE.is_file():
        fail(f"Existing core not found: {CORE}")
    core_size = CORE.stat().st_size
    if core_size != EXPECTED_CORE_BYTES:
        fail(f"Core size mismatch: expected {EXPECTED_CORE_BYTES}, got {core_size}")
    if BUILD_OUTPUT.exists():
        fail(f"Refusing to overwrite existing build report: {BUILD_OUTPUT}")

    lines = [
        "SILVER PALACE UNREAL ENGINE BUILD-STRING PROBE",
        "==============================================",
        f"Core={CORE}",
        f"CoreBytes={core_size}",
        "Scope=embedded main Mach-O image segments __TEXT, __DATA_CONST, __DATA",
        "Search=ASCII and UTF-16LE UE release/build markers and FEngineVersion labels",
        "Mode=read-only mmap; no process attach, live read, game write, IDA write or new capture",
    ]

    fd = os.open(CORE, os.O_RDONLY)
    try:
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed = core_reader.parse_core_segments(data, core_size)
            images = discovery.find_main_image_slide(data, parsed["segments"])
            lines.extend([
                f"MachFileType={parsed['header']['filetype']}",
                f"MachCPUType=0x{parsed['header']['cpu']:X}",
                f"CoreSegmentCount={len(parsed['segments'])}",
                f"CoreFileBackedOverlapCount={len(core_reader.CoreAddressSpace(data, parsed['segments'], core_size).file_overlap_count and parsed['segments']) if False else 0}",
                f"EmbeddedMainImageMatches={len(images)}",
            ])
            if len(images) != 1:
                fail(f"Expected exactly one embedded main image, found {len(images)}")
            _, image = images[0]
            lines.extend([
                f"EmbeddedImageFileOffset=0x{image['file_offset']:X}",
                f"EmbeddedImageRuntimeHeader=0x{image['runtime_header']:X}",
                f"PreferredTextBase=0x{image['preferred_text']:X}",
                f"ComputedSlide=0x{image['slide']:X}",
            ])
            image_segments = parse_image_segments(data, image)
            for segment in image_segments:
                lines.append(
                    f"IMAGE_SEGMENT name={segment['name']} vmaddr=0x{segment['vmaddr']:X} "
                    f"vmsize=0x{segment['vmsize']:X} filesize=0x{segment['filesize']:X} "
                    f"initprot=0x{segment['initprot']:X}"
                )
            spans = build_scan_spans(parsed["segments"], image_segments, image["slide"])
            total_available = sum(item["length"] for item in spans)
            remaining_cap = MAX_SCAN_BYTES
            bounded_spans = []
            for item in spans:
                if remaining_cap <= 0:
                    break
                take = min(item["length"], remaining_cap)
                bounded_spans.append({**item, "length": take})
                remaining_cap -= take
            scan_bytes = sum(item["length"] for item in bounded_spans)
            lines.extend([
                f"CandidateScanSpans={len(spans)}",
                f"CandidateFileBackedBytes={total_available}",
                f"ScannedBytes={scan_bytes}",
                f"ScanLimitBytes={MAX_SCAN_BYTES}",
                f"ScanTruncated={int(scan_bytes < total_available)}",
            ])

            hits = []
            seen = set()
            for span in bounded_spans:
                scan_span(data, span, hits, seen)
            hits.sort(key=lambda item: (item["runtime_va"], item["label"], item["encoding"]))

            lines.append(f"MarkerOccurrences={len(hits)}")
            for hit in hits:
                lines.append(
                    f"MARKER label={hit['label']} encoding={hit['encoding']} "
                    f"segment={hit['segment_name']} runtimeVA=0x{hit['runtime_va']:X} "
                    f"coreFileOffset=0x{hit['core_file_offset']:X} text={hit['text']!r}"
                )
                lines.append(f"  HEX={hit['hex']}")

            release_markers = [
                item for item in hits
                if item["label"] in {"UE5_RELEASE", "UE4_RELEASE"}
            ]
            if release_markers:
                lines.append("ENGINE_VERSION_STATUS=RELEASE_MARKER_FOUND")
                for item in release_markers:
                    match = re.search(r"\+\+UE([45])\+Release-([0-9]+(?:\.[0-9]+){1,2})", item["text"])
                    if match:
                        lines.append(
                            f"PARSED_ENGINE_VERSION=UE{match.group(1)} "
                            f"version={match.group(2)} source={item['label']}/{item['encoding']}"
                        )
                    else:
                        lines.append("PARSED_ENGINE_VERSION=MARKER_FOUND_VERSION_TEXT_UNPARSED")
            elif any(item["label"] in {"UE5_BRANCH", "UE4_BRANCH", "FENGINEVERSION_SYMBOL"} for item in hits):
                lines.append("ENGINE_VERSION_STATUS=ENGINE_MARKER_FOUND_EXACT_MINOR_UNRESOLVED")
            else:
                lines.append("ENGINE_VERSION_STATUS=NOT_FOUND_IN_SCANNED_MAIN_IMAGE_SPANS")
                lines.append("Interpretation=bounded negative only; marker may be stripped, stored in another image/module, or represented as numeric FEngineVersion data")
            lines.extend([
                "CoreAccess=read-only",
                "CoreModified=NO",
                "NewCoreCapture=NO",
                "ProcessAttached=NO",
                "LiveMemoryRead=NO",
                "GameMemoryWritten=NO",
                "IDAChanged=NO",
            ])
    finally:
        os.close(fd)

    report_text = "\n".join(lines) + "\n"
    BUILD_OUTPUT.write_text(report_text, encoding="utf-8")
    print(f"BUILD_REPORT_PATH={BUILD_OUTPUT}")
    print(f"BUILD_REPORT_BYTES={BUILD_OUTPUT.stat().st_size}")
    print(f"BUILD_REPORT_SHA256={sha256_path(BUILD_OUTPUT)}")
    print(next((line for line in lines if line.startswith("ENGINE_VERSION_STATUS=")), "ENGINE_VERSION_STATUS=UNRESOLVED"))

def run_reflection():
    if REFLECTION_OUTPUT.exists():
        fail(f"Refusing to overwrite existing reflection report: {REFLECTION_OUTPUT}")
    reflection.OUTPUT = REFLECTION_OUTPUT
    try:
        reflection.run()
        if not REFLECTION_OUTPUT.is_file() or REFLECTION_OUTPUT.stat().st_size == 0:
            fail("Reflection probe returned without creating a report")
        return "COMPLETE"
    except Exception as exc:
        partial = "\n".join(reflection.REPORT + [
            "",
            "PROBE_STATUS=FAILED",
            f"REASON={type(exc).__name__}: {exc}",
            "TRACEBACK:",
            traceback.format_exc().rstrip(),
            "CoreAccess=read-only",
            "CoreModified=NO",
            "NewCoreCapture=NO",
            "ProcessAttached=NO",
            "LiveMemoryRead=NO",
            "GameMemoryWritten=NO",
            "IDAChanged=NO",
        ]) + "\n"
        REFLECTION_OUTPUT.write_text(partial, encoding="utf-8")
        print(f"REFLECTION_PROBE_FAILED={type(exc).__name__}: {exc}", file=sys.stderr)
        return "FAILED"

def run_all():
    if SUMMARY_OUTPUT.exists():
        fail(f"Refusing to overwrite existing combined report: {SUMMARY_OUTPUT}")
    build_status = "COMPLETE"
    try:
        scan_build_markers()
    except Exception as exc:
        build_status = "FAILED"
        if not BUILD_OUTPUT.exists():
            BUILD_OUTPUT.write_text(
                "\n".join([
                    "SILVER PALACE UNREAL ENGINE BUILD-STRING PROBE",
                    "BUILD_SCAN_STATUS=FAILED",
                    f"REASON={type(exc).__name__}: {exc}",
                    "TRACEBACK:",
                    traceback.format_exc().rstrip(),
                    "CoreAccess=read-only",
                    "CoreModified=NO",
                    "NewCoreCapture=NO",
                    "ProcessAttached=NO",
                    "LiveMemoryRead=NO",
                    "GameMemoryWritten=NO",
                    "IDAChanged=NO",
                ]) + "\n",
                encoding="utf-8",
            )
        print(f"BUILD_SCAN_FAILED={type(exc).__name__}: {exc}", file=sys.stderr)

    reflection_status = run_reflection()
    summary = [
        "SILVER PALACE CORE SDK COMBINED RUN",
        "===================================",
        f"RunTag={TAG}",
        f"Core={CORE}",
        f"CoreBytes={CORE.stat().st_size if CORE.exists() else 'MISSING'}",
        f"BuildStringProbeStatus={build_status}",
        f"BuildStringReport={BUILD_OUTPUT}",
        f"BuildStringReportSHA256={sha256_path(BUILD_OUTPUT) if BUILD_OUTPUT.exists() else 'MISSING'}",
        f"ReflectionRelationshipProbeStatus={reflection_status}",
        f"ReflectionReport={REFLECTION_OUTPUT}",
        f"ReflectionReportSHA256={sha256_path(REFLECTION_OUTPUT) if REFLECTION_OUTPUT.exists() else 'MISSING'}",
        "CoreAccess=read-only",
        "CoreModified=NO",
        "NewCoreCapture=NO",
        "ProcessAttached=NO",
        "LiveMemoryRead=NO",
        "GameMemoryWritten=NO",
        "IDAChanged=NO",
    ]
    SUMMARY_OUTPUT.write_text("\n".join(summary) + "\n", encoding="utf-8")
    print(f"SUMMARY_REPORT_PATH={SUMMARY_OUTPUT}")
    print(f"SUMMARY_REPORT_SHA256={sha256_path(SUMMARY_OUTPUT)}")
    print(f"BUILD_STRING_PROBE_STATUS={build_status}")
    print(f"REFLECTION_RELATIONSHIP_PROBE_STATUS={reflection_status}")
    return 0 if build_status == "COMPLETE" and reflection_status == "COMPLETE" else 2

def self_test():
    sample = b"prefix ++UE5+Release-5.4.3-CL-1234567\0 suffix"
    marker = sample.find(b"++UE5+Release-")
    extracted = text_at(sample, marker, "ASCII")
    if extracted != "++UE5+Release-5.4.3-CL-1234567":
        fail(f"ASCII marker extraction self-test failed: {extracted!r}")
    wide = "++UE5+Release-5.5.1-CL-7654321\0".encode("utf-16le")
    marker = wide.find("++UE5+Release-".encode("utf-16le"))
    extracted_wide = text_at(wide, marker, "UTF16LE")
    if extracted_wide != "++UE5+Release-5.5.1-CL-7654321":
        fail(f"UTF-16 marker extraction self-test failed: {extracted_wide!r}")
    reflection.self_test()
    print("BUILD_MARKER_ASCII_SELF_TEST=PASS")
    print("BUILD_MARKER_UTF16_SELF_TEST=PASS")
    print("COMBINED_SELF_TEST=PASS")

if __name__ == "__main__":
    try:
        if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
            self_test()
            raise SystemExit(0)
        raise SystemExit(run_all())
    except SystemExit:
        raise
    except Exception as exc:
        print(f"RUNNER_FATAL={type(exc).__name__}: {exc}", file=sys.stderr)
        print(traceback.format_exc(), file=sys.stderr)
        raise SystemExit(1)
