#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

INPUTS = (
    {
        "id": "CP37",
        "filename": "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite",
        "bytes": 998_715_392,
        "sha256": "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0",
    },
    {
        "id": "CP38",
        "filename": "SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite",
        "bytes": 53_800_960,
        "sha256": "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd",
    },
    {
        "id": "CP80",
        "filename": "SilverPalace_SDK_FField_Layout_Model_CP80_20261223_124229_60625.sqlite",
        "bytes": 257_830_912,
        "sha256": "292fdf60b64be0f7998992ac9139986e00a29309974af5e9cdaad327d93cd97e",
    },
)
DEFAULT_ROOT = Path.home() / "SilverPalace_Core_SDK_Archive"
CORE_REFERENCE = Path.home() / "sp.multikey.core"
MANIFEST_RELATIVE = Path("local-only") / "LOCAL_INPUTS_MANIFEST.json"
RESERVE_BYTES = 64 * 1024 * 1024


def fail(message):
    raise RuntimeError(message)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_blob_sha1(path):
    import hashlib

    digest = hashlib.sha1()
    size = path.stat().st_size
    digest.update(f"blob {size}\0".encode("ascii"))
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inspect_source(item):
    path = Path.home() / item["filename"]
    if path.is_symlink() or not path.is_file():
        fail(f"{item['id']} source missing or not a regular file: {path}")
    for suffix in ("-wal", "-shm"):
        sidecar = Path(str(path) + suffix)
        if sidecar.exists() and sidecar.stat().st_size:
            fail(
                f"{item['id']} has a non-empty SQLite sidecar {sidecar}; "
                "refusing to copy a potentially inconsistent database"
            )
    size = path.stat().st_size
    digest = sha256_file(path)
    if size != item["bytes"] or digest != item["sha256"]:
        fail(
            f"{item['id']} source identity mismatch: "
            f"bytes={size}/{item['bytes']} sha256={digest}/{item['sha256']}"
        )
    return path


def verify_existing(source, destination, item):
    if destination.is_symlink():
        fail(f"refusing local symlink destination: {destination}")
    if not destination.exists():
        return None
    if not destination.is_file():
        fail(f"destination exists but is not a regular file: {destination}")
    size = destination.stat().st_size
    digest = sha256_file(destination)
    if size != item["bytes"] or digest != item["sha256"]:
        fail(
            f"LOCAL_ARCHIVE_CONFLICT: refusing to overwrite {destination}; "
            f"bytes={size}, sha256={digest}"
        )
    return {
        "id": item["id"],
        "source_path": str(source),
        "local_path": str(destination),
        "bytes": size,
        "sha256": digest,
        "git_blob_sha1": git_blob_sha1(destination),
        "github_upload": "PROHIBITED_LOCAL_ONLY_INPUT",
        "status": "ALREADY_PRESENT_VERIFIED",
    }


def copy_verified(source, destination, item):
    partial = destination.with_name(destination.name + ".partial")
    if partial.exists() or partial.is_symlink():
        fail(f"refusing pre-existing partial path: {partial}")

    try:
        with source.open("rb") as input_file, partial.open("xb") as output_file:
            shutil.copyfileobj(input_file, output_file, length=4 * 1024 * 1024)
            output_file.flush()
            os.fsync(output_file.fileno())

        size = partial.stat().st_size
        digest = sha256_file(partial)
        if size != item["bytes"] or digest != item["sha256"]:
            fail(
                f"copied bytes failed verification for {item['id']}: "
                f"bytes={size}, sha256={digest}"
            )

        os.replace(partial, destination)
        readback_size = destination.stat().st_size
        readback_sha256 = sha256_file(destination)
        readback_blob = git_blob_sha1(destination)

        if (
            readback_size != item["bytes"]
            or readback_sha256 != item["sha256"]
            or readback_sha256 != digest
        ):
            fail(f"destination readback mismatch for {item['id']}")

        return {
            "id": item["id"],
            "source_path": str(source),
            "local_path": str(destination),
            "bytes": readback_size,
            "sha256": readback_sha256,
            "git_blob_sha1": readback_blob,
            "github_upload": "PROHIBITED_LOCAL_ONLY_INPUT",
            "status": "COPIED_AND_READBACK_VERIFIED",
        }
    except Exception:
        partial.unlink(missing_ok=True)
        raise


def core_local_reference():
    if CORE_REFERENCE.is_file() and not CORE_REFERENCE.is_symlink():
        return {
            "id": "RAW_CORE",
            "path": str(CORE_REFERENCE),
            "bytes": CORE_REFERENCE.stat().st_size,
            "sha256": "NOT_COMPUTED",
            "status": "KEPT_AT_EXISTING_LOCAL_PATH_NOT_COPIED",
            "github_upload": "PROHIBITED_LOCAL_ONLY_INPUT",
        }
    return {
        "id": "RAW_CORE",
        "path": str(CORE_REFERENCE),
        "status": "NOT_FOUND_AT_LAST_CHECK",
        "github_upload": "PROHIBITED_LOCAL_ONLY_INPUT",
    }


def write_manifest(path, root, entries, external_local_inputs):
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = {}
    if path.exists():
        if path.is_symlink() or not path.is_file():
            fail(f"manifest path is not a regular file: {path}")
        try:
            previous = json.loads(path.read_text(encoding="utf-8"))
            for entry in previous.get("inputs", []):
                existing[entry["id"]] = entry
        except Exception as error:
            fail(f"existing local manifest is unreadable; refusing replacement: {error}")

    for entry in entries:
        previous = existing.get(entry["id"])
        if previous is not None:
            if (
                previous.get("sha256") != entry["sha256"]
                or previous.get("bytes") != entry["bytes"]
                or previous.get("local_path") != entry["local_path"]
            ):
                fail(
                    f"existing manifest conflict for {entry['id']}; "
                    "refusing to silently replace prior identity"
                )
        existing[entry["id"]] = entry

    manifest = {
        "format": "silver-palace-local-only-inputs/1",
        "updated_utc": datetime.now(timezone.utc).isoformat(),
        "archive_root": str(root),
        "github_upload": "PROHIBITED_FOR_ALL_ENTRIES",
        "inputs": [existing[key] for key in sorted(existing)],
        "external_local_inputs": external_local_inputs,
        "deletion_policy": "NEVER_DELETE_AUTOMATICALLY",
    }

    partial = path.with_name(path.name + ".partial")
    if partial.exists() or partial.is_symlink():
        fail(f"refusing pre-existing manifest partial: {partial}")
    encoded = (json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    with partial.open("xb") as output:
        output.write(encoded)
        output.flush()
        os.fsync(output.fileno())
    os.replace(partial, path)

    readback = json.loads(path.read_text(encoding="utf-8"))
    if readback != manifest:
        fail("local manifest readback differs from written manifest")
    return path


def main():
    parser = argparse.ArgumentParser(
        description="Preserve the exact CP37/CP38/CP80 SQLite inputs locally; never upload them to GitHub."
    )
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    root = args.root.expanduser()
    if root.is_symlink():
        fail(f"refusing symlink archive root: {root}")

    print("LOCAL_ONLY_SQLITE_PRESERVATION=START")
    print(f"LOCAL_ARCHIVE_ROOT={root}")
    core_reference = core_local_reference()
    print(f"RAW_CORE_LOCAL_REFERENCE={core_reference!r}")
    for candidate in (root, root / "local-only", root / "local-only" / "sqlite"):
        if candidate.is_symlink():
            fail(f"refusing symlink directory in local archive path: {candidate}")
    sources = {item["id"]: inspect_source(item) for item in INPUTS}
    total = sum(item["bytes"] for item in INPUTS)
    destination_root = root / "local-only" / "sqlite"
    pending_bytes = 0

    planned = []
    for item in INPUTS:
        source = sources[item["id"]]
        destination = destination_root / item["filename"]
        existing = verify_existing(source, destination, item)
        if existing is None:
            pending_bytes += item["bytes"]
            status = "COPY_REQUIRED"
        else:
            status = "ALREADY_PRESENT_VERIFIED"
        planned.append((item, source, destination, existing, status))
        print(
            f"LOCAL_ONLY_INPUT={item['id']} source={source} "
            f"bytes={item['bytes']} sha256={item['sha256']} "
            f"destination={destination} status={status}"
        )

    print(f"LOCAL_ONLY_INPUT_TOTAL_BYTES={total}")
    print(f"LOCAL_ONLY_BYTES_TO_COPY={pending_bytes}")
    free_bytes = shutil.disk_usage(Path.home()).free
    required_bytes = pending_bytes + RESERVE_BYTES
    print(f"LOCAL_DISK_FREE_BYTES={free_bytes}")
    print(f"LOCAL_DISK_REQUIRED_WITH_RESERVE={required_bytes}")
    space_ok = free_bytes >= required_bytes
    print(f"LOCAL_ARCHIVE_SPACE_STATUS={'SUFFICIENT' if space_ok else 'INSUFFICIENT'}")
    if args.dry_run:
        print("LOCAL_ARCHIVE_STATUS=DRY_RUN_ONLY")
        print("GITHUB_UPLOAD=NO")
        return 0
    if not space_ok:
        fail(
            f"insufficient free disk space: available={free_bytes}, "
            f"required_with_reserve={required_bytes}"
        )

    destination_root.mkdir(parents=True, exist_ok=True)
    results = []
    for item, source, destination, existing, _ in planned:
        if existing is not None:
            results.append(existing)
            continue
        result = copy_verified(source, destination, item)
        results.append(result)
        print(
            f"LOCAL_ONLY_COPY_VERIFIED={item['id']} path={destination} "
            f"bytes={result['bytes']} sha256={result['sha256']} "
            f"git_blob={result['git_blob_sha1']}"
        )

    manifest_path = write_manifest(root / MANIFEST_RELATIVE, root, results, [core_reference])
    print(f"LOCAL_ONLY_MANIFEST={manifest_path}")
    print(f"LOCAL_ONLY_MANIFEST_SHA256={sha256_file(manifest_path)}")
    print(f"LOCAL_ONLY_DATABASES={len(results)}")
    print("GITHUB_UPLOAD=NO")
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
