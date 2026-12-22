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
SOURCE_COMMIT = "996f7a93678a84d095781e44ee0a25c6bb87dc32"
SOURCE_PATH = "archive/source/tools/core_sdk_explorer/fproperty_referenceparm_owner_context_cp60.py"
SOURCE_BLOB = "5987e72f12924b19a5347bcd5b0c5feafdd20536"
HEADER_REPO = "UnrealEngine/UnrealEngine"
HEADER_COMMIT = "57158df66100894d30bfab1ef1050c8ca62b4707"
HEADER_PATH = "Engine/Source/Runtime/CoreUObject/Public/UObject/ObjectMacros.h"
HEADER_BLOB = "4356a27f915d034143c55e2be691a0823c7ffdb5"
EXPECTED_J_BLOB = "14e89f27bdb478bc3e0357b42366823d5b2cc785"
TAG = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S") + f"_{os.getpid()}"
TMP = pathlib.Path(tempfile.gettempdir())
WORK = pathlib.Path(tempfile.mkdtemp(prefix=f"sp_cp60_{TAG}_"))
SOURCE_DIR = WORK / "source"
SOURCE_DIR.mkdir()
SOURCE_FILE = SOURCE_DIR / pathlib.Path(SOURCE_PATH).name
HELPER_FILENAME = "fproperty_flags_mask_reconciliation_cp59.py"
HELPER_COMMIT = "d28be40b8686f6be906a8241c247431e536afdd8"
HELPER_BLOB = "d3ddfe7dbcc8a0811ac642bcc143c89c00a811fc"
HELPER_FILE = SOURCE_DIR / HELPER_FILENAME
HEADER_FILE = SOURCE_DIR / "ObjectMacros.h"
REPORT = TMP / f"SilverPalace_FProperty_ReferenceParm_Owner_Context_CP60_{TAG}.txt"
LOG = TMP / f"SilverPalace_FProperty_ReferenceParm_Owner_Context_CP60_Terminal_{TAG}.txt"
RECEIPT = TMP / f"SilverPalace_FProperty_ReferenceParm_Owner_Context_CP60_Finalization_{TAG}.txt"
EVENTS = []
PROBE_EXIT_STATUS = 1
GITHUB_ARCHIVE_STATUS = "NOT_ATTEMPTED"
UPLOADED = []


def emit(value=""):
    line = str(value)
    print(line, flush=True)
    EVENTS.append(line)


def git_blob_sha(data):
    header = b"blob " + str(len(data)).encode("ascii") + b"\0"
    return hashlib.sha1(header + data).hexdigest()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def run_capture(label, args, check=False):
    emit(f"{label}_COMMAND=" + " ".join(str(part) for part in args))
    process = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    output = process.stdout.decode("utf-8", "replace")
    emit(f"{label}_EXIT={process.returncode}")
    if output:
        for line in output.rstrip("\n").splitlines():
            emit(line)
    if check and process.returncode:
        raise RuntimeError(f"{label} exited with {process.returncode}")
    return process.returncode, output


def download_pinned(filename, commit, expected_blob, label):
    path = SOURCE_DIR / filename
    url = f"https://raw.githubusercontent.com/{REPO}/{commit}/archive/source/tools/core_sdk_explorer/{filename}"
    rc, output = run_capture(
        f"DOWNLOAD_{label}",
        ["curl", "--fail", "--location", "--silent", "--show-error",
         "--retry", "2", "--connect-timeout", "20", url, "--output", str(path)]
    )
    if rc:
        raise RuntimeError(f"Unable to download pinned dependency {filename}")
    data = path.read_bytes()
    actual = git_blob_sha(data)
    emit(f"{label}_GIT_BLOB={actual}")
    if actual != expected_blob:
        raise RuntimeError(f"Git blob mismatch for {filename}: {actual} != {expected_blob}")
    emit(f"{label}_DOWNLOAD=VERIFIED")
    return path


def gh_bytes(args, label, check=True):
    process = subprocess.run(["gh", "api", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if process.returncode:
        error = process.stderr.decode("utf-8", "replace").strip()
        emit(f"{label}_EXIT={process.returncode}")
        if error:
            emit(f"{label}_ERROR={error}")
        if check:
            raise RuntimeError(f"{label} failed")
        return None
    return process.stdout


def repo_invariants(label):
    root_raw = gh_bytes([f"repos/{REPO}/contents?ref={BRANCH}"], f"{label}_ROOT")
    j_raw = gh_bytes([f"repos/{REPO}/contents/j.txt?ref={BRANCH}"], f"{label}_J_TXT")
    tree_raw = gh_bytes([f"repos/{REPO}/git/trees/{BRANCH}?recursive=1"], f"{label}_TREE")
    root = json.loads(root_raw)
    jtxt = json.loads(j_raw)
    tree = json.loads(tree_raw)
    names = sorted(item["name"] for item in root)
    tree_truncated = tree.get("truncated")
    ok = (
        names == ["archive", "j.txt"]
        and jtxt.get("sha") == EXPECTED_J_BLOB
        and tree_truncated is False
    )
    emit(f"{label}_ROOT_ENTRIES={names}")
    emit(f"{label}_J_TXT_BLOB={jtxt.get('sha')}")
    emit(f"{label}_TREE_ENTRIES={len(tree.get('tree', []))}")
    emit(f"{label}_TREE_TRUNCATED={str(tree_truncated).lower()}")
    emit(f"{label}_REPOSITORY_INVARIANTS={'PASS' if ok else 'FAIL'}")
    if not ok:
        raise RuntimeError(f"{label}: repository invariants failed")
    return {
        "root_entries": names,
        "j_txt_blob": jtxt.get("sha"),
        "tree_entries": len(tree.get("tree", [])),
        "tree_truncated": tree_truncated,
    }


def archive_file(path, label):
    data = path.read_bytes()
    remote = f"archive/reports/probes/{path.name}"
    existing = gh_bytes(
        [f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],
        f"{label}_EXISTENCE_CHECK", check=False
    )
    local_blob = git_blob_sha(data)
    if existing is not None:
        existing_info = json.loads(existing)
        if existing_info.get("sha") != local_blob:
            raise RuntimeError(f"Refusing to overwrite non-identical archive path: {remote}")
        existing_readback = gh_bytes(
            ["-H", "Accept: application/vnd.github.raw",
             f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],
            f"{label}_EXISTING_READBACK"
        )
        if existing_readback != data:
            raise RuntimeError(f"Existing archive path has different bytes: {remote}")
        item = {
            "path": remote, "commit": "ALREADY_PRESENT",
            "blob": local_blob, "bytes": len(data),
            "sha256": sha256(data), "readback": "VERIFIED",
        }
        UPLOADED.append(item)
        emit(f"{label}_ARCHIVED_PATH={remote}")
        emit(f"{label}_GIT_BLOB={local_blob}")
        emit(f"{label}_BYTES={len(data)}")
        emit(f"{label}_SHA256={item['sha256']}")
        emit(f"{label}_READBACK=VERIFIED")
        return item
    payload = {
        "message": f"Archive Silver Palace CP60 {path.name}",
        "content": base64.b64encode(data).decode("ascii"),
        "branch": BRANCH,
    }
    payload_path = WORK / f"{label.lower()}_payload.json"
    payload_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    response_raw = gh_bytes(
        ["--method", "PUT", f"repos/{REPO}/contents/{remote}",
         "--input", str(payload_path)],
        f"{label}_UPLOAD"
    )
    response = json.loads(response_raw)
    remote_blob = response.get("content", {}).get("sha")
    if remote_blob != local_blob:
        raise RuntimeError(f"Git blob mismatch for {remote}: {remote_blob} != {local_blob}")
    readback = gh_bytes(
        ["-H", "Accept: application/vnd.github.raw",
         f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],
        f"{label}_READBACK"
    )
    if readback != data:
        raise RuntimeError(f"Byte-for-byte readback mismatch for {remote}")
    item = {
        "path": remote,
        "commit": response.get("commit", {}).get("sha"),
        "blob": remote_blob,
        "bytes": len(data),
        "sha256": sha256(data),
        "readback": "VERIFIED",
    }
    UPLOADED.append(item)
    emit(f"{label}_ARCHIVED_PATH={remote}")
    emit(f"{label}_COMMIT={item['commit']}")
    emit(f"{label}_GIT_BLOB={item['blob']}")
    emit(f"{label}_BYTES={item['bytes']}")
    emit(f"{label}_SHA256={item['sha256']}")
    emit(f"{label}_READBACK=VERIFIED")
    return item


def write_diagnostic_report(reason):
    if REPORT.exists():
        return
    REPORT.write_text(
        "\n".join([
            "SILVER PALACE FPROPERTY REFERENCEPARM OWNER CONTEXT — CP60",
            f"CP60_TAG={TAG}",
            "CP60_STATUS=PRECHECK_FAILED",
            f"ERROR={reason}",
            "FPropertyLayoutValidated=NO",
            "CoreReads=0",
            "NewCoreCapture=NO",
            "ProcessAttached=NO",
            "LiveMemoryRead=NO",
            "GameMemoryWritten=NO",
            "IDAChanged=NO",
        ]) + "\n",
        encoding="utf-8",
    )


def main():
    global PROBE_EXIT_STATUS, GITHUB_ARCHIVE_STATUS
    emit(f"CP60_TAG={TAG}")
    emit("ROADMAP_ITEM=2_FField_FProperty")
    emit("SCOPE=READ_ONLY_CP37_CP38_SQLITE_NO_CORE_READS")
    emit("NO_NEW_CORE_CAPTURE=YES")
    emit("LIVE_PROCESS=NO")
    emit("IDA_ACCESS=NO")
    emit("GAME_MEMORY_WRITE=NO")

    auth_rc, _ = run_capture("GITHUB_AUTH", ["gh", "auth", "status"])
    if auth_rc:
        GITHUB_ARCHIVE_STATUS = "AUTH_REQUIRED"
        raise RuntimeError("GitHub CLI authentication is unavailable")

    repository = json.loads(gh_bytes([f"repos/{REPO}"], "REPOSITORY_METADATA"))
    if repository.get("default_branch") != BRANCH:
        raise RuntimeError(f"Unexpected default branch: {repository.get('default_branch')}")
    before = repo_invariants("PREFLIGHT")

    source_data = None
    source_url = f"https://raw.githubusercontent.com/{REPO}/{SOURCE_COMMIT}/{SOURCE_PATH}"
    rc, _ = run_capture(
        "DOWNLOAD_CP60_SOURCE",
        ["curl", "--fail", "--location", "--silent", "--show-error",
         "--retry", "2", "--connect-timeout", "20", source_url, "--output", str(SOURCE_FILE)]
    )
    if rc:
        raise RuntimeError("Unable to download immutable CP60 source")
    source_data = SOURCE_FILE.read_bytes()
    source_blob = git_blob_sha(source_data)
    emit(f"CP60_SOURCE_COMMIT={SOURCE_COMMIT}")
    emit(f"CP60_SOURCE_GIT_BLOB={source_blob}")
    if source_blob != SOURCE_BLOB:
        raise RuntimeError(f"CP60 source blob mismatch: {source_blob} != {SOURCE_BLOB}")
    emit("CP60_SOURCE_DOWNLOAD=VERIFIED")

    HELPER_FILE = download_pinned(HELPER_FILENAME, HELPER_COMMIT, HELPER_BLOB, "CP59_HELPER")
    emit(f"CP59_HELPER_COMMIT={HELPER_COMMIT}")

    header_url = f"https://raw.githubusercontent.com/{HEADER_REPO}/{HEADER_COMMIT}/{HEADER_PATH}"
    rc, _ = run_capture(
        "DOWNLOAD_EPROPERTYFLAGS_HEADER",
        ["curl", "--fail", "--location", "--silent", "--show-error",
         "--retry", "2", "--connect-timeout", "20", header_url, "--output", str(HEADER_FILE)]
    )
    if rc:
        raise RuntimeError("Unable to download pinned Unreal ObjectMacros.h")
    header_data = HEADER_FILE.read_bytes()
    header_blob = git_blob_sha(header_data)
    emit(f"EPROPERTYFLAGS_HEADER_COMMIT={HEADER_COMMIT}")
    emit(f"EPROPERTYFLAGS_HEADER_PATH={HEADER_PATH}")
    emit(f"EPROPERTYFLAGS_HEADER_GIT_BLOB={header_blob}")
    if header_blob != HEADER_BLOB:
        raise RuntimeError(f"ObjectMacros.h Git blob mismatch: {header_blob} != {HEADER_BLOB}")
    emit("EPROPERTYFLAGS_HEADER_DOWNLOAD=VERIFIED")

    all_sources = [HELPER_FILE, SOURCE_FILE]
    rc, _ = run_capture(
        "PY_COMPILE",
        [sys.executable, "-m", "py_compile", *map(str, all_sources)]
    )
    if rc:
        raise RuntimeError("py_compile failed for CP60 source or pinned CP59 helper")
    emit(f"PY_COMPILE_FILES={len(all_sources)}")
    emit("PY_COMPILE=PASS")

    rc, _ = run_capture(
        "CP60_SELF_TEST",
        [sys.executable, str(SOURCE_FILE), "self-test"]
    )
    if rc:
        raise RuntimeError("CP60 self-test failed")
    emit("CP60_SELF_TEST_STATUS=PASS")

    rc, _ = run_capture(
        "CP60_AUDIT",
        [sys.executable, str(SOURCE_FILE), "audit",
         "--report", str(REPORT), "--tag", TAG,
         "--header-file", str(HEADER_FILE)]
    )
    PROBE_EXIT_STATUS = rc
    emit(f"PROBE_EXIT_STATUS={PROBE_EXIT_STATUS}")
    if not REPORT.is_file() or REPORT.stat().st_size == 0:
        write_diagnostic_report(f"Probe did not produce its report; CP60_AUDIT_EXIT={rc}")
    report_bytes = REPORT.read_bytes()
    emit(f"REPORT_LOCAL={REPORT}")
    emit(f"REPORT_BYTES={len(report_bytes)}")
    emit(f"REPORT_SHA256={sha256(report_bytes)}")
    emit(f"REPORT_GIT_BLOB={git_blob_sha(report_bytes)}")
    emit("REPORT_EXISTS=YES")

    if PROBE_EXIT_STATUS != 0:
        emit("PROBE_RESULT=FAILED_OR_INCOMPLETE; report preserved for review")
    else:
        emit("PROBE_RESULT=EXIT_0; inspect audit classifications before semantic conclusions")

    LOG.write_text("\n".join(EVENTS) + "\n", encoding="utf-8")
    emit(f"TERMINAL_LOG_LOCAL={LOG}")
    emit(f"TERMINAL_LOG_BYTES={LOG.stat().st_size}")
    emit(f"TERMINAL_LOG_SHA256={sha256(LOG.read_bytes())}")

    try:
        # Refresh the baseline immediately before the first repository write.
        before = repo_invariants("PRE_ARCHIVE")
        archive_file(REPORT, "REPORT")
        archive_file(LOG, "TERMINAL_LOG")
        after = repo_invariants("POST_REPORT_AND_LOG")
        GITHUB_ARCHIVE_STATUS = "REPORT_AND_TERMINAL_SUCCESS"
    except Exception as exc:
        GITHUB_ARCHIVE_STATUS = "FAILED"
        emit(f"GITHUB_ARCHIVE_ERROR={type(exc).__name__}: {exc}")
        raise

    receipt_lines = [
        "SILVER PALACE CP60 FINALIZATION RECEIPT",
        f"CP60_TAG={TAG}",
        f"PROBE_EXIT_STATUS={PROBE_EXIT_STATUS}",
        f"GITHUB_ARCHIVE_STATUS={GITHUB_ARCHIVE_STATUS}",
        "FINALIZATION_RECEIPT_STATUS=SELF_ARCHIVE_IN_PROGRESS",
        f"PREFLIGHT={json.dumps(before, sort_keys=True)}",
        f"POST_REPORT_AND_LOG={json.dumps(after, sort_keys=True)}",
    ]
    for item in UPLOADED:
        receipt_lines.append("ARCHIVED_FILE=" + json.dumps(item, sort_keys=True))
    receipt_lines.extend([
        "FPropertyLayoutValidated=NO",
        "SEMANTIC_PROMOTION=NOT_PERFORMED",
        "UFUNCTION_STAGE=NOT_STARTED",
    ])
    RECEIPT.write_text("\n".join(receipt_lines) + "\n", encoding="utf-8")
    receipt_item = archive_file(RECEIPT, "FINALIZATION_RECEIPT")
    final_state = repo_invariants("FINAL")
    GITHUB_ARCHIVE_STATUS = "SUCCESS"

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
    if GITHUB_ARCHIVE_STATUS == "SUCCESS":
        return
    if GITHUB_ARCHIVE_STATUS == "AUTH_REQUIRED":
        return
    try:
        auth = subprocess.run(
            ["gh", "auth", "status"], stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT
        )
        if auth.returncode:
            GITHUB_ARCHIVE_STATUS = "AUTH_REQUIRED"
            emit("FAILURE_ARCHIVE_AUTH=FAILED")
            return
        if not REPORT.exists():
            write_diagnostic_report(reason)
        LOG.write_text("\n".join(EVENTS) + "\n", encoding="utf-8")
        final_state = repo_invariants("FAILURE_ARCHIVE_PREFLIGHT")
        archive_file(REPORT, "FAILURE_REPORT")
        archive_file(LOG, "FAILURE_TERMINAL_LOG")
        final_state = repo_invariants("FAILURE_ARCHIVE_FINAL")
        receipt_lines = [
            "SILVER PALACE CP60 FAILURE FINALIZATION RECEIPT",
            f"CP60_TAG={TAG}",
            f"PROBE_EXIT_STATUS={PROBE_EXIT_STATUS}",
            f"REASON={reason}",
            "GITHUB_ARCHIVE_STATUS=SUCCESS_WITH_PROBE_OR_PRECHECK_FAILURE",
            f"FINAL_STATE={json.dumps(final_state, sort_keys=True)}",
        ]
        for item in UPLOADED:
            receipt_lines.append("ARCHIVED_FILE=" + json.dumps(item, sort_keys=True))
        RECEIPT.write_text("\n".join(receipt_lines) + "\n", encoding="utf-8")
        archive_file(RECEIPT, "FAILURE_FINALIZATION_RECEIPT")
        repo_invariants("FAILURE_RECEIPT_FINAL")
        GITHUB_ARCHIVE_STATUS = "SUCCESS_WITH_PROBE_OR_PRECHECK_FAILURE"
    except Exception as archive_error:
        GITHUB_ARCHIVE_STATUS = "FAILED"
        emit(f"FAILURE_ARCHIVE_ERROR={type(archive_error).__name__}: {archive_error}")


def run():
    status = 0
    try:
        status = main()
    except Exception as exc:
        status = 1
        emit(f"CP60_RUNNER_ERROR={type(exc).__name__}: {exc}")
        for line in traceback.format_exc().rstrip().splitlines():
            emit(line)
        best_effort_failure_archive(f"{type(exc).__name__}: {exc}")
        emit(f"REPORT_LOCAL={REPORT}")
        emit("LOCAL_EVIDENCE_PRESERVED=YES")
    finally:
        if not LOG.exists():
            LOG.write_text("\n".join(EVENTS) + "\n", encoding="utf-8")
        emit(f"TERMINAL_LOG_LOCAL={LOG}")
        emit(f"GITHUB_ARCHIVE_STATUS={GITHUB_ARCHIVE_STATUS}")
        emit(f"RUNNER_EXIT_STATUS={status}")
    return status


if __name__ == "__main__":
    raise SystemExit(run())
