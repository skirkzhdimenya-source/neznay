# Silver Palace nested EnumProperty / ByteProperty enum-reference validation — CP52

## Purpose and roadmap position

CP52 follows CP51 inside roadmap item 2 — FField/FProperty. CP51 confirmed the child `UnderlyingType` property of all canonical and nested EnumProperty instances. CP52 checks the other side of those enum definitions: whether the enum-reference slots in nested fields point to exact UEnum objects in the captured UObject registry.

**Current status: COMPLETE — `CP52_STATUS=COMPLETE` (run `20261221_171950_28107`).** The report and matching terminal log are archived; the terminal records successful compile, self-tests, audit exit 0 and probe exit 0. `FPropertyLayoutValidated=NO`; UFunction/item 3 remains blocked.

## Exact bounded scope

Only the CP38 materialized nested FField rows are used:

| Source class | Source slot | Expected source rows | Previously observed non-null / NULL |
|---|---:|---:|---:|
| EnumProperty | +0x78 | 405 | 405 / 0 |
| ByteProperty | +0x70 | 139 | 45 / 94 |
| **Total** | | **544** | **450 / 94** |

For each of those 544 known source fields, CP52:
1. reads exactly one qword from the existing core at source address + the tabled offset;
2. compares the direct qword with CP38's saved `pointer_slots_raw` address and status;
3. for each non-null qword, checks whether the exact address is present in the existing UObject registry;
4. validates the UObject's captured registry identity (`name`, `class_type`, class name, outer name and registry index) against the identity stored by CP38;
5. preserves NULL, non-UObject, wrong-class, file-backed-unresolved and saved-metadata mismatch cases.

Expected identity is a UObject whose class type is `Enum`. For the 94 nested ByteProperty NULL cases, NULL must remain NULL and must not be reinterpreted as a missing record.

No scan for unknown addresses is performed. CP52 does not read fields from the target UEnum objects, follow secondary pointers, create a new core, attach to a live process, access IDA or write game memory. The existing `~/sp.multikey.core` is mapped read-only. CP37/CP38 SQLite databases are opened using `mode=ro` and `PRAGMA query_only=ON`.

## Pinned inputs

- CP37 SQLite: `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite`
  - 998,715,392 bytes
  - SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`
- CP38 SQLite: `~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite`
  - 53,800,960 bytes
  - SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`
- CP37 sidecar provenance in CP38 manifest:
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

The manifests, exact file hashes, table counts and SQLite integrity checks are performed before reading the core. CP15 then verifies the existing core, UObject array, registry and FName pool controls.

## Immutable source and runner

- CP52 source:
  - `archive/source/tools/core_sdk_explorer/nested_enum_byte_uobject_reference_validation_cp52.py`
  - commit `0a0969335db92516ec64675dbcd58cb5808319be`
  - Git blob `cea619967c0e5f69894d8896ae304ef9d1fb2656`
- One-command runner:
  - `archive/source/tools/core_sdk_explorer/nested_enum_byte_uobject_reference_validation_cp52_runner.py`
  - commit `26aa99d79dba1b518a5e209e3410928b85589274`
  - Git blob `eb7af5c56c5fce5940fd59ce0f352588896080b1`

Six helper modules are pinned to immutable commit `042a1095a7868a31bf49ca9e11f3f27646203dfc`:

| Helper | Git blob |
|---|---|
| `core_address_space_probe.py` | `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147` |
| `guobjectarray_discovery_probe.py` | `4bb17b8beb7ac35745a1a78aff1e6d4628077838` |
| `uobject_reflection_relationship_validation_probe.py` | `8aa08cdcd167ac89b8ffc23cc0d5203cf2a1db9f` |
| `ustruct_childproperties_validation_probe.py` | `2baaf1dc62175827f23c89dff91f288f6d42b409` |
| `ffield_full_chain_validation_probe.py` | `a7d8212da067a503290b2f38f96cb7b2656da1ae` |
| `ffield_property_layout_candidate_validation_probe.py` | `b9a1fe2df393d12190e90522a1e9226dc0aebb86` |

## Run

Paste this single command into macOS Terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/26aa99d79dba1b518a5e209e3410928b85589274/archive/source/tools/core_sdk_explorer/nested_enum_byte_uobject_reference_validation_cp52_runner.py -o /tmp/sp_cp52_runner.py && python3 /tmp/sp_cp52_runner.py
```

The runner:
1. checks `gh auth status`, repository root, unchanged `j.txt` and a complete non-truncated recursive tree;
2. downloads CP52 plus all six pinned helper files and verifies every Git blob hash;
3. runs `py_compile` on all seven Python files and CP52's 19 self-tests;
4. executes the targeted audit against the exact CP37/CP38 databases and the existing core;
5. automatically uploads the full report, terminal log and finalization receipt to `archive/reports/probes/`, checks Git blob identities and byte-for-byte readbacks, and rechecks the root layout, unchanged `j.txt` and recursive tree.

The report records every source row and each unique non-null target. It reports direct-read status, CP38 saved-slot comparison, UEnum registry identity, saved UObject metadata comparison, target class, NULL cases and read counters. The two `...UENUM_IDENTITY_VALIDATED` fields are the decisive outcome flags. `CP52_STATUS=COMPLETE` means the bounded audit ran; it does not automatically mean those identity flags are YES.

If preflight or the audit fails, the runner attempts to preserve a diagnostic report and the terminal log. If GitHub authentication or the network is unavailable, local files remain in `/tmp/` and archive failure is reported separately. A failed audit is not presented as a successful UEnum validation.

## Acceptance and interpretation

The expected positive outcome is:
- 405/405 nested EnumProperty +0x78 pointers reconcile to saved CP38 slots and exact UObject registry entries with class type `Enum`, with saved UEnum metadata matching the registry;
- 45/45 non-null nested ByteProperty +0x70 pointers reconcile the same way;
- 94/94 nested ByteProperty +0x70 NULL cases remain NULL and match CP38.

Any discrepancy is retained per row. Do not promote a generic member name or discard rows. Even if both UEnum identity flags are YES, CP52 closes only this nested enum-reference portion; scalar semantics, PropertyCollector, BoolProperty descriptor names, the StructProperty +8 case, remaining subclass payloads, and link/owner-slot semantics still need review. Keep `FPropertyLayoutValidated=NO` until all stage-2 acceptance criteria are met.
