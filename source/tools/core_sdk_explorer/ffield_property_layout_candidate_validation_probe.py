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
RUN_TAG = os.environ.get("SP_REPORT_TAG") or time.strftime("%Y%m%d_%H%M%S", time.gmtime())
OUTPUT = Path(f"/tmp/SilverPalace_FProperty_Layout_Candidate_Validation_{RUN_TAG}.txt")
MAX_CHAIN_DEPTH = 2048
EXTENSION_SIZE = 0x60
MAX_EXAMPLES_PER_CLASS = 3
MAX_NESTED_TARGETS_PER_CLASS_SLOT = 64
POINTER_SLOTS = tuple(range(0x48, 0x90, 8))
NESTED_PROPERTY_SLOTS = {
    "ArrayProperty": (0x78,),
    "MapProperty": (0x70, 0x78),
    "SetProperty": (0x70,),
    "OptionalProperty": (0x70,),
}
REGISTRY_POINTER_SLOTS = {
    "StructProperty": (0x70,),
    "ObjectProperty": (0x70,),
    "ClassProperty": (0x70, 0x78),
    "ByteProperty": (0x70,),
    "EnumProperty": (0x78,),
    "SoftObjectProperty": (0x70,),
    "SoftClassProperty": (0x70,),
    "WeakObjectProperty": (0x70,),
    "LazyObjectProperty": (0x70,),
    "DelegateProperty": (0x70,),
    "MulticastInlineDelegateProperty": (0x70,),
    "MulticastSparseDelegateProperty": (0x70,),
}
REPORT = [
    "SILVER PALACE FPROPERTY COMMON / SUBCLASS LAYOUT CANDIDATE VALIDATION",
    "=====================================================================",
    "Tests CP17 raw-field candidates across every unique ChildProperties chain in the existing core.",
    "Offsets are measured from the beginning of each FField header.",
    "No generic Unreal version layout is assumed; no member names are promoted by this probe.",
    "Existing core and committed UObject registry only; read-only.",
]


def fail(message):
    raise RuntimeError(message)


def object_meta(address, objects):
    node = objects.get(address)
    if node is None:
        return None
    cls = objects.get(node["class_va"])
    outer = objects.get(node["outer_va"])
    return {
        "va": hex(node["va"]),
        "name": node["name"],
        "class_type": node["class_type"],
        "class_name": cls["name"] if cls else None,
        "outer_name": outer["name"] if outer else None,
        "index": node["index"],
    }


def ptr_status(space, value, objects):
    status = cp14.pointer_status(space, value)
    if value in objects:
        return status + "+REGISTRY"
    return status


def collect_heads(space, groups):
    heads = collections.defaultdict(list)
    status_counts = collections.Counter()
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        ordered = sorted(
            groups[category],
            key=lambda node: (node["name"] != "SPMapStatus", node["index"]),
        )
        for node in ordered:
            raw, rr = cp14.read_exact(
                space, node["va"] + cp14.UStruct_CHILD_PROPERTIES_OFFSET, 8
            )
            if raw is None:
                status_counts["HEAD_READ_" + rr.status] += 1
                continue
            head = struct.unpack("<Q", raw)[0]
            status = cp14.pointer_status(space, head)
            status_counts["HEAD_" + status] += 1
            if status == "FILE_BACKED":
                heads[(category, head)].append(node)
    return heads, status_counts


def unpack_extension(raw):
    if len(raw) != EXTENSION_SIZE:
        fail(f"Unexpected extension length: {len(raw)}")
    return {
        "value_30": struct.unpack_from("<i", raw, 0x00)[0],
        "value_34": struct.unpack_from("<i", raw, 0x04)[0],
        "flags_38": struct.unpack_from("<Q", raw, 0x08)[0],
        "value_40": struct.unpack_from("<I", raw, 0x10)[0],
        "offset_44": struct.unpack_from("<i", raw, 0x14)[0],
        "ptr_48": struct.unpack_from("<Q", raw, 0x18)[0],
        "ptr_50": struct.unpack_from("<Q", raw, 0x20)[0],
        "ptr_58": struct.unpack_from("<Q", raw, 0x28)[0],
        "ptr_60": struct.unpack_from("<Q", raw, 0x30)[0],
        "ptr_68": struct.unpack_from("<Q", raw, 0x38)[0],
        "ptr_70": struct.unpack_from("<Q", raw, 0x40)[0],
        "ptr_78": struct.unpack_from("<Q", raw, 0x48)[0],
        "ptr_80": struct.unpack_from("<Q", raw, 0x50)[0],
        "ptr_88": struct.unpack_from("<Q", raw, 0x58)[0],
    }


def sample_row(space, field, owner, ext, objects):
    registry = {}
    for offset in (0x48, 0x50, 0x58, 0x60, 0x68, 0x70, 0x78, 0x80, 0x88):
        value = ext[f"ptr_{offset:02X}".lower()]
        registry[f"+0x{offset:X}"] = {
            "value": hex(value),
            "status": ptr_status(space, value, objects),
            "target": object_meta(value, objects),
        }
    return {
        "field": field["name"],
        "field_va": hex(field["address"]),
        "field_class": field["class_name"],
        "owner": object_meta(owner, objects),
        "value_0x30": ext["value_30"],
        "value_0x34": ext["value_34"],
        "flags_0x38": hex(ext["flags_38"]),
        "value_0x40": ext["value_40"],
        "offset_0x44": ext["offset_44"],
        "next_0x18": hex(field["next"]),
        "candidate_0x48": hex(ext["ptr_48"]),
        "candidate_0x48_equals_next": ext["ptr_48"] == field["next"],
        "pointer_slots": registry,
    }


def new_per_class_stats():
    values = collections.defaultdict(int)
    for key in (
        "VALUE_0X30",
        "VALUE_0X34",
        "FLAGS_0X38",
        "VALUE_0X40",
        "OFFSET_MOD_4",
        "LINK48_STATUS",
    ):
        values[key] = collections.Counter()
    return values


def scan(space, objects, groups, blocks, current_block, current_cursor):
    head_map, head_status = collect_heads(space, groups)
    REPORT.extend(["", "UNIQUE CHILDPROPERTIES HEAD SET"])
    REPORT.append("HEAD_STATUS=" + repr(dict(head_status)))
    unique_by_category = collections.Counter()
    refs_by_category = collections.Counter()
    for (category, head), sources in head_map.items():
        unique_by_category[category] += 1
        refs_by_category[category] += len(sources)
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        REPORT.append(
            f"UNIQUE_HEADS category={category} count={unique_by_category[category]} "
            f"source_refs={refs_by_category[category]}"
        )

    counts = collections.Counter()
    class_counts = collections.Counter()
    per_class = collections.defaultdict(new_per_class_stats)
    slot_status = collections.defaultdict(collections.Counter)
    registry_target_types = collections.defaultdict(collections.Counter)
    registry_target_names = collections.defaultdict(collections.Counter)
    candidate_registry_hits = collections.defaultdict(collections.Counter)
    nested_counts = collections.defaultdict(collections.Counter)
    nested_examples = collections.defaultdict(list)
    nested_seen = collections.defaultdict(set)
    examples = collections.defaultdict(list)
    example_owners = collections.defaultdict(set)
    property_offset_samples = []
    globally_seen = set()
    name_cache = {}
    descriptor_cache = {}

    for (category, head), sources in sorted(
        head_map.items(), key=lambda item: (item[0][0], item[0][1])
    ):
        counts["UNIQUE_HEADS_VISITED"] += 1
        if head in objects:
            counts["UOBJECT_HEADS_SKIPPED"] += 1
            continue

        source_vas = {node["va"] for node in sources}
        first, first_status = cp15.read_field(
            space, head, objects, sources[0]["va"], blocks, current_block,
            current_cursor, name_cache, descriptor_cache
        )
        if first is None:
            counts["FIRST_FIELD_READ_" + first_status] += 1
            continue
        owner = first["owner_pointer"]
        if first["owner_tag"] != 1 or owner not in source_vas:
            counts["HEAD_OWNER_GROUP_MISMATCH"] += 1

        visited = set()
        current = head
        chain_end = "DEPTH_LIMIT"
        for depth in range(MAX_CHAIN_DEPTH):
            if current in visited:
                chain_end = "CYCLE"
                counts["CHAIN_CYCLES"] += 1
                break
            visited.add(current)
            if current in globally_seen:
                chain_end = "SHARED_NODE_FROM_ANOTHER_HEAD"
                counts["CROSS_HEAD_SHARED_NODES"] += 1
                break
            globally_seen.add(current)

            field, field_status = cp15.read_field(
                space, current, objects, owner, blocks, current_block,
                current_cursor, name_cache, descriptor_cache
            )
            if field is None:
                chain_end = "FIELD_READ_" + field_status
                counts[chain_end] += 1
                break

            counts["FIELD_NODES_READ"] += 1
            field_class = field["class_name"] or "<" + field["class_name_status"] + ">"
            class_counts[field_class] += 1
            class_key = field_class

            if field["owner_tag"] != 1 or field["owner_pointer"] != owner:
                counts["FIELD_OWNER_MISMATCHES"] += 1
                per_class[class_key]["OWNER_MISMATCHES"] += 1

            raw, rr = cp14.read_exact(space, current + 0x30, EXTENSION_SIZE)
            if raw is None:
                counts["EXTENSION_READ_" + rr.status] += 1
                per_class[class_key]["EXTENSION_READ_" + rr.status] += 1
            else:
                counts["EXTENSION_READ_OK"] += 1
                ext = unpack_extension(raw)
                per_class[class_key]["EXTENSION_READ_OK"] += 1
                per_class[class_key]["VALUE_0X30"][ext["value_30"]] += 1
                per_class[class_key]["VALUE_0X34"][ext["value_34"]] += 1
                per_class[class_key]["FLAGS_0X38"][ext["flags_38"]] += 1
                per_class[class_key]["VALUE_0X40"][ext["value_40"]] += 1
                per_class[class_key]["OFFSET_MOD_4"][ext["offset_44"] % 4] += 1
                per_class[class_key]["OFFSET_NEGATIVE"] += int(ext["offset_44"] < 0)
                per_class[class_key]["OFFSET_MIN"] = min(
                    per_class[class_key].get("OFFSET_MIN", ext["offset_44"]),
                    ext["offset_44"],
                )
                per_class[class_key]["OFFSET_MAX"] = max(
                    per_class[class_key].get("OFFSET_MAX", ext["offset_44"]),
                    ext["offset_44"],
                )

                link = ext["ptr_48"]
                per_class[class_key]["LINK48_EQUALS_FFIELD_NEXT"] += int(
                    link == field["next"]
                )
                per_class[class_key]["LINK48_NULL"] += int(link == 0)
                per_class[class_key]["LINK48_OTHER"] += int(
                    link != 0 and link != field["next"]
                )
                per_class[class_key]["LINK48_STATUS"][ptr_status(space, link, objects)] += 1

                for offset in POINTER_SLOTS:
                    value = ext[f"ptr_{offset:02X}".lower()]
                    status = ptr_status(space, value, objects)
                    slot_status[(class_key, offset)][status] += 1
                    if value in objects:
                        target = objects[value]
                        target_type = target["class_type"]
                        registry_target_types[(class_key, offset)][target_type] += 1
                        registry_target_names[(class_key, offset)][target["name"]] += 1

                for offset in REGISTRY_POINTER_SLOTS.get(class_key, ()):
                    value = ext[f"ptr_{offset:02X}".lower()]
                    if value in objects:
                        target = objects[value]
                        candidate_registry_hits[(class_key, offset)][target["class_type"]] += 1

                for offset in NESTED_PROPERTY_SLOTS.get(class_key, ()):
                    value = ext[f"ptr_{offset:02X}".lower()]
                    nested_key = (class_key, offset)
                    if value == 0:
                        nested_counts[nested_key]["NULL"] += 1
                        continue
                    status = cp14.pointer_status(space, value)
                    if status != "FILE_BACKED":
                        nested_counts[nested_key]["TARGET_" + status] += 1
                        continue
                    nested_counts[nested_key]["FILE_BACKED_CANDIDATE"] += 1
                    if value in objects:
                        nested_counts[nested_key]["TARGET_IS_UOBJECT"] += 1
                        continue
                    if value in nested_seen[nested_key]:
                        nested_counts[nested_key]["DUPLICATE_TARGET"] += 1
                        continue
                    if len(nested_seen[nested_key]) >= MAX_NESTED_TARGETS_PER_CLASS_SLOT:
                        nested_counts[nested_key]["SAMPLE_LIMIT_REACHED"] += 1
                        continue
                    nested_seen[nested_key].add(value)
                    nested, nested_status = cp15.read_field(
                        space, value, objects, owner, blocks, current_block,
                        current_cursor, name_cache, descriptor_cache
                    )
                    if nested is None:
                        nested_counts[nested_key]["NOT_VALID_FFIELD_" + nested_status] += 1
                    else:
                        nested_counts[nested_key]["VALID_FFIELD"] += 1
                        nested_counts[nested_key]["NESTED_OWNER_MATCH"] += int(
                            nested["owner_tag"] == 1 and nested["owner_pointer"] == owner
                        )
                        nested_counts[nested_key]["NESTED_OWNER_OTHER"] += int(
                            nested["owner_tag"] != 1 or nested["owner_pointer"] != owner
                        )
                        nested_counts[nested_key]["NESTED_CLASS_" + str(nested["class_name"])] += 1
                        if len(nested_examples[nested_key]) < 8:
                            nested_examples[nested_key].append({
                                "parent_field": field["name"],
                                "parent_owner": object_meta(owner, objects),
                                "parent_field_va": hex(current),
                                "pointer": hex(value),
                                "nested_name": nested["name"],
                                "nested_class": nested["class_name"],
                                "nested_owner": object_meta(nested["owner_pointer"], objects),
                                "owner_tag": nested["owner_tag"],
                            })

                if (
                    len(examples[class_key]) < MAX_EXAMPLES_PER_CLASS
                    and owner not in example_owners[class_key]
                ):
                    examples[class_key].append(sample_row(space, field, owner, ext, objects))
                    example_owners[class_key].add(owner)

                if field["name"] in ("MapType", "ScaleMin", "ScaleMax", "Offset", "DuctMapPosList"):
                    property_offset_samples.append({
                        "owner": object_meta(owner, objects),
                        "field": field["name"],
                        "field_va": hex(current),
                        "field_class": field_class,
                        "value_0x30": ext["value_30"],
                        "value_0x34": ext["value_34"],
                        "flags_0x38": hex(ext["flags_38"]),
                        "value_0x40": ext["value_40"],
                        "offset_0x44": ext["offset_44"],
                        "link_0x48": hex(link),
                        "ffield_next_0x18": hex(field["next"]),
                    })

            if field["next_status"] == "NULL":
                chain_end = "NULL"
                break
            if field["next_status"] != "FILE_BACKED":
                chain_end = "NEXT_" + field["next_status"]
                counts[chain_end] += 1
                break
            current = field["next"]
        else:
            counts["CHAIN_DEPTH_LIMITS"] += 1

        counts["CHAINS_VISITED"] += 1
        counts["CHAIN_END_" + chain_end] += 1

    REPORT.extend(["", "FULL CHAIN / EXTENSION COUNTS"])
    REPORT.append("CHAIN_COUNTS=" + repr(dict(counts)))
    REPORT.append("FIELD_CLASS_NODE_COUNTS=" + repr(dict(class_counts.most_common())))
    REPORT.append(f"POINTER_SLOTS_TESTED={len(POINTER_SLOTS)}")
    REPORT.append(f"EXTENSION_BYTES_PER_NODE={EXTENSION_SIZE}")
    REPORT.append(
        "COMMON_FIELD_LAYOUT_CANDIDATES=+0x30:dword_candidate,+0x34:dword_candidate,"
        "+0x38:qword_candidate,+0x40:dword_candidate,+0x44:signed_dword_candidate,"
        "+0x48:qword_link_candidate"
    )
    REPORT.append("PROPERTY_OFFSET_CANDIDATE_SAMPLES=" + repr(property_offset_samples[:64]))

    REPORT.extend(["", "PER-CLASS COMMON FIELD HISTOGRAMS"])
    for field_class in sorted(class_counts):
        values = per_class[field_class]
        def top(counter_name, limit=12):
            counter = values.get(counter_name, collections.Counter())
            if not isinstance(counter, collections.Counter):
                return {}
            return dict(counter.most_common(limit))
        REPORT.append(
            f"CLASS_COMMON_STATS class={field_class!r} nodes={class_counts[field_class]} "
            f"value_0x30={top('VALUE_0X30')} value_0x34={top('VALUE_0X34')} "
            f"flags_0x38={top('FLAGS_0X38',8)} value_0x40={top('VALUE_0X40')} "
            f"offset_mod_4={top('OFFSET_MOD_4')} "
            f"offset_min={values.get('OFFSET_MIN')} offset_max={values.get('OFFSET_MAX')} "
            f"offset_negative={values.get('OFFSET_NEGATIVE',0)} "
            f"link48_equals_next={values.get('LINK48_EQUALS_FFIELD_NEXT',0)} "
            f"link48_null={values.get('LINK48_NULL',0)} "
            f"link48_other={values.get('LINK48_OTHER',0)} "
            f"link48_status={top('LINK48_STATUS')}"
        )

    REPORT.extend(["", "POINTER SLOT STATUS / REGISTRY TARGET HISTOGRAMS"])
    for field_class, offset in sorted(slot_status, key=lambda item:(item[0],item[1])):
        key = (field_class, offset)
        REPORT.append(
            f"POINTER_SLOT class={field_class!r} offset=+0x{offset:X} "
            f"status={dict(slot_status[key])!r} "
            f"target_class_types={dict(registry_target_types[key].most_common(12))!r} "
            f"target_names={dict(registry_target_names[key].most_common(12))!r}"
        )

    REPORT.extend(["", "CLASS-SPECIFIC REGISTRY POINTER CANDIDATE HISTOGRAMS"])
    for key in sorted(candidate_registry_hits, key=lambda item:(item[0],item[1])):
        REPORT.append(
            f"REGISTRY_CANDIDATE class={key[0]!r} offset=+0x{key[1]:X} "
            f"target_class_types={dict(candidate_registry_hits[key])!r}"
        )

    REPORT.extend(["", "NESTED PROPERTY POINTER CANDIDATE VALIDATION"])
    for key in sorted(nested_counts, key=lambda item:(item[0],item[1])):
        REPORT.append(
            f"NESTED_SLOT class={key[0]!r} offset=+0x{key[1]:X} "
            f"counts={dict(nested_counts[key])!r}"
        )
        for example in nested_examples[key]:
            REPORT.append("NESTED_EXAMPLE=" + repr(example))

    REPORT.extend(["", "BOUNDED PER-CLASS RAW EXAMPLES"])
    for field_class in sorted(examples):
        for example in examples[field_class]:
            REPORT.append("FIELD_LAYOUT_SAMPLE=" + repr(example))

    REPORT.extend(["", "FINAL COUNTS"])
    REPORT.append(f"REGISTRY_OBJECTS={len(objects)}")
    REPORT.append(f"FIELDCLASS_DESCRIPTORS_READ={len(descriptor_cache)}")
    REPORT.append(f"FNAME_ENTRIES_DECODED={len(name_cache)}")
    REPORT.append(f"UNIQUE_FFIELD_NODES_READ={len(globally_seen)}")
    REPORT.append(f"EXTENSION_BYTES_REQUESTED={counts['EXTENSION_READ_OK'] * EXTENSION_SIZE}")
    REPORT.append("CoreAccess=read-only")
    REPORT.append("CoreModified=NO")
    REPORT.append("NewCoreCapture=NO")
    REPORT.append("ProcessAttached=NO")
    REPORT.append("LiveMemoryRead=NO")
    REPORT.append("GameMemoryWritten=NO")
    REPORT.append("IDAChanged=NO")
    REPORT.append("COMMON_FPROPERTY_LAYOUT_STATUS=CANDIDATES_ONLY")
    REPORT.append("FPropertyLayoutValidated=NO")
    REPORT.append("PROBE_STATUS=COMPLETE")


def self_test():
    raw = bytes(range(EXTENSION_SIZE))
    ext = unpack_extension(raw)
    if ext["value_30"] != 0x03020100:
        fail("value_0x30 decoding self-test failed")
    if ext["value_34"] != 0x07060504:
        fail("value_0x34 decoding self-test failed")
    if ext["flags_38"] != 0x0F0E0D0C0B0A0908:
        fail("flags_0x38 decoding self-test failed")
    if ext["ptr_48"] != 0x1F1E1D1C1B1A1918:
        fail("pointer_0x48 decoding self-test failed")
    print("PROPERTY_COMMON_EXTENSION_DECODE_SELF_TEST=PASS")
    stats = new_per_class_stats()
    stats["OWNER_MISMATCHES"] += 1
    stats["EXTENSION_READ_BLOCKED"] += 1
    stats["VALUE_0X30"][4] += 1
    stats["LINK48_STATUS"]["FILE_BACKED"] += 1
    if (
        stats["OWNER_MISMATCHES"] != 1
        or stats["EXTENSION_READ_BLOCKED"] != 1
        or stats["VALUE_0X30"].get(4) != 1
        or stats["LINK48_STATUS"].get("FILE_BACKED") != 1
    ):
        fail("per-class accumulator self-test failed")
    print("PER_CLASS_HISTOGRAM_ACCUMULATOR_SELF_TEST=PASS")
    cp15.self_test()
    print("CP18_SELF_TEST=PASS")


def run():
    if OUTPUT.exists():
        fail(f"Refusing to overwrite existing report: {OUTPUT}")
    cp15.REPORT = REPORT
    cp14.REPORT = REPORT
    fd, data, space, objects, groups, chunks, blocks, current_block, current_cursor = cp15.initialize_core()
    try:
        cp14.verify_registry_items(space, groups, chunks)
        scan(space, objects, groups, blocks, current_block, current_cursor)
        REPORT.extend([
            f"ReadRequests={space.read_requests}",
            f"ReadSuccesses={space.read_successes}",
            f"ReadFailures={space.read_failures}",
            f"BytesReturned={space.bytes_returned}",
            "CoreAccess=read-only",
            "CoreModified=NO",
            "NewCoreCapture=NO",
            "ProcessAttached=NO",
            "LiveMemoryRead=NO",
            "GameMemoryWritten=NO",
            "IDAChanged=NO",
            "COMMON_FPROPERTY_LAYOUT_STATUS=CANDIDATES_ONLY",
            "FPropertyLayoutValidated=NO",
            "PROBE_STATUS=COMPLETE",
        ])
    finally:
        data.close()
        os.close(fd)

    report_text = "\n".join(REPORT) + "\n"
    OUTPUT.write_text(report_text, encoding="utf-8")
    print(report_text, end="")
    print(f"REPORT_PATH={OUTPUT}")
    print(f"REPORT_BYTES={OUTPUT.stat().st_size}")
    print(f"REPORT_SHA256={cp15.sha256_file(OUTPUT)}")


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
            "COMMON_FPROPERTY_LAYOUT_STATUS=FAILED",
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
