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
