# Silver Palace FProperty common-header direct reconciliation — CP58

Status: **COMPLETE / PASS — `CP58_STATUS=COMMON_HEADER_RAW_RECONCILIATION_PASS`** (run `20261222_044534_41439`). Report, matching terminal log and finalization receipt are archived; the audit records zero failure rows. `FPropertyLayoutValidated=NO` remains. This is the next bounded probe for roadmap item 2 (FField/FProperty). The user's UE version estimate (5.4/5.5) is recorded as approximate context only; no captured member offset or semantic name is selected from that estimate.

## Purpose

Re-read the common scalar window directly from the existing offline core for every already-known canonical and nested FField. Reconcile those bytes against CP37/CP38 saved candidate values where present, while revalidating each field's existing 0x30-byte header identity:

- CP37 canonical FFields: 132,274 rows; exact FFieldClass, FName and Owner tag 1 / Owner pointer.
- CP38 nested FFields: 10,784 rows; exact FFieldClass, FName and Owner tag 0 / parent FField pointer.
- Exact scalar window: field-relative +0x30..+0x47, 0x18 bytes.
- Decode only as raw candidates: +0x30 u32, +0x34 i32, +0x38 u64, +0x40 u32, +0x44 i32.
- Recheck the previously recorded +0x34 and +0x40 zero populations, raw +0x38 bit/value distributions, +0x30 / +0x44 distributions and CP53 owner-bound profile.
- Preserve the PropertyCollector owner-size exception; do not reinterpret it as a broken ChildProperties chain.

This is a bounded pass over exact addresses in existing CP37/CP38 indexes. It is not a broad core scan. CP15's established FName/FFieldClass decode path is reused; the probe does not traverse target payload pointers.

## Pinned inputs

| Input | Default local path | Bytes | SHA-256 |
|---|---|---:|---|
| CP37 Property Navigator SQLite | ~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite | 998,715,392 | 20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0 |
| CP38 Nested FFields SQLite | ~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite | 53,800,960 | 17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd |
| Existing core | ~/sp.multikey.core | 11,733,532,672 | validated by the pinned CP15 initializer |

The manifests and schema versions are checked; CP37 must contain 40,639 types, 132,274 canonical fields and 234,149 typed references. CP38 must contain 10,784 nested FFields and 10,784 nested relations. Both SQLite inputs are opened read-only with query_only=ON and integrity checks.

## Interpretation boundaries

The official UE 5.5 FProperty API lists members including ArrayDim, ElementSize, PropertyFlags, RepIndex and RepNotifyFunc; that API list does not establish their physical order or offsets in this captured binary. CP58 deliberately compares raw windows without promoting member names from documentation order.

- +0x30 remains an ElementSize-like candidate; CP54/CP55 class-specific Map/Set payload checks are corroborating evidence, not a universal proof.
- +0x34 and +0x40 remain unnamed even if all rows are zero.
- +0x38 remains a raw flags candidate. No CPF names or bit meanings are promoted.
- +0x44 remains an Offset_Internal candidate. The owner-bound check is a consistency check, not proof of exact API spelling.
- No semantic member names are promoted by assuming UE 5.4 or 5.5.

## Acceptance

The runner performs py_compile and the source self-tests before the audit. The audit must then establish:

1. Exact CP37/CP38 file hashes, manifests, schemas, table counts and SQLite integrity.
2. Header identity and Owner relationship checks for all 143,058 known fields.
3. Exact 0x18-byte scalar-window reads for all 143,058 fields, with zero read failures.
4. Saved scalar candidate equality for each non-null CP37/CP38 source value; missing historical candidate values are counted separately rather than invented.
5. The captured +0x34 and +0x40 values are zero for every field.
6. CP53 owner-bound control profile is reproduced: PASS 12,845; FAIL 1 (PropertyCollector); NO_SIZE 19,880.
7. No IDA, live process, new core capture or game-memory writes.

A successful CP58 only reconciles the common raw window. It does not close roadmap item 2 or set FPropertyLayoutValidated=YES. Remaining class-specific payloads and flag semantics still need evidence. UFunction/item 3 and IDA association remain blocked.

## Immutable source and runner

- Source: archive/source/tools/core_sdk_explorer/fproperty_common_header_direct_reconciliation_cp58.py
  - Source commit: 831ba641692a75f9cb34d334c07ba3f692e0a787
  - Git blob: eb7c8f4aecdbf24220bead4b6e23d895d7d05311
- Runner: archive/source/tools/core_sdk_explorer/fproperty_common_header_direct_reconciliation_cp58_runner.py
  - Runner commit: 32e8f769edfc3a0f7553f72b206a0564d4933073
  - Git blob: 250f944e0ae6adc710e6c6f5792ced971a927f98
- Pinned CP15/CP14 dependencies are the same five verified modules at commit 042a1095a7868a31bf49ca9e11f3f27646203dfc.
- The runner checks immutable Git blobs, runs compile/self-tests, executes CP58, then automatically archives report, terminal log and finalization receipt under archive/reports/probes/. It verifies uploaded blob hashes/readback, root layout, unchanged j.txt, and a complete non-truncated recursive tree.

## Exact macOS Terminal command

    curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/32e8f769edfc3a0f7553f72b206a0564d4933073/archive/source/tools/core_sdk_explorer/fproperty_common_header_direct_reconciliation_cp58_runner.py -o /tmp/sp_cp58_runner.py && python3 /tmp/sp_cp58_runner.py

**Prepared, not run.** The source and runner are committed and read back. The user's Mac py_compile, self-tests and actual CP37/CP38/core audit are not yet established. Do not claim a CP58 pass until the user-run transcript confirms it.


## CP58 actual user run — common FProperty header reconciled (2026-12-22)

Run tag: \`20261222_044534_41439\`.

### Execution and integrity

- Runner commit/blob: \`32e8f769edfc3a0f7553f72b206a0564d4933073\` / \`250f944e0ae6adc710e6c6f5792ced971a927f98\`.
- Source commit/blob: \`831ba641692a75f9cb34d334c07ba3f692e0a787\` / \`eb7c8f4aecdbf24220bead4b6e23d895d7d05311\`.
- All five pinned CP15/CP14 dependencies verified; \`py_compile\` passed for all six Python files; CP58 self-tests \`18/18 PASS\`.
- Audit exit 0, runner exit 0, \`CP58_FAILURE_ROWS=0\`, \`CP58_CONSISTENCY_STATUS=PASS\`.
- CP37 SQLite: 998,715,392 bytes; SHA-256 \`20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0\`. Counts: 40,639 types, 132,274 canonical fields, 234,149 typed references.
- CP38 SQLite: 53,800,960 bytes; SHA-256 \`17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd\`. Counts: 10,784 nested FFields and 10,784 nested relations.
- Existing \`~/sp.multikey.core\` only: 11,733,532,672 bytes, 9,736 segments, slide \`0x4D0000\`; read-only mmap.

### Direct core reconciliation

- Canonical rows: 132,274; nested rows: 10,784; total: 143,058.
- Exact FField header identity and Owner relationship checks: 143,058/143,058.
- Exact 0x18-byte scalar window reads at field+0x30: 143,058/143,058; read failures 0.
- Saved CP37/CP38 candidate values matched direct core bytes for all five slots, no missing comparisons: +0x30 143,058; +0x34 143,058; +0x38 143,058; +0x40 143,058; +0x44 143,058. Total comparisons: 715,290; mismatches 0.
- +0x34 zero: 143,058/143,058. +0x40 zero: 143,058/143,058.
- Owner-bound control exactly reproduced CP53: PASS 12,845; FAIL 1 (PropertyCollector); NO_SIZE 19,880.
- Core read requests: 393,637, no failures. No new capture, live process, IDA or game-memory writes.

### Interpretation

- +0x30 remains ElementSize-like; captured distributions are class-appropriate (e.g. ArrayProperty=16, MapProperty/SetProperty=80, scalar classes matching their element sizes).
- +0x34/+0x40 remain unnamed zero-valued slots.
- +0x44 remains Offset_Internal candidate; owner bounds are a consistency check, not proof of API spelling.
- +0x38 remains raw 64-bit candidate in this CP58 report. Highest observed bits include 9=112,114; 30=79,510; 36=113,393; 51=111,817; 52=94,917; 56=6,709. The bit-56 pattern is consistent with the UE5.4+ \`CPF_TObjectPtr\` definition; this is a strong EPropertyFlags hypothesis, not a promotion made by CP58. Official UE5.5 FProperty documentation identifies the \`PropertyFlags\` member as \`EPropertyFlags\` and lists ElementSize among FProperty variables: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/UObject/FProperty?application_version=5.5. Engine header reference: https://github.com/UnrealEngine/UnrealEngine/blob/57158df66100894d30bfab1ef1050c8ca62b4707/Engine/Source/Runtime/CoreUObject/Public/UObject/ObjectMacros.h. UE5.4+ bit-56 mapping context: https://github.com/as0ler/skills/blob/892eaf10e2511a3b9409b3628d333dd3ee6d84f5/unreal5/references/flags.md.
- No semantic member names or CPF bit meanings were promoted by CP58.

### Archived artifacts

- Report: \`archive/reports/probes/SilverPalace_FProperty_Common_Header_CP58_20261222_044534_41439.txt\`; 2,680,891 bytes; SHA-256 \`15b0b9671d980d2f32a4a44f208c87db76c562d9c9a19db664a32139b0eb0a41\`; blob \`a84cdcaf615ac27839f8bfa20b620c34969d631c\`.
- Terminal log: \`archive/reports/probes/SilverPalace_FProperty_Common_Header_CP58_Terminal_20261222_044534_41439.txt\`; 2,687,860 bytes; SHA-256 \`8d5349d3a14944231729c2daa73b4d11567f7c1b312ae65a8fa9262208c59c1b\`; blob \`df902b1581c1f866183766299afbf2973cb6bce1\`.
- Finalization receipt: \`archive/reports/probes/SilverPalace_FProperty_Common_Header_CP58_Finalization_20261222_044534_41439.txt\`; 1,294 bytes; SHA-256 \`3165e76f5d407ace94873f428e2a7b3b89d8ab774ecf5fda512142957a79f961\`; blob \`265f3651b89c72cd032043ab0a04bf0dfbabdced\`.
- All three runner artifacts were uploaded and read back successfully; automatic GitHub archival status SUCCESS.
- The supplied \`j.txt\` now includes the terminal transcript prefaced by the shell prompt. The exact runner terminal log is separately archived above, so no duplicate Chat Receipt was created.

**CP58 status: COMPLETE / PASS.** This closes the direct common-window reconciliation only. \`FPropertyLayoutValidated=NO\`; roadmap item 2 remains OPEN; UFunction/item 3 and IDA association remain blocked. Next priority is a complete \`+0x38\` EPropertyFlags mask audit, using the UE5.4/5.5 estimate as context and checking every observed bit rather than promoting names from a few samples.
