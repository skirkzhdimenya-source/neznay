#!/bin/bash
set -Eeuo pipefail

REPO_DIR="$HOME/neznay"
MIRROR_DIR="$HOME/SilverPalace_Core_SDK_Archive"
CORE="$HOME/sp.multikey_1.0.0.41_full.core"
PROBE_REL="archive/source/tools/map_asset_inventory/core_iostore_mount_state_probe_1_0_0_41.py"
EXPECTED_PROBE_BLOB="e4f7f9b445e152928ffdc143f9d35c66a35d974c"
PROBE="$REPO_DIR/$PROBE_REL"
CORE_READER_REL="archive/source/tools/core_sdk_explorer/core_reader.py"
RUNNER_REL="archive/source/tools/map_asset_inventory/run_iostore_mount_state_probe_1_0_0_41.sh"
REPORT_DIR_REL="archive/reports/probes"
REPO_REPORT_DIR="$REPO_DIR/$REPORT_DIR_REL"
MIRROR_REPORT_DIR="$MIRROR_DIR/$REPORT_DIR_REL"

fail() {
    printf 'ERROR=%s\n' "$1" >&2
    exit 1
}

mirror_exact() {
    local source="$1"
    local destination="$2"
    test -d "$(dirname "$destination")" || fail "MIRROR_SOURCE_DIRECTORY_MISSING=$(dirname "$destination")"
    if [[ -e "$destination" ]]; then
        cmp -s "$source" "$destination" || fail "MIRROR_SOURCE_CONFLICT=$destination"
    else
        cp "$source" "$destination"
    fi
    cmp -s "$source" "$destination" || fail "MIRROR_SOURCE_READBACK_FAILED=$destination"
}

test -d "$REPO_DIR/.git" || fail "NEZNAY_CHECKOUT_MISSING=$REPO_DIR"
test -d "$MIRROR_DIR/archive" || fail "PERSISTENT_MIRROR_MISSING=$MIRROR_DIR"
test -d "$MIRROR_REPORT_DIR" || fail "PERSISTENT_MIRROR_REPORT_DIR_MISSING=$MIRROR_REPORT_DIR"
test -d "$REPO_REPORT_DIR" || fail "REPOSITORY_REPORT_DIR_MISSING=$REPO_REPORT_DIR"
test -f "$CORE" || fail "EXISTING_1_0_0_41_CORE_MISSING=$CORE"

REMOTE_URL="$(git -C "$REPO_DIR" remote get-url origin)"
case "$REMOTE_URL" in
    *skirkzhdimenya-source/neznay*) ;;
    *) fail "UNEXPECTED_NEZNAY_ORIGIN=$REMOTE_URL" ;;
esac
BRANCH="$(git -C "$REPO_DIR" branch --show-current)"
test "$BRANCH" = "main" || fail "NEZNAY_BRANCH_NOT_MAIN=$BRANCH"
git -C "$REPO_DIR" pull --ff-only
git -C "$REPO_DIR" fetch origin
AHEAD_BEHIND="$(git -C "$REPO_DIR" rev-list --left-right --count origin/main...HEAD)"
read -r ORIGIN_ONLY LOCAL_ONLY <<< "$AHEAD_BEHIND"
if [[ ! "${ORIGIN_ONLY:-}" =~ ^[0-9]+$ || ! "${LOCAL_ONLY:-}" =~ ^[0-9]+$ ]]; then
    fail "INVALID_REV_LIST_COUNTS=$AHEAD_BEHIND"
fi
if [[ "$ORIGIN_ONLY" != "0" || "$LOCAL_ONLY" != "0" ]]; then
    fail "LOCAL_MAIN_DIVERGED_FROM_ORIGIN=$ORIGIN_ONLY $LOCAL_ONLY"
fi
test -f "$PROBE" || fail "PROBE_SOURCE_MISSING=$PROBE"
test -f "$REPO_DIR/$CORE_READER_REL" || fail "CORE_READER_SOURCE_MISSING=$CORE_READER_REL"
for required_path in "$PROBE_REL" "$CORE_READER_REL" "$RUNNER_REL"; do
    git -C "$REPO_DIR" diff --quiet HEAD -- "$required_path" || fail "REQUIRED_SOURCE_HAS_UNSTAGED_LOCAL_CHANGES=$required_path"
    git -C "$REPO_DIR" diff --cached --quiet HEAD -- "$required_path" || fail "REQUIRED_SOURCE_HAS_STAGED_LOCAL_CHANGES=$required_path"
done
ACTUAL_PROBE_BLOB="$(git -C "$REPO_DIR" hash-object "$PROBE")"
test "$ACTUAL_PROBE_BLOB" = "$EXPECTED_PROBE_BLOB" || fail "PROBE_SOURCE_BLOB_MISMATCH=$ACTUAL_PROBE_BLOB"

MIRROR_PROBE="$MIRROR_DIR/$PROBE_REL"
MIRROR_CORE_READER="$MIRROR_DIR/$CORE_READER_REL"
MIRROR_RUNNER="$MIRROR_DIR/$RUNNER_REL"
mirror_exact "$PROBE" "$MIRROR_PROBE"
mirror_exact "$REPO_DIR/$CORE_READER_REL" "$MIRROR_CORE_READER"
mirror_exact "$REPO_DIR/$RUNNER_REL" "$MIRROR_RUNNER"

PYTHON_BIN=""
for candidate in \
    "$HOME/sp-scan-venv-312/bin/python" \
    "$HOME/silverpalace-venv/bin/python" \
    "$HOME/keyenv/bin/python" \
    "/Library/Frameworks/Python.framework/Versions/3.11/bin/python3" \
    "/opt/homebrew/bin/python3"; do
    if [[ -x "$candidate" ]]; then
        PYTHON_BIN="$candidate"
        break
    fi
done
if [[ -z "$PYTHON_BIN" ]]; then
    PYTHON_BIN="$(command -v python3 || true)"
fi
test -n "$PYTHON_BIN" || fail "PYTHON3_NOT_FOUND"

TAG="$(date '+%Y%m%d_%H%M%S')_$$"
BASE="SilverPalace_IoStoreMountState_Core41_$TAG"
REPORT_NAME="$BASE.txt"
LOG_NAME="${BASE}_terminal.txt"
RECEIPT_NAME="${BASE}_finalization.txt"
MIRROR_REPORT="$MIRROR_REPORT_DIR/$REPORT_NAME"
MIRROR_LOG="$MIRROR_REPORT_DIR/$LOG_NAME"
MIRROR_RECEIPT="$MIRROR_REPORT_DIR/$RECEIPT_NAME"
REPO_REPORT="$REPO_REPORT_DIR/$REPORT_NAME"
REPO_LOG="$REPO_REPORT_DIR/$LOG_NAME"
REPO_RECEIPT="$REPO_REPORT_DIR/$RECEIPT_NAME"
REPORT_REL="$REPORT_DIR_REL/$REPORT_NAME"
LOG_REL="$REPORT_DIR_REL/$LOG_NAME"
RECEIPT_REL="$REPORT_DIR_REL/$RECEIPT_NAME"

for path in "$MIRROR_REPORT" "$MIRROR_LOG" "$MIRROR_RECEIPT" "$REPO_REPORT" "$REPO_LOG" "$REPO_RECEIPT"; do
    [[ ! -e "$path" && ! -L "$path" ]] || fail "REFUSING_ARTIFACT_OVERWRITE=$path"
done

set +e
(
    set -Eeuo pipefail
    printf '=== SILVER PALACE EXISTING CORE 1.0.0.41 IoStore RUNTIME STATE ===\n'
    printf 'TAG=%s\n' "$TAG"
    printf 'CORE=%s\n' "$CORE"
    printf 'PYTHON=%s\n' "$PYTHON_BIN"
    printf 'NEW_CORE_CAPTURE=NO\n'
    printf 'PROCESS_ATTACH=NO\n'
    printf 'LIVE_MEMORY_READ=NO\n'
    printf 'CORE_ACCESS=READ_ONLY_MMAP\n'
    PYTHONDONTWRITEBYTECODE=1 "$PYTHON_BIN" -c 'import pathlib,sys; p=pathlib.Path(sys.argv[1]); compile(p.read_text(encoding="utf-8"), str(p), "exec"); print("PYTHON_SYNTAX=PASS")' "$PROBE"
    PYTHONDONTWRITEBYTECODE=1 "$PYTHON_BIN" "$PROBE" --self-test
    PYTHONDONTWRITEBYTECODE=1 "$PYTHON_BIN" "$PROBE" --core "$CORE" --report "$MIRROR_REPORT"
) 2>&1 | tee "$MIRROR_LOG"
RUN_RC=${PIPESTATUS[0]}
set -e

if [[ ! -f "$MIRROR_REPORT" ]]; then
    {
        printf 'SILVER PALACE EXISTING CORE 1.0.0.41 IoStore / PAK RUNTIME STATE PROBE\n'
        printf 'RUN_STATUS=FAILED_BEFORE_REPORT\n'
        printf 'RUN_EXIT_CODE=%s\n' "$RUN_RC"
        printf 'CORE=%s\n' "$CORE"
        printf 'NEW_CORE_CAPTURE=NO\n'
        printf 'CORE_ACCESS=READ_ONLY_MMAP\n'
    } > "$MIRROR_REPORT"
fi

cp "$MIRROR_REPORT" "$REPO_REPORT"
cp "$MIRROR_LOG" "$REPO_LOG"
cmp -s "$MIRROR_REPORT" "$REPO_REPORT" || fail "LOCAL_REPORT_COPY_MISMATCH"
cmp -s "$MIRROR_LOG" "$REPO_LOG" || fail "LOCAL_TERMINAL_COPY_MISMATCH"

REPORT_SHA256="$(shasum -a 256 "$MIRROR_REPORT" | awk '{print $1}')"
LOG_SHA256="$(shasum -a 256 "$MIRROR_LOG" | awk '{print $1}')"
CORE_ID="$("$PYTHON_BIN" -c 'import os,sys; s=os.stat(sys.argv[1]); print(f"bytes={s.st_size};mtime_ns={s.st_mtime_ns}")' "$CORE")"
if [[ "$RUN_RC" -eq 0 ]]; then
    ANALYSIS_STATUS="PASS"
else
    ANALYSIS_STATUS="FAILED"
fi

STAGED_BEFORE="$(git -C "$REPO_DIR" diff --cached --name-only | LC_ALL=C sort)"
git -C "$REPO_DIR" add -- "$REPORT_REL" "$LOG_REL"
STAGED_AFTER_ADD="$(git -C "$REPO_DIR" diff --cached --name-only | LC_ALL=C sort)"
EXPECTED_STAGED="$(printf '%s\n%s\n%s\n' "$STAGED_BEFORE" "$REPORT_REL" "$LOG_REL" | sed '/^$/d' | LC_ALL=C sort -u)"
test "$STAGED_AFTER_ADD" = "$EXPECTED_STAGED" || fail "STAGING_SCOPE_MISMATCH=$STAGED_AFTER_ADD"
git -C "$REPO_DIR" commit --only -m "Archive existing Core41 IoStore runtime-state probe results" -- "$REPORT_REL" "$LOG_REL"
STAGED_AFTER_COMMIT="$(git -C "$REPO_DIR" diff --cached --name-only | LC_ALL=C sort)"
test "$STAGED_AFTER_COMMIT" = "$STAGED_BEFORE" || fail "PREEXISTING_STAGED_CHANGES_NOT_PRESERVED"

git -C "$REPO_DIR" push origin main

REPORT_COMMIT="$(git -C "$REPO_DIR" rev-parse HEAD)"
REMOTE_HEAD="$(git -C "$REPO_DIR" ls-remote origin refs/heads/main | awk '{print $1}')"
test "$REPORT_COMMIT" = "$REMOTE_HEAD" || fail "REMOTE_MAIN_HEAD_MISMATCH local=$REPORT_COMMIT remote=$REMOTE_HEAD"

for rel in "$REPORT_REL" "$LOG_REL"; do
    local_file="$REPO_DIR/$rel"
    mirror_file="$MIRROR_DIR/$rel"
    cmp -s "$local_file" "$mirror_file" || fail "PERSISTENT_MIRROR_BYTE_MISMATCH=$rel"
    expected_blob="$(git -C "$REPO_DIR" hash-object "$local_file")"
    remote_blob="$(git -C "$REPO_DIR" rev-parse "origin/main:$rel")"
    test "$expected_blob" = "$remote_blob" || fail "GITHUB_BLOB_READBACK_MISMATCH=$rel"
    git -C "$REPO_DIR" show "origin/main:$rel" | cmp -s - "$local_file" || fail "GITHUB_BYTE_READBACK_MISMATCH=$rel"
done

cat > "$MIRROR_RECEIPT" <<EOF
SILVER PALACE EXISTING CORE 1.0.0.41 IoStore RUNTIME PROBE — FINALIZATION
=========================================================================
ANALYSIS_STATUS=$ANALYSIS_STATUS
PROBE_EXIT_CODE=$RUN_RC
SOURCE_PATH=$PROBE_REL
SOURCE_GIT_BLOB=$EXPECTED_PROBE_BLOB
CORE_PATH=$CORE
CORE_IDENTITY=$CORE_ID
CORE_OPEN_MODE=O_RDONLY
CORE_ACCESS=READ_ONLY_MMAP
NEW_CORE_CAPTURE=NO
PROCESS_ATTACH=NO
LIVE_MEMORY_READ=NO
GAME_MEMORY_WRITTEN=NO
CORE_MODIFIED=NO
REPORT_LOCAL=$MIRROR_REPORT
REPORT_SHA256=$REPORT_SHA256
REPORT_GITHUB=$REPORT_REL
TERMINAL_LOG_LOCAL=$MIRROR_LOG
TERMINAL_LOG_SHA256=$LOG_SHA256
TERMINAL_LOG_GITHUB=$LOG_REL
REPORT_AND_LOG_GITHUB_READBACK=VERIFIED
LOCAL_ARCHIVE_STATUS=VERIFIED
GITHUB_ARCHIVE_STATUS=SUCCESS
GITHUB_REPORT_COMMIT=$REPORT_COMMIT
EOF
cp "$MIRROR_RECEIPT" "$REPO_RECEIPT"
cmp -s "$MIRROR_RECEIPT" "$REPO_RECEIPT" || fail "LOCAL_RECEIPT_COPY_MISMATCH"

STAGED_BEFORE_RECEIPT="$(git -C "$REPO_DIR" diff --cached --name-only | LC_ALL=C sort)"
git -C "$REPO_DIR" add -- "$RECEIPT_REL"
STAGED_AFTER_RECEIPT_ADD="$(git -C "$REPO_DIR" diff --cached --name-only | LC_ALL=C sort)"
EXPECTED_RECEIPT_STAGED="$(printf '%s\n%s\n' "$STAGED_BEFORE_RECEIPT" "$RECEIPT_REL" | sed '/^$/d' | LC_ALL=C sort -u)"
test "$STAGED_AFTER_RECEIPT_ADD" = "$EXPECTED_RECEIPT_STAGED" || fail "RECEIPT_STAGING_SCOPE_MISMATCH=$STAGED_AFTER_RECEIPT_ADD"
git -C "$REPO_DIR" commit --only -m "Finalize existing Core41 IoStore runtime-state probe archive" -- "$RECEIPT_REL"
STAGED_AFTER_RECEIPT_COMMIT="$(git -C "$REPO_DIR" diff --cached --name-only | LC_ALL=C sort)"
test "$STAGED_AFTER_RECEIPT_COMMIT" = "$STAGED_BEFORE_RECEIPT" || fail "PREEXISTING_STAGED_CHANGES_NOT_PRESERVED_AFTER_RECEIPT"
git -C "$REPO_DIR" push origin main

FINAL_HEAD="$(git -C "$REPO_DIR" rev-parse HEAD)"
FINAL_REMOTE_HEAD="$(git -C "$REPO_DIR" ls-remote origin refs/heads/main | awk '{print $1}')"
test "$FINAL_HEAD" = "$FINAL_REMOTE_HEAD" || fail "FINAL_REMOTE_MAIN_HEAD_MISMATCH"
test "$(git -C "$REPO_DIR" rev-parse "origin/main:$RECEIPT_REL")" = "$(git -C "$REPO_DIR" hash-object "$REPO_RECEIPT")" || fail "GITHUB_RECEIPT_BLOB_READBACK_MISMATCH"
git -C "$REPO_DIR" show "origin/main:$RECEIPT_REL" | cmp -s - "$REPO_RECEIPT" || fail "GITHUB_RECEIPT_BYTE_READBACK_MISMATCH"
cmp -s "$REPO_RECEIPT" "$MIRROR_RECEIPT" || fail "FINAL_RECEIPT_MIRROR_MISMATCH"

printf 'LOCAL_ARCHIVE_STATUS=VERIFIED\n'
printf 'GITHUB_ARCHIVE_STATUS=SUCCESS\n'
printf 'GITHUB_COMMIT=%s\n' "$FINAL_HEAD"
printf 'REPORT=%s\n' "$REPORT_REL"
printf 'TERMINAL_LOG=%s\n' "$LOG_REL"
printf 'FINALIZATION_RECEIPT=%s\n' "$RECEIPT_REL"
printf 'ANALYSIS_STATUS=%s\n' "$ANALYSIS_STATUS"

if [[ "$RUN_RC" -ne 0 ]]; then
    exit "$RUN_RC"
fi
