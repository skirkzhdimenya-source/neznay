# Silver Palace research workflow for the assistant

**Status:** authoritative operating procedure for game-side research in this repository.  
**Last reviewed:** 2026-12-26.

This document records how the assistant must work with the Silver Palace reverse-engineering material. It supplements, and does not replace, [REPOSITORY_BOUNDARIES.md](REPOSITORY_BOUNDARIES.md), stored at `archive/docs/REPOSITORY_BOUNDARIES.md`. If an older task note or tool README conflicts with this procedure, follow the newer verified evidence and this workflow; correct the stale note before reusing its commands.

## 1. Choose the correct repository before doing anything

- \`skirkzhdimenya-source/neznay\` is for the game itself: extracted game data, tables, assets, schemas, game-content research, World Partition actors, and reports derived from game files.
- \`skirkzhdimenya-source/SpMap\` is exclusively for the BigMap dylib: dylib sources/snapshots, build artifacts, runtime logs, and reports about dylib behavior.
- Do not copy game research or extracted game data into SpMap. Do not put dylib code, runtime logs, or dylib-specific reports in neznay.
- For IDA reports, use the already established \`$HOME/neznay/archive/source/tools/map_asset_inventory/chest_probe/ida/send_ida_report.sh\` transfer helper. Do not invent a replacement or ask the user to commit IDA output manually.
- BigMap runtime logs belong in \`SpMap/logs/runtime/\` and must be captured with the existing \`tools/capture_bigmap_runtime_log.sh\` helper. Invoke it with \`bash\` because its executable bit is not set. Report a log as saved only after the helper confirms the commit and push.


## 1A. Existing local workstation map — read before every task

**Inventory snapshot:** 2026-12-27, approximately 14:10 Europe/Brussels. This is a verified snapshot from the user's read-only terminal output, not a promise that every path will remain unchanged. Before every local operation, verify the exact path and current status. This section exists so future work reuses the established workspace instead of creating another one.

### Canonical repositories and local checkouts

| Local path | Role | Observed state |
|---|---|---|
| `~/neznay` | Canonical game-data and game-research repository | Git `main`, HEAD `a451f643ff6f90fab3f7ea97bbb3556002bbefb9`; 501 untracked local files at inventory time. Never mass-stage; stage exact task files only. |
| `~/SpMap` | Canonical BigMap dylib repository | Git `main`, HEAD `2b220754fc988abc88a7ba5689969eac9ce2f225`; tracked tree clean and zero untracked files at inventory time. |
| `~/SilverPalaceAutoMap` | Older local checkout of the same SpMap remote; **not** the canonical checkout | HEAD `19094bf6b3a90ab15ef6b950475df8d4aad05624`, 304 commits behind `~/SpMap`; 74 untracked local files, mainly prior Lua decompilation/research outputs. Preserve all 74; do not delete, reset, overwrite, move, or bulk-copy them. |
| `~/SilverPalaceAutoMap.before_git.20261225_005906` | Pre-Git backup of the older checkout | 972 KB, no root Git repository observed. Preserve; inspect before any reuse. |
| `~/SilverPalaceBigMapDylib` | Existing BigMap source/build staging workspace, including `Bridge/` and build outputs | 7.6 MB; no root Git repository; nested `Deps/Dobby/.git`. SpMap's canonical source tree is `~/SpMap/src/`; do not recreate or duplicate the Bridge tree for ordinary edits. Existing local build scripts may still depend on Bridge paths, so inspect before changing paths. |

### Existing game-research and reverse-engineering workspaces

| Local path | Existing purpose / known contents | Rule |
|---|---|---|
| `~/SilverPalaceMapInventory` | 6.1 GB local game-map inventory and probe workspace. Contains existing `chest_probe/`, Safe Puzzle probes and projects, map/UI exports, Lua decompiler checkout under `tools/lua-decompiler-feef0240/`, and build outputs. | Reuse the relevant existing source/project/output locations. It is not a root Git repo. Do not create another map-inventory or chest-probe workspace. |
| `~/SilverPalace_IDA` | 3.0 GB IDA database workspace; includes `SilverPalaceClient_renamed.i64`. | Preserve the database and use the established IDA report-transfer helper from this workflow. |
| `~/SilverPalace_Core_SDK_Archive` | 1.2 GB local SDK archive with U6/U7 archive snapshots and `local-only/` research outputs, audit inputs, logs and SQLite material. | Preserve existing archive versions and local-only evidence. Do not regenerate or replace them without a specific reason. |
| `~/SilverPalaceHUD` and `~/SilverPalaceHUD-run.sh` | Existing older standalone macOS HUD and its launcher. | Deliberate legacy exception: game-side/legacy HUD material remains in `neznay`; do not confuse it with the newer in-process BigMap HUD in `SpMap`. |
| `~/CUE4Parse` | Existing CUE4Parse source checkout, pinned for this work to `a7e32148515693b0ec6debe4ca69141e2ca8b78c`. | Preserve the local ACL submodule modification. The 2026-12-27 status showed the ACL submodule at `414689d5cff4286a7898487a46dc5e48005d38da-dirty`; do not reset, clean, update, or replace it casually. |
| `~/sptool` | Existing local .NET tool project with `Program.cs`, project file and build outputs. | Inspect and reuse before making another exporter or CLI project. |
| `~/SilverPalace_Map_Tile_Axis_Lua_Probe.py`, `~/SilverPalace_Map_Tile_Layout_Probe.swift`, `~/SilverPalace_Map_Tile_Layout_Probe.txt` | Existing map-axis/layout probe and its output. | Read these before creating any replacement map-layout probe. |
| `~/sp_live_world_actor_probe` | Existing live-world actor probe source/file. | Inspect before writing another live-world probe. |

### Existing Python environments and key/core utilities

- Existing environments: `~/keyenv` and `~/silverpalace-venv` (Python 3.15.2; PyCryptodome and `Crypto.Cipher.AES` import successfully), and `~/sp-scan-venv-312` (Python 3.12.2; PyCryptodome available). Reuse a suitable existing environment; do not create another venv or install a duplicate dependency without checking these first.
- Existing home-level key/core scripts include `~/export_verified_keys.py`, `~/findkey.py`, `~/scan_multikey.py`, `~/scan_multikey_all.py`, `~/scan_multikey_targets.py`, and `~/scancore.py`. Inspect the existing script and its current arguments before proposing a replacement. Do not assume its output paths exist.
- The previously authoritative captured core for version 1.0.0.41 is `~/sp.multikey_1.0.0.41_full.core` (11,599,642,624 bytes; its identity/profile were verified for 1.0.0.41 work). It is now a version-specific historical core, not a 1.0.0.46 dump. On 2026-12-31 the user reported that the installed game reached 1.0.0.46 through an in-game resource download without reinstalling from the App Store. A matching 1.0.0.46 core has not been captured or verified. Preserve the .41 core as historical evidence; do not relabel it as .46 or use it for .46 validation. `~/sp.multikey_1.0.0.41.core` (10,956,800 bytes) and `~/sp.multikey.core` (11,733,532,672 bytes, older 2026-12-18 dump) remain distinct historical files and are not substitutes for .46 validation.
- Four standalone root-level SDK SQLite files were observed: `SilverPalace_SDK_FField_Layout_Model_CP80_20261223_124229_60625.sqlite`, `SilverPalace_SDK_Navigator_CP34_20261221_080718.sqlite`, `SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite`, and `SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite`. A filename search under `SilverPalace_Core_SDK_Archive` and `SilverPalaceMapInventory` found no same-name copies at that time. Preserve these files.

### Known malformed path left by an earlier assistant command

The user's home directory contains a malformed literal-shell-expansion directory, observed as:

`~/${TMPDIR:-/tmp}/spbigmap_v43_r3_prepare_20261225T184834Z-12864/`

It contains four files: `SPBigMapGlobalHUD_base.mm`, `SPBigMapGlobalHUD_base.h`, `patch_v43_bulk_hud_integration_v2.py`, and `fix_and_validate_v43_source.py`. The two source files and two scripts had no same-basename matches in the inspected `~/SilverPalaceBigMapDylib` and `~/SpMap` trees. This path is an existing user-data location; preserve it. Do not create more paths with shell-variable fragments, and do not delete or relocate these files unless the user explicitly directs it after review.

### Workspace invariants — mandatory

1. **Do not create new arbitrary folders, temporary worktrees, scratch projects, venvs, or duplicate source trees.** This includes `/tmp` and new top-level directories in the home folder. First inspect the established locations above and reuse the exact existing project, script, environment, and output convention.
2. A path appearing in an old script or report is not proof that it exists. Check it. If a referenced output is absent, do not silently recreate the old temporary layout; revise the work to use an existing canonical location.
3. **Do not delete, move, rename, reset, clean, overwrite, or bulk-reorganize any existing user files or directories.** The current task is to continue Safe Puzzle research without cleanup. Preserve the 74 untracked files in `~/SilverPalaceAutoMap`, all archive/IDA/map-inventory data, the malformed path above, the CUE4Parse ACL modification, and all core dumps.
4. Never run `git add -A` or stage an entire repository to capture local artifacts. `~/neznay` had 501 untracked files in the inventory snapshot; stage only explicitly selected files required by the current task.
5. Before creating any script or project, search the existing workspace for an equivalent source, helper, build, report, or environment. In particular, reuse `~/SilverPalaceMapInventory/chest_probe/`, `~/SilverPalace_Core_SDK_Archive/local-only/`, `~/CUE4Parse`, and the existing Python environments for applicable safe/key work.
6. This local inventory is a starting map, not authority to assume current contents. Verify exact paths and status immediately before use; update this document only when verified changes are made.

## 2. Start every investigation by checking existing knowledge

1. Read the repository's \`AGENTS.md\` when it exists, then read \`REPOSITORY_BOUNDARIES.md\` and the relevant tool/data README. On 2026-12-26 there was no root \`AGENTS.md\` in neznay.
2. Inspect the current GitHub files, source code, reports, and recent commits before asking the user to locate or export anything. If the required content is already in GitHub, retrieve it directly.
3. Search for previous work by exact filenames, symbols, package paths, coordinates, report names, and commit references. Treat prior investigation results as input evidence, not as permission to repeat the investigation.
4. Verify that every referenced file and output actually exists. A README mentioning an output file does not prove that the file was generated or is present on the user's Mac.
5. Check the relevant source revision and dependency revision before suggesting a build. For source-based CUE4Parse tools, the established checkout is pinned to commit \`a7e32148515693b0ec6debe4ca69141e2ca8b78c\`; stop if the local checkout differs. Do not silently mix project-reference, upstream-source, and NuGet dependency variants.
6. Keep the user's already supplied facts and constraints. Do not ask again for coordinates, file paths, versions, or other details that are already established in the current project context.

## 3. Keep facts, hypotheses, and missing evidence separate

Every report and response must distinguish:

- **Confirmed:** directly supported by a source file, runtime log, successful validation, or repeatable test. Record the exact file, line/range, address, package, commit, or log path.
- **Hypothesis:** plausible but not proven. Give it a confidence level and state what evidence would confirm or reject it.
- **Not found in a particular source:** a bounded negative result. State exactly what was scanned, the filter/radius/container scope, and what was not scanned.
- **Not tested / unavailable:** do not present it as a pass or failure.

Never infer that an actor does not exist merely because it is absent from one table or one diagnostic. Never treat a visual mesh, marker, template, or filename as proof of interaction behavior. For an actor candidate, verify its Blueprint/class, source package/cell, actor instance, transforms, components, and relevant interaction behavior.

Do not claim that a file was created, a command was run, a build passed, a report was transferred, or a commit was pushed unless the corresponding tool/user output confirms it. Cite the exact commit SHA and artifact path when reporting a GitHub change.

## 4. Do not repeat completed work

Before launching a scan, ask internally: what exact unresolved question will this scan answer, and is there already a report that answers it?

- Prefer a narrow read-only check over a whole-container, whole-process, or whole-memory scan.
- Do not recreate, replace, delete, or overwrite existing dumps and valuable outputs. In particular, \`~/sp.multikey.core\` already exists; do not create another core dump or repeat a wide core scan as part of routine map/asset work.
- Do not repeat successful key discovery, process audits, mounted-container inventories, or actor/table scans unless new evidence shows the target build/container/data changed or the prior result is incomplete.
- Do not rerun an expensive scan merely because an old helper still contains that scan. Update or replace the helper first.
- Preserve previous reports and source snapshots. Make changes additive unless the user explicitly asks for destructive cleanup.

## 5. AES key handling — canonical sources and settled results

### Canonical GUID-to-key mapping file

The canonical persistent mapping file is:

\`archive/data/AES_Key.txt\`

A GitHub-side format audit on 2026-12-26 found **343** valid unique GUID-to-32-byte-key records: **342 nonzero GUID entries plus one all-zero GUID (Default) entry**. There were no duplicate GUIDs or malformed non-comment records. This is a snapshot, not a count to hard-code in software.

Rules:

- Always start from the canonical repository file. Preserve every existing mapping; append newly recovered mappings only when actually required.
- The current file format is \`GUID = 64-hex-character AES-256 key\`; comment lines begin with \`#\`.
- Do not use a stale temporary input such as \`/tmp/SilverPalace_AES_Key_All342.txt\` as the source of truth.
- Do not require exactly 342 or 343 entries. Parse all current records dynamically, validate GUID/key lengths and hexadecimal content, reject malformed or duplicate GUID records, and report counts without printing key bytes.
- Require exactly one zero-GUID record for the current known dataset. Treat that entry as the Default key; do not omit it when loading mappings.
- If a legacy helper requires a different input format, first inspect and fix its parser or build a deterministic local adapter from the canonical file. Never manually re-enter keys or silently drop entries.
- Never print, paste into chat, commit to logs, or otherwise expose AES key bytes. Reports may include GUIDs, source-container provenance, mount/validation status, counts, and non-secret fingerprints.

### Zero-GUID Default key — already present and validated

The zero-GUID Default key is **already stored as the zero-GUID record in \`archive/data/AES_Key.txt\`**. It was independently recovered from the installed \`SilverPalaceClient\` Mach-O constant at VA \`0x10A8249F8\`; a dedicated validator successfully checked it with CUE4Parse \`TestAesKey\` against the exact PlayCover \`pakchunk0-extern-iosclient.utoc\` directory index (**PASS**).

Consequences:

- Load the Default key from the canonical zero-GUID record. Do not extract it again from the binary unless the binary changes and validation fails.
- When mounting encrypted IoStore containers, validate the zero-GUID key against the exact known Extern UTOC directory index before submitting it to the provider.
- The zero-GUID entry is distinct by GUID semantics, but it is not absent from the canonical key file and must be included in the parser.
- Do not repeat the broad core-memory candidate scan. The provider callback and exact-container validation already resolved this question.
- If the game binary or target encrypted container changes, revalidate the saved key against the new exact container. Do not restart discovery without evidence that the old result no longer applies.

### Legacy tool warning

Some historical helpers and commands still refer to the 342-entry temporary file or validate a hard-coded count. Those instructions are stale. Do not run them as written until the helper has been updated and source-checked against the canonical file and dynamic-count rules above.

## 6. World actors, World Partition, and the current safe investigation

The target is the **physical in-world safe**, not its map/minimap icon. The user explicitly ruled out icon searches, MapTag searches, chest-icon matching, and treating TemplateID 203 as the answer. Do not return to those avenues.

For physical actor discovery:

- Use the user's already supplied in-game position \`(63577, 98120, 36434)\`; do not ask for it again.
- \`WorldCollectObjTable\` is a collection-object registry, not a complete inventory of all UE world actors. A successful scan with no safe in that table does not mean there is no safe actor in the world.
- The latest collection diagnostic around the supplied position found only two collection-table objects within a 1,500-unit 3D radius (\`200616041\` / TemplateID \`2020016\`, and \`200617009\` / TemplateID \`2020017\`). Neither is confirmed to be the safe. This is a completed bounded scan; do not repeat it without a reason.
- The runtime diagnostic did not scan all world actors, World Partition cell exports, or all actor components.
- The expected \`/tmp/SilverPalace_MainMiddleNear/Actors.csv\` was not present in the inspected local outputs, and no generated Actor inventory was found in the inspected neznay tree. \`ReviewActorInventory.py\` only reviews an existing CSV; it does not generate one. Do not tell the user to run the reviewer until its input exists and has been verified.
- \`SPLockpickingActor\` is only a candidate class from earlier asset exploration, not a confirmed safe class. Keep it as a hypothesis.
- The previously inspected cell \`C5LWPP9V9I7E9ZNNV0CQWBD0D\` and its actor coordinates are from a different area; do not reuse it as the cell for the current safe.
- The saved \`DT_WorldSubRegionDataTable\` geometry maps XY \`(63577, 98120)\` to SubRegionID/BlockID \`100001002006\` through \`QueryMapIDByWorldPosition\`. This is a regional mapping, not a World Partition cell identifier and not proof of the safe's actor identity.
- CUE4Parse API and fixture-test inspection at pinned commit \`a7e32148515693b0ec6debe4ca69141e2ca8b78c\` confirmed the World Partition resolution chain: parent \`UWorld\` → \`ULevel.WorldSettings\` → \`AWorldSettings.WorldPartition\` → \`UWorldPartition.RuntimeHash\` → spatial-grid/runtime-cell references → runtime-cell data bounds and \`LevelStreaming.WorldAsset\`.
- The focused read-only helper at \`archive/source/tools/map_asset_inventory/chest_probe/WorldPartitionSafeCellProbe.cs\` and \`.csproj\` has been run successfully on the user's Mac once. The first run completed on 2026-12-26 at 19:34:47 for the supplied target. It used the canonical \`AES_Key.txt\` dynamically, validated the zero-GUID Default entry against the exact Extern UTOC, mounted 12 VFS readers, indexed 187,967 virtual files, resolved the parent \`SP_OW_Main\` world and its spatial hash, found 16,871 runtime cell references (all loadable, none unresolved), selected 391 cells (379 with bounds containing the target), loaded 389 cell worlds, and scanned 2,531 typed \`AActor\` objects. Two cell references had no \`LevelStreaming.WorldAsset\` path. The probe excluded paths containing \`1.0.0.33-001\`, did not inspect process memory/core, and did not search map icons/MapTag.
- The first report is not a negative result for the physical safe. Within a 6,000-unit radius, the typed-AActor list contained \`MobileOnly_PostProcessVolume_Room_05\` (234.14 units) and \`StaticMeshActor9\` (1,225.49 units), plus three Bellboy \`Opendoor\` animation props at 4,561–4,995 units. None is confirmed as the safe. More importantly, target-containing cell \`4EBJUCKSBGF2VQB4K58V320WV\` had 62 \`ULevel.Actors\` indices but only one object loaded as \`AActor\`; cell \`3HXNH23TTOIH1CHV4RP3O2Z8D\` had 30 indices but only two typed \`AActor\` objects. The first helper silently skipped all non-\`AActor\` and failed references; it also did not print the StaticMesh asset path for \`StaticMeshActor9\`. This is a confirmed limitation, not evidence that the safe is absent.
- The corrected follow-up source revision \`3b62daa7e06ef5a2e223af719b0bfdf68f83bd11\` updates the same helper to load actor indices as generic \`UObject\`, record their resolved export/class/type and any failures for small target-containing cells, attempt root transform extraction from those objects, and print StaticMesh/SkeletalMesh asset paths for typed actor hits. It also narrows semantic-name matching to avoid substring false positives such as \`BlockVehicle\` and \`Opendoor\`. The first attempted build found a duplicate legacy cell-summary fragment; the final source revision removed it and restored the enclosing cell-loop brace. This corrected source has been statically reviewed against CUE4Parse API \`a7e32148515693b0ec6debe4ca69141e2ca8b78c\`, but has not yet passed a fresh build/run on the user's Mac. Build with \`CUE4PARSE_SKIP_NATIVE=true\`; the actor scan does not decompress ACL animation tracks. The helper no longer uses pbcopy or the clipboard. This is game-side World Partition research, so its report belongs in the canonical ~/neznay/archive/reports/probes/ directory and must remain in neznay, not SpMap. The current source defaults to that canonical reports directory and refuses to create a missing output directory. Do not follow the older README command that creates ~/SilverPalaceMapInventory/world_partition_safe_probe/; do not run mkdir for this task. That workstation inventory predates the GitHub archive migration: the old local ~/neznay/automap-transfer/ path may remain in an existing checkout until it is pulled, but the canonical repository report destination is now ~/neznay/archive/reports/probes/. Sync ~/neznay with git pull --ff-only before using updated output defaults. Keep the existing SilverPalaceMapInventory workspace and CUE4Parse checkout; do not create duplicate paths. Preserve the existing CUE4Parse checkout and its dirty ACL submodule modification.
- The helper selects cells whose recorded bounds contain the target plus up to 12 nearest cells with valid bounds. If no bounded cells are available, it must not substitute arbitrary cells or treat the result as a negative actor search.

- The inclusive V2 audit completed on 2026-12-27 at 13:39:57 with all versions enabled (including Normal-1.0.0.33-001): 1,393/1,393 containers registered, 1,323 mounted VFS readers, 70 unloaded readers, 38 SafeIDs total, 37 found, and only 11144502 not found in the provider index. It serialized 37 exports from 39 package matches; 24 root rotations came from asset properties and 13 remained unresolved. The audit did not perform manual reader mounts or exact-GUID AES tests; 69 readers had no AES mapping and 61 unique GUIDs were missing. Therefore DA_Puzzle_11144502 is not proven absent from the installed content: the report's negative result is bounded by the readers for which package paths could be indexed.
- Comparing the 37 extracted safe-asset locations with the already supplied player position (63577, 98120, 36434) identifies SafeID 11264504 at (63651.574, 98103.805, 36336.355) as the nearest extracted safe asset, approximately 123.93 units away. This is a promising nearby candidate, not proof that its placed actor is the physical safe being investigated.
- A corrected local validation on 2026-12-27 at 13:55:59 revisited only the eight remaining candidate offsets from the existing 1.0.0.41 core; it did not rescan the core. Six Base64 tokens passed fingerprint checks and exact UTOC TestAesKey plus mount validation for older Normal-1.0.0.36 through 1.0.0.40 ArtRes/AnimRes containers (two files each), but none exposed DA_Puzzle_11144502. The two raw candidates failed TestAesKey. The six verified mappings were not merged into archive/data/AES_Key.txt as of this note; the local merge stage failed because the default Python lacked Crypto, despite existing working environments being available. Do not claim these six are in the canonical AES file or that they solved the missing SafeID.
- The next physical-safe step remains the corrected WorldPartitionSafeCellProbe.cs: derive target-containing World Partition cells from the saved coordinates, load every ULevel.Actors index as generic UObject as well as AActor, and inspect resolved type, root transform, component mesh path, properties, and load failures. This is the next focused run; do not repeat the earlier bounded WorldCollectObjTable scan, the full V2 asset audit, or any core scan without new evidence.

Do not use a static asset/path shortlist as proof of a live actor. A valid next step must derive the relevant cell(s) from the current coordinates or a verified World Partition spatial index, generate/inspect actor exports, and show enough actor/component evidence to classify the safe.

## 7. Scripts and instructions given to the user

- Do not ask the user to run commands just to fetch or inspect files that can be read through GitHub.
- Before instructing a local command, verify the script's current source and its actual arguments. Do not infer behavior from its filename or an old README.
- Give one complete, copyable shell block with exact paths and commands. Avoid fragmented command snippets, guessed paths, redundant checks, and unnecessary broad scans.
- Explain any required local-only step briefly and state what output to return. Do not ask for information already present.
- Never instruct a command that silently overwrites a valuable report, core, source snapshot, or game data. Use a new output path or explicit safeguards.
- Do not make a local build claim when the assistant only inspected source. Clearly separate static source review from a build/run performed on the user's Mac.

## 8. Updating this repository

- Read the current file before editing it. Preserve unrelated content and existing history.
- Keep game-side documentation and tools in neznay; keep dylib-specific files and raw runtime logs in SpMap.
- Prefer a focused document or source change over copying large reports or duplicating data.
- After writing, fetch the exact path back from GitHub and verify its content. Report the resulting commit SHA, changed path, and what was checked.
- Do not claim a push for a GitHub API commit unless the tool returned the resulting commit SHA.

## 9. Related authoritative references

- [Repository boundaries](REPOSITORY_BOUNDARIES.md)
- [Map and actor inventory tool notes](archive/source/tools/map_asset_inventory/README.md) — historical investigation log; see its current-status warning before running old commands.
- [Canonical GUID-to-key mapping file](archive/data/AES_Key.txt)
