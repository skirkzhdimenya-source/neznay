# Repository rules — neznay

These rules are mandatory for every change to this repository, including uploads, reports, evidence archives, scripts, and documentation.

## 1. Root layout is strict

The repository root must contain exactly these two entries:

- `j.txt`
- `archive/`

**`j.txt` is the only file allowed at the repository root.** The `archive/` directory is the only other root entry.

Never create, upload, commit, or leave any report, ZIP, source file, README, temporary file, dataset, or other artifact directly in the root. Do not add any other root-level directories.

## 2. Canonical locations

Place all non-root project content under `archive/`:

- Research and tool output reports: `archive/reports/` (use an existing topic subdirectory such as `probes/`, `ida/`, or `inventory/` where appropriate).
- Evidence bundles and source-asset ZIPs: `archive/evidence/`.
- Source code, scripts, and project tooling: their existing locations under `archive/source/`.
- Extracted datasets and data files: `archive/data/`.
- Documentation and workflow rules: `archive/docs/`.

When preparing an upload instruction for the user, give the exact destination inside `archive/`; never tell them to upload a project artifact to the repository root.

## 3. Mandatory GitHub workflow

Before every repository change:

1. Fetch the current `main` head and inspect the relevant paths. Do not rely on a remembered or stale commit SHA.
2. Preserve existing project files and their history; move misplaced artifacts rather than deleting evidence.
3. Commit every new or moved project artifact under its canonical `archive/` path.
4. After the change, read back the changed files and verify the current `main` tree.
5. Verify the root listing explicitly. It must contain exactly `j.txt` and `archive/`; `j.txt` must remain unchanged unless the user explicitly requests editing it.
6. Verify that the recursive tree inspection is complete and not truncated. If GitHub truncates a recursive tree response, inspect the relevant subtrees separately rather than claiming the full tree was checked.

A change is not complete until the root-layout check passes. If an upload or prior commit has left an artifact in the root, move it into the correct `archive/` directory before proceeding with the research task.

## 4. Response and work-session time limit

**One assistant response/work cycle must never consume more than 20 minutes.**

- Treat 20 minutes as a hard maximum for all research, tool calls, coding, repository operations, and verification performed for one answer. Do not silently roll the work into the same answer beyond that limit.
- When the limit is approaching, stop extending the current cycle and return the useful, verified results already obtained, even if the task is not fully complete.
- State clearly what was completed, what remains unverified, and the next concrete step.
- Continue unfinished work only in a subsequent response/work cycle. Do not promise background work or a later delivery.
- For interactive repository-development sessions, check elapsed time after each meaningful action and provide a clear status before ending the cycle.

## 5. Current investigation

These repository-layout and time-limit rules also apply to the Silver Palace reverse-engineering and map/HUD research. Keep IDA scripts and analysis outputs in their existing `archive/source/` and `archive/reports/` locations. Keep Lua bytecode bundles and other binary evidence in `archive/evidence/`.

## 6. User-pasted IDA reports

When the user pastes an IDA/analysis report directly into chat, treat that text as the report input. The assistant must create and commit the corresponding report document itself under `archive/reports/ida/` (or the more specific existing report subdirectory when appropriate). Do not ask the user to upload or re-upload the pasted text to GitHub. Use a descriptive filename based on the report heading, preserve the supplied technical facts, and distinguish a concise analysis/summary from a verbatim raw trace. If the full raw trace is preserved, use the matching `.txt` filename; if only analyzed findings are retained, use an explicit `_Analysis.md` suffix. After saving, read back the file and verify the canonical path and repository layout before continuing the investigation.

## 7. Mandatory IDA function naming

Function naming is part of the required analysis workflow, not optional cleanup. The detailed rules live in [IDA_ANALYSIS_RULES.md](../source/tools/map_asset_inventory/chest_probe/IDA_ANALYSIS_RULES.md) and must be followed for every Silver Palace IDA task.

- As soon as a function's purpose is established or a supported hypothesis is formed, rename it directly in the active IDA database. Do not stop at reporting a suggested name.
- Use a normal semantic name for a confirmed purpose. Use the exact `HYP_` prefix for a supported but unconfirmed interpretation. Do not invent names for unknown functions.
- Add an IDA function comment for every rename, recording `CONFIRMED` or `HYPOTHESIS` and the concrete evidence.
- Every subsequent IDA script must carry forward the complete existing rename manifest and extend it. Preserve analyst-assigned names; do not silently revert names to `sub_XXXXXXXX` or omit earlier renames.
- A naming/apply script must actually apply names and comments to the IDA database when run, verify the result, and report collisions or skipped names. A report that merely lists proposed names is not a substitute.
- Keep reusable IDA naming/apply scripts under `archive/source/`; keep their analysis reports under `archive/reports/ida/`.
- Renaming and comments modify IDA database metadata only. They do not authorize instruction patching, executable modification, process attachment, or live memory access.

Before producing another trace, check the existing rename rules and manifest so the user is not sent through the same analysis or renaming work again.
