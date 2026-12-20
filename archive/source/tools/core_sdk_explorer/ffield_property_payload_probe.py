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
OUTPUT = Path(f"/tmp/SilverPalace_FProperty_Payload_Probe_{RUN_TAG}.txt")
MAX_CHAIN_DEPTH = 2048
EXTENSION_SIZE = 0x60
MAX_SAMPLES_PER_CLASS = 4
PROPERTY_SUFFIXES = ("Property",)
REPORT = [
    "SILVER PALACE FPROPERTY PAYLOAD DISCOVERY",
    "=========================================",
    "Purpose: capture bounded bytes after the validated 0x30-byte FField header for representative property subclasses.",
    "No FProperty member offsets are assumed or promoted by this probe.",
    "Existing 1.0.0.31 core and committed UObject registry only; read-only.",
]


def fail(message):
    raise RuntimeError(message)


def describe(address, objects):
    node = objects.get(address)
    if node is None:
        return {"va": hex(address), "registry": False}
    cls = objects.get(node["class_va"])
    outer = objects.get(node["outer_va"])
    return {
        "va": hex(address),
        "name": node["name"],
        "class_type": node["class_type"],
        "class_name": cls["name"] if cls else None,
        "outer_name": outer["name"] if outer else None,
        "outer_class_type": outer["class_type"] if outer else None,
        "index": node["index"],
    }


def source_summary(category, node):
    return {
        "category": category,
        "name": node["name"],
        "va": hex(node["va"]),
        "class_type": node["class_type"],
        "index": node["index"],
    }


def collect_heads(space, objects, groups):
    heads = collections.defaultdict(list)
    counts = collections.Counter()
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        for node in sorted(groups[category], key=lambda item: (item["name"] != "SPMapStatus", item["index"])):
            raw, rr = cp14.read_exact(
                space, node["va"] + cp14.UStruct_CHILD_PROPERTIES_OFFSET, 8
            )
            if raw is None:
                counts["HEAD_READ_" + rr.status] += 1
                continue
            head = struct.unpack("<Q", raw)[0]
            status = cp14.pointer_status(space, head)
            counts["HEAD_" + status] += 1
            if status == "FILE_BACKED":
                heads[(category, head)].append(node)
    return heads, counts


def extension_record(space, field, owner, category, sources, objects):
    raw, rr = cp14.read_exact(space, field["address"] + 0x30, EXTENSION_SIZE)
    if raw is None:
        extension_status = rr.status
        dwords = []
        qwords = []
    else:
        extension_status = "FILE_BACKED"
        dwords = [struct.unpack_from("<I", raw, offset)[0] for offset in range(0, len(raw), 4)]
        qwords = [struct.unpack_from("<Q", raw, offset)[0] for offset in range(0, len(raw), 8)]
    return {
        "field_va": field["address"],
        "field_name": field["name"],
        "field_name_status": field["name_status"],
        "field_class": field["class_name"],
        "field_class_name_id": field["class_descriptor_name_id"],
        "field_header": field["raw"].hex(),
        "flags_0x28": field["flags"],
        "owner": owner,
        "owner_meta": describe(owner, objects),
        "source_category": category,
        "sources": [source_summary(category, node) for node in sources],
        "extension_status": extension_status,
        "extension_raw": raw.hex() if raw is not None else None,
        "dwords_from_0x30": dwords,
        "qwords_from_0x30": qwords,
    }


def scan(space, objects, groups, blocks, current_block, current_cursor):
    head_map, head_status = collect_heads(space, objects, groups)
    name_cache = {}
    descriptor_cache = {}
    counts = collections.Counter()
    class_counts = collections.Counter()
    class_owners = collections.defaultdict(set)
    samples = []
    samples_by_class = collections.Counter()
    selected_owners = collections.defaultdict(set)
    special_fields = []

    REPORT.extend(["", "HEAD DISCOVERY"])
    REPORT.append("HEAD_STATUS=" + repr(dict(head_status)))
    unique_counts = collections.Counter()
    for (category, head), sources in head_map.items():
        unique_counts[category] += 1
        if len(sources) > 1:
            counts["DUPLICATE_HEAD_GROUPS"] += 1
            counts["DUPLICATE_HEAD_REPEATED_REFS"] += len(sources) - 1
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        REPORT.append(
            f"UNIQUE_HEADS category={category} count={unique_counts[category]} "
            f"source_refs={sum(len(v) for (cat, _),v in head_map.items() if cat == category)}"
        )

    for (category, head), sources in sorted(
        head_map.items(), key=lambda item: (item[0][0], item[0][1])
    ):
        counts["UNIQUE_HEADS_VISITED"] += 1
        if head in objects:
            counts["UOBJECT_HEADS_SKIPPED"] += 1
            continue

        source_vas = {node["va"] for node in sources}
        first, status = cp15.read_field(
            space, head, objects, sources[0]["va"], blocks, current_block,
            current_cursor, name_cache, descriptor_cache
        )
        if first is None:
            counts["FIRST_FIELD_READ_" + status] += 1
            continue
        owner = first["owner_pointer"]
        if owner in source_vas:
            counts["OWNER_MATCHES_SOURCE_GROUP"] += 1
        else:
            counts["OWNER_OUTSIDE_SOURCE_GROUP"] += 1

        visited = set()
        current = head
        chain_nodes = 0
        chain_status = "DEPTH_LIMIT"
        for depth in range(MAX_CHAIN_DEPTH):
            if current in visited:
                chain_status = "CYCLE"
                counts["CHAIN_CYCLES"] += 1
                break
            visited.add(current)
            field, field_status = cp15.read_field(
                space, current, objects, owner, blocks, current_block,
                current_cursor, name_cache, descriptor_cache
            )
            if field is None:
                chain_status = "FIELD_READ_" + field_status
                counts[chain_status] += 1
                break
            chain_nodes += 1
            counts["FIELD_NODES_READ"] += 1
            if field["owner_pointer"] != owner or field["owner_tag"] != 1:
                counts["FIELD_OWNER_MISMATCHES"] += 1
            field_class = field["class_name"] or "<" + field["class_name_status"] + ">"
            is_property = field_class.endswith(PROPERTY_SUFFIXES)
            is_spmap = any(node["name"] == "SPMapStatus" for node in sources)
            class_counts[field_class] += 1
            class_owners[field_class].add(owner)

            should_capture = False
            capture_reason = None
            if is_spmap:
                should_capture = True
                capture_reason = "SPMAPSTATUS_ALL_FIELDS"
            elif is_property and len(selected_owners[field_class]) < MAX_SAMPLES_PER_CLASS and owner not in selected_owners[field_class]:
                should_capture = True
                capture_reason = "PROPERTY_CLASS_OWNER_SAMPLE"
                selected_owners[field_class].add(owner)

            if should_capture:
                record = extension_record(
                    space, field, owner, category, sources, objects
                )
                record["capture_reason"] = capture_reason
                record["chain_head"] = head
                samples.append(record)
                samples_by_class[field_class] += 1
                if is_spmap:
                    special_fields.append(record)

            if field["next_status"] == "NULL":
                chain_status = "NULL"
                break
            if field["next_status"] != "FILE_BACKED":
                chain_status = "NEXT_" + field["next_status"]
                counts[chain_status] += 1
                break
            current = field["next"]
        else:
            counts["CHAIN_DEPTH_LIMITS"] += 1

        counts["CHAINS_VISITED"] += 1
        counts["CHAIN_NODES_TOTAL"] += chain_nodes
        counts["CHAIN_END_" + chain_status] += 1
        if len(sources) > 1:
            counts["DUPLICATE_HEAD_CHAINS"] += 1
            if owner in source_vas:
                counts["DUPLICATE_HEAD_OWNER_IN_GROUP"] += 1

    REPORT.extend(["", "CHAIN AND OWNER VALIDATION"])
    REPORT.append("CHAIN_COUNTS=" + repr(dict(counts)))
    REPORT.append("PROPERTY_CLASS_NODE_COUNTS=" + repr(dict(class_counts.most_common())))
    REPORT.append("PROPERTY_CLASS_DISTINCT_OWNERS=" + repr({k:len(v) for k,v in class_owners.items()}))
    REPORT.append("PROPERTY_CLASS_CAPTURE_COUNTS=" + repr(dict(samples_by_class.most_common())))
    REPORT.append(f"EXTENSION_BYTES_PER_SAMPLE={EXTENSION_SIZE}")
    REPORT.append("EXTENSION_RANGE=field+0x30 through field+0x8F (raw bytes only; allocation extent is not established)")
    REPORT.append("SPMAPSTATUS_CHAIN_FIELD_COUNT=" + str(len(special_fields)))

    REPORT.extend(["", "PROPERTY FIELD RAW EXTENSION SAMPLES"])
    for record in samples:
        REPORT.append("FIELD_SAMPLE=" + repr(record))

    REPORT.extend(["", "SAMPLE POINTER-SHAPED QWORD CLASSIFICATION"])
    pointer_stats = collections.defaultdict(collections.Counter)
    for record in samples:
        qwords = record["qwords_from_0x30"]
        if not qwords:
            continue
        for index, value in enumerate(qwords):
            status = cp14.pointer_status(space, value)
            if value in objects:
                status += "+REGISTRY"
            pointer_stats[(record["field_class"], 0x30 + index * 8)][status] += 1
    for (field_class, offset), histogram in sorted(pointer_stats.items()):
        REPORT.append(
            f"QWORD_SLOT class={field_class!r} offset=+0x{offset:X} counts={dict(histogram)!r}"
        )

    REPORT.extend(["", "FINAL COUNTS"])
    REPORT.append(f"REGISTRY_OBJECTS={len(objects)}")
    REPORT.append(f"FIELDCLASS_DESCRIPTORS_READ={len(descriptor_cache)}")
    REPORT.append(f"FNAME_ENTRIES_DECODED={len(name_cache)}")
    REPORT.append(f"PROPERTY_SAMPLE_RECORDS={len(samples)}")
    REPORT.append("CORE_ACCESS=READ_ONLY")
    REPORT.append("CORE_MODIFIED=NO")
    REPORT.append("NEW_CORE_CAPTURE=NO")
    REPORT.append("PROCESS_ATTACHED=NO")
    REPORT.append("LIVE_MEMORY_READ=NO")
    REPORT.append("GAME_MEMORY_WRITTEN=NO")
    REPORT.append("IDA_CHANGED=NO")
    REPORT.append("FPROPERTY_LAYOUT_STATUS=RAW_SAMPLES_ONLY")
    REPORT.append("PROBE_STATUS=COMPLETE")


def self_test():
    raw = bytes(range(96))
    dwords = [struct.unpack_from("<I", raw, offset)[0] for offset in range(0, len(raw), 4)]
    qwords = [struct.unpack_from("<Q", raw, offset)[0] for offset in range(0, len(raw), 8)]
    if len(dwords) != 24 or dwords[0] != 0x03020100:
        fail("Extension dword decoding self-test failed")
    if len(qwords) != 12 or qwords[0] != 0x0706050403020100:
        fail("Extension qword decoding self-test failed")
    print("PROPERTY_EXTENSION_DWORD_SELF_TEST=PASS")
    print("PROPERTY_EXTENSION_QWORD_SELF_TEST=PASS")
    cp15.self_test()
    print("CP17_SELF_TEST=PASS")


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
