# Silver Palace — WorldCollectionSystem: static data and status flow

Date: 2026-12-26

Source: full decompilation of `s_BW_CO_WorldCollectionSystem` (962 lines, 65 methods), saved as:
`archive/reports/SilverPalace_sBW_CO_WorldCollectionSystem_FullDecomp_20261226.lua`.

This is a static source analysis. The runtime contents of the two target rows and the exact missing-row IDs still require the new diagnostic build.

## 1. Where WorldCollectObjTable stores position

The decompiled module reads position directly from `WorldCollectObjTable`:

- `BuildStaticItemInfo(StaticID)` copies `WorldData.PosX`, `PosY`, `PosZ` into `StaticItemInfo.location.x/y/z`.
- It also copies `Pitch`, `Direction`, and `Roll` into the rotation.
- `GetCollectionLocationFromInstanceID(InCollectionInstanceID)` independently returns `x = WorldCollectData.PosX`, `y = PosY`, and `z = PosZ`.

Therefore the coordinates are present in the static world table itself. `StaticServerItemMap` is a derived runtime record/cache, not the only coordinate source.

## 2. How StaticServerItemMap is created

- `OnConstruct` initializes `StaticServerItemMap = {}`.
- `OnInitialize` obtains `CollectionSystem.CollectionObjectTable`, `WorldClientDataTable`, and `WorldCollectObjTable`, then calls `InitStaticServerItemMap()`.
- `InitStaticServerItemMap()` iterates the entire `WorldCollectObjTable`; it is not restricted to currently streamed/nearby instances.
- For each ID it calls `BuildStaticItemInfo(ID)`. The builder requires both `WorldCollectObjTable[ID]` and `WorldClientDataTable[ID]`. If the client-data row is absent, it logs `BuildStaticItemInfo client config not found` and returns nil, so that ID is not inserted into `StaticServerItemMap`.
- `GetOrCreateServerItem(ID)` retries the same builder when the cache row is absent. It does not use a different data source.
- `GetStaticItemInfo(ID)` is simply `return self.StaticServerItemMap[ID]`.

The initial status is not the server's collected result: `BuildStaticItemInfo` starts with `ECS_CAN_COLLECT`, switches to `ECS_LOCK` if `WorldClientDataTable[ID].InitialState == ServerLockState`, and logs an unknown-state warning for any other non-unlock initial state.

Streaming is a separate concern. `OnInstanceStateChanged` updates `ActiveCollectionInstanceIDs` for load/unload states. `OnStaticItemUpdate` iterates those active IDs and schedules proximity/visibility work only for IDs that already have a `StaticServerItemMap` row. This controls spawned world instances, not the initial population of the static map.

## 3. Where the collected status comes from

The server status arrives separately from the static configuration:

- `OnCollectionNtfItem(itemInfo)` accepts a world-item notification with a status, gets/creates the static item, then calls `OnStaticStatusChanged(ID, itemInfo.status)`.
- `OnStaticStatusChanged(ID, Status)` first writes `CollectionStatisticsStatus[ID] = Status`. If `Util.IsCompletedStatus(Status)` it requests removal of the map tag. It only afterwards looks up `StaticServerItemMap[ID]`; if the static row is missing, it logs `Static collection config not found` and returns. Thus the statistics-status table can still retain a status even when the static item row is absent.
- For an existing static row, `OnStaticStatusChanged` writes `StaticItemInfo.status = Status`.
- `UpdateServerItemData` also writes `CollectionStatisticsStatus[ID]`, and mirrors the status into `StaticServerItemMap[ID].status` only when that static row exists.
- `OperateCollectionObjectInfo` writes `CollectionStatisticsStatus`, then updates the static record and removes the map tag for completed status.
- `UpdateCollectionObjectInfo` routes world-item data through `UpdateServerItemData` and removes the map tag for completed status.

Consequently, when diagnosing a missing static row, the status to compare is `CollectionStatisticsStatus[ID]` first, with `StaticServerItemMap[ID].status` as the fallback. A nil static row does not by itself prove that the item is uncollected or that its server status is unavailable.

## 4. Relationship to the map-tag getter

The decompiled `s_BW_CO_CollectionUISystem:GetMiniMapTagData` calls `WorldCollectionSystem:GetStaticItemInfo(ID)` and immediately returns nil if the result is nil. Only after that does it read `WorldCollectObjTable[ID]` and use `StaticItemInfo.location`.

This explains why the current getter path cannot produce a marker for IDs missing from `StaticServerItemMap`, even though `WorldCollectObjTable` contains position fields. It does not mean the coordinates themselves are missing.

## 5. Runtime confirmation still pending

The V4.3 diagnostic wrapper now logs the complete shallow field contents of:

- `WorldCollectObjTable[110110]`
- `WorldClientDataTable[110110]`
- `StaticServerItemMap[110110])
- the corresponding three rows for `110115`

It also reports the missing `WorldClientDataTable` IDs, missing `StaticServerItemMap` IDs, and status classifications using `CollectionStatisticsStatus` with `StaticServerItemMap.status` fallback. The `RemoveCollectionObjectMapTag` wrapper only emits `REMOVED id=...` when the cached `MiniMapTagData[id]` row has `TagType == 41`, then calls the original method with the same arguments and returns its result.

No persistent snapshot/store was added, and no marker-generation behavior was intentionally changed by these diagnostics.
