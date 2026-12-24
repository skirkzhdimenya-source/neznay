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
EXPECTED_NONZERO_NUMBERS = 170
OFFICIAL_DOC_URL = "https://dev.epicgames.com/documentation/en-us/unreal-engine/API/Runtime/Core/FMemoryImageName"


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


def load_rows(path: Path) -> list[dict]:
    rows = []
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            require(bool(line.strip()), f"EMPTY_JSONL_LINE={line_number}")
            row = json.loads(line)
            require(isinstance(row, dict), f"ROW_NOT_OBJECT={line_number}")
            rows.append(row)
    return rows


def render_fname(base_name: str, internal_number: int) -> str:
    if internal_number == 0:
        return base_name
    return f"{base_name}_{internal_number - 1}"


def main() -> None:
    require(INPUT_PATH.is_file(), f"CP92_EXPORT_NOT_FOUND={INPUT_PATH}")
    require(INPUT_PATH.stat().st_size == EXPECTED_BYTES,
            f"CP92_EXPORT_SIZE_MISMATCH={INPUT_PATH.stat().st_size}")
    actual_sha256 = sha256_file(INPUT_PATH)
    require(actual_sha256 == EXPECTED_SHA256,
            f"CP92_EXPORT_SHA256_MISMATCH={actual_sha256}")

    rows = load_rows(INPUT_PATH)
    require(len(rows) == EXPECTED_ROWS, f"ROW_COUNT_MISMATCH={len(rows)}")

    class_counts = collections.Counter()
    number_counts = collections.Counter()
    pair_status_counts = collections.Counter()
    examples = collections.defaultdict(list)
    candidate_collisions = []
    identity_collisions = []
    base_name_collisions = []
    all_candidates = 0
    nonzero_numbers = 0
    pair_rows = 0
    total_entries = 0
    invalid_rows = []

    for row_index, row in enumerate(rows, 1):
        enum_name = row.get("enum")
        class_name = row.get("class")
        status = row.get("pair_array_status")
        entries = row.get("entries")
        require(isinstance(enum_name, str) and enum_name,
                f"ROW_{row_index}_INVALID_ENUM")
        require(isinstance(class_name, str),
                f"ROW_{row_index}_INVALID_CLASS")
        require(isinstance(entries, list),
                f"ROW_{row_index}_ENTRIES_NOT_LIST")

        class_counts[class_name] += 1
        pair_status_counts[status] += 1

        if status == "EMPTY_ARRAY":
            require(not entries, f"ROW_{row_index}_EMPTY_ARRAY_HAS_ENTRIES")
            continue

        require(status == "ALL_PAIR_NAMES_VALID",
                f"ROW_{row_index}_UNEXPECTED_PAIR_STATUS={status}")
        pair_rows += 1
        total_entries += len(entries)

        by_rendered_name = collections.defaultdict(list)
        by_base_name = collections.defaultdict(list)
        by_identity = collections.defaultdict(list)

        for entry_index, entry in enumerate(entries):
            require(isinstance(entry, dict),
                    f"ROW_{row_index}_ENTRY_{entry_index}_NOT_OBJECT")
            base_name = entry.get("name")
            entry_id = entry.get("entry_id")
            number = entry.get("fname_number_raw")
            require(isinstance(base_name, str) and base_name,
                    f"ROW_{row_index}_ENTRY_{entry_index}_INVALID_BASE_NAME")
            require(is_int(entry_id) and 0 <= entry_id <= 0xFFFFFFFF,
                    f"ROW_{row_index}_ENTRY_{entry_index}_INVALID_ENTRY_ID")
            require(is_int(number) and 0 <= number <= 0xFFFFFFFF,
                    f"ROW_{row_index}_ENTRY_{entry_index}_INVALID_NUMBER")
            require(entry.get("name_status") == "OK",
                    f"ROW_{row_index}_ENTRY_{entry_index}_NAME_STATUS")

            rendered = render_fname(base_name, number)
            identity = (entry_id, number)
            record = {
                "rendered": rendered,
                "base": base_name,
                "entry_id": entry_id,
                "number": number,
                "suffix": None if number == 0 else number - 1,
                "value": entry.get("value_signed"),
                "index": entry_index,
            }
            all_candidates += 1
            number_counts[number] += 1
            if number:
                nonzero_numbers += 1
                examples[enum_name].append(record)

            by_rendered_name[rendered].append(record)
            by_base_name[base_name].append(record)
            by_identity[identity].append(record)

        for rendered, group in by_rendered_name.items():
            if len(group) > 1:
                candidate_collisions.append((enum_name, rendered, group))

        for identity, group in by_identity.items():
            if len(group) > 1:
                identity_collisions.append((enum_name, identity, group))

        for base_name, group in by_base_name.items():
            if len(group) > 1:
                base_name_collisions.append((enum_name, base_name, group))

    require(pair_rows == EXPECTED_PAIR_ROWS,
            f"PAIR_ROW_COUNT_MISMATCH={pair_rows}")
    require(total_entries == EXPECTED_ENTRIES,
            f"ENTRY_COUNT_MISMATCH={total_entries}")
    require(all_candidates == EXPECTED_ENTRIES,
            f"CANDIDATE_COUNT_MISMATCH={all_candidates}")
    require(nonzero_numbers == EXPECTED_NONZERO_NUMBERS,
            f"NONZERO_NUMBER_COUNT_MISMATCH={nonzero_numbers}")
    require(dict(pair_status_counts) == {
        "ALL_PAIR_NAMES_VALID": EXPECTED_PAIR_ROWS,
        "EMPTY_ARRAY": EXPECTED_ROWS - EXPECTED_PAIR_ROWS,
    }, f"PAIR_STATUS_CONTRACT_CHANGED={dict(pair_status_counts)}")

    lines = [
        "SILVER PALACE UENUM FNAME DISPLAY-NAME RECONSTRUCTION — CP95",
        "==============================================================",
        f"INPUT_PATH={INPUT_PATH}",
        f"INPUT_BYTES={INPUT_PATH.stat().st_size}",
        f"INPUT_SHA256={actual_sha256}",
        f"OFFICIAL_UNREAL_REFERENCE={OFFICIAL_DOC_URL}",
        "DOCUMENTED_NUMBER_RULE=INTERNAL_NUMBER_IS_ONE_MORE_THAN_DISPLAY_NUMBER",
        "DISPLAY_RULE=NUMBER_0_NO_SUFFIX; NUMBER_N_SUFFIX_IS_N_MINUS_1",
        f"JSONL_ROWS={len(rows)}",
        f"UENUM_CLASS_COUNTS={dict(class_counts)}",
        f"PAIR_ARRAY_STATUS_COUNTS={dict(pair_status_counts)}",
        f"PAIR_ROWS={pair_rows}",
        f"FNAME_ENTRIES={total_entries}",
        f"RENDERED_NAME_CANDIDATES={all_candidates}",
        f"FNAME_NUMBER_ZERO={number_counts.get(0, 0)}",
        f"FNAME_NUMBER_NONZERO={nonzero_numbers}",
        f"FNAME_NUMBER_RAW_COUNTS={dict(sorted(number_counts.items()))}",
        f"RENDERED_NAME_COLLISION_GROUPS={len(candidate_collisions)}",
        f"EXACT_FNAME_IDENTITY_DUPLICATE_GROUPS={len(identity_collisions)}",
        f"BASE_NAME_REPEAT_GROUPS={len(base_name_collisions)}",
        "",
        "NUMBER_TO_SUFFIX_EXAMPLES",
        "Number=0 -> base name unchanged",
        "Number=1 -> suffix _0",
        "Number=2 -> suffix _1",
        "Number=3 -> suffix _2",
        "Number=257 -> suffix _256",
        "Number=4097 -> suffix _4096",
        "",
        "NONZERO_NUMBER_RENDERED_NAMES",
    ]

    for enum_name in sorted(examples):
        records = examples[enum_name]
        lines.append(f"{enum_name}: {len(records)} numbered entries")
        for record in records:
            lines.append(
                f"  {record['base']!r} + Number={record['number']} "
                f"-> {record['rendered']!r}; "
                f"entry_id=0x{record['entry_id']:08X}; "
                f"value={record['value']}"
            )

    lines.extend(["", "RENDERED_NAME_COLLISIONS"])
    for enum_name, rendered, group in candidate_collisions:
        lines.append(f"{enum_name}: {rendered!r}")
        for record in group:
            lines.append(
                f"  entry_id=0x{record['entry_id']:08X} "
                f"Number={record['number']} base={record['base']!r}"
            )

    lines.extend([
        "",
        "LIMITS",
        "The script reads only the existing CP92 JSONL export.",
        "It does not open or modify the core dump, SQLite, IDA or a live process.",
        "The suffix conversion follows the documented Unreal FName internal-number rule.",
        "The raw target values and CP92 memory observations are preserved unchanged.",
        "This reconstructs FName display candidates; it does not prove unrelated UEnum member semantics.",
        "CP95_STATUS=PASS",
    ])

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    tag = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"SilverPalace_UEnum_FName_Display_Names_CP95_{tag}.txt"
    require(not report_path.exists(), f"REFUSING_TO_OVERWRITE={report_path}")

    report_text = "\n".join(lines) + "\n"
    with report_path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(report_text)

    print(report_text, end="")
    print(f"CP95_REPORT_PATH={report_path}")
    print(f"CP95_REPORT_BYTES={report_path.stat().st_size}")
    print("CP95_FINAL_STATUS=PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        raise SystemExit(f"CP95_FINAL_STATUS=FAIL ERROR={exc}")
