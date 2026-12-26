# Silver Palace — reassessment of the 520 vs 542+ placement discrepancy

Date: 2026-12-26

## Correction: the 22 TemplateID=304 objects are already inside 520

The earlier `ChestWorldReferenceAudit_Fixed_20261225_092810.txt` reports:
- `WORLD_COLLECT_TYPE_FREQ: Value=1 | Count=520`
- TemplateID 304: 22 world placements.
- TemplateID 6204: 13 world placements.

Both 304 and 6204 are part of the 520 `CollectType=1` rows. The 22 MailBox actor-path matches on TemplateID 304 therefore **cannot be added to 520 again** to explain a 542 result. This was an easy but incorrect arithmetic interpretation to make.

The 520 breakdown is:
- 200: 221
- 201: 85
- 202: 36
- 203: 49
- 301: 64
- 302: 30
- 304: 22
- 6204: 13
- total: 520.

The 22 rows with TemplateID 304 have UUID 5006. The old interaction-object resolution report maps the UUID's InteractingActorType path to `BP_InteractableObjectCollectable_MailBox`, while its StateLoader path is ChestSmall. TemplateID 6204 has a second conflict: ChestOpenLock StateLoader versus MailBox Actor path. Both groups are already counted once in 520.

## A separate source of map placements exists: FunctionalNPC

The game's `DataEnumTypeConfig.FunctionalNPCType` explicitly includes:
`MailBox = 110`.

The TableData trace also identifies separate functional-NPC tables:
- `p_functionalnpctable.data`
- `p_functionalnpctable_main.data`
- `p_functionalnpctable_qd.data`
- `p_functionalnpc_com.data`
- `p_functionalnpc_com_qd.data`
- `c_functionalnpcinfo.data`
- `c_functionalnpcinfo_qd.data`
- `c_mailboxtemplatetable.data`

The P/C FunctionalNPC row schema carries `ID`, `MapID`, `Position`, `Rotation`, and `Type` (field 5); `TemplateID` is field 6 and NPC info ID is field 7. Thus FunctionalNPC mailboxes are coordinate-bearing placements from a different data system than `P_WorldCollectObjTable`.

This makes the FunctionalNPC tables a legitimate independent source to examine when reconciling a larger map-marker total. However, the exact number of `Type=110` rows has **not** been established in the archived reports. A previous attempt to count them parsed the outer protobuf wrapper as one row and returned `ROWS=1`; that result was a parser bug. A corrected nested-row parser was supplied, but no successful output has been archived here. No MailBox count should be inferred from that failed attempt.

The `C_MailBoxTemplateTable` schema was found with one row in the old audit, but its actual row values were not printed. The row count of this template table is not the number of mailboxes placed in the world.

## The 520 snapshot is not proven to cover every installed update layer

The December 25 chest scan identifies the source TableData container as:
`.../cookeddata/silverpalace/content/paks/pakchunk0-tabledata-iosclient.pak`.

The fixed world-reference audit records `INITIAL_MOUNTS=0` and `DEFAULT_KEY_MOUNTS=2`, but does not publish a full list of all update PAK/UTOC sources or prove that the latest downloaded content-layer overrides were included. It therefore establishes the row count in the audited TableData snapshot, not necessarily every newer content patch installed alongside it.

A separate archived probe source also contains an explicit exclusion token for `1.0.0.33-001` during its asset search. That probe was an asset-inventory job, not the world-table count itself, so it does not prove that the chest audit excluded the same update. It does show why version-layer scope must be checked explicitly rather than assumed.

Consequently, 520 is a confirmed count for the audited `P_WorldCollectObjTable` snapshot; it is not proof that the latest installed build contains no additional world placements.

## Most plausible unresolved explanations for 542+

The count 542 is not derived by the currently archived source-table report. The strongest unverified avenues are:

1. **Separate FunctionalNPC placements.** Count all `Type=110` rows in the global/main/QD/com tables, then deduplicate by stable placement ID and MapID. Compare their coordinates with TemplateID 304/6204 placements to detect whether mailboxes are already represented in both systems.
2. **Content patch overrides.** Enumerate all mounted TableData PAKs/UTOCs for the currently installed build, including update layers. Identify every provider winner for `p_worldcollectobjtable.data`, `p_collectiontable.data`, `c_worldcollectclientdata.data`, and FunctionalNPC tables. Compare row counts, content hashes, and placement IDs between base and update packages.
3. **Additional chest actor families.** Resolve every UUID referenced by all world templates, not only the old hard-coded five UUIDs (5001, 5002, 5003, 5006, 6204). In particular, resolve UUID 6003 and 101104036 for TemplateIDs 301 and 302.

The first two avenues should be checked before interpreting the 22-object gap. The `TemplateID=304` count is not an extra 22; it is already part of 520.

## Evidence references

- `automap-transfer/ChestWorldReferenceAudit_Fixed_20261225_092810.txt` — 520 `CollectType=1`, template frequencies, interaction-object resolution and table schemas.
- `automap-transfer/RegionalBoxWorldDetails_20261225_093106.txt` — TemplateIDs 200/201/202/304/6204 and UUID 5001/5002/5003/5006/6204 resolution; 22 TemplateID 304 placements are included in the 377 regional-icon population.
- `transfer/MapCollectionTagDataProbe_20261225_011416/DataEnumTypeConfig.lua.txt` in SpMap — `FunctionalNPCType.MailBox=110`.
- `archive/reports/probes/SilverPalace_Map_UI_TableData_Blueprint_Trace.txt` — schemas and local-save paths for functional-NPC tables.
- `archive/reports/SilverPalace_CollectionWorldCountAndMapMarkerAudit_20261226.md` — earlier collection-count and map-tag eligibility audit.

## Current conclusion

**520 is a confirmed count in one audited world-collection data table. 542+ remains unverified.** The extra 22 must not be attributed to the 22 TemplateID 304 mailboxes, because those are already counted. The next comparison must merge the separate FunctionalNPC placement source and every installed TableData update layer, with duplicate detection.
