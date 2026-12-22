# Silver Palace generated AnimBlueprint struct relationship audit — CP46

**Current status: COMPLETE — `RELATIONSHIP_CLOSURE_STATUS=COMPLETE` (run `20261221_131902_39589`).** The report and matching terminal log are preserved; the terminal records compile, self-test and probe exit success.

## Why CP46 exists

CP44/CP45 identified 58 ScriptStruct UObject records whose Outer is a canonical AnimBlueprintGeneratedClass, but which do not appear in any canonical UClass.Children traversal:

- 34 AnimBlueprintGeneratedConstantData;
- 24 AnimBlueprintGeneratedMutableData;
- 34 owning AnimBlueprintGeneratedClass objects;
- every one has UField::Next +0x28 = NULL.

The owner count is **34**. An earlier prose summary said 33; recounting the 58 individual rows in the archived CP45 report establishes 34, and CP46 pins the expected population (58, 34, 34, 24).

The names match the fixed generated-struct names documented by Epic for UAnimBlueprintGeneratedClass. The expected build-specific relationships are tested independently rather than inferred from the names:

1. Each AnimBlueprintGeneratedConstantData should be pointed to by one aligned qword inside its owning AnimBlueprintGeneratedClass UClass object. CP46 discovers the offset from all 34 owners; it does not preselect or hardcode the member offset. It then reads that qword slot from all 8,542 canonical UClass objects to detect wrong-owner collisions.
2. Each AnimBlueprintGeneratedMutableData should be the exact target of one CP37-validated StructProperty registry reference at property slot +0x70, whose canonical FField owner is that same generated class.
3. Both relationships require target identity, CP32 metadata identity, owner name/address, and UObject Outer reciprocity.

Epic documentation provides context, not Silver Palace-specific proof:
- UAnimBlueprintGeneratedClass API: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Engine/Animation/UAnimBlueprintGeneratedClass?application_version=5.5
- UAnimBlueprintGeneratedStruct: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Engine/UAnimBlueprintGeneratedStruct?application_version=5.5
- UClass API, including SparseClassDataStruct: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/UClass?application_version=5.5

## Immutable source and dependencies

- CP46 source: archive/source/tools/core_sdk_explorer/reflection_relationship_generated_struct_reference_audit_cp46.py
- Final immutable CP46 source commit: 857c14fc40bf99c749820400044f1af83e980d09
- CP46 source Git blob: c4933c850e85123b53c61cd085e17662d0716b9c
- Dependencies pinned to immutable commit d3d85fa56380252e09ad51ad268a9b2ffa697f4d:
  - CP1 core_address_space_probe.py: f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147
  - CP3 guobjectarray_discovery_probe.py: 4bb17b8beb7ac35745a1a78aff1e6d4628077838
  - CP10 uobject_reflection_relationship_validation_probe.py: 8aa08cdcd167ac89b8ffc23cc0d5203cf2a1db9f

## Pinned inputs

- Existing core: ~/sp.multikey.core, expected 11,733,532,672 bytes; slide must resolve to 0x4D0000.
- CP32 canonical SDK gzip: 15,191,073 bytes; SHA-256 a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478.
- Existing CP37 read-only SQLite database:
  - ~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite
  - 998,715,392 bytes
  - SHA-256 20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0
  - expected rows: 40,639 sdk_type; 132,274 sdk_field; 234,149 sdk_property_ref.
- CP37 DB contains the type-checked property-reference evidence already validated against CP19/CP32. CP46 opens it with SQLite read-only URI and PRAGMA query_only=ON; its SHA, byte length, manifest, row counts and quick_check are mandatory gates.

## Object-size boundary

CP46 reads the Class UClass's existing +0x58 size candidate from CP37 and compares it with the raw core value at the same address. That validated candidate bounds the qword scan inside the inherited UClass object portion. CP46 scans aligned qwords only within that bound; it does not scan arbitrary neighboring allocator memory and does not infer a member offset in advance. The discovered slot is reported as an offset candidate, not renamed to SparseClassDataStruct solely from the scan.

## Acceptance

The report can set GENERATED_STRUCT_RELATIONSHIP_CLOSURE=1 only if all of these are true:

- exactly 58 target objects / 34 owners / 34 ConstantData / 24 MutableData, with exactly one ConstantData per owner and no more than one MutableData per owner;
- all targets match exact CP32 sdk_type rows as ScriptStruct / USCRIPTSTRUCT;
- all 34 ConstantData targets have one unique pointer hit in their own owner at the same common offset; the same offset has no wrong-owner match across all 8,542 canonical UClasses;
- all 24 MutableData targets have exactly one own-owner StructProperty +0x70 reference, target identity is exact and exported, and all 24 source FField addresses are unique;
- every generated struct's Outer equals its own canonical AnimBlueprintGeneratedClass;
- all earlier CP43/CP44/CP45 relationship gates still pass, including the seven reverse CDO relationships and exact 11-object Lua override set equality.

Any mismatch leaves RELATIONSHIP_CLOSURE_STATUS=REVIEW_REQUIRED. No exception is silently dropped.

## Scope

Offline only: existing core read-only mmap, pinned CP32, existing CP37 SQLite read-only. No new capture, process attachment, live-memory read, game write, IDA read or IDB modification. FProperty member names/flags remain unpromoted; CP46 is only the minimum follow-up needed to close the outstanding Reflection relationship exception set.

Expected report: /tmp/SilverPalace_Reflection_Relationship_Exceptions_CP46_<tag>.txt.

The Terminal launcher must download all four exact source files from immutable commits, verify Git blob IDs, run python3 -m py_compile, run CP46 --self-test, execute the probe, automatically archive the exact report and sealed terminal log under archive/reports/probes/, byte-verify readback, and check root layout / unchanged j.txt / recursive tree truncated=false.
