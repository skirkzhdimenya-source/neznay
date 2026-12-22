# Silver Palace FProperty +0x68 RepNotify FName audit — CP66

Status: **CP66_EXECUTED_CONSISTENCY_PASS**. User-run tag `20261222_083341_23927` completed the full CP37/CP38 read-only audit, all 20 tests passed, and all 143,058 saved FField-name pairs matched at header +0x20. See the successful run section at the end of this guide. `REPNOTIFYFUNC_OFFSET_STATUS` remains `SUPPORTED_NOT_PROMOTED` pending a row-level mapping export.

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
2. **Saved name/header integrity:** compare each saved CP37 `name_entry_id/name_number_raw` or CP38 `field_name_id/field_name_number` pair against the raw FField header bytes at **+0x20**. In the established FField header, **+0x10 is Owner (tagged pointer), not FName**; +0x18 is Next and +0x28 is raw flags. The full row set must match before the +0x68 interpretation is assessed.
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

- Commit: `362254ae82f7a39643716c94ade5f278e4356fdb`
- Git blob: `2d834bc2a4edab15c6100b0ee99dd611ca6a2839`
- The source includes the complete CP37/CP38 read-only audit and 20 synthetic self-tests (3 negative cases), including expected-column checks for all four SQLite tables.

Runner: `archive/source/tools/core_sdk_explorer/fproperty_repnotify_fname_audit_cp66_runner.py`

- Commit: `774d567cdbe2208feae84e1e06a4c475362dddc7`
- Git blob: `53c38d71932494f9186d8a702ebd12a0d35ce0e7`
- Pins the source commit/blob and all seven upstream source blobs. It requires `py_compile` and all 20 self-tests to pass before opening CP37/CP38.
- Automatically archives the full report, complete terminal log and finalization receipt under `archive/reports/probes/`; verifies Git blob and byte-identical readback; checks root layout, unchanged `j.txt`, and non-truncated recursive tree.
- The assistant environment has not executed the user's local CP37/CP38 audit. Do not treat preparation as a PASS.

## Exact macOS Terminal command

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/774d567cdbe2208feae84e1e06a4c475362dddc7/archive/source/tools/core_sdk_explorer/fproperty_repnotify_fname_audit_cp66_runner.py -o /tmp/sp_cp66_runner.py && python3 /tmp/sp_cp66_runner.py
```

**Current status: RETRY_PREPARED_FFIELD_FNAME_OFFSET_FIXED_NOT_RUN.** The first user run tag `20261222_080705_14224` passed all seven upstream blob checks, source blob verification, py_compile and its then-current 15 self-tests, but stopped before row processing because CP66 queried nonexistent `canonical_type_ref`. The actual CP37 schema has `super_struct_ref`; no +0x68 evidence was produced. Its full user transcript, diagnostic report, terminal log and finalization receipt are archived as documented above.

The second user run tag `20261222_082321_20111` passed GitHub authentication and repository preflight, exact CP66 source/upstream blob checks, `py_compile`, and all 20 self-tests. The audit again exited 1 at its first canonical FField, address `0x75A040010`: CP66 reported raw pair `(3435095057, 7)` versus saved pair `(7631020, 0)`. This was a CP66 offset bug, not an observed RepNotify mismatch. The validator read the FField header at +0x10, but established FField layout places Owner at +0x10 and FName at +0x20. CP15's `read_field()` reads Owner from +0x10, Next from +0x18, FName words from +0x20, and flags from +0x28; CP58 independently reuses that reader to validate saved canonical/nested field identities. CP32's export stores its saved CP37 name words from the same CP15 field object. Thus the raw pair in this failure is the two halves of Owner, not FName. No FField population was processed and no +0x68 analysis result was produced.

The corrected source now defines `FFIELD_OWNER_OFFSET=0x10` and `FFIELD_NAME_OFFSET=0x20`, validates the saved pairs at +0x20, reports both offsets explicitly, and extends the existing FName-header self-test to distinguish the Owner and FName slots. The test count remains 20 (3 negative cases), but this newly corrected source has **not yet been run on the user's Mac**.

Second-run evidence archived by its runner:
- Diagnostic report: `archive/reports/probes/SilverPalace_FProperty_RepNotify_FName_CP66_20261222_082321_20111.txt`, blob `75e907f910a0e98e1cc90ad2e46f45d36e3be26b`.
- Complete terminal log: `archive/reports/probes/SilverPalace_FProperty_RepNotify_FName_CP66_Terminal_20261222_082321_20111.txt`, blob `b889d1c46baaef2023a5205b42fec8950a3a8567`.
- Finalization receipt: `archive/reports/probes/SilverPalace_FProperty_RepNotify_FName_CP66_Finalization_20261222_082321_20111.txt`, blob `1db54f3cc541bd152370aaf0b2de076e28a2131f`.
- Full user transcript Chat Receipt: `archive/reports/probes/SilverPalace_FProperty_RepNotify_FName_CP66_Chat_Receipt_20261222_082321_20111.txt`, blob `f04b3ebcbf42926810cb8fb34959b14aeb74462a`.

Corrected source commit/blob: `362254ae82f7a39643716c94ade5f278e4356fdb` / `2d834bc2a4edab15c6100b0ee99dd611ca6a2839`. Corrected canonical-path runner commit/blob: `774d567cdbe2208feae84e1e06a4c475362dddc7` / `53c38d71932494f9186d8a702ebd12a0d35ce0e7`. The runner pins this source and all seven upstream files, and still requires py_compile plus all 20 self-tests before opening CP37/CP38.

Run the exact immutable command above. After that run, review the complete report and row-level anomalies, not just summary counters. Keep `REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED`, `FPropertyLayoutValidated=NO`, Stage-2 item 2 OPEN; no UFunction/item-3, FunctionFlags/ParmsSize or IDA work.


## Successful user run — full population and RepNotify correlation (2026-12-22)

User-run tag: `20261222_083341_23927`.

### Execution and input verification

- Corrected immutable source commit/blob: `362254ae82f7a39643716c94ade5f278e4356fdb` / `2d834bc2a4edab15c6100b0ee99dd611ca6a2839`.
- Corrected runner commit/blob: `774d567cdbe2208feae84e1e06a4c475362dddc7` / `53c38d71932494f9186d8a702ebd12a0d35ce0e7`.
- Source and all seven upstream Unreal source blobs at `57158df66100894d30bfab1ef1050c8ca62b4707` passed exact blob checks.
- `py_compile=PASS`; all 20 self-tests passed (3 negative cases).
- CP37 SQLite: 998,715,392 bytes, SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`. CP38 SQLite: 53,800,960 bytes, SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`. Both passed manifest, counts, integrity and read-only checks.
- Audit exit 0. No core reads, new capture, live process, IDA access, game writes or SQLite writes.

### Captured FField identity gates

- CP37 canonical FFields: 132,274; CP38 nested FFields: 10,784; total: 143,058.
- Saved name ID/second-word pairs matched the raw FField header at +0x20 for `143058/143058`. The report explicitly records Owner at +0x10, not FName.
- All 10,784 CP38 relation rows passed their pre-existing validation status, and every nested FField resolved through its parent chain to a canonical owner (`CANONICAL_OWNER=10784`).

### RepNotify correlation

- `CPF_RepNotify` rows: **80**; nonzero +0x68 qwords: **80**; zero +0x68 qwords: **142,978**.
- Flagged rows with zero +0x68: **0**. Nonzero +0x68 without CPF_RepNotify: **0**.
- All 80 RepNotify rows also carried CPF_Net; none had CPF_RepNotify without CPF_Net.
- The 80 rows span 12 property classes: Array 12, Bool 15, Class 2, Double 1, Float 5, Int 2, Name 2, Object 17, SoftObject 1, Str 1, Struct 20, WeakObject 2. This is broad common-member behavior, not an isolated subclass payload.
- Among 23,141 exported UFunction records, the 80 nonzero +0x68 values all had exact raw FName-pair matches and all resolved to a UFunction with direct `Outer == FField Owner`: direct 80; inherited 0; same-name other-owner 0; unresolved 0; ambiguous 0.
- All 80 first-word FNameEntryId candidates fell within the observed block/cursor range. This is a bounded range check only; it does not validate the full FNamePool layout or decoding.

### Important source-code/report wording clarification

The generated report contains one imprecise sentence saying only the low uint32 of +0x68 is tested against UFunction identities. Inspection of the exact source shows that the function index is keyed by the complete two-word pair extracted from each UFunction UObject FName at +0x18, and each +0x68 value is looked up using that same complete pair (`function_by_name_pair.get(pair, [])`). Thus the 80 reported UFunction matches require **exact equality of both raw 32-bit words**. The first word alone is separately used for the candidate FNameEntryId range check. The second word remains semantically unnamed/uninterpreted even though its raw value participates in exact pair equality. This clarification concerns report wording only; it does not change the pinned executable that produced the results.

### Assessment and next bounded step

This is strong captured-build evidence for the hypothesis that common FProperty +0x68 is `FName RepNotifyFunc`: exact 1:1 correlation with CPF_RepNotify, no false-positive/false-negative rows, and exact FName pair plus direct-owner resolution to UFunction for every nonzero case. However, the CP66 machine report deliberately records `REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED`. Retain that status until the 80 individual field-to-function mappings are emitted and reviewed. This does **not** prevent recognizing this member as strongly supported, and it does not imply the complete FProperty layout is validated.

Next step within roadmap item 2: a bounded read-only CP67 mapping export from the existing CP37/CP38 SQLite databases. It should emit all 80 rows with FField address/name/class, canonical owner, full raw +0x68 pair, matching UFunction address/name/Outer, exact-match multiplicity and direct-owner resolution; it must not read the core, inspect FunctionFlags/ParmsSize, or alter IDA. After that review, decide whether to promote the +0x68 member label while keeping `FPropertyLayoutValidated=NO` until all other common/subclass layout gates close.

### Archived run artifacts

- Full generated report: `archive/reports/probes/SilverPalace_FProperty_RepNotify_FName_CP66_20261222_083341_23927.txt`, Git blob `85af2c2c2f82964777e1f1c00f70153d11378a92`, 8,158 bytes, SHA-256 `89364782c04df6052d0057e6d91d192a26e0d184f39f34dc079f730000aa268a`.
- Full runner terminal log: `archive/reports/probes/SilverPalace_FProperty_RepNotify_FName_CP66_Terminal_20261222_083341_23927.txt`, blob `abbaf6a5522dc85c2b0be5dfcf4ab2c7b5405431`.
- Finalization receipt: `archive/reports/probes/SilverPalace_FProperty_RepNotify_FName_CP66_Finalization_20261222_083341_23927.txt`, blob `e99fc93b1964567e8ac393686beef1c9b34ce957`.
- Full user transcript Chat Receipt: `archive/reports/probes/SilverPalace_FProperty_RepNotify_FName_CP66_Chat_Receipt_20261222_083341_23927.txt`, blob `119c970c7c4fe002e879f324a55061c01357c8ca` (credential masked; home path normalized).
- Runner reported `GITHUB_ARCHIVE_STATUS=SUCCESS`; report, log, receipt and repository readbacks passed. Final root exactly `archive/` + `j.txt`; j.txt blob unchanged `14e89f27bdb478bc3e0357b42366823d5b2cc785`; full tree non-truncated.

**Current status: CP66 COMPLETE / CP67 ROW-LEVEL MAPPING EXPORT NEXT.** Keep `REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED`, `FNAME_SECOND_WORD_STATUS=RAW_UNINTERPRETED`, `FNAMEPOOL_FULL_LAYOUT_STATUS=NOT_VALIDATED`, `FPropertyLayoutValidated=NO`, roadmap item 2 OPEN. Do not start UFunction/item 3, FunctionFlags/ParmsSize interpretation, or IDA association.
