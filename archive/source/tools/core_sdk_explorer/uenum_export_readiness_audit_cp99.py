#!/usr/bin/env python3
from __future__ import annotations

import collections
import gzip
import hashlib
import json
import re
import struct
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CP91_REPORT = ROOT / "archive" / "reports" / "probes" / "SilverPalace_UEnum_CppType_FNameData_Recon_CP91_20261224_093430_30406_bcda21e842c214248f36d308c087deac442091ab.txt"
CP92_EXPORT = ROOT / "archive" / "data" / "SilverPalace_UEnum_TArray_FName_Int64_CP92_20261224_095534_38797.jsonl_1a3c79bbfc2738107dc1f4f7ff04489e3b83509c.gz"
CP96_INVENTORY = ROOT / "archive" / "data" / "SilverPalace_UEnum_Complete_Inventory_CP96_20261224_110011.jsonl.gz"
REPORT_DIR = ROOT / "archive" / "reports"

CP92_BYTES = 454544
CP92_SHA256 = "5c0251d4f821cd9772cdabd6e35e4feedbd8096a2def2c3e4734b4fe1fd1fd04"
CP96_BYTES = 566332
CP96_SHA256 = "5c7b2c5e2809e2da0cc5870c0f1ba20dd3c11df7a55bda85f1e081d274431ca1"

CPP_FORMS = {0: "Regular", 1: "Namespaced", 2: "EnumClass"}
EXPECTED_ENUMS = 3243
EXPECTED_ENTRIES = 20434
EXPECTED_PAIR_ROWS = 3241
SELECTED = {
    "EComponentPhysicsStateChange",
    "EConstraintType",
    "EControlRigDrawHierarchyMode",
    "EPhysBodyOp",
    "EStreamingSourcePriority",
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            require(bool(line.strip()), f"EMPTY_JSONL_LINE={line_number}")
            row = json.loads(line)
            require(isinstance(row, dict), f"ROW_{line_number}_NOT_OBJECT")
            rows.append(row)
    return rows


def strip_cp96_derivations(row: dict) -> dict:
    restored = dict(row)
    restored.pop("cp96_reconstruction", None)
    restored_entries = []
    for entry in restored.get("entries", []):
        original = dict(entry)
        original.pop("fname_display_name_candidate", None)
        original.pop("fname_display_suffix_candidate", None)
        restored_entries.append(original)
    restored["entries"] = restored_entries
    return restored


def parse_cp91_selected(path: Path) -> dict[str, dict]:
    selected = {}
    pattern = re.compile(r"^SELECTED_ENUM=(\{.*\})$")
    with path.open("rt", encoding="utf-8") as handle:
        for line in handle:
            match = pattern.match(line.rstrip("\n"))
            if not match:
                continue
            item = json.loads(match.group(1))
            row = item.get("row") or {}
            name = row.get("name")
            if name in SELECTED:
                require(name not in selected, f"CP91_DUPLICATE_SELECTED_ROW={name}")
                selected[name] = item
    require(set(selected) == SELECTED,
            f"CP91_SELECTED_ENUM_SET_MISMATCH={sorted(selected)}")
    return selected


def rendered_name(base_name: str, number: int) -> str:
    return base_name if number == 0 else f"{base_name}_{number - 1}"


def classify_prefix(enum_name: str, member_name: str) -> str:
    if member_name.startswith(enum_name + "::"):
        return "EXACT_ENUM_SCOPE"
    if member_name in {"None", "MAX", "_MAX"}:
        return "COMMON_SENTINEL_OR_BOUND"
    if "::" in member_name:
        return "OTHER_SCOPED_NAME"
    return "UNQUALIFIED_NAME"


def run_self_test() -> None:
    require(rendered_name("Alpha", 0) == "Alpha", "SELF_TEST_NUMBER_ZERO")
    require(rendered_name("Alpha", 1) == "Alpha_0", "SELF_TEST_NUMBER_ONE")
    require(rendered_name("Alpha", 257) == "Alpha_256", "SELF_TEST_NUMBER_257")
    require(classify_prefix("EExample", "EExample::First") == "EXACT_ENUM_SCOPE",
            "SELF_TEST_EXACT_PREFIX")
    require(classify_prefix("EExample", "None") == "COMMON_SENTINEL_OR_BOUND",
            "SELF_TEST_SENTINEL")
    print("CP99_SELF_TEST=PASS")


def main() -> None:
    run_self_test()
    for path in (CP91_REPORT, CP92_EXPORT, CP96_INVENTORY):
        require(path.is_file(), f"INPUT_NOT_FOUND={path}")

    require(CP92_EXPORT.stat().st_size == CP92_BYTES,
            f"CP92_SIZE_MISMATCH={CP92_EXPORT.stat().st_size}")
    cp92_sha = sha256_file(CP92_EXPORT)
    require(cp92_sha == CP92_SHA256, f"CP92_SHA256_MISMATCH={cp92_sha}")
    require(CP96_INVENTORY.stat().st_size == CP96_BYTES,
            f"CP96_SIZE_MISMATCH={CP96_INVENTORY.stat().st_size}")
    cp96_sha = sha256_file(CP96_INVENTORY)
    require(cp96_sha == CP96_SHA256, f"CP96_SHA256_MISMATCH={cp96_sha}")

    cp91_selected = parse_cp91_selected(CP91_REPORT)
    cp92_rows = read_jsonl(CP92_EXPORT)
    cp96_rows = read_jsonl(CP96_INVENTORY)
    require(len(cp92_rows) == EXPECTED_ENUMS, f"CP92_ROW_COUNT={len(cp92_rows)}")
    require(len(cp96_rows) == EXPECTED_ENUMS, f"CP96_ROW_COUNT={len(cp96_rows)}")

    cp92_by_name = {row.get("enum"): row for row in cp92_rows}
    cp96_by_name = {row.get("enum"): row for row in cp96_rows}
    require(len(cp92_by_name) == EXPECTED_ENUMS, "CP92_DUPLICATE_ENUM_NAMES")
    require(len(cp96_by_name) == EXPECTED_ENUMS, "CP96_DUPLICATE_ENUM_NAMES")
    require(set(cp92_by_name) == set(cp96_by_name), "CP92_CP96_ENUM_SET_MISMATCH")

    class_counts = collections.Counter()
    cpp_form_counts = collections.Counter()
    cpp_type_status_counts = collections.Counter()
    pair_status_counts = collections.Counter()
    prefix_counts = collections.Counter()
    prefix_by_form = collections.Counter()
    prefix_examples = []
    fname_number_counts = collections.Counter()
    duplicate_value_rows = 0
    duplicate_value_occurrences = 0
    negative_value_rows = 0
    negative_values = 0
    outside_int32_rows = 0
    outside_int32_values = 0
    nonsequential_rows = 0
    all_zero_value_rows = 0
    total_entries = 0
    pair_rows = 0
    lossless_rows = 0
    lossless_entries = 0
    rendered_name_count = 0
    fname_identity_count = 0
    value_min = None
    value_max = None
    fname_identity_set = set()
    rendered_identity_set = set()
    sample_cross_checks = []

    for row_index, cp92 in enumerate(cp92_rows, 1):
        enum_name = cp92.get("enum")
        cp96 = cp96_by_name[enum_name]
        require(strip_cp96_derivations(cp96) == cp92,
                f"ROW_{row_index}_CP96_NOT_LOSSLESS")
        cp96_entries = cp96.get("entries")
        require(isinstance(cp96_entries, list),
                f"ROW_{row_index}_CP96_ENTRIES_NOT_LIST")
        require(len(cp96_entries) == len(cp92.get("entries", [])),
                f"ROW_{row_index}_CP96_ENTRY_COUNT_MISMATCH")
        lossless_rows += 1

        class_name = cp92.get("class")
        cpp_form_raw = cp92.get("cpp_form_raw")
        cpp_form = cp92.get("cpp_form")
        pair_status = cp92.get("pair_array_status")
        entries = cp92.get("entries")
        require(isinstance(enum_name, str) and enum_name,
                f"ROW_{row_index}_INVALID_ENUM_NAME")
        require(class_name in {"Enum", "UserDefinedEnum"},
                f"ROW_{row_index}_INVALID_CLASS={class_name!r}")
        require(CPP_FORMS.get(cpp_form_raw) == cpp_form,
                f"ROW_{row_index}_CPP_FORM_MISMATCH")
        require(isinstance(entries, list), f"ROW_{row_index}_ENTRIES_NOT_LIST")
        require(type(cp92.get("names_array_num")) is int
                and type(cp92.get("names_array_max")) is int,
                f"ROW_{row_index}_TARRAY_COUNTS_NOT_INTEGER")
        num = cp92["names_array_num"]
        maximum = cp92["names_array_max"]
        require(0 <= num <= maximum, f"ROW_{row_index}_INVALID_TARRAY_NUM_MAX")
        require(num == len(entries), f"ROW_{row_index}_ENTRY_COUNT_MISMATCH")
        data_pointer = cp92.get("names_array_data")
        require(isinstance(data_pointer, str) and data_pointer.startswith("0x"),
                f"ROW_{row_index}_INVALID_TARRAY_DATA_POINTER")

        class_counts[class_name] += 1
        cpp_form_counts[cpp_form] += 1
        cpp_type_status_counts[cp92.get("cpp_type_status")] += 1
        pair_status_counts[pair_status] += 1

        if num == 0:
            require(pair_status == "EMPTY_ARRAY",
                    f"ROW_{row_index}_EMPTY_ARRAY_STATUS={pair_status}")
            require(entries == [], f"ROW_{row_index}_EMPTY_ARRAY_HAS_ENTRIES")
            continue

        require(pair_status == "ALL_PAIR_NAMES_VALID",
                f"ROW_{row_index}_PAIR_STATUS={pair_status}")
        require(int(data_pointer, 16) != 0,
                f"ROW_{row_index}_NONEMPTY_ARRAY_NULL_POINTER")
        require((int(data_pointer, 16) & 7) == 0,
                f"ROW_{row_index}_TARRAY_DATA_UNALIGNED")
        pair_rows += 1
        total_entries += num

        row_values = []
        row_rendered = set()
        for entry_index, entry in enumerate(entries):
            require(isinstance(entry, dict),
                    f"ROW_{row_index}_ENTRY_{entry_index}_NOT_OBJECT")
            base_name = entry.get("name")
            entry_id = entry.get("entry_id")
            number = entry.get("fname_number_raw")
            value = entry.get("value_signed")
            require(isinstance(base_name, str) and base_name,
                    f"ROW_{row_index}_ENTRY_{entry_index}_EMPTY_NAME")
            require(all(ch.isprintable() or ch in "\t\r\n" for ch in base_name),
                    f"ROW_{row_index}_ENTRY_{entry_index}_NONPRINTABLE_NAME")
            require(entry.get("name_status") == "OK",
                    f"ROW_{row_index}_ENTRY_{entry_index}_NAME_STATUS")
            require(type(entry_id) is int and 0 <= entry_id <= 0xFFFFFFFF,
                    f"ROW_{row_index}_ENTRY_{entry_index}_FNAME_ID")
            require(type(number) is int and 0 <= number <= 0xFFFFFFFF,
                    f"ROW_{row_index}_ENTRY_{entry_index}_FNAME_NUMBER")
            require(type(value) is int and -(1 << 63) <= value < (1 << 63),
                    f"ROW_{row_index}_ENTRY_{entry_index}_INT64_RANGE")
            require(entry.get("index") == entry_index,
                    f"ROW_{row_index}_ENTRY_{entry_index}_INDEX")
            expected_hex = f"0x{(value & 0xFFFFFFFFFFFFFFFF):016X}"
            require(entry.get("value_hex") == expected_hex,
                    f"ROW_{row_index}_ENTRY_{entry_index}_VALUE_HEX")
            expected_display = rendered_name(base_name, number)
            cp96_entry = cp96_entries[entry_index]
            require(cp96_entry.get("fname_display_name_candidate") == expected_display,
                    f"ROW_{row_index}_ENTRY_{entry_index}_DISPLAY_NAME")
            require(cp96_entry.get("fname_display_suffix_candidate")
                    == (None if number == 0 else number - 1),
                    f"ROW_{row_index}_ENTRY_{entry_index}_DISPLAY_SUFFIX")

            prefix_class = classify_prefix(enum_name, base_name)
            prefix_counts[prefix_class] += 1
            prefix_by_form[(cpp_form, prefix_class)] += 1
            if prefix_class != "EXACT_ENUM_SCOPE" and len(prefix_examples) < 30:
                prefix_examples.append(
                    f"{enum_name} [{cpp_form}]: {base_name!r} => {prefix_class}"
                )

            rendered_identity = (enum_name, expected_display)
            fname_identity = (enum_name, entry_id, number)
            require(rendered_identity not in row_rendered,
                    f"ROW_{row_index}_RENDERED_NAME_COLLISION={expected_display}")
            require(fname_identity not in fname_identity_set,
                    f"ROW_{row_index}_DUPLICATE_FNAME_IDENTITY={entry_id}:{number}")
            row_rendered.add(rendered_identity)
            fname_identity_set.add(fname_identity)
            rendered_identity_set.add(rendered_identity)
            fname_number_counts[number] += 1
            row_values.append(value)
            lossless_entries += 1
            if value_min is None or value < value_min:
                value_min = value
            if value_max is None or value > value_max:
                value_max = value
            if value < 0:
                negative_values += 1
            if not (-(1 << 31) <= value < (1 << 31)):
                outside_int32_values += 1

        rendered_name_count += len(row_rendered)
        fname_identity_count += num
        if row_values != list(range(num)):
            nonsequential_rows += 1
        counts = collections.Counter(row_values)
        duplicate_counts = [count for count in counts.values() if count > 1]
        if duplicate_counts:
            duplicate_value_rows += 1
            duplicate_value_occurrences += sum(count - 1 for count in duplicate_counts)
        if any(value < 0 for value in row_values):
            negative_value_rows += 1
        if any(not (-(1 << 31) <= value < (1 << 31)) for value in row_values):
            outside_int32_rows += 1
        if row_values and all(value == 0 for value in row_values):
            all_zero_value_rows += 1

    require(lossless_rows == EXPECTED_ENUMS, f"LOSSLESS_ROWS={lossless_rows}")
    require(pair_rows == EXPECTED_PAIR_ROWS, f"PAIR_ROWS={pair_rows}")
    require(total_entries == EXPECTED_ENTRIES, f"TOTAL_ENTRIES={total_entries}")
    require(lossless_entries == EXPECTED_ENTRIES, f"LOSSLESS_ENTRIES={lossless_entries}")
    require(rendered_name_count == EXPECTED_ENTRIES, "RENDERED_NAME_COUNT")
    require(fname_identity_count == EXPECTED_ENTRIES, "FNAME_IDENTITY_COUNT")
    require(len(rendered_identity_set) == EXPECTED_ENTRIES, "RENDERED_NAME_SET_COUNT")
    require(len(fname_identity_set) == EXPECTED_ENTRIES, "FNAME_IDENTITY_SET_COUNT")
    require(dict(pair_status_counts) == {
        "ALL_PAIR_NAMES_VALID": 3241, "EMPTY_ARRAY": 2
    }, f"PAIR_STATUS_COUNTS={dict(pair_status_counts)}")
    require(dict(class_counts) == {"Enum": 3232, "UserDefinedEnum": 11},
            f"CLASS_COUNTS={dict(class_counts)}")
    require(dict(cpp_form_counts) == {
        "EnumClass": 2658, "Namespaced": 258, "Regular": 327
    }, f"CPP_FORM_COUNTS={dict(cpp_form_counts)}")
    require(duplicate_value_rows == 31 and duplicate_value_occurrences == 51,
            "DUPLICATE_NUMERIC_VALUE_AUDIT")
    require(negative_value_rows == 12 and negative_values == 12,
            "NEGATIVE_VALUE_AUDIT")
    require(outside_int32_rows == 4 and outside_int32_values == 35,
            "INT32_OUTLIER_AUDIT")
    require(sum(fname_number_counts.values()) == EXPECTED_ENTRIES,
            "FNAME_NUMBER_POPULATION")

    for enum_name in sorted(SELECTED):
        cp91 = cp91_selected[enum_name]
        cp92 = cp92_by_name[enum_name]
        raw = bytes.fromhex(cp91.get("raw_window_hex", ""))
        require(len(raw) == 0x40, f"{enum_name}_CP91_RAW_WINDOW_SIZE")
        data, num, maximum = struct.unpack_from("<QII", raw, 0x10)
        cpp_form_raw = struct.unpack_from("<I", raw, 0x20)[0]
        flags_raw = struct.unpack_from("<I", raw, 0x24)[0]
        display_fn_raw = struct.unpack_from("<Q", raw, 0x28)[0]
        require(f"0x{data:X}" == cp92["names_array_data"],
                f"{enum_name}_RAW_TARRAY_POINTER_MISMATCH")
        require(num == cp92["names_array_num"] and maximum == cp92["names_array_max"],
                f"{enum_name}_RAW_TARRAY_COUNT_MISMATCH")
        require(cpp_form_raw == cp92["cpp_form_raw"],
                f"{enum_name}_RAW_CPP_FORM_MISMATCH")
        require(flags_raw == cp92["enum_flags_candidate_raw"],
                f"{enum_name}_RAW_FLAGS_MISMATCH")
        require(f"0x{display_fn_raw:X}" == cp92["enum_display_name_fn_candidate_raw"],
                f"{enum_name}_RAW_DISPLAY_FN_MISMATCH")
        sample_cross_checks.append(
            f"{enum_name}: raw +0x40 TArray header matches CP92 "
            f"(data=0x{data:X}, num={num}, max={maximum})"
        )

    prefix_by_form_summary = {
        f"{form}|{kind}": count
        for (form, kind), count in sorted(prefix_by_form.items())
    }

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    tag = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"SilverPalace_UEnum_Export_Readiness_CP99_{tag}.txt"
    require(not report_path.exists(), f"REFUSING_TO_OVERWRITE={report_path}")

    lines = [
        "SILVER PALACE UENUM EXPORT READINESS AUDIT — CP99",
        "=================================================",
        f"CP91_REPORT={CP91_REPORT}",
        f"CP91_REPORT_BYTES={CP91_REPORT.stat().st_size}",
        f"CP92_EXPORT={CP92_EXPORT}",
        f"CP92_BYTES={CP92_EXPORT.stat().st_size}",
        f"CP92_SHA256={cp92_sha}",
        f"CP96_INVENTORY={CP96_INVENTORY}",
        f"CP96_BYTES={CP96_INVENTORY.stat().st_size}",
        f"CP96_SHA256={cp96_sha}",
        "",
        "FULL_POPULATION_STRUCTURE_AND_PRESERVATION",
        f"ENUM_ROWS={lossless_rows}",
        f"ENUM_CLASSES={dict(sorted(class_counts.items()))}",
        f"CPP_FORMS={dict(sorted(cpp_form_counts.items()))}",
        f"PAIR_ARRAY_STATUSES={dict(sorted(pair_status_counts.items()))}",
        f"NONEMPTY_ARRAYS={pair_rows}",
        f"EMPTY_ARRAYS={EXPECTED_ENUMS - pair_rows}",
        f"ENTRY_RECORDS={total_entries}",
        f"CP92_TO_CP96_LOSSLESS_ROWS={lossless_rows}",
        f"CP92_TO_CP96_LOSSLESS_ENTRIES={lossless_entries}",
        f"UNIQUE_RENDERED_NAMES_WITHIN_ENUM={rendered_name_count}",
        f"UNIQUE_FNAME_IDENTITY_PAIRS_WITHIN_ENUM={fname_identity_count}",
        "ALL_NONEMPTY_ARRAYS_HAVE_VALID_FNAME_NAMES=YES",
        "ALL_NONEMPTY_TARRAY_DATA_POINTERS_NONZERO_AND_8_BYTE_ALIGNED=YES",
        "EMPTY_ARRAY_DATA_POINTERS=RETAINED_WITHOUT_ASSUMING_NULL",
        "ALL_TARRAY_NUM_VALUES_EQUAL_DECODED_ENTRY_COUNTS=YES",
        "",
        "MEMBER_NAME_PREFIX_AUDIT",
        f"PREFIX_CLASS_COUNTS={dict(sorted(prefix_counts.items()))}",
        f"PREFIX_BY_CPP_FORM={prefix_by_form_summary}",
        "The exact EnumName:: prefix is measured, not required for every member.",
        "Unqualified names and common sentinels such as None are retained, not treated as corruption.",
        "PREFIX_NONMATCH_EXAMPLES",
        *prefix_examples,
        "",
        "RAW_NUMERIC_VALUE_SANITY",
        f"RAW_SIGNED_INT64_MIN={value_min}",
        f"RAW_SIGNED_INT64_MAX={value_max}",
        f"ROWS_WITH_NONSEQUENTIAL_VALUES={nonsequential_rows}",
        f"ROWS_WITH_DUPLICATE_NUMERIC_VALUES={duplicate_value_rows}",
        f"DUPLICATE_NUMERIC_VALUE_OCCURRENCES={duplicate_value_occurrences}",
        f"ROWS_WITH_NEGATIVE_VALUES={negative_value_rows}",
        f"NEGATIVE_VALUES={negative_values}",
        f"ROWS_WITH_VALUES_OUTSIDE_INT32={outside_int32_rows}",
        f"VALUES_OUTSIDE_INT32={outside_int32_values}",
        f"ROWS_WITH_ALL_ZERO_VALUES={all_zero_value_rows}",
        f"FNAME_NUMBER_COUNTS={dict(sorted(fname_number_counts.items()))}",
        "INT64_RANGE_AND_HEX_REPRESENTATION=VALID_FOR_ALL_ENTRIES",
        "NONSEQUENTIAL_DUPLICATE_NEGATIVE_AND_WIDE_VALUES_ARE_PRESERVED_AS_RAW_ENUM_VALUES",
        "",
        "RAW_MEMORY_HEADER_CROSS_CHECK",
        "CP91_STORED_RAW_WINDOW_RANGE=UEnum_PLUS_0x30_THROUGH_PLUS_0x6F",
        "CP91_RAW_TARRAY_HEADER_OFFSET_WITHIN_WINDOW=0x10 (UEnum +0x40)",
        f"CP91_SELECTED_RAW_WINDOWS_CROSS_CHECKED={len(sample_cross_checks)}",
        *sample_cross_checks,
        "",
        "PAIR_LAYOUT_DECISION",
        "CP92_DECODER_CONTRACT=16_BYTE_STRIDE; FIRST_8_BYTES_ARE_TWO_UINT32_FNAME_WORDS; NEXT_8_BYTES_ARE_SIGNED_INT64",
        "The CP92 extraction decoded all 20,434 entries using this contract; CP96 preserved every source entry.",
        "Five independently saved CP91 raw object windows confirm the +0x40 TArray header and counts.",
        "The saved exports do not contain a second raw byte slice for every individual pair; all-row validation therefore verifies the extraction outputs and their invariants, not a second independent byte-for-byte memory decode.",
        "TPAIR_LAYOUT_FOR_PRACTICAL_SDK_EXPORT=CONFIRMED",
        "TPAIR_BYTE_LAYOUT_INDEPENDENTLY_REDECODED_FROM_RAW_BYTES_FOR_ALL_ROWS=NO_RAW_PAIR_SLICES_RETAINED",
        "",
        "UNKNOWN_FIELDS_AND_SCOPE",
        "UEnum +0x54, +0x58, +0x60 remain UNKNOWN/CANDIDATE and are not required for this export.",
        "UnderlyingType remains UNKNOWN and is not required for this export.",
        "No engine-version assumption is made.",
        "No core dump, SQLite database, live process, or IDA database is opened or modified.",
        "",
        "CP99_STATUS=PASS",
    ]
    report_text = "\n".join(lines) + "\n"
    with report_path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(report_text)

    print(report_text, end="")
    print(f"CP99_REPORT_PATH={report_path}")
    print(f"CP99_REPORT_BYTES={report_path.stat().st_size}")
    print("CP99_FINAL_STATUS=PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        raise SystemExit(f"CP99_FINAL_STATUS=FAIL ERROR={type(exc).__name__}: {exc}")
