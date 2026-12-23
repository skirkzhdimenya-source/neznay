# Silver Palace Core SDK Explorer — UFunction SuperStruct return closure CP84

Status: **actual CP84 integration run inspected; five exceptional rows subsequently confirmed as UFunction class default objects (CDOs); ReturnValueOffset is not promoted.**

## Purpose

CP84 performs two bounded reconciliations using saved artifacts:

1. Full one-to-one join of all 53,057 CP39 UFunction direct-child field rows to the CP80 canonical `ffield_layout` population.
2. Resolve the five CP41 `NO_BIT10_FIELD_NON_SENTINEL` functions by following their CP32 `SuperStruct` ancestry and applying the actual return-property predicate observed in CP42.

CP84 does not repeat CP39, CP40, CP41, CP42, CP80 or CP83. It does not inspect CP37/CP38 databases.

## Immutable source and exact inputs

Source:
- Path: `archive/source/tools/core_sdk_explorer/ufunction_superstruct_return_closure_cp84.py.gz`
- Corrected source commit: `5f76e925f5abeab5e0d96119547e36f7b037c455`
- Git blob: `508c302e622c9ba13e8c99c19c4dd3f148de1d3e`
- Gzip: 17,351 bytes; SHA-256 `bb1001f089c916d62be94c963b757f6437c300649b59cfd77aa92667d8e89e39`
- Expanded Python: 70,527 bytes; SHA-256 `ec19f15c4098e5b259f274b132d3e8e81531240b68559d5c54da9336b93b7a1d`
- The source is self-contained and imports only the Python standard library.

Inputs:
| Input | Exact identity |
|---|---|
| Local CP80 model | `~/SilverPalace_SDK_FField_Layout_Model_CP80_20261223_124229_60625.sqlite`; 257,830,912 bytes; SHA-256 `292fdf60b64be0f7998992ac9139986e00a29309974af5e9cdaad327d93cd97e` |
| CP32 canonical SDK | commit `c73856e5baf28eb62b34c62811a8b89d87e7482c`; 15,191,073 bytes; SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`; Git blob `8d90ba2217e911cb7416ca0c815a93bc12446e81` |
| CP39 UFunction sidecar | commit `227bc1eebcf827c2245ac8a361b5b6a4e98c9282`; 3,129,643 bytes; SHA-256 `bb2348f0571d318fcea8a740965bd8e207fe670b4b29a5dae1a9e1deee061987`; Git blob `f0c7e3624f91a6c9765b9d6f9ce0908acbe33ce5` |
| CP41 population report | commit `a9b2f09a81a32ba967f2dd93ba2a07a77f7eb851`; 31,604 bytes; SHA-256 `eb0ad80804944c2b93fb21031382538d8c77d5ca8f658c1807b87e2bc51dc35e`; Git blob `acea566b2118a562230d3fdc02be55b07daf7a5a` |

The user's CP80 database is never uploaded. CP32/CP39/CP41 downloads are pinned to immutable commits and independently verified.

## Contract and algorithm

### Full direct-child join

- CP39 supplies 23,141 UFunction headers (23,088 canonical + 53 aliases) and 53,057 direct child-field records.
- CP80 `ffield_layout` contains 132,274 CANONICAL fields plus 10,784 NESTED fields. Direct UFunction children must join only to CANONICAL rows from `sdk_field`.
- CP84 joins each CP39 `field_ref` to CP80 `address` and checks uniqueness, canonical population/source table, owner, name, class, ElementSize, PropertyFlags, FField flags and offset. Hex flag strings are parsed numerically for comparisons while original text values remain unchanged.
- It checks per-function child count, field membership, contiguous ordinal coverage and duplicate/missing/orphan join conditions.
- CP80 `allocation_size` is never used in parameter extent calculations; it is constructor allocation metadata, not FProperty ElementSize.

### Preserve the CP41 baseline exactly

For compatibility with CP41's population report, CP84 independently re-derives the historical `+0xB8` categories using candidate bit `0x400` alone:
- `MATCH_UNIQUE`: 9,882
- `NO_BIT10_FIELD_FFFF`: 13,201
- `NO_BIT10_FIELD_NON_SENTINEL`: 5

The aggregate must exactly reproduce CP41's pinned `B8_STATUS_COUNTS`. This is a reconciliation baseline, not the ancestry predicate.

### Follow CP42's actual runtime helper predicate

CP42's pseudocode for `sub_10129CFCC` reads each candidate FProperty's qword at `+0x38` and performs these tests in this order:
1. Bit `0x80` (`CPF_Parm`) must be set; otherwise the helper returns no property for that candidate chain.
2. Bit `0x400` (`CPF_ReturnParm`) selects the return property.

Therefore CP84's inherited-property scan accepts a field only when **both** bits are present: `(PropertyFlags & 0x480) == 0x480`. A bit-10-only field without bit 7 is not a return parameter for this helper and must be skipped. This distinction is explicitly regression-tested.

For each of the five exceptional functions CP84 follows CP32 `SuperStruct` links nearest ancestor first. It searches that ancestor's canonical direct FFields and stops at the first ancestor containing qualifying fields, exactly matching the first-match behavior in CP42. It records the full ancestry, each first qualifying ancestor, the candidate field(s), and the offset comparison to the function's raw `+0xB8`.

## Promotion gate

`RETURN_VALUE_OFFSET_VALIDATED=YES` is allowed only if:
- all 53,057 direct-child rows join one-to-one and all owner/name/class/size/flags/offset/count/ordinal checks pass;
- independently re-derived CP41 `+0xB8` aggregate counts exactly match the pinned CP41 report; and
- each of the five exceptions resolves on its first qualifying ancestor to exactly one field with both `CPF_Parm` and `CPF_ReturnParm`, and its offset equals the raw function `+0xB8`.

Otherwise the result remains `CP84_STATUS=COMPLETE_REVIEW_REQUIRED` and `RETURN_VALUE_OFFSET_VALIDATED=NO`. A successful CP84 closure does not mean all of Stage 3 is complete.

## Read-only and archive contract

- CP80 is opened with SQLite `mode=ro` and `PRAGMA query_only=ON`; its exact size/hash, schema, manifest, table populations and `quick_check` are checked before analysis. Its bytes are re-hashed after the run.
- No SQLite writes, core reads, IDA access, process attach, live-memory reads, debugger, Frida or game writes.
- The historical CP84 run used `/tmp` only for temporary downloads and staging; this was not durable local retention. Future runs must copy verified final artifacts to `~/SilverPalace_Core_SDK_Archive/` before cleanup, under `SILVER_PALACE_LOCAL_ARTIFACT_RETENTION_POLICY.md`.
- Report, complete terminal log and finalization receipt are archived to `archive/reports/probes/` with Git blob and byte-identical readback checks. The runner verifies the exact repository root entries, unchanged root and archived CP77 blobs, unchanged `j.txt`, and a non-truncated recursive tree.
- CP37/CP38 remain local and are not opened or uploaded.

## Pre-delivery checks completed

On the exact corrected local source:
- `python3 -m py_compile`: PASS.
- Exact CLI `--help`: PASS.
- Exact CLI `--self-test`: **55/55 PASS**.
- Regression checks include the real CP83 SoftClassProperty CP39/CP80 sample, case-insensitive raw hex comparison, direct-child joins, canonical-vs-nested selection, missing/duplicate/dangling identities, per-function counts and ordinals, CP41 baseline categories, inherited first-ancestor resolution, bit-10-without-bit-7 rejection, ancestry cycle/unresolved parent handling, read-only SQLite behavior, and GitHub archival/invariant failures.

These preparation tests were followed by the actual Mac integration run on 2026-12-23. The run joined all 53,057 CP39 child rows to CP80 exactly and reproduced the CP41 +0xB8 counts. Its five exceptions were then resolved by the separate CP84R1 raw-UObject-header audit as CDOs; see the post-run section below. The historical CP84 report remains COMPLETE_REVIEW_REQUIRED and RETURN_VALUE_OFFSET_VALIDATED remains NO.

## One-block macOS invocation (historical; executed 2026-12-23)

Historical command used for the actual Mac integration run. It is retained for reproducibility and does not need to be rerun.

```bash
set -euo pipefail
REPO="skirkzhdimenya-source/neznay"
COMMIT="5f76e925f5abeab5e0d96119547e36f7b037c455"
REMOTE="archive/source/tools/core_sdk_explorer/ufunction_superstruct_return_closure_cp84.py.gz"
GIT_BLOB="508c302e622c9ba13e8c99c19c4dd3f148de1d3e"
GZIP_SHA256="bb1001f089c916d62be94c963b757f6437c300649b59cfd77aa92667d8e89e39"
SOURCE_SHA256="ec19f15c4098e5b259f274b132d3e8e81531240b68559d5c54da9336b93b7a1d"
WORK="$(mktemp -d /tmp/SilverPalace_CP84.XXXXXX)"
GZ="$WORK/ufunction_superstruct_return_closure_cp84.py.gz"
PY="$WORK/ufunction_superstruct_return_closure_cp84.py"
curl -fsSL "https://raw.githubusercontent.com/$REPO/$COMMIT/$REMOTE" -o "$GZ"
test "$(wc -c < "$GZ" | tr -d ' ')" = 17351
printf '%s  %s\n' "$GZIP_SHA256" "$GZ" | shasum -a 256 -c -
test "$(git hash-object "$GZ")" = "$GIT_BLOB"
gzip -dc "$GZ" > "$PY"
test "$(wc -c < "$PY" | tr -d ' ')" = 70527
printf '%s  %s\n' "$SOURCE_SHA256" "$PY" | shasum -a 256 -c -
python3 -m py_compile "$PY"
python3 "$PY"
```

The actual report, complete terminal log and finalization receipt are archived and inspected. CP85 remains the next bounded operation: static IDA inspection of CP42's two data-reference sites `0x10129D108` and `0x1013EF350`. No IDA mutation belongs to CP84.


## Actual CP84 integration run and CP84R1 CDO resolution — 2026-12-23

Run tag: `20261223_162123`.

- Actual CP80 read-only integration completed; CP80 SHA-256 remained `292fdf60b64be0f7998992ac9139986e00a29309974af5e9cdaad327d93cd97e`; SQLite writes: 0.
- CP39 -> CP80 direct-child join: 53,057 rows, 53,057 exact matches, 0 mismatches.
- CP41 +0xB8 aggregate reproduced exactly: 13,201 `NO_BIT10_FIELD_FFFF`, 9,882 `MATCH_UNIQUE`, 5 `NO_BIT10_FIELD_NON_SENTINEL`.
- All three run artifacts (report, terminal log, finalization receipt) were archived with GitHub readback verification. Repository invariants passed.
- The five exception rows are `Default__LuaFunction`, `Default__Function`, `Default__DelegateFunction`, `Default__SparseDelegateFunction`, and `Default__LinkerPlaceholderFunction`; each had +0xB8=0, zero direct fields and NULL SuperStruct in CP84.

The follow-up raw-header audit is archived at:
`archive/reports/probes/SilverPalace_UFunction_ClassDefaultObject_Audit_CP84R1_20261223.txt`.

CP84R1 independently confirms all five are CDOs:
- The CP27 producer reads a 0x60-byte header at the UObject address; CP32 preserves that exact raw header in `source_metadata.raw_header_hex`.
- The little-endian uint32 at +0x08 is `0x31` for each object. The adjacent +0x0C InternalIndex equals the exported registry index; +0x10 equals `class_object.address`; +0x20 equals `outer.address`.
- In standard Unreal `EObjectFlags`, `0x10` is `RF_ClassDefaultObject` and `0x20` is `RF_ArchetypeObject`; `0x01` is `RF_Public`. Thus `0x31` confirms all five are class-default objects, not ordinary callable function definitions.
- CP29's `UFUNCTION_TYPES` filter classified by `object_class` and did not exclude `RF_ClassDefaultObject`; that is why the five objects entered CP39/CP41's UFunction population.
- CP41 independently reports exactly five +0xD8 NULL rows with those same five names.

**Consumer treatment:** retain these objects in the canonical UObject/reflection inventory and classify them as UFunction-class CDOs; exclude them from callable-UFunction parameter and ReturnValueOffset populations using the validated ObjectFlags bit `0x10`, not a name-prefix heuristic.

This follow-up explains the five CP84 anomalies; it does not rewrite CP84's historical status. `CP84_STATUS=COMPLETE_REVIEW_REQUIRED` and `RETURN_VALUE_OFFSET_VALIDATED=NO` remain unchanged. No UFunction semantic overlay or SDK export has been written. The next bounded operation remains CP85, static IDA inspection of `0x10129D108` and `0x1013EF350`.


## Supplementary CP84R1 population-wide header alignment check — 2026-12-23

A subsequent user-pasted read-only Terminal run independently checked the raw UObject header alignment over all CP32 sdk_type records:

- CP32 input size/SHA-256 matched the already archived CP32 dataset.
- Rows with raw headers: 40,639.
- Raw +0x0C matched source_metadata.registry_index: 40,639/40,639.
- Raw +0x10 matched source_metadata.class_object.address: 40,639/40,639.
- All five CP84 exception names had raw +0x08 = 0x31 and RF_ClassDefaultObject bit 0x10 set.

The exact user-provided output is preserved at:
`archive/reports/probes/SilverPalace_UFunction_CDO_Header_Population_CrossCheck_CP84R1_20261223.txt`.

A reusable read-only verifier is preserved at:
`archive/source/tools/core_sdk_explorer/ufunction_cdo_header_population_crosscheck_cp84r1.py`.

This recheck did not test the reverse UClass.ClassDefaultObject pointer; that remains a Stage 4 UClass check. It does not alter CP84's historical status or promote ReturnValueOffset.
