#!/usr/bin/env python3
import argparse
import collections
import hashlib
import json
import sqlite3
import sys
from pathlib import Path
from urllib.parse import quote

CP37_SIZE = 998_715_392
CP37_SHA256 = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP38_SIZE = 53_800_960
CP38_SHA256 = "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd"
CP32_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP37_SIDECAR_SHA256 = "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673"
CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
CP38_SCHEMA = "silver-palace-core-sdk-nested-ffield/1"
EXPECTED_CP37 = {"sdk_type": 40_639, "sdk_field": 132_274, "sdk_property_ref": 234_149}
EXPECTED_CP38 = {"sdk_nested_ffield": 10_784, "sdk_nested_ffield_relation": 10_784}
EXPECTED_OPTIONAL = 35
OPTIONAL_CLASS = "OptionalProperty"
VALUE_SLOT = "+0x70"
UPSTREAM_COMMIT = "57158df66100894d30bfab1ef1050c8ca62b4707"
UPSTREAM_HEADER = "Engine/Source/Runtime/CoreUObject/Public/UObject/PropertyOptional.h"
CP37_DEFAULT = Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"
CP38_DEFAULT = Path.home() / "SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def parse_integer(value, label="integer", allow_null=False):
    if value is None or value == "":
        if allow_null:
            return None
        raise RuntimeError(f"{label} is NULL")
    if isinstance(value, bool):
        raise RuntimeError(f"{label} is boolean")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str):
        token = value.strip()
        if not token:
            if allow_null:
                return None
            raise RuntimeError(f"{label} is empty")
        parsed = int(token, 16) if token.lower().startswith("0x") else int(token, 10)
    else:
        raise RuntimeError(f"{label} has unsupported type {type(value).__name__}")
    require(-(1 << 63) <= parsed < (1 << 64), f"{label} is outside supported integer range")
    return parsed


def parse_address(value, label="address", allow_null=False):
    if value is None or value == "" or value == 0 or value == "0x0":
        if allow_null:
            return None
        raise RuntimeError(f"{label} is NULL")
    parsed = parse_integer(value, label)
    require(0 < parsed <= 0xFFFFFFFFFFFFFFFF, f"{label} is outside uint64 address range")
    return parsed


def address_text(value):
    return None if value is None else f"0x{value:X}"


def parse_metadata(raw, label):
    try:
        value = json.loads(raw) if isinstance(raw, str) else raw
    except Exception as exc:
        raise RuntimeError(f"{label}: malformed source_metadata_json: {exc}") from exc
    require(isinstance(value, dict), f"{label}: metadata must be an object")
    return value


def scalar_candidate(metadata, keys, label):
    values = metadata.get("candidate_scalar_values") or {}
    require(isinstance(values, dict), f"{label}: candidate_scalar_values is not an object")
    for key in keys:
        if key in values:
            return parse_integer(values[key], f"{label} {key}", allow_null=True)
    return None


def pointer_candidate(metadata, slot, label):
    values = metadata.get("candidate_pointer_values") or {}
    require(isinstance(values, dict), f"{label}: candidate_pointer_values is not an object")
    require(slot in values, f"{label}: candidate pointer {slot} missing")
    return parse_address(values[slot], f"{label} {slot}", allow_null=True)


def pointer_target(metadata, slot, label):
    items = metadata.get("candidate_pointer_targets") or []
    require(isinstance(items, list), f"{label}: candidate_pointer_targets is not a list")
    found = [item for item in items if isinstance(item, dict) and item.get("offset") == slot]
    require(len(found) <= 1, f"{label}: duplicate candidate pointer target at {slot}")
    return found[0] if found else None


def truthy_database_flag(value):
    return value is True or value == 1 or value == "1" or (isinstance(value, str) and value.lower() == "true")


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def open_readonly(path, label):
    require(path.is_file(), f"{label} SQLite database missing: {path}")
    uri = f"file:{quote(str(path.resolve()), safe='/')}?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1,
            f"{label}: SQLite query_only is not enabled")
    return db


def verify_database_files(cp37_path, cp38_path):
    require(cp37_path.is_file(), f"CP37 DB missing: {cp37_path}")
    require(cp37_path.stat().st_size == CP37_SIZE,
            f"CP37 byte-size mismatch: {cp37_path.stat().st_size}")
    cp37_sha = sha256_file(cp37_path)
    require(cp37_sha == CP37_SHA256, f"CP37 SHA-256 mismatch: {cp37_sha}")
    require(cp38_path.is_file(), f"CP38 DB missing: {cp38_path}")
    require(cp38_path.stat().st_size == CP38_SIZE,
            f"CP38 byte-size mismatch: {cp38_path.stat().st_size}")
    cp38_sha = sha256_file(cp38_path)
    require(cp38_sha == CP38_SHA256, f"CP38 SHA-256 mismatch: {cp38_sha}")
    return cp37_sha, cp38_sha


def verify_manifests(db37, db38):
    m37 = db37.execute(
        "SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count "
        "FROM sdk_manifest WHERE singleton=1"
    ).fetchone()
    require(m37 is not None, "CP37 manifest missing")
    expected37 = (CP37_SCHEMA, CP32_SHA256, 15_191_073, EXPECTED_CP37["sdk_property_ref"])
    require(tuple(m37) == expected37, f"CP37 manifest mismatch: {tuple(m37)!r}")
    counts37 = {
        table: db37.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in EXPECTED_CP37
    }
    require(counts37 == EXPECTED_CP37, f"CP37 table counts mismatch: {counts37!r}")

    m38 = db38.execute(
        "SELECT schema_version,cp32_sha256,cp37_sha256,nested_field_count,nested_relation_count "
        "FROM sdk_nested_manifest WHERE singleton=1"
    ).fetchone()
    require(m38 is not None, "CP38 manifest missing")
    expected38 = (CP38_SCHEMA, CP32_SHA256, CP37_SIDECAR_SHA256, 10_784, 10_784)
    require(tuple(m38) == expected38, f"CP38 manifest mismatch: {tuple(m38)!r}")
    counts38 = {
        table: db38.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in EXPECTED_CP38
    }
    require(counts38 == EXPECTED_CP38, f"CP38 table counts mismatch: {counts38!r}")
    return counts37, counts38


def validate_optional_pair(parent, child, relation):
    failures = []
    parent_address = parse_address(parent["address"], "OptionalProperty address")
    child_address = parse_address(child["address"], "nested child address")
    pointer = pointer_candidate(parent["metadata"], VALUE_SLOT, f"OptionalProperty {address_text(parent_address)}")
    if pointer is None:
        failures.append("OPTIONAL_VALUE_POINTER_NULL")
    elif pointer != child_address:
        failures.append("OPTIONAL_VALUE_POINTER_MISMATCH")

    target = pointer_target(parent["metadata"], VALUE_SLOT, f"OptionalProperty {address_text(parent_address)}")
    if target is None:
        failures.append("OPTIONAL_VALUE_CANDIDATE_TARGET_MISSING")
    else:
        if target.get("target_status") != "FILE_BACKED":
            failures.append("OPTIONAL_VALUE_CANDIDATE_NOT_FILE_BACKED")
        roles = target.get("roles") or []
        if "NESTED_FFIELD_REFERENCE_CANDIDATE" not in roles:
            failures.append("OPTIONAL_VALUE_CANDIDATE_ROLE_MISSING")

    if relation["slot_offset"] != VALUE_SLOT:
        failures.append("OPTIONAL_RELATION_SLOT_MISMATCH")
    if parse_address(relation["parent_field_ref"], "nested relation parent") != parent_address:
        failures.append("OPTIONAL_RELATION_PARENT_ADDRESS_MISMATCH")
    if parse_address(relation["nested_field_ref"], "nested relation child") != child_address:
        failures.append("OPTIONAL_RELATION_CHILD_ADDRESS_MISMATCH")
    if relation["parent_field_class"] != OPTIONAL_CLASS or parent["field_class"] != OPTIONAL_CLASS:
        failures.append("OPTIONAL_PARENT_CLASS_MISMATCH")
    if relation["parent_field_name"] != parent["field_name"]:
        failures.append("OPTIONAL_PARENT_NAME_MISMATCH")
    if relation["nested_field_class"] != child["field_class"]:
        failures.append("OPTIONAL_CHILD_CLASS_MISMATCH")
    if relation["nested_field_name"] != child["field_name"]:
        failures.append("OPTIONAL_CHILD_NAME_MISMATCH")

    child_owner = parse_address(child["owner_parent_field_ref"], "nested Owner parent")
    relation_parent = parse_address(relation["parent_field_ref"], "relation parent")
    if child_owner != relation_parent:
        failures.append("OPTIONAL_CHILD_OWNER_PARENT_MISMATCH")
    if parse_integer(child["owner_tag"], "nested Owner tag") != 0:
        failures.append("OPTIONAL_CHILD_OWNER_TAG_NOT_ZERO")
    child_metadata = child["metadata"]
    saved_parent = child_metadata.get("owner_parent_field_ref")
    if parse_address(saved_parent, "nested metadata Owner parent") != relation_parent:
        failures.append("OPTIONAL_CHILD_METADATA_OWNER_MISMATCH")
    if relation["validation_status"] != "FFIELD_SIGNATURE_AND_OWNER_TAG0_PARENT_VERIFIED":
        failures.append("OPTIONAL_NESTED_VALIDATION_STATUS_MISMATCH")
    if not truthy_database_flag(relation["name_rule_match"]):
        failures.append("OPTIONAL_NAME_RULE_MISMATCH")
    return failures


def report_row(parent, child, relation, owner, known_field_classes):
    parent_address = parse_address(parent["address"])
    child_address = parse_address(child["address"])
    label = f"{parent['field_name'] or '<unnamed>'}@{address_text(parent_address)}"
    parent_md = parent["metadata"]
    child_md = child["metadata"]
    parent_size = scalar_candidate(parent_md, ["+0x30_u32", "+0x30_i32"], label)
    if parent_size is None:
        parent_size = parse_integer(parent["element_size_candidate"], f"{label} ElementSize candidate", allow_null=True)
    child_size = scalar_candidate(child_md, ["+0x30_i32", "+0x30_u32"], f"child {address_text(child_address)}")
    parent34 = scalar_candidate(parent_md, ["+0x34_u32", "+0x34_i32"], label)
    if parent34 is None:
        parent34 = parse_integer(parent["value_34_raw"], f"{label} +0x34", allow_null=True)
    parent38 = scalar_candidate(parent_md, ["+0x38_u64", "+0x38_u64_raw"], label)
    if parent38 is None:
        parent38 = parse_integer(parent["flags_38_raw_candidate"], f"{label} +0x38", allow_null=True)
    parent40 = scalar_candidate(parent_md, ["+0x40_u32"], label)
    if parent40 is None:
        parent40 = parse_integer(parent["value_40_raw"], f"{label} +0x40", allow_null=True)
    parent44 = scalar_candidate(parent_md, ["+0x44_i32"], label)
    if parent44 is None:
        parent44 = parse_integer(parent["offset_internal_candidate"], f"{label} +0x44", allow_null=True)
    return {
        "parent_address": address_text(parent_address),
        "parent_name": parent["field_name"],
        "owner_address": address_text(parse_address(parent["owner_type_ref"], "OptionalProperty owner")),
        "owner_name": owner["name"],
        "owner_class": owner["object_class"],
        "parent_element_size_candidate": parent_size,
        "parent_plus34_raw": parent34,
        "parent_plus38_raw": parent38,
        "parent_plus40_raw": parent40,
        "parent_plus44_raw": parent44,
        "child_address": address_text(child_address),
        "child_class": child["field_class"],
        "child_name": child["field_name"],
        "child_element_size_candidate": child_size,
        "child_name_match": child["name_match"],
        "child_owner_tag": child["owner_tag"],
        "child_next": child["next_field_ref"],
        "relation_name_rule_expected": relation["name_rule_expected"],
        "relation_name_rule_match": relation["name_rule_match"],
        "child_class_in_cp37_fieldclass_set": child["field_class"] in known_field_classes,
        "parent_child_size_equal": None if parent_size is None or child_size is None else parent_size == child_size,
        "parent_minus_child_size": None if parent_size is None or child_size is None else parent_size - child_size
    }


def audit(cp37_path, cp38_path, report_path, tag):
    cp37_sha, cp38_sha = verify_database_files(cp37_path, cp38_path)
    db37 = open_readonly(cp37_path, "CP37")
    db38 = open_readonly(cp38_path, "CP38")
    try:
        counts37, counts38 = verify_manifests(db37, db38)
        parents = []
        for raw in db37.execute(
            "SELECT address,field_name,field_class,owner_type_ref,element_size_candidate,"
            "value_34_raw,flags_38_raw_candidate,value_40_raw,offset_internal_candidate,source_metadata_json "
            "FROM sdk_field WHERE field_class=? ORDER BY address",
            (OPTIONAL_CLASS,)
        ):
            row = dict(raw)
            row["metadata"] = parse_metadata(row["source_metadata_json"], f"OptionalProperty {row['address']}")
            parents.append(row)
        require(len(parents) == EXPECTED_OPTIONAL,
                f"OptionalProperty population mismatch: {len(parents)} != {EXPECTED_OPTIONAL}")
        parent_by_address = {parse_address(row["address"]): row for row in parents}
        require(len(parent_by_address) == EXPECTED_OPTIONAL, "Duplicate OptionalProperty parent addresses")

        owner_rows = {
            parse_address(row["address"]): dict(row)
            for row in db37.execute("SELECT address,name,object_class,source_category FROM sdk_type")
        }
        known_field_classes = {
            row["field_class"] for row in db37.execute("SELECT DISTINCT field_class FROM sdk_field")
        }
        child_rows = {
            parse_address(row["address"]): dict(row)
            for row in db38.execute(
                "SELECT address,field_name,field_class,owner_parent_field_ref,next_field_ref,owner_tag,name_match,source_metadata_json "
                "FROM sdk_nested_ffield"
            )
        }
        for child in child_rows.values():
            child["metadata"] = parse_metadata(child["source_metadata_json"], f"nested field {child['address']}")

        relations = [
            dict(row) for row in db38.execute(
                "SELECT parent_field_ref,slot_offset,nested_field_ref,parent_field_name,parent_field_class,"
                "nested_field_name,nested_field_class,name_rule_expected,name_rule_match,validation_status "
                "FROM sdk_nested_ffield_relation WHERE parent_field_class=? AND slot_offset=? "
                "ORDER BY parent_field_ref",
                (OPTIONAL_CLASS, VALUE_SLOT)
            )
        ]
        require(len(relations) == EXPECTED_OPTIONAL,
                f"OptionalProperty +0x70 relation count mismatch: {len(relations)} != {EXPECTED_OPTIONAL}")
        relation_by_parent = {}
        for relation in relations:
            key = parse_address(relation["parent_field_ref"], "relation parent")
            require(key not in relation_by_parent, f"Duplicate OptionalProperty relation for {address_text(key)}")
            relation_by_parent[key] = relation
        require(set(relation_by_parent) == set(parent_by_address),
                "OptionalProperty parent/relation address sets do not match")

        rows = []
        failures = []
        relation_child_addresses = set()
        owner_source_categories = collections.Counter()
        for parent_address in sorted(parent_by_address):
            parent = parent_by_address[parent_address]
            relation = relation_by_parent[parent_address]
            child_address = parse_address(relation["nested_field_ref"], "nested relation child")
            child = child_rows.get(child_address)
            if child is None:
                failures.append((address_text(parent_address), "NESTED_CHILD_ROW_MISSING"))
                continue
            relation_child_addresses.add(child_address)
            owner_address = parse_address(parent["owner_type_ref"], "OptionalProperty owner")
            owner = owner_rows.get(owner_address)
            if owner is None:
                failures.append((address_text(parent_address), "OPTIONAL_OWNER_NOT_IN_SDK_TYPE_INDEX"))
                owner = {"name": None, "object_class": None, "source_category": None}
            owner_source_categories[owner.get("source_category")] += 1
            pair_failures = validate_optional_pair(parent, child, relation)
            for failure in pair_failures:
                failures.append((address_text(parent_address), failure))
            if child["field_class"] not in known_field_classes:
                failures.append((address_text(parent_address), "OPTIONAL_CHILD_CLASS_NOT_IN_CANONICAL_FFIELDCLASS_SET"))
            rows.append(report_row(parent, child, relation, owner, known_field_classes))

        if len(relation_child_addresses) != EXPECTED_OPTIONAL:
            failures.append(("OPTIONAL_CHILD_ADDRESS_UNIQUENESS",
                             len(relation_child_addresses), EXPECTED_OPTIONAL))
        if len(rows) != EXPECTED_OPTIONAL:
            failures.append(("OPTIONAL_ROW_ACCOUNTING", len(rows), EXPECTED_OPTIONAL))

        parent_size_hist = collections.Counter()
        child_size_hist = collections.Counter()
        child_class_hist = collections.Counter()
        child_name_hist = collections.Counter()
        size_pair_hist = collections.Counter()
        child_name_match_hist = collections.Counter()
        parent34_hist = collections.Counter()
        parent40_hist = collections.Counter()
        parent44_hist = collections.Counter()
        parent38_hist = collections.Counter()
        missing_parent_size = missing_child_size = 0
        for row in rows:
            parent_size_hist[row["parent_element_size_candidate"]] += 1
            child_size_hist[row["child_element_size_candidate"]] += 1
            child_class_hist[row["child_class"]] += 1
            child_name_hist[row["child_name"]] += 1
            child_name_match_hist[str(row["child_name_match"])] += 1
            parent34_hist[row["parent_plus34_raw"]] += 1
            parent40_hist[row["parent_plus40_raw"]] += 1
            parent44_hist[row["parent_plus44_raw"]] += 1
            parent38_hist[row["parent_plus38_raw"]] += 1
            if row["parent_element_size_candidate"] is None:
                missing_parent_size += 1
            if row["child_element_size_candidate"] is None:
                missing_child_size += 1
            if row["parent_element_size_candidate"] is None or row["child_element_size_candidate"] is None:
                size_pair_hist["MISSING_SIZE_VALUE"] += 1
            elif row["parent_element_size_candidate"] == row["child_element_size_candidate"]:
                size_pair_hist["EQUAL"] += 1
            elif row["parent_element_size_candidate"] > row["child_element_size_candidate"]:
                size_pair_hist["PARENT_GREATER"] += 1
            else:
                size_pair_hist["PARENT_SMALLER"] += 1

        optional_value_children_in_known_set = sum(1 for row in rows if row["child_class_in_cp37_fieldclass_set"])
        relation_name_matches = sum(1 for row in rows if truthy_database_flag(row["relation_name_rule_match"]))
        parent34_zero = sum(1 for row in rows if row["parent_plus34_raw"] == 0)
        parent40_zero = sum(1 for row in rows if row["parent_plus40_raw"] == 0)
        if parent34_zero != EXPECTED_OPTIONAL:
            failures.append(("OPTIONAL_PLUS34_ZERO_POPULATION", parent34_zero, EXPECTED_OPTIONAL))
        if parent40_zero != EXPECTED_OPTIONAL:
            failures.append(("OPTIONAL_PLUS40_ZERO_POPULATION", parent40_zero, EXPECTED_OPTIONAL))
        status = "PASS" if not failures else "FAIL"
        report = [
            "SILVER PALACE OPTIONALPROPERTY VALUE-CHILD SEMANTIC AUDIT — CP62",
            f"CP62_TAG={tag}",
            "ROADMAP_ITEM=2_FField_FProperty",
            "SCOPE=READ_ONLY_CP37_CP38_SQLITE_ONLY",
            f"CP37_BYTES={CP37_SIZE}",
            f"CP37_SHA256={cp37_sha}",
            f"CP37_COUNTS={counts37!r}",
            f"CP38_BYTES={CP38_SIZE}",
            f"CP38_SHA256={cp38_sha}",
            f"CP38_COUNTS={counts38!r}",
            f"OPTIONALPROPERTY_ROWS={len(parents)}",
            f"OPTIONALPROPERTY_PLUS0X70_RELATIONS={len(relations)}",
            f"OPTIONALPROPERTY_UNIQUE_CHILDREN={len(relation_child_addresses)}",
            f"OPTIONALPROPERTY_ROW_FAILURES={len(failures)}",
            "",
            "PINNED_UPSTREAM_MEMBER_EVIDENCE",
            f"UPSTREAM_COMMIT={UPSTREAM_COMMIT}",
            f"UPSTREAM_HEADER={UPSTREAM_HEADER}",
            "FOptionalProperty : FProperty, FOptionalPropertyLayout (header line 185)",
            "FOptionalPropertyLayout stores FProperty* ValueProperty (header line 149)",
            "FOptionalPropertyLayout::GetValueProperty() returns ValueProperty (header lines 20-23)",
            "FOptionalProperty constructors initialize FOptionalPropertyLayout from an FProperty* (header lines 195-201)",
            "This is source evidence for the member name/type; captured offset still requires row-level CP37/CP38 correlation.",
            "",
            "CAPTURED_BUILD_VALUEPROPERTY_RELATION",
            f"RELATION_ROWS={len(relations)}",
            f"EXACT_PARENT_RAW_POINTER_AND_CP38_CHILD_MATCHES={len(rows) - sum(1 for f in failures if f[1] in ('OPTIONAL_VALUE_POINTER_MISMATCH','OPTIONAL_RELATION_CHILD_ADDRESS_MISMATCH'))}",
            f"RELATION_NAME_RULE_MATCHES={relation_name_matches}/{len(rows)}",
            f"CHILD_OWNER_PARENT_AND_TAG0_MATCHES={len(rows) - sum(1 for f in failures if f[1] in ('OPTIONAL_CHILD_OWNER_PARENT_MISMATCH','OPTIONAL_CHILD_OWNER_TAG_NOT_ZERO','OPTIONAL_CHILD_METADATA_OWNER_MISMATCH'))}/{len(rows)}",
            f"CHILD_CLASS_IN_CANONICAL_FIELDCLASS_SET={optional_value_children_in_known_set}/{len(rows)}",
            f"OWNER_SOURCE_CATEGORIES={dict(sorted(owner_source_categories.items(), key=lambda x: str(x[0])))}",
            f"CHILD_FIELDCLASS_COUNTS={dict(sorted(child_class_hist.items(), key=lambda x: str(x[0])))}",
            f"CHILD_NAME_COUNTS={dict(sorted(child_name_hist.items(), key=lambda x: str(x[0])))}",
            f"CHILD_NAME_MATCH_COLUMN_COUNTS={dict(sorted(child_name_match_hist.items()))}",
            "",
            "COMMON_HEADER_NUMERIC_CROSSCHECK_NO_MEMBER_PROMOTION",
            f"PARENT_PLUS34_ZERO={parent34_zero}/{len(rows)}",
            f"PARENT_PLUS34_HISTOGRAM={dict(sorted(parent34_hist.items(), key=lambda x: str(x[0])))}",
            f"PARENT_PLUS40_ZERO={parent40_zero}/{len(rows)}",
            f"PARENT_PLUS40_HISTOGRAM={dict(sorted(parent40_hist.items(), key=lambda x: str(x[0])))}",
            f"PARENT_PLUS38_RAW_MASK_HISTOGRAM={dict(sorted(parent38_hist.items(), key=lambda x: str(x[0])))}",
            f"PARENT_PLUS44_RAW_CANDIDATE_HISTOGRAM={dict(sorted(parent44_hist.items(), key=lambda x: str(x[0])))}",
            "",
            "ELEMENTSIZE_CANDIDATE_CORRELATION_ONLY",
            f"PARENT_ELEMENTSIZE_HISTOGRAM={dict(sorted(parent_size_hist.items(), key=lambda x: str(x[0])))}",
            f"CHILD_ELEMENTSIZE_HISTOGRAM={dict(sorted(child_size_hist.items(), key=lambda x: str(x[0])))}",
            f"PARENT_CHILD_SIZE_PAIR_COUNTS={dict(sorted(size_pair_hist.items()))}",
            f"MISSING_PARENT_ELEMENTSIZE={missing_parent_size}",
            f"MISSING_CHILD_ELEMENTSIZE={missing_child_size}",
            "No CalcSize() formula is tested: captured child MinAlignment and intrusive-unset-state data are not available in the CP37/CP38 schemas.",
            "",
            "ROW_DETAILS_JSONL",
        ]
        for row in rows:
            report.append(json.dumps(row, sort_keys=True))
        report.extend(["", "FAILURES"])
        for failure in failures:
            report.append("  FAILURE=" + repr(failure))
        report.extend([
            "",
            "SAFETY_AND_STAGE_GATES",
            "SQLITE_OPEN_MODE=READ_ONLY",
            "SQLITE_QUERY_ONLY=1",
            "CORE_READS=0",
            "NEW_CORE_CAPTURE=NO",
            "LIVE_PROCESS_ACCESS=NO",
            "IDA_ACCESS=NO",
            "GAME_MEMORY_WRITES=NO",
            "DATABASE_WRITES=NO",
            "FLAGS_MODIFIED=NO",
            "FPropertyLayoutValidated=NO",
            f"CP62_CONSISTENCY_STATUS={status}",
            f"CP62_STATUS={'OPTIONALPROPERTY_VALUEPROPERTY_RELATION_VALIDATED' if status == 'PASS' else 'AUDIT_FAILED'}",
        ])
        report_text = "\n".join(report) + "\n"
        Path(report_path).write_text(report_text, encoding="utf-8")
        print(f"CP62_CONSISTENCY_STATUS={status}")
        print(f"CP62_STATUS={'OPTIONALPROPERTY_VALUEPROPERTY_RELATION_VALIDATED' if status == 'PASS' else 'AUDIT_FAILED'}")
        print(f"CP62_FAILURE_ROWS={len(failures)}")
        print(f"OPTIONALPROPERTY_ROWS={len(rows)}")
        print(f"OPTIONALPROPERTY_CHILDREN_VALIDATED={len(relation_child_addresses)}")
        print(f"REPORT_BYTES={Path(report_path).stat().st_size}")
        print(f"REPORT_SHA256={sha256_file(Path(report_path))}")
        return 0 if status == "PASS" else 1
    finally:
        db37.close()
        db38.close()


def synthetic_pair():
    parent = {
        "address":"0x1000","field_name":"OptionalValue","field_class":OPTIONAL_CLASS,
        "metadata":{
            "candidate_pointer_values":{VALUE_SLOT:"0x2000"},
            "candidate_pointer_targets":[{
                "offset":VALUE_SLOT,"pointer":"0x2000","target_status":"FILE_BACKED",
                "roles":["NESTED_FFIELD_REFERENCE_CANDIDATE"]
            }]
        }
    }
    child = {
        "address":"0x2000","field_name":"Value","field_class":"IntProperty",
        "owner_parent_field_ref":"0x1000","owner_tag":0,"metadata":{"owner_parent_field_ref":"0x1000"}
    }
    relation = {
        "parent_field_ref":"0x1000","slot_offset":VALUE_SLOT,"nested_field_ref":"0x2000",
        "parent_field_name":"OptionalValue","parent_field_class":OPTIONAL_CLASS,
        "nested_field_name":"Value","nested_field_class":"IntProperty",
        "name_rule_expected":"Value","name_rule_match":1,
        "validation_status":"FFIELD_SIGNATURE_AND_OWNER_TAG0_PARENT_VERIFIED"
    }
    return parent, child, relation


def self_test():
    tests = 0
    require(parse_address("0x10") == 16, "hex address parser")
    tests += 1
    require(parse_address("16") == 16, "decimal address parser")
    tests += 1
    require(parse_address("0x0", allow_null=True) is None, "null address parser")
    tests += 1
    require(scalar_candidate({"candidate_scalar_values":{"+0x30_i32":"8"}},["+0x30_i32"],"fixture") == 8,
            "scalar candidate parser")
    tests += 1

    parent, child, relation = synthetic_pair()
    require(pointer_candidate(parent["metadata"],VALUE_SLOT,"fixture") == 0x2000,
            "nested pointer extraction")
    tests += 1
    require(pointer_target(parent["metadata"],VALUE_SLOT,"fixture")["target_status"] == "FILE_BACKED",
            "nested target descriptor extraction")
    tests += 1
    require(validate_optional_pair(parent,child,relation) == [],
            "valid OptionalProperty value-child relation")
    tests += 1

    p,c,r = synthetic_pair()
    p["metadata"]["candidate_pointer_values"][VALUE_SLOT] = "0x2001"
    require("OPTIONAL_VALUE_POINTER_MISMATCH" in validate_optional_pair(p,c,r),
            "raw pointer mismatch rejection")
    tests += 1

    p,c,r = synthetic_pair()
    r["slot_offset"] = "+0x78"
    require("OPTIONAL_RELATION_SLOT_MISMATCH" in validate_optional_pair(p,c,r),
            "wrong relation slot rejection")
    tests += 1

    p,c,r = synthetic_pair()
    r["parent_field_class"] = "ArrayProperty"
    require("OPTIONAL_PARENT_CLASS_MISMATCH" in validate_optional_pair(p,c,r),
            "parent class mismatch rejection")
    tests += 1

    p,c,r = synthetic_pair()
    r["parent_field_name"] = "WrongName"
    require("OPTIONAL_PARENT_NAME_MISMATCH" in validate_optional_pair(p,c,r),
            "parent name mismatch rejection")
    tests += 1

    p,c,r = synthetic_pair()
    r["nested_field_class"] = "BoolProperty"
    require("OPTIONAL_CHILD_CLASS_MISMATCH" in validate_optional_pair(p,c,r),
            "child class mismatch rejection")
    tests += 1

    p,c,r = synthetic_pair()
    r["nested_field_name"] = "WrongChildName"
    require("OPTIONAL_CHILD_NAME_MISMATCH" in validate_optional_pair(p,c,r),
            "child name mismatch rejection")
    tests += 1

    p,c,r = synthetic_pair()
    c["owner_parent_field_ref"] = "0x9999"
    require("OPTIONAL_CHILD_OWNER_PARENT_MISMATCH" in validate_optional_pair(p,c,r),
            "Owner parent mismatch rejection")
    tests += 1

    p,c,r = synthetic_pair()
    c["owner_tag"] = 1
    require("OPTIONAL_CHILD_OWNER_TAG_NOT_ZERO" in validate_optional_pair(p,c,r),
            "Owner tag mismatch rejection")
    tests += 1

    p,c,r = synthetic_pair()
    r["name_rule_match"] = 0
    require("OPTIONAL_NAME_RULE_MISMATCH" in validate_optional_pair(p,c,r),
            "name-rule mismatch rejection")
    tests += 1

    p,c,r = synthetic_pair()
    r["validation_status"] = "FILE_BACKED"
    require("OPTIONAL_NESTED_VALIDATION_STATUS_MISMATCH" in validate_optional_pair(p,c,r),
            "nested validation status rejection")
    tests += 1

    p,c,r = synthetic_pair()
    p["metadata"]["candidate_pointer_targets"] = []
    require("OPTIONAL_VALUE_CANDIDATE_TARGET_MISSING" in validate_optional_pair(p,c,r),
            "missing target descriptor rejection")
    tests += 1

    p,c,r = synthetic_pair()
    p["metadata"]["candidate_pointer_targets"].append(dict(p["metadata"]["candidate_pointer_targets"][0]))
    duplicate_rejected = False
    try:
        pointer_target(p["metadata"],VALUE_SLOT,"fixture")
    except RuntimeError:
        duplicate_rejected = True
    require(duplicate_rejected, "duplicate target descriptor rejection")
    tests += 1

    require(truthy_database_flag(1) and truthy_database_flag(True) and not truthy_database_flag(0),
            "database boolean parser")
    tests += 1

    print("CP62_SELF_TEST=PASS")
    print(f"CP62_SELF_TEST_CASES={tests}")
    print("CP62_SELF_TEST_NEGATIVE_CASES=12")
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["audit","self-test"])
    parser.add_argument("--report")
    parser.add_argument("--tag", default="MANUAL")
    parser.add_argument("--cp37-db", default=str(CP37_DEFAULT))
    parser.add_argument("--cp38-db", default=str(CP38_DEFAULT))
    args = parser.parse_args()
    if args.command == "self-test":
        return self_test()
    require(args.report, "--report is required for audit")
    return audit(Path(args.cp37_db).expanduser(), Path(args.cp38_db).expanduser(), args.report, args.tag)


if __name__ == "__main__":
    raise SystemExit(main())
