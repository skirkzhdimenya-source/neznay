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
import idautils
import idc

EXPECTED_IMAGEBASE = 0x100000000
INVENTORY_TAG = "20261222_171315_19005"
MAX_OBSERVATION_BYTES = 0x200

# Exact (class, IDA vtable address) pairs from the committed CP69 IDA inventory.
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
EXPECTED_CLASSES = frozenset((
    "ArrayProperty", "BoolProperty", "ByteProperty", "ClassProperty", "DelegateProperty",
    "DoubleProperty", "EnumProperty", "FieldPathProperty", "FloatProperty", "Int16Property",
    "Int64Property", "Int8Property", "IntProperty", "InterfaceProperty", "LazyObjectProperty",
    "MapProperty", "MulticastInlineDelegateProperty", "MulticastSparseDelegateProperty",
    "NameProperty", "ObjectProperty", "OptionalProperty", "SetProperty", "SoftClassProperty",
    "SoftObjectProperty", "StrProperty", "StructProperty", "TextProperty", "UInt16Property",
    "UInt32Property", "UInt64Property", "WeakObjectProperty",
))

OUTPUT = Path(
    f"/tmp/SilverPalace_FProperty_GetFieldSize_VTable_Tail_CP69_{datetime.datetime.now():%Y%m%d_%H%M%S}.txt"
)
REPORT = [
    "SILVER PALACE FPROPERTY CP69 VTABLE TAIL RAW RECONNAISSANCE",
    "Purpose: inspect bounded raw qword windows after the first four entries of the 40 known vtable address points.",
    "This is a raw-window inventory only. Qwords after the first four are not promoted to vtable methods.",
    "No method names, table extents, GetFieldSize roles, or allocation sizes are inferred.",
    "Static IDA database only; no core/live process/debugger access and no IDB mutation.",
    f"SOURCE_VTABLE_INVENTORY_TAG={INVENTORY_TAG}",
    f"ExpectedImageBase=0x{EXPECTED_IMAGEBASE:X}",
    f"MAX_OBSERVATION_BYTES=0x{MAX_OBSERVATION_BYTES:X}",
]


def add(value=""):
    REPORT.append(str(value))


def validate_inventory(rows):
    if len(rows) != 40:
        raise RuntimeError(f"inventory row count mismatch: {len(rows)}")
    classes = set()
    addresses = set()
    for class_name, address in rows:
        if not class_name or address < EXPECTED_IMAGEBASE or address in addresses:
            raise RuntimeError("empty class, duplicate vtable, or address below image base")
        classes.add(class_name)
        addresses.add(address)
    if classes != EXPECTED_CLASSES or len(addresses) != 40:
        missing = sorted(EXPECTED_CLASSES - classes)
        extra = sorted(classes - EXPECTED_CLASSES)
        raise RuntimeError(f"class/address coverage mismatch: missing={missing}, extra={extra}")
    return classes, addresses


def bounded_end(start, segment_end, next_vtable):
    limits = [start + MAX_OBSERVATION_BYTES, segment_end]
    if next_vtable is not None:
        if next_vtable <= start:
            raise ValueError("next vtable must be strictly after current address")
        limits.append(next_vtable)
    return min(limits)


def self_test():
    classes, addresses = validate_inventory(VTABLES)
    if len(classes) != 31 or len(addresses) != 40:
        raise RuntimeError("inventory self-test failed")
    if bounded_end(0x1000, 0x5000, None) != 0x1200:
        raise RuntimeError("observation-cap bound self-test failed")
    if bounded_end(0x1000, 0x5000, 0x1088) != 0x1088:
        raise RuntimeError("next-vtable bound self-test failed")
    if bounded_end(0x1000, 0x1060, 0x1800) != 0x1060:
        raise RuntimeError("segment-end bound self-test failed")
    bad = list(VTABLES)
    bad[1] = bad[0]
    try:
        validate_inventory(tuple(bad))
        raise RuntimeError("duplicate vtable unexpectedly accepted")
    except RuntimeError as exc:
        if "duplicate vtable" not in str(exc):
            raise
    add("CP69_VTABLE_TAIL_SELF_TESTS=PASS")
    add("CP69_VTABLE_TAIL_SELF_TEST_CASES=5")
    return classes, addresses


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
    try:
        name = idc.get_func_name(int(fn.start_ea)) or "<unnamed>"
    except Exception:
        name = "<name-error>"
    return int(fn.start_ea), int(fn.end_ea), name


def data_refs_from(ea):
    try:
        refs = sorted(set(int(x) for x in idautils.DataRefsFrom(ea)))
        return refs, None
    except Exception as exc:
        return [], f"{type(exc).__name__}:{exc}"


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


def scan_vtable(class_name, vtable_ea, next_vtable, slot_target_counts, totals):
    add("")
    add(f"VTABLE_WINDOW class={class_name} address=0x{vtable_ea:X}")
    source_segment = segment_info(vtable_ea)
    add(f"  SOURCE_SEGMENT={source_segment!r}")
    if source_segment is None:
        add("  WINDOW_STATUS=SOURCE_NO_SEGMENT")
        totals["source_no_segment"] += 1
        return
    if source_segment[2] != "__const":
        add("  WINDOW_STATUS=SOURCE_NOT_EXPECTED_CONST")
        totals["source_not_const"] += 1
        return

    end = bounded_end(vtable_ea, source_segment[1], next_vtable)
    add(f"  WINDOW_END_EXCLUSIVE=0x{end:X}")
    add(f"  NEXT_KNOWN_VTABLE={('0x%X' % next_vtable) if next_vtable is not None else 'NONE'}")
    add(f"  WINDOW_BYTES=0x{end-vtable_ea:X}")
    if end <= vtable_ea:
        add("  WINDOW_STATUS=EMPTY_BOUND")
        totals["empty_bound"] += 1
        return

    qwords_read = 0
    for offset in range(0, end - vtable_ea - 7, 8):
        storage_ea = vtable_ea + offset
        if not all(ida_bytes.is_loaded(storage_ea + delta) for delta in range(8)):
            add(f"  RAW_QWORD offset=0x{offset:X} storage=0x{storage_ea:X} status=UNREADABLE_BYTES")
            totals["unreadable_qwords"] += 1
            break
        raw = ida_bytes.get_bytes(storage_ea, 8)
        if raw is None or len(raw) != 8:
            add(f"  RAW_QWORD offset=0x{offset:X} storage=0x{storage_ea:X} status=GET_BYTES_FAILED")
            totals["unreadable_qwords"] += 1
            break
        target = struct.unpack("<Q", bytes(raw))[0]
        target_segment = segment_info(target) if target else None
        fn = function_info(target) if target else None
        classification = classify_target(target, target_segment, fn)
        refs, refs_error = data_refs_from(storage_ea)
        if refs_error:
            refs_text = "ERROR:" + refs_error
        elif refs:
            refs_text = ",".join(f"0x{x:X}" for x in refs[:8])
            if len(refs) > 8:
                refs_text += f",...({len(refs)} total)"
        else:
            refs_text = "NONE"
        if target_segment is None:
            segment_text = "NONE"
        else:
            segment_text = f"{target_segment[2]}[0x{target_segment[0]:X},0x{target_segment[1]:X})"
        if fn is None:
            function_text = "NONE"
        else:
            function_text = f"0x{fn[0]:X}-0x{fn[1]:X}:{fn[2]}"
        add(
            f"  RAW_QWORD offset=0x{offset:X} qword_index={offset//8} "
            f"storage=0x{storage_ea:X} raw=0x{target:016X} "
            f"classification={classification} target_segment={segment_text} "
            f"function={function_text} datarefs_from_storage={refs_text}"
        )
        totals["qwords_read"] += 1
        qwords_read += 1
        slot_target_counts[offset][(target, classification)].append(class_name)
        if offset < 0x20:
            totals["first_four_rechecked"] += 1

    add(f"  QWORDS_READ={qwords_read}")
    if end == vtable_ea + MAX_OBSERVATION_BYTES:
        add("  WINDOW_STOP_REASON=OBSERVATION_CAP_REACHED; TABLE_EXTENT_UNKNOWN")
        totals["cap_reached"] += 1
    elif next_vtable is not None and end == next_vtable:
        add("  WINDOW_STOP_REASON=NEXT_KNOWN_VTABLE_BOUNDARY; TABLE_EXTENT_UNKNOWN")
        totals["next_table_bound"] += 1
    elif end == source_segment[1]:
        add("  WINDOW_STOP_REASON=SEGMENT_END; TABLE_EXTENT_UNKNOWN")
        totals["segment_bound"] += 1
    else:
        add("  WINDOW_STOP_REASON=UNKNOWN_BOUND; TABLE_EXTENT_UNKNOWN")


def run():
    classes, addresses = self_test()
    imagebase = int(ida_nalt.get_imagebase())
    add(f"ActualImageBase=0x{imagebase:X}")
    if imagebase != EXPECTED_IMAGEBASE:
        raise RuntimeError("unexpected IDA image base; refusing address reads")
    try:
        add(f"InputFile={idc.get_input_file_path()}")
    except Exception:
        add("InputFile=<unavailable>")
    add(f"INVENTORY_ROWS={len(VTABLES)} UNIQUE_VTABLES={len(addresses)} CLASSES={len(classes)}")

    ordered = sorted(addresses)
    next_by_address = {
        address: (ordered[index + 1] if index + 1 < len(ordered) else None)
        for index, address in enumerate(ordered)
    }
    slot_target_counts = collections.defaultdict(lambda: collections.defaultdict(list))
    totals = collections.Counter()
    for class_name, vtable_ea in VTABLES:
        scan_vtable(
            class_name,
            vtable_ea,
            next_by_address[vtable_ea],
            slot_target_counts,
            totals,
        )

    add("")
    add("RAW_QWORD_OFFSET_FREQUENCIES")
    for offset in sorted(slot_target_counts):
        add(f"OFFSET=0x{offset:X} QWORD_INDEX={offset//8} DISTINCT_TARGETS={len(slot_target_counts[offset])}")
        for (target, classification), source_classes in sorted(
            slot_target_counts[offset].items(),
            key=lambda item: (-len(item[1]), item[0][0], item[0][1]),
        ):
            add(
                f"  RAW=0x{target:016X} CLASSIFICATION={classification} "
                f"ROWS={len(source_classes)} SOURCES={','.join(source_classes)}"
            )

    add("")
    add("SUMMARY")
    add(f"VTABLE_WINDOWS={len(VTABLES)}")
    add(f"QWORDS_READ={totals['qwords_read']}")
    add(f"FIRST_FOUR_RECHECKED={totals['first_four_rechecked']}")
    add(f"UNREADABLE_QWORDS={totals['unreadable_qwords']}")
    add(f"SOURCE_NO_SEGMENT={totals['source_no_segment']}")
    add(f"SOURCE_NOT_EXPECTED_CONST={totals['source_not_const']}")
    add(f"OBSERVATION_CAP_REACHED={totals['cap_reached']}")
    add(f"NEXT_KNOWN_VTABLE_BOUNDARY={totals['next_table_bound']}")
    add(f"SEGMENT_END_BOUNDARY={totals['segment_bound']}")
    add("VTABLE_EXTENTS_ESTABLISHED=NO")
    add("METHOD_ROLES_ASSIGNED=NO")
    add("GETFIELDSIZE_IDENTIFIED=NO")
    add("IDB_MODIFIED=NO")
    add("FUNCTION_RENAMES=0 COMMENTS_ADDED=0 BYTES_PATCHED=0 TYPE_INFO_CHANGED=NO")
    add("PROCESS_ATTACHED=NO LIVE_MEMORY_READ=NO GAME_MEMORY_WRITTEN=NO CORE_READ=NO")
    add("FPropertyLayoutValidated=NO")
    add("CP69_VTABLE_TAIL_RECON=READ_ONLY_STATIC_COMPLETE")


def main():
    try:
        run()
    except Exception as exc:
        add("CP69_VTABLE_TAIL_RECON=FAILED")
        add(f"REASON={type(exc).__name__}: {exc}")
        add("TRACEBACK:")
        add(traceback.format_exc().rstrip())
        add("IDB_MODIFIED=NO PROCESS_ATTACHED=NO LIVE_MEMORY_READ=NO GAME_MEMORY_WRITTEN=NO CORE_READ=NO FPropertyLayoutValidated=NO")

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
            ["/usr/bin/pbcopy"],
            input=final_text,
            text=True,
            capture_output=True,
            check=False,
        )
        print(f"CLIPBOARD_STATUS=EXIT_{result.returncode}")
    except Exception as exc:
        print(f"CLIPBOARD_STATUS=ERROR_{type(exc).__name__}:{exc}")


if __name__ == "__main__":
    main()
