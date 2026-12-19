# Silver Palace — WorldSubRegion QueryMapIDByWorldPosition analysis

Date: 2026-12-19
Database: \`SilverPalaceClient\`
Image base: \`0x100000000\`

This document records the verified findings from the user-provided IDA trace
\`SILVER PALACE WORLDSUBREGION QUERY RECORD LAYOUT TRACE\`. It is an analysis
summary, not a byte-for-byte copy of the complete console report.

## 1. Confirmed call path

- Reflected method name: \`QueryMapIDByWorldPosition\`
- Reflected metadata string: \`0x10A400074\`
- Metadata entry: \`0x10C66A718\`
- Unreal reflected execution thunk: \`sub_106406A24\` at \`0x106406A24\`
- Native implementation: \`sub_107868348\` at \`0x107868348\`
- Record conversion helper: \`sub_107866E30\` at \`0x107866E30\`
- UDataTable row enumeration helper: \`sub_107868670\` at \`0x107868670\`
- Query cache/index helper: \`sub_107884108\` at \`0x107884108\`

The thunk extracts an integer world identifier and a two-double coordinate
argument, then calls \`sub_107868348(a1, worldID, XY)\`. The native query returns
a 64-bit identifier or \`-1\` when no record matches.

## 2. World filtering

In \`sub_107868348\`, the implementation obtains rows using the type/tag string
\`"Q"\` through \`sub_107868670\`. For each candidate row it reads the 64-bit
identifier at row offset \`+0x08\`, divides it by \`1,000,000,000\`, and compares
the result with the requested \`WorldID\`.

Equivalent condition:

\`\`\`text
floor(Record.ID / 1_000_000_000) == WorldID
\`\`\`

This independently agrees with the Lua-side hierarchy already recovered:
\`WorldID = floor(MapID / 1e9)\`. The query is therefore working with map-like
IDs whose high-order billion-sized segment identifies the world.

## 3. Coordinate conversion

\`sub_107866E30\` materializes the source row into a cached query record.
Its disassembly applies the IEEE-754 value \`100.0\` (\`0x42C80000\`) to integer
coordinate components before widening the resulting float values to doubles.

The helper also converts the row's nested coordinate triples into an array
whose element stride is \`0x38\` bytes (56 bytes). This is the source of the
nested rectangular bounds tested by the query.

The observed conversion factor is confirmed by the instructions. The semantic
unit represented by one source integer is not yet independently established;
do not infer meters or centimeters from the multiplier alone.

## 4. Cached query-record layout

The query's outer cached records have a stride of \`0x58\` bytes (88 bytes).
Fields and offsets observed in \`sub_107868348\`:

| Offset | Observed use |
|---|---|
| \`+0x00\` | 64-bit record identifier; used as returned ID and as final tie-break |
| \`+0x08\` | pointer to nested bounds array |
| \`+0x10\` | nested bounds count |
| \`+0x18\` | outer minimum X |
| \`+0x20\` | outer minimum Y |
| \`+0x30\` | outer maximum X |
| \`+0x38\` | outer maximum Y |
| \`+0x54\` | integer priority |

The remaining fields are copied by the materialization helper but their
independent semantics are not yet fully established.

Nested bounds have a stride of \`0x38\` bytes (56 bytes). The query compares:
- X against nested offsets \`+0x00\` and \`+0x18\`;
- Y against nested offsets \`+0x08\` and \`+0x20\`.

The nested record also contains further values at \`+0x10\`, \`+0x28\`,
\`+0x30\`, and a flag at \`+0x30\`/the final byte region; exact semantic names
remain unassigned pending the source-asset schema. The helper's generated
element contains three XY pairs and a one-byte validity field at \`+0x30\`.

## 5. Point-in-region test and selection

For a candidate cached outer record, the query first performs inclusive
rectangle checks:

\`\`\`text
outerMinX <= X <= outerMaxX
outerMinY <= Y <= outerMaxY
\`\`\`

It then iterates the nested \`0x38\`-byte elements and accepts the record if at
least one nested rectangle contains the point, also using inclusive limits.

The selected record is deterministic:
1. a record with a higher integer priority at \`+0x54\` replaces a lower-priority
   match;
2. if priorities are equal, the record with the smaller 64-bit ID wins;
3. if no matching record exists, the function returns \`-1\`.

Only the two input doubles are checked. No Z coordinate is read by this query.

## 6. Source asset metadata

The reflected metadata window contains these names:

- \`WorldSubRegionSystemDataAsset\` at string address \`0x10A4000CC\`,
  pointer at \`0x10C66A798\`;
- \`WorldSubRegionDataMap\` at string address \`0x10A4000EA\`,
  pointer at \`0x10C66A7D8\`.

The initialization method \`sub_10786715C\` stores the supplied world ID
at object offset \`+0x30\` and its billion-divided world segment at \`+0x38\`.
It then sets up the subsystem's data and edit-mode state. The trace alone does
not yet identify the actual serialized asset file or prove the schema names
for each source-row field.

## 7. What remains to verify

1. Locate and decode the asset/table behind \`WorldSubRegionSystemDataAsset\`
   and \`WorldSubRegionDataMap\`.
2. Map source-row fields to the cached record fields, especially the record ID,
   three XY pairs, nested rectangles, and priority.
3. Identify the actual table rows for the Silver Palace world and check whether
   the returned ID corresponds to the active map ID used by Lua.
4. Use a known live XYZ sample to validate the selected region and connect the
   resulting MapID to \`C_WorldData[WorldID].MapCfgID\` and \`C_MapTable\`.

## Evidence boundaries

Confirmed from the supplied decompilation:
- method registration and the thunk-to-native call;
- world filtering by \`ID / 1e9\`;
- factor \`100.0\` in integer-coordinate conversion;
- 88-byte outer and 56-byte nested cached-record strides;
- inclusive XY rectangle comparisons;
- priority and ID tie-breaking;
- no Z read in this function.

Not yet proven:
- the physical source-asset filename;
- domain units for the factor \`100.0\`;
- semantic names for every cached/source field;
- the active Silver Palace WorldID/MapID values and the final map-config join.

