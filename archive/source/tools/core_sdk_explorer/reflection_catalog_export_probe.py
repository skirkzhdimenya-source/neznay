#!/usr/bin/env python3
import collections
import gzip
import hashlib
import json
import os
import struct
import sys
import time
import traceback
from pathlib import Path

import ffield_property_semantic_relation_validation_probe as cp19

RUN_TAG = os.environ.get("SP_REPORT_TAG") or time.strftime("%Y%m%d_%H%M%S", time.gmtime())
OUTPUT_GZ = Path(f"/tmp/SilverPalace_Reflection_Catalog_Preliminary_{RUN_TAG}.jsonl.gz")
OUTPUT_REPORT = Path(f"/tmp/SilverPalace_Reflection_Catalog_Preliminary_{RUN_TAG}.txt")
TYPE_HEADER_SIZE = 0x60
EXPECTED_TYPE_RECORDS = 40_673
EXPECTED_FIELD_RECORDS = 132_274
MAX_FIELD_CHAIN_DEPTH = 100000

REPORT = [
    "SILVER PALACE PRELIMINARY REFLECTION CATALOG EXPORT — CP27",
    "===========================================================",
    "Exports validated UObject type records and ChildProperties FField records from the existing core.",
    "This is a preliminary SDK inventory. Unproven scalar/link meanings remain raw candidates.",
    "No capture, process attach, live read, game write or IDA mutation.",
]


def fail(message):
    raise RuntimeError(message)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def hexptr(value):
    return None if value is None else f"0x{value:X}"


def object_stub(objects, address):
    if not address:
        return None
    node = objects.get(address)
    if node is None:
        return {"address": hexptr(address), "status": "NOT_IN_UOBJECT_REGISTRY"}
    return {
        "address": hexptr(address),
        "registry_index": node["index"],
        "name": node["name"],
        "object_class": node["class_type"],
    }


def object_path(node, objects, cache):
    address = node["va"]
    if address in cache:
        return cache[address]
    parts = []
    visited = set()
    current = node
    status = "ROOT"
    for _ in range(64):
        current_address = current["va"]
        if current_address in visited:
            status = "CYCLE"
            break
        visited.add(current_address)
        parts.append(current.get("name") or f"<unnamed@{current_address:X}>")
        outer = current.get("outer_va") or 0
        if not outer:
            status = "ROOT"
            break
        parent = objects.get(outer)
        if parent is None:
            status = "OUTER_NOT_IN_REGISTRY"
            parts.append(f"<outer@{outer:X}>")
            break
        current = parent
    else:
        status = "DEPTH_LIMIT"
    result = ("/".join(reversed(parts)), status)
    cache[address] = result
    return result


def walk_field_chain(head, fields, max_depth=MAX_FIELD_CHAIN_DEPTH):
    if not head:
        return [], "NULL_HEAD"
    current = head
    visited = set()
    addresses = []
    for _ in range(max_depth):
        if current in visited:
            return addresses, "CYCLE"
        visited.add(current)
        record = fields.get(current)
        if record is None:
            return addresses, "TARGET_NOT_IN_EXPORTED_FIELD_SET"
        addresses.append(current)
        next_pointer = record["field"]["next"]
        if not next_pointer:
            return addresses, "NULL_TERMINATED"
        current = next_pointer
    return addresses, "DEPTH_LIMIT"


def field_pointer_candidates(record, objects, fields, space):
    field = record["field"]
    field_class = field["class_name"]
    extension = record["ext"]
    slots = set(cp19.LINK_SLOTS)
    slots.update(cp19.REGISTRY_SLOTS.get(field_class, ()))
    slots.update(cp19.NESTED_SLOTS.get(field_class, ()))
    result = []
    for offset in sorted(slots):
        pointer = extension.get(f"ptr_{offset:02X}".lower())
        if pointer is None:
            continue
        if offset in cp19.LINK_SLOTS:
            roles = ["FPROPERTY_LINK_CANDIDATE"]
        else:
            roles = []
        if offset in cp19.REGISTRY_SLOTS.get(field_class, ()):
            roles.append("REGISTRY_TYPE_REFERENCE_CANDIDATE")
        if offset in cp19.NESTED_SLOTS.get(field_class, ()):
            roles.append("NESTED_FFIELD_REFERENCE_CANDIDATE")
        item = {
            "offset": f"+0x{offset:X}",
            "pointer": hexptr(pointer),
            "roles": roles,
        }
        if not pointer:
            item["target_status"] = "NULL"
        elif pointer in objects:
            item["target"] = object_stub(objects, pointer)
            item["target_status"] = "UOBJECT_REGISTRY_MATCH"
        elif pointer in fields:
            target_field = fields[pointer]["field"]
            item["target"] = {
                "address": hexptr(pointer),
                "name": target_field["name"],
                "field_class": target_field["class_name"],
                "owner": hexptr(target_field["owner_pointer"]),
            }
            item["target_status"] = "KNOWN_FFIELD"
        else:
            item["target_status"] = cp19.cp14.pointer_status(space, pointer)
        result.append(item)
    return result


def serialize_type(node, raw, objects, fields, space, path_cache):
    address = node["va"]
    raw_state = "OK" if raw is not None else "READ_FAILED"
    if raw is None:
        return {
            "record_type": "reflected_type",
            "registry_index": node["index"],
            "address": hexptr(address),
            "name": node["name"],
            "object_class": node["class_type"],
            "raw_header_status": raw_state,
            "row_status": "PARTIAL",
        }, "TYPE_HEADER_READ_FAILED"

    super_pointer = struct.unpack_from("<Q", raw, 0x40)[0]
    child_head = struct.unpack_from("<Q", raw, 0x50)[0]
    base_chain_pointer = struct.unpack_from("<Q", raw, 0x30)[0]
    class_children_pointer = struct.unpack_from("<Q", raw, 0x48)[0]
    owner_size_candidate, owner_alignment_candidate = struct.unpack_from("<II", raw, 0x58)
    function_next_candidate = struct.unpack_from("<Q", raw, 0x28)[0]

    chain_addresses, chain_status = walk_field_chain(child_head, fields)
    owner_matches = 0
    owner_mismatches = 0
    for field_address in chain_addresses:
        owner = fields[field_address]["field"]["owner_pointer"]
        if owner == address and fields[field_address]["field"]["owner_tag"] == 1:
            owner_matches += 1
        else:
            owner_mismatches += 1

    path, path_status = object_path(node, objects, path_cache)
    row = {
        "record_type": "reflected_type",
        "registry_index": node["index"],
        "address": hexptr(address),
        "name": node["name"],
        "object_class": node["class_type"],
        "class_object": object_stub(objects, node["class_va"]),
        "outer": object_stub(objects, node["outer_va"]),
        "object_path": path,
        "outer_path_status": path_status,
        "super_struct": object_stub(objects, super_pointer),
        "child_properties": {
            "head": hexptr(child_head),
            "chain_status": chain_status,
            "field_count": len(chain_addresses),
            "owner_tag1_and_owner_match": owner_matches,
            "owner_mismatch_or_other_tag": owner_mismatches,
            "field_addresses": [hexptr(value) for value in chain_addresses],
        },
        "base_chain_raw_pointer_candidate": hexptr(base_chain_pointer),
        "class_children_head_candidate": hexptr(class_children_pointer),
        "owner_dword_0x58_candidate": owner_size_candidate,
        "owner_dword_0x5C_candidate": owner_alignment_candidate,
        "raw_qword_0x28_candidate": hexptr(function_next_candidate),
        "raw_header_hex": raw.hex(),
        "raw_header_read_window_bytes": TYPE_HEADER_SIZE,
        "raw_header_extent_note": "0x60-byte read window; not a claim about the full UObject allocation size.",
        "raw_header_status": raw_state,
        "row_status": "OK" if chain_status in ("NULL_HEAD", "NULL_TERMINATED") else "PARTIAL",
    }
    return row, chain_status


def serialize_field(address, record, raw_extension, objects, fields, space, path_cache):
    field = record["field"]
    owner = field["owner_pointer"]
    owner_node = objects.get(owner)
    owner_path = object_path(owner_node, objects, path_cache)[0] if owner_node else None
    extension = record["ext"]
    scalar_candidates = {}
    scalar_map = {
        "value_30": "+0x30_u32",
        "value_34": "+0x34_u32",
        "flags_38": "+0x38_u64",
        "value_40": "+0x40_u32",
        "offset_44": "+0x44_i32",
    }
    for source, label in scalar_map.items():
        if source in extension:
            value = extension[source]
            scalar_candidates[label] = hex(value) if source == "flags_38" else value
    pointer_candidates = {
        f"+0x{int(key[4:], 16):X}": hexptr(value)
        for key, value in extension.items()
        if key.startswith("ptr_")
    }
    return {
        "record_type": "reflected_field",
        "address": hexptr(address),
        "name": field["name"],
        "name_entry_id": field["name_id"],
        "name_number_raw": field["name_number"],
        "field_class": field["class_name"],
        "field_class_descriptor": hexptr(field["class_pointer"]),
        "owner": {
            "address": hexptr(owner),
            "tag": field["owner_tag"],
            "object": object_stub(objects, owner),
            "object_path": owner_path,
        },
        "next": hexptr(field["next"]),
        "field_flags_0x28_raw": hex(field["flags"]),
        "candidate_scalar_values": scalar_candidates,
        "candidate_pointer_values": pointer_candidates,
        "candidate_pointer_targets": field_pointer_candidates(record, objects, fields, space),
        "raw_field_header_hex": field["raw"].hex(),
        "raw_extension_0x30_to_0x8F_hex": raw_extension.hex() if raw_extension is not None else None,
        "extension_read_window_bytes": 0x60,
        "extension_extent_note": "Allocation extent is not independently validated; bytes are retained as a raw candidate window.",
        "extension_read_status": "OK" if raw_extension is not None else "READ_FAILED",
        "childproperties_source_category": record["category"],
        "row_status": "OK" if raw_extension is not None else "PARTIAL",
    }


def write_jsonl_record(handle, row, index):
    row["catalog_record_index"] = index
    handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def self_test():
    fake = {
        0x10: {"field": {"next": 0x20}},
        0x20: {"field": {"next": 0}},
        0x30: {"field": {"next": 0x30}},
    }
    chain, status = walk_field_chain(0, fake)
    if chain or status != "NULL_HEAD":
        fail("NULL child-chain self-test failed")
    chain, status = walk_field_chain(0x10, fake)
    if chain != [0x10, 0x20] or status != "NULL_TERMINATED":
        fail("NULL-terminated child-chain self-test failed")
    chain, status = walk_field_chain(0x30, fake)
    if chain != [0x30] or status != "CYCLE":
        fail("cycle child-chain self-test failed")
    chain, status = walk_field_chain(0x40, fake)
    if chain or status != "TARGET_NOT_IN_EXPORTED_FIELD_SET":
        fail("missing child-chain target self-test failed")
    sample = {"record_type": "reflected_type", "name": "SPMapStatus"}
    encoded = json.dumps(sample, ensure_ascii=False)
    if json.loads(encoded) != sample:
        fail("JSON serialization self-test failed")
    print("CP27_NULL_HEAD_SELF_TEST=PASS")
    print("CP27_NULL_TERMINATED_CHAIN_SELF_TEST=PASS")
    print("CP27_CYCLE_CHAIN_SELF_TEST=PASS")
    print("CP27_MISSING_TARGET_SELF_TEST=PASS")
    print("CP27_JSON_SERIALIZATION_SELF_TEST=PASS")
    print("CP27_SELF_TEST=PASS")


def run():
    if OUTPUT_GZ.exists() or OUTPUT_REPORT.exists():
        fail("Refusing to overwrite an existing CP27 output")
    cp19.REPORT = REPORT
    cp19.cp15.REPORT = REPORT
    cp19.cp14.REPORT = REPORT
    cp19.cp18.REPORT = REPORT
    fd, data, space, objects, groups, chunks, blocks, current_block, current_cursor = cp19.cp15.initialize_core()
    try:
        cp19.cp14.verify_registry_items(space, groups, chunks)
        fields, name_cache, descriptor_cache = cp19.collect_fields(
            space, objects, groups, blocks, current_block, current_cursor
        )
        REPORT.extend(["", "PRELIMINARY TYPE / FIELD EXPORT"])
        path_cache = {}
        type_counts = collections.Counter()
        chain_counts = collections.Counter()
        partial_types = 0
        raw_header_failures = 0
        record_index = 0
        exported_fields = 0
        field_extension_failures = 0
        owner_field_counts = collections.Counter()

        with gzip.open(OUTPUT_GZ, "wt", encoding="utf-8", newline="\n", compresslevel=6) as handle:
            for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
                for node in sorted(groups[category], key=lambda item: item["index"]):
                    raw, rr = cp19.cp14.read_exact(space, node["va"], TYPE_HEADER_SIZE)
                    if raw is None:
                        raw_header_failures += 1
                    row, chain_status = serialize_type(
                        node, raw, objects, fields, space, path_cache
                    )
                    row["source_category"] = category
                    row["chain_status"] = chain_status
                    row["chain_complete"] = chain_status in ("NULL_HEAD", "NULL_TERMINATED")
                    type_counts[category] += 1
                    chain_counts[chain_status] += 1
                    partial_types += int(row["row_status"] != "OK")
                    write_jsonl_record(handle, row, record_index)
                    record_index += 1

            for address in sorted(fields):
                record = fields[address]
                raw_extension, rr = cp19.cp14.read_exact(space, address + 0x30, 0x60)
                if raw_extension is None:
                    field_extension_failures += 1
                row = serialize_field(
                    address, record, raw_extension, objects, fields, space, path_cache
                )
                owner_field_counts[record["owner"]] += 1
                exported_fields += 1
                write_jsonl_record(handle, row, record_index)
                record_index += 1

        readback_records = 0
        readback_types = 0
        readback_fields = 0
        readback_partial = 0
        with gzip.open(OUTPUT_GZ, "rt", encoding="utf-8", newline="") as handle:
            for expected_index, line in enumerate(handle):
                if not line.endswith("\n"):
                    fail(f"JSONL readback row {expected_index} lacks final newline")
                row = json.loads(line)
                if row.get("catalog_record_index") != expected_index:
                    fail(f"JSONL readback index mismatch at {expected_index}")
                if row.get("record_type") == "reflected_type":
                    readback_types += 1
                elif row.get("record_type") == "reflected_field":
                    readback_fields += 1
                else:
                    fail(f"Unexpected JSONL record type at {expected_index}")
                readback_partial += int(row.get("row_status") != "OK")
                readback_records += 1

        expected_types = sum(len(groups[key]) for key in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"))
        if readback_records != expected_types + len(fields):
            fail("JSONL readback record total mismatch")
        if readback_types != expected_types or readback_fields != len(fields):
            fail("JSONL readback type/field counts mismatch")

        REPORT.extend([
            "",
            "EXPORT SUMMARY",
            f"UCLASS_RECORDS={type_counts['UCLASS']}",
            f"USCRIPTSTRUCT_RECORDS={type_counts['USCRIPTSTRUCT']}",
            f"UFUNCTION_RECORDS={type_counts['UFUNCTION']}",
            f"REFLECTED_TYPE_RECORDS={expected_types}",
            f"REFLECTED_TYPE_RECORDS_EXPECTED={EXPECTED_TYPE_RECORDS}",
            f"UNIQUE_FFIELD_RECORDS={exported_fields}",
            f"UNIQUE_FFIELD_RECORDS_EXPECTED={EXPECTED_FIELD_RECORDS}",
            f"CHILD_CHAIN_STATUSES={dict(chain_counts)!r}",
            f"PARTIAL_TYPE_RECORDS={partial_types}",
            f"FIELD_EXTENSION_READ_FAILURES={field_extension_failures}",
            f"TYPE_HEADER_READ_FAILURES={raw_header_failures}",
            f"OWNER_FIELD_COUNTS={len(owner_field_counts)}",
            f"NAME_CACHE_ENTRIES={len(name_cache)}",
            f"FFIELDCLASS_DESCRIPTOR_ENTRIES={len(descriptor_cache)}",
            f"JSONL_READBACK_RECORDS={readback_records}",
            f"JSONL_READBACK_TYPES={readback_types}",
            f"JSONL_READBACK_FIELDS={readback_fields}",
            f"JSONL_READBACK_PARTIAL_ROWS={readback_partial}",
            "JSONL_READBACK=PASS",
            f"EXPORT_BYTES={OUTPUT_GZ.stat().st_size}",
            f"EXPORT_SHA256={sha256_file(OUTPUT_GZ)}",
            "FField.Name_0x20=VALIDATED",
            "FField.Owner_0x10=VALIDATED_WITH_TAG",
            "FField.Next_0x18=VALIDATED",
            "UStruct.SuperStruct_0x40=VALIDATED",
            "UStruct.ChildProperties_0x50=VALIDATED",
            "FPropertyLayoutValidated=NO",
            "ScalarAndLinkCandidateMeanings=RAW_UNRESOLVED",
            "UFunctionParameterDirectionFlags=NOT_DECODED",
            "UFunctionNativeFuncClassification=NOT_DECODED",
            "CoreAccess=read-only",
            "CoreModified=NO",
            "NewCoreCapture=NO",
            "ProcessAttached=NO",
            "LiveMemoryRead=NO",
            "GameMemoryWritten=NO",
            "IDAChanged=NO",
            "SDK_EXPORT_STATUS=PRELIMINARY",
            f"PROBE_STATUS={'COMPLETE' if expected_types == EXPECTED_TYPE_RECORDS and exported_fields == EXPECTED_FIELD_RECORDS and not partial_types and not field_extension_failures and not raw_header_failures else 'PARTIAL'}",
            f"READ_REQUESTS={space.read_requests}",
            f"READ_SUCCESSES={space.read_successes}",
            f"READ_FAILURES={space.read_failures}",
            f"BYTES_RETURNED={space.bytes_returned}",
        ])
    finally:
        data.close()
        os.close(fd)

    report_text = "\n".join(REPORT) + "\n"
    OUTPUT_REPORT.write_text(report_text, encoding="utf-8")
    print(report_text, end="")
    print(f"EXPORT_PATH={OUTPUT_GZ}")
    print(f"REPORT_PATH={OUTPUT_REPORT}")
    print(f"EXPORT_BYTES={OUTPUT_GZ.stat().st_size}")
    print(f"REPORT_BYTES={OUTPUT_REPORT.stat().st_size}")
    print(f"EXPORT_SHA256={sha256_file(OUTPUT_GZ)}")
    print(f"REPORT_SHA256={sha256_file(OUTPUT_REPORT)}")


if __name__ == "__main__":
    try:
        if "--self-test" in sys.argv:
            self_test()
        else:
            run()
    except Exception as exc:
        print(f"CP27_FAILED={exc}", file=sys.stderr)
        traceback.print_exc()
        sys.exit(1)
