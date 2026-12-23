#!/bin/bash
set -Eeuo pipefail

REPO="skirkzhdimenya-source/neznay"
ARCHIVE="$HOME/SilverPalace_Core_SDK_Archive"
SOURCE_DIR="$ARCHIVE/archive/source/tools/core_sdk_explorer"
DOC_DIR="$ARCHIVE/archive/docs"
REPORT_DIR="$ARCHIVE/archive/reports/probes"
WORK="$(mktemp -d /tmp/SilverPalace_CP89R1.XXXXXX)"
trap 'rm -rf "$WORK"' EXIT

WORKLOG="$DOC_DIR/SILVER_PALACE_CORE_SDK_EXPLORER_WORKLOG.md"
WORKLOG_REV="1b979d42e515314e3a0b157f891cb4b84769a1be"
WORKLOG_BLOB="ba6d531678e4f7b168583505bcec9cd9304cd792"
WORKLOG_PREV1="409a07dce790b457d1bc81e0c56281e9dad9f6cf"
WORKLOG_PREV2="3ffff6710a6156817ce625ba75a594dee0ac48d6"
WORKLOG_PREV3="6f0dc33bf28b49568d493404165eb7a03a8f66b6"

SOURCE_REL="archive/source/tools/core_sdk_explorer/class_struct_size_semantics_recon_cp89r1.py"
SOURCE_REV="da060fe3025437d0b7864106f5ec2428257682ab"
SOURCE_BLOB="7cf3bd959b5d3d9055700b3858c16dfe8feebb74"
SOURCE="$SOURCE_DIR/class_struct_size_semantics_recon_cp89r1.py"

CP37="$HOME/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"
CP37_BYTES="998715392"
CP37_SHA256="20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"

FAILED_LOG="$REPORT_DIR/SilverPalace_Class_Struct_Size_Semantics_Recon_CP89_20261223_220149_37317_terminal.txt"
FAILED_LOG_BLOB="b1563ff066d527f3720cef2caca6fc9c0d0d7058"

CP88_REPORT_REL="archive/reports/probes/SilverPalace_UEnum_Tail_Storage_Recon_CP88_20261223_213819.txt"
CP88_REPORT_BLOB="b88823e474578020c987ea144b9a4a44643c36ed"
CP88_LOG_REL="archive/reports/probes/SilverPalace_UEnum_Tail_Storage_Recon_CP88_20261223_213819_terminal_d3d436cb21a6674fb769dfcca35806fa2ae1298d.txt"
CP88_LOG_BLOB="d3d436cb21a6674fb769dfcca35806fa2ae1298d"
CP88_RECEIPT_REL="archive/reports/probes/SilverPalace_UEnum_Tail_Storage_Recon_CP88_Finalization_20261223_213819.txt"
CP88_RECEIPT_BLOB="bcb5d72dd95303a1789e38ed6b0ae2c791717f17"
CP88_CHAT_REL="archive/reports/probes/SilverPalace_CP89R1_Archiver_Bootstrap_Failure_Chat_Receipt_20261224_000947.txt"
CP88_CHAT_BLOB="4f6d60dacb49a1e857f4af0514b30bc27dc024d6"
CP88_CHAT_REV="7ff5171643b40ab099dbe377f0605248c20f2ec3"

TAG="$(date '+%Y%m%d_%H%M%S')_$$"
LOG="$REPORT_DIR/SilverPalace_Class_Struct_Size_Semantics_Recon_CP89R1_"$TAG"_terminal.txt"
REPORT="$REPORT_DIR/SilverPalace_Class_Struct_Size_Semantics_Recon_CP89R1_"$TAG".txt"
FAILED_RECEIPT="$REPORT_DIR/SilverPalace_Class_Struct_Size_Semantics_Recon_CP89_20261223_220149_failure_receipt_"$TAG".txt"
RECEIPT="$REPORT_DIR/SilverPalace_Class_Struct_Size_Semantics_Recon_CP89R1_"$TAG"_finalization.txt"

mkdir -p "$SOURCE_DIR" "$DOC_DIR" "$REPORT_DIR"

blob_sha() {
    local file="$1"
    local bytes
    bytes="$(wc -c < "$file" | tr -d '[:space:]')"
    { printf 'blob %s\0' "$bytes"; cat "$file"; } | shasum -a 1 | awk '{print $1}'
}

remote_blob() {
    local path="$1"
    local output
    local rc=0
    if output="$(gh api "repos/$REPO/contents/$path?ref=main" --jq '.sha' 2>"$WORK/gh_error")"; then
        if [[ "$output" =~ ^[0-9a-f]{40}$ ]]; then
            printf '%s' "$output"
            return 0
        fi
        echo "INVALID_GITHUB_SHA_RESPONSE=$path:$output" >&2
        return 1
    else
        rc=$?
        if grep -q 'HTTP 404' "$WORK/gh_error" || grep -q '"status":404' "$WORK/gh_error"; then
            printf ''
            return 0
        fi
        cat "$WORK/gh_error" >&2
        return "$rc"
    fi
}

verify_remote_file() {
    local local_file="$1"
    local path="$2"
    local expected="$3"
    local readback="$WORK/readback_verify_$expected"
    test -f "$local_file"
    test "$(blob_sha "$local_file")" = "$expected"
    test "$(remote_blob "$path")" = "$expected"
    gh api "repos/$REPO/contents/$path?ref=main" --jq '.content' | tr -d '\n' | base64 -D > "$readback"
    cmp -s "$local_file" "$readback"
    test "$(blob_sha "$readback")" = "$expected"
    echo "REMOTE_FILE_BYTE_READBACK=VERIFIED:$path"
}

archive_file() {
    local file="$1"
    local message="$2"
    local base stem blob path existing encoded readback
    base="$(basename "$file")"
    stem="$(basename "$base" .txt)"
    blob="$(blob_sha "$file")"
    path="archive/reports/probes/"$stem"_"$blob".txt"
    existing="$(remote_blob "$path")"
    if [[ -n "$existing" && "$existing" != "$blob" ]]; then
        echo "REAL_REMOTE_BLOB_COLLISION=$path:$existing" >&2
        return 1
    fi
    if [[ -z "$existing" ]]; then
        encoded="$(base64 < "$file" | tr -d '\n')"
        existing="$(gh api --method PUT "repos/$REPO/contents/$path" \
            -f "message=$message" -f "branch=main" -f "content=$encoded" --jq '.content.sha')"
    fi
    test "$existing" = "$blob"
    readback="$WORK/readback_archive_$blob"
    gh api "repos/$REPO/contents/$path?ref=main" --jq '.content' | tr -d '\n' | base64 -D > "$readback"
    cmp -s "$file" "$readback"
    test "$(blob_sha "$readback")" = "$blob"
    ARCHIVE_PATH="$path"
    ARCHIVE_BLOB="$blob"
    ARCHIVE_BYTES="$(wc -c < "$file" | tr -d '[:space:]')"
    ARCHIVE_SHA256="$(shasum -a 256 "$file" | awk '{print $1}')"
    echo "ARCHIVE_VERIFIED=$path"
    echo "ARCHIVE_BYTES=$ARCHIVE_BYTES"
    echo "ARCHIVE_SHA256=$ARCHIVE_SHA256"
    echo "ARCHIVE_GIT_BLOB=$blob"
    echo "ARCHIVE_BYTE_READBACK=VERIFIED"
}

echo "=== VERIFY EXISTING CP88 ARTIFACTS ==="
CP88_REPORT="$REPORT_DIR/SilverPalace_UEnum_Tail_Storage_Recon_CP88_20261223_213819.txt"
CP88_LOG="$REPORT_DIR/SilverPalace_UEnum_Tail_Storage_Recon_CP88_20261223_213819_terminal.txt"
CP88_RECEIPT="$REPORT_DIR/SilverPalace_UEnum_Tail_Storage_Recon_CP88_Finalization_20261223_213819.txt"
CP88_CHAT="$REPORT_DIR/SilverPalace_CP89R1_Archiver_Bootstrap_Failure_Chat_Receipt_20261224_000947.txt"
verify_remote_file "$CP88_REPORT" "$CP88_REPORT_REL" "$CP88_REPORT_BLOB"
verify_remote_file "$CP88_LOG" "$CP88_LOG_REL" "$CP88_LOG_BLOB"
verify_remote_file "$CP88_RECEIPT" "$CP88_RECEIPT_REL" "$CP88_RECEIPT_BLOB"

curl -fsSL "https://raw.githubusercontent.com/$REPO/$CP88_CHAT_REV/$CP88_CHAT_REL" -o "$WORK/chat_receipt.txt"
test "$(blob_sha "$WORK/chat_receipt.txt")" = "$CP88_CHAT_BLOB"
test "$(remote_blob "$CP88_CHAT_REL")" = "$CP88_CHAT_BLOB"
if [[ -f "$CP88_CHAT" ]]; then
    test "$(blob_sha "$CP88_CHAT")" = "$CP88_CHAT_BLOB"
    cmp -s "$CP88_CHAT" "$WORK/chat_receipt.txt"
else
    cp "$WORK/chat_receipt.txt" "$CP88_CHAT"
fi
echo "CP89R1_BOOTSTRAP_CHAT_RECEIPT_LOCAL_SYNC=VERIFIED"

curl -fsSL "https://raw.githubusercontent.com/$REPO/$WORKLOG_REV/archive/docs/SILVER_PALACE_CORE_SDK_EXPLORER_WORKLOG.md" -o "$WORK/worklog.md"
test "$(blob_sha "$WORK/worklog.md")" = "$WORKLOG_BLOB"
if [[ -f "$WORKLOG" ]]; then
    LOCAL_WB="$(blob_sha "$WORKLOG")"
    if [[ "$LOCAL_WB" = "$WORKLOG_BLOB" ]]; then
        cmp -s "$WORKLOG" "$WORK/worklog.md"
    elif [[ "$LOCAL_WB" = "$WORKLOG_PREV1" || "$LOCAL_WB" = "$WORKLOG_PREV2" || "$LOCAL_WB" = "$WORKLOG_PREV3" ]]; then
        cp "$WORK/worklog.md" "$WORKLOG.new"
        mv "$WORKLOG.new" "$WORKLOG"
    else
        echo "LOCAL_WORKLOG_CONFLICT=$LOCAL_WB" >&2
        exit 1
    fi
else
    cp "$WORK/worklog.md" "$WORKLOG"
fi
cmp -s "$WORKLOG" "$WORK/worklog.md"
test "$(remote_blob "archive/docs/SILVER_PALACE_CORE_SDK_EXPLORER_WORKLOG.md")" = "$WORKLOG_BLOB"
echo "WORKLOG_LOCAL_AND_GITHUB=VERIFIED"

test -f "$CP37"
test "$(wc -c < "$CP37" | tr -d '[:space:]')" = "$CP37_BYTES"
test "$(shasum -a 256 "$CP37" | awk '{print $1}')" = "$CP37_SHA256"
echo "CP37_INPUT_IDENTITY=VERIFIED"

ROOT_BEFORE="$(gh api "repos/$REPO/contents/" --jq '[.[].name] | sort | join("|")')"
JTXT_BEFORE="$(gh api "repos/$REPO/contents/j.txt?ref=main" --jq '.sha')"
TREE_BEFORE="$(gh api "repos/$REPO/branches/main" --jq '.commit.commit.tree.sha')"
TRUNCATED_BEFORE="$(gh api "repos/$REPO/git/trees/$TREE_BEFORE?recursive=1" --jq '.truncated')"
test "$ROOT_BEFORE" = "SilverPalace_FFieldClass_Registration_Callback_Flow_CP77_20261223_090620_63079.txt|archive|j.txt"
test "$JTXT_BEFORE" = "2ede57ccf837a6f5d1c573ad6671acf51645057a"
test "$TRUNCATED_BEFORE" = "false"
echo "REPOSITORY_INVARIANTS_BEFORE=VERIFIED"

echo "=== ARCHIVE ORIGINAL CP89 FAILURE ==="
test -f "$FAILED_LOG"
test "$(wc -c < "$FAILED_LOG" | tr -d '[:space:]')" = "739"
test "$(shasum -a 256 "$FAILED_LOG" | awk '{print $1}')" = "58bb69bcea096ea5fe545c7ca4fd2900981409f26cd32f1d171720d340bc3c33"
test "$(blob_sha "$FAILED_LOG")" = "$FAILED_LOG_BLOB"
archive_file "$FAILED_LOG" "Archive original CP89 failed terminal log"
FAILED_LOG_REMOTE_PATH="$ARCHIVE_PATH"

cat > "$FAILED_RECEIPT" <<EOF
CP89 FAILED RUN RECEIPT
=======================
STATUS=FAILED
ERROR=NameError: name 'missing_parent' is not defined
SOURCE_BLOB=1a243a477c4c4b6cd4d237a203fbfdd1bd8932a2
PY_COMPILE=PASS
SELF_TEST=PASS
SELF_TEST_CASES=5
CORE_SCAN=STARTED
REPORT_GENERATED=NO
FAILED_LOG_BYTES=739
FAILED_LOG_SHA256=58bb69bcea096ea5fe545c7ca4fd2900981409f26cd32f1d171720d340bc3c33
FAILED_LOG_GIT_BLOB=$FAILED_LOG_BLOB
FAILED_LOG_GITHUB_PATH=$FAILED_LOG_REMOTE_PATH
FAILED_LOG_GITHUB_BYTE_READBACK=VERIFIED
ROOT_CAUSE=missing_parent was local to analyze_hierarchy and was not returned/unpacked
CP89R1_SOURCE_BLOB=$SOURCE_BLOB
EOF
archive_file "$FAILED_RECEIPT" "Archive CP89 failure receipt"
FAILED_RECEIPT_REMOTE_PATH="$ARCHIVE_PATH"

echo "CP89_FAILED_RUN_LOG_AND_RECEIPT=VERIFIED"

echo "=== FETCH CP89R1 SOURCE ==="
curl -fsSL "https://raw.githubusercontent.com/$REPO/$SOURCE_REV/$SOURCE_REL" -o "$WORK/cp89r1.py"
test "$(blob_sha "$WORK/cp89r1.py")" = "$SOURCE_BLOB"
if [[ -f "$SOURCE" ]]; then
    test "$(blob_sha "$SOURCE")" = "$SOURCE_BLOB"
    cmp -s "$SOURCE" "$WORK/cp89r1.py"
else
    cp "$WORK/cp89r1.py" "$SOURCE"
fi
echo "CP89R1_SOURCE_LOCAL_AND_GITHUB=VERIFIED"

echo "=== LOCATE PYTHON RUNTIME ==="
PYTHON_BIN=""
for candidate_name in python3 python3.15 python3.14 python3.13 python3.12 python3.11 python; do
    candidate_path="$(command -v "$candidate_name" 2>/dev/null || true)"
    if [[ -n "$candidate_path" && -x "$candidate_path" ]]; then PYTHON_BIN="$candidate_path"; break; fi
done
if [[ -z "$PYTHON_BIN" ]]; then
    for candidate_path in \
        /opt/homebrew/bin/python3 \
        /opt/homebrew/bin/python3.15 \
        /opt/homebrew/bin/python3.14 \
        /opt/homebrew/bin/python3.13 \
        /opt/homebrew/bin/python3.12 \
        /opt/homebrew/bin/python3.11 \
        /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 \
        /Library/Frameworks/Python.framework/Versions/3.11/bin/python3.11 \
        /usr/local/bin/python3 \
        /usr/bin/python3; do
        if [[ -x "$candidate_path" ]]; then PYTHON_BIN="$candidate_path"; break; fi
    done
fi

if [[ -z "$PYTHON_BIN" ]]; then
    printf '%s\n' "CP89R1_PYTHON_RUNTIME=NOT_FOUND" > "$LOG"
    RUN_RC=127
else
    run_analysis() {
        echo "CP89R1_PYTHON_RUNTIME=$PYTHON_BIN"
        "$PYTHON_BIN" --version || return $?
        echo "CP89R1_SOURCE_GIT_BLOB=$SOURCE_BLOB"
        echo "CP37_INPUT_BYTES=$CP37_BYTES"
        echo "CP37_INPUT_SHA256=$CP37_SHA256"
        PYTHONPYCACHEPREFIX="$WORK/pycache" "$PYTHON_BIN" -m py_compile "$SOURCE" || return $?
        echo "CP89R1_PY_COMPILE=PASS"
        "$PYTHON_BIN" "$SOURCE" --self-test || return $?
        echo "CP89R1_CORE_SCAN=START"
        SP_REPORT_TAG="$TAG" "$PYTHON_BIN" "$SOURCE" || return $?
    }
    set +e
    run_analysis > "$LOG" 2>&1
    RUN_RC=$?
    set -e
fi

printf 'CP89R1_EXECUTION_EXIT_CODE=%s\n' "$RUN_RC" >> "$LOG"
echo "=== CP89R1 TERMINAL LOG ==="
cat "$LOG"

REPORT_REMOTE_PATH="NOT_GENERATED"
REPORT_REMOTE_BLOB="NOT_GENERATED"
REPORT_BYTES="0"
REPORT_SHA256="NOT_GENERATED"
REPORT_LOCAL_BLOB="NOT_GENERATED"
if [[ -f "$REPORT" ]]; then
    archive_file "$REPORT" "Archive CP89R1 analysis report"
    REPORT_REMOTE_PATH="$ARCHIVE_PATH"
    REPORT_REMOTE_BLOB="$ARCHIVE_BLOB"
    REPORT_BYTES="$ARCHIVE_BYTES"
    REPORT_SHA256="$ARCHIVE_SHA256"
    REPORT_LOCAL_BLOB="$(blob_sha "$REPORT")"
else
    echo "CP89R1_REPORT_NOT_GENERATED=YES"
fi

archive_file "$LOG" "Archive CP89R1 full terminal log"
LOG_REMOTE_PATH="$ARCHIVE_PATH"
LOG_REMOTE_BLOB="$ARCHIVE_BLOB"
LOG_BYTES="$ARCHIVE_BYTES"
LOG_SHA256="$ARCHIVE_SHA256"
LOG_LOCAL_BLOB="$(blob_sha "$LOG")"

if [[ "$RUN_RC" -eq 0 ]]; then ANALYSIS_STATUS="PASS"; else ANALYSIS_STATUS="FAILED"; fi

cat > "$RECEIPT" <<EOF
SILVER PALACE CORE SDK EXPLORER — CP89R1 EXECUTION RECEIPT
==========================================================
CP89_ORIGINAL_STATUS=FAILED_AND_ARCHIVED
CP89_ORIGINAL_ERROR=NameError: name 'missing_parent' is not defined
CP89_FAILED_LOG_GITHUB=$FAILED_LOG_REMOTE_PATH
CP89_FAILED_RECEIPT_GITHUB=$FAILED_RECEIPT_REMOTE_PATH
CP89R1_STATUS=$ANALYSIS_STATUS
CP89R1_EXIT_CODE=$RUN_RC
CP89R1_SOURCE_PATH=$SOURCE_REL
CP89R1_SOURCE_GIT_BLOB=$SOURCE_BLOB
CP89R1_SOURCE_COMMIT=$SOURCE_REV
PYTHON_RUNTIME=$PYTHON_BIN
CP37_INPUT=$CP37
CP37_BYTES=$CP37_BYTES
CP37_SHA256=$CP37_SHA256
CP37_ACCESS=READ_ONLY
SQLITE_QUERY_ONLY=1
REPORT_LOCAL=$REPORT
REPORT_BYTES=$REPORT_BYTES
REPORT_SHA256=$REPORT_SHA256
REPORT_GIT_BLOB=$REPORT_LOCAL_BLOB
REPORT_GITHUB_PATH=$REPORT_REMOTE_PATH
REPORT_GITHUB_BLOB=$REPORT_REMOTE_BLOB
FULL_TERMINAL_LOG_LOCAL=$LOG
FULL_TERMINAL_LOG_BYTES=$LOG_BYTES
FULL_TERMINAL_LOG_SHA256=$LOG_SHA256
FULL_TERMINAL_LOG_GIT_BLOB=$LOG_LOCAL_BLOB
FULL_TERMINAL_LOG_GITHUB_PATH=$LOG_REMOTE_PATH
FULL_TERMINAL_LOG_GITHUB_BLOB=$LOG_REMOTE_BLOB
FULL_TERMINAL_LOG_BYTE_READBACK=VERIFIED
CP88_ARTIFACTS=VERIFIED
CP89_FAILED_RUN_LOG_AND_RECEIPT=VERIFIED
CP89R1_SOURCE_LOCAL_AND_GITHUB=VERIFIED
WORKLOG_LOCAL_AND_GITHUB=VERIFIED_AT_START
REPOSITORY_ROOT_ENTRIES_UNCHANGED=$ROOT_BEFORE
J_TXT_BLOB_UNCHANGED=$JTXT_BEFORE
CORE_READ=NO
NEW_CORE_CAPTURE=NO
LIVE_PROCESS_ACCESS=NO
IDA_ACCESS=NO
IDA_CHANGED=NO
GAME_MEMORY_WRITTEN=NO
EOF

archive_file "$RECEIPT" "Archive CP89R1 finalization receipt"
RECEIPT_REMOTE_PATH="$ARCHIVE_PATH"
RECEIPT_REMOTE_BLOB="$ARCHIVE_BLOB"

ROOT_AFTER="$(gh api "repos/$REPO/contents/" --jq '[.[].name] | sort | join("|")')"
JTXT_AFTER="$(gh api "repos/$REPO/contents/j.txt?ref=main" --jq '.sha')"
TREE_AFTER="$(gh api "repos/$REPO/branches/main" --jq '.commit.commit.tree.sha')"
TRUNCATED_AFTER="$(gh api "repos/$REPO/git/trees/$TREE_AFTER?recursive=1" --jq '.truncated')"
TREE_COUNT_AFTER="$(gh api "repos/$REPO/git/trees/$TREE_AFTER?recursive=1" --jq '.tree | length')"
test "$ROOT_AFTER" = "$ROOT_BEFORE"
test "$JTXT_AFTER" = "$JTXT_BEFORE"
test "$TRUNCATED_AFTER" = "false"

echo "CP88_ARCHIVE_FINALIZATION=VERIFIED"
echo "CP89_FAILED_RUN_LOG_AND_RECEIPT=VERIFIED"
echo "CP89R1_SOURCE_LOCAL_AND_GITHUB=VERIFIED"
echo "CP89R1_REPORT_GITHUB_PATH=$REPORT_REMOTE_PATH"
echo "CP89R1_TERMINAL_LOG_GITHUB_PATH=$LOG_REMOTE_PATH"
echo "CP89R1_FINALIZATION_RECEIPT_GITHUB_PATH=$RECEIPT_REMOTE_PATH"
echo "CP89R1_FINALIZATION_RECEIPT_GIT_BLOB=$RECEIPT_REMOTE_BLOB"
echo "REPOSITORY_ROOT_ENTRIES_UNCHANGED=YES"
echo "REPOSITORY_J_TXT_BLOB_UNCHANGED=$JTXT_AFTER"
echo "REPOSITORY_RECURSIVE_TREE_COUNT=$TREE_COUNT_AFTER"
echo "REPOSITORY_RECURSIVE_TREE_TRUNCATED=false"
if [[ "$RUN_RC" -eq 0 ]]; then
    echo "CP89R1_ARCHIVE_FINAL_STATUS=PASS"
else
    echo "CP89R1_ARCHIVE_FINAL_STATUS=ARTIFACTS_ARCHIVED_ANALYSIS_FAILED"
fi
exit "$RUN_RC"
