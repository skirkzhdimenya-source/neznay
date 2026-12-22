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
import time
import traceback

REPO = "skirkzhdimenya-source/neznay"
BRANCH = "main"
SOURCE_COMMIT = "da4a2a62e31dedf0107a56dd5076611629a5575f"
SOURCE_PATH = "archive/source/tools/core_sdk_explorer/fproperty_repnotify_mapping_export_cp67.py"
SOURCE_BLOB = "e20f0e638e756284ec5acd2f7e10525ba22bebb3"
CP66_COMMIT = "362254ae82f7a39643716c94ade5f278e4356fdb"
CP66_PATH = "archive/source/tools/core_sdk_explorer/fproperty_repnotify_fname_audit_cp66.py"
CP66_BLOB = "2d834bc2a4edab15c6100b0ee99dd611ca6a2839"
EXPECTED_J_BLOB = "14e89f27bdb478bc3e0357b42366823d5b2cc785"
TAG = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S") + f"_{os.getpid()}"
TMP = pathlib.Path(tempfile.gettempdir())
WORK = pathlib.Path(tempfile.mkdtemp(prefix=f"sp_cp67_{TAG}_"))
SOURCE_FILE = WORK / pathlib.Path(SOURCE_PATH).name
CP66_SOURCE_FILE = WORK / pathlib.Path(CP66_PATH).name
REPORT = TMP / f"SilverPalace_FProperty_RepNotify_Mapping_CP67_{TAG}.txt"
ROWS = TMP / f"SilverPalace_FProperty_RepNotify_Mapping_CP67_Rows_{TAG}.jsonl"
LOG = TMP / f"SilverPalace_FProperty_RepNotify_Mapping_CP67_Terminal_{TAG}.txt"
RECEIPT = TMP / f"SilverPalace_FProperty_RepNotify_Mapping_CP67_Finalization_{TAG}.txt"
EVENTS = []
UPLOADED = []
PROBE_EXIT_STATUS = 1
GITHUB_ARCHIVE_STATUS = "NOT_ATTEMPTED"


def emit(value=""):
    line = str(value)
    print(line, flush=True)
    EVENTS.append(line)


def git_blob_sha(data):
    header = b"blob " + str(len(data)).encode("ascii") + b"\0"
    return hashlib.sha1(header + data).hexdigest()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def gh_bytes(args, label, check=True):
    process = subprocess.run(["gh", "api", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if process.returncode:
        error = process.stderr.decode("utf-8", "replace").strip()
        not_found = "HTTP 404" in error or '"status":404' in error
        if not check and not_found:
            emit(f"{label}_NOT_FOUND=EXPECTED")
            return None
        emit(f"{label}_EXIT={process.returncode}")
        if error:
            emit(f"{label}_ERROR={error}")
        if check:
            raise RuntimeError(f"{label} failed")
        raise RuntimeError(f"{label} failed for a reason other than not-found")
    return process.stdout


def verified_readback(remote, expected_data, label, attempts=8):
    """Retry transient GitHub 404s after a successful contents upload."""
    for attempt in range(1, attempts + 1):
        actual = gh_bytes(
            ["-H", "Accept: application/vnd.github.raw",
             f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],
            f"{label}_READBACK_ATTEMPT_{attempt}",
            check=False,
        )
        if actual is not None:
            if actual != expected_data:
                raise RuntimeError(f"Byte-for-byte readback mismatch: {remote}")
            return
        if attempt < attempts:
            time.sleep(1)
    raise RuntimeError(f"GitHub readback remained unavailable after {attempts} attempts: {remote}")


def repo_invariants(label):
    root_raw = gh_bytes([f"repos/{REPO}/contents?ref={BRANCH}"], f"{label}_ROOT")
    j_raw = gh_bytes([f"repos/{REPO}/contents/j.txt?ref={BRANCH}"], f"{label}_J_TXT")
    tree_raw = gh_bytes([f"repos/{REPO}/git/trees/{BRANCH}?recursive=1"], f"{label}_TREE")
    root = json.loads(root_raw)
    jtxt = json.loads(j_raw)
    tree = json.loads(tree_raw)
    names = sorted(item["name"] for item in root)
    truncated = tree.get("truncated")
    ok = names == ["archive", "j.txt"] and jtxt.get("sha") == EXPECTED_J_BLOB and truncated is False
    emit(f"{label}_ROOT_ENTRIES={names}")
    emit(f"{label}_J_TXT_BLOB={jtxt.get('sha')}")
    emit(f"{label}_TREE_ENTRIES={len(tree.get('tree', []))}")
    emit(f"{label}_TREE_TRUNCATED={str(truncated).lower()}")
    emit(f"{label}_REPOSITORY_INVARIANTS={'PASS' if ok else 'FAIL'}")
    if not ok:
        raise RuntimeError(f"{label}: repository invariants failed")
    return {"root_entries": names, "j_txt_blob": jtxt.get("sha"),
            "tree_entries": len(tree.get("tree", [])), "tree_truncated": truncated}


def archive_file(path, label):
    data = path.read_bytes()
    remote = f"archive/reports/probes/{path.name}"
    local_blob = git_blob_sha(data)
    existing = gh_bytes([f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],
                        f"{label}_EXISTENCE_CHECK", check=False)
    if existing is not None:
        info = json.loads(existing)
        if info.get("sha") != local_blob:
            raise RuntimeError(f"Refusing to overwrite non-identical archive path: {remote}")
        verified_readback(remote, data, f"{label}_EXISTING")
        item = {"path": remote, "commit": "ALREADY_PRESENT", "blob": local_blob,
                "bytes": len(data), "sha256": sha256(data), "readback": "VERIFIED"}
    else:
        payload = {"message": f"Archive Silver Palace CP67 {path.name}",
                   "content": base64.b64encode(data).decode("ascii"), "branch": BRANCH}
        payload_path = WORK / f"{label.lower()}_payload.json"
        payload_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        response_raw = gh_bytes(["--method", "PUT", f"repos/{REPO}/contents/{remote}",
                                 "--input", str(payload_path)], f"{label}_UPLOAD")
        response = json.loads(response_raw)
        remote_blob = response.get("content", {}).get("sha")
        if remote_blob != local_blob:
            raise RuntimeError(f"Git blob mismatch for {remote}: {remote_blob} != {local_blob}")
        verified_readback(remote, data, label)
        item = {"path": remote, "commit": response.get("commit", {}).get("sha"),
                "blob": remote_blob, "bytes": len(data), "sha256": sha256(data),
                "readback": "VERIFIED"}
    UPLOADED.append(item)
    emit(f"{label}_ARCHIVED_PATH={item['path']}")
    emit(f"{label}_COMMIT={item['commit']}")
    emit(f"{label}_GIT_BLOB={item['blob']}")
    emit(f"{label}_BYTES={item['bytes']}")
    emit(f"{label}_SHA256={item['sha256']}")
    emit(f"{label}_READBACK={item['readback']}")
    return item


def download_pinned(label, commit, relative_path, expected_blob, destination):
    url = f"https://raw.githubusercontent.com/{REPO}/{commit}/{relative_path}"
    process = subprocess.run(
        ["curl", "--fail", "--location", "--silent", "--show-error",
         "--retry", "2", "--connect-timeout", "20", url, "--output", str(destination)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )
    emit(f"DOWNLOAD_{label}_EXIT={process.returncode}")
    if process.stdout:
        for line in process.stdout.decode("utf-8", "replace").rstrip().splitlines():
            emit(line)
    if process.returncode:
        raise RuntimeError(f"Unable to download pinned {label} source")
    data = destination.read_bytes()
    actual = git_blob_sha(data)
    emit(f"{label}_COMMIT={commit}")
    emit(f"{label}_PATH={relative_path}")
    emit(f"{label}_GIT_BLOB={actual}")
    if actual != expected_blob:
        raise RuntimeError(f"{label} blob mismatch: {actual} != {expected_blob}")
    emit(f"{label}_DOWNLOAD=VERIFIED")


def write_diagnostic_report(reason):
    if REPORT.exists():
        return
    REPORT.write_text("\n".join([
        "SILVER PALACE FPROPERTY +0x68 REPNOTIFY FNAME ROW MAPPING EXPORT — CP67",
        f"CP67_TAG={TAG}",
        "CP67_STATUS=PRECHECK_OR_EXECUTION_FAILED",
        f"ERROR={reason}",
        "SCOPE=READ_ONLY_CP37_CP38_SQLITE_ONLY",
        "CORE_READS=0",
        "NEW_CORE_CAPTURE=NO",
        "LIVE_PROCESS_ACCESS=NO",
        "IDA_ACCESS=NO",
        "GAME_MEMORY_WRITES=NO",
        "DATABASE_WRITES=NO",
        f"REPNOTIFYFUNC_OFFSET_STATUS={'CONFIRMED_IN_CAPTURED_BUILD' if PROBE_EXIT_STATUS == 0 else 'SUPPORTED_NOT_PROMOTED'}",
        "FPropertyLayoutValidated=NO",
    ]) + "\n", encoding="utf-8")


def write_log():
    LOG.write_text("\n".join(EVENTS) + "\n", encoding="utf-8")


def main():
    global PROBE_EXIT_STATUS, GITHUB_ARCHIVE_STATUS
    emit(f"CP67_TAG={TAG}")
    emit("ROADMAP_ITEM=2_FField_FProperty")
    emit("SCOPE=READ_ONLY_CP37_CP38_SQLITE_ONLY")
    emit("CORE_READS=0")
    emit("NEW_CORE_CAPTURE=NO")
    emit("LIVE_PROCESS=NO")
    emit("IDA_ACCESS=NO")
    emit("GAME_MEMORY_WRITE=NO")
    emit("DATABASE_WRITES=NO")
    emit(f"CP37_DB_LOCAL={pathlib.Path.home() / 'SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite'}")
    emit(f"CP38_DB_LOCAL={pathlib.Path.home() / 'SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite'}")

    auth = subprocess.run(["gh", "auth", "status"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    emit(f"GITHUB_AUTH_EXIT={auth.returncode}")
    for line in auth.stdout.decode("utf-8", "replace").rstrip().splitlines():
        emit(line)
    if auth.returncode:
        GITHUB_ARCHIVE_STATUS = "AUTH_REQUIRED"
        raise RuntimeError("GitHub CLI authentication is unavailable")

    repository = json.loads(gh_bytes([f"repos/{REPO}"], "REPOSITORY_METADATA"))
    if repository.get("default_branch") != BRANCH:
        raise RuntimeError(f"Unexpected default branch: {repository.get('default_branch')}")
    repo_invariants("PREFLIGHT")

    download_pinned("CP67_SOURCE", SOURCE_COMMIT, SOURCE_PATH, SOURCE_BLOB, SOURCE_FILE)
    download_pinned("CP66_DEPENDENCY", CP66_COMMIT, CP66_PATH, CP66_BLOB, CP66_SOURCE_FILE)

    for label, script in [("CP66", CP66_SOURCE_FILE), ("CP67", SOURCE_FILE)]:
        compiled = subprocess.run([sys.executable, "-m", "py_compile", str(script)],
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        emit(f"{label}_PY_COMPILE_EXIT={compiled.returncode}")
        for line in compiled.stdout.decode("utf-8", "replace").rstrip().splitlines():
            emit(line)
        if compiled.returncode:
            raise RuntimeError(f"{label} source py_compile failed")
        emit(f"{label}_PY_COMPILE=PASS")

    tests = subprocess.run([sys.executable, str(SOURCE_FILE), "--self-test"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    test_output = tests.stdout.decode("utf-8", "replace")
    emit(f"CP67_SELF_TEST_EXIT={tests.returncode}")
    for line in test_output.rstrip().splitlines():
        emit(line)
    if tests.returncode or "CP67_SELF_TEST=PASS" not in test_output or "CP67_SELF_TEST_CASES=11" not in test_output:
        raise RuntimeError("CP67 self-test failed or the 9-case suite was not reported")

    audit = subprocess.run([
        sys.executable, str(SOURCE_FILE),
        "--cp66-source", str(CP66_SOURCE_FILE),
        "--report", str(REPORT),
        "--rows", str(ROWS),
        "--tag", TAG,
    ], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    PROBE_EXIT_STATUS = audit.returncode
    emit(f"CP67_AUDIT_EXIT={PROBE_EXIT_STATUS}")
    for line in audit.stdout.decode("utf-8", "replace").rstrip().splitlines():
        emit(line)
    emit(f"PROBE_EXIT_STATUS={PROBE_EXIT_STATUS}")
    emit(
        "REPNOTIFYFUNC_OFFSET_STATUS="
        + ("CONFIRMED_IN_CAPTURED_BUILD" if PROBE_EXIT_STATUS == 0 else "SUPPORTED_NOT_PROMOTED")
    )

    if not REPORT.is_file() or REPORT.stat().st_size == 0:
        write_diagnostic_report(f"CP67 audit did not create its report; exit={PROBE_EXIT_STATUS}")
    report_data = REPORT.read_bytes()
    emit(f"REPORT_LOCAL={REPORT}")
    emit(f"REPORT_BYTES={len(report_data)}")
    emit(f"REPORT_SHA256={sha256(report_data)}")
    emit(f"REPORT_GIT_BLOB={git_blob_sha(report_data)}")
    emit("REPORT_EXISTS=YES")

    if ROWS.is_file():
        rows_data = ROWS.read_bytes()
        emit(f"ROWS_LOCAL={ROWS}")
        emit(f"ROWS_BYTES={len(rows_data)}")
        emit(f"ROWS_SHA256={sha256(rows_data)}")
        emit(f"ROWS_GIT_BLOB={git_blob_sha(rows_data)}")
        emit("ROWS_EXISTS=YES")
    else:
        emit("ROWS_EXISTS=NO")

    pre_archive = repo_invariants("PRE_ARCHIVE")
    archive_file(REPORT, "REPORT")
    if ROWS.is_file():
        archive_file(ROWS, "ROWS_JSONL")
    write_log()
    log_item = archive_file(LOG, "TERMINAL_LOG")
    post_data_log = repo_invariants("POST_REPORT_ROWS_AND_LOG")

    receipt_lines = [
        "SILVER PALACE CP67 FINALIZATION RECEIPT",
        f"CP67_TAG={TAG}",
        f"PROBE_EXIT_STATUS={PROBE_EXIT_STATUS}",
        f"GITHUB_ARCHIVE_STATUS={'REPORT_ROWS_AND_TERMINAL_SUCCESS' if PROBE_EXIT_STATUS == 0 else 'SUCCESS_WITH_PROBE_FAILURE'}",
        f"PRE_ARCHIVE={json.dumps(pre_archive, sort_keys=True)}",
        f"POST_REPORT_ROWS_AND_LOG={json.dumps(post_data_log, sort_keys=True)}",
        "TERMINAL_LOG=" + json.dumps(log_item, sort_keys=True),
        "REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED",
        "FNAME_SECOND_WORD_STATUS=RAW_UNINTERPRETED",
        "FNAMEPOOL_FULL_LAYOUT_STATUS=NOT_VALIDATED",
        "FPropertyLayoutValidated=NO",
        "UFUNCTION_STAGE_STARTED=NO",
        "CORE_READS=0",
        "DATABASE_WRITES=NO",
    ]
    for item in UPLOADED:
        receipt_lines.append("ARCHIVED_FILE=" + json.dumps(item, sort_keys=True))
    RECEIPT.write_text("\n".join(receipt_lines) + "\n", encoding="utf-8")
    receipt_item = archive_file(RECEIPT, "FINALIZATION_RECEIPT")
    final_state = repo_invariants("FINAL")
    GITHUB_ARCHIVE_STATUS = "SUCCESS" if PROBE_EXIT_STATUS == 0 else "SUCCESS_WITH_PROBE_FAILURE"
    emit(f"FINALIZATION_RECEIPT_PATH={receipt_item['path']}")
    emit(f"FINALIZATION_RECEIPT_BLOB={receipt_item['blob']}")
    emit("FINALIZATION_RECEIPT_READBACK=VERIFIED")
    emit(f"FINAL_ROOT_LAYOUT_VALID={final_state['root_entries'] == ['archive', 'j.txt']}")
    emit(f"FINAL_J_TXT_UNCHANGED={final_state['j_txt_blob'] == EXPECTED_J_BLOB}")
    emit(f"FINAL_TREE_TRUNCATED={str(final_state['tree_truncated']).lower()}")
    emit(f"GITHUB_ARCHIVE_STATUS={GITHUB_ARCHIVE_STATUS}")
    emit(f"RUNNER_EXIT_STATUS={0 if PROBE_EXIT_STATUS == 0 else 1}")
    return 0 if PROBE_EXIT_STATUS == 0 else 1


def best_effort_failure_archive(reason):
    global GITHUB_ARCHIVE_STATUS
    if GITHUB_ARCHIVE_STATUS == "AUTH_REQUIRED":
        return
    try:
        auth = subprocess.run(["gh", "auth", "status"], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT)
        if auth.returncode:
            GITHUB_ARCHIVE_STATUS = "AUTH_REQUIRED"
            emit("FAILURE_ARCHIVE_AUTH=FAILED")
            return
        write_diagnostic_report(reason)
        write_log()
        repo_invariants("FAILURE_ARCHIVE_PREFLIGHT")
        archive_file(REPORT, "FAILURE_REPORT")
        if ROWS.is_file():
            archive_file(ROWS, "FAILURE_ROWS_JSONL")
        write_log()
        archive_file(LOG, "FAILURE_TERMINAL_LOG")
        final_state = repo_invariants("FAILURE_ARCHIVE_FINAL")
        receipt_lines = [
            "SILVER PALACE CP67 FAILURE FINALIZATION RECEIPT",
            f"CP67_TAG={TAG}",
            f"PROBE_EXIT_STATUS={PROBE_EXIT_STATUS}",
            f"REASON={reason}",
            f"FINAL_STATE={json.dumps(final_state, sort_keys=True)}",
            "REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED",
        ]
        for item in UPLOADED:
            receipt_lines.append("ARCHIVED_FILE=" + json.dumps(item, sort_keys=True))
        RECEIPT.write_text("\n".join(receipt_lines) + "\n", encoding="utf-8")
        archive_file(RECEIPT, "FAILURE_FINALIZATION_RECEIPT")
        repo_invariants("FAILURE_RECEIPT_FINAL")
        GITHUB_ARCHIVE_STATUS = "SUCCESS_WITH_PRECHECK_OR_PROBE_FAILURE"
    except Exception as exc:
        GITHUB_ARCHIVE_STATUS = "FAILED"
        emit(f"FAILURE_ARCHIVE_ERROR={type(exc).__name__}: {exc}")


def run():
    status = 0
    try:
        status = main()
    except Exception as exc:
        status = 1
        emit(f"CP67_RUNNER_ERROR={type(exc).__name__}: {exc}")
        for line in traceback.format_exc().rstrip().splitlines():
            emit(line)
        best_effort_failure_archive(f"{type(exc).__name__}: {exc}")
        emit(f"REPORT_LOCAL={REPORT}")
        emit("LOCAL_EVIDENCE_PRESERVED=YES")
    finally:
        if not LOG.exists():
            write_log()
        emit(f"TERMINAL_LOG_LOCAL={LOG}")
        emit(f"GITHUB_ARCHIVE_STATUS={GITHUB_ARCHIVE_STATUS}")
        emit(f"RUNNER_EXIT_STATUS={status}")
    return status


if __name__ == "__main__":
    raise SystemExit(run())
