#!/usr/bin/env python3
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any

import build_detector
import core_reader
import reflection_engine
import universal_sdk_exporter
import universal_uenum_inventory
import uobject_fname_scanner
import uobject_registry_exporter

PROJECT_ROOT = Path(__file__).resolve().parents[4]
SOURCE_DIR = Path(__file__).resolve().parent
PROFILES_DIR = SOURCE_DIR / "build_profiles"
DEFAULT_DATA_ROOT = PROJECT_ROOT / "archive" / "data"
DEFAULT_REPORT_ROOT = PROJECT_ROOT / "archive" / "reports" / "probes"
LOCAL_ARCHIVE_ROOT = Path.home() / "SilverPalace_Core_SDK_Archive"
MAX_GITHUB_FILE_BYTES = 50 * 1024 * 1024
RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,80}$")
STAGE_CHOICES = ("U1", "U2", "U3", "U4", "U5", "U6_ENUM", "U6_SDK")
SOURCE_DEPENDENCIES = (
    "universal_core_sdk_explorer.py",
    "README.md",
    "core_reader.py",
    "build_detector.py",
    "uobject_fname_scanner.py",
    "uobject_registry_exporter.py",
    "reflection_engine.py",
    "universal_uenum_inventory.py",
    "universal_sdk_exporter.py",
    "stage5_sdk_export.py",
    "stage5_target_config.py",
    "build_profiles/1.0.0.31.json",
    "build_profiles/1.0.0.41.json",
    "build_profiles/README.md",
)
DOCUMENT_DEPENDENCIES = (
    "archive/docs/UNIVERSAL_CORE_SDK_EXPLORER_PLAN.md",
    "archive/docs/REPOSITORY_RULES.md",
    "archive/docs/DEVELOPMENT_RELIABILITY_PROTOCOL.md",
)


class ExplorerError(RuntimeError):
    pass


class StageRejected(ExplorerError):
    pass


def fail(message: str) -> None:
    raise ExplorerError(message)


def parse_key_values(lines: list[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in lines:
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key and key.replace("_", "").isalnum():
            result[key] = value.strip()
    return result


def require_value(values: dict[str, str], key: str, expected: str, stage: str) -> None:
    actual = values.get(key)
    if actual != expected:
        fail(f"{stage}_{key}_MISMATCH expected={expected!r} observed={actual!r}")


def require_zero(values: dict[str, str], key: str, stage: str) -> None:
    actual = values.get(key)
    try:
        number = int(actual or "")
    except ValueError:
        fail(f"{stage}_{key}_MISSING_OR_INVALID observed={actual!r}")
    if number != 0:
        fail(f"{stage}_{key}_NONZERO observed={number}")


def require_read_only_contract(values: dict[str, str], stage: str) -> None:
    if values.get("CORE_ACCESS") != "READ_ONLY_MMAP" and values.get("INPUTS_OPENED_READ_ONLY") != "YES":
        fail(f"{stage}_READ_ONLY_ACCESS_NOT_CONFIRMED")
    for key in (
        "PROCESS_ATTACHED",
        "LIVE_MEMORY_READ",
        "GAME_MEMORY_WRITTEN",
        "CORE_MODIFIED",
        "NEW_CORE_CAPTURE",
        "IDA_CHANGED",
        "SQLITE_OPENED",
    ):
        if key in values:
            require_value(values, key, "NO", stage)


def normalize_path(value: str | Path) -> str:
    return str(Path(value).expanduser().resolve())


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            block = handle.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def file_record(path: Path) -> dict[str, Any]:
    if not path.is_file():
        fail(f"EXPECTED_ARTIFACT_NOT_FOUND={path}")
    return {
        "path": str(path.resolve()),
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def write_lines(path: Path, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")


def stat_identity(path: Path) -> tuple[int, int, int, int, int]:
    info = path.stat()
    return (
        info.st_dev,
        info.st_ino,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def verify_stat_identity(path: Path, before: tuple[int, int, int, int, int]) -> None:
    after = stat_identity(path)
    if after != before:
        fail(f"CORE_FILE_IDENTITY_CHANGED before={before!r} after={after!r}")


def parse_case(raw: str) -> tuple[str, Path]:
    if "=" not in raw:
        fail(f"INVALID_CASE={raw!r}; expected VERSION=CORE_PATH")
    version, raw_path = raw.split("=", 1)
    version = version.strip()
    raw_path = raw_path.strip()
    if not version or not raw_path:
        fail(f"INVALID_CASE={raw!r}; expected non-empty VERSION and CORE_PATH")
    return version, Path(raw_path).expanduser()


def profile_for_version(profiles: list[dict[str, Any]], version: str) -> dict[str, Any]:
    matches = [
        item for item in profiles
        if item.get("content_build_version") == version
    ]
    if len(matches) != 1:
        fail(f"BUILD_PROFILE_NOT_UNIQUE version={version} matches={len(matches)}")
    return matches[0]


def validate_profile_input(profile: dict[str, Any], version: str) -> None:
    if profile.get("content_build_version") != version:
        fail(f"PROFILE_BUILD_VERSION_MISMATCH requested={version}")
    if profile.get("version_marker_policy") != "EXTERNAL_MARKER_REQUIRED":
        fail(f"PROFILE_VERSION_MARKER_POLICY_UNSUPPORTED version={version}")
    registry = profile.get("registry_dataset")
    if not isinstance(registry, dict):
        fail(f"PROFILE_REGISTRY_DATASET_MISSING version={version}")
    for key in ("path", "bytes", "sha256", "records", "objects", "null_items", "schema"):
        if key not in registry:
            fail(f"PROFILE_REGISTRY_FIELD_MISSING version={version} field={key}")
    if registry["schema"] != "uobject_registry_entry/v1":
        fail(f"PROFILE_REGISTRY_SCHEMA_UNSUPPORTED version={version}")


def assert_identity(
    stage: str,
    values: dict[str, str],
    profile: dict[str, Any],
    expected_slide: str | None,
) -> str:
    expected_version = str(profile["content_build_version"])
    expected_profile_id = str(profile["profile_id"])
    expected_uuid = str(profile["binary_identity"]["uuid"]).lower()
    require_value(values, "SELECTED_CONTENT_BUILD_VERSION", expected_version, stage)
    require_value(values, "SELECTED_PROFILE_ID", expected_profile_id, stage)
    observed_uuid = values.get("MAIN_EXECUTABLE_UUID", values.get("EXECUTABLE_UUID", "")).lower()
    if observed_uuid != expected_uuid:
        fail(f"{stage}_EXECUTABLE_UUID_MISMATCH expected={expected_uuid} observed={observed_uuid}")
    slide = values.get(
        "MAIN_EXECUTABLE_SLIDE",
        values.get("MAIN_EXECUTABLE_RUNTIME_SLIDE", values.get("RUNTIME_SLIDE")),
    )
    if not slide:
        fail(f"{stage}_RUNTIME_SLIDE_MISSING")
    if expected_slide is not None and slide.lower() != expected_slide.lower():
        fail(f"{stage}_RUNTIME_SLIDE_MISMATCH expected={expected_slide} observed={slide}")
    return slide


def assert_core_path(values: dict[str, str], core_path: Path, stage: str) -> None:
    observed = values.get("CORE_PATH")
    if observed is None:
        observed = values.get("UENUM_CORE_PATH")
    if observed is None or normalize_path(observed) != normalize_path(core_path):
        fail(f"{stage}_CORE_PATH_MISMATCH expected={normalize_path(core_path)} observed={observed!r}")


def require_file_hash(path: Path, expected_bytes: int, expected_sha: str, label: str) -> dict[str, Any]:
    record = file_record(path)
    if record["bytes"] != expected_bytes:
        fail(f"{label}_BYTES_MISMATCH expected={expected_bytes} observed={record['bytes']}")
    if record["sha256"].lower() != expected_sha.lower():
        fail(f"{label}_SHA256_MISMATCH expected={expected_sha} observed={record['sha256']}")
    return record


def compress_and_verify(source: Path, destination: Path) -> dict[str, Any]:
    if destination.exists():
        fail(f"REFUSING_TO_OVERWRITE={destination}")
    source_sha = sha256_file(source)
    source_bytes = source.stat().st_size
    with source.open("rb") as source_handle:
        with destination.open("xb") as raw_handle:
            with gzip.GzipFile(
                fileobj=raw_handle,
                mode="wb",
                filename="",
                compresslevel=1,
                mtime=0,
            ) as zipped:
                shutil.copyfileobj(source_handle, zipped, length=1024 * 1024)
    check = hashlib.sha256()
    read_bytes = 0
    with gzip.open(destination, "rb") as handle:
        while True:
            block = handle.read(1024 * 1024)
            if not block:
                break
            read_bytes += len(block)
            check.update(block)
    observed_sha = check.hexdigest()
    if read_bytes != source_bytes or observed_sha != source_sha:
        fail(
            f"GZIP_ROUNDTRIP_FAILED source={source} source_bytes={source_bytes} "
            f"observed_bytes={read_bytes} source_sha={source_sha} observed_sha={observed_sha}"
        )
    return {
        "source_bytes": source_bytes,
        "source_sha256": source_sha,
        "compressed": file_record(destination),
        "roundtrip": "PASS",
    }


def copy_verified(source: Path, destination: Path) -> dict[str, Any]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if source.stat().st_size == destination.stat().st_size and sha256_file(source) == sha256_file(destination):
            return file_record(destination)
        fail(f"LOCAL_ARCHIVE_CONFLICT={destination}")
    shutil.copy2(source, destination)
    source_record = file_record(source)
    destination_record = file_record(destination)
    if (
        source_record["bytes"] != destination_record["bytes"]
        or source_record["sha256"] != destination_record["sha256"]
    ):
        fail(f"LOCAL_ARCHIVE_READBACK_MISMATCH source={source} destination={destination}")
    return destination_record


def copy_project_dependencies(mirror_root: Path) -> list[dict[str, Any]]:
    copied: list[dict[str, Any]] = []
    relative_paths = [
        Path("archive/source/tools/core_sdk_explorer") / name
        for name in SOURCE_DEPENDENCIES
    ] + [Path(name) for name in DOCUMENT_DEPENDENCIES] + [
        Path("archive/docs/SILVER_PALACE_CORE_SDK_EXPLORER_WORKLOG.md")
    ]
    for relative in relative_paths:
        source = PROJECT_ROOT / relative
        if not source.is_file():
            fail(f"LOCAL_ARCHIVE_SOURCE_DEPENDENCY_MISSING={source}")
        destination = mirror_root / relative
        copied.append({
            "repo_path": str(relative),
            "mirror": str(destination),
            **copy_verified(source, destination),
        })
    return copied


def mirror_generated_tree(
    source_roots: list[Path],
    mirror_root: Path,
    excluded_repo_paths: set[str],
) -> list[dict[str, Any]]:
    copied: list[dict[str, Any]] = []
    for root in source_roots:
        if not root.exists():
            continue
        for source in sorted(root.rglob("*")):
            if not source.is_file():
                continue
            relative = source.relative_to(PROJECT_ROOT)
            if str(relative) in excluded_repo_paths:
                continue
            destination = mirror_root / relative
            copied.append({
                "repo_path": str(relative),
                "mirror": str(destination),
                **copy_verified(source, destination),
            })
    return copied


def archive_outputs(
    run_id: str,
    data_root: Path,
    report_root: Path,
    run_summary: list[dict[str, Any]],
) -> tuple[Path, Path, list[str]]:
    mirror_root = LOCAL_ARCHIVE_ROOT / f"U7_{run_id}"
    mirror_root.mkdir(parents=True, exist_ok=False)
    excluded: set[str] = set()
    raw_json_records: list[dict[str, Any]] = []

    for raw_json in sorted(data_root.rglob("*.json")) if data_root.exists() else []:
        relative = raw_json.relative_to(PROJECT_ROOT)
        mirror_path = mirror_root / relative
        mirror_record = copy_verified(raw_json, mirror_path)
        compressed_path = Path(str(raw_json) + ".gz")
        compressed_record = compress_and_verify(raw_json, compressed_path)
        raw_json_records.append({
            "repo_json_path": str(relative),
            "local_raw_path": str(mirror_path),
            "local_raw_bytes": mirror_record["bytes"],
            "local_raw_sha256": mirror_record["sha256"],
            "github_gzip_path": str(compressed_path.relative_to(PROJECT_ROOT)),
            "github_gzip_bytes": compressed_record["compressed"]["bytes"],
            "github_gzip_sha256": compressed_record["compressed"]["sha256"],
            "decompressed_sha256": compressed_record["source_sha256"],
            "decompressed_bytes": compressed_record["source_bytes"],
            "roundtrip": compressed_record["roundtrip"],
        })
        raw_json.unlink()
        excluded.add(str(relative))

    generated = mirror_generated_tree(
        [data_root, report_root],
        mirror_root,
        excluded,
    )
    dependencies = copy_project_dependencies(mirror_root)

    artifact_lines = [
        "SILVER PALACE CORE SDK EXPLORER — U7 ARTIFACT MANIFEST",
        "=======================================================",
        f"RUN_ID={run_id}",
        "U7_SDK_KIND=U6_RECONSTRUCTION_PREVIEW_NOT_FINAL_STAGE5_SDK",
        "STAGE5_SDK_EXPORT_AUTHORIZED=NO",
        f"LOCAL_ARCHIVE_ROOT={mirror_root}",
        f"LOCAL_ARCHIVE_DIRECTORY_CREATED=YES",
        "",
        "RAW JSON GZIP ARCHIVES",
    ]
    if raw_json_records:
        for record in raw_json_records:
            artifact_lines.extend([
                f"RAW_JSON_LOCAL={record['local_raw_path']}",
                f"RAW_JSON_BYTES={record['local_raw_bytes']}",
                f"RAW_JSON_SHA256={record['local_raw_sha256']}",
                f"GITHUB_GZIP={record['github_gzip_path']}",
                f"GITHUB_GZIP_BYTES={record['github_gzip_bytes']}",
                f"GITHUB_GZIP_SHA256={record['github_gzip_sha256']}",
                f"GZIP_DECOMPRESSED_SHA256={record['decompressed_sha256']}",
                f"GZIP_ROUNDTRIP={record['roundtrip']}",
                "",
            ])
    else:
        artifact_lines.append("RAW_JSON_GZIP_ARCHIVES=NONE")

    artifact_lines.extend(["", "GENERATED ARTIFACTS"])
    for item in generated:
        artifact_lines.append(
            f"ARTIFACT repo={item['repo_path']} bytes={item['bytes']} "
            f"sha256={item['sha256']} mirror={item['mirror']}"
        )
    artifact_lines.extend(["", "SOURCE AND DOCUMENT DEPENDENCIES"])
    for item in dependencies:
        artifact_lines.append(
            f"DEPENDENCY repo={item['repo_path']} bytes={item['bytes']} "
            f"sha256={item['sha256']} mirror={item['mirror']}"
        )

    for data_file in sorted(data_root.rglob("*")) if data_root.exists() else []:
        if data_file.is_file() and data_file.stat().st_size > MAX_GITHUB_FILE_BYTES:
            mirror_path = mirror_root / data_file.relative_to(PROJECT_ROOT)
            if not mirror_path.exists():
                copy_verified(data_file, mirror_path)
            artifact_lines.append(
                f"LOCAL_ONLY_OVERSIZE repo={data_file.relative_to(PROJECT_ROOT)} "
                f"bytes={data_file.stat().st_size} sha256={sha256_file(data_file)} "
                f"mirror={mirror_path}"
            )
            data_file.unlink()

    for checked_root in (data_root, report_root):
        for data_file in sorted(checked_root.rglob("*")) if checked_root.exists() else []:
            if data_file.is_file() and data_file.stat().st_size > MAX_GITHUB_FILE_BYTES:
                fail(f"GITHUB_ARTIFACT_OVER_50_MIB={data_file}")

    manifest_path = report_root / f"SilverPalace_Core_SDK_U7_{run_id}_Artifact_Manifest.txt"
    write_lines(manifest_path, artifact_lines)

    return mirror_root, manifest_path, [
        f"LOCAL_ARCHIVE_ROOT={mirror_root}",
        f"ARTIFACT_MANIFEST={manifest_path}",
        f"LOCAL_GENERATED_FILES={len(generated)}",
        f"LOCAL_DEPENDENCY_FILES={len(dependencies)}",
    ]


def run_u1(core_path: Path) -> tuple[list[str], dict[str, str]]:
    lines = core_reader.inspect_core(core_path)
    values = parse_key_values(lines)
    require_value(values, "STATUS", "PARSED", "U1")
    require_value(values, "FILE_TYPE", "4", "U1")
    require_value(values, "CPU_TYPE", "0x100000C", "U1")
    require_value(values, "ALL_IMAGE_INFOS_STATUS", "OK", "U1")
    require_value(values, "CORE_ACCESS", "READ_ONLY_MMAP", "U1")
    require_value(values, "CORE_MODIFIED", "NO", "U1")
    require_read_only_contract(values, "U1")
    require_value(values, "CORE_BYTES", str(Path(values["CORE_PATH"]).stat().st_size), "U1")
    return lines, values


def run_u2(core_path: Path, version: str, profiles_dir: Path) -> tuple[list[str], dict[str, str]]:
    lines, status = build_detector.inspect_core(core_path, profiles_dir, version)
    lines = lines + [f"U2_STATUS={status}"]
    values = parse_key_values(lines)
    require_value(values, "CONTENT_BUILD_VERSION_SOURCE", "CLI_SUPPLIED_NOT_READ_FROM_CORE", "U2")
    require_value(values, "PROFILE_SELECTION_AUTHORIZES_STAGE5_EXPORT", "NO", "U2")
    require_read_only_contract(values, "U2")
    return lines, values


def run_u3(core_path: Path, version: str, profiles_dir: Path) -> tuple[list[str], dict[str, str], dict[str, Any]]:
    lines, summary = uobject_fname_scanner.scan_core(core_path, version, profiles_dir)
    values = parse_key_values(lines)
    require_value(values, "U3_STATUS", "PASS", "U3")
    require_value(values, "FNAME_STATUS", "CONFIRMED", "U3")
    require_value(values, "UOBJECT_ARRAY_STATUS", "CONFIRMED", "U3")
    require_zero(values, "CORE_READ_FAILURES", "U3")
    require_read_only_contract(values, "U3")
    if summary.get("content_build_version") != version:
        fail(f"U3_SUMMARY_BUILD_VERSION_MISMATCH expected={version} observed={summary.get('content_build_version')}")
    return lines, values, summary


def run_u4(
    core_path: Path,
    version: str,
    profiles_dir: Path,
    profile: dict[str, Any],
    dataset_path: Path,
    report_path: Path,
) -> tuple[list[str], dict[str, str], Path]:
    registry = profile["registry_dataset"]
    golden_path = (PROJECT_ROOT / registry["path"]).resolve()
    require_file_hash(
        golden_path,
        int(registry["bytes"]),
        str(registry["sha256"]),
        "U4_GOLDEN_REGISTRY",
    )
    lines = uobject_registry_exporter.export_registry(
        core_path,
        version,
        profiles_dir,
        dataset_path,
        report_path,
        golden_path,
    )
    values = parse_key_values(lines)
    require_value(values, "RUN_STATUS", "COMPLETE", "U4")
    require_value(values, "U4_STATUS", "PASS", "U4")
    require_value(values, "DATASET_JSONL_READBACK", "PASS", "U4")
    require_value(values, "RECORD_COUNT_MATCH", "1", "U4")
    require_value(values, "DATASET_REUSED_GOLDEN", "1", "U4")
    require_value(values, "GOLDEN_DATASET_BYTE_MATCH", "1", "U4")
    require_zero(values, "ROW_ERROR_COUNT", "U4")
    require_zero(values, "PARTIAL_ROWS", "U4")
    require_zero(values, "CORE_READ_FAILURES", "U4")
    require_read_only_contract(values, "U4")
    require_value(values, "DATASET_SHA256", str(registry["sha256"]), "U4")
    require_value(values, "RECORDS_WRITTEN", str(registry["records"]), "U4")
    require_value(values, "SELECTED_PROFILE_ID", str(profile["profile_id"]), "U4")
    return lines, values, golden_path


def run_u5(
    core_path: Path,
    version: str,
    profiles_dir: Path,
    registry_path: Path,
    output_path: Path,
    report_path: Path,
) -> tuple[list[str], dict[str, str], Path]:
    lines, status_code = reflection_engine.export_reflection_catalog(
        core_path,
        version,
        registry_path,
        profiles_dir,
        output_path,
        report_path,
    )
    values = parse_key_values(lines)
    if status_code != 0:
        fail(f"U5_STATUS_CODE={status_code}")
    require_value(values, "CATALOG_JSONL_GZIP_READBACK", "PASS", "U5")
    require_value(values, "SEMANTIC_INTEGRITY", "PASS", "U5")
    require_value(values, "CATALOG_COMPLETENESS", "PASS", "U5")
    require_zero(values, "CATALOG_PARTIAL_ROWS", "U5")
    require_zero(values, "CORE_READ_FAILURES", "U5")
    require_read_only_contract(values, "U5")
    if values.get("CATALOG_SHA256") != sha256_file(output_path):
        fail("U5_CATALOG_SHA256_REPORT_READBACK_MISMATCH")
    require_value(values, "CATALOG_BYTES", str(output_path.stat().st_size), "U5")
    return lines, values, output_path


def run_u6_enum(
    core_path: Path,
    version: str,
    profiles_dir: Path,
    output_path: Path,
    report_path: Path,
) -> tuple[list[str], dict[str, str], Path]:
    lines = universal_uenum_inventory.export_inventory(
        core_path,
        version,
        profiles_dir,
        output_path,
        report_path,
    )
    values = parse_key_values(lines)
    require_value(values, "U6_UENUM_STATUS", "PASS", "U6_ENUM")
    require_value(values, "GZIP_JSONL_READBACK", "PASS", "U6_ENUM")
    require_value(values, "SEMANTIC_LIMITS_PRESERVED", "YES", "U6_ENUM")
    require_zero(values, "CORE_READ_FAILURES", "U6_ENUM")
    require_read_only_contract(values, "U6_ENUM")
    rows = int(values.get("UENUM_OBJECTS", "-1"))
    require_value(values, "INVENTORY_RECORDS", str(rows + 1), "U6_ENUM")
    require_value(values, "READBACK_UENUM_ROWS", str(rows), "U6_ENUM")
    require_value(values, "UNIQUE_REGISTRY_INDICES", str(rows), "U6_ENUM")
    require_value(values, "UNIQUE_OBJECT_ADDRESSES", str(rows), "U6_ENUM")
    require_value(values, "UNIQUE_ENUM_NAMES_CASEFOLD", str(rows), "U6_ENUM")
    require_value(values, "UENUM_OBJECT_HEADER_AND_ITEM_VERIFIED", f"{rows}/{rows}", "U6_ENUM")
    require_zero(values, "DUPLICATE_ENUM_NAME_ROWS", "U6_ENUM")
    try:
        int(values["READBACK_ENTRIES"])
        int(values["PAIR_ENTRIES_EXPORTED"])
    except (KeyError, ValueError):
        fail("U6_ENUM_PAIR_ENTRY_COUNTS_MISSING_OR_INVALID")
    require_value(values, "PAIR_ENTRIES_EXPORTED", values["READBACK_ENTRIES"], "U6_ENUM")
    if values.get("INVENTORY_SHA256") != sha256_file(output_path):
        fail("U6_ENUM_SHA256_REPORT_READBACK_MISMATCH")
    require_value(values, "INVENTORY_BYTES", str(output_path.stat().st_size), "U6_ENUM")
    return lines, values, output_path


def run_u6_sdk(
    version: str,
    catalog_path: Path,
    enum_path: Path,
    output_dir: Path,
) -> tuple[list[str], dict[str, str], dict[str, Path]]:
    lines = universal_sdk_exporter.export_sdk(
        version,
        catalog_path,
        enum_path,
        False,
        5,
        5,
        80,
        None,
        None,
        output_dir,
    )
    values = parse_key_values(lines)
    require_value(values, "SDK_OUTPUT_KIND", "U6_RECONSTRUCTION_TEST_NOT_FINAL_STAGE5_SDK", "U6_SDK")
    require_value(values, "U6_RUN_STATUS", "PASS", "U6_SDK")
    require_value(values, "JSON_SCHEMA_AND_POPULATION_READBACK", "PASS", "U6_SDK")
    require_value(values, "HEADER_READBACK", "PASS", "U6_SDK")
    require_value(values, "GENERATED_HEADER_COMPILER_VALIDATION", "NOT_RUN", "U6_SDK")
    require_value(values, "STAGE5_SDK_EXPORT_AUTHORIZED", "NO", "U6_SDK")
    require_zero(values, "UNRESOLVED_TYPE_DEPENDENCIES", "U6_SDK")
    require_zero(values, "UENUM_DUPLICATE_NAME_ROWS", "U6_SDK")
    require_zero(values, "UENUM_PAIR_ARRAY_INVALID_ROWS", "U6_SDK")
    require_read_only_contract(values, "U6_SDK")
    paths: dict[str, Path] = {}
    for key in ("HEADER_PATH", "JSON_PATH", "REPORT_PATH"):
        value = values.get(key)
        if not value:
            fail(f"U6_SDK_{key}_MISSING")
        paths[key] = Path(value)
        if not paths[key].is_file():
            fail(f"U6_SDK_ARTIFACT_MISSING={paths[key]}")
    if values.get("HEADER_SHA256") != sha256_file(paths["HEADER_PATH"]):
        fail("U6_SDK_HEADER_SHA256_READBACK_MISMATCH")
    if values.get("JSON_SHA256") != sha256_file(paths["JSON_PATH"]):
        fail("U6_SDK_JSON_SHA256_READBACK_MISMATCH")
    require_value(values, "HEADER_BYTES", str(paths["HEADER_PATH"].stat().st_size), "U6_SDK")
    require_value(values, "JSON_BYTES", str(paths["JSON_PATH"].stat().st_size), "U6_SDK")
    return lines, values, paths


def run_case(
    version: str,
    core_path: Path,
    run_id: str,
    profiles_dir: Path,
    data_root: Path,
    report_root: Path,
    only_stage: str | None,
    registry_input: Path | None,
    catalog_input: Path | None,
    enum_input: Path | None,
) -> dict[str, Any]:
    if not core_path.is_file():
        fail(f"CORE_NOT_FOUND={core_path}")
    before = stat_identity(core_path)
    data_dir = data_root / version
    report_dir = report_root / version
    data_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)
    record: dict[str, Any] = {
        "build_version": version,
        "core_path": normalize_path(core_path),
        "core_bytes": before[2],
        "core_mtime_ns": before[3],
        "status": "RUNNING",
        "stages": {},
        "artifacts": [],
    }

    def save_stage(stage: str, lines: list[str], values: dict[str, str], report_path: Path, stage_status: str = "PASS") -> None:
        if stage in ("U4", "U5", "U6_ENUM", "U6_SDK"):
            if not report_path.is_file():
                fail(f"{stage}_REPORT_NOT_FOUND={report_path}")
        else:
            write_lines(report_path, lines)
        record["stages"][stage] = {
            "status": stage_status,
            "report": str(report_path),
            "key_values": values,
        }
        record["artifacts"].append(file_record(report_path))

    try:
        profiles = build_detector.load_profiles(profiles_dir)
        profile = None
        matches = [item for item in profiles if item.get("content_build_version") == version]
        profile = matches[0] if len(matches) == 1 else None
        if profile is not None:
            validate_profile_input(profile, version)

        if only_stage in (None, "U1"):
            record["active_stage"] = "U1"
            lines, values = run_u1(core_path)
            save_stage("U1", lines, values, report_dir / f"U1_Core_Reader_{version}.txt")
            record.pop("active_stage", None)
        if only_stage == "U1":
            record["status"] = "PASS"
            verify_stat_identity(core_path, before)
            return record

        if only_stage in (None, "U2"):
            record["active_stage"] = "U2"
            lines, values = run_u2(core_path, version, profiles_dir)
            u2_status = values.get("U2_STATUS")
            u2_report = report_dir / f"U2_Build_Detector_{version}.txt"
            save_stage(
                "U2", lines, values, u2_report,
                "PASS" if u2_status == "SELECTED_WITH_EXTERNAL_VERSION" else "REJECTED",
            )
            if u2_status != "SELECTED_WITH_EXTERNAL_VERSION":
                raise StageRejected(
                    f"U2_PROFILE_REJECTED status={u2_status} reason={values.get('PROFILE_REASON')}"
                )
            if profile is None:
                raise StageRejected(f"U2_SELECTED_PROFILE_NOT_PRESENT_IN_PROFILE_DIRECTORY version={version}")
            slide = assert_identity("U2", values, profile, None)
            assert_core_path(values, core_path, "U2")
            require_value(values, "CORE_BYTES", str(before[2]), "U2")
            require_value(values, "CORE_MTIME_NS", str(before[3]), "U2")
            record.pop("active_stage", None)
            if only_stage == "U2":
                record["runtime_slide"] = slide
                record["status"] = "PASS"
                verify_stat_identity(core_path, before)
                return record
        else:
            slide = None

        if only_stage not in ("U1", "U2") and profile is None:
            record["active_stage"] = "PROFILE_PREFLIGHT"
            fail(f"BUILD_PROFILE_NOT_UNIQUE version={version}")

        if only_stage in (None, "U3"):
            record["active_stage"] = "U3"
            lines, values, summary = run_u3(core_path, version, profiles_dir)
            slide = assert_identity("U3", values, profile, slide)
            assert_core_path(values, core_path, "U3")
            require_value(values, "CORE_BYTES", str(before[2]), "U3")
            require_value(values, "CONTENT_BUILD_VERSION_SOURCE", "CLI_SUPPLIED_NOT_READ_FROM_CORE", "U3")
            save_stage("U3", lines, values, report_dir / f"U3_UObject_FName_Scanner_{version}.txt")
            record.pop("active_stage", None)
            if only_stage == "U3":
                record["runtime_slide"] = slide
                record["status"] = "PASS"
                verify_stat_identity(core_path, before)
                return record

        registry_path = None
        if only_stage in (None, "U4"):
            record["active_stage"] = "U4"
            golden = (PROJECT_ROOT / profile["registry_dataset"]["path"]).resolve()
            staging_path = data_dir / "staging" / f"U4_Registry_Recheck_{version}.jsonl.gz"
            u4_report = report_dir / f"U4_Registry_Recheck_{version}.txt"
            lines, values, registry_path = run_u4(
                core_path, version, profiles_dir, profile, staging_path, u4_report
            )
            slide = assert_identity("U4", values, profile, slide)
            assert_core_path(values, core_path, "U4")
            require_value(values, "CORE_BYTES", str(before[2]), "U4")
            require_value(values, "CORE_MTIME_NS", str(before[3]), "U4")
            if normalize_path(values.get("DATASET_PATH", "")) != normalize_path(golden):
                fail("U4_DID_NOT_REUSE_CANONICAL_GOLDEN_REGISTRY")
            save_stage("U4", lines, values, u4_report)
            record.pop("active_stage", None)
            record["artifacts"].append(file_record(golden))
            if only_stage == "U4":
                record["runtime_slide"] = slide
                record["status"] = "PASS"
                verify_stat_identity(core_path, before)
                return record
        else:
            registry_path = registry_input.expanduser() if registry_input else (
                PROJECT_ROOT / profile["registry_dataset"]["path"]
            ).resolve()

        if only_stage in (None, "U5"):
            record["active_stage"] = "U5"
            if registry_path is None:
                fail("U5_REGISTRY_INPUT_MISSING")
            catalog_path = data_dir / f"SilverPalace_Reflection_Catalog_U5_{version}.jsonl.gz"
            u5_report = report_dir / f"U5_Reflection_Catalog_{version}.txt"
            lines, values, catalog_path = run_u5(
                core_path, version, profiles_dir, registry_path, catalog_path, u5_report
            )
            slide = assert_identity("U5", values, profile, slide)
            assert_core_path(values, core_path, "U5")
            require_value(values, "CORE_BYTES", str(before[2]), "U5")
            require_value(values, "CORE_MTIME_NS", str(before[3]), "U5")
            require_value(values, "REGISTRY_PATH", normalize_path(registry_path), "U5")
            save_stage("U5", lines, values, u5_report)
            record.pop("active_stage", None)
            record["artifacts"].append(file_record(catalog_path))
            if only_stage == "U5":
                record["runtime_slide"] = slide
                record["status"] = "PASS"
                verify_stat_identity(core_path, before)
                return record
        else:
            catalog_path = catalog_input.expanduser() if catalog_input else None

        if only_stage in (None, "U6_ENUM"):
            record["active_stage"] = "U6_ENUM"
            enum_path = data_dir / f"SilverPalace_UEnum_Inventory_U6_{version}.jsonl.gz"
            enum_report = report_dir / f"U6_UEnum_Inventory_{version}.txt"
            lines, values, enum_path = run_u6_enum(
                core_path, version, profiles_dir, enum_path, enum_report
            )
            slide = assert_identity("U6_ENUM", values, profile, slide)
            assert_core_path(values, core_path, "U6_ENUM")
            require_value(values, "CORE_BYTES", str(before[2]), "U6_ENUM")
            require_value(values, "REGISTRY_SHA256", str(profile["registry_dataset"]["sha256"]), "U6_ENUM")
            save_stage("U6_ENUM", lines, values, enum_report)
            record.pop("active_stage", None)
            record["artifacts"].append(file_record(enum_path))
            if only_stage == "U6_ENUM":
                record["runtime_slide"] = slide
                record["status"] = "PASS"
                verify_stat_identity(core_path, before)
                return record
        else:
            enum_path = enum_input.expanduser() if enum_input else None

        if only_stage in (None, "U6_SDK"):
            record["active_stage"] = "U6_SDK"
            if catalog_path is None or enum_path is None:
                fail("U6_SDK_REQUIRES_CATALOG_AND_ENUM_INVENTORY")
            sdk_dir = data_dir / "U6_SDK_Preview"
            lines, values, sdk_paths = run_u6_sdk(
                version, catalog_path, enum_path, sdk_dir
            )
            require_value(values, "PROFILE_ID", str(profile["profile_id"]), "U6_SDK")
            require_value(values, "TARGET_BUILD", version, "U6_SDK")
            require_value(values, "EXECUTABLE_UUID", str(profile["binary_identity"]["uuid"]), "U6_SDK")
            sdk_slide = values.get("RUNTIME_SLIDE", "")
            if not sdk_slide:
                fail("U6_SDK_RUNTIME_SLIDE_MISSING")
            if slide is None:
                slide = sdk_slide
            elif sdk_slide.lower() != slide.lower():
                fail(f"U6_SDK_RUNTIME_SLIDE_MISMATCH expected={slide} observed={sdk_slide}")
            assert_core_path(values, core_path, "U6_SDK")
            require_value(values, "CORE_BYTES", str(before[2]), "U6_SDK")
            require_value(values, "CORE_MTIME_NS", str(before[3]), "U6_SDK")
            if normalize_path(values.get("U5_CATALOG_PATH", "")) != normalize_path(catalog_path):
                fail("U6_SDK_CATALOG_PATH_MISMATCH")
            if normalize_path(values.get("UENUM_INVENTORY_PATH", "")) != normalize_path(enum_path):
                fail("U6_SDK_UENUM_INVENTORY_PATH_MISMATCH")
            require_value(values, "U5_CATALOG_SHA256", sha256_file(catalog_path), "U6_SDK")
            require_value(values, "UENUM_INVENTORY_SHA256", sha256_file(enum_path), "U6_SDK")
            require_value(values, "REGISTRY_SHA256", str(profile["registry_dataset"]["sha256"]), "U6_SDK")
            save_stage("U6_SDK", lines, values, sdk_paths["REPORT_PATH"])
            for key, path in sdk_paths.items():
                record["artifacts"].append(file_record(path))
            record.pop("active_stage", None)
            record["sdk_summary"] = {
                "header": file_record(sdk_paths["HEADER_PATH"]),
                "json": file_record(sdk_paths["JSON_PATH"]),
                "report": file_record(sdk_paths["REPORT_PATH"]),
                "unresolved_dependencies": values["UNRESOLVED_TYPE_DEPENDENCIES"],
            }

        verify_stat_identity(core_path, before)
        record["runtime_slide"] = slide
        record["status"] = "PASS"
        record["stage_count"] = len(record["stages"])
        record["core_unchanged"] = True
        return record
    except Exception as exc:
        record["status"] = "FAILED"
        record["error"] = f"{type(exc).__name__}: {exc}"
        try:
            verify_stat_identity(core_path, before)
            record["core_unchanged"] = True
        except Exception as stat_exc:
            record["core_unchanged"] = False
            record["core_stat_error"] = str(stat_exc)
        active_stage = record.get("active_stage")
        if active_stage and active_stage not in record["stages"]:
            failure_path = report_dir / f"{active_stage}_Failure_{version}.txt"
            if not failure_path.exists():
                write_lines(failure_path, [
                    f"SILVER PALACE U7 {active_stage} FAILURE",
                    f"BUILD_VERSION={version}",
                    f"CORE_PATH={normalize_path(core_path)}",
                    f"ERROR={record['error']}",
                    "TRACEBACK:",
                    traceback.format_exc().rstrip(),
                    f"CORE_FILE_UNCHANGED={'YES' if record.get('core_unchanged') else 'NO'}",
                ])
            record["stages"][active_stage] = {
                "status": "FAILED",
                "report": str(failure_path),
                "error": record["error"],
            }
            record["failure_report"] = str(failure_path)
        record.pop("active_stage", None)
        return record


def validate_case_set(cases: list[tuple[str, Path]], regression: bool, only_stage: str | None) -> None:
    versions = [version for version, _ in cases]
    if len(set(versions)) != len(versions):
        fail("DUPLICATE_BUILD_VERSION_CASES")
    if regression:
        if only_stage is not None:
            fail("--regression cannot be combined with --only-stage")
        expected = {"1.0.0.31", "1.0.0.41"}
        if set(versions) != expected or len(versions) != 2:
            fail(f"REGRESSION_REQUIRES_EXACT_CASES={sorted(expected)} observed={versions}")
    if only_stage and len(cases) != 1:
        fail("--only-stage requires exactly one --case")


def u7_self_test() -> None:
    if parse_key_values(["A=1", "B=x=y", "not a key", "C=0"]) != {
        "A": "1", "B": "x=y", "C": "0"
    }:
        fail("U7_SELF_TEST_REPORT_PARSER_FAILED")
    if parse_case("1.0.0.31=~/sp.multikey.core") != (
        "1.0.0.31", Path("~/sp.multikey.core").expanduser()
    ):
        fail("U7_SELF_TEST_CASE_PARSER_FAILED")
    for invalid in ("", "1.0.0.31", "=~/core", "1.0.0.31="):
        try:
            parse_case(invalid)
        except ExplorerError:
            pass
        else:
            fail(f"U7_SELF_TEST_INVALID_CASE_ACCEPTED={invalid!r}")
    synthetic_profile = {
        "content_build_version": "1.0.0.31",
        "profile_id": "U7_SELF_TEST_PROFILE",
        "binary_identity": {"uuid": "149022eb5fdb350f8818f8ab7ae9daa0"},
    }
    synthetic_u2 = {
        "SELECTED_CONTENT_BUILD_VERSION": "1.0.0.31",
        "SELECTED_PROFILE_ID": "U7_SELF_TEST_PROFILE",
        "MAIN_EXECUTABLE_UUID": "149022eb5fdb350f8818f8ab7ae9daa0",
        "MAIN_EXECUTABLE_RUNTIME_SLIDE": "0x75C000",
    }
    if assert_identity("U2_SELF_TEST", synthetic_u2, synthetic_profile, None) != "0x75C000":
        fail("U7_SELF_TEST_U2_RUNTIME_SLIDE_FIELD_FAILED")
    try:
        validate_case_set(
            [("1.0.0.31", Path("/a")), ("1.0.0.31", Path("/b"))],
            False,
            None,
        )
    except ExplorerError:
        pass
    else:
        fail("U7_SELF_TEST_DUPLICATE_BUILD_NOT_REJECTED")
    try:
        validate_case_set(
            [("1.0.0.31", Path("/a"))],
            True,
            None,
        )
    except ExplorerError:
        pass
    else:
        fail("U7_SELF_TEST_INCOMPLETE_REGRESSION_NOT_REJECTED")
    print("U7_ORCHESTRATOR_REPORT_PARSER_SELF_TEST=PASS")
    print("U7_ORCHESTRATOR_CASE_PARSER_SELF_TEST=PASS")
    print("U7_ORCHESTRATOR_U2_RUNTIME_SLIDE_SELF_TEST=PASS")
    print("U7_ORCHESTRATOR_CASE_VALIDATION_SELF_TEST=PASS")


def run_all_self_tests() -> None:
    print("U7_SELF_TEST_SUITE=START")
    core_reader.self_test()
    build_detector.self_test()
    uobject_fname_scanner.self_test()
    uobject_registry_exporter.self_test()
    reflection_engine.self_test()
    universal_uenum_inventory.self_test()
    universal_sdk_exporter.self_test()
    u7_self_test()
    print("U7_SELF_TEST_SUITE=PASS")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Single read-only U1-U6 Silver Palace Core SDK Explorer pipeline"
    )
    parser.add_argument("--case", action="append", default=[], metavar="VERSION=CORE_PATH")
    parser.add_argument("--regression", action="store_true")
    parser.add_argument("--only-stage", choices=STAGE_CHOICES)
    parser.add_argument("--profiles-dir", type=Path, default=PROFILES_DIR)
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA_ROOT)
    parser.add_argument("--report-root", type=Path, default=DEFAULT_REPORT_ROOT)
    parser.add_argument("--run-id")
    parser.add_argument("--registry", type=Path)
    parser.add_argument("--catalog", type=Path)
    parser.add_argument("--enum-inventory", type=Path)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--skip-self-tests", action="store_true")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.self_test:
        run_all_self_tests()
        return 0
    if not args.case:
        parser.error("Pass one or more --case VERSION=CORE_PATH values, or use --self-test")

    try:
        cases = [parse_case(raw) for raw in args.case]
        validate_case_set(cases, args.regression, args.only_stage)
        run_id = args.run_id or datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
        if not RUN_ID_PATTERN.fullmatch(run_id):
            fail(f"INVALID_RUN_ID={run_id!r}")
        data_root = args.data_root.expanduser().resolve() / f"SilverPalace_Core_SDK_U7_{run_id}"
        report_root = args.report_root.expanduser().resolve() / f"SilverPalace_Core_SDK_U7_{run_id}"
        for root in (data_root, report_root):
            if root.exists():
                fail(f"REFUSING_TO_REUSE_RUN_DIRECTORY={root}")
            root.mkdir(parents=True, exist_ok=False)

        profiles_dir = args.profiles_dir.expanduser().resolve()
        self_test_status = "SKIPPED"
        if not args.skip_self_tests:
            run_all_self_tests()
            self_test_status = "PASS"

        records: list[dict[str, Any]] = []
        for version, core_path in cases:
            print(f"U7_CASE_START build={version} core={core_path}", flush=True)
            try:
                result = run_case(
                    version,
                    core_path,
                    run_id,
                    profiles_dir,
                    data_root,
                    report_root,
                    args.only_stage,
                    args.registry,
                    args.catalog,
                    args.enum_inventory,
                )
                records.append(result)
                print(
                    f"U7_CASE_STATUS build={version} status={result['status']} "
                    f"stages={result.get('stage_count', len(result['stages']))}",
                    flush=True,
                )
            except Exception as exc:
                records.append({
                    "build_version": version,
                    "core_path": normalize_path(core_path),
                    "status": "FAILED",
                    "error": f"{type(exc).__name__}: {exc}",
                    "stages": {},
                })
                print(f"U7_CASE_FAILED build={version} error={type(exc).__name__}: {exc}", file=sys.stderr, flush=True)

        passed = sum(1 for item in records if item["status"] == "PASS")
        pipeline_pass = passed == len(cases)
        report_lines = [
            "SILVER PALACE UNIVERSAL CORE SDK EXPLORER — U7 AGGREGATE",
            "========================================================",
            f"RUN_LOCAL_TIME={datetime.now().astimezone().isoformat(timespec='seconds')}",
            f"RUN_ID={run_id}",
            f"PIPELINE_MODE={'REGRESSION' if args.regression else ('SINGLE_STAGE' if args.only_stage else 'FULL_PIPELINE')}",
            f"ONLY_STAGE={args.only_stage or 'NONE'}",
            f"CASE_COUNT={len(cases)}",
            f"CASE_PASS_COUNT={passed}",
            f"CASE_FAIL_COUNT={len(cases) - passed}",
            f"U7_PIPELINE_STATUS={'PASS' if pipeline_pass else 'FAILED'}",
            f"SELF_TEST_SUITE_STATUS={self_test_status}",
            "U7_SDK_STAGE=U6_RECONSTRUCTION_PREVIEW",
            "GENERATED_HEADER_COMPILER_VALIDATION=NOT_RUN",
            "STAGE5_SDK_EXPORT_AUTHORIZED=NO",
            "CORE_ACCESS=READ_ONLY_MMAP",
            "PROCESS_ATTACHED=NO",
            "LIVE_MEMORY_READ=NO",
            "GAME_MEMORY_WRITTEN=NO",
            "CORE_MODIFIED=NO",
            "NEW_CORE_CAPTURE=NO",
            "IDA_CHANGED=NO",
            "SQLITE_OPENED=NO",
            "ACTIVE_PROFILE_CHANGED=NO",
            "CORE_FILE_METADATA_UNCHANGED=" + (
                "YES" if all(item.get("core_unchanged", True) for item in records) else "NO"
            ),
            "",
            "CASE RESULTS",
        ]
        for item in records:
            report_lines.extend([
                f"CASE build={item['build_version']} status={item['status']} "
                f"core={item.get('core_path', 'UNKNOWN')} slide={item.get('runtime_slide', 'UNKNOWN')}",
            ])
            if item.get("error"):
                report_lines.append(f"CASE_ERROR={item['build_version']} {item['error']}")
            if item.get("failure_report"):
                report_lines.append(f"CASE_FAILURE_REPORT={item['build_version']} {item['failure_report']}")
            for stage, detail in item.get("stages", {}).items():
                report_lines.append(
                    f"STAGE build={item['build_version']} name={stage} status={detail['status']} "
                    f"report={detail['report']}"
                )
            if item.get("sdk_summary"):
                report_lines.append(
                    f"SDK_PREVIEW build={item['build_version']} "
                    f"header_sha256={item['sdk_summary']['header']['sha256']} "
                    f"json_sha256={item['sdk_summary']['json']['sha256']} "
                    f"unresolved_dependencies={item['sdk_summary']['unresolved_dependencies']}"
                )

        aggregate_path = report_root / f"SilverPalace_Core_SDK_U7_{run_id}_Aggregate.txt"
        mirror_root, manifest_path, archive_lines = archive_outputs(
            run_id,
            data_root,
            report_root,
            records,
        )
        final_lines = report_lines + [
            "",
            "ARCHIVE",
            *archive_lines,
            "LOCAL_ARCHIVE_READBACK=PASS",
            "GITHUB_ARCHIVE_STATUS=PENDING_USER_GIT_PUSH",
            "INDIVIDUAL_GITHUB_FILE_LIMIT_BYTES=52428800",
            "",
            "KNOWN LIMITATIONS",
            "U6 output is a reconstruction preview, not final Stage 5 SDK.",
            "C++ identifier collisions remain recorded; namespace/suffix policy is not implemented.",
            "Generated header compiler validation was not run.",
            "Unknown UEnum/UFunction/property semantics remain raw or candidate as in U6.",
            "STAGE5_SDK_EXPORT_AUTHORIZED=NO",
            f"U7_PIPELINE_STATUS={'PASS' if pipeline_pass else 'FAILED'}",
        ]
        write_lines(aggregate_path, final_lines)

        # The aggregate is recorded in the manifest and both files are verified in the local mirror.
        aggregate_record = file_record(aggregate_path)
        mirror_aggregate = mirror_root / aggregate_path.relative_to(PROJECT_ROOT)
        copy_verified(aggregate_path, mirror_aggregate)

        manifest_record_before = file_record(manifest_path)
        mirror_manifest = mirror_root / manifest_path.relative_to(PROJECT_ROOT)
        copy_verified(manifest_path, mirror_manifest)
        require_file_hash(
            mirror_manifest,
            manifest_record_before["bytes"],
            manifest_record_before["sha256"],
            "U7_LOCAL_MANIFEST_BEFORE_UPDATE",
        )
        with manifest_path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(
                f"AGGREGATE_REPORT repo={aggregate_path.relative_to(PROJECT_ROOT)} "
                f"bytes={aggregate_record['bytes']} sha256={aggregate_record['sha256']} "
                f"mirror={mirror_aggregate}\n"
            )
        shutil.copy2(manifest_path, mirror_manifest)
        manifest_record_after = file_record(manifest_path)
        mirror_manifest_record = file_record(mirror_manifest)
        if (
            manifest_record_after["bytes"] != mirror_manifest_record["bytes"]
            or manifest_record_after["sha256"] != mirror_manifest_record["sha256"]
        ):
            fail("U7_LOCAL_MANIFEST_FINAL_READBACK_MISMATCH")

        print("\n".join(final_lines), flush=True)
        print(f"U7_OUTPUT_DATA_ROOT={data_root}")
        print(f"U7_OUTPUT_REPORT_ROOT={report_root}")
        print(f"U7_AGGREGATE_REPORT={aggregate_path}")
        print(f"U7_ARTIFACT_MANIFEST={manifest_path}")
        print(f"U7_LOCAL_ARCHIVE_ROOT={mirror_root}")
        return 0 if pipeline_pass else 2
    except Exception as exc:
        print(f"U7_FATAL={type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
