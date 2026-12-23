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

