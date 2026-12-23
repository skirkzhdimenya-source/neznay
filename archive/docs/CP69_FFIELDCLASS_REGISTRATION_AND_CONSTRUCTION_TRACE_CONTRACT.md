# CP69 FFieldClass registration / construction trace — input contract

Date: 2026-12-23
ROADMAP_ITEM=2_FField_FProperty
TASK=TRACE_FFIELDCLASS_REGISTRATION_AND_FFIELD_CONSTRUCTION
MODE=STATIC_IDA_READ_ONLY
STATUS=CONTRACT_ESTABLISHED_PROBE_NOT_YET_IMPLEMENTED

## 1. Objective and boundary

Starting from confirmed FFieldClass descriptor objects in the existing SilverPalaceClient IDA database, trace:
1. property-class name string references and their registration/initialization call sites;
2. the FFieldClass descriptor constructor/initialization path and its stored ConstructFn/SuperClass relationships where recoverable;
3. FFieldClass registry access (GetAllFieldClasses / name-to-class map) and the FFieldClass::Construct / FField::Construct dispatch path;
4. the concrete allocator/constructor route that produces FProperty objects and any size value passed to allocation;
5. the actual FField::GetFieldSize virtual call/override path only if evidence reaches it.

No guessed method names are to be promoted. No vtable slot is named by ordinal or public-source ordering alone.

Strict limits:
- static IDA database only; exact imagebase and input identity must be checked;
- no core read, SQLite access, process attach, debugger, Frida, live-memory read, or game-memory write;
- no IDB mutation: no rename, comment, patch, type, enum, structure, segment or flag changes;
- no new core dump;
- the script may create a uniquely named report in /tmp and copy report text to clipboard;
- the report must state unknowns and distinguish observed xrefs from proven call semantics.

## 2. Established input: existing FField header / descriptor evidence

### CP15 producer
- Producer: archive/source/tools/core_sdk_explorer/ffield_full_chain_validation_probe.py
- Git blob: a7d8212da067a503290b2f38f96cb7b2656da1ae
- Relevant exact implementation: read_field() reads 0x30 bytes from a confirmed FField address, parses:
  - vtable at header +0x00;
  - class_pointer at header +0x08;
  - owner raw at +0x10;
  - Next at +0x18;
  - FName pair at +0x20;
  - flags at +0x28.
- For class_pointer, it reads a 0x20-byte descriptor, parses its first uint32 as descriptor_name_id, decodes that FName, and preserves the exact raw descriptor bytes. It does not infer a full FFieldClass layout or allocation size.

### CP51 materialized real record
- Producer: archive/source/tools/core_sdk_explorer/ffield_enumproperty_underlying_pointer_materialization_cp51.py
- Git blob: 49d49a3dc221d96c4b2b3728cc01dc5267a8a8f5
- Runner pins source commit d545785e53bee661e28f3fce531d13192767a689 and the dependency set in ffield_enumproperty_underlying_pointer_materialization_cp51_runner.py (blob 1df87ca3fc6198af4509c0df46ecd61244755ef7).
- Actual report: archive/reports/probes/SilverPalace_FField_EnumProperty_Underlying_CP51_20261221_164510_14961.txt
- Report blob: 879d1306c0cd63aaecd25979bcd56c4958c2902b
- Exact sample:
  - FFieldClass descriptor pointer: 0x10D6EBB50
  - descriptor name: ByteProperty
  - descriptor name ID: 3
  - descriptor raw bytes (0x20 bytes):
    0300000000000000400000000000000041800001000000000000000000000000
  - descriptor pointer status: FILE_BACKED
  - vtable on the sample ByteProperty FField: 0x10BB07938 (this is an observed value from the CP51 record; do not assume it equals the separate CP69 vtable address family without identity/range validation).
- CP51 was based on the already-existing core ~/sp.multikey.core (11,733,532,672 bytes), computed slide 0x4D0000, and the exact CP37/CP38 read-only SQLite databases. The new IDA probe must not reopen or reread those inputs.

### CP38 producer confirmation
- Producer: archive/source/tools/core_sdk_explorer/reflection_catalog_nested_ffield_materialization_cp38.py
- Git blob: 6ca5d772c1c5d83c711e05947a5b329842228098
- Its serialized nested FField metadata writes field_class_descriptor from the exact field["class_pointer"] value, alongside descriptor name ID/status and 0x30-byte FField header bytes. It does not serialize an inferred class-object size.

### Broad real population
- CP47 report: archive/reports/probes/SilverPalace_FField_Offline_Reconciliation_CP47_20261221_143050_66165.txt
- Git blob: a3ebfe1ad571913cedc3e52dce50e6fff5e09eed
- CP47 reconfirmed CP37 canonical FField rows: 132,274; CP38 nested rows: 10,784; class names span the expected concrete FProperty families. This report gives field-class row counts, not a complete distinct descriptor-address list.
- CP53 confirms 31 canonical FFieldClass names and row populations; it is a class-name population check, not a constructor/allocation proof.

## 3. Existing IDA evidence and exclusions

- CP26 registration diagnostic transcript:
  archive/reports/ida/SilverPalace_Reflection_Registration_Diagnostic_IDA_Chat_Transcript_20261220.txt
  blob edcd77fcfcd2f1bd58e9c309d3009d05e01994a9.
- CP26 examined sub_1012D9708 and named it FProperty_RegisterTypeDescriptor; its implementation fills a different property-type descriptor registry and invokes callbacks such as the FArrayProperty/ObjectPropertyBase registration callbacks. This is NOT proven to be the FFieldClass registry. The new probe must not conflate these mechanisms or reuse their names/addresses as FFieldClass constructor evidence.
- CP26 changed selected IDB names/comments. The new probe must be fully read-only and must not apply any further IDB changes.
- CP24 anchor report:
  archive/reports/ida/SilverPalace_Reflection_Anchors_IDA_20261220_163016.txt
  blob a433e9d35dae89ae09f765778c11ea6999a7e52b.
  It surfaced the generic UClass registration string and several unrelated FField-containing names, but did not identify the FFieldClass registry.
- CP25 targeted trace report:
  archive/reports/ida/SilverPalace_Reflection_Targeted_Trace_IDA_20261220_163757.txt
  blob 93be81275c52a609d4c511ae4a61dd33bedb608e.
  It established FField lookup/registration and AddCppProperty context but did not close the concrete FFieldClass constructor/allocation path.
- Latest actual CP69 tail body report:
  archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Tail_TargetBodies_CP69_20261223_043220.txt
  blob e9c0dfc11efe30167ff39cd3a4e6bfb05fec440f.
  It verified imagebase 0x100000000, 40 vtable windows, 431 qword rows, 310 function targets and 197 new function bodies. The scan was bounded to the observed tail through +0x1F8 and did not identify GetFieldSize. That result does not license assigning roles to unexamined slots beyond the observation window.

## 4. Public API used only as search vocabulary

Epic's current API documentation describes:
- FFieldClass constructor arguments: const TCHAR* InCPPName, uint64 InId, EClassCastFlags InCastFlags, FFieldClass* InSuperClass, FConstructFunction* InConstructFn;
- stored members include CastFlags, ClassFlags, ConstructFn, DefaultObject, Id, Name, SuperClass;
- static accessors GetAllFieldClasses() and GetNameToFieldClassMap().
Reference: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/FFieldClass
- FField exposes static Construct overloads and virtual GetFieldSize().
Reference: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/UObject/FField?application_version=5.5

These docs may describe a different engine revision/configuration. Use the names and argument roles only to guide bounded searches. The target binary remains authoritative; no field offsets, object sizes, function names or virtual slots may be asserted from documentation alone.

## 5. Consumer plan and acceptance

The next consumer must:
1. assert the existing IDA imagebase and verify that the CP51 descriptor anchor is mapped/readable;
2. search the concrete property-class string set in the IDA database, enumerate every string xref and owning function, and preserve the exact referenced string and EA;
3. inspect bounded instruction windows and complete function bodies around those references, recording called functions and Hex-Rays status where available;
4. normalize the CP51 runtime/core VA 0x10D6EBB50 to static IDA EA 0x10D21BB50 using the established 0x4D0000 slide; require complete 0x20-byte segment coverage and exact descriptor-byte match before following any xrefs; then record a capped 0x80-byte observation window without inferring object size and promote qwords to body candidates only when they equal exact function starts;
5. report any static class registry/table candidates only when the data layout and population are observed; otherwise leave them UNKNOWN;
6. trace ConstructFn/construction/allocation paths only from verified call/data references, recording allocation sizes as observed constants/expressions and not treating payload widths as object sizes;
7. explicitly report whether FField::GetFieldSize was found and why; if not, preserve it as unresolved;
8. use bounded instruction/decompiler caps with explicit incomplete status;
9. make zero IDB mutations and write no output except the report and clipboard/automatic archive artifacts.

Before handoff, the exact source must pass syntax tests plus a mock IDA API harness for string xrefs, data/code xrefs, function boundaries, missing segments, decode errors, truncation and decompiler unavailable/error cases. The actual user run is the integration gate; no mock result may be labelled real IDA integration.

No claim of GETFIELDSIZE_IDENTIFIED=YES, no claim of FPropertyLayoutValidated=YES, and no move to Stage 3/UFunction is allowed unless independent target-binary evidence closes the Stage 2 layout gate.


## 6. Runtime/core VA versus static IDA EA — address normalization correction (2026-12-23)

The CP51 `ffieldclass_pointer=0x10D6EBB50` is an address read from the existing core address space, not an already-normalized static IDA EA. CP51 records `ComputedSlide=0x4D0000`; other project work independently confirms that runtime/core VAs are IDA EAs plus this slide (for example, the object-array address is translated between the CP core and static IDA database by exactly `0x4D0000`).

Therefore the probe must use:
- observed runtime/core VA: `0x10D6EBB50`;
- confirmed core/IDA slide: `0x4D0000`;
- static IDA EA candidate: `0x10D21BB50` (`0x10D6EBB50 - 0x4D0000`).

The probe now reports both addresses and the normalization expression, then independently verifies that the static EA is mapped and its first 0x20 bytes match the CP51 saved descriptor bytes. If that readback fails, all descriptor-xref following is skipped and the anchor remains unverified. The CP51 runtime address must never be passed directly to IDA xref/segment APIs.

Source update:
- `archive/source/tools/core_sdk_explorer/ffieldclass_registration_construction_trace_cp71.py`
- Commit: `3063330ecb6372dc83f9948db80685a33d7dd7b9`
- Blob: `deed8f30c58a83c20314c3d5f31a0d7da50ddc66`
- Exact source readback verified. This is a source correction, not a real IDA run.

The probe remains subject to syntax, unit and mock-IDA preflight before handoff. No GetFieldSize or layout gate has changed.


## 7. CP71 consumer and mock preflight complete — real IDA integration ready, not yet run (2026-12-23)

The bounded read-only consumer and reproducible mock-IDAPython preflight are committed:

Consumer:
- Path: `archive/source/tools/core_sdk_explorer/ffieldclass_registration_construction_trace_cp71.py`
- Latest source blob: `5726b2733e397dc6814fc8d337cc26aad594d05c`
- Source update commit: `b047998aaee733a5a20e9b4aa5ab32607f629a06`

Test harness:
- Path: `archive/source/tools/core_sdk_explorer/test_ffieldclass_registration_construction_trace_cp71.py`
- Blob: `4761fe48437a941b6a1b2a56ca7fef7b0caa6dc6`

Preflight summary:
- `archive/reports/probes/SilverPalace_FFieldClass_Registration_Construction_CP71_Preflight_20261223.txt`
- Blob: `9a519da3d000e1786e6a6fb37a4cb30cc26b80bb`

**Address normalization is fixed and enforced.** CP51's `0x10D6EBB50` is a runtime/core VA. With the verified slide `0x4D0000`, the static IDA EA candidate is `0x10D21BB50`. The probe prints both values and refuses to enumerate descriptor xrefs unless (a) an IDA segment covers the entire 0x20-byte anchor and (b) the exact 0x20 saved descriptor bytes match. Missing segment, missing bytes or mismatch all skip descriptor-xref enumeration.

The consumer checks the executable path's file size and SHA-256 against the pinned IDA input (223,521,760 bytes; SHA-256 `978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b`) and imagebase `0x100000000` before probing. It is read-only: only IDA string/xref/segment/byte/function/disassembly/decompiler APIs are used. It creates a report and receipt in `/tmp`, copies the finished report to clipboard, and uses the user's authenticated `gh` CLI to archive both under `archive/reports/probes/`, verifying repository root and `j.txt` invariants.

**Preflight result: PASS.**
- Successful workflow run: [51241915662](https://github.com/skirkzhdimenya-source/neznay/actions/runs/51241915662)
- Tested commit: `bbf8449ca4f9cbe5410c7e9e390ef46d0d461ebd`
- Python: 3.11.18 (same Python minor version as the target IDA environment).
- `python -m py_compile`: source and test harness both PASS.
- Mock IDA preflight: all six top-level tests PASS.
- Covered positive run, string xrefs and owner ranking, code/data xrefs, function bounds/body/callees, descriptor anchor success/missing segment/missing bytes/mismatch, decode error/truncation, Hex-Rays unavailable/error/truncation, input-identity abort, GitHub archive readback and invariant failures, and static checks against IDB mutation APIs.
- The mock GitHub archiver is a fake API implementation; it does not prove a real upload from the user's Mac.
- **Real IDA integration remains NOT RUN.** The expected input SHA and anchor mapping must still be confirmed by the consumer in the actual opened database.

Handoff status: `READY_FOR_REAL_IDA_INTEGRATION`, not production-run verified. Keep `GETFIELDSIZE_IDENTIFIED=NO`, `FPropertyLayoutValidated=NO`, Stage 2 OPEN and Stage 3/UFunction BLOCKED. This probe is the next static trace step, not evidence that GetFieldSize or a concrete FProperty size is resolved.


## 8. Final CP71 source and preflight — direct descriptor-window and BLR coverage (2026-12-23)

The final read-only source and mock test harness are pinned as follows:

Consumer:
- Path: `archive/source/tools/core_sdk_explorer/ffieldclass_registration_construction_trace_cp71.py`
- Blob: `6ced795e15b8ea233f83c85accbc8800706c1e3a`
- Commit: `19a7ed475268ddb3c161b4f0e8363622b516071c`

Test harness:
- Path: `archive/source/tools/core_sdk_explorer/test_ffieldclass_registration_construction_trace_cp71.py`
- Blob: `f679040a3896006c8887eb419c2a5e0a0617fbc5`
- Commit: `b486ed4fa42a67e8a1af98fb4004d3874e2b4c97`

Final preflight record:
- Path: `archive/reports/probes/SilverPalace_FFieldClass_Registration_Construction_CP71_Preflight_20261223.txt`
- Blob: `93db19b5fdb401de1630cccfce184348880b26c4`
- Successful run: [51242533597](https://github.com/skirkzhdimenya-source/neznay/actions/runs/51242533597)
- Tested commit `b486ed4fa42a67e8a1af98fb4004d3874e2b4c97`, Python 3.11.18.
- Both source and harness passed `python -m py_compile`; all six top-level mock tests passed.

The final source additionally:
- records direct `BL` and indirect `BLR` call sites; unresolved indirect calls remain visibly unresolved;
- after validating the static descriptor anchor, reads at most 0x80 bytes, clipped at the containing segment boundary;
- prints each qword with mapped-segment and exact-function-start classification;
- promotes a qword to a direct function-body candidate only when it equals the exact start of an IDA function;
- reports that the 0x80-byte window is an observation cap only, not an inferred FFieldClass object extent or size;
- checks the executable SHA/size and imagebase before any substantive inventory;
- performs no IDB mutation, live process access, core or SQLite reads, debugger use, or game-memory writes.

Mock coverage includes success and negative paths for anchor segment missing, raw bytes absent/mismatched, input identity abort, function decode failure/truncation, Hex-Rays unavailable/error/truncation, direct/indirect calls, and mocked archive/root/j.txt verification.

**Real IDA integration is still NOT RUN.** The fake IDA API and fake GitHub archiver are preflight only. The actual run must still verify the pinned binary identity, imagebase, static descriptor bytes/segment, and produce the report from the user's existing IDA database.

Handoff status: `READY_FOR_REAL_IDA_INTEGRATION`, not production-run verified. Keep `GETFIELDSIZE_IDENTIFIED=NO`, `FPropertyLayoutValidated=NO`, Stage 2 OPEN, Stage 3/UFunction BLOCKED.
