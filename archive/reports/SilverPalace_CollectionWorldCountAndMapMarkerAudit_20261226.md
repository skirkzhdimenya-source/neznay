# Silver Palace — world collection count and map-tag eligibility audit

Date: 2026-12-26  
Scope: original game data and original game Lua/configuration only. No third-party map data used.

## Executive result

The audited `P_WorldCollectObjTable` contains **520 world placements with `CollectType=1`**. Those 520 rows are not all the same kind of chest, and they are not all eligible to become map tags through the stock collection-tag getter.

The 520 placements break down as follows:

| TemplateID | World placements | UUID | Icon config | Current classification |
|---:|---:|---:|---|---|
| 200 | 221 | 5001 | IconInfoID 3 | Small chest actor; `CollectionCategory=1` (LowBox) |
| 201 | 85 | 5002 | IconInfoID 3 | Medium chest actor; `CollectionCategory=2` (MidBox) |
| 202 | 36 | 5003 | IconInfoID 3 | Large chest actor; `CollectionCategory=3` (HighBox) |
| 203 | 49 | 5002 | **No IconID** | Same interaction UUID/actor family as TemplateID 201; category not proven |
| 301 | 64 | 6003 | **No IconID** | Exact actor class unresolved |
| 302 | 30 | 101104036 | **No IconID** | Exact actor class unresolved |
| 304 | 22 | 5006 | IconInfoID 3 | MailBox actor path; state-loader path is ChestSmall |
| 6204 | 13 | 6204 | IconInfoID 3 | Conflicting paths: state-loader is ChestOpenLock, actor path is MailBox |
| **Total** | **520** | | | |

Arithmetic:
- Clearly categorized Low/Mid/High boxes: 221 + 85 + 36 = **342**.
- UUID 5002 family, including TemplateID 203: 85 + 49 = **134** medium-chest actor-family placements. TemplateID 203 does not have a proven category field value, so do not silently relabel all 49 as MidBox.
- TemplateID 304 contributes **22** placements whose resolved InteractingActorType path explicitly names `BP_InteractableObjectCollectable_MailBox`.
- TemplateID 6204 contributes **13** placements with conflicting actor/state-loader class paths; keep these separate until the raw table rows are rechecked.
- TemplateIDs 301 and 302 contribute **94** placements. Their UUIDs were not included in the old five-UUID resolution query, so their actor class is not yet proven.

## Map-marker eligibility: 143 rows are rejected by the stock getter

The old regional-box audit found **377 placements** using `IconInfoID=3` / `T_Navigation_Regional_Box`:
- TemplateID 200: 221
- TemplateID 201: 85
- TemplateID 202: 36
- TemplateID 304: 22
- TemplateID 6204: 13

That leaves **143 placements without IconID configuration**:
- TemplateID 203: 49
- TemplateID 301: 64
- TemplateID 302: 30

The decompiled game function `s_BW_CO_CollectionUISystem:GetMiniMapTagData` confirms the consequence. It:
1. obtains `WorldCollectObjTable[ID]`;
2. reads `TemplateID`;
3. obtains `CollectionObjectTable[TemplateID]`;
4. returns nil when the collection config is missing or when `CollectionConfig.IconID` is nil;
5. only after that resolves `C_CollectionObjectIconInfo` and creates the tag data.

Therefore, the 143 rows are present in world data, but the stock static-collection tag getter rejects them before a map icon/tag is produced. This is a concrete, game-code-supported cause of undercounting map markers. It does **not** prove that these 143 are all ordinary chests; their object classes still need resolution.

Separately, `C_MapTagTable` reports TagType 41 as `ShowInBigMap=False` and `ShowInMiniMap=True`. This is another UI eligibility gate and should be treated separately from missing `IconID`.

## MailBox and locked-chest ambiguity

The old resolution report selected only UUIDs `5001,5002,5003,5006,6204`. Its resolved entries were:
- UUID 5001: StateLoader and Actor both ChestSmall.
- UUID 5002: StateLoader and Actor both ChestMedium.
- UUID 5003: StateLoader and Actor both ChestLarge.
- UUID 5006: StateLoader ChestSmall, Actor MailBox.
- UUID 6204: StateLoader ChestOpenLock, Actor MailBox.

The `C_MailBoxTemplateTable` schema was found in the same game audit; it has one row in the audited TableData package. However, the old report recorded only its schema and row count, not the row's values. That one row must be inspected to settle the mailbox mapping.

Do not infer MailBox count by looking only at either the state-loader path or actor path. Template 304 is a MailBox actor-path match (22 placements); Template 6204 is ambiguous (13 placements). Current safe statement: **22 directly identified MailBox actor-path placements, plus 13 unresolved mixed-path placements**.

## TemplateID 3002 is separate from the 520

TemplateID 3002 has:
- 148 world placements;
- `CollectType=0`;
- `P_CollectionTable.UUID=101104037`;
- `IconID=2`, which resolves to `T_Navigation_Regional_LostackPage`.

This is a distinct LostackPage/Lost-package-style icon family and must not be added to the 520 `CollectType=1` count as if it were the same chest population.

## Other configured collection IDs

The old icon-link report also found P_CollectionTable IDs 204, 205, and 206 linked to IconInfoID 1. IDs 205 and 206 have `AutoCollectTime=120` and drop IDs 320031 and 320011. No static world placements for TemplateIDs 204/205/206 appear in the reported world-template frequency list. These look like separate/dynamic collection configurations; do not add them to static world-placement totals without finding actual placement records.

## Why the current local TableData folder did not contain the needed files

The archived source `MapUIParameterAssetTrace.cs` shows that its TableData exporter saves only files whose path contains one of these terms:
`Map, World, City, Duct, Position, Coordinate, BigMap, MiniMap, Minimap, SP_WP, Region, Place, Point, Floor`.

It does not include `Collection`, `InteractingObject`, or `MailBox`. Therefore the previous export did not save:
- `p_collectiontable.data`
- `c_interactingobjectentrytable.data`
- `c_interactingobjecttypetable.data`
- `c_mailboxtemplatetable.data`

The audit still discovered these files and their schemas/row counts inside the game TableData package. Their absence from the saved local folder is an exporter-filter limitation, not evidence that the game lacks those tables.

## Why 542+ is not yet reconciled

For the specific audited TableData snapshot:
- `P_WorldCollectObjTable`: 3,532 rows.
- `C_WorldCollectClientData`: 3,532 rows.
- The audit reports exact equality of world-ID and client-data-ID sets.
- `CollectType=1`: 520 rows.

So there is no evidence in this snapshot that another 22 rows were lost because the client-data table omitted matching IDs. The 542+ expectation is **not explained by the currently committed game-data audit**. It may represent a different package/version or a different definition of which collectible object families to count. The current report does not claim that 520 is the complete count of every chest-like Blueprint in every game package/version.

## Exact data still needed to finish classification

The next extraction should include the complete rows (not just schemas) from the installed game TableData package for:
- `P_CollectionTable` IDs 200, 201, 202, 203, 301, 302, 304, 3002, and 6204;
- `C_InteractingObjectEntryTable` UUIDs 5001, 5002, 5003, 5006, 6003, 6204, 101104036, and 101104037;
- corresponding rows in `C_InteractingObjectTypeTable` for all referenced StateLoaderTypeID and InteractingActorTypeID values;
- the sole `C_MailBoxTemplateTable` record;
- QD variants only if one of the target UUIDs is absent from the main tables.

The old RegionalBox details report resolved only the first five UUIDs and omitted 6003 and 101104036. This is why the exact class mapping for TemplateIDs 301 and 302 remains open.

## Source files

- [ChestWorldReferenceAudit_Fixed_20261225_092810.txt](../automap-transfer/ChestWorldReferenceAudit_Fixed_20261225_092810.txt)
- [RegionalBoxWorldDetails_20261225_093106.txt](../automap-transfer/RegionalBoxWorldDetails_20261225_093106.txt)
- [ChestLinkDecode_Fixed_20261225_092134.txt](../automap-transfer/ChestLinkDecode_Fixed_20261225_092134.txt)
- [ChestTableScan_20261225_090443.txt](../automap-transfer/ChestTableScan_20261225_090443.txt)
- [ChestTableBytes_20261225_091516.txt](../automap-transfer/ChestTableBytes_20261225_091516.txt)
- [LUA_CollectionUISystem_Disassembly_20261225_103214_upload.txt](../automap-transfer/LUA_CollectionUISystem_Disassembly_20261225_103214_upload.txt)
- [LUA_ChestBigMapFilter_20261225_105511_upload.txt](../automap-transfer/LUA_ChestBigMapFilter_20261225_105511_upload.txt)
- [SilverPalace_WorldCollectionSystem_StaticMap_And_Status_Flow_20261226.md](SilverPalace_WorldCollectionSystem_StaticMap_And_Status_Flow_20261226.md)
- [MapUIParameterAssetTrace.cs](../source/tools/map_asset_inventory/chest_probe/MapUIParameterAssetTrace.cs)
