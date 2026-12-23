# CP75 — IDA association of FFieldClass +0x30 executable targets

Date: 2026-12-23  
Roadmap: item 2 — build-specific FField / FProperty model  
Status: input contract committed before the CP75 IDA consumer.

## 1. Exact question and boundary

CP74 decoded all six qword targets at descriptor +0x20 and read all 31 qword targets at descriptor +0x30 from the existing core. All 31 +0x30 targets are distinct and uniquely file-backed in the same executable core segment (segment 0, initprot 0x5).

The next question is limited to the currently loaded SilverPalaceClient IDA database:

1. Does the per-address candidate translation `IDA_EA = CP74_runtime_VA - 0x4D0000` map all 31 addresses into the exact loaded executable image?
2. Do all 31 candidate EAs reproduce the exact 16-byte windows captured by CP74?
3. Does IDA already recognize each candidate as a function start, a location inside another function, or not part of a defined function?
4. For recognized functions, what bounded disassembly and direct/indirect call sites are visible?

The translation is a **candidate**, not an assumption. Do not infer identity from subtraction alone. Accept the image mapping only when the imagebase/input fingerprint, executable segment membership and exact byte comparison all pass for that target.

This probe is read-only. No function creation, renaming, comments, patches, type application, structure creation, segment/flag changes, xref creation or any other IDB mutation. Do not define new functions when IDA lacks a function boundary. All method names and semantic assignments remain hypotheses unless behavior is independently validated.

## 2. Exact CP74 producer evidence

Actual CP74 report:
- Path: `archive/reports/probes/SilverPalace_FFieldClass_Parent_Target_Callback_CP74_20261223_072435_54913.txt`.
- Archive commit: `646e7fe5d3624638b3f196177851e044e538e5c8`.
- Git blob: `af0991118b72746588bfc4f0b77c88f443dd64d5`.
- Size: 17,985 bytes.
- SHA-256: `f5b119b2c3512042ef2914bd75ae7bd6c50d3604a4c9e7cfc6fa5ce823cb4cf4`.
- CP74_STATUS=COMPLETE; 6/6 parent targets and 31/31 code targets read; 31/31 code targets classified in executable core segment 0; zero core read failures.
- Core image slide: `0x4D0000`.
- Executable core segment: index 0, VM start `0x1004D0000`, VM size `0xB580000`, file-backed size `0xB580000`, maxprot `0x5`, initprot `0x5`.
- Every row below is extracted from the archived CP74 report. Its `RAW_FIRST_0x10` is the exact byte-matching control.

### CP74 report metadata discrepancy

The actual run used source commit `72f8a8b0182cc946d430254c8f107c9644a00d56`, blob `3dc5bd9c1d291ff5e5fc003aecc357c179866d15`. Its report printed the stale CP73 contract blob instead of the CP74 contract blob. The corrected source commit `28d4c383031e6b46d9c7d1f84bf7bbc0814803df`, blob `1b109b33f1d7c2a8f419e6ebab674529bff975c0`, differs from the actually executed source by only this one metadata string; a normalized byte-for-byte comparison confirmed no behavior changes. CP75 therefore accepts the raw target matrix from the exact archived report, pins its own bytes/SHA/Git blob, and explicitly preserves the CP74 metadata discrepancy as a provenance note. Do not rewrite the archived CP74 report.

## 3. Exact IDA input identity

CP71 already validated the exact executable currently used by the SilverPalaceClient IDA database:
- Input path: `/Users/denisrazuvaev/Library/Containers/io.playcover.PlayCover/Applications/com.elementagames.silverpalace.apple.app/SilverPalaceClient`.
- File size: `223521760` bytes.
- SHA-256: `978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b`.
- IDA imagebase: `0x100000000`.
- CP71 source commit: `f1cc9d92e317db8ff6373c5cf23f217879b71c33`; source blob `2a77d0f846b2fcdfcc5c52780f242316e38cc3cf`.
- CP71 report confirms INPUT_SIZE_MATCH=YES, INPUT_SHA256_MATCH=YES and IMAGEBASE_MATCH=YES.

CP75 must independently repeat all three checks (file size, SHA-256, imagebase) against the active IDA database before reading any target. If any identity check fails, abort before target inspection. Never fall back to another executable path or IDB.

## 4. Per-target address translation and exact byte controls

For each target, compute the candidate static EA as the CP74 runtime VA minus the CP74 computed image slide 0x4D0000. The expected IDA imagebase is 0x100000000. The resulting EAs are candidate translations only.

The CP75 consumer must validate, for each row independently:
- the candidate EA has an IDA segment covering the full 16-byte window;
- the segment is executable according to the IDA segment permissions;
- the first 16 bytes from IDA exactly equal the CP74 raw window;
- instruction/code flags are observed without changing them;
- `ida_funcs.get_func(EA)` is queried read-only and the result classified as EXACT_FUNCTION_START, INSIDE_EXISTING_FUNCTION, or NO_DEFINED_FUNCTION;
- function bounds, size and current name are reported without renaming;
- when an existing function is available, disassemble with a per-function instruction cap of 160 and byte cap of 0x600; record decode errors/truncation and direct/indirect call sites. Do not create or extend functions.

| Property class | CP74 runtime VA | Candidate IDA EA | Exact CP74 16-byte window |
|---|---:|---:|---|
| EnumProperty | `0x1017A6654` | `0x1012D6654` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| FieldPathProperty | `0x1017AB9E4` | `0x1012DB9E4` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| ArrayProperty | `0x10184B0E8` | `0x10137B0E8` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| BoolProperty | `0x10186ECCC` | `0x10139ECCC` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| ByteProperty | `0x101870634` | `0x1013A0634` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| ClassProperty | `0x101872DF0` | `0x1013A2DF0` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| DelegateProperty | `0x101873C50` | `0x1013A3C50` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| InterfaceProperty | `0x101875B74` | `0x1013A5B74` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| LazyObjectProperty | `0x101876AF0` | `0x1013A6AF0` | `ff0301d1f65701a9f44f02a9fd7b03a9` |
| MapProperty | `0x101878FD0` | `0x1013A8FD0` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| MulticastInlineDelegateProperty | `0x101883A38` | `0x1013B3A38` | `ff0301d1f65701a9f44f02a9fd7b03a9` |
| MulticastSparseDelegateProperty | `0x101884334` | `0x1013B4334` | `ff0301d1f65701a9f44f02a9fd7b03a9` |
| NameProperty | `0x1018843F0` | `0x1013B43F0` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| Int8Property | `0x101884CF0` | `0x1013B4CF0` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| Int16Property | `0x101884E18` | `0x1013B4E18` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| IntProperty | `0x101884F40` | `0x1013B4F40` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| Int64Property | `0x101885068` | `0x1013B5068` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| UInt16Property | `0x101885190` | `0x1013B5190` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| UInt32Property | `0x1018852B8` | `0x1013B52B8` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| UInt64Property | `0x1018853E0` | `0x1013B53E0` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| FloatProperty | `0x101885508` | `0x1013B5508` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| DoubleProperty | `0x101885630` | `0x1013B5630` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| ObjectProperty | `0x101886914` | `0x1013B6914` | `ff0301d1f65701a9f44f02a9fd7b03a9` |
| OptionalProperty | `0x10188838C` | `0x1013B838C` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| SetProperty | `0x1018920A8` | `0x1013C20A8` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| SoftClassProperty | `0x101896630` | `0x1013C6630` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| SoftObjectProperty | `0x101896FA0` | `0x1013C6FA0` | `ff0301d1f65701a9f44f02a9fd7b03a9` |
| StructProperty | `0x101898ACC` | `0x1013C8ACC` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| WeakObjectProperty | `0x10189C130` | `0x1013CC130` | `ff0301d1f65701a9f44f02a9fd7b03a9` |
| StrProperty | `0x1018D293C` | `0x10140293C` | `ff8301d1fa6701a9f85f02a9f65703a9` |
| TextProperty | `0x1018D45FC` | `0x1014045FC` | `ff8301d1fa6701a9f85f02a9f65703a9` |

## 5. Semantic decision gates

The output must distinguish:
- `INPUT_IDENTITY=PASS/FAIL`
- `TARGET_TRANSLATION_MATCHED=n/31`
- `TARGET_BYTE_MATCHED=n/31`
- `TARGET_EXECUTABLE_SEGMENT=n/31`
- `EXACT_FUNCTION_START=n`
- `INSIDE_EXISTING_FUNCTION=n`
- `NO_DEFINED_FUNCTION=n`
- `FUNCTION_DISASSEMBLY_COMPLETE=n`
- `FUNCTION_DISASSEMBLY_TRUNCATED=n`

A target may be called an executable function entry only when its input identity, segment, exact bytes and IDA function-start boundary all agree. Even 31/31 function-start matches do not by themselves prove the member semantic is ConstructFn.

Promote `+0x30 = ConstructFn` only if the function/call evidence is compatible with the documented FFieldClass construction contract and the build-specific evidence is coherent across the descriptor family. Otherwise retain `HYP_ConstructFn` / strong candidate wording.

External API reference for context only: Epic documents FFieldClass with a `SuperClass` member, a `ConstructFn` member and constructor parameters `InSuperClass` / `InConstructFn`. That documentation does not supply Silver Palace's offsets; CP74/CP75 build-specific bytes remain authoritative.

## 6. Required safety and completion controls

- `IDA_ACCESSED=YES`; `IDB_MODIFIED=NO`.
- `RENAMES=0 COMMENTS=0 PATCHES=0 TYPES=0 STRUCTURES=0 SEGMENTS=0 FLAGS=0 FUNCTIONS_CREATED=0`.
- `CORE_READ=NO`; `SQLITE_READ=NO`; `LIVE_PROCESS_ACCESS=NO`; `DEBUGGER_USED=NO`; `GAME_MEMORY_WRITTEN=NO`.
- If any target cannot be checked, report PARTIAL with exact per-target status; never fill bytes with zero or infer function boundaries.
- Report, terminal output and finalization receipt must be archived automatically under `archive/reports/probes/`, with Git blob and byte-identical readback checks. Preserve the root layout `["archive","j.txt"]`, unchanged `j.txt` blob `14e89f27bdb478bc3e0357b42366823d5b2cc785`, complete recursive tree (`truncated=false`).

No IDB mutation is permitted. `CONSTRUCTFN_IDENTIFIED=NO` until the actual CP75 IDA report is reviewed. Stage 2 remains OPEN; Stage 3/UFunction remains BLOCKED.
