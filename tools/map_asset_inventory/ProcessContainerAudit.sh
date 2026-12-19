#!/bin/bash
set -u

DURATION="${DURATION:-20}"
PID="${1:-}"
OUT_DIR="$HOME/SilverPalaceMapInventory/process_audit"
OUT="$OUT_DIR/SilverPalace_ProcessResourceAudit.txt"
RAW_TRACE="$OUT_DIR/fs_usage_raw.txt"
MATCH_TRACE="$OUT_DIR/fs_usage_resources.txt"
mkdir -p "$OUT_DIR"

if ! [[ "$DURATION" =~ ^[0-9]+$ ]] || [ "$DURATION" -lt 5 ] || [ "$DURATION" -gt 120 ]; then
    printf 'DURATION must be an integer from 5 to 120 seconds.\n' >&2
    exit 2
fi

if [ -z "$PID" ]; then
    CANDIDATES="$(pgrep -f 'SilverPalaceClient' 2>/dev/null || true)"
    COUNT="$(printf '%s\n' "$CANDIDATES" | awk 'NF { n++ } END { print n+0 }')"
    if [ "$COUNT" -ne 1 ]; then
        printf 'Could not select exactly one SilverPalaceClient process.\n'
        printf 'Candidates:\n'
        if [ -n "$CANDIDATES" ]; then
            while IFS= read -r candidate; do
                [ -n "$candidate" ] && ps -p "$candidate" -o pid=,ppid=,comm=,args=
            done <<EOF_CANDIDATES
$CANDIDATES
EOF_CANDIDATES
        else
            ps -axo pid=,ppid=,comm=,args= | grep -i '[S]ilverPalace'
        fi
        printf '\nRun again with the required PID: %s <PID>\n' "$0"
        exit 1
    fi
    PID="$CANDIDATES"
fi

if ! [[ "$PID" =~ ^[0-9]+$ ]] || ! kill -0 "$PID" 2>/dev/null; then
    printf 'PID is not a running process: %s\n' "$PID" >&2
    exit 1
fi

: > "$OUT"
{
    printf 'SILVER PALACE LIVE PROCESS RESOURCE AUDIT\n'
    printf '========================================\n'
    printf 'Date: %s\n' "$(date '+%Y-%m-%d %H:%M:%S %z')"
    printf 'PID: %s\n' "$PID"
    printf 'Observation window: %s seconds\n' "$DURATION"
    printf 'Read-only: process metadata, open file handles, VM map and filesystem events. No game memory is read or changed.\n'
    printf 'Content versions are reported as observed; none are filtered.\n\n'
    printf 'PROCESS\n-------\n'
    ps -p "$PID" -o pid=,ppid=,uid=,comm=,args= || true
    printf '\nOPEN RESOURCE FILES BEFORE TRACE\n--------------------------------\n'
    if command -v lsof >/dev/null 2>&1; then
        lsof -nP -p "$PID" -Fn 2>&1 | awk '
            /^n/ {
                p=substr($0,2)
                q=tolower(p)
                if (q ~ /\.(utoc|ucas|pak)( |$)/ || q ~ /persistentdownloaddir\/paks\// || q ~ /silverpalace\/content\/paks\//)
                    print p
            }
        ' | sort -fu
    else
        printf 'lsof unavailable\n'
    fi
    printf '\nVM MAP RESOURCE REFERENCES\n---------------------------\n'
    if command -v vmmap >/dev/null 2>&1; then
        VM_TMP="$(mktemp)"
        if vmmap "$PID" > "$VM_TMP" 2>&1; then
            VM_MATCHES="$(grep -Ei '(\.utoc|\.ucas|\.pak|PersistentDownloadDir|/paks/)' "$VM_TMP" || true)"
            if [ -n "$VM_MATCHES" ]; then printf '%s\n' "$VM_MATCHES"; else printf 'No matching file-backed VM references reported.\n'; fi
        else
            cat "$VM_TMP"
        fi
        rm -f "$VM_TMP"
    else
        printf 'vmmap unavailable\n'
    fi
} >> "$OUT"

printf 'Starting %s-second filesystem trace for PID %s...\n' "$DURATION" "$PID"
if command -v fs_usage >/dev/null 2>&1 && sudo -v; then
    if sudo python3 - "$PID" "$DURATION" "$RAW_TRACE" <<'PY'
import signal
import subprocess
import sys
import time

pid, duration, output_path = sys.argv[1], int(sys.argv[2]), sys.argv[3]
with open(output_path, "w", encoding="utf-8", errors="replace") as output:
    process = subprocess.Popen(
        ["/usr/bin/fs_usage", "-w", "-f", "filesys", "-p", pid],
        stdout=output,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )
    try:
        time.sleep(duration)
    finally:
        if process.poll() is None:
            process.send_signal(signal.SIGINT)
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
PY
    then
        grep -Ei '(\.utoc|\.ucas|\.pak|PersistentDownloadDir|/paks/)' "$RAW_TRACE" > "$MATCH_TRACE" || true
        {
            printf '\nFILESYSTEM TRACE RESOURCE EVENTS\n--------------------------------\n'
            if [ -s "$MATCH_TRACE" ]; then
                cat "$MATCH_TRACE"
            else
                printf 'No matching container/resource paths observed during this window.\n'
                printf 'Raw fs_usage output: %s\n' "$RAW_TRACE"
            fi
            printf '\nTrace lines matching resource paths: %s\n' "$(wc -l < "$MATCH_TRACE" | tr -d ' ')"
            printf 'Raw trace file: %s\n' "$RAW_TRACE"
        } >> "$OUT"
    else
        printf '\nFILESYSTEM TRACE\n----------------\nfs_usage trace could not be started or completed. See %s\n' "$RAW_TRACE" >> "$OUT"
    fi
else
    printf '\nFILESYSTEM TRACE\n----------------\nfs_usage unavailable or sudo authorization failed; open-file and VM-map snapshots were still collected.\n' >> "$OUT"
fi

{
    printf '\nOPEN RESOURCE FILES AFTER TRACE\n-------------------------------\n'
    if command -v lsof >/dev/null 2>&1; then
        lsof -nP -p "$PID" -Fn 2>&1 | awk '
            /^n/ {
                p=substr($0,2)
                q=tolower(p)
                if (q ~ /\.(utoc|ucas|pak)( |$)/ || q ~ /persistentdownloaddir\/paks\// || q ~ /silverpalace\/content\/paks\//)
                    print p
            }
        ' | sort -fu
    fi
    printf '\nEND OF AUDIT\n'
    printf 'Report: %s\n' "$OUT"
} >> "$OUT"

if command -v pbcopy >/dev/null 2>&1; then
    pbcopy < "$OUT" && printf 'Report copied to clipboard.\n'
fi
printf 'Saved: %s\n' "$OUT"
printf 'PID audited: %s\n' "$PID"
