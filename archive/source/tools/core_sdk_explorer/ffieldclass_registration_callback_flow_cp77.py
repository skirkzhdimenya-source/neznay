#!/usr/bin/env python3
from __future__ import annotations

import collections
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

try:
    import ida_bytes
    import ida_funcs
    import ida_idaapi
    import ida_nalt
    import ida_segment
    import idautils
    import idc
    IDA_API_AVAILABLE = True
except Exception:
    ida_bytes = None
    ida_funcs = None
    ida_idaapi = None
    ida_nalt = None
    ida_segment = None
    idautils = None
    idc = None
    IDA_API_AVAILABLE = False

try:
    import ida_hexrays
    HEXRAYS_AVAILABLE = True
except Exception:
    ida_hexrays = None
    HEXRAYS_AVAILABLE = False

REPO = "skirkzhdimenya-source/neznay"
BRANCH = "main"
J_TXT_BLOB = "14e89f27bdb478bc3e0357b42366823d5b2cc785"

CONTRACT_PATH = "archive/docs/CP77_FFIELDCLASS_REGISTRATION_CALLBACK_FLOW_CONTRACT.md"
CONTRACT_BLOB = "e95530a9525d44be1b0892f76ba5c19810f9b863"

CP76_REPORT_PATH = (
    "archive/reports/probes/"
    "SilverPalace_FFieldClass_ConstructFn_Incoming_Xrefs_CP76_"
    "20261223_082759_63079.txt"
)
CP76_REPORT_BYTES = 51_708
CP76_REPORT_SHA256 = "e2d2dad9ad6d028b18fd450ad87414fa4ca23ca61705dacc492c049d736dcfef"
CP76_REPORT_GIT_BLOB = "f6c8aab19d44aa2d108fb96aafb7fe1aefb7ed75"
CP76_LOCAL_REPORT = Path("/tmp") / Path(CP76_REPORT_PATH).name

CP75_REPORT_PATH = (
    "archive/reports/probes/"
    "SilverPalace_FFieldClass_ConstructFn_IDA_Association_CP75_"
    "20261223_080201_63079.txt"
)
CP75_REPORT_BYTES = 175_983
CP75_REPORT_SHA256 = "7196c9b2812839a3a561945838170ebc75c7ee79bf4f0ecfe63be6bca2127514"
CP75_REPORT_GIT_BLOB = "c9c6328064827cb86fdf4b1417df4eb665301ede"
CP75_LOCAL_REPORT = Path("/tmp") / Path(CP75_REPORT_PATH).name

EXPECTED_INPUT_PATH = (
    "/Users/denisrazuvaev/Library/Containers/io.playcover.PlayCover/Applications/"
    "com.elementagames.silverpalace.apple.app/SilverPalaceClient"
)
EXPECTED_INPUT_SIZE = 223_521_760
EXPECTED_INPUT_SHA256 = "978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b"
EXPECTED_IMAGEBASE = 0x100000000
IDA_EXECUTE_PERMISSION = 0x4

MAX_OWNER_INSTRUCTIONS = 1024
MAX_HELPER_INSTRUCTIONS = 1024
MAX_HELPER_XREF_ROWS = 128
MAX_PSEUDOCODE_CHARS = 20_000
MAX_HELPER_TARGETS = 24

TAG = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S") + f"_{os.getpid()}"
TMP = Path("/tmp")
OUTPUT = TMP / f"SilverPalace_FFieldClass_Registration_Callback_Flow_CP77_{TAG}.txt"
TERMINAL_LOG = TMP / f"SilverPalace_FFieldClass_Registration_Callback_Flow_CP77_Terminal_{TAG}.txt"
RECEIPT = TMP / f"SilverPalace_FFieldClass_Registration_Callback_Flow_CP77_Finalization_{TAG}.txt"

EVENTS: list[str] = []


def record(value: str) -> None:
    EVENTS.append(str(value))


def fail(message: str) -> None:
    raise RuntimeError(message)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def read_pinned_report(path: Path, expected_bytes: int, expected_sha256: str,
                       expected_blob: str, label: str) -> tuple[str, dict]:
    if not path.is_file():
        fail(f"{label} report is missing: {path}")
    raw = path.read_bytes()
    if len(raw) != expected_bytes:
        fail(f"{label} byte count mismatch: {len(raw)}")
    digest = sha256_bytes(raw)
    blob = git_blob_sha(raw)
    if digest != expected_sha256:
        fail(f"{label} SHA-256 mismatch: {digest}")
    if blob != expected_blob:
        fail(f"{label} Git blob mismatch: {blob}")
    try:
        text = raw.decode("utf-8", "strict")
    except UnicodeDecodeError as exc:
        fail(f"{label} report is not strict UTF-8: {exc}")
    return text, {
        "path": str(path),
        "bytes": len(raw),
        "sha256": digest,
        "git_blob": blob,
    }


def one_value(lines: list[str], prefix: str, label: str) -> str:
    found = [line[len(prefix):] for line in lines if line.startswith(prefix)]
    if len(found) != 1:
        fail(f"{label}: expected one {prefix!r}, found {len(found)}")
    return found[0]


def parse_cp75_targets(text: str) -> list[dict]:
    lines = text.splitlines()
    required = (
        "TARGETS_TOTAL=31",
        "TARGET_BYTE_MATCHED=31/31",
        "TARGET_EXECUTABLE_SEGMENT=31/31",
        "EXACT_FUNCTION_START=31",
        "INSIDE_EXISTING_FUNCTION=0",
        "NO_DEFINED_FUNCTION=0",
        "FUNCTION_DISASSEMBLY_COMPLETE=31",
        "FUNCTION_DISASSEMBLY_TRUNCATED=0",
        "CP75_STATUS=COMPLETE",
        "IDB_MODIFIED=NO",
    )
    for item in required:
        if item not in lines:
            fail(f"CP75 summary control missing: {item}")

    header = re.compile(
        r"^TARGET class=(\S+) runtime_va=(0x[0-9A-Fa-f]+) ida_ea=(0x[0-9A-Fa-f]+)$"
    )
    rows = []
    for index, line in enumerate(lines):
        match = header.match(line)
        if not match:
            continue
        stop = next(
            (j for j in range(index + 1, len(lines))
             if lines[j].startswith("TARGET class=") or lines[j] == "FINAL SUMMARY"),
            len(lines),
        )
        block = lines[index + 1:stop]

        def value(prefix: str) -> str | None:
            values = [x[len(prefix):] for x in block if x.startswith(prefix)]
            return values[0] if len(values) == 1 else None

        name = match.group(1)
        runtime_va = int(match.group(2), 16)
        ida_ea = int(match.group(3), 16)
        if value("  TARGET_STATUS=") != "BYTE_MATCH":
            fail(f"CP75 target byte status is not verified: {name}")
        if value("  BYTE_MATCH=") != "YES":
            fail(f"CP75 byte match is not YES: {name}")
        if value("  FUNCTION_STATUS=") != "EXACT_FUNCTION_START":
            fail(f"CP75 target is not an exact function start: {name}")
        start = value("  FUNCTION_START=")
        end = value("  FUNCTION_END=")
        function_name = value("  FUNCTION_NAME=")
        if start is None or int(start, 16) != ida_ea:
            fail(f"CP75 function-start EA mismatch: {name}")
        if end is None or int(end, 16) <= ida_ea or not function_name:
            fail(f"CP75 function bounds/name missing: {name}")
        rows.append({
            "name": name,
            "runtime_va": runtime_va,
            "ida_ea": ida_ea,
            "function_start": int(start, 16),
            "function_end": int(end, 16),
            "function_name": function_name,
        })

    if len(rows) != 31:
        fail(f"Expected 31 CP75 targets, parsed {len(rows)}")
    if len({x["name"] for x in rows}) != 31:
        fail("CP75 target names are not unique")
    if len({x["ida_ea"] for x in rows}) != 31:
        fail("CP75 target EAs are not unique")
    return rows


def parse_segment_text(value: str) -> dict:
    match = re.match(
        r"name=(.*?) start=(0x[0-9A-Fa-f]+) end=(0x[0-9A-Fa-f]+) "
        r"perm=(0x[0-9A-Fa-f]+) executable=(YES|NO)$",
        value,
    )
    if not match:
        fail(f"Unrecognized CP76 SOURCE_SEGMENT value: {value}")
    return {
        "name": match.group(1),
        "start": int(match.group(2), 16),
        "end": int(match.group(3), 16),
        "perm": int(match.group(4), 16),
        "executable": match.group(5) == "YES",
    }


def parse_owner_text(value: str) -> dict:
    match = re.match(
        r"name=(.*?) start=(0x[0-9A-Fa-f]+) end=(0x[0-9A-Fa-f]+) "
        r"size=(0x[0-9A-Fa-f]+)$",
        value,
    )
    if not match:
        fail(f"Unrecognized CP76 SOURCE_FUNCTION value: {value}")
    return {
        "name": match.group(1),
        "start": int(match.group(2), 16),
        "end": int(match.group(3), 16),
        "size": int(match.group(4), 16),
    }


def classify_report_xref(row: dict) -> str:
    if row["category"] == "CODE":
        if row["type_name"] == "Code_Near_Call":
            return "DIRECT_CALL"
        return "UNEXPECTED_CODE_XREF"
    if row["category"] != "DATA":
        return "UNKNOWN"
    if not row["source_segment"]["executable"]:
        return "NONEXECUTABLE_DATA_REFERENCE"
    if not row["disasm"].upper().startswith("ADRL") or not re.search(r"\bX5\s*,", row["disasm"].upper()):
        return "OTHER_EXECUTABLE_DATA_XREF"
    context = [item["text"] for item in row["context"]]
    if any(re.search(r"\bB\s+(?:j_)?FProperty_RegisterTypeDescriptor\b", item) for item in context):
        return "REGISTRATION_TAIL"
    if any("BL" in item and "sub_107C07530" in item for item in context):
        return "STATIC_INIT"
    return "UNCLASSIFIED_ADRL_X5"


def parse_cp76_report(text: str, cp75_targets: list[dict]) -> tuple[list[dict], dict]:
    lines = text.splitlines()
    required = (
        "TARGETS_TOTAL=31",
        "TARGETS_WITH_XREFS=31",
        "XREFS_TOTAL=39",
        "CODE_XREFS=2",
        "DATA_XREFS=37",
        "UNKNOWN_XREFS=0",
        "TARGETS_WITH_DATA_POINTER_MATCH=0",
        "DATA_POINTER_MATCH_ROWS=0",
        "TARGET_XREF_ENUMERATION_ERRORS=0",
        "CP76_STATUS=COMPLETE",
        "IDB_MODIFIED=NO",
        "CONSTRUCTFN_IDENTIFIED=NO",
        "FPropertyLayoutValidated=NO",
        "STAGE_2=OPEN",
        "STAGE_3_UFUNCTION=BLOCKED",
    )
    for item in required:
        if item not in lines:
            fail(f"CP76 summary control missing: {item}")

    if one_value(lines, "CP75_REPORT_GIT_BLOB=", "CP76 provenance") != CP75_REPORT_GIT_BLOB:
        fail("CP76 report does not pin the expected CP75 report blob")
    if one_value(lines, "IDA_INPUT_SHA256=", "CP76 provenance") != EXPECTED_INPUT_SHA256:
        fail("CP76 report input SHA-256 differs from expected target")

    target_header = re.compile(
        r"^TARGET class=(\S+) runtime_va=(0x[0-9A-Fa-f]+) ida_ea=(0x[0-9A-Fa-f]+)$"
    )
    target_rows = []
    xrefs = []

    for index, line in enumerate(lines):
        match = target_header.match(line)
        if not match:
            continue
        stop = next(
            (j for j in range(index + 1, len(lines))
             if lines[j].startswith("TARGET class=") or lines[j] == "FINAL SUMMARY"),
            len(lines),
        )
        block = lines[index + 1:stop]
        target_name = match.group(1)
        target_ea = int(match.group(3), 16)

        def value(prefix: str) -> str:
            return one_value(block, prefix, f"CP76 target {target_name}")

        row = {
            "name": target_name,
            "runtime_va": int(match.group(2), 16),
            "ida_ea": target_ea,
            "status": value("  TARGET_XREF_STATUS="),
            "returned": int(value("  XREFS_RETURNED=")),
            "code_returned": int(value("  XREFS_CODE_RETURNED=")),
            "data_returned": int(value("  XREFS_DATA_RETURNED=")),
            "unknown_returned": int(value("  XREFS_UNKNOWN_RETURNED=")),
            "emitted": int(value("  XREFS_EMITTED=")),
            "omitted": int(value("  XREFS_OMITTED=")),
        }
        if row["status"] != "OK" or row["omitted"] != 0:
            fail(f"CP76 target is incomplete or omitted xrefs: {target_name}")
        target_rows.append(row)

        xref_re = re.compile(
            r"^\s+XREF\[(\d+)\] from=(0x[0-9A-Fa-f]+) to=(0x[0-9A-Fa-f]+)$"
        )
        positions = [j for j, candidate in enumerate(block) if xref_re.match(candidate)]
        for position, local_index in enumerate(positions):
            xmatch = xref_re.match(block[local_index])
            row_stop = positions[position + 1] if position + 1 < len(positions) else len(block)
            xblock = block[local_index + 1:row_stop]

            def xv(prefix: str) -> str:
                return one_value(xblock, "    " + prefix, f"CP76 xref {target_name}")

            xref = {
                "target_name": target_name,
                "target_ea": int(xmatch.group(3), 16),
                "from": int(xmatch.group(2), 16),
                "index": int(xmatch.group(1)),
                "type_code": int(xv("XREF_TYPE_CODE=")),
                "type_name": xv("XREF_TYPE_NAME="),
                "category": xv("XREF_CATEGORY="),
                "source_segment": parse_segment_text(xv("SOURCE_SEGMENT=")),
                "owner": parse_owner_text(xv("SOURCE_FUNCTION=")),
                "disasm": xv("SOURCE_DISASM="),
                "qword_status": xv("SOURCE_QWORD_STATUS="),
                "context": [],
            }
            if xref["target_ea"] != target_ea:
                fail(f"CP76 xref destination differs from target block: {target_name}")
            for ctx_line in xblock:
                ctx = re.match(r"^\s+CTX ea=(0x[0-9A-Fa-f]+) text=(.*)$", ctx_line)
                if ctx:
                    xref["context"].append({
                        "ea": int(ctx.group(1), 16),
                        "text": ctx.group(2),
                    })
            xref["group"] = classify_report_xref(xref)
            xrefs.append(xref)

    if len(target_rows) != 31 or len(cp75_targets) != 31:
        fail("CP75/CP76 target cardinality is not 31")
    cp75_map = {x["name"]: x for x in cp75_targets}
    if {x["name"] for x in target_rows} != set(cp75_map):
        fail("CP75 and CP76 target class sets differ")
    for row in target_rows:
        prior = cp75_map[row["name"]]
        if row["ida_ea"] != prior["ida_ea"] or row["runtime_va"] != prior["runtime_va"]:
            fail(f"CP75/CP76 target address mismatch: {row['name']}")
        if row["returned"] != row["emitted"] or row["omitted"] != 0:
            fail(f"CP76 emitted-row accounting mismatch: {row['name']}")

    group_counts = collections.Counter(x["group"] for x in xrefs)
    if len(xrefs) != 39:
        fail(f"Expected 39 CP76 xrefs, parsed {len(xrefs)}")
    if group_counts["REGISTRATION_TAIL"] != 25:
        fail(f"Expected 25 registration-tail refs, found {group_counts['REGISTRATION_TAIL']}")
    if group_counts["STATIC_INIT"] != 12:
        fail(f"Expected 12 static-init refs, found {group_counts['STATIC_INIT']}")
    if group_counts["DIRECT_CALL"] != 2:
        fail(f"Expected 2 direct-call refs, found {group_counts['DIRECT_CALL']}")
    if sum(x["category"] == "DATA" for x in xrefs) != 37:
        fail("CP76 DATA category count differs from 37")
    if sum(x["category"] == "CODE" for x in xrefs) != 2:
        fail("CP76 CODE category count differs from 2")
    if any(x["group"] in ("UNKNOWN", "UNEXPECTED_CODE_XREF",
                          "NONEXECUTABLE_DATA_REFERENCE", "OTHER_EXECUTABLE_DATA_XREF",
                          "UNCLASSIFIED_ADRL_X5") for x in xrefs):
        fail("CP76 contains an xref outside the three established groups")
    if any(not x["source_segment"]["executable"] for x in xrefs if x["category"] == "DATA"):
        fail("A CP76 DATA-category source is not executable")
    if any(not x["disasm"].upper().startswith("ADRL") or
           not re.search(r"\bX5\s*,", x["disasm"].upper())
           for x in xrefs if x["group"] in ("REGISTRATION_TAIL", "STATIC_INIT")):
        fail("An ADRL X5 reference has an unexpected source instruction")
    if any(x["qword_status"] != "NOT_APPLICABLE_EXECUTABLE_SOURCE"
           for x in xrefs if x["category"] == "DATA"):
        fail("CP76 executable-source qword scope differs from expected")

    direct_calls = [x for x in xrefs if x["group"] == "DIRECT_CALL"]
    if {x["target_name"] for x in direct_calls} != {"Int64Property", "SetProperty"}:
        fail("Direct Code_Near_Call target classes differ from CP76 contract")
    if any(x["owner"]["start"] != 0x101346B2C for x in direct_calls):
        fail("Direct-call owner function differs from CP76 contract")

    owner_starts = {x["owner"]["start"] for x in xrefs}
    if len(owner_starts) != 38:
        fail(f"Expected 38 unique owner functions, found {len(owner_starts)}")

    return xrefs, {
        "targets": len(target_rows),
        "xrefs": len(xrefs),
        "groups": dict(group_counts),
        "owner_functions": len(owner_starts),
        "target_rows": target_rows,
    }


def input_identity() -> dict:
    try:
        path = Path(idc.get_input_file_path()).resolve()
    except Exception as exc:
        fail(f"IDA input path unavailable: {type(exc).__name__}: {exc}")
    if not path.is_file():
        fail(f"IDA input file is missing: {path}")
    size = path.stat().st_size
    digest = sha256_file(path)
    try:
        imagebase = int(ida_nalt.get_imagebase())
    except Exception as exc:
        fail(f"IDA imagebase unavailable: {type(exc).__name__}: {exc}")
    identity = {"path": str(path), "size": size, "sha256": digest, "imagebase": imagebase}
    if identity["path"] != EXPECTED_INPUT_PATH:
        fail(f"IDA input path mismatch: {identity['path']}")
    if size != EXPECTED_INPUT_SIZE:
        fail(f"IDA input size mismatch: {size}")
    if digest != EXPECTED_INPUT_SHA256:
        fail(f"IDA input SHA-256 mismatch: {digest}")
    if imagebase != EXPECTED_IMAGEBASE:
        fail(f"IDA imagebase mismatch: 0x{imagebase:X}")
    return identity


def segment_info(ea: int) -> dict | None:
    try:
        seg = ida_segment.getseg(int(ea))
    except Exception:
        return None
    if seg is None:
        return None
    perm = int(getattr(seg, "perm", 0))
    return {
        "name": ida_segment.get_segm_name(seg),
        "start": int(seg.start_ea),
        "end": int(seg.end_ea),
        "perm": perm,
        "executable": bool(perm & IDA_EXECUTE_PERMISSION),
    }


def function_info(ea: int) -> dict | None:
    try:
        fn = ida_funcs.get_func(int(ea))
    except Exception:
        fn = None
    if fn is None:
        return None
    start, end = int(fn.start_ea), int(fn.end_ea)
    if end <= start:
        return None
    try:
        name = idc.get_func_name(start) or idc.get_name(start) or "<unnamed>"
    except Exception:
        name = "<name-unavailable>"
    return {"start": start, "end": end, "size": end - start, "name": name}


def verify_live_xref(row: dict) -> dict:
    target = row["target_ea"]
    source = row["from"]
    try:
        refs = list(idautils.XrefsTo(int(target), 0))
    except Exception as exc:
        fail(f"XrefsTo failed for target {row['target_name']}: {type(exc).__name__}: {exc}")
    matching = [
        ref for ref in refs
        if int(getattr(ref, "frm", -1)) == source
        and int(getattr(ref, "to", target)) == target
        and int(getattr(ref, "type", -1)) == row["type_code"]
    ]
    if len(matching) != 1:
        fail(f"Live IDA xref mismatch at 0x{source:X} -> 0x{target:X}")
    try:
        type_name = str(idautils.XrefTypeName(row["type_code"]))
    except Exception:
        type_name = ""
    if type_name != row["type_name"]:
        fail(f"Live IDA xref type name mismatch at 0x{source:X}: {type_name}")

    owner = function_info(source)
    if owner is None:
        fail(f"Live IDA source has no owner function: 0x{source:X}")
    if owner["start"] != row["owner"]["start"] or owner["end"] != row["owner"]["end"]:
        fail(f"Live IDA owner boundary mismatch at 0x{source:X}")

    mnemonic = (idc.print_insn_mnem(source) or "").upper()
    if row["group"] in ("REGISTRATION_TAIL", "STATIC_INIT"):
        if mnemonic != "ADRL":
            fail(f"Expected ADRL at 0x{source:X}, found {mnemonic}")
        operand_target = int(idc.get_operand_value(source, 1))
    else:
        if mnemonic != "BL":
            fail(f"Expected BL at direct-call source 0x{source:X}, found {mnemonic}")
        operand_target = int(idc.get_operand_value(source, 0))
    if operand_target != target:
        fail(f"Live instruction operand target mismatch at 0x{source:X}")
    return {"owner": owner, "mnemonic": mnemonic, "operand_target": operand_target}


def direct_transfer(ea: int, mnemonic: str) -> int | None:
    mnemonic = mnemonic.upper()
    if mnemonic not in ("B", "BL") and not mnemonic.startswith("B."):
        return None
    try:
        value = int(idc.get_operand_value(int(ea), 0))
    except Exception:
        return None
    badaddr = int(getattr(ida_idaapi, "BADADDR", 0xFFFFFFFFFFFFFFFF))
    if value == badaddr or value < 0:
        return None
    return value


def disassemble_function(info: dict, max_instructions: int) -> dict:
    start, end = info["start"], info["end"]
    if start >= end:
        return {"status": "INVALID_BOUNDS", "instructions": [], "truncated": False}
    try:
        all_items = [int(ea) for ea in idautils.FuncItems(start) if start <= int(ea) < end]
    except Exception as exc:
        return {
            "status": f"ENUMERATION_ERROR:{type(exc).__name__}",
            "instructions": [],
            "truncated": False,
        }
    truncated = len(all_items) > max_instructions
    items = []
    for ea in all_items[:max_instructions]:
        try:
            mnemonic = (idc.print_insn_mnem(ea) or "").upper()
            text = idc.generate_disasm_line(ea, 0) or "<no-disassembly>"
            size = int(idc.get_item_size(ea) or 0)
            target = direct_transfer(ea, mnemonic)
            items.append({
                "ea": ea,
                "size": size,
                "mnemonic": mnemonic,
                "text": text,
                "target": target,
            })
        except Exception as exc:
            items.append({
                "ea": ea,
                "size": 0,
                "mnemonic": "<ERROR>",
                "text": f"<decode-error:{type(exc).__name__}>",
                "target": None,
            })
    decode_errors = sum(x["mnemonic"] == "<ERROR>" or x["size"] <= 0 for x in items)
    return {
        "status": "OK" if not decode_errors else "DECODE_ERRORS",
        "instructions": items,
        "total_instructions": len(all_items),
        "decoded_instructions": len(items),
        "decode_errors": decode_errors,
        "truncated": truncated,
    }


def local_context(start: int, end: int, center: int, before: int = 6, after: int = 12) -> list[dict]:
    addresses = []
    cursor = center
    for _ in range(before):
        try:
            prev = int(idc.prev_head(cursor, start))
        except Exception:
            break
        if prev == cursor or prev < start or prev >= end:
            break
        addresses.append(prev)
        cursor = prev
    addresses.reverse()
    addresses.append(center)
    cursor = center
    for _ in range(after):
        try:
            nxt = int(idc.next_head(cursor, end))
        except Exception:
            break
        if nxt == cursor or nxt < start or nxt >= end:
            break
        addresses.append(nxt)
        cursor = nxt
    result = []
    for ea in addresses:
        try:
            result.append({
                "ea": ea,
                "text": idc.generate_disasm_line(ea, 0) or "<no-disassembly>",
            })
        except Exception as exc:
            result.append({"ea": ea, "text": f"<disassembly-error:{type(exc).__name__}>"})
    return result


def decompile_function(ea: int) -> tuple[str, str]:
    if not HEXRAYS_AVAILABLE:
        return "UNAVAILABLE", ""
    try:
        if hasattr(ida_hexrays, "init_hexrays_plugin") and not ida_hexrays.init_hexrays_plugin():
            return "PLUGIN_UNAVAILABLE", ""
        fn = ida_funcs.get_func(int(ea))
        if fn is None:
            return "NO_FUNCTION", ""
        cfunc = ida_hexrays.decompile(fn)
        if cfunc is None:
            return "NO_PSEUDOCODE", ""
        content = str(cfunc)
        if len(content) > MAX_PSEUDOCODE_CHARS:
            return "TRUNCATED", content[:MAX_PSEUDOCODE_CHARS]
        return "OK", content
    except Exception as exc:
        return f"ERROR:{type(exc).__name__}", ""


def helper_xrefs(ea: int) -> dict:
    try:
        refs = list(idautils.XrefsTo(int(ea), 0))
    except Exception as exc:
        return {"status": f"ERROR:{type(exc).__name__}", "total": 0, "rows": []}
    counts = collections.Counter()
    rows = []
    for ref in refs:
        source = int(getattr(ref, "frm", 0))
        type_code = int(getattr(ref, "type", -1))
        try:
            type_name = str(idautils.XrefTypeName(type_code))
        except Exception:
            type_name = f"UNKNOWN_{type_code}"
        category = "CODE" if type_name.startswith("Code_") else (
            "DATA" if type_name.startswith("Data_") else "UNKNOWN"
        )
        counts[category] += 1
        if len(rows) < MAX_HELPER_XREF_ROWS:
            owner = function_info(source)
            rows.append({
                "from": source,
                "type": type_name,
                "category": category,
                "owner": owner,
                "disasm": idc.generate_disasm_line(source, 0) or "<no-disassembly>",
            })
    return {
        "status": "OK",
        "total": len(refs),
        "code": counts["CODE"],
        "data": counts["DATA"],
        "unknown": counts["UNKNOWN"],
        "emitted": len(rows),
        "omitted": max(0, len(refs) - len(rows)),
        "rows": rows,
    }


def format_function_block(lines: list[str], label: str, info: dict, dump: dict,
                          pseudocode: tuple[str, str] | None = None,
                          xrefs: dict | None = None) -> None:
    lines.extend([
        "",
        f"{label} name={info['name']} start=0x{info['start']:X} "
        f"end=0x{info['end']:X} size=0x{info['size']:X}",
        f"  DISASSEMBLY_STATUS={dump['status']}",
        f"  INSTRUCTIONS_TOTAL={dump.get('total_instructions', 0)}",
        f"  INSTRUCTIONS_DECODED={dump.get('decoded_instructions', 0)}",
        f"  DECODE_ERRORS={dump.get('decode_errors', 0)}",
        f"  TRUNCATED={'YES' if dump.get('truncated') else 'NO'}",
    ])
    for item in dump.get("instructions", []):
        target = "" if item["target"] is None else f" target=0x{item['target']:X}"
        lines.append(
            f"  INS ea=0x{item['ea']:X} size=0x{item['size']:X} "
            f"mnemonic={item['mnemonic']}{target} text={item['text']}"
        )
    x5_items = [
        item for item in dump.get("instructions", [])
        if re.search(r"\b[WX]5\b", item["text"])
    ]
    store_items = [
        item for item in dump.get("instructions", [])
        if item["mnemonic"].startswith(("STR", "STUR"))
    ]
    lines.append(f"  X5_W5_INSTRUCTIONS={len(x5_items)}")
    for item in x5_items:
        lines.append(f"  X5_USE ea=0x{item['ea']:X} text={item['text']}")
    lines.append(f"  STORE_INSTRUCTIONS={len(store_items)}")
    for item in store_items:
        lines.append(f"  STORE ea=0x{item['ea']:X} text={item['text']}")
    if xrefs is not None:
        lines.append(
            f"  INCOMING_XREFS status={xrefs['status']} total={xrefs['total']} "
            f"code={xrefs.get('code', 0)} data={xrefs.get('data', 0)} "
            f"unknown={xrefs.get('unknown', 0)} emitted={xrefs.get('emitted', 0)} "
            f"omitted={xrefs.get('omitted', 0)}"
        )
        for item in xrefs.get("rows", []):
            owner = item["owner"]
            owner_text = "NONE" if owner is None else (
                f"{owner['name']}@0x{owner['start']:X}"
            )
            lines.append(
                f"  HELPER_XREF from=0x{item['from']:X} type={item['type']} "
                f"category={item['category']} owner={owner_text} "
                f"disasm={item['disasm']}"
            )
    if pseudocode is not None:
        status, content = pseudocode
        lines.append(f"  DECOMPILATION_STATUS={status}")
        if content:
            lines.append("  PSEUDOCODE_BEGIN")
            lines.extend("  " + line for line in content.splitlines())
            lines.append("  PSEUDOCODE_END")


def build_report(identity: dict, cp75_meta: dict, cp76_meta: dict,
                 xrefs: list[dict], verified: list[dict],
                 owner_dumps: dict, helper_dumps: dict,
                 helper_roles: dict, status: str) -> str:
    lines = [
        "SILVER PALACE FFIELDCLASS REGISTRATION CALLBACK FLOW — CP77",
        f"CP77_TAG={TAG}",
        f"CONTRACT_PATH={CONTRACT_PATH}",
        f"CONTRACT_BLOB={CONTRACT_BLOB}",
        f"CP76_REPORT_PATH={CP76_REPORT_PATH}",
        f"CP76_REPORT_BYTES={cp76_meta['bytes']}",
        f"CP76_REPORT_SHA256={cp76_meta['sha256']}",
        f"CP76_REPORT_GIT_BLOB={cp76_meta['git_blob']}",
        f"CP75_REPORT_PATH={CP75_REPORT_PATH}",
        f"CP75_REPORT_BYTES={cp75_meta['bytes']}",
        f"CP75_REPORT_SHA256={cp75_meta['sha256']}",
        f"CP75_REPORT_GIT_BLOB={cp75_meta['git_blob']}",
        f"IDA_INPUT_PATH={identity['path']}",
        f"IDA_INPUT_SIZE={identity['size']}",
        f"IDA_INPUT_SHA256={identity['sha256']}",
        f"IDA_IMAGEBASE=0x{identity['imagebase']:X}",
        "IDA_READ_ONLY=YES",
        "",
        "A. CP76 XREF GROUPS",
        f"XREFS_TOTAL={len(xrefs)}",
        f"XREFS_ADRL_X5={sum(x['group'] in ('REGISTRATION_TAIL', 'STATIC_INIT') for x in xrefs)}",
        f"XREFS_REGISTRATION_TAIL={sum(x['group'] == 'REGISTRATION_TAIL' for x in xrefs)}",
        f"XREFS_STATIC_INIT={sum(x['group'] == 'STATIC_INIT' for x in xrefs)}",
        f"XREFS_DIRECT_CALL={sum(x['group'] == 'DIRECT_CALL' for x in xrefs)}",
        f"OWNER_FUNCTIONS_UNIQUE={len(owner_dumps)}",
        "",
        "B. XREF ROWS AND LIVE IDA VERIFICATION",
    ]
    for row, live in zip(xrefs, verified):
        lines.extend([
            f"XREF target_class={row['target_name']} target_ea=0x{row['target_ea']:X} "
            f"from=0x{row['from']:X} type={row['type_name']} group={row['group']}",
            f"  CP76_OWNER={row['owner']['name']} start=0x{row['owner']['start']:X} "
            f"end=0x{row['owner']['end']:X}",
            f"  LIVE_OWNER={live['owner']['name']} start=0x{live['owner']['start']:X} "
            f"end=0x{live['owner']['end']:X}",
            f"  LIVE_MNEMONIC={live['mnemonic']} LIVE_OPERAND_TARGET=0x{live['operand_target']:X}",
            f"  CP76_SOURCE_DISASM={row['disasm']}",
        ])
        for ctx in row["context"]:
            lines.append(f"  CP76_CTX ea=0x{ctx['ea']:X} text={ctx['text']}")

    lines.extend(["", "C. COMPLETE XREF-OWNER FUNCTION BODIES"])
    for start in sorted(owner_dumps):
        info, dump = owner_dumps[start]
        label = "OWNER_FUNCTION"
        format_function_block(lines, label, info, dump)

    lines.extend(["", "D. UNIQUE HELPER TARGETS AND THEIR BODIES"])
    for ea in sorted(helper_dumps):
        entry = helper_dumps[ea]
        roles = ",".join(sorted(helper_roles.get(ea, set())))
        lines.append(f"HELPER_ROLE ea=0x{ea:X} roles={roles}")
        format_function_block(
            lines,
            "HELPER_FUNCTION",
            entry["info"],
            entry["dump"],
            pseudocode=entry["pseudocode"],
            xrefs=entry["xrefs"],
        )

    owner_errors = sum(
        dump["status"] != "OK" or dump.get("truncated", False)
        for _, dump in owner_dumps.values()
    )
    helper_errors = sum(
        entry["dump"]["status"] != "OK" or entry["dump"].get("truncated", False)
        for entry in helper_dumps.values()
    )
    lines.extend([
        "",
        "FINAL SUMMARY",
        f"CP77_STATUS={status}",
        "CP76_REPORT_HASH_MATCH=YES",
        "CP75_REPORT_HASH_MATCH=YES",
        "IDA_INPUT_IDENTITY_MATCH=YES",
        f"TARGETS_TOTAL={cp76_meta['targets']}",
        f"XREFS_TOTAL={cp76_meta['xrefs']}",
        f"XREFS_ADRL_X5={sum(x['group'] in ('REGISTRATION_TAIL', 'STATIC_INIT') for x in xrefs)}",
        f"XREFS_REGISTRATION_TAIL={cp76_meta['groups'].get('REGISTRATION_TAIL', 0)}",
        f"XREFS_STATIC_INIT={cp76_meta['groups'].get('STATIC_INIT', 0)}",
        f"XREFS_DIRECT_CALL={cp76_meta['groups'].get('DIRECT_CALL', 0)}",
        f"OWNER_FUNCTIONS_TOTAL={len(owner_dumps)}",
        f"OWNER_FUNCTION_ERRORS_OR_TRUNCATIONS={owner_errors}",
        f"HELPER_FUNCTIONS_INSPECTED={len(helper_dumps)}",
        f"HELPER_FUNCTION_ERRORS_OR_TRUNCATIONS={helper_errors}",
        f"IDB_MODIFIED=NO",
        "RENAMES=0 COMMENTS=0 PATCHES=0 TYPES=0 ENUMS=0 STRUCTURES=0 SEGMENTS=0 FLAGS=0 FUNCTIONS_CREATED=0 XREFS_CREATED=0 DATA_ITEMS_CREATED=0",
        "CORE_READ=NO SQLITE_READ=NO LIVE_PROCESS_ACCESS=NO DEBUGGER_USED=NO FRIDA_USED=NO GAME_MEMORY_WRITTEN=NO",
        "CONSTRUCTFN_IDENTIFIED=NO",
        "FPropertyLayoutValidated=NO",
        "STAGE_2=OPEN",
        "STAGE_3_UFUNCTION=BLOCKED",
    ])
    return "\n".join(lines) + "\n"


def run_probe() -> tuple[str, dict, dict, dict]:
    if not IDA_API_AVAILABLE:
        fail("IDA Python APIs are unavailable; run from the existing SilverPalaceClient IDA database")

    cp76_text, cp76_meta = read_pinned_report(
        CP76_LOCAL_REPORT, CP76_REPORT_BYTES, CP76_REPORT_SHA256,
        CP76_REPORT_GIT_BLOB, "CP76"
    )
    cp75_text, cp75_meta = read_pinned_report(
        CP75_LOCAL_REPORT, CP75_REPORT_BYTES, CP75_REPORT_SHA256,
        CP75_REPORT_GIT_BLOB, "CP75"
    )
    cp75_targets = parse_cp75_targets(cp75_text)
    xrefs, cp76_meta_parsed = parse_cp76_report(cp76_text, cp75_targets)
    identity = input_identity()

    verified = [verify_live_xref(row) for row in xrefs]

    owner_rows = {}
    for row in xrefs:
        owner_rows[row["owner"]["start"]] = row["owner"]

    owner_dumps = {}
    for start, expected in sorted(owner_rows.items()):
        current = function_info(start)
        if current is None or current["start"] != start:
            fail(f"Owner function boundary unavailable at 0x{start:X}")
        if current["end"] != expected["end"]:
            fail(f"Owner function end mismatch at 0x{start:X}")
        dump = disassemble_function(current, MAX_OWNER_INSTRUCTIONS)
        owner_dumps[start] = (current, dump)

    helper_roles: dict[int, set[str]] = collections.defaultdict(set)
    target_eas = {row["target_ea"] for row in xrefs}

    for row in xrefs:
        if row["group"] == "DIRECT_CALL":
            continue
        owner_start = row["owner"]["start"]
        owner_info = owner_dumps[owner_start][0]
        body = owner_dumps[owner_start][1]["instructions"]
        after = [item for item in body if item["ea"] > row["from"]]
        if row["group"] == "REGISTRATION_TAIL":
            candidates = [
                item for item in after
                if item["mnemonic"] == "B" and item["target"] is not None
            ]
            if not candidates:
                fail(f"No direct tail B after registration ADRL at 0x{row['from']:X}")
            transfer = candidates[-1]
            helper_roles[transfer["target"]].add("REGISTRATION_TAIL")
        elif row["group"] == "STATIC_INIT":
            # The initialization helpers may run both before and after the ADRL.
            calls = [
                item for item in owner_dumps[owner_start][1]["instructions"]
                if item["mnemonic"] == "BL" and item["target"] is not None
            ]
            if not calls:
                fail(f"No direct BL in static-init wrapper at 0x{row['from']:X}")
            for call in calls:
                if call["target"] not in target_eas:
                    helper_roles[call["target"]].add("STATIC_INIT_WRAPPER_CALL")

    if len(helper_roles) > MAX_HELPER_TARGETS:
        fail(f"Unique helper target count exceeds bound: {len(helper_roles)}")

    helper_dumps = {}
    for ea, roles in sorted(helper_roles.items()):
        seg = segment_info(ea)
        if seg is None or not seg["executable"]:
            record(f"HELPER_NO_EXECUTABLE_SEGMENT ea=0x{ea:X}")
            continue
        info = function_info(ea)
        if info is None:
            record(f"HELPER_NO_FUNCTION ea=0x{ea:X}")
            continue
        if info["start"] != ea:
            record(f"HELPER_NOT_FUNCTION_START ea=0x{ea:X} function_start=0x{info['start']:X}")
        dump = disassemble_function(info, MAX_HELPER_INSTRUCTIONS)
        pseudocode = decompile_function(info["start"])
        xrefs_info = helper_xrefs(info["start"])
        helper_dumps[ea] = {
            "info": info,
            "dump": dump,
            "pseudocode": pseudocode,
            "xrefs": xrefs_info,
        }

    status = "COMPLETE"
    if any(dump["status"] != "OK" or dump.get("truncated", False)
           for _, dump in owner_dumps.values()):
        status = "PARTIAL"
    if any(entry["dump"]["status"] != "OK" or entry["dump"].get("truncated", False)
           for entry in helper_dumps.values()):
        status = "PARTIAL"
    if not helper_dumps:
        status = "PARTIAL"

    report = build_report(
        identity, cp75_meta, cp76_meta, xrefs, verified,
        owner_dumps, helper_dumps, helper_roles, status
    )
    stats = {
        "status": status,
        "xrefs": len(xrefs),
        "owners": len(owner_dumps),
        "helpers": len(helper_dumps),
        "registration": sum(x["group"] == "REGISTRATION_TAIL" for x in xrefs),
        "static_init": sum(x["group"] == "STATIC_INIT" for x in xrefs),
        "direct_calls": sum(x["group"] == "DIRECT_CALL" for x in xrefs),
    }
    return report, identity, stats, {"cp75": cp75_meta, "cp76": cp76_meta}


def copy_clipboard(content: str) -> str:
    try:
        process = subprocess.run(
            ["pbcopy"],
            input=content.encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        return "OK" if process.returncode == 0 else f"ERROR_EXIT_{process.returncode}"
    except Exception as exc:
        return f"ERROR_{type(exc).__name__}"


def archive_with_gh(relative_path: str, data: bytes) -> dict:
    gh = shutil.which("gh")
    if not gh:
        for candidate in ("/opt/homebrew/bin/gh", "/usr/local/bin/gh"):
            if Path(candidate).is_file():
                gh = candidate
                break
    if not gh:
        return {"status": "SKIPPED_GH_NOT_FOUND"}

    work = TMP / f"cp77_archive_{TAG}"
    work.mkdir(parents=True, exist_ok=True)

    def call(args: list[str], check: bool = True) -> tuple[int, bytes, str]:
        process = subprocess.run(
            [gh] + args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        error = process.stderr.decode("utf-8", "replace")
        if check and process.returncode:
            raise RuntimeError(
                f"gh command failed ({process.returncode}): {error[-1200:]}"
            )
        return process.returncode, process.stdout, error

    try:
        rc, _, error = call(["auth", "status"], check=False)
        if rc:
            raise RuntimeError("GitHub CLI authentication unavailable: " + error[-1200:])

        _, root_raw, _ = call(["api", f"repos/{REPO}/contents?ref={BRANCH}"])
        root = json.loads(root_raw)
        root_names = sorted(item.get("name", "") for item in root)
        if root_names != ["archive", "j.txt"]:
            raise RuntimeError(f"Repository root invariant failed: {root_names}")

        _, j_raw, _ = call(["api", f"repos/{REPO}/contents/j.txt?ref={BRANCH}"])
        j_item = json.loads(j_raw)
        if j_item.get("sha") != J_TXT_BLOB:
            raise RuntimeError(f"j.txt blob invariant failed: {j_item.get('sha')}")

        endpoint = f"repos/{REPO}/contents/{relative_path}"
        exists_rc, existing_raw, exists_error = call(
            ["api", endpoint + "?ref=" + BRANCH], check=False
        )
        expected_blob = git_blob_sha(data)
        if exists_rc == 0:
            existing = json.loads(existing_raw)
            if existing.get("sha") != expected_blob:
                raise RuntimeError(f"Refusing to overwrite archive path: {relative_path}")
            _, readback, _ = call([
                "api", "-H", "Accept: application/vnd.github.raw",
                endpoint + "?ref=" + BRANCH,
            ])
            if readback != data:
                raise RuntimeError(f"Existing archive bytes differ: {relative_path}")
            status = "ALREADY_PRESENT_VERIFIED"
            blob = expected_blob
            commit = "ALREADY_PRESENT"
        else:
            if "404" not in exists_error:
                raise RuntimeError(f"Archive existence check failed: {exists_error[-1200:]}")
            payload = {
                "message": f"Archive Silver Palace CP77 {Path(relative_path).name}",
                "content": __import__("base64").b64encode(data).decode("ascii"),
                "branch": BRANCH,
            }
            payload_path = work / (Path(relative_path).name + ".json")
            payload_path.write_text(
                json.dumps(payload, separators=(",", ":")),
                encoding="utf-8",
            )
            _, uploaded_raw, _ = call([
                "api", "--method", "PUT", endpoint, "--input", str(payload_path)
            ])
            uploaded = json.loads(uploaded_raw)
            blob = uploaded.get("content", {}).get("sha")
            if blob != expected_blob:
                raise RuntimeError(f"Uploaded Git blob mismatch: {blob}")
            _, readback, _ = call([
                "api", "-H", "Accept: application/vnd.github.raw",
                endpoint + "?ref=" + BRANCH,
            ])
            if readback != data:
                raise RuntimeError(f"Byte-identical archive readback failed: {relative_path}")
            commit = uploaded.get("commit", {}).get("sha")
            status = "UPLOADED_AND_VERIFIED"

        _, tree_raw, _ = call([
            "api", f"repos/{REPO}/git/trees/{BRANCH}?recursive=1"
        ])
        tree = json.loads(tree_raw)
        if tree.get("truncated") is not False:
            raise RuntimeError("Repository recursive tree is truncated or missing flag")
        if not any(item.get("path") == relative_path for item in tree.get("tree", [])):
            raise RuntimeError(f"Archived path absent from recursive tree: {relative_path}")

        _, root_after_raw, _ = call(["api", f"repos/{REPO}/contents?ref={BRANCH}"])
        root_after = sorted(item.get("name", "") for item in json.loads(root_after_raw))
        _, j_after_raw, _ = call(["api", f"repos/{REPO}/contents/j.txt?ref={BRANCH}"])
        j_after = json.loads(j_after_raw)
        if root_after != ["archive", "j.txt"] or j_after.get("sha") != J_TXT_BLOB:
            raise RuntimeError("Repository root or j.txt invariant changed")

        return {
            "status": status,
            "path": relative_path,
            "commit": commit,
            "blob": blob,
            "bytes": len(data),
            "sha256": sha256_bytes(data),
            "tree_entries": len(tree.get("tree", [])),
            "j_txt_blob": j_after.get("sha"),
        }
    except Exception as exc:
        return {"status": "FAILED", "error": f"{type(exc).__name__}: {exc}"}


def finalize_archive(report_text: str, identity: dict, stats: dict,
                     metadata: dict) -> dict:
    for path in (OUTPUT, TERMINAL_LOG, RECEIPT):
        if path.exists():
            fail(f"Refusing to overwrite existing CP77 output: {path}")

    report_bytes = report_text.encode("utf-8")
    with OUTPUT.open("xb") as handle:
        handle.write(report_bytes)
    clipboard = copy_clipboard(report_text)

    EVENTS.extend([
        f"CP77_TAG={TAG}",
        f"CP77_REPORT={OUTPUT}",
        f"CP77_REPORT_BYTES={len(report_bytes)}",
        f"CP77_REPORT_SHA256={sha256_bytes(report_bytes)}",
        f"CP77_REPORT_GIT_BLOB={git_blob_sha(report_bytes)}",
        f"CLIPBOARD_STATUS={clipboard}",
    ])
    terminal_text = "\n".join(EVENTS) + "\n" + report_text
    TERMINAL_LOG.write_text(terminal_text, encoding="utf-8")

    report_archive = archive_with_gh(
        "archive/reports/probes/" + OUTPUT.name, report_bytes
    )
    terminal_archive = archive_with_gh(
        "archive/reports/probes/" + TERMINAL_LOG.name, TERMINAL_LOG.read_bytes()
    )

    receipt_lines = [
        "SILVER PALACE CP77 FINALIZATION RECEIPT",
        f"CP77_TAG={TAG}",
        f"CP77_STATUS={stats['status']}",
        "IDA_READ_ONLY=YES",
        f"IDA_INPUT_PATH={identity['path']}",
        f"IDA_INPUT_SIZE={identity['size']}",
        f"IDA_INPUT_SHA256={identity['sha256']}",
        f"IDA_IMAGEBASE=0x{identity['imagebase']:X}",
        f"CP76_REPORT_BLOB={metadata['cp76']['git_blob']}",
        f"CP75_REPORT_BLOB={metadata['cp75']['git_blob']}",
        f"XREFS_TOTAL={stats['xrefs']}",
        f"XREFS_REGISTRATION_TAIL={stats['registration']}",
        f"XREFS_STATIC_INIT={stats['static_init']}",
        f"XREFS_DIRECT_CALL={stats['direct_calls']}",
        f"OWNER_FUNCTIONS={stats['owners']}",
        f"HELPER_FUNCTIONS={stats['helpers']}",
        "IDB_MODIFIED=NO",
        "RENAMES=0 COMMENTS=0 PATCHES=0 TYPES=0 ENUMS=0 STRUCTURES=0 SEGMENTS=0 FLAGS=0 FUNCTIONS_CREATED=0 XREFS_CREATED=0 DATA_ITEMS_CREATED=0",
        "CORE_READ=NO SQLITE_READ=NO LIVE_PROCESS_ACCESS=NO DEBUGGER_USED=NO FRIDA_USED=NO GAME_MEMORY_WRITTEN=NO",
        "CONSTRUCTFN_IDENTIFIED=NO",
        "FPropertyLayoutValidated=NO",
        "STAGE_2=OPEN",
        "STAGE_3_UFUNCTION=BLOCKED",
        "REPORT_ARCHIVE=" + json.dumps(report_archive, sort_keys=True),
        "TERMINAL_LOG_ARCHIVE=" + json.dumps(terminal_archive, sort_keys=True),
    ]
    receipt_text = "\n".join(receipt_lines) + "\n"
    RECEIPT.write_text(receipt_text, encoding="utf-8")
    receipt_archive = archive_with_gh(
        "archive/reports/probes/" + RECEIPT.name, receipt_text.encode("utf-8")
    )
    return {
        "report": report_archive,
        "terminal": terminal_archive,
        "receipt": receipt_archive,
        "status": stats["status"],
    }


def finalize_failure(exc: Exception) -> dict:
    failure = f"CP77_FAILURE={type(exc).__name__}: {exc}"
    report_text = "\n".join([
        "SILVER PALACE FFIELDCLASS REGISTRATION CALLBACK FLOW — CP77 FAILURE",
        f"CP77_TAG={TAG}",
        f"CONTRACT_PATH={CONTRACT_PATH}",
        f"CONTRACT_BLOB={CONTRACT_BLOB}",
        failure,
        "IDA_READ_ONLY=YES",
        "CONSTRUCTFN_IDENTIFIED=NO",
        "FPropertyLayoutValidated=NO",
        "STAGE_2=OPEN",
        "STAGE_3_UFUNCTION=BLOCKED",
    ]) + "\n"
    report_bytes = report_text.encode("utf-8")
    try:
        OUTPUT.write_bytes(report_bytes)
        TERMINAL_LOG.write_text(failure + "\n", encoding="utf-8")
        report_archive = archive_with_gh(
            "archive/reports/probes/" + OUTPUT.name, report_bytes
        )
        log_archive = archive_with_gh(
            "archive/reports/probes/" + TERMINAL_LOG.name,
            TERMINAL_LOG.read_bytes(),
        )
        receipt_text = "\n".join([
            "SILVER PALACE CP77 FAILURE RECEIPT",
            f"CP77_TAG={TAG}",
            "CP77_STATUS=FAILED",
            failure,
            "IDA_READ_ONLY=YES",
            "CONSTRUCTFN_IDENTIFIED=NO",
            "FPropertyLayoutValidated=NO",
            "STAGE_2=OPEN",
            "STAGE_3_UFUNCTION=BLOCKED",
            "REPORT_ARCHIVE=" + json.dumps(report_archive, sort_keys=True),
            "TERMINAL_LOG_ARCHIVE=" + json.dumps(log_archive, sort_keys=True),
        ]) + "\n"
        RECEIPT.write_text(receipt_text, encoding="utf-8")
        receipt_archive = archive_with_gh(
            "archive/reports/probes/" + RECEIPT.name,
            receipt_text.encode("utf-8"),
        )
        return {
            "report": report_archive,
            "terminal": log_archive,
            "receipt": receipt_archive,
        }
    except Exception as archive_exc:
        return {"status": "FAILURE_FINALIZATION_ERROR", "error": str(archive_exc)}


def main() -> None:
    try:
        report_text, identity, stats, metadata = run_probe()
        archived = finalize_archive(report_text, identity, stats, metadata)
        print(
            f"CP77 completed: status={stats['status']} xrefs={stats['xrefs']} "
            f"wrappers={stats['owners']} helpers={stats['helpers']} report={OUTPUT.name}",
            flush=True,
        )
        print(
            f"CP77 archive: report={archived['report'].get('status')} "
            f"terminal={archived['terminal'].get('status')} "
            f"receipt={archived['receipt'].get('status')}",
            flush=True,
        )
    except Exception as exc:
        archived = finalize_failure(exc)
        print(
            f"CP77 failed: {type(exc).__name__}: {exc}; "
            f"report={archived.get('report', {}).get('status', 'UNKNOWN')} "
            f"log={archived.get('terminal', {}).get('status', 'UNKNOWN')}",
            flush=True,
        )


if __name__ == "__main__":
    main()
