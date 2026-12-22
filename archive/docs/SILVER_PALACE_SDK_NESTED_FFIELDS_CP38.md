# Silver Palace SDK Nested FField Materialization — CP38

**Current status: CP38 COMPLETE.** The matching report records `EXTENSION_PAYLOAD_STATUS=COMPLETE`, `AUDIT_STATUS=COMPLETE`, and `PROBE_EXIT_STATUS=0`; the corresponding terminal log records successful compile, self-test, database check and report acceptance. The JSONL export, report and terminal log are preserved in GitHub. The SQLite database itself remains local.

## Purpose

CP38 materializes the nested FField objects whose addresses were already identified and validated by CP19 and carried forward as `NESTED_FFIELD_CHILD` references by CP37.

This is a targeted dereference operation. It does not enumerate ChildProperties chains again or scan the FField address space.

## Pinned inputs

CP38 refuses any input that does not match these exact bytes:

- CP32 canonical SDK: `/tmp/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz`
  - 15,191,073 bytes
  - SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`
- CP37 property-reference sidecar: `/tmp/SilverPalace_SDK_Property_References_CP37_20261221_093301.jsonl.gz`
  - 6,157,162 bytes
  - SHA-256 `9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673`
- Existing UObject registry: `/tmp/SilverPalace_UObject_Registry_20261220.jsonl.gz`
  - 61,276,873 bytes
  - SHA-256 `ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672`
- Existing core: `~/sp.multikey.core`, expected size 11,733,532,672 bytes. Reused read-only; no new capture.

CP37 supplies exactly 10,784 nested parent/slot relationships across ArrayProperty, MapProperty, SetProperty and OptionalProperty.

## Materialization process

For each distinct target address in the CP37 nested-reference rows, CP38:
1. Confirms the source field and candidate pointer against the CP32 metadata.
2. Reuses `CP19.candidate_field` and `CP15.read_field` to validate the FField header, vtable, FFieldClass descriptor, FName and pointer provenance.
3. Requires Owner tag 0 and the normalized Owner pointer to equal the exact parent FField address.
4. Reads the target's 0x60-byte extension when available and preserves all raw pointer slots, scalar candidates and raw bytes.
5. Resolves any child field-class-specific registry slots to UObject stubs when present.
6. Records additional nested-child pointers found inside the just-materialized fields as candidates for a later recursive expansion, without following them in CP38.

### Deduplication rule

10,784 is the number of parent/slot references, not an assumed unique-address count. CP19 validated each parent Owner relation but did not publish a unique target-address census. CP38 groups by target address, permits one address to be referenced from multiple slots of the same parent, rejects reuse across different parents, and emits:
- one `sdk_nested_ffield` object per unique target address;
- one `sdk_nested_ffield_relation` row per parent/slot reference.

Thus unique object count is measured, not guessed.

### Name checks

The CP19 name checks are reproduced exactly:
- ArrayProperty +0x78: 7,033 exact parent-name matches.
- SetProperty +0x70: 336 exact matches.
- OptionalProperty +0x70: 35 exact matches.
- MapProperty +0x70: 1,683 `_Key` suffix matches.
- MapProperty +0x78: 7 `_Value` suffix matches.

Map suffix mismatches are preserved as observed and do not cause the field identity itself to be discarded. The aggregate counters must still match CP19.

A nested field whose 0x30-byte identity/header validates is retained even if its optional 0x60-byte extension read fails. Such a row explicitly records the extension read status and contributes to `EXTENSION_PAYLOAD_STATUS=PARTIAL`; it is not misreported as a missing FField identity.

## Outputs

CP38 produces:
- A compressed JSONL sidecar with one manifest, deduplicated `sdk_nested_ffield` records and all `sdk_nested_ffield_relation` rows.
- A SQLite database with `sdk_nested_ffield` and `sdk_nested_ffield_relation` tables and indexes by name, class, parent and target.
- A report with exact reference/unique counts, field-class histogram, name-match gates, extension completeness, read counters, and SQLite integrity.

All outputs are separate from CP32 and CP37. The SQLite database remains local and reproducible.

## Source and dependencies

- CP38 source: `archive/source/tools/core_sdk_explorer/reflection_catalog_nested_ffield_materialization_cp38.py`
- CP38 implementation commit: `7a41bba75de96e44d00c761c18c1d6bcdac44f33`
- CP38 Git blob: `6ca5d772c1c5d83c711e05947a5b329842228098`

The following helper sources are pinned to immutable dependency revision `042a1095a7868a31bf49ca9e11f3f27646203dfc`:

| Source | Git blob |
|---|---|
| `core_address_space_probe.py` | `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147` |
| `guobjectarray_discovery_probe.py` | `4bb17b8beb7ac35745a1a78aff1e6d4628077838` |
| `uobject_reflection_relationship_validation_probe.py` | `8aa08cdcd167ac89b8ffc23cc0d5203cf2a1db9f` |
| `ustruct_childproperties_validation_probe.py` | `2baaf1dc62175827f23c89dff91f288f6d42b409` |
| `ffield_full_chain_validation_probe.py` | `a7d8212da067a503290b2f38f96cb7b2656da1ae` |
| `ffield_property_layout_candidate_validation_probe.py` | `b9a1fe2df393d12190e90522a1e9226dc0aebb86` |
| `ffield_property_semantic_relation_validation_probe.py` | `023c27669ffa2b44ee6883eddec4ed2cccfd5734` |

## Acceptance gates

Before the run:
- all eight source files must be downloaded from their pinned commits and match the listed Git blob IDs;
- every source must pass `python3 -m py_compile`;
- CP38's 14 self-tests must pass.

The build must then establish:
- CP32 and CP37 input identity and full source row counts;
- exactly 10,784 CP19-validated parent/slot references;
- all source pointers match their CP32 raw candidate slots;
- every target identity resolves using the CP19 signature rule;
- every unique target has Owner tag 0 pointing to its exact single parent;
- every reference is materialized in the relation table;
- CP19 name-match counters reconcile exactly;
- SQLite integrity `ok`.

The number of unique target addresses is reported from the actual data and is not hardcoded to 10,784. No CPF names or standard Unreal PropertyLink member names are inferred. `FPropertyLayoutValidated=NO` remains.

## Status and next stage

**Historical handoff status: PREPARED_NOT_RUN. Superseded by the archived user run below.**

After successful CP38 acceptance, review any nested-child candidate pointers discovered within the materialized rows. Only if they exist and add type depth should a later targeted recursive closure be performed. Then continue the main Core SDK plan with UFunction parameter/type/return/out flags, parameter size and `Func` classification.
