# Silver Palace FProperty ReferenceParm Owner / Parent Context Diagnostic — CP60

Status: EXECUTED; source-origin review completed on 2026-12-22. The 119 missing-both rows match the pinned Kismet local-array path; the 22 missing-OutParm rows match the UHT Net/RPC const-reference path conditionally, pending per-owner FUNC_Net verification. Roadmap item 2 remains open.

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
- Source commit: `996f7a93678a84d095781e44ee0a25c6bb87dc32`
- Source blob: `5987e72f12924b19a5347bcd5b0c5feafdd20536`
- Runner: `archive/source/tools/core_sdk_explorer/fproperty_referenceparm_owner_context_cp60_runner.py`
- Final runner commit: `2d109fbeee15f352a451b538501d845e4fd4692c`
- Runner blob: `23312a413592fe54e3f33900699b100ee923ef4f`

The runner pins both Python sources and the external header; it compiles both Python files, runs the CP60 synthetic self-tests, executes the SQLite-only diagnostic, then archives the full report, terminal log and finalization receipt with Git blob and byte-for-byte readback checks. It also checks the repository root, unchanged `j.txt` blob and non-truncated recursive tree.

## Pre-run verification

- CP60 source py_compile: PASS.
- CP60 runner py_compile: PASS.
- Runner module initialization: PASS (including helper path initialization).
- The first actual user invocation is documented below. Its py_compile passed, but the self-test stopped at the first header fixture because it contained only five enum entries while the shared CP59 parser requires at least 45. Therefore no CP60 test-suite pass or database audit was obtained from that run.
- The corrected source now creates a 45-entry one-hot synthetic enum fixture and mutates CPF_Parm to a wrong value for the negative case. A separate local parser-fixture check passed (45 entries, 44 nonzero unique bits, valid parse, negative mutation reaches the flag-value check); this is not represented as a full CP60 self-test run.
- The corrected immutable source and runner have been fetched back from GitHub and their blobs verified. The corrected runner will compile both modules and run the complete self-test suite before opening the databases.
- The actual CP37/CP38 audit has NOT been run. No exact anomaly total or owner distribution is claimed.

## First actual user invocation — preflight self-test failure (2026-12-22)

Run tag: \`20261222_054523_62883\`.

- GitHub authentication, repository invariants, CP60 source download, CP59 helper download and pinned ObjectMacros header download all passed.
- Both Python modules passed \`py_compile\` (2/2).
- \`CP60_SELF_TEST_EXIT=1\` on the first synthetic header parse: \`RuntimeError: Unexpectedly small EPropertyFlags enum: 5 entries\`. The CP60 test fixture contained only the four required flags plus \`CPF_None\`, while the shared CP59 parser correctly requires at least 45 enum entries.
- This occurred before either CP37 or CP38 SQLite database was opened. No CP60 audit, owner classification, core read, process access, IDA operation or game write occurred. No database or flag conclusion is drawn from this failed invocation.
- The runner archived and read back the short precheck report (blob \`8fcd070c59ea56bf5b16058fef5c1158685778b7\`), terminal log (blob \`c042cebe4f9ec487dfe01db2ec0af27cb876b331\`) and failure finalization receipt (blob \`c549a8a596f9b0a3dfd170e63d755d272e9e935c\`).
- The exact user-pasted terminal transcript is separately preserved as a normalized Chat Receipt, not represented as a byte-identical local terminal file: \`archive/reports/probes/SilverPalace_FProperty_ReferenceParm_Owner_Context_CP60_Failed_Run_Chat_Receipt_20261222_054523_62883.txt\`, blob \`0103887a73b176366ea36b7f5074250ede317fcf\`.
- At failure finalization, root was exactly \`archive/\` + \`j.txt\`; \`j.txt\` blob remained \`14e89f27bdb478bc3e0357b42366823d5b2cc785\`; recursive tree \`truncated=false\`.

## Correction prepared — parser-compatible test fixture

- Corrected source commit/blob: \`996f7a93678a84d095781e44ee0a25c6bb87dc32\` / \`5987e72f12924b19a5347bcd5b0c5feafdd20536\`.
- Corrected runner commit/blob: \`2d109fbeee15f352a451b538501d845e4fd4692c\` / \`23312a413592fe54e3f33900699b100ee923ef4f\`.
- The CP60 fixture now contains 45 distinct enum entries including \`CPF_None\` and the four required parameter flags. The extra synthetic bits are one-hot and avoid bit positions 6, 7, 8, 10 and 27. The negative fixture is derived from the valid 45-entry header by changing only \`CPF_Parm\` from \`0x80\` to \`0x40\`; bit 6 is reserved in the fixture so the parser does not fail early on a duplicate bit.
- The production parser's minimum-entry rule was not weakened. An isolated fixture check confirmed 45 entries, 44 unique nonzero bits, a valid positive parse, and a negative parse that reaches the expected required-flag value mismatch. In addition, an independent local Python harness reproduced the CP60 self-test logic and separate synthetic CP37/CP38 SQLite paths: 23/23 checks passed, including the four database-relationship negative cases. This harness is not represented as an execution of the exact pinned script or the user's macOS runner; the corrected exact-source run remains pending.
- The corrected runner pins the corrected source blob and continues to pin the CP59 helper and ObjectMacros header. It will run \`py_compile\` on both files and then all 23 self-tests before opening CP37/CP38.
- The corrected Mac-side compile/self-test and actual database audit remain NOT RUN.

## Safety and interpretation gates

Read-only CP37/CP38 SQLite only; no core mmap/read, new core capture, live-process access, IDA access, game-memory write or SQLite mutation. All expected 143,058 FField rows are consumed. CP60 does not rename flags, promote member offsets, or declare the shipping fork byte-identical to the pinned header.

`FPropertyLayoutValidated=NO` remains. Roadmap item 2 stays OPEN; UFunction/item 3 and IDA association remain blocked until the full FField/FProperty layout gates are satisfied.

## Exact macOS Terminal command

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/2d109fbeee15f352a451b538501d845e4fd4692c/archive/source/tools/core_sdk_explorer/fproperty_referenceparm_owner_context_cp60_runner.py -o /tmp/sp_cp60_runner.py && python3 /tmp/sp_cp60_runner.py
```

Corrected revision prepared, not yet run on the user's Mac. Do not rerun CP59. Review the CP60 report to determine whether ReferenceParm rows are UFunction-owned, ordinary property-owned, nested-container children, or a mixture before deciding on any semantic interpretation.


## Actual CP60 user execution — run tag 20261222_055708_67488 (2026-12-22)

The corrected runner was executed on the user's Mac. This supersedes the earlier "corrected but not run" status above.

### Execution and input verification

- Runner exit: 0. Both Python modules passed `py_compile` (2/2).
- Exact CP60 self-test: PASS, 23/23; four negative cases passed.
- CP60 audit exit: 0; consistency status PASS.
- CP37 SHA-256 matched the pinned value: `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`.
- CP38 SHA-256 matched the pinned value: `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`.
- Exact `CPF_ReferenceParm` population: 4,828, matching CP59. All 4,828 are canonical CP37 rows; none are CP38 nested rows.
- The full report contains 659,348 bytes; SHA-256 `29c27d03b107709bae4007ddaa309be839bc78794afe49095b3c0e0b6804d10d`; Git blob `ae2ad69334ba86314718d45931a5b333063afdcb`.
- Runner archived and read back the report, terminal log and finalization receipt. The final tree had 544 entries, was not truncated, root was exactly `archive/` + `j.txt`, and `j.txt` remained blob `14e89f27bdb478bc3e0357b42366823d5b2cc785`.

### Exact result

Flag combinations across the 4,828 ReferenceParm rows:

- `Parm=0, OutParm=0, ReturnParm=0`: 119.
- `Parm=1, OutParm=0, ReturnParm=0`: 22.
- `Parm=1, OutParm=1, ReturnParm=0`: 4,556.
- `Parm=1, OutParm=1, ReturnParm=1`: 131.

Therefore 4,687 satisfy the pinned header's companion-flag expectation; 141 violate it (119 missing both Parm and OutParm; 22 missing OutParm only). No anomalous row sets ReturnParm.

### Owner / field classification of all 141 anomalies

- All 141 are canonical FProperties owned by a `UFUNCTION` / `Function` object. The 141 rows span 84 distinct owner Function addresses / anomaly owner-context groups. Every row has full owner identity; none requires a nested-parent or slot context.
- The 119 rows missing both Parm and OutParm are all `ArrayProperty`. Their names fall into compiler-generated naming patterns: 52 `K2Node_MakeArray_Array`, 63 `CallFunc_*` outputs/temporaries, and 4 `Temp_object_Variable`. They span 62 distinct owner Functions. Treat "generated locals/temporaries" as a strong naming-based interpretation, not a proven code-generation cause.
- The 22 rows with Parm but no OutParm span 22 distinct owner Functions. They comprise 14 `StructProperty`, 6 `ArrayProperty` and 2 `TextProperty`. Every one also carries `CPF_ConstParm=0x2`; `CPF_Parm=0x80` is set and `CPF_OutParm=0x100` is absent. These are const-qualified reference parameters by the recorded flags, but they still fail the pinned comment's explicit companion-flag expectation.
- The pinned `ObjectMacros.h` comment for `CPF_ReferenceParm=0x08000000` says `CPF_OutParam and CPF_Param should also be set`. The two anomaly populations should remain separate: generated-looking non-Parm ArrayProperties versus ConstParm+Parm function parameters without OutParm. Neither population is suppressed or relabeled.

### Interpretation boundary / next gate

This establishes the exact anomaly count and owner context; it does not prove why the shipped build contains these flag combinations, nor prove the public header is byte-identical to the game's fork. Do not change flags or infer a parser defect from owner names alone. Keep `FPropertyLayoutValidated=NO`, roadmap item 2 OPEN, and UFunction/item 3 plus IDA association blocked. The next step is a bounded explanation of how the two anomaly populations receive these raw flags, still using the existing saved metadata/core evidence only and without live-process, IDA or game writes.


## CP60 source-origin review — 2026-12-22

This review separates the two anomaly populations. It uses pinned upstream code at commit `57158df66100894d30bfab1ef1050c8ca62b4707`; no local database/core reads or mutations were performed in this review.

### 119 fields: local Blueprint arrays — mechanism confirmed

In `KismetCompiler.cpp`, `CreateLocalVariablesForFunction()` creates properties for `Context.Locals` and `Context.EventGraphLocals` by calling `CreatePropertiesFromList()` with `CPF_None` and `bPropertiesAreParameters=true` (lines 1659–1673). In `CreatePropertiesFromList()`, the ArrayProperty branch under that boolean sets `CPF_ReferenceParm`; it adds `CPF_OutParm` only if the incoming mask contains `CPF_Parm` (around lines 1493–1518).

This directly explains the CP60 group: 119/119 are ArrayProperty, have no Parm/OutParm, and have generated-looking local names (52 `K2Node_MakeArray_Array`, 63 `CallFunc_*`, 4 `Temp_object_Variable`). They span 62 owner Functions. They should be distinguished from actual function-parameter contract failures. The generic CP59/CP60 implication count did not separate local properties from CPF_Parm parameters.

Pinned source blob: `dbb43540a49a59d27aa525cdd1ef66026c8a8451`. [KismetCompiler.cpp](https://github.com/UnrealEngine/UnrealEngine/blob/57158df66100894d30bfab1ef1050c8ca62b4707/Engine/Source/Editor/KismetCompiler/Private/KismetCompiler.cpp).

### 22 fields: UHT replicated-parameter path — strong match, owner gate open

At the same commit, `UhtFunctionParser.cs` chooses `ReplicatedParameter` when the owning function has `EFunctionFlags.Net`, and later adds `CPF_Parm` (around lines 628–640). `UhtPropertyParser.cs` adds `CPF_ReferenceParm` without `CPF_OutParm` for the `ReplicatedParameter` category when parsing '&'; the regular parameter path adds `CPF_OutParm` first (around lines 630–660).

This is an exact source mechanism for `Parm=1, ConstParm=1, ReferenceParm=1, OutParm=0`. The 22 CP60 rows have this combination and their owner names resemble RPCs (Server*/Client*/NetMulticast_*). But CP60 did not read/validate UFunction `FunctionFlags`; the names are not proof of `FUNC_Net`. Existing CP39 explicitly left `FunctionFlagsValidated=NO`, so this report labels the RPC explanation a strong match, not a row-level confirmed result.

Pinned blobs: UhtFunctionParser.cs `f6d2e9f16199c744085cf7fe417850d42bd083c3`; UhtPropertyParser.cs `fa93216c695b2bda9a27b3b149570976dc3e57e8`. [Function parser](https://github.com/UnrealEngine/UnrealEngine/blob/57158df66100894d30bfab1ef1050c8ca62b4707/Engine/Source/Programs/Shared/EpicGames.UHT/Parsers/UhtFunctionParser.cs) · [Property parser](https://github.com/UnrealEngine/UnrealEngine/blob/57158df66100894d30bfab1ef1050c8ca62b4707/Engine/Source/Programs/Shared/EpicGames.UHT/Parsers/UhtPropertyParser.cs).

The extra `0x0010000000000000` bit in these rows is `CPF_NativeAccessSpecifierPublic`, not `FUNC_Net`; it does not prove the owner is a Net function.

### Revised interpretation

The 141 literal companion-flag mismatches must remain visible in raw evidence, but they are not one homogeneous defect:
- 119: source-explained local ArrayProperty fields produced by the Blueprint compiler.
- 22: source-matched const-reference RPC parameters, pending owner `FUNC_Net` verification.

Do not suppress or rewrite any flag. `FPropertyLayoutValidated=NO`; item 2 remains OPEN. UFunction/item 3 and IDA association are not started by this review. A later permitted owner-flag check is still needed for the 22 rows.


Source review report: `archive/reports/probes/SilverPalace_FProperty_ReferenceParm_Origin_Source_Analysis_20261222.txt`.
