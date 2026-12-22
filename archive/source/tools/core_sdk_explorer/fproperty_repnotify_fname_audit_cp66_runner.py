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
SOURCE_COMMIT = "2ef7c0ba1ea84d9213602357e98f24eab3432412"
SOURCE_PATH = "archive/source/tools/core_sdk_explorer/fproperty_repnotify_fname_audit_cp66.py"
SOURCE_BLOB = "7355e9282dd9c8712bee5acf0ace48938eab3a77"
UPSTREAM_COMMIT = "57158df66100894d30bfab1ef1050c8ca62b4707"
UPSTREAM_FILES = [
    ("UnrealType_h", "Engine/Source/Runtime/CoreUObject/Public/UObject/UnrealType.h",
     "6390b9fba64668ba1123cc6667759b5e9a5ed885"),
    ("NameTypes_h", "Engine/Source/Runtime/Core/Public/UObject/NameTypes.h",
     "5d87c755ad6e036c37207175c564bc8f5bacd6c9"),
    ("ObjectMacros_h", "Engine/Source/Runtime/CoreUObject/Public/UObject/ObjectMacros.h",
     "4356a27f915d034143c55e2be691a0823c7ffdb5"),
    ("UhtProperty_cs", "Engine/Source/Programs/Shared/EpicGames.UHT/Types/UhtProperty.cs",
     "222bac7ca0fb06b849a3ffe5d0ff1fcd32e80f84"),
    ("Property_cpp", "Engine/Source/Runtime/CoreUObject/Private/UObject/Property.cpp",
     "309d43fd659a98057f424c7045c8e6ed9879a910"),
    ("DataReplication_cpp", "Engine/Source/Runtime/Engine/Private/DataReplication.cpp",
     "346305269f69fd67463965796120ced62feaa0c7"),
    ("RepLayout_cpp", "Engine/Source/Runtime/Engine/Private/RepLayout.cpp",
     "04340381f6c4a13c3739e8ac4ecf9d6aa750916f"),
]
EXPECTED_J_BLOB = "14e89f27bdb478bc3e0357b42366823d5b2cc785"
TAG = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S") + f"_{os.getpid()}"
TMP = pathlib.Path(tempfile.gettempdir())
WORK = pathlib.Path(tempfile.mkdtemp(prefix=f"sp_cp66_{TAG}_"))
SOURCE_FILE = WORK / pathlib.Path(SOURCE_PATH).name
UPSTREAM_DIR = WORK / "upstream"
UPSTREAM_DIR.mkdir()
CP37_DB = pathlib.Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"
CP38_DB = pathlib.Path.home() / "SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite"
REPORT = TMP / f"SilverPalace_FProperty_RepNotify_FName_CP66_{TAG}.txt"
LOG = TMP / f"SilverPalace_FProperty_RepNotify_FName_CP66_Terminal_{TAG}.txt"
RECEIPT = TMP / f"SilverPalace_FProperty_RepNotify_FName_CP66_Finalization_{TAG}.txt"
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
        emit(f"{label}_EXIT={process.returncode}")
        if error:
            emit(f"{label}_ERROR={error}")
        if check:
            raise RuntimeError(f"{label} failed")
        if "HTTP 404" in error or '"status":404' in error:
            return None
        raise RuntimeError(f"{label} failed for a reason other than not-found")
    return process.stdout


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
        readback = gh_bytes(["-H", "Accept: application/vnd.github.raw",
                             f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],
                            f"{label}_EXISTING_READBACK")
        if readback != data:
            raise RuntimeError(f"Existing archive path readback mismatch: {remote}")
        item = {"path": remote, "commit": "ALREADY_PRESENT", "blob": local_blob,
                "bytes": len(data), "sha256": sha256(data), "readback": "VERIFIED"}
    else:
        payload = {"message": f"Archive Silver Palace CP66 {path.name}",
                   "content": base64.b64encode(data).decode("ascii"), "branch": BRANCH}
        payload_path = WORK / f"{label.lower()}_payload.json"
        payload_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        response_raw = gh_bytes(["--method", "PUT", f"repos/{REPO}/contents/{remote}",
                                 "--input", str(payload_path)], f"{label}_UPLOAD")
        response = json.loads(response_raw)
        remote_blob = response.get("content", {}).get("sha")
        if remote_blob != local_blob:
            raise RuntimeError(f"Git blob mismatch for {remote}: {remote_blob} != {local_blob}")
        readback = gh_bytes(["-H", "Accept: application/vnd.github.raw",
                             f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],
                            f"{label}_READBACK")
        if readback != data:
            raise RuntimeError(f"Byte-for-byte readback mismatch for {remote}")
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


def download_upstream(label, relative_path, expected_blob):
    destination = UPSTREAM_DIR / pathlib.Path(relative_path).name
    url = f"https://raw.githubusercontent.com/UnrealEngine/UnrealEngine/{UPSTREAM_COMMIT}/{relative_path}"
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
        raise RuntimeError(f"Unable to download pinned upstream file {relative_path}")
    data = destination.read_bytes()
    actual = git_blob_sha(data)
    emit(f"{label}_UPSTREAM_COMMIT={UPSTREAM_COMMIT}")
    emit(f"{label}_UPSTREAM_PATH={relative_path}")
    emit(f"{label}_UPSTREAM_GIT_BLOB={actual}")
    if actual != expected_blob:
        raise RuntimeError(f"Upstream blob mismatch for {relative_path}: {actual} != {expected_blob}")
    emit(f"{label}_DOWNLOAD=VERIFIED")
    return destination



def write_diagnostic_report(reason):
    if REPORT.exists():
        return
    REPORT.write_text("\n".join([
        "SILVER PALACE FPROPERTY HEADER CANDIDATE DISCRIMINATION — CP66",
        f"CP66_TAG={TAG}",
        "CP66_STATUS=PRECHECK_FAILED",
        f"ERROR={reason}",
        "SCOPE=READ_ONLY_CP37_CP38_SQLITE_ONLY",
        "CORE_READS=0",
        "NEW_CORE_CAPTURE=NO",
        "LIVE_PROCESS_ACCESS=NO",
        "IDA_ACCESS=NO",
        "GAME_MEMORY_WRITES=NO",
        "DATABASE_WRITES=NO",
        "FPropertyLayoutValidated=NO",
    ]) + "\n", encoding="utf-8")


def write_log():
    LOG.write_text("\n".join(EVENTS) + "\n", encoding="utf-8")


def main():
    global PROBE_EXIT_STATUS, GITHUB_ARCHIVE_STATUS
    emit(f"CP66_TAG={TAG}")
    emit("ROADMAP_ITEM=2_FField_FProperty")
    emit("SCOPE=READ_ONLY_CP37_CP38_SQLITE_ONLY")
    emit("NO_NEW_CORE_CAPTURE=YES")
    emit("CORE_READS=0")
    emit("LIVE_PROCESS=NO")
    emit("IDA_ACCESS=NO")
    emit("GAME_MEMORY_WRITE=NO")
    emit(f"CP37_DB_LOCAL={CP37_DB}")
    emit(f"CP38_DB_LOCAL={CP38_DB}")

    auth = subprocess.run(["gh", "auth", "status"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    emit("GITHUB_AUTH_EXIT=" + str(auth.returncode))
    for line in auth.stdout.decode("utf-8", "replace").rstrip().splitlines():
        emit(line)
    if auth.returncode:
        GITHUB_ARCHIVE_STATUS = "AUTH_REQUIRED"
        raise RuntimeError("GitHub CLI authentication is unavailable")

    repository = json.loads(gh_bytes([f"repos/{REPO}"], "REPOSITORY_METADATA"))
    if repository.get("default_branch") != BRANCH:
        raise RuntimeError(f"Unexpected default branch: {repository.get('default_branch')}")
    before = repo_invariants("PREFLIGHT")

    source_url = f"https://raw.githubusercontent.com/{REPO}/{SOURCE_COMMIT}/{SOURCE_PATH}"
    process = subprocess.run(["curl", "--fail", "--location", "--silent", "--show-error",
                              "--retry", "2", "--connect-timeout", "20",
                              source_url, "--output", str(SOURCE_FILE)],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    emit(f"DOWNLOAD_CP66_SOURCE_EXIT={process.returncode}")
    if process.stdout:
        for line in process.stdout.decode("utf-8", "replace").rstrip().splitlines():
            emit(line)
    if process.returncode:
        raise RuntimeError("Unable to download pinned CP66 source")
    source_data = SOURCE_FILE.read_bytes()
    actual_blob = git_blob_sha(source_data)
    emit(f"CP66_SOURCE_COMMIT={SOURCE_COMMIT}")
    emit(f"CP66_SOURCE_GIT_BLOB={actual_blob}")
    if actual_blob != SOURCE_BLOB:
        raise RuntimeError(f"CP66 source blob mismatch: {actual_blob} != {SOURCE_BLOB}")
    emit("CP66_SOURCE_DOWNLOAD=VERIFIED")
    upstream_paths = {}
    for label, relative_path, expected_blob in UPSTREAM_FILES:
        upstream_paths[label] = download_upstream(label, relative_path, expected_blob)

    compile_process = subprocess.run([sys.executable, "-m", "py_compile", str(SOURCE_FILE)],
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    emit(f"PY_COMPILE_EXIT={compile_process.returncode}")
    for line in compile_process.stdout.decode("utf-8", "replace").rstrip().splitlines():
        emit(line)
    if compile_process.returncode:
        raise RuntimeError("CP66 py_compile failed")
    emit("PY_COMPILE=PASS")

    test_process = subprocess.run([sys.executable, str(SOURCE_FILE), "self-test"],
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    emit(f"CP66_SELF_TEST_EXIT={test_process.returncode}")
    test_output = test_process.stdout.decode("utf-8", "replace")
    for line in test_output.rstrip().splitlines():
        emit(line)
    if (test_process.returncode or "CP66_SELF_TEST=PASS" not in test_output or
            "CP66_SELF_TEST_CASES=20" not in test_output):
        raise RuntimeError("CP66 self-test failed or expected 20-case suite was not reported")

    audit_process = subprocess.run(
        [sys.executable, str(SOURCE_FILE), "audit", "--report", str(REPORT),
         "--tag", TAG, "--cp37-db", str(CP37_DB), "--cp38-db", str(CP38_DB),
         "--upstream-dir", str(UPSTREAM_DIR)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )
    PROBE_EXIT_STATUS = audit_process.returncode
    emit(f"CP66_AUDIT_EXIT={PROBE_EXIT_STATUS}")
    for line in audit_process.stdout.decode("utf-8", "replace").rstrip().splitlines():
        emit(line)
    emit(f"PROBE_EXIT_STATUS={PROBE_EXIT_STATUS}")
    if not REPORT.is_file() or REPORT.stat().st_size == 0:
        write_diagnostic_report(f"CP66 audit did not create its report; exit={PROBE_EXIT_STATUS}")
    report_data = REPORT.read_bytes()
    emit(f"REPORT_LOCAL={REPORT}")
    emit(f"REPORT_BYTES={len(report_data)}")
    emit(f"REPORT_SHA256={sha256(report_data)}")
    emit(f"REPORT_GIT_BLOB={git_blob_sha(report_data)}")
    emit("REPORT_EXISTS=YES")

    pre_archive = repo_invariants("PRE_ARCHIVE")
    archive_file(REPORT, "REPORT")
    write_log()
    log_item = archive_file(LOG, "TERMINAL_LOG")
    post_archive = repo_invariants("POST_REPORT_AND_LOG")

    receipt_lines = [
        "SILVER PALACE CP66 FINALIZATION RECEIPT",
        f"CP66_TAG={TAG}",
        f"PROBE_EXIT_STATUS={PROBE_EXIT_STATUS}",
        f"GITHUB_ARCHIVE_STATUS={'REPORT_AND_TERMINAL_SUCCESS' if PROBE_EXIT_STATUS == 0 else 'SUCCESS_WITH_PROBE_FAILURE'}",
        f"PRE_ARCHIVE={json.dumps(pre_archive, sort_keys=True)}",
        f"POST_REPORT_AND_LOG={json.dumps(post_archive, sort_keys=True)}",
        "TERMINAL_LOG=" + json.dumps(log_item, sort_keys=True),
        "FPropertyLayoutValidated=NO",
        "UFUNCTION_STAGE=NOT_STARTED",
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
        write_log()
        archive_file(LOG, "FAILURE_TERMINAL_LOG")
        final_state = repo_invariants("FAILURE_ARCHIVE_FINAL")
        receipt_lines = [
            "SILVER PALACE CP66 FAILURE FINALIZATION RECEIPT",
            f"CP66_TAG={TAG}",
            f"PROBE_EXIT_STATUS={PROBE_EXIT_STATUS}",
            f"REASON={reason}",
            f"FINAL_STATE={json.dumps(final_state, sort_keys=True)}",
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
        emit(f"CP66_RUNNER_ERROR={type(exc).__name__}: {exc}")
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
