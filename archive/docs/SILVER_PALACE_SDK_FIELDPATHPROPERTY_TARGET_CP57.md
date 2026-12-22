# Silver Palace FieldPathProperty +0x70 target materialization — CP57

Status: **CORRECTED_PREPARED_NOT_RUN**. This is a finite stage-2 FField/FProperty audit using the existing CP37 SQLite index and the existing `~/sp.multikey.core`. CP37 supplies only the 12 known FieldPathProperty source addresses, names and Owners; CP57 reads the opaque qword at `source+0x70` directly from the existing core and derives the distinct target set from those reads. It does not scan for addresses or follow target tail pointers.

## Why this is the next bounded question

Earlier CP17 and CP53 reports retained the FieldPathProperty qword at field-relative `+0x70` as opaque:

- CP17: 12 FieldPathProperty nodes; `+0x70` was file-backed for all 12.
- CP53: 12 nonzero rows and 3 unique raw values. Examples include:
  - `BoundPropertyPath` and `PropertyToEdit` at source addresses `0x789CA32B0` and `0x789E25690`, both pointing to `0x10D6EB710`;
  - `Property` at `0x78A0A72B0`, also pointing to `0x10D6EB710`;
  - `Value` at `0x78A5240B0`, pointing to `0x10D6EA680`.
- CP53 intentionally did not type these targets because they were not UObject registry entries or known canonical FField relations.

The Unreal API documents `FFieldPathProperty` as exposing a `PropertyClass` member of type `FFieldClass *`. This is a useful semantic hypothesis for the captured `+0x70` slot, not proof of the Silver Palace build's exact member offset/name:
- [FFieldPathProperty API](https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/UObject/FFieldPathProperty?application_version=5.8)
- [FFieldClass API](https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/UObject/FFieldClass?application_version=5.8)

CP57 tests whether the 12 captured `+0x70` values really point to FFieldClass-like descriptors by reusing the validated FFieldClass FName decoder from CP15. It does not infer a class name from a raw qword without reading the descriptor bytes.

## Immutable inputs and source revisions

### CP37 SQLite

- Local path: `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite`
- Bytes: 998,715,392
- SHA-256: `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`
- Schema: `silver-palace-core-sdk-property-refs/1`
- Expected rows: 40,639 sdk_type; 132,274 sdk_field; 234,149 sdk_property_ref.
- Opened in SQLite `mode=ro` with `PRAGMA query_only=ON`; integrity_check is read-only.

### Existing core and FName/registry dependencies

- Core: existing `~/sp.multikey.core`, expected size 11,733,532,672 bytes.
- Core is opened only through the existing CP15 initializer with `mmap.ACCESS_READ`.
- Existing committed registry gzip: `/tmp/SilverPalace_UObject_Registry_20261220.jsonl.gz`, checked by the CP14 initializer against its saved size and SHA-256.
- CP57 reuses the already validated CP15 `read_field` / FFieldClass-name decoder and CP14 FName-pool reader. No new capture, live-process attach/read, IDA access, or game-memory write.

### Prior reports

- CP17 FProperty layout candidate report: `archive/reports/probes/SilverPalace_FProperty_Layout_Candidate_Validation_20261220_131755.txt`; blob `9a70ab2b75e2429bca690f0811c6a2edf4e6e329`.
- CP53 residual coverage report: `archive/reports/probes/SilverPalace_FField_Residual_Coverage_CP53_20261221_175803_41668.txt`; blob `3eeaafb53a2992cd1680b2ee55df31660992dc1f`.

### CP57 implementation

- Source: `archive/source/tools/core_sdk_explorer/fieldpath_property_target_materialization_cp57.py`
  - Corrected commit: `4eefa61fdac92c3016ed3ffe86838a49c0685f8d`
  - Corrected blob: `94ac1082a6ea0236f5ee60d9b29362a1732e8d95`
- Runner: `archive/source/tools/core_sdk_explorer/fieldpath_property_target_materialization_cp57_runner.py`
  - Corrected commit: `bd74b89f12eb70c68cfb4dfb68ca78742cdf5244`
  - Corrected blob: `a7400cab354fb16bc0720ceeba2cd8a085baafbb`
- Runner pins the corrected source and five existing reader dependencies, verifies Git blobs, runs `py_compile` and 10 source self-tests, executes the audit, and automatically archives report, terminal log and finalization receipt with Git blob and byte-for-byte readback checks. It also checks the repository root, unchanged `j.txt`, and non-truncated recursive tree.

## Exact CP57 checks

1. Verify CP37 database bytes/SHA, manifest schema/provenance, expected table counts and SQLite integrity.
2. Select exactly the 12 rows with `field_class='FieldPathProperty'`.
3. Do **not** expect a saved `candidate_pointer_targets` item at `+0x70`: CP37 intentionally omits this opaque slot because it is not one of its typed relation classes. Confirm the slot is absent from typed `sdk_property_ref` relations, but do not require a saved pointer value.
4. For each of the 12 source FFields, read its bounded 0x30-byte header with CP15 and validate:
   - decoded FFieldClass name is `FieldPathProperty`;
   - decoded FName matches the CP37 field name;
   - Owner tag/pointer matches the CP37 `owner_type_ref`;
   - read exactly one qword directly from the existing core at `source+0x70`; require it to be non-null.
5. Derive the target set solely from those 12 qwords and require exactly 3 unique values (the count is an expectation inherited from CP53, not a hardcoded list of addresses).
6. For each discovered target, read exactly 0x20 bytes and decode the first FName through the existing CP14 name pool using the same descriptor-name method CP15 uses for FFieldClass pointers. A target passes the descriptor-name gate only if it resolves to one of the known 30 FFieldClass names. Record the full bounded descriptor bytes and raw qwords at +0x08/+0x10/+0x18 without interpreting/following them.
7. Classify whether each target coincides with an existing UObject registry entry, CP37 canonical FField address, or exported CP37 reflection type. Such collisions fail the descriptor classification rather than being silently accepted.

Expected audit gates: 12/12 source headers validate; all 12 source qwords are read and non-null; exactly 3 unique targets are derived; 3/3 target addresses are file-backed and decode to known FFieldClass names; zero identity collisions.

## Interpretation limits

- A successful name decode plus matching source-pointer evidence supports the FFieldClass-descriptor interpretation for these three addresses.
- The API's `FFieldPathProperty.PropertyClass : FFieldClass*` declaration makes `PropertyClass` a supported candidate member interpretation, but CP57 labels it **candidate only**. It does not promote the member name in the SDK or set `FPropertyLayoutValidated=YES`.
- If a target is not file-backed, does not decode as a valid name, or collides with an existing typed identity, CP57 preserves the failure row and leaves the slot opaque.
- CP57 does not decode the generic `+0x34/+0x38/+0x40/+0x44` scalar semantics and does not close stage 2.

## First run result and correction

The first user run (tag `20261222_040530_25891`) successfully downloaded all inputs, passed `py_compile` for 6 files and passed 8/8 self-tests. The audit failed before opening the core because it incorrectly required a `candidate_pointer_targets` item at `+0x70`; CP37 has no such item by design for this opaque slot. No core reads occurred in that failed attempt.

The corrected source removes that dependency, uses the 12 CP37 field addresses/names/Owners, reads `source+0x70` directly from the existing core, derives the three targets from the read values, and requires their decoded names to match the known 30-name FFieldClass set. The raw user-pasted terminal transcript, runner diagnostic report, terminal log and finalization receipt are all archived separately in `archive/reports/probes/`.

## Run

Use this immutable macOS Terminal command:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/bd74b89f12eb70c68cfb4dfb68ca78742cdf5244/archive/source/tools/core_sdk_explorer/fieldpath_property_target_materialization_cp57_runner.py -o /tmp/sp_cp57_runner.py && python3 /tmp/sp_cp57_runner.py
```

The corrected runner uses the existing CP37 database and existing core; it does not create a dump or contact the live game process.

**Current status: CORRECTED_PREPARED_NOT_RUN.** The first runner's compilation and 8/8 self-tests passed, but the audit failed before core access. Do not treat corrected source compilation, its 10 self-tests or the corrected CP57 audit as passed until this immutable corrected runner has been executed by the user. `FPropertyLayoutValidated=NO`; roadmap item 2 remains OPEN; UFunction/item 3 and IDA association remain blocked.
