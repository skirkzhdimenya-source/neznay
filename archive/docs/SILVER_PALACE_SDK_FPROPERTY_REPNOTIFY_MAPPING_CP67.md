# CP67 — FProperty +0x68 RepNotify row-level mapping export

**Status: CP67_PREPARED_NOT_RUN.** This guide describes a read-only export prepared from the successfully completed CP66 result. It does not claim that CP67 has been executed against the local CP37/CP38 databases.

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

The CP67 source is pinned by the runner to:

- Commit `554e088f77285c42bac89635bc01996bc7919788`
- Blob `90e7c5837f85943d36f40ad5ecb85449d93634a9`

The runner commit used by the command below is `2e45eeb3dc8036d9fb7126688174e9963ae2ed34`; runner blob `4a1fbf1b74268db275bde33ea31da39a51090358`.

## Exact macOS Terminal command

Run this one command in Terminal on the Mac that already has the two databases and authenticated GitHub CLI:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/2e45eeb3dc8036d9fb7126688174e9963ae2ed34/archive/source/tools/core_sdk_explorer/fproperty_repnotify_mapping_export_cp67_runner.py -o /tmp/sp_cp67_runner.py && python3 /tmp/sp_cp67_runner.py
```

The runner checks `gh auth status`, the current `main` branch, repository root layout, unchanged `j.txt`, and a complete non-truncated recursive tree before starting. It downloads the two pinned source files and verifies their Git blob hashes, compiles both sources, runs the nine synthetic CP67 tests, then audits the existing CP37/CP38 files.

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

The actual probe status and archival status are reported separately. If GitHub authentication or upload fails, local files remain in `/tmp/` and the runner does not claim archival success.

## Scope exclusions and current gates

CP67 does not read the core dump, create another capture, inspect a live process, write either SQLite database, access IDA or write game memory. It does not interpret `FunctionFlags`, `ParmsSize`, the second FName word, or the complete FNamePool layout.

Even if all 80 rows pass, this is only the row-level evidence review for one candidate member:

- `REPNOTIFYFUNC_OFFSET_STATUS=SUPPORTED_NOT_PROMOTED`
- `FNAME_SECOND_WORD_STATUS=RAW_UNINTERPRETED`
- `FNAMEPOOL_FULL_LAYOUT_STATUS=NOT_VALIDATED`
- `FPropertyLayoutValidated=NO`
- Roadmap item 2 (FField/FProperty) remains OPEN.

The next decision after the user's run is to review the 80 exported mappings and any duplicate/ambiguity cases. Do not start UFunction/Stage 3 or IDA association from CP67.
