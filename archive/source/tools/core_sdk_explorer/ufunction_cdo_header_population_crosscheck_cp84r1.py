#!/usr/bin/env python3
import argparse
import gzip
import hashlib
import json
import sys
from pathlib import Path

DEFAULT_INPUT = (
    Path.home()
    / "SilverPalace_Core_SDK_Archive"
    / "archive"
    / "data"
    / "SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz"
)
EXPECTED_BYTES = 15_191_073
EXPECTED_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
EXPECTED_TYPE_ROWS = 40_639
TARGETS = {
    "Default__LuaFunction": 0x7889F6090,
    "Default__Function": 0x78A880C10,
    "Default__DelegateFunction": 0x78A880D10,
    "Default__SparseDelegateFunction": 0x78AB4ED10,
    "Default__LinkerPlaceholderFunction": 0x78AB55E10,
}


def fail(message):
    raise RuntimeError(message)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def number(value, label):
    if isinstance(value, bool):
        fail(f"{label}: boolean is not a numeric value")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value, 0)
        except ValueError:
            fail(f"{label}: invalid numeric value {value!r}")
    fail(f"{label}: unsupported value type {type(value).__name__}")


def main():
    parser = argparse.ArgumentParser(
        description="Read-only CP32 UObject-header cross-check for the five CP84 UFunction CDOs."
    )
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    args = parser.parse_args()
    path = args.input.expanduser()

    if not path.is_file():
        fail(f"CP32 input not found: {path}")
    size = path.stat().st_size
    digest = sha256_file(path)
    if size != EXPECTED_BYTES or digest != EXPECTED_SHA256:
        fail(
            "CP32 identity mismatch: "
            f"bytes={size} sha256={digest}"
        )

    print(f"CP32_INPUT={path}")
    print(f"CP32_BYTES={size}")
    print(f"CP32_SHA256={digest}")

    rows = 0
    index_matches = 0
    class_matches = 0
    index_mismatches = []
    class_mismatches = []
    targets_seen = {}
    missing_header = 0

    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.endswith("\n"):
                fail(f"JSONL row {line_number} has no final newline")
            record = json.loads(line)
            if record.get("record_type") != "sdk_type":
                continue

            metadata = record.get("source_metadata")
            if not isinstance(metadata, dict):
                fail(f"sdk_type row {line_number} has no source_metadata object")
            raw_hex = metadata.get("raw_header_hex")
            if not raw_hex:
                missing_header += 1
                continue

            raw = bytes.fromhex(raw_hex)
            if len(raw) != 0x60:
                fail(
                    f"sdk_type row {line_number} header length is "
                    f"{len(raw):#x}, expected 0x60"
                )

            rows += 1
            header_index = int.from_bytes(raw[0x0C:0x10], "little")
            header_class = int.from_bytes(raw[0x10:0x18], "little")
            exported_index = number(metadata.get("registry_index"), "registry_index")
            class_stub = metadata.get("class_object")
            if not isinstance(class_stub, dict):
                fail(f"sdk_type row {line_number} has no class_object stub")
            exported_class = number(class_stub.get("address"), "class_object.address")

            if header_index == exported_index:
                index_matches += 1
            elif len(index_mismatches) < 12:
                index_mismatches.append(
                    (record.get("name"), record.get("address"), header_index, exported_index)
                )

            if header_class == exported_class:
                class_matches += 1
            elif len(class_mismatches) < 12:
                class_mismatches.append(
                    (record.get("name"), record.get("address"), header_class, exported_class)
                )

            expected_target = TARGETS.get(record.get("name"))
            if expected_target is not None:
                object_address = number(record.get("address"), "sdk_type.address")
                if object_address != expected_target:
                    fail(
                        f"target address mismatch for {record.get('name')}: "
                        f"{object_address:#x}!={expected_target:#x}"
                    )
                flags = int.from_bytes(raw[0x08:0x0C], "little")
                targets_seen[record["name"]] = flags

    print(f"CP32_SDK_TYPE_ROWS_WITH_RAW_HEADER={rows}")
    print(f"CP32_HEADERS_MISSING={missing_header}")
    print(f"CP32_HEADER_INTERNAL_INDEX_MATCH={index_matches}/{rows}")
    print(f"CP32_HEADER_CLASSPRIVATE_MATCH={class_matches}/{rows}")
    print(f"CP32_INTERNAL_INDEX_MISMATCH_EXAMPLES={index_mismatches!r}")
    print(f"CP32_CLASSPRIVATE_MISMATCH_EXAMPLES={class_mismatches!r}")

    if rows != EXPECTED_TYPE_ROWS or missing_header:
        fail(
            f"unexpected sdk_type/header population: "
            f"rows={rows}, missing_header={missing_header}"
        )
    if index_matches != rows or class_matches != rows:
        fail("population-wide UObject header cross-check has mismatches")
    if set(targets_seen) != set(TARGETS):
        fail(
            f"target coverage mismatch: "
            f"found={sorted(targets_seen)}, expected={sorted(TARGETS)}"
        )

    for name in TARGETS:
        flags = targets_seen[name]
        has_cdo_bit = bool(flags & 0x10)
        print(
            f"CDO_TARGET={name} OBJECT_FLAGS={flags:#x} "
            f"RF_CLASS_DEFAULT_OBJECT={has_cdo_bit}"
        )
        if not has_cdo_bit:
            fail(f"{name} does not have RF_ClassDefaultObject")

    print("CP84R1_POPULATION_HEADER_ALIGNMENT=PASS")
    print("CP84R1_FIVE_CDO_FLAGS=PASS")
    print("CP84R1_REVERSE_CLASSDEFAULTOBJECT_POINTER=NOT_CHECKED")
    print("CP84R1_STATUS=FIVE_CDO_IDENTITIES_CONFIRMED")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"CP84R1_ERROR={type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1)
