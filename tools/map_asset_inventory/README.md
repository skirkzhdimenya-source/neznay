# Silver Palace map asset inventory

This utility reuses the known-good local CUE4Parse checkout and game profile `EGame.GAME_SilverPalace`. It does not modify game files and never prints AES key bytes.

## Requirements

- The existing checkout at `~/CUE4Parse` (the tested source revision is `a7e32148`).
- .NET SDK 11.
- Current downloaded container directories and PlayCover `global.utoc/global.ucas`.
- The local 342-key file used by the existing sptool: `/tmp/SilverPalace_AES_Key_All342.txt`.

## Build and run

Download these two files into `~/SilverPalaceMapInventory`, so the project reference resolves to the sibling `~/CUE4Parse` checkout:

    mkdir -p ~/SilverPalaceMapInventory
    cd ~/SilverPalaceMapInventory
    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/tools/map_asset_inventory/MapAssetInventory.csproj" -o MapAssetInventory.csproj
    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/tools/map_asset_inventory/Program.cs" -o Program.cs
    dotnet run --project MapAssetInventory.csproj -- /tmp/SilverPalace_AES_Key_All342.txt /tmp/SilverPalace_MapAssetInventory

The project uses the actual `Normal-1.0.0.33-001` folder as its active root, registers the global IoStore container, enumerates UTOCs from the downloaded Silver Palace tree and PlayCover bundle, and submits each exact GUID/key pair to CUE4Parse.

## Outputs

- `Summary.txt`: mount status, remaining unloaded UTOC GUIDs, extension counts, and first candidate paths.
- `MapVisualCandidates.csv`: map/minimap/atlas/tile/UI map name candidates.
- `PuzzlePOICandidates.csv`: puzzle, POI, task-region, clue, treasure and related candidates.
- `WorldLevelPackages.csv`: non-generated map UMAP packages.
- `MountedContainers.csv`: container provenance, mount point, read order, key GUID, file count and encrypted-index metadata.

Candidate matching is intentionally broad and is not a classification of every result as a real map or puzzle. Duplicate paths across old and patched containers are retained with their container provenance so version precedence can be evaluated. No texture decoding or mass package loading is performed in this first pass.


## Review the existing candidate CSVs

After the first inventory run has created the CSVs, download the review helper and run it without rescanning the archives:

    cd ~/SilverPalaceMapInventory
    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/tools/map_asset_inventory/ReviewCandidates.py" -o ReviewCandidates.py
    python3 ReviewCandidates.py /tmp/SilverPalace_MapAssetInventory

It writes ranked, deduplicated shortlists and `Review_Summary.txt` into the inventory directory. The ranking is a triage aid, not proof that an asset is a map or a puzzle. Check the exact asset path and container provenance before extracting it.


## Check the unresolved current-build AES GUIDs

Before starting another scan, check whether any of the 14 unresolved GUIDs already have entries in macOS Keychain:

    cd ~/SilverPalaceMapInventory
    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/tools/map_asset_inventory/CheckMissingKeys.py" -o CheckMissingKeys.py
    python3 CheckMissingKeys.py

The helper prints only Keychain status and a short SHA-256 fingerprint. It does not print, copy, or save AES key bytes. The two older candidates that previously produced no new CUE4Parse mount still require a fresh successful mount before they can be published.

## Historical 64-MiB probe — superseded

The earlier limited probe searched one memory block from the retained `1.0.0.31` core. Its zero-match result does not test the five `1.0.0.33` map GUIDs. Do not run `ProbeCurrent33MapKeys.py` for current-build key discovery. Use the guarded fresh capture and metadata-gated full-dump steps below.
## Fresh current-build core capture required before searching .33 map GUIDs

The old `~/sp.multikey.core` was captured while the game was still on `1.0.0.31`. It must not be used to search for keys belonging to the five new `1.0.0.33` map-patch containers. The earlier no-candidate result from the old 64-MiB scan is not evidence that the .33 keys are absent.

Capture a new core only after the current game is open in the 1.0.0.33 world and the process has open files from the exact `Normal-1.0.0.33-001` directory:

    cd ~/SilverPalaceMapInventory
    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/tools/map_asset_inventory/CaptureCurrent33Core.sh" -o CaptureCurrent33Core.sh
    bash CaptureCurrent33Core.sh

The capture script performs preflight checks before deleting the old core: exactly one game process must exist, the process must have visible open files under the .33 content root, LLDB must be available, and projected free disk space must be sufficient. It then uses LLDB `process save-core`, detaches, verifies that the output is a nonempty Mach-O file, fixes local file ownership/permissions, and writes `/tmp/SilverPalace_Current33_CoreCapture.txt` as evidence. If preflight fails, the old core is left intact.

Only after the new core and metadata file exist may the targeted full-dump scanner be run:

    cd ~/SilverPalaceMapInventory
    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/tools/map_asset_inventory/ProbeCurrent33MapKeysFullDump.py" -o ProbeCurrent33MapKeysFullDump.py
    .venv-map-probe/bin/python ProbeCurrent33MapKeysFullDump.py

The scanner checks the capture metadata version, exact core path and byte size, and confirms that the capture metadata lists open files under the .33 content root. It then reads the new core sequentially and searches only the five target GUIDs. Any passing candidate still requires isolated CUE4Parse validation against the exact UTOC.
