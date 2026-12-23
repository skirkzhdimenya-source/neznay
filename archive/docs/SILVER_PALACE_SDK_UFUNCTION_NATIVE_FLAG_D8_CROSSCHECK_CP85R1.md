# UFunction +0xB0 bit 0x400 vs +0xD8 executable target — CP85R1

## Question

Test across the already saved UFunction population whether rows with raw header U32 `+0xB0` bit `0x400` also have an executable main-image target at raw qword `+0xD8`.

This is a candidate correlation check only. CP39 and CP41 explicitly preserved `+0xB0` as raw header data and did not validate `FunctionFlags`; therefore the report calls it `+0xB0 bit-0x400 candidate`, not a proven `FUNC_Native` population.

## Existing evidence reused

- CP39 sidecar: `archive/data/SilverPalace_SDK_UFunction_Header_Survey_CP39_20261221_103305.jsonl.gz`
- Bytes: 3,129,643
- SHA-256: `bb2348f0571d318fcea8a740965bd8e207fe670b4b29a5dae1a9e1deee061987`
- Git blob: `f0c7e3624f91a6c9765b9d6f9ce0908acbe33ce5`
- Producer commit: `ed2461b07306cdefb7b067458ac12e9cd0027b37`; producer blob `d602f2c9d4dc0067b30ff53117270535b4f7c079`.
- CP39 manifest contract: schema `silver-palace-core-sdk-ufunction-header-survey/1`; 1 manifest, 23,141 `sdk_ufunction_header_candidate` records, 53,057 `sdk_ufunction_child_field_candidate` records.
- Every UFunction header row stores `raw_header_0xE0_hex` (224 bytes), `canonical_type_ref`, and `qword_pointer_slot_candidates`. The latter contains the `+0xD8` raw value plus the producer's target classification.
- CP39 producer classifies `MAIN_IMAGE_EXEC:...` by testing the target against embedded main-image `LC_SEGMENT_64` ranges whose `initprot` has the execute bit (`0x4`).
- CP39 report already records 23,136 `+0xD8 MAIN_IMAGE_EXEC:__TEXT` rows and five NULL rows. This aggregate is not the requested cross-tab.

The CP84R1 raw-header checks independently confirmed that the five `Default__...` exceptions have UObject `ObjectFlags & 0x10` (`RF_ClassDefaultObject`). The primary callable-object table therefore excludes those five CDOs, while the report also prints the unfiltered population.

## Exact computation

The source reads only the existing compressed CP39 JSONL sidecar under the persistent local mirror:

`~/SilverPalace_Core_SDK_Archive/archive/data/SilverPalace_SDK_UFunction_Header_Survey_CP39_20261221_103305.jsonl.gz`

For each of 23,141 header rows it:

1. Verifies the exact compressed byte size, SHA-256 and Git blob SHA-1.
2. Verifies the manifest schema/counts, 23,141 header rows, 53,057 child rows, 23,088 canonical records and 53 aliases.
3. Reads little-endian U32 at `+0xB0`; tests bit `0x400` without assigning a semantic name.
4. Reads little-endian U64 at `+0xD8`; checks it byte-for-byte against the CP39 `+0xD8` qword candidate and uses the saved `target_classification`.
5. Reads UObject `ObjectFlags` at `+0x08` and separates the five CP84R1-confirmed CDO rows from canonical non-CDO rows.
6. Emits cross-tabs for all rows, canonical rows, and canonical non-CDO rows. It reports both the `+0x400`-set and `+0x400`-clear groups so it is visible whether executable `+0xD8` targets are exclusive to the candidate Native bit or common to all UFunctions.
7. Re-hashes the compressed input after processing to confirm it was not modified.

No new core read, SQLite access, IDA access, process attach, live-memory read, game write, GitHub Actions run or source dataset rewrite is involved.

## Interpretation rules

- If every canonical non-CDO row with `(+0xB0 & 0x400) != 0` has `MAIN_IMAGE_EXEC` at `+0xD8`, the result is consistent with the user's proposed Native-bit relationship, but does not independently prove `+0xB0=FunctionFlags` or `0x400=FUNC_Native`.
- If the `+0x400`-clear group also has executable `+0xD8` targets, then executable `+0xD8` is not exclusive to native functions. It may be a general UFunction callback/dispatch pointer.
- Any candidate-Native non-executable or NULL row is listed as an exception and remains review-required.
- The report never promotes `FunctionFlags`, `FUNC_Native` or `UFunction::Func`.

## Immutable source

- Source: `archive/source/tools/core_sdk_explorer/ufunction_native_flag_d8_executable_crosscheck_cp85r1.py`
- Source commit: `5f6f9ee20b72d4344ec2760f78378adb45ec007f`
- Git blob: `7fa0514995504eb794e281ac056a877bc5a6fc41`
- UTF-8 bytes: 18,810

## Status

**CP85R1 = PREPARED_NOT_RUN (actual input integration).** The final source syntax compilation and built-in self-tests pass in the authoring environment: `CP85R1_SELF_TESTS=10/10 PASS`; its Git-blob SHA-1 implementation also matches the known `abc` fixture. A synthetic JSONL integration fixture with the exact CP39 manifest/row counts also passed the full parser and cross-tab path. The exact source is committed and read back. The actual row-level cross-tab has not yet been computed against the user's local mirror. The Mac runner still verifies source identity, runs `py_compile` and self-tests before opening the CP39 sidecar.
