# Universal Silver Palace Core SDK Explorer

## U7 unified entrypoint

Run the full read-only pipeline for both reference builds with one command:

```bash
python3 archive/source/tools/core_sdk_explorer/universal_core_sdk_explorer.py \
  --case "1.0.0.31=~/sp.multikey.core" \
  --case "1.0.0.41=~/sp.multikey_1.0.0.41_full.core" \
  --regression
```

The runner executes U1 Core Reader, U2 Build Detector, U3 UObject/FName Scanner, U4 Registry revalidation against the profile's pinned golden dataset, U5 Reflection Catalog, U6 UEnum Inventory, and U6 SDK Preview. The external build version must be supplied explicitly: the shared Mach-O UUID does not encode the content version.

The regression option accepts exactly one .31 and one .41 case. It does not infer a build version from the core filename, UUID, or slide.

## Diagnostic runs

Run one stage against one core with the same profile/identity checks:

```bash
python3 archive/source/tools/core_sdk_explorer/universal_core_sdk_explorer.py \
  --case "1.0.0.31=~/sp.multikey.core" \
  --only-stage U2
```

Valid stage selectors: U1, U2, U3, U4, U5, U6_ENUM, U6_SDK.

For standalone U6_SDK, pass explicit same-core --catalog and --enum-inventory paths. For standalone U5, --registry may be supplied; otherwise the pinned profile Registry is used. Stage-only runs are diagnostic execution, not U7 dual-build acceptance.

## Outputs and archive

The run creates unique folders:

- Data: archive/data/SilverPalace_Core_SDK_U7_<RUN_ID>/
- Reports: archive/reports/probes/SilverPalace_Core_SDK_U7_<RUN_ID>/
- Local mirror: ~/SilverPalace_Core_SDK_Archive/U7_<RUN_ID>/

Every stage has an individual report. The aggregate report lists each case, stage status, report path, SDK Preview hashes, read-only constraints, and known limitations.

The U6 exporter enforces the pinned byte count and SHA-256 only when the input path is the canonical golden U5 Catalog for that build. A newly generated run-scoped Catalog is not expected to reproduce an old gzip byte stream across Python/zlib versions; it is instead subjected to the full catalog schema, row, relationship, Registry, and same-core identity validation. The report records `U5_CATALOG_FIXTURE_VALIDATION` so the applicable gate is explicit.

The Preview JSON can exceed the 50 MiB individual GitHub file limit. The runner preserves its original bytes in the local mirror, writes a deterministic gzip copy for GitHub, verifies decompressed byte count and SHA-256, then removes only the oversized uncompressed repository copy. Other oversized data artifacts are preserved in the local mirror and marked LOCAL_ONLY_OVERSIZE. No source core is copied into the archive.

After the run, archive the terminal log and a finalization receipt in the report folder and in the matching local mirror. Inspect the aggregate before accepting the U7 run. The user's Terminal wrapper is responsible for adding and pushing the run's source-independent output folder, terminal log, and receipt to main.

## Safety and scope

- Core files are opened read-only by the existing U1-U6 modules; the orchestrator records the core's device/inode/size/mtime/ctime before and after each case.
- No new core capture, process attachment, live-memory read, game-memory write, IDA modification, or SQLite access is performed.
- U4's regenerated Registry must byte-match the exact golden Registry pinned in the selected build profile before U5 continues.
- U5, U6 Enum Inventory, and U6 Preview must agree on profile, executable UUID, runtime slide, core path/size/mtime, and source dataset hashes.
- A failed stage is recorded as FAILED with a separate failure report; later stages for that case do not run.
- U6 output remains a reconstruction Preview. GENERATED_HEADER_COMPILER_VALIDATION=NOT_RUN; C++ identifier collision handling is not resolved; unknown/candidate semantics remain explicitly marked.
- The entrypoint does not invoke the final Stage 5 SDK exporter. STAGE5_SDK_EXPORT_AUTHORIZED=NO remains mandatory until U7 receives separate final acceptance.
