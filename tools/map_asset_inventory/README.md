# Silver Palace map and actor inventory helpers

This directory contains read-only helpers for reviewing previously extracted Silver Palace data. The package inventory project is a historical first-pass tool; its active content root is pinned to one downloaded content directory. Do not use it as the next live-content scan without deliberately retargeting and validating that root.

## Review the existing World Partition actor inventory

This is the current next step. It reuses the already generated actor CSV and does not reopen game containers, inspect the running process, or create a memory dump.

Expected input:
- \`/tmp/SilverPalace_MainMiddleNear/Actors.csv\`

Download and run:

    mkdir -p ~/SilverPalaceMapInventory
    cd ~/SilverPalaceMapInventory
    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/tools/map_asset_inventory/ReviewActorInventory.py" -o ReviewActorInventory.py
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
- \`CheckMissingKeys.py\` checks whether selected GUIDs already have entries in macOS Keychain without printing key bytes.
- The current-map key-probe/capture helpers are retained for historical reproducibility only and are not part of the current workflow.

Never print or commit AES key bytes. Record only GUID, container provenance, mount status, and non-secret fingerprints.

## Inspect the TreasureChest actor in its World Partition cell

The shortlist identified one high-priority candidate: actor name `SkeletalMeshActor_UAID_10FFE083E33E098C02_1707409925`, label `AN_INT_OPW_TreasureChest_02_Close`, in cell `C5LWPP9V9I7E9ZNNV0CQWBD0D`. Its CSV row classifies it as `SkeletalMeshActor`, so this is not yet proof of an interactive chest.

The focused CUE4Parse probe loads only that cell package after mounting the installed IoStore containers. It excludes every UTOC whose parent path contains `1.0.0.33-001` (including both `Normal` and `BaseSpecial` directories), uses the existing 342-key local file without printing key bytes, and never attaches to the game or creates a core dump.

Run from the existing `~/SilverPalaceMapInventory` folder:

    cd ~/SilverPalaceMapInventory
    mkdir -p chest_probe
    cd chest_probe
    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/tools/map_asset_inventory/chest_probe/ChestProbe.csproj" -o ChestProbe.csproj
    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/tools/map_asset_inventory/chest_probe/Program.cs" -o Program.cs
    rm -f /tmp/SilverPalace_TreasureChest_Probe.txt
    dotnet run --project ChestProbe.csproj -- /tmp/SilverPalace_AES_Key_All342.txt /tmp/SilverPalace_TreasureChest_Probe.txt
    grep -A35 -E 'IMPORT_DETAIL (SkeletalMesh|SkinnedAsset)' /tmp/SilverPalace_TreasureChest_Probe.txt

The report is saved to `/tmp/SilverPalace_TreasureChest_Probe.txt` and copied to the clipboard when `pbcopy` is available. It includes the cell's mounted-container provenance, actor-like exports, the target actor's class/outer/template, its component references, resolved component properties (including the skeletal mesh), and any other chest/interaction-named actors in the same cell. The first run may take a little time because the provider registers and mounts the installed non-.33 UTOCs.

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
    curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/tools/map_asset_inventory/chest_probe/DefaultKeyProbe.csproj" -o DefaultKeyProbe.csproj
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
curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/tools/map_asset_inventory/chest_probe/DefaultKeyProbe.cs" -o DefaultKeyProbe.cs
dotnet run --project DefaultKeyProbe.csproj
```

Do not use the older `ChestProbe.csproj` for this isolated check because its historical no-match branch can perform the already completed wide core scan. Do not inspect or process `.33` content; do not create another core dump.

### Export the resolved treasure-chest SkeletalMesh to GLB

The validated actor import resolves to the `USkeletalMesh` export `SK_PD_INT_Box_A_Metal_02` in package `/Game/ArtRes/EnvRes/OpenWorld/PeerageDistrict/Interaction/Reward/PD_INT_Box/Meshes/SK_PD_INT_Box_A_Metal_02`. The user-run package probe confirmed one exact match for `ImportedPublicExportHash = 0xB442F028C4D9B907`.

Use the separate `ChestMeshExport.csproj` project. It references both the already-used CUE4Parse project and the matching `CUE4Parse-Conversion` project. It mounts only the installed top-level Paks directory, resolves the same zero-GUID key, verifies the same package ID and export hash, requires the export to deserialize as `USkeletalMesh`, then asks CUE4Parse-Conversion to export binary glTF (GLB). Material export is disabled for this first geometry pass; the output is written below `~/SilverPalaceMapInventory/chest_probe/mesh_export`.

Run:

```bash
cd ~/SilverPalaceMapInventory/chest_probe
curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/main/tools/map_asset_inventory/chest_probe/ChestMeshExport.csproj" -o ChestMeshExport.csproj
curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/e8a564358bd8f89d4accaec44e384fdccbc913fd/tools/map_asset_inventory/chest_probe/ChestMeshExport.cs" -o ChestMeshExport.cs
dotnet run --project ChestMeshExport.csproj
```

The exporter prints the chunk compression method, the deserialized export type, and exact GLB output paths. The source/API signatures were checked against CUE4Parse revision `a7e32148`; this new conversion project has been committed and fetched back for source verification, but it has not yet been built or run on the user's Mac. If export fails, preserve the complete `MESH_EXPORT_ERROR` output for diagnosis. This helper does not scan process memory, read the core, or inspect the excluded `.33` content. The user has now run this exporter successfully: the package resolved to `USkeletalMesh` export `SK_PD_INT_Box_A_Metal_02`, and one GLB was written to `~/SilverPalaceMapInventory/chest_probe/mesh_export/SilverPalace/Content/ArtRes/EnvRes/OpenWorld/PeerageDistrict/Interaction/Reward/PD_INT_Box/Meshes/SK_PD_INT_Box_A_Metal_02.glb`. This first output has geometry but no exported materials; it has not yet been visually inspected or committed as a binary file.



`provider.SubmitKey` applies a zero-GUID key to every unloaded VFS reader registered with that GUID in the provider root, not just the target UTOC. The validation output reports the number of readers mounted by that call and the exact target reader's mounted state. In the first successful mount run, 16 zero-GUID readers were mounted and one remained unloaded; the target `pakchunk0-extern-iosclient.utoc` was among those mounted. This is in-memory provider state only.


## First map-image extraction pass: main-world HLOD BaseColor textures

The earlier `SilverPalace_MainMapProbe.txt` report lists 99 `Texture2D` exports named `SP_OW_Main_HLOD1_256m_599m_L0_X..._Y..._Mobile_Texture_BaseColor`. The names contain 84 unique X/Y coordinate pairs. These are HLOD BaseColor material textures; they are candidates to inspect, not a confirmed full-map image or a ready-to-stitch geographic atlas.

Use the isolated `MainMapTextureExport.csproj` and `MainMapTextureExport.cs` helper. It is pinned to the `Normal-1.0.0.31-001` content directory plus the installed PlayCover `global.utoc`, reads the existing 342-entry AES mapping file at `/tmp/SilverPalace_AES_Key_All342.txt`, and limits its package diagnostics to the five mounted `mapswpsp_ow_main` readers.

> **Live-trace update — 2026-12-19 08:53 +0100:** the corrected 30-second `fs_usage` capture recorded 16 data-read events from Main World split UCAS files under `Normal-1.0.0.1-006`, `Normal-1.0.0.1-009`, `Normal-1.0.0.1-010`, and `Normal-1.0.0.1-011`. The current `MainMapTextureExport.cs` is still hard-pinned to `Normal-1.0.0.31-001`, so its input set does not match the map containers read in this capture. **Do not run the current exporter unchanged.** First inventory the UTOC/UCAS pairs in the exact `Normal-1.0.0.1` map-split directories listed in `RESEARCH.md`, add those readers plus PlayCover's `global.utoc`, and re-validate the five known AES GUID mappings against that provider configuration. The earlier five-key success under a different container set is not proof that this new input set will mount identically.
 The current diagnostic build reads each of those readers' decoded `ContainerHeader` chunk and tests header parsing under both `GAME_SilverPalace` and standard `GAME_UE5_4`. Package loading and PNG export are intentionally disabled for this diagnostic run. It does not recurse through other version directories, inspect `.33`, attach to the game, read the core, or export the chest mesh.

Run from the existing `~/SilverPalaceMapInventory/chest_probe` folder:

```bash
curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/204bb2002284fa69b9286b15681e0adb9f6afd28/tools/map_asset_inventory/chest_probe/MainMapTextureExport.csproj" -o MainMapTextureExport.csproj
curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/a5d5f7edcecc9963d8bb67f93d2c603169c15362/tools/map_asset_inventory/chest_probe/MainMapTextureExport.cs" -o MainMapTextureExport.cs
dotnet run --project MainMapTextureExport.csproj -- --header-diagnostic
```


The intended PNG output folder for the later texture-export run is `~/SilverPalaceMapInventory/map_image_probe/hlod_textures`. The current diagnostic run deliberately stops before package loading and PNG export. Even after extraction, these HLOD BaseColor textures must be visually checked; they are not yet confirmed to form the in-game full map.


The first build exposed a missing namespace import for `IoPackage` and its package export interfaces. The source now imports `CUE4Parse.UE4.Assets` and `CUE4Parse.UE4.IO.Objects`, matching the already successfully built `DefaultKeyProbe` / `ChestMeshExport` projects. The updated source is pinned to commit `204bb2002284fa69b9286b15681e0adb9f6afd28`; a local rebuild is still required.


The first local run built successfully but found only 45 indexed files and no path-indexed `SP_OW_Main.umap`. The old path-based lookup was incorrect for this non-indexed IoStore package. The exporter now computes the package ID from `/Game/Maps/WP/SP_OW_Main/SP_OW_Main`, scans only the registered readers' TOC chunk IDs for the exact base `ExportBundleData` package chunk, and checks candidate packages for the expected HLOD BaseColor exports before exporting. This targeted correction is pinned to commit `204bb2002284fa69b9286b15681e0adb9f6afd28`. The user must rerun the updated source; no successful map package lookup or PNG export is claimed yet.


The subsequent local build found one remaining CS0103 error: the CSV manifest still referenced the removed local variable `mapFiles`. The manifest now records `selectedMapFile.Path`, the exact non-indexed IoStore entry already selected and loaded by package ID. A full-source search confirmed there are no remaining `mapFiles` references. This source correction is pinned to commit `204bb2002284fa69b9286b15681e0adb9f6afd28`; a local rebuild is still required.


Latest diagnostic note: the user's local build succeeded, but the assumed main-map PackageId 0x5C8E4C274C87368E had zero base ExportBundleData matches. The five mapswpsp_ow_main UTOCs are present and mounted, but prior output did not expose raw chunk IDs/types/indices. The helper now prints those fields only for the five map-split readers, the package-index counts/direct match, and hashes for a small set of plausible package-name spellings. This is diagnostic only and does not scan unrelated containers. Source pinned to 204bb2002284fa69b9286b15681e0adb9f6afd28; the diagnostic still needs a local run.


The user's latest diagnostic run showed that the five mounted `mapswpsp_ow_main` containers contain 17 base `ExportBundleData` chunks in total (per-reader package-index counts 5, 3, 1, 3, and 5), but none matched the guessed `/Game/Maps/WP/SP_OW_Main/SP_OW_Main` PackageId. The helper now enumerates those exact 17 entries from the five readers' `PackageIdIndex`, prints each PackageId and indexed package path, and attempts to load each package to report its decoded `IoPackage.Name` and export count. It selects a package for HLOD PNG export only when the expected `SP_OW_Main_HLOD1_..._Mobile_Texture_BaseColor` exports are present. This replaces guessing the root package name with direct identification of the map-container package entries. Source commit: 204bb2002284fa69b9286b15681e0adb9f6afd28. Local build and run are pending.


The user's latest successful build then enumerated 17 base packages from the five map-split readers. Every attempt to load those packages failed before package parsing with the same `Invalid bool value` error, while parsing the reader's `ContainerHeader`. The current helper therefore stops after a targeted header diagnostic: it prints the raw header signature/version and first/last bytes, then attempts to parse the same decoded bytes with the Silver Palace and standard UE 5.4 profiles. The purpose is to verify the profile-specific 8-byte adjustment in CUE4Parse's `FIoContainerHeader` parser; that adjustment is a candidate explanation, not yet a confirmed root cause. Source is pinned to `5cbbcc2329bc72f562ea65aff2037230a1ddec25`; a local build and run are pending.


The latest diagnostic run showed that both CUE4Parse header parses fail for all five map-split headers. Each has the expected signature and raw header version 4, but the current parsers reach invalid boolean values. A four-byte zero immediately before the current parser cursor in the tail bytes may be the actual soft-package-reference flag, suggesting the cursor may be four bytes too far forward even before the Silver Palace-specific eight-byte adjustment. This is only a hypothesis. The helper now traces the exact cursor after each base/optional package array, name map, localized table, and redirect table, then prints the int32 at the proposed cursor (`beforeSilverAdjustment - 4`) beside the current Silver Palace cursor. Run only the header diagnostic with the `--header-diagnostic` argument; package loads and PNG export remain disabled in that mode. Source commit: a5d5f7edcecc9963d8bb67f93d2c603169c15362.


Trace helper refinement in commit a5d5f7edcecc9963d8bb67f93d2c603169c15362: the field-layout tracer now reports store-entry array counts explicitly and uses local alignment arithmetic, avoiding an extra extension-method dependency. The diagnostic remains gated by `--header-diagnostic`; no parser fix or successful PNG export is claimed yet.


### Corrected main-map extraction path: reproduce the successful five-key probe

**Do not use the previous all-342-key package diagnostic as evidence that the map payload is absent.** The newest `j.txt` was produced with all 342 AES mappings and mounted 20 VFS, but indexed only 45 files. Its 17 generated World Partition ExportBundleData entries all reported zero lengths. That run does not reproduce the earlier known-good provider state.

The existing `SilverPalace_MainMapProbe.txt` records a successful run using five specific GUID mappings. Each of those five submissions mounted two VFS; the resulting provider had 10 mounted VFS, one unloaded VFS, 23,241 indexed files, and loaded `SP_OW_Main.umap` successfully with 54,797 exports. The new exporter now validates the 342-entry local AES map, selects only those same five GUIDs, and searches the main-map package indexes for `SP_OW_Main.umap`. It no longer tries to load the 17 empty generated-cell chunks from the map-split containers.

Source commit: `67f98a8a27cab3a5ea81e747b56e1ee1c8be8ead`. The project file remains at `204bb2002284fa69b9286b15681e0adb9f6afd28`. The source was fetched back from the exact commit and checked for the five-key filter, main-map lookup, diagnostic mode, HLOD export path, and the .31-only content pin.

Run from the existing `~/SilverPalaceMapInventory/chest_probe` folder:

```bash
set -euo pipefail

cd ~/SilverPalaceMapInventory/chest_probe

curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/204bb2002284fa69b9286b15681e0adb9f6afd28/tools/map_asset_inventory/chest_probe/MainMapTextureExport.csproj" -o MainMapTextureExport.csproj
curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/67f98a8a27cab3a5ea81e747b56e1ee1c8be8ead/tools/map_asset_inventory/chest_probe/MainMapTextureExport.cs" -o MainMapTextureExport.cs

dotnet run -v:q --project MainMapTextureExport.csproj -- --package-diagnostic
```

This diagnostic does not patch CUE4Parse. It should report the five-key mount count, indexed-file count, all `SP_OW_Main.umap` candidates, package export count, and names of matching HLOD BaseColor exports. It deliberately skips PNG export so the package lookup can be confirmed first. Expected provider counts from the previous successful probe are 10 mounted VFS and 23,241 indexed files; deviations should be investigated rather than silently treated as equivalent.

After the diagnostic confirms the package and HLOD list, run the same command without `--package-diagnostic` to export PNGs to `~/SilverPalaceMapInventory/map_image_probe/hlod_textures`. These HLOD textures still require visual inspection; they are not yet proven to form the in-game full-map image.

Scope remains pinned to `Normal-1.0.0.31-001` plus the installed PlayCover `global.utoc`. The local 342-entry mapping file is only the source from which the five already-proven GUID mappings are selected; the other 337 keys are not submitted. No `.33` content is read or scanned. No new core dump, live process attachment, or memory modification is involved.

### Read-only audit of resource containers opened by the live game process

Use `tools/map_asset_inventory/ProcessContainerAudit.sh` to inspect the running `SilverPalaceClient` process instead of guessing which `Normal-1.0.0.x` directory is active.

The script:
- resolves exactly one process named `SilverPalaceClient`, or accepts an explicit PID argument;
- records the process identity and snapshots open `.utoc`, `.ucas`, `.pak`, and Paks-directory file handles with `lsof`;
- checks the process VM map for file-backed references to those containers;
- records a 20-second `fs_usage` filesystem trace using the target PID as a positional selector and `-t` for the duration; a nonzero `fs_usage` exit is treated as a trace failure, not as an empty result;
- takes a second `lsof` snapshot after tracing;
- saves the report to `~/SilverPalaceMapInventory/process_audit/SilverPalace_ProcessResourceAudit.txt` and copies it to the clipboard.

The audit is observational only: it does not read container contents, attach a debugger, read/write game memory, inject code, or change process state. It does not filter content-version labels. The report records resource paths observed through process handles and filesystem events. Seeing an open handle or filesystem event is evidence of access during the observation window; absence during a 20-second sample is not proof that the process never uses that container.

Run with the game already open:

```bash
set -euo pipefail

curl -fL "https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/32143391c4beef6b4abb0fd355dac54de1519974/tools/map_asset_inventory/ProcessContainerAudit.sh" -o ~/SilverPalaceMapInventory/ProcessContainerAudit.sh
chmod +x ~/SilverPalaceMapInventory/ProcessContainerAudit.sh
~/SilverPalaceMapInventory/ProcessContainerAudit.sh
```

The script requests administrator authorization for `fs_usage`. During the 20-second trace, leave Silver Palace running and open the in-game world map; this makes resource reads triggered by opening the map more likely to appear. The full raw trace is retained at `~/SilverPalaceMapInventory/process_audit/fs_usage_raw.txt`, and the filtered resource events at `~/SilverPalaceMapInventory/process_audit/fs_usage_resources.txt`. To observe for a different duration, set `DURATION=40` before the command (allowed range 5–120 seconds). If multiple matching processes are running, the script prints candidates and stops rather than silently auditing the wrong PID.
