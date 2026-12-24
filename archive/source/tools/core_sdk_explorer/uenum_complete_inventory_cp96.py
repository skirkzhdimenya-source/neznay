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
DATA_DIR = ROOT / "archive" / "data"
REPORT_DIR = ROOT / "archive" / "reports"

EXPECTED_BYTES = 454544
EXPECTED_SHA256 = "5c0251d4f821cd9772cdabd6e35e4feedbd8096a2def2c3e4734b4fe1fd1fd04"
EXPECTED_ROWS = 3243
EXPECTED_PAIR_ROWS = 3241
EXPECTED_ENTRIES = 20434
EXPECTED_NONZERO_NUMBERS = 170
EXPECTED_CLASS_COUNTS = {"Enum": 3232, "UserDefinedEnum": 11}
EXPECTED_CPP_FORM_COUNTS = {"EnumClass": 2658, "Regular": 327, "Namespaced": 258}
EXPECTED_CPP_TYPE_STATUS_COUNTS = {"DECODED_UTF16": 3231, "NULL_DATA_POINTER": 12}
EXPECTED_PAIR_STATUS_COUNTS = {"ALL_PAIR_NAMES_VALID": 3241, "EMPTY_ARRAY": 2}
OFFICIAL_NUMBER_REFERENCE = "https://dev.epicgames.com/documentation/en-us/unreal-engine/API/Runtime/Core/FMemoryImageName"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def is_int(value: object) -> bool:
    return type(value) is int


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_rows(path: Path) -> list[dict]:
    rows = []
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            require(bool(line.strip()), f"EMPTY_JSONL_LINE={line_number}")
            row = json.loads(line)
            require(isinstance(row, dict), f"ROW_{line_number}_NOT_OBJECT")
            rows.append(row)
    return rows


def render_fname_display_name_candidate(base_name: str, internal_number: int) -> str:
    if internal_number == 0:
        return base_name
    return f"{base_name}_{internal_number - 1}"


def run_self_test() -> None:
    require(render_fname_display_name_candidate("Alpha", 0) == "Alpha",
            "SELF_TEST_NUMBER_ZERO_FAILED")
    require(render_fname_display_name_candidate("Alpha", 1) == "Alpha_0",
            "SELF_TEST_NUMBER_ONE_FAILED")
    require(render_fname_display_name_candidate("Alpha", 2) == "Alpha_1",
            "SELF_TEST_NUMBER_TWO_FAILED")
    require(render_fname_display_name_candidate("Alpha", 257) == "Alpha_256",
            "SELF_TEST_NUMBER_257_FAILED")
    require(render_fname_display_name_candidate("IOS_26", 6) == "IOS_26_5",
            "SELF_TEST_EXISTING_SUFFIX_FAILED")
    print("CP96_SELF_TEST=PASS")


def build_inventory(rows: list[dict]) -> tuple[list[dict], dict]:
    class_counts = collections.Counter()
    cpp_form_counts = collections.Counter()
    cpp_type_status_counts = collections.Counter()
    pair_status_counts = collections.Counter()
    number_counts = collections.Counter()
    enum_flags_counts = collections.Counter()
    display_fn_counts = collections.Counter()

    rendered_collision_groups = []
    identity_duplicate_groups = []
    base_name_repeat_groups = []
    empty_arrays = []
    numeric_duplicate_rows = 0
    numeric_duplicate_occurrences = 0
    negative_value_rows = 0
    negative_values = 0
    outside_int32_rows = 0
    outside_int32_values = 0
    total_entries = 0
    pair_rows = 0
    nonzero_numbers = 0
    seen_enum_names = set()
    enriched_rows = []

    for row_number, row in enumerate(rows, 1):
        enum_name = row.get("enum")
        class_name = row.get("class")
        require(isinstance(enum_name, str) and enum_name,
                f"ROW_{row_number}_INVALID_ENUM_NAME")
        require(enum_name not in seen_enum_names,
                f"DUPLICATE_ENUM_OBJECT_NAME={enum_name}")
        seen_enum_names.add(enum_name)
        require(class_name in ("Enum", "UserDefinedEnum"),
                f"ROW_{row_number}_UNEXPECTED_CLASS={class_name!r}")

        require(is_int(row.get("registry_index")) and row["registry_index"] >= 0,
                f"ROW_{row_number}_INVALID_REGISTRY_INDEX")
        require(isinstance(row.get("object_va"), str) and row["object_va"].startswith("0x"),
                f"ROW_{row_number}_INVALID_OBJECT_VA")
        require(is_int(row.get("object_flags")),
                f"ROW_{row_number}_INVALID_OBJECT_FLAGS")
        require(type(row.get("is_cdo")) is bool,
                f"ROW_{row_number}_INVALID_IS_CDO")
        require(row.get("cpp_type_status") in ("DECODED_UTF16", "NULL_DATA_POINTER"),
                f"ROW_{row_number}_UNEXPECTED_CPP_TYPE_STATUS")
        require(row.get("cpp_form") in ("EnumClass", "Regular", "Namespaced"),
                f"ROW_{row_number}_UNEXPECTED_CPP_FORM")
        require(is_int(row.get("cpp_form_raw")) and 0 <= row["cpp_form_raw"] <= 2,
                f"ROW_{row_number}_INVALID_CPP_FORM_RAW")
        require(is_int(row.get("enum_flags_candidate_raw")),
                f"ROW_{row_number}_INVALID_ENUM_FLAGS_CANDIDATE")
        require(isinstance(row.get("enum_display_name_fn_candidate_raw"), str),
                f"ROW_{row_number}_INVALID_DISPLAY_NAME_FN_CANDIDATE")
        require(is_int(row.get("names_array_num")) and row["names_array_num"] >= 0,
                f"ROW_{row_number}_INVALID_ARRAY_NUM")
        require(is_int(row.get("names_array_max")) and row["names_array_max"] >= 0,
                f"ROW_{row_number}_INVALID_ARRAY_MAX")
        require(row["names_array_num"] <= row["names_array_max"],
                f"ROW_{row_number}_ARRAY_NUM_EXCEEDS_MAX")
        require(isinstance(row.get("entries"), list),
                f"ROW_{row_number}_ENTRIES_NOT_LIST")

        class_counts[class_name] += 1
        cpp_form_counts[row["cpp_form"]] += 1
        cpp_type_status_counts[row["cpp_type_status"]] += 1
        pair_status = row.get("pair_array_status")
        pair_status_counts[pair_status] += 1
        enum_flags_counts[row["enum_flags_candidate_raw"]] += 1
        display_fn_counts[row["enum_display_name_fn_candidate_raw"]] += 1

        if row["cpp_type_status"] == "DECODED_UTF16":
            require(isinstance(row.get("cpp_type"), str) and row["cpp_type"],
                    f"ROW_{row_number}_DECODED_CPP_TYPE_MISSING")
        else:
            require(row.get("cpp_type") is None,
                    f"ROW_{row_number}_NULL_CPP_TYPE_NOT_NULL")

        entries = row["entries"]
        if pair_status == "EMPTY_ARRAY":
            require(row["names_array_num"] == 0 and not entries,
                    f"ROW_{row_number}_EMPTY_ARRAY_CONTRACT")
            empty_arrays.append({
                "enum": enum_name,
                "class": class_name,
                "registry_index": row["registry_index"],
            })
            enriched_rows.append({
                **row,
                "cp96_reconstruction": {
                    "field": "entries[].fname_display_name_candidate",
                    "fname_number_interpretation": "CANDIDATE",
                    "rule": "Number=0 keeps the base name; Number>0 appends '_' and Number-1",
                },
            })
            continue

        require(pair_status == "ALL_PAIR_NAMES_VALID",
                f"ROW_{row_number}_UNEXPECTED_PAIR_STATUS={pair_status!r}")
        require(len(entries) == row["names_array_num"],
                f"ROW_{row_number}_ENTRY_COUNT_MISMATCH")
        pair_rows += 1
        total_entries += len(entries)

        by_rendered_name = collections.defaultdict(list)
        by_base_name = collections.defaultdict(list)
        by_identity = collections.defaultdict(list)
        values = []
        enriched_entries = []

        for entry_index, entry in enumerate(entries):
            require(isinstance(entry, dict),
                    f"ROW_{row_number}_ENTRY_{entry_index}_NOT_OBJECT")
            base_name = entry.get("name")
            entry_id = entry.get("entry_id")
            number = entry.get("fname_number_raw")
            value = entry.get("value_signed")

            require(isinstance(base_name, str) and base_name,
                    f"ROW_{row_number}_ENTRY_{entry_index}_INVALID_BASE_NAME")
            require(all(ch.isprintable() or ch in "\t\r\n" for ch in base_name),
                    f"ROW_{row_number}_ENTRY_{entry_index}_NONPRINTABLE_BASE_NAME")
            require(is_int(entry_id) and 0 <= entry_id <= 0xFFFFFFFF,
                    f"ROW_{row_number}_ENTRY_{entry_index}_INVALID_FNAME_ENTRY_ID")
            require(is_int(number) and 0 <= number <= 0xFFFFFFFF,
                    f"ROW_{row_number}_ENTRY_{entry_index}_INVALID_FNAME_NUMBER")
            require(is_int(value),
                    f"ROW_{row_number}_ENTRY_{entry_index}_INVALID_RAW_INT64")
            require(entry.get("name_status") == "OK",
                    f"ROW_{row_number}_ENTRY_{entry_index}_NAME_STATUS")
            require(entry.get("index") == entry_index,
                    f"ROW_{row_number}_ENTRY_{entry_index}_INDEX_MISMATCH")
            expected_hex = f"0x{(value & 0xFFFFFFFFFFFFFFFF):016X}"
            require(entry.get("value_hex") == expected_hex,
                    f"ROW_{row_number}_ENTRY_{entry_index}_VALUE_HEX_MISMATCH")
            require("fname_display_name_candidate" not in entry
                    and "fname_display_suffix_candidate" not in entry,
                    f"ROW_{row_number}_ENTRY_{entry_index}_CP96_FIELD_COLLISION")

            rendered_name = render_fname_display_name_candidate(base_name, number)
            suffix = None if number == 0 else number - 1
            enriched_entry = {
                **entry,
                "fname_display_name_candidate": rendered_name,
                "fname_display_suffix_candidate": suffix,
            }
            enriched_entries.append(enriched_entry)

            record = {
                "rendered": rendered_name,
                "base": base_name,
                "entry_id": entry_id,
                "number": number,
                "value": value,
            }
            by_rendered_name[rendered_name].append(record)
            by_base_name[base_name].append(record)
            by_identity[(entry_id, number)].append(record)
            values.append(value)
            number_counts[number] += 1
            if number:
                nonzero_numbers += 1
            if value < 0:
                negative_values += 1
            if not (-(1 << 31) <= value < (1 << 31)):
                outside_int32_values += 1

        for rendered_name, group in by_rendered_name.items():
            if len(group) > 1:
                rendered_collision_groups.append((enum_name, rendered_name, group))

        for identity, group in by_identity.items():
            if len(group) > 1:
                identity_duplicate_groups.append((enum_name, identity, group))

        for base_name, group in by_base_name.items():
            if len(group) > 1:
                require(len({item["entry_id"] for item in group}) == 1,
                        f"BASE_NAME_REUSE_WITH_DIFFERENT_ENTRY_IDS={enum_name}:{base_name}")
                require(len({item["number"] for item in group}) == len(group),
                        f"BASE_NAME_REUSE_WITH_REPEATED_NUMBER={enum_name}:{base_name}")
                base_name_repeat_groups.append((enum_name, base_name, group))

        value_counts = collections.Counter(values)
        duplicate_value_counts = [count for count in value_counts.values() if count > 1]
        if duplicate_value_counts:
            numeric_duplicate_rows += 1
            numeric_duplicate_occurrences += sum(count - 1 for count in duplicate_value_counts)
        if any(value < 0 for value in values):
            negative_value_rows += 1
        if any(not (-(1 << 31) <= value < (1 << 31)) for value in values):
            outside_int32_rows += 1

        enriched_rows.append({
            **row,
            "entries": enriched_entries,
            "cp96_reconstruction": {
                "field": "entries[].fname_display_name_candidate",
                "fname_number_interpretation": "CANDIDATE",
                "rule": "Number=0 keeps the base name; Number>0 appends '_' and Number-1",
            },
        })

    metrics = {
        "class_counts": dict(sorted(class_counts.items())),
        "cpp_form_counts": dict(sorted(cpp_form_counts.items())),
        "cpp_type_status_counts": dict(sorted(cpp_type_status_counts.items())),
        "pair_status_counts": dict(sorted(pair_status_counts.items())),
        "enum_flags_candidate_counts": dict(sorted(enum_flags_counts.items())),
        "display_name_fn_candidate_counts": dict(sorted(display_fn_counts.items())),
        "fname_number_counts": dict(sorted(number_counts.items())),
        "rows": len(rows),
        "pair_rows": pair_rows,
        "empty_arrays": empty_arrays,
        "entries": total_entries,
        "nonzero_numbers": nonzero_numbers,
        "rendered_collision_groups": rendered_collision_groups,
        "identity_duplicate_groups": identity_duplicate_groups,
        "base_name_repeat_groups": base_name_repeat_groups,
        "base_name_repeat_entries": sum(len(group) for _, _, group in base_name_repeat_groups),
        "numeric_duplicate_rows": numeric_duplicate_rows,
        "numeric_duplicate_occurrences": numeric_duplicate_occurrences,
        "negative_value_rows": negative_value_rows,
        "negative_values": negative_values,
        "outside_int32_rows": outside_int32_rows,
        "outside_int32_values": outside_int32_values,
    }
    return enriched_rows, metrics


def write_inventory(path: Path, rows: list[dict]) -> None:
    with path.open("xb") as raw_file:
        with gzip.GzipFile(filename="", fileobj=raw_file, mode="wb", mtime=0) as compressed:
            for row in rows:
                line = json.dumps(
                    row,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8") + b"\n"
                compressed.write(line)


def main() -> None:
    run_self_test()
    require(INPUT_PATH.is_file(), f"CP92_EXPORT_NOT_FOUND={INPUT_PATH}")
    require(INPUT_PATH.stat().st_size == EXPECTED_BYTES,
            f"CP92_EXPORT_SIZE_MISMATCH={INPUT_PATH.stat().st_size}")
    input_sha256 = sha256_file(INPUT_PATH)
    require(input_sha256 == EXPECTED_SHA256,
            f"CP92_EXPORT_SHA256_MISMATCH={input_sha256}")

    rows = load_rows(INPUT_PATH)
    require(len(rows) == EXPECTED_ROWS, f"ROW_COUNT_MISMATCH={len(rows)}")
    enriched_rows, metrics = build_inventory(rows)

    require(metrics["class_counts"] == EXPECTED_CLASS_COUNTS,
            f"CLASS_COUNTS_CHANGED={metrics['class_counts']}")
    require(metrics["cpp_form_counts"] == EXPECTED_CPP_FORM_COUNTS,
            f"CPP_FORM_COUNTS_CHANGED={metrics['cpp_form_counts']}")
    require(metrics["cpp_type_status_counts"] == EXPECTED_CPP_TYPE_STATUS_COUNTS,
            f"CPP_TYPE_STATUS_COUNTS_CHANGED={metrics['cpp_type_status_counts']}")
    require(metrics["pair_status_counts"] == EXPECTED_PAIR_STATUS_COUNTS,
            f"PAIR_STATUS_COUNTS_CHANGED={metrics['pair_status_counts']}")
    require(metrics["pair_rows"] == EXPECTED_PAIR_ROWS,
            f"PAIR_ROW_COUNT_CHANGED={metrics['pair_rows']}")
    require(metrics["entries"] == EXPECTED_ENTRIES,
            f"ENTRY_COUNT_CHANGED={metrics['entries']}")
    require(metrics["nonzero_numbers"] == EXPECTED_NONZERO_NUMBERS,
            f"NONZERO_FNAME_NUMBER_COUNT_CHANGED={metrics['nonzero_numbers']}")
    require(len(metrics["rendered_collision_groups"]) == 0,
            f"RENDERED_NAME_COLLISIONS={len(metrics['rendered_collision_groups'])}")
    require(len(metrics["identity_duplicate_groups"]) == 0,
            f"FNAME_IDENTITY_DUPLICATES={len(metrics['identity_duplicate_groups'])}")
    require(len(metrics["base_name_repeat_groups"]) == 26,
            f"BASE_NAME_REPEAT_GROUP_COUNT_CHANGED={len(metrics['base_name_repeat_groups'])}")
    require(metrics["numeric_duplicate_rows"] == 31,
            f"NUMERIC_DUPLICATE_ROW_COUNT_CHANGED={metrics['numeric_duplicate_rows']}")
    require(metrics["numeric_duplicate_occurrences"] == 51,
            f"NUMERIC_DUPLICATE_OCCURRENCES_CHANGED={metrics['numeric_duplicate_occurrences']}")
    require(metrics["negative_values"] == 12,
            f"NEGATIVE_VALUE_COUNT_CHANGED={metrics['negative_values']}")
    require(metrics["outside_int32_values"] == 35,
            f"OUTSIDE_INT32_VALUE_COUNT_CHANGED={metrics['outside_int32_values']}")
    require(metrics["enum_flags_candidate_counts"] == {0: 3239, 1: 4},
            f"ENUM_FLAGS_CANDIDATE_COUNTS_CHANGED={metrics['enum_flags_candidate_counts']}")
    require(metrics["display_name_fn_candidate_counts"] == {"0x0": 3243},
            f"DISPLAY_NAME_FN_CANDIDATE_COUNTS_CHANGED={metrics['display_name_fn_candidate_counts']}")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    tag = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
    data_path = DATA_DIR / f"SilverPalace_UEnum_Complete_Inventory_CP96_{tag}.jsonl.gz"
    report_path = REPORT_DIR / f"SilverPalace_UEnum_Complete_Inventory_CP96_{tag}.txt"
    require(not data_path.exists(), f"REFUSING_TO_OVERWRITE={data_path}")
    require(not report_path.exists(), f"REFUSING_TO_OVERWRITE={report_path}")

    write_inventory(data_path, enriched_rows)
    data_bytes = data_path.stat().st_size
    data_sha256 = sha256_file(data_path)

    lines = [
        "SILVER PALACE UENUM COMPLETE INVENTORY — CP96",
        "==============================================",
        f"INPUT_PATH={INPUT_PATH}",
        f"INPUT_BYTES={INPUT_PATH.stat().st_size}",
        f"INPUT_SHA256={input_sha256}",
        f"OFFICIAL_FNAME_NUMBER_REFERENCE={OFFICIAL_NUMBER_REFERENCE}",
        "RECONSTRUCTION_RULE=Number=0 keeps base name; Number>0 appends '_' + (Number-1)",
        "RECONSTRUCTED_NAME_FIELD=entries[].fname_display_name_candidate",
        "RECONSTRUCTED_SUFFIX_FIELD=entries[].fname_display_suffix_candidate",
        "RECONSTRUCTION_CONFIDENCE=FNAME_DISPLAY_CANDIDATE_NOT_INDEPENDENT_LAYOUT_PROOF",
        "",
        f"JSONL_ROWS={metrics['rows']}",
        f"UENUM_CLASS_COUNTS={metrics['class_counts']}",
        f"CPP_FORM_CANDIDATE_COUNTS={metrics['cpp_form_counts']}",
        f"CPP_TYPE_STATUS_COUNTS={metrics['cpp_type_status_counts']}",
        f"PAIR_ARRAY_STATUS_COUNTS={metrics['pair_status_counts']}",
        f"PAIR_ROWS={metrics['pair_rows']}",
        f"FNAME_ENTRIES={metrics['entries']}",
        f"FNAME_NUMBER_ZERO={metrics['fname_number_counts'].get(0, 0)}",
        f"FNAME_NUMBER_NONZERO={metrics['nonzero_numbers']}",
        f"FNAME_NUMBER_RAW_COUNTS={metrics['fname_number_counts']}",
        f"RENDERED_NAME_COLLISION_GROUPS={len(metrics['rendered_collision_groups'])}",
        f"EXACT_FNAME_IDENTITY_DUPLICATE_GROUPS={len(metrics['identity_duplicate_groups'])}",
        f"BASE_NAME_REPEAT_GROUPS={len(metrics['base_name_repeat_groups'])}",
        f"BASE_NAME_REPEAT_ENTRIES={metrics['base_name_repeat_entries']}",
        "",
        "EMPTY_ARRAY_ENUMS",
    ]
    for item in metrics["empty_arrays"]:
        lines.append(
            f"{item['enum']} class={item['class']} registry_index={item['registry_index']}"
        )

    lines.extend([
        "",
        "RAW_NUMERIC_VALUE_AUDIT",
        f"ROWS_WITH_DUPLICATE_NUMERIC_VALUES={metrics['numeric_duplicate_rows']}",
        f"DUPLICATE_NUMERIC_VALUE_OCCURRENCES={metrics['numeric_duplicate_occurrences']}",
        f"ROWS_WITH_NEGATIVE_VALUES={metrics['negative_value_rows']}",
        f"NEGATIVE_VALUES={metrics['negative_values']}",
        f"ROWS_WITH_VALUES_OUTSIDE_INT32={metrics['outside_int32_rows']}",
        f"VALUES_OUTSIDE_INT32={metrics['outside_int32_values']}",
        "",
        "CANDIDATE_RAW_FIELDS",
        f"ENUM_FLAGS_CANDIDATE_RAW_COUNTS={metrics['enum_flags_candidate_counts']}",
        f"DISPLAY_NAME_FN_CANDIDATE_RAW_COUNTS={metrics['display_name_fn_candidate_counts']}",
        "",
        "BASE_NAME_REUSE_EXAMPLES",
    ])
    for enum_name, base_name, group in metrics["base_name_repeat_groups"][:40]:
        ids = sorted({item["entry_id"] for item in group})
        numbers = sorted(item["number"] for item in group)
        lines.append(
            f"{enum_name}: {base_name!r}; entry_id=0x{ids[0]:08X}; "
            f"raw_numbers={numbers}; reconstructed="
            f"{[item['rendered'] for item in group]}"
        )

    lines.extend([
        "",
        "INVENTORY_OUTPUT",
        f"OUTPUT_ROWS={len(enriched_rows)}",
        f"OUTPUT_ENTRY_RECORDS={metrics['entries']}",
        f"OUTPUT_PATH={data_path}",
        f"OUTPUT_BYTES={data_bytes}",
        f"OUTPUT_SHA256={data_sha256}",
        "",
        "PRESERVATION_AND_LIMITS",
        "All CP92 top-level fields and original entry fields are preserved in the derived inventory.",
        "The original CP92 export is read-only and is not modified.",
        "Only two derived entry fields are added: fname_display_name_candidate and fname_display_suffix_candidate.",
        "The FName internal-number interpretation remains a display-name candidate for this target.",
        "Raw signed int64 enum values are preserved unchanged and are not assigned new semantics.",
        "cpp_form, enum_flags, display-name function and TArray<TPair<FName,int64>> member identities remain candidates where not independently proven.",
        "No UObject allocation extent is established by this offline reconciliation.",
        "No core dump, SQLite database, live process, or IDA database is opened or modified.",
        "CP96_STATUS=PASS",
    ])

    report_text = "\n".join(lines) + "\n"
    with report_path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(report_text)

    print(report_text, end="")
    print(f"CP96_DATA_PATH={data_path}")
    print(f"CP96_DATA_BYTES={data_bytes}")
    print(f"CP96_DATA_SHA256={data_sha256}")
    print(f"CP96_REPORT_PATH={report_path}")
    print(f"CP96_REPORT_BYTES={report_path.stat().st_size}")
    print("CP96_FINAL_STATUS=PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        raise SystemExit(f"CP96_FINAL_STATUS=FAIL ERROR={type(exc).__name__}: {exc}")
