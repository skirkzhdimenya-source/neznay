# Silver Palace UFunction +0xD8 data-reference trace — CP85

## Purpose

CP42 found exactly two incoming data references to the dominant CP41 +0xD8 target, IDA EA `0x1013EFAE8`:

- `0x10129D108` in `__text`
- `0x1013EF350` in `__text`

CP85 resolves each source address to its containing IDA function and records bounded local disassembly, operand details, outgoing xrefs, the containing function's disassembly and available Hex-Rays pseudocode. This is a narrow static follow-up to CP42, not a population scan or general function survey.

The source addresses are the xref-producing instruction addresses reported by CP42's `idautils.DataRefsTo(0x1013EFAE8)`. The word “cell” in the historical CP42 worklog should not be read as proof that either address is a standalone data object; CP85 reports the actual instruction and surrounding code so its role can be determined.

## Pinned source

- Path: `archive/source/tools/core_sdk_explorer/ufunction_d8_dataref_trace_ida_cp85.py`
- Immutable source commit: `0e81e21e99fd47af8b3f21f4da9d9ea81e37332c`
- Git blob: `0cbf03cfdf075e7dcbf4fcffe1c3441f0b1ce1b1`
- Source readback from `main`: exact.
- Self-contained; imports only Python standard library and IDAPython modules available in the active IDA session.

## Identity gate

CP85 stops if the active IDA database does not match the previously verified SilverPalaceClient executable:

- Image base: `0x100000000`
- Input size: 223,521,760 bytes
- SHA-256: `978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b`
- Mach-O LC_UUID: `149022EB5FDB350F8818F8AB7AE9DAA0`

It also requires `0x1013EFAE8` to remain an exact IDA function start. The actual incoming data-reference set is printed and compared with the two CP42 source addresses. If the set or containing-function resolution differs, CP85 reports REVIEW_REQUIRED instead of silently assuming the old layout.

## Bounded inspection

For each of the two expected source addresses, CP85 records:

1. Segment, containing function start/end/name and whether the source is the function entry.
2. Up to 22 preceding and 18 following instructions, with the exact source instruction marked.
3. Operand types/text/values and outgoing code/data xrefs from that instruction.
4. The containing function's complete disassembly when it has at most 240 instructions; otherwise only the first 80 and last 40 are emitted, while the local xref window remains complete.
5. Hex-Rays pseudocode up to 18,000 characters, when available.
6. Direct callee summary and indirect call-site addresses within the containing function.

The report does not infer a field/member name, receiver type or dispatch category from an address shape. It must be interpreted using the exact address-materialization sequence, containing function and pseudocode.

## Read-only / mutation boundary

- Existing IDA database only; exact executable identity gate.
- No core read, process attach, live-memory read, debugger, Frida or game write.
- No IDB rename, comment, patch, type-info or structure change.
- No global displacement scan, sidecar download or population rerun.
- `UFunction::Func` member name, native/exec-thunk classification, Blueprint VM/Lua classification and ReturnValueOffset validation remain unpromoted by CP85.

## Execution

1. Download the immutable source from the commit above.
2. Verify its Git blob with `git hash-object` and run `python3 -m py_compile` on that exact downloaded file.
3. In the already-open SilverPalaceClient IDA database use **File → Script file…** and execute the downloaded CP85 script. Do not run it with system Python; it imports IDAPython modules.
4. The script writes the report directly under:
   `~/SilverPalace_Core_SDK_Archive/archive/reports/ida/`
   It uses exclusive file creation and does not overwrite an existing report. It also copies the report text to the macOS clipboard.
5. Require `REPORT_SAVED=YES`, preserve the printed report path, byte count and SHA-256, and return the complete report for review and exact GitHub archival.

## Status

**CP85 = PREPARED_NOT_RUN.** The immutable source is committed and read back. No result is claimed until it has been run in the user's existing IDA database and its actual report has been reviewed.
