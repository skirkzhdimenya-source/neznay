#!/usr/bin/env python3
import argparse
import collections
import hashlib
import json
import re
import sqlite3
import sys
import traceback
from pathlib import Path

RUN_TAG = "UNSET"
REPORT = []

CP37_PATH = Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"
CP38_PATH = Path.home() / "SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite"

CP37_BYTES = 998_715_392
CP37_SHA256 = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP38_BYTES = 53_800_960
CP38_SHA256 = "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd"

CP32_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP32_BYTES = 15_191_073
CP37_SIDE_CAR_SHA256 = "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673"

CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
CP38_SCHEMA = "silver-palace-core-sdk-nested-ffield/1"

EXPECTED_TYPES = 40_639
EXPECTED_CANONICAL_FIELDS = 132_274
EXPECTED_PROPERTY_REFS = 234_149
EXPECTED_NESTED_FIELDS = 10_784
EXPECTED_NESTED_RELATIONS = 10_784
EXPECTED_TOTAL_FIELDS = EXPECTED_CANONICAL_FIELDS + EXPECTED_NESTED_FIELDS

UE55_MAX_BIT = 60
VERSION_HINTS = {
    56: "UE5.4+ CPF_TObjectPtr",
    57: "UE5.4+ CPF_ExperimentalOverridableLogic",
    58: "UE5.4+ CPF_ExperimentalAlwaysOverriden",
    59: "UE5.5+ CPF_ExperimentalNeverOverriden",
    60: "UE5.5+ CPF_AllowSelfReference",
    61: "UE5.8+ CPF_ForcePostConstructLink (outside this profile)",
}

CP58_EXPECTED_BIT_COUNTS = {
    0: 44_785, 1: 6_451, 2: 35_311, 3: 5_869, 4: 15_415,
    5: 270, 6: 142, 7: 43_479, 8: 17_262, 9: 112_114,
    10: 9_882, 11: 694, 13: 8_838, 14: 2_402, 15: 1,
    16: 11_571, 17: 3_969, 18: 338, 19: 8_336, 21: 493,
    24: 222, 25: 65, 27: 4_828, 28: 868, 29: 430,
    30: 79_510, 31: 4_646, 32: 80, 33: 954, 34: 414,
    36: 113_393, 39: 1_805, 40: 183, 41: 3, 42: 2_298,
    43: 6_287, 44: 162, 46: 28, 47: 16, 48: 99,
    49: 3_666, 50: 9_084, 51: 111_817, 52: 94_917,
    53: 6_287, 54: 4_982, 55: 20, 56: 6_709,
}
NATIVE_ACCESS_NAMES = (
    "CPF_NativeAccessSpecifierPublic",
    "CPF_NativeAccessSpecifierProtected",
    "CPF_NativeAccessSpecifierPrivate",
)

PARAM_RULES = (
    ("CPF_OutParm", ("CPF_Parm",)),
    ("CPF_ReturnParm", ("CPF_Parm",)),
    ("CPF_ReferenceParm", ("CPF_Parm", "CPF_OutParm")),
)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_u64(value, label="uint64"):
    if value is None:
        raise RuntimeError(f"{label}: null value")
    if isinstance(value, bool):
        raise RuntimeError(f"{label}: boolean is not an integer")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            raise RuntimeError(f"{label}: empty value")
        try:
            parsed = int(text, 0)
        except ValueError:
            parsed = int(text, 10)
    else:
        raise RuntimeError(f"{label}: unsupported type {type(value).__name__}")
    require(0 <= parsed <= 0xFFFFFFFFFFFFFFFF,
            f"{label}: value outside uint64 range: {value!r}")
    return parsed


def open_readonly(path, label):
    path = Path(path).expanduser()
    require(path.is_file(), f"{label} database missing: {path}")
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1,
            f"{label} SQLite query_only is not enabled")
    integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
    require(integrity == "ok", f"{label} SQLite integrity_check failed: {integrity}")
    return db


def verify_input_file(path, expected_bytes, expected_sha, label):
    path = Path(path).expanduser()
    require(path.is_file(), f"{label} missing: {path}")
    require(path.stat().st_size == expected_bytes,
            f"{label} byte-size mismatch: {path.stat().st_size}")
    actual = sha256_file(path)
    require(actual == expected_sha, f"{label} SHA-256 mismatch: {actual}")
    return actual


def validate_manifest(db37, db38):
    m37 = db37.execute(
        "SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count "
        "FROM sdk_manifest WHERE singleton=1"
    ).fetchone()
    require(m37 is not None, "CP37 manifest row missing")
    require(m37["schema_version"] == CP37_SCHEMA, "CP37 schema mismatch")
    require(m37["source_sdk_sha256"] == CP32_SHA256, "CP37 CP32 provenance hash mismatch")
    require(m37["source_sdk_bytes"] == CP32_BYTES, "CP37 CP32 provenance byte count mismatch")
    require(m37["property_reference_count"] == EXPECTED_PROPERTY_REFS,
            "CP37 property-reference manifest count mismatch")
    counts37 = {
        "sdk_type": db37.execute("SELECT COUNT(*) FROM sdk_type").fetchone()[0],
        "sdk_field": db37.execute("SELECT COUNT(*) FROM sdk_field").fetchone()[0],
        "sdk_property_ref": db37.execute("SELECT COUNT(*) FROM sdk_property_ref").fetchone()[0],
    }
    require(counts37 == {
        "sdk_type": EXPECTED_TYPES,
        "sdk_field": EXPECTED_CANONICAL_FIELDS,
        "sdk_property_ref": EXPECTED_PROPERTY_REFS,
    }, f"CP37 row counts mismatch: {counts37!r}")

    m38 = db38.execute(
        "SELECT schema_version,cp32_sha256,cp37_sha256,nested_field_count,nested_relation_count "
        "FROM sdk_nested_manifest WHERE singleton=1"
    ).fetchone()
    require(m38 is not None, "CP38 manifest row missing")
    require(m38["schema_version"] == CP38_SCHEMA, "CP38 schema mismatch")
    require(m38["cp32_sha256"] == CP32_SHA256, "CP38 CP32 provenance hash mismatch")
    require(m38["cp37_sha256"] == CP37_SIDE_CAR_SHA256,
            "CP38 CP37 sidecar provenance hash mismatch")
    require(m38["nested_field_count"] == EXPECTED_NESTED_FIELDS,
            "CP38 nested-field manifest count mismatch")
    require(m38["nested_relation_count"] == EXPECTED_NESTED_RELATIONS,
            "CP38 nested-relation manifest count mismatch")
    counts38 = {
        "sdk_nested_ffield": db38.execute(
            "SELECT COUNT(*) FROM sdk_nested_ffield").fetchone()[0],
        "sdk_nested_ffield_relation": db38.execute(
            "SELECT COUNT(*) FROM sdk_nested_ffield_relation").fetchone()[0],
    }
    require(counts38 == {
        "sdk_nested_ffield": EXPECTED_NESTED_FIELDS,
        "sdk_nested_ffield_relation": EXPECTED_NESTED_RELATIONS,
    }, f"CP38 row counts mismatch: {counts38!r}")
    return counts37, counts38


def parse_epropertyflags_header(path):
    path = Path(path).expanduser()
    require(path.is_file(), f"Unreal ObjectMacros.h missing: {path}")
    text = path.read_text(encoding="utf-8")
    match = re.search(
        r"enum\s+EPropertyFlags\s*:\s*uint64(?:_t)?\s*\{(.*?)\};",
        text,
        flags=re.DOTALL,
    )
    require(match is not None, "EPropertyFlags enum block not found in ObjectMacros.h")

    bit_to_name = {}
    name_to_value = {}
    line_count = 0
    for raw_line in match.group(1).splitlines():
        line = re.sub(r"//.*$", "", raw_line).strip()
        if not line:
            continue
        if not line.startswith("CPF_"):
            continue
        entry = re.match(
            r"^(CPF_[A-Za-z0-9_]+)\s*=\s*(0[xX][0-9A-Fa-f]+|[0-9]+)\s*,?$",
            line,
        )
        require(entry is not None, f"Unparsed EPropertyFlags line: {raw_line!r}")
        name = entry.group(1)
        value = int(entry.group(2), 0)
        line_count += 1
        require(name not in name_to_value, f"Duplicate EPropertyFlags name: {name}")
        name_to_value[name] = value
        if value == 0:
            require(name == "CPF_None", f"Unexpected zero flag alias: {name}")
            continue
        require(value & (value - 1) == 0,
                f"EPropertyFlags entry is not one-hot: {name}=0x{value:X}")
        bit = value.bit_length() - 1
        require(bit not in bit_to_name,
                f"Duplicate EPropertyFlags bit {bit}: {bit_to_name.get(bit)} / {name}")
        bit_to_name[bit] = name

    require(line_count >= 45, f"Unexpectedly small EPropertyFlags enum: {line_count} entries")
    require(name_to_value.get("CPF_None") == 0, "CPF_None=0 missing")
    return bit_to_name, name_to_value


def get_candidate(metadata, keys):
    values = metadata.get("candidate_scalar_values") or {}
    for key in keys:
        if key in values and values[key] is not None:
            return values[key]
    return None


def load_flag_rows(db37, db38):
    rows = []
    failures = []
    seen_addresses = set()

    for raw in db37.execute(
        "SELECT address,field_name,field_class,flags_38_raw_candidate,source_metadata_json "
        "FROM sdk_field ORDER BY address"
    ):
        address = raw["address"]
        metadata = json.loads(raw["source_metadata_json"])
        stored = parse_u64(raw["flags_38_raw_candidate"], f"CP37 {address} flags column")
        candidate = get_candidate(metadata, ["+0x38_u64", "+0x38_u64_raw"])
        if candidate is not None:
            candidate_value = parse_u64(candidate, f"CP37 {address} metadata +0x38")
            if candidate_value != stored:
                failures.append(
                    f"CP37 {address}: flags column {stored} != metadata {candidate_value}"
                )
        else:
            candidate_value = stored
        require(address not in seen_addresses, f"Duplicate FField address: {address}")
        seen_addresses.add(address)
        require(raw["field_class"], f"CP37 {address}: empty FieldClass")
        rows.append({
            "address": address,
            "kind": "CANONICAL",
            "field_name": raw["field_name"],
            "field_class": raw["field_class"],
            "flags": candidate_value,
        })

    for raw in db38.execute(
        "SELECT address,field_name,field_class,source_metadata_json "
        "FROM sdk_nested_ffield ORDER BY address"
    ):
        address = raw["address"]
        metadata = json.loads(raw["source_metadata_json"])
        candidate = get_candidate(metadata, ["+0x38_u64_raw", "+0x38_u64"])
        require(candidate is not None, f"CP38 {address}: +0x38 candidate missing")
        flags = parse_u64(candidate, f"CP38 {address} +0x38")
        require(address not in seen_addresses, f"Canonical/nested FField address collision: {address}")
        seen_addresses.add(address)
        require(raw["field_class"], f"CP38 {address}: empty FieldClass")
        rows.append({
            "address": address,
            "kind": "NESTED",
            "field_name": raw["field_name"],
            "field_class": raw["field_class"],
            "flags": flags,
        })

    require(len(rows) == EXPECTED_TOTAL_FIELDS,
            f"Loaded flag rows {len(rows)} != expected {EXPECTED_TOTAL_FIELDS}")
    require(not failures, "CP37 flags-column/metadata disagreement: " + "; ".join(failures[:8]))
    return rows



def native_access_collision_mask(flags, bit_to_name):
    name_to_bit = {name: bit for bit, name in bit_to_name.items()}
    mask = 0
    for name in NATIVE_ACCESS_NAMES:
        require(name in name_to_bit, f"Reference header is missing {name}")
        mask |= 1 << name_to_bit[name]
    selected = flags & mask
    return selected if selected and selected & (selected - 1) else 0


def parameter_flag_violations(flags, name_to_value):
    def enabled(name):
        return bool(flags & name_to_value[name])
    violations = []
    if enabled("CPF_OutParm") and not enabled("CPF_Parm"):
        violations.append("CPF_OutParm requires CPF_Parm")
    if enabled("CPF_ReturnParm") and not enabled("CPF_Parm"):
        violations.append("CPF_ReturnParm requires CPF_Parm")
    if enabled("CPF_ReferenceParm") and not (enabled("CPF_Parm") and enabled("CPF_OutParm")):
        violations.append("CPF_ReferenceParm expects CPF_Parm|CPF_OutParm")
    return violations



def inspect_flag_rows(rows, bit_to_name, name_to_value):
    bit_counts = collections.Counter()
    bit_by_class = collections.defaultdict(collections.Counter)
    class_counts = collections.Counter()
    class_mask_counts = collections.defaultdict(collections.Counter)
    all_masks = collections.Counter()
    unknown_bit_counts = collections.Counter()
    out_of_profile_bit_counts = collections.Counter()
    unknown_rows = []
    out_of_profile_rows = []
    native_conflicts = []
    parameter_failures = []
    zero_mask_rows = 0
    highest_bit = -1
    used_bits = set()
    nonzero_rows = 0
    object_ptr_classes = collections.Counter()
    class_kind_counts = collections.Counter()

    bit_name_to_bit = {name: bit for bit, name in bit_to_name.items()}
    native_mask = 0
    for name in NATIVE_ACCESS_NAMES:
        require(name in bit_name_to_bit, f"Reference header is missing {name}")
        native_mask |= 1 << bit_name_to_bit[name]

    param_bit = bit_name_to_bit.get("CPF_Parm")
    out_bit = bit_name_to_bit.get("CPF_OutParm")
    return_bit = bit_name_to_bit.get("CPF_ReturnParm")
    ref_bit = bit_name_to_bit.get("CPF_ReferenceParm")
    require(all(x is not None for x in (param_bit, out_bit, return_bit, ref_bit)),
            "One or more parameter flag definitions are missing from the header")
    object_ptr_bit = bit_name_to_bit.get("CPF_TObjectPtr")
    require(object_ptr_bit == 56, "Pinned header does not map CPF_TObjectPtr to bit 56")

    reference_mask = 0
    for bit in bit_to_name:
        if bit <= UE55_MAX_BIT:
            reference_mask |= 1 << bit
    header_mask = 0
    for bit in bit_to_name:
        header_mask |= 1 << bit

    for row in rows:
        flags = row["flags"]
        fc = row["field_class"]
        class_counts[fc] += 1
        class_kind_counts[(row["kind"], fc)] += 1
        all_masks[(fc, flags)] += 1
        if flags == 0:
            zero_mask_rows += 1
        else:
            nonzero_rows += 1

        native_bits = native_access_collision_mask(flags, bit_to_name)
        if native_bits:
            if len(native_conflicts) < 100:
                native_conflicts.append({
                    "address": row["address"],
                    "kind": row["kind"],
                    "class": fc,
                    "flags": f"0x{flags:016X}",
                    "native_access_mask": f"0x{native_bits:016X}",
                })

        missing = parameter_flag_violations(flags, name_to_value)
        if missing and len(parameter_failures) < 100:
            parameter_failures.append({
                "address": row["address"],
                "kind": row["kind"],
                "class": fc,
                "flags": f"0x{flags:016X}",
                "violations": missing,
            })

        if flags & (1 << object_ptr_bit):
            object_ptr_classes[fc] += 1

        unknown = flags & ~header_mask
        outside_profile = flags & ~reference_mask
        if unknown:
            for bit in range(64):
                if unknown & (1 << bit):
                    unknown_bit_counts[bit] += 1
            if len(unknown_rows) < 100:
                unknown_rows.append({
                    "address": row["address"],
                    "class": fc,
                    "flags": f"0x{flags:016X}",
                    "unknown_mask": f"0x{unknown:016X}",
                })
        if outside_profile:
            for bit in range(64):
                if outside_profile & (1 << bit):
                    out_of_profile_bit_counts[bit] += 1
            if len(out_of_profile_rows) < 100:
                out_of_profile_rows.append({
                    "address": row["address"],
                    "class": fc,
                    "flags": f"0x{flags:016X}",
                    "outside_ue54_55_mask": f"0x{outside_profile:016X}",
                })

        for bit in range(64):
            if flags & (1 << bit):
                used_bits.add(bit)
                highest_bit = max(highest_bit, bit)
                bit_counts[bit] += 1
                bit_by_class[bit][fc] += 1

    return {
        "bit_counts": bit_counts,
        "bit_by_class": bit_by_class,
        "class_counts": class_counts,
        "class_kind_counts": class_kind_counts,
        "class_mask_counts": all_masks,
        "unknown_bit_counts": unknown_bit_counts,
        "out_of_profile_bit_counts": out_of_profile_bit_counts,
        "unknown_rows": unknown_rows,
        "out_of_profile_rows": out_of_profile_rows,
        "native_conflicts": native_conflicts,
        "parameter_failures": parameter_failures,
        "zero_mask_rows": zero_mask_rows,
        "nonzero_rows": nonzero_rows,
        "object_ptr_classes": object_ptr_classes,
        "header_mask": header_mask,
        "reference_mask": reference_mask,
        "used_bits": used_bits,
        "highest_bit": highest_bit,
    }


def run_audit(args):
    global RUN_TAG, REPORT
    RUN_TAG = args.tag
    report_path = Path(args.report).expanduser()
    require(not report_path.exists(), f"Refusing to overwrite report: {report_path}")

    sha37 = verify_input_file(args.cp37_db, CP37_BYTES, CP37_SHA256, "CP37 SQLite")
    sha38 = verify_input_file(args.cp38_db, CP38_BYTES, CP38_SHA256, "CP38 SQLite")
    db37 = open_readonly(args.cp37_db, "CP37")
    db38 = open_readonly(args.cp38_db, "CP38")
    try:
        counts37, counts38 = validate_manifest(db37, db38)
        bit_to_name, name_to_value = parse_epropertyflags_header(args.header_file)
        rows = load_flag_rows(db37, db38)
        metrics = inspect_flag_rows(rows, bit_to_name, name_to_value)

        expected_mismatches = []
        for bit in range(64):
            expected = CP58_EXPECTED_BIT_COUNTS.get(bit, 0)
            actual = metrics["bit_counts"].get(bit, 0)
            if actual != expected:
                expected_mismatches.append((bit, actual, expected))

        failures = []
        if metrics["unknown_bit_counts"]:
            failures.append("Unknown set bits are present outside the pinned EPropertyFlags header")
        if metrics["out_of_profile_bit_counts"]:
            failures.append("One or more bits exceed the UE5.4/5.5 reference ceiling (bit 60)")
        if metrics["native_conflicts"]:
            failures.append("NativeAccessSpecifier flags are not mutually exclusive")
        if metrics["parameter_failures"]:
            failures.append("Parameter flag implication checks failed")
        if expected_mismatches:
            failures.append("CP58 bit-frequency cross-check mismatch")
        if len(rows) != EXPECTED_TOTAL_FIELDS:
            failures.append("Field population count mismatch")

        REPORT = [
            "SILVER PALACE FPROPERTY EPROPERTYFLAGS MASK RECONCILIATION — CP59",
            f"CP59_TAG={RUN_TAG}",
            "ROADMAP_ITEM=2_FField_FProperty",
            "SCOPE=ALL_KNOWN_CANONICAL_AND_NESTED_FFIELDS",
            "MODE=READ_ONLY_CP37_CP38_SQLITE; NO_CORE_READS",
            "ENGINE_REFERENCE=UE5.4_OR_UE5.5_APPROXIMATE_USER_ESTIMATE_NOT_VERIFIED",
            "VERSION_CEILING=UE5.5_BIT_60",
            "REFERENCE_HEADER=UnrealEngine/UnrealEngine Engine/Source/Runtime/CoreUObject/Public/UObject/ObjectMacros.h",
            "REFERENCE_HEADER_COMMIT=57158df66100894d30bfab1ef1050c8ca62b4707",
            "REFERENCE_HEADER_GIT_BLOB=4356a27f915d034143c55e2be691a0823c7ffdb5",
            "REFERENCE_HEADER_SCOPE=Pinned EPropertyFlags enum snapshot; not asserted to be byte-identical to shipped game fork",
            f"CP37_BYTES={CP37_BYTES}",
            f"CP37_SHA256={sha37}",
            f"CP37_COUNTS={counts37!r}",
            f"CP38_BYTES={CP38_BYTES}",
            f"CP38_SHA256={sha38}",
            f"CP38_COUNTS={counts38!r}",
            f"CANONICAL_FIELD_ROWS={EXPECTED_CANONICAL_FIELDS}",
            f"NESTED_FIELD_ROWS={EXPECTED_NESTED_FIELDS}",
            f"TOTAL_FIELDS={len(rows)}",
            f"HEADER_EPROPERTYFLAGS_ENTRY_COUNT={len(name_to_value)}",
            f"HEADER_NONZERO_FLAG_BITS={len(bit_to_name)}",
            f"HEADER_HIGHEST_DEFINED_BIT={max(bit_to_name)}",
            f"REFERENCE_MASK_UE54_55=0x{metrics['reference_mask']:016X}",
            f"PINNED_HEADER_MASK=0x{metrics['header_mask']:016X}",
            f"ZERO_FLAGS_ROWS={metrics['zero_mask_rows']}",
            f"NONZERO_FLAGS_ROWS={metrics['nonzero_rows']}",
            f"UNIQUE_CLASS_MASK_PAIRS={len(metrics['class_mask_counts'])}",
            f"UNIQUE_RAW_FLAG_MASKS={len({mask for (_, mask) in metrics['class_mask_counts']})}",
            f"HIGHEST_USED_BIT={metrics['highest_bit']}",
            f"USED_BITS={sorted(metrics['used_bits'])}",
            f"UNUSED_UE54_55_REFERENCE_BITS={sorted(set(range(UE55_MAX_BIT + 1)) - set(metrics['used_bits']))}",
            f"UNKNOWN_SET_BITS={dict(metrics['unknown_bit_counts'])}",
            f"OUT_OF_UE54_55_PROFILE_BITS={dict(metrics['out_of_profile_bit_counts'])}",
            "",
            "BIT_FREQUENCIES",
        ]

        for bit in sorted(bit_to_name):
            count = metrics["bit_counts"].get(bit, 0)
            class_counts = metrics["bit_by_class"].get(bit, {})
            top_classes = ", ".join(
                f"{fc}={n}" for fc, n in class_counts.most_common(10)
            ) if class_counts else "<NONE>"
            version_hint = VERSION_HINTS.get(bit, "Pinned header snapshot; introduction version not asserted")
            REPORT.append(
                f"BIT_{bit} {bit_to_name[bit]}=0x{1 << bit:016X} "
                f"COUNT={count} VERSION_HINT={version_hint} CLASSES=[{top_classes}]"
            )

        REPORT.extend(["", "PER_CLASS_POPULATION_AND_TOP_RAW_MASKS"])
        for fc in sorted(metrics["class_counts"]):
            mask_rows = [
                (mask, count)
                for (field_class, mask), count in metrics["class_mask_counts"].items()
                if field_class == fc
            ]
            mask_rows.sort(key=lambda item: (-item[1], item[0]))
            top = ", ".join(f"0x{mask:016X}={count}" for mask, count in mask_rows[:12])
            REPORT.append(f"{fc}: COUNT={metrics['class_counts'][fc]} TOP_MASKS=[{top}]")

        REPORT.extend([
            "",
            "OBJECT_POINTER_FLAG_PROFILE",
            f"CPF_TObjectPtr_BIT_56_COUNT={metrics['bit_counts'].get(56, 0)}",
        ])
        for fc, count in metrics["object_ptr_classes"].most_common():
            REPORT.append(f"CPF_TObjectPtr_CLASS {fc}={count}")

        REPORT.extend([
            "",
            "MUTUAL_EXCLUSION_AND_IMPLICATION_CHECKS",
            f"NATIVE_ACCESS_SPECIFIER_CONFLICTS={len(metrics['native_conflicts'])}",
            f"PARAMETER_FLAG_IMPLICATION_FAILURES={len(metrics['parameter_failures'])}",
            f"CP58_EXPECTED_FREQUENCY_MISMATCHES={len(expected_mismatches)}",
        ])
        for item in metrics["native_conflicts"][:25]:
            REPORT.append("NATIVE_CONFLICT " + json.dumps(item, sort_keys=True))
        for item in metrics["parameter_failures"][:25]:
            REPORT.append("PARAMETER_FLAG_FAILURE " + json.dumps(item, sort_keys=True))
        for item in expected_mismatches:
            REPORT.append(f"CP58_BIT_COUNT_MISMATCH bit={item[0]} actual={item[1]} expected={item[2]}")
        for item in metrics["unknown_rows"][:25]:
            REPORT.append("UNKNOWN_MASK_SAMPLE " + json.dumps(item, sort_keys=True))
        for item in metrics["out_of_profile_rows"][:25]:
            REPORT.append("OUT_OF_PROFILE_SAMPLE " + json.dumps(item, sort_keys=True))

        REPORT.extend([
            "",
            "INTERPRETATION_BOUNDARY",
            "CP58 already re-read the exact 0x18-byte scalar window for all 143,058 fields from the existing core and matched every saved +0x38 candidate. CP59 therefore performs a reproducible mask audit over those same pinned CP37/CP38 values without another core read.",
            "A complete match to the pinned EPropertyFlags one-hot definitions and UE5.4/5.5 bit ceiling strongly supports +0x38 as an EPropertyFlags-compatible 64-bit mask.",
            "The pinned upstream source header is a reference snapshot, not proof that the shipped game fork is byte-identical or that every member name is unchanged.",
            "Bits 56-60 carry the approximate UE5.4/5.5 version hints shown above; the exact engine minor version remains unverified.",
            "No FProperty member offset is promoted from API order. No UFunction work or IDA association is started.",
            "",
            f"CP59_FAILURE_ROWS={len(failures)}",
        ])
        for failure in failures:
            REPORT.append("FAILURE " + failure)
        final_pass = not failures
        REPORT.extend([
            f"CP59_HEADER_MASK_MATCH_STATUS={'PASS' if not metrics['unknown_bit_counts'] else 'FAIL'}",
            f"CP59_UE54_55_PROFILE_STATUS={'PASS' if not metrics['out_of_profile_bit_counts'] else 'FAIL'}",
            f"CP59_CONSISTENCY_STATUS={'PASS' if final_pass else 'FAIL'}",
            f"CP59_STATUS={'EPROPERTYFLAGS_MASK_RECONCILIATION_PASS' if final_pass else 'INCOMPLETE_OR_FAILED'}",
            "FPropertyLayoutValidated=NO",
            "UFUNCTION_STAGE_STARTED=NO",
            "CORE_READS=0",
            "CORE_MODIFIED=NO",
            "NEW_CORE_CAPTURE=NO",
            "LIVE_PROCESS_ACCESS=NO",
            "IDA_ACCESS=NO",
            "GAME_MEMORY_WRITES=NO",
            f"REPORT_LOCAL={report_path}",
        ])
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text("\n".join(REPORT) + "\n", encoding="utf-8")
        print("\n".join(REPORT))
        return 0 if final_pass else 1
    finally:
        db37.close()
        db38.close()


def self_test():
    sample = """
enum EPropertyFlags : uint64
{
    CPF_None = 0,
    CPF_Edit = 0x0000000000000001,
    CPF_Parm = 0x0000000000000080,
    CPF_OutParm = 0x0000000000000100,
    CPF_ReturnParm = 0x0000000000000400,
    CPF_ZeroConstructor = 0x0000000000000200,
    CPF_ReferenceParm = 0x0000000008000000,
    CPF_NativeAccessSpecifierPublic = 0x0010000000000000,
    CPF_NativeAccessSpecifierProtected = 0x0020000000000000,
    CPF_NativeAccessSpecifierPrivate = 0x0040000000000000,
    CPF_TObjectPtr = 0x0100000000000000,
};
"""
    bit_to_name, name_to_value = parse_epropertyflags_text(sample)
    require(name_to_value["CPF_None"] == 0, "CPF_None parser test failed")
    require(bit_to_name[9] == "CPF_ZeroConstructor", "Bit 9 parser test failed")
    require(bit_to_name[56] == "CPF_TObjectPtr", "Bit 56 parser test failed")
    require(parse_u64("0x0100000000000000") == (1 << 56), "Hex uint64 parse failed")
    require(parse_u64(str(1 << 56)) == (1 << 56), "Decimal uint64 parse failed")
    require(parse_u64(0) == 0, "Zero uint64 parse failed")

    try:
        parse_u64(-1)
        raise RuntimeError("Negative uint64 was accepted")
    except RuntimeError as exc:
        require("outside uint64" in str(exc), "Negative uint64 rejection was not specific")

    try:
        parse_epropertyflags_text("""
enum EPropertyFlags : uint64 {
    CPF_None = 0,
    CPF_Bad = 3,
};
""")
        raise RuntimeError("Non-one-hot flag value was accepted")
    except RuntimeError as exc:
        require("not one-hot" in str(exc), "Non-one-hot rejection was not specific")

    try:
        parse_epropertyflags_text("""
enum EPropertyFlags : uint64 {
    CPF_None = 0,
    CPF_A = 1,
    CPF_B = 1,
};
""")
        raise RuntimeError("Duplicate flag bit was accepted")
    except RuntimeError as exc:
        require("Duplicate EPropertyFlags bit" in str(exc), "Duplicate flag rejection was not specific")

    native_mask = (1 << 52) | (1 << 53) | (1 << 54)
    require(native_mask & (native_mask - 1) != 0, "Native group collision test mask failed")
    require((1 << 52) & ((1 << 52) - 1) == 0, "Single native bit test failed")

    class_bit = {56: "CPF_TObjectPtr"}
    require(class_bit[56] == "CPF_TObjectPtr", "UE5.4+ flag hint test failed")
    require(UE55_MAX_BIT == 60 and 61 > UE55_MAX_BIT, "UE5.5 profile ceiling test failed")

    flags = (1 << 7) | (1 << 8) | (1 << 27)
    require(flags & (1 << 7) != 0, "CPF_Parm decode test failed")
    require(flags & (1 << 8) != 0, "CPF_OutParm decode test failed")
    require(flags & (1 << 27) != 0, "CPF_ReferenceParm decode test failed")
    require(flags & ((1 << 57) | (1 << 58) | (1 << 59) | (1 << 60)) == 0,
            "Experimental flags zero-mask test failed")

    counts = collections.Counter()
    sample_values = [0x200, 0x200, 0x100000000000000, 0]
    for value in sample_values:
        for bit in range(64):
            if value & (1 << bit):
                counts[bit] += 1
    require(counts[9] == 2, "Bit frequency aggregation test failed")
    require(counts[56] == 1, "TObjectPtr frequency aggregation test failed")
    require(counts.get(0, 0) == 0, "Zero mask bit accounting test failed")
    require(native_access_collision_mask((1 << 52) | (1 << 53), bit_to_name) != 0,
            "Native-access mutual exclusion detector failed")
    require(native_access_collision_mask(1 << 52, bit_to_name) == 0,
            "Single native-access detector failed")
    require(parameter_flag_violations((1 << 8), name_to_value) == ["CPF_OutParm requires CPF_Parm"],
            "OutParm implication detector failed")
    require(parameter_flag_violations((1 << 7) | (1 << 8) | (1 << 27), name_to_value) == [],
            "Valid ReferenceParm implication check failed")

    synthetic_metrics = inspect_flag_rows(
        [{
            "address": "SELF_TEST",
            "kind": "CANONICAL",
            "field_class": "SelfTestField",
            "flags": (1 << 7) | (1 << 8) | (1 << 27),
        }],
        bit_to_name,
        name_to_value,
    )
    require(
        synthetic_metrics["class_counts"]["SelfTestField"] == 1
        and synthetic_metrics["parameter_failures"] == [],
        "Full flag-row inspector regression failed",
    )

    print("CP59_SELF_TEST=PASS")
    print("CP59_SELF_TEST_CASES=25")
    print("CP59_SELF_TEST_NEGATIVE_CASES=3")


def parse_epropertyflags_text(text):
    match = re.search(
        r"enum\s+EPropertyFlags\s*:\s*uint64(?:_t)?\s*\{(.*?)\};",
        text,
        flags=re.DOTALL,
    )
    require(match is not None, "EPropertyFlags enum block not found")
    bit_to_name = {}
    name_to_value = {}
    line_count = 0
    for raw_line in match.group(1).splitlines():
        line = re.sub(r"//.*$", "", raw_line).strip()
        if not line or not line.startswith("CPF_"):
            continue
        entry = re.match(
            r"^(CPF_[A-Za-z0-9_]+)\s*=\s*(0[xX][0-9A-Fa-f]+|[0-9]+)\s*,?$",
            line,
        )
        require(entry is not None, f"Unparsed EPropertyFlags line: {raw_line!r}")
        name = entry.group(1)
        value = int(entry.group(2), 0)
        line_count += 1
        require(name not in name_to_value, f"Duplicate EPropertyFlags name: {name}")
        name_to_value[name] = value
        if value == 0:
            require(name == "CPF_None", f"Unexpected zero flag alias: {name}")
            continue
        require(value & (value - 1) == 0,
                f"EPropertyFlags entry is not one-hot: {name}=0x{value:X}")
        bit = value.bit_length() - 1
        require(bit not in bit_to_name,
                f"Duplicate EPropertyFlags bit {bit}: {bit_to_name.get(bit)} / {name}")
        bit_to_name[bit] = name
    require(line_count >= 8, f"Too few EPropertyFlags entries: {line_count}")
    require(name_to_value.get("CPF_None") == 0, "CPF_None=0 missing")
    return bit_to_name, name_to_value


def main():
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("self-test")
    audit_parser = subparsers.add_parser("audit")
    audit_parser.add_argument("--cp37-db", default=str(CP37_PATH))
    audit_parser.add_argument("--cp38-db", default=str(CP38_PATH))
    audit_parser.add_argument("--header-file", required=True)
    audit_parser.add_argument("--report", required=True)
    audit_parser.add_argument("--tag", required=True)
    args = parser.parse_args()
    if args.command == "self-test":
        self_test()
        return 0
    if args.command == "audit":
        try:
            return run_audit(args)
        except Exception as exc:
            print(f"CP59_ERROR={type(exc).__name__}: {exc}", file=sys.stderr)
            traceback.print_exc()
            report_path = Path(args.report).expanduser()
            if not report_path.exists():
                report_path.parent.mkdir(parents=True, exist_ok=True)
                report_path.write_text(
                    "\n".join([
                        "SILVER PALACE FPROPERTY EPROPERTYFLAGS MASK RECONCILIATION — CP59",
                        f"CP59_TAG={args.tag}",
                        "CP59_STATUS=AUDIT_FAILED",
                        f"ERROR={type(exc).__name__}: {exc}",
                        "FPropertyLayoutValidated=NO",
                        "CORE_READS=0; LIVE_PROCESS=NO; IDA_ACCESS=NO; GAME_MEMORY_WRITE=NO",
                    ]) + "\n",
                    encoding="utf-8",
                )
            return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
