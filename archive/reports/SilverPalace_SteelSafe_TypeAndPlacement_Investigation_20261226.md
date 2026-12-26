# Silver Palace — SteelSafe type and placement investigation

Date: 2026-12-26

## Goal

Identify the physical in-world safe at target world position **(63577, 98120, 36434)** by resolving the real UE interactable type and its placement/instance ID. This investigation does not use map icons, minimap markers, MapTag records, or chest-icon assumptions.

## Confirmed type mapping

The current TableData export is committed in:

- `automap-transfer/safe_coordinate_table_probe_20261226200254/`
- Source commit: `53a20f7ab991db8a2cfa42033c48c41c6db99f39`

The exported `c_interactingobjecttypetable.data` contains:

- `ID=1205010`
- `StateLoaderPath=/Game/LogicRes/DevelopGame/InteractableObject/SteelSafe/BP_InteractableObject_SteelSafe.BP_InteractableObject_SteelSafe_C`

This is a confirmed Blueprint class path for the SteelSafe interactable type, not yet proof that the physical safe at the target coordinates is an instance of this class.

The exported `c_interactingobjectentrytable.data` contains the following rows:

| Entry ID | StateLoaderTypeID | InteractingActorTypeID | HeavyType |
|---:|---:|---:|---:|
| 1205010 | 1205010 | 1205010 | 2 |
| 1205021 | 1205010 | 1205021 | 2 |
| 1205022 | 1205010 | 1205022 | 2 |

The separate `ID=1234` type maps to `BP_InteractableObject_LockPicking_Logic`; entry IDs 1234–1237 use that state-loader type. Do not conflate this with SteelSafe type 1205010.

## What the coordinate-table export ruled out

The same export contains 23 files. Relevant results:

- `C_PassiveObject`: four rows; nearest position is (78894.59, 106786.63, 35205.75), about 17,642 units from the target.
- `C_EvidenceInstanceTable`: one row, ID 1003, CaseID 1003, PuzzleID 30100102, InteractingObjectID 101206208, at (-480, -300, 90). It is not the target safe.
- `C_POIFlag`: 13 rows; none near the target.
- `P_WorldCollectObjTable`: nearest placements are 200616041 at (64880, 98160, 36085), about 1,350 units away, and 200617009 at (63886, 98046, 37884), about 1,484 units away. These are the previously known collection records, not confirmed safe instances.
- `C_SafeTable` is a safe-behavior/configuration table: its schema has Password, Enter/Exit camera orbit and local-object IDs, reset flags, ResetPosition, and ResetRotation. It is not itself a world-placement registry. Its few explicit reset vectors are far from the target.
- `C_TaskPersistentTable_POIQuest` has a nearby row ID 112645040001 at (63085.76, 98317.28, 36254.21), about 559 units away. It has TemplateID=0 and no ObjectParam/ObjectParam2 fields. There is no evidence linking this row to SteelSafe; treat it as an unrelated quest-point candidate unless another reference establishes a link.

## World Partition result

The focused V2 report is:

- `SpMap/transfer/world_partition_safe_probe/WorldPartitionSafeProbe_V2_20261226194706.txt`

For the selected detailed cells containing the target position, the report lists several `BP_OW_Night_SpotLight_Far` generic objects and one `StaticMeshActor` at (63008.18, 98546.69, 35435.89), about 1,225 units from the target. It does not show a `BP_InteractableObject_SteelSafe` actor in those detailed records.

This is limited negative evidence: the scanner selected a spatial subset of World Partition cells and loaded the object references it could resolve. It does not prove the SteelSafe instance is absent from the game world, nor exclude a dynamically spawned or separately streamed actor.

## Current conclusion

**Confirmed:** SteelSafe is a real interactable Blueprint type with type ID 1205010.

**Not confirmed:** the in-world safe at (63577, 98120, 36434) is an instance of type 1205010; its instance/placement ID remains unknown.

The next targeted step is to scan the current TableData PAK for references to SteelSafe type IDs 1205010, 1205021, and 1205022 (and separately lock-picking type 1234), then inspect every table that references those IDs for instance IDs and coordinate/region fields. The focused scanner source is:

- `archive/source/tools/map_asset_inventory/chest_probe/SafeTypeReferenceProbe.cs`
- `archive/source/tools/map_asset_inventory/chest_probe/SafeTypeReferenceProbe.csproj`
