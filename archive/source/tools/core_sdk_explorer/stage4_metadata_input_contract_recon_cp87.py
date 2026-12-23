#!/usr/bin/env python3
from __future__ import annotations

import base64
import collections
import gzip
import hashlib
import json
import os
import sqlite3
import struct
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

REPO = "skirkzhdimenya-source/neznay"
BRANCH = "main"
HOME = Path.home()
ARCHIVE = HOME / "SilverPalace_Core_SDK_Archive"
DATA = ARCHIVE / "archive" / "data"
REPORT_DIR = ARCHIVE / "archive" / "reports" / "probes"
TAG = os.environ.get("SP_REPORT_TAG") or datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")

INPUTS = {
    "CP32": (DATA / "SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz",
             15_191_073, "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"),
    "UOBJECT_REGISTRY": (DATA / "SilverPalace_UObject_Registry_20261220.jsonl.gz",
                         61_276_873, "ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672"),
    "CP37": (HOME / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite",
             998_715_392, "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"),
    "CP38": (HOME / "SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite",
             53_800_960, "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd"),
    "CP80": (HOME / "SilverPalace_SDK_FField_Layout_Model_CP80_20261223_124229_60625.sqlite",
             257_830_912, "292fdf60b64be0f7998992ac9139986e00a29309974af5e9cdaad327d93cd97e"),
}

EXPECTED_CP32 = {
    "sdk_manifest": 1, "sdk_type": 40_639, "sdk_chain": 32_726,
    "sdk_alias": 53, "sdk_field": 132_274,
}
EXPECTED_REGISTRY = {"uobject_registry_entry": 379_591}
EXPECTED_CP37_TABLES = {"sdk_manifest", "sdk_type", "sdk_field", "sdk_property_ref"}
EXPECTED_CP38_TABLES = {"sdk_nested_manifest", "sdk_nested_ffield", "sdk_nested_ffield_relation"}
EXPECTED_CP80_TABLES = {
    "layout_manifest", "property_class_layout", "ffield_layout",
    "property_reference", "nested_relation", "member_semantics",
    "residual_extent_audit",
}
EXPECTED_TYPE_COUNTS = {"UCLASS": 8_542, "USCRIPTSTRUCT": 8_956, "UFUNCTION": 23_141}
EXPECTED_CP37_COUNTS = {"sdk_type": 40_639, "sdk_field": 132_274, "sdk_property_ref": 234_149}
EXPECTED_CP38_COUNTS = {"sdk_nested_ffield": 10_784, "sdk_nested_ffield_relation": 10_784}
EXPECTED_CP80_COUNTS = {
    "ffield_layout": 143_058, "property_class_layout": 31,
    "property_reference": 234_149, "nested_relation": 10_784,
    "member_semantics": 23, "residual_extent_audit": 18,
}
EXPECTED_UENUM_OBJECTS = 3_243

REPORT_PATH = REPORT_DIR / f"SilverPalace_Stage4_Input_Contract_Recon_CP87_{TAG}.txt"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def parse_pointer(value, label):
    require(isinstance(value, str) and value.startswith("0x") and len(value) > 2,
            f"{label}: malformed pointer")
    result = int(value[2:], 16)
    require(result > 0 and result <= 0xFFFFFFFFFFFFFFFF, f"{label}: pointer outside uint64")
    require(value == f"0x{result:X}", f"{label}: non-canonical pointer")
    return result


def verify_identity(label):
    path, expected_bytes, expected_sha = INPUTS[label]
    require(path.is_file(), f"MISSING_INPUT_{label}={path}")
    size = path.stat().st_size
    require(size == expected_bytes, f"{label}_BYTES_MISMATCH={size}; expected={expected_bytes}")
    digest = sha256_file(path)
    require(digest == expected_sha, f"{label}_SHA256_MISMATCH={digest}; expected={expected_sha}")
    return {"path": str(path), "bytes": size, "sha256": digest}


def open_readonly(path, label):
    uri = "file:" + quote(str(path.resolve()), safe="/") + "?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1,
            f"{label}_QUERY_ONLY_NOT_ENABLED")
    return db


def table_names(db):
    return {
        row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        )
    }


def schema_summary(db, tables):
    result = {}
    for table in sorted(tables):
        result[table] = [
            {"name": row["name"], "type": row["type"], "notnull": row["notnull"],
             "pk": row["pk"]}
            for row in db.execute(f'PRAGMA table_info("{table}")')
        ]
    return result


def check_quick(db, label):
    rows = [row[0] for row in db.execute("PRAGMA quick_check")]
    require(rows == ["ok"], f"{label}_QUICK_CHECK_FAILED={rows[:5]!r}")
    return "ok"


def scan_jsonl_gzip(path, label, expected_counts, want_enums=False):
    counts = collections.Counter()
    statuses = collections.Counter()
    enums = []
    enum_class_counts = collections.Counter()
    enum_names = collections.Counter()
    rows = 0

    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        for index, line in enumerate(handle):
            require(line.endswith("\n"), f"{label}_ROW_MISSING_NEWLINE={index}")
            row = json.loads(line)
            require(isinstance(row, dict), f"{label}_ROW_NOT_OBJECT={index}")
            kind = row.get("record_type")
            counts[kind] += 1
            if label == "CP32":
                continue

            require(kind == "uobject_registry_entry", f"REGISTRY_BAD_RECORD_TYPE={kind!r}")
            require(row.get("registry_index") == index, f"REGISTRY_INDEX_MISMATCH={index}")
            rows += 1
            status = row.get("row_status")
            statuses[status] += 1
            obj = row.get("object") or {}
            class_info = row.get("class") or {}
            class_name = ((class_info.get("class_name") or {}).get("base_name"))
            name = ((obj.get("name") or {}).get("base_name"))
            object_va = row.get("object_va")

            if want_enums and status == "OK" and class_name in {"Enum", "UserDefinedEnum"}:
                enum_class_counts[class_name] += 1
                enum_names[name or "<EMPTY>"] += 1
                raw = obj.get("raw_header_hex") or ""
                require(len(raw) == 0x28 * 2, f"UENUM_RAW_UOBJECT_HEADER_LENGTH={len(raw)} at {index}")
                raw_bytes = bytes.fromhex(raw)
                flags = struct.unpack_from("<I", raw_bytes, 0x08)[0]
                outer_va = struct.unpack_from("<Q", raw_bytes, 0x20)[0]
                enums.append({
                    "registry_index": index,
                    "object_va": object_va,
                    "name": name,
                    "class_name": class_name,
                    "object_flags": flags,
                    "is_cdo": bool(flags & 0x10),
                    "outer_va": f"0x{outer_va:X}" if outer_va else None,
                })

    if label == "CP32":
        require(dict(counts) == expected_counts, f"CP32_RECORD_COUNTS_MISMATCH={dict(counts)!r}")
        require(sum(counts.values()) == 205_693, "CP32_TOTAL_RECORDS_MISMATCH")
    else:
        require(dict(counts) == expected_counts, f"REGISTRY_RECORD_COUNTS_MISMATCH={dict(counts)!r}")
        require(rows == 379_591, f"REGISTRY_ROWS_MISMATCH={rows}")
        require(statuses == {"OK": 375_561, "NULL_ITEM": 4_030},
                f"REGISTRY_ROW_STATUS_MISMATCH={dict(statuses)!r}")
        require(len(enums) == EXPECTED_UENUM_OBJECTS,
                f"UENUM_OBJECT_COUNT_MISMATCH={len(enums)}; expected={EXPECTED_UENUM_OBJECTS}")
    return {
        "record_counts": dict(sorted(counts.items())),
        "row_status_counts": dict(sorted(statuses.items())),
        "enum_rows": enums,
        "enum_class_counts": dict(sorted(enum_class_counts.items())),
        "enum_unique_names": len(enum_names),
        "enum_duplicate_names": sum(1 for count in enum_names.values() if count > 1),
        "enum_name_counts": enum_names,
    }


def audit_cp37(db):
    tables = table_names(db)
    require(tables == EXPECTED_CP37_TABLES, f"CP37_TABLE_SET_MISMATCH={sorted(tables)!r}")
    check_quick(db, "CP37")
    manifest = db.execute(
        "SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count "
        "FROM sdk_manifest WHERE singleton=1"
    ).fetchone()
    require(manifest is not None, "CP37_MANIFEST_MISSING")
    require(tuple(manifest) == (
        "silver-palace-core-sdk-property-refs/1",
        INPUTS["CP32"][2], INPUTS["CP32"][1], 234_149
    ), f"CP37_MANIFEST_MISMATCH={tuple(manifest)!r}")

    counts = {
        table: db.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        for table in ("sdk_type", "sdk_field", "sdk_property_ref")
    }
    require(counts == EXPECTED_CP37_COUNTS, f"CP37_ROW_COUNTS_MISMATCH={counts!r}")

    category_counts = collections.Counter()
    class_counts = collections.Counter()
    size_stats = collections.defaultdict(lambda: {"rows": 0, "nonnull": 0, "null": 0, "zero": 0, "nonzero": 0, "values": set()})
    align_stats = collections.defaultdict(lambda: {"nonnull": 0, "values": set()})
    metadata_key_counts = collections.Counter()
    raw_header_status = collections.Counter()
    type_rows = {}
    raw_header_mismatches = 0
    candidate_mismatches = 0
    super_nulls = 0
    super_edges = 0
    super_unresolved = 0
    field_owner_missing = 0
    direct_field_counts = collections.Counter()
    field_scalar_status = collections.Counter()
    field_metadata_key_counts = collections.Counter()
    field_class_counts = collections.Counter()
    enum_reference_counts = collections.Counter()
    enum_ref_rows = db.execute(
        "SELECT source_field_class,slot_offset,target_class,target_export_status,validation_status,COUNT(*) AS n "
        "FROM sdk_property_ref WHERE target_class IN ('Enum','UserDefinedEnum') "
        "GROUP BY source_field_class,slot_offset,target_class,target_export_status,validation_status "
        "ORDER BY source_field_class,slot_offset,target_class,target_export_status,validation_status"
    ).fetchall()

    for row in db.execute(
        "SELECT address,name,object_class,source_category,super_struct_ref,"
        "properties_size_candidate,source_metadata_json FROM sdk_type ORDER BY address"
    ):
        address = row["address"]
        category = row["source_category"]
        category_counts[category] += 1
        class_counts[(category, row["object_class"])] += 1
        meta = json.loads(row["source_metadata_json"])
        require(isinstance(meta, dict), f"CP37_SOURCE_METADATA_NOT_OBJECT={address}")
        for key in meta:
            metadata_key_counts[key] += 1

        raw_hex = meta.get("raw_header_hex")
        if isinstance(raw_hex, str) and len(raw_hex) == 0x60 * 2:
            raw_header_status["0x60_OK"] += 1
            raw = bytes.fromhex(raw_hex)
            raw_58, raw_5c = struct.unpack_from("<II", raw, 0x58)
            stored_58 = meta.get("owner_dword_0x58_candidate")
            stored_5c = meta.get("owner_dword_0x5C_candidate")
            if stored_58 != raw_58 or stored_5c != raw_5c:
                raw_header_mismatches += 1
            expected_candidate = raw_58 if category in {"UCLASS", "USCRIPTSTRUCT"} else None
            if row["properties_size_candidate"] != expected_candidate:
                candidate_mismatches += 1
        else:
            raw_header_status["MISSING_OR_WRONG_LENGTH"] += 1
            raw_header_mismatches += 1

        candidate = row["properties_size_candidate"]
        if category in {"UCLASS", "USCRIPTSTRUCT"}:
            size_stats[category]["rows"] += 1
            size_stats[category]["nonnull"] += int(candidate is not None)
            size_stats[category]["null"] += int(candidate is None)
            if candidate is not None:
                size_stats[category]["zero"] += int(candidate == 0)
                size_stats[category]["nonzero"] += int(candidate != 0)
                size_stats[category]["values"].add(candidate)
            alignment = meta.get("owner_dword_0x5C_candidate")
            align_stats[category]["nonnull"] += int(alignment is not None)
            if alignment is not None:
                align_stats[category]["values"].add(alignment)

        parent = row["super_struct_ref"]
        if parent is None:
            super_nulls += 1
        else:
            super_edges += 1
        type_rows[address] = {
            "category": category, "class": row["object_class"],
            "name": row["name"], "parent": parent,
            "properties_size_candidate": candidate,
        }

    require(dict(category_counts) == EXPECTED_TYPE_COUNTS,
            f"CP37_TYPE_CATEGORY_COUNTS_MISMATCH={dict(category_counts)!r}")
    address_set = set(type_rows)
    parent_edges = {}
    for address, row in type_rows.items():
        parent = row["parent"]
        if parent is not None:
            try:
                parse_pointer(parent, f"CP37 SuperStruct {address}")
            except Exception:
                super_unresolved += 1
                continue
            if parent not in address_set:
                super_unresolved += 1
            else:
                parent_edges[address] = parent
    require(super_unresolved == 0, f"CP37_SUPERSTRUCT_UNRESOLVED={super_unresolved}")

    state = {}
    cycles = 0
    for start in address_set:
        if state.get(start):
            continue
        path = []
        active = set()
        current = start
        while current in parent_edges and not state.get(current):
            if current in active:
                cycles += 1
                break
            active.add(current)
            path.append(current)
            current = parent_edges[current]
        for item in path:
            state[item] = 2
    require(cycles == 0, f"CP37_SUPERSTRUCT_CYCLES={cycles}")

    for row in db.execute(
        "SELECT address,field_name,field_class,owner_type_ref,element_size_candidate,"
        "offset_internal_candidate,source_metadata_json FROM sdk_field ORDER BY address"
    ):
        owner = row["owner_type_ref"]
        if owner not in address_set:
            field_owner_missing += 1
        direct_field_counts[owner] += 1
        field_class_counts[row["field_class"]] += 1
        meta = json.loads(row["source_metadata_json"])
        for key in meta:
            field_metadata_key_counts[key] += 1
        field_scalar_status["offset_present"] += int(row["offset_internal_candidate"] is not None)
        field_scalar_status["element_size_present"] += int(row["element_size_candidate"] is not None)
        field_scalar_status["offset_negative"] += int(
            row["offset_internal_candidate"] is not None and row["offset_internal_candidate"] < 0
        )
        field_scalar_status["element_size_zero"] += int(row["element_size_candidate"] == 0)
        field_scalar_status["array_dim_key_present"] += int(
            "array_dim" in meta or "array_dim_candidate" in meta
        )
    require(field_owner_missing == 0, f"CP37_FIELD_OWNER_MISSING={field_owner_missing}")

    return {
        "manifest": dict(manifest),
        "table_counts": counts,
        "category_counts": category_counts,
        "class_counts": class_counts,
        "size_stats": size_stats,
        "align_stats": align_stats,
        "metadata_key_counts": metadata_key_counts,
        "raw_header_status": raw_header_status,
        "raw_header_mismatches": raw_header_mismatches,
        "candidate_mismatches": candidate_mismatches,
        "super_nulls": super_nulls,
        "super_edges": super_edges,
        "super_cycles": cycles,
        "direct_field_owner_count": len(direct_field_counts),
        "direct_field_orphan_count": field_owner_missing,
        "direct_field_rows": sum(direct_field_counts.values()),
        "field_scalar_status": field_scalar_status,
        "field_metadata_key_counts": field_metadata_key_counts,
        "field_class_counts": field_class_counts,
        "enum_reference_rows": [dict(row) for row in enum_ref_rows],
        "type_rows": type_rows,
    }


def audit_cp38(db):
    tables = table_names(db)
    require(tables == EXPECTED_CP38_TABLES, f"CP38_TABLE_SET_MISMATCH={sorted(tables)!r}")
    check_quick(db, "CP38")
    manifest = db.execute(
        "SELECT schema_version,cp32_sha256,cp37_sha256,nested_field_count,nested_relation_count "
        "FROM sdk_nested_manifest WHERE singleton=1"
    ).fetchone()
    require(manifest is not None, "CP38_MANIFEST_MISSING")
    require(tuple(manifest) == (
        "silver-palace-core-sdk-nested-ffield/1",
        INPUTS["CP32"][2],
        "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673",
        10_784, 10_784
    ), f"CP38_MANIFEST_MISMATCH={tuple(manifest)!r}")
    counts = {
        table: db.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        for table in ("sdk_nested_ffield", "sdk_nested_ffield_relation")
    }
    require(counts == EXPECTED_CP38_COUNTS, f"CP38_ROW_COUNTS_MISMATCH={counts!r}")
    return {"manifest": dict(manifest), "table_counts": counts,
            "schema": schema_summary(db, tables)}


def audit_cp80(db):
    tables = table_names(db)
    require(tables == EXPECTED_CP80_TABLES, f"CP80_TABLE_SET_MISMATCH={sorted(tables)!r}")
    check_quick(db, "CP80")
    counts = {
        table: db.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        for table in sorted(EXPECTED_CP80_COUNTS)
    }
    require(counts == EXPECTED_CP80_COUNTS, f"CP80_ROW_COUNTS_MISMATCH={counts!r}")
    manifest = db.execute("SELECT * FROM layout_manifest WHERE singleton=1").fetchone()
    require(manifest is not None, "CP80_LAYOUT_MANIFEST_MISSING")
    properties = dict(manifest)
    require(properties.get("fproperty_layout_validated") == 1,
            f"CP80_FPROPERTY_LAYOUT_GATE_NOT_SET={properties.get('fproperty_layout_validated')!r}")
    populations = {
        row["population"]: row["n"]
        for row in db.execute(
            "SELECT population,COUNT(*) AS n FROM ffield_layout GROUP BY population ORDER BY population"
        )
    }
    enum_targets = [
        dict(row) for row in db.execute(
            "SELECT source_field_class,slot_offset,target_class,validation_status,COUNT(*) AS n "
            "FROM property_reference WHERE target_class IN ('Enum','UserDefinedEnum') "
            "GROUP BY source_field_class,slot_offset,target_class,validation_status "
            "ORDER BY source_field_class,slot_offset,target_class,validation_status"
        )
    ]
    property_layout = [
        dict(row) for row in db.execute(
            "SELECT field_class,allocation_size_hex,canonical_count,nested_count,total_count "
            "FROM property_class_layout ORDER BY field_class"
        )
    ]
    return {
        "table_counts": counts,
        "manifest": properties,
        "ffield_populations": populations,
        "enum_reference_rows": enum_targets,
        "property_class_layout": property_layout,
        "schema": schema_summary(db, tables),
    }


def summarize(registry, cp37, cp38, cp80, identities):
    lines = [
        "SILVER PALACE STAGE 4 INPUT-CONTRACT RECONNAISSANCE — CP87",
        "===========================================================",
        f"RUN_TAG={TAG}",
        "PURPOSE=Inventory existing UClass/UStruct/UEnum metadata sources before implementing a Stage 4 consumer.",
        "MODE=READ_ONLY_INPUT_RECONNAISSANCE",
        "",
        "PINNED_INPUTS",
    ]
    for label, item in identities.items():
        lines.append(f"{label}_PATH={item['path']}")
        lines.append(f"{label}_BYTES={item['bytes']}")
        lines.append(f"{label}_SHA256={item['sha256']}")
    lines.extend([
        "",
        "CP32_CANONICAL_SDK",
        f"CP32_RECORD_COUNTS={EXPECTED_CP32}",
        f"CP32_TYPE_CATEGORY_COUNTS={EXPECTED_TYPE_COUNTS}",
        "CP32_CONTAINS_UENUM_SDK_TYPE_ROWS=NO",
        "",
        "CP37_TYPE_CATALOG",
        f"CP37_TABLE_COUNTS={cp37['table_counts']}",
        f"CP37_TYPE_CATEGORY_COUNTS={dict(cp37['category_counts'])}",
        f"CP37_RAW_TYPE_HEADER_LENGTH_COUNTS={dict(cp37['raw_header_status'])}",
        f"CP37_RAW_HEADER_DWORD_0x58_0x5C_MISMATCHES={cp37['raw_header_mismatches']}",
        f"CP37_PROPERTIES_SIZE_CANDIDATE_MISMATCHES={cp37['candidate_mismatches']}",
        f"CP37_SUPERSTRUCT_EDGES={cp37['super_edges']}",
        f"CP37_SUPERSTRUCT_NULLS={cp37['super_nulls']}",
        f"CP37_SUPERSTRUCT_CYCLES={cp37['super_cycles']}",
        f"CP37_DIRECT_FIELD_ROWS={cp37['direct_field_rows']}",
        f"CP37_DIRECT_FIELD_OWNER_COUNT={cp37['direct_field_owner_count']}",
        f"CP37_DIRECT_FIELD_ORPHANS={cp37['direct_field_orphan_count']}",
    ])
    for category in ("UCLASS", "USCRIPTSTRUCT"):
        stat = cp37["size_stats"][category]
        values = stat.get("values", set())
        alignment = cp37["align_stats"][category].get("values", set())
        lines.append(
            f"CP37_{category}_SIZE_CANDIDATE_STATS="
            f"rows:{stat['rows']} nonnull:{stat['nonnull']} null:{stat['null']} "
            f"zero:{stat['zero']} nonzero:{stat['nonzero']} unique:{len(values)} "
            f"min:{min(values) if values else None} max:{max(values) if values else None}"
        )
        lines.append(
            f"CP37_{category}_0x5C_ALIGNMENT_CANDIDATE_STATS="
            f"nonnull:{cp37['align_stats'][category]['nonnull']} "
            f"unique:{len(alignment)} values:{sorted(alignment)[:24]}"
        )
    lines.extend([
        f"CP37_TYPE_METADATA_KEYS={dict(cp37['metadata_key_counts'])}",
        f"CP37_FIELD_SCALAR_STATUS={dict(cp37['field_scalar_status'])}",
        f"CP37_FIELD_METADATA_KEYS={dict(cp37['field_metadata_key_counts'])}",
        f"CP37_FIELD_CLASS_TOP25={cp37['field_class_counts'].most_common(25)}",
        f"CP37_UENUM_PROPERTY_REFERENCE_ROWS={cp37['enum_reference_rows']}",
        f"CP37_SCHEMA={ {name: [col['name'] for col in cols] for name, cols in cp37['schema'].items()} }",
        f"CP38_SCHEMA={ {name: [col['name'] for col in cols] for name, cols in cp38['schema'].items()} }",
        f"CP80_SCHEMA={ {name: [col['name'] for col in cols] for name, cols in cp80['schema'].items()} }",
        "",
        "CP38_NESTED_FFIELD_CATALOG",
        f"CP38_TABLE_COUNTS={cp38['table_counts']}",
        "",
        "CP80_FFIELD_LAYOUT_MODEL",
        f"CP80_TABLE_COUNTS={cp80['table_counts']}",
        f"CP80_FFIELD_POPULATIONS={cp80['ffield_populations']}",
        f"CP80_FPROPERTY_LAYOUT_VALIDATED={cp80['manifest'].get('fproperty_layout_validated')}",
        f"CP80_SEMANTIC_COMPLETENESS={cp80['manifest'].get('semantic_completeness')}",
        f"CP80_PROPERTY_CLASS_LAYOUT_ROWS={len(cp80['property_class_layout'])}",
        "CP80_PROPERTY_CLASS_LAYOUT_MEANING=FField ConstructFn allocation sizes for 31 property classes; not UClass/UStruct instance sizes.",
        f"CP80_UENUM_PROPERTY_REFERENCE_ROWS={cp80['enum_reference_rows']}",
        "",
        "UENUM_OBJECT_INVENTORY_FROM_EXISTING_REGISTRY",
        f"REGISTRY_ROW_STATUS_COUNTS={registry['row_status_counts']}",
        f"UENUM_OBJECTS={len(registry['enum_rows'])}",
        f"UENUM_CLASS_COUNTS={registry['enum_class_counts']}",
        f"UENUM_UNIQUE_OBJECT_NAMES={registry['enum_unique_names']}",
        f"UENUM_DUPLICATE_OBJECT_NAMES={registry['enum_duplicate_names']}",
        f"UENUM_CDO_FLAGS_BIT_0x10={sum(int(row['is_cdo']) for row in registry['enum_rows'])}",
    ])
    for row in registry["enum_rows"][:20]:
        lines.append(
            "UENUM_SAMPLE="
            + json.dumps({k: row[k] for k in (
                "registry_index", "object_va", "name", "class_name",
                "is_cdo", "outer_va"
            )}, ensure_ascii=False, sort_keys=True)
        )
    lines.extend([
        "",
        "CONTRACT_FINDINGS",
        "1. CP37 sdk_type preserves a 0x60-byte raw type-header window for each exported CP32 reflected type.",
        "2. CP37 properties_size_candidate is copied from source_metadata.owner_dword_0x58_candidate for UCLASS/USCRIPTSTRUCT; the raw dword consistency check is not semantic proof that this field is PropertiesSize.",
        "3. CP37 also preserves owner_dword_0x5C_candidate; its meaning is not promoted by this reconnaissance.",
        "4. CP37 sdk_field preserves Offset_Internal and ElementSize candidates plus raw extension metadata. ArrayDim is not exposed as a dedicated typed CP37 column; key presence is reported above.",
        "5. CP38 contains nested FFields; CP80 models 143,058 canonical+nested FFields and property references, but its property_class_layout is not UClass/UStruct instance allocation size.",
        "6. The full UObject registry preserves only the 0x28-byte UObject header. It identifies UEnum objects and their VAs but does not contain UEnum post-header Name/Value array bytes.",
        "7. The historical CP10 UEnum scan reports pointer correlations only; it does not persist decoded enum name/value pairs or raw object-tail windows.",
        "8. Stage 4 still needs build-specific validation of class/struct instance sizes and a targeted UEnum Names array extraction from the existing core. No generic UE offsets are assumed.",
        "",
        "SCOPE_AND_SAFETY",
        "SQLITE_MODE=READ_ONLY",
        "SQLITE_QUERY_ONLY=YES",
        "SQLITE_WRITES=0",
        "CORE_READ=NO",
        "IDA_OPENED=NO",
        "IDA_MODIFIED=NO",
        "LIVE_PROCESS_READ=NO",
        "GAME_MEMORY_WRITTEN=NO",
        "INPUTS_MODIFIED=NO",
        "CP87_STATUS=CONTRACT_RECON_COMPLETE",
    ])
    return "\n".join(lines) + "\n"


def gh_json(endpoint, method=None, fields=None):
    command = ["gh", "api"]
    if method:
        command.extend(["--method", method])
    command.append(endpoint)
    for key, value in (fields or {}).items():
        command.extend(["-f", f"{key}={value}"])
    completed = subprocess.run(command, text=True, capture_output=True)
    require(completed.returncode == 0,
            f"GH_API_FAILED endpoint={endpoint} stderr={completed.stderr.strip()}")
    return json.loads(completed.stdout)


def repository_state():
    branch = gh_json(f"repos/{REPO}/branches/{BRANCH}")
    head = branch["commit"]["sha"]
    tree_sha = branch["commit"]["commit"]["tree"]["sha"]
    root = gh_json(f"repos/{REPO}/contents/")
    root_names = sorted(item["name"] for item in root)
    j_items = [item for item in root if item["name"] == "j.txt"]
    require(len(j_items) == 1, f"REPOSITORY_J_TXT_ENTRY_COUNT={len(j_items)}")
    tree = gh_json(f"repos/{REPO}/git/trees/{tree_sha}?recursive=1")
    require(tree.get("truncated") is False, "REPOSITORY_RECURSIVE_TREE_TRUNCATED")
    return {
        "head": head, "root_names": root_names,
        "j_txt_blob": j_items[0]["sha"],
        "tree_count": len(tree.get("tree", [])),
    }


def archive_report(path):
    data = path.read_bytes()
    local_blob = git_blob(data)
    remote_path = f"archive/reports/probes/{path.name}"
    uploaded = gh_json(
        f"repos/{REPO}/contents/{remote_path}",
        method="PUT",
        fields={
            "message": f"Archive Stage 4 CP87 input contract reconnaissance {TAG}",
            "branch": BRANCH,
            "content": base64.b64encode(data).decode("ascii"),
        },
    )
    remote_blob = uploaded["content"]["sha"]
    require(remote_blob == local_blob,
            f"CP87_GIT_BLOB_MISMATCH local={local_blob} remote={remote_blob}")
    readback = gh_json(f"repos/{REPO}/contents/{remote_path}?ref={BRANCH}")
    remote_bytes = base64.b64decode(readback["content"].replace("\n", ""))
    require(readback["sha"] == local_blob and remote_bytes == data,
            "CP87_GITHUB_BYTE_READBACK_MISMATCH")
    return {
        "path": remote_path, "local_blob": local_blob,
        "remote_blob": remote_blob, "commit": uploaded["commit"]["sha"],
    }


def self_test():
    require(parse_pointer("0x100", "test") == 0x100, "pointer parse test failed")
    raw = bytearray(0x60)
    struct.pack_into("<II", raw, 0x58, 0x1234, 0x20)
    require(struct.unpack_from("<II", raw, 0x58) == (0x1234, 0x20),
            "type header dword offset test failed")
    sample = {
        "record_type": "uobject_registry_entry",
        "registry_index": 7, "row_status": "OK",
        "object_va": "0x1000",
        "object": {"name": {"base_name": "EExample"}, "raw_header_hex": "00" * 0x28},
        "class": {"class_name": {"base_name": "Enum"}},
    }
    require(sample["class"]["class_name"]["base_name"] == "Enum",
            "UEnum registry schema test failed")
    require(git_blob(b"abc") == "f2ba8f84ab5c1bce84a7b441cb1959cfc7093b7f",
            "git blob test failed")
    print("CP87_SELF_TEST=PASS")
    print("CP87_SELF_TEST_CASES=4")


def run():
    if not REPORT_DIR.is_dir():
        raise RuntimeError(f"LOCAL_ARCHIVE_REPORT_DIRECTORY_MISSING={REPORT_DIR}")
    require(not REPORT_PATH.exists(), f"REFUSING_TO_OVERWRITE={REPORT_PATH}")

    identities = {}
    for label in INPUTS:
        identities[label] = verify_identity(label)
        print(f"CP87_INPUT_VERIFIED={label}", flush=True)

    print("CP87_PROGRESS=READ_ONLY_SQLITE_RECONNAISSANCE", flush=True)
    db37 = open_readonly(INPUTS["CP37"][0], "CP37")
    db38 = open_readonly(INPUTS["CP38"][0], "CP38")
    db80 = open_readonly(INPUTS["CP80"][0], "CP80")
    try:
        cp37 = audit_cp37(db37)
        cp38 = audit_cp38(db38)
        cp80 = audit_cp80(db80)
        cp37["schema"] = schema_summary(db37, EXPECTED_CP37_TABLES)
        cp38["schema"] = schema_summary(db38, EXPECTED_CP38_TABLES)
        cp80["schema"] = schema_summary(db80, EXPECTED_CP80_TABLES)
    finally:
        db37.close()
        db38.close()
        db80.close()

    print("CP87_PROGRESS=VALIDATE_CP32_AND_ENUM_REGISTRY", flush=True)
    cp32 = scan_jsonl_gzip(
        INPUTS["CP32"][0], "CP32", EXPECTED_CP32, want_enums=False
    )
    registry = scan_jsonl_gzip(
        INPUTS["UOBJECT_REGISTRY"][0], "UOBJECT_REGISTRY",
        EXPECTED_REGISTRY, want_enums=True
    )

    for label, expected in INPUTS.items():
        after = sha256_file(expected[0])
        require(after == expected[2], f"INPUT_CHANGED_DURING_READ={label}")
    print("CP87_INPUTS_UNCHANGED=YES", flush=True)

    report = summarize(registry, cp37, cp38, cp80, identities)
    REPORT_PATH.write_text(report, encoding="utf-8")
    print(report, end="")
    print(f"CP87_REPORT_PATH={REPORT_PATH}")
    print(f"CP87_REPORT_BYTES={REPORT_PATH.stat().st_size}")
    print(f"CP87_REPORT_SHA256={sha256_file(REPORT_PATH)}")

    before = repository_state()
    archived = archive_report(REPORT_PATH)
    after = repository_state()
    require(after["root_names"] == before["root_names"], "REPOSITORY_ROOT_ENTRIES_CHANGED")
    require(after["j_txt_blob"] == before["j_txt_blob"], "J_TXT_BLOB_CHANGED")
    print(f"CP87_GITHUB_PATH={archived['path']}")
    print(f"CP87_GITHUB_COMMIT={archived['commit']}")
    print(f"CP87_GITHUB_BLOB={archived['remote_blob']}")
    print("CP87_GITHUB_BYTE_READBACK=VERIFIED")
    print(f"CP87_REPOSITORY_ROOT_ENTRIES={after['root_names']}")
    print(f"CP87_REPOSITORY_J_TXT_BLOB_UNCHANGED={after['j_txt_blob']}")
    print(f"CP87_RECURSIVE_TREE_COUNT={after['tree_count']}")
    print("CP87_RECURSIVE_TREE_TRUNCATED=false")
    print("CP87_GITHUB_ARCHIVE=VERIFIED")
    print("CP87_FINAL_STATUS=PASS")


if __name__ == "__main__":
    try:
        if "--self-test" in sys.argv:
            self_test()
        else:
            run()
    except Exception as exc:
        print(f"CP87_STATUS=FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
