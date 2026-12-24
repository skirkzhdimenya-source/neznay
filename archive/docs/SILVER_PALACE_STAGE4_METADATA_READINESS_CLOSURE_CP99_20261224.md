# Silver Palace Core SDK Explorer — Stage 4 metadata readiness closure

Date: 2026-12-24  
Decision: **TECHNICAL_READINESS_CLOSED_FOR_PRACTICAL_SDK_EXPORT_WITH_EXPLICIT_LIMITATIONS**

This closes the Stage 4 metadata-preparation gate requested for transition to practical SDK export. It does **not** claim that every target-build member offset, UObject allocation extent, or FProperty layout has been proven. It also does not close outstanding archival work.

## 1. UEnum export contract — accepted for practical export

The CP91–CP99 evidence chain established a usable UEnum member export contract.

- CP91 preserved five raw UEnum windows spanning object offsets +0x30 through +0x6F. CP98 reconciled those samples: +0x40 is the TArray header; the earlier CP91 FNameData interpretation is rejected for those samples.
- CP92 decoded 3,243 enum records. There are 3,241 non-empty arrays and two empty arrays, with 20,434 member records. The working pair stride is 16 bytes: two 32-bit FName words followed by a signed 64-bit enum value.
- Five independently retained CP91 raw windows cross-check the +0x40 TArray header and the CP92 data pointer / Num / Max values. The saved exports do not retain independent raw byte slices for every pair, so the all-row audit checks the extraction outputs and invariants; it is not a second byte-for-byte raw-memory decode of all 20,434 pairs.
- CP95 reconstructed display names using the documented FName internal-number rule: Number=0 has no suffix; Number=N>0 displays suffix N-1.
- CP96 contains the complete 3,243-row inventory and preserves all 20,434 source entries.
- CP97 confirmed lossless CP92→CP96 reconciliation and reconciled the public UEnum API contract without claiming unobserved target offsets.
- CP99 audited all 3,243 rows and all 20,434 entries: names readable; 20,434 unique display-name candidates and FName identity pairs within their enums; TArray Num matches decoded counts; all non-empty data pointers are nonzero and 8-byte aligned; int64 values and hex representations are consistent.

Relevant distributions:
- Enum classes: 3,232 Enum and 11 UserDefinedEnum.
- CppForm: 2,658 EnumClass, 258 Namespaced, 327 Regular.
- Member-name prefixes: 18,122 exact EnumName::, 2,311 unqualified, one common sentinel/bound. The exact EnumName:: prefix is not required for every valid enumerator.
- Raw values are preserved as signed int64. The observed range is -1 through 576460752303423489. There are 226 rows with non-sequential values, 31 rows with duplicate numeric values (51 duplicate occurrences), 12 negative values, and 35 values outside int32 across four rows. None are coerced to array indices or narrowed to int32.

**Export rule:** serialize member name identity (FName entry ID + Number), reconstructed display-name candidate, and the original signed int64 value. Preserve empty arrays as empty. Do not normalize values into indices or assume all members are enum-scoped.

## 2. UClass / UStruct field-bound evidence — accepted with candidate labels only

CP64 performed a read-only audit over the existing CP37/CP38 SQLite inputs. For canonical CP37 fields:
- 132,274 fields had nonnegative Offset_Internal candidates and positive ElementSize candidates.
- Using candidate end = Offset candidate + ElementSize candidate, 12,845 owner groups pass the candidate PropertiesSize bound, one owner group is the known PropertyCollector synthetic-owner exception, and 19,880 owner groups have no PropertiesSize candidate.
- 79,187 field rows are within the passing owner bounds.
- The 19,880 NO_SIZE owners are all UFUNCTION (Function, DelegateFunction, SparseDelegateFunction). They are not UClass/UStruct bound failures and no ParmsSize value was inferred or imported.
- PropertyCollector is a single /Script/UnLua/PropertyCollector USCRIPTSTRUCT owner with PropertiesSize candidate 1, 30 synthetic linked FFields, all names None, offsets zero, positive ElementSizes, and maximum candidate end 96. It remains an explicit exception, not silently filtered data.

The pinned upstream UnrealType.h source supports how Offset_Internal is used by Unreal, but does not prove that the target game's fork has identical physical member layout. Therefore:
- +0x44 remains an Offset_Internal candidate, supported by owner-bound consistency but not promoted to confirmed target-build member identity.
- PropertiesSize at +0x58 remains a size-like candidate, not an independently proven allocation extent.
- `FPropertyLayoutValidated=NO` remains unchanged.
- The 0x60-byte captured type-header read window is not a claimed complete UObject allocation size.

**Export rule:** retain raw values and candidate labels/provenance; do not emit candidate offsets or sizes as fully confirmed ABI facts. Keep PropertyCollector marked synthetic/exceptional. Keep UFunction parameter-block bounds out of this gate until separately established.

## 3. Deliberately unresolved UEnum fields

The following are intentionally left unresolved because the practical UEnum export does not require them:
- UEnum +0x54
- UEnum +0x58
- UEnum +0x60
- UEnum UnderlyingType target member offset/presence

No engine-version assumption is made. Do not fill these with guessed names, default values, or offsets.

## 4. Stage 4 exit decision and next phase

Stage 4's requested **metadata readiness** objective is closed for a practical first SDK export, with the limitations above carried into the exporter contract.

Next phase: **practical SDK export**. Start from the already saved CP37, CP38, CP80, CP92 and CP96 inputs; do not repeat core scans merely to rebuild these inventories. Before writing the exporter, record the exact input contracts and output schema. The exporter must preserve uncertainty explicitly and be read-only with respect to the source SQLite databases and archived exports.

The initial exporter should produce deterministic, reproducible output and a machine-readable manifest containing source paths/identities, row counts, unresolved candidate labels, and integrity hashes. UFunction parameter-buffer sizing and target-build physical FProperty member promotion remain separate work items, not silently folded into this export.

## 5. Archival status — not conflated with technical readiness

- CP99 report is committed to GitHub in commit `cc3f045ff85a2eaf65924f84a18e993db254d998`; report path: `archive/reports/SilverPalace_UEnum_Export_Readiness_CP99_20261224_112730.txt`; Git blob: `d6c0def0fd5a2ddb79d94cbf11da55c7f051aa31`.
- The CP99 run transcript was supplied in the conversation. A normalized Chat Receipt is added alongside this closure note; it is not mislabelled as the original raw terminal log.
- CP99 local mirror status is pending until the user runs the mirror utility and supplies its verification output.
- The pre-existing CP92 archival gap remains explicit: the original CP92 terminal log and original finalization receipt were not found. The separate recovery transcript and recovery receipt do not recreate those original files. Do not change CP92's historical status to complete.
- The local mirror root remains `~/SilverPalace_Core_SDK_Archive/`. Do not copy CP37/CP38/CP80 SQLite or the raw core into GitHub.

Thus **technical readiness for the first practical SDK export is closed; archival completion is not yet asserted**.
