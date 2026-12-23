#!/usr/bin/env python3
from __future__ import annotations

import base64
import collections
import datetime as dt
import gzip
import hashlib
import json
import os
import pathlib
import sqlite3
import subprocess
import sys
import time

REPO = "skirkzhdimenya-source/neznay"
BRANCH = "main"
EXPECTED_J_BLOB = "2ede57ccf837a6f5d1c573ad6671acf51645057a"
KNOWN_ROOT_DUPLICATE = "SilverPalace_FFieldClass_Registration_Callback_Flow_CP77_20261223_090620_63079.txt"
KNOWN_ROOT_DUPLICATE_BLOB = "c628dec75007983065035ddc8c4024a05e53d310"
CP37_PATH = pathlib.Path.home() / "SilverPalace_SDK_Property_Navigator_CP37_20261221_093301.sqlite"
CP38_PATH = pathlib.Path.home() / "SilverPalace_SDK_Nested_FFields_CP38_20261221_095014.sqlite"
CP37_BYTES = 998715392
CP37_SHA256 = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP38_BYTES = 53800960
CP38_SHA256 = "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd"
CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
CP38_SCHEMA = "silver-palace-core-sdk-nested-ffield/1"
CP32_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP37_SIDECAR_SHA256 = "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673"
TAG = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S") + f"_{os.getpid()}"
HOME = pathlib.Path.home()
TMP = pathlib.Path("/tmp")
MODEL_DB = HOME / f"SilverPalace_SDK_FField_Layout_Model_CP80_{TAG}.sqlite"
MODEL_GZ = TMP / f"SilverPalace_SDK_FField_Layout_Model_CP80_{TAG}.jsonl.gz"
REPORT = TMP / f"SilverPalace_FField_Layout_Integration_CP80_{TAG}.txt"
TERMINAL = TMP / f"SilverPalace_FField_Layout_Integration_CP80_Terminal_{TAG}.txt"
RECEIPT = TMP / f"SilverPalace_FField_Layout_Integration_CP80_Finalization_{TAG}.txt"
EVENTS = []
ARCHIVE_RECORDS = []
CP37_EXPECTED = {
    "ArrayProperty":7033,"BoolProperty":20576,"ByteProperty":2068,"ClassProperty":746,
    "DelegateProperty":244,"DoubleProperty":3472,"EnumProperty":4858,"FieldPathProperty":12,
    "FloatProperty":17187,"Int16Property":40,"Int64Property":846,"Int8Property":56,
    "IntProperty":12552,"InterfaceProperty":124,"LazyObjectProperty":6,"MapProperty":1690,
    "MulticastInlineDelegateProperty":857,"MulticastSparseDelegateProperty":40,"NameProperty":3978,
    "ObjectProperty":18601,"OptionalProperty":35,"SetProperty":336,"SoftClassProperty":49,
    "SoftObjectProperty":433,"StrProperty":3830,"StructProperty":30440,"TextProperty":407,
    "UInt16Property":132,"UInt32Property":692,"UInt64Property":141,"WeakObjectProperty":793,
}
CP38_EXPECTED = {
    "BoolProperty":96,"ByteProperty":139,"ClassProperty":89,"DelegateProperty":3,"DoubleProperty":40,
    "EnumProperty":405,"FieldPathProperty":1,"FloatProperty":407,"Int64Property":107,"Int8Property":5,
    "IntProperty":1494,"InterfaceProperty":6,"NameProperty":677,"ObjectProperty":1710,
    "SoftClassProperty":7,"SoftObjectProperty":92,"StrProperty":635,"StructProperty":4667,
    "TextProperty":9,"UInt16Property":4,"UInt32Property":91,"UInt64Property":15,"WeakObjectProperty":85,
}
ALLOCATION_SIZE = {
    "NameProperty":0x70,"Int8Property":0x70,"Int16Property":0x70,"IntProperty":0x70,
    "Int64Property":0x70,"UInt16Property":0x70,"UInt32Property":0x70,"UInt64Property":0x70,
    "FloatProperty":0x70,"DoubleProperty":0x70,"StrProperty":0x70,"TextProperty":0x70,
    "FieldPathProperty":0x78,"BoolProperty":0x78,"ByteProperty":0x78,"DelegateProperty":0x78,
    "InterfaceProperty":0x78,"LazyObjectProperty":0x78,"MulticastInlineDelegateProperty":0x78,
    "MulticastSparseDelegateProperty":0x78,"ObjectProperty":0x78,"OptionalProperty":0x78,
    "SoftObjectProperty":0x78,"StructProperty":0x78,"WeakObjectProperty":0x78,
    "EnumProperty":0x80,"ArrayProperty":0x80,"ClassProperty":0x80,"SoftClassProperty":0x80,
    "SetProperty":0x90,"MapProperty":0xA0,
}
RESIDUAL = {
    ("BoolProperty","+0x78"):(118,118),("BoolProperty","+0x80"):(117,117),
    ("ByteProperty","+0x78"):(71,71),("ByteProperty","+0x80"):(49,49),
    ("EnumProperty","+0x80"):(28,28),("EnumProperty","+0x88"):(27,27),
    ("FloatProperty","+0x70"):(84,84),("FloatProperty","+0x78"):(81,81),
    ("IntProperty","+0x70"):(23,23),("IntProperty","+0x78"):(24,24),
    ("NameProperty","+0x70"):(1,1),("NameProperty","+0x78"):(1,1),
    ("ObjectProperty","+0x78"):(5,5),("ObjectProperty","+0x80"):(3,3),
    ("StructProperty","+0x78"):(134,134),("StructProperty","+0x80"):(125,125),
    ("TextProperty","+0x70"):(17,17),("TextProperty","+0x78"):(16,16),
}
CP37_COLUMNS = {
    "sdk_manifest":{"singleton","schema_version","source_sdk_sha256","source_sdk_bytes","property_reference_count"},
    "sdk_type":{"address","name","object_class","source_category","super_struct_ref","properties_size_candidate","source_metadata_json"},
    "sdk_field":{"address","field_name","field_class","owner_type_ref","next_field_ref","element_size_candidate","value_34_raw","flags_38_raw_candidate","value_40_raw","offset_internal_candidate","source_metadata_json"},
    "sdk_property_ref":{"id","source_field_ref","source_field_name","source_field_class","source_owner_type_ref","source_owner_type_name","slot_offset","relation_kind","target_address","target_kind","target_name","target_class","target_owner_ref","target_owner_relation","target_owner_ancestor_distance","target_export_status","validation_status","raw_target_status","evidence_basis_json"},
}
CP38_COLUMNS = {
    "sdk_nested_manifest":{"singleton","schema_version","cp32_sha256","cp37_sha256","nested_field_count","nested_relation_count"},
    "sdk_nested_ffield":{"address","field_name","field_class","owner_parent_field_ref","next_field_ref","owner_tag","name_match","source_metadata_json"},
    "sdk_nested_ffield_relation":{"parent_field_ref","slot_offset","nested_field_ref","parent_field_name","parent_field_class","nested_field_name","nested_field_class","name_rule_expected","name_rule_match","validation_status"},
}
CP37_TYPES = {
    "sdk_manifest":{"singleton":"INTEGER","schema_version":"TEXT","source_sdk_sha256":"TEXT","source_sdk_bytes":"INTEGER","property_reference_count":"INTEGER"},
    "sdk_type":{"address":"TEXT","name":"TEXT","object_class":"TEXT","source_category":"TEXT","super_struct_ref":"TEXT","properties_size_candidate":"INTEGER","source_metadata_json":"TEXT"},
    "sdk_field":{"address":"TEXT","field_name":"TEXT","field_class":"TEXT","owner_type_ref":"TEXT","next_field_ref":"TEXT","element_size_candidate":"INTEGER","value_34_raw":"INTEGER","flags_38_raw_candidate":"TEXT","value_40_raw":"INTEGER","offset_internal_candidate":"INTEGER","source_metadata_json":"TEXT"},
    "sdk_property_ref":{"id":"INTEGER","source_field_ref":"TEXT","source_field_name":"TEXT","source_field_class":"TEXT","source_owner_type_ref":"TEXT","source_owner_type_name":"TEXT","slot_offset":"TEXT","relation_kind":"TEXT","target_address":"TEXT","target_kind":"TEXT","target_name":"TEXT","target_class":"TEXT","target_owner_ref":"TEXT","target_owner_relation":"TEXT","target_owner_ancestor_distance":"INTEGER","target_export_status":"TEXT","validation_status":"TEXT","raw_target_status":"TEXT","evidence_basis_json":"TEXT"},
}
CP38_TYPES = {
    "sdk_nested_manifest":{"singleton":"INTEGER","schema_version":"TEXT","cp32_sha256":"TEXT","cp37_sha256":"TEXT","nested_field_count":"INTEGER","nested_relation_count":"INTEGER"},
    "sdk_nested_ffield":{"address":"TEXT","field_name":"TEXT","field_class":"TEXT","owner_parent_field_ref":"TEXT","next_field_ref":"TEXT","owner_tag":"INTEGER","name_match":"INTEGER","source_metadata_json":"TEXT"},
    "sdk_nested_ffield_relation":{"parent_field_ref":"TEXT","slot_offset":"TEXT","nested_field_ref":"TEXT","parent_field_name":"TEXT","parent_field_class":"TEXT","nested_field_name":"TEXT","nested_field_class":"TEXT","name_rule_expected":"TEXT","name_rule_match":"INTEGER","validation_status":"TEXT"},
}

def emit(value=""):
    line = str(value)
    print(line, flush=True)
    EVENTS.append(line)

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def sha256_file(path):
    h = hashlib.sha256()
    with pathlib.Path(path).open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()

def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()

def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()

def parse_uint(value, label):
    if isinstance(value,bool):
        raise RuntimeError(f"{label}: boolean is not an integer")
    if isinstance(value,int):
        result=value
    elif isinstance(value,str):
        s=value.strip()
        if not s:
            raise RuntimeError(f"{label}: empty value")
        try:
            result=int(s,0)
        except ValueError:
            result=int(s,16) if any(c in "abcdefABCDEF" for c in s) else int(s,10)
    else:
        raise RuntimeError(f"{label}: unsupported type {type(value).__name__}")
    require(result>=0,f"{label}: negative value")
    return result

def parse_int(value,label):
    if isinstance(value,bool):
        raise RuntimeError(f"{label}: boolean is not an integer")
    if isinstance(value,int):
        return value
    if isinstance(value,str):
        s=value.strip()
        if not s:
            raise RuntimeError(f"{label}: empty value")
        try:
            return int(s,0)
        except ValueError:
            return int(s,16) if any(ch in "abcdefABCDEF" for ch in s) else int(s,10)
    raise RuntimeError(f"{label}: unsupported type {type(value).__name__}")

def parse_pointer(value,label,allow_null=True):
    if value is None or value==0 or value=="0x0":
        if allow_null:
            return 0
        raise RuntimeError(f"{label}: NULL pointer")
    if isinstance(value,bool):
        raise RuntimeError(f"{label}: boolean pointer")
    if isinstance(value,int):
        result=value
    elif isinstance(value,str):
        result=int(value,16) if value.lower().startswith("0x") else int(value,10)
    else:
        raise RuntimeError(f"{label}: invalid pointer type {type(value).__name__}")
    require(0<result<=0xFFFFFFFFFFFFFFFF,f"{label}: pointer outside uint64")
    return result

def parse_metadata(value,label):
    def no_dupes(pairs):
        out={}
        for key,item in pairs:
            require(key not in out,f"{label}: duplicate JSON key {key!r}")
            out[key]=item
        return out
    result=json.loads(value,object_pairs_hook=no_dupes)
    require(isinstance(result,dict),f"{label}: source_metadata_json is not an object")
    return result

def validate_header(metadata,label,name_id,name_number,next_ref):
    raw=metadata.get("raw_field_header_hex")
    require(isinstance(raw,str) and len(raw)==96,f"{label}: raw_field_header_hex is not 0x30 bytes")
    try:
        data=bytes.fromhex(raw)
    except ValueError as exc:
        raise RuntimeError(f"{label}: malformed raw_field_header_hex: {exc}") from exc
    require(len(data)==0x30,f"{label}: raw header decoded to wrong length")
    vtable=int.from_bytes(data[0:8],"little")
    descriptor=int.from_bytes(data[8:16],"little")
    require(vtable!=0,f"{label}: null vtable in captured FField header")
    metadata_descriptor=parse_pointer(metadata.get("field_class_descriptor"),f"{label} FFieldClass descriptor",False)
    require(descriptor==metadata_descriptor,f"{label}: raw +0x08 descriptor disagrees with producer metadata")
    raw_next=int.from_bytes(data[0x18:0x20],"little")
    expected_next=parse_pointer(next_ref,f"{label} Next pointer")
    require(raw_next==expected_next,f"{label}: raw header +0x18 Next pointer mismatch")
    raw_name_id=int.from_bytes(data[0x20:0x24],"little")
    raw_name_number=int.from_bytes(data[0x24:0x28],"little")
    require(raw_name_id==name_id and raw_name_number==name_number,
            f"{label}: raw header +0x20 FName pair mismatch")
    flags=int.from_bytes(data[0x28:0x2C],"little")
    stored=metadata.get("field_flags_0x28_raw")
    require(stored is not None,f"{label}: missing +0x28 field flags")
    require(parse_uint(stored,f"{label} +0x28 flags")==flags,f"{label}: raw header +0x28 flags mismatch")
    return data,vtable,descriptor,flags

def scalar_record(metadata,kind,label):
    values=metadata.get("candidate_scalar_values")
    require(isinstance(values,dict),f"{label}: candidate_scalar_values is not an object")
    if kind=="canonical":
        keys=("+0x30_u32","+0x34_u32","+0x38_u64","+0x40_u32","+0x44_i32")
    else:
        keys=("+0x30_i32","+0x34_i32","+0x38_u64_raw","+0x40_u32","+0x44_i32")
    missing=[key for key in keys if key not in values]
    require(not missing,f"{label}: missing producer scalar keys {missing}")
    element=parse_int(values[keys[0]],f"{label} +0x30 ElementSize")
    value34=parse_int(values[keys[1]],f"{label} +0x34 raw")
    flags38=parse_uint(values[keys[2]],f"{label} +0x38 flags")
    value40=parse_uint(values[keys[3]],f"{label} +0x40 raw")
    offset44=parse_int(values[keys[4]],f"{label} +0x44 raw")
    require(element>0,f"{label}: +0x30 ElementSize candidate is not positive")
    require(value34==0,f"{label}: +0x34 differs from the CP63 all-zero population")
    require(value40==0,f"{label}: +0x40 differs from the CP63 all-zero population")
    require(flags38<=0xFFFFFFFFFFFFFFFF,f"{label}: +0x38 exceeds uint64")
    return element,value34,flags38,value40,offset44

def validate_owner_qword(raw_owner,expected_pointer,expected_tag,label):
    require(isinstance(raw_owner,int) and 0<=raw_owner<=0xFFFFFFFFFFFFFFFF,
            f"{label}: raw Owner outside uint64")
    require((raw_owner & 1)==expected_tag,
            f"{label}: Owner tag {(raw_owner & 1)} != expected {expected_tag}")
    normalized=raw_owner & ~1
    expected=parse_pointer(expected_pointer,f"{label} normalized Owner",False)
    require(normalized==expected,
            f"{label}: normalized Owner 0x{normalized:X} != expected 0x{expected:X}")
    return expected_tag

def validate_scalar_bytes(raw_extension,scalars,label):
    require(len(raw_extension)==0x60,f"{label}: raw extension must be 0x60 bytes")
    raw_values=(
        int.from_bytes(raw_extension[0x00:0x04],"little",signed=False),
        int.from_bytes(raw_extension[0x04:0x08],"little",signed=False),
        int.from_bytes(raw_extension[0x08:0x10],"little",signed=False),
        int.from_bytes(raw_extension[0x10:0x14],"little",signed=False),
        int.from_bytes(raw_extension[0x14:0x18],"little",signed=True),
    )
    require(raw_values==scalars,
            f"{label}: candidate_scalar_values disagree with raw extension bytes: {scalars!r} != {raw_values!r}")

def open_readonly(path,label,expected_bytes,expected_sha):
    path=pathlib.Path(path)
    require(path.is_file(),f"{label} database missing: {path}")
    size=path.stat().st_size
    require(size==expected_bytes,f"{label} byte-size mismatch: {size} != {expected_bytes}")
    digest=sha256_file(path)
    require(digest==expected_sha,f"{label} SHA-256 mismatch: {digest}")
    uri="file:"+str(path.resolve()).replace("?","%3F")+"?mode=ro"
    db=sqlite3.connect(uri,uri=True)
    db.row_factory=sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0]==1,f"{label} query_only is not enabled")
    integrity=db.execute("PRAGMA quick_check").fetchone()[0]
    require(integrity=="ok",f"{label} quick_check failed: {integrity}")
    return db,{"path":str(path),"bytes":size,"sha256":digest,"quick_check":integrity}

def validate_schema(db,expected,label,types):
    names={r["name"] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    require(set(expected).issubset(names),f"{label}: required tables missing: {sorted(set(expected)-names)}")
    for table,required_columns in expected.items():
        rows=db.execute(f"PRAGMA table_info({table})").fetchall()
        actual={r["name"] for r in rows}
        require(actual==required_columns,f"{label}.{table} columns differ: missing={sorted(required_columns-actual)} extra={sorted(actual-required_columns)}")
        actual_types={r["name"]:r["type"].upper() for r in rows}
        require(actual_types==types[table],f"{label}.{table} declared types differ: {actual_types!r}")

def validate_inputs():
    db37,id37=open_readonly(CP37_PATH,"CP37",CP37_BYTES,CP37_SHA256)
    db38,id38=open_readonly(CP38_PATH,"CP38",CP38_BYTES,CP38_SHA256)
    validate_schema(db37,CP37_COLUMNS,"CP37",CP37_TYPES)
    validate_schema(db38,CP38_COLUMNS,"CP38",CP38_TYPES)
    m37=db37.execute("SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count FROM sdk_manifest WHERE singleton=1").fetchone()
    require(m37 is not None,f"CP37 manifest missing")
    require(tuple(m37)==(CP37_SCHEMA,CP32_SHA256,15191073,234149),f"CP37 manifest mismatch: {tuple(m37)!r}")
    m38=db38.execute("SELECT schema_version,cp32_sha256,cp37_sha256,nested_field_count,nested_relation_count FROM sdk_nested_manifest WHERE singleton=1").fetchone()
    require(m38 is not None,f"CP38 manifest missing")
    require(tuple(m38)==(CP38_SCHEMA,CP32_SHA256,CP37_SIDECAR_SHA256,10784,10784),f"CP38 manifest mismatch: {tuple(m38)!r}")
    counts37={table:db37.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in ("sdk_type","sdk_field","sdk_property_ref")}
    counts38={table:db38.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in ("sdk_nested_ffield","sdk_nested_ffield_relation")}
    require(counts37=={"sdk_type":40639,"sdk_field":132274,"sdk_property_ref":234149},f"CP37 row counts mismatch: {counts37!r}")
    require(counts38=={"sdk_nested_ffield":10784,"sdk_nested_ffield_relation":10784},f"CP38 row counts mismatch: {counts38!r}")
    cp38_tables={r["name"] for r in db38.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    require(cp38_tables==set(CP38_COLUMNS),f"CP38 physical table set differs from producer contract: {sorted(cp38_tables)!r}")
    cp37_uri="file:"+str(CP37_PATH.resolve()).replace("?","%3F")+"?mode=ro"
    db38.execute("ATTACH DATABASE ? AS cp37",(cp37_uri,))
    attached={r["name"]:r["file"] for r in db38.execute("PRAGMA database_list")}
    require(attached.get("cp37")==str(CP37_PATH.resolve()),
            f"CP37 was not attached at the pinned read-only path: {attached!r}")
    attached_tables={r["name"] for r in db38.execute("SELECT name FROM cp37.sqlite_master WHERE type='table'")}
    require(set(CP37_COLUMNS).issubset(attached_tables),
            f"Attached CP37 tables missing: {sorted(set(CP37_COLUMNS)-attached_tables)!r}")
    require(db38.execute("PRAGMA query_only").fetchone()[0]==1,
            "Cross-database CP37/CP38 connection is not query-only")
    return db37,db38,id37,id38,counts37,counts38

def create_model_database(db37,db38,id37,id38):
    partial=pathlib.Path(str(MODEL_DB)+".partial")
    require(not MODEL_DB.exists(),f"Refusing to overwrite {MODEL_DB}")
    require(not partial.exists(),f"Refusing to overwrite {partial}")
    out=sqlite3.connect(partial)
    out.execute("PRAGMA journal_mode=DELETE")
    out.execute("PRAGMA synchronous=FULL")
    out.executescript("""
    CREATE TABLE layout_manifest(
      singleton INTEGER PRIMARY KEY CHECK(singleton=1),
      schema_version TEXT NOT NULL,
      cp37_path TEXT NOT NULL, cp37_bytes INTEGER NOT NULL, cp37_sha256 TEXT NOT NULL,
      cp38_path TEXT NOT NULL, cp38_bytes INTEGER NOT NULL, cp38_sha256 TEXT NOT NULL,
      canonical_field_count INTEGER NOT NULL, nested_field_count INTEGER NOT NULL,
      property_reference_count INTEGER NOT NULL, nested_relation_count INTEGER NOT NULL,
      allocation_class_count INTEGER NOT NULL, fproperty_layout_validated INTEGER NOT NULL,
      semantic_completeness TEXT NOT NULL
    );
    CREATE TABLE property_class_layout(
      field_class TEXT PRIMARY KEY, allocation_size INTEGER NOT NULL,
      allocation_size_hex TEXT NOT NULL, canonical_count INTEGER NOT NULL,
      nested_count INTEGER NOT NULL, total_count INTEGER NOT NULL,
      evidence TEXT NOT NULL
    ) WITHOUT ROWID;
    CREATE TABLE ffield_layout(
      address TEXT PRIMARY KEY, population TEXT NOT NULL,
      field_name TEXT NOT NULL, field_class TEXT NOT NULL,
      owner_ref TEXT NOT NULL, next_field_ref TEXT,
      owner_tag INTEGER, name_match INTEGER,
      vtable TEXT NOT NULL, field_class_descriptor TEXT NOT NULL,
      field_flags_0x28_raw TEXT NOT NULL,
      element_size_0x30 INTEGER NOT NULL, unknown_0x34_raw INTEGER NOT NULL,
      property_flags_0x38_raw TEXT NOT NULL, unknown_0x40_raw INTEGER NOT NULL,
      offset_0x44_raw_candidate INTEGER NOT NULL,
      allocation_size INTEGER NOT NULL, allocation_size_hex TEXT NOT NULL,
      raw_field_header_hex TEXT NOT NULL, unknown_header_tail_0x2C_raw_hex TEXT NOT NULL,
      raw_payload_within_allocation_hex TEXT NOT NULL,
      raw_payload_capture_bytes INTEGER NOT NULL, allocation_payload_bytes INTEGER NOT NULL,
      raw_payload_capture_status TEXT NOT NULL,
      source_table TEXT NOT NULL, source_metadata_json_sha256 TEXT NOT NULL
    ) WITHOUT ROWID;
    CREATE TABLE property_reference(
      id INTEGER PRIMARY KEY, source_field_ref TEXT NOT NULL,
      source_field_name TEXT, source_field_class TEXT NOT NULL,
      source_owner_type_ref TEXT NOT NULL, source_owner_type_name TEXT,
      slot_offset TEXT NOT NULL, relation_kind TEXT NOT NULL,
      target_address TEXT NOT NULL, target_kind TEXT NOT NULL,
      target_name TEXT, target_class TEXT, target_owner_ref TEXT,
      target_owner_relation TEXT, target_owner_ancestor_distance INTEGER,
      target_export_status TEXT NOT NULL, validation_status TEXT NOT NULL,
      raw_target_status TEXT NOT NULL, evidence_basis_json TEXT NOT NULL
    );
    CREATE TABLE nested_relation(
      parent_field_ref TEXT NOT NULL, slot_offset TEXT NOT NULL,
      nested_field_ref TEXT NOT NULL, parent_field_name TEXT NOT NULL,
      parent_field_class TEXT NOT NULL, nested_field_name TEXT NOT NULL,
      nested_field_class TEXT NOT NULL, name_rule_expected TEXT NOT NULL,
      name_rule_match INTEGER NOT NULL, validation_status TEXT NOT NULL,
      PRIMARY KEY(parent_field_ref,slot_offset)
    ) WITHOUT ROWID;
    CREATE TABLE member_semantics(
      offset TEXT NOT NULL, scope TEXT NOT NULL, interpretation TEXT NOT NULL,
      status TEXT NOT NULL, evidence TEXT NOT NULL,
      PRIMARY KEY(offset,scope)
    ) WITHOUT ROWID;
    CREATE TABLE residual_extent_audit(
      field_class TEXT NOT NULL, slot_offset TEXT NOT NULL,
      nonzero_rows INTEGER NOT NULL, unique_values INTEGER NOT NULL,
      allocation_size INTEGER NOT NULL, classification TEXT NOT NULL,
      PRIMARY KEY(field_class,slot_offset)
    ) WITHOUT ROWID;
    """)
    field_rows=[]
    cp37_classes=collections.Counter()
    cp38_classes=collections.Counter()
    descriptors=collections.defaultdict(set)
    residual_stats=collections.defaultdict(lambda:[0,set()])
    nested_residual_stats=collections.defaultdict(lambda:[0,set()])
    canonical_addresses=set()
    nested_addresses=set()
    common_values={"element":0,"unknown34_zero":0,"flags38":0,"unknown40_zero":0,"offset44":0}
    try:
        for row in db37.execute("""
          SELECT address,field_name,field_class,owner_type_ref,next_field_ref,
                 element_size_candidate,value_34_raw,flags_38_raw_candidate,
                 value_40_raw,offset_internal_candidate,source_metadata_json
          FROM sdk_field ORDER BY address
        """):
            address=row["address"]
            label=f"CP37 {address}"
            require(address not in canonical_addresses,f"Duplicate canonical FField address {address}")
            canonical_addresses.add(address)
            name=row["field_name"]
            field_class=row["field_class"]
            require(isinstance(name,str) and name,f"{label}: missing field name")
            require(field_class in ALLOCATION_SIZE,f"{label}: unknown property class {field_class!r}")
            meta=parse_metadata(row["source_metadata_json"],label)
            require(meta.get("name")==name and meta.get("field_class")==field_class,f"{label}: table/metadata identity mismatch")
            name_id=parse_uint(meta.get("name_entry_id"),f"{label} FName id")
            name_number=parse_uint(meta.get("name_number_raw"),f"{label} FName number")
            header,vtable,descriptor,field_flags=validate_header(meta,label,name_id,name_number,row["next_field_ref"])
            scalars=scalar_record(meta,"canonical",label)
            require(row["element_size_candidate"]==scalars[0] and row["value_34_raw"]==scalars[1]
                    and parse_uint(row["flags_38_raw_candidate"],f"{label} SQLite +0x38 flags")==scalars[2]
                    and row["value_40_raw"]==scalars[3] and row["offset_internal_candidate"]==scalars[4],
                    f"{label}: scalar JSON/SQLite mismatch")
            owner_raw=int.from_bytes(header[0x10:0x18],"little")
            owner_ref=parse_pointer(row["owner_type_ref"],f"{label} canonical Owner",False)
            validate_owner_qword(owner_raw,owner_ref,1,label)
            extension=meta.get("raw_extension_0x30_to_0x8F_hex")
            require(isinstance(extension,str) and len(extension)==192,f"{label}: raw extension is not the producer's 0x60-byte window")
            try:
                ext=bytes.fromhex(extension)
            except ValueError as exc:
                raise RuntimeError(f"{label}: malformed raw extension: {exc}") from exc
            require(meta.get("extension_read_status")=="OK",f"{label}: extension read status is not OK")
            require(meta.get("extension_read_window_bytes")==0x60,f"{label}: extension window length mismatch")
            validate_scalar_bytes(ext,scalars,label)
            allocation_payload_bytes=ALLOCATION_SIZE[field_class]-0x30
            payload_hex=extension[:allocation_payload_bytes*2]
            payload_capture_bytes=len(payload_hex)//2
            payload_capture_status="COMPLETE" if payload_capture_bytes==allocation_payload_bytes else "PARTIAL_CAPTURE"
            for (res_class,slot),(expected_rows,expected_unique) in RESIDUAL.items():
                if field_class==res_class:
                    off=int(slot,16)
                    value=int.from_bytes(ext[off-0x30:off-0x30+8],"little")
                    if value:
                        stat=residual_stats[(field_class,slot)]
                        stat[0]+=1
                        stat[1].add(value)
            common_values["element"]+=1
            common_values["unknown34_zero"]+=int(scalars[1]==0)
            common_values["flags38"]+=1
            common_values["unknown40_zero"]+=int(scalars[3]==0)
            common_values["offset44"]+=1
            cp37_classes[field_class]+=1
            descriptors[field_class].add(descriptor)
            field_rows.append((
                address,"CANONICAL",name,field_class,row["owner_type_ref"],row["next_field_ref"],
                1,None,f"0x{vtable:X}",f"0x{descriptor:X}",f"0x{field_flags:X}",
                scalars[0],scalars[1],f"0x{scalars[2]:X}",scalars[3],scalars[4],
                ALLOCATION_SIZE[field_class],f"0x{ALLOCATION_SIZE[field_class]:X}",
                meta["raw_field_header_hex"],header[0x2C:0x30].hex(),payload_hex,
                payload_capture_bytes,allocation_payload_bytes,payload_capture_status,"sdk_field",
                sha256_bytes(row["source_metadata_json"].encode("utf-8"))
            ))
        require(dict(cp37_classes)==CP37_EXPECTED,f"CP37 class histogram mismatch: {dict(cp37_classes)!r}")
        require(len(canonical_addresses)==132274,f"Canonical unique address count mismatch: {len(canonical_addresses)}")
        out.executemany("INSERT INTO ffield_layout VALUES("+",".join("?" for _ in range(26))+")",field_rows)
        del field_rows
        for row in db38.execute("""
          SELECT address,field_name,field_class,owner_parent_field_ref,next_field_ref,
                 owner_tag,name_match,source_metadata_json
          FROM sdk_nested_ffield ORDER BY address
        """):
            address=row["address"]
            label=f"CP38 {address}"
            require(address not in nested_addresses,f"Duplicate nested FField address {address}")
            nested_addresses.add(address)
            require(address not in canonical_addresses,f"Nested address overlaps canonical FField {address}")
            name=row["field_name"]
            field_class=row["field_class"]
            require(isinstance(name,str) and name,f"{label}: missing field name")
            require(field_class in ALLOCATION_SIZE,f"{label}: unknown property class {field_class!r}")
            meta=parse_metadata(row["source_metadata_json"],label)
            require(meta.get("address")==address and meta.get("field_name")==name and meta.get("field_class")==field_class,
                    f"{label}: table/metadata identity mismatch")
            require(meta.get("owner_parent_field_ref")==row["owner_parent_field_ref"],f"{label}: parent metadata mismatch")
            require(row["owner_tag"]==0 and meta.get("owner_tag")==0,f"{label}: nested Owner tag is not zero")
            owner_raw=int.from_bytes(bytes.fromhex(meta["raw_field_header_hex"])[0x10:0x18],"little")
            require(owner_raw==parse_pointer(meta.get("owner_raw"),f"{label} raw Owner",False),
                    f"{label}: raw Owner qword disagrees with producer metadata")
            validate_owner_qword(owner_raw,row["owner_parent_field_ref"],0,label)
            require(bool(row["name_match"])==bool(meta.get("parent_child_name_rule_match")),f"{label}: name-match metadata mismatch")
            name_id=parse_uint(meta.get("field_name_id"),f"{label} FName id")
            name_number=parse_uint(meta.get("field_name_number"),f"{label} FName number")
            header,vtable,descriptor,field_flags=validate_header(meta,label,name_id,name_number,row["next_field_ref"])
            scalars=scalar_record(meta,"nested",label)
            require(meta.get("extension_read_status")=="OK",f"{label}: extension read status is not OK")
            pointer_slots=meta.get("pointer_slots_raw")
            require(isinstance(pointer_slots,list),f"{label}: pointer_slots_raw is not a list")
            pointer_map={}
            for item in pointer_slots:
                require(isinstance(item,dict),f"{label}: malformed pointer slot item")
                slot=item.get("offset")
                require(isinstance(slot,str) and slot.startswith("+0x"),f"{label}: invalid pointer slot offset {slot!r}")
                require(slot not in pointer_map,f"{label}: duplicate pointer slot {slot}")
                pointer_map[slot]=item
            require(set(pointer_map)=={f"+0x{x:X}" for x in range(0x48,0x90,8)},f"{label}: pointer slot set differs from CP38 producer contract")
            raw_extension_hex=meta.get("raw_extension_0x30_to_0x8F_hex")
            require(isinstance(raw_extension_hex,str) and len(raw_extension_hex)==192,
                    f"{label}: raw extension is not the producer's 0x60-byte window")
            try:
                raw_extension=bytes.fromhex(raw_extension_hex)
            except ValueError as exc:
                raise RuntimeError(f"{label}: malformed raw extension hex: {exc}") from exc
            require(meta.get("extension_window_bytes")==0x60,
                    f"{label}: extension window byte count mismatch")
            validate_scalar_bytes(raw_extension,scalars,label)
            allocation_payload_bytes=ALLOCATION_SIZE[field_class]-0x30
            payload_hex=raw_extension_hex[:allocation_payload_bytes*2]
            payload_capture_bytes=len(payload_hex)//2
            payload_capture_status="COMPLETE" if payload_capture_bytes==allocation_payload_bytes else "PARTIAL_CAPTURE"
            for slot,item in pointer_map.items():
                slot_offset=int(slot[3:],16)
                raw_pointer=int.from_bytes(raw_extension[slot_offset-0x30:slot_offset-0x30+8],"little")
                saved_pointer=parse_pointer(item.get("address"),f"{label} {slot}")
                require(raw_pointer==saved_pointer,
                        f"{label}: pointer_slots_raw {slot} disagrees with raw extension bytes")
            for (res_class,slot),(expected_rows,expected_unique) in RESIDUAL.items():
                if field_class==res_class:
                    item=pointer_map[slot]
                    pointer=parse_pointer(item.get("address"),f"{label} {slot}")
                    if pointer:
                        stat=nested_residual_stats[(field_class,slot)]
                        stat[0]+=1
                        stat[1].add(pointer)
            cp38_classes[field_class]+=1
            descriptors[field_class].add(descriptor)
            common_values["element"]+=1
            common_values["unknown34_zero"]+=int(scalars[1]==0)
            common_values["flags38"]+=1
            common_values["unknown40_zero"]+=int(scalars[3]==0)
            common_values["offset44"]+=1
            field_rows=[(
                address,"NESTED",name,field_class,row["owner_parent_field_ref"],row["next_field_ref"],
                row["owner_tag"],int(bool(row["name_match"])),f"0x{vtable:X}",f"0x{descriptor:X}",
                f"0x{field_flags:X}",scalars[0],scalars[1],f"0x{scalars[2]:X}",scalars[3],scalars[4],
                ALLOCATION_SIZE[field_class],f"0x{ALLOCATION_SIZE[field_class]:X}",
                meta["raw_field_header_hex"],header[0x2C:0x30].hex(),payload_hex,
                payload_capture_bytes,allocation_payload_bytes,payload_capture_status,"sdk_nested_ffield",
                sha256_bytes(row["source_metadata_json"].encode("utf-8"))
            )]
            out.executemany("INSERT INTO ffield_layout VALUES("+",".join("?" for _ in range(26))+")",field_rows)
        require(dict(cp38_classes)==CP38_EXPECTED,f"CP38 class histogram mismatch: {dict(cp38_classes)!r}")
        require(len(nested_addresses)==10784,f"Nested unique address count mismatch: {len(nested_addresses)}")
        require(len(canonical_addresses|nested_addresses)==143058,f"Combined unique FField count mismatch: {len(canonical_addresses|nested_addresses)}")
        require(set(cp37_classes)==set(ALLOCATION_SIZE),f"CP37 class coverage mismatch: {sorted(set(ALLOCATION_SIZE)-set(cp37_classes))!r}")
        require(set(cp37_classes)|set(cp38_classes)==set(ALLOCATION_SIZE),f"Combined class coverage differs from 31 ConstructFn classes")
        require(all(len(descriptors[name])==1 for name in ALLOCATION_SIZE),f"FFieldClass descriptor identity is not stable within class")
        distinct_descriptor_count=len({next(iter(values)) for values in descriptors.values() if len(values)==1})
        require(distinct_descriptor_count==31,
                f"FFieldClass descriptor mapping is not one-to-one: {distinct_descriptor_count}/31 distinct descriptors")
        require(common_values["element"]==143058 and common_values["flags38"]==143058 and common_values["offset44"]==143058,
                f"Common scalar coverage mismatch: {common_values!r}")
        require(common_values["unknown34_zero"]==143058 and common_values["unknown40_zero"]==143058,
                f"CP63 zero-field population mismatch: {common_values!r}")
        for (field_class,slot),(expected_rows,expected_unique) in RESIDUAL.items():
            actual=residual_stats[(field_class,slot)]
            require(actual[0]==expected_rows and len(actual[1])==expected_unique,
                    f"CP70 residual raw values mismatch for {field_class} {slot}: rows={actual[0]} unique={len(actual[1])}, expected={(expected_rows,expected_unique)}")
            off=int(slot,16)
            size=ALLOCATION_SIZE[field_class]
            require(off>=size and off+8>size,f"Residual slot unexpectedly falls inside {field_class} allocation 0x{size:X} at {slot}")
            out.execute("INSERT INTO residual_extent_audit VALUES(?,?,?,?,?,?)",
                        (field_class,slot,actual[0],len(actual[1]),size,"OUTSIDE_OBJECT_EXTENT"))
        residual_total=sum(v[0] for v in residual_stats.values())
        residual_unique=sum(len(v[1]) for v in residual_stats.values())
        require(residual_total==924 and residual_unique==924,f"CP70 aggregate residual mismatch: {residual_total}/{residual_unique}")
        nested_nonzero_residuals={
            f"{field_class}|{slot}":stats[0]
            for (field_class,slot),stats in nested_residual_stats.items() if stats[0]
        }
        require(not nested_nonzero_residuals,
                f"CP70 nested residual slots were expected NULL: {nested_nonzero_residuals!r}")
        type_orphans=db37.execute("""
          SELECT COUNT(*) FROM sdk_field f LEFT JOIN sdk_type t ON t.address=f.owner_type_ref
          WHERE t.address IS NULL
        """).fetchone()[0]
        next_orphans=db37.execute("""
          SELECT COUNT(*) FROM sdk_field f LEFT JOIN sdk_field n ON n.address=f.next_field_ref
          WHERE f.next_field_ref IS NOT NULL AND n.address IS NULL
        """).fetchone()[0]
        require(type_orphans==0,f"Canonical Owner type orphans: {type_orphans}")
        require(next_orphans==0,f"Canonical Next FField orphans: {next_orphans}")
        next_owner_mismatches=db37.execute("""
          SELECT COUNT(*) FROM sdk_field f
          JOIN sdk_field n ON n.address=f.next_field_ref
          WHERE f.owner_type_ref!=n.owner_type_ref
        """).fetchone()[0]
        require(next_owner_mismatches==0,
                f"Canonical Next edges cross FField Owner types: {next_owner_mismatches}")
        nested_parent_orphans=db38.execute("""
          SELECT COUNT(*) FROM main.sdk_nested_ffield n
          LEFT JOIN cp37.sdk_field p ON p.address=n.owner_parent_field_ref
          WHERE p.address IS NULL
        """).fetchone()[0]
        require(nested_parent_orphans==0,f"Nested parent references outside CP37 canonical set: {nested_parent_orphans}")
        relation_mismatches=db38.execute("""
          SELECT COUNT(*) FROM main.sdk_nested_ffield_relation r
          LEFT JOIN cp37.sdk_field p ON p.address=r.parent_field_ref
          LEFT JOIN main.sdk_nested_ffield n ON n.address=r.nested_field_ref
          WHERE p.address IS NULL OR n.address IS NULL
             OR p.field_name!=r.parent_field_name OR p.field_class!=r.parent_field_class
             OR n.field_name!=r.nested_field_name OR n.field_class!=r.nested_field_class
             OR n.owner_parent_field_ref!=r.parent_field_ref
        """).fetchone()[0]
        require(relation_mismatches==0,f"Nested relation identity mismatches: {relation_mismatches}")
        ref_source_orphans=db37.execute("""
          SELECT COUNT(*) FROM sdk_property_ref r
          LEFT JOIN sdk_field f ON f.address=r.source_field_ref
          WHERE f.address IS NULL
        """).fetchone()[0]
        ref_owner_mismatches=db37.execute("""
          SELECT COUNT(*) FROM sdk_property_ref r
          JOIN sdk_field f ON f.address=r.source_field_ref
          WHERE r.source_field_class!=f.field_class OR r.source_owner_type_ref!=f.owner_type_ref
        """).fetchone()[0]
        require(ref_source_orphans==0,f"Property-reference source orphans: {ref_source_orphans}")
        require(ref_owner_mismatches==0,f"Property-reference source class/Owner mismatches: {ref_owner_mismatches}")
        relation_kind_counts={r["relation_kind"]:r["n"] for r in db37.execute(
          "SELECT relation_kind,COUNT(*) AS n FROM sdk_property_ref GROUP BY relation_kind"
        )}
        require(relation_kind_counts=={
          "NESTED_FFIELD_CHILD":10784,
          "PROPERTY_LINK_CANDIDATE":163847,
          "REGISTRY_TYPE_REFERENCE":59518
        },f"CP37 relation-kind populations mismatch: {relation_kind_counts!r}")
        nested_ref_missing=db38.execute("""
          SELECT COUNT(*) FROM cp37.sdk_property_ref p
          LEFT JOIN main.sdk_nested_ffield_relation n
            ON n.parent_field_ref=p.source_field_ref
           AND n.slot_offset=p.slot_offset
           AND n.nested_field_ref=p.target_address
          WHERE p.relation_kind='NESTED_FFIELD_CHILD' AND n.parent_field_ref IS NULL
        """).fetchone()[0]
        nested_relation_missing=db38.execute("""
          SELECT COUNT(*) FROM main.sdk_nested_ffield_relation n
          LEFT JOIN cp37.sdk_property_ref p
            ON p.source_field_ref=n.parent_field_ref
           AND p.slot_offset=n.slot_offset
           AND p.target_address=n.nested_field_ref
           AND p.relation_kind='NESTED_FFIELD_CHILD'
          WHERE p.id IS NULL
        """).fetchone()[0]
        require(nested_ref_missing==0 and nested_relation_missing==0,
                f"CP37/CP38 nested relation sets differ: missing_in_CP38={nested_ref_missing}, missing_in_CP37={nested_relation_missing}")
        ref_slot_out_of_bounds=0
        for row in db37.execute("SELECT source_field_class,slot_offset FROM sdk_property_ref"):
            require(row["source_field_class"] in ALLOCATION_SIZE,
                    f"Reference has unknown source class {row['source_field_class']!r}")
            require(isinstance(row["slot_offset"],str) and row["slot_offset"].startswith("+0x"),
                    f"Malformed property-reference slot {row['slot_offset']!r}")
            slot=int(row["slot_offset"][3:],16)
            if slot+8>ALLOCATION_SIZE[row["source_field_class"]]:
                ref_slot_out_of_bounds+=1
        require(ref_slot_out_of_bounds==0,
                f"Property-reference qwords outside object allocations: {ref_slot_out_of_bounds}")
        nested_slot_out_of_bounds=0
        for row in db38.execute("SELECT parent_field_class,slot_offset FROM sdk_nested_ffield_relation"):
            require(row["parent_field_class"] in ALLOCATION_SIZE,
                    f"Nested relation has unknown parent class {row['parent_field_class']!r}")
            slot=int(row["slot_offset"][3:],16)
            if slot+8>ALLOCATION_SIZE[row["parent_field_class"]]:
                nested_slot_out_of_bounds+=1
        require(nested_slot_out_of_bounds==0,
                f"Nested relation qwords outside parent object allocations: {nested_slot_out_of_bounds}")
        ffield_target_orphans=db38.execute("""
          SELECT COUNT(*) FROM cp37.sdk_property_ref p
          LEFT JOIN cp37.sdk_field f ON f.address=p.target_address
          LEFT JOIN main.sdk_nested_ffield n ON n.address=p.target_address
          WHERE p.target_kind='FFIELD' AND f.address IS NULL AND n.address IS NULL
        """).fetchone()[0]
        require(ffield_target_orphans==0,
                f"Property-reference FField target orphans: {ffield_target_orphans}")
        for field_class,size in sorted(ALLOCATION_SIZE.items()):
            c=cp37_classes[field_class]
            n=cp38_classes[field_class]
            out.execute("INSERT INTO property_class_layout VALUES(?,?,?,?,?,?,?)",(
                field_class,size,f"0x{size:X}",c,n,c+n,
                "CP75 complete ConstructFn body; one sub_100FEB818 allocation call with W0=size and W1=0"
            ))
        copy_refs(db37,out)
        copy_nested_relations(db38,out)
        insert_semantics(out)
        out.execute("INSERT INTO layout_manifest VALUES(1,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(
            "silver-palace-core-sdk-ffield-layout/1",
            id37["path"],id37["bytes"],id37["sha256"],
            id38["path"],id38["bytes"],id38["sha256"],
            132274,10784,234149,10784,31,1,
            "PARTIAL_MEMBER_NAMING; RAW_UNKNOWN_FIELDS_PRESERVED"
        ))
        out.executescript("""
          CREATE INDEX idx_ffield_layout_name ON ffield_layout(field_name COLLATE NOCASE);
          CREATE INDEX idx_ffield_layout_class ON ffield_layout(field_class,population);
          CREATE INDEX idx_ffield_layout_owner ON ffield_layout(owner_ref);
          CREATE INDEX idx_property_reference_source ON property_reference(source_field_ref,slot_offset);
          CREATE INDEX idx_property_reference_target ON property_reference(target_address);
          CREATE INDEX idx_nested_relation_target ON nested_relation(nested_field_ref);
        """)
        out.commit()
        integrity=out.execute("PRAGMA integrity_check").fetchone()[0]
        require(integrity=="ok",f"Model database integrity_check failed: {integrity}")
        out_counts={
            "ffield_layout":out.execute("SELECT COUNT(*) FROM ffield_layout").fetchone()[0],
            "property_class_layout":out.execute("SELECT COUNT(*) FROM property_class_layout").fetchone()[0],
            "property_reference":out.execute("SELECT COUNT(*) FROM property_reference").fetchone()[0],
            "nested_relation":out.execute("SELECT COUNT(*) FROM nested_relation").fetchone()[0],
            "residual_extent_audit":out.execute("SELECT COUNT(*) FROM residual_extent_audit").fetchone()[0],
        }
        require(out_counts=={"ffield_layout":143058,"property_class_layout":31,"property_reference":234149,
                             "nested_relation":10784,"residual_extent_audit":18},
                f"Model database count mismatch: {out_counts!r}")
    finally:
        out.close()
    partial.replace(MODEL_DB)
    return {
        "canonical":dict(sorted(cp37_classes.items())),
        "nested":dict(sorted(cp38_classes.items())),
        "common":common_values,
        "residual_rows":residual_total,
        "residual_unique":residual_unique,
        "counts":out_counts,
        "descriptor_classes":distinct_descriptor_count,
        "type_orphans":type_orphans,
        "next_orphans":next_orphans,
        "next_owner_mismatches":next_owner_mismatches,
        "nested_parent_orphans":nested_parent_orphans,
        "relation_mismatches":relation_mismatches,
        "ref_source_orphans":ref_source_orphans,
        "ref_owner_mismatches":ref_owner_mismatches,
        "ffield_target_orphans":ffield_target_orphans,
        "ref_slot_out_of_bounds":ref_slot_out_of_bounds,
        "nested_slot_out_of_bounds":nested_slot_out_of_bounds,
        "nested_ref_missing":nested_ref_missing,
        "nested_relation_missing":nested_relation_missing,
        "nested_nonzero_residuals":nested_nonzero_residuals,
        "model_integrity":integrity,
    }

def copy_refs(db37,out):
    expected=234149
    count=0
    batch=[]
    cursor=db37.execute("""
      SELECT id,source_field_ref,source_field_name,source_field_class,source_owner_type_ref,
             source_owner_type_name,slot_offset,relation_kind,target_address,target_kind,
             target_name,target_class,target_owner_ref,target_owner_relation,
             target_owner_ancestor_distance,target_export_status,validation_status,
             raw_target_status,evidence_basis_json
      FROM sdk_property_ref ORDER BY id
    """)
    for row in cursor:
        evidence=json.loads(row["evidence_basis_json"])
        require(isinstance(evidence,list),f"CP37 property reference {row['id']} evidence is not a list")
        batch.append(tuple(row))
        count+=1
        if len(batch)>=5000:
            out.executemany("INSERT INTO property_reference VALUES("+",".join("?" for _ in range(19))+")",batch)
            batch.clear()
    if batch:
        out.executemany("INSERT INTO property_reference VALUES("+",".join("?" for _ in range(19))+")",batch)
    require(count==expected,f"CP37 property reference copy count mismatch: {count}")

def copy_nested_relations(db38,out):
    count=0
    batch=[]
    for row in db38.execute("""
      SELECT parent_field_ref,slot_offset,nested_field_ref,parent_field_name,parent_field_class,
             nested_field_name,nested_field_class,name_rule_expected,name_rule_match,validation_status
      FROM sdk_nested_ffield_relation ORDER BY parent_field_ref,slot_offset
    """):
        batch.append(tuple(row))
        count+=1
        if len(batch)>=5000:
            out.executemany("INSERT INTO nested_relation VALUES("+",".join("?" for _ in range(10))+")",batch)
            batch.clear()
    if batch:
        out.executemany("INSERT INTO nested_relation VALUES("+",".join("?" for _ in range(10))+")",batch)
    require(count==10784,f"CP38 nested relation copy count mismatch: {count}")

def insert_semantics(out):
    rows=[
      ("+0x00","FField","vtable pointer","CONFIRMED","CP37/CP38 raw 0x30-byte headers; pointer bytes [0x00,0x08)."),
      ("+0x08","FField","FFieldClass descriptor pointer","CONFIRMED","Raw header +0x08 matches producer descriptor for every field."),
      ("+0x10","FField","Owner / tagged FFieldVariant","CONFIRMED","Canonical Owner resolves to sdk_type; CP38 nested Owner tag 0 points to parent FField."),
      ("+0x18","FField","Next","CONFIRMED","CP37 canonical Next targets resolve within canonical population; CP38 stores exact raw Next."),
      ("+0x20","FField","FName pair","CONFIRMED","CP66 matched saved FName pairs against raw headers for 143,058/143,058 fields."),
      ("+0x28","FField","32-bit field flags","CONFIRMED","CP15 producer uses struct.unpack_from('<I', raw, 0x28); CP80 compares exactly the four bytes [0x28,0x2C)."),
      ("+0x2C","FField","unclassified 32-bit raw header tail","UNKNOWN_RAW","Bytes [0x2C,0x30) are preserved separately; no padding/member-name assumption is made."),
      ("+0x30","FProperty","ElementSize","CONFIRMED","CP58 reconciled 143,058/143,058 canonical and nested values."),
      ("+0x34","FProperty","unknown 32-bit value; zero in captured population","UNKNOWN_ZERO","CP63 falsified ArrayDim; do not label padding."),
      ("+0x38","FProperty","EPropertyFlags-compatible 64-bit mask","CONFIRMED_COMPATIBLE","CP59 reconciled captured masks; preserve 22 ReferenceParm context exceptions."),
      ("+0x40","FProperty","unknown 32-bit value; zero in captured population","UNKNOWN_ZERO","CP63 falsified RepIndex; do not label padding."),
      ("+0x44","FProperty","signed 32-bit raw value; Offset_Internal candidate","SUPPORTED_NOT_PROMOTED","CP64 owner-bound audit supports the candidate; exact member spelling not promoted."),
      ("+0x48..+0x60","FProperty","four property-link relation slots","RELATIONSHIPS_VALIDATED","CP53 typed FField targets and owner/SuperStruct lineage."),
      ("+0x68","FProperty","RepNotifyFunc FName","CONFIRMED_IN_CAPTURED_BUILD","CP66/CP67: 80/80 flagged fields map to one owner-scoped UFunction."),
      ("+0x70+","FProperty","concrete subclass payload","CLASS_SPECIFIC","CP50–CP68 payload audits; member-name confidence remains per-class."),
      ("ConstructFn","+0x30 of FFieldClass descriptor","allocation callback","CONFIRMED","CP73–CP79 write, registry, lookup and indirect dispatch evidence; 31/31 targets matched."),
      ("GetFieldSize","virtual method","not identified","NOT_IDENTIFIED","Separate from constructor allocation sizes; not required to assign object extents."),
      ("BoolProperty +0x70","BoolProperty","FieldSize/ByteOffset/ByteMask/FieldMask behavior","SUPPORTED_NOT_PROMOTED","CP65 behavioral model passes 20,672/20,672; C++ member names and physical declaration offset are not promoted."),
      ("ByteProperty +0x70","ByteProperty","UEnum target","TARGET_IDENTITY_VALIDATED","CP50/CP52 canonical and nested target identities; member label remains candidate."),
      ("StructProperty +0x70","StructProperty","UScriptStruct target","TARGET_IDENTITY_VALIDATED","CP53 30,440 exact target identities; member label Struct remains candidate."),
      ("FieldPathProperty +0x70","FieldPathProperty","FFieldClass descriptor","TARGET_IDENTITY_VALIDATED","CP57 all 12 rows and 3 descriptors; member label PropertyClass remains candidate."),
      ("ReferenceParm flags","UFunction parameter context","22 Parm+ConstParm+ReferenceParm rows without OutParm","PRESERVE_FOR_STAGE_3","CP60: 119 local/temp rows separated; 22 parameter-owner cases remain for UFunction context."),
      ("StructProperty extent","owner PropertiesSize vs ElementSize","one 200 vs 208 discrepancy","PRESERVED_EXCEPTION","CP53/CP68 exception remains explicit; no normalization."),
    ]
    out.executemany("INSERT INTO member_semantics VALUES(?,?,?,?,?)",rows)

def write_jsonl_model():
    require(not MODEL_GZ.exists(),f"Refusing to overwrite {MODEL_GZ}")
    db=sqlite3.connect(f"file:{MODEL_DB}?mode=ro",uri=True)
    db.row_factory=sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    manifest=dict(db.execute("SELECT * FROM layout_manifest WHERE singleton=1").fetchone())
    with MODEL_GZ.open("wb") as raw:
        with gzip.GzipFile(fileobj=raw,mode="wb",compresslevel=6,mtime=0) as zipped:
            def write_record(obj):
                zipped.write((json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8"))
            write_record({"record_type":"sdk_ffield_layout_manifest",**manifest})
            for table,kind in [
                ("property_class_layout","sdk_property_class_layout"),
                ("ffield_layout","sdk_ffield_layout"),
                ("property_reference","sdk_property_ref"),
                ("nested_relation","sdk_nested_ffield_relation"),
                ("member_semantics","sdk_member_semantics"),
                ("residual_extent_audit","sdk_residual_extent_audit"),
            ]:
                for row in db.execute(f"SELECT * FROM {table}"):
                    write_record({"record_type":kind,**dict(row)})
    db.close()
    return {"path":str(MODEL_GZ),"bytes":MODEL_GZ.stat().st_size,"sha256":sha256_file(MODEL_GZ),"git_blob":git_blob(MODEL_GZ.read_bytes())}

def make_report(ids,counts,stats,model_info):
    db=sqlite3.connect(f"file:{MODEL_DB}?mode=ro",uri=True)
    db.row_factory=sqlite3.Row
    class_lines=[]
    for row in db.execute("SELECT field_class,allocation_size_hex,canonical_count,nested_count,total_count FROM property_class_layout ORDER BY field_class"):
        class_lines.append(f"{row['field_class']} size={row['allocation_size_hex']} canonical={row['canonical_count']} nested={row['nested_count']} total={row['total_count']}")
    semantics=[dict(r) for r in db.execute("SELECT offset,scope,interpretation,status,evidence FROM member_semantics ORDER BY scope,offset")]
    residual=[dict(r) for r in db.execute("SELECT field_class,slot_offset,nonzero_rows,unique_values,allocation_size,classification FROM residual_extent_audit ORDER BY field_class,slot_offset")]
    payload_coverage=dict(db.execute("SELECT raw_payload_capture_status,COUNT(*) FROM ffield_layout GROUP BY raw_payload_capture_status"))
    header_tail_distinct_values=db.execute(
        "SELECT COUNT(DISTINCT unknown_header_tail_0x2C_raw_hex) FROM ffield_layout"
    ).fetchone()[0]
    payload_partial_classes=[r["field_class"] for r in db.execute(
        "SELECT DISTINCT field_class FROM ffield_layout WHERE raw_payload_capture_status='PARTIAL_CAPTURE' ORDER BY field_class"
    )]
    db.close()
    lines=[
      "SILVER PALACE FFIELD/ FPROPERTY UNIFIED LAYOUT INTEGRATION — CP80",
      f"CP80_TAG={TAG}",
      "CP80_STATUS=COMPLETE",
      "MODE=OFFLINE_READ_ONLY_CP37_CP38_SQLITE_INTEGRATION",
      f"CP37_PATH={ids['cp37']['path']}",
      f"CP37_BYTES={ids['cp37']['bytes']}",
      f"CP37_SHA256={ids['cp37']['sha256']}",
      f"CP37_QUICK_CHECK={ids['cp37']['quick_check']}",
      f"CP38_PATH={ids['cp38']['path']}",
      f"CP38_BYTES={ids['cp38']['bytes']}",
      f"CP38_SHA256={ids['cp38']['sha256']}",
      f"CP38_QUICK_CHECK={ids['cp38']['quick_check']}",
      f"CP37_COUNTS={counts['cp37']!r}",
      f"CP38_COUNTS={counts['cp38']!r}",
      f"COMBINED_FFIELD_COUNT={stats['counts']['ffield_layout']}",
      f"CLASS_COVERAGE={stats['descriptor_classes']}/31",
      f"CANONICAL_OWNER_TYPE_ORPHANS={stats['type_orphans']}",
      f"CANONICAL_NEXT_ORPHANS={stats['next_orphans']}",
      f"CANONICAL_NEXT_OWNER_MISMATCHES={stats['next_owner_mismatches']}",
      f"NESTED_PARENT_ORPHANS={stats['nested_parent_orphans']}",
      f"NESTED_RELATION_IDENTITY_MISMATCHES={stats['relation_mismatches']}",
      f"PROPERTY_REFERENCE_SOURCE_ORPHANS={stats['ref_source_orphans']}",
      f"PROPERTY_REFERENCE_OWNER_MISMATCHES={stats['ref_owner_mismatches']}",
      f"PROPERTY_REFERENCE_FFIELD_TARGET_ORPHANS={stats['ffield_target_orphans']}",
      f"PROPERTY_REFERENCE_SLOT_OUT_OF_BOUNDS={stats['ref_slot_out_of_bounds']}",
      f"NESTED_SLOT_OUT_OF_BOUNDS={stats['nested_slot_out_of_bounds']}",
      f"CP37_CP38_NESTED_REFERENCE_SET_DIFF={stats['nested_ref_missing']}/{stats['nested_relation_missing']}",
      f"CP70_NESTED_RESIDUAL_NONZERO={stats['nested_nonzero_residuals']!r}",
      f"COMMON_SCALAR_COUNTS={stats['common']!r}",
      f"CP70_RESIDUAL_NONZERO_ROWS={stats['residual_rows']}",
      f"CP70_RESIDUAL_UNIQUE_VALUES={stats['residual_unique']}",
      "CP70_RESIDUAL_CLASSIFICATION=ALL_18_GROUPS_OUTSIDE_CONCRETE_OBJECT_ALLOCATION",
      f"MODEL_DATABASE={MODEL_DB}",
      f"MODEL_DATABASE_BYTES={MODEL_DB.stat().st_size}",
      f"MODEL_DATABASE_SHA256={sha256_file(MODEL_DB)}",
      f"MODEL_DATABASE_INTEGRITY={stats['model_integrity']}",
      f"MODEL_TABLE_COUNTS={stats['counts']!r}",
      f"RAW_PAYLOAD_CAPTURE_COVERAGE={payload_coverage!r}",
      f"RAW_PAYLOAD_PARTIAL_CLASSES={payload_partial_classes!r}",
      f"UNKNOWN_HEADER_TAIL_0x2C_DISTINCT_VALUES={header_tail_distinct_values}",
      f"MODEL_JSONL_GZIP={model_info['path']}",
      f"MODEL_JSONL_GZIP_BYTES={model_info['bytes']}",
      f"MODEL_JSONL_GZIP_SHA256={model_info['sha256']}",
      f"MODEL_JSONL_GIT_BLOB={model_info['git_blob']}",
      "",
      "31 CLASS ALLOCATION TABLE — CP75 COMPLETE CONSTRUCTFN BODIES",
      *class_lines,
      "",
      "18 RESIDUAL SLOT GROUPS — CP70 COUNTS RECHECKED AGAINST CP37 RAW EXTENSIONS",
      *[f"{r['field_class']} {r['slot_offset']} rows={r['nonzero_rows']} unique={r['unique_values']} allocation={r['allocation_size']} classification={r['classification']}" for r in residual],
      "",
      "SEMANTIC CONFIDENCE LEDGER",
      *[f"{r['scope']} {r['offset']}: {r['interpretation']} [{r['status']}] — {r['evidence']}" for r in semantics],
      "",
      "VALIDATION DECISION",
      "FField headers, tagged Owner pointers, Next/FName pairs, class descriptors, raw scalar bytes, allocation-truncated subclass payloads, per-class extents, CP37 references and CP38 nested relations were integrated from pinned producer databases.",
      "Unknown +0x34/+0x40 values remain raw UNKNOWN_ZERO slots; +0x44 remains an Offset_Internal candidate. No unknown slot is renamed to padding.",
      "Bool/Byte/Struct/FieldPath C++ member labels remain candidates where exact-build declaration names were not proven.",
      "22 ReferenceParm context cases and the one StructProperty 200-vs-208 extent exception remain explicit for later interpretation.",
      "GETFIELDSIZE_IDENTIFIED=NO; concrete object allocation sizes are independently identified from ConstructFn.",
      "FPropertyLayoutValidated=YES",
      "FPropertySemanticCompleteness=PARTIAL_WITH_EXPLICIT_UNKNOWN_FIELDS",
      "STAGE_2_STATUS=STRUCTURAL_LAYOUT_VALIDATED; SEMANTIC_CANDIDATES_PRESERVED",
      "STAGE_3_UFUNCTION=UNBLOCKED_BY_FPROPERTY_LAYOUT_GATE",
      "CORE_READS=NO",
      "LIVE_PROCESS_ACCESS=NO",
      "IDA_ACCESS=NO",
      "GAME_MEMORY_WRITES=NO",
      "INPUT_DATABASE_WRITES=NO",
      "NEW_CORE_CAPTURE=NO",
      "PROBE_EXIT_STATUS=0",
    ]
    REPORT.write_text("\n".join(lines)+"\n",encoding="utf-8")

def gh(args,label,check=True):
    proc=subprocess.run(["gh","api",*args],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60)
    if proc.returncode:
        error=proc.stderr.decode("utf-8","replace").strip()
        emit(f"{label}_EXIT={proc.returncode}")
        if error: emit(f"{label}_ERROR={error}")
        if check: raise RuntimeError(f"{label} failed: {error}")
        return None,proc.returncode,error
    return proc.stdout,0,""

def repo_state(label):
    root_raw,rc,error=gh([f"repos/{REPO}/contents?ref={BRANCH}"],label+"_ROOT",False)
    require(rc==0,f"{label}: cannot read repository root: {error}")
    j_raw,rc,error=gh([f"repos/{REPO}/contents/j.txt?ref={BRANCH}"],label+"_J_TXT",False)
    require(rc==0,f"{label}: cannot read j.txt: {error}")
    tree_raw,rc,error=gh([f"repos/{REPO}/git/trees/{BRANCH}?recursive=1"],label+"_TREE",False)
    require(rc==0,f"{label}: cannot read recursive tree: {error}")
    root=json.loads(root_raw)
    j=json.loads(j_raw)
    tree=json.loads(tree_raw)
    names=sorted(x["name"] for x in root)
    expected_a=["archive","j.txt"]
    expected_b=sorted([KNOWN_ROOT_DUPLICATE,"archive","j.txt"])
    require(names in (expected_a,expected_b),f"{label}: unexpected root entries {names!r}")
    require(j.get("sha")==EXPECTED_J_BLOB,f"{label}: j.txt blob changed: {j.get('sha')}")
    require(tree.get("truncated") is False,f"{label}: recursive tree is truncated")
    if KNOWN_ROOT_DUPLICATE in names:
        root_item=next(x for x in root if x["name"]==KNOWN_ROOT_DUPLICATE)
        require(root_item.get("sha")==KNOWN_ROOT_DUPLICATE_BLOB,f"{label}: known CP77 root copy changed")
        archived,rc,error=gh([f"repos/{REPO}/contents/archive/reports/probes/{KNOWN_ROOT_DUPLICATE}?ref={BRANCH}"],label+"_CP77_ARCHIVE_COPY",False)
        require(rc==0,f"{label}: canonical archived CP77 copy missing: {error}")
        require(json.loads(archived).get("sha")==KNOWN_ROOT_DUPLICATE_BLOB,f"{label}: CP77 root/archive copies differ")
    state={"root_entries":names,"j_txt_blob":j["sha"],"tree_entries":len(tree.get("tree",[]))}
    emit(f"{label}_ROOT_ENTRIES={names}")
    emit(f"{label}_J_TXT_BLOB={state['j_txt_blob']}")
    emit(f"{label}_TREE_ENTRIES={state['tree_entries']}")
    emit(f"{label}_TREE_TRUNCATED=false")
    emit(f"{label}_INVARIANTS=PASS")
    return state

def archive_file(path,remote,label):
    data=pathlib.Path(path).read_bytes()
    blob=git_blob(data)
    existence,rc,error=gh([f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],label+"_EXISTENCE",False)
    if rc==0:
        require(json.loads(existence).get("sha")==blob,f"{label}: existing remote path has different blob")
        raw,rc,error=gh(["-H","Accept: application/vnd.github.raw",f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],label+"_READBACK",False)
        require(rc==0 and raw==data,f"{label}: existing remote bytes differ")
        commit="ALREADY_PRESENT_IDENTICAL"
    else:
        require("404" in error,f"{label}: existence lookup failed unexpectedly: {error}")
        payload={"message":f"Archive CP80 {pathlib.Path(path).name}","content":base64.b64encode(data).decode("ascii"),"branch":BRANCH}
        payload_path=pathlib.Path("/tmp")/f"cp80_{label.lower()}_payload_{TAG}.json"
        payload_path.write_text(json.dumps(payload,separators=(",",":")),encoding="utf-8")
        uploaded,_,_=gh(["--method","PUT",f"repos/{REPO}/contents/{remote}","--input",str(payload_path)],label+"_UPLOAD",True)
        response=json.loads(uploaded)
        require(response.get("content",{}).get("sha")==blob,f"{label}: uploaded Git blob mismatch")
        raw=None
        error=""
        for attempt in range(1,6):
            raw,rc,error=gh(["-H","Accept: application/vnd.github.raw",f"repos/{REPO}/contents/{remote}?ref={BRANCH}"],label+f"_READBACK_{attempt}",False)
            if rc==0:
                break
            if "404" not in error:
                break
            if attempt<5:
                time.sleep(0.2)
        require(rc==0 and raw==data,f"{label}: byte-for-byte GitHub readback failed after retries: {error}")
        commit=response.get("commit",{}).get("sha","UNKNOWN")
    record={"path":remote,"blob":blob,"bytes":len(data),"sha256":sha256_bytes(data),"commit":commit}
    ARCHIVE_RECORDS.append(record)
    emit(f"{label}_ARCHIVE_PATH={remote}")
    emit(f"{label}_ARCHIVE_BLOB={blob}")
    emit(f"{label}_ARCHIVE_BYTES={len(data)}")
    emit(f"{label}_ARCHIVE_STATUS=VERIFIED")
    return record

def run_self_tests():
    require(parse_int(-4,"self-test signed int")==-4,"Self-test: signed int")
    require(validate_owner_qword(0x123456781,0x123456780,1,"self-test canonical Owner")==1,
            "Self-test: tagged UObject Owner")
    require(validate_owner_qword(0x123456780,0x123456780,0,"self-test nested Owner")==0,
            "Self-test: untagged parent FField Owner")
    header_fixture=bytearray(0x30)
    header_fixture[0x00:0x08]=(0x1234).to_bytes(8,"little")
    header_fixture[0x08:0x10]=(0x5678).to_bytes(8,"little")
    header_fixture[0x18:0x20]=(0).to_bytes(8,"little")
    header_fixture[0x20:0x24]=(77).to_bytes(4,"little")
    header_fixture[0x24:0x28]=(3).to_bytes(4,"little")
    header_fixture[0x28:0x2C]=(0xAABBCCDD).to_bytes(4,"little")
    header_fixture[0x2C:0x30]=(0x11223344).to_bytes(4,"little")
    validate_header({
        "raw_field_header_hex":header_fixture.hex(),
        "field_class_descriptor":"0x5678",
        "field_flags_0x28_raw":"0xAABBCCDD"
    },"self-test 32-bit flags",77,3,None)
    fixture=bytearray(0x60)
    fixture[0:4]=(4).to_bytes(4,"little")
    fixture[4:8]=(0).to_bytes(4,"little")
    fixture[8:16]=(0x1122334455667788).to_bytes(8,"little")
    fixture[16:20]=(0).to_bytes(4,"little")
    fixture[20:24]=(-12).to_bytes(4,"little",signed=True)
    validate_scalar_bytes(bytes(fixture),(4,0,0x1122334455667788,0,-12),"self-test scalars")
    require(len(ALLOCATION_SIZE)==31,"Self-test: expected 31 property allocation classes")
    require(sum(v[0] for v in RESIDUAL.values())==924,"Self-test: residual row total differs")
    for (field_class,slot),(rows,unique) in RESIDUAL.items():
        require(int(slot,16)>=ALLOCATION_SIZE[field_class],"Self-test: residual slot is inside object")
    for field_class,size in ALLOCATION_SIZE.items():
        require(size in (0x70,0x78,0x80,0x90,0xA0),f"Self-test: invalid allocation extent for {field_class}")
    require(len(CP37_EXPECTED)==31 and sum(CP37_EXPECTED.values())==132274,"Self-test: CP37 histogram")
    require(len(CP38_EXPECTED)==23 and sum(CP38_EXPECTED.values())==10784,"Self-test: CP38 histogram")
    target_db=sqlite3.connect(":memory:")
    target_db.execute("ATTACH DATABASE ':memory:' AS cp37")
    target_db.executescript("""
      CREATE TABLE cp37.sdk_property_ref(target_address TEXT NOT NULL,target_kind TEXT NOT NULL);
      CREATE TABLE cp37.sdk_field(address TEXT PRIMARY KEY);
      CREATE TABLE main.sdk_nested_ffield(address TEXT PRIMARY KEY);
    """)
    target_db.executemany("INSERT INTO cp37.sdk_property_ref VALUES(?,'FFIELD')",[
        ("0x75A041F50",),("0x75A1463B0",)
    ])
    target_db.execute("INSERT INTO cp37.sdk_property_ref VALUES(?,'UCLASS')",("0x78B695010",))
    target_db.execute("INSERT INTO cp37.sdk_field VALUES(?)",("0x75A041F50",))
    target_db.execute("INSERT INTO main.sdk_nested_ffield VALUES(?)",("0x75A1463B0",))
    target_query="""
      SELECT COUNT(*) FROM cp37.sdk_property_ref p
      LEFT JOIN cp37.sdk_field f ON f.address=p.target_address
      LEFT JOIN main.sdk_nested_ffield n ON n.address=p.target_address
      WHERE p.target_kind='FFIELD' AND f.address IS NULL AND n.address IS NULL
    """
    require(target_db.execute(target_query).fetchone()[0]==0,
            "Self-test: canonical and nested FField targets must resolve; UClass targets are excluded")
    target_db.execute("INSERT INTO cp37.sdk_property_ref VALUES(?,'FFIELD')",("0x75A1463B1",))
    require(target_db.execute(target_query).fetchone()[0]==1,
            "Self-test: an unmatched FField address must remain an orphan")
    target_db.close()
    emit("SELF_TESTS=PASS")
    emit("SELF_TESTS_SCOPE=CONSTANTS_OWNER_TAGGING_SCALAR_BYTES_BOUNDARIES_AND_CP37_CP38_FFIELD_TARGET_SQL_JOIN")

def main():
    before=repo_state("REPOSITORY_BEFORE")
    run_self_tests()
    db37=db38=None
    try:
        db37,db38,id37,id38,counts37,counts38=validate_inputs()
        emit(f"CP37_IDENTITY={id37!r}")
        emit(f"CP38_IDENTITY={id38!r}")
        stats=create_model_database(db37,db38,id37,id38)
        model_info=write_jsonl_model()
        ids={"cp37":id37,"cp38":id38}
        make_report(ids,{"cp37":counts37,"cp38":counts38},stats,model_info)
        emit(f"INTEGRATION_STATUS=COMPLETE")
        emit(f"FPropertyLayoutValidated=YES")
        emit(f"FPropertySemanticCompleteness=PARTIAL_WITH_EXPLICIT_UNKNOWN_FIELDS")
        emit(f"MODEL_DATABASE={MODEL_DB}")
        emit(f"MODEL_DATABASE_SHA256={sha256_file(MODEL_DB)}")
        emit(f"MODEL_JSONL_GZIP={MODEL_GZ}")
        emit(f"MODEL_JSONL_GZIP_SHA256={model_info['sha256']}")
        report_remote=f"archive/reports/probes/{REPORT.name}"
        model_remote=f"archive/data/{MODEL_GZ.name}"
        archive_file(MODEL_GZ,model_remote,"MODEL")
        archive_file(REPORT,report_remote,"REPORT")
        terminal_text="\n".join(EVENTS)+"\n"
        TERMINAL.write_text(terminal_text,encoding="utf-8")
        terminal_remote=f"archive/reports/probes/{TERMINAL.name}"
        archive_file(TERMINAL,terminal_remote,"TERMINAL")
        after=repo_state("REPOSITORY_AFTER")
        require(after["root_entries"]==before["root_entries"],"Repository root changed during CP80")
        require(after["j_txt_blob"]==before["j_txt_blob"],"j.txt changed during CP80")
        receipt_lines=[
          "SILVER PALACE CP80 FINALIZATION RECEIPT",
          f"CP80_TAG={TAG}",
          "CP80_STATUS=COMPLETE",
          f"MODEL_DATABASE={MODEL_DB}",
          f"MODEL_DATABASE_SHA256={sha256_file(MODEL_DB)}",
          f"MODEL_JSONL_ARCHIVE={model_remote}",
          f"REPORT_ARCHIVE={report_remote}",
          f"TERMINAL_ARCHIVE={terminal_remote}",
          *[f"ARCHIVE_RECORD={json.dumps(item,sort_keys=True)}" for item in ARCHIVE_RECORDS],
          f"REPOSITORY_ROOT_ENTRIES={after['root_entries']}",
          f"J_TXT_BLOB_UNCHANGED={after['j_txt_blob']}",
          "RECURSIVE_TREE_TRUNCATED=false",
          "FPropertyLayoutValidated=YES",
          "FPropertySemanticCompleteness=PARTIAL_WITH_EXPLICIT_UNKNOWN_FIELDS",
          "PROBE_EXIT_STATUS=0",
        ]
        RECEIPT.write_text("\n".join(receipt_lines)+"\n",encoding="utf-8")
        archive_file(RECEIPT,f"archive/reports/probes/{RECEIPT.name}","RECEIPT")
        final=repo_state("REPOSITORY_FINAL")
        require(final["root_entries"]==before["root_entries"] and final["j_txt_blob"]==before["j_txt_blob"],
                "Final repository invariants differ from pre-run state")
        emit("GITHUB_ARCHIVE_STATUS=SUCCESS")
        emit("PROBE_EXIT_STATUS=0")
        emit(f"REPORT_PATH={REPORT}")
        emit(f"TERMINAL_PATH={TERMINAL}")
        emit(f"RECEIPT_PATH={RECEIPT}")
    finally:
        if db37 is not None: db37.close()
        if db38 is not None: db38.close()

if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        pathlib.Path(str(MODEL_DB)+".partial").unlink(missing_ok=True)
        if MODEL_GZ.exists():
            MODEL_GZ.unlink()
        emit(f"CP80_STATUS=FAILED")
        emit(f"ERROR={type(exc).__name__}: {exc}")
        emit("FPropertyLayoutValidated=NO")
        emit("CORE_READS=NO")
        emit("IDA_ACCESS=NO")
        emit("LIVE_PROCESS_ACCESS=NO")
        failure_report=REPORT if not REPORT.exists() else pathlib.Path("/tmp")/f"SilverPalace_FField_Layout_Integration_CP80_FAILURE_{TAG}.txt"
        failure_report.write_text("\n".join(EVENTS)+"\n",encoding="utf-8")
        try:
            repo_state("REPOSITORY_FAILURE")
            archive_file(failure_report,f"archive/reports/probes/{failure_report.name}","FAILURE_REPORT")
        except Exception as archive_exc:
            emit(f"FAILURE_ARCHIVE_ERROR={type(archive_exc).__name__}: {archive_exc}")
        raise
