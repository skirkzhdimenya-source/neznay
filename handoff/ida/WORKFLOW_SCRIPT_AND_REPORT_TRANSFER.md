# Silver Palace IDA Script + Report Workflow

This is the required workflow for all Silver Palace IDA investigations.

## 1. Delivering an IDAPython script

- Create each new IDAPython script as a new file under handoff/ida/ in skirkzhdimenya-source/neznay.
- Do not overwrite or delete prior scripts unless the user explicitly authorizes it.
- After the script is committed to GitHub, give the user the exact local path and one sync command: cd ~/neznay && git pull --ff-only.
- The user runs the script in the already-open IDA Pro database using File → Script file....
- Do not ask the user to paste large IDAPython scripts into the console.

## 2. Where IDA scripts must write reports

The report sender watches this exact directory by default:

~/SilverPalaceMapInventory/ida_map_recon/

Therefore every IDAPython report intended for transfer must be written directly into that directory.

Default sender selection:
$HOME/SilverPalaceMapInventory/ida_map_recon/IDA_*.txt, newest file first.

Report requirements:
- Plain text file with a name beginning IDA_ and ending .txt.
- Use a unique timestamp in each report filename.
- Write the complete result before the user invokes the sender.
- Print the absolute report path and a clear completion marker in IDA's output.
- Do not put transfer reports in ~/neznay/archive/reports/, ~/SilverPalaceMapInventory/archive/reports/, or any other directory unless the user changes the sender.

## 3. Sending reports

The only normal report-transfer command is:

    ~/SilverPalaceMapInventory/ida_scripts/send_ida_report.sh

The sender:
- Selects the newest IDA_*.txt from ~/SilverPalaceMapInventory/ida_map_recon/ when called without arguments.
- Verifies the report is inside ~/SilverPalaceMapInventory and is non-empty.
- Computes SHA-256 and checks ~/SilverPalaceMapInventory/ida_scripts/.sent_reports.tsv.
- If that exact report hash was transferred before, it prints REPORT_ALREADY_TRANSFERRED=True; this means it does not create another upload.
- Otherwise copies the report to ~/neznay/automap-transfer/, commits and pushes it to neznay/main, and prints GITHUB_REPORT=....

Never ask the user to manually run git add, git commit, or git push for an IDA report. Never replace this helper with a different transfer process.

The helper accepts an optional explicit report path:
    ~/SilverPalaceMapInventory/ida_scripts/send_ida_report.sh /absolute/path/to/IDA_Report.txt
Use that only when intentionally sending a specific report rather than the newest report.

## 4. Correct end-to-end sequence

1. Assistant adds a new script under neznay/handoff/ida/.
2. User runs: cd ~/neznay && git pull --ff-only
3. User runs the script in IDA via File → Script file....
4. Script writes IDA_<purpose>_<timestamp>.txt to ~/SilverPalaceMapInventory/ida_map_recon/.
5. User runs: ~/SilverPalaceMapInventory/ida_scripts/send_ida_report.sh
6. Assistant reads the resulting automap-transfer/<report>_upload_<timestamp>.txt from GitHub and analyzes it.

## 5. Rules that prevent the previous failure

- The IDAPython script output directory must match the sender's DEFAULT_DIR; this is not optional.
- A successful script run does not mean a report has been transferred.
- REPORT_ALREADY_TRANSFERRED=True is a SHA deduplication result, not evidence that the IDA script failed to run.
- If the sender reports an old report, inspect its exact GITHUB_REPORT path and compare its timestamp/purpose. Do not assume the user failed to run IDA.
- Do not ask the user to repeat an already completed step without first checking the output directory, report filename, sender selection, and SHA deduplication state.
- After transfer, use the actual GITHUB_REPORT path supplied by the user; do not guess a filename or substitute a prior report.

## 6. IDA investigation defaults

- Prefer static IDB analysis unless the user explicitly asks for a runtime probe.
- Do not attach the debugger, read live process memory, call Lua APIs, patch bytes, rename functions, or edit types unless the task specifically requires and the user has authorized it.
- Keep unconfirmed function names prefixed with HYP_.
- Report what is confirmed, what remains a hypothesis, and the next narrowly scoped investigation.
