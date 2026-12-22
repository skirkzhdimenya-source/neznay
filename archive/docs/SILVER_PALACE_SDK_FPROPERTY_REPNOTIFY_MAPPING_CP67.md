# CP67 — FProperty +0x68 RepNotify row-level mapping export

**Status: ROW_LEVEL_EVIDENCE_REVIEW_PASS; CURRENT_IMPLEMENTATION_HANDOFF_NOT_READY.** The 80-row export from the earlier user execution is complete and independently rechecked. The current corrected source/runner are committed, but their 11-case suite has not been run and the required CLI, SQLite-fixture and GitHub-runner integration gates have not passed. This document contains historical commands; none is currently authorized for execution.

## Purpose

CP66 established that all 80 captured `CPF_RepNotify` fields have nonzero `+0x68` qwords and that all 80 qwords match an exported UFunction by their complete raw two-word FName pair, with a direct `Outer == FField Owner` relationship. CP66 retained `REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED` until the individual records could be emitted and reviewed.

CP67 exports each one of those 80 records separately. It is the next bounded Stage-2 task, not the UFunction/Stage-3 investigation.

## Current immutable implementation and handoff gate

### Inputs and scope

The implementation operates on the existing local read-only CP37 and CP38 SQLite databases:
- CP37: `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite`, 998,715,392 bytes, SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`.
- CP38: `~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite`, 53,800,960 bytes, SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`.

Pinned CP66 dependency:
- Commit `362254ae82f7a39643716c94ade5f278e4356fdb`
- Blob `2d834bc2a4edab15c6100b0ee99dd611ca6a2839`

Current corrected CP67 source:
- Commit `da4a2a62e31dedf0107a56dd5076611629a5575f`
- Blob `e20f0e638e756284ec5acd2f7e10525ba22bebb3`

Current corrected CP67 runner:
- Commit `d07f4b9a87dfd7f7bee34885343ec88ca6c74e1c`
- Blob `7e11efdc6a8e4e093bb2ec08f751c9d47b4bd6fb`

The previous source `24e7df...` / runner `2926cfc...` and their 10-test command are superseded history. **Do not run the old command shown in the historical section below. There is no current user-run command in this guide.**

### Current handoff gate: NOT READY

The archived 80-row JSONL is sufficient to establish the owner-scoped mapping result; a repeat full CP37/CP38 extraction is not needed. However, static review of the current source/runner found that the current preflight is incomplete:

1. The source's 11 tests exercise helpers/classification and a path-normalization helper; they do not invoke the actual CLI entrypoint with parsed arguments.
2. The runner compiles the CP66/CP67 scripts and runs those 11 helper tests, then immediately executes the production audit against the real databases. It has no small SQLite integration fixture with success and malformed/missing/dangling/nested-relationship cases.
3. The runner has no fake-`gh` simulation for authentication, expected 404, upload, readback, conflicts, transient/permanent failures and byte mismatch.
4. The success-path finalization receipt hardcodes `REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED`, even though the CP67 source emits `CONFIRMED_IN_CAPTURED_BUILD` on a clean owner-scoped gate.
5. The runner writes and uploads the terminal log before the final receipt and final repository checks. Because the log file already exists, the finalizer does not rewrite it; the archived log therefore cannot contain the complete final sequence of events.

These are handoff/integration defects, not evidence that the archived row mappings are wrong. The applicable requirements are in `archive/docs/PROBE_PREDELIVERY_VALIDATION.md` and repository rule 11. Until the corrected implementation passes those gates against exact immutable pins, do not send a command to the user or ask for another full scan.

The assistant environment could read the pinned source/runner and verify their GitHub blobs, but could not download raw GitHub files into its local execution environment because DNS resolution for `raw.githubusercontent.com` failed. Therefore the current 11 tests are **NOT RUN here**; no compile or runtime pass is claimed.

## First user execution — path-type defect (2026-12-22)

User-run tag: `20261222_084946_29634`.

- CP66 dependency and CP67 source pinned blobs verified; both `py_compile` checks passed; all 9 original synthetic tests passed.
- The database audit exited 1 before reading SQLite rows: CP67 passed the CLI string `args.cp37_db` directly to CP66 `verify_input()`, which calls `path.stat()`. The resulting `AttributeError: 'str' object has no attribute 'stat'` is an integration defect in CP67, not a CP37/CP38 data inconsistency.
- No row mapping was produced: `ROWS_EXISTS=NO`. The 80 mapping set was not exported or reviewed. Scope stayed CP37/CP38 SQLite-only; core reads, new capture, live process, IDA, game-memory writes and database writes were all zero/no.
- Local diagnostic report: 425 bytes, SHA-256 `0109904a6e00e0821c9517d817b28aa517ce79b58ce37f34a351d509cab22c92 `; archived at `archive/reports/probes/SilverPalace_FProperty_RepNotify_Mapping_CP67_20261222_084946_29634.txt`, blob `3f0a4d5f86df5f4eca648b2840d4a1787ef0a088`.
- Full terminal log: 4,620 bytes, SHA-256 `9f1770a6b39315960530bc7986a663583e4fb89398c52a60a2bb069411104025`; archived as `archive/reports/probes/SilverPalace_FProperty_RepNotify_Mapping_CP67_Terminal_20261222_084946_29634.txt`, blob `4e067107fa55c8684e6d5be305263c16556063d7`.
- Failure finalization receipt: 969 bytes, SHA-256 `01a242bb66c1f76fb34ecde6a0949c1005568fc0cdc61a4b51be7c5c6d59ef69`; archived as `archive/reports/probes/SilverPalace_FProperty_RepNotify_Mapping_CP67_Finalization_20261222_084946_29634.txt`, blob `8e6633a67cd043cbd68ec66d75736fb48bcc955a`.
- The first post-upload GitHub readback transiently returned HTTP 404; the runner's failure-recovery path subsequently found and read back the report. The corrected runner now retries transient 404s during readback.
- The full user-pasted output is preserved separately as a normalized Chat Receipt; it is not claimed to be a byte-identical local Terminal log.

**Correction:** CP67 now normalizes both database arguments to expanded `pathlib.Path` values before calling CP66. A tenth synthetic test checks that string CLI paths become Path objects. The runner's self-test gate is updated to require 10 cases and its archive readback retries up to 8 times with one-second intervals.

Corrected source commit/blob: `24e7df037ec9ca549b85d1dd5403d8b933fb868f` / `c987d76cfd64f004fba260ee65a0b9852fcb7922`.
Corrected runner commit/blob: `2926cfc79d52a9ad68b7caa092741bcb114d2dc6` / `ca03cae53bd4346662ee31553fcd0407c1b27203`.

Exact retry command:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/2926cfc79d52a9ad68b7caa092741bcb114d2dc6/archive/source/tools/core_sdk_explorer/fproperty_repnotify_mapping_export_cp67_runner.py -o /tmp/sp_cp67_runner.py && python3 /tmp/sp_cp67_runner.py
```

Status: `CP67_RETRY_PREPARED_NOT_RUN`. Do not infer any UFunction mapping result from the failed run. Preserve `REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED`, `FNAME_SECOND_WORD_STATUS=RAW_UNINTERPRETED`, `FNAMEPOOL_FULL_LAYOUT_STATUS=NOT_VALIDATED`, `FPropertyLayoutValidated=NO`, and roadmap item 2 OPEN. Do not start Stage 3, FunctionFlags/ParmsSize interpretation, or IDA association.

## Exported row fields

The machine-readable output is one JSON object per line. Each record contains:

- Field source (canonical CP37 or nested CP38), address, name and FieldClass.
- Immediate owner reference, owner tag and resolution path to the canonical CP37 owner.
- Canonical owner address, name, UObject class, source category and SuperStruct reference.
- Original `+0x68` qword as raw hex, plus both little-endian uint32 words as raw values. The second word is explicitly left uninterpreted.
- Number of exported UFunctions matching the **complete two-word pair**, the number with direct `Outer == canonical owner`, the inherited-owner count, and other-Outer count.
- Every exact-pair UFunction candidate with address, name, object class, `Outer` address and the saved Outer name/class.
- A per-row resolution label. Duplicate exact-pair matches and wrong-Outer matches remain visible; they are not silently discarded.

The text report includes aggregate counts and a compact summary of all 80 rows. The JSONL file is the authoritative detailed export.

## Pass conditions and interpretation

A clean mapping gate requires:

1. All 143,058 FField records to pass the already established saved-name/header consistency check.
2. All 10,784 CP38 nested relations to retain their validated parent relationship.
3. The captured `CPF_RepNotify` address set to equal the nonzero `+0x68` address set, with exactly 80 records.
4. Every row to have exactly one exported UFunction whose complete raw FName pair matches with `Outer == canonical owner`. Additional same-name UFunctions under other Outers are retained as global-name collisions, not treated as ambiguity when the owner-scoped match is unique.

The exporter does not reject unrelated `CPF_Net` fields; `CPF_Net` alone is not the CP67 gate. A missing owner-scoped match or more than one direct-owner match is emitted in the report/JSONL and produces `CP67_MAPPING_GATE_REVIEW_REQUIRED`. Global name collisions under other Outers are reported separately.

## Automatic archival

The runner stores the generated report, JSONL rows, full terminal log and finalization receipt in `archive/reports/probes/`. For each file it verifies the remote Git blob against the local blob and performs a byte-for-byte GitHub readback. It then verifies that repository root still contains exactly `archive/` and `j.txt`, `j.txt` retains blob `14e89f27bdb478bc3e0357b42366823d5b2cc785`, and the recursive tree is not truncated.

The actual probe status and archival status are reported separately. The runner retries transient GitHub 404 responses during byte readback after upload. If authentication or upload still fails, local files remain in `/tmp/` and the runner does not claim archival success.

## Scope exclusions and current gates

CP67 does not read the core dump, create another capture, inspect a live process, write either SQLite database, access IDA or write game memory. It does not interpret `FunctionFlags`, `ParmsSize`, the second FName word, or the complete FNamePool layout.

The complete archived CP67 JSONL has now been independently reviewed: all 80 rows have exactly one direct-owner match, so the member is promoted for this captured build:

- `REPNOTIFYFUNC_OFFSET_STATUS=CONFIRMED_IN_CAPTURED_BUILD`
- `FNAME_SECOND_WORD_STATUS=RAW_UNINTERPRETED`
- `FNAMEPOOL_FULL_LAYOUT_STATUS=NOT_VALIDATED`
- `FPropertyLayoutValidated=NO`
- Roadmap item 2 (FField/FProperty) remains OPEN.

The archived 80-row mapping review is complete. Do not repeat the extraction merely to recheck classification, and do not start UFunction/Stage 3, FunctionFlags/ParmsSize interpretation or IDA association from CP67.


## CP67 second user execution — owner-scoped mapping review and gate correction (2026-12-22)

User-run tag: `20261222_085839_33090`.

The corrected path-normalization source successfully passed both compile checks and all 10 prior self-tests. CP37/CP38 were read in the existing read-only scope. The audit emitted all 80 JSONL rows and the full report. It returned `CP67_MAPPING_GATE_REVIEW_REQUIRED` because the original gate conflated global FName-pair uniqueness with owner-scoped UFunction identity. This is a gate/classification defect, not an input, data extraction, or archive failure.

### Evidence read back from the archived JSONL

- 80 rows; 80 unique FField addresses.
- All 80 have `direct_owner_match_multiplicity=1`; independently filtering each row's saved UFunction candidates by `ufunction_outer == canonical_owner_address` gives exactly one candidate for every row. There are zero owner-scoped violations.
- Global exact-pair histogram: `1:71, 2:4, 5:5`. Nine rows contain other exported UFunctions with the same full raw FName pair under a different Outer.
- The nine global-name collision rows are normal class-scoped name reuse:
  - `OnRep_bEnabled`: 5 fields/classes — AtomGameplayVolume, SkyLight, AudioVolume, Light, ExponentialHeightFog; one direct-owner candidate per row.
  - `OnRep_PlayerState`: 2 fields — Pawn and Controller; one direct-owner candidate per row.
  - `OnRep_StaticMesh`: 2 fields — LightWeightInstanceStaticMeshManager and StaticMeshComponent; one direct-owner candidate per row.
- The old classifier only returned `DIRECT_OWNER_EXACT_PAIR_UNIQUE` when `len(matches)==1 and len(direct)==1`. When there was exactly one direct match plus other classes' same-name functions, it fell through to `EXACT_PAIR_MATCH_OTHER_OUTER`. The gate then counted the classification label rather than the direct-owner multiplicity, reporting 71/80 instead of 80/80.
- The correct gate is owner-scoped: exactly one matching UFunction whose `Outer` equals the canonical property owner. Same-name candidates under other Outers remain visible and counted, but do not invalidate the field-to-function mapping.
- The old `REUSED_UFUNCTION_TARGETS` histogram also counted every global candidate in every row, making unrelated same-name functions appear reused across the collision group. The corrected metric counts only candidates with `Outer == canonical owner`. In the actual data, the direct-owner reused targets are:
  - `SceneComponent::OnRep_Transform` at `0x78A55D610`, used by six fields: bAbsoluteScale, bAbsoluteRotation, bAbsoluteLocation, RelativeScale3D, RelativeRotation, RelativeLocation.
  - `AbilitySystemComponent::OnRep_OwningActor` at `0x78A77A010`, used by AvatarActor and OwnerActor.
- Therefore the complete owner-scoped mapping result is 80/80 unique direct-owner matches. The 9 rows are not unresolved or owner-ambiguous.

### Why the log looked like two failures

There was one actual audit result, propagated by the wrapper:
- `CP67_AUDIT_EXIT=1` / `PROBE_EXIT_STATUS=1` describe the audit's gate result.
- `RUNNER_EXIT_STATUS=1` is the wrapper propagating the same nonzero probe exit; it is not a second run.
- `REPORT_EXISTENCE_CHECK_EXIT=1`, `ROWS_JSONL_EXISTENCE_CHECK_EXIT=1`, and the finalization receipt's existence-check 404 are expected before first upload because those unique paths do not yet exist. Report/JSONL/terminal/finalization receipt were subsequently uploaded and every readback verified. `GITHUB_ARCHIVE_STATUS=SUCCESS_WITH_PROBE_FAILURE` means the archive succeeded while the old gate failed.
- The runner now logs these expected pre-upload 404s as `*_NOT_FOUND=EXPECTED`, without presenting them as errors.

The repeated CP66/CP67 iterations exposed a broader process mistake: earlier synthetic suites did not model the complete integration boundary and did not include same-FName functions across multiple classes. A regression case now creates five class owners with the same `OnRep_bEnabled` FName, verifies one direct Outer per field, keeps all four global collisions visible, and ensures unrelated candidates are not counted as reused direct targets.

### Corrected immutable implementation

- CP67 source: `archive/source/tools/core_sdk_explorer/fproperty_repnotify_mapping_export_cp67.py`
  - Commit `da4a2a62e31dedf0107a56dd5076611629a5575f`
  - Blob `e20f0e638e756284ec5acd2f7e10525ba22bebb3`
  - Owner-scoped status classification; gate counts unique direct-owner matches; global collision rows reported separately; reused target histogram filters on exact owner; 11 synthetic tests including the five-class regression.
  - On a clean owner-scoped gate, source emits `REPNOTIFYFUNC_OFFSET_STATUS=CONFIRMED_IN_CAPTURED_BUILD`; otherwise it remains `SUPPORTED_NOT_PROMOTED`.
- CP67 runner: `archive/source/tools/core_sdk_explorer/fproperty_repnotify_mapping_export_cp67_runner.py`
  - Commit `d07f4b9a87dfd7f7bee34885343ec88ca6c74e1c`
  - Blob `7e11efdc6a8e4e093bb2ec08f751c9d47b4bd6fb`
  - Pins the corrected source, requires 11 self-tests, and labels expected pre-upload 404s as `NOT_FOUND=EXPECTED`.
- The new code and runner have been committed and read back from GitHub. The new 11-test suite has **not** been run on the user's Mac in this cycle. The archived 80-row JSONL itself was independently checked and meets the corrected owner-scoped rule, so no repeat CP37/CP38 extraction is necessary just to establish this result.

### User-run artifacts

- Report: `archive/reports/probes/SilverPalace_FProperty_RepNotify_Mapping_CP67_20261222_085839_33090.txt`; 19,989 bytes; SHA-256 `56c3de21b2d47c1045501c858f9243d819b56a118febd34211479783014e5508`; blob `4070b9b6d398511a731316c63a441dcef46b01df`.
- JSONL: `archive/reports/probes/SilverPalace_FProperty_RepNotify_Mapping_CP67_Rows_20261222_085839_33090.jsonl`; 87,823 bytes; SHA-256 `8ec4d42e3073eab2a3c047336218831994aa757e736dc1c06394040d1a6c1c55`; blob `7b970bfdae6d107846ea3a6fd52a702338d0c4a1`.
- Terminal log: `archive/reports/probes/SilverPalace_FProperty_RepNotify_Mapping_CP67_Terminal_20261222_085839_33090.txt`; 4,386 bytes; SHA-256 `b4df3be2c27b67841cdfe617ffeec09f5eb5fd586591f362615634ff25ea4775`; blob `87be0e008dbe8e51459d7c0166a513dd22c65a89`.
- Finalization receipt: `archive/reports/probes/SilverPalace_FProperty_RepNotify_Mapping_CP67_Finalization_20261222_085839_33090.txt`; 2,089 bytes; SHA-256 `a37406c1d46cbd8a4b4d80700d3571ccf4da2e4c41596c8a399ee655ab9d98e4`; blob `e5f6eded61156f43f4790c2c776a7f4aa4f4c98a`.
- The complete user-pasted terminal output is preserved separately in the normalized Chat Receipt path below.

### Assessment / current gates

The previous CP67 report's `REVIEW_REQUIRED` label is superseded by this row-level review of the archived evidence. All 80 captured fields have one exact-pair UFunction under the canonical owner; the nine global name collisions do not weaken that owner-scoped identity. Promote `FProperty +0x68 = FName RepNotifyFunc` as `CONFIRMED_IN_CAPTURED_BUILD`.

Keep the broader `FPropertyLayoutValidated=NO`, `FNAME_SECOND_WORD_STATUS=RAW_UNINTERPRETED`, and `FNAMEPOOL_FULL_LAYOUT_STATUS=NOT_VALIDATED`. Roadmap item 2 remains OPEN; do not start UFunction/Stage 3, FunctionFlags/ParmsSize interpretation, or IDA association from CP67.


## Current static QA review — 2026-12-22

The current active source/runner pins and handoff gate are stated near the top of this guide. The old 10-case source/runner references and old retry commands below are retained only as execution history. They are superseded and must not be executed.

The archived JSONL was read back from GitHub and independently checked again: 80 lines, 80 unique FField addresses, exact-pair global multiplicities `1:71, 2:4, 5:5`, direct-owner multiplicities `1:80`, and zero owner-scoped violations after independently filtering each row's saved candidates by `ufunction_outer == canonical_owner_address`. Direct-owner target reuse remains limited to `0x78A55D610` (six fields) and `0x78A77A010` (two fields).

The active implementation is not preflight-ready until the 11-case suite is actually run and exact CLI/SQLite fixture/fake-`gh` integration coverage is added and executed. The known receipt-status and terminal-log ordering defects must also be corrected and tested.