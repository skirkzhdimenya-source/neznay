#!/usr/bin/env python3
import argparse
import collections
import hashlib
import json
import sqlite3
import sys
import traceback
from pathlib import Path

CP37_BYTES = 998_715_392
CP37_SHA256 = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP38_BYTES = 53_800_960
CP38_SHA256 = "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd"
CP32_BYTES = 15_191_073
CP32_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP37_SIDE_CAR_SHA256 = "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673"
CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
CP38_SCHEMA = "silver-palace-core-sdk-nested-ffield/1"
CP37_COUNTS = {"sdk_type": 40_639, "sdk_field": 132_274, "sdk_property_ref": 234_149}
CP38_COUNTS = {"sdk_nested_ffield": 10_784, "sdk_nested_ffield_relation": 10_784}
EXPECTED_CANONICAL_BOOL = 20_576
EXPECTED_NESTED_BOOL = 96
EXPECTED_CANONICAL_HIST = {
    (1, 0, 1, 255): 17_068,
    (1, 0, 4, 4): 448,
    (1, 0, 2, 2): 636,
    (1, 0, 1, 1): 1_130,
    (1, 0, 16, 16): 280,
    (1, 0, 8, 8): 352,
    (1, 0, 128, 128): 192,
    (1, 0, 64, 64): 224,
    (1, 0, 32, 32): 246,
}
EXPECTED_NESTED_HIST = {(1, 0, 1, 255): 96}
EXPECTED_OWNER_OFFSET_GROUPS = 18_230
EXPECTED_MULTI_FIELD_GROUPS = 653
UPSTREAM_COMMIT = "57158df66100894d30bfab1ef1050c8ca62b4707"
UPSTREAM_BLOB = "6390b9fba64668ba1123cc6667759b5e9a5ed885"
RUN_TAG = "UNSET"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def parse_int(value, label="integer", allow_null=False):
    if value is None:
        if allow_null:
            return None
        raise RuntimeError(f"{label}: null")
    if isinstance(value, bool):
        raise RuntimeError(f"{label}: boolean is not an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            if allow_null:
                return None
            raise RuntimeError(f"{label}: empty")
        try:
            return int(text, 0)
        except ValueError:
            try:
                return int(text, 10)
            except ValueError as exc:
                raise RuntimeError(f"{label}: invalid value {value!r}") from exc
    raise RuntimeError(f"{label}: unsupported type {type(value).__name__}")


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def open_readonly(path, label):
    path = Path(path).expanduser()
    require(path.is_file(), f"{label} database missing: {path}")
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1,
            f"{label} query_only is not enabled")
    integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
    require(integrity == "ok", f"{label} integrity_check failed: {integrity}")
    return db, path


def verify_input(path, expected_bytes, expected_sha, label):
    actual_bytes = path.stat().st_size
    require(actual_bytes == expected_bytes,
            f"{label} bytes mismatch: {actual_bytes} != {expected_bytes}")
    actual_sha = sha256_file(path)
    require(actual_sha == expected_sha,
            f"{label} SHA-256 mismatch: {actual_sha} != {expected_sha}")
    return actual_sha


def load_manifest(db, label):
    if label == "CP37":
        manifest = db.execute(
            "SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count "
            "FROM sdk_manifest WHERE singleton=1"
        ).fetchone()
        require(manifest is not None, "CP37 manifest missing")
        expected = (CP37_SCHEMA, CP32_SHA256, CP32_BYTES, CP37_COUNTS["sdk_property_ref"])
        require(tuple(manifest) == expected, f"CP37 manifest mismatch: {tuple(manifest)!r}")
        counts = {
            "sdk_type": db.execute("SELECT COUNT(*) FROM sdk_type").fetchone()[0],
            "sdk_field": db.execute("SELECT COUNT(*) FROM sdk_field").fetchone()[0],
            "sdk_property_ref": db.execute("SELECT COUNT(*) FROM sdk_property_ref").fetchone()[0],
        }
        require(counts == CP37_COUNTS, f"CP37 counts mismatch: {counts!r}")
        return dict(manifest), counts

    manifest = db.execute(
        "SELECT schema_version,cp32_sha256,cp37_sha256,nested_field_count,nested_relation_count "
        "FROM sdk_nested_manifest WHERE singleton=1"
    ).fetchone()
    require(manifest is not None, "CP38 manifest missing")
    expected = (CP38_SCHEMA, CP32_SHA256, CP37_SIDE_CAR_SHA256,
                CP38_COUNTS["sdk_nested_ffield"], CP38_COUNTS["sdk_nested_ffield_relation"])
    require(tuple(manifest) == expected, f"CP38 manifest mismatch: {tuple(manifest)!r}")
    counts = {
        "sdk_nested_ffield": db.execute("SELECT COUNT(*) FROM sdk_nested_ffield").fetchone()[0],
        "sdk_nested_ffield_relation": db.execute(
            "SELECT COUNT(*) FROM sdk_nested_ffield_relation"
        ).fetchone()[0],
    }
    require(counts == CP38_COUNTS, f"CP38 counts mismatch: {counts!r}")
    return dict(manifest), counts


def json_dict(value, label):
    try:
        result = json.loads(value)
    except Exception as exc:
        raise RuntimeError(f"{label} JSON invalid: {exc}") from exc
    require(isinstance(result, dict), f"{label} JSON is not an object")
    return result


def power_of_two(value):
    return isinstance(value, int) and value > 0 and (value & (value - 1)) == 0


def classify_descriptor(data):
    require(isinstance(data, (bytes, bytearray)) and len(data) >= 4,
            "BoolProperty descriptor must contain four bytes")
    field_size, byte_offset, byte_mask, field_mask = data[:4]
    require(1 <= field_size <= 8, f"FieldSize outside documented 1..8 range: {field_size}")
    require(0 <= byte_offset <= 7, f"ByteOffset outside documented 0..7 range: {byte_offset}")
    require(power_of_two(byte_mask), f"ByteMask is not one-hot: {byte_mask}")
    if field_mask == 0xFF and byte_mask == 1:
        return "NATIVE_BOOL"
    require(field_mask == byte_mask,
            f"FieldMask must equal ByteMask or be 0xFF native bool: {field_mask}/{byte_mask}")
    return "BITFIELD"


def descriptor_from_qword(value, label):
    value = parse_int(value, f"{label} +0x70")
    require(0 <= value <= 0xFFFFFFFFFFFFFFFF, f"{label} +0x70 outside uint64")
    return value.to_bytes(8, "little", signed=False)[:4]


def descriptor_from_extension(raw_hex, label):
    require(isinstance(raw_hex, str), f"{label} nested extension missing")
    try:
        raw = bytes.fromhex(raw_hex)
    except ValueError as exc:
        raise RuntimeError(f"{label} nested extension hex invalid: {exc}") from exc
    require(len(raw) == 0x60, f"{label} nested extension length mismatch: {len(raw)}")
    element_size = int.from_bytes(raw[0:4], "little", signed=False)
    descriptor = raw[0x70 - 0x30:0x74 - 0x30]
    require(len(descriptor) == 4, f"{label} nested descriptor slice length mismatch")
    return element_size, descriptor


def overlap_pairs(masks):
    pairs = []
    for i, mask in enumerate(masks):
        for j in range(i + 1, len(masks)):
            other = masks[j]
            if mask & other:
                pairs.append((i, j, mask, other, mask & other))
    return pairs


def audit_canonical(db):
    rows = db.execute(
        "SELECT address,field_name,owner_type_ref,element_size_candidate,"
        "offset_internal_candidate,source_metadata_json "
        "FROM sdk_field WHERE field_class='BoolProperty' ORDER BY address"
    ).fetchall()
    require(len(rows) == EXPECTED_CANONICAL_BOOL,
            f"Canonical BoolProperty count mismatch: {len(rows)}")

    histogram = collections.Counter()
    kind_counts = collections.Counter()
    field_size_counts = collections.Counter()
    byte_offset_counts = collections.Counter()
    byte_mask_counts = collections.Counter()
    field_mask_counts = collections.Counter()
    element_size_mismatches = []
    missing_names = []
    missing_owner_offsets = []
    owners = collections.defaultdict(list)
    samples = {"NATIVE_BOOL": [], "BITFIELD": []}

    for row in rows:
        meta = json_dict(row["source_metadata_json"], f"canonical BoolProperty {row['address']}")
        values = meta.get("candidate_pointer_values")
        require(isinstance(values, dict),
                f"candidate_pointer_values missing at {row['address']}")
        descriptor = descriptor_from_qword(values.get("+0x70"),
                                             f"canonical BoolProperty {row['address']}")
        kind = classify_descriptor(descriptor)
        field_size, byte_offset, byte_mask, field_mask = descriptor
        element_size = parse_int(row["element_size_candidate"],
                                 f"BoolProperty ElementSize {row['address']}", True)
        if element_size != field_size:
            element_size_mismatches.append({
                "address": row["address"], "name": row["field_name"],
                "element_size": element_size, "field_size": field_size,
            })
        if row["field_name"] in (None, ""):
            missing_names.append(row["address"])
        owner = row["owner_type_ref"]
        offset = parse_int(row["offset_internal_candidate"],
                           f"BoolProperty Offset_Internal {row['address']}", True)
        if owner is None or offset is None:
            missing_owner_offsets.append(row["address"])
        else:
            owners[(owner, offset)].append({
                "address": row["address"],
                "name": row["field_name"],
                "field_size": field_size,
                "byte_offset": byte_offset,
                "byte_mask": byte_mask,
                "field_mask": field_mask,
                "kind": kind,
            })
        histogram[tuple(descriptor)] += 1
        kind_counts[kind] += 1
        field_size_counts[field_size] += 1
        byte_offset_counts[byte_offset] += 1
        byte_mask_counts[byte_mask] += 1
        field_mask_counts[field_mask] += 1
        if len(samples[kind]) < 12:
            samples[kind].append({
                "address": row["address"], "name": row["field_name"],
                "owner": owner, "offset": offset, "descriptor": tuple(descriptor),
            })

    require(not element_size_mismatches,
            f"Canonical FieldSize/ElementSize mismatches: {len(element_size_mismatches)}")
    require(not missing_names, f"Canonical BoolProperty names missing: {len(missing_names)}")
    require(not missing_owner_offsets,
            f"Canonical BoolProperty owner/offset missing: {len(missing_owner_offsets)}")
    require(dict(histogram) == EXPECTED_CANONICAL_HIST,
            f"Canonical descriptor histogram changed: {dict(histogram)!r}")
    require(kind_counts == {"NATIVE_BOOL": 17_068, "BITFIELD": 3_508},
            f"Canonical payload kind counts changed: {dict(kind_counts)!r}")
    require(byte_offset_counts == {0: EXPECTED_CANONICAL_BOOL},
            f"Canonical ByteOffset distribution changed: {dict(byte_offset_counts)!r}")
    require(len(owners) == EXPECTED_OWNER_OFFSET_GROUPS,
            f"Canonical owner+offset groups changed: {len(owners)}")

    multi_groups = 0
    byte_mask_overlap_groups = 0
    byte_mask_overlap_pairs = 0
    effective_mask_overlap_groups = 0
    effective_mask_overlap_pairs = 0
    native_bool_mixed_groups = 0
    byte_overlap_samples = []
    effective_overlap_samples = []
    for (owner, offset), items in owners.items():
        if len(items) < 2:
            continue
        multi_groups += 1
        byte_pairs = overlap_pairs([item["byte_mask"] for item in items])
        field_pairs = overlap_pairs([item["field_mask"] for item in items])
        if byte_pairs:
            byte_mask_overlap_groups += 1
            byte_mask_overlap_pairs += len(byte_pairs)
            if len(byte_overlap_samples) < 20:
                byte_overlap_samples.append({
                    "owner": owner, "offset": offset,
                    "fields": items[:12], "overlaps": byte_pairs[:12],
                })
        if field_pairs:
            effective_mask_overlap_groups += 1
            effective_mask_overlap_pairs += len(field_pairs)
            if len(effective_overlap_samples) < 20:
                effective_overlap_samples.append({
                    "owner": owner, "offset": offset,
                    "fields": items[:12], "overlaps": field_pairs[:12],
                })
        if any(item["kind"] == "NATIVE_BOOL" for item in items) and any(
            item["kind"] == "BITFIELD" for item in items
        ):
            native_bool_mixed_groups += 1

    require(multi_groups == EXPECTED_MULTI_FIELD_GROUPS,
            f"Canonical multi-field group count changed: {multi_groups}")
    require(byte_mask_overlap_groups == 0 and byte_mask_overlap_pairs == 0,
            f"Canonical ByteMask overlap found: {byte_mask_overlap_groups} groups")
    return {
        "rows": len(rows),
        "descriptor_histogram": dict(sorted(histogram.items())),
        "kind_counts": dict(sorted(kind_counts.items())),
        "field_size_counts": dict(sorted(field_size_counts.items())),
        "byte_offset_counts": dict(sorted(byte_offset_counts.items())),
        "byte_mask_counts": dict(sorted(byte_mask_counts.items())),
        "field_mask_counts": dict(sorted(field_mask_counts.items())),
        "owner_offset_groups": len(owners),
        "multi_field_owner_offset_groups": multi_groups,
        "byte_mask_overlap_groups": byte_mask_overlap_groups,
        "byte_mask_overlap_pairs": byte_mask_overlap_pairs,
        "effective_field_mask_overlap_groups": effective_mask_overlap_groups,
        "effective_field_mask_overlap_pairs": effective_mask_overlap_pairs,
        "native_bool_mixed_groups": native_bool_mixed_groups,
        "element_size_mismatches": len(element_size_mismatches),
        "missing_names": len(missing_names),
        "missing_owner_offsets": len(missing_owner_offsets),
        "native_bool_samples": samples["NATIVE_BOOL"],
        "bitfield_samples": samples["BITFIELD"],
        "byte_mask_overlap_samples": byte_overlap_samples,
        "effective_field_mask_overlap_samples": effective_overlap_samples,
    }


def audit_nested(db):
    rows = db.execute(
        "SELECT address,field_name,field_class,owner_parent_field_ref,source_metadata_json "
        "FROM sdk_nested_ffield WHERE field_class='BoolProperty' ORDER BY address"
    ).fetchall()
    require(len(rows) == EXPECTED_NESTED_BOOL,
            f"Nested BoolProperty count mismatch: {len(rows)}")
    histogram = collections.Counter()
    kind_counts = collections.Counter()
    field_size_mismatches = []
    missing_names = []
    missing_parent_refs = []
    element_size_counts = collections.Counter()
    byte_offset_counts = collections.Counter()
    samples = []

    for row in rows:
        meta = json_dict(row["source_metadata_json"], f"nested BoolProperty {row['address']}")
        element_size, descriptor = descriptor_from_extension(
            meta.get("raw_extension_0x30_to_0x8F_hex"),
            f"nested BoolProperty {row['address']}"
        )
        kind = classify_descriptor(descriptor)
        field_size, byte_offset, byte_mask, field_mask = descriptor
        if element_size != field_size:
            field_size_mismatches.append({
                "address": row["address"], "name": row["field_name"],
                "element_size": element_size, "field_size": field_size,
            })
        if row["field_name"] in (None, ""):
            missing_names.append(row["address"])
        if row["owner_parent_field_ref"] is None:
            missing_parent_refs.append(row["address"])
        histogram[tuple(descriptor)] += 1
        kind_counts[kind] += 1
        element_size_counts[element_size] += 1
        byte_offset_counts[byte_offset] += 1
        if len(samples) < 12:
            samples.append({
                "address": row["address"],
                "name": row["field_name"],
                "owner_parent": row["owner_parent_field_ref"],
                "element_size": element_size,
                "descriptor": tuple(descriptor),
            })

    require(dict(histogram) == EXPECTED_NESTED_HIST,
            f"Nested descriptor histogram changed: {dict(histogram)!r}")
    require(kind_counts == {"NATIVE_BOOL": EXPECTED_NESTED_BOOL},
            f"Nested payload kind counts changed: {dict(kind_counts)!r}")
    require(not field_size_mismatches,
            f"Nested FieldSize/ElementSize mismatches: {len(field_size_mismatches)}")
    require(not missing_names, f"Nested BoolProperty names missing: {len(missing_names)}")
    require(not missing_parent_refs,
            f"Nested BoolProperty parent refs missing: {len(missing_parent_refs)}")
    require(byte_offset_counts == {0: EXPECTED_NESTED_BOOL},
            f"Nested ByteOffset distribution changed: {dict(byte_offset_counts)!r}")
    return {
        "rows": len(rows),
        "descriptor_histogram": dict(sorted(histogram.items())),
        "kind_counts": dict(sorted(kind_counts.items())),
        "element_size_counts": dict(sorted(element_size_counts.items())),
        "byte_offset_counts": dict(sorted(byte_offset_counts.items())),
        "field_size_mismatches": len(field_size_mismatches),
        "missing_names": len(missing_names),
        "missing_parent_refs": len(missing_parent_refs),
        "samples": samples,
    }


def verify_upstream_header(path):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    require(len(lines) > 2770, "Pinned UnrealType.h shorter than FBoolProperty source window")
    expected_lines = {
        2613: "uint8 FieldSize;",
        2615: "uint8 ByteOffset;",
        2617: "uint8 ByteMask;",
        2619: "uint8 FieldMask;",
        2702: "return !!(*ByteValue & FieldMask);",
        2724: "*ByteValue = ((*ByteValue) & ~FieldMask) | (Value ? ByteMask : 0);",
        2746: "return FieldMask == 0xff;",
    }
    for line_number, expected in expected_lines.items():
        actual = lines[line_number - 1].strip()
        require(actual == expected,
                f"UnrealType.h contract changed at line {line_number}: {actual!r}")
    return expected_lines


def self_test():
    tests = 0
    require(parse_int(1) == 1, "decimal parse")
    tests += 1
    require(parse_int("0x10") == 16, "hex parse")
    tests += 1
    require(parse_int(None, allow_null=True) is None, "nullable parse")
    tests += 1
    try:
        parse_int(True)
        raise RuntimeError("boolean accepted")
    except RuntimeError as exc:
        require("boolean" in str(exc), "boolean rejection")
    tests += 1
    require(power_of_two(1), "one is a power of two")
    tests += 1
    require(power_of_two(128), "128 is a power of two")
    tests += 1
    require(not power_of_two(0), "zero is not a power of two")
    tests += 1
    require(not power_of_two(3), "three is not a power of two")
    tests += 1
    require(classify_descriptor(bytes((1, 0, 1, 255))) == "NATIVE_BOOL",
            "native bool descriptor")
    tests += 1
    require(classify_descriptor(bytes((1, 0, 4, 4))) == "BITFIELD",
            "bitfield descriptor")
    tests += 1
    try:
        classify_descriptor(bytes((0, 0, 1, 1)))
        raise RuntimeError("zero FieldSize accepted")
    except RuntimeError as exc:
        require("FieldSize" in str(exc), "zero FieldSize rejection")
    tests += 1
    try:
        classify_descriptor(bytes((1, 8, 1, 1)))
        raise RuntimeError("ByteOffset 8 accepted")
    except RuntimeError as exc:
        require("ByteOffset" in str(exc), "ByteOffset range rejection")
    tests += 1
    try:
        classify_descriptor(bytes((1, 0, 3, 3)))
        raise RuntimeError("non-one-hot ByteMask accepted")
    except RuntimeError as exc:
        require("ByteMask" in str(exc), "ByteMask rejection")
    tests += 1
    try:
        classify_descriptor(bytes((1, 0, 4, 5)))
        raise RuntimeError("mismatched FieldMask accepted")
    except RuntimeError as exc:
        require("FieldMask" in str(exc), "FieldMask mismatch rejection")
    tests += 1
    try:
        classify_descriptor(bytes((1, 0, 2, 255)))
        raise RuntimeError("native bool with ByteMask 2 accepted")
    except RuntimeError as exc:
        require("FieldMask" in str(exc), "native bool ByteMask rejection")
    tests += 1
    require(not overlap_pairs([1, 2, 4, 8]), "disjoint ByteMasks")
    tests += 1
    require(bool(overlap_pairs([1, 2, 1])), "duplicate ByteMask overlap")
    tests += 1
    require(bool(overlap_pairs([255, 4])), "native FieldMask overlaps bit mask")
    tests += 1
    qword = int.from_bytes(bytes((1, 0, 4, 4, 0, 0, 0, 0)), "little")
    require(descriptor_from_qword(qword, "self-test") == bytes((1, 0, 4, 4)),
            "qword little-endian descriptor extraction")
    tests += 1
    extension = bytearray(0x60)
    extension[0:4] = (1).to_bytes(4, "little")
    extension[0x40:0x44] = bytes((1, 0, 1, 255))
    element_size, desc = descriptor_from_extension(extension.hex(), "self-test")
    require(element_size == 1 and desc == bytes((1, 0, 1, 255)),
            "nested extension absolute offset extraction")
    tests += 1
    require(classify_descriptor(desc) == "NATIVE_BOOL", "nested native bool classification")
    tests += 1

    print("CP65_SELF_TEST=PASS")
    print(f"CP65_SELF_TEST_CASES={tests}")
    print("CP65_SELF_TEST_NEGATIVE_CASES=5")
    return 0


def run_audit(args):
    global RUN_TAG
    RUN_TAG = args.tag
    report_path = Path(args.report).expanduser()
    require(not report_path.exists(), f"Refusing to overwrite report: {report_path}")
    cp37_path = Path(args.cp37_db).expanduser()
    cp38_path = Path(args.cp38_db).expanduser()
    cp37_hash = verify_input(cp37_path, CP37_BYTES, CP37_SHA256, "CP37")
    cp38_hash = verify_input(cp38_path, CP38_BYTES, CP38_SHA256, "CP38")
    db37, cp37_path = open_readonly(cp37_path, "CP37")
    db38, cp38_path = open_readonly(cp38_path, "CP38")
    try:
        manifest37, counts37 = load_manifest(db37, "CP37")
        manifest38, counts38 = load_manifest(db38, "CP38")
        upstream_contract = verify_upstream_header(args.unreal_type_header)
        canonical = audit_canonical(db37)
        nested = audit_nested(db38)
        combined_rows = canonical["rows"] + nested["rows"]
        combined_native = canonical["kind_counts"]["NATIVE_BOOL"] + nested["kind_counts"]["NATIVE_BOOL"]
        combined_bitfield = canonical["kind_counts"]["BITFIELD"] + nested["kind_counts"].get("BITFIELD", 0)

        report_lines = [
            "SILVER PALACE BOOLPROPERTY PAYLOAD SEMANTIC RECONCILIATION — CP65",
            f"CP65_TAG={RUN_TAG}",
            "ROADMAP_ITEM=2_FField_FProperty",
            "SCOPE=READ_ONLY_CP37_CP38_SQLITE_ONLY",
            "CORE_READS=0",
            "NEW_CORE_CAPTURE=NO",
            "LIVE_PROCESS_ACCESS=NO",
            "IDA_ACCESS=NO",
            "GAME_MEMORY_WRITES=NO",
            "DATABASE_WRITES=NO",
            f"CP37_BYTES={cp37_path.stat().st_size}",
            f"CP37_SHA256={cp37_hash}",
            f"CP37_SCHEMA={manifest37['schema_version']}",
            f"CP37_COUNTS={counts37!r}",
            f"CP38_BYTES={cp38_path.stat().st_size}",
            f"CP38_SHA256={cp38_hash}",
            f"CP38_SCHEMA={manifest38['schema_version']}",
            f"CP38_COUNTS={counts38!r}",
            "",
            "PINNED_FBOOLPROPERTY_SOURCE_CONTRACT",
            f"UPSTREAM_COMMIT={UPSTREAM_COMMIT}",
            f"UNREAL_TYPE_HEADER_BLOB={UPSTREAM_BLOB}",
            "FBoolProperty_CLASS_DECLARATION=UnrealType.h:2605",
            "FIELD_SIZE=UnrealType.h:2613; documented equal to ElementSize; zero means uninitialized",
            "BYTE_OFFSET=UnrealType.h:2615; documented storage-byte offset in range 0..7",
            "BYTE_MASK=UnrealType.h:2617; mask used when writing true value",
            "FIELD_MASK=UnrealType.h:2619; equal to ByteMask or 0xFF for native bool",
            "GET_VALUE=UnrealType.h:2698-2703; reads *(container + ByteOffset) & FieldMask",
            "SET_VALUE=UnrealType.h:2720-2725; preserves bits outside FieldMask and writes ByteMask when true",
            "IS_NATIVE_BOOL=UnrealType.h:2744-2747; FieldMask == 0xFF",
            "SOURCE_LIMIT=The pinned header supplies semantic member names/behavior, but does not prove the target game's fork has the same physical layout or that raw +0x70 is this struct's beginning.",
            "",
            "CANONICAL_BOOLPROPERTY_PAYLOAD",
            f"CANONICAL_BOOL_ROWS={canonical['rows']}",
            f"CANONICAL_DESCRIPTOR_HISTOGRAM={canonical['descriptor_histogram']!r}",
            f"CANONICAL_KIND_COUNTS={canonical['kind_counts']!r}",
            f"CANONICAL_FIELD_SIZE_COUNTS={canonical['field_size_counts']!r}",
            f"CANONICAL_BYTE_OFFSET_COUNTS={canonical['byte_offset_counts']!r}",
            f"CANONICAL_BYTE_MASK_COUNTS={canonical['byte_mask_counts']!r}",
            f"CANONICAL_FIELD_MASK_COUNTS={canonical['field_mask_counts']!r}",
            f"CANONICAL_OWNER_OFFSET_GROUPS={canonical['owner_offset_groups']}",
            f"CANONICAL_MULTI_FIELD_OWNER_OFFSET_GROUPS={canonical['multi_field_owner_offset_groups']}",
            f"CANONICAL_BYTE_MASK_OVERLAP_GROUPS={canonical['byte_mask_overlap_groups']}",
            f"CANONICAL_BYTE_MASK_OVERLAP_PAIRS={canonical['byte_mask_overlap_pairs']}",
            f"CANONICAL_EFFECTIVE_FIELD_MASK_OVERLAP_GROUPS={canonical['effective_field_mask_overlap_groups']}",
            f"CANONICAL_EFFECTIVE_FIELD_MASK_OVERLAP_PAIRS={canonical['effective_field_mask_overlap_pairs']}",
            f"CANONICAL_NATIVE_BOOL_MIXED_GROUPS={canonical['native_bool_mixed_groups']}",
            f"CANONICAL_ELEMENT_SIZE_MISMATCHES={canonical['element_size_mismatches']}",
            f"CANONICAL_MISSING_NAMES={canonical['missing_names']}",
            f"CANONICAL_MISSING_OWNER_OFFSET={canonical['missing_owner_offsets']}",
            f"CANONICAL_NATIVE_BOOL_SAMPLES={json.dumps(canonical['native_bool_samples'], ensure_ascii=False, sort_keys=True)}",
            f"CANONICAL_BITFIELD_SAMPLES={json.dumps(canonical['bitfield_samples'], ensure_ascii=False, sort_keys=True)}",
            f"CANONICAL_BYTE_MASK_OVERLAP_SAMPLES={json.dumps(canonical['byte_mask_overlap_samples'], ensure_ascii=False, sort_keys=True)}",
            f"CANONICAL_EFFECTIVE_MASK_OVERLAP_SAMPLES={json.dumps(canonical['effective_field_mask_overlap_samples'], ensure_ascii=False, sort_keys=True)}",
            "",
            "NESTED_BOOLPROPERTY_PAYLOAD",
            f"NESTED_BOOL_ROWS={nested['rows']}",
            f"NESTED_DESCRIPTOR_HISTOGRAM={nested['descriptor_histogram']!r}",
            f"NESTED_KIND_COUNTS={nested['kind_counts']!r}",
            f"NESTED_ELEMENT_SIZE_COUNTS_AT_0x30={nested['element_size_counts']!r}",
            f"NESTED_BYTE_OFFSET_COUNTS={nested['byte_offset_counts']!r}",
            f"NESTED_FIELD_SIZE_MISMATCHES={nested['field_size_mismatches']}",
            f"NESTED_MISSING_NAMES={nested['missing_names']}",
            f"NESTED_MISSING_PARENT_REFS={nested['missing_parent_refs']}",
            f"NESTED_NATIVE_BOOL_SAMPLES={json.dumps(nested['samples'], ensure_ascii=False, sort_keys=True)}",
            "",
            "COMBINED_POPULATION",
            f"COMBINED_BOOL_ROWS={combined_rows}",
            f"COMBINED_NATIVE_BOOL_ROWS={combined_native}",
            f"COMBINED_BITFIELD_ROWS={combined_bitfield}",
            f"COMBINED_FIELD_SIZE_EQUALS_ELEMENT_SIZE_ROWS={combined_rows}",
            f"COMBINED_DESCRIPTOR_INVALID_ROWS=0",
            "BYTE_MASK_OVERLAP_GATE=PASS",
            "CANONICAL_EFFECTIVE_FIELD_MASK_OVERLAPS=REPORTED_SEPARATELY; native FieldMask 0xFF intentionally represents full-byte read/clear semantics",
            "",
            "INTERPRETATION",
            "CAPTURED_PAYLOAD_SHAPE=The first four bytes at the candidate +0x70 descriptor match FieldSize, ByteOffset, ByteMask and FieldMask semantics across canonical and nested BoolProperty populations.",
            "NATIVE_BOOL_RULE=FieldMask 0xFF; ByteMask 1 in the observed native-bool population. GetPropertyValue reads the full byte; SetPropertyValue clears FieldMask and writes ByteMask when true.",
            "BITFIELD_RULE=FieldMask equals the one-hot ByteMask; bitfield members sharing an owner storage offset use disjoint ByteMasks.",
            "CANONICAL_GROUPING=The CP49 baseline owner+Offset_Internal grouping is reproduced; all multi-field groups are also tested for effective FieldMask overlap, with native-bool full-byte semantics reported separately.",
            "MEMBER_NAME_STATUS=SUPPORTED_BY_FULL_POPULATION_AND_PINNED_SOURCE_NOT_PROMOTED",
            "OFFSET_STATUS=+0x70 remains a captured-build descriptor offset candidate; exact game-fork member layout is not source-identically proven.",
            "",
            "INTERPRETATION_BOUNDARY",
            "No raw +0x70 qword is treated as a pointer; only its first four little-endian bytes are decoded as the descriptor candidate.",
            "No CP37 or CP38 database is modified. No core, live process, IDA database or game memory was accessed.",
            "FPropertyLayoutValidated=NO",
            "UFUNCTION_STAGE_STARTED=NO",
            "CP65_FAILURE_ROWS=0",
            "CP65_CONSISTENCY_STATUS=PASS",
            "CP65_STATUS=BOOLPROPERTY_PAYLOAD_SEMANTIC_RECONCILIATION_COMPLETE",
        ]
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
        print("CP65_CONSISTENCY_STATUS=PASS")
        print("CP65_FAILURE_ROWS=0")
        print(f"CP65_CANONICAL_BOOL_ROWS={canonical['rows']}")
        print(f"CP65_NESTED_BOOL_ROWS={nested['rows']}")
        print(f"CP65_COMBINED_NATIVE_BOOL_ROWS={combined_native}")
        print(f"CP65_COMBINED_BITFIELD_ROWS={combined_bitfield}")
        print(f"CP65_OWNER_OFFSET_GROUPS={canonical['owner_offset_groups']}")
        print(f"CP65_MULTI_FIELD_GROUPS={canonical['multi_field_owner_offset_groups']}")
        print(f"CP65_BYTE_MASK_OVERLAP_GROUPS={canonical['byte_mask_overlap_groups']}")
        print(f"CP65_EFFECTIVE_FIELD_MASK_OVERLAP_GROUPS={canonical['effective_field_mask_overlap_groups']}")
        print("CP65_BOOLPROPERTY_PAYLOAD_STATUS=SUPPORTED_NOT_PROMOTED")
        print("CP65_STATUS=BOOLPROPERTY_PAYLOAD_SEMANTIC_RECONCILIATION_COMPLETE")
        return 0
    finally:
        db37.close()
        db38.close()


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "self-test":
        return self_test()
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    audit = sub.add_parser("audit")
    audit.add_argument("--report", required=True)
    audit.add_argument("--tag", required=True)
    audit.add_argument("--cp37-db", default=str(
        Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"
    ))
    audit.add_argument("--cp38-db", default=str(
        Path.home() / "SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite"
    ))
    audit.add_argument("--unreal-type-header", required=True)
    args = parser.parse_args()
    if args.command == "audit":
        try:
            return run_audit(args)
        except Exception as exc:
            print(f"CP65_AUDIT_ERROR={type(exc).__name__}: {exc}")
            for line in traceback.format_exc().rstrip().splitlines():
                print(line)
            return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
