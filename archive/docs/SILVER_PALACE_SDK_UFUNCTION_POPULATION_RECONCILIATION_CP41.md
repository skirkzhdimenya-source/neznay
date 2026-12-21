# Silver Palace Core SDK Explorer — UFunction population reconciliation CP41

## Purpose

CP41 is an offline, population-wide reconciliation of the committed CP32 canonical SDK and CP39 UFunction header survey. It converts the broad CP39 correlations into one row per UFunction with explicit statuses and exceptions. It does not read the core, inspect IDA, scan instructions, or change prior datasets.

## Pinned implementation and inputs

Implementation:
- Source path: `archive/source/tools/core_sdk_explorer/reflection_catalog_ufunction_population_reconciliation_cp41.py.gz`
- Immutable source commit: `0bc9c5d9a33ef7a072edb98b1bd2b6fac0b55890`
- Compressed source Git blob: `eb27e009fc0ab6867efde2a20f0eda9238ee1158`
- Compressed bytes: 6,352; SHA-256: `70f4a41889c62ff140b4497a68bef348022e258ce3c246c870bb105e0035f306`
- Expanded Python source: 17,790 bytes; SHA-256: `03cc1217bafcc24e75a24dac6512a37fa4b18617316f37d24f70f052387f551a`
- Standard-library-only Python; self-test: 5/5 PASS; syntax compilation: PASS.

Pin the following data inputs to commit `0bc9c5d9a33ef7a072edb98b1bd2b6fac0b55890`:
- CP32 canonical SDK: `archive/data/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz`; 15,191,073 bytes; SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`; Git blob `8d90ba2217e911cb7416ca0c815a93bc12446e81`.
- CP39 UFunction survey: `archive/data/SilverPalace_SDK_UFunction_Header_Survey_CP39_20261221_103305.jsonl.gz`; 3,129,643 bytes; SHA-256 `bb2348f0571d318fcea8a740965bd8e207fe670b4b29a5dae1a9e1deee061987`; Git blob `f0c7e3624f91a6c9765b9d6f9ce0908acbe33ce5`.

The CP37 property-reference and CP38 nested-FField sidecars remain provenance/context only. They are deliberately not merged into direct ChildProperties counts: nested container children are not direct UFunction child fields.

## Reconciliation

- **+0xB4:** raw U8 versus number of direct child fields with raw +0x38 candidate bit 7. Missing flag data makes membership incomplete; zero-field and zero-bit-7 cases are separate statuses.
- **+0xB6:** compare against (1) CP39-compatible partial maximum over every direct child field with valid candidate offset and size; (2) strict all-direct-field extent, comparable only when every field has a valid extent; and (3) bit-7-only extent, comparable only when candidate membership and every selected extent are complete. Each function row includes missing/out-of-range candidates, duplicate starts/ranges, overlap pairs and ends above 0xFFFF.
- **+0xB8:** compare with candidate bit-10 fields; distinguish no bit-10 field with raw 0xFFFF, no bit-10 field with another value, one candidate field, invalid offset, multiple candidates, and match/mismatch. 0xFFFF remains an unconfirmed sentinel candidate.
- **+0xB0:** preserve raw eight bytes and little-endian U8/U16/U32/U64 views/distributions.
- **+0xD8:** preserve raw qword, carry CP39 target classification, derive an IDA EA candidate only for MAIN_IMAGE_EXEC using the CP35 slide 0x4D0000, and group exact target addresses by frequency. No target is semantically classified as native thunk, exec thunk, Blueprint VM or shared dispatcher based on shape/frequency alone.

The CP41 sidecar contains a manifest, 23,141 UFunction reconciliation rows (including 53 aliases), 53,057 canonical direct-child field rows, and exact +0xD8 target-group rows. CP32/CP39 record schemas, counts, canonical/alias mappings, field identities/order/owners and raw candidate scalar values are hard gates.

## Run and archive behavior

The one-block macOS Terminal invocation downloads this immutable source and both pinned input datasets, verifies sizes and SHA-256, expands/compiles the source, runs its self-test, executes the reconciliation, then archives the gzip sidecar under `archive/data/` and the report plus complete terminal log under `archive/reports/probes/` on `main` using the existing authenticated `gh` session. It verifies Git blob SHA and byte-for-byte readback for each upload, the unchanged `j.txt` blob, exact root entries `archive/` and `j.txt`, and a non-truncated recursive tree.

Expected local names are timestamped:
- `SilverPalace_SDK_UFunction_Population_Reconciliation_CP41_<tag>.jsonl.gz`
- `SilverPalace_SDK_UFunction_Population_Reconciliation_CP41_<tag>.txt`
- `SilverPalace_SDK_UFunction_Population_Reconciliation_CP41_Terminal_<tag>.txt`

No output from the actual full-population CP41 run exists yet. The local development self-test is not a substitute for the Mac run or its archived report.

## Semantic limits

CP41 is a data integrity / population reconciliation pass, not semantic proof. It must not promote `NumParms`, `ParmsSize`, `ReturnValueOffset`, `UFunction::Func`, CPF bit names, FProperty member names, or +0xD8 dispatch classes. `FPropertyLayoutValidated=NO` remains unchanged.


## CP41 checksum-pin correction — 2026-12-21

The first Mac attempt (run tag `20261221_120103`) correctly stopped before analysis because the CP41 source and launcher's expected CP32 SHA-256 were mistyped: one `8` was missing before `e65`. The dataset itself was not corrupt.

Canonical CP32 input as read back from GitHub:
- 15,191,073 bytes.
- SHA-256: `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`.
- Git blob: `8d90ba2217e911cb7416ca0c815a93bc12446e81`.
- CP39's actual run report independently records the same `CP32_INPUT_SHA256`.

The immutable initial CP41 compressed source remains preserved at commit `0bc9c5d9a33ef7a072edb98b1bd2b6fac0b55890`, blob `eb27e009fc0ab6867efde2a20f0eda9238ee1158`. Its incorrect pin is corrected at execution by this verified patch utility:
- `archive/source/tools/core_sdk_explorer/cp41_input_checksum_pin_fix.py`
- Commit: `9ad30cb425194dd3a8e90c20353975403b92ef79`
- Blob: `c68166ac414288de7359335f12617fd550d01fe1`
- It requires exactly one old hash occurrence, compiles the patched source, and requires effective source SHA-256 `d81d8be3757cb04ca1171d8e04e2666eca5541d52698e5489090db8bc3afb2c8` (17,791 bytes).

First-attempt archival:
- Terminal log: `archive/reports/probes/SilverPalace_SDK_UFunction_Population_Reconciliation_CP41_Terminal_20261221_120103.txt`
- Git blob: `c47ed76aa09c036c56e96e9bc241158ba9dc764c`
- GitHub readback: VERIFIED.
- CP41 data/report were not created, because the input preflight exited with status 1 before running the probe.

The user's pasted terminal excerpt is preserved separately as a normalized Chat Receipt under `archive/reports/probes/`; it is not represented as a byte-identical local Terminal log. The next launch should reuse the already downloaded CP32/CP39 files in `/tmp/SilverPalace_CP41_20261221_120103/`, apply the immutable checksum patch, then compile/self-test/run CP41. Do not redownload or rewrite CP32/CP39. No CP41 population result exists yet.
