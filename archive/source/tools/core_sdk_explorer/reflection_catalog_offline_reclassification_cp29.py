#!/usr/bin/env python3
import collections
import gzip
import hashlib
import json
import os
import sys
import time
from pathlib import Path

INPUT_GZ = Path("/tmp/SilverPalace_Reflection_Catalog_Preliminary_20261220_163507_65540.jsonl.gz")
EXPECTED_INPUT_BYTES = 15_680_129
EXPECTED_INPUT_SHA256 = "8332ff10758b1c3a93f940389e88b7fcebc51918059d6186e0c3ed36286d769e"

RUN_TAG = os.environ.get("SP_REPORT_TAG") or time.strftime("%Y%m%d_%H%M%S", time.gmtime())
OUTPUT_GZ = Path(f"/tmp/SilverPalace_Reflection_Catalog_Corrected_CP29_{RUN_TAG}.jsonl.gz")
OUTPUT_REPORT = Path(f"/tmp/SilverPalace_CP29_Offline_Reclassification_{RUN_TAG}.txt")
OUTPUT_GZ_PARTIAL = Path(str(OUTPUT_GZ) + ".partial")
OUTPUT_REPORT_PARTIAL = Path(str(OUTPUT_REPORT) + ".partial")

UCLASS_TYPES = {
    "Class",
    "BlueprintGeneratedClass",
    "WidgetBlueprintGeneratedClass",
    "AnimBlueprintGeneratedClass",
    "ControlRigBlueprintGeneratedClass",
    "RigVMBlueprintGeneratedClass",
    "MVVMViewModelGeneratedClass",
    "MVVMInstancedViewModelGeneratedClass",
}
USCRIPTSTRUCT_TYPES = {
    "ScriptStruct",
    "UserDefinedStruct",
    "AnimBlueprintGeneratedStruct",
    "Struct",
}
UFUNCTION_TYPES = {
    "Function",
    "DelegateFunction",
    "SparseDelegateFunction",
    "LuaFunction",
    "LinkerPlaceholderFunction",
}
EXPECTED_FALSE_POSITIVE_CLASS_NAMES = {
    "LuaOverridesClass",
    "MVVMViewClass",
    "LinkerPlaceholderClass",
    "AsyncActionLoadPrimaryAssetClass",
    "SoundClass",
    "SoundNodeSoundClass",
    "AtomSoundClass",
    "SkyBlueprintBaseClass",
    "BlackboardKeyType_Class",
    "BTDecorator_IsBBEntryOfClass",
    "EnvQueryGenerator_ActorsOfClass",
    "MVVMViewModelBlueprintGeneratedClass",
    "RigVMMemoryStorageGeneratorClass",
    "TargetingFilterTask_ActorClass",
}
EXPECTED_CATEGORY_COUNTS = {
    "UCLASS": 8_542,
    "USCRIPTSTRUCT": 8_956,
    "UFUNCTION": 23_141,
}
EXPECTED_TYPE_ROWS = 40_639
EXPECTED_FIELD_ROWS = 132_274
EXPECTED_DROPPED_TYPE_ROWS = 34
EXPECTED_INPUT_TYPE_ROWS = 40_673
EXPECTED_INPUT_FIELD_ROWS = 132_274
EXPECTED_INPUT_ROWS = 172_947
EXPECTED_OUTPUT_ROWS = EXPECTED_TYPE_ROWS + EXPECTED_FIELD_ROWS


def fail(message):
    raise RuntimeError(message)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def pointer_value(value, label):
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.startswith("0x"):
        try:
            return int(value, 16)
        except ValueError:
            pass
    fail(f"Invalid pointer for {label}: {value!r}")


def classify_explicit(class_type):
    if class_type in UCLASS_TYPES:
        return "UCLASS"
    if class_type in USCRIPTSTRUCT_TYPES:
        return "USCRIPTSTRUCT"
    if class_type in UFUNCTION_TYPES:
        return "UFUNCTION"
    return None


def write_row(handle, row, output_index):
    row["catalog_record_index"] = output_index
    handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def self_test():
    positive = {
        "Class": "UCLASS",
        "WidgetBlueprintGeneratedClass": "UCLASS",
        "MVVMViewModelGeneratedClass": "UCLASS",
        "ScriptStruct": "USCRIPTSTRUCT",
        "UserDefinedStruct": "USCRIPTSTRUCT",
        "Function": "UFUNCTION",
        "DelegateFunction": "UFUNCTION",
    }
    for name, expected in positive.items():
        if classify_explicit(name) != expected:
            fail(f"Positive classification self-test failed for {name}")
    for name in EXPECTED_FALSE_POSITIVE_CLASS_NAMES:
        if classify_explicit(name) is not None:
            fail(f"Suffix-only exclusion self-test failed for {name}")
    if classify_explicit("StaticMesh") is not None or classify_explicit(None) is not None:
        fail("Ordinary/None class exclusion self-test failed")
    if pointer_value("0x78CE62C10", "self-test") != 0x78CE62C10:
        fail("Hex pointer parser self-test failed")
    if pointer_value(0x78CE62C10, "self-test") != 0x78CE62C10:
        fail("Integer pointer parser self-test failed")
    if sum(EXPECTED_CATEGORY_COUNTS.values()) != EXPECTED_TYPE_ROWS:
        fail("Expected type count arithmetic self-test failed")
    print("CP29_EXPLICIT_CLASSIFICATION_SELF_TEST=PASS")
    print("CP29_SUFFIX_FALSE_POSITIVE_EXCLUSION_SELF_TEST=PASS")
    print("CP29_POINTER_PARSER_SELF_TEST=PASS")
    print("CP29_COUNT_ARITHMETIC_SELF_TEST=PASS")
    print("CP29_SELF_TEST=PASS")


def run():
    for path in (OUTPUT_GZ, OUTPUT_REPORT, OUTPUT_GZ_PARTIAL, OUTPUT_REPORT_PARTIAL):
        if path.exists():
            fail(f"Refusing to overwrite an existing output: {path}")

    if not INPUT_GZ.is_file():
        fail(f"Existing CP27 catalog not found: {INPUT_GZ}")
    input_bytes = INPUT_GZ.stat().st_size
    input_sha256 = sha256_file(INPUT_GZ)
    if input_bytes != EXPECTED_INPUT_BYTES or input_sha256 != EXPECTED_INPUT_SHA256:
        fail("Existing CP27 input does not match the pinned byte identity")

    original_rows = 0
    original_types = 0
    original_fields = 0
    output_rows = 0
    output_types = 0
    output_fields = 0
    dropped_types = 0
    dropped_partial_types = 0
    partial_output_types = 0
    partial_output_fields = 0
    category_counts = collections.Counter()
    dropped_class_counts = collections.Counter()
    type_category_by_address = {}
    seen_field_addresses = set()
    field_owner_category_counts = collections.Counter()
    saw_field = False

    with gzip.open(INPUT_GZ, "rt", encoding="utf-8", newline="") as source, gzip.open(
        OUTPUT_GZ_PARTIAL, "wt", encoding="utf-8", newline="\n", compresslevel=6
    ) as target:
        for source_index, line in enumerate(source):
            if not line.endswith("\n"):
                fail(f"Input row {source_index} has no final newline")
            row = json.loads(line)
            if row.get("catalog_record_index") != source_index:
                fail(f"Input catalog_record_index mismatch at row {source_index}")
            original_rows += 1
            record_type = row.get("record_type")

            if record_type == "reflected_type":
                if saw_field:
                    fail("Input ordering changed: reflected_type row found after reflected_field rows")
                original_types += 1
                class_type = row.get("object_class")
                category = classify_explicit(class_type)
                if category is None:
                    dropped_types += 1
                    dropped_class_counts[str(class_type)] += 1
                    dropped_partial_types += int(row.get("row_status") != "OK")
                    if (
                        row.get("source_category") != "UCLASS"
                        or not isinstance(class_type, str)
                        or not class_type.endswith("Class")
                        or class_type not in EXPECTED_FALSE_POSITIVE_CLASS_NAMES
                    ):
                        fail(f"Unexpected excluded reflected-type row: {row!r}")
                    continue

                if row.get("source_category") != category:
                    fail(
                        f"Source category mismatch for {row.get('name')!r}: "
                        f"stored={row.get('source_category')!r}, explicit={category!r}"
                    )
                if row.get("row_status") != "OK":
                    fail(f"Retained type row is partial: {row.get('name')!r}")
                address = pointer_value(row.get("address"), "reflected_type.address")
                if address in type_category_by_address:
                    fail(f"Duplicate reflected type address: {row.get('address')}")
                type_category_by_address[address] = category
                category_counts[category] += 1
                partial_output_types += int(row.get("row_status") != "OK")
                write_row(target, row, output_rows)
                output_rows += 1
                output_types += 1

            elif record_type == "reflected_field":
                saw_field = True
                original_fields += 1
                owner = row.get("owner")
                if not isinstance(owner, dict):
                    fail(f"FField owner object missing at {row.get('address')}")
                owner_address = pointer_value(owner.get("address"), "reflected_field.owner.address")
                if owner.get("tag") != 1:
                    fail(f"Unexpected FField owner tag at {row.get('address')}: {owner.get('tag')!r}")
                owner_category = type_category_by_address.get(owner_address)
                if owner_category is None:
                    fail(f"FField owner was excluded or missing: {owner.get('address')}")
                if row.get("childproperties_source_category") != owner_category:
                    fail(
                        f"FField owner category mismatch at {row.get('address')}: "
                        f"stored={row.get('childproperties_source_category')!r}, owner={owner_category!r}"
                    )
                field_address = pointer_value(row.get("address"), "reflected_field.address")
                if field_address in seen_field_addresses:
                    fail(f"Duplicate FField address: {row.get('address')}")
                seen_field_addresses.add(field_address)
                if row.get("row_status") != "OK":
                    partial_output_fields += 1
                    fail(f"Partial FField row: {row.get('address')}")
                field_owner_category_counts[owner_category] += 1
                write_row(target, row, output_rows)
                output_rows += 1
                output_fields += 1
            else:
                fail(f"Unexpected record_type at input row {source_index}: {record_type!r}")

    if original_rows != EXPECTED_INPUT_ROWS:
        fail(f"Input row count mismatch: {original_rows}")
    if original_types != EXPECTED_INPUT_TYPE_ROWS or original_fields != EXPECTED_INPUT_FIELD_ROWS:
        fail(f"Input type/field count mismatch: {original_types}/{original_fields}")
    if dropped_types != EXPECTED_DROPPED_TYPE_ROWS or len(dropped_class_counts) != 14:
        fail(f"False-positive removal count mismatch: {dropped_types}, class names={len(dropped_class_counts)}")
    if set(dropped_class_counts) != EXPECTED_FALSE_POSITIVE_CLASS_NAMES:
        fail("Observed suffix-only class names differ from the CP28 audited set")
    if dict(category_counts) != EXPECTED_CATEGORY_COUNTS:
        fail(f"Corrected category count mismatch: {dict(category_counts)!r}")
    if output_types != EXPECTED_TYPE_ROWS or output_fields != EXPECTED_FIELD_ROWS:
        fail(f"Corrected output count mismatch: {output_types}/{output_fields}")
    if output_rows != EXPECTED_OUTPUT_ROWS:
        fail(f"Corrected output total mismatch: {output_rows}")
    if dropped_partial_types != 3:
        fail(f"Expected the three known false partial rows to be removed, got {dropped_partial_types}")
    if partial_output_types != 0 or partial_output_fields != 0:
        fail("Corrected output contains partial reflected type or field rows")
    if len(type_category_by_address) != EXPECTED_TYPE_ROWS:
        fail("Retained type-address set size mismatch")
    if len(seen_field_addresses) != EXPECTED_FIELD_ROWS:
        fail("Retained FField-address set size mismatch")

    if not OUTPUT_GZ_PARTIAL.is_file() or OUTPUT_GZ_PARTIAL.stat().st_size == 0:
        fail("Corrected gzip partial output is missing or empty")
    output_bytes = OUTPUT_GZ_PARTIAL.stat().st_size
    output_sha256 = sha256_file(OUTPUT_GZ_PARTIAL)

    readback_rows = 0
    readback_types = 0
    readback_fields = 0
    readback_type_addresses = set()
    readback_field_addresses = set()
    readback_owners = 0
    with gzip.open(OUTPUT_GZ_PARTIAL, "rt", encoding="utf-8", newline="") as handle:
        for expected_index, line in enumerate(handle):
            if not line.endswith("\n"):
                fail(f"Output readback row {expected_index} has no final newline")
            row = json.loads(line)
            if row.get("catalog_record_index") != expected_index:
                fail(f"Output catalog_record_index mismatch at row {expected_index}")
            if row.get("record_type") == "reflected_type":
                readback_types += 1
                readback_type_addresses.add(pointer_value(row.get("address"), "readback type address"))
            elif row.get("record_type") == "reflected_field":
                readback_fields += 1
                readback_field_addresses.add(pointer_value(row.get("address"), "readback field address"))
                owner = row.get("owner") or {}
                owner_address = pointer_value(owner.get("address"), "readback field owner")
                if owner_address not in type_category_by_address or owner.get("tag") != 1:
                    fail(f"Readback FField owner mismatch: {row.get('address')}")
                readback_owners += 1
            else:
                fail(f"Unexpected output record type: {row.get('record_type')!r}")
            readback_rows += 1

    if (
        readback_rows != EXPECTED_OUTPUT_ROWS
        or readback_types != EXPECTED_TYPE_ROWS
        or readback_fields != EXPECTED_FIELD_ROWS
        or len(readback_type_addresses) != EXPECTED_TYPE_ROWS
        or len(readback_field_addresses) != EXPECTED_FIELD_ROWS
        or readback_owners != EXPECTED_FIELD_ROWS
    ):
        fail("Corrected gzip readback count/uniqueness/owner validation failed")

    os.replace(OUTPUT_GZ_PARTIAL, OUTPUT_GZ)
    final_output_sha256 = sha256_file(OUTPUT_GZ)
    if final_output_sha256 != output_sha256 or OUTPUT_GZ.stat().st_size != output_bytes:
        fail("Final output identity changed during atomic rename")

    report_lines = [
        "SILVER PALACE CP29 — OFFLINE REFLECTION CATALOG RECLASSIFICATION",
        "===============================================================",
        "Transforms the pre-existing CP27 gzip only. The original CP27 source dataset is not modified.",
        "No core read, new capture, process attach, live-memory read, game write or IDA mutation.",
        f"INPUT_PATH={INPUT_GZ}",
        f"INPUT_BYTES={input_bytes}",
        f"INPUT_SHA256={input_sha256}",
        f"INPUT_JSONL_ROWS={original_rows}",
        f"INPUT_TYPE_ROWS={original_types}",
        f"INPUT_FIELD_ROWS={original_fields}",
        f"EXPLICIT_UCLASS_METACLASS_SET={sorted(UCLASS_TYPES)!r}",
        f"CORRECTED_CATEGORY_COUNTS={dict(category_counts)!r}",
        f"DROPPED_SUFFIX_ONLY_TYPE_ROWS={dropped_types}",
        f"DROPPED_PARTIAL_TYPE_ROWS={dropped_partial_types}",
        f"DROPPED_SUFFIX_ONLY_DISTINCT_CLASS_NAMES={len(dropped_class_counts)}",
        f"DROPPED_SUFFIX_ONLY_CLASS_HISTOGRAM={dict(sorted(dropped_class_counts.items()))!r}",
        f"FFIELD_OWNER_CATEGORY_COUNTS={dict(field_owner_category_counts)!r}",
        f"OUTPUT_PATH={OUTPUT_GZ}",
        f"OUTPUT_BYTES={output_bytes}",
        f"OUTPUT_SHA256={final_output_sha256}",
        f"OUTPUT_JSONL_ROWS={readback_rows}",
        f"OUTPUT_TYPE_ROWS={readback_types}",
        f"OUTPUT_FIELD_ROWS={readback_fields}",
        f"OUTPUT_TYPE_ADDRESS_UNIQUENESS={len(readback_type_addresses)}/{EXPECTED_TYPE_ROWS}",
        f"OUTPUT_FIELD_ADDRESS_UNIQUENESS={len(readback_field_addresses)}/{EXPECTED_FIELD_ROWS}",
        f"OUTPUT_FFIELD_OWNER_READBACK={readback_owners}/{EXPECTED_FIELD_ROWS}",
        f"OUTPUT_PARTIAL_TYPE_ROWS={partial_output_types}",
        f"OUTPUT_PARTIAL_FIELD_ROWS={partial_output_fields}",
        "Original_CP27_Catalog_Modified=NO",
        "CoreRead=NO",
        "NewCoreCapture=NO",
        "ProcessAttached=NO",
        "LiveMemoryRead=NO",
        "GameMemoryWritten=NO",
        "IDAChanged=NO",
        "FPropertyLayoutValidated=NO",
        "JSONL_READBACK=PASS",
        "AUDIT_STATUS=COMPLETE",
    ]
    report_text = "\n".join(report_lines) + "\n"
    OUTPUT_REPORT_PARTIAL.write_text(report_text, encoding="utf-8", newline="\n")
    os.replace(OUTPUT_REPORT_PARTIAL, OUTPUT_REPORT)

    print(report_text, end="")
    print(f"REPORT_BYTES={OUTPUT_REPORT.stat().st_size}")
    print(f"REPORT_SHA256={sha256_file(OUTPUT_REPORT)}")
    print("PROBE_EXIT_STATUS=0")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        self_test()
    else:
        try:
            run()
        except Exception as exc:
            print(f"CP29_STATUS=FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
            raise SystemExit(1)
