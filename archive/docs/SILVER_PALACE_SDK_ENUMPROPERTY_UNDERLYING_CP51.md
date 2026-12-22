# Silver Palace EnumProperty underlying-property materialization — CP51

## Purpose and roadmap position

CP51 is the next bounded investigation inside roadmap item 2 — FField/FProperty. CP50 established that the available offline metadata does not contain canonical EnumProperty +0x70 slot values, while all 405 nested EnumProperty +0x70 values are file-backed but unresolved. CP51 reads the actual source qwords from the existing core and validates only their distinct non-null targets.

**Current status: COMPLETE — `CP51_STATUS=COMPLETE` (run `20261221_164510_14961`).** The report and matching terminal log are archived; the terminal records successful compile, self-tests, audit exit 0 and probe exit 0. `FPropertyLayoutValidated=NO`; UFunction/item 3 remains blocked.

## Exact scope

Source populations:
- 4,858 canonical EnumProperty objects from the CP37 SQLite field table.
- 405 nested EnumProperty objects from the CP38 SQLite nested-field table.

For each known source address, CP51 reads exactly one qword at `source_address + 0x70`. It preserves NULL and read-failure cases. For nested fields, it compares that qword with CP38's saved `pointer_slots_raw` +0x70 value. For canonical fields, it checks whether CP37 had a saved +0x70 candidate slot and reconciles it when present.

Each distinct non-null target is processed once:
- classify exact addresses already present in the canonical FField index, nested FField index, exported Reflection type index, or UObject registry;
- otherwise reuse the existing CP19 candidate-field and CP15 FField-header/FName/FFieldClass routines;
- retain raw vtable, class descriptor, FName, flags, Next value (not followed), Owner raw/tag/normalized pointer and source references;
- classify the observed Owner relation without assuming it must be the source EnumProperty.

The probe does not scan for unknown addresses, follow Next/ChildProperties or secondary payload pointers, create a new core, attach to a live process, access IDA, or write game memory. The existing `~/sp.multikey.core` is mapped with `mmap.ACCESS_READ`; CP37/CP38 SQLite databases are opened with `mode=ro` and `PRAGMA query_only=ON`.

## Pinned inputs

- CP37 SQLite: `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite`
  - 998,715,392 bytes
  - SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`
- CP38 SQLite: `~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite`
  - 53,800,960 bytes
  - SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`
- CP37 reference sidecar provenance recorded by CP38:
  - SHA-256 `9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673`
- CP32 provenance:
  - 15,191,073 bytes
  - SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`
- Existing UObject registry used by CP15:
  - `/tmp/SilverPalace_UObject_Registry_20261220.jsonl.gz`
  - 61,276,873 bytes
  - SHA-256 `ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672`
- Existing core:
  - `~/sp.multikey.core`
  - expected size 11,733,532,672 bytes

The CP37 and CP38 manifests, table counts and SQLite integrity are verified before core initialization. CP15 then verifies the existing core, UObject array, registry and FName pool controls.

## Immutable source and runner

- CP51 source:
  - `archive/source/tools/core_sdk_explorer/ffield_enumproperty_underlying_pointer_materialization_cp51.py`
  - commit `d545785e53bee661e28f3fce531d13192767a689`
  - Git blob `49d49a3dc221d96c4b2b3728cc01dc5267a8a8f5`
- One-command runner:
  - `archive/source/tools/core_sdk_explorer/ffield_enumproperty_underlying_pointer_materialization_cp51_runner.py`
  - executed runner commit `92a417d6497074dbcd8aee00d43f98e2fcd12ef9`, blob `d094e77484b5887e2c1ca081483f8813b9b0f1b1`
  - post-run finalization-label correction commit `911513a0869e9a62f4a4227a1577d4c7c071e136`, blob `1df87ca3fc6198af4509c0df46ecd61244755ef7` (not rerun; this revision only clarifies the receipt's pre-self-archive status)

Pinned helper dependency commit: `042a1095a7868a31bf49ca9e11f3f27646203dfc`.

| Helper | Git blob |
|---|---|
| `core_address_space_probe.py` | `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147` |
| `guobjectarray_discovery_probe.py` | `4bb17b8beb7ac35745a1a78aff1e6d4628077838` |
| `uobject_reflection_relationship_validation_probe.py` | `8aa08cdcd167ac89b8ffc23cc0d5203cf2a1db9f` |
| `ustruct_childproperties_validation_probe.py` | `2baaf1dc62175827f23c89dff91f288f6d42b409` |
| `ffield_full_chain_validation_probe.py` | `a7d8212da067a503290b2f38f96cb7b2656da1ae` |
| `ffield_property_layout_candidate_validation_probe.py` | `b9a1fe2df393d12190e90522a1e9226dc0aebb86` |
| `ffield_property_semantic_relation_validation_probe.py` | `023c27669ffa2b44ee6883eddec4ed2cccfd5734` |

## Run

Paste this single command into macOS Terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/911513a0869e9a62f4a4227a1577d4c7c071e136/archive/source/tools/core_sdk_explorer/ffield_enumproperty_underlying_pointer_materialization_cp51_runner.py -o /tmp/sp_cp51_runner.py && python3 /tmp/sp_cp51_runner.py
```

The runner:
1. checks `gh auth status`, repository root, unchanged `j.txt`, and a complete non-truncated recursive tree;
2. downloads CP51 and its seven pinned helper files, verifies each Git blob SHA, compiles all eight Python files, and runs CP51's 13 self-tests;
3. runs the targeted audit against the exact CP37/CP38 databases and existing core;
4. saves the full report and terminal log locally, then automatically uploads report, terminal log and a finalization receipt to `archive/reports/probes/`;
5. reads each archived file back, compares Git blob identity and bytes, and rechecks root layout, `j.txt` and recursive tree.

If the probe or preflight fails, the runner attempts to preserve the diagnostic report and terminal log as well. If GitHub authentication or the network is unavailable, the local files remain in `/tmp/` and the runner reports the archive failure separately. A failed probe is not presented as a successful audit.

## Expected output and interpretation

The report contains one source row for each of the 5,263 EnumProperty inputs and one target row per distinct non-null target. It reports source read statuses, NULLs, saved-slot comparison, target identity, FField header/name validation and Owner classification.

`F_FIELD_HEADER_AND_NAMES_VALIDATED` means the target's FField header, FFieldClass descriptor name and FName decoded cleanly with file-backed vtable/class pointers. This is stronger evidence than merely being file-backed, but it does not by itself prove the semantic name of the +0x70 member.

Actual CP51 result: all 5,263 +0x70 targets decoded as child FFields named `UnderlyingType`, with Owner tag 0 pointing exactly to the source EnumProperty. The child FFieldClass distribution is ByteProperty 4,957; IntProperty 201; Int8Property 17; Int64Property 1; UInt16Property 13; UInt32Property 74. This confirms the captured-build EnumProperty +0x70 underlying-property relation. It does not establish a generic C++ member spelling, nor does it validate the whole FField/FProperty layout. The stage gate remains `FPropertyLayoutValidated=NO` pending the other outstanding cases.
