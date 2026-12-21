# Silver Palace UFunction +0xD8 dominant target trace — CP42

## Purpose

CP41 identified the dominant raw +0xD8 target as IDA EA `0x1013EFAE8`, referenced by 3,784 UFunction rows (3,756 canonical + 28 aliases). CP40 independently mapped every non-null +0xD8 pointer to an exact loaded IDA function entry, but did not establish the receiver/call contract or dispatch category.

CP42 is a narrow static inspection of that exact function and immediate context. It is not a new population scan and is not a broad reverse-engineering pass.

## Pinned source

- Path: `archive/source/tools/core_sdk_explorer/ufunction_d8_dispatch_target_trace_ida_cp42.py`
- Immutable source commit: `f800dd3dd57698b24c708d060d250f57699fddf4`
- Git blob: `ec74783ef22d0259bd5e3eb015256cc1df5c3150`
- Source readback: exact match from GitHub.
- The script is self-contained and uses the existing IDA database; it has no CP32/CP39/CP41 sidecar dependency.

## Identity gate

The script stops unless the active IDA database matches the previously validated executable:
- image base `0x100000000`;
- input size 223,521,760 bytes;
- SHA-256 `978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b`;
- Mach-O LC_UUID `149022EB5FDB350F8818F8AB7AE9DAA0`.

This keeps the existing core/IDA preferred-address relationship grounded in CP35's confirmed slide `0x4D0000`.

## Bounded inspection scope

1. Require `0x1013EFAE8` to be an exact IDA function start.
2. Emit its bounded disassembly (up to 520 instructions) and Hex-Rays pseudocode (up to 24,000 characters).
3. Enumerate incoming code references to the exact function start; emit at most 160 xref rows, up to 32 caller functions, and bounded instruction windows around sampled references.
4. Enumerate incoming data references to the target function start (up to 32).
5. Count direct callees reached by direct `BL` instructions; list the most common and emit detail for a bounded top set.
6. Record indirect `BLR`/authenticated-indirect call sites with nearby register/stack setup. These are not automatically classified as Unreal dispatch calls.
7. Inspect two previously identified support addresses, `0x1013EFC04` and `0x10129CFCC`, only when they resolve to exact function starts.

The report is descriptive. It does not infer a receiver type from a register name, infer a virtual target from a vtable slot without the necessary object/type evidence, or infer native/exec-thunk/Blueprint VM/Lua semantics from sharing frequency alone.

## Safety and semantic limits

- Existing IDA database only; static inspection.
- No process attachment, live-memory read, game write, core capture, IDB rename/comment, instruction patch, type-info or structure change.
- No global displacement scan; no all-functions scan.
- No candidate semantic promotion.

The following remain NO after CP42 unless separate evidence proves them: `UFunction::Func` member name, native dispatch category, `NumParms`, `ParmsSize`, `ReturnValueOffset`, CPF bit names and FProperty layout.

## Execution

1. Download the immutable source and verify the Git blob.
2. Run `python3 -m py_compile` on the downloaded source.
3. In the already-open SilverPalaceClient IDA database use **File → Script file…** and execute exactly `/tmp/ufunction_d8_dispatch_target_trace_ida_cp42.py`.
4. The script writes `/tmp/SilverPalace_UFunction_D8_Dispatch_Trace_IDA_CP42_<timestamp>.txt`, prints the report and copies it with `/usr/bin/pbcopy`.

Do not run the script with system Python; it imports IDA modules. Compilation in Terminal only checks syntax and does not execute the probe.

## Status

**CP42 = PREPARED_NOT_RUN.** The source is committed and read back. The actual IDA trace must be reviewed before any interpretation or naming decision.
