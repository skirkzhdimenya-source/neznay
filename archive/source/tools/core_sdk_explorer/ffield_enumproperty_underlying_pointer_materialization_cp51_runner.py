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
SOURCE_COMMIT = "d545785e53bee661e28f3fce531d13192767a689"
SOURCE_PATH = "archive/source/tools/core_sdk_explorer/ffield_enumproperty_underlying_pointer_materialization_cp51.py"
SOURCE_BLOB = "49d49a3dc221d96c4b2b3728cc01dc5267a8a8f5"
DEPENDENCY_COMMIT = "042a1095a7868a31bf49ca9e11f3f27646203dfc"
DEPENDENCIES = [
    ("core_address_space_probe.py", "f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147"),
    ("guobjectarray_discovery_probe.py", "4bb17b8beb7ac35745a1a78aff1e6d4628077838"),
    ("uobject_reflection_relationship_validation_probe.py", "8aa08cdcd167ac89b8ffc23cc0d5203cf2a1db9f"),
    ("ustruct_childproperties_validation_probe.py", "2baaf1dc62175827f23c89dff91f288f6d42b409"),
    ("ffield_full_chain_validation_probe.py", "a7d8212da067a503290b2f38f96cb7b2656da1ae"),
    ("ffield_property_layout_candidate_validation_probe.py", "b9a1fe2df393d12190e90522a1e9226dc0aebb86"),
    ("ffield_property_semantic_relation_validation_probe.py", "023c27669ffa2b44ee6883eddec4ed2cccfd5734"),
]
EXPECTED_J_BLOB = "764560bad2fc698e137162ce0f6295f567d1f178"
TAG = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S") + f"_{os.getpid()}"
TMP = pathlib.Path(tempfile.gettempdir())
WORK = pathlib.Path(tempfile.mkdtemp(prefix=f"sp_cp51_{TAG}_"))
SOURCE_DIR = WORK / "source"
SOURCE_DIR.mkdir()
SOURCE_FILE = SOURCE_DIR / pathlib.Path(SOURCE_PATH).name
REPORT = TMP / f"SilverPalace_FField_EnumProperty_Underlying_CP51_{TAG}.txt"
LOG = TMP / f"SilverPalace_FField_EnumProperty_Underlying_CP51_Terminal_{TAG}.txt"
RECEIPT = TMP / f"SilverPalace_FField_EnumProperty_Underlying_CP51_Finalization_{TAG}.txt"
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
        "message": f"Archive Silver Palace CP51 {path.name}",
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
            "SILVER PALACE ENUMPROPERTY +0x70 TARGET MATERIALIZATION — CP51",
            f"CP51_TAG={TAG}",
            "CP51_STATUS=PRECHECK_FAILED",
            f"ERROR={reason}",
            "FPropertyLayoutValidated=NO",
            "CoreAccess=NOT_STARTED_OR_READ_ONLY",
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
    emit(f"CP51_TAG={TAG}")
    emit("ROADMAP_ITEM=2_FField_FProperty")
    emit("SCOPE=TARGETED_READ_ONLY_EXISTING_CORE")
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
        "DOWNLOAD_CP51_SOURCE",
        ["curl", "--fail", "--location", "--silent", "--show-error",
         "--retry", "2", "--connect-timeout", "20", source_url, "--output", str(SOURCE_FILE)]
    )
    if rc:
        raise RuntimeError("Unable to download immutable CP51 source")
    source_data = SOURCE_FILE.read_bytes()
    source_blob = git_blob_sha(source_data)
    emit(f"CP51_SOURCE_COMMIT={SOURCE_COMMIT}")
    emit(f"CP51_SOURCE_GIT_BLOB={source_blob}")
    if source_blob != SOURCE_BLOB:
        raise RuntimeError(f"CP51 source blob mismatch: {source_blob} != {SOURCE_BLOB}")
    emit("CP51_SOURCE_DOWNLOAD=VERIFIED")

    dependency_paths = []
    for index, (filename, expected_blob) in enumerate(DEPENDENCIES, start=1):
        dependency_paths.append(download_pinned(
            filename, DEPENDENCY_COMMIT, expected_blob, f"DEPENDENCY_{index}_{filename}"
        ))

    all_sources = [SOURCE_FILE, *dependency_paths]
    rc, _ = run_capture(
        "PY_COMPILE",
        [sys.executable, "-m", "py_compile", *map(str, all_sources)]
    )
    if rc:
        raise RuntimeError("py_compile failed for one or more pinned CP51 source files")
    emit(f"PY_COMPILE_FILES={len(all_sources)}")
    emit("PY_COMPILE=PASS")

    rc, _ = run_capture(
        "CP51_SELF_TEST",
        [sys.executable, str(SOURCE_FILE), "self-test"]
    )
    if rc:
        raise RuntimeError("CP51 self-test failed")
    emit("CP51_SELF_TEST_STATUS=PASS")

    rc, _ = run_capture(
        "CP51_AUDIT",
        [sys.executable, str(SOURCE_FILE), "audit",
         "--report", str(REPORT), "--tag", TAG]
    )
    PROBE_EXIT_STATUS = rc
    emit(f"PROBE_EXIT_STATUS={PROBE_EXIT_STATUS}")
    if not REPORT.is_file() or REPORT.stat().st_size == 0:
        write_diagnostic_report(f"Probe did not produce its report; CP51_AUDIT_EXIT={rc}")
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
        "SILVER PALACE CP51 FINALIZATION RECEIPT",
        f"CP51_TAG={TAG}",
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
            "SILVER PALACE CP51 FAILURE FINALIZATION RECEIPT",
            f"CP51_TAG={TAG}",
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
        emit(f"CP51_RUNNER_ERROR={type(exc).__name__}: {exc}")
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
