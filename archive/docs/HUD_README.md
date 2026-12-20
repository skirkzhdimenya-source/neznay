# Silver Palace live map HUD

The HUD consumes the existing read-only live-position reader and overlays the player marker plus the BigMap off-screen direction arrow on the already obtained map image. The C reader, its memory-reading chain, and the JSON schema are unchanged.

## Live position pipeline

- The read-only C process obtains the current SilverPalaceClient Mach task port.
- Every 200 ms it reads GameEngine → WorldContext → GameInstance → LocalPlayer → PlayerController → Pawn → RootComponent.
- It reads X/Y/Z from RootComponent + 0x210 and atomically publishes /tmp/sp_live_position.json.
- The Swift/AppKit HUD polls that JSON every 200 ms, displays X/Y/Z, draws the player marker, and displays the authentic BigMap edge arrow when the projected marker leaves the configured inner map rectangle.
- The JSON schema and C reader remain unchanged.

The privileged reader only reads target memory. It does not suspend the game, write target memory, inject code, create a dump, or alter SIP/code-signing settings. In the observed setup, macOS required the reader to be launched with sudo.

## Build

On the target Mac, with Xcode Command Line Tools installed:

~~~bash
set -euo pipefail

mkdir -p ~/SilverPalaceHUD
cd ~/SilverPalaceHUD

curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/archive/source/tools/sp_live_position_reader.c" -o sp_live_position_reader.c
curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/archive/source/hud/SilverPalaceHUD.swift" -o SilverPalaceHUD.swift

clang -O2 -Wall sp_live_position_reader.c -o sp_live_position_reader
swiftc -swift-version 5 -O -framework Cocoa -framework ImageIO -framework UniformTypeIdentifiers SilverPalaceHUD.swift -o SilverPalaceHUD
~~~

The current map HUD requires AppKit, ImageIO, and UniformTypeIdentifiers. The C reader is the same existing source; rebuilding it is not required if the already working binary is present. The one-command launcher also stages the already exported `Img_BigMap_Arrow_1.png` texture into the HUD directory.

## Run

1. Open Silver Palace in PlayCover.
2. Keep the existing reader running. If it is not running, start it in Terminal:

~~~bash
cd ~/SilverPalaceHUD
PID="$(pgrep -f '[S]ilverPalaceClient' | head -n 1)"
if [ -z "$PID" ]; then echo "SilverPalaceClient not found"; exit 1; fi
sudo ./sp_live_position_reader "$PID" /tmp/sp_live_position.json
~~~

3. Quit the old HUD from the SP HUD menu if it is still running, then launch the rebuilt HUD in another Terminal:

~~~bash
cd ~/SilverPalaceHUD
cp "$HOME/SilverPalaceMapInventory/map_image_probe/ui_map_resources_expanded/SilverPalace/Content/UI/Common/Atlas/Icon/BigMap/Img_BigMap_Arrow_1.png" img_bigmap_arrow_1.png
./SilverPalaceHUD /tmp/sp_live_position.json img_map_arrow.png img_bigmap_arrow_1.png
~~~

4. Open the macOS menu-bar item SP HUD → Choose Map Image… and select the already assembled full map image. The HUD stores the selected file path in UserDefaults, so it will be restored on later launches. If the file is moved, select it again.

The HUD appears near the top-right and remains above the game, including full-screen spaces. The panel is click-through; image selection is performed from the menu-bar item. Hide / Show HUD controls the panel. Quit HUD exits the overlay.

## Marker transform

The selected image is treated as the full, uncropped map extent described by the validated MapType 1/2 runtime parameters:

- MapImageOriginSize = 10240 × 8192
- MapSizeInWorld = 400000 × 320000
- MapCenterPosInWorld = (95852.1902, 75424.9497)
- PixelSizeRate = 39.0625

The marker uses the native WorldPosToMapOriginPos projection, with no widget pan/zoom:

~~~text
mapPixelX = 5120 + (worldX - 95852.1902) / 39.0625
mapPixelY = 4096 + (worldY - 75424.9497) / 39.0625
~~~

These origin pixels are normalized by 10240×8192 and then projected into the selected image's pixel rectangle. The HUD shows the image's actual pixel dimensions and the current map-origin pixel coordinates.

The image is drawn aspect-fit without being stretched. If its aspect ratio differs from 1.25 by more than 1%, the HUD warns ASPECT MISMATCH; alignment unverified. If the aspect ratio matches, it reports that the aspect matches but still labels the full image extent as assumed. A matching aspect ratio does not prove that the selected image is uncropped, correctly oriented, or geographically identical to the runtime map. Confirm those properties visually before treating the marker as calibrated.

No Offset or ScaleValue is applied to the full-map origin conversion. HUD zoom and pan are then applied by the local image-view transform; the player projection is evaluated against that displayed image rectangle.

## BigMap off-screen direction arrow

The edge indicator uses the exact texture exported from:

`/Game/UI/Common/Atlas/Icon/BigMap/Img_BigMap_Arrow_1`

The launcher expects the existing local PNG at:

`~/SilverPalaceMapInventory/map_image_probe/ui_map_resources_expanded/SilverPalace/Content/UI/Common/Atlas/Icon/BigMap/Img_BigMap_Arrow_1.png`

No broad asset re-export is needed. The launcher copies that file to `~/SilverPalaceHUD/img_bigmap_arrow_1.png`. A missing source file stops the launch and prints the exact path to restore.

The geometry follows the game data and UMG export:

- `c_mapconfigtable.data` gives BigMap `RectLengthRatio=0.8` and `RectWidthRatio=0.8`.
- `USPMapSystem_CalcRectIndicator` checks the target against a rectangle centered in the map view, then clips the ray from the view center to the nearest rectangle edge. Its angle is the target-vector angle from +X.
- The edge marker is placed at that intersection. The authentic arrow image uses its 60×48 UMG brush, vertical scale 5, and 70-unit radial offset. The source PNG artwork points upward; the combined image/parent rotation is `TargetAngle+90°` in the HUD's y-down drawing coordinates.
- The HUD scales those UMG dimensions against the saved BigMap reference viewport 2560×1440, so the 70-unit offset and 60×240 drawn arrow remain proportionate as the window is resized.
- When the projected player position remains inside the 80%×80% rectangle, the regular player marker stays at its exact projected position and the off-screen arrow is hidden. When it leaves that rectangle because of HUD zoom/pan or map-extent overflow, the marker is placed at the clipped edge and the BigMap arrow points toward the player.

The PNG is the exact BaseColor texture, not the full `M_UIFX_BigMap_6` material. Its shader distortion/dissolve treatment and animation are not reproduced in AppKit; the HUD reproduces the texture, brush proportions, placement, and angle composition.

## Important limits

- The HUD uses the existing first-WorldContext/first-LocalPlayer position reader. It does not identify the character by UObject name/class.
- Player positions outside the configured world rectangle are projected to the same 80%×80% edge indicator rectangle when finite; the status label still reports that the player is outside the configured map extent.
- The numeric enum values for MapType.BigMap and MapType.MiniMap remain a strong runtime correlation (1 and 2 respectively), not a direct enum declaration proof. Both use the same validated 10240×8192 map origin.
- The Swift change has been committed and source-read back, but it has not yet been compiled or run on the target Mac. The first local build/run is the integration test. The assistant's Linux container could not resolve raw.githubusercontent.com, and it cannot compile AppKit code for macOS.
- The current one-command launcher supervises the HUD and uses the fixed-purpose privileged stop helper on normal exit, interruption, or HUD failure. The helper validates the tracked PID, command line, and process start identity before signalling the reader; it does not use a broad `pkill`.
- The first local build/run remains the integration test because this source has not yet been compiled or run on the target Mac.
## One-command launch (first-time privileged setup, then no password prompts)

Open Silver Palace in PlayCover first. In Terminal, run this single command:

~~~bash
curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/archive/source/hud/run_live_map_hud.sh" -o "$HOME/SilverPalaceHUD-run.sh" && /bin/bash "$HOME/SilverPalaceHUD-run.sh"
~~~

On the first run only, macOS requests your administrator password to install the existing read-only C reader as a root-owned binary under /Library/PrivilegedHelperTools/SilverPalaceHUD, install a root-owned fixed-purpose launcher, and add a narrowly scoped sudoers rule. The rule permits only that launcher with no command-line arguments. The launcher finds the running SilverPalaceClient itself, terminates any older reader writing the same JSON path, removes the possibly root-owned old JSON file, starts the protected reader, and waits for a valid coordinate sample.

On subsequent runs, the same command downloads/rebuilds the Swift HUD and starts the reader through sudo -n; it does not ask for a password. The C reader source and its memory-reading chain are unchanged. The privileged helper is not writable by the normal user and only targets the SilverPalaceClient process and fixed /tmp/sp_live_position.json output.

If the game is not running, the helper reports that SilverPalaceClient was not found. Start the game before running the command. The first run may still ask for the macOS administrator password once; removing all administrative authorization before setup is not possible for this task_for_pid reader.


### File-picker activation note

The menu-bar HUD runs as an accessory app. The map chooser temporarily activates it as a regular app, presents a modal Open panel, then restores its prior accessory activation policy. The existing map image path remains saved in UserDefaults after selection.

## Original player arrow and heading

The current red/white circle is a temporary coordinate-alignment placeholder, not the intended final marker. The installed client inventory includes the original MiniMap sprite candidate `img_map_arrow`, plus `UMG_MiniMap_Icon` and `UMG_MiniMap_Pointer` widgets (regular and 2K variants). Updated map asset/config exporters now include those paths.

The correct next asset check is to run the updated `MapWorldAssetsExport` and `MapUiConfigExport` tools against the already mounted installed-client sources, then inspect the exported `img_map_arrow.png` and the UI JSON reference report. Do not recreate the icon.

Heading rotation is deliberately not hardcoded yet. The working reader returns XYZ from RootComponent +0x210, but the archived trace does not prove a rotation offset. Run the new read-only `ida_player_marker_rotation_trace.py` in the existing IDA database before extending the reader with yaw. No guessed RootComponent offset should be added.

## HUD and reader shutdown behavior

Current-build limitation: the detached root reader continues after the HUD quits. Until the lifecycle update is installed, stop it manually with:

~~~bash
sudo pkill -TERM -x sp_live_position_reader
~~~

Next-version design: keep the launcher as a foreground supervisor of the HUD child. On HUD exit/crash or launcher termination, shell cleanup calls a fixed no-argument privileged stop helper. The helper uses a root-owned PID/session identity record, verifies the exact reader command line and process start identity, sends SIGTERM, and escalates only against that same verified process. It must not use a broad `pkill -f` cleanup. No lifecycle implementation is present in the current build yet.
