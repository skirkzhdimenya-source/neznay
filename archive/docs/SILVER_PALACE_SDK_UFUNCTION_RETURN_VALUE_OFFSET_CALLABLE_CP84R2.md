# Silver Palace Core SDK Explorer — callable UFunction ReturnValueOffset validation CP84R2

Status: prepared and locally self-tested; **actual-input Mac integration run pending**.

## Purpose

CP84R2 closes the remaining Stage 3 ReturnValueOffset question on the callable-only UFunction population. It reuses the already completed CP84 exact 53,057-row CP39-to-CP80 direct-child join and CP84R1 proof that five exceptional rows are UFunction class-default objects. It recomputes the property semantics using the exact CP42 helper predicate.

## Immutable source and local entrypoint

- Source: `archive/source/tools/core_sdk_explorer/ufunction_return_value_offset_callable_validation_cp84r2.py.gz`
- Source Git blob: `b2f9d8dae853f59226f4cbbdf69dcd968a45027a`
- Gzip: 11,988 bytes; SHA-256 `8ce1408cf5ecd1983bb435a140aa0f8ab7333aa62feb0cb7620d0335ba7d2758`.
- Expanded Python: 49,052 bytes; SHA-256 `8c0966baedcc04059baefb299d7becfd2f40194fbcc7c9cf0ad4feac3fce6c7b`.
- Built-in self-test: **19/19 PASS**. `--self-test` is a standalone mode and exits without opening project inputs.
- Python syntax compilation: PASS.

The script uses only the Python standard library. The normal invocation runs its self-test first and then validates the real local inputs.

## Exact inputs

| Input | Required local file | Identity |
|---|---|---|
| CP80 | `~/SilverPalace_SDK_FField_Layout_Model_CP80_20261223_124229_60625.sqlite` | 257,830,912 bytes; SHA-256 `292fdf60b64be0f7998992ac9139986e00a29309974af5e9cdaad327d93cd97e` |
| CP32 | `~/SilverPalace_Core_SDK_Archive/archive/data/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz` | 15,191,073 bytes; SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478` |
| CP39 | `~/SilverPalace_Core_SDK_Archive/archive/data/SilverPalace_SDK_UFunction_Header_Survey_CP39_20261221_103305.jsonl.gz` | 3,129,643 bytes; SHA-256 `bb2348f0571d318fcea8a740965bd8e207fe670b4b29a5dae1a9e1deee061987` |

The user's CP84R2 input-contract reconnaissance confirmed all three sizes and hashes before and after read. CP80 is SQLite read-only with `mode=ro` and `PRAGMA query_only=ON`.

CP80 `ffield_layout` contains 143,058 rows: 132,274 `CANONICAL` and 10,784 `NESTED`. Only `CANONICAL` rows participate in direct FField/property matching and in per-owner SuperStruct field lookup. The CP32/CP39 record counts and manifest schema/hash links are pinned and checked.

## Runtime semantics

CP42's inspected helper `sub_10129CFCC` accepts a property as a return parameter only when **both** bits are present:

- `CPF_Parm = 0x80`
- `CPF_ReturnParm = 0x400`
- Exact predicate: `(PropertyFlags & 0x480) == 0x480`

The historical CP41 bit-10-only grouping is retained as a reconciliation baseline, not used as the complete runtime predicate.

For each canonical UFunction, CP84R2:
1. Reads raw UFunction header bytes from CP39 and obtains U16 `+0xB8`.
2. Cross-checks the raw header prefix with the corresponding CP32 raw UObject header.
3. Classifies CDOs from CP32 raw `ObjectFlags` U32 at `+0x08`, using `RF_ClassDefaultObject=0x10`. The five CP84R1-confirmed CDOs are excluded from callable rows; they remain in the object catalog.
4. Joins every CP39 direct child-field record to exactly one CP80 `CANONICAL` FField by address and checks owner/name/class/ElementSize/PropertyFlags/FField flags/offset/order and per-function counts. The expected join is 53,057 rows, zero mismatches.
5. Tests direct children with the exact `0x480` predicate. If no qualifying direct return field exists, traverses CP32 `SuperStruct` nearest-first and tests each ancestor's CP80 canonical direct fields with the same predicate.
6. Accepts a return case only when exactly one qualifying field is identified and its CP80 `offset_0x44_raw_candidate` equals raw UFunction `+0xB8`.
7. Accepts a no-return case only when no qualifying return field exists anywhere in the complete resolved SuperStruct chain and raw `+0xB8 == 0xFFFF`.
8. Keeps multiple qualifying fields, offset mismatch, unresolved/cyclic ancestry, incomplete chains, and non-sentinel/no-return cases as review-required. It never forces a pass by dropping a row.

Expected population gates:
- 23,141 UFunction headers total.
- 23,088 canonical UFunction type rows and 53 aliases.
- Five raw-header CDOs excluded by `ObjectFlags & 0x10`.
- 23,083 callable canonical functions must receive exactly one terminal classification.
- Existing CP84 direct-child population: 53,057 exact matches.

## Pass rule

`RETURN_VALUE_OFFSET_VALIDATED=YES` is emitted only if:
- exact pinned input identities and schema/population checks pass;
- all 53,057 direct-child joins are one-to-one and exact;
- callable count is exactly 23,083, CDO count is exactly five, alias count is 53;
- each callable has either one unique qualifying return field whose offset equals raw `+0xB8`, or no qualifying return field anywhere in its complete chain with raw `+0xB8=0xFFFF`;
- the source inputs retain their original SHA-256 after processing.

Any mismatch leaves `RETURN_VALUE_OFFSET_VALIDATED=NO` and `CP84R2_STATUS=REVIEW_REQUIRED`, with bounded examples in the report.

## Outputs and safety

The script writes one callable-row CSV and one summary report under the canonical local archive:
- `archive/data/SilverPalace_UFunction_ReturnValueOffset_Callable_CP84R2_<run-tag>.csv`
- `archive/reports/probes/SilverPalace_UFunction_ReturnValueOffset_Callable_CP84R2_<run-tag>.txt`

It archives each exact output to GitHub `main` using the user's existing `gh` authentication, then verifies Git blob SHA and byte-identical raw readback. A failed archival/readback gate is reported as an error; it is not represented as a successful archive.

No core read, IDA open or modification, debugger/process attach, live-process read, game write, CP80 SQLite write, or input rewrite is performed. CP37/CP38 databases are not opened. No UFunction semantic overlay or SDK export is written by this probe.

## Required execution

Download the immutable gzip source from its commit-pinned raw URL; verify gzip bytes, SHA-256 and Git blob; decompress; verify expanded source bytes/SHA-256; run `python3 -m py_compile`; run `python3 <source> --self-test`; then run `python3 <source>` against the three exact local inputs.

After inspecting the actual report and terminal output, update the worklog. CP84's historical status remains `COMPLETE_REVIEW_REQUIRED`; CP84R1's CDO proof remains separate. CP84R2 alone does not close other outstanding Stage 3 questions or authorize Stage 4 or IDA renames.
