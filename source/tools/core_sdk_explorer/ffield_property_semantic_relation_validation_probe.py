#!/usr/bin/env python3
import collections
import os
import struct
import sys
import time
import traceback
from pathlib import Path

import ffield_full_chain_validation_probe as cp15
import ffield_property_layout_candidate_validation_probe as cp18

cp14 = cp15.cp14
RUN_TAG = os.environ.get("SP_REPORT_TAG") or time.strftime("%Y%m%d_%H%M%S", time.gmtime())
OUTPUT = Path(f"/tmp/SilverPalace_FProperty_Semantic_Relation_Validation_{RUN_TAG}.txt")
EXTENSION_SIZE = 0x60
LINK_SLOTS = (0x48, 0x50, 0x58, 0x60)
NESTED_SLOTS = dict(cp18.NESTED_PROPERTY_SLOTS)
REGISTRY_SLOTS = dict(cp18.REGISTRY_POINTER_SLOTS)
REGISTRY_SLOTS["InterfaceProperty"] = (0x70,)
KNOWN_STRUCT_TYPES = {"ScriptStruct", "UserDefinedStruct", "AnimBlueprintGeneratedStruct", "Struct"}
MAX_EXAMPLES = 20

REPORT = [
    "SILVER PALACE FPROPERTY SEMANTIC RELATION VALIDATION — CP19",
    "===========================================================",
    "Audits candidate property-link graphs, nested FField ownership, size bounds and metadata targets.",
    "Reuses the existing core and committed UObject registry; read-only only.",
    "No assumed UE minor version; candidate labels remain provisional until direct relationships validate.",
]


def fail(message):
    raise RuntimeError(message)


def object_meta(address, objects):
    return cp18.object_meta(address, objects)


def candidate_field(space, address, objects, source_va, blocks, current_block,
                    current_cursor, name_cache, descriptor_cache, known_fields, cache):
    if address in known_fields:
        return known_fields[address]["field"], "KNOWN_CHILDPROPERTY"
    cached = cache.get(address)
    if cached is not None:
        return cached
    pointer_state = cp14.pointer_status(space, address)
    if pointer_state != "FILE_BACKED":
        result = (None, "TARGET_" + pointer_state)
        cache[address] = result
        return result
    if address in objects:
        result = (None, "TARGET_IS_UOBJECT")
        cache[address] = result
        return result
    field, status = cp15.read_field(
        space, address, objects, source_va, blocks, current_block,
        current_cursor, name_cache, descriptor_cache
    )
    if field is None:
        result = (None, status)
    elif (
        field["vtable_status"] != "FILE_BACKED"
        or field["class_status"] != "FILE_BACKED"
        or field["class_name"] is None
        or field["name"] is None
    ):
        result = (None, "FIELD_SIGNATURE_INCOMPLETE")
    else:
        result = (field, "VALID_EXTERNAL_FFIELD")
    cache[address] = result
    return result


def count_cycles(edges):
    done = set()
    cycles = 0
    examples = []
    for start in edges:
        if start in done:
            continue
        path = []
        position = {}
        current = start
        while current in edges and current not in done:
            if current in position:
                cycles += 1
                if len(examples) < 8:
                    examples.append(path[position[current]:] + [current])
                break
            position[current] = len(path)
            path.append(current)
            current = edges[current]
        done.update(path)
    return cycles, examples


def read_u32(space, address):
    raw, result = cp14.read_exact(space, address, 4)
    if raw is None:
        return None, result.status
    return struct.unpack("<I", raw)[0], "OK"


def collect_fields(space, objects, groups, blocks, current_block, current_cursor):
    heads, head_status = cp18.collect_heads(space, groups)
    REPORT.append("HEAD_STATUS=" + repr(dict(head_status)))
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        count = sum(1 for (cat, _head) in heads if cat == category)
        refs = sum(len(sources) for (cat, _head), sources in heads.items() if cat == category)
        REPORT.append(f"UNIQUE_HEADS category={category} count={count} source_refs={refs}")

    fields = {}
    seen = set()
    name_cache = {}
    descriptor_cache = {}
    chain_counts = collections.Counter()
    for (category, head), sources in sorted(heads.items(), key=lambda item:(item[0][0], item[0][1])):
        chain_counts["UNIQUE_HEADS_VISITED"] += 1
        if head in objects:
            chain_counts["UOBJECT_FALSE_HEAD_SKIPPED"] += 1
            continue
        first, first_status = cp15.read_field(
            space, head, objects, sources[0]["va"], blocks, current_block,
            current_cursor, name_cache, descriptor_cache
        )
        if first is None:
            chain_counts["HEAD_READ_" + first_status] += 1
            continue
        owner = first["owner_pointer"]
        current = head
        visited = set()
        for depth in range(cp15.MAX_CHAIN_DEPTH):
            if current in visited:
                chain_counts["CHAIN_CYCLE"] += 1
                break
            visited.add(current)
            if current in seen:
                chain_counts["CROSS_HEAD_SHARED_NODE"] += 1
                break
            field, status = cp15.read_field(
                space, current, objects, owner, blocks, current_block,
                current_cursor, name_cache, descriptor_cache
            )
            if field is None:
                chain_counts["FIELD_READ_" + status] += 1
                break
            raw, rr = cp14.read_exact(space, current + 0x30, EXTENSION_SIZE)
            if raw is None:
                chain_counts["EXTENSION_READ_" + rr.status] += 1
                break
            seen.add(current)
            fields[current] = {
                "field": field,
                "ext": cp18.unpack_extension(raw),
                "owner": field["owner_pointer"],
                "category": category,
                "head": head,
            }
            chain_counts["FIELD_NODES_READ"] += 1
            if field["next_status"] == "NULL":
                chain_counts["CHAINS_NULL_TERMINATED"] += 1
                break
            if field["next_status"] != "FILE_BACKED":
                chain_counts["CHAIN_NEXT_" + field["next_status"]] += 1
                break
            current = field["next"]
        else:
            chain_counts["CHAIN_DEPTH_LIMIT"] += 1
    REPORT.append("CHAIN_COUNTS=" + repr(dict(chain_counts)))
    REPORT.append(f"UNIQUE_CHILDPROPERTY_FFIELDS={len(fields)}")
    REPORT.append(f"FIELDCLASS_DESCRIPTORS_READ={len(descriptor_cache)}")
    REPORT.append(f"FNAME_ENTRIES_DECODED={len(name_cache)}")
    return fields, name_cache, descriptor_cache


def validate_link_graphs(space, objects, fields, blocks, current_block, current_cursor,
                         name_cache, descriptor_cache):
    REPORT.extend(["", "PROPERTY LINK CANDIDATE GRAPH AUDIT"])
    external_cache = {}
    slot_counts = collections.defaultdict(collections.Counter)
    slot_edges = collections.defaultdict(dict)
    samples = collections.defaultdict(list)
    for address, record in fields.items():
        parent = record["field"]
        owner = record["owner"]
        for offset in LINK_SLOTS:
            pointer = record["ext"][f"ptr_{offset:02X}".lower()]
            counts = slot_counts[offset]
            if pointer == 0:
                counts["NULL"] += 1
                continue
            counts["NON_NULL_" + cp14.pointer_status(space, pointer)] += 1
            target, status = candidate_field(
                space, pointer, objects, owner, blocks, current_block,
                current_cursor, name_cache, descriptor_cache, fields, external_cache
            )
            counts[status] += 1
            if target is None:
                if len(samples[offset]) < MAX_EXAMPLES:
                    samples[offset].append(
                        f"LINK_ANOMALY slot=+0x{offset:X} parent=0x{address:X} "
                        f"parent_name={parent['name']!r} owner=0x{owner:X} "
                        f"target=0x{pointer:X} target_status={status}"
                    )
                continue
            target_owner = target["owner_pointer"]
            tag = target["owner_tag"]
            counts["TARGET_OWNER_TAG_" + str(tag)] += 1
            if tag == 1 and target_owner == owner:
                counts["TARGET_OWNER_SAME_UOBJECT"] += 1
            elif tag == 1:
                counts["TARGET_OWNER_DIFFERENT_UOBJECT"] += 1
            elif tag == 0 and target_owner == address:
                counts["TARGET_OWNER_IS_PARENT_FFIELD"] += 1
            else:
                counts["TARGET_OWNER_OTHER_FFIELD"] += 1
            if pointer in fields:
                counts["TARGET_IN_CHILDPROPERTY_SET"] += 1
                slot_edges[offset][address] = pointer
            else:
                counts["TARGET_EXTERNAL_TO_CHILDPROPERTY_SET"] += 1
            if len(samples[offset]) < MAX_EXAMPLES and (
                pointer != parent["next"] or tag != 1 or target_owner != owner
            ):
                samples[offset].append(
                    f"LINK_EDGE slot=+0x{offset:X} parent=0x{address:X} "
                    f"parent_name={parent['name']!r} parent_owner=0x{owner:X} "
                    f"target=0x{pointer:X} target_name={target['name']!r} "
                    f"target_class={target['class_name']!r} target_owner_raw=0x{target['owner_raw']:X} "
                    f"target_owner_tag={tag} target_owner=0x{target_owner:X} "
                    f"target_in_child_set={int(pointer in fields)} "
                    f"equals_ffield_next={int(pointer == parent['next'])}"
                )
    for offset in LINK_SLOTS:
        cycles, examples = count_cycles(slot_edges[offset])
        REPORT.append(
            f"LINK_SLOT offset=+0x{offset:X} counts={dict(slot_counts[offset])!r} "
            f"child_set_graph_nodes={len(slot_edges[offset])} cycles={cycles}"
        )
        for path in examples:
            REPORT.append(f"LINK_CYCLE slot=+0x{offset:X} path={[hex(x) for x in path]!r}")
        REPORT.extend(samples[offset])


def validate_nested_fields(space, objects, fields, blocks, current_block, current_cursor,
                           name_cache, descriptor_cache):
    REPORT.extend(["", "NESTED FFIELD OWNER / NAME VALIDATION"])
    nested_cache = {}
    counters = collections.defaultdict(collections.Counter)
    samples = collections.defaultdict(list)
    for parent_address, record in fields.items():
        parent = record["field"]
        for offset in NESTED_SLOTS.get(parent["class_name"], ()):
            key = (parent["class_name"], offset)
            pointer = record["ext"][f"ptr_{offset:02X}".lower()]
            counts = counters[key]
            if pointer == 0:
                counts["NULL"] += 1
                continue
            state = cp14.pointer_status(space, pointer)
            if state != "FILE_BACKED":
                counts["TARGET_" + state] += 1
                continue
            counts["FILE_BACKED_CANDIDATE"] += 1
            target, status = candidate_field(
                space, pointer, objects, parent_address, blocks, current_block,
                current_cursor, name_cache, descriptor_cache, fields, nested_cache
            )
            counts[status] += 1
            if target is None:
                if len(samples[key]) < MAX_EXAMPLES:
                    samples[key].append(
                        f"NESTED_INVALID class={parent['class_name']} offset=+0x{offset:X} "
                        f"parent=0x{parent_address:X} name={parent['name']!r} "
                        f"target=0x{pointer:X} status={status}"
                    )
                continue
            tag = target["owner_tag"]
            owner = target["owner_pointer"]
            if tag == 0 and owner == parent_address:
                counts["OWNER_TAG0_MATCH_PARENT_FFIELD"] += 1
            elif tag == 0 and owner in fields:
                counts["OWNER_TAG0_OTHER_KNOWN_FFIELD"] += 1
            elif tag == 0:
                counts["OWNER_TAG0_OTHER_POINTER"] += 1
            elif tag == 1 and owner == record["owner"]:
                counts["OWNER_TAG1_MATCH_PARENT_UOBJECT"] += 1
            else:
                counts["OWNER_OTHER"] += 1
            if parent["class_name"] == "MapProperty":
                suffix = "_Key" if offset == 0x70 else "_Value"
                counts["NAME_SUFFIX_MATCH"] += int(target["name"] == parent["name"] + suffix)
            else:
                counts["NAME_EXACT_MATCH"] += int(target["name"] == parent["name"])
            if len(samples[key]) < MAX_EXAMPLES and (tag != 0 or owner != parent_address):
                samples[key].append(
                    f"NESTED_OWNER_ANOMALY class={parent['class_name']} offset=+0x{offset:X} "
                    f"parent=0x{parent_address:X} parent_name={parent['name']!r} "
                    f"nested=0x{pointer:X} nested_name={target['name']!r} "
                    f"nested_class={target['class_name']!r} owner_raw=0x{target['owner_raw']:X} "
                    f"owner_tag={tag} normalized_owner=0x{owner:X}"
                )
    for key in sorted(counters, key=lambda x:(x[0],x[1])):
        REPORT.append(
            f"NESTED_OWNER class={key[0]!r} offset=+0x{key[1]:X} counts={dict(counters[key])!r}"
        )
        REPORT.extend(samples[key])


def validate_size_candidates(space, objects, groups, fields):
    REPORT.extend(["", "USCRIPTSTRUCT ELEMENT SIZE CROSS-CHECK"])
    size_cache = {}
    counts = collections.Counter()
    examples = []
    for address, record in fields.items():
        field = record["field"]
        if field["class_name"] != "StructProperty":
            continue
        target_address = record["ext"]["ptr_70"]
        target = objects.get(target_address)
        if target is None or target["class_type"] not in KNOWN_STRUCT_TYPES:
            counts["TARGET_NOT_SCRIPTSTRUCT"] += 1
            continue
        if target_address not in size_cache:
            size_cache[target_address] = (
                read_u32(space, target_address + 0x58),
                read_u32(space, target_address + 0x5C),
            )
        (size58, s58), (size5c, s5c) = size_cache[target_address]
        counts["STRUCT_PROPERTY_TARGETS"] += 1
        if s58 == "OK":
            counts["SIZE_0X58_EQUALS_ELEMENT_SIZE"] += int(size58 == record["ext"]["value_30"])
            counts["SIZE_0X58_LE_ELEMENT_SIZE"] += int(size58 < record["ext"]["value_30"])
            counts["SIZE_0X58_GT_ELEMENT_SIZE"] += int(size58 > record["ext"]["value_30"])
        else:
            counts["TARGET_PLUS_0X58_" + s58] += 1
        if s5c == "OK":
            counts["SIZE_0X5C_EQUALS_ELEMENT_SIZE"] += int(size5c == record["ext"]["value_30"])
        else:
            counts["TARGET_PLUS_0X5C_" + s5c] += 1
        if len(examples) < MAX_EXAMPLES:
            examples.append(
                f"STRUCT_SIZE_SAMPLE property={field['name']!r} property_va=0x{address:X} "
                f"element_size={record['ext']['value_30']} target={target['name']!r} "
                f"target_va=0x{target_address:X} raw_size_58={size58!r}/{s58} "
                f"raw_size_5c={size5c!r}/{s5c}"
            )
    REPORT.append("STRUCT_SIZE_COUNTS=" + repr(dict(counts)))
    REPORT.extend(examples)

    REPORT.extend(["", "OWNER UStruct SIZE / OFFSET BOUNDS CANDIDATE CROSS-CHECK"])
    class_addresses = {node["va"] for node in groups["UCLASS"]}
    struct_addresses = {node["va"] for node in groups["USCRIPTSTRUCT"]}
    owner_fields = collections.defaultdict(list)
    for record in fields.values():
        owner = record["owner"]
        if owner in class_addresses or owner in struct_addresses:
            if record["ext"]["offset_44"] >= 0 and record["ext"]["value_30"] >= 0:
                owner_fields[owner].append(record)
    owner_counts = collections.defaultdict(collections.Counter)
    owner_examples = collections.defaultdict(list)
    read_errors = collections.Counter()
    for owner_address, records in owner_fields.items():
        raw, rr = cp14.read_exact(space, owner_address + 0x58, 8)
        if raw is None:
            read_errors[rr.status] += 1
            continue
        size58, size5c = struct.unpack("<II", raw)
        max_end = max(r["ext"]["offset_44"] + r["ext"]["value_30"] for r in records)
        for offset, candidate in ((0x58, size58), (0x5C, size5c)):
            plausible = 0 < candidate <= 16 * 1024 * 1024
            fits = plausible and max_end <= candidate
            owner_counts[offset]["owners_tested"] += 1
            owner_counts[offset]["plausible_value"] += int(plausible)
            owner_counts[offset]["bounds_fit"] += int(fits)
            owner_counts[offset]["bounds_fail"] += int(plausible and not fits)
            if len(owner_examples[offset]) < MAX_EXAMPLES and (not fits or len(owner_examples[offset]) < 5):
                owner_examples[offset].append(
                    f"OWNER_SIZE_SAMPLE slot=+0x{offset:X} owner={object_meta(owner_address, objects)!r} "
                    f"fields={len(records)} max_offset_plus_size={max_end} "
                    f"candidate_value={candidate} plausible={int(plausible)} fits={int(fits)}"
                )
    for offset in (0x58, 0x5C):
        REPORT.append(f"OWNER_SIZE_SLOT offset=+0x{offset:X} counts={dict(owner_counts[offset])!r}")
        REPORT.extend(owner_examples[offset])
    REPORT.append("OWNER_SIZE_READ_ERRORS=" + repr(dict(read_errors)))


def validate_registry_targets(objects, fields):
    REPORT.extend(["", "REGISTRY POINTER CANDIDATES INCLUDING INTERFACEPROPERTY"])
    histograms = collections.defaultdict(collections.Counter)
    examples = collections.defaultdict(list)
    for record in fields.values():
        field_class = record["field"]["class_name"]
        for offset in REGISTRY_SLOTS.get(field_class, ()):
            key = (field_class, offset)
            pointer = record["ext"][f"ptr_{offset:02X}".lower()]
            if pointer == 0:
                histograms[key]["NULL"] += 1
                continue
            target = objects.get(pointer)
            if target is None:
                histograms[key]["NON_REGISTRY_POINTER"] += 1
                continue
            histograms[key]["REGISTRY_TARGET"] += 1
            histograms[key]["TARGET_CLASS_" + str(target["class_type"])] += 1
            if len(examples[key]) < 8:
                examples[key].append(
                    f"REGISTRY_TARGET_SAMPLE property={record['field']['name']!r} "
                    f"field_class={field_class!r} offset=+0x{offset:X} "
                    f"target={target['name']!r} target_type={target['class_type']!r}"
                )
    for key in sorted(histograms, key=lambda x:(x[0],x[1])):
        REPORT.append(f"REGISTRY_SLOT class={key[0]!r} offset=+0x{key[1]:X} counts={dict(histograms[key])!r}")
        REPORT.extend(examples[key])


def run():
    if OUTPUT.exists():
        fail(f"Refusing to overwrite existing report: {OUTPUT}")
    cp15.REPORT = REPORT
    cp14.REPORT = REPORT
    cp18.REPORT = REPORT
    fd, data, space, objects, groups, chunks, blocks, current_block, current_cursor = cp15.initialize_core()
    try:
        cp14.verify_registry_items(space, groups, chunks)
        REPORT.extend(["", "SOURCE OBJECT / FUObjectItem VERIFICATION"])
        fields, name_cache, descriptor_cache = collect_fields(
            space, objects, groups, blocks, current_block, current_cursor
        )
        validate_link_graphs(
            space, objects, fields, blocks, current_block, current_cursor,
            name_cache, descriptor_cache
        )
        validate_nested_fields(
            space, objects, fields, blocks, current_block, current_cursor,
            name_cache, descriptor_cache
        )
        validate_size_candidates(space, objects, groups, fields)
        validate_registry_targets(objects, fields)
        REPORT.extend([
            "",
            "FINAL COUNTS",
            f"REGISTRY_OBJECTS={len(objects)}",
            f"UNIQUE_FFIELD_NODES_READ={len(fields)}",
            f"READ_REQUESTS={space.read_requests}",
            f"READ_SUCCESSES={space.read_successes}",
            f"READ_FAILURES={space.read_failures}",
            f"BYTES_RETURNED={space.bytes_returned}",
            "CoreAccess=read-only",
            "CoreModified=NO",
            "NewCoreCapture=NO",
            "ProcessAttached=NO",
            "LiveMemoryRead=NO",
            "GameMemoryWritten=NO",
            "IDAChanged=NO",
            "FPropertyLayoutValidated=NO",
            "CP19_SEMANTIC_CANDIDATES_ONLY=YES",
            "PROBE_STATUS=COMPLETE",
        ])
    finally:
        data.close()
        os.close(fd)
    text = "\n".join(REPORT) + "\n"
    OUTPUT.write_text(text, encoding="utf-8")
    print(text, end="")
    print(f"REPORT_PATH={OUTPUT}")
    print(f"REPORT_BYTES={OUTPUT.stat().st_size}")
    print(f"REPORT_SHA256={cp15.sha256_file(OUTPUT)}")


def self_test():
    sample = bytes(range(EXTENSION_SIZE))
    ext = cp18.unpack_extension(sample)
    if ext["value_30"] != 0x03020100:
        fail("CP19 extension decoder self-test failed")
    if ext["ptr_48"] != 0x1F1E1D1C1B1A1918:
        fail("CP19 +0x48 qword decoder self-test failed")
    owner = 0x123456780
    if cp15.normalize_owner(owner | 1) != owner or cp15.owner_tag(owner | 1) != 1:
        fail("CP19 Owner tag self-test failed")
    if cp15.normalize_owner(owner) != owner or cp15.owner_tag(owner) != 0:
        fail("CP19 Owner untagged self-test failed")
    cycles, _ = count_cycles({1:2,2:3,3:2,4:0})
    if cycles != 1:
        fail("CP19 graph cycle self-test failed")
    print("CP19_EXTENSION_DECODER_SELF_TEST=PASS")
    print("CP19_OWNER_TAG_SELF_TEST=PASS")
    print("CP19_LINK_GRAPH_CYCLE_SELF_TEST=PASS")
    cp18.self_test()
    print("CP19_SELF_TEST=PASS")


if __name__ == "__main__":
    try:
        if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
            self_test()
            raise SystemExit(0)
        run()
    except Exception as exc:
        failed = "\n".join(REPORT + [
            "",
            "PROBE_STATUS=FAILED",
            "FPropertyLayoutValidated=NO",
            f"REASON={type(exc).__name__}: {exc}",
            "TRACEBACK:",
            traceback.format_exc().rstrip(),
            "CoreAccess=read-only",
            "CoreModified=NO",
            "NewCoreCapture=NO",
            "ProcessAttached=NO",
            "LiveMemoryRead=NO",
            "GameMemoryWritten=NO",
            "IDAChanged=NO",
        ]) + "\n"
        try:
            if not OUTPUT.exists():
                OUTPUT.write_text(failed, encoding="utf-8")
        except Exception:
            pass
        print(failed, file=sys.stderr, end="")
        print(f"REPORT_PATH={OUTPUT}", file=sys.stderr)
        raise SystemExit(1)
