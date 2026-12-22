#!/usr/bin/env python3
import argparse
import collections
import hashlib
import importlib.util
import json
import sys
import traceback
from pathlib import Path

CP37_BYTES = 998_715_392
CP37_SHA256 = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP38_BYTES = 53_800_960
CP38_SHA256 = "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd"
CP37_EXPECTED_COUNTS = {"sdk_type": 40_639, "sdk_field": 132_274, "sdk_property_ref": 234_149}
CP38_EXPECTED_COUNTS = {"sdk_nested_ffield": 10_784, "sdk_nested_ffield_relation": 10_784}
EXPECTED_UFUNCTION_ROWS = 23_141
EXPECTED_REPNOTIFY_ROWS = 80
RUN_TAG = "UNSET"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def load_cp66(path):
    path = Path(path).expanduser()
    require(path.is_file(), f"Pinned CP66 dependency missing: {path}")
    spec = importlib.util.spec_from_file_location("sp_cp66_pinned_dependency", path)
    require(spec is not None and spec.loader is not None, "Unable to load pinned CP66 dependency")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build_mapping_row(field, owner_address, owner_resolution, pair, matches,
                      type_by_address, super_by_address, cp66):
    owner = type_by_address.get(owner_address) if owner_address is not None else None
    ancestry = cp66.owner_ancestry(owner_address, super_by_address) if owner else []
    direct = [item for item in matches if owner_address is not None and item["outer"] == owner_address]
    inherited = [item for item in matches if item["outer"] in ancestry[1:]]
    other = [item for item in matches if item["outer"] not in ancestry]
    match_records = []
    for item in matches:
        outer = type_by_address.get(item["outer"]) if item["outer"] else None
        match_records.append({
            "ufunction_address": item["address"],
            "ufunction_name": item["name"],
            "ufunction_object_class": item["object_class"],
            "ufunction_outer": item["outer"],
            "ufunction_outer_name": outer["name"] if outer else None,
            "ufunction_outer_object_class": outer["object_class"] if outer else None,
        })
    if owner is None:
        resolution = "OWNER_UNRESOLVED"
    elif len(direct) > 1:
        resolution = "DIRECT_OWNER_EXACT_PAIR_AMBIGUOUS"
    elif len(direct) == 1 and len(matches) == 1:
        resolution = "DIRECT_OWNER_EXACT_PAIR_UNIQUE"
    elif len(direct) == 1:
        resolution = "DIRECT_OWNER_EXACT_PAIR_UNIQUE_WITH_OTHER_OUTER_MATCHES"
    elif inherited:
        resolution = "INHERITED_OWNER_EXACT_PAIR"
    elif matches:
        resolution = "EXACT_PAIR_MATCH_OTHER_OUTER"
    else:
        resolution = "NO_EXPORTED_UFUNCTION_EXACT_PAIR"

    return {
        "field_source": field["source"],
        "field_address": field["address"],
        "field_name": field["name"],
        "field_class": field["class"],
        "field_immediate_owner_ref": field["immediate_owner"],
        "field_owner_tag": field["owner_tag"],
        "canonical_owner_resolution": owner_resolution,
        "canonical_owner_address": owner_address,
        "canonical_owner_name": owner["name"] if owner else None,
        "canonical_owner_object_class": owner["object_class"] if owner else None,
        "canonical_owner_source_category": owner["source_category"] if owner else None,
        "canonical_owner_super_struct_ref": owner["super_struct_ref"] if owner else None,
        "repnotify_qword_raw": f"0x{field['qword']:016X}",
        "fname_entry_id_word_raw": f"0x{pair[0]:08X}",
        "fname_second_word_raw_uninterpreted": f"0x{pair[1]:08X}",
        "exact_pair_match_multiplicity": len(matches),
        "direct_owner_match_multiplicity": len(direct),
        "inherited_owner_match_multiplicity": len(inherited),
        "other_outer_match_multiplicity": len(other),
        "resolution": resolution,
        "exact_pair_ufunction_matches": match_records,
    }


def count_unique_direct_owner_rows(mapping_rows):
    return sum(
        item.get("canonical_owner_address") is not None
        and item.get("direct_owner_match_multiplicity") == 1
        for item in mapping_rows
    )


def repeated_direct_owner_targets(mapping_rows):
    counts = collections.Counter(
        match["ufunction_address"]
        for item in mapping_rows
        for match in item["exact_pair_ufunction_matches"]
        if item.get("canonical_owner_address") is not None
        and match["ufunction_outer"] == item["canonical_owner_address"]
    )
    return {address: count for address, count in sorted(counts.items()) if count > 1}


def normalize_database_path(path):
    """Normalize CLI or API path inputs before calling CP66 path-based helpers."""
    return Path(path).expanduser()


def audit(cp66, cp37_path, cp38_path, report_path, rows_path):
    cp37_path = normalize_database_path(cp37_path)
    cp38_path = normalize_database_path(cp38_path)
    cp66.verify_input(cp37_path, CP37_BYTES, CP37_SHA256, "CP37")
    cp66.verify_input(cp38_path, CP38_BYTES, CP38_SHA256, "CP38")
    db37, cp37_path = cp66.open_readonly(cp37_path, "CP37")
    db38, cp38_path = cp66.open_readonly(cp38_path, "CP38")
    try:
        manifest37, counts37 = cp66.load_manifest(db37, "CP37")
        manifest38, counts38 = cp66.load_manifest(db38, "CP38")
        require(counts37 == CP37_EXPECTED_COUNTS, f"CP37 counts changed: {counts37!r}")
        require(counts38 == CP38_EXPECTED_COUNTS, f"CP38 counts changed: {counts38!r}")

        cp66.verify_table_columns(db37, "sdk_type", [
            "address", "name", "object_class", "source_category", "super_struct_ref",
            "properties_size_candidate", "source_metadata_json",
        ], "CP37 sdk_type")
        cp66.verify_table_columns(db37, "sdk_field", [
            "address", "field_name", "field_class", "owner_type_ref", "next_field_ref",
            "element_size_candidate", "value_34_raw", "flags_38_raw_candidate",
            "value_40_raw", "offset_internal_candidate", "source_metadata_json",
        ], "CP37 sdk_field")
        cp66.verify_table_columns(db38, "sdk_nested_ffield", [
            "address", "field_name", "field_class", "owner_parent_field_ref", "next_field_ref",
            "owner_tag", "name_match", "source_metadata_json",
        ], "CP38 sdk_nested_ffield")
        cp66.verify_table_columns(db38, "sdk_nested_ffield_relation", [
            "parent_field_ref", "slot_offset", "nested_field_ref", "parent_field_name",
            "parent_field_class", "nested_field_name", "nested_field_class",
            "name_rule_expected", "name_rule_match", "validation_status",
        ], "CP38 sdk_nested_ffield_relation")

        type_rows = db37.execute(
            "SELECT address,name,object_class,source_category,super_struct_ref,source_metadata_json "
            "FROM sdk_type ORDER BY address"
        ).fetchall()
        field_rows = db37.execute(
            "SELECT address,field_name,field_class,owner_type_ref,flags_38_raw_candidate,source_metadata_json "
            "FROM sdk_field ORDER BY address"
        ).fetchall()
        nested_rows = db38.execute(
            "SELECT address,field_name,field_class,owner_parent_field_ref,owner_tag,source_metadata_json "
            "FROM sdk_nested_ffield ORDER BY address"
        ).fetchall()
        relations = db38.execute(
            "SELECT parent_field_ref,slot_offset,nested_field_ref,validation_status "
            "FROM sdk_nested_ffield_relation ORDER BY parent_field_ref,slot_offset"
        ).fetchall()
        require(len(type_rows) == CP37_EXPECTED_COUNTS["sdk_type"], "sdk_type row count mismatch")
        require(len(field_rows) == CP37_EXPECTED_COUNTS["sdk_field"], "sdk_field row count mismatch")
        require(len(nested_rows) == CP38_EXPECTED_COUNTS["sdk_nested_ffield"], "nested FField count mismatch")
        require(len(relations) == CP38_EXPECTED_COUNTS["sdk_nested_ffield_relation"],
                "nested relation count mismatch")

        type_by_address = {}
        super_by_address = {}
        functions_by_pair = collections.defaultdict(list)
        ufunction_count = 0
        for row in type_rows:
            address = row["address"]
            require(address not in type_by_address, f"Duplicate sdk_type address: {address}")
            meta = cp66.json_dict(row["source_metadata_json"], f"sdk_type {address}")
            raw_header = cp66.bytes_from_hex(meta.get("raw_header_hex"),
                                             f"sdk_type header {address}", 0x60)
            pair = cp66.fname_pair(raw_header, 0x18, f"sdk_type {address}")
            outer_meta = meta.get("outer")
            outer = None
            if isinstance(outer_meta, dict) and outer_meta.get("address") is not None:
                outer = str(outer_meta["address"])
            super_ref = row["super_struct_ref"]
            super_by_address[address] = super_ref
            item = {
                "address": address,
                "name": row["name"],
                "object_class": row["object_class"],
                "source_category": row["source_category"],
                "super_struct_ref": super_ref,
                "outer": outer,
                "name_pair": pair,
            }
            type_by_address[address] = item
            if row["source_category"] == "UFUNCTION":
                ufunction_count += 1
                functions_by_pair[pair].append(item)
        require(ufunction_count == EXPECTED_UFUNCTION_ROWS,
                f"Exported UFunction population changed: {ufunction_count}")

        canonical_owner = {}
        nested_parent = {}
        all_nonzero = []
        flagged_addresses = set()
        name_header_validated = 0
        net_without_repnotify = 0
        for row in field_rows:
            address = row["address"]
            meta = cp66.json_dict(row["source_metadata_json"], f"canonical FField {address}")
            cp66.validate_field_header(meta, row["field_class"], address, nested=False)
            name_header_validated += 1
            owner = row["owner_type_ref"]
            require(owner in type_by_address, f"Canonical owner missing for {address}: {owner}")
            require(address not in canonical_owner, f"Duplicate canonical FField address: {address}")
            canonical_owner[address] = owner
            qword, extension = cp66.read_repnotify_qword(meta, address, nested=False)
            flags = cp66.parse_int(row["flags_38_raw_candidate"], f"canonical flags {address}")
            raw_flags = int.from_bytes(extension[0x08:0x10], "little")
            require(flags == raw_flags, f"Canonical +0x38 flags mismatch at {address}")
            repnotify = bool(flags & cp66.REP_NOTIFY_MASK)
            net = bool(flags & cp66.CPF_NET_MASK)
            if repnotify:
                flagged_addresses.add(address)
            if net and not repnotify:
                net_without_repnotify += 1
            if qword:
                require(repnotify, f"Nonzero +0x68 without CPF_RepNotify at {address}")
                all_nonzero.append({
                    "source": "CP37_CANONICAL",
                    "address": address,
                    "name": row["field_name"],
                    "class": row["field_class"],
                    "immediate_owner": owner,
                    "owner_tag": None,
                    "qword": qword,
                    "owner_resolution": "CANONICAL_OWNER",
                })
            else:
                require(not repnotify, f"CPF_RepNotify with zero +0x68 at {address}")

        for row in nested_rows:
            address = row["address"]
            meta = cp66.json_dict(row["source_metadata_json"], f"nested FField {address}")
            cp66.validate_field_header(meta, row["field_class"], address, nested=True)
            name_header_validated += 1
            require(row["owner_tag"] == 0, f"Nested Owner tag is not zero at {address}")
            require(address not in nested_parent, f"Duplicate nested FField address: {address}")
            nested_parent[address] = row["owner_parent_field_ref"]
            qword, extension = cp66.read_repnotify_qword(meta, address, nested=True)
            flags = int.from_bytes(extension[0x08:0x10], "little")
            repnotify = bool(flags & cp66.REP_NOTIFY_MASK)
            net = bool(flags & cp66.CPF_NET_MASK)
            if repnotify:
                flagged_addresses.add(address)
            if net and not repnotify:
                net_without_repnotify += 1
            if qword:
                require(repnotify, f"Nested nonzero +0x68 without CPF_RepNotify at {address}")
                all_nonzero.append({
                    "source": "CP38_NESTED",
                    "address": address,
                    "name": row["field_name"],
                    "class": row["field_class"],
                    "immediate_owner": row["owner_parent_field_ref"],
                    "owner_tag": row["owner_tag"],
                    "qword": qword,
                    "owner_resolution": "PENDING",
                })
            else:
                require(not repnotify, f"Nested CPF_RepNotify with zero +0x68 at {address}")

        require(name_header_validated == len(field_rows) + len(nested_rows),
                "FField header-name validation population mismatch")
        require(set(canonical_owner).isdisjoint(set(nested_parent)),
                "Canonical and nested FField address sets overlap")

        relation_children = set()
        relation_keys = set()
        for rel in relations:
            key = (rel["parent_field_ref"], rel["slot_offset"])
            require(key not in relation_keys, f"Duplicate CP38 relation: {key!r}")
            relation_keys.add(key)
            require(rel["validation_status"] == "FFIELD_SIGNATURE_AND_OWNER_TAG0_PARENT_VERIFIED",
                    f"CP38 relation status changed at {key!r}")
            child = rel["nested_field_ref"]
            require(nested_parent.get(child) == rel["parent_field_ref"],
                    f"CP38 relation parent mismatch at {key!r}")
            relation_children.add(child)
        require(relation_children == set(nested_parent),
                "CP38 relation child set does not equal nested field set")

        for record in all_nonzero:
            if record["source"] == "CP38_NESTED":
                owner, status = cp66.resolve_root_owner(
                    record["address"], canonical_owner, nested_parent
                )
                record["canonical_owner"] = owner
                record["owner_resolution"] = status
            else:
                record["canonical_owner"] = record["immediate_owner"]

        flagged_nonzero_addresses = {item["address"] for item in all_nonzero}
        require(flagged_addresses == flagged_nonzero_addresses,
                "CPF_RepNotify and nonzero +0x68 address sets differ")
        require(len(all_nonzero) == EXPECTED_REPNOTIFY_ROWS,
                f"Nonzero +0x68 population changed: {len(all_nonzero)}")

        mapping_rows = []
        for record in all_nonzero:
            owner_address = record.get("canonical_owner")
            pair = cp66.struct_pair(record["qword"].to_bytes(8, "little"))
            matches = functions_by_pair.get(pair, [])
            field = {
                "source": record["source"],
                "address": record["address"],
                "name": record["name"],
                "class": record["class"],
                "immediate_owner": record["immediate_owner"],
                "owner_tag": record["owner_tag"],
                "qword": record["qword"],
            }
            mapping_rows.append(build_mapping_row(
                field, owner_address, record["owner_resolution"], pair, matches,
                type_by_address, super_by_address, cp66
            ))
        mapping_rows.sort(key=lambda item: (item["field_address"], item["field_source"]))
        require(len(mapping_rows) == EXPECTED_REPNOTIFY_ROWS,
                "CP67 mapping row count mismatch")
        require(len({item["field_address"] for item in mapping_rows}) == len(mapping_rows),
                "Duplicate field address in CP67 mapping export")

        resolution_counts = collections.Counter(item["resolution"] for item in mapping_rows)
        exact_pair_histogram = collections.Counter(
            item["exact_pair_match_multiplicity"] for item in mapping_rows
        )
        direct_histogram = collections.Counter(
            item["direct_owner_match_multiplicity"] for item in mapping_rows
        )
        reused_targets = repeated_direct_owner_targets(mapping_rows)
        unique_direct_rows = count_unique_direct_owner_rows(mapping_rows)
        rows_with_global_pair_collisions = sum(
            item["exact_pair_match_multiplicity"] > 1 for item in mapping_rows
        )
        rows_with_unique_owner_and_global_collisions = sum(
            item["exact_pair_match_multiplicity"] > 1
            and item["direct_owner_match_multiplicity"] == 1
            for item in mapping_rows
        )
        report_status = (
            "CP67_MAPPING_GATE_PASS"
            if unique_direct_rows == EXPECTED_REPNOTIFY_ROWS
            else "CP67_MAPPING_GATE_REVIEW_REQUIRED"
        )

        repnotify_offset_status = (
            "CONFIRMED_IN_CAPTURED_BUILD"
            if report_status == "CP67_MAPPING_GATE_PASS"
            else "SUPPORTED_NOT_PROMOTED"
        )

        report_path = Path(report_path)
        rows_path = Path(rows_path)
        require(not report_path.exists(), f"Refusing to overwrite report: {report_path}")
        require(not rows_path.exists(), f"Refusing to overwrite rows file: {rows_path}")
        rows_text = "".join(
            json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
            for item in mapping_rows
        )
        rows_path.parent.mkdir(parents=True, exist_ok=True)
        rows_path.write_text(rows_text, encoding="utf-8")
        rows_bytes = rows_path.read_bytes()
        rows_hash = hashlib.sha256(rows_bytes).hexdigest()

        report = [
            "SILVER PALACE FPROPERTY +0x68 REPNOTIFY FNAME ROW MAPPING EXPORT — CP67",
            f"CP67_TAG={RUN_TAG}",
            "ROADMAP_ITEM=2_FField_FProperty",
            "SCOPE=READ_ONLY_CP37_CP38_SQLITE_ONLY",
            "CORE_READS=0",
            "NEW_CORE_CAPTURE=NO",
            "LIVE_PROCESS_ACCESS=NO",
            "IDA_ACCESS=NO",
            "GAME_MEMORY_WRITES=NO",
            "DATABASE_WRITES=NO",
            f"CP37_SCHEMA={manifest37['schema_version']}",
            f"CP37_BYTES={CP37_BYTES}",
            f"CP37_SHA256={CP37_SHA256}",
            f"CP37_COUNTS={counts37!r}",
            f"CP38_SCHEMA={manifest38['schema_version']}",
            f"CP38_BYTES={CP38_BYTES}",
            f"CP38_SHA256={CP38_SHA256}",
            f"CP38_COUNTS={counts38!r}",
            "",
            "SOURCE_AND_MATCH_CONTRACT",
            "CP66 source dependency is pinned by the runner to its immutable commit and Git blob.",
            "Every +0x68 value is retained as a raw 64-bit qword and split into two raw little-endian uint32 words.",
            "UFunction identity matching compares BOTH uint32 words exactly against the raw UObject FName pair at +0x18.",
            "Direct owner means the exported UFunction Outer address equals the canonical CP37 sdk_type owner address.",
            "No FName second-word semantic name, full FNamePool decoding, FunctionFlags, ParmsSize or UFunction physical layout is inferred.",
            "",
            "POPULATION_GATES",
            f"CANONICAL_FFIELDS={len(field_rows)}",
            f"NESTED_FFIELDS={len(nested_rows)}",
            f"TOTAL_FFIELDS={len(field_rows) + len(nested_rows)}",
            f"FFIELD_NAME_HEADER_VALIDATED={name_header_validated}",
            f"CP38_VALIDATED_RELATION_ROWS={len(relations)}",
            f"EXPORTED_UFUNCTION_ROWS={ufunction_count}",
            f"CPF_REPNOTIFY_ADDRESS_COUNT={len(flagged_addresses)}",
            f"NONZERO_PLUS_0X68_ROWS={len(all_nonzero)}",
            f"CPF_NET_WITHOUT_REPNOTIFY_ROWS={net_without_repnotify}",
            "",
            "ROW_EXPORT",
            f"ROWS_FILE={rows_path.name}",
            f"ROWS_COUNT={len(mapping_rows)}",
            f"ROWS_BYTES={len(rows_bytes)}",
            f"ROWS_SHA256={rows_hash}",
            f"ROWS_FORMAT=JSONL_ONE_OBJECT_PER_FFIELD",
            f"ROWS_RESOLUTION_HISTOGRAM={dict(sorted(resolution_counts.items()))!r}",
            f"EXACT_PAIR_MULTIPLICITY_HISTOGRAM={dict(sorted(exact_pair_histogram.items()))!r}",
            f"DIRECT_OWNER_MULTIPLICITY_HISTOGRAM={dict(sorted(direct_histogram.items()))!r}",
            f"UNIQUE_DIRECT_OWNER_ROWS={unique_direct_rows}",
            f"ROWS_WITH_GLOBAL_PAIR_COLLISIONS={rows_with_global_pair_collisions}",
            f"ROWS_WITH_UNIQUE_OWNER_AND_GLOBAL_COLLISIONS={rows_with_unique_owner_and_global_collisions}",
            f"REUSED_DIRECT_OWNER_UFUNCTION_TARGETS={reused_targets!r}",
            "",
            "ROW_SUMMARY",
        ]
        for item in mapping_rows:
            report.append(
                f"{item['field_address']} | {item['field_source']} | {item['field_class']} "
                f"| {item['field_name']} | owner={item['canonical_owner_address']} "
                f"| RepNotifyRaw={item['repnotify_qword_raw']} "
                f"| FNameRaw=({item['fname_entry_id_word_raw']},{item['fname_second_word_raw_uninterpreted']}) "
                f"| exact={item['exact_pair_match_multiplicity']} "
                f"| direct={item['direct_owner_match_multiplicity']} "
                f"| result={item['resolution']}"
            )
        report.extend([
            "",
            "ASSESSMENT",
            "The JSONL file is the authoritative row-level export; each row retains all exact-pair UFunction matches and their Outer identities.",
            "A gate pass means all 80 rows have exactly one complete-pair UFunction match whose Outer equals the canonical property owner; same-name matches under other Outers are retained but do not make the owner-scoped mapping ambiguous.",
            "The complete 80-row owner-scoped review supports the captured-build member identification; it does not validate the rest of FProperty.",
            f"REPNOTIFYFUNC_OFFSET_STATUS={repnotify_offset_status}",
            "FNAME_SECOND_WORD_STATUS=RAW_UNINTERPRETED",
            "FNAMEPOOL_FULL_LAYOUT_STATUS=NOT_VALIDATED",
            "FPropertyLayoutValidated=NO",
            "UFUNCTION_STAGE_STARTED=NO",
            f"CP67_STATUS={report_status}",
        ])
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text("\n".join(report) + "\n", encoding="utf-8")
        print(f"CP67_CANONICAL_FFIELDS={len(field_rows)}")
        print(f"CP67_NESTED_FFIELDS={len(nested_rows)}")
        print(f"CP67_EXPORTED_UFUNCTION_ROWS={ufunction_count}")
        print(f"CP67_REPNOTIFY_ROWS={len(mapping_rows)}")
        print(f"CP67_UNIQUE_DIRECT_OWNER_ROWS={unique_direct_rows}")
        print(f"CP67_RESOLUTION_HISTOGRAM={dict(sorted(resolution_counts.items()))!r}")
        print(f"CP67_EXACT_PAIR_MULTIPLICITY_HISTOGRAM={dict(sorted(exact_pair_histogram.items()))!r}")
        print(f"CP67_DIRECT_OWNER_MULTIPLICITY_HISTOGRAM={dict(sorted(direct_histogram.items()))!r}")
        print(f"CP67_ROWS_WITH_GLOBAL_PAIR_COLLISIONS={rows_with_global_pair_collisions}")
        print(f"CP67_ROWS_WITH_UNIQUE_OWNER_AND_GLOBAL_COLLISIONS={rows_with_unique_owner_and_global_collisions}")
        print(f"CP67_REUSED_DIRECT_OWNER_UFUNCTION_TARGETS={reused_targets!r}")
        print(f"CP67_ROWS_FILE={rows_path}")
        print(f"CP67_ROWS_SHA256={rows_hash}")
        print(f"CP67_REPORT={report_path}")
        print(f"CP67_REPNOTIFYFUNC_OFFSET_STATUS={repnotify_offset_status}")
        print(f"CP67_STATUS={report_status}")
        return 0 if report_status == "CP67_MAPPING_GATE_PASS" else 1
    finally:
        db37.close()
        db38.close()


def self_test():
    tests = 0
    path_probe = normalize_database_path("~/cp67-path-self-test.sqlite")
    require(isinstance(path_probe, Path) and path_probe == Path.home() / "cp67-path-self-test.sqlite",
            "CLI string paths normalize to expanded pathlib.Path")
    tests += 1

    pair = (0x12345678, 0x90ABCDEF)
    qword = int.from_bytes(bytes.fromhex("78563412EFCDAB90"), "little")
    require((qword & 0xFFFFFFFF, qword >> 32) == pair, "raw FName pair unpack")
    tests += 1

    owner = {"address": "0x100", "name": "AMyActor", "object_class": "UClass",
             "source_category": "UCLASS", "super_struct_ref": None}
    function = {"address": "0x500", "name": "OnRep_Value", "object_class": "UFunction",
                "source_category": "UFUNCTION", "outer": "0x100"}
    types = {"0x100": owner}
    supers = {"0x100": None}
    field = {"source": "CP37_CANONICAL", "address": "0x900", "name": "Value",
             "class": "IntProperty", "immediate_owner": "0x100", "owner_tag": None,
             "qword": qword}
    row = build_mapping_row(field, "0x100", "CANONICAL_OWNER", pair, [function],
                            types, supers, FakeCP66)
    require(row["resolution"] == "DIRECT_OWNER_EXACT_PAIR_UNIQUE", "unique direct-owner match")
    require(row["exact_pair_match_multiplicity"] == 1 and
            row["direct_owner_match_multiplicity"] == 1, "unique match multiplicities")
    tests += 1

    duplicate = dict(function, address="0x501")
    row = build_mapping_row(field, "0x100", "CANONICAL_OWNER", pair,
                            [function, duplicate], types, supers, FakeCP66)
    require(row["resolution"] == "DIRECT_OWNER_EXACT_PAIR_AMBIGUOUS" and
            row["exact_pair_match_multiplicity"] == 2, "duplicate exact-pair ambiguity")
    tests += 1

    no_match = build_mapping_row(field, "0x100", "CANONICAL_OWNER", pair, [],
                                 types, supers, FakeCP66)
    require(no_match["resolution"] == "NO_EXPORTED_UFUNCTION_EXACT_PAIR",
            "missing exact-pair target")
    tests += 1

    wrong_outer = dict(function, outer="0x200")
    row = build_mapping_row(field, "0x100", "CANONICAL_OWNER", pair,
                            [wrong_outer], types, supers, FakeCP66)
    require(row["resolution"] == "EXACT_PAIR_MATCH_OTHER_OUTER" and
            row["other_outer_match_multiplicity"] == 1, "exact pair with unrelated Outer")
    tests += 1

    global_functions = []
    collision_types = {}
    collision_supers = {}
    collision_rows = []
    for index in range(5):
        owner_address = f"0x{0x100 + index:X}"
        collision_types[owner_address] = {
            "address": owner_address, "name": f"Owner{index}",
            "object_class": "UClass", "source_category": "UCLASS",
            "super_struct_ref": None,
        }
        collision_supers[owner_address] = None
        global_functions.append({
            "address": f"0x{0x500 + index:X}",
            "name": "OnRep_bEnabled", "object_class": "UFunction",
            "source_category": "UFUNCTION", "outer": owner_address,
        })
    for index, direct_function in enumerate(global_functions):
        owner_address = f"0x{0x100 + index:X}"
        collision_field = dict(field, address=f"0x{0x900 + index:X}")
        row = build_mapping_row(
            collision_field, owner_address, "CANONICAL_OWNER", pair,
            global_functions, collision_types, collision_supers, FakeCP66
        )
        collision_rows.append(row)
        require(
            row["resolution"] == "DIRECT_OWNER_EXACT_PAIR_UNIQUE_WITH_OTHER_OUTER_MATCHES"
            and row["exact_pair_match_multiplicity"] == 5
            and row["direct_owner_match_multiplicity"] == 1
            and row["other_outer_match_multiplicity"] == 4,
            "same FName across five classes must resolve uniquely by direct Outer",
        )
    require(count_unique_direct_owner_rows(collision_rows) == 5,
            "five global name collisions still produce five unique owner matches")
    require(repeated_direct_owner_targets(collision_rows) == {},
            "cross-class same-name functions are not counted as reused direct targets")

    repeated_owner_fields = [
        dict(collision_rows[0], field_address="0xA00"),
        dict(collision_rows[0], field_address="0xA10"),
    ]
    require(
        repeated_direct_owner_targets(repeated_owner_fields) == {"0x500": 2},
        "actual direct-owner function reused by two fields is counted",
    )
    tests += 1

    nested = dict(field, source="CP38_NESTED", immediate_owner="0xA00",
                  owner_tag=0, address="0xA10")
    row = build_mapping_row(nested, "0x100", "CANONICAL_OWNER", pair, [function],
                            types, supers, FakeCP66)
    require(row["field_source"] == "CP38_NESTED" and
            row["canonical_owner_address"] == "0x100", "nested field canonical owner export")
    tests += 1

    unknown_owner = build_mapping_row(field, None, "PARENT_CYCLE", pair, [function],
                                      types, supers, FakeCP66)
    require(unknown_owner["resolution"] == "OWNER_UNRESOLVED" and
            unknown_owner["canonical_owner_name"] is None, "unresolved nested owner retained")
    tests += 1

    encoded = json.dumps(row, sort_keys=True)
    require(json.loads(encoded)["fname_second_word_raw_uninterpreted"] == "0x90ABCDEF",
            "JSON row round-trip keeps raw second word")
    tests += 1

    require(build_mapping_row(field, "0x100", "CANONICAL_OWNER", pair,
                              [function], types, supers, FakeCP66)["exact_pair_ufunction_matches"][0]
            ["ufunction_outer"] == "0x100", "UFunction Outer retained exactly")
    tests += 1

    print("CP67_SELF_TEST=PASS")
    print(f"CP67_SELF_TEST_CASES={tests}")
    print("CP67_SELF_TEST_NEGATIVE_CASES=3")
    return 0


class FakeCP66:
    @staticmethod
    def owner_ancestry(owner_address, super_by_address):
        result = []
        visited = set()
        current = owner_address
        for _ in range(128):
            if current is None or current in visited:
                break
            visited.add(current)
            result.append(current)
            current = super_by_address.get(current)
        return result


def main():
    global RUN_TAG
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        return self_test()
    parser = argparse.ArgumentParser()
    parser.add_argument("--cp66-source", required=True)
    parser.add_argument("--cp37-db", default=str(
        Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"
    ))
    parser.add_argument("--cp38-db", default=str(
        Path.home() / "SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite"
    ))
    parser.add_argument("--report", required=True)
    parser.add_argument("--rows", required=True)
    parser.add_argument("--tag", required=True)
    args = parser.parse_args()
    RUN_TAG = args.tag
    try:
        return audit(load_cp66(args.cp66_source), args.cp37_db, args.cp38_db,
                     args.report, args.rows)
    except Exception as exc:
        print(f"CP67_AUDIT_ERROR={type(exc).__name__}: {exc}")
        for line in traceback.format_exc().rstrip().splitlines():
            print(line)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
