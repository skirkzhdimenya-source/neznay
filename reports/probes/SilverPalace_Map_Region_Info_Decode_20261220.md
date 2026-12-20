# Silver Palace C_MapRegionInfo_SP decode and tile-grid join — 2026-12-20

## Raw input preserved

The user's terminal output is archived verbatim at:
- `archive/reports/probes/SilverPalace_Map_Region_Info_Data_20261220.txt`
- Git blob: `2a5723e0bb7cd5b8fb7138d60021b021d09c4230`

The user reported the same binary export at three paths. All three are 730 bytes with SHA-256:
`95ddd947e270e6d860e1cec09b4b2ca3d44924f515b9e43708abac5bbbe55cfc`.

## Decoded schema

The protobuf schema embedded at the beginning of the file is:

```proto
message C_MapRegionInfo_SP {
  optional uint64 ID = 1;
  optional int32 UnlockChannel = 2;
  repeated uint32 TileIDList = 3;
  repeated uint32 ExtraTileIDList = 4;
}
message C_MapRegionInfo_SP_ARRAY {
  repeated C_MapRegionInfo_SP items = 1;
}
```

The embedded Chinese comments identify:
- `ID`: subregion ID.
- `UnlockChannel`: color channel.
- `TileIDList`: grid-ID list.
- `ExtraTileIDList`: additional grid IDs annotated with mask 2.

## All 12 decoded records

| Subregion ID | UnlockChannel | TileIDList | ExtraTileIDList |
|---:|---:|---|---|
| 100001001001 | 3 | 1003, 1004, 1023, 1024 | — |
| 100001001002 | 2 | 1003, 1004, 1023, 1024, 1043, 1044 | — |
| 100001001003 | 1 | 1002, 1003, 1022, 1023 | — |
| 100001001004 | 3 | 1001, 1002, 1021, 1022 | — |
| 100001002001 | 3 | 1023, 1024, 1043, 1044 | 1023, 1024, 1043, 1044 |
| 100001002002 | 4 | 1043, 1044, 1062, 1063, 1064 | 1044 |
| 100001002003 | 3 | 1041, 1042, 1043, 1061, 1062, 1063 | — |
| 100001002004 | 2 | 1021, 1022, 1041, 1042, 1061 | — |
| 100001002005 | 4 | 1021, 1022, 1023, 1042, 1043 | 1043 |
| 100001002006 | 1 | 1042, 1043, 1062, 1063 | — |
| 100001004001 | 4 | 1004, 1005, 1024, 1025, 1044, 1045 | — |
| 100001004002 | 1 | 1024, 1025, 1043, 1044, 1045, 1063, 1064 | 1043, 1063 |

There are 19 distinct TileIDList/ExtraTileIDList IDs:
`1001–1005`, `1021–1025`, `1041–1045`, and `1061–1064`.
They are all within the four primary tile-ID bands recorded from `C_MapTile_SP`. Five of the 24 primary texture IDs are not referenced by any region list: 1000, 1020, 1040, 1060, and 1065. Region membership therefore is not the same as the full background tile inventory.

## Join to C_MapTile_SP and the 6×4 selected image

The earlier binary decode of `c_maptile_sp.data` is recorded in:
`archive/reports/probes/SilverPalace_Map_Tile_Config_Decode_20261220.md`.

That table has records keyed by IDs 2–5 and populated repeated columns `ID_2` through `ID_7`; its primary tile IDs form the four groups:
- row record 2: 1000, 1001, 1002, 1003, 1004, 1005
- row record 3: 1020, 1021, 1022, 1023, 1024, 1025
- row record 4: 1040, 1041, 1042, 1043, 1044, 1045
- row record 5: 1060, 1061, 1062, 1063, 1064, 1065

The field names `ID_2`–`ID_7` and row keys 2–5 align with a six-column by four-row block at configured grid indices 2–7 and 2–5. This exactly matches the selected image dimensions: 4608×3072 = 6×4 × 768×768. The region table independently confirms that the values used by subregion definitions are the same grid/tile IDs.

Important qualification: `C_MapRegionInfo_SP` has no explicit X/Y coordinates. It provides subregion-to-grid membership, not direct screen positions. The row/column interpretation comes from joining it with the `C_MapTile_SP` field layout; the final argument order into native AddTile still needs one last check before changing the production HUD.

Additional `C_MapTile_SP` values such as 10230, 10240, 10430, 10440, and 10630 were also present in repeated fields in the earlier decode. Their semantics remain unknown; do not silently discard them or label them as LOD/overlay IDs without proof.

## Native AddTile axis evidence

The already-preserved IDA layout trace:
`archive/reports/ida/SilverPalace_SPMapView_Layout_Operation_Trace.txt`
(blob `a2618a8d206b8cebc7dfaa7ba90f49af71ed5906`) shows:

- `USPImageTileView_AddTile(a1, a2, a3)` at `0x106B8373C`.
- Its body computes horizontal placement as `TileSizeX * a2` and vertical placement as `TileSizeY * a3`.
- Thus first AddTile integer is X/column; second is Y/row.
- The saved iterator caller `HYP_SPMapView_AddTileFromGridIterator` at `0x10615BE24` obtains two integers and passes them in order as `AddTile(a1, v11, v10)`. The report does not name which iterator value originates from the table's row key versus field suffix.
- The configured-tile caller at `0x106B82CB4` also passes a stored integer pair to AddTile, but the currently saved disassembly excerpt does not label the pair's provenance as row or column.

The natural interpretation for a 6-wide × 4-high image is column suffix (2–7) → AddTile X and row key (2–5) → AddTile Y. This is strongly consistent with the data shape and candidate bitmap, but the saved caller trace does not yet directly prove that value ordering. Do not silently treat an inference as a verified call argument mapping.

## Conditional coordinate calculation

The live reader sample from worklog §94 is:
- World X = 132148.800478393
- World Y = 31306.885207434

The confirmed full-origin transform gives:
- Atlas X = 6049.193223
- Atlas Y = 2966.577549

If the selected PNG is the row-2..5 / column-2..7 subset, with each source texture 768px replacing a 1024-unit configured cell, then:
```text
imageX = (6049.193223 - 2*1024) * (768/1024)
       = 3000.894917
imageY = (2966.577549 - 2*1024) * (768/1024)
       = 688.933162
```

This conditional result is much better grounded than the previous naive whole-image mapping (2722.136950, 1112.466581), but it is not yet a production fix. Confirm the exact (column,row) argument order and that the selected PNG uses the same top-left grid origin/orientation before applying it.

## Active MapID / MapCfgID boundary

The Lua trace confirms `InitMapImageTile(WorldID)` resolves the map config from the active world ID, while `C_WorldData` maps WorldID to MapCfgID. The current session's active WorldID remains unknown. MapCfgIDs 1 and 2 share the core map-origin/world-size/pixel-rate geometry in the captured core but have other config differences. Do not claim the active MapCfgID without evidence.

## Implementation decision

No Swift, C reader, launcher, or map image was changed in this step. Do not modify the live reader offsets, center, pixel-size rate, marker art, or image file. Next code-level check: resolve how the saved `C_MapTile_SP` row/column pair becomes the two `USPImageTileView_AddTile` integers, then apply the crop projection (and suppress the marker when outside the selected subset) only after that mapping is confirmed. No screenshot or image re-extraction is required.
