#!/usr/bin/env python3
import argparse
import collections
import hashlib
import json
import sqlite3
import sys
from pathlib import Path
from urllib.parse import quote

CP37_SIZE = 998_715_392
CP37_SHA256 = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP32_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP32_BYTES = 15_191_073
CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
EXPECTED_COUNTS = {"sdk_type": 40_639, "sdk_field": 132_274, "sdk_property_ref": 234_149}
DB_DEFAULT = Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"
UCLASS_TARGETS = {"Class", "WidgetBlueprintGeneratedClass", "BlueprintGeneratedClass"}
FUNCTION_TARGETS = {"Function", "DelegateFunction", "SparseDelegateFunction"}
SLOT_SPECS = {
    ("ObjectProperty", "+0x70"): ("PropertyClass", UCLASS_TARGETS, 18_601, 18_568, 33),
    ("ClassProperty", "+0x70"): ("PropertyClass", {"Class"}, 746, 746, 0),
    ("ClassProperty", "+0x78"): ("MetaClass", UCLASS_TARGETS, 746, 746, 0),
    ("SoftObjectProperty", "+0x70"): ("PropertyClass", UCLASS_TARGETS, 433, 433, 0),
    ("SoftClassProperty", "+0x70"): ("PropertyClass", {"Class"}, 49, 49, 0),
    ("WeakObjectProperty", "+0x70"): ("PropertyClass", {"Class"}, 793, 793, 0),
    ("LazyObjectProperty", "+0x70"): ("PropertyClass", {"Class"}, 6, 6, 0),
    ("InterfaceProperty", "+0x70"): ("InterfaceClass", {"Class", "BlueprintGeneratedClass"}, 124, 124, 0),
    ("DelegateProperty", "+0x70"): ("SignatureFunction", FUNCTION_TARGETS, 244, 244, 0),
    ("MulticastInlineDelegateProperty", "+0x70"): ("SignatureFunction", {"Function", "DelegateFunction"}, 857, 857, 0),
    ("MulticastSparseDelegateProperty", "+0x70"): ("SignatureFunction", {"SparseDelegateFunction"}, 40, 40, 0),
}
UNMAPPED_CANDIDATE = ("SoftClassProperty", "+0x78")
FIELD_CLASSES = sorted({key[0] for key in SLOT_SPECS} | {UNMAPPED_CANDIDATE[0]})
UCLASS_FAMILIES = {
    "ObjectProperty", "ClassProperty", "SoftObjectProperty", "SoftClassProperty",
    "WeakObjectProperty", "LazyObjectProperty", "InterfaceProperty",
}
DELEGATE_FAMILIES = {"DelegateProperty", "MulticastInlineDelegateProperty", "MulticastSparseDelegateProperty"}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def parse_address(value, label="address", allow_null=False):
    if value is None or value == "" or value == 0 or value == "0x0":
        if allow_null:
            return None
        raise RuntimeError(f"{label} is NULL")
    if isinstance(value, bool):
        raise RuntimeError(f"{label} is boolean")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str):
        token = value.strip()
        parsed = int(token, 16) if token.lower().startswith("0x") else int(token, 10)
    else:
        raise RuntimeError(f"{label} has unsupported type {type(value).__name__}")
    require(0 < parsed <= 0xFFFFFFFFFFFFFFFF, f"{label} is outside uint64 range")
    return parsed


def address_text(value):
    return None if value is None else f"0x{value:X}"


def parse_metadata(raw, label):
    try:
        value = json.loads(raw)
    except Exception as exc:
        raise RuntimeError(f"{label}: malformed source_metadata_json: {exc}") from exc
    require(isinstance(value, dict), f"{label}: metadata must be an object")
    return value


def pointer_candidate(metadata, slot, label):
    values = metadata.get("candidate_pointer_values")
    require(isinstance(values, dict), f"{label}: candidate_pointer_values missing")
    require(slot in values, f"{label}: candidate pointer {slot} missing")
    return parse_address(values[slot], f"{label} {slot}", allow_null=True)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def open_readonly(path):
    require(path.is_file(), f"CP37 SQLite database missing: {path}")
    uri = f"file:{quote(str(path.resolve()), safe='/')}?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1, "SQLite query_only is not enabled")
    return db


def verify_database(db):
    manifest = db.execute(
        "SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count "
        "FROM sdk_manifest WHERE singleton=1"
    ).fetchone()
    require(manifest is not None, "CP37 manifest missing")
    actual_manifest = tuple(manifest)
    expected_manifest = (CP37_SCHEMA, CP32_SHA256, CP32_BYTES, EXPECTED_COUNTS["sdk_property_ref"])
    require(actual_manifest == expected_manifest, f"CP37 manifest mismatch: {actual_manifest!r}")
    counts = {
        table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in EXPECTED_COUNTS
    }
    require(counts == EXPECTED_COUNTS, f"CP37 table counts mismatch: {counts!r}")
    return counts


def add_target(index, address, record, origin):
    key = parse_address(address, f"{origin} target address")
    normalized = {
        "target_class": record.get("target_class") or record.get("object_class"),
        "target_name": record.get("target_name") or record.get("name"),
        "target_kind": record.get("target_kind") or record.get("source_category"),
        "target_export_status": record.get("target_export_status") or origin,
        "origin": origin,
    }
    old = index.get(key)
    if old is None:
        index[key] = normalized
        return
    for field in ("target_class", "target_name"):
        a, b = old.get(field), normalized.get(field)
        require(not (a and b and a != b),
                f"Conflicting registry identity for {address_text(key)}: {field} {a!r} vs {b!r}")
        if not a and b:
            old[field] = b
    if old.get("origin") != normalized.get("origin"):
        old["origin"] = "REGISTRY_AND_SDK_TYPE"


def build_target_index(db):
    targets = {}
    registry_count = 0
    registry_rows = db.execute(
        "SELECT target_address,target_name,target_class,target_kind,target_export_status "
        "FROM sdk_property_ref WHERE relation_kind='REGISTRY_TYPE_REFERENCE'"
    )
    for row in registry_rows:
        add_target(targets, row["target_address"], dict(row), "CP37_REGISTRY_REFERENCE")
        registry_count += 1
    sdk_type_count = 0
    for row in db.execute("SELECT address,name,object_class,source_category FROM sdk_type"):
        add_target(targets, row["address"], dict(row), "CP37_SDK_TYPE")
        sdk_type_count += 1
    return targets, registry_count, sdk_type_count


def build_reference_index(db):
    result = {}
    for row in db.execute(
        "SELECT source_field_ref,slot_offset,relation_kind,target_address,target_name,target_class,"
        "target_kind,target_export_status,validation_status,raw_target_status "
        "FROM sdk_property_ref WHERE relation_kind='REGISTRY_TYPE_REFERENCE'"
    ):
        source = parse_address(row["source_field_ref"], "property reference source")
        key = (source, row["slot_offset"])
        require(key not in result, f"Duplicate registry relation for {address_text(source)} {row['slot_offset']}")
        result[key] = dict(row)
    return result


def resolve_target(pointer, targets):
    if pointer is None:
        return None
    return targets.get(pointer)


def new_audit_tracking():
    return collections.defaultdict(set), []


def audit_database(db, report_path, tag):
    counts = verify_database(db)
    targets, registry_count, sdk_type_count = build_target_index(db)
    references = build_reference_index(db)

    field_rows = list(db.execute(
        "SELECT address,field_name,field_class,owner_type_ref,source_metadata_json "
        "FROM sdk_field WHERE field_class IN (" + ",".join("?" for _ in FIELD_CLASSES) + ") "
        "ORDER BY field_class,address",
        FIELD_CLASSES,
    ))
    field_by_class = collections.Counter()
    slot_stats = collections.defaultdict(collections.Counter)
    target_classes = collections.Counter()
    target_names = collections.defaultdict(set)
    target_origin_counts = collections.Counter()
    target_unique_sets, unresolved_soft_samples = new_audit_tracking()
    failures = []
    soft_meta_rows = []
    class_meta_addresses = set()
    soft_meta_addresses = set()
    existing_soft_meta_relations = 0

    metadata_by_source = {}
    for row in field_rows:
        source = parse_address(row["address"], "field address")
        label = f"{row['field_class']} {row['field_name'] or '<unnamed>'} {address_text(source)}"
        metadata = parse_metadata(row["source_metadata_json"], label)
        metadata_by_source[source] = (row["field_class"], row["field_name"], metadata)
        field_by_class[row["field_class"]] += 1

    required_field_counts = {
        "ObjectProperty": 18_601, "ClassProperty": 746, "SoftObjectProperty": 433,
        "SoftClassProperty": 49, "WeakObjectProperty": 793, "LazyObjectProperty": 6,
        "InterfaceProperty": 124, "DelegateProperty": 244,
        "MulticastInlineDelegateProperty": 857, "MulticastSparseDelegateProperty": 40,
    }
    for field_class, expected in required_field_counts.items():
        actual = field_by_class[field_class]
        if actual != expected:
            failures.append(("FIELD_CLASS_COUNT", field_class, actual, expected))

    for key, (member, allowed, expected_total, expected_nonnull, expected_null) in SLOT_SPECS.items():
        field_class, slot = key
        rows = [r for r in field_rows if r["field_class"] == field_class]
        source_values = {}
        for row in rows:
            source = parse_address(row["address"], "field address")
            _, _, metadata = metadata_by_source[source]
            pointer = pointer_candidate(metadata, slot, f"{field_class} {address_text(source)}")
            source_values[source] = pointer
            slot_stats[key]["rows"] += 1
            if pointer is None:
                slot_stats[key]["null"] += 1
                continue
            slot_stats[key]["nonnull"] += 1
            relation = references.get((source, slot))
            if relation is None:
                failures.append(("MISSING_TYPED_REGISTRY_RELATION", field_class, slot, address_text(source), address_text(pointer)))
                continue
            relation_address = parse_address(relation["target_address"], "typed relation target")
            if relation_address != pointer:
                failures.append(("RAW_RELATION_TARGET_MISMATCH", field_class, slot, address_text(source), address_text(pointer), address_text(relation_address)))
                continue
            if relation["validation_status"] != "UOBJECT_REGISTRY_TARGET_VERIFIED" or relation["raw_target_status"] != "UOBJECT_REGISTRY_MATCH":
                failures.append(("TYPED_RELATION_NOT_VERIFIED", field_class, slot, address_text(source), relation["validation_status"], relation["raw_target_status"]))
            target_class = relation["target_class"]
            if target_class not in allowed:
                failures.append(("UNEXPECTED_TYPED_TARGET_CLASS", field_class, slot, address_text(source), target_class, sorted(allowed)))
            slot_stats[key]["typed_relations"] += 1
            target_unique_sets[key].add(pointer)
            target_classes[(field_class, slot, target_class)] += 1
            target_names[(field_class, slot)].add(relation["target_name"])
            target_origin_counts[(field_class, slot, relation["target_export_status"])] += 1
            if relation["target_name"] is None or not str(relation["target_name"]).strip():
                failures.append(("TYPED_TARGET_NAME_MISSING", field_class, slot, address_text(source)))

        stats = slot_stats[key]
        actual_tuple = (stats["rows"], stats["nonnull"], stats["null"])
        expected_tuple = (expected_total, expected_nonnull, expected_null)
        if actual_tuple != expected_tuple:
            failures.append(("SLOT_POPULATION", field_class, slot, actual_tuple, expected_tuple))
        if stats["typed_relations"] != expected_nonnull:
            failures.append(("TYPED_RELATION_COUNT", field_class, slot, stats["typed_relations"], expected_nonnull))
        if field_class == "ClassProperty" and slot == "+0x78":
            class_meta_addresses = {value for value in source_values.values() if value is not None}

    soft_rows = [r for r in field_rows if r["field_class"] == "SoftClassProperty"]
    for row in soft_rows:
        source = parse_address(row["address"], "SoftClassProperty address")
        _, _, metadata = metadata_by_source[source]
        pointer = pointer_candidate(metadata, "+0x78", f"SoftClassProperty {address_text(source)}")
        slot_stats[UNMAPPED_CANDIDATE]["rows"] += 1
        if pointer is None:
            slot_stats[UNMAPPED_CANDIDATE]["null"] += 1
            continue
        slot_stats[UNMAPPED_CANDIDATE]["nonnull"] += 1
        soft_meta_addresses.add(pointer)
        if (source, "+0x78") in references:
            existing_soft_meta_relations += 1
            relation = references[(source, "+0x78")]
            relation_address = parse_address(relation["target_address"], "SoftClassProperty MetaClass relation")
            if relation_address != pointer:
                failures.append(("SOFTCLASS_TYPED_RELATION_MISMATCH", address_text(source), address_text(pointer), address_text(relation_address)))
        target = resolve_target(pointer, targets)
        if target is None:
            slot_stats[UNMAPPED_CANDIDATE]["unresolved"] += 1
            if len(unresolved_soft_samples) < 20:
                unresolved_soft_samples.append((address_text(source), row["field_name"], address_text(pointer)))
            continue
        slot_stats[UNMAPPED_CANDIDATE]["resolved"] += 1
        if target.get("target_class") not in UCLASS_TARGETS:
            failures.append(("SOFTCLASS_METACLASS_NOT_UCLASS", address_text(source), address_text(pointer), target.get("target_class"), target.get("target_name")))
        target_classes[("SoftClassProperty", "+0x78", target.get("target_class"))] += 1
        target_names[("SoftClassProperty", "+0x78")].add(target.get("target_name"))
        target_origin_counts[("SoftClassProperty", "+0x78", target.get("origin"))] += 1
        target_unique_sets[UNMAPPED_CANDIDATE].add(pointer)

    soft_stats = slot_stats[UNMAPPED_CANDIDATE]
    if (soft_stats["rows"], soft_stats["nonnull"], soft_stats["null"]) != (49, 49, 0):
        failures.append(("SOFTCLASS_METACLASS_SLOT_POPULATION",
                         (soft_stats["rows"], soft_stats["nonnull"], soft_stats["null"]), (49, 49, 0)))
    if existing_soft_meta_relations not in (0, 49):
        failures.append(("SOFTCLASS_EXISTING_TYPED_RELATION_COUNT", existing_soft_meta_relations))
    soft_resolved = soft_stats["resolved"]
    soft_unresolved = soft_stats["unresolved"]
    class_meta_overlap = len(class_meta_addresses & soft_meta_addresses)
    soft_meta_unique = len(soft_meta_addresses)

    for (field_class, slot, target_class), count in target_classes.items():
        if target_class is None:
            failures.append(("TARGET_CLASS_MISSING", field_class, slot, count))

    soft_status = "RESOLVED" if soft_resolved == 49 and soft_unresolved == 0 else "PARTIAL"
    status = "PASS" if not failures else "FAIL"
    report = [
        "SILVER PALACE FPROPERTY REFERENCE TARGET SEMANTIC AUDIT — CP61",
        f"CP61_TAG={tag}",
        "ROADMAP_ITEM=2_FField_FProperty",
        "SCOPE=READ_ONLY_CP37_SQLITE_ONLY",
        f"CP37_SQLITE_BYTES={CP37_SIZE}",
        f"CP37_SHA256={CP37_SHA256}",
        f"CP37_COUNTS={counts!r}",
        f"TARGET_INDEX_REGISTRY_ROWS={registry_count}",
        f"TARGET_INDEX_SDK_TYPE_ROWS={sdk_type_count}",
        f"TARGET_INDEX_UNIQUE_ADDRESSES={len(targets)}",
        f"FIELDCLASS_POPULATIONS={dict(sorted(field_by_class.items()))!r}",
        "",
        "PINNED_SOURCE_MEMBER_MAPPING",
        "ObjectProperty +0x70 -> FObjectPropertyBase::PropertyClass",
        "ClassProperty +0x70 -> inherited FObjectPropertyBase::PropertyClass",
        "ClassProperty +0x78 -> FClassProperty::MetaClass",
        "SoftObjectProperty +0x70 -> inherited FObjectPropertyBase::PropertyClass",
        "SoftClassProperty +0x70 -> inherited FObjectPropertyBase::PropertyClass",
        "SoftClassProperty +0x78 -> FSoftClassProperty::MetaClass (source member; CP61 row target checked below)",
        "WeakObjectProperty +0x70 -> inherited FObjectPropertyBase::PropertyClass",
        "LazyObjectProperty +0x70 -> inherited FObjectPropertyBase::PropertyClass",
        "InterfaceProperty +0x70 -> FInterfaceProperty::InterfaceClass",
        "DelegateProperty +0x70 -> FDelegateProperty::SignatureFunction",
        "MulticastInlineDelegateProperty +0x70 -> FMulticastDelegateProperty::SignatureFunction",
        "MulticastSparseDelegateProperty +0x70 -> FMulticastDelegateProperty::SignatureFunction",
        "",
        "EXISTING_TYPED_SLOT_RECONCILIATION",
    ]
    for key in sorted(SLOT_SPECS):
        stats = slot_stats[key]
        member, allowed, expected_total, expected_nonnull, expected_null = SLOT_SPECS[key]
        class_name, slot = key
        report.append(
            f"{class_name} {slot} MEMBER={member} ROWS={stats['rows']} "
            f"NON_NULL={stats['nonnull']} NULL={stats['null']} "
            f"TYPED_RELATIONS={stats['typed_relations']} "
            f"UNIQUE_TARGETS={len(target_unique_sets[key])} "
            f"EXPECTED_NON_NULL={expected_nonnull} ALLOWED_TARGET_CLASSES={sorted(allowed)}"
        )
    report.extend([
        "",
        "SOFTCLASSPROPERTY_METACLASS_NEW_SLOT",
        f"SOFTCLASS_METACLASS_ROWS={soft_stats['rows']}",
        f"SOFTCLASS_METACLASS_NON_NULL={soft_stats['nonnull']}",
        f"SOFTCLASS_METACLASS_NULL={soft_stats['null']}",
        f"SOFTCLASS_METACLASS_TYPED_RELATIONS_ALREADY_PRESENT={existing_soft_meta_relations}",
        f"SOFTCLASS_METACLASS_RESOLVED_VIA_EXISTING_REGISTRY_OR_SDK_TYPE={soft_resolved}",
        f"SOFTCLASS_METACLASS_UNRESOLVED={soft_unresolved}",
        f"SOFTCLASS_METACLASS_UNIQUE_TARGETS={soft_meta_unique}",
        f"SOFTCLASS_METACLASS_OVERLAP_WITH_CLASSPROPERTY_METACLASS_TARGETS={class_meta_overlap}",
        f"SOFTCLASS_METACLASS_TARGET_CLASS_COUNTS={dict((k[2],v) for k,v in target_classes.items() if k[0]=='SoftClassProperty' and k[1]=='+0x78')!r}",
        f"SOFTCLASS_METACLASS_TARGET_ORIGIN_COUNTS={dict((str(k),v) for k,v in target_origin_counts.items() if k[0]=='SoftClassProperty' and k[1]=='+0x78')!r}",
        "SOFTCLASS_METACLASS_UNRESOLVED_SAMPLES=" + repr(unresolved_soft_samples),
        "",
        "TARGET_CLASS_DISTRIBUTIONS",
    ])
    for key, count in sorted(target_classes.items()):
        report.append(f"  {key!r}={count}")
    report.append("TARGET_ORIGIN_DISTRIBUTIONS")
    for key, count in sorted(target_origin_counts.items()):
        report.append(f"  {key!r}={count}")
    report.extend([
        "",
        f"CP61_FAILURE_ROWS={len(failures)}",
    ])
    for failure in failures:
        report.append("  FAILURE=" + repr(failure))
    report.extend([
        "",
        "SAFETY_AND_STAGE_GATES",
        "SQLITE_OPEN_MODE=READ_ONLY",
        "SQLITE_QUERY_ONLY=1",
        "CORE_READS=0",
        "NEW_CORE_CAPTURE=NO",
        "LIVE_PROCESS_ACCESS=NO",
        "IDA_ACCESS=NO",
        "GAME_MEMORY_WRITES=NO",
        "DATABASE_WRITES=NO",
        "FLAGS_MODIFIED=NO",
        "FPropertyLayoutValidated=NO",
        f"CP61_SOFTCLASS_METACLASS_STATUS={soft_status}",
        f"CP61_CONSISTENCY_STATUS={status}",
        f"CP61_STATUS={'REFERENCE_TARGET_MEMBER_AUDIT_COMPLETE' if status == 'PASS' and soft_status == 'RESOLVED' else 'DIAGNOSTIC_COMPLETE_WITH_UNRESOLVED_SOFTCLASS_METACLASS' if status == 'PASS' else 'AUDIT_FAILED'}",
    ])
    report_text = "\n".join(report) + "\n"
    Path(report_path).write_text(report_text, encoding="utf-8")
    print(f"CP61_CONSISTENCY_STATUS={status}")
    print(f"CP61_SOFTCLASS_METACLASS_STATUS={soft_status}")
    print(f"CP61_STATUS={'REFERENCE_TARGET_MEMBER_AUDIT_COMPLETE' if status == 'PASS' and soft_status == 'RESOLVED' else 'DIAGNOSTIC_COMPLETE_WITH_UNRESOLVED_SOFTCLASS_METACLASS' if status == 'PASS' else 'AUDIT_FAILED'}")
    print(f"CP61_FAILURE_ROWS={len(failures)}")
    print(f"SOFTCLASS_METACLASS_RESOLVED={soft_resolved}")
    print(f"SOFTCLASS_METACLASS_UNRESOLVED={soft_unresolved}")
    print(f"REPORT_BYTES={Path(report_path).stat().st_size}")
    print(f"REPORT_SHA256={sha256_file(Path(report_path))}")
    return 0 if status == "PASS" else 1


def build_target_for_test(registry_rows, type_rows):
    result = {}
    for row in registry_rows:
        add_target(result, row["target_address"], row, "CP37_REGISTRY_REFERENCE")
    for row in type_rows:
        add_target(result, row["address"], row, "CP37_SDK_TYPE")
    return result


def self_test():
    tests = 0
    require(parse_address("0x10") == 16, "hex address parser")
    tests += 1
    require(parse_address("16") == 16, "decimal address parser")
    tests += 1
    require(parse_address("0x0", allow_null=True) is None, "null address parser")
    tests += 1
    pointer = "0xABC"
    target = build_target_for_test(
        [{"target_address": pointer, "target_class": "Class", "target_name": "UObject",
          "target_kind": "UCLASS", "target_export_status": "REFLECTION_TYPE_EXPORTED"}],
        [],
    )
    require(target[0xABC]["target_class"] == "Class", "registry target lookup")
    tests += 1
    require(target[0xABC]["target_name"] == "UObject", "registry target name")
    tests += 1
    merged = build_target_for_test(
        [{"target_address": pointer, "target_class": "Class", "target_name": "UObject"}],
        [{"address": pointer, "object_class": "Class", "name": "UObject"}],
    )
    require(merged[0xABC]["origin"] == "REGISTRY_AND_SDK_TYPE", "registry+sdk type merge")
    tests += 1
    conflict_rejected = False
    try:
        build_target_for_test(
            [{"target_address": pointer, "target_class": "Class", "target_name": "UObject"}],
            [{"address": pointer, "object_class": "ScriptStruct", "name": "UObject"}],
        )
    except RuntimeError:
        conflict_rejected = True
    require(conflict_rejected, "conflicting target identities rejected")
    tests += 1
    metadata = {"candidate_pointer_values": {"+0x78": "0xABC"}}
    require(pointer_candidate(metadata, "+0x78", "fixture") == 0xABC, "candidate pointer extraction")
    tests += 1
    metadata_null = {"candidate_pointer_values": {"+0x70": "0x0"}}
    require(pointer_candidate(metadata_null, "+0x70", "fixture") is None, "null candidate extraction")
    tests += 1
    require(UCLASS_TARGETS == {"Class", "WidgetBlueprintGeneratedClass", "BlueprintGeneratedClass"},
            "UClass target family")
    tests += 1
    require(SLOT_SPECS[("ClassProperty", "+0x78")][0] == "MetaClass", "ClassProperty MetaClass member")
    tests += 1
    require(SLOT_SPECS[("SoftClassProperty", "+0x70")][0] == "PropertyClass", "SoftClassProperty inherited member")
    tests += 1
    require(UNMAPPED_CANDIDATE == ("SoftClassProperty", "+0x78"), "SoftClassProperty MetaClass candidate")
    tests += 1
    target_unique_sets, unresolved_soft_samples = new_audit_tracking()
    target_unique_sets[("Fixture", "+0x70")].add(0xABC)
    require(target_unique_sets[("Fixture", "+0x70")] == {0xABC},
            "audit target-unique accumulator initialization")
    require(unresolved_soft_samples == [], "audit unresolved-sample accumulator initialization")
    tests += 1
    print("CP61_SELF_TEST=PASS")
    print(f"CP61_SELF_TEST_CASES={tests}")
    print("CP61_SELF_TEST_NEGATIVE_CASES=1")
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["audit", "self-test"])
    parser.add_argument("--report")
    parser.add_argument("--tag", default="MANUAL")
    parser.add_argument("--cp37-db", default=str(DB_DEFAULT))
    args = parser.parse_args()
    if args.command == "self-test":
        return self_test()
    require(args.report, "--report is required for audit")
    path = Path(args.cp37_db).expanduser()
    require(path.is_file(), f"CP37 DB missing: {path}")
    require(path.stat().st_size == CP37_SIZE, f"CP37 DB size mismatch: {path.stat().st_size}")
    actual_sha = sha256_file(path)
    require(actual_sha == CP37_SHA256, f"CP37 DB SHA-256 mismatch: {actual_sha}")
    db = open_readonly(path)
    try:
        return audit_database(db, args.report, args.tag)
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
