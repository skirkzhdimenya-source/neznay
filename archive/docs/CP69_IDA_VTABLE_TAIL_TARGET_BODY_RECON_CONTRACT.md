# CP69 vtable-tail `+0x1A0…+0x1F8` function-body analysis — input contract

Date: 2026-12-22
Status: **saved producer data and exact target matrix reconciled before implementation**.

## Objective and limits

Use the already archived CP69 tail report to inspect the previously unanalysed IDA function targets referenced by observed qwords at vtable byte offsets `+0x1A0` through `+0x1F8`. The target is to find any function-body evidence that can distinguish a concrete `FField/FProperty` object-size query from unrelated payload-width, boolean, conversion, or property-operation methods.

This is a bounded analysis of the existing IDA database. It does not establish full vtable extents: the producer stopped at a 0x200-byte observation cap or a next-known-vtable boundary. No conclusion may be drawn about offsets beyond the last observed qword. No semantic method name may be assigned from byte offset, return value, or class name alone.

No SQLite, core, live process, debugger, Frida, live-memory read, game-memory write, IDB rename/comment/patch/type/structure change.

## Exact producer and saved input

- Raw report: `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Tail_CP69_20261222_184307.txt`
- Git blob: `5ba5ea712e400559df1749d8cb10bc2e63b219c5`; 742,771 bytes; 3,987 lines.
- Producer source: `archive/source/tools/core_sdk_explorer/ffield_getfieldsize_cp69_vtable_tail_recon_probe.py`
- Producer commit/blob: `84952f32dbe9b095affc316f08b76c22a11615e2` / `9120e20a78b4ad5baefbed6f43871e795bcc343c`.
- Producer reads qwords inside loaded `__const` windows from 40 known address points, clips each window at the next known vtable or `+0x200`, and records raw qword, target segment, function record and DataRefsFrom. These are observation windows, not asserted table lengths.

## Exact derived matrix

The normalized projection is committed at:
- `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Tail_CP69_20261222_184307_Analysis_Matrix.json`
- Git blob: `0827803dfaf9aa40483a2baeff5c963c7820accd`.

The JSON is a lossless row-level projection for all observed qwords at offsets `>=0x1A0`. It preserves each source class, vtable address point, qword offset/storage address/raw value, producer classification, target segment and exact function start/end/name where present. It also retains each source window's observation end and stop reason. It is derived from the exact raw report; it is not a new binary scan.

Reconciled counts:
- 40 vtable windows; 431 observed qword rows from offsets `+0x1A0…+0x1F8`.
- 310 rows classified `TARGET_HAS_FUNCTION`; 121 other rows: 72 `NON_TEXT_TARGET`, 34 `NULL_QWORD`, 15 `TARGET_NO_SEGMENT`.
- 206 unique function-target addresses and 206 distinct function ranges.
- 9 exact target addresses/ranges already occur in the prior 660-target common-span body report; 197 function bodies are new to this analysis.
- The prior common-span report remains the source for those 9 already inspected functions; do not treat them as new.
- Window stop reasons remain exactly as recorded by producer. No missing row is treated as NULL or as proof of end-of-table.

Per-offset row populations (function / non-function status details are in the JSON matrix):

| Offset | Rows | Function target addresses |
|---:|---:|---:|
| 0x1A0 | 40 | 18 |
| 0x1A8 | 40 | 14 |
| 0x1B0 | 36 | 14 |
| 0x1B8 | 36 | 22 |
| 0x1C0 | 36 | 21 |
| 0x1C8 | 36 | 19 |
| 0x1D0 | 36 | 16 |
| 0x1D8 | 36 | 18 |
| 0x1E0 | 35 | 15 |
| 0x1E8 | 34 | 14 |
| 0x1F0 | 33 | 19 |
| 0x1F8 | 33 | 16 |

## Consumer contract

The IDA script must:
1. Validate image base `0x100000000`.
2. Re-read all 431 recorded qword storage addresses for the 40 source tables and require exact raw-value equality; preserve null, non-text and unmapped-target states separately.
3. For each of the 310 function rows, confirm the pointer resolves to `__text`, an IDA function, and the exact saved function start/end/name. Abort before any body scan on any discrepancy.
4. Require the exact 206 unique function targets and distinct ranges, and validate the 9 targets previously seen in the 660-body report.
5. Inspect only the 197 new function bodies, once each, using their exact IDA function ranges. Record full decoded disassembly, decoded-item counts, decode failures, truncation, immediate W0/X0 writes, return/call/load/store/branch counts and Hex-Rays pseudocode/status.
6. Keep immediate-return shapes as candidates only. Do not equate any return constant with `GetFieldSize` until its semantics are established across classes and independently checked against concrete field members/allocation path.
7. Keep the known `+0x160` payload/value-width family separate. Keep `+0xD8/+0xE8` closed for GetFieldSize; `+0xE8` has already been identified as `FProperty::ExportText_Internal`.
8. Use a bounded instruction cap with explicit incomplete status. Do not mutate the IDB.
9. Write an exclusive report to `/tmp` and copy complete report text to Clipboard. No automatic GitHub upload is implied.

## Acceptance and unknowns

- Exact 431 qword matrix validated; 310 function rows; 206 unique targets; 197 new bodies inspected.
- Exact function ranges and names match saved producer records.
- Every body has explicit complete/incomplete and Hex-Rays status; no silent truncation/decode failure.
- No IDB mutation or external process/core/SQLite/live-memory access.
- Output states `GETFIELDSIZE_IDENTIFIED=NO` unless independent evidence proves it; `FPropertyLayoutValidated=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED.

Still unknown after this scan may include: actual target-build `FField::GetFieldSize()` slot, whether it lies beyond the 0x200 observation cap, and actual concrete class allocation sizes. If no suitable candidate is found in this bounded saved window, stop expanding vtable scans speculatively and trace the real `FFieldClass` / allocation / GetFieldSize call path in the existing IDA database.


## 7. Current implementation status — source committed, handoff not authorized (2026-12-22)

Implementation source:
- `archive/source/tools/core_sdk_explorer/ffield_getfieldsize_cp69_vtable_tail_target_body_probe.py`
- Commit: `0d1fa5b832a729263b8de0ff3ba7ff399627ae81`
- Git blob: `31a4eac5319eb853ccaabf551c6d05b4499113ae`

The source embeds the 431-row tail matrix provenance and reads the normalized JSON matrix from:
`/tmp/SilverPalace_FProperty_GetFieldSize_VTable_Tail_CP69_Analysis_Matrix.json`.
It revalidates the 431 qwords and classifications, checks all 310 function targets and exact function start/end/name records, skips the 9 targets already in the previous common-span report, and is intended to inspect the remaining 197 unique bodies.

Additional hardening before handoff:
- All 310 saved function qwords are confirmed to be in the `__text` segment.
- All 310 raw function pointer values equal their saved IDA function start EAs (zero interior-function pointers).
- The consumer now rejects any live function pointer not in `__text`.
- The `functions[]` records do not duplicate qword occurrence counts; the consumer derives per-target counts from the exact 431 `rows[]` records, then checks the live IDA readback count for each target against that derived count.

**Validation status: syntax + matrix unit tests + mock end-to-end passed; real IDA integration pending.** A data-contract defect was found during exact-matrix preflight and corrected in the source: all 206 `functions[]` records lack a `rows` property, so the former consumer check would reject the genuine matrix before IDA access. The corrected consumer derives the expected per-target occurrence count from `rows[]` and compares it with the live qword readback aggregation.

The corrected immutable source and exact pinned matrix passed on a standard public GitHub-hosted Ubuntu runner:
- Source blob: `629d4fb677157bfd63702982de535976a42728b4`; matrix blob: `0827803dfaf9aa40483a2baeff5c963c7820accd`.
- `python3 -m py_compile` passed under Python 3.14.4.
- All seven embedded matrix self-tests passed against the committed JSON.
- Mock live inventory passed for 431 qwords, 310 function rows and 206 unique function targets.
- Negative tests passed for qword mismatch, non-text classification mismatch, non-`__text` function target, and function-boundary mismatch.
- Body/decompiler tests passed for complete decode, decode failure, instruction truncation, Hex-Rays unavailable/error/truncation and `FuncItems` failure.
- The complete mocked `run()` path passed: 197/197 new bodies inspected, 197/197 decodes complete, 197/197 pseudocode results available; final status `READ_ONLY_STATIC_COMPLETE`.
- Successful run: `51238048910` (`https://github.com/skirkzhdimenya-source/neznay/actions/runs/51238048910`). The temporary workflow was removed after the run; repository root invariants were restored.

**Handoff is now authorized for real IDA integration.** This mock harness is not a substitute for the user's existing IDA database: the real run must still verify image base, all 431 qwords, 310 function pointers, exact IDA boundaries/names, and the 197 actual function bodies. The script remains read-only and must not modify the IDB. Do not claim real IDA integration until the resulting IDA report is reviewed. Keep all roadmap gates unchanged: `GETFIELDSIZE_IDENTIFIED=NO` unless independent evidence proves it; `FPropertyLayoutValidated=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED.

The matrix and source remain committed for reproducibility, not as authorization to run. Stage 2 OPEN; `FPropertyLayoutValidated=NO`; Stage 3/UFunction BLOCKED.


## 8. Real IDA integration result — tail target-body scan complete (2026-12-23)

The real IDA run has now been reviewed. The raw report is archived at `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Tail_TargetBodies_CP69_20261223_043220.txt` (blob `e9c0dfc11efe30167ff39cd3a4e6bfb05fec440f`); findings summary: `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Tail_TargetBodies_CP69_20261223_Findings_Summary.txt`.

- Exact image base and matrix validated: 40 windows, 431 qword rows, 310 function-pointer rows, 206 unique targets.
- 197 new function bodies inspected; 197/197 decoded completely; zero decode failures or FuncItems errors.
- Hex-Rays 197/197 OK; no truncation, pseudocode gaps, errors or unavailable results.
- `IDB_MODIFIED=NO`; no IDB rename/comment/patch/type/structure change and no live process/core/SQLite/debugger access.

Semantic cross-check against the official Unreal Engine 5.5 `FNumericProperty` API:
- `+0x1A0` matches `IsFloatingPoint()` (true for Float/Double, false for integral numeric property classes).
- `+0x1A8` matches `IsInteger()` (inverse result pattern).
- `+0x1B0` matches `GetIntPropertyEnum()`: non-Byte numeric classes return null; ByteProperty returns its qword member at `this + 0x70`.
- API: https://dev.epicgames.com/documentation/en-us/unreal-engine/API/Runtime/CoreUObject/UObject/FNumericProperty?application_version=5.5

These semantic names are recorded as high-confidence API-equivalence identifications; no IDA names were changed. None of these methods is `GetFieldSize`.

**The bounded +0x1A0..+0x1F8 body inspection is complete and did not identify GetFieldSize or a concrete FProperty allocation size.** The +0x160 numeric payload/value-width family remains a separate concept.

Next: stop expanding this tail scan and trace the actual `FField::GetFieldSize` / concrete size path through FFieldClass construction/registration and allocation behavior in the existing static IDA database. Keep all roadmap gates unchanged: `GETFIELDSIZE_IDENTIFIED=NO`; `FPropertyLayoutValidated=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED.
