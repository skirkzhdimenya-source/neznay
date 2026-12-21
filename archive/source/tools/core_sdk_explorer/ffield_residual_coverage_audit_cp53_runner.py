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

REPO = "skirkzhdimenya-source/neznay"
BRANCH = "main"
SOURCE_COMMIT = "2fc52e4d643bb629668cc76753355499ef83d3fb"
SOURCE_DIR = "archive/source/tools/core_sdk_explorer"
SOURCE_FILES = [
    ("ffield_residual_coverage_audit_cp53_schema.py", "db7ee31c48ec6a411f41c7195a20e0abfd8f1882"),
    ("ffield_residual_coverage_audit_cp53_checks.py", "f57faa2a907d365414f8512784c4969ce85b034f"),
    ("ffield_residual_coverage_audit_cp53.py", "cd1e5e9582e73bec3e6a2a458ea4df9a32945813"),
]
EXPECTED_J_BLOB = "764560bad2fc698e137162ce0f6295f567d1f178"
TAG = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S") + f"_{os.getpid()}"
TMP = pathlib.Path(tempfile.gettempdir())
WORK = pathlib.Path(tempfile.mkdtemp(prefix=f"sp_cp53_{TAG}_"))
SOURCE_WORKDIR = WORK / "source"
SOURCE_WORKDIR.mkdir()
SCRIPTS = {name: SOURCE_WORKDIR / name for name, _ in SOURCE_FILES}
SCRIPT = SCRIPTS["ffield_residual_coverage_audit_cp53.py"]
REPORT = TMP / f"SilverPalace_FField_Residual_Coverage_CP53_{TAG}.txt"
LOG = TMP / f"SilverPalace_FField_Residual_Coverage_CP53_Terminal_{TAG}.txt"
RECEIPT = TMP / f"SilverPalace_FField_Residual_Coverage_CP53_Finalization_{TAG}.txt"
EVENTS = []
UPLOADED = []
PROBE_EXIT_STATUS = 1
GITHUB_ARCHIVE_STATUS = "NOT_ATTEMPTED"


def emit(value=""):
    line = str(value)
    print(line, flush=True)
    EVENTS.append(line)


def blob_sha(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def capture(label, args, check=False):
    emit(f"{label}_COMMAND=" + " ".join(str(x) for x in args))
    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    output = p.stdout.decode("utf-8", "replace")
    emit(f"{label}_EXIT={p.returncode}")
    if output:
        for line in output.rstrip("\n").splitlines():
            emit(line)
    if check and p.returncode:
        raise RuntimeError(f"{label} failed with exit {p.returncode}")
    return p.returncode, output


def gh(args, label, check=True):
    p = subprocess.run(["gh", "api", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode:
        error = p.stderr.decode("utf-8", "replace").strip()
        emit(f"{label}_EXIT={p.returncode}")
        if error:
            emit(f"{label}_ERROR={error}")
        if check:
            raise RuntimeError(f"{label} failed")
        return None
    return p.stdout


def repo_state(label):
    root_raw = gh([f"repos/{REPO}/contents?ref={BRANCH}"], f"{label}_ROOT")
    j_raw = gh([f"repos/{REPO}/contents/j.txt?ref={BRANCH}"], f"{label}_J_TXT")
    tree_raw = gh([f"repos/{REPO}/git/trees/{BRANCH}?recursive=1"], f"{label}_TREE")
    root = json.loads(root_raw)
    j = json.loads(j_raw)
    tree = json.loads(tree_raw)
    names = sorted(x["name"] for x in root)
    truncated = tree.get("truncated")
    ok = names == ["archive", "j.txt"] and j.get("sha") == EXPECTED_J_BLOB and truncated is False
    state = {"root_entries": names, "j_txt_blob": j.get("sha"), "tree_entries": len(tree.get("tree", [])), "tree_truncated": truncated}
    emit(f"{label}_ROOT_ENTRIES={names}")
    emit(f"{label}_J_TXT_BLOB={j.get('sha')}")
    emit(f"{label}_TREE_ENTRIES={state['tree_entries']}")
    emit(f"{label}_TREE_TRUNCATED={str(truncated).lower()}")
    emit(f"{label}_REPOSITORY_INVARIANTS={'PASS' if ok else 'FAIL'}")
    if not ok:
        raise RuntimeError(f"{label}: repository invariants failed")
    return state


def archive_file(path, label):
    data = path.read_bytes()
    remote = f"archive/reports/probes/{path.name}"
    existing = gh([f"repos/{REPO}/contents/{remote}?ref={BRANCH}"], f"{label}_EXISTENCE", check=False)
    local = blob_sha(data)
    if existing is not None:
        info = json.loads(existing)
        if info.get("sha") != local:
            raise RuntimeError(f"Refusing to overwrite non-identical path: {remote}")
        readback = gh(["-H", "Accept: application/vnd.github.raw", f"repos/{REPO}/contents/{remote}?ref={BRANCH}"], f"{label}_EXISTING_READBACK")
        if readback != data:
            raise RuntimeError(f"Existing archive bytes differ: {remote}")
        item = {"path": remote, "commit": "ALREADY_PRESENT", "blob": local, "bytes": len(data), "sha256": sha256(data), "readback": "VERIFIED"}
    else:
        payload = {"message": f"Archive Silver Palace CP53 {path.name}", "content": base64.b64encode(data).decode("ascii"), "branch": BRANCH}
        payload_path = WORK / f"{label.lower()}_payload.json"
        payload_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        raw = gh(["--method", "PUT", f"repos/{REPO}/contents/{remote}", "--input", str(payload_path)], f"{label}_UPLOAD")
        result = json.loads(raw)
        remote_blob = result.get("content", {}).get("sha")
        if remote_blob != local:
            raise RuntimeError(f"Git blob mismatch for {remote}: {remote_blob} != {local}")
        readback = gh(["-H", "Accept: application/vnd.github.raw", f"repos/{REPO}/contents/{remote}?ref={BRANCH}"], f"{label}_READBACK")
        if readback != data:
            raise RuntimeError(f"Byte-for-byte readback mismatch for {remote}")
        item = {"path": remote, "commit": result.get("commit", {}).get("sha"), "blob": remote_blob, "bytes": len(data), "sha256": sha256(data), "readback": "VERIFIED"}
    UPLOADED.append(item)
    emit(f"{label}_ARCHIVED_PATH={remote}")
    emit(f"{label}_COMMIT={item['commit']}")
    emit(f"{label}_GIT_BLOB={item['blob']}")
    emit(f"{label}_BYTES={len(data)}")
    emit(f"{label}_SHA256={item['sha256']}")
    emit(f"{label}_READBACK=VERIFIED")
    return item


def diagnostic_report(reason):
    if REPORT.exists():
        return
    REPORT.write_text("\n".join([
        "SILVER PALACE FFIELD/FPROPERTY RESIDUAL COVERAGE AUDIT — CP53",
        f"CP53_TAG={TAG}",
        "CP53_STATUS=PRECHECK_OR_RUNNER_FAILURE",
        f"ERROR={reason}",
        "SQLITE_OPEN_MODE=READ_ONLY_IF_AUDIT_STARTED",
        "CORE_READS=0", "LIVE_PROCESS_ACCESS=NO", "IDA_ACCESS=NO", "GAME_MEMORY_WRITES=NO",
        "FPropertyLayoutValidated=NO",
    ]) + "\n", encoding="utf-8")


def archive_failure(reason):
    global GITHUB_ARCHIVE_STATUS
    try:
        auth, _ = capture("FAILURE_GITHUB_AUTH", ["gh", "auth", "status"])
        if auth:
            GITHUB_ARCHIVE_STATUS = "AUTH_REQUIRED"
            return
        diagnostic_report(reason)
        LOG.write_text("\n".join(EVENTS) + "\n", encoding="utf-8")
        repo_state("FAILURE_PREFLIGHT")
        archive_file(REPORT, "FAILURE_REPORT")
        archive_file(LOG, "FAILURE_TERMINAL_LOG")
        final = repo_state("FAILURE_POST_REPORT_AND_LOG")
        receipt_lines = [
            "SILVER PALACE CP53 FAILURE FINALIZATION RECEIPT",
            f"CP53_TAG={TAG}", f"PROBE_EXIT_STATUS={PROBE_EXIT_STATUS}",
            f"REASON={reason}", f"FINAL_STATE={json.dumps(final, sort_keys=True)}",
            "GITHUB_ARCHIVE_STATUS=SUCCESS_WITH_PROBE_OR_PRECHECK_FAILURE",
        ]
        for item in UPLOADED:
            receipt_lines.append("ARCHIVED_FILE=" + json.dumps(item, sort_keys=True))
        RECEIPT.write_text("\n".join(receipt_lines) + "\n", encoding="utf-8")
        archive_file(RECEIPT, "FAILURE_FINALIZATION_RECEIPT")
        repo_state("FAILURE_FINAL")
        GITHUB_ARCHIVE_STATUS = "SUCCESS_WITH_PROBE_OR_PRECHECK_FAILURE"
    except Exception as exc:
        GITHUB_ARCHIVE_STATUS = "FAILED"
        emit(f"FAILURE_ARCHIVE_ERROR={type(exc).__name__}: {exc}")


def main():
    global PROBE_EXIT_STATUS, GITHUB_ARCHIVE_STATUS
    emit(f"CP53_TAG={TAG}")
    emit("ROADMAP_ITEM=2_FField_FProperty")
    emit("SCOPE=OFFLINE_CP37_CP38_SQLITE_ONLY")
    emit("CORE_READS=0")
    emit("LIVE_PROCESS_ACCESS=NO")
    emit("IDA_ACCESS=NO")
    emit("GAME_MEMORY_WRITES=NO")
    auth, _ = capture("GITHUB_AUTH", ["gh", "auth", "status"])
    if auth:
        GITHUB_ARCHIVE_STATUS = "AUTH_REQUIRED"
        raise RuntimeError("GitHub CLI authentication is unavailable")
    repo = json.loads(gh([f"repos/{REPO}"], "REPOSITORY_METADATA"))
    if repo.get("default_branch") != BRANCH:
        raise RuntimeError(f"Unexpected default branch: {repo.get('default_branch')}")
    repo_state("PREFLIGHT")

    emit(f"CP53_SOURCE_COMMIT={SOURCE_COMMIT}")
    downloaded = []
    for index, (filename, expected_blob) in enumerate(SOURCE_FILES, start=1):
        url = f"https://raw.githubusercontent.com/{REPO}/{SOURCE_COMMIT}/{SOURCE_DIR}/{filename}"
        local_path = SCRIPTS[filename]
        rc, _ = capture(f"DOWNLOAD_CP53_SOURCE_{index}_{filename}", ["curl", "--fail", "--location", "--silent", "--show-error", "--retry", "2", "--connect-timeout", "20", url, "--output", str(local_path)])
        if rc:
            raise RuntimeError(f"Unable to download immutable CP53 module: {filename}")
        actual = blob_sha(local_path.read_bytes())
        emit(f"{filename}_GIT_BLOB={actual}")
        if actual != expected_blob:
            raise RuntimeError(f"CP53 module blob mismatch for {filename}: {actual} != {expected_blob}")
        emit(f"{filename}_DOWNLOAD=VERIFIED")
        downloaded.append(local_path)

    rc, _ = capture("PY_COMPILE", [sys.executable, "-m", "py_compile", *[str(p) for p in downloaded]])
    if rc:
        raise RuntimeError("CP53 py_compile failed for one or more immutable modules")
    emit(f"PY_COMPILE_FILES={len(downloaded)}")
    emit("PY_COMPILE=PASS")
    rc, _ = capture("CP53_SELF_TEST", [sys.executable, str(SCRIPT), "self-test"])
    if rc:
        raise RuntimeError("CP53 self-test failed")
    emit("CP53_SELF_TEST_STATUS=PASS")
    rc, _ = capture("CP53_AUDIT", [sys.executable, str(SCRIPT), "audit", "--report", str(REPORT), "--tag", TAG])
    PROBE_EXIT_STATUS = rc
    emit(f"PROBE_EXIT_STATUS={PROBE_EXIT_STATUS}")
    if not REPORT.is_file() or REPORT.stat().st_size == 0:
        diagnostic_report(f"Audit did not produce a report; CP53_AUDIT_EXIT={rc}")
    report_data = REPORT.read_bytes()
    emit(f"REPORT_LOCAL={REPORT}")
    emit(f"REPORT_BYTES={len(report_data)}")
    emit(f"REPORT_SHA256={sha256(report_data)}")
    emit(f"REPORT_GIT_BLOB={blob_sha(report_data)}")
    emit("REPORT_EXISTS=YES")
    GITHUB_ARCHIVE_STATUS = "PENDING"

    LOG.write_text("\n".join(EVENTS) + "\n", encoding="utf-8")
    emit(f"TERMINAL_LOG_LOCAL={LOG}")
    emit(f"TERMINAL_LOG_BYTES={LOG.stat().st_size}")
    emit(f"TERMINAL_LOG_SHA256={sha256(LOG.read_bytes())}")
    repo_state("PRE_ARCHIVE")
    archive_file(REPORT, "REPORT")
    archive_file(LOG, "TERMINAL_LOG")
    state = repo_state("POST_REPORT_AND_LOG")

    receipt_lines = [
        "SILVER PALACE CP53 FINALIZATION RECEIPT",
        f"CP53_TAG={TAG}",
        f"PROBE_EXIT_STATUS={PROBE_EXIT_STATUS}",
        f"GITHUB_ARCHIVE_STATUS={'REPORT_AND_TERMINAL_SUCCESS' if all(x['readback']=='VERIFIED' for x in UPLOADED) else 'FAILED'}",
        f"REPORT_PATH={REPORT.name}",
        f"POST_REPORT_AND_LOG_STATE={json.dumps(state, sort_keys=True)}",
        "FPropertyLayoutValidated=NO",
        "UFUNCTION_STAGE=NOT_STARTED",
        "CORE_READS=0", "IDA_ACCESS=NO", "LIVE_PROCESS_ACCESS=NO", "GAME_MEMORY_WRITES=NO",
    ]
    for item in UPLOADED:
        receipt_lines.append("ARCHIVED_FILE=" + json.dumps(item, sort_keys=True))
    RECEIPT.write_text("\n".join(receipt_lines) + "\n", encoding="utf-8")
    item = archive_file(RECEIPT, "FINALIZATION_RECEIPT")
    final = repo_state("FINAL")
    GITHUB_ARCHIVE_STATUS = "SUCCESS" if final["root_entries"] == ["archive", "j.txt"] and final["j_txt_blob"] == EXPECTED_J_BLOB and final["tree_truncated"] is False else "FAILED"
    emit(f"FINALIZATION_RECEIPT_PATH={item['path']}")
    emit(f"FINALIZATION_RECEIPT_BLOB={item['blob']}")
    emit("FINALIZATION_RECEIPT_READBACK=VERIFIED")
    emit(f"FINAL_ROOT_LAYOUT_VALID={final['root_entries'] == ['archive', 'j.txt']}")
    emit(f"FINAL_J_TXT_UNCHANGED={final['j_txt_blob'] == EXPECTED_J_BLOB}")
    emit(f"FINAL_TREE_TRUNCATED={str(final['tree_truncated']).lower()}")
    emit(f"GITHUB_ARCHIVE_STATUS={GITHUB_ARCHIVE_STATUS}")
    if PROBE_EXIT_STATUS:
        raise RuntimeError("CP53 audit failed; report and logs were archived for review")
    if GITHUB_ARCHIVE_STATUS != "SUCCESS":
        raise RuntimeError("CP53 archive or repository invariant verification failed")


def run():
    status = 0
    try:
        main()
    except Exception as exc:
        status = 1
        emit(f"CP53_RUNNER_ERROR={type(exc).__name__}: {exc}")
        for line in traceback.format_exc().rstrip().splitlines():
            emit(line)
        if GITHUB_ARCHIVE_STATUS in {"NOT_ATTEMPTED", "PENDING"}:
            archive_failure(f"{type(exc).__name__}: {exc}")
    finally:
        if not LOG.exists():
            LOG.write_text("\n".join(EVENTS) + "\n", encoding="utf-8")
        emit(f"TERMINAL_LOG_LOCAL={LOG}")
        emit(f"GITHUB_ARCHIVE_STATUS={GITHUB_ARCHIVE_STATUS}")
        emit(f"RUNNER_EXIT_STATUS={status}")
    return status


if __name__ == "__main__":
    raise SystemExit(run())
