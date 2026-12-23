# Silver Palace FProperty object extent via FField::GetFieldSize — CP69 research note

**Status: SQLITE VTABLE INPUT SCOUT COMMITTED; exact pre-delivery validation incomplete; no user command authorized.**

## Question

CP53 retained a raw 0x60-byte window from each known FField address +0x30 through +0x8F. The end of that read window was not a proven allocation boundary. This note identifies a stronger way to recover the actual concrete FField allocation size from the existing static IDA database, without a new core capture or a broad core scan.

## Key API mechanism found

Pinned public Unreal source:
- Repository: `UnrealEngine/UnrealEngine`
- Commit: `57158df66100894d30bfab1ef1050c8ca62b4707`
- File: `Engine/Source/Runtime/CoreUObject/Public/UObject/Field.h`
- Git blob: `7f3d26ab5d1754c76dca54f70bfc8a9ced23288c`

The header has two important mechanisms:

1. Base `FField` declares virtual `SIZE_T GetFieldSize() const` and its default implementation returns `sizeof(FField)` (around line 633).
2. The `DECLARE_FIELD_API(TClass, ...)` macro emits a virtual override returning `sizeof(TClass)` (around line 347). The same macro's class-specific allocation operator passes its `InSize` to `FMemory::Malloc(InSize)`. `IMPLEMENT_FIELD(TClass)` constructs the class with `new TClass(InOwner, InName)`.

Consequently, in a target build that uses this implementation pattern, the vtable's `GetFieldSize()` virtual returns the exact compile-time size of the concrete field class, which is also the size passed to its field allocation operator. This is a more direct allocation-boundary witness than trying to infer the size from the last nonzero qword.

**Version caveat:** the pinned public header is a newer public source snapshot, not the exact Silver Palace source tree. The game has been estimated to use UE 5.4/5.5, but that estimate is unverified. Therefore this is a method hypothesis to test against the target binary, not a promoted target-build fact.

## Existing inputs already contain the vtable pointers

No new core dump is required to obtain vtable pointers:

- CP32's canonical FField exporter preserves each source row's raw header as `raw_field_header_hex`; its SDK canonicalization copies the original field metadata into `sdk_field.source_metadata_json`.
- CP37 preserves `source_metadata_json` for every canonical field.
- CP38 nested FField metadata explicitly retains `vtable`, `field_class_descriptor`, and `raw_field_header_hex`.

The already-used immutable local SQLite inputs are:

| Input | Local path | Bytes | SHA-256 |
|---|---|---:|---|
| CP37 canonical FFields | `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite` | 998,715,392 | `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0` |
| CP38 nested FFields | `~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite` | 53,800,960 | `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd` |

For CP37, extract the runtime vtable pointer from the first little-endian uint64 in `raw_field_header_hex` (absolute FField header offset +0x00); independently verify that the next uint64 at +0x08 equals the saved `field_class_descriptor` where present. For CP38, compare the explicit `vtable` field with the first uint64 in `raw_field_header_hex`. Preserve all mismatches as hard failures.

Existing executable identity:
- IDA image base: `0x100000000`.
- Core runtime slide: `0x4D0000`.
- Static EA conversion: `IDA_EA = runtime_pointer - 0x4D0000`.
- Existing IDA/core executable identity from CP40/CP36: 223,521,760 bytes; SHA-256 `978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b`; LC_UUID `149022EB5FDB350F8818F8AB7AE9DAA0`.

## Vtable slot ambiguity must be resolved from the target, not assumed

The public `Field.h` has a conditional virtual `GetFieldClassPrivate()` under `UE_WITH_CONSTINIT_UOBJECT`, before `GetFieldSize()`. Consequently:

- with that feature, `GetFieldSize()` is expected at virtual slot 1;
- without it, `GetFieldSize()` is expected at virtual slot 0.

Do not hardcode either slot as the answer. The target probe must inspect at least slots 0 and 1 (and retain nearby entries for diagnostics) across every distinct vtable represented by the canonical+nested field classes.

A target slot may be accepted as `GetFieldSize()` only when all of the following hold:

1. Its pointer maps through the known slide to an executable IDA segment and a valid code/function entry for every distinct field-class vtable tested.
2. The code/decompiler evidence demonstrates a constant `SIZE_T` return, not merely a pointer return or a function that happens to read a nearby field.
3. The returned size is stable for every vtable of the same `field_class`. Identical implementation addresses across classes are acceptable when the concrete `sizeof` values are equal.
4. The competing `GetFieldClassPrivate()` slot, if present, is independently recognized by its returned class-descriptor pointer or equivalent relocation/data-reference evidence. The two virtual methods must not be confused.
5. The same slot role is consistent across the complete observed class set. Any unresolved class, non-code target, invalid vtable or inconsistent method layout blocks promotion.
6. Each returned size is at least the end of every independently established member in that class. In particular, check MapProperty through +0x98 and SetProperty through the end of its captured sparse-layout payload. Do not label later bytes as in-object or out-of-object until the size result supports that classification.

The public declaration alone is not enough. The slot identity and return value must come from the Silver Palace executable in the user's existing IDA database.

## Intended bounded probe scope

The eventual probe is IDA-static plus read-only CP37/CP38 SQLite only:

- no core reads; no new core capture;
- no process attach or live-memory reads;
- no game-memory writes;
- no IDB type, structure, byte, name or comment modifications;
- one or more representative rows per distinct canonical/nested `field_class`, while retaining all distinct vtable addresses for that class;
- source report must include field-class populations, vtable pointers, descriptor pointers, slot 0/1 function targets, segment/function classification, disassembly/decomp evidence, inferred size or unresolved status, and maximum independently known member end.

The probe should be a read-only delta report; no semantic function rename is needed. It should preserve the full per-class evidence for every vtable, rather than only a histogram.

## Mandatory pre-delivery validation before any user handoff

The implementation is NOT READY and no invocation command is authorized. Before a user command exists, build and run:

- pure unit tests for raw-header parsing, tagged/untagged pointer handling, runtime-to-IDA address conversion, vtable deduplication, and size-return classification;
- exact CLI/IDA entrypoint tests with missing, malformed, duplicate and inconsistent metadata;
- disposable SQLite fixtures matching the exact CP37/CP38 table and manifest schemas, opened with `mode=ro` and `PRAGMA query_only=ON`;
- an IDA API shim/fixture that proves slot 0/1 classification, valid function/segment checks, unresolved/ambiguous outcomes and class-size invariants;
- fake-`gh` tests for authentication, expected 404, upload, readback, conflicts, transient/permanent failures and byte mismatch;
- pinned source/runner blob checks, compilation, exact output paths, and repo root/`j.txt`/recursive-tree invariant verification.

The user must not be the first integration test. The complete gates are specified in `archive/docs/PROBE_PREDELIVERY_VALIDATION.md`.

## Current conclusion

`FField::GetFieldSize()` is the strongest newly discovered route for exact concrete allocation extent. It has not yet been identified in the Silver Palace vtables, and no sizes have been extracted from the target IDB. Until the target-slot proof and all pre-delivery gates pass, retain `FPropertyLayoutValidated=NO`, keep roadmap item 2 OPEN, and do not begin Stage 3/UFunction or IDA association work.


## Virtual-slot order cross-check — 2026-12-22

The slot prediction is grounded in the declaration order of the same pinned `Field.h` snapshot, not merely in a count of virtual methods:

- `GetFieldClassPrivate()` is declared in `FField` at lines 618–620, and only under `UE_WITH_CONSTINIT_UOBJECT`.
- `GetFieldSize()` is declared at lines 633–636 and returns `sizeof(FField)` in the base implementation.
- The explicit virtual destructor `~FField()` is declared later, at line 670.
- `DECLARE_FIELD_API` inserts the optional override declaration for `GetFieldClassPrivate()` before the inherited `GetFieldSize()` slot; `UE_DEFINE_GET_FIELD_CLASS_PRIVATE(TClass)` defines the override as `return &TClass::ConstInitClass;` (lines 290–292, 304–309, 367–368).

The Itanium C++ ABI §2.5.2 states that virtual-function entries follow member declaration order and that a virtual destructor contributes a pair of entries. Because this destructor is explicitly declared after `GetFieldSize()` in `FField`, its two entries follow these earlier virtual methods; it does not shift them to slots 2/3. Accordingly, the source-level prediction remains:

- `UE_WITH_CONSTINIT_UOBJECT` absent: `GetFieldSize()` at slot 0;
- `UE_WITH_CONSTINIT_UOBJECT` present: `GetFieldClassPrivate()` at slot 0 and `GetFieldSize()` at slot 1.

This resolves the source/ABI ordering question only. It does **not** prove which configuration the Silver Palace binary uses, nor identify either target method. The probe must still inspect both slots and classify their bodies/returns in IDA; no slot may be promoted from its number alone.

Reference for ABI order: https://itanium-cxx-abi.github.io/cxx-abi/abi.html#vtable


## CP70 result — the allocation-boundary question is now concrete

CP70 actually completed after the original preparation note was written. Its archived identity report shows:
- 18 remaining canonical class/slot groups exactly reconcile to 924 nonzero rows and 924 unique raw values.
- None of those values matched an existing canonical/nested FField, FFieldClass descriptor or indexed UObject identity.
- All 924 remain unresolved raw values; no pointer role or semantic member name was promoted.
- The matching CP38 nested slot populations are NULL; they are a separate population and do not clear the canonical values.

Source evidence: CP70 report tag `20261222_161859_525`, blob `3f64797bc13608381805f49e101e43d7c1fabc88`.

This supplies the concrete question required by the earlier deferral rule: **are the 924 residual qwords actually inside the corresponding concrete property-object allocations, or are they beyond those allocations?** The identity pass cannot answer that. Therefore CP69 is now the next bounded Stage-2 investigation, not an optional speculative detour.

The next implementation must still follow the contract-first protocol. The real CP37/CP38 producer contracts have already been independently inspected in CP70:
- CP37 `sdk_field`: 132,274 rows; `source_metadata_json` contains a 0x30-byte `raw_field_header_hex` for every row and `field_class_descriptor`; the raw header's +0x08 qword matches that descriptor on every row. The first little-endian qword is the saved vtable pointer.
- CP38 `sdk_nested_ffield`: 10,784 rows; the 34-key metadata contains `vtable`, `vtable_status`, `field_class_descriptor` and `raw_field_header_hex`; the explicit vtable value must match the first raw-header qword.
- Both local DBs remain pinned by the exact size/SHA-256 values above and must be opened read-only.

No CP69 implementation, target vtable slot, returned size, or user command is claimed here yet. The future probe must inspect both candidate slots in the existing IDA database and preserve every class/vtable outcome. It must not infer the role from slot number alone, rename anything, modify the IDB, or touch the core/live process/game.


## CP69 SQLite vtable inventory scout prepared — 2026-12-22

Two source files have been added to `main` to prepare a real input inventory before any IDA-side probe:

- Scout: `archive/source/tools/core_sdk_explorer/ffield_getfieldsize_cp69_sqlite_vtable_recon.py`
  - source commit: `9c2aa4d802cf6b128687f63f19f8bb7666ce67e5`
  - source Git blob: `47a764210ed9f509c0543094c33dc3a77d3dcf8d`
- Runner: `archive/source/tools/core_sdk_explorer/ffield_getfieldsize_cp69_sqlite_vtable_recon_runner.py`
  - latest runner commit: `a7d00801df1dd7782782b82ee4a659d7cba5cfe2`
  - runner Git blob: `862f85dddb367aa756f625276065a5d5d2ee3b23`

The scout is deliberately limited to the exact CP37/CP38 producer tables and saved metadata already reconciled by CP70. It opens both databases through SQLite `mode=ro` and `PRAGMA query_only=ON`, checks file bytes/SHA-256, metadata keysets, 0x30-byte raw FField headers, vtable values at +0x00, and FFieldClass descriptor values at +0x08. It emits every distinct (field_class, vtable, descriptor) triple, class counts, sample field address and raw header, CP38 vtable status, and a candidate static EA using the previously verified slide. Tagged/noncanonical pointers are preserved as unresolved; they are not masked.

The runner pins the exact scout source commit/blob, runs compilation and helper self-tests, executes the SQLite scout, and automatically archives report, terminal log and finalization receipt with byte-for-byte readback plus repository-root/j.txt/tree checks.

**Validation boundary:** code was reviewed against the archived CP70 producer-contract reconnaissance and the exact CP37/CP38 producer DDL. Local working copies passed Python compilation/helper smoke tests, and a local runner mirror passed its 13 fake-GitHub archive cases. However, the local mirrors' Git blob hashes did not match the committed source/runner blobs; therefore those local test results are not recorded as exact-commit pre-delivery passes. The committed runner has not yet been executed on the user's Mac and the real vtable inventory has not been generated. Its built-in gates run before SQLite access; results must be reviewed from the archived report and terminal log. No IDA API shim or target vtable slot/body has been validated.

The CP69 SQLite vtable scout runner is the next authorized read-only reconnaissance invocation; it is not the final IDA probe. Its runner checks the immutable source blob, compiles both files, runs helper self-tests and the fake-GitHub archive suite before opening CP37/CP38. The first real-database read is intentionally this scout's purpose; it only inventories already-confirmed producer fields and must be stopped on any preflight error. No IDA script is authorized until the archived real vtable inventory is reviewed and an IDA API/static-analysis preflight is complete. The current opened IDA database must be kept unchanged. Stage 2 stays OPEN; `FPropertyLayoutValidated=NO`; Stage 3 stays BLOCKED.


## CP69 first SQLite-scouter invocation — digest-pin defect and correction (2026-12-22)

The first Mac invocation (tag `20261222_170850_17438`) passed GitHub authentication, repository invariants, all 13 fake-GitHub archive cases, immutable scout download/blob verification, Python compilation, and the scout's five original helper checks. It then stopped before inventory generation at the CP38 SHA-256 gate. No vtable rows were read or emitted.

This was a source typo, not a changed or damaged database:
- The CP69 scout contained a 62-character CP38 digest: `17fb9412c030d3d2940f0e5dddef712d26f6db6dc91044a70d147bed9540bd`.
- The original CP38 producer report `archive/reports/probes/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.txt` (blob `93ce261a7d40f1ad4b06ae42300c8f590a35e0b1`) records `SQLITE_BYTES=53800960` and the full 64-character `SQLITE_SHA256=17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`.
- The successful CP70 analyzer independently pins the same 64-character value; the user's actual Mac run reported that exact digest for the same CP38 path.
- Therefore the CP69 digest literal was missing `0a`; the local SQLite file is consistent with the archived producer artifact and the successful CP70 input pin.

Corrected immutable files on `main`:
- Scout commit/blob: `5629ac72e2a0676a6801d9fd869d6aa1e3433ec2` / `510e70c77880afff81bd4dda0a4f4ac71ea5fb41`.
- Runner commit/blob: `33e51d7c788d48fb27efebd7dc1aa76caf6f7f45` / `8c9fb3b675cf2e7be0ff94eeddb28e54006f1d99`.
- The scout now also self-checks that both pinned SHA-256 values are exactly 64 lowercase hexadecimal characters before any database open.

The failed invocation's error report, terminal transcript, and finalization receipt were archived and byte-readback verified by the runner. `PROBE_EXIT_STATUS=1` for that run; `GITHUB_ARCHIVE_STATUS=SUCCESS`. No database write, core read, IDA access, live-process access, or game-memory write occurred.

The corrected scout has **not** yet been run against the Mac databases. This does not constitute a vtable inventory or an IDA result. The next step is one new invocation of the updated runner; review its archived real-data report before authoring any IDA-side probe. Stage 2 remains OPEN; `FPropertyLayoutValidated=NO`; Stage 3/UFunction remains BLOCKED.


## CP69 real SQLite vtable inventory completed; IDA static probe prepared (2026-12-22)

The corrected read-only scout completed against the existing CP37/CP38 databases on the Mac.

Run identity:
- Tag: `20261222_171315_19005`.
- `PROBE_EXIT_STATUS=0`; `GITHUB_ARCHIVE_STATUS=SUCCESS`.
- CP37: 998,715,392 bytes; SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`; 132,274 `sdk_field` rows.
- CP38: 53,800,960 bytes; SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`; 10,784 `sdk_nested_ffield` rows.
- Both input integrity checks passed; the run was SQLite read-only only. No core, IDA, live process, or game memory was accessed.

Actual inventory:
- 31 distinct FField class names, 40 distinct vtable addresses, and 31 distinct FFieldClass descriptor addresses.
- All 40 vtable candidates and all 31 descriptor candidates were represented as preferred-image IDA EAs by subtracting the already-established `0x4D0000` runtime slide. This arithmetic is only a candidate conversion; IDA segment membership remains to be checked.
- The 40 rows reconcile exactly to 132,274 CP37 fields and 10,784 CP38 nested fields.
- 23 rows have CP38 nested population; 17 are CP37-only.
- Nine class names have two distinct vtables sharing one descriptor: BoolProperty, ByteProperty, EnumProperty, FloatProperty, IntProperty, NameProperty, ObjectProperty, StructProperty and TextProperty.
- Eight classes have no CP38 nested population in this capture: ArrayProperty, Int16Property, LazyObjectProperty, MapProperty, MulticastInlineDelegateProperty, MulticastSparseDelegateProperty and OptionalProperty, SetProperty.
- These are population/inventory facts only. No vtable was rejected, no semantic slot name was assigned, and no GetFieldSize result has been established.

Archived source evidence:
- Report: `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Recon_CP69_20261222_171315_19005.txt`, blob `0a0421f7c5f6f00abf53602a5b66517cc3e003c2`, 9,653 bytes.
- Full terminal: `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Recon_CP69_Terminal_20261222_171315_19005.txt`, blob `4e7d66baae3c622975c8a28d14b16870e98dfb83`, 17,428 bytes.
- Receipt: `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Recon_CP69_Finalization_20261222_171315_19005.txt`, blob `35b580a53f590c575f27c8221c0369e26a749e5f`.
- All three were uploaded by the runner and byte-readback verified.

Next read-only IDA script:
- `archive/source/tools/core_sdk_explorer/ffield_getfieldsize_cp69_ida_vtable_static_probe.py`
- Commit: `070df13376db39ab1d0d88111a0edb791c3c658d`.
- Blob: `b0fa1e54a856bacb05fb248c580cdeacef1d28ea`.
- It embeds the 40 candidate rows from the archived report, verifies the class/vtable/descriptor totals and population sums, reads four 64-bit entries at each vtable, and records target segment/function/disassembly context. It displays eight instructions for slots 0/1 and a short context for slots 2/3. It does not infer a role from a slot ordinal.
- The exact 40-row set was compared against the archived report; all rows match, with no duplicates.
- Exact committed source was byte-matched to the locally compiled file. `py_compile` passed; five inventory/self-test cases passed; a mock IDA API harness traversed 40 vtables/160 entries and exercised report creation/entrypoint. These are syntax/unit/mock checks, not a real IDA integration run.
- Real IDA 9.4 API/database integration remains `NOT_RUN_HERE`; the APIs used are the read-only APIs already present in prior repo probes. The script first checks image base `0x100000000` and aborts address reads if it differs.

No IDB mutation, rename, comment, type change, byte patch, core read or live-process access is part of this step. The result will be used to distinguish the competing slot hypotheses: compare slot-0 return values against each corresponding FFieldClass descriptor and inspect slot-1 return bodies for a stable size-like constant. No slot role is promoted before examining actual IDA output and every vtable variant. Stage 2 remains OPEN; `FPropertyLayoutValidated=NO`; Stage 3/UFunction remains BLOCKED.


## CP69 first real IDA vtable pass — observed destructor-pair pattern; method slot still unresolved (2026-12-22)

The user ran the immutable IDA vtable probe in the existing IDA 9.4 database. The reported static checks completed:
- Image base matched `0x100000000`.
- All 40/40 vtables were readable from `__const`; all first four entries were aligned targets in `__text` and recognized as IDA functions.
- Slot cardinalities: slot 0 = 40 unique targets; slot 1 = 40; slot 2 = 16; slot 3 = one shared target.
- Slot 3 common target: `0x1012DA0D8` (`sub_1012DA0D8`).
- No IDB names, comments, types, bytes or structures were changed; no process/core/debugger access.

Observed, not promoted:
- Slot 0 is often a short branch to `nullsub_1458`; several nontrivial property/container bodies access child-property pointers around +0x70/+0x78.
- Slot 1 commonly calls `nullsub_1458` then branches to the function IDA labels `operator delete(void*)`. This is strongly consistent with the deleting-destructor entry; slot 0 is a paired complete-object-destructor candidate.
- Slot 2 resolves to 16 unique functions, grouped by the class families recorded in the CP69 findings summary. Their full bodies were not included by the first probe and remain unexamined.
- Slot 3 is shared by all 40 vtables, but the first pass did not disassemble its body.

Important source/binary discrepancy:
- The pinned public `Field.h` snapshot used in the earlier CP69 note placed `GetFieldClassPrivate` and `GetFieldSize` before the explicit `FField` destructor.
- The binary evidence instead makes slots 0/1 look like the complete/deleting destructor pair. The Itanium C++ ABI documents a two-entry virtual destructor pair (complete-object destructor, then deleting destructor), with the latter calling the deallocation function. That supports the *behavioural pattern*, but does not explain the mismatch with the public header's declaration order.
- Treat the target binary as authoritative. The pinned source snapshot may differ in engine revision, compile-time configuration, or ABI details; exact cause remains UNKNOWN. No virtual slot is named from source order or ordinal alone.

Analyst-generated summary archived at `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_IDA_VTable_CP69_20261222_Findings_Summary.txt`, blob `19f2bf09963dd768dd6524c97cb9018df1c86c60`. It is explicitly a findings summary of the user-supplied transcript, not a byte-for-byte archival copy of that entire transcript.

Next bounded probe:
- `archive/source/tools/core_sdk_explorer/ffield_getfieldsize_cp69_slot2_targets_probe.py`
- Commit/blob: `ab6cae1eca74c788cc73337dbe9d64f121f44469` / `6defe4b61039f02b217dfe2ea230206c75834c73`.
- It inspects all 16 distinct slot-2 targets plus the single common slot-3 target, records full function disassembly and xrefs, and attempts Hex-Rays pseudocode where available. It makes no IDB changes and assigns no method names.

No GetFieldSize return constant has yet been confirmed. `FPropertyLayoutValidated=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED.


## CP69 actual +0xE8 target-body result — ruled out as GetFieldSize (2026-12-22)

The immutable report now exists at `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_SlotE8_Targets_CP69_20261222_193044.txt` (407,186 bytes; Git blob `b4b7553f9f711b5e2c0d9287074b704a1b519d07`).

Actual target-IDB run:
- 40/40 vtable +0xE8 pointer rows matched; 31 classes; 18 unique target functions.
- All 18 function boundaries matched. All 18 bodies decoded completely (2,722 instruction items; zero decode failures); Hex-Rays succeeded 18/18 without truncation/errors.
- IDB unchanged; no core, SQLite, live process, debugger or live-memory access.

**Semantic result:** +0xE8 is high-confidence `FProperty::ExportText_Internal`, not `GetFieldSize`. The 18 function signatures and argument roles match the official Unreal Engine 5.5 API signature (FString& ValueStr, property value/container, EPropertyPointerType, DefaultValue, Parent, PortFlags, ExportRootScope). The bodies implement class-specific textual export: scalar formatting, enum/name/object/string/text conversion, and composite array/map/set/optional/struct/delegate representations. Official API: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/UObject/FProperty/ExportText_Internal?application_version=5.5

The shared +0xD8 thunk `0x10129F00C` shifts X3-X6 into X4-X7, sets X3/W3 to zero, then tail-branches to the +0xE8 target. This is consistent with an adapter inserting the new EPropertyPointerType parameter into an older ExportTextItem-style call. The exact +0xD8 wrapper name is still a hypothesis, not an IDA label to promote.

The +0x160 family returning 1/2/4/8 remains a property payload/value-width query candidate, not concrete FProperty object size. Neither +0xE8 nor +0x160 closes Stage 2.

**Next:** stop the +0xD8/+0xE8 branch. Offline-reanalyse the already saved CP69 660-target common-span body report and 40-vtable tail report, grouping immediate-return candidates by vtable offset and class. Keep +0x160 excluded as payload-width evidence. Determine whether another observed slot has per-class constants consistent with concrete object size; otherwise trace the real FFieldClass construction / allocator / GetFieldSize call path in the existing static IDA database.

Stage 2 stays OPEN; `FPropertyLayoutValidated=NO`; Stage 3/UFunction remains BLOCKED.


## CP69 actual tail target-body result — real IDA integration complete (2026-12-23)

The user ran the immutable CP69 tail target-body consumer in the existing IDA database. The complete raw output is archived at `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Tail_TargetBodies_CP69_20261223_043220.txt` (Git blob `e9c0dfc11efe30167ff39cd3a4e6bfb05fec440f`); the compact interpretation is at `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Tail_TargetBodies_CP69_20261223_Findings_Summary.txt`.

Integrity and coverage:
- Actual image base `0x100000000`; exact matrix revalidated: 40 vtable windows, 431 qword rows, 310 function-pointer rows, 206 unique targets.
- Nine bodies already covered by the common-span report were skipped; all 197 new function targets were inspected.
- All 197 bodies decoded completely; zero decode failures or FuncItems errors.
- Hex-Rays succeeded 197/197; no truncation, missing pseudocode, errors or unavailable results.
- `IDB_MODIFIED=NO`; no rename, comment, patch, type or structure changes. No process attach, live-memory/core/SQLite access, game write or debugger use.

**Three virtual methods are now identified with high confidence from target behavior and the official Unreal Engine 5.5 FNumericProperty API:**
- `+0x1A0` — `FNumericProperty::IsFloatingPoint()`: FloatProperty and DoubleProperty return 1; integral property classes return 0.
- `+0x1A8` — `FNumericProperty::IsInteger()`: the inverse class pattern.
- `+0x1B0` — `FNumericProperty::GetIntPropertyEnum()`: ordinary numeric classes share a null-return function; ByteProperty returns the qword at `this + 0x70`, consistent with the ByteProperty enum member.
- API cross-check: https://dev.epicgames.com/documentation/en-us/unreal-engine/API/Runtime/CoreUObject/UObject/FNumericProperty?application_version=5.5

These are semantic API-equivalence identifications only. The IDB was not renamed or otherwise modified.

**GetFieldSize was not found in this tail window.** The report contains 26 pure immediate-return candidates and four conditional immediate-write-with-return candidates; the three identified numeric slots are predicates/enum access, not FProperty object size. Keep the known `+0x160` payload/value-width family separate from object allocation size. The inspected tail ends at `+0x1F8`; this result does not identify a method outside the recorded window.

Next bounded action: stop the `+0x1A0..+0x1F8` tail scan and trace the actual `FField::GetFieldSize` / concrete field-size path through `FFieldClass` construction/registration and allocation behavior in the existing static IDA database. Do not rename IDA items or start Stage 3.

`GETFIELDSIZE_IDENTIFIED=NO`; `FPropertyLayoutValidated=NO`; Stage 2 OPEN; Stage 3/UFunction BLOCKED.
