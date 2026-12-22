# Silver Palace FProperty opaque-tail identity reconciliation — CP70

Date: 2026-12-22  
Status: **IMPLEMENTED AND PREDELIVERY-TESTED; REAL CP37/CP38 AUDIT PENDING**  
Roadmap: item 2 — FField/FProperty. This does not close Stage 2 and does not authorize Stage 3.

## Purpose and scope

CP70 consumes only the existing CP37 Property Navigator and CP38 Nested FFields SQLite databases. It classifies the exact remaining nonzero qwords from the CP68 residual matrix by matching their stored addresses against identities already validated in those indexes.

The residual canonical class/slot list is limited to:

- BoolProperty: +0x78, +0x80
- ByteProperty: +0x78, +0x80
- EnumProperty: +0x80, +0x88
- FloatProperty: +0x70, +0x78
- IntProperty: +0x70, +0x78
- NameProperty: +0x70, +0x78
- ObjectProperty: +0x78, +0x80
- StructProperty: +0x78, +0x80
- TextProperty: +0x70, +0x78

Canonical CP37 rows and nested CP38 rows are reported as separate populations. CP53's historical nonzero-row/unique-value matrix is a canonical-only gate and is not incorrectly applied to the nested population. CP38's known nested relation counts are independently gated:
ArrayProperty +0x78 = 7,033; MapProperty +0x70 = 1,690; MapProperty +0x78 = 1,690; SetProperty +0x70 = 336; OptionalProperty +0x70 = 35.

## Identity sources

The lookup index contains:

- Canonical FField addresses from CP37 sdk_field, with owner consistency checked against CP37 sdk_type.
- Nested FField addresses from CP38 sdk_nested_ffield, with parent, Owner tag 0, and CP37 parent raw-slot relation validated against sdk_nested_ffield_relation.
- FFieldClass descriptor addresses from each saved field_class_descriptor, corroborated against the raw FField header qword at +0x08.
- UObject identities from CP37's already-validated REGISTRY_TYPE_REFERENCE rows and from CP38 nested pointer_slots_raw entries only when the embedded UObject identity address exactly equals the raw slot address.

Conflicting identities are preserved as ambiguous rather than collapsed or selected arbitrarily. A missing identity remains UNRESOLVED. NULL and unavailable nested-extension slots remain explicit.

## Interpretation boundary

A matching address means only that the qword equals an address already known to identify the listed object/descriptor in the captured indexes. It does **not** by itself prove a C++ member name, in-object allocation membership, pointer-vs-scalar semantics, or a function pointer. CP70 makes no such semantic promotions.

The audit checks CP37/CP38 manifests, exact expected table row counts, exact table columns and declared SQLite types, SQLite integrity, and read-only connections (mode=ro plus PRAGMA query_only=ON). It compares raw qwords to metadata and preserves the source database bytes unchanged.

## Pinned inputs

| Input | Existing local path | Bytes | SHA-256 |
|---|---|---:|---|
| CP37 Property Navigator | `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite` | 998,715,392 | `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0` |
| CP38 Nested FFields | `~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite` | 53,800,960 | `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd` |

Expected CP37 counts: 40,639 sdk_type; 132,274 sdk_field; 234,149 sdk_property_ref.  
Expected CP38 counts: 10,784 sdk_nested_ffield; 10,784 sdk_nested_ffield_relation.

## Pre-delivery validation actually run

The exact committed source and runner bytes were locally tested before pinning:

- Python compilation: PASS for CP70 source and runner.
- CP70 source self-test / CLI / SQLite fixtures: PASS, 26 cases total, including 8 negative cases and 4 ambiguity cases. Fixtures cover success, report overwrite refusal, missing inputs, malformed/duplicate JSON metadata, missing columns, missing pointer slots, raw-header/descriptor mismatch, dangling Owner, nested-parent failure, read-only write rejection, nested UObject identity matches/conflicts, and unavailable extension data. Fixture database bytes are checked unchanged.
- Runner fake-`gh` suite: PASS, 13 cases covering authentication, expected 404, upload/readback, identical existing file, conflicting existing file, transient/permanent readback 404, non-404 API failures, upload failure, byte mismatch, truncated tree, invalid root, and probe/archive status separation.
- Runner entrypoint end-to-end: PASS for both a successful fixture audit and an intentionally failed audit. In both cases the report, terminal log and finalization receipt were archived and read back; the probe exit status remained separate from GitHub archive status.
- Repo preflight before source/runner commits: root exactly `archive/` and `j.txt`; j.txt blob unchanged; complete recursive tree with truncated=false.

No actual user CP37/CP38 database was available in the assistant runtime, so the real-data CP70 audit has **not** been run. The user's Mac is not being used as the first integration-test environment for script or runner defects; the remaining action is the one read-only run against the already-existing local databases.

## Immutable source and runner

- Source: `archive/source/tools/core_sdk_explorer/ffield_opaque_tail_identity_reconciliation_cp70.py`
  - Commit: `a185b0ee91c3f165006cfd4a1f6a81e16f1348f1`
  - Git blob: `0882ec1c1d7219b97dce588313f11aafda0941c1`
- Runner: `archive/source/tools/core_sdk_explorer/ffield_opaque_tail_identity_reconciliation_cp70_runner.py`
  - Commit: `4619b05f97b67045d58722f51f560dd8e120b0a6`
  - Git blob: `26b6be07b8008d56a2df60c55b7f200267fc5766`

Runner behavior: verify GitHub CLI authentication and repository invariants; download the exact immutable source and check its Git blob; compile both files; run source self-tests; audit the two default local SQLite paths; then archive the full report, terminal log and finalization receipt under `archive/reports/probes/` with blob and byte-for-byte readback checks. It does not create, rescan or modify the core file, attach to the game, access live memory, use IDA, or write game memory.

## User invocation

One copyable macOS Terminal block:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/4619b05f97b67045d58722f51f560dd8e120b0a6/archive/source/tools/core_sdk_explorer/ffield_opaque_tail_identity_reconciliation_cp70_runner.py -o /tmp/sp_cp70_runner.py &&
test "$(git hash-object /tmp/sp_cp70_runner.py)" = "26b6be07b8008d56a2df60c55b7f200267fc5766" &&
python3 /tmp/sp_cp70_runner.py
```

The runner uses the default CP37/CP38 paths above. Do not pass the hidden synthetic-fixture option. After execution, review `PROBE_EXIT_STATUS`, `GITHUB_ARCHIVE_STATUS`, `REPORT_READBACK`, `TERMINAL_READBACK`, and the repository invariant markers separately.

## Current roadmap state

`FPropertyLayoutValidated=NO`; Stage 2 remains OPEN. Stage 3/UFunction and IDA association remain blocked. CP69/GetFieldSize remains deferred. CP70 identity matches alone cannot close FProperty layout.
