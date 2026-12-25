# Silver Palace BigMap — chest and mailbox markers

**Status snapshot:** 2026-12-25  
**Primary repository:** `skirkzhdimenya-source/neznay`  
**Working library:** `libSPBigMapBridge.dylib`

## Goal

Show the game's existing regional-box icon on the **native BigMap** for only these collection objects:

`TagType == 41 && IconID == 101033`

The target set is confirmed as 377 objects:
- 342 ordinary chests;
- 22 mailboxes;
- 13 locked chests.

Do not replace the BigMap, create a second map, or alter the existing HUD, coordinate display, or AutoMap. Reuse the game's own icon and leave all other map tags unchanged.

## Why the markers are hidden

Confirmed game data:
- `C_CollectionObjectIconInfo`, row `ID=3`: `TagType=41`, `MapIconID=101033`.
- `C_MapIconTable`, row `ID=101033`: `T_Navigation_Regional_Box.png`; HUD counterpart `T_Navigation_Hud_Regional_Box`.
- `C_MapTagTable`, row `ID=41`: `LayerType=2`, `ZoomType=5`, `OrderType=8`, `TagIconType=10`, `ShowInBigMap=False`, `ShowInMiniMap=True`.
- `SetCollectionObjectMapTag` assigns `Param.IconID=MapIconID`; Lua `UpdateParam()` copies `Param` into `TagInfo`.
- The BigMap-side filter `s_CSM_M_Map:IsNeedRefreshTag` consults `TagType2Config[TagType].ShowInBigMap`.

The intended change is therefore narrowly scoped: permit the BigMap display condition only for `TagType=41` and `IconID=101033`, while retaining the original filter for every other tag.

## Current implementation state

### Local bridge

`libSPBigMapBridge.dylib` has been built for arm64 Mac Catalyst and loaded through PlayCover Custom Plugins. Its local Unix-domain control socket is working.

Verified operations:
- `PING` returns `PONG`.
- `STATUS` reports the bridge, loaded image count, and discovered Lua API symbols.
- `RELOAD` reads a test configuration, calculates its FNV-1a64 hash, and increments `reload_count`.

**Important:** this `RELOAD` is only a control/configuration test. It does not reload Lua code, call Lua, modify a game tag, or change BigMap visibility.

Safety state at this snapshot:
- `LUA_API_CALLED=NO`
- `GAME_HOOKS=NONE`
- `GAME_FILES_MODIFIED=NO`

### Lua API discovery

The game executable exports Lua functions resolved by `dlsym(RTLD_DEFAULT, ...)`, including `lua_gettop`, `lua_settop`, `lua_pushcclosure`, `lua_pcallk`, `luaL_loadstring`, `luaL_loadbufferx`, `lua_getglobal`, `lua_getfield`, `lua_tolstring`, `lua_type`, and debug/stack functions.

Finding exported symbols does **not** identify the active VM or make it safe to call them. No Lua API has been called through the bridge.

## Confirmed UnLua ownership model

Static IDA analysis established:

- `sub_104CFE570` constructs an UnLua VM owner. It creates a Lua state using `lua_newstate`, stores the state at owner offset `+0x08`, and opens the Lua libraries.
- The owner registers its state in the global registry `qword_10D580228` using `sub_104D7DE20`.
- Registry records are 0x18 bytes: `+0x00 lua_State*`, `+0x08 owner pointer`, `+0x10 chain index`, `+0x14 bucket index`.
- The owner destructor closes the Lua state and removes it from the registry using `sub_104D7E678`.
- The reflected `LuaEnvLocator` singleton is at `qword_10D57FF18`; `LuaEnvLocator_ByGameInstance` is at `qword_10D57FF30`.

The latest vtable trace confirms that virtual slot `+0x2C0` differs:
- Base `LuaEnvLocator` vtable `0x10BDCA2C8`, slot 88 → `sub_104D03340`.
- `LuaEnvLocator_ByGameInstance` vtable `0x10BDCA600`, slot 88 → `sub_104D0366C`.

Interpretation:
- `sub_104D03340` lazily creates/caches a default owner.
- `sub_104D0366C` performs context-sensitive lookup/creation and falls back to `sub_104D03A14` when its context argument is absent or cannot be resolved.
- `sub_104D8A5C8` is one Engine/UnLua path that selects/constructs the configured locator and dispatches through slot `+0x2C0`, then another virtual method at `+0x20`.

This identifies the locator mechanisms, but **does not prove which Lua state services BigMap**.

## Questions still open

1. Which native/Lua function opens, initializes, or refreshes the native BigMap?
2. Which GameInstance/world/context object reaches the locator from that BigMap path?
3. Does that path resolve through `LuaEnvLocator_ByGameInstance` or the base locator?
4. Which exact owner and `lua_State*` are active for the BigMap operation?
5. Which thread owns that VM, and what lifecycle/locking constraints apply?
6. What is the safest, reversible integration point for the one-tag visibility exception?

Do not guess a VM from the count of `luaL_newstate` xrefs or from the existence of an exported Lua symbol.

## Next work — focused investigation

### Stage 1: find the BigMap path

Use read-only static IDA analysis to search executable strings, reflected names, and xrefs related to:
- BigMap / map open and refresh;
- `CSM_M_Map`, `IsNeedRefreshTag`, `ShowInBigMap`;
- `CollectionObject`, `MapTag`, `Regional_Box`.

Record the owning functions and callsites. Trace from the BigMap open/refresh path rather than continuing a general survey of UnLua.

### Stage 2: connect BigMap to the locator

Trace the discovered BigMap functions to the GameInstance/world/context passed into the configured locator. Resolve the relevant virtual dispatch and identify the returned owner. Keep tentative function names prefixed with `HYP_` until confirmed.

### Stage 3: establish runtime safety

Only after static tracing, add a read-only diagnostic to the existing bridge if needed. Determine the actual owner/state, thread, lifetime, and synchronization requirements. Do not execute Lua or install game hooks as part of this discovery step.

### Stage 4: implement the narrow visibility exception

After the VM/context and call path are confirmed, implement the smallest reversible change that permits only:

`TagType == 41 && IconID == 101033`

Preserve native behavior for all other tags. Do not modify the Mach-O game executable, packaged game assets, or unrelated process memory.

### Stage 5: validate

Test that:
- ordinary chests, mailboxes, and locked chests appear on the native BigMap;
- their icon is the existing regional-box icon;
- unrelated tags are unchanged;
- the existing HUD, coordinates, and AutoMap remain unchanged;
- the game remains stable when opening/closing the BigMap and changing worlds/contexts.

## Safety and project boundaries

- Keep the plugin transparently loaded through the supported PlayCover Custom Plugins mechanism.
- Diagnose compatibility and false-positive issues, but do not implement dylib concealment or anti-cheat / integrity-check bypasses.
- Prefer read-only static analysis and reversible runtime diagnostics.
- Do not call Lua until the correct VM, thread, lifetime, and synchronization are understood.
- Do not alter game assets or the game executable.
- Keep generated IDA scripts under `handoff/ida/`.
- Save IDA reports as `IDA_*.txt` under `~/SilverPalaceMapInventory/ida_map_recon/`.
- Transfer reports only with `~/SilverPalaceMapInventory/ida_scripts/send_ida_report.sh`; never request manual report commits.

## Progress update — 2026-12-25 15:00 — runtime Lua bytecode discovery

A read-only diagnostic hook was built into a separate PlayCover Custom Plugin candidate and successfully loaded in `SilverPalaceClient`.

Plugin file used:
`libSPBigMapBridgeLuaProbeCandidateV3.dylib`

Confirmed runtime hook line:
- `HOOK_INSTALLED` for executable symbol `luaL_loadbufferx` at runtime address `0x103bd83a4`.
- Hook passes original arguments unchanged; `buffer_changes=NONE`.
- Loader calls show `mode=(null)` in the observed path.
- All sampled named script loads have the Lua bytecode signature `\x1bLua` and are logged as `LUA_BYTECODE`.
- This establishes the active runtime path loads compiled Lua chunks from `../../../SilverPalace/Content/ScriptBytecode/MOBILE/*.luac`; it does not by itself prove the source files in the Paks are all stored only as bytecode.

High-value chunks identified by scanning buffer strings:
- `DataEnumTypeConfig.luac`, 127,323 bytes: markers `CollectionObject`, `MapTag`, `TagType`.
- `s_CSM_M_Map.luac`, 39,206 bytes: `ShowInBigMap`, `MapTag`, `TagType`. This is the highest-priority script for the BigMap visibility filter.
- `s_BW_CO_WorldCollectionSystem.luac`, 29,278 bytes: `CollectionObject`, `MapTag`.
- `s_BW_CO_CollectionUISystem.luac`, 14,599 bytes: `CollectionObject`, `MapTag`, `TagType`.
- `SM_Common_Map.luac`, 7,999 bytes: `MapTag`, `TagType`.
- `lt_Common_Map_TrackBase.luac`, 2,791 bytes: `TagType`.
- `lt_Common_Map_NetTrack.luac`, 986 bytes: `TagType`.
- `s_CSM_MUI_MapUI.luac`, 13,044 bytes: `MapTag`, `TagType`.
- Additional related chunks: `SMC_Common_Map.luac`, `SL_Common_Map.luac`, `lt_Common_MapUI_MapViewMgr.luac`, `SM_BW_CollectionObject.luac`, `SMC_BW_CollectionObject.luac`, `s_BW_CO_CollectionSystem.luac`, `s_BW_CO_DynamicCollectionSystem.luac`, `s_BW_CO_EnrichmentAreaTrack.luac`.

The marker scan searches for ASCII strings only. It did not find `101033` in the sampled buffers; this is inconclusive because the value may be stored as a binary integer or be supplied from config data. The log subsystem now explicitly marks metadata as public so chunk names and marker results are readable.

### Next work — extract and identify bytecode format

1. Locate and export the exact runtime chunks from the existing mounted game VFS/Paks, initially `s_CSM_M_Map.luac`, `DataEnumTypeConfig.luac`, and `s_BW_CO_WorldCollectionSystem.luac`. Do not modify source game Paks or the installed app.
2. Identify the Lua bytecode version/header and relevant compiler flags using the actual first bytes and loader behaviour. Do not assume stock Lua or compatibility with `unluac` until verified.
3. Test read-only disassembly/decompilation on copies of the three extracted chunks. Preserve hashes and original bytes.
4. Trace `IsNeedRefreshTag` and the `ShowInBigMap` condition in `s_CSM_M_Map.luac`; then connect the TagType/IconID data path to the collection-system chunk.
5. Only after identifying format and call path decide whether to use decompiled logic for analysis or a native runtime exception. No Lua buffer rewriting or code injection at this stage.

## Latest extraction inventory — 2026-12-25 15:02

A read-only filesystem scan was run. No loose copies of the three target `.luac` files were found in the app, game Documents, `SilverPalaceMapInventory`, or `neznay`. This is expected: runtime paths identify chunks inside mounted Pak/IoStore containers, not loose files.

The scan found the existing exporter project:
`~/SilverPalaceMapInventory/chest_probe/MapLuaModuleExport.csproj`
along with related map/UI CUE4Parse exporter projects. Do not write a replacement exporter until the existing source and CLI are inspected.

Current installed content visible in the inventory:
- `PersistentDownloadDir/Paks/Normal-1.0.0.35-001` is present.
- `PersistentDownloadDir/Paks/Base-1.0.0.34-Script_Release-002/pakchunk0-base-scriptrelease-iosclient_21_p.pak` is present.
- The app bundle also contains `cookeddata/silverpalace/content/paks/pakchunk0_scriptrelease-iosclient.pak` and matching base/logic/table data containers.
- Several older patch directories are also present. The exporter must use the active key list/mount rules and avoid silently selecting an old chunk copy.

Next action: inspect `MapLuaModuleExport.csproj`, its source files and argument parsing. Then reuse its established AES/VFS mounting workflow to export exactly the three runtime chunk paths. Preserve the active archives unchanged and report each extracted file's source container, size, first 32 bytes and SHA-256.

## Progress update — 2026-12-25 14:31

The BigMap/locator discovery report was transferred successfully:
`automap-transfer/IDA_BigMapLocatorPathDiscovery_20261225_142209_upload_20261225_143149_4169.txt`
(`RUN_STATUS=PASS`; report SHA-256 `94411110d68c2de489bbf2084ad99f579704543d4e60c65ca17c7659e18c7012`).

New native UI leads:
- `SMapTagPanel` string at `0x10A41E536`; source path identifies `SPMapTagPanel/MapTagPanel.cpp`.
- Its initializer is `sub_106B7E3F4` at `0x106B7E3F4`, size `0x4F4`.
- `MapTagPanelSlot` string is referenced from that initializer.
- `UMapTagPanel` registration/binding helper is `sub_106BAD950` at `0x106BAD950`; it binds `AddTagChildWidget` to `sub_106B7D030` and `RemoveTagChildWidget` to `sub_106B7D6B0`.
- `ESPSystemSubFunctionType::BigMapPanel` string exists at `0x10A3F8AFE`, but currently only has a data reference. This is not yet a traced BigMap open function.
- The previous wide locator scan reported 1883 possible matches, but its matching logic was broad and noisy. Treat that count as non-authoritative; the next script performs a stricter register-matched `LDR [vtable+0x2C0]` → `BLR` scan.

Current next action: run `handoff/ida/20261225_smaptagpanel_bigmap_ui_trace.py`. It traces the native map-tag panel functions and their callers, enumerates map-related widget/class strings, and applies the stricter locator virtual-dispatch scan.

Interpretation guardrail: `SMapTagPanel` is confirmed to be a map-tag UI component, but it is not yet proven to be the BigMap root or the code that filters `ShowInBigMap`.


## Progress update — 2026-12-25 15:15 — exporter inspection and active Pak inventory

The read-only exporter inspection completed with `INSPECTION_STATUS=PASS`.

Existing exporter:
- Project: `~/SilverPalaceMapInventory/chest_probe/MapLuaModuleExport.csproj`
- Target framework: `.NET 11`
- It compiles `MapLuaModuleExport.cs` and references the local `CUE4Parse` project.
- A prior Debug build exists at `chest_probe/bin/Debug/net11.0/MapLuaModuleExport.dll`.
- The inspection output did **not** include the source body or CLI argument parsing, so invocation syntax, mount roots, key handling, and output path are not yet confirmed. Do not guess its command line or create a replacement exporter.

Active content inventory observed:
- Current normal content directory: `PersistentDownloadDir/Paks/Normal-1.0.0.35-001`.
- Latest visible script-release directory: `PersistentDownloadDir/Paks/Base-1.0.0.34-Script_Release-002`, containing `pakchunk0-base-scriptrelease-iosclient_21_p.pak`.
- The app bundle also contains base script-release content at `cookeddata/silverpalace/content/paks/pakchunk0_scriptrelease-iosclient.pak` and related IoStore containers.
- Older `Normal-1.0.0.20` through `1.0.0.23` patch directories remain present. Any export must explicitly prioritize the current mount order and avoid silently selecting an older copy.
- No loose target `.luac` files were found in the searched output directories.

Next action:
1. Read the actual `MapLuaModuleExport.cs` source, especially argument parsing, provider construction, AES key loading, mount logic, target path matching, and output writing.
2. Reuse that exporter only after its CLI and archive selection are verified.
3. Export exactly the three runtime paths: `s_CSM_M_Map.luac`, `DataEnumTypeConfig.luac`, and `s_BW_CO_WorldCollectionSystem.luac`.
4. Record the source container, uncompressed size, first 32 bytes, bytecode header fields, and SHA-256 for each output.
5. Keep all exports in a separate analysis directory; do not alter any source PAK/UTOC or installed game assets.

No game files were changed by this inspection.


## Progress update — 2026-12-25 15:15 — existing Lua exporter is not yet suitable

The full source of `chest_probe/MapLuaModuleExport.cs` was inspected from the user's terminal output.

Confirmed limitations:
- The exporter explicitly registers only the app-bundle `pakchunk0-project-iosclient.pak`, `pakchunk0-logicres-iosclient.utoc`, and `pakchunk0-extern-iosclient.utoc`.
- Its source scan is limited to the Project PAK and LogicRes reader. It does not register the current downloaded Script Release PAK.
- Its name/content search terms are `UMG_MapView_Bind`, `SubModule_MapUI`, `MapView`, and `MiniMap`; these do not target the three required module names.
- It excludes only the old path token `1.0.0.33-001`, not a positively selected active Script Release package.
- It requires `/tmp/SilverPalace_AES_Key_All342.txt` by default. The user's inspection confirmed that exact file is currently absent.
- The inspection helper then failed at line 41 because its `find` expression was emitted with incorrect shell escaping. No package extraction was attempted and no game files were changed.

Current target package inventory:
- Downloaded base Script Release directory reported earlier: `Base-1.0.0.34-Script_Release-002`, with `pakchunk0-base-scriptrelease-iosclient_21_p.pak`.
- App-bundle Script Release PAK also exists: `cookeddata/silverpalace/content/paks/pakchunk0_scriptrelease-iosclient.pak`.
- Normal content directory reported: `Normal-1.0.0.35-001`.
- The exact active mount precedence between app-bundle and downloaded Base Script Release still needs verification.

Next action:
1. Locate the existing 342-entry AES mapping file by filename only; never print key contents.
2. Inventory all Script Release `.pak/.utoc/.ucas` files in the current downloaded Base directory and app bundle, including file type and size.
3. Inspect the active package/container naming and determine which Script Release source is mounted for this game build.
4. Only then create a read-only CUE4Parse export path using the existing local CUE4Parse project. Do not invoke the current MapLuaModuleExport with guessed arguments.


## Progress update — 2026-12-25 15:16 — Script Release inventory and missing AES map

The corrected inventory helper completed with `INVENTORY_STATUS=PASS`.

Observed facts:
- No AES mapping file matching the searched names was found under `~/SilverPalaceMapInventory`; `/tmp/SilverPalace_AES_Key_All342.txt` is also absent.
- The previous MapLuaModuleExport requires that exact 342-entry map by default, so it cannot currently run with its default inputs.
- App-bundle Script Release PAK exists at `cookeddata/silverpalace/content/paks/pakchunk0_scriptrelease-iosclient.pak`, size 18,901,094 bytes.
- Downloaded Base Script Release PAKs include:
  - `Base-1.0.0.34-Script_Release-001/pakchunk0_scriptrelease-iosclient_21_P.pak`, 65,829 bytes.
  - `Base-1.0.0.34-Script_Release-002/pakchunk0-base-scriptrelease-iosclient_21_p.pak`, 56,554 bytes.
  - Later directories `Base-1.0.0.36`, `.37`, `.38`, and `.39` also exist, with different chunk revision suffixes.
- `Base-1.0.0.35-Script_Release` was not present in the inventory.
- The current normal content directory is `Normal-1.0.0.35-001`.

Interpretation guardrail:
- Do not assume the .34 Base Script Release PAK is active merely because Normal content is .35.
- Do not assume the later .36-.39 directories are active either; they may be staged, cached or from a different update stream.
- `file` output labeling several .pak files as audio index data is not authoritative for Unreal PAK format; CUE4Parse is the relevant parser.
- No extraction was attempted and no game assets were changed.

Next action:
1. Search the user's home directory and temporary directories for the existing AES mapping file by filename only; never print key contents.
2. If found, report path, size, timestamp, line count, and SHA-256 only.
3. Identify the active Script Release package by checking available game version/build metadata and the container patch sequence, not by guessing from directory names.
4. Only then export the three target .luac files from the verified active source container(s).


## Correction — AES mapping source located in neznay (2026-12-25)

The AES file was already committed in this repository; the previous local search was incorrectly scoped to `~/SilverPalaceMapInventory`, `/tmp` and Downloads and did not search the `~/neznay` checkout.

- Repository path: `archive/data/AES_Key.txt`
- Expected local checkout path: `~/neznay/archive/data/AES_Key.txt`
- Tracked file size: 109,028 bytes (Git tree); fetched text: 109,026 bytes.
- Parsed mappings: 343 total, all 343 GUIDs unique.
- Exactly one mapping is the all-zero GUID Default key; the remaining 342 are non-zero named container keys.
- The file header/comments explicitly identify the zero-GUID Default key and describe the remaining named container mappings.
- This explains the earlier “342 keys” description: it counts non-zero named mappings, not the extra zero-GUID Default entry.

Important exporter detail:
- The existing `MapLuaModuleExport.cs` parser currently counts all matching rows and hard-fails unless `keys.Length == 342`. Passing `archive/data/AES_Key.txt` unchanged will therefore fail (343 rows).
- The same exporter separately extracts and validates the zero-GUID Default key from the app executable. The correct parser behavior is to exclude the zero-GUID row from the named-key array (or deliberately treat it as the default and avoid double-submitting it), then validate exactly 342 unique non-zero GUID mappings.
- Do not copy the key file into `/tmp` merely to make it visible to the exporter. Use the existing path `~/neznay/archive/data/AES_Key.txt` directly as the input path in the future extraction command/project.
- The earlier `automap-transfer/UiAesKeySearch_Report_20261225.txt` scanned only `~/SilverPalaceMapInventory`, `/tmp`, and Downloads; it did not inspect `~/neznay`, so its “not found” result was scoped and is not contradictory.

No AES key material is reproduced in this plan or in the chat.


## Lua bytecode extraction implementation added — 2026-12-25

Added a new, non-destructive exporter (existing exporters left unchanged):
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaBytecodeExtract.cs`
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaBytecodeExtract.csproj`

Behavior:
- Reads `~/neznay/archive/data/AES_Key.txt` directly (no local copy and no key values in output).
- Validates exactly 343 distinct GUID mappings: 342 non-zero named container keys and one zero-GUID Default key.
- Validates the zero-GUID key against the installed app's `pakchunk0-extern-iosclient.utoc` before submitting it.
- Sets `ReadScriptData=true`.
- Registers the app-bundle `pakchunk0_scriptrelease-iosclient.pak` and every downloaded `*scriptrelease*.pak` under `PersistentDownloadDir/Paks`, including historical/future candidate revisions. This is intentionally an inventory/export pass; it does not assert which candidate is active.
- Exports only exact target module basenames:
  - `s_CSM_M_Map.luac`
  - `DataEnumTypeConfig.luac`
  - `s_BW_CO_WorldCollectionSystem.luac`
- When a target is present in multiple containers, keeps each copy under a source-specific output directory for comparison.
- For each extracted copy records source container path, container size, virtual path, uncompressed byte count, SHA-256, first 32 bytes and output path.
- Raw extracted files default to `~/SilverPalaceMapInventory/map_image_probe/lua_bytecode_extract_20261225/`.
- Report defaults to a uniquely timestamped file under `~/neznay/archive/reports/`.
- Does not modify game files, archives, or the AES map.

Run from `~/neznay` after pulling the latest commit:
`dotnet run --project archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaBytecodeExtract.csproj --configuration Release`

Expected next decision from the report:
- Compare where each target appears, package revisions, uncompressed sizes, hashes and headers.
- If the same module appears in the app-bundle PAK and a downloaded patch PAK, treat the patch/container precedence as unresolved until verified against runtime observations; do not assume the highest version directory is active.
- Only after this inventory should we choose the authoritative module copy and inspect Lua bytecode format/disassembly.


## First Lua extraction attempt failed at Default-key validation — 2026-12-25

User ran the initial `SilverPalaceLuaBytecodeExtract.csproj` and it stopped at:
`Zero-GUID key from neznay/archive/data/AES_Key.txt failed Extern UTOC validation.`

Interpretation:
- The 342 non-zero named GUID mappings passed the file-format/count/uniqueness checks, but this run did not establish that all 342 keys mount the downloaded Script Release archives.
- The zero-GUID row in `archive/data/AES_Key.txt` does not validate against the currently installed app-bundle `pakchunk0-extern-iosclient.utoc`.
- Do not silently substitute or assume that row is current. The earlier exporter and `DefaultKeyProbe.cs` use a separate known method: read 32 bytes from the installed `SilverPalaceClient` at Mach-O VA `0x10A8249F8`, then validate those bytes against the exact Extern UTOC before calling `SubmitKey`.
- The MSB3246 warning appeared during build, but the process compiled/launched and reached the explicit runtime AES validation exception; it is not the reported stopping condition.

Added V2 files:
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaBytecodeExtractV2.cs`
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaBytecodeExtractV2.csproj`

V2 changes:
- Named GUID keys are still read from `~/neznay/archive/data/AES_Key.txt`, with exactly 342 unique non-zero GUIDs required.
- The zero-GUID row is counted for file integrity but is not used as the Default key.
- V2 attempts to read the Default key from the currently installed app executable at VA `0x10A8249F8`.
- It validates that candidate against the exact app-bundle Extern UTOC.
- If embedded Default-key extraction or Extern validation fails, V2 records the failure and continues with named-key Script Release PAK mounting rather than aborting before the useful export attempt.
- The three target Lua chunks are exported independently wherever a source reader is mounted.
- New output directory: `~/SilverPalaceMapInventory/map_image_probe/lua_bytecode_extract_20261225_v2/`.
- New report filename prefix: `SilverPalace_LuaBytecodeExportV2_`.

Run after `git pull --ff-only` from `~/neznay`:
`dotnet run --project archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaBytecodeExtractV2.csproj --configuration Release`

If the embedded Default key fails too, report the failure details and proceed using whichever Script Release containers mount with named keys. Do not retry V1 or treat the zero-GUID row as verified.


## V2 Script Release inventory result — 2026-12-25 15:30

Report: `archive/reports/SilverPalace_LuaBytecodeExportV2_20261225_153003.txt` (commit `952e8a4`).

Observed:
- AES file passed validation: 342 unique non-zero GUID mappings, with the separate zero-GUID row deliberately unused.
- Embedded key bytes were read from current installed executable at VA `0x10A8249F8`, but their SHA-256 fingerprint is `CEFEE79F9788A6A967ADF4CF77C838E3CFD5811B2D0E51BF864971435C6B131B`; that candidate failed exact Extern UTOC validation.
- Provider reported `Initial VFS mounts=0` and `Mounted by named GUID keys=0`.
- 29 Script Release PAK candidates were found, but V2 exported no Lua files and marked all 29 as not mounted.
- V2 did not report `UnloadedVfs`, registered-reader inventory, VFS registration errors, or required GUIDs. Therefore its `NOT_MOUNTED` status cannot distinguish registration/parser failure from registered-but-encrypted readers.

A review of CUE4Parse's current `AbstractVfsFileProvider` implementation confirms:
- `RegisterVfs(string)` attempts to construct a PAK or IoStore reader and stores successfully parsed readers in `UnloadedVfs`.
- Registration exceptions are caught internally and emitted through CUE4Parse logging, rather than propagated to the caller.
- `Mount()` intentionally skips encrypted readers until a key is submitted.
- `SubmitKeys()` only attempts readers whose `EncryptionKeyGuid` matches one of the submitted GUIDs.
Thus the missing diagnostics are essential; do not conclude that all 342 keys are wrong or that the PAK files are invalid based on V2 alone.

Added V3 diagnostics:
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaContainerDiagnosticsV3.cs`
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaContainerDiagnosticsV3.csproj`

V3 records:
- Exact container file existence, sizes, SHA-256 and first 32 bytes.
- CUE4Parse registration events and captured registration log messages.
- Every registered reader in both `MountedVfs` and `UnloadedVfs`, with reader type, path, encryption status, directory-index status, encryption GUID, and whether that GUID exists in the AES map.
- Required GUIDs and the subset matched by the 342 named mappings.
- Number of matching keys submitted, resulting mount counts, and the same exact Extern Default-key validation status.
- It exports target Lua files only if an appropriate source reader actually mounts.

Run from `~/neznay`:
`dotnet run --project archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaContainerDiagnosticsV3.csproj --configuration Release`

Expected next action:
- Inspect the registered reader list and captured CUE4Parse logs first.
- If VFS registration failed, address the reported parser/format failure.
- If readers are registered but their GUIDs are absent from the AES map, recover only the missing keys from an appropriate verified source.
- If GUIDs match but the readers do not mount, distinguish wrong-key failures from missing/invalid directory indexes.
- Do not retry V1/V2, alter existing archives, or assume the embedded Default-key VA is still current.


## Custom Script Release PAK footer decoded — 2026-12-25 15:40

V5 report:
`archive/reports/SilverPalaceLuaPakFooterDiagnosticsV5_20261225_154022.txt`
(commit `c63ca52`).

Confirmed across all 29 registered Script Release PAK candidates (including the app-bundle PAK):
- The standard PAK magic `0x5A6F12E1` is at the same footer-relative position: 204 bytes before EOF.
- Footer version is 11, GUID is all-zero, and the index is marked encrypted.
- CUE4Parse correctly recognizes magic, version, GUID, encrypted flag and index hash.
- CUE4Parse's generic SilverPalace reader treats the two 64-bit index fields as signed encoded values; they therefore appear negative and outside the file.
- Comparing the raw 64-bit values immediately after the version with CUE4Parse's parsed values shows that **both IndexOffset and IndexSize are XOR-obfuscated with the same constant** for every candidate:
  `0x8B3C9F2A5E1D7046`.
- Applying that transform yields positive, AES-block-aligned index sizes and index ranges inside each PAK. The decoded fields also reproduce the expected range pattern across all 29 files.
- This explains the V4 `ArgumentOutOfRangeException`: `TestAesKey()` was being given an invalid index range because the generic parser does not implement Silver Palace's footer transform. V4's exceptions did **not** establish that either AES candidate was wrong.

Important distinction:
- The XOR footer transform is a custom format detail, not an AES key and not evidence that the actual AES key has been recovered.
- The two AES candidates remain unverified: the zero-GUID row from `AES_Key.txt` and the candidate read from the installed executable at VA `0x10A8249F8`.
- No game files or PAK contents have been modified.

Added V6 diagnostic/exporter:
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaPakFooterXorKeyDiagnosticsV6.cs`
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaPakFooterXorKeyDiagnosticsV6.csproj`

V6 reads the custom footer, decodes the index fields, patches only the in-memory CUE4Parse reader metadata, and tests both AES candidates against the decrypted index mount-point bytes. If a candidate validates, it attempts to mount and export the three target Lua chunks to a separate V6 output directory. It never writes to the PAKs or prints AES key values.

Next action: run V6 from `~/neznay` after pulling `main`; use its per-PAK AES validation and mount/export summary to decide which key, if any, is valid.


## Progress update — 2026-12-25 15:40 — Script Release PAK footer XOR identified

V3 report: `archive/reports/SilverPalace_LuaContainerDiagnosticsV3_20261225_153544.txt` (commit `f522547`).

- All 30 readers registered: 29 Script Release PAK candidates plus the app-bundle Extern reader.
- All 30 remained unloaded and reported the zero GUID as their required key.
- The AES map's zero-GUID row and the embedded candidate did not mount the Extern reader.
- This result did not yet establish that the candidate keys were wrong; the PAK reader's parsed index ranges had not been validated.

V4 report: `archive/reports/SilverPalace_LuaPakDefaultKeyDiagnosticsV4_20261225_153843.txt` (commit `a68509b`).

- Both candidate keys returned no per-PAK passes, but every call to `TestAesKey()` encountered `ArgumentOutOfRangeException`.
- Therefore the V4 per-PAK results are inconclusive: `TestAesKey()` first reads bytes using the reader's parsed index offset and size, and those values were not yet known to be valid.

V5 report: `archive/reports/SilverPalace_LuaPakFooterDiagnosticsV5_20261225_154022.txt` (commit `c63ca52`).

- All 29 candidates contain the standard PAK magic `0x5A6F12E1` and version 11.
- The footer stores `IndexOffset` and `IndexSize` as 64-bit values XOR-masked with the same constant: `0x8B3C9F2A5E1D7046`.
- Independent decoding of each footer from its raw bytes produced valid index ranges for all 29/29 PAKs.
- Applying that XOR mask to the CUE4Parse-parsed values recovers the raw footer's decoded offset and size exactly for every candidate.
- CUE4Parse's generic `FPakInfo` parser does not currently apply a Silver Palace-specific decode for these two fields. Its resulting negative values explain the V4 `ArgumentOutOfRangeException` and invalidate the earlier key-test conclusion.
- The mask is a confirmed file-format transform, not evidence that either AES candidate is correct. Default-key validity remains unresolved.

V6 implementation added:
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaPakNormalizedFooterDiagnosticsV6.cs`
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaPakNormalizedFooterDiagnosticsV6.csproj`

V6 behavior:
- Reads the same 29 PAK candidates and verifies their version-11 footer.
- Makes separate local copies under `~/SilverPalaceMapInventory/map_image_probe/lua_bytecode_extract_20261225_v6/NormalizedPaks/`.
- Applies the confirmed XOR decoding only to the 16 footer bytes containing IndexOffset and IndexSize in those copies; original app/download PAKs are read-only and unchanged.
- Registers normalized copies with CUE4Parse, verifies that its parsed offsets and index hash match the decoded raw footer, and reruns the two candidate-key checks against valid index ranges.
- If a candidate validates, attempts to mount only matching copies and export the three target Lua chunks.
- Does not print or store AES key values.

V6 is committed to `main` (source fix commit `7c548db`; initial source commit `072326a`; project commit `d2d8560`). It has not yet been run on the Mac; build/runtime results and actual key validation are pending.

Next action: run V6 from `~/neznay` after `git pull --ff-only`, then inspect its report. Do not treat either previous V3/V4 key failure as definitive until this corrected test completes.


## Correction to the PAK footer interpretation — 2026-12-25 15:46

The first V6 run returned `Valid custom footers: 0/29`. Reviewing its arithmetic against the raw V5 `Tail320` bytes found that V6 applied the observed XOR relation in the wrong direction.

The raw footer layout starts 221 bytes before EOF:
- 16-byte zero GUID
- 1-byte encrypted-index flag
- 4-byte standard PAK magic
- 4-byte version
- 8-byte raw IndexOffset
- 8-byte raw IndexSize
- 20-byte index hash
- trailing compression/padding bytes

The raw footer values themselves are valid. Re-parsing all 29 V5 `Tail320` records independently confirms:
- Raw `IndexOffset` and `IndexSize` are both positive.
- Every raw index range is inside its PAK.
- Every raw index size is AES-block aligned.
- CUE4Parse's reported `Info.IndexOffset` and `Info.IndexSize` equal the corresponding raw footer values XOR `0x8B3C9F2A5E1D7046` for all 29/29 readers.

Therefore the safe in-memory normalization is to assign the **raw footer values directly** to the CUE4Parse reader's `FPakInfo` fields. Do not XOR the raw footer values again. V6's first run XORed them and so patched the readers with invalid huge values; its `perPakPass=0` is not a valid AES-key test.

Updated V6 implementation (commit `4c69674836ce16c8ee6c16be13b1d6374e1ffd8a`):
- Compares the CUE4Parse fields against the observed XOR relation as a diagnostic.
- Validates the raw footer range and AES alignment.
- Patches only the in-memory `FPakInfo` fields to the raw footer values.
- Repeats the candidate AES index tests and attempts mount/export.

No PAK files or game assets were changed. The raw-footer analysis establishes correct index ranges, not yet a correct AES key; the next V6 rerun is still needed to test the two candidates.


## V6 corrected footer validation and AES candidate result — 2026-12-25 15:49

Report: `archive/reports/SilverPalace_LuaPakFooterXorKeyDiagnosticsV6_20261225_154912.txt` (commit `5a7fc7f`).

Observed after correcting V6's XOR direction:
- Custom footer validation succeeded for all 29/29 PAK candidates.
- The raw footer Offset/Size ranges are valid and AES-block-aligned.
- CUE4Parse's parsed IndexOffset/IndexSize match the raw footer values XOR `0x8B3C9F2A5E1D7046`; the in-memory normalization now assigns the raw footer values directly.
- Both the zero-GUID row from `AES_Key.txt` and the embedded candidate extracted from executable VA `0x10A8249F8` returned `AES_INDEX_INVALID` for all 29 PAKs.
- Neither candidate mounted a PAK or exported Lua files.

This is now a valid negative result for these two candidates, but it does not establish that the 342 named AES keys are wrong. V6 only tested the zero-GUID and embedded candidates.

Added V7:
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaPakAllKeyValidationV7.cs`
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaPakAllKeyValidationV7.csproj`

V7 tests all 342 named AES keys from `AES_Key.txt`, plus the zero-GUID row and the embedded candidate, against every one of the 29 PAK index ranges after normalizing the raw footer fields in memory. It does not print key values. If a candidate validates, it attempts to mount that PAK and export the three target Lua modules to a dedicated V7 directory.

Run after pulling `main`:
`dotnet run --project archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaPakAllKeyValidationV7.csproj --configuration Release`

The V7 report will list only matching key GUIDs / candidate types, mount results, and exported asset metadata; no AES key bytes are written to the report.


## Script Release PAKs mounted and Lua modules exported — 2026-12-25 15:51

V7 report:
`archive/reports/SilverPalace_LuaPakAllKeyValidationV7_20261225_155142.txt`
(commit `4798c52`).

Confirmed:
- Custom footer validation: 29/29 PAKs.
- All 29 PAKs mounted successfully after assigning the raw footer IndexOffset/IndexSize in the in-memory CUE4Parse reader.
- V7 tested all 342 named AES GUID keys plus the zero-GUID row and executable-embedded candidate against each PAK.
- No named-key candidate appears among the successful matches.
- Every PAK reports `AES_KEY_MATCH_COUNT: 2`; the first logged match is the zero-GUID Default candidate. Because V7 tests named candidates first, then zero-GUID, then embedded candidate, and stops logging after the first successful mount, the second match is the embedded candidate. V7's early break means it does not explicitly write that second match to the report; compare the two candidate byte arrays by fingerprint/equality in V8.
- The zero-GUID candidate mounted all 29 PAKs.

Exports from the app-bundle Script Release PAK:
- `DataEnumTypeConfig.luac` — 127,323 bytes; SHA-256 `F52BB8FBFC1F11140DA5CBD115F07E34E018E789A4746D55AD55EA18B40E4C7E`.
- `s_BW_CO_WorldCollectionSystem.luac` — 29,278 bytes; SHA-256 `E167EB0B83FF31B036FB8AECD358160AE4CE20936E148A5608BE29325B6FE1B1`.
- `s_CSM_M_Map.luac` — 39,206 bytes; SHA-256 `4BC50A04488C027221887B98CC726DE7A6842061EE6D31ECC85992DB4208F3AC`.

An additional older copy of `s_CSM_M_Map.luac` was exported from `Base-1.0.0.10-Script_Release-001`:
- 39,206 bytes; SHA-256 `3F0FABE15286696BB9C3B3F6876ADB106ED7DFDBC2F4D755FE5EC538ED793C89`.
- Its hash differs from the app-bundle copy; preserve it as a historical comparison only. The runtime-authoritative copy should still be confirmed against a live `luaL_loadbufferx` observation if needed.

All three app-bundle chunks share the same 32-byte header:
`1B4C7561540019930D0A1A0A0408087856000000000000000000000028774001`.

Header interpretation matches the standard Lua 5.4 binary chunk format:
- signature `\x1bLua`, version byte `0x54`, official format byte `0`;
- `LUAC_DATA` signature `19 93 0D 0A 1A 0A`;
- instruction/integer/number widths `4/8/8`;
- endian-check integer `0x5678`;
- float-check number `370.5`;
- main closure upvalue count `1`.

This identifies the standard Lua 5.4 chunk header, but bytecode semantics must still be checked with a compatible 5.4 disassembler; do not assume there are no custom VM/opcode changes solely from the header.

Added V8 local analysis:
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLua54BytecodeAnalysisV8.cs`
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLua54BytecodeAnalysisV8.csproj`
- Rust decompiler dependency is pinned to `jte/lua-decompiler` commit `feef0240126d8b0e34db0dff4c63608ccb2aa265`, with Cargo `--locked`.
- V8 checks all three standard headers, compares the embedded Default candidate with the zero-GUID AES row using constant-time byte comparison, and records only SHA-256 fingerprints (never key material).
- If Git and Cargo are available, it clones/builds the pinned tool and attempts disassembly plus decompilation to a separate analysis directory. Inputs remain the V7 exports; no original game files are modified.

Next action: run V8 from `~/neznay` after pulling `main`; inspect its decompiler output/errors and compare the embedded/default key fingerprints.


## V8 compile correction — 2026-12-25

The first user-side V8 build stopped at CS1929 on the Lua signature check because the inline collection expression in `Span<byte>.SequenceEqual([...])` did not infer byte element type on the user's compiler.

Fixed in commit `897de9798a82b2c21064f9750745c5385ae57284`:
- Declare `ReadOnlySpan<byte> luacSignature = [0x1B, 0x4C, 0x75, 0x61]`.
- Compare with `SequenceEqual(luacSignature)`.
- No other analysis logic or source assets changed.

Next: pull `main` and rerun V8. The local Rust clone/build was never reached in the failed run.


## V8 Cargo path discovery correction — 2026-12-25 15:57

V8 report `archive/reports/SilverPalace_Lua54BytecodeAnalysisV8_20261225_155722.txt` confirms:
- All three Lua chunks pass the standard Lua 5.4 header checks.
- Embedded key SHA-256 fingerprint exactly equals the zero-GUID row fingerprint; bytewise comparison is `True`.
- Decompiler build was skipped because `git` was found at `/opt/homebrew/bin/git` but `cargo` was not present in the process PATH.

Fixed V8 in commit `b8e5bbdb79b09118a5298ed080a11e038a7399d8`:
- `FindExecutable` now searches `~/.cargo/bin`, `/opt/homebrew/bin`, and `/usr/local/bin` before PATH.
- `RunProcess` prepends the chosen executable's directory to the child PATH, so invoking Cargo by absolute path also lets it find sibling Rust tools such as rustc and rustup.
- No dependencies or analysis outputs changed.

Next: pull and rerun V8. If Cargo still is not found, Rust's Cargo toolchain is not installed at the standard macOS paths or in PATH; report that explicitly rather than attempting an implicit install.


## Rust installed; Lua 5.4 decompiler successful — 2026-12-25 16:01

Rust stable was installed on the user's Mac via rustup:
- rustc `1.101.0`
- cargo `1.101.0`
- aarch64-apple-darwin.

V8 successful report:
`archive/reports/SilverPalace_Lua54BytecodeAnalysisV8_20261225_160122.txt`
(commit `f470fb6`).

Confirmed:
- Cargo clone/fetch/checkout succeeded at pinned `jte/lua-decompiler` commit `feef0240126d8b0e34db0dff4c63608ccb2aa265`.
- Cargo Release build succeeded.
- All three target Lua 5.4 chunks parsed and disassembled/decompiled successfully (exit code 0, stdout Done.).
- `s_CSM_M_Map.luac` output: 46,390 bytes / 1,253 lines; SHA-256 `6C67FD60A1792D72BAA67DEC47F4C6DF27550DF262B27EE3AF1E9E0E062F7F9E`.
- `s_BW_CO_WorldCollectionSystem.luac` output: 37,946 bytes / 962 lines; SHA-256 `7AA90816468E1EC1BEB30C629712A01C1F8D682D55827DDED011159E2E876C37`.
- `DataEnumTypeConfig.luac` output: 111,996 bytes / 4,970 lines; SHA-256 `C3D334C94DFC1B199C60411AF6CC0A55CD2AF2558C6B0C0616514B2B93173E68`.
- Embedded key equals zero-GUID AES row bytewise: True.

V10 source exporter added:
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceMapModuleSourceExportV10.cs`
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceMapModuleSourceExportV10.csproj`
- It packages the full decompiled `s_CSM_M_Map` module into a report under `archive/reports`, preserving source hash/length metadata. Static output is explicitly marked as decompiler output, not original Lua source.

Next: user runs V10 and pushes its report. Analyze the decompiled map module; locate `IsNeedRefreshTag`, `ShowInBigMap`, TagType config lookups, and refresh/update flow. Use other two decompiled modules only if cross-module call chains require them.


## Map query-path confirmation — 2026-12-25 16:03

V10 decompiled `s_CSM_M_Map.luac` report:
`archive/reports/SilverPalace_sCSM_M_MapDecompiledV10_20261225_160241.txt`.

Static call path:
- `QueryBigMapTagData` obtains the active `MapStatus`, converts the requested map viewport to world coordinates, then calls `WorldMapData:QueryWorldMapTagsData`.
- `GetTagInfoWrap` calls `IsNeedRefreshTag` before producing a map wrapper.
- `IsNeedRefreshTag` first requires `TagInfo:IsLocationValid()` and `MapTagUnlock:IsTagUnlockCanShow(TagInfo)`.
- For `TagType=41`, `TagCfg.ShowInBigMap` is false. On the BigMap branch the function returns false before the tag can become a visible wrapper.
- `SetTagDataByNPCInfo` copies `NPCInfo.IconID` into `Param.IconID`; this is consistent with the previously confirmed collection-object parameter path. The exact targeted `IconID=101033` predicate must remain per-tag, not a global config toggle.

The narrow logical exception to evaluate later is:
- Keep location-validity and unlock checks unchanged.
- When `MapStatus.MapType == BigMapEnum`, allow only `TagInfo.TagType == 41 && TagInfo.IconID == 101033` through the currently false `ShowInBigMap` branch.
- Leave MiniMap and every other tag's original behavior unchanged.

Added V11 exporter:
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaMapDependencyExportV11.cs`
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaMapDependencyExportV11.csproj`
- It repeats V7's verified read-only custom-footer normalization and AES/VFS mount path, then exports only `lt_Common_Map_WorldMapData.luac` from every candidate Script Release PAK where present.
- The exporter writes to a new V11 analysis directory and report; original PAKs and installed game files remain read-only.

Next:
1. Pull `main` and run V11.
2. Share the generated `GITHUB_REPORT` commit link.
3. Decompile and inspect `WorldMapData:QueryWorldMapTagsData` to verify the complete candidate-to-filter path and identify any additional map-grid gate before choosing an integration point.


## WorldMapData dependency export — 2026-12-25 16:06

V11 report: `archive/reports/SilverPalace_LuaMapDependencyExportV11_20261225_160608.txt`.

Confirmed:
- Custom Script Release PAK footer validation passed for 29/29 candidates; all 29 candidates mounted.
- `lt_Common_Map_WorldMapData.luac` was found in the app-bundle AppBundle_ScriptRelease PAK.
- Exported size: 4,896 bytes. SHA-256: `0912967E4E1978EF2987C63DA2CE1E44DF8865D057EB0807DD68DDCAB0222D8B`.
- No copy was found among the 28 downloaded Script Release PAK candidates in this inventory.

Added V12:
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaWorldMapDataAnalysisV12.cs`
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaWorldMapDataAnalysisV12.csproj`
- It verifies the exact V11 chunk SHA-256, invokes the already-built pinned Lua 5.4 decompiler, and writes full disassembly and decompiled Lua text to a standalone report. It only reads the exported chunk and local decompiler executable.

Next: run V12, then inspect WorldMapData query traversal, grid-building and viewport predicates to confirm whether IsNeedRefreshTag is the only semantic visibility gate.


## V12 path correction — 2026-12-25

First V12 run stopped before disassembly because its hard-coded decompiler directory was `lua-decompiler-feef024` (7-character prefix), while V8 created `lua-decompiler-feef0240` using the pinned commit's first eight characters. Corrected V12 to use the exact V8 directory. No input or game files were changed; the failed attempt did not produce an analysis report.


## WorldMapData query-path findings — 2026-12-25 16:09

V12 report: `archive/reports/SilverPalace_LuaWorldMapDataAnalysisV12_20261225_160843.txt`.

Confirmed from static Lua 5.4 disassembly/decompilation:
- `QueryWorldMapTagsData` reads `MapStatus:GetCurZoomLevel()`.
- It queries either the user-selected `CurFilterLayerMap` layers or all `LayerData` layers via `QueryLayerTagsData(CurZoomLevel, PosX, PosY, SizeX, SizeY, QueryTagUIDList)`.
- It then resolves each UID through `MapSys.TagUniqueMap`, calls `MapSys:GetTagInfoWrap(MapStatus, TagInfo)`, and appends only non-nil wrappers.
- This module has no second explicit `ShowInBigMap` or `IconID` visibility rule. The per-tag BigMap policy remains in `IsNeedRefreshTag`; spatial, zoom and optional layer-filter rules precede it.
- `SetMapTagData` assigns tags to a layer based on the configured LayerType and calls `CanSetTagWhenLimitLayer` when creating a layer.

Added V13 exporter for the next dependency:
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaMapLayerBaseExportV13.cs`
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaMapLayerBaseExportV13.csproj`
- Reuses the verified read-only V7 PAK/footer/key mount path and exports only `lt_Common_Map_MapLayerBase.luac` to a separate V13 output directory.

Next: inspect `QueryLayerTagsData`, zoom visibility, grid indexing and viewport tests to ensure the eventual BigMap exception does not bypass normal map selection behavior.


## MapLayerBase dependency export — 2026-12-25 16:10

V13 report: `archive/reports/SilverPalace_LuaMapLayerBaseExportV13_20261225_160944.txt`.

Confirmed:
- The V13 read-only exporter mounted all 29 candidate Script Release PAKs after validating all 29 custom footers.
- `lt_Common_Map_MapLayerBase.luac` was found in the app-bundle AppBundle_ScriptRelease PAK.
- Exported size: 6,675 bytes; SHA-256: `70C4C1B9E00B54EF025B957995A314E00553D283E47DB29BC053B8BC91A85588`.
- No copies were found in the 28 downloaded Script Release PAK candidates.

Added V14:
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaMapLayerBaseAnalysisV14.cs`
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaMapLayerBaseAnalysisV14.csproj`
- V14 verifies the V13 chunk hash, then runs the pinned Lua 5.4 disassembler and decompiler and packages both complete outputs in a report.

Next: inspect `QueryLayerTagsData`, zoom visibility, grid indexing and viewport tests. Keep all existing candidate filtering intact when assessing the one-tag BigMap visibility exception.


## MapLayerBase grid/query findings — 2026-12-25 16:11

V14 report: `archive/reports/SilverPalace_LuaMapLayerBaseAnalysisV14_20261225_161104.txt`.

Confirmed from static Lua bytecode analysis:
- `BuildLayerGrids` creates one C++ map grid for every configured zoom level for each layer.
- A TagInfo is inserted into a zoom grid only when `TagInfo:IsInCurZoomLevel(MapSys, Level)` and `TagInfo:IsLocationValid()` both return true.
- `QueryLayerTagsData` selects the grid for the requested current zoom level, calls `CppMapSystem:QueryTagsData(GridID, PosX, PosY, SizeX, SizeY)`, and de-duplicates returned Tag UIDs. It has no `ShowInBigMap` or IconID predicate.
- User layer filtering occurs above this function in `QueryWorldMapTagsData` through `CurFilterLayerMap`; preserve it.
- MiniMap visibility is a separate path: `TryAddTagToMiniMap` consults `ShowInMiniMap`, records the tag in `MiniMapTags`, and optionally adds it to the MiniGrid. The BigMap marker change must not alter this path.
- After grid candidate retrieval, the BigMap path still calls `GetTagInfoWrap` -> `IsNeedRefreshTag`, where the `ShowInBigMap` rejection is applied.

Added V15 exporter for `lt_Common_Map_TagInfo.luac`:
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaTagInfoExportV15.cs`
- `archive/source/tools/map_asset_inventory/chest_probe/SilverPalaceLuaTagInfoExportV15.csproj`
- It reuses the already validated read-only V7 PAK mounting and exports only this class to a separate V15 directory.

Next: inspect `UpdateParam`, `IsLocationValid`, and `IsInCurZoomLevel` to verify TagInfo field persistence and the remaining location/zoom predicates.
