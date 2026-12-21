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

The full-population macOS run completed successfully on 2026-12-21 (run tag `20261221_121733`). The actual report and sidecar paths, checksums, population results and next-step decision are recorded below under **Actual full-population result**; the development self-test was followed by the real 23,141-row dataset run.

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


## Actual full-population result — 2026-12-21

Run tag: `20261221_121733`; `CP41_STATUS=COMPLETE`; all pinned inputs and the corrected effective source passed fingerprint checks; the self-test passed 5/5.

### Archived artifacts

- Sidecar: `archive/data/SilverPalace_SDK_UFunction_Population_Reconciliation_CP41_20261221_121733.jsonl.gz`; 2,488,111 bytes; SHA-256 `a2c8767c262e06d3dc77a81fe21ac66bcb4d2358037726312617bdcc2d17fcb1`; Git blob `56727eb2a42da8ea2f4eb83c94648271251286d3`; exact GitHub byte-readback VERIFIED.
- Report: `archive/reports/probes/SilverPalace_SDK_UFunction_Population_Reconciliation_CP41_20261221_121733.txt`; 31,604 bytes; SHA-256 `eb0ad80804944c2b93fb21031382538d8c77d5ca8f658c1807b87e2bc51dc35e`; Git blob `acea566b2118a562230d3fdc02be55b07daf7a5a`; exact byte-readback VERIFIED.
- Terminal log: `archive/reports/probes/SilverPalace_SDK_UFunction_Population_Reconciliation_CP41_Terminal_20261221_121733.txt`; Git blob `07e52b9407c9867f305d88aa7b0d83955dbf621a`; exact byte-readback VERIFIED.

Output records: 1 manifest, 23,141 UFunction rows (23,088 canonical functions + 53 aliases), 53,057 direct-child field rows, and 19,258 +0xD8 target groups including NULL.

### Results

- +0xB4 vs direct-child raw candidate bit 7: 19,675 MATCH; 3,208 MATCH_ZERO_FIELDS; 205 MATCH_ZERO_BIT7. All 23,088 canonical functions are accounted for.
- +0xB6 vs every direct child: 19,140 MATCH; 740 MISMATCH; 3,208 NO_VALID_EXTENT. Strict all-field extent has the same 19,140 / 740 / 3,208 split. Against candidate-bit-7 fields only: 19,675 MATCH; 3,413 NO_BIT7_FIELDS. Therefore the +0xB6 candidate matches the extent of all present/comparable bit-7 fields, while the all-field definition is not interchangeable.
- +0xB8 vs candidate bit 10: 9,882 MATCH_UNIQUE; 13,201 NO_BIT10_FIELD_FFFF; 5 NO_BIT10_FIELD_NON_SENTINEL. The 0xFFFF sentinel hypothesis remains unconfirmed.
- +0xD8: 23,136 non-null executable targets, 5 NULL rows, 19,257 unique non-null addresses. Largest target group is core VA `0x1018BFAE8` / IDA EA candidate `0x1013EFAE8`, 3,784 rows (3,756 canonical + 28 aliases); next groups are `0x104D046BC` (61) and `0x104D04168` (7) in IDA EA. Dispatch semantics remain UNCLASSIFIED.

Raw +0xB0 distributions remain in the report/sidecar without semantic interpretation. No core/IDA/live-memory/game operation or data-set rewrite took place. All semantic promotion flags remain NO: UFunction member names, CPF bit names, NumParms, ParmsSize, ReturnValueOffset, UFunction::Func member name, native dispatch classification and FProperty layout.

The assistant-authored CP32 hash typo in the earlier prepared section has been corrected in this guide; the canonical CP32 SHA-256 is `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`.

### Next step

Use one bounded static IDA trace of the dominant target `sub_1013EFAE8` to establish its receiver/call contract and whether it is a shared parameter/script dispatcher. Do not repeat CP23's broad displacement scan or infer dispatch category from target frequency. Then return to the core structural SDK recovery; no one-function-at-a-time UFunction reconstruction is planned.
