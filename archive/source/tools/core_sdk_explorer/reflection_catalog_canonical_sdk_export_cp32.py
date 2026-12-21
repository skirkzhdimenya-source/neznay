#!/usr/bin/env python3
import collections
import copy
import gzip
import hashlib
import io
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
EXPECTED_TYPE_CATEGORIES = {
    "UCLASS": 8_542,
    "USCRIPTSTRUCT": 8_956,
    "UFUNCTION": 23_141,
}
EXPECTED_SOURCE_CHAIN_REFERENCES = 32_779
EXPECTED_UNIQUE_CHAINS = 32_726
EXPECTED_SHARED_HEADS = 53
EXPECTED_ALIAS_TYPES = 53
EXPECTED_DUPLICATE_FIELDS = 139
EXPECTED_FIELD_ADDRESS_OCCURRENCES = 132_413
EXPECTED_SUPERSTRUCT_EDGES = 12_557
EXPECTED_SUPERSTRUCT_NULLS = 28_082
EXPECTED_FFIELD_NEXT_EDGES = 99_548
SCHEMA_VERSION = "silver-palace-core-sdk/1"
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
        fail(f"{label}: unsupported pointer type {type(value).__name__}")
    if result < 0 or result > 0xFFFFFFFFFFFFFFFF:
        fail(f"{label}: pointer outside uint64")
    return result


def fmt(value):
    return None if not value else f"0x{value:X}"


def stub_address(stub, label, allow_null=False):
    if stub is None:
        if allow_null:
            return 0
        fail(f"{label}: missing object stub")
    if not isinstance(stub, dict):
        fail(f"{label}: malformed object stub")
    return ptr(stub.get("address"), label, allow_null=allow_null)


def cycle_count(nodes, edges):
    state = {}
    cycles = 0
    for start in nodes:
        if state.get(start, 0):
            continue
        path = []
        positions = {}
        current = start
        while current in edges and state.get(current, 0) == 0:
            if current in positions:
                cycles += 1
                break
            positions[current] = len(path)
            path.append(current)
            current = edges[current]
        for address in path:
            state[address] = 2
    return cycles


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
    saw_field = False
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        for index, line in enumerate(handle):
            if not line.endswith("\n"):
                fail(f"JSONL row {index} lacks final newline")
            row = json.loads(line)
            if row.get("catalog_record_index") != index:
                fail(f"catalog_record_index mismatch at row {index}")
            row_count += 1
            kind = row.get("record_type")
            address = ptr(row.get("address"), f"row {index} address")
            if kind == "reflected_type":
                if saw_field:
                    fail("Input ordering changed: reflected_type found after reflected_field")
                category = row.get("source_category")
                if category not in EXPECTED_TYPE_CATEGORIES:
                    fail(f"Unexpected type category at row {index}: {category!r}")
                if address in types:
                    fail(f"Duplicate reflected type address: {fmt(address)}")
                types[address] = row
                category_counts[category] += 1
            elif kind == "reflected_field":
                saw_field = True
                if address in fields:
                    fail(f"Duplicate FField address: {fmt(address)}")
                fields[address] = row
            else:
                fail(f"Unexpected record_type at row {index}: {kind!r}")

    if row_count != EXPECTED_ROWS or len(types) != EXPECTED_TYPES or len(fields) != EXPECTED_FIELDS:
        fail(f"Catalog totals differ: rows={row_count}, types={len(types)}, fields={len(fields)}")
    if dict(category_counts) != EXPECTED_TYPE_CATEGORIES:
        fail(f"Type category counts differ: {dict(category_counts)!r}")
    if set(types).intersection(fields):
        fail("Reflected type and FField address spaces unexpectedly overlap")
    return size, digest, types, fields, row_count, category_counts


def build_model(types, fields):
    head_sources = collections.defaultdict(list)
    memberships = collections.defaultdict(list)
    source_chain_references = 0
    null_head_types = 0

    for source_address, source in types.items():
        if source.get("row_status") != "OK":
            fail(f"Partial reflected type row: {source.get('name')!r}")
        child = source.get("child_properties")
        if not isinstance(child, dict):
            fail(f"Missing child_properties object on {source.get('name')!r}")
        head = ptr(child.get("head"), "ChildProperties head", allow_null=True)
        members = child.get("field_addresses")
        if not isinstance(members, list):
            fail(f"field_addresses is not a list on {source.get('name')!r}")
        parsed = [ptr(value, "ChildProperties member") for value in members]
        if child.get("field_count") != len(parsed):
            fail(f"ChildProperties field_count mismatch on {source.get('name')!r}")
        if head == 0:
            null_head_types += 1
            if parsed or child.get("chain_status") != "NULL_HEAD":
                fail(f"Invalid NULL_HEAD row on {source.get('name')!r}")
            continue
        source_chain_references += 1
        if not parsed or parsed[0] != head:
            fail(f"ChildProperties head does not equal first member on {source.get('name')!r}")
        if len(set(parsed)) != len(parsed):
            fail(f"Repeated field within one chain on {source.get('name')!r}")
        if child.get("chain_status") != "NULL_TERMINATED":
            fail(f"Non-NULL-terminated chain on {source.get('name')!r}")
        head_sources[head].append((source_address, source, parsed))
        for position, field_address in enumerate(parsed):
            memberships[field_address].append({
                "source_address": source_address,
                "head": head,
                "position": position,
            })

    missing = set(fields) - set(memberships)
    unknown_members = set(memberships) - set(fields)
    if missing:
        fail(f"{len(missing)} FFields are absent from every ChildProperties chain")
    if unknown_members:
        fail(f"{len(unknown_members)} ChildProperties members are absent from the FField catalog")

    alias_to_canonical = {}
    alias_rows = []
    chain_rows = []
    chain_by_head = {}
    canonical_owner_by_head = {}
    duplicate_field_addresses = set()
    multi_source_heads = 0
    shared_head_count = 0
    canonical_outer_class_counts = collections.Counter()
    field_occurrence_counts = collections.Counter()

    for head, sources in sorted(head_sources.items()):
        if len(sources) > 2:
            multi_source_heads += 1
            fail(f"ChildProperties head {fmt(head)} has {len(sources)} source types")
        source_addresses = [item[0] for item in sources]
        source_rows = [item[1] for item in sources]
        sequences = [item[2] for item in sources]
        if any(sequence != sequences[0] for sequence in sequences[1:]):
            fail(f"Sources of head {fmt(head)} disagree on the full field chain")
        sequence = sequences[0]

        first_field = fields.get(head)
        if first_field is None:
            fail(f"ChildProperties head {fmt(head)} is not an exported FField")
        first_owner = first_field.get("owner") or {}
        if first_owner.get("tag") != 1:
            fail(f"First FField at {fmt(head)} has unexpected Owner tag {first_owner.get('tag')!r}")
        canonical_owner = ptr(first_owner.get("address"), "canonical FField Owner")
        if canonical_owner not in source_addresses:
            fail(f"FField Owner {fmt(canonical_owner)} is not a source of shared head {fmt(head)}")

        aliases = []
        if len(sources) == 2:
            shared_head_count += 1
            left, right = source_rows
            classes = {left.get("object_class"), right.get("object_class")}
            if classes != {"Function", "LuaFunction"}:
                fail(f"Shared head {fmt(head)} is not a Function/LuaFunction pair")
            canonical_index = 0 if left.get("object_class") == "Function" else 1
            alias_index = 1 - canonical_index
            canonical = source_rows[canonical_index]
            alias = source_rows[alias_index]
            canonical_address = source_addresses[canonical_index]
            alias_address = source_addresses[alias_index]
            if canonical_owner != canonical_address:
                fail(f"Shared head {fmt(head)} is not owned by its canonical Function")
            if canonical.get("name") != alias.get("name"):
                fail(f"Function/LuaFunction reflected names differ at head {fmt(head)}")
            canonical_outer = canonical.get("outer")
            alias_outer = alias.get("outer")
            canonical_outer_address = stub_address(canonical_outer, "canonical Function Outer")
            alias_outer_address = stub_address(alias_outer, "LuaFunction Outer")
            if canonical_outer_address == alias_outer_address:
                fail(f"Function/LuaFunction Outers unexpectedly share an address at head {fmt(head)}")
            if canonical_outer.get("object_class") not in ("Class", "WidgetBlueprintGeneratedClass"):
                fail(f"Unexpected canonical Function Outer class at head {fmt(head)}")
            if alias_outer.get("object_class") != "LuaOverridesClass":
                fail(f"Unexpected LuaFunction Outer class at head {fmt(head)}")
            if alias_outer.get("name") != f"LUA_OVERRIDES_{canonical_outer.get('name')}":
                fail(f"Unexpected LuaFunction Outer name at head {fmt(head)}")
            canonical_outer_class_counts[canonical_outer.get("object_class")] += 1
            alias_to_canonical[alias_address] = canonical_address
            aliases.append(alias_address)
            alias_rows.append({
                "record_type": "sdk_alias",
                "alias_type_ref": fmt(alias_address),
                "canonical_type_ref": fmt(canonical_address),
                "shared_chain_ref": fmt(head),
                "alias_kind": "LUA_OVERRIDES_SHARED_FUNCTION_CHAIN",
                "alias_outer_ref": fmt(alias_outer_address),
                "alias_outer_name": alias_outer.get("name"),
                "alias_outer_class": alias_outer.get("object_class"),
            })
            for field_address in sequence:
                duplicate_field_addresses.add(field_address)
        else:
            if canonical_owner != source_addresses[0]:
                fail(f"Unique ChildProperties head {fmt(head)} is not owned by its only source type")

        for source_address, source, source_sequence in sources:
            if source_sequence != sequence:
                fail(f"Internal source sequence mismatch at head {fmt(head)}")
            for position, field_address in enumerate(sequence):
                field = fields[field_address]
                owner = field.get("owner") or {}
                owner_address = ptr(owner.get("address"), "FField Owner")
                if owner.get("tag") != 1 or owner_address != canonical_owner:
                    fail(f"FField {fmt(field_address)} Owner mismatch for head {fmt(head)}")
                if field.get("childproperties_source_category") != source.get("source_category"):
                    fail(f"FField source-category mismatch at {fmt(field_address)}")
                next_address = ptr(field.get("next"), "FField.Next", allow_null=True)
                expected_next = sequence[position + 1] if position + 1 < len(sequence) else 0
                if next_address != expected_next:
                    fail(f"FField.Next order mismatch at {fmt(field_address)}")
                field_occurrence_counts[field_address] += 1

        ordered_source_addresses = [canonical_owner] + [
            address for address in source_addresses if address != canonical_owner
        ]
        chain_rows.append({
            "record_type": "sdk_chain",
            "chain_ref": fmt(head),
            "canonical_owner_type_ref": fmt(canonical_owner),
            "source_type_refs": [fmt(address) for address in ordered_source_addresses],
            "alias_type_refs": [fmt(address) for address in aliases],
            "field_refs": [fmt(address) for address in sequence],
            "field_count": len(sequence),
            "termination": "NULL",
        })
        chain_by_head[head] = {
            "canonical_owner": canonical_owner,
            "source_addresses": source_addresses,
            "field_addresses": sequence,
            "aliases": aliases,
        }
        canonical_owner_by_head[head] = canonical_owner

    membership_distribution = collections.Counter(len(items) for items in memberships.values())
    duplicate_extras = sum(len(items) - 1 for items in memberships.values())
    if duplicate_field_addresses != {address for address, items in memberships.items() if len(items) > 1}:
        fail("Shared-chain alias map does not account for every duplicated FField membership")
    if any(len(items) not in (1, 2) for items in memberships.values()):
        fail("Unexpected FField membership multiplicity")
    if any(len(items) == 2 and items[0]["head"] != items[1]["head"] for items in memberships.values()):
        fail("A duplicated FField belongs to different ChildProperties heads")
    if any(field_occurrence_counts[address] != len(memberships[address]) for address in fields):
        fail("Internal canonical field occurrence accounting mismatch")

    # Every FField must have one canonical Owner type, one resolvable Next link or NULL,
    # and a source category matching that Owner. The shared LuaFunction source is an alias,
    # not a second Owner.
    field_owner_refs = {}
    next_edges = {}
    next_terminals = 0
    for field_address, field in fields.items():
        if field.get("row_status") != "OK":
            fail(f"Partial FField row at {fmt(field_address)}")
        owner = field.get("owner")
        if not isinstance(owner, dict) or owner.get("tag") != 1:
            fail(f"Missing or invalid tagged FField Owner at {fmt(field_address)}")
        owner_address = ptr(owner.get("address"), "FField Owner")
        if owner_address not in types:
            fail(f"FField Owner does not resolve to an exported type at {fmt(field_address)}")
        if owner_address != canonical_owner_by_head[memberships[field_address][0]["head"]]:
            fail(f"FField canonical Owner differs from its chain canonical owner at {fmt(field_address)}")
        if field.get("childproperties_source_category") != types[owner_address].get("source_category"):
            fail(f"FField Owner category mismatch at {fmt(field_address)}")
        field_owner_refs[field_address] = owner_address
        next_address = ptr(field.get("next"), "FField.Next", allow_null=True)
        if next_address == 0:
            next_terminals += 1
        else:
            if next_address not in fields:
                fail(f"FField.Next target is not exported at {fmt(field_address)}: {fmt(next_address)}")
            next_edges[field_address] = next_address
    next_cycles = cycle_count(set(fields), next_edges)
    if next_cycles:
        fail(f"FField.Next graph has {next_cycles} cycles")

    # Validate that every chain's successor pointers remain within the same canonical Owner.
    for source_address, target_address in next_edges.items():
        if field_owner_refs[source_address] != field_owner_refs[target_address]:
            fail(f"FField.Next crosses canonical Owner: {fmt(source_address)} -> {fmt(target_address)}")

    super_edges = {}
    superstruct_nulls = 0
    superstruct_category_edges = collections.Counter()
    superstruct_metadata_mismatches = []
    for address, row in types.items():
        stub = row.get("super_struct")
        if stub is None:
            superstruct_nulls += 1
            continue
        if not isinstance(stub, dict):
            fail(f"Malformed SuperStruct stub on {row.get('name')!r}")
        if stub.get("status") == "NOT_IN_UOBJECT_REGISTRY":
            fail(f"SuperStruct target is outside the committed UObject registry at {fmt(address)}")
        target_address = stub_address(stub, "SuperStruct target")
        target = types.get(target_address)
        if target is None:
            fail(f"SuperStruct target is not exported as a reflected type: {fmt(target_address)}")
        for key in ("name", "object_class"):
            if stub.get(key) != target.get(key):
                superstruct_metadata_mismatches.append((fmt(address), key, stub.get(key), target.get(key), fmt(target_address)))
        super_edges[address] = target_address
        superstruct_category_edges[(row.get("source_category"), target.get("source_category"))] += 1
    if superstruct_metadata_mismatches:
        fail(f"SuperStruct stub metadata mismatches: {superstruct_metadata_mismatches[:MAX_EXAMPLES]!r}")
    superstruct_cycles = cycle_count(set(types), super_edges)
    if superstruct_cycles:
        fail(f"SuperStruct graph has {superstruct_cycles} cycles")

    outer_stub_count = 0
    outer_address_count = 0
    outer_targets_exported_as_types = 0
    outer_examples = []
    for address, row in types.items():
        stub = row.get("outer")
        if stub is None:
            continue
        outer_stub_count += 1
        if isinstance(stub, dict) and stub.get("address") is not None:
            outer_address_count += 1
            outer_address = ptr(stub.get("address"), "Outer address")
            if outer_address in types:
                outer_targets_exported_as_types += 1
            elif len(outer_examples) < MAX_EXAMPLES:
                outer_examples.append((fmt(address), row.get("name"), fmt(outer_address), stub.get("name"), stub.get("object_class")))

    type_records = []
    for address, row in sorted(types.items()):
        canonical_address = alias_to_canonical.get(address, address)
        child = row["child_properties"]
        head = ptr(child.get("head"), "ChildProperties head", allow_null=True)
        role = "NO_CHAIN" if not head else "ALIAS" if address in alias_to_canonical else "CANONICAL_OWNER"
        source_metadata = {
            key: value
            for key, value in row.items()
            if key not in ("record_type", "catalog_record_index", "address", "child_properties")
        }
        source_metadata["child_properties"] = {
            key: value for key, value in child.items() if key != "field_addresses"
        }
        source_metadata["child_properties_field_addresses_stored_in_sdk_chain"] = bool(head)
        super_stub = row.get("super_struct")
        super_ref = None if super_stub is None else fmt(ptr(super_stub.get("address"), "SuperStruct reference"))
        type_records.append({
            "record_type": "sdk_type",
            "address": fmt(address),
            "name": row.get("name"),
            "object_class": row.get("object_class"),
            "source_category": row.get("source_category"),
            "canonical_type_ref": fmt(canonical_address),
            "alias_of": None if canonical_address == address else fmt(canonical_address),
            "super_struct_ref": super_ref,
            "child_chain_ref": None if not head else fmt(head),
            "child_chain_role": role,
            "source_metadata": source_metadata,
        })

    field_records = []
    for address, row in sorted(fields.items()):
        owner = row["owner"]
        next_address = ptr(row.get("next"), "FField.Next", allow_null=True)
        source_metadata = {
            key: value
            for key, value in row.items()
            if key not in ("record_type", "catalog_record_index", "address", "owner", "next")
        }
        field_records.append({
            "record_type": "sdk_field",
            "address": fmt(address),
            "owner_type_ref": fmt(field_owner_refs[address]),
            "owner_tag": owner.get("tag"),
            "next_field_ref": None if not next_address else fmt(next_address),
            "source_metadata": source_metadata,
        })

    for head, chain in chain_by_head.items():
        if not chain["field_addresses"] or chain["field_addresses"][0] != head:
            fail(f"Canonical chain row has an invalid first member at {fmt(head)}")
    if sum(len(row["field_refs"]) for row in chain_rows) != len(fields):
        fail("Canonical chain field references are not one-to-one with FField records")

    total_rows = 1 + len(type_records) + len(chain_rows) + len(alias_rows) + len(field_records)
    summary = {
        "type_records": len(type_records),
        "field_records": len(field_records),
        "chain_records": len(chain_rows),
        "alias_records": len(alias_rows),
        "canonical_export_records": total_rows,
        "type_chain_references": source_chain_references,
        "null_head_types": null_head_types,
        "unique_canonical_chains": len(chain_rows),
        "field_address_occurrences_before_dedup": sum(len(items) for items in memberships.values()),
        "field_address_references_after_dedup": sum(len(row["field_refs"]) for row in chain_rows),
        "duplicate_field_addresses": len(duplicate_field_addresses),
        "duplicate_membership_extras_removed": duplicate_extras,
        "membership_distribution": membership_distribution,
        "superstruct_edges": len(super_edges),
        "superstruct_nulls": superstruct_nulls,
        "superstruct_category_edges": superstruct_category_edges,
        "superstruct_cycles": superstruct_cycles,
        "ffield_next_edges": len(next_edges),
        "ffield_next_null_terminals": next_terminals,
        "ffield_next_cycles": next_cycles,
        "outer_stub_count": outer_stub_count,
        "outer_address_count": outer_address_count,
        "outer_targets_also_exported_as_types": outer_targets_exported_as_types,
        "outer_external_examples": outer_examples,
        "canonical_outer_class_counts": canonical_outer_class_counts,
    }

    manifest = {
        "record_type": "sdk_manifest",
        "schema_version": SCHEMA_VERSION,
        "source_catalog_sha256": EXPECTED_INPUT_SHA256,
        "source_catalog_bytes": EXPECTED_INPUT_BYTES,
        "address_format": "hexadecimal string",
        "canonicalization": {
            "shared_function_luafunction_chains": "one sdk_chain and one set of sdk_field records; LuaFunction remains an sdk_type with alias_of pointing to canonical Function",
            "field_owner": "canonical Function for shared LuaFunction chains",
            "chain_termination": "NULL",
        },
        "record_counts": {
            "sdk_type": len(type_records),
            "sdk_chain": len(chain_rows),
            "sdk_alias": len(alias_rows),
            "sdk_field": len(field_records),
            "total": total_rows,
        },
    }
    records = [manifest] + type_records + chain_rows + alias_rows + field_records
    return records, summary


def audit_expected(summary):
    expected = {
        "type_records": EXPECTED_TYPES,
        "field_records": EXPECTED_FIELDS,
        "chain_records": EXPECTED_UNIQUE_CHAINS,
        "alias_records": EXPECTED_ALIAS_TYPES,
        "type_chain_references": EXPECTED_SOURCE_CHAIN_REFERENCES,
        "null_head_types": EXPECTED_TYPES - EXPECTED_SOURCE_CHAIN_REFERENCES,
        "field_address_occurrences_before_dedup": EXPECTED_FIELD_ADDRESS_OCCURRENCES,
        "field_address_references_after_dedup": EXPECTED_FIELDS,
        "duplicate_field_addresses": EXPECTED_DUPLICATE_FIELDS,
        "duplicate_membership_extras_removed": EXPECTED_DUPLICATE_FIELDS,
        "superstruct_edges": EXPECTED_SUPERSTRUCT_EDGES,
        "superstruct_nulls": EXPECTED_SUPERSTRUCT_NULLS,
        "ffield_next_edges": EXPECTED_FFIELD_NEXT_EDGES,
        "ffield_next_null_terminals": EXPECTED_UNIQUE_CHAINS,
    }
    for key, value in expected.items():
        if summary.get(key) != value:
            fail(f"CP32 acceptance mismatch for {key}: got {summary.get(key)!r}, expected {value!r}")
    if summary["superstruct_cycles"] != 0 or summary["ffield_next_cycles"] != 0:
        fail("CP32 graph cycle gate failed")
    if dict(summary["membership_distribution"]) != {
        1: EXPECTED_FIELDS - EXPECTED_DUPLICATE_FIELDS,
        2: EXPECTED_DUPLICATE_FIELDS,
    }:
        fail(f"Canonical FField membership distribution changed: {dict(summary['membership_distribution'])!r}")
    if dict(summary["canonical_outer_class_counts"]) != {"Class": 50, "WidgetBlueprintGeneratedClass": 3}:
        fail(f"CP31 canonical Outer class distribution changed: {summary['canonical_outer_class_counts']!r}")
    expected_export_records = 1 + EXPECTED_TYPES + EXPECTED_UNIQUE_CHAINS + EXPECTED_ALIAS_TYPES + EXPECTED_FIELDS
    if summary["canonical_export_records"] != expected_export_records:
        fail(f"Canonical SDK record count mismatch: {summary['canonical_export_records']!r}")


def write_jsonl_gzip(path, records):
    partial = Path(str(path) + ".partial")
    if partial.exists():
        fail(f"Refusing to overwrite existing partial output: {partial}")
    if path.exists():
        fail(f"Refusing to overwrite existing output: {path}")
    with partial.open("wb") as raw:
        with gzip.GzipFile(filename="", fileobj=raw, mode="wb", compresslevel=6, mtime=0) as compressed:
            with io.TextIOWrapper(compressed, encoding="utf-8", newline="\n") as text_handle:
                for record in records:
                    text_handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")
    partial.replace(path)


def self_test():
    if ptr("0x10", "test") != 16 or ptr(16, "test") != 16:
        fail("CP32 pointer parser self-test failed")
    if ptr(None, "test", allow_null=True) != 0:
        fail("CP32 null pointer self-test failed")
    if cycle_count({1, 2, 3}, {1: 2, 2: 3}) != 0:
        fail("CP32 acyclic graph self-test failed")
    if cycle_count({1, 2, 3}, {1: 2, 2: 1}) != 1:
        fail("CP32 cyclic graph self-test failed")

    canonical = {
        "record_type": "reflected_type",
        "address": "0x100",
        "name": "OnActivate",
        "object_class": "Function",
        "source_category": "UFUNCTION",
        "row_status": "OK",
        "outer": {"address": "0x900", "name": "BP_Test_C", "object_class": "WidgetBlueprintGeneratedClass"},
        "super_struct": None,
        "child_properties": {
            "head": "0x500", "chain_status": "NULL_TERMINATED",
            "field_count": 2, "field_addresses": ["0x500", "0x510"],
        },
    }
    alias = {
        "record_type": "reflected_type",
        "address": "0x200",
        "name": "OnActivate",
        "object_class": "LuaFunction",
        "source_category": "UFUNCTION",
        "row_status": "OK",
        "outer": {"address": "0xA00", "name": "LUA_OVERRIDES_BP_Test_C", "object_class": "LuaOverridesClass"},
        "super_struct": None,
        "child_properties": {
            "head": "0x500", "chain_status": "NULL_TERMINATED",
            "field_count": 2, "field_addresses": ["0x500", "0x510"],
        },
    }
    unique = {
        "record_type": "reflected_type",
        "address": "0x300",
        "name": "FTest",
        "object_class": "ScriptStruct",
        "source_category": "USCRIPTSTRUCT",
        "row_status": "OK",
        "outer": None,
        "super_struct": None,
        "child_properties": {
            "head": "0x600", "chain_status": "NULL_TERMINATED",
            "field_count": 1, "field_addresses": ["0x600"],
        },
    }
    fields = {
        0x500: {"record_type": "reflected_field", "address": "0x500", "row_status": "OK",
                "owner": {"address": "0x100", "tag": 1}, "next": "0x510",
                "childproperties_source_category": "UFUNCTION"},
        0x510: {"record_type": "reflected_field", "address": "0x510", "row_status": "OK",
                "owner": {"address": "0x100", "tag": 1}, "next": "0x0",
                "childproperties_source_category": "UFUNCTION"},
        0x600: {"record_type": "reflected_field", "address": "0x600", "row_status": "OK",
                "owner": {"address": "0x300", "tag": 1}, "next": "0x0",
                "childproperties_source_category": "USCRIPTSTRUCT"},
    }
    records, summary = build_model({0x100: canonical, 0x200: alias, 0x300: unique}, fields)
    if summary["type_records"] != 3 or summary["field_records"] != 3:
        fail("CP32 synthetic type/field export self-test failed")
    if summary["chain_records"] != 2 or summary["alias_records"] != 1:
        fail("CP32 synthetic chain/alias de-duplication self-test failed")
    if summary["field_address_occurrences_before_dedup"] != 5:
        fail("CP32 synthetic pre-dedup occurrence count self-test failed")
    if summary["field_address_references_after_dedup"] != 3:
        fail("CP32 synthetic canonical field-reference count self-test failed")
    alias_type = next(row for row in records if row.get("record_type") == "sdk_type" and row["address"] == "0x200")
    if alias_type["alias_of"] != "0x100" or alias_type["child_chain_role"] != "ALIAS":
        fail("CP32 synthetic alias-to-canonical reference self-test failed")
    exported_fields = [row for row in records if row.get("record_type") == "sdk_field"]
    if len({row["address"] for row in exported_fields}) != 3:
        fail("CP32 synthetic unique field-address export self-test failed")

    invalid = copy.deepcopy(alias)
    invalid["outer"]["name"] = "LUA_OVERRIDES_Wrong"
    try:
        build_model({0x100: canonical, 0x200: invalid}, {0x500: fields[0x500], 0x510: fields[0x510]})
    except RuntimeError:
        pass
    else:
        fail("CP32 synthetic invalid LuaOverrides Outer name was accepted")

    invalid_fields = copy.deepcopy(fields)
    invalid_fields[0x510]["next"] = "0x500"
    try:
        build_model({0x100: canonical, 0x200: alias}, {0x500: fields[0x500], 0x510: invalid_fields[0x510]})
    except RuntimeError:
        pass
    else:
        fail("CP32 synthetic FField.Next cycle/order mismatch was accepted")

    print("CP32_POINTER_PARSER_SELF_TEST=PASS")
    print("CP32_GRAPH_CYCLE_SELF_TEST=PASS")
    print("CP32_CANONICAL_CHAIN_DEDUP_SELF_TEST=PASS")
    print("CP32_FUNCTION_LUAFUNCTION_ALIAS_SELF_TEST=PASS")
    print("CP32_FIELD_OWNER_AND_NEXT_LINK_SELF_TEST=PASS")
    print("CP32_NEGATIVE_ALIAS_OUTER_GUARD_SELF_TEST=PASS")
    print("CP32_NEGATIVE_NEXT_LINK_GUARD_SELF_TEST=PASS")
    print("CP32_SELF_TEST=PASS")


def run():
    started = datetime.now().astimezone()
    input_bytes, input_sha, types, fields, input_rows, category_counts = load_catalog(INPUT)
    records, summary = build_model(types, fields, enforce_cp32=True)
    audit_expected(summary)

    tag = started.strftime("%Y%m%d_%H%M%S")
    output_gz = Path(f"/tmp/SilverPalace_SDK_Canonical_CP32_{tag}.jsonl.gz")
    output_report = Path(f"/tmp/SilverPalace_CP32_Canonical_SDK_Export_{tag}.txt")
    write_jsonl_gzip(output_gz, records)
    output_bytes = output_gz.stat().st_size
    output_sha = sha256_file(output_gz)

    reopened_records = 0
    reopened_counts = collections.Counter()
    with gzip.open(output_gz, "rt", encoding="utf-8", newline="") as handle:
        for index, line in enumerate(handle):
            if not line.endswith("\n"):
                fail(f"Canonical SDK JSONL row {index} lacks final newline")
            row = json.loads(line)
            reopened_records += 1
            reopened_counts[row.get("record_type")] += 1
    expected_reopened = {
        "sdk_manifest": 1,
        "sdk_type": EXPECTED_TYPES,
        "sdk_chain": EXPECTED_UNIQUE_CHAINS,
        "sdk_alias": EXPECTED_ALIAS_TYPES,
        "sdk_field": EXPECTED_FIELDS,
    }
    if dict(reopened_counts) != expected_reopened:
        fail(f"Canonical SDK output readback counts differ: {dict(reopened_counts)!r}")
    if reopened_records != summary["canonical_export_records"]:
        fail("Canonical SDK output total row readback mismatch")

    report = [
        "SILVER PALACE CP32 — CANONICAL OFFLINE SDK EXPORT / COMPLETENESS REVIEW",
        "=======================================================================",
        "Reads only the corrected CP29 gzip. No core read, process attach, live-memory read, game write or IDA mutation.",
        f"INPUT_PATH={INPUT}",
        f"INPUT_BYTES={input_bytes}",
        f"INPUT_SHA256={input_sha}",
        f"INPUT_JSONL_ROWS={input_rows}",
        f"INPUT_TYPE_ROWS={len(types)}",
        f"INPUT_FIELD_ROWS={len(fields)}",
        f"INPUT_TYPE_CATEGORY_COUNTS={dict(category_counts)!r}",
        "",
        "CANONICAL EXPORT",
        f"SDK_SCHEMA_VERSION={SCHEMA_VERSION}",
        f"SDK_OUTPUT_PATH={output_gz}",
        f"SDK_OUTPUT_BYTES={output_bytes}",
        f"SDK_OUTPUT_SHA256={output_sha}",
        f"SDK_OUTPUT_JSONL_ROWS={reopened_records}",
        f"SDK_OUTPUT_RECORD_COUNTS={dict(sorted(reopened_counts.items()))!r}",
        f"SDK_TYPE_COVERAGE={summary['type_records']}/{len(types)}",
        f"SDK_FIELD_COVERAGE={summary['field_records']}/{len(fields)}",
        f"SDK_UNIQUE_CHAIN_RECORDS={summary['chain_records']}",
        f"SDK_ALIAS_RECORDS={summary['alias_records']}",
        "",
        "CANONICAL CHILDPROPERTIES / FFIELD DEDUPLICATION",
        f"TYPE_CHILD_CHAIN_REFERENCES={summary['type_chain_references']}",
        f"TYPE_ROWS_WITH_NULL_CHILD_HEAD={summary['null_head_types']}",
        f"UNIQUE_CANONICAL_CHAINS={summary['unique_canonical_chains']}",
        f"FIELD_ADDRESS_OCCURRENCES_BEFORE_DEDUP={summary['field_address_occurrences_before_dedup']}",
        f"CANONICAL_FIELD_REFERENCES_AFTER_DEDUP={summary['field_address_references_after_dedup']}",
        f"DUPLICATE_FIELD_ADDRESSES_RECONCILED={summary['duplicate_field_addresses']}",
        f"DUPLICATE_MEMBERSHIP_OCCURRENCES_REMOVED={summary['duplicate_membership_extras_removed']}",
        f"FIELD_MEMBERSHIP_DISTRIBUTION={dict(sorted(summary['membership_distribution'].items()))!r}",
        f"CANONICAL_OUTER_CLASS_DISTRIBUTION={dict(sorted(summary['canonical_outer_class_counts'].items()))!r}",
        "",
        "SUPERSTRUCT REFERENCE COVERAGE",
        f"SUPERSTRUCT_EXPORTED_TYPE_EDGES={summary['superstruct_edges']}",
        f"SUPERSTRUCT_NULL_ROOTS={summary['superstruct_nulls']}",
        f"SUPERSTRUCT_CATEGORY_EDGE_COUNTS={dict(sorted(summary['superstruct_category_edges'].items()))!r}",
        f"SUPERSTRUCT_GRAPH_CYCLES={summary['superstruct_cycles']}",
        "",
        "FFIELD OWNER / NEXT REFERENCE COVERAGE",
        f"FIELD_OWNER_REFERENCES_RESOLVED={summary['field_records']}/{summary['field_records']}",
        f"FFIELD_NEXT_EXPORTED_EDGES={summary['ffield_next_edges']}",
        f"FFIELD_NEXT_NULL_TERMINALS={summary['ffield_next_null_terminals']}",
        f"FFIELD_NEXT_GRAPH_CYCLES={summary['ffield_next_cycles']}",
        "",
        "OUTER STUB COVERAGE (EXTERNAL OBJECTS ARE RETAINED AS SOURCE METADATA)",
        f"TYPE_ROWS_WITH_OUTER_STUB={summary['outer_stub_count']}",
        f"OUTER_STUBS_WITH_ADDRESS={summary['outer_address_count']}",
        f"OUTER_TARGETS_ALSO_EXPORTED_AS_REFLECTED_TYPES={summary['outer_targets_also_exported_as_types']}",
        f"OUTER_EXTERNAL_EXAMPLES={summary['outer_external_examples']!r}",
        "",
        "INTEGRITY SUMMARY",
        f"CANONICAL_EXPORT_RECORDS={summary['canonical_export_records']}",
        "TYPE_ADDRESS_COVERAGE=100%",
        "FIELD_ADDRESS_COVERAGE=100%",
        "CHAIN_FIELD_REFERENCE_COVERAGE=100%",
        "FIELD_OWNER_REFERENCE_COVERAGE=100%",
        "FFIELD_NEXT_REFERENCE_COVERAGE=100%",
        "SUPERSTRUCT_REFERENCE_COVERAGE=100%",
        "ALIAS_RELATIONSHIP_COVERAGE=100%",
        "CORE_READ=NO",
        "NEW_CORE_CAPTURE=NO",
        "PROCESS_ATTACHED=NO",
        "LIVE_MEMORY_READ=NO",
        "GAME_MEMORY_WRITTEN=NO",
        "IDA_CHANGED=NO",
        "FPropertyLayoutValidated=NO",
        "AUDIT_STATUS=COMPLETE",
    ]
    output_report.write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    print(f"REPORT_PATH={output_report}")
    print(f"REPORT_BYTES={output_report.stat().st_size}")
    print(f"REPORT_SHA256={sha256_file(output_report)}")
    print("PROBE_EXIT_STATUS=0")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        self_test()
    else:
        try:
            run()
        except SystemExit:
            raise
        except Exception as error:
            print(f"CP32_ERROR={type(error).__name__}: {error}", file=sys.stderr)
            raise
