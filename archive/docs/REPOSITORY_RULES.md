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

When the user pastes an IDA/analysis report directly into chat, treat that text as the report input. The assistant must save the supplied report itself, preserving its full contents, under `archive/reports/ida/` (or the more specific existing report subdirectory when appropriate) before continuing the investigation. Use a descriptive filename based on the report heading and a `.txt` extension for a plain-text trace. Do not replace the supplied report with an assistant-written summary, do not require a separate `_Analysis.md` file, and do not ask the user to upload or re-upload the pasted text. Record useful conclusions in the relevant existing research/documentation file when they belong there; create another descriptive document only when it represents a genuinely separate durable artifact. After saving, read back the file and verify the canonical path and repository layout.

## 7. Mandatory IDA function naming

Function naming is part of the required analysis workflow, not optional cleanup. The detailed rules live in [IDA_ANALYSIS_RULES.md](../source/tools/map_asset_inventory/chest_probe/IDA_ANALYSIS_RULES.md).

- As soon as a function's purpose is established or a supported hypothesis is formed, rename it directly in the active IDA database. Use a normal semantic name for confirmed behavior and the exact `HYP_` prefix for a supported hypothesis.
- Add or update an IDA function comment for every new or corrected name, recording `CONFIRMED` or `HYPOTHESIS` and the concrete evidence.
- **The active IDB is persistent.** Once a name/comment has been applied and verified, later scripts must rely on that existing database state. They must not reapply it.
- **Every ordinary probe is incremental.** Its rename payload must contain only newly discovered names and explicitly corrected/promoted entries from that probe. Verify only those changed entries. Do not copy, embed, reapply, or re-verify the complete historical manifest in every script.
- Keep the one cumulative recovery registry at `archive/source/tools/map_asset_inventory/chest_probe/ida_function_rename_manifest.json`. Update this registry when a new/corrected name is successfully applied. It is a backup/source of truth for rebuilding a lost or fresh IDB, not a per-probe payload.
- Use the full registry only for an explicit IDB recovery/rebuild or when the user asks for restoration. That must be a dedicated one-time recovery operation, separate from ordinary analysis.
- Preserve analyst-owned non-generic names; detect and report collisions/skips rather than overwriting unrelated work. Do not silently revert prior names to `sub_XXXXXXXX`.
- A normal naming/probe script must apply its delta through IDA APIs, verify those delta entries, and report delta counts. Prefer combining a small useful naming delta with genuinely new analysis; never rerun completed probes or repeat bulk rename work.
- Keep reusable IDA scripts under `archive/source/` and their reports under `archive/reports/ida/`. IDB metadata operations do not authorize instruction patching, executable modification, process attachment, or live-memory access.

Before producing another trace, reread the existing IDA rules and the relevant worklog. Reuse existing IDB names; do not make the user repeat naming work.

## 8. Mandatory preservation of user-provided research material

This rule applies to all project-related material the user sends directly in chat as text. It is not limited to IDA reports.

- Treat every user-supplied project result or research artifact as source material to preserve: conclusions, findings, analysis notes, command output, logs, traces, dumps, tables, extracted metadata, configuration text, and similar technical results.
- Save the material to a file in the correct canonical location under `archive/` and commit it to `main` before moving on to another analysis step or asking the user to repeat work. Do not leave substantive results only in chat context or memory.
- Preserve the user's supplied facts faithfully. Prefer a verbatim raw file with a descriptive name and an appropriate extension (`.txt`, `.log`, `.json`, `.csv`, etc.) when the user has supplied a raw result. Do not silently replace raw evidence with an assistant-written summary.
- When assistant analysis adds durable interpretation, confidence levels, implications, or next steps, record those findings in the relevant existing research/documentation file or in a new descriptively named document when a genuinely separate artifact is needed. A separate `_Analysis.md` file is not mandatory. Clearly distinguish direct user-provided evidence from assistant interpretation and link the findings to the preserved raw source where applicable.
- Choose the canonical subdirectory by material type: reports and findings under `archive/reports/` (use `ida/`, `probes/`, or another existing topic folder as appropriate); evidence bundles under `archive/evidence/`; extracted data under `archive/data/`; reusable scripts and source under `archive/source/`; project documentation under `archive/docs/`.
- Never ask the user to re-upload or re-paste material already present in the conversation. The assistant is responsible for creating the file, committing it, reading it back, and verifying its path.
- Preserve every distinct result as a separate artifact or append it to an explicitly cumulative log without destroying prior evidence. Do not overwrite or discard earlier user-provided material.
- Do not commit credentials, private keys, access tokens, or unrelated sensitive personal data. For such content, preserve a redacted project-safe version and state what was excluded.
- After every save, read back the committed file and verify its canonical path, current `main` head, root layout, unchanged `j.txt`, and non-truncated recursive tree, following the mandatory workflow above.

A task is not considered properly continued until the user's latest substantive text result has been persisted in the repository. This requirement applies to every Silver Palace research session, regardless of whether the result was pasted as a formal report or as ordinary chat text.

## 9. Separate persistent worklogs for separate workstreams

Do not use one undifferentiated memory/analysis document for unrelated project areas. Maintain a separate rolling worklog for each substantial task or subsystem.

- A worklog is the assistant's persistent continuity record for that specific workstream: goal and acceptance criteria, current state, completed investigations, evidence links, exact script names/paths and whether they were actually run, confirmed findings, hypotheses, failed approaches, mistakes to avoid, IDA rename/application status where relevant, and the next concrete step.
- Before continuing any workstream, find and reread its worklog. Do not rely only on chat memory, a prior answer, or a generic repository-wide summary.
- After every substantive user result, new probe, correction, decision, or discovered failure, update the matching worklog. Preserve history and lessons; do not overwrite earlier conclusions without recording why they changed.
- Preserve the user's raw supplied material separately under the correct `archive/` location as required by section 8. The worklog summarizes and links to evidence; it does not replace raw reports, logs, or data.
- When the user switches to a different project task or subsystem, switch to that workstream's worklog. Create a new dedicated worklog when one does not exist, rather than mixing unrelated work into the map log.
- Keep a small registry of active worklogs in this section so the correct document is easy to find. Add each new workstream document here when it is created.
- A separate worklog is a rolling working-memory document, not a mandatory `_Analysis.md` sidecar for every incoming report. Do not create duplicate summaries when updating the relevant worklog is sufficient.

### Active worklog registry

- Silver Palace map and HUD: [SILVER_PALACE_MAP_WORKLOG.md](SILVER_PALACE_MAP_WORKLOG.md)
- Silver Palace Core / SDK Explorer: [SILVER_PALACE_CORE_SDK_EXPLORER_WORKLOG.md](SILVER_PALACE_CORE_SDK_EXPLORER_WORKLOG.md)
