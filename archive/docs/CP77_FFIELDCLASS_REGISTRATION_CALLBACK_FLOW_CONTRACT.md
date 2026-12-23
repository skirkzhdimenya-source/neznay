# CP77 — registration callback flow for the 31 FFieldClass +0x30 targets

Date: 2026-12-23  
Roadmap: item 2 — build-specific FField / FProperty model  
Status: first IDA run reached report assembly but failed with KeyError: 'targets'; consumer revised to retain both CP76 provenance and parsed counts and to enumerate all observed transfers without selecting one.

## 1. Exact question and boundary

CP74 recorded 31 executable function pointers at the candidate FFieldClass descriptor offset +0x30. CP75 proved those addresses are exact starts of functions in the active SilverPalaceClient image and byte-matched the CP74 windows. CP76 enumerated their incoming IDA xrefs.

CP77 asks what happens on the source side of those references:
1. Which complete owner functions contain the 37 ADRL X5,target instructions and the two direct calls to target functions?
2. Which call/branch sites follow each ADRL X5 reference, and what arguments are set up in X0-X7 before the transfer?
3. What direct branch destinations occur after each of the 25 registration-wrapper ADRL X5 sites, and which are verified function starts?
4. What do the 12 static-initialization wrapper functions call after loading the same target address into X5?
5. Which of the observed transfer destinations merit a separate function-body investigation after the complete owner-function evidence has been reviewed?
6. Do the two direct call references in sub_101346B2C represent a separate construction/initialization path?

CP77 is reconnaissance, not semantic promotion. The report must preserve distinct paths and must not rename +0x30 as ConstructFn merely because a callback is passed through X5.

## 2. Exact input producers and saved inputs

### CP76 incoming-xref producer
- Contract: archive/docs/CP76_FFIELDCLASS_CONSTRUCTFN_INCOMING_XREF_CONTRACT.md
- Contract blob: dec73db694ac7b4e6d4f0098fa0cd1114063418b
- Consumer source at actual run: archive/source/tools/core_sdk_explorer/ffieldclass_constructfn_incoming_xrefs_cp76.py
- Source commit: b292e83268212daa6d052e19b445db99cbb2e1bd
- Source Git blob: 09ded5c9c78e3fa0e6ad23aa4ca18df1572af76e
- Actual report: archive/reports/probes/SilverPalace_FFieldClass_ConstructFn_Incoming_Xrefs_CP76_20261223_082759_63079.txt
- Report archive commit: 607c188aa20311252470dbb04df3f26cf8472c00
- Report Git blob: f6c8aab19d44aa2d108fb96aafb7fe1aefb7ed75
- Report bytes: 51,708
- Report SHA-256: e2d2dad9ad6d028b18fd450ad87414fa4ca23ca61705dacc492c049d736dcfef
- The report is complete: CP76_STATUS=COMPLETE, TARGETS_TOTAL=31, TARGETS_WITH_XREFS=31, XREFS_TOTAL=39, CODE_XREFS=2, DATA_XREFS=37, UNKNOWN_XREFS=0, TARGET_XREF_ENUMERATION_ERRORS=0, and IDB_MODIFIED=NO.

### CP75 target-association producer
- Contract: archive/docs/CP75_IDA_CONSTRUCTFN_TARGET_ASSOCIATION_CONTRACT.md
- Contract blob: 769615f661f0a562b6ced93fc4d4dd16645b0d11
- Consumer source at actual run: archive/source/tools/core_sdk_explorer/ffieldclass_constructfn_ida_association_cp75.py
- Source commit: 70344cdaab680f4f47d4760fe4dc484a35c61caa
- Source Git blob: ba3e16a7bf5dbb097987ece4609bcc478897d7f4
- Actual report: archive/reports/probes/SilverPalace_FFieldClass_ConstructFn_IDA_Association_CP75_20261223_080201_63079.txt
- Report archive commit: 8957746fd0a1e9a6a76c5b8787559b80fde27f0f
- Report Git blob: c9c6328064827cb86fdf4b1417df4eb665301ede
- Report bytes: 175,983
- Report SHA-256: 7196c9b2812839a3a561945838170ebc75c7ee79bf4f0ecfe63be6bca2127514
- CP75 independently verified 31/31 target byte matches, 31/31 executable-segment membership, 31/31 exact function starts, and complete non-truncated disassembly.

### Exact active IDA input
- Path: /Users/denisrazuvaev/Library/Containers/io.playcover.PlayCover/Applications/com.elementagames.silverpalace.apple.app/SilverPalaceClient
- Size: 223,521,760 bytes
- SHA-256: 978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b
- Image base: 0x100000000

## 3. Facts confirmed from the actual CP76 producer and report

CP76 source calls idautils.XrefsTo(ea, 0), records idautils.XrefTypeName(type_code), source segment, owner function, disassembly, and bounded context. It caps detailed xref rows at 64 per target; the actual CP76 report shows zero omitted rows for every target.

The 39 actual rows divide into these exact observed groups:

| Group | Count | Actual observation |
|---|---:|---|
| Registration-wrapper tail transfers | 25 | Data_Offset xrefs whose source instruction is ADRL X5,target; context ends with B FProperty_RegisterTypeDescriptor or B j_FProperty_RegisterTypeDescriptor |
| Static-initialization functions | 12 | Data_Offset xrefs whose source instruction is ADRL X5,target; owner functions also call sub_107C07528, sub_107C0738C, sub_107C07530, sub_107C07514 and ___cxa_atexit |
| Direct target calls | 2 | Code_Near_Call xrefs from sub_101346B2C to the Int64Property and SetProperty target functions |

Additional controls:
- All 37 Data_Offset source locations lie inside executable __text; they are code references, not qword cells in a non-executable data segment.
- Their source disassembly is ADRL X5,target.
- CP76 correctly marked SOURCE_QWORD_STATUS=NOT_APPLICABLE_EXECUTABLE_SOURCE for these rows.
- The report records 38 expanded owner functions.
- XREFS_OMITTED=0 for all 31 targets.
- The 25 registration wrappers use both direct name FProperty_RegisterTypeDescriptor and thunk name j_FProperty_RegisterTypeDescriptor. CP77 must resolve their actual branch destinations instead of assuming those names are separate implementations.
- The 12 static-initialization functions are a separate family and must not be folded into the registration-wrapper group.
- The two direct Code_Near_Call rows are separate again; both target functions also have their own ADRL X5 registration references.

CP75 additionally shows two named targets:
- FFieldPathProperty_CreateRegistrationDescriptor at 0x1012DB9E4 allocates 0x78 bytes and initializes fields before calling sub_1013784E0.
- FArrayProperty_CreateRegistrationDescriptor at 0x10137B0E8 allocates 0x80 bytes and initializes fields before calling sub_1012D9FB8.
These are real body observations, not proof of the semantic type of +0x30.

## 4. Consumer parsing contract

CP77 reads exactly two pinned UTF-8 text reports:
1. CP76 report above: 51,708 bytes, SHA-256 and Git blob pinned above.
2. CP75 report above: 175,983 bytes, SHA-256 and Git blob pinned above.

For each input, CP77 uses the existing `/tmp` copy when present. If it is absent, CP77 streams the archived file from the pinned GitHub repository through `gh api` directly into memory. It does not create replacement local input files. Both sources are subjected to the same byte-count, SHA-256 and Git-blob checks before parsing.

Required CP76 records:
- target header: TARGET class=<name> runtime_va=<hex> ida_ea=<hex>
- target fields: TARGET_XREF_STATUS, XREFS_RETURNED, XREFS_CODE_RETURNED, XREFS_DATA_RETURNED, XREFS_UNKNOWN_RETURNED, XREFS_EMITTED, XREFS_OMITTED
- xref row: XREF[nn] from=<hex> to=<hex>
- per-row fields: XREF_TYPE_NAME, XREF_CATEGORY, SOURCE_SEGMENT, SOURCE_FUNCTION, SOURCE_DISASM, SOURCE_QWORD_STATUS
- bounded instructions: CTX ea=<hex> text=<disassembly>
- final summary: TARGETS_WITH_XREFS, XREFS_TOTAL, CODE_XREFS, DATA_XREFS, UNKNOWN_XREFS, TARGET_XREF_ENUMERATION_ERRORS, CP76_STATUS, IDB_MODIFIED

The parser must not treat a Data_Offset xref as evidence of a data pointer. It must independently verify each source instruction in the active IDA database.

Required CP75 records:
- target header and target class name;
- TARGET_STATUS=BYTE_MATCH and BYTE_MATCH=YES;
- FUNCTION_STATUS=EXACT_FUNCTION_START and FUNCTION_START equal to ida_ea;
- exact 16-byte windows already validated by CP75.
CP77 reuses those target function starts; it does not repeat core or SQLite reads.

## 5. CP77 read-only analysis procedure

1. Verify both report byte counts, SHA-256 values, and Git blob hashes before parsing.
2. Verify CP76 final counters and all per-target emitted/omitted counts.
3. Verify active input path, size, SHA-256, and imagebase exactly match the IDA identity above.
4. For every CP76 xref row, verify the live IDA xref still has the recorded source, target, type, and owner-function boundaries.
5. For all 37 ADRL X5 rows, decode the complete source owner function and retain the instruction sequence from the ADRL through the subsequent call/branch and function return. Do not truncate silently.
6. For each of the 25 registration-wrapper rows and 12 static-initialization rows, enumerate every decoded direct B, BL, conditional B.*, CBZ, CBNZ, TBZ and TBNZ target after the ADRL X5 instruction. Preserve the source instruction EA, mnemonic, exact disassembly, target EA and whether the destination lies inside or outside the owning function. Do not select the last branch, presume one branch is the tail transfer, or label any destination as a helper at this stage.
7. For every unique direct-transfer destination, record its segment permissions and IDA function boundaries/name when available. Distinguish exact function starts, addresses inside an existing function, and addresses with no function. Do not inspect or decompile destination bodies in this probe.
8. For the two Code_Near_Call rows, preserve the complete owning function bodies and the exact verified call targets.
9. Keep register-indirect transfers such as BR/BLR visible in the complete disassembly; do not invent a static destination when the target is held in a register. CBZ/CBNZ/TBZ/TBNZ test register values but have explicit immediate branch destinations, which are included in the transfer inventory.
10. Report every X5/W5 use, move, spill, reload and store visible in the complete owner-function bodies. Do not claim how a destination function consumes X5 until a later probe inspects that function body. A pointer being passed as an argument is not proof of its eventual structure field offset.
11. Do not infer a field offset from a decompiler variable name or a generic helper's name. Report raw operand offsets and address calculations.
12. Keep semantic conclusions conservative. The script must always leave CONSTRUCTFN_IDENTIFIED=NO and FPropertyLayoutValidated=NO pending human review of the helper flow and independent field-layout evidence.

## 6. Strict safety boundary

- Existing IDA database only; exact input identity gate required.
- Read-only IDA APIs only.
- No IDB renames, comments, types, enums, structures, functions, xrefs, data items, segments, flags, patches, or other mutations.
- No core reads, SQLite reads, live-process access, debugger, Frida, network process inspection, or game-memory writes.
- No new core capture.
- No new map/HUD/gameplay work; this probe belongs only to Core SDK Explorer Stage 2.
- No IDA database mutations. The probe does not create test fixtures or synthetic IDA state.
- No SystemExit entrypoint; call main() and print only one compact success/failure line in IDA. The full report is copied to the clipboard and archived automatically. No terminal-log file, finalization-receipt file, JSON request-body file, or `cp77_archive_*` directory is created.

## 7. Required outputs and completion controls

Archive exactly one artifact under `archive/reports/probes/`: the full CP77 report. Keep one local copy of that same report in `/tmp` and copy its contents to the clipboard. The upload request body is streamed to `gh api --input -`; no JSON payload file is written.

Before the user run, inspect the exact source changes against this contract and the actual CP75/CP76 producers. Verify the pinned input hashes in the script and confirm that all IDA calls are read-only and bounded. Do not present parser checks or synthetic tests as evidence about the IDA collection path.

Actual IDA integration is established only by the user's run in the existing IDA database and review of its archived full report.

Required final states:
- CP77_STATUS=COMPLETE/PARTIAL/FAILED;
- CP76_REPORT_HASH_MATCH=YES;
- CP75_REPORT_HASH_MATCH=YES;
- IDA_INPUT_IDENTITY_MATCH=YES;
- XREFS_TOTAL=39;
- XREFS_ADRL_X5=37;
- XREFS_REGISTRATION_TAIL=25;
- XREFS_STATIC_INIT=12;
- XREFS_DIRECT_CALL=2;
- IDB_MODIFIED=NO;
- CONSTRUCTFN_IDENTIFIED=NO;
- FPropertyLayoutValidated=NO;
- STAGE_2=OPEN;
- STAGE_3_UFUNCTION=BLOCKED.

A successful CP77 run provides an owner-function and direct-transfer inventory only. It does not establish what a destination function does with X5, close Stage 2, or promote the +0x30 member to ConstructFn.
