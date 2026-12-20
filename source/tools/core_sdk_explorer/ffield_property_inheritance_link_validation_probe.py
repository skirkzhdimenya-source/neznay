#!/usr/bin/env python3
import collections
import os
import struct
import sys
import time
import traceback
from pathlib import Path

import ffield_property_semantic_relation_validation_probe as cp19

cp15 = cp19.cp15
cp14 = cp15.cp14
cp18 = cp19.cp18
RUN_TAG = os.environ.get("SP_REPORT_TAG") or time.strftime("%Y%m%d_%H%M%S", time.gmtime())
OUTPUT = Path(f"/tmp/SilverPalace_FProperty_Inheritance_Link_Validation_{RUN_TAG}.txt")
LINK_SLOTS = (0x48, 0x50, 0x58, 0x60)
MAX_SUPER_DEPTH = 256
MAX_EXAMPLES = 12

REPORT = [
    "SILVER PALACE FPROPERTY INHERITANCE-LINK VALIDATION — CP20",
    "===========================================================",
    "Classifies cross-owner FProperty link targets through the captured SuperStruct graph.",
    "Reuses the existing core and committed UObject registry; read-only only.",
    "No FProperty member names are promoted by this probe.",
]


def fail(message):
    raise RuntimeError(message)


def read_qword(space, address):
    raw, result = cp14.read_exact(space, address, 8)
    if raw is None:
        return None, result.status
    return struct.unpack("<Q", raw)[0], "OK"


def owner_lineage(space, owner, objects, cache):
    cached = cache.get(owner)
    if cached is not None:
        return cached
    if owner not in objects:
        result = ([owner], "OWNER_NOT_IN_REGISTRY")
        cache[owner] = result
        return result
    lineage = [owner]
    seen = {owner}
    current = owner
    status = "DEPTH_LIMIT"
    for _ in range(MAX_SUPER_DEPTH):
        super_pointer, read_status = read_qword(space, current + 0x40)
        if super_pointer is None:
            status = "SUPER_READ_" + read_status
            break
        if super_pointer == 0:
            status = "ROOT"
            break
        if super_pointer in seen:
            status = "SUPERSTRUCT_CYCLE"
            break
        if super_pointer not in objects:
            pointer_status = cp14.pointer_status(space, super_pointer)
            status = "SUPER_NOT_IN_REGISTRY_" + pointer_status
            break
        lineage.append(super_pointer)
        seen.add(super_pointer)
        current = super_pointer
    result = (lineage, status)
    cache[owner] = result
    return result


def classify_lineage(parent_owner, parent_lineage, parent_status,
                     target_owner, target_lineage, target_status):
    if parent_owner == target_owner:
        return "SAME_OWNER", 0
    if target_owner in parent_lineage[1:]:
        return "TARGET_OWNER_ANCESTOR", parent_lineage.index(target_owner)
    if parent_owner in target_lineage[1:]:
        return "TARGET_OWNER_DESCENDANT", target_lineage.index(parent_owner)
    common = set(parent_lineage).intersection(target_lineage)
    if common:
        nearest = min(common, key=lambda value:
                      parent_lineage.index(value) + target_lineage.index(value))
        return "SAME_HIERARCHY_DIFFERENT_BRANCH", (
            parent_lineage.index(nearest), target_lineage.index(nearest)
        )
    if parent_status == "ROOT" and target_status == "ROOT":
        return "NO_COMMON_SUPERSTRUCT_ROOT", None
    return "SUPERSTRUCT_RELATION_UNRESOLVED", None


def owner_label(owner, objects, meta_cache):
    if owner not in meta_cache:
        meta_cache[owner] = cp18.object_meta(owner, objects)
    meta = meta_cache[owner]
    if meta is None:
        return f"0x{owner:X}:NOT_IN_REGISTRY"
    return (
        f"0x{owner:X}:{meta['name']!r}"
        f"[{meta['class_type']!r};outer={meta['outer_name']!r};index={meta['index']}]"
    )


def audit_link_ancestry(space, objects, fields, lineage_cache, meta_cache):
    REPORT.extend(["", "CROSS-OWNER PROPERTY LINK / SUPERSTRUCT ANCESTRY"])
    counts = collections.defaultdict(collections.Counter)
    examples = collections.defaultdict(list)
    graph_edges = collections.defaultdict(dict)
    for parent_va, parent_record in fields.items():
        parent_field = parent_record["field"]
        parent_owner = parent_record["owner"]
        parent_line, parent_status = owner_lineage(
            space, parent_owner, objects, lineage_cache
        )
        for offset in LINK_SLOTS:
            target_va = parent_record["ext"][f"ptr_{offset:02X}".lower()]
            slot = counts[offset]
            if target_va == 0:
                slot["NULL"] += 1
                continue
            target_record = fields.get(target_va)
            if target_record is None:
                slot["TARGET_NOT_IN_CHILDPROPERTY_SET"] += 1
                continue
            graph_edges[offset][parent_va] = target_va
            target_field = target_record["field"]
            target_owner = target_record["owner"]
            if parent_owner == target_owner:
                relation, distance = "SAME_OWNER", 0
            else:
                target_line, target_status = owner_lineage(
                    space, target_owner, objects, lineage_cache
                )
                relation, distance = classify_lineage(
                    parent_owner, parent_line, parent_status,
                    target_owner, target_line, target_status
                )
            slot[relation] += 1
            if relation == "TARGET_OWNER_ANCESTOR":
                slot[f"ANCESTOR_DISTANCE_{distance}"] += 1
            elif relation == "TARGET_OWNER_DESCENDANT":
                slot[f"DESCENDANT_DISTANCE_{distance}"] += 1
            if relation != "SAME_OWNER" and len(examples[offset]) < MAX_EXAMPLES:
                target_line, target_status = owner_lineage(
                    space, target_owner, objects, lineage_cache
                )
                examples[offset].append(
                    f"ANCESTRY_EDGE slot=+0x{offset:X} "
                    f"parent={parent_field['name']!r}:{parent_field['class_name']!r}@0x{parent_va:X} "
                    f"parent_owner={owner_label(parent_owner, objects, meta_cache)} "
                    f"parent_super_chain={[hex(x) for x in parent_line]!r} "
                    f"parent_chain_status={parent_status} "
                    f"target={target_field['name']!r}:{target_field['class_name']!r}@0x{target_va:X} "
                    f"target_owner={owner_label(target_owner, objects, meta_cache)} "
                    f"target_super_chain={[hex(x) for x in target_line]!r} "
                    f"target_chain_status={target_status} relation={relation} distance={distance!r}"
                )
    for offset in LINK_SLOTS:
        cycles, cycle_examples = cp19.count_cycles(graph_edges[offset])
        REPORT.append(
            f"ANCESTRY_SLOT offset=+0x{offset:X} counts={dict(counts[offset])!r} "
            f"graph_nodes={len(graph_edges[offset])} cycles={cycles}"
        )
        for cycle in cycle_examples:
            REPORT.append(f"ANCESTRY_GRAPH_CYCLE slot=+0x{offset:X} path={[hex(x) for x in cycle]!r}")
        REPORT.extend(examples[offset])


def audit_owner_size_slots(space, objects, fields, lineage_cache, meta_cache):
    REPORT.extend(["", "OWNER +0x58 / +0x5C RAW SIZE-AND-ALIGNMENT CANDIDATES"])
    by_owner = collections.defaultdict(list)
    for address, record in fields.items():
        by_owner[record["owner"]].append((address, record))
    counts = collections.defaultdict(collections.Counter)
    alignment_values = collections.Counter()
    property_collector = []
    owner_rows = []
    for owner, records in by_owner.items():
        size_58, status_58 = cp19.read_u32(space, owner + 0x58)
        value_5c, status_5c = cp19.read_u32(space, owner + 0x5C)
        max_end = max(
            (record["ext"]["offset_44"] + record["ext"]["value_30"] for _address, record in records),
            default=0
        )
        if status_58 == "OK":
            counts["+0x58"]["READ_OK"] += 1
            counts["+0x58"]["BOUNDS_FIT" if size_58 >= max_end else "BOUNDS_FAIL"] += 1
            counts["+0x58"]["EXACT_MAX_END" if size_58 == max_end else "NOT_EXACT_MAX_END"] += 1
        else:
            counts["+0x58"]["READ_" + status_58] += 1
        if status_5c == "OK":
            counts["+0x5C"]["READ_OK"] += 1
            alignment_values[value_5c] += 1
            if value_5c > 0 and (value_5c & (value_5c - 1)) == 0:
                counts["+0x5C"]["POWER_OF_TWO"] += 1
            else:
                counts["+0x5C"]["NOT_POWER_OF_TWO"] += 1
            if size_58 is not None and value_5c > 0:
                counts["+0x5C"]["SIZE58_DIVISIBLE_BY_5C" if size_58 % value_5c == 0 else "SIZE58_NOT_DIVISIBLE_BY_5C"] += 1
        else:
            counts["+0x5C"]["READ_" + status_5c] += 1
        meta = objects.get(owner)
        meta_view = cp18.object_meta(owner, objects)
        if meta_view and meta_view["name"] == "PropertyCollector" and meta_view["outer_name"] == "/Script/UnLua":
            property_collector.append((owner, records, size_58, status_58, value_5c, status_5c, max_end))
        owner_rows.append((owner, size_58, status_58, value_5c, status_5c, max_end, len(records), meta_view))
    REPORT.append("OWNER_SIZE_COUNTS=" + repr({key:dict(value) for key,value in counts.items()}))
    REPORT.append("OWNER_0X5C_VALUE_HISTOGRAM=" + repr(dict(alignment_values.most_common(32))))
    fit_rows = [row for row in owner_rows if row[2] == "OK" and row[1] >= row[5]]
    fail_rows = [row for row in owner_rows if row[2] == "OK" and row[1] < row[5]]
    for row in (fit_rows[:8] + fail_rows[:8]):
        owner, size_58, status_58, value_5c, status_5c, max_end, field_count, meta = row
        REPORT.append(
            f"OWNER_SIZE_SAMPLE owner={meta!r} fields={field_count} "
            f"max_offset_plus_size={max_end} raw_58={size_58} raw_5c={value_5c} "
            f"bounds_fit={int(size_58 >= max_end)}"
        )
    REPORT.append(f"OWNER_SIZE_BOUNDS_FIT={len(fit_rows)}/{len(owner_rows)}")
    REPORT.append(f"OWNER_SIZE_BOUNDS_FAIL={len(fail_rows)}/{len(owner_rows)}")
    for owner, records, size_58, status_58, value_5c, status_5c, max_end in property_collector:
        lineage, lineage_status = owner_lineage(space, owner, objects, lineage_cache)
        REPORT.append(
            f"PROPERTY_COLLECTOR_EXCEPTION owner={owner_label(owner, objects, meta_cache)} "
            f"raw_58={size_58}/{status_58} raw_5c={value_5c}/{status_5c} "
            f"max_offset_plus_size={max_end} fields={len(records)} "
            f"super_chain={[owner_label(x, objects, meta_cache) for x in lineage]!r} "
            f"super_chain_status={lineage_status}"
        )
        for address, record in sorted(records, key=lambda item:item[1]["ext"]["offset_44"])[:64]:
            field = record["field"]
            REPORT.append(
                f"PROPERTY_COLLECTOR_FIELD name={field['name']!r} class={field['class_name']!r} "
                f"va=0x{address:X} offset_candidate={record['ext']['offset_44']} "
                f"element_size_candidate={record['ext']['value_30']} "
                f"end={record['ext']['offset_44'] + record['ext']['value_30']}"
            )
    REPORT.append("OWNER_0X58_AND_0X5C_MEMBER_NAMES_NOT_PROMOTED=YES")


def run():
    if OUTPUT.exists():
        fail(f"Refusing to overwrite existing report: {OUTPUT}")
    cp15.REPORT = REPORT
    cp14.REPORT = REPORT
    cp18.REPORT = REPORT
    cp19.REPORT = REPORT
    fd, data, space, objects, groups, chunks, blocks, current_block, current_cursor = cp15.initialize_core()
    try:
        cp14.verify_registry_items(space, groups, chunks)
        REPORT.extend(["", "SOURCE OBJECT / FUObjectItem VERIFICATION"])
        fields, name_cache, descriptor_cache = cp19.collect_fields(
            space, objects, groups, blocks, current_block, current_cursor
        )
        lineage_cache = {}
        meta_cache = {}
        audit_link_ancestry(space, objects, fields, lineage_cache, meta_cache)
        audit_owner_size_slots(space, objects, fields, lineage_cache, meta_cache)
        lineage_status_counts = collections.Counter(status for _line, status in lineage_cache.values())
        REPORT.extend([
            "",
            "SUPERSTRUCT CACHE",
            f"UNIQUE_OWNER_CHAINS={len(lineage_cache)}",
            f"SUPERSTRUCT_CHAIN_STATUS_COUNTS={dict(lineage_status_counts)!r}",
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
            "CP20_INHERITANCE_RELATION_CANDIDATES_ONLY=YES",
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
    root = 0x300
    parent = 0x200
    child = 0x100
    relation, distance = classify_lineage(child, [child, parent, root], "ROOT",
                                          parent, [parent, root], "ROOT")
    if relation != "TARGET_OWNER_ANCESTOR" or distance != 1:
        fail("CP20 ancestor classifier self-test failed")
    relation, distance = classify_lineage(parent, [parent, root], "ROOT",
                                          child, [child, parent, root], "ROOT")
    if relation != "TARGET_OWNER_DESCENDANT" or distance != 1:
        fail("CP20 descendant classifier self-test failed")
    relation, _ = classify_lineage(0x10, [0x10, 0x20, 0x30], "ROOT",
                                   0x11, [0x11, 0x20, 0x30], "ROOT")
    if relation != "SAME_HIERARCHY_DIFFERENT_BRANCH":
        fail("CP20 common-ancestor classifier self-test failed")
    relation, _ = classify_lineage(0x10, [0x10, 0x20], "ROOT",
                                   0x11, [0x11, 0x30], "ROOT")
    if relation != "NO_COMMON_SUPERSTRUCT_ROOT":
        fail("CP20 separate-root classifier self-test failed")
    relation, _ = classify_lineage(0x10, [0x10], "ROOT", 0x10, [0x10], "ROOT")
    if relation != "SAME_OWNER":
        fail("CP20 same-owner classifier self-test failed")
    cycles, _ = cp19.count_cycles({1:2,2:3,3:2,4:0})
    if cycles != 1:
        fail("CP20 graph-cycle helper self-test failed")
    print("CP20_ANCESTOR_CLASSIFIER_SELF_TEST=PASS")
    print("CP20_DESCENDANT_CLASSIFIER_SELF_TEST=PASS")
    print("CP20_COMMON_ANCESTOR_CLASSIFIER_SELF_TEST=PASS")
    print("CP20_SEPARATE_ROOT_CLASSIFIER_SELF_TEST=PASS")
    print("CP20_SAME_OWNER_CLASSIFIER_SELF_TEST=PASS")
    print("CP20_GRAPH_CYCLE_HELPER_SELF_TEST=PASS")
    cp19.self_test()
    print("CP20_SELF_TEST=PASS")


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
