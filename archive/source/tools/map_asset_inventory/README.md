# Silver Palace map and actor inventory helpers

> **Current operating procedure:** See [ASSISTANT_WORKFLOW.md](../../../../ASSISTANT_WORKFLOW.md). This file is a historical investigation log; commands below must be checked against the current source before reuse.
>
> **Important correction (2026-12-26):** Do not run legacy commands that depend on `/tmp/SilverPalace_AES_Key_All342.txt` or a hard-coded 342-entry key map. The canonical source is [`archive/data/AES_Key.txt`](../../../../archive/data/AES_Key.txt); the current file audit found 343 valid unique GUID:key records. Code must accept the file's current contents dynamically and must never print key bytes. The zero-GUID Default key is already present in the canonical file as one of the 343 records (342 nonzero GUIDs + 1 zero GUID) and has passed exact-container `TestAesKey` validation. Treat it as a distinct key role, not a missing external source. Do not repeat the broad core scan.
>
> The `ReviewActorInventory.py` helper is a reviewer, not an exporter. It cannot create `Actors.csv`; the previously referenced `/tmp/SilverPalace_MainMiddleNear/Actors.csv` was not present in the inspected local outputs or the inspected GitHub tree on 2026-12-26. Generate and verify the actual World Partition actor inventory before invoking the reviewer.

This directory contains read-only helpers for reviewing previously extracted Silver Palace data. The package inventory project is a historical first-pass tool; its active content root is pinned to one downloaded content directory. Do not use it as the next live-content scan without deliberately retargeting and validating that root.

## Current physical safe: coordinate-based World Partition probe

Target position already supplied by the user: \`(63577, 98120, 36434)\`. The saved \`DT_WorldSubRegionDataTable\` maps its XY to regional ID \`100001002006\`; this is not itself a World Partition cell ID.

The probe follows the parent map's actual World Partition runtime hash, loads selected \`LevelStreaming.WorldAsset\` packages, and inspects \`ULevel.Actors\`. The first run (2026-12-26 19:34) loaded 389 cell worlds and scanned 2,531 \`AActor\` objects, but the two smallest target-containing MainGrid cells exposed a major gap: cell \`4EBJUCKSBGF2VQB4K58V320WV\` had 62 actor indices but only one typed \`AActor\`; cell \`3HXNH23TTOIH1CHV4RP3O2Z8D\` had 30 indices but only two typed \`AActor\` objects. The old probe silently skipped the other entries. It found no confirmed safe. Its nearby candidates were a post-process volume and a generic \`StaticMeshActor9\` whose mesh asset was not yet printed. Three semantic-name hits were Bellboy \`Opendoor\` animation props, not a confirmed safe.
 
The current source revision expands every actor index in small target-containing cells through generic \`UObject\` loading, reports unresolved references and class/export names, tries to read root transforms even from generic objects, and emits \`StaticMesh\` / \`SkeletalMesh\` asset paths. It also tightens name matching to avoid substring false positives such as \`BlockVehicle\` and \`Opendoor\`. This is still a static content probe, not proof of the actor currently streamed in the live game. It does not search map icons/MapTag, infer actors from \`WorldCollectObjTable\`, inspect process memory, or create/read a core dump.

Source files:
- \`chest_probe/WorldPartitionSafeCellProbe.cs\`
- \`chest_probe/WorldPartitionSafeCellProbe.csproj\`

The probe reads \`~/neznay/archive/data/AES_Key.txt\` dynamically. The current file includes one zero-GUID Default row; it validates that row with \`TestAesKey\` against the exact PlayCover Extern UTOC before submitting it to the provider. It does not use \`All342.txt\` and never prints key bytes. It registers the eight known Main World map UTOCs plus PlayCover global, Extern, LogicRes, TableData, and Project sources. It intentionally excludes every container path containing \`1.0.0.33-001\`, matching the current research scope.

Download and run using only the already existing workspaces. This task must not create another output directory.

```bash
set -e
PROJECT_DIR="$HOME/SilverPalaceMapInventory/chest_probe"
REPORT_DIR="$HOME/neznay/automap-transfer"
cd "$PROJECT_DIR"
test -d "$PROJECT_DIR"
test -d "$REPORT_DIR"
test -f WorldPartitionSafeCellProbe.csproj
grep -Fq '<TargetFramework>net11.0</TargetFramework>' WorldPartitionSafeCellProbe.csproj
grep -Fq '<ProjectReference Include="../../CUE4Parse/CUE4Parse/CUE4Parse.csproj" />' WorldPartitionSafeCellProbe.csproj
test "$(git -C "$HOME/CUE4Parse" rev-parse HEAD)" = "a7e32148515693b0ec6debe4ca69141e2ca8b78c"
KEY_FILE="$HOME/neznay/archive/data/AES_Key.txt"
test -f "$KEY_FILE"
if [ ! -f WorldPartitionSafeCellProbe.cs ]; then
    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/archive/source/tools/map_asset_inventory/chest_probe/WorldPartitionSafeCellProbe.cs" -o WorldPartitionSafeCellProbe.cs
fi
REPORT="$REPORT_DIR/WorldPartitionSafeProbe_$(date +%Y%m%d_%H%M%S).txt"
test ! -e "$REPORT"
dotnet build WorldPartitionSafeCellProbe.csproj -v:q -p:CUE4PARSE_SKIP_NATIVE=true
dotnet run --no-build --project WorldPartitionSafeCellProbe.csproj -- "$KEY_FILE" "$REPORT"
printf 'REPORT=%s\n' "$REPORT"
```
The project is intentionally built with \`CUE4PARSE_SKIP_NATIVE=true\`: CUE4Parse defines this switch to skip its optional CMake native build. The scanner does not decompress ACL animation tracks. The current source was checked against the pinned CUE4Parse API; the first revision did build and run on the user's Mac, while this expanded actor-index revision still requires a local build and run. The report is saved to the path shown in terminal output; the helper does not use \`pbcopy\` or the clipboard. Transfer completed reports through \`skirkzhdimenya-source/SpMap\` under \`transfer/world_partition_safe_probe/\`, preserving both raw and filtered reports.

## Review the existing World Partition actor inventory

This is a downstream review step, not the current next step until its input exists. It reuses an existing actor CSV; it does not generate one, reopen game containers, inspect the running process, or create a memory dump. The expected CSV was not found in the inspected local outputs or GitHub tree on 2026-12-26.

Expected input:
- \`/tmp/SilverPalace_MainMiddleNear/Actors.csv\`

Download and run:

    mkdir -p ~/SilverPalaceMapInventory
    cd ~/SilverPalaceMapInventory
    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/archive/source/tools/map_asset_inventory/ReviewActorInventory.py" -o ReviewActorInventory.py
    python3 ReviewActorInventory.py /tmp/SilverPalace_MainMiddleNear

Outputs are written to:

- \`/tmp/SilverPalace_MainMiddleNear/ReviewActors/ReviewActors_Report.txt\`
- \`/tmp/SilverPalace_MainMiddleNear/ReviewActors/GameplayActorShortlist.csv\`

The report is copied to the macOS clipboard when \`pbcopy\` is available. Paste the report into the chat for review.

The helper detects columns from the CSV header and prints the detected mapping. If a column is not recognized, the full header is included in the report so the mapping can be corrected without rerunning the expensive archive extraction.

Scores are only a triage aid. A high score is not proof that an actor is a puzzle or reward. Every candidate must be checked against its Blueprint class, source package, cell, component references, serialized transforms, and, where possible, live gameplay.

## Historical package inventory project

- \`MapAssetInventory.csproj\` and \`Program.cs\` perform a broad CUE4Parse inventory pass.
- \`ReviewCandidates.py\` ranks path/name candidates from that inventory.

The source-based CUE4Parse projects use the existing local checkout at `~/CUE4Parse`. The API review for this workstream is pinned to exact upstream commit `a7e32148515693b0ec6debe4ca69141e2ca8b78c` (short ID `a7e32148`). Before building a project that uses a local `ProjectReference`, verify `git -C "$HOME/CUE4Parse" rev-parse HEAD` equals that full commit; stop if the checkout is missing or differs. The `.Upstream.csproj` variants instead require `CUE4PARSE_SOURCE_ROOT`, while projects using `PackageReference` are NuGet-based and must be treated as a separate dependency route. Do not silently mix these variants.
- \`CheckMissingKeys.py\` checks whether selected GUIDs already have entries in macOS Keychain without printing key bytes.
- The current-map key-probe/capture helpers are retained for historical reproducibility only and are not part of the current workflow.
- `CaptureCurrent33Core.sh` is historical only. It now refuses to start when `~/sp.multikey.core` already exists, and it does not delete or replace that file. Do not run it for the current offline SDK work.

AES key-material policy for this project: the user explicitly requires the saved GUID-to-key mappings to remain in `archive/data/AES_Key.txt`. Preserve all existing mappings and append newly recovered mappings when needed; do not delete, redact, or replace previously saved entries. Routine reports should identify keys by GUID, container provenance, mount status, and non-secret fingerprints rather than dumping key bytes.

## Historical: unrelated TreasureChest actor probe (do not run)

The shortlist identified one high-priority candidate: actor name `SkeletalMeshActor_UAID_10FFE083E33E098C02_1707409925`, label `AN_INT_OPW_TreasureChest_02_Close`, in cell `C5LWPP9V9I7E9ZNNV0CQWBD0D`. Its CSV row classifies it as `SkeletalMeshActor`, so this is not yet proof of an interactive chest.

This investigation concerns a different, distant cell and is retained only as historical evidence. Its old `ChestProbe.csproj` / `Program.cs` workflow is obsolete: it hard-codes an unrelated cell, depends on `/tmp/SilverPalace_AES_Key_All342.txt`, and contains a legacy branch that can repeat the broad core scan. **Do not run the commands or old project in this section.** Use the coordinate-based probe above for the current physical safe.

The result must distinguish a visual chest mesh from a gameplay actor/component that actually owns interaction or puzzle behavior. Do not label the chest as interactable unless the actor/class/component evidence supports that conclusion.

### Follow-up: resolve the SkeletalMesh package import

If `SkeletalMesh` / `SkinnedAsset` show an unresolved negative package index, download the refreshed `Program.cs` again and rerun the same command. The target cell is an IoStore Zen package (`IoPackage`), so its import table contains `FPackageObjectIndex` entries rather than classic `FObjectImport` rows. The probe reads the `FFilePackageStoreEntry` from the exact `FIoStoreEntry.IoStoreReader.ContainerHeader` that supplied the already loaded cell; it does not call the provider-wide `TryFindStoreEntry`, which can walk unrelated mounted containers and encounter unrelated or conflicting package-store entries. It first searches each mounted `IoStoreReader.PackageIdIndex` for the imported package ID. If that path/name index has no candidate in a particular reader, it scans the raw `TocResource.ChunkIds` of every registered `IoStoreReader`, including both mounted and unloaded readers (`MountedVfs` and `UnloadedVfs`). This matters because a registered container can remain unloaded and therefore be absent from the mounted path index while its TOC still contains the package chunk ID. Matching `ExportBundleData` chunks are converted to `FIoStoreEntry` values from their exact reader and TOC index. The report separates mounted and unloaded matches and includes per-reader/per-entry scan errors. Optional-segment package chunks are excluded because this import refers to the base package export. It tries candidates in descending `ReadOrder` and matches `ImportedPublicExportHash` against each candidate package's export map. The originating `GameFile` is passed through `DumpObject` into `DumpImport`, so nested imports use the file that actually owns the object being inspected, including a matched mesh export. This avoids relying on the provider's global package-ID index when multiple patch containers may contain the same package ID. The report prints the source container/store-entry index, imported package ID, candidate container paths and read orders, matched export index/name, and the matched export's properties. It accesses the indexed export through the `IPackage` interface because `IoPackage` exposes the shared indexed-export accessor through that interface. That earlier revision was subsequently built and run locally; its first raw-TOC search was limited to mounted readers. The current follow-up includes the unloaded-reader correction described below.


The raw-TOC candidate collection is a `List`, so candidate-count and truncation checks use `.Count` (not array `.Length`). The latest follow-up patch changes the remaining stale `.Length` access; build it before rerunning the probe.


The follow-up raw-TOC resolver scans both mounted and unloaded registered readers. It does not treat `RawTOCChunkCandidates=0` as definitive unless the report also confirms that all registered readers were scanned and shows zero TOC scan errors. `RawTOCUnloadedChunkMatches` and `TARGET_PACKAGE_CANDIDATE Discovery=RawTOC-Unloaded` identify matches found in containers that were not mounted into the provider.

### Follow-up: verify existing AES mappings against the located package container

When a raw-TOC match is found but `LoadPackage` reports `InvalidAesKeyException`, the probe records the candidate container's encryption flag, encryption-key GUID, directory-index availability, encryption method, and whether the provider already has a key for that GUID. If the container has a directory index, it verifies the already supplied AES mappings against that one reader using CUE4Parse's `TestAesKey` check. It reports only matching mapping GUIDs and counts, never AES bytes. A unique verified key is assigned only to that in-memory reader for this probe; ambiguous matches are not assigned. Containers without a directory index are explicitly reported as untestable by this mount-point check.

### Follow-up: resolve the zero-GUID default AES key

The located pakchunk0-extern-iosclient.utoc reports EncryptionKeyGuid=00000000000000000000000000000000. In Unreal, an all-zero GUID is the special Default key path: the engine can request that key through GetPakEncryptionKeyDelegate, rather than treating it as one of the ordinary GUID-labelled secondary keys. Therefore the 342 GUID-to-key mappings do not by themselves prove that the default key is absent. See the Unreal FNamedAESKey API and the Epic example that registers a key named Default with an empty GUID:

- https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Core/Misc/FNamedAESKey
- https://forums.unrealengine.com/t/knowledge-base-primer-loading-content-and-pak-files-at-runtime/536669

The probe contains an exploratory, read-only scan of the existing ~/sp.multikey.core for plausible byte arrays at a few offsets following 16-byte zero runs, followed by CUE4Parse TestAesKey validation against this container. This is only a heuristic candidate generator; it is not a full parser for Unreal's FNamedAESKey or FKeyChain/TMap memory layout. In the 18 December 2026 run it generated 1,475,665 unique candidates, and none passed the directory-index test. This does not prove that the Default key is absent from the core: the actual callback may store, derive, or copy it in another layout. Do not repeat this expensive whole-core scan. The next step is to trace the client's default-key callback in the existing binary/IDA database and inspect only the specific key source or buffer identified there.


### Inspect the zero-GUID Default AES callback in IDA

After the existing-core candidate scan returned no validated default-key candidate, do not repeat that whole-core scan. Use the read-only IDAPython helper \`chest_probe/ida_default_aes_callback.py\` against the open SilverPalaceClient database. It inventories xrefs from strings mentioning Pak/AES/encryption/KeyChain, likely Default strings, matching imported APIs, and named functions. It writes \`/tmp/SilverPalace_DefaultAES_Callback_IDA.txt\` and copies the report to the clipboard. It makes no IDA renames or patches. Review the strongest function xrefs first; the callback may be inlined, statically bound, or use a game-specific delegate registration path, so the script is triage rather than proof of a callback.


### Follow-up: trace the actual IoStore encryption-key route

The first IDA string/xref report was too broad: the generic word `Default` produced unrelated matches, the report truncated the function/symbol inventories, and it did not identify `FEncryptionKeyManager` or `GetPakEncryptionKeyDelegate`. Do not use that report as evidence that the callback or key source is absent.

The Unreal 5.4.4 `FPakPlatformFile::Mount` reference implementation checks `FEncryptionKeyManager::Get().TryGetKey(EncryptionKeyGuid, EncryptionKey)` first. Only if that lookup fails, the GUID is invalid, and `FCoreDelegates::GetPakEncryptionKeyDelegate()` is bound does it enter the Default-key callback path. The public UE 5.5 API documents that callback as `TDelegate<void(uint8[32])>`. This means the binary investigation must separately test (1) a zero-GUID entry in the encryption-key manager and (2) callback registration/source. These are reference implementations and API documentation, not proof that Silver Palace uses the exact same engine revision or code path.

Use the narrower read-only helper `chest_probe/ida_iostore_key_path.py`. Unlike the first pass, it does not search the generic word `Default`; it targets Pak/IoStore/AES engine strings and symbols, records non-function xref locations and their back-references, lists targeted symbol names, resolves crypto-import callsites, builds a function caller/callee graph, and disassembles candidate functions. It does not rename or patch IDA items, attach to the game, inspect the core, or print key bytes.

Download:

    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/95454ed843ae267b6fdc01b6813e0ce23fb28e8f/tools/map_asset_inventory/chest_probe/ida_iostore_key_path.py" -o /tmp/ida_iostore_key_path.py

Then in IDA use File -> Script file and select `/tmp/ida_iostore_key_path.py`. The report is written to `/tmp/SilverPalace_IoStore_KeyPath_IDA.txt` and copied to the clipboard when `pbcopy` is available. The script has been committed and fetched back for content verification; it has not yet been executed inside the user's IDA database. No callback address or AES key is confirmed yet.


IDA 9.4 compatibility fix: the focused helper no longer calls the unavailable `idc.get_segm_class()`. Segment diagnostics use only segment name and address range. The fixed script was fetched back from commit `95454ed843ae267b6fdc01b6813e0ce23fb28e8f` and verified to contain no remaining `get_segm_class` call.


### Follow-up: resolve Pak/IoStore symbol references to actual code

The prior xref report identified useful UE source-path and USTRING symbol labels, but did not follow references from those symbols through their constant records to code. It also truncated full functions at 100 instructions. Use the focused helper `chest_probe/ida_pak_iostore_xrefs.py` next.

This pass reads the actual C/UTF-16 text behind matching IDA names, enumerates every xref to Pak/IoStore/AES/key-related symbols, follows data-record pointer fields to their own xrefs, maps code references to owning functions, and emits longer disassembly. It also fully inspects the two already observed startup candidates `0x104A3DE18` and `0x104A36CC0`. It is read-only and does not attach to the game, inspect memory, scan the core, rename IDA items, or patch the binary.

Download:

    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/95454ed843ae267b6fdc01b6813e0ce23fb28e8f/tools/map_asset_inventory/chest_probe/ida_pak_iostore_xrefs.py" -o /tmp/ida_pak_iostore_xrefs.py

Run it in the existing SilverPalaceClient IDA database with File -> Script file. The report is written to `/tmp/SilverPalace_Pak_IoStore_Xrefs_IDA.txt` and copied to clipboard when `pbcopy` is available. The helper is newly committed; it has not yet been executed in IDA.


### Follow-up: trace the IoStore On-Demand IAS encryption setting

The Pak/IoStore xref report `SilverPalace_Pak_IoStore_Xrefs_IDA.txt` revealed a more specific lead than the generic AES/OpenSSL references: the client contains the UTF-16 strings `IoStoreOnDemand.ini` at `0x10A9A5E14` and `Ias.EncryptionKey=` at `0x10A9A5EC0`. Both are referenced by `sub_1023B9E18` (`0x1023B9E18–0x1023BA954`). A related remote-disable message for the IoStoreOnDemand module points to `sub_1023BAC8C`.

This establishes an IAS/IoStore On-Demand configuration path, but it does not yet prove that `Ias.EncryptionKey` is the Default AES key for `pakchunk0-extern-iosclient.utoc`. The broad report ranked 2,664 functions but emitted full disassembly for only 90, so the config consumer was not disassembled there.

Use the focused read-only helper:

    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/8087453e1ed5867453f52bae940074ad498d92ab/tools/map_asset_inventory/chest_probe/ida_iostore_ias_config_trace.py" -o /tmp/ida_iostore_ias_config_trace.py

In the existing SilverPalaceClient IDA database, select File -> Script file and run `/tmp/ida_iostore_ias_config_trace.py`. It writes `/tmp/SilverPalace_IoStore_IAS_Config_Trace.txt` and copies the report when `pbcopy` is available. It dumps the two candidate functions, their callers and direct call targets, assembly, and Hex-Rays pseudocode when available. It does not rename or patch IDA items, attach to the game, inspect the core, or scan process memory. The helper has been committed and fetched back for content verification; it has not yet been executed in IDA.


### Follow-up: trace the actual Ias.EncryptionKey value consumer

The user's execution of `ida_iostore_ias_config_trace.py` confirmed that `sub_1023B9E18` obtains `Ias.EncryptionKey=` through `sub_10112CCCC`. When the setting is present, it calls `sub_1023BA954(&value)` at `0x1023B9FAC`. The call has no return value check at the callsite, so inspect it as a side-effecting value handler first. The same routine independently reads `Ias.TocUrl=` and validates an `.iochunktoc` URL; do not assume the encryption setting is the TOC URL or that either value is the local container's Default AES key.

Use the next focused read-only helper:

    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/0ced86ca16f6a678ca3cf4c2586495a48c2abd44/tools/map_asset_inventory/chest_probe/ida_iostore_ias_value_trace.py" -o /tmp/ida_iostore_ias_value_trace.py

In the existing SilverPalaceClient IDA database, select File -> Script file and run `/tmp/ida_iostore_ias_value_trace.py`. It writes `/tmp/SilverPalace_IAS_EncryptionKey_Value_Trace.txt` and copies the report when `pbcopy` is available. It dumps `sub_1023BA954` (the value handler), `sub_10112CCCC` (configuration string lookup), and `sub_1023B8BEC` (the IoStoreOnDemand.ini fallback/config loader), including callers, direct calls, disassembly, and Hex-Rays pseudocode when available. It performs no renames, patches, process attachment, core inspection, or memory scan. The helper is committed and fetched back for content verification; it has not yet been executed in IDA.


### Follow-up: trace the IAS key registry and apply guarded HYP_ names

The user's ida_iostore_ias_value_trace.py report shows that sub_1023BA954 splits the Ias.EncryptionKey value on a colon, requires exactly two fields, parses the first as a GUID, parses the second as a 32-byte key, rejects an all-zero GUID, and dispatches the pair through an object virtual method at vtable offset +0x68. This is an IAS GUID-key registration/dispatch path candidate, not proof of the Unreal zero-GUID Default key route. The separate manager accessor and the meaning of the +0x68 method still need confirmation.

Use chest_probe/ida_iostore_key_manager_trace.py for the next focused pass. It first applies five guarded function labels in the open SilverPalaceClient IDA database, then dumps the parser helpers, manager/registry candidates, callers/callees, relevant strings, symbol names, and the indirect virtual-call site.

The five proposed names all retain the required HYP_ prefix:

- 0x1023BA954 → HYP_IAS_ParseAndDispatchGuidKey
- 0x1023B9E18 → HYP_IoStoreOnDemand_ProcessConfig
- 0x1023B8BEC → HYP_IoStoreOnDemand_ParseConfigEntry
- 0x1023BAC8C → HYP_IoStoreOnDemand_CheckSuspendAndProcessConfig
- 0x10112CCCC → HYP_Config_QueryStringSetting

The rename routine is deliberately conservative: it first verifies ImageBase 0x100000000, requires an exact function start, and renames only if the existing name is IDA's default sub_<EA>. It leaves every existing custom/user name untouched. All proposed labels retain HYP_ until independently confirmed. The script changes IDB names only; it does not patch bytes, attach to the game, read live process memory, or inspect/scan a core.

Download:

    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/f29205dfde951fbf299c7f61efc5783e2edbe1f7/tools/map_asset_inventory/chest_probe/ida_iostore_key_manager_trace.py" -o /tmp/ida_iostore_key_manager_trace.py

In the existing SilverPalaceClient IDA database, use File → Script file and select /tmp/ida_iostore_key_manager_trace.py. The report is written to /tmp/SilverPalace_IoStore_KeyManager_Trace.txt and copied to the clipboard when pbcopy is available. Review the initial GUARDED IDA FUNCTION RENAMES section to see which names were applied or skipped, then inspect the manager accessor and +0x68 virtual-call target evidence in the rest of the report.


### Follow-up: inspect the IAS GUID-key registry APIs and subscriber dispatch

The user's `j.txt` report from `ida_iostore_key_manager_trace.py` confirms that all five earlier HYP_ renames were applied. The report also exposes a registry-like chain behind the IAS GUID:key parser:

- `sub_10110BC9C` returns a guarded global object at `0x10D1E4560`. The IAS parser passes that object, a 16-byte GUID and a 32-byte key to `sub_10110B55C`.
- `sub_10110B55C` hashes the 16-byte GUID, checks the table for an existing GUID, inserts the `{GUID, key}` pair through `sub_10112598C` on a miss, then iterates registered objects and calls their virtual method at vtable offset `+0x68` with the GUID and key. The registry implementation and exact object interface are still not identified.
- `sub_1010EAE64` returns a separate guarded global at `0x10D1DF708`; the parser also walks a list associated with this object and calls `+0x68` on entries. The relationship between these two global objects is not yet established.
- `sub_100F9F588`, previously selected as a possible registry update helper, is a generic array/object cleanup routine with thousands of callers. Do not assign it a key-manager-specific name.

Importantly, `sub_1023BA954` explicitly rejects an all-zero GUID before reaching the registry. Thus the IAS `GUID:key` configuration path is for nonzero GUID keys and cannot directly supply the Default key required by the target zero-GUID container. It may still be a related registration/notification framework, but it is not proof of `FEncryptionKeyManager` or the Default-key callback.

Use `chest_probe/ida_iostore_registry_api_trace.py` for the next focused pass. It applies guarded HYP_ names to the GUID-key singleton accessor and store/notify routine, then inspects `sub_10110B414`, `sub_10110B79C`, `sub_10110B93C`, `sub_10112598C`, both guarded global accessors, their callers, and xrefs to the two global objects/guards. It also examines the two known `+0x68` call sites.

Proposed names:

- `0x10110BC9C` → `HYP_IAS_GuidKeyRegistry_GetSingleton`
- `0x10110B55C` → `HYP_IAS_GuidKeyRegistry_StoreAndNotify`

The rename logic verifies ImageBase `0x100000000`, exact function start, and that the current name is exactly IDA's auto-generated `sub_<EA>`; it preserves all existing custom names. New names retain `HYP_`. It changes IDB names only, not bytes or process state.

Download:

    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/c5d5a0acdb0b2a04eb0fad5f503e286c84e9eeb0/tools/map_asset_inventory/chest_probe/ida_iostore_registry_api_trace.py" -o /tmp/ida_iostore_registry_api_trace.py

In the existing SilverPalaceClient IDA database, select File → Script file and run `/tmp/ida_iostore_registry_api_trace.py`. The report is written to `/tmp/SilverPalace_IoStore_Registry_API_Trace.txt` and copied when `pbcopy` is available. The script has been committed; run it in IDA before treating the new proposed names as applied.


### Follow-up: zero-GUID key material discovered during registry initialization

The user's `SilverPalace_IoStore_Registry_API_Trace.txt` report reveals a materially new path in `sub_10110B414`, the constructor reached from the GUID/key registry singleton initializer:

- It obtains a second singleton through `sub_1010EAF38`.
- It checks a virtual method at vtable offset `+0x38`.
- It calls another virtual method at `+0x60` with a 32-byte output buffer.
- It checks all eight 32-bit words of that buffer and proceeds only when the 32-byte value is nonzero.
- It creates an all-zero 16-byte GUID and calls `HYP_IAS_GuidKeyRegistry_StoreAndNotify` with that GUID and the 32-byte value.
- It then obtains the subscriber-list singleton through `sub_1010EAE64` and registers the registry object as an observer through `sub_10110B79C`.

This is the first concrete code path seen so far that supplies 32 bytes under the all-zero GUID. It is a strong candidate for the container's Default AES key path, but the provider's identity and the source of the bytes are not yet established. Do not claim the actual container key has been recovered until the provider implementation/value is verified against the target encrypted container.

Separate comparison path: `sub_104FF9480` logs `RegisterPakKey` diagnostics, parses a GUID and a 32-byte value, rejects a zero GUID, notifies subscribers, then stores accepted nonzero-GUID entries. This explains why the normal Pak registration route does not itself populate the zero-GUID entry. Keep it separate from the initialization-time provider route.

Added `chest_probe/ida_iostore_default_key_provider_trace.py` (commit `eda628c2e9c39797c15365553dcfbe5756431693`). It proposes guarded HYP_ renames for:
- `0x10110B414` → `HYP_IAS_GuidKeyRegistry_InitializeDefaultKey`
- `0x1010EAF38` → `HYP_IAS_KeyMaterialProvider_GetSingleton`
- `0x104FF9480` → `HYP_Pak_RegisterNonzeroGuidKey`

The script inspects the provider accessor, its initialization thunk/callers, vtable call sites `+0x38` and `+0x60`, the 32-byte value's insertion path, the subscriber list, the explicit `RegisterPakKey` comparison path, and the likely key-table insertion helper. All new names remain HYP_. Existing custom IDA names are protected by exact `sub_<EA>` checks and an ImageBase check of `0x100000000`.

Download:

    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/eda628c2e9c39797c15365553dcfbe5756431693/tools/map_asset_inventory/chest_probe/ida_iostore_default_key_provider_trace.py" -o /tmp/ida_iostore_default_key_provider_trace.py

Run in the existing SilverPalaceClient IDA database using File → Script file and select `/tmp/ida_iostore_default_key_provider_trace.py`. The report is saved to `/tmp/SilverPalace_IoStore_DefaultKey_Provider_Trace.txt` and copied with `pbcopy` when available. The script has been committed but has not yet been executed in IDA.


### Follow-up: provider singleton initializer and consumer tracing

The user's `SILVER PALACE IOSTORE DEFAULT KEY PROVIDER TRACE` report confirms the guarded accessor `HYP_IAS_KeyMaterialProvider_GetSingleton` returns the address `0x10D1DF698`, guarded by `0x10D1DF418`. Its initialization thunk is `0x107C06444` (target still needs to be followed). Two non-constructor functions also call the provider accessor: `sub_10237E650` and `sub_10238D078`; the latter also calls the GUID/key registry accessor. The provider implementation and the code constructing its object/vtable are not yet resolved.

Important correction to the interpretation: `sub_10110B414` calls virtual method `+0x60` with a 32-byte output buffer, checks the output for nonzero content, then stores it under an all-zero 16-byte GUID. This confirms the zero-GUID value is obtained through the provider interface, but not yet that the bytes are an AES key or that they match the encrypted IoStore container. Do not mark recovery complete before container validation.

Added `chest_probe/ida_iostore_provider_init_consumers.py` (commit `e33a6ead8cd1400bb33f36c2827447aec10ecc62`). It traces the provider-init thunk and dynamically follows its branch target, compares the adjacent subscriber-list initializer, dumps the two provider consumers plus other GUID/key registry callers, inspects references to `0x10D1DF698` and its guard, and captures focused callsite disassembly. It also proposes guarded HYP_ renames for the provider static-init thunk, subscriber-list accessor, and registry observer-registration helper; existing custom names are preserved and the ImageBase guard must match `0x100000000`.

Download:

    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/e33a6ead8cd1400bb33f36c2827447aec10ecc62/tools/map_asset_inventory/chest_probe/ida_iostore_provider_init_consumers.py" -o /tmp/ida_iostore_provider_init_consumers.py

Run in the existing SilverPalaceClient IDA database using File → Script file and select `/tmp/ida_iostore_provider_init_consumers.py`. Report: `/tmp/SilverPalace_IoStore_Provider_Init_Consumers.txt`. The script is committed but not yet executed in IDA. Continue excluding `1.0.0.33-001`; do not create a new core or repeat the wide core scan.


### Follow-up: identify the provider's lazy object creation path

The latest user-posted `j.txt` confirms that the provider accessor `HYP_IAS_KeyMaterialProvider_GetSingleton` only returns the address of pointer storage `0x10D1DF698`. Its guarded static initializer `sub_109E6D61C` clears that pointer and adjacent state `0x10D1DF6A0`, registers `sub_1010EAF70` with `__cxa_atexit`, and completes the guard. It does not construct the provider object or populate key material.

The report also exposes `sub_1010ECB74` as the only other function with direct references to `0x10D1DF698` (read/address references at `0x1010ECBA0`, `0x1010ECBA8`, `0x1010ECBC8`, `0x1010ECBEC`, and `0x1010ECC2C`), making it the highest-priority candidate for pointer retrieval or lazy construction. The new focused helper dumps it, the cleanup callback `sub_1010EAF70`, secondary initializer `sub_109E6D790`, exact data xrefs, and the zero-GUID IoStore mount consumer `sub_10238D078`.

Added `chest_probe/ida_iostore_provider_lazy_factory_trace.py` at commit `79330383e5ef1178d73e3e6b24d59243ddb4aab0`. Download and run in IDA:

    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/79330383e5ef1178d73e3e6b24d59243ddb4aab0/tools/map_asset_inventory/chest_probe/ida_iostore_provider_lazy_factory_trace.py" -o /tmp/ida_iostore_provider_lazy_factory_trace.py

Select `/tmp/ida_iostore_provider_lazy_factory_trace.py` using File → Script file. Report: `/tmp/SilverPalace_IoStore_Provider_Lazy_Factory_Trace.txt`. This helper makes no IDB renames, patches, process attachment, live-memory reads, or core scans.


### Follow-up: resolve concrete zero-GUID provider vtable methods

The provider wrapper at `qword_10D1DF698` is initialized by `sub_1010ECB74` from `InitFunc_83958` (`0x107D15AF8`, callsite `0x107D15B34`). It installs final vtable `off_10B60ED38`, stores a helper result and the caller's `a1` at object offsets `+0x10`/`+0x18`, and is not itself the AES key derivation routine. Confirmed consumers call vtable `+0x38` to test availability and `+0x60` to write a 32-byte buffer. The new helper inspects these slots and traces their concrete implementations.

Added `chest_probe/ida_iostore_provider_vtable_trace.py` at commit `cc3a468edc5be5fe6da8be8cdb586801a8eae2b7`. Download and run in IDA:

    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/8f8abb8438d6c17260480a0543fbaedac3cf9768/tools/map_asset_inventory/chest_probe/ida_iostore_provider_vtable_trace.py" -o /tmp/ida_iostore_provider_vtable_trace.py

Then use File → Script file… and select `/tmp/ida_iostore_provider_vtable_trace.py`. Report: `/tmp/SilverPalace_IoStore_Provider_VTable_Trace.txt`.


Correction: `ida_iostore_provider_vtable_trace.py` does not rename IDA functions or modify the IDB; it only reads disassembly/data and writes the report/clipboard.


### Follow-up: trace the concrete zero-GUID provider callback

The latest IDA report resolves the final provider wrapper vtable:

- `+0x38` points to `sub_1010FCD80`, which always returns `1`.
- `+0x60` points to `sub_1010FCF78`, which invokes the callback stored at wrapper object offset `+0x18`, passing the caller's output buffer.
- `InitFunc_83958` passes `sub_107D14EBC` to `sub_1010ECB74`, which stores it at `+0x18`.

Thus `sub_107D14EBC` is the concrete callback that fills the provider's 32-byte output buffer. Its implementation still needs to be traced; the AES-256 Default key is not yet recovered.

Added `chest_probe/ida_iostore_provider_callback_trace.py` at commit `7f44f9760b5aa6c1ab77d7db7673b07c0a2c2041`. Download:

    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/7f44f9760b5aa6c1ab77d7db7673b07c0a2c2041/tools/map_asset_inventory/chest_probe/ida_iostore_provider_callback_trace.py" -o /tmp/ida_iostore_provider_callback_trace.py

Then use IDA → File → Script file… and select `/tmp/ida_iostore_provider_callback_trace.py`. Report: `/tmp/SilverPalace_IoStore_Provider_Callback_Trace.txt`. The helper does not rename functions or modify the IDB, attach to the process, read live memory, or scan the core.


### Follow-up: verify the embedded zero-GUID Default material against the exact container

The provider callback `sub_107D14EBC` copies a fixed 32-byte constant from `__const` at VA `0x10A8249F8` into the provider output buffer. The dedicated validator reads that constant directly from the installed Mach-O, then tests it with `IoStoreReader.TestAesKey` against `pakchunk0-extern-iosclient.utoc`. It prints only a SHA-256 fingerprint, never key bytes.

Do not run the previous `ChestProbe.csproj` / `Program.cs` for this zero-GUID test: its no-match branch performs the already completed wide core scan. Use the isolated project instead; it explicitly excludes the existing `Program.cs`:

    cd ~/SilverPalaceMapInventory/chest_probe
    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/archive/source/tools/map_asset_inventory/chest_probe/DefaultKeyProbe.csproj" -o DefaultKeyProbe.csproj
    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/e6b8f128dc10419456260d95195c6a1e29fd4ea0/tools/map_asset_inventory/chest_probe/DefaultKeyProbe.cs" -o DefaultKeyProbe.cs
    dotnet run --project DefaultKeyProbe.csproj

The validator checks only the exact target UTOC name under the two known installed Paks roots and skips any path containing `1.0.0.33-001`. A `Directory-index validation: PASS` is the required confirmation; the fingerprint by itself is not evidence that the container key is correct. The helper has been committed and fetched back for content verification; it has not yet been built or run on the user's Mac.


### Validator correction: avoid registering the target UTOC twice

The first run stopped before AES validation because it found two reader instances. The cause was calling `RegisterVfs(utocPath)` after `Initialize()`, even though `Initialize()` already scans/registers archives in the provider root. The current validator no longer registers the UTOC a second time; it matches the reader by full file path and reports mounted/unloaded counts. It also tests every exact-path match instead of assuming there can be only one reader object.

Only replace the validator source and run it again from `~/SilverPalaceMapInventory/chest_probe`:

    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/057c481ecc07c4a456a06887d2f09f50c1663969/tools/map_asset_inventory/chest_probe/DefaultKeyProbe.cs" -o DefaultKeyProbe.cs
    dotnet run --project DefaultKeyProbe.csproj

The previously downloaded `DefaultKeyProbe.csproj` does not need to change. The new output should include `Exact-path matching IoStore readers`, individual `Reader[n] directory-index validation` results, and the final `Directory-index validation: PASS/FAIL`. It still does not run the old broad probe/core scan, nor inspect `.33` content.


## Zero-GUID Default AES key validation and mounting

`chest_probe/DefaultKeyProbe.csproj` is the isolated project for validating the embedded zero-GUID Default AES material. It reads the 32-byte constant from the installed Mach-O at VA `0x10A8249F8`, prints only its SHA-256 fingerprint, finds the exact `pakchunk0-extern-iosclient.utoc`, and verifies the key with `IoStoreReader.TestAesKey`. It excludes paths containing `1.0.0.33-001`.

A successful `Directory-index validation: PASS` confirms the key for that exact encrypted container. To mount it, the probe uses `provider.SubmitKey(new FGuid(0), key)`. Do not replace this with direct `reader.AesKey = key` followed by `provider.Mount()`: CUE4Parse's normal `Mount()` path skips encrypted readers when `CustomEncryption` is null.

The current probe checks that the exact reader is mounted, resolves package ID `0xB8370B8A4A333DA8` through `IoStoreReader.PackageIdIndex`, and, for this non-indexed package, falls back to matching its `ExportBundleData` chunk in `TocResource.ChunkIds`. It constructs the corresponding `FIoStoreEntry` using the exact reader and TOC index, passes that `GameFile` to `provider.LoadPackage`, and checks the package export map for public export hash `0xB442F028C4D9B907`. CUE4Parse source signatures for `PackageIdIndex`, `TocResource.ChunkIds`, `FIoChunkId`, `FIoStoreEntry`, and `LoadPackage(GameFile)` were checked against revision `a7e32148`; the revised probe still requires a local build and run.

Run from `~/SilverPalaceMapInventory/chest_probe`:

```bash
curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/archive/source/tools/map_asset_inventory/chest_probe/DefaultKeyProbe.cs" -o DefaultKeyProbe.cs
dotnet run --project DefaultKeyProbe.csproj
```

Do not use the older `ChestProbe.csproj` for this isolated check because its historical no-match branch can perform the already completed wide core scan. Do not inspect or process `.33` content; do not create another core dump.

### Export the resolved treasure-chest SkeletalMesh to GLB

The validated actor import resolves to the `USkeletalMesh` export `SK_PD_INT_Box_A_Metal_02` in package `/Game/ArtRes/EnvRes/OpenWorld/PeerageDistrict/Interaction/Reward/PD_INT_Box/Meshes/SK_PD_INT_Box_A_Metal_02`. The user-run package probe confirmed one exact match for `ImportedPublicExportHash = 0xB442F028C4D9B907`.

Use the separate `ChestMeshExport.csproj` project. It references both the already-used CUE4Parse project and the matching `CUE4Parse-Conversion` project. It mounts only the installed top-level Paks directory, resolves the same zero-GUID key, verifies the same package ID and export hash, requires the export to deserialize as `USkeletalMesh`, then asks CUE4Parse-Conversion to export binary glTF (GLB). Material export is disabled for this first geometry pass; the output is written below `~/SilverPalaceMapInventory/chest_probe/mesh_export`.

Run:

```bash
cd ~/SilverPalaceMapInventory/chest_probe
curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/archive/source/tools/map_asset_inventory/chest_probe/ChestMeshExport.csproj" -o ChestMeshExport.csproj
curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/e8a564358bd8f89d4accaec44e384fdccbc913fd/tools/map_asset_inventory/chest_probe/ChestMeshExport.cs" -o ChestMeshExport.cs
dotnet run --project ChestMeshExport.csproj
```

The exporter prints the chunk compression method, the deserialized export type, and exact GLB output paths. The source/API signatures were checked against CUE4Parse revision `a7e32148`; this new conversion project has been committed and fetched back for source verification, but it has not yet been built or run on the user's Mac. If export fails, preserve the complete `MESH_EXPORT_ERROR` output for diagnosis. This helper does not scan process memory, read the core, or inspect the excluded `.33` content. The user has now run this exporter successfully: the package resolved to `USkeletalMesh` export `SK_PD_INT_Box_A_Metal_02`, and one GLB was written to `~/SilverPalaceMapInventory/chest_probe/mesh_export/SilverPalace/Content/ArtRes/EnvRes/OpenWorld/PeerageDistrict/Interaction/Reward/PD_INT_Box/Meshes/SK_PD_INT_Box_A_Metal_02.glb`. This first output has geometry but no exported materials; it has not yet been visually inspected or committed as a binary file.



`provider.SubmitKey` applies a zero-GUID key to every unloaded VFS reader registered with that GUID in the provider root, not just the target UTOC. The validation output reports the number of readers mounted by that call and the exact target reader's mounted state. In the first successful mount run, 16 zero-GUID readers were mounted and one remained unloaded; the target `pakchunk0-extern-iosclient.utoc` was among those mounted. This is in-memory provider state only.


## Main World map image extraction — live source containers

The earlier `SilverPalace_MainMapProbe.txt` identified 99 `Texture2D` exports named `SP_OW_Main_HLOD1_256m_599m_L0_X..._Y..._Mobile_Texture_BaseColor`, with 84 unique X/Y coordinate pairs. These HLOD BaseColor textures are candidates to inspect; they are not yet a confirmed full-map background or a correctly aligned atlas.

### Live source confirmed from process reads and UTOC inventory — 2026-12-19

A corrected 30-second `fs_usage` trace recorded 16 data-read events from these Main World split containers:
- `Normal-1.0.0.1-006/pakchunk11-mapswpsp_ow_main_n_to_z-iosclient.ucas` — 4 reads.
- `Normal-1.0.0.1-010/pakchunk8ae-mapswpsp_ow_main_eight_and_nine-iosclient.ucas` — 1 read.
- `Normal-1.0.0.1-009/pakchunk8ad-mapswpsp_ow_main_six_and_seven-iosclient.ucas` — 3 reads.
- `Normal-1.0.0.1-011/pakchunk8ac-mapswpsp_ow_main_four_and_five-iosclient.ucas` — 8 reads.

The subsequent on-disk inventory confirmed eight complete UTOC/UCAS pairs selected for the map provider:
1. `Normal-1.0.0.1-001/pakchunk8ab-mapswpsp_ow_main_two_and_three-iosclient.utoc`
2. `Normal-1.0.0.1-005/pakchunk10-mapswpsp_ow_main_a_to_m-iosclient.utoc`
3. `Normal-1.0.0.1-005/pakchunk13-mapswp-iosclient.utoc`
4. `Normal-1.0.0.1-006/pakchunk11-mapswpsp_ow_main_n_to_z-iosclient.utoc`
5. `Normal-1.0.0.1-008/pakchunk8aa-mapswpsp_ow_main_zero_and_one-iosclient.utoc`
6. `Normal-1.0.0.1-009/pakchunk8ad-mapswpsp_ow_main_six_and_seven-iosclient.utoc`
7. `Normal-1.0.0.1-010/pakchunk8ae-mapswpsp_ow_main_eight_and_nine-iosclient.utoc`
8. `Normal-1.0.0.1-011/pakchunk8ac-mapswpsp_ow_main_four_and_five-iosclient.utoc`

The provider also registers the installed PlayCover `global.utoc`. The current helper registers only those eight explicit UTOC paths plus `global.utoc`; it does not recursively register other downloaded directories. It validates the existing 342-entry local AES map, but submits only the five GUIDs proven by the earlier successful MainMapProbe:
`3FEBD8A74EEA2F23693A25AC580E109F`, `9B33EAD742842A7192AC18ADAF5E8CE7`, `63563F404F7B05279A0FF283E7093E3B`, `DFF44F9B4A8BAC7CDCF9BD8667AD5578`, `827A20E9485DE60D67445CA98363F7F1`.
The earlier 10-mounted-VFS / 23,241-indexed-file counts came from a different registered-container set and are historical reference only; the new provider counts must be evaluated from this run.

### Current targeted package diagnostic

Source: `tools/map_asset_inventory/chest_probe/MainMapTextureExport.cs`, commit `92c69a0e3bdf3d030877f29896d27329d481b76c`.
Project file: `tools/map_asset_inventory/chest_probe/MainMapTextureExport.csproj`, unchanged source commit `204bb2002284fa69b9286b15681e0adb9f6afd28`.

Run from the existing `~/SilverPalaceMapInventory/chest_probe` folder:

```bash
set -euo pipefail

cd ~/SilverPalaceMapInventory/chest_probe

curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/204bb2002284fa69b9286b15681e0adb9f6afd28/tools/map_asset_inventory/chest_probe/MainMapTextureExport.csproj" -o MainMapTextureExport.csproj
curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/92c69a0e3bdf3d030877f29896d27329d481b76c/tools/map_asset_inventory/chest_probe/MainMapTextureExport.cs" -o MainMapTextureExport.cs

dotnet run -v:q --project MainMapTextureExport.csproj -- --package-diagnostic
```

This is a diagnostic run, not PNG export. It checks every required UTOC and sibling UCAS, prints the exact container paths and sizes, registers those containers plus `global.utoc`, submits the five known AES GUID mappings, and reports mounted/unloaded VFS counts, indexed-file count, reader names/paths/package-index sizes, candidate `SP_OW_Main.umap` packages, decoded package names, export counts, and matching HLOD BaseColor export names. The `--package-diagnostic` mode intentionally exits before PNG export.

The user has now built and run this provider configuration successfully. The latest report is in repository-root `j.txt` (current blob `092fcf982a5e46a87b15bf08618a895461d1ee33`). It registered all eight explicit map UTOCs plus `global.utoc`, loaded the five known AES mappings, mounted 2 VFS with 7 unloaded, and indexed 4,575 files. It found and loaded one `SP_OW_Main.umap` candidate in `pakchunk13-mapswp-iosclient.utoc`; the package contains 54,797 exports and 84 matching HLOD BaseColor names.

**Important result:** the exported PNGs are individual HLOD surface/material textures, not the in-game world map. Their X/Y suffixes are not proof of geographic raster-tile coordinates. Do not stitch them by those suffixes or use them as the finished map background. This helper inspects the persistent world package only; it has not searched UI packages or assets loaded by the world-map screen.

The screen-open process audit has already been completed. Do **not** repeat it. In the 2026-12-19 08:53:04 +0100, 30-second trace (report committed as repository-root `j.txt` at commit `4a451c7eecf3e9c417e468788fa0d9da726fb6fa`), the user opened the in-game world map and the process generated `RdData[A]` reads from the UIJSON, load-UI sprite/icon, TableData, logicres and extern containers listed below. The next step is to inventory those exact resources, not to collect another process trace.

The user has already inspected the resulting HLOD PNGs: they are individual surface/material textures, not the in-game map background. Do not rerun the exporter without `--package-diagnostic` or stitch these images by their X/Y suffixes.

## Targeted Map UI resource inventory

The 2026-12-19 08:53:04 +0100, 30-second process trace has already been completed while the user had the in-game map open. Do **not** repeat `ProcessContainerAudit.sh`.

Existing report: repository-root `j.txt`, trace commit `4a451c7eecf3e9c417e468788fa0d9da726fb6fa`, PID 76913.

The trace recorded these actual data reads in the same observation window:

| Container | `RdData[A]` reads | First–last observed time |
|---|---:|---|
| `Normal-1.0.0.1-003/pakchunk1-loaduisprites-iosclient.ucas` | 78 | 08:53:21.518–08:53:36.134 |
| `Normal-1.0.0.1-002/pakchunk1-loaduiicon-iosclient.ucas` | 13 | 08:53:21.513–08:53:22.024 |
| PlayCover `pakchunk0-uijson-iosclient.pak` | 9 | 08:53:21.588–08:53:21.647 |
| `BaseSpecial-1.0.0.10-001/pakchunk0-uijson-iosclient_1_p.pak` | 2 | 08:53:21.635–08:53:21.669 |
| `BaseSpecial-1.0.0.20-001/pakchunk0-uijson-iosclient_8_p.pak` | 1 | 08:53:21.646 |
| PlayCover `pakchunk0-tabledata-iosclient.pak` | 6 | 08:53:24.186–08:53:24.369 |
| PlayCover `pakchunk0-logicres-iosclient.ucas` | 7 | 08:53:24.876–08:53:25.088 |
| PlayCover `pakchunk0-extern-iosclient.ucas` | 50 | 08:53:21.522–08:53:34.692 |
| PlayCover `pakchunk0-project-iosclient.pak` | 1 | 08:53:24.104 |

The same trace also recorded 16 data reads from four Main World split UCAS files. These events identify candidate sources, not the exact map-background file.

### New inventory helper

Added:
- `tools/map_asset_inventory/chest_probe/MapUiResourceInventory.cs`, source commit `39a7c2c9bba0d57734498ca48d9a3986e7346bc9`;
- `tools/map_asset_inventory/chest_probe/MapUiResourceInventory.csproj`, project commit `0eb36beeb15d4bbde92c65daba80de13de0701bc`.

The helper registers the exact 18 sources from the trace/inventory, with PlayCover `global.utoc` first: all eight Main World map UTOCs, the complete `loaduiicon` and `loaduisprites` indexes, the three UIJSON PAKs, the TableData PAK, the PlayCover Project PAK, and the PlayCover LogicRes and Extern UTOCs. It checks each required file and each UTOC's sibling UCAS before registration. It validates and submits the 342-entry nonzero-GUID AES map without printing key bytes. It also reads the already-verified 32-byte zero-GUID Default material from the installed PlayCover `SilverPalaceClient` at VA `0x10A8249F8`. Before using it, the helper calls `TestAesKey` on the exact PlayCover `pakchunk0-extern-iosclient.utoc` directory index and stops if that test fails. Only after a PASS does it call `provider.SubmitKey(new FGuid(0), ...)` for the remaining zero-GUID readers. Raw key bytes are cleared from the temporary byte array and never printed or written to disk. The report lists which zero-GUID readers mounted and which remain unloaded.

The report includes:
- registration/mount status, encryption GUID and file count for each source; full path indexes for the UI icon and sprite containers;
- indexed paths from UIJSON and TableData PAKs;
- map/world/region/navigation/POI-related paths in the IoStore indexes;
- keyword matches from readable JSON/text/table/script resources;
- export names and types from map-related candidate UE packages in the UI, TableData, Project, LogicRes and Extern sources;
- package-load failures and unresolved AES GUIDs, rather than silently treating them as missing assets.

This is an inventory pass, not a PNG exporter and not a claim that the map asset has already been found. The revised helper has **not yet been built or run on the user's Mac**. Its zero-GUID sequence reuses the already validated `DefaultKeyProbe` method and fails closed if the exact Extern UTOC key check does not pass.

### Run the targeted inventory

Run from the existing `~/SilverPalaceMapInventory/chest_probe` folder:

```bash
set -euo pipefail

cd ~/SilverPalaceMapInventory/chest_probe

curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/0eb36beeb15d4bbde92c65daba80de13de0701bc/tools/map_asset_inventory/chest_probe/MapUiResourceInventory.csproj" -o MapUiResourceInventory.csproj
curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/39a7c2c9bba0d57734498ca48d9a3986e7346bc9/tools/map_asset_inventory/chest_probe/MapUiResourceInventory.cs" -o MapUiResourceInventory.cs

dotnet run -v:q --project MapUiResourceInventory.csproj
```

The initial helper revision used the legacy `/tmp/SilverPalace_AES_Key_All342.txt` by default. This is obsolete; do not recreate that temporary file or run this helper until its current source reads the canonical `archive/data/AES_Key.txt` without a fixed entry-count assumption. It writes the report to:

`~/SilverPalaceMapInventory/map_ui_inventory/MapUiResourceInventory.txt`

Open that report after the command completes. If a selected archive cannot be registered or mounted, preserve the complete output including `SOURCE_NOT_REGISTERED`, `UNRESOLVED AES GUIDS`, and `PACKAGE_LOAD_ERROR` lines. Do not repeat the process audit; use the inventory report to select the next exact asset packages.

### First report: unmounted zero-GUID resources

The first user run was generated at `2026-12-19 09:24:28 +01:00`. It registered all 18 selected sources and mounted the eight nonzero-GUID Main World map containers, indexing 20,307 files. The other ten readers remained unloaded with an all-zero encryption GUID; text scanning was zero bytes and no UI UE packages were loaded. This did **not** show that the UIJSON, TableData, icon, sprite, LogicRes or Extern sources lacked map content. Their encrypted indexes had not been opened.

The helper initially submitted only the 342 GUID:key entries. That cannot resolve readers whose encryption GUID is all zero. The repo already contains a separate, previously validated `DefaultKeyProbe.cs`: it reads the embedded 32-byte Default material from the installed `SilverPalaceClient` at VA `0x10A8249F8`, validates it against the exact PlayCover `pakchunk0-extern-iosclient.utoc` directory index with `TestAesKey`, then calls `provider.SubmitKey(new FGuid(0), key)`. Its earlier successful run mounted 16 zero-GUID readers, including the target Extern reader.

The revised Map UI helper now follows that proven sequence. It first validates the embedded key against the exact registered Extern reader and refuses to continue if validation fails. It then submits the verified zero-GUID Default key to the provider, records which zero-GUID readers mounted, and only then inventories UI paths/text/package exports. It does not brute-force the 342 nonzero-GUID AES mappings against empty-GUID readers.

Revised source: `tools/map_asset_inventory/chest_probe/MapUiResourceInventory.cs`, commit `39a7c2c9bba0d57734498ca48d9a3986e7346bc9`. Project file remains `MapUiResourceInventory.csproj`, commit `0eb36beeb15d4bbde92c65daba80de13de0701bc`.

## Targeted Map World asset export — 2026-12-19

The successful revised MapUiResourceInventory run (root `j.txt`, generated `2026-12-19 09:29:43 +01:00`) finally mounted the map-screen source containers:
- embedded zero-GUID Default key validation against exact PlayCover `pakchunk0-extern-iosclient.utoc`: PASS;
- 9 zero-GUID readers mounted, 0 remaining unloaded;
- 17 total VFS mounted, 200,959 indexed files;
- 61,926,055 text bytes read, 320 UE packages loaded, 0 package-load errors.

**Concrete map-related resources found:**

UI sprite index `pakchunk1-loaduisprites-iosclient.utoc` contains the following explicit MapUI path family in the printed index:
`SilverPalace/Content/UI/Common/Atlas/Sprites/CommonSubModule/MapUI/CBT2_Map/Mask/SP_WP_Mask_1000.uasset`,
and `SP_WP_Mask_1001` through `SP_WP_Mask_1005`, plus `SP_WP_Mask_1020` through `SP_WP_Mask_1023` (10 matching entries). These are World Partition map-mask candidates; their exact visual role must still be confirmed by extraction.

Other exact candidates in the mounted indexes:
- `SilverPalace/Content/LogicRes/Configs/Data/DT_POITaskRegion.uasset`;
- `SilverPalace/Content/LogicRes/DevelopGame/WorldSubRegion/DA_WorldSubRegionSystemDataAsset.uasset`;
- `SilverPalace/Content/LogicRes/DevelopGame/WorldSubRegion/DT_WorldSubRegionDataTable.uasset`;
- multiple `DA_RegionData_<id>.uasset` and `DA_SewerRegionData_<id>.uasset` assets;
- `SilverPalace/Content/ArtRes/EnvRes/Blueprints/BP_LFRegion.uasset`;
- `SilverPalace/Content/ArtRes/EnvRes/MatLib/Landscape/Textures/GlobalMap/T_SatMap_D.uasset` and `T_NewLandscapeWeight_Mask.uasset`.

The separate `AffinityUI/Map/AffinityUI_Img_Map_1/4/5` textures are also listed, but they are a different UI feature and must not be assumed to be the open-world map.

The first MapUiResourceInventory search is not proof of absence for unlisted widgets: its generic `navigation` text search hit unrelated directional-navigation JSON first and hit a 120-snippet cap; package loading also selected only the first 80 alphabetically sorted path matches, so it did not reach the MapUI packages. The targeted export helper below bypasses those broad alphabetical limits.

### New helper

Added:
- `tools/map_asset_inventory/chest_probe/MapWorldAssetsExport.cs`, final source commit `428576b58aed024909c40e225e5c50478228bf84`;
- `tools/map_asset_inventory/chest_probe/MapWorldAssetsExport.csproj`, project commit `3486a702ac86cda60d639778d8ab0a7d6c1ccd55`.

The helper registers the same 18 known sources, validates the embedded zero-GUID Default key against the exact Extern UTOC before calling zero-GUID `SubmitKey`, and targets only the exact MapUI mask, region, POI, BP_LFRegion and GlobalMap packages identified above. It loads those exact UE packages, records export classes/names, writes DataTable and relevant DataAsset/default-object JSON, and sends discovered `UTexture2D` exports through CUE4Parse-Conversion to PNG. It writes a texture manifest with source/package/export/dimensions/pixel format. It refuses to include the excluded `1.0.0.33-001` path token.

Output directory:
`~/SilverPalaceMapInventory/map_image_probe/ui_map_resources/`

Expected files:
- `MapWorldAssetsExport_Report.txt`;
- `MapWorldAssets_Manifest.csv`;
- PNG files for exported Texture2D objects;
- JSON files for exported region/POI DataTables and DataAssets.

The helper source and project were fetched back from GitHub and statically checked against CUE4Parse revision `a7e32148` and the existing, locally proven Default-key extraction/mount sequence. The assistant environment has no local .NET SDK; **this new helper has not yet been built or run on the user's Mac**. PNG/JSON presence and the report must be checked before saying a usable map or atlas has been extracted. The map-screen process audit is already complete and must not be repeated.

### Run targeted export

Run from the existing `~/SilverPalaceMapInventory/chest_probe` folder:

```bash
set -euo pipefail

cd ~/SilverPalaceMapInventory/chest_probe

curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/3486a702ac86cda60d639778d8ab0a7d6c1ccd55/tools/map_asset_inventory/chest_probe/MapWorldAssetsExport.csproj" -o MapWorldAssetsExport.csproj
curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/428576b58aed024909c40e225e5c50478228bf84/tools/map_asset_inventory/chest_probe/MapWorldAssetsExport.cs" -o MapWorldAssetsExport.cs

dotnet run -v:q --project MapWorldAssetsExport.csproj

open ~/SilverPalaceMapInventory/map_image_probe/ui_map_resources
```

## Targeted Map World asset export — 2026-12-19

The revised MapUiResourceInventory run in repository-root `j.txt` was generated at `2026-12-19 09:29:43 +01:00`. It verifies the embedded zero-GUID Default key against the exact PlayCover `pakchunk0-extern-iosclient.utoc` (PASS), mounts 9 zero-GUID readers, leaves 0 zero-GUID readers unloaded, and reports 17 total mounted VFS readers and 200,959 indexed files. It read 61,926,055 bytes of text and successfully loaded 320 UE packages with 0 package-load errors.

**Concrete map-related resources found:**

The `pakchunk1-loaduisprites-iosclient.utoc` index contains 10 explicit files under:
`SilverPalace/Content/UI/Common/Atlas/Sprites/CommonSubModule/MapUI/CBT2_Map/Mask/`

They are `SP_WP_Mask_1000`–`SP_WP_Mask_1005` and `SP_WP_Mask_1020`–`SP_WP_Mask_1023`. These are World Partition map-mask candidates; their exact visual role still needs extraction and visual inspection.

Other exact candidates in the mounted indexes:
- `SilverPalace/Content/LogicRes/Configs/Data/DT_POITaskRegion.uasset`;
- `SilverPalace/Content/LogicRes/DevelopGame/WorldSubRegion/DA_WorldSubRegionSystemDataAsset.uasset`;
- `SilverPalace/Content/LogicRes/DevelopGame/WorldSubRegion/DT_WorldSubRegionDataTable.uasset`;
- `LogicRes/DevelopGame/DungeonSubLevel/<id>/DA_RegionData_<id>.uasset`;
- `LogicRes/DevelopGame/WPSewerSubLevel/<id>/DA_SewerRegionData_<id>.uasset`;
- `SilverPalace/Content/ArtRes/EnvRes/Blueprints/BP_LFRegion.uasset`;
- `SilverPalace/Content/ArtRes/EnvRes/MatLib/Landscape/Textures/GlobalMap/T_SatMap_D.uasset` and `T_NewLandscapeWeight_Mask.uasset`.

The separate `AffinityUI/Map/AffinityUI_Img_Map_1/4/5` resources are a different UI feature and must not be assumed to be the open-world map.

The first MapUiResourceInventory search does not prove that unlisted map widgets are absent: its generic `navigation` text search matched unrelated directional-navigation JSON first and hit a 120-snippet cap. Package loading also took the first 80 alphabetically sorted matches, so it did not reach the MapUI packages. The targeted exporter below bypasses those broad alphabetical limits.

### New helper

Added:
- `tools/map_asset_inventory/chest_probe/MapWorldAssetsExport.cs`, final source commit `428576b58aed024909c40e225e5c50478228bf84`;
- `tools/map_asset_inventory/chest_probe/MapWorldAssetsExport.csproj`, project commit `3486a702ac86cda60d639778d8ab0a7d6c1ccd55`.

The helper registers the same 18 known sources, validates the embedded zero-GUID Default key against the exact Extern UTOC before calling zero-GUID `SubmitKey`, then targets the explicit MapUI masks, POI/region tables, region data assets, `BP_LFRegion`, and GlobalMap textures above. It loads only those selected UE packages, records export classes and names, writes JSON for DataTables and relevant DataAssets/default objects, and exports discovered `UTexture2D` objects to PNG through CUE4Parse-Conversion. A CSV manifest records source, package, export name, dimensions, and pixel format. It explicitly rejects the excluded `1.0.0.33-001` path token.

Output directory:
`~/SilverPalaceMapInventory/map_image_probe/ui_map_resources/`

Expected outputs:
- `MapWorldAssetsExport_Report.txt`;
- `MapWorldAssets_Manifest.csv`;
- PNG textures;
- JSON files for region/POI DataTables and DataAssets/default objects.

The source and project were fetched back from GitHub and statically checked against CUE4Parse revision `a7e32148` and the existing proven Default-key validation sequence. The assistant environment has no local .NET SDK, so **this new helper has not yet been built or run on the user's Mac**. Do not claim a full map image or atlas until the exported images are inspected. The map-screen process audit is complete and must not be repeated.

### Run targeted export

Run from the existing `~/SilverPalaceMapInventory/chest_probe` folder:

```bash
set -euo pipefail

cd ~/SilverPalaceMapInventory/chest_probe

curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/3486a702ac86cda60d639778d8ab0a7d6c1ccd55/tools/map_asset_inventory/chest_probe/MapWorldAssetsExport.csproj" -o MapWorldAssetsExport.csproj
curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/428576b58aed024909c40e225e5c50478228bf84/tools/map_asset_inventory/chest_probe/MapWorldAssetsExport.cs" -o MapWorldAssetsExport.cs

dotnet run -v:q --project MapWorldAssetsExport.csproj

open ~/SilverPalaceMapInventory/map_image_probe/ui_map_resources
```

## Trace the installed client's large world-map UI

The mounted PlayCover UIJSON index includes a distinct large-map widget family under:

SilverPalace/Content/UI/JSONContent/Common/UIBP_P/CommonSubModule/SubModule_BigMap_2K/

High-priority config candidates include UMG_BigMap.json (58,550 bytes), UMG_BigMap_Panel.json (59,848 bytes), UMG_BigMap_Panel_New.json (165,866 bytes), and UMG_BigMap_Mask.json (889 bytes). A separate SubModule_MapUI folder contains UMG_MapView.json and UMG_MapSpline.json. These are path-index findings from the installed client's mounted UIJSON container; the payloads still need to be read before identifying the actual background or its texture sources.

Added MapUiConfigExport.cs and MapUiConfigExport.csproj. This focused helper reuses the known 18 mounted containers and the same exact Extern UTOC zero-GUID Default-key validation. It exports the full JSON payloads for all files under SubModule_BigMap_2K, SubModule_MapUI, SM_BW_SmallMap, and SM_BW_SmallMap_2K. It scans those JSON payloads for references to the candidate MapUI sprites and GlobalMap textures, and writes a CSV manifest plus a text report. It does not attach to the game or read process memory.

Output directory:

~/SilverPalaceMapInventory/map_image_probe/map_ui_configs/

Run from ~/SilverPalaceMapInventory/chest_probe:

```bash
set -euo pipefail

cd ~/SilverPalaceMapInventory/chest_probe

curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/d310c9498e3d8d724601eb640085a854d6ba4aaa/tools/map_asset_inventory/chest_probe/MapUiConfigExport.csproj" -o MapUiConfigExport.csproj
curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/d310c9498e3d8d724601eb640085a854d6ba4aaa/tools/map_asset_inventory/chest_probe/MapUiConfigExport.cs" -o MapUiConfigExport.cs

dotnet run -v:q --project MapUiConfigExport.csproj -- /tmp/SilverPalace_AES_Key_All342.txt ~/SilverPalaceMapInventory/map_image_probe/map_ui_configs

pbcopy < ~/SilverPalaceMapInventory/map_image_probe/map_ui_configs/MapUiConfigExport_Report.txt
```

The helper has been source-checked against CUE4Parse revision a7e32148 for the raw-file SaveAsset(GameFile) API and the existing Default-key validation sequence. It has not been built or run in the assistant environment. A direct widget-to-texture reference in the exported JSON will be stronger evidence than the folder name or an external map website, but the currently displayed V1.0 map still must be tied to the exact resource references before calling any texture the complete map.
 
## Expanded pass: preserve source variants and export the complete BigMap candidate folders

The previous JSON export showed that `UMG_BigMap_Panel_New.json` exists in three mounted UIJSON containers. Two copies were 165,882 bytes and one was 165,866 bytes. The old exporter wrote identical virtual paths to one destination, so different source-container variants could overwrite one another. The revised `MapUiConfigExport.cs` now writes each JSON beneath a source-container subfolder, includes source name and SHA-256 in the report/CSV, and includes the `UI/Common/Atlas/Icon/BigMap` asset family when scanning config references.

The previous texture exporter omitted the entire `UI/Common/Atlas/Icon/BigMap/` family and omitted MapUI assets outside `CBT2_Map`. The revised `MapWorldAssetsExport.cs` now also targets:
- `UI/Common/Atlas/Icon/BigMap/` (including `Img_BigMap_Bg_*`);
- all of `UI/Common/Atlas/Sprites/CommonSubModule/MapUI/`, including `Map/SP_WP_Block_Boundary_Line`, `SP_WP_Sub_Regions_Boundary_Line`, and `T_BaseMap_Transparent`;
- the previously selected GlobalMap, world-region, and POI data assets.

The new texture output goes to a separate directory so the previous inspected PNGs are not overwritten:
`~/SilverPalaceMapInventory/map_image_probe/ui_map_resources_expanded/`

The source-aware JSON output goes to:
`~/SilverPalaceMapInventory/map_image_probe/map_ui_configs_by_container/`

Run from `~/SilverPalaceMapInventory/chest_probe`:

```bash
set -euo pipefail

cd ~/SilverPalaceMapInventory/chest_probe

curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/d310c9498e3d8d724601eb640085a854d6ba4aaa/tools/map_asset_inventory/chest_probe/MapUiConfigExport.csproj" -o MapUiConfigExport.csproj
curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/d3f7997b6a5511115bbf8414b8aac8b54013c3a8/tools/map_asset_inventory/chest_probe/MapUiConfigExport.cs" -o MapUiConfigExport.cs

curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/3486a702ac86cda60d639778d8ab0a7d6c1ccd55/tools/map_asset_inventory/chest_probe/MapWorldAssetsExport.csproj" -o MapWorldAssetsExport.csproj
curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/b1ce5b75f660ecd8fa3c6e23b2e49a29ff36a545/tools/map_asset_inventory/chest_probe/MapWorldAssetsExport.cs" -o MapWorldAssetsExport.cs

dotnet run -v:q --project MapUiConfigExport.csproj -- /tmp/SilverPalace_AES_Key_All342.txt ~/SilverPalaceMapInventory/map_image_probe/map_ui_configs_by_container

dotnet run -v:q --project MapWorldAssetsExport.csproj -- /tmp/SilverPalace_AES_Key_All342.txt ~/SilverPalaceMapInventory/map_image_probe/ui_map_resources_expanded

{
  printf '=== SOURCE-AWARE MAP UI CONFIG REPORT ===\n'
  cat ~/SilverPalaceMapInventory/map_image_probe/map_ui_configs_by_container/MapUiConfigExport_Report.txt
  printf '\n\n=== EXPANDED MAP TEXTURE REPORT ===\n'
  cat ~/SilverPalaceMapInventory/map_image_probe/ui_map_resources_expanded/MapWorldAssetsExport_Report.txt
} | pbcopy

open ~/SilverPalaceMapInventory/map_image_probe/map_ui_configs_by_container
open ~/SilverPalaceMapInventory/map_image_probe/ui_map_resources_expanded
```

The new helper sources were fetched back from GitHub after editing and checked against the exact CUE4Parse revision `a7e32148` for `SaveAsset(GameFile)`, `VfsEntry.Vfs.Name`, and the `IVfsReader.Name` property. The helper code has balanced delimiters and the expected source/container targeting, but neither project has been built or run on the user's Mac yet. Do not treat any exported candidate image as the full live map until the source widget/resource relationship and visual coverage are established.

## Read SPMapStatus from the existing core (read-only)

Use this for the already captured `~/sp.multikey.core` from Silver Palace 1.0.0.31. It does not create or replace a core, attach to the game, or write to the snapshot. It resolves the `SPMapStatus` UClass global using the Mach-O ASLR slide, then finds UObject instances by their `ClassPrivate` pointer and prints the known map fields.

Run on the Mac that contains the existing core:

    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/archive/source/tools/map_asset_inventory/ProbeCoreMapStatus.py" -o /tmp/ProbeCoreMapStatus.py
    python3 /tmp/ProbeCoreMapStatus.py

The report is written to `/tmp/SilverPalace_Core_MapStatus_Probe.txt` and copied to the clipboard. The helper uses only the Python standard library; no sudo is required. It checks the recorded core file size before scanning and stops rather than scanning an unexpected file. Do not rerun the previous AES-key scan as part of this task.

### Troubleshooting the first core-probe version

If an earlier version printed `EmbeddedSilverPalaceClientImages=0` and the segment inventory showed `<anonymous>`, that was the old helper's segment-name assumption. The corrected helper searches the executable core-segment contents and uses the address of the embedded Mach-O header to derive ASLR. Re-download it from current `main` and rerun the same command above; do not capture another core.

### Strictly verify candidates from the completed core report without rescanning all pointers

After a successful run of `ProbeCoreMapStatus.py`, use the second helper to validate the 28 reported object addresses against the embedded main image's segment protections and vtable function pointers. It reuses `/tmp/ProbeCoreMapStatus.py` and `/tmp/SilverPalace_Core_MapStatus_Probe.txt`, validates the base helper's Git blob SHA, and checks only the recorded candidate objects and their vtables. It does **not** repeat the 11.7 GB ClassPrivate pointer scan, create a core, attach to the game, or write memory.

Run on the same Mac:

```bash
set -euo pipefail

curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/2d24c72e710f45803eb843d5ab12ad6c0875e747/archive/source/tools/map_asset_inventory/ProbeCoreMapStatus.py" -o /tmp/ProbeCoreMapStatus.py
curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/6fbd8a3705f6612537d96cc4180fa04ac910def4/archive/source/tools/map_asset_inventory/VerifyCoreMapStatusCandidates.py" -o /tmp/VerifyCoreMapStatusCandidates.py

python3 /tmp/VerifyCoreMapStatusCandidates.py
```

The expected report is a strict list of candidates whose vtable address lies in a non-executable data segment of the embedded main image, whose actual core mapping is read-only/non-writable/non-executable, and whose initial vtable entries point into main-image executable code with executable core mappings. A configured map object additionally needs finite, positive image/world dimensions and a positive MapType. The user ran this verifier successfully against the existing core on 2026-12-19. It reported 4 strict UObject instances, 3 configured map objects, and rejected 24 loose candidates. The raw transcript is preserved at `archive/reports/probes/SilverPalace_Core_MapStatus_Candidate_Verification_20261219.txt`; the detailed interpretation is in `archive/docs/SILVER_PALACE_MAP_WORKLOG.md` §22.


## Focused original MiniMap marker export

Use `--minimap-marker-only` to inspect only the original MiniMap sprite/widget packages without repeating the broad map texture collection or the already completed UI JSON export.

- `MapWorldAssetsExport.cs` accepts both the previously assumed `UI/Common/Atlas/Sprites/MainModule_BigWorld/BW_SmallMap/MiniMap/` path and the actual installed-client path containing the extra `Sprites/MainModule/MainModule_BigWorld/` segment.
- `MapUiConfigExport.cs` has already exported the regular/2K MiniMap UI JSON variants and compared their references against sprite/widget package names, including `img_map_*`. Do not rerun it unless the JSON/config source changes.
- The corrected sprite filter only makes `img_map_arrow.uasset` eligible for package loading. The next report must establish whether the sprite exposes a directly exportable texture or points into an atlas.

Run the corrected asset export from the existing `~/SilverPalaceMapInventory/chest_probe` directory. Keep its working local CUE4Parse project dependency layout unchanged:

~~~bash
set -euo pipefail

cd ~/SilverPalaceMapInventory/chest_probe

REV="01e8d025ec956530be9b03c3a3f3cf10443ec333"

curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/$REV/archive/source/tools/map_asset_inventory/chest_probe/MapWorldAssetsExport.cs" -o MapWorldAssetsExport.cs
dotnet run -v:q --project MapWorldAssetsExport.csproj -- /tmp/SilverPalace_AES_Key_All342.txt ~/SilverPalaceMapInventory/map_image_probe/minimap_marker_assets --minimap-marker-only

curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/$REV/archive/source/tools/map_asset_inventory/chest_probe/ida_player_marker_rotation_followup.py" -o /tmp/ida_player_marker_rotation_followup.py

echo "MiniMap exporter report:"
open ~/SilverPalaceMapInventory/map_image_probe/minimap_marker_assets/MapWorldAssetsExport_Report.txt
echo "PNG candidates:"
find ~/SilverPalaceMapInventory/map_image_probe/minimap_marker_assets -iname '*img_map_arrow*.png' -o -iname '*img_map_circle*.png'
echo "IDA probe: /tmp/ida_player_marker_rotation_followup.py"
~~~

In the existing `SilverPalaceClient` IDA database, run **File → Script file** and select `/tmp/ida_player_marker_rotation_followup.py`. Its report is saved to `/tmp/SilverPalace_Player_Marker_Rotation_Followup.txt` and copied to the clipboard when `pbcopy` is available. The probe is read-only and does not apply function renames; new semantic names/comments will be applied in a later incremental pass only after the actual bodies and registration records prove their roles.

The exporter report records package selection, deserialized objects, texture export outcomes, and JSON/object dump paths. No new key scan, broad map extraction, process attachment, live-memory read, reader rewrite, or game-file write is involved.

## Player marker rotation: RootComponent transform probe

The focused asset export and previous IDA follow-up are complete. Do not rerun them.

A corrected read of the previous follow-up's alternating reflection-table name/function pairs shows that two old target labels were shifted onto preceding methods. Use `chest_probe/ida_root_component_transform_rotation_probe.py` instead:

~~~bash
curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/archive/source/tools/map_asset_inventory/chest_probe/ida_root_component_transform_rotation_probe.py" -o /tmp/ida_root_component_transform_rotation_probe.py
~~~

In the existing `SilverPalaceClient` IDA database, select **File → Script file** and run `/tmp/ida_root_component_transform_rotation_probe.py`.

The report is written to `/tmp/SilverPalace_RootComponent_Transform_Rotation_Probe.txt` and copied to the clipboard when `pbcopy` is available. The script applies only two guarded function-name/comment deltas to the active IDB and inspects the actual Actor/SceneComponent rotation handlers, the quaternion-to-Rotator helper at `0x1010A9CBC`, and the actor forward-vector helper at `0x103DBB0D0`. It does not patch instructions, attach to the game, read live memory, or scan the core.

Current structural lead: Actor `K2_GetActorRotation` reads 32 bytes at `RootComponent +0x1F0`; the working XYZ reader reads Translation at `RootComponent +0x210`. Treat the four-double quaternion interpretation as a strong hypothesis until the helper's body and output establish its component order and conversion formula. Do not add a guessed rotation read to the C reader.

The same probe also compares Pawn/RootComponent body rotation with PlayerController `ControlRotation`, `DesiredRotation`, `GetPlayerViewPoint`, and PlayerCameraManager `GetViewRotation`. This is intentional: the overlay should follow the actual direction the player is looking, which can differ from body facing. Run the updated script once; do not run the older rotation follow-up again.

## Confirmed RootComponent rotation source

The user-run IDA probe confirms that Actor `K2_GetActorRotation` reads 32 bytes at `RootComponent+0x1F0` and converts them through a Quaternion-to-Rotator helper. With the current three-double Translation at `+0x210`, the quaternion is stored immediately before it in `x,y,z,w` order. The verified yaw formula is `atan2(2*(w*z+x*y), 1-2*(y*y+z*z))` (radians; convert to degrees).

The reader currently outputs XYZ only; the Swift HUD still draws a temporary synthetic circle. The next implementation step is to add the quaternion/yaw fields to the reader JSON and draw the already-exported `img_map_arrow.png` rotated from the yaw. Camera/view rotation is separately available from PlayerCameraManager; compare it once before assuming body yaw is equivalent to independent camera aim.


## Live MiniMap arrow rotation

The current HUD uses the game's exported \`img_map_arrow.png\`, not a recreated marker. The launcher expects the existing focused-export PNG at:

\`\`\`text
~/SilverPalaceMapInventory/map_image_probe/minimap_marker_assets/SilverPalace/Content/UI/Common/Atlas/Sprites/MainModule/MainModule_BigWorld/BW_SmallMap/MiniMap/UPData/img_map_arrow.png
\`\`\`

It copies that file into \`~/SilverPalaceHUD/img_map_arrow.png\`, builds the Swift HUD and C reader from the current sources, and updates the installed root-owned reader binary only when it differs from the freshly compiled version. The reader emits the confirmed RootComponent quaternion yaw as JSON field \`yaw\`; the HUD rotates the original texture from that value.

The first in-game test showed that the sprite pointed exactly opposite to the character. The HUD base offset was therefore corrected by 180 degrees, from +90 to +270 degrees. Recheck the cardinal directions once after this adjustment; body yaw is implemented first and may differ from independent camera aim. The HUD still uses the existing map image and coordinate transform.


## HUD reader lifecycle and interactive map window

The launcher runs the HUD as a supervised child process. The root-owned reader session is tracked by a fixed-purpose start helper and stopped by a separate no-argument stop helper. The stop helper validates the recorded process start identity and exact command line before sending signals; it uses SIGTERM first and only escalates to SIGKILL after revalidating the same process. No broad \`pkill\` is used. The HUD's Quit menu, window close, app exit/crash, or launcher INT/TERM/HUP path should trigger automatic cleanup.

The HUD is a standard titled, movable, resizable window. The map retains its aspect ratio while the window changes size. Zoom is available using the mouse wheel/trackpad and the plus/minus/reset controls; it follows the current player position. The original MiniMap arrow shrinks slightly with higher zoom.

The lifecycle helpers are stored in \`archive/source/hud/start_reader_root.sh\` and \`archive/source/hud/stop_reader_root.sh\`; the launcher installs them under \`/Library/PrivilegedHelperTools/SilverPalaceHUD/\` with no-argument sudoers permissions.
