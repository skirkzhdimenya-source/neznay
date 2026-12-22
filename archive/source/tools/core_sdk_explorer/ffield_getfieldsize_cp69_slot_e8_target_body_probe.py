#!/usr/bin/env python3
import collections
import datetime
import hashlib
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
SLOT_OFFSET = 0xE8
MAX_INSTRUCTIONS = 1024
MAX_PSEUDOCODE_CHARS = 120000
TAIL_REPORT_BLOB = "5ba5ea712e400559df1749d8cb10bc2e63b219c5"
BODY_REPORT_BLOB = "0e4e6f4c4e7048ee2dc2e0ca6e8e0a84e104b94a"
CONTRACT_PATH = "archive/docs/CP69_IDA_VTABLE_SLOT_E8_TARGET_BODY_RECON_CONTRACT.md"
CONTRACT_COMMIT = "390d93b56bec13616f208d8974aad5ec3c9aae18"

VTABLE_ROWS = (
    ("ArrayProperty", 0x10B6337A8, 0x10137E878),
    ("BoolProperty", 0x10B637728, 0x10139FF1C),
    ("BoolProperty", 0x10B645E90, 0x10139FF1C),
    ("ByteProperty", 0x10B637938, 0x1013A1B94),
    ("ByteProperty", 0x10B644810, 0x1013A1B94),
    ("ClassProperty", 0x10B637BB8, 0x101382CE0),
    ("DelegateProperty", 0x10B637DC0, 0x1013A4524),
    ("DoubleProperty", 0x10B62C068, 0x1013A1DB4),
    ("EnumProperty", 0x10B62EA28, 0x1012D7860),
    ("EnumProperty", 0x10B647F68, 0x1012D7860),
    ("FieldPathProperty", 0x10B62ED28, 0x1012DC224),
    ("FloatProperty", 0x10B62BB48, 0x1013A1DB4),
    ("FloatProperty", 0x10B645A10, 0x1013A1DB4),
    ("Int16Property", 0x10B639170, 0x1013A1DB4),
    ("Int64Property", 0x10B62B148, 0x1013A1DB4),
    ("Int8Property", 0x10B638F30, 0x1013A1DB4),
    ("IntProperty", 0x10B62A6E8, 0x1013A1DB4),
    ("IntProperty", 0x10B644ED0, 0x1013A1DB4),
    ("InterfaceProperty", 0x10B637F70, 0x1013A62E8),
    ("LazyObjectProperty", 0x10B638120, 0x101382CE0),
    ("MapProperty", 0x10B638368, 0x1013AE714),
    ("MulticastInlineDelegateProperty", 0x10B638738, 0x1013B2934),
    ("MulticastSparseDelegateProperty", 0x10B638918, 0x1013B2934),
    ("NameProperty", 0x10B638B00, 0x1013B46F8),
    ("NameProperty", 0x10B646E20, 0x1013B46F8),
    ("ObjectProperty", 0x10B6395F0, 0x101382CE0),
    ("ObjectProperty", 0x10B646040, 0x101382CE0),
    ("OptionalProperty", 0x10B6398B8, 0x1013B9860),
    ("SetProperty", 0x10B63ABA8, 0x1013C435C),
    ("SoftClassProperty", 0x10B63AD98, 0x1013C7684),
    ("SoftObjectProperty", 0x10B63AFA0, 0x1013C7684),
    ("StrProperty", 0x10B642D70, 0x101402F1C),
    ("StructProperty", 0x10B63B1A8, 0x1013C9578),
    ("StructProperty", 0x10B647690, 0x1013C9578),
    ("TextProperty", 0x10B642FB0, 0x101404CA8),
    ("TextProperty", 0x10B647DB8, 0x101404CA8),
    ("UInt16Property", 0x10B6393B0, 0x1013A1DB4),
    ("UInt32Property", 0x10B62ABE8, 0x1013A1DB4),
    ("UInt64Property", 0x10B62B608, 0x1013A1DB4),
    ("WeakObjectProperty", 0x10B63B458, 0x101382CE0),
)

EXPECTED_FUNCTIONS = {
    0x1012D7860: (0x1012D7BF8, 2, "EnumProperty"),
    0x1012DC224: (0x1012DC40C, 1, "FieldPathProperty"),
    0x10137E878: (0x10137EB38, 1, "ArrayProperty"),
    0x101382CE0: (0x101382FD4, 5, "Class/LazyObject/Object/WeakObject"),
    0x10139FF1C: (0x1013A0068, 2, "BoolProperty"),
    0x1013A1B94: (0x1013A1DB4, 2, "ByteProperty"),
    0x1013A1DB4: (0x1013A1E54, 11, "Double/Float/Int*/UInt*"),
    0x1013A4524: (0x1013A461C, 1, "DelegateProperty"),
    0x1013A62E8: (0x1013A6500, 1, "InterfaceProperty"),
    0x1013AE714: (0x1013AECF0, 1, "MapProperty"),
    0x1013B2934: (0x1013B2BF4, 2, "MulticastInline/SparseDelegate"),
    0x1013B46F8: (0x1013B48D8, 2, "NameProperty"),
    0x1013B9860: (0x1013B9A0C, 1, "OptionalProperty"),
    0x1013C435C: (0x1013C4794, 1, "SetProperty"),
    0x1013C7684: (0x1013C7970, 2, "SoftClass/SoftObject"),
    0x1013C9578: (0x1013C9744, 2, "StructProperty"),
    0x101402F1C: (0x1014030F4, 1, "StrProperty"),
    0x101404CA8: (0x101404EAC, 2, "TextProperty"),
}

EXPECTED_CLASSES = frozenset(row[0] for row in VTABLE_ROWS)
OUTPUT = Path(
    f"/tmp/SilverPalace_FProperty_GetFieldSize_SlotE8_Targets_CP69_{datetime.datetime.now():%Y%m%d_%H%M%S}.txt"
)
REPORT = [
    "SILVER PALACE FPROPERTY CP69 VTABLE SLOT +0xE8 TARGET BODY RECONNAISSANCE",
    "Purpose: inspect the 18 exact function bodies reached by the 40 saved CP69 vtable entries at byte offset +0xE8.",
    "The +0xE8 slot and all target methods remain semantically UNKNOWN.",
    "No method names, GetFieldSize roles, object sizes, or allocation boundaries are inferred.",
    "Static IDA database only; no core/SQLite/live process/debugger access and no IDB mutation.",
    f"EXPECTED_IMAGEBASE=0x{EXPECTED_IMAGEBASE:X}",
    f"SLOT_OFFSET=0x{SLOT_OFFSET:X}",
    f"TAIL_REPORT_BLOB={TAIL_REPORT_BLOB}",
    f"BODY_REPORT_BLOB={BODY_REPORT_BLOB}",
    f"CONTRACT_PATH={CONTRACT_PATH}",
    f"CONTRACT_COMMIT={CONTRACT_COMMIT}",
    f"MAX_INSTRUCTIONS={MAX_INSTRUCTIONS}",
    f"MAX_PSEUDOCODE_CHARS={MAX_PSEUDOCODE_CHARS}",
]


def add(value=""):
    REPORT.append(str(value))


def validate_range(target, start, end):
    expected = EXPECTED_FUNCTIONS.get(target)
    if expected is None:
        raise RuntimeError(f"unknown function target 0x{target:X}")
    expected_end = expected[0]
    if start != target or end != expected_end or end <= start:
        raise RuntimeError(
            f"function range mismatch target=0x{target:X} actual=0x{start:X}-0x{end:X} "
            f"expected=0x{target:X}-0x{expected_end:X}"
        )
    return expected


def validate_matrix(rows):
    if len(rows) != 40:
        raise RuntimeError(f"vtable row count mismatch: {len(rows)}")
    addresses = set()
    classes = set()
    target_counts = collections.Counter()
    for class_name, vtable, target in rows:
        if not class_name:
            raise RuntimeError("empty class label")
        if vtable in addresses:
            raise RuntimeError(f"duplicate vtable address 0x{vtable:X}")
        if vtable < EXPECTED_IMAGEBASE:
            raise RuntimeError(f"vtable below expected image base: 0x{vtable:X}")
        if target not in EXPECTED_FUNCTIONS:
            raise RuntimeError(f"unexpected +0xE8 target 0x{target:X}")
        addresses.add(vtable)
        classes.add(class_name)
        target_counts[target] += 1
    if len(addresses) != 40 or classes != EXPECTED_CLASSES or len(classes) != 31:
        raise RuntimeError("vtable/class identity coverage mismatch")
    if set(target_counts) != set(EXPECTED_FUNCTIONS) or len(target_counts) != 18:
        raise RuntimeError("unique +0xE8 target set mismatch")
    for target, expected in EXPECTED_FUNCTIONS.items():
        if target_counts[target] != expected[1]:
            raise RuntimeError(
                f"target population mismatch 0x{target:X}: {target_counts[target]} != {expected[1]}"
            )
    return classes, addresses, target_counts


def self_test():
    classes, addresses, counts = validate_matrix(VTABLE_ROWS)
    if (len(classes), len(addresses), len(counts), sum(counts.values())) != (31, 40, 18, 40):
        raise RuntimeError("valid matrix self-test failed")
    validate_range(0x1013AE714, 0x1013AE714, 0x1013AECF0)

    bad = list(VTABLE_ROWS)
    bad[1] = (bad[1][0], bad[0][1], bad[1][2])
    try:
        validate_matrix(tuple(bad))
        raise RuntimeError("duplicate vtable address unexpectedly accepted")
    except RuntimeError as exc:
        if "duplicate vtable" not in str(exc):
            raise

    bad = list(VTABLE_ROWS)
    bad[0] = (bad[0][0], bad[0][1], 0x101000000)
    try:
        validate_matrix(tuple(bad))
        raise RuntimeError("unknown target unexpectedly accepted")
    except RuntimeError as exc:
        if "unexpected +0xE8 target" not in str(exc):
            raise

    try:
        validate_matrix(VTABLE_ROWS[:-1])
        raise RuntimeError("missing vtable row unexpectedly accepted")
    except RuntimeError as exc:
        if "row count mismatch" not in str(exc):
            raise

    try:
        validate_range(0x1013AE714, 0x1013AE714, 0x1013AECF8)
        raise RuntimeError("incorrect function range unexpectedly accepted")
    except RuntimeError as exc:
        if "function range mismatch" not in str(exc):
            raise

    add("CP69_SLOT_E8_SELF_TESTS=PASS")
    add("CP69_SLOT_E8_SELF_TEST_CASES=5")
    return classes, addresses, counts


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


def ref_description(ea):
    info = function_info(ea)
    if info is not None:
        return f"0x{ea:X}:0x{info[0]:X}-0x{info[1]:X}:{info[2]}"
    seg = segment_info(ea)
    if seg is not None:
        return f"0x{ea:X}:{seg[2]}"
    return f"0x{ea:X}:NO_FUNCTION_OR_SEGMENT"


def build_target_inventory():
    observed = collections.defaultdict(
        lambda: {"classes": set(), "vtables": [], "rows": 0, "name": ""}
    )
    errors = []
    observed_class_set = set()

    for class_name, vtable, expected_target in VTABLE_ROWS:
        observed_class_set.add(class_name)
        source_segment = segment_info(vtable)
        if source_segment is None:
            add(
                f"VTABLE_SLOT status=SOURCE_NO_SEGMENT class={class_name} "
                f"vtable=0x{vtable:X} storage=0x{vtable + SLOT_OFFSET:X}"
            )
            errors.append(f"source vtable 0x{vtable:X} has no segment")
            continue
        if source_segment[2] != "__const":
            add(
                f"VTABLE_SLOT status=SOURCE_NOT_CONST class={class_name} "
                f"vtable=0x{vtable:X} segment={source_segment[2]}"
            )
            errors.append(f"source vtable 0x{vtable:X} is not in __const")
            continue

        storage_ea = vtable + SLOT_OFFSET
        target, read_status = read_pointer(storage_ea)
        if read_status != "OK":
            add(
                f"VTABLE_SLOT status={read_status} class={class_name} "
                f"vtable=0x{vtable:X} storage=0x{storage_ea:X}"
            )
            errors.append(f"unreadable slot for {class_name} at 0x{storage_ea:X}: {read_status}")
            continue
        if target == 0:
            add(
                f"VTABLE_SLOT status=NULL_POINTER class={class_name} "
                f"vtable=0x{vtable:X} storage=0x{storage_ea:X}"
            )
            errors.append(f"null slot for {class_name} at 0x{storage_ea:X}")
            continue
        if target != expected_target:
            add(
                f"VTABLE_SLOT status=EXPECTED_TARGET_MISMATCH class={class_name} "
                f"vtable=0x{vtable:X} storage=0x{storage_ea:X} "
                f"actual=0x{target:X} expected=0x{expected_target:X}"
            )
            errors.append(f"target mismatch for {class_name} at 0x{storage_ea:X}")
            continue

        target_segment = segment_info(target)
        if target_segment is None:
            add(
                f"VTABLE_SLOT status=TARGET_NO_SEGMENT class={class_name} "
                f"vtable=0x{vtable:X} target=0x{target:X}"
            )
            errors.append(f"target 0x{target:X} has no segment")
            continue
        if target_segment[2] != "__text":
            add(
                f"VTABLE_SLOT status=TARGET_NOT_TEXT class={class_name} "
                f"vtable=0x{vtable:X} target=0x{target:X} segment={target_segment[2]}"
            )
            errors.append(f"target 0x{target:X} is not in __text")
            continue

        info = function_info(target)
        if info is None:
            add(
                f"VTABLE_SLOT status=TARGET_NO_FUNCTION class={class_name} "
                f"vtable=0x{vtable:X} target=0x{target:X}"
            )
            errors.append(f"target 0x{target:X} has no IDA function")
            continue
        try:
            validate_range(target, info[0], info[1])
        except Exception as exc:
            add(
                f"VTABLE_SLOT status=FUNCTION_RANGE_MISMATCH class={class_name} "
                f"vtable=0x{vtable:X} target=0x{target:X} "
                f"actual=0x{info[0]:X}-0x{info[1]:X} reason={exc}"
            )
            errors.append(str(exc))
            continue

        item = observed[target]
        item["classes"].add(class_name)
        item["vtables"].append(vtable)
        item["rows"] += 1
        item["name"] = info[2]
        add(
            f"VTABLE_SLOT status=OK class={class_name} vtable=0x{vtable:X} "
            f"storage=0x{storage_ea:X} target=0x{target:X} "
            f"function=0x{info[0]:X}-0x{info[1]:X}:{info[2]}"
        )

    if errors:
        add(f"VTABLE_RECON_ERRORS={len(errors)}")
        for value in errors:
            add(f"  ERROR={value}")
        raise RuntimeError("vtable +0xE8 inventory validation failed")
    if len(VTABLE_ROWS) != 40 or len(observed_class_set) != 31:
        raise RuntimeError("source matrix row/class count mismatch")
    if set(observed) != set(EXPECTED_FUNCTIONS) or len(observed) != 18:
        raise RuntimeError("live IDA +0xE8 unique target set mismatch")

    for target, expected in EXPECTED_FUNCTIONS.items():
        item = observed[target]
        if item["rows"] != expected[1]:
            raise RuntimeError(
                f"live IDA target population mismatch 0x{target:X}: "
                f"{item['rows']} != {expected[1]}"
            )

    result = []
    for target in sorted(observed):
        item = observed[target]
        expected_end = EXPECTED_FUNCTIONS[target][0]
        result.append({
            "target": target,
            "start": target,
            "end": expected_end,
            "name": item["name"],
            "classes": sorted(item["classes"]),
            "vtables": sorted(item["vtables"]),
            "rows": item["rows"],
        })
    return result


def code_refs(ea, incoming=False):
    try:
        if incoming:
            refs = idautils.CodeRefsTo(ea, False)
        else:
            refs = idautils.CodeRefsFrom(ea, False)
        return sorted(set(int(value) for value in refs)), None
    except Exception as exc:
        return [], f"{type(exc).__name__}:{exc}"


def inspect_one(item, totals, decompiler_state, index):
    target = item["target"]
    start, end = item["start"], item["end"]
    eas = []
    try:
        eas = sorted(set(
            int(ea) for ea in idautils.FuncItems(start)
            if start <= int(ea) < end
        ))
    except Exception as exc:
        add(
            f"TARGET_INDEX={index + 1}/18 ea=0x{target:X} "
            f"FUNC_ITEMS_ERROR={type(exc).__name__}:{exc}"
        )
        totals["func_items_errors"] += 1
        return

    truncated = len(eas) > MAX_INSTRUCTIONS
    selected_eas = eas[:MAX_INSTRUCTIONS]
    decode_failures = 0
    decoded = []
    mnemonic_counts = collections.Counter()
    return_count = 0
    call_count = 0
    indirect_call_count = 0
    branch_count = 0
    direct_targets = collections.Counter()
    xref_errors = []

    add("")
    add(
        f"TARGET_INDEX={index + 1}/18 ea=0x{target:X} "
        f"function=0x{start:X}-0x{end:X}:{item['name']} "
        f"body_bytes=0x{end - start:X} occurrences={item['rows']} "
        f"classes={','.join(item['classes'])} "
        f"vtables={','.join('0x%X' % x for x in item['vtables'])}"
    )
    add(
        f"FUNCTION_ITEMS={len(eas)} SELECTED_ITEMS={len(selected_eas)} "
        f"FUNCTION_TRUNCATED={'YES' if truncated else 'NO'}"
    )

    for ins_index, ea in enumerate(selected_eas):
        insn = ida_ua.insn_t()
        try:
            size = int(ida_ua.decode_insn(insn, ea))
        except Exception as exc:
            size = 0
            decode_error = f"{type(exc).__name__}:{exc}"
        else:
            decode_error = "DECODE_FAILED"
        if size <= 0:
            decode_failures += 1
            add(f"  DECODE_FAILURE ea=0x{ea:X} reason={decode_error}")
            continue

        mnemonic = safe_mnemonic(ea)
        operand0 = safe_operand(ea, 0)
        operand1 = safe_operand(ea, 1)
        disasm = safe_disasm(ea)
        mnemonic_counts[mnemonic] += 1
        if mnemonic in ("RET", "RETAA", "RETAB"):
            return_count += 1
        if mnemonic in ("BL", "BLRAA", "BLRAB"):
            call_count += 1
        if mnemonic in ("BLR",):
            call_count += 1
            indirect_call_count += 1
        if mnemonic in ("B", "BR") or mnemonic.startswith(("B.", "CBZ", "CBNZ", "TBZ", "TBNZ")):
            branch_count += 1

        refs, refs_error = code_refs(ea, incoming=False)
        if refs_error:
            xref_errors.append(f"from 0x{ea:X}: {refs_error}")
        if refs:
            for ref in refs:
                direct_targets[ref] += 1
            ref_text = ",".join(ref_description(ref) for ref in refs)
            add(f"  CODE_REFS_FROM ea=0x{ea:X} mnem={mnemonic} refs={ref_text}")
        elif mnemonic in ("BLR", "BLRAA", "BLRAB", "BR"):
            add(
                f"  INDIRECT_DISPATCH ea=0x{ea:X} mnem={mnemonic} "
                f"operand0={operand0} operand1={operand1}"
            )

        decoded.append((ea, size, mnemonic, disasm))
        add(f"  INS[{ins_index:03d}] ea=0x{ea:X} size={size} mnem={mnemonic} text={disasm}")

    for destination, count in sorted(direct_targets.items()):
        add(f"DIRECT_CODE_XREF_TARGET ea=0x{destination:X} references={count} target={ref_description(destination)}")

    incoming, incoming_error = code_refs(start, incoming=True)
    if incoming_error:
        xref_errors.append(f"incoming to 0x{start:X}: {incoming_error}")
        add(f"INCOMING_CODE_REFS_STATUS=ERROR:{incoming_error}")
    else:
        add(f"INCOMING_CODE_REFS_COUNT={len(incoming)}")
        for source in incoming:
            add(f"  INCOMING_CODE_REF source={ref_description(source)}")

    if xref_errors:
        for value in xref_errors:
            add(f"XREF_ERROR={value}")

    body_complete = not truncated and decode_failures == 0 and bool(decoded)
    add(
        f"BODY_DECODE_STATUS={'COMPLETE' if body_complete else 'INCOMPLETE'} "
        f"decoded={len(decoded)} decode_failures={decode_failures} "
        f"returns={return_count} calls={call_count} indirect_calls={indirect_call_count} "
        f"branches={branch_count} mnemonic_counts={dict(mnemonic_counts)}"
    )
    totals["functions_inspected"] += 1
    totals["decode_failures"] += decode_failures
    totals["body_complete"] += int(body_complete)
    totals["incoming_xref_errors"] += int(incoming_error is not None)
    totals["outgoing_xref_errors"] += len(xref_errors) - int(incoming_error is not None)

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
        if len(pseudo) > MAX_PSEUDOCODE_CHARS:
            shown = pseudo[:MAX_PSEUDOCODE_CHARS]
            pseudo_truncated = True
        else:
            shown = pseudo
            pseudo_truncated = False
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
    classes, addresses, counts = self_test()
    add(f"ActualImageBase=0x{int(ida_nalt.get_imagebase()):X}")
    imagebase = int(ida_nalt.get_imagebase())
    if imagebase != EXPECTED_IMAGEBASE:
        raise RuntimeError(
            f"unexpected image base 0x{imagebase:X}; expected 0x{EXPECTED_IMAGEBASE:X}"
        )
    try:
        add(f"InputFile={idc.get_input_file_path()}")
    except Exception:
        add("InputFile=<unavailable>")
    add(
        f"VTABLE_ROWS={len(VTABLE_ROWS)} UNIQUE_VTABLES={len(addresses)} "
        f"CLASSES={len(classes)} SLOT_OFFSET=0x{SLOT_OFFSET:X}"
    )
    add(f"EXPECTED_UNIQUE_TARGETS={len(EXPECTED_FUNCTIONS)}")
    targets = build_target_inventory()
    add(f"LIVE_IDA_SLOT_ROWS_VALIDATED={len(VTABLE_ROWS)}")
    add(f"LIVE_IDA_UNIQUE_TARGETS_VALIDATED={len(targets)}")
    add("FUNCTION_BOUNDARY_CHECK=PASS")
    totals = collections.Counter()
    decompiler_state = collections.Counter()
    for index, item in enumerate(targets):
        if index % 4 == 0:
            add(f"PROGRESS_TARGET_INDEX={index}/{len(targets)}")
        inspect_one(item, totals, decompiler_state, index)

    add("")
    add("SUMMARY")
    add(f"VTABLE_ROWS={len(VTABLE_ROWS)}")
    add(f"UNIQUE_VTABLES={len(addresses)}")
    add(f"SOURCE_CLASSES={len(classes)}")
    add(f"LIVE_IDA_SLOT_ROWS_VALIDATED={len(VTABLE_ROWS)}")
    add(f"UNIQUE_FUNCTION_TARGETS={len(targets)}")
    add(f"FUNCTIONS_INSPECTED={totals['functions_inspected']}")
    add(f"FUNCTION_ITEMS_ERRORS={totals['func_items_errors']}")
    add(f"BODY_DECODE_COMPLETE={totals['body_complete']}")
    add(f"BODY_DECODE_FAILURES={totals['decode_failures']}")
    add(f"INCOMING_XREF_ERRORS={totals['incoming_xref_errors']}")
    add(f"OUTGOING_XREF_ERRORS={totals['outgoing_xref_errors']}")
    add(f"DECOMPILER_OK={decompiler_state['ok']}")
    add(f"DECOMPILER_TRUNCATED={decompiler_state['truncated']}")
    add(f"DECOMPILER_NO_PSEUDOCODE={decompiler_state['no_pseudocode']}")
    add(f"DECOMPILER_ERRORS={decompiler_state['errors']}")
    add(f"DECOMPILER_UNAVAILABLE={decompiler_state['unavailable']}")
    add("METHOD_ROLE_AT_SLOT_E8=UNKNOWN")
    add("GETFIELDSIZE_IDENTIFIED=NO")
    add("FPropertyLayoutValidated=NO")
    add("IDB_MODIFIED=NO")
    add("FUNCTION_RENAMES=0 COMMENTS_ADDED=0 BYTES_PATCHED=0 TYPE_INFO_CHANGED=NO STRUCTURES_CHANGED=NO")
    add("PROCESS_ATTACHED=NO LIVE_MEMORY_READ=NO GAME_MEMORY_WRITTEN=NO CORE_READ=NO SQLITE_READ=NO DEBUGGER_USED=NO")
    add("STAGE_2=OPEN STAGE_3_UFUNCTION=BLOCKED")
    complete = (
        totals["functions_inspected"] == 18
        and totals["func_items_errors"] == 0
        and totals["body_complete"] == 18
        and totals["incoming_xref_errors"] == 0
        and totals["outgoing_xref_errors"] == 0
        and decompiler_state["errors"] == 0
        and decompiler_state["unavailable"] == 0
    )
    add(
        "CP69_SLOT_E8_TARGET_BODY_RECON="
        + ("READ_ONLY_STATIC_COMPLETE" if complete else "READ_ONLY_STATIC_WITH_LIMITATIONS")
    )


def main():
    try:
        run()
    except Exception as exc:
        add("CP69_SLOT_E8_TARGET_BODY_RECON=FAILED")
        add(f"REASON={type(exc).__name__}:{exc}")
        add("TRACEBACK:")
        add(traceback.format_exc().rstrip())
        add("IDB_MODIFIED=NO PROCESS_ATTACHED=NO LIVE_MEMORY_READ=NO GAME_MEMORY_WRITTEN=NO CORE_READ=NO SQLITE_READ=NO")
        add("FPropertyLayoutValidated=NO STAGE_2=OPEN STAGE_3_UFUNCTION=BLOCKED")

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
