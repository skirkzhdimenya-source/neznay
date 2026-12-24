#!/usr/bin/env python3
from __future__ import annotations

import collections
import gzip
import hashlib
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CP92_PATH = ROOT / "archive" / "data" / "SilverPalace_UEnum_TArray_FName_Int64_CP92_20261224_095534_38797.jsonl_1a3c79bbfc2738107dc1f4f7ff04489e3b83509c.gz"
CP96_PATH = ROOT / "archive" / "data" / "SilverPalace_UEnum_Complete_Inventory_CP96_20261224_110011.jsonl.gz"
REPORT_DIR = ROOT / "archive" / "reports"

CP92_BYTES = 454544
CP92_SHA256 = "5c0251d4f821cd9772cdabd6e35e4feedbd8096a2def2c3e4734b4fe1fd1fd04"
CP96_BYTES = 566332
CP96_SHA256 = "5c7b2c5e2809e2da0cc5870c0f1ba20dd3c11df7a55bda85f1e081d274431ca1"

DOCS = {
    "set_enums": "https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/UEnum/SetEnums?lang=en-US",
    "cpp_form": "https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/UEnum/ECppForm?lang=en-US",
    "enum_flags": "https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/EEnumFlags",
    "index_by_value": "https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/UEnum/GetIndexByValue",
    "bitfield_string": "https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/UEnum/GetValueOrBitfieldAsString?lang=en-US",
    "fname_number": "https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Core/FMemoryImageName",
    "authored_name": "https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/UEnum/GetAuthoredNameStringByIndex?lang=en-US",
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


def load_jsonl_gz(path: Path) -> list[dict]:
    result = []
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            require(bool(line.strip()), f"EMPTY_JSONL_LINE={line_number}")
            row = json.loads(line)
            require(isinstance(row, dict), f"ROW_{line_number}_NOT_OBJECT")
            result.append(row)
    return result


def display_name_candidate(base_name: str, internal_number: int) -> str:
    return base_name if internal_number == 0 else f"{base_name}_{internal_number - 1}"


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


def run_self_test() -> None:
    require(display_name_candidate("Alpha", 0) == "Alpha", "SELF_TEST_FNAME_ZERO")
    require(display_name_candidate("Alpha", 1) == "Alpha_0", "SELF_TEST_FNAME_ONE")
    require(display_name_candidate("Alpha", 2) == "Alpha_1", "SELF_TEST_FNAME_TWO")
    require(display_name_candidate("IOS_26", 6) == "IOS_26_5", "SELF_TEST_FNAME_EXISTING_SUFFIX")
    require(strip_cp96_derivations({
        "enum": "E",
        "cp96_reconstruction": {},
        "entries": [{
            "name": "E::A",
            "fname_number_raw": 0,
            "fname_display_name_candidate": "E::A",
            "fname_display_suffix_candidate": None,
        }],
    }) == {"enum": "E", "entries": [{"name": "E::A", "fname_number_raw": 0}]},
        "SELF_TEST_CP96_REVERSAL")
    print("CP97_SELF_TEST=PASS")


def main() -> None:
    run_self_test()
    require(CP92_PATH.is_file(), f"CP92_EXPORT_NOT_FOUND={CP92_PATH}")
    require(CP96_PATH.is_file(), f"CP96_INVENTORY_NOT_FOUND={CP96_PATH}")
    require(CP92_PATH.stat().st_size == CP92_BYTES,
            f"CP92_BYTES_MISMATCH={CP92_PATH.stat().st_size}")
    require(CP96_PATH.stat().st_size == CP96_BYTES,
            f"CP96_BYTES_MISMATCH={CP96_PATH.stat().st_size}")
    cp92_sha = sha256_file(CP92_PATH)
    cp96_sha = sha256_file(CP96_PATH)
    require(cp92_sha == CP92_SHA256, f"CP92_SHA256_MISMATCH={cp92_sha}")
    require(cp96_sha == CP96_SHA256, f"CP96_SHA256_MISMATCH={cp96_sha}")

    cp92_rows = load_jsonl_gz(CP92_PATH)
    cp96_rows = load_jsonl_gz(CP96_PATH)
    require(len(cp92_rows) == 3243, f"CP92_ROWS_CHANGED={len(cp92_rows)}")
    require(len(cp96_rows) == len(cp92_rows), "CP96_ROW_COUNT_MISMATCH")

    class_counts = collections.Counter()
    cpp_form_counts = collections.Counter()
    cpp_form_raw_counts = collections.Counter()
    cpp_type_status_counts = collections.Counter()
    pair_status_counts = collections.Counter()
    enum_flags_counts = collections.Counter()
    display_fn_counts = collections.Counter()
    fname_number_counts = collections.Counter()

    pair_rows = 0
    empty_rows = []
    total_entries = 0
    nonzero_numbers = 0
    rendered_names = set()
    fname_identities = set()
    enum_names = set()
    numeric_nonsequential_rows = 0
    numeric_duplicate_rows = 0
    numeric_duplicate_occurrences = 0
    negative_rows = 0
    negative_values = 0
    outside_int32_rows = 0
    outside_int32_values = 0
    power_of_two_candidate_rows = 0
    numbered_name_examples = []
    flags_raw_one = []
    lossless_rows = 0
    lossless_entries = 0

    for row_index, (raw_row, row) in enumerate(zip(cp92_rows, cp96_rows), 1):
        require(row.get("enum") == raw_row.get("enum"),
                f"ROW_{row_index}_ENUM_IDENTITY_CHANGED")
        require(strip_cp96_derivations(row) == raw_row,
                f"ROW_{row_index}_CP92_FIELDS_NOT_PRESERVED")
        lossless_rows += 1
        enum_name = row["enum"]
        require(enum_name not in enum_names, f"DUPLICATE_ENUM_OBJECT_NAME={enum_name}")
        enum_names.add(enum_name)

        class_name = row.get("class")
        cpp_form = row.get("cpp_form")
        cpp_form_raw = row.get("cpp_form_raw")
        pair_status = row.get("pair_array_status")
        entries = row.get("entries")
        require(class_name in ("Enum", "UserDefinedEnum"),
                f"ROW_{row_index}_CLASS_INVALID")
        require(cpp_form in ("Regular", "Namespaced", "EnumClass"),
                f"ROW_{row_index}_CPP_FORM_INVALID")
        require({0: "Regular", 1: "Namespaced", 2: "EnumClass"}.get(cpp_form_raw) == cpp_form,
                f"ROW_{row_index}_CPP_FORM_RAW_NAME_MISMATCH")
        require(isinstance(entries, list), f"ROW_{row_index}_ENTRIES_NOT_LIST")
        require(isinstance(row.get("cp96_reconstruction"), dict),
                f"ROW_{row_index}_RECONSTRUCTION_METADATA_MISSING")

        class_counts[class_name] += 1
        cpp_form_counts[cpp_form] += 1
        cpp_form_raw_counts[cpp_form_raw] += 1
        cpp_type_status_counts[row["cpp_type_status"]] += 1
        pair_status_counts[pair_status] += 1
        enum_flags_raw = row.get("enum_flags_candidate_raw")
        enum_flags_counts[enum_flags_raw] += 1
        display_fn_raw = row.get("enum_display_name_fn_candidate_raw")
        display_fn_counts[display_fn_raw] += 1

        if enum_flags_raw == 1:
            flags_raw_one.append(enum_name)

        if pair_status == "EMPTY_ARRAY":
            require(row.get("names_array_num") == 0 and not entries,
                    f"ROW_{row_index}_EMPTY_ARRAY_MISMATCH")
            empty_rows.append(enum_name)
            continue

        require(pair_status == "ALL_PAIR_NAMES_VALID",
                f"ROW_{row_index}_UNEXPECTED_PAIR_STATUS={pair_status}")
        require(len(entries) == row.get("names_array_num"),
                f"ROW_{row_index}_ARRAY_COUNT_MISMATCH")
        pair_rows += 1
        total_entries += len(entries)

        values = []
        by_name = collections.Counter()
        for entry_index, entry in enumerate(entries):
            original = raw_row["entries"][entry_index]
            require({key: value for key, value in entry.items()
                     if key not in ("fname_display_name_candidate", "fname_display_suffix_candidate")} == original,
                    f"ROW_{row_index}_ENTRY_{entry_index}_RAW_FIELDS_CHANGED")
            lossless_entries += 1

            base_name = entry.get("name")
            entry_id = entry.get("entry_id")
            number = entry.get("fname_number_raw")
            value = entry.get("value_signed")
            require(isinstance(base_name, str) and base_name, "ENTRY_BASE_NAME_INVALID")
            require(type(entry_id) is int and 0 <= entry_id <= 0xFFFFFFFF,
                    "ENTRY_ID_INVALID")
            require(type(number) is int and 0 <= number <= 0xFFFFFFFF,
                    "FNAME_NUMBER_INVALID")
            require(type(value) is int and -(1 << 63) <= value < (1 << 63),
                    "INT64_VALUE_INVALID")
            require(entry.get("name_status") == "OK", "FNAME_NAME_STATUS_INVALID")

            expected_name = display_name_candidate(base_name, number)
            expected_suffix = None if number == 0 else number - 1
            require(entry.get("fname_display_name_candidate") == expected_name,
                    f"DISPLAY_NAME_MISMATCH={enum_name}:{entry_index}")
            require(entry.get("fname_display_suffix_candidate") == expected_suffix,
                    f"DISPLAY_SUFFIX_MISMATCH={enum_name}:{entry_index}")
            rendered_identity = (enum_name, expected_name)
            require(rendered_identity not in rendered_names,
                    f"ENUM_RENDERED_NAME_COLLISION={enum_name}:{expected_name}")
            rendered_names.add(rendered_identity)
            fname_identity = (enum_name, entry_id, number)
            require(fname_identity not in fname_identities,
                    f"ENUM_FNAME_IDENTITY_DUPLICATE={enum_name}:{entry_id}:{number}")
            fname_identities.add(fname_identity)

            fname_number_counts[number] += 1
            if number:
                nonzero_numbers += 1
                if len(numbered_name_examples) < 40:
                    numbered_name_examples.append(
                        f"{enum_name}: {base_name!r} + Number={number} -> {expected_name!r}"
                    )
            values.append(value)
            by_name[base_name] += 1

            if value < 0:
                negative_values += 1
            if not (-(1 << 31) <= value < (1 << 31)):
                outside_int32_values += 1

        if values != list(range(len(values))):
            numeric_nonsequential_rows += 1
        duplicate_counts = [count for count in collections.Counter(values).values() if count > 1]
        if duplicate_counts:
            numeric_duplicate_rows += 1
            numeric_duplicate_occurrences += sum(count - 1 for count in duplicate_counts)
        if any(value < 0 for value in values):
            negative_rows += 1
        if any(not (-(1 << 31) <= value < (1 << 31)) for value in values):
            outside_int32_rows += 1
        if values and all(value > 0 and (value & (value - 1)) == 0 for value in values):
            power_of_two_candidate_rows += 1

    require(lossless_rows == 3243, f"LOSSLESS_ROW_COUNT={lossless_rows}")
    require(lossless_entries == 20434, f"LOSSLESS_ENTRY_COUNT={lossless_entries}")
    require(pair_rows == 3241, f"PAIR_ROWS_CHANGED={pair_rows}")
    require(total_entries == 20434, f"ENTRY_COUNT_CHANGED={total_entries}")
    require(nonzero_numbers == 170, f"NONZERO_FNAME_NUMBERS_CHANGED={nonzero_numbers}")
    require(dict(class_counts) == {"Enum": 3232, "UserDefinedEnum": 11},
            f"CLASS_COUNTS_CHANGED={dict(class_counts)}")
    require(dict(cpp_form_counts) == {"EnumClass": 2658, "Namespaced": 258, "Regular": 327},
            f"CPP_FORM_COUNTS_CHANGED={dict(cpp_form_counts)}")
    require(dict(pair_status_counts) == {"ALL_PAIR_NAMES_VALID": 3241, "EMPTY_ARRAY": 2},
            f"PAIR_STATUS_COUNTS_CHANGED={dict(pair_status_counts)}")
    require(dict(enum_flags_counts) == {0: 3239, 1: 4},
            f"ENUM_FLAGS_RAW_COUNTS_CHANGED={dict(enum_flags_counts)}")
    require(dict(display_fn_counts) == {"0x0": 3243},
            f"DISPLAY_FN_RAW_COUNTS_CHANGED={dict(display_fn_counts)}")
    require(numeric_duplicate_rows == 31 and numeric_duplicate_occurrences == 51,
            "NUMERIC_DUPLICATE_AUDIT_CHANGED")
    require(negative_rows == 12 and negative_values == 12,
            "NEGATIVE_VALUE_AUDIT_CHANGED")
    require(outside_int32_rows == 4 and outside_int32_values == 35,
            "INT32_OUTLIER_AUDIT_CHANGED")
    require(len(rendered_names) == 20434, "RENDERED_NAME_COUNT_CHANGED")
    require(len(fname_identities) == 20434, "FNAME_IDENTITY_COUNT_CHANGED")
    require(empty_rows == ["Default__Enum", "Default__UserDefinedEnum"],
            f"EMPTY_ARRAY_ENUMS_CHANGED={empty_rows}")
    require(set(flags_raw_one) == {
        "EKawaiiPhysicsCollisionLimitGroup",
        "ECharacterBodyState",
        "ESPBattleShoutSpecialState",
        "ESPMoveActionGenre",
    }, f"ENUM_FLAGS_RAW_ONE_ROWS_CHANGED={flags_raw_one}")

    DATA_END_OFFSET = 0x5F
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    tag = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"SilverPalace_UEnum_API_Contract_Reconciliation_CP97_{tag}.txt"
    require(not report_path.exists(), f"REFUSING_TO_OVERWRITE={report_path}")

    lines = [
        "SILVER PALACE UENUM API CONTRACT RECONCILIATION — CP97",
        "======================================================",
        f"CP92_INPUT={CP92_PATH}",
        f"CP92_BYTES={CP92_PATH.stat().st_size}",
        f"CP92_SHA256={cp92_sha}",
        f"CP96_INPUT={CP96_PATH}",
        f"CP96_BYTES={CP96_PATH.stat().st_size}",
        f"CP96_SHA256={cp96_sha}",
        "",
        "LOSSLESS_RECONCILIATION",
        f"CP92_ROWS={len(cp92_rows)}",
        f"CP96_ROWS={len(cp96_rows)}",
        f"ORIGINAL_TOP_LEVEL_ROWS_PRESERVED={lossless_rows}",
        f"ORIGINAL_ENTRY_RECORDS_PRESERVED={lossless_entries}",
        f"RENDERED_NAME_CANDIDATES_VERIFIED={len(rendered_names)}",
        f"UNIQUE_FNAME_IDENTITY_PAIRS={len(fname_identities)}",
        f"FNAME_NUMBER_NONZERO={nonzero_numbers}",
        "",
        "OFFICIAL_API_CONTRACT_MATRIX",
        "NAMES_ARRAY_TYPE_AND_CONCEPT=CORROBORATED_BY_UEnum_SetEnums_SIGNATURE",
        "NAMES_ARRAY_SIGNATURE=TArray<TPair<FName,int64>>& InNames",
        f"REFERENCE_SET_ENUMS={DOCS['set_enums']}",
        "CPP_FORM_TYPE_AND_MEANING=CORROBORATED_BY_ECppForm_AND_GetCppForm",
        "CPP_FORM_ENUM_VALUES=Regular,Namespaced,EnumClass",
        f"REFERENCE_CPP_FORM={DOCS['cpp_form']}",
        "ENUM_FLAGS_TYPE_AND_CONCEPT=CORROBORATED_BY_EEnumFlags_AND_SetEnums",
        "ENUM_FLAGS_DOCUMENTED_VALUES=0x1 Flags; 0x2 NewerVersionExists",
        f"REFERENCE_ENUM_FLAGS={DOCS['enum_flags']}",
        "INT64_VALUE_SEMANTICS=CORROBORATED_AS_ENUM_VALUE_NOT_ARRAY_INDEX",
        "INDEX_AND_VALUE_MAY_DIFFER; ENUMS_MAY_BE_SPARSE",
        f"REFERENCE_INDEX_BY_VALUE={DOCS['index_by_value']}",
        "BITFIELD_RENDERING=DOCUMENTED_FOR_UENUM_FLAGS; DOES_NOT_PROVE_ANY_TARGET_ENUM_IS_A_BITFIELD",
        f"REFERENCE_BITFIELD_STRING={DOCS['bitfield_string']}",
        "FNAME_NUMBER_DISPLAY_RULE=DOCUMENTED_INTERNAL_NUMBER_IS_ONE_MORE_THAN_DISPLAY_SUFFIX",
        f"REFERENCE_FNAME_NUMBER={DOCS['fname_number']}",
        "AUTHORED_NAME_LOOKUP_API=DOCUMENTED; DOES_NOT_IDENTIFY_TARGET_DISPLAY_NAME_FUNCTION_POINTER",
        f"REFERENCE_AUTHORED_NAME={DOCS['authored_name']}",
        "",
        "TARGET_MEMORY_LAYOUT_CONFIDENCE",
        "UENUM_NAMES_ARRAY_AT_PLUS_0x40=MEMORY_CANDIDATE; TYPE_AND_ELEMENT_CONTRACT_API_CORROBORATED",
        "UENUM_CPP_FORM_AT_PLUS_0x50=MEMORY_CANDIDATE; SEMANTIC_TYPE_API_CORROBORATED",
        "UENUM_ENUM_FLAGS_AT_PLUS_0x54=MEMORY_CANDIDATE; SEMANTIC_TYPE_API_CORROBORATED",
        "UENUM_CPP_TYPE_FSTRING_AT_PLUS_0x30=CP92_CP91_MEMORY_CANDIDATE; NOT_PROMOTED_BY_THE_API_CONTRACT_CHECK",
        "UENUM_DISPLAY_NAME_FN_AT_PLUS_0x58=UNCONFIRMED_MEMORY_CANDIDATE",
        "UENUM_TPAIR_ELEMENT_BYTE_LAYOUT=NOT_PROVEN_BY_API_SIGNATURE",
        "FNAME_SECOND_WORD_AS_TARGET_FNAME_NUMBER=DISPLAY_RULE_CORROBORATED; TARGET_WORD_OFFSET_STILL_MEMORY_CANDIDATE",
        "UOBJECT_ALLOCATION_EXTENT=NOT_VALIDATED",
        "",
        "UNDERLYING_TYPE_FOLLOWUP",
        "UE_5_8_SETENUMS_OVERLOAD_INCLUDES_EUnderlyingType",
        f"REFERENCE_SET_ENUMS_OVERLOAD={DOCS['set_enums']}",
        f"CP92_READ_RANGE=+0x30..+0x{DATA_END_OFFSET:02X}",
        "CP92_DID_NOT_READ_UENUM_BYTES_AT_OR_AFTER_PLUS_0x60",
        "UNDERLYING_TYPE_TARGET_OFFSET_AND_PRESENCE=UNKNOWN_NOT_INFERRED",
        "API_VERSION_CAUTION=UE_5_8_DOCUMENTATION_IS_A_CONTRACT_REFERENCE_NOT_PROOF_OF_TARGET_ENGINE_VERSION",
        "",
        "OBSERVED_INVENTORY_COUNTS",
        f"UENUM_CLASS_COUNTS={dict(sorted(class_counts.items()))}",
        f"CPP_FORM_COUNTS={dict(sorted(cpp_form_counts.items()))}",
        f"CPP_TYPE_STATUS_COUNTS={dict(sorted(cpp_type_status_counts.items()))}",
        f"PAIR_ARRAY_STATUS_COUNTS={dict(sorted(pair_status_counts.items()))}",
        f"FNAME_NUMBER_RAW_COUNTS={dict(sorted(fname_number_counts.items()))}",
        f"ENUM_FLAGS_CANDIDATE_RAW_COUNTS={dict(sorted(enum_flags_counts.items()))}",
        f"DISPLAY_NAME_FN_CANDIDATE_RAW_COUNTS={dict(sorted(display_fn_counts.items()))}",
        f"ROWS_WITH_NONSEQUENTIAL_ENUM_VALUES={numeric_nonsequential_rows}",
        f"ROWS_WITH_DUPLICATE_ENUM_VALUES={numeric_duplicate_rows}",
        f"DUPLICATE_ENUM_VALUE_OCCURRENCES={numeric_duplicate_occurrences}",
        f"ROWS_WITH_NEGATIVE_VALUES={negative_rows}",
        f"NEGATIVE_VALUES={negative_values}",
        f"ROWS_WITH_VALUES_OUTSIDE_INT32={outside_int32_rows}",
        f"VALUES_OUTSIDE_INT32={outside_int32_values}",
        f"ROWS_ALL_VALUES_POSITIVE_POWERS_OF_TWO={power_of_two_candidate_rows}",
        f"ENUMS_WITH_ENUM_FLAGS_CANDIDATE_RAW_ONE={flags_raw_one}",
        f"EMPTY_ARRAY_ENUMS={empty_rows}",
        "",
        "NUMBERED_FNAME_EXAMPLES",
        *numbered_name_examples,
        "",
        "CONCLUSIONS",
        "The TArray<TPair<FName,int64>> and ECppForm semantics are independently supported by official Unreal API declarations.",
        "The official API supports treating the second TPair component as an int64 enum value; it explicitly warns that enum value and array index may differ.",
        "The EEnumFlags concept is documented, but CP92's +0x54 raw word remains an offset candidate until target binary or memory use confirms it.",
        "The display-name FName suffix conversion is documented, but CP97 still treats its target-memory source word as a candidate.",
        "CP97 does not infer a target UEnum member offset from API argument order.",
        "No target engine version, UObject extent, field offset beyond +0x5F, or display-name function pointer is promoted.",
        "No core dump, SQLite database, live process, or IDA database is opened or modified.",
        "CP97_STATUS=PASS",
    ]

    report_text = "\n".join(lines) + "\n"
    with report_path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(report_text)

    print(report_text, end="")
    print(f"CP97_REPORT_PATH={report_path}")
    print(f"CP97_REPORT_BYTES={report_path.stat().st_size}")
    print("CP97_FINAL_STATUS=PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        raise SystemExit(f"CP97_FINAL_STATUS=FAIL ERROR={type(exc).__name__}: {exc}")
