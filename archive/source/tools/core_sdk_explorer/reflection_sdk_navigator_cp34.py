#!/usr/bin/env python3
import argparse
import gzip
import hashlib
import json
import os
import re
import shlex
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

SCHEMA_VERSION = "silver-palace-core-sdk/1"
EXPECTED_INPUT_BYTES = 15_191_073
EXPECTED_INPUT_SHA256 = "a2b7526b53b03c497dd2538e65c09ad53362883c933219f14fdc842308e39478"
EXPECTED_COUNTS = {
    "sdk_type": 40_639,
    "sdk_chain": 32_726,
    "sdk_alias": 53,
    "sdk_field": 132_274,
    "total": 205_693,
}
DEFAULT_INPUT = Path("/tmp/SilverPalace_SDK_Canonical_CP32_20261221_071015.jsonl.gz")
MAX_LIMIT = 500


class NavigatorError(RuntimeError):
    pass


def fail(message):
    raise NavigatorError(message)


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def json_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def pretty(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2)


def canonical_address(value):
    if value is None:
        return None
    if not isinstance(value, str) or re.fullmatch(r"0x[0-9A-Fa-f]+", value) is None:
        fail(f"Invalid SDK address: {value!r}")
    parsed = int(value[2:], 16)
    if parsed == 0:
        fail("Zero address is not a normalized SDK reference")
    return f"0x{parsed:X}"


def display(value):
    return "-" if value is None else str(value)


def shorten(value, width=52):
    text = display(value)
    if len(text) <= width:
        return text
    return text[:width - 3] + "..."


def pick_text(metadata, keys):
    for key in keys:
        value = metadata.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def create_schema(connection):
    connection.executescript("""
        PRAGMA journal_mode=DELETE;
        PRAGMA synchronous=FULL;
        PRAGMA foreign_keys=OFF;
        CREATE TABLE navigator_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        ) WITHOUT ROWID;
        CREATE TABLE sdk_manifest (
            singleton INTEGER PRIMARY KEY CHECK(singleton=1),
            record_json TEXT NOT NULL
        );
        CREATE TABLE sdk_type (
            address TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            name_lower TEXT NOT NULL,
            object_class TEXT NOT NULL,
            source_category TEXT NOT NULL,
            canonical_type_ref TEXT NOT NULL,
            alias_of TEXT,
            super_struct_ref TEXT,
            child_chain_ref TEXT,
            child_chain_role TEXT NOT NULL,
            source_metadata_json TEXT NOT NULL
        ) WITHOUT ROWID;
        CREATE TABLE sdk_chain (
            chain_ref TEXT PRIMARY KEY,
            canonical_owner_type_ref TEXT NOT NULL,
            source_type_refs_json TEXT NOT NULL,
            alias_type_refs_json TEXT NOT NULL,
            field_refs_json TEXT NOT NULL,
            field_count INTEGER NOT NULL,
            termination TEXT NOT NULL
        ) WITHOUT ROWID;
        CREATE TABLE sdk_alias (
            alias_type_ref TEXT PRIMARY KEY,
            canonical_type_ref TEXT NOT NULL,
            shared_chain_ref TEXT NOT NULL,
            alias_kind TEXT NOT NULL,
            alias_outer_ref TEXT NOT NULL,
            alias_outer_name TEXT NOT NULL,
            alias_outer_class TEXT NOT NULL
        ) WITHOUT ROWID;
        CREATE TABLE sdk_field (
            address TEXT PRIMARY KEY,
            owner_type_ref TEXT NOT NULL,
            owner_tag INTEGER NOT NULL,
            next_field_ref TEXT,
            field_name TEXT,
            field_class TEXT,
            source_metadata_json TEXT NOT NULL
        ) WITHOUT ROWID;
    """)


def create_indexes(connection):
    connection.executescript("""
        CREATE INDEX idx_type_name ON sdk_type(name_lower);
        CREATE INDEX idx_type_class_category ON sdk_type(object_class, source_category);
        CREATE INDEX idx_type_super ON sdk_type(super_struct_ref);
        CREATE INDEX idx_type_chain ON sdk_type(child_chain_ref);
        CREATE INDEX idx_type_alias ON sdk_type(alias_of);
        CREATE INDEX idx_chain_owner ON sdk_chain(canonical_owner_type_ref);
        CREATE INDEX idx_field_name ON sdk_field(field_name COLLATE NOCASE);
        CREATE INDEX idx_field_owner ON sdk_field(owner_type_ref);
        CREATE INDEX idx_field_next ON sdk_field(next_field_ref);
        CREATE INDEX idx_alias_canonical ON sdk_alias(canonical_type_ref);
        CREATE INDEX idx_alias_chain ON sdk_alias(shared_chain_ref);
    """)


def insert_record(connection, row, counts):
    kind = row.get("record_type")
    counts[kind] = counts.get(kind, 0) + 1
    if kind == "sdk_manifest":
        if counts[kind] != 1:
            fail("SDK contains more than one manifest")
        connection.execute(
            "INSERT INTO sdk_manifest(singleton, record_json) VALUES(1, ?)",
            (json_text(row),),
        )
        return
    if kind == "sdk_type":
        address = canonical_address(row.get("address"))
        name = row.get("name")
        object_class = row.get("object_class")
        category = row.get("source_category")
        metadata = row.get("source_metadata")
        if not all(isinstance(value, str) and value for value in (name, object_class, category)):
            fail(f"Incomplete sdk_type identity at {address}")
        if not isinstance(metadata, dict):
            fail(f"Missing sdk_type source_metadata at {address}")
        connection.execute(
            """INSERT INTO sdk_type VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (
                address, name, name.casefold(), object_class, category,
                canonical_address(row.get("canonical_type_ref")),
                canonical_address(row.get("alias_of")) if row.get("alias_of") is not None else None,
                canonical_address(row.get("super_struct_ref")) if row.get("super_struct_ref") is not None else None,
                canonical_address(row.get("child_chain_ref")) if row.get("child_chain_ref") is not None else None,
                row.get("child_chain_role"), json_text(metadata),
            ),
        )
        return
    if kind == "sdk_chain":
        chain_ref = canonical_address(row.get("chain_ref"))
        source_refs = row.get("source_type_refs")
        alias_refs = row.get("alias_type_refs")
        field_refs = row.get("field_refs")
        if not all(isinstance(value, list) for value in (source_refs, alias_refs, field_refs)):
            fail(f"Malformed sdk_chain arrays at {chain_ref}")
        connection.execute(
            "INSERT INTO sdk_chain VALUES(?,?,?,?,?,?,?)",
            (
                chain_ref,
                canonical_address(row.get("canonical_owner_type_ref")),
                json_text(source_refs), json_text(alias_refs), json_text(field_refs),
                row.get("field_count"), row.get("termination"),
            ),
        )
        return
    if kind == "sdk_alias":
        connection.execute(
            "INSERT INTO sdk_alias VALUES(?,?,?,?,?,?,?)",
            (
                canonical_address(row.get("alias_type_ref")),
                canonical_address(row.get("canonical_type_ref")),
                canonical_address(row.get("shared_chain_ref")),
                row.get("alias_kind"), canonical_address(row.get("alias_outer_ref")),
                row.get("alias_outer_name"), row.get("alias_outer_class"),
            ),
        )
        return
    if kind == "sdk_field":
        address = canonical_address(row.get("address"))
        metadata = row.get("source_metadata")
        if not isinstance(metadata, dict):
            fail(f"Missing sdk_field source_metadata at {address}")
        field_name = pick_text(metadata, ("name", "field_name", "fname", "display_name"))
        field_class = pick_text(metadata, ("object_class", "field_class", "class_name", "field_type"))
        connection.execute(
            "INSERT INTO sdk_field VALUES(?,?,?,?,?,?,?)",
            (
                address, canonical_address(row.get("owner_type_ref")), row.get("owner_tag"),
                canonical_address(row.get("next_field_ref")) if row.get("next_field_ref") is not None else None,
                field_name, field_class, json_text(metadata),
            ),
        )
        return
    fail(f"Unknown SDK record_type: {kind!r}")


def validate_manifest(manifest, counts, total_rows, enforce_snapshot=True):
    if not isinstance(manifest, dict) or manifest.get("schema_version") != SCHEMA_VERSION:
        fail(f"Unsupported SDK schema: {None if not isinstance(manifest, dict) else manifest.get('schema_version')!r}")
    if manifest.get("source_catalog_sha256") != "3c398b17fb856e69c99fe6bbba061a317617f493e06bd2a935469952336ab06b":
        fail("Unexpected CP29 source catalog identity in SDK manifest")
    if manifest.get("source_catalog_bytes") != 15_676_358:
        fail("Unexpected CP29 source catalog byte size in SDK manifest")
    if manifest.get("address_format") != "hexadecimal string":
        fail("Unexpected SDK manifest address format")
    expected = {
        "sdk_type": counts.get("sdk_type", 0),
        "sdk_chain": counts.get("sdk_chain", 0),
        "sdk_alias": counts.get("sdk_alias", 0),
        "sdk_field": counts.get("sdk_field", 0),
        "total": total_rows,
    }
    if manifest.get("record_counts") != expected:
        fail(f"Manifest record_counts mismatch: {manifest.get('record_counts')!r} != {expected!r}")
    if enforce_snapshot and expected != EXPECTED_COUNTS:
        fail(f"SDK snapshot counts changed: {expected!r}")


def build_database(input_path, output_path):
    input_path = Path(input_path).expanduser()
    output_path = Path(output_path).expanduser()
    if not input_path.is_file():
        fail(f"SDK gzip not found: {input_path}")
    actual_bytes = input_path.stat().st_size
    if actual_bytes != EXPECTED_INPUT_BYTES:
        fail(f"SDK gzip size mismatch: {actual_bytes}")
    actual_sha = sha256_file(input_path)
    if actual_sha != EXPECTED_INPUT_SHA256:
        fail(f"SDK gzip SHA-256 mismatch: {actual_sha}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.exists():
        fail(f"Refusing to overwrite existing SQLite index: {output_path}")
    partial = Path(str(output_path) + ".partial")
    if partial.exists():
        fail(f"Refusing to overwrite existing partial database: {partial}")

    counts = {}
    total_rows = 0
    first_manifest = None
    previous_rank = -1
    ranks = {"sdk_manifest": 0, "sdk_type": 1, "sdk_chain": 2, "sdk_alias": 3, "sdk_field": 4}
    connection = None
    try:
        connection = sqlite3.connect(str(partial))
        connection.execute("PRAGMA page_size=4096")
        connection.execute("PRAGMA cache_size=-64000")
        create_schema(connection)
        connection.execute("BEGIN")
        with gzip.open(input_path, "rt", encoding="utf-8", newline="") as handle:
            for index, line in enumerate(handle):
                if not line.endswith("\n"):
                    fail(f"SDK JSONL row {index} lacks final newline")
                try:
                    row = json.loads(line)
                except json.JSONDecodeError as error:
                    fail(f"Invalid JSON at SDK row {index}: {error}")
                if not isinstance(row, dict):
                    fail(f"SDK row {index} is not a JSON object")
                kind = row.get("record_type")
                if kind not in ranks:
                    fail(f"Unexpected record_type at SDK row {index}: {kind!r}")
                rank = ranks[kind]
                if rank < previous_rank:
                    fail(f"SDK record order regressed at row {index}")
                previous_rank = rank
                total_rows += 1
                if kind == "sdk_manifest":
                    if index != 0:
                        fail("SDK manifest is not the first JSONL row")
                    first_manifest = row
                insert_record(connection, row, counts)

        if counts.get("sdk_manifest") != 1:
            fail("SDK manifest record count is not exactly one")
        validate_manifest(first_manifest, counts, total_rows)
        create_indexes(connection)
        connection.execute("INSERT INTO navigator_meta VALUES(?,?)", ("sdk_schema_version", SCHEMA_VERSION))
        connection.execute("INSERT INTO navigator_meta VALUES(?,?)", ("source_sdk_sha256", actual_sha))
        connection.execute("INSERT INTO navigator_meta VALUES(?,?)", ("source_sdk_bytes", str(actual_bytes)))
        connection.execute("INSERT INTO navigator_meta VALUES(?,?)", ("total_jsonl_rows", str(total_rows)))
        connection.execute("INSERT INTO navigator_meta VALUES(?,?)", ("navigator_version", "CP34/1"))
        connection.commit()
        check = connection.execute("PRAGMA integrity_check").fetchone()[0]
        if check != "ok":
            fail(f"SQLite integrity_check failed: {check}")
        connection.close()
        connection = None
        os.replace(partial, output_path)
    except Exception:
        if connection is not None:
            connection.rollback()
            connection.close()
        if partial.exists():
            partial.unlink()
        raise

    return {
        "input_path": str(input_path),
        "input_bytes": actual_bytes,
        "input_sha256": actual_sha,
        "database_path": str(output_path),
        "database_bytes": output_path.stat().st_size,
        "database_sha256": sha256_file(output_path),
        "record_counts": counts,
        "total_jsonl_rows": total_rows,
        "integrity_check": "ok",
    }


def open_database(path):
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        fail(f"SQLite index not found: {path}")
    uri = path.as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only=ON")
    result = connection.execute("PRAGMA integrity_check").fetchone()[0]
    if result != "ok":
        connection.close()
        fail(f"SQLite integrity_check failed: {result}")
    meta = dict(connection.execute("SELECT key,value FROM navigator_meta"))
    if meta.get("navigator_version") != "CP34/1":
        connection.close()
        fail("Unsupported or incomplete Navigator database")
    return connection


def get_type(connection, token):
    if re.fullmatch(r"0x[0-9A-Fa-f]+", token):
        address = canonical_address(token)
        return connection.execute("SELECT * FROM sdk_type WHERE address=?", (address,)).fetchall()
    rows = connection.execute(
        "SELECT * FROM sdk_type WHERE name=? COLLATE NOCASE ORDER BY length(address),address LIMIT 100",
        (token,),
    ).fetchall()
    if rows:
        return rows
    return connection.execute(
        "SELECT * FROM sdk_type WHERE instr(name_lower, ?) > 0 ORDER BY name COLLATE NOCASE,address LIMIT 100",
        (token.casefold(),),
    ).fetchall()


def resolve_one_type(connection, token):
    rows = get_type(connection, token)
    if not rows:
        print(f"Тип не найден: {token}")
        return None
    if len(rows) > 1:
        print(f"Найдено несколько типов ({len(rows)}). Уточни адрес или имя:")
        for row in rows[:30]:
            print_type_summary(row)
        return None
    return rows[0]


def print_type_summary(row):
    print(
        f"{row['address']:>14}  {shorten(row['name'], 42):42}  "
        f"{row['object_class']}/{row['source_category']}  "
        f"super={display(row['super_struct_ref'])}  chain={display(row['child_chain_ref'])}"
    )


def print_field_summary(row, ordinal=None):
    prefix = f"{ordinal:>4} " if ordinal is not None else ""
    print(
        f"{prefix}{row['address']:>14}  {shorten(row['field_name'], 34):34}  "
        f"{shorten(row['field_class'], 24):24}  owner={row['owner_type_ref']}  next={display(row['next_field_ref'])}"
    )


def load_type_metadata(row):
    return json.loads(row["source_metadata_json"])


def load_chain(connection, chain_ref):
    normalized = canonical_address(chain_ref)
    return connection.execute("SELECT * FROM sdk_chain WHERE chain_ref=?", (normalized,)).fetchone()


def type_command(connection, token):
    row = resolve_one_type(connection, token)
    if row is None:
        return
    metadata = load_type_metadata(row)
    outer = metadata.get("outer") or {}
    outer_ref = outer.get("address")
    outer_exported = False
    if isinstance(outer_ref, str):
        try:
            outer_exported = connection.execute("SELECT 1 FROM sdk_type WHERE address=?", (canonical_address(outer_ref),)).fetchone() is not None
        except NavigatorError:
            outer_exported = False
    alias_count = connection.execute(
        "SELECT COUNT(*) FROM sdk_alias WHERE canonical_type_ref=? OR alias_type_ref=?",
        (row["address"], row["address"]),
    ).fetchone()[0]
    print(f"ADDRESS:       {row['address']}")
    print(f"NAME:          {row['name']}")
    print(f"CLASS:         {row['object_class']}")
    print(f"CATEGORY:      {row['source_category']}")
    print(f"CANONICAL:     {row['canonical_type_ref']}")
    print(f"ALIAS_OF:      {display(row['alias_of'])}")
    print(f"SUPER_STRUCT:  {display(row['super_struct_ref'])}")
    print(f"CHILD_CHAIN:   {display(row['child_chain_ref'])}")
    print(f"CHAIN_ROLE:    {row['child_chain_role']}")
    print(f"OUTER:         {display(outer_ref)}  {outer.get('name', '')}  {outer.get('object_class', '')}")
    print(f"OUTER_STATUS:  {'EXPORTED_TYPE' if outer_exported else 'EXTERNAL_OR_NOT_EXPORTED'}")
    print(f"ALIAS_LINKS:   {alias_count}")
    child = metadata.get("child_properties") or {}
    print(f"CHILD_STATUS:  {child.get('chain_status', '-')}")
    print(f"CHILD_FIELDS:  {child.get('field_count', '-')}")
    print("SOURCE_METADATA:")
    print(pretty(metadata))


def chain_fields(connection, chain, limit):
    refs = json.loads(chain["field_refs_json"])
    for ordinal, address in enumerate(refs[:limit], 1):
        row = connection.execute("SELECT * FROM sdk_field WHERE address=?", (address,)).fetchone()
        if row is not None:
            print_field_summary(row, ordinal)
    if len(refs) > limit:
        print(f"... ещё {len(refs) - limit}; увеличь limit (максимум {MAX_LIMIT})")


def fields_command(connection, token, limit):
    row = resolve_one_type(connection, token)
    if row is None:
        return
    chain_ref = row["child_chain_ref"]
    print(f"TYPE: {row['name']} [{row['address']}]")
    print(f"ROLE: {row['child_chain_role']}  CHAIN: {display(chain_ref)}")
    if chain_ref is None:
        print("У типа нет ChildProperties chain.")
        return
    chain = load_chain(connection, chain_ref)
    if chain is None:
        print("Ошибка индекса: цепочка не найдена.")
        return
    print(f"CANONICAL_OWNER: {chain['canonical_owner_type_ref']}  FIELD_COUNT: {chain['field_count']}")
    chain_fields(connection, chain, limit)


def chain_command(connection, token, limit):
    chain = load_chain(connection, token)
    if chain is None:
        print(f"Цепочка не найдена: {token}")
        return
    sources = json.loads(chain["source_type_refs_json"])
    aliases = set(json.loads(chain["alias_type_refs_json"]))
    print(f"CHAIN: {chain['chain_ref']}")
    print(f"CANONICAL_OWNER: {chain['canonical_owner_type_ref']}")
    print(f"FIELD_COUNT: {chain['field_count']}  TERMINATION: {chain['termination']}")
    print("SOURCE_TYPES:")
    for address in sources:
        row = connection.execute("SELECT name,object_class FROM sdk_type WHERE address=?", (address,)).fetchone()
        if row:
            suffix = " [ALIAS]" if address in aliases else ""
            print(f"  {address}  {row['name']} ({row['object_class']}){suffix}")
    print("FIELDS:")
    chain_fields(connection, chain, limit)


def field_command(connection, token):
    try:
        address = canonical_address(token)
    except NavigatorError as error:
        print(error)
        return
    row = connection.execute("SELECT * FROM sdk_field WHERE address=?", (address,)).fetchone()
    if row is None:
        print(f"FField не найден: {address}")
        return
    owner = connection.execute("SELECT name,object_class,source_category FROM sdk_type WHERE address=?", (row["owner_type_ref"],)).fetchone()
    previous = connection.execute("SELECT address FROM sdk_field WHERE next_field_ref=? LIMIT 2", (address,)).fetchall()
    print_field_summary(row)
    print(f"OWNER: {row['owner_type_ref']}  {'' if owner is None else owner['name']}")
    print(f"PREVIOUS: {', '.join(item['address'] for item in previous) if previous else '-'}")
    print("SOURCE_METADATA:")
    print(pretty(json.loads(row["source_metadata_json"])))


def super_command(connection, token):
    row = resolve_one_type(connection, token)
    if row is None:
        return
    seen = set()
    depth = 0
    print("INHERITANCE (type → SuperStruct):")
    while row is not None:
        address = row["address"]
        if address in seen:
            print(f"  CYCLE DETECTED at {address}")
            return
        seen.add(address)
        print(f"  {'  ' * depth}{row['name']} [{address}]  {row['object_class']}")
        parent = row["super_struct_ref"]
        if parent is None:
            break
        row = connection.execute("SELECT * FROM sdk_type WHERE address=?", (parent,)).fetchone()
        if row is None:
            print(f"  Missing SuperStruct target: {parent}")
            return
        depth += 1


def list_command(connection, selector, limit):
    key = selector.casefold()
    rows = connection.execute(
        """SELECT * FROM sdk_type
           WHERE lower(source_category)=? OR lower(object_class)=?
              OR instr(lower(source_category),?)>0 OR instr(lower(object_class),?)>0
           ORDER BY source_category,object_class,name COLLATE NOCASE,address LIMIT ?""",
        (key, key, key, key, limit),
    ).fetchall()
    print(f"TYPE LIST FILTER: {selector!r}  RESULTS: {len(rows)}")
    if not rows:
        print("Совпадений нет. Поддерживаемые категории: UCLASS, USCRIPTSTRUCT, UFUNCTION.")
        return
    for row in rows:
        print_type_summary(row)


def subclasses_command(connection, token, limit):
    row = resolve_one_type(connection, token)
    if row is None:
        return
    children = connection.execute(
        "SELECT * FROM sdk_type WHERE super_struct_ref=? ORDER BY name COLLATE NOCASE,address LIMIT ?",
        (row["address"], limit),
    ).fetchall()
    print(f"DIRECT SUBCLASSES OF {row['name']} [{row['address']}]: {len(children)} shown")
    if not children:
        print("(none)")
    for child in children:
        print_type_summary(child)


def aliases_command(connection, token):
    rows = get_type(connection, token)
    if not rows:
        print(f"Тип/alias не найден: {token}")
        return
    if len(rows) > 1:
        print("Найдено несколько одноимённых типов; используй адрес.")
        for row in rows[:30]:
            print_type_summary(row)
        return
    target = rows[0]
    aliases = connection.execute(
        """SELECT a.*, t.name, t.object_class
           FROM sdk_alias a JOIN sdk_type t ON t.address=a.alias_type_ref
           WHERE a.canonical_type_ref=? OR a.alias_type_ref=?
           ORDER BY a.alias_type_ref""",
        (target["address"], target["address"]),
    ).fetchall()
    if not aliases:
        print(f"Для {target['name']} ({target['address']}) alias links не найдены.")
        return
    for alias in aliases:
        print(f"ALIAS: {alias['alias_type_ref']}  {alias['name']} ({alias['object_class']})")
        print(f"  CANONICAL: {alias['canonical_type_ref']}")
        print(f"  CHAIN:     {alias['shared_chain_ref']}")
        print(f"  KIND:      {alias['alias_kind']}")
        print(f"  OUTER:     {alias['alias_outer_ref']}  {alias['alias_outer_name']} ({alias['alias_outer_class']})")


def outer_command(connection, token):
    row = resolve_one_type(connection, token)
    if row is None:
        return
    outer = load_type_metadata(row).get("outer") or {}
    address = outer.get("address")
    exported = None
    if isinstance(address, str):
        try:
            exported = connection.execute("SELECT name,object_class FROM sdk_type WHERE address=?", (canonical_address(address),)).fetchone()
        except NavigatorError:
            exported = None
    print(f"TYPE: {row['name']} [{row['address']}]")
    print(f"OUTER_REF: {display(address)}")
    print(f"OUTER_NAME: {display(outer.get('name'))}")
    print(f"OUTER_CLASS: {display(outer.get('object_class'))}")
    if exported:
        print(f"OUTER_RESOLUTION: EXPORTED_TYPE {exported['name']} ({exported['object_class']})")
    else:
        print("OUTER_RESOLUTION: EXTERNAL_OR_NOT_EXPORTED")
        print("Примечание: это сохранённый source stub, а не утверждение о повреждённой ссылке.")


def find_command(connection, term, limit):
    needle = term.casefold()
    types = connection.execute(
        """SELECT address,name,object_class,source_category,super_struct_ref,child_chain_ref
           FROM sdk_type WHERE instr(name_lower,?)>0
           ORDER BY name COLLATE NOCASE,address LIMIT ?""",
        (needle, limit),
    ).fetchall()
    fields = connection.execute(
        """SELECT address,field_name,field_class,owner_type_ref,next_field_ref
           FROM sdk_field WHERE field_name IS NOT NULL AND instr(lower(field_name),?)>0
           ORDER BY field_name COLLATE NOCASE,address LIMIT ?""",
        (needle, limit),
    ).fetchall()
    print(f"SEARCH: {term!r}")
    print(f"TYPES: {len(types)} shown")
    for row in types:
        print(f"  TYPE  {row['address']}  {shorten(row['name'], 40)}  {row['object_class']}/{row['source_category']}")
    print(f"FFIELDS WITH EXTRACTED NAME: {len(fields)} shown")
    for row in fields:
        print(f"  FIELD {row['address']}  {shorten(row['field_name'], 40)}  {shorten(row['field_class'], 20)} owner={row['owner_type_ref']}")
    if not types and not fields:
        print("Совпадений по извлечённым именам нет. Для просмотра raw metadata используй type/field с адресом.")


def stats_command(connection):
    manifest = json.loads(connection.execute("SELECT record_json FROM sdk_manifest WHERE singleton=1").fetchone()[0])
    print("SILVER PALACE SDK NAVIGATOR / CP34")
    print(f"SCHEMA: {manifest.get('schema_version')}")
    print(f"SOURCE CATALOG SHA256: {manifest.get('source_catalog_sha256')}")
    print(f"RECORD COUNTS: {manifest.get('record_counts')}")
    print("INDEX COUNTS:")
    for table in ("sdk_type", "sdk_chain", "sdk_alias", "sdk_field"):
        count = connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"  {table}: {count:,}")
    meta = dict(connection.execute("SELECT key,value FROM navigator_meta"))
    print(f"INPUT SDK SHA256: {meta.get('source_sdk_sha256')}")
    print("DATABASE MODE: READ-ONLY")


def print_help():
    print("""Команды Navigator:
  find <текст> [limit]       Поиск по именам типов и FFields
  type <адрес|имя>           Сведения о типе и его source metadata
  fields <адрес|имя> [limit] ChildProperties/FField chain типа
  chain <head> [limit]       Источники и упорядоченные поля цепочки
  field <адрес>              FField, Owner, Previous, Next и metadata
  super <адрес|имя>          Цепочка наследования вверх по SuperStruct
  subclasses <адрес|имя>     Прямые наследники типа
  list <category|class> [limit] Фильтр типов по категории/классу
  aliases <адрес|имя>        Function/LuaFunction alias-связи
  outer <адрес|имя>          Outer stub и статус его разрешения
  stats                      Сводка базы и количества записей
  help                       Эта справка
  quit                       Выход

Адреса вводи в hex: 0x1234. Имена с пробелами заключай в кавычки.""")


def parse_limit(parts, default=50):
    if len(parts) < 3:
        return default
    try:
        value = int(parts[-1], 10)
    except ValueError:
        raise NavigatorError("Limit должен быть целым числом")
    if value < 1 or value > MAX_LIMIT:
        raise NavigatorError(f"Limit должен быть от 1 до {MAX_LIMIT}")
    return value


def run_command(connection, line):
    try:
        parts = shlex.split(line)
    except ValueError as error:
        print(f"Ошибка разбора команды: {error}")
        return True
    if not parts:
        return True
    command = parts[0].casefold()
    if command in ("quit", "exit", "q"):
        return False
    if command in ("help", "?"):
        print_help()
        return True
    if command == "stats":
        stats_command(connection)
        return True
    if command == "find" and len(parts) >= 2:
        find_command(connection, " ".join(parts[1:-1]) if len(parts) > 2 and parts[-1].isdigit() else " ".join(parts[1:]),
                     parse_limit(parts) if len(parts) > 2 and parts[-1].isdigit() else 50)
        return True
    if command == "type" and len(parts) == 2:
        type_command(connection, parts[1])
        return True
    if command == "fields" and len(parts) in (2, 3):
        fields_command(connection, parts[1], parse_limit(parts))
        return True
    if command == "chain" and len(parts) in (2, 3):
        chain_command(connection, parts[1], parse_limit(parts))
        return True
    if command == "field" and len(parts) == 2:
        field_command(connection, parts[1])
        return True
    if command == "super" and len(parts) == 2:
        super_command(connection, parts[1])
        return True
    if command == "subclasses" and len(parts) in (2, 3):
        subclasses_command(connection, parts[1], parse_limit(parts))
        return True
    if command == "list" and len(parts) in (2, 3):
        list_command(connection, parts[1], parse_limit(parts))
        return True
    if command == "aliases" and len(parts) == 2:
        aliases_command(connection, parts[1])
        return True
    if command == "outer" and len(parts) == 2:
        outer_command(connection, parts[1])
        return True
    print("Неизвестная команда или неверные аргументы. Введи help.")
    return True


def shell_command(database_path):
    connection = open_database(database_path)
    print("Silver Palace SDK Navigator / CP34")
    print(f"SQLite: {Path(database_path).expanduser()}")
    print("Режим read-only. Введи help для списка команд, quit для выхода.")
    try:
        while True:
            try:
                line = input("sdk> ")
            except EOFError:
                print()
                break
            try:
                if not run_command(connection, line):
                    break
            except (NavigatorError, sqlite3.Error, json.JSONDecodeError) as error:
                print(f"Ошибка: {error}")
    finally:
        connection.close()


def synthetic_records():
    manifest = {
        "record_type": "sdk_manifest",
        "schema_version": SCHEMA_VERSION,
        "source_catalog_sha256": "3c398b17fb856e69c99fe6bbba061a317617f493e06bd2a935469952336ab06b",
        "source_catalog_bytes": 15_676_358,
        "address_format": "hexadecimal string",
        "canonicalization": {},
        "record_counts": {"sdk_type": 4, "sdk_chain": 1, "sdk_alias": 1, "sdk_field": 2, "total": 9},
    }
    def type_row(address, name, cls, category, super_ref=None, chain_ref=None, alias_of=None, outer=None, role="NO_CHAIN"):
        metadata = {
            "name": name, "object_class": cls, "source_category": category, "row_status": "OK",
            "outer": outer or {"address": "0x900", "name": "/Script/Test", "object_class": "Package"},
            "super_struct": None if super_ref is None else {"address": super_ref, "name": "BaseActor", "object_class": "Class"},
            "child_properties": {
                "head": chain_ref or "0x0",
                "chain_status": "NULL_TERMINATED" if chain_ref else "NULL_HEAD",
                "field_count": 2 if chain_ref else 0,
            },
            "child_properties_field_addresses_stored_in_sdk_chain": bool(chain_ref),
        }
        return {
            "record_type": "sdk_type", "address": address, "name": name,
            "object_class": cls, "source_category": category,
            "canonical_type_ref": alias_of or address, "alias_of": alias_of,
            "super_struct_ref": super_ref, "child_chain_ref": chain_ref,
            "child_chain_role": role, "source_metadata": metadata,
        }
    records = [
        manifest,
        type_row("0x100", "ActorBase", "Class", "UCLASS"),
        type_row("0x110", "BP_Actor", "Class", "UCLASS", "0x100"),
        type_row("0x200", "OnActivate", "Function", "UFUNCTION", chain_ref="0x500", role="CANONICAL_OWNER"),
        type_row("0x210", "OnActivate", "LuaFunction", "UFUNCTION", chain_ref="0x500", alias_of="0x200",
                 outer={"address": "0xA00", "name": "LUA_OVERRIDES_Package", "object_class": "LuaOverridesClass"}, role="ALIAS"),
        {
            "record_type": "sdk_chain", "chain_ref": "0x500", "canonical_owner_type_ref": "0x200",
            "source_type_refs": ["0x200", "0x210"], "alias_type_refs": ["0x210"],
            "field_refs": ["0x500", "0x510"], "field_count": 2, "termination": "NULL",
        },
        {
            "record_type": "sdk_alias", "alias_type_ref": "0x210", "canonical_type_ref": "0x200",
            "shared_chain_ref": "0x500", "alias_kind": "LUA_OVERRIDES_SHARED_FUNCTION_CHAIN",
            "alias_outer_ref": "0xA00", "alias_outer_name": "LUA_OVERRIDES_Package",
            "alias_outer_class": "LuaOverridesClass",
        },
        {
            "record_type": "sdk_field", "address": "0x500", "owner_type_ref": "0x200",
            "owner_tag": 1, "next_field_ref": "0x510",
            "source_metadata": {"name": "Target", "object_class": "IntProperty", "row_status": "OK"},
        },
        {
            "record_type": "sdk_field", "address": "0x510", "owner_type_ref": "0x200",
            "owner_tag": 1, "next_field_ref": None,
            "source_metadata": {"name": "Instigator", "object_class": "ObjectProperty", "row_status": "OK"},
        },
    ]
    return records


def self_test():
    records = synthetic_records()
    counts = {}
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    create_schema(connection)
    for row in records:
        insert_record(connection, row, counts)
    create_indexes(connection)
    validate_manifest(records[0], counts, len(records), enforce_snapshot=False)
    parent = connection.execute("SELECT * FROM sdk_type WHERE address='0x100'").fetchone()
    child = connection.execute("SELECT * FROM sdk_type WHERE address='0x110'").fetchone()
    if parent is None or child is None or child["super_struct_ref"] != parent["address"]:
        fail("CP34 inheritance lookup self-test failed")
    exact_name = get_type(connection, "BP_Actor")
    address_lookup = get_type(connection, "0x110")
    if len(exact_name) != 1 or len(address_lookup) != 1 or exact_name[0]["address"] != address_lookup[0]["address"]:
        fail("CP34 name/address lookup self-test failed")
    class_rows = connection.execute("SELECT COUNT(*) FROM sdk_type WHERE lower(object_class)='class'").fetchone()[0]
    if class_rows != 2:
        fail("CP34 object_class filter self-test failed")
    chain = load_chain(connection, "0x500")
    if chain is None or json.loads(chain["field_refs_json"]) != ["0x500", "0x510"]:
        fail("CP34 chain order self-test failed")
    fields = connection.execute("SELECT field_name FROM sdk_field WHERE owner_type_ref='0x200' ORDER BY address").fetchall()
    if [row[0] for row in fields] != ["Target", "Instigator"]:
        fail("CP34 FField name/Owner index self-test failed")
    alias = connection.execute("SELECT canonical_type_ref FROM sdk_alias WHERE alias_type_ref='0x210'").fetchone()
    if alias is None or alias[0] != "0x200":
        fail("CP34 alias lookup self-test failed")
    child_rows = connection.execute("SELECT address FROM sdk_type WHERE super_struct_ref='0x100'").fetchall()
    if [row[0] for row in child_rows] != ["0x110"]:
        fail("CP34 direct subclass lookup self-test failed")
    if connection.execute("SELECT COUNT(*) FROM sdk_field WHERE next_field_ref='0x510'").fetchone()[0] != 1:
        fail("CP34 Next reverse lookup self-test failed")
    if parse_limit(["fields", "BP_Actor"]) != 50 or parse_limit(["fields", "BP_Actor", "125"]) != 125:
        fail("CP34 optional limit parsing self-test failed")
    dangling = database_check(connection, enforce_snapshot=False)["dangling_references"]
    if any(dangling.values()):
        fail(f"CP34 synthetic normalized-reference check failed: {dangling!r}")
    connection.close()
    print("CP34_SELF_TEST=PASS")
    print("CP34_SELF_TEST_CASES=10")
    print("CP34_SELF_TEST_NEGATIVE_CASES=0")


def database_check(connection, enforce_snapshot=True):
    counts = {
        "sdk_type": connection.execute("SELECT COUNT(*) FROM sdk_type").fetchone()[0],
        "sdk_chain": connection.execute("SELECT COUNT(*) FROM sdk_chain").fetchone()[0],
        "sdk_alias": connection.execute("SELECT COUNT(*) FROM sdk_alias").fetchone()[0],
        "sdk_field": connection.execute("SELECT COUNT(*) FROM sdk_field").fetchone()[0],
    }
    categories = {
        row["source_category"]: row["count"]
        for row in connection.execute(
            "SELECT source_category,COUNT(*) AS count FROM sdk_type GROUP BY source_category"
        ).fetchall()
    }
    source_chain_refs = connection.execute(
        "SELECT COUNT(*) FROM sdk_type WHERE child_chain_ref IS NOT NULL"
    ).fetchone()[0]
    null_chain_types = counts["sdk_type"] - source_chain_refs
    super_edges = connection.execute(
        "SELECT COUNT(*) FROM sdk_type WHERE super_struct_ref IS NOT NULL"
    ).fetchone()[0]
    super_nulls = counts["sdk_type"] - super_edges
    next_edges = connection.execute(
        "SELECT COUNT(*) FROM sdk_field WHERE next_field_ref IS NOT NULL"
    ).fetchone()[0]
    next_terminals = counts["sdk_field"] - next_edges
    chain_field_refs = connection.execute(
        "SELECT COALESCE(SUM(field_count),0) FROM sdk_chain"
    ).fetchone()[0]
    dangling = {
        "canonical_type": connection.execute(
            """SELECT COUNT(*) FROM sdk_type t LEFT JOIN sdk_type r
               ON r.address=t.canonical_type_ref WHERE r.address IS NULL"""
        ).fetchone()[0],
        "super_struct": connection.execute(
            """SELECT COUNT(*) FROM sdk_type t LEFT JOIN sdk_type r
               ON r.address=t.super_struct_ref
               WHERE t.super_struct_ref IS NOT NULL AND r.address IS NULL"""
        ).fetchone()[0],
        "child_chain": connection.execute(
            """SELECT COUNT(*) FROM sdk_type t LEFT JOIN sdk_chain c
               ON c.chain_ref=t.child_chain_ref
               WHERE t.child_chain_ref IS NOT NULL AND c.chain_ref IS NULL"""
        ).fetchone()[0],
        "chain_owner": connection.execute(
            """SELECT COUNT(*) FROM sdk_chain c LEFT JOIN sdk_type t
               ON t.address=c.canonical_owner_type_ref WHERE t.address IS NULL"""
        ).fetchone()[0],
        "alias_type": connection.execute(
            """SELECT COUNT(*) FROM sdk_alias a LEFT JOIN sdk_type t
               ON t.address=a.alias_type_ref WHERE t.address IS NULL"""
        ).fetchone()[0],
        "alias_canonical": connection.execute(
            """SELECT COUNT(*) FROM sdk_alias a LEFT JOIN sdk_type t
               ON t.address=a.canonical_type_ref WHERE t.address IS NULL"""
        ).fetchone()[0],
        "field_owner": connection.execute(
            """SELECT COUNT(*) FROM sdk_field f LEFT JOIN sdk_type t
               ON t.address=f.owner_type_ref WHERE t.address IS NULL"""
        ).fetchone()[0],
        "field_next": connection.execute(
            """SELECT COUNT(*) FROM sdk_field f LEFT JOIN sdk_field n
               ON n.address=f.next_field_ref
               WHERE f.next_field_ref IS NOT NULL AND n.address IS NULL"""
        ).fetchone()[0],
    }
    expected_counts_ok = (
        counts == {key: EXPECTED_COUNTS[key] for key in ("sdk_type", "sdk_chain", "sdk_alias", "sdk_field")}
        and source_chain_refs == 32_779
        and null_chain_types == 7_860
        and super_edges == 12_557
        and super_nulls == 28_082
        and next_edges == 99_548
        and next_terminals == 32_726
        and chain_field_refs == 132_274
        and categories == {"UCLASS": 8_542, "USCRIPTSTRUCT": 8_956, "UFUNCTION": 23_141}
    )
    if enforce_snapshot and not expected_counts_ok:
        fail("Navigator SQLite smoke totals differ from the CP33-validated CP32 snapshot")
    if any(dangling.values()):
        fail(f"Navigator SQLite contains dangling references: {dangling!r}")
    if enforce_snapshot and connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        fail("Navigator SQLite integrity_check failed")
    return {
        "record_counts": counts,
        "type_categories": categories,
        "type_to_chain_references": source_chain_refs,
        "null_child_chain_types": null_chain_types,
        "superstruct_edges": super_edges,
        "superstruct_null_roots": super_nulls,
        "ffield_next_edges": next_edges,
        "ffield_next_null_terminals": next_terminals,
        "chain_field_references": chain_field_refs,
        "dangling_references": dangling,
    }


def check_command(database_path):
    connection = open_database(database_path)
    try:
        summary = database_check(connection, enforce_snapshot=True)
        meta = dict(connection.execute("SELECT key,value FROM navigator_meta"))
        if meta.get("source_sdk_sha256") != EXPECTED_INPUT_SHA256:
            fail("Navigator DB was not built from the pinned CP32 gzip")
        print("SILVER PALACE SDK NAVIGATOR — CP34 DATABASE CHECK")
        print("DATABASE_CHECK=PASS")
        print(f"RECORD_COUNTS={summary['record_counts']}")
        print(f"TYPE_CATEGORY_COUNTS={summary['type_categories']}")
        print(f"TYPE_TO_CHAIN_REFERENCES={summary['type_to_chain_references']}")
        print(f"NULL_CHILD_CHAIN_TYPES={summary['null_child_chain_types']}")
        print(f"SUPERSTRUCT_EDGES={summary['superstruct_edges']}")
        print(f"SUPERSTRUCT_NULL_ROOTS={summary['superstruct_null_roots']}")
        print(f"FFIELD_NEXT_EDGES={summary['ffield_next_edges']}")
        print(f"FFIELD_NEXT_NULL_TERMINALS={summary['ffield_next_null_terminals']}")
        print(f"CHAIN_FIELD_REFERENCES={summary['chain_field_references']}")
        print(f"DANGLING_REFERENCES={summary['dangling_references']}")
        print("SQLITE_INTEGRITY_CHECK=ok")
        print("DATABASE_MODE=READ_ONLY")
        print("FPropertyLayoutValidated=NO")
    finally:
        connection.close()


def build_command(input_path, output_path):
    started = datetime.now().astimezone()
    tag = started.strftime("%Y%m%d_%H%M%S")
    report_path = Path(f"/tmp/SilverPalace_SDK_Navigator_CP34_{tag}.txt")
    try:
        result = build_database(input_path, output_path)
        lines = [
            "SILVER PALACE SDK NAVIGATOR — CP34 INDEX BUILD",
            "================================================",
            "Read-only derivative index of the verified CP32 canonical SDK gzip.",
            f"INPUT_PATH={result['input_path']}",
            f"INPUT_BYTES={result['input_bytes']}",
            f"INPUT_SHA256={result['input_sha256']}",
            f"DATABASE_PATH={result['database_path']}",
            f"DATABASE_BYTES={result['database_bytes']}",
            f"DATABASE_SHA256={result['database_sha256']}",
            f"JSONL_RECORDS={result['total_jsonl_rows']}",
            f"RECORD_COUNTS={result['record_counts']}",
            f"SQLITE_INTEGRITY_CHECK={result['integrity_check']}",
            "DATABASE_MODE=READ_ONLY_WHEN_OPENED",
            "SOURCE_SDK_MODIFIED=NO",
            "FPropertyLayoutValidated=NO",
            "BUILD_STATUS=COMPLETE",
        ]
        status = 0
    except Exception as error:
        lines = [
            "SILVER PALACE SDK NAVIGATOR — CP34 INDEX BUILD",
            "================================================",
            f"INPUT_PATH={Path(input_path).expanduser()}",
            f"OUTPUT_PATH={Path(output_path).expanduser()}",
            f"BUILD_ERROR={type(error).__name__}: {error}",
            "SOURCE_SDK_MODIFIED=NO",
            "FPropertyLayoutValidated=NO",
            "BUILD_STATUS=FAILED",
        ]
        status = 1
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"REPORT_PATH={report_path}")
    print(f"REPORT_BYTES={report_path.stat().st_size}")
    print(f"REPORT_SHA256={sha256_file(report_path)}")
    if status:
        raise SystemExit(status)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        self_test()
        return
    parser = argparse.ArgumentParser(
        description="Read-only terminal navigator for the Silver Palace canonical Unreal SDK."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    build_parser = subparsers.add_parser("build", help="Build a local indexed SQLite copy from CP32 gzip")
    build_parser.add_argument("--input", default=str(DEFAULT_INPUT))
    build_parser.add_argument("--output", required=True)
    shell_parser = subparsers.add_parser("shell", help="Open the interactive read-only Navigator")
    shell_parser.add_argument("database")
    check_parser = subparsers.add_parser("check", help="Run read-only database smoke checks")
    check_parser.add_argument("database")
    args = parser.parse_args()
    if args.command == "build":
        build_command(args.input, args.output)
    elif args.command == "shell":
        shell_command(args.database)
    elif args.command == "check":
        check_command(args.database)


if __name__ == "__main__":
    try:
        main()
    except NavigatorError as error:
        print(f"CP34_ERROR={error}", file=sys.stderr)
        raise SystemExit(2)
