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

## Probe the five current 1.0.0.33 main-map containers

This is a bounded follow-up to the previous validated memory scan. It reuses the already existing `~/sp.multikey.core` and only the 64-MiB block(s) whose offsets were present in `/tmp/SilverPalace_MultiKeyScan.txt`. It never creates or overwrites a dump.

Download and run the scanner:

    cd ~/SilverPalaceMapInventory
    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/tools/map_asset_inventory/ProbeCurrent33MapKeys.py" -o ProbeCurrent33MapKeys.py
    python3 ProbeCurrent33MapKeys.py

The scanner targets only the five current `Normal-1.0.0.33-001` map-split UTOCs. For aligned-memory candidates it requires the exact target GUID immediately before the 32-byte key, using the confirmed FGuid byte order, and also checks the encrypted Directory Index's first block. Hex/Base64 hits are marked as lacking adjacent-GUID evidence. Every candidate is only staged under a separate `SilverPalace-Candidate-IoStore-...` Keychain service; the normal active key services and `AES_Key.txt` are not modified.

Outputs:
- `/tmp/SilverPalace_Current33_MapKeyCandidates.tsv`: candidate manifest with fingerprints and Keychain service names, but no key bytes.
- `/tmp/SilverPalace_Current33_MapKeyProbe.txt`: clipboard-ready readable report.

### Validate candidates against the exact UTOC

Only run this after the scanner created a non-empty candidate manifest:

    mkdir -p ~/SilverPalaceMapInventory/key_validator
    cd ~/SilverPalaceMapInventory/key_validator
    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/tools/map_asset_inventory/key_validator/KeyValidator.csproj" -o KeyValidator.csproj
    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/tools/map_asset_inventory/key_validator/Program.cs" -o Program.cs
    dotnet run --project KeyValidator.csproj -- /tmp/SilverPalace_Current33_MapKeyCandidates.tsv

The validator creates a fresh isolated CUE4Parse provider for each candidate and registers only its exact target UTOC. A candidate is confirmed only when it was initially unloaded, `SubmitKey` mounts at least one VFS, and the exact expected UTOC path appears in `MountedVfs`. Only a uniquely successful candidate is promoted to the normal macOS Keychain service `SilverPalace-IoStore-GUID`. Failed candidates are removed from the staging service. Ambiguous or runtime-error candidates are not promoted.

The validator does **not** edit `AES_Key.txt`. Publish a mapping only after reviewing the report and rerunning the current inventory with the confirmed key.

### Python environment for the current-map probe

The scanner uses NumPy and PyCryptodome. Keep these dependencies isolated from system Python and IDA:

    cd ~/SilverPalaceMapInventory
    python3.11 -m venv .venv-map-probe
    .venv-map-probe/bin/python -m pip install --upgrade pip
    .venv-map-probe/bin/python -m pip install numpy pycryptodome
    .venv-map-probe/bin/python ProbeCurrent33MapKeys.py

Use the same `.venv-map-probe/bin/python` command for repeat runs. Do not install packages into IDA's embedded Python.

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
