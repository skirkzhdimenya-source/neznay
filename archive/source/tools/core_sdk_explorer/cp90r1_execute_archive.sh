#!/bin/bash
set -Eeuo pipefail
REPO="skirkzhdimenya-source/neznay"
A="$HOME/SilverPalace_Core_SDK_Archive"
R="$A/archive/reports/probes"
S="$A/archive/source/tools/core_sdk_explorer"
D="$A/archive/docs"
W="$(mktemp -d /tmp/CP90R1.XXXXXX)"
trap 'rm -rf "$W"' EXIT
mkdir -p "$R" "$S" "$D"
WORKLOG_REL="archive/docs/SILVER_PALACE_CORE_SDK_EXPLORER_WORKLOG.md"
WORKLOG="$A/$WORKLOG_REL"
WORKLOG_REV="01dc4d433178807ae42469a0c7db7a6c1755ea9f"
WORKLOG_BLOB="357b73bb151008cde7ba983c7de46ac69a0fe5a1"
SOURCE_REL="archive/source/tools/core_sdk_explorer/uenum_split_fname_value_storage_recon_cp90r1.py"
SOURCE_REV="059e3af01d9da8f0b901d9ff449b4d95a2d80e95"
SOURCE_BLOB="1688ab9f6d04f645714f4ca8334c3d33f5023b90"
ORIGINAL_REL="archive/source/tools/core_sdk_explorer/uenum_split_fname_value_storage_recon_cp90.py"
ORIGINAL_REV="98d6c78a9c880018583840902dafab7fd1fc9a4e"
ORIGINAL_BLOB="77d2a322cd8e59485435dbb77316e17a2b2b7c0e"
CP88_REV="7354fb5ed254ce40631772a74c7cf1ddfa0018c5"
CP88_REL="archive/source/tools/core_sdk_explorer/uenum_tail_storage_recon_cp88.py"
CP88_BLOB="68116e994919bb41f931f331434259f44c7af785"
CP1_REL="archive/source/tools/core_sdk_explorer/core_address_space_probe.py"
CP1_BLOB="f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147"
CP3_REL="archive/source/tools/core_sdk_explorer/guobjectarray_discovery_probe.py"
CP3_BLOB="4bb17b8beb7ac35745a1a78aff1e6d4628077838"
CP6_REL="archive/source/tools/core_sdk_explorer/uobject_registry_full_export.py"
CP6_BLOB="63526cb15d679d4e9ee4d5ae8d2268493bfe3a24"
MIRROR_REL="archive/source/tools/core_sdk_explorer/mirror_cp_artifacts_from_github.py"
MIRROR_BLOB="57a4e8c7cc36d043dcafbf756cca3d86c308d94e"
CP88_REPORT_REL="archive/reports/probes/SilverPalace_UEnum_Tail_Storage_Recon_CP88_20261223_213819.txt"
CP88_REPORT_BLOB="b88823e474578020c987ea144b9a4a44643c36ed"
CP88_LOG_REL="archive/reports/probes/SilverPalace_UEnum_Tail_Storage_Recon_CP88_20261223_213819_terminal_d3d436cb21a6674fb769dfcca35806fa2ae1298d.txt"
CP88_LOG_BLOB="d3d436cb21a6674fb769dfcca35806fa2ae1298d"
CP88_RECEIPT_REL="archive/reports/probes/SilverPalace_UEnum_Tail_Storage_Recon_CP88_Finalization_20261223_213819.txt"
CP88_RECEIPT_BLOB="bcb5d72dd95303a1789e38ed6b0ae2c791717f17"
CORE="$HOME/sp.multikey.core"
CORE_BYTES="11733532672"
DATA="$A/archive/data/SilverPalace_UObject_Registry_20261220.jsonl.gz"
DATA_BYTES="61276873"
DATA_SHA="ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672"
TAG="$(date '+%Y%m%d_%H%M%S')_$$"
REPORT="$R/SilverPalace_UEnum_Split_FName_Value_Recon_CP90R1_"$TAG".txt"
LOG="$R/SilverPalace_UEnum_Split_FName_Value_Recon_CP90R1_"$TAG"_terminal.txt"
RECEIPT="$R/SilverPalace_UEnum_Split_FName_Value_Recon_CP90R1_"$TAG"_finalization.txt"
TRANSCRIPT="$W/transcript.txt"
exec > >(tee "$TRANSCRIPT") 2>&1

for artifact in "$REPORT" "$LOG" "$RECEIPT"; do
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
    test "$(blob "$1")" = "$3"
    test "$(remote_blob "$2")" = "$3"
    gh api "repos/$REPO/contents/$2?ref=main" --jq '.content' | tr -d '\n' | base64 -D > "$W/back_$3"
    cmp -s "$1" "$W/back_$3"
    test "$(blob "$W/back_$3")" = "$3"
    echo "REMOTE_BYTE_READBACK=VERIFIED:$2"
}
sync_file() {
    local rel="$1" rev="$2" expected="$3" tmp="$W/dl_$(basename "$1")" dst="$A/$1"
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
    local file="$1" msg="$2" base stem b p old enc
    base="$(basename "$file")"
    stem="$(basename "$base" .txt)"
    b="$(blob "$file")"
    p="archive/reports/probes/"$stem"_"$b".txt"
    old="$(remote_blob "$p")"
    if [[ -n "$old" && "$old" != "$b" ]]; then echo "REAL_BLOB_COLLISION=$p:$old" >&2; return 1; fi
    if [[ -z "$old" ]]; then
        enc="$(base64 < "$file" | tr -d '\n')"
        old="$(gh api --method PUT "repos/$REPO/contents/$p" -f "message=$msg" -f "branch=main" -f "content=$enc" --jq '.content.sha')"
    fi
    test "$old" = "$b"
    gh api "repos/$REPO/contents/$p?ref=main" --jq '.content' | tr -d '\n' | base64 -D > "$W/archive_$b"
    cmp -s "$file" "$W/archive_$b"
    test "$(blob "$W/archive_$b")" = "$b"
    ARCHIVE_PATH="$p"
    ARCHIVE_BLOB="$b"
    ARCHIVE_BYTES="$(wc -c < "$file" | tr -d '[:space:]')"
    ARCHIVE_SHA256="$(sha256 "$file")"
    echo "ARCHIVED=$p BYTES=$ARCHIVE_BYTES SHA256=$ARCHIVE_SHA256 GIT_BLOB=$b BYTE_READBACK=VERIFIED"
}

echo "CP90R1_START=$TAG"
gh auth status
test -f "$CORE"
test "$(wc -c < "$CORE" | tr -d '[:space:]')" = "$CORE_BYTES"
test -f "$DATA"
test "$(wc -c < "$DATA" | tr -d '[:space:]')" = "$DATA_BYTES"
test "$(sha256 "$DATA")" = "$DATA_SHA"
echo "CORE_AND_REGISTRY_IDENTITIES=VERIFIED"
ROOT_BEFORE="$(gh api "repos/$REPO/contents/" --jq '[.[].name] | sort | join("|")')"
J_BEFORE="$(gh api "repos/$REPO/contents/j.txt?ref=main" --jq '.sha')"
TREE_BEFORE="$(gh api "repos/$REPO/branches/main" --jq '.commit.commit.tree.sha')"
test "$(gh api "repos/$REPO/git/trees/$TREE_BEFORE?recursive=1" --jq '.truncated')" = "false"
test "$ROOT_BEFORE" = "SilverPalace_FFieldClass_Registration_Callback_Flow_CP77_20261223_090620_63079.txt|archive|j.txt"
test "$J_BEFORE" = "2ede57ccf837a6f5d1c573ad6671acf51645057a"
echo "REPOSITORY_INVARIANTS_BEFORE=VERIFIED"

sync_file "$SOURCE_REL" "$SOURCE_REV" "$SOURCE_BLOB"
sync_file "$ORIGINAL_REL" "$ORIGINAL_REV" "$ORIGINAL_BLOB"
sync_file "$CP88_REL" "$CP88_REV" "$CP88_BLOB"
sync_file "$CP1_REL" "$CP88_REV" "$CP1_BLOB"
sync_file "$CP3_REL" "$CP88_REV" "$CP3_BLOB"
sync_file "$CP6_REL" "$CP88_REV" "$CP6_BLOB"
sync_file "$CP88_REPORT_REL" "main" "$CP88_REPORT_BLOB"
sync_file "$CP88_LOG_REL" "main" "$CP88_LOG_BLOB"
sync_file "$CP88_RECEIPT_REL" "main" "$CP88_RECEIPT_BLOB"
sync_file "$MIRROR_REL" "main" "$MIRROR_BLOB"

RUNNER_REL="archive/source/tools/core_sdk_explorer/cp90r1_execute_archive.sh"
RUNNER_BLOB="$(blob "$0")"
if [[ -f "$A/$RUNNER_REL" ]]; then
    test "$(blob "$A/$RUNNER_REL")" = "$RUNNER_BLOB"
    cmp -s "$0" "$A/$RUNNER_REL"
else
    mkdir -p "$(dirname "$A/$RUNNER_REL")"
    cp "$0" "$A/$RUNNER_REL"
fi
verify_remote "$A/$RUNNER_REL" "$RUNNER_REL" "$RUNNER_BLOB"
echo "LOCAL_AND_REMOTE_RUNNER=VERIFIED"

curl -fsSL "https://raw.githubusercontent.com/$REPO/$WORKLOG_REV/$WORKLOG_REL" -o "$W/worklog_base.md"
test "$(blob "$W/worklog_base.md")" = "$WORKLOG_BLOB"
if [[ -f "$WORKLOG" ]]; then
    WB="$(blob "$WORKLOG")"
    if [[ "$WB" = "$WORKLOG_BLOB" ]]; then cmp -s "$WORKLOG" "$W/worklog_base.md"
    elif [[ "$WB" = "41ef37cf6d513b23e932391bd5046c03a5edaec0" || "$WB" = "ba6d531678e4f7b168583505bcec9cd9304cd792" || "$WB" = "555f09c07d097b211e1118bccdac33df987639a5" ]]; then cp "$W/worklog_base.md" "$WORKLOG"
    else echo "LOCAL_WORKLOG_CONFLICT=$WB" >&2; exit 1
    fi
else
    cp "$W/worklog_base.md" "$WORKLOG"
fi
test "$(remote_blob "$WORKLOG_REL")" = "$WORKLOG_BLOB"
cmp -s "$WORKLOG" "$W/worklog_base.md"
echo "WORKLOG_BASE=VERIFIED"

PYTHON_BIN=""
for name in python3 python3.15 python3.14 python3.13 python3.12 python3.11 python; do
    x="$(command -v "$name" 2>/dev/null || true)"
    if [[ -n "$x" && -x "$x" ]]; then PYTHON_BIN="$x"; break; fi
done
if [[ -z "$PYTHON_BIN" ]]; then
    for x in /opt/homebrew/bin/python3 /opt/homebrew/bin/python3.15 /opt/homebrew/bin/python3.11 /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do
        if [[ -x "$x" ]]; then PYTHON_BIN="$x"; break; fi
    done
fi
if [[ -z "$PYTHON_BIN" ]]; then
    echo "CP90R1_PYTHON_NOT_FOUND" > "$W/analysis.log"
    RC=127
else
    set +e
    (
        echo "PYTHON=$PYTHON_BIN"
        "$PYTHON_BIN" --version &&
        PYTHONPYCACHEPREFIX="$W/pycache" "$PYTHON_BIN" -m py_compile "$A/$SOURCE_REL" &&
        echo "CP90R1_PY_COMPILE=PASS" &&
        "$PYTHON_BIN" "$A/$SOURCE_REL" --self-test &&
        SP_REPORT_TAG="$TAG" "$PYTHON_BIN" "$A/$SOURCE_REL"
    ) > "$W/analysis.log" 2>&1
    RC=$?
    set -e
fi
cat "$W/analysis.log"
echo "CP90R1_EXIT_CODE=$RC"
if [[ ! -f "$REPORT" ]]; then
    { echo "CP90R1_REPORT_NOT_GENERATED"; cat "$W/analysis.log"; } > "$REPORT"
fi
test "$(wc -c < "$CORE" | tr -d '[:space:]')" = "$CORE_BYTES"
echo "CORE_SIZE_AFTER=UNCHANGED"

archive_file "$REPORT" "Archive CP90R1 UEnum split FName/value report"
REPORT_PATH_REMOTE="$ARCHIVE_PATH"
REPORT_GIT_BLOB="$ARCHIVE_BLOB"
REPORT_SIZE="$ARCHIVE_BYTES"
REPORT_HASH="$ARCHIVE_SHA256"
sync
cp "$TRANSCRIPT" "$LOG"
archive_file "$LOG" "Archive CP90R1 full terminal log"
LOG_PATH_REMOTE="$ARCHIVE_PATH"
LOG_GIT_BLOB="$ARCHIVE_BLOB"
LOG_SIZE="$ARCHIVE_BYTES"
LOG_HASH="$ARCHIVE_SHA256"

test "$(remote_blob "$WORKLOG_REL")" = "$WORKLOG_BLOB"
cp "$WORKLOG" "$W/worklog_updated.md"
cat >> "$W/worklog_updated.md" <<EOF

## CP90R1 — split UEnum FName/value reconnaissance execution ($TAG)

- Source: \`$SOURCE_REL\`; Git blob \`$SOURCE_BLOB\`; immutable source commit \`$SOURCE_REV\`.
- Status: \`$([ "$RC" -eq 0 ] && echo PASS || echo FAILED)\`; exit code \`$RC\`.
- Tests two 20-byte field footprints (\`ptr,ptr,count\` and \`ptr,count,ptr\`) and two 24-byte variants, with raw and low-bit-0-cleared pointer interpretations. All offsets remain candidates.
- Valid-row ratios use each candidate's evaluated-row denominator; cleared-pointer candidates report their tagged-row count.
- CP88 result and exact CP1/CP3/CP6/CP88 sources were re-read and verified.
- Report: \`$REPORT_PATH_REMOTE\`; bytes \`$REPORT_SIZE\`; SHA-256 \`$REPORT_HASH\`; Git blob \`$REPORT_GIT_BLOB\`.
- Terminal log: \`$LOG_PATH_REMOTE\`; bytes \`$LOG_SIZE\`; SHA-256 \`$LOG_HASH\`; Git blob \`$LOG_GIT_BLOB\`.
- Core opened O_RDONLY / ACCESS_READ; no new capture, process attach, live read, game write, IDA, or SQLite.
- Member offsets and target-build semantics remain unpromoted.
EOF
jq -n --rawfile content "$W/worklog_updated.md" --arg message "Record CP90R1 UEnum split storage reconnaissance result" --arg branch "main" --arg sha "$WORKLOG_BLOB" '{message:$message,branch:$branch,sha:$sha,content:($content|@base64)}' > "$W/worklog_payload.json"
WORKLOG_COMMIT="$(gh api --method PUT "repos/$REPO/contents/$WORKLOG_REL" --input "$W/worklog_payload.json" --jq '.commit.sha')"
WORKLOG_NEW_BLOB="$(blob "$W/worklog_updated.md")"
test "$(remote_blob "$WORKLOG_REL")" = "$WORKLOG_NEW_BLOB"
gh api "repos/$REPO/contents/$WORKLOG_REL?ref=main" --jq '.content' | tr -d '\n' | base64 -D > "$W/worklog_readback.md"
cmp -s "$W/worklog_updated.md" "$W/worklog_readback.md"
test "$(blob "$W/worklog_readback.md")" = "$WORKLOG_NEW_BLOB"
cp "$W/worklog_updated.md" "$WORKLOG"
cmp -s "$WORKLOG" "$W/worklog_readback.md"
echo "WORKLOG_UPDATED_COMMIT=$WORKLOG_COMMIT"
echo "WORKLOG_LOCAL_AND_GITHUB_READBACK=VERIFIED"

if [[ "$RC" -eq 0 ]]; then STATUS=PASS; else STATUS=FAILED; fi
cat > "$RECEIPT" <<EOF
CP90R1 FINALIZATION RECEIPT
==========================
STATUS=$STATUS
EXIT_CODE=$RC
SOURCE=$SOURCE_REL
SOURCE_BLOB=$SOURCE_BLOB
SOURCE_COMMIT=$SOURCE_REV
RUNNER=$RUNNER_REL
RUNNER_BLOB=$RUNNER_BLOB
PYTHON=$PYTHON_BIN
CORE=$CORE
CORE_BYTES=$CORE_BYTES
CORE_AFTER_BYTES=$CORE_BYTES
CORE_ACCESS=O_RDONLY+ACCESS_READ
REGISTRY=$DATA
REGISTRY_BYTES=$DATA_BYTES
REGISTRY_SHA256=$DATA_SHA
REPORT_LOCAL=$REPORT
REPORT_BYTES=$REPORT_SIZE
REPORT_SHA256=$REPORT_HASH
REPORT_GIT_BLOB=$REPORT_GIT_BLOB
REPORT_GITHUB=$REPORT_PATH_REMOTE
LOG_LOCAL=$LOG
LOG_BYTES=$LOG_SIZE
LOG_SHA256=$LOG_HASH
LOG_GIT_BLOB=$LOG_GIT_BLOB
LOG_GITHUB=$LOG_PATH_REMOTE
WORKLOG_COMMIT=$WORKLOG_COMMIT
WORKLOG_BLOB=$WORKLOG_NEW_BLOB
LOCAL_ARCHIVE_STATUS=VERIFIED
GITHUB_ARCHIVE_STATUS=SUCCESS
CP88_REPORT_BLOB=$CP88_REPORT_BLOB
CP88_LOG_BLOB=$CP88_LOG_BLOB
CP88_RECEIPT_BLOB=$CP88_RECEIPT_BLOB
CP1_BLOB=$CP1_BLOB
CP3_BLOB=$CP3_BLOB
CP6_BLOB=$CP6_BLOB
CP88_SOURCE_BLOB=$CP88_BLOB
CORE_MODIFIED=NO
NEW_CORE_CAPTURE=NO
PROCESS_ATTACHED=NO
LIVE_MEMORY_READ=NO
GAME_MEMORY_WRITTEN=NO
IDA_OPENED=NO
IDA_MODIFIED=NO
SQLITE_OPENED=NO
REGISTRY_MODIFIED=NO
EOF
archive_file "$RECEIPT" "Archive CP90R1 finalization receipt"
RECEIPT_PATH_REMOTE="$ARCHIVE_PATH"
RECEIPT_GIT_BLOB="$ARCHIVE_BLOB"

echo "=== FINAL LOCAL CP ARTIFACT MIRROR INCLUDING RECEIPT ==="
"$PYTHON_BIN" "$A/$MIRROR_REL" --dry-run
"$PYTHON_BIN" "$A/$MIRROR_REL"
test -f "$A/MANIFEST.json"
MANIFEST_BYTES="$(wc -c < "$A/MANIFEST.json" | tr -d '[:space:]')"
MANIFEST_SHA256="$(sha256 "$A/MANIFEST.json")"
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
echo "ROOT_ENTRIES_UNCHANGED=YES"
echo "J_TXT_BLOB_UNCHANGED=$J_AFTER"
echo "RECURSIVE_TREE_COUNT=$TREE_COUNT_AFTER"
echo "RECURSIVE_TREE_TRUNCATED=false"
echo "REPORT_GITHUB=$REPORT_PATH_REMOTE"
echo "LOG_GITHUB=$LOG_PATH_REMOTE"
echo "RECEIPT_GITHUB=$RECEIPT_PATH_REMOTE"
echo "RECEIPT_GIT_BLOB=$RECEIPT_GIT_BLOB"
echo "LOCAL_MANIFEST_SHA256=$MANIFEST_SHA256"
if [[ "$RC" -eq 0 ]]; then echo "CP90R1_ARCHIVE_FINAL_STATUS=PASS"; else echo "CP90R1_ARCHIVE_FINAL_STATUS=ARTIFACTS_ARCHIVED_ANALYSIS_FAILED"; fi
exit "$RC"
