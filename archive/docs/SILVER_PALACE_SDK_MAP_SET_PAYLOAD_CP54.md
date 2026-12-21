# Silver Palace MapProperty / SetProperty payload correlation — CP54

Status: **PREPARED_NOT_RUN**. This is a bounded offline audit under roadmap item 2 (FField/FProperty). It does not declare any payload member names and does not authorize UFunction work.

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
