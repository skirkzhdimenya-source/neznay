# Silver Palace FProperty Offset_Internal owner-context audit — CP64

Status: **COMPLETE / PASS**. User-run CP64 completed on macOS at tag `20261222_072728_99908`; compile, 21 self-tests, offline CP37/CP38 audit and automatic GitHub archival all passed. `FPropertyLayoutValidated=NO` remains because `+0x44` is supported but not promoted and UFunction parameter-block bounds remain outside this probe.

## Purpose

CP63 falsified the captured-slot hypotheses +0x34=ArrayDim and +0x40=RepIndex. The actual member meaning for either slot remains unknown. CP63 retained +0x44 only as an Offset_Internal candidate.

CP64 does not attempt another positional member-name guess. It audits the candidate +0x44 + ElementSize in the actual CP37 canonical-FField owner context, rechecks the single PropertyCollector bounds exception, and classifies owners for which CP37 has no PropertiesSize candidate.

## Prior evidence and interpretation boundary

CP58 directly reconciled the common scalar window against the existing core for all 143,058 known canonical+nested FField addresses. It recorded the owner-bounds profile for canonical CP37 fields:

| Owner status | Groups |
|---|---:|
| PASS | 12,845 |
| FAIL | 1 |
| NO_SIZE | 19,880 |

The sole FAIL was PropertyCollector: PropertiesSize=1, 30 synthetic linked FFields, maximum candidate end 96. CP56 independently matched its empty USTRUCT(noexport) UnLua marker fingerprint: ScriptStruct /Script/UnLua/PropertyCollector, no SuperStruct, all field names None, offsets zero, 30 fields, expected class histogram, typed refs +0x70=25 and +0x78=2. This is a strong structural explanation for synthetic/transient descriptors, not proof of the exact UnLua commit shipped by Silver Palace.

CP37 intentionally stores properties_size_candidate only from the source metadata of UCLASS/USCRIPTSTRUCT records. NO_SIZE therefore means that this particular storage-size comparison is not applicable from that column; it is not itself a bounds failure. CP64 reports the exact source_category, object_class, owner-group counts, associated field counts and candidate ends for every NO_SIZE class. It does not assume in advance that every such group has the same category, and it does not import or validate UFunction ParmsSize.

## CP64 checks

1. Verify CP37 and CP38 file size, SHA-256, schema, provenance and table counts. Open both databases through SQLite mode=ro, require PRAGMA query_only=ON, and run PRAGMA integrity_check.
2. Load CP37 canonical sdk_field and sdk_type. Require all owner references to resolve. Recompute Offset_Internal candidate + ElementSize candidate bounds using the saved +0x44_i32 and +0x30_u32 columns.
3. Require complete, nonnegative offset coverage, positive ElementSize coverage, no 32-bit end overflow and the exact CP58 owner profile (12,845 PASS / 1 FAIL / 19,880 NO_SIZE). Report PASS groups whose max end equals or is below PropertiesSize.
4. Classify every NO_SIZE owner group by its actual source_category and object_class; also report field counts by category/class, metadata-key frequencies, parameter/size/offset-like metadata keys, max-end percentiles, and a bounded sample. A no-size owner is not a storage-bounds failure.
5. Recompute PropertyCollector directly from CP37: address/name/class/category/path/SuperStruct/PropertiesSize, 30 child fields, exact class histogram, all names None, all candidate offsets zero, all ElementSizes positive, maximum end 96 and one null-terminated Next chain with no cycle. Independently download and fingerprint the immutable CP56 report, then compare its recorded PropertyCollector fingerprint and typed-reference counts.

## Pinned reference material

- UnrealEngine public source commit: 57158df66100894d30bfab1ef1050c8ca62b4707.
- Engine/Source/Runtime/CoreUObject/Public/UObject/UnrealType.h, Git blob 6390b9fba64668ba1123cc6667759b5e9a5ed885.
- The pinned header declares int32 Offset_Internal at line 222; ContainerPtrToValuePtr adds it to the container address at line 759; IsInContainer compares Offset_Internal + GetSize() to the container size at lines 877–882.
- CP56 PropertyCollector reference report: commit 0c0f5efc5bac0045e2bde9a31c7960b69aed89a5, 17,553 bytes, SHA-256 e0076f0fa3cacf6785e39ff5301b918401c2ee582fce3a63af03c3a2de8df33f, Git blob 23bfae08d828a61f6df2e668bf6dc6627340a653.

The pinned upstream Unreal source is a behavior reference, not proof that the game fork has identical source revision or member layout. Matching owner-bound arithmetic is supporting evidence for +0x44, not enough to promote the captured slot to a confirmed field name.

## Exact inputs and scope

| Input | Local path | Bytes | SHA-256 |
|---|---|---:|---|
| CP37 | ~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite | 998,715,392 | 20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0 |
| CP38 | ~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite | 53,800,960 | 17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd |

Expected CP37 counts: 40,639 sdk_type / 132,274 sdk_field / 234,149 sdk_property_ref. Expected CP38 counts: 10,784 sdk_nested_ffield / 10,784 sdk_nested_ffield_relation. The CP38 database is verified for provenance/integrity as a stage input; the +0x44 owner-size grouping in this probe applies only to canonical CP37 fields, matching CP58 owner-bound population definition.

Scope: READ_ONLY_CP37_CP38_SQLITE_ONLY. No core read, new capture, live process, IDA access, game-memory write or SQLite database write. No UFunction stage work; no ParmsSize import or promotion.

## Immutable source and runner

Source: archive/source/tools/core_sdk_explorer/fproperty_offset_internal_owner_bounds_audit_cp64.py

- Commit: 22ed1127f51a28fe51c399078c2a2723f52df355
- Git blob: bd03679ac22e48388f94d7a47a3fa3fdc6b94b9c
- Self-test suite: 21 cases.

Runner: archive/source/tools/core_sdk_explorer/fproperty_offset_internal_owner_bounds_audit_cp64_runner.py

- Commit: 625e8dc0bf125c9acb2f15cc4bf564a61f8133c2
- Git blob: 26aec9847bdf7504b98a1d32b58d80b4bf8759ff
- Pins the exact source, the UnrealType.h upstream Git blob and the immutable CP56 report. It requires py_compile and the explicit 21-case self-test marker before reading either SQLite database. It then archives the full report, terminal log and finalization receipt and verifies Git blobs, byte readback and repository invariants.

## Exact macOS Terminal command

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/625e8dc0bf125c9acb2f15cc4bf564a61f8133c2/archive/source/tools/core_sdk_explorer/fproperty_offset_internal_owner_bounds_audit_cp64_runner.py -o /tmp/sp_cp64_runner.py && python3 /tmp/sp_cp64_runner.py
```

**PREPARED_NOT_RUN.** The current assistant environment has not executed CP64 py_compile, its self-tests or the CP37/CP38 audit. Do not treat any CP64 status as passed until the user-run transcript and archived full report are inspected.

## Stage-2 gate unchanged

Even if CP64 confirms that +0x44 + ElementSize fits every applicable sized owner and reproduces the PropertyCollector synthetic exception, the captured +0x44=Offset_Internal mapping remains supported but not promoted until independently tied to the target-build member. FPropertyLayoutValidated=NO; roadmap item 2 remains OPEN. Do not begin UFunction/item 3 or IDA association.
## CP64 actual user run — Offset_Internal owner-context audit COMPLETE (2026-12-22)

Run tag: `20261222_072728_99908`.

### Execution and integrity

- CP64 source commit/blob: `22ed1127f51a28fe51c399078c2a2723f52df355` / `bd03679ac22e48388f94d7a47a3fa3fdc6b94b9c`; download verified.
- UnrealType.h reference commit/blob: `57158df66100894d30bfab1ef1050c8ca62b4707` / `6390b9fba64668ba1123cc6667759b5e9a5ed885`; download verified.
- CP56 PropertyCollector reference report commit/blob: `0c0f5efc5bac0045e2bde9a31c7960b69aed89a5` / `23bfae08d828a61f6df2e668bf6dc6627340a653`; 17,553 bytes, SHA-256 `e0076f0fa3cacf6785e39ff5301b918401c2ee582fce3a63af03c3a2de8df33f`; download verified.
- `py_compile=PASS`; self-tests `21/21 PASS` (2 negative cases); audit exit 0; `CP64_CONSISTENCY_STATUS=PASS`; failure rows 0; runner exit 0.
- CP37: 998,715,392 bytes; SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`; 40,639 sdk_type / 132,274 sdk_field / 234,149 sdk_property_ref.
- CP38: 53,800,960 bytes; SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`; 10,784 sdk_nested_ffield / 10,784 sdk_nested_ffield_relation.
- Scope was `READ_ONLY_CP37_CP38_SQLITE_ONLY`; core reads 0; no new capture, live process, IDA, game writes or database writes.

### Offset_Internal owner-bound results

- Canonical CP37 fields: 132,274. Offset candidate missing=0, negative=0; ElementSize missing=0, nonpositive=0; offset+size int32 overflow=0.
- Exact owner profile reproduced: PASS=12,845; FAIL=1; NO_SIZE=19,880. Known-size owner groups=12,846; their field rows=79,217; rows covered by passing owner bounds=79,187 (the remaining 30 rows belong to the PropertyCollector synthetic-owner exception).
- PASS owner groups: max property end equals PropertiesSize for 7,700; max end is below PropertiesSize for 5,145.
- Source categories: UCLASS PASS=5,454; USCRIPTSTRUCT PASS=7,391 and FAIL=1; UFUNCTION NO_SIZE=19,880.
- Object classes among NO_SIZE: Function=19,319, DelegateFunction=519, SparseDelegateFunction=42. These groups contain 53,057 canonical child FFields: Function=52,121, DelegateFunction=831, SparseDelegateFunction=105.
- NO_SIZE max candidate end percentiles: p50=16, p90=88, p99=417, max=8,640. CP37's `properties_size_candidate` is not a valid parameter-block bound for UFUNCTION rows. This probe deliberately did not import or validate ParmsSize.
- Result: `+0x44 + ElementSize` fits PropertiesSize for every applicable sized owner. This is strong owner-context support, but not a promotion of the captured +0x44 member name.

### PropertyCollector exception rechecked

- Address `0x79136B9D0`, ScriptStruct / USCRIPTSTRUCT `/Script/UnLua/PropertyCollector`, no SuperStruct, PropertiesSize candidate=1.
- Exactly 30 child fields; class counts: StructProperty=23, EnumProperty=2, BoolProperty=1, ObjectProperty=2, IntProperty=1, StrProperty=1.
- All names None; all +0x44 offsets zero; all ElementSizes positive; maximum candidate end=96.
- Next chain: one head, all 30 nodes visited, terminates at null, no cycle.
- Every CP56 comparison passed. The synthetic empty/noexport UnLua marker-owner pattern remains a strong explanation, but exact shipped UnLua source commit is unverified.

### Semantic and roadmap boundary

- `CP64_OFFSET_INTERNAL_STATUS=SUPPORTED_NOT_PROMOTED`.
- The pinned UnrealType.h declares `int32 Offset_Internal` at line 222, uses it in `ContainerPtrToValuePtr` at line 759 and bounds it via `IsInContainer` at lines 877–882. This is public upstream behavior evidence only; it does not prove that the game's fork has the same physical member layout.
- NO_SIZE is now fully classified as UFUNCTION owner rows, not a population of failures. Any ParmsSize comparison would be UFunction/item-3 work and remains blocked until Stage 2 closes.
- `+0x34=ArrayDim` and `+0x40=RepIndex` remain falsified by CP63; no replacement names are assigned. `+0x38` raw flags mask was reconciled in CP59; no additional CPF names are introduced here.
- `FPropertyLayoutValidated=NO`; roadmap item 2 remains OPEN; UFunction/item 3 and IDA association remain blocked.

### Archived artifacts

- Report: `archive/reports/probes/SilverPalace_FProperty_Offset_Internal_Owner_Bounds_CP64_20261222_072728_99908.txt`; 15,681 bytes; SHA-256 `795323772e763485be919210b0e8f225b4e47970f92b895fd7fc742674ea9855`; Git blob `023c714f327938bba3a1bd901e7cd5c4dcc0f062`.
- Terminal log: `archive/reports/probes/SilverPalace_FProperty_Offset_Internal_Owner_Bounds_CP64_Terminal_20261222_072728_99908.txt`; 3,150 bytes; SHA-256 `f55b7a88008706d44378a0f3a83de66c2f5aa7231267a3f3449e06fe6b043ace`; Git blob `873da509aadbce58845e1f381487171c517d2a1b`.
- Finalization receipt: `archive/reports/probes/SilverPalace_FProperty_Offset_Internal_Owner_Bounds_CP64_Finalization_20261222_072728_99908.txt`; 1,630 bytes; SHA-256 `50c3367030664269734bc8287722362361a590add06592e39bfe52c06615494d`; Git blob `60877f4c62ed5da9df72e63997d78b7de0f4f1a4`.
- User-supplied terminal output, normalized to shorten absolute account-specific database paths: `archive/reports/probes/SilverPalace_FProperty_Offset_Internal_Owner_Bounds_CP64_Chat_Receipt_20261222_072728_99908.txt`.
- Runner confirmed report/log/receipt byte readback and Git blob verification. Initial timestamped-path HTTP 404 checks were expected before those files were created; all subsequent uploads/readbacks succeeded.
- At runner finalization: root exactly `archive/` + `j.txt`; j.txt blob unchanged `14e89f27bdb478bc3e0357b42366823d5b2cc785`; tree 576 entries, `truncated=false`.
