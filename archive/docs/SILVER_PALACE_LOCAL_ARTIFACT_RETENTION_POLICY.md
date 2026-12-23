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

These are not ordinary probe outputs and must never be copied into the GitHub repository:

| Input | Existing source on Mac | Expected bytes | Expected SHA-256 |
|---|---|---:|---|
| CP37 SQLite | `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite` | 998,715,392 | `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0` |
| CP38 SQLite | `~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite` | 53,800,960 | `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd` |
| CP80 SQLite | `~/SilverPalace_SDK_FField_Layout_Model_CP80_20261223_124229_60625.sqlite` | 257,830,912 | `292fdf60b64be0f7998992ac9139986e00a29309974af5e9cdaad327d93cd97e` |
| Raw core dump | `~/sp.multikey.core` | 11,733,532,672 (last confirmed) | Not pinned in this policy |

The CP37, CP38 and CP80 paths, sizes and hashes above come from their real run outputs, not filename guesses. The SQLite inputs must be copied (never moved) to:
`~/SilverPalace_Core_SDK_Archive/local-only/sqlite/`

Use `archive/source/tools/core_sdk_explorer/preserve_local_only_sqlite_inputs.py`. It verifies each original against the pinned byte size and SHA-256, checks free space, copies only missing databases, verifies the copied bytes and local readback, refuses conflicts, writes `local-only/LOCAL_INPUTS_MANIFEST.json` and never uploads or deletes anything. Run `--dry-run` before the first copy.

The raw core dump is already a separate large local-only input and must remain at its existing non-temporary location. Do not duplicate its ~11.7 GB payload merely to populate the artifact mirror. Before using it in a future probe, verify that the path still exists and confirm its current size. Do not upload it to GitHub.

Their existing locations must be verified from the user's actual machine before any script refers to them. Do not invent paths, move them, or upload them to GitHub. The derived, non-SQLite JSONL exports and reports may be mirrored if they are already in the repository. CP37/CP38/CP80 SQLite and the raw core are queried only by user-run local Terminal commands; the user supplies the relevant stdout/report for analysis.

## Current repository inventory snapshot

At main commit `20059d7ad6e7db374880eae17928b80ff00da9d9`, the recursive Git tree was complete (`truncated=false`, 753 entries). A filename/path scan found 435 CP-tagged blobs (CP27–CP84 naming range), totalling 97,892,256 bytes:

| Category | Files |
|---|---:|
| Source / runners / tests | 99 |
| Documentation | 50 |
| Reports / terminal logs / receipts / structured report outputs | 278 |
| Primary files under `archive/data/` | 7 |
| Root-level CP evidence | 1 |

The seven primary `archive/data/` exports are CP29, CP32, CP37, CP38, CP39, CP41 and CP80. Some additional machine-readable results, such as JSONL files, are stored under reports. Not every CP number has a separate data export; some CPs are source-only, documentation-only or report-only.

This is a repository snapshot, not proof that all those files are already present on the user's Mac. The first local mirror run is still required.

## Important boundaries

- Never overwrite historical CP reports to change their original status. Add a dated supplement instead.
- Never relabel `CP84_STATUS=COMPLETE_REVIEW_REQUIRED` as PASS because the five exceptions were explained as CDOs.
- Keep the five confirmed UFunction-class CDOs in the general Reflection inventory; exclude them from callable-UFunction parameter analysis using `ObjectFlags & 0x10`.
- Reverse `UClass.ClassDefaultObject` pointer validation remains a Stage 4 UClass task, not a blocker for the five CDO identities already established by `RF_ClassDefaultObject`.
