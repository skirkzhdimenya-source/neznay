#!/usr/bin/env python3
import collections
import copy
import gzip
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

DEFAULT_INPUT = Path("/tmp/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz")
EXPECTED_INPUT_BYTES = 15_191_073
EXPECTED_INPUT_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
SCHEMA_VERSION = "silver-palace-core-sdk/1"
EXPECTED_COUNTS = {
    "sdk_type": 40_639,
    "sdk_chain": 32_726,
    "sdk_alias": 53,
    "sdk_field": 132_274,
    "total": 205_693,
}
EXPECTED_CATEGORIES = {
    "UCLASS": 8_542,
    "USCRIPTSTRUCT": 8_956,
    "UFUNCTION": 23_141,
}
EXPECTED_SUPERSTRUCT_EDGES = 12_557
EXPECTED_SUPERSTRUCT_NULLS = 28_082
EXPECTED_FFIELD_NEXT_EDGES = 99_548
EXPECTED_FFIELD_NEXT_TERMINALS = 32_726
EXPECTED_OUTER_STUBS = 40_639
EXPECTED_OUTER_TARGETS_IN_EXPORTED_TYPES = 22_469
EXPECTED_SOURCE_CHAIN_REFERENCES = 32_779
EXPECTED_NULL_CHAIN_REFERENCES = 7_860
EXPECTED_ALIAS_FIELDS = 139
EXPECTED_ALIAS_OUTER_CLASSES = {
    "Class": 50,
    "WidgetBlueprintGeneratedClass": 3,
}
MAX_EXAMPLES = 32


class AuditError(RuntimeError):
    pass


def fail(message):
    raise AuditError(message)


def require(condition, message):
    if not condition:
        fail(message)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def reject_duplicate_json_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            fail(f"Duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def address(value, label, allow_null=False, allow_zero_sentinel=False):
    if value is None:
        if allow_null:
            return None
        fail(f"{label}: null reference is not allowed")
    require(isinstance(value, str), f"{label}: expected hexadecimal string, got {type(value).__name__}")
    require(re.fullmatch(r"0x[0-9A-F]+", value) is not None, f"{label}: non-canonical address {value!r}")
    parsed = int(value[2:], 16)
    if parsed == 0:
        require(allow_null and allow_zero_sentinel and value == "0x0",
                f"{label}: zero address must be represented as null")
        return None
    return parsed


def address_text(value):
    return None if value is None else f"0x{value:X}"


def graph_cycle_count(nodes, edges):
    state = {}
    cycles = 0
    for start in nodes:
        if state.get(start, 0):
            continue
        path = []
        positions = {}
        current = start
        while current is not None and current in edges and state.get(current, 0) == 0:
            if current in positions:
                cycles += 1
                break
            positions[current] = len(path)
            path.append(current)
            current = edges[current]
        for item in path:
            state[item] = 2
    return cycles


def load_records(path):
    require(path.is_file(), f"Canonical CP32 SDK gzip missing: {path}")
    size = path.stat().st_size
    require(size == EXPECTED_INPUT_BYTES, f"SDK byte size mismatch: {size}, expected {EXPECTED_INPUT_BYTES}")
    digest = sha256_file(path)
    require(digest == EXPECTED_INPUT_SHA256, f"SDK SHA-256 mismatch: {digest}")

    records = []
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        for index, line in enumerate(handle):
            require(line.endswith("\n"), f"JSONL record {index} has no final newline")
            require(line.strip() != "", f"JSONL record {index} is blank")
            try:
                row = json.loads(line, object_pairs_hook=reject_duplicate_json_keys)
            except (json.JSONDecodeError, UnicodeDecodeError) as error:
                fail(f"JSONL parse failure at record {index}: {error}")
            require(isinstance(row, dict), f"JSONL record {index} is not an object")
            records.append(row)
    require(len(records) == EXPECTED_COUNTS["total"],
            f"JSONL record total mismatch: {len(records)}")
    return size, digest, records


def validate_records(records, enforce_snapshot=True):
    require(isinstance(records, list) and records, "SDK record list is empty")
    manifest = records[0]
    require(manifest.get("record_type") == "sdk_manifest", "First record is not sdk_manifest")
    require(sum(1 for row in records if row.get("record_type") == "sdk_manifest") == 1,
            "SDK must contain exactly one manifest")
    require(manifest.get("schema_version") == SCHEMA_VERSION,
            f"Unsupported schema version: {manifest.get('schema_version')!r}")
    require(manifest.get("address_format") == "hexadecimal string",
            "Manifest address_format mismatch")
    require(manifest.get("source_catalog_sha256") == "3c398b17fb856e69c99fe6bbba061a317617f493e06bd2a935469952336ab06b",
            "Manifest source_catalog_sha256 mismatch")
    require(manifest.get("source_catalog_bytes") == 15_676_358,
            "Manifest source_catalog_bytes mismatch")
    canonicalization = manifest.get("canonicalization")
    require(isinstance(canonicalization, dict), "Manifest canonicalization is missing")
    require(canonicalization.get("chain_termination") == "NULL",
            "Manifest chain termination is not NULL")
    require(
        canonicalization.get("shared_function_luafunction_chains") ==
        "one sdk_chain and one set of sdk_field records; LuaFunction remains an sdk_type with alias_of pointing to canonical Function",
        "Manifest shared Function/LuaFunction canonicalization rule changed"
    )
    require(
        canonicalization.get("field_owner") == "canonical Function for shared LuaFunction chains",
        "Manifest canonical FField owner rule changed"
    )

    rank = {"sdk_manifest": 0, "sdk_type": 1, "sdk_chain": 2, "sdk_alias": 3, "sdk_field": 4}
    counts = collections.Counter()
    previous_rank = 0
    types = {}
    chains = {}
    aliases = {}
    fields = {}
    category_counts = collections.Counter()

    for index, row in enumerate(records):
        kind = row.get("record_type")
        require(kind in rank, f"Unexpected record_type at row {index}: {kind!r}")
        current_rank = rank[kind]
        require(current_rank >= previous_rank, f"Record ordering regressed at row {index}: {kind}")
        previous_rank = current_rank
        counts[kind] += 1
        if kind == "sdk_type":
            parsed = address(row.get("address"), f"sdk_type[{index}].address")
            require(parsed not in types, f"Duplicate sdk_type address {row.get('address')}")
            require(isinstance(row.get("name"), str) and row["name"], f"Missing sdk_type name at {row.get('address')}")
            require(row.get("source_category") in EXPECTED_CATEGORIES,
                    f"Unexpected source_category at {row.get('address')}: {row.get('source_category')!r}")
            require(isinstance(row.get("source_metadata"), dict),
                    f"Missing source_metadata on sdk_type {row.get('address')}")
            types[parsed] = row
            category_counts[row["source_category"]] += 1
        elif kind == "sdk_chain":
            parsed = address(row.get("chain_ref"), f"sdk_chain[{index}].chain_ref")
            require(parsed not in chains, f"Duplicate sdk_chain ref {row.get('chain_ref')}")
            chains[parsed] = row
        elif kind == "sdk_alias":
            parsed = address(row.get("alias_type_ref"), f"sdk_alias[{index}].alias_type_ref")
            require(parsed not in aliases, f"Duplicate sdk_alias for {row.get('alias_type_ref')}")
            aliases[parsed] = row
        elif kind == "sdk_field":
            parsed = address(row.get("address"), f"sdk_field[{index}].address")
            require(parsed not in fields, f"Duplicate sdk_field address {row.get('address')}")
            require(isinstance(row.get("source_metadata"), dict),
                    f"Missing source_metadata on sdk_field {row.get('address')}")
            fields[parsed] = row

    expected_counts_in_manifest = manifest.get("record_counts")
    require(isinstance(expected_counts_in_manifest, dict), "Manifest record_counts is missing")
    require(expected_counts_in_manifest == {
        "sdk_type": counts["sdk_type"],
        "sdk_chain": counts["sdk_chain"],
        "sdk_alias": counts["sdk_alias"],
        "sdk_field": counts["sdk_field"],
        "total": len(records),
    }, f"Manifest record_counts disagree with actual rows: {expected_counts_in_manifest!r}")

    require(counts["sdk_manifest"] == 1, "Manifest record count is not one")
    require(counts["sdk_type"] == len(types), "Type record count mismatch")
    require(counts["sdk_chain"] == len(chains), "Chain record count mismatch")
    require(counts["sdk_alias"] == len(aliases), "Alias record count mismatch")
    require(counts["sdk_field"] == len(fields), "Field record count mismatch")
    require(not (set(types) & set(fields)), "Type and FField address sets overlap")
    if enforce_snapshot:
        require(dict(category_counts) == EXPECTED_CATEGORIES,
                f"Snapshot type category distribution mismatch: {dict(category_counts)!r}")
    else:
        require(sum(category_counts.values()) == len(types),
                "Synthetic type category accounting mismatch")

    if enforce_snapshot:
        for key, expected in EXPECTED_COUNTS.items():
            actual = len(records) if key == "total" else counts[key]
            require(actual == expected, f"Snapshot {key} mismatch: {actual}, expected {expected}")
        require(dict(category_counts) == EXPECTED_CATEGORIES,
                f"Snapshot type category distribution mismatch: {dict(category_counts)!r}")

    type_chain_sources = collections.defaultdict(set)
    type_aliases = {}
    super_edges = {}
    super_nulls = 0
    outer_count = 0
    outer_exported_count = 0
    null_chain_types = 0

    for type_address, row in types.items():
        ref = address(row.get("canonical_type_ref"), f"{row['address']}.canonical_type_ref")
        require(ref in types, f"Canonical type target is missing for {row['address']}")
        alias_of = address(row.get("alias_of"), f"{row['address']}.alias_of", allow_null=True)
        if alias_of is None:
            require(ref == type_address, f"Non-alias type does not canonicalize to itself: {row['address']}")
            type_aliases[type_address] = None
        else:
            require(ref == alias_of, f"alias_of and canonical_type_ref disagree on {row['address']}")
            require(alias_of != type_address, f"Type aliases itself: {row['address']}")
            require(types[alias_of].get("alias_of") is None,
                    f"Alias target is itself an alias: {row['address']} -> {row['alias_of']}")
            type_aliases[type_address] = alias_of

        metadata = row["source_metadata"]
        require(metadata.get("name") == row.get("name"), f"Source metadata name mismatch on {row['address']}")
        require(metadata.get("object_class") == row.get("object_class"),
                f"Source metadata object_class mismatch on {row['address']}")
        require(metadata.get("source_category") == row.get("source_category"),
                f"Source metadata category mismatch on {row['address']}")
        require(metadata.get("row_status") == "OK", f"Non-OK source type row on {row['address']}")

        child = metadata.get("child_properties")
        require(isinstance(child, dict), f"Missing source ChildProperties metadata on {row['address']}")
        child_head = address(child.get("head"), f"{row['address']}.source child head", allow_null=True, allow_zero_sentinel=True)
        chain_ref = address(row.get("child_chain_ref"), f"{row['address']}.child_chain_ref", allow_null=True)
        require(child_head == chain_ref, f"ChildProperties head differs from child_chain_ref on {row['address']}")
        require(isinstance(child.get("field_count"), int) and not isinstance(child.get("field_count"), bool),
                f"Invalid ChildProperties field_count on {row['address']}")
        stored_in_chain = metadata.get("child_properties_field_addresses_stored_in_sdk_chain")
        require(stored_in_chain is (chain_ref is not None),
                f"ChildProperties storage marker mismatch on {row['address']}")
        if chain_ref is None:
            null_chain_types += 1
            require(row.get("child_chain_role") == "NO_CHAIN", f"Invalid NO_CHAIN role on {row['address']}")
            require(child.get("field_count") == 0 and child.get("chain_status") == "NULL_HEAD",
                    f"Invalid NULL_HEAD metadata on {row['address']}")
        else:
            require(row.get("child_chain_role") ==
                    ("ALIAS" if alias_of is not None else "CANONICAL_OWNER"),
                    f"Invalid child_chain_role on {row['address']}")
            require(child.get("chain_status") == "NULL_TERMINATED",
                    f"Non-terminated source ChildProperties metadata on {row['address']}")
            type_chain_sources[chain_ref].add(type_address)

        super_ref = address(row.get("super_struct_ref"), f"{row['address']}.super_struct_ref", allow_null=True)
        super_stub = metadata.get("super_struct")
        if super_ref is None:
            super_nulls += 1
            require(super_stub is None, f"SuperStruct source metadata exists but exported ref is null on {row['address']}")
        else:
            require(super_ref in types, f"SuperStruct target is missing for {row['address']}")
            require(isinstance(super_stub, dict), f"SuperStruct source stub missing on {row['address']}")
            require(address(super_stub.get("address"), f"{row['address']}.source SuperStruct") == super_ref,
                    f"SuperStruct source/ref disagreement on {row['address']}")
            for key in ("name", "object_class"):
                require(super_stub.get(key) == types[super_ref].get(key),
                        f"SuperStruct {key} metadata mismatch on {row['address']}")
            super_edges[type_address] = super_ref

        outer = metadata.get("outer")
        require(isinstance(outer, dict), f"Outer source metadata missing on {row['address']}")
        outer_ref = address(outer.get("address"), f"{row['address']}.outer")
        outer_count += 1
        if outer_ref in types:
            outer_exported_count += 1

    require(not (set(type_chain_sources) - set(chains)),
            "One or more sdk_type child_chain_ref values do not resolve to sdk_chain")
    require(set(type_chain_sources) == set(chains),
            "sdk_chain records and sdk_type child_chain_ref coverage differ")
    require(graph_cycle_count(set(types), super_edges) == 0, "SuperStruct graph contains a cycle")

    field_membership = collections.Counter()
    next_edges = {}
    next_terminals = 0
    chain_field_owner = {}
    chain_alias_count = 0
    chain_field_total = 0

    for chain_address, chain in chains.items():
        require(address(chain.get("chain_ref"), "sdk_chain.chain_ref") == chain_address,
                f"Chain key/ref mismatch at {chain.get('chain_ref')}")
        owner = address(chain.get("canonical_owner_type_ref"), f"{chain.get('chain_ref')}.canonical owner")
        require(owner in types, f"Canonical chain owner is unresolved at {chain.get('chain_ref')}")
        require(types[owner].get("alias_of") is None, f"Canonical chain owner is an alias at {chain.get('chain_ref')}")
        require(types[owner].get("child_chain_ref") == chain.get("chain_ref"),
                f"Canonical owner does not point back to chain {chain.get('chain_ref')}")
        require(chain.get("termination") == "NULL", f"Unsupported chain termination at {chain.get('chain_ref')}")

        source_refs = chain.get("source_type_refs")
        alias_refs = chain.get("alias_type_refs")
        field_refs = chain.get("field_refs")
        require(isinstance(source_refs, list) and source_refs, f"Missing source_type_refs at {chain.get('chain_ref')}")
        require(isinstance(alias_refs, list), f"Invalid alias_type_refs at {chain.get('chain_ref')}")
        require(isinstance(field_refs, list) and field_refs, f"Empty or invalid field_refs at {chain.get('chain_ref')}")
        parsed_sources = [address(x, "sdk_chain.source_type_refs member") for x in source_refs]
        parsed_aliases = [address(x, "sdk_chain.alias_type_refs member") for x in alias_refs]
        parsed_fields = [address(x, "sdk_chain.field_refs member") for x in field_refs]
        require(len(set(parsed_sources)) == len(parsed_sources), f"Duplicate source type in chain {chain.get('chain_ref')}")
        require(len(set(parsed_aliases)) == len(parsed_aliases), f"Duplicate alias type in chain {chain.get('chain_ref')}")
        require(len(set(parsed_fields)) == len(parsed_fields), f"Repeated field inside chain {chain.get('chain_ref')}")
        require(parsed_sources[0] == owner, f"Canonical owner is not first source type in chain {chain.get('chain_ref')}")
        require(set(parsed_sources) == type_chain_sources[chain_address],
                f"Chain source_type_refs do not match sdk_type backlinks at {chain.get('chain_ref')}")
        require(parsed_aliases == [item for item in parsed_sources if type_aliases[item] is not None],
                f"Chain alias_type_refs disagree with type alias links at {chain.get('chain_ref')}")
        require(chain.get("field_count") == len(parsed_fields),
                f"Chain field_count does not match field_refs at {chain.get('chain_ref')}")
        require(parsed_fields[0] == chain_address,
                f"Chain head is not its first field reference at {chain.get('chain_ref')}")

        for source_ref in parsed_sources:
            require(source_ref in types, f"Unresolved chain source type {address_text(source_ref)}")
            require(types[source_ref].get("child_chain_ref") == chain.get("chain_ref"),
                    f"Chain source type backlink mismatch for {address_text(source_ref)}")
            child = types[source_ref]["source_metadata"]["child_properties"]
            require(child.get("field_count") == len(parsed_fields),
                    f"Source ChildProperties count mismatch for {address_text(source_ref)}")

        for position, field_ref in enumerate(parsed_fields):
            require(field_ref in fields, f"Chain field reference is unresolved: {address_text(field_ref)}")
            field_membership[field_ref] += 1
            require(field_membership[field_ref] == 1,
                    f"Canonical FField appears in more than one sdk_chain: {address_text(field_ref)}")
            chain_field_owner[field_ref] = owner
            field = fields[field_ref]
            require(address(field.get("address"), "sdk_field.address") == field_ref,
                    f"Field key/address mismatch at {address_text(field_ref)}")
            field_owner = address(field.get("owner_type_ref"), f"{address_text(field_ref)}.owner_type_ref")
            require(field_owner in types, f"FField Owner does not resolve at {address_text(field_ref)}")
            require(field.get("owner_tag") == 1, f"Unexpected FField Owner tag at {address_text(field_ref)}")
            require(field_owner == owner, f"FField Owner differs from chain canonical owner at {address_text(field_ref)}")
            field_metadata = field.get("source_metadata")
            require(isinstance(field_metadata, dict), f"Field source_metadata missing at {address_text(field_ref)}")
            require(field_metadata.get("row_status") == "OK", f"Non-OK source FField at {address_text(field_ref)}")
            require(field_metadata.get("childproperties_source_category") == types[owner].get("source_category"),
                    f"FField source category mismatch at {address_text(field_ref)}")
            next_ref = address(field.get("next_field_ref"), f"{address_text(field_ref)}.next_field_ref", allow_null=True)
            expected_next = parsed_fields[position + 1] if position + 1 < len(parsed_fields) else None
            require(next_ref == expected_next,
                    f"FField.Next sequence mismatch at {address_text(field_ref)}: got {address_text(next_ref)}, expected {address_text(expected_next)}")
            if next_ref is None:
                next_terminals += 1
            else:
                require(next_ref in fields, f"FField.Next target is unresolved at {address_text(field_ref)}")
                next_edges[field_ref] = next_ref
        chain_field_total += len(parsed_fields)
        chain_alias_count += len(parsed_aliases)

    require(set(field_membership) == set(fields),
            f"Canonical chain coverage mismatch: {len(set(fields)-set(field_membership))} fields absent")
    require(chain_field_total == len(fields), "Total chain field references are not one-to-one with sdk_field records")
    require(graph_cycle_count(set(fields), next_edges) == 0, "FField.Next graph contains a cycle")
    require(all(chain_field_owner[source] == chain_field_owner[target] for source, target in next_edges.items()),
            "FField.Next crosses canonical chain owner")

    alias_count_by_type = collections.Counter()
    alias_outer_class_counts = collections.Counter()
    alias_field_count = 0
    for alias_address, alias in aliases.items():
        canonical = address(alias.get("canonical_type_ref"), f"{alias.get('alias_type_ref')}.canonical_type_ref")
        shared_chain = address(alias.get("shared_chain_ref"), f"{alias.get('alias_type_ref')}.shared_chain_ref")
        alias_type = types.get(alias_address)
        require(alias_type is not None, f"sdk_alias alias_type_ref has no sdk_type: {alias.get('alias_type_ref')}")
        require(canonical in types, f"sdk_alias canonical_type_ref is unresolved: {alias.get('canonical_type_ref')}")
        require(alias_type.get("alias_of") == address_text(canonical),
                f"sdk_alias and sdk_type alias_of disagree for {alias.get('alias_type_ref')}")
        canonical_type = types[canonical]
        require(alias_type.get("object_class") == "LuaFunction" and alias_type.get("source_category") == "UFUNCTION",
                f"Alias is not a LuaFunction UFUNCTION: {alias.get('alias_type_ref')}")
        require(canonical_type.get("object_class") == "Function" and canonical_type.get("source_category") == "UFUNCTION",
                f"Alias target is not a canonical Function UFUNCTION: {alias.get('canonical_type_ref')}")
        require(alias_type.get("name") == canonical_type.get("name"),
                f"Function/LuaFunction names differ for {alias.get('alias_type_ref')}")
        require(alias.get("alias_kind") == "LUA_OVERRIDES_SHARED_FUNCTION_CHAIN",
                f"Unknown alias_kind for {alias.get('alias_type_ref')}")
        require(alias_type.get("child_chain_ref") == address_text(shared_chain) and
                canonical_type.get("child_chain_ref") == address_text(shared_chain),
                f"Alias shared_chain_ref does not match both sdk_type records for {alias.get('alias_type_ref')}")
        require(shared_chain in chains, f"Alias shared chain is unresolved: {alias.get('shared_chain_ref')}")
        chain = chains[shared_chain]
        require(alias_address in [address(x, "chain alias ref") for x in chain["alias_type_refs"]],
                f"Alias is absent from chain alias_type_refs: {alias.get('alias_type_ref')}")
        require(canonical in [address(x, "chain source ref") for x in chain["source_type_refs"]],
                f"Canonical Function is absent from chain source_type_refs: {alias.get('canonical_type_ref')}")
        require(alias_address in [address(x, "chain source ref") for x in chain["source_type_refs"]],
                f"LuaFunction is absent from chain source_type_refs: {alias.get('alias_type_ref')}")

        alias_metadata_outer = alias_type["source_metadata"].get("outer")
        canonical_metadata_outer = canonical_type["source_metadata"].get("outer")
        require(isinstance(alias_metadata_outer, dict) and isinstance(canonical_metadata_outer, dict),
                f"Alias pair Outer metadata missing for {alias.get('alias_type_ref')}")
        alias_outer_ref = address(alias.get("alias_outer_ref"), f"{alias.get('alias_type_ref')}.alias_outer_ref")
        require(address(alias_metadata_outer.get("address"), "LuaFunction source Outer") == alias_outer_ref,
                f"Alias Outer reference disagrees with source metadata for {alias.get('alias_type_ref')}")
        require(alias.get("alias_outer_name") == alias_metadata_outer.get("name") and
                alias.get("alias_outer_class") == alias_metadata_outer.get("object_class"),
                f"Alias Outer descriptive metadata mismatch for {alias.get('alias_type_ref')}")
        require(alias.get("alias_outer_class") == "LuaOverridesClass",
                f"Unexpected LuaFunction Outer class for {alias.get('alias_type_ref')}")
        require(alias.get("alias_outer_name") == f"LUA_OVERRIDES_{canonical_metadata_outer.get('name')}",
                f"Unexpected LuaFunction Outer name for {alias.get('alias_type_ref')}")
        require(alias_outer_ref != address(canonical_metadata_outer.get("address"), "canonical Function Outer"),
                f"Function and LuaFunction unexpectedly share the same Outer object for {alias.get('alias_type_ref')}")
        require(canonical_metadata_outer.get("object_class") in ("Class", "WidgetBlueprintGeneratedClass"),
                f"Unexpected canonical Function Outer class for {alias.get('canonical_type_ref')}")
        alias_outer_class_counts[canonical_metadata_outer.get("object_class")] += 1
        alias_count_by_type[alias_address] += 1
        alias_field_count += chain.get("field_count", 0)

    type_alias_addresses = {item for item, canonical in type_aliases.items() if canonical is not None}
    require(set(aliases) == type_alias_addresses,
            "sdk_alias records do not cover exactly the sdk_type alias rows")
    require(all(alias_count_by_type[item] == 1 for item in type_alias_addresses),
            "Each alias sdk_type must have exactly one sdk_alias record")

    outer_stub_count = outer_count
    if enforce_snapshot:
        require(counts["sdk_type"] == 40_639, "Unexpected sdk_type count")
        require(counts["sdk_chain"] == 32_726, "Unexpected sdk_chain count")
        require(counts["sdk_alias"] == 53, "Unexpected sdk_alias count")
        require(counts["sdk_field"] == 132_274, "Unexpected sdk_field count")
        require(null_chain_types == EXPECTED_NULL_CHAIN_REFERENCES,
                f"Null ChildProperties type count mismatch: {null_chain_types}")
        require(len(type_chain_sources) == 32_726, "Unique chain backlink count mismatch")
        require(sum(len(items) for items in type_chain_sources.values()) == EXPECTED_SOURCE_CHAIN_REFERENCES,
                "Source type-to-chain reference count mismatch")
        require(super_nulls == EXPECTED_SUPERSTRUCT_NULLS, f"SuperStruct null roots mismatch: {super_nulls}")
        require(len(super_edges) == EXPECTED_SUPERSTRUCT_EDGES,
                f"SuperStruct edge count mismatch: {len(super_edges)}")
        require(next_terminals == EXPECTED_FFIELD_NEXT_TERMINALS,
                f"FField.Next terminal count mismatch: {next_terminals}")
        require(len(next_edges) == EXPECTED_FFIELD_NEXT_EDGES,
                f"FField.Next edge count mismatch: {len(next_edges)}")
        require(outer_stub_count == EXPECTED_OUTER_STUBS, f"Outer stub count mismatch: {outer_stub_count}")
        require(outer_exported_count == EXPECTED_OUTER_TARGETS_IN_EXPORTED_TYPES,
                f"Outer targets-in-exported-types mismatch: {outer_exported_count}")
        require(dict(alias_outer_class_counts) == EXPECTED_ALIAS_OUTER_CLASSES,
                f"Canonical Function Outer class distribution mismatch: {dict(alias_outer_class_counts)!r}")
        require(alias_field_count == EXPECTED_ALIAS_FIELDS,
                f"Alias shared-chain field total mismatch: {alias_field_count}")

    return {
        "record_counts": dict(counts),
        "category_counts": dict(category_counts),
        "null_child_chain_types": null_chain_types,
        "type_chain_references": sum(len(items) for items in type_chain_sources.values()),
        "unique_chain_backlinks": len(type_chain_sources),
        "chain_field_references": chain_field_total,
        "superstruct_edges": len(super_edges),
        "superstruct_null_roots": super_nulls,
        "ffield_next_edges": len(next_edges),
        "ffield_next_null_terminals": next_terminals,
        "alias_outer_class_distribution": dict(alias_outer_class_counts),
        "alias_shared_chain_field_refs": alias_field_count,
        "outer_stubs": outer_stub_count,
        "outer_targets_in_exported_types": outer_exported_count,
    }


def synthetic_fixture():
    canonical_outer = {"address": "0x900", "name": "BP_Test_C", "object_class": "WidgetBlueprintGeneratedClass"}
    alias_outer = {"address": "0xA00", "name": "LUA_OVERRIDES_BP_Test_C", "object_class": "LuaOverridesClass"}
    canonical_meta = {
        "name": "OnActivate", "object_class": "Function", "source_category": "UFUNCTION",
        "row_status": "OK", "outer": canonical_outer, "super_struct": None,
        "child_properties": {"head": "0x500", "chain_status": "NULL_TERMINATED", "field_count": 2},
        "child_properties_field_addresses_stored_in_sdk_chain": True,
    }
    alias_meta = {
        "name": "OnActivate", "object_class": "LuaFunction", "source_category": "UFUNCTION",
        "row_status": "OK", "outer": alias_outer, "super_struct": None,
        "child_properties": {"head": "0x500", "chain_status": "NULL_TERMINATED", "field_count": 2},
        "child_properties_field_addresses_stored_in_sdk_chain": True,
    }
    struct_meta = {
        "name": "FTest", "object_class": "ScriptStruct", "source_category": "USCRIPTSTRUCT",
        "row_status": "OK", "outer": {"address": "0xB00", "name": "/Script/Test", "object_class": "Package"},
        "super_struct": None,
        "child_properties": {"head": "0x600", "chain_status": "NULL_TERMINATED", "field_count": 1},
        "child_properties_field_addresses_stored_in_sdk_chain": True,
    }
    records = [
        {
            "record_type": "sdk_manifest", "schema_version": SCHEMA_VERSION,
            "source_catalog_sha256": "3c398b17fb856e69c99fe6bbba061a317617f493e06bd2a935469952336ab06b",
            "source_catalog_bytes": 15_676_358,
            "address_format": "hexadecimal string",
            "canonicalization": {
                "shared_function_luafunction_chains": "one sdk_chain and one set of sdk_field records; LuaFunction remains an sdk_type with alias_of pointing to canonical Function",
                "field_owner": "canonical Function for shared LuaFunction chains",
                "chain_termination": "NULL",
            },
            "record_counts": {"sdk_type": 4, "sdk_chain": 2, "sdk_alias": 1, "sdk_field": 3, "total": 11},
        },
        {
            "record_type": "sdk_type", "address": "0x100", "name": "OnActivate",
            "object_class": "Function", "source_category": "UFUNCTION",
            "canonical_type_ref": "0x100", "alias_of": None, "super_struct_ref": None,
            "child_chain_ref": "0x500", "child_chain_role": "CANONICAL_OWNER", "source_metadata": canonical_meta,
        },
        {
            "record_type": "sdk_type", "address": "0x200", "name": "OnActivate",
            "object_class": "LuaFunction", "source_category": "UFUNCTION",
            "canonical_type_ref": "0x100", "alias_of": "0x100", "super_struct_ref": None,
            "child_chain_ref": "0x500", "child_chain_role": "ALIAS", "source_metadata": alias_meta,
        },
        {
            "record_type": "sdk_type", "address": "0x300", "name": "FTest",
            "object_class": "ScriptStruct", "source_category": "USCRIPTSTRUCT",
            "canonical_type_ref": "0x300", "alias_of": None, "super_struct_ref": None,
            "child_chain_ref": "0x600", "child_chain_role": "CANONICAL_OWNER", "source_metadata": struct_meta,
        },
        {
            "record_type": "sdk_type", "address": "0x400", "name": "UTestClass",
            "object_class": "Class", "source_category": "UCLASS",
            "canonical_type_ref": "0x400", "alias_of": None, "super_struct_ref": None,
            "child_chain_ref": None, "child_chain_role": "NO_CHAIN",
            "source_metadata": {
                "name": "UTestClass", "object_class": "Class", "source_category": "UCLASS",
                "row_status": "OK",
                "outer": {"address": "0xB10", "name": "/Script/Test", "object_class": "Package"},
                "super_struct": None,
                "child_properties": {"head": "0x0", "chain_status": "NULL_HEAD", "field_count": 0},
                "child_properties_field_addresses_stored_in_sdk_chain": False,
            },
        },
        {
            "record_type": "sdk_chain", "chain_ref": "0x500", "canonical_owner_type_ref": "0x100",
            "source_type_refs": ["0x100", "0x200"], "alias_type_refs": ["0x200"],
            "field_refs": ["0x500", "0x510"], "field_count": 2, "termination": "NULL",
        },
        {
            "record_type": "sdk_chain", "chain_ref": "0x600", "canonical_owner_type_ref": "0x300",
            "source_type_refs": ["0x300"], "alias_type_refs": [],
            "field_refs": ["0x600"], "field_count": 1, "termination": "NULL",
        },
        {
            "record_type": "sdk_alias", "alias_type_ref": "0x200", "canonical_type_ref": "0x100",
            "shared_chain_ref": "0x500", "alias_kind": "LUA_OVERRIDES_SHARED_FUNCTION_CHAIN",
            "alias_outer_ref": "0xA00", "alias_outer_name": "LUA_OVERRIDES_BP_Test_C",
            "alias_outer_class": "LuaOverridesClass",
        },
        {
            "record_type": "sdk_field", "address": "0x500", "owner_type_ref": "0x100",
            "owner_tag": 1, "next_field_ref": "0x510",
            "source_metadata": {"row_status": "OK", "childproperties_source_category": "UFUNCTION"},
        },
        {
            "record_type": "sdk_field", "address": "0x510", "owner_type_ref": "0x100",
            "owner_tag": 1, "next_field_ref": None,
            "source_metadata": {"row_status": "OK", "childproperties_source_category": "UFUNCTION"},
        },
        {
            "record_type": "sdk_field", "address": "0x600", "owner_type_ref": "0x300",
            "owner_tag": 1, "next_field_ref": None,
            "source_metadata": {"row_status": "OK", "childproperties_source_category": "USCRIPTSTRUCT"},
        },
    ]
    records[0]["source_catalog_sha256"] = "3c398b17fb856e69c99fe6bbba061a317617f493e06bd2a935469952336ab06b"
    return records


def expect_rejected(records, label):
    try:
        validate_records(records, enforce_snapshot=False)
    except AuditError:
        return
    fail(f"Negative self-test accepted invalid fixture: {label}")


def self_test():
    fixture = synthetic_fixture()

    def fixture_row(records, index, expected_kind, label):
        require(records[index].get("record_type") == expected_kind,
                f"Self-test fixture targeting error for {label}: "
                f"index {index} contains {records[index].get('record_type')!r}, "
                f"expected {expected_kind!r}")
        return records[index]

    summary = validate_records(fixture, enforce_snapshot=False)
    require(summary["record_counts"]["sdk_type"] == 4, "Synthetic sdk_type count mismatch")
    require(summary["null_child_chain_types"] == 1, "Synthetic NULL_HEAD type count mismatch")
    require(summary["record_counts"]["sdk_chain"] == 2, "Synthetic sdk_chain count mismatch")
    require(summary["record_counts"]["sdk_alias"] == 1, "Synthetic sdk_alias count mismatch")
    require(summary["record_counts"]["sdk_field"] == 3, "Synthetic sdk_field count mismatch")
    require(summary["chain_field_references"] == 3, "Synthetic chain-field coverage mismatch")
    require(summary["alias_shared_chain_field_refs"] == 2, "Synthetic alias shared chain count mismatch")

    bad = copy.deepcopy(fixture)
    bad[1]["canonical_type_ref"] = "0x999"
    expect_rejected(bad, "dangling canonical type")
    bad = copy.deepcopy(fixture)
    bad[-3]["next_field_ref"] = "0x999"
    expect_rejected(bad, "dangling FField.Next")
    bad = copy.deepcopy(fixture)
    fixture_row(bad, 5, "sdk_chain", "misordered chain")["field_refs"] = ["0x510", "0x500"]
    expect_rejected(bad, "misordered chain")
    bad = copy.deepcopy(fixture)
    fixture_row(bad, 7, "sdk_alias", "incorrect LuaOverrides Outer name")["alias_outer_name"] = "LUA_OVERRIDES_Wrong"
    expect_rejected(bad, "incorrect LuaOverrides Outer name")
    bad = copy.deepcopy(fixture)
    fixture_row(bad, 1, "sdk_type", "ChildProperties storage marker mismatch")["source_metadata"]["child_properties_field_addresses_stored_in_sdk_chain"] = False
    expect_rejected(bad, "ChildProperties storage marker mismatch")
    bad = copy.deepcopy(fixture)
    fixture_row(bad, 4, "sdk_type", "zero child_chain_ref")["child_chain_ref"] = "0x0"
    expect_rejected(bad, "zero child_chain_ref must not be encoded as a source sentinel")
    bad = copy.deepcopy(fixture)
    bad[0]["record_counts"]["sdk_field"] = 4
    expect_rejected(bad, "manifest count mismatch")
    bad = copy.deepcopy(fixture)
    fixture_row(bad, 6, "sdk_chain", "chain source backlink mismatch")["source_type_refs"] = ["0x300", "0x200"]
    expect_rejected(bad, "chain source backlink mismatch")
    print("CP33_SELF_TEST=PASS")
    print("CP33_SELF_TEST_CASES=9")
    print("CP33_SELF_TEST_NEGATIVE_CASES=8")


def run():
    started = datetime.now().astimezone()
    input_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_INPUT
    size, digest, records = load_records(input_path)
    summary = validate_records(records, enforce_snapshot=True)
    tag = started.strftime("%Y%m%d_%H%M%S")
    report_path = Path(f"/tmp/SilverPalace_CP33_SDK_Semantic_Integrity_{tag}.txt")
    require(not report_path.exists(), f"Refusing to overwrite report: {report_path}")

    report = [
        "SILVER PALACE CP33 — CANONICAL SDK SEMANTIC INTEGRITY VALIDATION",
        "=================================================================",
        "Read-only validation of the archived CP32 gzip. No core read, process attach, live-memory read, game write or IDA mutation.",
        f"INPUT_PATH={input_path}",
        f"INPUT_BYTES={size}",
        f"INPUT_SHA256={digest}",
        f"JSONL_RECORDS={len(records)}",
        f"SDK_SCHEMA_VERSION={SCHEMA_VERSION}",
        f"RECORD_COUNTS={summary['record_counts']!r}",
        f"TYPE_CATEGORY_COUNTS={summary['category_counts']!r}",
        f"NULL_CHILD_CHAIN_TYPES={summary['null_child_chain_types']}",
        f"TYPE_TO_CHAIN_REFERENCES={summary['type_chain_references']}",
        f"UNIQUE_CHAIN_BACKLINKS={summary['unique_chain_backlinks']}",
        f"CHAIN_FIELD_REFERENCES={summary['chain_field_references']}",
        f"SUPERSTRUCT_EDGES={summary['superstruct_edges']}",
        f"SUPERSTRUCT_NULL_ROOTS={summary['superstruct_null_roots']}",
        f"FFIELD_NEXT_EDGES={summary['ffield_next_edges']}",
        f"FFIELD_NEXT_NULL_TERMINALS={summary['ffield_next_null_terminals']}",
        f"ALIAS_SHARED_CHAIN_FIELD_REFERENCES={summary['alias_shared_chain_field_refs']}",
        f"ALIAS_CANONICAL_OUTER_CLASS_DISTRIBUTION={summary['alias_outer_class_distribution']!r}",
        f"OUTER_STUBS_RETAINED={summary['outer_stubs']}",
        f"OUTER_TARGETS_RESOLVING_TO_EXPORTED_TYPES={summary['outer_targets_in_exported_types']}",
        "DANGLING_TYPE_CHAIN_ALIAS_FIELD_REFERENCES=0",
        "DUPLICATE_TYPE_CHAIN_ALIAS_FIELD_RECORDS=0",
        "CROSS_OWNER_NEXT_LINKS=0",
        "SUPERSTRUCT_CYCLES=0",
        "FFIELD_NEXT_CYCLES=0",
        "CORE_READ=NO",
        "NEW_CORE_CAPTURE=NO",
        "PROCESS_ATTACHED=NO",
        "LIVE_MEMORY_READ=NO",
        "GAME_MEMORY_WRITTEN=NO",
        "IDA_CHANGED=NO",
        "FPropertyLayoutValidated=NO",
        "AUDIT_STATUS=COMPLETE",
    ]
    report_path.write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    print(f"REPORT_PATH={report_path}")
    print(f"REPORT_BYTES={report_path.stat().st_size}")
    print(f"REPORT_SHA256={sha256_file(report_path)}")
    print("PROBE_EXIT_STATUS=0")


def write_failure_report(error, input_path, exit_status):
    tag = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
    report_path = Path(f"/tmp/SilverPalace_CP33_SDK_Semantic_Integrity_Failure_{tag}.txt")
    require(not report_path.exists(), f"Refusing to overwrite failure report: {report_path}")
    report = [
        "SILVER PALACE CP33 — CANONICAL SDK SEMANTIC INTEGRITY VALIDATION",
        "=================================================================",
        "Read-only validation of the archived CP32 gzip. No core read, process attach, live-memory read, game write or IDA mutation.",
        f"INPUT_PATH={input_path}",
        f"VALIDATION_ERROR={type(error).__name__}: {error}",
        "FPropertyLayoutValidated=NO",
        "AUDIT_STATUS=REVIEW_REQUIRED" if exit_status == 2 else "AUDIT_STATUS=ERROR",
        f"PROBE_EXIT_STATUS={exit_status}",
    ]
    report_path.write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    print(f"REPORT_PATH={report_path}")
    print(f"REPORT_BYTES={report_path.stat().st_size}")
    print(f"REPORT_SHA256={sha256_file(report_path)}")
    print(f"PROBE_EXIT_STATUS={exit_status}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        self_test()
    else:
        input_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_INPUT
        try:
            run()
        except AuditError as error:
            print(f"CP33_AUDIT_ERROR={error}", file=sys.stderr)
            write_failure_report(error, input_path, 2)
            raise SystemExit(2)
        except Exception as error:
            print(f"CP33_ERROR={type(error).__name__}: {error}", file=sys.stderr)
            write_failure_report(error, input_path, 1)
            raise SystemExit(1)
