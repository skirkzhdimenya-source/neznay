#!/usr/bin/env python3
import collections
import gzip
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

INPUT = Path("/tmp/SilverPalace_Reflection_Catalog_Corrected_CP29_20261221_043734.jsonl.gz")
EXPECTED_INPUT_BYTES = 15_676_358
EXPECTED_INPUT_SHA256 = "3c398b17fb856e69c99fe6bbba061a317617f493e06bd2a935469952336ab06b"
EXPECTED_TYPES = 40_639
EXPECTED_FIELDS = 132_274
EXPECTED_ROWS = EXPECTED_TYPES + EXPECTED_FIELDS
EXPECTED_DUPLICATE_FIELDS = 139
EXPECTED_SHARED_HEAD_PAIRS = 53
EXPECTED_CANONICAL_OUTER_CLASS_COUNTS = {"Class": 50, "WidgetBlueprintGeneratedClass": 3}
MAX_EXAMPLES = 24


def fail(message):
    raise RuntimeError(message)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ptr(value, label, allow_null=False):
    if value is None:
        if allow_null:
            return 0
        fail(f"{label}: null pointer")
    if isinstance(value, bool):
        fail(f"{label}: boolean is not a pointer")
    if isinstance(value, int):
        result = value
    elif isinstance(value, str):
        try:
            result = int(value, 16) if value.lower().startswith("0x") else int(value, 10)
        except ValueError:
            fail(f"{label}: invalid pointer {value!r}")
    else:
        fail(f"{label}: invalid pointer type {type(value).__name__}")
    if result < 0 or result > 0xFFFFFFFFFFFFFFFF:
        fail(f"{label}: pointer outside uint64")
    return result


def fmt(value):
    return "NULL" if not value else f"0x{value:X}"


def stub_address(stub, label):
    if stub is None:
        return 0
    if not isinstance(stub, dict):
        fail(f"{label}: malformed object stub")
    return ptr(stub.get("address"), label, allow_null=True)


def self_test():
    canonical = {
        "address": "0x100",
        "name": "OnActivate",
        "object_class": "Function",
        "outer": {"address": "0x900", "name": "BP_Test_C", "object_class": "WidgetBlueprintGeneratedClass"},
        "child_properties": {
            "head": "0x500",
            "chain_status": "NULL_TERMINATED",
            "field_count": 2,
            "field_addresses": ["0x500", "0x510"],
        },
    }
    alias = {
        "address": "0x200",
        "name": "OnActivate",
        "object_class": "LuaFunction",
        "outer": {"address": "0xA00", "name": "LUA_OVERRIDES_BP_Test_C", "object_class": "LuaOverridesClass"},
        "child_properties": {
            "head": "0x500",
            "chain_status": "NULL_TERMINATED",
            "field_count": 2,
            "field_addresses": ["0x500", "0x510"],
        },
    }
    assessment = assess_pair(canonical, alias, 0x100)
    if not all(assessment.values()):
        fail(f"Valid shared Function/LuaFunction alias failed: {assessment!r}")
    invalid = dict(alias)
    invalid["name"] = "DifferentName"
    if assess_pair(canonical, invalid, 0x100)["same_name"]:
        fail("Alias name mismatch test failed")
    invalid = dict(alias)
    invalid["object_class"] = "DelegateFunction"
    if assess_pair(canonical, invalid, 0x100)["function_lua_pair"]:
        fail("Alias class mismatch test failed")
    invalid = dict(alias)
    invalid["outer"] = dict(alias["outer"])
    invalid["outer"]["name"] = "LUA_OVERRIDES_Different"
    if assess_pair(canonical, invalid, 0x100)["lua_overrides_outer"]:
        fail("LuaOverrides outer-name relationship guard failed")
    invalid = dict(alias)
    invalid["outer"] = dict(alias["outer"])
    invalid["outer"]["object_class"] = "Class"
    if assess_pair(canonical, invalid, 0x100)["lua_overrides_outer"]:
        fail("LuaOverrides outer-class guard failed")
    print("CP31_POINTER_PARSER_SELF_TEST=PASS")
    print("CP31_SHARED_HEAD_PAIR_SELF_TEST=PASS")
    print("CP31_ALIAS_NAME_GUARD_SELF_TEST=PASS")
    print("CP31_ALIAS_CLASS_GUARD_SELF_TEST=PASS")
    print("CP31_LUA_OVERRIDES_OUTER_NAME_GUARD_SELF_TEST=PASS")
    print("CP31_LUA_OVERRIDES_OUTER_CLASS_GUARD_SELF_TEST=PASS")
    print("CP31_SELF_TEST=PASS")


def assess_pair(left, right, field_owner):
    owner_left = ptr(left.get("address"), "source left")
    owner_right = ptr(right.get("address"), "source right")
    left_child = left.get("child_properties") or {}
    right_child = right.get("child_properties") or {}
    left_head = ptr(left_child.get("head"), "left head", allow_null=True)
    right_head = ptr(right_child.get("head"), "right head", allow_null=True)
    left_chain = [ptr(x, "left chain member") for x in left_child.get("field_addresses", [])]
    right_chain = [ptr(x, "right chain member") for x in right_child.get("field_addresses", [])]
    classes = {left.get("object_class"), right.get("object_class")}
    canonical = left if left.get("object_class") == "Function" else right if right.get("object_class") == "Function" else None
    alias = left if left.get("object_class") == "LuaFunction" else right if right.get("object_class") == "LuaFunction" else None
    canonical_address = ptr(canonical.get("address"), "canonical address") if canonical else 0
    alias_address = ptr(alias.get("address"), "alias address") if alias else 0
    canonical_outer_stub = canonical.get("outer") if canonical else None
    alias_outer_stub = alias.get("outer") if alias else None
    canonical_outer_name = canonical_outer_stub.get("name") if isinstance(canonical_outer_stub, dict) else None
    alias_outer_name = alias_outer_stub.get("name") if isinstance(alias_outer_stub, dict) else None
    canonical_outer_class = canonical_outer_stub.get("object_class") if isinstance(canonical_outer_stub, dict) else None
    alias_outer_class = alias_outer_stub.get("object_class") if isinstance(alias_outer_stub, dict) else None
    canonical_outer_address = stub_address(canonical_outer_stub, "canonical outer")
    alias_outer_address = stub_address(alias_outer_stub, "LuaFunction outer")
    return {
        "two_distinct_sources": owner_left != owner_right,
        "same_head": left_head != 0 and left_head == right_head,
        "same_chain": left_chain == right_chain and bool(left_chain),
        "both_null_terminated": left_child.get("chain_status") == "NULL_TERMINATED" and right_child.get("chain_status") == "NULL_TERMINATED",
        "function_lua_pair": classes == {"Function", "LuaFunction"} and canonical is not None and alias is not None,
        "same_name": left.get("name") == right.get("name"),
        "lua_overrides_outer": (
            canonical_outer_address != 0
            and alias_outer_address != 0
            and canonical_outer_address != alias_outer_address
            and canonical_outer_class in EXPECTED_CANONICAL_OUTER_CLASS_COUNTS
            and alias_outer_class == "LuaOverridesClass"
            and isinstance(canonical_outer_name, str)
            and bool(canonical_outer_name)
            and alias_outer_name == f"LUA_OVERRIDES_{canonical_outer_name}"
        ),
        "owner_is_canonical_function": canonical_address != 0 and field_owner == canonical_address and alias_address != field_owner,
    }


def load_catalog():
    if not INPUT.is_file():
        fail(f"CP29 catalog missing: {INPUT}")
    size = INPUT.stat().st_size
    if size != EXPECTED_INPUT_BYTES:
        fail(f"CP29 catalog size mismatch: {size}")
    digest = sha256_file(INPUT)
    if digest != EXPECTED_INPUT_SHA256:
        fail(f"CP29 catalog SHA-256 mismatch: {digest}")

    types = {}
    fields = {}
    rows = 0
    with gzip.open(INPUT, "rt", encoding="utf-8", newline="") as handle:
        for index, line in enumerate(handle):
            if not line.endswith("\n"):
                fail(f"JSONL row {index} missing final newline")
            row = json.loads(line)
            if row.get("catalog_record_index") != index:
                fail(f"catalog_record_index mismatch at row {index}")
            rows += 1
            address = ptr(row.get("address"), f"row {index} address")
            kind = row.get("record_type")
            target = types if kind == "reflected_type" else fields if kind == "reflected_field" else None
            if target is None:
                fail(f"Unexpected record type at row {index}: {kind!r}")
            if address in target:
                fail(f"Duplicate {kind} address {fmt(address)}")
            target[address] = row
    if rows != EXPECTED_ROWS or len(types) != EXPECTED_TYPES or len(fields) != EXPECTED_FIELDS:
        fail(f"Catalog totals differ: rows={rows}, types={len(types)}, fields={len(fields)}")
    return size, digest, types, fields, rows


def reconcile(types, fields):
    head_sources = collections.defaultdict(list)
    memberships = collections.defaultdict(list)
    category_counts = collections.Counter()
    total_occurrences = 0
    absent_type_chains = []
    malformed_chains = []

    for source_address, source in types.items():
        category_counts[source.get("source_category")] += 1
        child = source.get("child_properties") or {}
        head = ptr(child.get("head"), "ChildProperties head", allow_null=True)
        members = child.get("field_addresses")
        if not isinstance(members, list):
            malformed_chains.append((fmt(source_address), "field_addresses not list"))
            continue
        if not head:
            if members or child.get("chain_status") != "NULL_HEAD":
                malformed_chains.append((fmt(source_address), "invalid NULL_HEAD row"))
            continue
        parsed = [ptr(x, "chain member") for x in members]
        if not parsed or parsed[0] != head:
            malformed_chains.append((fmt(source_address), "head does not equal first member"))
        head_sources[head].append(source)
        for position, field_address in enumerate(parsed):
            total_occurrences += 1
            memberships[field_address].append({
                "source_address": source_address,
                "source": source,
                "head": head,
                "position": position,
            })

    missing = sorted(set(fields) - set(memberships))
    duplicate_map = {address: items for address, items in memberships.items() if len(items) > 1}
    membership_distribution = collections.Counter(len(items) for items in duplicate_map.values())
    owner_mismatches = []
    duplicate_field_errors = []
    duplicate_groups = {}
    for field_address, items in duplicate_map.items():
        field = fields.get(field_address)
        if field is None:
            duplicate_field_errors.append((fmt(field_address), "duplicate chain member absent from field catalog"))
            continue
        owner = field.get("owner") or {}
        if owner.get("tag") != 1:
            duplicate_field_errors.append((fmt(field_address), f"unexpected Owner tag {owner.get('tag')!r}"))
            continue
        canonical_owner = ptr(owner.get("address"), "field owner")
        source_addresses = {item["source_address"] for item in items}
        matching_sources = [item for item in items if item["source_address"] == canonical_owner]
        if len(matching_sources) != 1:
            duplicate_field_errors.append((fmt(field_address), "Owner does not identify exactly one of the source rows"))
            continue
        if any(item["head"] != items[0]["head"] for item in items):
            duplicate_field_errors.append((fmt(field_address), "duplicate members do not share one head"))
            continue
        pair_key = (items[0]["head"], tuple(sorted(source_addresses)))
        duplicate_groups.setdefault(pair_key, set()).add(field_address)

    pair_results = []
    pair_class_counts = collections.Counter()
    pair_name_matches = 0
    pair_lua_overrides_outer_matches = 0
    canonical_outer_class_counts = collections.Counter()
    pair_chain_matches = 0
    pair_status_matches = 0
    pair_owner_matches = 0
    pair_function_lua = 0
    unexpected_pair_rows = []
    shared_head_source_histogram = collections.Counter()
    for head, sources in head_sources.items():
        if len(sources) > 1:
            shared_head_source_histogram[len(sources)] += 1

    for (head, source_addresses), duplicate_fields in sorted(duplicate_groups.items()):
        if len(source_addresses) != 2:
            duplicate_field_errors.append((fmt(head), f"duplicate group source count={len(source_addresses)}"))
            continue
        left = types[source_addresses[0]]
        right = types[source_addresses[1]]
        representative_field = fields[next(iter(duplicate_fields))]
        owner = representative_field.get("owner") or {}
        owner_address = ptr(owner.get("address"), "representative field owner")
        assessment = assess_pair(left, right, owner_address)
        pair_class_counts[tuple(sorted((left.get("object_class"), right.get("object_class"))))] += 1
        pair_name_matches += int(assessment["same_name"])
        pair_lua_overrides_outer_matches += int(assessment["lua_overrides_outer"])
        canonical_outer_stub = (left if left.get("object_class") == "Function" else right).get("outer") or {}
        canonical_outer_class_counts[canonical_outer_stub.get("object_class")] += 1
        pair_chain_matches += int(assessment["same_chain"] and assessment["same_head"])
        pair_status_matches += int(assessment["both_null_terminated"])
        pair_owner_matches += int(assessment["owner_is_canonical_function"])
        pair_function_lua += int(assessment["function_lua_pair"])

        source_addresses_all = {source_addresses[0], source_addresses[1]}
        field_owner_mismatch_members = 0
        for field_address in duplicate_fields:
            field = fields[field_address]
            f_owner = field.get("owner") or {}
            f_owner_address = ptr(f_owner.get("address"), "duplicate field owner")
            if f_owner.get("tag") != 1 or f_owner_address not in source_addresses_all:
                field_owner_mismatch_members += 1
            elif f_owner_address != owner_address:
                field_owner_mismatch_members += 1
        checks = all(assessment.values()) and field_owner_mismatch_members == 0
        if not checks and len(unexpected_pair_rows) < MAX_EXAMPLES:
            unexpected_pair_rows.append((fmt(head), [(fmt(x), types[x].get("name"), types[x].get("object_class")) for x in source_addresses], assessment, field_owner_mismatch_members))
        pair_results.append({
            "head": head,
            "left": left,
            "right": right,
            "owner": owner_address,
            "field_addresses": duplicate_fields,
            "field_count": len(duplicate_fields),
            "assessment": assessment,
            "valid": checks,
        })

    all_duplicate_field_count = len(duplicate_map)
    duplicate_extra_occurrences = sum(len(items) - 1 for items in duplicate_map.values())
    non_alias_mismatch_count = 0
    all_field_occurrences = collections.Counter()
    for field_address, items in memberships.items():
        for item in items:
            all_field_occurrences[field_address] += 1
            if field_address not in fields:
                continue
            field = fields[field_address]
            owner = field.get("owner") or {}
            owner_address = ptr(owner.get("address"), "chain member Owner")
            if owner.get("tag") != 1 or owner_address != item["source_address"]:
                if field_address not in duplicate_map:
                    non_alias_mismatch_count += 1
                    if len(owner_mismatches) < MAX_EXAMPLES:
                        owner_mismatches.append((fmt(field_address), fmt(item["source_address"]), fmt(owner_address), owner.get("tag")))

    duplicated_group_fields = set()
    for result in pair_results:
        duplicated_group_fields.update(result["field_addresses"])
    duplicate_fields_not_in_recognized_pairs = set(duplicate_map) - duplicated_group_fields
    pair_field_total = sum(len(result["field_addresses"]) for result in pair_results)
    pair_valid_count = sum(1 for result in pair_results if result["valid"])
    shared_head_count = sum(1 for sources in head_sources.values() if len(sources) > 1)
    multi_source_heads = sum(1 for sources in head_sources.values() if len(sources) > 2)

    summary = {
        "rows": total_occurrences,
        "unique_chain_fields": len(memberships),
        "missing_fields": len(missing),
        "duplicate_fields": all_duplicate_field_count,
        "duplicate_extra_occurrences": duplicate_extra_occurrences,
        "membership_distribution": membership_distribution,
        "shared_heads": shared_head_count,
        "multi_source_heads": multi_source_heads,
        "alias_pairs": len(pair_results),
        "valid_alias_pairs": pair_valid_count,
        "alias_pair_class_counts": pair_class_counts,
        "same_name_pairs": pair_name_matches,
        "lua_overrides_outer_pairs": pair_lua_overrides_outer_matches,
        "canonical_outer_class_counts": canonical_outer_class_counts,
        "same_chain_pairs": pair_chain_matches,
        "terminated_pairs": pair_status_matches,
        "canonical_owner_pairs": pair_owner_matches,
        "function_lua_pairs": pair_function_lua,
        "paired_duplicate_fields": pair_field_total,
        "unrecognized_duplicate_fields": len(duplicate_fields_not_in_recognized_pairs),
        "non_alias_owner_mismatches": non_alias_mismatch_count,
        "malformed_chains": len(malformed_chains),
    }

    report = [
        "SILVER PALACE CP31 — OFFLINE FUNCTION / LUAFUNCTION SHARED-CHAIN RECONCILIATION (CORRECTED OUTER RULE)",
        "================================================================================",
        "Reads only the corrected CP29 gzip. No core read, process attach, live-memory read, game write or IDA mutation.",
        f"TYPE_ROWS={len(types)}",
        f"FIELD_ROWS={len(fields)}",
        f"TYPE_CATEGORY_COUNTS={dict(category_counts)!r}",
        f"CHILDPROPERTIES_FIELD_ADDRESS_OCCURRENCES={total_occurrences}",
        f"CHILDPROPERTIES_DISTINCT_FIELD_ADDRESSES={len(memberships)}",
        f"FIELDS_ABSENT_FROM_ALL_CHAINS={len(missing)}",
        f"FIELDS_WITH_NON_SINGLE_MEMBERSHIP={all_duplicate_field_count}",
        f"EXTRA_MEMBERSHIP_OCCURRENCES={duplicate_extra_occurrences}",
        f"DUPLICATE_MEMBERSHIP_COUNT_DISTRIBUTION={dict(sorted(membership_distribution.items()))!r}",
        f"SHARED_CHILDPROPERTIES_HEADS={shared_head_count}",
        f"SHARED_HEAD_SOURCE_COUNT_DISTRIBUTION={dict(sorted(shared_head_source_histogram.items()))!r}",
        f"HEADS_REFERENCED_BY_MORE_THAN_TWO_SOURCES={multi_source_heads}",
        f"RECONCILED_SOURCE_PAIRS={len(pair_results)}",
        f"VALID_FUNCTION_LUAFUNCTION_PAIRS={pair_valid_count}",
        f"PAIR_OBJECT_CLASS_DISTRIBUTION={dict(sorted(pair_class_counts.items()))!r}",
        f"PAIRS_WITH_SAME_REFLECTED_NAME={pair_name_matches}",
        f"PAIRS_WITH_EXPECTED_LUA_OVERRIDES_OUTER={pair_lua_overrides_outer_matches}",
        f"CANONICAL_OUTER_OBJECT_CLASS_DISTRIBUTION={dict(sorted(canonical_outer_class_counts.items()))!r}",
        f"PAIRS_WITH_IDENTICAL_HEAD_AND_CHAIN={pair_chain_matches}",
        f"PAIRS_WITH_NULL_TERMINATED_CHAIN={pair_status_matches}",
        f"PAIRS_WHERE_FFIELD_OWNER_IS_CANONICAL_FUNCTION={pair_owner_matches}",
        f"PAIRED_DUPLICATE_FIELDS={pair_field_total}",
        f"DUPLICATE_FIELDS_NOT_IN_RECOGNIZED_ALIAS_PAIRS={len(duplicate_fields_not_in_recognized_pairs)}",
        f"NON_ALIAS_OWNER_MISMATCHES={non_alias_mismatch_count}",
        f"MALFORMED_CHAIN_ROWS={len(malformed_chains)}",
        f"UNEXPECTED_ALIAS_PAIR_EXAMPLES={unexpected_pair_rows!r}",
        f"NON_ALIAS_OWNER_MISMATCH_EXAMPLES={owner_mismatches!r}",
        "RECONCILED_ALIAS_PAIRS:",
    ]
    for item in pair_results:
        left, right = item["left"], item["right"]
        canonical = left if left.get("object_class") == "Function" else right if right.get("object_class") == "Function" else None
        alias = left if left.get("object_class") == "LuaFunction" else right if right.get("object_class") == "LuaFunction" else None
        report.append(
            f"  SHARED_HEAD head={fmt(item['head'])} canonical={canonical.get('name') if canonical else None!r}"
            f" canonical_class={canonical.get('object_class') if canonical else None!r}"
            f" canonical_address={canonical.get('address') if canonical else None!r}"
            f" alias={alias.get('name') if alias else None!r}"
            f" alias_class={alias.get('object_class') if alias else None!r}"
            f" alias_address={alias.get('address') if alias else None!r}"
            f" canonical_outer=({fmt(stub_address(canonical.get('outer'), 'canonical outer'))},"
            f"{(canonical.get('outer') or {}).get('name')!r},"
            f"{(canonical.get('outer') or {}).get('object_class')!r})"
            f" alias_outer=({fmt(stub_address(alias.get('outer'), 'LuaFunction outer'))},"
            f"{(alias.get('outer') or {}).get('name')!r},"
            f"{(alias.get('outer') or {}).get('object_class')!r})"
            f" chain_fields={item['left'].get('child_properties', {}).get('field_count')}"
            f" duplicate_fields={item['field_count']} owner={fmt(item['owner'])}"
            f" valid={item['valid']}"
        )
    complete = (
        len(types) == EXPECTED_TYPES
        and len(fields) == EXPECTED_FIELDS
        and len(missing) == 0
        and all_duplicate_field_count == EXPECTED_DUPLICATE_FIELDS
        and duplicate_extra_occurrences == EXPECTED_DUPLICATE_FIELDS
        and dict(membership_distribution) == {2: EXPECTED_DUPLICATE_FIELDS}
        and shared_head_count == EXPECTED_SHARED_HEAD_PAIRS
        and multi_source_heads == 0
        and len(pair_results) == EXPECTED_SHARED_HEAD_PAIRS
        and pair_valid_count == EXPECTED_SHARED_HEAD_PAIRS
        and pair_function_lua == EXPECTED_SHARED_HEAD_PAIRS
        and pair_name_matches == EXPECTED_SHARED_HEAD_PAIRS
        and pair_lua_overrides_outer_matches == EXPECTED_SHARED_HEAD_PAIRS
        and dict(canonical_outer_class_counts) == EXPECTED_CANONICAL_OUTER_CLASS_COUNTS
        and pair_chain_matches == EXPECTED_SHARED_HEAD_PAIRS
        and pair_status_matches == EXPECTED_SHARED_HEAD_PAIRS
        and pair_owner_matches == EXPECTED_SHARED_HEAD_PAIRS
        and pair_field_total == EXPECTED_DUPLICATE_FIELDS
        and not duplicate_fields_not_in_recognized_pairs
        and non_alias_mismatch_count == 0
        and not malformed_chains
    )
    report.extend([
        "",
        "INTEGRITY SUMMARY",
        f"EXPECTED_DUPLICATE_FIELDS={EXPECTED_DUPLICATE_FIELDS}",
        f"EXPECTED_SHARED_HEAD_PAIRS={EXPECTED_SHARED_HEAD_PAIRS}",
        f"ALIAS_RECONCILIATION_ERRORS={int(not complete)}",
        "CoreRead=NO",
        "NewCoreCapture=NO",
        "ProcessAttached=NO",
        "LiveMemoryRead=NO",
        "GameMemoryWritten=NO",
        "IDAChanged=NO",
        "FPropertyLayoutValidated=NO",
        f"AUDIT_STATUS={'COMPLETE' if complete else 'REVIEW_REQUIRED'}",
    ])
    return report, complete, summary


def run():
    started = datetime.now().astimezone()
    size = INPUT.stat().st_size if INPUT.exists() else 0
    digest = sha256_file(INPUT) if INPUT.exists() else "MISSING"
    if size != EXPECTED_INPUT_BYTES or digest != EXPECTED_INPUT_SHA256:
        fail(f"Pinned CP29 input identity mismatch: size={size}, sha256={digest}")
    size, digest, types, fields, rows = load_catalog()
    report, complete, summary = reconcile(types, fields)
    report.insert(4, f"INPUT_BYTES={size}")
    report.insert(5, f"INPUT_SHA256={digest}")
    report.insert(6, f"JSONL_ROWS={rows}")
    report.insert(7, f"INPUT_PATH={INPUT}")
    tag = started.strftime("%Y%m%d_%H%M%S")
    output = Path(f"/tmp/SilverPalace_CP31_Function_LuaFunction_Alias_Reconciliation_{tag}.txt")
    if output.exists():
        fail(f"Refusing to overwrite existing report: {output}")
    output.write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    print(f"REPORT_PATH={output}")
    print(f"REPORT_BYTES={output.stat().st_size}")
    print(f"REPORT_SHA256={sha256_file(output)}")
    print(f"PROBE_EXIT_STATUS={0 if complete else 2}")
    if not complete:
        raise SystemExit(2)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        self_test()
    else:
        try:
            run()
        except SystemExit:
            raise
        except Exception as error:
            print(f"CP31_ERROR={type(error).__name__}: {error}", file=sys.stderr)
            raise
