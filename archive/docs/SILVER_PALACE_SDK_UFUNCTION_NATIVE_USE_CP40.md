# Silver Palace UFunction native-use / IDA cross-check — CP40

## Goal

CP39 produced strong but unpromoted candidates for the UFunction header fields at +0xB4, +0xB6, +0xB8 and +0xD8. CP40 is a narrow static cross-check in the active IDA database:

1. Map every CP39 +0xD8 executable target from the core runtime VA domain into the IDA preferred-VA domain, then test whether it is an IDA function entry, function interior, or unresolved address.
2. Inspect only functions rooted by exact UFunction / ProcessEvent / parameter-metadata strings or existing function names, reporting exact ARM64 memory operands at +0xB4, +0xB6, +0xB8 and +0xD8.
3. Print carefully selected canonical UFunction examples and their direct child FFields, keeping candidate flag bits 7 and 10 unnamed.

This is not a global instruction displacement scan. CP23's broad scan remains rejected as semantic evidence.

## Immutable source and input artifacts

Source:
- `archive/source/tools/core_sdk_explorer/ufunction_header_native_use_ida_probe_cp40.py`
- Final immutable source commit: `1e13ef9cc45078d264b2c36c32b07e6f64dbb55f`
- Final Git blob: `82eeadaa330f50a0f65d2940150dbb84cf52f305`

CP39 sidecar:
- `archive/data/SilverPalace_SDK_UFunction_Header_Survey_CP39_20261221_103305.jsonl.gz`
- 3,129,643 bytes
- SHA-256: `bb2348f0571d318fcea8a740965bd8e207fe670b4b29a5dae1a9e1deee061987`
- Git blob: `f0c7e3624f91a6c9765b9d6f9ce0908acbe33ce5`
- Final immutable data revision used by the download block: `c141113867f0dd86e68043ec19f035d538dd835e`

The sidecar has 76,199 rows: 1 manifest, 23,141 UFunction header candidates and 53,057 canonical direct child-field candidates. CP40 refuses a different byte size, SHA-256, or record population.

## Address-domain gate

CP35 established that the embedded core executable and active IDA executable have the same LC_UUID:
`149022EB-5FDB-350F-8818-F8AB7AE9DAA0`.

The input file was additionally identified by CP26:
- 223,521,760 bytes
- SHA-256 `978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b`
- IDA image base `0x100000000`

CP35 found core runtime slide `0x4D0000`. Thus CP39's embedded main-image function pointers are mapped as:

`IDA_EA = CORE_RUNTIME_VA - 0x4D0000`

CP40 verifies the active IDA input file size, SHA-256, LC_UUID and image base before using any address. It does not treat the runtime and preferred address domains as interchangeable.

## Probe behavior

### +0xD8 pointer map

For every UFunction header row with a CP39 `MAIN_IMAGE_EXEC` +0xD8 target, CP40:
- converts the runtime pointer to an IDA EA using the CP35 slide;
- checks whether the address is in a loaded IDA segment;
- asks IDA whether it belongs to a function and whether it is exactly that function's start;
- reports unique targets, shared target frequencies, and a bounded disassembly sample for exact function entries.

A target mapping to an IDA function entry independently supports the interpretation that +0xD8 stores an executable function pointer. It does not, by itself, prove the Unreal member name `UFunction::Func` or distinguish native thunk, exec-thunk and Blueprint/interpreter dispatch.

### UE-rooted code-use trace

CP40 searches only these exact string/name fragments: `UFunction`, `ProcessEvent`, `ProcessInternal`, `ParmsSize`, `NumParms`, `ReturnValueOffset`, `FunctionFlags`, `ExecFunction` and `CallFunction`.

For functions reached from those string xrefs or existing names, it reports exact ARM64 displacement operands at +0xB4/+0xB6/+0xB8/+0xD8, with bounded local disassembly, direct callers/callees and selected Hex-Rays pseudocode. It does not decode all IDA functions or claim that a missing anchor proves the code path is absent.

### Representative metadata cases

The CP39 sidecar is used to select:
- zero candidate-bit-7 child fields;
- cases where +0xB4 equals the count of candidate-bit-7 child fields and +0xB6 equals the candidate maximum field extent;
- cases with exactly one candidate-bit-10 field whose candidate offset equals +0xB8;
- previously reported concrete Blueprint-heavy examples where available.

The report prints field names/classes and candidate offsets/sizes, but it does not rename bits or treat all direct ChildProperties fields as parameters. Blueprint-generated temporaries and locals remain explicitly distinguished as a known complication.

## Safety and semantic limits

- Existing IDA database only; static inspection.
- No process attachment, live-memory access, game writes, core capture, byte patches, IDB renames, comments, type changes or structure changes.
- No broad scan.
- No automatic semantic promotion.

The following remain NO after CP40 unless separately confirmed by stronger evidence:
- `UFunctionMemberNamesPromoted`
- `CPFBitNamesPromoted`
- `NumParmsValidated`
- `ParmsSizeValidated`
- `ReturnValueOffsetValidated`
- `NativeFuncClassificationValidated`
- `FPropertyLayoutValidated`

## Execution

1. Download the exact immutable CP40 source and CP39 sidecar using the Terminal block provided with this guide.
2. Verify Git blob IDs, byte count and SHA-256; run `python3 -m py_compile` on the IDA script.
3. Open the existing SilverPalaceClient IDA database (image base must be `0x100000000`).
4. In IDA use **File → Script file…** and execute exactly `/tmp/ufunction_header_native_use_ida_probe_cp40.py`.
5. The script writes `/tmp/SilverPalace_UFunction_Header_Native_Use_IDA_CP40_<timestamp>.txt` and copies the full report to the macOS clipboard. Paste the report back for review and archival.

Do not run the script with system Python; it imports IDA modules.

## Acceptance and next step

CP40 is **PREPARED_NOT_RUN** until an actual IDA report is reviewed.

The useful result is not merely the number of matches. Review:
- how many +0xD8 pointers land exactly on IDA function starts versus function interiors/unresolved addresses;
- whether repeated +0xD8 targets cluster into a small number of generic dispatch routines or map to many distinct native functions;
- whether the anchored code contains actual typed loads/stores at +0xB4/+0xB6/+0xB8, and whether caller/callee context establishes the same UFunction object base;
- whether representative CP39 child fields support or contradict the proposed count/extent/return-offset correlations.

Only after that evidence may the next step promote specific member/flag semantics. No IDA rename is part of CP40.


## Actual CP40 IDA run — static cross-check completed (2026-12-21)

### User report preservation

The user pasted the full CP40 IDA report in chat. It is archived as a normalized Chat Receipt, not a byte-identical local IDA/Terminal file:
- `archive/reports/ida/SilverPalace_UFunction_Header_Native_Use_IDA_CP40_Chat_Receipt_20261221.txt`
- Git blob: `dcb6b8eabfcd27d75f803f03eb73a4c9a13edb50`
- 32,468 UTF-8 characters; GitHub content readback matched the created content exactly.
- The receipt explicitly states that newline/chat-rendering normalization was applied and no byte identity with the original local report is claimed.

### Execution identity and CP39 input

- IDA image base: `0x100000000`.
- IDA input size: 223,521,760 bytes.
- IDA input SHA-256: `978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b`.
- IDA UUID: `149022EB5FDB350F8818F8AB7AE9DAA0`, matching CP35 core UUID.
- Runtime-to-IDA conversion passed using CP35 slide `0x4D0000`.
- CP39 sidecar bytes/hash/blob all matched; 76,199 rows with 1 manifest, 23,141 UFunction headers and 53,057 child fields.

### +0xD8 exact target mapping

- UFunction header rows: 23,141.
- Rows with `MAIN_IMAGE_EXEC` at +0xD8: 23,136.
- Null/missing rows: 5.
- Every one of the 23,136 non-null pointers mapped to a loaded IDA code address that is **exactly the start of an IDA function**. No function-interior targets and no unresolved targets were reported.
- Unique target addresses / exact function entries: 19,257.
- Most common target: `0x1013EFAE8`, `sub_1013EFAE8`, referenced by 3,784 UFunction rows.
- Next common targets: `0x104D046BC` by 61 rows and `0x104D04168` by 7 rows; the remaining most-common addresses shown in the report occur twice each.

This is strong independent evidence that the raw +0xD8 qword is an executable function pointer in the tested core/IDA-matched binary. It does **not** by itself prove the C++ member name `UFunction::Func` or distinguish native thunk, exec thunk, Blueprint VM, or shared dispatch behavior.

The sampled `sub_1013EFAE8` body uses indirect virtual calls at byte offsets +632 and +640 and a property-like iteration path through `sub_10129CFCC`; it reads a count at candidate object +44, a stride at +48, and a qword at +56, then either zeroes output bytes or calls a virtual at +312 for each item. This is suggestive of generic function/property execution or parameter handling, but CP40 did not establish the receiver types or the exact semantics of these offsets. No rename is justified.

### Anchored code-use scan and false-positive review

- 14 string anchors, 16 name candidates and 17 anchored functions were enumerated.
- The only exact candidate displacement hit in the selected anchored functions was +0xB8, four instructions/sites in `sub_104CFABF4`.
- The decompilation and disassembly show those +0xB8 operands address a stack local, `[SP,#0x130+var_78]`, and not a UFunction object member. This is a concrete stack-relative false positive.
- The string `attempt to call UFunction` anchors `sub_104CFABF4`, which is a Lua/UFunction call-guard/error path: it produces errors for released objects and Lua Initialize calls, checks object/function state, and uses virtual dispatch. The CP40 report did not prove that this code reads +0xB4/+0xB6/+0xB8/+0xD8 from a UFunction header.
- Other `ProcessEvent`/ `ProcessInternal` name hits are Objective-C/Swift/FBSDK/CRI audio code or Objective-C message thunks. They are unrelated false-positive lexical matches, not Unreal ProcessEvent evidence.
- Therefore CP40 did not produce a genuine UE-rooted direct native-code use for +0xB4/+0xB6/+0xB8. This does not disprove the CP39 correlations; it only means the narrow string/name roots did not find the consuming code.

### Representative metadata cases

- `SetWidgetAlignment`: +0xB4=6, six candidate-bit-7 child fields, +0xB8=0xFFFF; it uses common D8 target `sub_1013EFAE8`.
- `SetWidgetPadding`: +0xB4=4 and four candidate-bit-7 fields; same common target.
- `QuickSortString`: +0xB4=4 and four candidate-bit-7 fields; same common target.
- `OnHitPerformance`: +0xB4=5 and five candidate-bit-7 fields; same common target.
- `Test Point for Occlusion`: +0xB4=4 and four candidate-bit-7 fields; same common target.
- `ExecuteUbergraph_BP_Weather`: +0xB4=1 and one candidate-bit-7 field; same common target.
- Zero-candidate-field cases include `AbilityConfirmOrCancel__DelegateSignature` and `AbilityListGranted`; both have +0xB4=0, +0xB6=0 and no direct child fields, with executable +0xD8 targets.
- `_GetConvertedTextFromLocalizationIdsAndTryRemember`: +0xB4=4, four candidate-bit-7 fields, +0xB6=56 exactly equals the candidate maximum field extent, and +0xB8=40 equals the unique candidate-bit-10 `ReturnValue` field offset.
- Its `__Overridden` variant independently repeats the same 4 / 56 / 40 pattern and unique `ReturnValue` field at offset 40.
- `AbandonPlotItem`: +0xB4=3, +0xB6=6, +0xB8=5; unique candidate-bit-10 field is `ReturnValue` at offset 5.
- `AbilityTargetDataFromActor`: +0xB4=2, +0xB6=48, +0xB8=8; unique candidate-bit-10 field is `ReturnValue` at offset 8.

These examples strengthen the CP39 interpretation candidates for parameter count, parameter extent/size, and return-value offset, and the candidate property bits. However, the candidate names/bits are not promoted by CP40 because direct same-object native use was not found in the selected anchors, and the script's exact-displacement search can legitimately encounter stack variables.

### Final semantic status

CP40 completed as an IDA pointer-boundary and bounded anchor cross-check:
- `D8ExecutablePointerCandidate=STRONGLY_SUPPORTED`
- `UFunctionFuncMemberNamePromoted=NO`
- `NativeFuncClassificationValidated=NO`
- `NumParmsValidated=NO`
- `ParmsSizeValidated=NO`
- `ReturnValueOffsetValidated=NO`
- `CPFBitNamesPromoted=NO`
- `FPropertyLayoutValidated=NO`

No IDB renames, comments, byte patches, type or structure changes, process attach, live-memory reads, game writes or core captures occurred.

### Next targeted action

Do not repeat the broad scan and do not widen the generic `ProcessEvent` string search. The highest-value next trace is tightly scoped to:
1. `sub_1013EFAE8` and its adjacent `sub_1013EFC04` plus `sub_10129CFCC`, to establish the common +0xD8 target's receiver/call contract and whether its body is a generic script/parameter dispatcher;
2. `sub_104D046BC` and `sub_104D04168`, representing the second and third most common exact +0xD8 targets;
3. `sub_104CFABF4` and selected direct callers/callees, only insofar as it exposes a verified UFunction invocation route.
The follow-up must inspect exact function bodies, incoming data/code xrefs, direct callers/callees and vtable-call argument setup. It must not infer the meaning of +0xD8 from function-pointer shape alone.
