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
CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
CP38_SCHEMA = "silver-palace-core-sdk-nested-ffield/1"
CP32_BYTES = 15_191_073
CP32_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP37_SIDE_CAR_SHA256 = "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673"
CP37_COUNTS = {"sdk_type": 40_639, "sdk_field": 132_274, "sdk_property_ref": 234_149}
CP38_COUNTS = {"sdk_nested_ffield": 10_784, "sdk_nested_ffield_relation": 10_784}
EXPECTED_OWNER_PROFILE = {"PASS": 12_845, "FAIL": 1, "NO_SIZE": 19_880}
PROPERTY_COLLECTOR = "0x79136B9D0"
EXPECTED_PC_CLASSES = {
    "BoolProperty": 1, "EnumProperty": 2, "IntProperty": 1,
    "ObjectProperty": 2, "StrProperty": 1, "StructProperty": 23,
}
EXPECTED_PC_REFS = {"+0x70": 25, "+0x78": 2}
CP56_REPORT_BYTES = 17_553
CP56_REPORT_SHA256 = "e0076f0fa3cacf6785e39ff5301b918401c2ee582fce3a63af03c3a2de8df33f"
CP56_REPORT_GIT_BLOB = "23bfae08d828a61f6df2e668bf6dc6627340a653"
CP56_REPORT_COMMIT = "0c0f5efc5bac0045e2bde9a31c7960b69aed89a5"
UNREAL_COMMIT = "57158df66100894d30bfab1ef1050c8ca62b4707"
UNREAL_TYPE_HEADER_BLOB = "6390b9fba64668ba1123cc6667759b5e9a5ed885"
RUN_TAG = "UNSET"
REPORT = []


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
            except ValueError:
                raise RuntimeError(f"{label}: invalid integer {value!r}")
    raise RuntimeError(f"{label}: unsupported type {type(value).__name__}")


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_blob_sha(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def open_readonly(path, label):
    path = Path(path).expanduser()
    require(path.is_file(), f"{label} database missing: {path}")
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1,
            f"{label} SQLite query_only is not enabled")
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


def read_manifest(db, expected_schema, expected_counts, label):
    table = "sdk_manifest" if label == "CP37" else "sdk_nested_manifest"
    manifest = db.execute(f"SELECT * FROM {table} WHERE singleton=1").fetchone()
    require(manifest is not None, f"{label} manifest missing")
    if label == "CP37":
        require(manifest["schema_version"] == expected_schema,
                f"{label} schema mismatch: {manifest['schema_version']}")
        require(manifest["source_sdk_sha256"] == CP32_SHA256
                and manifest["source_sdk_bytes"] == CP32_BYTES,
                "CP37 CP32 provenance mismatch")
        require(manifest["property_reference_count"] == CP37_COUNTS["sdk_property_ref"],
                "CP37 property reference manifest count mismatch")
        counts = {
            "sdk_type": db.execute("SELECT COUNT(*) FROM sdk_type").fetchone()[0],
            "sdk_field": db.execute("SELECT COUNT(*) FROM sdk_field").fetchone()[0],
            "sdk_property_ref": db.execute("SELECT COUNT(*) FROM sdk_property_ref").fetchone()[0],
        }
    else:
        require(manifest["schema_version"] == expected_schema,
                f"{label} schema mismatch: {manifest['schema_version']}")
        require(manifest["cp32_sha256"] == CP32_SHA256
                and manifest["cp37_sha256"] == CP37_SIDE_CAR_SHA256,
                "CP38 source sidecar provenance mismatch")
        require(manifest["nested_field_count"] == CP38_COUNTS["sdk_nested_ffield"]
                and manifest["nested_relation_count"] == CP38_COUNTS["sdk_nested_ffield_relation"],
                "CP38 nested row manifest count mismatch")
        counts = {
            "sdk_nested_ffield": db.execute("SELECT COUNT(*) FROM sdk_nested_ffield").fetchone()[0],
            "sdk_nested_ffield_relation": db.execute("SELECT COUNT(*) FROM sdk_nested_ffield_relation").fetchone()[0],
        }
    require(counts == expected_counts, f"{label} table counts mismatch: {counts!r}")
    return dict(manifest), counts


def field_end(offset, element_size):
    offset = parse_int(offset, "Offset_Internal", True)
    element_size = parse_int(element_size, "ElementSize", True)
    if offset is None or element_size is None:
        return None
    require(offset >= 0, f"negative Offset_Internal candidate: {offset}")
    require(element_size > 0, f"nonpositive ElementSize candidate: {element_size}")
    return offset + element_size


def owner_status(max_end, properties_size):
    if properties_size is None:
        return "NO_SIZE"
    return "PASS" if properties_size >= max_end else "FAIL"


def percentile(values, fraction):
    if not values:
        return None
    ordered = sorted(values)
    index = round((len(ordered) - 1) * fraction)
    return ordered[index]


def parse_json_dict(value, label):
    try:
        result = json.loads(value)
    except Exception as exc:
        raise RuntimeError(f"{label} JSON invalid: {exc}") from exc
    require(isinstance(result, dict), f"{label} JSON is not an object")
    return result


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
    return {
        "head_count": 1,
        "visited": len(seen),
        "terminates_null": True,
        "cycle": False,
    }


def run_self_test():
    tests = 0

    require(parse_int(7) == 7, "int parse")
    tests += 1
    require(parse_int("0x10") == 16, "hex parse")
    tests += 1
    require(parse_int("0012") == 12, "decimal parse")
    tests += 1
    require(parse_int(None, allow_null=True) is None, "nullable parse")
    tests += 1
    try:
        parse_int(True)
        raise RuntimeError("boolean accepted")
    except RuntimeError as exc:
        require("boolean" in str(exc), "boolean rejection")
    tests += 1
    require(field_end(0, 8) == 8, "field end")
    tests += 1
    require(field_end(12, 4) == 16, "field end nonzero")
    tests += 1
    require(field_end(None, 4) is None, "missing offset")
    tests += 1
    require(field_end(4, None) is None, "missing element size")
    tests += 1
    try:
        field_end(-1, 4)
        raise RuntimeError("negative offset accepted")
    except RuntimeError as exc:
        require("negative Offset_Internal" in str(exc), "negative offset rejection")
    tests += 1
    require(owner_status(96, None) == "NO_SIZE", "no-size owner")
    tests += 1
    require(owner_status(96, 96) == "PASS", "bound equality")
    tests += 1
    require(owner_status(95, 96) == "PASS", "bound inside")
    tests += 1
    require(owner_status(97, 96) == "FAIL", "bound overflow")
    tests += 1
    require(percentile([1, 2, 3, 4, 5], 0.5) == 3, "median")
    tests += 1
    require(percentile([], 0.95) is None, "empty percentile")
    tests += 1
    meta = parse_json_dict('{"object_path":"/Script/UnLua/PropertyCollector"}', "test")
    require(meta["object_path"] == "/Script/UnLua/PropertyCollector", "metadata parse")
    tests += 1
    fields = [
        {"address": "A", "next_field_ref": "B"},
        {"address": "B", "next_field_ref": "C"},
        {"address": "C", "next_field_ref": None},
    ]
    chain = next_chain_audit(fields)
    require(chain == {"head_count": 1, "visited": 3, "terminates_null": True, "cycle": False},
            "valid Next chain")
    tests += 1
    cycle = next_chain_audit([
        {"address": "A", "next_field_ref": "B"},
        {"address": "B", "next_field_ref": "A"},
    ])
    require(cycle["cycle"], "Next cycle")
    tests += 1
    fork = next_chain_audit([
        {"address": "A", "next_field_ref": None},
        {"address": "B", "next_field_ref": None},
    ])
    require(fork["head_count"] == 2, "multiple Next heads")
    tests += 1
    classes = collections.Counter(["StructProperty", "StructProperty", "BoolProperty"])
    require(dict(classes) == {"BoolProperty": 1, "StructProperty": 2}, "class histogram")
    tests += 1

    print("CP64_SELF_TEST=PASS")
    print(f"CP64_SELF_TEST_CASES={tests}")
    print("CP64_SELF_TEST_NEGATIVE_CASES=2")
    return 0


def load_cp37(db):
    type_rows = db.execute(
        "SELECT address,name,object_class,source_category,super_struct_ref,"
        "properties_size_candidate,source_metadata_json FROM sdk_type ORDER BY address"
    ).fetchall()
    type_by_address = {}
    for row in type_rows:
        meta = parse_json_dict(row["source_metadata_json"], f"sdk_type {row['address']}")
        props_size = parse_int(row["properties_size_candidate"], "PropertiesSize", True)
        type_by_address[row["address"]] = {
            "address": row["address"],
            "name": row["name"],
            "object_class": row["object_class"],
            "source_category": row["source_category"],
            "super_struct_ref": row["super_struct_ref"],
            "properties_size": props_size,
            "metadata": meta,
        }

    field_rows = db.execute(
        "SELECT address,field_name,field_class,owner_type_ref,next_field_ref,"
        "element_size_candidate,offset_internal_candidate,source_metadata_json "
        "FROM sdk_field ORDER BY address"
    ).fetchall()
    fields = []
    fields_by_owner = collections.defaultdict(list)
    for row in field_rows:
        meta = parse_json_dict(row["source_metadata_json"], f"sdk_field {row['address']}")
        offset = parse_int(row["offset_internal_candidate"], "Offset_Internal candidate", True)
        element_size = parse_int(row["element_size_candidate"], "ElementSize candidate", True)
        record = {
            "address": row["address"],
            "field_name": row["field_name"],
            "field_class": row["field_class"],
            "owner_type_ref": row["owner_type_ref"],
            "next_field_ref": row["next_field_ref"],
            "offset": offset,
            "element_size": element_size,
            "metadata": meta,
        }
        fields.append(record)
        fields_by_owner[row["owner_type_ref"]].append(record)
    return type_rows, type_by_address, fields, fields_by_owner


def audit_property_collector(type_by_address, fields_by_owner):
    owner = type_by_address.get(PROPERTY_COLLECTOR)
    require(owner is not None, "PropertyCollector sdk_type row missing")
    fields = fields_by_owner.get(PROPERTY_COLLECTOR, [])
    metadata = owner["metadata"]
    class_counts = collections.Counter(row["field_class"] for row in fields)
    ends = [field_end(row["offset"], row["element_size"]) for row in fields]
    ends = [value for value in ends if value is not None]
    chain = next_chain_audit(fields)
    refs = {}
    return {
        "address": PROPERTY_COLLECTOR,
        "name": owner["name"],
        "object_class": owner["object_class"],
        "source_category": owner["source_category"],
        "super_struct_ref": owner["super_struct_ref"],
        "object_path": metadata.get("object_path"),
        "properties_size_candidate": owner["properties_size"],
        "field_count": len(fields),
        "field_class_counts": dict(sorted(class_counts.items())),
        "all_names_none": all(row["field_name"] in (None, "None") for row in fields),
        "all_offset_internal_zero": all(row["offset"] == 0 for row in fields),
        "all_element_sizes_positive": all(row["element_size"] is not None and row["element_size"] > 0 for row in fields),
        "max_candidate_field_end": max(ends) if ends else None,
        "next_chain": chain,
    }


def read_cp56_reference(path):
    raw = Path(path).read_bytes()
    require(len(raw) == CP56_REPORT_BYTES, f"CP56 report bytes mismatch: {len(raw)}")
    digest = hashlib.sha256(raw).hexdigest()
    require(digest == CP56_REPORT_SHA256, f"CP56 report SHA-256 mismatch: {digest}")
    blob = git_blob_sha(raw)
    require(blob == CP56_REPORT_GIT_BLOB, f"CP56 report Git blob mismatch: {blob}")
    text = raw.decode("utf-8", "strict")
    require("CP56_STATUS=PROPERTYCOLLECTOR_AND_STRUCT_ALIGNMENT_RECONCILED" in text,
            "CP56 reference report is not complete")
    require("PROPERTYCOLLECTOR_STRUCTURAL_INTERPRETATION=UPSTREAM_UNLUA_PATTERN_MATCHES_EMPTY_NOEXPORT_USCRIPTSTRUCT_USED_AS_SYNTHETIC_FPROPERTY_OWNER" in text,
            "CP56 PropertyCollector interpretation marker missing")
    row_line = next((line for line in text.splitlines()
                     if line.startswith("PROPERTYCOLLECTOR_ROW_JSON=")), None)
    require(row_line is not None, "CP56 PropertyCollector row missing")
    return json.loads(row_line.split("=", 1)[1]), {
        "bytes": len(raw), "sha256": digest, "git_blob": blob,
        "commit": CP56_REPORT_COMMIT,
    }


def verify_upstream_header(path):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    require(len(lines) > 883, "UnrealType.h is shorter than pinned source windows")
    require(lines[221].strip() == "int32\t\tOffset_Internal;", "Offset_Internal declaration changed")
    require("Offset_Internal + static_cast<size_t>(GetElementSize()) * ArrayIndex" in lines[758],
            "ContainerPtrToValuePtr Offset_Internal use changed")
    require("Offset_Internal + GetSize() <= ContainerSize" in lines[876],
            "IsInContainer size-bound contract changed")
    require("Offset_Internal + GetSize() <= (ContainerClass ? ContainerClass->GetPropertiesSize() : MAX_int32)" in lines[881],
            "IsInContainer UStruct overload changed")
    return {
        "line_222": lines[221].strip(),
        "line_759": lines[758].strip(),
        "line_877": lines[876].strip(),
        "line_882": lines[881].strip(),
    }


def run_audit(args):
    global RUN_TAG, REPORT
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
        manifest37, counts37 = read_manifest(db37, CP37_SCHEMA, CP37_COUNTS, "CP37")
        manifest38, counts38 = read_manifest(db38, CP38_SCHEMA, CP38_COUNTS, "CP38")
        cp56_row, cp56_identity = read_cp56_reference(args.cp56_report)
        upstream = verify_upstream_header(args.unreal_type_header)

        type_rows, type_by_address, fields, fields_by_owner = load_cp37(db37)
        require(len(type_rows) == CP37_COUNTS["sdk_type"], "Loaded sdk_type population mismatch")
        require(len(fields) == CP37_COUNTS["sdk_field"], "Loaded sdk_field population mismatch")
        owner_records = []
        unresolved_owner_refs = []
        invalid_field_values = []
        known_size_field_rows = 0
        known_size_field_in_bounds = 0
        no_size_field_rows = 0
        max_end_equal_size = 0
        max_end_less_size = 0
        bound_profile = collections.Counter()
        profile_by_category = collections.defaultdict(collections.Counter)
        profile_by_object_class = collections.defaultdict(collections.Counter)
        no_size_category_groups = collections.Counter()
        no_size_class_groups = collections.Counter()
        no_size_category_fields = collections.Counter()
        no_size_class_fields = collections.Counter()
        no_size_examples = []
        no_size_end_values = []
        all_offset_values = []
        all_element_sizes = []
        offset_missing = offset_negative = 0
        element_missing = element_nonpositive = 0
        end_overflow = 0
        metadata_key_counts = collections.Counter()
        parm_related_metadata_keys = collections.Counter()
        known_owner_field_rows = 0
        fail_owner_rows = []

        for row in fields:
            offset = row["offset"]
            size = row["element_size"]
            if offset is None:
                offset_missing += 1
            else:
                all_offset_values.append(offset)
                if offset < 0:
                    offset_negative += 1
            if size is None:
                element_missing += 1
            else:
                all_element_sizes.append(size)
                if size <= 0:
                    element_nonpositive += 1
            if offset is not None and size is not None:
                if offset < 0 or size <= 0:
                    invalid_field_values.append({
                        "field": row["address"], "offset": offset, "element_size": size,
                    })
                elif offset + size > 0x7FFFFFFF:
                    end_overflow += 1

        for owner_ref, owner_fields in fields_by_owner.items():
            owner = type_by_address.get(owner_ref)
            if owner is None:
                unresolved_owner_refs.append(owner_ref)
                continue
            end_rows = []
            missing_bounds = 0
            for field in owner_fields:
                if field["offset"] is None or field["element_size"] is None:
                    missing_bounds += 1
                    continue
                if field["offset"] < 0 or field["element_size"] <= 0:
                    continue
                end_rows.append((field["offset"] + field["element_size"], field))
            max_end = max((item[0] for item in end_rows), default=None)
            if owner["properties_size"] is None:
                status = "NO_SIZE"
                no_size_field_rows += len(owner_fields)
                no_size_category_groups[owner["source_category"]] += 1
                no_size_class_groups[owner["object_class"]] += 1
                no_size_category_fields[owner["source_category"]] += len(owner_fields)
                no_size_class_fields[owner["object_class"]] += len(owner_fields)
                if max_end is not None:
                    no_size_end_values.append(max_end)
                meta = owner["metadata"]
                for key in meta:
                    metadata_key_counts[key] += 1
                    if any(token in key.lower() for token in ("parm", "size", "offset", "return")):
                        parm_related_metadata_keys[key] += 1
                if len(no_size_examples) < 40:
                    no_size_examples.append({
                        "owner": owner_ref,
                        "name": owner["name"],
                        "source_category": owner["source_category"],
                        "object_class": owner["object_class"],
                        "field_count": len(owner_fields),
                        "max_candidate_end": max_end,
                        "missing_bounds_fields": missing_bounds,
                    })
            else:
                known_owner_field_rows += len(owner_fields)
                known_size_field_rows += len(owner_fields)
                status = "INCOMPLETE" if max_end is None else owner_status(
                    max_end, owner["properties_size"]
                )
                if status == "PASS":
                    known_size_field_in_bounds += len(owner_fields)
                    if max_end == owner["properties_size"]:
                        max_end_equal_size += 1
                    else:
                        max_end_less_size += 1
                elif status == "FAIL":
                    fail_owner_rows.append({
                        "owner": owner_ref,
                        "name": owner["name"],
                        "source_category": owner["source_category"],
                        "object_class": owner["object_class"],
                        "properties_size": owner["properties_size"],
                        "max_candidate_end": max_end,
                        "field_count": len(owner_fields),
                    })
            bound_profile[status] += 1
            profile_by_category[owner["source_category"]][status] += 1
            profile_by_object_class[owner["object_class"]][status] += 1
            owner_records.append({
                "owner": owner_ref,
                "name": owner["name"],
                "source_category": owner["source_category"],
                "object_class": owner["object_class"],
                "properties_size": owner["properties_size"],
                "field_count": len(owner_fields),
                "max_candidate_end": max_end,
                "status": status,
            })

        require(not unresolved_owner_refs, f"Unresolved owner refs: {len(unresolved_owner_refs)}")
        require(dict(bound_profile) == EXPECTED_OWNER_PROFILE,
                f"Owner bound profile mismatch: {dict(bound_profile)!r}")
        require(offset_missing == 0 and offset_negative == 0,
                f"Offset_Internal candidate coverage invalid: missing={offset_missing}, negative={offset_negative}")
        require(element_missing == 0 and element_nonpositive == 0,
                f"ElementSize candidate coverage invalid: missing={element_missing}, nonpositive={element_nonpositive}")
        require(end_overflow == 0, f"Offset+ElementSize int32 overflow rows: {end_overflow}")
        require(len(invalid_field_values) == 0, "Invalid offset/size rows remain")

        no_size_all_ufunction = (
            len(no_size_category_groups) == 1
            and no_size_category_groups.get("UFUNCTION", 0) == EXPECTED_OWNER_PROFILE["NO_SIZE"]
        )
        no_size_classes = sorted(no_size_class_groups)
        no_size_candidate_key_names = dict(sorted(parm_related_metadata_keys.items()))
        pc = audit_property_collector(type_by_address, fields_by_owner)
        pc_checks = {
            "identity": (
                pc["name"] == "PropertyCollector"
                and pc["object_class"] == "ScriptStruct"
                and pc["source_category"] == "USCRIPTSTRUCT"
                and pc["super_struct_ref"] is None
                and pc["object_path"] == "/Script/UnLua/PropertyCollector"
            ),
            "properties_size_one": pc["properties_size_candidate"] == 1,
            "field_count_30": pc["field_count"] == 30,
            "class_histogram": pc["field_class_counts"] == EXPECTED_PC_CLASSES,
            "all_names_none": pc["all_names_none"],
            "all_offset_zero": pc["all_offset_internal_zero"],
            "max_end_96": pc["max_candidate_field_end"] == 96,
            "chain": (
                pc["next_chain"]["head_count"] == 1
                and pc["next_chain"]["visited"] == 30
                and pc["next_chain"]["terminates_null"]
                and not pc["next_chain"]["cycle"]
            ),
        }
        require(all(pc_checks.values()), f"PropertyCollector fingerprint mismatch: {pc_checks!r}")
        require(len(fail_owner_rows) == 1 and fail_owner_rows[0]["owner"] == PROPERTY_COLLECTOR,
                f"Unexpected size-bound failure owners: {fail_owner_rows!r}")

        cp56_checks = {
            "address": cp56_row.get("address") == PROPERTY_COLLECTOR,
            "field_count": cp56_row.get("field_count") == 30,
            "size": cp56_row.get("properties_size_candidate") == 1,
            "all_offset_zero": cp56_row.get("all_offset_internal_zero") is True,
            "class_histogram": cp56_row.get("field_class_counts") == EXPECTED_PC_CLASSES,
            "reference_counts": cp56_row.get("typed_reference_counts") == EXPECTED_PC_REFS,
            "synthetic_fingerprint": cp56_row.get("matches_upstream_empty_uscriptstruct_fingerprint") is True,
            "path": cp56_row.get("object_path") == "/Script/UnLua/PropertyCollector",
        }
        require(all(cp56_checks.values()), f"CP56 reference fingerprint mismatch: {cp56_checks!r}")

        end_sorted = sorted(no_size_end_values)
        no_size_owner_samples = sorted(
            no_size_examples, key=lambda x: (x["source_category"], x["name"], x["owner"])
        )[:40]
        offset_hist = collections.Counter(all_offset_values)
        element_hist = collections.Counter(all_element_sizes)
        REPORT = [
            "SILVER PALACE FPROPERTY OFFSET_INTERNAL OWNER-BOUNDS AUDIT — CP64",
            f"CP64_TAG={RUN_TAG}",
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
            f"CP37_MANIFEST_SCHEMA={manifest37['schema_version']}",
            f"CP37_COUNTS={counts37!r}",
            f"CP38_BYTES={cp38_path.stat().st_size}",
            f"CP38_SHA256={cp38_hash}",
            f"CP38_MANIFEST_SCHEMA={manifest38['schema_version']}",
            f"CP38_COUNTS={counts38!r}",
            f"CANONICAL_FIELDS={len(fields)}",
            "",
            "PINNED_SOURCE_CONTRACT",
            f"UNREAL_UPSTREAM_COMMIT={UNREAL_COMMIT}",
            f"UNREAL_TYPE_HEADER_BLOB={UNREAL_TYPE_HEADER_BLOB}",
            f"UNREAL_OFFSET_INTERNAL_DECLARATION={upstream['line_222']}",
            f"UNREAL_CONTAINER_VALUE_ADDRESSING={upstream['line_759']}",
            f"UNREAL_IS_IN_CONTAINER={upstream['line_877']}",
            f"UNREAL_IS_IN_USSTRUCT_CONTAINER={upstream['line_882']}",
            "SOURCE_LIMIT=The pinned upstream contract establishes how Offset_Internal is used; it does not prove the target game fork has identical member layout or that captured +0x44 is that member.",
            "",
            "CANONICAL_FIELD_VALUE_COVERAGE",
            f"OFFSET_INTERNAL_MISSING={offset_missing}",
            f"OFFSET_INTERNAL_NEGATIVE={offset_negative}",
            f"OFFSET_INTERNAL_NONNEGATIVE={len(all_offset_values) - offset_negative}",
            f"ELEMENT_SIZE_MISSING={element_missing}",
            f"ELEMENT_SIZE_NONPOSITIVE={element_nonpositive}",
            f"ELEMENT_SIZE_POSITIVE={len(all_element_sizes) - element_nonpositive}",
            f"OFFSET_PLUS_SIZE_INT32_OVERFLOW={end_overflow}",
            f"OFFSET_VALUE_HISTOGRAM_PREFIX={dict(sorted(offset_hist.items())[:32])!r}",
            f"ELEMENT_SIZE_VALUE_HISTOGRAM_PREFIX={dict(sorted(element_hist.items())[:32])!r}",
            "",
            "OWNER_BOUNDS",
            f"OWNER_BOUND_PROFILE={dict(sorted(bound_profile.items()))!r}",
            f"EXPECTED_CP58_OWNER_BOUND_PROFILE={EXPECTED_OWNER_PROFILE!r}",
            f"KNOWN_SIZE_OWNER_GROUPS={bound_profile['PASS'] + bound_profile['FAIL']}",
            f"KNOWN_SIZE_OWNER_FIELD_ROWS={known_size_field_rows}",
            f"KNOWN_SIZE_FIELD_ROWS_IN_BOUNDS={known_size_field_in_bounds}",
            f"PASS_OWNER_MAX_END_EQUALS_PROPERTIES_SIZE={max_end_equal_size}",
            f"PASS_OWNER_MAX_END_BELOW_PROPERTIES_SIZE={max_end_less_size}",
            f"OWNER_BOUND_PROFILE_BY_SOURCE_CATEGORY={dict((k, dict(v)) for k,v in sorted(profile_by_category.items()))!r}",
            f"OWNER_BOUND_PROFILE_BY_OBJECT_CLASS={dict((k, dict(v)) for k,v in sorted(profile_by_object_class.items()))!r}",
            f"OWNER_BOUND_FAILURE_ROWS={json.dumps(fail_owner_rows, ensure_ascii=False, sort_keys=True)}",
            "",
            "NO_SIZE_OWNER_CLASSIFICATION",
            f"NO_SIZE_OWNER_GROUPS={bound_profile['NO_SIZE']}",
            f"NO_SIZE_OWNER_FIELD_ROWS={no_size_field_rows}",
            f"NO_SIZE_OWNER_SOURCE_CATEGORIES={dict(sorted(no_size_category_groups.items()))!r}",
            f"NO_SIZE_OWNER_OBJECT_CLASSES={dict(sorted(no_size_class_groups.items()))!r}",
            f"NO_SIZE_OWNER_FIELD_ROWS_BY_SOURCE_CATEGORY={dict(sorted(no_size_category_fields.items()))!r}",
            f"NO_SIZE_OWNER_FIELD_ROWS_BY_OBJECT_CLASS={dict(sorted(no_size_class_fields.items()))!r}",
            f"NO_SIZE_OWNER_ALL_UFUNCTION={no_size_all_ufunction}",
            f"NO_SIZE_OWNER_METADATA_KEY_FREQUENCIES={dict(metadata_key_counts.most_common(24))!r}",
            f"NO_SIZE_OWNER_SIZE_OR_PARAMETER_METADATA_KEYS={no_size_candidate_key_names!r}",
            f"NO_SIZE_OWNER_MAX_END_PERCENTILES={{'p50': {percentile(end_sorted,0.50)!r}, 'p90': {percentile(end_sorted,0.90)!r}, 'p99': {percentile(end_sorted,0.99)!r}, 'max': {max(end_sorted) if end_sorted else None!r}}}",
            f"NO_SIZE_OWNER_SAMPLES={json.dumps(no_size_owner_samples, ensure_ascii=False, sort_keys=True)}",
            "NO_SIZE_INTERPRETATION=CP37 populates properties_size_candidate only for UCLASS and USCRIPTSTRUCT rows. UFUNCTION owners need their distinct parameter-block extent; CP64 deliberately does not infer or import ParmsSize and does not start the UFunction roadmap item.",
            "",
            "PROPERTYCOLLECTOR_SYNTHETIC_OWNER_RECHECK",
            f"CP56_REPORT_COMMIT={CP56_REPORT_COMMIT}",
            f"CP56_REPORT_BYTES={cp56_identity['bytes']}",
            f"CP56_REPORT_SHA256={cp56_identity['sha256']}",
            f"CP56_REPORT_GIT_BLOB={cp56_identity['git_blob']}",
            f"PROPERTYCOLLECTOR_ROW={json.dumps(pc, ensure_ascii=False, sort_keys=True)}",
            f"PROPERTYCOLLECTOR_CHECKS={pc_checks!r}",
            "PROPERTYCOLLECTOR_INTERPRETATION=The exact empty USCRIPTSTRUCT/noexport synthetic-owner fingerprint remains the single PropertiesSize bound exception. CP56 matches an upstream UnLua implementation pattern, but the exact shipped plugin commit is unverified. These 30 fields are not treated as ordinary storage members.",
            "",
            "OFFSET_INTERNAL_CANDIDATE_INTERPRETATION",
            "KNOWN_SIZED_OWNER_BOUNDS=The candidate +0x44 plus ElementSize fits PropertiesSize for all 12,845 sized owners; source-category breakdown is reported above.",
            "SYNTHETIC_EXCEPTION=One PropertyCollector owner is excluded from ordinary storage bounds by the independently rechecked CP56 fingerprint.",
            f"NO_SIZE_OWNER_BOUNDS=NOT_TESTED; {bound_profile['NO_SIZE']} owner groups are classified by source category and object class above. CP37's PropertiesSize field is not a valid extent for these rows.",
            "SEMANTIC_STATUS=SUPPORTED_BY_USTRUCT_BOUNDS_NOT_PROMOTED",
            "PROMOTION_BLOCKER=Captured +0x44 has not yet been independently reconciled against an authoritative target-build member offset and the separate UFunction parameter-block extent.",
            "",
            "INTERPRETATION_BOUNDARY",
            "The audit validates owner-context consistency and classifies non-applicable PropertiesSize groups; it does not infer another member name for any slot.",
            "A no-size UFUNCTION owner is not a size-bound failure. It requires a separate ParmsSize control, which is intentionally out of scope here.",
            "No CP37/CP38 data was modified. No core, live process, IDA database or game memory was accessed.",
            "FPropertyLayoutValidated=NO",
            "UFUNCTION_STAGE_STARTED=NO",
            f"CP64_FAILURE_ROWS=0",
            "CP64_CONSISTENCY_STATUS=PASS",
            "CP64_STATUS=OFFSET_INTERNAL_OWNER_CONTEXT_AUDIT_COMPLETE",
        ]
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text("\n".join(REPORT) + "\n", encoding="utf-8")
        print("CP64_CONSISTENCY_STATUS=PASS")
        print("CP64_FAILURE_ROWS=0")
        print(f"CP64_OWNER_BOUND_PROFILE={dict(sorted(bound_profile.items()))!r}")
        print(f"CP64_NO_SIZE_OWNER_SOURCE_CATEGORIES={dict(sorted(no_size_category_groups.items()))!r}")
        print(f"CP64_NO_SIZE_OWNER_ALL_UFUNCTION={no_size_all_ufunction}")
        print(f"CP64_PROPERTYCOLLECTOR_CHECKS_PASS={all(pc_checks.values())}")
        print("CP64_OFFSET_INTERNAL_STATUS=SUPPORTED_NOT_PROMOTED")
        print("CP64_STATUS=OFFSET_INTERNAL_OWNER_CONTEXT_AUDIT_COMPLETE")
        return 0
    finally:
        db37.close()
        db38.close()


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "self-test":
        return run_self_test()
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    audit = sub.add_parser("audit")
    audit.add_argument("--report", required=True)
    audit.add_argument("--tag", required=True)
    audit.add_argument("--cp37-db", default=str(Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"))
    audit.add_argument("--cp38-db", default=str(Path.home() / "SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite"))
    audit.add_argument("--cp56-report", required=True)
    audit.add_argument("--unreal-type-header", required=True)
    args = parser.parse_args()
    if args.command == "audit":
        try:
            return run_audit(args)
        except Exception as exc:
            print(f"CP64_AUDIT_ERROR={type(exc).__name__}: {exc}")
            for line in traceback.format_exc().rstrip().splitlines():
                print(line)
            return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
