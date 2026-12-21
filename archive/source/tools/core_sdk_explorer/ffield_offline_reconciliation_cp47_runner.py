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
COMMIT = "ff4fbc000e3d70d81bc6bc837d43c061dd3f03a8"
BLOB = "798a1c3470fc2003c85a6a2e621fcab56cfa8048"
SOURCE_SHA = "0de339def0a33f141350e4cfb63ddc333a7946135902b3f8f75410024fa1e4bf"
SOURCE_URL = f"https://raw.githubusercontent.com/{REPO}/{COMMIT}/archive/source/tools/core_sdk_explorer/ffield_offline_reconciliation_cp47.py"
J_BLOB = "373cef88ca2876c342b2a778cafdeff4b2d68986"
TAG = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S") + f"_{os.getpid()}"
TMP = pathlib.Path(tempfile.gettempdir())
SCRIPT = TMP / f"ffield_offline_reconciliation_cp47_{TAG}.py"
REPORT = TMP / f"SilverPalace_FField_Offline_Reconciliation_CP47_{TAG}.txt"
LOG = TMP / f"SilverPalace_FField_Offline_Reconciliation_CP47_Terminal_{TAG}.txt"
LINES = []

def emit(value=""):
    print(value, flush=True)
    LINES.append(value)

def command(args, label):
    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out = p.stdout.decode("utf-8", "replace")
    err = p.stderr.decode("utf-8", "replace")
    emit(f"{label}_EXIT={p.returncode}")
    for line in out.rstrip("\n").splitlines():
        emit(line)
    for line in err.rstrip("\n").splitlines():
        emit(line)
    if p.returncode:
        raise RuntimeError(f"{label} failed")
    return p.stdout

def gh(args, label):
    p = subprocess.run(["gh", "api", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode:
        raise RuntimeError(f"{label}: {p.stderr.decode('utf-8', 'replace').strip()}")
    return p.stdout

def invariants():
    root = json.loads(gh([f"repos/{REPO}/contents?ref={BRANCH}"], "root listing"))
    names = sorted(x["name"] for x in root)
    j = json.loads(gh([f"repos/{REPO}/contents/j.txt?ref={BRANCH}"], "j.txt read"))
    tree = json.loads(gh([f"repos/{REPO}/git/trees/{BRANCH}?recursive=1"], "recursive tree"))
    ok = names == ["archive", "j.txt"] and j.get("sha") == J_BLOB and tree.get("truncated") is False
    emit(f"ROOT_ENTRIES={names}")
    emit(f"J_TXT_BLOB={j.get('sha')}")
    emit(f"TREE_ENTRIES={len(tree.get('tree', []))}")
    emit(f"TREE_TRUNCATED={str(tree.get('truncated')).lower()}")
    emit(f"REPOSITORY_INVARIANTS={'PASS' if ok else 'FAIL'}")
    if not ok:
        raise RuntimeError("Repository invariant failure")

def archive(path):
    data = path.read_bytes()
    remote = f"archive/reports/probes/{path.name}"
    probe = subprocess.run(["gh", "api", f"repos/{REPO}/contents/{remote}?ref={BRANCH}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if probe.returncode == 0:
        raise RuntimeError(f"Refusing to overwrite {remote}")
    blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    payload = {"message": f"Archive Silver Palace CP47 {path.name}", "content": base64.b64encode(data).decode("ascii"), "branch": BRANCH}
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json", delete=False) as f:
        json.dump(payload, f, separators=(",", ":"))
        payload_path = f.name
    try:
        response = json.loads(command(["gh", "api", "--method", "PUT", f"repos/{REPO}/contents/{remote}", "--input", payload_path], "GITHUB_UPLOAD"))
    finally:
        pathlib.Path(payload_path).unlink(missing_ok=True)
    remote_blob = response.get("content", {}).get("sha")
    if remote_blob != blob:
        raise RuntimeError(f"Git blob mismatch for {remote}")
    readback = gh(["-H", "Accept: application/vnd.github.raw", f"repos/{REPO}/contents/{remote}?ref={BRANCH}"], "byte readback")
    if readback != data:
        raise RuntimeError(f"Byte readback mismatch for {remote}")
    emit(f"ARCHIVED_PATH={remote}")
    emit(f"ARCHIVE_COMMIT={response.get('commit', {}).get('sha')}")
    emit(f"ARCHIVE_GIT_BLOB={remote_blob}")
    emit("ARCHIVE_BYTE_READBACK=PASS")

def main():
    emit(f"CP47_TAG={TAG}")
    emit("ROADMAP_ITEM=2_FField_FProperty")
    emit("SCOPE=OFFLINE_CP32_CP37_CP38_ONLY")
    command(["gh", "auth", "status"], "GITHUB_AUTH")
    default = json.loads(gh([f"repos/{REPO}"], "repo metadata")).get("default_branch")
    if default != BRANCH:
        raise RuntimeError(f"Unexpected default branch: {default}")
    invariants()
    with urllib.request.urlopen(SOURCE_URL, timeout=60) as response:
        source = response.read()
    blob = hashlib.sha1(b"blob " + str(len(source)).encode() + b"\0" + source).hexdigest()
    digest = hashlib.sha256(source).hexdigest()
    emit(f"SOURCE_GIT_BLOB={blob}")
    emit(f"SOURCE_SHA256={digest}")
    if blob != BLOB or digest != SOURCE_SHA:
        raise RuntimeError("Immutable CP47 source hash mismatch")
    SCRIPT.write_bytes(source)
    command([sys.executable, "-m", "py_compile", str(SCRIPT)], "PY_COMPILE")
    emit("PY_COMPILE=PASS")
    command([sys.executable, str(SCRIPT), "--self-test"], "CP47_SELF_TEST")
    command([sys.executable, str(SCRIPT), "audit", "--report", str(REPORT)], "CP47_AUDIT")
    if not REPORT.is_file() or not REPORT.stat().st_size:
        raise RuntimeError("CP47 report was not created")
    emit(f"PROBE_EXIT_STATUS=0")
    emit(f"REPORT_LOCAL={REPORT}")
    emit(f"REPORT_BYTES={REPORT.stat().st_size}")
    emit(f"REPORT_SHA256={hashlib.sha256(REPORT.read_bytes()).hexdigest()}")
    archive(REPORT)
    emit("REPORT_ARCHIVE_STATUS=SUCCESS")
    invariants()

def run():
    status = 0
    try:
        main()
    except Exception as exc:
        status = 1
        emit(f"CP47_RUNNER_ERROR={type(exc).__name__}: {exc}")
        for line in traceback.format_exc().rstrip().splitlines():
            emit(line)
    finally:
        LOG.write_text("\n".join(LINES) + "\n", encoding="utf-8")
        emit(f"TERMINAL_LOG_LOCAL={LOG}")
        try:
            archive(LOG)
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
