# CP73 — FFieldClass descriptor-tail raw reconnaissance contract

Date: 2026-12-23  
Roadmap: item 2 — build-specific FField / FProperty model  
Status: input contract only; **no CP73 consumer is authorized until this contract is committed and read back**.

## 1. Exact question and boundary

CP72 closed the property-name string-xref branch without identifying FFieldClass registration or construction. The next bounded question is narrower:

> What raw bytes and qword values are present after the already validated first 0x20 bytes of each known property-oriented FFieldClass descriptor in the existing Silver Palace core?

This is reconnaissance only. The output must not assign names such as ConstructFn, DestructFn, Serialize, Copy, allocation size, object size, descriptor size, GetFieldSize, or any other semantic role. A readable qword or an address close to another descriptor is not semantic evidence.

The probe consumes exactly the 31 unique descriptor runtime addresses listed below. It performs no address-slide arithmetic for IDA and does not access the IDA database. It must not enumerate arbitrary memory or scan for descriptor-like objects.

## 2. Producer evidence and exact serialized input

### CP69 descriptor inventory

Producer source:
- Path: `archive/source/tools/core_sdk_explorer/ffield_getfieldsize_cp69_sqlite_vtable_recon.py`
- Commit: `5629ac72e2a0676a6801d9fd869d6aa1e3433ec2`
- Blob: `510e70c77880afff81bd4dda0a4f4ac71ea5fb41`

Actual producer report:
- Path: `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Recon_CP69_20261222_171315_19005.txt`
- Blob: `0a0421f7c5f6f00abf53602a5b66517cc3e003c2`
- CP37: 132,274 canonical field rows; CP38: 10,784 nested FField rows.
- The report contains 40 distinct (field class, vtable, descriptor) triples and 31 unique descriptor addresses. Every row originated from the read-only CP37/CP38 producer inventory, which validated exact schema, metadata keysets, raw 0x30-byte FField headers and the +0x08 descriptor qword.
- This contract deduplicates by exact descriptor runtime address, preserving one expected class name per address. The original 40 class/vtable rows are not used as 40 separate descriptors.

Exact descriptor input matrix (runtime/core VAs; **not IDA EAs**):

| Expected descriptor FName | Runtime VA |
|---|---:|
| EnumProperty | `0x10D6EA640` |
| FieldPathProperty | `0x10D6EA6C0` |
| ArrayProperty | `0x10D6EB750` |
| BoolProperty | `0x10D6EBB10` |
| ByteProperty | `0x10D6EBB50` |
| ClassProperty | `0x10D6EBB90` |
| DelegateProperty | `0x10D6EBBD0` |
| InterfaceProperty | `0x10D6EBC10` |
| LazyObjectProperty | `0x10D6EBC50` |
| MapProperty | `0x10D6EBC90` |
| MulticastInlineDelegateProperty | `0x10D6EBD10` |
| MulticastSparseDelegateProperty | `0x10D6EBD50` |
| NameProperty | `0x10D6EBD90` |
| Int8Property | `0x10D6EBE10` |
| Int16Property | `0x10D6EBE50` |
| IntProperty | `0x10D6EBE90` |
| Int64Property | `0x10D6EBED0` |
| UInt16Property | `0x10D6EBF10` |
| UInt32Property | `0x10D6EBF50` |
| UInt64Property | `0x10D6EBF90` |
| FloatProperty | `0x10D6EBFD0` |
| DoubleProperty | `0x10D6EC010` |
| ObjectProperty | `0x10D6EC090` |
| OptionalProperty | `0x10D6EC0D0` |
| SetProperty | `0x10D6EC110` |
| SoftClassProperty | `0x10D6EC150` |
| SoftObjectProperty | `0x10D6EC190` |
| StructProperty | `0x10D6EC1D0` |
| WeakObjectProperty | `0x10D6EC210` |
| StrProperty | `0x10D6ECDF0` |
| TextProperty | `0x10D6ECE30` |

Expected invariants: 31 rows, 31 unique runtime addresses, 31 unique expected class names, strictly ascending address order after sorting. Any discrepancy aborts before core-tail reads.

## 3. Prior descriptor-prefix producer and controls

CP15 source:
- Path: `archive/source/tools/core_sdk_explorer/ffield_full_chain_validation_probe.py`
- Immutable source snapshot commit: `4473c89422e52eaa0e2eda2469b7a13e20c71c8c`
- Blob: `a7d8212da067a503290b2f38f96cb7b2656da1ae`

CP15 actual report:
- Path: `archive/reports/probes/SilverPalace_FField_Full_Chain_Validation_20261220_122450.txt`
- Blob: `76c2ba7a9f849aea21cb3e86c488468c83f29d2f`
- Reported `FIELDCLASS_DESCRIPTORS_READ=32`.

The exact CP15 `read_field()` implementation reads each descriptor using `cp14.read_exact(space, class_pointer, 0x20)`, decodes the first 32-bit FName comparison index at descriptor +0x00, and stores the 0x20-byte raw prefix. It does not read the descriptor tail. CP51 independently used the same 0x20-byte descriptor read for its target-header summary.

Five existing CP15 sample prefixes are pinned as exact positive controls; the CP73 probe must compare the corresponding live-core reads byte-for-byte before reading their tails:

| Class | Runtime VA | Expected first 0x20 bytes |
|---|---:|---|
| ArrayProperty | `0x10D6EB750` | `4000000000000000000020000000000001802000000000000000000000000000` |
| ByteProperty | `0x10D6EBB50` | `0300000000000000400000000000000041800001000000000000000000000000` |
| IntProperty | `0x10D6EBE90` | `0a00000000000000800000000000000081800001000000000000000000000000` |
| ObjectProperty | `0x10D6EC090` | `2000000000000000000001000000000001800104000000000000000000000000` |
| StructProperty | `0x10D6EC1D0` | `4800000000000000000010000000000001801000000000000000000000000000` |

For all 31 descriptors, CP73 must independently read exactly the first 0x20 bytes, decode the first FName using the existing CP14/CP15 FName implementation, and require the decoded name to equal the corresponding expected class name. It must not assume an FName number or any other descriptor member semantics without printing the raw value.

## 4. Core and helper input contract

Existing core:
- Path: `~/sp.multikey.core`
- Expected size: `11,733,532,672` bytes.
- This is the already existing core. Do not capture, regenerate, modify, or replace it.
- A core SHA-256 was not part of the CP15 producer contract and is not pinned here. Do not spend a full 11-GB pass hashing it. Instead, use the same validated structural controls as CP15.

Existing UObject registry gzip used by CP15 initialization:
- Path: `/tmp/SilverPalace_UObject_Registry_20261220.jsonl.gz`
- Expected size: `61,276,873` bytes.
- SHA-256: `ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672`.
- Open only through the existing read-only registry loader. No write/re-export.

Reuse the exact CP15 initialization helper and its imported CP14/CoreAddressSpace implementation; do not copy a second ad-hoc Mach-O reader:
- CP15: `ffield_full_chain_validation_probe.py`, blob above.
- CP14: `ustruct_childproperties_validation_probe.py`, blob `2baaf1dc62175827f23c89dff91f288f6d42b409`.
- CP14's immutable dependency snapshot: `4473c89422e52eaa0e2eda2469b7a13e20c71c8c`.
- Dependencies in that snapshot:
  - `core_address_space_probe.py`: `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`
  - `guobjectarray_discovery_probe.py`: `4bb17b8beb7ac35745a1a78aff1e6d4628077838`
  - `uobject_reflection_relationship_validation_probe.py`: `183eff7e3d98f88ed36b8a88d598b4f7a3437ce6`
  - `ustruct_childproperties_validation_probe.py`: `2baaf1dc62175827f23c89dff91f288f6d42b409`
  - `ffield_full_chain_validation_probe.py`: `a7d8212da067a503290b2f38f96cb7b2656da1ae`

CP15 `initialize_core()` is the established producer path. It:
- requires the existing core size and registry gzip size/SHA;
- opens the core with `O_RDONLY` and `mmap.ACCESS_READ`;
- parses Mach-O `LC_SEGMENT_64` and builds the validated CP1 address-space reader;
- requires exactly one embedded ARM64 main image with preferred text base `0x100000000`;
- validates the computed runtime object-array address and exact saved array header;
- validates all active chunk pointers and inactive NULL chunks;
- validates the saved FName allocator state and both known FName controls (`SPMapStatus`, `Default__SPMapStatus`).

No core hash, new dump, live process, debugger, Frida, live-memory read, game-memory write, IDA database, CP37 SQLite or CP38 SQLite access is required by CP73.

## 5. Exact tail read algorithm

For each of the 31 descriptors:

1. Require the exact descriptor VA to classify as uniquely `FILE_BACKED` in CP1 CoreAddressSpace. Require one unambiguous containing segment.
2. Read exactly 0x20 bytes from the descriptor. Decode descriptor +0x00 through CP14's existing FName decoder using the validated NamePool state. Require exact expected class-name match. If this fails, record the reason and skip the tail for that descriptor.
3. For the five pinned sample descriptors, require the exact 0x20-byte raw prefix match in section 3.
4. Calculate the observation-window end as the minimum of:
   - descriptor VA + 0x40 (hard maximum total observation window, not object size);
   - the containing segment's file-backed VM end;
   - the nearest greater descriptor VA from this exact 31-address list that lies in the same segment.
   The final candidate may use the +0x40 cap and segment end if no later descriptor is in the same segment.
5. The tail begins at descriptor +0x20. Read only the exact byte count between that start and the validated end, using `read_exact`. A tail read must never cross the containing segment's file-backed end or another known descriptor start.
6. Emit the full raw tail hex, every complete little-endian qword's exact offset and value, and leftover bytes if the clipped range is not divisible by eight.
7. For each nonzero qword, optionally report the result of `CoreAddressSpace.classify(value)` as an address-space classification **only**. Preserve zero as NULL. Do not dereference targets, disassemble them, follow them, mask tags, convert them into IDA EAs, or call them function pointers.
8. Keep every per-descriptor failure/skip in the report. A partial descriptor set must not be reported as a complete 31/31 run.

The next-descriptor bound is only a read-safety boundary. It is not evidence that the descriptor object's allocation ends there or that adjacent descriptors form an array with a particular stride.

Hard limits:
- 31 descriptor inputs only.
- 0x20 bytes of tail maximum per descriptor; at most 992 bytes of descriptor-tail data.
- No broad memory scan, no pointer chasing, no IDA access, no SQLite access, no new dump.

## 6. Required output fields and acceptance

The report must include:
- CP73 tag, exact contract path/blob, exact CP69/CP15 input report paths/blobs and dependency source blob pins;
- core path/size, registry gzip path/size/SHA, actual computed image slide, active chunk count and NamePool state as returned by CP15 initialization;
- descriptor input count, unique count, expected names, exact runtime VAs;
- per descriptor: segment identity and bounds, prefix read status, raw 0x20-byte prefix, decoded FName ID/number/name/status, expected-name comparison, five-control raw-prefix comparison where applicable, chosen clipped window end and stop reason, tail read status/byte count/hex, qword offsets/values and address-space classifications;
- complete/partial/failed totals; CoreAddressSpace read request/success/failure/byte counters; explicit read-only safety status.

`CP73_STATUS=COMPLETE` is allowed only if all 31 descriptor prefixes and names validate, all five raw-prefix controls match, all eligible tail reads succeed within their bounds, no window crosses a segment/next-descriptor boundary, and every descriptor has a clear stop reason. Otherwise use PARTIAL or FAILED with exact exceptions.

The probe must explicitly finish with:
- `FIELDCLASS_REGISTRY_IDENTIFIED=NO` unless separately proven by new independent evidence;
- `CONSTRUCTFN_IDENTIFIED=NO`;
- `ALLOCATION_SIZE_IDENTIFIED=NO`;
- `GETFIELDSIZE_IDENTIFIED=NO`;
- `FPropertyLayoutValidated=NO`;
- Stage 2 OPEN; Stage 3/UFunction BLOCKED;
- no IDB mutation, no process/live-memory/debugger/game-memory operation.

## 7. Mandatory pre-delivery gates

Before any Terminal handoff:
- Exact producer contract and this file are read back from GitHub by blob.
- Implement source and test harness only after this contract commit.
- Run Python 3.11 syntax compilation against exact immutable source.
- Run unit tests covering the exact 31-row matrix; duplicate/missing/wrong-name/invalid address rejection; exact raw-prefix controls; core segment clipping; next-known-descriptor clipping; zero and nonzero qword classification; short read and ambiguous mapping; partial status; exclusive report creation; static forbidden-operation scan.
- Exercise the complete source entrypoint with mocked CP15/CoreAddressSpace APIs for successful 31/31 flow and negative/partial cases.
- If a runner is used, test its exact-source pins, dependency pins, capture/exit-status semantics, report/log/receipt archival and GitHub readback/invariants. Do not use the user as the first syntax or integration test.
- Distinguish `SYNTAX_TESTED`, `UNIT_TESTED`, `MOCK_INTEGRATION_TESTED`, and `REAL_CORE_INTEGRATION_NOT_RUN`.

No CP73 consumer, IDA script, user command, or stage promotion is authorized by this contract alone.


## 4.1 Registry gzip provenance and safe local staging (contract addendum)

The registry gzip required by CP15 is not an untracked or user-generated replacement input. The exact successful CP6 producer artifact is already archived in this repository:

- Archived path: `archive/data/SilverPalace_UObject_Registry_20261220.jsonl.gz`
- Immutable source commit: `92013e72c32d1b0b3019f35b95677de80eb7f8b0`
- Git blob: `6fb7d26285cf26c56af9b535167f11fe40437300`
- Bytes: `61,276,873`
- SHA-256: `ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672`
- CP6 export report: `archive/reports/probes/SilverPalace_UObject_Registry_20261220.txt`, blob `2456915134bfed7545e35c21211f023f571a5da9`.

The CP6 report records a complete 379,591-index export; all JSONL records were reopened from the gzip and read back in exact index order; 375,561 rows were OK, 4,030 were NULL_ITEM, and there were zero partial rows or row exceptions. The dataset size and SHA-256 above match that successful export report.

The CP73 runner must prepare the exact local CP15 input before invoking CP15 initialization:

1. Expected local target remains `/tmp/SilverPalace_UObject_Registry_20261220.jsonl.gz`.
2. If the file exists, verify exact byte size, SHA-256 and Git blob. On any mismatch, abort and preserve the file; never overwrite or silently replace an existing local input.
3. If the file is absent, download only from the immutable raw URL for commit `92013e72c32d1b0b3019f35b95677de80eb7f8b0` and the archived path above, into a unique temporary file.
4. Verify exact byte size, SHA-256 and Git blob before atomically creating the expected local path. Refuse to overwrite a path that appeared during the download.
5. The CP15 loader then independently validates the SHA-256, JSONL row count/order, object counts, NULL count, categories, and every record while using it read-only.

This retrieval is an exact-byte staging step for the already committed CP6 producer artifact, not a new export, regenerated registry, substituted dataset, or core operation. CP37/CP38 SQLite files remain out of scope. The CP73 probe must continue to use no SQLite, IDA, live process, debugger or game-memory write.
