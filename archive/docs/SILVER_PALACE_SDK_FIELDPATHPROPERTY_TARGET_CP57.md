# Silver Palace FieldPathProperty +0x70 target materialization — CP57

Status: **COMPLETE / PASS — `CP57_STATUS=FIELD_PATHPROPERTY_PLUS_0X70_FFIELDCLASS_TARGETS_VALIDATED`** (successful run `20261222_041845_30687`). Report, terminal log and finalization receipt are archived. The historical third-revision pre-run label below is superseded. This is a finite stage-2 FField/FProperty audit using the existing CP37 SQLite index and the existing `~/sp.multikey.core`. CP37 supplies only the 12 known FieldPathProperty source addresses, names and Owners; CP57 reads the opaque qword at `source+0x70` directly from the existing core and derives the distinct target set from those reads. It does not scan for addresses or follow target tail pointers.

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
  - Current commit: `f33680cf32d24ae4177ee1207e41e65342be537d`
  - Current blob: `34ae05b066af98d861f2630f50fe66e4d496a151`
- Runner: `archive/source/tools/core_sdk_explorer/fieldpath_property_target_materialization_cp57_runner.py`
  - Current commit: `bf664c029d5d37eec65bf813df30f06144d3cae1`
  - Current blob: `a5a8354b3bbefc9593df1737cdb23ef1a1a2df4b`
- Runner pins the corrected source and five existing reader dependencies, verifies Git blobs, runs `py_compile` and 19 source self-tests, executes the audit, and automatically archives report, terminal log and finalization receipt with Git blob and byte-for-byte readback checks. It also checks the repository root, unchanged `j.txt`, and non-truncated recursive tree.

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
6. For each discovered target, read exactly 0x20 bytes and decode the first FName through the existing CP14 name pool using the same descriptor-name method CP15 uses for FFieldClass pointers. The accepted ordinary-name set is the 31 non-None names observed in CP15's full-chain histograms (including Int16Property, which the prior 30-name list accidentally omitted). The base names Field and Property are evaluated separately: their captured qwords at +0x08/+0x10 must match the exact CP57-observed signatures (Field: 0x1/0x1; Property: 0x8000/0x8001). This prevents accepting those two names on FName alone. Preserve the full 0x20-byte descriptor and raw qwords at +0x08/+0x10/+0x18; do not follow the remaining values.
7. Classify whether each target coincides with an existing UObject registry entry, CP37 canonical FField address, or exported CP37 reflection type. Such collisions fail the descriptor classification rather than being silently accepted.

Expected audit gates: 12/12 source headers validate; all 12 source qwords are read and non-null; exactly 3 unique targets are derived; ArrayProperty matches the CP15 observed-name set; Field and Property match their captured base-descriptor signatures; 3/3 target descriptors pass the name/signature gate; zero identity collisions.

## Interpretation limits

- A successful name decode plus matching source-pointer evidence supports the FFieldClass-descriptor interpretation for these three addresses.
- The API's `FFieldPathProperty.PropertyClass : FFieldClass*` declaration makes `PropertyClass` a supported candidate member interpretation, but CP57 labels it **candidate only**. It does not promote the member name in the SDK or set `FPropertyLayoutValidated=YES`.
- If a target is not file-backed, does not decode as a valid name, or collides with an existing typed identity, CP57 preserves the failure row and leaves the slot opaque.
- CP57 does not decode the generic `+0x34/+0x38/+0x40/+0x44` scalar semantics and does not close stage 2.

## First run result and correction

The first user run (tag `20261222_040530_25891`) successfully downloaded all inputs, passed `py_compile` for 6 files and passed 8/8 self-tests. The audit failed before opening the core because it incorrectly required a `candidate_pointer_targets` item at `+0x70`; CP37 has no such item by design for this opaque slot. No core reads occurred in that failed attempt.

The third source revision does not require all targets to belong to the ordinary CP15 field-name histogram. It uses the 31 non-None CP15 names, adds the two base descriptors only when their captured +0x08/+0x10 signatures match, and keeps those offset/member labels as candidates. The raw user-pasted terminal transcript, runner diagnostic report, terminal log and finalization receipt are archived separately in `archive/reports/probes/`.


## Second corrected-run result — whitelist rejected two base descriptors

The second user run tag was `20261222_041109_28033`.

- The corrected source/runner download and immutable blob checks passed.
- `py_compile=PASS` for six files; 10/10 source self-tests passed.
- All 12 FieldPathProperty source headers, CP37 names and Owner values passed. All 12 qwords at `source+0x70` were read successfully and nonzero; exactly three unique targets were derived.
- The target descriptors decoded to `Field`, `Property` and `ArrayProperty`. The current 30-name whitelist incorrectly omitted all three: it also omitted `Int16Property`, which is present in the CP15 full-chain histogram. The two failures were only the whitelist check for `Field` and `Property`; reads, names and identity-collision checks were successful.
- Target raw pairs from the user report:
  - `Field` at `0x10D6EA680`: `+0x08=0x1`, `+0x10=0x1`.
  - `Property` at `0x10D6EB710`: `+0x08=0x8000`, `+0x10=0x8001`.
  - `ArrayProperty` at `0x10D6EB750`: `+0x08=0x200000`, `+0x10=0x208001`.
- Epic's current public FFieldClass API lists Name, Id, CastFlags and ClassFlags members; its EClassCastFlags documentation states that cast flags are inherited. The observed raw pairs are consistent with candidate Id/CastFlags data, including the inherited UField/FProperty/FArrayProperty bits, but they do not prove the exact captured-build offsets or names. References: [FFieldClass API](https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/FFieldClass), [EClassCastFlags](https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/EClassCastFlags).
- Core access was read-only: 56 read requests, 0 read failures, 2,575 bytes. No new capture, live process, IDA or game-memory write.
- Raw report: `archive/reports/probes/SilverPalace_FieldPathProperty_Targets_CP57_20261222_041109_28033.txt`, blob `9b6fc0c14777511e8d7db4905320cc3689fe9ba0`, 15,031 reported bytes, SHA-256 `090dec54c9c81b835e9ee00d5413b1faa68aaac577f7601d3d9198c12a248fe6`.
- Terminal log: `archive/reports/probes/SilverPalace_FieldPathProperty_Targets_CP57_Terminal_20261222_041109_28033.txt`, blob `f448032d684b2124f289d1bcffb0e48270b1c268`, 22,225 reported bytes, SHA-256 `4078733fa16245fcef4961791f7922d4dfb2c6691a7f565eae3320844284c1e1`.
- Finalization receipt: `archive/reports/probes/SilverPalace_FieldPathProperty_Targets_CP57_Finalization_20261222_041109_28033.txt`, blob `1347a27f2b755d3e923ed11e593af5921e9dd20c`.
- User Chat Receipt: `archive/reports/probes/SilverPalace_FieldPathProperty_Targets_CP57_Chat_Receipt_20261222_041109_28033.txt`, blob `5a7eb431f47b12b5691d3cb10d33e73bbf3084ec`. It is explicitly a normalized transcription copied from the full terminal log plus the user's invocation line, not a byte-identical terminal file.
- Automatic GitHub archival succeeded. Root remained exactly `archive/` and `j.txt`; `j.txt` blob unchanged; recursive tree not truncated.

### Third source revision

- The accepted CP15 ordinary descriptor-name set is corrected to 31 non-None names, including Int16Property.
- Field and Property are now handled as two base-descriptor candidates with explicit captured-signature checks:
  - Field: raw +0x08/+0x10 = 1/1.
  - Property: raw +0x08/+0x10 = 0x8000/0x8001.
- The report retains the raw bytes and exposes +0x08/+0x10 only as Id/CastFlags candidates; no exact member offsets are promoted.
- Source: `f33680cf32d24ae4177ee1207e41e65342be537d`, blob `34ae05b066af98d861f2630f50fe66e4d496a151`.
- Runner: `bf664c029d5d37eec65bf813df30f06144d3cae1`, blob `a5a8354b3bbefc9593df1737cdb23ef1a1a2df4b`.
- Source self-test count is now 19. Neither the updated source's compile/self-tests nor this third revision's core audit has been run on the user's Mac.

## Run

Use this immutable macOS Terminal command:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/bf664c029d5d37eec65bf813df30f06144d3cae1/archive/source/tools/core_sdk_explorer/fieldpath_property_target_materialization_cp57_runner.py -o /tmp/sp_cp57_runner.py && python3 /tmp/sp_cp57_runner.py
```

The corrected runner uses the existing CP37 database and existing core; it does not create a dump or contact the live game process.



## Third user-run result — successful (2026-12-22)

Run tag: \`20261222_041845_30687\`. This successful run supersedes the previous \`THIRD_REVISION_PREPARED_NOT_RUN\` status. It executed exactly the third source revision and runner pinned above.

### Execution

- All six Python files passed \`py_compile\`.
- CP57 source self-tests passed \`19/19\`.
- Audit exit 0; runner exit 0; \`CP57_CONSISTENCY_STATUS=PASS\`.
- All 12 source FFields passed header, FieldClass, Name and Owner checks. All 12 qwords at \`source+0x70\` were read successfully and nonzero.
- Three distinct targets were derived and validated:
  - \`0x10D6EA680\` — \`Field\`, one source; captured base signature +0x08/+0x10 = 1/1.
  - \`0x10D6EB710\` — \`Property\`, ten sources; captured base signature +0x08/+0x10 = 0x8000/0x8001.
  - \`0x10D6EB750\` — \`ArrayProperty\`, one source; matches the CP15 observed ordinary FFieldClass-name set.
- All three targets were file-backed and had no CP37 canonical FField, CP37 exported-type or UObject-registry collisions. Zero failure rows.
- Core accounting: 56 read requests, zero failures, 2,575 bytes. Read-only mmap; no new capture, live process, IDA or game write.

### Confirmed interpretation and limits

The captured \`FieldPathProperty +0x70\` qwords point to FFieldClass-like descriptors for \`Field\`, \`Property\` and \`ArrayProperty\`. The \`Field\` and \`Property\` base descriptors also pass the captured-build raw-signature checks. The API \`PropertyClass : FFieldClass*\` interpretation remains supported but candidate-only: this probe does not promote the exact API member name or prove the member declaration for this build.

The earlier first/second run failures remain recorded above: the first was an invalid CP37 saved-pointer assumption before core access; the second was an incomplete name allowlist after all 12 reads. The third revision fixed the base-name gate and passed end-to-end.

### Run artifacts

- Report: \`archive/reports/probes/SilverPalace_FieldPathProperty_Targets_CP57_20261222_041845_30687.txt\` — 14,283 bytes; SHA-256 \`d71ffdaf71601cd8871f858ba550633b35504820be3b2e68b54f4f17ce5e81ef\`; blob \`074befe5eed6a81c83cfef20cc7c4210255e6bce\`.
- Terminal log: \`archive/reports/probes/SilverPalace_FieldPathProperty_Targets_CP57_Terminal_20261222_041845_30687.txt\` — 21,531 bytes; SHA-256 \`a104a184c43ccc726de95ad1a2c745d056ba7963a36b4fdf44cce627e177f5d4\`; blob \`fac082ab5627f3511949d6f373cb989ee171f6fc\`.
- Finalization receipt: \`archive/reports/probes/SilverPalace_FieldPathProperty_Targets_CP57_Finalization_20261222_041845_30687.txt\` — blob \`b6a77f56567394d65afb820a00a610bed53bdd44\`.
- Normalized user Chat Receipt: \`archive/reports/probes/SilverPalace_FieldPathProperty_Targets_CP57_Chat_Receipt_20261222_041845_30687.txt\`.

Automatic runner archival succeeded; root layout and unchanged j.txt checks passed; recursive tree was not truncated.

**Current CP57 status: COMPLETE / PASS.** This closes only the FieldPathProperty +0x70 target-validation subtask, not stage 2 as a whole. \`FPropertyLayoutValidated=NO\`; roadmap item 2 remains OPEN; generic scalar/flag semantics and remaining subclass payload work still block UFunction/item 3 and IDA association.
