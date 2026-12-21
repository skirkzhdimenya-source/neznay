#!/usr/bin/env python3
import base64
import datetime as dt
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import traceback
import urllib.request

REPO = "skirkzhdimenya-source/neznay"
BRANCH = "main"
SOURCE_COMMIT = "eb636c4373003525bc248a65016ef6b368c33283"
SOURCE_BLOB = "5df2188efcfeea6bef1bf86aa36f1d09b7e47d45"
SOURCE_URL = f"https://raw.githubusercontent.com/{REPO}/{SOURCE_COMMIT}/archive/source/tools/core_sdk_explorer/ffield_bool_mask_struct_extent_cp49.py"
EXPECTED_J_BLOB = "764560bad2fc698e137162ce0f6295f567d1f178"
TAG = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S") + f"_{os.getpid()}"
TMP = pathlib.Path(tempfile.gettempdir())
SCRIPT = TMP / f"ffield_bool_mask_struct_extent_cp49_{TAG}.py"
REPORT = TMP / f"SilverPalace_FField_Bool_Mask_Struct_Extent_CP49_{TAG}.txt"
LOG = TMP / f"SilverPalace_FField_Bool_Mask_Struct_Extent_CP49_Terminal_{TAG}.txt"
LINES = []

def emit(value=""):
    print(value, flush=True)
    LINES.append(value)

def run_command(args, label, check=True):
    process = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    stdout = process.stdout.decode("utf-8", "replace")
    stderr = process.stderr.decode("utf-8", "replace")
    emit(f"{label}_EXIT={process.returncode}")
    for line in stdout.rstrip("\n").splitlines():
        emit(line)
    for line in stderr.rstrip("\n").splitlines():
        emit(line)
    if check and process.returncode:
        raise RuntimeError(f"{label} failed with exit {process.returncode}")
    return process

def gh(args, label):
    process = subprocess.run(["gh", "api", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if process.returncode:
        raise RuntimeError(f"{label}: {process.stderr.decode('utf-8', 'replace').strip()}")
    return process.stdout

def invariants():
    root = json.loads(gh([f"repos/{REPO}/contents?ref={BRANCH}"], "root listing"))
    names = sorted(item["name"] for item in root)
    jtxt = json.loads(gh([f"repos/{REPO}/contents/j.txt?ref={BRANCH}"], "j.txt read"))
    tree = json.loads(gh([f"repos/{REPO}/git/trees/{BRANCH}?recursive=1"], "recursive tree"))
    ok = names == ["archive", "j.txt"] and jtxt.get("sha") == EXPECTED_J_BLOB and tree.get("truncated") is False
    emit(f"ROOT_ENTRIES={names}")
    emit(f"J_TXT_BLOB={jtxt.get('sha')}")
    emit(f"TREE_ENTRIES={len(tree.get('tree', []))}")
    emit(f"TREE_TRUNCATED={str(tree.get('truncated')).lower()}")
    emit(f"REPOSITORY_INVARIANTS={'PASS' if ok else 'FAIL'}")
    if not ok:
        raise RuntimeError("Repository invariants failed; no repository root file was modified")

def archive_file(path):
    data = path.read_bytes()
    remote = f"archive/reports/probes/{path.name}"
    exists = subprocess.run(
        ["gh", "api", f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    if exists.returncode == 0:
        raise RuntimeError(f"Refusing to overwrite existing archive path: {remote}")
    local_blob = hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()
    payload = {
        "message": f"Archive Silver Palace CP49 {path.name}",
        "content": base64.b64encode(data).decode("ascii"),
        "branch": BRANCH
    }
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json", delete=False) as handle:
        json.dump(payload, handle, separators=(",", ":"))
        payload_path = handle.name
    try:
        response_raw = gh(
            ["--method", "PUT", f"repos/{REPO}/contents/{remote}", "--input", payload_path],
            "archive upload"
        )
        response = json.loads(response_raw)
    finally:
        pathlib.Path(payload_path).unlink(missing_ok=True)
    remote_blob = response.get("content", {}).get("sha")
    if remote_blob != local_blob:
        raise RuntimeError(f"Git blob mismatch for {remote}: {remote_blob} != {local_blob}")
    readback = gh(
        ["-H", "Accept: application/vnd.github.raw", f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],
        "archive byte readback"
    )
    if readback != data:
        raise RuntimeError(f"Byte readback mismatch for {remote}")
    emit(f"ARCHIVED_PATH={remote}")
    emit(f"ARCHIVE_COMMIT={response.get('commit', {}).get('sha')}")
    emit(f"ARCHIVE_GIT_BLOB={remote_blob}")
    emit("ARCHIVE_BYTE_READBACK=PASS")

def main():
    emit(f"CP49_TAG={TAG}")
    emit("ROADMAP_ITEM=2_FField_FProperty")
    emit("SCOPE=OFFLINE_CP37_CP38_ONLY")
    run_command(["gh", "auth", "status"], "GITHUB_AUTH")
    default = json.loads(gh([f"repos/{REPO}"], "repository metadata")).get("default_branch")
    if default != BRANCH:
        raise RuntimeError(f"Unexpected repository default branch: {default}")
    invariants()
    with urllib.request.urlopen(SOURCE_URL, timeout=60) as response:
        source = response.read()
    git_blob = hashlib.sha1(b"blob " + str(len(source)).encode("ascii") + b"\0" + source).hexdigest()
    emit(f"SOURCE_COMMIT={SOURCE_COMMIT}")
    emit(f"SOURCE_GIT_BLOB={git_blob}")
    if git_blob != SOURCE_BLOB:
        raise RuntimeError(f"Immutable CP49 source blob mismatch: {git_blob}")
    SCRIPT.write_bytes(source)
    run_command([sys.executable, "-m", "py_compile", str(SCRIPT)], "PY_COMPILE")
    emit("PY_COMPILE=PASS")
    run_command([sys.executable, str(SCRIPT), "--self-test"], "CP49_SELF_TEST")
    run_command([sys.executable, str(SCRIPT), "audit", "--report", str(REPORT)], "CP49_AUDIT")
    if not REPORT.is_file() or REPORT.stat().st_size == 0:
        raise RuntimeError("CP49 report was not created")
    emit("PROBE_EXIT_STATUS=0")
    emit(f"REPORT_LOCAL={REPORT}")
    emit(f"REPORT_BYTES={REPORT.stat().st_size}")
    emit(f"REPORT_SHA256={hashlib.sha256(REPORT.read_bytes()).hexdigest()}")
    archive_file(REPORT)
    emit("REPORT_ARCHIVE_STATUS=SUCCESS")
    invariants()

def run():
    status = 0
    try:
        main()
    except Exception as exc:
        status = 1
        emit(f"CP49_RUNNER_ERROR={type(exc).__name__}: {exc}")
        for line in traceback.format_exc().rstrip().splitlines():
            emit(line)
    finally:
        emit(f"TERMINAL_LOG_LOCAL={LOG}")
        LOG.write_text("\n".join(LINES) + "\n", encoding="utf-8")
        try:
            archive_file(LOG)
            emit("TERMINAL_LOG_ARCHIVE_STATUS=SUCCESS")
            invariants()
        except Exception as exc:
            status = 1
            emit(f"TERMINAL_LOG_ARCHIVE_STATUS=FAILED: {type(exc).__name__}: {exc}")
        emit(f"GITHUB_ARCHIVE_STATUS={'SUCCESS' if status == 0 else 'FAILED'}")
        emit(f"RUNNER_EXIT_STATUS={status}")
    return status

if __name__ == "__main__":
    raise SystemExit(run())
