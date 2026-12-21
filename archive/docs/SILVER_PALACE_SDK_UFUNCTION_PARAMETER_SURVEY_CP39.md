# Silver Palace SDK UFunction Header / Parameter Candidate Survey — CP39

## Objective

CP39 is the first targeted UFunction metadata stage after CP32's canonical SDK export and CP38's nested-FField materialization.

It surveys the 23,141 UFUNCTION records already represented in CP32 and their 53,057 direct ChildProperties fields. It compares a bounded raw object window with existing field metadata to surface candidates for:
- FunctionFlags;
- NumParms;
- ParmsSize;
- ReturnValueOffset;
- the UFunction native `Func` pointer and executable-target class.

**CP39 does not promote any UFunction member name, CPF bit name or FProperty layout member name.** The 0xE0-byte source window is a bounded read window, not a claim about the full UObject allocation size. All candidates remain raw until a later independent semantic validation.

## Pinned source and inputs

Current CP39 source:
- `archive/source/tools/core_sdk_explorer/reflection_catalog_ufunction_header_parameter_survey_cp39.py`
- immutable implementation commit after CP39 self-test correction: `ed2461b07306cdefb7b067458ac12e9cd0027b37`
- Git blob: `d602f2c9d4dc0067b30ff53117270535b4f7c079`

It imports the already validated CP15/CP14 read-only core helpers from immutable dependency commit `042a1095a7868a31bf49ca9e11f3f27646203dfc`:
- `core_address_space_probe.py`: `f073dfe9dc60ed9f03697c3d2a7985c7ab5ee147`
- `guobjectarray_discovery_probe.py`: `4bb17b8beb7ac35745a1a78aff1e6d4628077838`
- `uobject_reflection_relationship_validation_probe.py`: `8aa08cdcd167ac89b8ffc23cc0d5203cf2a1db9f`
- `ustruct_childproperties_validation_probe.py`: `2baaf1dc62175827f23c89dff91f288f6d42b409`
- `ffield_full_chain_validation_probe.py`: `a7d8212da067a503290b2f38f96cb7b2656da1ae`

Pinned data inputs:
- CP32 canonical SDK gzip: `/tmp/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz`
  - 15,191,073 bytes
  - SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`
  - embedded canonical catalog SHA-256 `3c398b17fb856e69c99fe6bbba061a317617f493e06bd2a935469952336ab06b`
- UObject registry gzip: `/tmp/SilverPalace_UObject_Registry_20261220.jsonl.gz`
  - 61,276,873 bytes
  - SHA-256 `ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672`
- Existing core: `~/sp.multikey.core`, expected size 11,733,532,672 bytes.

No CP37 or CP38 sidecar is required. CP32 already includes the canonical UFunction child fields; CP38 established the nested container children but did not change the UFunction canonical type/field identities.

## Existing evidence reused

- UFUNCTION population in CP32: 23,141.
- CP32 type rows include registry index, object class, Outer, SuperStruct, ChildProperties chain reference, raw first 0x60 header bytes, and the neutral raw qword candidate at +0x28.
- Canonical UFunction ChildProperties field rows are selected through CP32's chain and owner relationships. The CP32 alias map accounts for the shared Function/LuaFunction chains; each canonical field is counted once, not once per alias.
- The direct UFunction-owned field population expected by CP29's owner-category audit is 53,057.
- Prior CP12 UFunction +0x28 Next evidence: 20,213 targets shared the source Outer and 11 targets had a different Outer. CP39 requires these counts to reconcile before the survey proceeds. The remaining cases are reported separately.

## CP39 method

1. Reopen CP32 and build in-memory indexes for `sdk_type`, `sdk_chain`, `sdk_alias` and `sdk_field`.
2. Require exact CP32 row counts, source hashes and UFunction counts.
3. For each UFunction, verify its CP32 address/name/class/registry index against the committed UObject registry.
4. Verify its canonical type / LuaFunction alias / shared chain mapping. For canonical Functions, the exact set of CP32 FFields with Owner pointing to the function must equal the chain's field addresses.
5. Read a bounded 0xE0-byte window from the same existing core at each UFunction address.
6. Reconcile the first 0x60 bytes byte-for-byte against CP32's stored raw header prefix. Also compare the raw +0x28, +0x40 and +0x50 qwords against CP32's preserved UField::Next candidate, SuperStruct reference and validated ChildProperties reference.
7. Classify qword candidates in +0x60..+0xD8 against the main image's executable/non-executable segments, UObjects, reflected types, canonical FFields and other core file-backed regions.
8. Correlate raw UFunction bytes against each function's direct child FField count, candidate +0x30 element-size values, candidate +0x38 64-bit flag words and candidate +0x44 offsets. Candidate bit populations are reported neutrally.
9. Write an independent JSONL gzip sidecar, reopen every row and verify record counts.

The scan intentionally does not import UE-standard Function member offsets or CPF flag names as facts. It does not depend on the exact UE minor version being known.

## Output schema

CP39 emits:
- one `sdk_ufunction_header_survey_manifest`;
- 23,141 `sdk_ufunction_header_candidate` records (one per CP32 UFunction, including alias source rows with canonical relationship explicitly preserved);
- 53,057 `sdk_ufunction_child_field_candidate` records (one per canonical direct ChildProperties FField).

Expected JSONL total: 76,199 rows.

Each header record preserves the raw 0xE0-byte window, the CP32 first-0x60 prefix comparison, direct ChildProperties field count, candidate bit populations, and every aligned qword pointer slot's target classification. Each child-field record preserves field identity, class and raw +0x30/+0x38/+0x44 candidate values, without renaming them.

## Acceptance and interpretation

Required:
- CP32 and registry byte size/SHA match;
- exactly 23,141 UFunction type rows;
- CP32 aliases/chains/direct owner-field membership reconcile;
- 53,057 canonical direct UFunction child fields reconcile;
- all readable first-0x60 UFunction header prefixes match CP32;
- SuperStruct +0x40 and ChildProperties +0x50 match CP32;
- +0x28 Outer-relation counts reconcile to CP12 (20,213 SAME_OUTER / 11 DIFFERENT_OUTER);
- JSONL readback counts equal 1 + 23,141 + 53,057;
- zero header read failures for a fully COMPLETE result. If individual 0xE0 windows fail, preserve the available records with explicit read status and report PARTIAL.

The correlation ranks are exploratory, not semantic proof. A high match rate between a UFunction word and a field extent/bit count is a reason for a later targeted check, not permission to label it `ParmsSize`, `NumParms`, `ReturnValueOffset`, `CPF_Parm`, `CPF_OutParm`, `CPF_ReturnParm` or similar.

The pointer-target class `MAIN_IMAGE_EXEC` is necessary evidence for a native function pointer but is not by itself proof of the `Func` member or its dispatch role. CP39 does not inspect instructions in IDA and does not claim native/exec-thunk/Blueprint VM classification.

## First Mac execution — blocked at self-test (2026-12-21 10:11:29)

The first run verified all six source blobs, all six `py_compile` steps, CP32 and UObject registry byte sizes/SHA-256, and the existing core size. It stopped before the CP39 core survey because one synthetic self-test compared a `collections.Counter` missing key to the string `"None"`; the actual key is Python `None`.

No CP39 build started, no UFunction header reads occurred, and no dataset/report output was created. The wrapper preserved and byte-verified its sealed terminal log:
- `archive/reports/probes/SilverPalace_SDK_UFunction_Header_Survey_CP39_Terminal_20261221_101129.txt`
- Git blob `26ba4c13bb7fd87fe66fd7f31938740199ad3610`, 6,045 bytes.
The user's pasted output is separately saved as a normalized Chat Receipt:
- `archive/reports/probes/SilverPalace_SDK_UFunction_Header_Survey_CP39_Chat_Receipt_20261221_101129.txt`
- Git blob `8c1d75f9f67bd22f3003be3851de6a39653600a2`, 6,771 bytes.

Corrected the self-test to inspect `statuses[None]`. This changes only the test expectation; no survey algorithm or semantic interpretation changed. Corrected source commit/blob are listed above. The corrected source still requires Mac-side `py_compile` and self-test execution before any core read. CP39 remains **PREPARED_NOT_RUN** with respect to the actual UFunction survey.

## Safety and status

CP39 uses only the existing `~/sp.multikey.core` by read-only mmap and the pinned CP32 / registry inputs. It does not create a new core, attach to the game, read live memory, write game memory, mutate IDA or modify CP32.

It deliberately reports:
- `UFunctionMemberNamesPromoted=NO`
- `CPFBitNamesPromoted=NO`
- `FunctionFlagsValidated=NO`
- `ParmsSizeValidated=NO`
- `NumParmsValidated=NO`
- `ReturnValueOffsetValidated=NO`
- `NativeFuncClassificationValidated=NO`
- `FPropertyLayoutValidated=NO`

**Current status: PREPARED_NOT_RUN.** The user's Mac-side immutable source/dependency blob checks, `py_compile`, self-tests, targeted core read, JSONL readback and automatic report/data/terminal archival have not yet been executed. No runtime result is claimed.

## Next stage after CP39

Use CP39's actual correlation results to identify at most a small set of header offsets and property flag bits that have broad, independent support. Then validate those candidates against:
- representative UFunctions with no params, ordinary params, out params and a return field;
- direct child FField order and candidate offset/size extents;
- function-specific header words and qword targets;
- native-use/registration evidence where needed.

Only after independent confirmation should a subsequent stage assign member names, decode parameter direction and return semantics, and classify native `Func` dispatch. Any IDA name/comment changes are separate, incremental operations under the IDA rules; CP39 itself is not an IDA probe.
