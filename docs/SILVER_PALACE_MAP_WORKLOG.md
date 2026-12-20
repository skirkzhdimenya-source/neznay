# Silver Palace map worklog — persistent working context

Purpose: this is the rolling continuity journal for the map/HUD workstream. Read it before every map-related task, update it after every substantive result, and use it to avoid repeating probes, asking for the same output again, or losing decisions. This is an internal project worklog, not a replacement for raw reports or source evidence.

## Current status correction — 2026-12-19

- **User-confirmed: the complete map image has already been obtained.** This supersedes older historical statements below that said the exported image set was incomplete or that the map itself was still missing. Do not resume image extraction/stitching or ask the user to repeat the prior visual check.
- The current HUD task is to read the active map parameters from the already existing local core, then connect the working live XYZ reader to the marker on the obtained image.
- Existing core: `~/sp.multikey.core`, recorded size 11,733,532,672 bytes, captured 2026-12-18 while running Silver Palace 1.0.0.31. Do not delete, overwrite, replace, or recapture it.
- The earlier 1,475,665-candidate core scan was specifically an AES-key experiment. It is not a map scan and must not be repeated.
- The static IDA analysis identifies the SPMapStatus UClass global at IDA address `0x10D597848`; its runtime address must be adjusted by the captured image's ASLR slide.


## 1. Target and acceptance criteria

Build the Silver Palace HUD with:
- the correct map image/background in the lower-left corner;
- live player X/Y/Z coordinates;
- a player marker positioned at the correct map pixel and moving in sync with the character.

The critical order is now:
1. use the complete map image already obtained (completed; do not repeat extraction);
2. read the runtime USPMapStatus parameters from the existing core;
3. apply the confirmed world-XY-to-map-pixel transform, including the correct origin/axis conventions;
4. connect the existing live player position to the marker and validate alignment in-game.

Do not drift into POI systems, region lookup, WorldSubRegion, unrelated map APIs, or other game systems unless direct evidence shows they are required for these acceptance criteria.

## 2. Existing working components and constraints

- The live position reader and Swift HUD already exist and return player X/Y/Z at approximately 200 ms refresh. Do not redesign or rewrite them unless a demonstrated defect requires it.
- Target is SilverPalaceClient, UE5 iOS ARM64, analyzed in IDA with image base `0x100000000`.
- IDA probes are read-only unless a specifically authorized IDB metadata operation is intended. Renaming functions and adding function comments are permitted IDA database metadata changes; do not patch executable instructions, attach to the game, read live process memory, or write game memory.
- Use the content version already established by the project; do not switch to the unused `.33` content set.
- IDA scripts and their output reports belong in `/tmp` on the Mac and in `archive/source/` in GitHub. The user launches scripts using IDA's File → Script file….
- IDA probes are incremental: reuse existing names in the persistent IDB, and apply only new or explicitly corrected name/comment deltas. The full recovery manifest is not embedded or reapplied in ordinary probes.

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

## 5. One specific SPMapView tile-placement trace already run — do not repeat

The user explicitly reported that `ida_spmapview_tile_placement_trace.py` had already been run at **13:13 on 2026-12-19**. That is one entry in a much longer map investigation, not the complete history of map work. The resulting trace was pasted into chat. Do not ask the user to run that same script again or imply it is a new probe. The full audit of earlier asset, Lua, table, Blueprint, and IDA work is recorded in sections 10–13 below.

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

## 10. Full historical map-work audit — not just the 13:13 script

This section was reconstructed by auditing the current GitHub tree, all map-related source scripts and evidence/report files, and the 1,788-line `archive/docs/RESEARCH.md`. It records the broader workstream so that the 13:13 tile probe is never mistaken for the only work done.

### 10.1 Main World package and HLOD texture investigation

**Earlier successful package probe**
- `archive/reports/probes/SilverPalace_MainMapProbe.txt` is a saved report from the earlier Main World package probe. It shows a successful load of `SP_OW_Main.umap` and 54,797 exports.
- The package contains 99 HLOD `Texture2D` exports named like `SP_OW_Main_HLOD1_256m_599m_L0_X…_Y…_Mobile_Texture_BaseColor`, yielding 84 distinct X/Y pairs.
- These are HLOD BaseColor textures for the 3D world. They were never proven to be a top-down map atlas or directly stitchable geographic tiles.

**MainMapTextureExport.cs investigation**
- The helper was created to export the HLOD textures and went through multiple local build and package-resolution fixes. Important failures already encountered:
  - missing `IoPackage` namespaces (fixed by adding the CUE4Parse asset/IoStore namespaces);
  - relying on `provider.Files` / Directory Index paths did not find the persistent map package;
  - guessed package-name hashes did not match the real base ExportBundleData chunk IDs;
  - package loading failed while CUE4Parse parsed the Silver Palace `ContainerHeader` because its `SoftPackageReferences` boolean was read from the wrong offset;
  - a temporary local parser experiment moved the cursor to `Ar.Length - 4`, allowing the boolean read to pass but then failing with `IndexOutOfRangeException` during package loading.
- The temporary CUE4Parse edit was explicitly restored (`CUE4PARSE_SOURCE_RESTORED`). Do not reuse the temporary header patch as a validated fix and do not claim that it proved the full ContainerHeader layout.
- Later investigation found the map-split headers had a common extra tail after PackageRedirects: two int32 values, an array of uint64 values whose count matched the second int32, and a final int32 zero. The first int32 / array semantics remain unresolved. The earlier proposed boolean offset was explicitly rejected.
- The extraction investigation also identified a real mismatch between older .31-only helper assumptions and the installed map-split reader paths observed by the live filesystem audit. Do not blindly rerun an old .31-only MainMapTextureExport configuration as if it were the confirmed active source.

**Important conclusion**
- The HLOD export path is not a map-background solution. The exported PNG set was visually checked by the user; the live map contains areas absent from every exported PNG and extends beyond the apparent PNG coverage.
- Do not stitch the HLOD PNGs by their X/Y names and do not return to this route as though it were a complete map source.

Chronology and detailed parser experiments are retained in `archive/docs/RESEARCH.md`, especially sections 35 and the Main World ContainerHeader diagnostics through section 39.

### 10.2 Live container audit and installed-client asset discovery

**Live process/container audit**
- The project already performed a point-in-time `lsof` / `vmmap` / `fs_usage` audit of the running game on 2026-12-19. It observed active Main World split-container reads and identified the relevant `mapswpsp_ow_main` container family.
- Do not repeat the process audit merely to rediscover those files. It is not a complete historical record of every asset ever loaded, but it is adequate as the prior evidence for selecting the relevant container family.
- The earlier successful MainMapProbe and later UI asset probes used different provider/mount configurations. Do not assume mount counts or package-index counts are interchangeable between reports.

**MapUiResourceInventory.cs**
- The script is present at `archive/source/tools/map_asset_inventory/chest_probe/MapUiResourceInventory.cs`.
- Its report is preserved at `archive/reports/inventory/MapUiResourceInventory.txt`, generated 2026-12-19 09:24:28 +01:00.
- The first run exposed an important AES distinction: the 342 named GUID:key mappings do not match a zero-GUID IoStore reader. The embedded 32-byte Default key at Mach-O VA `0x10A8249F8` was separately validated with `IoStoreReader.TestAesKey` against the exact PlayCover Extern UTOC, then submitted using the zero GUID. Do not try to brute-force the named 342 mappings against zero-GUID archives or repeat this key-discovery work.
- The revised inventory reported successful zero-GUID mounting, 17 mounted VFS readers, 200,959 indexed files, and 320 packages loaded with zero package-load errors in its expanded pass. It discovered the MapUI / UIJSON / TableData asset families described below.

**MapWorldAssetsExport.cs**
- The script is present at `archive/source/tools/map_asset_inventory/chest_probe/MapWorldAssetsExport.cs`.
- The successful expanded installed-client export is recorded in `archive/docs/RESEARCH.md` section 39 (generated 2026-12-19 09:56:22 +01:00).
- Verified output: 18 source containers registered, 17 mounted, 200,959 indexed files; 237 Texture2D objects found and all 237 PNG exports succeeded; two DataTables and one other object serialized; no package-load errors.
- The report discovered 24 non-mask `SP_WP_*` textures, 29 `SP_WP_Mask_*` textures, two 3840×1920 boundary-line textures, and other UI/landscape/horse-map candidates.
- This successful export proves the assets exist and can be decoded. It does not prove which are referenced by the active BigMap widget or whether the tile family covers the entire current world map.

**MapUiConfigExport.cs**
- The source is present at `archive/source/tools/map_asset_inventory/chest_probe/MapUiConfigExport.cs`.
- A user-run report recorded 74 selected UI JSON records exported with no errors. The first asset-name scan found zero literal matches, but the scan was incomplete because it omitted the separate `UI/Common/Atlas/Icon/BigMap/` family.
- Another issue: `UMG_BigMap_Panel_New.json` exists in three source containers (PlayCover UIJSON and BaseSpecial 1.0.0.10 / 1.0.0.20). The earlier exporter could overwrite the same output path with different source variants. The helper was corrected to keep source-container-specific directories and hashes. Do not treat the earlier ambiguous single output copy as proof of the active widget configuration.
- A zero literal-name search in the old scan does not prove that the widget has no image references. Resource IDs, atlas metadata, data tables, and runtime selection may be indirect.

**MapUiScriptContainerProbe.cs**
- The source is present at `archive/source/tools/map_asset_inventory/chest_probe/MapUiScriptContainerProbe.cs`.
- Its user-run report is preserved as `archive/reports/probes/MapUiScriptContainerProbe_Report.txt`, generated 2026-12-19 14:23:22 +01:00.
- The run inspected Project PAK, LogicRes UTOC, Extern UTOC, ScriptRelease PAK, UIJSON PAK, and TableData PAK. It reported zero-GUID Default-key validation PASS; 7,550 script-like files and 20,101 text/config files scanned; 71 files with target content; 7,340 files saved; no read errors.
- The report found the `SPMinimapExtensions.uplugin`, relevant MiniMap icon/sprite assets, `SP_WP_1002`, `SP_WP_1023`, `T_BaseMap_Transparent`, and map-related TableData including `c_maptable.data`, `c_maptile_sp.data`, and `c_minimapconfigtable.data`.
- The supporting archive `archive/evidence/ui_map_script_container_probe_upstream_7d38ec3.zip` contains 7,341 entries, including the WorldRegion and map UI Lua module family.

### 10.3 Current large-map UI and image candidate families

Installed-client UIJSON index findings:
- Large-map widget family: `SilverPalace/Content/UI/JSONContent/Common/UIBP_P/CommonSubModule/SubModule_BigMap_2K/`.
- Important candidates include `UMG_BigMap.json`, `UMG_BigMap_Panel.json`, `UMG_BigMap_Panel_New.json`, and `UMG_BigMap_Mask.json`.
- The distinct `SubModule_MapUI` family includes `UMG_MapView.json` and `UMG_MapSpline.json`.
- Mini-map families also exist under `SM_BW_SmallMap` and `SM_BW_SmallMap_2K`.
- Exact widget/texture references for the active open-world BigMap are not yet proven.

Candidate image families and their current status:
- `MapUI/CBT2_Map/SP_WP_1000`–`1005`, `1020`–`1025`, `1040`–`1045`, `1060`–`1065`: 24 base texture candidates, each 768×768. Their suffix pattern looks like a grid but does not prove row/column order or full coverage.
- `MapUI/CBT2_Map/Mask/SP_WP_Mask_*`: 29 mask candidates, also 768×768. Keep masks separate from base textures.
- `SP_WP_Block_Boundary_Line` and `SP_WP_Sub_Regions_Boundary_Line`: 3840×1920; strongest full-footprint overlay candidates, not proven terrain/base map images.
- `Img_BigMap_Bg_*`: UI image family with varying dimensions. `Img_BigMap_Bg_32` is 700×972; this alone does not establish a world map.
- `T_HorseMap_06/07/08/10`: 1536×820 region/horse-racing UI candidates; keep separate from the open-world map unless the active BigMap widget references them.
- `T_SatMap_D` (128×128), `T_BaseMap_Transparent` (96×96), and `T_NewLandscapeWeight_Mask` (1024×1024) are not established as the complete map background.
- Third-party CBT2 map sites are not evidence of which image the currently installed live client renders. The folder name `CBT2_Map` alone does not prove these assets are unused or current.

**Non-negotiable image status:** no complete current V1.0 open-world map background has been identified. No active BigMap widget-to-base-texture reference has yet been confirmed. The user already visually checked the previously exported PNG set and confirmed that the in-game map extends beyond it; do not ask for that visual check again.

### 10.4 TableData, Lua, and region/config investigations already completed

Existing probe artifacts:
- `archive/reports/probes/SilverPalace_Map_UI_TableData_Blueprint_Trace.txt` — generated 2026-12-19 12:26:03 +01:00. It covered the 18 selected sources, 87,401 TableData files and 35,808 Extern files; reported 60 focused widget packages found/loaded and 4,617 widget exports enumerated. Widget DataTables serialized by that particular probe: zero. It saved 15,845 candidate files. Do not confuse those zero DataTable serializations with the later dedicated MapWorldAssetsExport DataTable serialization.
- `archive/reports/probes/MapUiLua_Runtime_MapConfig_Trace_20261219.md` — `UMG_MapView_Bind.InitMap(MapID, MapType, MapConfig)` obtains MapSystem/Cpp status, reads `MapImageOriginSize`, `TileSize`, and `MapImagePath`, calls `SPMapView:SetTileSize` and `SetMapSize`, and sizes the map frame/canvas. The binder's `WorldPosToMapLocation` calls `CppMapStatus:WorldPosToMapLocation(WorldPos.X, WorldPos.Y)`.
- `archive/reports/probes/MapUiLua_MiniMap_WorldID_Trace_20261219.md` — MiniMap OnInitialize calls `WorldRegion:GetCurrentWorldID()`, stores it, and creates `MapViewMgr(WorldID, MapType.MiniMap, MapView)`.
- `archive/reports/probes/MapUiLua_WorldRegion_CurrentWorldID_Trace_20261219.md` — WorldID is derived from EnterMapCore's current MapID; in a Sewer it uses SewerMapID, otherwise LogicMapID; WorldID is `floor(MapID / 1,000,000,000)`.
- `archive/reports/probes/MapUiLua_C_WorldData_Decode_20261219.md` — decoded C_WorldData rows map groups of WorldIDs to MapCfgID 1 or 2; active live MapID/MapCfgID remains unknown.
- The Lua source archive and these reports establish the broad config flow, not the exact active BigMap caller argument chain and not the player-marker update callback.

Structured tables/data found but parked outside the current acceptance criteria:
- `DT_POITaskRegion`: 324 task/activity-region geometry rows with explicit MapID and XYZ vertices. Useful later for overlays; not the map background.
- `DT_WorldSubRegionDataTable`: 21 rows, 610 XY rectangles, all rectangle endpoint Z values zero, plus per-row origin and metadata. The system Data Asset references this table. It is coarse region/brush geometry, not an image.
- `DT_TaskGuideLine`: eight spline records linked from `DA_TaskGuideLineConfig`; route geometry, not map art.
- `DT_ResetPoint`: 185 reset/death-volume/point records; not a player-facing marker catalogue.
- WorldRegion / WorldSubRegion native traces establish various region/query paths, but the current live MapID and its pixel/background relationship remain unresolved. This direction was over-explored relative to the actual acceptance goal; do not resume it unless a concrete map-background or coordinate-transform dependency appears.

### 10.5 Native SPMapView / USPMapStatus IDA work already done

Raw/analysed native reports currently in the repository:
- `archive/reports/ida/SilverPalace_SPMapView_Native_Trace.txt` — raw native registration/string/xref trace.
- `archive/reports/ida/SilverPalace_SPMapView_Config_Application_Trace.txt` — raw, very large scan of USPMapStatus field-offset references and candidate config application paths (1,040,837 functions / 40,178,172 instructions scanned; 79 functions dumped). It ranks candidates but did not prove the complete parameter-application path.
- `archive/reports/ida/SilverPalace_SPMapView_Parameters_Trace_Analysis.md` — analysed findings from the user's parameter/caller report. The raw original parameter trace is not currently present in `archive/reports/ida/`; do not pretend the analysis file is the raw report.
- `archive/reports/ida/SilverPalace_WorldRegion_QueryMapIDByWorldPosition_Trace.txt` and `..._Impl_Trace.txt` — raw region-query reports, now parked unless required.
- WorldSubRegion asset-load and query analyses exist as `_Analysis.md` files, but their raw user-pasted traces are not present in the current report tree.

Confirmed `USPMapStatus` work:
- Native reflected layout and setters establish the field offsets recorded in section 3 of this worklog.
- Native coordinate methods establish the World XY → normalized map position and map pixel formula recorded in section 3.
- Global bias `0x10D45AEF0` is initialized to doubles (0.5, 0.5) by `InitFunc_73225`; raw BSS bytes are not runtime NaNs.
- Lua `USPMapStatus_Lua_*` wrappers only parse Lua arguments and call native methods. They do not prove which UI marker callback updates the player marker.

Confirmed `SPMapView` tile path from the user's tile-placement trace:
- Initial setup path at `0x106B82CB4` calls SetTileSize, SetTotalSize, iterates configured MapTile entries and calls AddTile.
- `0x10615BE24` is another observed AddTile caller taking two integer iterator coordinates.
- `0x106B8373C` is the native AddTile handler; it multiplies the supplied tile coordinates by configured tile-size components, creates/obtains a tile widget, and applies its geometry.
- `0x104618848` constructs/initializes the tile image/widget object and wrapper; exact class/semantic details are not fully established.
- `0x1041EDA14` is only a thin wrapper to `0x1041E5EB8`. It is not yet proven to be the final SetPosition/SetSize implementation.
- `0x1041E5EB8` is the next concrete function to inspect.
- `0x106BB96BC` is a hash-based lookup/insert helper from the observed use; its precise cache/queue meaning is not proven.
- The tile-placement trace has been pasted in chat and analysed, but its full raw text is not currently present as a standalone report in the repository. This is an archive gap; the script itself is present at `archive/source/tools/map_asset_inventory/chest_probe/ida_spmapview_tile_placement_trace.py`.

### 10.6 Player-position source investigation is adjacent and already working

- Raw reports `archive/reports/ida/SilverPalace_IDA_PlayerController1.txt` and `SilverPalace_IDA_RootComponent6.txt` contain earlier player-controller/root-component investigations.
- The live position reader `archive/source/hud/sp_live_position_reader.c` and Swift HUD `archive/source/hud/SilverPalaceHUD.swift` already provide X/Y/Z at roughly 200 ms refresh and were reported working.
- Treat that as a solved/working adjacent component. Do not restart PlayerController/RootComponent exploration or rewrite the reader unless a concrete position-data defect blocks the map marker.

## 11. Map-related script and report inventory — execution status must be evidence-based

Important distinction: a source script existing in GitHub does not prove that it was run; a matching saved report is stronger execution evidence. Where no output report exists in the repository, mark the run status **unverified from the current archive** rather than claiming either that it ran or that it did not run.

### 11.1 Asset / extraction / Lua scripts

| Script | Existing output/evidence | Status from current archive |
|---|---|---|
| `MainMapTextureExport.cs` | `SilverPalace_MainMapProbe.txt` plus detailed chronology in `RESEARCH.md` §§35–39 | Several user-run builds/diagnostics confirmed; HLOD route established as incomplete/not the final map |
| `MapUiResourceInventory.cs` | `reports/inventory/MapUiResourceInventory.txt` | User-run report saved; first and corrected Default-key passes documented |
| `MapWorldAssetsExport.cs` | `RESEARCH.md` §39 and map image/table results | Successful user-run expanded export documented: 237/237 PNGs |
| `MapUiConfigExport.cs` | `RESEARCH.md` §§37–38 | User-run 74-JSON export documented; first scan incomplete; source-aware duplicate-container correction made |
| `MapUiScriptContainerProbe.cs` | `reports/probes/MapUiScriptContainerProbe_Report.txt`, `evidence/ui_map_script_container_probe_upstream_7d38ec3.zip` | User-run report and supporting ZIP saved |
| `MapWidgetBlueprintExport.cs` | `evidence/SP_MapWidget_Blueprints.zip` | Evidence bundle exists; individual local command/run transcript is not indexed as a separate report here |
| `MapLuaModuleExport.cs` | `evidence/map_lua_priority.zip` and Lua probe reports | Extracted Lua bundle/evidence exists; do not re-extract blindly |
| `MapUIDataSearch.cs` | Source exists | No matching output report found in the current archive; run status unverified |
| `MapUIParameterAssetTrace.cs` | Source exists | No matching output report found in the current archive; run status unverified |
| `MapUiResourceInventory.csproj`, `MapUiConfigExport.csproj`, `MapWorldAssetsExport.csproj`, and other project files | Source projects exist | Build/run status depends on the corresponding report above; project-file presence alone is not run evidence |

### 11.2 IDA scripts

| Script | Expected report path | Matching archived report? | Current status |
|---|---|---:|---|
| `ida_spmap_consolidated_rename_and_source_trace.py` | `/tmp/SilverPalace_Map_Rename_and_Source_Trace.txt` | No | Rename manifest exists in source; actual application in the current IDB is not verified from an archived result |
| `ida_spmap_property_descriptor_trace.py` | `/tmp/SilverPalace_SPMap_Property_Descriptor_Trace.txt` | No | Script exists; execution/result not verifiable from archive |
| `ida_spmapstatus_lua_registration_trace.py` | `/tmp/SilverPalace_SPMapStatus_Lua_Registration_Trace.txt` | No | Script exists; execution/result not verifiable from archive |
| `ida_spmapstatus_parameter_source_trace.py` | `/tmp/SilverPalace_SPMapStatus_Parameter_Source_Trace.txt` | No | Script exists; execution/result not verifiable from archive |
| `ida_spmapstatus_reflection_dataflow_trace.py` | `/tmp/SilverPalace_SPMapStatus_Reflection_Dataflow_Trace.txt` | No | Script exists; execution/result not verifiable from archive |
| `ida_spmapstatus_reflection_maptile_trace.py` | `/tmp/SilverPalace_SPMapStatus_Reflection_MapTile_Trace.txt` | No | Script exists; execution/result not verifiable from archive |
| `ida_spmapsystem_lifecycle_trace.py` | `/tmp/SilverPalace_SPMapSystem_Lifecycle_Trace.txt` | No | Script exists; execution/result not verifiable from archive |
| `ida_spmapsystem_lua_factory_trace.py` | `/tmp/SilverPalace_SPMapSystem_Lua_Factory_Trace.txt` | No | Script exists; execution/result not verifiable from archive |
| `ida_spmapview_coordinate_methods.py` | `/tmp/SilverPalace_SPMapView_Coordinate_Methods.txt` | No | Script exists; execution/result not verifiable from archive |
| `ida_spmapview_native_trace.py` | `/tmp/SilverPalace_SPMapView_Native_Trace.txt` | Yes | User-run raw report saved |
| `ida_spmapview_parameter_trace.py` | `/tmp/SilverPalace_SPMapView_Parameters_Trace.txt` | Analysis only | User report analysed; raw trace not archived verbatim |
| `ida_spmapview_config_application_trace.py` | `/tmp/SilverPalace_SPMapView_Config_Application_Trace.txt` | Yes | User-run raw report saved |
| `ida_spmapview_size_binding_trace.py` | `/tmp/SilverPalace_SPMapView_Size_Binding_Trace.txt` | No | Script exists; execution/result not verifiable from archive |
| `ida_spmapview_tile_placement_trace.py` | `/tmp/SilverPalace_SPMapView_Tile_Placement_Trace.txt` | No | User explicitly confirmed the script ran at 13:13; trace pasted in chat; raw report not archived verbatim |
| `ida_spmapview_layout_operation_trace.py` | `/tmp/SilverPalace_SPMapView_Layout_Operation_Trace.txt` | Report pasted in chat and transcript committed; byte-exact match not mechanically verified | User-run report confirms application of 3 new names and verification of all 100 names/comments (100/100, zero mismatches). Transcript is at archive/reports/ida/SilverPalace_SPMapView_Layout_Operation_Trace.txt; see preservation caveat in section 15. |
| ida_spmapview_layout_record_dispatch_trace.py | /tmp/SilverPalace_SPMapView_Layout_Record_Dispatch_Trace.txt | No | New combined probe committed at 804bcfaf; extends the complete 100-entry manifest to 101 with HYP_LayoutUpdate_UpsertFloatRecord; inspects 0x1041E5AA0, array-growth helper 0x1041F69E8, and all alternate callers of 0x1041E5EB8. Not yet run in IDA. |
| `ida_worldregion_asset_load_trace.py` | `/tmp/SilverPalace_WorldSubRegion_Asset_Load_Trace.txt` | Analysis only | Analysed result exists; raw trace not archived verbatim |
| `ida_worldregion_query_mapid_trace.py` | `/tmp/SilverPalace_WorldRegion_QueryMapIDByWorldPosition_Trace.txt` | Yes | User-run raw report saved |
| `ida_worldregion_query_mapid_impl_trace.py` | `/tmp/SilverPalace_WorldRegion_QueryMapIDByWorldPosition_Impl_Trace.txt` | Yes | User-run raw report saved |
| `ida_worldregion_query_record_layout_trace.py` | `/tmp/SilverPalace_WorldRegion_QueryRecord_Layout_Trace.txt` | No | Script exists; execution/result not verifiable from archive |
| `ida_worldregion_region_api_trace.py` | Output path to be checked in script | No matching report found | Script exists; execution/result not verifiable from archive |

Do not interpret the rows marked “not verifiable” as a request to rerun them. They are archive/index gaps. First use the existing worklog, scripts, manifest, and later reports; only request a genuinely new probe when a specific unresolved fact requires it.

## 12. Errors, false leads, and decisions to carry forward

1. **The 13:13 tile-placement trace is not the whole map investigation.** It is one recent native tile-path probe among the extraction, UIJSON, Lua, TableData, USPMapStatus, and SPMapView work listed above.
2. **HLOD BaseColor PNGs are not the current complete map.** User visually verified missing in-game areas and map coverage beyond the exports. Do not repeat that visual check or stitch the HLOD set.
3. **Do not infer map tiles from numeric suffixes alone.** The 24 `SP_WP_*` IDs and 29 masks need visual and reference-based spatial proof.
4. **Do not assume CBT2 means stale or active.** The folder name is provenance evidence only; current widget references determine actual usage.
5. **Do not use third-party map websites to decide the installed client's active background.** Use current-client widget/config/resource references and the user's actual in-game map comparison.
6. **Do not lose source-container identity for BigMap JSON.** `UMG_BigMap_Panel_New.json` existed in three containers; source-aware export was added to avoid silent overwrites.
7. **Do not treat zero literal sprite-name matches as proof of no reference.** The first search omitted `UI/Common/Atlas/Icon/BigMap/` and did not cover indirect resource IDs/atlas metadata.
8. **Do not repeat the 342 named AES key submission against zero-GUID readers.** The separately validated embedded Default key path has already been established.
9. **Do not revive the temporary CUE4Parse ContainerHeader cursor patch.** It was a diagnostic experiment, later failed at package load, and was restored.
10. **Do not conflate DataTable serialization counts across tools.** MapUI widget probe serialized zero DataTables in its widget-focused scope; the later MapWorldAssetsExport successfully serialized `DT_POITaskRegion` and `DT_WorldSubRegionDataTable`.
11. **Do not equate WorldSubRegion geometry, POI/task geometries, ResetPoints, or TaskGuideLine splines with the map background.** They are possible later overlay/config evidence, not the raster base.
12. **Do not equate Lua argument adapters with player-marker updates.** The marker's actual runtime update callback is still unresolved.
13. **Do not claim a rename script changed the IDB just because the script is in GitHub.** The consolidated rename/apply output must verify actual names/comments in IDA.
14. **Do not call `0x1041EDA14` the final geometry setter without inspecting `0x1041E5EB8`.** The former is a wrapper, and the latter is the concrete next native function.
15. **Do not assume `0x106BB96BC` is a map queue from its former descriptive label.** It shows hash-based lookup/insert behavior; semantic role remains open.
16. **Do not revisit PlayerController/RootComponent source discovery unless live XYZ reading breaks.** The existing Swift HUD and reader work.

## 13. Current state after the full history audit

The actual target still has two major unresolved outputs:

**A. Complete correct background**
- Strong candidate resources exist: `SP_WP_*` base textures, masks, boundary-line overlays, and BigMap UI asset families.
- The exact active `UMG_BigMap` source variant and its background/texture/resource composition are not proven.
- The earlier exported PNG set is incomplete; no complete live map image is confirmed.

**B. Exact runtime map transform and marker path**
- The native world-XY-to-map-pixel formula and USPMapStatus field layout are confirmed.
- The map configuration values that populate the fields for the active BigMap are not fully traced.
- The AddTile construction/placement chain is partly understood, but widget geometry helper `0x1041E5EB8` remains to inspect.
- The player marker's actual Lua/Blueprint/native update chain is not proven. The existing live XYZ source is working, so only the marker mapping/update path needs new work.

### Next work sequence

1. **Next IDA run should be a combined, new script.** It must import/apply the full existing rename manifest and comments, verify names/comments, and then inspect `0x1041E5EB8` plus the type/registration evidence needed for `0x104618848`, `0x10615BE24`, and `0x106BB96BC`. Do not rerun `ida_spmapview_tile_placement_trace.py`.
2. In parallel after that native helper is understood, follow the source-aware active BigMap JSON/widget references to determine the exact active background texture/material/layer set. Reuse the already exported source-specific JSON and textures; do not re-export the same broad containers.
3. Use the existing tile/config geometry and USPMapStatus formulas to derive the tile coordinate layout and complete background composition.
4. Only then validate the live player's X/Y against the map pixels and connect the existing X/Y/Z reader to a marker. Do not rewrite the reader or HUD.

## 9. Update protocol for this worklog

After each user-pasted result, new probe, discovered fact, correction, or meaningful mistake:
- preserve the raw user-supplied result as a separate source file under the correct `archive/` path;
- update this map worklog with what happened, evidence references, verified conclusions, unresolved questions, and the next step;
- record errors and false leads explicitly so they are not repeated;
- distinguish facts from hypotheses and mark whether IDA renames were merely scripted, actually applied, or independently verified;
- reread this worklog before the next map task.

Do not rewrite away history. Add dated entries or update the relevant status sections while preserving the previous decisions and lessons.


## 14. New combined IDA layout-operation probe prepared — 2026-12-19

A new combined IDAPython script was committed after rereading the repository rules, this worklog, the IDA naming rules, and the current consolidated rename manifest.

**Script**
- Path: `archive/source/tools/map_asset_inventory/chest_probe/ida_spmapview_layout_operation_trace.py`
- Commit: `f68cfa48c2708e5058075e0f12a92fe860bace62`
- Blob: `fcc1b612211319fbc02d790d286612f2ae3465ba`
- Local download destination: `/tmp/ida_spmapview_layout_operation_trace.py`
- Report written by the script: `/tmp/SilverPalace_SPMapView_Layout_Operation_Trace.txt`

**Rename manifest carried forward**
- Original consolidated manifest contained 97 function entries.
- New combined script includes every one of those 97 entries unchanged, plus three evidence-supported HYP_ entries, for 100 total:
  - `0x10615BE24` → `HYP_SPMapView_AddTileFromGridIterator`: the body advances a view iterator, obtains two integer grid coordinates, and calls AddTile; full owning UI component is not proven.
  - `0x104618848` → `HYP_SPMapTile_CreateImageWidget`: AddTile calls it and it allocates/initializes a vtable-backed image/widget object and wrapper; exact reflected class is not yet proven.
  - `0x106BB96BC` → `HYP_GenericHashTable_FindOrInsertEntry`: the body hashes a 64-bit key and searches/inserts a bucket entry; exact specialization/use remains unresolved.
- `0x1041E5EB8` was deliberately not assigned a name yet. Its purpose must come from the new body, callsites, decompiler output, and type/layout evidence.

**What the script does**
1. Checks the expected IDA image base `0x100000000`; aborts before renaming if it differs.
2. Applies the complete 100-entry manifest using IDA's name API and adds/updates marked function comments with confidence/evidence.
3. Preserves existing non-generic analyst-owned names; name collisions and skipped functions are reported rather than silently overwritten.
4. Re-reads the names and comments through IDA APIs and reports per-entry and aggregate verification results.
5. Dumps `0x1041E5EB8`, its direct callers, disassembly, type information, and Hex-Rays pseudocode; also inspects the wrapper `0x1041EDA14`, tile constructor `0x104618848`, the AddTile caller/handler, SetTileSize/SetTotalSize, the hash helper, and MapTile reflection registration.
6. Inspects the relevant widget/layout/image strings and the vtable/interface references seen in the prior tile-construction trace.
7. Writes the report to the unique /tmp path above and attempts to copy it to the clipboard.

The script is static IDA database analysis plus the explicitly required IDB metadata operations (function names/comments). It contains no executable patching, process attachment, live-memory read, or game-memory write operations.

**Verification status**
- GitHub read-back confirmed the new script blob and full contents.
- Static content checks confirmed all 97 prior manifest entries are carried forward, 100 total entries are present, all 11 intended target addresses occur, the apply and verification routines are present, and no known patch/attach/live-memory API calls appear.
- A local Python compile check could not be completed in the assistant container because DNS resolution for `raw.githubusercontent.com` was unavailable. Therefore the script is **not yet claimed to have been compiled or run**.
- The script has not yet been executed in the user's active IDA database. No IDA rename is claimed applied until its report shows the actual API verification counts.

**Next action**
- The user should download this new script and run it once in the existing SilverPalaceClient IDA database via File → Script file….
- Review the rename apply/verify counts first. Then inspect the decompilation of `0x1041E5EB8` and the class evidence for the tile widget. Use that result to decide the correct next semantic names and the geometry path.
- Do not rerun `ida_spmapview_tile_placement_trace.py` or `ida_spmapview_size_binding_trace.py` just to recover the same data; the new script performs a distinct, combined operation and targets the unresolved underlying helper.


## 15. User-run SPMapView layout-operation trace completed — 2026-12-19

### Report and IDA rename verification

The user ran ida_spmapview_layout_operation_trace.py in the active SilverPalaceClient IDA database and pasted its output.

The output proves:
- ImageBase was 0x100000000.
- Complete accumulated rename manifest contained 100 entries.
- 3 new names were applied: 0x10615BE24, 0x104618848, and 0x106BB96BC.
- 97 previous names were already correct.
- Rename application errors/collisions/skips were all zero.
- Actual IDA names and function comments were re-read and verified for all 100 entries: NAME_MATCH=100, COMMENT_MATCH=100, no mismatches, no missing functions.
- This is direct proof that the 100 function names/comments are now applied in the user's working IDB. Do not describe this as merely a proposed rename list.

The report transcript was committed at:
- archive/reports/ida/SilverPalace_SPMapView_Layout_Operation_Trace.txt
- Commit: 6ddddefa1f412b27418638c450b07bb63a993d7b
- Blob: a2618a8d206b8cebc7dfaa7ba90f49af71ed5906
- GitHub read-back: 114,475 characters, 2,613 lines; header and END OF TRACE footer present.

Preservation caveat: the repository file was transcribed from the report pasted in chat; it was not mechanically compared byte-for-byte with the user's original message or the Mac /tmp output file. Do not claim that this archive file is a byte-identical raw capture. The user's pasted report in the conversation remains the authoritative source for exact wording. Preserve this caveat in any future description of the archived file.

### New evidence from the trace

0x1041E5EB8 is not yet demonstrated to be the final widget geometry setter. Its body has this structure:

- Object state fields:
  - record-array pointer at result + 0x278 (decimal 632);
  - record count at result + 0x280 (decimal 640);
  - record capacity at result + 0x284 (decimal 644).
- Each record is 48 bytes (0x30).
- Record key fields:
  - QWORD at entry +0x00;
  - byte discriminator at entry +0x08;
  - DWORD discriminator at entry +0x0C.
- Four stored float values at entry +0x10, +0x14, +0x18, and +0x1C.
- The function searches for a matching key; if absent, it grows the array via 0x1041F69E8 when required and appends/initializes a new 48-byte entry.
- If an existing record already has the same four float values, it returns without dispatch.
- Otherwise it stores the four updated values and tail-branches to 0x1041E5AA0.
- Therefore the strongest present description is a hypothesis: a keyed four-float record upsert/update operation followed by a dispatcher. The actual property meaning and the dispatch's relationship to Slate/UMG geometry remain unproven.

0x1041EDA14 is a wrapper that constructs a 16-byte key-like structure:
- QWORD = its second argument;
- byte discriminator = 2;
- DWORD discriminator = -1;
then calls 0x1041E5EB8. It has many callers (80) and is used by AddTile, SetTileSize, SetTotalSize, and other unrelated systems. Do not assume its use is map-specific.

The tile-side facts remain:
- USPImageTileView_AddTile calculates two-dimensional tile placement from configured tile-size components and the supplied integer coordinates.
- HYP_SPMapTile_CreateImageWidget remains a hypothesis; its exact reflected class is unresolved.
- HYP_GenericHashTable_FindOrInsertEntry remains a hypothesis about a generic hash-table helper; exact container specialization/role unresolved.
- 0x1041E5AA0 was not inspected by this report. No name is assigned to it yet.

### Next combined IDA probe

New source script:
- archive/source/tools/map_asset_inventory/chest_probe/ida_spmapview_layout_record_dispatch_trace.py
- Commit: 804bcfaf51d792d6549de43af68ef3fb74c71e30
- Blob: f72b9acd2030c282a95b01f73b1f38d827a2eee8
- Local destination: /tmp/ida_spmapview_layout_record_dispatch_trace.py
- Report output: /tmp/SilverPalace_SPMapView_Layout_Record_Dispatch_Trace.txt
- The source read-back has 101 rename entries: the full prior manifest plus 0x1041E5EB8 -> HYP_LayoutUpdate_UpsertFloatRecord.
- It inspects:
  - 0x1041E5AA0 — dispatcher called when the four-float tuple changes;
  - 0x1041F69E8 — record-array growth helper;
  - alternate callers 0x1041EAE2C, 0x1041EC188, 0x1041ED934, 0x1041EDA8C, and 0x1041EDB7C;
  - prior tile functions to preserve continuity.
- It applies and verifies the entire 101-entry manifest before analysis.
- Script source is committed and statically checked for 101 manifest entries, all 100 prior manifest entries preserved, 18 target functions, the expected report path, the image-base guard, and absence of known patch/attach/live-memory APIs. An attempt to retrieve the committed script into the assistant container for py_compile failed because raw.githubusercontent.com DNS lookup failed (curl exit 6); Python compilation therefore remains unverified. The script has not yet been run in IDA.

### Current next action and constraints

Run the new ida_spmapview_layout_record_dispatch_trace.py once in the existing IDA database, then paste its report. Do not rerun the previous layout-operation trace, tile-placement trace, or size-binding trace.

Do not rename 0x1041E5AA0 until the new function body/callers show its role. Do not claim 0x1041E5EB8 is a direct SetPosition/SetSize function: current evidence only supports keyed record-upsert/update semantics and a tail dispatch.


## 16. Corrected IDA rename workflow — 2026-12-19

A workflow mistake was identified and corrected: earlier instructions required embedding and reapplying the entire accumulated rename manifest in every new probe. That is unnecessary because the user's active IDB is persistent. Repeating all entries wastes time and can overwrite analyst edits.

**New rule**
- Routine IDA probes are incremental and contain only the rename/comment delta for newly established functions or explicit corrections/promotions.
- Apply and API-verify only the entries changed by that probe. Previously applied names/comments remain in the active IDB and are referenced by their semantic names.
- The complete recovery registry is kept once, separately, in `archive/source/tools/map_asset_inventory/chest_probe/ida_function_rename_manifest.json`; it is not embedded in normal scripts.
- Use the full registry only to rebuild/restore a fresh or lost IDB, in a dedicated one-time recovery action.
- Do not repeat, reapply, or verify historical entries in ordinary probes.

**Canonical recovery registry**
- `archive/source/tools/map_asset_inventory/chest_probe/ida_function_rename_manifest.json` contains 101 entries reconstructed from the last committed probe script and verified output.
- The last IDA report explicitly records 101/101 name matches and 101/101 comment matches in the active database.
- The registry stores EA, name, confidence, and evidence, separately from all analysis scripts.

**Latest uploaded report and repository layout**
- The user uploaded `SilverPalace_SPMapView_Layout_Record_Dispatch_Trace.txt` to the repository root.
- The uploaded blob is moved unchanged to `archive/reports/ida/SilverPalace_SPMapView_Layout_Record_Dispatch_Trace.txt` (same Git blob SHA); root must return to exactly `j.txt` and `archive/`.
- Upload commit before correction: `4c4c0a717dc8e8a3bd68e5827ef4b0c71843c352`.
- Report confirms a 101-entry manifest run: 1 newly applied name, 100 already correct; 101/101 names and comments verified; zero collisions/errors/skips.

**Interpretation correction from the new dispatcher evidence**
- `0x1041E5EB8` was provisionally named `HYP_LayoutUpdate_UpsertFloatRecord`. This name is under review and likely misleading: it tail-calls `0x1041E5AA0`, whose body contains the explicit string `SetMIParameterValue` and material-parameter-style vector payload handling. The four-float record must not be described as established widget geometry.
- Directly observed in `0x1041E5AA0`: it packages the prior record key plus 40 bytes of payload; has several dispatch branches; calls `sub_101A3C6DC` with literal `SetMIParameterValue`; and has a fallback callback `sub_1041F6020`. The precise meaning of MI and full dispatch semantics remain a hypothesis.
- Do not rename `0x1041E5AA0` or promote the `0x1041E5EB8` hypothesis until helper/callback and caller arguments are sufficiently traced. A future corrective rename, if supported, belongs only in that probe's delta.

**Next step**
- The next probe must NOT contain the prior 101 entries. It should inspect the `SetMIParameterValue` dispatch/callback path and relevant callers, apply only new/corrected names supported by evidence, and verify only those delta entries.


## 17. Existing core SPMapStatus runtime probe prepared — 2026-12-19

### Current task boundary

The user confirmed that the complete map image is already obtained. The older image-extraction status recorded in §§10.3 and 13 is historical and is superseded for the current HUD integration task. No more map-image extraction, HLOD stitching, or repeat visual checks are needed.

The existing 11,733,532,672-byte `~/sp.multikey.core` from 2026-12-18 / Silver Palace 1.0.0.31 is the input. The prior 1,475,665-candidate AES scan was a separate investigation; do not repeat it.

### Static evidence used by the probe

- `SPMapStatus_GetOrRegisterUClass` at `0x106159FC8` stores/returns the SPMapStatus UClass through the IDA global `qword_10D597848` at `0x10D597848`.
- The existing reflected-layout analysis gives the required field offsets: MapType `+0x28`; Offset `+0x48`; MapImageOriginSize `+0x58`; MapCenterPosInWorld `+0x68`; PixelSizeRate `+0x78`; ScaleValue `+0x80`; MaxOffset `+0x88`; MinOffset `+0x98`; MapWidgetSize `+0xA8`; MapSizeInWorld `+0xB8`; array fields `+0xC8` and `+0xD8`.
- UE UObject ClassPrivate is read at `+0x10`. The probe does not assume a fixed runtime address: it derives the main-image ASLR slide from the embedded ARM64 Mach-O image before resolving the UClass global.
- The probe reads a `0xE0`-byte prefix only to cover the known fields through `+0xD8`; this is not a claim about the full reflected class size.

### New helper

- Source: `archive/source/tools/map_asset_inventory/ProbeCoreMapStatus.py`
- Local report: `/tmp/SilverPalace_Core_MapStatus_Probe.txt`
- Local input: `~/sp.multikey.core`
- The script opens the existing core read-only, resolves the UClass global, scans readable core segments for that exact ClassPrivate pointer, and validates candidates using a mapped UObject vtable and nonzero FName index. It reports raw MapType integers and all known coordinate/scale/size fields; it does not invent enum meanings or claim a candidate is necessarily the active MapID.
- It does not attach to the game, read live process memory, write to the core, create another core, or scan for AES candidates.
- The report is saved under `/tmp` and copied to the clipboard. The helper uses only Python's standard library and does not require sudo.

### Validation status

- `python3 -m py_compile`: passed.
- Full synthetic Mach-O core test: passed, including ASLR slide derivation, resolution of the UClass global, exact pointer scan, candidate filtering, and extraction of the reflected fields.
- The helper has **not** been run against the user's actual 11.7 GB core; that file is local to the user's Mac and is not available in the repository. No actual SPMapStatus candidate or runtime parameter value is claimed yet.

### Next action

Run the new helper once against the existing `~/sp.multikey.core` and provide its report. Use the resulting candidates to determine which instance corresponds to the required map; then calculate player-map pixels from the already confirmed XYZ reader and native transform. Do not capture another core, rerun the AES scan, or restart map-image extraction.


## 18. User run exposed anonymous Mach-O core segments; ASLR locator corrected — 2026-12-19

### Raw result preserved

- Exact user-run output is preserved in `archive/reports/probes/SilverPalace_Core_MapStatus_Probe_Failed_20261219.txt`.
- Core path: `/Users/denisrazuvaev/sp.multikey.core`.
- Core size matched the known snapshot: `11,733,532,672` bytes.
- Header verified: 64-bit ARM64 Mach-O, `MH_CORE`, 9,804 load commands, 9,736 file-backed segment records.
- The report shows the core segments as `<anonymous>`; their `LC_SEGMENT_64.segname` fields are empty.

### Failure cause

The first version of `ProbeCoreMapStatus.py` incorrectly required a core memory segment to have `segname == "__TEXT"` before checking it for an embedded executable Mach-O header. Core memory-map segment records are anonymous here, so all candidates were skipped and the helper reported `EmbeddedSilverPalaceClientImages=0`.

This was a script bug, not evidence that the executable image or SPMapStatus objects are absent. The process stopped before deriving the slide, reading `qword_10D597848`, or scanning object instances. The core was only mapped read-only; it was not changed. No new core capture or AES-key scan occurred.

### Corrected source

- Updated source: `archive/source/tools/map_asset_inventory/ProbeCoreMapStatus.py`.
- Commit: `2d24c72e710f45803eb843d5ab12ad6c0875e747`.
- New blob: `17cba81e09ca117d12ce3732334175569776c356`.
- The corrected locator searches executable core-segment contents (first 16 MiB per executable segment) for embedded ARM64 `MH_EXECUTE` headers, verifies the embedded image's `__TEXT` preferred address is `0x100000000`, and computes:
  `runtime_header = core_segment.vmaddr + (header_file_offset - core_segment.fileoff)`;
  `slide = runtime_header - preferred_text`.
- It no longer expects a core segment itself to be named `__TEXT`.

### Test status

- A synthetic Mach-O core with an anonymous executable segment was tested against the corrected locator. One candidate was found and its derived slide was `0x4D0000`, matching the synthetic fixture.
- This is a synthetic algorithm test only. The corrected helper has not yet been run against the real 11.7 GB core. A container-side `curl` attempt to retrieve the GitHub source for a complete local `py_compile` failed because this environment could not resolve `raw.githubusercontent.com`; do not claim that the updated full file was compiled here.
- The next user run must re-download the latest `main` version of `ProbeCoreMapStatus.py` and execute it against the same existing core. Do not make a new core and do not repeat the prior AES scan.

## 19. Second pasted core probe output is not verifiably from the corrected script — 2026-12-19

### Raw result preserved

- The second user-pasted output is preserved verbatim as supplied in `archive/reports/probes/SilverPalace_Core_MapStatus_Probe_Rerun_20261219.txt`.
- Preservation commit: `10e94924c7f316b077f2396337baac21e0b53bc0`.
- It again reports the same 11,733,532,672-byte core, ARM64 `MH_CORE`, 9,804 load commands, 9,736 file-backed segment records, and `EmbeddedSilverPalaceClientImages=0`.
- It aborts before deriving the ASLR slide, reading `qword_10D597848`, or scanning UObject instances. The report itself states that there was no core modification or new capture.

### Critical source/output mismatch

The currently committed helper is `archive/source/tools/map_asset_inventory/ProbeCoreMapStatus.py`, blob `17cba81e09ca117d12ce3732334175569776c356`.

That exact source contains two diagnostic markers absent from the complete pasted output:

1. Its introductory report line explicitly says that anonymous core segments are searched for the embedded executable header.
2. Immediately after the search it emits `ExecutableSegmentHeaderCandidatesInspected=<count>`.

The supplied report contains neither marker. Therefore this output does **not** establish that the currently committed corrected search ran. It is not valid evidence that the corrected locator inspected the executable segment contents and found zero Mach-O header candidates. The report format is consistent with an older or otherwise different local script revision; the cause of the mismatch is not yet known.

### What is established / what is not

- Established: the existing core file and its Mach-O core header still match the previously recorded snapshot; the segment inventory is anonymous; no ASLR slide or runtime UClass pointer was resolved by this run.
- Not established: whether the corrected executable-segment scan finds any Mach-O magic hits; whether the main-image header is present in the core; whether the SPMapStatus UClass or instances are present.
- Do not change the scan algorithm again until the exact checked-in helper revision has been verified on the user's Mac. Do not recapture the core, rerun the AES scan, or repeat map extraction.

### Next action

Download the helper from the pinned source commit `2d24c72e710f45803eb843d5ab12ad6c0875e747`, compute its Git blob SHA-1 locally and require the exact expected blob `17cba81e09ca117d12ce3732334175569776c356` before execution. Only then run it against the same `~/sp.multikey.core`. The next report must include `ExecutableSegmentHeaderCandidatesInspected`; use that count and any subsequent failure point to choose the next diagnostic step.

## 20. Successful existing-core SPMapStatus scan; three coherent map records — 2026-12-19

### Raw result preserved

- Full successful user-run report is stored at `archive/reports/probes/SilverPalace_Core_MapStatus_Probe_Complete_20261219.txt`.
- Report blob after transcription correction: `341f28300f55b6d1b46c9e151240fade50f96987`.
- The source/output mismatch in §19 is resolved: the report contains both diagnostic markers from the checked-in source, including `ExecutableSegmentHeaderCandidatesInspected=127`.

### Confirmed runtime image and UClass resolution

- The existing core still matches the recorded 11,733,532,672-byte snapshot; no new capture was made.
- The corrected search inspected 127 Mach-O magic candidates in executable segments and identified exactly one matching embedded ARM64 `MH_EXECUTE` image.
- Runtime main-image header: `0x1004D0000`; file offset `0x114000`; ASLR slide: `0x4D0000`.
- IDA global `qword_10D597848` resolves at runtime to `0x10DA67848`.
- The slot contains the `USPMapStatus` UClass pointer `0x78B5A6C10`.
- Read-only pointer scan covered 9,736 readable file-backed segments / 11,732,402,176 bytes and found 46 occurrences / 46 aligned object-address candidates.

### High-coherence map records

Three candidates have the same main-image vtable pointer `0x10C977FE8`, the same outer pointer `0x78ADF9910`, and internally coherent map parameters:

| Raw MapType | UObject address | ImageSize | WorldSize | WorldCenter | PixelSizeRate | WidgetSize |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | `0x7849BA590` | 10240 × 8192 | 400000 × 320000 | (95852.1902, 75424.9497) | 39.0625 | 2560 × 1440 |
| 2 | `0x786B23850` | 10240 × 8192 | 400000 × 320000 | (95852.1902, 75424.9497) | 39.0625 | 275 × 275 |
| 3 | `0x7692CD190` | 51200 × 51200 | 4096000 × 4096000 | (0, 0) | 80 | 318 × 318 |

- MapType 1 and 2 share identical map image dimensions, world dimensions, world center, and pixel-size rate. Their runtime UI dimensions and view parameters differ.
- The existing Lua trace confirms the MiniMap manager receives `MapType.MiniMap`; the BigMap module references `MapType.BigMap`. The 275×275 MapType 2 record is strongly consistent with MiniMap, and the 2560×1440 MapType 1 record is strongly consistent with BigMap. This remains a correlation, not a confirmed numeric enum mapping, because the enum's underlying integer values have not yet been read directly.
- MapType 3 is a distinct 51200-square image / 4096000-square world coordinate domain centered at zero. Do not mix it with the 10240×8192 Silver Palace map without explicit evidence.

### Candidate-filter limitation

The script's `ValidatedSPMapStatusInstances=28` label is too permissive to treat all 28 as genuine UObjects. Its current filter checks that a candidate's vtable pointer is merely mapped and that its FName index is nonzero. Several listed candidates plainly fail semantic sanity: their alleged vtables point into heap objects, their internal indices are zero, and their map fields decode as denormal garbage.

A particularly clear false positive is `Object=0x10DA67838`: it is exactly the runtime UClass global slot `0x10DA67848` minus the assumed UObject `ClassPrivate` offset `0x10`. Its alleged vtable pointer is `0x78B5A6810`, also inside the UClass object region, not the main-image vtable region.

The three coherent records above share `VTable=0x10C977FE8`, which lies in the main image's read-only mapped region beginning at `0x10BA50000`; this is much stronger than the heap-pointer matches. One additional same-vtable object at `0x788B10B50` has a nonzero internal index but zero/default map fields and may be a CDO/template. Treat the three configured records as high-confidence candidates, not as a proof that every one is currently active.

### Static map-image coordinate transform from the shared MapType 1/2 parameters

For the common 10240×8192 image and 400000×320000 world bounds:

- `PixelSizeRate=39.0625` world units per image pixel on both axes.
- World center: `(95852.1902, 75424.9497)`.
- Derived world bounds: X approximately `[-104147.8098, 295852.1902]`; Y approximately `[-84575.0503, 235424.9497]`.

Using the already traced native `WorldPosToMapOriginPos` (normalized map-origin projection, without current widget pan/zoom), the static atlas coordinates are:

```text
pixelX = 5120 + (worldX - 95852.1902) / 39.0625
pixelY = 4096 + (worldY - 75424.9497) / 39.0625
```

This gives coordinates in the runtime MapImageOriginSize space. The actual already-assembled PNG dimensions/content still need to be matched to that origin before drawing the marker: the earlier Lua trace records an unresolved apparent grid discrepancy (assembled image described as 6×4 versus C_MapTable configs with TileRowNum=8 and TileColNum=10). Do not rebuild or re-extract the map. If the existing PNG is the same full extent merely resized, scale the above pixel coordinates by `pngWidth / 10240` and `pngHeight / 8192`; if it is cropped or contains a different tile subset, resolve that alignment first. This is the appropriate base-image mapping only after that extent match. Do not substitute the per-widget `Offset` / `ScaleValue` into that static transform: those belong to the current displayed widget projection. The already confirmed `WorldPosToMap` screen/widget transform remains:

```text
mapPixelX = ((worldX - centerX) / worldWidth  + 0.5 - offsetX) * scale * imageWidth
mapPixelY = ((worldY - centerY) / worldHeight + 0.5 - offsetY) * scale * imageHeight
```

### Next concrete step

1. Tighten the core candidate validator before relying on its count: require the vtable address to lie in the embedded main image's mapped read-only data segments, and check that one or more vtable function entries resolve into executable main-image segments. Report the four same-vtable objects separately from heap-pointer false positives.
2. Resolve the numeric `MapType.BigMap` / `MapType.MiniMap` enum mapping from the available enum table or bytecode constants. The current widget-size correlation is strong but not the final proof.
3. Feed live reader X/Y into the static atlas formula above and compare against the existing full map image. Keep the existing live XYZ reader and Swift HUD intact; do not redo image extraction or recapture the core.

## 21. Strict candidate verifier added; live reader/HUD paths reviewed — 2026-12-19

### New focused verifier

- Added `archive/source/tools/map_asset_inventory/VerifyCoreMapStatusCandidates.py` (final source commit `6fbd8a3705f6612537d96cc4180fa04ac910def4`, blob `77cd4130824b237cb8fd3c713a47a8c483623922`).
- It consumes the existing local `/tmp/SilverPalace_Core_MapStatus_Probe.txt` and `~/sp.multikey.core`, imports the already verified base helper `/tmp/ProbeCoreMapStatus.py`, and validates only candidate addresses already present in the successful report.
- It pins the base helper Git blob SHA to `17cba81e09ca117d12ce3732334175569776c356` and requires the previous report to contain the verified slide `0x4D0000` and UClass pointer `0x78B5A6C10`.
- Strict checks: exact `ClassPrivate` match; vtable pointer must lie in a file-backed non-executable data segment of the embedded main image and its actual core mapping must be read-only/non-writable/non-executable; at least one of the first eight vtable entries must point into a file-backed executable segment of that same image and have an executable core mapping; UObject `InternalIndex` must be positive.
- It separately labels configured map objects based on finite positive image/world dimensions, valid PixelSizeRate, and nonzero MapType.
- It does not rescan all 11.7 GB for the UClass pointer, attach to the game, modify the core, or create a new dump.
- Source was committed and fetched back for inspection. The user successfully ran it on the existing Mac core; raw result and exact counts are recorded in §22.
- Run instructions are documented in `archive/source/tools/map_asset_inventory/README.md`.

### Existing reader/HUD review

- `archive/source/tools/sp_live_position_reader.c` remains unchanged. It writes JSON X/Y/Z samples to `/tmp/sp_live_position.json` every 200 ms.
- `archive/source/hud/SilverPalaceHUD.swift` remains unchanged. It polls the JSON every 200 ms and displays coordinates in its existing always-on-top panel.
- The next HUD implementation should consume this exact JSON contract; no reader rewrite or new process-memory chain is needed.
- The current committed HUD source has no map image view yet. The user has already obtained the complete map image locally, but its local path and exact pixel dimensions are not recorded in this repository. Do not ask for map re-extraction. Implement the map pane with an explicit user-selected image path or file picker, and use the actual image dimensions to scale the runtime map-origin coordinates.

### Numeric MapType enum status

- Existing Lua evidence proves the MiniMap manager receives `DataEnumTypeConfig.MapType.MiniMap`; the BigMap module references `DataEnumTypeConfig.MapType.BigMap`.
- Core evidence correlates raw `MapType=2` with a 275×275 widget and raw `MapType=1` with a 2560×1440 widget. This strongly suggests MiniMap=2 and BigMap=1.
- The inspected committed IDA traces only establish the reflected MapType property/setter and do not provide the enum's underlying integer constants. Do not yet label the numeric mapping as directly confirmed.
- The three high-coherence configured objects remain the candidates at `0x7849BA590` (1), `0x786B23850` (2), and `0x7692CD190` (3). The strict verifier is intended to rule out the other loose pointer matches.

### Remaining map-HUD integration gates

1. Lightweight strict candidate verification is complete; see §22 and the preserved raw output.
2. Resolve `DataEnumTypeConfig.MapType.BigMap/MiniMap` numeric values from their enum registration/data, or report the mapping as a strong runtime correlation rather than a confirmed enum value.
3. Match the user's existing complete PNG extent/orientation to runtime `MapImageOriginSize=10240×8192`. Do not repeat image extraction. If it is the same full extent resized, normalized image coordinates can be scaled to the PNG dimensions; if cropped, account for the crop before overlaying the marker.
4. Add an image+marker pane to the Swift HUD while preserving the working C reader and current JSON schema.

## 22. Strict candidate verification completed successfully — 2026-12-19

### Raw result preserved

- The complete terminal transcript supplied by the user is preserved at `archive/reports/probes/SilverPalace_Core_MapStatus_Candidate_Verification_20261219.txt`.
- Report blob: `50600f0c4be63baf03785b1aba7349e7dc7d2a3f`.
- It ends with `STATUS=COMPLETE`; the terminal prompt following that line is also preserved.

### Strict verifier findings

The user successfully ran `VerifyCoreMapStatusCandidates.py` against the same existing `~/sp.multikey.core`. The output confirms:

- Core size: 11,733,532,672 bytes.
- Header locator: 127 embedded Mach-O magic candidates inspected; slide remains `0x4D0000`.
- `USPMapStatus` UClass pointer remains `0x78B5A6C10`.
- Previous loose report candidates: 28.
- Main-image file-backed data segments considered: 3; executable segments: 1.
- Strictly validated UObject instances: **4**.
- Configured map objects among those: **3**.
- Rejected loose candidates: **24**.

All four strict objects have:
- The exact `ClassPrivate` pointer established by the previous probe.
- The same vtable pointer `0x10C977FE8`, located in the main image's `__DATA_CONST` segment.
- Actual core mapping protection `0x1` (read-only).
- All first eight vtable entries (`8/8`) resolve into executable main-image code and executable core mappings.
- Positive UObject internal indices.

### Confirmed object set

| UObject | Raw MapType | Configured | InternalIndex | MapImageOriginSize | MapSizeInWorld | MapWidgetSize |
|---|---:|---|---:|---:|---:|---:|
| `0x7849BA590` | 1 | YES | 372937 | 10240 × 8192 | 400000 × 320000 | 2560 × 1440 |
| `0x786B23850` | 2 | YES | 290643 | 10240 × 8192 | 400000 × 320000 | 275 × 275 |
| `0x7692CD190` | 3 | YES | 291017 | 51200 × 51200 | 4096000 × 4096000 | 318 × 318 |
| `0x788B10B50` | 0 | NO | 45911 | 0 × 0 | 0 × 0 | not configured |

The fourth is a genuine object of the same class/vtable but carries zero/default map geometry in this snapshot. It should be treated as an unconfigured/default/template-like instance; the probe does not establish its exact engine object role.

All remaining 24 candidates were rejected because their vtable pointers do not lie in a data segment of the embedded main image. This includes the false positive `0x10DA67838`, whose alleged vtable pointed inside the runtime UClass object area.

### Consequence

The former `ValidatedSPMapStatusInstances=28` count was overinclusive. The strict result establishes **four genuine class instances under the verifier's independent vtable and runtime-protection checks, of which three are configured maps**. The previously identified MapType 1/2 map parameters are now supported by validated objects rather than merely plausible pointer matches.

The runtime geometry correlation remains:
- Raw MapType 1: 2560×1440, strongly consistent with BigMap.
- Raw MapType 2: 275×275, strongly consistent with MiniMap.
- Numeric enum values are still not directly proven from the enum declaration/registration; retain this as a high-confidence correlation, not an enum-level proof.

### Next step

1. Close the numeric BigMap/MiniMap enum mapping if the enum metadata or bytecode constants can be resolved without repeating old traces.
2. Match the user's already obtained full map image's exact extent and orientation to 10240×8192. The image file is local to the user and is not included in this repository; do not redo extraction or ask for another full export.
3. Add a map pane and live player marker to the existing Swift HUD using the existing `/tmp/sp_live_position.json` X/Y feed and the established `WorldPosToMapOriginPos` transform. Keep the 200 ms reader and its memory access path unchanged.

## 23. First live map-marker HUD implementation committed — 2026-12-19

### Source change

- Updated archive/source/hud/SilverPalaceHUD.swift; new blob: ca6e8dc77858bf7dea34c27e088c80f35c6f23f7.
- The existing position JSON contract remains unchanged: the Swift app still reads /tmp/sp_live_position.json and consumes the existing status, timestamp, PID, sequence, X/Y/Z, and pawn values.
- The existing C reader archive/source/tools/sp_live_position_reader.c remains unchanged at blob 5abae272d8e9bee4c176d895ec48da0eb82da2e9. Its 200 ms memory-read pipeline was not edited or replaced.

### HUD behavior added

- Enlarged the existing click-through, always-on-top panel to include a map canvas.
- Added the menu-bar command SP HUD → Choose Map Image….
- Uses ImageIO to load the selected local image and read its actual pixel width/height.
- Stores the selected path in UserDefaults and attempts to restore it on subsequent launches.
- Draws the image aspect-fit without stretching and overlays a red/white player marker.
- Reads the existing X/Y values from the same JSON sample every 200 ms and updates the marker without adding a memory read.
- Shows current map-origin pixel coordinates in the status row; does not clamp out-of-bounds player positions to the image edge.
- Warns if the selected image aspect ratio differs by more than 1% from the runtime origin ratio (10240/8192 = 1.25). Even matching aspect ratio is not treated as proof of full uncropped geographic extent or correct orientation.

### Coordinate mapping used

The marker calculation is based on the already traced native USPMapStatus_WorldPosToMapOriginPos method and the two strictly validated map objects (raw MapType 1 and 2):

~~~text
mapPixelX = 5120 + (worldX - 95852.1902) / 39.0625
mapPixelY = 4096 + (worldY - 75424.9497) / 39.0625
~~~

The origin pixel coordinate is normalized by 10240×8192, then projected into the selected image's aspect-fit rectangle. No live widget Offset / ScaleValue is used.

### Documentation

- Updated archive/docs/HUD_README.md with corrected canonical raw GitHub paths, build instructions, image-selection instructions, transform details, and the remaining calibration caveat.
- Build now includes ImageIO and UniformTypeIdentifiers in addition to Cocoa.

### Validation status

- Swift source was committed and fetched back from GitHub.
- The reader source blob is unchanged.
- The assistant container has a Linux Swift 6.2.1 compiler but no AppKit/macOS SDK. Attempting to retrieve the committed source for a local parse/build failed because the container could not resolve raw.githubusercontent.com. Therefore the Swift source has NOT been compiled or run, and no UI behavior is claimed as tested.
- The user's next integration test is to rebuild only the HUD executable, launch it with the existing JSON path, and select the already assembled image from the menu-bar item. The existing reader can remain running.

### Next step after first Mac run

Use the selected image's printed pixel dimensions and observed marker placement to decide whether the full image extent/orientation matches the 10240×8192 runtime map origin. If it does, keep the current transform. If it is cropped, offset, or rotated, add explicit crop/origin calibration rather than guessing. Do not re-extract the map and do not rewrite the reader.

## 24. One-command launch and one-time privileged reader setup — 2026-12-19

### User-reported failure preserved

- The user's terminal transcript is saved verbatim in archive/reports/probes/SilverPalace_HUD_OneCommand_Launch_Failure_20261219.txt.
- Report blob: 2f88ed76ba0226cad8f1cde4861a90c78a3f5bf3.
- The previous launch command stopped at rm /tmp/sp_live_position.json with Permission denied. The old reader had created that file as root; the unprivileged shell could not unlink it from sticky /tmp.

### New one-command launcher

- Added archive/source/hud/run_live_map_hud.sh.
- Source blob: 0e26036021a7f12287460dc0c70c7ea7cc53d805.
- It downloads and builds the current Swift HUD on every invocation.
- On first setup only, it builds the existing C reader and installs it root-owned under /Library/PrivilegedHelperTools/SilverPalaceHUD.
- It installs a fixed-purpose root-owned start helper in the same protected directory.
- It adds one sudoers rule for the current user, allowing only that helper with no command-line arguments. It checks that sudoers.d is included and runs visudo -c before starting the reader.
- The helper finds the running SilverPalaceClient itself, terminates any previous reader targeting the fixed JSON path, removes the stale root-owned JSON as root, starts the protected reader, and waits for a successful status=ok sample.
- On subsequent launches, the user's command runs the helper via sudo -n, so no password is requested. The ordinary user cannot modify the installed reader/helper.
- The fixed helper only targets the SilverPalaceClient process and /tmp/sp_live_position.json. It does not expose an arbitrary PID or output path argument.
- The memory-reading C source and its pointer chain are unchanged; the reader's existing 200 ms behavior remains intact.

### Documentation and validation

- Updated archive/docs/HUD_README.md with the one-command usage and explicit first-run versus subsequent-run behavior.
- Bash syntax validation completed with bash -n; no macOS privileged setup or runtime launch has been executed in this environment.
- First setup still requires one administrator authentication to authorize installation of the root-owned helper and sudoers exception. Removing all administrative authorization before setup is not possible for task_for_pid access.
- The next user-side validation is to run the documented one-line command while Silver Palace is open in PlayCover. First run: one password prompt for setup. Later runs: no password prompt.

### Important limitation

- The sudoers exception applies only to the root-owned, no-argument launcher in /Library/PrivilegedHelperTools/SilverPalaceHUD. Do not broaden it to the user-writable ~/SilverPalaceHUD/sp_live_position_reader binary or a wildcard command rule.

### Sudoers drop-in filename correction

- After reviewing the macOS sudoers manual, corrected the drop-in filename to /private/etc/sudoers.d/silverpalacehud (or /etc/sudoers.d/silverpalacehud on the fallback path). It deliberately contains no period because sudoers includedir skips filenames containing a dot.
- Updated launcher commit: b013981e90abe16bf16733181dbb38996a7e27a6; current launcher blob: f9241f4cf4dbfd3c389590fe656c9b2559c2612c.
- This correction is required for the NOPASSWD rule to be loaded by macOS sudo. Do not restore a dotted sudoers filename.


## 25. One-command launch preflight check corrected — 2026-12-19

### Raw result preserved

- The user's second one-command launch failure is preserved in `archive/reports/probes/SilverPalace_HUD_Sudoers_Preflight_Failure_20261219.txt`.
- This archived copy redacts the local macOS account name; command, download output, and error text are retained.
- The observed error was two unprivileged reads of `/etc/sudoers` failing with `Permission denied`, followed by the launcher's incorrect conclusion that no sudoers include directory was configured.

### Exact cause

- `run_live_map_hud.sh` performed both `grep /etc/sudoers` checks before calling `sudo -v`.
- macOS restricts ordinary reads of `/etc/sudoers`; the failed grep commands were interpreted as missing include directives.
- The launcher exited before building/installing the privileged reader, creating the sudoers drop-in, running `visudo -c`, or starting the reader.
- Thus the one-time no-password setup did not run at all. The user's intent is supported: one administrator authentication during initial installation, then normal launches without password prompts.

### Corrected launcher

- Updated `archive/source/hud/run_live_map_hud.sh`: move sudoers include-dir detection inside the first-time setup branch, immediately after `sudo -v`, and read `/etc/sudoers` using `sudo /usr/bin/grep`.
- The ordinary launch path now skips sudoers inspection when the protected reader, root-owned launcher, and drop-in file are already installed; it invokes only `sudo -n "$ROOT_START"`.
- Fixed the fallback drop-in filename to `silverpalacehud` without dots, matching the macOS sudo `includedir` filename requirement already recorded in §24.
- The NOPASSWD rule remains restricted to the root-owned fixed-purpose `start_reader` helper with no command-line arguments. No wildcard or general passwordless sudo permission is introduced.
- The C reader and its 200 ms memory-reading logic remain unchanged.

### Validation state

- Source-level checks verify no sudoers grep remains before `sudo -v`, both include-dir checks are elevated, and no dotted fallback drop-in filename remains.
- A macOS first-time privileged installation has not yet been run; this environment cannot validate the user's local sudoers configuration or task_for_pid authorization.
- Next user run should repeat the same one-line downloader. The first successful setup is expected to request the administrator password once; subsequent invocations should use `sudo -n` without a prompt.



## 26. Privileged reader helper sleep path corrected — 2026-12-19

### Raw result preserved

- The user's terminal output proving first-time setup completed and root-helper launch failed is preserved in `archive/reports/probes/SilverPalace_HUD_Root_Helper_Sleep_Path_Failure_20261219.txt`.
- The archived copy redacts the local account name but retains the command, output, sudoers validation, and exact helper error.

### What succeeded

- The pinned corrected runner (commit `ace7d86ecd978723c880e1f23cfa84a64ab4c17b`, 4,147 bytes) was downloaded and its content guards passed on the user's Mac.
- HUD compilation succeeded.
- The one-time privileged setup ran successfully; the user supplied administrator authentication.
- The read-only C reader was built and installed under `/Library/PrivilegedHelperTools/SilverPalaceHUD`.
- The root-owned helper and sudoers drop-in were installed.
- `visudo -c` confirmed both `/private/etc/sudoers` and `/private/etc/sudoers.d/silverpalacehud` parse successfully.
- Therefore the scoped NOPASSWD rule is installed; do not redo initial setup or rebuild the C reader.

### Exact runtime failure

- The installed root helper invoked `/usr/bin/sleep` at line 20 (and has a second occurrence in its polling loop).
- On macOS the system executable is `/bin/sleep`, not `/usr/bin/sleep`. This was confirmed against macOS-specific process/path evidence.
- Because the helper runs with `set -e`, the missing executable terminates it immediately after its first TERM attempt. It has not yet reached the second termination pass, stale JSON cleanup, SilverPalaceClient PID lookup, or reader startup.
- This is independent of sudoers. The NOPASSWD setup is valid.

### Source correction and local recovery required

- Update both root-helper sleep calls in `archive/source/hud/run_live_map_hud.sh` to `/bin/sleep`; leave the C reader source and memory-reading logic unchanged.
- The already installed root-owned helper is a copy from the old heredoc and will not update merely by downloading a corrected runner. Patch the installed helper's two path strings once with elevated `sed`, then invoke that existing no-argument helper through `sudo -n`.
- After that repair, starts should not request a password because the scoped sudoers rule has already been installed and validated.
- Do not rerun or reconfigure sudoers, and do not reinstall/recompile the privileged C reader unless new evidence shows it is damaged.


## 27. Map image picker activation fixed — 2026-12-19

### User-observed failure

- The user reported that selecting `SP HUD → Choose Map Image…` produced no visible file chooser.
- The active Swift HUD sets the application activation policy to `.accessory` at launch. Its picker used asynchronous `NSOpenPanel.begin(completionHandler:)` without first activating the application.
- In this accessory/menu-bar-only state, the panel was not visibly presented when invoked from the status-item menu. The user has confirmed the HUD window is visible and the reader is active; this is isolated to presenting the file chooser.

### Source correction

- Updated `archive/source/hud/SilverPalaceHUD.swift`.
- When the user selects Choose Map Image, the HUD temporarily changes its activation policy to `.regular`, activates itself with `activate(ignoringOtherApps: true)`, and presents `NSOpenPanel.runModal()` at `.modalPanel` level.
- The prior activation policy is restored with `defer` when the dialog returns or is cancelled.
- On successful selection, the existing `loadMapImage(from:savePath:)` path handles pixel-size inspection, image display, and UserDefaults persistence. The marker/coordinate transform and 200 ms reader are unchanged.

### Validation status

- Swift source read-back and source-level assertions confirm the old asynchronous `begin` path is gone and the temporary activation plus modal picker path is present.
- The assistant environment cannot execute AppKit/macOS UI, so the file chooser still requires validation on the user's Mac.
- Next: download the pinned updated Swift source, rebuild/relaunch only the HUD, and select Choose Map Image. Keep the existing root reader running; do not redo sudoers setup or restart the memory-reading chain.


## 28. Swift activationPolicy method call corrected — 2026-12-19

### Raw result preserved

- The user's Mac compile output is preserved at `archive/reports/probes/SilverPalace_HUD_ActivationPolicy_Compile_Error_20261219.txt`.
- The source downloaded by the user was the expected 16,991-byte HUD source from commit `d60e1be96085fe8665ff7b83ed3ebf765dd9f65b`; both source guards passed before `swiftc` ran.
- Compilation then failed at the `defer` restoration call, before `pkill`, `mv`, or launching the HUD.

### Exact cause and correction

- The previous edit wrote `let previousPolicy = app.activationPolicy`, but AppKit exposes `activationPolicy()` as a method.
- Swift inferred `previousPolicy` as a function value, not an `NSApplication.ActivationPolicy`, which caused the diagnostic at `app.setActivationPolicy(previousPolicy)`.
- Corrected the source to `let previousPolicy = app.activationPolicy()`. The existing `defer { app.setActivationPolicy(previousPolicy) }` now receives the returned enum value.
- This is a one-line Swift API invocation correction. The temporary .regular activation, NSOpenPanel.runModal(), return to the old activation policy, image decoding, marker transform, and JSON contract otherwise remain unchanged.

### Validation status

- GitHub source update and read-back are checked at the new commit.
- The assistant environment does not have the macOS AppKit SDK, so it cannot independently run the target macOS Swift compilation. The corrected build still requires a user-side Mac compile.
- The previous failed compile stopped before `pkill` or replacing the existing executable; the reader was not touched. On the next command, rebuild and replace only the HUD, leaving the working reader and NOPASSWD setup in place.

## 29. Original MiniMap arrow extraction and yaw trace prepared — 2026-12-19

### User requirement

The user confirmed the temporary red/white circle is not acceptable: the HUD marker must use the original in-game arrow, and the arrow must rotate to the direction the character is facing. The current reader and map position already work.

### Asset evidence already present

The preserved `MapUiScriptContainerProbe_Report.txt` records these PlayCover Extern UTOC assets:
- `UI/Common/Atlas/Sprites/MainModule_BigWorld/BW_SmallMap/MiniMap/UPData/img_map_arrow.uasset` (3,312 bytes);
- `img_map_circle01.uasset` and `img_map_circle02.uasset`;
- `UMG_MiniMap_Icon.uasset` and `UMG_MiniMap_Pointer.uasset`;
- corresponding 2K icon/pointer widget packages.
The ScriptRelease PAK index also contains `c_UMG_MiniMap_Icon_Base.luac`.
These are direct in-client assets. The most likely directional player sprite is `img_map_arrow`, but the exact widget reference is to be checked in source-aware UI JSON/asset exports; presence in the same folder alone is not final reference proof.

### Exporter updates

- `MapWorldAssetsExport.cs` now includes the `MainModule_BigWorld/BW_SmallMap/MiniMap` sprite folder and the regular/2K `UMG_MiniMap_Icon` / `UMG_MiniMap_Pointer` widget packages in its targeted package path filter. This makes the Sprite assets eligible for Texture2D-to-PNG export, while retaining the existing map export scope.
- `MapUiConfigExport.cs` now searches those sprite/widget assets when matching the already-selected MiniMap UI JSON variants. The special token regex also recognizes `img_map_*` and `UMG_MiniMap_Icon/Pointer` references.
- Both tools continue to use the exact previously validated installed-client Default-key check; no app attach, live memory read, binary patch, or game-file write is added.

### Yaw evidence and limits

- Existing C reader follows GameEngine → WorldContext → GameInstance → LocalPlayer → PlayerController → Pawn → RootComponent and reads three doubles from RootComponent +0x210 as world XYZ every 200 ms.
- The archived RootComponent and PlayerController traces establish the object chain and getter metadata, but they do not prove a rotation/quaternion field offset. No guessed offset is to be added to the reader.
- New incremental, read-only IDA probe: `archive/source/tools/map_asset_inventory/chest_probe/ida_player_marker_rotation_trace.py`.
- Its output is `/tmp/SilverPalace_Player_Marker_Rotation_Trace.txt`. It searches reflected actor/component rotation and transform methods/properties, prints their reflection data windows and native function xrefs, and dumps the relevant functions. It does not rename, patch, attach, read live memory, or scan the core.
- Run in the existing SilverPalaceClient IDA database. Reuse existing IDB names; if the report proves a new function semantic, apply only the corresponding incremental HYP_/confirmed rename and comment in a later delta.

### HUD integration plan

- Replace the temporary synthetic circle with the extracted original image resource. The Swift HUD will not be given a fabricated arrow art substitute.
- Add a decoded marker-image property and render the image centered at the player coordinate, rotated using the verified game yaw. Do not decide the rotation sign or sprite base heading until the asset orientation and source quaternion/yaw convention are checked.
- The existing X/Y JSON and 200 ms sampling stay unchanged; the reader will gain a yaw field only after the actual native transform rotation offset/format is proven.
- First user validation after this stage: inspect the exported original arrow PNG and the source-aware JSON report; run the new IDA probe and provide its report. Then connect the confirmed yaw and replace the circle.

### Current validation

- Source-level path-filter checks are performed for both exporter updates. The first review of the IDA probe caught missing `global` declarations for its string/xref counters; this was corrected before the user run.
- The probe is read-only and has no rename, patch, process-attach, live-memory, or core-scan calls. Python compile validation has not been run in the target IDA runtime, and the exporters/probe have not yet been executed on the user's Mac.

### Focused MiniMap-only export mode added

- Both map exporters now accept the optional `--minimap-marker-only` argument after the AES mapping and output-directory arguments.
- In this mode, MapWorldAssetsExport selects only the original MiniMap sprite folder and regular/2K Icon/Pointer widget packages; MapUiConfigExport selects only regular/2K MiniMap UI JSON and the same marker sprite/widget packages for asset-name matching.
- The output is separated into `~/SilverPalaceMapInventory/map_image_probe/minimap_marker_configs` and `minimap_marker_assets`, so existing map exports are not overwritten and the prior 237-texture export is not repeated.
- The readme command downloads both exporter sources pinned to commit `05f9b375e1f899f224481b637e14ccba32f66119`, which includes the focused mode. The user can run these in the existing local CUE4Parse workspace.
- The optional mode has been source-reviewed but not yet built or run on macOS.


### Operator instruction correction

- The focused export README no longer assumes a specific absolute location for the user's CUE4Parse checkout. It instructs the user to retain the already-working local project dependency layout from the previous successful exporter runs.
- The focused command block now also downloads the IDA player-rotation probe by immutable commit URL.


## 30. MiniMap marker export and rotation trace reviewed — 2026-12-19

### User-supplied raw reports preserved

- The two MiniMap exporter reports and the IDA player-marker rotation trace were uploaded by the user at repository root.
- Their original Git blobs were moved without rewriting their contents:
  - `archive/reports/probes/MapUiConfigExport_Report.txt`
  - `archive/reports/probes/MapWorldAssetsExport_Report.txt`
  - `archive/reports/ida/SilverPalace_Player_Marker_Rotation_Trace.txt`
- The root upload paths are removed so the strict root layout remains exactly `archive/` and `j.txt`.

### Exact reason `img_map_arrow.png` was not produced

- The user's `MapWorldAssetsExport_Report.txt` reports `img_map_arrow.uasset` as indexed in the installed Extern container, but this path does not appear in the report's selected `TARGET_FILE` package list.
- The actual indexed path is `.../UI/Common/Atlas/Sprites/MainModule/MainModule_BigWorld/BW_SmallMap/MiniMap/UPData/img_map_arrow.uasset`.
- The current `MapWorldAssetsExport.cs` target-package regular expression expects `.../UI/Common/Atlas/Sprites/MainModule_BigWorld/BW_SmallMap/MiniMap/` and therefore omits the extra `MainModule/` segment present in the real path.
- Consequence confirmed by the report: only six widget packages were selected/loaded; `Texture2D objects found: 0`, `PNG export results: 0`. The absence of `img_map_arrow.png` is thus explained by package-selection filtering, not by an unsuccessful PNG conversion.
- The marker-only post-filter `Contains("/MainModule_BigWorld/BW_SmallMap/MiniMap/")` does match the suffix in the real path; the defect is specifically the earlier regex. Correct that regex before rerunning the focused export.
- Whether the loaded sprite package exposes a directly exportable `UTexture2D` or requires following an atlas reference remains untested. Do not promise that adding the regex alone guarantees a standalone PNG.
- The UI config report confirms references from MiniMap JSON to `UMG_MiniMap_Pointer` / `UMG_MiniMap_Icon` widget packages, but does not yet prove the exact runtime player-marker-to-`img_map_arrow` reference.

### IDA rotation trace findings and limits

- The supplied trace is read-only and reports 312,184 strings, 257 xrefs/data windows, 387 discovered target functions, but only 36 function bodies dumped.
- Reflected method/property names include `K2_GetActorRotation`, `K2_GetComponentRotation`, `GetControlRotation`, `SetControlRotation`, `GetViewRotation`, `ActorRotation`, `RelativeRotation`, `WorldRotation`, `Rotator`, and `Quat`.
- Candidate function registrations are visible near the matching method-name metadata (including candidate handlers around `0x103A6E53C`, `0x103A6E69C`, and `0x103E4FB1C`), but these handler bodies were not included in the 36-function dump. The method table layout and native bodies still need direct inspection before assigning a semantic name or reading a field offset.
- No RootComponent quaternion/rotation offset, PlayerController control-rotation offset, yaw convention, or sprite base heading is established by this trace. Do not add a guessed rotation read to the C reader.
- No IDA renames/comments were applied by this read-only probe.

### Why the JSON continues updating after the HUD closes

- Current `run_live_map_hud.sh` invokes a root-owned helper, which starts the reader using `nohup ... > /var/log/com.silverpalace.hud-reader.log 2>&1 < /dev/null &`.
- The helper returns after its initial sample; the launcher then `exec`s the separate Swift HUD process. There is no process-lifetime link or shutdown handler that sends a signal to the reader when the HUD closes.
- The C reader polls and rewrites `/tmp/sp_live_position.json` every 200 ms. It exits when the target game process disappears or the reader receives SIGTERM/SIGINT. Closing the HUD alone does neither.
- This is existing intentional detached-reader behavior, not a JSON writer hidden inside the HUD. The reader/XYZ chain was not modified.

### Next technical steps

1. Correct the MiniMap sprite path regex in `MapWorldAssetsExport.cs`, then rerun the existing focused export; inspect the resulting sprite package/atlas references and only then identify the original player-arrow image.
2. Run a small incremental IDA follow-up that dumps the specific candidate handler bodies and adjacent property/registration metadata; only name functions and add comments when their roles are supported by the new body evidence.
3. Keep the existing XYZ reader intact. Add a yaw field only after a concrete native transform offset and representation are proven; then replace the temporary HUD circle with the actual game asset and a validated rotation convention.


## 31. MiniMap sprite path filter fixed and focused IDA follow-up prepared — 2026-12-19

### Exporter correction

- Updated `archive/source/tools/map_asset_inventory/chest_probe/MapWorldAssetsExport.cs`.
- The target-package regex now accepts both `/Atlas/Sprites/MainModule_BigWorld/...` and the actual installed-client path `/Atlas/Sprites/MainModule/MainModule_BigWorld/...`.
- The focused MiniMap post-filter already matched the suffix `/MainModule_BigWorld/BW_SmallMap/MiniMap/`; only the earlier regex prevented the sprite package from entering the selected package list.
- The correction makes the 3,312-byte `img_map_arrow.uasset` eligible for package loading. It does not yet prove that the sprite package exposes a standalone `UTexture2D` or guarantee an `img_map_arrow.png`; follow its atlas/object references after the next local export.
- The C reader and its XYZ pipeline were not changed. The Swift HUD was not changed.

### Focused IDA follow-up

- Added `archive/source/tools/map_asset_inventory/chest_probe/ida_player_marker_rotation_followup.py`.
- Output path: `/tmp/SilverPalace_Player_Marker_Rotation_Followup.txt`.
- The probe inspects exact function candidates and adjacent reflection/method-table records from the previous trace for Actor, SceneComponent, PlayerController, PlayerCameraManager, plus the ActorRotation/CtrlRotation/ViewRotation/WorldRotation/RelativeRotation property descriptors and forward-vector alternatives.
- It dumps function boundaries, IDA type strings, first bytes, callers, direct code targets, disassembly, and Hex-Rays pseudocode.
- It is explicitly read-only: no renames/comments, patches, executable writes, process attachment, live-memory reads, or core scanning. Candidate functions will only be semantically renamed in a subsequent incremental delta after their bodies and registrations establish their exact roles.
- This is a new narrow follow-up, not a rerun of the previous broad string/xref trace.

### Validation state

- Source-level path-filter check confirms the real indexed path with the extra `MainModule/` segment is now accepted and the earlier path remains supported.
- The IDA script has not yet been executed in the user's IDA session. Its output and target-side Python/API behavior remain to be verified there.
- The corrected exporter has not yet been built/run on the user's Mac. Its local output remains pending.


### Operator instructions synchronized

- Updated `archive/source/tools/map_asset_inventory/README.md` to pin the corrected exporter and the focused IDA follow-up at the same immutable revision.
- The operator command now reruns only `MapWorldAssetsExport.cs`; it does not repeat the already completed `MapUiConfigExport.cs` JSON pass.
- The README also records the actual extra `MainModule/` path segment and clarifies that standalone PNG export is not yet guaranteed until the sprite/atlas objects are inspected.

## 32. Original MiniMap arrow exported; HUD/reader lifecycle requirement — 2026-12-19

### User-supplied reports preserved

- Export report: `archive/reports/probes/MapWorldAssetsExport_Report.txt`.
- Rotation follow-up report: `archive/reports/ida/SilverPalace_Player_Marker_Rotation_Followup.txt`.
- Both reports are preserved verbatim from the user's upload. The temporary root-level upload paths are removed so the repository root remains exactly `archive/` and `j.txt`.

### Original MiniMap arrow export confirmed

- The focused exporter loaded the `img_map_arrow` package as a `UTexture2D`, dimensions **96×96**, format `PF_ASTC_8x8`.
- The report confirms a successful PNG export at the local output path ending in `UPData/img_map_arrow.png`.
- Export totals: 12 Texture2D objects found, 12 successful PNG exports, 0 failures, 0 package-load errors.
- The user independently confirmed that `img_map_arrow.png` is present locally.
- This completes extraction of the original arrow candidate. Do not rerun this asset export or recreate the marker artwork. Exact binding of this sprite to the live player-marker widget still needs to be validated against the UI/widget evidence before calling that relationship fully proven.

### Rotation follow-up status

- The uploaded read-only IDA follow-up inspected 15 function candidates, 15 data windows, and 13 string-xref entries.
- It applied no IDA renames/comments, patches, or executable changes.
- The output supplies additional bodies for Actor, SceneComponent, PlayerController, PlayerCameraManager, and forward-vector candidates, but does not yet establish a safe native yaw field offset and representation for the live Pawn/RootComponent reader.
- Treat candidate addresses and object-relative values in the report as investigation leads, not as permission to add a guessed field read to the C reader. No rotation read was added to the reader.

### Required next-version change: HUD and reader are one lifecycle

**User requirement:** closing/quitting the HUD must also stop the reader it started. The user must not have to stop the reader in a separate Terminal command or leave an orphaned background reader.

Current verified behavior:
- `run_live_map_hud.sh` invokes the privileged helper.
- The helper starts the root-owned C reader detached with `nohup ... &` and returns after the first valid sample.
- The shell script then `exec`s the Swift HUD. There is no parent supervisor or termination callback linking the two process lifetimes.
- Therefore, quitting the HUD alone leaves the reader polling and rewriting `/tmp/sp_live_position.json`.

Acceptance criteria for the next HUD version:
1. One launcher starts the HUD and its reader as one managed session.
2. When the HUD quits/closes, or the launcher receives a termination signal, the exact reader process started for that HUD is sent SIGTERM automatically.
3. Startup/build failures and HUD crashes must not leave the reader running. Use a tracked PID/session identity and a narrowly scoped privileged stop helper; do not use a broad `pkill -f` pattern that can terminate an unrelated reader.
4. Escalate to SIGKILL only for that same tracked process if it ignores SIGTERM, then clean up its PID record and stale JSON after the process is confirmed stopped.
5. The existing read-only XYZ reader logic and memory offsets remain unchanged unless separate evidence requires a change.
6. The operator workflow is simply launch HUD / quit HUD. No second Terminal window, Ctrl+C, or manual reader-stop command should be part of normal use.

Current-build manual stop (until that next version is implemented):
`sudo pkill -TERM -x sp_live_position_reader`

This lifecycle change is a recorded next-version requirement, not yet implemented in the current HUD source.

## 33. RootComponent transform rotation path identified; corrected IDA method mapping — 2026-12-19

### Corrected the previous follow-up's candidate labels

The uploaded follow-up's data windows show exact alternating name/function-pointer pairs. The previous probe's target labels incorrectly shifted two candidates onto the preceding method entries:

- Actor table A at `0x10BA6E360`: `K2_GetActorLocation` is followed by `0x103A6E53C`; the next pair is `K2_GetActorRotation` followed by the registration accessor at `0x103A6E69C`.
- Actor table B at `0x10BA6C388`: exact `K2_GetActorRotation` name pointer is followed by handler `0x103A6E580`; the next `K2_GetComponentRotation` pair points to `0x103A6E6E0`.
- SceneComponent table A at `0x10BA2DEE0`: the preceding `K2_GetComponent` pair points to `0x103A1B1E0`; exact `K2_GetComponentRotation` is the next pair and points to `0x103A1B25C`.
- SceneComponent table B at `0x10BA2EBF8`: the corresponding `K2_GetComponentRotation` pair points to registration accessor `0x103A1B294`.

Do not use the older candidate labels for addresses `0x103A6E53C` and `0x103A1B1E0`; they are not the rotation handlers.

### Strong transform-layout evidence from the Actor rotation handler

- Exact method registration maps `K2_GetActorRotation` to `0x103A6E580`.
- Its body loads Actor.RootComponent from `Actor +0x1A0`.
- It loads 32 bytes from `RootComponent +0x1F0` using `LDP Q0, Q1`.
- The already-working reader reads three doubles from `RootComponent +0x210`.
- `0x1F0 + 0x20 = 0x210`; the 32-byte block immediately precedes the known XYZ Translation field. This is strong structural evidence for the rotation component of a double-precision transform (likely four 64-bit quaternion components), but the quaternion component order and exact conversion/yaw formula remain unverified until the conversion helper `0x1010A9CBC` is inspected.
- The handler calls `0x1010A9CBC` with that block and writes a 3-double result to its output, consistent with conversion to a Rotator. This helper is the next key target.
- The Actor `GetActorForwardVector` wrapper at `0x103A69970` reads the same RootComponent pointer at `Actor +0x1A0` and calls `0x103DBB0D0`; this helper is included as an independent orientation cross-check.

### New narrow IDA probe

- Added `archive/source/tools/map_asset_inventory/chest_probe/ida_root_component_transform_rotation_probe.py`.
- It corrects the name/function-pointer pair mappings, inspects the actual Actor and SceneComponent rotation handlers, registration accessors, the quaternion-to-Rotator conversion helper at `0x1010A9CBC`, and the forward-vector helper at `0x103DBB0D0`.
- It applies only two guarded IDB metadata renames with comments: `0x103A6E580` → `Actor_ExecK2_GetActorRotation` and `0x103A1B25C` → `SceneComponent_ExecK2_GetComponentRotation`. It preserves non-generic existing names and uses the active IDB only. No cumulative rename-manifest update is claimed until the user runs the script and its report confirms those exact delta results.
- Output: `/tmp/SilverPalace_RootComponent_Transform_Rotation_Probe.txt`.
- The probe has not yet been executed in the user's IDA session. It makes no native reader changes, no game-process attachment or live reads, no patches, and no core scan.

### Next step

Run the new probe in the existing IDA database. Use the conversion helper to confirm the quaternion field order and the exact yaw conversion before changing the C reader. Do not repeat the broad string/xref trace or rerun the MiniMap PNG exporter.

## 34. Compare actor facing with controller/camera view rotation — 2026-12-19

### Why the next IDA pass was expanded

The map marker needs to face the direction the character is actually looking, which may be different from the Pawn/RootComponent body rotation (for example, when the camera pitches or the character aims independently). Do not assume ActorRotation and ControlRotation are interchangeable.

The reflection tables in the already uploaded follow-up provide exact primary function-pointer pairs:
- PlayerController `GetControlRotation`: `0x103E4FB1C` in method table `0x10BB46820`; its body invokes a PlayerController vtable method at byte offset `+0x780` and returns three doubles.
- PlayerController `GetDesiredRotation`: `0x103E4FBA0` in the same table.
- PlayerController `GetPlayerViewPoint`: `0x103E4FC24` in the same table; its body prepares two output buffers and dispatches through vtable byte offset `+0x818`.
- PlayerCameraManager `GetViewRotation`: `0x103727E48` in method table `0x10B87B5A0`.

### Expanded single-run probe

Updated `archive/source/tools/map_asset_inventory/chest_probe/ida_root_component_transform_rotation_probe.py` so one IDA execution also dumps those controller/camera handlers, the secondary table variants, and the ActorRotation/CtrlRotation/ViewRotation/WorldRotation/RelativeRotation descriptors. The small guarded rename delta now covers the exact Actor, SceneComponent, PlayerController and PlayerCameraManager primary registrations.

This lets the next report compare:
1. Pawn/RootComponent actor Rotation (body heading);
2. Actor forward vector;
3. Controller ControlRotation and DesiredRotation;
4. PlayerController viewpoint and CameraManager ViewRotation.

The probe must still inspect the Quaternion-to-Rotator helper at `0x1010A9CBC` before the C reader is changed. No rotation offset or yaw formula has been added to the reader. The script has not yet been executed in the user's IDA session, and the rename manifest is not updated until the report confirms the actual IDA delta results.

## 35. Concrete HUD/reader lifecycle implementation design — 2026-12-19

The next launcher should own the reader's lifetime rather than merely start a detached process.

### Process supervision

- Keep `run_live_map_hud.sh` as a foreground supervisor. Start the Swift HUD as a child (do not `exec` it), retain its PID, and `wait` for it.
- Install shell cleanup traps for `EXIT`, `INT`, `TERM`, and `HUP`. A normal menu-bar Quit, application crash, or forced quit of the HUD makes `wait` return; the trap then shuts down the reader. A launcher signal also closes the HUD child and runs the same cleanup.
- The HUD's existing `NSApplication.terminate(nil)` menu action already exits the process, so the shell supervisor can be the authoritative lifecycle owner without coupling UI drawing code to privileged process control.
- The shell cleanup must run after every successful reader start, including when HUD launch fails or compilation/initialization fails after the reader has started.

### Privileged session identity

- Add a fixed-purpose root-owned `stop_reader` helper and a separate no-argument sudoers rule for it; the current fixed-purpose `start_reader` rule remains.
- The root-owned start helper records a small session file under `/Library/PrivilegedHelperTools/SilverPalaceHUD/` containing the reader PID, target game PID, and process start identity. The session file is root-owned and not writable by the normal user.
- The stop helper accepts no PID or path arguments. It reads only the root-owned session file, validates numeric IDs, then confirms both the process start identity and the exact command line (installed reader executable + recorded game PID + fixed `/tmp/sp_live_position.json`) before signalling anything.
- Send SIGTERM first. Recheck that the same PID still has the same start identity and exact command line before any escalation. Send SIGKILL only to that same verified process if it remains alive after the grace period.
- Remove the root-owned session file and stale JSON only after the recorded reader is confirmed stopped or confirmed absent. If the PID has been reused or its command line does not match, do not signal it; report the identity mismatch and preserve safety.
- Remove the current broad `pkill -f` startup cleanup. If an old untracked reader is found during migration, fail closed and ask for the one-time explicit cleanup rather than killing an unknown process.

### Acceptance tests before release

1. Start HUD, choose/hide/show map, then Quit HUD from the menu: reader exits and JSON stops updating.
2. Force-quit/crash HUD: reader exits.
3. Close the Terminal session or send HUP/TERM to launcher: HUD and reader both exit.
4. Force a HUD startup/build failure after reader start: reader is still cleaned up.
5. Call stop twice: second call is harmless and does not kill a reused PID.
6. Simulate a stale or mismatched PID record and verify the helper refuses to signal another process.
7. Confirm no other process with a similar name or another JSON path is affected.

No lifecycle code has been changed in this commit; this records the concrete implementation and tests for the next HUD version.

## 36. Rotation math and six verified IDA names — 2026-12-19

### User-run IDA result

The user executed `ida_root_component_transform_rotation_probe.py` in the persistent `SilverPalaceClient` database. The script reported six `RENAMED`, zero already-correct, zero skipped/collisions, and zero comment errors:

- `0x103A6E580` — `Actor_ExecK2_GetActorRotation`
- `0x103A1B25C` — `SceneComponent_ExecK2_GetComponentRotation`
- `0x103E4FB1C` — `PlayerController_ExecGetControlRotation`
- `0x103E4FBA0` — `PlayerController_ExecGetDesiredRotation`
- `0x103E4FC24` — `PlayerController_ExecGetPlayerViewPoint`
- `0x103727E48` — `PlayerCameraManager_ExecGetViewRotation`

These six applied entries are appended to the cumulative recovery manifest. No historical names were re-applied.

### Quaternion layout and yaw formula derived from the helper body

`Actor_ExecK2_GetActorRotation` uses RootComponent at `Actor+0x1A0`, reads the transform's 32-byte rotation block at `RootComponent+0x1F0`, and calls `0x1010A9CBC`. The current reader already reads the three-double Translation at `RootComponent+0x210`.

The callsite loads the 32-byte rotation block in four consecutive doubles. In `0x1010A9CBC`, the helper reads:
- `a1[0]` and `a1[1]` from the first 16 bytes;
- `a1[2]` and `a1[3]` from the next 16 bytes.

Its arithmetic identifies the quaternion ordering as `x, y, z, w` and computes the yaw terms:
- numerator: `2 * (w*z + x*y)`;
- denominator: `1 - 2 * (y*y + z*z)`.

Thus the native yaw is `atan2(2*(w*z+x*y), 1-2*(y*y+z*z))`, converted from radians to degrees by the helper. The same terms are the horizontal components of the transform's forward vector:
- `forwardX = 1 - 2*(y*y + z*z)`;
- `forwardY = 2*(x*y + w*z)`.

This gives a direct, read-only reader calculation. It does not call code inside the game and does not write to game memory. The C reader still needs the rotation read and JSON field; Swift still needs to draw the exported arrow image rotated from that field.

### Independent Forward Vector implementation

The registered Actor `GetActorForwardVector` adapter at `0x103A69970` reads RootComponent from `Actor+0x1A0` and calls `0x103DBB0D0`. That helper reads the same quaternion block from `[RootComponent+0x1F0]` and performs quaternion-based vector math. This independently corroborates the quaternion source and the horizontal forward-vector formula.

### Camera/view rotation remains a separate decision

The report confirms that body facing and camera/view rotation have separate native sources:
- PlayerController `GetControlRotation` wrapper calls the virtual slot at `+0x780`.
- `GetDesiredRotation` calls virtual slot `+0x7C0`.
- `GetPlayerViewPoint` calls virtual slot `+0x818`.
- PlayerCameraManager `GetViewRotation` reads a cache pointer through object offsets `+0x1B0` and `+0x340`, then copies a 3-double Rotator from `+0xDE0`.

The existing C reader already has the PlayerController pointer in its traversal, but it does not yet resolve the camera-manager pointer or camera cache. Do not assume body yaw and camera look yaw are identical. The direct RootComponent quaternion path is enough to implement body-facing first; only add the camera path if an in-game visual comparison shows the requested arrow must follow independent camera aiming.

### Current implementation status

- Existing world position read and map transform are working.
- Original `img_map_arrow` is exported successfully as a 96×96 PNG; the focused exporter reported 12/12 successful PNG exports and no package-load errors.
- Reader still writes XYZ only; no yaw/forward field yet.
- Swift still draws the temporary synthetic circle/cross; it does not load or rotate `img_map_arrow.png`.
- Reader/HUD lifecycle is still detached and not yet integrated with the documented supervised stop-helper design.

Next implementation sequence: add a validated quaternion/yaw read to the existing C reader and JSON; load the exact exported arrow PNG in Swift and rotate it using yaw; test north/east/west turns against the live game to determine sprite base heading and sign. Compare the arrow to camera aim once, to decide whether RootComponent yaw matches the desired in-game behavior. Do not rebuild/re-export the map or rerun the completed IDA rotation probe.


## 37. First body-yaw reader and original MiniMap arrow HUD implementation — 2026-12-19

### Changes committed

- \`archive/source/tools/sp_live_position_reader.c\` now reads four doubles from the proven \`RootComponent+0x1F0\` quaternion block, in the confirmed \`x,y,z,w\` order.
- The reader validates all four components and a finite, non-degenerate quaternion norm, normalizes it, then calculates yaw with the IDA-confirmed expression:
  \`atan2(2*(w*z+x*y), 1-2*(y*y+z*z))\`.
- Yaw is converted to degrees in \`[0,360)\` and emitted as the optional JSON field \`yaw\`. A quaternion read/sanity failure leaves \`yaw:null\` but does not discard an otherwise valid XYZ sample.
- \`archive/source/hud/SilverPalaceHUD.swift\` decodes that field and draws the actual exported \`img_map_arrow.png\` texture instead of the temporary synthetic circle/cross.
- The initial drawing transform assumes the source sprite artwork points upward in its unrotated PNG. With the flipped map view and the confirmed world/map axes, the implementation adds a +90-degree base offset so yaw 0 initially points toward map +X. The offset/sign still require an in-game cardinal-direction check; this is a rendering calibration, not an IDA-derived fact.
- \`run_live_map_hud.sh\` now downloads/builds the current C reader on each launch, stages the already-exported PNG from the known local export path, and replaces the root-owned reader binary only when the compiled binary differs. This ensures the new JSON field reaches the privileged reader already installed on the Mac.
- The launcher passes the staged arrow image path to the Swift HUD. It does not re-export the MiniMap package or rebuild the full map.

### Runtime checks still required on the Mac

1. Run the updated launcher and confirm the JSON sample contains a numeric \`yaw\` field that changes while turning. \`yaw:null\` means the quaternion read failed its validation while XYZ remains available.
2. Rotate in place through approximately 0°, 90°, 180°, and 270° and compare the original sprite with the character's in-game facing. Adjust the sprite base offset/sign only from that visual comparison.
3. Compare body yaw against independent camera aim once. The reader intentionally uses the proven RootComponent quaternion first; it does not yet resolve PlayerCameraManager.
4. Reader lifecycle remains the previously documented detached-process design. Automatic reader shutdown on HUD exit is not part of this implementation commit and remains a required pre-release task.

### Build/verification boundary

The GitHub source update and repository integrity checks are performed in this commit. This environment cannot execute the target macOS Cocoa/Swift build or the privileged Mach reader against the running PlayCover process, so those runtime tests are not claimed as passed.


## 38. macOS Swift compile failure and API-label correction — 2026-12-19

### User-run terminal result

The user downloaded the launcher, Swift HUD source, and C reader source successfully. The launcher reached `Building HUD...` and Swift compilation stopped at `SilverPalaceHUD.swift:139`:

```text
incorrect argument label in call (have 'by:y:', expected 'by:yBy:')
transform.translateX(by: center.x, y: center.y)
```

The failure occurs before the launcher builds/updates the privileged reader or starts it. No reader or HUD process was started by this failed attempt.

### Correction applied

Changed the AppKit transform call to the API's required argument label:

```swift
transform.translateX(by: center.x, yBy: center.y)
```

The correction is a compile-time Swift API label fix only. It does not change yaw math, marker size, sprite offset, native reader behavior, or process lifecycle.

Raw user terminal output is preserved at `archive/reports/probes/SilverPalaceHUD_Swift_Build_Error_20261219.txt`.

### Next runtime check

Rerun the same launcher command. Confirm that Swift compilation completes, then report any later build/runtime error. This environment can validate the GitHub source and tree but cannot run the macOS Cocoa compiler or attach the privileged Mach reader to the user's PlayCover process.


## 39. Second macOS build attempt still downloaded stale Swift source — 2026-12-19

### User-run terminal result

The user reran the already-installed launcher. Both source downloads completed, but compilation again displayed the old call:

\`\`\`text
transform.translateX(by: center.x, y: center.y)
error: incorrect argument label in call (have 'by:y:', expected 'by:yBy:')
\`\`\`

This is the second observed compile failure. The first correction commit \`3b90e060b8f7d73fc5083698f416df3e1688a7fb\` was independently read back from GitHub immediately before this second run; its Swift source contains exactly \`transform.translateX(by: center.x, yBy: center.y)\`, contains zero copies of the old call, and is stored under the expected blob SHA. The terminal still compiled the old line, so the mutable \`main\` raw URL returned stale content in the user's run (the precise caching layer is not independently identified).

### Corrective change

- The launcher now pins its Swift and C source downloads to immutable commit \`3b90e060b8f7d73fc5083698f416df3e1688a7fb\` instead of downloading from the moving \`main\` reference.
- It checks the downloaded Swift file for the exact \`yBy:\` call before invoking \`swiftc\`. If a stale or unexpected file is received, the launcher exits with the actual matching source line and revision rather than repeating an opaque compiler failure.
- The second user terminal transcript is preserved verbatim in \`archive/reports/probes/SilverPalaceHUD_Swift_Build_Error_Second_Run_20261219.txt\`.

### Next operator action

The existing local launcher is itself the old version and must be replaced once with the current launcher from \`main\`. Then run it. Its source URLs are pinned to the immutable correction commit and the pre-build validation must pass before compilation.

### Verification boundary

The corrected launcher and exact GitHub Swift source can be read back and verified here. No claim is made that the Mac Swift build has passed; that remains the next user-side check.


## 40. In-game arrow points exactly opposite; base offset corrected by 180 degrees — 2026-12-19

### User's runtime feedback

The user confirmed the live arrow is almost correct but points backwards: it faces exactly the opposite direction from the character. Raw feedback is preserved at \`archive/reports/probes/SilverPalaceHUD_Arrow_Orientation_Feedback_20261219.txt\`.

### Calibration correction

- The previously selected base offset was \`+90°\`.
- An exactly reversed arrow requires a half-turn, not a change to the quaternion read, axis mapping, or player coordinates.
- Changed \`arrowBaseOrientationOffsetDegrees\` from \`90.0\` to \`270.0\` (equivalent to adding 180 degrees).
- No C reader or memory-reading changes were made. The JSON yaw continues to come from the already-confirmed RootComponent quaternion.
- Updated the source README calibration note to record the observed in-game result and correction.

### Next validation

Rerun the same pinned launcher and confirm that the arrow now points in the character's facing direction while rotating. If it does, body-facing sprite calibration is complete; the remaining separate question is whether camera aim can diverge from body yaw.


## 41. Pin launcher to the corrected 270-degree arrow calibration — 2026-12-19

- The in-game feedback correction is committed in \`414796ca01335b152c7a7e8c1850f54febfaaa4d\` with \`arrowBaseOrientationOffsetDegrees = 270.0\`.
- Updated \`run_live_map_hud.sh\` to fetch both Swift and C sources from that immutable commit. This is necessary because the launcher intentionally does not download from the moving \`main\` ref.
- The user must download this revised launcher once from the current immutable launcher commit; after that, its pinned source revision will fetch the corrected sprite orientation.


## 42. Managed reader lifecycle, map zoom, and resizable HUD window — 2026-12-19

### Lifecycle implementation

- Added \`archive/source/hud/start_reader_root.sh\` and \`stop_reader_root.sh\`, both fixed-purpose no-argument privileged helpers.
- The start helper writes a root-owned mode-600 \`reader.session\` record under the privileged helper directory. It records reader PID, game PID, and the reader process start identity obtained from \`ps\`; it verifies the exact command line before treating a process as the tracked reader.
- The stop helper is idempotent when no tracked session exists. For a tracked session it checks PID, start identity, and exact executable/arguments before SIGTERM, rechecks identity before any SIGKILL escalation, and only removes the session/JSON after the recorded process is confirmed absent.
- Start can adopt one exact old untracked HUD reader after verifying its command line and process identity. It refuses ambiguous or unexpected readers instead of killing them. Broad \`pkill\` startup cleanup has been removed.
- The launcher installs narrowly scoped no-argument sudoers rules for both helpers, supervises the Swift HUD as a child (no \`exec\`), and invokes the stop helper from its EXIT trap on normal close, app crash/exit, or INT/TERM/HUP. The existing root-owned reader is updated only when changed.
- Closing the window is configured to terminate the HUD application; the launcher then observes child exit and stops the reader.

### Map interaction and window

- Replaced the borderless mouse-ignoring NSPanel with a titled standard NSWindow using the resizable style mask and a minimum size. The title bar/background allows dragging; the resize frame is enabled.
- The map keeps its original aspect ratio as the window changes size.
- Added zoom-in, zoom-out, and reset buttons plus mouse-wheel/trackpad zoom. Zoom ranges from 1× to 8× and is centered on the current player position.
- The actual exported \`img_map_arrow.png\` continues to be used. Its displayed size decreases gently as zoom rises, so it does not dominate the magnified map.

### Verification boundary / next Mac tests

- GitHub read-back, root layout, unchanged \`j.txt\`, and the complete recursive tree are checked in the implementation commit.
- The target macOS launch, Swift/AppKit build, PlayCover Mach reader, and real process shutdown cannot be executed from this environment. Validate these on the Mac.
- Required runtime checks: (1) Quit from menu and close the window; (2) force-quit the HUD; (3) send TERM/HUP to the launcher; in every case confirm the exact reader PID disappears and JSON stops updating; (4) zoom using wheel and buttons, confirm marker remains centered and gradually shrinks; (5) drag and resize window from the title bar and edge. If the helper sees a PID or command-line identity mismatch, it intentionally refuses to signal and retains the session record.


## 43. Immutable lifecycle/zoom launcher source pin — 2026-12-19

- The lifecycle helpers and updated Swift HUD source are committed in \`77684056b220a7255eabfb13e0d906dd4569f748\`.
- The new launcher downloads its Swift, C, and helper sources from that immutable source commit; it no longer depends on a moving \`main\` raw URL.
- The launcher itself is committed separately so the embedded source SHA always points to a commit that already contains the complete matching source set.


## 44. Compact live-map HUD redesign and left-button map panning — 2026-12-19

### User feedback preserved

The user's exact visual/interaction feedback is stored verbatim at:
\`archive/reports/probes/SilverPalaceHUD_Visual_Design_Feedback_20261219.txt\`.

### HUD redesign

Updated \`archive/source/hud/SilverPalaceHUD.swift\`:

- Removed the oversized internal heading and the several diagnostic rows that were consuming window area around the map.
- Replaced them with a compact one-line footer: live state, condensed X/Y/Z readout, zoom percentage, zoom out/in, Center, and 1:1 reset.
- Resized the initial content area to 560×490 with the map view constrained to the source map's 5:4 aspect ratio; map occupies nearly all of the window's content area.
- Kept a normal titled/resizable window. Window movement is now restricted to the native title bar; clicking/dragging the map no longer risks moving the whole window.
- Reduced visual clutter with tighter insets, a subtle map edge, and compact labels/buttons.

### Map controls and marker sizing

- Scroll wheel and trackpad magnification zoom around the pointer position.
- Holding the left mouse button and dragging pans the map while zoomed.
- Manual panning disables player-follow so the user's map movement is retained; \`Center\` restores player-follow at the current zoom. \`1:1\` resets to the full map.
- Zoom range remains 1×–8×. The original MiniMap arrow remains the same image and 270° calibration; its drawn size is now approximately 23 points at 1× and 21 points at 8× (a small ~9% reduction rather than aggressive shrinking).
- The launcher checks for the new layout, map-drag handler, panning implementation, marker-size formula, and Center action before compiling. Its immutable source pin is \`9ae7a6d0a0cf4ce189f8a692a5ccfab2d6cbef56\`.

### Verification boundary / next Mac test

- Source files are committed and must be read back along with the full repository tree.
- The target macOS AppKit compile and in-game appearance/panning have not been run in this environment. Do not claim runtime validation until the user launches the new immutable launcher on the Mac.
- The first visual test should check: map fills most of the window at default size; window can still move from the title bar and resize from its edge; wheel zoom is pointer-centred; left-drag pans the map without moving the window; Center resumes following the player; the arrow stays visually readable at 8×.


## 45. Unified borderless HUD frame and animated off-screen player indicator — 2026-12-19

### User feedback preserved

The user's exact current feedback is saved verbatim at:
`archive/reports/probes/SilverPalaceHUD_Titlebar_Offscreen_Indicator_Feedback_20261219.txt`.

### Window chrome and map aspect

Updated `archive/source/hud/SilverPalaceHUD.swift`:

- Replaced the stock titled NSWindow with a borderless, resizable HUD window; the standard macOS titlebar strip and its squared lower corners are removed.
- Added one continuous rounded visual-effect shell, a thin subtle border, a custom draggable header label, and compact green/yellow/red controls.
- The green control toggles between the remembered window frame and a screen-sized frame; yellow hides the HUD; red quits it, allowing the launcher to stop the reader.
- The map view aspect constraint is now based on the loaded map image's actual pixel width/height. The initial window content height is recalculated from that ratio, so the image fills its view without top/bottom letterbox bands caused by the old hard-coded 5:4 constraint.
- The existing zoom, left-drag panning, player-follow and footer controls remain.

### In-game off-screen widget evidence

The already committed `archive/evidence/SP_MapWidget_Blueprints.zip` was parsed directly. Findings and limitations are documented in:
`archive/reports/probes/SilverPalace_MiniMap_Offscreen_Indicator_Blueprint_Trace_20261219.md`.

Confirmed from `UMG_MiniMap_Pointer`:
- `Panel_Arrow` is a hidden-by-default CanvasPanel inside the tracking panel.
- It contains `Img_Track_Arrow` with the distinct texture `bg_map_prompt_06` (18.75×12.5) and `Img_Track_Arrow_1` with `Img_BigMap_Select_1` (152×152).
- `Track_In` / `Track_Out` animate `Panel_Track` over 15,000 ticks at 60,000 ticks/second (0.25 seconds); `Track_Out` has a 1→0 opacity curve.
- `Map_Loop` runs for 120,000 ticks at 60,000 ticks/second (2 seconds), animating three tracking-ring elements with scale/opacity pulses.
- The full Blueprint branch that toggles `Panel_Arrow` visibility was not recovered; the resource hierarchy and animation are proven, but the exact runtime condition is not.

### HUD behavior now implemented

- The HUD projects the player's raw normalized map coordinate even when it lies outside the map image or the zoomed viewport. The visible player marker is clipped to the map view; an edge indicator is placed along the viewport boundary toward that projected target.
- The edge indicator fades in/out over 0.25 seconds and uses a two-second expanding/fading pulse; a 30 Hz UI timer drives the animation independently of the 5 Hz position JSON refresh.
- The edge arrow currently reuses the already staged original `img_map_arrow.png` texture, rotated toward the off-screen target.
- The 0.25-second opacity transition interpolates from the current alpha, including when the show/hide state changes mid-transition; an initially in-view player no longer causes a brief false flash. It does **not** yet use the exact game-specific `bg_map_prompt_06` art or the `Img_BigMap_Select_1` layer. Those two distinct textures still need a small focused export/staging pass. The implementation is behaviorally similar and uses the confirmed game timing, but must not be represented as an exact sprite copy.

### Source and launcher

- Swift source commit: `0669caf7601f1a564c185271ca4c99cef1797d0d`.
- Launcher commit: `b5d5f60aa6ca503071518e88514b7045736299a0`.
- Launcher pins Swift/C/helper downloads to the immutable Swift source commit and validates the borderless style, custom drag header, map aspect update, off-screen indicator, 0.25-second transition / 2-second pulse, and 30 Hz animation timer before compilation.

### Verification boundary / next Mac test

- GitHub source update and launcher content checks are verified. The AppKit build, window behavior, image fill, and in-game indicator have not been runtime-tested on the user's Mac.
- Test first that the custom borderless window is movable from the header and resizable from its edge, and that the map fills the viewport without black bars.
- Pan/zoom until the player marker leaves the visible map crop; the edge arrow should appear on the nearest border and point toward the player. Move it back into view; the indicator should fade away.
- The next exact-art step is to export `bg_map_prompt_06` and `Img_BigMap_Select_1` from the already installed Icon/BigMap resources only; do not repeat broad map or MiniMap extraction.


## 46. Revert custom window chrome and remove invented off-screen arrow — 2026-12-19

### User feedback preserved

The user's exact correction is stored verbatim at:
`archive/reports/probes/SilverPalaceHUD_Rollback_Custom_Frame_And_Offscreen_Indicator_Feedback_20261219.txt`.

The accompanying screenshot showed a minimal custom shell with three colored controls and no native titlebar. The user reported that the window could no longer be moved and explicitly rejected an assistant-invented off-screen arrow.

### Corrective rollback

- Restored the previous native AppKit window style from the pre-custom HUD source: `[.titled, .closable, .miniaturizable, .resizable]`, title `Silver Palace Map`, and the standard macOS close/minimize/zoom controls and draggable titlebar.
- Removed the assistant-created borderless `HUDWindow`, `WindowDragView`, and green/yellow/red controls.
- Removed the assistant-created `drawOffscreenIndicator`, pulse/fade state and 30 Hz redraw timer. No replacement arrow or guessed trigger condition remains in the HUD.
- Kept the map image's actual aspect-ratio constraint, calculated from its pixel dimensions when loaded. This retains the intended fix for top/bottom letterboxing without altering the native window frame.
- Preserved the existing zoom controls and map panning.

### Source and launcher

- Restored Swift source commit: `03be413afdcdaac9e499dd6ac7f3997776bc5d8c`.
- The launcher is updated in the following commit to fetch exactly that Swift/C/helper source revision and to reject the borderless chrome or improvised off-screen indicator if they reappear.

### Off-screen game behavior: analysis boundary

- Previous asset evidence still confirms a hidden-by-default `Panel_Arrow` under `UMG_MiniMap_Pointer`, using the separate assets `bg_map_prompt_06` and `Img_BigMap_Select_1`, with `Track_In`, `Track_Out` and `Map_Loop` animation assets.
- That evidence does not reveal the Blueprint execution branch which computes the off-screen direction, decides when to show `Panel_Arrow`, rotates its children, or starts/stops the animations.
- The previous HUD edge pointer was an assistant-created approximation and is now removed. Do not recreate or substitute it. The next implementation requires tracing the actual Blueprint graph/function logic and using the exact game widget textures and animation bindings.
- No claim is made that the in-game condition or direction math has been fully recovered yet.

### Verification boundary

- GitHub read-back confirms the native titled window, absence of custom window classes and assistant-created edge indicator, preservation of dynamic map aspect, zoom and panning.
- The user's Mac AppKit build and actual window movement have not yet been rerun. The launcher in the next commit is the correct one to download for the Mac-side test.


## 47. Integrate native titlebar into one continuous Terminal-style window — 2026-12-19

### User feedback and reference

The user's requested correction is preserved verbatim at:
`archive/reports/probes/SilverPalaceHUD_Unified_Titlebar_Gap_Feedback_20261219.txt`.
The user supplied a Terminal screenshot as a visual reference and explicitly wants the native close/minimize/title controls to remain, but without a gap or second rounded rectangle around the map content.

### Root cause

The native `NSWindow` titlebar was in the standard separated titlebar layout, while the content view was a second `NSVisualEffectView` with its own `cornerRadius = 10` and clipping. The map view also had its own rounded corners. This produced a titlebar shell plus a distinct rounded content card with a visible gap, unlike Terminal's continuous window background.

### Change

- Kept the standard native `NSWindow` style mask, close/minimize/zoom controls, title text, and native draggable titlebar.
- Added `.fullSizeContentView`, `titlebarAppearsTransparent = true`, `titleVisibility = .visible`, `titlebarSeparatorStyle = .none`, and `toolbarStyle = .unified` so content and titlebar share one visual surface.
- Removed the content `NSVisualEffectView`'s independent corner radius and masks-to-bounds. The outer native window frame now owns the rounded silhouette.
- Removed the map view's independent corner radius, leaving rectangular map edges inside the single window.
- Offset the map/footer stack by the actual titlebar inset (`panel.frame.height - panel.contentLayoutRect.maxY`) so content starts below system controls and title text instead of overlapping them.
- Left player marker, map zoom, and left-button panning unchanged. No improvised off-screen indicator code was introduced.

### Source and launcher

- Swift source commit: `dc56bb9d75fc46f17b52c5191deaa7f14aff8b77`.
- Launcher commit: `86bd286b8d69db0d138c308896454c8ba21ce1f3`.
- Launcher checks unified-titlebar options, full-size content, actual content inset, and absence of custom controls or nested rounded-card styling before compiling.

### Validation boundary

- GitHub read-back and repository root/tree checks follow the final commit.
- AppKit rendering still needs the Mac-side runtime test; the Terminal-like continuity is the intended outcome but must be verified on screen.


## 48. Fix vertical resize lock and empty space above map — 2026-12-19

### User feedback preserved

Exact user feedback is saved at:
`archive/reports/probes/SilverPalaceHUD_Vertical_Resize_Failure_Feedback_20261219.txt`.
The screenshot shows a very tall window with the map image relegated to the lower portion and a huge empty dark region above it. The user explicitly reports being unable to reduce the window height.

### Root cause

Two layout choices contributed:
- The map view had a required height constraint derived directly from its width and the source image aspect ratio. This forced the window's vertical dimension to follow its width and prevented independent vertical resizing.
- The map and footer were arranged in a vertical `NSStackView` pinned between top and bottom. Its fill distribution could leave surplus vertical space in the stack instead of keeping the map view directly attached to the available content area.

### Change

Updated `archive/source/hud/SilverPalaceHUD.swift`:
- Removed the width-derived fixed map-view height constraint entirely.
- Replaced the outer vertical stack with explicit anchors: map view starts below the native titlebar inset, stretches to the footer, and footer remains pinned to the bottom.
- Kept the horizontal footer stack and its controls.
- Kept the actual image aspect ratio for initial window sizing only; it no longer constrains resizing after launch.
- Reduced the minimum window size to 360×220 points, independent of the window's width. This permits pulling the bottom edge upward.
- The map image continues to use aspect-fit drawing within whatever map-view rectangle remains, preserving the full map without distortion or cropping.

### Launcher

The launcher is pinned to source commit `61be3759913c9b130f63343910246b7437d8d5c2` and verifies:
- direct map-to-footer and footer-to-window anchors;
- independent 360×220 minimum size;
- initial image-ratio sizing;
- absence of the old map-width-to-map-height constraint.

Launcher commit: `d59cb771ffb37454d24fbcd55e30a4e59003bb53`.

### Verification boundary

- Source and launcher changes are committed and must be read back with full tree/root/j.txt checks.
- AppKit runtime has not been run on the Mac. The expected behavior is: the map starts in a compact aspect-fit window; dragging the bottom resize edge upward reduces window height independently of width; the image scales to fit the smaller map area; the footer stays visible.

## 49. Correct vertical resize constraints and titlebar content guide — 2026-12-19

### User feedback preserved

Exact feedback is saved at:
`archive/reports/probes/SilverPalaceHUD_Vertical_Resize_Second_Correction_Feedback_20261219.txt`.
The preceding screenshot shows a very tall HUD with a compact map rendered in the lower part and a large empty area above. User reiterated that the window cannot be reduced vertically and rejected further speculative diagnosis.

### Further diagnosis

The prior attempted correction removed the map's width-derived height constraint, but it retained two weak points:
- It computed titlebar padding manually from `panel.frame.height - panel.contentLayoutRect.maxY` once during window construction instead of anchoring to AppKit's live `contentLayoutGuide`.
- It only changed `minSize`. AppKit exposes a separate `contentMinSize`, and Apple's documentation states that `contentMinSize` takes precedence over `minSize`. No explicit content minimum had been set.

References:
- Apple NSWindow.contentMinSize: https://developer.apple.com/documentation/appkit/nswindow/contentminsize — content minimum is enforced during user resizing and has precedence over minSize.
- Apple NSWindow.contentLayoutRect: https://developer.apple.com/documentation/appkit/nswindow/contentlayoutrect — the unobscured content region in window coordinates.
- Apple NSWindow.StyleMask.fullSizeContentView: https://developer.apple.com/documentation/appkit/nswindow/stylemask-swift.struct/fullsizecontentview — full-size content extends under titlebar; use contentLayoutRect/contentLayoutGuide for proper layout.

### Change

Updated `archive/source/hud/SilverPalaceHUD.swift`:
- Map's top edge is now anchored to `panel.contentLayoutGuide.topAnchor` rather than a manually calculated one-time inset. This is AppKit's own guide for the area not covered by the titlebar/toolbar.
- Set both `panel.minSize = 360×200` (frame size) and `panel.contentMinSize = 360×160` (content-view size). This explicitly permits a short vertical content area, instead of relying on minSize alone.
- Map remains pinned directly above the footer; footer remains pinned to the bottom.
- No width-to-height map constraint was reintroduced. No custom titlebar or improvised off-screen arrow is present.

### Launcher

Launcher commit: `e191e1f6528191ee6fd2d6418e754d8b6b85e135`.
- Launcher pins to immutable Swift source revision `d4c11d741438a828341aa516e5a4897870c07fae`.
- It checks the explicit content minimum, contentLayoutGuide top anchor, direct map/footer anchors and rejects the old manual titlebarInset.

### Verification boundary

- Source and launcher changes are committed. Raw feedback is preserved. Final read-back and full tree/root/j.txt verification must complete before calling this done.
- AppKit runtime is not available in this session. This change addresses the actual `contentMinSize` precedence and uses the documented contentLayoutGuide, but the Mac build and vertical drag-resize must still be exercised before claiming success.

## 50. Fix Swift import type for NSWindow.contentLayoutGuide — 2026-12-19

### User build result preserved

The exact terminal output is stored at:
`archive/reports/probes/SilverPalaceHUD_Compile_Error_contentLayoutGuide_20261219.txt`.
The user's build downloaded sources successfully and stopped at Swift compilation, before building/running the native reader or opening the HUD.

### Root cause

AppKit declares `NSWindow.contentLayoutGuide` as nullable Objective-C `id`; Swift imports it as `Any?`, not statically as `NSLayoutGuide`. Therefore `panel.contentLayoutGuide.topAnchor` does not compile. Apple documentation exposes the imported type as `Any?` and describes it as the Auto Layout guide. A Swift bridge cast is required before accessing anchors.

References:
- Apple NSWindow.contentLayoutGuide: https://developer.apple.com/documentation/appkit/nswindow/contentlayoutguide — imported Swift property type is `Any?`.
- Apple NSWindow fullSizeContentView: https://developer.apple.com/documentation/appkit/nswindow/stylemask-swift.struct/fullsizecontentview — use contentLayoutRect/contentLayoutGuide for content below the titlebar.
- Example cast pattern: https://stackoverflow.com/questions/75751012/how-to-stop-content-starch-to-under-title-bar-in-making-a-nswindow — `window.contentLayoutGuide as? NSLayoutGuide`.

### Correction

Updated `archive/source/hud/SilverPalaceHUD.swift`:
- Safely bridge-cast `panel.contentLayoutGuide as? NSLayoutGuide` in `buildPanel()`.
- Fail immediately with a clear message if AppKit does not provide the guide.
- Anchor the map top to the typed local guide's `topAnchor`.
- Keep current `contentMinSize`, direct map/footer anchors, and independent vertical resizing configuration unchanged.

Launcher update:
- Launcher commit `cedf35bc40a22ddacd3a39b91a5b3300f24daa54` pins the updated Swift source `7befd1c6d7b1d6de90f4fd64b279e4434d4ada6c`.
- It checks for the cast and the typed `contentLayoutGuide.topAnchor` expression before invoking `swiftc`.

### Verification boundary

- GitHub source update, launcher pin, and raw terminal report are committed.
- Target Mac AppKit compilation has not yet been rerun. The compile-time `Any?` member-access error is addressed by the explicit bridge cast, but do not claim a successful build until the user runs the updated launcher.

## 51. User-run BigMap rectangle-indicator native trace preserved — 2026-12-19

### Raw IDA result

- The user's complete IDA output is preserved at archive/reports/ida/SilverPalace_BigMap_CalcRectIndicator_Trace.txt.
- Probe: archive/source/tools/map_asset_inventory/chest_probe/ida_bigmap_calc_rect_indicator_trace.py, run in the existing SilverPalaceClient IDA database.
- The report confirms ImageBase 0x100000000 and explicitly identifies this as read-only: no renames, IDB writes, patches, process attachment, live-memory reads, or game writes.
- USPMapSystem_CalcRectIndicator was already named and commented in the persistent IDB. This run made no IDA naming changes; the cumulative rename manifest is unchanged.

### Confirmed native calculation

- The exact Lua registration is CalcRectIndicator → USPMapSystem_CalcRectIndicator at 0x1073FB0D8, registered by USPMapSystem_RegisterLuaType.
- The call-contract recorded in the trace is mapX,mapY,centerX,centerY,widgetWidth,widgetHeight,RectLengthRatio,RectWidthRatio → bInRect,targetX,targetY,targetAngle.
- The native body calculates the rectangle half-extents as widgetWidth * RectLengthRatio / 2 and widgetHeight * RectWidthRatio / 2, then tests whether the input map point is inside the resulting center-based rectangle.
- If the point is inside, it sets bInRect=1, leaves the target coordinates at the input map point, and sets the angle output to zero.
- If the point is outside, it takes the ray from the rectangle center toward the map point, finds the first intersection with the rectangle boundary using the minimum valid X/Y edge parameter, writes that intersection as targetX,targetY, and sets bInRect=0.
- The off-screen angle is returned from sub_100FAE7B4() multiplied by 57.296 (radians-to-degrees conversion). The helper's exact semantic identity and angle convention are not established by this report and must not be guessed or renamed yet.
- USPMapStatus_PosWorldToMap is the already-named world-to-map conversion used upstream; USPMapStatus_GetCurMapFrameSize supplies the map-frame dimensions. Both existing IDA names/comments are reused.

### Next investigation

1. Trace the full body and argument setup of the sole direct caller sub_10615A338 to verify the Lua/native parameter order and where the BigMap widget dimensions and RectLengthRatio / RectWidthRatio values originate.
2. Inspect sub_100FAE7B4 and its call ABI to establish the exact angle formula, axis convention, and sign before applying it to the external HUD.
3. Follow the BigMap-specific Lua/Blueprint caller to determine how bInRect, targetX, targetY, and targetAngle control the actual on-screen indicator, including its visibility and original sprite/rotation. Do not substitute MiniMap-only evidence or invent an arrow asset.

### Validation boundary

- This native function establishes the rectangle clipping/intersection calculation and the returned angle conversion, but does not by itself identify the BigMap widget's visual sprite or display branch.
- No new IDA function name was supported by this report beyond names already present in the persistent database. The next probe should carry only genuinely new naming deltas, if the next bodies prove any new function roles.



## 52. Incremental BigMap caller and angle-helper probe prepared — 2026-12-19

### New probe

- Script: `archive/source/tools/map_asset_inventory/chest_probe/ida_bigmap_rect_indicator_caller_angle_probe.py`
- Commit: `fe9481e13572dc98c7ff537f8183bfb06b745027`
- Output: `/tmp/SilverPalace_BigMap_RectIndicator_Caller_Angle_Probe.txt`
- Run method: IDA Pro → File → Script file…
- This is a new incremental probe, not a rerun of the prior CalcRectIndicator trace or the tile-placement trace.

### Exact evidence sought

1. `sub_10615A338`, the sole direct caller of `USPMapSystem_CalcRectIndicator` at `0x1073FB0D8`: full body, argument setup, direct call context, register/stack values, callers, callees, and Hex-Rays pseudocode. This should establish where map coordinates, center, widget dimensions, and rectangle ratios come from.
2. `sub_100FAE7B4`, the angle helper called by the native indicator function: full body, ABI/type, callers/callees, and Hex-Rays pseudocode. This should establish its exact formula and angle axis/sign convention.
3. `USPMapSystem_CalcRectIndicator`: exact callsite to the angle helper and returned angle handling.
4. Related strings/Xrefs for BigMap, pointer/arrow, rectangle ratios, and map-widget geometry terms.

### Safety and naming boundary

- Read-only evidence collection. No IDA names/comments are changed, no full rename manifest is replayed, and no executable/process/game memory is touched.
- Reuse the already verified persistent IDA names. If a new function role becomes supported after examining the output, apply only that function's small naming delta in the next appropriate script and update the cumulative recovery manifest only after IDA verification.
- The probe has been committed and read back from GitHub, but **has not yet been run in the user's active IDA database**. No new function behavior is claimed from the script's existence alone.

### Next step

Run the new script in the existing SilverPalaceClient IDA database through File → Script file…, then provide the generated report. Analyze the caller/helper evidence before proceeding to the BigMap-specific Lua/Blueprint indicator presentation path. Do not substitute MiniMap-only behavior or guess the original sprite.


### Incremental IDA naming delta added after review of the saved native trace

- The probe was updated at commit `c57f4eaaa452074fce5bd475287dea735fd21060` (current source blob `0447838cc376faa369e50e2ac1db4e442f0bccf8`).
- It now attempts exactly one guarded hypothesis rename: `0x100FAE7B4` → `HYP_CalcRectIndicator_ComputeAngleRadians`.
- Evidence: the existing native trace shows the helper's returned scalar multiplied by approximately 57.296 before being written to the `TargetAngle` output of `USPMapSystem_CalcRectIndicator`. This supports a radians-valued angle-helper hypothesis.
- The function's internal formula, input axes, rotation sign, and zero reference are still unverified. Therefore the name retains the `HYP_` prefix and the function comment records these limitations.
- The script preserves any existing non-generic analyst name. It writes the hypothesis name/comment only if the name is generic or is an existing assistant-owned `HYP_` entry; it verifies the final name/comment and reports counts.
- `sub_10615A338` remains unnamed until the new body/callsite trace establishes its concrete role.
- The cumulative `ida_function_rename_manifest.json` is intentionally unchanged. Add this entry only after the user runs the probe and its output confirms that the IDB rename/comment was successfully applied and verified.


## 53. BigMap rectangle-indicator caller and angle-helper trace completed — 2026-12-19

### User-run IDA result
- The user ran `ida_bigmap_rect_indicator_caller_angle_probe.py` in the active `SilverPalaceClient` database.
- ImageBase: `0x100000000`.
- The incremental IDB operation succeeded: `0x100FAE7B4` was renamed to `HYP_CalcRectIndicator_ComputeAngleRadians`; its function comment was written and re-read successfully. Counts: RENAMED=1, VERIFIED=1, all error/collision/skip counts zero. This name is a hypothesis pending correction of its now-understood generic role.
- No executable instructions, process memory, or game memory were modified.

### Confirmed angle-helper behavior
- The helper at `0x100FAE7B4` takes its two float inputs in `S0` and `S1`; its body uses absolute magnitudes, evaluates a polynomial approximation of `atan(min(|S0|,|S1|)/max(|S0|,|S1|))), then applies quadrant and sign corrections.
- The result is equivalent to `atan2(S1, S0)` in radians (zero when S0 is positive and S1 is zero; signed quadrant handling is visible in the final conditional selects). It is therefore a generic fast atan2-style helper, not a BigMap-specific routine. It has 67 direct callers in this database.
- In `USPMapSystem_CalcRectIndicator`, the helper is called after setting `S1 = mapX - centerX` and `S0 = mapY - centerY`. Consequently the BigMap angle is equivalent to `atan2(mapX-centerX, mapY-centerY)`, multiplied by 57.296 to degrees. Its zero direction is +Y; positive angles turn toward +X. This is the native coordinate convention; the final visual rotation convention still needs comparison with the widget's render transform.
- The polynomial is an approximation, not a call to the platform `atan2f`.

### Caller interpretation and remaining work
- `0x10615A338` is the sole direct caller of `USPMapSystem_CalcRectIndicator`. Its body repeatedly extracts 12 arguments through the `sub_1013EE720` / `sub_1013EE74C` value-conversion paths, stages eight float arguments plus four output references, and forwards them to the native function.
- This is consistent with a Lua/native binding adapter or generated argument-marshalling thunk. The trace alone does not establish that it is the BigMap widget's `UpdatePointer` callback, so it remains unnamed; do not label it as a BigMap controller without additional evidence.
- The next investigation is the already identified BigMap Lua module `c_UMG_BigMap_Main.luac`: recover the `UpdatePointer` function's control flow and its call to `CalcRectIndicator`, then trace how `bInRect`, `targetX`, `targetY`, and `TargetAngle` drive `Panel_Arrow`, `Panel_Track`, visibility, and `SetRenderTransformAngle`. Continue to distinguish BigMap's controller logic from the reused `UMG_MiniMap_Pointer_C` child widget. No more native rectangle-calculation trace is needed.

### Report archive note
- The probe result was archived at `archive/reports/ida/SilverPalace_BigMap_RectIndicator_Caller_Angle_Probe.txt`.
- The repository transcript is an assistant transcription of the pasted output and has not been mechanically compared byte-for-byte with the user's original paste. Use the user's chat paste as authoritative where an exact textual discrepancy matters.


## 54. Focused BigMap Lua UpdatePointer decompile probe prepared — 2026-12-19

### Script
- Path: `archive/source/tools/map_asset_inventory/chest_probe/bigmap_updatepointer_lua_probe.py`
- Commit: `4cbc9d59660f80066fb6a531a44e373bea890eed`
- Blob: `ca6021e2267962406af7ee700dc3a64dc8e72f53`
- The script is for macOS Terminal, not IDA. It is not yet run on the user's Mac.
- The script downloads the already committed `archive/evidence/map_lua_priority.zip` at immutable repository commit `7b16588c67db7ec1efde43b91cdb93490939f145`, validates the archive's Git blob SHA-1, and extracts only `c_UMG_BigMap_Main.luac` using Python's standard `zipfile`.
- It validates the Lua 5.4 chunk signature, downloads the cross-platform `unluac-1.3.0.jar` release, verifies the published SHA-256 digest, and uses Java to produce both source-decompiled Lua (with source annotations) and bytecode disassembly.
- It does not use a custom ZIP parser, custom DEFLATE implementation, game process, live-memory access, binary patching, or IDA database writes.
- It saves the complete Lua and disassembly outputs under `/tmp/SilverPalace_BigMap_UpdatePointer_Lua_Probe/`, creates a focused report with excerpts surrounding `UpdatePointer`, `CalcRectIndicator`, `Panel_Arrow`, `Panel_Track`, `TargetAngle`, visibility and render-angle setters, and copies that report to the macOS clipboard.
- Required local prerequisite: Java 8 or newer on PATH. If unavailable, the script reports that explicitly and exits; it does not install software automatically.

### Next step
Run the script once from Terminal using the one-line download-and-run command supplied in chat. Then paste the report copied to the clipboard. Use the decompiled body and instruction listing to identify the exact BigMap branches and the function-prototype relationship around `UpdatePointer` / `CalcRectIndicator`. Do not repeat the native rectangle math, re-export the PAK, or use MiniMap-only behavior as a substitute.

### Verification boundary
- GitHub read-back confirms the script contents and pinned archive/decompiler digests.
- The script has not been run on the user's Mac, so no Lua function body, visibility branch, sprite selection, or angle application is claimed as confirmed yet.


## 55. BigMap Lua probe corrected to reuse the user's existing local module — 2026-12-20

### User-supplied local path
The user confirmed the extracted module already exists on their Mac at:
`~/SilverPalaceMapInventory/map_image_probe/map_lua_priority/ScriptRelease_PAK_SilverPalace_Content_ScriptBytecode_MOBILE_c_UMG_BigMap_Main.luac`

### Correction to section 54
- The previous section 54 script version unnecessarily downloaded `map_lua_priority.zip` and extracted a duplicate copy. That version was not run and is superseded by the updated script below.
- Updated `archive/source/tools/map_asset_inventory/chest_probe/bigmap_updatepointer_lua_probe.py` now reads the exact local file path above. It does not download the archive, access the game installation, or modify the input module.
- It verifies the local file's Lua 5.4 chunk signature and computes its SHA-256 for the report.
- It downloads only the small `unluac-1.3.0.jar` file (321,015 bytes) into the temporary output folder if a valid cached copy is not already present. The JAR is checked against the release SHA-256 `86995c422b9f03d181fac77e3ab23c72edc0a177fc723a4b585d59c183387a6e`.
- Decompilation and disassembly still require Java 8 or newer on PATH. The script checks this prerequisite before attempting to download the JAR.
- Script update commit: `3d81aa2f05df543f9fc18b499bf8f2bdcbdbff0f`.
- Script blob SHA: `c52a979e5becc7752b870d63b64d581604a1553b`.
- The script has not yet been run on the user's Mac. No Lua control-flow result is claimed.

### Next step
Run the updated script from the immutable commit URL in chat. The script should reuse the local module, download only the decompiler JAR if needed, create the decompiled source/disassembly/report under `/tmp/SilverPalace_BigMap_UpdatePointer_Lua_Probe/`, and copy the report to the clipboard. If it reports Java unavailable, stop there and resolve that prerequisite without repeating the module extraction.


## 56. BigMap UpdatePointer Lua trace completed — 2026-12-20

### User-run probe result and raw report
- The user ran `bigmap_updatepointer_lua_probe.py` against the already extracted local module:
  `/Users/denisrazuvaev/SilverPalaceMapInventory/map_image_probe/map_lua_priority/ScriptRelease_PAK_SilverPalace_Content_ScriptBytecode_MOBILE_c_UMG_BigMap_Main.luac`.
- The module is 74,335 bytes, Lua 5.4, SHA-256 `8296f4f57b26baeb675ad236417730d7db026b6b516031116a4b455175b52b81`.
- The report confirms the ZIP archive was **not downloaded**. The `unluac 1.3.0` JAR SHA-256 is `86995c422b9f03d181fac77e3ab23c72edc0a177fc723a4b585d59c183387a6e`; source decompilation and bytecode disassembly both exited with code 0.
- The raw full report was moved without rewriting or transcription from the temporary root upload `бябя.txt` to [`archive/reports/probes/SilverPalace_BigMap_UpdatePointer_Lua_Probe.txt`](../reports/probes/SilverPalace_BigMap_UpdatePointer_Lua_Probe.txt). It reuses the exact original Git blob `715005edb02aa9ec6077568d9be18b542a4020af`, preserving the full 282,365-byte/4,238-line report. No duplicate copy or assistant paraphrase replaces the raw report.

### Confirmed BigMap controller flow from the decompiled Lua
- `c_UMG_BigMap_Main:BigMapUpdate(DeltaTime)` checks `roleManager` and `MapConfig`, obtains `Transform = roleManager:GetCharacterTransform()`, stores `Transform.translation` as `RolePosition`, refreshes the map view/manager, and calls `UpdatePointer(RolePosition)`.
- Separately, the same update rotates the player-position marker `WidgetBP.Pointer.Pointer` to `RoleRotator.Yaw + 90`. This is the on-map player marker, not the off-screen edge arrow.
- `c_UMG_BigMap_Main:UpdatePointer(Position)` uses `tagWidget = self.WidgetBP.Pointer` and calls `self.MapView:CalcRectIndicator(Position.X, Position.Y)`, receiving `InEllipse, OffsetX, OffsetY, TargetAngle`.
- When `InEllipse` is true, it collapses `Panel_Arrow`, `Panel_Track`, and `Button_Track`.
- Otherwise, it makes `Panel_Arrow` and `Panel_Track` `SelfHitTestInvisible`, makes `Button_Track` `Visible`, positions the pointer widget via `USPUIFunctionLibrary.SetCanvasSlotPosition(tagWidget, OffsetX, OffsetY)`, and rotates `Panel_Track` via `USPUIFunctionLibrary.SetRenderTransformAngle(tagWidget.Panel_Track, TargetAngle - 90)`.
- The Lua local name `InEllipse` is just the decompiled/source variable name; the separately traced native `CalcRectIndicator` implementation computes intersection against a rectangle. Do not infer ellipse geometry from this local identifier.
- This establishes BigMap's real off-screen display branch and angle offset. It does **not** yet establish the exact texture used by the arrow or the parent/child hierarchy between `Panel_Track`, `Panel_Arrow`, and the image widgets.

### Next step
- Use the existing BigMap Blueprint export and the `UMG_MiniMap_Pointer_C` child export to verify widget hierarchy, image brush/texture, default visibility, and whether `Panel_Track` rotation carries the arrow artwork with it. Keep this as BigMap-specific evidence; do not import MiniMap-only behavior without matching the actual child/widget property data.
- Then compare the Blueprint brush orientation with the native `TargetAngle - 90` transform and implement that exact BigMap behavior in the existing HUD. No map reconstruction or live-memory work is required for this step.

### Safety and IDA status
- This Lua probe did not access IDA, attach to the game, inspect live memory, patch instructions, or modify the executable.
- No IDA names or comments were changed. Reuse the already verified native names and existing IDB state.


## 57. BigMap embedded Pointer widget and click behavior confirmed — 2026-12-20

### Exact BigMap-to-widget linkage
- The existing Blueprint table trace contains package `/Game/UI/Common/UIBP_P/CommonSubModule/SubModule_BigMap_2K/UMG_BigMap`. Its `Pointer` export is explicitly typed `UMG_MiniMap_Pointer_C` (the `Pointer` field/widget instance), so BigMap embeds this exact reusable pointer widget class.
- The already archived `SilverPalace_MiniMap_Offscreen_Indicator_Blueprint_Trace_20261219.md` records this class's hierarchy: `Panel_Arrow` is inside `Panel_Track`; `Img_Track_Arrow` uses `bg_map_prompt_06` (18.75 × 12.5), and `Img_Track_Arrow_1` uses `Img_BigMap_Select_1` (152 × 152).
- Combining that class linkage with the BigMap Lua branch in section 56 establishes that BigMap's rotated `Panel_Track` carries the nested arrow artwork with it. These are not merely unrelated MiniMap-only assets; they belong to the exact child class instantiated by BigMap.

### Click behavior confirmed in the same BigMap Lua module
- `OnInitialize` registers `self.WidgetBP.Pointer.Button_Track.OnClicked` to `self.PointerOnClick`; it also binds `BigMapSys.PlayerClickEvent` to the same callback.
- `PointerOnClick` calls `FocusPlayerIndoorFloor()`, clears `self.OverlapList`, and calls `MapTileMgr:MoveToCenterPos(RolePosition.X, RolePosition.Y, ViewSize, ViewPos, true)`. The visible off-screen button is therefore an interactive recenter action, not decorative artwork.

### Rotation and animation boundary
- The regular player-position marker is `Pointer.Pointer`, rotated independently to `RoleRotator.Yaw + 90`.
- The off-screen edge widget is positioned at `OffsetX, OffsetY`; its `Panel_Track` is rotated to `TargetAngle - 90`. The two rotations must not be conflated.
- The pointer class export lists `Track_In`/`Track_Out` (0.25 s) and `Map_Loop` (2 s) animations, but the inspected BigMap `UpdatePointer` body directly sets visibility and rotation and does not invoke those animations. Do not add their timing to the HUD as confirmed BigMap behavior without tracing an actual playback trigger.

### Next step
- Export and visually verify only the two actual source textures `bg_map_prompt_06` and `Img_BigMap_Select_1` from the existing local asset data, then stage them in the current HUD. Do not rerun the broad map export, re-export the Blueprint ZIP, or touch the already extracted Lua module.


## 58. Focused BigMap pointer texture exporter added — 2026-12-20

### Scope and implementation
- Added `--bigmap-pointer-textures-only` to `archive/source/tools/map_asset_inventory/chest_probe/MapWorldAssetsExport.cs`.
- This mode registers only three mounted sources: PlayCover global, the UI icon resource container, and PlayCover Extern. Extern remains mounted because the existing zero-GUID Default AES key must still be validated against the exact `pakchunk0-extern-iosclient.utoc`; it is not safe to skip or bypass that validation.
- Package selection is restricted to the exact paths `/UI/Common/Atlas/Icon/BigMap/bg_map_prompt_06.uasset` and `/UI/Common/Atlas/Icon/BigMap/Img_BigMap_Select_1.uasset`. It does not load other BigMap icons, sprites, map assets, JSON, or MiniMap packages.
- The mode checks each required item at three levels: matching package present, `Texture2D` object found, and a successful PNG export result associated with that texture name. It writes the report before returning a nonzero failure when either asset is incomplete.
- The existing default expanded export and `--minimap-marker-only` behavior are preserved. The two focused flags are mutually exclusive.

### Run on the user's Mac
- The focused output is isolated at `~/SilverPalaceMapInventory/map_image_probe/bigmap_pointer_textures/`; previous output folders are not overwritten.
- The helper reuses the already existing local CUE4Parse project and AES mapping file. It does not download the installed game assets or modify the game, live process, HUD, core, or local source containers.
- The source has not yet been built or run on the user's Mac. PNG presence and texture dimensions/formats remain unverified until the local run report is returned.

Run once from Terminal:

~~~bash
set -euo pipefail

cd ~/SilverPalaceMapInventory/chest_probe

REV="main"
OUT="$HOME/SilverPalaceMapInventory/map_image_probe/bigmap_pointer_textures"

curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/$REV/archive/source/tools/map_asset_inventory/chest_probe/MapWorldAssetsExport.cs" -o MapWorldAssetsExport.cs

dotnet run -v:q --project MapWorldAssetsExport.csproj -- /tmp/SilverPalace_AES_Key_All342.txt "$OUT" --bigmap-pointer-textures-only

pbcopy < "$OUT/MapWorldAssetsExport_Report.txt"
open "$OUT"
~~~

### Next step
Inspect the generated report and the two PNGs. If both exact packages resolve to Texture2D and export successfully, compare their appearance with the archived BigMap Blueprint brush sizes/hierarchy before wiring them into the existing HUD. Do not rerun the broad map export, MiniMap export, Lua probe, or Blueprint export.


## 59. Exact BigMap pointer textures exported successfully — 2026-12-20

### User-run export result
- The user's raw terminal report is preserved verbatim at [archive/reports/probes/SilverPalace_BigMap_Pointer_Texture_Export_Report_20261220.txt](../reports/probes/SilverPalace_BigMap_Pointer_Texture_Export_Report_20261220.txt).
- Exact package /Game/UI/Common/Atlas/Icon/BigMap/bg_map_prompt_06 was found in pakchunk1-loaduiicon-iosclient.utoc; it loaded as UTexture2D, 16 × 16, PF_ASTC_8x8, and exported successfully to PNG.
- Exact package /Game/UI/Common/Atlas/Icon/BigMap/Img_BigMap_Select_1 was found in PlayCover Extern; it loaded as UTexture2D, 116 × 116, PF_ASTC_8x8, and exported successfully to PNG.
- Export summary: two Texture2D objects, two successful PNG results, zero failed PNG exports, zero package-load errors; focused mode verification PASS.
- The PlayCover global VFS was registered but not mounted and had zero files. The two actual texture packages were nevertheless found in the mounted UI icon and Extern containers respectively; no conclusion depends on the global VFS.

### Interpretation of source quality
- Section 57 already ties the BigMap Pointer field to the exact child class UMG_MiniMap_Pointer_C, whose Img_Track_Arrow brush references bg_map_prompt_06 at 18.75 × 12.5 and whose Img_Track_Arrow_1 brush references Img_BigMap_Select_1 at 152 × 152.
- The actual cooked mobile textures are therefore smaller than their Blueprint brush dimensions: the arrow is enlarged from 16 × 16 to 18.75 × 12.5; the ring is enlarged from 116 × 116 to 152 × 152. This confirms the small resolutions are present in the shipped mobile asset data, rather than introduced by the PNG report or inferred from a screenshot.
- Both textures use ASTC 8×8. This is block-based lossy texture compression and can soften small/high-contrast details, especially on a 16 × 16 icon. The exported PNG is a decoded representation of the cooked texture; it does not recover the pre-compression source art.
- Do not automatically sharpen or upscale and call that the original. First inspect whether the blur is intrinsic to the cooked texture or whether a higher-resolution source/platform variant exists elsewhere. Any derived high-resolution HUD asset must be labelled as a derivative, not an original game texture.

### Next step
- Search existing local/repository inventories for alternate platform or source-resolution variants of these same two assets (including any non-ASTC source references or higher-resolution copies) without rerunning the broad map export. If no higher-resolution original exists, use the shipped textures as authoritative references and decide separately whether the HUD should use them at native-ish size or a carefully labelled upscaled derivative.
- No HUD files were modified in this step.


## 60. User correction: exported triangle does not match the live BigMap arrow silhouette — 2026-12-20

### Verbatim user observation
- Preserved at [archive/reports/probes/SilverPalace_BigMap_Pointer_Texture_Visual_Correction_20261220.txt](../reports/probes/SilverPalace_BigMap_Pointer_Texture_Visual_Correction_20261220.txt).
- The user confirms that `Img_BigMap_Select_1.png` visually matches the ring seen in-game.
- The user says `bg_map_prompt_06.png` does **not** match the in-game arrow silhouette: the exported texture is a plain triangle, while the in-game triangle has a small notch cut from one edge.

### Correction to previous conclusion
- The Blueprint evidence proves that an image widget named `Img_Track_Arrow` references the texture asset `bg_map_prompt_06` and that the BigMap embeds a `UMG_MiniMap_Pointer_C` child widget. It does not prove that the rendered gameplay silhouette is produced solely by this raw texture without material, clipping, layering, or a variant-specific brush/material effect.
- Withdraw the claim that `bg_map_prompt_06` alone explains the visible in-game arrow. Keep `Img_BigMap_Select_1` as visually confirmed by the user; treat the arrow's final rendered asset/composition as unresolved.
- The archived Blueprint table trace contains distinct regular and 2K `UMG_MiniMap_Pointer` packages. BigMap's embedded child is from the BigMap 2K hierarchy. Inspect the 2K pointer widget's exact image brush/material references and child layering first; do not assume the standard MiniMap trace fully describes the BigMap instance.

### Next investigation
- Trace the 2K `UMG_MiniMap_Pointer_C` widget's `Img_Track_Arrow` brush, its material/resource references, and the complete `Panel_Arrow` child order.
- Compare other image layers inside `Panel_Track` and `Panel_Arrow`, including `Img_Select`, `Img_Select_1`, `Img_Track`, `Img_Track_1`, and any masks/overlays. Determine whether the small notch is a second shape layered over the plain triangle or part of a different resource.
- If the 2K widget data does not expose a direct texture/material explanation, perform a narrowly filtered export of only the relevant widget package and referenced texture/material assets. No HUD modification until the visible silhouette is accounted for.

## 61. BigMap 2K Pointer package has additional image layers — 2026-12-20

### Exact 2K package export inventory
- The archived Blueprint trace's 2K package block at lines 121334–121420 identifies `/Game/UI/Common/UIBP_P/MainModule_BigWorld/SM_BW_SmallMap_2K/UMG_MiniMap_Pointer` with 92 exports.
- Its exported widget objects include `Panel_Arrow`, `Panel_Select`, `Panel_Track`, `Pointer`, `view`, `Img_Select`, `Img_Select_1`, `Img_Track`, `Img_Track_1`, `Img_Track_2`, `Img_Track_3`, `Img_Track_Arrow`, `point`, and `Radius`.
- This exact 2K package is the variant linked to BigMap's embedded `Pointer` widget. It is not identical to the separate regular `/SM_BW_SmallMap/UMG_MiniMap_Pointer` package, whose export inventory differs and includes `Img_Track_Arrow_1`.
- Therefore the previous MiniMap note that grouped `Img_Track_Arrow` and `Img_Track_Arrow_1` should not be used as a complete description of BigMap's 2K pointer hierarchy. The user's observation that the ring asset looks correct remains useful, but the precise 2K image-to-layer mapping still needs to be read from its object JSON.

### Next step — reuse existing JSON files, no new export
- The previous `MapUIParameterAssetTrace` already wrote each 2K widget object's JSON into:
  `~/SilverPalaceMapInventory/map_image_probe/map_ui_parameter_trace_20261219_122601/WidgetJSON/`
- Inspect the existing JSON for `Panel_Arrow`, `Panel_Select`, `Panel_Track`, `Pointer`, `Img_Select`, `Img_Select_1`, `Img_Track`, `Img_Track_1`, `Img_Track_2`, `Img_Track_3`, `Img_Track_Arrow`, `point`, `Radius`, and `WidgetTree`.
- These files expose the brush's `ResourceObject`/material, draw type, brush size, visibility, and layer nesting. Reuse them rather than running the full 18-source Blueprint/JSON export again.
- Only if those JSONs show a missing referenced texture/material should a new package export be prepared, restricted to those exact references. Do not edit the HUD until the notch is accounted for.

## 62. User-supplied BigMap 2K Pointer object JSON inspected — 2026-12-20

### Raw source preservation
- The user's complete pasted JSON/object dump is saved verbatim at [archive/reports/probes/SilverPalace_BigMap_2K_Pointer_Widget_JSON_Trace_20261220.txt](../reports/probes/SilverPalace_BigMap_2K_Pointer_Widget_JSON_Trace_20261220.txt).
- It contains WidgetTree, Panel_Arrow, Panel_Select, Panel_Track, Pointer, all relevant Image objects, the generated class, its default object, and the Map_Loop sequence.

### Confirmed 2K widget relationships and brush resources
- WidgetTree root is CanvasPanel_34. Panel_Track is a child of CanvasPanel_34 (slot_2) and is HitTestInvisible by default. Panel_Arrow is a child of Panel_Track (slot_1), with a single child slot holding Img_Track_Arrow.
- Img_Track_Arrow has a plain FullColor brush referencing Texture2D bg_map_prompt_06 at 18.75 × 12.5. No material is specified on that brush in this JSON.
- Panel_Track contains several other image widgets: Img_Track references bg_map_prompt_01 at 150 × 150 and is Collapsed; Img_Track_1 and Img_Track_3 both reference MI_UIFX_Ring_28 at 90 × 90 with tint #EAD381 and RenderOpacity 0.0; Img_Track_2 references bg_map_prompt_04 at 110 × 110 and has no explicit Collapsed/Hidden visibility in the supplied object JSON.
- This makes bg_map_prompt_04 a concrete extra candidate to inspect, but its contribution to the notched arrow silhouette is NOT established. We need the slot offsets/ZOrder and the rendered texture itself before assigning that role.
- Panel_Select is Collapsed by default. Its children are Img_Select → bg_map_choose_01 (140 × 140) and Img_Select_1 → bg_map_choose_02 (125 × 125); neither is the ring asset the user identified in the separate offscreen pointer visual check.
- The separate Pointer canvas holds point → img_map_zhizhen (66 × 78) and a Radius layer referencing img_map_zhishi (125 × 125, Collapsed). These belong to the separate player/point layer, not automatically to Panel_Track's edge arrow.
- The Map_Loop animation's possession list and tracks target Img_Track_1, Img_Track_3, and Img_Track_2. It does not bind Img_Track_Arrow in the supplied sequence. Do not infer this animation creates the arrow notch.

### Corrected asset interpretation
- The user confirms Img_BigMap_Select_1.png matches the in-game ring. The 2K JSON supplied here instead maps Img_Select_1 to bg_map_choose_02; the earlier regular MiniMap variant's Img_Track_Arrow_1 mapping must not be used to identify BigMap's ring layer.
- The user reports that bg_map_prompt_06.png is a plain triangle and does not match the in-game notched triangle. The 2K widget JSON still points Img_Track_Arrow to that resource, so the mismatch remains unresolved. It may involve another layer/resource, per-slot geometry/clipping, or a variant/cooked presentation difference; no one explanation is confirmed yet.

### Next narrow evidence request
- Reuse the already exported 2K CanvasPanelSlot JSON objects for Panel_Track slots 0, 1, 2, 3, 5 and Panel_Arrow slot 0. Read their ZOrder, offsets, anchors, alignment and size to recover exact overlap order/position.
- Export only the referenced bg_map_prompt_04 Texture2D from its actual mounted source and compare it visually with the user's observed notched arrow. Do not re-export the broad widget set, rerun the previous 18-source scan, or modify the HUD until the notch is explained.


## 63. BigMap 2K Pointer CanvasPanelSlot layout trace — 2026-12-20

### Raw source preservation
- The user's six pasted CanvasPanelSlot JSON objects are preserved verbatim at [archive/reports/probes/SilverPalace_BigMap_2K_Pointer_CanvasPanelSlot_Trace_20261220.txt](../reports/probes/SilverPalace_BigMap_2K_Pointer_CanvasPanelSlot_Trace_20261220.txt).

### Confirmed geometry from the supplied records
- `CanvasPanelSlot_3` belongs to `Panel_Track` and contains `Img_Track_2` (the `bg_map_prompt_04` layer). Its anchors are stretched from the default minimum (0,0) to maximum (1,1); offsets are Left=-4, Top=-4, Right=-5, Bottom=-5. This places the image across essentially the full `Panel_Track` area with a small overscan, rather than as a small locally positioned arrow overlay.
- `CanvasPanelSlot_5` also belongs to `Panel_Track` and contains `Img_Track_3`. It is likewise stretched across the parent, with zero offsets. Neither supplied Panel_Track slot record specifies a ZOrder, so their relative render order is not established by these two objects alone.
- `CanvasPanelSlot_0`, `CanvasPanelSlot_1`, and `CanvasPanelSlot_2` in this paste belong to the separate `view` / `Pointer` subtree: Radius is inside view; point and view are children of Pointer. They are not the Panel_Track slots that were expected from the WidgetTree slot array.
- `CanvasPanelSlot_4` is the root `CanvasPanel_34` slot for the separate `Pointer` subtree. It is centered, 62.5 × 62.5, and explicitly has ZOrder=1. It is not the Panel_Track edge-arrow placement slot.
- These objects describe the player-marker/Pointer subtree separately from the edge tracking overlay. They do not identify the missing notch in the rendered arrow.

### Export filename collision confirmed
- Inspection of `archive/source/tools/map_asset_inventory/chest_probe/MapUIParameterAssetTrace.cs` confirms object JSON files are written using only `package.Name + "_" + export.Name` (the filename is generated at the export loop around line 285). The filename omits the object's Outer/ObjectPath.
- CanvasPanelSlot names are therefore not sufficient identifiers when the same export name occurs under different parent objects. A later same-named export can overwrite an earlier JSON file. The supplied records prove this ambiguity: slot names 0–2 are under Pointer/view, while the WidgetTree's Panel_Track/root references concern different slot objects.
- Do not infer missing Panel_Track or Panel_Arrow slot properties from the six filenames or from the slot name alone. Match each slot by its full object path and `Outer.ObjectPath`.

### Current conclusion and next probe
- The Panel_Track's `Img_Track_2` and `Img_Track_3` layers span the whole Panel_Track region. This makes their textures relevant to the overall overlay, but does not prove either one creates the triangle's notch.
- The arrow notch remains unresolved. The exact layout for the Panel_Track-to-CanvasPanel_34 slot, Panel_Arrow's slot inside Panel_Track, and Img_Track_Arrow's slot inside Panel_Arrow is still missing.
- Next probe must enumerate every CanvasPanelSlot export in the exact 2K pointer package into one collision-free report. Each entry must carry its export index, full object path, Outer.ObjectPath, Content.ObjectPath, anchors, offsets, alignment, auto-size, and ZOrder. Do not write files by export name alone and do not rerun the previous broad scan merely to recover these fields.
- After the unique slot mapping is recovered, inspect/export only `bg_map_prompt_04` if its PNG is not already present locally. Keep the HUD unchanged until the rendered silhouette is accounted for.


## 64. Focused collision-free BigMap 2K CanvasPanelSlot probe added — 2026-12-20

### Source change
- Added `--bigmap-pointer-slots-only` to [MapUIParameterAssetTrace.cs](../source/tools/map_asset_inventory/chest_probe/MapUIParameterAssetTrace.cs).
- In this mode, the provider registers only `pakchunk0-extern-iosclient.utoc` from PlayCover. It still validates the embedded zero-GUID Default AES key against that exact Extern UTOC and mounts it before reading the widget.
- It selects exactly one package whose file path ends with `/UIBP_P/MainModule_BigWorld/SM_BW_SmallMap_2K/UMG_MiniMap_Pointer.uasset`. If zero or multiple matches are found, it stops and prints candidate paths instead of guessing.
- It loads only that package and serializes every `CanvasPanelSlot` export into one report. Each section includes the zero-based `GetExports()` enumeration index, export name/class, `Outer.ObjectPath`, `Properties.Parent.ObjectPath`, `Properties.Content.ObjectPath`, and the complete object JSON (including LayoutData, offsets, anchors, alignment, auto-size and ZOrder when present).
- The mode writes `BigMapPointer_CanvasPanelSlot_Trace.txt` to the requested output directory and copies it to the clipboard when `/usr/bin/pbcopy` is available.
- The previous default execution path is kept in the `else` branch with its original 18-source registration and existing TableData/widget scanning. The new flag returns before the TableData scan and regular widget-package loop, so it avoids both broad scans and the old filename collision pattern.

### Verification status
- The source was read back from `main`; the flag has exactly one declaration, its true branch registers only Extern, the exact 2K package suffix is present, and all four identity fields (export index, Outer path, Parent path, Content path) are emitted.
- The latest recursive tree check was complete (173 entries, not truncated); root remains exactly `archive/` and `j.txt`; the `j.txt` blob SHA remains `59543ab61e427998ea6c7c80a2a90d4d8617a319`.
- This environment did not run the CUE4Parse project against the user's local PlayCover files and did not verify a macOS build. The new mode's execution result remains pending the user's local run; do not describe the trace as generated yet.

### Run the focused probe on the user's Mac
```bash
set -euo pipefail

cd ~/SilverPalaceMapInventory/chest_probe

curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/archive/source/tools/map_asset_inventory/chest_probe/MapUIParameterAssetTrace.cs" -o MapUIParameterAssetTrace.cs

OUT="$HOME/SilverPalaceMapInventory/map_image_probe/bigmap_pointer_slots_only_20261220"

dotnet run -v:q --project MapUIParameterAssetTrace.csproj -- /tmp/SilverPalace_AES_Key_All342.txt "$OUT" --bigmap-pointer-slots-only

open "$OUT"
```

- Expected output file: `$OUT/BigMapPointer_CanvasPanelSlot_Trace.txt`. The user should paste its complete contents; preserve it verbatim in a new report and then identify the exact three slots for `Panel_Track`, `Panel_Arrow`, and `Img_Track_Arrow`.
- No HUD edits, texture exports, asset changes, or live-game access are part of this probe.


## 65. BigMap 2K Pointer slot probe compile error corrected — 2026-12-20

### User-run failure preserved
- The user's two terminal outputs are archived verbatim and separately at [Run 1](../reports/probes/SilverPalace_BigMap_Pointer_Slots_Probe_Build_Error_20261220_Run1.log) and [Run 2](../reports/probes/SilverPalace_BigMap_Pointer_Slots_Probe_Build_Error_20261220_Run2.log).
- The source download completed (26,104 bytes), but C# compilation failed before the program executed. The three diagnostics point to calls to `JToken.Value<string>()` at source lines 164–166; the installed Newtonsoft.Json API exposes `JToken.Value<T>(object key)` here and requires an argument. No package load or slot trace happened during this attempt.

### Correction
- Replaced all three expressions:
  - `objectJson.SelectToken("Outer.ObjectPath")?.Value<string>()`
  - `objectJson.SelectToken("Properties.Parent.ObjectPath")?.Value<string>()`
  - `objectJson.SelectToken("Properties.Content.ObjectPath")?.Value<string>()`
- with `?.ToString()`, which uses the parameterless `JToken.ToString()` instance method and preserves the existing `(missing)` fallback.
- The corrected source was read back from `main`; it contains zero remaining `SelectToken(... )?.Value<string>()` calls and exactly the three intended `SelectToken(... )?.ToString()` expressions.
- Compilation and execution have not yet been verified on the user's Mac. Do not mark the probe as passed until a complete terminal run reaches the success message and the report file exists.

### Rerun after the correction
```bash
set -euo pipefail

cd ~/SilverPalaceMapInventory/chest_probe

curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/archive/source/tools/map_asset_inventory/chest_probe/MapUIParameterAssetTrace.cs" -o MapUIParameterAssetTrace.cs

OUT="$HOME/SilverPalaceMapInventory/map_image_probe/bigmap_pointer_slots_only_20261220"

dotnet run -v:q --project MapUIParameterAssetTrace.csproj -- /tmp/SilverPalace_AES_Key_All342.txt "$OUT" --bigmap-pointer-slots-only

open "$OUT"
```

- Expected output remains `$OUT/BigMapPointer_CanvasPanelSlot_Trace.txt`. Preserve the next complete output as a distinct artifact; do not overwrite the original failed-run report.
- No HUD changes, texture exports, asset modifications, or live-game access were made in this correction.


## 66. Duplicate build-error logs archived; latest main source rechecked — 2026-12-20

- The two user-pasted terminal logs are preserved separately and byte-for-byte in:
  - `archive/reports/probes/SilverPalace_BigMap_Pointer_Slots_Probe_Build_Error_20261220_Run1.log`
  - `archive/reports/probes/SilverPalace_BigMap_Pointer_Slots_Probe_Build_Error_20261220_Run2.log`
- Both logs show the same three CS7036 errors and both stop during compilation. Neither run executed the probe or generated the slot trace.
- Re-read the current `main` source `archive/source/tools/map_asset_inventory/chest_probe/MapUIParameterAssetTrace.cs` (blob `e53d5f955cea3d5ad355dfcbbae0f444168d9d0d`, 26089 characters). Lines 164–166 now use `JToken.ToString()` for Outer, Parent, and Content paths. The file has exactly three `SelectToken(...)` path lookups and no `?.Value<string>()` calls.
- This is consistent with the earlier correction recorded in section 65. The two pasted diagnostics therefore correspond to the pre-correction source state or a local compile input that did not contain the current source; the exact reason is not established from the terminal output alone.
- No further source edit was necessary in this step. Do not claim a successful build: compilation against the user's local CUE4Parse project and assets is still unverified.
- For the next local run, refresh the source, print lines 164–166, verify that the obsolete `Value<string>()` call is absent, clean the project, and only then execute `--bigmap-pointer-slots-only`. Do not repeat the broad UI scan or modify the HUD.


## 67. Mutable raw main download returned stale source; immutable commit URL prepared — 2026-12-20

### User evidence
- The latest terminal output is preserved verbatim at `archive/reports/probes/SilverPalace_BigMap_Pointer_Slots_Probe_Stale_Raw_Main_Download_20261220.log`.
- The download from the mutable `raw.githubusercontent.com/.../main/...` URL completed, but `sed -n '164,166p'` showed the old `JToken.Value<string>()` expressions. The pre-build guard correctly stopped execution; `dotnet clean` and `dotnet run` were not reached. The shell's `shell_session_save` message happened during session exit and is unrelated to C# compilation.

### Reconciliation and source revision
- The GitHub file API returned blob `51fbd19cb0a279c9dd0dd84f4c3225a444faf49a` from `main`, and the same blob at the preceding pinned commit, with all three lines using `JToken.ToString()`; no old `?.Value<string>()` calls remained.
- The mutable raw URL produced content inconsistent with that API result. The precise cache/proxy cause is not confirmed, so do not claim a proven CDN diagnosis.
- Added a source comment explaining why `ToString()` is required. This creates a new, explicit source revision and commit:
  - Commit: `cefdd4323abfcbc874ad90f65a5ba4b5b4c17354`
  - Source blob: `51fbd19cb0a279c9dd0dd84f4c3225a444faf49a` is the prior corrected blob; the new commit's source blob was read back separately as `51fbd19cb0a279c9dd0dd84f4c3225a444faf49a`.
- The new source content was read back at the exact commit and verified: the explanatory marker exists, all three Outer/Parent/Content paths use `ToString()`, and no `?.Value<string>()` call remains.
- Next user download must use the immutable raw URL containing commit `cefdd4323abfcbc874ad90f65a5ba4b5b4c17354`, not `main`.
- Build/run has still not been verified on the user's Mac. Do not mark the probe as passed until the terminal shows the trace-complete message and the report file exists.
- No HUD or live-game changes were made.


## 68. BigMap slot probe now reaches IoStore loading; missing GlobalData fixed — 2026-12-20

### User-run result preserved
- The full content of the user's updated root `j.txt` was copied verbatim to `archive/reports/probes/SilverPalace_BigMap_Pointer_Slots_Probe_Runtime_Error_20261220.log`.
- At the time of capture, `j.txt` was blob `aac1001a40f3c89baea4f254994a62010da12c6e`, 194,462 characters / 642 lines. The archive report has the same blob SHA and readback matched the original byte-for-byte.
- The captured run downloaded the pinned corrected source: the terminal output contains the explanatory `JToken.ToString()` marker and all three corrected calls. There are no C# `error CS...` diagnostics; compilation proceeded through CUE4Parse and failed at runtime.
- Runtime failure: `CUE4Parse.UE4.Exceptions.ParserException: Found IoStore Package but global data is missing, can't serialize`, from `IoPackage..ctor`, reached through `DefaultFileProvider.LoadPackage`, at probe source line 138. The slot trace was not generated.

### Root cause confirmed from source
- The focused mode registered only `pakchunk0-extern-iosclient.utoc`; it omitted `global.utoc`.
- The normal mode in this same source already registered `global.utoc` from the exact same `playCoverPakRoot`.
- In CUE4Parse, `AbstractVfsFileProvider.Mount()` calls `VerifyGlobalData(reader)`; that method only initializes `GlobalData` when an IoStore reader is named `global.utoc` or `global_console_win.utoc`, constructing `IoGlobalData` from that reader. `IoPackage` throws the observed exception when `provider.GlobalData` is null.
- Relevant upstream source: [AbstractVfsFileProvider.cs](https://github.com/FabianFG/CUE4Parse/blob/9030e7c23c7d78e7da4d8733eb6d93708c7d3f52/CUE4Parse/FileProvider/Vfs/AbstractVfsFileProvider.cs), [IoPackage.cs](https://github.com/FabianFG/CUE4Parse/blob/9030e7c23c7d78e7da4d8733eb6d93708c7d3f52/CUE4Parse/UE4/Assets/IoPackage.cs), [IoGlobalData.cs](https://github.com/FabianFG/CUE4Parse/blob/9030e7c23c7d78e7da4d8733eb6d93708c7d3f52/CUE4Parse/UE4/IO/IoGlobalData.cs).

### Source correction
- The `--bigmap-pointer-slots-only` mode now registers `global.utoc` first and the Extern UTOC second, both from `playCoverPakRoot`.
- Immediately before selecting/loading the target package, it checks `provider.GlobalData != null` and throws a targeted error if initialization did not occur.
- Report metadata now records that the mode uses the PlayCover global + Extern UTOCs and that IoStore GlobalData was initialized.
- Exact 2K package selection and zero-GUID Default-key validation remain unchanged.
- Source commit: `99fb097c13706daffb7fbb3224a9099186879ced`; source blob: `b737b0f5547c95b291e8f7e594270ed379bd5785`.
- The change has been read back from main. A local macOS build/run after this source correction has not yet been performed. Next step is one run using the immutable raw URL at commit `99fb097c13706daffb7fbb3224a9099186879ced`; no need to rerun broad scans or alter the HUD.

### Root-file handling
- The root `j.txt` currently has blob `aac1001a40f3c89baea4f254994a62010da12c6e`, changed from the older recorded hash `59543ab61e427998ea6c7c80a2a90d4d8617a319` before this run. This content was supplied by the user; the assistant did not modify `j.txt`.
- Root listing at verification time contains exactly `archive/` and `j.txt`. Do not modify or overwrite `j.txt`.


## 69. BigMap 2K edge-arrow and player-marker layers mapped from full slot trace — 2026-12-20

### Raw result preserved
- User's complete 15-entry slot report is saved verbatim at `archive/reports/probes/SilverPalace_BigMap_2K_Pointer_CanvasPanelSlot_FullTrace_20261220.txt` (25,041 characters; readback exact; blob `dbf2c80eced3379f9c7a48feef6feff24ebcf6d1`).
- The earlier widget object JSON trace remains at `archive/reports/probes/SilverPalace_BigMap_2K_Pointer_Widget_JSON_Trace_20261220.txt` (blob `4394d41af34ebc7c94d319693f701c79a0dd4a50`).

### Exact hierarchy and layout established
- Slot 2 / export index 8: root `CanvasPanel_34` → `Panel_Track`. Anchors are stretch (minimum defaults 0, maximum 1); Left=-1.5, Right=-1.875, Bottom=0, Top defaults 0. This makes Panel_Track cover the root's full area with slight horizontal overscan.
- Slot 9 / export index 15: `Panel_Track` → `Panel_Arrow`. Anchors are centered at (0.5,0.5), Alignment=(0.5,0.5), Right=52.5, Bottom=52.5. With default Left/Top zero and no AutoSize flag, the panel's configured box is 52.5×52.5 centered on its parent anchor.
- Slot 5 / export index 11: `Panel_Arrow` → `Img_Track_Arrow`. Center anchors and center alignment; Top=30; bAutoSize=true. The image brush requests 18.75×12.5 and references Texture2D `bg_map_prompt_06`. Under CanvasPanel auto-size, the desired brush size controls the image size; the explicit Right/Bottom offsets are not its desired dimensions. There are no other children inside Panel_Arrow.
- `Panel_Track.Properties.Slots` sequence is: Img_Track, Img_Track_1, Img_Track_2, Img_Track_3, Panel_Arrow. Panel_Arrow is the final child in that array; its slot has no explicit ZOrder (default 0).
- Img_Track is Collapsed; Img_Track_1 and Img_Track_3 have RenderOpacity=0; Img_Track_2 references `bg_map_prompt_04`, brush size 110×110, no explicit hidden visibility, and is animated by Map_Loop. Map_Loop does not possess/animate Img_Track_Arrow. The earlier hypothesis that bg_map_prompt_04 itself overlays the arrow and cuts its silhouette is not supported by this hierarchy; it is an earlier sibling of Panel_Arrow and not a child of Panel_Arrow.
- Slot 4 / export index 10: root `CanvasPanel_34` → `Pointer` has center anchors/alignment, Right=62.5, Bottom=62.5, and explicit ZOrder=1. Panel_Track's root slot has no explicit ZOrder (default 0).
- Pointer contains `point` and `view`; `point` references Texture2D `img_map_zhizhen`, brush size 66×78, and its slot is center-anchored, center-aligned, bAutoSize=true. No Visibility override is present on the image or Pointer panel, so their default visibility is Visible. `Radius` in view is Collapsed.
- The 66×78 point image is therefore drawn in a higher-Z root sibling over the 18.75×12.5 edge-arrow image located 30 units below the center of Panel_Arrow. Their configured boxes overlap substantially. This is a concrete candidate for the in-game apparent notch/occlusion and is more plausible than bg_map_prompt_04 cutting the arrow, but it is not visually confirmed yet. The raw PNG for `img_map_zhizhen` must be inspected before treating this as the explanation.
- Slot 1 is root CanvasPanel_34 → Button_Track, full stretch. Slot 3 is root CanvasPanel_34 → Panel_Select, full stretch. Slot 4's Pointer ZOrder=1 is the only explicit root-level ZOrder in the 15 slot entries.

### Next narrow step
- Inspect the existing local export inventory for `img_map_zhizhen`; if the exact PNG is not already present, extend the focused texture-only exporter to export this single referenced texture from its source container. Compare its visible/transparent shape with `bg_map_prompt_06` and the in-game notch.
- Do not export the unrelated asset catalog, do not repeat the broad UI scan, and do not touch the Swift HUD.


## 70. Focused exporter extended for overlapping BigMap point marker texture — 2026-12-20

- Based on section 69, `Pointer.point` is the high-Z overlapping widget; its exact brush resource is `img_map_zhizhen` in `/UI/Common/Atlas/Sprites/MainModule/MainModule_BigWorld/BW_SmallMap/MiniMap/UPData/img_map_zhizhen.uasset`.
- Updated only `archive/source/tools/map_asset_inventory/chest_probe/MapWorldAssetsExport.cs`:
  - The existing `--bigmap-pointer-textures-only` mode now additionally selects `img_map_zhizhen`.
  - The focused-mode source allow-list adds only the existing `UI sprite resources` UTOC; existing `PlayCover global`, `UI icon resources`, and `Extern PlayCover` registrations remain.
  - The exact path predicate adds only the referenced `img_map_zhizhen.uasset` path. It does not enable broad MiniMap/UI export.
  - The existing two target assets `bg_map_prompt_06` and `Img_BigMap_Select_1` remain in the focused export and are not removed.
- The project file `MapWorldAssetsExport.csproj` already compiles this source and references CUE4Parse + CUE4Parse-Conversion; no project-file change was needed.
- Source commit: `2dea955109f9a18b53249657e12ea32c0a198881`; source blob: `90006a9edd3de958979444c70c69e9f283b12c6a`. Re-read from main and verified: three exact target names, UI sprite source included in the focused allow-list, and the one exact marker texture path present.
- The local build/export has not yet been run after this change. Do not claim the PNG exists until the user's run reports package and Texture2D found plus successful PNG export for `img_map_zhizhen`.
- Next output directory should be a fresh sibling, e.g. `bigmap_pointer_textures_with_player_marker_20261220`, so prior two-texture export evidence is preserved.
- No changes to the runtime HUD, Swift source, live reader, Lua, or the widget itself.


## 71. Correct target identified: Img_BigMap_Arrow_1 — 2026-12-20

### User-supplied identification preserved
- Exact user statement is preserved verbatim at `archive/reports/probes/SilverPalace_BigMap_Arrow_1_User_Identification_20261220.txt` (blob `9cda4d24aaf6a5a2b86fa4d26162c6775a76ddcb`).
- User identifies `Img_BigMap_Arrow_1.png` as the arrow that indicates which direction the player's pointer lies when the player is off-screen on the BigMap.

### Correction to the previous investigation
- The previous `img_map_zhizhen` lead was explicitly rejected by the user; it is not the requested off-screen direction arrow. Do not export it or use its overlap with `Panel_Arrow` to explain the target appearance.
- The examined `UMG_MiniMap_Pointer` Widget JSON trace records `Img_Track_Arrow` with brush resource `bg_map_prompt_06`; it contains no `Img_BigMap_Arrow_1` reference. This establishes only what that one examined widget references; it does not prove that the correct BigMap arrow's widget has been found.
- The previous overlap/notch explanation involving `Pointer.point` / `img_map_zhizhen` is withdrawn and must not be repeated as a finding.
- Reverted the unrun `img_map_zhizhen` addition from `MapWorldAssetsExport.cs`. The source is restored exactly to the pre-extension version at commit `60cd7a2edca1164c48aec57d8139886a2ae33652` (blob `9f02af4534a4846f420bff3c3aaaec6cb1be2d96`); the two prior targets `bg_map_prompt_06` and `Img_BigMap_Select_1` remain. The erroneous local build/export was not run.

### Next exact investigation
- Search the already expanded BigMap icon directory for `Img_BigMap_Arrow_1.png`, then search the full `ui_widget_blueprints_expanded` JSON inventory for the matching asset/object path and its owning widget.
- Trace that owning widget's CanvasPanelSlot, brush size, anchors/alignment, visibility, render transform, and ZOrder. Only after matching the runtime BigMap reference should its source texture be exported or the HUD be changed.
- No changes to Swift HUD, live reader, Lua, or the widget itself.


## 72. Actual BigMap off-screen arrow texture located; initial JSON reference search had no hits — 2026-12-20

### Raw result preserved
- User's terminal result is saved verbatim as the visible command/output transcript at `archive/reports/probes/SilverPalace_BigMap_Arrow_1_Reference_Search_20261220.txt` (blob `107c5c22c6046e6960c704e58a554207a1485913`).
- The exact image exists at `~/SilverPalaceMapInventory/map_image_probe/ui_map_resources_expanded/SilverPalace/Content/UI/Common/Atlas/Icon/BigMap/Img_BigMap_Arrow_1.png`.

### What the search did and did not establish
- The search found the PNG in the expanded BigMap icon directory.
- It returned zero occurrences in three JSON-only locations: `ui_widget_blueprints_expanded`, `map_ui_parameter_trace_20261219_122601/WidgetJSON`, and `map_ui_parameter_trace_20261219_122407/WidgetJSON`.
- This does not establish that the texture is unreferenced by the game. The search did not inspect all of `map_image_probe`, non-JSON indexes/CSV/logs, or strings embedded in Unreal package files.
- Keep the user's semantic identification authoritative: `Img_BigMap_Arrow_1` is the off-screen direction arrow. Do not substitute `img_map_zhizhen` or `bg_map_prompt_06`.

### Next step
- Search all existing `map_image_probe` indexes and exports for the exact object name and related package path, including JSON, CSV, TXT, LOG, INI, XML, and readable strings in `.uasset` / `.uexp` files.
- Find the owning widget/package and its runtime reference before drawing conclusions about hierarchy or attempting HUD changes.
- No local widget/asset exports beyond the user's existing output were generated in this step. No Swift HUD, live reader, or Lua changes.


## 73. BigMap arrow indexed in Extern; old raw package search failed on missing GlobalData — 2026-12-20

### Raw result preserved
- User's terminal result is saved verbatim at `archive/reports/probes/SilverPalace_BigMap_Arrow_1_Container_Search_20261220.txt` (blob `83d6886782b0f6050be12a1b267263f847da2464`).
- The local `MapWorldAssets_Manifest.csv` line identifies `/Game/UI/Common/Atlas/Icon/BigMap/Img_BigMap_Arrow_1`, source `Extern PlayCover`, dimensions 44×36, pixel format `PF_ASTC_8x8`.
- The local container report identifies its source as `pakchunk0-extern-iosclient.utoc`; the indexed `.uasset` is encrypted and 1,505 bytes.
- The previous `MapUIDataSearch` attempt reported `Found IoStore Package but global data is missing, can't serialize` for this asset. Its zero binary string hits are therefore not evidence that the texture is unreferenced.

### Correct parser path and remaining gap
- Current `MapWidgetBlueprintExport.cs` registers `global.utoc` first and includes both `UI icon resources` and `Extern PlayCover`; it reads UMG widget package references, serializes widget exports and extracts Texture2D exports. It validates the embedded Default key against the exact Extern UTOC.
- Its target package regex currently selects `/UIBP_P/.../UMG_BigMap*.uasset`, `UMG_MiniMap*.uasset`, `UMG_MapView.uasset`, and `UMG_MapSpline.uasset`.
- The previous JSON search was over exported object files and returned no literal `Img_BigMap_Arrow_1` hit. The remaining plausible gaps are: this asset is referenced by a widget outside the regex, or by another Blueprint/UI representation not included in the exported widget package set. Do not infer the owning widget from the asset's name alone.
- `MapUIDataSearch.cs` does not register `global.utoc` and is unsuitable for another raw IoStore package-load attempt as-is. Do not reuse it for this step.
- No local widget exports or builds were run in this work cycle; no changes to Swift HUD, live reader, Lua, or runtime widget.

### Next narrow step
- Inspect the existing local `ui_widget_blueprints_expanded/MapWidgetBlueprintExport_Report.txt` and `MapWorldAssets_Manifest.csv` for `UMG_BigMap` packages and their exported textures. Avoid another whole-game export.
- If the owner remains absent, add a narrowly scoped mode to the GlobalData-correct `MapWidgetBlueprintExport.cs` that loads all relevant already-indexed BigMap/mini-map UI widget packages in the exact existing containers and searches their imports/exports for the exact texture object path; use a fresh output directory and keep the original exports intact.


## 74. BigMap blueprint export inventory read from j.txt — 2026-12-20

### Raw result location
- The user had already appended the complete terminal output to the root `j.txt` as explicitly requested; do not ask them to paste it again and do not overwrite or duplicate that user-managed file.
- Current `j.txt` blob: `2539ded92b4f009a6e123df2ecd36fa98def0aa7`. The run starts with terminal timestamp `Sun Dec 20 04:16:21 ttys000`; the file currently has 6,493 lines and contains the full output. This worklog records interpretation only; `j.txt` remains untouched.

### Confirmed from the output
- The focused package inventory selected 60 targets from `Extern PlayCover`; the other listed source containers had count 0 for this query.
- The exact main BigMap widget package is `/Game/UI/Common/UIBP_P/CommonSubModule/SubModule_BigMap_2K/UMG_BigMap`, reported as 126 exports / 98 imports.
- Its export inventory includes `FramePointer` as a `UCanvasPanel`, the `CanvasPanel_TrackTagPool` object, and an exported `Pointer` property of type `UMG_MiniMap_Pointer_C`.
- The same package's JSON export list includes dedicated objects for `FramePointer`, `Pointer`, `WidgetTree`, and the root CanvasPanel slots. These are the next concrete objects to inspect.
- The filtered terminal output contains no literal `Img_BigMap_Arrow_1` reference. The `EXPORTED TEXTURES` section is empty in this run. This does **not** prove the texture is unreferenced: the run prints selected package/export/JSON records and does not provide a complete import-reference graph or all texture exports.
- The inventory shows `Img_Track_Arrow` in the MiniMap pointer widget packages, but that is a different named widget image and must not be substituted for the user's identified `Img_BigMap_Arrow_1`.

### Next exact step
- Inspect the already-exported JSON objects for the main `UMG_BigMap` package: `Pointer`, `FramePointer`, `WidgetTree`, root `CanvasPanel`, and its `CanvasPanelSlot` objects. Extract their child/slot relationships, class and object references, Brush/resource properties, and any imported asset references.
- Trace the object stored in `UMG_BigMap.Pointer` into its class and determine whether the edge-arrow resource is assigned dynamically or through an indirect import/material/reference. Do not infer the arrow texture from the `Pointer` property name alone.
- Keep the user's `Img_BigMap_Arrow_1` identification authoritative. No HUD/Swift, live-reader, or Lua edits until the exact BigMap arrow widget/resource binding is established.


## 75. Correct BigMap Pointer class resolves to non-2K MiniMap Pointer — 2026-12-20

### Raw result preserved
- User's complete terminal output is saved at `archive/reports/probes/SilverPalace_BigMap_Pointer_Class_Reference_Trace_20261220.txt` (13,622 characters; read back from main; blob `8d880d13ac39bcc95e3002115c864592ad643e99`).
- Root `j.txt` was not modified; current blob remains `2539ded92b4f009a6e123df2ecd36fa98def0aa7`.

### Critical correction to the investigated widget variant
- In `UMG_BigMap`, the exported widget property `Pointer` has class `UMG_MiniMap_Pointer_C`, but its `Class` path resolves to `/Game/UI/Common/UIBP_P/MainModule_BigWorld/SM_BW_SmallMap/UMG_MiniMap_Pointer.UMG_MiniMap_Pointer_C` — the **non-`_2K`** package.
- The object's `Template` also resolves to the non-`_2K` package's `Default__UMG_MiniMap_Pointer_C`.
- Its owning outer is the main `SubModule_BigMap_2K/UMG_BigMap` WidgetTree; its Slot is `FramePointer.CanvasPanelSlot_0`; its Visibility is `HitTestInvisible`.
- `UMG_BigMap_C.ChildProperties[21]` names the property `Pointer` and independently confirms the class reference to `/SM_BW_SmallMap/UMG_MiniMap_Pointer.121`.
- `FramePointer.Properties.Slots` contains exactly one slot in the dumped object; the pointer instance's slot is that same `FramePointer.CanvasPanelSlot_0`.
- Therefore the previously detailed `SM_BW_SmallMap_2K/UMG_MiniMap_Pointer` package is **not the class referenced by this BigMap Pointer property**. Its earlier slot analysis must not be used as evidence for the actual BigMap arrow.
- The non-`_2K` pointer package inventory already present in the user's local export includes both `Img_Track_Arrow` and a separate `Img_Track_Arrow_1` image object (the latter appears in `j.txt` package export lines around 4007–4008 and JSON filename inventory around line 6463).
- The user's JSON inspection was restricted to files with the `...SubModule_BigMap_2K_UMG_BigMap_` prefix; its `EXACT_REFERENCE_HITS=0` result therefore did not inspect the non-`_2K` Pointer package and cannot be treated as absence of the arrow resource there.
- This is now the correct next candidate, but it is **not yet confirmed** that `Img_Track_Arrow_1` uses `Img_BigMap_Arrow_1`: its Brush resource and slot must be read from its own JSON and matched to the relevant CanvasPanelSlot's Content reference.

### Next exact step
- Inspect local JSON objects from the non-`_2K` package `/Game/UI/Common/UIBP_P/MainModule_BigWorld/SM_BW_SmallMap/UMG_MiniMap_Pointer`:
  - `Img_Track_Arrow_1` and `Img_Track_Arrow` (full Brush, ResourceObject/ObjectPath, visibility, render properties, Slot reference);
  - `Panel_Arrow`, `Panel_Track`, `WidgetTree`, and all exported `CanvasPanelSlot_*` objects (map Slot ObjectPaths back to Content widgets, anchors, offsets, size, alignment and ZOrder).
- The decisive expected evidence is whether `Img_Track_Arrow_1.Properties.Brush.ResourceObject.ObjectPath` resolves to `/Game/UI/Common/Atlas/Icon/BigMap/Img_BigMap_Arrow_1`. If it does, record its CanvasPanelSlot geometry and runtime visibility/rotation path; only then translate the exact asset and transform into the HUD.
- No local widget exports or builds were run in this work cycle; no source code, Swift HUD, live reader, Lua, or runtime widget was changed.


## 76. Non-2K Pointer Brush bindings exclude Img_BigMap_Arrow_1; material path identified — 2026-12-20

### Raw result preserved
- User's terminal result is preserved at `archive/reports/probes/SilverPalace_Non2K_MiniMap_Pointer_Arrow_Brush_Trace_20261220.txt` (blob `f0048610b678d61338206a6e5ce6c47f84118fbe`; exact file readback already confirmed).
- The user's managed root `j.txt` remains unchanged at blob `2539ded92b4f009a6e123df2ecd36fa98def0aa7`; this new 04:25 trace was supplied directly in chat, not appended by the user to `j.txt` in the current snapshot.

### Confirmed Brush references
- In the **correct non-`_2K`** package `/Game/UI/Common/UIBP_P/MainModule_BigWorld/SM_BW_SmallMap/UMG_MiniMap_Pointer`:
  - `Img_Track_Arrow_1` brush requests 152×152 and directly references `Texture2D'Img_BigMap_Select_1'` at `/Game/UI/Common/Atlas/Icon/BigMap/Img_BigMap_Select_1`. This is not the user's identified off-screen arrow texture `Img_BigMap_Arrow_1`.
  - `Img_Track_Arrow` brush requests 60×48 and references `MaterialInstanceConstant'M_UIFX_BigMap_6'` at `/Game/UI/VX/VX_Demo/VX_BigMap/M_UIFX_BigMap_6`. Its RenderTransform is Scale=(1,5), Angle=180°. This exact material instance is now the strongest lead: its texture parameter may reference the desired `Img_BigMap_Arrow_1`, but that has not yet been inspected.
- `Panel_Arrow` contains both slot references: `Panel_Arrow.CanvasPanelSlot_2` for `Img_Track_Arrow_1`, and `Panel_Arrow.CanvasPanelSlot_0` for `Img_Track_Arrow`. Its default Visibility is `Hidden`. The separately exported `Panel_Track` starts `Collapsed`.
- Existing Lua behavior already established for this widget toggles `Panel_Arrow` and `Panel_Track` when the player lies outside the map rectangle; this is consistent with the direction material image being part of the off-screen tracking indicator. Do not equate the separate 152×152 `Img_BigMap_Select_1` with the off-screen direction arrow.

### Exporter collision discovered
- The current `MapWidgetBlueprintExport.cs` writes widget object JSON files with `SafeName(package.Name + "_" + export.Name)`.
- Multiple `CanvasPanelSlot_*` objects can have the same object name under different parent panels. The user's generic `CanvasPanelSlot_0` / `CanvasPanelSlot_2` JSON selections therefore do not resolve the slot paths referenced by `Panel_Arrow`; in this run, for example, the `CanvasPanelSlot_0` JSON selected was under `View`, while the image itself points to `Panel_Arrow.CanvasPanelSlot_0`.
- Do not use the reported `View` or `Pointer` slot geometry as geometry for `Panel_Arrow`. The relevant slot records have not yet been exported with unique outer-qualified names.

### Next exact investigation
- Add a narrowly scoped `--bigmap-arrow-reference-only` mode to `MapWidgetBlueprintExport.cs` that loads only:
  1. `/UIBP_P/MainModule_BigWorld/SM_BW_SmallMap/UMG_MiniMap_Pointer.uasset`;
  2. `/UI/VX/VX_Demo/VX_BigMap/M_UIFX_BigMap_6.uasset`;
  3. `/UI/Common/Atlas/Icon/BigMap/Img_BigMap_Arrow_1.uasset`.
- In this mode, serialize the exact material instance's properties/texture parameter references, export the target arrow PNG, and make the non-`_2K` Pointer package's object JSON filenames unique using each export's full object path (CUE4Parse `UObject.GetPathName()` is present in the pinned upstream API inspected at commit `9030e7c23c7d78e7da4d8733eb6d93708c7d3f52`). This disambiguates the two `Panel_Arrow.CanvasPanelSlot_*` records from other panels.
- Verify whether `M_UIFX_BigMap_6` references `Img_BigMap_Arrow_1`; if so, capture the Brush's 60×48 requested image size, material reference, slot's real anchors/offsets/alignment, and material/image rotation. If not, follow the material's actual texture parameters rather than guessing.
- Do not touch Swift HUD, live reader, Lua, or runtime widget until the texture binding and correct Panel_Arrow slot geometry are established.


## 77. Focused exporter mode added for exact BigMap arrow and material binding — 2026-12-20

### Source change
- Updated only `archive/source/tools/map_asset_inventory/chest_probe/MapWidgetBlueprintExport.cs`.
- Added opt-in CLI flag `--bigmap-arrow-reference-only`. Without the flag, the existing broad widget-export selection remains unchanged.
- The focused mode selects only these three exact package suffixes from the already-registered sources:
  1. `UI/Common/UIBP_P/MainModule_BigWorld/SM_BW_SmallMap/UMG_MiniMap_Pointer.uasset`;
  2. `UI/VX/VX_Demo/VX_BigMap/M_UIFX_BigMap_6.uasset`;
  3. `UI/Common/Atlas/Icon/BigMap/Img_BigMap_Arrow_1.uasset`.
- In focused mode, the material instance's exports are serialized to JSON so its texture parameter references can be inspected; the exact arrow Texture2D is added to the existing PNG export session.
- For objects in the non-`_2K` Pointer package, JSON filenames now include each export's full UObject path (`GetPathName()`) rather than only its short object name. This avoids overwriting same-named `CanvasPanelSlot_*` objects from different parent panels. The naming change is limited to this pointer package; other package outputs keep their previous names.
- CUE4Parse's `UObject.GetPathName()` method was verified in upstream source at commit `9030e7c23c7d78e7da4d8733eb6d93708c7d3f52`.
- Source commit: `404cd91b0f469478f65f4ef61f2cab33769ebdd9`; new source blob `12dfdea3cc3d9a50022832c6180082deabe59084`. Re-read from main; static text checks confirmed the flag, all three exact targets, material JSON branch, and unique object-path filename expression.
- The local user's macOS build/run has **not** been performed. Do not claim compilation or extraction succeeded until the terminal report confirms it.

### Next exact run
- Fetch the immutable source from commit `404cd91b0f469478f65f4ef61f2cab33769ebdd9` (do not use raw `main`).
- Run `MapWidgetBlueprintExport.csproj` with AES file `/tmp/SilverPalace_AES_Key_All342.txt`, a fresh sibling output directory, and the final argument `--bigmap-arrow-reference-only`.
- Inspect only:
  - the `M_UIFX_BigMap_6` object JSON and its texture parameter object paths;
  - the exported `Img_BigMap_Arrow_1.png` and matching Texture2D metadata;
  - the uniquely named `Panel_Arrow.CanvasPanelSlot_0` and `Panel_Arrow.CanvasPanelSlot_2` JSON objects for actual layout data.
- The critical confirmation remains whether `M_UIFX_BigMap_6` references `/Game/UI/Common/Atlas/Icon/BigMap/Img_BigMap_Arrow_1`. No Swift/HUD changes until confirmed.
- Root `j.txt` remains untouched at blob `2539ded92b4f009a6e123df2ecd36fa98def0aa7`.


## 78. Focused export confirms the authentic off-screen BigMap arrow texture — 2026-12-20

### Raw result preserved
- The user's 04:34:37 focused-export terminal output and subsequent JSON inspection are preserved at `archive/reports/probes/SilverPalace_Non2K_BigMap_Arrow_Material_And_Slot_Trace_20261220.txt`.
- The focused exporter loaded the exact non-`_2K` Pointer package, the `M_UIFX_BigMap_6` material instance, and the `Img_BigMap_Arrow_1` Texture2D from Extern PlayCover. Extern Default-key validation passed; all 3 target packages loaded with zero package-load errors.
- The target texture was exported successfully to the user's local `bigmap_arrow_reference_only_20261220/SilverPalace/Content/UI/Common/Atlas/Icon/BigMap/Img_BigMap_Arrow_1.png`; metadata is 44×36, PF_ASTC_8x8.

### Decisive confirmed binding
- The correct BigMap pointer class remains the non-`_2K` package `/Game/UI/Common/UIBP_P/MainModule_BigWorld/SM_BW_SmallMap/UMG_MiniMap_Pointer`.
- Its `Img_Track_Arrow` UImage has a 60×48 brush whose ResourceObject is `/Game/UI/VX/VX_Demo/VX_BigMap/M_UIFX_BigMap_6`.
- In the actual `M_UIFX_BigMap_6` MaterialInstanceConstant JSON, `TextureParameterValues[BaseColorTexture].ParameterValue.ObjectPath` is exactly `/Game/UI/Common/Atlas/Icon/BigMap/Img_BigMap_Arrow_1.0`. This directly proves that the visible `Img_Track_Arrow` material samples the user's identified authentic off-screen direction-arrow texture. The former candidate hypothesis is now confirmed.
- The material also has `DistortionTexture` = `T_FX_Mask_707`, `DissolveTexture` = `T_UIFX_Noise_003`, translucent blend mode, and unlit shading. Its exported instance parameters include BaseColor_ScaleV=0.2, BaseColor_Offset_V=0.05, BaseColor_Distortion=0.05, Distortion_ScaleU=8.152514, GDistortionIntensity=-2.0, DissolveEdgeSharpness=1.050967, and DissolveProgress=1.0.
- `Img_Track_Arrow` has widget RenderTransform Scale=(1,5), Angle=180°. Runtime Lua separately rotates `Panel_Track` by `TargetAngle - 90°`; these transforms must be considered together rather than replacing one with the other.
- The separate `Img_Track_Arrow_1` is not the direction arrow: it uses the 152×152 `Img_BigMap_Select_1` texture.

### Confirmed hierarchy and serialized layout
- `Panel_Arrow` owns `Img_Track_Arrow` through `Panel_Arrow.CanvasPanelSlot_0` and `Img_Track_Arrow_1` through `Panel_Arrow.CanvasPanelSlot_2`. `Panel_Arrow` is initially Hidden and is a child of `Panel_Track` through `Panel_Track.CanvasPanelSlot_1`.
- `Panel_Track.CanvasPanelSlot_1` anchors Panel_Arrow from the parent's top-left to bottom-right (Maximum=(1,1), Minimum defaults to (0,0)); offsets Right=0 and Bottom=0; alignment=(0.5,0.5). This is a full-parent stretch relationship.
- The target image's `Panel_Arrow.CanvasPanelSlot_0` uses centered anchors and alignment=(0.5,0.5), `bAutoSize=true`, with serialized offsets Top=70, Right=125, Bottom=37.5 (Left omitted/default zero). Preserve these as raw layout values; because AutoSize is enabled, do not mislabel Right/Bottom as a confirmed rendered pixel width/height without checking Unreal's desired-size behavior.
- The separate selection image's slot uses centered anchors/alignment, AutoSize=true, and Right=125, Bottom=37.5.
- `Panel_Track` starts Collapsed with RenderOpacity=0 and is attached to `CanvasPanel_34.CanvasPanelSlot_2`. The latter slot's full geometry and the exported PNG's actual visual orientation have not yet been inspected.

### Scope and next step
- This result establishes the exact source texture and its material/widget binding. It does not yet establish the final on-screen pixel geometry or visually verified orientation after the combination of material, image, and parent transforms.
- Next inspect `CanvasPanel_34` and `CanvasPanel_34.CanvasPanelSlot_2`, plus the exported PNG itself; then combine those with the already established Lua `TargetAngle - 90°` behavior before making any HUD change.
- No Swift HUD, live reader, Lua, or runtime widget was modified in this work cycle.
- Root `j.txt` remains untouched at blob `2539ded92b4f009a6e123df2ecd36fa98def0aa7`.


## 79. Parent layout of off-screen arrow track confirmed; PNG inspection not required — 2026-12-20

### Raw result preserved
- The user's 04:35:27 terminal output is preserved verbatim at `archive/reports/probes/SilverPalace_Non2K_BigMap_Arrow_Parent_Layout_Trace_20261220.txt`.
- The output successfully read `CanvasPanel_34`, its `CanvasPanelSlot_2`, and the separate `Pointer.CanvasPanelSlot_1`.

### Confirmed layout
- `CanvasPanel_34.CanvasPanelSlot_2` has Content=`Panel_Track`. Its anchors have Maximum=(1,1), with Minimum omitted/default=(0,0); Right=0 and Bottom=0. Thus `Panel_Track` is stretched to fill the full `CanvasPanel_34` parent bounds. This establishes the track coordinate space as the pointer widget's CanvasPanel_34 area, not the external HUD window bounds.
- `CanvasPanel_34` itself exports four child slots: `CanvasPanelSlot_2` (Panel_Track), plus slots 3, 4 and 0. This object JSON does not expose the absolute pixel size of CanvasPanel_34; do not infer a fixed width/height from this result alone.
- `Pointer.CanvasPanelSlot_1` belongs to the separate child image `point` (not the off-screen arrow). It uses centered anchors and alignment=(0.5,0.5), AutoSize=true, with offsets Left=-1, Right=125, Bottom=37.5. Do not mix this center/player marker geometry with `Img_Track_Arrow` geometry.
- User explicitly confirms that the source artwork `Img_BigMap_Arrow_1.png` points upward. Its pixel preview is therefore not needed to determine the base orientation for angle math. Avoid asking the user to open or upload it again unless a genuinely visual property of the artwork becomes relevant.

### Combined interpretation and remaining geometry
- Authentic arrow texture binding is confirmed in section 78: `Img_Track_Arrow -> M_UIFX_BigMap_6.BaseColorTexture -> Img_BigMap_Arrow_1`.
- Starting from the user's confirmed upward-facing source art, the widget applies `Img_Track_Arrow` RenderTransform Angle=180° and Scale=(1,5), while Lua applies a further `Panel_Track` rotation of `TargetAngle - 90°`. The base image direction and both transform layers are now known; the exact effective rotation convention should still be checked against Unreal's positive-angle convention and the meaning of `TargetAngle` before translating the angle formula into Swift.
- Since `Panel_Track` fills `CanvasPanel_34`, future HUD placement must reproduce an equivalent local track coordinate space and edge position, not merely rotate an isolated icon around the HUD window center.
- The absolute design-time pixel dimensions of `CanvasPanel_34` and the full positioning rules for the moving pointer instance in the main BigMap are not contained in this output. To obtain those, inspect the non-`_2K` Pointer widget's relevant WidgetTree/root size and its instance slot in the main BigMap `FramePointer.CanvasPanelSlot_0`; do not ask for PNG.
- No Swift HUD, live reader, Lua, or runtime widget was modified in this work cycle.
- Root `j.txt` remains unchanged at blob `2539ded92b4f009a6e123df2ecd36fa98def0aa7`.


## 80. BigMap parent-instance export added; direction-angle composition resolved — 2026-12-20

### User-supplied result and preservation
- The user's 04:35:27 parent-layout terminal output is preserved verbatim at `archive/reports/probes/SilverPalace_Non2K_BigMap_Arrow_Parent_Layout_Trace_20261220.txt` (blob `564f0b18c58203e303a2e0507e0104bae066fd5a`); readback from current main matched the pasted terminal output.
- Existing `j.txt` remains unchanged at blob `2539ded92b4f009a6e123df2ecd36fa98def0aa7`.

### Direction and transform calculation
- The user confirms the actual `Img_BigMap_Arrow_1` source artwork points upward; inspecting/opening the PNG is unnecessary for orientation.
- Native trace at `archive/reports/ida/SilverPalace_BigMap_RectIndicator_Caller_Angle_Probe.txt` (blob `ba483c1e4ab84dd28f30f4356a492ce0de0de0e8`) shows the native caller passes `deltaY` in S0 and `deltaX` in S1 to `HYP_CalcRectIndicator_ComputeAngleRadians`; the helper computes the signed atan2-like angle, and `USPMapSystem_CalcRectIndicator` multiplies its result by 57.296 before writing `TargetAngle`. Thus `TargetAngle` is in degrees and is the direction from +X to the offscreen target vector in the map-widget coordinate space.
- Epic's UMG 2D transform contract states `FWidgetTransform.Angle` is in degrees; `TQuat2` represents rotation as `cos(theta) + i sin(theta)` and applies standard complex multiplication. In UMG's y-down widget coordinates, positive angle rotates visually clockwise.
- Combining the user-confirmed upward artwork, `Img_Track_Arrow.RenderTransform.Angle=180°`, and Lua's `Panel_Track.Angle=TargetAngle-90°` yields a final direction vector `(cos(TargetAngle), sin(TargetAngle))`. The two rotations therefore align the arrow with the native `(deltaX, deltaY)` direction; do not remove the image's 180° transform or add another corrective 90° in the HUD.
- The image's nonuniform scale `(1,5)` remains a separate visual-shape transform, not part of the direction-angle calculation.

### Parent-instance exporter change
- The prior broad export already confirmed `/Game/UI/Common/UIBP_P/CommonSubModule/SubModule_BigMap_2K/UMG_BigMap` is the main BigMap package and contains `FramePointer` and the `Pointer` instance, but its generic `CanvasPanelSlot_*` JSON names collide.
- Updated only `archive/source/tools/map_asset_inventory/chest_probe/MapWidgetBlueprintExport.cs` to include `UI/Common/UIBP_P/CommonSubModule/SubModule_BigMap_2K/UMG_BigMap.uasset` in `--bigmap-arrow-reference-only` mode and use `export.GetPathName()` for object JSON filenames in both the main `UMG_BigMap` package and the non-`_2K` Pointer package.
- Source commit: `84967977eb75a4d277615bda64b1803179e31e57`; source blob `ef7029d3915e02b468e8b44d50c9d53eeda41f05`. Readback from main and static checks confirmed the new target suffix and full-path naming. This source has **not** yet been run on the user's Mac.
- The new focused export is intended to recover the exact `UMG_BigMap.Pointer` instance slot and `FramePointer.CanvasPanelSlot_0` geometry without slot-name collisions.

### Next exact step
- Fetch the immutable source from commit `84967977eb75a4d277615bda64b1803179e31e57`, run `MapWidgetBlueprintExport.csproj` with `--bigmap-arrow-reference-only` into a fresh output directory, and inspect:
  - `UMG_BigMap.Pointer` (its `Slot` object path, class, visibility, and parent);
  - the uniquely exported `FramePointer.CanvasPanelSlot_0` object (anchors, offsets, auto-size, alignment, z-order);
  - the `FramePointer` parent object and any root/size constraints needed to determine actual pointer widget geometry.
- Do not use the unrelated `Pointer.CanvasPanelSlot_1` from the pointer widget package; it contains the `point` player-center image, not the off-screen arrow.
- No Swift HUD, live reader, Lua, or runtime widget has been changed.


## 81. Main BigMap Pointer instance geometry exported successfully — 2026-12-20

### User-supplied result and preservation
- The user's 04:38:31 terminal output and the four requested main-BigMap JSON objects are archived at `archive/reports/probes/SilverPalace_BigMap_Parent_Instance_Geometry_Trace_20261220.txt`.
- The archive preserves the export completion counters and all four requested JSON objects. The long compiler-warning burst from the pasted terminal output is summarized in the archive rather than represented as a verbatim transcript; it consists of upstream CUE4Parse nullable/analyzer warnings plus the exporter CS0219 unused-constant warning.
- The report file was read back from main after creation/correction. Its current blob is verified separately after this worklog update.

### Export run confirmed
- The immutable source change from commit `84967977eb75a4d277615bda64b1803179e31e57` was successfully built and run by the user with `--bigmap-arrow-reference-only`.
- Output directory: `~/SilverPalaceMapInventory/map_image_probe/bigmap_arrow_parent_instance_20261220`.
- The pasted result confirms: Default key validation PASS; 17 mounted VFS readers; 200,959 indexed files; 4 target packages; 1 Texture2D; 1 successful PNG export; 209 other JSON object dumps; 0 package-load errors.
- The source warning CS0219 concerns the unused local `bigMapArrowTexturePackageSuffix`; it did not prevent successful export. No compiler error or package-load failure is shown.

### Confirmed main-BigMap instance and layout
- Main asset: `/Game/UI/Common/UIBP_P/CommonSubModule/SubModule_BigMap_2K/UMG_BigMap`.
- `UMG_BigMap_C.WidgetTree.Pointer` is an instance of the **non-`_2K`** class `/Game/UI/Common/UIBP_P/MainModule_BigWorld/SM_BW_SmallMap/UMG_MiniMap_Pointer.UMG_MiniMap_Pointer_C`.
- The instance's Slot object is exactly `UMG_BigMap_C:WidgetTree.FramePointer.CanvasPanelSlot_0`; its visibility is `HitTestInvisible`.
- The `FramePointer.CanvasPanelSlot_0` layout record has Offsets Left=1280, Top=720, Right=0, Bottom=0; Alignment=(0.5,0.5); `bAutoSize=true`; and `ZOrder=-1`. No Anchors were serialized in the supplied JSON, so do not invent anchor values.
- The CanvasPanelSlot's Content is the main BigMap `Pointer` instance. Thus the pointer widget is auto-sized and centered on the local point (1280,720) inside `FramePointer`; this does **not** establish the absolute size of `FramePointer`.
- `FramePointer` is itself a child of `CanvasPanel_Map` through `CanvasPanel_Map.CanvasPanelSlot_3`. Its slot geometry has not yet been read.
- `CanvasPanel_0` is a separate sibling child of `CanvasPanel_Map` through `CanvasPanel_Map.CanvasPanelSlot_2`; do not confuse that slot with the FramePointer slot 3.

### Next exact step
- Use the existing fresh output directory; no rebuild is needed. Inspect the uniquely named `CanvasPanel_Map` object JSON and `CanvasPanel_Map.CanvasPanelSlot_3` JSON, plus its parent/slot if needed, to establish the actual local size and bounds of `FramePointer`.
- Do not infer that the parent area is 2560×1440 solely from the centered offset values; verify the `CanvasPanel_Map` slot and the relevant parent geometry first.
- Only after that, translate the pointer's centered auto-size placement and the previously established full-parent `Panel_Track` local coordinate space into the Swift HUD.
- No Swift HUD, live reader, Lua, or runtime widget has been changed in this work cycle.
- `j.txt` remains unchanged at blob `2539ded92b4f009a6e123df2ecd36fa98def0aa7`.


## 82. CanvasPanel_Map root and FramePointer fill geometry confirmed — 2026-12-20

### User-supplied result and preservation
- The user's 04:45:14 terminal output, including all six JSON outputs (`CanvasPanel_Map` and `CanvasPanel_Map.CanvasPanelSlot_0..4`), is preserved at `archive/reports/probes/SilverPalace_BigMap_CanvasPanel_Map_Layout_Trace_20261220.txt`.
- Report readback from main confirmed all five child slot records and the parent CanvasPanel object. Report blob: `0eb94d371cfaf812e8a96e6b4cc385f2e95bde3e`.
- Existing `j.txt` remains unchanged at blob `2539ded92b4f009a6e123df2ecd36fa98def0aa7`.

### Confirmed map root / frame geometry
- `UMG_BigMap_C.WidgetTree.CanvasPanel_Map` is directly owned by the WidgetTree. Its JSON has no parent `Slot` property, so the current evidence identifies it as the WidgetTree root canvas (do not describe it as a slot child of another canvas).
- `CanvasPanel_Map` uses `Clipping=ClipToBounds` and `PixelSnapping=Disabled`.
- `CanvasPanel_Map.CanvasPanelSlot_3` contains `FramePointer`; its LayoutData has `Anchors.Maximum=(1,1)`, `Offsets.Right=0`, `Offsets.Bottom=0`, with no other offsets or minimum anchors serialized. Under the UMG CanvasPanelSlot defaults this is a full-parent stretch slot. The pointer frame therefore covers the entire root map canvas.
- `CanvasPanel_Map.CanvasPanelSlot_2` similarly stretches `CanvasPanel_0` across the full map canvas, with `ZOrder=-1`.
- `CanvasPanel_Map.CanvasPanelSlot_0` stretches `SafeZone_88` across the full canvas, `ZOrder=3).
- `CanvasPanel_Map.CanvasPanelSlot_1` stretches `Panel_Task` across the full canvas, `ZOrder=4).
- `CanvasPanel_Map.CanvasPanelSlot_4` places `FrameFocus` at centered anchors/alignment=(0.5,0.5), AutoSize=true, offsets Right=125, Bottom=37.5.
- Combined with section 81: the off-screen pointer instance is a child of the full-map `FramePointer` layer, centered at local position (1280,720), AutoSize=true, Alignment=(0.5,0.5), ZOrder=-1. Its nested `Panel_Track` and `CanvasPanel_34` define the pointer widget's internal edge/arrow drawing space. The root map canvas exact runtime/design dimensions have **not** yet been proven solely by these slot JSONs; do not claim a 2560x1440 root size until the WidgetTree/root design metadata or runtime geometry supports it.
- `CanvasPanel_Map` clipping means children extending beyond its bounds are clipped at the map surface.

### Next exact step
- Inspect the already-exported `UMG_BigMap_C_WidgetTree.json`, `UMG_BigMap_C.json`, and `Default__UMG_BigMap_C.json` for root/design-size settings, and the `CanvasPanel_34` / Pointer default widget object for the arrow widget's intrinsic desired size.
- Do not ask the user to open or upload the PNG; upward artwork direction and the material binding have already been established.
- No Swift HUD, live reader, Lua, or runtime widget has been changed in this work cycle.


## 83. BigMap and Pointer WidgetTree roots confirmed; exported CDOs contain no explicit dimensions — 2026-12-20

### User-supplied result and preservation
- The user's 04:49:28 terminal output, containing the complete JSON for `UMG_BigMap_C`, both WidgetTrees, and both class default objects, is preserved at `archive/reports/probes/SilverPalace_BigMap_Root_WidgetTree_And_Pointer_CDO_Trace_20261220.txt`.
- The raw report was read back from main after correction of a transcription typo in the `Txt_Floor` PropertyFlags line. Current report blob: `76e61a14e60da77c297ebcd5397e675fd7c37ef9`.
- `j.txt` remains unchanged at blob `2539ded92b4f009a6e123df2ecd36fa98def0aa7`.

### Confirmed WidgetTree hierarchy
- Main BigMap class `UMG_BigMap_C` belongs to `/Game/UI/Common/UIBP_P/CommonSubModule/SubModule_BigMap_2K/UMG_BigMap`; its `WidgetTree.RootWidget` is `CanvasPanel_Map`.
- The BigMap class's child property `Pointer` is a `WidgetBlueprintGeneratedClass` reference to the **non-`_2K`** `UMG_MiniMap_Pointer_C` package `/Game/UI/Common/UIBP_P/MainModule_BigWorld/SM_BW_SmallMap/UMG_MiniMap_Pointer`. This independently reconfirms the exact class used by the main map instance.
- The Pointer class's `WidgetTree.RootWidget` is `CanvasPanel_34`.
- The Pointer CDO contains only `bHasScriptImplementedTick=false` and `bHasScriptImplementedPaint=false`; the BigMap CDO contains `bAllowCrossLayerSubController=true` plus the same script flags. Neither CDO exports an explicit desired size, width, or height.
- The generated class JSON and WidgetTree JSON identify class references and root objects, not a design-time or runtime pixel size. Therefore this probe does **not** prove the BigMap canvas size is 2560×1440, nor the Pointer widget's intrinsic size. The (1280,720) pointer placement remains an absolute serialized slot position, not proof by itself that the root is 2560×1440.

### Next exact step
- Inspect existing exported JSON for the Pointer class object, `CanvasPanel_34`, and every `CanvasPanel_34.CanvasPanelSlot_*` child slot. Then inspect the exact slot/object chain for `Panel_Track`, `Panel_Arrow`, and their brush/desired-size-bearing descendants if the CanvasPanel root does not supply an explicit desired size.
- In the same pass, inspect the BigMap root's other full-area children and any size-bearing child/asset metadata only if needed; do not infer root bounds from the package name `SubModule_BigMap_2K` or the coordinate (1280,720).
- Suggested no-rebuild command:
  ```bash
  set -euo pipefail

  OUT="$HOME/SilverPalaceMapInventory/map_image_probe/bigmap_arrow_parent_instance_20261220"

  find "$OUT" -maxdepth 1 -type f \( \
    -name '*UMG_MiniMap_Pointer_C.json' -o \
    -name '*CanvasPanel_34.json' -o \
    -name '*CanvasPanel_34.CanvasPanelSlot_*.json' -o \
    -name '*Panel_Track.json' -o \
    -name '*Panel_Arrow.json' -o \
    -name '*UMG_BigMap_C_WidgetTree.*.json' \
  \) -print -exec cat {} \;
  ```
- Do not ask the user to open or upload the PNG; texture identity, material binding, and upward artwork direction are already confirmed.
- No Swift HUD, live reader, Lua, or runtime widget has been changed in this work cycle.


## 84. Pointer CanvasPanel internal hierarchy and arrow slot geometry traced — 2026-12-20

### User-supplied result and preservation
- The user's 04:59:13 terminal output, including the complete JSON objects printed by the requested `find -exec cat`, is preserved at `archive/reports/probes/SilverPalace_BigMap_Pointer_Internal_Layout_Trace_20261220.txt`.
- Report readback from current main succeeded. Current report blob: `5260d0d9141dca22cbced7002bf876d942dca627`.
- `j.txt` remains unchanged at blob `2539ded92b4f009a6e123df2ecd36fa98def0aa7`.

### Confirmed Pointer root children and their layout
- Root `UMG_MiniMap_Pointer_C.WidgetTree.RootWidget` is `CanvasPanel_34`.
- `CanvasPanel_34.CanvasPanelSlot_2` contains `Panel_Track`; anchors stretch from default minimum (0,0) to serialized maximum (1,1), zero Right/Bottom offsets, Alignment=(0.5,0.5). This is the full-root track layer.
- `CanvasPanel_34.CanvasPanelSlot_3` contains `Panel_Select`; same full-root stretch anchors and zero Right/Bottom offsets.
- `CanvasPanel_34.CanvasPanelSlot_0` contains `Button_Track`; same full-root stretch anchors and zero Right/Bottom offsets.
- `CanvasPanel_34.CanvasPanelSlot_4` contains a separate `Pointer` CanvasPanel at centered min/max anchors=(0.5,0.5), Alignment=(0.5,0.5), fixed slot size 135×135 (serialized Right=135, Bottom=135; no AutoSize), ZOrder=1. This is the central/player marker panel, **not** the off-screen arrow layer.
- `CanvasPanel_34` itself has no parent CanvasPanelSlot because it is the Pointer WidgetTree root.

### Track and arrow composition
- `Panel_Track` is initially `Collapsed` and `RenderOpacity=0`; Lua changes its visibility when the target is off-map.
- `Panel_Track.CanvasPanelSlot_1` contains `Panel_Arrow`, stretching it across the full `Panel_Track` area (anchors min default (0,0), max (1,1), zero Right/Bottom offsets, Alignment=(0.5,0.5)).
- `Panel_Arrow` is initially `Hidden`. It owns exactly the serialized arrow image slots 0 and 2.
- `Panel_Arrow.CanvasPanelSlot_0` contains the real `Img_Track_Arrow`: centered anchors min/max=(0.5,0.5), Alignment=(0.5,0.5), AutoSize=true, serialized Top=70, Right=125, Bottom=37.5 (Left omitted/default). As established by the previous material/texture probe, this is the image whose brush uses `M_UIFX_BigMap_6` and ultimately `Img_BigMap_Arrow_1`. Its Brush.ImageSize is 60×48 and RenderTransform Scale=(1,5), Angle=180°.
- Do not interpret Right=125 / Bottom=37.5 as the arrow image width/height: this slot is AutoSize and its desired image size comes from the brush/material.
- `Panel_Arrow.CanvasPanelSlot_2` contains `Img_Track_Arrow_1`, a different 152×152 brush asset from the earlier trace; it is not the off-screen direction arrow. It also uses centered anchors/alignment and AutoSize=true, with Right=125, Bottom=37.5.
- `Panel_Track.CanvasPanelSlot_0` contains `Img_Track` and is a full-parent stretch slot.
- `Panel_Track.CanvasPanelSlot_2` contains `Img_Track_1`, with maximum anchors=(1,1), zero Right/Bottom offsets, AutoSize=true.
- `Panel_Track.CanvasPanelSlot_3` contains `Img_Track_2`, AutoSize=true, with offsets Left=-4, Top=-4, Right=-5, Bottom=-5 and maximum anchors=(1,1).
- `Panel_Track.CanvasPanelSlot_6` contains `Img_Track_3`, fixed centered anchors=(0.5,0.5), serialized Right=88 and Bottom=88 (88×88 fixed slot size; no AutoSize flag serialized).
- `Panel_Track.CanvasPanelSlot_7` contains `Img_Track_4`, AutoSize=true, maximum anchors=(1,1), offsets Left=29, Top=29, Right=-59, Bottom=-59.
- `Panel_Track.CanvasPanelSlot_1` and its full-parent relationship to Panel_Arrow confirm that the arrow is positioned in the same full local track coordinate space as the edge/track layers.

### Desired-size limitation and next probe
- The main BigMap's `FramePointer.CanvasPanelSlot_0` still uses AutoSize=true and places the Pointer widget centered at (1280,720), but neither the Pointer CDO nor the root CanvasPanel JSON exports an explicit Width/Height/DesiredSize.
- Epic's official `SCanvas::ComputeDesiredSize` API description says a canvas panel's desired size is based on the space required by its children while respecting their desired sizes and layout options: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Slate/Widgets/SCanvas/ComputeDesiredSize?application_version=5.3. Consequently, the root desired size cannot be safely inferred from the 135×135 central marker alone; inspect each child image's Brush.ImageSize and the contents/slots of `Panel_Select` and the central `Pointer` panel, with visibility and AutoSize taken into account.
- Next inspect already-exported JSON for `Img_Track`, `Img_Track_1` through `Img_Track_4`, `Img_Select`, `Img_Select_1`, `point`, `Radius`, `Pointer`, `Panel_Select`, `Button_Track`, and their CanvasPanel child slots where applicable. No rebuild should be necessary if those objects were included in the existing export.
- Do not infer the 2560×1440 map root from the (1280,720) pointer center offset. No Swift HUD, live reader, Lua, or runtime widget has been changed in this work cycle.


## 85. Pointer images, center marker, and button layer dimensions exported — 2026-12-20

### User-supplied result and preservation
- The user's 05:02:20 terminal output, including the complete JSON objects printed by `find -exec cat`, is preserved at `archive/reports/probes/SilverPalace_BigMap_Pointer_Images_And_Center_Layout_Trace_20261220.txt`.
- Report readback from main succeeded; current report blob: `44fd71e2831c20ed155fe592e921ff0898680c0f`.
- `j.txt` remains unchanged at blob `2539ded92b4f009a6e123df2ecd36fa98def0aa7`.

### Confirmed central player marker (not the off-screen arrow)
- The main BigMap `UMG_BigMap_C.WidgetTree.Pointer` instance is a `UMG_MiniMap_Pointer_C` whose outer WidgetTree is the BigMap; its slot is `FramePointer.CanvasPanelSlot_0`, visibility `HitTestInvisible`.
- Inside the pointer widget, `CanvasPanel_34.CanvasPanelSlot_4` contains a separate `Pointer` CanvasPanel at centered anchors/alignment=(0.5,0.5), fixed size 135×135 (Right=135, Bottom=135), ZOrder=1.
- The inner `Pointer.CanvasPanelSlot_1` contains Image `point` with AutoSize=true and center anchors/alignment=(0.5,0.5); offsets Left=-1, Right=125, Bottom=37.5 (Right/Bottom are not its explicit dimensions because AutoSize is enabled).
- `point` has Brush.ImageSize=135×135 and uses texture `/Game/UI/Common/Atlas/Sprites/MainModule/MainModule_BigWorld/BW_SmallMap/MiniMap/UPData/img_map_arrow`. This is the center/player marker asset, **not** the off-screen direction arrow texture `Img_BigMap_Arrow_1`.
- The same central `Pointer` CanvasPanel contains `View` through centered anchors/alignment with fixed 125×125 slot (Right=125, Bottom=125). `View.CanvasPanelSlot_0` contains `Radius`, whose brush is 125×125 and resource is `img_map_zhishi`. Neither is the external/off-screen direction arrow.
- The central pointer region therefore has a 135×135 fixed panel, with a 135×135 player marker image and a 125×125 view/radius layer. These values do not, on their own, prove the full root pointer widget's computed desired size.

### Other image/button brush sizes and visibility
- `Button_Track` is a child of `CanvasPanel_34` in the full-parent stretch slot `CanvasPanel_34.CanvasPanelSlot_0`. Its normal/hover/pressed style brush sizes are each 40×40; each tint alpha is 0.0. These style sizes are not the slot's final geometry because the button slot is full-parent stretched.
- `Panel_Select` is initially `Collapsed`. Its child `Img_Select` uses `Img_BigMap_Select_1`, brush 152×152, and `Img_Select_1` uses `Img_BigMap_Select_2`, brush 152×152 with RenderOpacity=0.
- `Img_Track` is a 150×150 brush using `bg_map_prompt_01`, but is initially `Collapsed`.
- `Img_Track_1` uses `Img_BigMap_Bg_5`, brush 88×88, RenderOpacity=0.
- `Img_Track_2` uses `Img_BigMap_Select_5`, brush 168×168. It belongs to `Panel_Track`, whose slot has AutoSize=true and maximum anchors=(1,1), offsets Left=-4, Top=-4, Right=-5, Bottom=-5.
- `Img_Track_3` uses `Img_BigMap_Bg_5`, brush 88×88, RenderTransform Scale=(1.4,1.4), RenderOpacity=0.
- `Img_Track_4` uses `Img_BigMap_Select_5`, brush 168×168, RenderOpacity=0.
- `Img_Track_Arrow_1` uses `Img_BigMap_Select_1`, brush 152×152; it is a separate overlay inside `Panel_Arrow`, not the off-screen direction-arrow graphic.
- Authentic off-screen image remains `Img_Track_Arrow`: brush 60×48, resource material `M_UIFX_BigMap_6`, whose BaseColor texture was already proven to be `Img_BigMap_Arrow_1`; its RenderTransform is Scale=(1,5), Angle=180°.
- `Panel_Track` is initially `Collapsed` and becomes `SelfHitTestInvisible` when the Lua target is outside the rectangle; `Panel_Arrow` is initially `Hidden`. Thus the root widget's auto-desired-size path may need to be considered in the off-map visibility state, not just its default state.

### Desired-size conclusion and limits
- `FramePointer.CanvasPanelSlot_0` has AutoSize=true, so the BigMap places the pointer widget using that widget's computed desired size rather than a fixed slot width/height. Epic's UCanvasPanelSlot API explicitly defines AutoSize as using the widget's desired size: https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/class/CanvasPanelSlot.
- Epic's `SCanvas::ComputeDesiredSize` docs state the panel desired size is based on the space required to arrange child widgets, respecting their desired sizes and layout-related options: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Slate/Widgets/SCanvas/ComputeDesiredSize?application_version=5.3.
- Do not equate any single brush size (168×168, 152×152, or 135×135) with the full `UMG_MiniMap_Pointer_C` desired size. The three top-level root children `Panel_Track`, `Panel_Select`, and `Button_Track` use stretch anchors, while the central `Pointer` panel is fixed 135×135; the nested panels' child layouts and their visibility can affect the desired-size calculation according to the Slate Canvas layout rules. The precise computed size is still **not proven** from these exported JSON records alone.
- The parent BigMap pointer placement remains an alignment-centered auto-size widget at local position (1280,720) inside the full-size `FramePointer` layer. No evidence yet establishes the main map root canvas as exactly 2560×1440.
- Next inspect `WidgetTree.View.json` and `View.CanvasPanelSlot_0.json` (plus any additional `View.CanvasPanelSlot_*` records). This closes the last uninspected nested center subpanel; then decide whether the serialized layout is sufficient to calculate the root desired size or whether an actual Slate prepass/runtime geometry measurement is required. Do not invent a size.
- No Swift HUD, live reader, Lua, or runtime widget has been changed in this work cycle.


## 86. View / Radius subpanel confirmed collapsed; no missing root-size evidence — 2026-12-20

### User-supplied result and preservation
- The user's 05:06:24 terminal output, including both complete JSON objects (`View` and `View.CanvasPanelSlot_0`), is preserved at `archive/reports/probes/SilverPalace_BigMap_Pointer_View_Radius_Layout_Trace_20261220.txt`.
- Report readback from main succeeded; current report blob: `4e0193e40c88c2396cff66f34883b7190bf739df`.
- `j.txt` remains unchanged at blob `2539ded92b4f009a6e123df2ecd36fa98def0aa7`.

### Confirmed nested View geometry
- `View` is a child of the central `Pointer` CanvasPanel via `Pointer.CanvasPanelSlot_2`; that parent slot is centered with fixed 125×125 offsets.
- `View` has exactly one exported child: `Radius` in `View.CanvasPanelSlot_0`.
- `View` initial visibility is `Collapsed`. Its child `Radius` slot is centered at min/max anchors=(0.5,0.5), Alignment=(0.5,0.5), AutoSize=true, offsets Left=1, Top=-44, Bottom=37.5 (Right omitted/default). The slot does not specify a fixed width or height.
- `Radius` brush is 125×125 and references `img_map_zhishi` (already recorded in section 85). This is an auxiliary central radius/view overlay, not `Img_BigMap_Arrow_1`.
- Because `View` is initially Collapsed, this branch is not a visible contributor to the initial pointer display. If runtime Lua or animation changes its visibility, its later layout state may differ; no such state change is established by this JSON result.

### Desired-size / research status
- The View branch is now fully traced, and it does not supply a new explicit size for the outer `UMG_MiniMap_Pointer_C`.
- The authentic off-screen arrow remains `Img_Track_Arrow` in `Panel_Arrow`, whose parent track and arrow panels are full-parent stretched. The separate center `point` / `View` / `Radius` branch is not the arrow.
- The serialized Pointer root still has no explicit Width/Height/DesiredSize. The BigMap root still has no explicit design-size metadata in the extracted WidgetTree / generated class / CDO JSON. Do not equate any inner brush size or the 1280×720 centered placement with the full map viewport dimensions.
- At this point another indiscriminate JSON dump is unlikely to resolve the question. The correct remaining evidence is either (a) an explicit size constraint/desired-size property in a different parent/widget metadata path or (b) actual runtime Slate geometry after a layout prepass, for the root BigMap canvas and the Pointer widget instance. The runtime measurement must be read-only and should record `CanvasPanel_Map`, `FramePointer`, `Pointer`, and `CanvasPanel_34` allotted/local geometries in the same frame.
- No Swift HUD, live reader, Lua, or runtime widget has been changed in this work cycle.


## 87. BigMap viewport and Pointer Canvas Desired Size statically derived — 2026-12-20

### Durable derivation report
- Full calculation, evidence references, equations, and limits: `archive/reports/probes/SilverPalace_BigMap_Slate_DesiredSize_Static_Derivation_20261220.md`.
- Report readback from main succeeded; blob `76ab967278c5deccafebe9702e839a6227076e21`.
- This section supersedes the earlier open question in §86 about whether further indiscriminate JSON dumps could establish the Pointer size. The existing JSON + the Slate desired-size contract are enough for a strong static layout calculation.

### Viewport source and BigMap correlation
- Preserved Lua trace `archive/reports/probes/SilverPalace_BigMap_UpdatePointer_Lua_Probe.txt` (blob `715005edb02aa9ec6077568d9be18b542a4020af`) shows `BigMapUpdate` calls `UpdateViewSize` before `UpdatePointer`.
- `UpdateViewSize` obtains `UWidgetLayoutLibrary.GetViewportSize(World)`, divides by `GetViewportScale(World)`, assigns `self.ViewSize`, sets `self.ViewPos=self.ViewSize/2`, and calls `self.MapView:SetSpecifyMapWidgetSize(self.ViewSize)`.
- The strict existing core snapshot (captured 2026-12-18; report `archive/reports/probes/SilverPalace_Core_MapStatus_Candidate_Verification_20261219.txt`, blob `50600f0c4be63baf03785b1aba7349e7dc7d2a3f`) identifies genuine configured `SPMapStatus` objects. Raw MapType 1 has `MapWidgetSize=2560×1440`; raw MapType 2 has 275×275. The Lua modules reference BigMap and MiniMap enum names, but the numeric enum constants are not directly resolved. Hence 2560×1440 is a **high-confidence BigMap correlation in that captured snapshot**, not a universal hardcoded size and not proof of the current live viewport.
- The exact `SetSpecifyMapWidgetSize` → `USPMapStatus::SetMapWidgetSize` implementation bridge has not yet been statically traced. The Lua viewport formula and core MapWidgetSize value agree; keep this as corroborating evidence, not a fully proven native binding.

### Pointer CanvasPanel desired-size calculation
- The Main BigMap root is `CanvasPanel_Map`; its child `FramePointer` stretches to the root bounds.
- Main BigMap's non-`_2K` Pointer instance is centered at local position (1280,720), Alignment=(0.5,0.5), `AutoSize=true`.
- Pointer class WidgetTree root is `CanvasPanel_34`.
- Direct children of `CanvasPanel_34`:
  - `Panel_Track`: full-parent stretch;
  - `Panel_Select`: full-parent stretch;
  - `Button_Track`: full-parent stretch;
  - central `Pointer` CanvasPanel: centered anchors/alignment, fixed 135×135 (Right=135, Bottom=135), no AutoSize.
- Epic's UCanvasPanelSlot docs say AutoSize uses the widget's desired size: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/UMG/Components/UCanvasPanelSlot?application_version=5.5.
- Epic's SCanvas docs describe Desired Size as the space required to arrange children with respect to their desired sizes and layout: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Slate/Widgets/SCanvas/ComputeDesiredSize?application_version=5.3.
- Epic Slate engineer's July 13, 2026 explanation states full-stretch canvas children have no meaningful desired size during prepass and are ignored; since canvas children can overlap, the estimate can be based on the largest child with a desired size: https://forums.unrealengine.com/t/potential-bug-in-sconstraintcanvas-computedesiredsize/2743127.
- Applying that contract to this exact slot tree gives an **expected `CanvasPanel_34` Desired Size of 135×135**. The stretched PanelTrack/PanelSelect/ButtonTrack do not drive desired size; the sole fixed-size direct child is the 135×135 central Pointer panel. Main BigMap's FramePointer AutoSize slot should therefore allocate the 135×135 Pointer widget.
- For the 2560×1440 saved-core viewport correlation, the expected pointer outer rect is X=1212.5..1347.5, Y=652.5..787.5, centered at (1280,720). This is a static Slate-layout calculation, not a measured live geometry sample.

### Authentic arrow local placement
- `Panel_Track` and nested `Panel_Arrow` both stretch across the complete 135×135 Pointer local area.
- Authentic `Img_Track_Arrow` is the 60×48 brush using `M_UIFX_BigMap_6` → `Img_BigMap_Arrow_1`, with RenderTransform Scale=(1,5), Angle=180°.
- Its centered AutoSize slot has Left default 0, Top=70, and Alignment=(0.5,0.5). Therefore its image center is offset (0,70) from the PanelArrow center before PanelTrack rotation. Right=125 / Bottom=37.5 are not the image dimensions because AutoSize is enabled.
- Lua rotates PanelTrack by `TargetAngle-90°`. In the y-down coordinate system, this transforms the center offset to `(70 cos(TargetAngle), 70 sin(TargetAngle))`. The user-confirmed upward source art, image's own 180° transform, and parent rotation combine to the already confirmed final arrow direction vector `(cos(TargetAngle), sin(TargetAngle))`.
- Nominal transformed image extent is 60×240 from brush 60×48 and scale (1,5), before rotation. Do not remove the 180° image transform or add another corrective 90°.

### Measurement status and next action
- No live process attach/read occurred in this step. No live `GetCachedGeometry`, `GetLocalSize`, or `GetDesiredSize()` result is claimed.
- The 135×135 Pointer size is a high-confidence static desired-size derivation; the 2560×1440 map viewport is a captured-core BigMap correlation backed by the Lua viewport formula. If later required, a live Slate geometry sample can validate these calculations, but it is no longer necessary to guess the widget geometry or to continue dumping unrelated JSON objects.
- No source code, Swift HUD, live reader, Lua, IDB, or runtime widget changed in this step.
- `j.txt` remains unchanged at blob `2539ded92b4f009a6e123df2ecd36fa98def0aa7`.


## 88. Swift HUD uses authentic BigMap 80% edge indicator geometry — 2026-12-20

### Implementation committed

- `archive/source/hud/SilverPalaceHUD.swift`
  - Commit: `d05145a8de4e56b612cd2b87924f44db2af226ba`
  - Blob: `9b6b69577a4f33bb196130ec9c2142e9524b1b70`
- `archive/source/hud/run_live_map_hud.sh`
  - Final launcher commit: `ec092a51d192c123dbe85a4042e715304e2b94f5`
  - Blob: `4bacf68fb39283afb481509d00cec2ccd3f4daaa`
  - The launcher pins the HUD/reader source download to the Swift source commit above.
- `archive/docs/HUD_README.md`
  - Blob: `cc2b77430af2bd2010c71bde01860ccf2eda84ae`
- Existing C reader remains byte-for-byte unchanged:
  - `archive/source/tools/sp_live_position_reader.c` blob `f07eea9392ed73dfcc9f6ea7f48e6e878a60f4d7`.
  - JSON sample fields and the existing 200 ms poll path are unchanged.

### Newly confirmed BigMap rectangle ratios

- Raw map table/config export `archive/reports/probes/SilverPalace_Map_UI_TableData_Blueprint_Trace.txt`, blob `e6d5ebb56f9a042667165d6fc6ba1fa599477e33`, contains the `c_mapconfigtable.data` BigMap context with `RectLengthRatio=0.8` and `RectWidthRatio=0.8` (report lines around 110668–110674).
- Native `USPMapSystem_CalcRectIndicator` report `archive/reports/ida/SilverPalace_BigMap_CalcRectIndicator_Trace.txt`, blob `0d2001ead2835a6aa6a5f361597a4f33f7831dd3`, confirms the algorithm:
  - center at (centerX,centerY);
  - half-width = widgetWidth × RectLengthRatio / 2;
  - half-height = widgetHeight × RectWidthRatio / 2;
  - if target is outside, intersect the ray from the center to the target with the nearest rectangle edge;
  - angle is the target vector angle from +X, in degrees.
- Therefore the BigMap indicator rectangle is 80% of the widget width and 80% of its height, with 10% inset on each side.

### Swift HUD behavior now implemented

- The existing full-map world-to-image projection remains unchanged.
- The HUD projects that map point through its current zoom/pan image transform.
- If the projected point is inside the centered 80%×80% rectangle, it draws the existing player marker at the exact projected point and hides the off-screen arrow.
- If outside, it places the marker at the same ray/rectangle intersection and draws a separate edge arrow using the exact `Img_BigMap_Arrow_1.png` texture.
- The arrow composition follows the exported non-`_2K` UMG widget:
  - Brush 60×48;
  - RenderTransform scale=(1,5), producing a 60×240 drawn extent;
  - local radial offset 70 units, transformed to (70 cos A, 70 sin A);
  - image art points upward, own 180° and parent A−90° compose to the image rotation A+90° in the HUD's y-down view coordinates;
  - dimensions and radial offset are scaled relative to the captured BigMap reference viewport 2560×1440.
- The PNG is the exact BaseColor texture. The `M_UIFX_BigMap_6` material's shader distortion/dissolve treatment and animation are not reproduced in AppKit.
- The launcher copies the existing local asset:
  `~/SilverPalaceMapInventory/map_image_probe/ui_map_resources_expanded/SilverPalace/Content/UI/Common/Atlas/Icon/BigMap/Img_BigMap_Arrow_1.png`
  to `~/SilverPalaceHUD/img_bigmap_arrow_1.png`, then supplies it as the HUD's third argument. It fails with that exact restore path if the already exported PNG is absent. No broad asset extraction or new game export is requested.

### Verification performed

- GitHub read-back verified the final Swift, launcher, README, and unchanged C-reader blobs.
- Static source checks passed for:
  - both 0.8 ratios;
  - the 70-unit radial offset;
  - 60×240 arrow extent;
  - composed `TargetAngle+90°` source-image rotation;
  - preservation of existing main player sprite/yaw code;
  - passing the edge state to the status UI;
  - exact local PNG staging and third-argument launch.
- A standalone geometry calculation was checked against four cardinal directions:
  - right → edge (2304,720), angle 0°;
  - down → (1280,1296), angle 90°;
  - left → (256,720), angle 180°;
  - up → (1280,144), angle −90°.
  These are the expected 80% rectangle intersections for a 2560×1440 reference viewport.
- **Not yet built or run on the target Mac.** No AppKit compile or visual runtime test is claimed. The first local run is the integration test for actual image orientation, clipping, and sizing.
- No live process attachment/read, Lua edit, IDA write, or game modification was performed.

### Next action

With Silver Palace open in PlayCover, run the one-command launcher documented in `HUD_README.md`. It will build the HUD and reader, stage both already exported PNG assets, start the tracked reader session, and open the HUD. Inspect the new edge indicator when zoomed/panned so the player leaves the 80% rectangle; send the terminal output or a screenshot if the PNG path/build/rendering fails or its direction is inverted.


## 89. Correct HUD runtime feedback: restore true position, arrow orientation/proportions, and radius — 2026-12-20

### User feedback preserved verbatim
- `archive/reports/probes/SilverPalaceHUD_User_Runtime_Feedback_20261220.txt` records the user's complete report: the edge arrow points in the opposite direction, its artwork is too stretched, the expected circle is missing, and the HUD's player location is now wrong.

### Confirmed regression in the previous Swift port
- Comparing commit `d05145a8de4e56b612cd2b87924f44db2af226ba` with its parent and its diff proves the world-to-map formula itself was not changed.
- The regression was in `draw(_:)`: when the projected player point left the 80%×80% inner rectangle, the new code moved the main player marker from `current.target` to `current.placement.point`. That substituted the clipping intersection for the real player coordinate. The edge indicator must not overwrite the actual location.
- Correct behavior: draw the radius and player marker at `current.target` unconditionally; when outside the inner rectangle, draw only the separate off-screen arrow at `current.placement.point`. The outer map clip hides the true marker naturally if it is beyond the visible map canvas.
- The previously established world projection constants and formulas remain unchanged: image 10240×8192, world center (95852.1902,75424.9497), PixelSizeRate 39.0625. The C reader and JSON schema are unchanged.

### Corrective implementation now committed
- `archive/source/hud/SilverPalaceHUD.swift` now:
  - keeps the main player marker at the exact projected location;
  - draws the exact `img_map_zhishi` radius texture at the true location, behind the marker (125×125 logical reference brush);
  - uses a vector circle fallback if that PNG cannot be loaded;
  - draws the off-screen arrow independently at the clipped 80% rectangle intersection;
  - preserves the 60×48 brush proportions rather than stretching to 60×240;
  - flips the arrow draw rotation by 180° from the first AppKit result (`TargetAngle−90°` rather than `TargetAngle+90°`).
- The arrow rotation and circle visibility are corrections based on the user's actual runtime report; they have **not** yet been visually re-tested on the target Mac.
- The authentic arrow material's shader distortion/dissolve treatment remains unavailable in the BaseColor-only image.

### Repository commits
- Swift source + raw user feedback report: commit `06e0002e1a47a98e9f65489609543893704bcb28`.
- The launcher/README/worklog update is committed separately so the launcher can pin the immutable Swift source commit above.
- The launcher passes the radius PNG as the fourth HUD argument and falls back to the vector ring if the existing export is absent.
- Existing C reader source is preserved byte-for-byte; no changes to reader offsets, live-memory chain, or JSON schema.

### Verification status
- Source-level checks are required for exact true-position drawing, separate edge arrow, 60×48 aspect, corrected angle, radius asset loading, and launcher argument staging.
- Do not claim a macOS Swift build or visual runtime test. Neither has been performed here.
- After the user runs the one-command launcher, compare the true player marker to the map location at 1:1 first, then verify the edge arrow after panning/zooming past the 80% rectangle.


## 90. Second HUD runtime failure: BaseColor square and map alignment still unverified — 2026-12-20

### Latest user feedback preserved
- Exact feedback is archived at `archive/reports/probes/SilverPalaceHUD_Square_Arrow_And_Position_Still_Wrong_Feedback_20261220.txt`.
- Report commit: `5f4da5b6d31e20b79a516e6ee44c8c6b0247bc8b`.
- The user confirms that after the attempted correction the off-screen arrow is rendered with a square/background and the player's displayed map position is still wrong. The implementation therefore does not meet the acceptance criteria.

### Confirmed arrow-rendering mistake
- The exact off-screen arrow is rendered in-game by `Img_Track_Arrow` using material instance `M_UIFX_BigMap_6`, not by drawing a standalone PNG.
- The material instance's confirmed inputs include `BaseColorTexture=Img_BigMap_Arrow_1`, `DistortionTexture=T_FX_Mask_707`, and `DissolveTexture=T_UIFX_Noise_003`; it is translucent/unlit and has additional UV/distortion/dissolve parameters.
- Current Swift source decodes `Img_BigMap_Arrow_1.png` directly into an `NSImage` and draws the BaseColor texture without evaluating the material's opacity/distortion/dissolve graph. This is not equivalent to the game's material output and explains why a rectangular texture canvas can become visible.
- Do not add more angle/size corrections to this raw BaseColor path. First reproduce/export the material's final RGBA result, including its opacity mask, or do not draw this texture as a finished arrow.
- The original widget also uses brush 60×48, RenderTransform scale=(1,5), Angle=180°, and local Top=70 offset. These are separate from the material output; the current Swift implementation does not reproduce the material shader.

### Confirmed player-circle/marker distinction
- The central player marker is the `point` image using `img_map_arrow`, with a 135×135 UMG brush inside a fixed 135×135 center panel.
- The separate 125×125 `Radius` image uses `img_map_zhishi` but lives under `View`, which is serialized as `Collapsed` in the initial widget state.
- Therefore `img_map_zhishi` is not proven to be the always-visible circle the user expects. Do not claim that forcing this collapsed branch visible reproduces the original widget. Re-check the user's intended circle against the actual central marker layers before adding another substitute.
- Current Swift still draws the central `img_map_arrow` texture at a fixed ~23-point marker size rather than deriving the 135×135 UMG brush size from the actual pointer/widget coordinate space.

### Confirmed map-position calibration gap
- Swift still hardcodes the static snapshot values `MapImageOriginSize=10240×8192`, `MapCenter=(95852.1902,75424.9497)`, and `PixelSizeRate=39.0625`, then normalizes that atlas coordinate directly over whatever image path the user selected.
- The existing core report establishes those values for high-confidence configured MapType 1/2 objects in the captured 2026-12-18 snapshot. It does not establish that the user's selected assembled PNG has the same full extent, origin, orientation, or crop.
- Worklog §20 explicitly left this as an open gate: the prior Lua trace described an apparent assembled-image grid discrepancy (6×4 versus C_MapTable TileRowNum=8 and TileColNum=10). The later statement that the user obtained the complete image does not by itself prove a one-to-one 10240×8192 atlas mapping.
- The current README's aspect-ratio check is insufficient: equal aspect ratios do not prove equal geographic extents or matching origin.
- Consequently, no marker-location correction has been proven. Do not alter the C reader or shift map coordinates by guesswork. First establish the selected image's actual pixel dimensions and geographic/atlas extent against the runtime origin, or obtain enough confirmed tile/map-origin metadata to derive the crop/scale/translation.
- The C reader still reads RootComponent XYZ from the existing first WorldContext/first LocalPlayer chain at RootComponent+0x210. Its source is unchanged. The user's report alone does not distinguish an incorrect raw XYZ sample from a correctly read XYZ projected onto the wrong image; do not claim either cause is confirmed without comparing the JSON sample and game/map coordinates.

### Current change boundary and next step
- No Swift, C reader, Lua, or game asset was modified in response to this second failure.
- Before a new HUD code change: inspect the saved material instance trace and parent material/shader evidence; inspect the actual local map image's existing provenance/assembly metadata without repeating image extraction; then implement only what those sources prove.
- Validate the marker at 1:1 with a known in-game world position and a matching atlas point before re-enabling or presenting the off-screen arrow as complete.


## 91. Restored the pre-edge-indicator HUD baseline after user correction — 2026-12-20

### User correction preserved
- Exact new statement saved verbatim at `archive/reports/probes/SilverPalaceHUD_User_Says_Previous_Position_Worked_20261220.txt`.
- The user explicitly states that player location worked before the recent HUD changes. This supersedes the earlier speculative explanation that the map PNG extent was necessarily the cause of the reported regression.

### Historical source comparison
- The last pre-edge-indicator HUD source is commit `7befd1c6d7b1d6de90f4fd64b279e4434d4ada6c`, Swift blob `fc43728c75c43c17727bf1044ee57a604ebe4d57`.
- The old source uses the same world-to-map projection constants/formula retained by later versions, but restores the prior in-map visibility rule and marker drawing path. It does not clamp the player's marker to an edge or draw it outside the map.
- The C reader source is byte-for-byte identical between the historical baseline and current main: `f07eea9392ed73dfcc9f6ea7f48e6e878a60f4d7`.
- The previous edge-arrow implementation added independent marker/radius/edge rendering on top of the working marker. The raw BaseColor arrow did not reproduce the game's material output and is not safe to display as a finished icon.

### Recovery applied
- Restored `archive/source/hud/SilverPalaceHUD.swift` to the exact pre-edge-indicator source blob `fc43728c75c43c17727bf1044ee57a604ebe4d57`.
- Restored `archive/source/hud/run_live_map_hud.sh` to the matching launcher content from the commit immediately before the edge-arrow feature; it pins the immutable baseline source revision `7befd1c6d7b1d6de90f4fd64b279e4434d4ada6c` and retains the managed, identity-checked reader start/stop lifecycle.
- Updated `archive/docs/HUD_README.md` to accurately state that the broken edge-arrow and guessed radius overlay are disabled.
- The raw `Img_BigMap_Arrow_1` BaseColor texture is no longer staged or drawn. The original MiniMap player sprite and yaw behavior remain.

### Commits and validation
- User statement report commit: `4bbf59c545c886ff691e0dd26839236494437639`.
- Restored Swift source commit: `2ff5742a1e49e604df298d9d1d37c522c1b90364`.
- Matching launcher commit: `0f67a2f462298aef4a9e43db39e908a84873cdcc`.
- README update commit: `7ecdcd37969be1d24683c179e4416977e8658c49`.
- No target-Mac Swift build or visual runtime test has occurred here. This is a rollback to the historical pre-edge-indicator source, not a claim that the Mac run has already passed.
- Next local validation: run the existing one-command launcher and first check the player marker at the position where it previously displayed correctly. Keep the off-screen arrow disabled until its material output is correctly reproduced.


## 92. Restored pre-edge HUD baseline still fails in user's runtime — 2026-12-20

### User result preserved verbatim
- Raw report: `archive/reports/probes/SilverPalaceHUD_User_Reports_Restored_Baseline_Still_Broken_20261220.txt`.
- Blob: `9f32a31c75fbf52c39f61602d70af25347726f2a`; initial archive commit: `2955cbe6bff68e2e528fee17e62b3d557502b204`.
- The user explicitly reports that the restored pre-edge-indicator version is also nonfunctional. Therefore the rollback commit `7befd1c6d7b1d6de90f4fd64b279e4434d4ada6c` must no longer be described as a working baseline; it is only a historical source snapshot.

### State verified before further diagnosis
- Current `main` before this worklog append: `2955cbe6bff68e2e528fee17e62b3d557502b204` (contains the raw feedback report).
- HUD Swift blob: `fc43728c75c43c17727bf1044ee57a604ebe4d57`; launcher blob: `fa40ec3419e3d0d6c0701c5657566bfb5ff6fdac`; C reader blob: `f07eea9392ed73dfcc9f6ea7f48e6e878a60f4d7`.
- Recursive tree count 198, `truncated=false`; root exactly `archive/` and `j.txt`; `j.txt` blob unchanged at `2539ded92b4f009a6e123df2ecd36fa98def0aa7`.
- No target-Mac build, live JSON sample, or runtime screenshot has been supplied in this report. Do not claim a visual/runtime diagnosis yet.

### Investigation directive
- Stop calling the historical pre-edge source a working version. The next diagnosis must compare the complete input/output path and historical known-good observations, not merely confirm that the C reader file hash stayed unchanged.
- In particular, separately validate (1) live reader XYZ freshness and process identity, (2) map/world constants and coordinate convention, (3) image identity/orientation/crop, (4) Swift's mapping to the image rect, and (5) which exact local HUD/reader binaries the launcher replaced or reused.
- Do not change projection constants or reader offsets without new evidence. First inspect available historical user runtime reports and the exact Swift/launcher diffs.


## 93. Root cause not yet isolated; restored source still assumes unverified image extent — 2026-12-20

### Source comparison
- Historical first map-marker source from commit `09466e922b015fb7cbb7951d1976f8a6f1100a56` has the same hardcoded `MapImageOriginSize=10240×8192`, `MapCenter=(95852.1902,75424.9497)`, `PixelSizeRate=39.0625`, and the same linear map-origin formula as restored source blob `fc43728c75c43c17727bf1044ee57a604ebe4d57`.
- The restored source therefore restores a historical implementation snapshot; it does not independently restore/verify the old map-image calibration or runtime input state.
- The source maps normalized atlas coordinates directly over the currently selected CGImage. It reports the image dimensions and compares only aspect ratio against 10240:8192; equal aspect ratio cannot establish full geographic extent, crop, translation, or orientation. The unresolved tile-grid discrepancy recorded in §20 remains relevant.

### Reader/launcher lifecycle review
- C reader remains byte-for-byte unchanged at blob `f07eea9392ed73dfcc9f6ea7f48e6e878a60f4d7`.
- `start_reader_root.sh` reuses a saved reader session when the reader PID/start identity/command line match and JSON contains `status=ok`. This reuse path does not compare the saved target game PID against the currently discovered `SilverPalaceClient` PID, and does not parse the JSON `pid` / freshness before returning “already active”. This is a concrete lifecycle validation gap, not yet proof that the current wrong marker is caused by a stale/wrong game process.
- `run_live_map_hud.sh` does not enforce a singleton HUD process. An orphaned previous HUD could coexist with a newly launched HUD; no evidence currently confirms that this happened on the user's Mac.

### Corrections and validation boundary
- Updated `archive/docs/HUD_README.md` to state that the restored pre-edge source is not a validated working build and the user's latest test still reports incorrect position. New README blob: `2c6f1c11b4757b9887ff54d9be119c738265f3e4` before the worklog update, with corrected content read back in commit `b176286ceca2c97b95f079d77c602068da3ac8bd`.
- Current source blobs inspected: Swift `fc43728c75c43c17727bf1044ee57a604ebe4d57`, launcher `fa40ec3419e3d0d6c0701c5657566bfb5ff6fdac`.
- No production Swift or C reader changes were made. No target-Mac build/run, live JSON sample, current process list, selected-image path/dimensions screenshot, or visual alignment measurement is available. Root cause remains unconfirmed.

### Next step — one read-only synchronized capture
- Collect current `/tmp/sp_live_position.json`, all `SilverPalaceClient` / `sp_live_position_reader` / `SilverPalaceHUD` PIDs and command lines, and local Swift/HUD/reader hashes in one read-only command.
- Capture the HUD screenshot at the same time so its displayed raw X/Y/Z, selected image filename/pixel dimensions, marker position, and zoom/pan state can be compared with the JSON sample.
- Classify first: wrong PID/raw XYZ or stale session => fix reader lifecycle only; correct/current raw XYZ but wrong marker => calibrate image extent/origin/axis against the actual selected PNG. Do not edit projection constants, reader offsets, or marker geometry before this split is established.


## 94. Runtime diagnostic: source identity and live reader confirmed; image alignment remains open — 2026-12-20

### User report preserved verbatim
- Raw diagnostic: `archive/reports/probes/SilverPalaceHUD_Runtime_Diagnostic_20261220_055028.txt`.
- Blob: `8699e2a577769f4ffbe2b474080d87c27091b937`; report includes local source/binary hashes, installed helper metadata, process list, JSON sample, and full reader log output.

### Exact local source identity verified
The SHA-256 values below were recomputed from the checked-in source file contents and exactly match the user's local hashes:
- Swift `SilverPalaceHUD.swift`: `aa4f72de9e2dd3e6d43efef4697305428ec424d87b1d5b3b48f8eaf30a05db0c` (Git blob `fc43728c75c43c17727bf1044ee57a604ebe4d57`).
- C `sp_live_position_reader.c`: `6b755660cd25b4b8dcfa77e4812a3084af9cfd8cb62b8ad82d0f2068f19095d3` (Git blob `f07eea9392ed73dfcc9f6ea7f48e6e878a60f4d7`).
- Launcher `run_live_map_hud.sh`: `7648b062ab37c6241e17f7074c561215afae50888b228aab9978dc975162d1d2` (Git blob `fa40ec3419e3d0d6c0701c5657566bfb5ff6fdac`).
- Local compiled executable hashes are recorded in the raw report; the installed root-owned reader executable hash was not included, so byte-for-byte identity of the installed binary is not yet independently checked.

### Live reader/session evidence
- At capture time one reader process was listed: PID 26208, command `/Library/PrivilegedHelperTools/SilverPalaceHUD/sp_live_position_reader 48695 /tmp/sp_live_position.json`.
- Target PID 48695 was the running PlayCover `SilverPalaceClient` process. JSON `pid=48695` matches it.
- JSON reported `status=ok`, `sequence=29`, timestamp 2026-12-20 05:50:28 +0100, and X/Y/Z=(132148.800478393, 31306.885207434, 32429.001096098), yaw=9.693417810.
- Reader log confirms task-port acquisition, main-image header `0x1000C4000`, __TEXT vmaddr `0x100000000`, runtime slide `0xC4000`, and derived GameEngine slot `0x10D63F620`.
- Therefore this capture does not support a wrong/stale target PID or a failed reader session as the cause. It does not independently prove that the selected first WorldContext/LocalPlayer/Pawn is the avatar intended by the user; raw in-game position correlation remains a separate check.
- Multiple “Reader stopped” and startup blocks in the log are historical log content; only one active reader appears in the process list at the capture time. Do not infer multiple concurrent readers from these log lines.

### Position calculated in the existing static map-origin space
Applying the exact current Swift constants/formula to the JSON sample:
- `mapPixelX = 5120 + (X - 95852.1902) / 39.0625 = 6049.193223`.
- `mapPixelY = 4096 + (Y - 75424.9497) / 39.0625 = 2966.577549`.
- Normalized location = `(0.590741526, 0.362131048)`, approximately 59.07% across and 36.21% down a 10240×8192 atlas.
This is only the coordinate produced in the static atlas domain; it is not proof of correct registration to the selected PNG.

### Remaining evidence gap
- The pasted diagnostic contains no selected map-image pathname, pixel dimensions, image hash, or visual screenshot. The current reader/PID/source path is substantially validated; the unresolved branch is map image identity/extent/origin/orientation and/or whether the returned RootComponent position matches the in-game avatar.
- Next request should be narrowly scoped: discover the exact persisted `SilverPalaceHUD.MapImagePath` preference, then capture that image's dimensions/SHA-256 and obtain the HUD plus in-game BigMap view at the same player position. No image extraction should be repeated and no projection constants, reader offsets, or marker artwork should be changed yet.

### Repository state before this update
- `main` before worklog append: `43ce2f6f5240e87a3876132431d11190f948b17d`.
- Repository rules reread from `archive/docs/REPOSITORY_RULES.md` before saving; raw user diagnostic is present and read back at the exact blob above.


## 95. Selected map image is a 6×4 tile-sized candidate, not the full runtime atlas — 2026-12-20

### User result preserved verbatim
- Raw metadata output: `archive/reports/probes/SilverPalaceHUD_Selected_Map_Image_Metadata_20261220.txt`.
- Blob: `0e43aa88e4033629fb57eb0a7d70dac408e20118`.
- User explicitly declined screenshots; do not ask for HUD/in-game screenshots again. Continue from terminal metadata and existing asset/config evidence.

### Confirmed selected image metadata
- Persisted preference file: `~/Library/Preferences/SilverPalaceHUD.plist`.
- Selected image: `~/Desktop/SP_WP_map_candidate_6x4.png`.
- File exists; dimensions 4608×3072; SHA-256 `e1a55dafbb53ed7bb2fc146335f23ab8009c69307464a24d56d10e4caed8f14d`.
- Aspect ratio = 1.5. Runtime map origin is 10240×8192 (ratio 1.25). The selected PNG is 20% wider by aspect ratio and cannot be a uniform resize of the full runtime map-origin image.
- Dimensions are exactly 6×4 cells of 768×768. Prior `RESEARCH.md` and asset-inventory evidence records exactly 24 non-mask `SP_WP_*` textures, IDs `1000–1005`, `1020–1025`, `1040–1045`, and `1060–1065`, each 768×768. This makes a 6×4 composition from those 24 assets a strong explanation of the filename/dimensions, but the selected PNG itself was not available for pixel-level identity verification.

### Coordinate calculation against the current sample
Using the 05:50:28 reader sample from §94 and the current Swift formula:
- Runtime atlas pixel = (6049.193223, 2966.577549) in 10240×8192.
- Normalized = (0.590741526, 0.362131048).
- Current Swift's naive draw on the selected 4608×3072 image would therefore be at approximately (2722.136950, 1112.466581) image pixels, because it maps the normalized full-atlas coordinate across the entire selected bitmap.
- This is not a calibrated location. If the selected bitmap is a cropped/subset tile collection, its correct pixel coordinate requires the subset's tile origin/indices and world-space mapping.
- If, only hypothetically, each 768px tile is at the same 39.0625 world-units-per-pixel scale, the selected image spans 180000×120000 world units; this inference is not yet established because tile metadata and the active map config have not been decoded.

### Existing evidence connection
- `archive/docs/RESEARCH.md` sections 10.3 and 10.4 record 24 non-mask `SP_WP_*` textures at 768×768 and their four six-item ID groups.
- The TableData probe report records already-extracted local files:
  - `~/SilverPalaceMapInventory/map_image_probe/map_ui_parameter_trace_20261219_122601/TableData/SilverPalace_Content_TableData_Binary_Client_c_maptable.data` (2419 bytes).
  - `~/SilverPalaceMapInventory/map_image_probe/map_ui_parameter_trace_20261219_122601/TableData/SilverPalace_Content_TableData_Binary_Client_c_maptile_sp.data` (1736 bytes).
- Native/core map origin and world geometry are known, but the active MapCfgID / MapImagePath / tile subset layout has not yet been joined to this selected 6×4 candidate.

### Implementation conclusion
- Current Swift still draws a marker even when it detects the selected image aspect mismatch; the mismatch currently only changes the informational label. A marker rendered on this file must be treated as uncalibrated. README was updated to make this explicit (blob `0554cf01b36a83fbd60feaa73efb57fd48d06caf`).
- Do not change reader offsets, world-center constants, or replace map dimensions with 4608×3072. Do not stretch/crop the bitmap or invent a tile origin.
- Next useful data is the already-exported C_MapTable + C_MapTile_SP records, not another screenshot or image extraction. Decode their TileRowNum, TileColNum, TileSize, TileSheetName, tile indices/coordinates, and map config IDs; then match the 6×4 image composition to exact grid cells and derive the crop/world origin.

### Repository state before worklog append
- `main`: `8a2363faa0d0ad860e43bd857809b24770b8e3d1`.
- Repository rules reread from `archive/docs/REPOSITORY_RULES.md`; relevant worklog reread before this update.


## 96. TableData decode narrows the map-image subset; region placement still unproven — 2026-12-20

### User-supplied TableData identities
- The user pasted three local paths for each TableData export. All three `c_maptable.data` entries report size 2419 and SHA-256 `ca57e6b02670ccdae292adbad5e9a812db406d9949b12634640e9b06ea329937`.
- All three `c_maptile_sp.data` entries report size 1736 and SHA-256 `afaff336164659e790bd0642c972caff71203dde8719328ab784e1896906b418`.
- The interpreted metadata and decode are recorded in `archive/reports/probes/SilverPalace_Map_Tile_Config_Decode_20261220.md` (blob `bed892c0be5232f4861485772cb64d8a42603e3b`). That file records the three paths and matching SHA/size for each source. It is an analysis record, not a byte-for-byte copy of the full Base64 terminal transcript; the original pasted transcript remains in conversation context.

### Confirmed C_MapTable record ID 1
- `TileRowNum=8`, `TileColNum=10`; `TileSize=(1024,1024)`; therefore configured origin grid is 10 columns × 8 rows = 10240×8192.
- `PixelSizeRate=39.0625`; `MapCenterPosInWorld=(95852.190247,75424.949745,0)`.
- `RegionSheetName=C_MapRegionInfo_SP`; `TileSheetName=C_MapTile_SP`.
- `MapImagePath=/Game/UI/Common/Atlas/Sprites/CommonSubModule/MapUI/CBT2_Map/SP_WP_%d.SP_WP_%d`.
- This ties the earlier core map geometry to the exact table sheets and source texture path. It does not by itself identify the active MapCfgID or map region placement.

### Confirmed C_MapTile_SP rows
The decoded table array has record IDs 0–22. Only IDs 2–5 carry tile IDs. Their primary six-item sequences are:
- ID 2: 1000, 1001, 1002, 1003, 1004, 1005
- ID 3: 1020, 1021, 1022, 1023, 1024, 1025
- ID 4: 1040, 1041, 1042, 1043, 1044, 1045
- ID 5: 1060, 1061, 1062, 1063, 1064, 1065

Additional repeated-field values also occur: 10230, 10240, 10430, 10440, and 10630. Their meaning is unresolved; do not silently drop them or label them as LOD variants without evidence.
- The 24 primary IDs match the four six-item 768×768 non-mask texture groups already inventoried.
- This is consistent with the user's 4608×3072 selected PNG being a 6×4 composition of those tiles.
- It is not yet proven that C_MapTile_SP record IDs 2–5 are world-grid row numbers or that its ID_2–ID_7 columns represent map-grid columns. They may instead be region keys / region-to-tile lists.

### Coordinate implications and guardrails
- The 05:50:28 reader sample from §94 still maps to the full 10240×8192 atlas at (6049.193223, 2966.577549).
- A hypothetical crop with 1024-pixel source-grid origin (2,2), rescaled from 1024 configured tile units to 768 source texture pixels, would map this sample to about (3000.894917, 688.933162) in the 4608×3072 candidate. This is a hypothesis only; do not ship it or change Swift constants yet.
- Do not change reader offsets, center, pixel-rate constants, marker geometry, or the bitmap. Do not ask for screenshots or repeat image extraction; the user explicitly declined screenshots.
- The next required evidence is `C_MapRegionInfo_SP`, because MapTable record 1 explicitly names it as `RegionSheetName`. Decode its rows and join them to `C_MapTile_SP` to establish the four region positions and tile ordering. Then establish the active MapCfgID from the user's current WorldID / C_WorldData path before computing the final cropped projection.

### Repository state before this worklog append
- `main`: `e46362872f51d7f69c61e3b7dbc64ca557ac2f95`.
- Rules reread from `archive/docs/REPOSITORY_RULES.md` (blob `2bf0485c6621b366467ceae364cfc983cc10a20c`); map worklog reread before append.
- The report file was read back at blob `bed892c0be5232f4861485772cb64d8a42603e3b`.
- Recursive tree: 201 entries, `truncated=false`; root exactly `archive/` and `j.txt`; `j.txt` blob unchanged at `2539ded92b4f009a6e123df2ecd36fa98def0aa7`.


## 97. C_MapRegionInfo_SP decoded; tile subset is strongly identified, argument order still open — 2026-12-20

### User-supplied result preserved verbatim
- Raw terminal output: `archive/reports/probes/SilverPalace_Map_Region_Info_Data_20261220.txt`.
- Blob: `2a5723e0bb7cd5b8fb7138d60021b021d09c4230`.
- Source binary appears at three local paths, each 730 bytes with SHA-256 `95ddd947e270e6d860e1cec09b4b2ca3d44924f515b9e43708abac5bbbe55cfc`.

### Schema and 12 decoded subregions
- Schema fields: `ID:uint64`, `UnlockChannel:int32`, `TileIDList:repeated uint32`, `ExtraTileIDList:repeated uint32`.
- The embedded Chinese schema comments say ID = subregion ID; UnlockChannel = color channel; TileIDList = grid-ID list; ExtraTileIDList = additional grid IDs annotated using mask 2.
- All 12 decoded rows and exact ID lists are in `archive/reports/probes/SilverPalace_Map_Region_Info_Decode_20261220.md` (blob `5efb132da3d25b6ad398360458dcba11f2e7c232`).
- The region rows reference 19 distinct grid IDs: 1001–1005, 1021–1025, 1041–1045, and 1061–1064. Five of the 24 primary texture IDs (1000, 1020, 1040, 1060, 1065) are not referenced in any region list. Region membership is therefore not the same as the full background tile inventory.
- Four rows have non-empty ExtraTileIDList; preserve those values as the schema-defined mask-2 annotation subset, not as proven alternate texture LODs.

### Joined tile-subset interpretation
- The previous `C_MapTile_SP` decode (worklog §96 and its analysis report) records row keys 2–5 and six primary IDs in each group, matching four rows × six columns and the 24 non-mask 768×768 `SP_WP_*` textures.
- The populated field names `ID_2`–`ID_7` align with a six-column span at configured column indices 2–7, while record keys 2–5 align with a four-row span at configured row indices 2–5. Together they match the selected 4608×3072 PNG dimensions (6×4 × 768×768).
- The TileIDList entries overlap in recognizable neighboring groups (for example 1002,1003,1022,1023 and 1001,1002,1021,1022), consistent with subregions referencing adjacent grid cells.
- This is strong evidence for the selected image being the configured grid subset rows 2–5 / columns 2–7, but do not overstate the region table alone: it has no explicit X/Y coordinates. The row/column interpretation depends on the C_MapTile table field layout.

### Native tile placement axis check
- Existing read-only IDA trace: `archive/reports/ida/SilverPalace_SPMapView_Layout_Operation_Trace.txt`, blob `a2618a8d206b8cebc7dfaa7ba90f49af71ed5906`.
- Confirmed `USPImageTileView_AddTile(a1,a2,a3)` at `0x106B8373C` computes horizontal placement from `TileSizeX * a2` and vertical placement from `TileSizeY * a3`. First integer is X/column; second is Y/row.
- The iterator caller `HYP_SPMapView_AddTileFromGridIterator` at `0x10615BE24` obtains two integers and passes them in order as `AddTile(a1,v11,v10)`. The preserved trace does not label which comes from the C_MapTile row key and which from its `ID_n` field suffix.
- The configured tile-view caller at `0x106B82CB4` loads a stored pair and calls AddTile, but the currently saved disassembly does not explicitly identify each pair member as row or column.
- Natural layout for the 6-wide × 4-high candidate is `X=field suffix (column 2–7)`, `Y=row key (2–5)`. This yields the predicted crop but remains a well-supported interpretation rather than a fully proven first/second argument join.

### Conditional marker position for the existing runtime sample
Using the 05:50:28 reader sample from §94, the confirmed full-atlas coordinate remains (6049.193223, 2966.577549). If the selected image is the rows-2–5 / columns-2–7 subset and uses 768px textures for 1024-unit configured cells:
- `imageX=(6049.193223-2048)*0.75=3000.894917`
- `imageY=(2966.577549-2048)*0.75=688.933162`
This is more grounded than the naive whole-image coordinate from §95, but it is still conditional on the (column,row) AddTile argument join and image orientation. Do not yet ship this value or change the Swift source.

### Remaining gates / next exact check
1. Inspect the existing Lua/config path that turns C_MapTile_SP row/field entries into the native AddTile integer pair, and establish that the map's first coordinate is the column suffix and its second is the row key.
2. Establish the active WorldID / MapCfgID used by the current BigMap caller. C_WorldData's mapping remains in `archive/reports/probes/MapUiLua_C_WorldData_Decode_20261219.md`; the active current world is not known.
3. Only after these checks, update Swift to subtract the confirmed crop origin, scale 768/1024, and suppress the marker when outside the selected subset. Keep reader offsets, world-center, PixelSizeRate, and marker artwork unchanged.
- User declined screenshots; do not ask for screenshots or repeat image extraction.

### Repository state before this append
- `main`: `ef63ff19e825da65d55a1141799bbd8360f87477`.
- Repository rules reread: `archive/docs/REPOSITORY_RULES.md` blob `2bf0485c6621b366467ceae364cfc983cc10a20c`.
- Worklog reread: blob `65a6a346544cedf63377ffe8cf179edd2884326e`.
- User raw region-data result and decoded analysis report were read back from main.


## 98. Focused Lua probe prepared for AddTile row/column argument join — 2026-12-20

### Existing evidence reviewed
- Current BigMap bytecode probe `archive/reports/probes/SilverPalace_BigMap_UpdatePointer_Lua_Probe.txt` only decompiles `c_UMG_BigMap_Main.luac`; it does not include the map-data loader's `InitMapImageTile` method.
- The already recorded Lua config trace in `archive/reports/probes/MapUiLua_Runtime_MapConfig_Trace_20261219.md` establishes that `s_CSM_M_Map.InitMapImageTile(WorldID)` resolves the selected MapConfig and uses `TileSheetName`, `TileRowNum`, and `TileColNum`.
- The local extracted module directory previously used by the user is `~/SilverPalaceMapInventory/map_image_probe/map_lua_priority`.
- The `unluac-1.3.0.jar` SHA-256 already verified in the prior BigMap probe is `86995c422b9f03d181fac77e3ab23c72edc0a177fc723a4b585d59c183387a6e`.

### New reusable read-only probe
- Added `archive/source/tools/map_asset_inventory/chest_probe/map_tile_axis_lua_probe.py`.
- Current Git blob: `491c101a8483f8430477abb2dc00a74a453b7c60`.
- It reuses existing local Lua 5.4 chunks and targets `s_CSM_M_Map`, `lt_Common_MUI_MapTileMgr`, and `lt_Common_MapUI_MapViewMgr`.
- For each module it records path, size, SHA-256; validates the Lua 5.4 header; runs pinned unluac 1.3.0 source decompilation and bytecode disassembly; extracts bounded text windows around `InitMapImageTile`, `TileIDList`, `AddTile`, row/column counts, and MapTileMgr methods.
- It does not download the archive, re-extract any game resources, attach to the game, read live memory, use IDA, or mutate game data. It downloads only the pinned unluac JAR if the prior verified cache is absent.
- The probe has not yet been run in the user's Mac runtime. Do not claim an axis-order result from this script until its output is pasted and inspected.

### Exact next operation
Run the pinned script from current main, verify its Git blob with `git hash-object`, and paste its report. Output path: `/tmp/SilverPalace_Map_Tile_Axis_Lua_Probe/SilverPalace_Map_Tile_Axis_Lua_Probe.txt`.

### State before this worklog append
- `main`: `94c2925986b2917abd5ce8cbf4584cafdc8c8b1b`.
- Rules reread: `archive/docs/REPOSITORY_RULES.md`, blob `2bf0485c6621b366467ceae364cfc983cc10a20c`.
- Worklog reread: blob `74267f8c4c35b8f6ce5dbdef2b1fbd31fc3263db`.
- Script read back at blob `491c101a8483f8430477abb2dc00a74a453b7c60`, length 9531 bytes.
- Recursive tree before append: 204 entries, `truncated=false`; root exactly `archive/` and `j.txt`; `j.txt` blob unchanged at `2539ded92b4f009a6e123df2ecd36fa98def0aa7`.


## 99. Lua fully proves AddTile X/column and Y/row ordering — 2026-12-20

### User-supplied probe result preserved verbatim
- The user uploaded the full probe output. Its original root-level blob was relocated, without rewriting the content, to `archive/reports/probes/SilverPalace_Map_Tile_Axis_Lua_Probe_20261220.txt`.
- Original Git blob SHA (preserved exactly): `0ea92f5b795e0cf9d1482d24cd7e3bdf9c4bad11`; report size: 243,024 bytes.
- The report confirms successful source decompilation and bytecode disassembly (exit code 0; empty stderr) for all three existing Lua 5.4 modules: `s_CSM_M_Map`, `lt_Common_MUI_MapTileMgr`, and `lt_Common_MapUI_MapViewMgr`.
- The probe reads only the already-extracted local modules. It did not download an archive or game resources, attach to the game, read live memory, use IDA, or mutate game data.

### Confirmed end-to-end Lua coordinate path
1. `s_CSM_M_Map:OnInitialize()` obtains `WorldID = self.WorldRegionModule:GetCurrentWorldID()` and calls `self:InitMapImageTile(WorldID)`.
2. `InitMapImageTile(WorldID)` resolves the selected MapCfg and iterates:
   - `i = 0 .. MapCfg.TileRowNum - 1` (row);
   - `j = 0 .. MapCfg.TileColNum - 1` (column);
   - field name `ID_` .. `j`;
   - value `TileCfgTable[i][ColIDName]`;
   - stores the primary tile as `TileTable[i][j]` and an optional second tile ID in `ExtraTileTable[i][j]`.
3. `lt_Common_MUI_MapTileMgr:InitTileIDRowColMap()` iterates `for Row, ColMap in pairs(self.TileIDMap)` and then `for Col, TileID in pairs(ColMap)`; it stores `TileID2Row[TileID] = Row` and `TileID2Col[TileID] = Col`.
4. `GetCoordXYByTileID(TileID)` explicitly returns `TileID2Col[TileID], TileID2Row[TileID]`. Thus X=column and Y=row.
5. The tile-update path independently confirms the same convention: `CheckAddTiles()` takes `X,Y` from its coordinate arrays, looks up the texture using `GetTileID(Y, X)` (row then column), and passes those same `X,Y` to `LoadIconList(..., OnImageLoaded, X, Y, TileID)`. `OnImageLoaded(IconObjectList, X, Y, TileID)` calls `SPMapView:AddTile(X, Y)`. Blank cells also use `SetBlankTile(X,Y)` -> `AddTile(X,Y)`.
6. The preserved native IDA trace for `USPImageTileView_AddTile` at `0x106B8373C` confirms its first integer controls horizontal placement and its second integer controls vertical placement.

**Conclusion:** the native AddTile pair is definitively `(column, row)`. There is no Lua/native X/Y swap to apply.

### Grid subset conclusion and remaining projection gates
- Combined with the decoded `C_MapTile_SP` data and MapTable dimensions in §96, the populated records are row keys 2–5 with populated fields `ID_2`–`ID_7`: rows 2–5, columns 2–7. This is the exact 4-row × 6-column configured subset corresponding in dimensions to the selected 4608×3072 PNG made of 768×768 cells.
- This proves the configured table coordinates and their axis orientation. It does not by itself prove the pixel ordering/orientation of the user's composed PNG, nor the runtime MapCfgID used in the active game session.
- The code path shows that the map system chooses its MapCfg using the runtime `WorldRegionModule:GetCurrentWorldID()`; the actual WorldID/MapCfgID for the reader capture is still not established by this static probe.
- Therefore do not modify Swift projection yet. Next verify the active WorldID/MapCfgID and the selected PNG's row-major texture composition/orientation. After those checks, the conditional crop formula from §97 can be applied with X origin column 2, Y origin row 2, scale 768/1024, plus off-subset suppression. Keep reader offsets, world center, pixel size rate, and marker art unchanged.

### Repository preservation and verification
- The upload arrived in the repository root, which violates the strict two-entry root layout. The same raw blob was moved to the canonical probes directory and the root-level path was removed in the same commit; no evidence was discarded.
- `j.txt` remains immutable; expected blob: `2539ded92b4f009a6e123df2ecd36fa98def0aa7`.
- Previous `main` head before this preservation commit: `db93db69158964bb4def9720f8ad653ace96a6f3`.
- Current raw report blob identity, archived path, worklog update, complete recursive tree, and root layout are verified after the commit.


## 100. Read-only pixel-level check prepared for the selected 6×4 map PNG — 2026-12-20

### Confirmed prerequisites
- Section 99 proves the configured tile axes and native AddTile order: X=column, Y=row.
- The configured subset expected from `C_MapTile_SP` is four rows (2–5) by six columns (2–7), with primary IDs in row-major groups 1000–1005, 1020–1025, 1040–1045, and 1060–1065.
- The selected image path/hash/dimensions remain `~/Desktop/SP_WP_map_candidate_6x4.png`, SHA-256 `e1a55dafbb53ed7bb2fc146335f23ab8009c69307464a24d56d10e4caed8f14d`, 4608×3072.
- The already-exported non-mask texture directory recorded by the prior export workflow is `~/SilverPalaceMapInventory/map_image_probe/ui_map_resources_expanded`; no re-extraction is required.

### New reusable read-only pixel probe
- Added `archive/source/tools/map_asset_inventory/chest_probe/map_tile_png_layout_probe.swift`.
- The script uses macOS CoreGraphics/ImageIO/CryptoKit only; it checks the already selected 4608×3072 image and searches the existing expanded export folder for the 24 expected non-mask PNG files. Both Y-indexing variants require unique exact matches for all 24 cells.
- It compares every 768×768 cell against the 24 original source textures at decoded RGB pixel level, reports source paths/hashes, and tests all four combinations of horizontal/vertical cell order. It also refuses to run on a selected PNG whose SHA-256 differs from the recorded selection. It hashes normalized RGB buffers first for fast exact matches, rejects ambiguous exact matches shared by multiple tile IDs, and falls back to normalized pixel-error metrics only when no exact match exists. It does not access the game process, live memory, IDA, or extracted game resources.
- It must not be interpreted as a pass until the user's Mac output reports all 24 exact RGB matches in the expected ID order for one grid orientation. Missing files, non-exact matches, or a mismatch are explicit failures/unknowns, not permission to guess a crop.

### Remaining map projection gate
- The active WorldID and MapCfgID in the user's current game session are still unknown. Static Lua code reads `WorldRegionModule:GetCurrentWorldID()`, then `C_WorldData[WorldID].MapCfgID`; the available table decode has multiple possible WorldIDs selecting MapCfgID 1 or 2.
- Do not modify the Swift marker projection until the PNG pixel-layout probe succeeds and the active WorldID/MapCfgID is established or an authoritative runtime/config equivalence is demonstrated.
- The conditional crop origin remains column 2, row 2, scale 768/1024; only use it after both gates. Suppress rather than clamp points outside the selected subset. Keep reader offsets, center, pixel size rate, and marker artwork unchanged.


## 101. Exact PNG tile layout proven; position resolves to WorldID 100 / MapCfgID 1 — 2026-12-20

### User-supplied pixel probe result archived
- The user ran the pinned Swift probe on the Mac after verifying script Git blob 753bf77cf81a16d9c3ddbffd3d5e0d9cdf93d35e.
- Selected file SHA-256 exactly matches the previously recorded selection: e1a55dafbb53ed7bb2fc146335f23ab8009c69307464a24d56d10e4caed8f14d; dimensions 4608x3072.
- Exactly 24 expected non-mask source PNGs were found and loaded, all 768x768.
- The terminal result is recorded in archive/reports/probes/SilverPalace_Map_Tile_Layout_Probe_Result_20261220.md, including all 24 source tile hashes and all four grid-order matrices. Every cell comparison reported 100% exact RGB, zero mean RGB error, and no ambiguous source match.
- Only normal top-down / left-right grid order is correct: 1000–1005; 1020–1025; 1040–1045; 1060–1065.
- Reversed-Y, reversed-X, and reversed-both layouts are rejected. This proves both the selected PNG's cell order and the direction of its rows/columns.

### Image coordinate system is consistent with the verified PNG orientation
- Current Swift source defines MapOverlayView.isFlipped == true.
- draw(_:) sends the NSImage to image.draw(... respectFlipped: true).
- Therefore the PNG's top row remains the top row in the displayed HUD. No Y flip is needed between PNG pixels and HUD points.

### Active map configuration resolved from the known reader coordinate sample
- The archived reader diagnostic §94 gives sample XY=(132148.800478393, 31306.885207434) at 2026-12-20 05:50:28 +0100.
- Existing native IDA analysis archive/reports/ida/SilverPalace_WorldSubRegion_QueryMapIDByWorldPosition_Analysis.md confirms: region rows are filtered by floor(Record.ID / 1,000,000,000) == WorldID; integer source coordinates are multiplied by exactly 100.0 during materialization; outer and nested XY rectangle checks are inclusive; the selected record ID is returned with priority/ID tie-breaking.
- Applying that proven scale to the existing DT_WorldSubRegionDataTable (21 rows, blob 329ecb76ad3faa06eb5385a153e3563bd610eb0e) and the same XY sample yields exactly one match:
  - Record ID 100001001001, so WorldID=floor(ID/1e9)=100.
  - Source OriginData=(1332,200); world-space origin after the native x100 conversion is (133200,20000).
  - Outer bounds derived from RoughBoxData: X=[104800,161600], Y=[3200,36800], and the sample is inside.
  - One nested rectangle also contains the sample: X=[104800,160000], Y=[31200,32000].
  - Priority=101. No other row among the 21 matches.
- The existing C_WorldData decode maps WorldID 100 to MapCfgID 1. Its MapTable row 1 is the already decoded 8x10 map with TileSize=(1024,1024), center=(95852.190247,75424.949745), PixelSizeRate=39.0625, and the C_MapTile_SP 24-tile subset.
- Thus the saved coordinate sample resolves to WorldID 100 / MapCfgID 1; the selected PNG is the exact normal-order tile subset used by this config. This closes the configuration-selection gate for that sample. The reader does not report WorldID, so a later transition to a different world/map remains outside this static selection.

### Proven crop and projection
- Full origin projection remains unchanged:
  atlasX = 5120 + (worldX - 95852.1902) / 39.0625
  atlasY = 4096 + (worldY - 75424.9497) / 39.0625
- The selected PNG begins at configured tile column 2, row 2. Each configured map tile is 1024x1024 origin pixels and each source PNG cell is 768x768, so scale is 768/1024 = 0.75.
- Selected-image pixel coordinates:
  imageX = (atlasX - 2048) * 0.75
  imageY = (atlasY - 2048) * 0.75
- Normalize by 4608x3072 for the displayed image rectangle. Suppress the player marker when imageX/imageY falls outside [0,4608)x[0,3072); do not clamp it to an edge.
- For the archived 05:50:28 sample, the expected selected-image coordinate is approximately (3000.894917, 688.933162), normalized (0.651235876, 0.224262097). This is a calculation from the exact selected grid and native map projection, not a visual calibration guess.
- The C reader, its offsets, the world center, PixelSizeRate, map art, marker rotation, and arrow size are to remain unchanged.

### Next implementation
Apply the crop transform only to the exact selected PNG (verify its SHA-256 at image load). Keep player marker hidden for other images. Report players outside this 6x4 subset as outside the selected map rather than clamping them. Update the HUD README and source, then read the exact files back from main. Do not claim a macOS build until the user runs it and provides the compiler result.

## 102. Apply verified 6×4 crop projection and hash-gate marker rendering — 2026-12-20

### Source changes
- Updated archive/source/hud/SilverPalaceHUD.swift from prior blob fc43728c75c43c17727bf1044ee57a604ebe4d57.
- Added the selected-map SHA-256 gate. Only the exact verified 4608×3072 PNG with SHA-256 e1a55dafbb53ed7bb2fc146335f23ab8009c69307464a24d56d10e4caed8f14d enables player-marker rendering.
- Kept native atlas projection constants unchanged: origin 10240×8192, world center (95852.1902,75424.9497), PixelSizeRate 39.0625.
- Applied crop origin (2048,2048) and scale 0.75 to the native atlas pixels, then normalized by 4608×3072.
- Marker positions outside the selected subset are suppressed rather than clamped. UI status distinguishes an unverified image from a player outside the selected subset.
- Kept C reader, pointer offsets, JSON fields, yaw/rotation offset, marker artwork, and marker size unchanged.
- Kept NSView flipped drawing behavior; no Y inversion was introduced.
- Updated archive/docs/HUD_README.md with verified pixel ordering, MapCfg evidence, crop formula, hash gate, and build dependency.

### Validation calculations
- Sample from the saved 2026-12-20 05:50:28 reader diagnostic maps to native atlas pixel (6049.193223126861, 2966.5775489903103).
- Selected-image pixel is (3000.894917345146, 688.933161742733), normalized (0.651235876160, 0.224262096921).
- This is a static calculation. The Swift source has not yet been compiled or run on macOS after this source update. Do not claim successful build or visual runtime verification until the user's compiler/run output is received.

### Repository state before this source update
- main: 61990b3d8a44eb437dafb2108458182bac6ca17a.
- Repository rules reread: archive/docs/REPOSITORY_RULES.md, blob 2bf0485c6621b366467ceae364cfc983cc10a20c.
- Worklog reread: archive/docs/SILVER_PALACE_MAP_WORKLOG.md, blob d05b8798388e2017867fab81e0477ac22528bd16.

## 103. Align map chooser and placeholder copy with verified tile image — 2026-12-20

- Replaced the stale 'full map image' wording in the map placeholder and file-picker prompt with the verified SP_WP 6×4 tile-map description.
- Updated HUD_README chooser guidance to identify the exact hash-verified image required for marker projection.
- No coordinate, reader, marker, or window behavior changed.
- Repository rules reread: blob 2bf0485c6621b366467ceae364cfc983cc10a20c. Worklog reread before this mutation: blob 7e024185fe7b20726ed11d1defd0d4db1f0f96d6.

## 104. Pin the one-command launcher to the calibrated HUD source — 2026-12-20

- Updated archive/source/hud/run_live_map_hud.sh from its old fixed source revision 7befd1c6d7b1d6de90f4fd64b279e4434d4ada6c to dc57fa752b6967c2afe87bb7c85eb13371efa47c, which contains the verified crop projection and SHA-256 gate.
- Added launcher content guards for the (2048,2048) crop origin, 0.75 scale, exact selected PNG SHA-256, and off-subset status.
- Added the CryptoKit framework to the launcher compile command so it matches the updated HUD source.
- The launcher script itself is fetched from main by the documented one-command invocation; its internal SOURCE_REV intentionally points to the immediately preceding immutable commit so its downloaded source set is reproducible.
- Repository rules reread: blob 2bf0485c6621b366467ceae364cfc983cc10a20c. Worklog reread before this mutation: blob 3a514ad3bfcfd3f5ab4f88806f71989df3cd431e.

## 105. Local pointer asset inventory checked; missing material dependencies identified — 2026-12-20

### User-supplied raw report preserved
- Exact terminal output is archived verbatim at \`archive/reports/probes/SilverPalaceHUD_Pointer_Asset_Check_20261220.txt\`.
- The file search root was \`~/SilverPalaceMapInventory/map_image_probe\`; this only establishes which files were present under that extracted-output tree, not whether source packages still exist in the mounted game containers.
- Main result: the already exported pointer art is present; the material instance and its two auxiliary textures were not found as files in the searched output tree.

### Confirmed local PNG files and identities
- \`Img_BigMap_Arrow_1.png\`: 44×36 RGBA; SHA-256 \`ded5ca6753f10597ae258b08891a5a3a3b87846aac804d33f2126cec317eabbf\`. It exists in three extracted output directories in the user's report.
- \`Img_BigMap_Select_1.png\`: 116×116 RGBA; SHA-256 \`8de9597b29bed2752c1586cd9d53952798d56050243b8ccdf9c2567cbaa477a0\`. It exists in multiple output directories.
- \`Img_BigMap_Select_5.png\`: 128×128 RGBA; SHA-256 \`7db0531f1be3f731ab24d502b440786299ddb2d4bf5d313e94a00bdab6444185\`.
- \`Img_BigMap_Bg_5.png\`: 68×68 RGBA; SHA-256 \`6b4d6e8d0a035a92b2984844cb35b67af34f0f1490d23ae0350000dd0481683c\`.
- \`bg_map_prompt_06.png\`: 16×16 RGBA; SHA-256 \`c246fbb13f8d0be82d09b8f6538ba14a34cb89407af9634c4b2fa61817b04fb6\`. User previously rejected this as a visual match for the requested notched arrow; do not substitute it.
- \`img_map_arrow.png\`: 96×96 RGBA; SHA-256 \`20adf0318cf09d10353496ff3d61912cfff1848056f08e42354099f45a97eb0d\`.
- \`img_map_zhishi.png\`: 104×104 RGBA; SHA-256 \`78f670fd493499c27be2bafc352c9a7e4fcc1577cce4c78b1ba52a03e8faa84e\`.

### Missing files in the extracted-output tree
- No file matching \`M_UIFX_BigMap_6.*\`, \`T_FX_Mask_707.*\`, or \`T_UIFX_Noise_003.*\` was printed by the user's \`find\` command.
- Prior material trace (§78/§90) confirms that \`Img_Track_Arrow\` uses material instance \`M_UIFX_BigMap_6\`, which samples \`Img_BigMap_Arrow_1\`, \`T_FX_Mask_707\`, and \`T_UIFX_Noise_003\`; the material is translucent/unlit and has distortion/dissolve parameters.
- This is consistent with the earlier square-background failure: the BaseColor texture alone is not the final rendered material output. The user's latest file listing has not yet provided the missing opacity/distortion/dissolve inputs or parent material/shader graph. Do not draw the raw BaseColor PNG as a finished arrow.
- No statement is made that the packages are absent from the source UTOCs; only their absence from the searched extracted files is confirmed.

### Orientation and animation guardrails
- Keep the player's central marker calibration at \`yaw + 270°\`. Worklog §40 records the user's in-game validation that \`+90°\` pointed exactly opposite and the correction to \`+270°\`; BigMap Lua's \`RoleRotator.Yaw + 90°\` is a distinct source angle and does not override that empirically validated RootComponent-quaternion/sprite calibration.
- Keep edge-arrow math separate: the BigMap Lua uses \`TargetAngle - 90°\` for \`Panel_Track\`; do not conflate it with the central marker's yaw offset.
- The non-\`_2K\` Pointer widget is the actual class embedded by the main BigMap. Its \`Img_Track_Arrow_1\` uses \`Img_BigMap_Select_1\`; its tracking layers include \`Img_BigMap_Bg_5\` and \`Img_BigMap_Select_5\`. The latter assets are present locally.
- \`Map_Loop\` is a two-second animation on the tracking layers, while the 0.25-second \`Track_In/Track_Out\` animations bind to \`Panel_Track\`. BigMap's inspected \`UpdatePointer\` path directly sets visibility/position/rotation and does not itself call \`PlayAnimation\`; the actual playback trigger for the non-\`_2K\` widget remains unproven. Do not assert that the two-second loop is running in BigMap until the trigger/auto-play metadata is verified.

### Next narrow operation
1. Inspect the existing export manifests/indexes for the exact package paths of \`M_UIFX_BigMap_6\`, \`T_FX_Mask_707\`, and \`T_UIFX_Noise_003\`; use only the already mounted source containers and exact targets.
2. Extend the existing focused exporter only if needed to export the missing material dependencies and their metadata. Do not rerun broad UI, map, or MiniMap extraction.
3. Recover the exact non-\`_2K\` \`Map_Loop\` track keyframes and verify whether it auto-plays or has a runtime trigger before translating it to AppKit.
4. Only after the material and animation inputs are grounded, change Swift and its pinned launcher. Keep the 6×4 map projection, reader, window chrome, and validated central \`270°\` yaw offset unchanged.

### State before archival commit
- \`main\`: \`6354cb131ce606ce157752053ffc5dfcaa79b937\`.
- Rules reread: \`archive/docs/REPOSITORY_RULES.md\`, blob \`2bf0485c6621b366467ceae364cfc983cc10a20c\`.
- Worklog reread: blob \`808ea44f5e63fccfa4306ab209e63b0b8b29171a\`.
- User's \`j.txt\` remains immutable at blob \`2539ded92b4f009a6e123df2ecd36fa98def0aa7\`.


## 106. User clarified scope: off-screen BigMap indicator composite only — 2026-12-20

### User correction preserved verbatim
- Exact user message is archived at \`archive/reports/probes/SilverPalaceHUD_Offscreen_Indicator_Scope_Correction_20261220.txt\`.
- The task is exclusively the **off-screen indicator** that appears when the character is beyond the map rectangle. The user described its composite as: a separate directional arrow pointing toward the character's true location, a second regular arrow-with-circle layer behind it, and a subtle animation around the circle.
- The central/on-map player marker is not part of this request. Do not spend this investigation adjusting its yaw calibration or position.

### Correct non-\`_2K\` widget layers already established
- The main \`UMG_BigMap\` instance uses the non-\`_2K\` \`UMG_MiniMap_Pointer_C\` class (§75).
- Its \`Panel_Arrow\` owns two separate image children:
  - \`Img_Track_Arrow\`: 60×48 brush; material \`M_UIFX_BigMap_6\`, with BaseColor from \`Img_BigMap_Arrow_1\`; this is the off-screen directional arrow.
  - \`Img_Track_Arrow_1\`: 152×152 brush; texture \`Img_BigMap_Select_1\`; this is the paired circular/arrow backing layer identified in the user's scope correction.
- The pair is inside \`Panel_Arrow\`, itself under \`Panel_Track\`. BigMap's Lua makes the pair visible and rotates the parent track using \`TargetAngle - 90°\` when outside the 80% map rectangle.
- Do not use \`bg_map_prompt_06\` as a substitute: the user rejected its plain triangle appearance.

### Animation scope and evidence boundary
- \`Map_Loop\` is a two-second animation on \`Img_Track_1\`, \`Img_Track_2\`, and \`Img_Track_3\` (outer track/pulse layers); \`Track_In\`/\`Track_Out\` animate \`Panel_Track\` over 0.25 seconds.
- The existing detailed animation JSON trace belongs to the \`_2K\` pointer variant, not the non-\`_2K\` class embedded by BigMap. The exact non-\`_2K\` keyframes and playback trigger must be inspected in the already-exported non-\`_2K\` package output before implementing animation.
- The inspected BigMap Lua \`UpdatePointer\` path sets visibility, position, and rotation; it does not itself call \`PlayAnimation\`. Do not claim that \`Map_Loop\` is playing continuously in BigMap without proving the trigger/auto-play state.

### Explicit do-not-touch list for this scope
- Central player marker's \`yaw + 270°\` calibration.
- Verified map crop/projection and true player world position.
- C reader offsets, live chain, JSON schema, window chrome.
- Do not draw the BaseColor arrow texture as a finished PNG; its translucent material inputs are part of the visual output.
- Do not replace \`Img_BigMap_Arrow_1\` with \`bg_map_prompt_06\`, \`img_map_arrow\`, or \`img_map_zhishi\`.

### Next exact operation
- Inspect existing \`bigmap_arrow_parent_instance_20261220\` JSON output files named for \`Map_Loop\`, \`Track_In\`, \`Track_Out\`, and their UMG animation exports. This should not require any rebuild or asset extraction.
- If the exact non-\`_2K\` keyframes are present, transcribe the target animation tracks and their bound widget properties; if not, extend the already-focused exporter by one exact animation-export target, keeping the run limited to the non-\`_2K\` Pointer package.
- Separately inspect the already indexed package paths for \`T_FX_Mask_707\` and \`T_UIFX_Noise_003\` and the parent shader reference of \`M_UIFX_BigMap_6\`; export only the exact dependencies required to reproduce the outer arrow.
- Only after these two strands are grounded should Swift HUD changes be considered. This is a separate visual composite; the central yaw calibration is not part of it.

### State before archival commit
- \`main\`: \`6aa5a48a7cd3887acc4cd204e1b96b0fc4a15971\`.
- Rules reread: \`archive/docs/REPOSITORY_RULES.md\`, blob \`2bf0485c6621b366467ceae364cfc983cc10a20c\`.
- Worklog reread: \`archive/docs/SILVER_PALACE_MAP_WORKLOG.md\`, blob \`ab72dcbeaa9afe8497b4eba1ea68a3a57b611493\`.
- \`j.txt\` remains unchanged at blob \`2539ded92b4f009a6e123df2ecd36fa98def0aa7\`.


## 107. Non-2K Pointer animation export read and archived — 2026-12-20

### Raw result preserved
- User's complete terminal output is archived at \`archive/reports/probes/SilverPalace_Non2K_BigMap_Pointer_Animation_Export_20261220.txt\`.
- The inspection was read-only against the already existing directory \`~/SilverPalaceMapInventory/map_image_probe/bigmap_arrow_parent_instance_20261220\`.
- The command found and printed 21 JSON files whose names contain \`Map_Loop\`, \`Track_In\`, or \`Track_Out\`. No package extraction, rebuild, or new game-data scan was performed.

### Correct animation target and exact serialized bindings
- This is the non-\`_2K\` class \`/Game/UI/Common/UIBP_P/MainModule_BigWorld/SM_BW_SmallMap/UMG_MiniMap_Pointer\`, the class instantiated by the main BigMap (§75).
- \`Map_Loop\` MovieScene playback range: ticks 0–120001, TickResolution 60,000/second, approximately 2.000 seconds. DisplayRate is 60 fps.
- The non-\`_2K\` \`Map_Loop\` binds:
  - \`Img_Track_1\`: \`RenderOpacity\` plus \`RenderTransform\`;
  - \`Img_Track_2\`: \`RenderOpacity\` plus \`RenderTransform\`;
  - \`Panel_Track\`: \`RenderOpacity\`.
- This exact non-\`_2K\` export does **not** show \`Img_Track_3\` as a \`Map_Loop\` binding. Do not transfer the three-image binding from the separate 2K widget variant.
- The \`Img_Track_1\` opacity curve, at 60,000 ticks/second:
  - tick 0: 0.64800006;
  - tick 20,000 (0.3333 s): 1.0;
  - tick 90,000 (1.5 s): 0.0;
  - tick 120,000 (2.0 s): 0.648.
- The \`Img_Track_2\` opacity curve:
  - tick 0: 1.0;
  - tick 70,000 (1.1667 s): 0.0;
  - tick 120,000 (2.0 s): 1.0.
- The \`Panel_Track\` opacity curve has a constant value 1.0 over its short 0–7,000 tick section (about 0.1167 s).
- Two \`RenderTransform\` tracks are present, one for each image, but the corresponding \`MovieScene2DTransformSection\` JSON files/keyframe values are absent from this 21-file set. Therefore exact scale keyframes are not yet available and must not be reconstructed from the different 2K widget's values.

### Exact show/hide transition curves
- \`Track_In\`: \`Panel_Track.RenderOpacity\`, tick 0 = 0.0 to tick 15,000 = 1.0; 0.25 seconds.
- \`Track_Out\`: \`Panel_Track.RenderOpacity\`, tick 0 = 1.0 to tick 15,000 = 0.0; 0.25 seconds.
- The WidgetAnimation objects and MovieScene ranges are present, but this export does not prove which runtime branch calls \`PlayAnimation\`, whether \`Map_Loop\` is actually started by the BigMap path, or how many loops the caller requests. The already inspected BigMap Lua \`UpdatePointer\` path itself only toggles visibility/position/rotation; do not claim auto-play or continuous looping from the animation's name alone.

### Remaining exact gaps
1. Retrieve the two non-\`_2K\` \`MovieScene2DTransformSection\` exports referenced by \`Map_Loop\` tracks (object paths ending in package indices \`.44\` and \`.45\`) to recover the actual expansion/scale keyframes.
2. Trace the Blueprint/native call site that starts \`Map_Loop\`, \`Track_In\`, and \`Track_Out\` on entry/exit of the out-of-bounds condition.
3. Separately export only the exact material dependency packages \`T_FX_Mask_707\` and \`T_UIFX_Noise_003\` and inspect the parent shader used by \`M_UIFX_BigMap_6\`; the raw BaseColor PNG is still not a valid final arrow layer.

### Scope preserved
- The target remains the off-screen composite only: \`Img_Track_Arrow\` material arrow pointing toward the character, \`Img_Track_Arrow_1\` / \`Img_BigMap_Select_1\` backing layer, plus the small pulse around it.
- Do not adjust the central player marker, its \`yaw + 270°\` calibration, the world-coordinate projection/crop, C reader, JSON schema, or window chrome.
- Do not substitute \`bg_map_prompt_06\`, \`img_map_arrow\`, or \`img_map_zhishi\` for the authentic off-screen arrow.
- No HUD Swift or launcher source was changed; no local macOS build or runtime test is claimed.

### State before archival commit
- \`main\`: \`b9de06c662e2f83d8bbb2211ee8b1342f6cb8ed2\`.
- Rules reread: \`2bf0485c6621b366467ceae364cfc983cc10a20c\`.
- Worklog reread: \`f9dd1f3ec4a1b8f2512cd6b0f7ddf6c8c6d39a34\`.
- Root \`j.txt\` remains unchanged at blob \`2539ded92b4f009a6e123df2ecd36fa98def0aa7\`.


## 108. Non-2K Pointer transform export failure traced to overlong JSON filenames — 2026-12-20

### Raw user result preserved
- The complete terminal output is archived verbatim at `archive/reports/probes/SilverPalace_Non2K_BigMap_Pointer_Transform_Section_PathTooLong_20261220.txt`.
- The user's read-only check inspected the existing `bigmap_arrow_parent_instance_20261220` output directory and its existing `MapWidgetBlueprintExport_Report.txt`; no new game-data extraction was performed.
- The output lists only transform-section JSON files from the separate 2K BigMap widget. The non-2K Pointer package has no matching section files in this output because its object JSON writes failed.

### Confirmed cause
- Exporter report lines 410 and 412 contain `OBJECT_JSON_ERROR: MovieScene2DTransformSection_0 | PathTooLongException` for the non-`_2K` `Map_Loop` tracks `MovieScene2DTransformTrack_0` and `MovieScene2DTransformTrack_1`, corresponding to object package indices `.44` and `.45` already referenced in §107.
- The same failure affects additional long Pointer object paths, including animation easing objects. The export report reaches object serialization and then fails while writing a path whose single sanitized filename includes the package path and full UObject path.
- The exporter’s old `SafeName()` sanitized characters only; it did not shorten filenames. The evidence therefore points to output-path construction, not a missing asset, AES/decryption failure, or absent MovieScene sections.
- The `find` output did locate transform-section JSON files for `UMG_BigMap` 2K animation objects; those are not substitutes for the non-`_2K` Pointer sections.

### Focused exporter fix committed
- `archive/source/tools/map_asset_inventory/chest_probe/MapWidgetBlueprintExport.cs` now uses a short deterministic filename for object JSON from the exact BigMap Pointer and BigMap widget packages: package leaf + export name + first 16 hexadecimal characters of SHA-256 over package identity and full object path.
- The full package path and full object identity are retained in each `OBJECT_JSON` report line, allowing hashed filenames to be mapped back to their exact UObject.
- Other package output naming is unchanged. Asset selection, package loading, object serialization, texture export, and all Swift HUD/runtime behavior are unchanged.
- The source change has not been built or executed on the user's Mac. Do not claim that the fix or export has been validated until the targeted run completes and the output confirms both `Map_Loop` transform sections were written.

### Next exact operation
1. Fetch the updated `MapWidgetBlueprintExport.cs` from `main` into the user's existing local exporter project, preserving the existing project file and mounted game containers.
2. Run only the existing `--bigmap-arrow-reference-only` mode, with a fresh output directory so the previous evidence remains untouched.
3. Confirm JSON files for the two non-`_2K` `MovieScene2DTransformSection_0` objects exist and that their report lines include full object paths for `Map_Loop.MovieScene2DTransformTrack_0` and `Map_Loop.MovieScene2DTransformTrack_1`.
4. Read the resulting section keyframes and only then determine the exact circle pulse scale animation. Keep the actual runtime trigger investigation separate; this filename fix does not prove `PlayAnimation` is called.

### Scope guardrails
- Continue investigating only the off-screen BigMap indicator composite: the notched directional arrow, the circular backing arrow, and its subtle pulse.
- Do not adjust the central marker `yaw + 270°`, map projection/crop, player world position, C reader, JSON schema, or window chrome.
- Do not substitute `bg_map_prompt_06`, `img_map_arrow`, or `img_map_zhishi` for the authentic arrow.

### State before archival/fix commit
- `main`: `5b4beda9e28e2781557c6a10490859fac0531da5`.
- Rules reread: `archive/docs/REPOSITORY_RULES.md`, blob `2bf0485c6621b366467ceae364cfc983cc10a20c`.
- Worklog reread: `archive/docs/SILVER_PALACE_MAP_WORKLOG.md`, blob `fe3eea336ab82a2fa10a61314f975eb725f9d42c`.
- `j.txt` remains unchanged at blob `2539ded92b4f009a6e123df2ecd36fa98def0aa7`.
- No macOS build or exporter run is claimed.


## 109. Non-2K Pointer Map_Loop transform sections exported successfully — 2026-12-20

### Raw user result preserved
- Complete terminal output is archived verbatim at `archive/reports/probes/SilverPalace_Non2K_BigMap_Pointer_Transform_Sections_Export_Success_20261220.txt`.
- The user fetched the current committed exporter into the existing local project `~/SilverPalaceMapInventory/chest_probe/MapWidgetBlueprintExport.csproj` and ran only `--bigmap-arrow-reference-only`.
- Output was written to the fresh directory `~/SilverPalaceMapInventory/map_image_probe/bigmap_arrow_transform_sections_fixed_20261220`; previous exports were not overwritten.

### Confirmed run result
- The .NET `net11.0` exporter build and execution succeeded. The output explicitly reports `Map widget Blueprint export complete`, `Default key validation: PASS`, `Target packages: 4`, `Package load errors: 0`, `Other object JSON dumps: 250`, and one successful PNG export.
- Mounted VFS: 17; indexed files: 200,959.
- The previous `PathTooLongException` is resolved: the report now writes hashed short-name JSON files and retains each full package/object path on the `OBJECT_JSON` line.
- The exact non-`_2K` Pointer `Map_Loop` transform sections were successfully written:
  - Track 0: `UMG_MiniMap_Pointer_MovieScene2DTransformSection_0_B6AA8C9AD784B986.json`, report object path ends in `Map_Loop.MovieScene2DTransformTrack_0.MovieScene2DTransformSection_0`.
  - Track 1: `UMG_MiniMap_Pointer_MovieScene2DTransformSection_0_4CC4B1AFDAC9F588.json`, report object path ends in `Map_Loop.MovieScene2DTransformTrack_1.MovieScene2DTransformSection_0`.
- The `find` output also lists four `UMG_BigMap` 2K section JSON files and three additional Pointer sections from `Click_Loop` / `Map_Click`. Those are separate animation objects; do not confuse them with the two exact `Map_Loop` sections above.

### Warnings, not build failures
- NuGet emitted NU1902/NU1903 audit warnings for `SixLabors.ImageSharp 3.1.12` in the exporter and CUE4Parse-Conversion dependency graph. The raw report preserves the advisory URLs and severities. No dependency update was included in this fix.
- Compiler warning CS0219 says `bigMapArrowTexturePackageSuffix` is assigned but unused. The exporter still completed successfully; cleanup is optional and should not distract from reading the animation data.

### What this proves and what it does not
- It proves the filename fix works on the user's Mac, the focused four-package export loads successfully, and both required non-`_2K` `Map_Loop` transform sections now exist on disk.
- It does not yet reveal the scale/translation/rotation key values inside those sections; they have not been printed or interpreted in this turn.
- It does not prove which runtime code calls `PlayAnimation`, whether the loop actually starts on the off-screen transition, or how the number of loops is configured.

### Next exact operation
1. Completed in §110: the two exact non-2K transform section JSON files were read; no rebuild or further extraction is required for their keyframes.
2. Completed in §110. The correct serialized mapping is Track 0 → `Img_Track_2` (`Img_BigMap_Select_5`, 168×168) and Track 1 → `Img_Track_1` (`Img_BigMap_Bg_5`, 88×88); see §110 for the binding evidence and exact keyframes.
3. Separately trace the runtime start/stop calls for `Map_Loop`, `Track_In`, and `Track_Out`. Do not infer playback from the WidgetAnimation names.
4. Keep Swift HUD, central marker, map projection/crop, player position, C reader, schema, and window chrome untouched until the authentic notched arrow/material and animation are fully grounded.

### State before archival commit
- `main`: `f1b505b35cb090aa0f685d6e50b5585a7642362b`.
- Rules reread: `archive/docs/REPOSITORY_RULES.md`, blob `2bf0485c6621b366467ceae364cfc983cc10a20c`.
- Worklog reread: `archive/docs/SILVER_PALACE_MAP_WORKLOG.md`, blob `36a33af8980aec1d26d3a747469b1cf4db943f94`.
- `j.txt` remains unchanged at blob `2539ded92b4f009a6e123df2ecd36fa98def0aa7`.
- The exporter fix from §108 was validated by the successful Mac run; no HUD runtime test is claimed.


## 110. Non-2K BigMap Pointer Map_Loop scale keyframes read — 2026-12-20

### Raw user result preserved
- The two complete JSON sections printed by the user are preserved at archive/reports/probes/SilverPalace_Non2K_BigMap_Pointer_MapLoop_Transform_Keys_20261220.txt.
- They are the exact non-_2K_ UMG_MiniMap_Pointer_C:Map_Loop transform sections, previously recovered after the exporter filename fix (§108–109). No new extraction or rebuild was needed. JSON whitespace in the archive is normalized; object fields, values, tangents, and keyframes are retained.

### Correct track-to-widget binding — explicit correction to §109
- The original Map_Loop MovieScene binding map in SilverPalace_Non2K_BigMap_Pointer_Animation_Export_20261220.txt proves:
  - Img_Track_1 is bound to MovieScene2DTransformTrack_1 and MovieSceneFloatTrack_1.
  - Img_Track_2 is bound to MovieScene2DTransformTrack_0 and MovieSceneFloatTrack_0.
- The already archived non-_2K_ Pointer WidgetTree trace proves:
  - Img_Track_1 uses Img_BigMap_Bg_5 (88×88).
  - Img_Track_2 uses Img_BigMap_Select_5 (168×168).
- Therefore the correct mapping is **Track 0 → Img_Track_2 / Img_BigMap_Select_5 (168×168)** and **Track 1 → Img_Track_1 / Img_BigMap_Bg_5 (88×88)**. The reverse mapping sentence temporarily recorded in §109 is corrected here and replaced in §109's next-step text. Do not reverse these layers in implementation.

### Exact scale curves
- Both transform sections use TickResolution 60,000 ticks/second and repeat the same X/Y values in Scale and Scale[1]; the scale is uniform in both axes.
- Track 0 → Img_Track_2 / 168×168 Img_BigMap_Select_5:
  - tick 0 (0.0000 s): 1.114701
  - tick 70,000 (1.1667 s): 1.7385436
  - tick 71,000 (1.1833 s): 0.7385436
  - tick 120,000 (2.0000 s): 1.114701
- Track 1 → Img_Track_1 / 88×88 Img_BigMap_Bg_5:
  - tick 0 (0.0000 s): 1.0116261
  - tick 90,000 (1.5000 s): 1.3718134
  - tick 91,000 (1.5167 s): 0.8756303
  - tick 120,000 (2.0000 s): 1.0162553
- The 70,000→71,000 and 90,000→91,000 transitions span 1,000 ticks (about 16.7 ms). Preserve the serialized keyframes/tangents rather than smoothing or replacing them with guessed easing.
- Both sections serialize translation, rotation, and shear curves at zero. The visible transform animation in these sections is scale; do not add positional drift or rotation to these rings.

### Combined interpretation with existing opacity tracks
- §107 records the opacity tracks: Img_Track_2 (FloatTrack_0) fades from 1.0 at tick 0 to 0.0 at 70,000 and returns to 1.0 at 120,000; Img_Track_1 (FloatTrack_1) goes 0.64800006 → 1.0 at 20,000 → 0.0 at 90,000 → 0.648 at 120,000.
- The scale peaks align with each layer's opacity reaching zero: the large 168×168 layer peaks at 70,000 ticks, and the 88×88 layer peaks at 90,000 ticks. This establishes staggered expansion/fade-out pulses in the serialized animation. It does not establish how the original game renderer visually composites the pulses over every intervening frame.
- This is a more precise basis for the user's described subtle animation around the circular backing arrow than any 2K-widget data.

### What remains unproven
- The runtime code that starts Map_Loop, including whether it auto-plays or is called explicitly when the character leaves the map bounds, remains unverified.
- The parent shader graph and exact final rendered output of M_UIFX_BigMap_6 remain separate outstanding work. Do not draw the raw BaseColor texture as the final notched arrow.
- No Swift HUD changes or live game tests are authorized by this data alone.

### Next exact operation
1. Trace the non-_2K_ Widget Blueprint/native graph or Lua bridge for PlayAnimation calls targeting Map_Loop, Track_In, and Track_Out; correlate the call condition with the already confirmed out-of-bounds CalcRectIndicator branch.
2. Keep the shader dependency recovery separate and narrow to M_UIFX_BigMap_6 and its exact referenced mask/noise textures.
3. Only after playback and material are understood, implement the actual off-screen indicator composite. Keep unrelated HUD and central marker code unchanged.

### Scope guardrails
- Continue only the off-screen BigMap indicator composite: directional notched arrow, circular backing arrow, and staggered ring pulse.
- Do not adjust central player marker yaw + 270°, map projection/crop, world position, C reader, JSON schema, or window chrome.
- Do not substitute rejected icons bg_map_prompt_06, img_map_arrow, or img_map_zhishi.

### State before archival commit
- main: 76ac1d470cdc7f3cee6b0927aeae9a795c20855f.
- Rules reread: archive/docs/REPOSITORY_RULES.md, blob 2bf0485c6621b366467ceae364cfc983cc10a20c.
- Worklog reread: archive/docs/SILVER_PALACE_MAP_WORKLOG.md, blob 048d35fe3ae23fa9bd5fa416bbd585b46f1d853a.
- j.txt remains unchanged at blob 2539ded92b4f009a6e123df2ecd36fa98def0aa7.
- No HUD build or runtime behavior test is claimed.


## 111. BigMap Lua tick path checked; animation trigger remains outside UpdatePointer — 2026-12-20

### Existing source evidence reread
- Source: \`archive/reports/probes/SilverPalace_BigMap_UpdatePointer_Lua_Probe.txt\` (the committed read-only Lua/decompilation report; no new decompilation run).
- In \`c_UMG_BigMap_Main:OnTick\`, source line 997 calls \`self:UpdatePointer(self.RolePosition)\` after \`MapViewMgr:RefreshMapView(DeltaTime)\` and \`MapViewMgr:Refresh(...)\`. Thus the off-screen indicator position/visibility update is driven from the controller's per-frame tick path.
- \`c_UMG_BigMap_Main:UpdatePointer\` source lines 1018–1035:
  - calls \`self.MapView:CalcRectIndicator(Position.X, Position.Y)\`;
  - when \`InEllipse\` is true, collapses \`Panel_Arrow\`, \`Panel_Track\`, and \`Button_Track\`;
  - otherwise sets those panels visible (hit-test-invisible for the two visual panels);
  - sets the pointer CanvasSlot position from \`OffsetX/OffsetY\`;
  - sets parent \`Panel_Track\` angle to \`TargetAngle - 90\`.
- There is **no** \`PlayAnimation\`, \`PlayAnimationForward\`, \`PlayAnimationReverse\`, \`StopAnimation\`, or equivalent animation invocation inside the exported \`UpdatePointer\` body. Do not attribute \`Map_Loop\`, \`Track_In\`, or \`Track_Out\` playback to this function.
- \`Pointer_bPlayAnimation\` occurs in the Lua report's \`GeneratedVMBindInfo_ReadOnly\` field-type map and as a serialized string constant. This is only evidence that a VM-bindable boolean key exists; it does not prove that the off-screen pointer sets it or that it starts one of these three animations.
- The existing native \`USPMapSystem_CalcRectIndicator\` trace confirms the geometry routine and its direct caller path, not an animation callsite.

### Evidence boundary
- §§107–110 establish that the non-\`_2K_\` Pointer class contains the three WidgetAnimation assets and their bindings/keyframes. Those serialized MovieScene exports contain animation data, not the event/runtime callsite.
- The previously committed CDO trace reports \`bHasScriptImplementedTick=false\` and \`bHasScriptImplementedPaint=false\` for \`Default__UMG_MiniMap_Pointer_C\`; this alone does not establish that its generated class has no other compiled event/function logic.
- No current evidence proves whether \`Map_Loop\` auto-plays, is started by a Blueprint-generated function, is started by an animation-player extension, or is controlled outside the Pointer widget by another system.

### Next exact read-only operation
- Completed in §112: the existing export was inspected (123 Pointer package objects, including the class and animation-player extension); no UFunction or event-graph objects were present in that export.
- Completed in §113: the full Lua controller report was cross-scanned and revealed the direct \`Map_Loop\` call in \`OnShow\`; \`UpdatePointer\` itself still does not start animations.
- Next investigate whether another controller/native path calls \`Track_In\` or \`Track_Out\`. Do not re-export or rebuild for the data already present.

### Scope guardrails
- Continue only the off-screen BigMap indicator composite and animation trigger.
- Keep the two confirmed Track mappings and keyframes from §110 unchanged.
- Do not adjust the central marker \`yaw + 270°\`, map projection/crop, player world position, C reader, JSON schema, or window chrome.
- No HUD code was changed and no runtime playback behavior was tested.

### State before archival commit
- \`main\`: \`5864b6aabc2c8dd3f43846f619e0daf1229feda3\`.
- Rules reread: \`archive/docs/REPOSITORY_RULES.md\`, blob \`2bf0485c6621b366467ceae364cfc983cc10a20c\`.
- Worklog reread: \`archive/docs/SILVER_PALACE_MAP_WORKLOG.md\`, blob \`c0c264779c8c3ddaa3dabd85453c7e68362a5859\`.
- \`j.txt\` remains unchanged at blob \`2539ded92b4f009a6e123df2ecd36fa98def0aa7\`.


## 112. Non-2K Pointer class and animation-player metadata exported — 2026-12-20

### Raw result preserved and root upload relocated
- The full user terminal output originally uploaded as the root file \`бябя.txt\` is moved without content changes to \`archive/reports/probes/SilverPalace_Non2K_BigMap_Pointer_Class_And_Animation_Player_Export_20261220.txt\`.
- The source root file was created in commit \`426594189a47793df445c4709f675391ddf0607b\`; the original blob SHA was \`54a6a968e4530f09bded3b7148b3cf08c2f70fb0\`. The archived raw report retains that exact blob content.
- Its descriptive filename identifies the correct non-\`_2K_\` \`UMG_MiniMap_Pointer_C\` class and \`WidgetAnimationPlayerDataExtension\` export. The root artifact is removed in the same commit, restoring the repository's exact two-entry root layout.

### Export coverage
- The report says \`POINTER PACKAGE EXPORT OBJECTS: 123\` and \`SELECTED CLASS / FUNCTION / ANIMATION OBJECTS: 123\`.
- Exported types include:
  - 1 \`WidgetBlueprintGeneratedClass\` (\`UMG_MiniMap_Pointer_C\`);
  - 1 \`WidgetAnimationPlayerDataExtension\`;
  - 6 \`WidgetAnimation\` objects;
  - 6 \`MovieScene\` objects and their compiled data;
  - 5 \`MovieScene2DTransformSection\` objects, 5 transform tracks, 11 float sections, 11 float tracks, and 32 built-in easing-function objects;
  - the corresponding WidgetTree, panels, images, slots, and CDO.
- The type inventory contains **no \`UFunction\` object and no generated Blueprint function/event-graph export**. The 32 \`MovieSceneBuiltInEasingFunction\` entries are easing objects associated with animation sections, not UFunctions and not evidence of calls to \`PlayAnimation\`.

### What the animation-player extension actually records
- \`AnimationInfoByName\` includes six entries: \`Map_Click\`, \`Click_Loop\`, \`Click_Out\`, \`Map_Loop\`, \`Track_In\`, and \`Track_Out\`.
- Each entry has \`bAllowScalePlayBack=false\` and \`bIsAutoReset=false\`.
- \`AnimationObjectByName\` maps each name to its serialized WidgetAnimation object; the extension also lists the six names in \`BakedBlueprintAnimationNames\`.
- This extension export has no \`bAutoPlay\` / \`AutoPlay\` field. The whole uploaded transcript contains no \`PlayAnimation\`, \`PlayAnimationForward\`, \`PlayAnimationReverse\`, or \`StopAnimation\` text.
- These facts establish the registered animation names and player metadata. They do **not** prove that an animation is or is not started automatically by code outside this extension, nor do they identify the runtime callsite.

### Current conclusion about playback trigger
- Combined with §111, the BigMap Lua controller's \`UpdatePointer\` path remains only a per-tick visibility/position/rotation updater; it contains no animation invocation.
- The focused class export itself does not expose a Blueprint `UFunction`/event-graph object to inspect for playback calls. §113 subsequently identifies the parent BigMap controller's explicit `Map_Loop` call in `OnShow`; the trigger for `Track_In` and `Track_Out` remains unlocated.
- Do not infer autoplay solely because the animation objects are registered in the WidgetBlueprintGeneratedClass or because the player extension contains \`AnimationInfoByName\`.
- The parent BigMap controller's `Map_Loop` call is now confirmed in §113. The next target is the caller/engine bridge for `Track_In` and `Track_Out`; search for those exact animation property names and any `PlayAnimation` invocation on the Pointer, without broadening to unrelated map animations.

### Scope guardrails
- Continue only the off-screen BigMap indicator composite and its playback trigger.
- Preserve §110's confirmed mapping: Track 0 → \`Img_Track_2\` / \`Img_BigMap_Select_5\`; Track 1 → \`Img_Track_1\` / \`Img_BigMap_Bg_5\`.
- Do not adjust the central marker \`yaw + 270°\`, map projection/crop, world position, C reader, schema, or window chrome.
- No HUD code was changed and no in-game playback test was performed.

### State before archival commit
- \`main\`: \`426594189a47793df445c4709f675391ddf0607b\`.
- Rules reread: \`archive/docs/REPOSITORY_RULES.md\`, blob \`2bf0485c6621b366467ceae364cfc983cc10a20c\`.
- Worklog reread: \`archive/docs/SILVER_PALACE_MAP_WORKLOG.md\`, blob \`515ba98f5269d090327e8058e8807dbc9daf3a05\`.
- \`j.txt\` remains unchanged at blob \`2539ded92b4f009a6e123df2ecd36fa98def0aa7\`.


## 113. Map_Loop is explicitly started by BigMap OnShow; Track_In/Out remain unresolved — 2026-12-20

### Exact callsite from the already archived Lua source report
- Source: \`archive/reports/probes/SilverPalace_BigMap_UpdatePointer_Lua_Probe.txt\`, generated from the existing \`UMG_BigMap_Main\` Lua bytecode.
- The function header is \`function c_UMG_BigMap_Main:OnShow()\` (Lua source line 746 in the archived excerpt). Its body performs:
  - \`self.bTagSelected = false\`;
  - clears \`self.OverlapList\`;
  - resets modal-list state;
  - calls \`UpdateZoom()\` and \`UpdateMapName()\`;
  - then calls **\`self.WidgetBP.Pointer:PlayAnimation(self.WidgetBP.Pointer.Map_Loop, 0, 0)\`** (Lua source line 753).
- This establishes a concrete runtime trigger for \`Map_Loop\`: the parent BigMap controller calls it from \`OnShow\`, as the large map is shown. It is not conditioned on \`CalcRectIndicator\` returning out-of-bounds.
- The arguments are preserved exactly as exported: \`Map_Loop, 0, 0\`. Do not infer the meaning of the two zero arguments in this report; no separate signature/API contract has yet been confirmed.
- The call occurs before the remainder of OnShow (currency list update, panel alignment, opening the BigMap panel, setting pointer scale/visibility, input setup).

### Relationship to the off-screen visibility branch
- §111 remains correct: \`UpdatePointer\` is called from the per-frame BigMap tick and only uses \`CalcRectIndicator\` to toggle \`Panel_Arrow\`, \`Panel_Track\`, and \`Button_Track\`, position the Pointer, and rotate \`Panel_Track\`. It does not call \`PlayAnimation\`.
- Therefore the known behavior is:
  1. BigMap \`OnShow\` starts \`Map_Loop\` on the Pointer.
  2. Per-frame \`UpdatePointer\` independently shows/collapses the off-screen visual layers according to \`InEllipse\`.
  3. When the character is in-bounds the visual layers are collapsed; when out-of-bounds they are shown. The animation player is not restarted by each bounds transition in this Lua controller.
- This is consistent with the ring pulse appearing when the off-screen indicator is visible, even though its loop is started at BigMap show time rather than at the out-of-bounds crossing.

### Track_In and Track_Out search result
- A complete scan of the decompiled source excerpt found no call to \`Pointer:PlayAnimation(Pointer.Track_In...)\`, \`Pointer:PlayAnimation(Pointer.Track_Out...)\`, nor a call to \`StopAnimation\` for those Pointer animations in \`c_UMG_BigMap_Main\`.
- The same source contains \`PlayAnimation\` calls for the separate \`Multiple_Select.Select_In\` and \`Multiple_Select.Select_Out\` animations; those are unrelated to the off-screen Pointer.
- The Pointer class does export the \`Track_In\` and \`Track_Out\` WidgetAnimation assets and the animation-player extension registers them (§112), but their runtime caller remains unverified. Do not claim they are unused globally.
- \`OnHidden\` (source lines 1044–1063) contains input cleanup and \`RemoveOperation()\`, but no explicit Pointer animation stop in this controller. No claim is made about animation behavior after the widget is hidden.

### Updated conclusion
- **Confirmed:** \`Map_Loop\` is explicitly started in BigMap \`OnShow\`.
- **Not confirmed:** what invokes \`Track_In\` and \`Track_Out\`; whether another system stops \`Map_Loop\` on hide; and the exact loop-count semantics of the two literal zero arguments.
- The export metadata itself has no autoplay flag; that does not contradict the explicit Lua call found here.

### Next exact operation
1. Search the remaining relevant Lua/UI controller modules and native bridge for references to the Pointer animation properties \`Track_In\` and \`Track_Out\`, and for calls on \`WidgetBP.Pointer\` to \`PlayAnimation\` / \`StopAnimation\`.
2. If the references do not appear in Lua, inspect the native animation-player API bridge used by \`SPUserWidgetBase\` / \`WidgetAnimationPlayerDataExtension\` and the Pointer class's construction/visibility callbacks.
3. Keep the query narrow: no 2K widget, minimap subsystem, central marker, map projection/crop, player position, C reader, schema, or window chrome changes.

### Scope guardrails
- Continue only the off-screen BigMap indicator composite and its playback trigger.
- Preserve §110's confirmed layer mapping and scale/opacity keyframes.
- No HUD code was changed and no game runtime test was performed.

### State before archival commit
- \`main\`: \`c41da3d3816044f45494b2aa7671b6f9c3ab964b\`.
- Rules reread: \`archive/docs/REPOSITORY_RULES.md\`, blob \`2bf0485c6621b366467ceae364cfc983cc10a20c\`.
- Worklog reread: \`archive/docs/SILVER_PALACE_MAP_WORKLOG.md\`, blob \`39690700d7494e4cc33383bf7b4e61af4f7519b3\`.
- The full Lua source report remains at \`archive/reports/probes/SilverPalace_BigMap_UpdatePointer_Lua_Probe.txt\`, blob \`715005edb02aa9ec6077568d9be18b542a4020af\`.
- The freshly uploaded Pointer class/animation-player export remains at \`archive/reports/probes/SilverPalace_Non2K_BigMap_Pointer_Class_And_Animation_Player_Export_20261220.txt\`.
- \`j.txt\` remains unchanged at blob \`2539ded92b4f009a6e123df2ecd36fa98def0aa7\`.


## 114. Prioritized Lua subset scanned; full ScriptRelease export located for complete callsite search — 2026-12-20

### Existing full-export evidence recovered from the committed probe report
- Source: `archive/reports/probes/MapUiScriptContainerProbe_Report.txt`.
- The archived Script Container Probe report records the full ScriptRelease PAK at 7,293 files (`luac=7293`) and shows the bytecode files saved with `reason=scriptrelease-full-export`.
- Its final summary records 7,550 script-like files scanned across the selected sources, 7,340 files saved, and zero read errors.
- The exact output directory recorded by that run is `/Users/denisrazuvaev/SilverPalaceMapInventory/map_image_probe/ui_map_script_container_probe_upstream_7d38ec3`. Reuse it; do not re-export the PAK.
- This is an existing local export from the previous successful probe. This response did not rerun or regenerate it.

### Nine-module priority archive string scan
- The committed `archive/evidence/map_lua_priority.zip` contains exactly nine ScriptRelease bytecode modules: `lt_Common_Map_MapStatus`, `s_CSM_M_MapDebug`, `SM_Common_MapUI`, `lt_Common_MapUI_MapViewMgr`, `c_UMG_MiniMap`, `c_UMG_BigMap_Main`, `s_CSM_M_Map`, `lt_Common_MUI_MapTileMgr`, and `UMG_MapView_Bind`.
- The ZIP entries were read and their DEFLATE payloads inspected for ASCII constant strings. This was a bytecode constant scan, not a Lua decompilation or control-flow analysis.
- No exact `Track_In` or `Track_Out` literal was found in these nine modules.
- `c_UMG_BigMap_Main` contains the Pointer / `Map_Loop` / `PlayAnimation` constants already tied to the exact `OnShow` callsite in §113. Its `PlayAnimation` strings elsewhere in the bytecode include UI elements unrelated to Pointer, plus the separate `Multiple_Select.Select_In/Select_Out` calls.
- `c_UMG_MiniMap` contains `PlayAnimation` and `StopAnimation` strings for radar/time-related animation routines; these do not identify the BigMap Pointer animations.
- `s_CSM_M_Map` contains the camel-case token `TrackIn` near `TrackInfo` / `CacheNetTrackTagList` / `HandleNetTrackTag`; this is not an exact match for WidgetAnimation property `Track_In` and is not evidence of Pointer animation playback.
- The nine-module scan does not justify a global claim that `Track_In` / `Track_Out` are unused.

### New complete-export scanner
- Added reusable scanner: `archive/source/tools/map_asset_inventory/chest_probe/bigmap_pointer_animation_callsite_scan.py`.
- It reads all `.luac` files in the exact existing full-export directory, searches ASCII and UTF-16LE bytecode constants for `Track_In`, `Track_Out`, camel-case variants, `Map_Loop`, `PlayAnimation`, `StopAnimation`, and `Pointer`, and saves a dated plain-text report under the existing `SilverPalaceMapInventory/map_image_probe` directory.
- The script explicitly labels its result as a constant-string scan, not decompilation or control-flow proof.
- **Not yet run against the full 7,293-module local export in this response.** No complete-export negative result is claimed.

### Native bridge status
- The native animation-player bridge and `SPUserWidgetBase` path have not yet been inspected in the active IDA database. No IDA rename, comment, patch, process attachment, live-memory read, or game modification was performed.

### Next exact operation
1. Run the new scanner against the already existing full ScriptRelease export and inspect its report; do not rerun extraction.
2. If exact Pointer `Track_In` / `Track_Out` callers remain absent, continue into the existing IDA database to trace the native `PlayAnimation` / `StopAnimation` bridge and any animation-player callbacks. Read `IDA_ANALYSIS_RULES.md` before producing that probe.
3. Preserve the resulting raw terminal report separately and update this worklog before another analysis step.

### Scope guardrails
- Continue only the non-`_2K_` BigMap off-screen Pointer animation trigger and composite.
- Preserve §110's confirmed layer mapping and scale/opacity keyframes.
- Do not touch the central marker `yaw + 270°`, map projection/crop, world position, C reader, schema, HUD code, or window chrome.
- No HUD build or runtime playback test was performed.


## 115. Read-only IDA probe prepared for native animation-player bridge — 2026-12-20

### IDA rules reread
- Read `archive/source/tools/map_asset_inventory/chest_probe/IDA_ANALYSIS_RULES.md` before preparing this probe.
- The probe is read-only. It does not rename functions, alter comments, patch instructions, attach to the game, read live memory, or write game memory.
- No current IDB function name or comment was changed.

### New probe
- Added `archive/source/tools/map_asset_inventory/chest_probe/ida_bigmap_pointer_animation_bridge_trace.py`.
- It records the active IDA database name and image base, scans readable IDA segments in bounded chunks for ASCII and UTF-16LE forms of `SPUserWidgetBase`, `WidgetAnimationPlayerDataExtension`, `WidgetAnimation`, `PlayAnimation`, `PlayAnimationForward`, `PlayAnimationReverse`, `StopAnimation`, `AnimationInfoByName`, `AnimationObjectByName`, `Map_Loop`, `Track_In`, and `Track_Out`.
- For each recorded literal address it lists any xrefs already defined at that exact address; it also lists existing IDA names containing those tokens. It does not infer a function role from nearby strings.
- Output path: `~/SilverPalaceMapInventory/map_image_probe/SilverPalace_IDA_BigMap_Pointer_Animation_Bridge_Trace_20261220.txt`.
- **Not yet executed in IDA.** No native caller or bridge behavior has been confirmed by this probe yet.

### Next exact operation
1. Run the new full-export Lua bytecode string scanner from §114.
2. Run the new read-only IDA probe in the already-open SilverPalaceClient database. Inspect raw hits and any xrefs; distinguish direct callsites from NamePool/string data.
3. Only after a concrete native method body or caller is established should a new function be renamed, commented, or added to the cumulative manifest. Keep any rename payload limited to the exact delta.

### Scope guardrails
- Continue only the non-`_2K_` BigMap Pointer animation trigger and composite.
- Preserve all confirmed animation bindings/keyframes and the existing central marker calibration.
- No IDB changes, HUD code changes, build, or runtime playback test were performed.


## 116. Full ScriptRelease Lua bytecode scan finds no BigMap Track_In/Track_Out literals — 2026-12-20

### User-supplied report preserved and root upload relocated
- The user uploaded `SilverPalace_BigMap_Pointer_Animation_Callsite_Scan_20261220.txt` as a root file in commit `221e89cd3cb50f923f07a089f62b3ae73a39049f`.
- Repository rules prohibit project artifacts at the root. The report was copied verbatim to `archive/reports/probes/SilverPalace_BigMap_Pointer_Animation_Callsite_Scan_20261220.txt`, read back, and verified to retain the original blob SHA `10e6501cfda713f45991fb0bedf802b9aa4d9319`; the misplaced root copy was then deleted.
- Move commits: copy `6e304dfd551302dd8b478bcad8cfe388a586db82`; root-copy removal `0c028b6605175d18971be46ab0a94307ea7874ff`.
- Root is restored to exactly `archive/` and `j.txt`; `j.txt` blob SHA remains `2539ded92b4f009a6e123df2ecd36fa98def0aa7`.

### Scan provenance and coverage
- The report was produced by the existing scanner `archive/source/tools/map_asset_inventory/chest_probe/bigmap_pointer_animation_callsite_scan.py`.
- It scanned the already-existing local export directory `~/SilverPalaceMapInventory/map_image_probe/ui_map_script_container_probe_upstream_7d38ec3`; no PAK re-extraction was performed.
- Report generation time: `2026-12-20T07:53:16+01:00`.
- Coverage: 7,293 `.luac` files, 0 read errors; ASCII and UTF-16LE bytecode constant strings.
- File counts: `Track_In` 5; `Track_Out` 0; `TrackIn` 69; `TrackOut` 0; `Map_Loop` 3; `PlayAnimation` 596; `StopAnimation` 218; `Pointer` 54.

### Exact Track_In hits are unrelated to the BigMap Pointer
- All five files containing the exact case-sensitive `Track_In` literal are Horse Race / horse-challenge modules:
  - `ProtoMsgId.luac`: Horse Track Info request/response protocol names;
  - `TrackConfig.luac`: Horse Challenge track-interactive configuration;
  - `s_CSM_HR_HorseRaceData.luac`: horse-race track state and protocol handling;
  - `s_HR_HRHS_HorseRaceHudSystem.luac`: HorseRaceTrackInfo request/response and HUD handling;
  - `s_HR_HR_HorseRaceTrackSystem.luac`: Horse Challenge track interaction.
- None of those five modules is the BigMap controller or the Pointer widget controller.
- No exact `Track_Out` literal occurs in any scanned `.luac` file.
- Therefore the scan provides no Lua bytecode constant-string evidence for a direct `Pointer.Track_In` or `Pointer.Track_Out` callsite. This is not proof that indirect/dynamic calls, hashed names, native callbacks, or other non-Lua paths do not exist.

### BigMap-specific observations and evidence limits
- `c_UMG_BigMap_Main.luac` contains one `Map_Loop` literal, Pointer binding constants, 18 `PlayAnimation` matches, and 2 `StopAnimation` matches.
- The already-confirmed direct `Map_Loop` call in `c_UMG_BigMap_Main:OnShow()` remains the control-flow evidence from §113. The string scan does not itself establish that the other generic `PlayAnimation` / `StopAnimation` constants refer to the Pointer.
- This probe is only a bytecode constant-string scan; it is not Lua decompilation, a call graph, or control-flow proof. Camel-case `TrackIn` hits are not equivalent to the serialized WidgetAnimation property name `Track_In`.

### Next exact operation: native IDA bridge trace
- The reusable read-only IDA script already exists at `archive/source/tools/map_asset_inventory/chest_probe/ida_bigmap_pointer_animation_bridge_trace.py`; keep it in this existing `archive/source/tools/map_asset_inventory/chest_probe/` source directory. Do not put IDA scripts in `archive/reports/probes/`.
- Its output path is `~/SilverPalaceMapInventory/map_image_probe/SilverPalace_IDA_BigMap_Pointer_Animation_Bridge_Trace_20261220.txt`; archive the resulting user trace under `archive/reports/ida/`.
- The IDA probe has **not yet been executed**. Run it in the already-open SilverPalaceClient IDA database, then inspect exact string hits, xrefs, disassembly, and existing function names. Treat xrefs to string storage as leads only; confirm actual callers from code before assigning function roles or names.
- Reuse the active IDB and existing names. Any future IDA rename/comment work must be a minimal delta and follow `IDA_ANALYSIS_RULES.md`; do not rerun or reapply the historical manifest.

### Scope and state
- Continue only the non-`_2K_` BigMap off-screen Pointer animation trigger and composite.
- Preserve §110's confirmed layer mapping/keyframes and §113's explicit `Map_Loop` callsite.
- Do not adjust the central marker `yaw + 270°`, map projection/crop, world position, C reader, schema, HUD code, or window chrome.
- No IDB changes, native bridge conclusion, HUD modification, build, or in-game runtime test was made by this scan.
- Rules reread: `archive/docs/REPOSITORY_RULES.md`, blob `2bf0485c6621b366467ceae364cfc983cc10a20c`.
- IDA rules reread: `archive/source/tools/map_asset_inventory/chest_probe/IDA_ANALYSIS_RULES.md`, blob `cb041e5dfddbef5d39f53c586d1c2b48b941f4a0`.
- Worklog before this entry: blob `ed439dc1bac9dda4d84dedcc7dd2229cdc879393`.
- `main` before this worklog update: `0c028b6605175d18971be46ab0a94307ea7874ff`.


## 117. Corrected IDA bridge trace output path to standard /tmp location — 2026-12-20

### Correction
- The output path recorded in §115 and implemented in the first version of `ida_bigmap_pointer_animation_bridge_trace.py` was wrong: it pointed into `~/SilverPalaceMapInventory/map_image_probe/`, a directory used by other map extraction/probe workflows, not the established location for IDA trace reports.
- Prior IDA probes in this same workstream (including `ida_bigmap_calc_rect_indicator_trace.py`, `ida_bigmap_rect_indicator_caller_angle_probe.py`, `ida_player_marker_rotation_trace.py`, and `ida_spmapview_native_trace.py`) write their reports directly into `/tmp/` and copy the report text with `/usr/bin/pbcopy`.
- Corrected the existing source script in place. It now writes to:
  `/tmp/SilverPalace_IDA_BigMap_Pointer_Animation_Bridge_Trace_20261220.txt`
- The script now also copies the complete generated report to the macOS clipboard using `/usr/bin/pbcopy`, matching the established IDA probe behavior.
- The script remains at `archive/source/tools/map_asset_inventory/chest_probe/ida_bigmap_pointer_animation_bridge_trace.py`; it was not moved into a reports directory.

### Verification
- Source change commit: `1ffac33b819aae02927b7f9d746e199ca5076589`.
- Corrected source blob: `cdda4b89ea94439c9b939bef0ba9d708f654ea60`.
- GitHub read-back matched the complete submitted source content and the exact `/tmp/` output assignment.
- The probe itself has **not** been run in IDA yet. No report existence, runtime execution, xref result, or native bridge finding is claimed.
- The IDA download destination remains `/tmp/ida_bigmap_pointer_animation_bridge_trace.py`; this is the local script file. The report output is the separate `/tmp/SilverPalace_IDA_BigMap_Pointer_Animation_Bridge_Trace_20261220.txt`.
- Repository rules reread: `2bf0485c6621b366467ceae364cfc983cc10a20c`. Previous worklog SHA: `9ce87a9d08dba397184a0c6ee04823f0cda33f22`.


## 118. Make BigMap IDA bridge report visible during execution and preserve failures — 2026-12-20

### User feedback and diagnosis
- User reported that `SilverPalace_IDA_BigMap_Pointer_Animation_Bridge_Trace_20261220.txt` did not appear after running the previous script revision.
- Inspection of the exact source at §117 confirmed that it wrote the output file only after the entire readable-segment scan, xref enumeration, and IDA-name scan had completed. Any exception before the final write left no report file; the outer handler printed a traceback to IDA's output only.
- Therefore absence of the TXT did not establish whether the scan was still running, stalled, or had failed.

### Script correction
- Updated the existing source in place:
  `archive/source/tools/map_asset_inventory/chest_probe/ida_bigmap_pointer_animation_bridge_trace.py`.
- New behavior:
  1. Enumerates readable segments and establishes a chunk total.
  2. Creates/overwrites the report at the start of the actual byte scan with `SCAN_STATUS: RUNNING`.
  3. Rewrites a progress snapshot every 8 scan chunks and at segment boundaries. The snapshot contains completed segments, scanned chunks, bytes read, unreadable chunks, and current token hit counts.
  4. Writes `SCAN_STATUS: BUILDING_XREFS_AND_NAME_LIST` before the xref/name phase.
  5. Writes progress during large IDA name enumeration.
  6. On a caught exception, appends `SCAN_STATUS: ERROR` and the traceback to the same report path.
  7. On success, finishes with `SCAN_STATUS: COMPLETE`, then copies the final report to the clipboard using `/usr/bin/pbcopy`.
- Exact report path remains:
  `/tmp/SilverPalace_IDA_BigMap_Pointer_Animation_Bridge_Trace_20261220.txt`.
- This is the report file, distinct from the local script download path `/tmp/ida_bigmap_pointer_animation_bridge_trace.py`.

### Verification boundary
- Source update commit: `d672caeb75dbe88bc516d47f995362bb40456dc5`.
- Read-back source blob: `3453ad20c50c0ad3d55d29e86d4b5f7ba68ba7c7`.
- Read-back confirms initial checkpoint, periodic checkpoints, error traceback append, final COMPLETE status, and clipboard copy call.
- Attempted to run a local `py_compile` against the immutable raw GitHub URL in the assistant container, but DNS resolution for `raw.githubusercontent.com` failed. No successful compile check is claimed.
- The script has not yet been rerun in the user's IDA database. No report existence, runtime completion, native xref, or animation bridge behavior is claimed.
- The user's previous download in `/tmp/` is stale relative to this correction and must be replaced with the new immutable revision before running again.

### Next exact operation
- Redownload the corrected script from commit `d672caeb75dbe88bc516d47f995362bb40456dc5` into `/tmp/ida_bigmap_pointer_animation_bridge_trace.py`, then run that exact file through IDA Pro → File → Script file….
- The report file should become visible once segment enumeration completes, with `SCAN_STATUS: RUNNING`; it should then update during scanning. If it records `SCAN_STATUS: ERROR`, inspect the appended traceback. If it records `SCAN_STATUS: COMPLETE`, provide the TXT contents for review.
- Keep the raw user-run report under `archive/reports/ida/` once supplied; do not put IDA scripts in report directories or reports in the map-image export folder.

### Scope
- Read-only IDA database inspection only. No function renames/comments, executable patches, process attachment, live-memory reads, or game writes were added by this correction.


## 119. Fix IDA 9.4 segment-name API argument; preserve first bridge trace failure — 2026-12-20

### User-run result preserved verbatim
- The complete user-pasted IDA output is archived at:
  archive/reports/ida/SilverPalace_IDA_BigMap_Pointer_Animation_Bridge_Trace_API_Error_20261220.txt.
- GitHub read-back preserves the exact submitted text; blob SHA: e8d6b7820d527cb901fc0b04a19abf04b45bcb06.
- Report identifies the active database as SilverPalaceClient, ImageBase 0x100000000, and the intended output file under /tmp/.
- It enumerated 63 readable segments out of 65 and calculated 86 chunks, but failed before the first ida_bytes.get_bytes call: Chunks scanned: 0 / 86, Bytes returned by get_bytes: 0.
- Thus all displayed string-hit counts of zero are uninitialized/pre-scan counts, not negative scan findings. No strings/xrefs were actually tested.

### Exact failure and cause
- The first segment-loop iteration called: ida_segment.get_segm_name(seg.start_ea).
- In this IDA 9.4 environment, ida_segment.get_segm_name expects a segment_t object, not an EA integer. The user's traceback confirms the SWIG overload rejection.
- The current official IDAPython reference documents the wrapper as get_segm_name(segment_t s, flags=0); this matches the actual seg object returned by ida_segment.getseg(seg_start).
- This was a script/API compatibility bug, not an IDB issue or a problem with the user's execution.

### Source correction
- Updated the exact failing statement in: archive/source/tools/map_asset_inventory/chest_probe/ida_bigmap_pointer_animation_bridge_trace.py.
- Correct form: seg_name = ida_segment.get_segm_name(seg).
- No other scan logic, chunk size, output path, hit limits, IDA database names/comments, or game data were changed.
- Corrected source commit: 60aff7e6c80c1245d3cbf970508b6d4a77d9c27f.
- Corrected source blob: fa5eced9b4f40eaddfb2db374cf6a8d569db17a4.
- GitHub read-back confirms the old EA argument is absent and the segment_t argument is present.

### Next exact operation
- Redownload the corrected script from immutable commit 60aff7e6c80c1245d3cbf970508b6d4a77d9c27f into /tmp/ida_bigmap_pointer_animation_bridge_trace.py.
- Run that file in the existing IDA 9.4 SilverPalaceClient database via File → Script file….
- The report output remains /tmp/SilverPalace_IDA_BigMap_Pointer_Animation_Bridge_Trace_20261220.txt. It should progress beyond segment enumeration and show nonzero chunks/bytes before any hit counts are interpreted.
- The previous report remains an archived error record; the next run should overwrite the /tmp/ working TXT with its new checkpoints and final result. When the run completes or fails, preserve that new user output separately under archive/reports/ida/.

### Scope and safety
- The trace remains read-only. No function rename/comment, patch, process attachment, live-memory read, or game-memory write was performed.
- Continue only the non-_2K_ BigMap Pointer animation trigger/animation-player bridge path.
- Repository rules reread: 2bf0485c6621b366467ceae364cfc983cc10a20c.
- IDA rules reread: cb041e5dfddbef5d39f53c586d1c2b48b941f4a0.
- Worklog before this entry: ef3b57fa0344ae490d2ba1a18aeccd69bf38740d.
- main before this worklog update: 60aff7e6c80c1245d3cbf970508b6d4a77d9c27f.


## 120. Native BigMap animation bridge string scan completed; six function bodies queued — 2026-12-20

### User-run IDA result
- The completed user report is stored at: archive/reports/ida/SilverPalace_IDA_BigMap_Pointer_Animation_Bridge_Trace_20261220.txt.
- Database: SilverPalaceClient; ImageBase: 0x100000000.
- 63 readable segments out of 65 candidates; all 86/86 chunks scanned; 224,262,072 bytes returned by get_bytes; zero unreadable chunks.
- Search covered ASCII and UTF-16LE strings for SPUserWidgetBase, WidgetAnimationPlayerDataExtension, WidgetAnimation, PlayAnimation variants, StopAnimation, AnimationInfoByName, AnimationObjectByName, Map_Loop, Track_In, and Track_Out.
- Recorded hit counts: SPUserWidgetBase 5; WidgetAnimationPlayerDataExtension 1; WidgetAnimation 100 (per-token cap reached); PlayAnimation 43; PlayAnimationForward 7; PlayAnimationReverse 7; StopAnimation 9; AnimationInfoByName 2; AnimationObjectByName 2; Map_Loop 0; Track_In 0; Track_Out 0.
- IDA name inventory scanned 663,899 names and found 21 names matching the terms. The four Track_In matches are CRI audio track initialization functions, not BigMap Pointer animation callsites. SDL stopAnimation is also unrelated.

### Direct string-reference candidates
- The PlayAnimationForward and PlayAnimation UTF-16LE references at 0x104CD60C8 and 0x104CD6328 both belong to sub_104CB7374. The listed instructions are ADRP/ADD address loads for strings; these xrefs are not themselves PlayAnimation call instructions.
- WidgetAnimationPlayerDataExtension references belong to sub_105867BC4 (0x105867C30), sub_105867D10 (0x105867D7C), and sub_1058710E4 (0x105871158 and 0x105871228). Their exact roles remain unresolved until the function bodies and call relations are read.
- SPUserWidgetBase references belong to sub_1063D8AF8 (0x1063D8B60) and sub_1063D8BB4 (0x1063D8C20). Their exact roles are likewise unresolved.
- Additional WidgetAnimation reflection/type references occur in sub_10361ED08, sub_1036235FC, sub_1036236BC, sub_103623770, and sub_103624234. WidgetAnimationBinding and WidgetAnimationDelegateBinding references occur in sub_103623F3C and sub_1036240C8. Those are secondary reflection candidates, not yet playback callsites.
- AnimationInfoByName and AnimationObjectByName xrefs are in data locations outside IDA functions around 0x10BFED2E0–0x10BFED408. Do not interpret them as callable functions without inspecting the owning data structures.
- The absence of Map_Loop/Track_In/Track_Out in the scanned Mach-O strings does not contradict their presence in Lua/asset exports; those names can be stored in external cooked assets rather than the native image.

### New targeted read-only IDA probe
- Added archive/source/tools/map_asset_inventory/chest_probe/ida_bigmap_animation_bridge_function_trace.py.
- It dumps full disassembly, Hex-Rays pseudocode when available, current function type/comment, direct callers, and direct code targets for exactly six candidates: 0x104CB7374, 0x105867BC4, 0x105867D10, 0x1058710E4, 0x1063D8AF8, and 0x1063D8BB4.
- It also prints the exact eight string-reference instructions listed in the native scan, so string address loads can be separated from real callsites.
- The probe is read-only: it does not rename functions, alter comments, patch instructions, attach to the game, read live memory, or write game memory.
- Output: /tmp/SilverPalace_IDA_BigMap_Animation_Bridge_Function_Trace.txt; final report is copied to the clipboard using /usr/bin/pbcopy.
- Script commit: ab8f05dc91403ad66c75e1a408a69c9a887384b8; source blob: fd55dc14ee725d88882254d9decab3dce4fa5421. GitHub read-back matched the complete uploaded source.
- The new targeted probe has not yet been executed in IDA.

### Next exact operation
- Download the new script from immutable commit ab8f05dc91403ad66c75e1a408a69c9a887384b8 into /tmp/ida_bigmap_animation_bridge_function_trace.py and run it via IDA Pro → File → Script file… in the existing SilverPalaceClient IDB.
- Review the bodies and call relations before assigning semantics. If a function is confirmed or supported as a hypothesis, apply only the corresponding incremental IDB name/comment delta according to IDA_ANALYSIS_RULES.md, then update the cumulative recovery manifest only after IDA verification.
- After the targeted result is supplied, continue into the static metadata xrefs for AnimationInfoByName/AnimationObjectByName only if the six function bodies do not identify the extension's role.

### Scope and preservation
- Preserve the non-_2K_ BigMap off-screen Pointer scope and all established animation-layer mappings/keyframes.
- Do not modify the central marker yaw + 270°, map projection/crop, world position, C reader, schema, HUD code, or window chrome.
- No IDB naming, runtime game test, HUD change, build, or executable modification was performed by this completed scan.
- Repository rules reread: 2bf0485c6621b366467ceae364cfc983cc10a20c.
- IDA rules reread: cb041e5dfddbef5d39f53c586d1c2b48b941f4a0.
- Worklog before this entry: 1a707c773d5a54ab0b08ba964eb1e6f3ac38dcdb.
- main before this worklog update: ab8f05dc91403ad66c75e1a408a69c9a887384b8.


## 121. Six-function trace resolves extension registration/accessor roles; targeted registration/data probe added — 2026-12-20

### User-run IDA trace
- User supplied a completed six-function trace from database SilverPalaceClient, ImageBase 0x100000000, generated 2026-12-20T08:14:21+01:00.
- The trace was marked COMPLETE. It contained the function bodies and Hex-Rays output for six requested addresses. Its key evidence is summarized in archive/reports/ida/SilverPalace_IDA_BigMap_Animation_Bridge_Function_Trace_Analysis_20261220.md (blob 08dbc1594c6471319f0e3946ad58b3198b96eaa7).
- Archival limitation: the analysis extract is not a byte-for-byte copy of the complete pasted terminal text. Do not represent it as the original raw transcript. The original complete output remains available in this conversation and should be re-supplied as a file if a byte-identical archive copy is required.

### Confirmed conclusions from function bodies
- sub_105867BC4 and sub_105867D10 are generated class-registration/static-class wrappers for /Script/UserWidgetAnimationPlayer::WidgetAnimationPlayerDataExtension. Both call sub_1012849E4 with class size 0x170 (368) and alignment 8. sub_105867BC4 has two direct callers in sub_107A85C50; sub_105867D10 had no direct caller in the reported xref set.
- sub_1058710E4 is an extension accessor/type-validation helper. It lazily registers/obtains WidgetAnimationPlayerDataExtension, calls sub_1037A99C8(a1, &class_object, a2), then validates the returned object's class hierarchy using metadata offsets +0x30 and +0x38. It has five direct callers: 0x10587105C, 0x1058712A8, 0x10587142C, 0x105873518, and 0x1058738A4.
- sub_1063D8AF8 and sub_1063D8BB4 are generated registration/static-class helpers for /Script/SPGameFramework::SPUserWidgetBase. The former also resolves the ActiveWidget property via sub_10128F6A4 at offset 0x34; the latter had 57 direct callers (listing capped at 40).
- sub_104CB7374 is a large one-time initializer/registration routine: range 0x104CB7374–0x104CF5F8C, size 0x3EC18, 64,260 instructions, guarded by byte_10D3DB569, with a large stack frame. Its only direct caller is sub_104D8A560 at 0x104D8A590.
- The PlayAnimationForward and PlayAnimation references are within that large initializer at 0x104CD60C8 and 0x104CD6328. The previous probe recorded the address-load side of these references only; it did not include local disassembly around those exact addresses. They are reflection/registration leads, not confirmed playback calls.
- The extension's AnimationInfoByName and AnimationObjectByName names have data xrefs around 0x10BFED2E0–0x10BFED408. The owning data structures have not yet been decoded.

### Analysis boundaries
- No evidence yet identifies the concrete native function that actually plays a UMG WidgetAnimation for this extension.
- Do not rename the six functions as playback implementations. The registration/accessor semantics above are confirmed from their bodies, but any actual IDB name/comment edits remain deferred until a separate minimal, evidence-backed name delta is prepared and verified.
- No IDB renames/comments, executable patches, process attachment, live-memory reads, game writes, runtime animation test, or HUD modifications were performed.

### New targeted read-only IDA probe
- Added archive/source/tools/map_asset_inventory/chest_probe/ida_bigmap_animation_bridge_registration_trace.py.
- It dumps local instruction context around 0x104CD60C8 and 0x104CD6328; function bodies/callers/callees/Hex-Rays pseudocode for sub_104D8A560, sub_105867C74, sub_105867D08, sub_1037A99C8, and the five callers of sub_1058710E4; and raw bytes/qword interpretations for the data region 0x10BFED2A0–0x10BFED430.
- It also enumerates xrefs for the AnimationInfoByName and AnimationObjectByName reflected names.
- Read-only: no IDB names/comments are modified; no patches, process attachment, live-memory reads, or game writes.
- Output: /tmp/SilverPalace_IDA_BigMap_Animation_Bridge_Registration_Trace.txt; final report is copied to the clipboard using /usr/bin/pbcopy.
- Script commit: 73813d00663cc61a776f39f234389fe689ca1b4d; source blob: c3488b15b9fb165a970cdd78c6ad9fe3735b690e. GitHub read-back verified the source.
- The new probe has not yet been executed in IDA.

### Next exact operation
- Download the script from immutable commit 73813d00663cc61a776f39f234389fe689ca1b4d into /tmp/ida_bigmap_animation_bridge_registration_trace.py, then run that exact file in the existing SilverPalaceClient IDB via IDA Pro → File → Script file….
- Review the two PlayAnimation contexts and extension data qwords before deciding whether the reflected names map to a real native UFunction implementation, an extension method table, or only metadata.
- Preserve all existing BigMap scope constraints, the central marker yaw + 270° calibration, and the established non-_2K_ Pointer layer/keyframe findings.

### Repository checks and provenance
- Repository rules reread: 2bf0485c6621b366467ceae364cfc983cc10a20c.
- IDA rules reread: cb041e5dfddbef5d39f53c586d1c2b48b941f4a0.
- Worklog before this entry: 0f9e844fa7168ba5850550b28845fce3697987ad.
- main before this worklog update: 73813d00663cc61a776f39f234389fe689ca1b4d.
