# Silver Palace FField/FProperty Targeted Payload Reconciliation — CP48

**Current status: COMPLETE — `CP48_STATUS=OFFLINE_TARGETED_RECONCILIATION_COMPLETE` (run `20261221_144402_70664`).** Report and matching terminal log are preserved.

## Purpose and roadmap position

CP48 is the next bounded action under roadmap item 2 — FField/FProperty. It follows CP47's completed reconciliation and targets only three evidence sets:
1. the 20,576 canonical BoolProperty rows and the 96 nested BoolProperty samples, comparing the raw qword/bytes at +0x70..+0x77;
2. the exact PropertyCollector owner metadata and its 30 canonical FFields plus their typed reference rows;
3. all 30,440 StructProperty +0x70 targets, checking whether ElementSize equals target PropertiesSize or its 8-byte round-up.

It consumes the existing CP37 and CP38 SQLite indexes in read-only mode. It does not open or mmap the core, attach to a process, inspect IDA, or write game memory. It does not promote CPF bit names, BoolProperty member names, or generic Unreal property member names.

## Pinned inputs

### CP37 property-reference database
- Local path: `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite`
- Bytes: 998,715,392
- SHA-256: `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`
- Manifest: schema `silver-palace-core-sdk-property-refs/1`; source CP32 SHA-256 `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`; expected 40,639 sdk_type / 132,274 sdk_field / 234,149 sdk_property_ref.

### CP38 nested-FField database
- Local path: `~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite`
- Bytes: 53,800,960
- SHA-256: `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`
- Manifest: schema `silver-palace-core-sdk-nested-ffield/1`; same CP32 SHA-256 as above; CP37 sidecar SHA-256 `9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673`; expected 10,784 sdk_nested_ffield / 10,784 sdk_nested_ffield_relation.

Both database files are SHA-256 checked, opened using SQLite `mode=ro`, and set to `PRAGMA query_only=ON`.

## Audit outputs

### BoolProperty raw payload comparison
- Enumerates all 20,576 canonical BoolProperty rows from CP37.
- Reads the raw candidate qword at +0x70 from preserved CP32 source metadata; prints qword frequencies, exact low/high byte distributions, target-status evidence, and representative field samples.
- Reads all 96 nested BoolProperty raw extension windows from CP38 and decodes the same +0x70..+0x77 bytes.
- Compares exact qword populations and byte distributions. Any resemblance to FieldSize/ByteOffset/ByteMask/FieldMask remains a hypothesis, not a promoted name.

### PropertyCollector
- Requires one exact `PropertyCollector` type at address `0x79136B9D0`.
- Prints object class, source category, SuperStruct, PropertiesSize candidate, full saved type metadata, all 30 canonical FField rows, and all typed property-reference rows owned by those fields.
- No field is dropped or normalized.

### StructProperty size relation
- Rechecks all 30,440 same-slot +0x70 StructProperty registry references.
- Compares the FField +0x30 ElementSize candidate with the target type PropertiesSize candidate.
- Computes whether each difference is exactly the round-up to an 8-byte boundary; prints every non-equal or missing row and the target type class/category.
- This is a measured relation test, not permission to promote member names or assume the same rule for unrelated FField classes.

## Immutable source and one-command runner

- Audit source: `archive/source/tools/core_sdk_explorer/ffield_payload_exception_reconciliation_cp48.py`
- Source commit: `92e9cb292e453724ccab1134367f0fb553078082`
- Source Git blob: `19787a4acd3200fabcd708fe2e73e3395985d6b7`
- Runner: `archive/source/tools/core_sdk_explorer/ffield_payload_exception_reconciliation_cp48_runner.py`
- Runner commit: `e554041e25766de0006f68323f724d8a3ac0626b`

Run this single line in macOS Terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/skirkzhdimenya-source/neznay/e554041e25766de0006f68323f724d8a3ac0626b/archive/source/tools/core_sdk_explorer/ffield_payload_exception_reconciliation_cp48_runner.py -o /tmp/sp_cp48_runner.py && python3 /tmp/sp_cp48_runner.py
```

The runner verifies the immutable source Git blob, executes `py_compile`, the source self-tests, and the audit. It archives the report and terminal log into `archive/reports/probes/`, verifies Git blob identity and byte-identical readback, and checks root layout plus a complete recursive Git tree.

At CP48 preparation time, the current user-supplied `j.txt` blob is `764560bad2fc698e137162ce0f6295f567d1f178`; the runner uses this as a preserve-only baseline and never writes or restores `j.txt`.

## Current status

**Historical handoff status: PREPARED_NOT_RUN. Superseded by the actual user run below.** The archived report and matching terminal log for run `20261221_144402_70664` both record `CP48_STATUS=OFFLINE_TARGETED_RECONCILIATION_COMPLETE`, audit exit 0 and archive success. `FPropertyLayoutValidated=NO`; roadmap item 2 remains open.
