#!/usr/bin/env python3
import argparse
import collections
import hashlib
import json
import sqlite3
import struct
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ffield_full_chain_validation_probe as cp15
import ffield_property_layout_candidate_validation_probe as cp18
import ffield_property_semantic_relation_validation_probe as cp19

cp14 = cp15.cp14

RUN_TAG = "UNSET"
CORE_BYTES = 11_733_532_672
CP37_SIZE = 998_715_392
CP37_SQLITE_SHA256 = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP37_SIDECAR_SHA256 = "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673"
CP38_SIZE = 53_800_960
CP38_SHA256 = "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd"
CP32_SIZE = 15_191_073
CP32_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
CP38_SCHEMA = "silver-palace-core-sdk-nested-ffield/1"
EXPECTED_TYPES = 40_639
EXPECTED_FIELDS = 132_274
EXPECTED_REFS = 234_149
EXPECTED_NESTED = 10_784
EXPECTED_NESTED_REFS = 10_784
EXPECTED_CANONICAL_ENUMS = 4_858
EXPECTED_NESTED_ENUMS = 405
POINTER_OFFSET = 0x70
REPORT = []
SOURCE_OUTPUT_FIELDS = (
    "address", "field_name", "field_class", "owner_type_ref", "owner_parent_field_ref",
    "source_metadata_json"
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


def parse_address(value, label="address"):
    if value is None:
        return None
    if isinstance(value, bool):
        raise RuntimeError(f"{label}: boolean is not an address")
    if isinstance(value, int):
        return value
    if not isinstance(value, str):
        raise RuntimeError(f"{label}: invalid type {type(value).__name__}")
    value = value.strip()
    if not value:
        return None
    try:
        return int(value, 0)
    except ValueError:
        return int(value, 10)


def address_text(value):
    return None if value is None else f"0x{value:X}"


def open_readonly(path):
    path = Path(path).expanduser()
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1,
            f"SQLite query_only is not enabled: {path}")
    return db


def verify_db_file(path, expected_size, expected_sha, label):
    path = Path(path).expanduser()
    require(path.is_file(), f"{label} missing: {path}")
    require(path.stat().st_size == expected_size,
            f"{label} size mismatch: {path.stat().st_size}")
    actual = sha256_file(path)
    require(actual == expected_sha, f"{label} SHA-256 mismatch: {actual}")
    return actual


def verify_manifests(db37, db38):
    m37 = db37.execute(
        "SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count "
        "FROM sdk_manifest WHERE singleton=1"
    ).fetchone()
    require(m37 is not None and m37["schema_version"] == CP37_SCHEMA,
            "CP37 manifest/schema mismatch")
    require(m37["source_sdk_sha256"] == CP32_SHA256 and
            m37["source_sdk_bytes"] == CP32_SIZE, "CP37 CP32 provenance mismatch")
    require(m37["property_reference_count"] == EXPECTED_REFS,
            "CP37 reference count mismatch")

    m38 = db38.execute(
        "SELECT schema_version,cp32_sha256,cp37_sha256,nested_field_count,nested_relation_count "
        "FROM sdk_nested_manifest WHERE singleton=1"
    ).fetchone()
    require(m38 is not None and m38["schema_version"] == CP38_SCHEMA,
            "CP38 manifest/schema mismatch")
    require(m38["cp32_sha256"] == CP32_SHA256, "CP38 CP32 provenance mismatch")
    require(m38["cp37_sha256"] == CP37_SIDECAR_SHA256,
            "CP38 CP37 sidecar provenance mismatch")
    require(m38["nested_field_count"] == EXPECTED_NESTED and
            m38["nested_relation_count"] == EXPECTED_NESTED_REFS,
            "CP38 nested population mismatch")

    counts = {
        "sdk_type": db37.execute("SELECT COUNT(*) FROM sdk_type").fetchone()[0],
        "sdk_field": db37.execute("SELECT COUNT(*) FROM sdk_field").fetchone()[0],
        "sdk_property_ref": db37.execute("SELECT COUNT(*) FROM sdk_property_ref").fetchone()[0],
        "sdk_nested_ffield": db38.execute("SELECT COUNT(*) FROM sdk_nested_ffield").fetchone()[0],
        "sdk_nested_ffield_relation": db38.execute(
            "SELECT COUNT(*) FROM sdk_nested_ffield_relation"
        ).fetchone()[0],
    }
    expected = {
        "sdk_type": EXPECTED_TYPES,
        "sdk_field": EXPECTED_FIELDS,
        "sdk_property_ref": EXPECTED_REFS,
        "sdk_nested_ffield": EXPECTED_NESTED,
        "sdk_nested_ffield_relation": EXPECTED_NESTED_REFS,
    }
    require(counts == expected, f"CP37/CP38 table-count mismatch: {counts!r}")
    require(db37.execute("PRAGMA integrity_check").fetchone()[0] == "ok",
            "CP37 integrity check failed")
    require(db38.execute("PRAGMA integrity_check").fetchone()[0] == "ok",
            "CP38 integrity check failed")
    return counts


def get_slot(metadata, key, offset):
    rows = metadata.get(key)
    if not isinstance(rows, list):
        return None
    for item in rows:
        if not isinstance(item, dict):
            continue
        try:
            if isinstance(item.get("offset"), str) and int(item["offset"][3:], 16) == offset:
                return item
        except (ValueError, TypeError):
            continue
    return None


def load_indexes(db37, db38):
    canonical_rows = [dict(row) for row in db37.execute(
        "SELECT address,field_name,field_class,owner_type_ref,source_metadata_json "
        "FROM sdk_field ORDER BY address"
    )]
    nested_rows = [dict(row) for row in db38.execute(
        "SELECT address,field_name,field_class,owner_parent_field_ref,source_metadata_json "
        "FROM sdk_nested_ffield ORDER BY address"
    )]
    type_rows = [dict(row) for row in db37.execute(
        "SELECT address,name,object_class FROM sdk_type ORDER BY address"
    )]

    canonical = {}
    for row in canonical_rows:
        address = parse_address(row["address"], "canonical FField address")
        require(address is not None and address != 0, "Invalid canonical FField address")
        require(address not in canonical, f"Duplicate canonical FField address {address_text(address)}")
        canonical[address] = row

    nested = {}
    for row in nested_rows:
        address = parse_address(row["address"], "nested FField address")
        require(address is not None and address != 0, "Invalid nested FField address")
        require(address not in nested, f"Duplicate nested FField address {address_text(address)}")
        nested[address] = row

    types = {}
    for row in type_rows:
        address = parse_address(row["address"], "SDK type address")
        require(address is not None and address != 0, "Invalid SDK type address")
        require(address not in types, f"Duplicate SDK type address {address_text(address)}")
        types[address] = row

    canonical_enums = [row for row in canonical_rows if row["field_class"] == "EnumProperty"]
    nested_enums = [row for row in nested_rows if row["field_class"] == "EnumProperty"]
    require(len(canonical_enums) == EXPECTED_CANONICAL_ENUMS,
            f"Canonical EnumProperty count mismatch: {len(canonical_enums)}")
    require(len(nested_enums) == EXPECTED_NESTED_ENUMS,
            f"Nested EnumProperty count mismatch: {len(nested_enums)}")
    return canonical, nested, types, canonical_enums, nested_enums


def classify_saved_slot(metadata, pointer):
    slot = get_slot(metadata, "pointer_slots_raw", POINTER_OFFSET)
    if slot is None:
        return {"status": "SAVED_SLOT_MISSING", "saved_address": None, "matches": None}
    saved = parse_address(slot.get("address"), "CP38 saved +0x70")
    if saved is None:
        return {"status": "SAVED_SLOT_ADDRESS_MISSING", "saved_address": None, "matches": None}
    return {
        "status": slot.get("status") or "NO_SAVED_STATUS",
        "saved_address": address_text(saved),
        "matches": saved == pointer,
    }


def classify_owner(field, referenced_parent_addresses, all_parent_addresses,
                   canonical_addresses, nested_addresses, object_addresses):
    if field is None:
        return "NO_VALID_FFIELD_HEADER"
    raw = field["owner_raw"]
    pointer = field["owner_pointer"]
    tag = field["owner_tag"]
    if raw == 0 or pointer == 0:
        return "OWNER_NULL"
    if tag == 0 and pointer in referenced_parent_addresses:
        return "OWNER_REFERENCED_PARENT_FFIELD_TAG0"
    if tag == 0 and pointer in all_parent_addresses:
        return "OWNER_OTHER_ENUMPROPERTY_SOURCE_TAG0"
    if tag == 1 and pointer in object_addresses:
        return "OWNER_UOBJECT_TAG1"
    if tag == 0 and pointer in canonical_addresses:
        return "OWNER_OTHER_CANONICAL_FFIELD_TAG0"
    if tag == 0 and pointer in nested_addresses:
        return "OWNER_OTHER_NESTED_FFIELD_TAG0"
    if tag == 1 and pointer in canonical_addresses.union(nested_addresses):
        return "OWNER_TAG1_POINTS_TO_KNOWN_FFIELD"
    if pointer in object_addresses:
        return f"OWNER_UOBJECT_TAG{tag}"
    if tag == 1:
        return "OWNER_TAG1_NOT_IN_UOBJECT_REGISTRY"
    return "OWNER_TAG0_NOT_IN_KNOWN_FFIELD_INDEX"


def field_header_summary(field):
    if field is None:
        return None
    return {
        "vtable": address_text(field["vtable"]),
        "vtable_status": field["vtable_status"],
        "ffieldclass_pointer": address_text(field["class_pointer"]),
        "ffieldclass_pointer_status": field["class_status"],
        "ffieldclass_name": field["class_name"],
        "ffieldclass_name_status": field["class_name_status"],
        "owner_raw": address_text(field["owner_raw"]),
        "owner_tag": field["owner_tag"],
        "owner_pointer": address_text(field["owner_pointer"]),
        "owner_pointer_status": field["owner_pointer_status"],
        "name_id": field["name_id"],
        "name_number": field["name_number"],
        "field_name": field["name"],
        "field_name_status": field["name_status"],
        "next_raw_not_followed": address_text(field["next"]),
        "flags_raw": f"0x{field['flags']:08X}",
        "header_hex": field["raw"].hex(),
        "ffieldclass_descriptor_hex": field["class_descriptor_raw"],
    }


def validate_target(target, references, canonical, nested, types, objects, space,
                    blocks, current_block, current_cursor, name_cache, descriptor_cache,
                    candidate_cache, all_parent_addresses):
    known_canonical = canonical.get(target)
    known_nested = nested.get(target)
    exported_type = types.get(target)
    object_node = objects.get(target)

    result = {
        "target_address": address_text(target),
        "reference_count": len(references),
        "source_populations": dict(sorted(collections.Counter(
            ref["population"] for ref in references
        ).items())),
        "source_addresses": sorted({ref["source_address"] for ref in references}),
        "identity": None,
        "header_validation": None,
        "owner_classification": None,
        "owner_matches_any_source_parent": None,
        "known_field_metadata_match": None,
        "exported_type": None,
        "uobject": None,
        "field_header": None,
    }

    if known_canonical is not None:
        result["identity"] = "CANONICAL_FFIELD_INDEX"
    elif known_nested is not None:
        result["identity"] = "NESTED_FFIELD_INDEX"
    elif object_node is not None:
        result["identity"] = "UOBJECT_REGISTRY"
        result["uobject"] = {
            "name": object_node.get("name"),
            "class_type": object_node.get("class_type"),
            "registry_index": object_node.get("index"),
        }
        result["exported_type"] = {
            "name": exported_type.get("name"),
            "object_class": exported_type.get("object_class"),
        } if exported_type is not None else "UOBJECT_REGISTRY_STUB_ONLY"
        result["header_validation"] = "NOT_TESTED_AS_FFIELD_TARGET_IS_UOBJECT"
        return result

    if exported_type is not None:
        result["identity"] = "REFLECTION_TYPE_INDEX_NOT_IN_UOBJECT_REGISTRY"
        result["exported_type"] = {
            "name": exported_type.get("name"),
            "object_class": exported_type.get("object_class"),
        }
        result["header_validation"] = "NOT_TESTED_AS_FFIELD_TARGET_IS_EXPORTED_TYPE"
        return result

    first_source = references[0]["source_va"] if references else 0
    field, status = cp19.candidate_field(
        space, target, objects, first_source, blocks, current_block,
        current_cursor, name_cache, descriptor_cache, {}, candidate_cache
    )
    result["candidate_field_status"] = status

    if field is None:
        result["header_validation"] = status
        if known_canonical is not None or known_nested is not None:
            result["known_field_metadata_match"] = False
        return result

    required_statuses = {
        "vtable_status": field["vtable_status"],
        "class_status": field["class_status"],
        "class_name_status": field["class_name_status"],
        "name_status": field["name_status"],
    }
    complete = (
        field["vtable_status"] == "FILE_BACKED"
        and field["class_status"] == "FILE_BACKED"
        and field["class_name"] is not None
        and field["class_name_status"] == "OK"
        and field["name"] is not None
        and field["name_status"] == "OK"
    )
    result["header_validation"] = (
        "F_FIELD_HEADER_AND_NAMES_VALIDATED" if complete
        else "F_FIELD_HEADER_OR_NAME_DECODE_INCOMPLETE"
    )
    result["header_statuses"] = required_statuses
    result["field_header"] = field_header_summary(field)
    referenced_parent_addresses = {ref["source_va"] for ref in references}
    result["owner_classification"] = classify_owner(
        field, referenced_parent_addresses, all_parent_addresses,
        set(canonical), set(nested), set(objects)
    )
    owner_source_matches = (
        field["owner_tag"] == 0 and field["owner_pointer"] in referenced_parent_addresses
    )
    result["owner_matches_referencing_parent"] = owner_source_matches
    result["owner_matching_source_addresses"] = sorted(
        address_text(ref["source_va"]) for ref in references
        if owner_source_matches and ref["source_va"] == field["owner_pointer"]
    )

    if known_canonical is not None:
        expected_name = known_canonical["field_name"]
        expected_class = known_canonical["field_class"]
        result["known_field_metadata_match"] = (
            field["name"] == expected_name and field["class_name"] == expected_class
        )
        result["known_field_metadata_expected"] = {
            "name": expected_name, "class": expected_class
        }
    elif known_nested is not None:
        expected_name = known_nested["field_name"]
        expected_class = known_nested["field_class"]
        result["known_field_metadata_match"] = (
            field["name"] == expected_name and field["class_name"] == expected_class
        )
        result["known_field_metadata_expected"] = {
            "name": expected_name, "class": expected_class
        }
    elif complete:
        result["identity"] = "EXTERNAL_FFIELD_HEADER_VALIDATED"
    else:
        result["identity"] = "EXTERNAL_FILE_BACKED_CANDIDATE_UNCONFIRMED"
    return result


def self_test():
    require(parse_address("0x10") == 16, "Hex address parse failed")
    require(parse_address("16") == 16, "Decimal address parse failed")
    require(parse_address("0x0") == 0, "Zero address must be preserved")
    require(parse_address(None) is None, "NULL address parse failed")
    require(get_slot({"pointer_slots_raw": [
        {"offset": "+0x70", "address": "0x1234", "status": "FILE_BACKED"}
    ]}, "pointer_slots_raw", 0x70)["address"] == "0x1234",
        "CP38 +0x70 slot lookup failed")
    require(get_slot({"pointer_slots_raw": [
        {"offset": "+0x78", "address": "0x1234"}
    ]}, "pointer_slots_raw", 0x70) is None,
        "CP38 slot lookup accepted wrong offset")
    require(classify_saved_slot(
        {"pointer_slots_raw": [{"offset": "+0x70", "address": "0x1234", "status": "FILE_BACKED"}]},
        0x1234
    )["matches"] is True, "Saved/direct pointer match failed")
    require(classify_saved_slot(
        {"pointer_slots_raw": [{"offset": "+0x70", "address": "0x1235", "status": "FILE_BACKED"}]},
        0x1234
    )["matches"] is False, "Saved/direct pointer mismatch was not detected")
    objects = {0x9000}
    canonical = {0x1000}
    nested = {0x2000}
    parents = {0x3000}
    base = {"owner_raw": 0x3000, "owner_pointer": 0x3000, "owner_tag": 0}
    require(classify_owner(base, parents, parents, canonical, nested, objects) ==
            "OWNER_REFERENCED_PARENT_FFIELD_TAG0", "Parent FField owner classification failed")
    tagged = {"owner_raw": 0x9001, "owner_pointer": 0x9000, "owner_tag": 1}
    require(classify_owner(tagged, parents, parents, canonical, nested, objects) ==
            "OWNER_UOBJECT_TAG1", "Tagged UObject owner classification failed")
    null_owner = {"owner_raw": 0, "owner_pointer": 0, "owner_tag": 0}
    require(classify_owner(null_owner, parents, parents, canonical, nested, objects) ==
            "OWNER_NULL", "NULL Owner classification failed")
    raw = bytes(range(0x30))
    require(len(raw.hex()) == 0x60, "Header byte serialization test failed")
    require(EXPECTED_CANONICAL_ENUMS == 4858 and EXPECTED_NESTED_ENUMS == 405,
            "Population constants changed")
    print("CP51_SELF_TEST=PASS")
    print("CP51_SELF_TEST_CASES=13")


def run_audit(args):
    global REPORT, RUN_TAG
    RUN_TAG = args.tag
    report_path = Path(args.report).expanduser()
    require(not report_path.exists(), f"Refusing to overwrite report: {report_path}")

    p37 = Path(args.cp37_db).expanduser()
    p38 = Path(args.cp38_db).expanduser()
    sha37 = verify_db_file(p37, CP37_SIZE, CP37_SQLITE_SHA256, "CP37 SQLite")
    sha38 = verify_db_file(p38, CP38_SIZE, CP38_SHA256, "CP38 SQLite")
    db37 = open_readonly(p37)
    db38 = open_readonly(p38)
    fd = None
    data = None
    try:
        counts = verify_manifests(db37, db38)
        canonical, nested, types, canonical_enums, nested_enums = load_indexes(db37, db38)
        REPORT = [
            "SILVER PALACE ENUMPROPERTY +0x70 TARGET MATERIALIZATION — CP51",
            f"CP51_TAG={RUN_TAG}",
            "ROADMAP_ITEM=2_FField_FProperty",
            "CP51_MODE=TARGETED_READ_ONLY_EXISTING_CORE",
            f"CP37_SQLITE={p37} BYTES={p37.stat().st_size} SHA256={sha37}",
            f"CP38_SQLITE={p38} BYTES={p38.stat().st_size} SHA256={sha38}",
            f"CP37_CP38_COUNTS={counts!r}",
            f"CANONICAL_FFIELD_INDEX={len(canonical)}",
            f"NESTED_FFIELD_INDEX={len(nested)}",
            f"EXPORTED_REFLECTION_TYPE_INDEX={len(types)}",
            f"CANONICAL_ENUMPROPERTY_SOURCES={len(canonical_enums)}",
            f"NESTED_ENUMPROPERTY_SOURCES={len(nested_enums)}",
            "SOURCE_SCOPE=Only known CP37/CP38 EnumProperty addresses; no address-space scan",
            "SOURCE_READ=Exactly one qword at source_address+0x70 per source",
            "TARGET_READ=Only unique non-NULL targets; CP15/CP19 FField header, descriptor and FName validation",
            "POINTER_FOLLOWING=NO; ChildProperties/Next/secondary payload pointers are not followed",
            "CORE_ACCESS=Existing ~/sp.multikey.core via read-only mmap",
            "LIVE_PROCESS=NO; NEW_CORE_CAPTURE=NO; IDA_ACCESS=NO; GAME_MEMORY_WRITE=NO",
        ]

        cp15.REPORT = REPORT
        cp14.REPORT = REPORT
        cp18.REPORT = REPORT
        cp19.REPORT = REPORT
        fd, data, space, objects, groups, chunks, blocks, current_block, current_cursor = cp15.initialize_core()
        cp14.verify_registry_items(space, groups, chunks)
        REPORT.append(f"UOBJECT_REGISTRY_OBJECTS={len(objects)}")
        REPORT.append(f"CORE_EXPECTED_BYTES={CORE_BYTES}")

        source_records = []
        target_references = collections.defaultdict(list)
        source_read_status = collections.Counter()
        population_counts = collections.Counter()
        saved_slot_status = collections.Counter()
        canonical_metadata_slot_counts = collections.Counter()

        sources = [
            ("CANONICAL_CP37", row) for row in canonical_enums
        ] + [
            ("NESTED_CP38", row) for row in nested_enums
        ]

        for population, row in sources:
            source_va = parse_address(row["address"], "EnumProperty source address")
            require(source_va is not None and source_va != 0, "Invalid EnumProperty source address")
            population_counts[population] += 1
            raw, read_result = cp14.read_exact(space, source_va + POINTER_OFFSET, 8)
            record = {
                "population": population,
                "source_address": address_text(source_va),
                "source_va": source_va,
                "source_name": row["field_name"],
                "source_class": row["field_class"],
                "source_owner_ref": row.get("owner_type_ref") or row.get("owner_parent_field_ref"),
                "read_status": read_result.status if raw is None else "OK",
                "raw_qword_hex": raw.hex() if raw is not None else None,
                "target_va": None,
            }
            metadata = json.loads(row["source_metadata_json"]) if row.get("source_metadata_json") else {}
            require(isinstance(metadata, dict), f"Source metadata is not an object: {record['source_address']}")
            if population == "NESTED_CP38":
                saved = classify_saved_slot(metadata, None)
                record["cp38_saved_plus_0x70"] = saved
            else:
                candidate_slot = get_slot(metadata, "candidate_pointer_targets", POINTER_OFFSET)
                canonical_metadata_slot_counts[
                    "PRESENT" if candidate_slot is not None else "MISSING"
                ] += 1
                record["cp37_candidate_slot_present"] = candidate_slot is not None
                if candidate_slot is not None:
                    record["cp37_saved_plus_0x70"] = {
                        "pointer": address_text(parse_address(candidate_slot.get("pointer"), "CP37 saved +0x70")),
                        "target_status": candidate_slot.get("target_status"),
                    }

            if raw is not None:
                pointer = struct.unpack("<Q", raw)[0]
                record["target_va"] = pointer
                record["target_address"] = address_text(pointer) if pointer else None
                record["target_pointer_status"] = cp14.pointer_status(space, pointer)
                if population == "CANONICAL_CP37" and record.get("cp37_candidate_slot_present"):
                    saved_pointer = parse_address(
                        record["cp37_saved_plus_0x70"]["pointer"], "CP37 saved pointer"
                    )
                    record["cp37_saved_plus_0x70"]["matches"] = saved_pointer == pointer
                    canonical_metadata_slot_counts[
                        "MATCH" if saved_pointer == pointer else
                        "MISMATCH" if saved_pointer is not None else "UNPARSEABLE"
                    ] += 1
                if population == "NESTED_CP38":
                    saved_value = record["cp38_saved_plus_0x70"]["saved_address"]
                    saved_int = parse_address(saved_value, "CP38 saved pointer")
                    record["cp38_saved_plus_0x70"]["matches"] = saved_int == pointer
                    if saved_int == pointer:
                        saved_slot_status["MATCH"] += 1
                    elif saved_int is None:
                        saved_slot_status["MISSING_OR_UNREADABLE"] += 1
                    else:
                        saved_slot_status["MISMATCH"] += 1
                if pointer:
                    target_references[pointer].append(record)
            source_read_status[record["read_status"]] += 1
            source_records.append(record)

        require(population_counts == {
            "CANONICAL_CP37": EXPECTED_CANONICAL_ENUMS,
            "NESTED_CP38": EXPECTED_NESTED_ENUMS,
        }, f"Source population count mismatch: {dict(population_counts)!r}")

        REPORT.extend([
            "",
            "SOURCE POINTER READ SUMMARY",
            f"SOURCE_READ_STATUS_COUNTS={dict(sorted(source_read_status.items()))!r}",
            f"CANONICAL_CP37_METADATA_SLOT_COVERAGE={dict(sorted(canonical_metadata_slot_counts.items()))!r}",
            f"NESTED_CP38_SAVED_SLOT_RECONCILIATION={dict(sorted(saved_slot_status.items()))!r}",
            f"UNIQUE_NON_NULL_TARGET_ADDRESSES={len(target_references)}",
            f"NON_NULL_TARGET_REFERENCES={sum(len(v) for v in target_references.values())}",
        ])

        name_cache = {}
        descriptor_cache = {}
        candidate_cache = {}
        parent_addresses = {
            parse_address(row["address"], "EnumProperty parent address")
            for row in canonical_enums + nested_enums
        }
        target_records = []
        target_status_counts = collections.Counter()
        target_class_counts = collections.Counter()
        target_identity_counts = collections.Counter()
        owner_classification_counts = collections.Counter()

        for target in sorted(target_references):
            refs = target_references[target]
            result = validate_target(
                target, refs, canonical, nested, types, objects, space,
                blocks, current_block, current_cursor, name_cache, descriptor_cache,
                candidate_cache, parent_addresses
            )
            result["target_pointer_status"] = cp14.pointer_status(space, target)
            target_identity_counts[result["identity"] or "UNRESOLVED"] += 1
            target_status_counts[result["header_validation"] or "UNRESOLVED"] += 1
            if result.get("field_header"):
                target_class_counts[result["field_header"]["ffieldclass_name"] or "<UNDECODED>"] += 1
                owner_classification_counts[result["owner_classification"]] += 1
            target_records.append(result)

        REPORT.extend([
            "",
            "DISTINCT TARGET CLASSIFICATION SUMMARY",
            f"TARGET_IDENTITY_COUNTS={dict(sorted(target_identity_counts.items()))!r}",
            f"TARGET_HEADER_VALIDATION_COUNTS={dict(sorted(target_status_counts.items()))!r}",
            f"TARGET_FFIELDCLASS_NAME_COUNTS={dict(sorted(target_class_counts.items()))!r}",
            f"TARGET_OWNER_CLASSIFICATION_COUNTS={dict(sorted(owner_classification_counts.items()))!r}",
        ])

        for record in source_records:
            serializable = {key: value for key, value in record.items() if key not in {"source_va", "target_va"}}
            REPORT.append("SOURCE_ROW=" + json.dumps(
                serializable, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ))
        for record in target_records:
            REPORT.append("TARGET_ROW=" + json.dumps(
                record, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ))

        REPORT.extend([
            "",
            "FINAL COUNTERS",
            f"CORE_READ_REQUESTS={space.read_requests}",
            f"CORE_READ_SUCCESSES={space.read_successes}",
            f"CORE_READ_FAILURES={space.read_failures}",
            f"CORE_BYTES_RETURNED={space.bytes_returned}",
            "CoreAccess=read-only",
            "CoreModified=NO",
            "NewCoreCapture=NO",
            "ProcessAttached=NO",
            "LiveMemoryRead=NO",
            "GameMemoryWritten=NO",
            "IDAChanged=NO",
            "SecondaryPointersFollowed=NO",
            "ChildPropertiesOrNextFollowed=NO",
            "FPropertyLayoutValidated=NO",
            "CP51_STATUS=COMPLETE",
        ])
    finally:
        if data is not None:
            data.close()
        if fd is not None:
            import os
            os.close(fd)
        db37.close()
        db38.close()

    text = "\n".join(REPORT) + "\n"
    report_path.write_text(text, encoding="utf-8")
    print("CP51_STATUS=COMPLETE")
    print(f"CP51_TAG={RUN_TAG}")
    print(f"CANONICAL_ENUMPROPERTY_SOURCES={EXPECTED_CANONICAL_ENUMS}")
    print(f"NESTED_ENUMPROPERTY_SOURCES={EXPECTED_NESTED_ENUMS}")
    print(f"UNIQUE_NON_NULL_TARGET_ADDRESSES={len(target_references)}")
    print(f"TARGET_IDENTITY_COUNTS={dict(sorted(target_identity_counts.items()))!r}")
    print(f"TARGET_FFIELDCLASS_NAME_COUNTS={dict(sorted(target_class_counts.items()))!r}")
    print(f"REPORT_PATH={report_path}")
    print(f"REPORT_BYTES={report_path.stat().st_size}")
    print(f"REPORT_SHA256={sha256_file(report_path)}")


def main():
    parser = argparse.ArgumentParser(description="Targeted EnumProperty +0x70 FField materialization")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("self-test")
    audit = sub.add_parser("audit")
    audit.add_argument("--cp37-db", default=str(
        Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"
    ))
    audit.add_argument("--cp38-db", default=str(
        Path.home() / "SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite"
    ))
    audit.add_argument("--report", required=True)
    audit.add_argument("--tag", required=True)
    args = parser.parse_args()
    if args.command == "self-test":
        self_test()
    elif args.command == "audit":
        try:
            run_audit(args)
        except Exception as exc:
            failure = REPORT + [
                "",
                "CP51_STATUS=FAILED",
                "FPropertyLayoutValidated=NO",
                f"ERROR={type(exc).__name__}: {exc}",
                "TRACEBACK:",
                traceback.format_exc().rstrip(),
                "CoreAccess=read-only",
                "CoreModified=NO",
                "NewCoreCapture=NO",
                "ProcessAttached=NO",
                "LiveMemoryRead=NO",
                "GameMemoryWritten=NO",
                "IDAChanged=NO",
            ]
            report_path = Path(args.report).expanduser()
            if not report_path.exists():
                report_path.write_text("\n".join(failure) + "\n", encoding="utf-8")
            print(f"CP51_STATUS=FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
            print(f"REPORT_PATH={report_path}", file=sys.stderr)
            raise


if __name__ == "__main__":
    main()
