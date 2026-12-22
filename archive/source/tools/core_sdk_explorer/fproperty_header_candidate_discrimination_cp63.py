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
EXPECTED_CPF_NET_ROWS = 270
RUN_TAG = "UNSET"
REPORT = []


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def parse_int(value, label="integer", allow_null=False):
    if value is None:
        if allow_null:
            return None
        raise RuntimeError(f"{label}: null value")
    if isinstance(value, bool):
        raise RuntimeError(f"{label}: boolean is not an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        text = value.strip()
        require(bool(text), f"{label}: empty value")
        try:
            return int(text, 0)
        except ValueError:
            try:
                return int(text, 10)
            except ValueError:
                if re.fullmatch(r"[0-9A-Fa-f]+", text):
                    return int(text, 16)
                raise RuntimeError(f"{label}: invalid integer {value!r}")
    raise RuntimeError(f"{label}: unsupported type {type(value).__name__}")


def parse_u64(value, label="uint64"):
    parsed = parse_int(value, label)
    require(0 <= parsed <= 0xFFFFFFFFFFFFFFFF,
            f"{label}: outside uint64 range: {value!r}")
    return parsed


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
            f"{label}: SQLite query_only is not enabled")
    integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
    require(integrity == "ok", f"{label}: integrity_check failed: {integrity}")
    return db


def verify_input(path, expected_bytes, expected_sha, label):
    path = Path(path).expanduser()
    require(path.is_file(), f"{label} missing: {path}")
    require(path.stat().st_size == expected_bytes,
            f"{label} byte-size mismatch: {path.stat().st_size}")
    actual = sha256_file(path)
    require(actual == expected_sha, f"{label} SHA-256 mismatch: {actual}")
    return actual


def parse_flag_text(text, require_full=True):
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
        require(name not in name_to_value, f"Duplicate flag name: {name}")
        name_to_value[name] = value
        if value == 0:
            require(name == "CPF_None", f"Unexpected zero flag alias: {name}")
            continue
        require(value & (value - 1) == 0, f"Flag is not one-hot: {name}=0x{value:X}")
        bit = value.bit_length() - 1
        require(bit not in bit_to_name, f"Duplicate flag bit {bit}")
        bit_to_name[bit] = name
    require(name_to_value.get("CPF_None") == 0, "CPF_None=0 missing")
    if require_full:
        require(line_count >= 45, f"Unexpected EPropertyFlags entry count: {line_count}")
    return bit_to_name, name_to_value


def metadata_values(metadata):
    values = metadata.get("candidate_scalar_values")
    return values if isinstance(values, dict) else {}


def candidate_int(metadata, keys, fallback, label, allow_null=False):
    values = metadata_values(metadata)
    for key in keys:
        if key in values and values[key] is not None:
            return parse_int(values[key], f"{label} metadata {key}")
    return parse_int(fallback, label, allow_null=allow_null)


def validate_manifests(db37, db38):
    m37 = db37.execute(
        "SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count "
        "FROM sdk_manifest WHERE singleton=1"
    ).fetchone()
    require(m37 is not None, "CP37 manifest row missing")
    require(m37["schema_version"] == CP37_SCHEMA, "CP37 schema mismatch")
    require(m37["source_sdk_sha256"] == CP32_SHA256, "CP37 CP32 provenance mismatch")
    require(m37["source_sdk_bytes"] == CP32_BYTES, "CP37 CP32 byte count mismatch")
    require(m37["property_reference_count"] == EXPECTED_PROPERTY_REFS,
            "CP37 reference count in manifest mismatch")
    counts37 = {
        "sdk_type": db37.execute("SELECT COUNT(*) FROM sdk_type").fetchone()[0],
        "sdk_field": db37.execute("SELECT COUNT(*) FROM sdk_field").fetchone()[0],
        "sdk_property_ref": db37.execute("SELECT COUNT(*) FROM sdk_property_ref").fetchone()[0],
    }
    require(counts37 == {
        "sdk_type": EXPECTED_TYPES,
        "sdk_field": EXPECTED_CANONICAL_FIELDS,
        "sdk_property_ref": EXPECTED_PROPERTY_REFS,
    }, f"CP37 table counts mismatch: {counts37!r}")

    m38 = db38.execute(
        "SELECT schema_version,cp32_sha256,cp37_sha256,nested_field_count,nested_relation_count "
        "FROM sdk_nested_manifest WHERE singleton=1"
    ).fetchone()
    require(m38 is not None, "CP38 manifest row missing")
    require(m38["schema_version"] == CP38_SCHEMA, "CP38 schema mismatch")
    require(m38["cp32_sha256"] == CP32_SHA256, "CP38 CP32 provenance mismatch")
    require(m38["cp37_sha256"] == CP37_SIDE_CAR_SHA256,
            "CP38 CP37 sidecar provenance mismatch")
    require(m38["nested_field_count"] == EXPECTED_NESTED_FIELDS,
            "CP38 nested field manifest count mismatch")
    require(m38["nested_relation_count"] == EXPECTED_NESTED_RELATIONS,
            "CP38 nested relation manifest count mismatch")
    counts38 = {
        "sdk_nested_ffield": db38.execute(
            "SELECT COUNT(*) FROM sdk_nested_ffield").fetchone()[0],
        "sdk_nested_ffield_relation": db38.execute(
            "SELECT COUNT(*) FROM sdk_nested_ffield_relation").fetchone()[0],
    }
    require(counts38 == {
        "sdk_nested_ffield": EXPECTED_NESTED_FIELDS,
        "sdk_nested_ffield_relation": EXPECTED_NESTED_RELATIONS,
    }, f"CP38 table counts mismatch: {counts38!r}")
    return counts37, counts38


def analyze_array_dim_candidates(values):
    require(bool(values), "ArrayDim candidate population is empty")
    zero_count = sum(value == 0 for value in values)
    positive_count = sum(value > 0 for value in values)
    negative_count = sum(value < 0 for value in values)
    nonpositive_count = zero_count + negative_count
    return {
        "total": len(values),
        "zero": zero_count,
        "positive": positive_count,
        "negative": negative_count,
        "nonpositive": nonpositive_count,
        "candidate_status": (
            "FALSIFIED_AS_ARRAYDIM" if nonpositive_count else "NOT_DISPROVEN_BY_POSITIVE_PROFILE"
        ),
    }


def analyze_repindex_groups(groups):
    multi_groups = []
    collision_count = 0
    duplicate_groups = 0
    out_of_uint16 = 0
    owner_histogram = collections.Counter()
    for owner, records in groups.items():
        owner_histogram[len(records)] += 1
        out_of_uint16 += sum(not 0 <= record["plus40"] <= 0xFFFF for record in records)
        if len(records) < 2:
            continue
        indexes = [record["plus40"] for record in records]
        collisions = len(indexes) - len(set(indexes))
        collision_count += collisions
        if collisions:
            duplicate_groups += 1
            multi_groups.append({
                "owner": owner,
                "owner_name": records[0]["owner_name"],
                "source_category": records[0]["owner_source_category"],
                "property_count": len(records),
                "candidate_rep_indexes": indexes,
                "field_names": [record["field_name"] for record in records[:12]],
                "field_classes": [record["field_class"] for record in records[:12]],
                "collision_count": collisions,
            })
    return {
        "owner_group_histogram": dict(sorted(owner_histogram.items())),
        "owner_groups": len(groups),
        "multi_property_owner_groups": sum(count for size, count in owner_histogram.items() if size >= 2),
        "duplicate_index_owner_groups": duplicate_groups,
        "duplicate_index_collisions": collision_count,
        "out_of_uint16_rows": out_of_uint16,
        "collision_samples": multi_groups[:30],
    }


def load_field_rows(db37, db38, cpf_net):
    rows = []
    seen = set()
    mismatch_count = 0
    canonical = db37.execute(
        "SELECT address,field_name,field_class,owner_type_ref,flags_38_raw_candidate,"
        "value_34_raw,value_40_raw,element_size_candidate,offset_internal_candidate,"
        "source_metadata_json FROM sdk_field ORDER BY address"
    ).fetchall()
    for raw in canonical:
        address = str(raw["address"])
        require(address not in seen, f"Duplicate canonical FField address: {address}")
        seen.add(address)
        metadata = json.loads(raw["source_metadata_json"])
        flags_column = parse_u64(raw["flags_38_raw_candidate"], f"CP37 {address} flags column")
        flags = parse_u64(candidate_int(
            metadata, ["+0x38_u64", "+0x38_u64_raw"], flags_column,
            f"CP37 {address} +0x38"
        ), f"CP37 {address} +0x38")
        if flags != flags_column:
            mismatch_count += 1
        plus34 = candidate_int(
            metadata, ["+0x34_i32", "+0x34_u32"], raw["value_34_raw"],
            f"CP37 {address} +0x34"
        )
        plus40 = candidate_int(
            metadata, ["+0x40_u32"], raw["value_40_raw"],
            f"CP37 {address} +0x40"
        )
        rows.append({
            "address": address,
            "kind": "CANONICAL",
            "field_name": raw["field_name"],
            "field_class": raw["field_class"],
            "flags": flags,
            "plus34": plus34,
            "plus40": plus40,
            "owner_type_ref": None if raw["owner_type_ref"] is None else str(raw["owner_type_ref"]),
            "element_size": parse_int(raw["element_size_candidate"], "CP37 ElementSize", True),
            "offset44": parse_int(raw["offset_internal_candidate"], "CP37 +0x44", True),
        })

    nested = db38.execute(
        "SELECT address,field_name,field_class,owner_parent_field_ref,owner_tag,source_metadata_json "
        "FROM sdk_nested_ffield ORDER BY address"
    ).fetchall()
    for raw in nested:
        address = str(raw["address"])
        require(address not in seen, f"Canonical/nested FField address collision: {address}")
        seen.add(address)
        metadata = json.loads(raw["source_metadata_json"])
        flags = candidate_int(
            metadata, ["+0x38_u64_raw", "+0x38_u64"], None,
            f"CP38 {address} +0x38"
        )
        plus34 = candidate_int(
            metadata, ["+0x34_i32", "+0x34_u32"], None,
            f"CP38 {address} +0x34"
        )
        plus40 = candidate_int(
            metadata, ["+0x40_u32"], None,
            f"CP38 {address} +0x40"
        )
        plus30 = candidate_int(
            metadata, ["+0x30_i32", "+0x30_u32"], None,
            f"CP38 {address} +0x30"
        )
        rows.append({
            "address": address,
            "kind": "NESTED",
            "field_name": raw["field_name"],
            "field_class": raw["field_class"],
            "flags": parse_u64(flags, f"CP38 {address} +0x38"),
            "plus34": plus34,
            "plus40": plus40,
            "owner_type_ref": None,
            "owner_parent_field_ref": (
                None if raw["owner_parent_field_ref"] is None else str(raw["owner_parent_field_ref"])
            ),
            "owner_tag": raw["owner_tag"],
            "element_size": plus30,
            "offset44": candidate_int(
                metadata, ["+0x44_i32"], None, f"CP38 {address} +0x44", allow_null=True
            ),
        })

    require(len(canonical) == EXPECTED_CANONICAL_FIELDS,
            f"CP37 fields loaded mismatch: {len(canonical)}")
    require(len(nested) == EXPECTED_NESTED_FIELDS,
            f"CP38 nested fields loaded mismatch: {len(nested)}")
    require(len(rows) == EXPECTED_TOTAL_FIELDS,
            f"Combined field count mismatch: {len(rows)}")
    require(mismatch_count == 0, f"CP37 flags metadata/column mismatch rows: {mismatch_count}")
    require(all(row["plus34"] is not None for row in rows),
            "One or more +0x34 source candidate values are missing")
    require(all(row["plus40"] is not None for row in rows),
            "One or more +0x40 source candidate values are missing")

    net_rows = [row for row in rows if row["flags"] & cpf_net]
    require(len(net_rows) == EXPECTED_CPF_NET_ROWS,
            f"CPF_Net population mismatch: {len(net_rows)} != {EXPECTED_CPF_NET_ROWS}")
    return rows, net_rows


def owner_net_groups(net_rows, type_by_address):
    groups = collections.defaultdict(list)
    categories = collections.Counter()
    unresolved = []
    canonical_net = [row for row in net_rows if row["kind"] == "CANONICAL"]
    nested_net = [row for row in net_rows if row["kind"] == "NESTED"]
    for row in canonical_net:
        owner = row["owner_type_ref"]
        if owner is None or owner not in type_by_address:
            unresolved.append({
                "address": row["address"],
                "field_name": row["field_name"],
                "field_class": row["field_class"],
                "owner_type_ref": owner,
            })
            continue
        info = type_by_address[owner]
        category = str(info["source_category"] or "UNKNOWN")
        categories[category] += 1
        if category == "UCLASS":
            groups[owner].append({
                "address": row["address"],
                "field_name": row["field_name"],
                "field_class": row["field_class"],
                "plus40": row["plus40"],
                "owner_name": info["name"],
                "owner_source_category": category,
            })
    return groups, dict(categories), canonical_net, nested_net, unresolved


def run_audit(args):
    global RUN_TAG, REPORT
    RUN_TAG = args.tag
    report_path = Path(args.report).expanduser()
    require(not report_path.exists(), f"Refusing to overwrite report: {report_path}")
    cp37_path = Path(args.cp37_db).expanduser()
    cp38_path = Path(args.cp38_db).expanduser()
    cp37_hash = verify_input(cp37_path, CP37_BYTES, CP37_SHA256, "CP37")
    cp38_hash = verify_input(cp38_path, CP38_BYTES, CP38_SHA256, "CP38")
    db37 = open_readonly(cp37_path, "CP37")
    db38 = open_readonly(cp38_path, "CP38")
    try:
        counts37, counts38 = validate_manifests(db37, db38)
        flag_text = Path(args.object_macros).read_text(encoding="utf-8")
        bit_to_name, name_to_value = parse_flag_text(flag_text)
        cpf_net = name_to_value.get("CPF_Net")
        require(cpf_net == 0x20, f"Pinned CPF_Net value changed: {cpf_net!r}")
        rows, net_rows = load_field_rows(db37, db38, cpf_net)

        type_rows = db37.execute(
            "SELECT address,name,object_class,source_category,properties_size_candidate "
            "FROM sdk_type ORDER BY address"
        ).fetchall()
        type_by_address = {
            str(row["address"]): {
                "name": row["name"],
                "object_class": row["object_class"],
                "source_category": row["source_category"],
                "properties_size": parse_int(
                    row["properties_size_candidate"], "PropertiesSize", True
                ),
            }
            for row in type_rows
        }
        groups, owner_categories, canonical_net, nested_net, unresolved = owner_net_groups(
            net_rows, type_by_address
        )
        repindex = analyze_repindex_groups(groups)
        plus34 = analyze_array_dim_candidates([row["plus34"] for row in rows])
        element_sizes = [row["element_size"] for row in rows]
        element_size_missing = sum(value is None for value in element_sizes)
        element_size_nonpositive = sum(value is not None and value <= 0 for value in element_sizes)
        element_size_positive = sum(value is not None and value > 0 for value in element_sizes)
        plus40_zero = sum(row["plus40"] == 0 for row in rows)
        plus40_nonzero = len(rows) - plus40_zero
        plus40_hist = collections.Counter(row["plus40"] for row in rows)
        fieldclass_net = collections.Counter(row["field_class"] for row in net_rows)
        owner_net_hist = collections.Counter(
            row["owner_type_ref"] for row in canonical_net if row["owner_type_ref"] is not None
        )
        category_counts = collections.Counter(
            row["kind"] for row in net_rows
        )
        offset44_nonnegative = sum(
            row["offset44"] is not None and row["offset44"] >= 0 for row in rows
        )
        offset44_missing = sum(row["offset44"] is None for row in rows)
        offset44_negative = sum(
            row["offset44"] is not None and row["offset44"] < 0 for row in rows
        )

        failures = []
        if unresolved:
            failures.append(f"CPF_Net canonical owner resolution failures: {len(unresolved)}")
        if element_size_missing or element_size_nonpositive:
            failures.append(
                f"ElementSize context invalid: missing={element_size_missing}, "
                f"nonpositive={element_size_nonpositive}"
            )
        require(len(type_rows) == EXPECTED_TYPES,
                f"CP37 sdk_type rows loaded mismatch: {len(type_rows)}")

        source_header = Path(args.unreal_type_header).read_text(encoding="utf-8").splitlines()
        source_class = Path(args.class_cpp).read_text(encoding="utf-8").splitlines()
        header_lines = {
            "FProperty": "\n".join(source_header[187:225]),
            "GetSize": "\n".join(source_header[1220:1228]),
            "ContainerPtrToValuePtr": "\n".join(source_header[747:762]),
            "IsInContainer": "\n".join(source_header[871:884]),
        }
        class_lines = "\n".join(source_class[5666:5740])
        require("int32" in header_lines["FProperty"] and "ArrayDim" in header_lines["FProperty"],
                "Pinned UnrealType.h no longer exposes the expected ArrayDim declaration window")
        require("uint16" in header_lines["FProperty"] and "RepIndex" in header_lines["FProperty"],
                "Pinned UnrealType.h no longer exposes the expected RepIndex declaration window")
        require("return ArrayDim * GetElementSize();" in header_lines["GetSize"],
                "Pinned UnrealType.h GetSize() contract changed")
        require("Offset_Internal + GetSize() <= ContainerSize" in header_lines["IsInContainer"],
                "Pinned UnrealType.h container bound contract changed")
        require("NetProperties[i]->RepIndex = (uint16)ClassReps.Num();" in class_lines,
                "Pinned Class.cpp RepIndex assignment contract changed")
        require("Prop->PropertyFlags & CPF_Net" in class_lines,
                "Pinned Class.cpp CPF_Net filter changed")
        require("ClassReps.Emplace(NetProperties[i], j);" in class_lines,
                "Pinned Class.cpp ArrayDim RepIndex advance contract changed")

        owner_histogram = repindex["owner_group_histogram"]
        multi_net_owners = repindex["multi_property_owner_groups"]
        duplicate_groups = repindex["duplicate_index_owner_groups"]
        collision_count = repindex["duplicate_index_collisions"]
        repindex_status = (
            "FALSIFIED_AS_REPINDEX"
            if repindex["out_of_uint16_rows"] > 0
            or (multi_net_owners > 0 and collision_count > 0)
            else "NOT_DISPROVEN_BY_OWNER_UNIQUENESS"
        )
        plus34_status = plus34["candidate_status"]

        REPORT = [
            "SILVER PALACE FPROPERTY HEADER CANDIDATE DISCRIMINATION — CP63",
            f"CP63_TAG={RUN_TAG}",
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
            f"CP37_COUNTS={counts37!r}",
            f"CP38_BYTES={cp38_path.stat().st_size}",
            f"CP38_SHA256={cp38_hash}",
            f"CP38_COUNTS={counts38!r}",
            f"TOTAL_FIELDS={len(rows)}",
            "",
            "PINNED_UPSTREAM_SOURCE",
            "UPSTREAM_COMMIT=57158df66100894d30bfab1ef1050c8ca62b4707",
            "UNREAL_TYPE_HEADER_BLOB=6390b9fba64668ba1123cc6667759b5e9a5ed885",
            "CLASS_CPP_BLOB=0daf1bcff30958cf04e8021054027cb054834e54",
            "OBJECT_MACROS_BLOB=4356a27f915d034143c55e2be691a0823c7ffdb5",
            "FProperty_ArrayDim=UnrealType.h:193 (int32); constructor copies InParams.ArrayDim at :281",
            "FProperty_RepIndex=UnrealType.h:198 (uint16)",
            "FProperty_GetSize=UnrealType.h:1225 returns ArrayDim * GetElementSize()",
            "FProperty_Offset_Internal=UnrealType.h:222; ContainerPtrToValuePtr adds Offset_Internal at :759",
            "FProperty_IsInContainer=UnrealType.h:877-882 uses Offset_Internal + GetSize()",
            "CPF_Net=ObjectMacros.h enum value 0x20",
            "Class.cpp:5683-5690 selects owned CPF_Net properties; :5713-5728 sorts non-native class properties by offset; :5731-5740 assigns a distinct RepIndex and advances ClassReps by ArrayDim",
            "",
            "PLUS34_ARRAYDIM_CANDIDATE_TEST",
            f"PLUS34_TOTAL={plus34['total']}",
            f"PLUS34_ZERO={plus34['zero']}",
            f"PLUS34_POSITIVE={plus34['positive']}",
            f"PLUS34_NEGATIVE={plus34['negative']}",
            f"PLUS34_NONPOSITIVE={plus34['nonpositive']}",
            f"PLUS34_ARRAYDIM_CANDIDATE_STATUS={plus34_status}",
            f"PLUS30_ELEMENTSIZE_POSITIVE_ROWS={element_size_positive}",
            f"PLUS30_ELEMENTSIZE_MISSING_ROWS={element_size_missing}",
            f"PLUS30_ELEMENTSIZE_NONPOSITIVE_ROWS={element_size_nonpositive}",
            "PLUS34_INTERPRETATION=All-zero +0x34 cannot be a usable positive ArrayDim under the pinned FProperty GetSize contract; no replacement member name is assigned.",
            "",
            "PLUS40_REPINDEX_CANDIDATE_TEST",
            f"PLUS40_TOTAL={len(rows)}",
            f"PLUS40_ZERO={plus40_zero}",
            f"PLUS40_NONZERO={plus40_nonzero}",
            f"PLUS40_VALUE_HISTOGRAM={dict(sorted(plus40_hist.items())[:32])!r}",
            f"CPF_NET_MASK=0x{cpf_net:X}",
            f"CPF_NET_ROWS={len(net_rows)}",
            f"CPF_NET_CANONICAL_ROWS={len(canonical_net)}",
            f"CPF_NET_NESTED_ROWS={len(nested_net)}",
            f"CPF_NET_FIELDCLASS_COUNTS={dict(sorted(fieldclass_net.items()))!r}",
            f"CPF_NET_CANONICAL_OWNER_SOURCE_CATEGORIES={owner_categories!r}",
            f"CPF_NET_UCLASS_OWNER_GROUPS={repindex['owner_groups']}",
            f"CPF_NET_UCLASS_OWNER_GROUP_HISTOGRAM={owner_histogram!r}",
            f"CPF_NET_UCLASS_MULTI_PROPERTY_OWNER_GROUPS={multi_net_owners}",
            f"PLUS40_REPINDEX_DUPLICATE_OWNER_GROUPS={duplicate_groups}",
            f"PLUS40_REPINDEX_DUPLICATE_COLLISIONS={collision_count}",
            f"PLUS40_REPINDEX_OUT_OF_UINT16_ROWS={repindex['out_of_uint16_rows']}",
            f"PLUS40_REPINDEX_CANDIDATE_STATUS={repindex_status}",
            f"CPF_NET_UNRESOLVED_OWNERS={len(unresolved)}",
            f"PLUS40_MULTI_OWNER_COLLISION_SAMPLES={json.dumps(repindex['collision_samples'], sort_keys=True)}",
            f"CPF_NET_UNRESOLVED_OWNER_SAMPLES={json.dumps(unresolved[:20], sort_keys=True)}",
            "",
            "PLUS44_OFFSET_INTERNAL_STATUS",
            f"PLUS44_NONNEGATIVE_ROWS={offset44_nonnegative}",
            f"PLUS44_NEGATIVE_ROWS={offset44_negative}",
            f"PLUS44_MISSING_ROWS={offset44_missing}",
            "PLUS44_STATUS=RETAINED_AS_OFFSET_INTERNAL_CANDIDATE_NOT_PROMOTED",
            "PLUS44_PRIOR_CP58_OWNER_BOUND_PROFILE={'PASS': 12845, 'FAIL': 1, 'NO_SIZE': 19880}",
            "PLUS44_INTERPRETATION=CP58 owner-size bounds and pinned UnrealType.h behavior support this candidate, but CP63 does not independently establish a captured member offset or promote the name.",
            "",
            "INTERPRETATION_BOUNDARY",
            "The tests discriminate only the explicit hypotheses +0x34=ArrayDim and +0x40=RepIndex under the pinned upstream contracts.",
            "A falsified slot hypothesis does not assign that slot any other member name.",
            "The target build may differ from the pinned upstream snapshot; no member order is inferred from documentation alone.",
            "CPF_Net owner collision logic uses CP37 canonical FFields with source_category=UCLASS only; nested CPF_Net rows are counted separately.",
            "All raw candidate values and flags are preserved; no flags are modified.",
            f"CP63_FAILURE_ROWS={len(failures)}",
            "CP63_FAILURE_DETAILS=" + json.dumps(failures, sort_keys=True),
            f"CP63_CONSISTENCY_STATUS={'PASS' if not failures else 'FAIL'}",
            f"CP63_STATUS={'HEADER_CANDIDATE_DISCRIMINATION_COMPLETE' if not failures else 'INCOMPLETE_OR_FAILED'}",
            "FPropertyLayoutValidated=NO",
            "UFUNCTION_STAGE_STARTED=NO",
            "CORE_ACCESS=NONE",
            "DATABASE_WRITES=NO",
        ]
        for category, rows_for_class in sorted(
            collections.defaultdict(list, {
                k: [r for r in net_rows if r["field_class"] == k]
                for k in fieldclass_net
            }).items()
        ):
            REPORT.append(f"CPF_NET_FIELDS {category}={len(rows_for_class)}")
        report_path.write_text("\n".join(REPORT) + "\n", encoding="utf-8")
        print(f"CP63_CONSISTENCY_STATUS={'PASS' if not failures else 'FAIL'}")
        print(f"CP63_FAILURE_ROWS={len(failures)}")
        print(f"CP63_PLUS34_ARRAYDIM_CANDIDATE_STATUS={plus34_status}")
        print(f"CP63_PLUS40_REPINDEX_CANDIDATE_STATUS={repindex_status}")
        print("CP63_STATUS=HEADER_CANDIDATE_DISCRIMINATION_COMPLETE" if not failures
              else "CP63_STATUS=INCOMPLETE_OR_FAILED")
        return 0 if not failures else 1
    finally:
        db37.close()
        db38.close()


def self_test():
    tests = 0
    require(parse_int(7) == 7, "int parse")
    tests += 1
    require(parse_int("0x10") == 16, "hex parse")
    tests += 1
    require(parse_int("0012") == 12, "decimal parse")
    tests += 1
    require(parse_int(None, allow_null=True) is None, "null parse")
    tests += 1
    try:
        parse_int(True)
        raise RuntimeError("boolean accepted as integer")
    except RuntimeError as exc:
        require("boolean" in str(exc), "boolean rejection")
    tests += 1
    require(candidate_int({"candidate_scalar_values": {"+0x34_i32": 0}},
                          ["+0x34_i32"], 9, "candidate") == 0,
            "metadata candidate priority")
    tests += 1
    require(candidate_int({}, ["+0x34_i32"], 9, "fallback") == 9,
            "column fallback")
    tests += 1
    bits, names = parse_flag_text(
        "enum EPropertyFlags : uint64\n{\n CPF_None = 0,\n CPF_Net = 0x20,\n};",
        require_full=False,
    )
    require(names["CPF_Net"] == 0x20 and bits[5] == "CPF_Net",
            "CPF_Net parse")
    tests += 1
    try:
        parse_flag_text(
            "enum EPropertyFlags : uint64\n{\n CPF_None = 0,\n CPF_A = 0x1,\n CPF_B = 0x1,\n};",
            require_full=False,
        )
        raise RuntimeError("duplicate flag bit accepted")
    except RuntimeError as exc:
        require("Duplicate flag bit" in str(exc), "duplicate flag rejection")
    tests += 1
    zero_dim = analyze_array_dim_candidates([0, 0, 0])
    require(zero_dim["candidate_status"] == "FALSIFIED_AS_ARRAYDIM"
            and zero_dim["zero"] == 3, "zero ArrayDim hypothesis")
    tests += 1
    negative_dim = analyze_array_dim_candidates([1, 0, -1])
    require(negative_dim["candidate_status"] == "FALSIFIED_AS_ARRAYDIM"
            and negative_dim["nonpositive"] == 2, "nonpositive ArrayDim hypothesis")
    tests += 1
    positive_dim = analyze_array_dim_candidates([1, 1, 2])
    require(positive_dim["candidate_status"] == "NOT_DISPROVEN_BY_POSITIVE_PROFILE"
            and positive_dim["positive"] == 3, "positive ArrayDim profile")
    tests += 1
    one_owner = analyze_repindex_groups({
        "A": [{"plus40": 0, "owner_name": "A", "owner_source_category": "UCLASS",
               "field_name": "X", "field_class": "IntProperty"}]
    })
    require(one_owner["duplicate_index_collisions"] == 0,
            "single net property index zero can be valid")
    tests += 1
    multi_owner = analyze_repindex_groups({
        "A": [
            {"plus40": 0, "owner_name": "A", "owner_source_category": "UCLASS",
             "field_name": "X", "field_class": "IntProperty"},
            {"plus40": 0, "owner_name": "A", "owner_source_category": "UCLASS",
             "field_name": "Y", "field_class": "BoolProperty"},
        ]
    })
    require(multi_owner["duplicate_index_collisions"] == 1
            and multi_owner["duplicate_index_owner_groups"] == 1,
            "duplicate RepIndex contradiction")
    tests += 1
    distinct_owner = analyze_repindex_groups({
        "A": [
            {"plus40": 2, "owner_name": "A", "owner_source_category": "UCLASS",
             "field_name": "X", "field_class": "IntProperty"},
            {"plus40": 3, "owner_name": "A", "owner_source_category": "UCLASS",
             "field_name": "Y", "field_class": "BoolProperty"},
        ]
    })
    require(distinct_owner["duplicate_index_collisions"] == 0,
            "distinct RepIndex candidates")
    tests += 1
    mixed = analyze_repindex_groups({
        "A": [
            {"plus40": 0, "owner_name": "A", "owner_source_category": "UCLASS",
             "field_name": "X", "field_class": "IntProperty"},
            {"plus40": 0, "owner_name": "A", "owner_source_category": "UCLASS",
             "field_name": "Y", "field_class": "IntProperty"},
            {"plus40": 0, "owner_name": "A", "owner_source_category": "UCLASS",
             "field_name": "Z", "field_class": "IntProperty"},
        ],
        "B": [
            {"plus40": 0, "owner_name": "B", "owner_source_category": "UCLASS",
             "field_name": "Q", "field_class": "FloatProperty"}
        ],
    })
    require(mixed["multi_property_owner_groups"] == 1
            and mixed["duplicate_index_collisions"] == 2,
            "multiple owner grouping")
    tests += 1
    out_of_range = analyze_repindex_groups({
        "A": [{"plus40": 65536, "owner_name": "A", "owner_source_category": "UCLASS",
               "field_name": "X", "field_class": "IntProperty"}]
    })
    require(out_of_range["out_of_uint16_rows"] == 1,
            "RepIndex uint16-width rejection")
    tests += 1
    require(parse_u64("0x20") == 32, "uint64 parser")
    tests += 1
    require(parse_u64(0x20) == 32, "uint64 integer parser")
    tests += 1
    print("CP63_SELF_TEST=PASS")
    print(f"CP63_SELF_TEST_CASES={tests}")
    print("CP63_SELF_TEST_NEGATIVE_CASES=2")
    return 0


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "self-test":
        return self_test()
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    audit = sub.add_parser("audit")
    audit.add_argument("--report", required=True)
    audit.add_argument("--tag", required=True)
    audit.add_argument("--cp37-db", default=str(Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"))
    audit.add_argument("--cp38-db", default=str(Path.home() / "SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite"))
    audit.add_argument("--unreal-type-header", required=True)
    audit.add_argument("--class-cpp", required=True)
    audit.add_argument("--object-macros", required=True)
    args = parser.parse_args()
    if args.command == "audit":
        try:
            return run_audit(args)
        except Exception as exc:
            print(f"CP63_AUDIT_ERROR={type(exc).__name__}: {exc}")
            for line in traceback.format_exc().rstrip().splitlines():
                print(line)
            return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
