# CP69 IDA vtable +0xE8 target-body reconnaissance — input contract

Date: 2026-12-22
Status: **input contract confirmed before implementation**; all 18 target method roles remain UNKNOWN.

## 1. Objective and hard boundaries

Inspect the complete static function bodies reached by the exact vtable qword at byte offset +0xE8 in the 40 CP69 FField vtable address points. The existing +0xD8 entry in all 40 tables is the same forwarding thunk, 0x10129F00C, which loads the current object's vtable entry at +0xE8 and tail-branches to it. The next bounded question is therefore the concrete behaviour of those 18 unique +0xE8 implementations.

The probe must not infer a method name from the slot number, function shape, calling convention, or public Unreal source. In particular, it must not assign GetFieldSize to +0xE8 or to any target without independent evidence.

Scope: existing IDA Pro 9.4 database, static read-only analysis only. No CP37/CP38 SQLite, no core, no live process, no debugger, no live-memory reads, no game-memory writes, no IDB renames/comments/patches/type changes/structure edits.

## 2. Exact producers and immutable inputs

### Input A — raw vtable tail report

- Path: archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Tail_CP69_20261222_184307.txt
- Git blob: 5ba5ea712e400559df1749d8cb10bc2e63b219c5
- Size: 742,771 bytes; 3,987 lines.
- Producer source: archive/source/tools/core_sdk_explorer/ffield_getfieldsize_cp69_vtable_tail_recon_probe.py
- Producer commit/blob: 84952f32dbe9b095affc316f08b76c22a11615e2 / 9120e20a78b4ad5baefbed6f43871e795bcc343c
- The producer embeds the exact 40 (FField class, preferred-image vtable EA) address points and reads 8-byte raw qwords within bounded __const windows. The windows are not asserted to be complete vtable extents.

Actual saved-data facts:
- Exactly 40 VTABLE_WINDOW blocks.
- Every block contains a readable RAW_QWORD offset=0xE8 classified TARGET_HAS_FUNCTION.
- All 40 storage EAs are vtable + 0xE8; all 40 raw values are executable targets with an IDA function record.
- Deduplication of the 40 values yields exactly 18 target EAs.

### Input B — previous common-span target-body report

- Path: archive/reports/probes/SilverPalace_FProperty_GetFieldSize_Target_Bodies_CP69_20261222_185901.txt
- Git blob: 0e4e6f4c4e7048ee2dc2e0ca6e8e0a84e104b94a
- Size: 413,014 bytes; 4,797 lines.
- Producer source: archive/source/tools/core_sdk_explorer/ffield_getfieldsize_cp69_target_body_recon_probe.py
- Producer commit/blob: fe0f663621c0ff54a832199710613bc09af33c19 / ed027baa08214e1d99095475a3eef60435159197

The previous producer's actual run inspected 660 unique targets from the common +0x20..+0x198 pointer span. For each function, the output records the function start/end/name, body size, source classes and the offsets at which it was observed. Filtering its actual records for offset 0xE8 yields exactly the same 18 unique targets as Input A, with identical IDA function boundaries.

The following are report-derived boundaries, not semantic names. The probe must compare the current IDA function record against these exact start/end pairs before body inspection.

| Expected function start | Expected exclusive end | Body bytes | Source class family |
|---|---|---:|---|
| 0x1012D7860 | 0x1012D7BF8 | 0x398 | EnumProperty |
| 0x1012DC224 | 0x1012DC40C | 0x1E8 | FieldPathProperty |
| 0x10137E878 | 0x10137EB38 | 0x2C0 | ArrayProperty |
| 0x101382CE0 | 0x101382FD4 | 0x2F4 | Class/LazyObject/Object/WeakObject |
| 0x10139FF1C | 0x1013A0068 | 0x14C | BoolProperty |
| 0x1013A1B94 | 0x1013A1DB4 | 0x220 | ByteProperty |
| 0x1013A1DB4 | 0x1013A1E54 | 0xA0 | Double/Float/Int*/UInt* |
| 0x1013A4524 | 0x1013A461C | 0xF8 | DelegateProperty |
| 0x1013A62E8 | 0x1013A6500 | 0x218 | InterfaceProperty |
| 0x1013AE714 | 0x1013AECF0 | 0x5DC | MapProperty |
| 0x1013B2934 | 0x1013B2BF4 | 0x2C0 | MulticastInline/SparseDelegate |
| 0x1013B46F8 | 0x1013B48D8 | 0x1E0 | NameProperty |
| 0x1013B9860 | 0x1013B9A0C | 0x1AC | OptionalProperty |
| 0x1013C435C | 0x1013C4794 | 0x438 | SetProperty |
| 0x1013C7684 | 0x1013C7970 | 0x2EC | SoftClass/SoftObject |
| 0x1013C9578 | 0x1013C9744 | 0x1CC | StructProperty |
| 0x101402F1C | 0x1014030F4 | 0x1D8 | StrProperty |
| 0x101404CA8 | 0x101404EAC | 0x204 | TextProperty |

## 3. Exact 40-row input matrix

Every row below comes from the actual Input A RAW_QWORD offset=0xE8 record. Addresses are preferred-image IDA EAs from the saved IDA report, not runtime/core pointers.

| FField class label | Vtable EA | Expected qword at vtable + 0xE8 |
|---|---|---|
| ArrayProperty | 0x10B6337A8 | 0x10137E878 |
| BoolProperty | 0x10B637728 | 0x10139FF1C |
| BoolProperty | 0x10B645E90 | 0x10139FF1C |
| ByteProperty | 0x10B637938 | 0x1013A1B94 |
| ByteProperty | 0x10B644810 | 0x1013A1B94 |
| ClassProperty | 0x10B637BB8 | 0x101382CE0 |
| DelegateProperty | 0x10B637DC0 | 0x1013A4524 |
| DoubleProperty | 0x10B62C068 | 0x1013A1DB4 |
| EnumProperty | 0x10B62EA28 | 0x1012D7860 |
| EnumProperty | 0x10B647F68 | 0x1012D7860 |
| FieldPathProperty | 0x10B62ED28 | 0x1012DC224 |
| FloatProperty | 0x10B62BB48 | 0x1013A1DB4 |
| FloatProperty | 0x10B645A10 | 0x1013A1DB4 |
| Int16Property | 0x10B639170 | 0x1013A1DB4 |
| Int64Property | 0x10B62B148 | 0x1013A1DB4 |
| Int8Property | 0x10B638F30 | 0x1013A1DB4 |
| IntProperty | 0x10B62A6E8 | 0x1013A1DB4 |
| IntProperty | 0x10B644ED0 | 0x1013A1DB4 |
| InterfaceProperty | 0x10B637F70 | 0x1013A62E8 |
| LazyObjectProperty | 0x10B638120 | 0x101382CE0 |
| MapProperty | 0x10B638368 | 0x1013AE714 |
| MulticastInlineDelegateProperty | 0x10B638738 | 0x1013B2934 |
| MulticastSparseDelegateProperty | 0x10B638918 | 0x1013B2934 |
| NameProperty | 0x10B638B00 | 0x1013B46F8 |
| NameProperty | 0x10B646E20 | 0x1013B46F8 |
| ObjectProperty | 0x10B6395F0 | 0x101382CE0 |
| ObjectProperty | 0x10B646040 | 0x101382CE0 |
| OptionalProperty | 0x10B6398B8 | 0x1013B9860 |
| SetProperty | 0x10B63ABA8 | 0x1013C435C |
| SoftClassProperty | 0x10B63AD98 | 0x1013C7684 |
| SoftObjectProperty | 0x10B63AFA0 | 0x1013C7684 |
| StrProperty | 0x10B642D70 | 0x101402F1C |
| StructProperty | 0x10B63B1A8 | 0x1013C9578 |
| StructProperty | 0x10B647690 | 0x1013C9578 |
| TextProperty | 0x10B642FB0 | 0x101404CA8 |
| TextProperty | 0x10B647DB8 | 0x101404CA8 |
| UInt16Property | 0x10B6393B0 | 0x1013A1DB4 |
| UInt32Property | 0x10B62ABE8 | 0x1013A1DB4 |
| UInt64Property | 0x10B62B608 | 0x1013A1DB4 |
| WeakObjectProperty | 0x10B63B458 | 0x101382CE0 |

Reconciliation of this saved matrix:
- Rows: 40; unique vtable addresses: 40; distinct class labels: 31.
- Every row has a nonzero pointer classified TARGET_HAS_FUNCTION.
- Unique target EAs: 18.
- The previous body report has exactly one target record for each of the 18 EAs.
- All 40 report-derived target ranges match the 18 previous-report function ranges after integer-address normalization: 0 mismatches.
- Multiple table rows may legitimately share one implementation address; this is part of the observed binary data and must be preserved, not treated as an error.

## 4. Consumer contract

At runtime in the user's existing IDA database, the new probe must:

1. Require image base 0x100000000 before reading any candidate address.
2. Revalidate all 40 source address points and read exactly one little-endian 64-bit qword at vtable + 0xE8 for each row.
3. Preserve unreadable bytes, zero/null pointers, non-__text targets, missing function records and boundary mismatches as distinct hard-failure statuses. Do not coerce any of these to zero or skip silently.
4. Require the exact 40 expected target pointers, exactly 18 unique targets, 31 class labels and the exact per-target function start/end pairs listed above. Abort before disassembling any body if the inventory differs.
5. Inspect each of the 18 unique function bodies once, from its exact IDA function range. Record all decoded instructions unless an explicit cap is hit; report every decode failure and any truncation.
6. Attempt Hex-Rays pseudocode for all 18 targets. Preserve unavailable, no-pseudocode and decompiler-error states separately; explicitly mark pseudocode truncation if a cap is reached.
7. Record direct call/branch references from each body and incoming code references to each target. Keep indirect BLR/BR dispatches distinct from direct calls; do not invent a direct callee for an indirect dispatch.
8. Preserve source-class provenance and the number of vtable rows referencing each implementation.
9. Write an exclusive report under /tmp and copy the complete report text to Clipboard. The IDA script does not upload to GitHub automatically.

No functions may be renamed and no comments, types, bytes or structures may be changed.

## 5. Acceptance criteria and current unknowns

Acceptance:
- 40/40 current IDA vtable qwords match Input A exactly.
- All 18 current IDA function records match Input B start/end boundaries exactly.
- All 18 functions have explicit disassembly, Hex-Rays status, call/reference summaries and complete/truncated status.
- No IDB mutation, core/SQLite access, process attach, debugger, live-memory read or game-memory write.
- No semantic method name is assigned by the probe.
- Final report states GETFIELDSIZE_IDENTIFIED=NO unless later evidence independently proves otherwise; FPropertyLayoutValidated=NO; Stage 2 OPEN; Stage 3/UFunction BLOCKED.

Still UNKNOWN:
- What virtual operation is represented by +0xE8.
- Whether the +0xD8 thunk is a wrapper/adjustor for an inherited property method or serves another ABI/compiler purpose.
- Whether any of the 18 +0xE8 bodies participate in the concrete FField allocation-size path.
- The actual target-build FField::GetFieldSize() slot and concrete class allocation sizes.
- Whether the public Unreal header snapshot corresponds to this exact game build.

The next decision after inspecting the 18 bodies must be evidence-based: if their role is unrelated to object sizing, stop pursuing this thunk edge and trace the actual FFieldClass construction/allocation path. Do not proceed to Stage 3/UFunction merely because this subtask is complete.


## 6. Actual CP69 IDA run — semantic role resolved (2026-12-22)

Actual report archived at:
- `archive/reports/probes/SilverPalace_FProperty_GetFieldSize_SlotE8_Targets_CP69_20261222_193044.txt`
- Git blob: `b4b7553f9f711b5e2c0d9287074b704a1b519d07`
- 407,186 bytes; 6,177 lines.

The exact final probe source was:
- `archive/source/tools/core_sdk_explorer/ffield_getfieldsize_cp69_slot_e8_target_body_probe.py`
- Git blob: `4a421e6f552c38c1deda08ae8768c51ac35cd8a3`
- Source commit: `74d346fc5088dea7227a2672b0d5210fca1a0f4b`

Actual run validation:
- 40/40 current vtable +0xE8 qwords matched the exact matrix; 31 classes; 18 unique targets; all 18 function boundaries matched.
- 18/18 function bodies decoded completely: 2,722 decoded instruction items; zero decode failures.
- Hex-Rays 18/18 OK; no truncation, no missing pseudocode, no decompiler errors/unavailable cases.
- IDB unmodified; no process/core/SQLite/live-memory/debugger access.
- `GETFIELDSIZE_IDENTIFIED=NO`; `FPropertyLayoutValidated=NO`.

### +0xE8 is FProperty::ExportText_Internal, not GetFieldSize

High-confidence identification from the target binary:
- All 18 decompiled targets have the receiver plus seven explicit arguments, matching Unreal Engine 5.5's documented `FProperty::ExportText_Internal` virtual signature: FString output, value/container pointer, EPropertyPointerType, default value, parent, PortFlags and ExportRootScope.
- Per-class behaviour confirms text export: Bool builds textual true/false output; Enum resolves enumerator text and an invalid case; Name/Str/Text produce textual representations; object/interface/delegate properties export references/names; array/map/set/optional/struct paths emit composite delimiters and recursively delegate nested export.
- The common output append helper `sub_100F84DBC` is a direct BL target 41 times across the 18 bodies.
- Official API signature: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/UObject/FProperty/ExportText_Internal?application_version=5.5

The +0xD8 thunk `0x10129F00C` forwards to vtable +0xE8 after:
`MOV X7,X6; MOV X6,X5; MOV X5,X4; MOV X4,X3; LDR X8,[X0]; LDR X8,[X8,#0xE8]; MOV W3,#0; BR X8`.
This shifts later arguments and supplies zero for the new pointer-type parameter. It strongly resembles an adapter from an older ExportTextItem-style virtual signature into ExportText_Internal. The exact name of the wrapper remains unconfirmed and must not be assigned in IDA.

Therefore:
- Stop probing +0xD8/+0xE8 for GetFieldSize.
- +0x160 remains a payload/value representation-width candidate (1/2/4/8), not FProperty object size.
- The actual GetFieldSize slot and concrete object sizes remain UNKNOWN.
- Zero direct incoming code xrefs at each function entry does not imply the virtual functions are unused; their addresses are referenced via vtable data.
- `DIRECT_CODE_XREF_TARGET` report rows include intra-function control-flow targets and are not, as a group, an external callee list.

### Next offline step

Reprocess the saved CP69 660-target common-span report together with the 40-vtable tail report. Group constant-return candidate bodies by vtable byte offset and class provenance, excluding +0x160 payload-width implementations. Test whether any other observed virtual offset returns plausible concrete class-instance sizes. Only if the saved artifacts cannot answer the question should the next read-only IDA inspection follow the actual FFieldClass construction/allocator/GetFieldSize call path.

Stage 2 remains OPEN; `FPropertyLayoutValidated=NO`; Stage 3/UFunction remains BLOCKED.
