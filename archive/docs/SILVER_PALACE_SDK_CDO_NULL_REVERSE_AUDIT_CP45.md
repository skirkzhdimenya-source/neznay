# Silver Palace Reflection CDO NULL reverse-target audit — CP45

**Current status: EXECUTED_WITH_REVIEW_REQUIRED (run `20261221_130113_33484`).** The archived report and matching terminal log exist; the report explicitly says `RELATIONSHIP_CLOSURE_STATUS=REVIEW_REQUIRED`. This is a completed diagnostic run, not a closed relationship gate. CP46 is a later bounded follow-up and must not retroactively change CP45's own result.

CP45 is a narrow follow-up to CP44. It reuses the already validated CP1/CP3/CP10 readers, the existing `~/sp.multikey.core`, the existing UObject Registry, and the pinned CP32 canonical SDK dataset. It does not create a new core, attach to the game, read live memory, write game memory, or access/change IDA.

## Question

CP44 found seven canonical UClass rows whose `ClassDefaultObject +0x110` pointer is NULL. Each source row already has an object name beginning `Default__`, but no second-level object named `Default__Default__<name>` with matching ClassPrivate was found.

CP45 checks the reverse direction: does any of the other canonical UClass objects point to one of these seven addresses through its own CDO pointer? For each inbound owner it verifies all of the following:

- the candidate object's ClassPrivate equals the inbound owner UClass;
- the candidate object name is exactly `Default__<owner name>`;
- candidate Outer equals the owner's Outer;
- the shared Outer resolves to a Package;
- exactly one canonical UClass points to the candidate.

A one-to-one reciprocal match would establish that the NULL-CDO object is itself another class's CDO, explaining why no recursively nested CDO is expected. Any zero, multiple, or non-reciprocal inbound matches remain exceptions and are not waived.

The report repeats the CP44 relationship checks and retains the 58 owner-matching ScriptStruct objects absent from UClass.Children. Those 58 are **not** waived by CP45.

## Immutable source

- Source: `archive/source/tools/core_sdk_explorer/reflection_relationship_closure_cdo_reverse_audit_cp45.py`
- Immutable commit: `4699129c3d058e713fe11443b4b4f036a20f7c7e`
- Git blob: `723a1d6d89144b5a6a89802a813195619c75aa46`
- Dependencies CP1/CP3/CP10 are pinned to immutable commit `d3d85fa56380252e09ad51ad268a9b2ffa697f4d`:
  - CP1 blob `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`
  - CP3 blob `4bb17b8beb7ac35745a1a78aff1e6d4628077838`
  - CP10 blob `8aa08cdcd167ac89b8ffc23cc0d5203cf2a1db9f`

## Run contract

Download the four exact source files from their immutable GitHub commit URLs, verify each Git blob, run `python3 -m py_compile`, then run `--self-test` and the probe with `~/sp.multikey.core`. Use the Terminal wrapper to archive the report and sealed terminal log under `archive/reports/probes/`, verify byte-for-byte GitHub readback, and check root layout, unchanged `j.txt`, and a non-truncated recursive tree.

Expected report: `/tmp/SilverPalace_Reflection_Relationship_Exceptions_CP45_<tag>.txt`.

No roadmap item 2 work begins until item 1's remaining relationship exceptions are resolved or supported by exact evidence.
