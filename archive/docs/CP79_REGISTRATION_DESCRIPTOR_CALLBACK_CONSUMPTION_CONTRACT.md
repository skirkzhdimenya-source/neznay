# CP79 — registration descriptor callback consumption reconnaissance

Date: 2026-12-23  
Roadmap: item 2 — build-specific FField / FProperty model  
Status: input contract established from the actual CP78 source and complete IDA report; no semantic conclusion about FFieldClass::ConstructFn is predeclared.

## 1. Exact question and boundary

CP78's actual IDA run confirmed that `FProperty_RegisterTypeDescriptor` at `0x1012D9708` receives its first argument in X0 and stores its sixth argument (X5) at offset `+0x30` from that first argument. It also appends that record to a global collection and inserts it into a second global structure.

CP79 asks whether code that later reads those registered records loads the value at `+0x30` and invokes it indirectly. This is the next evidence needed to determine the callback's use. CP79 must not assume that the record is an FFieldClass instance or label the member ConstructFn before the read-side evidence is reviewed.

## 2. Exact producer and saved input

- Producer source: `archive/source/tools/core_sdk_explorer/ffieldclass_register_descriptor_consumption_cp78.py`
- Producer blob: `1d79025e278474d8aa92231e76ac949eb910c899`
- Producer commit: `39f4dca43bee8ffb281833a06d004d498e2163f7`
- Actual CP78 report: `archive/reports/probes/SilverPalace_FFieldClass_Register_Descriptor_Consumption_CP78_20261223_091657_63079.txt`
- Report blob: `d0db07eb2b4f04eae493aa9461813462450b3acc`
- Report size: 29,643 bytes
- Report archive commit: `01478f5043d3072fc847d1101c0075e853ddf0c8`
- Report status: `CP78_STATUS=COMPLETE`
- CP78 inspected 9 functions, verified both direct-call sites, and reported `IDB_MODIFIED=NO`.

The CP78 input identity is:
- Executable: `/Users/denisrazuvaev/Library/Containers/io.playcover.PlayCover/Applications/com.elementagames.silverpalace.apple.app/SilverPalaceClient`
- Size: `223521760`
- SHA-256: `978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b`
- Image base: `0x100000000`

## 3. Facts confirmed by CP78

At `FProperty_RegisterTypeDescriptor=0x1012D9708`:
- Function entry X0 is retained as the record base.
- Instruction `0x1012D972C: STR X5, [X0,#0x30]` stores the incoming X5 value at record offset `+0x30`.
- The decompilation expresses the same store as `*(_QWORD *)(a1 + 48) = a6`.
- The record is appended through the global named `qword_10D21A500`; `qword_10D21A508` is read and updated around its count/capacity handling.
- The record is also passed to a routine using the global named `qword_10D21A840`.

These names and addresses are inputs to CP79's IDA name-resolution gate, not semantic declarations about the globals' internal layout.

The exact live instruction anchors in CP78's disassembly are:
- `0x1012D975C: ADRL X8, qword_10D21A508`
- `0x1012D977C: ADRL X0, qword_10D21A500`
- `0x1012D97B0: ADRL X0, qword_10D21A840`

CP79 verifies each anchor mnemonic and its operand target against the resolved global EA before enumerating its xrefs.

## 4. CP79 collection contract

CP79 reads only the pinned CP78 text report. It must:
1. Verify the exact byte count and Git blob hash before parsing.
2. Verify CP78 complete status, 9 functions, 7 transfer targets, 2 direct-call targets, IDB unchanged, and the recorded executable identity.
3. Resolve the exact IDA names `qword_10D21A500`, `qword_10D21A508`, and `qword_10D21A840`; report their live EAs and segment metadata.
4. Enumerate all IDA xrefs to each resolved global and retain source EA, xref type, source disassembly, source segment, and containing function bounds.
5. For every unique source function available, collect the complete bounded function disassembly and decompilation when Hex-Rays is available. Report, without interpreting, each memory operand visibly using offset `+0x30`, each `BR/BLR`, and whether both patterns occur in the same function.
6. Preserve references without a containing function and any decode/truncation errors.
7. Do not invent a static destination for register-indirect branches; retain the exact register operand and surrounding instructions.
8. Do not claim a load from `+0x30` feeds a particular `BLR` unless the report's concrete instruction/decompiler evidence actually establishes that data flow.

Unknowns remain unknown. A matching offset and an indirect call in the same function are only co-occurrence, not proof of a data-flow chain.

## 5. Strict safety and output boundary

- Existing SilverPalaceClient IDA database only; exact path, size, SHA-256, and image-base gate required.
- Read-only IDA APIs only. No IDB renames, comments, types, enums, structures, functions, xrefs, data items, segments, flags, patches, or other mutations.
- No core reads, SQLite reads, live-process access, debugger, Frida, network process inspection, game-memory writes, or new core capture.
- No new tests, fixtures, Actions workflow, terminal log, JSON file, receipt, or temporary directory.
- Read the CP78 report from its existing `/tmp` copy, or stream the pinned GitHub copy directly into memory if absent.
- Create exactly one local CP79 report in `/tmp`, copy that report to the clipboard, and archive exactly that report in `archive/reports/probes/`.
- Preserve all root-level repository entries and file blobs, including the existing user-uploaded CP77 root copy; verify `j.txt` remains blob `14e89f27bdb478bc3e0357b42366823d5b2cc785`.
- Keep `CONSTRUCTFN_IDENTIFIED=NO`, `FPropertyLayoutValidated=NO`, `STAGE_2=OPEN`, and `STAGE_3_UFUNCTION=BLOCKED` until the evidence is independently reviewed.

A CP79 report is a read-side xref/function inventory. It is not, by itself, proof that the +0x30 field belongs to FFieldClass or is semantically named ConstructFn.
