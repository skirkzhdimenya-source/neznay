# Silver Palace map tile configuration decode — 2026-12-20

## User-supplied source file identities

The user supplied the terminal output for these local TableData exports. Each file appeared at three local paths; within each set the size and SHA-256 were identical.

### c_maptable.data
- Size: 2419 bytes
- SHA-256: `ca57e6b02670ccdae292adbad5e9a812db406d9949b12634640e9b06ea329937`
- Paths:
  - `/Users/denisrazuvaev/SilverPalaceMapInventory/map_image_probe/map_ui_parameter_trace_20261219_122407/TableData/SilverPalace_Content_TableData_Binary_Client_c_maptable.data`
  - `/Users/denisrazuvaev/SilverPalaceMapInventory/map_image_probe/map_ui_parameter_trace_20261219_122601/TableData/SilverPalace_Content_TableData_Binary_Client_c_maptable.data`
  - `/Users/denisrazuvaev/SilverPalaceMapInventory/map_image_probe/ui_map_script_container_probe_upstream_7d38ec3/TableData_PAK_SilverPalace_Content_TableData_Binary_Client_c_maptable.data`

### c_maptile_sp.data
- Size: 1736 bytes
- SHA-256: `afaff336164659e790bd0642c972caff71203dde8719328ab784e1896906b418`
- Paths:
  - `/Users/denisrazuvaev/SilverPalaceMapInventory/map_image_probe/map_ui_parameter_trace_20261219_122407/TableData/SilverPalace_Content_TableData_Binary_Client_c_maptile_sp.data`
  - `/Users/denisrazuvaev/SilverPalaceMapInventory/map_image_probe/map_ui_parameter_trace_20261219_122601/TableData/SilverPalace_Content_TableData_Binary_Client_c_maptile_sp.data`
  - `/Users/denisrazuvaev/SilverPalaceMapInventory/map_image_probe/ui_map_script_container_probe_upstream_7d38ec3/TableData_PAK_SilverPalace_Content_TableData_Binary_Client_c_maptile_sp.data`

The user pasted the same BASE64 payload for all three paths in each set. The hashes above identify the distinct payloads; the decoded evidence below is the assistant's interpretation, not a byte-for-byte replacement for the user's original terminal transcript.

## Decoded C_MapTable schema and first record

The embedded protobuf schema confirms these fields:
- `PixelSizeRate` = field 11
- `TileSize` = field 12
- `MapCenterPosInWorld` = field 13
- `RegionSheetName` = field 14
- `TileSheetName` = field 15
- `TileRowNum` = field 16
- `TileColNum` = field 17
- `MapImagePath` = field 18
- `MapMaskPath` = field 19

The first complete `C_MapTable` record (ID 1) decodes to:
- Name = 1010500101
- ScaleMin = 0.625
- ScaleMax = 2.6
- IndoorScaleMax = 4.0
- MinOffset = (0.01, 0.01)
- MaxOffset = (0.99, 0.99)
- MiniMapAlpha = 0.3
- IndoorMiniMapAlpha = 2.0
- BeginAlpha = 0.6
- PixelSizeRate = 39.0625
- TileSize = (1024, 1024)
- MapCenterPosInWorld = (95852.190247, 75424.949745, 0)
- RegionSheetName = `C_MapRegionInfo_SP`
- TileSheetName = `C_MapTile_SP`
- TileRowNum = 8
- TileColNum = 10
- MapImagePath = `/Game/UI/Common/Atlas/Sprites/CommonSubModule/MapUI/CBT2_Map/SP_WP_%d.SP_WP_%d`
- MapMaskPath = `/Game/UI/Common/Atlas/Sprites/CommonSubModule/MapUI/CBT2_Map/Mask/SP_WP_Mask_%d.SP_WP_Mask_%d`

Consequently the configured MapImageOriginSize implied by this record is 10240×8192 (10 columns × 8 rows × 1024 pixels per configured tile), consistent with the previously captured runtime MapType 1/2 geometry.

## Decoded C_MapTile_SP table

The protobuf schema defines `ID` plus 29 repeated integer columns `ID_0` through `ID_28`. The table array has records keyed 0 through 22. Records 0, 1, and 6 through 22 contain no tile IDs. The non-empty records decode as follows (field numbers shown as schema column names):

| Record ID | ID_2 (field 4) | ID_3 (field 5) | ID_4 (field 6) | ID_5 (field 7) | ID_6 (field 8) | ID_7 (field 9) |
|---:|---:|---:|---:|---:|---:|---:|
| 2 | 1000 | 1001 | 1002 | 1003 | 1004 | 1005 |
| 3 | 1020 | 1021 | — | 1022, 1023, 10230 | 1024, 10240 | 1025 |
| 4 | 1040 | 1041 | 1042 | 1043, 10430 | 1044, 10440 | 1045 |
| 5 | 1060 | 1061 | 1062 | 1063, 10630 | 1064 | 1065 |

The 24 primary IDs (1000–1005, 1020–1025, 1040–1045, 1060–1065) match the four six-item groups of 768×768 non-mask `SP_WP_*` textures already recorded in the resource inventory. Additional IDs 10230, 10240, 10430, 10440, and 10630 are also present in repeated columns; their meaning and asset availability are not yet established. Do not silently discard them or treat them as proven LOD variants.

## Interpretation and current calibration boundary

Confirmed:
1. MapTable record ID 1 references `C_MapRegionInfo_SP` and `C_MapTile_SP`.
2. Its configured grid is 8 rows × 10 columns, each tile 1024×1024, yielding a 10240×8192 map origin.
3. Its world center and pixel size rate match the earlier core snapshot values.
4. The tile table contains four non-empty row-key records with six primary tile IDs apiece, matching the 24 source textures and the selected 6×4 candidate's 4608×3072 dimensions (four rows × six columns of 768px images).

Not yet proven:
- Whether C_MapTile_SP record IDs 2–5 are world-grid row coordinates, region identifiers, or another lookup key.
- Whether columns ID_2–ID_7 encode grid columns or are lists of assets associated with regions.
- Which orientation/ordering the image collage uses.
- The relationship and offsets of the 6×4 image subset within the full 8×10 map.
- Whether the additional integer IDs represent alternate assets, secondary layers, or another grouping.
- Which MapCfgID is active for the user's current WorldID.

Therefore do not yet change the Swift projection or apply a crop offset. The next required evidence is the already-exported `C_MapRegionInfo_SP` TableData file; it is the explicit bridge named by MapTable record 1 and should resolve region-to-tile placement. No screenshot or image re-extraction is required.

## Provisional coordinate only — do not ship

For reference, the 05:50:28 reader sample recorded in worklog §94 maps to the full 10240×8192 atlas at approximately (6049.193223, 2966.577549). A speculative crop using row/column origin (2,2) and 768/1024 scaling would produce approximately (3000.894917, 688.933162) in the 4608×3072 candidate. This is explicitly conditional on the unproven interpretation that the four records represent map rows 2–5 and fields ID_2–ID_7 represent columns 2–7. It is not a validated HUD fix.
