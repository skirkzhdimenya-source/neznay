# Silver Palace live coordinate HUD

This is the first functional HUD pipeline built on the pointer chain validated in RESEARCH.md §§136–138.

## What it does

- A read-only C process obtains the current SilverPalaceClient Mach task port.
- It resolves the main image and ASLR slide at runtime.
- Every 200 ms it re-reads the live chain:
  GameEngine → WorldContext → GameInstance → LocalPlayer → PlayerController → Pawn → RootComponent.
- It reads the three doubles at RootComponent + 0x210.
- It atomically publishes a JSON sample to /tmp/sp_live_position.json.
- The Swift/AppKit overlay reads that file and shows X/Y/Z in a click-through, always-on-top panel.
- The Pawn pointer is shown so party-character switches can be observed.

The privileged reader only reads target memory. It does not suspend the game, write target memory, inject code, create a dump, or alter SIP/code-signing settings. In the observed setup, macOS required the reader to be launched with sudo.

## Build

On the target Mac, with Xcode Command Line Tools installed, run:

    mkdir -p ~/SilverPalaceHUD
    cd ~/SilverPalaceHUD
    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/tools/sp_live_position_reader.c" -o sp_live_position_reader.c
    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/hud/SilverPalaceHUD.swift" -o SilverPalaceHUD.swift
    clang -O2 -Wall sp_live_position_reader.c -o sp_live_position_reader
    swiftc -swift-version 5 -O -framework Cocoa SilverPalaceHUD.swift -o SilverPalaceHUD

## Run

1. Open Silver Palace in PlayCover.
2. In Terminal window 1:

    cd ~/SilverPalaceHUD
    PID="$(pgrep -f '[S]ilverPalaceClient' | head -n 1)"
    if [ -z "$PID" ]; then echo "SilverPalaceClient not found"; exit 1; fi
    sudo ./sp_live_position_reader "$PID" /tmp/sp_live_position.json

3. In Terminal window 2:

    cd ~/SilverPalaceHUD
    ./SilverPalaceHUD /tmp/sp_live_position.json

The HUD appears near the top-right of the screen and is designed to remain above the game, including full-screen spaces. The menu-bar item SP HUD can hide/show or quit the overlay. Stop the reader with Ctrl+C in Terminal window 1.

## Important limits

- This initial version is a live coordinate reader and a minimal overlay, not a polished release.
- It assumes the same SilverPalaceClient binary layout whose offsets were validated in RESEARCH.md. It checks every pointer on every poll and displays read errors instead of stale coordinates.
- It currently follows the first WorldContext and first LocalPlayer, matching the runtime layout observed so far.
- It does not yet identify the character by its UObject name/class.
- It has not been compiled or run on the user's Mac from this repository environment; the first local compile/run is the integration test.