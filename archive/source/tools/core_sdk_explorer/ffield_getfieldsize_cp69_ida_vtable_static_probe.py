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
import idc

EXPECTED_IMAGEBASE = 0x100000000
RUNTIME_SLIDE = 0x4D0000
CP69_INVENTORY_TAG = "20261222_171315_19005"
OUTPUT = Path(f"/tmp/SilverPalace_FProperty_GetFieldSize_IDA_VTable_CP69_{datetime.datetime.now():%Y%m%d_%H%M%S}.txt")

# (FField class, preferred-image vtable EA, descriptor EA, CP37 rows, CP38 rows)
VTABLES = (
    ("ArrayProperty", 0x10B6337A8, 0x10D21B750, 7033, 0),
    ("BoolProperty", 0x10B637728, 0x10D21BB10, 20445, 96),
    ("BoolProperty", 0x10B645E90, 0x10D21BB10, 131, 0),
    ("ByteProperty", 0x10B637938, 0x10D21BB50, 1994, 139),
    ("ByteProperty", 0x10B644810, 0x10D21BB50, 74, 0),
    ("ClassProperty", 0x10B637BB8, 0x10D21BB90, 746, 89),
    ("DelegateProperty", 0x10B637DC0, 0x10D21BBD0, 244, 3),
    ("DoubleProperty", 0x10B62C068, 0x10D21C010, 3472, 40),
    ("EnumProperty", 0x10B62EA28, 0x10D21A640, 4829, 405),
    ("EnumProperty", 0x10B647F68, 0x10D21A640, 29, 0),
    ("FieldPathProperty", 0x10B62ED28, 0x10D21A6C0, 12, 1),
    ("FloatProperty", 0x10B62BB48, 0x10D21BFD0, 17099, 407),
    ("FloatProperty", 0x10B645A10, 0x10D21BFD0, 88, 0),
    ("Int16Property", 0x10B639170, 0x10D21BE50, 40, 0),
    ("Int64Property", 0x10B62B148, 0x10D21BED0, 846, 107),
    ("Int8Property", 0x10B638F30, 0x10D21BE10, 56, 5),
    ("IntProperty", 0x10B62A6E8, 0x10D21BE90, 12524, 1494),
    ("IntProperty", 0x10B644ED0, 0x10D21BE90, 28, 0),
    ("InterfaceProperty", 0x10B637F70, 0x10D21BC10, 124, 6),
    ("LazyObjectProperty", 0x10B638120, 0x10D21BC50, 6, 0),
    ("MapProperty", 0x10B638368, 0x10D21BC90, 1690, 0),
    ("MulticastInlineDelegateProperty", 0x10B638738, 0x10D21BD10, 857, 0),
    ("MulticastSparseDelegateProperty", 0x10B638918, 0x10D21BD50, 40, 0),
    ("NameProperty", 0x10B638B00, 0x10D21BD90, 3977, 677),
    ("NameProperty", 0x10B646E20, 0x10D21BD90, 1, 0),
    ("ObjectProperty", 0x10B6395F0, 0x10D21C090, 18596, 1710),
    ("ObjectProperty", 0x10B646040, 0x10D21C090, 5, 0),
    ("OptionalProperty", 0x10B6398B8, 0x10D21C0D0, 35, 0),
    ("SetProperty", 0x10B63ABA8, 0x10D21C110, 336, 0),
    ("SoftClassProperty", 0x10B63AD98, 0x10D21C150, 49, 7),
    ("SoftObjectProperty", 0x10B63AFA0, 0x10D21C190, 433, 92),
    ("StrProperty", 0x10B642D70, 0x10D21CDF0, 3830, 635),
    ("StructProperty", 0x10B63B1A8, 0x10D21C1D0, 30298, 4667),
    ("StructProperty", 0x10B647690, 0x10D21C1D0, 142, 0),
    ("TextProperty", 0x10B642FB0, 0x10D21CE30, 390, 9),
    ("TextProperty", 0x10B647DB8, 0x10D21CE30, 17, 0),
    ("UInt16Property", 0x10B6393B0, 0x10D21BF10, 132, 4),
    ("UInt32Property", 0x10B62ABE8, 0x10D21BF50, 692, 91),
    ("UInt64Property", 0x10B62B608, 0x10D21BF90, 141, 15),
    ("WeakObjectProperty", 0x10B63B458, 0x10D21C210, 793, 85),
)

REPORT = [
    "SILVER PALACE FPROPERTY GETFIELDSIZE VTABLE STATIC IDA PROBE — CP69",
    "Purpose: read four entries from every real CP69 vtable candidate and inspect slots 0/1 without assigning semantic roles.",
    "Static IDA database only. No core/live process/debugger access and no IDB mutation.",
    f"CP69_SOURCE_INVENTORY_TAG={CP69_INVENTORY_TAG}",
    f"ExpectedImageBase=0x{EXPECTED_IMAGEBASE:X}",
    f"RuntimeSlide=0x{RUNTIME_SLIDE:X}",
]


def add(value=""):
    REPORT.append(str(value))


def segment(ea):
    start = int(idc.get_segm_start(ea))
    end = int(idc.get_segm_end(ea))
    name = idc.get_segm_name(ea) or "<unnamed>"
    if start == int(idc.BADADDR) or end == int(idc.BADADDR) or end <= start:
        return None
    return start, end, name


def safe_disasm(ea):
    try:
        return idc.generate_disasm_line(ea, 0) or "<no-disassembly>"
    except Exception as exc:
        return f"<disassembly-error:{type(exc).__name__}:{exc}>"


def validate_inventory(rows):
    if len(rows) != 40:
        raise RuntimeError(f"inventory row count mismatch: {len(rows)}")
    classes, vtables, descriptors = set(), set(), {}
    cp37_total = cp38_total = 0
    for cls, vtable, descriptor, cp37, cp38 in rows:
        if not cls or vtable in vtables:
            raise RuntimeError("empty class or duplicate vtable")
        if vtable < EXPECTED_IMAGEBASE or descriptor < EXPECTED_IMAGEBASE:
            raise RuntimeError("candidate address below expected image base")
        vtables.add(vtable)
        if cls in descriptors and descriptors[cls] != descriptor:
            raise RuntimeError(f"descriptor mismatch for {cls}")
        descriptors[cls] = descriptor
        if cp37 < 0 or cp38 < 0:
            raise RuntimeError("negative population")
        classes.add(cls)
        cp37_total += cp37
        cp38_total += cp38
    if len(set(descriptors.values())) != 31:
        raise RuntimeError("descriptor identity count mismatch")
    if (len(classes), len(vtables), len(descriptors), cp37_total, cp38_total) != (31, 40, 31, 132274, 10784):
        raise RuntimeError("class/vtable/descriptor/population totals mismatch")
    return classes, vtables, descriptors


def self_test():
    classes, vtables, descriptors = validate_inventory(VTABLES)
    if len(classes) != 31 or len(vtables) != 40 or len(descriptors) != 31:
        raise RuntimeError("inventory self-test failed")
    row = VTABLES[0]
    if sum(1 for item in VTABLES if item[4] > 0) != 23:
        raise RuntimeError("CP38 shared-population group count self-test failed")
    bad = list(VTABLES)
    bad[1] = (bad[1][0], *bad[0][1:])
    try:
        validate_inventory(tuple(bad))
        raise RuntimeError("duplicate vtable accepted")
    except RuntimeError as exc:
        if "duplicate vtable" not in str(exc):
            raise
    bad = list(VTABLES)
    bad[0] = (row[0], row[1], row[2], row[3], -1)
    try:
        validate_inventory(tuple(bad))
        raise RuntimeError("negative population accepted")
    except RuntimeError as exc:
        if "negative population" not in str(exc):
            raise
    bad = list(VTABLES)
    bad[0] = (row[0], EXPECTED_IMAGEBASE - 8, row[2], row[3], row[4])
    try:
        validate_inventory(tuple(bad))
        raise RuntimeError("invalid image address accepted")
    except RuntimeError as exc:
        if "below expected image base" not in str(exc):
            raise
    add("CP69_IDA_STATIC_PROBE_SELF_TESTS=PASS")
    add("CP69_IDA_STATIC_PROBE_SELF_TEST_CASES=5")
    return classes, vtables, descriptors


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


def code_window(target, slot, fn):
    count = 8 if slot in (0, 1) else 3
    seg = segment(target)
    if seg is None:
        add("  CODE_WINDOW=NO_SEGMENT")
        return
    cursor, decoded = target, 0
    for index in range(count):
        if cursor >= seg[1] or (fn and cursor >= fn[1]) or not ida_bytes.is_loaded(cursor):
            break
        insn = ida_ua.insn_t()
        size = int(ida_ua.decode_insn(insn, cursor))
        if size <= 0:
            add(f"  INSN_UNDECODED=0x{cursor:X}")
            break
        mnemonic = (idc.print_insn_mnem(cursor) or "").upper()
        add(f"  INSN[{index}] ea=0x{cursor:X} size={size} mnemonic={mnemonic} text={safe_disasm(cursor)}")
        decoded += 1
        cursor += size
        if mnemonic.startswith("RET") or mnemonic in ("B", "BR", "BRAA", "BRAB", "BRK"):
            break
    add(f"  CODE_WINDOW_DECODED={decoded}/{count}")


def run():
    classes, vtables, descriptors = self_test()
    imagebase = int(ida_nalt.get_imagebase())
    add(f"ActualImageBase=0x{imagebase:X}")
    if imagebase != EXPECTED_IMAGEBASE:
        raise RuntimeError("unexpected IDA image base; refusing address reads")
    try:
        add(f"InputFile={idc.get_input_file_path()}")
    except Exception:
        add("InputFile=<unavailable>")
    add(f"INVENTORY_ROWS={len(VTABLES)} UNIQUE_VTABLES={len(vtables)} UNIQUE_DESCRIPTORS={len(descriptors)} CLASSES={len(classes)}")
    slot_targets = [collections.defaultdict(list) for _ in range(4)]
    totals = collections.Counter()
    for cls, vtable_ea, descriptor_ea, cp37, cp38 in VTABLES:
        add("")
        add(f"VTABLE class={cls} ida_ea=0x{vtable_ea:X} runtime=0x{vtable_ea + RUNTIME_SLIDE:X} descriptor_ea=0x{descriptor_ea:X} cp37={cp37} cp38={cp38}")
        vseg, dseg = segment(vtable_ea), segment(descriptor_ea)
        if vseg is None:
            add("  VTABLE_STATUS=NO_SEGMENT")
            totals["vtable_no_segment"] += 1
            continue
        add(f"  VTABLE_SEGMENT={vseg[2]} range=0x{vseg[0]:X}-0x{vseg[1]:X}")
        if vtable_ea + 0x20 > vseg[1] or any(not ida_bytes.is_loaded(vtable_ea + off) for off in range(0, 0x20, 8)):
            add("  VTABLE_STATUS=BYTES_UNAVAILABLE_OR_OUT_OF_SEGMENT")
            totals["vtable_unreadable"] += 1
            continue
        raw = ida_bytes.get_bytes(vtable_ea, 0x20)
        if raw is None or len(raw) != 0x20:
            add("  VTABLE_STATUS=BYTES_UNAVAILABLE_OR_OUT_OF_SEGMENT")
            totals["vtable_unreadable"] += 1
            continue
        add(f"  VTABLE_BYTES_0x20={bytes(raw).hex()}")
        add(f"  DESCRIPTOR_SEGMENT={dseg!r}")
        totals["vtable_read_ok"] += 1
        for slot, target in enumerate(struct.unpack("<QQQQ", bytes(raw))):
            slot_targets[slot][target].append((cls, vtable_ea))
            if target == 0:
                add(f"  SLOT[{slot}] target=NULL")
                continue
            tseg = segment(target)
            fn = function_info(target)
            if tseg is None:
                seg_text = "NO_SEGMENT"
            else:
                seg_text = f"SEGMENT={tseg[2]}[0x{tseg[0]:X},0x{tseg[1]:X})"
            if fn:
                fn_text = f"FUNCTION=0x{fn[0]:X}-0x{fn[1]:X}:{fn[2]}"
            else:
                fn_text = "FUNCTION_NOT_DEFINED"
            add(f"  SLOT[{slot}] target=0x{target:X} aligned4={int(target % 4 == 0)} {seg_text} {fn_text}")
            if slot in (0, 1) or fn is None:
                code_window(target, slot, fn)
    add("")
    add("SLOT_TARGET_FREQUENCIES")
    for slot, targets in enumerate(slot_targets):
        add(f"SLOT[{slot}] UNIQUE_TARGETS={len(targets)}")
        for target, sources in sorted(targets.items(), key=lambda item: (-len(item[1]), item[0])):
            add(f"  TARGET=0x{target:X} REFS={len(sources)} SOURCES={','.join(f'{c}@0x{ea:X}' for c, ea in sources)}")
    add("")
    add("SUMMARY")
    add(f"VTABLES_READ={totals['vtable_read_ok']}/{len(VTABLES)}")
    add(f"VTABLES_NO_SEGMENT={totals['vtable_no_segment']}")
    add(f"VTABLES_UNREADABLE={totals['vtable_unreadable']}")
    for slot, targets in enumerate(slot_targets):
        add(f"SLOT_{slot}_UNIQUE_TARGETS={len(targets)}")
    add("SLOT_0_AND_1_ROLE=UNRESOLVED; compare slot-0 return values with each FFieldClass descriptor and inspect slot-1 size-like returns")
    add("IDB_MODIFIED=NO")
    add("FUNCTION_RENAMES=0 COMMENTS_ADDED=0 BYTES_PATCHED=0 TYPE_INFO_CHANGED=NO")
    add("PROCESS_ATTACHED=NO LIVE_MEMORY_READ=NO GAME_MEMORY_WRITTEN=NO")
    add("FPropertyLayoutValidated=NO")
    add("CP69_IDA_VTABLE_STATIC_STATUS=READ_ONLY_STATIC_INSPECTION_COMPLETE")


def main():
    try:
        run()
    except Exception as exc:
        add("CP69_IDA_VTABLE_STATIC_STATUS=FAILED")
        add(f"REASON={type(exc).__name__}: {exc}")
        add("TRACEBACK:")
        add(traceback.format_exc().rstrip())
        add("IDB_MODIFIED=NO PROCESS_ATTACHED=NO LIVE_MEMORY_READ=NO GAME_MEMORY_WRITTEN=NO FPropertyLayoutValidated=NO")
    report_text = "\n".join(REPORT) + "\n"
    try:
        OUTPUT.write_text(report_text, encoding="utf-8")
        print(f"REPORT_PATH={OUTPUT}")
        print(f"REPORT_BYTES={OUTPUT.stat().st_size}")
        print(f"REPORT_SHA256={hashlib.sha256(report_text.encode('utf-8')).hexdigest()}")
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
