# Silver Palace FProperty EPropertyFlags mask reconciliation — CP59

Status: EXECUTED_WITH_REFERENCEPARM_CONTRACT_ANOMALY. The full bit-mask cross-check passed, but the parameter implication gate reported rows with CPF_ReferenceParm missing CPF_Parm and/or CPF_OutParm. This is a bounded continuation of roadmap item 2 (FField/FProperty). The user's UE 5.4/5.5 estimate is the working reference, not a proven build version.

## Purpose

Audit every saved +0x38 64-bit candidate from the complete CP37 canonical and CP38 nested FField populations against the EPropertyFlags one-hot enum in a pinned ObjectMacros.h source snapshot.

CP58 already re-read the exact 0x18-byte scalar window from the existing core for all 143,058 known fields and matched all five saved scalar slots. CP59 therefore does not re-open, map, or read the core; it consumes only the verified CP37/CP38 SQLite metadata.

## Pinned inputs

| Input | Default local path | Bytes | SHA-256 |
|---|---|---:|---|
| CP37 Property Navigator | ~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite | 998,715,392 | 20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0 |
| CP38 Nested FFields | ~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite | 53,800,960 | 17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd |
| Unreal reference header | UnrealEngine/UnrealEngine at commit 57158df66100894d30bfab1ef1050c8ca62b4707 | downloaded by runner | Git blob 4356a27f915d034143c55e2be691a0823c7ffdb5 |

CP37 must reconcile to 40,639 types, 132,274 canonical fields and 234,149 typed references. CP38 must reconcile to 10,784 nested FFields and 10,784 nested relations. Both SQLite files are opened read-only with query_only=ON and integrity checks.

## Checks performed by CP59

1. Parse the enum EPropertyFlags : uint64 block directly from the pinned ObjectMacros.h. Every nonzero value must be one-hot, every bit position unique, and CPF_None must equal zero.
2. Load all 132,274 canonical and 10,784 nested field rows. Decode the saved +0x38 candidate as unsigned 64-bit and compare the CP37 metadata value to its stored flags column where both exist.
3. Reconcile all 64 bit frequencies to the exact frequency vector established by CP58's direct reads from the existing core. This detects drift in the saved database values as well as a different extraction interpretation.
4. Calculate the complete pinned-header mask and the UE5.4/5.5 working-profile mask (bits 0–60). Any set bit without a name in the pinned header, or any bit above the UE5.5 profile ceiling, is reported and fails the audit.
5. Check the NativeAccessSpecifierPublic/Protected/Private group for mutual exclusion.
6. Check known parameter implications: CPF_OutParm and CPF_ReturnParm imply CPF_Parm; CPF_ReferenceParm implies CPF_Parm|CPF_OutParm.
7. Produce per-bit totals and per-FieldClass distributions, plus per-class raw-mask histograms and CPF_TObjectPtr class breakdown.

The runner compiles the source and executes 25 self-test cases before touching the local databases. Audit failures still produce a report and cause the runner to archive the evidence with a nonzero probe status.

## Version and interpretation boundaries

The user-provided 5.4/5.5 estimate is only an approximate reference. The bit-introduction hints are taken from a public UE5 flag-version reference, not used as proof of the shipped minor version:

- bit 56: CPF_TObjectPtr, shown as UE5.4+.
- bits 57–58: experimental override flags, shown as UE5.4+.
- bits 59–60: experimental never-overridden / self-reference flags, shown as UE5.5+.
- bit 61: CPF_ForcePostConstructLink, shown as UE5.8+ and outside the CP59 profile.

Pinned source header: https://github.com/UnrealEngine/UnrealEngine/blob/57158df66100894d30bfab1ef1050c8ca62b4707/Engine/Source/Runtime/CoreUObject/Public/UObject/ObjectMacros.h

Version-hint reference: https://github.com/as0ler/skills/blob/892eaf10e2511a3b9409b3628d333dd3ee6d84f5/unreal5/references/flags.md

Epic's UE5.5 FProperty API documents PropertyFlags as EPropertyFlags and separately lists ElementSize: https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/UObject/FProperty?application_version=5.5

The pinned header snapshot contains some additional flag names whose exact introduction version is not asserted here. CP59 uses the header for names and one-hot bit positions, and uses the 5.4/5.5 ceiling only as the approximate compatibility profile. It does not claim the shipped game fork is identical to this source snapshot.

A successful CP59 supports interpreting +0x38 as an EPropertyFlags-compatible 64-bit mask. It does not close the remaining subclass payload gates, does not set FPropertyLayoutValidated=YES, and does not authorize UFunction/item 3 or IDA association.

## Corrections after the first preflight attempt

The first user invocation (tag `20261222_051251_51018`) stopped before the database audit because two negative-test enum fixtures put multiple enumerators on one line, while the parser deliberately consumes one enumerator per line. Reviewing the complete path then exposed two additional pre-run defects: the self-test sample lacked `CPF_ReturnParm` and `CPF_ReferenceParm`, and the row inspector did not receive the parsed `name_to_value` mapping. All three are corrected in the immutable source below. A synthetic row-inspector integration case was added; the self-test suite is now 25 cases. The original failed report, terminal log and finalization receipt remain archived; no SQLite audit was reached.

## Immutable source and runner

- Source: archive/source/tools/core_sdk_explorer/fproperty_flags_mask_reconciliation_cp59.py
  - Commit: d28be40b8686f6be906a8241c247431e536afdd8
  - Git blob: d3ddfe7dbcc8a0811ac642bcc143c89c00a811fc
- Runner: archive/source/tools/core_sdk_explorer/fproperty_flags_mask_reconciliation_cp59_runner.py
  - Commit: 01757c2e1dc212d59e2205fed8c48199fe27c8c0
  - Git blob: 09f121d049405e8e9f2d23cf3d2ce7304268a357

The runner pins both the CP59 source blob and the external ObjectMacros.h blob. It uses the user's current j.txt blob 14e89f27bdb478bc3e0357b42366823d5b2cc785 as the repository invariant; it will not restore the older CP58-time j.txt version. Report, terminal log and finalization receipt are automatically archived under archive/reports/probes/, with byte-for-byte Git readback checks.

## Exact macOS Terminal command

This runner has already been executed by the user; do not ask for a repeat CP59 run. The exact immutable command used was:

    curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/01757c2e1dc212d59e2205fed8c48199fe27c8c0/archive/source/tools/core_sdk_explorer/fproperty_flags_mask_reconciliation_cp59_runner.py -o /tmp/sp_cp59_runner.py && python3 /tmp/sp_cp59_runner.py

## Actual user run — 2026-12-22

Run tag: `20261222_052405_55097`.

- `py_compile=PASS`; `25/25` self-tests PASS.
- CP37/CP38 identity, size, SHA-256, schema, manifest and row counts passed. All 143,058 canonical+nested FFields were audited read-only; `CORE_READS=0`.
- Full bit-frequency vector matches CP58 exactly: 64/64 counts, 0 mismatches.
- Header mask: 0 unknown set bits; UE5.4/5.5 profile: 0 bits outside bit60 ceiling; NativeAccessSpecifier conflicts=0.
- `CPF_TObjectPtr` bit56 count=6,709; highest used bit=56.
- `CPF_ReferenceParm` bit27 appears in 4,828 rows. The pinned header comment says its companion `CPF_Parm` and `CPF_OutParm` flags should also be set. CP59 shows at least 100 rows that lack the companions, but `PARAMETER_FLAG_IMPLICATION_FAILURES=100` is capped by the report sample array and is not the exact total. This must remain an unresolved consistency anomaly, not be suppressed to force PASS.
- CP59 aggregate failure count=1 (the parameter implication gate); `CP59_CONSISTENCY_STATUS=FAIL`; runner exit=1. This was a completed data audit with an invariant failure, not a crash.
- Source/header/mask agreement supports +0x38 as EPropertyFlags-compatible; it does not prove the shipped fork is identical to the pinned source header.

Archived readback-verified evidence:
- Report `archive/reports/probes/SilverPalace_FProperty_Flags_Mask_CP59_20261222_052405_55097.txt`, blob `85de2e3a7d30bfc7416e4ee255f25b9608332e4a`, SHA-256 `a1c68894dc7e3b6b56de3966c378297dee2fa239bd719fbd4c3521d4da2d5665`.
- Terminal `archive/reports/probes/SilverPalace_FProperty_Flags_Mask_CP59_Terminal_20261222_052405_55097.txt`, blob `65b59fd1ce41463197746f9fe334c49593e39ba6`, SHA-256 `6b45497e96045097d9ddd6b6c94c429dd82056d6e6dbf140ec14d461c090c8af`.
- Receipt `archive/reports/probes/SilverPalace_FProperty_Flags_Mask_CP59_Finalization_20261222_052405_55097.txt`, blob `1d9c917be9749d2783caf4924804f4c13f385b4e`, SHA-256 `c33384d79e51da935f079f5db53508a30112c3fee40d1b83b082ba455f955711`.
- Runner confirmed root exactly `archive/` + `j.txt`; j.txt blob `14e89f27bdb478bc3e0357b42366823d5b2cc785` unchanged; recursive tree not truncated.

## Next diagnostic — CP60, not a CP59 rerun

Use CP37's `owner_type_ref` joined to `sdk_type.name/object_class/source_category`, plus CP38 nested parent relations, to report exact counts for every `CPF_ReferenceParm` + `CPF_Parm` + `CPF_OutParm` combination and classify each flagged row by canonical/nested kind, owner class/name, field class and parent context. Do not remove the documented invariant. Correct CP59's capped failure count only if changing/re-running that audit becomes necessary; CP60 should independently compute exact populations.

`FPropertyLayoutValidated=NO`; roadmap item 2 remains OPEN; UFunction/item 3 and IDA association remain blocked.
