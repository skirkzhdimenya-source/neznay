# Silver Palace live map HUD

The HUD consumes the existing read-only live-position reader and draws the original player marker on the verified SP_WP 6×4 tile image. The marker crop is now derived from the exact 24-tile pixel layout, the Lua/native tile-axis path, and the MapCfg selected by the saved world-position sample. This source update has not yet been compiled or run on the target Mac; successful build/runtime alignment is not claimed until that local test. The unverified BigMap edge arrow remains disabled; the C reader source, memory-reading chain, and JSON schema are unchanged.

## Live position pipeline

- The read-only C process obtains the current SilverPalaceClient Mach task port.
- Every 200 ms it reads GameEngine → WorldContext → GameInstance → LocalPlayer → PlayerController → Pawn → RootComponent.
- It reads X/Y/Z from RootComponent + 0x210 and atomically publishes /tmp/sp_live_position.json.
- The Swift/AppKit HUD polls that JSON every 200 ms, displays X/Y/Z, and draws the player marker using a static map-origin projection. The latest user test reports incorrect marker placement; that projection is not currently calibrated against the selected PNG.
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
swiftc -swift-version 5 -O -framework Cocoa -framework ImageIO -framework UniformTypeIdentifiers -framework CryptoKit SilverPalaceHUD.swift -o SilverPalaceHUD
~~~

The current map HUD requires AppKit, ImageIO, UniformTypeIdentifiers, and CryptoKit. The C reader is the same existing source; rebuilding it is not required if the already working binary is present. The one-command launcher stages only the already exported original `img_map_arrow.png` player-marker texture.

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
cp "$HOME/SilverPalaceMapInventory/map_image_probe/minimap_marker_assets/SilverPalace/Content/UI/Common/Atlas/Sprites/MainModule/MainModule_BigWorld/BW_SmallMap/MiniMap/UPData/img_map_zhishi.png" img_map_zhishi.png
./SilverPalaceHUD /tmp/sp_live_position.json img_map_arrow.png img_bigmap_arrow_1.png img_map_zhishi.png
~~~

4. Open the macOS menu-bar item SP HUD → Choose Map Image… and select the verified SP_WP 6×4 tile image (SHA-256 listed in the Marker transform section). Only the exact file contents enable the calibrated player marker. The HUD stores the selected file path in UserDefaults, so it will be restored on later launches. If the file is moved, select it again.

The HUD appears near the top-right and remains above the game, including full-screen spaces. The panel is click-through; image selection is performed from the menu-bar item. Hide / Show HUD controls the panel. Quit HUD exits the overlay.

## Marker transform

The verified selected image is a 6-column × 4-row crop of the 10×8 runtime map origin. The runtime geometry for the resolved WorldID 100 / MapCfgID 1 sample is:

- MapImageOriginSize = 10240 × 8192
- MapSizeInWorld = 400000 × 320000
- MapCenterPosInWorld = (95852.1902, 75424.9497)
- PixelSizeRate = 39.0625
- Configured tile size = 1024 × 1024 origin pixels

The native WorldPosToMapOriginPos projection remains unchanged:

~~~text
atlasX = 5120 + (worldX - 95852.1902) / 39.0625
atlasY = 4096 + (worldY - 75424.9497) / 39.0625
~~~

The selected PNG starts at configured column 2, row 2. Each configured tile is 1024 × 1024 origin pixels and each exported source tile is 768 × 768 PNG pixels. The selected-image projection is therefore:

~~~text
imageX = (atlasX - 2048) * 0.75
imageY = (atlasY - 2048) * 0.75
normalizedX = imageX / 4608
normalizedY = imageY / 3072
~~~

The user-run pixel probe matched all 24 selected PNG cells to their source SP_WP textures with exact RGB identity and confirmed only normal top-to-bottom / left-to-right order. The Lua tile manager returns (column,row), native AddTile uses first integer for horizontal placement and second for vertical placement, and this NSView is flipped with respectFlipped=true when drawing the image. No additional Y inversion is applied.

The HUD verifies the selected image's SHA-256 and exact 4608 × 3072 dimensions when loading it. Only this verified image enables the player marker; any other image can still be displayed, but the marker is hidden and the HUD labels the image unverified.

No Offset or ScaleValue is applied to this static map-origin conversion. HUD zoom and pan are then applied by the local image-view transform; the player projection is evaluated against that displayed image rectangle. A player outside the selected 6×4 tile subset is not clamped to an edge; the marker is hidden and the HUD reports PLAYER OUTSIDE SELECTED MAP.

## Verified selected map image and crop

The user's current persisted selection is:

- `~/Desktop/SP_WP_map_candidate_6x4.png`
- 4608 × 3072 px; SHA-256 `e1a55dafbb53ed7bb2fc146335f23ab8009c69307464a24d56d10e4caed8f14d`.
- It contains exactly 24 source SP_WP PNGs, each 768 × 768, in this row-major order:

~~~text
1000 1001 1002 1003 1004 1005
1020 1021 1022 1023 1024 1025
1040 1041 1042 1043 1044 1045
1060 1061 1062 1063 1064 1065
~~~

The four orientation checks were exact RGB comparisons. Normal top-down rows and left-right columns matched; reversed Y, reversed X, and reversed-both orders did not. The full source-hash inventory and output matrices are recorded in `archive/reports/probes/SilverPalace_Map_Tile_Layout_Probe_Result_20261220.md`.

The current coordinate sample resolves through the WorldSubRegion table to record ID `100001001001`, hence WorldID `100`; `C_WorldData[100]` selects MapCfgID `1`. This is the map configuration whose C_MapTile_SP records supply the 24 tiles.

The existing selected image is therefore not the full 10240 × 8192 atlas: it is the exact normal-order crop beginning at configured tile column 2, row 2. The current Swift source now applies that proven crop and only displays the marker when the selected file hash and dimensions match this exact image. It does not stretch the image, invent offsets, clamp off-subset positions, or change reader offsets/world-center/pixel size rate.

## BigMap off-screen direction arrow

Disabled in the restored pre-edge source snapshot; this does not imply that player-position alignment is working. The previous Swift port drew only the BaseColor PNG from `Img_BigMap_Arrow_1` and did not reproduce the `M_UIFX_BigMap_6` material's translucent opacity/distortion/dissolve output; this produced a visible rectangular background. The edge arrow will remain absent until its final material output can be reproduced. Do not copy or draw the raw BaseColor PNG as a finished arrow.

## Important limits

- The HUD uses the existing first-WorldContext/first-LocalPlayer position reader. It does not identify the character by UObject name/class.
- Player positions outside the selected 6×4 tile subset are not clamped to an artificial edge; the marker is hidden and the HUD reports `PLAYER OUTSIDE SELECTED MAP`.
- If a different image is selected or the file contents no longer match the verified SHA-256, the image may still be shown but the player marker is disabled.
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

## Player marker and heading

The main player marker uses the already exported original `img_map_arrow.png`. The HUD consumes the optional `yaw` field already present in the existing reader JSON and retains its current orientation offset. If the reader cannot produce a valid heading sample, the HUD reports `NO HEADING`. This BigMap edge-arrow change does not modify the C reader, its offsets, or the JSON contract.

The separate off-screen direction arrow is deliberately disabled in this restored baseline. Its raw BaseColor texture was not a valid standalone replacement for the game's material output.

## HUD and reader shutdown behavior

The launcher supervises the HUD and its reader as one managed session. Closing the HUD, a HUD crash, or launcher termination invokes the fixed-purpose privileged stop helper, which validates the tracked reader identity before signalling it. The helper does not use a broad `pkill`.
