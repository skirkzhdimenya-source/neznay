#!/bin/bash
set -Eeuo pipefail

REPO="skirkzhdimenya-source/neznay"
A="$HOME/SilverPalace_Core_SDK_Archive"
S="$A/archive/source/tools/core_sdk_explorer"
R="$A/archive/reports/probes"
DATA="$A/archive/data"
W="$(mktemp -d /tmp/SilverPalace_CP92.XXXXXX)"
trap 'rm -rf "$W"' EXIT
mkdir -p "$S" "$R" "$DATA"

SOURCE_REL="archive/source/tools/core_sdk_explorer/uenum_tarray_fname_int64_recon_cp92.py"
SOURCE_REV="a597ac4c5efccc3886cbe6ffbf554aa21ffbc9ee"
SOURCE_BLOB="37c1f95850ac174bcd375683c64734d501cffdd5"
SOURCE="$A/$SOURCE_REL"
RUNNER_REL="archive/source/tools/core_sdk_explorer/cp92_execute_archive.sh"

CP88_REV="7354fb5ed254ce40631772a74c7cf1ddfa0018c5"
CP88_REL="archive/source/tools/core_sdk_explorer/uenum_tail_storage_recon_cp88.py"
CP88_BLOB="68116e994919bb41f931f331434259f44c7af785"
CP1_REL="archive/source/tools/core_sdk_explorer/core_address_space_probe.py"
CP1_BLOB="f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147"
CP3_REL="archive/source/tools/core_sdk_explorer/guobjectarray_discovery_probe.py"
CP3_BLOB="4bb17b8beb7ac35745a1a78aff1e6d4628077838"
CP6_REL="archive/source/tools/core_sdk_explorer/uobject_registry_full_export.py"
CP6_BLOB="63526cb15d679d4e9ee4d5ae8d2268493bfe3a24"

CP91_REV="85aa2456709b0a1545e863ba344b049dcc93faa8"
CP91_REL="archive/source/tools/core_sdk_explorer/uenum_cpp_type_fname_data_recon_cp91.py"
CP91_BLOB="dbefc5d80fb35a1a3cdf55a47cf34d12f7723332"

MIRROR_REV="66015212c0b10145872bd8fb957d2fe2c6cf2f81"
MIRROR_REL="archive/source/tools/core_sdk_explorer/mirror_cp_artifacts_from_github.py"
MIRROR_BLOB="57a4e8c7cc36d043dcafbf756cca3d86c308d94e"

WORKLOG_REL="archive/docs/SILVER_PALACE_CORE_SDK_EXPLORER_WORKLOG.md"
WORKLOG="$A/$WORKLOG_REL"
CORE="$HOME/sp.multikey.core"
CORE_BYTES="11733532672"
REGISTRY="$A/archive/data/SilverPalace_UObject_Registry_20261220.jsonl.gz"
REGISTRY_BYTES="61276873"
REGISTRY_SHA="ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672"

TAG="$(date '+%Y%m%d_%H%M%S')_$$"
REPORT="$R/SilverPalace_UEnum_TArray_FName_Int64_Recon_CP92_$TAG.txt"
EXPORT="$DATA/SilverPalace_UEnum_TArray_FName_Int64_CP92_$TAG.jsonl.gz"
LOG="$R/SilverPalace_UEnum_TArray_FName_Int64_Recon_CP92_$TAG"_terminal.txt
RECEIPT="$R/SilverPalace_UEnum_TArray_FName_Int64_Recon_CP92_$TAG"_finalization.txt
TRANSCRIPT="$W/transcript.txt"
ANALYSIS_LOG="$W/analysis.log"
PYTHON_BIN=""

exec > >(tee "$TRANSCRIPT") 2>&1

blob() {
    local n
    n="$(wc -c < "$1" | tr -d '[:space:]')"
    { printf 'blob %s\0' "$n"; cat "$1"; } | shasum -a 1 | awk '{print $1}'
}

sha256() {
    shasum -a 256 "$1" | awk '{print $1}'
}

remote_blob() {
    local value
    if value="$(gh api "repos/$REPO/contents/$1?ref=main" --jq '.sha' 2>"$W/gherr")"; then
        [[ "$value" =~ ^[0-9a-f]{40}$ ]] || {
            echo "INVALID_REMOTE_BLOB=$1:$value" >&2
            return 1
        }
        printf '%s' "$value"
    else
        if grep -q 'HTTP 404' "$W/gherr" || grep -q '"status":404' "$W/gherr"; then
            printf ''
            return 0
        fi
        cat "$W/gherr" >&2
        return 1
    fi
}

verify_remote() {
    local file="$1"
    local rel="$2"
    local expected="$3"
    local back="$W/readback_$expected"
    test -f "$file"
    test "$(blob "$file")" = "$expected"
    test "$(remote_blob "$rel")" = "$expected"
    gh api "repos/$REPO/contents/$rel?ref=main" --jq '.content' | tr -d '\n' | base64 -D > "$back"
    cmp -s "$file" "$back"
    test "$(blob "$back")" = "$expected"
    echo "GITHUB_BYTE_READBACK=VERIFIED:$rel"
}

sync_file() {
    local rel="$1"
    local rev="$2"
    local expected="$3"
    local tmp="$W/download_$(basename "$rel")"
    local dst="$A/$rel"
    curl -fsSL "https://raw.githubusercontent.com/$REPO/$rev/$rel" -o "$tmp"
    test "$(blob "$tmp")" = "$expected"
    if [[ -f "$dst" ]]; then
        test "$(blob "$dst")" = "$expected"
        cmp -s "$dst" "$tmp"
    else
        mkdir -p "$(dirname "$dst")"
        cp "$tmp" "$dst"
    fi
    cmp -s "$dst" "$tmp"
    verify_remote "$dst" "$rel" "$expected"
    echo "LOCAL_ARCHIVE_SOURCE=VERIFIED:$rel"
}

archive_file() {
    local file="$1"
    local base_rel="$2"
    local base stem ext dir b rel old encoded copy
    base="$(basename "$base_rel")"
    stem="$(printf '%s' "$base" | sed 's/\.[^.]*$//')"
    ext="$(printf '%s' "$base" | sed 's/^.*\(\.[^.]*\)$/\1/')"
    dir="$(dirname "$base_rel")"
    b="$(blob "$file")"
    rel="$dir/$stem""_$b""$ext"
    old="$(remote_blob "$rel")"
    if [[ -n "$old" && "$old" != "$b" ]]; then
        echo "REAL_BLOB_COLLISION=$rel:$old" >&2
        return 1
    fi
    if [[ -z "$old" ]]; then
        encoded="$(base64 < "$file" | tr -d '\n')"
        jq -n --arg message "Archive CP92 artifact $(basename "$file")" \
            --arg branch "main" --arg content "$encoded" \
            '{message:$message,branch:$branch,content:$content}' > "$W/archive_payload.json"
        old="$(gh api --method PUT "repos/$REPO/contents/$rel" \
            --input "$W/archive_payload.json" --jq '.content.sha')"
    fi
    test "$old" = "$b"
    copy="$A/$rel"
    mkdir -p "$(dirname "$copy")"
    if [[ -e "$copy" || -L "$copy" ]]; then
        test -f "$copy"
        test "$(blob "$copy")" = "$b"
        cmp -s "$file" "$copy"
    else
        cp "$file" "$copy"
    fi
    verify_remote "$copy" "$rel" "$b"
    ARCHIVE_PATH="$rel"
    ARCHIVE_BLOB="$b"
    ARCHIVE_BYTES="$(wc -c < "$file" | tr -d '[:space:]')"
    ARCHIVE_SHA256="$(sha256 "$file")"
    echo "ARCHIVED=$rel BYTES=$ARCHIVE_BYTES SHA256=$ARCHIVE_SHA256 GIT_BLOB=$b BYTE_READBACK=VERIFIED"
}

verify_manifest_path() {
    jq -e --arg p "$1" '[.artifacts[].repository_path] | index($p) != null' "$A/MANIFEST.json" >/dev/null
}

echo "=== CP92 READ-ONLY EXECUTION ==="
echo "TAG=$TAG"
gh auth status
test -f "$CORE"
test "$(wc -c < "$CORE" | tr -d '[:space:]')" = "$CORE_BYTES"
test -f "$REGISTRY"
test "$(wc -c < "$REGISTRY" | tr -d '[:space:]')" = "$REGISTRY_BYTES"
test "$(sha256 "$REGISTRY")" = "$REGISTRY_SHA"
echo "EXISTING_CORE_IDENTITY=VERIFIED"
echo "REGISTRY_DATASET_IDENTITY=VERIFIED"

ROOT_BEFORE="$(gh api "repos/$REPO/contents/" --jq '[.[].name] | sort | join("|")')"
J_BEFORE="$(gh api "repos/$REPO/contents/j.txt?ref=main" --jq '.sha')"
test "$ROOT_BEFORE" = "SilverPalace_FFieldClass_Registration_Callback_Flow_CP77_20261223_090620_63079.txt|archive|j.txt"
TREE_BEFORE="$(gh api "repos/$REPO/branches/main" --jq '.commit.commit.tree.sha')"
test "$(gh api "repos/$REPO/git/trees/$TREE_BEFORE?recursive=1" --jq '.truncated')" = "false"
echo "REPOSITORY_ROOT_INVARIANTS=VERIFIED"
echo "J_TXT_START_BLOB=$J_BEFORE"

echo "=== SYNC PINNED CP92 INPUTS ==="
sync_file "$SOURCE_REL" "$SOURCE_REV" "$SOURCE_BLOB"
sync_file "$CP88_REL" "$CP88_REV" "$CP88_BLOB"
sync_file "$CP1_REL" "$CP88_REV" "$CP1_BLOB"
sync_file "$CP3_REL" "$CP88_REV" "$CP3_BLOB"
sync_file "$CP6_REL" "$CP88_REV" "$CP6_BLOB"
sync_file "$CP91_REL" "$CP91_REV" "$CP91_BLOB"
sync_file "$MIRROR_REL" "$MIRROR_REV" "$MIRROR_BLOB"

RUNNER_BLOB="$(blob "$0")"
if [[ -f "$A/$RUNNER_REL" ]]; then
    LOCAL_RUNNER_BLOB="$(blob "$A/$RUNNER_REL")"
    if [[ "$LOCAL_RUNNER_BLOB" = "$RUNNER_BLOB" ]]; then
        cmp -s "$0" "$A/$RUNNER_REL"
    elif [[ "$LOCAL_RUNNER_BLOB" = "f3ecb2eddee80aba79ced42758a8955e4824d461" ]]; then
        cp "$0" "$A/$RUNNER_REL"
        cmp -s "$0" "$A/$RUNNER_REL"
        test "$(blob "$A/$RUNNER_REL")" = "$RUNNER_BLOB"
        echo "LOCAL_RUNNER_UPGRADE=KNOWN_CP92_PREVIOUS_BLOB_TO_PINNED_CURRENT"
    else
        echo "LOCAL_RUNNER_CONFLICT=$LOCAL_RUNNER_BLOB" >&2
        exit 1
    fi
else
    cp "$0" "$A/$RUNNER_REL"
fi
verify_remote "$A/$RUNNER_REL" "$RUNNER_REL" "$RUNNER_BLOB"
echo "LOCAL_AND_GITHUB_RUNNER=VERIFIED"

echo "=== SYNC CURRENT WORKLOG BASE ==="
WORKLOG_BASE_BLOB="$(remote_blob "$WORKLOG_REL")"
test -n "$WORKLOG_BASE_BLOB"
WORKLOG_BASE_COMMIT="$(gh api "repos/$REPO/branches/main" --jq '.commit.sha')"
curl -fsSL "https://raw.githubusercontent.com/$REPO/$WORKLOG_BASE_COMMIT/$WORKLOG_REL" -o "$W/worklog_base.md"
test "$(blob "$W/worklog_base.md")" = "$WORKLOG_BASE_BLOB"
if [[ -f "$WORKLOG" ]]; then
    LOCAL_WORKLOG_BLOB="$(blob "$WORKLOG")"
    if [[ "$LOCAL_WORKLOG_BLOB" != "$WORKLOG_BASE_BLOB" ]]; then
        case "$LOCAL_WORKLOG_BLOB" in
            ffe1f566f9e858e2f49e261c5c06a4e1eee76026|7cd83449261a01b37918aa90def67e7b30a47b78|357b73bb151008cde7ba983c7de46ac69a0fe5a1|dc02322cc181811762415bb6b84cf3e6f19c9ded|41ef37cf6d513b23e932391bd5046c03a5edaec0|555f09c07d097b211e1118bccdac33df987639a5|7c00779588e63dc6387128340a1f9886accd8ff2)
                cp "$W/worklog_base.md" "$WORKLOG"
                ;;
            *)
                echo "LOCAL_WORKLOG_CONFLICT=$LOCAL_WORKLOG_BLOB" >&2
                exit 1
                ;;
        esac
    fi
else
    cp "$W/worklog_base.md" "$WORKLOG"
fi
cmp -s "$WORKLOG" "$W/worklog_base.md"
echo "WORKLOG_BASE=VERIFIED:$WORKLOG_BASE_BLOB"

echo "=== COMPILE, SELF-TEST AND RUN CP92 ==="
for name in python3 python3.15 python3.14 python3.13 python3.12 python3.11 python; do
    candidate="$(command -v "$name" 2>/dev/null || true)"
    if [[ -n "$candidate" && -x "$candidate" ]]; then
        PYTHON_BIN="$candidate"
        break
    fi
done
if [[ -z "$PYTHON_BIN" ]]; then
    for candidate in /opt/homebrew/bin/python3 /opt/homebrew/bin/python3.15 /opt/homebrew/bin/python3.14 /opt/homebrew/bin/python3.13 /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.11 /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do
        if [[ -x "$candidate" ]]; then
            PYTHON_BIN="$candidate"
            break
        fi
    done
fi
test -n "$PYTHON_BIN"
echo "PYTHON_RUNTIME=$PYTHON_BIN"
"$PYTHON_BIN" --version

set +e
(
    cd "$S"
    PYTHONPYCACHEPREFIX="$W/pycache" "$PYTHON_BIN" -m py_compile "$SOURCE" &&
    echo "CP92_PY_COMPILE=PASS" &&
    "$PYTHON_BIN" "$SOURCE" --self-test &&
    SP_REPORT_TAG="$TAG" "$PYTHON_BIN" "$SOURCE"
) > "$ANALYSIS_LOG" 2>&1
RUN_RC=$?
set -e
cat "$ANALYSIS_LOG"
echo "CP92_EXECUTION_EXIT_CODE=$RUN_RC"

if [[ ! -f "$REPORT" ]]; then
    {
        echo "SILVER PALACE UEnum TArray FName int64 RECONNAISSANCE — CP92"
        echo "RUN_STATUS=FAILED_BEFORE_REPORT"
        cat "$ANALYSIS_LOG"
    } > "$REPORT"
fi

test "$(wc -c < "$CORE" | tr -d '[:space:]')" = "$CORE_BYTES"
test "$(sha256 "$REGISTRY")" = "$REGISTRY_SHA"
echo "CORE_SIZE_AFTER=UNCHANGED"
echo "REGISTRY_SHA_AFTER=UNCHANGED"

echo "=== ARCHIVE CP92 REPORT AND DATA EXPORT ==="
archive_file "$REPORT" "archive/reports/probes/$(basename "$REPORT")"
REPORT_REMOTE="$ARCHIVE_PATH"
REPORT_GIT_BLOB="$ARCHIVE_BLOB"
REPORT_BYTES="$ARCHIVE_BYTES"
REPORT_SHA256="$ARCHIVE_SHA256"

EXPORT_REMOTE=""
EXPORT_GIT_BLOB=""
EXPORT_BYTES=0
EXPORT_SHA256=""
if [[ -f "$EXPORT" ]]; then
    archive_file "$EXPORT" "archive/data/$(basename "$EXPORT")"
    EXPORT_REMOTE="$ARCHIVE_PATH"
    EXPORT_GIT_BLOB="$ARCHIVE_BLOB"
    EXPORT_BYTES="$ARCHIVE_BYTES"
    EXPORT_SHA256="$ARCHIVE_SHA256"
    echo "CP92_JSONL_EXPORT=ARCHIVED"
else
    echo "CP92_JSONL_EXPORT=NOT_CREATED"
fi

if [[ "$RUN_RC" -eq 0 ]]; then
    ANALYSIS_STATUS="PASS"
else
    ANALYSIS_STATUS="FAILED"
fi

echo "=== UPDATE WORKLOG WITH CP92 RESULTS ==="
test "$(remote_blob "$WORKLOG_REL")" = "$WORKLOG_BASE_BLOB"
cp "$WORKLOG" "$W/worklog_updated.md"
cat >> "$W/worklog_updated.md" <<EOF

## CP92 — UEnum TArray<FName,int64> reconnaissance ($TAG)

- CP92 source: \`$SOURCE_REL\`; Git blob \`$SOURCE_BLOB\`; immutable source commit \`$SOURCE_REV\`.
- CP92 runner: \`$RUNNER_REL\`; Git blob \`$RUNNER_BLOB\`.
- CP92 analysis status: \`$ANALYSIS_STATUS\`; process exit code \`$RUN_RC\`.
- The probe reads the existing core with O_RDONLY / ACCESS_READ, verifies all 3,243 UEnum headers and reciprocal item pointers, parses the candidate FString at +0x30, TArray header at +0x40, ECppForm candidate at +0x50, and bounded TPair<FName,int64> records.
- CP91 correction: its mode labelled MASK_LOW3 passed 7 as bit_count, clearing seven low bits rather than three. This historical result is not rewritten; CP92 does not reuse that faulty mask.
- CP91 +0x48 TaggedValues interpretation is superseded as a candidate. The same 64-bit word is now parsed as the TArray Num/Max pair; the +0x50 word is tested as ECppForm.
- CP92 report: \`$REPORT_REMOTE\`; bytes \`$REPORT_BYTES\`; SHA-256 \`$REPORT_SHA256\`; Git blob \`$REPORT_GIT_BLOB\`.
- CP92 JSONL export: \`$EXPORT_REMOTE\`; bytes \`$EXPORT_BYTES\`; SHA-256 \`$EXPORT_SHA256\`; Git blob \`$EXPORT_GIT_BLOB\`.
- Numeric values remain raw int64 observations until pair-name validity, cardinality, and numeric plausibility are checked; no SDK member names or UObject allocation extent are promoted by execution status alone.
- No core, Registry, SQLite, live process, or IDA data is written or modified.
EOF

jq -n --rawfile content "$W/worklog_updated.md" \
    --arg message "Record CP92 UEnum TArray FName int64 reconnaissance" \
    --arg branch "main" --arg sha "$WORKLOG_BASE_BLOB" \
    '{message:$message,branch:$branch,sha:$sha,content:($content|@base64)}' > "$W/worklog_payload.json"
WORKLOG_COMMIT="$(gh api --method PUT "repos/$REPO/contents/$WORKLOG_REL" --input "$W/worklog_payload.json" --jq '.commit.sha')"
WORKLOG_NEW_BLOB="$(blob "$W/worklog_updated.md")"
test "$(remote_blob "$WORKLOG_REL")" = "$WORKLOG_NEW_BLOB"
curl -fsSL "https://raw.githubusercontent.com/$REPO/$WORKLOG_COMMIT/$WORKLOG_REL" -o "$W/worklog_readback.md"
cmp -s "$W/worklog_updated.md" "$W/worklog_readback.md"
test "$(blob "$W/worklog_readback.md")" = "$WORKLOG_NEW_BLOB"
cp "$W/worklog_updated.md" "$WORKLOG"
echo "WORKLOG_COMMIT=$WORKLOG_COMMIT"
echo "WORKLOG_GIT_BLOB=$WORKLOG_NEW_BLOB"
echo "WORKLOG_LOCAL_AND_GITHUB_READBACK=VERIFIED"

echo "=== MIRROR COMPLETE CP ARTIFACT SET LOCALLY ==="
"$PYTHON_BIN" "$A/$MIRROR_REL" --dry-run
"$PYTHON_BIN" "$A/$MIRROR_REL"
test -f "$A/MANIFEST.json"
verify_manifest_path "$REPORT_REMOTE"
if [[ -n "$EXPORT_REMOTE" ]]; then verify_manifest_path "$EXPORT_REMOTE"; fi
verify_manifest_path "$SOURCE_REL"
verify_manifest_path "$RUNNER_REL"
jq -e --arg p "$WORKLOG_REL" '.artifacts | any(.repository_path == $p)' "$A/MANIFEST.json" >/dev/null
echo "LOCAL_MANIFEST_STATUS=VERIFIED_AFTER_FIRST_MIRROR"

echo "=== UPDATE WORKLOG WITH MIRROR VERIFICATION ==="
WORKLOG_REMOTE_NOW="$(remote_blob "$WORKLOG_REL")"
cp "$WORKLOG" "$W/worklog_final.md"
cat >> "$W/worklog_final.md" <<EOF

- CP92 local mirror status: \`VERIFIED\`; the mirror utility verified exact Git blobs, byte counts and SHA-256 readback for the selected CP artifacts. The final runner pass rechecks the report, export, terminal log, receipt, source, runner and this worklog in MANIFEST.json.
EOF
jq -n --rawfile content "$W/worklog_final.md" \
    --arg message "Record CP92 local archive mirror verification" \
    --arg branch "main" --arg sha "$WORKLOG_REMOTE_NOW" \
    '{message:$message,branch:$branch,sha:$sha,content:($content|@base64)}' > "$W/worklog_payload_final.json"
WORKLOG_FINAL_COMMIT="$(gh api --method PUT "repos/$REPO/contents/$WORKLOG_REL" --input "$W/worklog_payload_final.json" --jq '.commit.sha')"
WORKLOG_FINAL_BLOB="$(blob "$W/worklog_final.md")"
test "$(remote_blob "$WORKLOG_REL")" = "$WORKLOG_FINAL_BLOB"
curl -fsSL "https://raw.githubusercontent.com/$REPO/$WORKLOG_FINAL_COMMIT/$WORKLOG_REL" -o "$W/worklog_final_readback.md"
cmp -s "$W/worklog_final.md" "$W/worklog_final_readback.md"
test "$(blob "$W/worklog_final_readback.md")" = "$WORKLOG_FINAL_BLOB"
cp "$W/worklog_final.md" "$WORKLOG"
echo "WORKLOG_FINAL_COMMIT=$WORKLOG_FINAL_COMMIT"
echo "WORKLOG_FINAL_BLOB=$WORKLOG_FINAL_BLOB"
echo "WORKLOG_FINAL_READBACK=VERIFIED"

"$PYTHON_BIN" "$A/$MIRROR_REL"
verify_manifest_path "$REPORT_REMOTE"
if [[ -n "$EXPORT_REMOTE" ]]; then verify_manifest_path "$EXPORT_REMOTE"; fi
verify_manifest_path "$SOURCE_REL"
verify_manifest_path "$RUNNER_REL"
jq -e --arg p "$WORKLOG_REL" '.artifacts | any(.repository_path == $p)' "$A/MANIFEST.json" >/dev/null
echo "LOCAL_MANIFEST_STATUS=VERIFIED_AFTER_WORKLOG_FINALIZATION"

ROOT_MID="$(gh api "repos/$REPO/contents/" --jq '[.[].name] | sort | join("|")')"
J_MID="$(gh api "repos/$REPO/contents/j.txt?ref=main" --jq '.sha')"
test "$ROOT_MID" = "$ROOT_BEFORE"
test "$J_MID" = "$J_BEFORE"
TREE_MID="$(gh api "repos/$REPO/branches/main" --jq '.commit.commit.tree.sha')"
TRUNCATED_MID="$(gh api "repos/$REPO/git/trees/$TREE_MID?recursive=1" --jq '.truncated')"
TREE_COUNT_MID="$(gh api "repos/$REPO/git/trees/$TREE_MID?recursive=1" --jq '.tree | length')"
test "$TRUNCATED_MID" = "false"
echo "REPOSITORY_ROOT_ENTRIES_UNCHANGED=YES"
echo "J_TXT_BLOB_UNCHANGED=$J_MID"
echo "RECURSIVE_TREE_COUNT=$TREE_COUNT_MID"
echo "RECURSIVE_TREE_TRUNCATED=false"

echo "=== SNAPSHOT TERMINAL LOG ==="
sync
sleep 1
cp "$TRANSCRIPT" "$LOG"
archive_file "$LOG" "archive/reports/probes/$(basename "$LOG")"
LOG_REMOTE="$ARCHIVE_PATH"
LOG_GIT_BLOB="$ARCHIVE_BLOB"
LOG_BYTES="$ARCHIVE_BYTES"
LOG_SHA256="$ARCHIVE_SHA256"

echo "=== CREATE FINALIZATION RECEIPT ==="
cat > "$RECEIPT" <<EOF
SILVER PALACE CORE SDK EXPLORER — CP92 FINALIZATION RECEIPT
===========================================================
CP92_STATUS=$ANALYSIS_STATUS
CP92_EXIT_CODE=$RUN_RC
RUN_TAG=$TAG
SOURCE_PATH=$SOURCE_REL
SOURCE_BLOB=$SOURCE_BLOB
SOURCE_COMMIT=$SOURCE_REV
RUNNER_PATH=$RUNNER_REL
RUNNER_BLOB=$RUNNER_BLOB
PYTHON_RUNTIME=$PYTHON_BIN
CORE_PATH=$CORE
CORE_BYTES=$CORE_BYTES
CORE_OPEN_MODE=O_RDONLY
CORE_MMAP_ACCESS=ACCESS_READ
REGISTRY_PATH=$REGISTRY
REGISTRY_BYTES=$REGISTRY_BYTES
REGISTRY_SHA256=$REGISTRY_SHA
REPORT_LOCAL=$REPORT
REPORT_GITHUB=$REPORT_REMOTE
REPORT_BYTES=$REPORT_BYTES
REPORT_SHA256=$REPORT_SHA256
REPORT_GIT_BLOB=$REPORT_GIT_BLOB
EXPORT_LOCAL=$EXPORT
EXPORT_GITHUB=$EXPORT_REMOTE
EXPORT_BYTES=$EXPORT_BYTES
EXPORT_SHA256=$EXPORT_SHA256
EXPORT_GIT_BLOB=$EXPORT_GIT_BLOB
TERMINAL_LOG_LOCAL=$LOG
TERMINAL_LOG_GITHUB=$LOG_REMOTE
TERMINAL_LOG_BYTES=$LOG_BYTES
TERMINAL_LOG_SHA256=$LOG_SHA256
TERMINAL_LOG_GIT_BLOB=$LOG_GIT_BLOB
WORKLOG_PATH=$WORKLOG_REL
WORKLOG_GIT_BLOB=$WORKLOG_FINAL_BLOB
WORKLOG_COMMIT=$WORKLOG_FINAL_COMMIT
WORKLOG_GITHUB_READBACK=VERIFIED
LOCAL_MANIFEST_STATUS=VERIFIED_BEFORE_RECEIPT_ARCHIVE
FINAL_MANIFEST_RECHECK=REQUIRED_AFTER_RECEIPT_ARCHIVE
ROOT_ENTRIES_UNCHANGED=YES
J_TXT_BLOB_UNCHANGED=$J_BEFORE
RECURSIVE_TREE_TRUNCATED=false
CORE_MODIFIED=NO
NEW_CORE_CAPTURE=NO
PROCESS_ATTACHED=NO
LIVE_PROCESS_MEMORY_READ=NO
GAME_MEMORY_WRITTEN=NO
IDA_OPENED=NO
IDA_MODIFIED=NO
SQLITE_OPENED=NO
REGISTRY_DATASET_MODIFIED=NO
EOF
archive_file "$RECEIPT" "archive/reports/probes/$(basename "$RECEIPT")"
RECEIPT_REMOTE="$ARCHIVE_PATH"
RECEIPT_GIT_BLOB="$ARCHIVE_BLOB"
RECEIPT_BYTES="$ARCHIVE_BYTES"
RECEIPT_SHA256="$ARCHIVE_SHA256"

echo "=== FINAL MIRROR AND MANIFEST VERIFICATION ==="
"$PYTHON_BIN" "$A/$MIRROR_REL"
test -f "$A/MANIFEST.json"
verify_manifest_path "$REPORT_REMOTE"
if [[ -n "$EXPORT_REMOTE" ]]; then verify_manifest_path "$EXPORT_REMOTE"; fi
verify_manifest_path "$LOG_REMOTE"
verify_manifest_path "$RECEIPT_REMOTE"
verify_manifest_path "$SOURCE_REL"
verify_manifest_path "$RUNNER_REL"
jq -e --arg p "$WORKLOG_REL" '.artifacts | any(.repository_path == $p)' "$A/MANIFEST.json" >/dev/null
verify_remote "$A/$REPORT_REMOTE" "$REPORT_REMOTE" "$REPORT_GIT_BLOB"
if [[ -n "$EXPORT_REMOTE" ]]; then verify_remote "$A/$EXPORT_REMOTE" "$EXPORT_REMOTE" "$EXPORT_GIT_BLOB"; fi
verify_remote "$A/$LOG_REMOTE" "$LOG_REMOTE" "$LOG_GIT_BLOB"
verify_remote "$A/$RECEIPT_REMOTE" "$RECEIPT_REMOTE" "$RECEIPT_GIT_BLOB"
verify_remote "$WORKLOG" "$WORKLOG_REL" "$WORKLOG_FINAL_BLOB"

MANIFEST_BYTES="$(wc -c < "$A/MANIFEST.json" | tr -d '[:space:]')"
MANIFEST_SHA256="$(sha256 "$A/MANIFEST.json")"
MANIFEST_COUNT="$(jq '.artifact_count' "$A/MANIFEST.json")"
echo "LOCAL_MANIFEST_PATH=$A/MANIFEST.json"
echo "LOCAL_MANIFEST_BYTES=$MANIFEST_BYTES"
echo "LOCAL_MANIFEST_SHA256=$MANIFEST_SHA256"
echo "LOCAL_MANIFEST_ARTIFACT_COUNT=$MANIFEST_COUNT"
echo "LOCAL_MANIFEST_STATUS=VERIFIED"
echo "RECEIPT_GITHUB=$RECEIPT_REMOTE"
echo "RECEIPT_GIT_BLOB=$RECEIPT_GIT_BLOB"

ROOT_AFTER="$(gh api "repos/$REPO/contents/" --jq '[.[].name] | sort | join("|")')"
J_AFTER="$(gh api "repos/$REPO/contents/j.txt?ref=main" --jq '.sha')"
TREE_AFTER="$(gh api "repos/$REPO/branches/main" --jq '.commit.commit.tree.sha')"
TRUNCATED_AFTER="$(gh api "repos/$REPO/git/trees/$TREE_AFTER?recursive=1" --jq '.truncated')"
TREE_COUNT_AFTER="$(gh api "repos/$REPO/git/trees/$TREE_AFTER?recursive=1" --jq '.tree | length')"
test "$ROOT_AFTER" = "$ROOT_BEFORE"
test "$J_AFTER" = "$J_BEFORE"
test "$TRUNCATED_AFTER" = "false"
echo "REPOSITORY_ROOT_ENTRIES_UNCHANGED=YES"
echo "J_TXT_BLOB_UNCHANGED=$J_AFTER"
echo "RECURSIVE_TREE_COUNT=$TREE_COUNT_AFTER"
echo "RECURSIVE_TREE_TRUNCATED=false"
echo "CP92_REPORT_GITHUB=$REPORT_REMOTE"
echo "CP92_EXPORT_GITHUB=$EXPORT_REMOTE"
echo "CP92_LOG_GITHUB=$LOG_REMOTE"
echo "CP92_FINALIZATION_RECEIPT_GITHUB=$RECEIPT_REMOTE"
echo "LOCAL_ARCHIVE_STATUS=VERIFIED"
echo "GITHUB_ARCHIVE_STATUS=SUCCESS"
if [[ "$RUN_RC" -eq 0 ]]; then
    echo "CP92_ARCHIVE_FINAL_STATUS=PASS"
else
    echo "CP92_ARCHIVE_FINAL_STATUS=ARTIFACTS_ARCHIVED_ANALYSIS_FAILED"
fi
exit "$RUN_RC"
