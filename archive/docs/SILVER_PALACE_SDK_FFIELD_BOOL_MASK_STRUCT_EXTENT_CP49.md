# Silver Palace FField/FProperty Bool mask and struct extent audit — CP49

**Current status: AUDIT RESULT COMPLETE; TERMINAL-ARCHIVE GAP.** The report for run `20261221_150744_79229` is archived and records `CP49_STATUS=OFFLINE_TARGETED_AUDIT_COMPLETE`. A matching successful-run terminal log/finalization receipt was not found. Do not label the full runner handoff as completely archived until that missing evidence is recovered or explicitly recorded as unavailable. `FPropertyLayoutValidated=NO` remains.

## Roadmap position

CP49 is a bounded offline audit under roadmap item 2 — FField/FProperty. It follows the completed CP48 reconciliation. Its purpose is to test BoolProperty raw payloads against exact owner/offset grouping and to inspect the child-field extents of the StructProperty target types that failed exact size equality.

It uses only the existing CP37 and CP38 SQLite indexes. It does not open or mmap the core, attach to a process, inspect IDA, or write game memory. It does not promote member names or CPF bits.

## Inputs

CP37:
- `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite`
- 998,715,392 bytes
- SHA-256 `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`

CP38:
- `~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite`
- 53,800,960 bytes
- SHA-256 `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`

Both inputs are checked by size, SHA-256 and manifest/table counts. They are opened in SQLite read-only mode with `PRAGMA query_only=ON`.

## Audit scope

### BoolProperty owner/offset grouping
- Read all 20,576 canonical BoolProperty rows.
- Decode +0x70..+0x77 as a little-endian qword and summarize the four descriptor bytes.
- Group fields by exact `owner_type_ref` and `offset_internal_candidate`.
- Report repeated masks, overlapping bit masks, pairwise-disjoint groups, missing owner/offset rows, and representative groups.
- Compare all 96 nested BoolProperty raw extension samples against the same descriptor shape.
- Any FieldSize / ByteOffset / ByteMask / FieldMask interpretation remains a hypothesis. No generic member name or CPF bit is promoted.

### StructProperty target child extents
- Find each unique target type referenced by a StructProperty +0x70 row whose ElementSize differs from target PropertiesSize.
- Enumerate the target type's own canonical child fields and calculate the maximum candidate `Offset_Internal + ElementSize`.
- Report target PropertiesSize, rounded size, child-field class counts, missing extent candidates, maximum child end, and all parent StructProperty ElementSize values.
- Keep the 15 CP48 size exceptions visible; do not silently classify them as alignment.

PropertyCollector remains an explicit unresolved exception from CP48; CP49 does not drop or normalize its 30 fields.

## Immutable source and runner

- Source: `archive/source/tools/core_sdk_explorer/ffield_bool_mask_struct_extent_cp49.py`
- Source commit: `eb636c4373003525bc248a65016ef6b368c33283`
- Source Git blob: `5df2188efcfeea6bef1bf86aa36f1d09b7e47d45`
- Runner: `archive/source/tools/core_sdk_explorer/ffield_bool_mask_struct_extent_cp49_runner.py`
- Runner commit: `be0c8d75dc9a384e55b5ad25a2cc0b67396dd12a`
- Runner Git blob: `405b286e09ca710d380f53e4bcc3a32a59554016`

Run this single line in macOS Terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/be0c8d75dc9a384e55b5ad25a2cc0b67396dd12a/archive/source/tools/core_sdk_explorer/ffield_bool_mask_struct_extent_cp49_runner.py -o /tmp/sp_cp49_runner.py && python3 /tmp/sp_cp49_runner.py
```

The runner verifies its pinned source blob, executes `py_compile`, seven self-tests and the offline audit, then archives the full report and terminal log into `archive/reports/probes/` with Git blob and byte-identical readback checks. It also checks the root layout, unchanged current `j.txt` blob `764560bad2fc698e137162ce0f6295f567d1f178`, and a non-truncated recursive tree.

## Correction after first CP49 attempt

The first CP49 run (`20261221_145920_76211`) passed `py_compile` and 6 self-tests but the audit stopped before processing any data because `descriptor_valid()` required an 8-byte input while its canonical-combination caller correctly passed the four descriptor bytes. This was an implementation contract mismatch, not a SQLite/input failure. The runner preserved the terminal log in `archive/reports/probes/SilverPalace_FField_Bool_Mask_Struct_Extent_CP49_Terminal_20261221_145920_76211.txt`; no report was produced and the runner correctly returned `GITHUB_ARCHIVE_STATUS=FAILED` even though the terminal log itself was archived successfully.

The source was corrected to accept a minimum of four bytes and inspect only the first four descriptor bytes. A four-byte input self-test was added, bringing the count to seven. The runner is now pinned to the corrected source. The corrected audit has not yet been run.

## Current status

**Historical handoff status: CORRECTED_PREPARED_NOT_RUN. Superseded by the successful report below.** The corresponding successful-run terminal log is not present under tag `20261221_150744_79229`; the terminal log in this directory belongs to the earlier failed run `20261221_145920_76211`.
