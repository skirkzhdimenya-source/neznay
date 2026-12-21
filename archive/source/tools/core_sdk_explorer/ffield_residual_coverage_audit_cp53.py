from ffield_residual_coverage_audit_cp53_schema import *
from ffield_residual_coverage_audit_cp53_checks import *

def audit(args):
    p37 = Path(args.cp37_db).expanduser()
    p38 = Path(args.cp38_db).expanduser()
    sha37 = verify_file(p37, CP37_SIZE, CP37_SHA256, "CP37 SQLite")
    sha38 = verify_file(p38, CP38_SIZE, CP38_SHA256, "CP38 SQLite")
    db37 = open_readonly(p37, "CP37")
    db38 = open_readonly(p38, "CP38")
    try:
        c37, c38 = verify_manifests(db37, db38)
        fields = {}
        class_counts = collections.Counter()
        for row in db37.execute("SELECT address,field_name,field_class,owner_type_ref,next_field_ref,element_size_candidate,value_34_raw,flags_38_raw_candidate,value_40_raw,offset_internal_candidate,source_metadata_json FROM sdk_field ORDER BY address"):
            metadata = parse_json(row["source_metadata_json"], f"CP37 field {row['address']}")
            item = dict(row)
            item["metadata"] = metadata
            fields[row["address"]] = item
            class_counts[row["field_class"]] += 1
        require(len(fields) == EXPECTED_CP37["sdk_field"], f"Field rows loaded mismatch: {len(fields)}")

        refs, refs_by_key, relation_counts, relation_targets, typed_failures = audit_typed_references(db37, fields)
        relation_totals = collections.Counter({kind: sum(v for (fc, slot, rel), v in relation_counts.items() if rel == kind) for kind in ROLE_FOR_RELATION})
        relation_total_failures = [(kind, relation_totals.get(kind, 0), expected) for kind, expected in EXPECTED_RELATION_TOTALS.items() if relation_totals.get(kind, 0) != expected]
        expected_slot_counts, expected_slot_failures = audit_expected_slot_coverage(fields, refs_by_key)
        nested_rows, nested_relations, nested_hist, nested_relation_summary, nested_child_classes, nested_failures = audit_nested_relations(db37, db38, fields)
        collector = audit_property_collector(db37, fields)
        collector_failures = []
        expected_collector_classes = {"StructProperty": 23, "EnumProperty": 2, "BoolProperty": 1, "ObjectProperty": 2, "IntProperty": 1, "StrProperty": 1}
        if dict(collector["class_counts"]) != expected_collector_classes:
            collector_failures.append(("FIELD_CLASS_COUNTS", dict(collector["class_counts"])))
        if collector["chain_error"] is not None or len(collector["chain"]) != 30:
            collector_failures.append(("CHILD_CHAIN", collector["chain_error"], len(collector["chain"])))
        if collector["child_info"].get("chain_status") != "NULL_TERMINATED":
            collector_failures.append(("CHILD_CHAIN_STATUS", collector["child_info"].get("chain_status")))
        if not collector["all_names_none"] or not collector["all_offsets_zero"] or collector["max_end"] != 96 or collector["owner"]["properties_size_candidate"] != 1:
            collector_failures.append(("EXPECTED_PROPERTYCOLLECTOR_EXCEPTION_PROFILE", collector["all_names_none"], collector["all_offsets_zero"], collector["max_end"], collector["owner"]["properties_size_candidate"]))
        if collector["child_info"].get("owner_mismatch_or_other_tag") != 0 or collector["child_info"].get("owner_tag1_and_owner_match") != 30:
            collector_failures.append(("OWNER_TAG1_MATCH_PROFILE", collector["child_info"].get("owner_mismatch_or_other_tag"), collector["child_info"].get("owner_tag1_and_owner_match")))
        expected_collector_refs = {("REGISTRY_TYPE_REFERENCE", "+0x70"): 25, ("REGISTRY_TYPE_REFERENCE", "+0x78"): 2}
        if dict(collector["ref_counts"]) != expected_collector_refs:
            collector_failures.append(("TYPED_REFERENCE_COUNTS", dict(collector["ref_counts"])))
        canonical_scalars, nested_scalars = scalar_matrix(fields, nested_rows)
        bounds, bound_exceptions = owner_bounds(fields, db37)
        bound_fails = [item for item in bound_exceptions if item[4] == "FAIL"]
        if len(bound_fails) != 1 or bound_fails[0][0] != PROPERTY_COLLECTOR or bound_fails[0][2] != 1 or bound_fails[0][3] != 96:
            collector_failures.append(("PROPERTYCOLLECTOR_OWNER_BOUND_EXCEPTION", bound_fails[:5]))

        raw_slot_counts = collections.Counter()
        opaque_samples = collections.defaultdict(list)
        raw_slot_uniques = collections.defaultdict(set)
        for row in fields.values():
            fc = row["field_class"]
            md = row["metadata"]
            expected = set(LINK_SLOTS) | set(REGISTRY_SLOTS.get(fc, ())) | set(NESTED_SLOTS.get(fc, ()))
            for slot in SLOTS:
                value = pointer_value(md, slot)
                if value is None or slot in expected:
                    continue
                if fc == "BoolProperty" and slot == "+0x70":
                    continue
                if fc == "EnumProperty" and slot == "+0x70":
                    continue
                if candidate_target(md, slot) is not None:
                    continue
                raw_slot_counts[(fc, slot)] += 1
                raw_slot_uniques[(fc, slot)].add(value)
                if len(opaque_samples[(fc, slot)]) < 6:
                    opaque_samples[(fc, slot)].append((row["address"], row["field_name"], addr_text(value)))

        report = [
            "SILVER PALACE FFIELD/FPROPERTY RESIDUAL COVERAGE AUDIT — CP53",
            f"CP53_TAG={args.tag}",
            "ROADMAP_ITEM=2_FField_FProperty",
            "MODE=OFFLINE_CP37_CP38_SQLITE_ONLY",
            f"CP37_SQLITE_BYTES={p37.stat().st_size} SHA256={sha37}",
            f"CP38_SQLITE_BYTES={p38.stat().st_size} SHA256={sha38}",
            f"CP37_MANIFEST_COUNTS={c37!r}",
            f"CP38_MANIFEST_COUNTS={c38!r}",
            f"CANONICAL_FIELD_ROWS={len(fields)}",
            f"CANONICAL_FIELDCLASS_COUNTS={dict(sorted(class_counts.items()))!r}",
            f"TYPED_PROPERTY_REFERENCE_ROWS={len(refs)}",
            f"NESTED_FIELD_ROWS={len(nested_rows)}",
            f"NESTED_RELATION_ROWS={len(nested_relations)}",
            "",
            "TYPED_REFERENCE_RECONCILIATION",
            f"RELATION_KIND_COUNTS={dict(relation_totals)!r}",
            f"RELATION_TOTAL_MISMATCHES={relation_total_failures!r}",
            f"TYPED_REFERENCE_ROW_MISMATCHES={len(typed_failures)}",
        ]
        for (fc, slot, rel), count in sorted(relation_counts.items()):
            report.append(f"TYPED_REF {fc} {slot} {rel}={count}")
        report.append("TYPED_TARGET_DISTRIBUTION:")
        for key, count in sorted(relation_targets.items()):
            report.append("  " + " | ".join(str(v) for v in key) + f" | count={count}")
        report.extend(["", "EXPECTED_SLOT_POPULATION_AND_RELATION_COVERAGE"])
        for (fc, slot, rel, state), count in sorted(expected_slot_counts.items()):
            report.append(f"  {fc} {slot} {rel} {state}={count}")
        report.append(f"EXPECTED_SLOT_RELATION_MISMATCHES={len(expected_slot_failures)}")
        report.extend(["", "NESTED_FFIELD_RELATION_RECONCILIATION", f"NESTED_OWNER_TAG_COUNTS={dict(collections.Counter(row['owner_tag'] for row in nested_rows))!r}", f"NESTED_NAME_MATCH_COUNTS={dict(collections.Counter(bool(row['name_match']) for row in nested_rows))!r}", f"NESTED_RELATION_MISMATCHES={len(nested_failures)}"])
        for (parent_class, slot), count in sorted(EXPECTED_NESTED.items()):
            report.append(f"  EXPECTED {parent_class} {slot}={count}")
        report.append("NESTED_PARENT_SLOT_CHILD_CLASS_MATRIX:")
        for key, count in sorted(nested_relation_summary.items()):
            report.append(f"  {key!r}={count}")
        report.append("NESTED_PARENT_CHILD_CLASS_COUNTS:")
        for key, count in sorted(nested_child_classes.items()):
            report.append(f"  {key!r}={count}")
        report.extend(["", "PROPERTYCOLLECTOR_CHAIN_AND_FIELD_AUDIT"])
        owner = collector["owner"]
        owner_meta = collector["metadata"]
        report.append("OWNER=" + json.dumps({
            "address": owner["address"], "name": owner["name"], "object_class": owner["object_class"],
            "source_category": owner["source_category"], "super_struct_ref": owner["super_struct_ref"],
            "properties_size_candidate": owner["properties_size_candidate"],
            "outer": owner_meta.get("outer"), "object_path": owner_meta.get("object_path"),
            "owner_dword_0x58_candidate": owner_meta.get("owner_dword_0x58_candidate"),
            "owner_dword_0x5C_candidate": owner_meta.get("owner_dword_0x5C_candidate"),
            "child_properties": collector["child_info"],
        }, ensure_ascii=False, sort_keys=True))
        report.append(f"CHAIN_HEAD={collector['child_info'].get('head')}")
        report.append(f"CHAIN_ROWS={len(collector['chain'])}")
        report.append(f"CHAIN_ORDER={collector['chain']!r}")
        report.append(f"CHAIN_ERROR={collector['chain_error']}")
        report.append(f"CHILD_PROPERTIES_CHAIN_STATUS={collector['child_info'].get('chain_status')}")
        report.append(f"FIELD_CLASS_COUNTS={dict(collector['class_counts'])!r}")
        report.append(f"ALL_EXPORTED_NAMES_NONE={collector['all_names_none']}")
        report.append(f"ALL_OFFSET_CANDIDATES_ZERO={collector['all_offsets_zero']}")
        report.append(f"MAX_CANDIDATE_FIELD_END={collector['max_end']}")
        report.append(f"OWNER_PROPERTIES_SIZE_CANDIDATE={owner['properties_size_candidate']}")
        report.append(f"TYPED_REFERENCE_COUNTS={dict(collector['ref_counts'])!r}")
        report.append(f"TYPED_REFERENCE_ROWS={len(collector['refs'])}")
        report.append("PROPERTYCOLLECTOR_FIELD_ROWS:")
        for row in collector["children"]:
            md = row["metadata"]
            report.append("  FIELD=" + json.dumps({
                "address": row["address"], "name": row["field_name"], "class": row["field_class"],
                "next": row["next_field_ref"], "element_size_candidate": row["element_size_candidate"],
                "offset_internal_candidate": row["offset_internal_candidate"],
                "flags_38_raw_candidate": row["flags_38_raw_candidate"],
                "candidate_pointer_values": md.get("candidate_pointer_values"),
                "candidate_pointer_targets": md.get("candidate_pointer_targets"),
            }, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
        report.append("PROPERTYCOLLECTOR_TYPED_REFERENCES:")
        for row in collector["refs"]:
            report.append("  REF=" + json.dumps(dict(row), ensure_ascii=False, sort_keys=True, separators=(",", ":")))

        canonical_zeroes = {
            slot: sum(counter.get(0, 0) for counter in (values[slot] for values in canonical_scalars.values()))
            for slot in ("+0x34", "+0x40")
        }
        nested_zeroes = {
            slot: sum(counter.get(0, 0) for counter in (values[slot] for values in nested_scalars.values()))
            for slot in ("+0x34", "+0x40")
        }
        scalar_failures = []
        for slot in ("+0x34", "+0x40"):
            canonical_total = sum(sum(counter.values()) for counter in (values[slot] for values in canonical_scalars.values()))
            nested_total = sum(sum(counter.values()) for counter in (values[slot] for values in nested_scalars.values()))
            if canonical_zeroes[slot] != canonical_total or nested_zeroes[slot] != nested_total:
                scalar_failures.append((slot, canonical_zeroes[slot], canonical_total, nested_zeroes[slot], nested_total))
        report.extend(["", "SCALAR_LAYOUT_CANDIDATE_MATRIX_CANONICAL", f"CANONICAL_ZERO_COUNTS={canonical_zeroes!r}", f"NESTED_ZERO_COUNTS={nested_zeroes!r}"])
        for fc in sorted(canonical_scalars):
            report.append(f"{fc} COUNT={class_counts[fc]}")
            for slot in SCALAR_KEYS:
                report.append(f"  {slot}={top_values(canonical_scalars[fc][slot], 8)}")
        report.extend(["", "SCALAR_LAYOUT_CANDIDATE_MATRIX_NESTED"])
        for fc in sorted(nested_scalars):
            report.append(f"{fc} COUNT={nested_hist[fc]}")
            for slot in SCALAR_KEYS:
                report.append(f"  {slot}={top_values(nested_scalars[fc][slot], 8)}")
        report.extend(["", "OPAQUE_NONZERO_RAW_SLOTS_NO_TYPED_RELATION"])
        report.append("NOTE=Non-zero raw qwords below have no sdk_property_ref/candidate-target role; they are not asserted to be pointers.")
        for (fc, slot), count in sorted(raw_slot_counts.items()):
            report.append(f"{fc} {slot} NONZERO_ROWS={count} UNIQUE_RAW_VALUES={len(raw_slot_uniques[(fc,slot)])}")
            report.append(f"  SAMPLES={opaque_samples[(fc,slot)]!r}")
        report.extend(["", "OWNER_PROPERTIES_SIZE_CANDIDATE_BOUND_AUDIT", f"OWNER_BOUND_COUNTS={dict(bounds)!r}", f"OWNER_BOUND_EXCEPTION_COUNT={len(bound_exceptions)}"])
        for exception in bound_exceptions:
            if exception[4] == "FAIL":
                report.append(f"  OWNER_BOUND_FAIL={exception!r}")
        report.append(f"OWNER_BOUND_NO_SIZE_SAMPLE={bound_exceptions[:10]!r}")
        report.extend(["", "RESIDUAL_DECISION_MATRIX"])
        report.extend([
            "CONFIRMED_EXACT_RELATIONS:",
            "- CP37 PROPERTY_LINK_CANDIDATE rows resolve to canonical FFields with owner/super-struct lineage validation and acyclic per-slot graphs; offsets remain neutral names.",
            "- CP37 REGISTRY_TYPE_REFERENCE rows resolve to exact UObject Registry classes/addresses; UObject semantic member names are not promoted.",
            "- CP38 nested Array/Map/Set/Optional child relations have exact nested FField identities and Owner tag 0 parent matches.",
            "- CP51 confirms EnumProperty +0x70 points to its owned nested FField named UnderlyingType (5,263/5,263 canonical+nested).",
            "- CP52 confirms nested EnumProperty +0x78 and non-null nested ByteProperty +0x70 target exact UObject Registry Enum identities; 94 nested ByteProperty NULLs preserved.",
            "- CP49 supports BoolProperty +0x70 as a bit/storage descriptor (owner+offset mask grouping has no overlaps); exact member names remain unknown.",
            "RESIDUAL_UNKNOWNS:",
            f"- +0x34 and +0x40 zero counts from this run: canonical {canonical_zeroes!r}; nested {nested_zeroes!r}; semantic roles unknown.",
            "- +0x38 remains raw 64-bit flags candidate; no CPF names/bit meanings assigned.",
            "- +0x44 remains an Offset_Internal candidate; PropertyCollector is an explicit exception to normal owner-size bounds.",
            "- PropertyCollector has 30 unnamed/zero-offset children; its exact special layout/serialization meaning remains unresolved even if its child chain is complete.",
            "- Object/Class/Interface/Weak/Soft/Lazy and delegate slots have exact registry targets, but precise member names/constraint distinctions remain unpromoted.",
            "- Container child references are exact, but member names and Map's two child roles are not promoted by offsets alone.",
            "- FieldPathProperty +0x70 raw nonzero slot, plus other per-class raw nonzero slots without typed relations, remain opaque payload candidates.",
            "- StructProperty ST_WaterfallSettings_Material_Sewage remains target child end/PropertiesSize=200 vs ElementSize candidate=208.",
        ])
        report.extend([
            "", "CONSISTENCY_FAILURE_DETAILS",
            f"TYPED_REFERENCE_FAILURES_SAMPLE={typed_failures[:100]!r}",
            f"EXPECTED_SLOT_FAILURES_SAMPLE={expected_slot_failures[:100]!r}",
            f"NESTED_RELATION_FAILURES_SAMPLE={nested_failures[:100]!r}",
            f"PROPERTYCOLLECTOR_FAILURES={collector_failures!r}",
            f"SCALAR_ZERO_PROFILE_FAILURES={scalar_failures!r}",
            "", "EXPLICIT_PRIOR_CLOSURES_NOT_REEXECUTED",
            "CP49_BOOLPROPERTY: 20,576 descriptors valid; 18,230 owner+offset groups; 653 multi-field groups; zero overlapping masks; exact member names remain unresolved.",
            "CP49_STRUCTPROPERTY: all 12 target child extents matched target PropertiesSize; ST_WaterfallSettings_Material_Sewage remains 200 target bytes vs 208 ElementSize candidate.",
            "CP51_ENUMPROPERTY: +0x70 resolves to owned child FField named UnderlyingType for 5,263/5,263 canonical+nested rows; six numeric child classes; Owner exact; Next NULL.",
            "CP52_NESTED_ENUM_BYTE: 405 nested EnumProperty +0x78 and 45 non-null nested ByteProperty +0x70 exact UEnum registry identities; 94 NULL retained; 0 row mismatches.",
            "", "SCOPE",
            "SQLITE_OPEN_MODE=READ_ONLY", "SQLITE_QUERY_ONLY=1",
            "CORE_READS=0", "LIVE_PROCESS_ACCESS=NO", "IDA_ACCESS=NO", "GAME_MEMORY_WRITES=NO",
            "NEW_CORE_CAPTURE=NO", "SEMANTIC_PROMOTIONS=0", "FPropertyLayoutValidated=NO",
            f"TYPED_REFERENCE_MISMATCHES_TOTAL={len(typed_failures)}",
            f"EXPECTED_SLOT_RELATION_MISMATCHES_TOTAL={len(expected_slot_failures)}",
            f"NESTED_RELATION_MISMATCHES_TOTAL={len(nested_failures)}",
            f"PROPERTYCOLLECTOR_PROFILE_MISMATCHES_TOTAL={len(collector_failures)}",
            f"SCALAR_ZERO_PROFILE_MISMATCHES_TOTAL={len(scalar_failures)}",
            f"RELATION_TOTAL_MISMATCHES_TOTAL={len(relation_total_failures)}",
            f"RELATION_TOTAL_FAILURES={relation_total_failures!r}",
        ])
        mismatch_total = len(typed_failures)+len(expected_slot_failures)+len(nested_failures)+len(collector_failures)+len(scalar_failures)+len(relation_total_failures)
        report.extend([
            f"CP53_CONSISTENCY_STATUS={'PASS' if mismatch_total == 0 else 'FAIL'}",
            f"CP53_STATUS={'OFFLINE_RESIDUAL_COVERAGE_COMPLETE' if mismatch_total == 0 else 'INCONSISTENCY_FOUND'}",
        ])
        out = Path(args.report).expanduser()
        require(not out.exists(), f"Refusing to overwrite existing report: {out}")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(report)+"\n", encoding="utf-8")
        print(f"CP53_STATUS={'OFFLINE_RESIDUAL_COVERAGE_COMPLETE' if mismatch_total == 0 else 'INCONSISTENCY_FOUND'}")
        print(f"CP53_TAG={args.tag}")
        print(f"CANONICAL_FIELD_ROWS={len(fields)}")
        print(f"TYPED_PROPERTY_REFERENCE_ROWS={len(refs)}")
        print(f"NESTED_FIELD_ROWS={len(nested_rows)}")
        print(f"NESTED_RELATION_ROWS={len(nested_relations)}")
        print(f"PROPERTYCOLLECTOR_CHAIN_ROWS={len(collector['chain'])}")
        print(f"PROPERTYCOLLECTOR_CHAIN_ERROR={collector['chain_error']}")
        print(f"PROPERTYCOLLECTOR_FIELD_COUNT={len(collector['children'])}")
        print(f"TYPED_REFERENCE_MISMATCHES={len(typed_failures)}")
        print(f"EXPECTED_SLOT_RELATION_MISMATCHES={len(expected_slot_failures)}")
        print(f"NESTED_RELATION_MISMATCHES={len(nested_failures)}")
        print(f"OWNER_BOUND_COUNTS={dict(bounds)!r}")
        print("FPropertyLayoutValidated=NO")
        print(f"CP53_CONSISTENCY_STATUS={'PASS' if mismatch_total == 0 else 'FAIL'}")
        print(f"REPORT_PATH={out}")
        if mismatch_total:
            raise RuntimeError(f"CP53 consistency mismatches: typed={len(typed_failures)} expected={len(expected_slot_failures)} nested={len(nested_failures)} collector={len(collector_failures)} scalar={len(scalar_failures)} relation_totals={len(relation_total_failures)}")
        print(f"REPORT_BYTES={out.stat().st_size}")
        print(f"REPORT_SHA256={sha256_file(out)}")
    finally:
        db37.close()
        db38.close()


def self_test():
    require(as_int("0xFF010001") == 0xFF010001 and as_int("255") == 255 and as_int(None) is None, "integer parser test failed")
    require(address("0x10") == 16 and address("0x0", allow_null=True) is None, "address parser test failed")
    require(address("0x20") != address("0x21"), "address distinctness test failed")
    require(SLOTS[0] == "+0x48" and SLOTS[-1] == "+0x88" and len(SLOTS) == 9, "slot list test failed")
    md = {"candidate_pointer_values": {"+0x70": "0x1234", "+0x78": "0x0"}, "candidate_pointer_targets": [{"offset": "+0x70", "pointer": "0x1234", "target_status": "FILE_BACKED", "roles": ["NESTED_FFIELD_REFERENCE_CANDIDATE"]}]}
    require(pointer_value(md, "+0x70") == 0x1234 and pointer_value(md, "+0x78") is None, "pointer slot parse test failed")
    require(candidate_target(md, "+0x70")["target_status"] == "FILE_BACKED" and candidate_target(md, "+0x78") is None, "candidate target lookup test failed")
    require(ROLE_FOR_RELATION["PROPERTY_LINK_CANDIDATE"] == "FPROPERTY_LINK_CANDIDATE", "role mapping test failed")
    require(EXPECTED_NESTED[("ArrayProperty", "+0x78")] == 7033, "nested population pin test failed")
    require(EXPECTED_NAME_MATCHES[("MapProperty", "+0x70")] == 1683 and EXPECTED_NAME_MATCHES[("MapProperty", "+0x78")] == 7, "Map name-rule exception pin failed")
    require(EXPECTED_LINK_COUNTS["+0x48"] == (104863, 27411), "link population pin failed")
    require(EXPECTED_REGISTRY_COUNTS[("ObjectProperty", "+0x70")] == (18568, 33), "registry population pin failed")
    require(sum(EXPECTED_RELATION_TOTALS.values()) == 234149, "typed relation total pin failed")
    require(CP37_SHA256 != CP37_SIDECAR_SHA256, "CP37 SQLite and sidecar hash must stay distinct")
    require(SCALAR_KEYS["+0x44"] == "+0x44_i32", "signed +0x44 schema test failed")
    print("CP53_SELF_TEST=PASS")
    print("CP53_SELF_TEST_CASES=10")


def main():
    parser = argparse.ArgumentParser(description="Offline CP37/CP38 residual FField/FProperty coverage audit")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("self-test")
    run = sub.add_parser("audit")
    run.add_argument("--cp37-db", default=str(Path.home()/"SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"))
    run.add_argument("--cp38-db", default=str(Path.home()/"SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite"))
    run.add_argument("--report", required=True)
    run.add_argument("--tag", required=True)
    args = parser.parse_args()
    if args.command == "self-test":
        self_test()
    else:
        audit(args)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"CP53_ERROR={type(exc).__name__}: {exc}", file=sys.stderr)
        raise
