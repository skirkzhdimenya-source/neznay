# Silver Palace Core SDK Explorer — UFunction SuperStruct return closure CP84

Status: **PREPARED; not yet run against the user's local CP80 database.**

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
- Outputs and downloads stay under `/tmp`.
- Report, complete terminal log and finalization receipt are archived to `archive/reports/probes/` with Git blob and byte-identical readback checks. The runner verifies the exact repository root entries, unchanged root and archived CP77 blobs, unchanged `j.txt`, and a non-truncated recursive tree.
- CP37/CP38 remain local and are not opened or uploaded.

## Pre-delivery checks completed

On the exact corrected local source:
- `python3 -m py_compile`: PASS.
- Exact CLI `--help`: PASS.
- Exact CLI `--self-test`: **55/55 PASS**.
- Regression checks include the real CP83 SoftClassProperty CP39/CP80 sample, case-insensitive raw hex comparison, direct-child joins, canonical-vs-nested selection, missing/duplicate/dangling identities, per-function counts and ordinals, CP41 baseline categories, inherited first-ancestor resolution, bit-10-without-bit-7 rejection, ancestry cycle/unresolved parent handling, read-only SQLite behavior, and GitHub archival/invariant failures.

These are preparation tests only. CP84 has **not** been run against the actual CP80 SQLite in this environment; the database is local to the user's Mac. The first user-side run is the integration check, not a syntax-only trial.

## One-block macOS invocation

Download into a temporary directory, verify both compressed and expanded bytes, compile, then execute the exact entrypoint. The entrypoint runs its 55 tests automatically before opening the real local database.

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

After the Mac run, inspect the archived full report, terminal log and finalization receipt before any semantic promotion. The next bounded operation, after reviewing CP84, is CP85: static IDA inspection of CP42's two data-reference sites `0x10129D108` and `0x1013EF350`. No IDA mutation belongs to CP84.
