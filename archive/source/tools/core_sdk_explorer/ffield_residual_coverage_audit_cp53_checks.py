from ffield_residual_coverage_audit_cp53_schema import *

def audit_typed_references(db37, fields_by_addr):
    type_addresses = {row["address"] for row in db37.execute("SELECT address FROM sdk_type")}
    ref_rows = db37.execute("SELECT source_field_ref,source_field_name,source_field_class,slot_offset,relation_kind,target_address,target_kind,target_name,target_class,target_export_status,validation_status,raw_target_status,target_owner_ref,target_owner_relation FROM sdk_property_ref ORDER BY source_field_ref,slot_offset").fetchall()
    by_source_slot = {}
    relation_counts = collections.Counter()
    relation_targets = collections.Counter()
    failures = []
    for row in ref_rows:
        source = row["source_field_ref"]
        slot = row["slot_offset"]
        key = (source, slot)
        require(key not in by_source_slot, f"Duplicate property ref {key}")
        by_source_slot[key] = row
        relation_counts[(row["source_field_class"], slot, row["relation_kind"])] += 1
        relation_targets[(row["source_field_class"], slot, row["relation_kind"], row["target_kind"], row["target_class"], row["target_export_status"], row["validation_status"], row["raw_target_status"])] += 1
        field = fields_by_addr.get(source)
        if field is None:
            failures.append((source, slot, "SOURCE_FIELD_NOT_FOUND"))
            continue
        if field["field_class"] != row["source_field_class"] or field["field_name"] != row["source_field_name"]:
            failures.append((source, slot, "SOURCE_METADATA_MISMATCH"))
        metadata = field["metadata"]
        raw_pointer = pointer_value(metadata, slot)
        target_address = address(row["target_address"], "sdk_property_ref.target_address")
        if raw_pointer != target_address:
            failures.append((source, slot, "RAW_POINTER_MISMATCH"))
        item = candidate_target(metadata, slot)
        if item is None:
            failures.append((source, slot, "CANDIDATE_TARGET_ROW_MISSING"))
        else:
            if item.get("target_status") != row["raw_target_status"]:
                failures.append((source, slot, "RAW_TARGET_STATUS_MISMATCH"))
            target = item.get("target") or {}
            if target and target.get("address") != row["target_address"]:
                failures.append((source, slot, "CANDIDATE_TARGET_ADDRESS_MISMATCH"))
            if row["relation_kind"] == "PROPERTY_LINK_CANDIDATE":
                target_field = fields_by_addr.get(row["target_address"])
                if target_field is None:
                    failures.append((source, slot, "TARGET_FFIELD_NOT_IN_CANONICAL_INDEX"))
                elif target_field["field_class"] != row["target_class"] or target_field["field_name"] != row["target_name"] or target_field["owner_type_ref"] != row["target_owner_ref"]:
                    failures.append((source, slot, "TARGET_FFIELD_IDENTITY_OR_OWNER_MISMATCH"))
                if row["target_export_status"] != "CANONICAL_SDK_FIELD" or row["validation_status"] != "TARGET_IDENTITY_AND_OWNER_LINEAGE_VERIFIED" or row["raw_target_status"] != "KNOWN_FFIELD":
                    failures.append((source, slot, "PROPERTY_LINK_VALIDATION_STATUS_MISMATCH"))
            elif row["relation_kind"] == "REGISTRY_TYPE_REFERENCE":
                if target.get("object_class") != row["target_class"] or target.get("name") != row["target_name"]:
                    failures.append((source, slot, "TARGET_UOBJECT_IDENTITY_MISMATCH"))
                allowed = REGISTRY_TARGET_CLASSES.get((row["source_field_class"], slot), set())
                if row["target_class"] not in allowed:
                    failures.append((source, slot, "REGISTRY_TARGET_CLASS_NOT_ALLOWED"))
                expected_export = "REFLECTION_TYPE_EXPORTED" if row["target_address"] in type_addresses else "UOBJECT_REGISTRY_STUB_ONLY"
                if row["target_export_status"] != expected_export or row["validation_status"] != "UOBJECT_REGISTRY_TARGET_VERIFIED" or row["raw_target_status"] != "UOBJECT_REGISTRY_MATCH":
                    failures.append((source, slot, "REGISTRY_VALIDATION_STATUS_MISMATCH"))
            elif row["relation_kind"] == "NESTED_FFIELD_CHILD":
                if row["target_export_status"] != "NESTED_FFIELD_IDENTITY_NOT_IN_CP32" or row["validation_status"] != "NESTED_FFIELD_AND_OWNER_RELATION_VALIDATED_BY_CP19" or row["raw_target_status"] != "FILE_BACKED":
                    failures.append((source, slot, "NESTED_RELATION_STATUS_MISMATCH"))
        role = ROLE_FOR_RELATION.get(row["relation_kind"])
        if role and role not in ((item or {}).get("roles") or []):
            failures.append((source, slot, "CANDIDATE_ROLE_MISMATCH"))
    return ref_rows, by_source_slot, relation_counts, relation_targets, failures


def audit_expected_slot_coverage(fields, refs_by_key):
    populations = collections.Counter()
    failures = []
    for addr, field in fields.items():
        fc = field["field_class"]
        metadata = field["metadata"]
        expected = set(LINK_SLOTS) | set(REGISTRY_SLOTS.get(fc, ())) | set(NESTED_SLOTS.get(fc, ()))
        for slot in expected:
            pointer = pointer_value(metadata, slot)
            item = candidate_target(metadata, slot)
            relation = "PROPERTY_LINK_CANDIDATE" if slot in LINK_SLOTS else ("REGISTRY_TYPE_REFERENCE" if slot in REGISTRY_SLOTS.get(fc, ()) else "NESTED_FFIELD_CHILD")
            key = (addr, slot)
            populations[(fc, slot, relation, "NON_NULL" if pointer is not None else "NULL")] += 1
            row = refs_by_key.get(key)
            if pointer is None and row is not None:
                failures.append((addr, slot, "NULL_SLOT_HAS_TYPED_REFERENCE"))
            elif pointer is not None and row is None:
                failures.append((addr, slot, "NON_NULL_EXPECTED_RELATION_MISSING"))
            if item is None:
                failures.append((addr, slot, "EXPECTED_CANDIDATE_ROW_MISSING"))
            else:
                expected_status = "NULL" if pointer is None else ("KNOWN_FFIELD" if relation == "PROPERTY_LINK_CANDIDATE" else "UOBJECT_REGISTRY_MATCH" if relation == "REGISTRY_TYPE_REFERENCE" else "FILE_BACKED")
                if item.get("target_status") != expected_status:
                    failures.append((addr, slot, "CANDIDATE_TARGET_STATUS_INVALID"))
                if ROLE_FOR_RELATION[relation] not in (item.get("roles") or []):
                    failures.append((addr, slot, "EXPECTED_CANDIDATE_ROLE_MISSING"))
            if row is not None and row["relation_kind"] != relation:
                failures.append((addr, slot, "TYPED_RELATION_KIND_MISMATCH"))
    for slot, (nonnull, nulls) in EXPECTED_LINK_COUNTS.items():
        actual_nonnull = sum(v for (fc, off, rel, state), v in populations.items() if off == slot and rel == "PROPERTY_LINK_CANDIDATE" and state == "NON_NULL")
        actual_null = sum(v for (fc, off, rel, state), v in populations.items() if off == slot and rel == "PROPERTY_LINK_CANDIDATE" and state == "NULL")
        if (actual_nonnull, actual_null) != (nonnull, nulls):
            failures.append((slot, "LINK_POPULATION_MISMATCH", actual_nonnull, actual_null, nonnull, nulls))
    for key, (nonnull, nulls) in EXPECTED_REGISTRY_COUNTS.items():
        fc, slot = key
        actual_nonnull = populations[(fc, slot, "REGISTRY_TYPE_REFERENCE", "NON_NULL")]
        actual_null = populations[(fc, slot, "REGISTRY_TYPE_REFERENCE", "NULL")]
        if (actual_nonnull, actual_null) != (nonnull, nulls):
            failures.append((key, "REGISTRY_POPULATION_MISMATCH", actual_nonnull, actual_null, nonnull, nulls))
    return populations, failures


def audit_nested_relations(db37, db38, fields_by_addr):
    nested_rows = db38.execute("SELECT address,field_name,field_class,owner_parent_field_ref,next_field_ref,owner_tag,name_match,source_metadata_json FROM sdk_nested_ffield ORDER BY address").fetchall()
    relation_rows = db38.execute("SELECT parent_field_ref,slot_offset,nested_field_ref,parent_field_name,parent_field_class,nested_field_name,nested_field_class,name_rule_expected,name_rule_match,validation_status FROM sdk_nested_ffield_relation ORDER BY parent_field_ref,slot_offset").fetchall()
    nested_by_addr = {}
    for row in nested_rows:
        addr = row["address"]
        require(addr not in nested_by_addr, f"Duplicate nested field address {addr}")
        nested_by_addr[addr] = row
    nested_hist = collections.Counter(row["field_class"] for row in nested_rows)
    relation_summary = collections.Counter()
    child_classes = collections.Counter()
    failures = []
    seen_parents = set()
    relation_child_addresses = set()
    for rel in relation_rows:
        key = (rel["parent_field_ref"], rel["slot_offset"])
        require(key not in seen_parents, f"Duplicate nested relation {key}")
        seen_parents.add(key)
        parent = fields_by_addr.get(rel["parent_field_ref"])
        child = nested_by_addr.get(rel["nested_field_ref"])
        if parent is None or child is None:
            failures.append((key, "PARENT_OR_CHILD_MISSING"))
            continue
        relation_child_addresses.add(rel["nested_field_ref"])
        metadata = parent["metadata"]
        pointer = pointer_value(metadata, rel["slot_offset"])
        target = candidate_target(metadata, rel["slot_offset"])
        if pointer != address(rel["nested_field_ref"], "nested relation child"):
            failures.append((key, "PARENT_RAW_SLOT_MISMATCH"))
        if target is None or "NESTED_FFIELD_REFERENCE_CANDIDATE" not in (target.get("roles") or []):
            failures.append((key, "PARENT_CANDIDATE_ROLE_MISMATCH"))
        if parent["field_class"] != rel["parent_field_class"] or parent["field_name"] != rel["parent_field_name"]:
            failures.append((key, "PARENT_IDENTITY_MISMATCH"))
        if child["field_class"] != rel["nested_field_class"] or child["field_name"] != rel["nested_field_name"]:
            failures.append((key, "CHILD_IDENTITY_MISMATCH"))
        if child["owner_parent_field_ref"] != rel["parent_field_ref"] or child["owner_tag"] != 0:
            failures.append((key, "OWNER_PARENT_OR_TAG_MISMATCH"))
        md = parse_json(child["source_metadata_json"], f"nested metadata {child['address']}")
        if md.get("owner_parent_field_ref") != rel["parent_field_ref"]:
            failures.append((key, "SAVED_OWNER_PARENT_MISMATCH"))
        if rel["validation_status"] != "FFIELD_SIGNATURE_AND_OWNER_TAG0_PARENT_VERIFIED":
            failures.append((key, "NESTED_VALIDATION_STATUS_MISMATCH"))
        relation_summary[(rel["parent_field_class"], rel["slot_offset"], rel["nested_field_class"], bool(rel["name_rule_match"]))] += 1
        child_classes[(rel["parent_field_class"], rel["nested_field_class"])] += 1
    if relation_child_addresses != set(nested_by_addr):
        failures.append(("NESTED_CHILD_SET", f"RELATION_ONLY={len(relation_child_addresses-set(nested_by_addr))}; ROW_ONLY={len(set(nested_by_addr)-relation_child_addresses)}"))
    expected = collections.Counter({key: value for key, value in EXPECTED_NESTED.items()})
    actual = collections.Counter()
    for row in relation_rows:
        actual[(row["parent_field_class"], row["slot_offset"])] += 1
    for key, count in expected.items():
        if actual[key] != count:
            failures.append((key, f"EXPECTED_NESTED_COUNT_{count}_ACTUAL_{actual[key]}"))
    name_matches = collections.Counter()
    for row in relation_rows:
        if row["name_rule_match"]:
            name_matches[(row["parent_field_class"], row["slot_offset"])] += 1
    for key, count in EXPECTED_NAME_MATCHES.items():
        if name_matches[key] != count:
            failures.append((key, f"EXPECTED_NAME_MATCH_COUNT_{count}_ACTUAL_{name_matches[key]}"))
    return nested_rows, relation_rows, nested_hist, relation_summary, child_classes, failures


def audit_property_collector(db37, fields_by_addr):
    owners = db37.execute("SELECT address,name,object_class,source_category,super_struct_ref,properties_size_candidate,source_metadata_json FROM sdk_type WHERE name='PropertyCollector'").fetchall()
    require(len(owners) == 1, f"PropertyCollector identity count changed: {len(owners)}")
    owner = owners[0]
    require(owner["address"] == PROPERTY_COLLECTOR, f"PropertyCollector address mismatch: {owner['address']}")
    owner_meta = parse_json(owner["source_metadata_json"], "PropertyCollector metadata")
    children = [row for row in fields_by_addr.values() if row["owner_type_ref"] == owner["address"]]
    require(len(children) == 30, f"PropertyCollector child count changed: {len(children)}")
    child_by_addr = {row["address"]: row for row in children}
    child_info = owner_meta.get("child_properties") or {}
    head = address(child_info.get("head"), "PropertyCollector child head")
    cursor = head
    chain = []
    seen = set()
    chain_error = None
    while cursor is not None:
        key = addr_text(cursor)
        if key in seen:
            chain_error = f"CYCLE_AT_{key}"
            break
        seen.add(key)
        row = child_by_addr.get(key)
        if row is None:
            chain_error = f"CHAIN_TARGET_NOT_IN_OWNER_FIELDS_{key}"
            break
        chain.append(key)
        cursor = address(row["next_field_ref"], f"PropertyCollector Next {key}", allow_null=True)
    if chain_error is None and set(chain) != set(child_by_addr):
        missing = sorted(set(child_by_addr) - set(chain))
        chain_error = f"CHAIN_SET_MISMATCH_MISSING={missing}"
    class_counts = collections.Counter(row["field_class"] for row in children)
    all_names_none = all(row["field_name"] in (None, "None") for row in children)
    all_offsets_zero = all(row["offset_internal_candidate"] == 0 for row in children)
    max_end = max((row["offset_internal_candidate"] + row["element_size_candidate"] for row in children if row["offset_internal_candidate"] is not None and row["element_size_candidate"] is not None), default=None)
    refs = db37.execute("SELECT source_field_ref,slot_offset,relation_kind,target_address,target_kind,target_name,target_class,target_export_status,validation_status,raw_target_status FROM sdk_property_ref WHERE source_owner_type_ref=? ORDER BY source_field_ref,slot_offset", (owner["address"],)).fetchall()
    ref_counts = collections.Counter((row["relation_kind"], row["slot_offset"]) for row in refs)
    require(child_info.get("field_count") == len(children), "PropertyCollector child field_count metadata mismatch")
    return {
        "owner": owner, "metadata": owner_meta, "children": children, "class_counts": class_counts,
        "child_info": child_info, "chain": chain, "chain_error": chain_error,
        "all_names_none": all_names_none, "all_offsets_zero": all_offsets_zero,
        "max_end": max_end, "refs": refs, "ref_counts": ref_counts,
    }


def scalar_matrix(fields, nested_rows):
    canonical = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    for row in fields.values():
        for slot, key in SCALAR_KEYS.items():
            value = scalar_value(row["metadata"], slot)
            canonical[row["field_class"]][slot]["<NULL>" if value is None else value] += 1
    nested = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    for row in nested_rows:
        md = parse_json(row["source_metadata_json"], f"nested scalar {row['address']}")
        for slot, key in SCALAR_KEYS.items():
            value = as_int((md.get("candidate_scalar_values") or {}).get({"+0x30":"+0x30_i32","+0x34":"+0x34_i32","+0x38":"+0x38_u64_raw","+0x40":"+0x40_u32","+0x44":"+0x44_i32"}[slot]))
            nested[row["field_class"]][slot]["<NULL>" if value is None else value] += 1
    return canonical, nested


def owner_bounds(fields, db37):
    ends = {}
    types = {row["address"]: (row["name"], row["properties_size_candidate"]) for row in db37.execute("SELECT address,name,properties_size_candidate FROM sdk_type")}
    for row in fields.values():
        off, size = row["offset_internal_candidate"], row["element_size_candidate"]
        if off is None or size is None:
            continue
        end = off + size
        ends[row["owner_type_ref"]] = max(ends.get(row["owner_type_ref"], -1), end)
    bounds = collections.Counter()
    exceptions = []
    for owner, end in ends.items():
        info = types.get(owner)
        require(info is not None, f"Owner type row missing: {owner}")
        name, size = info
        if size is None:
            bounds["NO_SIZE"] += 1
            exceptions.append((owner, name, size, end, "NO_SIZE"))
        elif size >= end:
            bounds["PASS"] += 1
        else:
            bounds["FAIL"] += 1
            exceptions.append((owner, name, size, end, "FAIL"))
    return bounds, exceptions

