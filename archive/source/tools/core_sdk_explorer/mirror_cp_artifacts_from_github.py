#!/usr/bin/env python3
import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPOSITORY = "skirkzhdimenya-source/neznay"
BRANCH = "main"
DEFAULT_ROOT = Path.home() / "SilverPalace_Core_SDK_Archive"
MAX_WORKERS = 4
MAX_FILE_BYTES = 256 * 1024 * 1024
CP_PATH_PATTERN = re.compile(
    r"(?:^|[^A-Za-z0-9])CP\d+(?:R\d+)?(?:[^0-9]|$)|(?:^|_)cp\d+\b",
    re.IGNORECASE,
)
ALWAYS_INCLUDE = {
    "archive/docs/DEVELOPMENT_RELIABILITY_PROTOCOL.md",
    "archive/docs/PROBE_PREDELIVERY_VALIDATION.md",
    "archive/docs/SILVER_PALACE_CORE_SDK_EXPLORER_WORKLOG.md",
    "archive/docs/SILVER_PALACE_LOCAL_ARTIFACT_RETENTION_POLICY.md",
    "archive/source/tools/core_sdk_explorer/mirror_cp_artifacts_from_github.py",
    "archive/source/tools/core_sdk_explorer/preserve_local_only_sqlite_inputs.py",
}


def fail(message):
    raise RuntimeError(message)


def request_json(url):
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "SilverPalace-CP-Artifact-Mirror/1.0",
        },
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        payload = response.read()
    return json.loads(payload.decode("utf-8"))


def fetch_bytes(url, expected_size, expected_git_blob, destination):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "SilverPalace-CP-Artifact-Mirror/1.0"},
    )
    partial = destination.with_name(
        destination.name + f".{os.getpid()}.download.partial"
    )
    if partial.exists() or partial.is_symlink():
        fail(f"refusing pre-existing partial download path: {partial}")
    last_error = None

    for attempt in range(1, 5):
        git_digest = hashlib.sha1()
        git_digest.update(f"blob {expected_size}\0".encode("ascii"))
        sha256_digest = hashlib.sha256()
        byte_count = 0

        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                with partial.open("wb") as output:
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        byte_count += len(chunk)
                        if byte_count > expected_size:
                            fail(
                                f"download exceeded expected size for {destination}: "
                                f"{byte_count}>{expected_size}"
                            )
                        output.write(chunk)
                        git_digest.update(chunk)
                        sha256_digest.update(chunk)
                    output.flush()
                    os.fsync(output.fileno())

            if byte_count != expected_size:
                fail(
                    f"download size mismatch for {destination}: "
                    f"{byte_count}!={expected_size}"
                )
            actual_blob = git_digest.hexdigest()
            if actual_blob != expected_git_blob:
                fail(
                    f"Git blob mismatch for {destination}: "
                    f"{actual_blob}!={expected_git_blob}"
                )

            os.replace(partial, destination)
            readback_size = destination.stat().st_size
            readback_sha256 = sha256_file(destination)
            readback_blob = git_blob_sha1(destination)
            if (
                readback_size != expected_size
                or readback_blob != expected_git_blob
                or readback_sha256 != sha256_digest.hexdigest()
            ):
                fail(f"local readback mismatch after saving {destination}")

            return {
                "path": str(destination),
                "bytes": readback_size,
                "git_blob": readback_blob,
                "sha256": readback_sha256,
                "status": "DOWNLOADED_AND_VERIFIED",
            }

        except urllib.error.HTTPError as error:
            last_error = error
            if error.code not in (408, 429, 500, 502, 503, 504):
                partial.unlink(missing_ok=True)
                raise
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            last_error = error
        except Exception:
            partial.unlink(missing_ok=True)
            raise

        partial.unlink(missing_ok=True)
        if attempt < 4:
            time.sleep(attempt * 2)

    raise RuntimeError(
        f"download failed after four attempts for {destination}: {last_error}"
    )


def git_blob_sha1(path):
    size = path.stat().st_size
    digest = hashlib.sha1()
    digest.update(f"blob {size}\0".encode("ascii"))
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def select_entries(tree):
    selected = []
    for entry in tree:
        if entry.get("type") != "blob":
            continue
        path = entry["path"]
        if not (CP_PATH_PATTERN.search(path) or path in ALWAYS_INCLUDE):
            continue
        size = entry.get("size")
        if not isinstance(size, int) or size < 0:
            fail(f"Git tree entry has invalid size: {path}")
        if size > MAX_FILE_BYTES:
            fail(f"refusing unexpectedly large CP artifact: {path} ({size} bytes)")
        selected.append(entry)
    selected.sort(key=lambda item: item["path"])
    return selected


def destination_for(root, repository_path):
    relative = Path(repository_path)
    if relative.is_absolute() or any(part in ("", ".", "..") for part in relative.parts):
        fail(f"unsafe repository path: {repository_path}")
    if root.is_symlink():
        fail(f"refusing symlink archive root: {root}")
    cursor = root
    for part in relative.parts[:-1]:
        cursor = cursor / part
        if cursor.is_symlink():
            fail(f"refusing symlink directory in local archive path: {cursor}")
    destination = root / relative
    if destination.is_symlink():
        fail(f"refusing to follow local symlink: {destination}")
    return destination


def preserve_existing(entry, destination):
    if not destination.is_file():
        return None
    if destination.is_symlink():
        fail(f"refusing to read local symlink: {destination}")
    size = destination.stat().st_size
    blob = git_blob_sha1(destination)
    if size != entry["size"] or blob != entry["sha"]:
        fail(
            "LOCAL_ARCHIVE_CONFLICT: existing file differs; it was not overwritten: "
            f"{destination} (local_bytes={size}, local_blob={blob}, "
            f"github_bytes={entry['size']}, github_blob={entry['sha']})"
        )
    return {
        "path": str(destination),
        "bytes": size,
        "git_blob": blob,
        "sha256": sha256_file(destination),
        "status": "ALREADY_PRESENT_VERIFIED",
    }


def main():
    parser = argparse.ArgumentParser(
        description="Mirror all CP-tagged GitHub artifacts into a persistent local archive."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=DEFAULT_ROOT,
        help="persistent archive root (default: ~/SilverPalace_Core_SDK_Archive)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="list selected files and total bytes without downloading",
    )
    args = parser.parse_args()
    root = args.root.expanduser()

    ref_url = f"https://api.github.com/repos/{REPOSITORY}/git/ref/heads/{BRANCH}"
    ref = request_json(ref_url)
    commit = ref["object"]["sha"]
    tree_url = f"https://api.github.com/repos/{REPOSITORY}/git/trees/{commit}?recursive=1"
    tree_result = request_json(tree_url)
    if tree_result.get("truncated"):
        fail("GitHub recursive tree is truncated; refusing an incomplete mirror")

    entries = select_entries(tree_result.get("tree", []))
    if not entries:
        fail("no CP-tagged GitHub artifacts were selected")

    total_bytes = sum(entry["size"] for entry in entries)
    pending_bytes = 0
    already_verified = 0
    for entry in entries:
        destination = destination_for(root, entry["path"])
        existing = preserve_existing(entry, destination)
        if existing is None:
            pending_bytes += entry["size"]
        else:
            already_verified += 1

    free_bytes = __import__("shutil").disk_usage(Path.home()).free
    required_bytes = pending_bytes + 64 * 1024 * 1024
    space_ok = free_bytes >= required_bytes

    print(f"GITHUB_COMMIT={commit}")
    print(f"GITHUB_TREE_SHA={tree_result.get('sha')}")
    print(f"GITHUB_TREE_TRUNCATED={tree_result.get('truncated')}")
    print(f"CP_ARTIFACT_COUNT={len(entries)}")
    print(f"CP_ARTIFACT_BYTES={total_bytes}")
    print(f"CP_ARTIFACTS_ALREADY_VERIFIED={already_verified}")
    print(f"CP_ARTIFACT_BYTES_TO_DOWNLOAD={pending_bytes}")
    print(f"LOCAL_DISK_FREE_BYTES={free_bytes}")
    print(f"LOCAL_DISK_REQUIRED_WITH_RESERVE={required_bytes}")
    print(f"LOCAL_ARCHIVE_SPACE_STATUS={'SUFFICIENT' if space_ok else 'INSUFFICIENT'}")
    print(f"LOCAL_ARCHIVE_ROOT={root}")

    if args.dry_run:
        for entry in entries:
            print(f"DRY_RUN_FILE={entry['path']} bytes={entry['size']} blob={entry['sha']}")
        print("LOCAL_ARCHIVE_STATUS=DRY_RUN_ONLY")
        return 0
    if not space_ok:
        fail(
            f"insufficient free disk space: available={free_bytes}, "
            f"required_with_reserve={required_bytes}"
        )

    root.mkdir(parents=True, exist_ok=True)
    results = []
    failures = []

    def process(entry):
        destination = destination_for(root, entry["path"])
        destination.parent.mkdir(parents=True, exist_ok=True)
        existing = preserve_existing(entry, destination)
        if existing is not None:
            return {"repository_path": entry["path"], **existing}

        raw_path = urllib.parse.quote(entry["path"], safe="/")
        url = f"https://raw.githubusercontent.com/{REPOSITORY}/{commit}/{raw_path}"
        result = fetch_bytes(url, entry["size"], entry["sha"], destination)
        return {"repository_path": entry["path"], **result}

    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {executor.submit(process, entry): entry for entry in entries}
        for future in concurrent.futures.as_completed(futures):
            entry = futures[future]
            try:
                result = future.result()
                results.append(result)
                print(
                    "LOCAL_FILE_VERIFIED="
                    f"{entry['path']} bytes={result['bytes']} "
                    f"git_blob={result['git_blob']} status={result['status']}"
                )
            except Exception as error:
                failures.append((entry["path"], str(error)))
                print(f"LOCAL_FILE_ERROR={entry['path']}: {error}", file=sys.stderr)

    if failures:
        for path, error in failures:
            print(f"FAILED_FILE={path}: {error}", file=sys.stderr)
        print(f"LOCAL_ARCHIVE_FAILURES={len(failures)}", file=sys.stderr)
        print("LOCAL_ARCHIVE_STATUS=INCOMPLETE", file=sys.stderr)
        return 1

    results.sort(key=lambda item: item["repository_path"])
    manifest = {
        "format": "silver-palace-cp-artifact-local-mirror/1",
        "repository": REPOSITORY,
        "branch": BRANCH,
        "commit": commit,
        "tree_sha": tree_result.get("sha"),
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "archive_root": str(root),
        "artifact_count": len(results),
        "artifact_bytes": sum(item["bytes"] for item in results),
        "artifacts": results,
        "deletion_policy": "NEVER_DELETE_AUTOMATICALLY",
    }
    manifest_path = root / "MANIFEST.json"
    manifest_partial = root / f"MANIFEST.json.{os.getpid()}.partial"
    if manifest_partial.exists() or manifest_partial.is_symlink():
        fail(f"refusing pre-existing manifest partial: {manifest_partial}")
    encoded = (json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    with manifest_partial.open("xb") as output:
        output.write(encoded)
        output.flush()
        os.fsync(output.fileno())
    os.replace(manifest_partial, manifest_path)

    manifest_sha256 = sha256_file(manifest_path)
    downloaded = sum(item["status"] == "DOWNLOADED_AND_VERIFIED" for item in results)
    existing = sum(item["status"] == "ALREADY_PRESENT_VERIFIED" for item in results)
    print(f"LOCAL_ARCHIVE_DOWNLOADED={downloaded}")
    print(f"LOCAL_ARCHIVE_ALREADY_VERIFIED={existing}")
    print(f"LOCAL_ARCHIVE_FILES={len(results)}")
    print(f"LOCAL_ARCHIVE_BYTES={manifest['artifact_bytes']}")
    print(f"LOCAL_ARCHIVE_MANIFEST={manifest_path}")
    print(f"LOCAL_ARCHIVE_MANIFEST_SHA256={manifest_sha256}")
    print("LOCAL_ARCHIVE_NO_FILES_DELETED=YES")
    print("LOCAL_ARCHIVE_STATUS=VERIFIED")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("LOCAL_ARCHIVE_STATUS=INTERRUPTED", file=sys.stderr)
        raise SystemExit(130)
    except Exception as error:
        print(f"LOCAL_ARCHIVE_ERROR={type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1)
