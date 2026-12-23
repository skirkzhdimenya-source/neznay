# Silver Palace Core SDK Explorer — persistent local artifact retention

**Status: mandatory for future CP runs and offline SDK work.**

## Why this exists

Several historical runners used paths such as `/tmp/SilverPalace_...` for downloaded inputs, generated reports and intermediate exports. On macOS, `/tmp` is temporary storage and may be cleaned. A GitHub copy protects an artifact remotely, but it does not guarantee that the same file remains on the user's Mac.

The repository currently contains a substantial CP archive, but the local copies of every historical result have not been verified. In particular, the CP32 file used by the CP84 runs was under `/tmp/sp_cp84_20261223_162123/`; the CP80 SQLite input is outside `/tmp` in the user's home directory.

## Canonical persistent local mirror

Use this root on the user's Mac:

```text
~/SilverPalace_Core_SDK_Archive/
```

Mirror repository-relative paths beneath it. Examples:

- `~/SilverPalace_Core_SDK_Archive/archive/data/...`
- `~/SilverPalace_Core_SDK_Archive/archive/reports/probes/...`
- `~/SilverPalace_Core_SDK_Archive/archive/reports/ida/...`
- `~/SilverPalace_Core_SDK_Archive/archive/source/tools/core_sdk_explorer/...`
- `~/SilverPalace_Core_SDK_Archive/archive/docs/...`

This directory is the persistent local archive. It must not be placed under `/tmp`, a cache directory, an app container or an automatically purged build directory. Do not automatically delete files from it.

## Required order for every future probe

1. **Temporary staging is allowed.** Downloads, partial outputs and intermediate working files may use a unique `/tmp` directory.
2. **Persist before cleanup.** Before declaring a run complete or removing its temporary work directory, copy the exact source/dependencies, machine-readable exports, final report, full terminal log and finalization receipt into the canonical local mirror.
3. **Preserve exact bytes.** For every copied artifact, record byte size, SHA-256 and Git blob SHA-1. Read the local destination back and verify the size and both hashes against the source.
4. **Archive remotely.** Upload the same exact bytes to the canonical GitHub path using the existing automatic archive workflow. Read the remote file back and verify its Git blob, size and byte identity.
5. **Report both copies separately.** The final output must include `LOCAL_ARCHIVE_STATUS=VERIFIED`, exact local paths and hashes, plus `GITHUB_ARCHIVE_STATUS=SUCCESS` and remote Git blob/readback results.
6. **Fail closed.** If the local persistent copy fails, do not report the complete archival workflow as successful. Do not silently leave the only copy in `/tmp`.
7. **No automatic deletion.** The persistent archive is never pruned by a probe. Temporary staging may be deleted only after local and GitHub copies have both been verified.

The local mirror is additive. If a destination already exists and its Git blob differs from the expected artifact, stop and report a conflict; do not overwrite or delete the user's copy.

## Backfilling historical CP artifacts

Historical `/tmp` files cannot be assumed to still exist. Backfill only from verified GitHub blobs; do not re-run expensive CP probes just to recreate a file that is already archived remotely.

The read-only mirror utility is:

`archive/source/tools/core_sdk_explorer/mirror_cp_artifacts_from_github.py`

It:
- pins one immutable `main` commit before downloading;
- enumerates all CP-tagged blobs in the recursive Git tree and refuses a truncated tree;
- downloads from immutable raw GitHub URLs using GET only;
- verifies each file against the Git blob SHA-1 and byte size;
- writes under `~/SilverPalace_Core_SDK_Archive/` while preserving repository paths;
- verifies the local file after writing;
- creates `MANIFEST.json` with the source commit, paths, sizes, Git blobs and SHA-256 values;
- is idempotent for already-correct files, refuses conflicting files and never deletes anything.

Use `--dry-run` first to see the selected file count and total bytes. The mirror utility copies GitHub artifacts only; it cannot recover anything that was never committed to GitHub.

## Inputs that deliberately remain outside GitHub

These are not ordinary probe outputs and must not be copied into the GitHub repository:

- CP37/CP38 SQLite databases: remain as local inputs on the Mac.
- CP80 SQLite database: remains as a local input on the Mac.
- The large core dump and other raw captures: remain local; they are not part of the CP artifact mirror.

Their existing locations must be verified from the user's actual machine before any script refers to them. Do not invent paths, move them, or upload them to GitHub. The derived, non-SQLite JSONL exports and reports may be mirrored if they are already in the repository.

## Current repository inventory snapshot

At main commit `e2c52e962c1488631d2155b6792b0a4e8514280e`, the recursive Git tree was complete (`truncated=false`, 748 entries). A filename/path scan found 433 CP-tagged blobs (CP27–CP84 naming range), totalling 97,880,293 bytes:

| Category | Files |
|---|---:|
| Source / runners / tests | 98 |
| Documentation | 50 |
| Reports / terminal logs / receipts / structured report outputs | 277 |
| Primary files under `archive/data/` | 7 |
| Root-level CP evidence | 1 |

The seven primary `archive/data/` exports are CP29, CP32, CP37, CP38, CP39, CP41 and CP80. Some additional machine-readable results, such as JSONL files, are stored under reports. Not every CP number has a separate data export; some CPs are source-only, documentation-only or report-only.

This is a repository snapshot, not proof that all those files are already present on the user's Mac. The first local mirror run is still required.

## Important boundaries

- Never overwrite historical CP reports to change their original status. Add a dated supplement instead.
- Never relabel `CP84_STATUS=COMPLETE_REVIEW_REQUIRED` as PASS because the five exceptions were explained as CDOs.
- Keep the five confirmed UFunction-class CDOs in the general Reflection inventory; exclude them from callable-UFunction parameter analysis using `ObjectFlags & 0x10`.
- Reverse `UClass.ClassDefaultObject` pointer validation remains a Stage 4 UClass task, not a blocker for the five CDO identities already established by `RF_ClassDefaultObject`.
