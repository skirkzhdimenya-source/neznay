#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path.home() / "SilverPalaceMapInventory" / "map_image_probe" / "map_lua_priority"
OUTPUT = Path("/tmp/SilverPalace_Map_Tile_Axis_Lua_Probe")
JAR_URL = "https://github.com/Jeong-Min-Cho/unluac/releases/download/v1.3.0/unluac-1.3.0.jar"
JAR_SHA256 = "86995c422b9f03d181fac77e3ab23c72edc0a177fc723a4b585d59c183387a6e"
MODULES = (
    (
        "s_CSM_M_Map",
        ("InitMapImageTile", "TileSheetName", "TileRowNum", "TileColNum", "TileIDList", "ExtraTileIDList", "MapTileMgr", "AddTile", "GetTable", "GetMapConfigByMapID"),
    ),
    (
        "lt_Common_MUI_MapTileMgr",
        ("TileIDList", "ExtraTileIDList", "AddTile", "MapTileMgr", "TileRowNum", "TileColNum", "TileSize", "MapTile", "Refresh", "MoveToCenterPos"),
    ),
    (
        "lt_Common_MapUI_MapViewMgr",
        ("AddTile", "MapTileMgr", "TileRowNum", "TileColNum", "TileSize", "InitMap", "Refresh", "CreateMapViewMgr"),
    ),
)
CONTEXT = 38
MAX_LINES_PER_OUTPUT = 1500


def say(value: str) -> None:
    print(value, flush=True)


def merge_windows(lines: list[str], keywords: tuple[str, ...]) -> tuple[list[tuple[int, int]], dict[str, int]]:
    lower = [line.lower() for line in lines]
    spans = []
    counts = {}
    for keyword in keywords:
        key = keyword.lower()
        found = [i for i, line in enumerate(lower) if key in line]
        counts[keyword] = len(found)
        for hit in found:
            spans.append((max(0, hit - CONTEXT), min(len(lines), hit + CONTEXT + 1)))
    spans.sort()
    merged = []
    for start, end in spans:
        if not merged or start > merged[-1][1] + 2:
            merged.append([start, end])
        else:
            merged[-1][1] = max(merged[-1][1], end)
    result = []
    used = 0
    for start, end in merged:
        if used >= MAX_LINES_PER_OUTPUT:
            break
        take = min(end - start, MAX_LINES_PER_OUTPUT - used)
        result.append((start, start + take))
        used += take
    return result, counts


def render(title: str, content: str, keywords: tuple[str, ...]) -> str:
    lines = content.splitlines()
    spans, counts = merge_windows(lines, keywords)
    output = [
        title,
        "-" * len(title),
        f"Total lines: {len(lines)}",
        "Keyword matches: " + ", ".join(f"{key}={value}" for key, value in counts.items()),
        "",
    ]
    if not any(counts.values()):
        output.append("No target keywords appeared in this output.")
        return "\n".join(output)
    for index, (start, end) in enumerate(spans, 1):
        output.append(f"--- EXCERPT {index}: lines {start + 1}-{end} ---")
        for line_number in range(start, end):
            output.append(f"{line_number + 1:6d}: {lines[line_number]}")
        output.append("")
    return "\n".join(output)


def main() -> int:
    if sys.version_info < (3, 9):
        say("ERROR: Python 3.9 or newer is required.")
        return 2
    if not ROOT.is_dir():
        say("ERROR: Existing extracted Lua directory was not found: " + str(ROOT))
        say("No ZIP or game resources were downloaded.")
        return 2
    java = shutil.which("java")
    if not java:
        say("ERROR: Java 8 or newer is not available on PATH.")
        return 2

    OUTPUT.mkdir(parents=True, exist_ok=True)
    jar = Path("/tmp/SilverPalace_BigMap_UpdatePointer_Lua_Probe/unluac-1.3.0.jar")
    if not jar.is_file() or hashlib.sha256(jar.read_bytes()).hexdigest() != JAR_SHA256:
        jar = OUTPUT / "unluac-1.3.0.jar"
        if not jar.is_file() or hashlib.sha256(jar.read_bytes()).hexdigest() != JAR_SHA256:
            say("Downloading the pinned unluac 1.3.0 decompiler.")
            request = urllib.request.Request(JAR_URL, headers={"User-Agent": "SilverPalace-Map-Tile-Axis-Probe/1.0"})
            with urllib.request.urlopen(request, timeout=90) as response:
                jar_bytes = response.read()
            actual = hashlib.sha256(jar_bytes).hexdigest()
            if actual != JAR_SHA256:
                raise RuntimeError("unluac JAR SHA-256 mismatch: " + actual)
            jar.write_bytes(jar_bytes)

    report = [
        "SILVER PALACE MAP TILE AXIS LUA PROBE",
        "=====================================",
        "Input directory: " + str(ROOT),
        "Decompiler: unluac 1.3.0",
        "Decompiler JAR SHA-256: " + hashlib.sha256(jar.read_bytes()).hexdigest(),
        "Read-only: only existing local .luac files are read; no game process, live memory, IDA database, or game files are accessed.",
        "No ZIP or game resources are downloaded.",
        "",
    ]
    found_count = 0
    source_success_count = 0
    disassembly_success_count = 0
    for stem, keywords in MODULES:
        matches = sorted(p for p in ROOT.rglob("*.luac") if stem.lower() in p.name.lower())
        report.extend(["", "=" * 92, "MODULE: " + stem, "=" * 92])
        if not matches:
            report.append("MODULE_NOT_FOUND")
            continue
        if len(matches) > 1:
            exact = [p for p in matches if p.name.lower().endswith(stem.lower() + ".luac")]
            if exact:
                matches = exact
        for match_index, module in enumerate(matches, 1):
            found_count += 1
            module_bytes = module.read_bytes()
            module_sha = hashlib.sha256(module_bytes).hexdigest()
            report.extend([
                "",
                f"PATH={module}",
                f"SIZE={len(module_bytes)}",
                f"SHA256={module_sha}",
                f"MATCH_INDEX={match_index}/{len(matches)}",
            ])
            if len(module_bytes) < 6 or module_bytes[:5] != b"\x1bLua\x54":
                report.append("ERROR=Expected Lua 5.4 chunk signature.")
                report.append("HEADER=" + module_bytes[:16].hex(" "))
                continue

            prefix = stem + ("" if len(matches) == 1 else f"_{match_index}")
            source_path = OUTPUT / (prefix + ".decompiled.lua")
            disassembly_path = OUTPUT / (prefix + ".disassembly.txt")
            decompile = subprocess.run(
                [java, "-jar", str(jar), "--annotate-source", str(module), "-o", str(source_path)],
                capture_output=True,
                text=True,
                check=False,
            )
            disassemble = subprocess.run(
                [java, "-jar", str(jar), "--disassemble", str(module)],
                capture_output=True,
                text=True,
                check=False,
            )
            if disassemble.stdout:
                disassembly_path.write_text(disassemble.stdout, encoding="utf-8")
            if not source_path.exists() and decompile.stdout:
                source_path.write_text(decompile.stdout, encoding="utf-8")
            if decompile.returncode == 0 and source_path.exists():
                source_success_count += 1
            if disassemble.returncode == 0 and disassembly_path.exists():
                disassembly_success_count += 1
            source_text = source_path.read_text(encoding="utf-8", errors="replace") if source_path.exists() else ""
            disassembly_text = disassembly_path.read_text(encoding="utf-8", errors="replace") if disassembly_path.exists() else ""

            report.extend([
                "SOURCE_EXIT_CODE=" + str(decompile.returncode),
                "DISASSEMBLY_EXIT_CODE=" + str(disassemble.returncode),
                "SOURCE_STDERR=" + (decompile.stderr.strip() or "<empty>"),
                "DISASSEMBLY_STDERR=" + (disassemble.stderr.strip() or "<empty>"),
                "",
                render("DECOMPILED SOURCE WINDOWS", source_text, keywords),
                "",
                render("BYTECODE DISASSEMBLY WINDOWS", disassembly_text, keywords),
                "",
                "FULL_SOURCE=" + str(source_path),
                "FULL_DISASSEMBLY=" + str(disassembly_path),
            ])

    report.extend([
        "",
        "SUMMARY",
        "-------",
        "Modules matched: " + str(found_count),
        "Successful decompilations: " + str(source_success_count),
        "Successful disassemblies: " + str(disassembly_success_count),
        "Expected module stems: " + ", ".join(name for name, _ in MODULES),
        "Report directory: " + str(OUTPUT),
        "END OF PROBE",
    ])
    report_text = "\n".join(report) + "\n"
    report_path = OUTPUT / "SilverPalace_Map_Tile_Axis_Lua_Probe.txt"
    report_path.write_text(report_text, encoding="utf-8")
    pbcopy = shutil.which("pbcopy")
    clipboard = "NO"
    if pbcopy:
        try:
            subprocess.run([pbcopy], input=report_text, text=True, check=True, capture_output=True)
            clipboard = "YES"
        except Exception:
            clipboard = "NO"
    say("REPORT=" + str(report_path))
    say("CLIPBOARD_COPY=" + clipboard)
    say("MODULES_MATCHED=" + str(found_count))
    say("REPORT_CHARS=" + str(len(report_text)))
    if found_count == 0:
        say("PROBE_STATUS=NO_MODULES_FOUND")
        return 3
    if source_success_count != found_count or disassembly_success_count != found_count:
        say("PROBE_STATUS=PARTIAL_FAILURE")
        return 4
    say("PROBE_STATUS=COMPLETED")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        say("PROBE_STATUS=FAILED")
        say(type(exc).__name__ + ": " + str(exc))
        raise
