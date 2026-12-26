# Silver Palace — SteelSafe type and placement investigation

Date: 2026-12-26

## Goal

Identify the physical in-world safe near target world position **(63577, 98120, 36434)** by resolving the real UE interactable type and its placement/instance identity. This investigation does not use map icons, minimap markers, MapTag records, or chest-icon assumptions.

## Confirmed SteelSafe Blueprint type mapping

The focused TableData reference scan is committed in:

- `automap-transfer/safe_type_reference_probe_20261226201642/SafeTypeReferenceProbe_Report.txt`
- Report blob SHA: `f2f62a3c80a21076761c12e21677c2fec9073926`
- Scan generated: 2026-12-26 20:16:45 +01:00

The scan mounted the TableData PAK and Extern VFS with the verified zero-GUID Default AES key. It indexed 87,401 `.data` files, scanned 87,390 files / 173,564,031 bytes, skipped 11 oversized files, had 0 read errors, and reported 455 files with one or more generic numeric reference hits. Numeric hits alone are not proof of semantic linkage; the rows below were separately decoded from their schemas and verified.

### Actor Blueprint paths — `C_InteractingActorTypeTable`

| ID | Confirmed TargetActorPath |
|---:|---|
| 1205010 | `/Game/InteractableObjectActor/Puzzle/SteelSafe/BP_InteractableActor_SteelSafe_Base.BP_InteractableActor_SteelSafe_Base_C` |
| 1205021 | `/Game/InteractableObjectActor/Puzzle/SteelSafe/BP_InteractableActor_SteelSafe_Task.BP_InteractableActor_SteelSafe_Task_C` |
| 1205022 | `/Game/InteractableObjectActor/Puzzle/SteelSafe/BP_InteractableActor_SteelSafe_Task2.BP_InteractableActor_SteelSafe_Task2_C` |

### Logic Blueprint path — `C_InteractingObjectTypeTable`

- `ID=1205010`
- `StateLoaderPath=/Game/LogicRes/DevelopGame/InteractableObject/SteelSafe/BP_InteractableObject_SteelSafe.BP_InteractableObject_SteelSafe_C`

### Entry-to-actor mapping — `C_InteractingObjectEntryTable`

| Entry ID | StateLoaderTypeID | InteractingActorTypeID | HeavyType |
|---:|---:|---:|---:|
| 1205010 | 1205010 | 1205010 | 2 |
| 1205021 | 1205010 | 1205021 | 2 |
| 1205022 | 1205010 | 1205022 | 2 |

This confirms three SteelSafe actor variants sharing the same SteelSafe logic loader. It does **not** identify which variant is present at the user's target position.

The lock-picking actors are a separate family: IDs 1234–1237 map to Easy / Normal / Hard / Master LockPicking Blueprints, and ID 1234 has a separate LockPicking logic class. Do not conflate these with SteelSafe.

## Strong local task-linked candidate: TaskID 11264504

The new scan found an exact key relationship between `C_SafeTable` and the POI task configuration.

### Safe behavior/configuration — `C_SafeTable`

The row `ID=11264504` has:

- Password: `1030`
- EnterCameraOrbitID: `4`
- EnterLocalObjectID: `1`
- ExitCameraOrbitID: `6`
- ExitLocalObjectID: `1`
- No non-empty ResetPosition / ResetRotation values in this row.

`C_SafeTable` is a behavior/configuration table, not a world placement registry.

### POI object-generation position — `C_TaskPersistentTable_POIQuest`

A row with `ID=112645040001` resolves as:

| Field | Value |
|---|---:|
| TaskID | 11264504 |
| Index | 1 |
| StepID_Start | 1126450401 |
| StepID_End | 1126450404 |
| MapID | 100 |
| SystemType | 9 |
| TemplateID | 0 |
| Position | (63085.76, 98317.28, 36254.21) |
| Rotation | (0, 0, 0) |
| StartState | 0 |

The schema comment for `Position` is **“object generation position”** (`对象生成的位置`). This position is approximately **559.07 world units** from the user's target point **(63577, 98120, 36434)**.

The exact same `TaskID=11264504` also exists in `C_SafeTable`, with the password and safe-interaction settings above. That shared task/config ID plus the nearby object-generation position makes this a **strong candidate for the task-linked safe near the user**. It is substantially stronger evidence than a generic numeric hit or a map marker.

### POI task chain

`P_TasksList_POIQuest` contains task `11264504`:

- TaskType: 2
- tag: 14
- loading_type: 1
- Steps: `1126450401`, `1126450402`, `1126450403`, `1126450404`
- reward_id: 500006
- ActiveState: 1
- Resettable: 0

`P_TaskSteps_POIQuest` links the task steps to these actions:

| Step ID | Actions / failure flow |
|---:|---|
| 1126450401 | action 112645040101 |
| 1126450402 | action 112645040201 |
| 1126450403 | action 112645040301 |
| 1126450404 | action 112645040401; fail action 112645040402; rollback step 1126450402; post-fail action 112645040403 |

Decoded `P_TaskActions_POIQuest` rows:

| Action ID | target_type | client_param1 | client_param2 | server_save | MapID |
|---:|---:|---|---|---:|---:|
| 112645040101 | 49 | 11264504 | — | 0 | 100 |
| 112645040201 | 49 | 11264504 | — | 1 | 100 |
| 112645040301 | 55 | 11264504 | — | 0 | 100 |
| 112645040401 | 33 | 11264504 | 4 | 0 | 100 |
| 112645040402 | 50 | 11264504 | 0 | 0 | 100 |
| 112645040403 | 56 | 11264504 | 0 | 0 | 100 |

The numeric `target_type` enum names have not yet been resolved. Do not infer their meaning from the numbers.

Other safe/task rows provide a useful cross-check: task IDs 11424501, 11424502, and 11424503 appear in both task and safe configuration data, but their POI positions are far from this target. TaskID 11264504 is the local candidate among the related rows.

## Spatial-table cross-checks and ID-collision warning

### `P_WorldCollectObjTable`

The table contains 3,532 rows. No row lies within 1,000 units of the target. Its closest known records are:

- ID 200616041, TemplateID 2020016, position (64880, 98160, 36085), distance ~1,349.52.
- ID 200617009, TemplateID 2020017, position (63886, 98046, 37884), distance ~1,484.40.

These are not confirmed safe instances.

A row whose primary ID is `1205010` is at (131562, 85017, 32551), far from the target, with TemplateID 1010201. This is a separate collection-table ID collision; it must not be interpreted as the SteelSafe interactable type ID.

### `C_WorldPVSObj`

The table contains 7,134 rows and no entry within 6,000 units of the target. Its nearest row is at (56627, 97008, 33033), distance ~7,817. A row with `InstanceID=1205010` is at (116789, 69931, 32567), far from the target. This is another unrelated numeric-ID collision.

These checks make the ordinary collection/PVS placement tables unlikely to be the source of the local safe instance.

## World Partition V2 result

The focused V2 report is:

- Repository: `skirkzhdimenya-source/SpMap`
- File: `transfer/world_partition_safe_probe/WorldPartitionSafeProbe_V2_20261226194706.txt`
- Blob SHA: `e9d4235190fcb0ab791c54288807b49e4c91a8dc`

For the selected detailed cells containing the target, the report lists `BP_OW_Night_SpotLight_Far` generic objects and one `StaticMeshActor` at (63008.18, 98546.69, 35435.89), distance ~1,225.49. It does not show a SteelSafe actor in those detailed records. The detailed MainGrid cell `3HXNH23TTOIH1CHV4RP3O2Z8D` lists 30 actor indices, 2 loadable AActors, 27 generic objects, and 0 unresolved indices. The other containing cell `4EBJUCKSBGF2VQB4K58V320WV` lists only WorldSettings as a loadable AActor.

This remains limited negative evidence: the scanner inspected a selected subset of World Partition cells and resolved the references available to CUE4Parse. It does not exclude a runtime/task-spawned actor, a separately streamed actor, or an actor whose object class was not resolved by that scan.

## Current conclusion

**Confirmed:**
- SteelSafe is a real interactable family with three actor Blueprint type IDs: 1205010, 1205021, and 1205022.
- All three actor variants share StateLoaderTypeID 1205010.
- `C_SafeTable` contains safe configuration ID 11264504 with password 1030.
- POI task ID 11264504 has a configured object-generation position at (63085.76, 98317.28, 36254.21), about 559.07 units from the user's target.
- The same task is linked to four steps and six task-action records.

**Strong hypothesis:**
- TaskID 11264504 is the task-linked safe candidate in the target area. The shared safe-config/task ID and the task row's explicit object-generation position support this interpretation.

**Still unknown:**
- Whether the physical safe currently beside the user is this specific task instance.
- Which of the three actor variants (1205010 / 1205021 / 1205022) is spawned.
- The runtime actor/object instance ID and the exact transform of the spawned safe.
- The names/semantics of task action target_type values 49, 55, 33, 50, and 56.

## Next technical step

Prioritize identifying the runtime spawning/registration path for POI TaskID 11264504 and the actor-class selection for InteractingActorTypeID 1205010 / 1205021 / 1205022. The best proof would be a read-only runtime observation of the spawned actor's UObject class and transform around the task's configured generation position, correlated with the task ID. Do not replace this with map-icon, chest-icon, MapTag, or generic `TemplateID=203` searches.

The focused scanner source is:

- `archive/source/tools/map_asset_inventory/chest_probe/SafeTypeReferenceProbe.cs`
- `archive/source/tools/map_asset_inventory/chest_probe/SafeTypeReferenceProbe.csproj`
