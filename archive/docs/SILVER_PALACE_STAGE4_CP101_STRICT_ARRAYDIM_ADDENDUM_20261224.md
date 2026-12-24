# Silver Palace Core SDK Explorer — Stage 4 CP101 strict ArrayDim bounds addendum

Date: 2026-12-24  
Supersedes: CP99 closure only for the strict field-bound evidence described below; the CP99 document remains an unchanged historical record.  
Decision: **STRICT_OWNER_BOUNDS_PASS_WITH_KNOWN_EXCEPTION**  
ArrayDim candidate: **SUPPORTED_NOT_PROMOTED**

## 1. Purpose and relationship to the CP99 closure

The Stage 4 metadata-readiness closure at `SILVER_PALACE_STAGE4_METADATA_READINESS_CLOSURE_CP99_20261224.md` accepted the CP91–CP99 UEnum export contract and recorded the earlier CP64 candidate-bound audit. CP101 adds the missing strict static-array dimension term to the field-bound check:

`Offset_Internal + ElementSize * ArrayDim <= PropertiesSize`

CP101 does not promote uncertain physical target-build member identities into confirmed ABI facts. The existing practical SDK export decision remains valid with these candidate labels and limitations carried forward.

## 2. Inputs and integrity

The user-run CP101 script opened all three SQLite inputs read-only and reported query-only mode, table-set and row-count checks as PASS. The inputs were not modified.

| Input | Bytes | SHA-256 |
|---|---:|---|
| CP37 Property Navigator | 998,715,392 | `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0` |
| CP38 Nested FFields | 53,800,960 | `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd` |
| CP80 FField Layout Model | 257,830,912 | `292fdf60b64be0f7998992ac9139986e00a29309974af5e9cdaad327d93cd97e` |

Raw-header reconciliation: CP37 canonical 132,274/132,274 and CP38 nested 10,784/10,784 against CP80. Overall status: PASS.

## 3. ArrayDim candidate at FField-header +0x2C

The script interprets raw FField header bytes `[0x2C,0x30)` as a signed int32 candidate. Its ABI model is an arm64 Apple Clang record-layout experiment: FField `sizeof=0x30`, `dsize=0x2C`, with the first FProperty int32 member at +0x2C.

Canonical CP37 distribution:

`{1:132195, 2:11, 3:32, 4:13, 5:2, 7:2, 8:8, 9:2, 10:2, 12:4, 20:1, 32:1, 61:1}`

There are 79 canonical rows with a non-one value. All 10,784 nested CP38 rows have value 1.

This distribution, the non-default static arrays, the ABI model, the raw-header reconciliation and the strict bounds results support +0x2C as ArrayDim. They do not constitute a target-build disassembly/member-name proof. Therefore the correct status is **SUPPORTED_NOT_PROMOTED**. The exporter must preserve this as a candidate with provenance, not present it as a fully confirmed target-build ABI member.

## 4. Strict owner bounds

Results:

- Strict evaluated field rows: 79,187 PASS.
- Strict field failures: 0.
- Insufficient strict field rows: 0.
- Additional 30 `PropertyCollector` fields: classified as `KNOWN_EXCEPTION` only after all ten fingerprint checks passed.
- Owner groups: 12,845 PASS and one exact known exception.
- 19,880 UFunction owner groups have no `PropertiesSize`; they remain out of this UClass/UStruct field-bound verdict. No parameter-buffer size was inferred.
- CP64 legacy profile recomputation matches its previously expected counts: PASS 12,845, FAIL 1, NO_SIZE 19,880.

The only owner exception is `/Script/UnLua/PropertyCollector` at `0x79136B9D0`: 30 synthetic unnamed linked FFields, candidate PropertiesSize 1, all offsets zero, positive ElementSizes and maximum candidate end 96. CP101 accepted the exception only when all checks matched: identity, PropertiesSize=1, field count=30, class histogram, anonymous-name representation, zero offsets, positive ElementSizes, max end 96, complete Next chain and typed-reference counts. This is not a blanket exemption for other owners.

### Nested-field scope

CP38 nested fields are grouped under their immediate parent FField (owner tag 0). They are not compared to the outer UClass/UStruct `PropertiesSize`; CP38 nested children all have ArrayDim candidate 1. Referenced UStruct targets use their own canonical CP37 owner groups.

### Preserved StructProperty discrepancy

`ST_WaterfallSettings_Material_Sewage` remains unchanged: referenced target `PropertiesSize=200`, target child maximum end=200, referring StructProperty `ElementSize` candidate=208. This is not normalized and is not reported as an outer-owner bounds failure.

## 5. Remaining uncertainty and export requirements

- `Offset_Internal` at +0x44 remains a candidate supported by bounds consistency, not a confirmed target-build member identity.
- `PropertiesSize` at +0x58 remains a size-like candidate, not independently proven allocation extent.
- `FPropertyLayoutValidated=NO` remains unchanged.
- UEnum +0x54, +0x58, +0x60 and target `UnderlyingType` offset/presence remain intentionally UNKNOWN.
- UFunction parameter-block bounds remain outside this gate.
- No target-build physical FProperty layout or complete UObject allocation size is claimed.

The practical exporter may use the validated field-bound arithmetic as a consistency check, but it must preserve raw values, candidate labels, provenance, the PropertyCollector exception and the unresolved physical-layout boundary. It must not silently promote +0x2C or +0x58.

## 6. Run and archival provenance

- Source: `archive/source/tools/core_sdk_explorer/stage4_arraydim_bounds_audit_cp101.py`
- Source blob: `d857544c67f5ba652da53669cfbb5ed5ed365f7a`
- Source commit used by the run: `b1595254e1766bddab0a1edc4f418921a2a7d94a`
- Terminal transcript: repository-root `j.txt`; Git blob `dd7f87beafe915dac208ba5aa64c131a20b05169`
- Full report: `archive/reports/SilverPalace_FProperty_ArrayDim_Strict_Bounds_CP101_20261224_121531.txt`
- Report size: 2,785,868 bytes
- Report SHA-256: `5e7f58df6eefaf1e8accd18c57e4493c3778fe715714defba44d4921aaf24e0c`
- Report Git blob after remote readback: `9b6175fdc724f7f1ec8ed89fba62fb1f7a270a0c`

The report text was reconstructed from the saved terminal transcript using the exact report boundaries and LF encoding; the reconstructed byte count and SHA-256 matched the report's own recorded size/hash. The uploaded GitHub file was then read back and matched the same size and SHA-256.

**GitHub archival status: VERIFIED.**  
**Local persistent mirror status: NOT VERIFIED** — the user's Mac archive cannot be inspected from this session. This addendum does not claim that `~/SilverPalace_Core_SDK_Archive/` contains the report or transcript.

## 7. Stage 4 exit

The CP99 UEnum export contract remains accepted, now supplemented by CP101 strict field-bound evidence. Stage 4 technical readiness for a practical first SDK export remains closed **with explicit limitations**. The next phase is practical SDK export from the saved CP37, CP38, CP80, CP92 and CP96 inputs; no new core scan is justified by this CP101 result.

Before implementing the exporter, re-check each actual producer/input contract and pin the output schema. Keep all candidate/unknown labels and integrity provenance in the output manifest. Do not treat this addendum as proof of target-build physical member offsets.
