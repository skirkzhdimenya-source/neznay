# UFunction input-contract reconnaissance — CP83

Date: 2026-12-23  
Stage: 3 — UFunction  
Status: **CONTRACT RECON SCRIPT READY; REAL-INPUT SCOUT NOT YET RUN**

## Purpose and boundary

CP83 is the mandatory read-only reconnaissance step before implementing the Stage 3 UFunction consumer. It establishes the exact contracts of the already-saved CP39 UFunction sidecar and the user's already-existing CP80 FField/FProperty SQLite model.

CP83 does not perform UFunction semantic analysis. In particular, it does not calculate or promote `NumParms`, `ParmsSize`, `ReturnValueOffset`, `FunctionFlags`, `UFunction::Func`, or any dispatch classification. It does not resolve the five previously recorded `+0xB8` non-sentinel/no-direct-return cases. It does not read the core, attach to the game, use a debugger/Frida/IDA, or write to SQLite. `GETFIELDSIZE_IDENTIFIED=NO` remains a separate question.

## Pinned input producers and artifacts

| Input | Exact producer | Immutable producer source | Input artifact |
|---|---|---|---|
| CP80 FField/FProperty model | `archive/source/tools/core_sdk_explorer/fproperty_layout_integration_cp80.py` | commit `aca094d58f893e9eef9649e9edc57340ab733fdf`; blob `c327a3320b54a2dbd5cde24c541573eda5a2cc47` | Local `~/SilverPalace_SDK_FField_Layout_Model_CP80_20261223_124229_60625.sqlite`; 257,830,912 bytes; SHA-256 `292fdf60b64be0f7998992ac9139986e00a29309974af5e9cdaad327d93cd97e` |
| CP39 UFunction survey | `archive/source/tools/core_sdk_explorer/reflection_catalog_ufunction_header_parameter_survey_cp39.py` | commit `ed2461b07306cdefb7b067458ac12e9cd0027b37`; blob `d602f2c9d4dc0067b30ff53117270535b4f7c079` | `archive/data/SilverPalace_SDK_UFunction_Header_Survey_CP39_20261221_103305.jsonl.gz`; commit `c141113867f0dd86e68043ec19f035d538dd835e`; 3,129,643 bytes; SHA-256 `bb2348f0571d318fcea8a740965bd8e207fe670b4b29a5dae1a9e1deee061987`; blob `f0c7e3624f91a6c9765b9d6f9ce0908acbe33ce5` |

CP37/CP38 source SQLite files remain local and are not CP83 inputs. The CP80 SQLite is also kept local and is never uploaded by CP83.

## CP80 producer contract to be checked against the real SQLite

CP80 schema version: `silver-palace-core-sdk-ffield-layout/1`. Expected tables and saved populations:

| Table | Rows | Purpose / relevant columns |
|---|---:|---|
| `layout_manifest` | 1 | Schema version, source fingerprints, counts, layout/semantic status |
| `property_class_layout` | 31 | Property class, ConstructFn allocation size and evidence |
| `ffield_layout` | 143,058 | Unified canonical and nested FFields; address, class, owner, raw flags, ElementSize candidate, Offset_Internal candidate, allocation size, raw header/payload and capture status |
| `property_reference` | 234,149 | Source field, slot, target, owner relation, validation/raw-target statuses, `evidence_basis_json` |
| `nested_relation` | 10,784 | Parent/slot/nested field identity and validation status |
| `member_semantics` | 23 | Explicitly recorded member evidence and unknowns |
| `residual_extent_audit` | 18 | Residual values outside concrete allocation extents |

The scout compares the real `PRAGMA table_info` against the exact CP80 `CREATE TABLE` declarations, including declared types, column order, primary-key positions, `NOT NULL` columns, absence of defaults, `WITHOUT ROWID` status, index columns and index collations. The `idx_ffield_layout_name` index specifically uses `COLLATE NOCASE`.

The real run additionally records `sqlite_master`, indexes, all table counts, manifest values, `quick_check`, SQLite storage classes and NULL profiles for the FField columns used by Stage 3, field-class/population/capture-status groupings, representative rows, all member-semantics and residual-audit rows, validation/status histograms, and parsed shapes/samples for `property_reference.evidence_basis_json`.

## CP39 JSONL producer contract to be checked against the real gzip

Expected JSONL record populations:

- `sdk_ufunction_header_survey_manifest`: 1
- `sdk_ufunction_header_candidate`: 23,141
- `sdk_ufunction_child_field_candidate`: 53,057
- Total: 76,199

The scout enforces the exact key set for each record type, records per-key JSON value-type and NULL profiles, verifies actual JSONL framing and duplicate-key rejection, and inspects nested shapes:

- `qword_pointer_slot_candidates`: array of `{offset, value, target_classification}` objects, with aggregate item-type and array-length profiles;
- `u_field_next_plus_0x28_candidate`: object with `value` and `outer_relation`;
- `field_flags_38_candidate_bit_counts`: 64-element integer array;
- `raw_header_0xE0_hex`: valid hex encoding of exactly `0xE0` bytes;
- child candidates: address/reference strings, ordinal, nullable scalar candidates and their actual JSON types.

It checks sidecar-internal population/linkage integrity (unique addresses, canonical/alias links, direct-child counts and contiguous child ordinals) but does not infer C++ member names or interpret candidate offsets. One real CP39 child record per field class is looked up in CP80 for representative cross-input inspection only; this is not a full population reconciliation.

## Previously established Stage 3 evidence to retain, not repeat

- CP39 scanned 23,141 UFunction headers and emitted 53,057 canonical direct-child field rows. The raw stored header window is `0xE0` bytes.
- CP41 previously reconciled the sidecar population: 23,088 canonical UFunctions, 53 aliases, 53,057 direct child fields; `+0xD8` had 23,136 non-null executable targets and five null rows. The existing `+0xB4/+0xB6/+0xB8` observations are still candidates, not accepted field semantics.
- CP40 previously mapped all 23,136 non-null `+0xD8` values to exact IDA function entries. This must not be repeated in CP83.
- CP42 performed a bounded IDA trace for the dominant target. Its contextual evidence is preserved, but the `+0xD8` member name and dispatch kind remain unclassified; do not rename or modify IDA structures as part of CP83.
- CP60's 22 `ConstParm + Parm + ReferenceParm` cases belong to 22 distinct UFunctions and must remain visible for Stage 3 interpretation. The 119 `ArrayProperty` `ReferenceParm` rows without `Parm` or `OutParm` are a separate generated/local-like population; do not merge these groups or normalize the flags.

## CP83 implementation and preflight

Source location intended for the repository:

`archive/source/tools/core_sdk_explorer/ufunction_input_contract_recon_cp83.py.gz`

The gzip contains a normal Python source file. The user command will verify the downloaded gzip's Git blob and SHA-256, decompress it, verify the Python source SHA-256, run `py_compile`, and execute the exact CLI entrypoint.

Pre-delivery checks completed in the preparation environment:

- `py_compile`: PASS.
- CLI `--help`: PASS.
- CLI `--self-test`: PASS, 29/29.
- Disposable SQLite fixture using the CP80 table declarations, constraints and indexes: PASS.
- Read-only `mode=ro` + `PRAGMA query_only=ON` behavior and unchanged fixture bytes: PASS.
- Missing-column SQLite fixture rejected before row processing: PASS.
- Fake GitHub adapter: expected 404/new path, upload + readback, transient 404 retry, existing identical file, conflicting file, unauthenticated 401, permanent readback 404, non-404 500, byte mismatch, successful repository root/J/tree invariants, changed `j.txt`, changed root/archive CP77 blob, and truncated tree: PASS.

The main CP83 run against the user's actual local CP80 database has intentionally **not** been run in the preparation environment. That real-database reconnaissance is the first user-side run required by the reliability protocol. CP83's result must be inspected before any Stage 3 analyzer is written. A successful scout is `COMPLETE_NOT_CONSUMER_READY`, not completion of Stage 3.

## Required next gate

1. User runs the pinned CP83 source once.
2. Inspect the archived report, terminal log and finalization receipt, including all actual schema/JSON examples and the CP39-to-CP80 sample lookups.
3. Freeze the exact input contract in the Stage 3 worklog.
4. Only then implement the UFunction consumer and its real-contract fixtures. No CP37/CP38 rerun, new core read, process attach, debugger, Frida or IDA step is authorized or required by this scout.
## Source artifact availability — corrected CP83 revision

The first user-side CP83 execution passed the 29 deterministic tests and all CP80 read-only checks, then stopped at one incorrect assumption in this scout. The failure report and terminal log are archived in `archive/reports/probes/`.

The CP39 producer writes `flags_38_raw_candidate` directly from `candidate_scalar_values["+0x38_u64"]`; it does not normalize that raw value. A real CP39 child row therefore contained a JSON STRING. The original scout incorrectly required this raw field to be an integer. The neighboring `element_size_candidate` and `offset_internal_candidate` are parsed numeric candidates and remain constrained to NULL or INTEGER.

The corrected validator preserves `flags_38_raw_candidate` unchanged and accepts only NULL, INTEGER, or STRING; it still rejects BOOL, FLOAT, ARRAY, and OBJECT. The added deterministic checks bring the local suite to 35/35 PASS. No UFunction semantic interpretation is performed.

Corrected source:
`archive/source/tools/core_sdk_explorer/ufunction_input_contract_recon_cp83.py`

- Git blob: `0c69d875bb5b821a585cba6b2fa58ac9e566e27f`
- File size: 74,992 bytes
- Fetch the raw source into `/tmp` and verify with `git hash-object` before execution. The old gzip artifact has been removed.



## Actual macOS reconnaissance — COMPLETE — 2026-12-23 16:05 UTC

Run tag: `20261223_160531_196727`.

Status: `STAGE_3_RECON_STATUS=COMPLETE_NOT_CONSUMER_READY`.

### Archived evidence

- Report: `archive/reports/probes/SilverPalace_UFunction_Input_Contract_Recon_CP83_20261223_160531_196727.txt`
  - 159,736 bytes; SHA-256 `d2d7e10f4304782bef50380988b25fcb7ef49eed61dba3b8130b18fc188a5bb6`
  - Git blob `4a837b5bdd7c1ee8fdefc7caafc9a9a73b801ad0`
- Terminal: `archive/reports/probes/SilverPalace_UFunction_Input_Contract_Recon_CP83_Terminal_20261223_160531_196727.txt`
  - 3,273 bytes; Git blob `f6cbc4bf78d330f54ceca99d3651e33afc486330`
- Finalization receipt: `archive/reports/probes/SilverPalace_UFunction_Input_Contract_Recon_CP83_Finalization_20261223_160531_196727.txt`
  - 2,311 bytes; Git blob `7c70a240b7345e98e90d96b8dfe1ba0cb50d5479`

### Actual CP80 input contract

Pinned SQLite:
- `~/SilverPalace_SDK_FField_Layout_Model_CP80_20261223_124229_60625.sqlite`
- 257,830,912 bytes; SHA-256 `292fdf60b64be0f7998992ac9139986e00a29309974af5e9cdaad327d93cd97e`.
- `quick_check=ok`; exact producer contract, schema, constraints, indexes, table counts passed.
- Read-only `mode=ro` and `PRAGMA query_only=ON`; unchanged after run.
- Table counts: `ffield_layout=143058`, `layout_manifest=1`, `member_semantics=23`, `nested_relation=10784`, `property_class_layout=31`, `property_reference=234149`, `residual_extent_audit=18`.
- `ffield_layout`: 132,274 CANONICAL rows from `sdk_field`; 10,784 NESTED rows from `sdk_nested_ffield`. Capture status: 141,368 COMPLETE and 1,690 PARTIAL_CAPTURE.
- Consumer-relevant columns across all 143,058 rows have zero NULLs. `address`, `population`, `field_name`, `field_class`, `owner_ref`, `property_flags_0x38_raw`, `raw_payload_capture_status` are SQLite TEXT; `element_size_0x30` and `offset_0x44_raw_candidate` are INTEGER.
- Direct CP39 children must join to `ffield_layout.address` in the CANONICAL population, not to the nested population. Compare the owner, name, class, ElementSize, raw PropertyFlags text, raw FField flags text and Offset_Internal candidate without converting string hex values through floating point or changing their original spelling.
- Keep `allocation_size` distinct from `element_size_0x30`; constructor allocation size is not a property extent and must not enter ParmsSize calculations.

### Actual CP39 JSONL contract

Pinned sidecar:
- `archive/data/SilverPalace_SDK_UFunction_Header_Survey_CP39_20261221_103305.jsonl.gz`
- 3,129,643 bytes; SHA-256 `bb2348f0571d318fcea8a740965bd8e207fe670b4b29a5dae1a9e1deee061987`; Git blob `f0c7e3624f91a6c9765b9d6f9ce0908acbe33ce5`.
- Producer commit `ed2461b07306cdefb7b067458ac12e9cd0027b37`; producer blob `d602f2c9d4dc0067b30ff53117270535b4f7c079`.
- Exact records: manifest 1, UFunction headers 23,141, direct child fields 53,057; total 76,199.
- Header classes: Function 22,361; LuaFunction 69; DelegateFunction 667; SparseDelegateFunction 43; LinkerPlaceholderFunction 1.
- Canonical headers 23,088; aliases 53. Every header has `header_read_status=OK`, 224-byte raw header, and `prefix_cross_checks=MATCH`; raw header hex is exactly 224 bytes.
- Header fields include `address`, `name`, `object_class`, `registry_index`, `outer_ref`, nullable `super_struct_ref`, `canonical_type_ref`, nullable `alias_of`, nullable `child_chain_ref`, `child_chain_role`, `direct_child_field_count`, two candidate-valid counts, `parameter_block_end_candidate`, `max_offset_candidate`, 64-element integer `field_flags_38_candidate_bit_counts`, `raw_header_0xE0_hex`, `qword_pointer_slot_candidates`, `u_field_next_plus_0x28_candidate`, and provenance/status strings.
- Every `qword_pointer_slot_candidates` array has 16 objects; each object's `offset`, `value`, and `target_classification` are strings. `u_field_next_plus_0x28_candidate` is an object containing string `outer_relation` and string `value`.
- Child-field exact key set: `record_type`, `function_ref`, `field_ref`, `ordinal`, `field_name`, `field_class`, `element_size_candidate`, `flags_38_raw_candidate`, `offset_internal_candidate`, `field_flags_0x28_raw`.
- Across all 53,057 child rows: `element_size_candidate` is INTEGER; `offset_internal_candidate` is INTEGER; `flags_38_raw_candidate` is STRING (100%). `field_flags_0x28_raw`, field/function refs, names and class names are strings.
- The report's 27 CP39-to-CP80 sample lookups are one example per represented child field class. They are representative sample joins only, not a population-wide join proof. CP84 must validate all 53,057 child references against CP80, with exact mismatch categories and no silent drops.
- CP39 sidecar includes only the 53,057 canonical direct-child field rows; CP38/CP80 NESTED fields are not direct UFunction ChildProperties and must not be added to NumParms.

### Scope boundary / semantic preservation

The CP83 process passed 35/35 local deterministic tests, all input fingerprints/schema checks and final repository invariants. It performed zero SQLite writes, zero core reads, no IDA access and no live-process access. It did not perform UFunction semantic analysis.

The report confirms the input data contract only. Candidate header bytes/slots and flag values stay raw until the separate CP41/CP42 evidence is applied. The consumer must preserve canonical/alias identity, distinguish direct ChildProperties from inherited fields, keep the 5 non-sentinel +0xB8/no-direct-return cases unresolved pending ancestry inspection, and retain the separate 22 ConstParm+Parm+ReferenceParm parameter contexts and 119 local-like ArrayProperty rows. `GETFIELDSIZE_IDENTIFIED=NO` remains independent.

This section supersedes earlier CP83 preparation/failure notes for current status; those earlier entries remain as historical evidence. CP83 is complete, but Stage 3 is not complete. The next bounded action remains CP43 from the CP42 worklog section, followed by the offline UFunction semantic overlay only after the five inherited-return cases are resolved.
