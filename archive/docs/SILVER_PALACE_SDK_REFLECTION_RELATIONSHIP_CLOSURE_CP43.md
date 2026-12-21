# CP43 — Population-wide Reflection Relationship Closure

## Purpose

This is the next operation inside roadmap item 1: close the remaining UObject-level reflection relationships using the existing 1.0.0.31 core and already archived datasets. It is not an IDA probe and does not begin roadmap item 2.

## Scope

1. Load the canonical CP32 type set (40,639 types; 8,542 canonical UClass rows) and the existing 375,561-object registry.
2. Build the UClass inheritance map and identify the UField base class named `Field`. Determine UField-derived class descriptors by following the captured `SuperStruct` links, not by class-name suffix heuristics.
3. Identify every registry object whose ClassPrivate points to a UField-derived class descriptor. Read its `UField::Next` candidate at `+0x28`, validate its UObject header against the existing registry, resolve target types, build the population graph, count roots/in-degree/cycles and classify Outer relations.
4. For every canonical UClass, read its `Children` head candidate at `+0x48` and traverse the complete list through the observed UField `+0x28` links. Count termination, cycles, owner/Outer consistency, shared members and UField objects whose Outer is a UClass but which are absent from its Children list.
5. Recheck each canonical UClass `ClassDefaultObject` candidate at `+0x110`: ClassPrivate, Default__ name, Outer equality, Package Outer, null/non-registry targets and shared target pointers. Emit every exception with source and target identity.
6. Recheck `ClassWithin` candidate `+0xE0` as a supplementary distribution and preserve all non-UClass/non-registry examples.

The script separately identifies `UField::Next +0x28` and the already validated `FField::Next +0x18`. They are different relationships.

## Pinned inputs

- Core: `~/sp.multikey.core`, 11,733,532,672 bytes, opened read-only.
- UObject Registry: `/tmp/SilverPalace_UObject_Registry_20261220.jsonl.gz`, pinned inside the existing CP10 loader to 61,276,873 bytes and SHA-256 `ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672`.
- Canonical SDK CP32: preferred existing path `/tmp/SilverPalace_CP41_20261221_120103/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz`; fallback `/tmp/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz`; 15,191,073 bytes, SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`.
- No new core capture, registry export or CP32 export is performed.

## Immutable source and dependencies

Prepared in commit `d3d85fa56380252e09ad51ad268a9b2ffa697f4d):

- CP43 source `archive/source/tools/core_sdk_explorer/reflection_relationship_closure_cp43.py`, Git blob `42effebc3a36ffe1324b6bd88bbee853998082e8`, 28,030 bytes.
- CP1 reader `core_address_space_probe.py`, blob `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`.
- CP3 helper `guobjectarray_discovery_probe.py`, blob `4bb17b8beb7ac35745a1a78aff1e6d4628077838`.
- CP10 registry/relationship loader `uobject_reflection_relationship_validation_probe.py`, blob `8aa08cdcd167ac89b8ffc23cc0d5203cf2a1db9f`.

The CP43 source compiled in the authoring environment. Its user-side compile, self-test and actual core run remain pending.

## Acceptance

The report must distinguish successful reading from relationship validation. It preserves all read/header/registry failures and does not silently normalize exceptions.

- Every canonical UClass header must match CP32's raw 0x60-byte header and the registry's raw 0x28-byte prefix; InternalIndex, ClassPrivate and FUObjectItem reciprocity must pass.
- UField-derived classes must be supported by the actual CP32 SuperStruct chain from `Field`.
- Every UField-derived object header must match the registry prefix; every `+0x28` target must be classified; the full graph must be checked for cycles and unresolved targets.
- Every non-null UClass Children list must be traversed to its actual terminator, with every member and Outer mismatch retained.
- Every CDO exception must be listed individually. Null pointers are counted separately from non-registry and semantic mismatches.
- ClassWithin anomalies are supplementary evidence and must not be silently dropped.
- `RELATIONSHIP_CLOSURE_STATUS=COMPLETE` is permitted only when no unresolved structural errors remain. Otherwise report `REVIEW_REQUIRED` and use the exact exception rows to plan the smallest closure follow-up.

## Run procedure

Download CP1, CP3, CP10 and CP43 from the immutable commit above; verify the exact Git blob IDs; run `python3 -m py_compile` on all four; run CP43 `--self-test`; then run CP43 against the existing core and the two pinned datasets.

Expected report: `/tmp/SilverPalace_Reflection_Relationship_Closure_CP43_<tag>.txt`.

No IDA access, IDB modification, process attachment, live-memory read, game write or new core capture is part of this stage.
