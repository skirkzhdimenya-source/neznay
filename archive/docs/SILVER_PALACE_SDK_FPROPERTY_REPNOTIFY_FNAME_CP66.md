# Silver Palace FProperty +0x68 RepNotify FName audit — CP66

Status: **RETRY_PREPARED_NOT_RUN**. The first runner execution passed its downloads, source blob checks, py_compile and original self-tests, then stopped before row auditing because CP66 queried a nonexistent CP37 sdk_type column. The schema query is corrected and all four input-table schemas are now checked before the full-population audit. No payload result is claimed. of the common FProperty +0x68 candidate against the pinned Unreal source contract, saved canonical/nested FField metadata, CPF_RepNotify, and the already-exported UFunction name/Outer identities. No result is claimed until the user-run immutable runner completes.

## Why this field is the next target

The CP53 residual inventory retained nonzero common qwords with no typed relationship. The captured FProperty base header already has several independently investigated fields and links:

- +0x30 ElementSize-like candidate.
- +0x38 EPropertyFlags-compatible 64-bit mask, reconciled by CP59.
- +0x44 Offset_Internal candidate, bounded by CP64.
- +0x48, +0x50, +0x58, +0x60 are the four FProperty link slots used by the earlier link/coverage audits.
- +0x68 remains a raw qword candidate immediately after those four link slots.

The pinned UnrealType.h declares `FName RepNotifyFunc` after `PostConstructLinkNext`. This is a strong source-layout hypothesis for captured +0x68, but source ordering is not proof of the game fork's physical layout. CP66 tests the actual saved +0x68 bytes against the complete captured population and independent behavior/identity evidence before any promotion.

## Pinned upstream source contract

Repository: `UnrealEngine/UnrealEngine`, commit `57158df66100894d30bfab1ef1050c8ca62b4707`.

| Source file | Git blob | Role |
|---|---|---|
| `Engine/Source/Runtime/CoreUObject/Public/UObject/UnrealType.h` | `6390b9fba64668ba1123cc6667759b5e9a5ed885` | FProperty declares FName RepNotifyFunc after its link fields |
| `Engine/Source/Runtime/Core/Public/UObject/NameTypes.h` | `5d87c755ad6e036c37207175c564bc8f5bacd6c9` | FNameEntryId/FName identity representation |
| `Engine/Source/Runtime/CoreUObject/Public/UObject/ObjectMacros.h` | `4356a27f915d034143c55e2be691a0823c7ffdb5` | CPF_RepNotify bit 32 and CPF_Net bit 5 |
| `Engine/Source/Programs/Shared/EpicGames.UHT/Types/UhtProperty.cs` | `222bac7ca0fb06b849a3ffe5d0ff1fcd32e80f84` | UHT transfers RepNotifyName to RepNotifyFuncUTF8 |
| `Engine/Source/Runtime/CoreUObject/Private/UObject/Property.cpp` | `309d43fd659a98057f424c7045c8e6ed9879a910` | RepNotifyFunc serialization/copy behavior |
| `Engine/Source/Runtime/Engine/Private/DataReplication.cpp` | `346305269f69fd67463965796120ced62feaa0c7` | RepNotify flag gate and FindFunctionChecked(RepNotifyFunc) |
| `Engine/Source/Runtime/Engine/Private/RepLayout.cpp` | `04340381f6c4a13c3739e8ac4ecf9d6aa750916f` | RepNotify FName resolves to a function during replication |

The runner downloads every listed file at the immutable commit and checks each Git blob before the Python audit begins.

## Exact captured inputs

| Dataset | Local file | Bytes | SHA-256 |
|---|---|---:|---|
| CP37 canonical property index | `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite` | 998,715,392 | `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0` |
| CP38 nested FField index | `~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite` | 53,800,960 | `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd` |

Expected CP37 schema/counts: `silver-palace-core-sdk-property-refs/1`; 40,639 sdk_type / 132,274 sdk_field / 234,149 sdk_property_ref. CP37 source CP32 SHA-256: `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`, 15,191,073 bytes.

Expected CP38 schema/counts: `silver-palace-core-sdk-nested-ffield/1`; 10,784 sdk_nested_ffield / 10,784 sdk_nested_ffield_relation. The CP38 manifest's CP37 sidecar hash is `9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673`; it is not the CP37 SQLite file hash.

Both databases are opened with SQLite URI `mode=ro`, `PRAGMA query_only=ON`, and `PRAGMA integrity_check`. No table, index, manifest, or source database is modified.

## CP66 checks

1. **Complete population:** process every CP37 canonical FField (132,274) and CP38 nested FField (10,784), for 143,058 total records.
2. **Saved name/header integrity:** compare each saved CP37 `name_entry_id/name_number_raw` or CP38 `field_name_id/field_name_number` pair against the raw FField header bytes at +0x10. The full row set must match before the +0x68 interpretation is assessed.
3. **Raw candidate:** read the +0x68 qword from the preserved +0x30..+0x8F extension bytes. For canonical records, also compare it with the saved `candidate_pointer_values["+0x68"]` value when that candidate exists. Do not dereference this qword as a pointer.
4. **Flag correlation:** independently decode the raw +0x38 EPropertyFlags word and classify whether CPF_RepNotify is set. Compare the flag population with zero/nonzero +0x68 values; retain every mismatch rather than suppressing it. CPF_Net is measured separately, not required as an invariant.
5. **FName identity:** split the candidate qword into two raw little-endian uint32 words. The first is compared with saved UFunction UObject FName identities; the second remains explicitly raw and is not named Number or DisplayIndex.
6. **Function target identity:** compare the exact two-word candidate against every exported UFUNCTION's raw UObject FName at +0x18. Classify matches as direct owner, inherited owner, same global function name under another owner, ambiguous, or unresolved. For nested fields, first resolve the validated CP38 parent chain back to its canonical CP37 owner.
7. **FNameEntryId range observation:** apply the previously supported snapshot candidate formula (high 16 bits = block index; low 16 bits × 2 = byte offset). Check only against the known initialized block index and active-block cursor. This is a bounded consistency observation, not a claim that the complete FNamePool layout or name decoding is validated.

## Interpretation boundaries

- `FProperty::RepNotifyFunc` and captured +0x68 remain **SUPPORTED_NOT_PROMOTED** until the full user-run results show the expected row-level behavior.
- The second uint32 of the +0x68 FName remains `RAW_UNINTERPRETED`. Do not call it Number, DisplayIndex, or any other named member.
- FNameEntryId packing is only a high-confidence candidate for this captured snapshot based on the two previously validated control IDs. The full FNamePool layout, wide FNameEntry encoding and global name decoding remain unvalidated.
- The UFunction lookup uses saved UFunction names, Outer and SuperStruct relationships only. It does **not** inspect FunctionFlags, ParmsSize, UFunction memory layout, or start roadmap item 3.
- This is not a new subclass-specific payload probe and does not repeat completed MapProperty/SetProperty, OptionalProperty or BoolProperty work.
- No core reads, new core capture, live process, IDA, game-memory writes, or SQLite writes.
- Keep `FPropertyLayoutValidated=NO`, roadmap item 2 OPEN, and UFunction/item 3 plus IDA association blocked pending review of the complete report.

## Immutable CP66 source and runner

Source: `archive/source/tools/core_sdk_explorer/fproperty_repnotify_fname_audit_cp66.py`

- Commit: `2ef7c0ba1ea84d9213602357e98f24eab3432412`
- Git blob: `7355e9282dd9c8712bee5acf0ace48938eab3a77`
- The source includes the complete CP37/CP38 read-only audit and 20 synthetic self-tests (3 negative cases), including expected-column checks for all four SQLite tables.

Runner: `archive/source/tools/core_sdk_explorer/fproperty_repnotify_fname_audit_cp66_runner.py`

- Commit: `c3eb8b7f039a8e0df87f429115cc8aa79a0c49fc`
- Git blob: `2ca9d7ff336a42dd65c51da514f1913949b6729c`
- Pins the source commit/blob and all seven upstream source blobs. It requires `py_compile` and all 20 self-tests to pass before opening CP37/CP38.
- Automatically archives the full report, complete terminal log and finalization receipt under `archive/reports/probes/`; verifies Git blob and byte-identical readback; checks root layout, unchanged `j.txt`, and non-truncated recursive tree.
- The assistant environment has not executed the user's local CP37/CP38 audit. Do not treat preparation as a PASS.

## Exact macOS Terminal command

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/c3eb8b7f039a8e0df87f429115cc8aa79a0c49fc/archive/source/tools/core_sdk_explorer/fproperty_repnotify_fname_audit_cp66_runner.py -o /tmp/sp_cp66_runner.py && python3 /tmp/sp_cp66_runner.py
```

**RETRY_PREPARED_NOT_RUN.** The first user run tag `20261222_080705_14224` passed all seven upstream blob checks, CP66 source blob verification, `py_compile`, and the then-current 15 self-tests. The audit then failed immediately at its first `sdk_type` SELECT with `sqlite3.OperationalError: no such column: canonical_type_ref`. This was a CP66 SQL defect: the actual CP37 schema has `super_struct_ref` and no `canonical_type_ref`. No FField rows were processed and no conclusion about +0x68 was produced. The user's complete terminal transcript was preserved as `archive/reports/probes/SilverPalace_FProperty_RepNotify_FName_CP66_Chat_Receipt_20261222_080705_14224.txt`. The runner also archived its short diagnostic report, complete terminal log, and finalization receipt; their blobs are `d27fb6d77cc0711966a78a5bbb25450f9d9395ed`, `2a7ef5935c2f576aa3626e00c4b7ea85ed68e5e1`, and `0c28263f0b5d0451910114cfd27e622e9794426a` respectively. The corrected source removes the nonexistent column, uses the verified CP37 schema, checks all four SQLite table schemas before audit, and expands self-tests from 15 to 20 (3 negative cases). The runner is repinned to the corrected source and requires all 20 tests. Re-run using the new immutable runner command above. After the retry, review the entire report, not only summary counters. The first run's user transcript, guide/worklog update and Issue #1 correction have already been preserved; apply the same archival workflow to the retry. Keep the Stage-2 gate unchanged until evidence has been assessed.
