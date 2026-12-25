# Silver Palace AutoMap Worklog

## Goal

Separate workstream from the historic map/HUD implementation and from Core SDK Explorer.

Goal: make chest/collection markers already visible around the player on the in-game mini map also appear on the large in-game map, while preserving the existing map image and working coordinate HUD.

Acceptance:
- identify the exact provider and data route used by the target chest markers;
- establish its TagType, icon configuration, unlock conditions, and zoom eligibility;
- understand why the large-map pipeline omits or filters those markers;
- only then choose a low-risk implementation;
- no game-memory or game-file writes, process attachment, or new PAK/UTOC/UCAS extraction as part of these probes.

## Repository roles and workflow

- skirkzhdimenya-source/neznay is the research source of truth. This worklog and durable interpretation belong here.
- skirkzhdimenya-source/SpMap is only a bidirectional file-transport channel for the user's ~/SilverPalaceAutoMap working copy. Do not browse/list/audit its contents or history. Fetch only exact paths already reported by the user and needed for the current task. Do not run analysis, builds, tests, or CI in SpMap. Do not overwrite, rename, or delete files there; create new paths only.
- Existing extracted Lua 5.4 bytecode and already-extracted table files only. No process access, live-memory read, IDA operation, game-file write, or game-memory write.
- No Core SDK/SDK export has been used in this investigation. The Lua path is analyzed with unluac 1.3.0; a native SDK step is not justified unless a specific required native boundary is established.
- The active task's local working directory is ~/SilverPalaceAutoMap; the original pre-git folder was preserved as ~/SilverPalaceAutoMap.before_git.20261225_005906.

## Current status — 2026-12-25

The collection-object path is the strongest candidate for the relevant mini-map markers. A concrete TagType for the user's chest markers is not yet confirmed because C_CollectionObjectIconInfo is flagged encrypted and was not present as an extracted table file.

### Confirmed Lua flow

The following full decompiled Lua sources were transferred by the user from SpMap commit 4b27127 to transfer/decompiled/MapDataFlowProbe_20261225/:
- s_CSM_M_Map.lua
- s_CSM_MUI_MapUI.lua
- s_CSM_M_MapTagUnlock.lua
- lt_Common_MUI_MiniMapMgr.lua
- lt_Common_Map_MapLayerBase.lua
- lt_Common_Map_WorldMapData.lua

The corresponding user-run MapDataFlowProbe completed: 7,302 Lua files scanned, 23 candidates, 23 decompiled, status COMPLETED. Full report was pushed to SpMap as reports/MapDataFlowProbe_20261225_010404/MapDataFlowProbe.txt.

Relevant map pipeline facts:
- BigMap and MiniMap both query shared world-map layer data, but have distinct query/indexing paths. BigMap uses per-zoom grids; MiniMap uses a separate mini-grid or fallback table.
- C_MapTagTable configuration is indexed by TagType; IsNeedRefreshTag filters visibility by location validity, unlock status, and ShowInBigMap / ShowInMiniMap according to current map type.
- BuildBigMapSystemData() disables queueing and mini-map indexing, drains queued tags, broadcasts all ParentSubModule.SetTagNotifyMap delegates with Broadcast(true, {}), re-enables mini-map indexing, broadcasts Delegate_OnOpenBigMap, then builds the big-map grids.
- SetLayerTagData inserts new tags into general LayerTags; mini-map indexing is separately gated by bNeedSetTagInMiniMap and ShowInMiniMap.

### Collection-object provider confirmed

The user-run MapTagCallsiteProbe decompiled 42 candidate modules. The collection-object provider is s_BW_CO_CollectionUISystem (source path identifies SM_BW_CollectionObject/ModuleSystem/s_BW_CO_CollectionUISystem.lua).

Evidence in the complete decompiled source:
- Initialize_MiniMap() gets MapSubModule, the shared Map system, WorldRegionModule, and WorldCollectionSystem; it registers OnSetMapTagNotify with RegisterSystemSetTagNotify using UE.ESPLESystemType.CollectionObjectEditMode.
- GetMiniMapTagData(InCollectionID, bCheckStatus) reads static item info from WorldCollectionSystem, then P_WorldCollectObjTable[InCollectionID], P_CollectionTable[WorldData.TemplateID], and C_CollectionObjectIconInfo[CollectionConfig.IconID]. It returns IconConfig.TagType, IconConfig.MapIconID, world/block IDs, and location.
- SetCollectionObjectMapTag() writes the location and icon into MapModule:SetTagData(WorldID, TagData.TagType, TagData.TagID, Param).
- RemoveCollectionObjectMapTag() removes the same map tag.
- Important callsite behavior: OnSetMapTagNotify(bSetAll, InstanceIDs) returns unless bSetAll == false. Therefore it ignores the full-provider broadcast Broadcast(true, {}) performed by BuildBigMapSystemData(). It only adds tags when it receives a non-full update with explicit instance IDs.
- This is a confirmed gap in the full BigMap provider refresh for collection objects. It does not by itself prove the only reason a particular nearby chest is missing: per-type BigMap visibility and zoom constraints still apply, and previously streamed entries may remain in general layer storage.

### Parsed map-tag configuration

The corrected table transfer contained five unique extracted table payloads, with duplicate copies from two existing trace directories:
- c_maplayer.data — 239 bytes; SHA-256 571b272f266decbe82894f215248c4ca68e4a12495bee77b442e9517c5932b20; 5 rows.
- c_maptagtable.data — 2,696 bytes; SHA-256 090aa7a046096db3ea5a763ec1eb19e09c6aec50433c223490a922076de373f8; 44 rows.
- c_mapzoomlevel.data — 640 bytes; SHA-256 8550c0c1ab20f9ffbbc60678edadd7a55092256823b6270ba39dc014dc554628; 4 rows.
- c_mapzoomtype.data — 354 bytes; SHA-256 f545445cbc21f7ebb94072386403302d837814224e3c7f0940024138e154e8a4; 7 rows.
- p_worldcollectobjtable.data — 294,627 bytes; SHA-256 3d9ae6bb9812be5e7bdb17a5747acff5d2a552b1a6b9240c1d6e3e838a9d961e; 3,532 rows.

The C_MapTagTable parse is grounded in the protobuf schema embedded in the table payload. Tag types configured MiniMap=true but BigMap=false:
- 7 SpecialShop: layer 2, ZoomType 3 (Icon3, level 3 only).
- 23 Monster: layer 5, ZoomType 1 (Icon1, levels 1–4).
- 41 VitalCollection: layer 2, ZoomType 5 (Indoor, levels 3–4).
21 UrbanMemory is disabled on both BigMap and MiniMap.

In particular, TagType 41 (VitalCollection) is explicitly mini-map-only in C_MapTagTable, and its zoom configuration also restricts it to levels 3 and 4. This is a plausible explanation for the target chest behavior, but the chest-to-TagType mapping remains unverified. C_CollectionObjectIconInfo chooses the TagType, so do not equate every world collection object or chest with TagType 41.

Other collection-related map tag types:
- 32 CoreCollectionTrack: BigMap=true, MiniMap=true; separate path in s_BW_UM_UrbanMemory.
- 37 CollectionRegion: BigMap=true, MiniMap=true.
- 38 CollectionPlace: BigMap=true, MiniMap=true.
These types are not interchangeable with TagType 41.

The seven map zoom-type rows decode to:
- Icon1 (1): levels 1, 2, 3, 4.
- Icon2 (2): levels 2, 3.
- Icon3 (3): level 3.
- Icon4 (4): levels 2, 3, 4.
- Indoor (5): levels 3, 4.
- Region (6): level 1.
- SubRegion (7): level 2.

The five MapLayer rows use IDs 1–5, each mapped to the same-valued LayerType. The world collection table has 3,532 rows: CollectType 0 = 3,012; CollectType 1 = 520. These CollectType values have not been semantically decoded and must not be used to infer chest type.

### Missing configuration / current blocker

The existing MapUiResourceInventory.txt lists SilverPalace/Content/TableData/Binary/Client/c_collectionobjecticoninfo.data, size 874, encrypted=True. No extracted copy of that table was found in the target table directory. The table transfer likewise did not find:
- c_collectionobjecticoninfo.data
- p_collectiontable.data
- p_worldclientdatatable.data

The provider code requires both P_CollectionTable and C_CollectionObjectIconInfo to map P_WorldCollectObjTable.TemplateID → IconID → TagType/MapIconID. Consequently the exact tag type used by the target chest, and whether it is deliberately classified as VitalCollection, is not yet known.

### Probe / transport history and correction

- Full map-tag provider probe report: SpMap path reports/MapTagProviderProbe_20261225_010823/MapTagProviderProbe.txt, generated by the successful run with 7 modules decompiled.
- Map-tag callsite probe report: reports/MapTagCallsiteProbe_20261225_010954/MapTagCallsiteProbe.txt, 42 candidates decompiled.
- Collection config scan initially used exact basename matching and falsely reported zero table files. This was a script bug: extracted filenames are prefixed with the asset path. The corrected probe matches suffixes instead.
- Corrected table report: reports/MapCollectionTableDataProbe_20261225_011523/MapCollectionTableDataProbe.txt.
- User transfer directory: transfer/MapCollectionTableDataProbe_20261225_011523/, containing Base64 copies of the five unique tables above.
- User-reported SpMap commit: fe8127e. The chat-only run receipt is preserved in neznay at archive/reports/probes/SilverPalace_AutoMap_Collection_Table_Transfer_Chat_Receipt_20261225_011523.txt; it is explicitly a normalized transcription, not a byte-identical local report/log.
- Earlier flawed MapCollectionTagDataProbe found no tables because of the same basename-matching defect; it did successfully transfer four decompiled Lua files. Do not repeat that probe or mistake its zero-table count for true absence.

## Next step

1. Recover the exact C_CollectionObjectIconInfo and P_CollectionTable mapping from an already available/decrypted source if possible. Respect the current no-PAK/UTOC-re-extraction constraint; do not silently broaden to an extraction.
2. Establish the target chest's TemplateID, IconID, and IconConfig.TagType. Determine whether it is VitalCollection (41), CollectionRegion (37), CollectionPlace (38), or another type.
3. For the confirmed type, check ShowInBigMap, ZoomType, current zoom eligibility, unlock handling, location validity, and layer filter behavior.
4. Only then decide whether the correct solution is a tag-config/display issue, restoring collection tags during the BigMap full-provider broadcast, or a separate AutoMap overlay. Do not patch game scripts or alter the existing HUD/map image before the data path is resolved.

## Current conclusion

- Confirmed: collection-object map tags are produced by s_BW_CO_CollectionUISystem; its full-provider callback ignores bSetAll=true; TagType 41 (VitalCollection) is configured mini-map-only and appears only on map zoom levels 3–4.
- Unconfirmed: the user's chest markers use TagType 41; the exact collection icon mapping; whether the callback gap or the BigMap visibility configuration is the operative cause for the user's specific chest.
- No SDK usage, native probing, IDA operation, game-memory access, game-file modification, or new PAK/UTOC extraction was performed.
