# Silver Palace FProperty residual class matrix after CP68

Date: 2026-12-22  
Status: **STATIC RECONCILIATION COMPLETE; STAGE 2 OPEN**  
Scope: existing committed CP53 report and CP50–CP68 worklogs/guides only. No CP37/CP38 database was opened in this assistant runtime; no core, live process, IDA database or game state was accessed. No probe was built or run and no user command is authorized by this note.

## Why this matrix exists

CP68's next-step instruction was a class-by-class inventory of (1) subclass members already covered by captured evidence, (2) conditional/source-only candidates, and (3) remaining opaque qwords. This note performs that reconciliation so the next step does not repeat closed investigations or promote raw values merely because they look pointer-shaped.

Primary baseline: [CP53 residual report](../reports/probes/SilverPalace_FField_Residual_Coverage_CP53_20261221_175803_41668.txt). Supporting records: CP50–CP67 guides and the Core SDK Explorer worklog.

## Common FField / FProperty header status

| Captured offset | Current interpretation | Evidence and boundary |
|---|---|---|
| FField +0x00 | vtable pointer | Preserved by CP37/CP38; CP69's possible size-method use is deferred. |
| FField +0x08 | FFieldClass pointer | Part of the validated header model. |
| FField +0x10 | Owner / tagged FFieldVariant | Not FName. CP66's earlier +0x10 mistake was corrected. |
| FField +0x18 | Next | Part of the validated chain model. |
| FField +0x20 | FName two-word value | CP66 matched saved name pairs against raw headers for 143,058/143,058 fields. |
| FField +0x28 | raw field flags | Retained independently of FProperty's +0x38 property flags candidate. |
| FProperty +0x30 | positive ElementSize-like scalar | CP58 reconciled 143,058/143,058 values against saved CP37/CP38 data. Map/Set payload work and BoolProperty checks are consistent with this role; universal member-name promotion was not made. |
| FProperty +0x34 | zero in all 143,058 rows | The candidate mapping to ArrayDim is falsified. The actual meaning remains unknown; do not call it padding. |
| FProperty +0x38 | 64-bit EPropertyFlags-compatible mask | CP59 checked the complete saved population against the pinned one-hot mask. Keep the ReferenceParm contract exceptions visible; do not claim the game's fork is byte-identical to the public header. |
| FProperty +0x40 | zero in all 143,058 rows | The candidate mapping to RepIndex is falsified, including duplicate-zero conflicts among replicated properties. Actual meaning remains unknown; do not call it padding. |
| FProperty +0x44 | Offset_Internal candidate | CP64 reproduced owner-bound arithmetic (12,845 PASS; one PropertyCollector synthetic-owner exception; 19,880 NO_SIZE). This supports the candidate but does not independently prove the physical member spelling. |
| FProperty +0x48/+0x50/+0x58/+0x60 | four property-link relation slots | CP53 validates typed FField targets and owner/super-struct lineage. Keep individual C++ member names neutral unless separately established. |
| FProperty +0x68 | FName RepNotifyFunc | **CONFIRMED_IN_CAPTURED_BUILD** after CP67: 80/80 flagged fields map by exact two-word FName to one UFunction whose Outer is the canonical field owner. CP66 independently found 80 nonzero values exactly aligned with CPF_RepNotify and zero mismatches across 143,058 fields. The second FName word remains semantically uninterpreted. |

## Subclass payload matrix

| Property class / family | Captured slot(s) | Reconciled interpretation | Status |
|---|---|---|---|
| ArrayProperty | +0x78 | 7,033 nested-FField child relations | Captured child relation validated; generic member spelling not promoted here. |
| BoolProperty | +0x70 | First four bytes decode as FieldSize, ByteOffset, ByteMask, FieldMask candidates | CP65: 20,672/20,672 canonical+nested rows satisfy the pinned behavioral model; FieldSize=ElementSize, ByteOffset=0, no mask overlaps. Names and physical member offset remain SUPPORTED_NOT_PROMOTED. |
| ByteProperty | +0x70 | UEnum reference candidate | CP50/CP52 row identity: canonical 1,614 non-null UEnum targets + 454 NULL; nested 45 non-null UEnum targets + 94 NULL. CP68 keeps the member label Enum as SUPPORTED_CANDIDATE_ONLY because the pinned public header is not the exact shipping source. |
| EnumProperty | +0x70 / +0x78 | UnderlyingType child FField / UEnum reference | CP51 confirms all 5,263 underlying-property children and their exact parent Owner; CP50/CP52 validate enum identities and preserve NULLs. Do not conflate these with the separate +0x80/+0x88 opaque words. |
| MapProperty | +0x70 / +0x78; +0x80..+0x94 | KeyProp / ValueProp child relations and embedded SetLayout/SparseArrayLayout values | CP54/CP55 validate the relations and arithmetic. Map known tail reaches +0x98 exclusive. This class's former +0x80/+0x88 opaque entries are no longer open. |
| SetProperty | +0x70; +0x78..+0x88 | ElementProp child plus hash/sparse-array layout values | CP54 validates all 336 instances; CP55 validates the embedded sparse-layout tail. Former +0x78/+0x80/+0x88 opaque entries are no longer open. |
| ObjectProperty family | +0x70 | PropertyClass / InterfaceClass / SignatureFunction according to concrete subclass | CP61 reconciles 22,606 non-null known references across Object, Class, SoftObject, SoftClass, WeakObject, LazyObject, Interface, Delegate and MulticastDelegate groups. The 33 ObjectProperty NULLs are preserved. |
| ClassProperty | +0x78 | MetaClass | CP61 reconciles all 746 targets. |
| SoftClassProperty | +0x78 | MetaClass candidate | CP61 resolves 49/49 exact targets to Class; the former CP53 opaque slot is now identity-resolved. |
| OptionalProperty | +0x70 | ValueProperty child FField | CP62 validates all 35 parent/child relations. |
| FieldPathProperty | +0x70 | FFieldClass-like descriptor (Field, Property, ArrayProperty) | CP57 validates all 12 source rows and three unique descriptors. PropertyClass remains a candidate member name, not a promoted exact-build declaration. |
| StructProperty | +0x70 | UScriptStruct reference candidate | CP53 contains 30,440 exact UScriptStruct targets; CP68 cross-checks the declaration in pinned UnrealType.h. Keep the member label Struct as SUPPORTED_CANDIDATE_ONLY pending exact-build source/constructor evidence. |

## Remaining opaque nonzero tail qwords

These are the CP53 rows that still need their own identity/role analysis after removing slots resolved by later CP54–CP67 work. Counts are the original CP53 nonzero-row / unique-raw-value counts. They are **not** asserted to be in-object members, pointers, or function pointers.

| Class | Slot | Rows / unique values | Current state |
|---|---:|---:|---|
| BoolProperty | +0x78 | 118 / 118 | Opaque raw qword |
| BoolProperty | +0x80 | 117 / 117 | Opaque raw qword |
| ByteProperty | +0x78 | 71 / 71 | Opaque raw qword |
| ByteProperty | +0x80 | 49 / 49 | Opaque raw qword |
| EnumProperty | +0x80 | 28 / 28 | Opaque raw qword |
| EnumProperty | +0x88 | 27 / 27 | Opaque raw qword |
| FloatProperty | +0x70 | 84 / 84 | Opaque raw qword; sample values resemble image addresses, but no code-pointer claim is made |
| FloatProperty | +0x78 | 81 / 81 | Opaque raw qword; same boundary |
| IntProperty | +0x70 | 23 / 23 | Opaque raw qword |
| IntProperty | +0x78 | 24 / 24 | Opaque raw qword |
| NameProperty | +0x70 | 1 / 1 | Opaque raw qword |
| NameProperty | +0x78 | 1 / 1 | Opaque raw qword |
| ObjectProperty | +0x78 | 5 / 5 | Opaque raw qword |
| ObjectProperty | +0x80 | 3 / 3 | Opaque raw qword |
| StructProperty | +0x78 | 134 / 134 | Opaque raw qword |
| StructProperty | +0x80 | 125 / 125 | Opaque raw qword |
| TextProperty | +0x70 | 17 / 17 | Opaque raw qword |
| TextProperty | +0x78 | 16 / 16 | Opaque raw qword |

Notably removed from the former CP53 residual list: all +0x68 rows after CP66/CP67; Map/Set tails after CP54/CP55; SoftClassProperty +0x78 after CP61; and the FieldPathProperty +0x70 descriptor interpretation after CP57 (still a member-name candidate, not an exact-build promotion).

## Two separate consistency exceptions

1. **CPF_ReferenceParm companions:** CP60 identifies 119 rows that are ArrayProperty locals/temporaries and therefore are not ordinary function-parameter rows. The remaining 22 are Parm=1, ConstParm=1, ReferenceParm=1, OutParm=0 across 22 owner functions; the Net/RPC source path is a strong match, but row-level FUNC_Net has not been validated. Do not rewrite or suppress flags. This is not permission to start Stage 3 while Stage 2 is open.
2. **StructProperty extent:** CP53 retains ST_WaterfallSettings_Material_Sewage with target child extent / PropertiesSize 200 versus ElementSize candidate 208. This exception remains explicit; do not normalize it away.

PropertyCollector is a different known exception: its 30 synthetic/transient FFields form a valid NULL-terminated chain although PropertiesSize=1 and maximum candidate end is 96. CP56's marker-struct fingerprint and CP64's owner audit preserve this as a deliberate synthetic-owner exception, not a corrupt chain.

## Next bounded step (not a probe handoff)

The next work should be a read-only CP37/CP38 **opaque-tail identity reconciliation**, limited to the exact class/slot matrix above. For each distinct stored value, classify only against already validated identities available in the databases (canonical FField, nested FField, FFieldClass descriptor, UObject registry/export type); preserve NULL, unresolved and duplicate-target cases. Do not infer a semantic member name from a match alone. Start with BoolProperty, ByteProperty and EnumProperty tails, then the remaining numeric/name/object/struct/text entries. No core rescan is justified by this matrix.

Before any Terminal handoff, the exact production CLI, schema-matched SQLite fixtures and negative cases, fake-gh archive tests, and all other gates in repository Rule 11 must pass. No probe command is supplied by this note.

**CP69 remains deferred.** Revisit the GetFieldSize/vtable route only if this bounded identity reconciliation leaves a concrete question that cannot be answered because the allocation boundary is unknown. The source/ABI declaration-order check alone does not justify running it.

## Stage-2 status

FPropertyLayoutValidated=NO; roadmap item 2 remains OPEN. Stage 3/UFunction, FunctionFlags/ParmsSize interpretation, and IDA association remain blocked. This matrix narrows the residual set; it does not claim that Stage 2 is closed.
