# Silver Palace FProperty opaque-tail identity reconciliation — CP70

Date: 2026-12-22  
Status: **IDENTITY AUDIT BLOCKED; FIRST CP37/CP38 READ-ONLY CONTRACT SCOUT PREPARED; LOCAL SCOUT RUN PENDING**  
Roadmap: Stage 2 — FField/FProperty. Stage 2 remains OPEN; Stage 3/UFunction remains BLOCKED.

## 1. Objective and scope

CP70's eventual objective is to classify the 18 remaining CP68 opaque nonzero qword slots by matching their exact raw values against identities already present in CP37/CP38. Address equality alone must never be treated as proof of a semantic member name, property type, pointer role or function pointer.

The 18 residual class/slot pairs are:

- BoolProperty: +0x78, +0x80
- ByteProperty: +0x78, +0x80
- EnumProperty: +0x80, +0x88
- FloatProperty: +0x70, +0x78
- IntProperty: +0x70, +0x78
- NameProperty: +0x70, +0x78
- ObjectProperty: +0x78, +0x80
- StructProperty: +0x78, +0x80
- TextProperty: +0x70, +0x78

No new core dump, core scan, live process, game-memory write, IDA session, SQLite write, database rebuild or new extraction is allowed for this task.

## 2. Why the prior CP70 audit attempts failed

The first production attempt, tag `20261222_120434_2427`, reached the real audit but its subprocess was killed by a 30-second timeout. The runner incorrectly left `PROBE_EXIT_STATUS=NOT_RUN`. It produced no audit findings.

The second production attempt, tag `20261222_130211_24993`, used the corrected 900-second timeout and reached the real SQLite audit. It failed because CP70 assumed CP38's nested UObject metadata used keys `address` and `object_class`. CP38 actually stores the CP18 `object_meta()` result, whose keys are `va`, `name`, `class_type`, `class_name`, `outer_name` and `index`. The resulting “UObject address is NULL” was a consumer/producer contract mismatch, not a NULL raw pointer and not a data finding.

That source/consumer mismatch was fixed in the old CP70 analyzer, but it has not been re-run and must not be re-run until the actual CP37/CP38 contract has been independently inspected.

## 3. Mandatory next step: read-only contract reconnaissance

The only next action is a separate reconnaissance script. It does not classify opaque-tail identities or modify the main CP70 analyzer. It discovers the actual input contract from the two existing local databases:

- SQLite `sqlite_master`, tables, columns and indexes.
- Manifest rows and expected schema/count values.
- Database file identity, size, SHA-256, SQLite version, journal mode and `quick_check`.
- Actual CP37 `sdk_field.source_metadata_json` key sets, value types, descriptors, header data, candidate pointer values and target-entry relationships.
- Actual CP37 `sdk_type` and `sdk_property_ref` identity/status combinations.
- Actual CP38 `sdk_nested_ffield.source_metadata_json` key sets, extension states, `pointer_slots_raw` item shapes, slot coverage, duplicate offsets, nested UObject key sets and raw-address/`uobject.va` consistency.
- Every CP38 nested relation cross-checked against the referenced CP37 parent and the raw pointer in the parent's metadata.
- Database file hashes repeated after the scan; both must match the initial hashes.

Known local inputs from the existing runs:

| Input | Size | SHA-256 |
|---|---:|---|
| CP37 Property Navigator | 998,715,392 bytes | `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0` |
| CP38 Nested FFields | 53,800,960 bytes | `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd` |

Expected table counts from the prior successful producers:

| Database | Table | Rows |
|---|---|---:|
| CP37 | sdk_type | 40,639 |
| CP37 | sdk_field | 132,274 |
| CP37 | sdk_property_ref | 234,149 |
| CP38 | sdk_nested_ffield | 10,784 |
| CP38 | sdk_nested_ffield_relation | 10,784 |

Expected CP38 nested relation counts already established by the previous producer output: ArrayProperty +0x78 = 7,033; MapProperty +0x70 = 1,690; MapProperty +0x78 = 1,690; SetProperty +0x70 = 336; OptionalProperty +0x70 = 35.

The prior CP53 opaque population expectations are retained for comparison, not as assumptions about the new scout result:

| Class / slot | Rows | Unique values |
|---|---:|---:|
| BoolProperty +0x78 / +0x80 | 118 / 117 | 118 / 117 |
| ByteProperty +0x78 / +0x80 | 71 / 49 | 71 / 49 |
| EnumProperty +0x80 / +0x88 | 28 / 27 | 28 / 27 |
| FloatProperty +0x70 / +0x78 | 84 / 81 | 84 / 81 |
| IntProperty +0x70 / +0x78 | 23 / 24 | 23 / 24 |
| NameProperty +0x70 / +0x78 | 1 / 1 | 1 / 1 |
| ObjectProperty +0x78 / +0x80 | 5 / 3 | 5 / 3 |
| StructProperty +0x78 / +0x80 | 134 / 125 | 134 / 125 |
| TextProperty +0x70 / +0x78 | 17 / 16 | 17 / 16 |

## 4. Immutable reconnaissance files

Source:
- Path: `archive/source/tools/core_sdk_explorer/ffield_opaque_tail_sqlite_contract_recon_cp70.py`
- Commit: `4a0925a99094cfa3e1ffdfe11a13583b887634a2`
- Git blob: `63bf9078e9b8c18d12b90008fe03827bebfc8802`

Runner:
- Path: `archive/source/tools/core_sdk_explorer/ffield_opaque_tail_sqlite_contract_recon_cp70_runner.py`
- Commit: `ff74622ab894307d56680c4acf764ac17897b997`
- Git blob: `67499bb60f6fc30df27a8a746d87be98bcf1bd9b`
- Pins the source commit/blob above.
- Reconnaissance subprocess limit: 900 seconds.

Before opening the real databases, the runner will perform GitHub authentication/repository checks, 13 fake-GitHub archive cases, `py_compile`, and the source's 9-case test suite. The source suite includes producer-shaped temporary CP37/CP38 databases and a full CLI integration invocation; it verifies the two fixture database files remain unchanged. The real inputs are opened using SQLite `mode=ro` and `PRAGMA query_only=ON`.

**Validation boundary:** I verified the exact source and runner Git blobs and the runner's source pin by GitHub readback. I did not execute Python or the embedded 9/13 test suites in the assistant environment because its execution container could not resolve `raw.githubusercontent.com`. The runner runs those checks before any real-database scan and must stop/record failure if one fails. Therefore this is not described as an assistant-executed or preflight-passed probe.

## 5. One local command

Run this one block in macOS Terminal. It downloads the immutable runner, verifies the exact Git blob locally, then runs the preflight and the read-only scout. The default CP37/CP38 paths are the existing files listed above.

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/ff74622ab894307d56680c4acf764ac17897b997/archive/source/tools/core_sdk_explorer/ffield_opaque_tail_sqlite_contract_recon_cp70_runner.py -o /tmp/sp_cp70_recon_runner.py &&
test "$(git hash-object /tmp/sp_cp70_recon_runner.py)" = "67499bb60f6fc30df27a8a746d87be98bcf1bd9b" &&
python3 /tmp/sp_cp70_recon_runner.py
```

The runner writes a uniquely tagged report, terminal log and finalization receipt in `/tmp`, then archives all three under `archive/reports/probes/` with Git blob and byte-for-byte readback checks. It reports `PROBE_EXIT_STATUS` separately from `GITHUB_ARCHIVE_STATUS`; a successful archive does not turn a failed scout into a successful scout.

## 6. What happens after the scout

Do not run the old `ffield_opaque_tail_identity_reconciliation_cp70_runner.py` yet. First review the scout's real producer schema, metadata key/type distributions, NULL/status combinations, parent/child consistency and raw-pointer/UObject identity comparisons. Record confirmed input shapes and exceptions. Then update the identity consumer and derive its fixtures from those observed producer shapes. Only after that may CP70's identity audit run once against the same existing databases.

Current roadmap flags remain:

- `FPropertyLayoutValidated=NO`
- Stage 2: OPEN
- Stage 3/UFunction: BLOCKED
- CP69/GetFieldSize: DEFERRED
