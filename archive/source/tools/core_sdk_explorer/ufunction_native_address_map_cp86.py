#!/usr/bin/env python3
"""CP86: export canonical UFunction native execution addresses from saved CP32/CP39 data.

Read-only consumer. It does not read the core, attach to a process, open IDA, or rename.
Outputs are written only after the two requested canonical-population controls pass.
"""
from __future__ import annotations

import argparse
import collections
import csv
import gzip
import hashlib
import json
import struct
import sys
from pathlib import Path

ARCHIVE_ROOT = Path.home() / "SilverPalace_Core_SDK_Archive"
DEFAULT_CP32 = ARCHIVE_ROOT / "archive/data/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz"
DEFAULT_CP39 = ARCHIVE_ROOT / "archive/data/SilverPalace_SDK_UFunction_Header_Survey_CP39_20261221_103305.jsonl.gz"
DEFAULT_OUTPUT_DIR = ARCHIVE_ROOT / "archive/data"
DEFAULT_REPORT_DIR = ARCHIVE_ROOT / "archive/reports/probes"

CP32_BYTES = 15_191_073
CP32_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP32_GIT_BLOB = "8d90ba2217e911cb7416ca0c815a93bc12446e81"
CP32_FILE_COUNTS = {
    "sdk_manifest": 1,
    "sdk_type": 40_639,
    "sdk_chain": 32_726,
    "sdk_alias": 53,
    "sdk_field": 132_274,
}
CP32_MANIFEST_COUNTS = {
    "sdk_type": 40_639,
    "sdk_chain": 32_726,
    "sdk_alias": 53,
    "sdk_field": 132_274,
    "total": 205_693,
}
CP32_SCHEMA = "silver-palace-core-sdk/1"

CP39_BYTES = 3_129_643
CP39_SHA256 = "bb2348f0571d318fcea8a740965bd8e207fe670b4b29a5dae1a9e1deee061987"
CP39_GIT_BLOB = "f0c7e3624f91a6c9765b9d6f9ce0908acbe33ce5"
CP39_FILE_COUNTS = {
    "sdk_ufunction_header_survey_manifest": 1,
    "sdk_ufunction_header_candidate": 23_141,
    "sdk_ufunction_child_field_candidate": 53_057,
}
CP39_MANIFEST_COUNTS = {
    "sdk_ufunction_header_candidate": 23_141,
    "sdk_ufunction_child_field_candidate": 53_057,
    "total": 76_199,
}
CP39_SCHEMA = "silver-palace-core-sdk-ufunction-header-survey/1"

EXPECTED_UFUNCTIONS = 23_141
EXPECTED_CANONICAL = 23_088
EXPECTED_ALIASES = 53
EXPECTED_CDO_NAMES = {
    "Default__LuaFunction",
    "Default__Function",
    "Default__DelegateFunction",
    "Default__SparseDelegateFunction",
    "Default__LinkerPlaceholderFunction",
}

FUNC_NATIVE_MASK = 0x00000400
OBJECT_RF_CLASS_DEFAULT_OBJECT = 0x00000010
EXTERNAL_OWNER_KIND_BY_CLASS = {
    "Package": "Package",
    "LuaOverridesClass": "LuaOverridesClass",
}
IDA_IMAGE_SLIDE = 0x004D0000
CP40_EXACT_ENTRY_EVIDENCE = "CP40_FULL_POPULATION_EXACT_FUNCTION_ENTRY"


def fail(message: str) -> None:
    raise RuntimeError(message)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_blob_sha(data: bytes) -> str:
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def verify_input(path: Path, expected_bytes: int, expected_sha: str,
                 expected_blob: str, label: str) -> bytes:
    if not path.is_file():
        fail(f"{label}_NOT_FOUND={path}")
    size = path.stat().st_size
    if size != expected_bytes:
        fail(f"{label}_SIZE_MISMATCH=actual:{size},expected:{expected_bytes}")
    digest = sha256_file(path)
    if digest != expected_sha:
        fail(f"{label}_SHA256_MISMATCH=actual:{digest},expected:{expected_sha}")
    data = path.read_bytes()
    blob = git_blob_sha(data)
    if blob != expected_blob:
        fail(f"{label}_GIT_BLOB_MISMATCH=actual:{blob},expected:{expected_blob}")
    return data


def parse_address(value, label: str, allow_null: bool = False) -> int:
    if value is None:
        if allow_null:
            return 0
        fail(f"{label}: null address")
    if isinstance(value, bool):
        fail(f"{label}: boolean is not an address")
    if isinstance(value, int):
        result = value
    elif isinstance(value, str):
        text = value.strip()
        try:
            result = int(text, 16) if text.lower().startswith("0x") else int(text, 10)
        except ValueError:
            fail(f"{label}: invalid address {value!r}")
    else:
        fail(f"{label}: unsupported address type {type(value).__name__}")
    if result < 0 or result > 0xFFFFFFFFFFFFFFFF:
        fail(f"{label}: outside uint64")
    if result == 0 and not allow_null:
        fail(f"{label}: unexpected null address")
    return result


def display_address(value: int) -> str:
    return "" if value == 0 else f"0x{value:X}"


def read_jsonl_gzip(path: Path, expected_counts: dict[str, int], label: str):
    counts = collections.Counter()
    records = []
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.endswith("\n"):
                fail(f"{label}_MISSING_FINAL_NEWLINE=line:{line_number}")
            try:
                record = json.loads(line)
            except json.JSONDecodeError as error:
                fail(f"{label}_INVALID_JSON=line:{line_number}:{error}")
            if not isinstance(record, dict):
                fail(f"{label}_NON_OBJECT_RECORD=line:{line_number}")
            kind = record.get("record_type")
            if not isinstance(kind, str):
                fail(f"{label}_MISSING_RECORD_TYPE=line:{line_number}")
            counts[kind] += 1
            records.append(record)
    if dict(counts) != expected_counts:
        fail(f"{label}_RECORD_COUNTS_MISMATCH=actual:{dict(counts)!r},expected:{expected_counts!r}")
    return records, counts


def validate_cp32(records):
    manifests = [row for row in records if row.get("record_type") == "sdk_manifest"]
    if len(manifests) != 1:
        fail(f"CP32_MANIFEST_COUNT={len(manifests)}")
    manifest = manifests[0]
    if manifest.get("schema_version") != CP32_SCHEMA:
        fail(f"CP32_SCHEMA_MISMATCH={manifest.get('schema_version')!r}")
    if manifest.get("record_counts") != CP32_MANIFEST_COUNTS:
        fail(f"CP32_MANIFEST_COUNTS_MISMATCH={manifest.get('record_counts')!r}")

    types = {}
    category_counts = collections.Counter()
    for row in records:
        if row.get("record_type") != "sdk_type":
            continue
        address = parse_address(row.get("address"), "CP32 sdk_type.address")
        if address in types:
            fail(f"CP32_DUPLICATE_SDK_TYPE=0x{address:X}")
        types[address] = row
        category_counts[row.get("source_category")] += 1

    expected_categories = {"UCLASS": 8_542, "USCRIPTSTRUCT": 8_956, "UFUNCTION": 23_141}
    if dict(category_counts) != expected_categories:
        fail(f"CP32_TYPE_CATEGORY_MISMATCH=actual:{dict(category_counts)!r},expected:{expected_categories!r}")
    return manifest, types


def validate_cp39(records, cp32_manifest):
    manifests = [row for row in records if row.get("record_type") == "sdk_ufunction_header_survey_manifest"]
    if len(manifests) != 1:
        fail(f"CP39_MANIFEST_COUNT={len(manifests)}")
    manifest = manifests[0]
    if manifest.get("schema_version") != CP39_SCHEMA:
        fail(f"CP39_SCHEMA_MISMATCH={manifest.get('schema_version')!r}")
    if manifest.get("record_counts") != CP39_MANIFEST_COUNTS:
        fail(f"CP39_MANIFEST_COUNTS_MISMATCH={manifest.get('record_counts')!r}")
    if manifest.get("cp32_sdk_bytes") != CP32_BYTES or manifest.get("cp32_sdk_sha256") != CP32_SHA256:
        fail("CP39_DOES_NOT_REFERENCE_THE_EXPECTED_CP32_INPUT")
    if manifest.get("canonical_ufunction_count") != EXPECTED_CANONICAL:
        fail(f"CP39_CANONICAL_BASELINE_MISMATCH={manifest.get('canonical_ufunction_count')!r}")
    if cp32_manifest.get("source_catalog_sha256") != manifest.get("cp32_catalog_sha256"):
        fail("CP32_CP39_SOURCE_CATALOG_SHA256_MISMATCH")

    headers = {}
    for row in records:
        if row.get("record_type") != "sdk_ufunction_header_candidate":
            continue
        address = parse_address(row.get("address"), "CP39 UFunction address")
        if address in headers:
            fail(f"CP39_DUPLICATE_UFUNCTION=0x{address:X}")
        headers[address] = row
    if len(headers) != EXPECTED_UFUNCTIONS:
        fail(f"CP39_UFUNCTION_COUNT={len(headers)},expected:{EXPECTED_UFUNCTIONS}")
    return manifest, headers


def decode_cp39_header(row, address: int):
    raw_hex = row.get("raw_header_0xE0_hex")
    if not isinstance(raw_hex, str) or len(raw_hex) != 0xE0 * 2:
        fail(f"CP39_RAW_HEADER_INVALID=0x{address:X}")
    try:
        raw = bytes.fromhex(raw_hex)
    except ValueError as error:
        fail(f"CP39_RAW_HEADER_HEX_INVALID=0x{address:X}:{error}")
    if len(raw) != 0xE0:
        fail(f"CP39_RAW_HEADER_LENGTH=0x{address:X}:{len(raw)}")

    flags = struct.unpack_from("<I", raw, 0xB0)[0]
    func = struct.unpack_from("<Q", raw, 0xD8)[0]

    candidates = row.get("qword_pointer_slot_candidates")
    if not isinstance(candidates, list):
        fail(f"CP39_QWORD_CANDIDATES_MISSING=0x{address:X}")
    d8 = [item for item in candidates
          if isinstance(item, dict) and item.get("offset") == "+0xD8"]
    if len(d8) != 1:
        fail(f"CP39_D8_CANDIDATE_COUNT=0x{address:X}:{len(d8)}")
    sidecar_func = parse_address(d8[0].get("value"), f"CP39 +0xD8 sidecar at 0x{address:X}", allow_null=True)
    if sidecar_func != func:
        fail(f"CP39_D8_RAW_SIDECAR_MISMATCH=UFunction:0x{address:X},raw:0x{func:X},sidecar:0x{sidecar_func:X}")

    classification = d8[0].get("target_classification")
    if func == 0:
        if classification != "NULL":
            fail(f"CP39_NULL_D8_CLASSIFICATION=UFunction:0x{address:X},classification:{classification!r}")
    elif classification != "MAIN_IMAGE_EXEC:__TEXT":
        fail(f"CP39_D8_NOT_MAIN_IMAGE_EXEC=UFunction:0x{address:X},classification:{classification!r}")
    return flags, func, classification


def classify_owner_stub(outer, cp32_types, function_address: int, function_name: str):
    """Classify Outer by CP32 sdk_type category first, then external owner class."""
    if not isinstance(outer, dict) or not outer:
        return None, {"OwnerClassType": "<EMPTY>", "Reason": "EMPTY_OUTER"}

    owner_class_value = outer.get("object_class")
    owner_class_type = "" if owner_class_value is None else str(owner_class_value)
    owner_name = outer.get("name")
    address_value = outer.get("address")

    if address_value in (None, "", 0, "0", "0x0"):
        return None, {"OwnerClassType": owner_class_type, "Reason": "EMPTY_OUTER_ADDRESS"}

    try:
        owner_address = parse_address(
            address_value,
            f"CP32 source_metadata.outer.address at 0x{function_address:X}",
        )
    except Exception as error:
        return None, {
            "OwnerClassType": owner_class_type,
            "Reason": f"INVALID_OUTER_ADDRESS:{error}",
        }

    sdk_type = cp32_types.get(owner_address)
    if sdk_type is not None:
        if sdk_type.get("source_category") == "UCLASS":
            return {
                "owner_va": owner_address,
                "owner_name": owner_name or "",
                "owner_class_type": owner_class_type,
                "owner_kind": "UCLASS",
            }, None
        return None, {
            "OwnerClassType": owner_class_type,
            "Reason": "OUTER_IN_SDK_TYPE_BUT_NOT_UCLASS",
            "SDKTypeCategory": sdk_type.get("source_category"),
        }

    external_kind = EXTERNAL_OWNER_KIND_BY_CLASS.get(owner_class_type)
    if external_kind is not None:
        return {
            "owner_va": owner_address,
            "owner_name": owner_name or "",
            "owner_class_type": owner_class_type,
            "owner_kind": external_kind,
        }, None

    return None, {
        "OwnerClassType": owner_class_type,
        "Reason": "UNSUPPORTED_EXTERNAL_OWNER_CLASS",
    }


def summarize_invalid_owners(invalid):
    grouped = collections.defaultdict(list)
    for item in invalid:
        class_type = item.get("OwnerClassType") or "<EMPTY>"
        grouped[class_type].append(item)
    return {
        class_type: {
            "count": len(items),
            "reason_counts": dict(sorted(collections.Counter(
                item.get("Reason", "UNKNOWN") for item in items
            ).items())),
            "examples": items[:3],
        }
        for class_type, items in sorted(grouped.items())
    }


def collect_owner_stubs(cp32_types, cp39_headers):
    """Collect all owner issues; never emit an unbounded per-function error list."""
    owners = {}
    invalid = []

    for address, header in cp39_headers.items():
        cp32 = cp32_types.get(address)
        if cp32 is None:
            fail(f"CP32_CP39_UFUNCTION_JOIN_MISSING=0x{address:X}")
        metadata = cp32.get("source_metadata")
        outer = metadata.get("outer") if isinstance(metadata, dict) else None

        owner, issue = classify_owner_stub(
            outer,
            cp32_types,
            address,
            header.get("name") or "",
        )
        if issue is not None:
            invalid.append({
                "UFunctionVA": display_address(address),
                "FunctionName": header.get("name") or "",
                "OuterVA": str(outer.get("address") or "") if isinstance(outer, dict) else "",
                "OwnerName": str(outer.get("name") or "") if isinstance(outer, dict) else "",
                **issue,
            })
        else:
            owners[address] = owner

    if invalid:
        grouped = summarize_invalid_owners(invalid)
        lines = [
            f"CP86_INVALID_OUTER_COUNT={len(invalid)}",
            f"CP86_INVALID_OUTER_CLASS_COUNT={len(grouped)}",
            "CP86_INVALID_OUTER_SUMMARY_BEGIN",
        ]
        for class_type, summary in grouped.items():
            lines.append(
                f"INVALID_OUTER_CLASS OwnerClassType={class_type!r} "
                f"count={summary['count']} reasons={summary['reason_counts']!r}"
            )
            for example in summary["examples"]:
                lines.append(
                    "  EXAMPLE "
                    f"UFunctionVA={example['UFunctionVA']} "
                    f"FunctionName={example['FunctionName']!r} "
                    f"OuterVA={example['OuterVA']!r} "
                    f"OwnerName={example['OwnerName']!r} "
                    f"Reason={example['Reason']}"
                )
        lines.append("CP86_INVALID_OUTER_SUMMARY_END")
        fail("\n".join(lines))

    return owners


def self_test_owner_classification():
    """Exercise all three OwnerKinds and the failure-summary contract."""
    fake_types = {
        0x1000: {"record_type": "sdk_type", "source_category": "UCLASS", "object_class": "Class"},
        0x1010: {"record_type": "sdk_type", "source_category": "UCLASS", "object_class": "WidgetBlueprintGeneratedClass"},
        0x1020: {"record_type": "sdk_type", "source_category": "UCLASS", "object_class": "BlueprintGeneratedClass"},
        0x1030: {"record_type": "sdk_type", "source_category": "UCLASS", "object_class": "AnimBlueprintGeneratedClass"},
        0x1040: {"record_type": "sdk_type", "source_category": "UCLASS", "object_class": "FutureGeneratedClassSubclass"},
        0x1050: {"record_type": "sdk_type", "source_category": "UCLASS", "object_class": "AnyOtherClassSubclass"},
        0x1060: {"record_type": "sdk_type", "source_category": "USCRIPTSTRUCT", "object_class": "ScriptStruct"},
    }
    cases = [
        ({"address": "0x1000", "name": "NativeClass", "object_class": "Class"}, "UCLASS"),
        ({"address": "0x1010", "name": "WidgetBP", "object_class": "WidgetBlueprintGeneratedClass"}, "UCLASS"),
        ({"address": "0x1020", "name": "BP_Class", "object_class": "BlueprintGeneratedClass"}, "UCLASS"),
        ({"address": "0x1030", "name": "ABP_Class", "object_class": "AnimBlueprintGeneratedClass"}, "UCLASS"),
        ({"address": "0x1040", "name": "FutureBP", "object_class": "FutureGeneratedClassSubclass"}, "UCLASS"),
        ({"address": "0x1050", "name": "OtherClass", "object_class": "UnlistedOwnerClassType"}, "UCLASS"),
        ({"address": "0x1050", "name": "MissingClassType", "object_class": None}, "UCLASS"),
        ({"address": "0x1000", "name": "/Script/ButActuallyAClass", "object_class": "Package"}, "UCLASS"),
        ({"address": "0x2000", "name": "/Script/Engine", "object_class": "Package"}, "Package"),
        ({"address": "0x2010", "name": "LUA_OVERRIDES_BP_Test_C", "object_class": "LuaOverridesClass"}, "LuaOverridesClass"),
    ]
    for index, (outer, expected_kind) in enumerate(cases, 1):
        owner, issue = classify_owner_stub(outer, fake_types, 0x8000 + index * 0x10, f"Fn{index}")
        if issue is not None or owner["owner_kind"] != expected_kind:
            fail(f"CP86_OWNER_SELF_TEST_FAILED=case:{index},owner:{owner!r},issue:{issue!r}")
        if owner["owner_class_type"] != (outer.get("object_class") or ""):
            fail(f"CP86_OWNER_CLASS_TYPE_SELF_TEST_FAILED=case:{index}")

    invalid = []
    for index in range(7):
        _owner, issue = classify_owner_stub(
            {"address": f"0x{0x3000 + index * 0x10:X}",
             "name": f"Unknown{index}", "object_class": "UnsupportedExternalClass"},
            fake_types, 0x9000 + index * 0x10, f"BadFn{index}",
        )
        invalid.append({
            "UFunctionVA": f"0x{0x9000 + index * 0x10:X}",
            "FunctionName": f"BadFn{index}",
            **issue,
        })
    _owner, issue = classify_owner_stub(None, fake_types, 0xA000, "EmptyOuter")
    invalid.append({
        "UFunctionVA": "0xA000",
        "FunctionName": "EmptyOuter",
        **issue,
    })
    _owner, issue = classify_owner_stub(
        {"address": "0x1060", "name": "NotAClass", "object_class": "ScriptStruct"},
        fake_types, 0xA010, "OuterIsStruct",
    )
    invalid.append({
        "UFunctionVA": "0xA010",
        "FunctionName": "OuterIsStruct",
        **issue,
    })

    summary = summarize_invalid_owners(invalid)
    if summary["UnsupportedExternalClass"]["count"] != 7:
        fail("CP86_OWNER_SELF_TEST_INVALID_CLASS_COUNT_FAILED")
    if len(summary["UnsupportedExternalClass"]["examples"]) != 3:
        fail("CP86_OWNER_SELF_TEST_EXAMPLE_CAP_FAILED")
    if summary["<EMPTY>"]["count"] != 1:
        fail("CP86_OWNER_SELF_TEST_EMPTY_OUTER_FAILED")
    if summary["ScriptStruct"]["reason_counts"] != {"OUTER_IN_SDK_TYPE_BUT_NOT_UCLASS": 1}:
        fail("CP86_OWNER_SELF_TEST_NON_UCLASS_SDK_TYPE_FAILED")

    print("CP86_OWNER_CLASSIFICATION_SELF_TEST=PASS")
    print(f"CP86_OWNER_CLASSIFICATION_SELF_TEST_CASES={len(cases)}")
    print("CP86_OWNER_CLASSIFICATION_SELF_TEST_KINDS=UCLASS,Package,LuaOverridesClass; UCLASS_LOOKUP_TAKES_PRECEDENCE=YES")
    print("CP86_OWNER_CLASSIFICATION_INVALID_SUMMARY=PASS_MAX_3_EXAMPLES_PER_CLASS")




def build_rows(cp32_types, cp39_headers):
    owners = collect_owner_stubs(cp32_types, cp39_headers)
    cdo_rows = []
    joined = []
    canonical_rows = []
    alias_rows = []

    for address, header in cp39_headers.items():
        cp32 = cp32_types.get(address)
        if cp32 is None:
            fail(f"CP32_CP39_UFUNCTION_JOIN_MISSING=0x{address:X}")
        if cp32.get("source_category") != "UFUNCTION":
            fail(f"CP32_CP39_CATEGORY_MISMATCH=0x{address:X}")
        for key in ("name", "object_class", "canonical_type_ref", "alias_of"):
            if cp32.get(key) != header.get(key):
                fail(f"CP32_CP39_FIELD_MISMATCH=UFunction:0x{address:X},field:{key},CP32:{cp32.get(key)!r},CP39:{header.get(key)!r}")

        canonical_ref = parse_address(header.get("canonical_type_ref"), f"CP39 canonical_type_ref at 0x{address:X}")
        alias_value = header.get("alias_of")
        alias_of = parse_address(alias_value, f"CP39 alias_of at 0x{address:X}") if alias_value is not None else 0
        is_alias = address != canonical_ref
        if is_alias and alias_of != canonical_ref:
            fail(f"CP39_ALIAS_RELATION_INVALID=0x{address:X}")
        if not is_alias and alias_of != 0:
            fail(f"CP39_CANONICAL_HAS_ALIAS_OF=0x{address:X}")

        metadata = cp32.get("source_metadata")
        if not isinstance(metadata, dict):
            fail(f"CP32_SOURCE_METADATA_MISSING=0x{address:X}")
        raw32_hex = metadata.get("raw_header_hex")
        if not isinstance(raw32_hex, str) or len(raw32_hex) != 0x60 * 2:
            fail(f"CP32_RAW_HEADER_INVALID=0x{address:X}")
        try:
            raw32 = bytes.fromhex(raw32_hex)
        except ValueError as error:
            fail(f"CP32_RAW_HEADER_HEX_INVALID=0x{address:X}:{error}")
        if len(raw32) != 0x60:
            fail(f"CP32_RAW_HEADER_LENGTH=0x{address:X}:{len(raw32)}")
        object_flags = struct.unpack_from("<I", raw32, 0x08)[0]
        is_cdo = bool(object_flags & OBJECT_RF_CLASS_DEFAULT_OBJECT)

        flags, func, classification = decode_cp39_header(header, address)
        owner = owners[address]
        owner_name = owner["owner_name"]
        owner_class_type = owner["owner_class_type"]
        owner_kind = owner["owner_kind"]
        owner_address = owner["owner_va"]

        if is_cdo:
            if is_alias:
                fail(f"CDO_MARKED_AS_ALIAS=0x{address:X}")
            if func != 0 or classification != "NULL":
                fail(f"CDO_HAS_NON_NULL_FUNC=UFunction:0x{address:X},Func:0x{func:X},classification:{classification!r}")

        row = {
            "RecordRole": "ALIAS" if is_alias else "CANONICAL",
            "Population": "",
            "UFunctionVA": display_address(address),
            "FunctionName": header.get("name") or "",
            "FunctionObjectClass": header.get("object_class") or "",
            "OwnerVA": display_address(owner_address),
            "OwnerName": owner_name,
            "OwnerClassType": owner_class_type,
            "OwnerKind": owner_kind,
            "CanonicalTypeRef": display_address(canonical_ref),
            "AliasOf": display_address(alias_of),
            "ObjectFlagsRaw": f"0x{object_flags:X}",
            "IsClassDefaultObject": is_cdo,
            "FunctionFlagsRaw": f"0x{flags:08X}",
            "FUNC_Native": bool(flags & FUNC_NATIVE_MASK),
            "FuncRuntimeVA": display_address(func),
            "FuncIDA_EA": display_address(func - IDA_IMAGE_SLIDE) if func else "",
            "FuncTargetClassification": classification or "",
            "CanonicalFunctionsAtAddress": 0,
            "SharedAddress": False,
            "AutoRenameEligible": False,
            "IDAEntryValidation": CP40_EXACT_ENTRY_EVIDENCE if func else "NOT_APPLICABLE_NULL",
        }
        joined.append((address, row, func, is_cdo, is_alias))
        if is_cdo:
            cdo_rows.append(row)
        elif is_alias:
            alias_rows.append(row)
        else:
            canonical_rows.append(row)

    if len(canonical_rows) + len(alias_rows) + len(cdo_rows) != EXPECTED_UFUNCTIONS:
        fail(
            "CP86_ROLE_PARTITION_MISMATCH="
            f"canonical_callable:{len(canonical_rows)},aliases:{len(alias_rows)},"
            f"CDO:{len(cdo_rows)},total:{EXPECTED_UFUNCTIONS}"
        )
    canonical_total = len(canonical_rows) + len(cdo_rows)
    if canonical_total != EXPECTED_CANONICAL:
        fail(f"CP86_CANONICAL_TOTAL={canonical_total},expected:{EXPECTED_CANONICAL}")
    if len(alias_rows) != EXPECTED_ALIASES:
        fail(f"CP86_ALIAS_COUNT={len(alias_rows)},expected:{EXPECTED_ALIASES}")
    if len(cdo_rows) != len(EXPECTED_CDO_NAMES):
        fail(f"CP86_CDO_COUNT={len(cdo_rows)},expected:{len(EXPECTED_CDO_NAMES)}")
    actual_cdo_names = {row["FunctionName"] for row in cdo_rows}
    if actual_cdo_names != EXPECTED_CDO_NAMES:
        fail(f"CP86_CDO_NAME_SET_MISMATCH=actual:{sorted(actual_cdo_names)!r},expected:{sorted(EXPECTED_CDO_NAMES)!r}")

    counts_by_func = collections.Counter(
        func for _address, _row, func, is_cdo, is_alias in joined
        if not is_cdo and not is_alias and func != 0
    )
    for _address, row, func, is_cdo, is_alias in joined:
        count = counts_by_func.get(func, 0) if func else 0
        shared = count > 1
        row["CanonicalFunctionsAtAddress"] = count
        row["SharedAddress"] = shared
        row["AutoRenameEligible"] = bool(
            row["RecordRole"] == "CANONICAL"
            and not is_cdo
            and row["FUNC_Native"]
            and not shared
            and row["FuncTargetClassification"] == "MAIN_IMAGE_EXEC:__TEXT"
        )
        if is_cdo:
            row["Population"] = "CDO_EXCLUDED"
        elif is_alias:
            row["Population"] = "ALIAS_NATIVE" if row["FUNC_Native"] else "ALIAS_NON_NATIVE"
        else:
            row["Population"] = "NATIVE_CANONICAL" if row["FUNC_Native"] else "NON_NATIVE_CANONICAL"

    return joined, canonical_rows, alias_rows, cdo_rows, counts_by_func


def write_outputs(rows, report, output_dir: Path, report_dir: Path):
    csv_path = output_dir / "SilverPalace_UFunction_Native_Address_Map_CP86_20261223.csv"
    report_path = report_dir / "SilverPalace_UFunction_Native_Address_Map_CP86_20261223.txt"
    partial_csv = Path(str(csv_path) + ".partial")
    partial_report = Path(str(report_path) + ".partial")
    for path in (csv_path, report_path, partial_csv, partial_report):
        if path.exists():
            fail(f"REFUSING_TO_OVERWRITE={path}")
    output_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)

    columns = [
        "RecordRole", "Population", "UFunctionVA", "FunctionName",
        "FunctionObjectClass", "OwnerVA", "OwnerName",
        "OwnerClassType", "OwnerKind", "CanonicalTypeRef",
        "AliasOf", "ObjectFlagsRaw", "IsClassDefaultObject",
        "FunctionFlagsRaw", "FUNC_Native", "FuncRuntimeVA", "FuncIDA_EA",
        "FuncTargetClassification", "CanonicalFunctionsAtAddress",
        "SharedAddress", "AutoRenameEligible", "IDAEntryValidation",
    ]
    try:
        with partial_csv.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="raise")
            writer.writeheader()
            for row in rows:
                writer.writerow(row)
        partial_report.write_text(report, encoding="utf-8")
        partial_csv.replace(csv_path)
        partial_report.replace(report_path)
    except Exception:
        for path in (partial_csv, partial_report, csv_path, report_path):
            if path.exists():
                path.unlink()
        raise
    return csv_path, report_path


def build(args):
    cp32_bytes = verify_input(args.cp32, CP32_BYTES, CP32_SHA256, CP32_GIT_BLOB, "CP32")
    cp39_bytes = verify_input(args.cp39, CP39_BYTES, CP39_SHA256, CP39_GIT_BLOB, "CP39")
    cp32_records, _ = read_jsonl_gzip(args.cp32, CP32_FILE_COUNTS, "CP32")
    cp39_records, _ = read_jsonl_gzip(args.cp39, CP39_FILE_COUNTS, "CP39")

    cp32_manifest, cp32_types = validate_cp32(cp32_records)
    cp39_manifest, cp39_headers = validate_cp39(cp39_records, cp32_manifest)
    joined, canonical_rows, alias_rows, cdo_rows, counts_by_func = build_rows(cp32_types, cp39_headers)

    native_count = sum(1 for row in canonical_rows if row["FUNC_Native"])
    nonnative_count = sum(1 for row in canonical_rows if not row["FUNC_Native"])
    callable_count = len(canonical_rows)
    delta_native = native_count - 19_327
    delta_nonnative = nonnative_count - 3_756

    owner_kind_counts = collections.Counter(item[1]["OwnerKind"] for item in joined)
    owner_class_type_counts = collections.Counter(item[1]["OwnerClassType"] for item in joined)
    owner_kind_counts_by_role = {
        role: dict(collections.Counter(
            row["OwnerKind"] for row in (canonical_rows if role == "CANONICAL_CALLABLE" else alias_rows if role == "ALIAS" else cdo_rows)
        ))
        for role in ("CANONICAL_CALLABLE", "ALIAS", "CDO")
    }

    all_canonical_rows = canonical_rows + cdo_rows
    canonical_delegatefunction_package_owners = sum(
        1 for row in all_canonical_rows
        if row["FunctionObjectClass"] == "DelegateFunction" and row["OwnerKind"] == "Package"
    )
    canonical_luaoverride_owners = sum(
        1 for row in all_canonical_rows if row["OwnerKind"] == "LuaOverridesClass"
    )
    alias_luaoverride_owners = sum(
        1 for row in alias_rows if row["OwnerKind"] == "LuaOverridesClass"
    )

    report_lines = [
        "SILVER PALACE CORE SDK EXPLORER — CP86 NATIVE UFUNCTION ADDRESS MAP",
        "====================================================================",
        f"CP32_BYTES={len(cp32_bytes)}",
        f"CP32_SHA256={CP32_SHA256}",
        f"CP32_GIT_BLOB={CP32_GIT_BLOB}",
        f"CP39_BYTES={len(cp39_bytes)}",
        f"CP39_SHA256={CP39_SHA256}",
        f"CP39_GIT_BLOB={CP39_GIT_BLOB}",
        f"UFUNCTION_OBJECTS={len(joined)}",
        f"CANONICAL_CALLABLE_UFUNCTIONS={callable_count}",
        f"ALIASES={len(alias_rows)}",
        f"CDO_EXCLUDED={len(cdo_rows)}",
        f"OWNER_KIND_COUNTS={dict(sorted(owner_kind_counts.items()))!r}",
        f"OWNER_CLASS_TYPE_COUNTS={dict(sorted(owner_class_type_counts.items()))!r}",
        f"OWNER_KIND_COUNTS_BY_ROLE={owner_kind_counts_by_role!r}",
        f"CANONICAL_DELEGATEFUNCTION_PACKAGE_OWNER_ROWS={canonical_delegatefunction_package_owners}",
        f"CANONICAL_LUAOVERRIDES_OWNER_ROWS={canonical_luaoverride_owners}",
        f"ALIAS_LUAOVERRIDES_OWNER_ROWS={alias_luaoverride_owners}",
        f"NATIVE_CANONICAL_ACTUAL={native_count}",
        "NATIVE_CANONICAL_EXPECTED=19327",
        f"NATIVE_CANONICAL_DELTA={delta_native}",
        f"NON_NATIVE_CANONICAL_ACTUAL={nonnative_count}",
        "NON_NATIVE_CANONICAL_EXPECTED=3756",
        f"NON_NATIVE_CANONICAL_DELTA={delta_nonnative}",
        f"UNIQUE_CANONICAL_FUNC_ADDRESSES={len(counts_by_func)}",
        f"SHARED_CANONICAL_FUNC_ADDRESSES={sum(1 for count in counts_by_func.values() if count > 1)}",
        f"SHARED_CANONICAL_FUNCTION_ROWS={sum(count for count in counts_by_func.values() if count > 1)}",
        f"AUTO_RENAME_ELIGIBLE_NATIVE_CANONICAL={sum(1 for row in canonical_rows if row['AutoRenameEligible'])}",
    ]

    if delta_native != 0 or delta_nonnative != 0:
        report_lines.extend([
            "CP86_STATUS=ABORT_CONTROL_MISMATCH",
            "OUTPUT_WRITTEN=NO",
        ])
        message = "\n".join(report_lines)
        print(message)
        raise SystemExit(2)

    report_lines.extend([
        "CP86_STATUS=POPULATION_CONTROLS_PASS",
        "SHARED_ADDRESS_RULE=more than one canonical callable UFunction maps to the same +0xD8 address",
        "AUTO_RENAME_RULE=native canonical only AND SharedAddress=false",
        "IDA_ENTRY_EVIDENCE=CP40 previously validated the complete non-null +0xD8 population as exact function entries",
        "IDA_OPENED=NO",
        "IDA_MODIFIED=NO",
        "AUTOMATIC_RENAMES_PERFORMED=NO",
        "CORE_READ=NO",
        "LIVE_PROCESS_READ=NO",
        "INPUTS_MODIFIED=NO",
    ])
    report = "\n".join(report_lines) + "\n"

    ordered_rows = [item[1] for item in sorted(joined, key=lambda item: (item[0], item[1]["RecordRole"]))]
    csv_path, report_path = write_outputs(ordered_rows, report, args.output_dir, args.report_dir)
    print(report, end="")
    print(f"CP86_CSV_PATH={csv_path}")
    print(f"CP86_REPORT_PATH={report_path}")


def main():
    parser = argparse.ArgumentParser(description="Export a guarded canonical UFunction native address map from saved CP32/CP39 data.")
    parser.add_argument("--cp32", type=Path, default=DEFAULT_CP32)
    parser.add_argument("--cp39", type=Path, default=DEFAULT_CP39)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--report-dir", type=Path, default=DEFAULT_REPORT_DIR)
    args = parser.parse_args()
    self_test_owner_classification()
    build(args)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as error:
        print(f"CP86_ERROR={type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1)
