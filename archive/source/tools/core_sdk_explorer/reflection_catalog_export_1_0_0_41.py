#!/usr/bin/env python3
import collections
import gzip
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import reflection_catalog_export_probe as cp27
import uobject_reflection_relationship_validation_probe as reflection
import uobject_registry_full_export_1_0_0_41 as registry_profile

CORE = Path.home() / "sp.multikey_1.0.0.41_full.core"
DATASET = Path("archive/data/SilverPalace_UObject_Registry_1.0.0.41_20261224_164430.jsonl.gz")
DATASET_BYTES = 59_368_776
DATASET_SHA256 = "95418040d2582bf6aeed4e301f30648a2c7741d8e1e27c4de71168ebf4ad8872"
CORE_BYTES = 11_599_642_624
RECORDS = 385_051
OBJECTS = 372_254
NULL_ITEMS = 12_797
MAX_GITHUB_FILE_BYTES = 50 * 1024 * 1024
RUN_TAG = time.strftime("%Y%m%d_%H%M%S")
OUTPUT_GZ = Path("archive/data") / f"SilverPalace_Reflection_Catalog_Preliminary_1.0.0.41_{RUN_TAG}.jsonl.gz"
OUTPUT_REPORT = Path("archive/reports/probes") / f"SilverPalace_Reflection_Catalog_Preliminary_1.0.0.41_{RUN_TAG}.txt"

REPORT = [
    "SILVER PALACE 1.0.0.41 PRELIMINARY REFLECTION CATALOG EXPORT",
    "===========================================================",
    "Reads the pinned 1.0.0.41 full core and the committed 1.0.0.41 UObject registry JSONL.",
    "Reuses the established CP27 reflection-chain reader without changing historical CP14-CP27 files.",
    "The reflected-layout offsets are re-examined against this capture; this is not a Stage 5 SDK export.",
    "Read-only mmap; no process attach, live memory read, game write, new core capture or IDA mutation.",
]

def fail(message):
    raise RuntimeError(message)

def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def parse_pointer(value, label):
    if isinstance(value, bool):
        fail(f"{label}: boolean is not a pointer")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str) and value.startswith("0x"):
        try:
            parsed = int(value[2:], 16)
        except ValueError:
            fail(f"{label}: invalid pointer {value!r}")
    else:
        fail(f"{label}: invalid pointer {value!r}")
    if parsed < 0 or parsed > 0xFFFFFFFFFFFFFFFF:
        fail(f"{label}: pointer outside uint64")
    return parsed

def load_dataset_v41():
    if not DATASET.is_file():
        fail(f"1.0.0.41 UObject registry is missing: {DATASET}")
    size = DATASET.stat().st_size
    if size != DATASET_BYTES:
        fail(f"1.0.0.41 UObject registry size mismatch: {size}")
    digest = sha256_file(DATASET)
    if digest != DATASET_SHA256:
        fail(f"1.0.0.41 UObject registry SHA-256 mismatch: {digest}")

    objects = {}
    groups = collections.defaultdict(list)
    row_count = 0
    null_rows = 0
    class_name_counts = collections.Counter()

    with gzip.open(DATASET, "rt", encoding="utf-8", newline="") as handle:
        for expected_index, line in enumerate(handle):
            if not line.endswith("\n"):
                fail(f"Registry JSONL row {expected_index} lacks final newline")
            row = json.loads(line)
            if not isinstance(row, dict) or row.get("record_type") != "uobject_registry_entry":
                fail(f"Unexpected registry JSONL row {expected_index}")
            if row.get("registry_index") != expected_index:
                fail(f"Registry index/order mismatch at row {expected_index}")
            row_count += 1

            status = row.get("row_status")
            if status == "NULL_ITEM":
                null_rows += 1
                continue
            if status != "OK":
                fail(f"Non-NULL registry row {expected_index} is {status!r}")
            if row.get("errors") != []:
                fail(f"Registry row {expected_index} contains errors")

            obj = row.get("object")
            cls = row.get("class")
            if not isinstance(obj, dict) or not isinstance(cls, dict):
                fail(f"Registry row {expected_index} lacks object/class metadata")

            object_name_data = obj.get("name")
            class_name_data = cls.get("class_name")
            if not isinstance(object_name_data, dict) or not isinstance(class_name_data, dict):
                fail(f"Registry row {expected_index} lacks decoded FNames")
            if object_name_data.get("decode_status") != "OK":
                fail(f"Object FName failed at registry row {expected_index}")
            if class_name_data.get("decode_status") != "OK":
                fail(f"Class FName failed at registry row {expected_index}")
            if obj.get("internal_index_match") is not True:
                fail(f"InternalIndex mismatch at registry row {expected_index}")
            if cls.get("class_registry_match") is not True:
                fail(f"Class registry mismatch at registry row {expected_index}")

            object_va = parse_pointer(row.get("object_va"), f"row {expected_index} object_va")
            class_va = parse_pointer(cls.get("class_va"), f"row {expected_index} class_va")
            outer_va = parse_pointer(row.get("outer_va"), f"row {expected_index} outer_va")
            object_name = object_name_data.get("base_name")
            class_name = class_name_data.get("base_name")
            if not object_va or not isinstance(object_name, str) or not object_name:
                fail(f"Registry row {expected_index} has an invalid object identity")
            if not class_va or not isinstance(class_name, str) or not class_name:
                fail(f"Registry row {expected_index} has an invalid class identity")

            node = {
                "index": expected_index,
                "va": object_va,
                "name": object_name,
                "class_type": class_name,
                "class_va": class_va,
                "outer_va": outer_va,
                "raw_header_hex": obj.get("raw_header_hex"),
                "row": row,
            }
            if object_va in objects:
                fail(f"Duplicate UObject address 0x{object_va:X}")
            objects[object_va] = node
            class_name_counts[class_name] += 1
            category = reflection.classify_source(class_name)
            if category:
                groups[category].append(node)

    if row_count != RECORDS:
        fail(f"Registry JSONL record count mismatch: {row_count}")
    if len(objects) != OBJECTS:
        fail(f"Registry UObject count mismatch: {len(objects)}")
    if null_rows != NULL_ITEMS:
        fail(f"Registry NULL item count mismatch: {null_rows}")
    if sum(class_name_counts.values()) != OBJECTS:
        fail("Class-name population does not reconcile with UObject count")
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        if not groups.get(category):
            fail(f"Required reflection group is empty: {category}")

    REPORT.extend([
        f"CORE_PATH={CORE}",
        f"CORE_BYTES={CORE_BYTES}",
        f"REGISTRY_PATH={DATASET}",
        f"REGISTRY_BYTES={size}",
        f"REGISTRY_SHA256={digest}",
        f"REGISTRY_ROWS={row_count}",
        f"REGISTRY_OBJECTS={len(objects)}",
        f"REGISTRY_NULL_ITEMS={null_rows}",
        f"UCLASS_SELECTED={len(groups['UCLASS'])}",
        f"USCRIPTSTRUCT_SELECTED={len(groups['USCRIPTSTRUCT'])}",
        f"UFUNCTION_SELECTED={len(groups['UFUNCTION'])}",
        f"UNIQUE_OBJECT_CLASS_NAMES={len(class_name_counts)}",
    ])
    return objects, groups

def configure_profile():
    cp14 = cp27.cp19.cp15.cp14
    cp15 = cp27.cp19.cp15
    core_reader = cp14.core_reader
    discovery = cp14.discovery

    cp14.CORE = CORE
    cp14.DATASET = DATASET
    cp14.EXPECTED_CORE_BYTES = CORE_BYTES
    cp14.EXPECTED_DATASET_BYTES = DATASET_BYTES
    cp14.EXPECTED_DATASET_SHA256 = DATASET_SHA256
    cp14.EXPECTED_RUNTIME_ARRAY = 0x10DC91EB8
    cp14.EXPECTED_ARRAY_HEADER = (0x9BAB961D0, 0, 0x100000, 385_051, 16, 6)
    cp14.NAME_REGISTRY = 0x10D949E00
    cp14.NAME_ALLOCATOR = cp14.NAME_REGISTRY + 0xC0
    cp14.EXPECTED_NAME_STATE = (163, 0x1372A)
    cp14.EXPECTED_NAME_CONTROLS = {0: "None", 531: "Actor"}

    cp15.CORE = CORE
    cp15.DATASET = DATASET
    cp15.EXPECTED_CORE_BYTES = CORE_BYTES
    cp15.EXPECTED_DATASET_BYTES = DATASET_BYTES
    cp15.EXPECTED_DATASET_SHA256 = DATASET_SHA256

    core_reader.CORE = CORE
    core_reader.EXPECTED_CORE_BYTES = CORE_BYTES
    discovery.CORE = CORE
    discovery.EXPECTED_CORE_BYTES = CORE_BYTES

    reflection.CORE = CORE
    reflection.DATASET = DATASET
    reflection.EXPECTED_CORE_BYTES = CORE_BYTES
    reflection.EXPECTED_DATASET_BYTES = DATASET_BYTES
    reflection.EXPECTED_DATASET_SHA256 = DATASET_SHA256
    reflection.load_dataset = load_dataset_v41

    cp27.RUN_TAG = RUN_TAG
    cp27.OUTPUT_GZ = OUTPUT_GZ
    cp27.OUTPUT_REPORT = OUTPUT_REPORT
    cp27.REPORT = REPORT
    cp27.EXPECTED_TYPE_RECORDS = 0
    cp27.EXPECTED_FIELD_RECORDS = 0

    original_initialize = cp15.initialize_core
    def initialize_core_v41():
        result = original_initialize()
        fd, data = result[0], result[1]
        try:
            main_image, image_count = registry_profile.verify_main_image_infos(
                data, registry_profile.EXPECTED_RUNTIME_SLIDE
            )
            REPORT.extend([
                f"MAIN_IMAGE_UUID={main_image['uuid']}",
                f"MAIN_IMAGE_PATH={main_image['path']}",
                f"MAIN_IMAGE_SLIDE=0x{registry_profile.EXPECTED_RUNTIME_SLIDE:X}",
                f"ALL_IMAGE_INFOS_COUNT={image_count}",
                "MAIN_IMAGE_IDENTITY=PASS",
            ])
            return result
        except Exception:
            data.close()
            os.close(fd)
            raise
    cp15.initialize_core = initialize_core_v41

    original_collect = cp27.cp19.collect_fields
    def collect_fields_v41(space, objects, groups, blocks, current_block, current_cursor):
        fields, name_cache, descriptor_cache = original_collect(
            space, objects, groups, blocks, current_block, current_cursor
        )
        cp27.EXPECTED_TYPE_RECORDS = sum(
            len(groups[key]) for key in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION")
        )
        cp27.EXPECTED_FIELD_RECORDS = len(fields)
        REPORT.extend([
            f"OBSERVED_REFLECTED_TYPE_COUNT={cp27.EXPECTED_TYPE_RECORDS}",
            f"OBSERVED_CHILDPROPERTY_FFIELD_COUNT={cp27.EXPECTED_FIELD_RECORDS}",
            "COUNT_BASELINE=DERIVED_FROM_PINNED_1.0.0.41_REGISTRY_AND_CHAIN_SCAN",
        ])
        return fields, name_cache, descriptor_cache
    cp27.cp19.collect_fields = collect_fields_v41

def self_test():
    cp27.self_test()
    tests = {
        "Class": "UCLASS",
        "BlueprintGeneratedClass": "UCLASS",
        "ScriptStruct": "USCRIPTSTRUCT",
        "UserDefinedStruct": "USCRIPTSTRUCT",
        "Function": "UFUNCTION",
        "DelegateFunction": "UFUNCTION",
    }
    for value, expected in tests.items():
        if reflection.classify_source(value) != expected:
            fail(f"Reflection category self-test failed: {value}")
    if registry_profile.EXPECTED_MAIN_UUID != "149022eb5fdb350f8818f8ab7ae9daa0":
        fail("Build UUID profile self-test failed")
    if registry_profile.EXPECTED_RUNTIME_SLIDE != 0x75C000:
        fail("Build slide profile self-test failed")
    if OUTPUT_GZ.parent != Path("archive/data") or OUTPUT_REPORT.parent != Path("archive/reports/probes"):
        fail("Archive destination self-test failed")
    print("BUILD_1_0_0_41_PROFILE_SELF_TEST=PASS")
    print("BUILD_1_0_0_41_ARCHIVE_PATH_SELF_TEST=PASS")
    print("BUILD_1_0_0_41_REFLECTION_CATEGORY_SELF_TEST=PASS")
    print("STAGE5_TARGET_PROFILE_UNCHANGED=YES")

def run():
    if OUTPUT_GZ.exists() or OUTPUT_REPORT.exists():
        fail("Refusing to overwrite an existing 1.0.0.41 reflection catalog output")
    configure_profile()
    cp27.run()
    export_bytes = OUTPUT_GZ.stat().st_size
    report_bytes = OUTPUT_REPORT.stat().st_size
    print(f"EXPORT_PATH={OUTPUT_GZ}")
    print(f"REPORT_PATH={OUTPUT_REPORT}")
    print(f"EXPORT_BYTES={export_bytes}")
    print(f"REPORT_BYTES={report_bytes}")
    if export_bytes >= MAX_GITHUB_FILE_BYTES or report_bytes >= MAX_GITHUB_FILE_BYTES:
        print("ARCHIVE_GATE=HOLD_FILE_AT_OR_ABOVE_50_MIB")
        raise SystemExit(2)
    print("ARCHIVE_GATE=PASS_BELOW_50_MIB")

if __name__ == "__main__":
    try:
        if "--self-test" in sys.argv:
            self_test()
        else:
            run()
    except SystemExit:
        raise
    except Exception as exc:
        print(f"CP27_1_0_0_41_FAILED={type(exc).__name__}: {exc}", file=sys.stderr)
        raise
