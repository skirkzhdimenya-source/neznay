# Silver Palace FProperty opaque-tail identity reconciliation — CP70

Date: 2026-12-22  
Status: **CP70 AUDIT BLOCKED; READ-ONLY CP37/CP38 CONTRACT RECONNAISSANCE RUNNER PREPARED; FIRST LOCAL SCOUT RUN PENDING**  
Roadmap: item 2 — FField/FProperty. This does not close Stage 2 and does not authorize Stage 3.

## Current next action — reconnaissance only

The two prior CP70 production attempts yielded no identity findings. The timeout issue and the CP38 nested-UObject key mismatch were implementation defects. Do not run the old CP70 identity analyzer yet.

The required first action is a separate read-only reconnaissance pass over the two existing local databases. It inventories the actual SQLite schema and real JSON shapes before the CP70 consumer is changed again.

- Reconnaissance source commit/blob: `4a0925a99094cfa3e1ffdfe11a13583b887634a2` / `63bf9078e9b8c18d12b90008fe03827bebfc8802`.
- Reconnaissance runner commit/blob: `ff74622ab894307d56680c4acf764ac17897b997` / `67499bb60f6fc30df27a8a746d87be98bcf1bd9b`.
- The runner pins the exact source commit/blob. It runs `py_compile`, the source's 9-case self-test (including producer-shaped SQLite fixtures and a full CLI integration), and 13 fake-GitHub archive cases before opening the real databases.
- The source opens each database with SQLite `mode=ro` and `PRAGMA query_only=ON`; it captures file identity before inspection and re-hashes both files afterward. The self-test verifies that SQLite writes are rejected and that the fixture database bytes stay unchanged.
- The runner automatically archives the report, terminal log and finalization receipt. Probe status and GitHub archive status remain separate.
- **Validation boundary:** I could verify the exact Git blobs and runner/source pins, but the assistant execution container could not resolve GitHub's raw host, so I did not execute Python, the 9 source self-tests or the 13 fake-GitHub cases here. The runner performs those checks itself and must stop before the real DB scan if any fails. Do not describe this as a locally executed/preflight-passed probe.

The scout report will show `sqlite_master`, column/index definitions, manifests, table counts, `quick_check`, real producer JSON key/type distributions, CP37 opaque candidate states, CP38 pointer-slot and nested-UObject states, CP37↔CP38 relation cross-checks, and before/after database hashes. Only after reviewing that report may the main CP70 analyzer contract be revised.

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
- Runner entrypoint end-to-end fixture validation was recorded as PASS for successful and intentionally failed fixture audits. The first actual user run below exposed a separate production-duration issue that the short fixtures did not catch.
- Repo preflight: root exactly `archive/` and `j.txt`; j.txt blob unchanged; complete recursive tree with truncated=false.
- Timeout-fix regression on a local mirrored runner copy: `py_compile` PASS; injected child timeout returned code 124, preserved partial stdout and emitted an explicit timeout marker; the 13-case fake-`gh` suite passed again. The exact modified runner was committed and its Git blob read back from main.

## First actual user invocation and timeout correction

The user ran the original pinned runner `4619b05f97b67045d58722f51f560dd8e120b0a6` with tag `20261222_120434_2427`.

- Authentication, repository invariants, source pin, Python compilation, 26 CP70 tests (8 negative, 4 ambiguity) and 13 fake-`gh` cases all passed.
- The real CP37/CP38 audit subprocess then hit the runner's hardcoded `timeout=30` seconds. It ended as `TimeoutExpired`; the runner incorrectly left `PROBE_EXIT_STATUS=NOT_RUN`. This was a runner timeout, not a CP70 data finding and not an audit success.
- The runner archived its diagnostic report, terminal log and finalization receipt successfully. The archived full terminal output identifies `DATABASE_WRITES=NO`, `CORE_READS=0`, `IDA_ACCESS=NO`, and `GITHUB_ARCHIVE_STATUS=SUCCESS`.
- The user's supplied transcript was preserved byte-for-byte as returned by Files at `archive/reports/probes/SilverPalace_FProperty_Opaque_Tail_CP70_Chat_Transcript_20261222_120434_2427.md`.

The runner was corrected without changing the audit source:
- Short helper/network processes retain their 30-second limit.
- The actual SQLite audit now has a 900-second limit and emits a start marker.
- If the limit is reached, the process is recorded as `PROBE_EXIT_STATUS=124` with an explicit timeout marker and any captured stdout, rather than the misleading `NOT_RUN`.
- Corrected runner immutable commit: `ccc2d7b1aaf4aaa7699d8b0bbd08e42d5f353828`; Git blob: `4bb0cb66a5057f5b4f25d20cae2f2554eecb901b`. The old audit source remains pinned to `a185b0ee91c3f165006cfd4a1f6a81e16f1348f1` / `0882ec1c1d7219b97dce588313f11aafda0941c1`.

The real-data audit remains **PENDING**. The first user run did not produce identity results. The only next action is one rerun using the corrected immutable runner against the same existing read-only CP37/CP38 databases; no new extraction, core dump, IDA analysis or database rebuild is required.

## Immutable source and runner

- Source: `archive/source/tools/core_sdk_explorer/ffield_opaque_tail_identity_reconciliation_cp70.py`
  - Commit: `a185b0ee91c3f165006cfd4a1f6a81e16f1348f1`
  - Git blob: `0882ec1c1d7219b97dce588313f11aafda0941c1`
- Runner: `archive/source/tools/core_sdk_explorer/ffield_opaque_tail_identity_reconciliation_cp70_runner.py`
  - Corrected commit: `ccc2d7b1aaf4aaa7699d8b0bbd08e42d5f353828`
  - Git blob: `4bb0cb66a5057f5b4f25d20cae2f2554eecb901b`

Runner behavior: verify GitHub CLI authentication and repository invariants; download the exact immutable source and check its Git blob; compile the runner and source; run source self-tests; audit the two default local SQLite paths with a 900-second audit limit; then archive the full report, terminal log and finalization receipt under `archive/reports/probes/` with blob and byte-for-byte readback checks. Short helper/network processes retain 30-second timeouts. Audit timeout is reported as exit 124. It does not create, rescan or modify the core file, attach to the game, access live memory, use IDA, or write game memory.

## User invocation

One copyable macOS Terminal block:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/ccc2d7b1aaf4aaa7699d8b0bbd08e42d5f353828/archive/source/tools/core_sdk_explorer/ffield_opaque_tail_identity_reconciliation_cp70_runner.py -o /tmp/sp_cp70_runner.py &&
test "$(git hash-object /tmp/sp_cp70_runner.py)" = "4bb0cb66a5057f5b4f25d20cae2f2554eecb901b" &&
python3 /tmp/sp_cp70_runner.py
```

The runner uses the default CP37/CP38 paths above. Do not pass the hidden synthetic-fixture option. After execution, review `PROBE_EXIT_STATUS`, `GITHUB_ARCHIVE_STATUS`, `REPORT_READBACK`, `TERMINAL_READBACK`, and the repository invariant markers separately.

## Current roadmap state

`FPropertyLayoutValidated=NO`; Stage 2 remains OPEN. Stage 3/UFunction and IDA association remain blocked. CP69/GetFieldSize remains deferred. CP70 identity matches alone cannot close FProperty layout.


## Second actual user invocation — CP38 nested UObject metadata schema mismatch (2026-12-22)

Run tag: `20261222_130211_24993`. The corrected runner's 900-second audit timeout worked: the real SQLite audit started and exited with code 1 before classifying any opaque-tail values. Archive status was SUCCESS; report, terminal log and finalization receipt all passed Git blob and byte-for-byte readback. The repository root remained exactly `archive/` + `j.txt`; the `j.txt` blob was unchanged; the recursive tree was not truncated.

### Root cause

The failure was in CP70's identity-index builder, not evidence of a NULL opaque-tail qword and not a malformed SQLite input:

- CP70 read CP38 `pointer_slots_raw[].uobject` as though it had `address` and `object_class` keys.
- CP38's `pointer_details()` stores the direct result of CP18 `object_meta()`. The pinned CP18 function returns `va`, `name`, `class_type`, `class_name`, `outer_name` and `index`.
- Thus `uobject.get("address")` returned None even though the CP38 object uses the valid `va` field. The failure label “UObject address is NULL” was misleading: it was a CP70/CP38 schema-contract mismatch.
- CP70 now parses `uobject["va"]`, compares it against the raw pointer address, and uses `name` + `class_type` for the indexed UObject identity. The CP70 positive nested-UObject fixtures now use the exact CP38 key names; the existing mismatch fixture still requires unequal raw/metadata addresses to fail.

### Artifacts

- Exact user transcript: `archive/reports/probes/SilverPalace_FProperty_Opaque_Tail_CP70_Chat_Transcript_20261222_130211_24993.md` (archived and read back byte-for-byte).
- Diagnostic report: `archive/reports/probes/SilverPalace_FProperty_Opaque_Tail_CP70_20261222_130211_24993.txt`, blob `f30ca7250bd083c3d8795e734574a1b001d6a7b1`.
- Full terminal log: `archive/reports/probes/SilverPalace_FProperty_Opaque_Tail_CP70_Terminal_20261222_130211_24993.txt`, blob `f542b51f8c493428c736e24e9ffc910114815306`.
- Finalization receipt: `archive/reports/probes/SilverPalace_FProperty_Opaque_Tail_CP70_Finalization_20261222_130211_24993.txt`, blob `08d6d2351328b7f0f6b4496c7a591a446f0f1fe8`.

### Historical failed audit implementation

The earlier CP70 analyzer and runner are retained for audit history only. Their prior source pin and rerun command are superseded by the reconnaissance process above. Do not execute that old command.

This failure produced no identity findings. CP37/CP38 remained mode=ro; `DATABASE_WRITES=NO`, `CORE_READS=0`, `IDA_ACCESS=NO`, `LIVE_PROCESS_ACCESS=NO`, `GAME_MEMORY_WRITES=NO`. Do not rebuild either database or rescan the core.

### Next exact command

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/0df63e6604961acc91468431916acd1d078943e5/archive/source/tools/core_sdk_explorer/ffield_opaque_tail_identity_reconciliation_cp70_runner.py -o /tmp/sp_cp70_runner.py &&
test "$(git hash-object /tmp/sp_cp70_runner.py)" = "6d5c5728e7cf7c9659748ff0661f07fdf56c1dc1" &&
python3 /tmp/sp_cp70_runner.py
```

The same pinned CP37/CP38 files are used. A successful audit must still be reviewed as data; do not infer member names or pointer/function semantics from address identity alone. Keep `FPropertyLayoutValidated=NO`, Stage 2 OPEN, Stage 3/UFunction blocked and CP69 deferred.
