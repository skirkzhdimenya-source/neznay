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

Trace the static configuration source and INI loader before searching more files:

1. `0x1010C31DC`: identify the exact string/config object returned to `HYP_Config_QueryStringSetting` and where it is populated (e.g. launch/config overrides versus another source).
2. `0x10107C8E0`, `0x10107C3E8`, `0x1011373A0`: identify how `IoStoreOnDemand.ini` and the `Cloud` section are resolved and which config cache/file path is used.
3. `0x1010CE904`, `0x1010D1B5C`, `0x1010D65E8`, `0x1010D69AC`: identify the INI parser and whether the entry data arrives from local storage or a previously loaded config object.
4. `0x1010CB438`: confirm decoder semantics without printing or persisting key bytes.
5. Search exact target GUIDs only in source containers/files that the static call chain identifies; continue to require exact UTOC validation.

Do not return to blind core scanning. Do not attach to the game, read live memory, patch the executable, or change the IDB without a separate justified operation. A future IDA probe must be incremental and reuse existing IDB names. IDAPython reports must be named `IDA_*.txt` and written directly to `~/SilverPalaceMapInventory/ida_map_recon/` for the existing `send_ida_report.sh` helper. The `/tmp` report + terminal-log + `gh` auto-archive contract in `REPOSITORY_RULES.md` applies to Terminal probes, not this IDA-specific sender workflow. Run the applicable pre-delivery checks before giving the user a command.

## Archive history and repository notes

- The source trace was initially committed by the user as `8b5f0a015b744498d80263bca8c02be7fc044a1e` to `automap-transfer/`. The report has since been moved without content changes to the canonical path above; Git blob SHA remains `d8cd7184f924b5cd779e1634f94dec8c3974cb55`.
- The three related prior reports listed above were also relocated byte-for-byte from `automap-transfer/` to `archive/reports/probes/`.
- User-provided terminal output is preserved separately as a normalized Chat Receipt; it is not represented as a byte-identical local terminal log.
- The repository's currently observed root still contains pre-existing entries beyond `j.txt` and `archive/`. Do not claim root-layout compliance. A full historical root/transfer-folder reorganization remains a separate preservation-sensitive task; no unrelated items were moved in this update.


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
