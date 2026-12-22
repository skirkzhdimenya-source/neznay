#!/bin/bash
set -euo pipefail

CORE="$HOME/sp.multikey.core"
if [ -e "$CORE" ] || [ -L "$CORE" ]; then
    echo "ERROR: Refusing to overwrite an existing core: $CORE"
    echo "The existing core is preserved. Move it yourself only if you explicitly intend to capture a replacement."
    exit 1
fi

VERSION_DIR="$HOME/Library/Containers/com.elementagames.silverpalace.apple/Data/Documents/SilverPalace/PersistentDownloadDir/Paks/Normal-1.0.0.33-001"
LOG="/tmp/SilverPalace_Current33_CoreCapture.log"
META="/tmp/SilverPalace_Current33_CoreCapture.txt"
MANIFEST="/tmp/SilverPalace_Current33_MapKeyCandidates.tsv"
PROBE_REPORT="/tmp/SilverPalace_Current33_MapKeyProbe.txt"

if [ ! -d "$VERSION_DIR" ]; then
    echo "ERROR: Current 1.0.0.33 content directory is missing."
    exit 1
fi

PIDS="$(pgrep -f '[S]ilverPalaceClient' || true)"
PID_COUNT="$(printf '%s\n' "$PIDS" | awk 'NF { n++ } END { print n+0 }')"

if [ "$PID_COUNT" -ne 1 ]; then
    echo "ERROR: Expected exactly one SilverPalaceClient process; found $PID_COUNT."
    printf '%s\n' "$PIDS"
    exit 1
fi

PID="$(printf '%s\n' "$PIDS" | head -n 1)"

if ! kill -0 "$PID" 2>/dev/null; then
    echo "ERROR: SilverPalaceClient process is not alive."
    exit 1
fi

OPEN_FILES="$(lsof -nP -p "$PID" 2>/dev/null | grep -F "$VERSION_DIR/" | head -n 12 || true)"

if [ -z "$OPEN_FILES" ]; then
    echo "ERROR: The process has no visible open files under Normal-1.0.0.33-001."
    echo "Do not delete the old core. Enter the current 1.0.0.33 open world and retry."
    exit 1
fi

LLDB="$(xcrun --find lldb)"
if [ ! -x "$LLDB" ]; then
    echo "ERROR: LLDB executable was not found."
    exit 1
fi

AVAILABLE_KB="$(df -Pk "$HOME" | awk 'NR==2 { print $4 }')"

if [ "$AVAILABLE_KB" -lt 12500000 ]; then
    echo "ERROR: Not enough available free space to create a new core."
    echo "Available KB: $AVAILABLE_KB"
    echo "Required KB: 12500000"
    exit 1
fi

sudo -v

echo "========== CAPTURE PREFLIGHT =========="
echo "PID: $PID"
ps -p "$PID" -o pid=,comm=,args=
echo "Version directory: $VERSION_DIR"
echo "Open files from current content:"
printf '%s\n' "$OPEN_FILES"
echo "LLDB: $LLDB"
"$LLDB" --version
echo "Existing core target: absent"
echo "Available free KB: $AVAILABLE_KB"
echo
echo "A new core will be created only because the target path is absent."

if [ -e "$CORE" ] || [ -L "$CORE" ]; then
    echo "ERROR: Core target appeared during preflight; refusing to overwrite: $CORE"
    exit 1
fi

rm -f "$MANIFEST" "$PROBE_REPORT" "$META" "$LOG"

set +e
sudo "$LLDB" --batch -p "$PID" \
    -o "process save-core $CORE" \
    -o "process detach" \
    -o "quit" 2>&1 | tee "$LOG"
LLDB_STATUS=${PIPESTATUS[0]}
set -e

if [ "$LLDB_STATUS" -ne 0 ] || [ ! -s "$CORE" ]; then
    echo "ERROR: LLDB did not produce a valid non-empty core."
    echo "LLDB exit status: $LLDB_STATUS"
    echo "Log: $LOG"
    exit 1
fi

sudo chown "$(id -un):$(id -gn)" "$CORE"
chmod 600 "$CORE"

CORE_BYTES="$(stat -f %z "$CORE")"
CORE_TYPE="$(file -b "$CORE")"

if ! printf '%s' "$CORE_TYPE" | grep -qi 'Mach-O'; then
    echo "ERROR: Output is not recognized as a Mach-O file."
    echo "$CORE_TYPE"
    exit 1
fi

if ! kill -0 "$PID" 2>/dev/null; then
    echo "WARNING: The game process is no longer running after LLDB detached."
fi

{
    echo "CaptureVersion=Normal-1.0.0.33-001"
    echo "CapturedAt=$(date '+%Y-%m-%d %H:%M:%S %z')"
    echo "PID=$PID"
    echo "CorePath=$CORE"
    echo "CoreBytes=$CORE_BYTES"
    echo "CoreType=$CORE_TYPE"
    echo "OpenContentFiles:"
    printf '%s\n' "$OPEN_FILES"
} > "$META"

echo
echo "========== NEW CURRENT-BUILD CORE =========="
stat -f "Size: %z bytes | Modified: %Sm | Owner: %Su | Mode: %Sp" -t "%Y-%m-%d %H:%M:%S" "$CORE"
echo "$CORE_TYPE"
echo "Metadata: $META"
echo "Log: $LOG"
pbcopy < "$META"
echo "Capture metadata copied to clipboard."
