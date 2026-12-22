# Silver Palace FProperty reference-target member audit — CP61

Status: **INITIAL RUN FAILED — SOURCE BUG FIXED; RETEST READY**. The first user run passed source download, `py_compile`, and the original 13 self-tests, but the audit stopped with a `NameError` before producing any CP61 findings. The missing initializers have now been fixed in a new immutable source revision, and the runner is pinned to it with a 14-case self-test gate. No target mapping is claimed until the corrected run succeeds.

## Purpose

Use the already verified CP37 SQLite database to test the member-name interpretation of existing pointer-reference slots for object/class/interface/weak/soft/lazy and delegate property families. CP53 already established the raw qwords and most targets as exact UObject registry references, but deliberately retained neutral relation names. CP61 does not read core or process memory and does not change the source database.

The narrow new question is **SoftClassProperty +0x78**:
- CP53 observed 49/49 non-null values, 25 distinct raw addresses.
- CP53's expected registry-slot whitelist included SoftClassProperty +0x70 but not +0x78, so the latter remained in its opaque nonzero qword list.
- The pinned Unreal type declaration shows FSoftClassProperty inherits FSoftObjectProperty and adds a MetaClass field. CP61 therefore checks all 49 +0x78 candidate addresses against the target identities already available from CP37's registry-reference table and sdk_type export table.
- A mapping is considered resolved only when the exact target address is found and its object class is compatible with a UClass target family. Any unresolved or incompatible target is retained and reported; it is not guessed or ignored.

## Pinned upstream source

Commit: `57158df66100894d30bfab1ef1050c8ca62b4707`.

Header: `Engine/Source/Runtime/CoreUObject/Public/UObject/UnrealType.h`, Git blob `6390b9fba64668ba1123cc6667759b5e9a5ed885`.

The inspected declarations:
- `FObjectPropertyBase::PropertyClass` — line 2789.
- `FClassProperty::MetaClass` — line 3481.
- `FSoftClassProperty::MetaClass` — line 3566.
- `FInterfaceProperty::InterfaceClass` — line 3647.
- `FWeakObjectProperty`, `FLazyObjectProperty`, and `FSoftObjectProperty` inherit the object property base class/member — lines 3268, 3335, 3399.
- `FDelegateProperty::SignatureFunction` — line 6503.
- `FMulticastDelegateProperty::SignatureFunction` — line 6574; MulticastSparseDelegateProperty uses that family.

These source declarations supply candidate member labels. CP61 still checks every candidate against the actual CP37 stored address and its validated relation, rather than promoting names from source analogy alone.

## Existing CP37 slot populations to reconcile

| Field class | Slot | Candidate member | Rows | Non-null | Null |
|---|---:|---|---:|---:|---:|
| ObjectProperty | +0x70 | PropertyClass | 18,601 | 18,568 | 33 |
| ClassProperty | +0x70 | inherited PropertyClass | 746 | 746 | 0 |
| ClassProperty | +0x78 | MetaClass | 746 | 746 | 0 |
| SoftObjectProperty | +0x70 | PropertyClass | 433 | 433 | 0 |
| SoftClassProperty | +0x70 | inherited PropertyClass | 49 | 49 | 0 |
| WeakObjectProperty | +0x70 | PropertyClass | 793 | 793 | 0 |
| LazyObjectProperty | +0x70 | PropertyClass | 6 | 6 | 0 |
| InterfaceProperty | +0x70 | InterfaceClass | 124 | 124 | 0 |
| DelegateProperty | +0x70 | SignatureFunction | 244 | 244 | 0 |
| MulticastInlineDelegateProperty | +0x70 | SignatureFunction | 857 | 857 | 0 |
| MulticastSparseDelegateProperty | +0x70 | SignatureFunction | 40 | 40 | 0 |

CP61 independently reconciles the exact row/null counts and confirms that every non-null known slot still agrees with its typed CP37 `REGISTRY_TYPE_REFERENCE` row, including exact target address, validation status and allowed target class.

The new SoftClassProperty candidate slot:
- `+0x78` MetaClass: expected 49 rows, 49 non-null, 0 null.
- It has no CP53 typed registry relation yet. CP61 resolves its raw candidate address against the existing CP37 target index formed from all 59,518 registry-reference rows plus the 40,639 sdk_type records.
- Report includes number resolved, unresolved, unique targets, target class/name/origin distributions, and overlap with ClassProperty MetaClass targets.
- Target class must be one of Class, BlueprintGeneratedClass or WidgetBlueprintGeneratedClass. No registry match means unresolved; it is not a failure of CP37 database integrity by itself.

## Immutable CP61 artifacts

Corrected source:
- `archive/source/tools/core_sdk_explorer/fproperty_reference_target_semantic_audit_cp61.py`
- Commit: `8ee76171dc2a7b2d981d488d2ff41b572e8a8d2f`
- Git blob: `d7def513d865ad73597b38ecb448574038169029`

Corrected runner:
- `archive/source/tools/core_sdk_explorer/fproperty_reference_target_semantic_audit_cp61_runner.py`
- Commit: `0178c09fb5df8e1411a9a433c611d583129e2be3`
- Git blob: `1562cbb5a4aaff64dff62e63e24057da368d117d`

The first-run source and runner are retained in Git history: source commit `7ed832fd4c79705c75e323dbf08647a47a05a7dc` / blob `1649e1285dc156381f39e60c4f8c32256d888522`; runner commit `cad02427ca75fe0ea9d6960feaa22fe7a362b48e` / blob `fe30b533e968605032e72a425fe5583983f63c8e`.

Runner downloads the exact immutable CP61 source, checks its Git blob, runs `py_compile` and 13 self-test cases, and only then opens CP37. It checks CP37 file size/hash, schema manifest and all three table counts before querying. SQLite is opened as `mode=ro` with `PRAGMA query_only=ON`.

## Exact user command

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/0178c09fb5df8e1411a9a433c611d583129e2be3/archive/source/tools/core_sdk_explorer/fproperty_reference_target_semantic_audit_cp61_runner.py -o /tmp/sp_cp61_runner.py && python3 /tmp/sp_cp61_runner.py
```

The runner writes timestamped report and terminal log under `/tmp/`, then automatically archives report, terminal log and finalization receipt to `archive/reports/probes/` using the already-authenticated GitHub CLI session. It verifies Git blob IDs, byte-for-byte readback, root layout, unchanged `j.txt`, and a non-truncated recursive tree.

## Execution and interpretation limits

- **First execution (tag `20261222_062136_76118`):** source download verification passed; `py_compile` passed; all 13 original self-tests passed; the audit then exited 1 with `NameError: name 'target_unique_sets' is not defined` at the first target-set accumulation. Code review also found `unresolved_soft_samples` lacked initialization and would fail later. This is a script defect, not evidence of bad CP37 data. The audit report is only a 347-byte PRECHECK_FAILED diagnostic; no SoftClass +0x78 target conclusions were produced.
- The first run's complete terminal log is archived at `archive/reports/probes/SilverPalace_FProperty_Reference_Target_Semantic_CP61_Terminal_20261222_062136_76118.txt` (2,841 bytes, SHA-256 `dcf487f88d082da191b17d45f666e36276ced2b421eaf4d12579c5af6d15f4ba`, Git blob `99cc4943652ade25ffeb0877ae793851ccf7347a`). The diagnostic report is `archive/reports/probes/SilverPalace_FProperty_Reference_Target_Semantic_CP61_20261222_062136_76118.txt` (347 bytes, SHA-256 `1531aba67faca44485b6c3fcce711753bf5679c3d61ae56329cf945fa3fcfb6a`, Git blob `a882c3662963bed7207bf3d5c7e81950967fe077`). Finalization receipt: `archive/reports/probes/SilverPalace_FProperty_Reference_Target_Semantic_CP61_Finalization_20261222_062136_76118.txt` (Git blob `ef58cc07221c3cbf94e2a622ec84b5b626803d18`). All were readback-verified. Runner ended `SUCCESS_WITH_PROBE_FAILURE`; repository invariants passed (root exactly `archive/` + `j.txt`, unchanged `j.txt` blob `14e89f27bdb478bc3e0357b42366823d5b2cc785`, recursive tree not truncated).
- **Correction:** the new `new_audit_tracking()` factory initializes both `defaultdict(set)` and the unresolved-sample list before row traversal. A regression self-test validates both containers. The corrected runner pins source commit/blob and refuses to proceed unless `CP61_SELF_TEST_CASES=14` is explicitly reported.
- CP61 reads only the existing CP37 SQLite file. It does not open CP38, `~/sp.multikey.core`, a live process, IDA or game memory.
- It does not modify flags, databases, source metadata or game state.
- CP61 will establish the candidate target-slot mapping for the captured CP37 metadata; it will not by itself close the complete subclass payload/layout matrix.
- `FPropertyLayoutValidated=NO`; roadmap item 2 remains OPEN. UFunction/item 3 and IDA association remain blocked.


## Retest state

The corrected command above is ready to run. The expected scope remains CP37 SQLite only, read-only. A successful rerun must still be inspected for all known-slot reconciliations, every SoftClassProperty +0x78 row, target resolution/class distributions, and failures. Even a clean CP61 result does not close the overall FProperty layout gate: `FPropertyLayoutValidated=NO`, roadmap item 2 remains open, and UFunction/item 3 plus IDA association remain blocked.
