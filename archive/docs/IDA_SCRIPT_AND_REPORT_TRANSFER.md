# Silver Palace IDA Script + Report Workflow

This is the canonical workflow for Silver Palace IDA investigations. IDA reports use the existing local sender; Terminal probes use their separate archival workflow in `archive/docs/REPOSITORY_RULES.md`.

## 1. IDAPython source location and execution

- Keep reusable IDAPython scripts in `archive/source/tools/map_asset_inventory/chest_probe/ida/`.
- Commit each new script as a new file. Do not overwrite or delete earlier script versions unless explicitly authorized.
- On the Mac, sync the repository with: `cd ~/neznay && git pull --ff-only`.
- In the already-open IDA Pro database, run the script using **File → Script file…**. Do not use Shift+F2 or paste a large script into the console.
- Prefer static IDB analysis unless a runtime probe is explicitly requested. Do not attach a debugger, read live memory, patch bytes, or make IDB changes unless separately justified and authorized.

## 2. IDA report output contract

The existing report sender watches this exact directory:

`~/SilverPalaceMapInventory/ida_map_recon/`

Every report intended for the sender must:
- be a plain-text file named `IDA_<purpose>_<timestamp>.txt`;
- be written directly into that directory, which already exists;
- contain the complete result;
- print its absolute path and a completion marker in IDA's output.

Do not redirect IDA reports to `/tmp`, `archive/reports`, or a new scratch directory. The sender reads the local report from `ida_map_recon`.

## 3. Sending and archiving

Use the existing helper:

`$HOME/neznay/archive/source/tools/map_asset_inventory/chest_probe/ida/send_ida_report.sh`

Without arguments it selects the newest `IDA_*.txt` from `ida_map_recon`. It validates the report, computes SHA-256, and checks `.sent_reports.tsv` for duplicates. An optional explicit report path is supported:

`$HOME/neznay/archive/source/tools/map_asset_inventory/chest_probe/ida/send_ida_report.sh /absolute/path/to/IDA_Report.txt`

The canonical GitHub destination after the repository migration is:

`~/neznay/archive/reports/ida/`

**One-time local helper adjustment required:** the existing Mac helper was originally configured to copy into `~/neznay/automap-transfer/`. Change only that destination to `~/neznay/archive/reports/ida/`, preserving its selection, validation, SHA-deduplication, commit, push, and readback behavior. The helper is an external local file, not stored in this repository; a GitHub change cannot modify it. Do not treat the helper as migrated until it reports the new `GITHUB_REPORT=archive/reports/ida/…` path and the file is read back from GitHub.

Never ask the user to manually stage or commit the IDA report. Do not replace the established sender with a second upload process.

## 4. Correct end-to-end sequence

1. Assistant commits the new IDAPython source under `archive/source/tools/map_asset_inventory/chest_probe/ida/`.
2. User runs `cd ~/neznay && git pull --ff-only`.
3. User runs the script in IDA via **File → Script file…**.
4. The script writes `IDA_<purpose>_<timestamp>.txt` to `~/SilverPalaceMapInventory/ida_map_recon/`.
5. User runs `$HOME/neznay/archive/source/tools/map_asset_inventory/chest_probe/ida/send_ida_report.sh`.
6. The helper prints its exact `GITHUB_REPORT` path. Assistant reads that exact path from GitHub and verifies the actual report; it must be under `archive/reports/ida/`.

## 5. Rules against repeat-work and false success

- A successful script run does not mean the report has been transferred.
- `REPORT_ALREADY_TRANSFERRED=True` means the exact report hash was previously sent; inspect the reported path and timestamp before asking for another run.
- If the helper returns an unexpected old report, inspect its exact path, timestamps, output directory, and SHA deduplication state. Do not assume the user failed to run IDA.
- Preserve full raw reports. Do not replace them with assistant summaries.
- Distinguish an IDA execution result from the GitHub archive result; only claim transfer after the helper reports success and the committed file is read back.

## 6. IDA analysis defaults

- Reuse existing IDB names and comments. Keep unconfirmed function names prefixed with `HYP_`.
- Do not repeat completed traces or bulk-renaming work.
- Report confirmed facts, hypotheses, and missing evidence separately.
