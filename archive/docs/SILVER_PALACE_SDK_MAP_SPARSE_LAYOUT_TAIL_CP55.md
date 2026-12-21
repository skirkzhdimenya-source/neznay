# Silver Palace MapProperty sparse-layout tail validation — CP55

Status: **COMPLETE — CP55_CONSISTENCY_STATUS=PASS**. The corrected immutable runner completed 1,690/1,690 qword reads and validated all five MapProperty layout checks on every row. Roadmap item 2 remains open for other FField/FProperty classes and unresolved metadata semantics. It uses the existing core read-only and exactly 1,690 already-known MapProperty source addresses. It is not a general scan.

## Purpose

CP54 established a high-confidence captured-build mapping for the first four dwords of FScriptMapLayout:
- MapProperty +0x80.low: ValueOffset candidate
- MapProperty +0x84: SetLayout.HashNextIdOffset candidate
- MapProperty +0x88.low: SetLayout.HashIndexOffset candidate
- MapProperty +0x8C: SetLayout.Size candidate

The remaining embedded FScriptSetLayout tail is expected to contain FScriptSparseArrayLayout:
- MapProperty +0x90.low: SparseArrayLayout.Alignment
- MapProperty +0x94: SparseArrayLayout.Size

CP55 reads one qword at +0x90 for every MapProperty parent and validates it against the exact CP54 row. The goal is to confirm that the Size duplicated in SparseArrayLayout equals SetLayout.Size and to use the directly observed Alignment to verify both HashNextIdOffset and SetLayout.Size formulas.

## Inputs and exact scope

1. Existing core: `~/sp.multikey.core`, expected size 11,733,532,672 bytes. Opened with `os.open(O_RDONLY)` and `mmap.ACCESS_READ`.
2. Immutable CP54 report: `archive/reports/probes/SilverPalace_Map_Set_Payload_CP54_20261221_181508_47519.txt`.
   - Commit: `73013fa7abd3dce17ce16b70e263ee8331c4274b`
   - Bytes: 1,771,171
   - SHA-256: `df7c2f1ec8ffff2dd69192a89d05239936913a3b69e02b9e650e5b846a990875`
   - Git blob: `17286f0d8a243b62e4e3c48230851b737d6b71f8`
3. Source list is taken only from the report's 1,690 MapProperty JSONL rows. CP55 does not enumerate unknown addresses or read CP37/CP38 databases.

For each exact MapProperty source address it reads exactly one qword at `source + 0x90`: 1,690 reads, 13,520 bytes requested. The source addresses are taken from the immutable CP54 report and checked for uniqueness and exact count.

## Validation formulas

Let:
- `A` = CP54 MapProperty +0x80.low (ValueOffset candidate)
- `B` = CP54 +0x80.high (HashNextIdOffset candidate)
- `C` = CP54 +0x88.low (HashIndexOffset candidate)
- `D` = CP54 +0x88.high (SetLayout.Size candidate)
- `V` = CP54 nested ValueProp child +0x30 ElementSize candidate
- `Alignment` = CP55 +0x90.low
- `SparseArraySize` = CP55 +0x90.high

The audit checks every row:
1. Alignment is a power of two and at least 4.
2. `B == Align(A + V, Alignment)`.
3. `C == B + 4`.
4. `D == Align(B + 8, Alignment)`.
5. `SparseArraySize == D`.

Every row and every failed check is preserved. A numeric match is not promoted if its required source read or relation identity is missing. The report retains source mapping status, exact read status, raw qword, both dwords, arithmetic inputs, expected values, and row-level pass/fail.

## Reader and safety boundary

- Reuse the audited Mach-O core address-space reader at immutable commit `042a1095a7868a31bf49ca9e11f3f27646203dfc`, file `core_address_space_probe.py`, Git blob `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`.
- Core is mmap'ed read-only; each source read is exactly 8 bytes at one pre-existing CP54 address plus 0x90.
- No full core scan, no new capture, no live-process attach/read, no IDA, no game-memory write and no modification of the core or source databases.
- CP55 does not infer a new member name from a lone qword; it tests the documented structure sequence and row-complete arithmetic.

Epic API references:
- FMapProperty: KeyProp, ValueProp, MapLayout — https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/FMapProperty
- FScriptMapLayout: ValueOffset and SetLayout — https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Core/FScriptMapLayout
- FScriptSetLayout: HashIndexOffset, HashNextIdOffset, Size and SparseArrayLayout — https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Core/FScriptSetLayout
- FScriptSparseArrayLayout: Alignment and Size — https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Core/FScriptSparseArrayLayout

## Immutable source and runner

- Corrected CP55 audit source commit: `1c9f4b18fd8e45cc3928fbdcb2376419e4df77ea`
- Corrected CP55 audit source Git blob: `2f9ae427fa92efdada17b89afa20d1a782465c84`
- Corrected runner commit: `aeffabcb4d41a18b0a09298ca7a48fc7f5fb978c`
- Corrected runner Git blob: `29ce8bcfa48579355a3f5d34c02622833428f204`
- Core reader helper commit/blob: `042a1095a7868a31bf49ca9e11f3f27646203dfc` / `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`

The runner fetches all three immutable inputs (audit source, helper and CP54 report), checks exact Git blob IDs and the CP54 report SHA-256/byte size, compiles both Python modules, runs 11 self-tests, executes the finite core read, then automatically archives report, terminal log and finalization receipt under `archive/reports/probes/` with byte-for-byte GitHub readback verification. It also checks root layout, unchanged j.txt and non-truncated recursive tree.

## Run

Use this immutable command in macOS Terminal:

    curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/aeffabcb4d41a18b0a09298ca7a48fc7f5fb978c/archive/source/tools/core_sdk_explorer/map_sparse_layout_tail_validation_cp55_runner.py -o /tmp/sp_cp55_runner.py && python3 /tmp/sp_cp55_runner.py

**Corrected runner is prepared, not yet rerun.** The first run's audit reached report assembly only after all 1,690 qword reads had produced valid records and after the 13,520-byte request-count gate passed. Thus the finite reads succeeded, but the formula pass counts were lost when `NameError: args is not defined` interrupted report construction. The corrected source passes the tag explicitly into `audit()`, adds a regression self-test for the report tag, and fixes the read-failure status key. The new runner is pinned to the corrected source. Its 11 self-tests and audit still require the user's next run. `FPropertyLayoutValidated=NO`; item 2 remains open; UFunction/item 3 is blocked.


## First invocation and correction — 2026-12-21

User run tag: 20261221_182856_52646. The previous runner downloaded and verified the old source, compiled both modules, and passed 10/10 old self-tests. The audit then raised NameError: name 'args' is not defined at report construction because audit() referenced the argparse namespace instead of receiving the tag as an argument.

This exception occurred after the bounded read loop. Control-flow evidence: the audit reached the report header only after it completed 1,690 source iterations, passed the exact space.read_requests == 1690 gate, passed the 13,520-byte requested-read gate, and passed the row-accounting assertion. Each row is appended to the validated-record list only after an OK 8-byte read. Therefore the first invocation completed 1,690/1,690 successful qword reads. The five formula results were calculated in memory but were not written to the report; their pass counts remain unknown and must be regenerated.

Archived first-run evidence:
- User output normalized transcription: archive/reports/probes/SilverPalace_Map_Sparse_Layout_CP55_Failed_Run_Chat_Receipt_20261221_182856_52646.txt.
- Runner diagnostic report (335 bytes; SHA-256 0d2d8c0315acce97859f3304549ca8206627688312763e1f3db1fd72df2b1048; blob 17a9798052b6afa34068e2a0d51e454c0c8ce76e): archive/reports/probes/SilverPalace_Map_Sparse_Layout_CP55_20261221_182856_52646.txt.
- Terminal log (5,446 bytes; SHA-256 8592bb0885f326841c81f50745057d81e1b5400b61920210336a0de5f91b7c44; blob f2bcfe6319a63694e5bedca6cc83722f1bc2e5ef): archive/reports/probes/SilverPalace_Map_Sparse_Layout_CP55_Terminal_20261221_182856_52646.txt.
- Finalization receipt (1,278 bytes; SHA-256 05d9ae2622a20b4bb9021ebac09529be9aa5811d069f8f0cb402fc56a3f41a89; blob 1a6ce9dd0152b8ee0aeb68c79cf39e94e6484a1c): archive/reports/probes/SilverPalace_Map_Sparse_Layout_CP55_Finalization_20261221_182856_52646.txt.

Correction details:
- audit(report_path, output_path, tag) now receives args.tag explicitly from main().
- The report tag formatter is covered by a new 11th self-test.
- The read-failure row-accounting check now recognizes SOURCE_QWORD_MAPPING_OR_READ_FAILED.
- Corrected source commit/blob: 1c9f4b18fd8e45cc3928fbdcb2376419e4df77ea / 2f9ae427fa92efdada17b89afa20d1a782465c84.
- Corrected runner commit/blob: aeffabcb4d41a18b0a09298ca7a48fc7f5fb978c / 29ce8bcfa48579355a3f5d34c02622833428f204.

Retry command:

    curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/aeffabcb4d41a18b0a09298ca7a48fc7f5fb978c/archive/source/tools/core_sdk_explorer/map_sparse_layout_tail_validation_cp55_runner.py -o /tmp/sp_cp55_runner.py && python3 /tmp/sp_cp55_runner.py

**Superseded by the successful CP55 run below.** The corrected runner passed compilation, 11/11 self-tests, the complete audit and automatic archival. The first attempt's report-assembly bug is resolved.


## CP55 completed — MapProperty FScriptMapLayout / embedded SetLayout / SparseArrayLayout validated

Successful user run tag: `20261221_183523_55349`.

Execution and input integrity:
- Corrected source commit/blob: `1c9f4b18fd8e45cc3928fbdcb2376419e4df77ea` / `2f9ae427fa92efdada17b89afa20d1a782465c84`; downloaded 15,176 bytes and exact Git blob verified.
- Runner commit/blob: `aeffabcb4d41a18b0a09298ca7a48fc7f5fb978c` / `29ce8bcfa48579355a3f5d34c02622833428f204`.
- Reader helper exact blob verified; CP54 input report exact blob, SHA-256 and 1,771,171-byte size verified.
- `py_compile` passed for both Python files; 11/11 self-tests passed; audit exit=0; runner exit=0; `CP55_STATUS=MAP_SPARSE_LAYOUT_TAIL_VALIDATED`; `CP55_CONSISTENCY_STATUS=PASS`.

Exact read and row results:
- 1,690/1,690 known MapProperty sources; exactly one qword at +0x90 per source; 13,520 bytes requested and returned.
- `CORE_READ_SUCCESSES=1690`, `CORE_READ_FAILURES=0`; source mapping FILE_BACKED=1,690; validated rows=1,690; failure rows=0.
- All five row-complete checks passed 1,690/1,690:
  1. `Alignment` is a power of two and at least 4.
  2. `HashNextIdOffset = Align(ValueOffset + Value ElementSize, Alignment)`.
  3. `HashIndexOffset = HashNextIdOffset + 4`.
  4. `SetLayout.Size = Align(HashNextIdOffset + 8, Alignment)`.
  5. `SparseArrayLayout.Size = SetLayout.Size`.

Captured-build distribution:
- `SparseArrayLayout.Alignment`: 4 = 418 rows; 8 = 1,211; 16 = 61.
- Padding from `ValueOffset + Value ElementSize` to `HashNextIdOffset`: 0 = 1,487; 2 = 24; 3 = 42; 4 = 122; 5 = 2; 6 = 3; 7 = 10. Every observed case matches the directly read alignment formula.

Combined with CP54's 336/336 SetProperty validation, this closes the captured-build numeric payload sequence for both SetProperty and MapProperty. For MapProperty, the validated sequence is:
- +0x70 / +0x78: exact CP37/CP38 nested-child relations, KeyProp / ValueProp candidates;
- +0x80.low: ValueOffset;
- +0x84: embedded SetLayout.HashNextIdOffset;
- +0x88.low: embedded SetLayout.HashIndexOffset;
- +0x8C: embedded SetLayout.Size;
- +0x90.low: embedded SparseArrayLayout.Alignment;
- +0x94: embedded SparseArrayLayout.Size, identical to SetLayout.Size on all 1,690 rows.

This is row-complete evidence for this captured Silver Palace build, correlated against the documented FScriptMapLayout / FScriptSetLayout / FScriptSparseArrayLayout members. Do not treat these offsets as universal across UE versions/builds.

Archived successful-run evidence (all Git blobs independently read back):
- Report: `archive/reports/probes/SilverPalace_Map_Sparse_Layout_CP55_20261221_183523_55349.txt`; 1,160,140 bytes; SHA-256 `f88e4dedddd07a5c6fce29c492e180e438382a3fb709da92495c1a2931450f14`; blob `cf0f8438550b18990e90561464b49603450bd3d6`.
- Terminal log: `archive/reports/probes/SilverPalace_Map_Sparse_Layout_CP55_Terminal_20261221_183523_55349.txt`; 5,107 bytes; SHA-256 `8a4d4072477e000864e39351974f3067d746be54860e054db9ce607b07961456`; blob `734572a25ff438be41fd45b40b3bb268710940bf`.
- Finalization receipt: `archive/reports/probes/SilverPalace_Map_Sparse_Layout_CP55_Finalization_20261221_183523_55349.txt`; 1,282 bytes; SHA-256 `209a506bee57690072633f9e37b39ce02d97b0a793dae73d1a93c29b0c3b928f`; blob `2caea7f768ef4467e7e913f4d9053b23e5322b05`.
- User-pasted terminal output normalized as a chat receipt: `archive/reports/probes/SilverPalace_Map_Sparse_Layout_CP55_Chat_Receipt_20261221_183523_55349.txt`; 8,122 characters; blob `af8fff17bede8cd7e7fa78b22d9b112f6bc8d8fd`.

Runner finalization invariants: root exactly `archive/` + `j.txt`; `j.txt` blob `764560bad2fc698e137162ce0f6295f567d1f178` unchanged; recursive tree had 493 entries and `truncated=false` at runner finalization. The separate chat receipt was committed after runner finalization and was independently read back.

**Scope boundary:** CP54/CP55 close the MapProperty/SetProperty numeric layout questions only. Roadmap item 2 remains OPEN; `FPropertyLayoutValidated=NO`. Remaining work includes the PropertyCollector size/bounds exception, StructProperty `ST_WaterfallSettings_Material_Sewage` 200/208 difference, generic +0x34/+0x38/+0x40/+0x44 semantics and other subclass payloads. Do not start UFunction/item 3 yet.
