# Silver Palace OptionalProperty value-child semantic audit — CP62

Status: **PREPARED_NOT_RUN**. CP62 is a bounded continuation of roadmap item 2 (FField/FProperty). The source and runner are committed and read back from `main`; no macOS compile, self-test or CP37/CP38 audit result is claimed yet. `FPropertyLayoutValidated=NO` remains.

## Purpose

Audit all 35 canonical `OptionalProperty` fields and their corresponding CP38 nested child FFields. The captured CP37 metadata already records a non-null `+0x70` nested-field candidate for all 35 rows, and CP53 validated the corresponding nested relation/Owner graph. CP62 independently rechecks those row-level identities and compares the saved parent/child ElementSize candidates.

The member-name question is narrow: whether the captured-build `OptionalProperty +0x70` child corresponds to `FOptionalPropertyLayout::ValueProperty`.

## Pinned upstream evidence

Repository: `UnrealEngine/UnrealEngine`, commit `57158df66100894d30bfab1ef1050c8ca62b4707`.

Header: `Engine/Source/Runtime/CoreUObject/Public/UObject/PropertyOptional.h`, blob `72736c4bd37b629105cf2d37f21179680141d0d4`.

Relevant declarations:
- `FOptionalPropertyLayout::ValueProperty` is an `FProperty*` data member (line 149).
- `GetValueProperty()` returns that pointer (lines 20–23).
- `FOptionalProperty` inherits both `FProperty` and `FOptionalPropertyLayout` (line 185).
- Its constructor initializes the layout base with an `FProperty*` (lines 195–201).

This is source evidence for the member name/type. It does **not** by itself assign a captured offset. The captured `+0x70` mapping remains a candidate until all CP37/CP38 rows match the exact raw pointer, nested relation, child identity and Owner tag/parent.

## Exact data scope and gates

Inputs are the existing local SQLite databases only:

| Input | Default path | Bytes | SHA-256 |
|---|---|---:|---|
| CP37 Property Navigator | `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite` | 998,715,392 | `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0` |
| CP38 Nested FFields | `~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite` | 53,800,960 | `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd` |

Before querying, CP62 checks both file sizes and hashes, both manifest schemas/provenance values and all table counts. Both SQLite handles are opened with `mode=ro` and `PRAGMA query_only=ON`.

For the 35 OptionalProperty rows CP62 checks:
1. Exactly 35 distinct canonical CP37 parents and 35 `+0x70` CP38 nested relations.
2. The saved CP37 candidate pointer equals the relation child address exactly.
3. The nested child row exists in CP38, with matching address, field class and field name.
4. The child Owner parent points back to the exact CP37 parent and `owner_tag=0`; saved child metadata agrees.
5. The relation has the expected validated status and its name-rule match is true.
6. The saved CP37 candidate-target descriptor marks the same slot `FILE_BACKED` with role `NESTED_FFIELD_REFERENCE_CANDIDATE`.
7. The child field class exists in the canonical CP37 FFieldClass population; parent Owner resolves in the CP37 SDK type index.
8. The parent `+0x34` and `+0x40` zero populations remain 35/35 each, as previously observed in CP58. No member names are inferred from those zero values.

The report includes the child class/name distributions, parent and child `+0x30` ElementSize candidate histograms, parent-child size comparisons, the parent's raw `+0x38` and `+0x44` candidate distributions, and a per-row JSONL table.

## Interpretation boundary

- If all 35 rows pass, this is strong captured-build evidence that `OptionalProperty +0x70` is the `FOptionalPropertyLayout::ValueProperty` link.
- The ElementSize comparison is correlation only. CP62 does not assert the `FOptionalPropertyLayout::CalcSize()` formula: the required child's `GetMinAlignment` and intrusive-unset-state flag are not represented in these CP37/CP38 schemas.
- `+0x34` and `+0x40` remain semantically unnamed despite their zero values. `+0x38` remains a raw flags mask and `+0x44` a raw Offset_Internal candidate. No flags are modified.
- CP62 does not use `~/sp.multikey.core`, a live process, IDA or game memory; neither database is modified.

## Immutable CP62 artifacts

Source:
- `archive/source/tools/core_sdk_explorer/optionalproperty_value_child_semantic_audit_cp62.py`
- Commit: `268a062b1be924f176a1ff430a6d79d9a4db6ae7`
- Git blob: `40a313f640c8a1ba94a3c8bb3a2cb3a4af9639ac`

Runner:
- `archive/source/tools/core_sdk_explorer/optionalproperty_value_child_semantic_audit_cp62_runner.py`
- Commit: `a9bb8d0e780b1e33b9317965850859ba5d7c5081`
- Git blob: `1202e636ed40ef1f9fa2dad0f90f823ab431815b`

The runner pins the immutable source commit/blob, runs `py_compile`, requires the explicit `CP62_SELF_TEST_CASES=20` marker, then checks CP37/CP38 identity and executes the audit. It automatically archives the report, terminal log and finalization receipt under `archive/reports/probes/`, verifies Git blob and byte-for-byte readback, and checks root layout, unchanged `j.txt` and a non-truncated recursive tree.

## Exact run command

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/a9bb8d0e780b1e33b9317965850859ba5d7c5081/archive/source/tools/core_sdk_explorer/optionalproperty_value_child_semantic_audit_cp62_runner.py -o /tmp/sp_cp62_runner.py && python3 /tmp/sp_cp62_runner.py
```

## Current gate

**PREPARED_NOT_RUN.** The exact macOS runner must first report `py_compile=PASS` and 20/20 self-tests. After execution, inspect every OptionalProperty parent/child row and any failures before promoting the member mapping. Even a clean CP62 result closes only this one subclass payload relation: `FPropertyLayoutValidated=NO`, roadmap item 2 remains OPEN, and UFunction/item 3 plus IDA association remain blocked.
