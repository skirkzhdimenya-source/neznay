# Silver Palace FField/FProperty Offline Reconciliation — CP47

**Current status: COMPLETE — `CP47_STATUS=OFFLINE_RECONCILIATION_COMPLETE`.** Actual run `20261221_143050_66165` has both report and terminal log archived; the terminal records compile, self-tests, audit exit 0 and archive success. This is a reconciliation result, not FProperty layout validation.

## Purpose and roadmap position

CP47 is a bounded, offline reconciliation of the already archived CP32 canonical SDK export, the CP37 property-reference SQLite index, and the CP38 nested-FField SQLite index. It is the first action under roadmap item 2 — FField/FProperty.

It does not scan the 132,274 FFields again, open the core, attach to a process, inspect IDA, or write game memory. The purpose is to reconcile exact inputs and produce a per-FFieldClass coverage matrix plus a finite unresolved-question ledger before deciding whether any new targeted core read is warranted.

`FPropertyLayoutValidated=NO` remains mandatory. No CPF bit names, `ArrayDim`, `PropertyFlags`, or generic Unreal property-link member names are promoted by CP47.

## Pinned inputs

### CP32 canonical SDK

- Local path: `/tmp/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz`
- Bytes: `15,191,073`
- SHA-256: `a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478`
- Expected rows: 1 manifest, 40,639 `sdk_type`, 32,726 `sdk_chain`, 53 `sdk_alias`, 132,274 `sdk_field`; total 205,693.
- Git path: `archive/data/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz`

### CP37 property-reference database

- Local path: `~/SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite`
- Bytes: `998,715,392`
- SHA-256: `20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0`
- Tables: `sdk_manifest`, `sdk_type`, `sdk_field`, `sdk_property_ref`.
- Expected rows: 40,639 `sdk_type`, 132,274 `sdk_field`, 234,149 `sdk_property_ref`.
- CP37 references the exact CP32 bytes above.
- Git sidecar: `archive/data/SilverPalace_SDK_Property_References_CP37_20261221_093301.jsonl.gz`; SHA-256 `9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673`.

### CP38 nested-FField database

- Local path: `~/SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite`
- Bytes: `53,800,960`
- SHA-256: `17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd`
- Tables: `sdk_nested_manifest`, `sdk_nested_ffield`, `sdk_nested_ffield_relation`.
- Expected rows: 10,784 `sdk_nested_ffield`, 10,784 `sdk_nested_ffield_relation`.
- CP38 manifest pins CP32 SHA-256 above and CP37 sidecar SHA-256 above.

## Audit operations

1. Verify exact byte lengths and SHA-256 of all three inputs. Open CP37 and CP38 with SQLite `mode=ro` and enable `PRAGMA query_only=ON`; validate manifests and table counts.
2. Stream all CP32 rows in canonical order and compare every `sdk_type` and `sdk_field` against CP37. Compare names/classes/Owner/Next, full field metadata, and the five scalar candidate columns. Require exact full population coverage.
3. Produce the per-FFieldClass scalar candidate matrix for `+0x30`, `+0x34`, `+0x38`, `+0x40`, `+0x44`, including observed values and alignment. Frequencies are descriptive only; they do not assign CPF names.
4. Reconcile candidate pointer slots and the CP37 relation class/slot/target/export matrix. Keep the four property-link offsets neutral.
5. Reconcile every CP37 nested parent/slot/target row against CP38's materialized relation table as an exact set. Summarize nested field-class counts, Owner tag, extension read coverage, scalar candidates, and raw extension byte distributions for Bool/Byte/Enum/FieldPath classes.
6. Isolate `PropertyCollector` as its own owner and retain all 30 canonical fields. Compare owner-size candidate against the maximum field-end candidate; never drop it or merge it into ordinary bounds.
7. Compare StructProperty `+0x70` registry references against target type size candidates, exposing all differences and missing cases.
8. Emit finite unresolved questions. The report explicitly states that no core reads, IDA access, or semantic promotions occurred.

## Source and execution

- Source: `archive/source/tools/core_sdk_explorer/ffield_offline_reconciliation_cp47.py`
- Source commit: `ff4fbc000e3d70d81bc6bc837d43c061dd3f03a8`
- Git blob: `798a1c3470fc2003c85a6a2e621fcab56cfa8048`
- Source bytes: `21,471`
- Source SHA-256: `0de339def0a33f141350e4cfb63ddc333a7946135902b3f8f75410024fa1e4bf`
- Self-test: `python3 <script> --self-test`
- Audit: `python3 <script> audit --report /tmp/SilverPalace_FField_Offline_Reconciliation_CP47_<tag>.txt`

Fetch the source from the immutable commit above, verify the Git blob, run `py_compile` and the self-test, then run the audit. The Terminal wrapper must automatically archive the complete report and terminal log under `archive/reports/probes/`, verify byte-identical readback, and run repository invariants. No separate manual upload is required.

## Interpretation and current status

CP47 is an evidence reconciliation, not a layout validation. A successful result can establish coverage, consistency, special-case bounds, and identify exactly which class-specific payloads still need targeted inspection. It cannot alone justify generic C++ member names or promote the complete FProperty layout.

**Historical handoff status: PREPARED_NOT_RUN. Superseded by the actual user run below.**
