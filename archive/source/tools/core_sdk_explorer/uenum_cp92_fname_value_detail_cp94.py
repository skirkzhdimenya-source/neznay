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
EXPECTED_ENTRIES = 20434
INT32_MIN = -(1 << 31)
INT32_MAX = (1 << 31) - 1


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


def is_sentinel_name(name: str) -> bool:
    leaf = name.rsplit("::", 1)[-1]
    return leaf == "MAX" or leaf.endswith("_MAX") or leaf.endswith("_Max")


def load_rows(path: Path) -> list[dict]:
    rows = []
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            require(bool(line.strip()), f"EMPTY_JSONL_LINE={line_number}")
            row = json.loads(line)
            require(isinstance(row, dict), f"ROW_NOT_OBJECT={line_number}")
            rows.append(row)
    return rows


def entry_text(entry: dict) -> str:
    value = entry["value_signed"]
    return (
        f"{entry['name']!r} "
        f"[entry_id=0x{entry['entry_id']:08X}, "
        f"fname_number_raw={entry['fname_number_raw']}, "
        f"value={value}, value_hex=0x{value & 0xFFFFFFFFFFFFFFFF:016X}]"
    )


def classify_base_name_group(entries: list[dict]) -> str:
    identities = {
        (item["entry_id"], item["fname_number_raw"])
        for item in entries
    }
    ids = {item["entry_id"] for item in entries}
    numbers = {item["fname_number_raw"] for item in entries}
    if len(identities) == 1:
        return "EXACT_FNAME_IDENTITY_REPEATED"
    if len(ids) == 1 and len(numbers) > 1:
        return "SAME_NAMEPOOL_ID_DIFFERENT_NUMBER"
    if len(ids) > 1 and len(numbers) == 1:
        return "SAME_BASE_TEXT_DIFFERENT_NAMEPOOL_ID"
    return "MIXED_NAMEPOOL_ID_AND_NUMBER"


def analyze(rows: list[dict]) -> list[str]:
    require(len(rows) == EXPECTED_ROWS, f"ROW_COUNT_MISMATCH={len(rows)}")

    class_counts = collections.Counter()
    array_status_counts = collections.Counter()
    fname_number_counts = collections.Counter()
    flags_counts = collections.Counter()
    display_fn_counts = collections.Counter()

    nonzero_fname_entries = []
    duplicate_base_groups = []
    duplicate_value_groups = []
    values_outside_int32 = []
    values_over_1m = []
    negative_values = []
    nonzero_enum_flags = []
    cpp_type_mismatches = []
    bitflag_candidates = []

    pair_rows = 0
    total_entries = 0
    nonzero_fname_count = 0
    duplicate_base_occurrences = 0
    duplicate_value_occurrences = 0
    exact_fname_identity_repeat_occurrences = 0
    same_id_different_number_groups = 0
    different_id_same_text_groups = 0
    same_id_same_number_duplicate_groups = 0

    for row_index, row in enumerate(rows, 1):
        enum_name = row.get("enum")
        require(isinstance(enum_name, str) and enum_name,
                f"ROW_{row_index}_INVALID_ENUM_NAME")
        require(isinstance(row.get("entries"), list),
                f"ROW_{row_index}_ENTRIES_NOT_LIST")

        class_counts[row.get("class")] += 1
        array_status = row.get("pair_array_status")
        array_status_counts[array_status] += 1
        flags = row.get("enum_flags_candidate_raw")
        require(is_int(flags), f"ROW_{row_index}_INVALID_ENUM_FLAGS")
        flags_counts[flags] += 1
        if flags:
            nonzero_enum_flags.append(
                (enum_name, row.get("class"), flags, row.get("object_va"))
            )

        display_fn = row.get("enum_display_name_fn_candidate_raw")
        require(isinstance(display_fn, str) and display_fn.startswith("0x"),
                f"ROW_{row_index}_INVALID_DISPLAY_FN")
        display_fn_counts[int(display_fn, 16)] += 1

        cpp_type = row.get("cpp_type")
        if isinstance(cpp_type, str) and cpp_type != enum_name:
            cpp_type_mismatches.append((enum_name, cpp_type, row.get("cpp_form")))

        entries = row["entries"]
        if array_status == "EMPTY_ARRAY":
            require(not entries, f"ROW_{row_index}_EMPTY_ARRAY_HAS_ENTRIES")
            continue

        require(array_status == "ALL_PAIR_NAMES_VALID",
                f"ROW_{row_index}_UNEXPECTED_ARRAY_STATUS={array_status}")
        pair_rows += 1
        total_entries += len(entries)

        by_base_name = collections.defaultdict(list)
        by_value = collections.defaultdict(list)
        numeric_values = []

        for entry_index, entry in enumerate(entries):
            require(isinstance(entry, dict),
                    f"ROW_{row_index}_ENTRY_{entry_index}_NOT_OBJECT")
            name = entry.get("name")
            entry_id = entry.get("entry_id")
            number = entry.get("fname_number_raw")
            value = entry.get("value_signed")

            require(isinstance(name, str) and name,
                    f"ROW_{row_index}_ENTRY_{entry_index}_INVALID_NAME")
            require(is_int(entry_id) and 0 <= entry_id <= 0xFFFFFFFF,
                    f"ROW_{row_index}_ENTRY_{entry_index}_INVALID_ID")
            require(is_int(number) and 0 <= number <= 0xFFFFFFFF,
                    f"ROW_{row_index}_ENTRY_{entry_index}_INVALID_NUMBER")
            require(is_int(value) and -(1 << 63) <= value < (1 << 63),
                    f"ROW_{row_index}_ENTRY_{entry_index}_INVALID_INT64")
            require(entry.get("name_status") == "OK",
                    f"ROW_{row_index}_ENTRY_{entry_index}_NAME_NOT_VALID")

            fname_number_counts[number] += 1
            by_base_name[name].append(entry)
            by_value[value].append(entry)
            numeric_values.append(value)

            if number != 0:
                nonzero_fname_count += 1
                nonzero_fname_entries.append((enum_name, entry))

            if value < 0:
                negative_values.append((enum_name, entry))
            if value < INT32_MIN or value > INT32_MAX:
                values_outside_int32.append((enum_name, entry))
            if abs(value) > 1_000_000:
                values_over_1m.append((enum_name, entry))

        for base_name, group in by_base_name.items():
            if len(group) > 1:
                duplicate_count = len(group) - 1
                duplicate_base_occurrences += duplicate_count
                classification = classify_base_name_group(group)
                identities = {
                    (item["entry_id"], item["fname_number_raw"])
                    for item in group
                }
                if classification == "EXACT_FNAME_IDENTITY_REPEATED":
                    exact_fname_identity_repeat_occurrences += duplicate_count
                    same_id_same_number_duplicate_groups += 1
                elif classification == "SAME_NAMEPOOL_ID_DIFFERENT_NUMBER":
                    same_id_different_number_groups += 1
                elif classification == "SAME_BASE_TEXT_DIFFERENT_NAMEPOOL_ID":
                    different_id_same_text_groups += 1
                duplicate_base_groups.append(
                    (enum_name, base_name, classification, group)
                )

        for value, group in by_value.items():
            if len(group) > 1:
                duplicates = len(group) - 1
                duplicate_value_occurrences += duplicates
                duplicate_value_groups.append((enum_name, value, group))

        non_sentinel_nonzero = [
            value for entry, value in zip(entries, numeric_values)
            if value > 0 and not is_sentinel_name(entry["name"])
        ]
        if len(non_sentinel_nonzero) >= 2 and all(
            is_power_of_two(value) for value in non_sentinel_nonzero
        ):
            bitflag_candidates.append(
                (enum_name, [(entry["name"], value)
                             for entry, value in zip(entries, numeric_values)
                             if value > 0 and not is_sentinel_name(entry["name"])])
            )

    require(pair_rows == EXPECTED_PAIR_ROWS,
            f"PAIR_ROW_COUNT_MISMATCH={pair_rows}")
    require(total_entries == EXPECTED_ENTRIES,
            f"ENTRY_COUNT_MISMATCH={total_entries}")
    require(dict(array_status_counts) == {
        "ALL_PAIR_NAMES_VALID": EXPECTED_PAIR_ROWS,
        "EMPTY_ARRAY": EXPECTED_ROWS - EXPECTED_PAIR_ROWS,
    }, f"PAIR_STATUS_CONTRACT_CHANGED={dict(array_status_counts)}")
    require(nonzero_fname_count == 170,
            f"NONZERO_FNAME_NUMBER_COUNT_CHANGED={nonzero_fname_count}")
    require(duplicate_base_occurrences == 116,
            f"DUPLICATE_BASE_NAME_COUNT_CHANGED={duplicate_base_occurrences}")
    require(len(values_outside_int32) == 35,
            f"INT32_OUTLIER_COUNT_CHANGED={len(values_outside_int32)}")
    require(len(negative_values) == 12,
            f"NEGATIVE_VALUE_COUNT_CHANGED={len(negative_values)}")

    lines = [
        "SILVER PALACE UENUM CP92 FNAME AND VALUE DETAIL — CP94",
        "======================================================",
        f"INPUT_PATH={INPUT_PATH}",
        f"INPUT_BYTES={INPUT_PATH.stat().st_size}",
        f"INPUT_SHA256={sha256_file(INPUT_PATH)}",
        f"JSONL_ROWS={len(rows)}",
        f"PAIR_ARRAY_ROWS={pair_rows}",
        f"PAIR_ENTRIES={total_entries}",
        f"UENUM_CLASS_COUNTS={dict(class_counts)}",
        f"PAIR_ARRAY_STATUS_COUNTS={dict(array_status_counts)}",
        "",
        "FNAME_NUMBER_ANALYSIS",
        f"FNAME_NUMBER_RAW_COUNTS={dict(sorted(fname_number_counts.items()))}",
        f"FNAME_NUMBER_NONZERO_ENTRIES={nonzero_fname_count}",
        "FNAME_NUMBER_MEANING=NOT_PROMOTED_RAW_SECOND_32BIT_FNAME_WORD",
        "NONZERO_FNAME_NUMBER_ENTRIES",
    ]
    lines.extend(
        f"{enum_name}: {entry_text(entry)}"
        for enum_name, entry in nonzero_fname_entries
    )
    lines.extend([
        "",
        "DUPLICATE_BASE_NAME_ANALYSIS",
        f"DUPLICATE_BASE_NAME_GROUPS={len(duplicate_base_groups)}",
        f"DUPLICATE_BASE_NAME_OCCURRENCES={duplicate_base_occurrences}",
        f"EXACT_FNAME_IDENTITY_REPEAT_OCCURRENCES={exact_fname_identity_repeat_occurrences}",
        f"SAME_ID_DIFFERENT_NUMBER_GROUPS={same_id_different_number_groups}",
        f"DIFFERENT_ID_SAME_BASE_TEXT_GROUPS={different_id_same_text_groups}",
        f"EXACT_ID_AND_NUMBER_DUPLICATE_GROUPS={same_id_same_number_duplicate_groups}",
    ])
    for enum_name, base_name, classification, group in duplicate_base_groups:
        lines.append(
            f"{enum_name}: base_name={base_name!r} classification={classification}"
        )
        lines.extend(f"  {entry_text(entry)}" for entry in group)

    lines.extend([
        "",
        "NUMERIC_OUTLIERS_OUTSIDE_INT32",
        f"OUTSIDE_INT32_ENTRY_COUNT={len(values_outside_int32)}",
    ])
    lines.extend(
        f"{enum_name}: {entry_text(entry)}"
        for enum_name, entry in values_outside_int32
    )
    lines.extend([
        "",
        "NUMERIC_VALUES_ABS_OVER_1M",
        f"ABS_OVER_1M_ENTRY_COUNT={len(values_over_1m)}",
    ])
    lines.extend(
        f"{enum_name}: {entry_text(entry)}"
        for enum_name, entry in values_over_1m
    )
    lines.extend([
        "",
        "NEGATIVE_NUMERIC_VALUES",
        f"NEGATIVE_ENTRY_COUNT={len(negative_values)}",
    ])
    lines.extend(
        f"{enum_name}: {entry_text(entry)}"
        for enum_name, entry in negative_values
    )

    lines.extend([
        "",
        "DUPLICATE_NUMERIC_VALUES",
        f"DUPLICATE_VALUE_GROUPS={len(duplicate_value_groups)}",
        f"DUPLICATE_VALUE_OCCURRENCES={duplicate_value_occurrences}",
    ])
    for enum_name, value, group in duplicate_value_groups:
        lines.append(
            f"{enum_name}: value={value} value_hex=0x{value & 0xFFFFFFFFFFFFFFFF:016X}"
        )
        lines.extend(f"  {entry_text(entry)}" for entry in group)

    lines.extend([
        "",
        "ENUM_FLAGS_AND_DISPLAY_NAME_CANDIDATES",
        f"ENUM_FLAGS_CANDIDATE_RAW_COUNTS={dict(sorted(flags_counts.items()))}",
        f"NONZERO_ENUM_FLAGS_CANDIDATE_ROWS={len(nonzero_enum_flags)}",
    ])
    lines.extend(
        f"{name}: class={class_name} raw={raw} object_va={object_va}"
        for name, class_name, raw, object_va in nonzero_enum_flags
    )
    lines.append(f"DISPLAY_NAME_FN_CANDIDATE_RAW_COUNTS={dict(display_fn_counts)}")

    lines.extend([
        "",
        "CPP_TYPE_NAME_DIFFERENCES",
        f"CPP_TYPE_DIFFERENT_FROM_OBJECT_NAME_ROWS={len(cpp_type_mismatches)}",
    ])
    lines.extend(
        f"{enum_name}: cpp_type={cpp_type!r} cpp_form={cpp_form}"
        for enum_name, cpp_type, cpp_form in cpp_type_mismatches
    )

    lines.extend([
        "",
        "POWER_OF_TWO_PATTERN_CANDIDATES",
        f"POWER_OF_TWO_PATTERN_CANDIDATE_ROWS={len(bitflag_candidates)}",
        "These are numeric-shape candidates only, not proof of bitmask semantics.",
    ])
    for enum_name, members in bitflag_candidates:
        lines.append(f"{enum_name}: {members}")

    lines.extend([
        "",
        "LIMITS",
        "Input is the existing CP92 JSONL export; no core, SQLite, IDA or live process is opened.",
        "The second FName word is reported as raw data; no suffix/display semantics are assumed.",
        "Repeated base text is classified by entry ID and raw Number, not automatically treated as duplicate identity.",
        "Repeated numeric values may be enum aliases; they are not classified as errors.",
        "EnumFlags, DisplayNameFn and numeric value semantics remain unconfirmed.",
        "CP94_STATUS=PASS",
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
    report_path = REPORT_DIR / f"SilverPalace_UEnum_CP92_FName_Value_Detail_CP94_{tag}.txt"
    require(not report_path.exists(), f"REFUSING_TO_OVERWRITE={report_path}")

    report_text = "\n".join(lines) + "\n"
    with report_path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(report_text)

    print(report_text, end="")
    print(f"CP94_REPORT_PATH={report_path}")
    print(f"CP94_REPORT_BYTES={report_path.stat().st_size}")
    print("CP94_FINAL_STATUS=PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        raise SystemExit(f"CP94_FINAL_STATUS=FAIL ERROR={exc}")
