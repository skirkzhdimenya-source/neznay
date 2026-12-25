# Silver Palace BigMap Controller — V4.3 implementation plan

**Date:** 2026-12-25  
**Branch:** `main`  
**Primary repo:** `skirkzhdimenya-source/neznay`  
**Runtime delivery:** separate PlayCover dylib via the established `SpMap` new-file handoff channel.  
**Working baseline:** V4.2 TRACE_BULK experiment; do not overwrite or lose the currently tested binary/source backup.

## Product goal

Add a small interactive control panel **inside the game UI**, for the custom BigMap chest-marker feature. This is not the existing standalone AppKit `SilverPalaceHUD`; do not launch a separate window or overlay process.

Panel controls:
1. Master enable/disable for the custom collection markers.
2. Zoom visibility threshold selector controlled by a slider with four discrete steps corresponding to the game's real `ZoomLevel2Config` levels.
3. Show collected chests as separate faded/ghost markers, default opacity target 50%.

Panel should be compact, movable only if the chosen in-game widget container naturally supports it, and should not interfere with the native BigMap, touch, mouse, or game input outside its own bounds.

## Confirmed runtime foundation

- The dylib transparently hooks the game's exported `luaL_loadbufferx` using Dobby and wraps the loaded Lua chunk; it does not modify game PAKs or the Mach-O.
- `s_CSM_M_Map` wrapper narrowly permits `TagType == 41 && IconID == 101033` through the BigMap filter and installs a private zoom config for TagType 41.
- `s_BW_CO_CollectionUISystem` registers under `UE.ESPLESystemType.CollectionObjectEditMode` / SystemIndex 6.
- Its native `OnSetMapTagNotify(self,true,{})` is empty. The working experimental patch handles this bulk request by enumerating the static `WorldCollectObjTable`, filtering TagType 41 / MapIconID 101033, and using the game's own `GetMiniMapTagData(id,true)` + `SetCollectionObjectMapTag(id)`.
- Runtime test: `total=3531`, `targetCandidates=471`, `setCalls=471`, `dataErrors=0`, `setErrors=0`.
- `s_BW_CO_WorldCollectionSystem` initializes `StaticServerItemMap` by iterating the entire `WorldCollectObjTable`. This is the static world registry, distinct from `ActiveCollectionInstanceIDs` / spawned `CollectionObjList` and near-radius actor streaming.
- Collected-marker removal is native and must be preserved. Confirmed status transitions from 1 to 3 invoke `RemoveCollectionObjectMapTag` through `OnStaticStatusChanged` or `OperateCollectionObjectInfo`. This is desired behavior.
- Stream-out removals are separate: only suppress target TagType 41 / IconID 101033 removals caused by mini-map instance streaming while BigMap is open.
- BigMap private zoom currently includes all four real zoom levels. Grid membership is created in `lt_Common_Map_MapLayerBase:BuildLayerGrids`, and the display pipeline uses `QueryLayerTagsData`; changing the config after the grid is built may require an explicit safe grid rebuild.

## Hard constraints

- Keep all behavior scoped to `TagType == 41 && IconID == 101033` (or its confirmed configuration equivalent `TagType == 41 && MapIconID == 101033`).
- Do not change global `C_MapTagTable` rows or other tag categories.
- Do not edit the installed game executable, PAK, UTOC, UCAS, or Lua bytecode.
- Do not hide the dylib, evade anti-cheat, or bypass integrity checks. Keep the plugin transparently loaded through the existing PlayCover mechanism.
- Preserve the stock completed-status path. Completed objects must stop appearing as active markers.
- Preserve MiniMap behavior and all unrelated BigMap tags.
- All new dylib source versions must be separate new files in `SpMap`; do not read/list/modify/delete existing files in that repository. Mac downloads by the user use authorized GitHub CLI.
- The active V4.2 experiment remains the rollback baseline until a clean successor passes local build and in-game validation.

## Implementation stages

### Stage 1 — establish the in-game UMG/Slate insertion path

Inspect the current script/UI resources and native bindings to prove which supported in-process UI path is available.

Targets to inspect/decompile first:
- `UIFunctionLibrary` (existing Script Release chunk; small utility module).
- `UIManager` and `UIManagerConfig`.
- `UIWidgetMemoryAudit` / `WidgetParserLayoutV1` only if they expose widget creation or lifecycle helpers.
- `s_CSM_MUI_MapUI`, `lt_Common_Map_MapViewMgr`, and the BigMap widget Lua module.
- Existing UMG JSON/widget tree for the BigMap root and any native map tag panel/controller.
- Native `SMapTagPanel` / `UMapTagPanel` bindings only if they offer a safe way to attach a sibling panel.

Required findings:
- Exact API used by this build to create/load a UUserWidget or dynamic UMG widget.
- Exact method to attach it to the game viewport or BigMap root (e.g. confirmed game wrapper, not guessed UE symbols).
- Input mode/focus/visibility lifecycle and reliable removal on map close/world teardown.
- Whether a compact pure-Lua-built UMG widget can be created from exposed UE classes, or a pre-existing generic panel can be reused.
- Confirm the game is using its own viewport and that controls receive touch/mouse without globally stealing input.

**Do not use the old AppKit `SilverPalaceHUD.swift` window for this feature.** It is a standalone overlay and does not satisfy the in-game UI requirement.

Stage 1 exit criterion: a minimal panel can be opened/closed inside the game's viewport with a button responding, and is destroyed/restored correctly without affecting other menus.

### Stage 2 — settings state and master toggle

Create one Lua-side settings state:
- `enabled` (default true to match current behavior).
- `minimumZoomStep` (default chosen to preserve the current all-level behavior; encode the mapping to the actual sorted four ZoomLevel2Config keys).
- `showCollected` (default false or true only after user experience decision; initial implementation should default false until ghost handling is validated).
- `collectedOpacity` (default 0.50).

Master toggle behavior:
- Off: remove only custom active markers and prevent bulk/stream-add hooks from adding new ones; stock MiniMap and all other tags remain unchanged.
- On: repopulate from the static registry using the proven bulk enumeration path.
- Repeated toggling must be idempotent and not create duplicate TagSign/TagUniqueMap entries.

### Stage 3 — live zoom threshold

- Derive the four sorted zoom level keys from `ZoomLevel2Config`; do not assume numeric values or visual order.
- Map slider steps to the actual level keys.
- Use the existing private ZoomType for target TagType 41.
- Investigate grid lifecycle and implement a safe refresh/rebuild when the threshold changes while BigMap is open. Do not merely mutate `ZoomLevelMap` and assume the already-built C++ spatial grids update.
- Verify all four positions against the actual map zoom behavior.

### Stage 4 — collected ghost markers

- Do not interfere with stock active marker removal.
- On transition to completed status, optionally create/update a **separate synthetic map marker identity** using the same coordinates and regional-box icon, with a collision-safe ID namespace.
- Prove TagSign generation, C++ tag UID constraints, map query uniqueness, and cleanup lifecycle before picking the synthetic identity format.
- Resolve alpha at the actual draw/widget layer: inspect `TagInfo`, MapTagPanel child widget, Image/Brush color and material path. Use per-widget/render opacity 0.50 if supported. If the stock widget does not expose a per-item alpha path, use a dedicated material/texture variant in memory only, without modifying packaged assets.
- If the game cannot safely distinguish active vs collected identities, defer ghosts rather than reusing the completed object's original TagID and breaking native removal.
- Handle status rollback/reopen, world changes, duplicate server notifications, and stale records.

### Stage 5 — persistence and lifecycle

- Persist settings in dylib-owned storage or another verified safe local preference mechanism; do not write into game save/config files.
- Reapply settings on Lua VM/module recreation and game world changes.
- Ensure UI is hidden/removed on BigMap close or game teardown without leaving stale widget references.
- Settings changes must not require game restart.

### Stage 6 — clean release and validation

- Remove diagnostic traceback spam and retain concise lifecycle/error counters.
- Keep a buildable source file and matching build script as a new SpMap handoff artifact.
- Validate:
  - master toggle on/off and re-on without duplicates;
  - four zoom thresholds;
  - distant active chests/mailboxes/locked chests visible only at selected levels;
  - completed markers disappear natively;
  - optional ghost markers remain at 50% opacity and do not duplicate active markers;
  - MiniMap and unrelated tags are unchanged;
  - BigMap open/close, world switch, app relaunch, and UI input remain stable.
- Do not label a version as release-ready until the user confirms the complete runtime test.

## Current first task

Begin Stage 1. Reuse the already exported Script Release PAK in:
`~/SilverPalaceMapInventory/map_image_probe/ui_map_script_container_probe_upstream_7d38ec3`

Disassemble/decompile and inspect these exact bytecode candidates first:
1. `UIFunctionLibrary.luac`
2. `UIManager.luac`
3. `UIManagerConfig.luac`
4. `UIItemBPManager.luac`
5. `WidgetParserLayoutV1.luac`
6. `s_CSM_MUI_MapUI.luac)
7. `lt_Common_Map_MapViewMgr.luac`

Output each decompiled source to a new dedicated directory. Then transfer only the relevant decompiled files via new files under `SpMap/handoff/` for review. Avoid re-exporting the full PAK or rebuilding CUE4Parse.
