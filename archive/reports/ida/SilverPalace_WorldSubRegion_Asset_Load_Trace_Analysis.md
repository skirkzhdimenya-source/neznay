# Silver Palace — WorldSubRegion asset loading trace analysis

Date: 2026-12-19  
Database: \`SilverPalaceClient\`  
Image base: \`0x100000000\`

Source: the IDA report pasted into chat under the heading
\`SILVER PALACE WORLDSUBREGION ASSET LOAD TRACE\`.

This is an analyzed report, not a verbatim copy of the complete disassembly.
The original pasted report remains the source evidence in the conversation.

## 1. Confirmed asset class

The reflected metadata and class accessor at \`0x106405EE8\` establish:

- Package: \`/Script/SPGameFramework\`
- Class name: \`SPWorldSubRegionSystemDataAsset\`
- Object size passed to the registration helper: \`0x90\` (144 bytes)
- Alignment: \`8\`
- Registration flags: \`0x10000000\`
- Class object cache global: \`qword_10D59B7C0\`

The accessor uses \`sub_1012849E4\` to register/resolve the class and returns
the cached class pointer. The metadata entry at \`0x10C66A7D0\` references this
accessor, followed by the reflected property/name string
\`WorldSubRegionDataMap\` at \`0x10C66A7D8\`.

Important correction to the probe's descriptive label:
\`sub_106262A10\` is **not** the WorldSubRegion asset class accessor. Its own
registration call explicitly names \`SPRoleManagerSystem\` and uses size
\`0x340\`, alignment \`0x10\`. Its presence near the string
\`WorldSubRegionSystemDataAsset\` in the metadata window does not change the
class name returned by that function. The exact relationship of that adjacent
property metadata needs a focused reflection-layout check.

## 2. Asset-load completion callback

\`sub_107867590\` is the implementation reached by the reflected
\`OnWorldRegionConfigLoaded\` thunk at \`0x1064069CC\`.

Observed sequence:

1. It checks the asset/streamable reference stored at subsystem offset
   \`+0x40\`.
2. It calls \`sub_106FB61C4\` to obtain the loaded object.
3. It validates the object against the class returned by
   \`sub_106405DE0\`, then stores the object pointer at subsystem offset
   \`+0x58\`.
4. It calls \`sub_106FB99C0\` with the reference at \`+0x40\`.
5. It reads a data-table pointer from the loaded object at offset \`+0x30\`.
6. It enumerates the rows through \`sub_107868670\`, passing the string tag
   \`"S"\`.
7. For each non-null row, it reads a 64-bit identifier at source-row offset
   \`+0x08\` and compares its billion-divided segment with subsystem
   \`WorldID\` at \`+0x38\`.
8. Matching rows are converted with \`sub_107866E30\` and inserted into the
   subsystem's cached array beginning at \`+0x60\`, using
   \`sub_1078846C4\`.
9. It stores the square of the float at loaded-object offset \`+0x38\` as a
   double at subsystem offset \`+0x178\`.
10. It sets the active flag at subsystem offset \`+0x29\` to \`1\`, invokes a
    virtual method at vtable offset \`+0x190\`, and emits notification/event
    identifier \`0x33\`.

The callback checks source identifiers using:

\`\`\`text
floor(source_row.ID / 1_000_000_000) == subsystem.WorldID
\`\`\`

This independently confirms the same high-order world-ID partition used by
\`QueryMapIDByWorldPosition\`.

## 3. DataTable enumeration and unresolved S/Q distinction

The common helper \`sub_107868670\` is called from two places:

- \`sub_107867590\` (asset-load completion) passes tag \`"S"\`;
- \`sub_107868348\` (point-to-MapID query) passes tag \`"Q"\`.

Both call paths appear to obtain a table pointer from an object at offset
\`+0x30\), but the current trace does not prove that the two call paths resolve
to the same object instance or that the tags denote the same row structure.
The helper performs a row-structure compatibility check and has a diagnostic
path for \`UDataTable::GetAllRows : Incorrect type\`.

Therefore:
- do not collapse \`S\` and \`Q\` into one row schema yet;
- do not assume the callback's \`+0x60\` cache is the exact same cache used by
  the query's \`+0xB0\) world-keyed index;
- inspect the class property layout, the asset-load helper and both
  materialization call sites before assigning semantic names to all fields.

This is the most important unresolved point from the new trace.

## 4. Reflected methods and useful native targets

The metadata window and thunk bodies expose these methods:

| Reflected method | Thunk / implementation |
|---|---|
| \`GetCurrentSubRegionAverageGroundSurface\` | \`0x106406308\` → \`0x107868098\` |
| \`GetCurrentWorldOceanHorizon\` | \`0x1064063F4\` → \`0x107868298\` |
| \`GetCurSubRegionID\` | \`0x1064064D4\`; reads subsystem \`+0x150\` |
| \`GetSubRegionByPriority\` | \`0x106406534\` → \`0x107867A88\` |
| \`GetSubRegionsByRange\` | \`0x106406610\` → \`0x1078689AC\` |
| \`GetWorldOceanHorizonByWorldID\` | \`0x106406784\` → \`0x1078681EC\` |
| \`Init\` | \`0x1064068B0\` → \`0x10786715C\` |
| \`OnWorldRegionConfigLoaded\` | \`0x1064069CC\` → \`0x107867590\` |
| \`QueryMapIDByWorldPosition\` | \`0x106406A24\` → \`0x107868348\` |
| \`TryUpdateCurrentSubRegion\` | \`0x106406B48\` |
| \`UpdateSubRegionInstanceState\` | \`0x106406C04\` |

Particularly useful:
- \`GetCurSubRegionID\` reads a 64-bit value at subsystem offset \`+0x150\`.
- \`GetSubRegionByPriority\` and \`GetSubRegionsByRange\` lead to native
  functions that can reveal the stored region geometry/priority fields.
- \`GetWorldOceanHorizonByWorldID\` and \`GetCurrentWorldOceanHorizon\` may
  reveal additional world-keyed asset data, but are secondary to the MapID
  selection objective.

## 5. Relation to the MapID query already recovered

Previously verified in \`sub_107868348\`:

- input: world identifier plus XY doubles;
- candidate source row ID at source-row offset \`+0x08\`;
- world filter based on \`ID / 1e9\`;
- outer and nested rectangle tests in XY;
- selected ID: highest priority, then smallest ID on a tie;
- \`-1\` when no region contains the point;
- Z is not read by this query.

The new callback trace proves that the subsystem also builds a world-filtered
region cache when its asset load completes. The callback's cache insertion
helper is \`sub_1078846C4\`; the point query's separate map/index materialization
path uses \`sub_107884108\` and \`sub_107884610\`.

## 6. Next questions

1. What are the exact reflected field offsets and types for the
   \`SPWorldSubRegionSystemDataAsset\` object, especially the member at
   \`+0x30\) and its relationship to the property name
   \`WorldSubRegionDataMap\`?
2. What do the row tags \`"S"\` and \`"Q"\` represent, and are they distinct
   source structures or labels passed through a generic helper?
3. What is the precise layout of the callback cache at \`+0x60\), and how does
   it differ from the query cache/index at \`+0xB0\)?
4. What do \`GetSubRegionByPriority\` and \`GetSubRegionsByRange\` return, and
   which row fields supply their values?
5. Which packaged asset/table contains the Silver Palace world rows and
   candidate MapIDs?

## 7. Evidence boundaries

Confirmed from the pasted trace:
- class registration name/package/size for \`SPWorldSubRegionSystemDataAsset\`;
- reflected \`OnWorldRegionConfigLoaded\` thunk and callback body;
- asset pointer/cache offsets \`+0x40\`, \`+0x58\), region cache start
  \`+0x60\`, WorldID \`+0x38\), active byte \`+0x29\);
- table access at loaded asset offset \`+0x30\);
- callback row filter by 64-bit ID divided by \`1e9\);
- row materialization and insertion path;
- \`GetCurSubRegionID\` reading offset \`+0x150\`;
- distinct tags \`"S"\` and \`"Q"\` at the two observed enumeration call sites.

Not yet proven:
- exact serialized source asset filename or package path;
- complete reflected member layout of the data asset;
- semantic identity of the \`S\` and \`Q\` row structures;
- candidate map IDs for the Silver Palace world;
- the relationship between callback cache \`+0x60\` and query index \`+0xB0\`.

