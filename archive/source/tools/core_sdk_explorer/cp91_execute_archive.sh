#!/bin/bash
set -Eeuo pipefail

REPO="skirkzhdimenya-source/neznay"
A="$HOME/SilverPalace_Core_SDK_Archive"
S="$A/archive/source/tools/core_sdk_explorer"
D="$A/archive/docs"
R="$A/archive/reports/probes"
W="$(mktemp -d /tmp/SilverPalace_CP91.XXXXXX)"
trap 'rm -rf "$W"' EXIT
mkdir -p "$S" "$D" "$R"

WORKLOG_REL="archive/docs/SILVER_PALACE_CORE_SDK_EXPLORER_WORKLOG.md"
WORKLOG="$A/$WORKLOG_REL"
WORKLOG_REV="2f8486632abb48068ea7c1c35feb85f4562362b1"
WORKLOG_BLOB="ffe1f566f9e858e2f49e261c5c06a4e1eee76026"

SOURCE_REL="archive/source/tools/core_sdk_explorer/uenum_cpp_type_fname_data_recon_cp91.py"
SOURCE_REV="85aa2456709b0a1545e863ba344b049dcc93faa8"
SOURCE_BLOB="dbefc5d80fb35a1a3cdf55a47cf34d12f7723332"
SOURCE="$A/$SOURCE_REL"

RUNNER_REL="archive/source/tools/core_sdk_explorer/cp91_execute_archive.sh"

CP88_REV="7354fb5ed254ce40631772a74c7cf1ddfa0018c5"
CP88_REL="archive/source/tools/core_sdk_explorer/uenum_tail_storage_recon_cp88.py"
CP88_BLOB="68116e994919bb41f931f331434259f44c7af785"
CP1_REL="archive/source/tools/core_sdk_explorer/core_address_space_probe.py"
CP1_BLOB="f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147"
CP3_REL="archive/source/tools/core_sdk_explorer/guobjectarray_discovery_probe.py"
CP3_BLOB="4bb17b8beb7ac35745a1a78aff1e6d4628077838"
CP6_REL="archive/source/tools/core_sdk_explorer/uobject_registry_full_export.py"
CP6_BLOB="63526cb15d679d4e9ee4d5ae8d2268493bfe3a24"

CP90_SOURCE_REL="archive/source/tools/core_sdk_explorer/uenum_split_fname_value_storage_recon_cp90r1.py"
CP90_SOURCE_REV="059e3af01d9da8f0b901d9ff449b4d95a2d80e95"
CP90_SOURCE_BLOB="1688ab9f6d04f645714f4ca8334c3d33f5023b90"
CP90_RUNNER_REL="archive/source/tools/core_sdk_explorer/cp90r1_execute_archive.sh"
CP90_RUNNER_REV="2f243e55992d8483afb95ea298152ce52b5999ac"
CP90_RUNNER_BLOB="e6356645e7be14742e552e8795b1615589c4367d"
CP90_REPORT_REL="archive/reports/probes/SilverPalace_UEnum_Split_FName_Value_Recon_CP90R1_20261224_091942_24788_ddc78005ea67dd5bb512423c576215e16d62d54e.txt"
CP90_REPORT_BLOB="ddc78005ea67dd5bb512423c576215e16d62d54e"
CP90_LOG_REL="archive/reports/probes/SilverPalace_UEnum_Split_FName_Value_Recon_CP90R1_20261224_091942_24788_terminal_02b40231b77bd10da509b98aaab7908eb83b2ea6.txt"
CP90_LOG_BLOB="02b40231b77bd10da509b98aaab7908eb83b2ea6"

CP88_REPORT_REL="archive/reports/probes/SilverPalace_UEnum_Tail_Storage_Recon_CP88_20261223_213819.txt"
CP88_REPORT_BLOB="b88823e474578020c987ea144b9a4a44643c36ed"
CP88_LOG_REL="archive/reports/probes/SilverPalace_UEnum_Tail_Storage_Recon_CP88_20261223_213819_terminal_d3d436cb21a6674fb769dfcca35806fa2ae1298d.txt"
CP88_LOG_BLOB="d3d436cb21a6674fb769dfcca35806fa2ae1298d"
CP88_RECEIPT_REL="archive/reports/probes/SilverPalace_UEnum_Tail_Storage_Recon_CP88_Finalization_20261223_213819.txt"
CP88_RECEIPT_BLOB="bcb5d72dd95303a1789e38ed6b0ae2c791717f17"
MIRROR_REL="archive/source/tools/core_sdk_explorer/mirror_cp_artifacts_from_github.py"
MIRROR_BLOB="57a4e8c7cc36d043dcafbf756cca3d86c308d94e"

CORE="$HOME/sp.multikey.core"
CORE_BYTES="11733532672"
DATA="$A/archive/data/SilverPalace_UObject_Registry_20261220.jsonl.gz"
DATA_BYTES="61276873"
DATA_SHA="ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672"

TAG="$(date '+%Y%m%d_%H%M%S')_$$"
CP90_RECEIPT="$R/SilverPalace_UEnum_CP90R1_Archival_Supplement_"${TAG}".txt"
REPORT="$R/SilverPalace_UEnum_CppType_FNameData_Recon_CP91_"${TAG}".txt"
LOG="$R/SilverPalace_UEnum_CppType_FNameData_Recon_CP91_"${TAG}"_terminal.txt"
RECEIPT="$R/SilverPalace_UEnum_CppType_FNameData_Recon_CP91_"${TAG}"_finalization.txt"
TRANSCRIPT="$W/transcript.txt"
ANALYSIS_LOG="$W/analysis.log"
PYTHON_BIN=""
exec > >(tee "$TRANSCRIPT") 2>&1

for artifact in "$CP90_RECEIPT" "$REPORT" "$LOG" "$RECEIPT"; do
    if [[ -e "$artifact" || -L "$artifact" ]]; then
        echo "REFUSING_ARTIFACT_OVERWRITE=$artifact" >&2
        exit 1
    fi
done

blob() {
    local n
    n="$(wc -c < "$1" | tr -d '[:space:]')"
    { printf 'blob %s\0' "$n"; cat "$1"; } | shasum -a 1 | awk '{print $1}'
}
sha256() { shasum -a 256 "$1" | awk '{print $1}'; }

remote_blob() {
    local v rc=0
    if v="$(gh api "repos/$REPO/contents/$1?ref=main" --jq '.sha' 2>"$W/gherr")"; then
        [[ "$v" =~ ^[0-9a-f]{40}$ ]] || { echo "INVALID_REMOTE_SHA=$1:$v" >&2; return 1; }
        printf '%s' "$v"
    else
        rc=$?
        if grep -q 'HTTP 404' "$W/gherr" || grep -q '"status":404' "$W/gherr"; then printf ''; return 0; fi
        cat "$W/gherr" >&2
        return "$rc"
    fi
}

verify_remote() {
    local local_file="$1" rel="$2" expected="$3" back="$W/back_$3"
    test -f "$local_file"
    test "$(blob "$local_file")" = "$expected"
    test "$(remote_blob "$rel")" = "$expected"
    gh api "repos/$REPO/contents/$rel?ref=main" --jq '.content' | tr -d '\n' | base64 -D > "$back"
    cmp -s "$local_file" "$back"
    test "$(blob "$back")" = "$expected"
    echo "GITHUB_BYTE_READBACK=VERIFIED:$rel"
}

sync_file() {
    local rel="$1" rev="$2" expected="$3"
    local tmp="$W/dl_$(basename "$1")"
    local dst="$A/$1"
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
    test "$(blob "$dst")" = "$expected"
    verify_remote "$dst" "$rel" "$expected"
    echo "LOCAL_ARCHIVE_SOURCE=VERIFIED:$rel"
}

archive_file() {
    local file="$1" message="$2"
    local base stem b p old encoded back
    base="$(basename "$file")"
    stem="$(basename "$base" .txt)"
    b="$(blob "$file")"
    stem="$(printf '%s' "$stem" | sed 's/__*/_/g')"
    p="archive/reports/probes/"${stem}"_"${b}".txt"
    old="$(remote_blob "$p")"
    if [[ -n "$old" && "$old" != "$b" ]]; then
        echo "REAL_BLOB_COLLISION=$p:$old" >&2
        return 1
    fi
    if [[ -z "$old" ]]; then
        encoded="$(base64 < "$file" | tr -d '\n')"
        old="$(gh api --method PUT "repos/$REPO/contents/$p" \
            -f "message=$message" -f "branch=main" -f "content=$encoded" --jq '.content.sha')"
    fi
    test "$old" = "$b"
    back="$W/archive_$b"
    gh api "repos/$REPO/contents/$p?ref=main" --jq '.content' | tr -d '\n' | base64 -D > "$back"
    cmp -s "$file" "$back"
    test "$(blob "$back")" = "$b"
    ARCHIVE_PATH="$p"
    ARCHIVE_BLOB="$b"
    ARCHIVE_BYTES="$(wc -c < "$file" | tr -d '[:space:]')"
    ARCHIVE_SHA256="$(sha256 "$file")"
    echo "ARCHIVED=$p BYTES=$ARCHIVE_BYTES SHA256=$ARCHIVE_SHA256 GIT_BLOB=$b BYTE_READBACK=VERIFIED"
}

echo "=== CP91 READ-ONLY EXECUTION ==="
echo "TAG=$TAG"
gh auth status
test -f "$CORE"
test "$(wc -c < "$CORE" | tr -d '[:space:]')" = "$CORE_BYTES"
test -f "$DATA"
test "$(wc -c < "$DATA" | tr -d '[:space:]')" = "$DATA_BYTES"
test "$(sha256 "$DATA")" = "$DATA_SHA"
echo "EXISTING_CORE_IDENTITY=VERIFIED"
echo "REGISTRY_DATASET_IDENTITY=VERIFIED"

ROOT_BEFORE="$(gh api "repos/$REPO/contents/" --jq '[.[].name] | sort | join("|")')"
J_BEFORE="$(gh api "repos/$REPO/contents/j.txt?ref=main" --jq '.sha')"
TREE_BEFORE="$(gh api "repos/$REPO/branches/main" --jq '.commit.commit.tree.sha')"
test "$(gh api "repos/$REPO/git/trees/$TREE_BEFORE?recursive=1" --jq '.truncated')" = "false"
test "$ROOT_BEFORE" = "SilverPalace_FFieldClass_Registration_Callback_Flow_CP77_20261223_090620_63079.txt|archive|j.txt"
echo "REPOSITORY_ROOT_INVARIANTS=VERIFIED"
echo "J_TXT_START_BLOB=$J_BEFORE"

echo "=== SYNC PINNED INPUTS, PRODUCERS AND PRIOR EVIDENCE ==="
sync_file "$SOURCE_REL" "$SOURCE_REV" "$SOURCE_BLOB"
sync_file "$CP88_REL" "$CP88_REV" "$CP88_BLOB"
sync_file "$CP1_REL" "$CP88_REV" "$CP1_BLOB"
sync_file "$CP3_REL" "$CP88_REV" "$CP3_BLOB"
sync_file "$CP6_REL" "$CP88_REV" "$CP6_BLOB"
sync_file "$CP90_SOURCE_REL" "$CP90_SOURCE_REV" "$CP90_SOURCE_BLOB"
sync_file "$CP90_RUNNER_REL" "$CP90_RUNNER_REV" "$CP90_RUNNER_BLOB"
sync_file "$CP90_REPORT_REL" "main" "$CP90_REPORT_BLOB"
sync_file "$CP90_LOG_REL" "main" "$CP90_LOG_BLOB"
sync_file "$CP88_REPORT_REL" "main" "$CP88_REPORT_BLOB"
sync_file "$CP88_LOG_REL" "main" "$CP88_LOG_BLOB"
sync_file "$CP88_RECEIPT_REL" "main" "$CP88_RECEIPT_BLOB"
sync_file "$MIRROR_REL" "main" "$MIRROR_BLOB"

RUNNER_BLOB="$(blob "$0")"
if [[ -f "$A/$RUNNER_REL" ]]; then
    test "$(blob "$A/$RUNNER_REL")" = "$RUNNER_BLOB"
    cmp -s "$0" "$A/$RUNNER_REL"
else
    cp "$0" "$A/$RUNNER_REL"
fi
verify_remote "$A/$RUNNER_REL" "$RUNNER_REL" "$RUNNER_BLOB"
echo "LOCAL_AND_GITHUB_RUNNER=VERIFIED"

echo "=== SYNC WORKLOG BASE ==="
curl -fsSL "https://raw.githubusercontent.com/$REPO/$WORKLOG_REV/$WORKLOG_REL" -o "$W/worklog_base.md"
test "$(blob "$W/worklog_base.md")" = "$WORKLOG_BLOB"
if [[ -f "$WORKLOG" ]]; then
    LOCAL_WORKLOG_BLOB="$(blob "$WORKLOG")"
    if [[ "$LOCAL_WORKLOG_BLOB" = "$WORKLOG_BLOB" ]]; then
        cmp -s "$WORKLOG" "$W/worklog_base.md"
    elif [[ "$LOCAL_WORKLOG_BLOB" = "7cd83449261a01b37918aa90def67e7b30a47b78" || "$LOCAL_WORKLOG_BLOB" = "357b73bb151008cde7ba983c7de46ac69a0fe5a1" || "$LOCAL_WORKLOG_BLOB" = "dc02322cc181811762415bb6b84cf3e6f19c9ded" || "$LOCAL_WORKLOG_BLOB" = "41ef37cf6d513b23e932391bd5046c03a5edaec0" || "$LOCAL_WORKLOG_BLOB" = "555f09c07d097b211e1118bccdac33df987639a5" ]]; then
        cp "$W/worklog_base.md" "$WORKLOG"
    else
        echo "LOCAL_WORKLOG_CONFLICT=$LOCAL_WORKLOG_BLOB" >&2
        exit 1
    fi
else
    cp "$W/worklog_base.md" "$WORKLOG"
fi
test "$(remote_blob "$WORKLOG_REL")" = "$WORKLOG_BLOB"
cmp -s "$WORKLOG" "$W/worklog_base.md"
echo "WORKLOG_BASE=VERIFIED"

echo "=== CREATE CP90R1 ARCHIVAL SUPPLEMENT ==="
cat > "$CP90_RECEIPT" <<EOF
CP90R1 POST-RUN ARCHIVAL SUPPLEMENT
===================================
STATUS=SUPPLEMENT_ONLY
ORIGINAL_ANALYSIS_STATUS=PASS
ORIGINAL_ANALYSIS_EXIT_CODE=0
RUN_TAG=20261224_091942_24788
SOURCE_PATH=$CP90_SOURCE_REL
SOURCE_GIT_BLOB=$CP90_SOURCE_BLOB
SOURCE_COMMIT=$CP90_SOURCE_REV
REPORT_PATH=$CP90_REPORT_REL
REPORT_GIT_BLOB=$CP90_REPORT_BLOB
TERMINAL_LOG_PATH=$CP90_LOG_REL
TERMINAL_LOG_GIT_BLOB=$CP90_LOG_BLOB
REPORT_AND_LOG_GITHUB_BYTE_READBACK=VERIFIED
LOCAL_REPORT_AND_LOG_COPIES=VERIFIED_BY_THIS_RUNNER
ORIGINAL_CP90R1_FINALIZATION_RECEIPT=NOT_PRESENT_IN_CURRENT_GITHUB_TREE
ORIGINAL_CP90R1_LOCAL_MANIFEST_READBACK=NOT_PROVEN_BY_SHARED_TERMINAL_LOG
INTERPRETATION=653_ROWS_HAD_DECODABLE_FNAME_NAMES_ONLY; NUMERIC_VALUES_WERE_NOT_VALIDATED
UENUM_NAME_VALUE_PAIRS_VALIDATED=NO
UENUM_VALUES_STORAGE=UNKNOWN
CP91_FOLLOWUP=CPP_TYPE_AND_FNAME_DATA_FIELD_RECONNAISSANCE
CORE_MODIFIED=NO
NEW_CORE_CAPTURE=NO
PROCESS_ATTACHED=NO
LIVE_PROCESS_MEMORY_READ=NO
GAME_MEMORY_WRITTEN=NO
IDA_OPENED=NO
IDA_MODIFIED=NO
SQLITE_OPENED=NO
EOF
archive_file "$CP90_RECEIPT" "Archive CP90R1 post-run archival supplement"
CP90_RECEIPT_PATH="$ARCHIVE_PATH"
CP90_RECEIPT_BLOB_LOCAL="$(blob "$CP90_RECEIPT")"
CP90_RECEIPT_BYTES="$ARCHIVE_BYTES"
CP90_RECEIPT_SHA256="$ARCHIVE_SHA256"

echo "=== LOCATE PYTHON ==="
for name in python3 python3.15 python3.14 python3.13 python3.12 python3.11 python; do
    candidate="$(command -v "$name" 2>/dev/null || true)"
    if [[ -n "$candidate" && -x "$candidate" ]]; then PYTHON_BIN="$candidate"; break; fi
done
if [[ -z "$PYTHON_BIN" ]]; then
    for candidate in /opt/homebrew/bin/python3 /opt/homebrew/bin/python3.15 /opt/homebrew/bin/python3.14 /opt/homebrew/bin/python3.13 /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.11 /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do
        if [[ -x "$candidate" ]]; then PYTHON_BIN="$candidate"; break; fi
    done
fi
test -n "$PYTHON_BIN"
echo "PYTHON_RUNTIME=$PYTHON_BIN"
"$PYTHON_BIN" --version

echo "=== COMPILE, SELF-TEST AND RUN CP91 ==="
set +e
(
    PYTHONPYCACHEPREFIX="$W/pycache" "$PYTHON_BIN" -m py_compile "$SOURCE" &&
    echo "CP91_PY_COMPILE=PASS" &&
    "$PYTHON_BIN" "$SOURCE" --self-test &&
    SP_REPORT_TAG="$TAG" "$PYTHON_BIN" "$SOURCE"
) > "$ANALYSIS_LOG" 2>&1
RUN_RC=$?
set -e
cat "$ANALYSIS_LOG"
echo "CP91_EXECUTION_EXIT_CODE=$RUN_RC"

if [[ ! -f "$REPORT" ]]; then
    {
        echo "SILVER PALACE UENUM CppType / FNameData FIELD RECONNAISSANCE — CP91"
        echo "RUN_STATUS=FAILED_BEFORE_REPORT"
        cat "$ANALYSIS_LOG"
    } > "$REPORT"
fi
test "$(wc -c < "$CORE" | tr -d '[:space:]')" = "$CORE_BYTES"
test "$(sha256 "$DATA")" = "$DATA_SHA"
echo "CORE_SIZE_AFTER=UNCHANGED"
echo "REGISTRY_SHA_AFTER=UNCHANGED"

archive_file "$REPORT" "Archive CP91 UEnum CppType and FNameData report"
REPORT_PATH_REMOTE="$ARCHIVE_PATH"
REPORT_GIT_BLOB="$(blob "$REPORT")"
REPORT_BYTES="$ARCHIVE_BYTES"
REPORT_SHA256="$ARCHIVE_SHA256"

echo "=== CREATE AND ARCHIVE COMPLETE TERMINAL LOG ==="
sync
cp "$TRANSCRIPT" "$LOG"
archive_file "$LOG" "Archive CP91 full terminal log"
LOG_PATH_REMOTE="$ARCHIVE_PATH"
LOG_GIT_BLOB="$(blob "$LOG")"
LOG_BYTES="$ARCHIVE_BYTES"
LOG_SHA256="$ARCHIVE_SHA256"

if [[ "$RUN_RC" -eq 0 ]]; then ANALYSIS_STATUS="PASS"; else ANALYSIS_STATUS="FAILED"; fi
cat > "$RECEIPT" <<EOF
SILVER PALACE CORE SDK EXPLORER — CP91 FINALIZATION RECEIPT
===========================================================
CP91_STATUS=$ANALYSIS_STATUS
CP91_EXIT_CODE=$RUN_RC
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
CORE_BYTES_AFTER=$CORE_BYTES
REGISTRY_PATH=$DATA
REGISTRY_BYTES=$DATA_BYTES
REGISTRY_SHA256=$DATA_SHA
CP90R1_ARCHIVAL_SUPPLEMENT=$CP90_RECEIPT_PATH
CP90R1_ARCHIVAL_SUPPLEMENT_BLOB=$CP90_RECEIPT_BLOB_LOCAL
CP90R1_REPORT=$CP90_REPORT_REL
CP90R1_REPORT_BLOB=$CP90_REPORT_BLOB
CP90R1_LOG=$CP90_LOG_REL
CP90R1_LOG_BLOB=$CP90_LOG_BLOB
REPORT_LOCAL=$REPORT
REPORT_BYTES=$REPORT_BYTES
REPORT_SHA256=$REPORT_SHA256
REPORT_GIT_BLOB=$REPORT_GIT_BLOB
REPORT_GITHUB=$REPORT_PATH_REMOTE
TERMINAL_LOG_LOCAL=$LOG
TERMINAL_LOG_BYTES=$LOG_BYTES
TERMINAL_LOG_SHA256=$LOG_SHA256
TERMINAL_LOG_GIT_BLOB=$LOG_GIT_BLOB
TERMINAL_LOG_GITHUB=$LOG_PATH_REMOTE
LOCAL_ARCHIVE_REPORT=VERIFIED
LOCAL_ARCHIVE_TERMINAL_LOG=VERIFIED
GITHUB_REPORT_LOG_READBACK=VERIFIED
UENUM_VALUES_STORAGE=UNVALIDATED_UNLESS_REPORT_PROVES_OTHERWISE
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
archive_file "$RECEIPT" "Archive CP91 finalization receipt"
RECEIPT_PATH_REMOTE="$ARCHIVE_PATH"
RECEIPT_GIT_BLOB="$(blob "$RECEIPT")"
RECEIPT_BYTES="$ARCHIVE_BYTES"
RECEIPT_SHA256="$ARCHIVE_SHA256"

echo "=== UPDATE WORKLOG ==="
test "$(remote_blob "$WORKLOG_REL")" = "$WORKLOG_BLOB"
cp "$WORKLOG" "$W/worklog_updated.md"
cat >> "$W/worklog_updated.md" <<EOF

## CP90R1 archival supplement and CP91 execution ($TAG)

- CP90R1 report and terminal log were verified from GitHub and synchronized locally with exact Git blob and byte checks. The original finalization receipt was absent from the current GitHub tree; this runner added a clearly labelled archival supplement without rewriting historical artifacts.
- CP90R1 remains execution PASS only. Its name-decode hits do not validate numeric values. The +0x30 candidate is consistent with a CppType FString; +0x40 is tested separately by CP91.
- CP90R1 supplement: \`$CP90_RECEIPT_PATH\`; bytes \`$CP90_RECEIPT_BYTES\`; SHA-256 \`$CP90_RECEIPT_SHA256\`; Git blob \`$CP90_RECEIPT_BLOB_LOCAL\`.
- CP91 source: \`$SOURCE_REL\`; Git blob \`$SOURCE_BLOB\`; immutable source commit \`$SOURCE_REV\`.
- CP91 status: \`$ANALYSIS_STATUS\`; exit code \`$RUN_RC\`.
- CP91 report: \`$REPORT_PATH_REMOTE\`; bytes \`$REPORT_BYTES\`; SHA-256 \`$REPORT_SHA256\`; Git blob \`$REPORT_GIT_BLOB\`.
- CP91 finalization receipt: \`$RECEIPT_PATH_REMOTE\`; bytes \`$RECEIPT_BYTES\`; SHA-256 \`$RECEIPT_SHA256\`; Git blob \`$RECEIPT_GIT_BLOB\`.
- CP91 terminal log: \`$LOG_PATH_REMOTE\`; bytes \`$LOG_BYTES\`; SHA-256 \`$LOG_SHA256\`; Git blob \`$LOG_GIT_BLOB\`.
- All CP91 core access was O_RDONLY / ACCESS_READ; no new capture, process attach, live read, game write, IDA or SQLite access.
- \`UENUM_VALUES_STORAGE\` remains \`UNKNOWN\` unless CP91 independently supports the numeric array.
EOF
jq -n --rawfile content "$W/worklog_updated.md" \
    --arg message "Record CP90R1 archival supplement and CP91 UEnum reconnaissance" \
    --arg branch "main" --arg sha "$WORKLOG_BLOB" \
    '{message:$message,branch:$branch,sha:$sha,content:($content|@base64)}' > "$W/worklog_payload.json"
WORKLOG_COMMIT="$(gh api --method PUT "repos/$REPO/contents/$WORKLOG_REL" --input "$W/worklog_payload.json" --jq '.commit.sha')"
WORKLOG_NEW_BLOB="$(blob "$W/worklog_updated.md")"
test "$(remote_blob "$WORKLOG_REL")" = "$WORKLOG_NEW_BLOB"
gh api "repos/$REPO/contents/$WORKLOG_REL?ref=main" --jq '.content' | tr -d '\n' | base64 -D > "$W/worklog_readback.md"
cmp -s "$W/worklog_updated.md" "$W/worklog_readback.md"
test "$(blob "$W/worklog_readback.md")" = "$WORKLOG_NEW_BLOB"
cp "$W/worklog_updated.md" "$WORKLOG"
cmp -s "$WORKLOG" "$W/worklog_readback.md"
echo "WORKLOG_COMMIT=$WORKLOG_COMMIT"
echo "WORKLOG_GIT_BLOB=$WORKLOG_NEW_BLOB"
echo "WORKLOG_LOCAL_AND_GITHUB_READBACK=VERIFIED"

echo "=== MIRROR COMPLETE CP ARTIFACT SET LOCALLY ==="
"$PYTHON_BIN" "$A/$MIRROR_REL" --dry-run
"$PYTHON_BIN" "$A/$MIRROR_REL"
test -f "$A/MANIFEST.json"
MANIFEST_BYTES="$(wc -c < "$A/MANIFEST.json" | tr -d '[:space:]')"
MANIFEST_SHA256="$(sha256 "$A/MANIFEST.json")"
jq -e --arg p "$REPORT_PATH_REMOTE" '[.artifacts[].repository_path] | index($p) != null' "$A/MANIFEST.json" >/dev/null
jq -e --arg p "$LOG_PATH_REMOTE" '[.artifacts[].repository_path] | index($p) != null' "$A/MANIFEST.json" >/dev/null
jq -e --arg p "$RECEIPT_PATH_REMOTE" '[.artifacts[].repository_path] | index($p) != null' "$A/MANIFEST.json" >/dev/null
jq -e --arg p "$CP90_RECEIPT_PATH" '[.artifacts[].repository_path] | index($p) != null' "$A/MANIFEST.json" >/dev/null
echo "LOCAL_MANIFEST_PATH=$A/MANIFEST.json"
echo "LOCAL_MANIFEST_BYTES=$MANIFEST_BYTES"
echo "LOCAL_MANIFEST_SHA256=$MANIFEST_SHA256"
echo "LOCAL_MANIFEST_STATUS=VERIFIED"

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
echo "CP90R1_SUPPLEMENT_GITHUB=$CP90_RECEIPT_PATH"
echo "CP91_REPORT_GITHUB=$REPORT_PATH_REMOTE"
echo "CP91_LOG_GITHUB=$LOG_PATH_REMOTE"
echo "CP91_RECEIPT_GITHUB=$RECEIPT_PATH_REMOTE"
echo "CP91_RECEIPT_GIT_BLOB=$RECEIPT_GIT_BLOB"
echo "LOCAL_ARCHIVE_STATUS=VERIFIED"
echo "GITHUB_ARCHIVE_STATUS=SUCCESS"
if [[ "$RUN_RC" -eq 0 ]]; then
    echo "CP91_ARCHIVE_FINAL_STATUS=PASS"
else
    echo "CP91_ARCHIVE_FINAL_STATUS=ARTIFACTS_ARCHIVED_ANALYSIS_FAILED"
fi
exit "$RUN_RC"
