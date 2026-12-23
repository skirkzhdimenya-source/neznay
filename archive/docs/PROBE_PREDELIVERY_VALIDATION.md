# Probe pre-delivery validation standard

**Status: mandatory for every future Silver Palace Terminal probe.**

Purpose: the user must not be used as the integration-test environment for defects that can be detected before a command is delivered. A successful `py_compile` and a handful of helper-level tests are necessary but never sufficient.

## 1. No command before the preflight is complete

Do not provide a user-run Terminal command until all applicable gates below have passed against the exact immutable source and runner commits that the command will download.

If the assistant cannot execute a required check in its available environment, say so plainly and do not describe the probe as preflight-passed. Prefer a runner that performs all remaining deterministic tests automatically before touching real user data. Do not disguise an unperformed test as a pass.

## 2. Required test layers

### A. Pin and static integrity
- Fetch the current `main`, source, every imported dependency, runner and relevant worklog.
- Pin exact immutable commits and expected Git blob hashes in the runner.
- Verify that the source commit/blob in the runner equals the intended tested source.
- Run `py_compile` on every Python file the runner will execute or import.
- Inspect imports, entrypoints, CLI defaults, output paths and every external process boundary.

### B. Unit and semantic regression tests
- Test positive, negative, boundary, duplicate, missing, ambiguous and malformed cases.
- Every previously observed production failure becomes a permanent regression test. Do not remove or weaken it when changing implementation.
- Test relationships using deliberately distinct synthetic values. Never let a test pass merely because two adjacent fields happen to contain equal or zero values.
- Test class-scoped identity explicitly: equal names in different owners must be disambiguated by the owner/Outer relationship.
- Verify aggregation separately from row classification; a correct row result can still be corrupted by a bad histogram or gate.

### C. Exact CLI / entrypoint integration
- Run the same executable entrypoint that the user will invoke, not only imported helper functions.
- Supply arguments with the same Python types produced by `argparse` and the same defaults/relative paths.
- Exercise success and failure exits, report creation, JSONL/CSV row counts, overwrite refusal, missing inputs and malformed inputs.
- Validate that a failure before row processing cannot leave a partial or misleading success report.
- Validate that the runner propagates probe status once, and that logs distinguish probe failure from archive failure.

### D. SQLite integration fixtures
- Build temporary disposable SQLite fixtures using the exact table names, column names, data types, manifest schema and metadata shapes consumed by the probe.
- Run the same read-only connection path (`mode=ro`, `PRAGMA query_only=ON`) used in production.
- Verify every queried column against `PRAGMA table_info`; do not infer schema columns from an older exporter or a different database version.
- Include at least one successful fixture with known expected output, plus missing-column, empty/malformed metadata, dangling owner, duplicate identity and nested-parent failure cases where relevant.
- Assert that the database remains unchanged and that every row count/gate matches the fixture's known expected values.
- If the full probe requires huge real datasets, keep the production checks, but test the extraction/aggregation pipeline on a reduced fixture that preserves the exact consumed schema and relationships.

**A real-database reconnaissance step is required before implementing a new SQLite consumer.** First inspect the producer code, then write a separate read-only scout that opens the user's existing database with `mode=ro` and `PRAGMA query_only=ON`; inventories `sqlite_master`, `PRAGMA table_info`, indexes, manifests, row counts and `quick_check`; and samples the actual JSON structures/NULL/status combinations the consumer will use. This scout is the first user-side run for that data source. Its report and terminal log are archived automatically. The SQLite database itself stays on the user's Mac; uploading it to GitHub is not required. Only after inspecting the scout report may the main consumer be implemented. Synthetic fixtures remain regression tests, not a substitute for this step.

### E. External runner / GitHub archive simulation
- Exercise the runner with a fake `gh` executable or injected process adapter. Do not rely on manual inspection of the happy path.
- Cover authenticated and unauthenticated states, new path (expected 404), already-existing identical file, conflicting existing file, successful upload, immediate readback, transient 404 then success, permanent 404, non-404 API failure and byte mismatch.
- Expected pre-upload 404 must be reported as `NOT_FOUND=EXPECTED`, not as a failed upload.
- Verify root layout, unchanged `j.txt`, complete recursive tree behavior and separate `PROBE_EXIT_STATUS` / `GITHUB_ARCHIVE_STATUS`.
- Verify report, rows, terminal log and finalization receipt behavior independently. A failed probe must still preserve its actual output without claiming probe success.

### F. Exact handoff check
Before sending the user command:
- Re-read the exact source and runner at their immutable commit URLs.
- Compare the runner's source/dependency commit and blob pins with those files.
- Confirm the exact output path names, database defaults and overwrite behavior.
- Confirm the command is one copyable block and uses the exact tested runner path.
- Record which tests actually ran, their case count, and any tests that remain unrun.

## 3. Reuse user-side results; don't make the user repeat heavy work

- Once a costly extraction has produced an archived machine-readable artifact, later classification, filtering, grouping or gate corrections must consume that artifact rather than re-reading the full source database.
- Repeat a full user-side probe only when the extraction logic or input contract itself changed and the saved artifact cannot answer the question.
- If only the report classifier or aggregation is wrong, correct it and reprocess the saved output locally. Never ask the user to repeat a full scan merely to validate a changed status label or histogram.
- When a user run exposes a defect, first preserve the raw result, then add a regression test for the exact failure, fix it, and verify the fix on saved artifacts/fixtures before delivering another command.

## 4. Regression cases from CP66/CP67

These cases are mandatory examples for future reflection probes:

| Failure found in user run | Required preflight prevention |
|---|---|
| CP37 query used nonexistent `canonical_type_ref` instead of actual `super_struct_ref` | Exact `PRAGMA table_info` fixture and schema guard |
| FField FName read from Owner slot +0x10 instead of FName pair +0x20 | Header fixture with distinct Owner, Next and FName words; assert each offset independently |
| CP67 CLI passed `str` to CP66 function requiring `Path` | Invoke actual CLI entrypoint with parsed string paths |
| Same FName in several classes was treated as globally ambiguous | Five-owner fixture with identical FName pair, one direct `Outer` per row, other-owner collisions retained |
| Reuse histogram counted unrelated global candidates | Separate exact-pair candidate histogram from direct-owner target-reuse histogram |
| New-file 404 was logged as an error before successful upload | Fake `gh` test for expected not-found, transient readback and successful byte comparison |

## 5. Handoff rule

A probe is **NOT READY** until A–F pass or every unavailable check is explicitly called out and the user is not asked to perform an avoidable validation cycle. No "it compiles, try it" handoffs. The standard is intended to reduce user reruns, not add another manual command for the user. For Silver Palace Core SDK Explorer, this checklist must be used together with [DEVELOPMENT_RELIABILITY_PROTOCOL.md](DEVELOPMENT_RELIABILITY_PROTOCOL.md); the contract-first reconnaissance gate takes precedence over writing the analyzer.

## 6. Persistent local archive gate

Every future probe must preserve a durable local copy in `~/SilverPalace_Core_SDK_Archive/` in addition to the GitHub copy. `/tmp` is staging only and must never be the sole location of a source, machine-readable result, report, terminal log or receipt.

Before handoff, the exact output files must be copied under the persistent root with repository-relative paths, then checked by byte size, SHA-256 and Git blob SHA-1 after local readback. The GitHub archive must independently pass the existing remote readback check. The runner must print both `LOCAL_ARCHIVE_STATUS=VERIFIED` and `GITHUB_ARCHIVE_STATUS=SUCCESS`; if either fails, archival is incomplete and temporary staging must not be cleaned automatically.

Existing files with different bytes are conflicts: never overwrite or delete them silently. The persistent archive is never pruned by probes. For previously archived CP artifacts, use `archive/source/tools/core_sdk_explorer/mirror_cp_artifacts_from_github.py` to reconstruct the local mirror from one immutable GitHub commit without rerunning the probes. For the deliberately unuploaded CP37/CP38/CP80 SQLite inputs, use `archive/source/tools/core_sdk_explorer/preserve_local_only_sqlite_inputs.py` to copy verified originals into `local-only/sqlite/`; never move or upload them. The 11.7 GB raw core remains at its existing local-only path and is not duplicated. See `SILVER_PALACE_LOCAL_ARTIFACT_RETENTION_POLICY.md`.
