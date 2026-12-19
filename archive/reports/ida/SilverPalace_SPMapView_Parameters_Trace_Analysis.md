# Silver Palace SPMapView parameters and call-path trace — analysis

**Input:** user-pasted IDA report `SILVER PALACE SPMapView PARAMETER AND CALLER TRACE`  
**Database:** `SilverPalaceClient`  
**Image base:** `0x100000000`  
**Analysis type:** read-only IDA database/disassembly analysis. No code patching, process attachment, live-memory reads, or game writes.

This file preserves the analyzed findings. It is not a verbatim copy of the full IDA console output.

## 1. Confirmed map-bias initialization

IDA initially displays `xmmword_10D45AEF0` as sixteen `FF` bytes because the address is in `__bss`. Interpreting that pre-initialization storage as two doubles produces NaNs; that is not the initialized runtime value.

The initializer `InitFunc_73225` proves the actual value:

- `0x10742D7A0`: `FMOV V0.2D, #0.5`
- `0x10742D7A4`: `STR Q0, [X19,#(xmmword_10D45AEF0 - 0x10D45ACA0)]`

Therefore the global is initialized to two doubles:

```text
biasX = 0.5
biasY = 0.5
```

This resolves the unknown constant in the coordinate transforms. Do not treat the raw all-`FF` __bss bytes as the runtime bias.

## 2. Confirmed USPMapStatus field offsets

The Lua-registered native setters write these fields:

| Field | Offset | Stored values |
|---|---:|---|
| MapType | `+0x28` | integer |
| ScaleMin | `+0x30` | double |
| ScaleMax | `+0x38` | double |
| Alpha | `+0x40` | double |
| Offset | `+0x48` | two doubles |
| MapImageOriginSize | `+0x58` | width, height |
| MapCenterPosInWorld | `+0x68` | world X, world Y |
| PixelSizeRate | `+0x78` | double |
| ScaleValue | `+0x80` | double |
| MaxOffset | `+0x88` | two doubles |
| MinOffset | `+0x98` | two doubles |
| MapWidgetSize | `+0xA8` | width, height |
| MapSizeInWorld | `+0xB8` | world width, world height |

These offsets are supported by the setter bodies in the report, not inferred from naming alone.

## 3. Confirmed coordinate transforms

Let:

- `(worldX, worldY)` be the supplied world position;
- `(centerX, centerY)` be `MapCenterPosInWorld`;
- `(worldWidth, worldHeight)` be `MapSizeInWorld`;
- `(offsetX, offsetY)` be `Offset`;
- `scale` be `ScaleValue`;
- `(imageWidth, imageHeight)` be `MapImageOriginSize`.

### 3.1 PosWorldToMap — pixel coordinates

Native function: `USPMapStatus_PosWorldToMap` at `0x1073FA770`.

```text
mapPixelX = ((worldX - centerX) / worldWidth  + 0.5 - offsetX) * scale * imageWidth
mapPixelY = ((worldY - centerY) / worldHeight + 0.5 - offsetY) * scale * imageHeight
```

This is the transform that directly produces image-space pixel values, subject to the live values of the USPMapStatus fields and the coordinate/origin conventions of the actual widget.

### 3.2 WorldPosToMapLocation — normalized, scale-adjusted location

Native function: `USPMapStatus_WorldPosToMapLocation` at `0x1073FA9E0`.

The function first computes the same scaled image-space values as `PosWorldToMap`, then divides each axis by the corresponding `MapImageOriginSize` dimension. The resulting pair is:

```text
mapLocationX = ((worldX - centerX) / worldWidth  + 0.5 - offsetX) * scale
mapLocationY = ((worldY - centerY) / worldHeight + 0.5 - offsetY) * scale
```

### 3.3 WorldPosToMapOffset — normalized world position before UI offset/zoom

Native function: `USPMapStatus_WorldPosToMapOffset` at `0x1073FA8F8`.

```text
offsetX = (worldX - centerX) / worldWidth  + 0.5
offsetY = (worldY - centerY) / worldHeight + 0.5
```

This method does not subtract the current UI `Offset` and does not apply `ScaleValue`.

### 3.4 WorldPosToMapOriginPos — image-origin coordinates

Native function: `USPMapStatus_WorldPosToMapOriginPos` at `0x1073FAB20`.

It computes the same normalized position as `WorldPosToMapOffset`, then multiplies by image width and height. It does not apply current UI `Offset` or `ScaleValue`.

### 3.5 Other supporting transforms

- `PosMapToWorld` at `0x1073FA7CC` is the inverse of `PosWorldToMap`.
- `SizeWorldToMap` at `0x1073FA868` converts world-size values into scaled image-space sizes.
- `SizeMapToWorld` at `0x1073FA830` performs the inverse size conversion.
- `WidgetPosToMapLocation` at `0x1073FAA5C` divides widget pixel coordinates by `MapImageOriginSize`.
- `GetCurMapFrameSize` at `0x1073FAA78` returns `ScaleValue * MapImageOriginSize`.

## 4. What the caller trace does and does not prove

The reported functions named:

- `USPMapStatus_Lua_PosWorldToMap` at `0x106158FE4`
- `USPMapStatus_Lua_WorldPosToMapLocation` at `0x106159940`
- `USPMapStatus_Lua_WorldPosToMapOffset` at `0x106159B10`
- `USPMapStatus_Lua_WidgetPosToMapLocation` at `0x106159770`

are Lua argument adapters. Their disassembly reads two numeric arguments from the Lua call frame and forwards them to the corresponding native transform. The report shows no native caller sites for these adapters.

This means the report confirms the native transform implementations and that they are exposed through the Lua binding layer. It does **not** identify which Lua widget/script invokes them, and it does **not** prove that any one of these methods updates the player icon.

The registration occurs in `InitFunc_73225`, which calls `USPMapStatus_RegisterLuaType` at `0x10742D7B4`. The actual Lua callsites must be found in the extracted script/UI resources or by tracing the binding registration and the active map widget.

## 5. Separate geometry path

`USPMapStatus_CalcDuctMapPoints` at `0x1073FAB78` also consumes the global bias and map parameters. Its body transforms arrays of geometric control-point data and writes generated point arrays. This is a separate duct-map geometry path; the current report does not associate it with the player marker.

## 6. Consequence for the immediate map/HUD goal

The mathematical world-to-map conversion is now substantially resolved:

1. The bias is exactly `(0.5, 0.5)`.
2. The native status-field layout and transform formulas are confirmed.
3. The live position reader already supplies player X/Y/Z independently.
4. The remaining missing link is the active map UI/Lua code that chooses map parameters and applies a transformed position to the player-marker widget.

Do not claim the player-icon path is solved yet. In particular, do not substitute the theoretical transform directly into the overlay until the active map's `MapCenterPosInWorld`, `MapSizeInWorld`, `Offset`, `ScaleValue`, `MapImageOriginSize`, image orientation, and widget anchoring have been verified.

## 7. Next investigation

Search the extracted UI/Lua resources for calls/references to:

- `PosWorldToMap`
- `WorldPosToMapLocation`
- `WorldPosToMapOffset`
- `WorldPosToMapOriginPos`
- `SetMapCenterPosInWorld`
- `SetMapSizeInWorld`
- `SetMapImageOriginSize`
- the active BigMap/MapUI player-marker widget and its position update function.

The immediate target remains the bottom-left map with live X/Y/Z text and a player icon that moves according to the proven world-to-map transform. Region lookup, POIs, and other adjacent systems are not the current acceptance target.
