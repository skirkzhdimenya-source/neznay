#!/usr/bin/env python3
import argparse
import collections
import gzip
import hashlib
import json
import sys
import time
from pathlib import Path

DEFAULT_CATALOG = Path("/tmp/SilverPalace_Reflection_Catalog_Preliminary_20261220_163507_65540.jsonl.gz")
EXPECTED_BYTES = 15_680_129
EXPECTED_SHA256 = "8332ff10758b1c3a93f940389e88b7fcebc51918059d6186e0c3ed36286d769e"
EXPECTED_TYPES = 40_673
EXPECTED_FIELDS = 132_274
EXPECTED_ROWS = EXPECTED_TYPES + EXPECTED_FIELDS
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
RUN_TAG = time.strftime("%Y%m%d_%H%M%S", time.gmtime())


def fail(message):
    raise RuntimeError(message)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_pointer(value):
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.startswith("0x"):
        try:
            return int(value, 16)
        except ValueError:
            return 0
    return 0


def self_test():
    if "Class" not in UCLASS_TYPES or "BlueprintGeneratedClass" not in UCLASS_TYPES:
        fail("Explicit UClass metaclass self-test failed")
    if "BlackboardKeyType_Class" in UCLASS_TYPES:
        fail("Concrete gameplay class was incorrectly added to UCLASS_TYPES")
    if "BTDecorator_IsBBEntryOfClass" in UCLASS_TYPES:
        fail("Concrete gameplay class was incorrectly added to UCLASS_TYPES")
    if "EnvQueryGenerator_ActorsOfClass" in UCLASS_TYPES:
        fail("Concrete gameplay class was incorrectly added to UCLASS_TYPES")
    if parse_pointer("0x10") != 16 or parse_pointer(32) != 32:
        fail("Pointer parser self-test failed")
    print("CP28_EXPLICIT_UCLASS_SET_SELF_TEST=PASS")
    print("CP28_FALSE_POSITIVE_CLASS_NAMES_SELF_TEST=PASS")
    print("CP28_POINTER_PARSER_SELF_TEST=PASS")
    print("CP28_SELF_TEST=PASS")


def run(catalog, output):
    if not catalog.is_file():
        fail(f"Catalog not found: {catalog}")
    size = catalog.stat().st_size
    if size != EXPECTED_BYTES:
        fail(f"Catalog size mismatch: expected {EXPECTED_BYTES}, got {size}")
    digest = sha256_file(catalog)
    if digest != EXPECTED_SHA256:
        fail(f"Catalog SHA-256 mismatch: expected {EXPECTED_SHA256}, got {digest}")
    if output.exists():
        fail(f"Refusing to overwrite existing report: {output}")

    category_counts = collections.Counter()
    object_class_counts = collections.defaultdict(collections.Counter)
    types = {}
    uclass_suffix_only = {}
    type_rows = 0
    field_rows = 0
    duplicate_type_addresses = []
    duplicate_field_addresses = []
    field_addresses = set()
    owner_counts = collections.defaultdict(collections.Counter)
    owner_samples = {}
    row_errors = []
    record_count = 0
    partial_type_rows = 0
    field_extension_partial = 0
    class_object_name_matches = collections.Counter()
    class_object_metaclass_counts = collections.Counter()

    with gzip.open(catalog, "rt", encoding="utf-8", newline="") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.endswith("\n"):
                row_errors.append(f"LINE_WITHOUT_NEWLINE={line_number}")
                continue
            try:
                row = json.loads(line)
            except Exception as exc:
                row_errors.append(f"JSON_ERROR line={line_number} error={type(exc).__name__}:{exc}")
                continue
            record_count += 1
            index = row.get("catalog_record_index")
            if index != line_number - 1:
                row_errors.append(f"INDEX_MISMATCH line={line_number} index={index!r}")
            record_type = row.get("record_type")
            if record_type == "reflected_type":
                type_rows += 1
                category = row.get("source_category")
                object_class = row.get("object_class")
                address_text = row.get("address")
                address = parse_pointer(address_text)
                category_counts[category or "MISSING"] += 1
                object_class_counts[category or "MISSING"][str(object_class)] += 1
                if row.get("row_status") != "OK":
                    partial_type_rows += 1
                class_stub = row.get("class_object") or {}
                class_object_name_matches[
                    "MATCH" if class_stub.get("name") == object_class else "MISMATCH_OR_MISSING"
                ] += 1
                class_object_metaclass_counts[str(class_stub.get("object_class"))] += 1
                if address:
                    if address in types:
                        duplicate_type_addresses.append(address_text)
                    types[address] = {
                        "name": row.get("name"),
                        "object_class": object_class,
                        "source_category": category,
                        "registry_index": row.get("registry_index"),
                        "object_path": row.get("object_path"),
                        "outer": row.get("outer") or {},
                    }
                if category == "UCLASS" and object_class not in UCLASS_TYPES:
                    uclass_suffix_only[address] = {
                        "address": address_text,
                        "name": row.get("name"),
                        "object_class": object_class,
                        "registry_index": row.get("registry_index"),
                        "object_path": row.get("object_path"),
                        "outer": row.get("outer") or {},
                        "class_object": class_stub,
                        "child_head": (row.get("child_properties") or {}).get("head"),
                        "chain_status": row.get("chain_status"),
                        "field_count": (row.get("child_properties") or {}).get("field_count"),
                    }
            elif record_type == "reflected_field":
                field_rows += 1
                address_text = row.get("address")
                address = parse_pointer(address_text)
                if address:
                    if address in field_addresses:
                        duplicate_field_addresses.append(address_text)
                    field_addresses.add(address)
                if row.get("extension_read_status") != "OK":
                    field_extension_partial += 1
                owner = row.get("owner") or {}
                owner_address = parse_pointer(owner.get("address"))
                owner_tag = owner.get("tag")
                bucket = owner_counts[owner_address]
                bucket[f"TAG_{owner_tag}"] += 1
                if owner_address not in owner_samples:
                    owner_samples[owner_address] = {
                        "address": owner.get("address"),
                        "tag": owner_tag,
                        "object": owner.get("object") or {},
                        "object_path": owner.get("object_path"),
                    }
            else:
                row_errors.append(f"UNKNOWN_RECORD_TYPE line={line_number} type={record_type!r}")

    invalid_counts = collections.Counter()
    invalid_with_field_rows = collections.Counter()
    invalid_owner_address_counts = collections.Counter()
    valid_owner_address_counts = collections.Counter()
    tag1_in_type_set = 0
    tag1_not_in_type_set = 0
    tag1_owner_mismatches = 0
    tag0_in_field_set = 0
    tag0_not_in_field_set = 0
    owner_non_type_examples = []

    for address, sample in owner_samples.items():
        counts = owner_counts[address]
        tag1_rows = counts.get("TAG_1", 0)
        tag0_rows = counts.get("TAG_0", 0)
        if tag1_rows:
            if address in types:
                tag1_in_type_set += tag1_rows
                owner_type = types[address]
                stub = sample["object"]
                if stub and (
                    stub.get("name") != owner_type["name"]
                    or stub.get("object_class") != owner_type["object_class"]
                ):
                    tag1_owner_mismatches += tag1_rows
                if address in uclass_suffix_only:
                    invalid_owner_address_counts[address] += tag1_rows
                    invalid_with_field_rows["SUFFIX_ONLY_OWNER_FIELD_ROWS"] += tag1_rows
                elif owner_type["source_category"] == "UCLASS":
                    valid_owner_address_counts[address] += tag1_rows
            else:
                tag1_not_in_type_set += tag1_rows
                if len(owner_non_type_examples) < 40:
                    owner_non_type_examples.append(
                        (sample, tag1_rows, tag0_rows)
                    )
        if tag0_rows:
            if address in field_addresses:
                tag0_in_field_set += tag0_rows
            else:
                tag0_not_in_field_set += tag0_rows

    suffix_by_class = collections.Counter(
        str(row["object_class"]) for row in uclass_suffix_only.values()
    )
    suffix_default_names = sum(
        1 for row in uclass_suffix_only.values()
        if str(row.get("name") or "").startswith("Default__")
    )
    suffix_default_fields = sum(
        owner_counts.get(address, {}).get("TAG_1", 0)
        for address, row in uclass_suffix_only.items()
    )
    suffix_not_ending_class = [
        row for row in uclass_suffix_only.values()
        if not str(row.get("object_class") or "").endswith("Class")
    ]

    report = [
        "SILVER PALACE CP28 — EXISTING REFLECTION CATALOG CLASSIFICATION AUDIT",
        "=====================================================================",
        "Input is the already archived CP27 gzip JSONL. No core read, process attach, live read, game write or IDA mutation.",
        f"CATALOG_PATH={catalog}",
        f"CATALOG_BYTES={size}",
        f"CATALOG_SHA256={digest}",
        f"JSONL_RECORDS={record_count}",
        f"TYPE_RECORDS={type_rows}",
        f"FIELD_RECORDS={field_rows}",
        f"TYPE_CATEGORY_COUNTS={dict(category_counts)}",
        f"PARTIAL_TYPE_ROWS={partial_type_rows}",
        f"FIELD_EXTENSION_PARTIAL_ROWS={field_extension_partial}",
        f"DUPLICATE_TYPE_ADDRESSES={len(duplicate_type_addresses)}",
        f"DUPLICATE_FIELD_ADDRESSES={len(duplicate_field_addresses)}",
        f"CLASS_OBJECT_NAME_MATCH_COUNTS={dict(class_object_name_matches)}",
        f"CLASS_OBJECT_METACLASS_COUNTS={dict(class_object_metaclass_counts.most_common())}",
        "SOURCE_OBJECT_CLASS_HISTOGRAMS:",
    ])
    for category in sorted(object_class_counts):
        report.append(f"SOURCE_OBJECT_CLASS category={category} counts={dict(object_class_counts[category].most_common())}")
    report.extend([
        "",
        "UCLASS SOURCE-CLASSIFICATION AUDIT",
        f"EXPLICIT_UCLASS_METACLASS_SET={sorted(UCLASS_TYPES)}",
        f"UCLASS_EXPLICIT_VALID_CANDIDATES={category_counts['UCLASS'] - len(uclass_suffix_only)}",
        f"UCLASS_SUFFIX_ONLY_CANDIDATES={len(uclass_suffix_only)}",
        f"UCLASS_SUFFIX_ONLY_DISTINCT_OBJECT_CLASS_NAMES={len(suffix_by_class)}",
        f"UCLASS_SUFFIX_ONLY_DEFAULT_PREFIX_NAMES={suffix_default_names}",
        f"UCLASS_SUFFIX_ONLY_NON_SUFFIX_CLASS_NAMES={len(suffix_not_ending_class)}",
        f"UCLASS_SUFFIX_ONLY_OWNER_FIELD_ROWS_TAG1={suffix_default_fields}",
        f"UCLASS_SUFFIX_ONLY_DISTINCT_OWNERS_WITH_TAG1_FIELDS={len(invalid_owner_address_counts)}",
        "UCLASS_SUFFIX_ONLY_CLASS_HISTOGRAM:",
    ]
    for name, count in suffix_by_class.most_common():
        report.append(f"UCLASS_SUFFIX_CLASS name={name!r} count={count}")
    report.append("UCLASS_SUFFIX_ONLY_OBJECTS:")
    for row in sorted(
        uclass_suffix_only.values(),
        key=lambda item: (item["registry_index"] if item["registry_index"] is not None else -1, item["address"] or ""),
    ):
        report.append(
            "UCLASS_SUFFIX_OBJECT "
            f"index={row['registry_index']} address={row['address']} "
            f"name={row['name']!r} object_class={row['object_class']!r} "
            f"path={row['object_path']!r} outer={row['outer'].get('name')!r} "
            f"outer_class={row['outer'].get('object_class')!r} "
            f"class_object_name={row['class_object'].get('name')!r} "
            f"class_object_meta={row['class_object'].get('object_class')!r} "
            f"child_head={row['child_head']} chain_status={row['chain_status']} "
            f"field_count={row['field_count']} "
            f"tag1_field_rows={owner_counts.get(parse_pointer(row['address']), {}).get('TAG_1', 0)}"
        )
    report.extend([
        "",
        "FFIELD OWNER JOIN AUDIT",
        f"FFIELD_OWNER_TAG1_ROWS_MATCHING_ANY_EXPORTED_TYPE={tag1_in_type_set}",
        f"FFIELD_OWNER_TAG1_ROWS_NOT_IN_EXPORTED_TYPE_SET={tag1_not_in_type_set}",
        f"FFIELD_OWNER_TAG1_ROWS_WITH_OWNER_STUB_MISMATCH={tag1_owner_mismatches}",
        f"FFIELD_OWNER_TAG0_ROWS_MATCHING_EXPORTED_FFIELD_ADDRESS={tag0_in_field_set}",
        f"FFIELD_OWNER_TAG0_ROWS_NOT_IN_EXPORTED_FFIELD_SET={tag0_not_in_field_set}",
        f"FFIELD_OWNER_TAG1_ROWS_OWNED_BY_SUFFIX_ONLY_UCLASS_CANDIDATES={sum(invalid_owner_address_counts.values())}",
        f"FFIELD_OWNER_TAG1_DISTINCT_SUFFIX_ONLY_OWNERS={len(invalid_owner_address_counts)}",
        f"FFIELD_OWNER_TAG1_DISTINCT_EXPLICIT_UCLASS_OWNERS={len(valid_owner_address_counts)}",
        "FFIELD_OWNER_TAG1_UNMATCHED_EXAMPLES:",
    ])
    for sample, tag1_count, tag0_count in owner_non_type_examples:
        obj = sample["object"]
        report.append(
            f"OWNER_NOT_IN_TYPE_SET address={sample['address']} tag1_rows={tag1_count} "
            f"tag0_rows={tag0_count} object_name={obj.get('name')!r} "
            f"object_class={obj.get('object_class')!r} path={sample['object_path']!r}"
        )
    report.extend([
        "",
        "INTEGRITY CHECKS",
        f"EXPECTED_JSONL_RECORDS={EXPECTED_ROWS}",
        f"EXPECTED_TYPE_RECORDS={EXPECTED_TYPES}",
        f"EXPECTED_FIELD_RECORDS={EXPECTED_FIELDS}",
        f"CATALOG_ROW_COUNTS_MATCH={int(record_count == EXPECTED_ROWS and type_rows == EXPECTED_TYPES and field_rows == EXPECTED_FIELDS)}",
        f"NO_DUPLICATE_TYPE_ADDRESSES={int(not duplicate_type_addresses)}",
        f"NO_DUPLICATE_FFIELD_ADDRESSES={int(not duplicate_field_addresses)}",
        f"NO_JSONL_ROW_ERRORS={int(not row_errors)}",
        f"NO_FIELD_EXTENSION_READ_FAILURES={int(field_extension_partial == 0)}",
        f"ROW_ERROR_COUNT={len(row_errors)}",
        f"CoreRead=NO",
        f"NewCoreCapture=NO",
        f"ProcessAttached=NO",
        f"LiveMemoryRead=NO",
        f"GameMemoryWritten=NO",
        f"IDAChanged=NO",
        f"FPropertyLayoutValidated=NO",
        f"AUDIT_STATUS={'COMPLETE' if record_count == EXPECTED_ROWS and type_rows == EXPECTED_TYPES and field_rows == EXPECTED_FIELDS and not duplicate_type_addresses and not duplicate_field_addresses and not row_errors else 'PARTIAL'}",
    ])
    for error in row_errors[:100]:
        report.append("ROW_ERROR " + error)

    output.write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    print(f"REPORT_PATH={output}")
    print(f"REPORT_BYTES={output.stat().st_size}")
    print(f"REPORT_SHA256={sha256_file(output)}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    output = args.output or Path(f"/tmp/SilverPalace_CP28_Classification_Audit_{RUN_TAG}.txt")
    run(args.catalog, output)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"CP28_FAILED={type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
