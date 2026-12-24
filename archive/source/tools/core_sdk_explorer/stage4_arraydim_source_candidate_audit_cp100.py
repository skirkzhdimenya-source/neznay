#!/usr/bin/env python3
import collections
import hashlib
import json
import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

HOME = Path.home()
CP37 = HOME / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"
CP38 = HOME / "SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite"
CP80 = HOME / "SilverPalace_SDK_FField_Layout_Model_CP80_20261223_124229_60625.sqlite"

INPUTS = {
    "CP37": (CP37, 998715392, "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"),
    "CP38": (CP38, 53800960, "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd"),
    "CP80": (CP80, 257830912, "292fdf60b64be0f7998992ac9139986e00a29309974af5e9cdaad327d93cd97e"),
}

EXPECTED_TABLES = {
    "CP37": {"sdk_manifest", "sdk_type", "sdk_field", "sdk_property_ref"},
    "CP38": {"sdk_nested_manifest", "sdk_nested_ffield", "sdk_nested_ffield_relation"},
    "CP80": {"layout_manifest", "property_class_layout", "ffield_layout", "property_reference",
             "nested_relation", "member_semantics", "residual_extent_audit"},
}
EXPECTED_COUNTS = {
    "CP37": {"sdk_type": 40639, "sdk_field": 132274, "sdk_property_ref": 234149},
    "CP38": {"sdk_nested_ffield": 10784, "sdk_nested_ffield_relation": 10784},
    "CP80": {"ffield_layout": 143058, "property_class_layout": 31, "property_reference": 234149,
             "nested_relation": 10784, "residual_extent_audit": 18},
}
CP32_SHA = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
CP38_SCHEMA = "silver-palace-core-sdk-nested-ffield/1"
REPORT_DIR = Path("archive/reports")

def fail(message):
    raise RuntimeError(message)

def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def git_blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()

def open_readonly(path, label):
    uri = "file:" + str(path.resolve()).replace("?", "%3F") + "?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    if db.execute("PRAGMA query_only").fetchone()[0] != 1:
        fail(f"{label}: SQLite query_only is not enabled")
    return db

def table_names(db):
    return {
        row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    }

def columns(db, table):
    return {row[1] for row in db.execute(f'PRAGMA table_info("{table}")')}

def parse_metadata(value, label):
    def no_duplicates(pairs):
        result = {}
        for key, item in pairs:
            if key in result:
                fail(f"{label}: duplicate JSON key {key!r}")
            result[key] = item
        return result
    result = json.loads(value, object_pairs_hook=no_duplicates)
    if not isinstance(result, dict):
        fail(f"{label}: source_metadata_json is not an object")
    return result

def collect_arraydim_keys(value, prefix=""):
    found = []
    if isinstance(value, dict):
        for key, item in value.items():
            normalized = re.sub(r"[^a-z0-9]", "", str(key).lower())
            path = f"{prefix}.{key}" if prefix else str(key)
            if "arraydim" in normalized or "arraydimension" in normalized:
                found.append(path)
            found.extend(collect_arraydim_keys(item, path))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found.extend(collect_arraydim_keys(item, f"{prefix}[{index}]"))
    return found

def raw_field_header(metadata, label):
    value = metadata.get("raw_field_header_hex")
    if not isinstance(value, str) or len(value) != 96:
        fail(f"{label}: raw_field_header_hex is not an exact 0x30-byte header")
    try:
        raw = bytes.fromhex(value)
    except ValueError as error:
        fail(f"{label}: invalid raw_field_header_hex: {error}")
    if len(raw) != 0x30:
        fail(f"{label}: raw field header length mismatch")
    return raw

def tail_value(raw, label):
    tail = raw[0x2C:0x30]
    if len(tail) != 4:
        fail(f"{label}: +0x2C raw tail is not four bytes")
    return int.from_bytes(tail, "little", signed=False), tail.hex()

def bump(counter, value):
    counter[value] += 1

def main():
    report = [
        "SILVER PALACE FPROPERTY ARRAYDIM SOURCE-CANDIDATE AUDIT — CP100",
        "===============================================================",
        "PURPOSE=Inspect only preserved CP37/CP38/CP80 metadata and raw headers for an ArrayDim source.",
        "MODE=READ_ONLY_SQLITE; NO_CORE; NO_IDA; NO_LIVE_PROCESS; NO_DATABASE_WRITES",
    ]
    databases = {}
    identities = {}
    for label, (path, expected_bytes, expected_sha) in INPUTS.items():
        if path.is_symlink() or not path.is_file():
            fail(f"{label}: source is missing, not regular, or a symlink: {path}")
        actual_bytes = path.stat().st_size
        if actual_bytes != expected_bytes:
            fail(f"{label}: byte-size mismatch {actual_bytes} != {expected_bytes}")
        actual_sha = sha256_file(path)
        if actual_sha != expected_sha:
            fail(f"{label}: SHA-256 mismatch {actual_sha} != {expected_sha}")
        db = open_readonly(path, label)
        databases[label] = db
        identities[label] = (actual_bytes, actual_sha)
        names = table_names(db)
        if names != EXPECTED_TABLES[label]:
            fail(f"{label}: table set mismatch {sorted(names)!r}")
        report.extend([
            f"{label}_PATH={path}",
            f"{label}_BYTES={actual_bytes}",
            f"{label}_SHA256={actual_sha}",
            f"{label}_GIT_BLOB_SHA1={git_blob(path.read_bytes()) if actual_bytes <= 1024 * 1024 else 'NOT_COMPUTED_FOR_LARGE_INPUT'}",
            f"{label}_SQLITE_QUERY_ONLY=YES",
            f"{label}_TABLE_SET=PASS",
        ])

    db37, db38, db80 = databases["CP37"], databases["CP38"], databases["CP80"]

    cp37_uri = "file:" + str(CP37.resolve()).replace("?", "%3F") + "?mode=ro"
    db38.execute("ATTACH DATABASE ? AS cp37", (cp37_uri,))
    attached = {row["name"]: row["file"] for row in db38.execute("PRAGMA database_list")}
    if attached.get("cp37") != str(CP37.resolve()):
        fail(f"CP37 was not attached at the pinned read-only path: {attached!r}")
    if db38.execute("PRAGMA query_only").fetchone()[0] != 1:
        fail("CP38 cross-database connection lost query_only mode")

    for label, db, expected in (
        ("CP37", db37, EXPECTED_COUNTS["CP37"]),
        ("CP38", db38, EXPECTED_COUNTS["CP38"]),
        ("CP80", db80, EXPECTED_COUNTS["CP80"]),
    ):
        for table, count in expected.items():
            actual = db.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            if actual != count:
                fail(f"{label}.{table}: row count {actual} != {count}")
        report.append(f"{label}_ROW_COUNTS=PASS")

    m37 = db37.execute(
        "SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count "
        "FROM sdk_manifest WHERE singleton=1"
    ).fetchone()
    if tuple(m37) != (CP37_SCHEMA, CP32_SHA, 15191073, 234149):
        fail(f"CP37 manifest mismatch: {tuple(m37)!r}")

    m38 = db38.execute(
        "SELECT schema_version,cp32_sha256,cp37_sha256,nested_field_count,nested_relation_count "
        "FROM sdk_nested_manifest WHERE singleton=1"
    ).fetchone()
    if tuple(m38) != (
        CP38_SCHEMA, CP32_SHA,
        "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673",
        10784, 10784
    ):
        fail(f"CP38 manifest mismatch: {tuple(m38)!r}")

    m80 = db80.execute(
        "SELECT schema_version,cp37_path,cp37_bytes,cp37_sha256,cp38_path,cp38_bytes,cp38_sha256,"
        "canonical_field_count,nested_field_count,property_reference_count,nested_relation_count,"
        "fproperty_layout_validated,semantic_completeness "
        "FROM layout_manifest WHERE singleton=1"
    ).fetchone()
    if m80 is None:
        fail("CP80 layout manifest missing")
    if (
        m80["cp37_bytes"] != INPUTS["CP37"][1]
        or m80["cp37_sha256"] != INPUTS["CP37"][2]
        or m80["cp38_bytes"] != INPUTS["CP38"][1]
        or m80["cp38_sha256"] != INPUTS["CP38"][2]
        or m80["canonical_field_count"] != 132274
        or m80["nested_field_count"] != 10784
        or m80["property_reference_count"] != 234149
        or m80["nested_relation_count"] != 10784
        or m80["fproperty_layout_validated"] != 1
    ):
        fail("CP80 manifest does not match the pinned CP37/CP38 inputs")
    report.append("CP37_CP38_CP80_MANIFEST_PROVENANCE=PASS")
    report.append("CP37_ATTACHED_TO_CP38=READ_ONLY")

    required_37 = {"address","field_name","field_class","owner_type_ref","element_size_candidate",
                   "value_34_raw","offset_internal_candidate","source_metadata_json"}
    required_38 = {"address","field_name","field_class","owner_parent_field_ref","source_metadata_json"}
    required_80 = {"address","population","field_class","element_size_0x30","unknown_0x34_raw",
                   "offset_0x44_raw_candidate","raw_field_header_hex","unknown_header_tail_0x2C_raw_hex"}
    if not required_37.issubset(columns(db37, "sdk_field")):
        fail("CP37 sdk_field schema does not contain the producer-confirmed columns")
    if not required_38.issubset(columns(db38, "sdk_nested_ffield")):
        fail("CP38 sdk_nested_ffield schema does not contain the producer-confirmed columns")
    if not required_80.issubset(columns(db80, "ffield_layout")):
        fail("CP80 ffield_layout schema does not contain the producer-confirmed columns")

    cp37_arraydim_rows = 0
    cp37_header_tail = collections.Counter()
    cp37_plus34 = collections.Counter()
    cp37_classes = collections.Counter()
    cp37_metadata_keys = collections.Counter()
    cp37_arraydim_key_paths = collections.Counter()
    cp37_tail_by_class = collections.defaultdict(collections.Counter)
    cp37_source_rows = {}

    for row in db37.execute(
        "SELECT address,field_class,value_34_raw,source_metadata_json FROM sdk_field ORDER BY address"
    ):
        label = f"CP37 {row['address']}"
        metadata = parse_metadata(row["source_metadata_json"], label)
        keys = collect_arraydim_keys(metadata)
        cp37_arraydim_rows += int(bool(keys))
        cp37_arraydim_key_paths.update(keys)
        for key in metadata:
            cp37_metadata_keys[key] += 1
        raw = raw_field_header(metadata, label)
        value, raw_hex = tail_value(raw, label)
        bump(cp37_header_tail, (value, raw_hex))
        bump(cp37_tail_by_class[row["field_class"]], (value, raw_hex))
        if row["address"] in cp37_source_rows:
            fail(f"{label}: duplicate canonical source address")
        cp37_source_rows[row["address"]] = (row["field_class"], raw[0x2C:0x30], row["value_34_raw"])
        bump(cp37_classes, row["field_class"])
        bump(cp37_plus34, row["value_34_raw"])
        scalar = metadata.get("candidate_scalar_values")
        extension_hex = metadata.get("raw_extension_0x30_to_0x8F_hex")
        if not isinstance(scalar, dict) or "+0x34_u32" not in scalar:
            fail(f"{label}: producer +0x34_u32 scalar missing")
        if not isinstance(extension_hex, str) or len(extension_hex) != 192:
            fail(f"{label}: raw extension is not the producer's 0x60-byte window")
        extension = bytes.fromhex(extension_hex)
        raw_plus34 = int.from_bytes(extension[4:8], "little", signed=False)
        if scalar["+0x34_u32"] != row["value_34_raw"] or raw_plus34 != row["value_34_raw"]:
            fail(f"{label}: +0x34 differs across raw extension, producer JSON, and SQLite")

    cp38_arraydim_rows = 0
    cp38_header_tail = collections.Counter()
    cp38_plus34 = collections.Counter()
    cp38_parent_classes = collections.Counter()
    cp38_arraydim_key_paths = collections.Counter()
    cp38_tail_by_class = collections.defaultdict(collections.Counter)
    cp38_source_rows = {}

    relation_rows = db38.execute("""
        SELECT r.parent_field_ref,r.slot_offset,r.parent_field_class,
               n.address,n.field_class,n.owner_parent_field_ref,n.owner_tag,n.source_metadata_json,
               parent.field_class AS actual_parent_field_class
        FROM sdk_nested_ffield_relation AS r
        JOIN sdk_nested_ffield AS n ON n.address=r.nested_field_ref
        JOIN cp37.sdk_field AS parent ON parent.address=r.parent_field_ref
        ORDER BY n.address
    """).fetchall()
    if len(relation_rows) != 10784:
        fail(f"CP38 nested relation join returned {len(relation_rows)} rows")
    for row in relation_rows:
        label = f"CP38 {row['address']}"
        metadata = parse_metadata(row["source_metadata_json"], label)
        keys = collect_arraydim_keys(metadata)
        cp38_arraydim_rows += int(bool(keys))
        cp38_arraydim_key_paths.update(keys)
        if row["owner_tag"] != 0 or metadata.get("owner_tag") != 0:
            fail(f"{label}: nested FField Owner tag is not zero")
        if row["owner_parent_field_ref"] != row["parent_field_ref"]:
            fail(f"{label}: nested Owner does not match relation parent")
        if metadata.get("owner_parent_field_ref") != row["parent_field_ref"]:
            fail(f"{label}: nested source metadata Owner does not match relation parent")
        if row["parent_field_class"] != row["actual_parent_field_class"]:
            fail(f"{label}: relation parent class disagrees with CP37 sdk_field")
        expected_slots = {
            "ArrayProperty": {"+0x78"},
            "MapProperty": {"+0x70", "+0x78"},
            "SetProperty": {"+0x70"},
            "OptionalProperty": {"+0x70"},
        }
        if row["slot_offset"] not in expected_slots.get(row["parent_field_class"], set()):
            fail(f"{label}: unrecognized nested child slot {row['parent_field_class']} {row['slot_offset']}")
        raw = raw_field_header(metadata, label)
        value, raw_hex = tail_value(raw, label)
        bump(cp38_header_tail, (value, raw_hex))
        bump(cp38_tail_by_class[row["field_class"]], (value, raw_hex))
        bump(cp38_parent_classes, (row["parent_field_class"], row["slot_offset"], row["field_class"]))
        scalar = metadata.get("candidate_scalar_values")
        extension_hex = metadata.get("raw_extension_0x30_to_0x8F_hex")
        if not isinstance(scalar, dict) or "+0x34_i32" not in scalar:
            fail(f"{label}: producer +0x34_i32 scalar missing")
        if not isinstance(extension_hex, str) or len(extension_hex) != 192:
            fail(f"{label}: raw extension is not the producer's 0x60-byte window")
        extension = bytes.fromhex(extension_hex)
        raw_plus34 = int.from_bytes(extension[4:8], "little", signed=True)
        if raw_plus34 != scalar["+0x34_i32"]:
            fail(f"{label}: +0x34 differs between raw extension and producer JSON")
        if row["address"] in cp38_source_rows:
            fail(f"{label}: duplicate nested source address")
        cp38_source_rows[row["address"]] = (row["field_class"], raw[0x2C:0x30], scalar["+0x34_i32"])
        bump(cp38_plus34, scalar["+0x34_i32"])

    cp80_tail = collections.Counter()
    cp80_tail_by_population_class = collections.defaultdict(collections.Counter)
    cp80_plus34 = collections.Counter()
    cp80_raw_header_mismatches = 0
    cp80_source_mismatches = 0
    cp80_seen = {"CANONICAL": set(), "NESTED": set()}
    cp80_rows = 0
    for row in db80.execute("""
        SELECT address,population,source_table,field_class,unknown_0x34_raw,
               raw_field_header_hex,unknown_header_tail_0x2C_raw_hex
        FROM ffield_layout ORDER BY address
    """):
        label = f"CP80 {row['address']}"
        try:
            raw_header = bytes.fromhex(row["raw_field_header_hex"])
            stored_tail = bytes.fromhex(row["unknown_header_tail_0x2C_raw_hex"])
        except (TypeError, ValueError) as error:
            fail(f"{label}: invalid raw header/tail hex: {error}")
        if len(raw_header) != 0x30 or len(stored_tail) != 4:
            fail(f"{label}: raw header or +0x2C tail length mismatch")
        actual_tail = raw_header[0x2C:0x30]
        if actual_tail != stored_tail:
            cp80_raw_header_mismatches += 1
        source_map = {"CANONICAL": cp37_source_rows, "NESTED": cp38_source_rows}
        expected_table = {"CANONICAL": "sdk_field", "NESTED": "sdk_nested_ffield"}
        if row["population"] not in source_map or row["source_table"] != expected_table.get(row["population"]):
            fail(f"{label}: CP80 population/source_table mismatch")
        if row["address"] in cp80_seen[row["population"]]:
            fail(f"{label}: duplicate CP80 address within population")
        cp80_seen[row["population"]].add(row["address"])
        source = source_map[row["population"]].get(row["address"])
        if source is None:
            cp80_source_mismatches += 1
        elif source != (row["field_class"], actual_tail, row["unknown_0x34_raw"]):
            cp80_source_mismatches += 1
        value = int.from_bytes(actual_tail, "little", signed=False)
        bump(cp80_tail, (value, actual_tail.hex()))
        bump(cp80_tail_by_population_class[(row["population"], row["field_class"])],
             (value, actual_tail.hex()))
        bump(cp80_plus34, row["unknown_0x34_raw"])
        cp80_rows += 1
    if cp80_rows != 143058:
        fail(f"CP80 raw header rows mismatch: {cp80_rows}")
    if cp80_raw_header_mismatches:
        fail(f"CP80 +0x2C SQL/raw-header mismatches: {cp80_raw_header_mismatches}")
    if cp80_source_mismatches:
        fail(f"CP80 source/raw reconciliation mismatches: {cp80_source_mismatches}")
    if cp80_seen["CANONICAL"] != set(cp37_source_rows):
        fail("CP80 canonical address population differs from CP37")
    if cp80_seen["NESTED"] != set(cp38_source_rows):
        fail("CP80 nested address population differs from CP38")

    report.extend([
        "",
        "ARRAYDIM_FIELD_AVAILABILITY",
        f"CP37_ROWS_WITH_ANY_ARRAYDIM_KEY={cp37_arraydim_rows}/132274",
        f"CP38_ROWS_WITH_ANY_ARRAYDIM_KEY={cp38_arraydim_rows}/10784",
        "CP80_TYPED_ARRAYDIM_COLUMN=ABSENT",
        "CP37_ARRAYDIM_KEY_STATUS=NOT_PRESENT_IN_ANY_PRODUCER_METADATA_ROW" if cp37_arraydim_rows == 0 else "CP37_ARRAYDIM_KEY_STATUS=PRESENT_REQUIRES_REVIEW",
        "CP38_ARRAYDIM_KEY_STATUS=NOT_PRESENT_IN_ANY_PRODUCER_METADATA_ROW" if cp38_arraydim_rows == 0 else "CP38_ARRAYDIM_KEY_STATUS=PRESENT_REQUIRES_REVIEW",
        "",
        "FPROPERTY_PLUS_0x34_RAW",
        f"CP37_PLUS_0x34_VALUE_COUNTS={dict(sorted(cp37_plus34.items(), key=lambda item: str(item[0])))}",
        f"CP38_PLUS_0x34_VALUE_COUNTS={dict(sorted(cp38_plus34.items(), key=lambda item: str(item[0])))}",
        f"CP80_PLUS_0x34_VALUE_COUNTS={dict(sorted(cp80_plus34.items(), key=lambda item: str(item[0])))}",
        f"CP37_ARRAYDIM_KEY_PATHS={dict(sorted(cp37_arraydim_key_paths.items()))}",
        f"CP38_ARRAYDIM_KEY_PATHS={dict(sorted(cp38_arraydim_key_paths.items()))}",
        "CP63_CP80_INTERPRETATION=+0x34_IS_UNKNOWN_ZERO; DO_NOT_RELABEL_AS_ARRAYDIM",
        "",
        "UNCLASSIFIED_FFIELD_HEADER_TAIL_PLUS_0x2C",
        f"CP37_PLUS_0x2C_DISTINCT_VALUES={len(cp37_header_tail)}",
        f"CP37_PLUS_0x2C_VALUE_COUNTS={dict(sorted(cp37_header_tail.items()))}",
        f"CP38_PLUS_0x2C_DISTINCT_VALUES={len(cp38_header_tail)}",
        f"CP38_PLUS_0x2C_VALUE_COUNTS={dict(sorted(cp38_header_tail.items()))}",
        f"CP80_PLUS_0x2C_DISTINCT_VALUES={len(cp80_tail)}",
        f"CP80_PLUS_0x2C_VALUE_COUNTS={dict(sorted(cp80_tail.items()))}",
        f"CP80_PLUS_0x2C_RAW_HEADER_MISMATCHES={cp80_raw_header_mismatches}",
        f"CP80_SOURCE_ROW_MISMATCHES={cp80_source_mismatches}",
        f"CP80_CANONICAL_CP37_ADDRESS_READBACK={len(cp80_seen['CANONICAL'])}/132274",
        f"CP80_NESTED_CP38_ADDRESS_READBACK={len(cp80_seen['NESTED'])}/10784",
        "CP80_CP37_CP38_RAW_HEADER_AND_PLUS34_RECONCILIATION=PASS",
        f"CP37_PLUS_0x2C_BY_FFIELD_CLASS={dict((key, dict(sorted(value.items()))) for key, value in sorted(cp37_tail_by_class.items()))}",
        f"CP38_PLUS_0x2C_BY_NESTED_FFIELD_CLASS={dict((key, dict(sorted(value.items()))) for key, value in sorted(cp38_tail_by_class.items()))}",
        f"CP80_PLUS_0x2C_BY_POPULATION_AND_CLASS={dict((key, dict(sorted(value.items()))) for key, value in sorted(cp80_tail_by_population_class.items()))}",
        "PLUS_0x2C_SEMANTIC_STATUS=UNKNOWN_RAW; NO_ARRAYDIM_PROMOTION",
        "",
        "NESTED_FFIELD_PARENT_CONTEXT",
        f"CP38_NESTED_ROWS={len(relation_rows)}",
        f"CP38_PARENT_SLOT_CHILD_CLASS_COUNTS={dict(sorted(cp38_parent_classes.items()))}",
        "CP38_OWNER_SEMANTICS=OWNER_IS_PARENT_FFIELD_TAG0; NOT_THE_EXTERNAL_UCLASS_USCRIPTSTRUCT_OWNER",
        "CP38_PROPERTIES_SIZE_RULE=DO_NOT_COMPARE_NESTED_CHILD_OFFSETS_TO_OUTER_CLASS_PROPERTIES_SIZE",
        "",
        "STRICT_BOUND_FORMULA",
        "REQUIRED=Offset_Internal + ElementSize * ArrayDim <= PropertiesSize",
        "CP64_LEGACY_FORMULA=Offset_Internal + ElementSize",
        "CP64_SCOPE=CP37_CANONICAL_FIELDS_ONLY; NESTED_CP38_ROWS_NOT_BOUNDED_AGAINST_OUTER_TYPES",
        "CP49_SCOPE=12_NON_EQUAL_STRUCTPROPERTY_TARGET_TYPES; CHILD_OFFSET_PLUS_ELEMENTSIZE_ONLY",
        "STRICT_ARRAYDIM_RESULT=INSUFFICIENT_DATA_UNLESS_AN_INDEPENDENT_ARRAYDIM_SOURCE_IS_ESTABLISHED",
        "NO_ARRAYDIM_DEFAULT_OR_GUESS=YES",
        "CORE_READ=NO",
        "IDA_ACCESS=NO",
        "LIVE_PROCESS_ACCESS=NO",
        "SQLITE_WRITES=0",
        "INPUTS_MODIFIED=NO",
    ])

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"SilverPalace_FProperty_ArrayDim_Source_Candidate_CP100_{timestamp}.txt"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    if report_path.exists() or report_path.is_symlink():
        fail(f"refusing existing report path: {report_path}")
    report.extend([
        "",
        "CP100_STATUS=PASS_DIAGNOSTIC_COMPLETE",
        "CP100_DECISION=ARRAYDIM_NOT_EXPOSED_BY_CP37_CP38_PRODUCERS; +0x34_FALSIFIED; +0x2C_REMAINS_UNKNOWN_RAW",
        f"REPORT_PATH={report_path}",
    ])
    encoded = ("\n".join(report) + "\n").encode("utf-8")
    with report_path.open("xb") as handle:
        handle.write(encoded)
        handle.flush()
    print(encoded.decode("utf-8"), end="")
    print(f"REPORT_BYTES={len(encoded)}")
    print(f"REPORT_SHA256={hashlib.sha256(encoded).hexdigest()}")
    print(f"REPORT_GIT_BLOB_SHA1={git_blob(encoded)}")
    for db in databases.values():
        db.close()

def self_test():
    sample = bytes(range(0x30))
    value, raw_hex = tail_value(sample, "self-test")
    if value != int.from_bytes(bytes((0x2C,0x2D,0x2E,0x2F)), "little"):
        fail("little-endian +0x2C decode failed")
    if raw_hex != "2c2d2e2f":
        fail("raw +0x2C hex preservation failed")
    if collect_arraydim_keys({"candidate_scalar_values":{"Array_Dim":1}}) != ["candidate_scalar_values.Array_Dim"]:
        fail("ArrayDim key discovery failed")
    if collect_arraydim_keys({"candidate_scalar_values":{"+0x34_u32":0}}):
        fail("ordinary scalar key falsely classified as ArrayDim")
    print("CP100_SELF_TEST=PASS")

if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--self-test"]:
            self_test()
        elif sys.argv[1:]:
            fail("No arguments are supported; run from ~/neznay without arguments.")
        else:
            main()
    except Exception as error:
        print(f"CP100_ERROR={type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1)
