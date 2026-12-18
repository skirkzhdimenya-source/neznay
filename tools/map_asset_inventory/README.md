# Silver Palace map and actor inventory helpers

This directory contains read-only helpers for reviewing previously extracted Silver Palace data. The package inventory project is a historical first-pass tool; its active content root is pinned to one downloaded content directory. Do not use it as the next live-content scan without deliberately retargeting and validating that root.

## Review the existing World Partition actor inventory

This is the current next step. It reuses the already generated actor CSV and does not reopen game containers, inspect the running process, or create a memory dump.

Expected input:
- \`/tmp/SilverPalace_MainMiddleNear/Actors.csv\`

Download and run:

    mkdir -p ~/SilverPalaceMapInventory
    cd ~/SilverPalaceMapInventory
    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/tools/map_asset_inventory/ReviewActorInventory.py" -o ReviewActorInventory.py
    python3 ReviewActorInventory.py /tmp/SilverPalace_MainMiddleNear

Outputs are written to:

- \`/tmp/SilverPalace_MainMiddleNear/ReviewActors/ReviewActors_Report.txt\`
- \`/tmp/SilverPalace_MainMiddleNear/ReviewActors/GameplayActorShortlist.csv\`

The report is copied to the macOS clipboard when \`pbcopy\` is available. Paste the report into the chat for review.

The helper detects columns from the CSV header and prints the detected mapping. If a column is not recognized, the full header is included in the report so the mapping can be corrected without rerunning the expensive archive extraction.

Scores are only a triage aid. A high score is not proof that an actor is a puzzle or reward. Every candidate must be checked against its Blueprint class, source package, cell, component references, serialized transforms, and, where possible, live gameplay.

## Historical package inventory project

- \`MapAssetInventory.csproj\` and \`Program.cs\` perform a broad CUE4Parse inventory pass.
- \`ReviewCandidates.py\` ranks path/name candidates from that inventory.
- \`CheckMissingKeys.py\` checks whether selected GUIDs already have entries in macOS Keychain without printing key bytes.
- The current-map key-probe/capture helpers are retained for historical reproducibility only and are not part of the current workflow.

Never print or commit AES key bytes. Record only GUID, container provenance, mount status, and non-secret fingerprints.
