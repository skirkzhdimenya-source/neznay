# Silver Palace — MapStreaming Lua Exporter Handoff

Date: 2026-12-25 (Europe/Brussels)

## Purpose

Continue the Silver Palace BigMap investigation by locating and decompiling the Lua module `s_CSM_M_MapStreaming`. The user has confirmed that `libSPBigMapPatch_V4_2.dylib` works for chest markers; the remaining issue under investigation is limited/nearby visibility. Do not restart already-confirmed V4.2 validation.

The reason to inspect `s_CSM_M_MapStreaming` is to determine whether it participates in world/collection streaming or map-tag loading. Its presence in the AppBundle PAK has not yet been confirmed or disproved.

## Critical AES fact — do not repeat the 342/343 mistake

The valid AES mapping is **342 named GUIDs plus one zero-GUID row**, for **343 unique GUID entries total**.

Evidence:
- Existing report: `archive/reports/SilverPalace_LuaPakAllKeyValidationV7_20261225_155142.txt`.
- That report explicitly says: `AES mapping validation: PASS (342 named GUIDs + 1 zero-GUID row)`.
- The same report records `Named AES candidates: 342` and `Total AES candidates tested per PAK: 344`. Do not confuse the 343 mapping rows with the 344 candidates tested per PAK; the extra candidate is handled separately by the V7 probe.
- The current Mac file `~/neznay/archive/data/AES_Key.txt` was counted locally and has 343 entries. This matches the established format.
- The failed exporter run reported `AES validation failed: entries=343, unique GUIDs=343`. This is a bug in the new exporter's validator/assumption, **not evidence that the AES file is wrong**.

Rules:
1. Never demand only 342 total entries from this AES mapping.
2. Validate the structure: 342 named/nonzero GUID entries plus exactly one zero-GUID entry, 343 unique GUIDs total.
3. Do not delete the zero-GUID row, remove an entry, alter key values, or replace this file to satisfy a mistaken hard-coded count.
4. Never print or commit AES key values. Counts, GUID category counts, and non-secret fingerprints are sufficient.

## Confirmed local paths and assets

- Repository: `skirkzhdimenya-source/neznay`, branch `main`.
- Existing AES map: `~/neznay/archive/data/AES_Key.txt` (present; 343 entries).
- Wrong path previously tried and confirmed absent: `/tmp/SilverPalace_AES_Key_All342.txt`. Do not reuse it.
- Original exporter source: `~/SilverPalaceMapInventory/chest_probe/MapLuaModuleExport.cs`.
- Original project: `~/SilverPalaceMapInventory/chest_probe/MapLuaModuleExport.csproj`.
- AppBundle Script Release PAK:
  `~/Library/Containers/io.playcover.PlayCover/Applications/com.elementagames.silverpalace.apple.app/cookeddata/silverpalace/content/paks/pakchunk0_scriptrelease-iosclient.pak`.
- That PAK was locally confirmed to exist (about 18 MB).
- Existing compiled managed assemblies:
  `~/SilverPalaceMapInventory/chest_probe/bin/Debug/net11.0/`.
  This directory already contains `CUE4Parse.dll` and its managed dependency DLLs.

## V7 facts about AppBundle Script Release

The V7 validation report above records:
- PAK: `AppBundle_ScriptRelease`.
- Footer GUID is zero; encrypted index; custom PAK footer version 11.
- Raw index offset: 18,385,897.
- Raw index size: 130,832.
- Embedded/default zero-GUID key matched.
- Mount succeeded with **7,293 files**.
- V7 also recorded a custom metadata normalization relation:
  `parsed Info fields = raw footer fields XOR 0x8B3C9F2A5E1D7046`.
- The report says the CUE4Parse metadata normalization was done in memory; do not modify the source PAK on disk.

The V7 report exported several known Lua assets, including:
- `SilverPalace/Content/ScriptBytecode/MOBILE/s_CSM_M_Map.luac`
- `SilverPalace/Content/ScriptBytecode/MOBILE/s_BW_CO_WorldCollectionSystem.luac`

It does **not** establish that `s_CSM_M_MapStreaming` was included in that targeted export. A dedicated path search/export is still required.

## Current attempted exporter state

A separate working copy was created at:
`~/SilverPalaceMapInventory/chest_probe/map_streaming_exporter_v1/`

Files:
- `MapStreamingLuaExport.cs` — copy of the original exporter with attempted AppBundle Script Release registration and a path filter for `s_CSM_M_MapStreaming`.
- `MapStreamingLuaExport.csproj` — separate project file.

Do not overwrite or patch the original `MapLuaModuleExport.cs` or its original `.csproj`.

### Build history and correct approach

An initial project-reference build attempted to rebuild `CUE4Parse-Natives` through CMake and failed in third-party ACL C++ headers with `G6FEDC508`, followed by `MSB3073`. This is unrelated to the Lua exporter source.

The nested project was then changed to reference the already-built managed assemblies using:
`<Reference Include="$(MSBuildThisFileDirectory)../bin/Debug/net11.0/*.dll" />`

That build succeeded:
- `MapStreamingLuaExport net11.0 succeeded`
- Build completed in about 1.3 seconds.
- No CMake/native rebuild was triggered.

Keep this prebuilt-assembly approach for the small exporter. Do not rebuild CUE4Parse from source or modify third-party ACL/CMake files merely to compile this utility.

### Last runtime result

Running the compiled exporter with:
`~/neznay/archive/data/AES_Key.txt`

aborted at `MapStreamingLuaExport.cs:line 42` with:
`AES validation failed: entries=343, unique GUIDs=343`

This is the already-diagnosed 342-vs-343 validation bug. The next code change should fix the validator structurally (342 named GUIDs + exactly one zero GUID), then rerun. Do not change the AES map.

## Next technical steps

1. Inspect line 42 and the AES parser in `map_streaming_exporter_v1/MapStreamingLuaExport.cs`. Fix only the incorrect count/validation assumption. Preserve uniqueness checks and explicitly verify one zero GUID plus 342 named GUIDs.
2. Build the nested project using its existing managed-DLL references. Do not return to the failing CUE4Parse project reference.
3. Run the exporter against the existing AppBundle Script Release PAK and the correct AES map.
4. If mounting then fails, inspect the existing proven implementation in `chest_probe/DefaultKeyProbe.cs` and reproduce the V7 custom-footer normalization **in memory**. The old `MapLuaModuleExport.cs` may not contain the V7 footer normalization logic; do not assume it can mount this custom PAK just because it handled other PAKs.
5. Search the mounted Script Release reader by path for `s_CSM_M_MapStreaming` and export the matching bytecode unchanged. Record whether the path exists, the exact virtual path, byte length, and SHA-256. Do not claim successful export until the file exists and the hash is recorded.
6. Only after a successful export, decompile/analyze the module and trace its relation to the “nearby only” visibility issue.

## Process rules to prevent repeated mistakes

- Use confirmed paths from this handoff and existing reports. Do not invent temporary paths such as `/tmp/SilverPalace_AES_Key_All342.txt`.
- Before proposing a run command, read the actual source/project inputs and verify that every required path exists.
- Prefer one small, targeted diagnostic or one precise patch. Do not send long brittle shell scripts that perform many speculative text replacements.
- Never repeat a diagnostic the user has already run or ask for output already supplied.
- Separate and label outcomes accurately: build success is not runtime success; a mount is not an export; an export is not a successful decompilation.
- Do not infer the module is absent unless the correct AppBundle PAK is mounted and its complete file index has been searched.
- Preserve the original exporter and source PAKs. Keep experiments isolated in the nested exporter directory.
- Keep this task focused on transparent compatibility/reverse-engineering analysis. Do not implement concealment or anti-cheat bypass behavior.

## Related confirmed state

- User-confirmed working artifact: `libSPBigMapPatch_V4_2.dylib`.
- Relevant existing analysis reports are under `archive/reports/`, particularly:
  - `SilverPalace_LuaPakAllKeyValidationV7_20261225_155142.txt`
  - `SilverPalace_sCSM_M_MapDecompiledV10_20261225_160241.txt`
  - `SilverPalace_LuaMapLayerBaseAnalysisV14_20261225_161104.txt`
  - `SilverPalace_LuaMapDependencyExportV11_20261225_160608.txt`
  - `SilverPalace_LuaTagInfoAnalysisV16_20261225_161548.txt`
  - `SilverPalace_LuaWorldMapDataAnalysisV12_20261225_160843.txt`

This handoff is a record of confirmed evidence, mistakes, and next steps—not a claim that `s_CSM_M_MapStreaming` has already been exported.


## Exact local exporter source received from the user (2026-12-25 17:44)

Source path:
`~/SilverPalaceMapInventory/chest_probe/map_streaming_exporter_v1/MapStreamingLuaExport.cs`

The user supplied lines 1–85 verbatim in chat. Key exact facts from that source:

- Lines 22–25: AES argument overrides a default of `/tmp/SilverPalace_AES_Key_All342.txt`; output path is optional argument 2, otherwise `~/SilverPalaceMapInventory/map_image_probe/ui_map_lua_probe`.
- Lines 33–38: AES parser uses regex `(?m)^([0-9A-Fa-f]{32})\\s*=\\s*([0-9A-Fa-f]{64})\\s*$` and stores every matched GUID/key pair.
- Line 40: `uniqueGuids` is the count of distinct GUID strings.
- **Line 41 is the specific bug:** `if (keys.Length != 342 || uniqueGuids != 342)`.
- Line 42 throws `AES validation failed: entries={keys.Length}, unique GUIDs={uniqueGuids}`.
- The source therefore rejects the valid 343-row AES mapping before it proceeds to PAK mounting.
- Line 29's file-check description also incorrectly says `"342-entry AES mapping file"`; update this label so it does not perpetuate the wrong expected total.
- Lines 44–54 define and validate Project PAK, Script Release PAK, LogicRes UTOC/UCAS and Extern UTOC/UCAS.
- Lines 64–67 register Project, Script Release, LogicRes and Extern with the provider.
- Lines 69–72 mount and submit the named AES keys.
- Lines 74 onward read the embedded Default key from the game binary.

The previous diagnosis is now directly confirmed by the user's actual source excerpt: the 343-entry file is valid for this exporter; do not change the AES file. The next code edit should update only the AES validation logic and the stale line-29 description. Structural validation should count 343 unique GUIDs and explicitly separate 342 nonzero/named GUIDs from exactly one all-zero GUID. Retain the uniqueness check and reject malformed or duplicate rows. Do not silently drop the zero-GUID entry.


## Successful s_CSM_M_MapStreaming bytecode export (2026-12-25 17:47)

The user ran the corrected exporter successfully. Output directory:
`~/SilverPalaceMapInventory/map_image_probe/s_CSM_M_MapStreaming_export_20261225_174748`

Exact exported file:
`AppBundle_Script_Release_SilverPalace_Content_ScriptBytecode_MOBILE_s_CSM_M_MapStreaming.luac`

Verified:
- Virtual asset path: `SilverPalace/Content/ScriptBytecode/MOBILE/s_CSM_M_MapStreaming.luac`
- Source: AppBundle Script Release PAK.
- File size: 4,742 bytes (about 4.6 KiB).
- `file` identifies it as Lua bytecode, version 5.4.
- SHA-256: `c858a68484db0851a11960cb067515438d651ac3ef962148e8bddc3d5a29cbc7`.
- Default key validation: PASS.
- Script-like files scanned: 7,293.
- Saved files: 1.
- Read errors: 0.
- Export report: `MapUiLuaModuleProbe_Report.txt` in the output directory.
- Report's target entry: `SAVED: AppBundle Script Release | SilverPalace/Content/ScriptBytecode/MOBILE/s_CSM_M_MapStreaming.luac | ext=luac | bytes=4742 | reason=path`.

Note for interpreting probe report: it displays `Initial mounts: 0`, `VFS mounted by named GUID keys: 4`, `Extern zero-GUID Default-key validation: PASS`, `VFS mounted by zero-GUID Default key: 0`, and `Mounted VFS: 4`, while the Script Release reader's Files count is 7,293 and the target file was successfully read/saved. Preserve these as raw report facts; do not make unsupported claims about which individual VFS mount counters include the Script Release PAK. The file's exact virtual path, source, byte length, Lua 5.4 type and SHA are confirmed.

## Decompilation status

The user's Mac currently has `luac` at `/opt/homebrew/bin/luac`, but no `luadec`, `luadec51`, `unluac`, or `luac5.1` executable on PATH. The existing local V8 analysis directory is:
`~/SilverPalaceMapInventory/map_image_probe/lua_bytecode_analysis_20261225_v8/`
It contains `decompiler_build.log`, plus previous outputs:
- `s_BW_CO_WorldCollectionSystem.luac.decompiled.lua`
- `s_CSM_M_Map.luac.decompiled.lua`
- `DataEnumTypeConfig.luac.decompiled.lua`

The decompiler used for those Lua 5.4 outputs has not yet been identified in this turn. Next inspect the existing `decompiler_build.log` and V8 directory metadata/commands, then reuse the same already-built decompiler on the new 4,742-byte module. Do not substitute stock `luac` (it compiles/validates bytecode; it does not decompile) and do not rebuild before identifying the working command. The new module has not yet been decompiled.

## Existing Lua 5.4 decompiler build located (2026-12-25 17:48)

The user supplied the complete existing build log from:
`~/SilverPalaceMapInventory/map_image_probe/lua_bytecode_analysis_20261225_v8/decompiler_build.log`

Confirmed from that log:
- Rust source tree: `~/SilverPalaceMapInventory/tools/lua-decompiler-feef0240`.
- CLI Cargo package: `cli v0.1.0`.
- Build completed successfully: `Finished release profile [optimized] target(s) in 13.30s`.
- Workspace crates compiled include `lua_ast`, `deobfuscator`, `disassembler`, `decompiler`, `engine`, and `cli`.
- The build log shows no fatal compiler errors; there are warnings only.
- The previous `find` searched for executable files under the V8 analysis output folder, not the decompiler source/build folder, so it did not locate the binary.

Likely existing binary path (verify before invoking):
`~/SilverPalaceMapInventory/tools/lua-decompiler-feef0240/target/release/cli`

Next step: check that exact binary exists and execute `--help` to obtain the real argument syntax. Do not rebuild unless the binary is missing. Do not use the system `luac` as a decompiler. Apply the existing decompiler to the confirmed exported module:
`~/SilverPalaceMapInventory/map_image_probe/s_CSM_M_MapStreaming_export_20261225_174748/AppBundle_Script_Release_SilverPalace_Content_ScriptBytecode_MOBILE_s_CSM_M_MapStreaming.luac`

The module is Lua bytecode 5.4, 4,742 bytes, SHA-256 `c858a68484db0851a11960cb067515438d651ac3ef962148e8bddc3d5a29cbc7`. Its decompilation is not yet complete.
## Existing decompiler CLI usage confirmed by the user (2026-12-25 17:50)

Executable exists and runs at:
`~/SilverPalaceMapInventory/tools/lua-decompiler-feef0240/target/release/cli`

User ran `cli --help`; its exact usage is:
`cli [OPTIONS] <INPUT_FILE> <OUTPUT_FILE>`

Relevant options:
- `--disassemble`
- `--decompile`
- `--dump-cfg`
- `--deobfuscate` — decompile, then run all deobfuscation passes.
- `--flatten` — CFG linearization for JMP-spaghetti binaries; can be combined with `--deobfuscate`.

Next operation: reuse the already built executable with `--deobfuscate` against the confirmed `s_CSM_M_MapStreaming.luac` file; write to a new `.decompiled.lua` path. No Cargo rebuild. After success, record output byte count/line count and inspect the decompiled module for streaming, world partition, collection and map-tag APIs.
## BigMap visibility path findings after V9 module decompilation (2026-12-25)

### `s_CSM_M_MapStreaming` role
The V9 decompiled module is a MiniMap streaming coordinator only: it calls `InstanceModule:InitMiniMapRange`, registers `RegisterOnMiniMapInstanceStateChangeEvent`, queues system instance state events, and broadcasts `SetTagNotifyMap` / `RemoveTagNotifyMap` delegates. It does not contain BigMap grid registration or BigMap viewport queries. Do not treat it as the direct BigMap distance limiter.

### BigMap filter
Existing `SilverPalace_sCSM_M_MapDecompiledV10_20261225_160241.txt`, function `s_CSM_M_Map:IsNeedRefreshTag`, confirms the BigMap path checks `TagInfo:IsLocationValid()`, `MapTagUnlock:IsTagUnlockCanShow(TagInfo)`, and `TagCfg.ShowInBigMap`. The function has no generic player-distance cutoff for BigMap. The distance computation in `IsNeedShowTagRange` is only used when `TagInfo.bNeedShowRange` is set and is for range/track visualization; it does not gate the main TagInfo wrapper.

### BigMap spatial query path
- `s_CSM_M_Map:GetWorldPosAndSizeFromMap` converts the map viewport to world coordinates and expands view extents by 1.1.
- `lt_Common_Map_WorldMapData:QueryWorldMapTagsData` asks each eligible LayerData to query at the current zoom and the viewport rectangle; it then resolves TagUID through `MapSys.TagUniqueMap` and calls `GetTagInfoWrap`.
- `lt_Common_Map_MapLayerBase:BuildLayerGrids` creates one C++ spatial grid per zoom level and inserts every `LayerTags` record that passes `IsInCurZoomLevel` and `IsLocationValid`.
- `lt_Common_Map_MapLayerBase:QueryLayerTagsData` calls C++ `QueryTagsData(GridID, PosX, PosY, SizeX, SizeY)` for the requested viewport rectangle.
- Layer filtering is also possible: `WorldMapData` queries only `CurFilterLayerMap` when `MapSys.CurFilterType` is truthy; otherwise it iterates every layer.

### Current conclusion / next investigation
If far-away chests do not appear when the BigMap viewport is moved over their location, the likely issue is earlier than the BigMap query/render pipeline: those objects may not yet be registered in `MapSys.WorldMaps/LayerTags/TagUniqueMap`, may be removed by the collection/world-instance system, or may be assigned a different map/layer/zoom configuration. The next source to inspect is the existing local decompilation of `s_BW_CO_WorldCollectionSystem` at `~/SilverPalaceMapInventory/map_image_probe/lua_bytecode_analysis_20261225_v8/s_BW_CO_WorldCollectionSystem.luac.decompiled.lua`, particularly its collection-object discovery, map tag registration/removal, instance/system registration, and calls to `SetCollectionObjectMapTag` / `SetTagData` / `RemoveTagData`. Do not re-investigate `IsNeedRefreshTag` or `MapLayerBase` from scratch; the evidence above is already confirmed.
## Proposed SetTagData tracing probe — review notes (2026-12-25)

The suggested instrumentation point is valid: wrapping `s_CSM_M_Map.SetTagData` for `TagType == 41` and `Param.IconID == 101033` should expose the Lua caller stack for the chest/mailbox icon tag writes.

Do not rely on two unverified meanings in the first draft:
- `TagParam.SystemIndex` is not part of the confirmed `SetTagData(MapID, TagType, TagID, TagParam)` signature and may be absent. Log it only as an optional raw field; the traceback is the primary way to identify the calling system.
- `self.bNeedSetTagInMiniMap == false` does not prove that BigMap is open. The confirmed Map code only shows that when `bNeedSetTagInMiniMap` is true, `SetTagData` adds `TagParam.bStreaming = true`. Log the raw value as `needMiniMap` and `param.bStreaming`; do not label it `bigMap` until call sites are verified.

Suggested bounded probe (avoid logging every chest forever): capture the first 8–12 matching calls, log mapId/tagId, iconId, optional `param.SystemIndex`, `param.bStreaming`, raw `self.bNeedSetTagInMiniMap`, and `debug.traceback('', 2)`. Do not deduplicate solely by `tostring(param.SystemIndex)`: if it is nil, all calls collapse to one `nil` entry and important later call stacks will be lost.

Also keep the distinction between the confirmed MapStreaming callbacks and any separate BigMap broadcast path:
- In the decompiled `s_CSM_M_MapStreaming`, `SetDelegateBroadcast(SystemIndex, InstanceIDs)` sets `bNeedTagStreaming = true` and invokes `SetTagNotifyMap[SystemIndex]:Broadcast(false, InstanceIDs)`.
- `RemoveDelegateBroadcast` invokes `RemoveTagNotifyMap[SystemIndex]:Broadcast(InstanceIDs)` while the same temporary `bNeedTagStreaming` flag is set.
- No `Broadcast(true, {})` call was found in this module. Such a broadcast may exist elsewhere, but it must be located in the caller/source before using it as a premise.

Diagnostic interpretation:
- If a matching `SetTagData` traceback appears while approaching/activating a chest, it identifies the system callback that produces currently loaded object's map tag.
- If opening BigMap produces additional matching SetTagData calls, compare their call stacks and raw flags against the nearby-object calls.
- If opening BigMap produces no matching calls, that does not alone prove the system cannot enumerate all objects; it may use another API or be invoked through another delegate. Then inspect the exact `SetTagNotifyMap` registrations and `InstanceSystemModule` callback path.
- The current objective is to determine whether the collection system can enumerate the full world set or only currently instantiated/streamed objects, without assuming that a remembered/seen-object cache is necessary until the source API is understood.
### Better BigMap state field confirmed in s_CSM_M_Map
The map-system source initializes `self.bInBigMap = false` in `OnConstruct` and exposes `IsInBigMap()` returning that field. Therefore a `SetTagData` probe can log `self.bInBigMap` directly as the actual map-open state, while still logging `self.bNeedSetTagInMiniMap` separately as an unrelated/raw flag. To guarantee samples from both states, keep separate bounded counters keyed by `tostring(self.bInBigMap)` (e.g. at most 8 traces for false and 8 for true). This is better than a single global cap that could fill during nearby-object events before the user opens BigMap.
## Critical confirmation: BigMap bulk broadcast is real (2026-12-25)

Earlier uncertainty about `Broadcast(true, {})` is resolved by the full decompiled `s_CSM_M_Map:BuildBigMapSystemData()` at lines 1116–1128 in `SilverPalace_sCSM_M_MapDecompiledV10_20261225_160241.txt`.

The exact sequence is:
1. `self:SetNeedQueue(false)`.
2. `self:SetNeedSetTagInMiniMap(false)`.
3. `self:HandleAllQueueTag()`.
4. Iterate `pairs(self.ParentSubModule.SetTagNotifyMap)`; for every non-nil delegate call `Delegate:Broadcast(true, {})`.
5. `self:SetNeedSetTagInMiniMap(true)`.
6. Broadcast `Delegate_OnOpenBigMap`.
7. `self:BuildMapGrid()`.
8. Clear `bChangeUpdate`, set queue true, then set `self.bInBigMap = true`.

Thus the user's hypothesis is confirmed: there is a dedicated bulk enumeration/request pass to every SetTagNotifyMap delegate when building BigMap data. Important sequencing correction: during the `Broadcast(true, {})` callbacks, `bInBigMap` is still false, because it is only assigned true after all delegates have run and after `BuildMapGrid`. However `bNeedSetTagInMiniMap == false` and `bNeedQueue == false` are true during this bulk callback phase. In `SetTagData`, `bNeedSetTagInMiniMap` also controls whether `TagParam.bStreaming = true` is added, so preserve/log it as a raw flag rather than treating it as generic UI-open state. For this specific `BuildBigMapSystemData` pass, the pair `bNeedSetTagInMiniMap=false` and `bNeedQueue=false` identifies the bulk request window.

Suggested tracing probe should log all of these fields separately: `self.bInBigMap`, `self.bNeedSetTagInMiniMap`, `self.bNeedQueue`, optional `param.SystemIndex`, `param.bStreaming`, and `debug.traceback('', 2)`. Use a separate bounded trace counter keyed by the bulk phase (`bNeedSetTagInMiniMap == false and bNeedQueue == false`) vs other calls, so nearby activity cannot consume the bulk-phase log quota. `param.SystemIndex` remains optional; the traceback is the primary caller-identification evidence.

Probe interpretation is now precise: a `SetTagData` call in the bulk phase proves a delegate responded to `Broadcast(true,{})` with matching icon records. No such call for the target icon means that handler did not submit those chest tags through `SetTagData` in this pass; it may be returning nothing, enumerating another object set, or using another route. Next inspect individual registered `SetTagNotifyMap` listeners, especially `s_BW_CO_WorldCollectionSystem`, and correlate their callback tracebacks.
## V4.2 BigMap source tracing variant prepared (2026-12-25)

User supplied the complete current source from `~/SilverPalaceBigMapDylib/Bridge/SPBigMapPatch_V4_2.mm`. A modified diagnostic copy was prepared without changing the existing stable V4.2 source.

New handoff file (new file only in the dedicated SpMap transfer repository):
`skirkzhdimenya-source/SpMap:handoff/SPBigMapPatch_V4_2_TRACE_20261225.mm`
SpMap commit: `527f2f5cb1f0ce54c54f14fd78509284918cef0d`.
Prepared local artifact: `SPBigMapPatch_V4_2.mm`, 14,021 bytes, SHA-256 `6158df38db29c7bbadf94175975b3b12cd78b7046081f8ab68c762083fa1b6d0`.

Instrumentation inserted inside the existing Lua WRAP immediately before `cls.__spbigmap_v4_2 = true`:
- Wraps `cls.SetTagData` once, guarded by `__spSourceTraceInstalled`.
- Filters only `tagType == 41` and `param.IconID == 101033`.
- Classifies the BigMap bulk request only when both `self.bNeedSetTagInMiniMap == false` and `self.bNeedQueue == false`; all other calls are `OTHER`.
- Keeps independent maximum 8 trace logs for `OTHER` and 8 for `BIGMAP_BULK`.
- Logs phase, count, tagId, mapId, optional `param.SystemIndex`, `self.bInBigMap`, `self.bNeedSetTagInMiniMap`, `self.bNeedQueue`, `param.bStreaming`, and a protected `debug.traceback('', 2)` (or an explicit unavailable/error marker).
- Calls the original SetTagData with the same arguments and returns its original result.
- Emits `SOURCE_TRACE_INSTALLED`, `SOURCE_TRACE_INSTALL_FAILED`, `SOURCE_TRACE_ALREADY_INSTALLED`, and `PATCH_APPLIED_V4_2_TRACE` log markers. Constructor and hook install logs identify `version=4.2_TRACE`.

Static source checks passed for correct insertion order, idempotent install guard, both bulk flags, independent quotas, protected traceback and original setter forwarding. The modified dylib has **not** yet been built or runtime-tested. User must fetch the new file using their authorized GitHub CLI flow, back up the existing `SPBigMapPatch_V4_2.mm`, replace it, then run the existing `build_SPBigMapPatch_V4_2.sh`. Keep the stable V4.2 dylib/source backup for rollback.

## 2026-12-25 18:10 — runtime traceback identifies actual collection tag producer

The V4.2_TRACE dylib loaded successfully:
- constructor: `version=4.2_TRACE`
- `luaL_loadbufferx` hook installed in `SilverPalaceClient`
- `s_CSM_M_Map` chunk wrapped; `SOURCE_TRACE_INSTALLED`
- zoom override active: four levels, old ZoomType 5, private ZoomType -41001.

Runtime trace for target TagType 41 / IconID 101033:
- all four sampled ordinary calls have `systemIndex=6`, `mapId=100`.
- stack path identifies `Module/MainModule_BigWorld/SM_BW_CollectionObject/ModuleSystem/s_BW_CO_CollectionUISystem.lua`.
- producer call chain: `s_BW_CO_CollectionUISystem.SetCollectionObjectMapTag` at Lua source line 161 -> `SM_Common_Map.SetTagData` line 234 -> wrapped `s_CSM_M_Map.SetTagData`.
- sample tag IDs: 104004, 104073, 104081, 304003.
- `TARGET_TAG_SHOWN` logged at 18:09:20.
- no `BIGMAP_BULK` call observed in this captured session; do not conclude yet that the system ignores bulk broadcasts until tracing its callback registration and full handler.

Next exact module to export/decompile: `SilverPalace/Content/ScriptBytecode/MOBILE/s_BW_CO_CollectionUISystem.luac` from AppBundle Script Release. Do not spend time on `s_BW_CO_WorldCollectionSystem` yet; it is not the producer revealed by this traceback.

Immediate analysis target after export:
1. `OnConstruct` / `OnInitializeNetworkData` / event registration.
2. handlers that receive collection-object add/remove or InstanceSystem broadcasts.
3. `SetCollectionObjectMapTag`, especially its SystemIndex assignment (6).
4. callback for `SetTagNotifyMap[6]` and behavior when called with `(true, {})`.
5. any full-world object registry/table that can enumerate distant collection objects without requiring local instance streaming.

Do not modify marker behavior or global config. Keep the existing filtering guard TagType=41 AND IconID=101033. Do not assume missing BIGMAP_BULK samples prove the handler does not support bulk requests.


## 2026-12-25 18:13 — confirmed BigMap omission in CollectionUISystem

Transferred and reviewed:
- Bytecode: `s_BW_CO_CollectionUISystem.luac`, 14 KB, SHA-256 `c3eeb1dc1527f73a267e788e714b251b4f79a94c20a1b03df2ed45c2727c34f1`.
- Decompiled source: 541 lines / 22,701 bytes, SHA-256 `4b28c2389e6b938c9621ffa2fecee099774008124d0c861c6c986e317f369b96`.
- Runtime-confirmed `SystemIndex=6` equals `UE.ESPLESystemType.CollectionObjectEditMode`.

Confirmed source:
- `Initialize_MiniMap` registers `OnSetMapTagNotify` as the SetTag notify callback for this system index and `OnRemoveMapTagNotify` for removal.
- `OnSetMapTagNotify(self,bSetAll,InstanceIDs)` only processes IDs when `bSetAll == false`; it loops `InstanceIDs` and calls `SetCollectionObjectMapTag(InstanceID)`.
- For `bSetAll == true`, the function has no else branch and returns without adding any tags. This is the direct cause of the missing full-map collection tags.
- `SetCollectionObjectMapTag` calls `GetMiniMapTagData(id,true)`, obtains Map tag params, sets `SystemIndex`, XYZ, `SubRegionID`, `IconID`, then calls `MapModule:SetTagData(WorldID,TagType,TagID,Param)`.
- `GetMiniMapTagData` obtains records from `WorldCollectionSystem.WorldCollectObjTable[id]` and `CollectionObjectTable[WorldData.TemplateID]`; fetches `StaticItemInfo = WorldCollectionSystem:GetStaticItemInfo(id)`; gets `WorldID` from `WorldRegionModule:GetWorldID(WorldData.ClientBlockID)`; uses `StaticItemInfo.location`. With `bCheckStatus=true`, it excludes completed status via `Util.IsCompletedStatus`.
- `Initialize_MiniMap` also sets `WorldCollectionSystem = self:GetSubModuleOtherSystem("WorldCollectionSystem")`.
- The table appears usable to enumerate more than the nearby event payload, but confirm its population/coverage by inspecting the producer's WorldCollectionSystem module before applying a full enumeration patch.

Source module paths:
- `SilverPalace/Content/ScriptBytecode/MOBILE/s_BW_CO_CollectionUISystem.luac`
- `SilverPalace/Content/ScriptBytecode/MOBILE/s_BW_CO_WorldCollectionSystem.luac`

Proposed safe patch after validating WorldCollectObjTable population:
- Wrap `s_BW_CO_CollectionUISystem.OnSetMapTagNotify`.
- Preserve original behavior for `bSetAll == false`.
- For `bSetAll == true`, enumerate `self.WorldCollectionSystem.WorldCollectObjTable` (or lazily resolve WorldCollectionSystem), then call the original `SetCollectionObjectMapTag(self,id)` for each ID. Per-item protection/counting may be needed after checking table values and expected size.
- Avoid changing TagType 41 globally or relaxing status/location/unlock checks; retain existing IconID 101033 target filter and the stock `GetMiniMapTagData` validity/completion checks.
- Do not ship this enumeration patch until WorldCollectionSystem confirms the table is a world-wide registry and does not contain only currently spawned/nearby instances.

Next investigation: inspect `s_BW_CO_WorldCollectionSystem` for initialization and population of `WorldCollectObjTable`, lifecycle of add/remove entries, and whether `GetStaticItemInfo` has the full static world-location map.


## 2026-12-25 18:14 — verified WorldCollectObjTable is static registry, not spawned actors

Reviewed transferred `s_BW_CO_WorldCollectionSystem.decompiled.lua` (SpMap handoff commit `53e697963a09251f5adfa53c35b8e615ad48c366`).

Confirmed:
- In `OnInitialize`, `WorldCollectObjTable = CollectionSystem.WorldCollectObjTable` and `WorldClientDataTable = CollectionSystem.WorldClientDataTable`.
- `InitStaticServerItemMap()` iterates every key in `WorldCollectObjTable`, calls `BuildStaticItemInfo(StaticID)`, and stores every valid entry in `StaticServerItemMap[StaticID]`.
- `BuildStaticItemInfo` builds an item record from static table rows: template ID, block ID, XYZ, rotation, initial lock/collect status and ID. This is independent of actor/instance spawning.
- `GetStaticItemInfo(StaticID)` reads this static registry.
- Separate local actor streaming is driven by `ActiveCollectionInstanceIDs`, `OnInstanceStateChanged`, `PendingCalcDistanceIds`, `NearLoadRadius`, and `OnStaticItemUpdate()`, which only schedules nearby object creation/activation.
- Therefore `WorldCollectObjTable` is the available static dataset for world collection objects, while `CollectionObjList` / `ActiveCollectionInstanceIDs` describe spawned/active instances. The full-map marker enumeration must iterate `WorldCollectObjTable`, not `CollectionObjList`.

Implementation candidate:
- On `CollectionUISystem.OnSetMapTagNotify(self,true,{})`, enumerate `self.WorldCollectionSystem.WorldCollectObjTable`.
- For each static ID, call `GetMiniMapTagData(id,true)` and accept only `TagType == 41` and `MapIconID == 101033`; then call the original `SetCollectionObjectMapTag(id)`. This reuses the game's status/location/world/block checks and map tag construction; completed objects remain excluded.
- Wrap `OnRemoveMapTagNotify` so streamed-out target chest tags are not removed while `self.MapSystem.bInBigMap == true`; continue passing all non-target removals to the original handler. This avoids the mini-map instance stream removing the newly enumerated all-world targets while BigMap is open. Completed-status removal is a separate direct call through `WorldCollectionSystem:RemoveCollectionObjectMapTag` and must remain unmodified.
- Add counters and pcall isolation per record; log table entries, target candidates, successfully set markers, and errors. Keep the existing Map.lua filter limited to TagType 41 + IconID 101033; do not change global TagType behavior.
- Validate after build: bulk count/candidates/added in log, distant target markers render on BigMap, mini-map remains unchanged, and completed objects remain absent.

No patch built/tested yet. Treat this as an implementation candidate; actual runtime behavior must be verified.


## 2026-12-25 18:16 — candidate BigMap all-world collection marker patch prepared

Created a new handoff source in SpMap (new file only; no existing SpMap files read or modified):
- `handoff/SPBigMapPatch_V4_2_TRACE_BULK_20261225.mm`
- SpMap commit: `0cd8f699bd0de27957a8842c030b862031610923`.

Implementation:
- Retains the V4.2 target-only BigMap filter and private all-level zoom override.
- Retains the Map.SetTagData trace for target TagType 41 / IconID 101033 and the OTHER/BIGMAP_BULK phases.
- Extends the `luaL_loadbufferx` interception to also wrap `s_BW_CO_CollectionUISystem`.
- On `OnSetMapTagNotify(self,true,{})`, enumerates `WorldCollectionSystem.WorldCollectObjTable`; for each ID it calls stock `GetMiniMapTagData(id,true)`, selects only TagType 41 + MapIconID 101033, and calls stock `SetCollectionObjectMapTag(id)` under per-record pcall. Logs totals/candidates/setCalls/errors.
- Preserves non-target stock behavior for `bSetAll=false`.
- Wraps `OnRemoveMapTagNotify` to suppress removal of target chest tags only while `MapSystem.bInBigMap == true`; non-target IDs still flow through the original remove handler.
- Completed-status removal remains untouched: `WorldCollectionSystem:OnStaticStatusChanged` calls `CollectionUISystem:RemoveCollectionObjectMapTag` directly. The bulk enumeration's `GetMiniMapTagData(...,true)` also preserves the stock completed-status exclusion.

This is a candidate source and is not yet locally built or runtime-tested. Do not claim success until the Mac build and in-game test confirm:
1. `COLLECTION_CHUNK` and `COLLECTION_BULK_PATCH_APPLIED` logs.
2. `COLLECTION_BIGMAP_BULK total=... targetCandidates=... setCalls=...`.
3. Map hook logs `SOURCE phase=BIGMAP_BULK`.
4. Distant targets render on BigMap; MiniMap remains locally scoped; completed items stay absent.


## 2026-12-25 18:29 — removal-path trace source prepared

The runtime user observation is that a target chest marker is removed when the chest is opened/collected, while the world-wide BigMap enumeration is active. This is desired behavior and must be preserved.

Known stock removal paths in `s_BW_CO_WorldCollectionSystem`:
- `OnStaticStatusChanged(StaticID, Status)`: on `Util.IsCompletedStatus(Status)`, directly calls `self:RemoveCollectionObjectMapTag(StaticID)` before it updates `StaticServerItemMap[StaticID].status`; an entry-status trace must inspect the incoming Status parameter, because the central removal wrapper may still see the old stored status.
- `UpdateCollectionObjectInfo(uuid,itemInfo)`: calls `UpdateServerItemData`, then removes the map tag if the updated item status is completed.
- `OperateCollectionObjectInfo(uuid,itemInfo)`: updates the static status and removes the tag when completed.
- `RemoveCollectionObjectMapTag(StaticID)`: delegates to `CollectionUISystem:RemoveCollectionObjectMapTag(StaticID)`, which eventually removes the map tag.
The marker disappearance strongly suggests one of these completed-status routes, but the exact runtime caller has not yet been captured.

Prepared a new SpMap source (new file only):
- `handoff/SPBigMapPatch_V4_2_TRACE_REMOVE_20261225.mm`
- commit `8aef9821bca4d8295b2a3d2a81704b96b2f22259`.

It is based on the working TRACE_BULK patch and adds a wrapper for the `s_BW_CO_WorldCollectionSystem` Lua module. It logs target-only:
- direct `RemoveCollectionObjectMapTag` calls, ID, stored status, and stack trace;
- `OnStaticStatusChanged` incoming status alongside old stored status;
- incoming status in `UpdateCollectionObjectInfo` and `OperateCollectionObjectInfo`.
Target detection is restricted to TagType 41 + MapIconID 101033.
No removal behavior is changed. Existing BigMap bulk addition and streaming remove preservation are retained.
Structural string checks passed for all inserted hooks. Mac compilation and runtime are still unverified.


## 2026-12-25 18:37 — runtime proof of completion-driven marker removal

User supplied TRACE_REMOVE runtime logs while interacting with a chest. The logs prove the marker removal is game-native completion handling, not the nearby streaming-removal event:

1. `WORLD_TARGET_STATUS_CHANGED id=110115 oldStatus=1 newStatus=3`.
   Immediately followed by `WORLD_REMOVE_TARGET_TAG id=110115 status=1`.
   Stack: `s_BW_CO_WorldCollectionSystem.lua:366` inside `OnStaticStatusChanged` (function begins at line 361), called via `s_BW_CO_CollectionSystem.DispatchCollectionItem` line 494.
   The trace wrapper sees stored status=1 because `OnStaticStatusChanged` calls `RemoveCollectionObjectMapTag` on completed status before assigning the new status to `StaticServerItemMap[StaticID].status`.

2. `WORLD_TARGET_OPERATE_INFO id=110110 oldStatus=1 incomingStatus=3`.
   Followed by `WORLD_REMOVE_TARGET_TAG id=110110 status=3`.
   Stack: `s_BW_CO_WorldCollectionSystem.lua:868` inside `OperateCollectionObjectInfo` (function begins at line 850), via `s_BW_CO_CollectionSystem.OnCollectionObectOperateFromServer` line 551.
   In this route status has already been updated before the removal call.

Both branches invoke stock `RemoveCollectionObjectMapTag` because `Util.IsCompletedStatus(status)` is true. Therefore the marker disappearance after collection is desired native behavior and must be preserved. It is not caused by the temporary suppression of `OnRemoveMapTagNotify` streaming removals.

Important caution: the supplied excerpt contains two distinct IDs (110115 and 110110). Do not attribute both records to the single user-reported chest without further correlation; this may represent two distinct item/status events in the captured interval.

Bulk enumeration remained stable and healthy: `COLLECTION_BIGMAP_BULK total=3531 targetCandidates=469 setCalls=469 dataErrors=0 setErrors=0`. Earlier same session logs showed 471 candidates/setCalls, then 470, then 469. The decrease is consistent with completed targets being excluded by `GetMiniMapTagData(id,true)`.

Conclusion: keep the current completion-based removal untouched. The next cleanup should remove diagnostic-only logging/wrappers while preserving: (a) all-world collection enumeration on BigMap bulk request, (b) target filter TagType 41 + IconID 101033, (c) protection from stream-out deletion only during BigMap, (d) stock completed-status removals. Do not change any status logic.
