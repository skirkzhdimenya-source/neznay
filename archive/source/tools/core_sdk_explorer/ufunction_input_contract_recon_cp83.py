#!/usr/bin/env python3
from __future__ import annotations

import argparse
import base64
import collections
import contextlib
import io
import datetime as dt
import gzip
import hashlib
import json
import pathlib
import sqlite3
import subprocess
import time
from typing import Any

REPO = "skirkzhdimenya-source/neznay"
BRANCH = "main"
EXPECTED_J_BLOB = "2ede57ccf837a6f5d1c573ad6671acf51645057a"
ROOT_DUPLICATE = "SilverPalace_FFieldClass_Registration_Callback_Flow_CP77_20261223_090620_63079.txt"
ROOT_DUPLICATE_BLOB = "c628dec75007983065035ddc8c4024a05e53d310"

MODEL_DB = pathlib.Path.home() / "SilverPalace_SDK_FField_Layout_Model_CP80_20261223_124229_60625.sqlite"
MODEL_DB_BYTES = 257_830_912
MODEL_DB_SHA256 = "292fdf60b64be0f7998992ac9139986e00a29309974af5e9cdaad327d93cd97e"
MODEL_SCHEMA = "silver-palace-core-sdk-ffield-layout/1"
CP80_PRODUCER_PATH = "archive/source/tools/core_sdk_explorer/fproperty_layout_integration_cp80.py"
CP80_PRODUCER_COMMIT = "aca094d58f893e9eef9649e9edc57340ab733fdf"
CP80_PRODUCER_BLOB = "c327a3320b54a2dbd5cde24c541573eda5a2cc47"

CP39_COMMIT = "c141113867f0dd86e68043ec19f035d538dd835e"
CP39_PATH = "archive/data/SilverPalace_SDK_UFunction_Header_Survey_CP39_20261221_103305.jsonl.gz"
CP39_BYTES = 3_129_643
CP39_SHA256 = "bb2348f0571d318fcea8a740965bd8e207fe670b4b29a5dae1a9e1deee061987"
CP39_GIT_BLOB = "f0c7e3624f91a6c9765b9d6f9ce0908acbe33ce5"
CP39_PRODUCER_PATH = "archive/source/tools/core_sdk_explorer/reflection_catalog_ufunction_header_parameter_survey_cp39.py"
CP39_PRODUCER_COMMIT = "ed2461b07306cdefb7b067458ac12e9cd0027b37"
CP39_PRODUCER_BLOB = "d602f2c9d4dc0067b30ff53117270535b4f7c079"
CP39_LOCAL = pathlib.Path("/tmp") / pathlib.Path(CP39_PATH).name
CP39_URL = f"https://raw.githubusercontent.com/{REPO}/{CP39_COMMIT}/{CP39_PATH}"

EXPECTED_FUNCTIONS = 23_141
EXPECTED_CANONICAL_FUNCTIONS = 23_088
EXPECTED_ALIASES = 53
EXPECTED_CHILD_FIELDS = 53_057

TAG = dt.datetime.now().astimezone().strftime("%Y%m%d_%H%M%S_%f")
REPORT = pathlib.Path("/tmp") / f"SilverPalace_UFunction_Input_Contract_Recon_CP83_{TAG}.txt"
TERMINAL = pathlib.Path("/tmp") / f"SilverPalace_UFunction_Input_Contract_Recon_CP83_Terminal_{TAG}.txt"
RECEIPT = pathlib.Path("/tmp") / f"SilverPalace_UFunction_Input_Contract_Recon_CP83_Finalization_{TAG}.txt"
FAILURE_REPORT = pathlib.Path("/tmp") / f"SilverPalace_UFunction_Input_Contract_Recon_CP83_FAILURE_{TAG}.txt"
FAILURE_TERMINAL = pathlib.Path("/tmp") / f"SilverPalace_UFunction_Input_Contract_Recon_CP83_FAILURE_Terminal_{TAG}.txt"

EVENTS: list[str] = []
ARCHIVE_RECORDS: list[dict] = []

# Exact declarations copied from CP80's CREATE TABLE producer.
CP80_COLUMNS = {
    "layout_manifest": {
        "singleton": "INTEGER", "schema_version": "TEXT", "cp37_path": "TEXT",
        "cp37_bytes": "INTEGER", "cp37_sha256": "TEXT", "cp38_path": "TEXT",
        "cp38_bytes": "INTEGER", "cp38_sha256": "TEXT", "canonical_field_count": "INTEGER",
        "nested_field_count": "INTEGER", "property_reference_count": "INTEGER",
        "nested_relation_count": "INTEGER", "allocation_class_count": "INTEGER",
        "fproperty_layout_validated": "INTEGER", "semantic_completeness": "TEXT",
    },
    "property_class_layout": {
        "field_class": "TEXT", "allocation_size": "INTEGER", "allocation_size_hex": "TEXT",
        "canonical_count": "INTEGER", "nested_count": "INTEGER", "total_count": "INTEGER",
        "evidence": "TEXT",
    },
    "ffield_layout": {
        "address": "TEXT", "population": "TEXT", "field_name": "TEXT", "field_class": "TEXT",
        "owner_ref": "TEXT", "next_field_ref": "TEXT", "owner_tag": "INTEGER", "name_match": "INTEGER",
        "vtable": "TEXT", "field_class_descriptor": "TEXT", "field_flags_0x28_raw": "TEXT",
        "element_size_0x30": "INTEGER", "unknown_0x34_raw": "INTEGER", "property_flags_0x38_raw": "TEXT",
        "unknown_0x40_raw": "INTEGER", "offset_0x44_raw_candidate": "INTEGER", "allocation_size": "INTEGER",
        "allocation_size_hex": "TEXT", "raw_field_header_hex": "TEXT", "unknown_header_tail_0x2C_raw_hex": "TEXT",
        "raw_payload_within_allocation_hex": "TEXT", "raw_payload_capture_bytes": "INTEGER",
        "allocation_payload_bytes": "INTEGER", "raw_payload_capture_status": "TEXT",
        "source_table": "TEXT", "source_metadata_json_sha256": "TEXT",
    },
    "property_reference": {
        "id": "INTEGER", "source_field_ref": "TEXT", "source_field_name": "TEXT",
        "source_field_class": "TEXT", "source_owner_type_ref": "TEXT", "source_owner_type_name": "TEXT",
        "slot_offset": "TEXT", "relation_kind": "TEXT", "target_address": "TEXT", "target_kind": "TEXT",
        "target_name": "TEXT", "target_class": "TEXT", "target_owner_ref": "TEXT",
        "target_owner_relation": "TEXT", "target_owner_ancestor_distance": "INTEGER",
        "target_export_status": "TEXT", "validation_status": "TEXT", "raw_target_status": "TEXT",
        "evidence_basis_json": "TEXT",
    },
    "nested_relation": {
        "parent_field_ref": "TEXT", "slot_offset": "TEXT", "nested_field_ref": "TEXT",
        "parent_field_name": "TEXT", "parent_field_class": "TEXT", "nested_field_name": "TEXT",
        "nested_field_class": "TEXT", "name_rule_expected": "TEXT", "name_rule_match": "INTEGER",
        "validation_status": "TEXT",
    },
    "member_semantics": {
        "offset": "TEXT", "scope": "TEXT", "interpretation": "TEXT", "status": "TEXT", "evidence": "TEXT",
    },
    "residual_extent_audit": {
        "field_class": "TEXT", "slot_offset": "TEXT", "nonzero_rows": "INTEGER",
        "unique_values": "INTEGER", "allocation_size": "INTEGER", "classification": "TEXT",
    },
}

CP80_EXPECTED_COUNTS = {
    "layout_manifest": 1, "property_class_layout": 31, "ffield_layout": 143_058,
    "property_reference": 234_149, "nested_relation": 10_784, "member_semantics": 23,
    "residual_extent_audit": 18,
}
CP80_PRIMARY_KEY_POSITIONS = {
    "layout_manifest": {"singleton": 1},
    "property_class_layout": {"field_class": 1},
    "ffield_layout": {"address": 1},
    "property_reference": {"id": 1},
    "nested_relation": {"parent_field_ref": 1, "slot_offset": 2},
    "member_semantics": {"offset": 1, "scope": 2},
    "residual_extent_audit": {"field_class": 1, "slot_offset": 2},
}
CP80_NOT_NULL_COLUMNS = {
    "layout_manifest": set(CP80_COLUMNS["layout_manifest"]) - {"singleton"},
    "property_class_layout": set(CP80_COLUMNS["property_class_layout"]),
    "ffield_layout": set(CP80_COLUMNS["ffield_layout"]) - {"next_field_ref", "owner_tag", "name_match"},
    "property_reference": set(CP80_COLUMNS["property_reference"]) - {
        "id", "source_field_name", "source_owner_type_name", "target_name", "target_class",
        "target_owner_ref", "target_owner_relation", "target_owner_ancestor_distance"},
    "nested_relation": set(CP80_COLUMNS["nested_relation"]),
    "member_semantics": set(CP80_COLUMNS["member_semantics"]),
    "residual_extent_audit": set(CP80_COLUMNS["residual_extent_audit"]),
}
CP80_WITHOUT_ROWID = {"property_class_layout", "ffield_layout", "nested_relation",
                      "member_semantics", "residual_extent_audit"}
CP80_EXPECTED_INDEX_COLUMNS = {
    "idx_ffield_layout_name": ("ffield_layout", ["field_name"]),
    "idx_ffield_layout_class": ("ffield_layout", ["field_class", "population"]),
    "idx_ffield_layout_owner": ("ffield_layout", ["owner_ref"]),
    "idx_property_reference_source": ("property_reference", ["source_field_ref", "slot_offset"]),
    "idx_property_reference_target": ("property_reference", ["target_address"]),
    "idx_nested_relation_target": ("nested_relation", ["nested_field_ref"]),
}
CP80_EXPECTED_INDEX_COLLATIONS = {
    "idx_ffield_layout_name": ["NOCASE"],
    "idx_ffield_layout_class": ["BINARY", "BINARY"],
    "idx_ffield_layout_owner": ["BINARY"],
    "idx_property_reference_source": ["BINARY", "BINARY"],
    "idx_property_reference_target": ["BINARY"],
    "idx_nested_relation_target": ["BINARY"],
}

CP39_MANIFEST_KEYS = {
    "record_type", "schema_version", "cp32_sdk_bytes", "cp32_sdk_sha256", "cp32_catalog_sha256",
    "uobject_registry_bytes", "uobject_registry_sha256", "core_bytes", "ufunction_type_count",
    "canonical_ufunction_count", "ufunction_alias_count", "ufunction_direct_child_field_count",
    "header_window_bytes", "header_scan_start", "record_counts", "semantics_policy",
    "fproperty_layout_validated",
}
CP39_HEADER_KEYS = {
    "record_type", "address", "name", "object_class", "registry_index", "outer_ref",
    "super_struct_ref", "canonical_type_ref", "alias_of", "child_chain_ref", "child_chain_role",
    "direct_child_field_count", "field_flags_38_candidate_bit_counts", "element_size_candidate_valid_count",
    "offset_internal_candidate_valid_count", "parameter_block_end_candidate", "max_offset_candidate",
    "header_window_bytes", "header_read_status", "raw_header_0xE0_hex", "qword_pointer_slot_candidates",
    "prefix_cross_checks", "u_field_next_plus_0x28_candidate",
}
CP39_CHILD_KEYS = {
    "record_type", "function_ref", "field_ref", "ordinal", "field_name", "field_class",
    "element_size_candidate", "flags_38_raw_candidate", "offset_internal_candidate", "field_flags_0x28_raw",
}


def emit(value: object = "") -> None:
    line = str(value)
    print(line, flush=True)
    EVENTS.append(line)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with pathlib.Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_blob_file(path: pathlib.Path) -> str:
    size = path.stat().st_size
    digest = hashlib.sha1()
    digest.update(b"blob " + str(size).encode("ascii") + b"\0")
    with pathlib.Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_blob_bytes(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def json_no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def parse_json_line(line: str, number: int) -> dict:
    require(line.endswith("\n"), f"JSONL row {number} is truncated (missing newline)")
    try:
        value = json.loads(line, object_pairs_hook=json_no_duplicates)
    except Exception as exc:
        raise RuntimeError(f"JSONL row {number} is invalid: {exc}") from exc
    require(isinstance(value, dict), f"JSONL row {number} is not an object")
    return value


def value_kind(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "BOOL"
    if isinstance(value, int):
        return "INTEGER"
    if isinstance(value, float):
        return "FLOAT"
    if isinstance(value, str):
        return "STRING"
    if isinstance(value, list):
        return "ARRAY"
    if isinstance(value, dict):
        return "OBJECT"
    return type(value).__name__.upper()


def validate_child_candidate_types(row: dict, field_ref: str) -> None:
    for key in ("element_size_candidate", "offset_internal_candidate"):
        value = row.get(key)
        require(value is None or type(value) is int,
                f"CP39 child {key} has unexpected type {value_kind(value)} at {field_ref}")
    raw_flags = row.get("flags_38_raw_candidate")
    require(raw_flags is None or type(raw_flags) is int or isinstance(raw_flags, str),
            f"CP39 child flags_38_raw_candidate has unsupported raw scalar type {value_kind(raw_flags)} at {field_ref}")


def short_json(value: Any, limit: int = 520) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return text if len(text) <= limit else text[:limit] + f"… [truncated; {len(text)} chars]"


def gh(args: list[str], label: str, timeout: int = 180, check: bool = True, runner=None):
    try:
        call = runner or subprocess.run
        proc = call(["gh", "api", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    except FileNotFoundError as exc:
        raise RuntimeError("GitHub CLI 'gh' is not installed") from exc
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


def repo_state(label: str, runner=None) -> dict:
    root_raw, rc, error = gh([f"repos/{REPO}/contents?ref={BRANCH}"], label + "_ROOT", check=False, runner=runner)
    require(rc == 0, f"{label}: cannot read repository root: {error}")
    j_raw, rc, error = gh([f"repos/{REPO}/contents/j.txt?ref={BRANCH}"], label + "_J_TXT", check=False, runner=runner)
    require(rc == 0, f"{label}: cannot read j.txt: {error}")
    tree_raw, rc, error = gh([f"repos/{REPO}/git/trees/{BRANCH}?recursive=1"], label + "_TREE", check=False, runner=runner)
    require(rc == 0, f"{label}: cannot read recursive tree: {error}")
    root, jtxt, tree = json.loads(root_raw), json.loads(j_raw), json.loads(tree_raw)
    names = sorted(item["name"] for item in root)
    expected = sorted([ROOT_DUPLICATE, "archive", "j.txt"])
    require(names == expected, f"{label}: repository root entries changed: {names!r}")
    require(jtxt.get("sha") == EXPECTED_J_BLOB, f"{label}: j.txt blob changed: {jtxt.get('sha')}")
    require(tree.get("truncated") is False, f"{label}: recursive tree is truncated")
    root_copy = next(item for item in root if item["name"] == ROOT_DUPLICATE)
    require(root_copy.get("sha") == ROOT_DUPLICATE_BLOB, f"{label}: root CP77 duplicate changed")
    archived, rc, error = gh(
        [f"repos/{REPO}/contents/archive/reports/probes/{ROOT_DUPLICATE}?ref={BRANCH}"],
        label + "_CP77_ARCHIVE_COPY", check=False, runner=runner,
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


def download_cp39() -> dict:
    if CP39_LOCAL.exists():
        size, digest, blob = CP39_LOCAL.stat().st_size, sha256_file(CP39_LOCAL), git_blob_file(CP39_LOCAL)
        require((size, digest, blob) == (CP39_BYTES, CP39_SHA256, CP39_GIT_BLOB),
                f"Existing CP39 cache does not match pinned artifact: {size}/{digest}/{blob}")
        emit(f"CP39_CACHE=REUSED_VERIFIED {CP39_LOCAL}")
    else:
        partial = pathlib.Path(str(CP39_LOCAL) + ".partial")
        require(not partial.exists(), f"Refusing to overwrite stale partial download: {partial}")
        proc = subprocess.run(
            ["curl", "-fsSL", "--retry", "4", "--retry-all-errors", "--connect-timeout", "20",
             "--max-time", "300", CP39_URL, "-o", str(partial)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=330,
        )
        require(proc.returncode == 0, f"CP39 download failed: {proc.stderr.decode('utf-8','replace').strip()}")
        size, digest, blob = partial.stat().st_size, sha256_file(partial), git_blob_file(partial)
        require(size == CP39_BYTES, f"CP39 size mismatch: {size}")
        require(digest == CP39_SHA256, f"CP39 SHA-256 mismatch: {digest}")
        require(blob == CP39_GIT_BLOB, f"CP39 Git blob mismatch: {blob}")
        partial.replace(CP39_LOCAL)
        emit(f"CP39_DOWNLOAD=VERIFIED {CP39_LOCAL}")
    result = {"path": str(CP39_LOCAL), "bytes": CP39_LOCAL.stat().st_size,
              "sha256": sha256_file(CP39_LOCAL), "git_blob": git_blob_file(CP39_LOCAL)}
    emit(f"CP39_INPUT_BYTES={result['bytes']}")
    emit(f"CP39_INPUT_SHA256={result['sha256']}")
    emit(f"CP39_INPUT_GIT_BLOB={result['git_blob']}")
    return result


def cp80_schema_and_data(db: sqlite3.Connection, expected_counts: dict | None = None,
                         expected_manifest_counts: tuple[int, int, int, int, int, int] | None = None) -> dict:
    expected_counts = expected_counts or CP80_EXPECTED_COUNTS
    expected_manifest_counts = expected_manifest_counts or (132274, 10784, 234149, 10784, 31, 1)
    master = [dict(r) for r in db.execute(
        "SELECT type,name,tbl_name,sql FROM sqlite_master WHERE type IN ('table','index','view','trigger') ORDER BY type,name"
    )]
    actual_tables = {r["name"] for r in master if r["type"] == "table"}
    require(actual_tables == set(CP80_COLUMNS),
            f"CP80 table inventory differs: missing={sorted(set(CP80_COLUMNS)-actual_tables)} extra={sorted(actual_tables-set(CP80_COLUMNS))}")
    table_info = {}
    for table, expected in CP80_COLUMNS.items():
        info = [dict(r) for r in db.execute(f"PRAGMA table_info({table})")]
        got = {r["name"]: r["type"].upper() for r in info}
        require(list(got) == list(expected), f"CP80 {table} column order/name differs: {list(got)!r}")
        require(got == expected, f"CP80 {table} declared types differ: {got!r}")
        expected_pk = CP80_PRIMARY_KEY_POSITIONS[table]
        actual_pk = {r["name"]: r["pk"] for r in info if r["pk"]}
        require(actual_pk == expected_pk, f"CP80 {table} primary-key positions differ: {actual_pk!r}")
        actual_not_null = {r["name"] for r in info if r["notnull"]}
        require(actual_not_null == CP80_NOT_NULL_COLUMNS[table],
                f"CP80 {table} NOT NULL contract differs: {sorted(actual_not_null)!r}")
        require(all(r["dflt_value"] is None for r in info), f"CP80 {table} unexpected column default")
        table_sql = next(r["sql"] for r in master if r["type"] == "table" and r["name"] == table)
        has_without_rowid = bool(table_sql and "WITHOUT ROWID" in table_sql.upper())
        require(has_without_rowid == (table in CP80_WITHOUT_ROWID),
                f"CP80 {table} WITHOUT ROWID contract differs")
        table_info[table] = info
    index_rows = [r for r in master if r["type"] == "index" and r["sql"] is not None]
    indexes = {}
    for row in index_rows:
        idx = row["name"]
        xinfo = [dict(x) for x in db.execute(f"PRAGMA index_xinfo({idx})")]
        key_xinfo = [x for x in xinfo if x["key"] == 1]
        indexes[idx] = {"table": row["tbl_name"],
                         "columns": [x["name"] for x in key_xinfo],
                         "collations": [x["coll"] for x in key_xinfo],
                         "sql": row["sql"]}
    require(set(indexes) == set(CP80_EXPECTED_INDEX_COLUMNS), f"CP80 indexes differ: {sorted(indexes)!r}")
    for name, (table, columns) in CP80_EXPECTED_INDEX_COLUMNS.items():
        require(indexes[name]["table"] == table and indexes[name]["columns"] == columns and
                indexes[name]["collations"] == CP80_EXPECTED_INDEX_COLLATIONS[name],
                f"CP80 index {name} contract differs: {indexes[name]!r}")
    counts = {table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
              for table in sorted(CP80_COLUMNS)}
    require(counts == expected_counts, f"CP80 row counts differ: {counts!r}")
    manifest_rows = [dict(r) for r in db.execute("SELECT * FROM layout_manifest")]
    require(len(manifest_rows) == 1, "CP80 layout_manifest is not a singleton")
    manifest = manifest_rows[0]
    require(manifest["schema_version"] == MODEL_SCHEMA, "CP80 schema version differs")
    require((manifest["canonical_field_count"], manifest["nested_field_count"],
             manifest["property_reference_count"], manifest["nested_relation_count"],
             manifest["allocation_class_count"], manifest["fproperty_layout_validated"]) ==
            expected_manifest_counts, "CP80 manifest counts/validation differ")
    require(manifest["semantic_completeness"] == "PARTIAL_MEMBER_NAMING; RAW_UNKNOWN_FIELDS_PRESERVED",
            "CP80 semantic completeness marker differs")

    field_profiles = [dict(r) for r in db.execute("""
        SELECT population,field_class,raw_payload_capture_status,COUNT(*) AS rows,
               SUM(CASE WHEN property_flags_0x38_raw IS NULL THEN 1 ELSE 0 END) AS null_flags,
               SUM(CASE WHEN offset_0x44_raw_candidate IS NULL THEN 1 ELSE 0 END) AS null_offsets,
               SUM(CASE WHEN element_size_0x30 IS NULL THEN 1 ELSE 0 END) AS null_element_sizes,
               MIN(raw_payload_capture_bytes) AS min_payload_bytes,
               MAX(raw_payload_capture_bytes) AS max_payload_bytes
        FROM ffield_layout GROUP BY population,field_class,raw_payload_capture_status
        ORDER BY population,field_class,raw_payload_capture_status
    """)]
    examples_by_class = {}
    for row in db.execute("""
        SELECT address,population,field_name,field_class,owner_ref,next_field_ref,owner_tag,name_match,
               element_size_0x30,unknown_0x34_raw,property_flags_0x38_raw,unknown_0x40_raw,
               offset_0x44_raw_candidate,allocation_size,raw_field_header_hex,
               unknown_header_tail_0x2C_raw_hex,raw_payload_within_allocation_hex,
               raw_payload_capture_bytes,allocation_payload_bytes,raw_payload_capture_status,source_table
        FROM ffield_layout ORDER BY field_class,population,address
    """):
        key = (row["population"], row["field_class"])
        if key not in examples_by_class:
            examples_by_class[key] = dict(row)
    evidence_json_profile = {"top_level_types": collections.Counter(), "dict_key_occurrences": collections.Counter(),
                             "value_types": collections.defaultdict(collections.Counter),
                             "invalid_count": 0, "samples": []}
    for row in db.execute("SELECT id,evidence_basis_json FROM property_reference ORDER BY id"):
        raw_json = row["evidence_basis_json"]
        try:
            parsed = json.loads(raw_json, object_pairs_hook=json_no_duplicates)
        except Exception as exc:
            evidence_json_profile["invalid_count"] += 1
            if len(evidence_json_profile["samples"]) < 5:
                evidence_json_profile["samples"].append({"id": row["id"], "raw": raw_json, "parse_error": str(exc)})
            continue
        kind = value_kind(parsed)
        evidence_json_profile["top_level_types"][kind] += 1
        if isinstance(parsed, dict):
            for key, value in parsed.items():
                evidence_json_profile["dict_key_occurrences"][key] += 1
                evidence_json_profile["value_types"][key][value_kind(value)] += 1
        if len(evidence_json_profile["samples"]) < 8:
            evidence_json_profile["samples"].append({"id": row["id"], "parsed": parsed})
    evidence_json_profile = {
        "top_level_types": dict(evidence_json_profile["top_level_types"]),
        "dict_key_occurrences": dict(evidence_json_profile["dict_key_occurrences"]),
        "value_types": {k:dict(v) for k,v in evidence_json_profile["value_types"].items()},
        "invalid_count": evidence_json_profile["invalid_count"],
        "samples": evidence_json_profile["samples"],
    }
    sample_tables = {}
    for table, query in {
        "property_class_layout": "SELECT * FROM property_class_layout ORDER BY field_class LIMIT 8",
        "property_reference": "SELECT * FROM property_reference ORDER BY id LIMIT 8",
        "nested_relation": "SELECT * FROM nested_relation ORDER BY parent_field_ref,slot_offset LIMIT 8",
        "member_semantics": "SELECT * FROM member_semantics ORDER BY scope,offset",
        "residual_extent_audit": "SELECT * FROM residual_extent_audit ORDER BY field_class,slot_offset",
    }.items():
        sample_tables[table] = [dict(r) for r in db.execute(query)]
    relevant_storage_columns = ["address", "population", "field_name", "field_class", "owner_ref",
                                "element_size_0x30", "property_flags_0x38_raw", "offset_0x44_raw_candidate",
                                "raw_payload_capture_status"]
    storage_profiles = {}
    for column in relevant_storage_columns:
        storage_profiles[column] = [dict(r) for r in db.execute(
            f"SELECT typeof({column}) AS storage_type,COUNT(*) AS rows FROM ffield_layout "
            f"GROUP BY typeof({column}) ORDER BY typeof({column})")]
    null_profiles = {column: db.execute(
        f"SELECT SUM(CASE WHEN {column} IS NULL THEN 1 ELSE 0 END) FROM ffield_layout"
    ).fetchone()[0] for column in ["address", "population", "field_name", "field_class", "owner_ref",
                                   "element_size_0x30", "property_flags_0x38_raw",
                                   "offset_0x44_raw_candidate", "raw_payload_capture_status"]}
    histograms = {
        "ffield_population": [dict(r) for r in db.execute(
            "SELECT population,COUNT(*) AS rows FROM ffield_layout GROUP BY population ORDER BY population")],
        "ffield_capture_status": [dict(r) for r in db.execute(
            "SELECT raw_payload_capture_status,COUNT(*) AS rows FROM ffield_layout GROUP BY raw_payload_capture_status ORDER BY raw_payload_capture_status")],
        "ffield_source_table": [dict(r) for r in db.execute(
            "SELECT source_table,COUNT(*) AS rows FROM ffield_layout GROUP BY source_table ORDER BY source_table")],
        "reference_status": [dict(r) for r in db.execute(
            "SELECT validation_status,raw_target_status,target_export_status,COUNT(*) AS rows FROM property_reference GROUP BY validation_status,raw_target_status,target_export_status ORDER BY validation_status,raw_target_status,target_export_status")],
    }
    return {"sqlite_master": master, "table_info": table_info, "indexes": indexes, "counts": counts,
            "manifest": manifest, "field_profiles": field_profiles, "examples_by_class": examples_by_class,
            "sample_tables": sample_tables, "storage_profiles": storage_profiles,
            "null_profiles": null_profiles, "evidence_json_profile": evidence_json_profile,
            "histograms": histograms}


def inspect_cp80() -> tuple[sqlite3.Connection, dict]:
    require(MODEL_DB.is_file(), f"CP80 SQLite model missing: {MODEL_DB}")
    size = MODEL_DB.stat().st_size
    require(size == MODEL_DB_BYTES, f"CP80 SQLite byte-size mismatch: {size}")
    digest = sha256_file(MODEL_DB)
    require(digest == MODEL_DB_SHA256, f"CP80 SQLite SHA-256 mismatch: {digest}")
    uri = "file:" + str(MODEL_DB.resolve()).replace("?", "%3F") + "?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1, "CP80 query_only is not enabled")
    quick_check = db.execute("PRAGMA quick_check").fetchone()[0]
    require(quick_check == "ok", f"CP80 quick_check failed: {quick_check}")
    details = cp80_schema_and_data(db)
    details.update({"path": str(MODEL_DB), "bytes": size, "sha256": digest, "quick_check": quick_check})
    emit(f"CP80_SQLITE_BYTES={size}")
    emit(f"CP80_SQLITE_SHA256={digest}")
    emit(f"CP80_SQLITE_QUICK_CHECK={quick_check}")
    emit(f"CP80_SQLITE_TABLE_COUNTS={details['counts']!r}")
    emit(f"CP80_SQLITE_SCHEMA_TABLES={sorted(details['table_info'])!r}")
    emit(f"CP80_SQLITE_INDEXES={sorted(details['indexes'])!r}")
    emit(f"CP80_SQLITE_READ_ONLY=PASS")
    emit(f"CP80_SQLITE_PRODUCER_CONTRACT=PASS")
    return db, details


def type_profile(values: list[Any]) -> dict:
    counts = collections.Counter(value_kind(v) for v in values)
    return dict(sorted(counts.items()))


def profile_object_list(values: list[Any], label: str) -> dict:
    require(all(isinstance(x, dict) for x in values), f"{label} contains a non-object item")
    key_counts = collections.Counter(k for x in values for k in x)
    value_types = collections.defaultdict(collections.Counter)
    for obj in values:
        for key, value in obj.items():
            value_types[key][value_kind(value)] += 1
    return {"item_count": len(values), "key_occurrences": dict(sorted(key_counts.items())),
            "value_types": {k: dict(sorted(v.items())) for k, v in sorted(value_types.items())},
            "example": values[:3]}


def inspect_cp39(path: pathlib.Path) -> dict:
    manifest = None
    record_counts = collections.Counter()
    key_sets = {}
    key_types = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    header_type_counts = collections.defaultdict(collections.Counter)
    child_type_counts = collections.defaultdict(collections.Counter)
    nested_profiles = {}
    pointer_slot_list_lengths = collections.Counter()
    pointer_slot_value_types = collections.defaultdict(collections.Counter)
    next_candidate_value_types = collections.defaultdict(collections.Counter)
    bit_count_item_types = collections.Counter()
    bit_count_lengths = collections.Counter()
    header_meta = {}
    field_ordinals_by_function = collections.defaultdict(list)
    header_samples = []
    child_samples_by_class = {}
    child_class_counts = collections.Counter()
    header_class_counts = collections.Counter()
    header_addresses = set()
    child_addresses = set()
    children_by_function = collections.Counter()
    alias_counts = collections.Counter()
    status_counts = collections.Counter()
    raw_header_lengths = collections.Counter()
    candidate_value_stats = {
        "element_size_candidate": collections.Counter(),
        "flags_38_raw_candidate": collections.Counter(),
        "offset_internal_candidate": collections.Counter(),
    }
    first_manifest = None
    total = 0

    def collect_types(kind: str, row: dict, expected: set[str]):
        require(set(row) == expected,
                f"CP39 {kind} key contract differs: missing={sorted(expected-set(row))} extra={sorted(set(row)-expected)}")
        for key, value in row.items():
            key_types[kind][key][value_kind(value)] += 1

    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        for number, line in enumerate(handle, 1):
            row = parse_json_line(line, number)
            kind = row.get("record_type")
            record_counts[kind] += 1
            total += 1
            if kind == "sdk_ufunction_header_survey_manifest":
                require(manifest is None and number == 1, "CP39 manifest duplicated or not first")
                collect_types("manifest", row, CP39_MANIFEST_KEYS)
                manifest = row
                first_manifest = row
                require(row.get("schema_version") == "silver-palace-core-sdk-ufunction-header-survey/1",
                        "CP39 manifest schema version differs")
                require(row.get("cp32_sdk_sha256") == "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478",
                        "CP39 CP32 source fingerprint differs")
                require(row.get("ufunction_type_count") == EXPECTED_FUNCTIONS and
                        row.get("canonical_ufunction_count") == EXPECTED_CANONICAL_FUNCTIONS and
                        row.get("ufunction_alias_count") == EXPECTED_ALIASES and
                        row.get("ufunction_direct_child_field_count") == EXPECTED_CHILD_FIELDS,
                        "CP39 manifest population metadata differs")
            elif kind == "sdk_ufunction_header_candidate":
                collect_types("header", row, CP39_HEADER_KEYS)
                address = row.get("address")
                require(isinstance(address, str) and address.startswith("0x"), "CP39 header address is not a hex string")
                require(address not in header_addresses, f"CP39 duplicate UFunction address {address}")
                header_addresses.add(address)
                header_class_counts[row.get("object_class")] += 1
                status_counts[(row.get("header_read_status"), row.get("prefix_cross_checks"))] += 1
                raw_hex = row.get("raw_header_0xE0_hex")
                require(isinstance(raw_hex, str), f"CP39 raw header missing at {address}")
                try:
                    raw_header = bytes.fromhex(raw_hex)
                except ValueError as exc:
                    raise RuntimeError(f"CP39 raw header is not valid hex at {address}: {exc}") from exc
                raw_header_lengths[len(raw_header)] += 1
                require(len(raw_header) == 0xE0, f"CP39 raw header byte length differs at {address}")
                pointer_slots = row.get("qword_pointer_slot_candidates")
                require(isinstance(pointer_slots, list), f"CP39 qword pointer slots not an array at {address}")
                require(all(isinstance(x, dict) and set(x) == {"offset", "value", "target_classification"}
                            for x in pointer_slots), f"CP39 qword pointer-slot item shape differs at {address}")
                if "qword_pointer_slot_candidates" not in nested_profiles:
                    nested_profiles["qword_pointer_slot_candidates"] = profile_object_list(pointer_slots, "qword_pointer_slot_candidates")
                next_obj = row.get("u_field_next_plus_0x28_candidate")
                require(isinstance(next_obj, dict) and set(next_obj) == {"value", "outer_relation"},
                        f"CP39 +0x28 candidate object shape differs at {address}")
                for key, value in next_obj.items():
                    next_candidate_value_types[key][value_kind(value)] += 1
                if "u_field_next_plus_0x28_candidate" not in nested_profiles:
                    nested_profiles["u_field_next_plus_0x28_candidate"] = {
                        "keys": sorted(next_obj), "value_types": {k: value_kind(v) for k,v in next_obj.items()},
                        "example": next_obj,
                    }
                bit_counts = row.get("field_flags_38_candidate_bit_counts")
                require(isinstance(bit_counts, list) and len(bit_counts) == 64,
                        f"CP39 field flag candidate bit-count value is not a 64-item array at {address}")
                require(all(isinstance(x, int) and not isinstance(x, bool) for x in bit_counts),
                        f"CP39 field flag candidate bit-count array contains a non-integer at {address}")
                bit_count_lengths[len(bit_counts)] += 1
                bit_count_item_types.update(value_kind(x) for x in bit_counts)
                if "field_flags_38_candidate_bit_counts" not in nested_profiles:
                    nested_profiles["field_flags_38_candidate_bit_counts"] = {
                        "type": value_kind(bit_counts), "length": len(bit_counts),
                        "item_types": type_profile(bit_counts), "example": bit_counts[:16],
                    }
                alias_counts["ALIAS" if row.get("alias_of") is not None else "CANONICAL"] += 1
                header_meta[address] = {"canonical_type_ref": row.get("canonical_type_ref"),
                                        "alias_of": row.get("alias_of"),
                                        "direct_child_field_count": row["direct_child_field_count"]}
                for key, value in row.items():
                    header_type_counts[key][value_kind(value)] += 1
                if len(header_samples) < 8:
                    header_samples.append({k: row[k] for k in sorted(row) if k != "raw_header_0xE0_hex"})
                    header_samples[-1]["raw_header_0xE0_hex_first_64_bytes"] = raw_hex[:128]
            elif kind == "sdk_ufunction_child_field_candidate":
                collect_types("child_field", row, CP39_CHILD_KEYS)
                function_ref, field_ref = row.get("function_ref"), row.get("field_ref")
                require(isinstance(function_ref, str) and function_ref.startswith("0x"),
                        f"CP39 child function_ref malformed at row {number}")
                require(isinstance(field_ref, str) and field_ref.startswith("0x"),
                        f"CP39 child field_ref malformed at row {number}")
                require(field_ref not in child_addresses, f"CP39 duplicate direct child field address {field_ref}")
                child_addresses.add(field_ref)
                children_by_function[function_ref] += 1
                field_ordinals_by_function[function_ref].append(row["ordinal"])
                field_class = row.get("field_class")
                require(isinstance(field_class, str) and field_class,
                        f"CP39 child field class is not a non-empty string at {field_ref}")
                require(isinstance(row.get("ordinal"), int) and not isinstance(row.get("ordinal"), bool)
                        and row["ordinal"] >= 0, f"CP39 child ordinal malformed at {field_ref}")
                validate_child_candidate_types(row, field_ref)
                field_class = row.get("field_class")
                child_class_counts[field_class] += 1
                for key, value in row.items():
                    child_type_counts[key][value_kind(value)] += 1
                for key in candidate_value_stats:
                    value = row.get(key)
                    candidate_value_stats[key][value_kind(value)] += 1
                if field_class not in child_samples_by_class:
                    child_samples_by_class[field_class] = row
            else:
                raise RuntimeError(f"CP39 unexpected record_type at row {number}: {kind!r}")

    require(manifest is not None, "CP39 manifest missing")
    expected_counts = {"sdk_ufunction_header_survey_manifest": 1,
                       "sdk_ufunction_header_candidate": EXPECTED_FUNCTIONS,
                       "sdk_ufunction_child_field_candidate": EXPECTED_CHILD_FIELDS}
    require(dict(record_counts) == expected_counts, f"CP39 record populations differ: {dict(record_counts)!r}")
    require(total == 76_199, f"CP39 total JSONL record count differs: {total}")
    require(len(header_addresses) == EXPECTED_FUNCTIONS and len(child_addresses) == EXPECTED_CHILD_FIELDS,
            "CP39 unique address populations differ")
    require(alias_counts == collections.Counter({"CANONICAL": EXPECTED_CANONICAL_FUNCTIONS, "ALIAS": EXPECTED_ALIASES}),
            f"CP39 canonical/alias row profile differs: {dict(alias_counts)!r}")
    require(len(raw_header_lengths) == 1 and raw_header_lengths.get(0xE0) == EXPECTED_FUNCTIONS,
            f"CP39 raw header length profile differs: {dict(raw_header_lengths)!r}")
    require(status_counts == collections.Counter({("OK", "MATCH"): EXPECTED_FUNCTIONS}),
            f"CP39 header status profile differs: {dict(status_counts)!r}")
    require(sum(children_by_function.values()) == EXPECTED_CHILD_FIELDS, "CP39 child field accounting differs")
    canonical_addresses = {address for address, item in header_meta.items()
                           if item["alias_of"] is None}
    require(len(canonical_addresses) == EXPECTED_CANONICAL_FUNCTIONS, "CP39 canonical address set differs")
    for address, item in header_meta.items():
        canonical_ref = item["canonical_type_ref"]
        require(isinstance(canonical_ref, str) and canonical_ref.startswith("0x"),
                f"CP39 canonical_type_ref malformed at {address}")
        if item["alias_of"] is None:
            require(canonical_ref == address, f"CP39 canonical row points elsewhere at {address}")
        else:
            require(item["alias_of"] == canonical_ref and canonical_ref in header_meta,
                    f"CP39 alias/canonical link malformed at {address}")
        actual_children = children_by_function.get(canonical_ref, 0)
        require(item["direct_child_field_count"] == actual_children,
                f"CP39 header child count does not match emitted rows at {address}: "
                f"{item['direct_child_field_count']}/{actual_children}")
    require(set(children_by_function).issubset(canonical_addresses),
            "CP39 child-field owner points to a non-canonical or absent UFunction")
    for owner, ordinals in field_ordinals_by_function.items():
        require(sorted(ordinals) == list(range(len(ordinals))),
                f"CP39 child ordinal sequence is not contiguous for owner {owner}")

    nested_profiles["qword_pointer_slot_candidates_all_rows"] = {
        "list_length_counts": dict(pointer_slot_list_lengths),
        "item_value_types": {k:dict(v) for k,v in pointer_slot_value_types.items()},
    }
    nested_profiles["u_field_next_plus_0x28_candidate_all_rows"] = {
        "value_types": {k:dict(v) for k,v in next_candidate_value_types.items()},
    }
    nested_profiles["field_flags_38_candidate_bit_counts_all_rows"] = {
        "array_length_counts": dict(bit_count_lengths), "item_types": dict(bit_count_item_types),
    }

    details = {
        "path": str(path), "bytes": path.stat().st_size, "sha256": sha256_file(path),
        "git_blob": git_blob_file(path), "total_records": total, "record_counts": dict(record_counts),
        "manifest": manifest, "key_sets": {"manifest": sorted(CP39_MANIFEST_KEYS),
                                              "header": sorted(CP39_HEADER_KEYS),
                                              "child_field": sorted(CP39_CHILD_KEYS)},
        "key_type_profiles": {kind: {key: dict(counts) for key, counts in sorted(profiles.items())}
                              for kind, profiles in (("manifest",key_types["manifest"]),
                                                     ("header",header_type_counts),
                                                     ("child_field",child_type_counts))},
        "header_class_counts": dict(header_class_counts), "child_class_counts": dict(child_class_counts),
        "header_status_counts": {f"{a}/{b}":n for (a,b),n in status_counts.items()},
        "alias_counts": dict(alias_counts), "raw_header_lengths": dict(raw_header_lengths),
        "candidate_value_type_counts": {k:dict(v) for k,v in candidate_value_stats.items()},
        "nested_profiles": nested_profiles, "header_samples": header_samples,
        "child_samples_by_class": child_samples_by_class,
        "children_per_function_distribution": dict(collections.Counter(children_by_function.values())),
    }
    emit(f"CP39_JSONL_BYTES={details['bytes']}")
    emit(f"CP39_JSONL_SHA256={details['sha256']}")
    emit(f"CP39_JSONL_GIT_BLOB={details['git_blob']}")
    emit(f"CP39_JSONL_TOTAL_RECORDS={total}")
    emit(f"CP39_JSONL_RECORD_COUNTS={dict(record_counts)!r}")
    emit(f"CP39_UFUNCTION_CLASS_COUNTS={dict(header_class_counts)!r}")
    emit(f"CP39_ALIAS_COUNTS={dict(alias_counts)!r}")
    emit(f"CP39_CHILD_FIELD_CLASS_COUNT={len(child_class_counts)}")
    emit(f"CP39_CHILD_FIELD_CLASS_COUNTS={dict(child_class_counts)!r}")
    emit(f"CP39_HEADER_STATUS_COUNTS={details['header_status_counts']!r}")
    emit("CP39_JSONL_PRODUCER_SCHEMA=PASS")
    return details


def join_cp39_samples_to_cp80(db: sqlite3.Connection, cp39: dict) -> dict:
    output = {}
    for field_class, child in sorted(cp39["child_samples_by_class"].items()):
        found = db.execute("""
            SELECT address,population,field_name,field_class,owner_ref,next_field_ref,owner_tag,name_match,
                   field_flags_0x28_raw,element_size_0x30,unknown_0x34_raw,property_flags_0x38_raw,
                   unknown_0x40_raw,offset_0x44_raw_candidate,allocation_size,allocation_size_hex,
                   raw_payload_capture_bytes,allocation_payload_bytes,raw_payload_capture_status,source_table
            FROM ffield_layout WHERE address=?
        """, (child["field_ref"],)).fetchone()
        output[field_class] = {"cp39_child_row": child, "cp80_match": dict(found) if found else None}
    emit(f"CP39_CP80_ACTUAL_ROW_SAMPLES={len(output)} field classes")
    emit("CP39_CP80_SAMPLE_LOOKUPS=READ_ONLY")
    return output


def build_report(cp80: dict, cp39: dict, samples: dict) -> str:
    lines = [
        "SILVER PALACE CORE SDK EXPLORER — UFUNCTION INPUT CONTRACT RECON CP83",
        "======================================================================",
        "Purpose: producer/data-contract reconnaissance only; no UFunction semantic analysis.",
        "SQLite opened with mode=ro and PRAGMA query_only=ON; no SQLite writes.",
        "No core, live process, debugger, Frida, IDA, or game-memory operations.",
        "",
        f"CP80_SQLITE_PATH=~/{MODEL_DB.name}", f"CP80_SQLITE_BYTES={cp80['bytes']}",
        f"CP80_SQLITE_SHA256={cp80['sha256']}", f"CP80_SQLITE_QUICK_CHECK={cp80['quick_check']}",
        f"CP80_SQLITE_TABLE_COUNTS={cp80['counts']!r}",
        f"CP80_MANIFEST={short_json(cp80['manifest'], 2000)}",
        "",
        "CP80 SQLITE MASTER INVENTORY",
    ]
    for item in cp80["sqlite_master"]:
        lines.append(short_json(item, 1200))
    lines += ["", "CP80 TABLE_INFO / DECLARED TYPES"]
    for table, info in cp80["table_info"].items():
        lines.append(f"TABLE={table} COLUMNS={short_json(info, 6000)}")
    lines += ["", "CP80 INDEX CONTRACT"]
    for name, info in cp80["indexes"].items():
        lines.append(f"INDEX={name} {short_json(info, 1200)}")
    lines += ["", "CP80 FFIELD RAW VALUE / STATUS PROFILES"]
    for row in cp80["field_profiles"]:
        lines.append(short_json(row, 1000))
    lines += ["", "CP80 FFIELD EXAMPLE ROW PER POPULATION / FIELD CLASS"]
    for key, row in sorted(cp80["examples_by_class"].items()):
        lines.append(f"EXAMPLE={key} {short_json(row, 1800)}")
    lines += ["", "CP80 STORAGE TYPE PROFILES FOR CONSUMER-RELEVANT COLUMNS"]
    for column, rows in cp80["storage_profiles"].items():
        lines.append(f"{column}={rows}")
    lines.append(f"CP80_FFIELD_NULL_PROFILES={cp80['null_profiles']!r}")
    lines.append("CP80_PROPERTY_REFERENCE_EVIDENCE_BASIS_JSON_PROFILE=" +
                 short_json(cp80["evidence_json_profile"], 12000))
    lines += ["", "CP80 OTHER TABLE SAMPLES"]
    for table, rows in cp80["sample_tables"].items():
        lines.append(f"TABLE={table} SAMPLE_COUNT={len(rows)}")
        for row in rows:
            lines.append(short_json(row, 1400))
    lines += ["", "CP80 HISTOGRAMS"]
    for name, rows in cp80["histograms"].items():
        lines.append(f"{name}={short_json(rows, 8000)}")
    lines += [
        "", "CP39 PINNED PRODUCER ARTIFACT",
        f"CP39_COMMIT={CP39_COMMIT}", f"CP39_PATH={CP39_PATH}",
        f"CP39_PRODUCER_COMMIT={CP39_PRODUCER_COMMIT}", f"CP39_PRODUCER_BLOB={CP39_PRODUCER_BLOB}",
        f"CP80_PRODUCER_COMMIT={CP80_PRODUCER_COMMIT}", f"CP80_PRODUCER_BLOB={CP80_PRODUCER_BLOB}",
        f"CP39_BYTES={cp39['bytes']}", f"CP39_SHA256={cp39['sha256']}", f"CP39_GIT_BLOB={cp39['git_blob']}",
        f"CP39_TOTAL_RECORDS={cp39['total_records']}", f"CP39_RECORD_COUNTS={cp39['record_counts']!r}",
        f"CP39_MANIFEST={short_json(cp39['manifest'], 2000)}",
        f"CP39_HEADER_KEY_SET={cp39['key_sets']['header']}",
        f"CP39_CHILD_KEY_SET={cp39['key_sets']['child_field']}",
        f"CP39_HEADER_CLASS_COUNTS={cp39['header_class_counts']!r}",
        f"CP39_CHILD_CLASS_COUNTS={cp39['child_class_counts']!r}",
        f"CP39_HEADER_STATUS_COUNTS={cp39['header_status_counts']!r}",
        f"CP39_ALIAS_COUNTS={cp39['alias_counts']!r}",
        f"CP39_RAW_HEADER_LENGTHS={cp39['raw_header_lengths']!r}",
        f"CP39_CANDIDATE_VALUE_TYPE_COUNTS={cp39['candidate_value_type_counts']!r}",
        "CP39 NESTED VALUE SHAPES",
    ]
    for name, profile in cp39["nested_profiles"].items():
        lines.append(f"NESTED={name} {short_json(profile, 2600)}")
    lines += ["", "CP39 KEY VALUE TYPE PROFILES"]
    for kind, profiles in cp39["key_type_profiles"].items():
        lines.append(f"RECORD_KIND={kind}")
        for key, types in profiles.items():
            lines.append(f"  {key}: {types}")
    lines += ["", "CP39 ACTUAL UFUNCTION HEADER EXAMPLES"]
    for row in cp39["header_samples"]:
        lines.append(short_json(row, 2600))
    lines += ["", "CP39 ACTUAL CHILD FIELD EXAMPLES — ONE PER FIELD CLASS"]
    for field_class, row in sorted(cp39["child_samples_by_class"].items()):
        lines.append(f"FIELD_CLASS={field_class} {short_json(row, 1200)}")
    lines += ["", "CP39 CHILD EXAMPLE ROWS LOOKED UP IN CP80 — SAMPLE ONLY"]
    for field_class, row in sorted(samples.items()):
        lines.append(f"FIELD_CLASS={field_class} {short_json(row, 2800)}")
    lines += [
        "", "CONTRACT RECON STATUS",
        "This scout confirms only stored schemas, JSON shapes, types, NULL profiles, row populations and representative joins.",
        "It does not calculate or promote NumParms, ParmsSize, ReturnValueOffset, FunctionFlags, UFunction::Func, dispatch types, or CPF semantics.",
        "It does not resolve the five prior +0xB8 non-sentinel/no-direct-return cases.",
        "It does not change CP39/CP80 inputs or modify local SQLite.",
        "GETFIELDSIZE_IDENTIFIED=NO (independent question; not part of this scout).",
        "CP80_FPROPERTY_LAYOUT_VALIDATED=YES; semantic completeness remains explicitly partial.",
        "STAGE_3_RECON_STATUS=COMPLETE_NOT_CONSUMER_READY",
    ]
    return "\n".join(lines) + "\n"


def readback_retry(remote: str, expected: bytes, label: str, runner=None) -> None:
    last_error = ""
    for attempt in range(1, 6):
        raw, rc, error = gh(["-H", "Accept: application/vnd.github.raw", f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],
                            f"{label}_READBACK_{attempt}", check=False, runner=runner)
        if rc == 0:
            require(raw == expected, f"{label}: byte-for-byte GitHub readback mismatch")
            return
        last_error = error
        if "404" not in error:
            raise RuntimeError(f"{label}: readback API failure: {error}")
        if attempt < 5:
            time.sleep(0.05)
    raise RuntimeError(f"{label}: readback remained 404 after retries: {last_error}")


def archive_file(path: pathlib.Path, remote: str, label: str, runner=None) -> dict:
    data = path.read_bytes()
    blob = git_blob_bytes(data)
    existence, rc, error = gh([f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],
                              label + "_EXISTENCE", check=False, runner=runner)
    if rc == 0:
        remote_blob = json.loads(existence).get("sha")
        require(remote_blob == blob, f"{label}: conflicting remote file: expected {blob}, got {remote_blob}")
        readback_retry(remote, data, label, runner=runner)
        commit = "ALREADY_PRESENT_IDENTICAL"
        emit(f"{label}_REMOTE_STATE=ALREADY_PRESENT_IDENTICAL")
    else:
        require("404" in error, f"{label}: existence lookup failed unexpectedly: {error}")
        emit(f"{label}_NOT_FOUND=EXPECTED")
        payload = {"message": f"Archive CP83 {path.name}", "content": base64.b64encode(data).decode("ascii"),
                   "branch": BRANCH}
        payload_path = pathlib.Path("/tmp") / f"cp83_{label.lower()}_payload.json"
        payload_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        uploaded, _, _ = gh(["--method", "PUT", f"repos/{REPO}/contents/{remote}", "--input", str(payload_path)],
                            label + "_UPLOAD", timeout=240, runner=runner)
        response = json.loads(uploaded)
        require(response.get("content", {}).get("sha") == blob, f"{label}: upload response Git blob mismatch")
        readback_retry(remote, data, label, runner=runner)
        commit = response.get("commit", {}).get("sha", "UNKNOWN")
    record = {"path": remote, "blob": blob, "bytes": len(data),
              "sha256": hashlib.sha256(data).hexdigest(), "commit": commit}
    ARCHIVE_RECORDS.append(record)
    emit(f"{label}_ARCHIVE_PATH={remote}")
    emit(f"{label}_ARCHIVE_BLOB={blob}")
    emit(f"{label}_ARCHIVE_BYTES={len(data)}")
    emit(f"{label}_ARCHIVE_STATUS=VERIFIED")
    return record


def run_scout() -> None:
    before = repo_state("REPOSITORY_BEFORE")
    cp39_meta = download_cp39()
    db, cp80 = inspect_cp80()
    try:
        cp39 = inspect_cp39(CP39_LOCAL)
        samples = join_cp39_samples_to_cp80(db, cp39)
        cp80["cp39_samples"] = samples
        report_text = build_report(cp80, cp39, samples)
        REPORT.write_text(report_text, encoding="utf-8", newline="\n")
        # Ensure the input DB is still the exact same file after all read-only work.
        require(MODEL_DB.stat().st_size == MODEL_DB_BYTES and sha256_file(MODEL_DB) == MODEL_DB_SHA256,
                "CP80 SQLite changed during read-only reconnaissance")
        emit(f"CP83_REPORT={REPORT}")
        emit(f"CP83_REPORT_BYTES={REPORT.stat().st_size}")
        emit(f"CP83_REPORT_SHA256={sha256_file(REPORT)}")
        emit("CP80_SQLITE_UNCHANGED=YES")
        emit("SQLITE_WRITES=0")
        emit("CORE_READS=0")
        emit("IDA_ACCESS=NO")
        emit("LIVE_PROCESS_ACCESS=NO")
        emit("UFUNCTION_SEMANTIC_ANALYSIS=NOT_PERFORMED")
    finally:
        db.close()

    TERMINAL.write_text("\n".join([
        "SILVER PALACE UFUNCTION INPUT CONTRACT RECON CP83 — TERMINAL",
        *EVENTS,
        "STAGE_3_RECON_STATUS=COMPLETE_NOT_CONSUMER_READY",
        "UFUNCTION_SEMANTIC_ANALYSIS=NOT_PERFORMED",
    ]) + "\n", encoding="utf-8", newline="\n")
    report_remote = f"archive/reports/probes/{REPORT.name}"
    terminal_remote = f"archive/reports/probes/{TERMINAL.name}"
    archive_file(REPORT, report_remote, "REPORT")
    archive_file(TERMINAL, terminal_remote, "TERMINAL")
    mid = repo_state("REPOSITORY_AFTER_REPORT_AND_TERMINAL")
    require(mid["root_entries"] == before["root_entries"], "Repository root changed during CP83 archival")
    require(mid["j_txt_blob"] == before["j_txt_blob"], "j.txt changed during CP83 archival")
    RECEIPT.write_text("\n".join([
        "SILVER PALACE UFUNCTION INPUT CONTRACT RECON CP83 — FINALIZATION RECEIPT",
        f"RUN_TAG={TAG}", "STAGE_3_RECON_STATUS=COMPLETE_NOT_CONSUMER_READY",
        f"CP39_INPUT={CP39_PATH}", f"CP39_COMMIT={CP39_COMMIT}", f"CP39_SHA256={CP39_SHA256}",
        f"CP39_GIT_BLOB={CP39_GIT_BLOB}", f"CP80_SQLITE=~/{MODEL_DB.name}",
        f"CP80_SQLITE_SHA256={MODEL_DB_SHA256}", f"REPORT_ARCHIVE={report_remote}",
        f"TERMINAL_ARCHIVE={terminal_remote}",
        *[f"ARCHIVE_RECORD={json.dumps(item, sort_keys=True)}" for item in ARCHIVE_RECORDS],
        f"REPOSITORY_ROOT_ENTRIES={mid['root_entries']}", f"J_TXT_BLOB_UNCHANGED={mid['j_txt_blob']}",
        "RECURSIVE_TREE_TRUNCATED=false",
        "CORE_READS=0; IDA_ACCESS=NO; LIVE_PROCESS_ACCESS=NO; SQLITE_WRITES=0",
        "UFUNCTION_SEMANTIC_ANALYSIS=NOT_PERFORMED",
    ]) + "\n", encoding="utf-8", newline="\n")
    receipt_remote = f"archive/reports/probes/{RECEIPT.name}"
    archive_file(RECEIPT, receipt_remote, "RECEIPT")
    final = repo_state("REPOSITORY_FINAL")
    require(final["root_entries"] == before["root_entries"], "Final repository root entries differ")
    require(final["j_txt_blob"] == before["j_txt_blob"], "Final j.txt blob differs")
    emit(f"CP83_REPORT_ARCHIVE={report_remote}")
    emit(f"CP83_TERMINAL_ARCHIVE={terminal_remote}")
    emit(f"CP83_RECEIPT_ARCHIVE={receipt_remote}")
    emit("GITHUB_ARCHIVE_STATUS=SUCCESS")
    emit("REPOSITORY_INVARIANTS=PASS")
    emit("STAGE_3_RECON_STATUS=COMPLETE_NOT_CONSUMER_READY")


class FakeGitHub:
    """Small fake 'gh api' process adapter for deterministic archive contract tests."""
    def __init__(self):
        self.files: dict[str, bytes] = {
            ROOT_DUPLICATE: b"cp77-root",
            f"archive/reports/probes/{ROOT_DUPLICATE}": b"cp77-root",
            "j.txt": b"j",
        }
        self.blobs = {ROOT_DUPLICATE: ROOT_DUPLICATE_BLOB,
                      f"archive/reports/probes/{ROOT_DUPLICATE}": ROOT_DUPLICATE_BLOB,
                      "j.txt": EXPECTED_J_BLOB}
        self.unauthorized = False
        self.fail_code: int | None = None
        self.tree_truncated = False
        self.change_j = False
        self.raw_404_remaining = 0
        self.mismatch_readback = False
        self.root_blob = ROOT_DUPLICATE_BLOB
        self.archive_blob = ROOT_DUPLICATE_BLOB
        self.extra_root_entry: str | None = None
        self.put_count = 0

    def run(self, cmd, stdout=None, stderr=None, timeout=None):
        args = cmd[2:]
        if self.unauthorized:
            return subprocess.CompletedProcess(cmd, 1, b"", b"HTTP 401 Unauthorized")
        if self.fail_code is not None:
            return subprocess.CompletedProcess(cmd, 1, b"", f"HTTP {self.fail_code} API error".encode())
        if args[:2] == ["--method", "PUT"]:
            self.put_count += 1
            remote = args[2].split("?", 1)[0].replace(f"repos/{REPO}/contents/", "", 1)
            payload_path = pathlib.Path(args[4])
            payload = json.loads(payload_path.read_text(encoding="utf-8"))
            data = base64.b64decode(payload["content"])
            blob = git_blob_bytes(data)
            self.files[remote], self.blobs[remote] = data, blob
            response = {"content": {"sha": blob}, "commit": {"sha": "fake-commit"}}
            return subprocess.CompletedProcess(cmd, 0, json.dumps(response).encode(), b"")
        raw = len(args) >= 3 and args[0] == "-H"
        path = args[-1]
        if path.startswith(f"repos/{REPO}/contents?ref="):
            root_items = [{"name": ROOT_DUPLICATE, "sha": self.root_blob},
                          {"name": "archive", "sha": "archive-tree"}, {"name": "j.txt", "sha": EXPECTED_J_BLOB}]
            if self.extra_root_entry:
                root_items.append({"name": self.extra_root_entry, "sha": "extra"})
            return subprocess.CompletedProcess(cmd, 0, json.dumps(root_items).encode(), b"")
        if path.startswith(f"repos/{REPO}/contents/j.txt?"):
            sha = "changed-j-blob" if self.change_j else EXPECTED_J_BLOB
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"sha": sha}).encode(), b"")
        if path.startswith(f"repos/{REPO}/git/trees/"):
            obj = {"truncated": self.tree_truncated, "tree": [{"path": p} for p in self.files]}
            return subprocess.CompletedProcess(cmd, 0, json.dumps(obj).encode(), b"")
        prefix = f"repos/{REPO}/contents/"
        if path.startswith(prefix):
            remote = path[len(prefix):].split("?", 1)[0]
            if remote.endswith(ROOT_DUPLICATE) and remote.startswith("archive/"):
                return subprocess.CompletedProcess(cmd, 0, json.dumps({"sha": self.archive_blob}).encode(), b"")
            if remote not in self.files:
                return subprocess.CompletedProcess(cmd, 1, b"", b"HTTP 404 Not Found")
            if raw:
                if self.raw_404_remaining:
                    self.raw_404_remaining -= 1
                    return subprocess.CompletedProcess(cmd, 1, b"", b"HTTP 404 Not Found")
                data = self.files[remote]
                if self.mismatch_readback:
                    data += b"bad"
                return subprocess.CompletedProcess(cmd, 0, data, b"")
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"sha": self.blobs[remote]}).encode(), b"")
        return subprocess.CompletedProcess(cmd, 1, b"", b"HTTP 404 Not Found")



def create_cp80_fixture(path: pathlib.Path, omit_column: tuple[str, str] | None = None) -> None:
    db = sqlite3.connect(path)
    try:
        for table, columns in CP80_COLUMNS.items():
            column_defs = []
            for name, declared_type in columns.items():
                if omit_column == (table, name):
                    continue
                definition = f'"{name}" {declared_type}'
                is_integer_rowid_pk = table in {"layout_manifest", "property_reference"} and \
                    name == ("singleton" if table == "layout_manifest" else "id")
                if name in CP80_NOT_NULL_COLUMNS[table] and not is_integer_rowid_pk:
                    definition += " NOT NULL"
                column_defs.append(definition)
            if table == "nested_relation":
                pk = "PRIMARY KEY(parent_field_ref,slot_offset)"
            elif table == "member_semantics":
                pk = "PRIMARY KEY(offset,scope)"
            elif table == "residual_extent_audit":
                pk = "PRIMARY KEY(field_class,slot_offset)"
            else:
                pk_col = next(iter(CP80_PRIMARY_KEY_POSITIONS[table]))
                pk = f'PRIMARY KEY("{pk_col}")'
            suffix = " WITHOUT ROWID" if table in CP80_WITHOUT_ROWID else ""
            db.execute(f'CREATE TABLE "{table}"({",".join(column_defs)},{pk}){suffix}')
        for name, (table, columns) in CP80_EXPECTED_INDEX_COLUMNS.items():
            defs = [f'"{col}" COLLATE NOCASE' if coll == "NOCASE" else f'"{col}"'
                    for col, coll in zip(columns, CP80_EXPECTED_INDEX_COLLATIONS[name])]
            db.execute(f'CREATE INDEX "{name}" ON "{table}"({",".join(defs)})')
        if omit_column is None:
            rows = {
                "layout_manifest": [(1, MODEL_SCHEMA, "cp37.sqlite", 1, "a"*64, "cp38.sqlite", 1,
                                     "b"*64, 1, 0, 1, 1, 1, 1,
                                     "PARTIAL_MEMBER_NAMING; RAW_UNKNOWN_FIELDS_PRESERVED")],
                "property_class_layout": [("IntProperty", 0x40, "0x40", 1, 0, 1, "fixture evidence")],
                "ffield_layout": [("0x1000", "CANONICAL", "FixtureField", "IntProperty", "0x2000", None,
                                   None, None, "0x3000", "0x4000", "0x0", 4, 0, "0x80", 0, 0,
                                   0x40, "0x40", "00"*0x30, "00000000", "00"*0x10, 0x10, 0x10,
                                   "COMPLETE", "sdk_field", "c"*64)],
                "property_reference": [(1, "0x1000", "FixtureField", "IntProperty", "0x2000", "FixtureOwner",
                                         "+0x70", "fixture_relation", "0x5000", "UCLASS", None, None, None,
                                         None, None, "RESOLVED", "VALIDATED", "OK", "{}")],
                "nested_relation": [("0x1000", "+0x70", "0x6000", "FixtureField", "IntProperty",
                                     "Inner", "IntProperty", "Inner", 1, "VALIDATED")],
                "member_semantics": [("+0x30", "FProperty", "ElementSize", "CONFIRMED", "fixture")],
                "residual_extent_audit": [("MapProperty", "+0x70", 1, 1, 0x80, "OPAQUE")],
            }
            for table, table_rows in rows.items():
                placeholders = ",".join("?" for _ in CP80_COLUMNS[table])
                db.executemany(f'INSERT INTO "{table}" VALUES({placeholders})', table_rows)
        db.commit()
    finally:
        db.close()


def sqlite_fixture_contract_tests(check) -> None:
    with __import__("tempfile").TemporaryDirectory(prefix="cp83_sqlite_fixture_") as td:
        valid_path = pathlib.Path(td) / "valid.sqlite"
        create_cp80_fixture(valid_path)
        before_hash = sha256_file(valid_path)
        uri = valid_path.resolve().as_uri() + "?mode=ro"
        db = sqlite3.connect(uri, uri=True)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        check(db.execute("PRAGMA query_only").fetchone()[0] == 1, "fixture read-only query_only enabled")
        check(db.execute("PRAGMA quick_check").fetchone()[0] == "ok", "fixture quick_check")
        detail = cp80_schema_and_data(
            db,
            expected_counts={"layout_manifest":1,"property_class_layout":1,"ffield_layout":1,
                             "property_reference":1,"nested_relation":1,"member_semantics":1,
                             "residual_extent_audit":1},
            expected_manifest_counts=(1,0,1,1,1,1),
        )
        check(detail["counts"]["ffield_layout"] == 1, "exact producer schema accepts known fixture")
        check(detail["indexes"]["idx_ffield_layout_class"]["columns"] == ["field_class","population"],
              "fixture composite index order")
        check(detail["indexes"]["idx_ffield_layout_name"]["collations"] == ["NOCASE"],
              "fixture NOCASE index collation")
        try:
            db.execute("INSERT INTO member_semantics VALUES('+0x99','test','x','x','x')")
            raise AssertionError("query_only permitted a write")
        except sqlite3.OperationalError:
            check(True, "query_only prevents fixture writes")
        db.close()
        check(sha256_file(valid_path) == before_hash, "read-only fixture remains byte-identical")

        malformed_path = pathlib.Path(td) / "missing_column.sqlite"
        create_cp80_fixture(malformed_path, omit_column=("ffield_layout", "source_metadata_json_sha256"))
        bad = sqlite3.connect(malformed_path.resolve().as_uri() + "?mode=ro", uri=True)
        bad.row_factory = sqlite3.Row
        bad.execute("PRAGMA query_only=ON")
        try:
            cp80_schema_and_data(bad)
            raise AssertionError("missing producer column accepted")
        except RuntimeError as exc:
            check("column order/name differs" in str(exc), "missing CP80 column rejected before reads")
        bad.close()

def run_self_tests() -> None:
    checks = 0
    def check(condition: bool, label: str) -> None:
        nonlocal checks
        require(condition, f"SELF_TEST_FAILED: {label}")
        checks += 1
    check(value_kind(None) == "NULL" and value_kind(False) == "BOOL", "JSON value types distinguish null/bool")
    check(value_kind(8) == "INTEGER" and value_kind("8") == "STRING", "JSON numeric string vs integer")
    validate_child_candidate_types({"element_size_candidate": 4, "flags_38_raw_candidate": "0x80", "offset_internal_candidate": 12}, "0x1000")
    check(True, "raw +0x38 candidate preserves string representation")
    validate_child_candidate_types({"element_size_candidate": None, "flags_38_raw_candidate": 128, "offset_internal_candidate": None}, "0x1001")
    check(True, "raw +0x38 candidate preserves integer and NULL representations")
    for invalid in (False, 1.5, [], {}):
        try:
            validate_child_candidate_types({"element_size_candidate": 4, "flags_38_raw_candidate": invalid, "offset_internal_candidate": 12}, "0x1002")
            raise AssertionError("unsupported raw +0x38 candidate type accepted")
        except RuntimeError as exc:
            check("unsupported raw scalar type" in str(exc), f"unsupported raw +0x38 candidate type {value_kind(invalid)} rejected")
    try:
        parse_json_line('{"a":1,"a":2}\n', 1)
        raise AssertionError("duplicate key accepted")
    except RuntimeError as exc:
        check("Duplicate JSON key" in str(exc), "duplicate JSON key rejected")
    try:
        parse_json_line('{"a":1}', 1)
        raise AssertionError("truncated JSONL accepted")
    except RuntimeError as exc:
        check("missing newline" in str(exc), "missing final newline rejected")
    try:
        parse_json_line('[1,2]\n', 1)
        raise AssertionError("non-object JSON row accepted")
    except RuntimeError as exc:
        check("not an object" in str(exc), "non-object JSON row rejected")
    check(len(CP80_COLUMNS["ffield_layout"]) == 26, "CP80 producer FField schema cardinality")
    check(len(CP39_MANIFEST_KEYS) == 17 and len(CP39_HEADER_KEYS) == 23 and len(CP39_CHILD_KEYS) == 10,
          "CP39 producer record key-set cardinality")
    sqlite_fixture_contract_tests(check)

    import tempfile
    saved_events = list(EVENTS)
    with contextlib.redirect_stdout(io.StringIO()):
      with tempfile.TemporaryDirectory(prefix="cp83_fakegh_") as td:
            file_path = pathlib.Path(td) / "report.txt"
            file_path.write_bytes(b"probe-report-bytes")
            remote = "archive/reports/probes/report.txt"

            fake_ok = FakeGitHub()
            state = repo_state("T_REPO_STATE_OK", runner=fake_ok.run)
            check(state["j_txt_blob"] == EXPECTED_J_BLOB and state["root_entries"] ==
                  sorted([ROOT_DUPLICATE, "archive", "j.txt"]), "repository root/j/tree invariants pass")

            fake_extra_root = FakeGitHub()
            fake_extra_root.extra_root_entry = "unexpected.txt"
            try:
                repo_state("T_EXTRA_ROOT_ENTRY", runner=fake_extra_root.run)
                raise AssertionError("unexpected root entry accepted")
            except RuntimeError as exc:
                check("repository root entries changed" in str(exc), "unexpected root entry rejected")

            fake_root_blob = FakeGitHub()
            fake_root_blob.root_blob = "wrong-root-blob"
            try:
                repo_state("T_ROOT_COPY_MISMATCH", runner=fake_root_blob.run)
                raise AssertionError("root CP77 blob mismatch accepted")
            except RuntimeError as exc:
                check("root CP77 duplicate changed" in str(exc), "root CP77 blob invariant enforced")

            fake_archived_blob = FakeGitHub()
            fake_archived_blob.archive_blob = "wrong-archive-blob"
            try:
                repo_state("T_ARCHIVE_COPY_MISMATCH", runner=fake_archived_blob.run)
                raise AssertionError("archived CP77 blob mismatch accepted")
            except RuntimeError as exc:
                check("root/archive CP77 copies differ" in str(exc), "CP77 root/archive equality enforced")

            fake = FakeGitHub()
            fake.raw_404_remaining = 1
            rec = archive_file(file_path, remote, "T_TRANSIENT", runner=fake.run)
            check(rec["blob"] == git_blob_bytes(file_path.read_bytes()) and fake.put_count == 1,
                  "expected 404 upload + transient readback 404 recovery")
            check(fake.files[remote] == file_path.read_bytes(), "uploaded bytes are exact")

            fake_same = FakeGitHub()
            fake_same.files[remote] = file_path.read_bytes()
            fake_same.blobs[remote] = git_blob_bytes(file_path.read_bytes())
            archive_file(file_path, remote, "T_IDENTICAL", runner=fake_same.run)
            check(fake_same.put_count == 0, "identical existing file is not re-uploaded")

            fake_conflict = FakeGitHub()
            fake_conflict.files[remote] = b"different"
            fake_conflict.blobs[remote] = git_blob_bytes(b"different")
            try:
                archive_file(file_path, remote, "T_CONFLICT", runner=fake_conflict.run)
                raise AssertionError("conflicting existing remote file accepted")
            except RuntimeError as exc:
                check("conflicting remote file" in str(exc), "conflicting remote file rejected")

            fake_auth = FakeGitHub()
            fake_auth.unauthorized = True
            try:
                repo_state("T_UNAUTH", runner=fake_auth.run)
                raise AssertionError("unauthenticated GitHub session accepted")
            except RuntimeError as exc:
                check("cannot read repository root" in str(exc), "unauthenticated GitHub request rejected")

            fake_perm404 = FakeGitHub()
            fake_perm404.raw_404_remaining = 99
            try:
                archive_file(file_path, remote, "T_PERMANENT_404", runner=fake_perm404.run)
                raise AssertionError("permanent readback 404 accepted")
            except RuntimeError as exc:
                check("remained 404" in str(exc), "permanent readback 404 rejected")

            fake_error = FakeGitHub()
            fake_error.fail_code = 500
            try:
                archive_file(file_path, remote, "T_HTTP500", runner=fake_error.run)
                raise AssertionError("HTTP 500 accepted as expected 404")
            except RuntimeError as exc:
                check("existence lookup failed unexpectedly" in str(exc), "non-404 API failure rejected")

            fake_bytes = FakeGitHub()
            fake_bytes.mismatch_readback = True
            try:
                archive_file(file_path, remote, "T_BYTE_MISMATCH", runner=fake_bytes.run)
                raise AssertionError("byte mismatch accepted")
            except RuntimeError as exc:
                check("byte-for-byte" in str(exc), "byte mismatch readback rejected")

            fake_root = FakeGitHub()
            fake_root.change_j = True
            try:
                repo_state("T_CHANGED_J", runner=fake_root.run)
                raise AssertionError("modified j.txt accepted")
            except RuntimeError as exc:
                check("j.txt blob changed" in str(exc), "j.txt invariant enforced")

            fake_tree = FakeGitHub()
            fake_tree.tree_truncated = True
            try:
                repo_state("T_TRUNCATED_TREE", runner=fake_tree.run)
                raise AssertionError("truncated tree accepted")
            except RuntimeError as exc:
                check("tree is truncated" in str(exc), "non-truncated tree invariant enforced")
    EVENTS[:] = saved_events
    emit(f"CP83_SELF_TESTS={checks}/{checks} PASS")


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only UFunction input contract reconnaissance")
    parser.add_argument("--self-test", action="store_true", help="run deterministic tests without user data")
    args = parser.parse_args()
    run_self_tests()
    if args.self_test:
        return 0
    try:
        run_scout()
        return 0
    except Exception as exc:
        emit("STAGE_3_RECON_STATUS=FAILED")
        emit(f"ERROR={type(exc).__name__}: {exc}")
        FAILURE_REPORT.write_text("\n".join([
            "SILVER PALACE UFUNCTION INPUT CONTRACT RECON CP83 — FAILURE REPORT",
            *EVENTS,
            "UFUNCTION_SEMANTIC_ANALYSIS=NOT_PERFORMED",
        ]) + "\n", encoding="utf-8", newline="\n")
        FAILURE_TERMINAL.write_text("\n".join([
            "SILVER PALACE UFUNCTION INPUT CONTRACT RECON CP83 — FAILURE TERMINAL",
            *EVENTS,
            "PROBE_STATUS=FAILED",
        ]) + "\n", encoding="utf-8", newline="\n")
        try:
            archive_file(FAILURE_REPORT, f"archive/reports/probes/{FAILURE_REPORT.name}", "FAILURE_REPORT")
            archive_file(FAILURE_TERMINAL, f"archive/reports/probes/{FAILURE_TERMINAL.name}", "FAILURE_TERMINAL")
            emit("GITHUB_FAILURE_EVIDENCE_ARCHIVE=SUCCESS")
        except Exception as archive_exc:
            emit(f"GITHUB_FAILURE_EVIDENCE_ARCHIVE=FAILED {type(archive_exc).__name__}: {archive_exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())