#!/usr/bin/env python3
from __future__ import annotations
import argparse
import hashlib
import re
import sys
from pathlib import Path

DEFAULT_ROOT = Path.home() / "SilverPalaceMapInventory" / "map_image_probe" / "ui_map_script_container_probe_upstream_7d38ec3"
DEFAULT_REPORT = Path.home() / "SilverPalaceMapInventory" / "map_image_probe" / "SilverPalace_BigMap_Pointer_Animation_Callsite_Scan_20261220.txt"
TERMS = ("Track_In", "Track_Out", "TrackIn", "TrackOut", "Map_Loop", "PlayAnimation", "StopAnimation", "Pointer")
MAP_NAME = re.compile(r"(map|mini|big|pointer)", re.IGNORECASE)

def occurrences(data: bytes, term: str) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for label, needle in (("ASCII", term.encode("ascii")), ("UTF16LE", term.encode("utf-16le"))):
        haystack = data.lower()
        needle = needle.lower()
        start = 0
        while True:
            offset = haystack.find(needle, start)
            if offset < 0:
                break
            found.append((offset, label))
            start = offset + 1
    return sorted(set(found))

def printable_context(data: bytes, offset: int, radius: int = 96) -> str:
    start = max(0, offset - radius)
    end = min(len(data), offset + radius)
    return "".join(chr(value) if 32 <= value <= 126 else " " for value in data[start:end]).strip()

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()
    root = args.root.expanduser().resolve()
    report_path = args.report.expanduser().resolve()
    if not root.is_dir():
        print(f"ERROR: exported ScriptRelease directory not found: {root}", file=sys.stderr)
        return 2
    files = sorted(root.rglob("*.luac"))
    if not files:
        print(f"ERROR: no .luac files found under: {root}", file=sys.stderr)
        return 2
    lines: list[str] = [
        "SILVER PALACE BIGMAP POINTER ANIMATION CALLSITE STRING SCAN",
        "===========================================================",
        "Scope: every .luac file in the existing ScriptRelease export directory",
        f"Root: {root}",
        f"Generated: {__import__('datetime').datetime.now().astimezone().isoformat(timespec='seconds')}",
        f"Lua bytecode files: {len(files)}",
        "Search: Track_In, Track_Out, TrackIn, TrackOut, Map_Loop, PlayAnimation, StopAnimation, Pointer",
        "Encodings: ASCII and UTF-16LE",
        "NOTE: This is a bytecode constant-string scan, not decompilation or control-flow proof.",
        ""
    ]
    term_file_counts = {term: 0 for term in TERMS}
    errors: list[str] = []
    candidates: list[tuple[Path, bytes, dict[str, list[tuple[int, str]]]]] = []
    for path in files:
        try:
            data = path.read_bytes()
        except OSError as exc:
            errors.append(f"{path}: {type(exc).__name__}: {exc}")
            continue
        hits = {term: occurrences(data, term) for term in TERMS}
        for term, matches in hits.items():
            if matches:
                term_file_counts[term] += 1
        exact = bool(hits["Track_In"] or hits["Track_Out"])
        map_named = bool(MAP_NAME.search(path.name))
        animation_api = bool(hits["PlayAnimation"] or hits["StopAnimation"])
        if exact or (map_named and (animation_api or hits["Map_Loop"])) or (hits["Pointer"] and animation_api):
            candidates.append((path, data, hits))
    lines.extend(["SUMMARY", "-------", f"Files scanned: {len(files)}", f"Read errors: {len(errors)}"])
    for term in TERMS:
        lines.append(f"Files containing {term}: {term_file_counts[term]}")
    lines.append("")
    if not any(term_file_counts[t] for t in ("Track_In", "Track_Out")):
        lines.append("RESULT: no exact Track_In or Track_Out literals were found in the scanned .luac files.")
    lines.append("")
    lines.append("CANDIDATE MODULES")
    lines.append("-----------------")
    for path, data, hits in candidates:
        relative = path.relative_to(root)
        lines.append(f"FILE: {relative}")
        lines.append(f"SIZE: {len(data)}")
        lines.append(f"SHA256: {hashlib.sha256(data).hexdigest()}")
        for term in TERMS:
            matches = hits[term]
            if not matches:
                continue
            lines.append(f"{term}: {len(matches)} occurrence(s)")
            show = matches if term in ("Track_In", "Track_Out", "TrackIn", "TrackOut", "Map_Loop") else matches[:20]
            for offset, encoding in show:
                lines.append(f"  {encoding} offset=0x{offset:X}: {printable_context(data, offset)}")
            if len(matches) > len(show):
                lines.append(f"  omitted contexts: {len(matches) - len(show)}")
        lines.append("")
    if errors:
        lines.append("READ ERRORS")
        lines.append("-----------")
        lines.extend(errors)
        lines.append("")
    lines.append("END OF SCAN")
    report = "\n".join(lines) + "\n"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report, encoding="utf-8")
    print(report, end="")
    print(f"REPORT_FILE: {report_path}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
