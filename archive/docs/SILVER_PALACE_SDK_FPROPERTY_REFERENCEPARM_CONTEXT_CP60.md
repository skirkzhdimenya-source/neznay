# Silver Palace FProperty ReferenceParm Owner / Parent Context Diagnostic — CP60

Status: PREPARED_NOT_RUN. This is a bounded diagnostic under roadmap item 2 (FField/FProperty). The user's UE5.4/5.5 estimate is only the working reference; the shipped engine minor version remains unverified.

## Purpose

CP59 validated the saved +0x38 mask against the pinned EPropertyFlags snapshot and counted exactly 4,828 rows carrying CPF_ReferenceParm. The reference contract comment says CPF_Parm and CPF_OutParm should also be set. CP59's console/report only retained up to 100 example failures, so it did not establish the exact failure population or the owners of those rows.

CP60 independently scans the complete CP37 + CP38 local SQLite field populations and reports:
- the exact 3-bit combination counts for CPF_Parm, CPF_OutParm and CPF_ReturnParm across every CPF_ReferenceParm row;
- canonical vs nested counts and per-FieldClass counts;
- exact owning UObject metadata (source category, object class, name and address);
- for nested fields, the parent FField identity and CP38 parent/slot relation;
- every row violating the pinned implication contract, without a capped example list.

A contract anomaly is reported, not suppressed. If the count is still 4,828 and all context relations resolve, the diagnostic itself exits successfully even when contract-anomaly rows remain. That exit status means the diagnostic is complete, not that the underlying flag contract is satisfied.

## Pinned inputs

CP37 local SQLite:
- Path: `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite`
- Size: 998,715,392 bytes
- SHA-256: `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`
- Tables: `sdk_type`, `sdk_field`; expected 40,639 types and 132,274 canonical fields.

CP38 local SQLite:
- Path: `~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite`
- Size: 53,800,960 bytes
- SHA-256: `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`
- Tables: `sdk_nested_ffield`, `sdk_nested_ffield_relation`; expected 10,784 nested fields and 10,784 parent/slot relations.

Both databases are opened through the pinned CP59 read-only helper and used as independent SQLite connections. The CP60 source deliberately does not attempt a cross-database SQL join:
- canonical Owner: CP37 `sdk_field.owner_type_ref` → `sdk_type.address`;
- nested Owner: CP38 `sdk_nested_ffield.owner_parent_field_ref` → canonical parent FField already loaded from CP37 → parent field's `owner_type_ref` → `sdk_type`;
- CP38 relation `parent_field_ref/slot_offset/nested_field_ref` is cross-checked against the nested FField's Owner parent.

Reference definitions are parsed from the pinned header:
- Repository/path: `UnrealEngine/UnrealEngine/Engine/Source/Runtime/CoreUObject/Public/UObject/ObjectMacros.h`
- Commit: `57158df66100894d30bfab1ef1050c8ca62b4707`
- Git blob: `4356a27f915d034143c55e2be691a0823c7ffdb5`
- Required numeric values are independently checked for CPF_Parm, CPF_OutParm, CPF_ReturnParm and CPF_ReferenceParm.

The CP59 helper module is downloaded separately and verified:
- Commit: `d28be40b8686f6be906a8241c247431e536afdd8`
- Git blob: `d3ddfe7dbcc8a0811ac642bcc143c89c00a811fc`

## CP60 source and runner

- Source: `archive/source/tools/core_sdk_explorer/fproperty_referenceparm_owner_context_cp60.py`
- Source commit: `82cc29797b02f2d33d9925bfe2d9b691e17670a0`
- Source blob: `f6a0e4c6e9bd0a5d8704a18a21a51da75d09c87a`
- Runner: `archive/source/tools/core_sdk_explorer/fproperty_referenceparm_owner_context_cp60_runner.py`
- Final runner commit: `f3bb874400a84d1a6af74b0329c842ac2bad263b`
- Runner blob: `586b51b71a2f6219ea326852bf53aa16229adcba`

The runner pins both Python sources and the external header; it compiles both Python files, runs the CP60 synthetic self-tests, executes the SQLite-only diagnostic, then archives the full report, terminal log and finalization receipt with Git blob and byte-for-byte readback checks. It also checks the repository root, unchanged `j.txt` blob and non-truncated recursive tree.

## Pre-run verification

- CP60 source py_compile: PASS.
- CP60 runner py_compile: PASS.
- Runner module initialization: PASS (including helper path initialization).
- CP60 synthetic SQLite tests: 22/22 PASS, including 4 negative cases. The fixtures use separate CP37/CP38 connections and exercise canonical Owner resolution, nested parent/slot resolution, flag combinations, owner grouping, and rejection of missing Owner/relations.
- The exact source and runner blobs were fetched back from GitHub and compared to the locally checked source/runner content.
- The actual CP37/CP38 audit has NOT been run in this preparation. No exact anomaly total or owner distribution is claimed.

## Safety and interpretation gates

Read-only CP37/CP38 SQLite only; no core mmap/read, new core capture, live-process access, IDA access, game-memory write or SQLite mutation. All expected 143,058 FField rows are consumed. CP60 does not rename flags, promote member offsets, or declare the shipping fork byte-identical to the pinned header.

`FPropertyLayoutValidated=NO` remains. Roadmap item 2 stays OPEN; UFunction/item 3 and IDA association remain blocked until the full FField/FProperty layout gates are satisfied.

## Exact macOS Terminal command

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/f3bb874400a84d1a6af74b0329c842ac2bad263b/archive/source/tools/core_sdk_explorer/fproperty_referenceparm_owner_context_cp60_runner.py -o /tmp/sp_cp60_runner.py && python3 /tmp/sp_cp60_runner.py
```

Prepared, not run on the user's Mac. Do not rerun CP59. Review the CP60 report to determine whether ReferenceParm rows are UFunction-owned, ordinary property-owned, nested-container children, or a mixture before deciding on any semantic interpretation.
