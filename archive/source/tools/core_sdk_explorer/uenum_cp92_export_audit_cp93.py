#!/usr/bin/env python3
from __future__ import annotations

import collections
import gzip
import hashlib
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
INPUT_PATH = ROOT / "archive" / "data" / "SilverPalace_UEnum_TArray_FName_Int64_CP92_20261224_095534_38797.jsonl_1a3c79bbfc2738107dc1f4f7ff04489e3b83509c.gz"
REPORT_DIR = ROOT / "archive" / "reports"
EXPECTED_BYTES = 454544
EXPECTED_SHA256 = "5c0251d4f821cd9772cdabd6e35e4feedbd8096a2def2c3e4734b4fe1fd1fd04"
EXPECTED_ROWS = 3243
EXPECTED_PAIR_ROWS = 3241
EXPECTED_PAIR_ENTRIES = 20434
CPP_FORMS = {0: "Regular", 1: "Namespaced", 2: "EnumClass"}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_int(value: object) -> bool:
    return type(value) is int


def is_power_of_two(value: int) -> bool:
    return value > 0 and (value & (value - 1)) == 0


def is_max_label(name: str) -> bool:
    leaf = name.rsplit("::", 1)[-1]
    return leaf == "MAX" or leaf.endswith("_MAX") or leaf.endswith("_Max")


def load_rows(path: Path) -> list[dict]:
    rows = []
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            require(bool(line.strip()), f"EMPTY_JSONL_LINE={line_number}")
            item = json.loads(line)
            require(isinstance(item, dict), f"ROW_NOT_OBJECT={line_number}")
            rows.append(item)
    return rows


def analyze(rows: list[dict]) -> list[str]:
    require(len(rows) == EXPECTED_ROWS, f"ROW_COUNT_MISMATCH={len(rows)}")

    class_counts = collections.Counter()
    form_counts = collections.Counter()
    cpp_status_counts = collections.Counter()
    array_status_counts = collections.Counter()
    fname_number_counts = collections.Counter()
    enum_flags_counts = collections.Counter()
    display_fn_counts = collections.Counter()
    names_num_counts = collections.Counter()
    names_max_counts = collections.Counter()

    total_entries = 0
    total_negative = 0
    total_non_int32 = 0
    total_nonzero_fname_numbers = 0
    total_duplicate_value_occurrences = 0
    total_duplicate_name_occurrences = 0
    cpp_exact_matches = 0
    cpp_comparable_rows = 0
    cpp_form_shape_matches = 0
    cpp_form_comparable_rows = 0

    rows_all_int32 = 0
    rows_all_abs_le_1m = 0
    rows_sequential = 0
    rows_all_powers_of_two = 0
    rows_with_duplicate_values = []
    rows_with_non_int32 = []
    rows_over_1m = []
    rows_with_negative = []
    bitflag_pattern_candidates = []
    selected = {}
    seen_enum_names = collections.Counter()

    for row_number, row in enumerate(rows, 1):
        for key in ("enum", "class", "cpp_form", "cpp_type_status", "pair_array_status", "entries"):
            require(key in row, f"ROW_{row_number}_MISSING={key}")

        enum_name = row["enum"]
        require(isinstance(enum_name, str) and enum_name, f"ROW_{row_number}_INVALID_ENUM")
        require(isinstance(row["class"], str), f"ROW_{row_number}_INVALID_CLASS")
        seen_enum_names[enum_name] += 1
        class_counts[row["class"]] += 1
        cpp_status_counts[row["cpp_type_status"]] += 1
        array_status_counts[row["pair_array_status"]] += 1

        form_raw = row.get("cpp_form_raw")
        require(is_int(form_raw) and form_raw in CPP_FORMS, f"ROW_{row_number}_INVALID_CPP_FORM_RAW")
        require(row["cpp_form"] == CPP_FORMS[form_raw], f"ROW_{row_number}_CPP_FORM_MISMATCH")
        form_counts[row["cpp_form"]] += 1

        flags_raw = row.get("enum_flags_candidate_raw")
        require(is_int(flags_raw) and 0 <= flags_raw <= 0xFFFFFFFF,
                f"ROW_{row_number}_INVALID_ENUM_FLAGS_CANDIDATE")
        enum_flags_counts[flags_raw] += 1

        display_fn_raw = row.get("enum_display_name_fn_candidate_raw")
        require(isinstance(display_fn_raw, str) and display_fn_raw.startswith("0x"),
                f"ROW_{row_number}_INVALID_DISPLAY_FN_CANDIDATE")
        display_fn_counts[int(display_fn_raw, 16)] += 1

        cpp_type = row.get("cpp_type")
        if isinstance(cpp_type, str):
            cpp_comparable_rows += 1
            if cpp_type == enum_name:
                cpp_exact_matches += 1
            form = row["cpp_form"]
            shape_match = (
                (form == "Namespaced" and "::" in cpp_type)
                or (form in ("Regular", "EnumClass") and "::" not in cpp_type)
            )
            cpp_form_comparable_rows += 1
            if shape_match:
                cpp_form_shape_matches += 1

        num = row.get("names_array_num")
        maximum = row.get("names_array_max")
        require(is_int(num) and is_int(maximum) and 0 <= num <= maximum,
                f"ROW_{row_number}_INVALID_TARRAY_COUNTS")
        names_num_counts[num] += 1
        names_max_counts[maximum] += 1

        entries = row["entries"]
        require(isinstance(entries, list), f"ROW_{row_number}_ENTRIES_NOT_LIST")

        if row["pair_array_status"] == "EMPTY_ARRAY":
            require(num == 0 and len(entries) == 0,
                    f"ROW_{row_number}_EMPTY_ARRAY_CONTRACT_FAILED")
            continue

        require(row["pair_array_status"] == "ALL_PAIR_NAMES_VALID",
                f"ROW_{row_number}_UNEXPECTED_PAIR_STATUS={row['pair_array_status']}")
        require(num == len(entries), f"ROW_{row_number}_ENTRY_COUNT_MISMATCH")
        require(row.get("pair_names_valid") is True,
                f"ROW_{row_number}_PAIR_NAMES_NOT_VALID")

        values = []
        entry_names = []
        non_sentinel_values = []
        row_negative = False
        row_non_int32 = False
        row_over_1m = False

        for index, entry in enumerate(entries):
            require(isinstance(entry, dict), f"ROW_{row_number}_ENTRY_{index}_NOT_OBJECT")
            require(entry.get("index") == index, f"ROW_{row_number}_ENTRY_INDEX_MISMATCH")
            entry_id = entry.get("entry_id")
            fname_number = entry.get("fname_number_raw")
            value = entry.get("value_signed")
            name = entry.get("name")
            value_hex = entry.get("value_hex")

            require(is_int(entry_id) and 0 <= entry_id <= 0xFFFFFFFF,
                    f"ROW_{row_number}_ENTRY_{index}_INVALID_FNAME_ID")
            require(is_int(fname_number) and 0 <= fname_number <= 0xFFFFFFFF,
                    f"ROW_{row_number}_ENTRY_{index}_INVALID_FNAME_NUMBER")
            require(entry.get("name_status") == "OK",
                    f"ROW_{row_number}_ENTRY_{index}_NAME_STATUS")
            require(isinstance(name, str) and name,
                    f"ROW_{row_number}_ENTRY_{index}_INVALID_NAME")
            require(is_int(value) and -(1 << 63) <= value < (1 << 63),
                    f"ROW_{row_number}_ENTRY_{index}_INVALID_INT64")
            expected_hex = f"0x{value & 0xFFFFFFFFFFFFFFFF:016X}"
            require(value_hex == expected_hex,
                    f"ROW_{row_number}_ENTRY_{index}_VALUE_HEX_MISMATCH")

            fname_number_counts[fname_number] += 1
            if fname_number != 0:
                total_nonzero_fname_numbers += 1

            values.append(value)
            entry_names.append(name)
            if not is_max_label(name):
                non_sentinel_values.append(value)

            if value < 0:
                total_negative += 1
                row_negative = True
            if not -(1 << 31) <= value < (1 << 31):
                total_non_int32 += 1
                row_non_int32 = True
            if abs(value) > 1_000_000:
                row_over_1m = True

        total_entries += len(entries)

        unique_values = len(set(values))
        unique_names = len(set(entry_names))
        duplicate_values = len(values) - unique_values
        duplicate_names = len(entry_names) - unique_names
        total_duplicate_value_occurrences += duplicate_values
        total_duplicate_name_occurrences += duplicate_names

        if duplicate_values:
            rows_with_duplicate_values.append((enum_name, duplicate_values, len(values)))
        if duplicate_names:
            rows_with_duplicate_names = True
        else:
            rows_with_duplicate_names = False
        if row_non_int32:
            rows_with_non_int32.append((enum_name, min(values), max(values)))
        if row_over_1m:
            rows_over_1m.append((enum_name, min(values), max(values)))
        if row_negative:
            rows_with_negative.append((enum_name, min(values), max(values)))

        if all(-(1 << 31) <= value < (1 << 31) for value in values):
            rows_all_int32 += 1
        if all(abs(value) <= 1_000_000 for value in values):
            rows_all_abs_le_1m += 1
        if values == list(range(len(values))):
            rows_sequential += 1
        if values and all(is_power_of_two(value) for value in values):
            rows_all_powers_of_two += 1

        nonzero_non_sentinel = [value for value in non_sentinel_values if value != 0]
        if len(nonzero_non_sentinel) >= 2 and all(
            is_power_of_two(value) for value in nonzero_non_sentinel
        ):
            bitflag_pattern_candidates.append(enum_name)

        if enum_name in {
            "EComponentPhysicsStateChange",
            "EConstraintType",
            "EControlRigDrawHierarchyMode",
            "EPhysBodyOp",
            "EStreamingSourcePriority",
        }:
            selected[enum_name] = {
                "count": len(values),
                "values": values,
                "names": entry_names,
                "duplicates": duplicate_values,
                "cpp_form": row["cpp_form"],
                "cpp_type": cpp_type,
            }

    require(total_entries == EXPECTED_PAIR_ENTRIES,
            f"PAIR_ENTRY_TOTAL_MISMATCH={total_entries}")
    require(sum(1 for value in array_status_counts.values()) == EXPECTED_ROWS,
            "ARRAY_STATUS_ROW_TOTAL_MISMATCH")
    require(array_status_counts == {
        "ALL_PAIR_NAMES_VALID": EXPECTED_PAIR_ROWS,
        "EMPTY_ARRAY": EXPECTED_ROWS - EXPECTED_PAIR_ROWS,
    }, f"PAIR_STATUS_CONTRACT_CHANGED={dict(array_status_counts)}")

    lines = [
        "SILVER PALACE UENUM CP92 EXPORT AUDIT — CP93",
        "============================================",
        f"INPUT_PATH={INPUT_PATH}",
        f"INPUT_BYTES={INPUT_PATH.stat().st_size}",
        f"INPUT_SHA256={sha256_file(INPUT_PATH)}",
        f"JSONL_ROWS={len(rows)}",
        f"UENUM_CLASS_COUNTS={dict(class_counts)}",
        f"CPP_FORM_COUNTS={dict(form_counts)}",
        f"CPP_TYPE_STATUS_COUNTS={dict(cpp_status_counts)}",
        f"CPP_TYPE_EXACT_OBJECT_NAME_MATCHES={cpp_exact_matches}/{cpp_comparable_rows}",
        f"CPP_FORM_AND_CPP_TYPE_SHAPE_MATCHES={cpp_form_shape_matches}/{cpp_form_comparable_rows}",
        f"PAIR_ARRAY_STATUS_COUNTS={dict(array_status_counts)}",
        f"PAIR_ENTRIES_VALIDATED={total_entries}",
        f"TARRAY_NUM_COUNTS={dict(names_num_counts.most_common(24))}",
        f"TARRAY_MAX_COUNTS={dict(names_max_counts.most_common(24))}",
        f"FNAME_NUMBER_RAW_COUNTS={dict(fname_number_counts)}",
        f"FNAME_NUMBER_NONZERO_ENTRIES={total_nonzero_fname_numbers}",
        f"ENUM_FLAGS_CANDIDATE_RAW_COUNTS={dict(enum_flags_counts)}",
        f"DISPLAY_NAME_FN_CANDIDATE_RAW_COUNTS={dict(display_fn_counts.most_common(12))}",
        f"DUPLICATE_ENUM_OBJECT_NAMES={sum(count - 1 for count in seen_enum_names.values() if count > 1)}",
        f"ROWS_ALL_VALUES_INT32={rows_all_int32}/{EXPECTED_PAIR_ROWS}",
        f"ROWS_ALL_VALUES_ABS_LE_1M={rows_all_abs_le_1m}/{EXPECTED_PAIR_ROWS}",
        f"ROWS_WITH_NEGATIVE_VALUES={len(rows_with_negative)}",
        f"TOTAL_NEGATIVE_VALUES={total_negative}",
        f"ROWS_WITH_VALUES_OUTSIDE_INT32={len(rows_with_non_int32)}",
        f"TOTAL_VALUES_OUTSIDE_INT32={total_non_int32}",
        f"ROWS_WITH_ABS_VALUE_OVER_1M={len(rows_over_1m)}",
        f"ROWS_VALUES_SEQUENTIAL_ZERO_BASED={rows_sequential}/{EXPECTED_PAIR_ROWS}",
        f"ROWS_VALUES_ALL_POSITIVE_POWERS_OF_TWO={rows_all_powers_of_two}/{EXPECTED_PAIR_ROWS}",
        f"ROWS_WITH_DUPLICATE_NUMERIC_VALUES={len(rows_with_duplicate_values)}",
        f"DUPLICATE_NUMERIC_VALUE_OCCURRENCES={total_duplicate_value_occurrences}",
        f"DUPLICATE_ENTRY_NAME_OCCURRENCES={total_duplicate_name_occurrences}",
        f"BITFLAG_PATTERN_CANDIDATES_NONZERO_POWER_VALUES={bitflag_pattern_candidates[:40]}",
        "NUMERIC_SEMANTICS=RAW_INT64_OBSERVATIONS_ONLY",
        "FNAME_NUMBER_SEMANTICS=RAW_SECOND_FNAME_WORD_ONLY",
        "ENUM_FLAGS_OFFSET_SEMANTICS=UNCONFIRMED_CANDIDATE",
        "TARRAY_TPAIR_LAYOUT=CP92_MEMORY_READ_CORROBORATED_NOT_INDEPENDENTLY_REPROBED",
        "",
        "OUTLIER_ENUMS_OUTSIDE_INT32",
    ]
    lines.extend(f"{name}: min={minimum} max={maximum}"
                 for name, minimum, maximum in rows_with_non_int32)
    lines.extend(["", "ENUMS_WITH_ABS_VALUE_OVER_1M"])
    lines.extend(f"{name}: min={minimum} max={maximum}"
                 for name, minimum, maximum in rows_over_1m)
    lines.extend(["", "ENUMS_WITH_NEGATIVE_VALUES"])
    lines.extend(f"{name}: min={minimum} max={maximum}"
                 for name, minimum, maximum in rows_with_negative)
    lines.extend(["", "ENUMS_WITH_DUPLICATE_NUMERIC_VALUES"])
    lines.extend(f"{name}: duplicate_occurrences={duplicates} entries={count}"
                 for name, duplicates, count in rows_with_duplicate_values)
    lines.extend(["", "SELECTED_ENUMS"])
    for name in sorted(selected):
        item = selected[name]
        lines.append(
            f"{name}: cpp_form={item['cpp_form']} cpp_type={item['cpp_type']!r} "
            f"entries={item['count']} duplicates={item['duplicates']}"
        )
        lines.append(f"  VALUES={item['values']}")
        lines.append(f"  NAMES={item['names']}")
    lines.extend([
        "",
        "LIMITS",
        "This script reads only the committed CP92 JSONL export.",
        "It does not open the core dump, SQLite databases, IDA or a live process.",
        "It does not modify the CP92 export or any source database.",
        "This audit checks export consistency and value patterns; it does not prove SDK member names or enum-value semantics.",
        "CP93_STATUS=PASS",
    ])
    return lines


def main() -> None:
    require(INPUT_PATH.is_file(), f"CP92_EXPORT_NOT_FOUND={INPUT_PATH}")
    require(INPUT_PATH.stat().st_size == EXPECTED_BYTES,
            f"CP92_EXPORT_SIZE_MISMATCH={INPUT_PATH.stat().st_size}")
    actual_sha256 = sha256_file(INPUT_PATH)
    require(actual_sha256 == EXPECTED_SHA256,
            f"CP92_EXPORT_SHA256_MISMATCH={actual_sha256}")

    rows = load_rows(INPUT_PATH)
    lines = analyze(rows)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    tag = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"SilverPalace_UEnum_CP92_Export_Audit_CP93_{tag}.txt"
    require(not report_path.exists(), f"REFUSING_TO_OVERWRITE={report_path}")

    report_text = "\n".join(lines) + "\n"
    with report_path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(report_text)

    print(report_text, end="")
    print(f"CP93_REPORT_PATH={report_path}")
    print(f"CP93_REPORT_BYTES={report_path.stat().st_size}")
    print("CP93_FINAL_STATUS=PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        raise SystemExit(f"CP93_FINAL_STATUS=FAIL ERROR={exc}")
