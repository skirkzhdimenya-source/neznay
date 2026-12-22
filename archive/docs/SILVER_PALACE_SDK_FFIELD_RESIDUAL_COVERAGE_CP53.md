# Silver Palace FField/FProperty residual coverage audit — CP53

Status: **COMPLETE — `CP53_CONSISTENCY_STATUS=PASS` / `CP53_STATUS=OFFLINE_RESIDUAL_COVERAGE_COMPLETE`** (run `20261221_175803_41668`). Report and matching terminal log are archived; compile, self-tests, audit and archive all passed. This offline result does not accept the complete FProperty layout or authorize UFunction work.

## Purpose

Reconcile the exact typed-reference, nested-FField, scalar-candidate and owner-bound populations already materialized in CP37 and CP38. Reconstruct the PropertyCollector child chain from the saved CP37 rows. Produce a class/slot coverage matrix that distinguishes:

- exact canonical FField relations;
- exact UObject Registry references and target class families;
- exact nested child FFields and their parent Owner relation;
- nonzero raw qwords that lack a typed relation and therefore remain opaque data, not assumed pointers;
- scalar values whose roles remain unknown.

CP49–CP52 closures are referenced as prior evidence, not rerun.

## Inputs and provenance

The script accepts the default files below. It checks exact byte size and SHA-256, then verifies SQLite manifests, schema versions, provenance hashes and row counts. Both databases are opened with mode=ro and PRAGMA query_only=ON.

| Input | Default path | Bytes | SHA-256 |
|---|---|---:|---|
| CP37 Property Navigator | ~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite | 998,715,392 | 20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0 |
| CP38 Nested FFields | ~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite | 53,800,960 | 17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd |

The manifests must reconcile to CP37: 40,639 SDK types, 132,274 canonical fields, 234,149 typed references; and CP38: 10,784 nested FFields plus 10,784 nested relations. CP37's source CP32 hash is a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478; its CP37 sidecar provenance hash is separately pinned as 9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673. These are different artifacts and must not be interchanged.

## Audit checks

1. Reconcile all 234,149 CP37 typed references to the original source field, exact raw qword, candidate target metadata, target family, export status and validation status. The expected relation totals are 163,847 PROPERTY_LINK_CANDIDATE, 59,518 REGISTRY_TYPE_REFERENCE, and 10,784 NESTED_FFIELD_CHILD.
2. Rebuild the expected per-class/per-slot populations, including null and non-null link and registry slots. A file-backed raw word without a typed relation is not upgraded to a pointer.
3. Reconcile every CP38 nested parent/slot/child row. Verify the raw parent qword, exact child row, child class/name, Owner tag 0, parent Owner pointer, relation status and exact Map name-rule exception counts.
4. Reconstruct PropertyCollector (0x79136B9D0) from ChildProperties.head by following its saved CP37 Next links. Verify a cycle-free NULL-terminated chain of exactly 30 fields and set equality against all fields owned by that ScriptStruct. Preserve all rows and typed references.
5. Produce canonical and nested scalar matrices for +0x30, +0x34, +0x38, +0x40, +0x44. Verify the zero-only +0x34 and +0x40 populations without assigning semantics.
6. Enumerate nonzero raw qwords with no typed-reference role separately. They remain opaque candidates, not pointers.
7. Recompute the owner-size bounds profile and retain the PropertyCollector exception.

## Expected invariant profile

- CP37 typed references: 234,149; exact totals by the three relation kinds above.
- CP38 nested child relations: 10,784; all nested field addresses reconciled.
- PropertyCollector: 30 children; classes = 23 StructProperty, 2 EnumProperty, 1 BoolProperty, 2 ObjectProperty, 1 IntProperty, 1 StrProperty. Saved child chain is expected to be NULL-terminated; all names are None, all candidate offsets are zero, maximum candidate end is 96 while the owner PropertiesSize candidate is 1. Its 27 typed references are 25 at +0x70 and 2 at +0x78.
- Owner-size candidate profile inherited from CP47: 12,845 PASS, 1 FAIL (PropertyCollector), 19,880 NO_SIZE.
- +0x34 and +0x40 remain unknown even if all rows are zero.
- +0x38 remains raw flags; no CPF names or bit meanings are promoted.
- +0x44 remains an Offset_Internal candidate.
- No semantic member names are inferred from offsets or analogies.
- A mismatch causes CP53_CONSISTENCY_STATUS=FAIL, writes the diagnostic report, returns a nonzero audit/runner status, and still attempts to archive report and terminal log. CP53_STATUS=OFFLINE_RESIDUAL_COVERAGE_COMPLETE is emitted only if every pinned reconciliation check passes.

## Explicit prior closures not repeated

- CP49: BoolProperty descriptor grouping (20,576 descriptors, 18,230 owner+offset groups, 653 multi-field groups, no mask overlap); exact member names remain unresolved. The 12 StructProperty target child extents were consistent; ST_WaterfallSettings_Material_Sewage remains 200 target bytes vs a 208 ElementSize candidate.
- CP51: EnumProperty +0x70 references its owned child FField named UnderlyingType, 5,263/5,263 canonical+nested rows, Owner exact and Next NULL.
- CP52: nested EnumProperty +0x78 and 45 non-null nested ByteProperty +0x70 references are exact UObject Registry Enum identities; all 94 nested ByteProperty NULL cases are retained.

## Access and non-goals

CP53 reads only the existing CP37 and CP38 SQLite indexes. It does not open or read ~/sp.multikey.core, perform a memory scan, access a live process, use IDA, or write game memory. It does not modify either SQLite input. It does not decide the meaning of raw flag bits, infer generic Unreal C++ field names, validate all subclass payload semantics, or mark FPropertyLayoutValidated=YES.

## Immutable source modules

All three modules are pinned to source commit 2fc52e4d643bb629668cc76753355499ef83d3fb:

| File | Git blob |
|---|---|
| archive/source/tools/core_sdk_explorer/ffield_residual_coverage_audit_cp53_schema.py | db7ee31c48ec6a411f41c7195a20e0abfd8f1882 |
| archive/source/tools/core_sdk_explorer/ffield_residual_coverage_audit_cp53_checks.py | f57faa2a907d365414f8512784c4969ce85b034f |
| archive/source/tools/core_sdk_explorer/ffield_residual_coverage_audit_cp53.py | cd1e5e9582e73bec3e6a2a458ea4df9a32945813 |

Runner: archive/source/tools/core_sdk_explorer/ffield_residual_coverage_audit_cp53_runner.py, commit 7576b4635575f5c7b42e3389c772a57d48500bd6, Git blob b63d0c8651a010399e59bbdca256d2a1a921fc89.

## Run

Use this one immutable command in macOS Terminal:

    curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/7576b4635575f5c7b42e3389c772a57d48500bd6/archive/source/tools/core_sdk_explorer/ffield_residual_coverage_audit_cp53_runner.py -o /tmp/sp_cp53_runner.py && python3 /tmp/sp_cp53_runner.py

The runner authenticates through the existing gh CLI session; downloads the three immutable source modules; verifies all Git blob IDs; runs py_compile and 10 self-tests; executes the audit; then archives the full report, terminal log and finalization receipt in archive/reports/probes/. For each upload it verifies Git blob SHA and byte-for-byte readback. It checks that repository root is exactly archive/ plus j.txt, that j.txt remains at blob 764560bad2fc698e137162ce0f6295f567d1f178, and that the recursive tree is not truncated.

**Prepared only.** The assistant has syntax-checked the authored local modules and run the 10 self-tests in its own environment, but has not run the audit against the user's Mac SQLite files. FPropertyLayoutValidated=NO; UFunction/item 3 remains blocked.


## Actual user run — CP53 COMPLETE (2026-12-21)

Run tag: `20261221_175803_41668`. The user executed the immutable runner on macOS.

- CP53 source commit: `2fc52e4d643bb629668cc76753355499ef83d3fb`; module blobs: schema `db7ee31c48ec6a411f41c7195a20e0abfd8f1882`, checks `f57faa2a907d365414f8512784c4969ce85b034f`, audit `cd1e5e9582e73bec3e6a2a458ea4df9a32945813`.
- Runner commit/blob: `7576b4635575f5c7b42e3389c772a57d48500bd6` / `b63d0c8651a010399e59bbdca256d2a1a921fc89`.
- All 3 modules downloaded with exact blobs; py_compile PASS; 10/10 self-tests PASS; audit exit=0; runner exit=0; `CP53_CONSISTENCY_STATUS=PASS`; `CP53_STATUS=OFFLINE_RESIDUAL_COVERAGE_COMPLETE`; archive status SUCCESS.
- CP37/CP38 manifest and hash checks passed. Scope remained SQLite read-only/query-only: `CORE_READS=0`, no live process, IDA, game writes or new core capture.
- 132,274 canonical fields, 234,149 typed references, 10,784 nested fields and 10,784 nested relations. Typed-reference mismatches=0; expected-slot relation mismatches=0; nested relation mismatches=0.
- Relation totals: 163,847 property-link candidates; 59,518 UObject registry type references; 10,784 nested FField child relations.
- PropertyCollector at `0x79136B9D0`: complete NULL-terminated ChildProperties chain of 30/30; owner tag1 and exact Owner match 30/30; zero owner mismatches. Classes: 23 StructProperty, 2 EnumProperty, 1 BoolProperty, 2 ObjectProperty, 1 IntProperty, 1 StrProperty. All names None; all Offset_Internal candidates zero; max candidate field end=96; PropertiesSize candidate=1. It contains 27 exact UObject typed references (25 at +0x70, 2 at +0x78). This is a confirmed metadata/size-bound exception, not evidence that the chain is corrupt.
- Owner size bounds: PASS=12,845; FAIL=1 (PropertyCollector only); NO_SIZE=19,880. NO_SIZE means no usable owner PropertiesSize candidate, not a proven bounds violation.
- +0x34 and +0x40 were zero across all 132,274 canonical and 10,784 nested rows for each slot; meanings remain unknown. +0x38 remains raw 64-bit flags candidate; no CPF names/bit meanings promoted. +0x44 remains an Offset_Internal candidate.
- CP38 Map nested name-rule counts remain +0x70 1,683 matches and +0x78 7 matches; exact relation/Owner identity checks pass. Preserve those name-rule results without assigning member names.
- CP49 BoolProperty descriptor grouping, CP49 StructProperty extent audit, CP51 EnumProperty UnderlyingType and CP52 nested UEnum identity are prior closures, not re-executed by CP53.
- Residual candidates include opaque nonzero slots without typed relation, notably MapProperty +0x80 (1,690 rows / 131 unique values) and +0x88 (1,690 / 99), SetProperty +0x78 (336 / 15), +0x80 (336 / 19), +0x88 (336 / 15), and FieldPathProperty +0x70 (12 rows / 3 unique values). The report explicitly treats these as opaque raw qwords, not assumed pointers.
- `FPropertyLayoutValidated=NO`; item 2 remains open; UFunction/item 3 is blocked.

Archived report: `archive/reports/probes/SilverPalace_FField_Residual_Coverage_CP53_20261221_175803_41668.txt` (285,562 bytes; SHA-256 `b04260d3a18b930a31427d9ea25fbd5f163b7f81844d0808fe2f8a0d6a880b84`; blob `3eeaafb53a2992cd1680b2ee55df31660992dc1f`).
Terminal log: `archive/reports/probes/SilverPalace_FField_Residual_Coverage_CP53_Terminal_20261221_175803_41668.txt` (5,170 bytes; SHA-256 `5fde40c97e059bf769894c997f89d0f17ba5909d8cce62ff0b30106784f1a5a3`; blob `2ad9001e03561163419054a5553ee4fbaa66ee21`).
Finalization receipt: `archive/reports/probes/SilverPalace_FField_Residual_Coverage_CP53_Finalization_20261221_175803_41668.txt` (blob `187976a50b16671ba7269d2e5febc943c6ebd0f3`).
Normalized user terminal receipt: `archive/reports/probes/SilverPalace_FField_Residual_Coverage_CP53_Chat_Receipt_20261221_175803_41668.txt` (blob `1d972653909bbf67195f13bf5dec4ca883efca0e`).
All four runner-generated evidence artifacts had successful byte/Git readback in the runner; the chat receipt was separately read back after commit. Repo root remained exactly `archive/` + `j.txt`; j.txt blob unchanged; recursive tree not truncated.
