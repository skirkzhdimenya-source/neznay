#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

from core_reader import CoreFile

PROJECT_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_PROFILES_DIR = Path(__file__).resolve().parent / "build_profiles"
REPORT_DIR = PROJECT_ROOT / "archive" / "reports" / "probes"
MAIN_IMAGE_BASENAME = "SilverPalaceClient"
PROFILE_SCHEMA_VERSION = 1
VERSION_PATTERN = re.compile(r"^\d+(?:\.\d+){2,3}$")


class BuildDetectionError(ValueError):
    pass


def fail(message: str) -> None:
    raise BuildDetectionError(message)


def parse_integer(value: Any, label: str) -> int:
    if isinstance(value, bool):
        fail(f"{label} must be an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value, 0)
        except ValueError:
            pass
    fail(f"{label} must be an integer or base-prefixed integer string")


def validate_profile(profile: Any, source: Path) -> dict[str, Any]:
    if not isinstance(profile, dict):
        fail(f"Profile root must be an object: {source}")
    if profile.get("schema_version") != PROFILE_SCHEMA_VERSION:
        fail(f"Unsupported profile schema in {source}")
    profile_id = profile.get("profile_id")
    build_version = profile.get("content_build_version")
    identity = profile.get("binary_identity")
    if not isinstance(profile_id, str) or not profile_id.strip():
        fail(f"Missing profile_id in {source}")
    if not isinstance(build_version, str) or not VERSION_PATTERN.fullmatch(build_version):
        fail(f"Invalid content_build_version in {source}")
    if profile.get("version_marker_policy") != "EXTERNAL_MARKER_REQUIRED":
        fail(f"Profile must require an external content-version marker: {source}")
    if not isinstance(profile.get("application_id"), str) or not profile["application_id"].strip():
        fail(f"Missing application_id in {source}")
    if not isinstance(identity, dict):
        fail(f"Missing binary_identity object in {source}")

    required = (
        "executable_basename",
        "uuid",
        "cpu_type",
        "file_type",
        "preferred_text_base",
    )
    missing = [key for key in required if key not in identity]
    if missing:
        fail(f"Missing binary identity fields in {source}: {','.join(missing)}")
    if not isinstance(identity["executable_basename"], str) or not identity["executable_basename"]:
        fail(f"Invalid executable_basename in {source}")
    uuid = identity["uuid"]
    if not isinstance(uuid, str) or not re.fullmatch(r"[0-9a-fA-F]{32}", uuid):
        fail(f"Invalid Mach-O UUID in {source}")
    parse_integer(identity["cpu_type"], f"{source}:cpu_type")
    parse_integer(identity["file_type"], f"{source}:file_type")
    parse_integer(identity["preferred_text_base"], f"{source}:preferred_text_base")
    path_suffix = identity.get("path_suffix")
    if path_suffix is not None and (not isinstance(path_suffix, str) or not path_suffix.startswith("/")):
        fail(f"Invalid path_suffix in {source}")

    return profile


def load_profiles(directory: Path) -> list[dict[str, Any]]:
    if not directory.is_dir():
        fail(f"Profile directory does not exist: {directory}")
    paths = sorted(directory.glob("*.json"))
    if not paths:
        fail(f"No JSON build profiles found in {directory}")

    profiles: list[dict[str, Any]] = []
    ids: set[str] = set()
    versions: set[str] = set()
    for path in paths:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            fail(f"Cannot load profile {path}: {type(exc).__name__}: {exc}")
        profile = validate_profile(raw, path)
        if profile["profile_id"] in ids:
            fail(f"Duplicate profile_id: {profile['profile_id']}")
        if profile["content_build_version"] in versions:
            fail(f"Duplicate content_build_version: {profile['content_build_version']}")
        ids.add(profile["profile_id"])
        versions.add(profile["content_build_version"])
        profile["_source_path"] = str(path)
        profiles.append(profile)
    return profiles


def profile_match_details(
    image: dict[str, Any],
    profile: dict[str, Any],
) -> dict[str, bool]:
    identity = profile["binary_identity"]
    path = image.get("path") or ""
    path_suffix = identity.get("path_suffix")
    return {
        "executable_basename": Path(path).name == identity["executable_basename"],
        "uuid": str(image.get("uuid", "")).lower() == identity["uuid"].lower(),
        "cpu_type": image.get("cpu") == parse_integer(identity["cpu_type"], "cpu_type"),
        "file_type": image.get("filetype") == parse_integer(identity["file_type"], "file_type"),
        "preferred_text_base": image.get("preferred_text_base") == parse_integer(
            identity["preferred_text_base"], "preferred_text_base"
        ),
        "path_suffix": not path_suffix or path.endswith(path_suffix),
        "identity_status": image.get("identity_status") == "PASS",
    }


def image_matches_profile(image: dict[str, Any], profile: dict[str, Any]) -> bool:
    return all(profile_match_details(image, profile).values())


def resolve_profile(
    profiles: list[dict[str, Any]],
    image: dict[str, Any],
    requested_version: str | None,
) -> dict[str, Any]:
    binary_candidates = [
        profile for profile in profiles if image_matches_profile(image, profile)
    ]

    if requested_version is None:
        if not binary_candidates:
            return {
                "status": "UNKNOWN_BINARY_IDENTITY",
                "selected": None,
                "binary_candidates": [],
                "reason": "No profile matches the embedded executable identity.",
            }
        return {
            "status": "CONTENT_VERSION_REQUIRED",
            "selected": None,
            "binary_candidates": binary_candidates,
            "reason": (
                "The executable identity matches a binary family, but the core "
                "does not distinguish its content patch version."
            ),
        }

    if not VERSION_PATTERN.fullmatch(requested_version):
        return {
            "status": "INVALID_EXTERNAL_BUILD_VERSION",
            "selected": None,
            "binary_candidates": binary_candidates,
            "reason": "The supplied content build version has an invalid format.",
        }

    requested_profiles = [
        profile for profile in profiles
        if profile["content_build_version"] == requested_version
    ]
    if not requested_profiles:
        return {
            "status": "UNKNOWN_CONTENT_BUILD",
            "selected": None,
            "binary_candidates": binary_candidates,
            "reason": f"No profile is registered for content build {requested_version}.",
        }
    if len(requested_profiles) != 1:
        return {
            "status": "AMBIGUOUS_PROFILE",
            "selected": None,
            "binary_candidates": binary_candidates,
            "reason": (
                f"More than one profile is registered for content build "
                f"{requested_version}."
            ),
        }

    selected_profile = requested_profiles[0]
    if not image_matches_profile(image, selected_profile):
        return {
            "status": "PROFILE_BINARY_MISMATCH",
            "selected": None,
            "binary_candidates": binary_candidates,
            "reason": (
                f"Profile {requested_version} exists, but its executable identity "
                "does not match this core."
            ),
        }

    return {
        "status": "SELECTED_WITH_EXTERNAL_VERSION",
        "selected": selected_profile,
        "binary_candidates": binary_candidates,
        "reason": (
            "Executable identity matches and the caller supplied a registered "
            "content build version. The version value was not read from the core."
        ),
    }


def find_main_image(core: CoreFile) -> dict[str, Any]:
    candidates = [
        image for image in core.embedded_images
        if Path(image.get("path") or "").name == MAIN_IMAGE_BASENAME
    ]
    if len(candidates) != 1:
        fail(
            f"Expected exactly one {MAIN_IMAGE_BASENAME} embedded image, "
            f"found {len(candidates)}"
        )
    image = candidates[0]
    if image.get("identity_status") != "PASS":
        fail(f"Main executable identity is unresolved: {image.get('error', 'unknown error')}")
    if image.get("header_mapping_status") != "FILE_BACKED":
        fail("Main executable header is not uniquely file-backed")
    return image


def build_report(
    core_path: Path,
    core: CoreFile,
    image: dict[str, Any],
    profiles: list[dict[str, Any]],
    resolution: dict[str, Any],
    requested_version: str | None,
) -> list[str]:
    selected = resolution["selected"]
    lines = [
        "SILVER PALACE UNIVERSAL BUILD DETECTOR — U2",
        "============================================",
        f"RUN_LOCAL_TIME={time.strftime('%Y-%m-%d %H:%M:%S %z')}",
        f"CORE_PATH={core_path}",
        f"CORE_BYTES={core.file_size}",
        f"CORE_MTIME_NS={core.initial_stat.st_mtime_ns if core.initial_stat else 0}",
        f"CORE_CPU_TYPE=0x{core.parsed['header']['cpu']:X}",
        f"CORE_FILE_TYPE={core.parsed['header']['filetype']}",
        f"ALL_IMAGE_INFOS_STATUS={core.image_infos['status']}",
        f"ALL_IMAGE_INFOS_COUNT={core.image_infos.get('image_count', 0)}",
        f"MAIN_EXECUTABLE_PATH={image['path']}",
        f"MAIN_EXECUTABLE_BASENAME={Path(image['path']).name}",
        f"MAIN_EXECUTABLE_UUID={image['uuid']}",
        f"MAIN_EXECUTABLE_CPU_TYPE=0x{image['cpu']:X}",
        f"MAIN_EXECUTABLE_FILE_TYPE={image['filetype']}",
        f"MAIN_EXECUTABLE_PREFERRED_TEXT_BASE=0x{image['preferred_text_base']:X}",
        f"MAIN_EXECUTABLE_RUNTIME_TEXT_BASE=0x{image['runtime_text_base']:X}",
        f"MAIN_EXECUTABLE_RUNTIME_SLIDE=0x{image['slide']:X}",
        f"BINARY_IDENTITY_STATUS=PASS",
        f"REGISTERED_PROFILE_COUNT={len(profiles)}",
        f"BINARY_PROFILE_CANDIDATE_COUNT={len(resolution['binary_candidates'])}",
        f"CONTENT_BUILD_VERSION_INPUT={requested_version or 'NONE'}",
        f"CONTENT_BUILD_VERSION_SOURCE={'CLI_SUPPLIED_NOT_READ_FROM_CORE' if requested_version else 'NONE'}",
        f"PROFILE_STATUS={resolution['status']}",
        f"PROFILE_REASON={resolution['reason']}",
    ]
    for candidate in resolution["binary_candidates"]:
        lines.append(
            f"PROFILE_CANDIDATE id={candidate['profile_id']} "
            f"content_build={candidate['content_build_version']}"
        )
    for candidate in profiles:
        details = profile_match_details(image, candidate)
        failed = [key for key, matched in details.items() if not matched]
        lines.append(
            f"PROFILE_MATCH id={candidate['profile_id']} "
            f"content_build={candidate['content_build_version']} "
            f"matches={'YES' if not failed else 'NO'} "
            f"failed_fields={','.join(failed) if failed else 'NONE'}"
        )
    if selected is not None:
        lines.extend([
            f"SELECTED_PROFILE_ID={selected['profile_id']}",
            f"SELECTED_CONTENT_BUILD_VERSION={selected['content_build_version']}",
            f"SELECTED_PROFILE_SOURCE={selected['_source_path']}",
            "PROFILE_SELECTION_AUTHORIZES_U3_HINTS=YES",
            "PROFILE_SELECTION_AUTHORIZES_STAGE5_EXPORT=NO",
        ])
    else:
        lines.extend([
            "SELECTED_PROFILE_ID=NONE",
            "PROFILE_SELECTION_AUTHORIZES_U3_HINTS=NO",
            "PROFILE_SELECTION_AUTHORIZES_STAGE5_EXPORT=NO",
        ])
    lines.extend([
        "CORE_ACCESS=READ_ONLY_MMAP",
        "PROCESS_ATTACHED=NO",
        "LIVE_MEMORY_READ=NO",
        "GAME_MEMORY_WRITTEN=NO",
        "CORE_MODIFIED=NO",
    ])
    return lines


def _synthetic_profile(version: str, uuid: str = "149022eb5fdb350f8818f8ab7ae9daa0") -> dict[str, Any]:
    return {
        "schema_version": 1,
        "profile_id": f"test-{version}",
        "content_build_version": version,
        "binary_identity": {
            "executable_basename": "SilverPalaceClient",
            "uuid": uuid,
            "cpu_type": 0x0100000C,
            "file_type": 2,
            "preferred_text_base": 0x100000000,
        },
    }


def self_test() -> None:
    real_profiles = load_profiles(DEFAULT_PROFILES_DIR)
    real_by_version = {
        profile["content_build_version"]: profile for profile in real_profiles
    }
    for required_version in ("1.0.0.31", "1.0.0.41"):
        if required_version not in real_by_version:
            fail(f"SELF_TEST_REAL_PROFILE_MISSING_{required_version.replace('.', '_')}")
        cpu_type = parse_integer(
            real_by_version[required_version]["binary_identity"]["cpu_type"],
            "cpu_type",
        )
        if cpu_type != 0x0100000C:
            fail(f"SELF_TEST_REAL_PROFILE_ARM64_CPU_TYPE_FAILED_{required_version}")

    real_image = {
        "path": "/Applications/com.elementagames.silverpalace.apple.app/SilverPalaceClient",
        "uuid": "149022eb5fdb350f8818f8ab7ae9daa0",
        "cpu": 0x0100000C,
        "filetype": 2,
        "preferred_text_base": 0x100000000,
        "identity_status": "PASS",
    }
    for required_version in ("1.0.0.31", "1.0.0.41"):
        if not image_matches_profile(real_image, real_by_version[required_version]):
            details = profile_match_details(real_image, real_by_version[required_version])
            failed = ",".join(key for key, matched in details.items() if not matched)
            fail(f"SELF_TEST_REAL_PROFILE_MATCH_FAILED_{required_version}: {failed}")

    real_selection_31 = resolve_profile(real_profiles, real_image, "1.0.0.31")
    real_selection_41 = resolve_profile(real_profiles, real_image, "1.0.0.41")
    if (
        real_selection_31["status"] != "SELECTED_WITH_EXTERNAL_VERSION"
        or real_selection_31["selected"]["profile_id"] != real_by_version["1.0.0.31"]["profile_id"]
    ):
        fail("SELF_TEST_REAL_PROFILE_SELECTION_31_FAILED")
    if (
        real_selection_41["status"] != "SELECTED_WITH_EXTERNAL_VERSION"
        or real_selection_41["selected"]["profile_id"] != real_by_version["1.0.0.41"]["profile_id"]
    ):
        fail("SELF_TEST_REAL_PROFILE_SELECTION_41_FAILED")

    profile_31 = _synthetic_profile("1.0.0.31")
    profile_41 = _synthetic_profile("1.0.0.41")
    profiles = [profile_31, profile_41]
    image = {
        "path": "/Applications/com.elementagames.silverpalace.apple.app/SilverPalaceClient",
        "uuid": "149022eb5fdb350f8818f8ab7ae9daa0",
        "cpu": 0x0100000C,
        "filetype": 2,
        "preferred_text_base": 0x100000000,
        "identity_status": "PASS",
    }

    ambiguous = resolve_profile(profiles, image, None)
    if ambiguous["status"] != "CONTENT_VERSION_REQUIRED" or ambiguous["selected"] is not None:
        fail("SELF_TEST_SAME_BINARY_REQUIRES_CONTENT_VERSION_FAILED")
    if len(ambiguous["binary_candidates"]) != 2:
        fail("SELF_TEST_SHARED_BINARY_CANDIDATE_COUNT_FAILED")

    selected_31 = resolve_profile(profiles, image, "1.0.0.31")
    if (
        selected_31["status"] != "SELECTED_WITH_EXTERNAL_VERSION"
        or selected_31["selected"]["profile_id"] != profile_31["profile_id"]
    ):
        fail("SELF_TEST_EXPLICIT_31_PROFILE_SELECTION_FAILED")

    selected_41 = resolve_profile(profiles, image, "1.0.0.41")
    if (
        selected_41["status"] != "SELECTED_WITH_EXTERNAL_VERSION"
        or selected_41["selected"]["profile_id"] != profile_41["profile_id"]
    ):
        fail("SELF_TEST_EXPLICIT_41_PROFILE_SELECTION_FAILED")

    unknown = resolve_profile(profiles, image, "1.0.0.44")
    if unknown["status"] != "UNKNOWN_CONTENT_BUILD" or unknown["selected"] is not None:
        fail("SELF_TEST_UNKNOWN_CONTENT_BUILD_REJECTED_FAILED")

    invalid_version = resolve_profile(profiles, image, "not-a-version")
    if (
        invalid_version["status"] != "INVALID_EXTERNAL_BUILD_VERSION"
        or invalid_version["selected"] is not None
    ):
        fail("SELF_TEST_INVALID_CONTENT_VERSION_REJECTED_FAILED")

    wrong_binary = dict(image)
    wrong_binary["uuid"] = "00000000000000000000000000000000"
    mismatch = resolve_profile(profiles, wrong_binary, "1.0.0.41")
    if mismatch["status"] != "PROFILE_BINARY_MISMATCH" or mismatch["selected"] is not None:
        fail("SELF_TEST_PROFILE_BINARY_MISMATCH_REJECTED_FAILED")

    unknown_binary = resolve_profile(profiles, wrong_binary, None)
    if unknown_binary["status"] != "UNKNOWN_BINARY_IDENTITY" or unknown_binary["selected"] is not None:
        fail("SELF_TEST_UNKNOWN_BINARY_REJECTED_FAILED")

    duplicate_version = dict(profile_41)
    duplicate_version["profile_id"] = "duplicate-test-profile"
    duplicate = resolve_profile([profile_31, profile_41, duplicate_version], image, "1.0.0.41")
    if duplicate["status"] != "AMBIGUOUS_PROFILE" or duplicate["selected"] is not None:
        fail("SELF_TEST_AMBIGUOUS_PROFILE_REJECTED_FAILED")

    print("BUILD_DETECTOR_REAL_PROFILE_DATA_SELF_TEST=PASS")
    print("BUILD_DETECTOR_REAL_PROFILE_SELECTION_SELF_TEST=PASS")
    print("BUILD_DETECTOR_BINARY_IDENTITY_SELF_TEST=PASS")
    print("BUILD_DETECTOR_SAME_BINARY_AMBIGUITY_SELF_TEST=PASS")
    print("BUILD_DETECTOR_EXPLICIT_VERSION_SELECTION_SELF_TEST=PASS")
    print("BUILD_DETECTOR_UNKNOWN_VERSION_REJECTION_SELF_TEST=PASS")
    print("BUILD_DETECTOR_INVALID_VERSION_REJECTION_SELF_TEST=PASS")
    print("BUILD_DETECTOR_BINARY_MISMATCH_REJECTION_SELF_TEST=PASS")
    print("BUILD_DETECTOR_UNKNOWN_BINARY_REJECTION_SELF_TEST=PASS")
    print("BUILD_DETECTOR_AMBIGUOUS_PROFILE_REJECTION_SELF_TEST=PASS")



def inspect_core(core_path: Path, profiles_dir: Path, requested_version: str | None) -> tuple[list[str], str]:
    profiles = load_profiles(profiles_dir)
    with CoreFile(core_path) as core:
        if core.image_infos.get("status") != "OK":
            fail(f"Core image inventory is not usable: {core.image_infos.get('status')}")
        image = find_main_image(core)
        resolution = resolve_profile(profiles, image, requested_version)
        report = build_report(core_path, core, image, profiles, resolution, requested_version)
        core.verify_unchanged()
    return report, resolution["status"]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Version-independent Silver Palace binary identity and profile selector"
    )
    parser.add_argument("--core", type=Path, help="Read-only ARM64 Mach-O core path")
    parser.add_argument("--build-version", help="External content build marker, e.g. 1.0.0.41")
    parser.add_argument("--profiles-dir", type=Path, default=DEFAULT_PROFILES_DIR)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        if args.core is None:
            return 0
    if args.core is None:
        parser.error("Pass --core or use --self-test")

    stamp = time.strftime("%Y%m%d_%H%M%S") + f"_{time.time_ns() % 1_000_000_000:09d}"
    report_path = args.report or (
        REPORT_DIR / f"SilverPalace_Build_Detector_U2_{stamp}.txt"
    )
    try:
        lines, status = inspect_core(
            args.core.expanduser(),
            args.profiles_dir.expanduser(),
            args.build_version,
        )
        report_path.parent.mkdir(parents=True, exist_ok=True)
        with report_path.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(lines + [f"STATUS={status}"]) + "\n")
        print("\n".join(lines + [f"STATUS={status}"]))
        print(f"REPORT_PATH={report_path}")
        return 0 if status == "SELECTED_WITH_EXTERNAL_VERSION" else 2
    except Exception as exc:
        failure = [
            "SILVER PALACE UNIVERSAL BUILD DETECTOR — U2",
            f"CORE_PATH={args.core}",
            "PROFILE_STATUS=FAILED",
            f"REASON={type(exc).__name__}: {exc}",
            "CORE_ACCESS=READ_ONLY_MMAP",
            "PROCESS_ATTACHED=NO",
            "LIVE_MEMORY_READ=NO",
            "GAME_MEMORY_WRITTEN=NO",
            "CORE_MODIFIED=NO",
        ]
        report_path.parent.mkdir(parents=True, exist_ok=True)
        if not report_path.exists():
            report_path.write_text("\n".join(failure) + "\n", encoding="utf-8")
        print("\n".join(failure), file=sys.stderr)
        print(f"REPORT_PATH={report_path}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
