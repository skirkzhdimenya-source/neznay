#!/usr/bin/env python3
import collections
import os
import struct
import sys
import time
import traceback
from pathlib import Path

import ffield_property_inheritance_link_validation_probe as cp20

cp19 = cp20.cp19
cp15 = cp20.cp15
cp14 = cp20.cp14
cp18 = cp20.cp18

RUN_TAG = os.environ.get("SP_REPORT_TAG") or time.strftime("%Y%m%d_%H%M%S", time.gmtime())
OUTPUT = Path(f"/tmp/SilverPalace_FProperty_Link_Order_Owner_Heads_{RUN_TAG}.txt")
LINK_SLOTS = (0x48, 0x50, 0x58, 0x60)
OWNER_SCAN_START = 0x60
OWNER_SCAN_END = 0x180
MAX_EXAMPLES = 12
MAX_CHAIN_DEPTH = 100000

REPORT = [
    "SILVER PALACE FPROPERTY LINK ORDER / OWNER HEAD DISCOVERY — CP21",
    "===============================================================",
    "Audits ChildProperties ordering, four candidate link relations, raw +0x38 bit correlation,",
    "and owner-object qword references to known FFields.",
    "Owner-object qword hits are candidates only; allocation extents are not independently validated, so the scan may include adjacent bytes.",
    "Reuses the existing core and committed UObject registry; read-only only.",
    "No Unreal member names or CPF bit meanings are promoted by this probe.",
]


def fail(message):
    raise RuntimeError(message)


def build_flattened_sequence(owner, lineage, sequences):
    flat = []
    for ancestor in lineage:
        flat.extend(sequences.get(ancestor, ()))
    return flat, {address: index for index, address in enumerate(flat)}


def walk_link(head, offset, fields, max_depth=MAX_CHAIN_DEPTH):
    key = f"ptr_{offset:02X}"
    current = head
    seen = set()
    length = 0
    while length < max_depth:
        if current in seen:
            return length, "CYCLE", current
        record = fields.get(current)
        if record is None:
            return length, "NOT_IN_CHILDPROPERTY_SET", current
        seen.add(current)
        length += 1
        target = record["ext"][key]
        if target == 0:
            return length, "NULL_TERMINATED", 0
        if target not in fields:
            return length, "TARGET_NOT_IN_CHILDPROPERTY_SET", target
        current = target
    return length, "DEPTH_LIMIT", current


def build_owner_sequences(fields):
    by_owner = collections.defaultdict(set)
    heads = collections.defaultdict(set)
    for address, record in fields.items():
        by_owner[record["owner"]].add(address)
        heads[record["owner"]].add(record["head"])

    sequences = {}
    diagnostics = collections.Counter()
    for owner, addresses in by_owner.items():
        if len(heads[owner]) != 1:
            diagnostics["MULTIPLE_CHILDPROPERTY_HEADS"] += 1
            continue
        current = next(iter(heads[owner]))
        sequence = []
        seen = set()
        while current in addresses and current not in seen:
            seen.add(current)
            sequence.append(current)
            field = fields[current]["field"]
            if field["next_status"] == "NULL":
                break
            if field["next_status"] != "FILE_BACKED" or field["next"] is None:
                diagnostics["NEXT_NOT_FILE_BACKED"] += 1
                break
            current = field["next"]
        if current in seen and sequence and fields[sequence[-1]]["field"]["next_status"] != "NULL":
            diagnostics["CHILDPROPERTY_NEXT_CYCLE"] += 1
        if set(sequence) != addresses:
            diagnostics["OWNER_SEQUENCE_NODE_MISMATCH"] += 1
            diagnostics["OWNER_SEQUENCE_UNREACHED_FIELDS"] += len(addresses - set(sequence))
        sequences[owner] = sequence
    return sequences, diagnostics


def new_source_class_counters():
    return collections.defaultdict(
        lambda: collections.defaultdict(collections.Counter)
    )


def audit_link_order(objects, fields, owner_sequences, lineage_cache):
    REPORT.extend(["", "PER-SLOT LINK TYPE / ORDER / RAW FLAG BIT AUDIT"])
    owner_flat_cache = {}
    for owner in owner_sequences:
        lineage, status = lineage_cache[owner]
        flat, rank = build_flattened_sequence(owner, lineage, owner_sequences)
        owner_flat_cache[owner] = (lineage, status, flat, rank)

    source_classes = new_source_class_counters()
    target_classes = collections.defaultdict(collections.Counter)
    transitions = collections.defaultdict(collections.Counter)
    link_counts = collections.defaultdict(collections.Counter)
    same_owner_delta = collections.defaultdict(collections.Counter)
    rank_relations = collections.defaultdict(collections.Counter)
    order_counts = collections.defaultdict(collections.Counter)
    graph_edges = collections.defaultdict(dict)
    bit_stats = {
        offset: {
            "linked_total": 0,
            "null_total": 0,
            "linked_bits": [0] * 64,
            "null_bits": [0] * 64,
        }
        for offset in LINK_SLOTS
    }
    per_owner_targets = collections.defaultdict(list)

    for owner, sequence in owner_sequences.items():
        lineage, lineage_status, flat, rank = owner_flat_cache[owner]
        for local_index, address in enumerate(sequence):
            record = fields[address]
            source_field = record["field"]
            source_class = source_field["class_name"]
            flags = record["ext"]["flags_38"]
            if flags is None:
                flags = 0
            for offset in LINK_SLOTS:
                slot = link_counts[offset]
                key = f"ptr_{offset:02X}"
                target_address = record["ext"][key]
                source_classes[offset][source_class]["TOTAL"] += 1
                bit_row = bit_stats[offset]
                if target_address == 0:
                    slot["NULL"] += 1
                    source_classes[offset][source_class]["NULL"] += 1
                    bit_row["null_total"] += 1
                    for bit in range(64):
                        bit_row["null_bits"][bit] += (flags >> bit) & 1
                    continue

                slot["NON_NULL"] += 1
                source_classes[offset][source_class]["NON_NULL"] += 1
                bit_row["linked_total"] += 1
                for bit in range(64):
                    bit_row["linked_bits"][bit] += (flags >> bit) & 1

                target = fields.get(target_address)
                if target is None:
                    slot["TARGET_NOT_IN_CHILDPROPERTY_SET"] += 1
                    continue

                graph_edges[offset][address] = target_address
                target_field = target["field"]
                target_class = target_field["class_name"]
                target_owner = target["owner"]
                target_classes[offset][target_class] += 1
                transitions[offset][(source_class, target_class)] += 1

                if target_owner == owner:
                    relation = "SAME_OWNER"
                    slot[relation] += 1
                    same_index = rank.get(target_address)
                    if same_index is None:
                        rank_relations[offset]["SAME_OWNER_TARGET_MISSING_FROM_FLAT"] += 1
                    else:
                        delta = same_index - local_index
                        same_owner_delta[offset][delta] += 1
                elif target_owner in lineage[1:]:
                    relation = "TARGET_OWNER_ANCESTOR"
                    distance = lineage.index(target_owner)
                    slot[relation] += 1
                    slot[f"ANCESTOR_DISTANCE_{distance}"] += 1
                else:
                    relation = "OTHER_OWNER"
                    slot[relation] += 1

                target_rank = rank.get(target_address)
                if target_rank is None:
                    rank_relations[offset]["TARGET_NOT_IN_OWNER_ANCESTRY_FLAT"] += 1
                elif target_rank > local_index:
                    rank_relations[offset]["TARGET_AFTER_SOURCE"] += 1
                elif target_rank < local_index:
                    rank_relations[offset]["TARGET_BEFORE_SOURCE"] += 1
                else:
                    rank_relations[offset]["TARGET_SAME_RANK"] += 1

                per_owner_targets[(owner, offset)].append((local_index, target_rank))

    for offset in LINK_SLOTS:
        slot = link_counts[offset]
        cycles, cycle_examples = cp19.count_cycles(graph_edges[offset])
        REPORT.append(
            f"LINK_ORDER_SLOT offset=+0x{offset:X} counts={dict(slot)!r} "
            f"graph_nodes={len(graph_edges[offset])} cycles={cycles}"
        )
        REPORT.append(f"LINK_ORDER_RANK_RELATIONS offset=+0x{offset:X} counts={dict(rank_relations[offset])!r}")
        if same_owner_delta[offset]:
            REPORT.append(
                f"LINK_ORDER_SAME_OWNER_INDEX_DELTA offset=+0x{offset:X} "
                f"counts={dict(same_owner_delta[offset].most_common(24))!r}"
            )
        class_rows = []
        for source_class, counts in source_classes[offset].items():
            if counts["NON_NULL"]:
                class_rows.append((counts["NON_NULL"], source_class, dict(counts)))
        class_rows.sort(reverse=True)
        for count, source_class, counts in class_rows[:32]:
            REPORT.append(
                f"LINK_SOURCE_CLASS offset=+0x{offset:X} class={source_class!r} "
                f"counts={counts!r}"
            )
        REPORT.append(
            f"LINK_TARGET_CLASS_TOP offset=+0x{offset:X} "
            f"counts={target_classes[offset].most_common(24)!r}"
        )
        REPORT.append(
            f"LINK_TYPE_TRANSITIONS_TOP offset=+0x{offset:X} "
            f"counts={[(key, value) for key, value in transitions[offset].most_common(24)]!r}"
        )
        ordered_owner_count = 0
        monotonic_owner_count = 0
        inversions = 0
        repeats = 0
        for (owner, slot_offset), pairs in per_owner_targets.items():
            if slot_offset != offset or len(pairs) < 2:
                continue
            ordered_owner_count += 1
            ranks = [target_rank for _source_index, target_rank in pairs if target_rank is not None]
            if len(ranks) == len(pairs) and all(a <= b for a, b in zip(ranks, ranks[1:])):
                monotonic_owner_count += 1
            for a, b in zip(ranks, ranks[1:]):
                if b < a:
                    inversions += 1
                elif b == a:
                    repeats += 1
        REPORT.append(
            f"LINK_ORDER_PER_OWNER offset=+0x{offset:X} owners_with_2plus_edges={ordered_owner_count} "
            f"monotonic_non_decreasing={monotonic_owner_count} inversions={inversions} repeated_targets={repeats}"
        )
        for cycle in cycle_examples:
            REPORT.append(f"LINK_ORDER_CYCLE offset=+0x{offset:X} path={[hex(x) for x in cycle]!r}")

        bit_row = bit_stats[offset]
        correlations = []
        for bit in range(64):
            linked_n = bit_row["linked_total"]
            null_n = bit_row["null_total"]
            if linked_n < 100 or null_n < 100:
                continue
            linked_rate = bit_row["linked_bits"][bit] / linked_n
            null_rate = bit_row["null_bits"][bit] / null_n
            diff = linked_rate - null_rate
            correlations.append((abs(diff), bit, linked_rate, null_rate, diff))
        correlations.sort(reverse=True)
        REPORT.append(
            f"RAW_FLAGS_38_BIT_CORRELATION offset=+0x{offset:X} "
            f"linked={bit_row['linked_total']} null={bit_row['null_total']} "
            f"top={[{'bit':b,'linked_rate':round(l,5),'null_rate':round(n,5),'delta':round(d,5)} for _,b,l,n,d in correlations[:16]]!r}"
        )

    REPORT.extend(["", "OWNER OBJECT POINTERS TO KNOWN CHILDPROPERTY FFIELDS"])
    owner_class_meta = {}
    scan_status = collections.Counter()
    pointer_counts = collections.Counter()
    pointer_examples = collections.defaultdict(list)
    chain_cache = {}
    for owner, sequence in owner_sequences.items():
        meta = owner_class_meta.get(owner)
        if meta is None:
            meta = cp18.object_meta(owner, objects)
            owner_class_meta[owner] = meta
        owner_class = meta["class_type"] if meta else "UNKNOWN"
        raw, result = cp14.read_exact(
            owner_sequences_space,
            owner + OWNER_SCAN_START,
            OWNER_SCAN_END - OWNER_SCAN_START
        )
        if raw is None:
            scan_status["READ_" + result.status] += 1
            continue
        scan_status["READ_OK"] += 1
        lineage, lineage_status = lineage_cache[owner]
        for offset in range(OWNER_SCAN_START, OWNER_SCAN_END, 8):
            target_address = struct.unpack_from("<Q", raw, offset - OWNER_SCAN_START)[0]
            target = fields.get(target_address)
            if target is None:
                continue
            pointer_counts[(owner_class, offset)] += 1
            target_owner = target["owner"]
            if target_owner == owner:
                relation = "SAME_OWNER"
            elif target_owner in lineage[1:]:
                relation = "TARGET_OWNER_ANCESTOR"
            else:
                relation = "OTHER_OWNER"
            key = (owner_class, offset, target_address)
            if len(pointer_examples[(owner_class, offset)]) < MAX_EXAMPLES:
                samples = {}
                for link_offset in LINK_SLOTS:
                    cache_key = (link_offset, target_address)
                    if cache_key not in chain_cache:
                        chain_cache[cache_key] = walk_link(target_address, link_offset, fields)
                    samples[f"+0x{link_offset:X}"] = chain_cache[cache_key]
                pointer_examples[(owner_class, offset)].append(
                    f"OWNER_FFIELD_POINTER_SAMPLE owner=0x{owner:X} owner_name={meta['name'] if meta else None!r} "
                    f"object_class={owner_class!r} owner_offset=+0x{offset:X} "
                    f"target=0x{target_address:X} target_name={target['field']['name']!r} "
                    f"target_class={target['field']['class_name']!r} target_owner=0x{target_owner:X} "
                    f"owner_relation={relation} link_walks={samples!r}"
                )

    for (owner_class, offset), count in sorted(pointer_counts.items(), key=lambda item:(item[0][0],item[0][1])):
        REPORT.append(
            f"OWNER_FFIELD_POINTER_SLOT owner_class={owner_class!r} offset=+0x{offset:X} "
            f"pointer_matches={count}"
        )
        REPORT.extend(pointer_examples[(owner_class, offset)])
    REPORT.append(f"OWNER_POINTER_SCAN_STATUS={dict(scan_status)!r}")
    REPORT.append(
        f"OWNER_POINTER_SCAN_RANGE=+0x{OWNER_SCAN_START:X}..+0x{OWNER_SCAN_END - 8:X} "
        f"qword_stride=8 owners={len(owner_sequences)}"
    )
    REPORT.append(
        "OWNER_POINTER_SCAN_CAVEAT=Exact FField address matches are candidate references only; "
        "object allocation extents are not independently validated and the range may include adjacent bytes."
    )


def run():
    global owner_sequences_space
    if OUTPUT.exists():
        fail(f"Refusing to overwrite existing report: {OUTPUT}")
    cp15.REPORT = REPORT
    cp14.REPORT = REPORT
    cp18.REPORT = REPORT
    cp19.REPORT = REPORT
    cp20.REPORT = REPORT
    fd, data, space, objects, groups, chunks, blocks, current_block, current_cursor = cp15.initialize_core()
    owner_sequences_space = space
    try:
        cp14.verify_registry_items(space, groups, chunks)
        REPORT.extend(["", "SOURCE OBJECT / FUObjectItem VERIFICATION"])
        fields, name_cache, descriptor_cache = cp19.collect_fields(
            space, objects, groups, blocks, current_block, current_cursor
        )
        owner_sequences, sequence_diagnostics = build_owner_sequences(fields)
        REPORT.extend([
            "",
            "CHILDPROPERTIES ORDER RECONSTRUCTION",
            f"OWNERS_WITH_FIELDS={len(owner_sequences)}",
            f"FIELD_SEQUENCE_NODES={sum(len(x) for x in owner_sequences.values())}",
            f"SEQUENCE_DIAGNOSTICS={dict(sequence_diagnostics)!r}",
        ])
        lineage_cache = {}
        for owner in owner_sequences:
            lineage_cache[owner] = cp20.owner_lineage(space, owner, objects, lineage_cache)
        lineage_status_counts = collections.Counter(status for _line, status in lineage_cache.values())
        REPORT.append(f"OWNER_LINEAGE_STATUS={dict(lineage_status_counts)!r}")
        audit_link_order(objects, fields, owner_sequences, lineage_cache)
        REPORT.extend([
            "",
            "FINAL COUNTS",
            f"REGISTRY_OBJECTS={len(objects)}",
            f"UNIQUE_FFIELD_NODES_READ={len(fields)}",
            f"OWNER_SEQUENCES={len(owner_sequences)}",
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
            "CP21_LINK_SEMANTICS_CANDIDATES_ONLY=YES",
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
    class_counts = new_source_class_counters()
    class_counts[0x48]["ObjectProperty"]["TOTAL"] += 1
    class_counts[0x48]["ObjectProperty"]["NON_NULL"] += 1
    if class_counts[0x48]["ObjectProperty"]["TOTAL"] != 1:
        fail("CP21 nested source-class counter self-test failed")
    REPORT.append("CP21_NESTED_SOURCE_CLASS_COUNTER_SELF_TEST=PASS")
    print("CP21_NESTED_SOURCE_CLASS_COUNTER_SELF_TEST=PASS")
    seqs = {0x10: [0xA, 0xB], 0x20: [0xC], 0x30: [0xD, 0xE]}
    flat, rank = build_flattened_sequence(0x10, [0x10, 0x20, 0x30], seqs)
    if flat != [0xA, 0xB, 0xC, 0xD, 0xE] or rank[0xD] != 3:
        fail("CP21 flattened owner sequence self-test failed")
    nodes = {
        0xA: {"ext": {"ptr_48": 0xB}},
        0xB: {"ext": {"ptr_48": 0}},
    }
    length, status, terminal = walk_link(0xA, 0x48, nodes)
    if (length, status, terminal) != (2, "NULL_TERMINATED", 0):
        fail("CP21 null-terminated link walk self-test failed")
    cycle_nodes = {
        0xA: {"ext": {"ptr_48": 0xB}},
        0xB: {"ext": {"ptr_48": 0xA}},
    }
    length, status, terminal = walk_link(0xA, 0x48, cycle_nodes)
    if (length, status, terminal) != (2, "CYCLE", 0xA):
        fail("CP21 cycle link walk self-test failed")
    REPORT.append("CP21_FLATTENED_OWNER_SEQUENCE_SELF_TEST=PASS")
    REPORT.append("CP21_NULL_TERMINATED_LINK_WALK_SELF_TEST=PASS")
    REPORT.append("CP21_CYCLE_LINK_WALK_SELF_TEST=PASS")
    print("CP21_FLATTENED_OWNER_SEQUENCE_SELF_TEST=PASS")
    print("CP21_NULL_TERMINATED_LINK_WALK_SELF_TEST=PASS")
    print("CP21_CYCLE_LINK_WALK_SELF_TEST=PASS")
    cp20.self_test()
    print("CP21_SELF_TEST=PASS")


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
