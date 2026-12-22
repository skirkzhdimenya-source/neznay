
# Silver Palace FBoolProperty payload semantic reconciliation — CP65

Status: **COMPLETE / PASS**. User-run CP65 completed on macOS at tag `20261222_074020_4858`; compile, 21 self-tests, CP37/CP38 audit and automatic GitHub archival passed. BoolProperty payload semantics are supported across all 20,672 canonical+nested rows, but `+0x70` member names remain not promoted and `FPropertyLayoutValidated=NO` remains.

## Purpose

CP49 found a stable four-byte descriptor pattern in the captured BoolProperty payload at the candidate +0x70 slot, but left `FieldSize`, `ByteOffset`, `ByteMask` and `FieldMask` as hypotheses. CP65 compares all 20,576 canonical and 96 nested BoolProperty descriptors against the pinned `FBoolProperty` source contract.

CP65 also recomputes owner/Offset_Internal groups and checks ByteMask overlap. It separately reports effective FieldMask overlap, because native bool has `FieldMask=0xFF` while its observed `ByteMask=1`; those masks serve different read/write roles and must not be conflated.

## Pinned upstream contract

- Repository: `UnrealEngine/UnrealEngine`.
- Commit: `57158df66100894d30bfab1ef1050c8ca62b4707`.
- File: `Engine/Source/Runtime/CoreUObject/Public/UObject/UnrealType.h`.
- Git blob: `6390b9fba64668ba1123cc6667759b5e9a5ed885`.

At the pinned snapshot:

| Member | Source line | Meaning documented by source |
|---|---:|---|
| `FieldSize` | 2613 | `uint8`; equal to ElementSize; zero means uninitialized; documented 0–8 |
| `ByteOffset` | 2615 | `uint8`; byte within the storage type, documented 0–7 |
| `ByteMask` | 2617 | `uint8`; mask used when writing a true value |
| `FieldMask` | 2619 | `uint8`; equals ByteMask or 0xFF for native bool |

Behavioral uses are pinned too: `GetPropertyValue` reads `*(container + ByteOffset) & FieldMask` (2698–2703); `SetPropertyValue` preserves bits outside FieldMask and writes ByteMask when true (2720–2725); `IsNativeBool()` is `FieldMask == 0xff` (2744–2747).

This is a public upstream source contract, not proof that the exact Silver Palace engine fork has identical physical member layout. The captured slot remains a candidate offset; no semantic member name is promoted solely from source order or expected layout.

## CP49 captured baseline

CP49 source: `archive/source/tools/core_sdk_explorer/ffield_bool_mask_struct_extent_cp49.py`, Git blob `5df2188efcfeea6bef1bf86aa36f1d09b7e47d45`.

CP49 report: `archive/reports/probes/SilverPalace_FField_Bool_Mask_Struct_Extent_CP49_20261221_150744_79229.txt`, 43,840 bytes, Git blob `b00693a4be9a24108840cd35285c2d5d5df3313e`.

Canonical descriptor distribution from CP49:

| FieldSize | ByteOffset | ByteMask | FieldMask | Rows |
|---:|---:|---:|---:|---:|
| 1 | 0 | 1 | 255 | 17,068 |
| 1 | 0 | 4 | 4 | 448 |
| 1 | 0 | 2 | 2 | 636 |
| 1 | 0 | 1 | 1 | 1,130 |
| 1 | 0 | 16 | 16 | 280 |
| 1 | 0 | 8 | 8 | 352 |
| 1 | 0 | 128 | 128 | 192 |
| 1 | 0 | 64 | 64 | 224 |
| 1 | 0 | 32 | 32 | 246 |

CP49 reported 18,230 owner+offset groups, 653 multi-field groups, and zero ByteMask overlaps. The 96 nested rows all had `(1,0,1,255)`. CP65 recomputes these from CP37/CP38 rather than copying the previous report's results.

## CP65 checks

1. Verify CP37/CP38 bytes, SHA-256, manifest provenance, schema, table counts and SQLite integrity. Open both databases using `mode=ro` and require `PRAGMA query_only=ON`.
2. For each canonical BoolProperty, decode only the first four little-endian bytes of the saved candidate qword at +0x70. Compare the descriptor's FieldSize byte with `sdk_field.element_size_candidate`.
3. For each nested BoolProperty, decode the four bytes at parent-relative +0x70 from `raw_extension_0x30_to_0x8F_hex`; compare FieldSize with the first dword at +0x30 in that same saved extension.
4. Classify `NATIVE_BOOL` when FieldMask=0xFF and ByteMask=1. Classify `BITFIELD` when FieldMask=ByteMask and ByteMask is one-hot. Require FieldSize 1–8, ByteOffset 0–7, and all observed source rules to hold.
5. Recompute descriptor histograms, sizes and masks. Require FieldSize=ElementSize for all 20,672 rows; reproduce CP49's exact canonical and nested histograms; require all captured ByteOffset values to remain zero.
6. Recompute exact canonical owner+Offset_Internal groups (18,230, including 653 multi-field groups). Check ByteMask pairwise overlap separately from effective FieldMask overlap. Report native-bool/bitfield mixed groups and overlap samples rather than silently treating FieldMask 0xFF as ByteMask 1.

## Interpretation boundaries

- The canonical +0x70 qword is treated only as a raw descriptor container; it is **not** followed or interpreted as a pointer.
- Nested descriptor bytes are taken from the previously saved CP38 extension. No new core reads occur.
- ByteMask and FieldMask are not interchangeable. In the native-bool pattern, FieldMask 0xFF makes reads and clears cover the whole byte, while ByteMask 1 is the true-value write bit.
- Successful reconciliation supports the candidate descriptor shape at captured +0x70, but does not independently prove the game's fork uses identical member layout. The names remain `SUPPORTED_BY_FULL_POPULATION_AND_PINNED_SOURCE_NOT_PROMOTED`.
- No CP37/CP38 database writes, core reads, new capture, live process, IDA access or game-memory writes.
- `FPropertyLayoutValidated=NO`; Stage 2 stays OPEN; UFunction/item 3 and IDA association remain blocked.

## Exact inputs and scope

| Input | Local path | Bytes | SHA-256 |
|---|---|---:|---|
| CP37 | `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite` | 998,715,392 | `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0` |
| CP38 | `~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite` | 53,800,960 | `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd` |

Expected CP37 counts: 40,639 sdk_type / 132,274 sdk_field / 234,149 sdk_property_ref. Expected CP38 counts: 10,784 sdk_nested_ffield / 10,784 sdk_nested_ffield_relation.

Scope: `READ_ONLY_CP37_CP38_SQLITE_ONLY`.

## Immutable source and runner

Source: `archive/source/tools/core_sdk_explorer/boolproperty_payload_semantic_reconciliation_cp65.py`

- Commit: `b38330d75a605f6599d385a14ea21db27b5c0279`
- Git blob: `8add20abc1c7e54ceb678af7d78dc9ba4b00d2c0`
- Self-test suite: 21 cases.

Runner: `archive/source/tools/core_sdk_explorer/boolproperty_payload_semantic_reconciliation_cp65_runner.py`

- Commit: `7bce3f2624e893ffa54d78a931a8decd93131920`
- Git blob: `7414e4311e179f62551e3f8c958d352b0b4c6091`
- Pins the exact CP65 source and upstream UnrealType.h Git blob; requires py_compile and the 21-case self-test marker before reading CP37/CP38. It then archives the full report, terminal log and finalization receipt and verifies Git blobs, byte readback and repository invariants.

## Exact macOS Terminal command

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/7bce3f2624e893ffa54d78a931a8decd93131920/archive/source/tools/core_sdk_explorer/boolproperty_payload_semantic_reconciliation_cp65_runner.py -o /tmp/sp_cp65_runner.py && python3 /tmp/sp_cp65_runner.py
```

**PREPARED_NOT_RUN.** The current assistant environment has not executed CP65 py_compile, its self-tests or the CP37/CP38 audit. Do not treat any CP65 status as passed until the user-run transcript and archived full report are inspected.

## CP65 actual user run — BoolProperty payload reconciled (2026-12-22)

Run tag: `20261222_074020_4858`.

### Execution and input verification

- CP65 source commit/blob: `b38330d75a605f6599d385a14ea21db27b5c0279` / `8add20abc1c7e54ceb678af7d78dc9ba4b00d2c0`; exact download verified.
- Pinned UnrealType.h commit/blob: `57158df66100894d30bfab1ef1050c8ca62b4707` / `6390b9fba64668ba1123cc6667759b5e9a5ed885`; exact download verified.
- `py_compile=PASS`; self-tests `21/21 PASS` (5 negative cases); audit exit 0; `CP65_CONSISTENCY_STATUS=PASS`; failure rows 0; runner exit 0.
- CP37 and CP38 hashes, sizes, schemas, manifest provenance and exact table counts all matched pinned expectations. Scope remained `READ_ONLY_CP37_CP38_SQLITE_ONLY`; core reads 0; no new capture, live process, IDA, game-memory or database writes.

### Canonical BoolProperty — 20,576 rows

- Descriptor histogram exactly reproduced CP49:
  - `(FieldSize=1, ByteOffset=0, ByteMask=1, FieldMask=0xFF)`: 17,068 native bool.
  - `(1,0,1,1)`: 1,130 bitfield.
  - `(1,0,2,2)`: 636; `(1,0,4,4)`: 448; `(1,0,8,8)`: 352; `(1,0,16,16)`: 280; `(1,0,32,32)`: 246; `(1,0,64,64)`: 224; `(1,0,128,128)`: 192.
- Kind totals: 17,068 native bool and 3,508 bitfield.
- `FieldSize=1` in 20,576/20,576; captured `ByteOffset=0` in 20,576/20,576.
- `FieldSize` vs saved `ElementSize` mismatches 0; missing field names 0; missing Owner/Offset_Internal 0.
- Owner+Offset_Internal groups 18,230; multi-field groups 653. ByteMask overlap groups/pairs 0/0; effective FieldMask overlap groups/pairs 0/0; mixed native-bool/bitfield groups 0.

### Nested BoolProperty — 96 rows

- All 96 descriptors are `(1,0,1,0xFF)` and classify as native bool.
- FieldSize / saved +0x30 ElementSize mismatches 0; saved ElementSize is 1 in 96/96.
- ByteOffset is 0 in 96/96; missing names 0; missing parent refs 0.

### Combined interpretation

- Total rows 20,672: native bool 17,164; bitfield 3,508; invalid descriptors 0.
- `FieldSize=ElementSize` across 20,672/20,672; ByteOffset zero across all canonical and nested rows.
- ByteMask and effective FieldMask overlap gates both PASS. No mixed native-bool/bitfield owner+offset groups were present.
- Captured +0x70 first-four-byte payload strongly supports the `FieldSize`, `ByteOffset`, `ByteMask`, `FieldMask` semantic model for this build. Native bool uses `FieldMask=0xFF` and `ByteMask=1`: reads/clears address the full byte, while setting true writes bit 0. Bitfield descriptors have `FieldMask=ByteMask`, with disjoint masks among fields sharing an owner and offset.
- This does not prove that the target game's fork preserves the exact upstream physical member layout. Keep the four generic member names and +0x70 physical offset as `SUPPORTED_NOT_PROMOTED`; no IDA or core follow-up was performed.

### Archived artifacts

- Full report: `archive/reports/probes/SilverPalace_BoolProperty_Payload_Semantic_CP65_20261222_074020_4858.txt`; 9,691 bytes; SHA-256 `8a47da6c650c6dd1d5c0c12a4a70884f789870813914cdd2ba86a43ca791ab5b`; Git blob `362d3650529d1937e0b2a580fe72e67059a8391c`; readback VERIFIED.
- Terminal log: `archive/reports/probes/SilverPalace_BoolProperty_Payload_Semantic_CP65_Terminal_20261222_074020_4858.txt`; 2,907 bytes; SHA-256 `b817da164c6aa233b3f303466a28513ec909022c02a0158b50daa2a53bc2964b`; Git blob `e8acae1a35524a2ea9d7c08934d078c7346d183a`; readback VERIFIED.
- Finalization receipt: `archive/reports/probes/SilverPalace_BoolProperty_Payload_Semantic_CP65_Finalization_20261222_074020_4858.txt`; 1,598 bytes; SHA-256 `53fe5bd20db0690f8d9c99bc5527401f5a9d5ee4d27b0f8614ea1d9bdce97cfb`; Git blob `07ae4fd57c0cb52f2ec8086d28b2f61fcdd9f30b`; readback VERIFIED.
- User terminal output normalized as `archive/reports/probes/SilverPalace_BoolProperty_Payload_Semantic_CP65_Chat_Receipt_20261222_074020_4858.txt` (separate from runner's terminal log).
- Runner verified report/log/receipt Git blobs and byte-identical readback. The pre-upload HTTP 404 checks were expected existence checks before timestamped files were created; uploads then completed successfully.
- Final runner state: root exactly `archive/` + `j.txt`; `j.txt` blob unchanged `14e89f27bdb478bc3e0357b42366823d5b2cc785`; tree 583 entries, `truncated=false`.

### Roadmap status

`CP65_STATUS=BOOLPROPERTY_PAYLOAD_SEMANTIC_RECONCILIATION_COMPLETE`; `CP65_BOOLPROPERTY_PAYLOAD_STATUS=SUPPORTED_NOT_PROMOTED`. This closes the BoolProperty payload semantic subtask only. `FPropertyLayoutValidated=NO`; roadmap item 2 remains OPEN; UFunction/item 3 and IDA association remain blocked.
