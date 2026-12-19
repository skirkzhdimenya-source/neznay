#!/bin/bash
set -euo pipefail

SOURCE_REV="3b90e060b8f7d73fc5083698f416df3e1688a7fb"
RAW="https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/$SOURCE_REV/archive/source"
DIR="$HOME/SilverPalaceHUD"
JSON="/tmp/sp_live_position.json"
PRIV_DIR="/Library/PrivilegedHelperTools/SilverPalaceHUD"
ROOT_READER="$PRIV_DIR/sp_live_position_reader"
ROOT_START="$PRIV_DIR/start_reader"
SUDOERS_DIR="/private/etc/sudoers.d"
SUDOERS_FILE="$SUDOERS_DIR/silverpalacehud"

mkdir -p "$DIR"
cd "$DIR"

echo "Downloading current HUD and reader sources..."
curl -fL "$RAW/hud/SilverPalaceHUD.swift" -o SilverPalaceHUD.swift
curl -fL "$RAW/tools/sp_live_position_reader.c" -o sp_live_position_reader.c

if ! /usr/bin/grep -Fq 'transform.translateX(by: center.x, yBy: center.y)' SilverPalaceHUD.swift; then
    echo "ERROR: the downloaded HUD source does not contain the fixed AppKit API call."
    /usr/bin/grep -n 'translateX' SilverPalaceHUD.swift || true
    echo "Expected the immutable source revision: $SOURCE_REV"
    exit 1
fi

echo "Building HUD..."
swiftc -swift-version 5 -O -framework Cocoa -framework ImageIO -framework UniformTypeIdentifiers SilverPalaceHUD.swift -o SilverPalaceHUD

echo "Building read-only position reader..."
clang -O2 -Wall sp_live_position_reader.c -o sp_live_position_reader

ARROW_SOURCE="$HOME/SilverPalaceMapInventory/map_image_probe/minimap_marker_assets/SilverPalace/Content/UI/Common/Atlas/Sprites/MainModule/MainModule_BigWorld/BW_SmallMap/MiniMap/UPData/img_map_arrow.png"
if [[ ! -s "$ARROW_SOURCE" ]]; then
    echo "ERROR: the original exported img_map_arrow.png was not found:"
    echo "$ARROW_SOURCE"
    echo "Restore the already-exported PNG at the path above; the full MiniMap export is not needed again."
    exit 1
fi
cp -f "$ARROW_SOURCE" "$DIR/img_map_arrow.png"

if [[ ! -x "$ROOT_READER" || ! -x "$ROOT_START" || ! -f "$SUDOERS_FILE" ]]; then
    echo "One-time privileged reader setup is required."
    echo "macOS will ask for your administrator password once to install a root-owned reader and a narrowly scoped launcher."
    sudo -v

    if ! sudo /usr/bin/grep -Eq '^[[:space:]]*#includedir[[:space:]]+/private/etc/sudoers[.]d([[:space:]]|$)' /etc/sudoers; then
        if sudo /usr/bin/grep -Eq '^[[:space:]]*#includedir[[:space:]]+/etc/sudoers[.]d([[:space:]]|$)' /etc/sudoers; then
            SUDOERS_DIR="/etc/sudoers.d"
            SUDOERS_FILE="$SUDOERS_DIR/silverpalacehud"
        else
            echo "ERROR: /etc/sudoers does not include /private/etc/sudoers.d or /etc/sudoers.d."
            echo "No sudoers configuration was changed."
            exit 1
        fi
    fi

    TMP_HELPER="$(mktemp)"
    TMP_RULE="$(mktemp)"
    cleanup() {
        /bin/rm -f "$TMP_HELPER" "$TMP_RULE"
    }
    trap cleanup EXIT

    cat > "$TMP_HELPER" <<'ROOT_HELPER'
#!/bin/sh
set -eu

if [ "$(/usr/bin/id -u)" -ne 0 ]; then
    echo "ERROR: privileged reader launcher must run as root."
    exit 77
fi

READER="/Library/PrivilegedHelperTools/SilverPalaceHUD/sp_live_position_reader"
JSON="/tmp/sp_live_position.json"
LOG="/var/log/com.silverpalace.hud-reader.log"
MATCH='sp_live_position_reader [0-9]+ /tmp/sp_live_position[.]json$'

if [ ! -x "$READER" ]; then
    echo "ERROR: installed read-only reader is missing."
    exit 1
fi

/usr/bin/pkill -TERM -f "$MATCH" >/dev/null 2>&1 || true
/bin/sleep 0.3
/usr/bin/pkill -KILL -f "$MATCH" >/dev/null 2>&1 || true
/bin/rm -f "$JSON"

PID="$(/usr/bin/pgrep -f '[S]ilverPalaceClient' | /usr/bin/head -n 1 || true)"
if [ -z "$PID" ]; then
    echo "ERROR: SilverPalaceClient is not running. Open Silver Palace in PlayCover first."
    exit 1
fi

echo "SilverPalaceClient PID: $PID"
/usr/bin/nohup "$READER" "$PID" "$JSON" > "$LOG" 2>&1 < /dev/null &
READER_PID=$!

i=0
while [ "$i" -lt 30 ]; do
    if [ -s "$JSON" ] && /usr/bin/grep -Eq '"status"[[:space:]]*:[[:space:]]*"ok"' "$JSON"; then
        echo "Reader is active. JSON: $JSON"
        exit 0
    fi
    /bin/sleep 0.2
    i=$((i + 1))
done

/bin/kill -TERM "$READER_PID" >/dev/null 2>&1 || true
echo "ERROR: reader did not produce a valid coordinate sample."
/bin/cat "$LOG" 2>/dev/null || true
exit 1
ROOT_HELPER

    chmod 755 "$TMP_HELPER"
    printf '%s ALL=(root) NOPASSWD: %s ""\n' "$(/usr/bin/id -un)" "$ROOT_START" > "$TMP_RULE"

    sudo install -d -o root -g wheel -m 755 "$PRIV_DIR"
    sudo install -o root -g wheel -m 755 "$DIR/sp_live_position_reader" "$ROOT_READER"
    sudo install -o root -g wheel -m 755 "$TMP_HELPER" "$ROOT_START"
    sudo install -d -o root -g wheel -m 755 "$SUDOERS_DIR"
    sudo install -o root -g wheel -m 440 "$TMP_RULE" "$SUDOERS_FILE"

    if ! sudo /usr/sbin/visudo -c; then
        sudo rm -f "$SUDOERS_FILE"
        echo "ERROR: sudoers validation failed. The new passwordless rule was removed."
        exit 1
    fi
    echo "One-time setup completed. Future reader starts will not ask for a password."
else
    if ! cmp -s "$DIR/sp_live_position_reader" "$ROOT_READER"; then
        echo "The installed privileged reader differs from the current source."
        echo "Updating the root-owned read-only reader binary..."
        sudo -v
        sudo install -o root -g wheel -m 755 "$DIR/sp_live_position_reader" "$ROOT_READER"
    fi
fi

echo "Starting reader..."
sudo -n "$ROOT_START"

echo "Opening live map HUD..."
exec "$DIR/SilverPalaceHUD" "$JSON" "$DIR/img_map_arrow.png"
