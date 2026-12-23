# CP76 — incoming xref provenance for the 31 FFieldClass +0x30 targets

Date: 2026-12-23  
Roadmap: item 2 — build-specific FField / FProperty model  
Status: input contract committed before the CP76 consumer.

## 1. Exact question and boundary

CP75 has already verified that all 31 CP74 +0x30 candidate addresses map to the exact active SilverPalaceClient executable, belong to an executable IDA segment, match the exact 16-byte windows from the archived CP74 report, are recognized as exact starts of existing functions, and have bounded function bodies with no decode errors or truncation.

CP75 recorded outgoing call sites from those bodies, but did not record incoming references to the 31 function entries. CP76 asks only:

1. Which IDA code and data xrefs point to each of the 31 exact function starts?
2. What is the numeric and readable xref type for every returned reference?
3. Where is each xref stored (source segment and, where available, owning function)?
4. What bounded disassembly context surrounds each source site?
5. For data references whose source location is a readable 8-byte data item, do the stored qword bytes equal the exact target EA?

The result must preserve the difference between explicit code xrefs (Code_*), explicit data xrefs (Data_*), unknown/unclassified xref types, and xref sources inside executable segments versus non-executable/data segments.

A data xref is not automatically a field-layout proof. A function-entry reference in data supports pointer-storage evidence but does not by itself identify the owning structure member or its semantic role.

## 2. Exact CP75 producer and real saved input

Actual CP75 report:
- Path: archive/reports/probes/SilverPalace_FFieldClass_ConstructFn_IDA_Association_CP75_20261223_080201_63079.txt.
- Archive commit: 8957746fd0a1e9a6a76c5b8787559b80fde27f0f.
- Git blob: c9c6328064827cb86fdf4b1417df4eb665301ede.
- Size: 175,983 bytes.
- SHA-256: 7196c9b2812839a3a561945838170ebc75c7ee79bf4f0ecfe63be6bca2127514.
- Actual run tag: 20261223_080201_63079.
- The CP75 finalization receipt records TARGETS_TOTAL=31, TARGETS_BYTE_MATCHED=31, TARGETS_EXACT_FUNCTION_START=31, TARGETS_INSIDE_FUNCTION=0, TARGETS_NO_FUNCTION=0, and IDB_MODIFIED=NO.
- The terminal log and report were archived with byte-identical readback.
- CP75 actual consumer source at run time: commit 70344cdaab680f4f47d4760fe4dc484a35c61caa, Git blob ba3e16a7bf5dbb097987ece4609bcc478897d7f4. Its later change to suppress normal SystemExit(0) is not part of this CP75 run and does not change the archived report.

The report schema used by CP76 is the actual CP75 serialized text:
- one header line per target: TARGET class=<name> runtime_va=0x... ida_ea=0x...
- immediately following result fields include TARGET_STATUS=BYTE_MATCH, BYTE_MATCH=YES, FUNCTION_STATUS=EXACT_FUNCTION_START, FUNCTION_START=0x..., FUNCTION_NAME=...
- the report summary includes TARGET_BYTE_MATCHED=31/31, EXACT_FUNCTION_START=31, and CP75_STATUS=COMPLETE.

CP76 must parse this exact file and verify its exact byte count, SHA-256 and Git blob SHA-1 before making any IDA xref query. It must reject missing, truncated, malformed, tampered, duplicated or incomplete target rows; it must not reconstruct rows from this contract or hardcode the target matrix in its implementation.

## 3. Exact target image identity

The active SilverPalaceClient IDA input is pinned by CP75:
- Path: /Users/denisrazuvaev/Library/Containers/io.playcover.PlayCover/Applications/com.elementagames.silverpalace.apple.app/SilverPalaceClient.
- Size: 223,521,760 bytes.
- SHA-256: 978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b.
- IDA imagebase: 0x100000000.

CP76 must independently verify path, size, SHA-256 and imagebase against the active database before xref enumeration. No alternative binary path or IDB fallback is allowed.

## 4. Xref API contract and previous real consumer evidence

The earlier CP71 real IDA consumer used this exact API path:
- source: archive/source/tools/core_sdk_explorer/ffieldclass_registration_construction_trace_cp71.py;
- helper: xrefs_to(ea);
- implementation: list(idautils.XrefsTo(int(ea), 0));
- fields consumed from each returned xref: xref.frm and xref.type;
- readable xref context: idc.generate_disasm_line(frm, 0);
- owner function: ida_funcs.get_func(frm).

That CP71 real IDA run successfully enumerated the actual property-name string xrefs and recorded 40 xref rows. Its later FFieldClass descriptor-anchor path was skipped because the then-candidate descriptor address could not be verified in the static IDA database. CP76 reuses only the already exercised IDAPython xref enumeration API, not the failed descriptor mapping assumption.

Hex-Rays IDAPython documentation:
- idautils.XrefsTo(ea, flags=0) returns all references to the address; flags=0 is the established CP71 usage.
- idautils.XrefTypeName(typecode) provides the readable xref kind.
- Documented type names include Code_Far_Call, Code_Near_Call, Code_Far_Jump, Code_Near_Jump, Code_User, Ordinary_Flow, and data types such as Data_Offset, Data_Write, Data_Read, Data_Text, Data_Informational, and Data_Unknown.
- Official references: https://python.docs.hex-rays.com/namespaceidautils.html and https://python.docs.hex-rays.com/ida_xref/index.html.

The consumer must preserve each xref's raw numeric type and the readable type name. It may group names beginning with Code_ and Data_; any other value remains UNKNOWN. It must not infer the reference kind from the source segment or owning function when the API type is available.

## 5. Per-xref observations and bounded context

For each of 31 target function EAs:
- call idautils.XrefsTo(target_ea, 0) exactly once;
- capture every xref returned, subject only to the per-target reporting cap below;
- record from, to, raw type, idautils.XrefTypeName(type), source segment name/start/end/permissions, source disassembly line, and owner-function name/start/end when defined;
- retain unknown xref types as raw observations rather than dropping them.

For each xref source:
- inspect at most 4 preceding and 8 following IDA item heads around the source (instruction/data heads as returned by the existing CP71 context helper pattern);
- do not create instructions, functions, xrefs or data items;
- if the xref source is inside a function, report the function bounds and context only; do not make a semantic function-name assignment.

For each emitted xref whose source segment is non-executable and has at least 8 readable bytes remaining:
- read exactly 8 bytes at the xref source address;
- report the raw bytes and their little-endian qword value;
- report RAW_QWORD_EQUALS_TARGET=YES/NO;
- if the read is short, absent, or crosses the segment boundary, report the specific unavailable/boundary status. Never substitute zero.
For executable source segments, do not interpret instruction bytes as a stored pointer qword.

The 64-per-target cap is a report/inspection cap only:
- XrefsTo must still be fully enumerated for each of the 31 targets;
- total counts by xref category must include every returned xref, including rows omitted from detailed output;
- qword reads and detailed source context are performed only for emitted rows;
- summary fields measuring exact qword matches must explicitly identify that their scope is emitted rows only.

Bounds:
- max xrefs emitted per target: 64; report the number omitted when the API returns more;
- max context heads before: 4;
- max context heads after: 8;
- max unique owner functions with expanded context: 128;
- all counts must distinguish returned totals from emitted/capped totals.

## 6. Interpretation gates

Possible observations:
- Exact data xrefs from non-executable data segments to the function entries are consistent with static callback-pointer storage.
- Code xrefs to an entry may indicate a direct call or jump.
- No returned xref is not evidence that the callback is unused; IDA may not have recognized all references or may represent indirection through another mechanism.
- Repeated references or table-like source locations do not independently establish a specific structure layout.
- Function names such as FArrayProperty_CreateRegistrationDescriptor and FFieldPathProperty_CreateRegistrationDescriptor remain observed IDA names, not semantic proof.
- Even if all 31 functions have data xrefs, CP76 must not promote +0x30 = ConstructFn until the pointer-storage source, descriptor identity/offset relationship and call/dispatch semantics are independently coherent for this build.

## 7. Strict read-only boundaries

- static IDA database only;
- no core read, SQLite access, process attach, debugger, Frida, live-memory read or game-memory write;
- no IDB mutation: no rename, comment, patch, type, enum, structure, segment, flag, function, xref, or data-item creation;
- no new core capture;
- active IDA input path/size/SHA/imagebase validation required;
- report and full terminal output copied to clipboard when available and archived automatically under archive/reports/probes/;
- verify Git blob SHA, SHA-256, byte count and byte-identical readback;
- preserve root entries exactly archive, j.txt;
- preserve j.txt blob 14e89f27bdb478bc3e0357b42366823d5b2cc785;
- verify complete recursive repository tree with truncated=false.

Required report status fields:
- CP76_STATUS=COMPLETE/PARTIAL/FAILED;
- TARGETS_TOTAL=31;
- TARGETS_WITH_XREFS=n;
- XREFS_TOTAL=n;
- CODE_XREFS=n;
- DATA_XREFS=n;
- UNKNOWN_XREFS=n;
- TARGETS_WITH_DATA_POINTER_MATCH=n;
- IDB_MODIFIED=NO;
- all mutation counters zero;
- all prohibited external-access counters NO;
- CONSTRUCTFN_IDENTIFIED=NO;
- FPropertyLayoutValidated=NO;
- STAGE_2=OPEN;
- STAGE_3_UFUNCTION=BLOCKED.

No result from CP76 alone may close Stage 2 or promote ConstructFn.
