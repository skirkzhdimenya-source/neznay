#!/usr/bin/env python3
from __future__ import annotations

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
SOURCE_COMMIT = "c810a6532ad185e184db1ca63281848aae67621e"
SOURCE_PATH = "archive/source/tools/core_sdk_explorer/ffieldclass_descriptor_tail_recon_cp73.py"
SOURCE_BLOB = "8713220ed332255f339ece0d3f75af91e9c25668"
TEST_COMMIT = "cba350e00f3e701c24c0410ca471101f5c196253"
TEST_PATH = "archive/source/tools/core_sdk_explorer/test_ffieldclass_descriptor_tail_recon_cp73.py"
TEST_BLOB = "f8186d472bf6e0293c46d3c90bb856930286428a"
EVIDENCE_COMMIT = "8a277894a5ac4db7c384875276ae7b50723613af"
EVIDENCE_FILES = [
    ("CP73_CONTRACT", "archive/docs/CP73_FFIELDCLASS_DESCRIPTOR_TAIL_RECON_CONTRACT.md",
     "ba04a90b83f0b78ac47cf08e86dfc482ca06e1c1"),
    ("CP69_INVENTORY", "archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Recon_CP69_20261222_171315_19005.txt",
     "0a0421f7c5f6f00abf53602a5b66517cc3e003c2"),
    ("CP15_REPORT", "archive/reports/probes/SilverPalace_FField_Full_Chain_Validation_20261220_122450.txt",
     "76c2ba7a9f849aea21cb3e86c488468c83f29d2f"),
]
DEPENDENCY_COMMIT = "4473c89422e52eaa0e2eda2469b7a13e20c71c8c"
DEPENDENCIES = [
    ("core_address_space_probe.py", "f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147"),
    ("guobjectarray_discovery_probe.py", "4bb17b8beb7ac35745a1a78aff1e6d4628077838"),
    ("uobject_reflection_relationship_validation_probe.py", "183eff7e3d98f88ed36b8a88d598b4f7a3437ce6"),
    ("ustruct_childproperties_validation_probe.py", "2baaf1dc62175827f23c89dff91f288f6d42b409"),
    ("ffield_full_chain_validation_probe.py", "a7d8212da067a503290b2f38f96cb7b2656da1ae"),
]
EXPECTED_J_BLOB = "14e89f27bdb478bc3e0357b42366823d5b2cc785"
REGISTRY_LOCAL_PATH = pathlib.Path("/tmp/SilverPalace_UObject_Registry_20261220.jsonl.gz")
REGISTRY_ARCHIVE_COMMIT = "92013e72c32d1b0b3019f35b95677de80eb7f8b0"
REGISTRY_ARCHIVE_PATH = "archive/data/SilverPalace_UObject_Registry_20261220.jsonl.gz"
REGISTRY_ARCHIVE_BLOB = "6fb7d26285cf26c56af9b535167f11fe40437300"
REGISTRY_EXPECTED_BYTES = 61_276_873
REGISTRY_EXPECTED_SHA256 = "ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672"
TAG = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S") + f"_{os.getpid()}"
TMP = pathlib.Path(tempfile.gettempdir())
WORK = pathlib.Path(tempfile.mkdtemp(prefix=f"sp_cp73_{TAG}_"))
SOURCE_DIR = WORK / "source"
SOURCE_DIR.mkdir()
SOURCE_FILE = SOURCE_DIR / pathlib.Path(SOURCE_PATH).name
TEST_FILE = SOURCE_DIR / pathlib.Path(TEST_PATH).name
REPORT = TMP / f"SilverPalace_FFieldClass_Descriptor_Tail_CP73_{TAG}.txt"
LOG = TMP / f"SilverPalace_FFieldClass_Descriptor_Tail_CP73_Terminal_{TAG}.txt"
RECEIPT = TMP / f"SilverPalace_FFieldClass_Descriptor_Tail_CP73_Finalization_{TAG}.txt"
EVENTS = []
PROBE_EXIT_STATUS = 1
CP73_STATUS = "NOT_RUN"
GITHUB_ARCHIVE_STATUS = "NOT_ATTEMPTED"
UPLOADED = []
REGISTRY_STAGING_INFO = None


def emit(value=""):
    line = str(value)
    print(line, flush=True)
    EVENTS.append(line)


def git_blob_sha(data):
    header = b"blob " + str(len(data)).encode("ascii") + b"\0"
    return hashlib.sha1(header + data).hexdigest()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def run_capture(label, args, check=False, env=None):
    emit(f"{label}_COMMAND=" + " ".join(str(part) for part in args))
    process = subprocess.run(
        args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env
    )
    output = process.stdout.decode("utf-8", "replace")
    emit(f"{label}_EXIT={process.returncode}")
    if output:
        for line in output.rstrip("\n").splitlines():
            emit(line)
    if check and process.returncode:
        raise RuntimeError(f"{label} exited with {process.returncode}")
    return process.returncode, output


def gh_bytes(args, label, check=True):
    process = subprocess.run(
        ["gh", "api", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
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
    tree_raw = gh_bytes(
        [f"repos/{REPO}/git/trees/{BRANCH}?recursive=1"], f"{label}_TREE"
    )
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


def download_pinned(filename, commit, expected_blob, label, destination=None, path=None):
    target = destination or (SOURCE_DIR / filename)
    remote_path = path or f"archive/source/tools/core_sdk_explorer/{filename}"
    url = f"https://raw.githubusercontent.com/{REPO}/{commit}/{remote_path}"
    rc, _ = run_capture(
        f"DOWNLOAD_{label}",
        [
            "curl", "--fail", "--location", "--silent", "--show-error",
            "--retry", "2", "--connect-timeout", "20",
            url, "--output", str(target),
        ],
    )
    if rc:
        raise RuntimeError(f"Unable to download pinned file {filename}")
    data = target.read_bytes()
    actual = git_blob_sha(data)
    emit(f"{label}_COMMIT={commit}")
    emit(f"{label}_GIT_BLOB={actual}")
    if actual != expected_blob:
        raise RuntimeError(
            f"Git blob mismatch for {filename}: {actual} != {expected_blob}"
        )
    emit(f"{label}_DOWNLOAD=VERIFIED")
    return target


def archive_file(path, label):
    data = path.read_bytes()
    remote = f"archive/reports/probes/{path.name}"
    existing = gh_bytes(
        [f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],
        f"{label}_EXISTENCE_CHECK",
        check=False,
    )
    local_blob = git_blob_sha(data)
    if existing is not None:
        existing_info = json.loads(existing)
        if existing_info.get("sha") != local_blob:
            raise RuntimeError(f"Refusing to overwrite non-identical path: {remote}")
        existing_readback = gh_bytes(
            [
                "-H", "Accept: application/vnd.github.raw",
                f"repos/{REPO}/contents/{remote}?ref={BRANCH}",
            ],
            f"{label}_EXISTING_READBACK",
        )
        if existing_readback != data:
            raise RuntimeError(f"Existing archive path has different bytes: {remote}")
        item = {
            "path": remote, "commit": "ALREADY_PRESENT", "blob": local_blob,
            "bytes": len(data), "sha256": sha256(data), "readback": "VERIFIED",
        }
        UPLOADED.append(item)
        emit(f"{label}_ARCHIVED_PATH={remote}")
        emit(f"{label}_GIT_BLOB={local_blob}")
        emit(f"{label}_BYTES={len(data)}")
        emit(f"{label}_SHA256={item['sha256']}")
        emit(f"{label}_READBACK=VERIFIED")
        return item

    payload = {
        "message": f"Archive Silver Palace CP73 {path.name}",
        "content": base64.b64encode(data).decode("ascii"),
        "branch": BRANCH,
    }
    payload_path = WORK / f"{label.lower()}_payload.json"
    payload_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    response_raw = gh_bytes(
        [
            "--method", "PUT", f"repos/{REPO}/contents/{remote}",
            "--input", str(payload_path),
        ],
        f"{label}_UPLOAD",
    )
    response = json.loads(response_raw)
    remote_blob = response.get("content", {}).get("sha")
    if remote_blob != local_blob:
        raise RuntimeError(f"Git blob mismatch for {remote}: {remote_blob} != {local_blob}")
    readback = gh_bytes(
        [
            "-H", "Accept: application/vnd.github.raw",
            f"repos/{REPO}/contents/{remote}?ref={BRANCH}",
        ],
        f"{label}_READBACK",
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



def file_hashes(path):
    path = pathlib.Path(path)
    size = path.stat().st_size
    sha256_digest = hashlib.sha256()
    git_digest = hashlib.sha1()
    git_digest.update(b"blob " + str(size).encode("ascii") + b"\0")
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            sha256_digest.update(chunk)
            git_digest.update(chunk)
    return size, sha256_digest.hexdigest(), git_digest.hexdigest()


def verify_registry_dataset(path):
    path = pathlib.Path(path)
    if not path.is_file():
        raise RuntimeError(f"Registry dataset is missing: {path}")
    size, sha256_value, git_blob = file_hashes(path)
    emit(f"REGISTRY_LOCAL_PATH={path}")
    emit(f"REGISTRY_BYTES={size}")
    emit(f"REGISTRY_SHA256={sha256_value}")
    emit(f"REGISTRY_GIT_BLOB={git_blob}")
    if size != REGISTRY_EXPECTED_BYTES:
        raise RuntimeError(
            f"Registry byte-size mismatch: {size} != {REGISTRY_EXPECTED_BYTES}"
        )
    if sha256_value != REGISTRY_EXPECTED_SHA256:
        raise RuntimeError(
            f"Registry SHA-256 mismatch: {sha256_value} != {REGISTRY_EXPECTED_SHA256}"
        )
    if git_blob != REGISTRY_ARCHIVE_BLOB:
        raise RuntimeError(
            f"Registry Git blob mismatch: {git_blob} != {REGISTRY_ARCHIVE_BLOB}"
        )
    emit("REGISTRY_INPUT_VERIFIED=YES")
    return {
        "path": str(path),
        "bytes": size,
        "sha256": sha256_value,
        "git_blob": git_blob,
        "source_commit": REGISTRY_ARCHIVE_COMMIT,
        "source_path": REGISTRY_ARCHIVE_PATH,
    }


def ensure_registry_dataset():
    target = REGISTRY_LOCAL_PATH
    if target.exists():
        emit("REGISTRY_STAGING=EXISTING_FILE_CHECK")
        return verify_registry_dataset(target)

    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix="SilverPalace_UObject_Registry_CP73_",
        suffix=".partial",
        dir=str(target.parent),
    )
    os.close(fd)
    temporary = pathlib.Path(temp_name)
    url = (
        f"https://raw.githubusercontent.com/{REPO}/"
        f"{REGISTRY_ARCHIVE_COMMIT}/{REGISTRY_ARCHIVE_PATH}"
    )
    emit(f"REGISTRY_ARCHIVE_COMMIT={REGISTRY_ARCHIVE_COMMIT}")
    emit(f"REGISTRY_ARCHIVE_PATH={REGISTRY_ARCHIVE_PATH}")
    emit(f"REGISTRY_ARCHIVE_BLOB_EXPECTED={REGISTRY_ARCHIVE_BLOB}")
    try:
        rc, _ = run_capture(
            "DOWNLOAD_REGISTRY_DATASET",
            [
                "curl", "--fail", "--location", "--silent", "--show-error",
                "--retry", "2", "--connect-timeout", "20",
                url, "--output", str(temporary),
            ],
        )
        if rc:
            raise RuntimeError("Unable to download the exact archived CP6 registry gzip")
        verify_registry_dataset(temporary)
        try:
            os.link(temporary, target)
        except FileExistsError:
            raise RuntimeError(
                f"Registry path appeared during download; refusing to overwrite: {target}"
            )
        return verify_registry_dataset(target)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass

def write_diagnostic_report(reason):
    if REPORT.exists():
        return
    REPORT.write_text(
        "\n".join([
            "SILVER PALACE FFIELDCLASS DESCRIPTOR-TAIL RAW RECONNAISSANCE — CP73",
            f"CP73_TAG={TAG}",
            "CP73_STATUS=PRECHECK_FAILED",
            f"ERROR={reason}",
            "FPropertyLayoutValidated=NO",
            "CORE_ACCESS=NOT_STARTED_OR_READ_ONLY",
            "CORE_MODIFIED=NO",
            "NEW_CORE_CAPTURE=NO",
            "PROCESS_ATTACHED=NO",
            "LIVE_MEMORY_READ=NO",
            "DEBUGGER_USED=NO",
            "GAME_MEMORY_WRITTEN=NO",
            "IDA_ACCESSED=NO",
            "SQLITE_ACCESSED=NO",
            "FIELDCLASS_REGISTRY_IDENTIFIED=NO",
            "CONSTRUCTFN_IDENTIFIED=NO",
            "ALLOCATION_SIZE_IDENTIFIED=NO",
            "GETFIELDSIZE_IDENTIFIED=NO",
            "STAGE_2=OPEN",
            "STAGE_3_UFUNCTION=BLOCKED",
        ]) + "\n",
        encoding="utf-8",
    )


def main_run():
    global PROBE_EXIT_STATUS, CP73_STATUS, GITHUB_ARCHIVE_STATUS, REGISTRY_STAGING_INFO
    if sys.version_info < (3, 11):
        raise RuntimeError(f"Python 3.11+ required; found {sys.version.split()[0]}")
    emit(f"PYTHON_VERSION={sys.version.split()[0]}")
    emit(f"CP73_TAG={TAG}")
    emit("ROADMAP_ITEM=2_FField_FProperty")
    emit("SCOPE=BOUNDED_READ_ONLY_EXISTING_CORE_DESCRIPTOR_TAILS")
    emit("NO_NEW_CORE_CAPTURE=YES")
    emit("LIVE_PROCESS=NO")
    emit("IDA_ACCESS=NO")
    emit("SQLITE_ACCESS=NO")
    emit("GAME_MEMORY_WRITE=NO")
    emit(f"CONTRACT_BLOB=ba04a90b83f0b78ac47cf08e86dfc482ca06e1c1")

    auth_rc, _ = run_capture("GITHUB_AUTH", ["gh", "auth", "status"])
    if auth_rc:
        GITHUB_ARCHIVE_STATUS = "AUTH_REQUIRED"
        raise RuntimeError("GitHub CLI authentication is unavailable")

    repository = json.loads(gh_bytes([f"repos/{REPO}"], "REPOSITORY_METADATA"))
    if repository.get("default_branch") != BRANCH:
        raise RuntimeError(f"Unexpected default branch: {repository.get('default_branch')}")
    before = repo_invariants("PREFLIGHT")

    download_pinned(
        pathlib.Path(SOURCE_PATH).name, SOURCE_COMMIT, SOURCE_BLOB,
        "CP73_SOURCE", destination=SOURCE_FILE, path=SOURCE_PATH,
    )
    download_pinned(
        pathlib.Path(TEST_PATH).name, TEST_COMMIT, TEST_BLOB,
        "CP73_TEST", destination=TEST_FILE, path=TEST_PATH,
    )
    evidence_paths = []
    for label, remote_path, expected_blob in EVIDENCE_FILES:
        evidence_paths.append(
            download_pinned(
                pathlib.Path(remote_path).name, EVIDENCE_COMMIT, expected_blob,
                label, destination=WORK / pathlib.Path(remote_path).name,
                path=remote_path,
            )
        )
    dependency_paths = []
    for index, (filename, expected_blob) in enumerate(DEPENDENCIES, start=1):
        dependency_paths.append(
            download_pinned(
                filename, DEPENDENCY_COMMIT, expected_blob,
                f"DEPENDENCY_{index}_{filename}",
            )
        )

    all_sources = [pathlib.Path(__file__).resolve(), SOURCE_FILE, TEST_FILE, *dependency_paths]
    rc, _ = run_capture(
        "PY_COMPILE",
        [sys.executable, "-m", "py_compile", *map(str, all_sources)],
    )
    if rc:
        raise RuntimeError("py_compile failed for a pinned CP73 source or dependency")
    emit(f"PY_COMPILE_FILES={len(all_sources)}")
    emit("PY_COMPILE=PASS")
    emit("SYNTAX_TESTED=YES")

    rc, _ = run_capture(
        "CP73_SOURCE_SELF_TEST",
        [sys.executable, str(SOURCE_FILE), "--self-test"],
    )
    if rc:
        raise RuntimeError("CP73 source self-test failed")
    emit("CP73_SOURCE_SELF_TEST_STATUS=PASS")

    mock_test_env = os.environ.copy()
    mock_test_env["CP73_RUNNER_LOCAL_PATH"] = str(pathlib.Path(__file__).resolve())
    rc, _ = run_capture(
        "CP73_MOCK_TESTS",
        [sys.executable, str(TEST_FILE)],
        env=mock_test_env,
    )
    if rc:
        raise RuntimeError("CP73 mock integration test harness failed")
    emit("UNIT_TESTED=YES")
    emit("MOCK_INTEGRATION_TESTED=YES")
    emit("REAL_CORE_INTEGRATION=ABOUT_TO_RUN")

    registry = ensure_registry_dataset()
    REGISTRY_STAGING_INFO = registry
    emit("REGISTRY_STAGING=VERIFIED")
    emit(f"REGISTRY_STAGED_FROM_COMMIT={registry['source_commit']}")
    emit(f"REGISTRY_STAGED_FROM_PATH={registry['source_path']}")
    emit(f"REGISTRY_STAGED_GIT_BLOB={registry['git_blob']}")
    emit("REAL_CORE_INTEGRATION=ABOUT_TO_RUN")

    rc, _ = run_capture(
        "CP73_REAL_CORE_PROBE",
        [
            sys.executable, str(SOURCE_FILE),
            "--report", str(REPORT),
            "--tag", TAG,
        ],
    )
    PROBE_EXIT_STATUS = rc
    emit(f"PROBE_EXIT_STATUS={PROBE_EXIT_STATUS}")
    if not REPORT.is_file() or REPORT.stat().st_size == 0:
        write_diagnostic_report(f"Probe did not produce its report; CP73_EXIT={rc}")
    report_bytes = REPORT.read_bytes()
    report_text = report_bytes.decode("utf-8", "replace")
    CP73_STATUS = "UNKNOWN"
    for line in report_text.splitlines():
        if line.startswith("CP73_STATUS="):
            CP73_STATUS = line.split("=", 1)[1]
            break
    emit(f"CP73_STATUS={CP73_STATUS}")
    emit(f"REPORT_LOCAL={REPORT}")
    emit(f"REPORT_BYTES={len(report_bytes)}")
    emit(f"REPORT_SHA256={sha256(report_bytes)}")
    emit(f"REPORT_GIT_BLOB={git_blob_sha(report_bytes)}")

    if PROBE_EXIT_STATUS != 0:
        emit("PROBE_RESULT=PARTIAL_OR_FAILED_REPORT_PRESERVED")
    else:
        emit("PROBE_RESULT=EXIT_0_REPORT_PRESERVED")

    LOG.write_text("\n".join(EVENTS) + "\n", encoding="utf-8")
    emit(f"TERMINAL_LOG_LOCAL={LOG}")
    emit(f"TERMINAL_LOG_BYTES={LOG.stat().st_size}")
    emit(f"TERMINAL_LOG_SHA256={sha256(LOG.read_bytes())}")

    try:
        before_archive = repo_invariants("PRE_ARCHIVE")
        archive_file(REPORT, "REPORT")
        archive_file(LOG, "TERMINAL_LOG")
        after_report_log = repo_invariants("POST_REPORT_AND_LOG")
        GITHUB_ARCHIVE_STATUS = "IN_PROGRESS"
    except Exception as exc:
        GITHUB_ARCHIVE_STATUS = "FAILED"
        emit(f"GITHUB_ARCHIVE_ERROR={type(exc).__name__}: {exc}")
        raise

    receipt_lines = [
        "SILVER PALACE CP73 FINALIZATION RECEIPT",
        f"CP73_TAG={TAG}",
        f"CP73_STATUS={CP73_STATUS}",
        f"PROBE_EXIT_STATUS={PROBE_EXIT_STATUS}",
        "SYNTAX_TESTED=YES",
        "UNIT_TESTED=YES",
        "MOCK_INTEGRATION_TESTED=YES",
        "REAL_CORE_INTEGRATION=ATTEMPTED",
        f"REGISTRY_STAGING_INFO={json.dumps(REGISTRY_STAGING_INFO, sort_keys=True)}",
        f"PRE_ARCHIVE={json.dumps(before_archive, sort_keys=True)}",
        f"POST_REPORT_AND_LOG={json.dumps(after_report_log, sort_keys=True)}",
    ]
    for item in UPLOADED:
        receipt_lines.append("ARCHIVED_FILE=" + json.dumps(item, sort_keys=True))
    receipt_lines.extend([
        "FIELDCLASS_REGISTRY_IDENTIFIED=NO",
        "CONSTRUCTFN_IDENTIFIED=NO",
        "ALLOCATION_SIZE_IDENTIFIED=NO",
        "GETFIELDSIZE_IDENTIFIED=NO",
        "FPropertyLayoutValidated=NO",
        "STAGE_2=OPEN",
        "STAGE_3_UFUNCTION=BLOCKED",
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
    emit(f"RUNNER_EXIT_STATUS={0 if PROBE_EXIT_STATUS == 0 else PROBE_EXIT_STATUS}")
    return PROBE_EXIT_STATUS


def best_effort_failure_archive(reason):
    global GITHUB_ARCHIVE_STATUS
    if GITHUB_ARCHIVE_STATUS in ("SUCCESS", "AUTH_REQUIRED"):
        return
    try:
        auth = subprocess.run(
            ["gh", "auth", "status"], stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        if auth.returncode:
            GITHUB_ARCHIVE_STATUS = "AUTH_REQUIRED"
            emit("FAILURE_ARCHIVE_AUTH=FAILED")
            return
        write_diagnostic_report(reason)
        LOG.write_text("\n".join(EVENTS) + "\n", encoding="utf-8")
        state = repo_invariants("FAILURE_ARCHIVE_PREFLIGHT")
        archive_file(REPORT, "FAILURE_REPORT")
        archive_file(LOG, "FAILURE_TERMINAL_LOG")
        state = repo_invariants("FAILURE_ARCHIVE_AFTER_REPORT_LOG")
        receipt_lines = [
            "SILVER PALACE CP73 FAILURE FINALIZATION RECEIPT",
            f"CP73_TAG={TAG}",
            f"PROBE_EXIT_STATUS={PROBE_EXIT_STATUS}",
            f"CP73_STATUS={CP73_STATUS}",
            f"REASON={reason}",
            "GITHUB_ARCHIVE_STATUS=SUCCESS_WITH_PRECHECK_OR_PROBE_FAILURE",
            f"FINAL_STATE={json.dumps(state, sort_keys=True)}",
        ]
        for item in UPLOADED:
            receipt_lines.append("ARCHIVED_FILE=" + json.dumps(item, sort_keys=True))
        RECEIPT.write_text("\n".join(receipt_lines) + "\n", encoding="utf-8")
        archive_file(RECEIPT, "FAILURE_FINALIZATION_RECEIPT")
        repo_invariants("FAILURE_RECEIPT_FINAL")
        GITHUB_ARCHIVE_STATUS = "SUCCESS_WITH_PROBE_OR_PRECHECK_FAILURE"
    except Exception as exc:
        GITHUB_ARCHIVE_STATUS = "FAILED"
        emit(f"FAILURE_ARCHIVE_ERROR={type(exc).__name__}: {exc}")


def main():
    try:
        return main_run()
    except Exception as exc:
        emit(f"RUNNER_ERROR={type(exc).__name__}: {exc}")
        emit("RUNNER_TRACEBACK:")
        for line in traceback.format_exc().rstrip().splitlines():
            emit(line)
        best_effort_failure_archive(f"{type(exc).__name__}: {exc}")
        emit(f"GITHUB_ARCHIVE_STATUS={GITHUB_ARCHIVE_STATUS}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
