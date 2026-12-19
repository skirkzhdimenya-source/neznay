# Silver Palace live map HUD

The HUD consumes the existing read-only live-position reader and overlays the player marker on the already obtained map image. The C reader and its memory-reading chain are unchanged.

## Live position pipeline

- The read-only C process obtains the current SilverPalaceClient Mach task port.
- Every 200 ms it reads GameEngine → WorldContext → GameInstance → LocalPlayer → PlayerController → Pawn → RootComponent.
- It reads X/Y/Z from RootComponent + 0x210 and atomically publishes /tmp/sp_live_position.json.
- The Swift/AppKit HUD polls that JSON every 200 ms, displays X/Y/Z, and draws a marker on the selected map image.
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

The current map HUD requires AppKit, ImageIO, and UniformTypeIdentifiers. The C reader is the same existing source; rebuilding it is not required if the already working binary is present.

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
./SilverPalaceHUD /tmp/sp_live_position.json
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

No Offset or ScaleValue is applied: those values belong to the currently panned/zoomed game widget, not the static full-map origin.

## Important limits

- The HUD uses the existing first-WorldContext/first-LocalPlayer position reader. It does not identify the character by UObject name/class.
- Player positions outside the configured world rectangle are not clamped to the map edge; the HUD reports PLAYER OUTSIDE MAP EXTENT.
- The numeric enum values for MapType.BigMap and MapType.MiniMap remain a strong runtime correlation (1 and 2 respectively), not a direct enum declaration proof. Both use the same validated 10240×8192 map origin.
- The Swift change has been committed and source-read back, but it has not yet been compiled or run on the target Mac. The first local build/run is the integration test. The assistant's Linux container could not resolve raw.githubusercontent.com, and it cannot compile AppKit code for macOS.
- Current build limitation: `run_live_map_hud.sh` detaches the reader, so quitting the HUD alone does not stop it. Until the lifecycle fix is implemented, stop it manually with `sudo pkill -TERM -x sp_live_position_reader`.
- Next-version requirement: the launcher must manage HUD and reader as one session; quitting the HUD or terminating the launcher must stop only the exact reader process it started, including on startup failure or HUD crash. Use a tracked PID/session identity and a narrowly scoped privileged stop helper; do not kill unrelated reader processes.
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
