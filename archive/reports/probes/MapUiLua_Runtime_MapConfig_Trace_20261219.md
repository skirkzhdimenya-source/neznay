# Silver Palace Lua Runtime Map Configuration Trace

Generated: 2026-12-19
Scope: static analysis of the nine priority Lua bytecode modules in `archive/evidence/map_lua_priority.zip`.
Method: Lua 5.4 chunk inspection and targeted prototype/instruction tracing. No process attachment, live-memory read, injection, patch, or game-file write.

## Input bundle

GitHub path: `archive/evidence/map_lua_priority.zip`
Git blob SHA: `c2f2cccc10f1d3ec8f9d388e070c7c47f4a55ac1`

Priority modules:
- `s_CSM_M_Map.luac`
- `lt_Common_Map_MapStatus.luac`
- `UMG_MapView_Bind.luac`
- `SM_Common_MapUI.luac`
- `lt_Common_MUI_MapTileMgr.luac`
- `lt_Common_MapUI_MapViewMgr.luac`
- `s_CSM_M_MapDebug.luac`
- `c_UMG_BigMap_Main.luac`
- `c_UMG_MiniMap.luac`

All nine files have Lua 5.4 bytecode headers.

## Confirmed runtime configuration chain

### World ID to map configuration

In `s_CSM_M_Map`:

1. `GetMapCfgIDByMapID(MapID)` reads the corresponding `C_WorldData` row and returns its `MapCfgID`.
2. `GetMapConfigByMapID(MapID)` calls `GetMapCfgIDByMapID(MapID)`, then passes that `MapCfgID` to `GetMapConfig(MapCfgID)`.
3. This establishes that `MapID` is a world/map lookup key, while `MapCfgID` is the configuration-row key. They must not be treated as interchangeable.

### Map-status creation and storage

In `s_CSM_M_Map`:

- `MakeMapStatus(MapID, MapType, MapConfig)` constructs the configured Lua class through `MapStatusClass:New(self, MapID, MapType, MapConfig)`.
- `CreateMapStatus(MapID, MapType, MapConfig)` calls `MakeMapStatus` and stores the result in `MapStatusData[MapType]`.
- `GetMapStatus(MapType)` retrieves the existing entry from `MapStatusData[MapType]`.

Therefore, the Lua status cache is keyed by `MapType`, not by `MapID`. The world/map ID still enters the constructor separately.

In `lt_Common_Map_MapStatus`, `OnConstruct` receives `MapID`, `MapType`, and `MapConfig`, creates the native status via the map system's `CreateMapStatus(MapType)`, and applies the map configuration through the registered `USPMapStatus` setters.

### Widget initialization and native projection

In `UMG_MapView_Bind`:

- `InitMap(MapID, MapType, MapConfig)` obtains the map system and calls `GetMapStatus(MapType)`.
- If no status exists for that type, it calls `CreateMapStatus(MapID, MapType, MapConfig)`.
- It then reads `MapImageOriginSize` from the native status and `TileSize` / `MapImagePath` from `MapConfig`.
- It calls `SPMapView:SetTileSize` and `SPMapView:SetMapSize`, and sizes the map-frame/canvas elements from `MapImageOriginSize`.
- The binder's `WorldPosToMapLocation` delegates to `CppMapStatus:WorldPosToMapLocation(WorldPos.X, WorldPos.Y)`.

This confirms the route from the caller-supplied world ID and config into the native projection object and tile-view geometry. It does not yet identify which caller supplies the active IDs.

### Tile configuration

In `s_CSM_M_Map`, `InitMapImageTile(WorldID)` obtains configuration through `WorldRegionModule:GetMapConfigByMapID(WorldID)` and uses the returned config's tile-sheet fields (`TileSheetName`, `TileRowNum`, and `TileColNum`) for tile initialization.

## TableData evidence and remaining gap

The existing report `archive/reports/probes/SilverPalace_Map_UI_TableData_Blueprint_Trace.txt` records this source file:

`SilverPalace/Content/TableData/Binary/Client/c_worlddata.data`
- Size: 669 bytes
- Previously exported to the user's local inventory as:
  `~/SilverPalaceMapInventory/map_image_probe/map_ui_parameter_trace_20261219_122601/TableData/SilverPalace_Content_TableData_Binary_Client_c_worlddata.data`

The 669-byte `c_worlddata.data` payload is not currently present in the repository tree. Its actual rows have not yet been decoded here, so no active `MapCfgID` is claimed.

## Still unverified

1. Which `MapID` / `MapType` the BigMap and MiniMap callers pass into `UMG_MapView_Bind.InitMap`.
2. Which `C_WorldData` row is active in the current game world and which `MapCfgID` it selects.
3. Whether that `MapCfgID` selects C_MapTable record 1 or 2 in the already decoded C_MapTable payload.
4. The complete numerical path by which `PixelSizeRate`, `TileSize`, and the world bounds produce `MapSizeInWorld` and `MapImageOriginSize`.

## Next concrete step

Add the existing 669-byte `c_worlddata.data` payload under `archive/data/tabledata/` (not the repository root), decode its `ID -> MapCfgID` rows, and then finish the BigMap/MiniMap caller trace. Continue to preserve the strict root layout: only `j.txt` and `archive/` at the root.
