# Silver Palace FField EnumProperty / ByteProperty Payload Audit — CP50

## Current runnable revision — supersedes older commands below

Use only this immutable runner; all earlier CP50 commands and hashes in the historical notes are superseded.

- Source commit: `70225d86d0fe2876008348e0733e7e4fd1f7c974`
- Source blob: `72cbbaa7009077c8657b34c3cfa344f6e69a4fdb`
- Runner commit: `e9ac0e6aacfbdca6ab060a7237fbfd9b6f1d0310`
- Runner blob: `9e5ae49256d0e411029d1bb80687a52b543b3614`
- Includes 12 self-tests. Status: `OFFLINE_ENUM_BYTE_AUDIT_COMPLETE` — successful user run `20261221_155149_95831`.

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/e9ac0e6aacfbdca6ab060a7237fbfd9b6f1d0310/archive/source/tools/core_sdk_explorer/ffield_enum_byte_payload_audit_cp50_runner.py -o /tmp/sp_cp50_runner.py && python3 /tmp/sp_cp50_runner.py
```


## Position in the SDK roadmap

CP50 is a bounded offline audit inside roadmap item 2 — FField/FProperty. It follows CP49 and is not an attempt to begin UFunction work. \`FPropertyLayoutValidated=NO\` remains in force.

## Immutable source and runner

- Audit source: \`archive/source/tools/core_sdk_explorer/ffield_enum_byte_payload_audit_cp50.py\`
- Source commit: \`70225d86d0fe2876008348e0733e7e4fd1f7c974\`
- Source blob: \`72cbbaa7009077c8657b34c3cfa344f6e69a4fdb\`
- One-command runner: \`archive/source/tools/core_sdk_explorer/ffield_enum_byte_payload_audit_cp50_runner.py\`
- Runner commit: \`e9ac0e6aacfbdca6ab060a7237fbfd9b6f1d0310\`
- Runner blob: \`9e5ae49256d0e411029d1bb80687a52b543b3614\`

## Scope

The audit uses only the existing CP37 and CP38 local SQLite indexes, both opened with SQLite \`mode=ro\` and \`PRAGMA query_only=ON\`.

1. Reconcile all canonical EnumProperty +0x78 targets against CP37's typed UEnum reference rows and raw candidate pointers.
2. Reconcile canonical ByteProperty +0x70 optional enum pointers, preserving all 454 expected NULL cases and validating the 1,614 non-NULL registry references.
3. Inspect canonical EnumProperty +0x70 underlying-property candidates and the corresponding +0x70/+0x78 slots for all materialized nested EnumProperty and ByteProperty records.
4. Classify pointers only when the exact address is present in the canonical FField index, materialized nested FField index, or exported Reflection type index. Keep other non-NULL addresses explicitly unresolved; file-backed status is not promoted to FField identity.
5. Tabulate EnumProperty ElementSize candidate distributions by resolved target class where identity is available.

The pinned input identities are:
- CP37 SQLite: 998,715,392 bytes; SHA-256 \`20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0\`.
- CP38 SQLite: 53,800,960 bytes; SHA-256 \`17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd\`.
- CP32 provenance: 15,191,073 bytes; SHA-256 \`a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478\`.

The source verifies schema manifests, record counts, and SQLite integrity before running. It performs no core reads, no live-process access, no IDA access, and no game-memory writes. It promotes no semantic member names or flags.

## Run

Paste this one line into macOS Terminal:

\`\`\`bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/e9ac0e6aacfbdca6ab060a7237fbfd9b6f1d0310/archive/source/tools/core_sdk_explorer/ffield_enum_byte_payload_audit_cp50_runner.py -o /tmp/sp_cp50_runner.py && python3 /tmp/sp_cp50_runner.py
\`\`\`

The runner pins the immutable source commit/blob, runs \`py_compile\`, 12 self-tests, and the audit. It then archives the full report and terminal log to \`archive/reports/probes/\`, checks Git blob identities and byte readbacks, and verifies that the repository root remains exactly \`archive/\` and \`j.txt\`, the current \`j.txt\` blob remains unchanged, and the recursive tree is not truncated.

## Expected interpretation

A target is classified as a canonical or nested FField only if its exact address is in the corresponding validated dataset. A target present in the exported Reflection type catalog is classified as a Reflection type. All other non-null pointers remain unresolved. CP50 is an offline reconciliation step; any candidate that remains unresolved may justify a later narrowly targeted, read-only materialization using the already existing core, but does not authorize a broad rescan.

**Current status: CP50 PREPARED_NOT_RUN. Roadmap item 2 remains OPEN; \`FPropertyLayoutValidated=NO\`.**


## CP50 first run failure and corrected provenance check (2026-12-21)

The first user run used tag `20261221_152607_86268`. Python compilation and all eight original self-tests passed. The audit stopped in `verify_manifests()` with `CP38 upstream provenance mismatch`, before reading the property rows or producing an audit report. The runner preserved the terminal log in GitHub; the complete user-supplied console transcript is archived separately as a normalized Chat_Receipt.

Root cause: CP38's `sdk_nested_manifest.cp37_sha256` stores the SHA-256 of the CP37 compressed reference sidecar, not the CP37 SQLite database. Those are distinct inputs:
- CP37 SQLite: 998,715,392 bytes; SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`.
- CP37 reference sidecar: 6,157,162 bytes; SHA-256 `9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673`.

CP50 previously compared the CP38 manifest's sidecar hash against the SQLite hash. This was an assistant-authored audit-code bug; it does not indicate damaged databases or a failed CP38 materialization.

Corrected source now distinguishes `CP37_SQLITE_SHA256` from `CP37_SIDECAR_SHA256`, validates each at its correct layer, emits a more specific provenance error, and has a ninth self-test guarding against conflating the two identities.

- Corrected source commit: `1524d15668746495b40ba9a6ccb1f28ab05536c8`; blob `5186849c13063104b323bce079a20bfce95aeb85`.
- Corrected runner commit: `47240c1c9e7507128844e936bb9d8730c6f87903`; blob `df3c126ca1b954ffa2da1ba3404c525c33bafac6`.

Rerun the corrected immutable runner with:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/47240c1c9e7507128844e936bb9d8730c6f87903/archive/source/tools/core_sdk_explorer/ffield_enum_byte_payload_audit_cp50_runner.py -o /tmp/sp_cp50_runner.py && python3 /tmp/sp_cp50_runner.py
```

**Status: CORRECTED_PREPARED_NOT_RUN.** The corrected audit has not yet been executed by the user. Item 2 remains OPEN; `FPropertyLayoutValidated=NO`.


## CP50 second run failure and preflight correction (2026-12-21)

The second user run used tag `20261221_153336_88946`. The updated source passed `py_compile` and all nine self-tests, but stopped in `verify_manifests()` with:

```
AttributeError: 'sqlite3.Row' object has no attribute 'get'
```

This was another assistant-authored bug. CP38 manifest rows are `sqlite3.Row` objects. Although indexed access (`row["column"]`) is supported, they do not implement dictionary `.get()`. The error was in the diagnostic f-string passed to `require()`; Python evaluates that f-string before entering `require()`, even when the comparison condition is true. The audit again stopped before data-row analysis and emitted no report.

The full user-pasted terminal output is preserved as a normalized (not byte-identical) receipt at `archive/reports/probes/SilverPalace_FField_Enum_Byte_Payload_CP50_Chat_Receipt_20261221_153336_88946.txt`. The runner's terminal log is separately archived at `archive/reports/probes/SilverPalace_FField_Enum_Byte_Payload_CP50_Terminal_20261221_153336_88946.txt`; Git blob `2a02f97fd8380e62c9ff4a94bed3fcb41aad919f`, byte readback PASS. No CP50 audit report was produced.

### Second correction

- Added `require_manifest_value(row, key, expected, label)`, using only `row[key]`, and routed CP38 sidecar validation through it.
- Added SQLite-backed regression tests for a real `sqlite3.Row`: matching provenance succeeds; mismatching provenance raises the intended `RuntimeError` and includes the actual value.
- A full manual source review then found another latent bug in `summarize()`: `sizes_by_class` was a plain `Counter` but was indexed as a nested counter. Changed it to `collections.defaultdict(collections.Counter)`.
- The same review corrected the size aggregation so nested EnumProperty rows, which do not carry `element_size_candidate`, do not create a fabricated `"None"` size bucket.
- Added regression cases for canonical ElementSize-by-target-class aggregation and for nested EnumProperty rows without a size candidate. CP50 self-test count is now 12.

Latest immutable artifacts:
- Source commit: `70225d86d0fe2876008348e0733e7e4fd1f7c974`; blob `72cbbaa7009077c8657b34c3cfa344f6e69a4fdb`.
- Runner commit: `e9ac0e6aacfbdca6ab060a7237fbfd9b6f1d0310`; blob `9e5ae49256d0e411029d1bb80687a52b543b3614`.

### Additional checks completed in this assistant environment

- SQLite `sqlite3.Row` exact helper behavior: matching and mismatching provenance diagnostics PASS.
- Synthetic two-database `verify_manifests()` integration exercise with the expected CP37/CP38 row counts: correct provenance PASS; deliberately incorrect provenance rejected with the expected diagnostic PASS.
- Synthetic `summarize()` cases: canonical ElementSize-by-target-class aggregation PASS; nested EnumProperty without an ElementSize field produces no invented size bucket PASS.
- These are targeted synthetic tests of the changed logic, not execution of the full CP50 source against the user's actual two databases. The container could not resolve `raw.githubusercontent.com`, so a full local source compile/audit is not claimed. The immutable runner still performs `py_compile`, all 12 self-tests, and the full audit on the user's Mac before any report is archived.

Run only this latest immutable runner:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/e9ac0e6aacfbdca6ab060a7237fbfd9b6f1d0310/archive/source/tools/core_sdk_explorer/ffield_enum_byte_payload_audit_cp50_runner.py -o /tmp/sp_cp50_runner.py && python3 /tmp/sp_cp50_runner.py
```

**Status: SECOND_CORRECTION_PREPARED_NOT_RUN.** Do not use the older runner revisions. CP50 has not yet completed its actual CP37/CP38 audit. Roadmap item 2 remains OPEN; `FPropertyLayoutValidated=NO`.


## Successful user run — 2026-12-21 15:51:49 UTC (CP50_TAG 20261221_155149_95831)

### Execution and archive evidence

- Corrected runner downloaded the immutable source successfully.
- Repository preflight PASS; root contained only `archive/` and `j.txt`; `j.txt` blob remained `764560bad2fc698e137162ce0f6295f567d1f178`; recursive tree was not truncated.
- `py_compile=PASS`.
- All 12 self-tests PASS.
- CP50 audit exit 0; `CP50_STATUS=OFFLINE_ENUM_BYTE_AUDIT_COMPLETE`.
- Runner exit 0; `GITHUB_ARCHIVE_STATUS=SUCCESS`.
- Scope was CP37/CP38 local SQLite only, opened read-only with `PRAGMA query_only=ON`. No core read, process access, IDA access, or game-memory write.
- Report: `archive/reports/probes/SilverPalace_FField_Enum_Byte_Payload_CP50_20261221_155149_95831.txt`; 29,863 bytes; SHA-256 `3cfd596912fd3f7f00c583c8fa5b6f4e0b5e300316ad5452f7c4b893b1e4f9d4`; Git blob `b6e8f99d20cd884246977f2bdf4ed45bbb36bd6d`; report archive byte readback PASS.
- Terminal log: `archive/reports/probes/SilverPalace_FField_Enum_Byte_Payload_CP50_Terminal_20261221_155149_95831.txt`; Git blob `c2a9289dfaed3fff882dbdb74119e38c5d670cb2`; byte readback PASS.
- Supplemental finalization tail from the user's pasted output: `archive/reports/probes/SilverPalace_FField_Enum_Byte_Payload_CP50_Finalization_Receipt_20261221_155149_95831.txt`.
- Post-run tree in the user output: 452 entries, `truncated=false`. The current branch may contain later documentation commits; the final verification is recorded separately in the worklog.

### Reconciliation results

- CP37/CP38 database counts match their pinned expectations: 40,639 SDK types; 132,274 canonical fields; 234,149 property references; 10,784 materialized nested FFields; 10,784 nested relations.
- Canonical EnumProperty rows: 4,858. All 4,858 +0x78 pointers reconcile exactly with CP37 registry-reference rows; all target class `Enum`; all registry export status `UOBJECT_REGISTRY_STUB_ONLY`; mismatches=0.
- Canonical ByteProperty rows: 2,068. Its +0x70 optional enum slot has 1,614 non-NULL targets (1,565 `Enum`, 49 `UserDefinedEnum`) and 454 NULLs; all 1,614 pointers reconcile exactly with CP37 refs; mismatches=0. Do not erase or reinterpret the 454 NULL cases.
- Nested EnumProperty rows: 405. Every +0x78 slot is non-NULL and raw metadata identifies an `Enum` target/name, but the report's identity category is `RAW_CANDIDATE_METADATA`, not an exact indexed UObject identity.
- Nested ByteProperty rows: 139. +0x70 contains 45 file-backed non-NULL raw Enum target candidates and 94 NULLs; raw metadata only, no semantic promotion.
- All 405 nested EnumProperty +0x70 pointers are non-NULL and file-backed, but none resolve to the CP32 canonical FField index, CP38 nested FField index, or exported Reflection type index. The report records 405 unique unresolved addresses, one per source row. File-backed is not FField proof.
- Critical coverage limitation: the canonical CP50 +0x70 summary reports `missing_slot=4858`. CP37's source metadata did not include a `candidate_pointer_targets` entry for canonical EnumProperty +0x70. Consequently `CANONICAL_ENUMPROPERTY_PLUS_0x70_NUMERIC_CLASS_MATCHES=0` is not evidence that no underlying-property pointer exists; it means no such slot was available to this offline audit.
- The +0x78 EnumProperty ElementSize distribution is not an underlying numeric-property classification; do not use it to infer the +0x70 target class.
- No FField member names or flags were promoted. `FPropertyLayoutValidated=NO` remains.

### Next bounded investigation

Prepare CP51 as a targeted, read-only materialization:
1. Use CP32/CP37 canonical EnumProperty addresses and CP38's 405 nested EnumProperty addresses as the only source objects.
2. Read exactly qword +0x70 from those source FFields in the existing core. For nested records, compare the direct core read with CP38's saved raw +0x70 pointer.
3. For each distinct non-NULL target address, reuse CP15/CP19 FField header/class/name validation. Record vtable/class descriptor status, FFieldClass/name, raw Owner tag/pointer, and whether the target is already canonical/nested/UObject.
4. Classify owner relationships only from observed raw values: exact parent FField (tag 0), UObject owner (tag 1), other FField, NULL, or unresolved. Do not assume the target's Owner must be the parent.
5. Do not follow the target's child pointers or any secondary pointer. Preserve every raw candidate and every failure.
6. Keep the existing core read-only; no new capture, live process, IDA, or game writes. This is a narrow materialization of known addresses, not a broad FField scan.

CP51 must explicitly retain all canonical and nested rows, including NULL, unmapped, UOBJECT, invalid signature and incomplete descriptor outcomes. Only a consistent cross-population relationship may support a semantic interpretation of EnumProperty +0x70.

**CP50: COMPLETE for its stated offline scope. Roadmap item 2 remains OPEN; UFunction/item 3 is still blocked.**
