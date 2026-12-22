# Silver Palace FProperty header candidate discrimination — CP63

Status: **COMPLETE — USER-RUN PASS**. CP63 has executed against the saved CP37/CP38 SQLite indexes. It falsified the captured-slot hypotheses `+0x34=ArrayDim` and `+0x40=RepIndex`; it did not assign replacement member names. `+0x44` remains an unpromoted `Offset_Internal` candidate. `FPropertyLayoutValidated=NO` remains.

## Purpose

Discriminate two explicit candidate mappings using only the already saved CP37 and CP38 SQLite indexes:

- \`+0x34 -> FProperty::ArrayDim\`
- \`+0x40 -> FProperty::RepIndex\`

This is not a general member-layout reconstruction. A falsified slot hypothesis does not assign that slot another member name. The third slot \`+0x44\` remains an \`Offset_Internal\` candidate and is deliberately not promoted by CP63.

## Why these hypotheses are testable

Earlier CP58 directly reconciled the common scalar window at all 143,058 known canonical+nested FField addresses. It reported:

- \`+0x34=0\` for 143,058/143,058 fields.
- \`+0x40=0\` for 143,058/143,058 fields.
- \`+0x30\` values positive for all 143,058 fields; they remain ElementSize-like candidates.
- \`+0x44\` nonnegative for all 143,058 fields; it remains an Offset_Internal candidate.
- Owner-bound profile for +0x44: PASS 12,845; FAIL 1 (PropertyCollector synthetic-owner exception); NO_SIZE 19,880.

CP63 does not reread the core. It verifies CP37/CP38 identity and repeats the candidate checks against saved metadata.

## Pinned upstream evidence

Repository: \`UnrealEngine/UnrealEngine\`, commit \`57158df66100894d30bfab1ef1050c8ca62b4707\`.

| Source file | Git blob |
|---|---|
| \`Engine/Source/Runtime/CoreUObject/Public/UObject/UnrealType.h\` | \`6390b9fba64668ba1123cc6667759b5e9a5ed885\` |
| \`Engine/Source/Runtime/CoreUObject/Private/UObject/Class.cpp\` | \`0daf1bcff30958cf04e8021054027cb054834e54\` |
| \`Engine/Source/Runtime/CoreUObject/Public/UObject/ObjectMacros.h\` | \`4356a27f915d034143c55e2be691a0823c7ffdb5\` |

Relevant source contracts:

- \`FProperty::ArrayDim\` is an \`int32\` at \`UnrealType.h:193\`; the consteval constructor copies \`InParams.ArrayDim\` at line 281.
- \`FProperty::GetSize()\` returns \`ArrayDim * GetElementSize()\` at line 1225. A usable array dimension must be positive.
- \`FProperty::RepIndex\` is \`uint16\` at line 198.
- \`CPF_Net\` is \`0x20\` in the pinned \`ObjectMacros.h\` enum (line 440).
- \`Class.cpp:5683-5690\` selects properties owned by the class whose flags include \`CPF_Net\`; non-native class properties are sorted by offset at lines 5713-5728; line 5734 assigns \`RepIndex\` from the current \`ClassReps.Num()\`; lines 5735-5738 append one record for each \`ArrayDim\` entry. Therefore direct replicated properties within one UCLASS owner must not share the same RepIndex, and candidate values must fit uint16.

These declarations and implementations belong to the pinned public upstream snapshot. The exact source revision shipped by Silver Palace has not been proven identical. CP63 verifies the immutable source blobs before using them as a reference, but captured-build outcomes remain empirical.

## CP63 checks

### +0x34 / ArrayDim candidate

- Load all 132,274 CP37 canonical FFields and 10,784 CP38 nested FFields.
- Resolve \`+0x34\` from the saved candidate metadata (CP37 raw column fallback where appropriate).
- Confirm an ElementSize candidate exists and is positive for every row, as established by CP58.
- Count zero, positive and negative +0x34 values.
- Any zero or negative row falsifies the hypothesis that this slot universally stores a usable \`ArrayDim\`. CP63 does not guess what the slot stores instead.

### +0x40 / RepIndex candidate

- Parse the full pinned \`EPropertyFlags\` block and require \`CPF_Net=0x20\`; CP59 established 270 rows with this mask across the complete saved population.
- Load CP37 canonical and CP38 nested +0x40 candidates, and require the complete 143,058-row population.
- Resolve canonical \`CPF_Net\` owner references through CP37 \`sdk_type\`. Count all owner source categories; perform RepIndex uniqueness checks only for canonical fields whose owner source category is \`UCLASS\`. Nested rows and non-UCLASS owner categories are reported separately, not silently folded into class groups.
- Check candidate values against the full \`uint16\` range; do not truncate upper bits.
- Where one UCLASS owns multiple canonical \`CPF_Net\` properties, test for duplicate candidate indexes. Any duplicate among a multi-property owner contradicts the pinned assignment contract and falsifies \`+0x40=RepIndex\`.
- A unique or empty comparison population is **not** affirmative proof of the member mapping.

### +0x44 / Offset_Internal candidate

CP63 reports nonnegative, negative and missing saved candidate counts but does not rename or promote this field. CP58’s owner-size control profile and the pinned \`UnrealType.h\` access/bounds contract remain supporting context only. The PropertyCollector exception from CP56 stays explicit.

## Exact saved inputs and scope

| Input | Local path | Bytes | SHA-256 |
|---|---|---:|---|
| CP37 Property Navigator | \`~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite\` | 998,715,392 | \`20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0\` |
| CP38 Nested FFields | \`~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite\` | 53,800,960 | \`17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd\` |

Expected tables:
- CP37 \`sdk_type=40,639\`, \`sdk_field=132,274\`, \`sdk_property_ref=234,149\`.
- CP38 \`sdk_nested_ffield=10,784\`, \`sdk_nested_ffield_relation=10,784\`.

Both SQLite databases are opened with URI \`mode=ro\`, \`PRAGMA query_only=ON\`, and \`PRAGMA integrity_check\`. No database writes occur. No core reads, new capture, live-process access, IDA access, or game-memory writes occur.

## Immutable CP63 source and runner

Source:
- \`archive/source/tools/core_sdk_explorer/fproperty_header_candidate_discrimination_cp63.py\`
- Commit: \`9fdd2bb59525908261934a2043674e1c745140b3\`
- Git blob: \`85637ba87a45cb399e879880478d50a5db77c9fb\`
- Self-tests: 19 cases (includes parser, positive/negative hypothesis and duplicate-index checks).

Runner:
- \`archive/source/tools/core_sdk_explorer/fproperty_header_candidate_discrimination_cp63_runner.py\`
- Commit: \`aef4860af8d6702ed888c24f02a3684875363b22\`
- Git blob: \`5661b6d6a93bf8c40323878ca535399181314be4\`
- Pins the source Git blob and all three upstream Git blobs. It downloads and verifies them, runs \`py_compile\` and all 19 self-tests before opening either SQLite database, then archives the full report, terminal log and finalization receipt under \`archive/reports/probes/\` with Git blob and byte-for-byte readback checks. It also checks root layout, unchanged \`j.txt\`, and a complete non-truncated recursive tree.

## Exact macOS Terminal command

\`\`\`bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/aef4860af8d6702ed888c24f02a3684875363b22/archive/source/tools/core_sdk_explorer/fproperty_header_candidate_discrimination_cp63_runner.py -o /tmp/sp_cp63_runner.py && python3 /tmp/sp_cp63_runner.py
\`\`\`

**RUN COMPLETE.** The exact user-run transcript and full report have been archived. Runner markers: `PY_COMPILE=PASS`, `CP63_SELF_TEST_CASES=19`, `CP63_AUDIT_EXIT=0`, `CP63_FAILURE_ROWS=0`, `PROBE_EXIT_STATUS=0`, `GITHUB_ARCHIVE_STATUS=SUCCESS`.

## Stage-2 gate unchanged

Even a clean CP63 result discriminates only these candidate slots. Keep \`FPropertyLayoutValidated=NO\` and roadmap item 2 OPEN until the remaining common-header and subclass payload gates close. Do not start UFunction/item 3 or IDA association.


## Actual CP63 run — 2026-12-22

Run tag: `20261222_070950_93420`.

| Gate | Result |
|---|---:|
| Immutable source + pinned upstream blobs | VERIFIED |
| `py_compile` | PASS |
| Self-tests | 19/19 PASS (2 negative cases) |
| CP37/CP38 audit | PASS |
| Failure rows | 0 |
| Probe exit | 0 |
| GitHub auto-archive + readback | SUCCESS |

### Captured-slot findings

- `+0x34`: 143,058/143,058 zero; positive 0; negative 0. Since the pinned `FProperty::GetSize()` contract multiplies by a positive `ArrayDim`, `+0x34=ArrayDim` is **FALSIFIED** for this captured candidate population. `+0x30` was positive in 143,058/143,058 rows and remains an ElementSize-like candidate. No replacement name is assigned to `+0x34`.
- `+0x40`: 143,058/143,058 zero. The audit found 270 canonical `CPF_Net=0x20` rows, all with UCLASS owners; 52 owner groups, including 33 multi-property groups, had 218 duplicate candidate-index collisions. All candidate values were in uint16 range, but the repeated zero indexes contradict the pinned `Class.cpp` distinct-`RepIndex` assignment contract. `+0x40=RepIndex` is **FALSIFIED** for this captured candidate population. No replacement name is assigned.
- `+0x44`: nonnegative 143,058/143,058; negative 0; missing 0. CP63 retains it only as an `Offset_Internal` candidate, not a confirmed member mapping. CP58 owner-bounds profile remains PASS 12,845 / FAIL 1 (PropertyCollector synthetic-owner exception) / NO_SIZE 19,880.

The upstream snapshot is pinned at `57158df66100894d30bfab1ef1050c8ca62b4707`; it is a reference contract, not proof the game's fork is identical. A falsified slot candidate does not prove which member is stored there. No raw flags or values were modified.

### Archived artifacts

- Full report: [CP63 report](https://github.com/skirkzhdimenya-source/neznay/blob/main/archive/reports/probes/SilverPalace_FProperty_Header_Candidate_CP63_20261222_070950_93420.txt) — 18,087 bytes; SHA-256 `2e6d2ad2ccc6b696e8a2078204bbb8d88d6e6a7f147f583c090c2ca55c986b57`; Git blob `fa5b0de15cec716a8a06b7254565e2202b60f23b`.
- Runner terminal log: [CP63 terminal log](https://github.com/skirkzhdimenya-source/neznay/blob/main/archive/reports/probes/SilverPalace_FProperty_Header_Candidate_CP63_Terminal_20261222_070950_93420.txt) — 3,269 bytes; SHA-256 `ef0eb7f1f0aac28d59142c83f964b10eed19134dfec1e6bab1f6806b118e3971`; Git blob `9b4e959236f73cf75722beab5ecec9e6e4433eb2`.
- Finalization receipt: [CP63 finalization receipt](https://github.com/skirkzhdimenya-source/neznay/blob/main/archive/reports/probes/SilverPalace_FProperty_Header_Candidate_CP63_Finalization_20261222_070950_93420.txt) — 1,594 bytes; Git blob `2f7dbda7603e3e8706aa1bb9de216c4ef2f7cc31`.
- User-pasted transcript is saved separately as a normalized Chat Receipt, not a byte-identical local log.

The pre-archive existence checks returned HTTP 404 because those timestamped files did not yet exist; subsequent upload, Git blob checks and readbacks succeeded. Stage 2 remains OPEN: `FPropertyLayoutValidated=NO`. UFunction and IDA remain blocked.
