# CP69 IDA vtable-tail reconnaissance — input contract

Date: 2026-12-22
Status: contract established before implementation; actual tail extent remains UNKNOWN.

## Objective and strict scope

Read a bounded raw qword window after each of the 40 existing FField vtable address points in the existing SilverPalaceClient IDA database. Record exact addresses, raw qword values, segment classification, IDA function-record presence, and data references from each slot location. The output is reconnaissance only: do not infer table extent from an arbitrary cap, do not call any slot a method, and do not assign GetFieldSize.

Reads are limited to the active IDA database's loaded bytes inside the corresponding vtable's current segment. A per-table observation cap of 0x200 bytes and the next known vtable address are hard bounds, not asserted table lengths. An unreadable qword, unmapped pointer, non-code target, NULL value, next-known-vtable boundary, and cap reached must be reported as distinct states; never substitute zero for unreadable bytes.

No CP37/CP38 SQLite access, core access, process attach, debugger, live-memory access, game-memory write, IDB rename/comment/patch/type mutation, or semantic promotion.

## Provenance of the 40-row input inventory

1. CP69 read-only SQLite inventory report:
   - Path: `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Recon_CP69_20261222_171315_19005.txt`
   - Blob: `0a0421f7c5f6f00abf53602a5b66517cc3e003c2`
   - Actual rows: 40 class/vtable/descriptor triples; CP37 total 132,274 and CP38 total 10,784.
   - The report stores both runtime vtable pointers and candidate IDA EAs. The slide is 0x4D0000; the IDA candidate values are already recorded and must not be re-derived or reinterpreted in this tail-only probe.
2. First IDA static inventory source:
   - Path: `archive/source/tools/core_sdk_explorer/ffield_getfieldsize_cp69_ida_vtable_static_probe.py`
   - Commit/blob: `070df13376db39ab1d0d88111a0edb791c3c658d` / `b0fa1e54a856bacb05fb248c580cdeacef1d28ea`
   - Its embedded 40-row inventory is the exact source for the address points and class labels.
3. Actual user-run IDA result, captured in:
   - `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_IDA_VTable_CP69_20261222_Findings_Summary.txt`
   - Previous blob: `9d2519dea9167807ca5ce62589bcaa4283633a30`
   - Confirmed 40/40 vtables are readable in `__const`; the first four values in each are aligned code pointers in `__text`; actual image base is `0x100000000`. This does NOT establish any vtable's complete extent.
4. Actual slot-body follow-up:
   - Path: `archive/source/tools/core_sdk_explorer/ffield_getfieldsize_cp69_slot2_targets_probe.py`
   - Commit/blob: `ab6cae1eca74c788cc73337dbe9d64f121f44469` / `6defe4b61039f02b217dfe2ea230206c75834c73`
   - Its successful user-run output confirms the slot-2/slot-3 target bodies, but does not contain additional vtable tail entries.

## Input contract consumed by the new reconnaissance

The script embeds only the 40 (class label, IDA vtable address) pairs from the exact committed inventory source above. It reads:
- `ida_nalt.get_imagebase()`, which must equal `0x100000000`;
- `idc.get_segm_start/end/name` to validate the vtable address and the read bound;
- `ida_bytes.is_loaded/get_bytes` for each exact 8-byte qword;
- `ida_funcs.get_func` to report whether an executable target has a function record;
- `idautils.DataRefsFrom` to report existing data references from the qword's storage address.

No external schema, guessed Unreal offsets, SQLite JSON, or synthetic vtable data is consumed. The output must preserve raw addresses and explicit UNKNOWN/UNREADABLE statuses.

## Unknowns intentionally left open

- Exact byte extent and entry count of each vtable.
- Whether every consecutive code pointer after the first four belongs to that vtable rather than adjacent data.
- Any semantic role for entries beyond the first four.
- The location and body of `FField::GetFieldSize()` in the target binary.
- Concrete FField/FProperty allocation sizes and allocation-boundary membership for the 924 CP70 residual values.

## Acceptance criteria

- The exact 40-row matrix is validated against 31 expected class names and 40 unique vtable addresses.
- All qword reads are checked against loaded bytes and segment bounds; cap and next-table bounds are explicit.
- Report distinguishes raw qword, target segment, function-record presence, datarefs and every stop reason.
- No method names or sizes are inferred.
- The actual IDA run must report unchanged IDB and no core/live-process/debugger/game-memory access.


## Prepared read-only implementation

Source:
- `archive/source/tools/core_sdk_explorer/ffield_getfieldsize_cp69_vtable_tail_recon_probe.py`
- Commit: `84952f32dbe9b095affc316f08b76c22a11615e2`
- Git blob: `9120e20a78b4ad5baefbed6f43871e795bcc343c`

Pre-delivery checks performed on the exact downloaded-equivalent source:
- Local `git hash-object` equals the committed/read-back blob SHA.
- `python3 -m py_compile`: PASS.
- Five helper/inventory self-test cases: PASS.
- Exact inventory accepted: 40 distinct vtable addresses, 31 class names.
- Real IDA API integration: NOT RUN; it must not be represented as tested here.

The probe writes an exclusive /tmp report and copies the terminal output to the clipboard. It uses no SQLite input and does not mutate IDB.


## Address-spacing sanity check

A local AST read of the exact committed 40-row address matrix found 40 unique addresses and a minimum gap of `0x1B0` between adjacent known vtable address points. Every next-known-vtable bound therefore leaves at least `0x20` bytes for the four already observed qwords. This is only an address-spacing check; it does not establish any table's actual length.
