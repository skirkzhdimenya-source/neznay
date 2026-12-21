# Silver Palace MapProperty sparse-layout tail validation — CP55

Status: **PREPARED_NOT_RUN**. This is a finite direct read under roadmap item 2 (FField/FProperty). It uses the existing core read-only and exactly 1,690 already-known MapProperty source addresses. It is not a general scan.

## Purpose

CP54 established a high-confidence captured-build mapping for the first four dwords of FScriptMapLayout:
- MapProperty +0x80.low: ValueOffset candidate
- MapProperty +0x84: SetLayout.HashNextIdOffset candidate
- MapProperty +0x88.low: SetLayout.HashIndexOffset candidate
- MapProperty +0x8C: SetLayout.Size candidate

The remaining embedded FScriptSetLayout tail is expected to contain FScriptSparseArrayLayout:
- MapProperty +0x90.low: SparseArrayLayout.Alignment
- MapProperty +0x94: SparseArrayLayout.Size

CP55 reads one qword at +0x90 for every MapProperty parent and validates it against the exact CP54 row. The goal is to confirm that the Size duplicated in SparseArrayLayout equals SetLayout.Size and to use the directly observed Alignment to verify both HashNextIdOffset and SetLayout.Size formulas.

## Inputs and exact scope

1. Existing core: `~/sp.multikey.core`, expected size 11,733,532,672 bytes. Opened with `os.open(O_RDONLY)` and `mmap.ACCESS_READ`.
2. Immutable CP54 report: `archive/reports/probes/SilverPalace_Map_Set_Payload_CP54_20261221_181508_47519.txt`.
   - Commit: `73013fa7abd3dce17ce16b70e263ee8331c4274b`
   - Bytes: 1,771,171
   - SHA-256: `df7c2f1ec8ffff2dd69192a89d05239936913a3b69e02b9e650e5b846a990875`
   - Git blob: `17286f0d8a243b62e4e3c48230851b737d6b71f8`
3. Source list is taken only from the report's 1,690 MapProperty JSONL rows. CP55 does not enumerate unknown addresses or read CP37/CP38 databases.

For each exact MapProperty source address it reads exactly one qword at `source + 0x90`: 1,690 reads, 13,520 bytes requested. The source addresses are taken from the immutable CP54 report and checked for uniqueness and exact count.

## Validation formulas

Let:
- `A` = CP54 MapProperty +0x80.low (ValueOffset candidate)
- `B` = CP54 +0x80.high (HashNextIdOffset candidate)
- `C` = CP54 +0x88.low (HashIndexOffset candidate)
- `D` = CP54 +0x88.high (SetLayout.Size candidate)
- `V` = CP54 nested ValueProp child +0x30 ElementSize candidate
- `Alignment` = CP55 +0x90.low
- `SparseArraySize` = CP55 +0x90.high

The audit checks every row:
1. Alignment is a power of two and at least 4.
2. `B == Align(A + V, Alignment)`.
3. `C == B + 4`.
4. `D == Align(B + 8, Alignment)`.
5. `SparseArraySize == D`.

Every row and every failed check is preserved. A numeric match is not promoted if its required source read or relation identity is missing. The report retains source mapping status, exact read status, raw qword, both dwords, arithmetic inputs, expected values, and row-level pass/fail.

## Reader and safety boundary

- Reuse the audited Mach-O core address-space reader at immutable commit `042a1095a7868a31bf49ca9e11f3f27646203dfc`, file `core_address_space_probe.py`, Git blob `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`.
- Core is mmap'ed read-only; each source read is exactly 8 bytes at one pre-existing CP54 address plus 0x90.
- No full core scan, no new capture, no live-process attach/read, no IDA, no game-memory write and no modification of the core or source databases.
- CP55 does not infer a new member name from a lone qword; it tests the documented structure sequence and row-complete arithmetic.

Epic API references:
- FMapProperty: KeyProp, ValueProp, MapLayout — https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/FMapProperty
- FScriptMapLayout: ValueOffset and SetLayout — https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Core/FScriptMapLayout
- FScriptSetLayout: HashIndexOffset, HashNextIdOffset, Size and SparseArrayLayout — https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Core/FScriptSetLayout
- FScriptSparseArrayLayout: Alignment and Size — https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Core/FScriptSparseArrayLayout

## Immutable source and runner

- CP55 audit source commit: `c1c1af8f5841e416e6957342ef2abdb699bf43fe`
- CP55 audit source Git blob: `a759212973ce1d3319d321fe59798f5c382a82ce`
- Runner commit: `5569492add9fab014d844f137b22ad995ba9b06f`
- Runner Git blob: `d6e0f527b50065e2379fa84a837cfb80dc3be2d4`
- Core reader helper commit/blob: `042a1095a7868a31bf49ca9e11f3f27646203dfc` / `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`

The runner fetches all three immutable inputs (audit source, helper and CP54 report), checks exact Git blob IDs and the CP54 report SHA-256/byte size, compiles both Python modules, runs 10 self-tests, executes the finite core read, then automatically archives report, terminal log and finalization receipt under `archive/reports/probes/` with byte-for-byte GitHub readback verification. It also checks root layout, unchanged j.txt and non-truncated recursive tree.

## Run

Use this immutable command in macOS Terminal:

    curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/5569492add9fab014d844f137b22ad995ba9b06f/archive/source/tools/core_sdk_explorer/map_sparse_layout_tail_validation_cp55_runner.py -o /tmp/sp_cp55_runner.py && python3 /tmp/sp_cp55_runner.py

**Prepared only.** No CP55 core read has been performed yet. `FPropertyLayoutValidated=NO`; item 2 remains open; UFunction/item 3 is blocked.
