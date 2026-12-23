#!/usr/bin/env python3
import argparse
import collections
import datetime
import gzip
import hashlib
import json
import struct
import sys
import traceback
from pathlib import Path

EXPECTED_INPUT_BYTES = 3_129_643
EXPECTED_INPUT_SHA256 = "bb2348f0571d318fcea8a740965bd8e207fe670b4b29a5dae1a9e1deee061987"
EXPECTED_INPUT_GIT_BLOB = "f0c7e3624f91a6c9765b9d6f9ce0908acbe33ce5"
EXPECTED_MANIFEST_TYPE = "sdk_ufunction_header_survey_manifest"
EXPECTED_SCHEMA_VERSION = "silver-palace-core-sdk-ufunction-header-survey/1"
EXPECTED_HEADER_ROWS = 23_141
EXPECTED_CANONICAL_ROWS = 23_088
EXPECTED_ALIAS_ROWS = 53
EXPECTED_CHILD_ROWS = 53_057
HEADER_BYTES = 0xE0
FLAGS_OFFSET = 0xB0
FLAGS_MASK = 0x400
OBJECT_FLAGS_OFFSET = 0x08
RF_CLASS_DEFAULT_OBJECT = 0x10
D8_OFFSET = 0xD8
DEFAULT_INPUT = (
    Path.home()
    / "SilverPalace_Core_SDK_Archive"
    / "archive"
    / "data"
    / "SilverPalace_SDK_UFunction_Header_Survey_CP39_20261221_103305.jsonl.gz"
)
OUTPUT_DIR = (
    Path.home()
    / "SilverPalace_Core_SDK_Archive"
    / "archive"
    / "reports"
    / "probes"
)

def git_blob_sha(data):
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()

def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def parse_address(value, label):
    if not isinstance(value, str) or not value.startswith("0x"):
        raise ValueError(f"{label} is not a 0x-prefixed string: {value!r}")
    return int(value, 16)

def classify_row(row):
    raw_hex = row.get("raw_header_0xE0_hex")
    if row.get("header_read_status") != "OK":
        raise ValueError(f"header status is not OK for {row.get('address')}")
    if row.get("header_window_bytes") != HEADER_BYTES:
        raise ValueError(f"header_window_bytes mismatch for {row.get('address')}")
    if not isinstance(raw_hex, str) or len(raw_hex) != HEADER_BYTES * 2:
        raise ValueError(f"raw header is missing or not 0xE0 bytes for {row.get('address')}")
    raw = bytes.fromhex(raw_hex)
    if len(raw) != HEADER_BYTES:
        raise ValueError(f"decoded raw header length mismatch for {row.get('address')}")

    address = parse_address(row.get("address"), "UFunction address")
    canonical_ref = parse_address(row.get("canonical_type_ref"), "canonical_type_ref")
    canonical = address == canonical_ref
    flags_u32 = struct.unpack_from("<I", raw, FLAGS_OFFSET)[0]
    object_flags = struct.unpack_from("<I", raw, OBJECT_FLAGS_OFFSET)[0]
    d8_value = struct.unpack_from("<Q", raw, D8_OFFSET)[0]

    candidates = row.get("qword_pointer_slot_candidates")
    if not isinstance(candidates, list):
        raise ValueError(f"qword_pointer_slot_candidates is not a list at {row.get('address')}")
    d8_rows = [item for item in candidates if item.get("offset") == "+0xD8"]
    if len(d8_rows) != 1:
        raise ValueError(f"expected exactly one +0xD8 pointer candidate at {row.get('address')}")
    d8_candidate = d8_rows[0]
    candidate_value = parse_address(d8_candidate.get("value"), "+0xD8 candidate value")
    classification = d8_candidate.get("target_classification")
    if candidate_value != d8_value:
        raise ValueError(f"raw +0xD8 and sidecar candidate disagree at {row.get('address')}")
    if not isinstance(classification, str) or not classification:
        raise ValueError(f"+0xD8 classification missing at {row.get('address')}")
    if d8_value == 0 and classification != "NULL":
        raise ValueError(f"NULL +0xD8 has non-NULL classification at {row.get('address')}")
    if d8_value != 0 and classification == "NULL":
        raise ValueError(f"non-NULL +0xD8 has NULL classification at {row.get('address')}")

    if classification.startswith("MAIN_IMAGE_EXEC:"):
        d8_bucket = "MAIN_IMAGE_EXEC"
    elif classification == "NULL":
        d8_bucket = "NULL"
    else:
        d8_bucket = "OTHER:" + classification

    return {
        "address": address,
        "name": row.get("name"),
        "object_class": row.get("object_class"),
        "canonical": canonical,
        "canonical_type_ref": canonical_ref,
        "alias_of": row.get("alias_of"),
        "flags_u32_b0": flags_u32,
        "native_bit_candidate": bool(flags_u32 & FLAGS_MASK),
        "object_flags": object_flags,
        "is_cdo": bool(object_flags & RF_CLASS_DEFAULT_OBJECT),
        "d8_value": d8_value,
        "d8_classification": classification,
        "d8_bucket": d8_bucket,
    }

def new_matrix():
    return {
        True: collections.Counter(),
        False: collections.Counter(),
    }

def summarize_rows(rows, label, add):
    matrix = new_matrix()
    object_classes = collections.Counter()
    flags_values = collections.Counter()
    d8_targets = collections.Counter()
    cdo_rows = []
    nonexec_native = []
    canonical_rows = 0
    aliases = 0
    native_rows = 0
    exec_rows = 0
    for row in rows:
        canonical_rows += int(row["canonical"])
        aliases += int(not row["canonical"])
        object_classes[row["object_class"]] += 1
        flags_values[row["flags_u32_b0"]] += 1
        d8_targets[row["d8_bucket"]] += 1
        if row["is_cdo"]:
            cdo_rows.append(row)
        matrix[row["native_bit_candidate"]][row["d8_bucket"]] += 1
        if not row["is_cdo"] and row["native_bit_candidate"]:
            native_rows += 1
            if row["d8_bucket"] == "MAIN_IMAGE_EXEC":
                exec_rows += 1
            else:
                nonexec_native.append(row)

    add("")
    add(f"POPULATION={label}")
    add(f"ROWS={len(rows)}")
    add(f"CANONICAL_ROWS={canonical_rows}")
    add(f"ALIAS_ROWS={aliases}")
    add(f"CDO_ROWS_RF_CLASS_DEFAULT_OBJECT={len(cdo_rows)}")
    add(f"D8_MAIN_IMAGE_EXEC_ROWS={d8_targets.get('MAIN_IMAGE_EXEC', 0)}")
    add(f"D8_NULL_ROWS={d8_targets.get('NULL', 0)}")
    for bucket, count in sorted(d8_targets.items()):
        add(f"D8_CLASSIFICATION_BUCKET={bucket} COUNT={count}")
    add("CROSS_TAB_NATIVE_BIT_CANDIDATE_VS_D8_CLASSIFICATION")
    for bit_set, bit_label in ((True, "BIT_0x400_SET"), (False, "BIT_0x400_CLEAR")):
        total = sum(matrix[bit_set].values())
        add(f"  {bit_label} TOTAL={total}")
        for bucket, count in sorted(matrix[bit_set].items()):
            add(f"    D8={bucket} COUNT={count}")
    add(f"CALLABLE_NATIVE_BIT_CANDIDATE_ROWS={native_rows}")
    add(f"CALLABLE_NATIVE_BIT_CANDIDATE_D8_EXEC_ROWS={exec_rows}")
    add(
        "CALLABLE_NATIVE_BIT_CANDIDATE_D8_EXEC_RATE="
        + (f"{exec_rows / native_rows:.8f}" if native_rows else "UNDEFINED_NO_ROWS")
    )
    add("TOP_0xB0_U32_VALUES=" + repr(flags_values.most_common(12)))
    add("OBJECT_CLASS_COUNTS=" + repr(dict(sorted(object_classes.items()))))
    for row in cdo_rows:
        add(
            f"CDO_ROW address=0x{row['address']:X} name={row['name']!r} "
            f"class={row['object_class']!r} flags_0xB0=0x{row['flags_u32_b0']:08X} "
            f"native_bit_candidate={row['native_bit_candidate']} "
            f"d8=0x{row['d8_value']:X} d8_class={row['d8_classification']!r}"
        )
    for row in nonexec_native:
        add(
            f"NATIVE_BIT_NONEXEC_EXCEPTION address=0x{row['address']:X} name={row['name']!r} "
            f"class={row['object_class']!r} flags_0xB0=0x{row['flags_u32_b0']:08X} "
            f"d8=0x{row['d8_value']:X} d8_class={row['d8_classification']!r}"
        )
    return {
        "matrix": matrix,
        "native_rows": native_rows,
        "native_exec_rows": exec_rows,
        "nonexec_native": nonexec_native,
        "cdo_rows": cdo_rows,
        "canonical_rows": canonical_rows,
        "aliases": aliases,
    }

def analyze(input_path, output_path=None):
    input_path = Path(input_path).expanduser()
    if not input_path.is_file():
        raise FileNotFoundError(f"CP39 sidecar not found: {input_path}")
    size = input_path.stat().st_size
    if size != EXPECTED_INPUT_BYTES:
        raise ValueError(f"CP39 byte-size mismatch: expected {EXPECTED_INPUT_BYTES}, got {size}")
    digest = sha256_file(input_path)
    if digest != EXPECTED_INPUT_SHA256:
        raise ValueError(f"CP39 SHA-256 mismatch: {digest}")
    raw_bytes = input_path.read_bytes()
    blob = git_blob_sha(raw_bytes)
    if blob != EXPECTED_INPUT_GIT_BLOB:
        raise ValueError(f"CP39 Git blob mismatch: {blob}")

    manifest_count = 0
    manifest = None
    header_rows = []
    child_rows = 0
    record_counts = collections.Counter()
    with gzip.open(input_path, "rt", encoding="utf-8", newline="") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                raise ValueError(f"empty JSONL line at {line_number}")
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError(f"JSONL record is not an object at line {line_number}")
            kind = row.get("record_type")
            record_counts[kind] += 1
            if kind == EXPECTED_MANIFEST_TYPE:
                manifest_count += 1
                manifest = row
            elif kind == "sdk_ufunction_header_candidate":
                header_rows.append(classify_row(row))
            elif kind == "sdk_ufunction_child_field_candidate":
                child_rows += 1
            else:
                raise ValueError(f"unexpected CP39 record_type at line {line_number}: {kind!r}")

    if manifest_count != 1:
        raise ValueError(f"expected one {EXPECTED_MANIFEST_TYPE} record, got {manifest_count}")
    if manifest.get("schema_version") != EXPECTED_SCHEMA_VERSION:
        raise ValueError(f"CP39 schema_version mismatch: {manifest.get('schema_version')!r}")
    if manifest.get("header_window_bytes") != HEADER_BYTES:
        raise ValueError(f"CP39 manifest header_window_bytes mismatch: {manifest.get('header_window_bytes')!r}")
    manifest_counts = manifest.get("record_counts")
    expected_manifest_counts = {
        "sdk_ufunction_header_candidate": EXPECTED_HEADER_ROWS,
        "sdk_ufunction_child_field_candidate": EXPECTED_CHILD_ROWS,
        "total": 1 + EXPECTED_HEADER_ROWS + EXPECTED_CHILD_ROWS,
    }
    if manifest_counts != expected_manifest_counts:
        raise ValueError(f"CP39 manifest record_counts mismatch: {manifest_counts!r}")
    if len(header_rows) != EXPECTED_HEADER_ROWS:
        raise ValueError(f"UFunction header-row count mismatch: {len(header_rows)}")
    if child_rows != EXPECTED_CHILD_ROWS:
        raise ValueError(f"child-row count mismatch: {child_rows}")
    canonical_rows = sum(row["canonical"] for row in header_rows)
    alias_rows = len(header_rows) - canonical_rows
    if canonical_rows != EXPECTED_CANONICAL_ROWS or alias_rows != EXPECTED_ALIAS_ROWS:
        raise ValueError(
            f"canonical/alias count mismatch: canonical={canonical_rows}, aliases={alias_rows}"
        )
    if record_counts.get(EXPECTED_MANIFEST_TYPE) != 1:
        raise ValueError("manifest record type count contract failed")

    canonical = [row for row in header_rows if row["canonical"]]
    all_summary = []
    lines = [
        "SILVER PALACE UFUNCTION +0xB0 BIT 0x400 VS +0xD8 EXECUTABLE TARGET — CP85R1",
        "=========================================================================",
        "Read-only population cross-check using the already archived CP39 JSONL.GZ sidecar.",
        "No core scan, SQLite access, IDA access, process attachment or game access is performed.",
        "",
        f"INPUT={input_path}",
        f"INPUT_BYTES={size}",
        f"INPUT_SHA256={digest}",
        f"INPUT_GIT_BLOB={blob}",
        f"CP39_RECORD_COUNTS={dict(sorted(record_counts.items()))!r}",
        f"UFUNCTION_HEADER_ROWS={len(header_rows)}",
        f"CANONICAL_UFUNCTION_ROWS={len(canonical)}",
        f"UFUNCTION_ALIAS_ROWS={alias_rows}",
        f"CANONICAL_CHILD_FIELD_ROWS={child_rows}",
        "",
        "METHOD",
        "Read little-endian uint32 at raw header +0xB0 and test bit 0x400 as a CANDIDATE only.",
        "Read little-endian uint64 at raw header +0xD8 and cross-check it against the CP39 qword pointer candidate.",
        "Use the producer's stored target_classification; MAIN_IMAGE_EXEC:* means the address falls inside an LC_SEGMENT_64 range with initprot execute bit set.",
        "Use raw UObject +0x08 bit 0x10 to separate the five verified RF_ClassDefaultObject records from callable-object rows.",
        "This test does NOT prove that +0xB0 is FunctionFlags, that bit 0x400 is FUNC_Native in this binary, or that +0xD8 is the UFunction::Func member.",
        "",
        "INPUT_INTEGRITY=PASS",
        "ROW_SCHEMA_AND_COUNTS=PASS",
    ]
    def add(s=""):
        lines.append(str(s))
    all_summary.append(summarize_rows(header_rows, "ALL_UFUNCTION_ROWS_INCLUDING_ALIASES", add))
    canonical_summary = summarize_rows(canonical, "CANONICAL_UFUNCTIONS_ONLY", add)
    callable_canonical = [row for row in canonical if not row["is_cdo"]]
    callable_summary = summarize_rows(callable_canonical, "CANONICAL_NON_CDO_CALLABLE_CANDIDATES", add)

    if len(canonical_summary["cdo_rows"]) != 5:
        raise ValueError(
            f"expected five CP84R1-confirmed CDO rows in canonical population, got {len(canonical_summary['cdo_rows'])}"
        )
    if len(callable_canonical) != EXPECTED_CANONICAL_ROWS - 5:
        raise ValueError(f"callable canonical count mismatch: {len(callable_canonical)}")
    if callable_summary["nonexec_native"]:
        status = "REVIEW_REQUIRED_NATIVE_BIT_NONEXEC_ROWS_FOUND"
    else:
        status = "CROSS_TAB_COMPLETE_NO_NATIVE_BIT_NONEXEC_ROWS"
    lines.extend([
        "",
        "INTERPRETATION",
        "The primary callable test excludes RF_ClassDefaultObject rows, because these five were independently verified as UFunction-class CDOs by CP84R1.",
        "If every callable +0xB0/0x400 candidate row has MAIN_IMAGE_EXEC at +0xD8, that is consistent with the user's FUNC_Native hypothesis but is not sufficient to validate either member/flag name.",
        "If non-native-bit rows also point to MAIN_IMAGE_EXEC, +0xD8 is not exclusive to native functions and may be a general UFunction callback/dispatch pointer.",
        "Promotion flags are deliberately unchanged: FunctionFlagsValidated=NO; FUNC_NativeValidated=NO; UFunctionFuncMemberNamePromoted=NO; NativeFuncClassificationValidated=NO.",
        "",
        f"CP85R1_STATUS={status}",
    ])
    report_text = "\n".join(lines) + "\n"
    if output_path is None:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        tag = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = OUTPUT_DIR / f"SilverPalace_UFunction_NativeFlag_D8_Executable_CrossCheck_CP85R1_{tag}.txt"
    output_path = Path(output_path).expanduser()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(report_text)

    if sha256_file(input_path) != EXPECTED_INPUT_SHA256:
        raise RuntimeError("CP39 input changed during read-only analysis")
    if input_path.stat().st_size != EXPECTED_INPUT_BYTES:
        raise RuntimeError("CP39 input byte size changed during read-only analysis")
    return report_text, output_path, {
        "input_sha256": digest,
        "input_git_blob": blob,
        "record_counts": dict(record_counts),
        "header_rows": len(header_rows),
        "canonical_rows": len(canonical),
        "aliases": alias_rows,
        "child_rows": child_rows,
        "callable_canonical_rows": len(callable_canonical),
        "native_candidate_callable_rows": callable_summary["native_rows"],
        "native_candidate_callable_exec_rows": callable_summary["native_exec_rows"],
        "native_candidate_nonexec_rows": len(callable_summary["nonexec_native"]),
        "status": status,
    }

def self_test():
    if git_blob_sha(b"abc") != "f2ba8f84ab5c1bce84a7b441cb1959cfc7093b7f":
        raise AssertionError("Git blob SHA-1 implementation mismatch")
    sample = []
    for address, canonical_ref, flags, d8, cls, object_flags in [
        ("0x1000", "0x1000", 0x4020401, 0x100000100, "MAIN_IMAGE_EXEC:__TEXT", 0),
        ("0x2000", "0x2000", 0x20401, 0, "NULL", 0),
        ("0x3000", "0x3000", 0x8000000, 0x100000200, "MAIN_IMAGE_EXEC:__TEXT", 0),
        ("0x4000", "0x4000", 0x4020401, 0, "NULL", RF_CLASS_DEFAULT_OBJECT),
    ]:
        raw = bytearray(HEADER_BYTES)
        struct.pack_into("<I", raw, OBJECT_FLAGS_OFFSET, object_flags)
        struct.pack_into("<I", raw, FLAGS_OFFSET, flags)
        struct.pack_into("<Q", raw, D8_OFFSET, d8)
        row = {
            "address": address,
            "canonical_type_ref": canonical_ref,
            "name": "Fixture",
            "object_class": "Function",
            "header_read_status": "OK",
            "header_window_bytes": HEADER_BYTES,
            "raw_header_0xE0_hex": raw.hex(),
            "qword_pointer_slot_candidates": [
                {"offset": "+0xD8", "value": f"0x{d8:X}", "target_classification": cls}
            ],
        }
        sample.append(classify_row(row))
    assert len(sample) == 3
    assert sample[0]["native_bit_candidate"] is True
    assert sample[0]["d8_bucket"] == "MAIN_IMAGE_EXEC"
    assert sample[1]["native_bit_candidate"] is True
    assert sample[1]["d8_bucket"] == "NULL"
    assert sample[2]["native_bit_candidate"] is False
    assert sample[2]["d8_bucket"] == "MAIN_IMAGE_EXEC"
    assert all(row["canonical"] for row in sample)
    assert sample[3]["is_cdo"] is True
    summary_lines = []
    summary = summarize_rows(sample, "SELF_TEST", summary_lines.append)
    assert summary["native_rows"] == 2
    assert summary["native_exec_rows"] == 1
    assert len(summary["nonexec_native"]) == 1
    assert len(summary["cdo_rows"]) == 1
    print("CP85R1_SELF_TESTS=10/10 PASS")
    return 0

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default=str(DEFAULT_INPUT))
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    report_text, report_path, result = analyze(args.input)
    print(report_text, end="")
    print(f"REPORT_PATH={report_path}")
    print(f"REPORT_BYTES={report_path.stat().st_size}")
    print(f"REPORT_SHA256={sha256_file(report_path)}")
    print(f"CP85R1_STATUS={result['status']}")
    print("INPUT_READ_ONLY=YES")
    print("CP39_INPUT_MODIFIED=NO")
    return 0

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"CP85R1_FATAL={type(exc).__name__}:{exc}", file=sys.stderr)
        traceback.print_exc()
        raise
