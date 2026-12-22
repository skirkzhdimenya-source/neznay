# Silver Palace FProperty reference-target member audit — CP61

Status: **PREPARED_NOT_RUN**. This is the next bounded action within roadmap item 2 (FField/FProperty). The source and runner are committed and read back from main. They have not yet been executed on the user's Mac. No result or target mapping is claimed yet.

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

Source:
- `archive/source/tools/core_sdk_explorer/fproperty_reference_target_semantic_audit_cp61.py`
- Commit: `7ed832fd4c79705c75e323dbf08647a47a05a7dc`
- Git blob: `1649e1285dc156381f39e60c4f8c32256d888522`

Runner:
- `archive/source/tools/core_sdk_explorer/fproperty_reference_target_semantic_audit_cp61_runner.py`
- Commit: `cad02427ca75fe0ea9d6960feaa22fe7a362b48e`
- Git blob: `fe30b533e968605032e72a425fe5583983f63c8e`

Runner downloads the exact immutable CP61 source, checks its Git blob, runs `py_compile` and 13 self-test cases, and only then opens CP37. It checks CP37 file size/hash, schema manifest and all three table counts before querying. SQLite is opened as `mode=ro` with `PRAGMA query_only=ON`.

## Exact user command

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/cad02427ca75fe0ea9d6960feaa22fe7a362b48e/archive/source/tools/core_sdk_explorer/fproperty_reference_target_semantic_audit_cp61_runner.py -o /tmp/sp_cp61_runner.py && python3 /tmp/sp_cp61_runner.py
```

The runner writes timestamped report and terminal log under `/tmp/`, then automatically archives report, terminal log and finalization receipt to `archive/reports/probes/` using the already-authenticated GitHub CLI session. It verifies Git blob IDs, byte-for-byte readback, root layout, unchanged `j.txt`, and a non-truncated recursive tree.

## Execution and interpretation limits

- **Prepared, not run:** local execution of `py_compile` / 13 self-tests could not be performed in the assistant's current network-isolated environment. The exact user runner will run both before opening SQLite. No compile/test pass is claimed yet.
- CP61 reads only the existing CP37 SQLite file. It does not open CP38, `~/sp.multikey.core`, a live process, IDA or game memory.
- It does not modify flags, databases, source metadata or game state.
- CP61 will establish the candidate target-slot mapping for the captured CP37 metadata; it will not by itself close the complete subclass payload/layout matrix.
- `FPropertyLayoutValidated=NO`; roadmap item 2 remains OPEN. UFunction/item 3 and IDA association remain blocked.
