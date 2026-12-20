# Silver Palace BigMap pointer — Slate desired-size and viewport layout derivation

Date: 2026-12-20

## Scope and method

This is a read-only derivation from already archived UI JSON exports, the preserved BigMap Lua decompilation, the strictly verified existing core snapshot, and Epic's published Slate/UMG layout contract. No live process was attached or read by this derivation. No Lua, Swift HUD, live reader, game file, or runtime widget was modified.

## 1. BigMap's map-coordinate viewport

The preserved `c_UMG_BigMap_Main` Lua decompilation shows:

```lua
function c_UMG_BigMap_Main:UpdateViewSize()
  local ViewportSize = UE.UWidgetLayoutLibrary.GetViewportSize(_SP.GetWorld())
  local ViewportScale = UE.UWidgetLayoutLibrary.GetViewportScale(_SP.GetWorld())
  self.ViewSize = ViewportSize / ViewportScale
  self.ViewPos = self.ViewSize / 2
  if self.MapViewMgr then
    self.MapViewMgr.ViewSize = self.ViewSize
    self.MapView:SetSpecifyMapWidgetSize(self.ViewSize)
  end
end
```

`BigMapUpdate` calls `UpdateViewSize` before refreshing the map and calling `UpdatePointer`. Therefore the size passed into the BigMap map-view path is the logical viewport size (`ViewportSize / ViewportScale`), not a size inferred from any arrow brush.

Evidence: `archive/reports/probes/SilverPalace_BigMap_UpdatePointer_Lua_Probe.txt`, blob `715005edb02aa9ec6077568d9be18b542a4020af`, decompiled-source lines 981–1035.

The existing strictly verified core snapshot (captured 2026-12-18; Silver Palace 1.0.0.31) contains a genuine configured `SPMapStatus` UObject with raw MapType=1 and `MapWidgetSize=(2560,1440)`. Another genuine configured object has raw MapType=2 and `MapWidgetSize=(275,275)`. Lua evidence shows BigMap references `DataEnumTypeConfig.MapType.BigMap`, while the MiniMap manager receives `DataEnumTypeConfig.MapType.MiniMap`. The 2560×1440 record is therefore a **high-confidence BigMap correlation**, while the numeric enum mapping remains unproven directly.

Evidence: `archive/reports/probes/SilverPalace_Core_MapStatus_Candidate_Verification_20261219.txt`, blob `50600f0c4be63baf03785b1aba7349e7dc7d2a3f`; matching detailed worklog section 22.

Do not hardcode 2560×1440 as a universal current viewport: `UpdateViewSize` recalculates it from the current logical viewport. It is the verified value in the saved 2026-12-18 snapshot.

## 2. BigMap root and pointer placement

- `UMG_BigMap_C.WidgetTree.RootWidget` is `CanvasPanel_Map`.
- `CanvasPanel_Map` uses `ClipToBounds`.
- `CanvasPanel_Map.CanvasPanelSlot_3` holds `FramePointer` and stretches it across its complete parent area (maximum anchors=(1,1), zero Right/Bottom offsets).
- The BigMap's `Pointer` instance is a child of `FramePointer` through `FramePointer.CanvasPanelSlot_0`.
- That slot is `AutoSize=true`, Alignment=(0.5,0.5), Left=1280, Top=720, Right=0, Bottom=0, ZOrder=-1. No anchors were serialized; no anchor values are inferred.

Thus the pointer's layout position is the center point (1280,720) in the 2560×1440 core-snapshot map-coordinate viewport. AutoSize means the widget occupies its computed Desired Size; it is not assigned a fixed slot width/height.

Evidence:
- `archive/reports/probes/SilverPalace_BigMap_CanvasPanel_Map_Layout_Trace_20261220.txt`, blob `0eb94d371cfaf812e8a96e6b4cc385f2e95bde3e`.
- `archive/reports/probes/SilverPalace_BigMap_Parent_Instance_Geometry_Trace_20261220.txt`, previously verified in the worklog.
- Epic `UCanvasPanelSlot` docs: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/UMG/Components/UCanvasPanelSlot?application_version=5.5 (AutoSize uses the widget's Desired Size).

## 3. Pointer root Desired Size derivation

The exact non-`_2K` class used by the BigMap instance is:

`/Game/UI/Common/UIBP_P/MainModule_BigWorld/SM_BW_SmallMap/UMG_MiniMap_Pointer`

Its WidgetTree root is `CanvasPanel_34`. The root has exactly four direct children in the exported slots:

| Child | Slot | Layout |
|---|---|---|
| `Panel_Track` | `CanvasPanel_34.CanvasPanelSlot_2` | Full-parent stretch |
| `Panel_Select` | `CanvasPanel_34.CanvasPanelSlot_3` | Full-parent stretch |
| `Button_Track` | `CanvasPanel_34.CanvasPanelSlot_0` | Full-parent stretch |
| `Pointer` (central marker canvas) | `CanvasPanel_34.CanvasPanelSlot_4` | Center anchors/alignment, fixed 135×135, ZOrder=1 |

The central `Pointer` panel's fixed dimensions come from `Right=135`, `Bottom=135`, no AutoSize flag, and centered anchors/alignment. Its child `point` brush is also 135×135. The other three direct children stretch to the parent rather than contributing a fixed desired size.

Epic documents that `SCanvas::ComputeDesiredSize` estimates the panel's required size from child desired sizes and layout options:
https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Slate/Widgets/SCanvas/ComputeDesiredSize?application_version=5.3

Epic's Slate engineer explains that full-stretch children have no meaningful desired size during prepass and are ignored by this desired-size estimate; a Canvas can use the largest child that has a desired size because children may overlap:
https://forums.unrealengine.com/t/potential-bug-in-sconstraintcanvas-computedesiredsize/2743127 (Cody Albert, July 13, 2026).

Applying that published Canvas desired-size behavior to this exact slot tree gives a **static expected Desired Size of 135×135** for `CanvasPanel_34`: the three full-stretch direct children do not supply a meaningful desired size, while the sole fixed-size direct child is 135×135. Consequently, the BigMap instance's `FramePointer.CanvasPanelSlot_0` AutoSize slot is expected to allocate a 135×135 pointer widget.

This is a source-backed Slate desired-size derivation, **not an observed live `GetDesiredSize()` or `GetCachedGeometry()` read**. Exact runtime allotted geometry has not been measured. The derived 135×135 is nevertheless the concrete value to use as the working layout model unless a future live Slate measurement contradicts it.

Evidence: `archive/reports/probes/SilverPalace_BigMap_Pointer_Internal_Layout_Trace_20261220.txt`, blob `5260d0d9141dca22cbced7002bf876d942dca627`; `archive/reports/probes/SilverPalace_BigMap_Pointer_Images_And_Center_Layout_Trace_20261220.txt`, blob `44fd71e2831c20ed155fe592e921ff0898680c0f`.

## 4. Derived local coordinates

With a 135×135 pointer widget centered at the BigMap local point (1280,720):

- Pointer widget local top-left: (1212.5, 652.5).
- Pointer widget center: (1280,720).
- `Panel_Track` fills the 135×135 local pointer space.
- `Panel_Arrow` fills `Panel_Track`.

The central `Pointer` panel is a separate 135×135 marker panel. Its `point` image uses the unrelated `img_map_arrow` texture; it is not the off-screen arrow.

## 5. Authentic off-screen arrow placement and transform

The real off-screen direction image is `Img_Track_Arrow`, whose Brush.ImageSize is 60×48 and resource is material `M_UIFX_BigMap_6`. The previous material trace proves that material's BaseColor texture is the exact `Img_BigMap_Arrow_1`.

Its slot in `Panel_Arrow` is:
- centered minimum/maximum anchors=(0.5,0.5);
- Alignment=(0.5,0.5);
- AutoSize=true;
- Left omitted/default 0, Top=70, Right=125, Bottom=37.5.

Since AutoSize uses the brush-derived desired size, Right=125 and Bottom=37.5 are not the image dimensions. The slot positions the image center 70 local units below the parent center before the parent rotation. The image's RenderTransform is Scale=(1,5), Angle=180°, so the brush's nominal transformed extent is 60×240 around its render-transform pivot.

Lua applies `Panel_Track.Angle = TargetAngle - 90°`. The rotated local center offset (0,70) becomes:

`(70 × cos(TargetAngle), 70 × sin(TargetAngle))`

in the map's y-down coordinate space. Combining the user's confirmation that the source artwork points upward, the image's own 180° angle, and the parent `TargetAngle - 90°` rotation gives the arrow's final direction vector:

`(cos(TargetAngle), sin(TargetAngle))`

This preserves both the 70-unit radial placement and the original elongated image. Do not add a further 90° correction or remove the image's 180° transform.

## 6. What remains unmeasured

- No live process attachment or live memory read was performed.
- `CanvasPanel_Map`, `FramePointer`, `UMG_BigMap.Pointer`, and `CanvasPanel_34` actual cached Slate geometries were not sampled.
- The `2560×1440` viewport dimension is from the existing 2026-12-18 core snapshot and is a high-confidence BigMap correlation; BigMap Lua recomputes the logical viewport size dynamically.
- The underlying numeric MapType enum values have not been independently decoded.
- The exact implementation behind `MapView:SetSpecifyMapWidgetSize` was not traced all the way to `USPMapStatus::SetMapWidgetSize`. The Lua viewport formula and core MapWidgetSize values agree, but this binding chain should not be stated as independently proven.

## Conclusion

The static widget/layout evidence now supports a complete working geometry model: a logical BigMap viewport, historically 2560×1440 in the verified core snapshot; a 135×135 auto-sized pointer widget centered at (1280,720); a full-size local Track/Arrow layer; and the authentic 60×48 arrow material/image with a 5× vertical render scale, a 70-unit radial offset, and the already established angle composition.

The static derivation is sufficient to implement the HUD geometry without guessing brush sizes. A live Slate cache read remains optional verification, not a reason to block the layout model. No implementation files were changed in this probe.
