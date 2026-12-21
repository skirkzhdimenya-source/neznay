# Silver Palace MapProperty / SetProperty payload correlation — CP54

Status: **COMPLETE — actual user run archived (2026-12-21)**. This is a bounded offline audit under roadmap item 2 (FField/FProperty). It does not declare any payload member names and does not authorize UFunction work.

## Purpose

Examine the opaque numeric qwords adjacent to already validated MapProperty and SetProperty nested-child references. Split each qword into low/high 32-bit halves, then compare those halves numerically against the parent's +0x30 ElementSize candidate and the +0x30_i32 ElementSize candidates of its exact CP38 child FFields.

The audit is intentionally correlation-only. A numeric equality is recorded as evidence, not as proof that a half is ValueOffset, ElementSize, Alignment, HashNextIdOffset, HashIndexOffset, or any other C++ member. No semantic member names or pointer roles are promoted.

Epic's public UE5.8 API documents FMapProperty's KeyProp, ValueProp and MapLayout, and FSetProperty's ElementProp and SetLayout. This provides conceptual reason to investigate child links and layout payloads, but is not treated as evidence that Silver Palace uses identical offsets, layout packing, or engine version. References:
- https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/FMapProperty
- https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/FSetProperty

## Inputs and provenance

The audit accepts only the existing CP37 and CP38 SQLite indexes. It verifies exact sizes, SHA-256 digests, schema versions, provenance hashes and row counts, then opens both databases with SQLite `mode=ro` and `PRAGMA query_only=ON`.

| Input | Default path | Bytes | SHA-256 |
|---|---|---:|---|
| CP37 Property Navigator | ~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite | 998,715,392 | 20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0 |
| CP38 Nested FFields | ~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite | 53,800,960 | 17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd |

Expected manifests: CP37 40,639 SDK types, 132,274 fields, 234,149 typed references; CP38 10,784 nested FFields and 10,784 nested relations. CP37 source CP32 SHA-256: a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478. CP37 sidecar provenance SHA-256: 9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673.

## Exact population and slots

| Parent class | Parent rows | Nested child relations | Raw qword payload slots to examine |
|---|---:|---|---|
| MapProperty | 1,690 | +0x70 and +0x78, one exact child at each slot | +0x80 and +0x88 |
| SetProperty | 336 | +0x70, one exact child | +0x78, +0x80 and +0x88 |

The audit revalidates the 3,716 targeted CP38 relations against:
- CP37 parent address/class/name and exact raw pointer qword at the relation slot;
- the corresponding CP38 child row and class/name;
- child Owner tag 0 and exact parent pointer in both row columns and saved metadata;
- the nested FField candidate role and the expected CP38 validation status.

For each parent it records the parent +0x30 candidate, each child +0x30_i32 candidate, the raw payload qwords, and the low/high uint32 halves. It computes equality counts against the parent size, individual child-size candidates, sum of available child-size candidates, and maximum child-size candidate. These are numeric comparisons only.

## Output and interpretation

The report includes:
- exact population counts and relation/name-rule distributions;
- zero/nonzero/NULL counts, unique raw qword counts and low/high-half cardinalities for every payload slot;
- top raw qword and half-value frequencies;
- numeric-equality counts for every compared candidate;
- unique row-tuple frequencies;
- one JSONL record for every MapProperty and SetProperty parent, retaining parent, child and raw-qword identities.

No pointer dereference, core read, process access, IDA operation or game-memory write occurs. No assumption is made that any raw qword is a pointer. No C++ member names are inferred from offsets or a third-party engine-version layout.

CP53 already established that these raw slots have no typed-relation role in the saved metadata. CP54 preserves that boundary. It does not re-run CP49 BoolProperty, CP49 StructProperty extent, CP51 EnumProperty UnderlyingType or CP52 nested UEnum audits. It does not address the PropertyCollector owner-size exception or the ST_WaterfallSettings_Material_Sewage 200/208 discrepancy.

## Immutable source and runner

Audit source commit: 8f49867ac80b602b56fb251bd5a0bf55c0114f73
Audit source Git blob: b21b65512affa0e6620980fac5098e75ae706bab

Runner commit: bba90a448255c88a7c01b10ab2f2e922ac79a7a9
Runner Git blob: dc8c615539afd2259a1f93b1a87f5eeea8f42c54

## Run

Use this immutable command in macOS Terminal:

    curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/bba90a448255c88a7c01b10ab2f2e922ac79a7a9/archive/source/tools/core_sdk_explorer/map_set_payload_audit_cp54_runner.py -o /tmp/sp_cp54_runner.py && python3 /tmp/sp_cp54_runner.py

The runner verifies GitHub CLI authentication and repository invariants, downloads the pinned source file, checks its exact Git blob, executes py_compile and 10 self-tests, runs the read-only SQLite audit, then archives the full report, terminal log and finalization receipt in archive/reports/probes/. For each archive artifact it checks both the Git blob and byte-for-byte readback. It verifies root entries remain exactly archive/ and j.txt, j.txt retains blob 764560bad2fc698e137162ce0f6295f567d1f178, and the recursive tree is not truncated.

**Prepared only.** The runner was compiled in the authoring environment. A locally authored draft of the audit source passed syntax checking and its 10 self-tests; the exact committed source is independently hash-pinned, and the runner will compile and execute the 10 self-tests against those exact bytes on the user's Mac before starting the audit. The SQLite audit has not been run. FPropertyLayoutValidated=NO; UFunction/item 3 remains blocked.


## Actual user run — CP54 COMPLETE (2026-12-21)

Run tag: `20261221_181508_47519`.

- Exact pinned source commit/blob: `8f49867ac80b602b56fb251bd5a0bf55c0114f73` / `b21b65512affa0e6620980fac5098e75ae706bab`.
- py_compile PASS; 10/10 self-tests PASS; audit exit=0; runner exit=0; `CP54_CONSISTENCY_STATUS=PASS`; `CP54_STATUS=OFFLINE_MAP_SET_PAYLOAD_AUDIT_COMPLETE`; GitHub archive SUCCESS.
- CP37/CP38 read-only/query-only audit: 1,690 MapProperty parents, 336 SetProperty parents, 3,716 nested relations revalidated, zero relation failures. No core reads, live process, IDA or game-memory writes in CP54.
- All parent +0x30 ElementSize candidates are 80: MapProperty 1,690/1,690 and SetProperty 336/336.
- Map payload slots are nonzero/non-null on every row. +0x80 has 131 unique qwords (11 unique low halves, 79 high halves); +0x88 has 99 unique qwords (79 low halves, 80 high halves). +0x88.low equals +0x80.high + 4 for 1,690/1,690. +0x88.high equals +0x80.high + 8 for 1,629 rows and +16 for 61 rows.
- Set payload slots are nonzero/non-null on every row. +0x78: 15 unique qwords; +0x80: 19; +0x88: 15.
- Independent parsing of all 2,026 JSONL parent records shows a captured-build layout pattern consistent with Epic's documented FScriptSetLayout / FScriptSparseArrayLayout:
  - SetProperty +0x70 is the exact ElementProp child relation.
  - Five consecutive 32-bit values starting +0x78 map with high confidence to `HashNextIdOffset`, `HashIndexOffset`, `Size`, `SparseArrayLayout.Alignment`, `SparseArrayLayout.Size`.
  - Across all 336 sets: HashNextIdOffset = Align(child ElementSize, 4) (336/336); HashIndexOffset = HashNextIdOffset + 4 (336/336); Size = Align(HashNextIdOffset + 8, Alignment) (336/336); SparseArrayLayout.Size = Size (336/336).
  - The 33 rows where HashNextIdOffset differs from child ElementSize are EnumProperty children with ElementSize=1; their stored offset is 4. This is consistent with the 4-byte alignment of the hash-next ID. It is an explained class-specific case, not a relation failure.
  - Alignment values: 4 on 204 rows, 8 on 131, 16 on 1. The 16-alignment StructProperty row produces Size=208 for child ElementSize 192.
- MapProperty fields +0x70/+0x78 are the exact CP38 child relations (KeyProp/ValueProp candidates); payload dwords are strongly consistent with the beginning of documented FScriptMapLayout:
  - +0x80.low is the ValueOffset candidate.
  - +0x80.high is the HashNextIdOffset candidate.
  - +0x88.low is the HashIndexOffset candidate = HashNextIdOffset + 4, exactly 1,690/1,690.
  - +0x88.high is the SetLayout.Size candidate; its value equals Align(HashNextIdOffset + 8, PairAlignment) for some alignment in {4,8,16} on every row. The row data alone does not disambiguate the actual alignment where arithmetic permits several values.
  - The nested SetLayout.SparseArrayLayout at MapProperty +0x90 was not read by CP54. Directly validating its Alignment and Size is the next finite probe (CP55).
- This mapping is supported by official API structure members, but the documentation is used as a name dictionary only after the row-complete arithmetic matches. It does not imply all UE versions share these offsets.
  - FMapProperty documents KeyProp, ValueProp and MapLayout: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/FMapProperty
  - FScriptMapLayout documents ValueOffset and SetLayout: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Core/FScriptMapLayout
  - FSetProperty documents ElementProp and SetLayout: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/FSetProperty
  - FScriptSetLayout documents HashIndexOffset, HashNextIdOffset, Size and SparseArrayLayout: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Core/FScriptSetLayout
  - FScriptSparseArrayLayout documents Alignment and Size: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Core/FScriptSparseArrayLayout
- No semantic name is inferred for the unexamined Map +0x90 values. CP54 did not access the core; CP55 is limited to one qword at +0x90 from each of the 1,690 already-known MapProperty source addresses.

### Archived evidence

- Report: `archive/reports/probes/SilverPalace_Map_Set_Payload_CP54_20261221_181508_47519.txt`; 1,771,171 bytes; SHA-256 `df7c2f1ec8ffff2dd69192a89d05239936913a3b69e02b9e650e5b846a990875`; blob `17286f0d8a243b62e4e3c48230851b737d6b71f8`; readback VERIFIED.
- Terminal log: `archive/reports/probes/SilverPalace_Map_Set_Payload_CP54_Terminal_20261221_181508_47519.txt`; 2,890 bytes; SHA-256 `c379489e395aa8da734737deff9f7945683d150dc145c3e9dad9de947783fd32`; blob `e19831ee25d1778c1b2f04845e548ae70c16c803`; readback VERIFIED.
- Finalization receipt: `archive/reports/probes/SilverPalace_Map_Set_Payload_CP54_Finalization_20261221_181508_47519.txt`; 1,186 bytes; SHA-256 `e501ca76f5eaf99161bd702255ac04fd57576927b0f7a15f416098850ad8ab70`; blob `63499205633253444f0fb19239f24460309f7977`; readback VERIFIED.
- User-supplied terminal output, normalized with local account and absolute home paths redacted: `archive/reports/probes/SilverPalace_Map_Set_Payload_CP54_Chat_Receipt_20261221_181508_47519.txt`; blob `bbe8dd5dec59890fa7c5bebd851ae681882e008c`; readback verified after commit.

Runner repository checks: root exactly `archive/` + `j.txt`; j.txt blob `764560bad2fc698e137162ce0f6295f567d1f178` unchanged; final recursive tree 482 entries, `truncated=false`. After the chat receipt commit, main was re-read separately.

**Stage state:** CP54 closes the Map/Set payload-correlation question to the degree stated above, but does not close item 2. `FPropertyLayoutValidated=NO`; PropertyCollector, StructProperty 200/208, other subclass payloads and the Map +0x90 tail remain open. UFunction/item 3 is blocked.
