# WorldRegion current MapID / WorldID trace

Date: 2026-12-19  
Source archive: `archive/evidence/ui_map_script_container_probe_upstream_7d38ec3.zip`  
Archive blob SHA: `414777a83ebe0dfd60d79ab3aff118018c959387`  
Archive size: 21,879,896 bytes; ZIP central directory has 7,342 entries (7,341 files and one directory entry).  
The archive contains 7,293 `.luac`, 28 `.uasset`, 12 `.json`, six `.data`, one `.txt`, and one `.uplugin` file.

## 1. Confirmed source modules

The archive contains the full required WorldRegion module family:

- `SM_Common_WorldRegion.luac` — 19,455 bytes
- `SMC_Common_WorldRegion.luac` — 2,264 bytes
- `SL_Common_WorldRegion.luac` — 1,392 bytes

It also contains the dependent systems:

- `s_CSM_WR_EnterMapCore.luac` — 9,841 bytes
- `s_CSM_WR_WorldSubRegionManager.luac` — 5,797 bytes
- `lt_Common_Map_WorldMapData.luac` — 4,896 bytes

The extracted `SM_Common_WorldRegion.luac` has a Lua 5.4 chunk header, the expected source path, and parses to 86 prototypes. The methods below are assigned to their public names by the module's root closure setup.

## 2. Current MapID comes from EnterMapCore

In `SM_Common_WorldRegion.lua`:

- `GetCurrentMapID`, source lines 143–149, delegates to `SubSystems.EnterMapCore:GetCurrentMapID()`.
- `GetCurrentWorldID`, lines 152–158, calls that getter. If the returned MapID is nil it returns `-1`; otherwise it computes `math.floor(MapID / 1,000,000,000)`.
- `GetCurrentHostMapID`, lines 175–181, delegates to `EnterMapCore:GetCurrentHostMapID()`.
- `GetCurrentHostWorldID`, lines 184–190, derives the host WorldID from the host MapID using the same 1,000,000,000 divisor.
- `GetWorldID`, lines 231–239, accepts an optional MapID; when omitted it uses the current MapID, then applies the same division and floor.
- `GetZoneID`, lines 242–250, uses a divisor of 1,000,000.
- `GetRegionID`, lines 253–261, uses a divisor of 1,000.
- `GetWorldIDByRegionID`, lines 272–274, uses the 1,000,000 divisor and floor operation on its input.

The three divisor constants in the bytecode payload decode as binary64 values 1,000,000,000; 1,000,000; and 1,000. The resulting hierarchy is therefore:

```
WorldID  = floor(MapID / 1,000,000,000)
ZoneID   = floor(MapID / 1,000,000)
RegionID = floor(MapID / 1,000)
```

This is a MapID-derived hierarchy. The current WorldID is not selected by looking at the map image.

## 3. EnterMapCore state and Sewer handling

In `s_CSM_WR_EnterMapCore.lua`:

- `OnConstruct`, lines 4–27, initializes `LogicMapID`, `InSewer`, `SewerWorldID`, and `SewerMapID`. It loads `DBConfig.TableType.P_MapDataTable` through `DataManager:GetTable` and stores it as `MapDataTable`.
- `GetCurrentMapID`, lines 248–254, returns `SewerMapID` when `InSewer` is true; otherwise it returns `LogicMapID`.
- `GetCurrentHostMapID`, lines 256–258, returns `LogicMapID`.
- `SetCurrentMapID`, lines 260–267, validates the requested ID against `MapDataTable[MapID]` and then assigns `LogicMapID`.
- `GetMapDataForID`, lines 273–279, reads a row from `MapDataTable`.
- `EnterSewer`, lines 297–307, validates the sewer map row and stores `InSewer=true`, `SewerWorldID`, and `SewerMapID`.
- `ExitSewer`, lines 309–313, resets the Sewer fields.

Consequently, when the player is in a Sewer, `GetCurrentWorldID()` derives the world from `SewerMapID`, while the host-world getter derives it from `LogicMapID`.

## 4. Host-world / Sewer-world mapping

`SM_Common_WorldRegion.OnConstruct`, lines 15–18, loads `C_WorldData` and stores it as `C_WorldDataMap`, then calls `InitWorldIDMapping()`.

`InitWorldIDMapping`, lines 621–631, loads `C_WPSewerNetwork` and constructs:

```
WorldIDMapping[SewerWorldID] = HostWorldID
```

`GetHostWorldID`, lines 222–228, obtains the normalized WorldID and resolves it through `WorldIDMapping`. `GetWorldBelong`, lines 709–712, returns `C_WorldDataMap[WorldID].BelongWorldID` when present, otherwise the original WorldID. These are separate host/belong relationships; they should not be confused with the basic MapID-to-WorldID division.

`GetCurrentWorldMapIDs`, lines 195–219, uses the current host map/world and iterates `P_MapDataTable`, collecting map rows whose `WorldID` matches the host WorldID.

## 5. Native world-subregion system

`s_CSM_WR_WorldSubRegionManager.OnConstruct`, lines 8–18, obtains the current MapID from `EnterMapCore` and passes it into `WorldSubRegionSystemUE:Init` together with `WorldSubRegionSystemConfigPath`.

The same module exposes `QueryMapIDByWorldPosition`, lines 128–139. It converts the supplied world position to an Unreal vector and calls the native `USPWorldRegionSystem:QueryMapIDByWorldPosition`. This is a second possible route to a MapID if a reliable live XYZ position is available.

## 6. Join to the map configuration tables

The already-decoded `archive/data/c_worlddata.data` contains 12 `C_WorldData` rows. The known rows map WorldIDs 100, 101, 103, 104, 105, 106, 211, and 213 to MapCfgID 1; WorldIDs 206, 230, and 232 to MapCfgID 2; row 205 has no MapCfgID.

The `C_MapTable` export in the new archive contains config rows 1 and 2. The earlier `c_worlddata.data` decode and `C_MapTable` analysis therefore provide the final lookup once the active WorldID is known:

```
active MapID
  -> floor(MapID / 1,000,000,000)
  -> C_WorldData[WorldID].MapCfgID
  -> C_MapTable[MapCfgID]
```

The new ZIP contains six `.data` files: `C_MapTable`, `C_MapRegionInfo_SP`, `C_MinimapConfigTable`, `C_HomeDecorationMapTable`, `C_MapTile_SP`, and `P_HomeDecorationMapTable`. It does **not** contain a `P_MapDataTable.data` export. The source module proves that the game loads that table, but its rows are not present in this ZIP.

## 7. What is proven and what remains

**Proven from bytecode and table data:**

1. The map UI asks WorldRegion for the current WorldID.
2. WorldRegion reads the current MapID from EnterMapCore.
3. EnterMapCore chooses `SewerMapID` or `LogicMapID` depending on `InSewer`.
4. WorldID is the floored MapID divided by 1,000,000,000.
5. The resulting WorldID indexes `C_WorldData`, whose `MapCfgID` selects `C_MapTable` config 1 or 2.
6. Sewer WorldIDs can be normalized to a host WorldID through `C_WPSewerNetwork` and `WorldIDMapping`.

**Not yet proven:** the numeric `LogicMapID` (or `SewerMapID`) in the active game session. The ZIP does not contain `P_MapDataTable` rows, and static bytecode cannot identify the live map ID without runtime state or that table export.

**Next required evidence:** either capture the active `EnterMapCore.LogicMapID` / `SewerMapID` and `InSewer` values from the running game, or export the `P_MapDataTable` rows. With either source, the WorldID and MapCfgID join can be completed without guessing.
