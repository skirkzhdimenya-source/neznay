#!/usr/bin/env python3
import gzip
import hashlib
import json
import mmap
import os
import struct
import sys
import time
import traceback
from collections import Counter, defaultdict
from pathlib import Path

import core_address_space_probe as core_reader
import guobjectarray_discovery_probe as discovery

CORE = Path.home() / "sp.multikey.core"
DATASET = Path("/tmp/SilverPalace_UObject_Registry_20261220.jsonl.gz")
OUTPUT = Path("/tmp/SilverPalace_UObject_Reflection_Relationship_Validation_20261220.txt")

EXPECTED_CORE_BYTES = 11_733_532_672
EXPECTED_DATASET_BYTES = 61_276_873
EXPECTED_DATASET_SHA256 = "ea5174a7343b93d6474b95ac1312194990d1e915b993d64722bdeab49d608672"
EXPECTED_RECORDS = 379_591
EXPECTED_OBJECTS = 375_561
PREFERRED_ARRAY_ADDRESS = 0x10D535EB8
EXPECTED_RUNTIME_ARRAY = 0x10DA05EB8
EXPECTED_ARRAY_HEADER = (0x78B3777B0, 0, 0x100000, 379_591, 16, 6)

CHUNK_SIZE = 65_536
ITEM_STRIDE = 0x18
MAX_CHUNKS = 16

UCLASS_TYPES = {
    "Class", "BlueprintGeneratedClass", "WidgetBlueprintGeneratedClass",
    "AnimBlueprintGeneratedClass", "ControlRigBlueprintGeneratedClass",
    "RigVMBlueprintGeneratedClass", "MVVMViewModelGeneratedClass",
    "MVVMInstancedViewModelGeneratedClass",
}
USCRIPTSTRUCT_TYPES = {"ScriptStruct", "UserDefinedStruct", "AnimBlueprintGeneratedStruct", "Struct"}
UFUNCTION_TYPES = {"Function", "DelegateFunction", "SparseDelegateFunction", "LuaFunction", "LinkerPlaceholderFunction"}

REPORT = [
    "SILVER PALACE REFLECTION RELATIONSHIP VALIDATION",
    "===============================================",
    "Validates cross-object semantics for candidate UStruct/UClass/UFunction pointer slots.",
    "No assumed UE version offsets are used as facts; candidate labels remain provisional pending checks.",
    "Existing core only; read-only mmap; no process attach, live read, game write, IDA write or new capture.",
]


def fail(message):
    raise RuntimeError(message)


def parse_pointer(value):
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.startswith("0x"):
        try:
            return int(value, 16)
        except ValueError:
            return 0
    return 0


def classify_source(class_type):
    if class_type in UCLASS_TYPES:
        return "UCLASS"
    if class_type in USCRIPTSTRUCT_TYPES:
        return "USCRIPTSTRUCT"
    if class_type in UFUNCTION_TYPES:
        return "UFUNCTION"
    return None


def read_exact(space, address, size):
    result = space.read(address, size)
    if result.status == "OK" and len(result.data) == size:
        return result.data, result
    return None, result


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_dataset():
    if not DATASET.is_file():
        fail(f"Dataset not found: {DATASET}")
    size = DATASET.stat().st_size
    if size != EXPECTED_DATASET_BYTES:
        fail(f"Dataset size mismatch: {size}")
    digest = sha256_file(DATASET)
    if digest != EXPECTED_DATASET_SHA256:
        fail(f"Dataset SHA256 mismatch: {digest}")

    objects = {}
    groups = defaultdict(list)
    null_rows = 0
    malformed = 0
    row_count = 0

    with gzip.open(DATASET, "rt", encoding="utf-8", newline="") as handle:
        for expected_index, line in enumerate(handle):
            if not line.endswith("\n"):
                fail(f"JSONL row {expected_index} lacks final newline")
            row = json.loads(line)
            if row.get("record_type") != "uobject_registry_entry":
                fail(f"Unexpected record type at row {expected_index}")
            if row.get("registry_index") != expected_index:
                fail(f"Registry index/order mismatch at row {expected_index}")
            row_count += 1
            if row.get("row_status") == "NULL_ITEM":
                null_rows += 1
                continue

            obj = row.get("object")
            cls = row.get("class")
            object_va = parse_pointer(row.get("object_va"))
            if not isinstance(obj, dict) or not isinstance(cls, dict) or not object_va:
                malformed += 1
                continue

            class_name = (cls.get("class_name") or {}).get("base_name")
            object_name = (obj.get("name") or {}).get("base_name")
            node = {
                "index": expected_index,
                "va": object_va,
                "name": object_name,
                "class_type": class_name,
                "class_va": parse_pointer(cls.get("class_va")),
                "outer_va": parse_pointer(row.get("outer_va")),
                "raw_header_hex": obj.get("raw_header_hex"),
                "row": row,
            }
            if object_va in objects:
                fail(f"Duplicate UObject VA: 0x{object_va:X}")
            objects[object_va] = node
            category = classify_source(class_name)
            if category:
                groups[category].append(node)

    if row_count != EXPECTED_RECORDS:
        fail(f"JSONL count mismatch: {row_count}")
    if len(objects) != EXPECTED_OBJECTS:
        fail(f"Object count mismatch: {len(objects)}")
    if null_rows != 4_030:
        fail(f"NULL item count changed: {null_rows}")
    if malformed:
        fail(f"Malformed non-null rows: {malformed}")
    for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
        if not groups.get(category):
            fail(f"Required group missing: {category}")

    REPORT.extend([
        f"DatasetBytes={size}",
        f"DatasetSHA256={digest}",
        f"JSONLRecords={row_count}",
        f"UniqueObjectAddresses={len(objects)}",
        f"NullItems={null_rows}",
        f"MalformedRows={malformed}",
        f"UCLASSSelected={len(groups['UCLASS'])}",
        f"USCRIPTSTRUCTSelected={len(groups['USCRIPTSTRUCT'])}",
        f"UFUNCTIONSelected={len(groups['UFUNCTION'])}",
    ])
    return objects, groups


def pointer_target(objects, address):
    if not address:
        return None
    return objects.get(address)


def graph_summary(nodes, parent_edges):
    node_set = {n["va"] for n in nodes}
    state = {}
    depths = {}
    cycles = 0
    cycle_examples = []
    max_depth = 0

    for start in node_set:
        if state.get(start) == 2:
            continue
        path = []
        position = {}
        current = start
        while current in node_set and state.get(current) != 2:
            if current in position:
                cycles += 1
                if len(cycle_examples) < 8:
                    cycle_examples.append(path[position[current]:] + [current])
                break
            position[current] = len(path)
            path.append(current)
            parent = parent_edges.get(current, 0)
            if not parent or parent not in node_set:
                break
            current = parent

        if current in depths:
            depth = depths[current]
        elif current and current in position:
            depth = 0
        else:
            depth = 0
        for address in reversed(path):
            depth += 1
            depths[address] = depth
            state[address] = 2
        if depth > max_depth:
            max_depth = depth

    roots = sum(1 for n in nodes if not parent_edges.get(n["va"]))
    resolved_edges = sum(1 for n in nodes if parent_edges.get(n["va"]) in node_set)
    return {
        "nodes": len(node_set),
        "resolved_edges": resolved_edges,
        "roots": roots,
        "cycle_starts": cycles,
        "max_depth": max_depth,
        "cycle_examples": cycle_examples,
    }


def run():
    started = time.perf_counter()
    if not CORE.is_file() or CORE.stat().st_size != EXPECTED_CORE_BYTES:
        fail(f"Existing core missing or unexpected size: {CORE}")
    if OUTPUT.exists():
        fail(f"Refusing to overwrite existing report: {OUTPUT}")

    objects, groups = load_dataset()
    fd = os.open(CORE, os.O_RDONLY)
    try:
        with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as data:
            parsed = core_reader.parse_core_segments(data, CORE.stat().st_size)
            space = core_reader.CoreAddressSpace(data, parsed["segments"], CORE.stat().st_size)
            images = discovery.find_main_image_slide(data, parsed["segments"])
            if len(images) != 1:
                fail(f"Expected one embedded main image, found {len(images)}")
            _, image = images[0]
            runtime_array = PREFERRED_ARRAY_ADDRESS + image["slide"]
            if runtime_array != EXPECTED_RUNTIME_ARRAY:
                fail(f"Runtime UObject array mismatch: 0x{runtime_array:X}")

            array_raw, rr = read_exact(space, runtime_array, 0x20)
            if array_raw is None:
                fail("UObject array header read failed: " + rr.status)
            array_header = struct.unpack("<QQIIII", array_raw)
            if array_header != EXPECTED_ARRAY_HEADER:
                fail(f"UObject array header changed: {array_header!r}")
            chunk_raw, rr = read_exact(space, array_header[0], MAX_CHUNKS * 8)
            if chunk_raw is None:
                fail("Chunk table read failed: " + rr.status)
            chunks = [struct.unpack_from("<Q", chunk_raw, i * 8)[0] for i in range(MAX_CHUNKS)]
            for i, pointer in enumerate(chunks):
                if i < array_header[5]:
                    if pointer == 0 or space.classify(pointer)[0] != "FILE_BACKED":
                        fail(f"Active chunk {i} is not file-backed")
                elif pointer != 0:
                    fail(f"Inactive chunk {i} is not NULL")

            verified = Counter()
            mismatch = Counter()
            tails = {}
            required_sizes = {
                "UCLASS": 0x118,
                "USCRIPTSTRUCT": 0x50,
                "UFUNCTION": 0x50,
            }
            all_nodes = groups["UCLASS"] + groups["USCRIPTSTRUCT"] + groups["UFUNCTION"]

            for node in all_nodes:
                category = classify_source(node["class_type"])
                size = required_sizes[category]
                raw, rr = read_exact(space, node["va"], size)
                if raw is None:
                    mismatch[category + "_READ_" + rr.status] += 1
                    continue
                if raw[:0x28].hex() != node["raw_header_hex"]:
                    mismatch[category + "_RAW_HEADER"] += 1
                    continue
                internal_index = struct.unpack_from("<i", raw, 0x0C)[0]
                if internal_index != node["index"]:
                    mismatch[category + "_INTERNAL_INDEX"] += 1
                    continue
                class_pointer = struct.unpack_from("<Q", raw, 0x10)[0]
                if not node["class_va"] or class_pointer != node["class_va"]:
                    mismatch[category + "_CLASS_POINTER"] += 1
                    continue
                chunk_index = node["index"] // CHUNK_SIZE
                local_index = node["index"] % CHUNK_SIZE
                if chunk_index >= len(chunks) or not chunks[chunk_index]:
                    mismatch[category + "_CHUNK_MISSING"] += 1
                    continue
                item_va = chunks[chunk_index] + local_index * ITEM_STRIDE
                item_raw, item_rr = read_exact(space, item_va, 8)
                if item_raw is None:
                    mismatch[category + "_ITEM_READ_" + item_rr.status] += 1
                    continue
                if struct.unpack("<Q", item_raw)[0] != node["va"]:
                    mismatch[category + "_ITEM_POINTER"] += 1
                    continue
                verified[category] += 1
                tails[node["va"]] = raw

            for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
                if verified[category] != len(groups[category]):
                    REPORT.append(
                        f"VERIFICATION_INCOMPLETE category={category} "
                        f"verified={verified[category]} selected={len(groups[category])}"
                    )
            REPORT.extend([
                "",
                "OBJECT AND REGISTRY VALIDATION",
                f"CoreBytes={CORE.stat().st_size}",
                f"MachFileType={parsed['header']['filetype']}",
                f"MachCPUType=0x{parsed['header']['cpu']:X}",
                f"SegmentCount={len(parsed['segments'])}",
                f"EmbeddedImageRuntimeHeader=0x{image['runtime_header']:X}",
                f"ComputedSlide=0x{image['slide']:X}",
                f"RuntimeArrayAddress=0x{runtime_array:X}",
                "ARRAY_HEADER=" + ",".join(f"0x{x:X}" for x in array_header),
            ])
            for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
                REPORT.append(
                    f"VERIFIED category={category} selected={len(groups[category])} "
                    f"verified={verified[category]}"
                )
            for key, value in sorted(mismatch.items()):
                REPORT.append(f"VALIDATION_MISMATCH {key}={value}")

            super_edges = {}
            super_counts = defaultdict(Counter)
            super_examples = defaultdict(list)
            for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
                for node in groups[category]:
                    raw = tails.get(node["va"])
                    if raw is None:
                        continue
                    pointer = struct.unpack_from("<Q", raw, 0x40)[0]
                    target = pointer_target(objects, pointer)
                    target_category = classify_source(target["class_type"]) if target else None
                    if not pointer:
                        status = "NULL"
                    elif target is None:
                        status = "NOT_IN_UOBJECT_REGISTRY"
                    elif target_category == category:
                        status = "SAME_CATEGORY_TARGET"
                        super_edges[node["va"]] = target["va"]
                    else:
                        status = "CROSS_CATEGORY_TARGET"
                    super_counts[category][status] += 1
                    if target and len(super_examples[category]) < 12:
                        super_examples[category].append(
                            (node, target, pointer)
                        )

            REPORT.extend(["", "SUPERSTRUCT_CANDIDATE_AT_PLUS_0x40"])
            graph_results = {}
            for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
                nodes = groups[category]
                edges = {n["va"]: super_edges[n["va"]] for n in nodes if n["va"] in super_edges}
                summary = graph_summary(nodes, edges)
                graph_results[category] = summary
                counts = super_counts[category]
                REPORT.append(
                    f"SUPER category={category} selected={len(nodes)} "
                    f"same_category_targets={counts['SAME_CATEGORY_TARGET']} "
                    f"null={counts['NULL']} not_in_registry={counts['NOT_IN_UOBJECT_REGISTRY']} "
                    f"cross_category={counts['CROSS_CATEGORY_TARGET']} "
                    f"graph_edges={summary['resolved_edges']} roots={summary['roots']} "
                    f"cycle_starts={summary['cycle_starts']} max_depth={summary['max_depth']}"
                )
                for node, target, pointer in super_examples[category]:
                    REPORT.append(
                        f"  SUPER_EDGE source={node['name']!r} source_index={node['index']} "
                        f"target={target['name']!r} target_index={target['index']} "
                        f"target_type={target['class_type']!r} value=0x{pointer:X}"
                    )
                for cycle in summary["cycle_examples"]:
                    REPORT.append(
                        "  SUPER_CYCLE=" + " -> ".join(f"0x{x:X}" for x in cycle)
                    )

            class_children = Counter()
            class_child_examples = []
            for node in groups["UCLASS"]:
                raw = tails.get(node["va"])
                if raw is None:
                    continue
                pointer = struct.unpack_from("<Q", raw, 0x48)[0]
                if not pointer:
                    class_children["NULL"] += 1
                    continue
                target = pointer_target(objects, pointer)
                if target is None:
                    class_children["NOT_IN_REGISTRY"] += 1
                    continue
                if classify_source(target["class_type"]) == "UFUNCTION":
                    if target["outer_va"] == node["va"]:
                        class_children["FUNCTION_CHILD_OUTER_MATCH"] += 1
                    else:
                        class_children["FUNCTION_CHILD_OUTER_MISMATCH"] += 1
                    if len(class_child_examples) < 16:
                        class_child_examples.append((node, target, pointer))
                else:
                    class_children["OTHER_REGISTRY_TARGET"] += 1

            REPORT.extend(["", "UCLASS_PLUS_0x48_CHILD_HEAD_CANDIDATE"])
            for key, value in sorted(class_children.items()):
                REPORT.append(f"CHILD_HEAD {key}={value}")
            for source, target, pointer in class_child_examples:
                REPORT.append(
                    f"  CHILD_HEAD_EDGE owner={source['name']!r} owner_index={source['index']} "
                    f"first_child={target['name']!r} child_index={target['index']} "
                    f"child_outer_match={int(target['outer_va'] == source['va'])} "
                    f"value=0x{pointer:X}"
                )

            function_next = Counter()
            next_examples = []
            for node in groups["UFUNCTION"]:
                raw = tails.get(node["va"])
                if raw is None:
                    continue
                pointer = struct.unpack_from("<Q", raw, 0x28)[0]
                if not pointer:
                    function_next["NULL"] += 1
                    continue
                target = pointer_target(objects, pointer)
                if target is None:
                    function_next["NOT_IN_REGISTRY"] += 1
                    continue
                if target["outer_va"] == node["outer_va"]:
                    function_next["SAME_OUTER"] += 1
                else:
                    function_next["DIFFERENT_OUTER"] += 1
                if len(next_examples) < 16:
                    next_examples.append((node, target, pointer))

            REPORT.extend(["", "UFUNCTION_PLUS_0x28_NEXT_CANDIDATE"])
            for key, value in sorted(function_next.items()):
                REPORT.append(f"FUNCTION_NEXT {key}={value}")
            for source, target, pointer in next_examples:
                REPORT.append(
                    f"  NEXT_EDGE source={source['name']!r} source_index={source['index']} "
                    f"target={target['name']!r} target_index={target['index']} "
                    f"same_outer={int(target['outer_va'] == source['outer_va'])} "
                    f"value=0x{pointer:X}"
                )

            within_counts = Counter()
            cdo_counts = Counter()
            within_examples = []
            cdo_examples = []
            for node in groups["UCLASS"]:
                raw = tails.get(node["va"])
                if raw is None:
                    continue
                within_pointer = struct.unpack_from("<Q", raw, 0xE0)[0]
                within = pointer_target(objects, within_pointer)
                if not within_pointer:
                    within_counts["NULL"] += 1
                elif within is None:
                    within_counts["NOT_IN_REGISTRY"] += 1
                else:
                    within_counts["REGISTRY_TARGET"] += 1
                    within_counts["TARGET_NAMED_Object"] += int(within["name"] == "Object")
                    if len(within_examples) < 8:
                        within_examples.append((node, within, within_pointer))

                cdo_pointer = struct.unpack_from("<Q", raw, 0x110)[0]
                cdo = pointer_target(objects, cdo_pointer)
                if not cdo_pointer:
                    cdo_counts["NULL"] += 1
                elif cdo is None:
                    cdo_counts["NOT_IN_REGISTRY"] += 1
                else:
                    cdo_class_match = cdo["class_va"] == node["va"]
                    cdo_outer_match = cdo["outer_va"] == node["va"]
                    cdo_name_prefix = (cdo["name"] or "").startswith("Default__")
                    cdo_counts["REGISTRY_TARGET"] += 1
                    cdo_counts["CLASSPRIVATE_MATCH"] += int(cdo_class_match)
                    cdo_counts["OUTER_MATCH"] += int(cdo_outer_match)
                    cdo_counts["DEFAULT_NAME_PREFIX"] += int(cdo_name_prefix)
                    if len(cdo_examples) < 8:
                        cdo_examples.append((node, cdo, cdo_pointer, cdo_class_match, cdo_outer_match, cdo_name_prefix))

            REPORT.extend(["", "UCLASS_PLUS_0xE0_CLASSWITHIN_CANDIDATE"])
            for key, value in sorted(within_counts.items()):
                REPORT.append(f"CLASSWITHIN {key}={value}")
            for source, target, pointer in within_examples:
                REPORT.append(
                    f"  WITHIN_EDGE class={source['name']!r} target={target['name']!r} "
                    f"target_type={target['class_type']!r} value=0x{pointer:X}"
                )

            REPORT.extend(["", "UCLASS_PLUS_0x110_CLASS_DEFAULT_OBJECT_CANDIDATE"])
            for key, value in sorted(cdo_counts.items()):
                REPORT.append(f"CDO {key}={value}")
            for source, target, pointer, class_match, outer_match, prefix in cdo_examples:
                REPORT.append(
                    f"  CDO_EDGE class={source['name']!r} object={target['name']!r} "
                    f"class_private_match={int(class_match)} outer_match={int(outer_match)} "
                    f"default_name_prefix={int(prefix)} value=0x{pointer:X}"
                )

            field_slot = Counter()
            field_vtables = defaultdict(Counter)
            field_examples = defaultdict(list)
            for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
                for node in groups[category]:
                    raw = tails.get(node["va"])
                    if raw is None:
                        continue
                    pointer = struct.unpack_from("<Q", raw, 0x30)[0]
                    if not pointer:
                        field_slot[category + "_NULL"] += 1
                        continue
                    status = space.classify(pointer)[0]
                    field_slot[category + "_" + status] += 1
                    if status != "FILE_BACKED":
                        continue
                    field_raw, field_rr = read_exact(space, pointer, 0x20)
                    if field_raw is None:
                        field_slot[category + "_TARGET_READ_" + field_rr.status] += 1
                        continue
                    first_qword = struct.unpack_from("<Q", field_raw, 0)[0]
                    first_status = space.classify(first_qword)[0] if first_qword else "NULL"
                    field_vtables[category][(first_qword, first_status)] += 1
                    if len(field_examples[category]) < 8:
                        field_examples[category].append((node, pointer, first_qword, first_status))

            REPORT.extend(["", "PLUS_0x30_NON_UOBJECT_TARGET_RAW_SIGNATURES"])
            for category in ("UCLASS", "USCRIPTSTRUCT", "UFUNCTION"):
                for key, value in sorted(field_slot.items()):
                    if key.startswith(category + "_"):
                        REPORT.append(f"FIELD_SLOT {key}={value}")
                for (first_qword, first_status), value in field_vtables[category].most_common(10):
                    REPORT.append(
                        f"FIELD_TARGET_FIRST_QWORD category={category} count={value} "
                        f"value=0x{first_qword:X} status={first_status}"
                    )
                for node, pointer, first_qword, first_status in field_examples[category]:
                    REPORT.append(
                        f"  FIELD_TARGET source={node['name']!r} source_type={category} "
                        f"target=0x{pointer:X} first_qword=0x{first_qword:X} "
                        f"first_qword_status={first_status}"
                    )

            REPORT.extend([
                "",
                "READ STATISTICS",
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
                f"ElapsedSeconds={time.perf_counter() - started:.3f}",
            ])
    finally:
        os.close(fd)

    OUTPUT.write_text("\n".join(REPORT) + "\n", encoding="utf-8")
    print("\n".join(REPORT))
    print(f"REPORT_PATH={OUTPUT}")
    print(f"REPORT_BYTES={OUTPUT.stat().st_size}")


def self_test():
    if classify_source("Class") != "UCLASS":
        fail("UCLASS category self-test")
    if classify_source("WidgetBlueprintGeneratedClass") != "UCLASS":
        fail("Generated class category self-test")
    if classify_source("ScriptStruct") != "USCRIPTSTRUCT":
        fail("USCRIPTSTRUCT category self-test")
    if classify_source("Function") != "UFUNCTION":
        fail("UFUNCTION category self-test")
    if classify_source("StaticMesh") is not None:
        fail("Ordinary object exclusion self-test")
    suffix_only_names = (
        "LuaOverridesClass", "MVVMViewClass", "LinkerPlaceholderClass",
        "AsyncActionLoadPrimaryAssetClass", "SoundClass", "SoundNodeSoundClass",
        "AtomSoundClass", "SkyBlueprintBaseClass", "BlackboardKeyType_Class",
        "BTDecorator_IsBBEntryOfClass", "EnvQueryGenerator_ActorsOfClass",
        "MVVMViewModelBlueprintGeneratedClass", "RigVMMemoryStorageGeneratorClass",
        "TargetingFilterTask_ActorClass",
    )
    for name in suffix_only_names:
        if classify_source(name) is not None:
            fail(f"Suffix-only false-positive class exclusion: {name}")
    if parse_pointer(0x78CE62810) != 0x78CE62810:
        fail("Integer pointer normalization")
    if parse_pointer("0x78CE62810") != 0x78CE62810:
        fail("Hex pointer normalization")
    nodes = [{"va": 1}, {"va": 2}, {"va": 3}]
    chain = graph_summary(nodes, {2: 1, 3: 2})
    if chain["resolved_edges"] != 2 or chain["roots"] != 1 or chain["cycle_starts"] != 0:
        fail(f"Root-chain graph test: {chain!r}")
    cycle = graph_summary(nodes, {1: 2, 2: 1})
    if cycle["cycle_starts"] != 1:
        fail(f"Cycle graph test: {cycle!r}")
    print("SELF_TEST=PASS")
    print("POINTER_NORMALIZATION=PASS")
    print("USTRUCT_CATEGORY_CLASSIFICATION=PASS")
    print("UCLASS_SUFFIX_FALSE_POSITIVE_EXCLUSION=PASS")
    print("SUPERSTRUCT_ROOT_CHAIN_GRAPH=PASS")
    print("SUPERSTRUCT_CYCLE_DETECTION=PASS")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        self_test()
    else:
        try:
            run()
        except Exception as exc:
            print(f"PROBE_STATUS=FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
            print(traceback.format_exc(), file=sys.stderr)
            raise SystemExit(1)
