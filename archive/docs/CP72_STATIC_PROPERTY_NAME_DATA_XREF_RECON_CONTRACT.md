# CP72 property-name static data-xref reconciliation — input contract

Date: 2026-12-23
ROADMAP_ITEM=2_FField_FProperty
TASK=RECONCILE_STATIC_DATA_XREF_CELLS_FOR_PROPERTY_CLASS_NAME_STRINGS
MODE=STATIC_IDA_READ_ONLY
STATUS=CONSUMER_AND_MOCK_PREFLIGHT_COMPLETE_REAL_IDA_INTEGRATION_NOT_RUN

## 1. Objective

CP71 found that property-class name strings have two distinct usage paths:
- 25 code references inside one name-registry initialization function;
- 15 data references at static addresses, not assigned to a function by IDA.

CP72 is restricted to the 15 saved data-reference cells and their bounded surrounding data. It must determine whether they belong to one or more static descriptor/registration tables, without asserting this from proximity alone.

The non-code cells are the strongest remaining concrete candidates from CP71. No result may be labelled FFieldClass, registration, ConstructFn or allocation until the bytes, cell layout, references and call chain support it.

## 2. Exact actual input

- Report: `archive/reports/probes/SilverPalace_FFieldClass_Registration_Construction_CP71_20261223_051013.txt`
- Git blob: `56021954741f1dca725d3dd02f0f3f3be86b65ad`
- Bytes: 45,397 (receipt bytes and Git blob readback agree; the text decoder returns 45,395 Unicode characters because the em dash occupies three UTF-8 bytes).
- Report SHA/Blob was independently fetched and matched the receipt.
- CP71 actual result:
  - input binary file size 223,521,760 bytes; SHA-256 `978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b`;
  - imagebase `0x100000000`;
  - input identity matched.
- The FFieldClass ByteProperty runtime/core VA `0x10D6EBB50`, normalized candidate EA `0x10D21BB50`, was NOT verified in IDA:
  - `ida_segment.get_segm_by_ea(0x10D21BB50)` returned None;
  - no segment covered its first 0x20 bytes;
  - IDA returned 32 bytes of `FF`, not the CP51 saved descriptor bytes;
  - xref enumeration and the 0x80-byte observation window were skipped.
- Treat this as a failed mapping/anchor, not proof that the object is absent. CP72 must not reuse or manually adjust this address.

## 3. Exact saved data-xref input rows

All rows below were printed in CP71 as a `STRING_XREF` whose `function=NONE` and whose disassembly is `DCQ a<Name>`. The source EA is the storage cell that refers to the target C-string EA.

| Property string | String EA | Data-xref cell EA |
|---|---:|---:|
| BoolProperty | 0x10A2448CC | 0x10CAF4768 |
| ClassProperty | 0x10A4A04BE | 0x10CAF4A50 |
| DoubleProperty | 0x10A244914 | 0x10CAF4320 |
| DoubleProperty | 0x10A244914 | 0x10CAF4730 |
| EnumProperty | 0x10A244A5E | 0x10CAF4850 |
| FloatProperty | 0x10A2448D9 | 0x10B7F79B8 |
| FloatProperty | 0x10A2448D9 | 0x10B7F7E30 |
| FloatProperty | 0x10A2448D9 | 0x10CAF40E0 |
| FloatProperty | 0x10A2448D9 | 0x10CAF46C0 |
| Int64Property | 0x10A2449CA | 0x10CAF42E8 |
| Int64Property | 0x10A2449CA | 0x10CAF46F8 |
| IntProperty | 0x10A2448C0 | 0x10CAF4688 |
| IntProperty | 0x10A2448C0 | 0x10CAF5678 |
| NameProperty | 0x10A2448F6 | 0x10CAF47A8 |
| ObjectProperty | 0x10A2448E7 | 0x10CAF4A98 |

Expected saved-row count: 15; unique source cells: 15; unique string EAs: 9. There are two broad observed address groups (`0x10CAF...` and `0x10B7F...`), but these are only address clusters, not evidence that the rows belong to one structure.

The CP72 consumer must re-read every exact string and exact XrefsTo relationship from IDA and compare the expected source cells and target values. Any mismatch must be reported and must not be silently normalized.

## 4. CP71 name-registry function — separate, not a FFieldClass conclusion

- Candidate function: `0x101182B5C–0x10118438C`, name `HYP_NameRegistry_Init`, observed extent `0x1830`.
- CP71 found 25 code xrefs from property-name strings to this function.
- The first 180 decoded instructions show repeated direct `BL` calls to `0x10118438C`, IDA function `HYP_NameRegistry_FindOrAdd`, with string addresses such as ByteProperty, IntProperty, BoolProperty and the other property names; its returned 32-bit value is stored into an indexed integer array.
- CP71 body decode was deliberately capped at 180 instructions (incomplete); Hex-Rays pseudocode was capped at 8,000 characters (truncated). This is sufficient to classify the observed prefix as name-registry initialization, but not the complete function.
- The helper is contiguous at the caller's end: `0x10118438C–0x1011845BC`, size `0x230`.
- Treat `HYP_NameRegistry_Init` and `HYP_NameRegistry_FindOrAdd` as hypotheses, not confirmed Unreal API names. This path registers/finds names; it does not by itself prove FFieldClass construction/registration.
- CP71 source defect: the direct-callee aggregation loop was incorrectly nested beneath `if len(candidate_starts) > MAX_CANDIDATE_FUNCTIONS`. As a result, `DIRECT_CALLEE_INVENTORY count=0` is invalid in CP71 even though its body section explicitly prints the direct `BL` calls and target function boundaries. The source correction moves aggregation inside the candidate loop and adds a regression assertion. Do not rely on the CP71 aggregate count.

## 5. Consumer requirements

The CP72 consumer must:
1. assert the same executable size, SHA-256 and imagebase before any substantive inventory;
2. locate the 9 exact strings and verify the 15 exact data xref source cells;
3. print the segment name/range for every source cell;
4. read a bounded window around each source cell, clipped to its containing segment. Preserve exact raw bytes and qword values; report missing segment/bytes explicitly;
5. classify each qword as zero, exact string EA, exact function start, in-function address, mapped data, or unmapped; do not infer pointer semantics from integer-looking values;
6. group overlapping/nearby windows so shared bytes are not double-counted; keep address proximity distinct from proven common-table membership;
7. collect incoming xrefs to each data cell and to plausible pointer targets, with source EA, segment, function boundary and disassembly;
8. inspect any candidate code functions from these xrefs only after exact xref validation, using bounded full-body decoding and Hex-Rays where possible;
9. inspect the bounded complete body of `HYP_NameRegistry_FindOrAdd` and a sufficiently larger bounded portion of `HYP_NameRegistry_Init`, keeping their name-registry semantics distinct from property-class construction;
10. report whether a stable record stride/table base, function-pointer/constructor field, superclass link, or allocator size is actually observed. If not, leave it UNKNOWN;
11. avoid the invalid ByteProperty descriptor address from CP71; no arbitrary subtract-slide retries;
12. make zero IDB mutations and no core/SQLite/live-process/debugger/game-memory operation.

## 6. Preflight and acceptance

Before handoff, the exact source must pass:
- syntax check on Python 3.11;
- mock-IDAPython positive path for all 15 xref records and grouped data windows;
- mismatched/missing string and xref rejection;
- missing segment, partial window, failed byte read, qword classification and overlapping-window cases;
- function bounds, decode error, instruction cap and decompiler unavailable/error/truncation cases;
- exact input identity abort;
- report/receipt hash and archive readback tests.

The mock test is not real IDA integration. The actual run must produce a report from the existing static IDA database. Any table/constructor identification requires actual target-binary evidence.

No claim of `GETFIELDSIZE_IDENTIFIED=YES`, no claim of `FPropertyLayoutValidated=YES`, and no move to Stage 3/UFunction is allowed unless the independent Stage 2 size/layout evidence is complete.


## 7. CP71 actual IDA result and consumer defect reconciliation (2026-12-23)

The actual report was fetched from GitHub by the exact path and its Git blob matched the user-provided finalization receipt:
- `archive/reports/probes/SilverPalace_FFieldClass_Registration_Construction_CP71_20261223_051013.txt`
- Blob: `56021954741f1dca725d3dd02f0f3f3be86b65ad`
- Receipt: 45,397 bytes, report archived and verified, clipboard OK, IDB unmodified.

### Input identity passed
- Input exists at the opened SilverPalaceClient executable.
- File size 223,521,760 bytes.
- SHA-256 `978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b`.
- Imagebase `0x100000000`.
- All identity checks reported YES.

### The ByteProperty descriptor anchor failed in the actual IDB
The probe tried the CP51 runtime/core VA `0x10D6EBB50` minus the established core slide `0x4D0000`, yielding candidate IDA EA `0x10D21BB50`. Actual IDA result:
- `ANCHOR_SEGMENT=None`;
- `ANCHOR_SEGMENT_COVERS_DESCRIPTOR_0x20=NO`;
- `ANCHOR_READ_STATUS=OK`, but bytes were 32 bytes of `FF`;
- `ANCHOR_RAW_MATCH=NO`;
- descriptor xref enumeration and the 0x80-byte observation window were skipped.
This does not prove that the FFieldClass object is absent. It proves only that this static EA is not a verified descriptor address in the opened IDB. Do not retry by changing the slide or guessing another address. Any future mapping must be derived from an independently verified image/segment mapping or exact IDB xrefs.

### String xrefs identified two separate classes of use
- 26 matching property-related string objects found.
- 40 total xref rows.
- 25 code references converge on `HYP_NameRegistry_Init` at `0x101182B5C–0x10118438C`, size `0x1830`.
- The observed prefix repeatedly calls `HYP_NameRegistry_FindOrAdd` at `0x10118438C`, passing property name strings and storing 32-bit return values into a name-index array. This is a name-registry path, not evidence that FFieldClass objects are constructed or registered.
- Function decoding was capped at 180 instructions and pseudocode at 8,000 characters, both explicitly truncated/incomplete.
- The other 15 xrefs are data references; they are the CP72 input rows enumerated in Section 3 and are the next target for bounded raw-window and xref reconciliation.

### CP71 direct-callee aggregation defect
The actual CP71 report printed the direct `BL` call sites to `0x10118438C`, but `DIRECT_CALLEE_INVENTORY count=0`. Source review found the collection loop incorrectly nested underneath the condition that more than 32 candidate functions were present. This aggregate count is invalid; the explicit call-site rows remain valid.

The source and regression harness were corrected:
- Consumer source: `archive/source/tools/core_sdk_explorer/ffieldclass_registration_construction_trace_cp71.py`
  - commit `f1cc9d92e317db8ff6373c5cf23f217879b71c33`
  - blob `2a77d0f846b2fcdfcc5c52780f242316e38cc3cf`
- Test harness: `archive/source/tools/core_sdk_explorer/test_ffieldclass_registration_construction_trace_cp71.py`
  - commit `329ed81b84b3e91755a6272b19dd5d755fe20ecb`
  - blob `f1d7b1dadbe04aee70daaf10acfa6ae7452843bd`
- The regression assertion requires a direct callee to appear when the candidate count is below the cap. A combined final workflow is checking this corrected CP71 consumer and CP72 consumer before user handoff.

No GetFieldSize result, FFieldClass descriptor address, ConstructFn or allocation size was established by CP71. Stage 2 stays OPEN.


## 8. CP72 consumer and combined CP71/CP72 preflight complete (2026-12-23)

CP72 consumer:
- Path: `archive/source/tools/core_sdk_explorer/ffieldclass_data_xref_reconciliation_cp72.py`
- Blob: `34c4bdb204e6059fb678062f87a7a12fd5b27b71`

CP72 test harness:
- Path: `archive/source/tools/core_sdk_explorer/test_ffieldclass_data_xref_reconciliation_cp72.py`
- Blob: `e0c3b165d043c2af84905ecd8b6bf275947a57b3`

The consumer:
- revalidates the 9 exact property-name string EAs and all 15 expected `XrefsTo` source-cell relationships;
- records each source cell's segment and bounded local window, clips reads to segment boundaries, merges only overlapping windows from the same exact segment, and reports raw bytes/qwords;
- classifies each qword conservatively and captures outgoing `XrefsFrom` plus incoming `XrefsTo` at each exact source cell;
- inspects the full bounded function bodies and Hex-Rays output for CP71's two NameRegistry hypotheses, while keeping them separate from any FFieldClass claim;
- verifies input path size/SHA and imagebase before substantive analysis;
- makes no IDB mutation or live/core/SQLite/debugger/game-memory operation;
- generates a unique report and receipt, copies the report, and attempts verified GitHub archival with root/`j.txt` checks.

Combined final preflight:
- Actions run [51245841701](https://github.com/skirkzhdimenya-source/neznay/actions/runs/51245841701)
- Tested commit `265df9776e685e6d187408092919e46f8f222269`
- Python 3.11.18
- Compile CP71 source/test: PASS
- Compile CP72 source/test: PASS
- Corrected CP71 direct-callee aggregation regression test: PASS
- CP71 preflight: 6/6 test groups PASS
- CP72 preflight: 6/6 test groups PASS
- Workflow conclusion: SUCCESS.

Preflight summary:
- Path: `archive/reports/probes/SilverPalace_FFieldClass_Data_Xref_CP72_Preflight_20261223.txt`
- Blob: `7cf0787805c7718131c65d40adb26566429304d0`

**Real IDA integration remains NOT RUN.** The mock IDAPython APIs and mocked archive path are only syntax/consumer tests. The next actual run must still verify the 15 xrefs, their data segments/windows, qword contents, incoming/outgoing references and NameRegistry function boundaries in the existing SilverPalaceClient IDB. Do not assign descriptor-table, FFieldClass, ConstructFn or allocation semantics from proximity alone.

Keep `FIELDCLASS_REGISTRY_IDENTIFIED=NO`, `CONSTRUCTFN_IDENTIFIED=NO`, `ALLOCATION_SIZE_IDENTIFIED=NO`, `GETFIELDSIZE_IDENTIFIED=NO`, `FPropertyLayoutValidated=NO`, Stage 2 OPEN and Stage 3/UFunction BLOCKED.
