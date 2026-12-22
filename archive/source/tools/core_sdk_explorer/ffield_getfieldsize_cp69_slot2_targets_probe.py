#!/usr/bin/env python3
import collections
import datetime
import hashlib
import subprocess
import traceback
from pathlib import Path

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
INVENTORY_TAG = "20261222_171315_19005"
OUTPUT = Path(f"/tmp/SilverPalace_FProperty_GetFieldSize_Slot2_Targets_CP69_{datetime.datetime.now():%Y%m%d_%H%M%S}.txt")

# Targets are transcribed from the user's successful CP69 IDA vtable report.
# Slot 2 candidate targets and the exact vtable classes that referenced each.
SLOT2_TARGETS = (
    (0x101378AE8, ("DoubleProperty", "FloatProperty", "Int16Property", "Int64Property", "IntProperty", "Int8Property", "NameProperty", "StrProperty", "TextProperty", "UInt16Property", "UInt32Property", "UInt64Property")),
    (0x1013826C4, ("LazyObjectProperty", "ObjectProperty", "SoftObjectProperty", "WeakObjectProperty")),
    (0x1012D7470, ("EnumProperty",)),
    (0x10139F268, ("BoolProperty",)),
    (0x1013A0EA8, ("ByteProperty",)),
    (0x1013B3010, ("MulticastInlineDelegateProperty", "MulticastSparseDelegateProperty")),
    (0x1013C9298, ("StructProperty",)),
    (0x1012DC9DC, ("FieldPathProperty",)),
    (0x10137E40C, ("ArrayProperty",)),
    (0x1013A31F4, ("ClassProperty",)),
    (0x1013A506C, ("DelegateProperty",)),
    (0x1013A6954, ("InterfaceProperty",)),
    (0x1013ADEB4, ("MapProperty",)),
    (0x1013B86EC, ("OptionalProperty",)),
    (0x1013C3E7C, ("SetProperty",)),
    (0x1013C6D38, ("SoftClassProperty",)),
)
COMMON_SLOT3_TARGET = 0x1012DA0D8
EXPECTED_CLASSES = frozenset((
    "ArrayProperty", "BoolProperty", "ByteProperty", "ClassProperty", "DelegateProperty",
    "DoubleProperty", "EnumProperty", "FieldPathProperty", "FloatProperty", "Int16Property",
    "Int64Property", "Int8Property", "IntProperty", "InterfaceProperty", "LazyObjectProperty",
    "MapProperty", "MulticastInlineDelegateProperty", "MulticastSparseDelegateProperty",
    "NameProperty", "ObjectProperty", "OptionalProperty", "SetProperty", "SoftClassProperty",
    "SoftObjectProperty", "StrProperty", "StructProperty", "TextProperty", "UInt16Property",
    "UInt32Property", "UInt64Property", "WeakObjectProperty",
))
MAX_DISASSEMBLY_INSNS = 512
MAX_PSEUDOCODE_CHARS = 14000
REPORT = [
    "SILVER PALACE FPROPERTY CP69 SLOT-2 / SLOT-3 TARGET BODY INSPECTION",
    "Purpose: inspect complete static function bodies for distinct slot-2 targets and the shared slot-3 target.",
    "This is a candidate inspection only. It does not name a virtual method from its slot number.",
    "Static IDA database only; no core/live process/debugger access and no IDB mutation.",
    f"SOURCE_VTABLE_INVENTORY_TAG={INVENTORY_TAG}",
    f"ExpectedImageBase=0x{EXPECTED_IMAGEBASE:X}",
]


def add(value=""):
    REPORT.append(str(value))


def validate_targets(rows):
    if len(rows) != 16:
        raise RuntimeError(f"slot-2 unique target count mismatch: {len(rows)}")
    targets, classes = set(), set()
    for ea, source_classes in rows:
        if ea in targets or ea < EXPECTED_IMAGEBASE or not source_classes:
            raise RuntimeError("duplicate/invalid slot-2 target row")
        targets.add(ea)
        classes.update(source_classes)
    if classes != EXPECTED_CLASSES:
        missing = sorted(EXPECTED_CLASSES - classes)
        extra = sorted(classes - EXPECTED_CLASSES)
        raise RuntimeError(f"source class coverage mismatch: missing={missing}, extra={extra}")
    if COMMON_SLOT3_TARGET < EXPECTED_IMAGEBASE:
        raise RuntimeError("invalid common slot-3 target")
    return targets, classes


def self_test():
    targets, classes = validate_targets(SLOT2_TARGETS)
    if len(targets) != 16 or len(classes) != 31:
        raise RuntimeError("target matrix self-test failed")
    bad = list(SLOT2_TARGETS)
    bad[1] = bad[0]
    try:
        validate_targets(tuple(bad))
        raise RuntimeError("duplicate target unexpectedly accepted")
    except RuntimeError as exc:
        if "duplicate/invalid" not in str(exc):
            raise
    bad = list(SLOT2_TARGETS)
    bad[0] = (EXPECTED_IMAGEBASE - 4, bad[0][1])
    try:
        validate_targets(tuple(bad))
        raise RuntimeError("below-image target unexpectedly accepted")
    except RuntimeError as exc:
        if "duplicate/invalid" not in str(exc):
            raise
    bad = list(SLOT2_TARGETS)
    bad[0] = (bad[0][0], tuple(name for name in bad[0][1] if name != "Int8Property"))
    try:
        validate_targets(tuple(bad))
        raise RuntimeError("missing source class unexpectedly accepted")
    except RuntimeError as exc:
        if "source class coverage mismatch" not in str(exc):
            raise
    add("CP69_SLOT_TARGET_SELF_TESTS=PASS")
    add("CP69_SLOT_TARGET_SELF_TEST_CASES=4")


def safe_name(ea):
    try:
        return idc.get_name(ea) or "<unnamed>"
    except Exception:
        return "<name-error>"


def safe_disasm(ea):
    try:
        return idc.generate_disasm_line(ea, 0) or "<no-disassembly>"
    except Exception as exc:
        return f"<disassembly-error:{type(exc).__name__}:{exc}>"


def seg_info(ea):
    try:
        start = int(idc.get_segm_start(ea))
        end = int(idc.get_segm_end(ea))
        name = idc.get_segm_name(ea) or "<unnamed>"
        if start == int(idc.BADADDR) or end == int(idc.BADADDR) or not (start <= ea < end):
            return None
        return start, end, name
    except Exception:
        return None


def get_function(ea):
    try:
        fn = ida_funcs.get_func(ea)
    except Exception:
        fn = None
    if fn is None:
        return None
    start, end = int(fn.start_ea), int(fn.end_ea)
    try:
        name = idc.get_func_name(start) or safe_name(start)
    except Exception:
        name = safe_name(start)
    return start, end, name


def emit_xrefs(ea):
    try:
        refs = list(idautils.XrefsTo(ea, 0))
    except Exception as exc:
        add(f"  XREFS=ERROR:{type(exc).__name__}:{exc}")
        return
    add(f"  XREF_COUNT={len(refs)}")
    for ref in refs[:80]:
        frm = int(ref.frm)
        add(f"  XREF from=0x{frm:X} type={int(ref.type)} name={safe_name(frm)} disasm={safe_disasm(frm)}")
    if len(refs) > 80:
        add(f"  XREFS_TRUNCATED=80/{len(refs)}")


def emit_pseudocode(ea):
    if not HEXRAYS_AVAILABLE:
        add("  DECOMPILER_STATUS=UNAVAILABLE")
        return
    try:
        cfunc = ida_hexrays.decompile(ea)
        if cfunc is None:
            add("  DECOMPILER_STATUS=NO_PSEUDOCODE")
            return
        lines = []
        for item in cfunc.get_pseudocode():
            line = str(item.line)
            if ida_lines is not None:
                line = ida_lines.tag_remove(line)
            lines.append(line)
        text = "\n".join(lines)
        add("  DECOMPILER_STATUS=OK")
        if len(text) > MAX_PSEUDOCODE_CHARS:
            add(text[:MAX_PSEUDOCODE_CHARS])
            add(f"  PSEUDOCODE_TRUNCATED={MAX_PSEUDOCODE_CHARS}/{len(text)}")
        else:
            for line in lines:
                add("  C: " + line)
    except Exception as exc:
        add(f"  DECOMPILER_STATUS=ERROR:{type(exc).__name__}:{exc}")


def emit_disassembly(fn):
    start, end, name = fn
    add(f"  FUNCTION start=0x{start:X} end=0x{end:X} bytes=0x{end-start:X} name={name}")
    try:
        eas = sorted(set(int(ea) for ea in idautils.FuncItems(start) if start <= int(ea) < end))
    except Exception as exc:
        add(f"  FUNC_ITEMS_STATUS=ERROR:{type(exc).__name__}:{exc}")
        eas = []
    add(f"  FUNCTION_ITEMS={len(eas)}")
    return_counts = collections.Counter()
    for index, ea in enumerate(eas[:MAX_DISASSEMBLY_INSNS]):
        insn = ida_ua.insn_t()
        size = int(ida_ua.decode_insn(insn, ea))
        mnemonic = (idc.print_insn_mnem(ea) or "").upper()
        if mnemonic in ("RET", "RETAA", "RETAB"):
            return_counts[mnemonic] += 1
        add(f"  INS[{index:03d}] ea=0x{ea:X} size={size} mnem={mnemonic} text={safe_disasm(ea)}")
    if len(eas) > MAX_DISASSEMBLY_INSNS:
        add(f"  DISASSEMBLY_TRUNCATED={MAX_DISASSEMBLY_INSNS}/{len(eas)}")
    add(f"  RETURN_INSTRUCTION_COUNTS={dict(return_counts)}")


def inspect_target(ea, role, sources):
    add("")
    add(f"TARGET role={role} ea=0x{ea:X} sources={','.join(sources)}")
    seg = seg_info(ea)
    add(f"  TARGET_SEGMENT={seg!r}")
    if seg is None:
        add("  TARGET_STATUS=NOT_IN_DEFINED_SEGMENT")
        return
    fn = get_function(ea)
    add(f"  TARGET_NAME={safe_name(ea)}")
    if fn is None:
        add("  TARGET_STATUS=NO_FUNCTION_DEFINED")
        emit_xrefs(ea)
        return
    emit_disassembly(fn)
    emit_pseudocode(fn[0])
    emit_xrefs(ea)


def run():
    self_test()
    imagebase = int(ida_nalt.get_imagebase())
    add(f"ActualImageBase=0x{imagebase:X}")
    if imagebase != EXPECTED_IMAGEBASE:
        raise RuntimeError("unexpected IDA image base; refusing address reads")
    targets, classes = validate_targets(SLOT2_TARGETS)
    add(f"SLOT2_UNIQUE_TARGETS={len(targets)}")
    add(f"SOURCE_CLASS_COVERAGE={len(classes)}")
    add(f"SLOT3_SHARED_TARGET=0x{COMMON_SLOT3_TARGET:X}")
    try:
        add(f"InputFile={idc.get_input_file_path()}")
    except Exception:
        add("InputFile=<unavailable>")
    for ea, source_classes in SLOT2_TARGETS:
        inspect_target(ea, "SLOT2_CANDIDATE", source_classes)
    inspect_target(COMMON_SLOT3_TARGET, "SHARED_SLOT3_CANDIDATE", ("ALL_40_VTABLES",))
    add("")
    add("SUMMARY")
    add(f"TARGETS_INSPECTED={len(targets)+1}")
    add("SLOT2_ROLE=UNRESOLVED")
    add("SLOT3_ROLE=UNRESOLVED")
    add("IDB_MODIFIED=NO")
    add("FUNCTION_RENAMES=0 COMMENTS_ADDED=0 BYTES_PATCHED=0 TYPE_INFO_CHANGED=NO")
    add("PROCESS_ATTACHED=NO LIVE_MEMORY_READ=NO GAME_MEMORY_WRITTEN=NO")
    add("FPropertyLayoutValidated=NO")
    add("CP69_SLOT_TARGET_INSPECTION=READ_ONLY_STATIC_COMPLETE")


def main():
    try:
        run()
    except Exception as exc:
        add("CP69_SLOT_TARGET_INSPECTION=FAILED")
        add(f"REASON={type(exc).__name__}:{exc}")
        add("TRACEBACK:")
        add(traceback.format_exc().rstrip())
        add("IDB_MODIFIED=NO PROCESS_ATTACHED=NO LIVE_MEMORY_READ=NO GAME_MEMORY_WRITTEN=NO FPropertyLayoutValidated=NO")
    report_text = "\n".join(REPORT) + "\n"
    try:
        with OUTPUT.open("x", encoding="utf-8") as handle:
            handle.write(report_text)
        add(f"REPORT_PATH={OUTPUT}")
        add(f"REPORT_BYTES={OUTPUT.stat().st_size}")
        add(f"REPORT_SHA256={hashlib.sha256(report_text.encode('utf-8')).hexdigest()}")
        report_text = "\n".join(REPORT) + "\n"
    except Exception as exc:
        report_text += f"\nREPORT_WRITE_ERROR={type(exc).__name__}:{exc}\n"
    print(report_text, end="")
    try:
        result = subprocess.run(["/usr/bin/pbcopy"], input=report_text, text=True, capture_output=True, check=False)
        print(f"CLIPBOARD_STATUS=EXIT_{result.returncode}")
    except Exception as exc:
        print(f"CLIPBOARD_STATUS=ERROR_{type(exc).__name__}:{exc}")


if __name__ == "__main__":
    main()
