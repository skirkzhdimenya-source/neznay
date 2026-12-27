# Silver Palace AES Key Recovery / IoStore On-Demand worklog

**Status:** Active — Current41 AES key recovery, two target GUIDs remain unconfirmed.  
**Last updated:** 2026-12-27 Europe/Brussels.

## Goal and acceptance

Recover the final two missing GUID→AES-256 mappings from Silver Palace build 1.0.0.41, complete exact UTOC/PAK validation, then rerun the established SafePuzzleAssetDeepAuditV2 workflow to resolve the outstanding puzzle asset and missing root Rotation values. The AES search is a means to finish that audit, not an end in itself.

Acceptance requires each mapping to pass the exact target container validation. Candidate appearance, config-string presence, or a successful parser path is not a key confirmation. Never expose AES key bytes in reports, chat, logs, or commits.

## Canonical inputs and current state

- Canonical key map: `archive/data/AES_Key.txt`.
- Current GitHub audit at main after the 2026-12-27 work: **511 valid unique GUID records**, exactly one zero GUID (Default).
- Two remaining target GUIDs, both absent from the canonical map:
  - `3455B7BA4BBC2BC46365C39BE37765EB` — PAK+UTOC target in Normal-1.0.0.17; UTOC `pakchunk27bb-artresenvopenworldstaticmesh-iosclient_7_p.utoc`.
  - `37866CFC47150995B7423487A04AF9E9` — PAK+UTOC target in Normal-1.0.0.10; UTOC `pakchunk27ab-artresenvopenworldstaticmeshpoiitoq-iosclient_1_p.utoc`.
- Of the original 61 missing mappings, 59 have been recovered and validated (53 PAK-only plus six additional exact UTOC mappings). The remaining two are not confirmed.
- Existing current-build core: `~/sp.multikey_1.0.0.41_full.core`. It was already comprehensively scanned; do not capture another core or repeat a blind full-core scan.
- Existing tools/environment: `~/sp-scan-venv-312`, `~/CUE4Parse` (pinned checkout and ACL submodule modification must be preserved), and `~/neznay/archive/source/tools/map_asset_inventory/chest_probe/`.

## Key search already completed — do not repeat

1. Original broad search yielded 1,586 candidates per remaining GUID; all failed exact `TestAesKey`.
2. Expanded local windows around four occurrences of each raw GUID produced 418 candidates for the first GUID and 397 for the second; all failed exact validation. Source report: [SilverPalace_Current41_Last2ExpandedValidation_20261227_155922.txt](../reports/probes/SilverPalace_Current41_Last2ExpandedValidation_20261227_155922.txt).
3. Exact target validation summary: [SilverPalace_Current41_Last2ExactValidation_20261227_1545.txt](../reports/probes/SilverPalace_Current41_Last2ExactValidation_20261227_1545.txt).
4. A bounded local config scan inspected 135 config-like text files (INI/CFG/CONF/JSON/XML/PLIST/TXT/manifest/log, up to 8 MB) in the PlayCover app and in-game Documents data roots, excluding Paks. It found no literal `IoStoreOnDemand.ini`, no `Ias.EncryptionKey=`, and neither remaining GUID. This is only a bounded negative result: it did not inspect Paks or arbitrary binary assets. Report: [SilverPalace_IoStoreOnDemand_ConfigSearch_20261227_161429.txt](../reports/probes/SilverPalace_IoStoreOnDemand_ConfigSearch_20261227_161429.txt).

## Confirmed static IoStore/IAS path

Source: [SilverPalace_IoStoreOnDemand_SourceTrace_20261227_161849.txt](../reports/ida/SilverPalace_IoStoreOnDemand_SourceTrace_20261227_161849.txt), IDA database `SilverPalaceClient`, image base `0x100000000`. The user ran the read-only script `archive/source/tools/map_asset_inventory/chest_probe/ida_iostore_ias_source_trace.py`; that run explicitly reported `IDB_RENAMES=NO`, `BYTE_PATCHES=NO`, `PROCESS_ATTACH=NO`, `CORE_SCAN=NO`, `AES_KEY_BYTES_EXTRACTED=NO`.

- `0x1023B9E18` (reported as `HYP_IoStoreOnDemand_ProcessConfig`) queries `Ias.TocUrl=` and `Ias.EncryptionKey=` through `0x10112CCCC`.
- If `Ias.EncryptionKey=` is supplied, the value is passed to `0x1023BA954`.
- The same consumer constructs/opens `IoStoreOnDemand.ini`, selects section `Cloud`, and dispatches a Cloud entry through `0x1023B8BEC`.
- The Cloud entry parser reads fields `DistributionUrl`, `FallbackUrl`, `ServiceUrl`, `T`, and optional `C`. If `C` exists, it also passes its value to `0x1023BA954`.
- `0x1023BA954` splits a value at `:`, requires exactly two components, parses a nonzero GUID, decodes the key component, and accepts only a decoded length of exactly 32 bytes. It stores the pair through `0x10110B55C` and notifies registered subscribers.
- Therefore the binary has two confirmed **input routes** for dynamic nonzero GUID keys: a global `Ias.EncryptionKey=` string setting and per-entry `C` values inside the `Cloud` section of `IoStoreOnDemand.ini`. This does not yet prove which route supplies the two missing GUIDs at runtime.
- `0x1023BAC8C` is a suspend/disable gate; when not suspended it branches into the config consumer.
- `0x10112CCCC` searches a text-like configuration source returned by `0x1010C31DC`. The provenance of that source has not yet been established.

### Decoder correction

The function at `0x1010CB598` was provisionally labelled a hexadecimal decoder in an earlier trace plan. The current disassembly/pseudocode computes a Base64-style decoded-size bound and calls `0x1010CB438`; this looks more consistent with Base64 input than hex. Keep the semantic name as a hypothesis until `0x1010CB438` and its caller contract are checked. Do not treat the current name/label as proof of format.

## Remaining unknowns / next concrete inspection

The bounded loose-text scan of the exact PlayCover app bundle is complete; do not repeat it or expand blindly into Paks. The current investigation has separated two independent inputs used by IoStore On-Demand:

1. **Ias.* values are read from the global command-line text buffer.** HYP_IoStoreOnDemand_ProcessConfig calls HYP_Config_QueryStringSetting for Ias.TocUrl= and Ias.EncryptionKey=. That wrapper supplies the global UTF-16 object at 0x10D4E04FA; its parser ConfigText_FindSettingValue at 0x10112C7E8 searches a passed text buffer for keys and copies out matching values.
2. **The global buffer is populated as a command line.** 0x1010CB790 copies its UTF-16 input into four global command-line text buffers, invokes the secondary switch/filter processing routine at 0x1010CBAF0, and sets byte_10D4E04F8 = 1. Its invalid-input path explicitly emits "Command-line contains an invalid '-' character" and "Cmdline = {0}". This is direct evidence that the object returned by 0x1010C31DC is a command-line buffer, not the contents of IoStoreOnDemand.ini.
3. **The guard/accessor relationship is now explained.** 0x1010C31DC returns the primary global command-line text object at 0x10D4E04FA; the guard bit byte_10D4E04F8 is set by 0x1010CB790. When the guard is clear, the accessor invokes the fatal-error path (0x101071CF0), rather than initializing the buffer itself.
4. **The config-cache startup stage reads the same command-line buffer.** Startup function 0x104A3DE18 labels the call into 0x1010DF4D0 as FConfigCacheIni::InitializeConfigSystem, followed by 0x1010E1194. The decompiled 0x1010DF4D0 queries values from the same global command-line object through sub_10112CAD4 and HYP_Config_QueryStringSetting; this does not change the direct evidence that the Ias lookup path consumes command-line text.
5. **The INI file is a separate input.** The IoStore On-Demand consumer independently constructs Cloud/IoStoreOnDemand.ini and reads it relative to NSBundle.mainBundle.bundlePath. Its Cloud section contains DistributionUrl, FallbackUrl, ServiceUrl, T, and optional C fields. The path is established statically, but actual file presence/content is not. Do not conflate this file with the global command-line source of Ias.TocUrl and Ias.EncryptionKey.
6. **The iOS command-line assembly path is now identified, but its providers remain unresolved.** The app's start routine at 0x104A39F88 calls 0x1014899EC, then the engine startup path passes the resulting UTF-16 string into 0x104A3ADC8 at 0x104A36B8C. 0x1014899EC assembles an iOS command line using NSBundle.mainBundle.bundlePath, the Documents directory, two override lookups (ReplacementCL and AppendCL) through 0x10107D4EC, an argument array supplied as a1, and the global UTF-16 string at 0x10D57DD28. It logs the result as Combined iOS Commandline. Still unresolved: the backing source for ReplacementCL/AppendCL, the producer of 0x10D57DD28, and the exact origin/semantics of the a1 argument array. The next trace inspects those providers and their xrefs.
7. **Decoder remains confirmed:** 0x1010CB438 is Base64 (alphabet-table lookup, symbol validation, padding handling); 0x1010CB598 is its output-size/allocation wrapper. Do not label this path hex.
8. 0x1010D65E8 and 0x1010D69AC remain case-insensitive hashed config-entry lookup helpers in the Cloud parser path; they are not the producer of the Ias.* global text.

**Next operation:** run ida_ios_commandline_config_provenance_trace.py, linked below, to trace the ReplacementCL/AppendCL providers, the argument array passed to the iOS command-line builder, and the global appended string qword_10D57DD28. No process attach, live-memory read, byte patch, core scan, or AES-key-byte extraction.
## Archive history and repository notes

- The source trace was initially committed by the user as `8b5f0a015b744498d80263bca8c02be7fc044a1e` to `automap-transfer/`. The report has since been moved without content changes to the canonical path above; Git blob SHA remains `d8cd7184f924b5cd779e1634f94dec8c3974cb55`.
- The three related prior reports listed above were also relocated byte-for-byte from `automap-transfer/` to `archive/reports/probes/`.
- User-provided terminal output is preserved separately as a normalized Chat Receipt; it is not represented as a byte-identical local terminal log.
- Current GitHub `main` layout was rechecked after the repository migration: the root contains exactly `archive/` and `j.txt`; `j.txt` blob SHA is `a98d75c0060ab55f280e56736b74072cde6618ee`; recursive tree inspection returned `truncated=false` with 1,738 entries. This verifies the remote repository only, not the user's separate local untracked files.


## Prepared next IDA trace — config source and decoder (2026-12-27)

Source: [ida_iostore_config_source_trace.py](../source/tools/map_asset_inventory/chest_probe/ida/ida_iostore_config_source_trace.py)
- Commit containing the final, newline-normalized source: `d8b34d05ee9c8be578abad8c9c0eaab2bbe03e34`.
- Git blob: `b7c39732f50cbb655e4d1cbfcbe0bcc161166a28`; this matches the tested local source file's `git hash-object` output.
- Intended IDA image base: `0x100000000`.
- Target functions: `0x1010C31DC`, `0x10107C8E0`, `0x10107C3E8`, `0x1011373A0`, `0x1010CB438`, `0x1010CB598`, `0x1010CE904`, `0x1010D1B5C`, `0x1010D65E8`, `0x1010D69AC`.
- It inventories relevant static strings/xrefs and reports callers, direct branch/call targets, disassembly and Hex-Rays pseudocode.
- Output path pattern: `~/SilverPalaceMapInventory/ida_map_recon/IDA_IoStore_ConfigSource_Trace_<timestamp>.txt`.
- Read-only scope: no IDB rename/comment, patch, process attach, live-memory read, core scan, or AES-key-byte extraction.

### Preflight performed

- `python3 -m py_compile` passed on the exact local source whose Git blob matches the committed GitHub blob above.
- Four IDAPython-API stub integrations passed: nominal path with Hex-Rays; wrong-image-base guard; missing-function handling; and Hex-Rays-unavailable fallback.
- The stub tests are not a run in the user's actual IDA environment. The probe has **not** been run against the persistent `SilverPalaceClient` IDB.

### Handoff status — gated, not ready for user execution

Repository migration: legacy root-level documentation, `automap-transfer/`, and `handoff/` material have been moved into their canonical locations under `archive/` without discarding evidence. The target root layout is exactly `archive/` and `j.txt`; post-commit verification is recorded in the migration result. `j.txt` is preserved unchanged.

The existing local `~/SilverPalaceMapInventory/ida_scripts/send_ida_report.sh` remains the only IDA-report sender. It is an external Mac file and was not editable from the GitHub repository operation. Its destination still needs a one-time local adjustment from `~/neznay/automap-transfer/` to `~/neznay/archive/reports/ida/`, preserving the existing selection, SHA-deduplication, commit and push behavior. Do not claim the helper is migrated until it reports the canonical `GITHUB_REPORT` path and the report is read back. The IDA script has not yet been run against the user's live IDB.

Next: resolve the root-layout authorization and verify the existing helper's invocation, then run this exact pinned source in IDA and archive its report through the established path. Do not treat the four stub tests as an IDA execution or as proof of the config source.


## Follow-up IDA trace — app-bundle path and Base64 decoder (2026-12-27)

Source: [IDA_IoStore_ConfigSource_Trace_20261227_165705_upload_20261227_170230_13092.txt](../reports/ida/IDA_IoStore_ConfigSource_Trace_20261227_165705_upload_20261227_170230_13092.txt).

- `0x10107C8E0`: obtains `NSBundle.mainBundle.bundlePath`, combines it with the path argument, converts the path for the filesystem API, and calls `access(path, 0)`. This is the existence check used by the IoStore On-Demand consumer.
- `0x10107C3E8`: independently obtains the same main-bundle path, constructs the file path, calls `open`, `fstat`, enforces a size bound, and reads the file with `read`. The caller at `0x1023B9E18` performs the check, then reads and passes the result to the Cloud-entry parser.
- This identifies the **app bundle path** as the next concrete filesystem target. The previous 135-file configuration sweep did not establish that it had checked this exact bundle root/path; do not broaden back into Paks.
- `0x1010CB438` is confirmed as a Base64 decoder by its alphabet-table lookups, symbol validation, and padding/length handling. `0x1010CB598` calculates output size and calls it.
- `0x1010C31DC` remains unresolved as a provenance source: it lazily initializes and returns a config object, but this trace does not show which file, launch override, or config provider populates it.
- This trace is static/read-only; its report states no IDB renames/comments, byte patches, process attach, live-memory read, core scan, or AES-key extraction. It does not prove that either remaining GUID appears in the app bundle or that any key is valid.


## App-bundle search attempt — failed discovery, no content scanned (2026-12-27 17:18)

User-run result: [SilverPalace_IoStoreOnDemand_AppBundle_FailedRun_20261227_171853_18415_Chat_Transcript.txt](../reports/probes/SilverPalace_IoStoreOnDemand_AppBundle_FailedRun_20261227_171853_18415_Chat_Transcript.txt).

- The first app-bundle probe returned `APP_BUNDLE_COUNT=0` / `APP_BUNDLE_STATUS=NOT_FOUND`. This is a discovery failure only; it is **not** evidence that `IoStoreOnDemand.ini` or the two target GUIDs are absent.
- No app-bundle content was inspected in this run.
- The report uploader also failed: zsh reported `base64`, `tr`, and `gh` as unavailable inside `upload_file`. No `REPORT_READBACK` or `TERMINAL_READBACK` was produced. Do not reuse that uploader block; its preflight failed to stop before calling missing commands.
- The normalized user-pasted terminal result was preserved in neznay. It is not a byte-identical local terminal log.
- Corrective discovery target: PlayCover's managed application directory is under `~/Library/Containers/io.playcover.PlayCover/Applications/` (with a possible legacy `Data/Applications/` location); the prior scanner did not positively identify the game bundle despite walking a broader root. Candidate identification must accept the game's executable name `SilverPalaceClient` as well as a matching bundle identifier, and must resolve symlinked app aliases.
- Next run must separate the stages: discover and verify the exact bundle path first; only then scan loose text/config files inside that bundle, excluding Paks/UTOC/UCAS. Use Python's standard library for all file/report handling and the existing local `git` checkout for archival (exact pathspecs only); do not depend on unavailable `base64`, `tr`, or `gh`.


## Corrected app-bundle config probe prepared (2026-12-27)

Source: [IoStoreAppBundleConfigProbe.py](../source/tools/map_asset_inventory/chest_probe/IoStoreAppBundleConfigProbe.py)
- Latest source commit: `c2ffdc2bc1a398bcce5649648f9fc1eaea51da5d`.
- Latest source blob: `c1656ca788bb2a00a82b18e0aadf083a84859765`.
- Searches PlayCover managed app roots, including `~/Library/Containers/io.playcover.PlayCover/Applications/` and the legacy `Data/Applications/` variants, plus app aliases under `~/Applications` and `/Applications`.
- Identifies the client using `CFBundleExecutable=SilverPalaceClient`, known bundle identifiers, or a Silver Palace app-bundle name; it no longer requires exact equality with one possibly variant bundle identifier.
- Scans only loose text/config files inside the selected app bundle; skips `Paks`, `.utoc`, and `.ucas`; rejects files above 8 MiB. It records file path/hash, line, field, and GUID prefix, but always redacts the value after the GUID separator.
- `--self-test` passed: app discovery with a nonmatching bundle ID but matching executable, symlink deduplication, Cloud GUID extraction, key-value redaction, and Paks exclusion.
- `python3 -m py_compile` passed. A mocked end-to-end archive simulation using a temporary local repo and bare Git remote passed: exact-path staging, commit, push, remote readback, unchanged `j.txt`, and repository root checks all passed.
- The helper refuses to push if local `main` contains commits absent from `origin/main`, and stages exactly its two generated report files. It does not use `gh`, `base64`, or the `tr` command; it archives its own timestamped report and terminal log using the existing `~/neznay` Git checkout and `git push origin main`.
- These are assistant-side fixture/simulation checks only. The actual PlayCover bundle has **not** yet been discovered or scanned on the user's Mac.

Next command sequence after syncing `neznay`:
`python3 archive/source/tools/map_asset_inventory/chest_probe/IoStoreAppBundleConfigProbe.py --self-test`
then
`python3 archive/source/tools/map_asset_inventory/chest_probe/IoStoreAppBundleConfigProbe.py`.



## Explicit PlayCover app path supplied; probe updated (2026-12-27)

User confirmed the exact app bundle path:
`/Users/denisrazuvaev/Library/Containers/io.playcover.PlayCover/Applications/com.elementagames.silverpalace.apple.app`.

The earlier run ended before scanning because `plistlib.load()` raised `xml.parsers.expat.ExpatError`; this exception was not handled by the previous `read_info()`. The new probe revision:
- catches `expat.ExpatError` when reading app metadata, so a malformed/nonstandard Info.plist no longer aborts path discovery;
- accepts the supplied `.app` path as its single command-line argument and verifies that `SilverPalaceClient` exists in the bundle;
- records the resolved app path and whether Info.plist could be read;
- includes fixture checks for explicit-path override and malformed Info.plist handling.

Current probe commit: `f1498f240dea896328b14bcb938c33ab5772cb5a`.
Current probe blob: `39fcb364803986d8ff99cff4f62cccadbcf68c0c`.

The actual user app has not yet been read/scanned by this revision. Do not treat the supplied path alone as proof that the executable was validated; the next Mac run will perform that check.


## Explicit app-bundle search — complete, bounded negative result (2026-12-27 17:29)

User-run source: the exact installed app bundle was supplied as `/Users/denisrazuvaev/Library/Containers/io.playcover.PlayCover/Applications/com.elementagames.silverpalace.apple.app`. The probe verified readable Info.plist, `CFBundleIdentifier=com.elementagames.silverpalace.apple`, and `CFBundleExecutable=SilverPalaceClient`.

Raw evidence:
- Report: [SilverPalace_IoStoreOnDemand_AppBundle_20261227_172952_22081.txt](../reports/probes/SilverPalace_IoStoreOnDemand_AppBundle_20261227_172952_22081.txt), blob `e37280362428fa2fca4dfc77c69cb1cd5bf71f36`.
- Probe terminal log: [SilverPalace_IoStoreOnDemand_AppBundle_Terminal_20261227_172952_22081.log](../reports/probes/SilverPalace_IoStoreOnDemand_AppBundle_Terminal_20261227_172952_22081.log), blob `f7abb5df669884554ba5d4713eeb7f4832c8f663`.
- Full user-pasted terminal session (normalized transcript; probe log above remains the raw probe output): [SilverPalace_IoStoreOnDemand_AppBundle_Chat_Transcript_20261227_172952_22081.txt](../reports/probes/SilverPalace_IoStoreOnDemand_AppBundle_Chat_Transcript_20261227_172952_22081.txt).
- User-run probe commit: `929999c462224e9d27b6c1a506f38bdb6103ea0e`; both probe artifacts had Git blob and byte-for-byte readback verified. Repository root was exactly `archive/` + `j.txt`; `j.txt` blob remained `a98d75c0060ab55f280e56736b74072cde6618ee`; recursive tree `truncated=false` (1,742 entries after probe archive).

Execution:
- Self-tests all passed, including explicit path override, executable identification, symlink deduplication, malformed Info.plist handling, GUID extraction, AES-value redaction, and Paks exclusion.
- Exactly one app bundle was selected; `SilverPalaceClient` executable and Info.plist were verified.
- 25 loose text/config files scanned; read errors 0; oversized skips 0.
- Exact `IoStoreOnDemand.ini` count 0; matching text files 0.
- Both target GUIDs absent from these scanned files:
  - `3455B7BA4BBC2BC46365C39BE37765EB`
  - `37866CFC47150995B7423487A04AF9E9`
- `Ias.EncryptionKey=` and `[Cloud]` not found; Paks/UTOC/UCAS were not scanned; AES key bytes were not printed.
- Probe exit 0 and archive status SUCCESS.

Interpretation:
- This conclusively closes the **bounded loose-text app-bundle search** only. It does not show that the two keys are absent from binary resources, Paks, downloaded/on-demand content, generated configuration, or other runtime sources.
- Do not repeat this same app-bundle loose-text scan or broaden it blindly into Paks.
- The previous IDA report shows `0x1010C31DC` is a small guarded lazy accessor: if `byte_10D4E04F8 & 1` is clear, it calls `sub_101071CF0(&byte_10D501384, off_10B60DC98, ...)`; it then returns `&word_10D4E04FA`. This is a global/config-object accessor, not itself the INI reader. The accessor has 345 code references (the prior report emitted only the first 160 callers).
- The INI helper functions `0x10107C8E0` and `0x10107C3E8` prepend/compose `NSBundle.mainBundle.bundlePath` with the caller-supplied relative path, then use `access` or `open/fstat/read`. The exact resolved path argument and the config-object population path remain to be established.
- The prior static report also has `FConfigCacheIni::InitializeConfigSystem` / `IoStoreOnDemand` strings xref'd from `0x104A3DE18`; this startup/config-init function has not yet been decompiled in the targeted investigation.

Next concrete IDA operation (no file/core sweep):
1. Inspect `0x10112CCCC` (the `Ias.*` string-setting query wrapper) and the existing `HYP_Config_QueryStringSetting` call/data path; trace which singleton/config cache it queries.
2. Inspect `sub_101071CF0`, its caller/initializer data `off_10B60DC98`, and the one-time static object initialization at `0x1010C31DC`.
3. Inspect `0x104A3DE18` around the `FConfigCacheIni::InitializeConfigSystem` / `IoStoreOnDemand` string references and the `HYP_IoStoreOnDemand_ProcessConfig` call site. Establish the exact filename/relative path passed to the bundle-path helpers and whether the file is loaded from the app bundle, synthesized, or copied from another config source.
4. Only after the provider/path is confirmed, search that exact source location or producer for the two target GUIDs. No full-core rescan, Paks-wide sweep, process attachment, live-memory read, byte patch, or AES-key-byte output.



## Prepared targeted IDA trace — IoStore path composition and config source (2026-12-27)

Source: [ida_iostore_path_config_source_trace.py](../source/tools/map_asset_inventory/chest_probe/ida/ida_iostore_path_config_source_trace.py), blob `e132567eefb15a9505d49ad85655cc3cdccc9e26`.

The exact app-bundle loose-text scan is complete and bounded; its negative result is documented above. This incremental follow-up is intended to answer the unresolved static questions without another filesystem sweep:

- `0x100F87120` and `0x100F84DBC`: inspect the string-append/initialization helpers used by `sub_1011373A0`, so the relative path passed to the `NSBundle.mainBundle.bundlePath` file helpers can be established exactly rather than inferred from the labels `Cloud` and `IoStoreOnDemand.ini`.
- `0x101071CF0`: inspect the lazy initializer called by `0x1010C31DC`, alongside its associated static data and guard/object xrefs.
- `0x10112C7E8`: inspect the backend called by the existing `HYP_Config_QueryStringSetting` wrapper at `0x10112CCCC`; this is the next layer toward identifying the source object populated by the configuration system.
- `0x104A3DE18`: inspect the startup/configuration initialization candidate identified by the prior string/xref investigation.
- The script includes the existing path-construction and lazy-accessor callsite instruction windows to preserve argument/stack context.

The script is read-only: it does not rename or comment IDB functions, patch bytes, attach to the game, read live memory, scan a core, or extract AES-key bytes. It writes one `IDA_*.txt` report to the existing `~/SilverPalaceMapInventory/ida_map_recon/` directory. Run it in the already-open persistent IDB via **File → Script file…**. Use the existing IDA report sender afterward; do not use the Terminal-probe uploader for this report.

No function rename manifest changes are included because this probe has not yet established new function semantics or applied IDB naming changes.


## IoStore path composition and config-buffer follow-up trace (2026-12-27 17:38)

Source: [IDA_IoStorePath_ConfigSource_Trace_20261227_173828_upload_20261227_173859_25207.txt](../reports/ida/IDA_IoStorePath_ConfigSource_Trace_20261227_173828_upload_20261227_173859_25207.txt), blob `ac054246a177eeec88a159559a8774705098f55a`.

- `0x1023BA040` constructs the filename string `IoStoreOnDemand.ini`.
- At `0x1023BA050-0x1023BA088`, the caller builds a two-element segment array: `Cloud` (length 5) followed by the filename. `0x1011373A0` initializes the destination from the first segment and appends the remaining segment through `0x100F87120`.
- `0x100F87120` inserts `/` when adjacent components do not already contain a slash/backslash separator. This establishes the relative path as `Cloud/IoStoreOnDemand.ini`, not a root-level `IoStoreOnDemand.ini`.
- Combining that relative path with the already confirmed `NSBundle.mainBundle.bundlePath` source in `0x10107C8E0` / `0x10107C3E8` yields the candidate `<mainBundle.bundlePath>/Cloud/IoStoreOnDemand.ini`.
- `0x104A3DE18` contains the startup sequence labelled `FConfigCacheIni::InitializeConfigSystem` at `0x104A3DF54`; the call at `0x104A3DF64` enters `0x1010DF4D0`, followed immediately by `0x1010E1194`. The same routine later initializes/registers `IoStoreOnDemand`.
- `0x10112C7E8` parses a passed UTF-16 text buffer for a key and extracts the associated value. `HYP_Config_QueryStringSetting` at `0x10112CCCC` supplies the text source returned by `0x1010C31DC`.
- `0x1010C31DC` returns `word_10D4E04FA` only after checking `byte_10D4E04F8`; when the flag is clear it calls `0x101071CF0`. The latter formats a `Fatal error:` message and calls error-reporting helpers. Thus this call is a fail-fast guard path, not the population logic. The actual writer of the global string object remains unidentified.
- The previous exact app-bundle scan examined 25 loose text/config files and found no matching file or target GUID in that bounded set. It did not establish the absence of `Cloud/IoStoreOnDemand.ini` if its contents were stored in an excluded/nonstandard representation; it also did not scan Paks/UTOC/UCAS.

## Prepared next IDA trace — global config buffer population (2026-12-27)

Source: [ida_iostore_config_buffer_population_trace.py](../source/tools/map_asset_inventory/chest_probe/ida/ida_iostore_config_buffer_population_trace.py), blob `5cdf9115631f6f1d127c1b8c4b5b398b7e02804d`.

The probe focuses on the global text object's mutation/guard family and the startup sequence around config-cache initialization. It contains an incremental five-entry IDB rename delta:
- `0x100F87120` → `String_AppendPathSegment` (confirmed).
- `0x1011373A0` → `String_JoinPathSegments` (confirmed).
- `0x10112C7E8` → `ConfigText_FindSettingValue` (confirmed).
- `0x1010C31DC` → `HYP_Config_GetGlobalTextBuffer` (hypothesis; returns the guarded global text object but does not show who populates it).
- `0x101071CF0` → `HYP_FatalErrorReporter` (hypothesis; formats `Fatal error:` and routes to error handling).

The script only renames generic function names, preserves analyst-owned non-generic names as collisions, adds function comments with confidence/evidence, and reports delta counts. It does not reapply the cumulative manifest or modify executable bytes. It also dumps caller/callee context for the global-text mutation candidates, the two startup routines, and the guard/string data references.

The script has been committed and read back from GitHub; it has **not** been run in the user's persistent IDB. The cumulative rename manifest must be updated only after the user runs the probe and the report verifies which delta names/comments were actually applied.


## Command-line buffer producer identified; Ias.* source narrowed (2026-12-27 17:43)

Source: [IDA_IoStoreConfigBuffer_Population_Trace_20261227_174322_upload_20261227_174330_26736.txt](../reports/ida/IDA_IoStoreConfigBuffer_Population_Trace_20261227_174322_upload_20261227_174330_26736.txt), blob 5fa6e04702146e4f389814b9fea9b400668f528b.

### Confirmed findings

- The IDA run successfully applied all five names/comments from the previous delta: three confirmed utility/parser names and two explicitly prefixed hypotheses. Counts: renamed 5, collisions 0, missing 0, rename failures 0, comments added 5, comment failures 0.
- 0x1010CB790 is the global command-line buffer setter. It copies the supplied UTF-16 text to word_10D4E84FA, word_10D4F84FA, word_10D4E04FA, and word_10D4F04FA; calls 0x1010CBAF0 for secondary command-line switch/filter processing; and sets guard byte byte_10D4E04F8 = 1.
- Its error path passes the caller's string into the diagnostic template "Error: Command-line contains an invalid '-' character, likely pasted from an email. Cmdline = {0}". This removes ambiguity about the primary global object: it is command-line text, not the contents of the Cloud INI file.
- 0x1010C31DC returns word_10D4E04FA; its guard is set by the setter above. The previous HYP_Config_GetGlobalTextBuffer hypothesis name can now be corrected to CommandLine_GetGlobalTextBuffer in the next IDB delta.
- The startup function 0x104A3ADC8 calls the setter at 0x104A3AE88, 0x104A3AEE8, 0x104A3B138, 0x104A3BCD4, and 0x104A3BD18. A separate caller 0x1014899EC calls it at 0x101489A14 and 0x101489D68. The actual input-argument sources are not yet reconstructed.
- 0x1010DF4D0, entered from the startup stage labelled FConfigCacheIni::InitializeConfigSystem, also reads command-line options from the same global text object. The IoStore On-Demand consumer queries Ias.TocUrl and Ias.EncryptionKey through the same parser.
- Separately, the consumer constructs Cloud/IoStoreOnDemand.ini under NSBundle.mainBundle.bundlePath and parses Cloud section fields. This is a separate input; do not infer that the file supplies the Ias.* values.

### IDA rename registry updated

The cumulative registry now contains 121 entries, including the five names/comments verified by this run. Registry commit: 49259863e6f07d55eebee741558187475406c501; blob ddc46768846e57655205763738670ff29df31328. The setter 0x1010CB790 is not included yet because it has not been renamed in the active IDB; its name will be registered after the next probe reports a successful rename.

### Prepared next IDA trace — command-line source provenance

Source: [ida_commandline_iostore_source_trace.py](../source/tools/map_asset_inventory/chest_probe/ida/ida_commandline_iostore_source_trace.py), final blob 28e36dfeaafdd10683a791e9f69f3ed828ed6736, commit 4b0e433bfdfa4c03675c00165d33a89d8d9a14f6.

The read-only-binary probe inspects:
- startup producer 0x104A3ADC8 and every known callsite where it passes a value to 0x1010CB790;
- the other setter caller 0x1014899EC;
- setter 0x1010CB790 and related switch/filter helpers 0x1010CBAF0, 0x1010CBE1C, 0x1010F5AB8, and 0x101130930;
- 0x1010DF4D0, 0x1023B9E18, and the two command-line text query functions;
- exact disassembly windows around seven setter callsites, plus data references to all four command-line buffers and their initialization guard.

Its only naming changes are: 0x1010CB790 → CommandLine_SetGlobalBuffers (confirmed), and 0x1010C31DC → CommandLine_GetGlobalTextBuffer (correct our own previous HYP name). It removes only the older assistant-owned comment line for that accessor and preserves all other IDB comments/names. It does not reapply the historical rename manifest.

The probe was run in the persistent IDB and its raw report is archived below. The successful rename delta was applied and the cumulative registry was updated with the confirmed setter name and corrected getter name.


## iOS command-line source trace — assembly path identified (2026-12-27 17:50)

Source: [IDA_IoStoreCommandLine_Source_Trace_20261227_175016_upload_20261227_175027_29156.txt](../reports/ida/IDA_IoStoreCommandLine_Source_Trace_20261227_175016_upload_20261227_175027_29156.txt), blob 393d835a03e1d6494dbca82e50859172bea0623c.

### Confirmed findings

- The IDA rename delta completed without collisions or failures:
  - 0x1010CB790 → CommandLine_SetGlobalBuffers (RENAMED).
  - 0x1010C31DC → CommandLine_GetGlobalTextBuffer (CORRECTED_OWN_HYPOTHESIS, replacing our earlier HYP_Config_GetGlobalTextBuffer name).
  - Delta counts: renamed 1, corrected own hypothesis 1, collisions 0, missing 0, rename failures 0, comments added 2, comment failures 0.
- The function 0x1014899EC is called from the process start function at 0x104A39F88 and twice from -[IOSAppDelegate handleOpenURL:sourceApplication:annotation:] at 0x10148965C. Its main startup invocation is at 0x104A3A0F8.
- 0x1014899EC starts with an empty command line, converts NSBundle.mainBundle.bundlePath and the Documents directory into UTF-16 strings, then performs two lookups through 0x10107D4EC:
  - section I, key ReplacementCL;
  - section I, key AppendCL.
- When ReplacementCL is present, the function replaces the active command line with that value. When AppendCL is present, it appends the value through 0x1010CBDCC. It then appends each entry from its a1 argument array (subject to its filtering path) and appends the global UTF-16 string at qword_10D57DD28 when nonempty.
- The completed string is logged with the exact label Combined iOS Commandline: %s.
- The app's start routine at 0x104A39F88 invokes this builder; the engine startup path subsequently calls 0x104A3ADC8 from 0x104A36B78 at 0x104A36B8C. In 0x104A3ADC8, the second argument is passed directly to CommandLine_SetGlobalBuffers, so the assembled iOS command line is the input consumed by the engine's global command-line buffers.
- HYP_IoStoreOnDemand_ProcessConfig queries Ias.TocUrl= and Ias.EncryptionKey= from this command-line buffer. Therefore, the remaining key-source search should follow ReplacementCL, AppendCL, the a1 argument array, and qword_10D57DD28, not repeat the already completed app-bundle loose-text scan.

### Remaining unknowns

- The body and callers of 0x10107D4EC must establish where ReplacementCL and AppendCL are read from (for example, bundle metadata, an app configuration resource, a settings store, or another provider). Do not assume a provider based only on the argument names.
- The three callers of 0x1014899EC must be separated: the process-start invocation is the primary boot path; the two UIApplication URL callback invocations may be deep-link handling rather than initial launch.
- The origin and contents of a1 passed to 0x1014899EC remain unverified. Trace the start caller and its input construction before classifying it as process argv or a platform-specific launch-argument array.
- The producer and lifecycle of global string qword_10D57DD28 remain unknown. The next probe records all data references and callers for the object and its adjacent length field qword_10D57DD30.
- No command-line value or AES key bytes were printed or recovered by this trace. The two target GUIDs remain unconfirmed.

### IDA rename registry updated

The cumulative registry now contains 122 entries. Commit: 3fcb695424b0bdf900e504ccfb75ec1232340d28; blob: 7d666c17a6501837f5e5cd46e3e2621d0306c7be. It now records CommandLine_SetGlobalBuffers and the corrected CommandLine_GetGlobalTextBuffer name from the verified delta.

### Prepared next IDA trace — iOS override/config provider provenance

Source: [ida_ios_commandline_config_provenance_trace.py](../source/tools/map_asset_inventory/chest_probe/ida/ida_ios_commandline_config_provenance_trace.py), commit 3e983bc589ad7bac60003a0257e3d351cf2699d2.

The read-only-binary probe targets:
- process start at 0x104A39F88 and engine startup caller 0x104A36B78;
- iOS command-line assembly 0x1014899EC and its UIApplication URL callback;
- override lookup helper 0x10107D4EC, append helper 0x1010CBDCC, and receipt/path helper 0x1014965A0;
- the engine PreInit consumer 0x104A3ADC8;
- global string 0x10D57DD28, adjacent metadata 0x10D57DD30, command-line guard/buffer references, and xrefs to strings ReplacementCL, AppendCL, Combined iOS Commandline, and the two Ias.* option names.

Its only rename delta is 0x1014899EC → IOS_AssembleCommandLine (confirmed from its complete construction, override, append, and diagnostic behavior). The probe does not reapply the historical manifest, attach to the game, read live memory, patch bytes, scan a core, or extract AES-key bytes.

After syncing ~/neznay, run it in the already-open IDA database through **File → Script file…**. The report is written to the existing ~/SilverPalaceMapInventory/ida_map_recon/ directory. Transfer it with the canonical sender script recorded in IDA_SCRIPT_AND_REPORT_TRANSFER.md.

## iOS command-line settings and file input provenance — follow-up (2026-12-27 17:55)

Source: [IDA_IOS_CommandLine_Config_Provenance_Trace_20261227_175453_upload_20261227_175531_31021.txt](../reports/ida/IDA_IOS_CommandLine_Config_Provenance_Trace_20261227_175453_upload_20261227_175531_31021.txt), blob `0816ffbd62e068343cf946ef47bff57a4b931579`.

### Confirmed findings

- The IDA rename delta from the preceding probe was applied successfully: `0x1014899EC` → `IOS_AssembleCommandLine` (`RENAMED=1`, collisions/missing/failures all zero, one function comment added).
- `0x10107D4EC` calls `+[NSUserDefaults standardUserDefaults]`, constructs a lookup key through `0x10107D44C`, calls `-[NSUserDefaults fb_objectForKey:]`, converts the returned string object to UTF-16, and returns whether a value was found. Consequently, the `ReplacementCL` and `AppendCL` settings queried under section `I` are sourced through iOS user defaults, not directly from `Cloud/IoStoreOnDemand.ini`.
- At the time of this report, the exact composed key and settings population path were still unknown. The subsequent 18:00 trace resolves the key strings as `I/ReplacementCL` and `I/AppendCL`; the setter/population path and actual stored values remain unresolved (see follow-up below).
- The process-start function `0x104A39F88` builds `qword_10D57DD28` from its real `argv[1...]` entries: it iterates the argument vector, converts each argument to UTF-16, joins them, then stores the resulting string at `0x10D57DD28`. This is not an independent configuration provider.
- Immediately before the boot call to `IOS_AssembleCommandLine` at `0x104A3A0F8`, `start` zeroes the local two-word argument structure at `0x104A3A0F0`. Thus the builder's `a1` input is empty on this primary boot path. Its two other calls are in `-[IOSAppDelegate handleOpenURL:sourceApplication:annotation:]` and belong to the separate URL callback path.
- At the time of this report, the path-helper suffix semantics were not yet traced. The subsequent 18:00 report shows that the caller appends only `/` to the bundle path and Documents path before passing those candidate strings to `0x1014965A0`; no filename component is constructed in the visible caller. The file-open import and this directory-like candidate behavior remain under investigation.
- No actual `Ias.EncryptionKey` or `Ias.TocUrl` value was extracted. No AES-key bytes were printed, and the two outstanding target GUID mappings remain unresolved.

### IDA rename registry updated

The cumulative registry now contains 123 entries and records `IOS_AssembleCommandLine` from the successful delta. The registry source metadata points to this probe/report pair.

### Prepared next IDA trace — settings key and command-line file path

Source: [ida_ios_commandline_setting_file_provider_trace.py](../source/tools/map_asset_inventory/chest_probe/ida/ida_ios_commandline_setting_file_provider_trace.py), commit `7e87acfe436c6df43760de712f42e73a01858260`, blob `5d922d8a14b04fc01f92390c4026ad3a95e14b79`.

The read-only IDAPython probe inspects:
- `0x10107D44C` and `0x10107D4EC` to establish the exact user-defaults key composition and retrieval contract;
- callers of the user-defaults helper, including `0x100FA6FCC` and `0x100FB0328`;
- `0x1014965A0`, `0x100FB2AA8`, and `0x100F86CEC` to resolve the exact path passed to `fopen` and whether the path helpers append any filename component;
- the startup `argv` builder, URL callback path, file-read/append callsites, user-defaults setter/getter selector references, and the already identified global command-line buffers.

Its three-entry incremental rename delta is:
- `0x10107D4EC` → `IOS_UserDefaults_GetStringForSectionKey` (confirmed);
- `0x1014965A0` → `IOS_AppendCommandLineFileContents` (confirmed);
- `0x1010CBDCC` → `CommandLine_AppendText` (confirmed).

The probe does not reapply the historical manifest, attach to the game, read live memory, patch executable bytes, scan a core, or extract AES-key bytes. The new script was committed and read back from GitHub. It was subsequently run in the persistent IDB; its three-entry rename delta completed successfully. The archived report and confirmed findings are recorded in the 18:00 follow-up below. Its report went to the existing `~/SilverPalaceMapInventory/ida_map_recon/` directory and was transferred with the canonical sender:
`$HOME/neznay/archive/source/tools/map_asset_inventory/chest_probe/ida/send_ida_report.sh`.

## iOS command-line settings keys and file candidate behavior — 18:00 follow-up (2026-12-27)

Source: [IDA_IOS_CommandLine_Setting_File_Provider_Trace_20261227_180044_upload_20261227_180126_33142.txt](../reports/ida/IDA_IOS_CommandLine_Setting_File_Provider_Trace_20261227_180044_upload_20261227_180126_33142.txt), blob `e1137dddb0741f8b8ec1a9dec0a4233ff2d7e41a`.

### Confirmed findings

- The preceding IDA delta was applied cleanly:
  - `0x10107D4EC` → `IOS_UserDefaults_GetStringForSectionKey`.
  - `0x1014965A0` → `IOS_AppendCommandLineFileContents`.
  - `0x1010CBDCC` → `CommandLine_AppendText`.
  - Counts: renamed 3, already-correct 0, collisions 0, missing 0, rename failures 0, comments added 3, comment failures 0.
- `0x10107D44C` joins its two UTF-16 string arguments with `/` and returns an NSString. In `IOS_AssembleCommandLine`, the arguments are section `I` and setting names `ReplacementCL` / `AppendCL`. The exact standard-user-defaults keys are therefore `I/ReplacementCL` and `I/AppendCL`.
- `0x10107D4EC` calls `+[NSUserDefaults standardUserDefaults]`, constructs that slash-separated key, retrieves it using `-[NSUserDefaults fb_objectForKey:]`, and converts the returned string to UTF-16. The values come through the app's standard iOS defaults domain. Their actual stored values and the code/provider that writes them are not yet known.
- A separate caller at `0x100FB0328` uses the same getter with `Unreal Engine/Identifiers` and `M`, demonstrating another slash-separated hierarchical defaults key. This is a separate identifier setting and is not evidence that it supplies the IoStore On-Demand values.
- The path helper `0x100F86CEC` appends the supplied UTF-16 string to an FString-like object. In the iOS startup caller it appends only `/` to `NSBundle.mainBundle.bundlePath`, and separately appends only `/` to the Documents directory returned by `NSSearchPathForDirectoriesInDomains(9, 1, 1)`.
- The receipt-dependent branch in `IOS_AssembleCommandLine` passes the Documents candidate (`Documents/`) to `IOS_AppendCommandLineFileContents` first when the receipt URL's last component is `sandboxReceipt`; if the open helper returns false, it passes the bundle candidate (`bundlePath/`). When the receipt is not sandboxed, it passes the bundle candidate only.
- `IOS_AppendCommandLineFileContents` converts the supplied UTF-16 candidate to a C string and passes it directly to the `_openssl_fopen_0` import with mode `r`. It then attempts `fgets`, strips trailing newline characters, converts any line read to UTF-16, and appends it to the global command line through `CommandLine_AppendText`.
- Crucially, no filename suffix is built between the path candidates and the `fopen` call in the traced code. The exact import implementation/semantics and the reason these directory-like paths are passed to it are still unresolved. Do not invent a filename or claim that a particular command-line file has been found.
- No actual `Ias.EncryptionKey` or `Ias.TocUrl` value was extracted. No AES-key bytes were printed. The two outstanding GUID mappings remain unresolved.

### IDA rename registry updated

The cumulative registry now contains 126 entries. It includes the three successful names from this report and retains the previously confirmed `IOS_AssembleCommandLine` name. Registry state and source metadata point to this report/script pair.

### Prepared next IDA trace — defaults writer and actual fopen target

Source: [ida_ios_commandline_file_and_defaults_writer_trace.py](../source/tools/map_asset_inventory/chest_probe/ida/ida_ios_commandline_file_and_defaults_writer_trace.py), commit `58042e2fc3031e9b3893d137889c561d38903ed4`, blob `50d2fe150a8bdb7cd3f3a8c05f02ac8c5be56863`.

This focused read-only IDAPython probe inspects:
- `0x10107D3DC` and its callers to identify the code that writes or updates the hierarchical NSUserDefaults entries;
- the section/key builder `0x10107D44C`, getter `0x10107D4EC`, and related identifier initialization path;
- `0x100F84DC0` / `0x100F86CEC` to validate the exact string append operation;
- the `IOS_AssembleCommandLine` callsites, the two candidate paths, and `IOS_AppendCommandLineFileContents`;
- the `_openssl_fopen_0` import and its references, plus NSUserDefaults setter/reader selector references and possible command-line filename strings.

Its only naming changes are:
- `0x10107D44C` → `IOS_UserDefaults_BuildSectionKey` (confirmed);
- `0x100F86CEC` → `String_Append` (confirmed).

The script does not reapply the historical manifest, attach to the game, read live memory, patch executable bytes, scan a core, or extract AES-key bytes. At the time this note was written it had not yet been run; the subsequent 18:06 trace below records its execution and successful rename delta. The report was written to the existing `~/SilverPalaceMapInventory/ida_map_recon/` directory and transferred with the canonical sender:
`$HOME/neznay/archive/source/tools/map_asset_inventory/chest_probe/ida/send_ida_report.sh`.



## iOS command-line writer/path follow-up — 18:06 IDA run (2026-12-27)

Source: [IDA_IOS_CommandLine_File_And_Defaults_Writer_Trace_20261227_180633_upload_20261227_180753_35267.txt](../reports/ida/IDA_IOS_CommandLine_File_And_Defaults_Writer_Trace_20261227_180633_upload_20261227_180753_35267.txt), blob `4e1a150b2cd97d3ef3b7763a7a07bbfe3fb08575`.

Probe source: [ida_ios_commandline_file_and_defaults_writer_trace.py](../source/tools/map_asset_inventory/chest_probe/ida/ida_ios_commandline_file_and_defaults_writer_trace.py), commit `58042e2fc3031e9b3893d137889c561d38903ed4`, blob `50d2fe150a8bdb7cd3f3a8c05f02ac8c5be56863`.

### Confirmed findings

- The prepared probe was run in the persistent IDB. Its incremental rename delta was applied successfully:
  - `0x10107D44C` → `IOS_UserDefaults_BuildSectionKey` (confirmed).
  - `0x100F86CEC` → `String_Append` (confirmed).
  - Counts: renamed 2, collisions 0, missing 0, rename failures 0, comments added 2, comment failures 0.
- The generic writer helper `0x10107D3DC` does call `+[NSUserDefaults standardUserDefaults]`, constructs a section/key name through `IOS_UserDefaults_BuildSectionKey`, and stores a string through `-[NSUserDefaults fb_setObject:forKey:]`.
- Its only direct application caller found by this report is `0x100FB0328`, at `0x100FB0464`. That caller reads and, when needed, writes the separate hierarchical identifier key `Unreal Engine/Identifiers/M`. Its cached value is `xmmword_10D1BD2B0`; it is not the writer for `I/ReplacementCL` or `I/AppendCL`.
- Thus the actual population path and stored values for `I/ReplacementCL` and `I/AppendCL` remain unidentified. This report does not prove that no other code or external launch/configuration provider writes those standard defaults; it only rules out treating the observed `0x10107D3DC` → `0x100FB0328` path as their writer.
- The UIApplication callback `-[IOSAppDelegate handleOpenURL:sourceApplication:annotation:]` at `0x10148965C` obtains `url.absoluteString`, removes percent encoding, derives a string around its URL delimiter, and calls `IOS_AssembleCommandLine` at `0x1014897F8` / `0x1014899AC`. Keep this URL callback input distinct from the process-start invocation of the same builder.
- The file candidate construction remains unusual: `IOS_AssembleCommandLine` appends only `/` to the bundle path and Documents path before calling `IOS_AppendCommandLineFileContents`. The latter places its generated C-string buffer into `__filename`, calls `sub_100FB2AA8`, and then passes `__filename` directly to `_openssl_fopen_0` with mode `r`.
- The import `_openssl_fopen_0` is a branch alias to the ordinary `_fopen` stub in this binary; no special path rewriting was identified at that import. Cross-checking the immediately preceding 18:00 report shows that its `sub_100FB2AA8` pseudocode was already present there: it converts the supplied UTF-16 code units to UTF-8 within the supplied byte capacity, handles valid surrogate pairs, and substitutes `?` for unsupported/invalid code points. In this caller, the sizing helper receives the source length excluding the UTF-16 terminator, the capacity is `UTF8_size + 1`, and the converter receives the code-unit count including the terminator. Therefore the output is a NUL-terminated UTF-8 encoding of the same path; the conversion helper does not append a filename component or rewrite the directory path.
- The reader returns true when the file handle is non-null, regardless of whether `fgets` returns a line. That is a static control-flow finding; runtime behavior for the directory-like candidate paths was not tested.
- No `Ias.EncryptionKey` or `Ias.TocUrl` value was recovered, no AES-key bytes were extracted, and the two outstanding GUID mappings remain unresolved.

### Registry update

The cumulative IDA rename registry is updated to 128 entries, adding only the two names confirmed by this run. No historical names were reapplied.

### Next evidence target

The string-conversion question is closed by the existing 18:00 report; do not rerun IDA for `sub_100FB2AA8`. The static call path now establishes that `fopen` receives the NUL-terminated UTF-8 form of a directory path ending in `/` (Documents first only under the sandbox-receipt branch, otherwise the app bundle). Runtime behavior of opening/reading those directory paths remains untested.

The unresolved provider is now the actual persisted/default value source for `I/ReplacementCL` and `I/AppendCL`. The only application call to the custom `NSUserDefaults` writer found in these traces writes `Unreal Engine/Identifiers/M`, which is unrelated. The next useful evidence should come from the already-existing PlayCover app container's standard-defaults domain, after its exact preferences-file path is established from the known workspace/container inventory. Inspect read-only; do not dump credential values or AES key bytes. If that path is not yet established, first resolve the container/preferences location without broad filesystem scans. Do not repeat the app-bundle text scan, PAK/UTOC/UCAS scan, or core scan.
The next useful static target is `sub_100FB2AA8` (called immediately before `_openssl_fopen_0`), together with only the directly relevant UTF-16-to-C-string sizing/conversion helpers `0x100FB2494` and `0x100FB2830`. Establish whether the helper merely encodes/copies the supplied path or changes it, and record the precise C-string construction. In parallel, restrict the defaults-provider search to the literal `I`, `ReplacementCL`, and `AppendCL` references and the exact setting callsites; do not broaden to all thousands of generic `fb_setObject:forKey:` references. Do not repeat the bundle scan, PAK/UTOC/UCAS scan, or core scan.


## Two outstanding GUID UTOC header verification — 2026-12-27

Source report: [SilverPalace_TwoUnresolvedGuid_UTOCHeader_20261227.txt](../reports/probes/SilverPalace_TwoUnresolvedGuid_UTOCHeader_20261227.txt).

The two UTOC files uploaded to the repository root were inspected directly from their exact GitHub blobs and moved without content changes to:
- `archive/data/pakchunk27bb-artresenvopenworldstaticmesh-iosclient_7_p.utoc` (614 bytes; blob `6f295d5d98f21072fa14188dc14386d023c115de`).
- `archive/data/pakchunk27ab-artresenvopenworldstaticmeshpoiitoq-iosclient_1_p.utoc` (594 bytes; blob `a44ed38d1547eed459bf033e91dea0af0d54d820`).

Both headers are IoStore version 7 with `TocHeaderSize=144`. Their `EncryptionKeyGuid` values at offset `0x40` exactly match the two outstanding GUIDs. Both have `ContainerFlags=0x0B` at offset `0x50`: Compressed, Encrypted and Indexed are set; Signed, OnDemand and Patch are not. `EncryptionMethod=0x00` at offset `0x51`.

**Consequence:** these exact two containers are not On-Demand. This rejects the earlier working assumption that the two unresolved GUIDs identify On-Demand containers. It does not validate either AES candidate: the prior direct CUE4Parse `TestAesKey` checks still fail, so both mappings remain unresolved and no keys were added or changed. This check also says nothing about whether other game containers are On-Demand.

The static `Ias.TocUrl` / `Ias.EncryptionKey` path remains a separate confirmed code path, but no link from that path to these two non-On-Demand containers has been demonstrated. The next narrow investigation remains identifying the actual provider/value source for standard defaults `I/ReplacementCL` and `I/AppendCL`; do not repeat the broad app-bundle, PAK/UTOC/UCAS, or core scans.


## Legacy UTOC client-usage assessment — 2026-12-27

Source report: [SilverPalace_TwoLegacyUtoc_RuntimeUsageCheck_20261227.txt](../reports/probes/SilverPalace_TwoLegacyUtoc_RuntimeUsageCheck_20261227.txt).

The two exact legacy UTOCs are confirmed present in old versioned PersistentDownloadDir/Paks folders and in the inclusive CUE4Parse VFS inventory. The audit recursively enumerated every *.utoc and *.pak under the Paks roots, registered 1,393 paths, and left both target IoStoreReaders in its 70-entry unloaded list with FileCount=0 and Status=NO_AES_MAPPING_FOR_CONTAINER_KEY_GUID. This was an external CUE4Parse audit, not the game's runtime.

The existing 1.0.0.41 process core contained both raw GUID patterns next to 32-byte candidates that passed only the narrow first-Directory-Index-block heuristic. The strict subsequent CUE4Parse TestAesKey checks failed, and neither exact UTOC mounted. The core therefore gives evidence that the process memory contained GUID-associated data, but the available reports do not prove that the client opened or consumed either exact container. Do not classify these AES candidates as recovered.

The old 27ab _1_p container is not the 1.0.0.41 27ab _28_p UTOC selected in the existing current-version target list; the latter has a different GUID. The 27bb target's current-version replacement/status has not been established. A definitive follow-up would require checking existing runtime FIoDispatcher/IoStoreReader registration and mount-state data or a focused file-open trace; do not capture another core or repeat the broad scan/audit.


## Prepared existing-Core41 runtime IoStore usage probe — 2026-12-27

The next runtime-state check uses the already existing `~/sp.multikey_1.0.0.41_full.core`; it does not capture another core. The static source is the existing IDA report `archive/reports/ida/SilverPalace_Pak_IoStore_Xrefs_IDA.txt`, function `sub_10238D078`.

Confirmed from the disassembly:
- A reader-side object is allocated with size `0x360`; its `EncryptionKeyGuid` is read from `object + 0xC0`.
- The mount manager writes 0x40-byte result records: source PAK path FString at `+0x00`, mount-point FString at `+0x10`, PakOrder at `+0x20`, GUID at `+0x24`, and a raw dword copied from reader `+0x2F0` to record `+0x34`.
- The static code has a `DeferredMissingEncryptionKey` branch that still reaches result-record insertion. Therefore the presence of a manager record proves the game mount manager processed/tracked a PAK path, but it does not alone prove successful IoStore mounting or asset reads.
- The raw `+0x34` dword and reader fields `+0x2E9`, `+0x2F0` and `+0x351` are not semantically interpreted by the prepared probe.

Prepared read-only source:
- `archive/source/tools/map_asset_inventory/core_iostore_mount_state_probe_1_0_0_41.py`
- `archive/source/tools/map_asset_inventory/run_iostore_mount_state_probe_1_0_0_41.sh`

The probe validates the existing core's exact size, mtime, SilverPalaceClient UUID and slide. It searches only writable, file-backed core segments for each target GUID, checks the two structurally derived record/object layouts, decodes only the candidate PAK path and mount point strings, and never reads or prints AES key bytes. It does not attach to the game, read live memory, or write to the core. The runner preserves the probe source/dependency, report, terminal log and finalization receipt in the existing persistent local mirror and GitHub, staging only the exact report artifacts in the local neznay checkout.


## Core41 IoStore probe correction after local first-run guard — 2026-12-27

The first runner invocation stopped before opening the core because it rejected the user's unrelated pre-existing modified and untracked files in `~/neznay`. No analysis was executed. The user's diagnostic status confirmed one unrelated modified source (`DiscoverAllCurrent41AESKeys.py`), numerous untracked reports/data/build outputs, no staged changes, and no tracked changes to the IoStore probe itself. These files must remain untouched.

The runner has been corrected to:
- stop checking global worktree cleanliness; verify only the three required probe/dependency files against HEAD;
- preserve unrelated tracked, staged, and untracked user changes;
- stage only the two generated report/log paths and use `git commit --only` for those paths, then verify the pre-existing staged path set is unchanged;
- set `PYTHONDONTWRITEBYTECODE=1` for Python invocations so this run does not create extra bytecode-cache files.

A second static review of `sub_10238D078` corrected the mount-manager result record size. Its array stride is `(index << 6) - (index << 3) = 0x38`, not `0x40`. Its fields remain: path FString `+0x00`, mount-point FString `+0x10`, order `+0x20`, GUID `+0x24`, raw copied status dword `+0x34`; the record ends at `+0x38`. The probe now reads exactly 0x38 bytes, avoiding the next record. GUID byte order follows the already validated `guid_memory_bytes` method in `ProbeCurrent41MapKeysFullDump.py`.

No core was opened by the failed first runner attempt, and no new core was captured. The corrected probe still requires its self-tests to pass before its read-only pass over the existing core.

## 2026-12-27 — Runtime-state probe runner Git-count parsing correction

The user's first run after updating to commit `31b365c` stopped before opening the existing core with:

```
ERROR=LOCAL_MAIN_DIVERGED_FROM_ORIGIN=0	0
```

The local and remote `main` refs were synchronized. The runner compared the output of `git rev-list --left-right --count` against the literal string `0 0`, but Git separates the two counts with a tab. This was a runner-only formatting bug; no core scan began and the existing core was not modified.

Correction: parse the two whitespace-separated counts with Bash `read -r`, validate that both are numeric, then require both to equal zero. A genuine ahead/behind condition remains a hard stop. No local worktree files are reset, cleaned, stashed, or staged by this correction.
