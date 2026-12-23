#!/usr/bin/env python3
import collections
import copy
import datetime
import hashlib
import json
import struct
import subprocess
import traceback
from pathlib import Path

import ida_bytes
import ida_funcs
import ida_nalt
import ida_ua
import idautils
import idc

try:
    import ida_hexrays
    HEXRAYS_AVAILABLE = True
except Exception:
    ida_hexrays = None
    HEXRAYS_AVAILABLE = False

try:
    import ida_lines
except Exception:
    ida_lines = None

EXPECTED_IMAGEBASE = 0x100000000
MATRIX_PATH = Path(
    "/tmp/SilverPalace_FProperty_GetFieldSize_VTable_Tail_CP69_Analysis_Matrix.json"
)
MATRIX_BLOB = "0827803dfaf9aa40483a2baeff5c963c7820accd"
MATRIX_SCHEMA = "cp69-vtable-tail-target-matrix-v1"
MATRIX_COMMIT = "52dbb8e01543df0432f18e267052f5f8fe3e4785"
TAIL_REPORT_BLOB = "5ba5ea712e400559df1749d8cb10bc2e63b219c5"
COMMON_BODY_REPORT_BLOB = "0e4e6f4c4e7048ee2dc2e0ca6e8e0a84e104b94a"
CONTRACT_PATH = "archive/docs/CP69_IDA_VTABLE_TAIL_TARGET_BODY_RECON_CONTRACT.md"
MAX_INSTRUCTIONS = 4096
MAX_PSEUDOCODE_CHARS = 100000

OUTPUT = Path(
    f"/tmp/SilverPalace_FProperty_GetFieldSize_VTable_Tail_TargetBodies_CP69_{datetime.datetime.now():%Y%m%d_%H%M%S}.txt"
)
REPORT = [
    "SILVER PALACE FPROPERTY CP69 VTABLE TAIL TARGET-BODY RECONNAISSANCE",
    "Purpose: inspect the 197 new function bodies referenced by observed qwords at vtable offsets +0x1A0..+0x1F8.",
    "All 431 saved qword rows are revalidated; 9 previously inspected functions are range-checked and skipped.",
    "No method names, GetFieldSize roles, object sizes, or allocation boundaries are inferred.",
    "Static IDA database only; no core/SQLite/live process/debugger access and no IDB mutation.",
    f"EXPECTED_IMAGEBASE=0x{EXPECTED_IMAGEBASE:X}",
    f"MATRIX_PATH={MATRIX_PATH}",
    f"MATRIX_BLOB={MATRIX_BLOB}",
    f"MATRIX_SCHEMA={MATRIX_SCHEMA}",
    f"MATRIX_COMMIT={MATRIX_COMMIT}",
    f"TAIL_REPORT_BLOB={TAIL_REPORT_BLOB}",
    f"COMMON_BODY_REPORT_BLOB={COMMON_BODY_REPORT_BLOB}",
    f"CONTRACT_PATH={CONTRACT_PATH}",
    f"MAX_INSTRUCTIONS={MAX_INSTRUCTIONS}",
    f"MAX_PSEUDOCODE_CHARS={MAX_PSEUDOCODE_CHARS}",
]


def add(value=""):
    REPORT.append(str(value))


def git_blob_sha(data):
    payload = b"blob " + str(len(data)).encode("ascii") + b"\0" + data
    return hashlib.sha1(payload).hexdigest()


def normalize_ea(value):
    return int(str(value), 16)


def validate_matrix_document(matrix):
    if not isinstance(matrix, dict):
        raise ValueError("matrix root must be an object")
    if matrix.get("schema") != MATRIX_SCHEMA:
        raise ValueError("matrix schema mismatch")
    source = matrix.get("source_report")
    if not isinstance(source, dict) or source.get("git_blob") != TAIL_REPORT_BLOB:
        raise ValueError("raw tail report provenance mismatch")
    producer = matrix.get("producer")
    if not isinstance(producer, dict):
        raise ValueError("producer provenance missing")
    if producer.get("commit") != "84952f32dbe9b095affc316f08b76c22a11615e2":
        raise ValueError("tail producer commit mismatch")
    if producer.get("git_blob") != "9120e20a78b4ad5baefbed6f43871e795bcc343c":
        raise ValueError("tail producer blob mismatch")
    prior = matrix.get("prior_common_body_report")
    if not isinstance(prior, dict) or prior.get("git_blob") != COMMON_BODY_REPORT_BLOB:
        raise ValueError("prior common-span report provenance mismatch")

    windows = matrix.get("windows")
    rows = matrix.get("rows")
    functions = matrix.get("functions")
    summary = matrix.get("summary")
    if not isinstance(windows, list) or len(windows) != 40:
        raise ValueError("expected exactly 40 vtable windows")
    if not isinstance(rows, list) or len(rows) != 431:
        raise ValueError("expected exactly 431 observed qword rows")
    if not isinstance(functions, list) or len(functions) != 206:
        raise ValueError("expected exactly 206 unique function targets")
    if not isinstance(summary, dict):
        raise ValueError("matrix summary missing")

    window_by_address = {}
    class_set = set()
    for window in windows:
        if not isinstance(window, dict):
            raise ValueError("malformed window")
        cls = window.get("class_name")
        vtable = normalize_ea(window.get("vtable_ea"))
        if not cls or vtable in window_by_address:
            raise ValueError("empty class or duplicate vtable address")
        if window.get("stop_reason") not in (
            "OBSERVATION_CAP_REACHED; TABLE_EXTENT_UNKNOWN",
            "NEXT_KNOWN_VTABLE_BOUNDARY; TABLE_EXTENT_UNKNOWN",
        ):
            raise ValueError("unexpected/unknown observation stop reason")
        if not window.get("window_end_exclusive"):
            raise ValueError("missing observation end")
        window_by_address[vtable] = window
        class_set.add(cls)
    if len(class_set) != 31:
        raise ValueError("expected 31 distinct source classes")

    seen_storage = set()
    observed_function_targets = {}
    status_counts = collections.Counter()
    rows_by_offset = collections.Counter()
    target_rows = collections.defaultdict(list)
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("malformed qword row")
        cls = row.get("class_name")
        vtable = normalize_ea(row.get("vtable_ea"))
        offset = normalize_ea(row.get("offset"))
        storage = normalize_ea(row.get("storage_ea"))
        raw = normalize_ea(row.get("raw_qword"))
        status = row.get("classification")
        if cls not in class_set or vtable not in window_by_address:
            raise ValueError("qword row refers to unknown class/vtable")
        if window_by_address[vtable]["class_name"] != cls:
            raise ValueError("class/vtable pair conflicts with source window")
        if offset < 0x1A0 or offset > 0x1F8 or offset % 8:
            raise ValueError("qword offset outside aligned tail observation range")
        if storage != vtable + offset:
            raise ValueError("qword storage address does not equal vtable + offset")
        key = (vtable, offset)
        if key in seen_storage:
            raise ValueError("duplicate qword storage row")
        seen_storage.add(key)
        if status not in ("TARGET_HAS_FUNCTION", "NON_TEXT_TARGET", "NULL_QWORD", "TARGET_NO_SEGMENT"):
            raise ValueError("unexpected qword classification")
        status_counts[status] += 1
        rows_by_offset[offset] += 1
        fn = row.get("function")
        target_segment = row.get("target_segment")
        if status == "NULL_QWORD":
            if raw != 0 or fn is not None or target_segment != "NONE":
                raise ValueError("NULL_QWORD row is internally inconsistent")
        elif status == "TARGET_NO_SEGMENT":
            if raw == 0 or fn is not None or target_segment != "NONE":
                raise ValueError("TARGET_NO_SEGMENT row is internally inconsistent")
        elif status == "NON_TEXT_TARGET":
            if raw == 0 or fn is not None or target_segment in (None, "NONE", "__text"):
                raise ValueError("NON_TEXT_TARGET row is internally inconsistent")
        else:
            if raw == 0 or not isinstance(fn, dict) or not str(target_segment).startswith("__text["):
                raise ValueError("TARGET_HAS_FUNCTION row is internally inconsistent")
            start = normalize_ea(fn.get("start"))
            end = normalize_ea(fn.get("end"))
            name = fn.get("name")
            if start != raw or end <= start or not name:
                raise ValueError("saved target is not an exact IDA function entry with valid bounds")
            target_key = raw
            if target_key not in observed_function_targets:
                observed_function_targets[target_key] = {
                    "start": start, "end": end, "name": name,
                    "classes": set(), "offsets": set(), "vtables": set(), "rows": 0,
                }
            item = observed_function_targets[target_key]
            if (item["start"], item["end"], item["name"]) != (start, end, name):
                raise ValueError("conflicting saved function metadata for target")
            item["classes"].add(cls)
            item["offsets"].add(offset)
            item["vtables"].add(vtable)
            item["rows"] += 1
            target_rows[target_key].append(row)

    if len(seen_storage) != 431:
        raise ValueError("qword storage cardinality mismatch")
    if status_counts != collections.Counter({
        "TARGET_HAS_FUNCTION": 310,
        "NON_TEXT_TARGET": 72,
        "NULL_QWORD": 34,
        "TARGET_NO_SEGMENT": 15,
    }):
        raise ValueError(f"status histogram mismatch: {dict(status_counts)}")
    if len(observed_function_targets) != 206:
        raise ValueError("unique function-target set mismatch")

    expected_offsets = {
        0x1A0: (40, 22), 0x1A8: (40, 22), 0x1B0: (36, 28),
        0x1B8: (36, 28), 0x1C0: (36, 28), 0x1C8: (36, 28),
        0x1D0: (36, 27), 0x1D8: (36, 26), 0x1E0: (35, 26),
        0x1E8: (34, 26), 0x1F0: (33, 28), 0x1F8: (33, 21),
    }
    if set(rows_by_offset) != set(expected_offsets):
        raise ValueError("observed offset set mismatch")
    for offset, (expected_rows, expected_functions) in expected_offsets.items():
        actual_functions = sum(
            1 for row in rows
            if normalize_ea(row["offset"]) == offset
            and row["classification"] == "TARGET_HAS_FUNCTION"
        )
        if (rows_by_offset[offset], actual_functions) != (expected_rows, expected_functions):
            raise ValueError(f"offset population mismatch at 0x{offset:X}")

    expected_function_list = {}
    for item in functions:
        if not isinstance(item, dict):
            raise ValueError("malformed unique function record")
        target = normalize_ea(item.get("target"))
        if target in expected_function_list:
            raise ValueError("duplicate unique function target")
        expected_function_list[target] = item
    if set(expected_function_list) != set(observed_function_targets):
        raise ValueError("unique function list does not match qword rows")

    already = 0
    for target, observed in observed_function_targets.items():
        item = expected_function_list[target]
        if (
            normalize_ea(item.get("start")) != observed["start"]
            or normalize_ea(item.get("end")) != observed["end"]
            or item.get("name") != observed["name"]
        ):
            raise ValueError(f"function map boundary/name mismatch at 0x{target:X}")
        if set(item.get("classes", [])) != observed["classes"]:
            raise ValueError(f"function class provenance mismatch at 0x{target:X}")
        if {normalize_ea(x) for x in item.get("offsets", [])} != observed["offsets"]:
            raise ValueError(f"function offset provenance mismatch at 0x{target:X}")
        if {normalize_ea(x) for x in item.get("vtables", [])} != observed["vtables"]:
            raise ValueError(f"function vtable provenance mismatch at 0x{target:X}")
        if not isinstance(item.get("already_in_common_body"), bool):
            raise ValueError("missing previous-body provenance flag")
        already += int(item["already_in_common_body"])

    if already != 9:
        raise ValueError(f"expected 9 previously inspected targets, got {already}")
    new_count = len(expected_function_list) - already
    if new_count != 197:
        raise ValueError(f"expected 197 new function bodies, got {new_count}")

    if summary.get("windows") != 40 or summary.get("qword_rows") != 431:
        raise ValueError("summary row/window total mismatch")
    if summary.get("function_pointer_rows") != 310 or summary.get("unique_function_targets") != 206:
        raise ValueError("summary function total mismatch")
    if summary.get("already_in_common_body") != 9 or summary.get("new_function_bodies") != 197:
        raise ValueError("summary previous/new target split mismatch")
    return {
        "windows": windows,
        "rows": rows,
        "functions": expected_function_list,
        "observed_function_targets": observed_function_targets,
        "new_targets": [expected_function_list[t] for t in sorted(expected_function_list)
                        if not expected_function_list[t]["already_in_common_body"]],
        "previous_targets": [expected_function_list[t] for t in sorted(expected_function_list)
                             if expected_function_list[t]["already_in_common_body"]],
        "classes": class_set,
        "status_counts": status_counts,
    }


def self_test(matrix):
    valid = validate_matrix_document(matrix)
    if (
        len(valid["windows"]), len(valid["rows"]), len(valid["functions"]),
        len(valid["new_targets"]), len(valid["previous_targets"])
    ) != (40, 431, 206, 197, 9):
        raise RuntimeError("valid matrix self-test failed")

    bad = copy.deepcopy(matrix)
    bad["rows"].pop()
    try:
        validate_matrix_document(bad)
        raise RuntimeError("missing row unexpectedly accepted")
    except ValueError:
        pass

    bad = copy.deepcopy(matrix)
    bad["rows"][1]["storage_ea"] = bad["rows"][0]["storage_ea"]
    try:
        validate_matrix_document(bad)
        raise RuntimeError("duplicate storage row unexpectedly accepted")
    except ValueError:
        pass

    bad = copy.deepcopy(matrix)
    bad["rows"][0]["offset"] = "0x1A1"
    try:
        validate_matrix_document(bad)
        raise RuntimeError("unaligned offset unexpectedly accepted")
    except ValueError:
        pass

    bad = copy.deepcopy(matrix)
    bad["rows"][0]["classification"] = "NULL_QWORD"
    try:
        validate_matrix_document(bad)
        raise RuntimeError("misclassified non-null qword unexpectedly accepted")
    except ValueError:
        pass

    bad = copy.deepcopy(matrix)
    bad["functions"][0]["end"] = "0x1"
    try:
        validate_matrix_document(bad)
        raise RuntimeError("wrong function boundary unexpectedly accepted")
    except ValueError:
        pass

    bad = copy.deepcopy(matrix)
    bad["summary"]["function_pointer_rows"] = 309
    try:
        validate_matrix_document(bad)
        raise RuntimeError("incorrect summary aggregation unexpectedly accepted")
    except ValueError:
        pass

    add("CP69_TAIL_TARGET_MATRIX_SELF_TESTS=PASS")
    add("CP69_TAIL_TARGET_MATRIX_SELF_TEST_CASES=7")
    return valid


def segment_info(ea):
    try:
        start = int(idc.get_segm_start(ea))
        end = int(idc.get_segm_end(ea))
        name = idc.get_segm_name(ea) or "<unnamed>"
        badaddr = int(idc.BADADDR)
    except Exception:
        return None
    if start == badaddr or end == badaddr or end <= start or not (start <= ea < end):
        return None
    return start, end, name


def function_info(ea):
    try:
        fn = ida_funcs.get_func(ea)
    except Exception:
        fn = None
    if fn is None:
        return None
    start, end = int(fn.start_ea), int(fn.end_ea)
    try:
        name = idc.get_func_name(start) or "<unnamed>"
    except Exception:
        name = "<name-error>"
    return start, end, name


def read_pointer(storage_ea):
    try:
        loaded = all(ida_bytes.is_loaded(storage_ea + delta) for delta in range(8))
    except Exception as exc:
        return None, f"LOAD_CHECK_ERROR:{type(exc).__name__}:{exc}"
    if not loaded:
        return None, "UNREADABLE_BYTES"
    try:
        raw = ida_bytes.get_bytes(storage_ea, 8)
    except Exception as exc:
        return None, f"GET_BYTES_ERROR:{type(exc).__name__}:{exc}"
    if raw is None or len(raw) != 8:
        return None, "GET_BYTES_FAILED"
    return struct.unpack("<Q", bytes(raw))[0], "OK"


def classify_target(target, target_segment, fn):
    if target == 0:
        return "NULL_QWORD"
    if target_segment is None:
        return "TARGET_NO_SEGMENT"
    if fn is not None:
        return "TARGET_HAS_FUNCTION"
    if target_segment[2] == "__text":
        return "TEXT_TARGET_NO_FUNCTION"
    return "NON_TEXT_TARGET"


def build_live_inventory(matrix, validated):
    errors = []
    observed = {}
    windows = {normalize_ea(w["vtable_ea"]): w for w in validated["windows"]}
    for vtable, window in windows.items():
        source_segment = segment_info(vtable)
        if source_segment is None or source_segment[2] != "__const":
            errors.append(
                f"source vtable segment mismatch class={window['class_name']} "
                f"vtable=0x{vtable:X} segment={None if source_segment is None else source_segment[2]}"
            )

    for row in validated["rows"]:
        cls = row["class_name"]
        vtable = normalize_ea(row["vtable_ea"])
        offset = normalize_ea(row["offset"])
        storage = normalize_ea(row["storage_ea"])
        expected_raw = normalize_ea(row["raw_qword"])
        target, read_status = read_pointer(storage)
        if read_status != "OK":
            errors.append(f"{read_status} class={cls} storage=0x{storage:X}")
            continue
        if target != expected_raw:
            errors.append(
                f"RAW_QWORD_MISMATCH class={cls} vtable=0x{vtable:X} offset=0x{offset:X} "
                f"actual=0x{target:X} expected=0x{expected_raw:X}"
            )
            continue
        target_segment = segment_info(target) if target else None
        fn = function_info(target) if target else None
        actual_classification = classify_target(target, target_segment, fn)
        expected_classification = row["classification"]
        if actual_classification != expected_classification:
            errors.append(
                f"CLASSIFICATION_MISMATCH class={cls} storage=0x{storage:X} "
                f"actual={actual_classification} expected={expected_classification}"
            )
            continue
        if actual_classification == "TARGET_HAS_FUNCTION" and target_segment[2] != "__text":
            errors.append(
                f"FUNCTION_TARGET_NOT_TEXT storage=0x{storage:X} "
                f"actual_segment={target_segment[2]}"
            )
            continue
        if actual_classification == "NON_TEXT_TARGET":
            expected_segment = row["target_segment"].split("[", 1)[0]
            if target_segment[2] != expected_segment:
                errors.append(
                    f"NON_TEXT_SEGMENT_MISMATCH storage=0x{storage:X} "
                    f"actual={target_segment[2]} expected={expected_segment}"
                )
                continue
        if actual_classification != "TARGET_HAS_FUNCTION":
            add(
                f"QWORD_ROW status=OK class={cls} vtable=0x{vtable:X} offset=0x{offset:X} "
                f"raw=0x{target:016X} classification={actual_classification}"
            )
            continue

        expected_fn = row["function"]
        actual_start, actual_end, actual_name = fn
        if (
            actual_start != normalize_ea(expected_fn["start"])
            or actual_end != normalize_ea(expected_fn["end"])
            or actual_name != expected_fn["name"]
        ):
            errors.append(
                f"FUNCTION_RECORD_MISMATCH target=0x{target:X} actual=0x{actual_start:X}-"
                f"0x{actual_end:X}:{actual_name} expected={expected_fn['start']}-"
                f"{expected_fn['end']}:{expected_fn['name']}"
            )
            continue
        key = target
        if key not in observed:
            observed[key] = {
                "target": target,
                "start": actual_start,
                "end": actual_end,
                "name": actual_name,
                "classes": set(),
                "offsets": set(),
                "vtables": set(),
                "rows": 0,
            }
        item = observed[key]
        item["classes"].add(cls)
        item["offsets"].add(offset)
        item["vtables"].add(vtable)
        item["rows"] += 1
        add(
            f"QWORD_ROW status=OK class={cls} vtable=0x{vtable:X} offset=0x{offset:X} "
            f"raw=0x{target:016X} function=0x{actual_start:X}-0x{actual_end:X}:{actual_name}"
        )

    if errors:
        add(f"LIVE_MATRIX_ERRORS={len(errors)}")
        for value in errors:
            add("  ERROR=" + value)
        raise RuntimeError("live IDA tail matrix validation failed")

    if len(observed) != 206:
        raise RuntimeError(f"live unique function target count mismatch: {len(observed)}")

    results = []
    expected_map = validated["functions"]
    for target in sorted(observed):
        item = observed[target]
        expected = expected_map[target]
        expected_occurrences = validated["observed_function_targets"][target]["rows"]
        if item["rows"] != expected_occurrences:
            raise RuntimeError(
                f"live qword occurrence count mismatch at 0x{target:X}: "
                f"actual={item['rows']} expected={expected_occurrences}"
            )
        results.append({
            "target": target,
            "start": item["start"],
            "end": item["end"],
            "name": item["name"],
            "classes": sorted(item["classes"]),
            "offsets": sorted(item["offsets"]),
            "vtables": sorted(item["vtables"]),
            "rows": item["rows"],
            "already_in_common_body": bool(expected["already_in_common_body"]),
        })
    if sum(1 for x in results if x["already_in_common_body"]) != 9:
        raise RuntimeError("previously inspected target count mismatch")
    if sum(1 for x in results if not x["already_in_common_body"]) != 197:
        raise RuntimeError("new target count mismatch")
    return results


def safe_disasm(ea):
    try:
        return idc.generate_disasm_line(ea, 0) or "<no-disassembly>"
    except Exception as exc:
        return f"<disassembly-error:{type(exc).__name__}:{exc}>"


def safe_mnemonic(ea):
    try:
        return (idc.print_insn_mnem(ea) or "").upper()
    except Exception:
        return ""


def safe_operand(ea, index):
    try:
        return idc.print_operand(ea, index) or ""
    except Exception:
        return ""


def parse_immediate(value):
    text = (value or "").strip().upper()
    if not text.startswith("#"):
        return None
    text = text[1:]
    try:
        if text.startswith("-0X"):
            return -int(text[3:], 16)
        if text.startswith("0X"):
            return int(text[2:], 16)
        return int(text, 10)
    except Exception:
        return None


def inspect_one(item, index, totals, decompiler_state):
    start, end = item["start"], item["end"]
    target = item["target"]
    try:
        eas = sorted(set(int(ea) for ea in idautils.FuncItems(start) if start <= int(ea) < end))
    except Exception as exc:
        add(
            f"TARGET_INDEX={index}/197 target=0x{target:X} FUNC_ITEMS_ERROR="
            f"{type(exc).__name__}:{exc}"
        )
        totals["func_items_errors"] += 1
        return

    truncated = len(eas) > MAX_INSTRUCTIONS
    selected = eas[:MAX_INSTRUCTIONS]
    decoded = []
    decode_failures = 0
    mnemonic_counts = collections.Counter()
    immediate_writes = []
    return_count = 0
    calls = 0
    loads = 0
    stores = 0
    branches = 0

    add("")
    add(
        f"TARGET_INDEX={index}/197 target=0x{target:X} "
        f"function=0x{start:X}-0x{end:X}:{item['name']} "
        f"body_bytes=0x{end-start:X} occurrences={item['rows']} "
        f"classes={','.join(item['classes'])} "
        f"offsets={','.join('0x%X' % x for x in item['offsets'])} "
        f"vtables={','.join('0x%X' % x for x in item['vtables'])}"
    )
    add(
        f"FUNCTION_ITEMS={len(eas)} SELECTED_ITEMS={len(selected)} "
        f"FUNCTION_TRUNCATED={'YES' if truncated else 'NO'}"
    )

    for instruction_index, ea in enumerate(selected):
        insn = ida_ua.insn_t()
        try:
            size = int(ida_ua.decode_insn(insn, ea))
        except Exception as exc:
            size = 0
            reason = f"{type(exc).__name__}:{exc}"
        else:
            reason = "DECODE_FAILED"
        if size <= 0:
            decode_failures += 1
            add(f"  DECODE_FAILURE ea=0x{ea:X} reason={reason}")
            continue

        mnemonic = safe_mnemonic(ea)
        op0 = safe_operand(ea, 0)
        op1 = safe_operand(ea, 1)
        disasm = safe_disasm(ea)
        mnemonic_counts[mnemonic] += 1
        if mnemonic in ("RET", "RETAA", "RETAB"):
            return_count += 1
        if mnemonic in ("BL", "BLRAA", "BLRAB", "BLR"):
            calls += 1
        if mnemonic.startswith(("LDR", "LDUR", "LDNP", "LDP", "LDAR")):
            loads += 1
        if mnemonic.startswith(("STR", "STUR", "STNP", "STP", "STLR")):
            stores += 1
        if mnemonic.startswith(("B.", "CBZ", "CBNZ", "TBZ", "TBNZ")) or mnemonic in ("B", "BR"):
            branches += 1

        destination = op0.strip().upper()
        immediate = parse_immediate(op1)
        if (
            destination in ("W0", "X0")
            and immediate is not None
            and mnemonic in ("MOV", "MOVZ", "MOVN", "ORR")
        ):
            immediate_writes.append((ea, destination, op1, immediate, mnemonic))

        decoded.append((ea, size, mnemonic, disasm))
        add(
            f"  INS[{instruction_index:04d}] ea=0x{ea:X} size={size} "
            f"mnem={mnemonic} text={disasm}"
        )

    if len(eas) > MAX_INSTRUCTIONS:
        add(f"  FUNCTION_TRUNCATED={len(eas)}/{MAX_INSTRUCTIONS}")

    if immediate_writes:
        values = ",".join(
            f"0x{ea:X}:{reg}={operand}({value})/{mnem}"
            for ea, reg, operand, value, mnem in immediate_writes
        )
        add("  SCALAR_IMMEDIATE_WRITES=" + values)

    pure_immediate = (
        return_count >= 1
        and len(immediate_writes) == 1
        and calls == 0
        and loads == 0
        and stores == 0
        and branches == 0
        and all(
            row[2] in ("MOV", "MOVZ", "MOVN", "NOP", "RET", "RETAA", "RETAB")
            for row in decoded
        )
    )
    broader_immediate = bool(immediate_writes and return_count > 0)
    if pure_immediate:
        add("  BODY_PATTERN=PURE_IMMEDIATE_SCALAR_RETURN_CANDIDATE")
        totals["pure_immediate_candidates"] += 1
    elif broader_immediate:
        add("  BODY_PATTERN=IMMEDIATE_SCALAR_WRITE_WITH_RETURN_CANDIDATE")
        totals["broader_immediate_candidates"] += 1
    else:
        add("  BODY_PATTERN=NO_SIMPLE_IMMEDIATE_RETURN_PATTERN")

    body_complete = bool(decoded) and not truncated and decode_failures == 0
    add(
        f"BODY_DECODE_STATUS={'COMPLETE' if body_complete else 'INCOMPLETE'} "
        f"decoded={len(decoded)} decode_failures={decode_failures} "
        f"returns={return_count} calls={calls} loads={loads} stores={stores} "
        f"branches={branches} mnemonic_counts={dict(mnemonic_counts)}"
    )
    totals["functions_inspected"] += 1
    totals["body_complete"] += int(body_complete)
    totals["decode_failures"] += decode_failures

    if not HEXRAYS_AVAILABLE:
        add("DECOMPILER_STATUS=UNAVAILABLE")
        decompiler_state["unavailable"] += 1
        return
    try:
        cfunc = ida_hexrays.decompile(start)
        if cfunc is None:
            add("DECOMPILER_STATUS=NO_PSEUDOCODE")
            decompiler_state["no_pseudocode"] += 1
            return
        pseudo_lines = []
        for line in cfunc.get_pseudocode():
            value = str(line.line)
            if ida_lines is not None:
                value = ida_lines.tag_remove(value)
            pseudo_lines.append(value)
        pseudo = "\n".join(pseudo_lines)
        pseudo_truncated = len(pseudo) > MAX_PSEUDOCODE_CHARS
        shown = pseudo[:MAX_PSEUDOCODE_CHARS]
        add(
            f"DECOMPILER_STATUS={'TRUNCATED' if pseudo_truncated else 'OK'} "
            f"chars={len(pseudo)} shown={len(shown)}"
        )
        for value in shown.splitlines():
            add("  C: " + value)
        decompiler_state["truncated" if pseudo_truncated else "ok"] += 1
    except Exception as exc:
        add(f"DECOMPILER_STATUS=ERROR:{type(exc).__name__}:{exc}")
        decompiler_state["errors"] += 1


def run():
    matrix_bytes = MATRIX_PATH.read_bytes()
    actual_blob = git_blob_sha(matrix_bytes)
    add(f"MATRIX_BYTES={len(matrix_bytes)}")
    add(f"MATRIX_GIT_BLOB_ACTUAL={actual_blob}")
    if actual_blob != MATRIX_BLOB:
        raise RuntimeError("matrix git blob mismatch")
    matrix = json.loads(matrix_bytes.decode("utf-8"))
    validated = self_test(matrix)

    imagebase = int(ida_nalt.get_imagebase())
    add(f"ActualImageBase=0x{imagebase:X}")
    if imagebase != EXPECTED_IMAGEBASE:
        raise RuntimeError(
            f"unexpected image base 0x{imagebase:X}; expected 0x{EXPECTED_IMAGEBASE:X}"
        )
    try:
        add(f"InputFile={idc.get_input_file_path()}")
    except Exception:
        add("InputFile=<unavailable>")

    add("MATRIX_WINDOWS=40 MATRIX_QWORD_ROWS=431 FUNCTION_POINTER_ROWS=310")
    add("MATRIX_UNIQUE_FUNCTION_TARGETS=206 PREVIOUSLY_INSPECTED=9 NEW_FUNCTION_BODIES=197")
    live_functions = build_live_inventory(matrix, validated)
    add("LIVE_QWORD_ROWS_VALIDATED=431")
    add("LIVE_FUNCTION_POINTER_ROWS_VALIDATED=310")
    add("LIVE_UNIQUE_FUNCTION_TARGETS_VALIDATED=206")

    skipped = [x for x in live_functions if x["already_in_common_body"]]
    for item in skipped:
        add(
            f"SKIPPED_PREVIOUSLY_INSPECTED target=0x{item['target']:X} "
            f"function=0x{item['start']:X}-0x{item['end']:X}:{item['name']} "
            f"classes={','.join(item['classes'])}"
        )

    new_targets = [x for x in live_functions if not x["already_in_common_body"]]
    if len(new_targets) != 197 or len(skipped) != 9:
        raise RuntimeError("new/previously-inspected split mismatch")

    totals = collections.Counter()
    decompiler_state = collections.Counter()
    for index, item in enumerate(new_targets, 1):
        if (index - 1) % 20 == 0:
            add(f"PROGRESS_TARGET_INDEX={index-1}/197")
        inspect_one(item, index, totals, decompiler_state)

    add("")
    add("SUMMARY")
    add("VTABLE_WINDOWS=40")
    add(f"QWORD_ROWS_VALIDATED={431}")
    add(f"FUNCTION_POINTER_ROWS_VALIDATED={310}")
    add(f"UNIQUE_FUNCTION_TARGETS_VALIDATED={len(live_functions)}")
    add(f"PREVIOUSLY_INSPECTED_FUNCTIONS_SKIPPED={len(skipped)}")
    add(f"NEW_FUNCTION_BODIES={len(new_targets)}")
    add(f"FUNCTIONS_INSPECTED={totals['functions_inspected']}")
    add(f"FUNCTION_ITEMS_ERRORS={totals['func_items_errors']}")
    add(f"BODY_DECODE_COMPLETE={totals['body_complete']}")
    add(f"BODY_DECODE_FAILURES={totals['decode_failures']}")
    add(f"PURE_IMMEDIATE_SCALAR_RETURN_CANDIDATES={totals['pure_immediate_candidates']}")
    add(f"IMMEDIATE_SCALAR_WRITE_WITH_RETURN_CANDIDATES={totals['broader_immediate_candidates']}")
    add(f"DECOMPILER_OK={decompiler_state['ok']}")
    add(f"DECOMPILER_TRUNCATED={decompiler_state['truncated']}")
    add(f"DECOMPILER_NO_PSEUDOCODE={decompiler_state['no_pseudocode']}")
    add(f"DECOMPILER_ERRORS={decompiler_state['errors']}")
    add(f"DECOMPILER_UNAVAILABLE={decompiler_state['unavailable']}")
    add("GETFIELDSIZE_IDENTIFIED=NO")
    add("FPropertyLayoutValidated=NO")
    add("IDB_MODIFIED=NO")
    add("FUNCTION_RENAMES=0 COMMENTS_ADDED=0 BYTES_PATCHED=0 TYPE_INFO_CHANGED=NO STRUCTURES_CHANGED=NO")
    add("PROCESS_ATTACHED=NO LIVE_MEMORY_READ=NO GAME_MEMORY_WRITTEN=NO CORE_READ=NO SQLITE_READ=NO DEBUGGER_USED=NO")
    add("STAGE_2=OPEN STAGE_3_UFUNCTION=BLOCKED")

    complete = (
        totals["functions_inspected"] == 197
        and totals["func_items_errors"] == 0
        and totals["body_complete"] == 197
        and decompiler_state["errors"] == 0
        and decompiler_state["no_pseudocode"] == 0
        and decompiler_state["unavailable"] == 0
        and decompiler_state["truncated"] == 0
    )
    add(
        "CP69_TAIL_TARGET_BODY_RECON="
        + ("READ_ONLY_STATIC_COMPLETE" if complete else "READ_ONLY_STATIC_WITH_LIMITATIONS")
    )


def main():
    try:
        run()
    except Exception as exc:
        add("CP69_TAIL_TARGET_BODY_RECON=FAILED")
        add(f"REASON={type(exc).__name__}:{exc}")
        add("TRACEBACK:")
        add(traceback.format_exc().rstrip())
        add("GETFIELDSIZE_IDENTIFIED=NO")
        add("FPropertyLayoutValidated=NO STAGE_2=OPEN STAGE_3_UFUNCTION=BLOCKED")
        add("IDB_MODIFIED=NO PROCESS_ATTACHED=NO LIVE_MEMORY_READ=NO GAME_MEMORY_WRITTEN=NO CORE_READ=NO SQLITE_READ=NO")

    base_text = "\n".join(REPORT) + "\n"
    try:
        with OUTPUT.open("x", encoding="utf-8") as handle:
            handle.write(base_text)
        metadata = (
            f"REPORT_PATH={OUTPUT}\n"
            f"REPORT_BYTES={OUTPUT.stat().st_size}\n"
            f"REPORT_SHA256={hashlib.sha256(base_text.encode('utf-8')).hexdigest()}\n"
        )
    except Exception as exc:
        metadata = f"REPORT_WRITE_ERROR={type(exc).__name__}:{exc}\n"
    final_text = base_text + metadata
    print(final_text, end="")
    try:
        result = subprocess.run(
            ["/usr/bin/pbcopy"], input=final_text, text=True,
            capture_output=True, check=False
        )
        print(f"CLIPBOARD_STATUS=EXIT_{result.returncode}")
    except Exception as exc:
        print(f"CLIPBOARD_STATUS=ERROR_{type(exc).__name__}:{exc}")


if __name__ == "__main__":
    main()
