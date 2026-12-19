# MiniMap WorldID Trace

Generated: 2026-12-19
Scope: static Lua 5.4 bytecode trace of `c_UMG_MiniMap.lua` from `archive/evidence/map_lua_priority.zip`.
Method: inspect root closure map and targeted instructions in `OnInitialize` and `InitMapViewMgr`. Read-only analysis; no process attachment, live-memory read, injection, patch, or game-file write.

## Source

- ZIP: `archive/evidence/map_lua_priority.zip`
- ZIP blob SHA: `c2f2cccc10f1d3ec8f9d388e070c7c47f4a55ac1`
- Lua module: `ScriptRelease_PAK_SilverPalace_Content_ScriptBytecode_MOBILE_c_UMG_MiniMap.luac`
- Module uncompressed size: 16,468 bytes
- Lua source path embedded in chunk: `.../MainModule_BigWorld/SM_BW_SmallMap/Controller/c_UMG_MiniMap.lua`

## Confirmed OnInitialize path

The root closure table maps child prototype 0 to `OnInitialize`.

In `OnInitialize(self)`:
1. The controller resolves and stores `WorldRegion` via `GetOtherSubModule("WorldRegionModule")`.
2. It calls `self.WorldRegion:GetCurrentWorldID()`.
3. It stores the returned value in `self.WorldID`.
4. It obtains `self.MapView` from `WidgetBP.UMG_MapView`.
5. It calls `self:InitMapViewMgr()`.

The targeted instructions show the sequence:
- `GETFIELD self.WorldRegion`
- `SELF WorldRegion:GetCurrentWorldID`
- `CALL`
- `SETFIELD self.WorldID`
- obtain `WidgetBP.UMG_MapView`
- call `InitMapViewMgr`.

## Confirmed InitMapViewMgr path

The root closure table maps child prototype 1 to `InitMapViewMgr`.

In `InitMapViewMgr(self)`:
1. It calls `self.MapSys:GetMapConfigByMapID(self.WorldID)`.
2. It stores the returned configuration in `self.MapConfig`.
3. It calls `self.MapUISys:CreateMapViewMgr(self.WorldID, DataManager.DataEnumTypeConfig.MapType.MiniMap, self.MapView)`.
4. The resulting manager is stored in `self.MapViewMgr`.

This confirms the MiniMap's map-config lookup key is the value returned by `WorldRegion:GetCurrentWorldID()`. It is passed through as the world ID; it is not the `MapCfgID` itself.

## Joined data flow

Together with `s_CSM_M_Map` and the decoded `archive/data/c_worlddata.data`, the static path is:

`WorldRegion:GetCurrentWorldID()`
→ `self.WorldID`
→ `GetMapConfigByMapID(WorldID)`
→ `C_WorldData[WorldID].MapCfgID`
→ `GetMapConfig(MapCfgID)`
→ `MapConfig`
→ `CreateMapViewMgr(WorldID, MapType.MiniMap, MapView)`.

The decoded C_WorldData table has:
- MapCfgID 1 for WorldIDs 100, 101, 103, 104, 105, 106, 211, 213.
- MapCfgID 2 for WorldIDs 206, 230, 232.
- WorldID 205 has no MapCfgID.

## BigMap status

The `c_UMG_BigMap_Main.lua` `OnInitialize` prototype contains constants/references for `WorldRegion`, `GetCurrentWorldID`, `WorldID`, `GetMapConfigByMapID`, `CreateMapViewMgr`, and `MapType.BigMap`. The full call/argument sequence has not yet been verified in this trace, so it is not claimed to be identical to MiniMap.

## Still unverified

1. The numeric value returned by `WorldRegion:GetCurrentWorldID()` in the user's active game session.
2. The exact BigMap call/argument sequence.
3. Whether the resulting MapCfgID is 1 or 2 in the current session.
4. Whether the previously assembled map image corresponds to the selected table configuration. Earlier notes show an apparent grid-size discrepancy (the assembled image was described as 6×4, while C_MapTable configs 1 and 2 have `TileRowNum=8`, `TileColNum=10`). Do not rebuild the image; first reconcile which tile records and dimensions were actually used.
5. The final numeric relation between current native position and the existing assembled map image.

## Next step

Inspect the WorldRegion module implementation/runtime data path to establish the current numeric WorldID, then complete the BigMap trace and compare the selected C_MapTable configuration with the existing assembled image.
