# Silver Palace C_WorldData Decode

Generated: 2026-12-19
Scope: decode the exported 669-byte `C_WorldData` TableData binary and connect world IDs to map configuration IDs.
Method: inspect the embedded proto2 schema and decode the protobuf array payload. Read-only; no process attachment, live-memory read, injection, patch, or game-file write.

## Source

- Repository file: `archive/data/c_worlddata.data`
- File size: 669 bytes
- Git blob SHA-1: `c9ee629458b4535f98e8f8f82e2bfc1e7960f536`
- Schema block: 468 bytes
- Protobuf array payload: 198 bytes, containing 12 records

## Schema

```proto
message C_WorldData {
  optional uint64 ID = 1;
  optional uint64 NameID = 2;
  optional int32 MapCfgID = 3;
  optional int32 BelongWorldID = 4;
  optional bool bDisableQuit = 5;
  optional bool bDisableQuitBattle = 6;
}
message C_WorldData_ARRAY {
  repeated C_WorldData items = 1;
}
```

## Decoded records

| WorldID | NameID | MapCfgID | BelongWorldID | bDisableQuit | bDisableQuitBattle |
|---:|---:|---:|---:|---:|---:|
| 100 | 1010500101 | 1 | — | 0 | 0 |
| 101 | 1010500101 | 1 | — | 0 | 0 |
| 103 | 1010500101 | 1 | 100 | 0 | 0 |
| 104 | 1010500101 | 1 | 100 | 0 | 0 |
| 105 | 1010500101 | 1 | 100 | 0 | 0 |
| 106 | 1010500101 | 1 | 100 | 0 | 0 |
| 205 | — | — | — | 1 | 1 |
| 206 | 1010500101 | 2 | — | 0 | 0 |
| 211 | 1010500101 | 1 | — | 0 | 0 |
| 213 | 1010500101 | 1 | — | 0 | 0 |
| 230 | 1010500101 | 2 | — | 0 | 0 |
| 232 | 1010500101 | 2 | — | 0 | 0 |

## Findings

1. Twelve records were decoded successfully.
2. Eleven records have a `MapCfgID`: eight world IDs select configuration 1 (100, 101, 103, 104, 105, 106, 211, 213), while three select configuration 2 (206, 230, 232).
3. World IDs 103, 104, 105, and 106 declare `BelongWorldID = 100`.
4. World ID 205 has no `NameID` or `MapCfgID`; both disable flags are true.
5. The data confirms that a world ID must be resolved through `C_WorldData` before selecting the map configuration. It does not identify which world ID is active in the current game session.

## Relation to the Lua trace

The existing Lua trace confirms:
- `GetMapCfgIDByMapID(MapID)` reads `C_WorldData` and returns `MapCfgID`.
- `GetMapConfigByMapID(MapID)` obtains that ID and passes it to `GetMapConfig(MapCfgID)`.
- `CreateMapStatus(MapID, MapType, MapConfig)` creates a status object, while the Lua status cache is keyed by `MapType`.

The earlier C_MapTable decoding recorded rows with IDs 1 and 2. This decode supplies those IDs as values coming from C_WorldData; the active caller's world ID is still required to choose between them.

## Still unverified

1. The actual `WorldID` passed by the current BigMap and MiniMap callers to `UMG_MapView_Bind.InitMap`.
2. Whether the current game session selects `MapCfgID = 1` or `MapCfgID = 2`.
3. Whether the already assembled map image corresponds to the active configuration. Earlier C_MapTable notes indicate configs 1 and 2 share their central map geometry and tile size but have different offset bounds; verify before hard-coding the transform.
4. The complete numerical path from `PixelSizeRate`, `TileSize`, and world bounds to `MapSizeInWorld` and `MapImageOriginSize`.

## Next step

Finish the BigMap/MiniMap caller trace to identify the `MapID` passed at runtime. Then choose the corresponding C_MapTable row and validate the existing assembled map image against that configuration before integrating the marker into the Swift HUD.
