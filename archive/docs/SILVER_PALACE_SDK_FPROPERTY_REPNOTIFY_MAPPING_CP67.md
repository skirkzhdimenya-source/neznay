# CP67 — FProperty +0x68 RepNotify row-level mapping export

**Status: CP67_RETRY_PREPARED_AFTER_PATH_TYPE_FIX_NOT_RUN.** This guide describes a read-only export prepared from the successfully completed CP66 result. It does not claim that CP67 has been executed against the local CP37/CP38 databases.

## Purpose

CP66 established that all 80 captured `CPF_RepNotify` fields have nonzero `+0x68` qwords and that all 80 qwords match an exported UFunction by their complete raw two-word FName pair, with a direct `Outer == FField Owner` relationship. CP66 retained `REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED` until the individual records could be emitted and reviewed.

CP67 exports each one of those 80 records separately. It is the next bounded Stage-2 task, not the UFunction/Stage-3 investigation.

## Inputs and provenance

The runner uses only the existing local read-only SQLite databases:

- CP37: `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite`
  - 998,715,392 bytes
  - SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`
  - schema `silver-palace-core-sdk-property-refs/1`
- CP38: `~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite`
  - 53,800,960 bytes
  - SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`
  - schema `silver-palace-core-sdk-nested-ffield/1`

The exporter loads the pinned CP66 implementation as a dependency:

- CP66 commit `362254ae82f7a39643716c94ade5f278e4356fdb`
- CP66 source blob `2d834bc2a4edab15c6100b0ee99dd611ca6a2839`

The corrected CP67 source is pinned by the runner to:

- Commit `24e7df037ec9ca549b85d1dd5403d8b933fb868f`
- Blob `c987d76cfd64f004fba260ee65a0b9852fcb7922`

The corrected runner commit used by the command below is `2926cfc79d52a9ad68b7caa092741bcb114d2dc6`; runner blob `ca03cae53bd4346662ee31553fcd0407c1b27203`.

## Exact macOS Terminal command

Run this one command in Terminal on the Mac that already has the two databases and authenticated GitHub CLI:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/2926cfc79d52a9ad68b7caa092741bcb114d2dc6/archive/source/tools/core_sdk_explorer/fproperty_repnotify_mapping_export_cp67_runner.py -o /tmp/sp_cp67_runner.py && python3 /tmp/sp_cp67_runner.py
```

The runner checks `gh auth status`, the current `main` branch, repository root layout, unchanged `j.txt`, and a complete non-truncated recursive tree before starting. It downloads the two pinned source files and verifies their Git blob hashes, compiles both sources, runs the ten synthetic CP67 tests, then audits the existing CP37/CP38 files.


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
4. Every row to have exactly one exported UFunction whose complete raw FName pair matches, and exactly one such UFunction whose `Outer` is the canonical owner.

The exporter does not reject unrelated `CPF_Net` fields; `CPF_Net` alone is not the CP67 gate. A mapping discrepancy is emitted in the report/JSONL and produces `CP67_MAPPING_GATE_REVIEW_REQUIRED`, not a promotion.

## Automatic archival

The runner stores the generated report, JSONL rows, full terminal log and finalization receipt in `archive/reports/probes/`. For each file it verifies the remote Git blob against the local blob and performs a byte-for-byte GitHub readback. It then verifies that repository root still contains exactly `archive/` and `j.txt`, `j.txt` retains blob `14e89f27bdb478bc3e0357b42366823d5b2cc785`, and the recursive tree is not truncated.

The actual probe status and archival status are reported separately. The runner retries transient GitHub 404 responses during byte readback after upload. If authentication or upload still fails, local files remain in `/tmp/` and the runner does not claim archival success.

## Scope exclusions and current gates

CP67 does not read the core dump, create another capture, inspect a live process, write either SQLite database, access IDA or write game memory. It does not interpret `FunctionFlags`, `ParmsSize`, the second FName word, or the complete FNamePool layout.

Even if all 80 rows pass, this is only the row-level evidence review for one candidate member:

- `REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED`
- `FNAME_SECOND_WORD_STATUS=RAW_UNINTERPRETED`
- `FNAMEPOOL_FULL_LAYOUT_STATUS=NOT_VALIDATED`
- `FPropertyLayoutValidated=NO`
- Roadmap item 2 (FField/FProperty) remains OPEN.

The next decision after the user's run is to review the 80 exported mappings and any duplicate/ambiguity cases. Do not start UFunction/Stage 3 or IDA association from CP67.
