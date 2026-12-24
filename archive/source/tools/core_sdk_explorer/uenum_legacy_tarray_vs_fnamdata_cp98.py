#!/usr/bin/env python3
from __future__ import annotations

import gzip
import hashlib
import json
import re
import struct
from collections import Counter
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

SELECTED = {
    "EComponentPhysicsStateChange",
    "EConstraintType",
    "EControlRigDrawHierarchyMode",
    "EPhysBodyOp",
    "EStreamingSourcePriority",
}

DOCS = {
    "ue57_fname_data": "https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/UEnum/FNameData?application_version=5.7",
    "ue58_fname_data": "https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/UEnum/FNameData?application_version=5.8",
    "ue58_initialize": "https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/UEnum/FNameData/Initialize?application_version=5.8",
    "ue57_issue": "https://issues.unrealengine.com/issue/UE-358577",
    "ue58_underlying_type": "https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/CoreUObject/UEnum/EUnderlyingType?application_version=5.8",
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


def u32(raw: bytes, offset: int) -> int:
    return struct.unpack_from("<I", raw, offset)[0]


def u64(raw: bytes, offset: int) -> int:
    return struct.unpack_from("<Q", raw, offset)[0]


def tarray(raw: bytes, offset: int) -> tuple[int, int, int]:
    return struct.unpack_from("<QII", raw, offset)


def run_self_test() -> None:
    raw = bytes.fromhex(
        "f025128e070000001d0000001d000000"
        "903ae08a070000000300000014000000"
        "02000000000000000000000000000000"
        "a4660000000000000000000000000000"
    )
    require(len(raw) == 0x40, "SELF_TEST_WINDOW_SIZE")
    require(tarray(raw, 0x10) == (0x78AE03A90, 3, 20),
            "SELF_TEST_TARRAY_HEADER")
    require(u32(raw, 0x20) == 2, "SELF_TEST_CPP_FORM")
    require(u32(raw, 0x24) == 0, "SELF_TEST_ENUM_FLAGS")
    require(u64(raw, 0x28) == 0, "SELF_TEST_DISPLAY_FN")
    require(u64(raw, 0x30) == 0x66A4, "SELF_TEST_OPAQUE_TAIL")
    print("CP98_SELF_TEST=PASS")


def main() -> None:
    run_self_test()
    require(CP91_REPORT.is_file(), f"CP91_REPORT_NOT_FOUND={CP91_REPORT}")
    require(CP92_EXPORT.is_file(), f"CP92_EXPORT_NOT_FOUND={CP92_EXPORT}")
    require(CP96_INVENTORY.is_file(), f"CP96_INVENTORY_NOT_FOUND={CP96_INVENTORY}")

    require(CP92_EXPORT.stat().st_size == CP92_BYTES,
            f"CP92_SIZE_MISMATCH={CP92_EXPORT.stat().st_size}")
    cp92_sha = sha256_file(CP92_EXPORT)
    require(cp92_sha == CP92_SHA256, f"CP92_SHA256_MISMATCH={cp92_sha}")
    require(CP96_INVENTORY.stat().st_size == CP96_BYTES,
            f"CP96_SIZE_MISMATCH={CP96_INVENTORY.stat().st_size}")
    cp96_sha = sha256_file(CP96_INVENTORY)
    require(cp96_sha == CP96_SHA256, f"CP96_SHA256_MISMATCH={cp96_sha}")

    cp91_rows = parse_cp91_selected(CP91_REPORT)
    cp92_rows = read_jsonl(CP92_EXPORT)
    cp96_rows = read_jsonl(CP96_INVENTORY)
    require(len(cp92_rows) == 3243, f"CP92_ROW_COUNT={len(cp92_rows)}")
    require(len(cp96_rows) == 3243, f"CP96_ROW_COUNT={len(cp96_rows)}")

    cp92_by_name = {row["enum"]: row for row in cp92_rows}
    cp96_by_name = {row["enum"]: row for row in cp96_rows}
    require(len(cp92_by_name) == 3243, "CP92_ENUM_NAME_DUPLICATES")
    require(len(cp96_by_name) == 3243, "CP96_ENUM_NAME_DUPLICATES")

    class_counts = Counter()
    verified_samples = []
    cp91_fname_data_misread_examples = []
    opaque_tail_counts = Counter()

    for name in sorted(SELECTED):
        cp91 = cp91_rows[name]
        cp92 = cp92_by_name.get(name)
        cp96 = cp96_by_name.get(name)
        require(cp92 is not None, f"CP92_SELECTED_ENUM_MISSING={name}")
        require(cp96 is not None, f"CP96_SELECTED_ENUM_MISSING={name}")

        raw = bytes.fromhex(cp91["raw_window_hex"])
        require(len(raw) == 0x40, f"{name}_RAW_WINDOW_SIZE={len(raw)}")
        require(cp91["row"]["name"] == name, f"{name}_CP91_ROW_NAME_MISMATCH")

        ptr, num, maximum = tarray(raw, 0x10)
        cpp_form_raw = u32(raw, 0x20)
        enum_flags_raw = u32(raw, 0x24)
        display_fn_raw = u64(raw, 0x28)
        opaque_plus60 = u64(raw, 0x30)

        require(ptr == int(cp92["names_array_data"], 16),
                f"{name}_NAMES_ARRAY_POINTER_MISMATCH")
        require(num == cp92["names_array_num"],
                f"{name}_NAMES_ARRAY_NUM_MISMATCH")
        require(maximum == cp92["names_array_max"],
                f"{name}_NAMES_ARRAY_MAX_MISMATCH")
        require(cpp_form_raw == cp92["cpp_form_raw"],
                f"{name}_CPP_FORM_MISMATCH")
        require(enum_flags_raw == cp92["enum_flags_candidate_raw"],
                f"{name}_ENUM_FLAGS_MISMATCH")
        require(display_fn_raw == int(cp92["enum_display_name_fn_candidate_raw"], 16),
                f"{name}_DISPLAY_FN_MISMATCH")
        require(cp96["names_array_data"] == cp92["names_array_data"],
                f"{name}_CP96_POINTER_NOT_PRESERVED")
        require(cp96["names_array_num"] == cp92["names_array_num"],
                f"{name}_CP96_NUM_NOT_PRESERVED")
        require(cp96["names_array_max"] == cp92["names_array_max"],
                f"{name}_CP96_MAX_NOT_PRESERVED")
        require(cp96["cpp_form_raw"] == cpp_form_raw,
                f"{name}_CP96_CPP_FORM_NOT_PRESERVED")
        require(cp96["enum_flags_candidate_raw"] == enum_flags_raw,
                f"{name}_CP96_FLAGS_NOT_PRESERVED")
        require(cp96["enum_display_name_fn_candidate_raw"] == cp92["enum_display_name_fn_candidate_raw"],
                f"{name}_CP96_DISPLAY_FN_NOT_PRESERVED")

        old_cp91_num_values = cp91.get("fname_data", {}).get("num_values")
        require(old_cp91_num_values == cpp_form_raw,
                f"{name}_CP91_NUMVALUES_NOT_CPPFORM")
        require(old_cp91.get("fname_data", {}).get("tagged_values_raw") == f"0x{(maximum << 32) | num:X}",
                f"{name}_CP91_TAGGEDVALUES_NOT_NUMMAX")

        opaque_tail_counts[f"0x{opaque_plus60:X}"] += 1
        class_counts[cp92["class"]] += 1
        cp91_fname_data_misread_examples.append({
            "enum": name,
            "cp91_tagged_values_raw": cp91["fname_data"]["tagged_values_raw"],
            "actual_tarray_num": num,
            "actual_tarray_max": maximum,
            "cp91_num_values": old_cp91_num_values,
            "actual_cpp_form_raw": cpp_form_raw,
        })
        verified_samples.append({
            "enum": name,
            "names_data": f"0x{ptr:X}",
            "num": num,
            "max": maximum,
            "cpp_form_raw": cpp_form_raw,
            "enum_flags_raw": enum_flags_raw,
            "display_fn_raw": f"0x{display_fn_raw:X}",
            "opaque_plus_0x60": f"0x{opaque_plus60:X}",
        })

    require(len(verified_samples) == 5, "VERIFIED_SAMPLE_COUNT")
    require(dict(class_counts) == {"Enum": 5}, f"SELECTED_CLASS_COUNTS={dict(class_counts)}")
    require(all(item["display_fn_raw"] == "0x0" for item in verified_samples),
            "SELECTED_DISPLAY_FN_NOT_ZERO")
    require(all(item["enum_flags_raw"] == 0 for item in verified_samples),
            "SELECTED_ENUM_FLAGS_NOT_ZERO")

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    tag = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"SilverPalace_UEnum_Legacy_TArray_vs_FNameData_CP98_{tag}.txt"
    require(not report_path.exists(), f"REFUSING_TO_OVERWRITE={report_path}")

    lines = [
        "SILVER PALACE UENUM LEGACY TARRAY VS FNAMEDATA RECONCILIATION — CP98",
        "=====================================================================",
        f"CP91_REPORT={CP91_REPORT}",
        f"CP91_REPORT_BYTES={CP91_REPORT.stat().st_size}",
        f"CP92_EXPORT={CP92_EXPORT}",
        f"CP92_BYTES={CP92_EXPORT.stat().st_size}",
        f"CP92_SHA256={cp92_sha}",
        f"CP96_INVENTORY={CP96_INVENTORY}",
        f"CP96_BYTES={CP96_INVENTORY.stat().st_size}",
        f"CP96_SHA256={cp96_sha}",
        "",
        "RAW_WINDOW_CROSS_VALIDATION",
        "CP91_RAW_WINDOW_BYTES=0x40_FROM_UENUM_PLUS_0x30_THROUGH_PLUS_0x6F",
        "CP91_PLUS_0x40_HEADER=CONFIRMED_TARRAY_DATA_NUM_MAX_FOR_ALL_FIVE_SAMPLES",
        "CP91_PLUS_0x50=ECppForm_RAW_FOR_ALL_FIVE_SAMPLES",
        "CP91_PLUS_0x54=ENUM_FLAGS_RAW_CANDIDATE_FOR_ALL_FIVE_SAMPLES",
        "CP91_PLUS_0x58=DISPLAY_NAME_FUNCTION_POINTER_CANDIDATE_FOR_ALL_FIVE_SAMPLES",
        "CP91_PLUS_0x60=OPAQUE_U64_NOT_INTERPRETED",
        f"VERIFIED_SAMPLE_COUNT={len(verified_samples)}",
        f"SELECTED_CLASS_COUNTS={dict(class_counts)}",
        "",
        "VERIFIED_SAMPLES",
    ]
    for item in verified_samples:
        lines.append(
            f"{item['enum']}: data={item['names_data']} num={item['num']} max={item['max']} "
            f"cpp_form={item['cpp_form_raw']} enum_flags_raw={item['enum_flags_raw']} "
            f"display_fn={item['display_fn_raw']} plus_0x60={item['opaque_plus_0x60']}"
        )

    lines.extend([
        "",
        "CP91_FNAMEDATA_CANDIDATE_REASSESSMENT",
        "CP91 interpreted the qword at +0x48 as TaggedValues and the dword at +0x50 as NumValues.",
        "The raw bytes instead decode at +0x48 as TArray Num/Max, while +0x50 matches ECppForm.",
        "The CP91 candidate therefore misidentified adjacent legacy TArray and ECppForm fields as FNameData members.",
        "This directly explains the repeated unmapped pseudo-pointers such as 0x1400000003 and 0x3000000003.",
        "CP91_FNAME_DATA_HEADER_INTERPRETATION=REJECTED_FOR_THE_FIVE_RAW_SAMPLES",
        "CP92_TARRAY_HEADER_INTERPRETATION=CROSS_VALIDATED_AGAINST_CP91_RAW_BYTES_FOR_FIVE_SAMPLES",
        "",
        "VERSIONED_UNREAL_API_CONTEXT",
        f"UE57_FNAMEDATA_API={DOCS['ue57_fname_data']}",
        f"UE58_FNAMEDATA_API={DOCS['ue58_fname_data']}",
        f"UE58_FNAMEDATA_INITIALIZE_API={DOCS['ue58_initialize']}",
        f"UE57_STORAGE_CHANGE_ISSUE={DOCS['ue57_issue']}",
        "UE57_PLUS_FNAMEDATA_DOCUMENTS_TAGGEDNAMES_TAGGEDVALUES_AND_NUMVALUES_AS_SEPARATE_STORAGE.",
        "UE57_ISSUE_TRACKER_STATES_ENUM_MEMBER_NAME_STORAGE_CHANGED_IN_UE_5_7.",
        "FNAMEDATA_INITIALIZE_ACCEPTS_TARRAY_TPAIR_AS_INPUT; THIS DOES_NOT_MEAN_TPAIR_IS_THE_FINAL_IN_MEMORY_STORAGE.",
        "THE_CP91_RAW_WINDOWS_MATCH_THE_LEGACY_TARRAY_HEADER_PATTERN, NOT THE_SPLIT_TAGGED_POINTER_HEADER.",
        "THIS_IS_COMPATIBILITY_EVIDENCE_FOR_A_LEGACY_LAYOUT, NOT AN_EXACT_ENGINE_VERSION IDENTIFICATION.",
        "",
        "UNDERLYING_TYPE_SCOPE",
        f"UE58_EUNDERLYINGTYPE_API={DOCS['ue58_underlying_type']}",
        "EUNDERLYINGTYPE_DOCUMENTED_VALUES_ARE_SMALL_ENUM_DISCRIMINANTS: int8,int16,int32,int64,uint8,uint16,uint32,uint64.",
        "CP91_PLUS_0x60_VALUES_ARE_RETAINED_AS_OPAQUE_RAW_WORDS; THEY ARE NOT PROMOTED TO EUnderlyingType.",
        "CP92 DID NOT READ UENUM MEMORY AT OR AFTER +0x60.",
        "THE_TARGET_ENGINE_VERSION_AND_UNDERLYING_TYPE_FIELD_LOCATION_REMAIN_UNKNOWN.",
        "",
        "LIMITS",
        "This reconciliation reads only the committed CP91 report and CP92/CP96 exports.",
        "It does not open or modify the core dump, SQLite, IDA, or a live process.",
        "It does not reinterpret any raw enum int64 value.",
        "It does not assign a type or field name to +0x60.",
        "CP98_STATUS=PASS",
    ])

    report_text = "\n".join(lines) + "\n"
    with report_path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(report_text)

    print(report_text, end="")
    print(f"CP98_REPORT_PATH={report_path}")
    print(f"CP98_REPORT_BYTES={report_path.stat().st_size}")
    print("CP98_FINAL_STATUS=PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        raise SystemExit(f"CP98_FINAL_STATUS=FAIL ERROR={type(exc).__name__}: {exc}")
