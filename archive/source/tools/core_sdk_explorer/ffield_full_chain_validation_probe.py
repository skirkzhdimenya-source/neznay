#!/usr/bin/env python3
import collections
import hashlib
import mmap
import os
import struct
import sys
import time
import traceback
from pathlib import Path

import ustruct_childproperties_validation_probe as cp14

CORE = cp14.CORE
DATASET = cp14.DATASET
EXPECTED_CORE_BYTES = cp14.EXPECTED_CORE_BYTES
EXPECTED_DATASET_BYTES = cp14.EXPECTED_DATASET_BYTES
EXPECTED_DATASET_SHA256 = cp14.EXPECTED_DATASET_SHA256
MAX_CHAIN_DEPTH = 2048
MAX_SAMPLES_PER_CATEGORY = 8
RUN_TAG = os.environ.get("SP_REPORT_TAG") or time.strftime("%Y%m%d_%H%M%S", time.gmtime())
OUTPUT = Path(f"/tmp/SilverPalace_FField_Full_Chain_Validation_{RUN_TAG}.txt")
REPORT = [
    "SILVER PALACE FFIELD FULL CHILDPROPERTIES CHAIN VALIDATION",
    "==========================================================",
    "Purpose: validate the +0x50 ChildProperties head and layout A against every reachable field node.",
    "Candidate layout A: vtable +0x00, FFieldClass +0x08, Owner +0x10, Next +0x18, FName +0x20, flags +0x28.",
    "Owner low-bit tag and masked owner pointer are tested directly; no UE minor version is assumed.",
    "Existing core and committed UObject registry only; read-only.",
]

def fail(message):
    raise RuntimeError(message)

def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def normalize_owner(owner_raw):
    return owner_raw & ~1

def owner_tag(owner_raw):
    return owner_raw & 1

def decode_name(space, entry_id, blocks, current_block, current_cursor, cache):
    return cp14.decode_fname_entry(
        space, entry_id, blocks, current_block, current_cursor, cache
    )

def safe_name(decoded):
    return cp14.safe_name(decoded)

def read_field(space, address, objects, source_va, blocks, current_block, current_cursor,
               name_cache, descriptor_cache):
    raw, rr = cp14.read_exact(space, address, 0x30)
    if raw is None:
        return None, "FIELD_READ_" + rr.status

    vtable = struct.unpack_from("<Q", raw, 0x00)[0]
    class_pointer = struct.unpack_from("<Q", raw, 0x08)[0]
    owner_raw = struct.unpack_from("<Q", raw, 0x10)[0]
    next_pointer = struct.unpack_from("<Q", raw, 0x18)[0]
    name_id, name_number = struct.unpack_from("<II", raw, 0x20)
    flags = struct.unpack_from("<I", raw, 0x28)[0]

    name_decoded = decode_name(
        space, name_id, blocks, current_block, current_cursor, name_cache
    )
    field_name = safe_name(name_decoded)

    descriptor = descriptor_cache.get(class_pointer)
    if descriptor is None:
        descriptor = {
            "status": "UNRESOLVED",
            "name": None,
            "name_id": None,
            "raw": None,
        }
        descriptor_raw, descriptor_read = cp14.read_exact(space, class_pointer, 0x20)
        if descriptor_raw is None:
            descriptor["status"] = "DESCRIPTOR_READ_" + descriptor_read.status
        else:
            descriptor_id = struct.unpack_from("<I", descriptor_raw, 0x00)[0]
            descriptor_decoded = decode_name(
                space, descriptor_id, blocks, current_block, current_cursor, name_cache
            )
            descriptor["name_id"] = descriptor_id
            descriptor["name"] = safe_name(descriptor_decoded)
            descriptor["status"] = descriptor_decoded["status"]
            descriptor["raw"] = descriptor_raw.hex()
        descriptor_cache[class_pointer] = descriptor

    owner_pointer = normalize_owner(owner_raw)
    tag = owner_tag(owner_raw)
    field = {
        "address": address,
        "raw": raw,
        "vtable": vtable,
        "vtable_status": cp14.pointer_status(space, vtable),
        "class_pointer": class_pointer,
        "class_status": cp14.pointer_status(space, class_pointer),
        "class_name": descriptor["name"],
        "class_name_status": descriptor["status"],
        "class_descriptor_name_id": descriptor["name_id"],
        "class_descriptor_raw": descriptor["raw"],
        "owner_raw": owner_raw,
        "owner_tag": tag,
        "owner_pointer": owner_pointer,
        "owner_pointer_status": cp14.pointer_status(space, owner_pointer),
        "owner_registry": owner_pointer in objects,
        "owner_is_source": owner_pointer == source_va,
        "next": next_pointer,
        "next_status": cp14.pointer_status(space, next_pointer),
        "name_id": name_id,
        "name_number": name_number,
        "name": field_name,
        "name_status": name_decoded["status"],
        "flags": flags,
    }
    return field, "OK"

def scan_all_chains(space, objects, groups, blocks, current_block, current_cursor):
    name_cache = {}
    descriptor_cache = {}
    head_summary = collections.defaultdict(collections.Counter)
    chain_summary = collections.defaultdict(collections.Counter)
    class_name_counts = collections.defaultdict(collections.Counter)
    field_name_status = collections.defaultdict(collections.Counter)
    flags_histograms = collections.defaultdict(collections.Counter)
    name_number_histograms = collections.defaultdict(collections.Counter)
    owner_tag_histograms = collections.defaultdict(collections.Counter)
    owner_status_histograms = collections.defaultdict(collections.Counter)
    samples = collections.defaultdict(list)
    anomalies = collections.defaultdict(list)
    all_head_chains_valid = True
    total_heads = 0
    total_nodes = 0
    duplicate_heads = collections.Counter()
    seen_heads = set()

    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        ordered = sorted(
            groups[category],
            key=lambda node: (node["name"] != "SPMapStatus", node["index"]),
        )
        for node in ordered:
            source_va = node["va"]
            source_raw, source_read = cp14.read_exact(
                space, source_va + cp14.UStruct_CHILD_PROPERTIES_OFFSET, 8
            )
            if source_raw is None:
                head_summary[category]["SOURCE_READ_" + source_read.status] += 1
                all_head_chains_valid = False
                continue

            head = struct.unpack("<Q", source_raw)[0]
            head_status = cp14.pointer_status(space, head)
            head_summary[category]["SOURCE_READ_OK"] += 1
            head_summary[category]["HEAD_" + head_status] += 1
            if head_status != "FILE_BACKED":
                if head_status != "NULL":
                    all_head_chains_valid = False
                continue

            total_heads += 1
            head_summary[category]["HEAD_FILE_BACKED"] += 1
            if head in seen_heads:
                duplicate_heads[category] += 1
            seen_heads.add(head)

            visited = set()
            names = []
            class_names = []
            owner_all_match = True
            owner_all_tagged = True
            names_all_valid = True
            classes_all_valid = True
            vtables_all_backed = True
            next_all_valid = True
            stopped = None
            first_field = None
            chain_node_count = 0

            current = head
            for depth in range(MAX_CHAIN_DEPTH):
                if current in visited:
                    stopped = "CYCLE"
                    chain_summary[category]["CYCLES"] += 1
                    break
                visited.add(current)

                field, status = read_field(
                    space, current, objects, source_va, blocks, current_block,
                    current_cursor, name_cache, descriptor_cache
                )
                if field is None:
                    stopped = status
                    chain_summary[category][status] += 1
                    break

                chain_node_count += 1
                total_nodes += 1
                if first_field is None:
                    first_field = field

                chain_summary[category]["NODES_READ_OK"] += 1
                chain_summary[category]["VTABLE_FILE_BACKED"] += int(
                    field["vtable_status"] == "FILE_BACKED"
                )
                chain_summary[category]["CLASSPRIVATE_FILE_BACKED"] += int(
                    field["class_status"] == "FILE_BACKED"
                )
                chain_summary[category]["CLASS_NAME_OK"] += int(
                    field["class_name"] is not None
                )
                chain_summary[category]["OWNER_TAG_ONE"] += int(field["owner_tag"] == 1)
                chain_summary[category]["OWNER_MASK_MATCH_SOURCE"] += int(
                    field["owner_is_source"] and field["owner_tag"] == 1
                )
                chain_summary[category]["OWNER_POINTER_FILE_BACKED"] += int(
                    field["owner_pointer_status"] == "FILE_BACKED"
                )
                chain_summary[category]["OWNER_POINTER_REGISTRY_OBJECT"] += int(
                    field["owner_registry"]
                )
                chain_summary[category]["FIELD_FNAME_OK"] += int(
                    field["name"] is not None
                )
                chain_summary[category]["FLAGS_32BIT_READ"] += 1
                chain_summary[category]["NEXT_FILE_BACKED"] += int(
                    field["next_status"] == "FILE_BACKED"
                )
                chain_summary[category]["NEXT_NULL"] += int(field["next_status"] == "NULL")

                owner_tag_histograms[category][field["owner_tag"]] += 1
                owner_status_histograms[category][field["owner_pointer_status"]] += 1
                if field["class_name"]:
                    class_name_counts[category][field["class_name"]] += 1
                field_name_status[category][field["name_status"]] += 1
                flags_histograms[category][field["flags"]] += 1
                name_number_histograms[category][field["name_number"]] += 1

                if field["name"] is not None:
                    names.append(field["name"])
                else:
                    names.append("<" + field["name_status"] + ">")
                class_names.append(
                    field["class_name"] if field["class_name"] else
                    "<" + field["class_name_status"] + ">"
                )

                if field["owner_tag"] != 1 or not field["owner_is_source"]:
                    owner_all_match = False
                    if len(anomalies[category]) < 24:
                        anomalies[category].append(
                            f"OWNER source={node['name']!r} source_va=0x{source_va:X} "
                            f"field=0x{current:X} owner_raw=0x{field['owner_raw']:X} "
                            f"tag={field['owner_tag']} normalized=0x{field['owner_pointer']:X} "
                            f"normalized_status={field['owner_pointer_status']}"
                        )
                if field["owner_tag"] != 1:
                    owner_all_tagged = False
                if field["name"] is None:
                    names_all_valid = False
                if field["class_status"] != "FILE_BACKED" or field["class_name"] is None:
                    classes_all_valid = False
                if field["vtable_status"] != "FILE_BACKED":
                    vtables_all_backed = False

                if field["next_status"] == "NULL":
                    stopped = "NULL"
                    break
                if field["next_status"] != "FILE_BACKED":
                    stopped = "NEXT_" + field["next_status"]
                    next_all_valid = False
                    break
                current = field["next"]
            else:
                stopped = "DEPTH_LIMIT"
                chain_summary[category]["DEPTH_LIMIT"] += 1

            if stopped == "NULL":
                chain_summary[category]["NULL_TERMINATED"] += 1
            elif stopped == "NEXT_UNMAPPED":
                next_all_valid = False
            elif stopped not in ("NULL",):
                next_all_valid = False

            chain_summary[category]["CHAINS"] += 1
            chain_summary[category]["OWNER_ALL_MATCH_SOURCE"] += int(owner_all_match)
            chain_summary[category]["OWNER_ALL_TAGGED"] += int(owner_all_tagged)
            chain_summary[category]["NAMES_ALL_VALID"] += int(names_all_valid)
            chain_summary[category]["CLASSES_ALL_VALID"] += int(classes_all_valid)
            chain_summary[category]["VTABLES_ALL_BACKED"] += int(vtables_all_backed)
            chain_summary[category]["NEXT_CHAIN_VALID"] += int(next_all_valid)
            chain_summary[category]["MAX_CHAIN_LENGTH"] = max(
                chain_summary[category]["MAX_CHAIN_LENGTH"], chain_node_count
            )
            chain_summary[category]["TOTAL_CHAIN_LENGTH"] += chain_node_count
            if not (
                stopped == "NULL" and owner_all_match and owner_all_tagged and
                names_all_valid and classes_all_valid and vtables_all_backed and
                next_all_valid and chain_node_count > 0
            ):
                all_head_chains_valid = False

            if len(samples[category]) < MAX_SAMPLES_PER_CATEGORY or node["name"] == "SPMapStatus":
                if first_field is None:
                    sample = (
                        f"CHAIN_SAMPLE category={category} source={node['name']!r} "
                        f"source_va=0x{source_va:X} head=0x{head:X} "
                        f"first_field_read=FAILED stopped={stopped} nodes={chain_node_count}"
                    )
                else:
                    sample = (
                        f"CHAIN_SAMPLE category={category} source={node['name']!r} "
                        f"source_va=0x{source_va:X} head=0x{head:X} "
                        f"first_owner_raw=0x{first_field['owner_raw']:X} "
                        f"first_owner_tag={first_field['owner_tag']} "
                        f"first_owner_normalized=0x{first_field['owner_pointer']:X} "
                        f"first_class_pointer=0x{first_field['class_pointer']:X} "
                        f"first_class={first_field['class_name']!r} "
                        f"first_class_name_id={first_field['class_descriptor_name_id']!r} "
                        f"first_class_descriptor_raw={first_field['class_descriptor_raw']!r} "
                        f"first_name={first_field['name']!r} "
                        f"first_field_raw={first_field['raw'].hex()} "
                        f"names={names[:64]!r} classes={class_names[:64]!r} "
                        f"nodes={chain_node_count} stopped={stopped} "
                        f"owner_all_match={int(owner_all_match)} "
                        f"owner_all_tagged={int(owner_all_tagged)} "
                        f"names_all_valid={int(names_all_valid)} "
                        f"classes_all_valid={int(classes_all_valid)} "
                        f"vtables_all_backed={int(vtables_all_backed)} "
                        f"next_chain_valid={int(next_all_valid)}"
                    )
                samples[category].append(sample)

    REPORT.extend(["", "CHILDPROPERTIES HEAD SUMMARY"])
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        REPORT.append(f"HEADS category={category} counts={dict(head_summary[category])}")
    REPORT.extend(["", "FULL FIELD CHAIN SUMMARY"])
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        REPORT.append(f"CHAINS category={category} counts={dict(chain_summary[category])}")
        REPORT.append(
            f"OWNER_TAG_HISTOGRAM category={category} "
            f"{dict(owner_tag_histograms[category])}"
        )
        REPORT.append(
            f"OWNER_NORMALIZED_STATUS category={category} "
            f"{dict(owner_status_histograms[category])}"
        )
        REPORT.append(
            f"FIELDCLASS_NAME_HISTOGRAM category={category} "
            f"{dict(class_name_counts[category].most_common(32))}"
        )
        REPORT.append(
            f"FIELD_FNAME_STATUS category={category} "
            f"{dict(field_name_status[category])}"
        )
        REPORT.append(
            f"FNAME_NUMBER_HISTOGRAM category={category} "
            f"{dict(name_number_histograms[category].most_common(16))}"
        )
        REPORT.append(
            f"FLAGS_HISTOGRAM category={category} "
            f"{dict(flags_histograms[category].most_common(24))}"
        )
        for sample in samples[category]:
            REPORT.append(sample)
        for anomaly in anomalies[category]:
            REPORT.append("ANOMALY " + anomaly)

    REPORT.extend([
        "",
        f"FILE_BACKED_CHILDPROPERTIES_HEADS={total_heads}",
        f"TOTAL_FIELD_NODES_VISITED={total_nodes}",
        f"DUPLICATE_HEADS={dict(duplicate_heads)}",
        f"FIELDCLASS_DESCRIPTORS_READ={len(descriptor_cache)}",
        f"FNAME_ENTRIES_DECODED={len(name_cache)}",
    ])
    report_valid = all_head_chains_valid and total_heads > 0
    return report_valid

def initialize_core():
    if not CORE.is_file() or CORE.stat().st_size != EXPECTED_CORE_BYTES:
        fail(f"Existing core missing or unexpected size: {CORE}")
    if not DATASET.is_file():
        fail(f"Existing committed registry gzip not found: {DATASET}")
    if DATASET.stat().st_size != EXPECTED_DATASET_BYTES:
        fail(f"Unexpected registry gzip size: {DATASET.stat().st_size}")
    dataset_sha = sha256_file(DATASET)
    if dataset_sha != EXPECTED_DATASET_SHA256:
        fail(f"Unexpected registry gzip SHA256: {dataset_sha}")

    objects, groups = cp14.reflection.load_dataset()
    REPORT.extend([
        f"Core={CORE}",
        f"CoreBytes={CORE.stat().st_size}",
        f"DatasetBytes={DATASET.stat().st_size}",
        f"DatasetSHA256={dataset_sha}",
        f"UCLASSSelected={len(groups['UCLASS'])}",
        f"USCRIPTSTRUCTSelected={len(groups['USCRIPTSTRUCT'])}",
        f"UFUNCTIONSelected={len(groups['UFUNCTION'])}",
    ])

    fd = os.open(CORE, os.O_RDONLY)
    try:
        data = mmap.mmap(fd, 0, access=mmap.ACCESS_READ)
    except Exception:
        os.close(fd)
        raise
    parsed = cp14.core_reader.parse_core_segments(data, CORE.stat().st_size)
    space = cp14.core_reader.CoreAddressSpace(data, parsed["segments"], CORE.stat().st_size)
    images = cp14.discovery.find_main_image_slide(data, parsed["segments"])
    if len(images) != 1:
        data.close()
        os.close(fd)
        fail(f"Expected exactly one embedded main image, found {len(images)}")
    _, image = images[0]
    runtime_array = cp14.PREFERRED_ARRAY_ADDRESS + image["slide"]
    if runtime_array != cp14.EXPECTED_RUNTIME_ARRAY:
        data.close()
        os.close(fd)
        fail(f"Unexpected runtime object array address: 0x{runtime_array:X}")

    array_raw, rr = cp14.read_exact(space, runtime_array, 0x20)
    if array_raw is None:
        data.close()
        os.close(fd)
        fail("UObject array header read failed: " + rr.status)
    array_header = struct.unpack("<QQIIII", array_raw)
    if array_header != cp14.EXPECTED_ARRAY_HEADER:
        data.close()
        os.close(fd)
        fail(f"UObject array header mismatch: {array_header!r}")
    chunk_raw, rr = cp14.read_exact(space, array_header[0], cp14.MAX_CHUNKS * 8)
    if chunk_raw is None:
        data.close()
        os.close(fd)
        fail("UObject chunk table read failed: " + rr.status)
    chunks = [
        struct.unpack_from("<Q", chunk_raw, index * 8)[0]
        for index in range(cp14.MAX_CHUNKS)
    ]
    for index, pointer in enumerate(chunks):
        if index < array_header[5]:
            if not pointer or cp14.pointer_status(space, pointer) != "FILE_BACKED":
                data.close()
                os.close(fd)
                fail(f"Active object chunk {index} invalid")
        elif pointer:
            data.close()
            os.close(fd)
            fail(f"Inactive object chunk {index} unexpectedly non-null")

    allocator_raw, rr = cp14.read_exact(space, cp14.NAME_ALLOCATOR, 0x20)
    if allocator_raw is None:
        data.close()
        os.close(fd)
        fail("FName allocator read failed: " + rr.status)
    current_block = struct.unpack_from("<I", allocator_raw, 8)[0]
    current_cursor = struct.unpack_from("<I", allocator_raw, 12)[0]
    if (current_block, current_cursor) != cp14.EXPECTED_NAME_STATE:
        data.close()
        os.close(fd)
        fail(f"FName allocator changed: block={current_block} cursor=0x{current_cursor:X}")
    blocks_raw, rr = cp14.read_exact(
        space, cp14.NAME_ALLOCATOR + cp14.NAME_BLOCKS_OFFSET,
        (current_block + 1) * 8
    )
    if blocks_raw is None:
        data.close()
        os.close(fd)
        fail("FName block table read failed: " + rr.status)
    blocks = [
        struct.unpack_from("<Q", blocks_raw, index * 8)[0]
        for index in range(current_block + 1)
    ]
    if any(cp14.pointer_status(space, pointer) != "FILE_BACKED" for pointer in blocks):
        data.close()
        os.close(fd)
        fail("At least one active FName block pointer is not file-backed")

    name_cache = {}
    for entry_id, expected_name in cp14.EXPECTED_NAME_CONTROLS.items():
        decoded = decode_name(space, entry_id, blocks, current_block, current_cursor, name_cache)
        if decoded["status"] != "OK" or decoded["name"] != expected_name:
            data.close()
            os.close(fd)
            fail(f"Known FName control mismatch: {entry_id} => {decoded!r}")

    REPORT.extend([
        f"MachCPUType=0x{parsed['header']['cpu']:X}",
        f"CoreSegmentCount={len(parsed['segments'])}",
        f"ComputedSlide=0x{image['slide']:X}",
        f"RuntimeArrayAddress=0x{runtime_array:X}",
        f"NameCurrentBlock={current_block}",
        f"NameCurrentCursor=0x{current_cursor:X}",
        f"InitializedNameBlocks={len(blocks)}",
        "KNOWN_FNAME_CONTROLS=2/2",
    ])
    return fd, data, space, objects, groups, chunks, blocks, current_block, current_cursor

def run():
    if OUTPUT.exists():
        fail(f"Refusing to overwrite existing report: {OUTPUT}")
    fd, data, space, objects, groups, chunks, blocks, current_block, current_cursor = initialize_core()
    try:
        cp14.REPORT = REPORT
        cp14.verify_registry_items(space, groups, chunks)
        REPORT.extend(["", "BASECHAIN REFERENCE FROM CP14 DIRECT COMPARISON"])
        REPORT.extend([
            "BaseChainLayoutValidated=YES_WITH_TWO_UCLASS_PARTIAL_CASES",
            "Evidence=CP14 matched 40632/40634 readable BaseChain arrays against independently followed SuperStruct chains.",
        ])
        full_chains_valid = scan_all_chains(
            space, objects, groups, blocks, current_block, current_cursor
        )
        child_status = "YES" if full_chains_valid else "NO"
        field_status = "YES" if full_chains_valid else "NO"
        REPORT.extend([
            "",
            "FINAL VALIDATION STATUS",
            "BaseChainLayoutValidated=YES_WITH_TWO_UCLASS_PARTIAL_CASES",
            f"ChildPropertiesOffsetValidated={child_status}",
            f"FFieldLayoutValidated={field_status}",
            "FPropertyLayoutValidated=NO",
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
            "PROBE_STATUS=COMPLETE",
            "FFIELD_CHAIN_STATUS=" + ("VALIDATED" if full_chains_valid else "PARTIAL"),
        ])
    finally:
        data.close()
        os.close(fd)

    report_text = "\n".join(REPORT) + "\n"
    OUTPUT.write_text(report_text, encoding="utf-8")
    print(report_text, end="")
    print(f"REPORT_PATH={OUTPUT}")
    print(f"REPORT_BYTES={OUTPUT.stat().st_size}")
    print(f"REPORT_SHA256={sha256_file(OUTPUT)}")

def self_test():
    owner = 0x12345000
    tagged_owner = owner | 1
    if owner_tag(tagged_owner) != 1:
        fail("Owner low-bit tag self-test failed")
    if normalize_owner(tagged_owner) != owner:
        fail("Owner masked-pointer self-test failed")
    if owner_tag(owner) != 0 or normalize_owner(owner) != owner:
        fail("Untagged owner self-test failed")
    print("OWNER_LOW_BIT_TAG_SELF_TEST=PASS")
    print("OWNER_POINTER_NORMALIZATION_SELF_TEST=PASS")
    cp14.self_test()
    print("CP15_SELF_TEST=PASS")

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
            "FFIELD_CHAIN_STATUS=FAILED",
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
            "ChildPropertiesOffsetValidated=NO",
            "FFieldLayoutValidated=NO",
            "FPropertyLayoutValidated=NO",
        ]) + "\n"
        try:
            if not OUTPUT.exists():
                OUTPUT.write_text(failed, encoding="utf-8")
        except Exception:
            pass
        print(failed, file=sys.stderr, end="")
        print(f"REPORT_PATH={OUTPUT}", file=sys.stderr)
        raise SystemExit(1)
