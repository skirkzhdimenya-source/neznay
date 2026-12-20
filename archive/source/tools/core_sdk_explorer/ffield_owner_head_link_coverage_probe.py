#!/usr/bin/env python3
import collections
import os
import struct
import sys
import time
import traceback
from pathlib import Path

import ffield_property_link_order_and_owner_heads_probe as cp21

cp20 = cp21.cp20
cp19 = cp21.cp19
cp18 = cp21.cp18
cp15 = cp21.cp15
cp14 = cp21.cp14

LINK_SLOTS = (0x48, 0x50, 0x58, 0x60)
OWNER_HEAD_OFFSETS = (0x50, 0x68, 0x70, 0x78, 0x80, 0x88, 0x90)
SCAN_START = 0x50
SCAN_SIZE = 0x48
MAX_CHAIN_DEPTH = 100000
MAX_SAMPLES = 4
RUN_TAG = os.environ.get("SP_REPORT_TAG") or time.strftime("%Y%m%d_%H%M%S", time.gmtime())
OUTPUT = Path(f"/tmp/SilverPalace_Owner_Head_Link_Coverage_{RUN_TAG}.txt")
REPORT = [
    "SILVER PALACE OWNER-HEAD / FPROPERTY-LINK COVERAGE — CP22",
    "=========================================================",
    "Cross-validates exact owner qword pointers against the four candidate FProperty link slots.",
    "Owner offsets and per-field link offsets remain unnamed candidates; no structure member is promoted.",
    "Uses the existing 1.0.0.31 core and registry; offline, read-only.",
    "Owner allocation extents are not independently validated; qword hits remain candidate references.",
    "",
]


def fail(message):
    raise RuntimeError(message)


def owner_relation(owner, target_owner, lineage):
    if target_owner == owner:
        return "SAME_OWNER"
    if target_owner in lineage[1:]:
        return "ANCESTOR"
    return "OTHER_OWNER"


def walk_chain(head, link_offset, fields, max_depth=MAX_CHAIN_DEPTH):
    key = f"ptr_{link_offset:02X}"
    current = head
    seen = set()
    nodes = []
    while len(nodes) < max_depth:
        if current in seen:
            return nodes, "CYCLE", current
        record = fields.get(current)
        if record is None:
            return nodes, "NOT_IN_CHILDPROPERTY_SET", current
        seen.add(current)
        nodes.append(current)
        target = record["ext"][key]
        if target == 0:
            return nodes, "NULL_TERMINATED", 0
        if target not in fields:
            return nodes, "TARGET_NOT_IN_CHILDPROPERTY_SET", target
        current = target
    return nodes, "DEPTH_LIMIT", current


def build_expected_sets(flat, owner_sequence, fields, link_offset):
    key = f"ptr_{link_offset:02X}"
    local_sources = set()
    local_targets = set()
    scope_sources = set()
    scope_targets = set()
    for address in owner_sequence:
        target = fields[address]["ext"][key]
        if target:
            local_sources.add(address)
            local_targets.add(target)
    for address in flat:
        target = fields[address]["ext"][key]
        if target:
            scope_sources.add(address)
            scope_targets.add(target)
    return {
        "local_sources": local_sources,
        "local_nodes": local_sources | local_targets,
        "scope_sources": scope_sources,
        "scope_nodes": scope_sources | scope_targets,
    }


def audit_owner_heads(space, objects, fields, owner_sequences, lineage_cache):
    REPORT.extend(["", "OWNER POINTER CANDIDATE STATUS"])
    pointer_status = collections.defaultdict(collections.Counter)
    scan_status = collections.Counter()
    pair_stats = collections.defaultdict(collections.Counter)
    pair_samples = collections.defaultdict(list)
    chain_cache = {}
    owner_meta_cache = {}

    for owner, owner_sequence in owner_sequences.items():
        meta = owner_meta_cache.get(owner)
        if meta is None:
            meta = cp18.object_meta(owner, objects)
            owner_meta_cache[owner] = meta
        owner_class = meta["class_type"] if meta else "UNKNOWN"
        lineage, lineage_status = lineage_cache[owner]
        flat, rank = cp21.build_flattened_sequence(owner, lineage, owner_sequences)
        scope = set(flat)
        expected = {
            offset: build_expected_sets(flat, owner_sequence, fields, offset)
            for offset in LINK_SLOTS
        }

        raw, result = cp14.read_exact(space, owner + SCAN_START, SCAN_SIZE)
        if raw is None:
            scan_status["READ_" + result.status] += 1
            continue
        scan_status["READ_OK"] += 1

        for head_offset in OWNER_HEAD_OFFSETS:
            head = struct.unpack_from("<Q", raw, head_offset - SCAN_START)[0]
            status_row = pointer_status[(owner_class, head_offset)]
            if head == 0:
                status_row["ZERO"] += 1
                continue
            head_record = fields.get(head)
            if head_record is None:
                status_row["NONZERO_NOT_IN_CHILDPROPERTY_SET"] += 1
                continue

            head_owner = head_record["owner"]
            head_relation = owner_relation(owner, head_owner, lineage)
            status_row["FIELD_" + head_relation] += 1
            for link_offset in LINK_SLOTS:
                pair = pair_stats[(owner_class, head_offset, link_offset)]
                key = (head, link_offset)
                if key not in chain_cache:
                    chain_cache[key] = walk_chain(head, link_offset, fields)
                chain_nodes, chain_status, terminal = chain_cache[key]
                chain_set = set(chain_nodes)
                owner_nodes = {
                    address for address in chain_set
                    if fields[address]["owner"] == owner
                }
                scope_nodes = {
                    address for address in chain_set
                    if fields[address]["owner"] in lineage
                }
                foreign_nodes = chain_set - scope_nodes
                ranks = [rank.get(address) for address in chain_nodes]
                rank_pairs = [
                    (a, b) for a, b in zip(ranks, ranks[1:])
                    if a is not None and b is not None
                ]
                inversions = sum(1 for a, b in rank_pairs if b <= a)
                expected_row = expected[link_offset]
                local_sources = expected_row["local_sources"]
                local_nodes_expected = {
                    address for address in expected_row["local_nodes"]
                    if fields.get(address) is not None and fields[address]["owner"] == owner
                }
                scope_sources = expected_row["scope_sources"]
                scope_nodes_expected = expected_row["scope_nodes"]

                local_covered = len(chain_set & local_sources)
                scope_covered = len(chain_set & scope_sources)
                local_exact = bool(local_sources) and local_covered == len(local_sources)
                scope_exact = bool(scope_sources) and scope_covered == len(scope_sources)
                local_nodes_exact = bool(local_nodes_expected) and owner_nodes == local_nodes_expected
                scope_nodes_exact = bool(scope_nodes_expected) and chain_set == scope_nodes_expected

                pair["HEADS"] += 1
                pair["HEAD_SAME_OWNER"] += head_relation == "SAME_OWNER"
                pair["HEAD_ANCESTOR"] += head_relation == "ANCESTOR"
                pair["HEAD_OTHER_OWNER"] += head_relation == "OTHER_OWNER"
                pair["CHAIN_NODES"] += len(chain_nodes)
                pair["CHAIN_NODES_IN_OWNER"] += len(owner_nodes)
                pair["CHAIN_NODES_IN_SCOPE"] += len(scope_nodes)
                pair["CHAIN_NODES_OUTSIDE_SCOPE"] += len(foreign_nodes)
                pair["CHAIN_RANK_INVERSIONS"] += inversions
                pair["LOCAL_SOURCES_EXPECTED"] += len(local_sources)
                pair["LOCAL_SOURCES_COVERED"] += local_covered
                pair["SCOPE_SOURCES_EXPECTED"] += len(scope_sources)
                pair["SCOPE_SOURCES_COVERED"] += scope_covered
                pair["LOCAL_SOURCE_COMPLETE_OWNERS"] += local_exact
                pair["SCOPE_SOURCE_COMPLETE_OWNERS"] += scope_exact
                pair["LOCAL_NODE_SET_EXACT_OWNERS"] += local_nodes_exact
                pair["SCOPE_NODE_SET_EXACT_OWNERS"] += scope_nodes_exact
                pair["HEAD_IN_SCOPE"] += head in scope
                pair["CHAINS_NULL_TERMINATED"] += chain_status == "NULL_TERMINATED"
                pair["CHAINS_CYCLE"] += chain_status == "CYCLE"
                pair["CHAINS_NOT_IN_SET"] += chain_status == "NOT_IN_CHILDPROPERTY_SET"
                pair["CHAINS_TARGET_NOT_IN_SET"] += chain_status == "TARGET_NOT_IN_CHILDPROPERTY_SET"
                pair["CHAINS_DEPTH_LIMIT"] += chain_status == "DEPTH_LIMIT"
                pair["EMPTY_LOCAL_EXPECTED"] += not local_sources
                pair["EMPTY_SCOPE_EXPECTED"] += not scope_sources

                if len(pair_samples[(owner_class, head_offset, link_offset)]) < MAX_SAMPLES:
                    tail_name = None
                    if chain_nodes:
                        tail_name = fields[chain_nodes[-1]]["field"]["name"]
                    pair_samples[(owner_class, head_offset, link_offset)].append(
                        "OWNER_HEAD_LINK_SAMPLE "
                        f"owner_class={owner_class!r} owner_name={meta['name'] if meta else None!r} "
                        f"owner=0x{owner:X} owner_offset=+0x{head_offset:X} "
                        f"head=0x{head:X} head_name={head_record['field']['name']!r} "
                        f"head_owner_relation={head_relation} link_offset=+0x{link_offset:X} "
                        f"chain_nodes={len(chain_nodes)} chain_status={chain_status} tail_name={tail_name!r} "
                        f"local_sources={local_covered}/{len(local_sources)} "
                        f"scope_sources={scope_covered}/{len(scope_sources)} "
                        f"foreign_nodes={len(foreign_nodes)} rank_inversions={inversions} "
                        f"local_node_set_exact={local_nodes_exact} scope_node_set_exact={scope_nodes_exact}"
                    )

    REPORT.append(f"OWNER_QWORD_READ_STATUS={dict(scan_status)!r}")
    for (owner_class, offset), counts in sorted(pointer_status.items()):
        REPORT.append(
            f"OWNER_POINTER_STATUS owner_class={owner_class!r} offset=+0x{offset:X} "
            f"counts={dict(counts)!r}"
        )

    REPORT.extend(["", "OWNER-HEAD OFFSET × FPROPERTY-LINK SLOT COVERAGE MATRIX"])
    for key, counts in sorted(pair_stats.items()):
        owner_class, head_offset, link_offset = key
        if not counts["HEADS"]:
            continue
        local_expected = counts["LOCAL_SOURCES_EXPECTED"]
        scope_expected = counts["SCOPE_SOURCES_EXPECTED"]
        local_rate = (
            counts["LOCAL_SOURCES_COVERED"] / local_expected
            if local_expected else None
        )
        scope_rate = (
            counts["SCOPE_SOURCES_COVERED"] / scope_expected
            if scope_expected else None
        )
        REPORT.append(
            f"OWNER_HEAD_LINK_PAIR owner_class={owner_class!r} "
            f"owner_offset=+0x{head_offset:X} link_offset=+0x{link_offset:X} "
            f"heads={counts['HEADS']} head_same={counts['HEAD_SAME_OWNER']} "
            f"head_ancestor={counts['HEAD_ANCESTOR']} head_other={counts['HEAD_OTHER_OWNER']} "
            f"null_terminated={counts['CHAINS_NULL_TERMINATED']} cycles={counts['CHAINS_CYCLE']} "
            f"not_in_set={counts['CHAINS_NOT_IN_SET']} target_not_in_set={counts['CHAINS_TARGET_NOT_IN_SET']} "
            f"chain_nodes={counts['CHAIN_NODES']} foreign_nodes={counts['CHAIN_NODES_OUTSIDE_SCOPE']} "
            f"rank_inversions={counts['CHAIN_RANK_INVERSIONS']} "
            f"local_sources_covered={counts['LOCAL_SOURCES_COVERED']}/{local_expected} "
            f"local_source_rate={None if local_rate is None else round(local_rate, 5)} "
            f"local_source_complete_owners={counts['LOCAL_SOURCE_COMPLETE_OWNERS']} "
            f"scope_sources_covered={counts['SCOPE_SOURCES_COVERED']}/{scope_expected} "
            f"scope_source_rate={None if scope_rate is None else round(scope_rate, 5)} "
            f"scope_source_complete_owners={counts['SCOPE_SOURCE_COMPLETE_OWNERS']} "
            f"local_node_set_exact_owners={counts['LOCAL_NODE_SET_EXACT_OWNERS']} "
            f"scope_node_set_exact_owners={counts['SCOPE_NODE_SET_EXACT_OWNERS']} "
            f"heads_in_scope={counts['HEAD_IN_SCOPE']}"
        )
        REPORT.extend(pair_samples[key])

    REPORT.extend([
        "",
        f"OWNER_HEAD_OFFSETS={[f'+0x{x:X}' for x in OWNER_HEAD_OFFSETS]!r}",
        f"FPROPERTY_LINK_OFFSETS={[f'+0x{x:X}' for x in LINK_SLOTS]!r}",
        "OWNER_HEAD_SCAN_CAVEAT=Exact pointers identify known FFields but allocation extents are not validated; scan only covers listed qword offsets.",
        "OWNER_HEAD_LINK_NAMES_PROMOTED=NO",
    ])


def run():
    if OUTPUT.exists():
        fail(f"Refusing to overwrite existing report: {OUTPUT}")
    for module in (cp21, cp20, cp19, cp18, cp15, cp14):
        module.REPORT = REPORT
    fd, data, space, objects, groups, chunks, blocks, current_block, current_cursor = cp15.initialize_core()
    try:
        cp14.verify_registry_items(space, groups, chunks)
        REPORT.extend(["", "SOURCE OBJECT / FUObjectItem VERIFICATION"])
        fields, name_cache, descriptor_cache = cp19.collect_fields(
            space, objects, groups, blocks, current_block, current_cursor
        )
        owner_sequences, sequence_diagnostics = cp21.build_owner_sequences(fields)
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
        audit_owner_heads(space, objects, fields, owner_sequences, lineage_cache)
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
            "CP22_OWNER_HEAD_LINKS_CANDIDATES_ONLY=YES",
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
    fake_fields = {
        0xA: {"owner": 0x10, "ext": {"ptr_48": 0xB}},
        0xB: {"owner": 0x10, "ext": {"ptr_48": 0}},
    }
    nodes, status, terminal = walk_chain(0xA, 0x48, fake_fields)
    if (nodes, status, terminal) != ([0xA, 0xB], "NULL_TERMINATED", 0):
        fail("CP22 null-terminated chain self-test failed")
    cycle_fields = {
        0xA: {"owner": 0x10, "ext": {"ptr_48": 0xB}},
        0xB: {"owner": 0x10, "ext": {"ptr_48": 0xA}},
    }
    nodes, status, terminal = walk_chain(0xA, 0x48, cycle_fields)
    if (nodes, status, terminal) != ([0xA, 0xB], "CYCLE", 0xA):
        fail("CP22 cycle chain self-test failed")
    missing_fields = {0xA: {"owner": 0x10, "ext": {"ptr_48": 0xC}}}
    nodes, status, terminal = walk_chain(0xA, 0x48, missing_fields)
    if (nodes, status, terminal) != ([0xA], "TARGET_NOT_IN_CHILDPROPERTY_SET", 0xC):
        fail("CP22 missing target self-test failed")
    if owner_relation(0x10, 0x10, [0x10, 0x20]) != "SAME_OWNER":
        fail("CP22 same-owner classifier self-test failed")
    if owner_relation(0x10, 0x20, [0x10, 0x20]) != "ANCESTOR":
        fail("CP22 ancestor classifier self-test failed")
    if owner_relation(0x10, 0x30, [0x10, 0x20]) != "OTHER_OWNER":
        fail("CP22 other-owner classifier self-test failed")
    REPORT.extend([
        "CP22_NULL_TERMINATED_CHAIN_SELF_TEST=PASS",
        "CP22_CYCLE_CHAIN_SELF_TEST=PASS",
        "CP22_MISSING_TARGET_SELF_TEST=PASS",
        "CP22_OWNER_RELATION_SELF_TEST=PASS",
    ])
    print("CP22_NULL_TERMINATED_CHAIN_SELF_TEST=PASS")
    print("CP22_CYCLE_CHAIN_SELF_TEST=PASS")
    print("CP22_MISSING_TARGET_SELF_TEST=PASS")
    print("CP22_OWNER_RELATION_SELF_TEST=PASS")
    for module in (cp21, cp20, cp19, cp18, cp15, cp14):
        module.REPORT = REPORT
    cp21.self_test()
    print("CP22_SELF_TEST=PASS")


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
