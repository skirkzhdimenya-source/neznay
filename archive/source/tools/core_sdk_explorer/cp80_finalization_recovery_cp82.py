#!/usr/bin/env python3
from __future__ import annotations

import base64
import datetime as dt
import gzip
import hashlib
import json
import pathlib
import sqlite3
import subprocess
import time

REPO = "skirkzhdimenya-source/neznay"
BRANCH = "main"
TAG = "20261223_124229_60625"
EXPECTED_J_BLOB = "2ede57ccf837a6f5d1c573ad6671acf51645057a"
ROOT_DUPLICATE = "SilverPalace_FFieldClass_Registration_Callback_Flow_CP77_20261223_090620_63079.txt"
ROOT_DUPLICATE_BLOB = "c628dec75007983065035ddc8c4024a05e53d310"
MODEL_DB = pathlib.Path.home() / "SilverPalace_SDK_FField_Layout_Model_CP80_20261223_124229_60625.sqlite"
MODEL_DB_SHA256 = "292fdf60b64be0f7998992ac9139986e00a29309974af5e9cdaad327d93cd97e"
MODEL_REMOTE = "archive/data/SilverPalace_SDK_FField_Layout_Model_CP80_20261223_124229_60625.jsonl.gz"
MODEL_GZ_SHA256 = "dc5e3c090f36a747aaefd5e7f0faa8ff1bad84fe5b92d878eddc786bb538191f"
MODEL_GZ_BLOB = "f509391e9d2b8bb2bbbded4c4013a3e420ca23dd"
MODEL_GZ_BYTES = 20242680
MODEL_GZ_LOCAL = pathlib.Path("/tmp") / f"SilverPalace_SDK_FField_Layout_Model_CP80_{TAG}_RECOVERY_READBACK.jsonl.gz"
REPORT = pathlib.Path("/tmp") / f"SilverPalace_FField_Layout_Integration_CP80_{TAG}.txt"
FAILURE_REPORT = pathlib.Path("/tmp") / f"SilverPalace_FField_Layout_Integration_CP80_FAILURE_{TAG}.txt"
TERMINAL = pathlib.Path("/tmp") / f"SilverPalace_FField_Layout_Integration_CP80_Terminal_{TAG}.txt"
RECEIPT = pathlib.Path("/tmp") / f"SilverPalace_FField_Layout_Integration_CP80_Finalization_{TAG}.txt"
RAW_MODEL_URL = "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/" + MODEL_REMOTE
EVENTS = []
ARCHIVE_RECORDS = []

def emit(value):
    line = str(value)
    print(line, flush=True)
    EVENTS.append(line)

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()

def sha256_file(path):
    digest = hashlib.sha256()
    with pathlib.Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()

def gh(args, label, timeout=180, check=True):
    try:
        proc = subprocess.run(
            ["gh", "api", *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout
        )
    except subprocess.TimeoutExpired as exc:
        error = f"GitHub CLI timed out after {timeout}s"
        emit(f"{label}_ERROR={error}")
        if check:
            raise RuntimeError(f"{label}: {error}") from exc
        return None, 124, error
    if proc.returncode:
        error = proc.stderr.decode("utf-8", "replace").strip()
        emit(f"{label}_EXIT={proc.returncode}")
        if error:
            emit(f"{label}_ERROR={error}")
        if check:
            raise RuntimeError(f"{label} failed: {error}")
        return None, proc.returncode, error
    return proc.stdout, 0, ""

def repo_state(label):
    root_raw, rc, error = gh([f"repos/{REPO}/contents?ref={BRANCH}"], label + "_ROOT", check=False)
    require(rc == 0, f"{label}: cannot read repository root: {error}")
    j_raw, rc, error = gh([f"repos/{REPO}/contents/j.txt?ref={BRANCH}"], label + "_J_TXT", check=False)
    require(rc == 0, f"{label}: cannot read j.txt: {error}")
    tree_raw, rc, error = gh([f"repos/{REPO}/git/trees/{BRANCH}?recursive=1"], label + "_TREE", check=False)
    require(rc == 0, f"{label}: cannot read recursive tree: {error}")
    root = json.loads(root_raw)
    jtxt = json.loads(j_raw)
    tree = json.loads(tree_raw)
    names = sorted(item["name"] for item in root)
    expected = sorted([ROOT_DUPLICATE, "archive", "j.txt"])
    require(names == expected, f"{label}: repository root entries changed: {names!r}")
    require(jtxt.get("sha") == EXPECTED_J_BLOB, f"{label}: j.txt blob changed: {jtxt.get('sha')}")
    require(tree.get("truncated") is False, f"{label}: recursive tree is truncated")
    root_copy = next(item for item in root if item["name"] == ROOT_DUPLICATE)
    require(root_copy.get("sha") == ROOT_DUPLICATE_BLOB, f"{label}: root CP77 duplicate changed")
    archived, rc, error = gh(
        [f"repos/{REPO}/contents/archive/reports/probes/{ROOT_DUPLICATE}?ref={BRANCH}"],
        label + "_CP77_ARCHIVE_COPY", check=False
    )
    require(rc == 0, f"{label}: archived CP77 copy missing: {error}")
    require(json.loads(archived).get("sha") == ROOT_DUPLICATE_BLOB,
            f"{label}: root/archive CP77 copies differ")
    state = {"root_entries": names, "j_txt_blob": jtxt["sha"], "tree_entries": len(tree.get("tree", []))}
    emit(f"{label}_ROOT_ENTRIES={names}")
    emit(f"{label}_J_TXT_BLOB={state['j_txt_blob']}")
    emit(f"{label}_TREE_ENTRIES={state['tree_entries']}")
    emit("REPOSITORY_TREE_TRUNCATED=false")
    emit(f"{label}_INVARIANTS=PASS")
    return state

def verify_model_database():
    require(MODEL_DB.is_file(), f"Model SQLite database missing: {MODEL_DB}")
    digest = sha256_file(MODEL_DB)
    require(digest == MODEL_DB_SHA256, f"Model SQLite SHA-256 mismatch: {digest}")
    uri = "file:" + str(MODEL_DB.resolve()).replace("?", "%3F") + "?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1, "Model database is not query-only")
    integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
    require(integrity == "ok", f"Model SQLite integrity_check failed: {integrity}")
    expected_tables = {
        "layout_manifest", "property_class_layout", "ffield_layout",
        "property_reference", "nested_relation", "member_semantics", "residual_extent_audit"
    }
    tables = {r["name"] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    require(tables == expected_tables, f"Model table set mismatch: {sorted(tables)!r}")
    counts = {
        table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in sorted(expected_tables - {"layout_manifest"})
    }
    require(counts == {
        "property_class_layout": 31,
        "ffield_layout": 143058,
        "property_reference": 234149,
        "nested_relation": 10784,
        "member_semantics": 22,
        "residual_extent_audit": 18
    }, f"Model table counts mismatch: {counts!r}")
    manifest = dict(db.execute("SELECT * FROM layout_manifest WHERE singleton=1").fetchone())
    require(manifest["schema_version"] == "silver-palace-core-sdk-ffield-layout/1",
            f"Model schema version mismatch: {manifest['schema_version']!r}")
    require(manifest["canonical_field_count"] == 132274 and manifest["nested_field_count"] == 10784,
            "Model manifest FField counts mismatch")
    require(manifest["property_reference_count"] == 234149 and manifest["nested_relation_count"] == 10784,
            "Model manifest relationship counts mismatch")
    require(manifest["allocation_class_count"] == 31 and manifest["fproperty_layout_validated"] == 1,
            "Model manifest does not declare the validated 31-class layout")
    require(manifest["semantic_completeness"] == "PARTIAL_MEMBER_NAMING; RAW_UNKNOWN_FIELDS_PRESERVED",
            "Model semantic completeness label changed")
    db.close()
    emit(f"MODEL_DATABASE={MODEL_DB}")
    emit(f"MODEL_DATABASE_BYTES={MODEL_DB.stat().st_size}")
    emit(f"MODEL_DATABASE_SHA256={digest}")
    emit("MODEL_DATABASE_INTEGRITY=ok")
    emit(f"MODEL_DATABASE_TABLE_COUNTS={counts!r}")
    emit("MODEL_DATABASE_VALIDATION=PASS")
    return manifest, counts

def download_and_verify_remote_model(report_text):
    if MODEL_GZ_LOCAL.exists():
        MODEL_GZ_LOCAL.unlink()
    proc = subprocess.run(
        [
            "curl", "-fsSL", "--retry", "4", "--retry-all-errors",
            "--connect-timeout", "20", "--max-time", "300",
            RAW_MODEL_URL, "-o", str(MODEL_GZ_LOCAL)
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=330
    )
    require(proc.returncode == 0, f"Remote model download failed: {proc.stderr.decode('utf-8','replace').strip()}")
    size = MODEL_GZ_LOCAL.stat().st_size
    digest = sha256_file(MODEL_GZ_LOCAL)
    blob = git_blob(MODEL_GZ_LOCAL.read_bytes())
    require(size == MODEL_GZ_BYTES, f"Remote model byte-size mismatch: {size}")
    require(digest == MODEL_GZ_SHA256, f"Remote model SHA-256 mismatch: {digest}")
    require(blob == MODEL_GZ_BLOB, f"Remote model Git blob mismatch: {blob}")
    report_values = {}
    for line in report_text.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            report_values[key] = value
    require(report_values.get("CP80_STATUS") == "COMPLETE", "Saved CP80 report does not say COMPLETE")
    require(report_values.get("FPropertyLayoutValidated") == "YES", "Saved CP80 report does not validate FProperty layout")
    require(report_values.get("MODEL_DATABASE_SHA256") == MODEL_DB_SHA256, "Report/model SQLite SHA mismatch")
    require(report_values.get("MODEL_JSONL_GZIP_SHA256") == MODEL_GZ_SHA256, "Report/model gzip SHA mismatch")
    require(report_values.get("MODEL_JSONL_GZIP_BYTES") == str(MODEL_GZ_BYTES), "Report/model gzip byte size mismatch")
    require(report_values.get("MODEL_JSONL_GIT_BLOB") == MODEL_GZ_BLOB, "Report/model gzip Git blob mismatch")
    kinds = {
        "sdk_ffield_layout_manifest": 0,
        "sdk_property_class_layout": 0,
        "sdk_ffield_layout": 0,
        "sdk_property_ref": 0,
        "sdk_nested_ffield_relation": 0,
        "sdk_member_semantics": 0,
        "sdk_residual_extent_audit": 0
    }
    records = 0
    with gzip.open(MODEL_GZ_LOCAL, "rt", encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            require(line.endswith("\n"), f"JSONL record {number} is truncated")
            obj = json.loads(line)
            require(isinstance(obj, dict), f"JSONL record {number} is not an object")
            kind = obj.get("record_type")
            require(kind in kinds, f"Unexpected JSONL record type at line {number}: {kind!r}")
            kinds[kind] += 1
            records += 1
    require(kinds == {
        "sdk_ffield_layout_manifest": 1,
        "sdk_property_class_layout": 31,
        "sdk_ffield_layout": 143058,
        "sdk_property_ref": 234149,
        "sdk_nested_ffield_relation": 10784,
        "sdk_member_semantics": 22,
        "sdk_residual_extent_audit": 18
    }, f"JSONL record populations mismatch: {kinds!r}")
    require(records == 388063, f"JSONL total record count mismatch: {records}")
    emit(f"MODEL_REMOTE_PATH={MODEL_REMOTE}")
    emit(f"MODEL_REMOTE_BYTES={size}")
    emit(f"MODEL_REMOTE_SHA256={digest}")
    emit(f"MODEL_REMOTE_GIT_BLOB={blob}")
    emit(f"MODEL_JSONL_RECORDS={records}")
    emit(f"MODEL_JSONL_RECORD_TYPES={kinds!r}")
    emit("MODEL_REMOTE_READBACK=BYTE_FOR_BYTE_HASH_VERIFIED")
    emit("MODEL_JSONL_GZIP_VALIDATION=PASS")
    return {"path": MODEL_REMOTE, "bytes": size, "sha256": digest, "git_blob": blob}

def archive_file(path, remote, label):
    data = pathlib.Path(path).read_bytes()
    blob = git_blob(data)
    existence, rc, error = gh(
        [f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],
        label + "_EXISTENCE", check=False
    )
    if rc == 0:
        require(json.loads(existence).get("sha") == blob, f"{label}: existing remote blob differs")
        raw, rc, error = gh(
            ["-H", "Accept: application/vnd.github.raw", f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],
            label + "_READBACK", check=False
        )
        require(rc == 0 and raw == data, f"{label}: remote byte-for-byte readback failed: {error}")
        commit = "ALREADY_PRESENT_IDENTICAL"
    else:
        require("404" in error, f"{label}: existence lookup failed unexpectedly: {error}")
        payload = {
            "message": f"Finalize CP80 {pathlib.Path(path).name}",
            "content": base64.b64encode(data).decode("ascii"),
            "branch": BRANCH
        }
        payload_path = pathlib.Path("/tmp") / f"cp82_{label.lower()}_payload.json"
        payload_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        uploaded, _, _ = gh(
            ["--method", "PUT", f"repos/{REPO}/contents/{remote}", "--input", str(payload_path)],
            label + "_UPLOAD", timeout=240
        )
        response = json.loads(uploaded)
        require(response.get("content", {}).get("sha") == blob, f"{label}: upload Git blob mismatch")
        raw, rc, error = gh(
            ["-H", "Accept: application/vnd.github.raw", f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],
            label + "_READBACK", timeout=180, check=False
        )
        require(rc == 0 and raw == data, f"{label}: uploaded bytes failed readback: {error}")
        commit = response.get("commit", {}).get("sha", "UNKNOWN")
    record = {
        "path": remote, "blob": blob, "bytes": len(data),
        "sha256": sha256_bytes(data), "commit": commit
    }
    ARCHIVE_RECORDS.append(record)
    emit(f"{label}_ARCHIVE_PATH={remote}")
    emit(f"{label}_ARCHIVE_BLOB={blob}")
    emit(f"{label}_ARCHIVE_BYTES={len(data)}")
    emit(f"{label}_ARCHIVE_STATUS=VERIFIED")
    return record

def main():
    before = repo_state("REPOSITORY_BEFORE")
    require(REPORT.is_file(), f"Original CP80 report missing: {REPORT}")
    require(FAILURE_REPORT.is_file(), f"Original CP80 failure transcript missing: {FAILURE_REPORT}")
    report_text = REPORT.read_text(encoding="utf-8")
    failure_text = FAILURE_REPORT.read_text(encoding="utf-8")
    require("CP80_STATUS=FAILED" in failure_text and "TimeoutExpired" in failure_text,
            "Original failure transcript no longer records the archive timeout")
    require(git_blob(FAILURE_REPORT.read_bytes()) == "180c1ef5929eb72e821bcbec6239d95eba58d6ab",
            "Local failure transcript differs from its verified GitHub archive")
    manifest, counts = verify_model_database()
    model_record = download_and_verify_remote_model(report_text)
    ARCHIVE_RECORDS.append({
        "path": model_record["path"], "blob": model_record["git_blob"],
        "bytes": model_record["bytes"], "sha256": model_record["sha256"],
        "commit": "REMOTE_UPLOAD_COMPLETED_DESPITE_CLIENT_TIMEOUT"
    })
    report_remote = f"archive/reports/probes/{REPORT.name}"
    archive_file(REPORT, report_remote, "REPORT")
    emit("ORIGINAL_CP80_TIMEOUT_PRESERVED=YES")
    emit("RECOVERY_MODE=FINALIZE_EXISTING_MODEL; NO_CP37_CP38_REINTEGRATION")
    terminal_lines = [
        "SILVER PALACE CP80 FINALIZATION RECOVERY — CP82",
        f"CP80_TAG={TAG}",
        "ORIGINAL_CP80_RUN=INTEGRATION_COMPLETE; FINAL_UPLOAD_CLIENT_TIMEOUT",
        "ORIGINAL_TIMEOUT_TRANSCRIPT_BEGIN",
        failure_text.rstrip("\n"),
        "ORIGINAL_TIMEOUT_TRANSCRIPT_END",
        "",
        *EVENTS,
        "FPropertyLayoutValidated=YES",
        "FPropertySemanticCompleteness=PARTIAL_WITH_EXPLICIT_UNKNOWN_FIELDS",
        "STAGE_2_STATUS=STRUCTURAL_LAYOUT_VALIDATED; SEMANTIC_CANDIDATES_PRESERVED",
        "STAGE_3_UFUNCTION=UNBLOCKED_BY_FPROPERTY_LAYOUT_GATE",
        "GETFIELDSIZE_IDENTIFIED=NO",
        "RECOVERY_STATUS=COMPLETE"
    ]
    TERMINAL.write_text("\n".join(terminal_lines) + "\n", encoding="utf-8")
    terminal_remote = f"archive/reports/probes/{TERMINAL.name}"
    archive_file(TERMINAL, terminal_remote, "TERMINAL")
    after = repo_state("REPOSITORY_AFTER_REPORT_AND_TERMINAL")
    require(after["root_entries"] == before["root_entries"], "Repository root entries changed during recovery")
    require(after["j_txt_blob"] == before["j_txt_blob"], "j.txt changed during recovery")
    receipt_lines = [
        "SILVER PALACE CP80 FINALIZATION RECEIPT — RECOVERED ARCHIVE TIMEOUT",
        f"CP80_TAG={TAG}",
        "CP80_STATUS=COMPLETE",
        "INTEGRATION_STATUS=COMPLETE",
        "FPropertyLayoutValidated=YES",
        "FPropertySemanticCompleteness=PARTIAL_WITH_EXPLICIT_UNKNOWN_FIELDS",
        f"MODEL_DATABASE={MODEL_DB}",
        f"MODEL_DATABASE_SHA256={MODEL_DB_SHA256}",
        f"MODEL_DATABASE_INTEGRITY={ 'ok' }",
        f"MODEL_JSONL_ARCHIVE={MODEL_REMOTE}",
        f"MODEL_JSONL_BYTES={MODEL_GZ_BYTES}",
        f"MODEL_JSONL_SHA256={MODEL_GZ_SHA256}",
        f"MODEL_JSONL_GIT_BLOB={MODEL_GZ_BLOB}",
        "MODEL_JSONL_REMOTE_READBACK=BYTE_FOR_BYTE_HASH_VERIFIED",
        "MODEL_JSONL_RECORDS=388063",
        f"REPORT_ARCHIVE={report_remote}",
        f"TERMINAL_ARCHIVE={terminal_remote}",
        "ORIGINAL_FAILURE_REPORT=archive/reports/probes/SilverPalace_FField_Layout_Integration_CP80_FAILURE_20261223_124229_60625.txt",
        "ORIGINAL_TIMEOUT_PRESERVED=YES; REMOTE_MODEL_UPLOAD_COMPLETED_AND_HASH_VERIFIED",
        *[f"ARCHIVE_RECORD={json.dumps(item, sort_keys=True)}" for item in ARCHIVE_RECORDS],
        f"REPOSITORY_ROOT_ENTRIES={after['root_entries']}",
        f"J_TXT_BLOB_UNCHANGED={after['j_txt_blob']}",
        "RECURSIVE_TREE_TRUNCATED=false",
        "STAGE_2_STATUS=STRUCTURAL_LAYOUT_VALIDATED; SEMANTIC_CANDIDATES_PRESERVED",
        "STAGE_3_UFUNCTION=UNBLOCKED_BY_FPROPERTY_LAYOUT_GATE",
        "GETFIELDSIZE_IDENTIFIED=NO",
        "PROBE_EXIT_STATUS=0"
    ]
    RECEIPT.write_text("\n".join(receipt_lines) + "\n", encoding="utf-8")
    receipt_remote = f"archive/reports/probes/{RECEIPT.name}"
    archive_file(RECEIPT, receipt_remote, "RECEIPT")
    final = repo_state("REPOSITORY_FINAL")
    require(final["root_entries"] == before["root_entries"], "Final repository root entries differ")
    require(final["j_txt_blob"] == before["j_txt_blob"], "Final j.txt blob differs")
    emit("CP80_STATUS=COMPLETE")
    emit("INTEGRATION_STATUS=COMPLETE")
    emit("FPropertyLayoutValidated=YES")
    emit("FPropertySemanticCompleteness=PARTIAL_WITH_EXPLICIT_UNKNOWN_FIELDS")
    emit("STAGE_2_STATUS=STRUCTURAL_LAYOUT_VALIDATED; SEMANTIC_CANDIDATES_PRESERVED")
    emit("STAGE_3_UFUNCTION=UNBLOCKED_BY_FPROPERTY_LAYOUT_GATE")
    emit("GETFIELDSIZE_IDENTIFIED=NO")
    emit("GITHUB_ARCHIVE_STATUS=SUCCESS")
    emit("RECOVERY_STATUS=COMPLETE")
    emit(f"REPORT_PATH={REPORT}")
    emit(f"TERMINAL_PATH={TERMINAL}")
    emit(f"RECEIPT_PATH={RECEIPT}")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        emit(f"RECOVERY_STATUS=FAILED")
        emit(f"ERROR={type(exc).__name__}: {exc}")
        raise
