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
