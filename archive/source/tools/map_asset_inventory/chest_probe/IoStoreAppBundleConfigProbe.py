#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import xml.parsers.expat as expat
from datetime import datetime
from pathlib import Path

REPO = Path.home() / "neznay"
EXPECTED_JTXT_SHA = "a98d75c0060ab55f280e56736b74072cde6618ee"
BUNDLE_IDS = {
    "com.elementagames.silverpalace.apple.app",
    "com.elementagames.silverpalace.apple",
}
EXECUTABLE = "SilverPalaceClient"
TARGET_GUIDS = (
    "3455B7BA4BBC2BC46365C39BE37765EB",
    "37866CFC47150995B7423487A04AF9E9",
)
TEXT_EXTENSIONS = {
    ".ini", ".cfg", ".conf", ".txt", ".json", ".xml", ".plist",
    ".manifest", ".log",
}
SKIP_DIRS = {
    "paks", ".git", "__pycache__", "caches", "cache", "logs",
    "frameworks",
}
MAX_FILE_SIZE = 8 * 1024 * 1024


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    p = subprocess.run(
        ["git", "-C", str(REPO), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if check and p.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} failed ({p.returncode}): "
            f"{p.stderr.strip() or p.stdout.strip()}"
        )
    return p


def check_repo() -> int:
    if not (REPO / ".git").exists():
        raise RuntimeError(f"Local repository not found: {REPO}")
    if git("rev-parse", "--show-toplevel").stdout.strip() != str(REPO):
        raise RuntimeError("The selected directory is not the neznay checkout.")
    branch = git("branch", "--show-current").stdout.strip()
    if branch != "main":
        raise RuntimeError(f"Expected local main branch, found {branch!r}.")
    if git("diff", "--cached", "--quiet", check=False).returncode != 0:
        raise RuntimeError("Git index already contains staged changes; nothing was staged.")
    git("fetch", "origin", "main")
    git("merge", "--ff-only", "origin/main")
    if git("diff", "--cached", "--quiet", check=False).returncode != 0:
        raise RuntimeError("Git index is not clean after fast-forward.")
    local_head = git("rev-parse", "HEAD").stdout.strip()
    remote_head = git("rev-parse", "origin/main").stdout.strip()
    if local_head != remote_head:
        raise RuntimeError("Local main has commits not present on origin/main; refusing to push unrelated history.")
    root = sorted(git("ls-tree", "--name-only", "HEAD").stdout.splitlines())
    if root != ["archive", "j.txt"]:
        raise RuntimeError(f"Unexpected repository root entries: {root}")
    j_sha = git("rev-parse", "HEAD:j.txt").stdout.strip()
    if j_sha != EXPECTED_JTXT_SHA:
        raise RuntimeError(f"j.txt changed unexpectedly: {j_sha}")
    if not (REPO / "archive" / "reports" / "probes").is_dir():
        raise RuntimeError("Canonical archive/reports/probes directory is missing.")
    return len(git("ls-tree", "-r", "-t", "--full-tree", "HEAD").stdout.splitlines())


def read_info(app: Path) -> tuple[Path | None, dict]:
    paths = (
        app / "Info.plist",
        app / "Contents" / "Info.plist",
    )
    for p in paths:
        try:
            with p.open("rb") as f:
                value = plistlib.load(f)
            if isinstance(value, dict):
                return p, value
        except (OSError, plistlib.InvalidFileException, ValueError, expat.ExpatError):
            pass
    return None, {}


def app_roots() -> list[Path]:
    home = Path.home()
    return [
        home / "Library" / "Containers" / "io.playcover.PlayCover" / "Applications",
        home / "Library" / "Containers" / "io.playcover.PlayCover" / "Data" / "Applications",
        home / "Library" / "Containers" / "io.playcover.PlayCover" / "Data" / "Library" / "Applications",
        home / "Applications",
        Path("/Applications"),
    ]


def discover_apps(roots_override: list[Path] | None = None) -> tuple[list[dict], list[str]]:
    found: dict[str, dict] = {}
    root_notes: list[str] = []
    roots = app_roots() if roots_override is None else roots_override
    for root in roots:
        if not root.is_dir():
            root_notes.append(f"APP_ROOT={root} EXISTS=NO")
            continue
        root_notes.append(f"APP_ROOT={root} EXISTS=YES")
        try:
            entries = list(os.scandir(root))
        except OSError as e:
            root_notes.append(f"APP_ROOT_READ_ERROR={root} ERROR={type(e).__name__}")
            continue
        for entry in entries:
            try:
                if not entry.is_dir(follow_symlinks=True):
                    continue
                candidate = Path(entry.path).resolve()
            except OSError:
                continue
            name = candidate.name.lower()
            if candidate.suffix.lower() != ".app" and not (
                "silverpalace" in name or "silver palace" in name
            ):
                continue
            info_path, info = read_info(candidate)
            bundle_id = str(info.get("CFBundleIdentifier", ""))
            executable = str(info.get("CFBundleExecutable", ""))
            executable_exists = False
            if executable:
                executable_exists = (
                    (candidate / executable).is_file()
                    or (candidate / "Contents" / "MacOS" / executable).is_file()
                )
            named_target = (
                "silverpalace" in name
                or "silver palace" in name
                or any(x in name for x in ("elementagames", "silverpalace"))
            )
            valid = (
                executable == EXECUTABLE
                or executable_exists and executable.lower() == EXECUTABLE.lower()
                or bundle_id.lower() in {x.lower() for x in BUNDLE_IDS}
                or named_target and candidate.suffix.lower() == ".app"
            )
            if valid:
                found[str(candidate)] = {
                    "path": candidate,
                    "info_path": info_path,
                    "bundle_id": bundle_id or "unknown",
                    "executable": executable or "unknown",
                }
    return list(found.values()), root_notes


def explicit_app(path_text: str) -> tuple[list[dict], list[str]]:
    supplied = Path(path_text).expanduser()
    if not supplied.exists():
        raise RuntimeError(f"Explicit app bundle path does not exist: {supplied}")
    if not supplied.is_dir():
        raise RuntimeError(f"Explicit app bundle path is not a directory: {supplied}")
    app = supplied.resolve()
    if supplied.suffix.lower() != ".app" and app.suffix.lower() != ".app":
        raise RuntimeError(f"Explicit path must point to a .app bundle: {supplied}")
    info_path, info = read_info(app)
    executable = str(info.get("CFBundleExecutable", ""))
    if not executable:
        executable = EXECUTABLE
    executable_paths = (
        app / executable,
        app / "Contents" / "MacOS" / executable,
    )
    executable_found = any(p.is_file() for p in executable_paths)
    if not executable_found:
        raise RuntimeError(
            f"{EXECUTABLE} was not found inside the supplied app bundle: {app}"
        )
    item = {
        "path": app,
        "info_path": info_path,
        "bundle_id": str(info.get("CFBundleIdentifier", "")) or "unreadable-or-missing",
        "executable": executable,
    }
    notes = [
        f"APP_BUNDLE_PATH_OVERRIDE=YES",
        f"APP_BUNDLE_PATH_SUPPLIED={supplied}",
        f"APP_BUNDLE_PATH_RESOLVED={app}",
        f"APP_BUNDLE_PATH_INFO_PLIST_STATUS={'READABLE' if info_path else 'UNREADABLE_OR_MISSING'}",
    ]
    return [item], notes


def decode_text(raw: bytes) -> str:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw.decode("utf-16")
        except UnicodeError:
            pass
    try:
        return raw.decode("utf-8-sig")
    except UnicodeError:
        return raw.decode("latin-1", "replace")


def guids_before_key(value: str) -> list[str]:
    return [
        m.group(1).upper()
        for m in re.finditer(r"(?i)(?<![0-9a-f])([0-9a-f]{32})\s*:", value)
    ]


def scan_apps(apps: list[dict], root_notes: list[str], run_id: str) -> tuple[str, int]:
    out = [
        "SILVER PALACE — IOSTORE ON-DEMAND APP-BUNDLE CONFIG SEARCH",
        "===========================================================",
        f"RUN_ID={run_id}",
        "READ_ONLY=YES",
        f"EXPECTED_BUNDLE_IDS={','.join(sorted(BUNDLE_IDS))}",
        f"EXPECTED_EXECUTABLE={EXECUTABLE}",
        "Paks/UTOC/UCAS excluded; only loose text/config files are inspected.",
        "AES key values are redacted; AES_KEY_BYTES_PRINTED=NO",
        f"APP_BUNDLE_COUNT={len(apps)}",
    ]
    out.extend(root_notes)
    if not apps:
        out.extend([
            "APP_BUNDLE_STATUS=NOT_FOUND",
            "NO_APP_BUNDLE_CONTENT_WAS_SCANNED=YES",
            "END",
        ])
        return "\n".join(out) + "\n", 2

    total_scanned = total_errors = total_oversize = 0
    exact_ini: list[str] = []
    matched_files: list[tuple[str, bytes, str]] = []
    target_hits = {guid: [] for guid in TARGET_GUIDS}

    for item in sorted(apps, key=lambda x: str(x["path"])):
        app = item["path"]
        out.extend([
            f"APP_BUNDLE={app}",
            f"APP_INFO_PLIST={item['info_path'] or 'NOT_FOUND'}",
            f"APP_CF_BUNDLE_IDENTIFIER={item['bundle_id']}",
            f"APP_EXECUTABLE={item['executable']}",
        ])
        for base, dirs, names in os.walk(app, followlinks=False):
            dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS]
            for name in names:
                p = Path(base) / name
                is_ini = name.lower() == "iostoreondemand.ini"
                if p.suffix.lower() not in TEXT_EXTENSIONS and not is_ini:
                    continue
                try:
                    size = p.stat().st_size
                    if size > MAX_FILE_SIZE:
                        total_oversize += 1
                        continue
                    raw = p.read_bytes()
                except OSError:
                    total_errors += 1
                    continue
                total_scanned += 1
                text = decode_text(raw).replace("\x00", "")
                low = text.lower()
                if is_ini:
                    exact_ini.append(str(p))
                if (
                    is_ini
                    or "ias.encryptionkey" in low
                    or "ias.tocurl" in low
                    or "[cloud]" in low
                    or "distributionurl" in low
                    or any(g.lower() in low for g in TARGET_GUIDS)
                ):
                    matched_files.append((str(p), raw, text))
                for guid in TARGET_GUIDS:
                    if guid.lower() in low:
                        target_hits[guid].append(str(p))

    out.extend([
        f"CONFIG_TEXT_FILES_SCANNED={total_scanned}",
        f"CONFIG_READ_ERRORS={total_errors}",
        f"CONFIG_OVERSIZE_SKIPPED={total_oversize}",
        f"EXACT_IOSTORE_ON_DEMAND_INI_COUNT={len(exact_ini)}",
    ])
    out.extend(f"EXACT_IOSTORE_ON_DEMAND_INI={p}" for p in exact_ini)
    out.append(f"MATCHING_TEXT_FILES={len(matched_files)}")

    for path, raw, text in matched_files:
        out.extend([
            f"MATCH_FILE={path}",
            f"MATCH_FILE_SIZE={len(raw)}",
            f"MATCH_FILE_SHA256={hashlib.sha256(raw).hexdigest()}",
        ])
        section = ""
        for line_no, line in enumerate(text.splitlines(), 1):
            section_match = re.match(r"^\s*\[([^\]]+)\]", line)
            if section_match:
                section = section_match.group(1).strip()
                if section.lower() == "cloud":
                    out.append(f"CLOUD_SECTION_LINE={line_no} FILE={path}")
                continue
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            key_low = key.lower()
            relevant = key_low == "ias.encryptionkey"
            relevant |= section.lower() == "cloud" and key_low == "c"
            if relevant:
                guids = guids_before_key(value)
                out.append(
                    f"CONFIG_FIELD FILE={path} LINE={line_no} "
                    f"SECTION={section or '<global>'} KEY={key} "
                    f"GUIDS={','.join(guids) if guids else 'NONE'} VALUE=[REDACTED]"
                )
            for guid in TARGET_GUIDS:
                if guid.lower() in line.lower():
                    out.append(
                        f"TARGET_GUID_LINE FILE={path} LINE={line_no} GUID={guid}"
                    )

    for guid in TARGET_GUIDS:
        hits = sorted(set(target_hits[guid]))
        out.append(f"TARGET_GUID_{guid}_PRESENT={'YES' if hits else 'NO'}")
        out.extend(f"TARGET_GUID_{guid}_FILE={p}" for p in hits)

    if not exact_ini:
        out.append("EXACT_CONFIG_RESULT=NOT_FOUND_IN_SCANNED_APP_BUNDLES")
    if not any("ias.encryptionkey" in text.lower() for _, _, text in matched_files):
        out.append("IAS_ENCRYPTION_KEY_FIELD=NOT_FOUND_IN_MATCHING_TEXT_FILES")
    if not any("[cloud]" in text.lower() for _, _, text in matched_files):
        out.append("CLOUD_SECTION=NOT_FOUND_IN_MATCHING_TEXT_FILES")
    out.extend([
        "PAKS_UTOC_UCAS_SCANNED=NO",
        "AES_KEY_BYTES_PRINTED=NO",
        "END",
    ])
    return "\n".join(out) + "\n", 0


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="iostore-app-bundle-selftest-") as temp:
        root = Path(temp) / "Applications"
        root.mkdir()
        app = root / "unrelated-folder-name.app"
        app.mkdir()
        (app / "SilverPalaceClient").write_bytes(b"fixture executable")
        with (app / "Info.plist").open("wb") as f:
            plistlib.dump({"CFBundleIdentifier": "fixture.identifier", "CFBundleExecutable": EXECUTABLE}, f)
        (app / "IoStoreOnDemand.ini").write_text(
            "[Cloud]\nC=3455B7BA4BBC2BC46365C39BE37765EB:TEST_SECRET_NOT_TO_LEAK\nDistributionUrl=https://example.invalid/path\n",
            encoding="utf-8",
        )
        paks = app / "Paks"
        paks.mkdir()
        (paks / "hidden.ini").write_text("[Cloud]\nC=37866CFC47150995B7423487A04AF9E9:PAK_SECRET_NOT_TO_LEAK\n", encoding="utf-8")
        alias = root / "SilverPalaceAlias.app"
        alias.symlink_to(app, target_is_directory=True)
        apps, roots = discover_apps([root])
        override_apps, override_notes = explicit_app(str(app))
        if len(override_apps) != 1 or override_apps[0]["path"] != app.resolve():
            raise RuntimeError("SELF_TEST explicit app path override failed")
        bad_app = root / "malformed.app"
        bad_app.mkdir()
        (bad_app / "Info.plist").write_text("<plist><broken></plist>", encoding="utf-8")
        bad_info_path, bad_info = read_info(bad_app)
        if bad_info_path is not None or bad_info != {}:
            raise RuntimeError("SELF_TEST malformed Info.plist handling failed")
        if len(apps) != 1:
            raise RuntimeError(f"SELF_TEST app discovery failed: {len(apps)}")
        report, status = scan_apps(apps, roots, "SELFTEST")
        required = (
            "APP_BUNDLE_COUNT=1",
            "EXACT_IOSTORE_ON_DEMAND_INI_COUNT=1",
            "GUIDS=3455B7BA4BBC2BC46365C39BE37765EB",
            "TARGET_GUID_3455B7BA4BBC2BC46365C39BE37765EB_PRESENT=YES",
        )
        for item in required:
            if item not in report:
                raise RuntimeError(f"SELF_TEST missing marker: {item}")
        for forbidden in ("TEST_SECRET_NOT_TO_LEAK", "PAK_SECRET_NOT_TO_LEAK", str(paks / "hidden.ini")):
            if forbidden in report:
                raise RuntimeError(f"SELF_TEST redaction/exclusion failed: {forbidden}")
        if status != 0:
            raise RuntimeError(f"SELF_TEST unexpected probe status: {status}")
    print("SELF_TEST=PASS")
    print("APP_DISCOVERY_BY_EXECUTABLE=PASS")
    print("EXPLICIT_APP_PATH_OVERRIDE=PASS")
    print("MALFORMED_INFO_PLIST_HANDLING=PASS")
    print("SYMLINK_DEDUPLICATION=PASS")
    print("CLOUD_GUID_EXTRACTION=PASS")
    print("AES_VALUE_REDACTION=PASS")
    print("PAKS_EXCLUSION=PASS")

def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        if len(sys.argv) != 2:
            raise RuntimeError("--self-test does not accept additional arguments.")
        self_test()
        return 0
    if len(sys.argv) > 2:
        raise RuntimeError("Usage: IoStoreAppBundleConfigProbe.py [PATH_TO_APP_BUNDLE]")
    explicit_path = sys.argv[1] if len(sys.argv) == 2 else None
    tree_entries_before = check_repo()
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S") + f"_{os.getpid()}"
    report = Path("/tmp") / f"SilverPalace_IoStoreOnDemand_AppBundle_{run_id}.txt"
    terminal = Path("/tmp") / f"SilverPalace_IoStoreOnDemand_AppBundle_Terminal_{run_id}.log"
    remote_report = f"archive/reports/probes/{report.name}"
    remote_terminal = f"archive/reports/probes/{terminal.name}"
    for p in (report, terminal, REPO / remote_report, REPO / remote_terminal):
        if p.exists():
            raise RuntimeError(f"Refusing to overwrite existing file: {p}")

    if explicit_path:
        apps, roots = explicit_app(explicit_path)
    else:
        apps, roots = discover_apps()
    report_text, probe_status = scan_apps(apps, roots, run_id)
    report.write_text(report_text, encoding="utf-8")
    report_sha = hashlib.sha256(report.read_bytes()).hexdigest()
    terminal_text = (
        "SILVER PALACE — IOSTORE APP-BUNDLE CONFIG PROBE TERMINAL LOG\n"
        "===========================================================\n"
        f"RUN_ID={run_id}\n"
        f"PROBE_EXIT_STATUS={probe_status}\n"
        f"REPORT_PATH={report}\n"
        f"REPORT_SHA256={report_sha}\n"
        "PROBE_OUTPUT_BEGIN\n"
        f"{report_text}"
        "PROBE_OUTPUT_END\n"
    )
    terminal.write_text(terminal_text, encoding="utf-8")
    terminal_sha = hashlib.sha256(terminal.read_bytes()).hexdigest()

    print(report_text, end="")
    print(f"REPORT_PATH={report}")
    print(f"TERMINAL_LOG_PATH={terminal}")
    print(f"PROBE_EXIT_STATUS={probe_status}")

    shutil.copy2(report, REPO / remote_report)
    shutil.copy2(terminal, REPO / remote_terminal)
    git("add", "--", remote_report, remote_terminal)
    staged = sorted(git("diff", "--cached", "--name-only").stdout.splitlines())
    if staged != sorted((remote_report, remote_terminal)):
        raise RuntimeError(f"Unexpected staged paths; refusing commit: {staged}")
    git("diff", "--cached", "--check")
    commit_result = git("commit", "-m", "Archive IoStore app-bundle config probe")
    commit_sha = git("rev-parse", "HEAD").stdout.strip()
    print(commit_result.stdout.strip())

    push = git("push", "origin", "main", check=False)
    if push.returncode != 0:
        print("GITHUB_ARCHIVE_STATUS=FAILED_PUSH")
        print(f"GIT_PUSH_ERROR={push.stderr.strip()}")
        return 3
    git("fetch", "origin", "main")
    remote_head = git("rev-parse", "origin/main").stdout.strip()
    if remote_head != commit_sha:
        print("GITHUB_ARCHIVE_STATUS=FAILED_REMOTE_HEAD_MISMATCH")
        return 3

    for local, remote, expected in (
        (report, remote_report, report_sha),
        (terminal, remote_terminal, terminal_sha),
    ):
        blob = git("rev-parse", f"origin/main:{remote}").stdout.strip()
        actual_blob = git("hash-object", str(local)).stdout.strip()
        data = subprocess.run(
            ["git", "-C", str(REPO), "show", f"origin/main:{remote}"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if blob != expected and blob != actual_blob:
            raise RuntimeError(f"Blob SHA mismatch for {remote}")
        if data.returncode != 0 or data.stdout != local.read_bytes():
            raise RuntimeError(f"Byte-for-byte readback failed for {remote}")
        print(f"READBACK=VERIFIED PATH={remote} BLOB_SHA={blob}")

    root = sorted(git("ls-tree", "--name-only", "origin/main").stdout.splitlines())
    j_sha = git("rev-parse", "origin/main:j.txt").stdout.strip()
    tree_entries_after = len(
        git("ls-tree", "-r", "-t", "--full-tree", "origin/main").stdout.splitlines()
    )
    if root != ["archive", "j.txt"] or j_sha != EXPECTED_JTXT_SHA:
        print("GITHUB_ARCHIVE_STATUS=FAILED_REPOSITORY_INVARIANT")
        return 3
    print(f"COMMIT_SHA={commit_sha}")
    print(f"REPORT_GITHUB_PATH={remote_report}")
    print(f"REPORT_SHA256={report_sha}")
    print(f"TERMINAL_GITHUB_PATH={remote_terminal}")
    print(f"TERMINAL_SHA256={terminal_sha}")
    print(f"PROBE_EXIT_STATUS={probe_status}")
    print("REPORT_READBACK=VERIFIED")
    print("TERMINAL_READBACK=VERIFIED")
    print("J_TXT_UNCHANGED=YES")
    print("ROOT_LAYOUT_VALID=YES")
    print("TREE_TRUNCATED=NO")
    print(f"TREE_ENTRIES_BEFORE={tree_entries_before}")
    print(f"TREE_ENTRIES_AFTER={tree_entries_after}")
    print("GITHUB_ARCHIVE_STATUS=SUCCESS")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print("GITHUB_ARCHIVE_STATUS=FAILED_OR_NOT_STARTED")
        print(f"ERROR={type(e).__name__}: {e}")
        sys.exit(1)
