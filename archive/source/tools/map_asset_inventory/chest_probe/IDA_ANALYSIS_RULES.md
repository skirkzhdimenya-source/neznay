# IDA analysis rules — Silver Palace

## Function naming: confirmed vs hypothesis

This is a required workflow rule for all Silver Palace IDA analysis scripts and manual analysis.

1. **Confirmed function purpose:** rename the function with a normal semantic name, without `HYP_`.
   - Example: `USPMapStatus_PosWorldToMap`.
   - Confirmation must come from the function body, an unambiguous registered function-pointer/name pair, a verified caller/callee relationship, or equivalent direct evidence.
2. **Reasoned but unconfirmed purpose:** rename it with the exact `HYP_` prefix.
   - Example: `HYP_USPMapView_InitializeTileView`.
   - Add a function comment describing the evidence, why the interpretation is plausible, and what remains unverified.
3. **Unknown purpose:** do not invent a semantic name. Keep the existing auto-name or use a neutral structural label. A hypothesis is appropriate only when there is actual supporting evidence.
4. **Promote hypotheses:** remove `HYP_` only after new evidence proves the function's role. Update its comment to record the evidence.
5. **Do not suppress useful renames because of uncertainty.** The correct action for a supported hypothesis is an `HYP_` name, not leaving every function as `sub_XXXXXXXX`.
6. **Preserve analyst work:** do not overwrite an existing non-generic name unless it is one of our own `HYP_` names being corrected/promoted. Report collisions and skipped names.
7. **Record evidence:** each function renamed by a project script should receive a function comment with confidence (`CONFIRMED` or `HYPOTHESIS`) and a concise evidence note.
8. **Separate IDB metadata from the executable:** function renaming and comments modify the IDA database only. Do not patch instructions or the app binary as part of this naming workflow.

## Evidence handling

- Prefer direct disassembly/decompiler data and exact function-pointer registrations over nearby string ordering.
- Do not infer a callback's meaning from an adjacent string if the metadata layout may interleave or reorder callback pointers and names.
- Distinguish a Lua binding/argument adapter from the native method it invokes. Name the adapter accordingly.
- Distinguish map texture-tile placement from world-to-map coordinate projection.
- Mark unresolved C_MapTable/Lua configuration application paths as unresolved; do not claim a data-flow path until it is traced.
- Every subsequent map-analysis script that changes or discovers function semantics must carry forward the complete project rename manifest and extend it with newly found functions. Do not make later scripts silently drop earlier confirmed or HYP_ names.
- Re-audit all already discovered function names and comments during consolidated passes; retain the exact confidence distinction and never remove HYP_ without new proof.

## Scope of current map investigation

The current naming pass covers the already traced USPMapStatus, USPMapSystem, Lua adapters, map-grid classes, MapTile metadata, and SPMapView/image-tile-view functions. The next source trace must continue searching for the runtime parameter application path from map-table data into USPMapStatus.

## Repository layout gate

Before every GitHub change, follow [REPOSITORY_RULES.md](../../../../docs/REPOSITORY_RULES.md). The root must contain only `j.txt` and `archive/`; all reports, ZIPs, scripts, binaries, and documentation belong under `archive/`. Read back the changed paths and verify the root listing after committing.

## Immediate application in the active IDA database

The naming rules above must be carried out in the user's working IDA database as soon as the relevant evidence is available.

1. For every function whose role is confirmed, immediately apply its semantic name in IDA and add a `CONFIRMED` function comment with the exact evidence (body behavior, registered name/function-pointer pair, or verified caller/callee relationship).
2. For every supported but not yet proven role, immediately apply a semantic name prefixed with `HYP_` and add a `HYPOTHESIS` comment explaining both the supporting evidence and the unresolved part.
3. Do not leave an understood or evidence-supported function as `sub_XXXXXXXX` merely because the current script is a trace script. Prefer including the accumulated rename manifest and its application directly in the next useful trace script, so one IDA run both updates names/comments and performs the new probe. Use a separate apply script only when there is no useful next probe to combine it with; do not ask the user to rerun an already completed trace. A list of suggested names in a text report is not enough.
4. Every new naming script must include the complete accumulated project rename manifest, not just functions from the newest trace. It must preserve existing analyst names and our previously assigned names, update comments when a hypothesis is promoted, and report name collisions/skips without overwriting unrelated analyst work.
5. After applying, verify the actual IDA names and comments through the IDA API and include the verification result in the output report. Do not claim that IDA was renamed unless the script output proves it.
6. Subsequent analysis scripts and reports must refer to already-renamed functions by their semantic names. Do not ask the user to rerun an already completed trace solely to recover names or comments that should have been retained in the IDB and manifest.

This requirement is mandatory for all future Silver Palace IDA work. Function names and comments are persistent project state and must be maintained alongside the research reports.
