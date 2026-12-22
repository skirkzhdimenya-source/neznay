# Silver Palace FProperty opaque-tail identity reconciliation — CP70

Date: 2026-12-22  
Status: **CP37/CP38 CONTRACT RECONNAISSANCE COMPLETE; PRODUCER-CONTRACT-HARDENED CP70 ANALYZER AND PINNED RUNNER COMMITTED; FINAL IDENTITY AUDIT PENDING LOCAL SELF-TEST/RUN**  
Roadmap: Stage 2 — FField/FProperty. Stage 2 remains OPEN; Stage 3/UFunction remains BLOCKED.

## 1. Scope and safety

CP70's eventual objective is to classify the 18 remaining CP68 opaque nonzero qword slots by matching their exact raw values against identities already present in CP37/CP38. Address equality alone is never proof of a semantic member name, property type, pointer role or function pointer.

The 18 residual class/slot pairs are BoolProperty (+0x78/+0x80), ByteProperty (+0x78/+0x80), EnumProperty (+0x80/+0x88), FloatProperty (+0x70/+0x78), IntProperty (+0x70/+0x78), NameProperty (+0x70/+0x78), ObjectProperty (+0x78/+0x80), StructProperty (+0x78/+0x80), TextProperty (+0x70/+0x78).

No new core dump, core scan, live process, game-memory write, IDA session, SQLite write, database rebuild or new extraction is allowed. CP37 and CP38 remain local read-only inputs.

## 2. Completed first step: actual CP37/CP38 reconnaissance

Scout tag: `20261222_155138_91351`  
Result: `PROBE_EXIT_STATUS=0`, `GITHUB_ARCHIVE_STATUS=SUCCESS`.

Before the real scan, the local runner passed GitHub auth and repository-invariant checks, 13 fake-GitHub archive cases, source blob verification, `py_compile`, and all 9 scout self-tests including producer-shaped SQLite fixtures and full CLI integration. Both real databases were opened using SQLite `mode=ro` and `PRAGMA query_only=ON`; initial and final hashes match.

### Existing database identities

| Input | Size | SHA-256 |
|---|---:|---|
| CP37 Property Navigator | 998,715,392 bytes | `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0` |
| CP38 Nested FFields | 53,800,960 bytes | `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd` |

### CP37 confirmed facts

- Schema, manifest, expected row counts and source hashes match. `quick_check=ok`.
- `sdk_type=40,639`, `sdk_field=132,274`, `sdk_property_ref=234,149`.
- Every one of the 132,274 `sdk_field.source_metadata_json` rows has the same 16-key producer schema; no malformed JSON rows or SQL-column/JSON identity mismatches.
- Every raw FField header is exactly 96 hex characters (0x30 bytes). Its qword at +0x08 matches `field_class_descriptor` on all 132,274 rows.
- Every canonical FField address is valid uint64; every canonical Owner resolves to an `sdk_type`.
- All 59,518 registry-type references have `UOBJECT_REGISTRY_TARGET_VERIFIED` and `UOBJECT_REGISTRY_MATCH`; no conflicting target identity was found at one address.
- `sdk_type` versus registry reference address identity: 6,049 exact identity matches, 2,512 registry-reference-only identities and 34,590 sdk_type-only identities. Coverage differs by producer design; it is not a reason to force the two sets to have equal row counts.
- All 18 canonical opaque class/slot populations match the previous CP53 row and unique-value counts exactly. Each nonzero pointer value has no corresponding `candidate_pointer_targets` entry for that slot.

| Canonical class / slot | Nonzero rows | Unique values |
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
| **Total** | **924** | **924** |

### CP38 confirmed facts

- Schema, manifest, expected counts and source hashes match. `quick_check=ok`.
- `sdk_nested_ffield=10,784`, `sdk_nested_ffield_relation=10,784`.
- Every nested row has the same 34-key `source_metadata_json` schema; there are no malformed rows or SQL-column/JSON identity mismatches.
- All 10,784 nested addresses are valid; all 10,784 parents resolve to canonical CP37 fields; every Owner tag is zero.
- Every CP38 raw header is 96 hex characters; descriptor at +0x08 matches `field_class_descriptor`. Name and descriptor status are producer-validated.
- All extensions have status `OK`; every nested row has all nine qword offsets +0x48 through +0x88, with no duplicate offsets.
- The 18 residual offsets are present and NULL in the CP38 nested population. This is a different population from CP37's canonical FFields; these NULLs do not contradict the 924 CP37 opaque nonzero candidates.

| Nested class / slot | CP38 rows | Slot state |
|---|---:|---|
| BoolProperty +0x78 / +0x80 | 96 / 96 | NULL |
| ByteProperty +0x78 / +0x80 | 139 / 139 | NULL |
| EnumProperty +0x80 / +0x88 | 405 / 405 | NULL |
| FloatProperty +0x70 / +0x78 | 407 / 407 | NULL |
| IntProperty +0x70 / +0x78 | 1,494 / 1,494 | NULL |
| NameProperty +0x70 / +0x78 | 677 / 677 | NULL |
| ObjectProperty +0x78 / +0x80 | 1,710 / 1,710 | NULL |
| StructProperty +0x78 / +0x80 | 4,667 / 4,667 | NULL |
| TextProperty +0x70 / +0x78 | 9 / 9 | NULL |

- Elsewhere in CP38's nested qword slots, 7,196 nonzero UObject metadata records were observed. Every raw pointer equals its `uobject.va`; every record has exactly the six CP18 producer keys `va`, `name`, `class_type`, `class_name`, `outer_name`, `index`, with valid value types.
- All 10,784 nested relations independently satisfy: canonical parent, materialized child, verified relation status, parent identity match, child identity match, child Owner match and parent raw-pointer match. The child set equals the materialized nested-field set.

Expected relation populations all match: ArrayProperty +0x78 = 7,033; MapProperty +0x70 = 1,690; MapProperty +0x78 = 1,690; SetProperty +0x70 = 336; OptionalProperty +0x70 = 35.

**Separate naming-quality exception:** MapProperty +0x78 has 1,683 `name_rule_match=0` and 7 matches; MapProperty +0x70 has 1,683 matches and 7 non-matches. Those rows still pass the independent parent/child address, Owner and raw-pointer checks. Keep this as a name-rule observation; do not convert it into a failed relationship or infer that the relation target is wrong.

### Scout archive

All three artifacts are in GitHub and passed blob/byte readback:

- Report: `archive/reports/probes/SilverPalace_FProperty_Contract_Recon_CP70_20261222_155138_91351.txt`
  - Blob: `87e79b4666e829d8d6fc2532b37f8ab1e8d51aa3`
  - 2,442,813 bytes
- Full terminal: `archive/reports/probes/SilverPalace_FProperty_Contract_Recon_CP70_Terminal_20261222_155138_91351.txt`
  - Blob: `dcc779114047a0b48d6b70fb3234e7a327d65b14`
  - 2,450,520 bytes
- Finalization receipt: `archive/reports/probes/SilverPalace_FProperty_Contract_Recon_CP70_Finalization_20261222_155138_91351.txt`
  - Blob: `81e7ca2eb3d119226018d2568a7a35c8fcf1f27c`
  - 1,156 bytes

Post-run read-only integrity: CP37 and CP38 sizes and SHA-256 values match their pre-scan values. Repository invariants passed: root exactly `archive/` and `j.txt`; `j.txt` blob unchanged (`14e89f27bdb478bc3e0357b42366823d5b2cc785`); recursive tree not truncated.

## 3. Hardened CP70 identity analyzer

The earlier two failed CP70 attempts are retained as history; neither produced identity findings:
- `20261222_120434_2427`: prior 30-second audit timeout.
- `20261222_130211_24993`: old consumer expected CP38 UObject keys `address`/`object_class` rather than CP18's `va`/`name`/`class_type`/other fields.

The actual producer contract is now applied to the identity analyzer:

- Boolean `False` is rejected as an address before NULL checks.
- Raw FField headers must have the observed 96-hex-character/0x30-byte shape.
- CP38 nested metadata address must agree with the SQL address; decoded field-name and FFieldClass status must be `OK`.
- Complete CP38 extensions must contain all nine qword slots; duplicate or unexpected offsets are rejected. Partial slots remain representable only when the producer says the extension is not `OK`.
- Each raw pointer/status combination is checked. A nested UObject is accepted only with the exact six CP18 keys, correct types and `raw address == uobject.va`.
- Registry `target_kind` and export status are checked against the CP37 producer mapping.
- The report also records CP38/canonical address overlap and per-slot nested identity states without promoting ambiguous identity to semantics.
- Four negative fixtures were added for bad UObject shape, pointer status mismatch, missing slot on an `OK` extension and duplicate slot.

Immutable analyzer source:
- Path: `archive/source/tools/core_sdk_explorer/ffield_opaque_tail_identity_reconciliation_cp70.py`
- Commit: `2f28020bdea14cc54b78d0eccc3a4fce378171aa`
- Git blob: `bcbe960e2f48844946e59d22a83c3533cd0b7148`

Immutable runner pinned to that exact source commit/blob:
- Path: `archive/source/tools/core_sdk_explorer/ffield_opaque_tail_identity_reconciliation_cp70_runner.py`
- Commit: `868494c27db4574a0329c9fd0b56210013ceae97`
- Git blob: `0587886278bc7c1194241fe433cdf846326879ed`
- Actual SQLite audit timeout: 900 seconds; short helper/network subprocesses retain 30 seconds.

**Test boundary:** GitHub exact blob and runner pin readback are verified. The newly hardened identity analyzer's Python tests have not yet been executed by the assistant or on the user's Mac. The next local runner invocation performs source download/blob verification, `py_compile`, the full CP70 self-test suite (now 30 cases, including 12 negative and 4 ambiguity cases), and 13 fake-GitHub archive tests before it reads the real CP37/CP38 databases. If any preflight fails, stop; do not treat it as an identity audit.

## 4. One next command

Run once in macOS Terminal, against the same existing local CP37/CP38 databases:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/868494c27db4574a0329c9fd0b56210013ceae97/archive/source/tools/core_sdk_explorer/ffield_opaque_tail_identity_reconciliation_cp70_runner.py -o /tmp/sp_cp70_runner.py &&
test "$(git hash-object /tmp/sp_cp70_runner.py)" = "0587886278bc7c1194241fe433cdf846326879ed" &&
python3 /tmp/sp_cp70_runner.py
```

The runner pins analyzer commit/blob above. It must archive the full report, terminal log and finalization receipt and verify each by readback. Probe result and GitHub archive result remain separate.

## 5. Actual CP70 identity audit result — completed 2026-12-22

User-side run:
- Tag: `20261222_161859_525`.
- Exact runner: `868494c27db4574a0329c9fd0b56210013ceae97`, blob `0587886278bc7c1194241fe433cdf846326879ed`.
- Exact analyzer: `2f28020bdea14cc54b78d0eccc3a4fce378171aa`, blob `bcbe960e2f48844946e59d22a83c3533cd0b7148`.
- `py_compile`, 30 source tests (12 negative, 4 ambiguity), 13 fake-GitHub archive cases and full CLI integration passed.
- Real read-only CP37/CP38 audit completed with `PROBE_EXIT_STATUS=0`; archive completed with `GITHUB_ARCHIVE_STATUS=SUCCESS`.
- CP37/CP38 were opened with `mode=ro` and `PRAGMA query_only=ON`; initial/final hashes matched. No core, IDA database, live process, game memory or database writes.

Results:
- `CANONICAL_FFIELD_IDENTITIES=132274`; `NESTED_FFIELD_IDENTITIES=10784`.
- `FFIELDCLASS_DESCRIPTOR_CONFLICTS=0`; canonical/nested address overlap is zero.
- `NESTED_UOBJECT_IDENTITIES_INDEXED=7196`; this is reuse of existing CP18 metadata as an identity index, not a new UObject workstream.
- All 18 canonical residual class/slot populations reconcile exactly with CP53: 924 nonzero rows and 924 unique values. No existing candidate target was found for those slots; all 924 remain `CANONICAL UNRESOLVED`. Corresponding CP38 nested slots are NULL.
- `CANONICAL_CANDIDATE_METADATA_COUNTS={}`. No semantic member names or pointer roles were promoted.

Archived artifacts:
- Report: `archive/reports/probes/SilverPalace_FProperty_Opaque_Tail_CP70_20261222_161859_525.txt`, blob `3f64797bc13608381805f49e101e43d7c1fabc88`, 57,288 bytes.
- Terminal: `archive/reports/probes/SilverPalace_FProperty_Opaque_Tail_CP70_Terminal_20261222_161859_525.txt`, blob `b0eecb505712644c033ab30f1e82853cdb46a585`, 64,632 bytes.
- Receipt: `archive/reports/probes/SilverPalace_FProperty_Opaque_Tail_CP70_Finalization_20261222_161859_525.txt`, blob `a099845ea0d108bdffab6b15b694472f2801061d`.

This supersedes the earlier "PENDING" state above. CP70 reconciles identities only; it does not establish concrete FField allocation sizes or semantic roles for the 924 values.

- `FPropertyLayoutValidated=NO`
- Stage 2: OPEN
- Stage 3/UFunction: BLOCKED

The next bounded question is whether the 924 residual values lie inside their concrete FField allocations. CP69's `GetFieldSize` route is now relevant to that specific question, but its probe is still PREPARATION ONLY and is not ready for user handoff. No new core extraction, dump, rebuild, live process or IDB modification.
