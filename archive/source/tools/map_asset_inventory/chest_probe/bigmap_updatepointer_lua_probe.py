#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

MODULE_PATH = (
    Path.home()
    / "SilverPalaceMapInventory"
    / "map_image_probe"
    / "map_lua_priority"
    / "ScriptRelease_PAK_SilverPalace_Content_ScriptBytecode_MOBILE_c_UMG_BigMap_Main.luac"
)

UNLUAC_URL = (
    "https://github.com/Jeong-Min-Cho/unluac/releases/download/"
    "v1.3.0/unluac-1.3.0.jar"
)
UNLUAC_SHA256 = "86995c422b9f03d181fac77e3ab23c72edc0a177fc723a4b585d59c183387a6e"

OUTPUT_DIR = Path("/tmp/SilverPalace_BigMap_UpdatePointer_Lua_Probe")
KEYWORDS = (
    "UpdatePointer",
    "CalcRectIndicator",
    "Panel_Arrow",
    "Panel_Track",
    "TargetAngle",
    "SetRenderTransformAngle",
    "SetBrushFromTexture",
    "Pointer_Img_Track_Arrow",
    "Visibility",
)
MAX_LINES_PER_SECTION = 2800
CONTEXT_LINES = 110


def say(message: str) -> None:
    print(message, flush=True)


def fetch(url: str, destination: Path) -> bytes:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "SilverPalace-BigMap-Lua-Research/1.0"},
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        data = response.read()
    destination.write_bytes(data)
    return data


def merge_windows(lines: list[str], keywords: tuple[str, ...]) -> tuple[list[tuple[int, int]], dict[str, int]]:
    spans: list[tuple[int, int]] = []
    counts: dict[str, int] = {}
    lower_lines = [line.lower() for line in lines]

    for keyword in keywords:
        lower_keyword = keyword.lower()
        hits = [i for i, line in enumerate(lower_lines) if lower_keyword in line]
        counts[keyword] = len(hits)
        for hit in hits:
            spans.append((
                max(0, hit - CONTEXT_LINES),
                min(len(lines), hit + CONTEXT_LINES + 1),
            ))

    spans.sort()
    merged: list[list[int]] = []
    for start, end in spans:
        if not merged or start > merged[-1][1] + 3:
            merged.append([start, end])
        else:
            merged[-1][1] = max(merged[-1][1], end)

    final_spans = [(start, end) for start, end in merged]
    if sum(end - start for start, end in final_spans) > MAX_LINES_PER_SECTION:
        trimmed: list[tuple[int, int]] = []
        used = 0
        for start, end in final_spans:
            if used >= MAX_LINES_PER_SECTION:
                break
            take = min(end - start, MAX_LINES_PER_SECTION - used)
            trimmed.append((start, start + take))
            used += take
        final_spans = trimmed

    return final_spans, counts


def render_windows(title: str, source: str, keywords: tuple[str, ...]) -> str:
    lines = source.splitlines()
    spans, counts = merge_windows(lines, keywords)
    output: list[str] = [
        title,
        "-" * len(title),
        "Total lines: " + str(len(lines)),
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

    if not MODULE_PATH.is_file():
        say("ERROR: The existing local BigMap Lua module was not found:")
        say(str(MODULE_PATH))
        say("No ZIP or game resources were downloaded.")
        return 2

    module_bytes = MODULE_PATH.read_bytes()
    if len(module_bytes) < 6 or module_bytes[:5] != b"\x1bLua\x54":
        say("ERROR: The local file does not have the expected Lua 5.4 chunk signature.")
        say("Header bytes: " + module_bytes[:16].hex(" "))
        say("No ZIP or game resources were downloaded.")
        return 2

    module_sha256 = hashlib.sha256(module_bytes).hexdigest()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    jar_path = OUTPUT_DIR / "unluac-1.3.0.jar"
    source_path = OUTPUT_DIR / "c_UMG_BigMap_Main.decompiled.lua"
    disassembly_path = OUTPUT_DIR / "c_UMG_BigMap_Main.disassembly.txt"
    report_path = OUTPUT_DIR / "SilverPalace_BigMap_UpdatePointer_Lua_Probe.txt"

    java = shutil.which("java")
    if not java:
        say("ERROR: Java 8 or newer is not available on PATH.")
        say("The local Lua module was found and validated, but unluac cannot run without Java.")
        say("No ZIP or game resources were downloaded.")
        return 2

    if jar_path.is_file():
        actual_jar_sha = hashlib.sha256(jar_path.read_bytes()).hexdigest()
    else:
        actual_jar_sha = ""

    if actual_jar_sha != UNLUAC_SHA256:
        say("Downloading only unluac-1.3.0.jar (the local Lua module is being reused)...")
        jar_bytes = fetch(UNLUAC_URL, jar_path)
        actual_jar_sha = hashlib.sha256(jar_bytes).hexdigest()
        if actual_jar_sha != UNLUAC_SHA256:
            raise RuntimeError(
                "unluac JAR SHA-256 mismatch: expected "
                + UNLUAC_SHA256 + ", got " + actual_jar_sha
            )
    else:
        say("Using the already cached, verified unluac-1.3.0.jar.")

    say("Decompiling the existing local BigMap Lua module...")
    decompile = subprocess.run(
        [
            java, "-jar", str(jar_path),
            "--annotate-source", str(MODULE_PATH),
            "-o", str(source_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    say("Generating Lua bytecode disassembly...")
    disassemble = subprocess.run(
        [
            java, "-jar", str(jar_path),
            "--disassemble", str(MODULE_PATH),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    if disassemble.stdout:
        disassembly_path.write_text(disassemble.stdout, encoding="utf-8")
    if not source_path.exists() and decompile.stdout:
        source_path.write_text(decompile.stdout, encoding="utf-8")

    source_text = (
        source_path.read_text(encoding="utf-8", errors="replace")
        if source_path.exists() else ""
    )
    disassembly_text = (
        disassembly_path.read_text(encoding="utf-8", errors="replace")
        if disassembly_path.exists() else ""
    )

    report: list[str] = [
        "SILVER PALACE BIGMAP UPDATEPOINTER LUA BYTECODE PROBE",
        "=====================================================",
        "Input module: " + str(MODULE_PATH),
        "Input module bytes: " + str(len(module_bytes)),
        "Input module SHA-256: " + module_sha256,
        "Module signature: Lua 5.4",
        "Decompiler: unluac 1.3.0",
        "Decompiler JAR SHA-256: " + actual_jar_sha,
        "Input archive: NOT DOWNLOADED (existing local .luac was used)",
        "No game process, live memory, executable, or IDA database was accessed.",
        "",
        "DECOMPILER EXIT STATUS",
        "----------------------",
        "source exit code: " + str(decompile.returncode),
        "disassembly exit code: " + str(disassemble.returncode),
        "source stderr:",
        decompile.stderr.strip() or "<empty>",
        "",
        "disassembly stderr:",
        disassemble.stderr.strip() or "<empty>",
        "",
        render_windows(
            "DECOMPILED SOURCE WINDOWS",
            source_text,
            KEYWORDS,
        ),
        "",
        render_windows(
            "BYTECODE DISASSEMBLY WINDOWS",
            disassembly_text,
            KEYWORDS,
        ),
        "",
        "FULL OUTPUT FILES",
        "-----------------",
        str(source_path),
        str(disassembly_path),
        "END OF PROBE",
    ]
    report_text = "\n".join(report) + "\n"
    report_path.write_text(report_text, encoding="utf-8")

    clipboard = "NO"
    pbcopy = shutil.which("pbcopy")
    if pbcopy:
        try:
            subprocess.run(
                [pbcopy],
                input=report_text,
                text=True,
                check=True,
                capture_output=True,
            )
            clipboard = "YES"
        except Exception:
            clipboard = "NO"

    say("INPUT_MODULE=" + str(MODULE_PATH))
    say("INPUT_MODULE_SHA256=" + module_sha256)
    say("DECOMPILED_SOURCE=" + str(source_path))
    say("BYTECODE_DISASSEMBLY=" + str(disassembly_path))
    say("REPORT=" + str(report_path))
    say("CLIPBOARD_COPY=" + clipboard)
    say("SOURCE_EXIT_CODE=" + str(decompile.returncode))
    say("DISASSEMBLY_EXIT_CODE=" + str(disassemble.returncode))
    say("REPORT_CHARS=" + str(len(report_text)))

    if decompile.returncode != 0 and disassemble.returncode != 0:
        say("PROBE_STATUS=FAILED")
        return 3

    say("PROBE_STATUS=COMPLETED")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        say("PROBE_STATUS=FAILED")
        say(type(exc).__name__ + ": " + str(exc))
        raise
