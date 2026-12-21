#!/usr/bin/env python3
import argparse
import collections
import gzip
import hashlib
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

CP32_SIZE = 15_191_073
CP32_SHA = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP37_SIZE = 998_715_392
CP37_SHA = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP38_SIZE = 53_800_960
CP38_SHA = "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd"
CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
CP38_SCHEMA = "silver-palace-core-sdk-nested-ffield/1"
CP37_SIDECAR_SHA = "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673"
COUNTS = {"sdk_manifest": 1, "sdk_type": 40639, "sdk_chain": 32726, "sdk_alias": 53, "sdk_field": 132274, "total": 205693}
FIELD_COUNTS = {"sdk_type": 40639, "sdk_field": 132274, "sdk_property_ref": 234149}
NESTED_COUNTS = {"sdk_nested_ffield": 10784, "sdk_nested_ffield_relation": 10784}
SCALARS = {"+0x30_u32": "element_size_candidate", "+0x34_u32": "value_34_raw", "+0x38_u64": "flags_38_raw_candidate", "+0x40_u32": "value_40_raw", "+0x44_i32": "offset_internal_candidate"}
SLOT_NAMES = tuple(f"+0x{x:X}" for x in range(0x48, 0x90, 8))


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def verify(path, size, digest, label):
    require(path.is_file(), f"{label} missing: {path}")
    require(path.stat().st_size == size, f"{label} byte-size mismatch")
    actual = sha256(path)
    require(actual == digest, f"{label} SHA-256 mismatch: {actual}")
    return actual


def ro(path):
    require(path.is_file(), f"SQLite missing: {path}")
    uri = f"file:{quote(str(path.resolve()), safe='/')}?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1, "SQLite query_only not enabled")
    return db


def number(value):
    if value is None:
        return None
    if isinstance(value, bool) or isinstance(value, int):
        return int(value)
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return None
        return int(value, 16) if value.lower().startswith("0x") else int(value, 10)
    raise RuntimeError(f"Unsupported scalar type: {type(value).__name__}")


def top(counter, limit=8):
    return ", ".join(f"{k}:{v}" for k, v in counter.most_common(limit)) or "none"


def run(args):
    p32, p37, p38 = Path(args.cp32).expanduser(), Path(args.cp37_db).expanduser(), Path(args.cp38_db).expanduser()
    sha32 = verify(p32, CP32_SIZE, CP32_SHA, "CP32")
    sha37 = verify(p37, CP37_SIZE, CP37_SHA, "CP37 database")
    sha38 = verify(p38, CP38_SIZE, CP38_SHA, "CP38 database")
    db37, db38 = ro(p37), ro(p38)
    try:
        m37 = db37.execute("SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count FROM sdk_manifest WHERE singleton=1").fetchone()
        require(m37 == (CP37_SCHEMA, CP32_SHA, CP32_SIZE, 234149), f"CP37 manifest mismatch: {m37!r}")
        c37 = {t: db37.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in FIELD_COUNTS}
        require(c37 == FIELD_COUNTS, f"CP37 table counts mismatch: {c37!r}")
        m38 = db38.execute("SELECT schema_version,cp32_sha256,cp37_sha256,nested_field_count,nested_relation_count FROM sdk_nested_manifest WHERE singleton=1").fetchone()
        require(m38 == (CP38_SCHEMA, CP32_SHA, CP37_SIDECAR_SHA, 10784, 10784), f"CP38 manifest mismatch: {m38!r}")
        c38 = {t: db38.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in NESTED_COUNTS}
        require(c38 == NESTED_COUNTS, f"CP38 table counts mismatch: {c38!r}")

        type_sql = "SELECT name,object_class,source_category,super_struct_ref,source_metadata_json FROM sdk_type WHERE address=?"
        field_sql = "SELECT field_name,field_class,owner_type_ref,next_field_ref,element_size_candidate,value_34_raw,flags_38_raw_candidate,value_40_raw,offset_internal_candidate,source_metadata_json FROM sdk_field WHERE address=?"
        counts, classes, scalar = collections.Counter(), collections.Counter(), collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
        meta_keys, pointer_state, owner_fields, owner_ends = collections.Counter(), collections.Counter(), collections.Counter(), {}
        collectors, type_seen, field_seen = set(), 0, 0
        rank_last = -1
        with gzip.open(p32, "rt", encoding="utf-8", newline="") as f:
            for i, line in enumerate(f):
                require(line.endswith("\n") and line.strip(), f"Malformed CP32 JSONL row {i}")
                row = json.loads(line)
                kind = row.get("record_type")
                require(kind in COUNTS, f"Unexpected CP32 record type row {i}: {kind!r}")
                counts[kind] += 1
                rank = {"sdk_manifest": 0, "sdk_type": 1, "sdk_chain": 2, "sdk_alias": 3, "sdk_field": 4}[kind]
                require(rank >= rank_last, f"CP32 row order changed at {i}")
                rank_last = rank
                if kind == "sdk_manifest":
                    require(i == 0 and row.get("schema_version") == "silver-palace-core-sdk/1", "CP32 manifest/schema mismatch")
                    require(row.get("record_counts") == {"sdk_type": 40639, "sdk_chain": 32726, "sdk_alias": 53, "sdk_field": 132274, "total": 205693}, "CP32 manifest counts mismatch")
                    continue
                if kind == "sdk_type":
                    a, md = row["address"], row.get("source_metadata") or {}
                    got = db37.execute(type_sql, (a,)).fetchone()
                    require(got is not None, f"CP37 missing sdk_type {a}")
                    require(got[:4] == (row.get("name"), row.get("object_class"), row.get("source_category"), row.get("super_struct_ref")), f"CP32/CP37 type columns mismatch {a}")
                    require(json.loads(got[4]) == md, f"CP32/CP37 type metadata mismatch {a}")
                    if row.get("name") == "PropertyCollector":
                        collectors.add(a)
                    type_seen += 1
                    continue
                if kind != "sdk_field":
                    continue
                a, md = row["address"], row.get("source_metadata")
                require(isinstance(md, dict), f"CP32 source_metadata missing {a}")
                fc, name, owner, nxt = md.get("field_class"), md.get("name"), row.get("owner_type_ref"), row.get("next_field_ref")
                require(isinstance(fc, str) and fc, f"FFieldClass missing {a}")
                got = db37.execute(field_sql, (a,)).fetchone()
                require(got is not None, f"CP37 missing sdk_field {a}")
                require(got[:4] == (name, fc, owner, nxt), f"CP32/CP37 field columns mismatch {a}")
                require(json.loads(got[9]) == md, f"CP32/CP37 field metadata mismatch {a}")
                raw = md.get("candidate_scalar_values") or {}
                vals = {}
                for key, col in SCALARS.items():
                    v = number(raw.get(key))
                    dbv = number(got[{"element_size_candidate":4,"value_34_raw":5,"flags_38_raw_candidate":6,"value_40_raw":7,"offset_internal_candidate":8}[col]])
                    require(v == dbv, f"CP32/CP37 scalar mismatch {a} {key}")
                    vals[col] = v
                    scalar[fc][col]["<NULL>" if v is None else v] += 1
                classes[fc] += 1
                field_seen += 1
                for key in md:
                    meta_keys[(fc,key)] += 1
                pointers = md.get("candidate_pointer_values") or {}
                if isinstance(pointers, dict):
                    for slot, pointer in pointers.items():
                        if slot in SLOT_NAMES:
                            parsed = number(pointer)
                            pointer_state[(fc,slot,"NULL" if parsed in (None,0) else "NON_NULL")] += 1
                owner_fields[owner] += 1
                if vals["offset_internal_candidate"] is not None and vals["element_size_candidate"] is not None:
                    end = vals["offset_internal_candidate"] + vals["element_size_candidate"]
                    owner_ends[owner] = max(owner_ends.get(owner, -1), end)
        counts["total"] = sum(v for k,v in counts.items() if k != "total")
        require(dict(counts) == COUNTS, f"CP32 counts mismatch: {dict(counts)!r}")
        require(type_seen == 40639 and field_seen == 132274, f"CP32/CP37 compare incomplete: types={type_seen}, fields={field_seen}")
        require(len(collectors) == 1, f"PropertyCollector identity count changed: {len(collectors)}")
        collector = next(iter(collectors))
        require(owner_fields[collector] == 30, f"PropertyCollector canonical field count changed: {owner_fields[collector]}")

        owner_bounds, owner_exceptions = collections.Counter(), []
        for owner, end in owner_ends.items():
            info = db37.execute("SELECT name,properties_size_candidate FROM sdk_type WHERE address=?", (owner,)).fetchone()
            require(info is not None, f"Missing owner row {owner}")
            name, size = info
            if size is None:
                owner_bounds["NO_SIZE"] += 1
                owner_exceptions.append((owner,name,size,end,"NO_SIZE"))
            elif size >= end:
                owner_bounds["PASS"] += 1
            else:
                owner_bounds["FAIL"] += 1
                owner_exceptions.append((owner,name,size,end,"FAIL"))

        ref_matrix = db37.execute("""
            SELECT source_field_class,relation_kind,slot_offset,target_kind,
                   COALESCE(target_class,'<NULL>'),target_export_status,COUNT(*)
            FROM sdk_property_ref
            GROUP BY source_field_class,relation_kind,slot_offset,target_kind,
                     COALESCE(target_class,'<NULL>'),target_export_status
            ORDER BY source_field_class,relation_kind,slot_offset,target_kind,
                     COALESCE(target_class,'<NULL>'),target_export_status
        """).fetchall()
        relation_totals = collections.Counter(r[1] for r in ref_matrix for _ in range(r[6]))
        registry = collections.Counter()
        for fc, kind, slot, tk, tc, status, n in ref_matrix:
            if kind == "REGISTRY_TYPE_REFERENCE":
                registry[(fc,slot)] += n

        left = set(db37.execute("SELECT source_field_ref,slot_offset,target_address FROM sdk_property_ref WHERE relation_kind='NESTED_FFIELD_CHILD'"))
        right = set(db38.execute("SELECT parent_field_ref,slot_offset,nested_field_ref FROM sdk_nested_ffield_relation"))
        require(len(left) == 10784 and len(right) == 10784 and left == right,
                f"CP37/CP38 nested relation mismatch: left={len(left)} right={len(right)} diff={len(left.symmetric_difference(right))}")

        nested_rows = db38.execute("SELECT address,field_name,field_class,owner_parent_field_ref,owner_tag,source_metadata_json FROM sdk_nested_ffield ORDER BY field_class,address").fetchall()
        nested_hist, nested_scalar, nested_extension, byte_values, nested_samples = collections.Counter(), collections.defaultdict(lambda: collections.defaultdict(collections.Counter)), collections.Counter(), collections.defaultdict(collections.Counter), collections.defaultdict(list)
        for a,name,fc,parent,owner_tag,raw_md in nested_rows:
            require(owner_tag == 0, f"Nested FField Owner tag mismatch {a}")
            md = json.loads(raw_md)
            require(md.get("owner_parent_field_ref") == parent, f"Nested Owner parent metadata mismatch {a}")
            nested_hist[fc] += 1
            ext_status = md.get("extension_read_status") or "<MISSING>"
            raw_ext = md.get("raw_extension_0x30_to_0x8F_hex")
            nested_extension[(fc,ext_status,"RAW" if raw_ext else "NO_RAW")] += 1
            vals = md.get("candidate_scalar_values") or {}
            for col,key in (("+0x30","+0x30_i32"),("+0x34","+0x34_i32"),("+0x38","+0x38_u64_raw"),("+0x40","+0x40_u32"),("+0x44","+0x44_i32")):
                v = number(vals.get(key))
                nested_scalar[fc][col]["<NULL>" if v is None else v] += 1
            if raw_ext:
                raw = bytes.fromhex(raw_ext)
                require(len(raw) == 0x60, f"Nested raw extension wrong length {a}")
                if fc in ("BoolProperty","ByteProperty","EnumProperty","FieldPathProperty"):
                    for absolute in range(0x60,0x90):
                        byte_values[(fc,absolute)][raw[absolute-0x30]] += 1
            if fc in ("BoolProperty","ByteProperty","EnumProperty","FieldPathProperty") and len(nested_samples[fc]) < 8:
                nested_samples[fc].append((a,name,parent,vals, bool(raw_ext)))

        struct_rows = db37.execute("""
            SELECT f.address,f.field_name,f.element_size_candidate,t.properties_size_candidate,
                   r.target_address,r.target_name,r.target_class
            FROM sdk_property_ref r JOIN sdk_field f ON f.address=r.source_field_ref
            LEFT JOIN sdk_type t ON t.address=r.target_address
            WHERE r.relation_kind='REGISTRY_TYPE_REFERENCE'
              AND r.source_field_class='StructProperty' AND r.slot_offset='+0x70'
        """).fetchall()
        require(len(struct_rows) == 30440, f"StructProperty target-size rows changed: {len(struct_rows)}")
        struct_sizes, struct_diffs = collections.Counter(), []
        for row in struct_rows:
            size,target_size=row[2],row[3]
            if size is None or target_size is None: struct_sizes["MISSING"] += 1
            elif size == target_size: struct_sizes["EQUAL"] += 1
            elif size > target_size:
                struct_sizes["FIELD_GREATER"] += 1
                if len(struct_diffs)<30: struct_diffs.append(row)
            else:
                struct_sizes["FIELD_SMALLER"] += 1
                if len(struct_diffs)<30: struct_diffs.append(row)

        collector_rows = db37.execute("SELECT address,field_name,field_class,element_size_candidate,value_34_raw,flags_38_raw_candidate,value_40_raw,offset_internal_candidate FROM sdk_field WHERE owner_type_ref=? ORDER BY address", (collector,)).fetchall()
        require(len(collector_rows)==30, "PropertyCollector details did not return 30 fields")
        report = [
            "SILVER PALACE FFIELD/FPROPERTY OFFLINE RECONCILIATION — CP47",
            f"RUN_TAG={datetime.now().astimezone().strftime('%Y%m%d_%H%M%S_%z')}",
            "ROADMAP_ITEM=2_FField_FProperty", "MODE=OFFLINE_CP32_CP37_CP38_RECONCILIATION",
            f"CP32={p32} BYTES={CP32_SIZE} SHA256={sha32}",
            f"CP37_DB={p37} BYTES={CP37_SIZE} SHA256={sha37}",
            f"CP38_DB={p38} BYTES={CP38_SIZE} SHA256={sha38}",
            f"CP37_MANIFEST={m37!r} COUNTS={c37!r}", f"CP38_MANIFEST={m38!r} COUNTS={c38!r}",
            f"CP32_RECORD_COUNTS={dict(counts)!r}", f"CP32_TO_CP37_TYPES_MATCH={type_seen}/40639",
            f"CP32_TO_CP37_FULL_FIELD_METADATA_MATCH={field_seen}/132274", "",
            "PER_FFIELDCLASS_SCALAR_CANDIDATE_MATRIX",
        ]
        for fc in sorted(classes):
            report.append(f"{fc} COUNT={classes[fc]}")
            for col in SCALARS.values():
                report.append(f"  {col}={top(scalar[fc][col],10)}")
        report += ["", "POINTER_SLOT_NULL_NON_NULL_MATRIX"]
        report += [f"{fc} {slot} {state}={n}" for (fc,slot,state),n in sorted(pointer_state.items())]
        report += ["", "PROPERTYCOLLECTOR_EXCEPTION", f"OWNER={collector}", f"FIELD_COUNT={len(collector_rows)}"]
        report += [f"FIELD={row!r}" for row in collector_rows]
        report += ["", "OWNER_SIZE_BOUNDS_CANDIDATE", f"COUNTS={dict(owner_bounds)!r}", f"EXCEPTIONS={len(owner_exceptions)}"]
        report += [f"EXCEPTION={x!r}" for x in owner_exceptions[:100]]
        report += ["", "PROPERTY_REFERENCE_CLASS_SLOT_TARGET_MATRIX", "class | relation | slot | target_kind | target_class | export_status | count"]
        report += [" | ".join(str(v) for v in x) for x in ref_matrix]
        report += [f"RELATION_KIND_COUNTS={dict(relation_totals)!r}", "REGISTRY_REFERENCE_COUNTS="]
        report += [f"  {fc} {slot}={n}" for (fc,slot),n in sorted(registry.items())]
        report += ["", "STRUCTPROPERTY_ELEMENTSIZE_VS_TARGET_PROPERTIES_SIZE", f"ROWS={len(struct_rows)} COUNTS={dict(struct_sizes)!r}"]
        report += [f"DIFFERENCE={x!r}" for x in struct_diffs]
        report += ["", "CP37_CP38_NESTED_FIELD_RECONCILIATION", f"RELATIONS_EQUAL={len(left)} SYMMETRIC_DIFFERENCE=0", f"NESTED_FIELDCLASS_HISTOGRAM={dict(nested_hist)!r}", "EXTENSION_STATUS="]
        report += [f"  {k!r}={v}" for k,v in sorted(nested_extension.items())]
        report += ["NESTED_SCALAR_MATRIX="]
        for fc in sorted(nested_scalar):
            for col,counter in nested_scalar[fc].items(): report.append(f"  {fc} {col}={top(counter,10)}")
        report += ["SPECIAL_CLASS_SAMPLES="]
        report += [f"  {fc}={rows!r}" for fc,rows in sorted(nested_samples.items())]
        report += ["RAW_EXTENSION_BYTE_DISTRIBUTIONS_+0x60_TO_+0x8F="]
        report += [f"  {fc} +0x{off:X}={top(c,8)}" for (fc,off),c in sorted(byte_values.items())]
        report += ["", "METADATA_KEY_COVERAGE_BY_CLASS"]
        for (fc,key),n in sorted(meta_keys.items()): report.append(f"{fc} {key}={n}")
        report += ["", "FINITE_UNRESOLVED_QUESTIONS",
            "1. +0x30 is a strong ElementSize candidate; exact captured-build semantics/width and variable StructProperty/OptionalProperty cases remain to be established.",
            "2. +0x34 and +0x40 are zero-valued in the broad census; their roles are unknown. Do not assign ArrayDim or padding by analogy.",
            "3. +0x38 is a raw 64-bit candidate; bit frequencies are descriptive only. No CPF semantic names are promoted.",
            "4. +0x44 is an Offset_Internal candidate; validate signed width/bounds, retaining PropertyCollector's 30-field exception.",
            "5. PropertyCollector has been isolated above; explain its 30 zero-offset fields and owner-size candidate without forcing ordinary UStruct bounds.",
            "6. BoolProperty payload, including byte offset/mask/field mask, needs interpretation; CP38 byte distributions above are evidence, not names.",
            "7. ByteProperty/EnumProperty underlying storage and enum references need separate storage/type proof.",
            "8. Object/Class/Interface/Weak/Soft/Lazy slots are enumerated, but their exact member roles and class-constraint distinctions remain.",
            "9. StructProperty element-size/target-size differences need explanation; no rows are discarded.",
            "10. Array/Map/Set/Optional child FField identities and relationships are reconciled; exact container member semantics remain.",
            "11. Delegate and FieldPathProperty payload layouts remain unclassified where the evidence does not establish exact roles.",
            "12. +0x48/+0x50/+0x58/+0x60 links and owner +0x70/+0x78/+0x80/+0x88 heads remain neutral build-specific candidates.",
            "", "SCOPE", "CORE_READS=0", "LIVE_PROCESS_ACCESS=NO", "IDA_ACCESS=NO", "GAME_MEMORY_WRITES=NO",
            "SQLITE_OPEN_MODE=READ_ONLY", "SQLITE_QUERY_ONLY=1", "SEMANTIC_PROMOTIONS=0", "FPropertyLayoutValidated=NO",
            "CP47_STATUS=OFFLINE_RECONCILIATION_COMPLETE"]
        out = Path(args.report).expanduser()
        require(not out.exists(), f"Refusing to overwrite report: {out}")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(report)+"\n", encoding="utf-8")
        print("\n".join(report))
        print(f"REPORT_PATH={out}")
        print(f"REPORT_BYTES={out.stat().st_size}")
        print(f"REPORT_SHA256={sha256(out)}")
    finally:
        db37.close()
        db38.close()


def self_test():
    require(number("0x10") == 16 and number("16") == 16 and number(None) is None, "scalar parser self-test failed")
    require(len(SLOT_NAMES) == 9 and SLOT_NAMES[0] == "+0x48" and SLOT_NAMES[-1] == "+0x88", "slot matrix self-test failed")
    require(COUNTS["sdk_field"] == 132274 and NESTED_COUNTS["sdk_nested_ffield_relation"] == 10784, "population pin self-test failed")
    print("CP47_SELF_TEST=PASS")
    print("CP47_SELF_TEST_CASES=3")


def main():
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        return
    parser = argparse.ArgumentParser(description="Offline CP32/CP37/CP38 FField/FProperty reconciliation")
    sub = parser.add_subparsers(dest="command", required=True)
    audit = sub.add_parser("audit")
    audit.add_argument("--cp32", default="/tmp/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz")
    audit.add_argument("--cp37-db", default=str(Path.home()/"SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"))
    audit.add_argument("--cp38-db", default=str(Path.home()/"SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite"))
    audit.add_argument("--report", required=True)
    args = parser.parse_args()
    if args.command == "audit":
        run(args)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"CP47_ERROR={type(exc).__name__}: {exc}", file=sys.stderr)
        raise
