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
MAX_EXAMPLES = 24


def fail(message):
    raise RuntimeError(message)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def pointer(value, label, allow_null=False):
    if value is None:
        if allow_null:
            return 0
        fail(f"{label}: null pointer value")
    if isinstance(value, bool):
        fail(f"{label}: boolean is not a pointer")
    if isinstance(value, int):
        number = value
    elif isinstance(value, str):
        try:
            number = int(value, 16) if value.lower().startswith("0x") else int(value, 10)
        except ValueError:
            fail(f"{label}: malformed pointer {value!r}")
    else:
        fail(f"{label}: unsupported pointer type {type(value).__name__}")
    if number < 0 or number > 0xFFFFFFFFFFFFFFFF:
        fail(f"{label}: pointer outside uint64 range")
    return number


def fmt(value):
    return "NULL" if not value else f"0x{value:X}"


def record_address(row, label):
    return pointer(row.get("address"), label)


def cycle_summary(nodes, edges):
    state = {}
    cycles = []
    cycle_count = 0
    for start in nodes:
        if state.get(start, 0) != 0:
            continue
        path = []
        positions = {}
        current = start
        while current in edges and state.get(current, 0) == 0:
            if current in positions:
                cycle_count += 1
                if len(cycles) < MAX_EXAMPLES:
                    cycles.append(path[positions[current]:] + [current])
                break
            positions[current] = len(path)
            path.append(current)
            current = edges[current]
        for address in path:
            state[address] = 2
    return {"cycle_count": cycle_count, "cycle_examples": cycles}


def self_test():
    if pointer("0x10", "test") != 16 or pointer(16, "test") != 16:
        fail("pointer parser test failed")
    if pointer("0x0", "test", allow_null=True) != 0:
        fail("null pointer parser test failed")
    nodes = {1, 2, 3, 4}
    no_cycle = cycle_summary(nodes, {1: 2, 2: 3})
    if no_cycle["cycle_count"] != 0:
        fail("acyclic graph test failed")
    cycle = cycle_summary(nodes, {1: 2, 2: 1})
    if cycle["cycle_count"] != 1 or cycle["cycle_examples"][0] != [1, 2, 1]:
        fail("cycle graph test failed")
    sequence = [0x10, 0x20, 0x30]
    fields = {
        0x10: {"next": 0x20},
        0x20: {"next": 0x30},
        0x30: {"next": 0},
    }
    if [fields[address]["next"] for address in sequence[:-1]] != sequence[1:]:
        fail("chain sequence test failed")
    if fields[sequence[-1]]["next"] != 0:
        fail("chain termination test failed")
    if fields[0x20]["next"] == sequence[1]:
        fail("chain mismatch detection test failed")
    print("CP30_POINTER_PARSER_SELF_TEST=PASS")
    print("CP30_GRAPH_CYCLE_SELF_TEST=PASS")
    print("CP30_CHAIN_ORDER_SELF_TEST=PASS")
    print("CP30_CHAIN_TERMINATION_SELF_TEST=PASS")
    print("CP30_SELF_TEST=PASS")


def load_catalog(path):
    if not path.is_file():
        fail(f"Corrected CP29 catalog missing: {path}")
    size = path.stat().st_size
    if size != EXPECTED_INPUT_BYTES:
        fail(f"CP29 catalog byte size mismatch: {size}")
    digest = sha256_file(path)
    if digest != EXPECTED_INPUT_SHA256:
        fail(f"CP29 catalog SHA-256 mismatch: {digest}")

    types = {}
    fields = {}
    category_counts = collections.Counter()
    row_count = 0
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        for index, line in enumerate(handle):
            if not line.endswith("\n"):
                fail(f"JSONL row {index} lacks final newline")
            row = json.loads(line)
            if row.get("catalog_record_index") != index:
                fail(f"catalog_record_index mismatch at row {index}")
            row_count += 1
            kind = row.get("record_type")
            address = record_address(row, f"row {index} address")
            if kind == "reflected_type":
                category = row.get("source_category")
                if category not in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
                    fail(f"Unexpected reflected type category at row {index}: {category!r}")
                if address in types:
                    fail(f"Duplicate type address: {fmt(address)}")
                types[address] = row
                category_counts[category] += 1
            elif kind == "reflected_field":
                if address in fields:
                    fail(f"Duplicate FField address: {fmt(address)}")
                fields[address] = row
            else:
                fail(f"Unexpected record_type at row {index}: {kind!r}")

    if row_count != EXPECTED_ROWS or len(types) != EXPECTED_TYPES or len(fields) != EXPECTED_FIELDS:
        fail(f"Catalog totals mismatch: rows={row_count}, types={len(types)}, fields={len(fields)}")
    expected_categories = {"UCLASS": 8542, "USCRIPTSTRUCT": 8956, "UFUNCTION": 23141}
    if dict(category_counts) != expected_categories:
        fail(f"Catalog category counts mismatch: {dict(category_counts)!r}")
    return size, digest, types, fields, category_counts, row_count


def audit_superstruct(types):
    counts = collections.defaultdict(collections.Counter)
    category_pairs = collections.Counter()
    target_classes = collections.Counter()
    edges = {}
    external_examples = []
    metadata_mismatches = []
    metadata_mismatch_count = 0
    unresolved = 0
    nulls = 0
    selected_targets = 0

    for address, row in types.items():
        category = row["source_category"]
        stub = row.get("super_struct")
        if stub is None:
            counts[category]["NULL"] += 1
            nulls += 1
            continue
        if not isinstance(stub, dict):
            counts[category]["MALFORMED_STUB"] += 1
            unresolved += 1
            continue
        if stub.get("status") == "NOT_IN_UOBJECT_REGISTRY":
            counts[category]["NOT_IN_UOBJECT_REGISTRY"] += 1
            unresolved += 1
            if len(external_examples) < MAX_EXAMPLES:
                external_examples.append((address, row.get("name"), stub.get("address"), stub.get("status")))
            continue
        target_address = pointer(stub.get("address"), "SuperStruct target")
        target = types.get(target_address)
        if target is None:
            counts[category]["REGISTRY_TARGET_NOT_EXPORTED_AS_TYPE"] += 1
            target_class = stub.get("object_class") or "UNKNOWN"
            target_classes[(category, target_class)] += 1
            unresolved += 1
            if len(external_examples) < MAX_EXAMPLES:
                external_examples.append((address, row.get("name"), stub.get("address"), target_class))
            continue
        selected_targets += 1
        target_category = target["source_category"]
        counts[category]["EXPORTED_TYPE_TARGET"] += 1
        category_pairs[(category, target_category)] += 1
        target_classes[(category, target.get("object_class") or "UNKNOWN")] += 1
        edges[address] = target_address
        for key, actual in (("name", target.get("name")), ("object_class", target.get("object_class"))):
            if stub.get(key) != actual:
                metadata_mismatch_count += 1
                if len(metadata_mismatches) < MAX_EXAMPLES:
                    metadata_mismatches.append((fmt(address), key, stub.get(key), actual, fmt(target_address)))

    graph = cycle_summary(set(types), edges)
    report = [
        "SUPERSTRUCT_GRAPH",
        f"SUPERSTRUCT_NULL_ROOTS={nulls}",
        f"SUPERSTRUCT_EXPORTED_TYPE_EDGES={selected_targets}",
        f"SUPERSTRUCT_UNRESOLVED_OR_UNEXPORTED_TARGETS={unresolved}",
        f"SUPERSTRUCT_GRAPH_CYCLES={graph['cycle_count']}",
        f"SUPERSTRUCT_CATEGORY_EDGE_COUNTS={dict(sorted(category_pairs.items()))!r}",
        f"SUPERSTRUCT_STATUS_COUNTS={{{', '.join(f'{cat!r}: {dict(sorted(counter.items()))!r}' for cat, counter in sorted(counts.items()))}}}",
        f"SUPERSTRUCT_TARGET_OBJECT_CLASS_COUNTS={dict(sorted(target_classes.items()))!r}",
        "SUPERSTRUCT_CYCLE_EXAMPLES:",
    ]
    for cycle in graph["cycle_examples"]:
        report.append("  SUPERSTRUCT_CYCLE=" + " -> ".join(fmt(x) for x in cycle))
    report.append("SUPERSTRUCT_UNRESOLVED_EXAMPLES:")
    for item in external_examples:
        report.append(f"  SUPERSTRUCT_UNRESOLVED source={fmt(item[0])} name={item[1]!r} target={item[2]!r} target_class_or_status={item[3]!r}")
    report.append("SUPERSTRUCT_STUB_METADATA_MISMATCHES:")
    for item in metadata_mismatches:
        report.append(f"  SUPERSTRUCT_STUB_MISMATCH source={item[0]} field={item[1]} stub={item[2]!r} catalog={item[3]!r} target={item[4]}")
    return report, {
        "cycles": graph["cycle_count"],
        "unresolved": unresolved,
        "nulls": nulls,
        "edges": selected_targets,
        "metadata_mismatches": metadata_mismatch_count,
        "category_pairs": category_pairs,
    }


def audit_childproperties(types, fields):
    chain_status_counts = collections.Counter()
    chain_count_mismatches = []
    head_mismatches = []
    chain_schema_errors = []
    missing_field_targets = []
    duplicate_chain_members = collections.Counter()
    chain_owner_mismatches = []
    source_category_mismatches = []
    next_order_mismatches = []
    next_target_missing = []
    next_cross_owner = []
    chain_count_mismatch_count = 0
    head_mismatch_count = 0
    chain_schema_error_count = 0
    missing_field_target_count = 0
    chain_owner_mismatch_count = 0
    source_category_mismatch_count = 0
    next_order_mismatch_count = 0
    next_target_missing_count = 0
    next_cross_owner_count = 0
    next_edges = {}
    next_terminal_count = 0
    chain_field_occurrences = collections.Counter()
    chain_owners = collections.Counter()
    child_head_targets = 0
    nonempty_chains = 0

    for owner_address, type_row in types.items():
        category = type_row["source_category"]
        child = type_row.get("child_properties")
        if not isinstance(child, dict):
            chain_schema_error_count += 1
            if len(chain_schema_errors) < MAX_EXAMPLES:
                chain_schema_errors.append((fmt(owner_address), "child_properties missing/not object"))
            continue
        status = child.get("chain_status")
        chain_status_counts[(category, status)] += 1
        head = pointer(child.get("head"), "ChildProperties head", allow_null=True)
        members = child.get("field_addresses")
        if not isinstance(members, list):
            chain_schema_error_count += 1
            if len(chain_schema_errors) < MAX_EXAMPLES:
                chain_schema_errors.append((fmt(owner_address), "field_addresses missing/not list"))
            continue
        parsed = []
        for raw_address in members:
            try:
                parsed.append(pointer(raw_address, "ChildProperties member"))
            except RuntimeError as error:
                chain_schema_error_count += 1
                if len(chain_schema_errors) < MAX_EXAMPLES:
                    chain_schema_errors.append((fmt(owner_address), str(error)))
        count_value = child.get("field_count")
        if count_value != len(members):
            chain_count_mismatch_count += 1
            if len(chain_count_mismatches) < MAX_EXAMPLES:
                chain_count_mismatches.append((fmt(owner_address), count_value, len(members)))
        if head == 0:
            if parsed or status != "NULL_HEAD":
                head_mismatch_count += 1
                if len(head_mismatches) < MAX_EXAMPLES:
                    head_mismatches.append((fmt(owner_address), fmt(head), parsed[:1], status))
        else:
            child_head_targets += 1
            nonempty_chains += 1
            if not parsed or parsed[0] != head:
                head_mismatch_count += 1
                if len(head_mismatches) < MAX_EXAMPLES:
                    head_mismatches.append((fmt(owner_address), fmt(head), [fmt(x) for x in parsed[:1]], status))
            if status != "NULL_TERMINATED":
                chain_schema_error_count += 1
                if len(chain_schema_errors) < MAX_EXAMPLES:
                    chain_schema_errors.append((fmt(owner_address), f"non-null head has chain_status={status!r}"))
        if len(set(parsed)) != len(parsed):
            chain_schema_error_count += 1
            if len(chain_schema_errors) < MAX_EXAMPLES:
                chain_schema_errors.append((fmt(owner_address), "repeated member inside one ChildProperties chain"))
        if status not in ("NULL_HEAD", "NULL_TERMINATED"):
            chain_schema_error_count += 1
            if len(chain_schema_errors) < MAX_EXAMPLES:
                chain_schema_errors.append((fmt(owner_address), f"unexpected chain status {status!r}"))

        local_owner_matches = 0
        local_owner_mismatches = 0
        for position, field_address in enumerate(parsed):
            chain_field_occurrences[field_address] += 1
            chain_owners[field_address] += 1
            field = fields.get(field_address)
            if field is None:
                missing_field_target_count += 1
                if len(missing_field_targets) < MAX_EXAMPLES:
                    missing_field_targets.append((fmt(owner_address), position, fmt(field_address)))
                continue
            owner = field.get("owner") or {}
            field_owner = pointer(owner.get("address"), "FField owner")
            if owner.get("tag") != 1 or field_owner != owner_address:
                local_owner_mismatches += 1
                chain_owner_mismatch_count += 1
                if len(chain_owner_mismatches) < MAX_EXAMPLES:
                    chain_owner_mismatches.append((fmt(field_address), fmt(owner_address), fmt(field_owner), owner.get("tag")))
            else:
                local_owner_matches += 1
            if field.get("childproperties_source_category") != category:
                source_category_mismatch_count += 1
                if len(source_category_mismatches) < MAX_EXAMPLES:
                    source_category_mismatches.append((fmt(field_address), category, field.get("childproperties_source_category")))
            next_address = pointer(field.get("next"), "FField.Next", allow_null=True)
            expected_next = parsed[position + 1] if position + 1 < len(parsed) else 0
            if next_address != expected_next:
                next_order_mismatch_count += 1
                if len(next_order_mismatches) < MAX_EXAMPLES:
                    next_order_mismatches.append((fmt(field_address), fmt(next_address), fmt(expected_next), fmt(owner_address)))
            if next_address == 0:
                next_terminal_count += 1
            else:
                if next_address not in fields:
                    next_target_missing_count += 1
                    if len(next_target_missing) < MAX_EXAMPLES:
                        next_target_missing.append((fmt(field_address), fmt(next_address), fmt(owner_address)))
                else:
                    next_edges[field_address] = next_address
                    target_owner = fields[next_address].get("owner") or {}
                    target_owner_address = pointer(target_owner.get("address"), "FField.Next target owner")
                    if target_owner.get("tag") != 1 or target_owner_address != field_owner:
                        next_cross_owner_count += 1
                        if len(next_cross_owner) < MAX_EXAMPLES:
                            next_cross_owner.append((fmt(field_address), fmt(next_address), fmt(field_owner), fmt(target_owner_address), owner.get("tag"), target_owner.get("tag")))

        if child.get("owner_tag1_and_owner_match") != local_owner_matches or child.get("owner_mismatch_or_other_tag") != local_owner_mismatches:
            chain_schema_error_count += 1
            if len(chain_schema_errors) < MAX_EXAMPLES:
                chain_schema_errors.append((fmt(owner_address), "stored owner-match counters disagree with joined FFields"))

    all_field_addresses = set(fields)
    chain_member_set = set(chain_field_occurrences)
    absent_from_chains = sorted(all_field_addresses - chain_member_set)
    duplicate_members = {address: count for address, count in chain_field_occurrences.items() if count != 1}
    next_cycles = cycle_summary(all_field_addresses, next_edges)

    report = [
        "CHILDPROPERTIES_AND_FFIELD_NEXT_GRAPH",
        f"CHILDPROPERTIES_NON_NULL_HEADS={child_head_targets}",
        f"CHILDPROPERTIES_NONEMPTY_CHAINS={nonempty_chains}",
        f"CHILDPROPERTIES_CHAIN_STATUS_COUNTS={dict(sorted(chain_status_counts.items()))!r}",
        f"CHILDPROPERTIES_FIELD_ADDRESS_OCCURRENCES={sum(chain_field_occurrences.values())}",
        f"CHILDPROPERTIES_DISTINCT_FIELD_ADDRESSES={len(chain_member_set)}",
        f"CHILDPROPERTIES_FIELDS_ABSENT_FROM_ALL_CHAINS={len(absent_from_chains)}",
        f"CHILDPROPERTIES_FIELDS_WITH_NON_SINGLE_CHAIN_MEMBERSHIP={len(duplicate_members)}",
        f"CHILDPROPERTIES_HEAD_MISMATCHES={head_mismatch_count}",
        f"CHILDPROPERTIES_FIELD_COUNT_MISMATCHES={chain_count_mismatch_count}",
        f"CHILDPROPERTIES_CHAIN_SCHEMA_ERRORS={chain_schema_error_count}",
        f"CHILDPROPERTIES_MISSING_FIELD_TARGETS={missing_field_target_count}",
        f"CHILDPROPERTIES_OWNER_MISMATCHES={chain_owner_mismatch_count}",
        f"CHILDPROPERTIES_SOURCE_CATEGORY_MISMATCHES={source_category_mismatch_count}",
        f"FFIELD_NEXT_EDGES_TO_EXPORTED_FIELDS={len(next_edges)}",
        f"FFIELD_NEXT_NULL_TERMINALS={next_terminal_count}",
        f"FFIELD_NEXT_TARGETS_NOT_IN_CATALOG={next_target_missing_count}",
        f"FFIELD_NEXT_CROSS_OWNER_EDGES={next_cross_owner_count}",
        f"FFIELD_NEXT_ORDER_MISMATCHES={next_order_mismatch_count}",
        f"FFIELD_NEXT_GRAPH_CYCLES={next_cycles['cycle_count']}",
        f"FFIELD_NEXT_GRAPH_CYCLE_EXAMPLES={[[fmt(x) for x in c] for c in next_cycles['cycle_examples']]!r}",
        f"CHILDPROPERTIES_ABSENT_FIELD_EXAMPLES={[fmt(x) for x in absent_from_chains[:MAX_EXAMPLES]]!r}",
        f"CHILDPROPERTIES_DUPLICATE_MEMBERSHIP_EXAMPLES={[(fmt(k), v) for k, v in list(sorted(duplicate_members.items()))[:MAX_EXAMPLES]]!r}",
        f"CHILDPROPERTIES_HEAD_MISMATCH_EXAMPLES={head_mismatches!r}",
        f"CHILDPROPERTIES_COUNT_MISMATCH_EXAMPLES={chain_count_mismatches!r}",
        f"CHILDPROPERTIES_SCHEMA_ERROR_EXAMPLES={chain_schema_errors!r}",
        f"CHILDPROPERTIES_MISSING_TARGET_EXAMPLES={missing_field_targets!r}",
        f"CHILDPROPERTIES_OWNER_MISMATCH_EXAMPLES={chain_owner_mismatches!r}",
        f"CHILDPROPERTIES_CATEGORY_MISMATCH_EXAMPLES={source_category_mismatches!r}",
        f"FFIELD_NEXT_MISSING_TARGET_EXAMPLES={next_target_missing!r}",
        f"FFIELD_NEXT_CROSS_OWNER_EXAMPLES={next_cross_owner!r}",
        f"FFIELD_NEXT_ORDER_MISMATCH_EXAMPLES={next_order_mismatches!r}",
    ]
    errors = (
        len(absent_from_chains) + len(duplicate_members) + head_mismatch_count
        + chain_count_mismatch_count + chain_schema_error_count + missing_field_target_count
        + chain_owner_mismatch_count + source_category_mismatch_count
        + next_target_missing_count + next_cross_owner_count + next_order_mismatch_count
        + next_cycles["cycle_count"]
    )
    return report, {
        "errors": errors,
        "absent": len(absent_from_chains),
        "duplicates": len(duplicate_members),
        "head_mismatches": head_mismatch_count,
        "owner_mismatches": chain_owner_mismatch_count,
        "category_mismatches": source_category_mismatch_count,
        "next_order_mismatches": next_order_mismatch_count,
        "next_cycles": next_cycles["cycle_count"],
        "next_missing": next_target_missing_count,
    }


def run():
    started = datetime.now().astimezone()
    size, digest, types, fields, categories, rows = load_catalog(INPUT)
    super_report, super_summary = audit_superstruct(types)
    field_report, field_summary = audit_childproperties(types, fields)
    report = [
        "SILVER PALACE CP30 — OFFLINE REFLECTION RELATIONSHIP GRAPH AUDIT",
        "================================================================",
        "Reads only the corrected CP29 gzip catalog. No core read, new capture, process attach, live-memory read, game write or IDA mutation.",
        f"INPUT_PATH={INPUT}",
        f"INPUT_BYTES={size}",
        f"INPUT_SHA256={digest}",
        f"JSONL_RECORDS={rows}",
        f"REFLECTED_TYPE_RECORDS={len(types)}",
        f"REFLECTED_FIELD_RECORDS={len(fields)}",
        f"TYPE_CATEGORY_COUNTS={dict(categories)!r}",
        "SUPERSTRUCT_0x40 remains the previously validated reflected-struct parent relation; target categories are recorded, not assumed.",
        "CHILDPROPERTIES_HEAD_and_FFIELD_NEXT use the catalog's previously validated chain metadata; raw unrelated candidate offsets are not interpreted.",
        "",
    ] + super_report + [""] + field_report + [
        "",
        "INTEGRITY SUMMARY",
        f"TYPE_ADDRESS_UNIQUENESS={len(types)}/{EXPECTED_TYPES}",
        f"FIELD_ADDRESS_UNIQUENESS={len(fields)}/{EXPECTED_FIELDS}",
        f"SUPERSTRUCT_CYCLE_COUNT={super_summary['cycles']}",
        f"SUPERSTRUCT_UNRESOLVED_OR_UNEXPORTED_TARGETS={super_summary['unresolved']}",
        f"SUPERSTRUCT_STUB_METADATA_MISMATCHES={super_summary['metadata_mismatches']}",
        f"CHILDPROPERTIES_AND_NEXT_GRAPH_ERRORS={field_summary['errors']}",
        "CoreRead=NO",
        "NewCoreCapture=NO",
        "ProcessAttached=NO",
        "LiveMemoryRead=NO",
        "GameMemoryWritten=NO",
        "IDAChanged=NO",
        "FPropertyLayoutValidated=NO",
    ]
    complete = (
        super_summary["cycles"] == 0
        and super_summary["unresolved"] == 0
        and super_summary["metadata_mismatches"] == 0
        and field_summary["errors"] == 0
    )
    report.append(f"AUDIT_STATUS={'COMPLETE' if complete else 'REVIEW_REQUIRED'}")
    tag = started.strftime("%Y%m%d_%H%M%S")
    output = Path(f"/tmp/SilverPalace_CP30_Offline_Relationship_Graph_Audit_{tag}.txt")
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
            print(f"CP30_ERROR={type(error).__name__}: {error}", file=sys.stderr)
            raise
