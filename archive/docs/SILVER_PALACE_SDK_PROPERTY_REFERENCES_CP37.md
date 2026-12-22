# Silver Palace SDK Property Reference Enrichment — CP37

**Current status: CP37 AUDIT COMPLETE; REPORT AND TERMINAL LOG PRESERVED.** The archived report records `AUDIT_STATUS=COMPLETE` and `PROBE_EXIT_STATUS=0`; the matching terminal log is also present in `archive/reports/probes/`. Its historical final marker says `GITHUB_ARCHIVE_STATUS=TERMINAL_UPLOAD_PENDING`, so the data audit is complete but the original finalization marker must not be represented as a clean archive-finalization pass.

## Purpose

CP37 derives a normalized property-reference layer from the already archived CP32 canonical SDK gzip. It is an offline transformation and does not reopen the 11.7-GB core, inspect IDA, attach to the game, read live memory, or write game memory.

The CP32 catalog remains immutable and is still the canonical base dataset. CP37 writes a separate reference sidecar and a local read-only SQLite navigator.

## Pinned input

- CP32 file: `SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz`
- Size: 15,191,073 bytes
- SHA-256: `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`
- Expected rows: 205,693 (manifest, types, chains, aliases, fields)

The script refuses a different input size or hash.

## What becomes queryable

### Property-link candidates

For each non-null pointer candidate at FField offsets +0x48, +0x50, +0x58, and +0x60, CP37 resolves the target against the CP32 canonical FField set, cross-checks its name/class/Owner metadata, verifies that its Owner is the source field's owner or a SuperStruct ancestor, and checks each per-slot graph for cycles.

CP37 deliberately retains the neutral relation name `PROPERTY_LINK_CANDIDATE`. It does not assign standard Unreal member names such as PropertyLinkNext or DestructorLinkNext.

Expected CP19 population counts (non-null / null):
- +0x48: 104,863 / 27,411
- +0x50: 23,554 / 108,720
- +0x58: 10,368 / 121,906
- +0x60: 25,062 / 107,212

### Registry type references

The model includes class-specific registry references for StructProperty, ObjectProperty, ClassProperty, ByteProperty, EnumProperty, SoftObjectProperty, SoftClassProperty, WeakObjectProperty, LazyObjectProperty, DelegateProperty, MulticastInlineDelegateProperty, MulticastSparseDelegateProperty, and InterfaceProperty.

Each non-null target must have a matching UObject registry stub in CP32 and an object class compatible with the complete CP19 class/slot audit. Target objects that are not among the 40,639 exported reflected types remain explicit `UOBJECT_REGISTRY_STUB_ONLY` entries; they are not silently dropped.

### Nested FField children

ArrayProperty, MapProperty, SetProperty, and OptionalProperty child pointers are represented as `NESTED_FFIELD_CHILD` references.

CP19 validated the complete class/slot populations as external FFields with Owner tag 0 pointing to the parent FField. However, CP32 did not export those nested FFields as canonical ChildProperties rows. CP37 therefore preserves their addresses and validation provenance but intentionally leaves target names and classes null. This gap is explicit and becomes a later targeted nested-field materialization task; no target identity is fabricated.

## Scalar candidates retained

The SQLite field table also exposes:
- `+0x30` as a strong ElementSize candidate;
- `+0x38` as an uninterpreted raw 64-bit candidate;
- `+0x44` as a strong Offset_Internal candidate;
- owner `+0x58` as a PropertiesSize candidate, preserving the PropertyCollector exception.

These remain candidates. `FPropertyLayoutValidated=NO`; no CPF bit names are assigned.

## Source and outputs

- Source: `archive/source/tools/core_sdk_explorer/reflection_catalog_property_reference_enrichment_cp37.py`
- Current implementation commit: `c4870e8ef61f80bb8fd6ffca032c505da0b7da5e`
- Git blob: `63ec76cdfaa338de16e5204176ddb3995af0d41f`
- Runtime: macOS Python 3 standard library only.
- Reference sidecar: `/tmp/SilverPalace_SDK_Property_References_CP37.jsonl.gz` (use a timestamped unique path when running).
- SQLite database: `~/SilverPalace_SDK_Property_Navigator_CP37.sqlite` (must not already exist).
- Report: timestamped `/tmp/SilverPalace_SDK_Property_Reference_Enrichment_CP37_*.txt`.

The sidecar has a separate manifest identifying the exact CP32 source hash and per-relation counts. The SQLite database includes `sdk_type`, `sdk_field`, and `sdk_property_ref` tables with indexes by source field, target, owner and relation class.

## Navigator commands

After the build:

```bash
python3 SCRIPT check "$HOME/SilverPalace_SDK_Property_Navigator_CP37.sqlite"
python3 SCRIPT shell "$HOME/SilverPalace_SDK_Property_Navigator_CP37.sqlite"
```

At the `sdk-ref>` prompt:
- `refs <field-address-or-exact-name> [limit]`
- `incoming <target-address> [limit]`
- `owner-refs <type-address-or-exact-name> [limit]`
- `field <field-address>`
- `stats`, `help`, `quit`

All SQLite opens used by the shell are read-only.

## Acceptance and current status

CP37 must:
1. pass source SHA verification, `py_compile`, and 11 self-tests;
2. accept only the pinned CP32 gzip;
3. validate exact CP19 relation population counts and all link-owner ancestry checks;
4. report zero cycles in each of the four property-link graphs;
5. export the reference sidecar and build/check the SQLite index;
6. keep nested target identity explicitly unresolved where CP32 has no target record;
7. preserve `FPropertyLayoutValidated=NO`.

**Historical handoff status: PREPARED_NOT_RUN. Superseded by the archived user run below.**

The next development stage after CP37 acceptance is to materialize the CP19-validated nested FField objects from their already known addresses only, rather than repeat a broad scan, and then continue the primary plan with UFunction parameter/flags/Func extraction.
