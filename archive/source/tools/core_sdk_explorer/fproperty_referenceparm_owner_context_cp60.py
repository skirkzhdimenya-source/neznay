#!/usr/bin/env python3
import argparse
import collections
import json
import pathlib
import sqlite3
import sys
import tempfile

import fproperty_flags_mask_reconciliation_cp59 as cp59

EXPECTED_CANONICAL_FIELDS = 132_274
EXPECTED_NESTED_FIELDS = 10_784
EXPECTED_TOTAL_FIELDS = EXPECTED_CANONICAL_FIELDS + EXPECTED_NESTED_FIELDS
EXPECTED_REFERENCEPARM_ROWS = 4_828
REQUIRED_FLAGS = {
    "CPF_Parm": 0x0000000000000080,
    "CPF_OutParm": 0x0000000000000100,
    "CPF_ReturnParm": 0x0000000000000400,
    "CPF_ReferenceParm": 0x0000000008000000,
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def validate_required_flags(name_to_value):
    for name, expected in REQUIRED_FLAGS.items():
        actual = name_to_value.get(name)
        require(actual == expected,
                f"Reference header flag mismatch for {name}: {actual!r} != 0x{expected:X}")
    return name_to_value


def parse_reference_flags_header(path):
    bit_to_name, name_to_value = cp59.parse_epropertyflags_header(path)
    validate_required_flags(name_to_value)
    return bit_to_name, name_to_value


def parse_metadata(raw, label):
    try:
        value = json.loads(raw)
    except Exception as exc:
        raise RuntimeError(f"{label}: malformed source_metadata_json: {exc}") from exc
    require(isinstance(value, dict), f"{label}: source metadata is not an object")
    return value


def scalar_candidate(metadata, keys):
    return cp59.get_candidate(metadata, keys)


def load_context_rows(db37, db38, expected_canonical=EXPECTED_CANONICAL_FIELDS,
                      expected_nested=EXPECTED_NESTED_FIELDS):
    rows = []
    seen = set()

    canonical_sql = """
        SELECT
            f.address, f.field_name, f.field_class, f.owner_type_ref,
            f.flags_38_raw_candidate, f.source_metadata_json,
            t.name AS owner_name, t.object_class AS owner_class,
            t.source_category AS owner_source_category
        FROM sdk_field AS f
        LEFT JOIN sdk_type AS t ON t.address = f.owner_type_ref
        ORDER BY f.address
    """
    canonical_count = 0
    canonical_by_address = {}
    for raw in db37.execute(canonical_sql):
        address = raw["address"]
        require(address not in seen, f"Duplicate FField address: {address}")
        seen.add(address)
        require(raw["owner_type_ref"], f"CP37 {address}: Owner type ref is empty")
        require(raw["owner_name"] is not None and raw["owner_class"] is not None
                and raw["owner_source_category"] is not None,
                f"CP37 {address}: Owner type {raw['owner_type_ref']} did not resolve")
        require(raw["field_class"], f"CP37 {address}: FieldClass is empty")
        metadata = parse_metadata(raw["source_metadata_json"], f"CP37 {address}")
        stored_flags = cp59.parse_u64(raw["flags_38_raw_candidate"],
                                      f"CP37 {address} flags_38_raw_candidate")
        candidate = scalar_candidate(metadata, ["+0x38_u64", "+0x38_u64_raw"])
        if candidate is not None:
            candidate_flags = cp59.parse_u64(candidate, f"CP37 {address} metadata +0x38")
            require(candidate_flags == stored_flags,
                    f"CP37 {address}: flags column/metadata mismatch")
        row = {
            "address": address,
            "kind": "CANONICAL",
            "field_name": raw["field_name"],
            "field_class": raw["field_class"],
            "flags": stored_flags,
            "owner_ref": raw["owner_type_ref"],
            "owner_name": raw["owner_name"],
            "owner_class": raw["owner_class"],
            "owner_source_category": raw["owner_source_category"],
            "parent_address": None,
            "parent_field_name": None,
            "parent_field_class": None,
            "slot_offset": None,
        }
        rows.append(row)
        canonical_by_address[address] = row
        canonical_count += 1

    # CP38 is a separate SQLite database: resolve the nested Owner's parent
    # through the already-loaded CP37 canonical map, never by cross-DB SQL.
    nested_sql = """
        SELECT
            n.address, n.field_name, n.field_class,
            n.owner_parent_field_ref, n.owner_tag, n.source_metadata_json,
            r.parent_field_ref AS relation_parent_field_ref,
            r.slot_offset AS relation_slot_offset
        FROM sdk_nested_ffield AS n
        LEFT JOIN sdk_nested_ffield_relation AS r
          ON r.nested_field_ref = n.address
         AND r.parent_field_ref = n.owner_parent_field_ref
        ORDER BY n.address
    """
    nested_count = 0
    for raw in db38.execute(nested_sql):
        address = raw["address"]
        require(address not in seen, f"Canonical/nested FField address collision: {address}")
        seen.add(address)
        require(raw["owner_tag"] == 0, f"CP38 {address}: nested Owner tag is not zero")
        parent_ref = raw["owner_parent_field_ref"]
        require(parent_ref, f"CP38 {address}: parent Owner ref is empty")
        require(raw["relation_parent_field_ref"] == parent_ref,
                f"CP38 {address}: nested relation does not match Owner parent")
        parent = canonical_by_address.get(parent_ref)
        require(parent is not None,
                f"CP38 {address}: parent FField {parent_ref} did not resolve in CP37")
        require(parent["field_name"] is not None and parent["field_class"] is not None,
                f"CP38 {address}: parent FField identity is incomplete")
        require(parent["owner_ref"] and parent["owner_name"] is not None
                and parent["owner_class"] is not None
                and parent["owner_source_category"] is not None,
                f"CP38 {address}: parent Owner type did not resolve")
        require(raw["field_class"], f"CP38 {address}: FieldClass is empty")
        metadata = parse_metadata(raw["source_metadata_json"], f"CP38 {address}")
        candidate = scalar_candidate(metadata, ["+0x38_u64_raw", "+0x38_u64"])
        require(candidate is not None, f"CP38 {address}: +0x38 candidate missing")
        flags = cp59.parse_u64(candidate, f"CP38 {address} +0x38")
        rows.append({
            "address": address,
            "kind": "NESTED",
            "field_name": raw["field_name"],
            "field_class": raw["field_class"],
            "flags": flags,
            "owner_ref": parent["owner_ref"],
            "owner_name": parent["owner_name"],
            "owner_class": parent["owner_class"],
            "owner_source_category": parent["owner_source_category"],
            "parent_address": parent_ref,
            "parent_field_name": parent["field_name"],
            "parent_field_class": parent["field_class"],
            "slot_offset": raw["relation_slot_offset"],
        })
        nested_count += 1

    require(canonical_count == expected_canonical,
            f"CP37 canonical rows {canonical_count} != {expected_canonical}")
    require(nested_count == expected_nested,
            f"CP38 nested rows {nested_count} != {expected_nested}")
    require(len(rows) == expected_canonical + expected_nested,
            f"Combined rows {len(rows)} != expected total")
    return rows


def flag_state(flags, name_to_value):
    return {
        "parm": bool(flags & name_to_value["CPF_Parm"]),
        "out": bool(flags & name_to_value["CPF_OutParm"]),
        "return": bool(flags & name_to_value["CPF_ReturnParm"]),
        "reference": bool(flags & name_to_value["CPF_ReferenceParm"]),
    }


def parameter_contract_violations(state):
    violations = []
    if state["reference"] and not state["parm"]:
        violations.append("REFERENCE_WITHOUT_PARM")
    if state["reference"] and not state["out"]:
        violations.append("REFERENCE_WITHOUT_OUTPARM")
    if state["out"] and not state["parm"]:
        violations.append("OUTPARM_WITHOUT_PARM")
    if state["return"] and not state["parm"]:
        violations.append("RETURNPARM_WITHOUT_PARM")
    return violations


def combo_label(state):
    return (
        f"Parm={int(state['parm'])},OutParm={int(state['out'])},"
        f"ReturnParm={int(state['return'])}"
    )


def owner_group_key(row, state):
    return (
        row["kind"], row["owner_source_category"], row["owner_class"],
        row["owner_name"], row["owner_ref"], row["field_class"],
        int(state["parm"]), int(state["out"]), int(state["return"]),
        row["parent_address"] or "", row["parent_field_name"] or "",
        row["parent_field_class"] or "", row["slot_offset"] or "",
    )


def analyze_reference_rows(rows, name_to_value):
    reference_rows = []
    anomalies = []
    combo_counts = collections.Counter()
    kind_combo_counts = collections.Counter()
    class_combo_counts = collections.Counter()
    owner_groups = collections.Counter()
    anomaly_owner_groups = collections.Counter()
    kind_counts = collections.Counter()
    violation_counts = collections.Counter()

    for row in rows:
        state = flag_state(row["flags"], name_to_value)
        if not state["reference"]:
            continue
        reference_rows.append(row)
        combo = (int(state["parm"]), int(state["out"]), int(state["return"]))
        combo_counts[combo] += 1
        kind_combo_counts[(row["kind"],) + combo] += 1
        class_combo_counts[(row["field_class"],) + combo] += 1
        kind_counts[row["kind"]] += 1
        key = owner_group_key(row, state)
        owner_groups[key] += 1

        violations = parameter_contract_violations(state)
        if violations:
            violation_counts.update(violations)
            anomaly_owner_groups[key] += 1
            anomalies.append({
                "address": row["address"],
                "kind": row["kind"],
                "field_name": row["field_name"],
                "field_class": row["field_class"],
                "flags": f"0x{row['flags']:016X}",
                "owner_ref": row["owner_ref"],
                "owner_name": row["owner_name"],
                "owner_class": row["owner_class"],
                "owner_source_category": row["owner_source_category"],
                "combo": combo_label(state),
                "violations": violations,
                "parent_address": row["parent_address"],
                "parent_field_name": row["parent_field_name"],
                "parent_field_class": row["parent_field_class"],
                "slot_offset": row["slot_offset"],
            })

    return {
        "reference_rows": reference_rows,
        "anomalies": anomalies,
        "combo_counts": combo_counts,
        "kind_combo_counts": kind_combo_counts,
        "class_combo_counts": class_combo_counts,
        "owner_groups": owner_groups,
        "anomaly_owner_groups": anomaly_owner_groups,
        "kind_counts": kind_counts,
        "violation_counts": violation_counts,
    }


def tuple_json(key):
    return json.dumps(list(key), ensure_ascii=False, separators=(",", ":"))


def write_report(path, tag, counts37, counts38, rows, analysis, name_to_value):
    refs = analysis["reference_rows"]
    anomalies = analysis["anomalies"]
    total = len(refs)
    parm_missing = sum(1 for x in anomalies if "REFERENCE_WITHOUT_PARM" in x["violations"])
    out_missing = sum(1 for x in anomalies if "REFERENCE_WITHOUT_OUTPARM" in x["violations"])
    both_missing = sum(1 for x in anomalies if
                       "REFERENCE_WITHOUT_PARM" in x["violations"]
                       and "REFERENCE_WITHOUT_OUTPARM" in x["violations"])
    valid = total - len(anomalies)
    lines = [
        "SILVER PALACE FPROPERTY REFERENCEPARM OWNER / PARENT CONTEXT DIAGNOSTIC — CP60",
        f"CP60_TAG={tag}",
        "ROADMAP_ITEM=2_FField_FProperty",
        "SCOPE=CP37_CP38_SQLITE_READ_ONLY_NO_CORE_READS",
        "ENGINE_REFERENCE=UE5.4_OR_UE5.5_APPROXIMATE_USER_ESTIMATE_NOT_VERIFIED",
        f"CP37_COUNTS={counts37!r}",
        f"CP38_COUNTS={counts38!r}",
        f"CANONICAL_ROWS={EXPECTED_CANONICAL_FIELDS}",
        f"NESTED_ROWS={EXPECTED_NESTED_FIELDS}",
        f"TOTAL_FIELDS={len(rows)}",
        f"CPF_Parm=0x{name_to_value['CPF_Parm']:016X}",
        f"CPF_OutParm=0x{name_to_value['CPF_OutParm']:016X}",
        f"CPF_ReturnParm=0x{name_to_value['CPF_ReturnParm']:016X}",
        f"CPF_ReferenceParm=0x{name_to_value['CPF_ReferenceParm']:016X}",
        f"REFERENCEPARM_ROWS_EXACT={total}",
        f"REFERENCEPARM_ROWS_CP59_EXPECTED={EXPECTED_REFERENCEPARM_ROWS}",
        f"REFERENCEPARM_COUNT_MATCHES_CP59={str(total == EXPECTED_REFERENCEPARM_ROWS).upper()}",
        f"REFERENCEPARM_CONTRACT_VALID_ROWS={valid}",
        f"REFERENCEPARM_CONTRACT_ANOMALY_ROWS={len(anomalies)}",
        f"REFERENCEPARM_MISSING_PARM_ROWS={parm_missing}",
        f"REFERENCEPARM_MISSING_OUTPARM_ROWS={out_missing}",
        f"REFERENCEPARM_MISSING_BOTH_ROWS={both_missing}",
        f"REFERENCEPARM_BY_KIND={dict(analysis['kind_counts'])!r}",
        f"CONTRACT_VIOLATION_COUNTS={dict(analysis['violation_counts'])!r}",
        f"REFERENCEPARM_OWNER_GROUPS={len(analysis['owner_groups'])}",
        f"REFERENCEPARM_ANOMALY_OWNER_GROUPS={len(analysis['anomaly_owner_groups'])}",
        "",
        "REFERENCEPARM_FLAG_COMBINATIONS",
    ]
    for combo, count in sorted(analysis["combo_counts"].items()):
        lines.append(
            f"COMBO Parm={combo[0]} OutParm={combo[1]} ReturnParm={combo[2]} COUNT={count}"
        )
    lines.extend(["", "REFERENCEPARM_BY_KIND_AND_COMBINATION"])
    for key, count in sorted(analysis["kind_combo_counts"].items()):
        lines.append(
            f"KIND_COMBO kind={key[0]} Parm={key[1]} OutParm={key[2]} "
            f"ReturnParm={key[3]} COUNT={count}"
        )
    lines.extend(["", "REFERENCEPARM_BY_FIELDCLASS_AND_COMBINATION"])
    for key, count in sorted(analysis["class_combo_counts"].items()):
        lines.append(
            f"FIELDCLASS_COMBO class={key[0]} Parm={key[1]} OutParm={key[2]} "
            f"ReturnParm={key[3]} COUNT={count}"
        )
    lines.extend(["", "REFERENCEPARM_OWNER_CONTEXT_GROUPS"])
    for key, count in sorted(analysis["owner_groups"].items()):
        lines.append(f"OWNER_CONTEXT count={count} key={tuple_json(key)}")
    lines.extend(["", "REFERENCEPARM_ANOMALY_OWNER_CONTEXT_GROUPS"])
    for key, count in sorted(analysis["anomaly_owner_groups"].items()):
        lines.append(f"ANOMALY_OWNER_CONTEXT count={count} key={tuple_json(key)}")
    lines.extend(["", "REFERENCEPARM_ANOMALY_ROWS"])
    for row in sorted(anomalies, key=lambda x: (x["kind"], x["address"])):
        lines.append("ANOMALY_ROW " + json.dumps(row, ensure_ascii=False, sort_keys=True))
    lines.extend([
        "",
        "INTERPRETATION_BOUNDARY",
        "CP60 consumes only the pinned CP37/CP38 SQLite metadata and does not read the core.",
        "Canonical Owner context is sdk_field.owner_type_ref -> sdk_type.address.",
        "Nested Owner context is sdk_nested_ffield.owner_parent_field_ref -> canonical parent FField -> sdk_field.owner_type_ref -> sdk_type.",
        "CP38 relation parent/slot is cross-checked against the nested FField Owner pointer.",
        "The diagnostic reports the pinned header contract exactly; it does not suppress or reinterpret CPF_ReferenceParm.",
        "Owner grouping is contextual evidence, not proof of how the shipped game's fork constructs each property.",
        "No FProperty member offset is promoted; no UFunction or IDA work is started.",
        f"CP60_STATUS={'DIAGNOSTIC_COMPLETE_WITH_CONTRACT_ANOMALY' if anomalies else 'DIAGNOSTIC_COMPLETE_NO_CONTRACT_ANOMALY'}",
        f"CP60_CONSISTENCY_STATUS={'PASS' if total == EXPECTED_REFERENCEPARM_ROWS else 'FAIL'}",
        "FPropertyLayoutValidated=NO",
        "UFUNCTION_STAGE_STARTED=NO",
        "CORE_READS=0",
        "CORE_MODIFIED=NO",
        "NEW_CORE_CAPTURE=NO",
        "LIVE_PROCESS_ACCESS=NO",
        "IDA_ACCESS=NO",
        "GAME_MEMORY_WRITES=NO",
    ])
    pathlib.Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if total == EXPECTED_REFERENCEPARM_ROWS else 1


def run_audit(args):
    report_path = pathlib.Path(args.report).expanduser()
    require(not report_path.exists(), f"Refusing to overwrite report: {report_path}")
    sha37 = cp59.verify_input_file(args.cp37_db, cp59.CP37_BYTES, cp59.CP37_SHA256, "CP37 SQLite")
    sha38 = cp59.verify_input_file(args.cp38_db, cp59.CP38_BYTES, cp59.CP38_SHA256, "CP38 SQLite")
    db37 = cp59.open_readonly(args.cp37_db, "CP37")
    db38 = cp59.open_readonly(args.cp38_db, "CP38")
    try:
        counts37, counts38 = cp59.validate_manifest(db37, db38)
        bit_to_name, name_to_value = parse_reference_flags_header(args.header_file)
        rows = load_context_rows(db37, db38)
        analysis = analyze_reference_rows(rows, name_to_value)
        require(len(rows) == EXPECTED_TOTAL_FIELDS, "Total FField population mismatch")
        status = write_report(args.report, args.tag, counts37, counts38,
                              rows, analysis, name_to_value)
        print(f"CP37_SHA256={sha37}")
        print(f"CP38_SHA256={sha38}")
        print(f"REFERENCEPARM_ROWS_EXACT={len(analysis['reference_rows'])}")
        print(f"REFERENCEPARM_CONTRACT_ANOMALY_ROWS={len(analysis['anomalies'])}")
        print(f"REFERENCEPARM_VALID_ROWS={len(analysis['reference_rows']) - len(analysis['anomalies'])}")
        print(f"REFERENCEPARM_OWNER_GROUPS={len(analysis['owner_groups'])}")
        print(f"REFERENCEPARM_ANOMALY_OWNER_GROUPS={len(analysis['anomaly_owner_groups'])}")
        print(f"CP60_STATUS={'DIAGNOSTIC_COMPLETE_WITH_CONTRACT_ANOMALY' if analysis['anomalies'] else 'DIAGNOSTIC_COMPLETE_NO_CONTRACT_ANOMALY'}")
        print(f"CP60_CONSISTENCY_STATUS={'PASS' if status == 0 else 'FAIL'}")
        print(f"REPORT={report_path}")
        return status
    finally:
        db37.close()
        db38.close()


def self_test():
    tests = 0

    def check(condition, message):
        nonlocal tests
        require(condition, message)
        tests += 1

    def must_fail(fn, fragment):
        nonlocal tests
        try:
            fn()
        except RuntimeError as exc:
            require(fragment in str(exc), f"Unexpected failure: {exc}")
            tests += 1
            return
        raise RuntimeError(f"Expected failure containing {fragment!r}")

    check(validate_required_flags(REQUIRED_FLAGS) == REQUIRED_FLAGS,
          "Required flag values rejected")

    with tempfile.TemporaryDirectory() as temp:
        header = pathlib.Path(temp) / "ObjectMacros.h"
        header_entries = [
            "CPF_None = 0,",
            "CPF_Parm = 0x80,",
            "CPF_OutParm = 0x100,",
            "CPF_ReturnParm = 0x400,",
            "CPF_ReferenceParm = 0x8000000,",
        ]
        reserved_bits = {6, 7, 8, 10, 27}
        for bit in range(64):
            if bit in reserved_bits:
                continue
            if len(header_entries) >= 45:
                break
            header_entries.append(f"CPF_TestBit{bit:02d} = 0x{1 << bit:X},")
        require(len(header_entries) >= 45,
                "Unable to build a synthetic EPropertyFlags enum of 45 entries")
        header.write_text(
            "enum EPropertyFlags : uint64 {\\n"
            + "\\n".join(header_entries)
            + "\\n};\\n",
            encoding="utf-8",
        )
        bits, names = parse_reference_flags_header(header)
        check(len(names) >= 45,
              "Synthetic header does not meet the CP59 parser minimum enum size")
        check(names["CPF_ReferenceParm"] == REQUIRED_FLAGS["CPF_ReferenceParm"],
              "ReferenceParm header parse failed")
        check(bits[7] == "CPF_Parm" and bits[8] == "CPF_OutParm",
              "Parameter bits parsed incorrectly")

        bad_header = pathlib.Path(temp) / "BadObjectMacros.h"
        bad_text = header.read_text(encoding="utf-8").replace(
            "CPF_Parm = 0x80,", "CPF_Parm = 0x40,", 1
        )
        require(bad_text != header.read_text(encoding="utf-8"),
                "Bad-header self-test mutation did not change CPF_Parm")
        bad_header.write_text(bad_text, encoding="utf-8")
        must_fail(lambda: parse_reference_flags_header(bad_header), "flag mismatch")

    good = REQUIRED_FLAGS["CPF_ReferenceParm"] | REQUIRED_FLAGS["CPF_Parm"] | REQUIRED_FLAGS["CPF_OutParm"]
    ref_only = REQUIRED_FLAGS["CPF_ReferenceParm"]
    return_only = REQUIRED_FLAGS["CPF_ReturnParm"]
    good_state = flag_state(good, REQUIRED_FLAGS)
    bad_state = flag_state(ref_only, REQUIRED_FLAGS)
    check(parameter_contract_violations(good_state) == [], "Valid ReferenceParm combination failed")
    check(set(parameter_contract_violations(bad_state)) ==
          {"REFERENCE_WITHOUT_PARM", "REFERENCE_WITHOUT_OUTPARM"},
          "ReferenceParm-only violation classification failed")
    check("RETURNPARM_WITHOUT_PARM" in parameter_contract_violations(
        flag_state(return_only, REQUIRED_FLAGS)), "ReturnParm implication missed")
    check(combo_label(bad_state) == "Parm=0,OutParm=0,ReturnParm=0",
          "Flag combination label mismatch")

    db37 = sqlite3.connect(":memory:")
    db38 = sqlite3.connect(":memory:")
    db37.row_factory = sqlite3.Row
    db38.row_factory = sqlite3.Row
    db37.executescript("""
        CREATE TABLE sdk_type(address TEXT PRIMARY KEY,name TEXT,object_class TEXT,source_category TEXT);
        CREATE TABLE sdk_field(address TEXT PRIMARY KEY,field_name TEXT,field_class TEXT,owner_type_ref TEXT,
            flags_38_raw_candidate TEXT,source_metadata_json TEXT);
        INSERT INTO sdk_type VALUES('T1','BP_Test_C','Class','UCLASS');
        INSERT INTO sdk_type VALUES('T2','TestStruct','ScriptStruct','USCRIPTSTRUCT');
    """)
    db38.executescript("""
        CREATE TABLE sdk_nested_ffield(address TEXT PRIMARY KEY,field_name TEXT,field_class TEXT,
            owner_parent_field_ref TEXT,owner_tag INTEGER,source_metadata_json TEXT);
        CREATE TABLE sdk_nested_ffield_relation(parent_field_ref TEXT,slot_offset TEXT,nested_field_ref TEXT);
    """)
    db37.execute(
        "INSERT INTO sdk_field VALUES(?,?,?,?,?,?)",
        ("F1", "ValidRef", "ArrayProperty", "T1", hex(good),
         json.dumps({"candidate_scalar_values": {"+0x38_u64": hex(good)}})),
    )
    db37.execute(
        "INSERT INTO sdk_field VALUES(?,?,?,?,?,?)",
        ("F2", "BadRef", "ArrayProperty", "T2", hex(ref_only),
         json.dumps({"candidate_scalar_values": {"+0x38_u64": hex(ref_only)}})),
    )
    db37.execute(
        "INSERT INTO sdk_field VALUES(?,?,?,?,?,?)",
        ("P1", "Container", "MapProperty", "T1", "0",
         json.dumps({"candidate_scalar_values": {"+0x38_u64": "0"}})),
    )
    db38.execute(
        "INSERT INTO sdk_nested_ffield VALUES(?,?,?,?,?,?)",
        ("N1", "NestedRef", "StructProperty", "P1", 0,
         json.dumps({"candidate_scalar_values": {"+0x38_u64_raw": hex(good)}})),
    )
    db38.execute(
        "INSERT INTO sdk_nested_ffield_relation VALUES(?,?,?)",
        ("P1", "+0x70", "N1"),
    )
    test_rows = load_context_rows(db37, db38, expected_canonical=3, expected_nested=1)
    check(len(test_rows) == 4, "Context SQL did not return all fixture rows")
    nested = next(x for x in test_rows if x["kind"] == "NESTED")
    check(nested["parent_address"] == "P1" and nested["parent_field_name"] == "Container",
          "Nested parent context did not resolve")
    check(nested["owner_name"] == "BP_Test_C" and nested["slot_offset"] == "+0x70",
          "Nested owner/slot context did not resolve")
    analysis = analyze_reference_rows(test_rows, REQUIRED_FLAGS)
    check(len(analysis["reference_rows"]) == 3, "ReferenceParm exact population wrong")
    check(len(analysis["anomalies"]) == 1, "ReferenceParm anomaly population wrong")
    check(analysis["combo_counts"][(1, 1, 0)] == 2,
          "Valid combination aggregation wrong")
    check(analysis["combo_counts"][(0, 0, 0)] == 1,
          "Invalid combination aggregation wrong")
    check(analysis["kind_counts"]["NESTED"] == 1,
          "Nested population not separated")
    check(len(analysis["owner_groups"]) == 3,
          "Owner context grouping failed")
    check(len(analysis["anomaly_owner_groups"]) == 1,
          "Anomaly owner context grouping failed")

    must_fail(lambda: load_context_rows(db37, db38, expected_canonical=2, expected_nested=1),
              "CP37 canonical rows")
    db38.execute("DELETE FROM sdk_nested_ffield_relation")
    must_fail(lambda: load_context_rows(db37, db38, expected_canonical=3, expected_nested=1),
              "nested relation does not match")
    db38.execute(
        "INSERT INTO sdk_nested_ffield_relation VALUES(?,?,?)",
        ("P1", "+0x70", "N1"),
    )
    db38.execute("UPDATE sdk_nested_ffield SET owner_tag=1 WHERE address='N1'")
    must_fail(lambda: load_context_rows(db37, db38, expected_canonical=3, expected_nested=1),
              "Owner tag is not zero")
    db38.execute("UPDATE sdk_nested_ffield SET owner_tag=0 WHERE address='N1'")
    db37.execute("UPDATE sdk_field SET owner_type_ref='MISSING' WHERE address='F1'")
    must_fail(lambda: load_context_rows(db37, db38, expected_canonical=3, expected_nested=1),
              "Owner type")

    db37.close()
    db38.close()
    print("CP60_SELF_TEST=PASS")
    print(f"CP60_SELF_TEST_CASES={tests}")
    print("CP60_SELF_TEST_NEGATIVE_CASES=4")
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["audit", "self-test"])
    parser.add_argument("--report")
    parser.add_argument("--tag", default="MANUAL")
    parser.add_argument("--header-file")
    parser.add_argument("--cp37-db", default=str(cp59.CP37_PATH))
    parser.add_argument("--cp38-db", default=str(cp59.CP38_PATH))
    args = parser.parse_args()
    if args.command == "self-test":
        return self_test()
    require(args.report, "--report is required for audit")
    require(args.header_file, "--header-file is required for audit")
    return run_audit(args)


if __name__ == "__main__":
    raise SystemExit(main())
