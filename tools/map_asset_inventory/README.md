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
