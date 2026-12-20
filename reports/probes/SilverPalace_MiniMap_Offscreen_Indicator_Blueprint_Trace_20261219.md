# Silver Palace MiniMap off-screen indicator — Blueprint trace

Date: 2026-12-19

## Source material

This trace inspects the already committed `archive/evidence/SP_MapWidget_Blueprints.zip` export. No new game dump, map extraction, process attachment, or live-memory read was performed.

Relevant widget package:
- `/Game/UI/Common/UIBP_P/MainModule_BigWorld/SM_BW_SmallMap/UMG_MiniMap_Pointer`
- The export also contains a 2K variant under `SM_BW_SmallMap_2K`.

## Panel_Arrow and textures

The regular `UMG_MiniMap_Pointer_C` WidgetTree contains a `Panel_Arrow` CanvasPanel. The exported widget object has default visibility `ESlateVisibility::Hidden`. It is placed within `Panel_Track`.

Its children include:
- `Img_Track_Arrow`: Image brush size 18.75 × 12.5, resource `Texture2D'bg_map_prompt_06'`, path `/Game/UI/Common/Atlas/Icon/BigMap/bg_map_prompt_06`.
- `Img_Track_Arrow_1`: Image brush size 152 × 152, resource `Texture2D'Img_BigMap_Select_1'`, path `/Game/UI/Common/Atlas/Icon/BigMap/Img_BigMap_Select_1`.

This is direct widget-to-texture reference evidence for a distinct off-screen arrow element. It is not the same texture as the regular player marker `img_map_arrow`.

## Animation evidence

The regular widget class export lists `Track_In`, `Track_Out`, and `Map_Loop` animations.

- `Track_In` and `Track_Out` both bind to `Panel_Track`.
- Their playback range is 15,000 ticks at 60,000 ticks/second: 0.25 seconds. The `Track_Out` opacity track has a 1 → 0 transition over that interval.
- `Map_Loop` binds to `Img_Track_1`, `Img_Track_2`, and `Img_Track_3`; its playback range is 120,000 ticks at 60,000 ticks/second: 2 seconds.
- The loop contains scale pulse keys on ring elements, including values around 1.21 → 1.9 → 1.2 → 1.21 across the two-second cycle, with associated opacity animation.

These records support a short 0.25-second show/hide transition and a repeated two-second pulse around the tracking indicator. The exported widget objects do not, by themselves, expose the full Blueprint graph branch that decides when `Panel_Arrow` is made visible. The runtime condition still needs a separate graph/native trace.

## Current HUD implementation

The latest HUD code uses:
- the already staged original `img_map_arrow.png` image for the main player marker;
- the same sprite, rotated along the ray from the map viewport centre toward the player's projected position, for the edge indicator;
- a short 0.25-second opacity transition and a two-second expanding/fading ring;
- a 30 Hz redraw timer so the pulse is animated even though position JSON refreshes at 5 Hz.

The indicator only appears when the projected player marker is actually outside the visible map view. The window now uses a unified borderless rounded shell with a custom draggable header and custom controls. The map view's aspect constraint is now based on the loaded map image's actual pixel dimensions rather than a hard-coded 5:4 ratio.

**Important limitation:** the current edge arrow is not yet using the exact `bg_map_prompt_06` texture or `Img_BigMap_Select_1` layer. Those resource references have been identified, but those two small BigMap icon textures are not yet staged in the HUD install folder. The visual pointer currently reuses the already exported player-arrow sprite with the game-derived fade/pulse timing. Do not describe it as an exact texture copy of the in-game off-screen widget.

## Next exact-asset step

Extend the focused UI texture export to explicitly select the two packages `bg_map_prompt_06` and `Img_BigMap_Select_1` from `/UI/Common/Atlas/Icon/BigMap/`, verify the PNG exports, then stage them in the HUD launcher. Replace the temporary edge-arrow sprite with `bg_map_prompt_06` and add the `Img_BigMap_Select_1` background only after visually inspecting their exported PNGs.
