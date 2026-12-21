#!/usr/bin/env python3
import argparse
import collections
import hashlib
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

CP37_SIZE = 998_715_392
CP37_SHA256 = "20ee889bd23dc36defddd5d37cb9d9f66ea2eeadb23d49e796c9bd949bafc3d0"
CP38_SIZE = 53_800_960
CP38_SHA256 = "17fb9412c030d3d2940f00ae5dddef712d26f6db6dc91044a70d147bed9540bd"
CP32_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
CP37_SIDECAR_SHA256 = "9b078f0c0a47219d079cbbeb06cfbbb248d43e216acbae96e6b964adad2bd673"
CP37_SCHEMA = "silver-palace-core-sdk-property-refs/1"
CP38_SCHEMA = "silver-palace-core-sdk-nested-ffield/1"
EXPECTED_CP37 = {"sdk_type": 40_639, "sdk_field": 132_274, "sdk_property_ref": 234_149}
EXPECTED_CP38 = {"sdk_nested_ffield": 10_784, "sdk_nested_ffield_relation": 10_784}
PROPERTY_COLLECTOR = "0x79136B9D0"
SLOTS = tuple(f"+0x{x:X}" for x in range(0x48, 0x90, 8))
LINK_SLOTS = ("+0x48", "+0x50", "+0x58", "+0x60")
REGISTRY_SLOTS = {
    "StructProperty": ("+0x70",), "ObjectProperty": ("+0x70",),
    "ClassProperty": ("+0x70", "+0x78"), "ByteProperty": ("+0x70",),
    "EnumProperty": ("+0x78",), "SoftObjectProperty": ("+0x70",),
    "SoftClassProperty": ("+0x70",), "WeakObjectProperty": ("+0x70",),
    "LazyObjectProperty": ("+0x70",), "DelegateProperty": ("+0x70",),
    "MulticastInlineDelegateProperty": ("+0x70",),
    "MulticastSparseDelegateProperty": ("+0x70",), "InterfaceProperty": ("+0x70",),
}
NESTED_SLOTS = {
    "ArrayProperty": ("+0x78",), "MapProperty": ("+0x70", "+0x78"),
    "SetProperty": ("+0x70",), "OptionalProperty": ("+0x70",),
}
ROLE_FOR_RELATION = {
    "PROPERTY_LINK_CANDIDATE": "FPROPERTY_LINK_CANDIDATE",
    "REGISTRY_TYPE_REFERENCE": "REGISTRY_TYPE_REFERENCE_CANDIDATE",
    "NESTED_FFIELD_CHILD": "NESTED_FFIELD_REFERENCE_CANDIDATE",
}
REGISTRY_TARGET_CLASSES = {
    ("StructProperty", "+0x70"): {"ScriptStruct", "UserDefinedStruct"},
    ("ObjectProperty", "+0x70"): {"Class", "WidgetBlueprintGeneratedClass", "BlueprintGeneratedClass"},
    ("ClassProperty", "+0x70"): {"Class"}, ("ClassProperty", "+0x78"): {"Class"},
    ("ByteProperty", "+0x70"): {"Enum", "UserDefinedEnum"},
    ("EnumProperty", "+0x78"): {"Enum"},
    ("SoftObjectProperty", "+0x70"): {"Class", "BlueprintGeneratedClass"},
    ("SoftClassProperty", "+0x70"): {"Class"},
    ("WeakObjectProperty", "+0x70"): {"Class"},
    ("LazyObjectProperty", "+0x70"): {"Class"},
    ("DelegateProperty", "+0x70"): {"DelegateFunction", "Function", "SparseDelegateFunction"},
    ("MulticastInlineDelegateProperty", "+0x70"): {"DelegateFunction", "Function"},
    ("MulticastSparseDelegateProperty", "+0x70"): {"SparseDelegateFunction"},
    ("InterfaceProperty", "+0x70"): {"Class", "BlueprintGeneratedClass"},
}
EXPECTED_NESTED = {
    ("ArrayProperty", "+0x78"): 7_033, ("MapProperty", "+0x70"): 1_690,
    ("MapProperty", "+0x78"): 1_690, ("SetProperty", "+0x70"): 336,
    ("OptionalProperty", "+0x70"): 35,
}
EXPECTED_NAME_MATCHES = {
    ("ArrayProperty", "+0x78"): 7_033, ("MapProperty", "+0x70"): 1_683,
    ("MapProperty", "+0x78"): 7, ("SetProperty", "+0x70"): 336,
    ("OptionalProperty", "+0x70"): 35,
}
EXPECTED_LINK_COUNTS = {
    "+0x48": (104_863, 27_411), "+0x50": (23_554, 108_720),
    "+0x58": (10_368, 121_906), "+0x60": (25_062, 107_212),
}
EXPECTED_REGISTRY_COUNTS = {
    ("ByteProperty", "+0x70"): (1_614, 454),
    ("ClassProperty", "+0x70"): (746, 0), ("ClassProperty", "+0x78"): (746, 0),
    ("DelegateProperty", "+0x70"): (244, 0), ("EnumProperty", "+0x78"): (4_858, 0),
    ("InterfaceProperty", "+0x70"): (124, 0), ("LazyObjectProperty", "+0x70"): (6, 0),
    ("MulticastInlineDelegateProperty", "+0x70"): (857, 0),
    ("MulticastSparseDelegateProperty", "+0x70"): (40, 0),
    ("ObjectProperty", "+0x70"): (18_568, 33),
    ("SoftClassProperty", "+0x70"): (49, 0), ("SoftObjectProperty", "+0x70"): (433, 0),
    ("StructProperty", "+0x70"): (30_440, 0), ("WeakObjectProperty", "+0x70"): (793, 0),
}
EXPECTED_RELATION_TOTALS = {"PROPERTY_LINK_CANDIDATE": 163_847, "REGISTRY_TYPE_REFERENCE": 59_518, "NESTED_FFIELD_CHILD": 10_784}
SCALAR_KEYS = {
    "+0x30": "+0x30_u32", "+0x34": "+0x34_u32",
    "+0x38": "+0x38_u64", "+0x40": "+0x40_u32",
    "+0x44": "+0x44_i32",
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def as_int(value):
    if value is None:
        return None
    if isinstance(value, bool):
        raise RuntimeError("Boolean encountered where integer expected")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return None
        return int(value, 16) if value.lower().startswith("0x") else int(value, 10)
    raise RuntimeError(f"Unsupported integer type: {type(value).__name__}")


def address(value, label="address", allow_null=False):
    if value is None or value == "0x0" or value == 0:
        if allow_null:
            return None
        raise RuntimeError(f"{label} is NULL")
    parsed = as_int(value)
    require(parsed is not None and 0 < parsed <= 0xFFFFFFFFFFFFFFFF, f"{label} outside uint64 address range")
    return parsed


def addr_text(value):
    return None if value is None else f"0x{value:X}"


def parse_json(value, label):
    result = json.loads(value) if isinstance(value, str) else value
    require(isinstance(result, dict), f"{label} must be a JSON object")
    return result


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_file(path, expected_size, expected_hash, label):
    require(path.is_file(), f"{label} missing: {path}")
    require(path.stat().st_size == expected_size, f"{label} byte size mismatch: {path.stat().st_size}")
    actual = sha256_file(path)
    require(actual == expected_hash, f"{label} SHA-256 mismatch: {actual}")
    return actual


def open_readonly(path, label):
    require(path.is_file(), f"{label} SQLite file missing: {path}")
    uri = f"file:{quote(str(path.resolve()), safe='/')}?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    require(db.execute("PRAGMA query_only").fetchone()[0] == 1, f"{label} query_only not enabled")
    return db


def verify_manifests(db37, db38):
    m37 = db37.execute("SELECT schema_version,source_sdk_sha256,source_sdk_bytes,property_reference_count FROM sdk_manifest WHERE singleton=1").fetchone()
    require(m37 is not None, "CP37 manifest missing")
    require(tuple(m37) == (CP37_SCHEMA, CP32_SHA256, 15_191_073, 234_149), f"CP37 manifest mismatch: {tuple(m37)!r}")
    c37 = {name: db37.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0] for name in EXPECTED_CP37}
    require(c37 == EXPECTED_CP37, f"CP37 counts mismatch: {c37!r}")
    m38 = db38.execute("SELECT schema_version,cp32_sha256,cp37_sha256,nested_field_count,nested_relation_count FROM sdk_nested_manifest WHERE singleton=1").fetchone()
    require(m38 is not None, "CP38 manifest missing")
    require(tuple(m38) == (CP38_SCHEMA, CP32_SHA256, CP37_SIDECAR_SHA256, 10_784, 10_784), f"CP38 manifest mismatch: {tuple(m38)!r}")
    c38 = {name: db38.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0] for name in EXPECTED_CP38}
    require(c38 == EXPECTED_CP38, f"CP38 counts mismatch: {c38!r}")
    return c37, c38


def scalar_value(metadata, slot):
    return as_int((metadata.get("candidate_scalar_values") or {}).get(SCALAR_KEYS[slot]))


def pointer_value(metadata, slot):
    values = metadata.get("candidate_pointer_values") or {}
    require(slot in values, f"candidate_pointer_values missing {slot} at {metadata.get('address')}")
    return address(values[slot], f"{metadata.get('address')} {slot}", allow_null=True)


def candidate_target(metadata, slot):
    items = metadata.get("candidate_pointer_targets") or []
    found = [item for item in items if isinstance(item, dict) and item.get("offset") == slot]
    require(len(found) <= 1, f"Duplicate candidate pointer target {metadata.get('address')} {slot}")
    return found[0] if found else None


def top_values(counter, limit=8):
    return ", ".join(f"{key}:{count}" for key, count in counter.most_common(limit)) or "none"


def record_class_counts(rows, key):
    result = collections.Counter(row[key] for row in rows)
    return dict(sorted(result.items()))

