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
SOURCE_COMMIT = "34a54cfe631cbe0341e292208bd5daf0f13c090a"
SOURCE_PATH = "archive/source/tools/core_sdk_explorer/propertycollector_struct_alignment_validation_cp56.py"
SOURCE_BLOB = "1db69bb369fe1db3cbda2771ed471472ed43e531"
CP49_REPORT_COMMIT = "4cd207af52b75a78305de059a0d85e38f4444245"
CP49_REPORT_PATH = "archive/reports/probes/SilverPalace_FField_Bool_Mask_Struct_Extent_CP49_20261221_150744_79229.txt"
CP49_REPORT_BYTES = 43842
CP49_REPORT_SHA256 = "f74e8fe9bf43996d15a5a8cb6ea4ab5cd59f4a0bd23ea53350a739bbb7ac875d"
CP49_REPORT_BLOB = "b00693a4be9a24108840cd35285c2d5d5df3313e"
CP37_DB = pathlib.Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"
CP37_DB_BYTES = 998_715_392
CP37_DB_SHA256 = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
EXPECTED_J_BLOB = "764560bad2fc698e137162ce0f6295f567d1f178"
TAG = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S") + f"_{os.getpid()}"
TMP = pathlib.Path(tempfile.gettempdir())
WORK = pathlib.Path(tempfile.mkdtemp(prefix=f"sp_cp56_{TAG}_"))
SCRIPT = WORK / "propertycollector_struct_alignment_validation_cp56.py"
CP49_REPORT = WORK / pathlib.Path(CP49_REPORT_PATH).name
REPORT = TMP / f"SilverPalace_PropertyCollector_Struct_Alignment_CP56_{TAG}.txt"
LOG = TMP / f"SilverPalace_PropertyCollector_Struct_Alignment_CP56_Terminal_{TAG}.txt"
RECEIPT = TMP / f"SilverPalace_PropertyCollector_Struct_Alignment_CP56_Finalization_{TAG}.txt"
EVENTS = []
ARCHIVED = []
PROBE_EXIT_STATUS = None
GITHUB_ARCHIVE_STATUS = "NOT_ATTEMPTED"


def emit(value=""):
    line = str(value)
    print(line, flush=True)
    EVENTS.append(line)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def blob_sha(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def gh(args, label, check=True):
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


def run_command(args, label, check=False):
    emit(f"{label}_COMMAND=" + " ".join(str(x) for x in args))
    process = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    output = process.stdout.decode("utf-8", "replace")
    emit(f"{label}_EXIT={process.returncode}")
    for line in output.rstrip("\n").splitlines():
        emit(line)
    if check and process.returncode:
        raise RuntimeError(f"{label} failed with exit {process.returncode}")
    return process.returncode, output


def repo_state(label):
    root_raw = gh([f"repos/{REPO}/contents?ref={BRANCH}"], f"{label}_ROOT")
    j_raw = gh([f"repos/{REPO}/contents/j.txt?ref={BRANCH}"], f"{label}_J_TXT")
    tree_raw = gh([f"repos/{REPO}/git/trees/{BRANCH}?recursive=1"], f"{label}_TREE")
    root = json.loads(root_raw)
    jtxt = json.loads(j_raw)
    tree = json.loads(tree_raw)
    names = sorted(item["name"] for item in root)
    truncated = tree.get("truncated")
    ok = names == ["archive", "j.txt"] and jtxt.get("sha") == EXPECTED_J_BLOB and truncated is False
    state = {
        "root_entries": names,
        "j_txt_blob": jtxt.get("sha"),
        "tree_entries": len(tree.get("tree", [])),
        "tree_truncated": truncated,
    }
    emit(f"{label}_ROOT_ENTRIES={names}")
    emit(f"{label}_J_TXT_BLOB={jtxt.get('sha')}")
    emit(f"{label}_TREE_ENTRIES={state['tree_entries']}")
    emit(f"{label}_TREE_TRUNCATED={str(truncated).lower()}")
    emit(f"{label}_REPOSITORY_INVARIANTS={'PASS' if ok else 'FAIL'}")
    if not ok:
        raise RuntimeError(f"{label} repository invariants failed")
    return state


def verify_existing_or_absent(remote):
    process = subprocess.run(
        ["gh", "api", f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    if process.returncode == 0:
        raise RuntimeError(f"Refusing to overwrite existing archive path: {remote}")
    error = process.stderr.decode("utf-8", "replace")
    if "Not Found" not in error and "404" not in error:
        raise RuntimeError(f"Could not verify archive path absence: {remote}: {error.strip()}")


def archive_file(path, label):
    data = path.read_bytes()
    remote = f"archive/reports/probes/{path.name}"
    verify_existing_or_absent(remote)
    local_blob = blob_sha(data)
    payload = {
        "message": f"Archive Silver Palace CP56 {path.name}",
        "content": base64.b64encode(data).decode("ascii"),
        "branch": BRANCH,
    }
    payload_path = WORK / f"{path.name}.upload.json"
    payload_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    response_raw = gh(
        ["--method", "PUT", f"repos/{REPO}/contents/{remote}", "--input", str(payload_path)],
        f"{label}_UPLOAD"
    )
    response = json.loads(response_raw)
    payload_path.unlink(missing_ok=True)
    remote_blob = response.get("content", {}).get("sha")
    if remote_blob != local_blob:
        raise RuntimeError(f"{label} Git blob mismatch: {remote_blob} != {local_blob}")
    readback = gh(
        ["-H", "Accept: application/vnd.github.raw", f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],
        f"{label}_READBACK"
    )
    if readback != data:
        raise RuntimeError(f"{label} byte-for-byte readback mismatch")
    item = {
        "label": label,
        "path": remote,
        "commit": response.get("commit", {}).get("sha"),
        "blob": remote_blob,
        "bytes": len(data),
        "sha256": sha256(data),
        "readback": "VERIFIED",
    }
    ARCHIVED.append(item)
    emit(f"{label}_ARCHIVED_PATH={remote}")
    emit(f"{label}_COMMIT={item['commit']}")
    emit(f"{label}_GIT_BLOB={remote_blob}")
    emit(f"{label}_BYTES={len(data)}")
    emit(f"{label}_SHA256={item['sha256']}")
    emit(f"{label}_READBACK=VERIFIED")
    return item


def download(url, output_path, label):
    emit(f"{label}_URL={url}")
    with urllib.request.urlopen(url, timeout=60) as response:
        data = response.read()
    output_path.write_bytes(data)
    emit(f"{label}_BYTES={len(data)}")
    emit(f"{label}_GIT_BLOB={blob_sha(data)}")
    emit(f"{label}_SHA256={sha256(data)}")
    return data


def main():
    global PROBE_EXIT_STATUS, GITHUB_ARCHIVE_STATUS
    emit(f"CP56_TAG={TAG}")
    emit("ROADMAP_ITEM=2_FField_FProperty")
    emit("SCOPE=OFFLINE_CP37_SQLITE_QUERY_ONLY_AND_PINNED_CP49_REPORT")
    emit(f"CP37_DB={CP37_DB}")
    emit("CORE_READS=0")
    emit("LIVE_PROCESS_ACCESS=NO")
    emit("IDA_ACCESS=NO")
    emit("GAME_MEMORY_WRITES=NO")
    run_command(["gh", "auth", "status"], "GITHUB_AUTH", check=True)
    repo_meta = json.loads(gh([f"repos/{REPO}"], "REPOSITORY_METADATA"))
    if repo_meta.get("default_branch") != BRANCH:
        raise RuntimeError(f"Unexpected default branch: {repo_meta.get('default_branch')}")
    repo_state("PREFLIGHT")

    source_url = f"https://raw.githubusercontent.com/{REPO}/{SOURCE_COMMIT}/{SOURCE_PATH}"
    source = download(source_url, SCRIPT, "CP56_SOURCE_DOWNLOAD")
    if blob_sha(source) != SOURCE_BLOB:
        raise RuntimeError("CP56 source immutable Git blob mismatch")
    emit(f"CP56_SOURCE_COMMIT={SOURCE_COMMIT}")
    emit("CP56_SOURCE_DOWNLOAD=VERIFIED")

    report_url = (
        f"https://raw.githubusercontent.com/{REPO}/{CP49_REPORT_COMMIT}/{CP49_REPORT_PATH}"
    )
    report_data = download(report_url, CP49_REPORT, "CP49_REPORT_DOWNLOAD")
    if len(report_data) != CP49_REPORT_BYTES or sha256(report_data) != CP49_REPORT_SHA256:
        raise RuntimeError("Pinned CP49 report size or SHA-256 mismatch")
    if blob_sha(report_data) != CP49_REPORT_BLOB:
        raise RuntimeError("Pinned CP49 report Git blob mismatch")
    emit(f"CP49_REPORT_COMMIT={CP49_REPORT_COMMIT}")
    emit("CP49_REPORT_DOWNLOAD=VERIFIED")

    if not CP37_DB.is_file():
        raise RuntimeError(f"Required local CP37 SQLite missing: {CP37_DB}")
    if CP37_DB.stat().st_size != CP37_DB_BYTES:
        raise RuntimeError(f"CP37 SQLite byte size mismatch: {CP37_DB.stat().st_size}")
    db_hash = hashlib.sha256()
    with CP37_DB.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            db_hash.update(chunk)
    if db_hash.hexdigest() != CP37_DB_SHA256:
        raise RuntimeError(f"CP37 SQLite SHA-256 mismatch: {db_hash.hexdigest()}")
    emit(f"CP37_DB_BYTES={CP37_DB_BYTES}")
    emit(f"CP37_DB_SHA256={CP37_DB_SHA256}")
    emit("CP37_DB_INPUT=VERIFIED")

    run_command([sys.executable, "-m", "py_compile", str(SCRIPT)], "PY_COMPILE", check=True)
    emit("PY_COMPILE=PASS")
    test_rc, _ = run_command([sys.executable, str(SCRIPT), "self-test"], "CP56_SELF_TEST")
    if test_rc:
        raise RuntimeError("CP56 self-tests failed")

    audit_rc, _ = run_command(
        [
            sys.executable, str(SCRIPT), "audit",
            "--cp49-report", str(CP49_REPORT),
            "--cp37-db", str(CP37_DB),
            "--report", str(REPORT),
            "--tag", TAG,
        ],
        "CP56_AUDIT",
    )
    PROBE_EXIT_STATUS = audit_rc
    emit(f"PROBE_EXIT_STATUS={PROBE_EXIT_STATUS}")
    if not REPORT.is_file() or REPORT.stat().st_size == 0:
        raise RuntimeError("CP56 did not produce a report")
    report_data = REPORT.read_bytes()
    emit(f"REPORT_LOCAL={REPORT}")
    emit(f"REPORT_BYTES={len(report_data)}")
    emit(f"REPORT_SHA256={sha256(report_data)}")
    emit(f"REPORT_GIT_BLOB={blob_sha(report_data)}")
    emit("REPORT_EXISTS=YES")

    archive_file(REPORT, "REPORT")
    repo_state("POST_REPORT")
    GITHUB_ARCHIVE_STATUS = "PENDING"


def finalize():
    global GITHUB_ARCHIVE_STATUS
    if not LOG.exists():
        LOG.write_text("\n".join(EVENTS) + "\n", encoding="utf-8")
    try:
        archive_file(LOG, "TERMINAL_LOG")
        GITHUB_ARCHIVE_STATUS = "PARTIAL_SUCCESS"
    except Exception as exc:
        emit(f"TERMINAL_LOG_ARCHIVE_ERROR={type(exc).__name__}: {exc}")
        GITHUB_ARCHIVE_STATUS = "FAILED"

    receipt_lines = [
        "SILVER PALACE CP56 FINALIZATION RECEIPT",
        f"CP56_TAG={TAG}",
        f"PROBE_EXIT_STATUS={PROBE_EXIT_STATUS}",
        f"GITHUB_ARCHIVE_STATUS_BEFORE_RECEIPT={GITHUB_ARCHIVE_STATUS}",
        f"REPORT_PATH={REPORT.name}",
        "CP37_DB=LOCAL_READ_ONLY_INPUT_NOT_ARCHIVED",
        f"CP37_DB_BYTES={CP37_DB_BYTES}",
        f"CP37_DB_SHA256={CP37_DB_SHA256}",
        "CORE_READS=0",
        "LIVE_PROCESS_ACCESS=NO",
        "IDA_ACCESS=NO",
        "GAME_MEMORY_WRITES=NO",
        "FPropertyLayoutValidated=NO",
    ]
    for item in ARCHIVED:
        receipt_lines.append("ARCHIVED_FILE=" + json.dumps(item, sort_keys=True))
    RECEIPT.write_text("\n".join(receipt_lines) + "\n", encoding="utf-8")
    try:
        archive_file(RECEIPT, "FINALIZATION_RECEIPT")
        final = repo_state("FINAL")
        if final["root_entries"] == ["archive", "j.txt"] and final["j_txt_blob"] == EXPECTED_J_BLOB and final["tree_truncated"] is False:
            required_labels = {"REPORT", "TERMINAL_LOG", "FINALIZATION_RECEIPT"}
            archived_labels = {x["label"] for x in ARCHIVED}
            GITHUB_ARCHIVE_STATUS = "SUCCESS" if required_labels.issubset(archived_labels) and all(x["readback"] == "VERIFIED" for x in ARCHIVED) else "FAILED"
        else:
            GITHUB_ARCHIVE_STATUS = "FAILED"
    except Exception as exc:
        emit(f"FINALIZATION_ARCHIVE_ERROR={type(exc).__name__}: {exc}")
        GITHUB_ARCHIVE_STATUS = "FAILED"
    emit(f"FINALIZATION_RECEIPT_LOCAL={RECEIPT}")
    emit(f"GITHUB_ARCHIVE_STATUS={GITHUB_ARCHIVE_STATUS}")
    emit(f"RUNNER_EXIT_STATUS={0 if PROBE_EXIT_STATUS == 0 and GITHUB_ARCHIVE_STATUS == 'SUCCESS' else 1}")


def run():
    global PROBE_EXIT_STATUS, GITHUB_ARCHIVE_STATUS
    status = 0
    try:
        main()
        if PROBE_EXIT_STATUS != 0:
            status = 1
    except Exception as exc:
        status = 1
        emit(f"CP56_RUNNER_ERROR={type(exc).__name__}: {exc}")
        for line in traceback.format_exc().rstrip().splitlines():
            emit(line)
        if PROBE_EXIT_STATUS is None:
            PROBE_EXIT_STATUS = 1
    finally:
        LOG.write_text("\n".join(EVENTS) + "\n", encoding="utf-8")
        finalize()
        if PROBE_EXIT_STATUS != 0 or GITHUB_ARCHIVE_STATUS != "SUCCESS":
            status = 1
    return status


if __name__ == "__main__":
    raise SystemExit(run())
