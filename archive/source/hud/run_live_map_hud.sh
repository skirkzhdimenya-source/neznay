#!/bin/bash
set -euo pipefail

SOURCE_REV="06e0002e1a47a98e9f65489609543893704bcb28"
RAW="https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/$SOURCE_REV/archive/source"
DIR="$HOME/SilverPalaceHUD"
JSON="/tmp/sp_live_position.json"
PRIV_DIR="/Library/PrivilegedHelperTools/SilverPalaceHUD"
ROOT_READER="$PRIV_DIR/sp_live_position_reader"
ROOT_START="$PRIV_DIR/start_reader"
ROOT_STOP="$PRIV_DIR/stop_reader"
SUDOERS_DIR="/private/etc/sudoers.d"
SUDOERS_FILE="$SUDOERS_DIR/silverpalacehud"
TMP_RULE=""
TMP_OLD_RULE=""
HAD_OLD_RULE=0
HUD_PID=""
SESSION_MAY_EXIST=0

cleanup() {
    local status=$?
    trap - EXIT INT TERM HUP
    if [[ "$HUD_PID" =~ ^[0-9]+$ ]] && kill -0 "$HUD_PID" 2>/dev/null; then
        kill -TERM "$HUD_PID" 2>/dev/null || true
        wait "$HUD_PID" 2>/dev/null || true
    fi
    if [[ "$SESSION_MAY_EXIST" -eq 1 ]]; then
        if ! sudo -n "$ROOT_STOP"; then
            echo "WARNING: automatic reader stop helper reported an error. Check its identity-safe message above."
        fi
    fi
    [[ -z "$TMP_RULE" ]] || /bin/rm -f "$TMP_RULE"
    [[ -z "$TMP_OLD_RULE" ]] || /bin/rm -f "$TMP_OLD_RULE"
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP

mkdir -p "$DIR"
cd "$DIR"

echo "Downloading HUD, reader, and privileged lifecycle helpers..."
curl -fL "$RAW/hud/SilverPalaceHUD.swift" -o SilverPalaceHUD.swift
curl -fL "$RAW/tools/sp_live_position_reader.c" -o sp_live_position_reader.c
curl -fL "$RAW/hud/start_reader_root.sh" -o start_reader_root.sh
curl -fL "$RAW/hud/stop_reader_root.sh" -o stop_reader_root.sh
chmod 755 start_reader_root.sh stop_reader_root.sh

if ! /usr/bin/grep -Fq 'transform.translateX(by: center.x, yBy: center.y)' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'arrowBaseOrientationOffsetDegrees = 270.0' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'applicationShouldTerminateAfterLastWindowClosed' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'override func scrollWheel(with event: NSEvent)' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView]' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'panel.isMovableByWindowBackground = false' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'override func mouseDragged(with event: NSEvent)' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'mapFocusPoint.x -= deltaX / imageWidth' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'let markerSize = CGFloat(max(21.0, 23.0 / pow(Double(zoomScale), 0.045)))' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq '@objc private func centerOnPlayer()' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'updateMapAspect(width: CGFloat(pixelWidth), height: CGFloat(pixelHeight))' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'let ratio = height / width' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'panel.titlebarAppearsTransparent = true' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'panel.titlebarSeparatorStyle = .none' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'panel.toolbarStyle = .unified' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'guard let contentLayoutGuide = panel.contentLayoutGuide as? NSLayoutGuide else {' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'mapView.topAnchor.constraint(equalTo: contentLayoutGuide.topAnchor, constant: 10)' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'mapView.bottomAnchor.constraint(equalTo: footer.topAnchor, constant: -7)' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'footer.bottomAnchor.constraint(equalTo: effect.bottomAnchor, constant: -10)' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'panel.minSize = NSSize(width: 360, height: 200)' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'panel.contentMinSize = NSSize(width: 360, height: 160)' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'panel.setContentSize(NSSize(width: contentWidth, height: mapHeight + 55))' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'indicatorRectLengthRatio = 0.8' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'indicatorRectWidthRatio = 0.8' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'func drawAuthenticBigMapEdgeArrow(' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'targetAngleDegrees - 90.0' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'drawPlayerMarker(at: current.target)' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'drawPlayerRadius(at: current.target, mapRect: fittedRect)' SilverPalaceHUD.swift ||
   ! /usr/bin/grep -Fq 'arrowHeight = CGFloat(48.0) * referenceScale' SilverPalaceHUD.swift; then
    echo "ERROR: downloaded HUD source failed its version/content checks."
    exit 1
fi

if /usr/bin/grep -Eq 'WindowDragView|HUDWindow|drawOffscreenIndicator|edgeIndicatorFromOpacity|animationTimer|toggleZoomState|styleMask: \\[.borderless, .resizable\\]|effect[.]layer[?]?[.]cornerRadius|mapView[.]layer[?]?[.]cornerRadius|mapAspectConstraint|mapView[.]heightAnchor[.]constraint[(]equalTo: mapView[.]widthAnchor|titlebarInset' SilverPalaceHUD.swift; then
    echo "ERROR: HUD source contains a superseded window implementation or nested rounded-card styling."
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

VIEW_RADIUS_SOURCE="$HOME/SilverPalaceMapInventory/map_image_probe/minimap_marker_assets/SilverPalace/Content/UI/Common/Atlas/Sprites/MainModule/MainModule_BigWorld/BW_SmallMap/MiniMap/UPData/img_map_zhishi.png"
if [[ -s "$VIEW_RADIUS_SOURCE" ]]; then
    cp -f "$VIEW_RADIUS_SOURCE" "$DIR/img_map_zhishi.png"
else
    echo "WARNING: the exported img_map_zhishi.png was not found:"
    echo "$VIEW_RADIUS_SOURCE"
    echo "The HUD will draw a simple circle outline as a fallback."
    /bin/rm -f "$DIR/img_map_zhishi.png"
fi

BIGMAP_ARROW_SOURCE="$HOME/SilverPalaceMapInventory/map_image_probe/ui_map_resources_expanded/SilverPalace/Content/UI/Common/Atlas/Icon/BigMap/Img_BigMap_Arrow_1.png"
if [[ ! -s "$BIGMAP_ARROW_SOURCE" ]]; then
    echo "ERROR: the exact exported BigMap off-screen arrow texture was not found:"
    echo "$BIGMAP_ARROW_SOURCE"
    echo "Restore this existing PNG; a new game-asset export is not required."
    exit 1
fi
cp -f "$BIGMAP_ARROW_SOURCE" "$DIR/img_bigmap_arrow_1.png"

NEEDS_PRIVILEGED_SETUP=0
if [[ ! -x "$ROOT_READER" || ! -x "$ROOT_START" || ! -x "$ROOT_STOP" || ! -f "$SUDOERS_FILE" ]]; then
    NEEDS_PRIVILEGED_SETUP=1
else
    if ! sudo -n -l "$ROOT_START" >/dev/null 2>&1 ||
       ! sudo -n -l "$ROOT_STOP" >/dev/null 2>&1; then
        NEEDS_PRIVILEGED_SETUP=1
    fi
fi

if [[ "$NEEDS_PRIVILEGED_SETUP" -eq 1 ]]; then
    echo "Installing the identity-checked reader start/stop helpers."
    echo "macOS will ask for your administrator password to update the privileged helper and sudoers rules."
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

    TMP_RULE="$(mktemp)"
    TMP_OLD_RULE="$(mktemp)"
    if sudo test -f "$SUDOERS_FILE"; then
        HAD_OLD_RULE=1
        sudo /bin/cat "$SUDOERS_FILE" > "$TMP_OLD_RULE"
    fi
    printf '%s ALL=(root) NOPASSWD: %s "", %s ""\n' "$(/usr/bin/id -un)" "$ROOT_START" "$ROOT_STOP" > "$TMP_RULE"
    sudo /usr/sbin/visudo -cf "$TMP_RULE"

    sudo install -d -o root -g wheel -m 755 "$PRIV_DIR"
    sudo install -o root -g wheel -m 755 "$DIR/sp_live_position_reader" "$ROOT_READER"
    sudo install -o root -g wheel -m 755 "$DIR/start_reader_root.sh" "$ROOT_START"
    sudo install -o root -g wheel -m 755 "$DIR/stop_reader_root.sh" "$ROOT_STOP"
    sudo install -d -o root -g wheel -m 755 "$SUDOERS_DIR"
    sudo install -o root -g wheel -m 440 "$TMP_RULE" "$SUDOERS_FILE"

    if ! sudo /usr/sbin/visudo -c; then
        if [[ "$HAD_OLD_RULE" -eq 1 ]]; then
            sudo install -o root -g wheel -m 440 "$TMP_OLD_RULE" "$SUDOERS_FILE"
        else
            sudo rm -f "$SUDOERS_FILE"
        fi
        echo "ERROR: sudoers validation failed. Previous sudoers content was restored."
        exit 1
    fi
    /bin/rm -f "$TMP_RULE" "$TMP_OLD_RULE"
    TMP_RULE=""
    TMP_OLD_RULE=""
    echo "Privileged lifecycle helpers installed."
else
    NEEDS_UPDATE=0
    if ! cmp -s "$DIR/sp_live_position_reader" "$ROOT_READER" ||
       ! cmp -s "$DIR/start_reader_root.sh" "$ROOT_START" ||
       ! cmp -s "$DIR/stop_reader_root.sh" "$ROOT_STOP"; then
        NEEDS_UPDATE=1
    fi
    if [[ "$NEEDS_UPDATE" -eq 1 ]]; then
        echo "Updating changed root-owned helper files..."
        sudo -v
        sudo install -o root -g wheel -m 755 "$DIR/sp_live_position_reader" "$ROOT_READER"
        sudo install -o root -g wheel -m 755 "$DIR/start_reader_root.sh" "$ROOT_START"
        sudo install -o root -g wheel -m 755 "$DIR/stop_reader_root.sh" "$ROOT_STOP"
    fi
fi

echo "Starting tracked reader session..."
SESSION_MAY_EXIST=1
sudo -n "$ROOT_START"

echo "Opening movable and resizable live map window..."
"$DIR/SilverPalaceHUD" "$JSON" "$DIR/img_map_arrow.png" "$DIR/img_bigmap_arrow_1.png" "$DIR/img_map_zhishi.png" &
HUD_PID=$!
if wait "$HUD_PID"; then
    HUD_STATUS=0
else
    HUD_STATUS=$?
fi
exit "$HUD_STATUS"
