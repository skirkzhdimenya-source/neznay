# Silver Palace FieldPathProperty +0x70 target materialization — CP57

Status: **PREPARED_NOT_RUN**. This is a finite stage-2 FField/FProperty audit using the existing CP37 SQLite index and the existing `~/sp.multikey.core`. It reads only the 12 known FieldPathProperty source headers/slots and the 3 distinct targets already recorded in CP37. It does not scan for addresses or follow target tail pointers.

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
  - Commit: `b5bc344dded3d429d8bf7d858f7537e203d2fb30`
  - Blob: `f4b9df1ec72f81b9651792ba495caae7ff37e2c9`
- Runner: `archive/source/tools/core_sdk_explorer/fieldpath_property_target_materialization_cp57_runner.py`
  - Commit: `e88c1a97a5900eb83cafafa97603a064f1b6d48c`
  - Blob: `bc275bf19fd233c54b57dc4009969ebf738b3285`
- Runner pins the source and five existing reader dependencies, verifies Git blobs, runs `py_compile` and 8 source self-tests, executes the audit, and automatically archives report, terminal log and finalization receipt with Git blob and byte-for-byte readback checks. It also checks the repository root, unchanged `j.txt`, and non-truncated recursive tree.

## Exact CP57 checks

1. Verify CP37 database bytes/SHA, manifest schema/provenance, expected table counts and SQLite integrity.
2. Select exactly the 12 rows with `field_class='FieldPathProperty'`.
3. Extract exactly one saved `candidate_pointer_targets` item at `+0x70` per row. Require 12 non-null sources and exactly 3 unique target addresses.
4. Require the candidate slot is not already represented as a typed `sdk_property_ref` relation for this class/offset.
5. For each of the 12 source FFields, read its bounded 0x30-byte header with CP15 and validate:
   - decoded FFieldClass name is `FieldPathProperty`;
   - decoded FName matches the CP37 field name;
   - Owner tag/pointer matches the CP37 `owner_type_ref`;
   - the actual qword at `source+0x70` matches the saved CP37 candidate pointer.
6. For each of the 3 distinct targets, read exactly 0x20 bytes and decode the first FName through the existing CP14 name pool using the same descriptor-name method CP15 uses for FFieldClass pointers. Record the full bounded descriptor bytes and raw qwords at +0x08/+0x10/+0x18 without interpreting/following them.
7. Classify whether each target coincides with an existing UObject registry entry, CP37 canonical FField address, or exported CP37 reflection type. Such collisions fail the descriptor classification rather than being silently accepted.

Expected audit gates: 12/12 source headers and raw slot values match; exactly 3 unique targets; 3/3 target addresses are file-backed and yield valid FName decodes; zero identity collisions.

## Interpretation limits

- A successful name decode plus matching source-pointer evidence supports the FFieldClass-descriptor interpretation for these three addresses.
- The API's `FFieldPathProperty.PropertyClass : FFieldClass*` declaration makes `PropertyClass` a supported candidate member interpretation, but CP57 labels it **candidate only**. It does not promote the member name in the SDK or set `FPropertyLayoutValidated=YES`.
- If a target is not file-backed, does not decode as a valid name, or collides with an existing typed identity, CP57 preserves the failure row and leaves the slot opaque.
- CP57 does not decode the generic `+0x34/+0x38/+0x40/+0x44` scalar semantics and does not close stage 2.

## Run

Use this immutable macOS Terminal command:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/e88c1a97a5900eb83cafafa97603a064f1b6d48c/archive/source/tools/core_sdk_explorer/fieldpath_property_target_materialization_cp57_runner.py -o /tmp/sp_cp57_runner.py && python3 /tmp/sp_cp57_runner.py
```

The runner uses the existing CP37 database and existing core; it does not create a dump or contact the live game process.

**Current status: PREPARED_NOT_RUN.** Do not treat compilation, self-tests or the CP57 audit as passed until the user-run transcript reports them. `FPropertyLayoutValidated=NO`; roadmap item 2 remains OPEN; UFunction/item 3 and IDA association remain blocked.
