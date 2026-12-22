#!/usr/bin/env python3
import collections
import datetime
import hashlib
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
    import ida_lines
    HEXRAYS_AVAILABLE = True
except Exception:
    ida_hexrays = None
    ida_lines = None
    HEXRAYS_AVAILABLE = False

EXPECTED_IMAGEBASE = 0x100000000
SOURCE_REPORT = "archive/reports/probes/SilverPalace_FProperty_GetFieldSize_VTable_Tail_CP69_20261222_184307.txt"
SOURCE_REPORT_BLOB = "5ba5ea712e400559df1749d8cb10bc2e63b219c5"
EXPECTED_POINTER_ROWS = 1920
EXPECTED_UNIQUE_TARGETS = 660
EXPECTED_CLASSES = frozenset((
    "ArrayProperty", "BoolProperty", "ByteProperty", "ClassProperty", "DelegateProperty",
    "DoubleProperty", "EnumProperty", "FieldPathProperty", "FloatProperty", "Int16Property",
    "Int64Property", "Int8Property", "IntProperty", "InterfaceProperty", "LazyObjectProperty",
    "MapProperty", "MulticastInlineDelegateProperty", "MulticastSparseDelegateProperty",
    "NameProperty", "ObjectProperty", "OptionalProperty", "SetProperty", "SoftClassProperty",
    "SoftObjectProperty", "StrProperty", "StructProperty", "TextProperty", "UInt16Property",
    "UInt32Property", "UInt64Property", "WeakObjectProperty",
))
EXPECTED_OFFSETS = tuple(range(0x20, 0x1A0, 8))
MAX_INSTRUCTIONS = 512
MAX_PSEUDOCODE_CHARS = 10000
OUTPUT = Path(f"/tmp/SilverPalace_FProperty_GetFieldSize_Target_Bodies_CP69_{datetime.datetime.now():%Y%m%d_%H%M%S}.txt")

# Exact 40-row vtable address-point inventory from the prior committed CP69 IDA probe.
VTABLES = (
    ("ArrayProperty", 0x10B6337A8),
    ("BoolProperty", 0x10B637728),
    ("BoolProperty", 0x10B645E90),
    ("ByteProperty", 0x10B637938),
    ("ByteProperty", 0x10B644810),
    ("ClassProperty", 0x10B637BB8),
    ("DelegateProperty", 0x10B637DC0),
    ("DoubleProperty", 0x10B62C068),
    ("EnumProperty", 0x10B62EA28),
    ("EnumProperty", 0x10B647F68),
    ("FieldPathProperty", 0x10B62ED28),
    ("FloatProperty", 0x10B62BB48),
    ("FloatProperty", 0x10B645A10),
    ("Int16Property", 0x10B639170),
    ("Int64Property", 0x10B62B148),
    ("Int8Property", 0x10B638F30),
    ("IntProperty", 0x10B62A6E8),
    ("IntProperty", 0x10B644ED0),
    ("InterfaceProperty", 0x10B637F70),
    ("LazyObjectProperty", 0x10B638120),
    ("MapProperty", 0x10B638368),
    ("MulticastInlineDelegateProperty", 0x10B638738),
    ("MulticastSparseDelegateProperty", 0x10B638918),
    ("NameProperty", 0x10B638B00),
    ("NameProperty", 0x10B646E20),
    ("ObjectProperty", 0x10B6395F0),
    ("ObjectProperty", 0x10B646040),
    ("OptionalProperty", 0x10B6398B8),
    ("SetProperty", 0x10B63ABA8),
    ("SoftClassProperty", 0x10B63AD98),
    ("SoftObjectProperty", 0x10B63AFA0),
    ("StrProperty", 0x10B642D70),
    ("StructProperty", 0x10B63B1A8),
    ("StructProperty", 0x10B647690),
    ("TextProperty", 0x10B642FB0),
    ("TextProperty", 0x10B647DB8),
    ("UInt16Property", 0x10B6393B0),
    ("UInt32Property", 0x10B62ABE8),
    ("UInt64Property", 0x10B62B608),
    ("WeakObjectProperty", 0x10B63B458),
)

REPORT = [
    "SILVER PALACE FPROPERTY CP69 VTABLE COMMON-SPAN TARGET BODY RECONNAISSANCE",
    "Purpose: inspect the 660 unique function targets from the common +0x20..+0x198 span.",
    "Static IDA database only. Constant-return candidates are not assigned a method role.",
    f"SourceReport={SOURCE_REPORT}",
    f"SourceReportGitBlob={SOURCE_REPORT_BLOB}",
    f"ExpectedImageBase=0x{EXPECTED_IMAGEBASE:X}",
]


def add(value=""):
    REPORT.append(str(value))


def parse_immediate(operand):
    value = str(operand or "").strip().replace(" ", "")
    if not value.startswith("#"):
        return None
    try:
        return int(value[1:], 0)
    except Exception:
        return None


def validate_vtables(rows):
    if len(rows) != 40:
        raise RuntimeError(f"vtable inventory row count mismatch: {len(rows)}")
    classes, addresses = set(), set()
    for class_name, address in rows:
        if not class_name or address < EXPECTED_IMAGEBASE or address in addresses:
            raise RuntimeError("empty class, duplicate vtable, or address below image base")
        classes.add(class_name)
        addresses.add(address)
    if classes != EXPECTED_CLASSES or len(addresses) != 40:
        raise RuntimeError("vtable inventory class/address coverage mismatch")
    return classes, addresses


def self_test():
    classes, addresses = validate_vtables(VTABLES)
    if len(classes) != 31 or len(addresses) != 40 or len(EXPECTED_OFFSETS) != 48:
        raise RuntimeError("vtable inventory self-test failed")
    if parse_immediate("#0x30") != 0x30 or parse_immediate("#48") != 48 or parse_immediate("W0") is not None:
        raise RuntimeError("immediate parser self-test failed")
    add("CP69_TARGET_BODY_SELF_TESTS=PASS")
    add("CP69_TARGET_BODY_SELF_TEST_CASES=2")
    return classes, addresses


def segment_info(ea):
    try:
        start = int(idc.get_segm_start(ea))
        end = int(idc.get_segm_end(ea))
        name = idc.get_segm_name(ea) or "<unnamed>"
        bad = int(idc.BADADDR)
    except Exception:
        return None
    if start == bad or end == bad or end <= start or not (start <= ea < end):
        return None
    return start, end, name


def safe_disasm(ea):
    try:
        return idc.generate_disasm_line(ea, 0) or "<no-disassembly>"
    except Exception as exc:
        return f"<disassembly-error:{type(exc).__name__}:{exc}>"


def safe_operand(ea, index):
    try:
        return idc.print_operand(ea, index) or ""
    except Exception:
        return ""


def build_target_inventory():
    targets = {}
    rows_by_offset = collections.Counter()
    table_rows = 0
    invalid = 0
    for class_name, vtable in VTABLES:
        vseg = segment_info(vtable)
        if vseg is None or vseg[2] != "__const":
            add(f"VTABLE_INVALID class={class_name} ea=0x{vtable:X} segment={vseg!r}")
            invalid += len(EXPECTED_OFFSETS)
            continue
        for offset in EXPECTED_OFFSETS:
            storage = vtable + offset
            if storage + 8 > vseg[1] or not all(ida_bytes.is_loaded(storage + i) for i in range(8)):
                add(f"POINTER_ROW_INVALID class={class_name} storage=0x{storage:X} reason=UNREADABLE_OR_OUT_OF_SEGMENT")
                invalid += 1
                continue
            raw = ida_bytes.get_bytes(storage, 8)
            if raw is None or len(raw) != 8:
                add(f"POINTER_ROW_INVALID class={class_name} storage=0x{storage:X} reason=GET_BYTES_FAILED")
                invalid += 1
                continue
            target = int.from_bytes(bytes(raw), "little", signed=False)
            tseg = segment_info(target) if target else None
            try:
                fn = ida_funcs.get_func(target) if target else None
            except Exception:
                fn = None
            if not target or tseg is None or tseg[2] != "__text" or fn is None:
                add(f"POINTER_ROW_INVALID class={class_name} offset=0x{offset:X} raw=0x{target:016X} target_segment={tseg!r} has_function={int(fn is not None)}")
                invalid += 1
                continue
            start, end = int(fn.start_ea), int(fn.end_ea)
            if not (start <= target < end) or end <= start:
                add(f"POINTER_ROW_INVALID class={class_name} offset=0x{offset:X} target=0x{target:X} function_range=0x{start:X}-0x{end:X}")
                invalid += 1
                continue
            try:
                name = idc.get_func_name(start) or "<unnamed>"
            except Exception:
                name = "<name-error>"
            if target not in targets:
                targets[target] = {
                    "target": target, "start": start, "end": end, "name": name,
                    "offsets": set(), "classes": set(), "rows": 0,
                }
            item = targets[target]
            if (item["start"], item["end"]) != (start, end):
                add(f"FUNCTION_RANGE_CONFLICT target=0x{target:X}")
                invalid += 1
                continue
            item["offsets"].add(offset)
            item["classes"].add(class_name)
            item["rows"] += 1
            rows_by_offset[offset] += 1
            table_rows += 1
    if invalid:
        raise RuntimeError(f"pointer inventory contains {invalid} invalid rows; refusing body scan")
    if table_rows != EXPECTED_POINTER_ROWS:
        raise RuntimeError(f"pointer row count mismatch: {table_rows}")
    if len(targets) != EXPECTED_UNIQUE_TARGETS:
        raise RuntimeError(f"unique target count mismatch: {len(targets)}")
    if any(rows_by_offset[x] != 40 for x in EXPECTED_OFFSETS):
        raise RuntimeError("per-offset population mismatch")
    covered_classes = set().union(*(x["classes"] for x in targets.values()))
    if covered_classes != EXPECTED_CLASSES:
        raise RuntimeError("target source-class coverage mismatch")
    return sorted(targets.values(), key=lambda x: x["target"]), table_rows


def inspect_one(item, totals, decompiler_state, index):
    target = item["target"]
    start, end = item["start"], item["end"]
    try:
        eas = sorted(set(int(ea) for ea in idautils.FuncItems(start) if start <= int(ea) < end))
    except Exception as exc:
        add(f"TARGET ea=0x{target:X} FUNC_ITEMS_ERROR={type(exc).__name__}:{exc}")
        totals["func_items_errors"] += 1
        return
    instructions = []
    immediate_writes = []
    mnem_counts = collections.Counter()
    calls = loads = stores = branches = ret_count = decode_failures = 0
    for ea in eas[:MAX_INSTRUCTIONS]:
        insn = ida_ua.insn_t()
        size = int(ida_ua.decode_insn(insn, ea))
        if size <= 0:
            decode_failures += 1
            continue
        mnemonic = (idc.print_insn_mnem(ea) or "").upper()
        op0 = safe_operand(ea, 0)
        op1 = safe_operand(ea, 1)
        disasm = safe_disasm(ea)
        instructions.append((ea, size, mnemonic, op0, op1, disasm))
        mnem_counts[mnemonic] += 1
        if mnemonic in ("RET", "RETAA", "RETAB"):
            ret_count += 1
        if mnemonic in ("BL", "BLR", "BLRAA", "BLRAB"):
            calls += 1
        if mnemonic.startswith(("LDR", "LDUR", "LDNP", "LDP", "LDAR")):
            loads += 1
        if mnemonic.startswith(("STR", "STUR", "STNP", "STP", "STLR")):
            stores += 1
        if mnemonic.startswith(("B.", "CBZ", "CBNZ", "TBZ", "TBNZ")) or mnemonic in ("B", "BR"):
            branches += 1
        dest = op0.strip().upper()
        imm = parse_immediate(op1)
        if dest in ("W0", "X0") and imm is not None and mnemonic in ("MOV", "MOVZ", "MOVN", "ORR"):
            immediate_writes.append((ea, dest, op1, imm, mnemonic))
    if len(eas) > MAX_INSTRUCTIONS:
        add(f"FUNCTION_TRUNCATED target=0x{target:X} instructions={len(eas)} cap={MAX_INSTRUCTIONS}")
    body_bytes = end - start
    pure_immediate = (
        ret_count >= 1 and len(immediate_writes) == 1 and calls == 0 and loads == 0
        and stores == 0 and branches == 0
        and all(x[2] in ("MOV", "MOVZ", "MOVN", "NOP", "RET", "RETAA", "RETAB") for x in instructions)
    )
    immediate_write_candidate = bool(immediate_writes and ret_count and calls == 0)
    detail = body_bytes <= 0x20 or immediate_write_candidate or item["rows"] >= 20
    add("")
    add(
        f"TARGET_INDEX={index+1}/{EXPECTED_UNIQUE_TARGETS} ea=0x{target:X} function=0x{start:X}-0x{end:X}:{item['name']} "
        f"body_bytes=0x{body_bytes:X} occurrences={item['rows']} "
        f"offsets={','.join('0x%X' % x for x in sorted(item['offsets']))} "
        f"classes={','.join(sorted(item['classes']))}"
    )
    add(
        f"  FUNCTION_STATUS=OK instructions={len(instructions)} returns={ret_count} calls={calls} loads={loads} "
        f"stores={stores} branches={branches} decode_failures={decode_failures} mnemonics={dict(mnem_counts)}"
    )
    if immediate_writes:
        text_values = ",".join(f"0x{ea:X}:{reg}={operand}({value})/{mnem}" for ea, reg, operand, value, mnem in immediate_writes)
        add(f"  SCALAR_IMMEDIATE_WRITES={text_values}")
    if pure_immediate:
        add("  BODY_PATTERN=PURE_IMMEDIATE_SCALAR_RETURN_CANDIDATE")
        totals["pure_immediate_candidates"] += 1
    elif immediate_write_candidate:
        add("  BODY_PATTERN=IMMEDIATE_SCALAR_WRITE_WITH_RETURN_CANDIDATE")
        totals["immediate_write_candidates"] += 1
    else:
        add("  BODY_PATTERN=NO_SIMPLE_IMMEDIATE_RETURN_PATTERN")
    if body_bytes <= 0x20:
        totals["short_functions"] += 1
    if item["rows"] >= 20:
        totals["high_support_functions"] += 1
    if detail:
        for ins_index, (ea, size, mnemonic, op0, op1, disasm) in enumerate(instructions):
            add(f"  INS[{ins_index:03d}] ea=0x{ea:X} size={size} mnem={mnemonic} text={disasm}")
    should_decompile = pure_immediate or immediate_write_candidate or (item["rows"] >= 20 and body_bytes <= 0x80)
    if should_decompile and HEXRAYS_AVAILABLE:
        try:
            cfunc = ida_hexrays.decompile(start)
            if cfunc is None:
                add("  DECOMPILER_STATUS=NO_PSEUDOCODE")
                decompiler_state["no_pseudocode"] += 1
            else:
                pseudo = []
                for line in cfunc.get_pseudocode():
                    value = str(line.line)
                    if ida_lines is not None:
                        value = ida_lines.tag_remove(value)
                    pseudo.append(value)
                text = "\n".join(pseudo)
                add("  DECOMPILER_STATUS=OK")
                for value in text[:MAX_PSEUDOCODE_CHARS].splitlines():
                    add("  C: " + value)
                if len(text) > MAX_PSEUDOCODE_CHARS:
                    add(f"  PSEUDOCODE_TRUNCATED={MAX_PSEUDOCODE_CHARS}/{len(text)}")
                decompiler_state["ok"] += 1
        except Exception as exc:
            add(f"  DECOMPILER_STATUS=ERROR:{type(exc).__name__}:{exc}")
            decompiler_state["errors"] += 1
    elif should_decompile:
        add("  DECOMPILER_STATUS=UNAVAILABLE")
    totals["functions_inspected"] += 1


def run():
    classes, addresses = self_test()
    imagebase = int(ida_nalt.get_imagebase())
    add(f"ActualImageBase=0x{imagebase:X}")
    if imagebase != EXPECTED_IMAGEBASE:
        raise RuntimeError("unexpected IDA image base; refusing target reads")
    try:
        add(f"InputFile={idc.get_input_file_path()}")
    except Exception:
        add("InputFile=<unavailable>")
    add(f"VTABLES={len(VTABLES)} UNIQUE_VTABLES={len(addresses)} CLASSES={len(classes)}")
    targets, rows = build_target_inventory()
    add(f"COMMON_SPAN_POINTER_ROWS={rows}")
    add(f"COMMON_SPAN_OFFSETS={len(EXPECTED_OFFSETS)} RANGE=0x20-0x198")
    add(f"UNIQUE_FUNCTION_TARGETS={len(targets)}")
    totals = collections.Counter()
    decompiler_state = collections.Counter()
    for index, item in enumerate(targets):
        if index % 50 == 0:
            add(f"PROGRESS_TARGET_INDEX={index}/{len(targets)}")
        inspect_one(item, totals, decompiler_state, index)
    add("")
    add("SUMMARY")
    add(f"VTABLES={len(VTABLES)} COMMON_SPAN_POINTER_ROWS={rows}")
    add(f"UNIQUE_FUNCTION_TARGETS={len(targets)}")
    add(f"FUNCTIONS_INSPECTED={totals['functions_inspected']}")
    add(f"FUNC_ITEMS_ERRORS={totals['func_items_errors']}")
    add(f"SHORT_FUNCTIONS_LE_0x20={totals['short_functions']}")
    add(f"HIGH_SUPPORT_FUNCTIONS_GE_20_ROWS={totals['high_support_functions']}")
    add(f"PURE_IMMEDIATE_SCALAR_RETURN_CANDIDATES={totals['pure_immediate_candidates']}")
    add(f"IMMEDIATE_SCALAR_WRITE_WITH_RETURN_CANDIDATES={totals['immediate_write_candidates']}")
    add(f"DECOMPILER_OK={decompiler_state['ok']}")
    add(f"DECOMPILER_NO_PSEUDOCODE={decompiler_state['no_pseudocode']}")
    add(f"DECOMPILER_ERRORS={decompiler_state['errors']}")
    add("CONSTANT_RETURN_METHOD_ROLE=UNRESOLVED")
    add("GETFIELDSIZE_IDENTIFIED=NO")
    add("IDB_MODIFIED=NO")
    add("FUNCTION_RENAMES=0 COMMENTS_ADDED=0 BYTES_PATCHED=0 TYPE_INFO_CHANGED=NO")
    add("PROCESS_ATTACHED=NO LIVE_MEMORY_READ=NO GAME_MEMORY_WRITTEN=NO CORE_READ=NO SQLITE_READ=NO")
    add("FPropertyLayoutValidated=NO")
    add("CP69_TARGET_BODY_RECON=READ_ONLY_STATIC_COMPLETE")


def main():
    try:
        run()
    except Exception as exc:
        add("CP69_TARGET_BODY_RECON=FAILED")
        add(f"REASON={type(exc).__name__}:{exc}")
        add("TRACEBACK:")
        add(traceback.format_exc().rstrip())
        add("IDB_MODIFIED=NO PROCESS_ATTACHED=NO LIVE_MEMORY_READ=NO GAME_MEMORY_WRITTEN=NO CORE_READ=NO SQLITE_READ=NO FPropertyLayoutValidated=NO")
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
        result = subprocess.run(["/usr/bin/pbcopy"], input=final_text, text=True, capture_output=True, check=False)
        print(f"CLIPBOARD_STATUS=EXIT_{result.returncode}")
    except Exception as exc:
        print(f"CLIPBOARD_STATUS=ERROR_{type(exc).__name__}:{exc}")


if __name__ == "__main__":
    main()
