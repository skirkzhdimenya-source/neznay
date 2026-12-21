#!/usr/bin/env python3
import collections
import datetime
import gzip
import hashlib
import json
import plistlib
import struct
import subprocess
import traceback
from pathlib import Path

import ida_bytes
import ida_funcs
import ida_nalt
import ida_segment
import ida_ua
import idautils
import idc

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

EXPECTED_IMAGEBASE = 0x100000000
EXPECTED_UUID_HEX = "149022EB5FDB350F8818F8AB7AE9DAA0"
EXPECTED_INPUT_BYTES = 223521760
EXPECTED_INPUT_SHA256 = "978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b"
CORE_RUNTIME_SLIDE = 0x4D0000
SIDECAR_PATH = Path("/tmp/SilverPalace_SDK_UFunction_Header_Survey_CP39_20261221_103305.jsonl.gz")
SIDECAR_BYTES = 3129643
SIDECAR_SHA256 = "bb2348f0571d318fcea8a740965bd8e207fe670b4b29a5dae1a9e1deee061987"
SIDECAR_GIT_BLOB = "f0c7e3624f91a6c9765b9d6f9ce0908acbe33ce5"
EXPECTED_RECORD_COUNTS = {
    "sdk_ufunction_header_survey_manifest": 1,
    "sdk_ufunction_header_candidate": 23141,
    "sdk_ufunction_child_field_candidate": 53057,
}
TARGET_OFFSETS = {0xB4, 0xB6, 0xB8, 0xD8}
STRING_NEEDLES = (
    "ufunction",
    "processevent",
    "processinternal",
    "parmsize",
    "numparms",
    "returnvalueoffset",
    "functionflags",
    "execfunction",
    "callfunction",
)
NAME_NEEDLES = (
    "ufunction",
    "processevent",
    "processinternal",
    "parmsize",
    "numparms",
    "returnvalueoffset",
    "functionflags",
    "execfunction",
    "callfunction",
)
TIMESTAMP = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
OUTPUT = Path(f"/tmp/SilverPalace_UFunction_Header_Native_Use_IDA_CP40_{TIMESTAMP}.txt")
MAX_STRING_ROWS = 120
MAX_XREFS_PER_STRING = 12
MAX_ANCHORED_FUNCTIONS = 50
MAX_NAME_ROWS = 120
MAX_OFFSET_SITES_PER_FUNCTION = 80
MAX_OFFSET_WINDOWS_PER_FUNCTION = 12
MAX_TARGET_FUNCTIONS = 18
MAX_TARGET_INSTRUCTIONS = 18
MAX_SAMPLE_FUNCTIONS = 12
MAX_SAMPLE_FIELDS = 18
MAX_DECOMPILES = 8
MAX_PSEUDOCODE_CHARS = 5000
CALL_MNEMONICS = {"BL", "BLR", "BLRAA", "BLRAB", "BLRAAZ", "BLRABZ"}
TAIL_MNEMONICS = {"B", "BR"}

REPORT = [
    "SILVER PALACE UFUNCTION HEADER / NATIVE USE IDA CROSS-CHECK — CP40",
    "==================================================================",
    "Purpose: independently cross-check CP39's UFunction +0xD8 executable-pointer candidate against IDA function boundaries, and inspect only UE/UFunction-anchored code for exact +0xB4/+0xB6/+0xB8/+0xD8 memory operands.",
    "This is a static, read-only IDA database inspection. No global instruction-displacement census and no IDB mutation are performed.",
    "Core runtime pointers are converted to IDA EAs by subtracting the CP35-confirmed core slide 0x4D0000.",
]

def add(value=""):
    REPORT.append(str(value))

def clean(value, limit=1200):
    text = " ".join(str(value).replace("\r", " ").replace("\n", " ").split())
    return text if len(text) <= limit else text[:limit] + "...<truncated>"

def parse_address(value):
    if value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value, 0)
        except ValueError:
            return None
    return None

def parse_candidate_int(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value, 0)
        except ValueError:
            return None
    return None

def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while True:
            block = stream.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()

def safe_name(ea):
    try:
        return idc.get_name(int(ea)) or "<unnamed>"
    except Exception:
        return "<name-error>"

def safe_func_name(ea):
    try:
        return idc.get_func_name(int(ea)) or safe_name(ea)
    except Exception:
        return safe_name(ea)

def function_info(ea):
    try:
        function = ida_funcs.get_func(int(ea))
    except Exception:
        function = None
    if function is None:
        return None
    start = int(function.start_ea)
    end = int(function.end_ea)
    return {
        "start": start,
        "end": end,
        "size": end - start,
        "name": safe_func_name(start),
    }

def input_uuid(path):
    with Path(path).open("rb") as stream:
        header = stream.read(32)
        if len(header) != 32:
            raise RuntimeError("Input file is shorter than mach_header_64")
        magic, cpu, subtype, filetype, ncmds, sizeofcmds, flags, reserved = struct.unpack("<IiiIIIII", header)
        if magic != 0xFEEDFACF or cpu != 0x100000C or filetype != 2:
            raise RuntimeError(
                f"Unexpected Mach-O header magic=0x{magic:X} cpu=0x{cpu:X} filetype={filetype}"
            )
        if ncmds <= 0 or ncmds > 10000 or sizeofcmds <= 0 or sizeofcmds > 0x100000:
            raise RuntimeError("Mach-O load-command bounds are invalid")
        commands = stream.read(sizeofcmds)
    if len(commands) != sizeofcmds:
        raise RuntimeError("Mach-O load-command block is truncated")
    cursor = 0
    uuids = []
    for index in range(ncmds):
        if cursor + 8 > len(commands):
            raise RuntimeError("Mach-O command header is truncated")
        cmd, cmdsize = struct.unpack_from("<II", commands, cursor)
        if cmdsize < 8 or cursor + cmdsize > len(commands):
            raise RuntimeError("Mach-O command size is invalid")
        if cmd == 0x1B:
            if cmdsize != 24:
                raise RuntimeError("LC_UUID command has an invalid size")
            uuids.append(commands[cursor + 8:cursor + 24].hex().upper())
        cursor += cmdsize
    if cursor != sizeofcmds or len(uuids) != 1:
        raise RuntimeError(f"Expected one LC_UUID and exact command bounds; uuid_count={len(uuids)}")
    return uuids[0]

def load_sidecar():
    if not SIDECAR_PATH.is_file():
        raise RuntimeError(f"CP39 sidecar not found: {SIDECAR_PATH}")
    byte_count = SIDECAR_PATH.stat().st_size
    if byte_count != SIDECAR_BYTES:
        raise RuntimeError(f"CP39 sidecar byte count mismatch: {byte_count}")
    digest = sha256_file(SIDECAR_PATH)
    if digest != SIDECAR_SHA256:
        raise RuntimeError(f"CP39 sidecar SHA-256 mismatch: {digest}")

    counts = collections.Counter()
    manifest = None
    headers = {}
    fields_by_function = collections.defaultdict(list)
    with gzip.open(SIDECAR_PATH, "rt", encoding="utf-8", newline="") as stream:
        for index, line in enumerate(stream):
            if not line.endswith("\n"):
                raise RuntimeError(f"CP39 JSONL row {index} lacks final newline")
            row = json.loads(line)
            if not isinstance(row, dict):
                raise RuntimeError(f"CP39 JSONL row {index} is not an object")
            kind = row.get("record_type")
            counts[kind] += 1
            if kind == "sdk_ufunction_header_survey_manifest":
                if manifest is not None:
                    raise RuntimeError("Duplicate CP39 manifest")
                manifest = row
            elif kind == "sdk_ufunction_header_candidate":
                address = parse_address(row.get("address"))
                if address is None or address in headers:
                    raise RuntimeError(f"Invalid/duplicate UFunction address at row {index}")
                raw_hex = row.get("raw_header_0xE0_hex")
                if row.get("header_read_status") != "OK" or not isinstance(raw_hex, str):
                    raise RuntimeError(f"UFunction header row is not readable at {row.get('address')}")
                raw = bytes.fromhex(raw_hex)
                if len(raw) != 0xE0:
                    raise RuntimeError(f"UFunction header length invalid at {row.get('address')}")
                row["_raw"] = raw
                row["_address_int"] = address
                headers[address] = row
            elif kind == "sdk_ufunction_child_field_candidate":
                function_ref = parse_address(row.get("function_ref"))
                if function_ref is None:
                    raise RuntimeError(f"Invalid child-field function_ref at row {index}")
                fields_by_function[function_ref].append(row)

    if dict(counts) != EXPECTED_RECORD_COUNTS:
        raise RuntimeError(f"CP39 record counts mismatch: {dict(counts)!r}")
    if manifest is None:
        raise RuntimeError("CP39 manifest missing")
    if len(headers) != 23141 or sum(len(items) for items in fields_by_function.values()) != 53057:
        raise RuntimeError("CP39 header/field population mismatch")
    return manifest, headers, fields_by_function, counts, byte_count, digest

def sidecar_qword_candidate(row, offset_text):
    for item in row.get("qword_pointer_slot_candidates") or []:
        if item.get("offset") == offset_text:
            return parse_address(item.get("value")), item.get("target_classification")
    return None, None

def map_core_runtime_to_ida(runtime_address):
    if runtime_address is None or runtime_address < CORE_RUNTIME_SLIDE:
        return None
    return runtime_address - CORE_RUNTIME_SLIDE

def segment_info(ea):
    try:
        segment = ida_segment.getseg(int(ea))
    except Exception:
        segment = None
    if segment is None:
        return None
    return {
        "start": int(segment.start_ea),
        "end": int(segment.end_ea),
        "name": idc.get_segm_name(int(ea)) or "<unnamed-segment>",
        "loaded": bool(ida_bytes.is_loaded(int(ea))),
        "is_code": bool(idc.is_code(idc.get_full_flags(int(ea)))),
    }

def input_identity_gate():
    imagebase = int(ida_nalt.get_imagebase())
    add(f"ACTUAL_IMAGEBASE=0x{imagebase:X}")
    if imagebase != EXPECTED_IMAGEBASE:
        raise RuntimeError(f"Image base mismatch: 0x{imagebase:X}")

    input_path = Path(idc.get_input_file_path())
    add(f"INPUT_FILE={input_path}")
    if not input_path.is_file():
        raise RuntimeError("IDA input file is not accessible")
    size = input_path.stat().st_size
    add(f"INPUT_FILE_BYTES={size}")
    if size != EXPECTED_INPUT_BYTES:
        raise RuntimeError(f"IDA input byte size mismatch: {size}")
    digest = sha256_file(input_path)
    add(f"INPUT_FILE_SHA256={digest}")
    if digest != EXPECTED_INPUT_SHA256:
        raise RuntimeError("IDA input SHA-256 does not match the CP26/CP35 executable")
    uuid_hex = input_uuid(input_path)
    add(f"INPUT_FILE_UUID={uuid_hex}")
    add(f"EXPECTED_CORE_UUID={EXPECTED_UUID_HEX}")
    if uuid_hex != EXPECTED_UUID_HEX:
        raise RuntimeError("IDA input LC_UUID does not match the CP35 core executable UUID")
    add("IDA_CORE_IMAGE_IDENTITY=EXACT_SHA256_AND_UUID_MATCH")
    add(f"CORE_RUNTIME_SLIDE=0x{CORE_RUNTIME_SLIDE:X}")
    add("RUNTIME_TO_IDA_CONVERSION=IDA_EA = CORE_RUNTIME_VA - 0x4D0000")
    add(f"IDA_IMAGEBASE_CHECK=PASS")

def emit_disasm_window(function, center_ea, before=5, after=8):
    heads = list(idautils.Heads(function["start"], function["end"]))
    if not heads:
        add("  DISASM_WINDOW=NO_HEADS")
        return
    index = min(range(len(heads)), key=lambda i: abs(heads[i] - center_ea))
    left = max(0, index - before)
    right = min(len(heads), index + after + 1)
    for ea in heads[left:right]:
        marker = "=>" if ea == center_ea else "  "
        add(f"  {marker} 0x{ea:X}: {idc.generate_disasm_line(ea, 0) or '<no-disassembly>'}")

def decompile_function(ea, label, limit=MAX_PSEUDOCODE_CHARS):
    if ida_hexrays is None:
        add(f"  DECOMPILER_STATUS=UNAVAILABLE label={label}")
        return
    try:
        pseudocode = str(ida_hexrays.decompile(int(ea)))
        add(f"  DECOMPILER_STATUS=OK label={label}")
        add("  PSEUDOCODE_BEGIN")
        add(pseudocode[:limit])
        if len(pseudocode) > limit:
            add(f"  PSEUDOCODE_TRUNCATED total={len(pseudocode)} shown={limit}")
        add("  PSEUDOCODE_END")
    except Exception as exc:
        add(f"  DECOMPILER_STATUS=ERROR label={label} error={type(exc).__name__}:{exc}")

def scan_exact_candidate_operands(function):
    selected = []
    try:
        items = idautils.FuncItems(function["start"])
    except Exception:
        items = []
    for ea_value in items:
        ea = int(ea_value)
        insn = ida_ua.insn_t()
        try:
            if int(ida_ua.decode_insn(insn, ea)) <= 0:
                continue
        except Exception:
            continue
        mnemonic = (idc.print_insn_mnem(ea) or "").upper()
        for index in range(8):
            try:
                operand = insn.ops[index]
                if int(operand.type) == int(ida_ua.o_void):
                    break
                if int(operand.type) != int(ida_ua.o_displ):
                    continue
                displacement = int(operand.addr)
            except Exception:
                continue
            if displacement in TARGET_OFFSETS:
                selected.append({
                    "ea": ea,
                    "mnemonic": mnemonic,
                    "displacement": displacement,
                    "operand_index": index,
                    "instruction": idc.generate_disasm_line(ea, 0) or "<no-disassembly>",
                })
    return selected

def emit_calls(function):
    callers = set()
    callees = set()
    try:
        for frm_value in idautils.CodeRefsTo(function["start"], 0):
            frm = int(frm_value)
            mnemonic = (idc.print_insn_mnem(frm) or "").upper()
            if mnemonic not in CALL_MNEMONICS and mnemonic not in TAIL_MNEMONICS:
                continue
            caller = function_info(frm)
            if caller:
                callers.add(caller["start"])
    except Exception as exc:
        add(f"  CALLER_ENUM_ERROR={type(exc).__name__}:{exc}")
    try:
        for ea_value in idautils.FuncItems(function["start"]):
            ea = int(ea_value)
            mnemonic = (idc.print_insn_mnem(ea) or "").upper()
            if mnemonic not in CALL_MNEMONICS:
                continue
            try:
                targets = [int(target) for target in idautils.CodeRefsFrom(ea, 0)]
            except Exception:
                targets = []
            for target in targets:
                info = function_info(target)
                if info:
                    callees.add(info["start"])
    except Exception as exc:
        add(f"  CALLEE_ENUM_ERROR={type(exc).__name__}:{exc}")
    add(f"  DIRECT_CALLERS={len(callers)}")
    for ea in sorted(callers)[:20]:
        add(f"    CALLER 0x{ea:X} {safe_func_name(ea)}")
    add(f"  DIRECT_CALLEE_FUNCTIONS={len(callees)}")
    for ea in sorted(callees)[:20]:
        add(f"    CALLEE 0x{ea:X} {safe_func_name(ea)}")

def emit_anchored_function(function, reason, decompile=False):
    add("")
    add(
        f"ANCHORED_FUNCTION reason={reason} start=0x{function['start']:X} "
        f"end=0x{function['end']:X} size=0x{function['size']:X} name={function['name']!r}"
    )
    sites = scan_exact_candidate_operands(function)
    add(f"  EXACT_TARGET_DISPLACEMENT_SITES={len(sites)}")
    for site_index, site in enumerate(sites[:MAX_OFFSET_SITES_PER_FUNCTION]):
        add(
            f"  OFFSET_SITE ea=0x{site['ea']:X} disp=+0x{site['displacement']:X} "
            f"mnemonic={site['mnemonic']} op={site['operand_index']} instruction={site['instruction']}"
        )
        if site_index < MAX_OFFSET_WINDOWS_PER_FUNCTION:
            emit_disasm_window(function, site["ea"])
    if len(sites) > MAX_OFFSET_WINDOWS_PER_FUNCTION:
        add(f"  OFFSET_WINDOWS_TRUNCATED shown={MAX_OFFSET_WINDOWS_PER_FUNCTION} total_sites={len(sites)}")
    if len(sites) > MAX_OFFSET_SITES_PER_FUNCTION:
        add(f"  OFFSET_SITES_TRUNCATED shown={MAX_OFFSET_SITES_PER_FUNCTION} total={len(sites)}")
    emit_calls(function)
    if decompile:
        decompile_function(function["start"], "anchored_" + function["name"], 7000)

def collect_reflection_anchors():
    selected = {}
    string_rows = []
    try:
        for item in idautils.Strings():
            try:
                value = str(item)
                ea = int(item.ea)
            except Exception:
                continue
            lowered = value.lower()
            hits = [needle for needle in STRING_NEEDLES if needle in lowered]
            if not hits:
                continue
            try:
                xrefs = list(idautils.XrefsTo(ea, 0))
            except Exception:
                xrefs = []
            refs = []
            for xref in xrefs:
                frm = int(xref.frm)
                info = function_info(frm)
                refs.append((frm, info, int(xref.type), idc.generate_disasm_line(frm, 0) or ""))
                if info:
                    entry = selected.setdefault(info["start"], {"function": info, "reasons": set(), "score": 0})
                    entry["reasons"].add("STRING:" + ",".join(hits))
                    entry["score"] += 100 * len(hits)
            string_rows.append({"ea": ea, "value": value, "hits": hits, "refs": refs})
    except Exception as exc:
        add(f"STRING_ENUM_STATUS=ERROR:{type(exc).__name__}:{exc}")
        string_rows = []

    name_rows = []
    try:
        for ea_value, name_value in idautils.Names():
            ea = int(ea_value)
            name = str(name_value)
            lowered = name.lower()
            hits = [needle for needle in NAME_NEEDLES if needle in lowered]
            if not hits:
                continue
            info = function_info(ea)
            if info is None:
                continue
            name_rows.append((ea, name, hits, info))
            entry = selected.setdefault(info["start"], {"function": info, "reasons": set(), "score": 0})
            entry["reasons"].add("NAME:" + ",".join(hits))
            entry["score"] += 40 * len(hits)
    except Exception as exc:
        add(f"NAME_ENUM_STATUS=ERROR:{type(exc).__name__}:{exc}")

    string_rows.sort(key=lambda row: (-len(row["refs"]), -len(row["hits"]), row["ea"]))
    name_rows.sort(key=lambda row: (-len(row[2]), row[0]))
    add(f"UFUNCTION_REFLECTION_STRING_ANCHORS={len(string_rows)}")
    add(f"UFUNCTION_REFLECTION_NAMED_FUNCTIONS={len(name_rows)}")
    for row in string_rows[:MAX_STRING_ROWS]:
        add(
            f"STRING_ANCHOR ea=0x{row['ea']:X} hits={row['hits']!r} "
            f"xrefs={len(row['refs'])} value={row['value'][:280]!r}"
        )
        for frm, info, xref_type, instruction in row["refs"][:MAX_XREFS_PER_STRING]:
            owner = f"function=0x{info['start']:X}:{info['name']}" if info else "function=<none>"
            add(f"  STRING_XREF from=0x{frm:X} type={xref_type} {owner} insn={instruction}")
        if len(row["refs"]) > MAX_XREFS_PER_STRING:
            add(f"  STRING_XREFS_TRUNCATED shown={MAX_XREFS_PER_STRING} total={len(row['refs'])}")
    for ea, name, hits, info in name_rows[:MAX_NAME_ROWS]:
        add(
            f"RELATED_FUNCTION_NAME ea=0x{ea:X} name={name!r} hits={hits!r} "
            f"function=0x{info['start']:X}-{info['end']:X}"
        )
    return selected, string_rows, name_rows

def emit_data_neighborhood(cell, label, radius=0x40):
    add("")
    add(f"DATA_QWORD_NEIGHBORHOOD label={label} anchor=0x{cell:X}")
    segment = ida_segment.getseg(int(cell))
    if segment is None:
        add("  STATUS=NO_SEGMENT")
        return
    start = max(int(segment.start_ea), (int(cell) - radius) & ~7)
    end = min(int(segment.end_ea), (int(cell) + radius + 8) & ~7)
    for ea in range(start, end, 8):
        if not ida_bytes.is_loaded(ea):
            continue
        value = int(ida_bytes.get_qword(ea))
        info = function_info(value)
        target_text = f"function=0x{info['start']:X}:{info['name']}" if info else ""
        marker = "=>" if ea == cell else "  "
        add(f"  {marker} cell=0x{ea:X} value=0x{value:X} {target_text}")

def emit_ufunction_sample(row, fields, label, decompile=False):
    raw = row["_raw"]
    address = row["_address_int"]
    canonical_ref = parse_address(row.get("canonical_type_ref"))
    canonical = canonical_ref == address
    num_candidate = raw[0xB4]
    size_candidate = struct.unpack_from("<H", raw, 0xB6)[0]
    return_candidate = struct.unpack_from("<H", raw, 0xB8)[0]
    extent_candidate = row.get("parameter_block_end_candidate")
    bit_counts = row.get("field_flags_38_candidate_bit_counts") or [0] * 64
    bit7_count = bit_counts[7] if len(bit_counts) > 7 else None
    bit10_count = bit_counts[10] if len(bit_counts) > 10 else None
    bit7_fields = []
    bit10_fields = []
    for field in fields:
        flags = parse_candidate_int(field.get("flags_38_raw_candidate"))
        entry = {
            "name": field.get("field_name"),
            "class": field.get("field_class"),
            "offset": field.get("offset_internal_candidate"),
            "size": field.get("element_size_candidate"),
            "flags": flags,
        }
        if flags is not None and flags & (1 << 7):
            bit7_fields.append(entry)
        if flags is not None and flags & (1 << 10):
            bit10_fields.append(entry)

    add("")
    add(
        f"UFUNCTION_CASE label={label} name={row.get('name')!r} "
        f"metaclass={row.get('object_class')!r} address=0x{address:X} "
        f"canonical={canonical} alias_of={row.get('alias_of')!r}"
    )
    add(
        f"  HEADER_CANDIDATES +0xB4_U8={num_candidate} +0xB6_U16={size_candidate} "
        f"+0xB8_U16={return_candidate} field_extent_candidate={extent_candidate}"
    )
    add(
        f"  CHILD_FIELDS total={len(fields)} bit7_count={len(bit7_fields)} "
        f"bit7_counter={bit7_count} bit10_count={len(bit10_fields)} bit10_counter={bit10_count}"
    )
    for entry in bit7_fields[:MAX_SAMPLE_FIELDS]:
        add(
            f"  BIT7_FIELD name={entry['name']!r} class={entry['class']!r} "
            f"offset={entry['offset']} size={entry['size']} flags={entry['flags']!r}"
        )
    for entry in bit10_fields[:MAX_SAMPLE_FIELDS]:
        add(
            f"  BIT10_FIELD name={entry['name']!r} class={entry['class']!r} "
            f"offset={entry['offset']} size={entry['size']} flags={entry['flags']!r}"
        )
    pointer, classification = sidecar_qword_candidate(row, "+0xD8")
    add(f"  D8_POINTER_CORE_RUNTIME={('0x%X' % pointer) if pointer else 'NULL'} classification={classification!r}")
    ida_ea = map_core_runtime_to_ida(pointer) if pointer else None
    if ida_ea is not None:
        info = function_info(ida_ea)
        segment = segment_info(ida_ea)
        if info:
            state = "EXACT_FUNCTION_ENTRY" if info["start"] == ida_ea else "FUNCTION_INTERIOR"
            add(
                f"  D8_POINTER_IDA_EA=0x{ida_ea:X} state={state} "
                f"function=0x{info['start']:X}-0x{info['end']:X} name={info['name']!r}"
            )
            if decompile:
                decompile_function(info["start"], "D8_target_" + str(row.get("name")), 4000)
        else:
            add(
                f"  D8_POINTER_IDA_EA=0x{ida_ea:X} state=NO_IDA_FUNCTION "
                f"segment={segment!r}"
            )

def emit_d8_pointer_map(headers):
    rows = []
    status_counts = collections.Counter()
    unique_targets = collections.Counter()
    target_sources = collections.defaultdict(list)
    for row in headers.values():
        pointer, classification = sidecar_qword_candidate(row, "+0xD8")
        if pointer is None or pointer == 0:
            status_counts["NULL_OR_MISSING"] += 1
            continue
        if not classification or not str(classification).startswith("MAIN_IMAGE_EXEC:"):
            status_counts["NOT_EXECUTABLE_CLASS_IN_CP39"] += 1
            continue
        ida_ea = map_core_runtime_to_ida(pointer)
        if ida_ea is None:
            status_counts["INVALID_AFTER_SLIDE"] += 1
            continue
        unique_targets[ida_ea] += 1
        target_sources[ida_ea].append(row)
        info = function_info(ida_ea)
        if info is None:
            status_counts["NO_IDA_FUNCTION"] += 1
        elif info["start"] == ida_ea:
            status_counts["EXACT_FUNCTION_ENTRY"] += 1
        else:
            status_counts["FUNCTION_INTERIOR"] += 1
        segment = segment_info(ida_ea)
        if segment is None:
            status_counts["NO_IDA_SEGMENT"] += 1
        elif segment["loaded"] and segment["is_code"]:
            status_counts["LOADED_CODE_BYTES"] += 1
        else:
            status_counts["SEGMENT_NOT_CODE_OR_NOT_LOADED"] += 1

    add("")
    add("A. CP39 +0xD8 TARGETS MAPPED INTO THE ACTIVE IDA IMAGE")
    add(f"UFUNCTION_ROWS_TOTAL={len(headers)}")
    add(f"ROWS_WITH_MAIN_IMAGE_EXEC_PLUS_D8={sum(unique_targets.values())}")
    add(f"UNIQUE_PLUS_D8_IDA_TARGETS={len(unique_targets)}")
    add(f"PLUS_D8_IDA_TARGET_STATUS_COUNTS={dict(status_counts)!r}")
    add("Most frequent target functions:")
    for ea, count in unique_targets.most_common(24):
        info = function_info(ea)
        name = info["name"] if info else safe_name(ea)
        add(f"  TARGET ea=0x{ea:X} rows={count} state={'ENTRY' if info and info['start']==ea else 'INTERIOR_OR_UNRESOLVED'} name={name!r}")
    exact_targets = [
        ea for ea in unique_targets
        if (function_info(ea) is not None and function_info(ea)["start"] == ea)
    ]
    exact_targets.sort(key=lambda ea: (-unique_targets[ea], ea))
    add(f"EXACT_FUNCTION_ENTRY_TARGETS={len(exact_targets)}")
    for ea in exact_targets[:MAX_TARGET_FUNCTIONS]:
        info = function_info(ea)
        add(f"  TARGET_FUNCTION 0x{info['start']:X}-0x{info['end']:X} size=0x{info['size']:X} name={info['name']!r} source_rows={unique_targets[ea]}")
        heads = list(idautils.Heads(info["start"], info["end"]))
        for insn_ea in heads[:MAX_TARGET_INSTRUCTIONS]:
            add(f"    0x{insn_ea:X}: {idc.generate_disasm_line(insn_ea, 0) or '<no-disassembly>'}")
    return target_sources

def emit_reflection_rooted_code(headers, fields_by_function):
    selected, string_rows, name_rows = collect_reflection_anchors()
    ordered = sorted(
        selected.values(),
        key=lambda item: (-item["score"], item["function"]["start"])
    )
    add("")
    add("B. UFUNCTION / PROCESS-EVENT STRING-AND-NAME-ROOTED CODE")
    add(f"ANCHORED_FUNCTION_CANDIDATES={len(ordered)}")
    add("Only code reached from the exact string/name needles above is inspected; this is not a global offset scan.")
    offset_total = collections.Counter()
    for index, item in enumerate(ordered[:MAX_ANCHORED_FUNCTIONS]):
        function = item["function"]
        reasons = ";".join(sorted(item["reasons"]))
        emit_anchored_function(function, reasons, decompile=(index < MAX_DECOMPILES))
        for site in scan_exact_candidate_operands(function):
            offset_total[site["displacement"]] += 1
    add(f"ANCHORED_FUNCTIONS_INSPECTED={min(len(ordered), MAX_ANCHORED_FUNCTIONS)}")
    add(f"ANCHORED_EXACT_OFFSET_SITE_COUNTS={dict(offset_total)!r}")
    return string_rows, name_rows

def select_ufunction_samples(headers, fields_by_function):
    canonical = []
    for row in headers.values():
        address = row["_address_int"]
        if parse_address(row.get("canonical_type_ref")) == address:
            canonical.append(row)

    samples = []
    used = set()

    def add_first(predicate, label, limit):
        added = 0
        for row in sorted(canonical, key=lambda x: (str(x.get("name") or "").lower(), x["_address_int"])):
            address = row["_address_int"]
            if address in used or not predicate(row):
                continue
            samples.append((row, label))
            used.add(address)
            added += 1
            if added >= limit:
                break

    exact_names = (
        "SetWidgetAlignment",
        "SetWidgetPadding",
        "QuickSortString",
        "OnHitPerformance",
        "Test Point for Occlusion",
        "ExecuteUbergraph_BP_Weather",
    )
    for name in exact_names:
        match = next(
            (
                row for row in canonical
                if str(row.get("name") or "").casefold() == name.casefold()
                and row["_address_int"] not in used
            ),
            None,
        )
        if match is not None:
            samples.append((match, "CP39_REPORTED_SAMPLE:" + name))
            used.add(match["_address_int"])

    def values(row):
        raw = row["_raw"]
        bits = row.get("field_flags_38_candidate_bit_counts") or [0] * 64
        return (
            raw[0xB4],
            struct.unpack_from("<H", raw, 0xB6)[0],
            struct.unpack_from("<H", raw, 0xB8)[0],
            bits[7] if len(bits) > 7 else 0,
            bits[10] if len(bits) > 10 else 0,
            row.get("parameter_block_end_candidate"),
        )

    add_first(
        lambda row: values(row)[3] == 0 and values(row)[0] == 0,
        "ZERO_CANDIDATE_BIT7_FIELDS",
        2,
    )
    add_first(
        lambda row: values(row)[3] > 0 and values(row)[0] == values(row)[3]
        and values(row)[1] == values(row)[5],
        "B4_COUNT_AND_B6_EXTENT_EXACT",
        2,
    )
    add_first(
        lambda row: values(row)[4] == 1
        and any(
            parse_candidate_int(field.get("flags_38_raw_candidate")) is not None
            and (parse_candidate_int(field.get("flags_38_raw_candidate")) & (1 << 10))
            and field.get("offset_internal_candidate") == values(row)[2]
            for field in fields_by_function.get(row["_address_int"], [])
        ),
        "UNIQUE_BIT10_FIELD_OFFSET_EQUALS_B8",
        3,
    )
    add_first(
        lambda row: values(row)[3] > 0 and values(row)[4] == 1
        and values(row)[0] == values(row)[3]
        and any(
            parse_candidate_int(field.get("flags_38_raw_candidate")) is not None
            and (parse_candidate_int(field.get("flags_38_raw_candidate")) & (1 << 10))
            and field.get("offset_internal_candidate") == values(row)[2]
            for field in fields_by_function.get(row["_address_int"], [])
        ),
        "BIT7_COUNT_AND_UNIQUE_BIT10_OFFSET",
        3,
    )
    return samples[:MAX_SAMPLE_FUNCTIONS]

def run():
    input_identity_gate()
    manifest, headers, fields_by_function, counts, sidecar_bytes, sidecar_sha = load_sidecar()
    add("")
    add("CP39_SIDECAR_INPUT")
    add(f"SIDECAR_PATH={SIDECAR_PATH}")
    add(f"SIDECAR_BYTES={sidecar_bytes}")
    add(f"SIDECAR_SHA256={sidecar_sha}")
    add(f"SIDECAR_GIT_BLOB_EXPECTED={SIDECAR_GIT_BLOB}")
    add(f"SIDECAR_RECORD_COUNTS={dict(counts)!r}")
    add(f"SIDECAR_MANIFEST_SCHEMA={manifest.get('schema_version')!r}")

    target_sources = emit_d8_pointer_map(headers)
    string_rows, name_rows = emit_reflection_rooted_code(headers, fields_by_function)

    add("")
    add("C. REPRESENTATIVE CP39 UFUNCTION FIELD CASES")
    samples = select_ufunction_samples(headers, fields_by_function)
    decompiled_targets = set()
    for index, (row, label) in enumerate(samples):
        fields = fields_by_function.get(row["_address_int"], [])
        pointer, _ = sidecar_qword_candidate(row, "+0xD8")
        ida_ea = map_core_runtime_to_ida(pointer) if pointer else None
        info = function_info(ida_ea) if ida_ea is not None else None
        do_decompile = bool(
            index < 3 and info is not None and info["start"] == ida_ea
            and ida_ea not in decompiled_targets
        )
        if do_decompile:
            decompiled_targets.add(ida_ea)
        emit_ufunction_sample(row, fields, label, do_decompile)

    add("")
    add("D. INTERPRETATION / SAFETY LIMITS")
    add("A +0xD8 target mapping to an IDA function entry independently supports an executable function-pointer interpretation, but does not alone prove the UFunction member name or dispatch path.")
    add("Exact +0xB4/+0xB6/+0xB8 displacements found only in UE/UFunction string/name-rooted functions are reported. This bounded scan is not evidence that no other code sites exist.")
    add("CP39 child fields include Blueprint-generated temporaries/locals. Candidate bits 7 and 10 remain unnamed; do not treat every direct ChildProperties field as a parameter.")
    add("No automatic function rename, comment, type, structure or instruction-byte change is performed.")
    add("IDB_MODIFIED=NO")
    add("FUNCTION_RENAMES=0")
    add("COMMENTS_ADDED=0")
    add("BYTES_PATCHED=0")
    add("TYPE_INFO_CHANGED=NO")
    add("STRUCTURES_CHANGED=NO")
    add("PROCESS_ATTACHED=NO")
    add("LIVE_MEMORY_READ=NO")
    add("GAME_MEMORY_WRITTEN=NO")
    add("CORE_CAPTURED_OR_MODIFIED=NO")
    add("FPropertyLayoutValidated=NO")
    add("UFunctionMemberNamesPromoted=NO")
    add("CPFBitNamesPromoted=NO")
    add("NumParmsValidated=NO")
    add("ParmsSizeValidated=NO")
    add("ReturnValueOffsetValidated=NO")
    add("NativeFuncClassificationValidated=NO")
    add("CP40_STATUS=READ_ONLY_STATIC_IDA_CROSSCHECK_COMPLETE")

def main():
    try:
        run()
    except Exception as exc:
        add("CP40_STATUS=FAILED")
        add(f"ERROR={type(exc).__name__}:{exc}")
        add(traceback.format_exc().rstrip())
        add("IDB_MODIFIED=NO")
        add("FUNCTION_RENAMES=0")
        add("COMMENTS_ADDED=0")
        add("BYTES_PATCHED=0")
        add("TYPE_INFO_CHANGED=NO")
        add("PROCESS_ATTACHED=NO")
        add("LIVE_MEMORY_READ=NO")
        add("GAME_MEMORY_WRITTEN=NO")
        add("FPropertyLayoutValidated=NO")
    report_text = "\n".join(REPORT) + "\n"
    try:
        OUTPUT.write_text(report_text, encoding="utf-8")
        saved = "YES"
    except Exception as exc:
        saved = f"NO:{type(exc).__name__}:{exc}"
    print(report_text, end="")
    print(f"REPORT_PATH={OUTPUT}")
    print(f"REPORT_SAVED={saved}")
    print(f"REPORT_BYTES={OUTPUT.stat().st_size if OUTPUT.is_file() else 0}")
    try:
        result = subprocess.run(
            ["/usr/bin/pbcopy"],
            input=report_text,
            text=True,
            capture_output=True,
            check=False,
        )
        print(f"CLIPBOARD_STATUS=EXIT_{result.returncode}")
    except Exception as exc:
        print(f"CLIPBOARD_STATUS=ERROR_{type(exc).__name__}")
    print("CP40_SCRIPT_FINISHED=YES")

if __name__ == "__main__":
    main()
