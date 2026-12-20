#!/usr/bin/env python3
import collections
import os
import struct
import sys
import time
import traceback
from pathlib import Path

import ffield_full_chain_validation_probe as cp15

cp14 = cp15.cp14
TAG = os.environ.get("SP_REPORT_TAG") or time.strftime("%Y%m%d_%H%M%S", time.gmtime())
OUTPUT = Path(f"/tmp/SilverPalace_FField_Owner_Head_Alias_Audit_{TAG}.txt")
REPORT = [
    "SILVER PALACE FFIELD OWNER / HEAD ALIAS AUDIT",
    "============================================",
    "Classifies CP15 duplicate ChildProperties heads, normalized Owner targets, and the UObject-valued UClass head.",
    "Existing core and committed registry only; read-only.",
]
MAX_DEPTH = 2048

def fail(message):
    raise RuntimeError(message)

def meta(address, objects):
    node = objects.get(address)
    if node is None:
        return None
    cls = objects.get(node["class_va"])
    outer = objects.get(node["outer_va"])
    return {
        "va": hex(node["va"]),
        "name": node["name"],
        "class_type": node["class_type"],
        "class_va": hex(node["class_va"]),
        "class_name": cls["name"] if cls else None,
        "outer_va": hex(node["outer_va"]),
        "outer_name": outer["name"] if outer else None,
        "outer_class_type": outer["class_type"] if outer else None,
        "index": node["index"],
    }

def describe(address, objects):
    item = meta(address, objects)
    return item if item is not None else {"va": hex(address), "registry": False}

def field_at(space, address, source_va, objects, blocks, block, cursor, names, descriptors):
    return cp15.read_field(
        space, address, objects, source_va, blocks, block, cursor, names, descriptors
    )

def scan(space, objects, groups, blocks, block, cursor):
    heads = collections.defaultdict(list)
    head_counts = collections.defaultdict(collections.Counter)
    name_cache = {}
    descriptor_cache = {}

    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        for node in groups[category]:
            head_counts[category]["SOURCES"] += 1
            if (node["name"] or "").startswith("Default__"):
                head_counts[category]["DEFAULT_NAME_SOURCES"] += 1
            head_counts[category]["CLASS_TYPE_" + str(node["class_type"])] += 1
            raw, rr = cp14.read_exact(
                space, node["va"] + cp14.UStruct_CHILD_PROPERTIES_OFFSET, 8
            )
            if raw is None:
                head_counts[category]["SOURCE_READ_" + rr.status] += 1
                continue
            head = struct.unpack("<Q", raw)[0]
            status = cp14.pointer_status(space, head)
            head_counts[category]["HEAD_" + status] += 1
            if category == "UCLASS" and (node["name"] or "").startswith("Default__"):
                head_counts[category]["DEFAULT_NAME_HEAD_" + status] += 1
            if status != "FILE_BACKED":
                continue
            heads[(category, head)].append(node)
            if head in objects:
                head_counts[category]["HEAD_IS_UOBJECT"] += 1

    REPORT.extend(["", "CORRECTED UNIQUE HEAD COUNTS"])
    duplicate_groups = {}
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        per_cat = {
            head: nodes for (cat, head), nodes in heads.items() if cat == category
        }
        duplicates = {head: nodes for head, nodes in per_cat.items() if len(nodes) > 1}
        repeated = sum(len(nodes) - 1 for nodes in duplicates.values())
        head_counts[category]["UNIQUE_FILE_BACKED_HEADS"] = len(per_cat)
        head_counts[category]["DUPLICATE_HEAD_ADDRESSES"] = len(duplicates)
        head_counts[category]["DUPLICATE_HEAD_REPEATED_REFS"] = repeated
        duplicate_groups[category] = duplicates
        REPORT.append(f"HEAD_AUDIT category={category} counts={dict(head_counts[category])}")

    REPORT.extend(["", "UCLASS DEFAULT-NAME / UObject-HEAD REVIEW"])
    default_class_types = collections.Counter()
    all_class_types = collections.Counter()
    uclass_review = []
    for node in groups["UCLASS"]:
        all_class_types[node["class_type"]] += 1
        if (node["name"] or "").startswith("Default__"):
            default_class_types[node["class_type"]] += 1
        raw, rr = cp14.read_exact(
            space, node["va"] + cp14.UStruct_CHILD_PROPERTIES_OFFSET, 8
        )
        if raw is None:
            continue
        head = struct.unpack("<Q", raw)[0]
        if head in objects:
            uclass_review.append((node, head))
    REPORT.append("UCLASS_CLASS_TYPE_HISTOGRAM=" + repr(dict(all_class_types.most_common())))
    REPORT.append("UCLASS_DEFAULT_CLASS_TYPE_HISTOGRAM=" + repr(dict(default_class_types.most_common())))
    REPORT.append(f"UCLASS_DEFAULT_OR_UOBJECT_HEAD_REVIEW_COUNT={len(uclass_review)}")
    for node, head in uclass_review:
        if not ((node["name"] or "").startswith("Default__") or head in objects):
            continue
        field, status = field_at(
            space, head, node["va"], objects, blocks, block, cursor,
            name_cache, descriptor_cache
        )
        if field is None:
            REPORT.append(
                f"UCLASS_REVIEW source={meta(node['va'], objects)!r} "
                f"head=0x{head:X} head_object={meta(head, objects)!r} "
                f"field_read={status}"
            )
        else:
            REPORT.append(
                f"UCLASS_REVIEW source={meta(node['va'], objects)!r} "
                f"head=0x{head:X} head_object={meta(head, objects)!r} "
                f"field_owner_raw=0x{field['owner_raw']:X} "
                f"field_owner=0x{field['owner_pointer']:X} "
                f"field_tag={field['owner_tag']} "
                f"field_name={field['name']!r} "
                f"field_name_status={field['name_status']!r} "
                f"field_next=0x{field['next']:X} "
                f"field_next_status={field['next_status']}"
            )

    REPORT.extend(["", "ALL CHILDPROPERTIES HEADS THAT ARE REGISTRY UOBJECTS"])
    for (category, head), nodes in sorted(heads.items(), key=lambda item:(item[0][0],item[0][1])):
        if head in objects:
            REPORT.append(
                f"UOBJECT_HEAD category={category} head={meta(head, objects)!r} "
                f"sources={[{'name':n['name'],'va':hex(n['va']),'class_type':n['class_type']} for n in nodes]!r}"
            )

    REPORT.extend(["", "DUPLICATE HEAD / OWNER RELATIONSHIP AUDIT"])
    duplicate_owner_relation = collections.Counter()
    duplicate_chain_nodes = 0
    duplicate_chain_null = 0
    duplicate_total = 0
    repeated_refs = 0
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        for head, nodes in sorted(duplicate_groups[category].items()):
            duplicate_total += 1
            repeated_refs += len(nodes) - 1
            source_vas = {node["va"] for node in nodes}
            first, status = field_at(
                space, head, nodes[0]["va"], objects, blocks, block, cursor,
                name_cache, descriptor_cache
            )
            if first is None:
                REPORT.append(
                    f"DUPLICATE_HEAD category={category} head=0x{head:X} "
                    f"sources={len(nodes)} read={status}"
                )
                duplicate_owner_relation["FIRST_FIELD_READ_FAILED"] += 1
                continue
            owner = first["owner_pointer"]
            owner_member = owner in source_vas
            duplicate_owner_relation[
                "OWNER_IS_ONE_OF_HEAD_SOURCES" if owner_member else "OWNER_OUTSIDE_HEAD_SOURCES"
            ] += 1

            source_rows = []
            for node in nodes:
                outer = objects.get(node["outer_va"])
                source_rows.append({
                    "name": node["name"],
                    "va": hex(node["va"]),
                    "class_type": node["class_type"],
                    "outer": outer["name"] if outer else None,
                    "owner_match": node["va"] == owner,
                })

            visited = set()
            names = []
            owners = collections.Counter()
            tags = collections.Counter()
            classes = collections.Counter()
            stop = None
            current = head
            for depth in range(MAX_DEPTH):
                if current in visited:
                    stop = "CYCLE"
                    break
                visited.add(current)
                field, status = field_at(
                    space, current, nodes[0]["va"], objects, blocks, block, cursor,
                    name_cache, descriptor_cache
                )
                if field is None:
                    stop = status
                    break
                duplicate_chain_nodes += 1
                owners[field["owner_pointer"]] += 1
                tags[field["owner_tag"]] += 1
                classes[field["class_name"] or "<INVALID>"] += 1
                names.append(field["name"] or "<" + field["name_status"] + ">")
                if field["next_status"] == "NULL":
                    stop = "NULL"
                    duplicate_chain_null += 1
                    break
                if field["next_status"] != "FILE_BACKED":
                    stop = "NEXT_" + field["next_status"]
                    break
                current = field["next"]
            else:
                stop = "DEPTH_LIMIT"

            REPORT.append(
                f"DUPLICATE_HEAD category={category} head=0x{head:X} "
                f"source_count={len(nodes)} repeated_refs={len(nodes)-1} "
                f"first_owner_raw=0x{first['owner_raw']:X} tag={first['owner_tag']} "
                f"owner={meta(owner, objects)!r} owner_is_source_in_group={int(owner_member)} "
                f"owner_matching_sources={[n['name'] for n in nodes if n['va']==owner]!r} "
                f"chain_nodes={len(names)} chain_stop={stop} "
                f"chain_owner_histogram={dict((hex(k),v) for k,v in owners.items())!r} "
                f"chain_owner_tags={dict(tags)!r} chain_fieldclasses={dict(classes)!r} "
                f"names={names[:100]!r} sources={source_rows!r}"
            )

    REPORT.append(f"DUPLICATE_HEAD_GROUP_TOTAL={duplicate_total}")
    REPORT.append(f"DUPLICATE_HEAD_REPEATED_REF_TOTAL={repeated_refs}")
    REPORT.append(f"DUPLICATE_HEAD_OWNER_RELATIONSHIP={dict(duplicate_owner_relation)!r}")
    REPORT.append(f"DUPLICATE_HEAD_CHAIN_NODES_READ={duplicate_chain_nodes}")
    REPORT.append(f"DUPLICATE_HEAD_CHAIN_NULL_TERMINATED={duplicate_chain_null}")

    REPORT.extend(["", "UFUNCTION NON-SELF OWNER SOURCE AUDIT"])
    mismatch_sources = 0
    mismatch_heads = set()
    mismatch_owners = collections.Counter()
    for (category, head), nodes in sorted(heads.items(), key=lambda item:(item[0][0],item[0][1])):
        if category != "UFUNCTION":
            continue
        first, status = field_at(
            space, head, nodes[0]["va"], objects, blocks, block, cursor,
            name_cache, descriptor_cache
        )
        if first is None:
            continue
        owner = first["owner_pointer"]
        mismatched = [node for node in nodes if node["va"] != owner]
        if not mismatched:
            continue
        mismatch_sources += len(mismatched)
        mismatch_heads.add(head)
        mismatch_owners[owner] += len(mismatched)
        REPORT.append(
            f"UFUNCTION_NON_SELF_OWNER head=0x{head:X} "
            f"duplicate_head={int(len(nodes)>1)} source_count={len(nodes)} "
            f"owner={meta(owner, objects)!r} "
            f"owner_is_group_source={int(owner in {n['va'] for n in nodes})} "
            f"sources={[{'name':n['name'],'va':hex(n['va']),'class_type':n['class_type'],'outer':meta(n['outer_va'],objects)} for n in nodes]!r}"
        )
    REPORT.append(f"UFUNCTION_NON_SELF_SOURCE_REFERENCES={mismatch_sources}")
    REPORT.append(f"UFUNCTION_NON_SELF_HEAD_ADDRESSES={len(mismatch_heads)}")
    REPORT.append(
        "UFUNCTION_NON_SELF_OWNER_TARGETS=" + repr([
            (hex(address), count, meta(address, objects))
            for address, count in mismatch_owners.most_common(100)
        ])
    )

    REPORT.extend(["", "FINAL COUNTS"])
    REPORT.append(f"REGISTRY_OBJECTS={len(objects)}")
    REPORT.append(f"FIELDCLASS_DESCRIPTORS_READ={len(descriptor_cache)}")
    REPORT.append(f"FNAME_ENTRIES_DECODED={len(name_cache)}")
    REPORT.append(f"ReadRequests={space.read_requests}")
    REPORT.append(f"ReadSuccesses={space.read_successes}")
    REPORT.append(f"ReadFailures={space.read_failures}")
    REPORT.append(f"BytesReturned={space.bytes_returned}")
    REPORT.append("CoreAccess=read-only")
    REPORT.append("CoreModified=NO")
    REPORT.append("NewCoreCapture=NO")
    REPORT.append("ProcessAttached=NO")
    REPORT.append("LiveMemoryRead=NO")
    REPORT.append("GameMemoryWritten=NO")
    REPORT.append("IDAChanged=NO")
    REPORT.append("PROBE_STATUS=COMPLETE")

def run():
    if OUTPUT.exists():
        fail(f"Refusing to overwrite existing report: {OUTPUT}")
    cp15.REPORT = REPORT
    fd, data, space, objects, groups, chunks, blocks, block, cursor = cp15.initialize_core()
    try:
        cp14.verify_registry_items(space, groups, chunks)
        scan(space, objects, groups, blocks, block, cursor)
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
    owner = 0x12345000
    tagged = owner | 1
    if cp15.normalize_owner(tagged) != owner or cp15.owner_tag(tagged) != 1:
        fail("Owner pointer normalization self-test failed")
    if meta(owner, {}) is not None:
        fail("Empty registry lookup should be unresolved")
    print("OWNER_TAG_NORMALIZATION_SELF_TEST=PASS")
    print("REGISTRY_METADATA_LOOKUP_SELF_TEST=PASS")
    print("CP16_SELF_TEST=PASS")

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
