#!/usr/bin/env python3
import hashlib
import os
import sys
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path.home() / "neznay"
ARCHIVE_ROOT = Path.home() / "SilverPalace_Core_SDK_Archive"
RELATIVE_PATH = Path("archive/docs/SILVER_PALACE_CORE_SDK_EXPLORER_WORKLOG.md")
SOURCE_PATH = REPO_ROOT / RELATIVE_PATH
DESTINATION_PATH = ARCHIVE_ROOT / RELATIVE_PATH
BACKUP_PATH = ARCHIVE_ROOT / "archive/docs/history/SILVER_PALACE_CORE_SDK_EXPLORER_WORKLOG.pre_84800de.md"
EXPECTED_OLD_BYTES = 1170191
EXPECTED_OLD_BLOB = "f997b97f8e426e7f43279f4eb1320e1c5b328676"
EXPECTED_NEW_BYTES = 1172977
EXPECTED_NEW_BLOB = "0a75960f7c3b7f589b65fae0f3a1ddc1a1f45e15"


def fail(message):
    raise RuntimeError(message)


def git_blob(data):
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def ensure_safe_parent(root, target):
    if root.is_symlink() or not root.is_dir():
        fail(f"unsafe or missing root directory: {root}")
    try:
        relative = target.relative_to(root)
    except ValueError:
        fail(f"target is outside expected root: {target}")
    cursor = root
    for part in relative.parts[:-1]:
        cursor = cursor / part
        if cursor.is_symlink() or (cursor.exists() and not cursor.is_dir()):
            fail(f"unsafe parent path component: {cursor}")
    if target.is_symlink():
        fail(f"refusing symlink target: {target}")


def write_exclusive(path, data):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    descriptor = os.open(path, flags, 0o600)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def fsync_directory(path):
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def main():
    ensure_safe_parent(REPO_ROOT, SOURCE_PATH)
    ensure_safe_parent(ARCHIVE_ROOT, DESTINATION_PATH)
    ensure_safe_parent(ARCHIVE_ROOT, BACKUP_PATH)

    if not SOURCE_PATH.is_file():
        fail(f"repository worklog is missing: {SOURCE_PATH}")
    if not DESTINATION_PATH.is_file():
        fail(f"local archive worklog is missing: {DESTINATION_PATH}")

    new_data = SOURCE_PATH.read_bytes()
    if len(new_data) != EXPECTED_NEW_BYTES or git_blob(new_data) != EXPECTED_NEW_BLOB:
        fail("repository worklog does not match the pinned GitHub successor blob")

    destination_data = DESTINATION_PATH.read_bytes()
    destination_blob = git_blob(destination_data)
    already_current = (
        len(destination_data) == EXPECTED_NEW_BYTES
        and destination_blob == EXPECTED_NEW_BLOB
    )

    backup_status = "NOT_NEEDED"
    primary_status = "ALREADY_CURRENT_AND_VERIFIED"

    if already_current:
        if not BACKUP_PATH.is_file() or BACKUP_PATH.is_symlink():
            fail("current worklog is installed but its required pre-update backup is missing")
        old_data = BACKUP_PATH.read_bytes()
        if len(old_data) != EXPECTED_OLD_BYTES or git_blob(old_data) != EXPECTED_OLD_BLOB:
            fail("existing pre-update backup does not match the verified parent blob")
        if not new_data.startswith(old_data):
            fail("current worklog is not an append-only successor of the preserved backup")
        backup_status = "ALREADY_PRESENT_AND_VERIFIED"
    else:
        if len(destination_data) != EXPECTED_OLD_BYTES or destination_blob != EXPECTED_OLD_BLOB:
            fail(
                "local archive worklog is neither the verified parent nor current successor: "
                f"bytes={len(destination_data)} blob={destination_blob}"
            )
        if not new_data.startswith(destination_data):
            fail("GitHub successor is not an append-only extension of the local parent file")

        if BACKUP_PATH.exists():
            if BACKUP_PATH.is_symlink() or not BACKUP_PATH.is_file():
                fail(f"unsafe existing backup path: {BACKUP_PATH}")
            existing_backup = BACKUP_PATH.read_bytes()
            if len(existing_backup) != EXPECTED_OLD_BYTES or git_blob(existing_backup) != EXPECTED_OLD_BLOB:
                fail("backup path exists with different content; refusing to overwrite it")
            backup_status = "ALREADY_PRESENT_AND_VERIFIED"
        else:
            BACKUP_PATH.parent.mkdir(parents=True, exist_ok=True)
            ensure_safe_parent(ARCHIVE_ROOT, BACKUP_PATH)
            backup_partial = BACKUP_PATH.with_name(BACKUP_PATH.name + ".partial")
            if backup_partial.exists() or backup_partial.is_symlink():
                fail(f"refusing pre-existing backup partial: {backup_partial}")
            write_exclusive(backup_partial, destination_data)
            partial_data = backup_partial.read_bytes()
            if len(partial_data) != EXPECTED_OLD_BYTES or git_blob(partial_data) != EXPECTED_OLD_BLOB:
                fail("backup staging readback failed")
            os.replace(backup_partial, BACKUP_PATH)
            fsync_directory(BACKUP_PATH.parent)
            backup_readback = BACKUP_PATH.read_bytes()
            if len(backup_readback) != EXPECTED_OLD_BYTES or git_blob(backup_readback) != EXPECTED_OLD_BLOB:
                fail("preserved backup readback failed")
            backup_status = "CREATED_AND_VERIFIED"

        preserved = BACKUP_PATH.read_bytes()
        if preserved != destination_data:
            fail("preserved backup is not byte-for-byte identical to the original archive file")
        if not new_data.startswith(preserved):
            fail("GitHub successor is not an append-only extension of the preserved backup")

        temporary = DESTINATION_PATH.with_name(DESTINATION_PATH.name + ".reconcile-84800de.tmp")
        if temporary.exists() or temporary.is_symlink():
            fail(f"refusing pre-existing replacement temporary: {temporary}")
        write_exclusive(temporary, new_data)
        temporary_data = temporary.read_bytes()
        if len(temporary_data) != EXPECTED_NEW_BYTES or git_blob(temporary_data) != EXPECTED_NEW_BLOB:
            fail("replacement staging readback failed")

        current_before_replace = DESTINATION_PATH.read_bytes()
        if len(current_before_replace) != EXPECTED_OLD_BYTES or git_blob(current_before_replace) != EXPECTED_OLD_BLOB:
            fail("local archive worklog changed during reconciliation; refusing replacement")
        os.replace(temporary, DESTINATION_PATH)
        fsync_directory(DESTINATION_PATH.parent)
        primary_readback = DESTINATION_PATH.read_bytes()
        if len(primary_readback) != EXPECTED_NEW_BYTES or git_blob(primary_readback) != EXPECTED_NEW_BLOB:
            fail("updated primary worklog readback failed")
        primary_status = "UPDATED_AND_VERIFIED"

    final_primary = DESTINATION_PATH.read_bytes()
    final_backup = BACKUP_PATH.read_bytes()
    if len(final_primary) != EXPECTED_NEW_BYTES or git_blob(final_primary) != EXPECTED_NEW_BLOB:
        fail("final primary worklog identity check failed")
    if len(final_backup) != EXPECTED_OLD_BYTES or git_blob(final_backup) != EXPECTED_OLD_BLOB:
        fail("final backup identity check failed")
    if not final_primary.startswith(final_backup):
        fail("final primary is not an append-only successor of preserved backup")

    appended = final_primary[len(final_backup):]
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = REPO_ROOT / "archive/reports" / f"SilverPalace_CP99_Local_Archive_Worklog_Conflict_Reconciliation_{timestamp}.txt"
    ensure_safe_parent(REPO_ROOT, report_path)
    if report_path.exists() or report_path.is_symlink():
        fail(f"refusing existing report path: {report_path}")

    report = "\n".join([
        "SILVER PALACE CP99 LOCAL ARCHIVE WORKLOG CONFLICT RECONCILIATION",
        "===============================================================",
        "STATUS=PASS",
        "RECONCILIATION=APPEND_ONLY_GITHUB_SUCCESSOR",
        f"REPOSITORY_SOURCE={SOURCE_PATH}",
        f"REPOSITORY_SOURCE_BYTES={len(new_data)}",
        f"REPOSITORY_SOURCE_GIT_BLOB={git_blob(new_data)}",
        f"REPOSITORY_SOURCE_SHA256={sha256(new_data)}",
        f"LOCAL_PRIMARY={DESTINATION_PATH}",
        f"LOCAL_PRIMARY_BYTES={len(final_primary)}",
        f"LOCAL_PRIMARY_GIT_BLOB={git_blob(final_primary)}",
        f"LOCAL_PRIMARY_SHA256={sha256(final_primary)}",
        f"PRESERVED_PRE_UPDATE_BACKUP={BACKUP_PATH}",
        f"BACKUP_BYTES={len(final_backup)}",
        f"BACKUP_GIT_BLOB={git_blob(final_backup)}",
        f"BACKUP_SHA256={sha256(final_backup)}",
        "APPEND_ONLY_PREFIX_MATCH=YES",
        f"APPENDED_BYTES={len(appended)}",
        f"APPENDED_LINES={len(appended.decode('utf-8').splitlines())}",
        f"BACKUP_STATUS={backup_status}",
        f"PRIMARY_STATUS={primary_status}",
        "ORIGINAL_LOCAL_BYTES_PRESERVED=YES",
        "NO_OTHER_ARCHIVE_FILES_TOUCHED=YES",
        "MIRROR_MANIFEST_NOT_REWRITTEN=YES",
        "NEXT_STEP=rerun mirror_cp_artifacts_from_github.py --dry-run",
        "",
    ])
    write_exclusive(report_path, report.encode("utf-8"))
    fsync_directory(report_path.parent)

    print("CP99_WORKLOG_RECONCILIATION=PASS")
    print(f"BACKUP_STATUS={backup_status}")
    print(f"PRIMARY_STATUS={primary_status}")
    print(f"BACKUP_PATH={BACKUP_PATH}")
    print(f"BACKUP_BYTES={len(final_backup)}")
    print(f"BACKUP_GIT_BLOB={git_blob(final_backup)}")
    print(f"PRIMARY_PATH={DESTINATION_PATH}")
    print(f"PRIMARY_BYTES={len(final_primary)}")
    print(f"PRIMARY_GIT_BLOB={git_blob(final_primary)}")
    print("APPEND_ONLY_PREFIX_MATCH=YES")
    print(f"APPENDED_BYTES={len(appended)}")
    print(f"APPENDED_LINES={len(appended.decode('utf-8').splitlines())}")
    print(f"REPORT_PATH={report_path}")
    print("LOCAL_ARCHIVE_MANIFEST=UNCHANGED_PENDING_FULL_MIRROR")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"CP99_WORKLOG_RECONCILIATION=FAIL ERROR={type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1)
