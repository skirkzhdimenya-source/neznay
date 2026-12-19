# Silver Palace map worklog — persistent working context

Purpose: this is the rolling continuity journal for the map/HUD workstream. Read it before every map-related task, update it after every substantive result, and use it to avoid repeating probes, asking for the same output again, or losing decisions. This is an internal project worklog, not a replacement for raw reports or source evidence.

## 1. Target and acceptance criteria

Build the Silver Palace HUD with:
- the correct map image/background in the lower-left corner;
- live player X/Y/Z coordinates;
- a player marker positioned at the correct map pixel and moving in sync with the character.

The critical order is:
1. reconstruct the complete correct map background/tiles;
2. establish the exact world-XY-to-map-pixel transform and the origin/axis conventions;
3. connect the live player position to the marker and validate it against the in-game map.

Do not drift into POI systems, region lookup, WorldSubRegion, unrelated map APIs, or other game systems unless direct evidence shows they are required for these acceptance criteria.

## 2. Existing working components and constraints

- The live position reader and Swift HUD already exist and return player X/Y/Z at approximately 200 ms refresh. Do not redesign or rewrite them unless a demonstrated defect requires it.
- Target is SilverPalaceClient, UE5 iOS ARM64, analyzed in IDA with image base `0x100000000`.
- IDA probes are read-only unless a specifically authorized IDB metadata operation is intended. Renaming functions and adding function comments are permitted IDA database metadata changes; do not patch executable instructions, attach to the game, read live process memory, or write game memory.
- Use the content version already established by the project; do not switch to the unused `.33` content set.
- IDA scripts and their output reports belong in `/tmp` on the Mac and in `archive/source/` in GitHub. The user launches scripts using IDA's File → Script file….
- Reuse the accumulated function rename manifest. A useful next probe should preferably both apply all accumulated names/comments and perform the new inspection in the same run.

## 3. Verified map-status layout and coordinate transforms

The native `USPMapStatus` reflected setters establish these offsets:

| Field | Offset | Meaning |
|---|---:|---|
| MapType | +0x28 | integer |
| ScaleMin | +0x30 | double |
| ScaleMax | +0x38 | double |
| Alpha | +0x40 | double |
| Offset | +0x48 | pair |
| MapImageOriginSize | +0x58 | image width/height |
| MapCenterPosInWorld | +0x68 | world center X/Y |
| PixelSizeRate | +0x78 | double |
| ScaleValue | +0x80 | double |
| MaxOffset | +0x88 | pair |
| MinOffset | +0x98 | pair |
| MapWidgetSize | +0xA8 | pair |
| MapSizeInWorld | +0xB8 | world width/height |

Confirmed native formula in `USPMapStatus_PosWorldToMap` at `0x1073FA770`:

```text
mapPixelX = ((worldX - centerX) / worldWidth  + 0.5 - offsetX) * scale * imageWidth
mapPixelY = ((worldY - centerY) / worldHeight + 0.5 - offsetY) * scale * imageHeight
```

Fields used:
- center = +0x68
- world size = +0xB8
- offset = +0x48
- scale = +0x80
- image size = +0x58

Other confirmed helpers:
- `USPMapStatus_WorldPosToMapLocation` @ `0x1073FA9E0`: same normalized world transform with offset/scale, before multiplying by image width/height.
- `USPMapStatus_WorldPosToMapOffset` @ `0x1073FA8F8`: normalized world position relative to center, with +0.5; no UI offset/scale.
- `USPMapStatus_WorldPosToMapOriginPos` @ `0x1073FAB20`: normalized world position multiplied by image W/H, without UI offset/scale.
- `USPMapStatus_PosMapToWorld` @ `0x1073FA7CC`: inverse.
- `USPMapStatus_SizeWorldToMap` @ `0x1073FA868` and `USPMapStatus_SizeMapToWorld` @ `0x1073FA830`.
- `USPMapStatus_WidgetPosToMapLocation` @ `0x1073FAA5C`: widget coordinates divided by image size.
- `USPMapStatus_GetCurMapFrameSize` @ `0x1073FAA78`: `ScaleValue * MapImageOriginSize`.

Global bias:
- `0x10D45AEF0` is in `__bss`; its initial raw storage bytes are not the runtime value.
- `InitFunc_73225` at `0x10742D7A0` loads two doubles equal to 0.5 and stores them into the 16-byte global at `0x10D45AEF0`.
- Treat the runtime initialized bias as `(0.5, 0.5)`, not NaN inferred from the uninitialized raw BSS bytes.

Important boundary:
- `USPMapStatus_Lua_*` entries such as `0x106158FE4`, `0x106159940`, `0x106159B10`, and `0x106159770` are Lua argument adapters. They parse arguments and call the native methods. Their existence does not identify which Lua widget updates the player marker.
- `CalcDuctMapPoints` is duct-map geometry, not proof of the current player-marker path.

## 4. Lua and UI evidence already in the repository

Previously saved probe findings:
- `archive/reports/probes/MapUiLua_Runtime_MapConfig_Trace_20261219.md`: `UMG_MapView_Bind.InitMap(MapID, MapType, MapConfig)` obtains MapSystem/Cpp status, reads `MapImageOriginSize`, `TileSize`, and `MapImagePath`, calls `SPMapView:SetTileSize` and `SetMapSize`, and sizes the map frame/canvas. The binder's `WorldPosToMapLocation` delegates to `CppMapStatus:WorldPosToMapLocation(WorldPos.X, WorldPos.Y)`. The exact runtime active MapID/MapCfgID is not fully established.
- `archive/reports/probes/MapUiLua_C_WorldData_Decode_20261219.md`: C_WorldData contains 12 rows. MapCfgID 1 is used by WorldIDs 100, 101, 103, 104, 105, 106, 211, and 213; MapCfgID 2 by 206, 230, and 232; WorldID 205 has no map config. Active ID is unknown.
- `archive/reports/probes/MapUiLua_MiniMap_WorldID_Trace_20261219.md`: MiniMap OnInitialize obtains `WorldRegion:GetCurrentWorldID()`, stores WorldID, and initializes MapViewMgr(WorldID, MapType.MiniMap, MapView).
- `archive/reports/inventory/MapUiResourceInventory.txt`: contains the resource inventory, mini-map widget/blueprint paths, and candidate icon assets. Candidate assets include `img_map_arrow` and circle icons. Asset presence alone does not establish which background or marker is active.
- `archive/evidence/SP_BigMap_UI_evidence.zip`, `archive/evidence/SP_MiniMap_UI_evidence.zip`, `archive/evidence/SP_MapWidget_Blueprints.zip`, and the other existing map evidence bundles are prior evidence; inspect them before re-extracting.

Previous image/tile work was incomplete: the PNG/tile collage shown earlier omitted areas that exist on the in-game map, and the in-game map extends beyond the assembled image. Do not treat that collage as a complete map and do not rebuild it blindly.

## 5. SPMapView tile-placement trace already run — do not repeat

The user explicitly reported that the same-named tile-placement script had already been run at **13:13 on 2026-12-19**. The resulting trace was pasted into chat. Do not ask the user to run that same script again or imply it is a new probe.

Existing script in GitHub:
- `archive/source/tools/map_asset_inventory/chest_probe/ida_spmapview_tile_placement_trace.py`
- Blob SHA at time of verification: `b33569c1a004ae894b0ae477c518e0082ebbc78d`
- Script output path: `/tmp/SilverPalace_SPMapView_Tile_Placement_Trace.txt`
- The script is a read-only trace; inspection confirmed it contains no `ida_name.set_name` or function-comment application. Therefore running this trace script alone does not rename functions in IDA.

Key results from the pasted trace:
- `0x106B82CB4`: SPMapView tile setup/configuration path. It initializes the SPMapView object, applies setup helpers, iterates configured tile entries and calls `0x106B8373C` (AddTile); it also uses tile refresh/placement paths. Its full lifecycle role remains a hypothesis.
- `0x10615BE24`: map-view iterator/caller. It obtains two integer coordinates from an iterator and calls `0x106B8373C`; likely a per-grid-coordinate AddTile path, but its exact broader responsibility is not fully established.
- `0x106B8373C`: native AddTile handler. It computes tile coordinate positions using configured tile-size components multiplied by the supplied integer row/column, obtains or constructs a tile widget through `0x104618848`, submits tile-coordinate data to `0x106BB96BC`, and calls `0x1041EDA14` to apply widget geometry.
- `0x104618848`: allocates and initializes a tile image/widget object (0xE0-byte object) and an associated wrapper. Exact class and semantic purpose should remain a hypothesis until type/registration evidence is inspected.
- `0x1041EDA14`: a thin wrapper that creates a small parameter structure and calls `0x1041E5EB8`. The real layout/placement behavior is not established by this wrapper alone. Do not call it a proven SetPosition/SetSize implementation.
- `0x106BB96BC`: hash-based lookup/insert helper used from tile handling paths. Its exact relationship to tile event/queue semantics needs further proof; do not assume its container role from the caller label alone.
- `0x1041E5EB8`: the actual helper called by the final placement wrapper, but it was not expanded in the pasted trace. This is a concrete next inspection target.
- AddTile call chain has at least two observed paths: configured initial tile setup through `0x106B82CB4`, and a separate iterator/map-view caller through `0x10615BE24`.

String/reference evidence:
- `AddTile`, `RemoveTile`, `SetTileSize`, `SetMapSize`, `MapTile`, `TileSizeX`, and `TileSizeY` have map-view-related registrations/data references.
- `USPMapView::AddTile MyMapWidget is not valid!`, `MaterialClass is null`, and `Material Instance create failed!` are logged from the AddTile implementation at/around `0x106B8373C`.
- The generic helper `0x1041EDA14` has many unrelated callers, so it must be treated as a generic engine/UI helper, not a map-only function.

## 6. Function-name manifest and IDA discipline

- The accumulated rename/apply script already exists at `archive/source/tools/map_asset_inventory/chest_probe/ida_spmap_consolidated_rename_and_source_trace.py`.
- It already contains:
  - `0x106B82CB4` → `HYP_SPMapView_ConfigureTileView` (hypothesis; full lifecycle not proved).
  - `0x106B8373C` → `USPImageTileView_AddTile` (confirmed by AddTile native handler body and error/source strings).
- It does not yet include all useful functions from the tile trace, including `0x10615BE24`, `0x104618848`, `0x1041EDA14`, `0x106BB96BC`, and `0x1041E5EB8`.
- Important: do not infer from the existence of the rename script alone that it has been run successfully in the user's current IDB. Confirm via a script report/API check before claiming a name is applied.
- Every next IDA probe must carry the full accumulated manifest and apply the names/comments itself, preferably in the same run as the new probe. It must preserve existing analyst names, report collisions/skips, and verify names/comments after application.
- Use normal names for proven roles; use the exact `HYP_` prefix for evidence-supported but unresolved roles; do not invent semantic names for unknown functions.
- Refer to functions by their assigned semantic names in subsequent scripts/reports once application is verified.

## 7. Known failure modes / do-not-repeat list

- Do not resend or rerun `ida_spmapview_tile_placement_trace.py`; it was already run at 13:13 on 2026-12-19.
- Do not send a new script with the same purpose and same targets without first explaining the specific missing evidence it adds.
- Do not confuse Lua adapters with the Lua widget/callback that moves the player marker.
- Do not infer the active map or texture from static resource candidates alone.
- Do not treat the incomplete assembled PNG/tile collage as the complete map.
- Do not spend the current milestone on WorldSubRegion, region lookups, POIs, or unrelated systems.
- Do not rewrite the working live XYZ reader or the 200 ms Swift HUD refresh.
- Do not claim IDA renames were applied unless the script's output verifies them.

## 8. Next concrete investigation step

Prepare a **new combined IDA script**, not a rerun of the prior tile-placement trace. It should:
1. Load and apply the complete accumulated rename manifest, including the two existing tile names above and all prior confirmed/HYP_ entries.
2. Add evidence-supported names/comments for newly understood functions from the pasted trace, while leaving genuinely unknown roles unnamed.
3. Inspect `0x1041E5EB8` in detail, including its type/signature, disassembly/decompiler body, callers, and any relevant property/layout dispatch evidence. The aim is to determine what the `0x1041EDA14` wrapper actually does to tile widgets.
4. Revisit `0x104618848` and `0x10615BE24` with class/type and registration evidence so their names can be confirmed or accurately marked `HYP_`.
5. Check whether `0x106BB96BC` is generic map cache/queue plumbing or a generic hash-table helper; avoid a map-specific name until evidence supports it.
6. Verify all names and comments were applied in the IDB and report collisions/skips. Write the new report to a unique `/tmp/` path and commit the script under `archive/source/tools/map_asset_inventory/chest_probe/`.

After that, resume the map-background reconstruction and exact world-XY-to-map-pixel validation. Do not change the existing live position reader unless a concrete problem appears.

## 9. Update protocol for this worklog

After each user-pasted result, new probe, discovered fact, correction, or meaningful mistake:
- preserve the raw user-supplied result as a separate source file under the correct `archive/` path;
- update this map worklog with what happened, evidence references, verified conclusions, unresolved questions, and the next step;
- record errors and false leads explicitly so they are not repeated;
- distinguish facts from hypotheses and mark whether IDA renames were merely scripted, actually applied, or independently verified;
- reread this worklog before the next map task.

Do not rewrite away history. Add dated entries or update the relevant status sections while preserving the previous decisions and lessons.
