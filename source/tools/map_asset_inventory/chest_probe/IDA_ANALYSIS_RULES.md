# IDA analysis rules — Silver Palace

## Persistent IDB and incremental naming

The user's active IDA database is persistent working state. Function names and comments successfully applied to that IDB remain present between normal script runs.

1. When a function's role is confirmed, give it a semantic name without `HYP_`. When the role is supported but not proven, use `HYP_` and document the evidence plus what remains unknown. Do not invent names for unknown functions.
2. Apply new names/comments directly to the IDB as soon as evidence supports them. Preserve analyst-owned non-generic names. Only correct/promote one of our own names when new evidence justifies it.
3. **Normal probes carry only the delta.** A probe's rename list contains only new names or explicit corrections/promotions introduced by that probe. It does not contain prior entries. Apply and verify only those delta entries.
4. Existing names/comments must be taken from the active IDB and reused in new reports/scripts. Do not reapply or re-verify the historical list on each run; doing so wastes time and risks overwriting analyst edits.
5. Keep the cumulative recovery list in the separate file `ida_function_rename_manifest.json`. Update it whenever a new/corrected name is applied. This file is a recovery backup, never a routine probe payload.
6. Only when restoring/rebuilding a fresh or lost IDB, use the complete recovery registry through a dedicated one-time restore script/action. Never couple full-registry restoration to ordinary analysis probes.
7. For each delta operation, use IDA APIs to apply the names and comments, then verify the exact changed EAs. Report renamed/already-correct/collision/skipped/comment-error counts for that delta only.
8. Keep script output/report references semantic: use existing names rather than reverting to `sub_XXXXXXXX`. Do not ask the user to rerun an already completed trace to reconstruct names/comments.
9. Keep IDB metadata separate from the executable. Do not patch instructions, modify the app binary, attach to the game, read live memory, or write game memory.

## Evidence handling

- Prefer direct disassembly/decompiler data and exact function-pointer registrations over nearby string ordering.
- Do not infer a callback's meaning from an adjacent string if the metadata layout may interleave or reorder callback pointers and names.
- Distinguish a Lua binding/argument adapter from the native method it invokes. Name the adapter accordingly.
- Distinguish map texture-tile placement from world-to-map coordinate projection.
- Mark unresolved C_MapTable/Lua configuration application paths as unresolved; do not claim a data-flow path until it is traced.
- Promote a hypothesis only when new body, caller/callee, registration, or type evidence proves its role.
- Each normal probe must reuse the persistent IDB state and contain only its naming delta. The full cumulative recovery registry must remain separate from per-probe code.

## Scope of current map investigation

The current naming pass covers the already traced USPMapStatus, USPMapSystem, Lua adapters, map-grid classes, MapTile metadata, and SPMapView/image-tile-view functions. The next source trace must continue searching for the runtime parameter application path from map-table data into USPMapStatus.

## Repository layout gate

Before every GitHub change, follow [REPOSITORY_RULES.md](../../../../docs/REPOSITORY_RULES.md). The root must contain only `j.txt` and `archive/`; all reports, ZIPs, scripts, binaries, and documentation belong under `archive/`. Read back changed paths and verify the root listing after committing.

## Required behavior for future probes

- Never include the complete historical rename manifest in a routine analysis script.
- Never ask the user to run bulk reapplication when the current IDB already holds the verified names.
- If the IDB has been replaced or lost, first identify that explicitly; then use the separate recovery registry in one dedicated restore pass.
- A newly found or corrected function name belongs only in the next probe's small delta and in the central recovery registry after successful IDA verification.
- Check the matching worklog before writing a probe. Avoid duplicating an existing probe or requesting repeated output.
