# CP44 — inspect the remaining Reflection relationship exceptions

## Roadmap position

This is still **roadmap item 1: Reflection relationships**. CP43 did not close the item. CP44 is a bounded diagnostic over only the unresolved cases and must not start FField/FProperty layout work.

## CP43 facts already established

Run tag: `20261221_123047`.

- CP43 source/dependencies verified; Python compile and all CP43 self-tests passed.
- Existing core 11,733,532,672 bytes, slide `0x4D0000`; CP32 identity verified at 15,191,073 bytes / SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`.
- Canonical UClass headers: 8,542/8,542 valid; no header errors; UClass SuperStruct graph 0 cycles / 0 unresolved.
- UField-derived metaclass set: 59 class descriptors; 43,939 registry instances. All 43,939 headers validated.
- UField::Next +0x28: 20,224 edges, 23,715 NULL terminals, zero cycles, zero multiple-in-degree targets, zero invalid targets. 20,213 edges have same Outer; 11 different-Outer targets are the known `LuaOverridesClass` wrappers named `LUA_OVERRIDES_...`.
- UClass.Children +0x48: 2,255 non-NULL heads; all 2,255 traversals terminated at NULL, zero cycles, zero invalid heads, 22,422 unique members and no shared members. 22,411 members have Outer equal to the source UClass; 11 are the same Lua override wrappers.
- The remaining mismatch is 58 registry objects whose Outer points to a canonical UClass but which were not reached through any canonical UClass.Children chain. CP43 counted them but did not print their identities.
- CDO +0x110: across the canonical 8,542 UClasses, 8,535 targets satisfy all four checks (registry target, ClassPrivate==source UClass, `Default__` name prefix, same Outer as class, and Outer is Package); 7 CDO pointers are NULL. CP43 counted the seven but did not print their class names.
- ClassWithin +0xE0: all 8,542 targets resolve to canonical UClass rows. Kept supplementary; no member promotion is made here.
- Probe exit status 0; relationship status `REVIEW_REQUIRED`.
- Raw report: `archive/reports/probes/SilverPalace_Reflection_Relationship_Closure_CP43_20261221_123047.txt`, Git blob `1582e5f4890473fa983aa7f77e5d86c03fabbc76`.
- Sealed terminal log: `archive/reports/probes/SilverPalace_Reflection_Relationship_Closure_CP43_Terminal_20261221_123047.txt`, Git blob `7566674d1a3038ac6b94f235f13a3961499aa97b`.
- User-pasted result preserved separately as a normalized Chat Receipt (not byte-identical local output): `archive/reports/probes/SilverPalace_Reflection_Relationship_Closure_CP43_Chat_Receipt_20261221_123047.txt`, Git blob `bd70ce4bf35f17b7df408ca8b6cf00318ae6bacb`.
- Automatic archive reported success; report/terminal Git blob readbacks verified, root exactly `archive/` and `j.txt`, `j.txt` unchanged at blob `373cef88ca2876c342b2a778cafdeff4b2d68986`, recursive tree not truncated (413 entries at run).

## CP44 scope

CP44 reuses the same core, registry and CP32 dataset with the same validated identity gates. It does not repeat the broad graph as a new investigation; it emits exact details for the already-counted exceptions:

1. All 58 UField-derived objects with Outer=canonical UClass but absent from UClass.Children, including object name, concrete class, owner class name, Next target name/type/Outer.
2. Aggregate counts by concrete UField class and owning UClass.
3. All 7 canonical UClasses with NULL ClassDefaultObject pointer, including whether a `Default__<ClassName>` object exists in the registry and whether its ClassPrivate points back to the source class.
4. Verify that the 11 UClass.Children Outer mismatches are exactly the same 11 UField::Next different-Outer target objects and that each is a `LuaOverridesClass` named `LUA_OVERRIDES_<OwningClassName>`. Only this explicitly corroborated family is treated as an expected alias relation.
5. Keep the final status `REVIEW_REQUIRED` while any of the 58 missing UFields remain unexplained. Do not waive them by count or analogy.

## Immutable source

- CP44 source: `archive/source/tools/core_sdk_explorer/reflection_relationship_closure_exception_details_cp44.py`
- Immutable commit: `96319d364cfee7d271cbcf6ba89b512b48f498b6`
- Git blob: `6a8a49e988c968773c92ec3d12f96ba629e941dc`
- 32,639 bytes / 639 lines.
- Dependencies from the pinned CP43 source commit `d3d85fa56380252e09ad51ad268a9b2ffa697f4d`:
  - CP1 `core_address_space_probe.py`: `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`
  - CP3 `guobjectarray_discovery_probe.py`: `4bb17b8beb7ac35745a1a78aff1e6d4628077838`
  - CP10 `uobject_reflection_relationship_validation_probe.py`: `8aa08cdcd167ac89b8ffc23cc0d5203cf2a1db9f`
- The source is committed and read back. User-side compile, self-test and run are pending.

## Execution

Download the three dependencies at the CP43 immutable commit above and CP44 at its immutable commit. Verify blob IDs, run `python3 -m py_compile` on all four, then CP44 `--self-test`, then the CP44 probe. Automatically archive the raw report and complete terminal log under `archive/reports/probes/`, with byte-readback and repository-invariant checks.

No new core capture, registry/CP32 export, IDA operation, process attachment, live-memory read or game write is permitted.
