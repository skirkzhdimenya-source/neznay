#!/usr/bin/env python3
import collections
import hashlib
import json
import sqlite3
import struct
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

HOME = Path.home()
CP37 = HOME / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"
CP38 = HOME / "SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite"
CP80 = HOME / "SilverPalace_SDK_FField_Layout_Model_CP80_20261223_124229_60625.sqlite"
REPORT_DIR = Path("archive/reports")

INPUTS = {
    "CP37": (CP37, 998715392, "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"),
    "CP38": (CP38, 53800960, "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd"),
    "CP80": (CP80, 257830912, "292fdf60b64be0f7998992ac9139986e00a29309974af5e9cdaad327d93cd97e"),
}
CP32_SHA = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP37_SHA = INPUTS["CP37"][2]
CP37_SOURCE_GZ_SHA = "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673"
CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
CP38_SCHEMA = "silver-palace-core-sdk-nested-ffield/1"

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
SLOT_CHILDREN = {
    "ArrayProperty": {"+0x78"},
    "MapProperty": {"+0x70", "+0x78"},
    "SetProperty": {"+0x70"},
    "OptionalProperty": {"+0x70"},
}
CP64_LEGACY_PROFILE = {"PASS": 12845, "FAIL": 1, "NO_SIZE": 19880}
PROPERTY_COLLECTOR_CLASSES = {
    "BoolProperty": 1, "EnumProperty": 2, "IntProperty": 1,
    "ObjectProperty": 2, "StrProperty": 1, "StructProperty": 23,
}
PROPERTY_COLLECTOR_REFERENCE_COUNTS = {"+0x70": 25, "+0x78": 2}


def fail(message):
    raise RuntimeError(message)


def require(condition, message):
    if not condition:
        fail(message)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def json_no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            fail(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def parse_json_object(value, label):
    result = json.loads(value, object_pairs_hook=json_no_duplicates)
    require(isinstance(result, dict), f"{label}: expected JSON object")
    return result


def open_readonly(path, label):
    uri = "file:" + quote(str(path.resolve()), safe="/") + "?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1,
            f"{label}: SQLite query_only is not enabled")
    return db


def table_names(db):
    return {
        row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    }


def columns(db, table):
    return {row[1] for row in db.execute(f'PRAGMA table_info("{table}")')}


def raw_hex(value, expected_bytes, label):
    require(isinstance(value, str) and len(value) == expected_bytes * 2,
            f"{label}: expected {expected_bytes}-byte hex string")
    try:
        result = bytes.fromhex(value)
    except ValueError as error:
        fail(f"{label}: invalid hex: {error}")
    require(len(result) == expected_bytes, f"{label}: decoded byte count mismatch")
    return result


def signed_u32(raw, offset):
    return struct.unpack_from("<i", raw, offset)[0]


def unsigned_u32(raw, offset):
    return struct.unpack_from("<I", raw, offset)[0]


def bound_end(offset, element_size, array_dim):
    return offset + element_size * array_dim


def field_bound_status(offset, element_size, array_dim, properties_size):
    if any(value is None for value in (offset, element_size, array_dim, properties_size)):
        return "INSUFFICIENT_DATA", None
    if offset < 0 or element_size <= 0 or array_dim <= 0 or properties_size < 0:
        return "INSUFFICIENT_DATA", None
    end = bound_end(offset, element_size, array_dim)
    return ("PASS" if end <= properties_size else "FAIL"), end


def is_anonymous_field_name(value):
    return value is None or value == "None"


def next_chain_audit(field_rows):
    by_address = {row["address"]: row for row in field_rows}
    targets = {row["next_field_ref"] for row in field_rows if row["next_field_ref"] is not None}
    heads = sorted(set(by_address) - targets)
    if len(heads) != 1:
        cycle = False
        for start in by_address:
            current_probe = start
            seen_probe = set()
            while current_probe is not None and current_probe in by_address:
                if current_probe in seen_probe:
                    cycle = True
                    break
                seen_probe.add(current_probe)
                current_probe = by_address[current_probe]["next_field_ref"]
            if cycle:
                break
        return {"head_count": len(heads), "visited": 0, "terminates_null": False, "cycle": cycle}
    current = heads[0]
    seen = set()
    while current is not None:
        if current in seen:
            return {"head_count": 1, "visited": len(seen), "terminates_null": False, "cycle": True}
        if current not in by_address:
            return {"head_count": 1, "visited": len(seen), "terminates_null": False, "cycle": False}
        seen.add(current)
        current = by_address[current]["next_field_ref"]
    return {"head_count": 1, "visited": len(seen), "terminates_null": True, "cycle": False}


def self_test():
    header = bytearray(0x30)
    struct.pack_into("<i", header, 0x2C, 3)
    require(signed_u32(bytes(header), 0x2C) == 3, "ArrayDim +0x2C decode")
    require(bound_end(8, 4, 3) == 20, "strict bound multiplication")
    require(field_bound_status(8, 4, 3, 20) == ("PASS", 20), "strict bound PASS")
    require(field_bound_status(8, 4, 3, 19) == ("FAIL", 20), "strict bound FAIL")
    require(field_bound_status(0, 4, 1, None) == ("INSUFFICIENT_DATA", None),
            "strict bound missing size")
    require(
        is_anonymous_field_name(None)
        and is_anonymous_field_name("None")
        and not is_anonymous_field_name("NamedField"),
        "anonymous FName sentinel compatibility"
    )
    chain = next_chain_audit([
        {"address": "A", "next_field_ref": "B"},
        {"address": "B", "next_field_ref": None},
    ])
    require(chain == {"head_count": 1, "visited": 2, "terminates_null": True, "cycle": False},
            "Next chain verification")
    print("CP101_SELF_TEST=PASS")


def main():
    report = [
        "SILVER PALACE FPROPERTY ARRAYDIM AND STRICT OWNER-BOUNDS AUDIT — CP101",
        "======================================================================",
        "PURPOSE=Test the +0x2C FField-header-tail candidate as FProperty.ArrayDim and apply the strict owner formula.",
        "MODE=READ_ONLY_SQLITE; NO_CORE; NO_IDA; NO_LIVE_PROCESS; NO_DATABASE_WRITES",
        "REQUIRED_FORMULA=Offset_Internal + ElementSize * ArrayDim <= PropertiesSize",
        "ARRAYDIM_CANDIDATE_SOURCE=raw FField header bytes [0x2C,0x30); interpreted as signed int32",
        "ABI_MODEL=arm64-apple-ios Clang record-layout experiment: FField sizeof=0x30 dsize=0x2C; first FProperty int32 member at +0x2C",
    ]
    databases = {}
    try:
        for label, (path, expected_bytes, expected_sha) in INPUTS.items():
            require(not path.is_symlink() and path.is_file(),
                    f"{label}: missing, non-regular, or symlink input {path}")
            actual_bytes = path.stat().st_size
            require(actual_bytes == expected_bytes,
                    f"{label}: byte-size mismatch {actual_bytes} != {expected_bytes}")
            actual_sha = sha256_file(path)
            require(actual_sha == expected_sha,
                    f"{label}: SHA-256 mismatch {actual_sha} != {expected_sha}")
            db = open_readonly(path, label)
            databases[label] = db
            names = table_names(db)
            require(names == EXPECTED_TABLES[label],
                    f"{label}: table-set mismatch {sorted(names)!r}")
            report.extend([
                f"{label}_PATH={path}",
                f"{label}_BYTES={actual_bytes}",
                f"{label}_SHA256={actual_sha}",
                f"{label}_SQLITE_QUERY_ONLY=YES",
                f"{label}_TABLE_SET=PASS",
            ])

        db37, db38, db80 = databases["CP37"], databases["CP38"], databases["CP80"]

        for label, db, expected in (
            ("CP37", db37, EXPECTED_COUNTS["CP37"]),
            ("CP38", db38, EXPECTED_COUNTS["CP38"]),
            ("CP80", db80, EXPECTED_COUNTS["CP80"]),
        ):
            for table, count in expected.items():
                actual = db.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                require(actual == count, f"{label}.{table}: {actual} rows != {count}")
            report.append(f"{label}_ROW_COUNTS=PASS")

        m37 = db37.execute(
            "SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count "
            "FROM sdk_manifest WHERE singleton=1"
        ).fetchone()
        require(tuple(m37) == (CP37_SCHEMA, CP32_SHA, 15191073, 234149),
                f"CP37 manifest mismatch: {tuple(m37)!r}")

        m38 = db38.execute(
            "SELECT schema_version,cp32_sha256,cp37_sha256,nested_field_count,nested_relation_count "
            "FROM sdk_nested_manifest WHERE singleton=1"
        ).fetchone()
        require(tuple(m38) == (
            CP38_SCHEMA, CP32_SHA, CP37_SOURCE_GZ_SHA, 10784, 10784
        ), f"CP38 manifest mismatch: {tuple(m38)!r}")

        m80 = db80.execute(
            "SELECT cp37_bytes,cp37_sha256,cp38_bytes,cp38_sha256,canonical_field_count,"
            "nested_field_count,property_reference_count,nested_relation_count,fproperty_layout_validated "
            "FROM layout_manifest WHERE singleton=1"
        ).fetchone()
        require(m80 is not None and tuple(m80) == (
            INPUTS["CP37"][1], CP37_SHA, INPUTS["CP38"][1], INPUTS["CP38"][2],
            132274, 10784, 234149, 10784, 1
        ), f"CP80 manifest mismatch: {tuple(m80) if m80 else None!r}")

        required_columns = {
            "CP37.sdk_type": {"address","name","object_class","source_category","super_struct_ref",
                              "properties_size_candidate","source_metadata_json"},
            "CP37.sdk_field": {"address","field_name","field_class","owner_type_ref","next_field_ref",
                               "element_size_candidate","offset_internal_candidate","source_metadata_json"},
            "CP38.sdk_nested_ffield": {"address","field_class","owner_parent_field_ref",
                                       "owner_tag","source_metadata_json"},
            "CP38.sdk_nested_ffield_relation": {"parent_field_ref","slot_offset",
                                                "parent_field_class","nested_field_ref"},
            "CP80.ffield_layout": {"address","population","source_table","field_class",
                                   "raw_field_header_hex","unknown_header_tail_0x2C_raw_hex"},
        }
        for key, expected in required_columns.items():
            label, table = key.split(".", 1)
            actual = columns(databases[label], table)
            require(expected.issubset(actual),
                    f"{key}: required columns missing {sorted(expected - actual)!r}")

        types = {}
        for row in db37.execute(
            "SELECT address,name,object_class,source_category,super_struct_ref,"
            "properties_size_candidate,source_metadata_json FROM sdk_type ORDER BY address"
        ):
            label = f"CP37 sdk_type {row['address']}"
            require(row["address"] not in types, f"{label}: duplicate address")
            metadata = parse_json_object(row["source_metadata_json"], label)
            header = raw_hex(metadata.get("raw_header_hex"), 0x60, label + " raw_header_hex")
            source_category = row["source_category"]
            size_candidate = row["properties_size_candidate"]
            if source_category in {"UCLASS", "USCRIPTSTRUCT"}:
                require(isinstance(size_candidate, int),
                        f"{label}: UClass/UStruct PropertiesSize candidate is absent")
                require(metadata.get("owner_dword_0x58_candidate") == size_candidate,
                        f"{label}: SQL size candidate differs from producer JSON")
                require(unsigned_u32(header, 0x58) == size_candidate,
                        f"{label}: +0x58 raw header differs from size candidate")
            types[row["address"]] = {
                "name": row["name"],
                "object_class": row["object_class"],
                "source_category": source_category,
                "super_struct_ref": row["super_struct_ref"],
                "properties_size": size_candidate,
                "metadata": metadata,
            }
        require(len(types) == 40639, f"CP37 type catalog count mismatch: {len(types)}")

        canonical = {}
        arraydim_counts = collections.Counter()
        arraydim_by_class = collections.defaultdict(collections.Counter)
        owners = collections.defaultdict(list)
        ufunction_field_count = 0
        for row in db37.execute(
            "SELECT address,field_name,field_class,owner_type_ref,next_field_ref,"
            "element_size_candidate,offset_internal_candidate,source_metadata_json "
            "FROM sdk_field ORDER BY address"
        ):
            label = f"CP37 sdk_field {row['address']}"
            require(row["address"] not in canonical, f"{label}: duplicate address")
            owner = types.get(row["owner_type_ref"])
            require(owner is not None, f"{label}: Owner type does not resolve")
            metadata = parse_json_object(row["source_metadata_json"], label)
            header = raw_hex(metadata.get("raw_field_header_hex"), 0x30,
                             label + " raw_field_header_hex")
            extension = raw_hex(metadata.get("raw_extension_0x30_to_0x8F_hex"), 0x60,
                                label + " raw_extension_0x30_to_0x8F_hex")
            scalar = metadata.get("candidate_scalar_values")
            require(isinstance(scalar, dict), f"{label}: candidate_scalar_values missing")
            array_dim = signed_u32(header, 0x2C)
            element_size = row["element_size_candidate"]
            offset = row["offset_internal_candidate"]
            require(scalar.get("+0x30_u32") == element_size,
                    f"{label}: SQL ElementSize candidate differs from producer JSON")
            require(scalar.get("+0x44_i32") == offset,
                    f"{label}: SQL Offset_Internal candidate differs from producer JSON")
            require(unsigned_u32(extension, 0x00) == element_size,
                    f"{label}: +0x30 raw extension differs from ElementSize candidate")
            require(signed_u32(extension, 0x14) == offset,
                    f"{label}: +0x44 raw extension differs from Offset_Internal candidate")
            require(metadata.get("field_class") == row["field_class"],
                    f"{label}: FieldClass differs from producer JSON")
            category = owner["source_category"]
            require(category in {"UCLASS", "USCRIPTSTRUCT", "UFUNCTION"},
                    f"{label}: unsupported Owner source category {category!r}")
            record = {
                "address": row["address"],
                "name": row["field_name"],
                "field_class": row["field_class"],
                "owner_ref": row["owner_type_ref"],
                "next_field_ref": row["next_field_ref"],
                "owner": owner,
                "raw_header": header,
                "array_dim": array_dim,
                "element_size": element_size,
                "offset": offset,
            }
            canonical[row["address"]] = record
            arraydim_counts[array_dim] += 1
            arraydim_by_class[row["field_class"]][array_dim] += 1
            owners[row["owner_type_ref"]].append(record)
            if category == "UFUNCTION":
                ufunction_field_count += 1

        cp80_rows = {}
        cp80_populations = collections.Counter()
        for row in db80.execute(
            "SELECT address,population,source_table,field_class,raw_field_header_hex,"
            "unknown_header_tail_0x2C_raw_hex FROM ffield_layout ORDER BY address"
        ):
            label = f"CP80 ffield_layout {row['address']}"
            require(row["address"] not in cp80_rows, f"{label}: duplicate address")
            header = raw_hex(row["raw_field_header_hex"], 0x30, label + " raw header")
            tail = raw_hex(row["unknown_header_tail_0x2C_raw_hex"], 4, label + " +0x2C tail")
            require(header[0x2C:0x30] == tail, f"{label}: stored tail differs from raw header")
            cp80_rows[row["address"]] = {
                "population": row["population"],
                "source_table": row["source_table"],
                "field_class": row["field_class"],
                "header": header,
            }
            cp80_populations[row["population"]] += 1

        canonical_header_matches = 0
        for address, record in canonical.items():
            header = record["raw_header"]
            model = cp80_rows.get(address)
            require(model is not None, f"CP80 canonical row missing for {address}")
            require(model["population"] == "CANONICAL" and model["source_table"] == "sdk_field",
                    f"CP80 canonical source identity mismatch for {address}")
            require(model["field_class"] == record["field_class"] and model["header"] == header,
                    f"CP80 canonical raw-header mismatch for {address}")
            canonical_header_matches += 1

        nested_counts = collections.Counter()
        nested_parent_classes = collections.Counter()
        nested_rows = db38.execute("""
            SELECT r.parent_field_ref,r.slot_offset,r.parent_field_class,
                   n.address,n.field_class,n.owner_parent_field_ref,n.owner_tag,n.source_metadata_json
            FROM sdk_nested_ffield_relation AS r
            JOIN sdk_nested_ffield AS n ON n.address=r.nested_field_ref
            ORDER BY n.address
        """).fetchall()
        require(len(nested_rows) == 10784,
                f"CP38 nested relation join returned {len(nested_rows)} rows")
        nested_header_matches = 0
        for row in nested_rows:
            label = f"CP38 nested FField {row['address']}"
            parent = canonical.get(row["parent_field_ref"])
            require(parent is not None, f"{label}: parent FField is not canonical")
            require(row["parent_field_class"] == parent["field_class"],
                    f"{label}: parent class differs from CP37")
            require(row["slot_offset"] in SLOT_CHILDREN.get(row["parent_field_class"], set()),
                    f"{label}: unknown parent slot {row['parent_field_class']} {row['slot_offset']}")
            require(row["owner_tag"] == 0 and row["owner_parent_field_ref"] == row["parent_field_ref"],
                    f"{label}: nested Owner is not the parent FField")
            metadata = parse_json_object(row["source_metadata_json"], label)
            require(metadata.get("owner_tag") == 0 and
                    metadata.get("owner_parent_field_ref") == row["parent_field_ref"],
                    f"{label}: producer Owner metadata mismatch")
            header = raw_hex(metadata.get("raw_field_header_hex"), 0x30, label + " raw header")
            array_dim = signed_u32(header, 0x2C)
            nested_counts[array_dim] += 1
            nested_parent_classes[(row["parent_field_class"], row["slot_offset"], row["field_class"])] += 1
            model = cp80_rows.get(row["address"])
            require(model is not None, f"CP80 nested row missing for {row['address']}")
            require(model["population"] == "NESTED" and model["source_table"] == "sdk_nested_ffield",
                    f"CP80 nested source identity mismatch for {row['address']}")
            require(model["field_class"] == row["field_class"] and model["header"] == header,
                    f"CP80 nested raw-header mismatch for {row['address']}")
            nested_header_matches += 1

        require(canonical_header_matches == 132274,
                f"CP37/CP80 canonical readback mismatch: {canonical_header_matches}")
        require(nested_header_matches == 10784,
                f"CP38/CP80 nested readback mismatch: {nested_header_matches}")
        require(cp80_populations == {"CANONICAL": 132274, "NESTED": 10784},
                f"CP80 population mismatch: {dict(cp80_populations)!r}")

        collector_candidates = []
        for owner_ref, owner_fields in owners.items():
            owner_data = types[owner_ref]
            if (
                owner_data["name"] == "PropertyCollector"
                and owner_data["object_class"] == "ScriptStruct"
                and owner_data["source_category"] == "USCRIPTSTRUCT"
                and owner_data["properties_size"] == 1
                and owner_data["metadata"].get("object_path") == "/Script/UnLua/PropertyCollector"
            ):
                collector_candidates.append((owner_ref, owner_data, owner_fields))
        collector_ref = None
        collector_fingerprint = False
        collector_checks = {}
        if len(collector_candidates) == 1:
            collector_ref, collector_type, collector_fields = collector_candidates[0]
            legacy_ends = [
                field["offset"] + field["element_size"]
                for field in collector_fields
                if isinstance(field["offset"], int) and isinstance(field["element_size"], int)
            ]
            class_counts = collections.Counter(field["field_class"] for field in collector_fields)
            chain = next_chain_audit(collector_fields)
            reference_rows = db37.execute(
                "SELECT slot_offset,COUNT(*) AS n FROM sdk_property_ref "
                "WHERE source_owner_type_ref=? AND relation_kind='REGISTRY_TYPE_REFERENCE' "
                "GROUP BY slot_offset ORDER BY slot_offset",
                (collector_ref,),
            ).fetchall()
            reference_counts = {row["slot_offset"]: row["n"] for row in reference_rows}
            collector_checks = {
                "identity": (
                    collector_type["name"] == "PropertyCollector"
                    and collector_type["object_class"] == "ScriptStruct"
                    and collector_type["source_category"] == "USCRIPTSTRUCT"
                    and collector_type["super_struct_ref"] is None
                    and collector_type["metadata"].get("object_path") == "/Script/UnLua/PropertyCollector"
                ),
                "properties_size_one": collector_type["properties_size"] == 1,
                "field_count_30": len(collector_fields) == 30,
                "class_histogram": dict(sorted(class_counts.items())) == PROPERTY_COLLECTOR_CLASSES,
                "all_names_none": all(is_anonymous_field_name(field["name"]) for field in collector_fields),
                "all_offset_zero": all(field["offset"] == 0 for field in collector_fields),
                "all_element_sizes_positive": all(
                    isinstance(field["element_size"], int) and field["element_size"] > 0
                    for field in collector_fields
                ),
                "max_end_96": len(legacy_ends) == 30 and max(legacy_ends, default=0) == 96,
                "next_chain": (
                    chain["head_count"] == 1
                    and chain["visited"] == 30
                    and chain["terminates_null"]
                    and not chain["cycle"]
                ),
                "typed_reference_counts": reference_counts == PROPERTY_COLLECTOR_REFERENCE_COUNTS,
            }
            collector_fingerprint = all(collector_checks.values())

        field_profiles = collections.Counter()
        owner_profiles = collections.Counter()
        legacy_owner_profiles = collections.Counter()
        owner_results = []
        formula_rows = 0
        formula_fail_rows = 0
        formula_insufficient_rows = 0
        formula_pass_rows = 0
        strict_max_by_owner = {}
        static_array_rows = []
        unexpected_fail_owners = []
        legacy_no_size = 0

        for owner_ref, fields in owners.items():
            owner = types[owner_ref]
            category = owner["source_category"]
            size = owner["properties_size"]
            if category == "UFUNCTION":
                legacy_no_size += 1
                continue
            if category not in {"UCLASS", "USCRIPTSTRUCT"}:
                fail(f"Unexpected owner category for {owner_ref}: {category}")

            is_collector = collector_fingerprint and owner_ref == collector_ref
            strict_statuses = []
            strict_ends = []
            legacy_ends = []
            for field in fields:
                legacy_end = (
                    field["offset"] + field["element_size"]
                    if isinstance(field["offset"], int) and isinstance(field["element_size"], int)
                    else None
                )
                if legacy_end is not None:
                    legacy_ends.append(legacy_end)
                status, end = field_bound_status(
                    field["offset"], field["element_size"], field["array_dim"], size
                )
                if is_collector:
                    status = "KNOWN_EXCEPTION"
                else:
                    formula_rows += 1
                    if status == "PASS":
                        formula_pass_rows += 1
                    elif status == "FAIL":
                        formula_fail_rows += 1
                    else:
                        formula_insufficient_rows += 1
                strict_statuses.append(status)
                if end is not None:
                    strict_ends.append(end)
                field_profiles[status] += 1
                if field["array_dim"] > 1:
                    static_array_rows.append(field)

            strict_max = max(strict_ends, default=None)
            strict_max_by_owner[owner_ref] = strict_max
            legacy_max = max(legacy_ends, default=None)
            if size is None:
                legacy_status = "NO_SIZE"
            elif legacy_max is None:
                legacy_status = "INSUFFICIENT_DATA"
            else:
                legacy_status = "PASS" if legacy_max <= size else "FAIL"
            legacy_owner_profiles[legacy_status] += 1

            if is_collector:
                owner_status = "KNOWN_EXCEPTION"
            elif "FAIL" in strict_statuses:
                owner_status = "FAIL"
            elif "INSUFFICIENT_DATA" in strict_statuses:
                owner_status = "INSUFFICIENT_DATA"
            else:
                owner_status = "PASS"
            owner_profiles[owner_status] += 1

            owner_result = {
                "owner_ref": owner_ref,
                "name": owner["name"],
                "object_class": owner["object_class"],
                "source_category": category,
                "properties_size": size,
                "field_count": len(fields),
                "legacy_max": legacy_max,
                "strict_max": strict_max,
                "status": owner_status,
            }
            owner_results.append(owner_result)
            if owner_status == "FAIL" and len(unexpected_fail_owners) < 100:
                unexpected_fail_owners.append(owner_result)

        legacy_profile_all = dict(legacy_owner_profiles)
        legacy_profile_all["NO_SIZE"] = legacy_profile_all.get("NO_SIZE", 0) + legacy_no_size
        legacy_matches_cp64 = legacy_profile_all == CP64_LEGACY_PROFILE

        report.extend([
            "",
            "ARRAYDIM_PLUS_0x2C_RAW_CANDIDATE",
            f"CP37_ARRAYDIM_VALUE_COUNTS={dict(sorted(arraydim_counts.items()))}",
            f"CP37_ARRAYDIM_NON_ONE_ROWS={sum(count for value,count in arraydim_counts.items() if value != 1)}",
            f"CP37_ARRAYDIM_BY_FIELD_CLASS={dict((key,dict(sorted(value.items()))) for key,value in sorted(arraydim_by_class.items()))}",
            f"CP38_NESTED_ARRAYDIM_VALUE_COUNTS={dict(sorted(nested_counts.items()))}",
            f"CP38_NESTED_PARENT_SLOT_CHILD_CLASS_COUNTS={dict(sorted(nested_parent_classes.items()))}",
            "CP37_ARRAYDIM_SOURCE=SIGNED_INT32_AT_RAW_FFIELD_HEADER_PLUS_0x2C",
            "CP37_ELEMENT_SIZE_SOURCE=CP37_TYPED_CANDIDATE_AND_RAW_EXTENSION_PLUS_0x30",
            "CP37_OFFSET_INTERNAL_SOURCE=CP37_TYPED_CANDIDATE_AND_RAW_EXTENSION_PLUS_0x44",
            "",
            "RAW_HEADER_RECONCILIATION",
            f"CP37_CANONICAL_CP80_RAW_HEADERS={canonical_header_matches}/132274",
            f"CP38_NESTED_CP80_RAW_HEADERS={nested_header_matches}/10784",
            f"CP80_POPULATIONS={dict(cp80_populations)}",
            "RAW_HEADER_RECONCILIATION_STATUS=PASS",
            "",
            "STRICT_OWNER_BOUNDS",
            f"STRICT_FORMULA_FIELD_PROFILE={dict(field_profiles)}",
            f"STRICT_FORMULA_EVALUATED_FIELDS={formula_rows}",
            f"STRICT_FORMULA_PASS_FIELDS={formula_pass_rows}",
            f"STRICT_FORMULA_FAIL_FIELDS={formula_fail_rows}",
            f"STRICT_FORMULA_INSUFFICIENT_FIELDS={formula_insufficient_rows}",
            f"STRICT_OWNER_PROFILE={dict(owner_profiles)}",
            f"UFUNCTION_OWNER_GROUPS_NO_PROPERTIES_SIZE={legacy_no_size}",
            f"CP64_LEGACY_OWNER_PROFILE_RECOMPUTED={legacy_profile_all}",
            f"CP64_LEGACY_OWNER_PROFILE_EXPECTED={CP64_LEGACY_PROFILE}",
            f"CP64_LEGACY_OWNER_PROFILE_RECONCILIATION={'PASS' if legacy_matches_cp64 else 'MISMATCH'}",
            f"PROPERTYCOLLECTOR_FINGERPRINT={'PASS' if collector_fingerprint else 'NOT_MATCHED'}",
            f"PROPERTYCOLLECTOR_CHECKS={collector_checks}",
            f"PROPERTYCOLLECTOR_OWNER_REF={collector_ref if collector_ref else 'NOT_FOUND'}",
            "",
            "OWNER_RESULTS",
        ])
        for item in sorted(owner_results, key=lambda x:(x["status"], x["source_category"], x["name"] or "", x["owner_ref"])):
            report.append(
                "OWNER "
                + json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",",":"))
            )

        report.extend(["", "STATIC_ARRAY_ROWS_ARRAYDIM_GREATER_THAN_ONE"])
        for field in sorted(static_array_rows, key=lambda x:(x["array_dim"], x["field_class"], x["owner_ref"], x["address"])):
            status, end = field_bound_status(
                field["offset"], field["element_size"], field["array_dim"],
                field["owner"]["properties_size"]
            )
            if collector_fingerprint and field["owner_ref"] == collector_ref:
                status = "KNOWN_EXCEPTION"
            report.append(
                "STATIC_ARRAY "
                + json.dumps({
                    "field":field["name"],"field_class":field["field_class"],
                    "owner":field["owner"]["name"],"owner_ref":field["owner_ref"],
                    "array_dim":field["array_dim"],"offset":field["offset"],
                    "element_size":field["element_size"],"strict_end":end,
                    "properties_size_candidate":field["owner"]["properties_size"],
                    "status":status
                },ensure_ascii=False,sort_keys=True,separators=(",",":"))
            )

        report.extend(["", "UNEXPECTED_STRICT_BOUND_FAILURES"])
        for item in unexpected_fail_owners:
            report.append("STRICT_FAIL_OWNER " + json.dumps(item, sort_keys=True, separators=(",",":")))

        unexpected_failure_count = owner_profiles.get("FAIL", 0)
        insufficient_count = owner_profiles.get("INSUFFICIENT_DATA", 0)
        if unexpected_failure_count:
            strict_status = "FAIL"
        elif insufficient_count:
            strict_status = "INSUFFICIENT_DATA"
        else:
            strict_status = "PASS_WITH_KNOWN_EXCEPTION" if collector_fingerprint else "PASS"

        nonpositive_arraydim = sum(
            count for value,count in arraydim_counts.items() if value <= 0
        )
        nonpositive_nested_arraydim = sum(
            count for value,count in nested_counts.items() if value <= 0
        )
        report.extend([
            "",
            "KNOWN_EXCEPTION_PRESERVATION",
            "PROPERTYCOLLECTOR=30 synthetic unnamed fields; PropertiesSize candidate=1; all offsets=0; legacy max end=96; excluded from ordinary storage-member verdict only when the exact fingerprint matches.",
            "STRUCTPROPERTY_200_VS_208=KNOWN_EXCEPTION_PRESERVED",
            "STRUCTPROPERTY_200_VS_208_DETAIL=ST_WaterfallSettings_Material_Sewage target PropertiesSize=200 and target child max end=200; referring StructProperty ElementSize candidate=208; not normalized and not treated as an outer-owner bounds failure.",
            "STRUCTPROPERTY_200_VS_208_SOURCE=archive/reports/probes/SilverPalace_FField_Bool_Mask_Struct_Extent_CP49_20261221_150744_79229.txt",
            "",
            "NESTED_FFIELD_BOUNDS_SCOPE",
            "CP38_OWNER_IS_PARENT_FFIELD_TAG0=YES",
            "CP38_NESTED_CHILDREN_COMPARED_TO_OUTER_UCLASS_USCRIPTSTRUCT_PROPERTIES_SIZE=NO",
            "CP38_NESTED_CHILDREN_BOUND_STATUS=NOT_APPLICABLE_TO_EXTERNAL_OWNER_PROPERTIES_SIZE",
            "USCRIPTSTRUCT_TARGETS_USE_THEIR_OWN_CP37_CANONICAL_OWNER_GROUPS=YES",
            "",
            "FINAL_DECISION",
            f"NONPOSITIVE_CANONICAL_ARRAYDIM_ROWS={nonpositive_arraydim}",
            f"NONPOSITIVE_NESTED_ARRAYDIM_ROWS={nonpositive_nested_arraydim}",
            f"STRICT_OWNER_BOUNDS_STATUS={strict_status}",
            f"ARRAYDIM_PLUS_0x2C_STATUS={'SUPPORTED_NOT_PROMOTED' if nonpositive_arraydim == 0 and nonpositive_nested_arraydim == 0 and strict_status == 'PASS_WITH_KNOWN_EXCEPTION' and legacy_matches_cp64 else 'NOT_ESTABLISHED'}",
            "PROPERTIES_SIZE_SEMANTIC_STATUS=+0x58 remains the captured PropertiesSize candidate; CP87/CP64 do not claim independent target-build member-name proof.",
            "ARRAYDIM_PROMOTION_LIMIT=ABI tail-padding model, default-one distribution, non-default dimensions, raw-header reconciliation and strict bounds support +0x2C; this audit alone does not claim a target-build disassembly/member-name proof.",
            "CORE_READ=NO",
            "IDA_ACCESS=NO",
            "LIVE_PROCESS_ACCESS=NO",
            "SQLITE_WRITES=0",
            "INPUTS_MODIFIED=NO",
        ])

        timestamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
        report_path = REPORT_DIR / f"SilverPalace_FProperty_ArrayDim_Strict_Bounds_CP101_{timestamp}.txt"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        require(not report_path.exists() and not report_path.is_symlink(),
                f"refusing existing report path {report_path}")
        report.extend([
            "",
            "CP101_STATUS=PASS_DIAGNOSTIC_COMPLETE",
            f"REPORT_PATH={report_path}",
        ])
        encoded = ("\n".join(report) + "\n").encode("utf-8")
        with report_path.open("xb") as handle:
            handle.write(encoded)
            handle.flush()
        print(encoded.decode("utf-8"), end="")
        print(f"REPORT_BYTES={len(encoded)}")
        print(f"REPORT_SHA256={hashlib.sha256(encoded).hexdigest()}")
    finally:
        for db in databases.values():
            db.close()


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--self-test"]:
            self_test()
        elif sys.argv[1:]:
            fail("No arguments are supported; run from ~/neznay without arguments.")
        else:
            main()
    except Exception as error:
        print(f"CP101_ERROR={type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1)
