# Silver Palace PropertyCollector / UStruct alignment audit — CP56

Status: **SUCCESSFULLY_EXECUTED_AND_ARCHIVED** (run tag `20261221_190237_65056`). This finite offline audit under roadmap item 2 (FField/FProperty) passed using the existing CP37 SQLite index and immutable CP49 report; no core reads were performed.

## Purpose

Two unresolved cases may share a layout explanation:

1. `/Script/UnLua/PropertyCollector` has `PropertiesSize=1`, but CP48/CP53 found 30 linked child FFields and a maximum candidate field end of 96. This appears inconsistent only if those child FFields are interpreted as real storage members.
2. `ST_WaterfallSettings_Material_Sewage` has `PropertiesSize=200`, while its sole referencing StructProperty has `ElementSize=208`. CP49 found that the target's 20 child fields are complete and end exactly at 200.

Unreal documents `PropertiesSize` as the total property size where the allocated structure may be larger due to alignment. `UStruct` exposes both `MinAlignment` and `PropertiesSize`; `GetStructureSize` is the actual allocated size. Epic's UE-36849 describes the implementation formula as `Align(PropertiesSize, MinAlignment)`:
- UStruct::GetPropertiesSize: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/UObject/UStruct/GetPropertiesSize?application_version=5.5
- UStruct API fields/functions: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/UObject/UStruct?application_version=5.5
- UE-36849 formula description: https://issues.unrealengine.com/issue/UE-36849

CP56 tests whether the raw owner dword at +0x5C behaves as `MinAlignment` for all 12 unique targets and all 15 StructProperty references from CP49.

## Immutable inputs

### CP49 target extent report

- Path: `archive/reports/probes/SilverPalace_FField_Bool_Mask_Struct_Extent_CP49_20261221_150744_79229.txt`
- Commit: `4cd207af52b75a78305de059a0d85e38f4444245`
- Git blob: `b00693a4be9a24108840cd35285c2d5d5df3313e`
- Bytes: 43,842
- SHA-256: `f74e8fe9bf43996d15a5a8cb6ea4ab5cd59f4a0bd23ea53350a739bbb7ac875d`
- Contains 12 unique target summaries covering 15 StructProperty references.

### Existing CP37 SQLite index

- Local path: `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite`
- Bytes: 998,715,392
- SHA-256: `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`
- Expected tables: 40,639 `sdk_type`, 132,274 `sdk_field`, 234,149 `sdk_property_ref`.
- Opened using SQLite `mode=ro` and `PRAGMA query_only=ON`; the database is never modified or uploaded.

## Target set inherited from CP49

| Target type | PropertiesSize | Referring StructProperty ElementSize | References |
|---|---:|---:|---:|
| St_BuildinglightParameters_PointLight | 113 | 120 | 2 |
| St_BuildinglightParameters_SpotLight | 121 | 128 | 3 |
| St_BuildinglightParameters_RectLight | 113 | 120 | 1 |
| ST_WaterfallSettings_StaticMeshBake | 25 | 32 | 1 |
| ST_WaterfallSettings_Material_Sewage | 200 | 208 | 1 |
| AnimBlueprintGeneratedMutableData (target 1) | 44 | 48 | 1 |
| AnimBlueprintGeneratedMutableData (target 2) | 395 | 400 | 1 |
| AnimBlueprintGeneratedMutableData (target 3) | 171 | 176 | 1 |
| AnimBlueprintGeneratedMutableData (target 4) | 33 | 40 | 1 |
| AnimBlueprintGeneratedMutableData (target 5) | 25 | 32 | 1 |
| AnimBlueprintGeneratedMutableData (target 6) | 50 | 56 | 1 |
| AnimBlueprintGeneratedMutableData (target 7) | 172 | 176 | 1 |
| **Total** | **12 unique targets** |  | **15 references** |

The target labels are disambiguated by exact target addresses in the report. The table records the observed CP49 sizes only; it does not pre-assign +0x5C semantics.

## Exact validation

For each of the 12 target types, CP56:

1. Fetches the exact CP37 `sdk_type` row by address and compares name, object class, source category, SuperStruct and PropertiesSize to CP49.
2. Reads the raw `owner_dword_0x58_candidate` and `owner_dword_0x5C_candidate` from the saved source metadata (also cross-checking the raw header dword when present).
3. Treats +0x5C only as a **MinAlignment candidate** and tests that it is a positive power of two.
4. Re-enumerates the exact StructProperty +0x70 registry references from CP37, comparing the source count and ElementSize histogram to CP49.
5. Tests every referencing property against `ElementSize == Align(PropertiesSize, +0x5C candidate)`.
6. Recomputes child-field count, missing offset/size count and maximum child end from CP37; requires the maximum end to equal PropertiesSize for all 12 targets.

CP56 confirmed the Sewage alignment case as part of the 12/12 target formula pass: `PropertiesSize=200` aligns to `ElementSize=208` under the captured +0x5C alignment candidate. This is an observed CP56 result, not a pre-run hypothesis.

## PropertyCollector investigation

CP56 independently checks the exact CP37 type row at `0x79136B9D0`:

- `/Script/UnLua/PropertyCollector`, object class ScriptStruct, source category USCRIPTSTRUCT, no SuperStruct.
- +0x58 / PropertiesSize candidate = 1.
- +0x5C candidate = 1.
- Exactly 30 child FFields; all names None and all Offset_Internal candidates zero.
- Exact class distribution: StructProperty 23, EnumProperty 2, ObjectProperty 2, BoolProperty 1, IntProperty 1, StrProperty 1.
- Exact typed reference distribution: +0x70 = 25, +0x78 = 2.

### Upstream UnLua source fingerprint

A public immutable Tencent/UnLua source revision contains this definition:

`USTRUCT(noexport) struct FPropertyCollector { };`

Its PropertyRegistry:
- locates `PropertyCollector` as a UScriptStruct;
- constructs cached synthetic Bool/Int/Float/String/Name/Text property descriptors using that owner, `NAME_None`, `RF_Transient` and offset zero;
- creates dynamic descriptors for UClass, UScriptStruct and UEnum through GetFieldProperty, with an EnumProperty child named `UnderlyingType`.

The exact captured 30-field class/reference/name/offset fingerprint is strongly consistent with this design. Public source provenance:
- Header at commit `3f112e8689405eaad79bd1f8f0bc8d598c8f7fc1`, blob `49d624278f4ecf327b6f5bb7f2af5e1354b21163`: https://github.com/Tencent/UnLua/blob/3f112e8689405eaad79bd1f8f0bc8d598c8f7fc1/Plugins/UnLua/Source/UnLua/Private/Registries/PropertyRegistry.h
- Registry implementation at the same commit, blob `58cdab1ee4bc00d8002d56c36cad80f39a78ccbd`: https://github.com/Tencent/UnLua/blob/3f112e8689405eaad79bd1f8f0bc8d598c8f7fc1/Plugins/UnLua/Source/UnLua/Private/Registries/PropertyRegistry.cpp

**Important provenance limit:** the exact commit of the UnLua fork shipped inside Silver Palace has not been established. CP56 will report this as an upstream fingerprint match, not claim byte-identical plugin source. If the match holds, the 30 linked FFields are best explained as synthetic/transient property descriptors owned by an empty marker struct, not 30 storage members occupying its one-byte native size.

## Source and runner

- CP56 initial audit source commit/blob (failed SQL query): `f096c59143b5b737f434b31d4981f852fa6b6dbd` / `4b0350070d1dc1ba8af3b396dddfd7c12ab2ec61`.\n- CP56 corrected audit source commit/blob: `305923dedb06595a17e7c7a01108b66b3d82da84` / `d9ec3bf7a172035ef20d4f4ba0eb66d419516398`. 
- CP56 initial runner commit/blob: `6227a628e8c9bf3615e9212b4f9cc596082a98ed` / `5d8d66b0909d497acd72da9821d22e03b5c652bb`.\n- CP56 corrected runner commit/blob: `d131ff337e445b8dc70bc3ab66c41c48f1ba2b48` / `cfd62b102df07c756483cf0563dd2c0f5a7c6fdc`. 
- Initial 12 self-tests passed. Corrected source adds a 13th SQLite schema regression test that executes the exact reference query against the real `sdk_field.owner_type_ref` column alias.

The runner pins both the CP56 source and CP49 report, verifies the existing local CP37 database by exact byte size and SHA-256, compiles the source, runs self-tests, executes the offline audit, and automatically archives report, terminal log and finalization receipt under `archive/reports/probes/` with Git blob and byte-for-byte readback checks. It also checks root layout, unchanged `j.txt` and a non-truncated recursive tree.

No core read, fresh core, live process, IDA or game-memory write is part of CP56.

## Run

Use this immutable command in macOS Terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/d131ff337e445b8dc70bc3ab66c41c48f1ba2b48/archive/source/tools/core_sdk_explorer/propertycollector_struct_alignment_validation_cp56_runner.py -o /tmp/sp_cp56_runner.py && python3 /tmp/sp_cp56_runner.py
```

### First user run — SQL schema mismatch (2026-12-21)

Run tag: `20261221_185623_62850`.

- The initial source passed `py_compile` and 12/12 self-tests. CP49 report and CP37 SQLite byte size/SHA-256 checks both passed.
- The audit stopped before any substantive result at `sqlite3.OperationalError: no such column: f.source_owner_type_ref`.
- CP37 `sdk_field` stores this relation column as `owner_type_ref`; `source_owner_type_ref` belongs to `sdk_property_ref`. The query is corrected to select `f.owner_type_ref AS source_owner_type_ref`.
- Corrected source commit/blob: `305923dedb06595a17e7c7a01108b66b3d82da84` / `d9ec3bf7a172035ef20d4f4ba0eb66d419516398`.
- Corrected runner commit/blob: `d131ff337e445b8dc70bc3ab66c41c48f1ba2b48` / `cfd62b102df07c756483cf0563dd2c0f5a7c6fdc`; it pins the corrected source.
- A 13th self-test now creates a minimal CP37-shaped in-memory SQLite schema and executes the same reference query, verifying the alias and ElementSize/owner values.
- No core reads, live-process access, IDA or game-memory writes occurred. The runner archived the terminal log and finalization receipt with exact Git blob/byte readback. It correctly reported `GITHUB_ARCHIVE_STATUS=FAILED` because no audit report was produced; this is not a successful CP56 run.
- User-supplied normalized output is preserved at `archive/reports/probes/SilverPalace_PropertyCollector_Struct_Alignment_CP56_Chat_Receipt_20261221_185623_62850.txt`, blob `ebfd55082fa3fb5630013208b7cf898c61943624`.
- Runner terminal log: `archive/reports/probes/SilverPalace_PropertyCollector_Struct_Alignment_CP56_Terminal_20261221_185623_62850.txt`, blob `52d5a44f6d23dfb6ead89b80ca69b19aa767afbd`.
- Runner finalization receipt: `archive/reports/probes/SilverPalace_PropertyCollector_Struct_Alignment_CP56_Finalization_20261221_185623_62850.txt`, blob `cab8e6521dd020a571ff8d8df0b44cad691feb62`.

**Current status: CP56 SUCCESSFULLY_EXECUTED_AND_ARCHIVED.** The corrected runner passed `py_compile`, 13/13 self-tests and the actual offline CP37 audit. Run tag: `20261221_190237_65056`. Results: 12/12 unique Struct target formulas, 15/15 StructProperty references, 12/12 child extents, 30 PropertyCollector fields, `PROPERTYCOLLECTOR_ALIGNMENT=1`, zero failure rows. The archived report, terminal log, finalization receipt and normalized user transcript are listed below. `FPropertyLayoutValidated=NO` remains in force; roadmap item 2 remains open; UFunction/item 3 is blocked.

The previously shown corrected runner command has been executed successfully. It is retained above as historical execution instructions.

## Corrected successful user run — 2026-12-21

- Run tag: `20261221_190237_65056`.
- Corrected source commit/blob: `305923dedb06595a17e7c7a01108b66b3d82da84` / `d9ec3bf7a172035ef20d4f4ba0eb66d419516398`; source 24,887 bytes, SHA-256 `18bb57cec01ebd30618a6417e245ef4bdbe6d0a725aff281c74dbf852bfba7eb`.
- Compile and 13 self-tests passed. Audit exit 0; `CP56_CONSISTENCY_STATUS=PASS`; `CP56_STATUS=PROPERTYCOLLECTOR_AND_STRUCT_ALIGNMENT_RECONCILED`.
- 12 unique Struct targets and all 15 StructProperty references reconciled; 12 child extent checks passed. PropertyCollector has 30 linked fields; +0x5C alignment candidate is 1; zero failure rows.
- Report: `archive/reports/probes/SilverPalace_PropertyCollector_Struct_Alignment_CP56_20261221_190237_65056.txt`; 17,553 bytes; SHA-256 `e0076f0fa3cacf6785e39ff5301b918401c2ee582fce3a63af03c3a2de8df33f`; Git blob `23bfae08d828a61f6df2e668bf6dc6627340a653`; readback verified.
- Terminal log: `archive/reports/probes/SilverPalace_PropertyCollector_Struct_Alignment_CP56_Terminal_20261221_190237_65056.txt`; 4,578 bytes; SHA-256 `8bb2a9c3c6a91d505c9f3a32bfe1a51c6c5df5353bfb5f2758eedaf6465cbfc1`; Git blob `ceb00ef78d89e009b3bda10a82a8266a07df933c`; readback verified.
- Finalization receipt: `archive/reports/probes/SilverPalace_PropertyCollector_Struct_Alignment_CP56_Finalization_20261221_190237_65056.txt`; 1,238 bytes; SHA-256 `ed01b7917ea954a7bd223a5a78bae9ef1d371d1aaaf1e7f1590558f047975821`; Git blob `639b9e81a76cd34895bf321d0f90f9fe5001968e`; readback verified.
- Normalized user Chat Receipt: `archive/reports/probes/SilverPalace_PropertyCollector_Struct_Alignment_CP56_Chat_Receipt_20261221_190237_65056.txt`. It preserves the pasted output while redacting the absolute local account path.
- Explicit scope markers: no core reads, live-process access, IDA access or game-memory writes. `GITHUB_ARCHIVE_STATUS=SUCCESS`.
- Final runner checks: root exactly `archive/` + `j.txt`; j.txt blob unchanged `764560bad2fc698e137162ce0f6295f567d1f178`; recursive tree 503 entries, not truncated.

### Gate after CP56

CP56 resolves the PropertyCollector/Struct alignment exceptions. It does not by itself validate every base FProperty field or subclass payload. Keep `FPropertyLayoutValidated=NO`; continue roadmap item 2 with the generic scalar/flag slots `+0x34/+0x38/+0x40/+0x44` and the remaining subclass payload matrix. Do not start UFunction/item 3 or IDA association until the complete stage-2 gate is satisfied.
