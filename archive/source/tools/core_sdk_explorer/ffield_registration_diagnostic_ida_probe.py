#!/usr/bin/env python3
import datetime
import hashlib
import plistlib
import struct
import subprocess
import traceback
from pathlib import Path

import ida_bytes
import ida_funcs
import ida_name
import ida_nalt
import ida_segment
import idautils
import idc

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

EXPECTED_IMAGEBASE = 0x100000000
TIMESTAMP = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
OUTPUT = Path(f"/tmp/SilverPalace_Reflection_Registration_Diagnostic_IDA_{TIMESTAMP}.txt")
COMMENT_MARKER = "[SP-CORE-SDK-CP26]"
DATA_CELL = 0x10B62EC78
DATA_RADIUS = 0x80
MAX_INSTRUCTIONS = 1400
MAX_CALLERS = 100
MAX_PSEUDOCODE_CHARS = 50000

RENAMES = (
    (
        0x1036244BC,
        "UStruct_FindFFieldByName",
        "HYP_UStruct_FindFieldByName",
        "CP25 fully decompiled the function: it compares the requested FName against FField+0x20, advances through FField+0x18, and starts from the UStruct ChildProperties head at +0x50 via the iterator helper. Five direct callers were observed. The exact option-bit enum names remain unresolved."
    ),
    (
        0x1036795AC,
        "UStruct_InitFieldIterator",
        "sub_1036795AC",
        "CP25 decompilation shows this initializes an iterator context with the UStruct pointer, ChildProperties head at +0x50, current index and option bits; it controls optional traversal through a secondary pointer/count sequence and the superclass virtual at vtable byte offset +0x2D0. The secondary sequence and option enum names remain unresolved."
    ),
    (
        0x1012D9708,
        "FProperty_RegisterTypeDescriptor",
        "sub_1012D9708",
        "CP25 decompilation shows this shared registration routine initializes a descriptor from type name, flags, metadata and callback, appends the descriptor to the global array at qword_10D21A500 and inserts it into the global lookup structure at qword_10D21A840. It is called by FArrayProperty, FObjectPropertyBase and FFieldPathProperty registration paths."
    ),
    (
        0x1012D6800,
        "FProperty_RegisterTypeDescriptor_Thunk",
        "sub_1012D6800",
        "CP25 decompilation shows this is a one-instruction forwarding thunk to FProperty_RegisterTypeDescriptor at 0x1012D9708; FArrayProperty and FObjectPropertyBase registration thunks call it."
    ),
    (
        0x10139C710,
        "FArrayProperty_RegisterTypeDescriptor",
        "sub_10139C710",
        "CP25 decompilation shows this registration thunk passes the exact FArrayProperty type name, registration flags, metadata addresses and callback 0x10137B0E8 to the shared FProperty type-descriptor registration path."
    ),
    (
        0x10139C768,
        "FObjectPropertyBase_RegisterTypeDescriptor",
        "sub_10139C768",
        "CP25 decompilation shows this registration thunk passes the exact FObjectPropertyBase type name, registration flags, metadata addresses and callback 0x101382050 to the shared FProperty type-descriptor registration path."
    ),
    (
        0x10132AE30,
        "FFieldPathProperty_RegisterTypeDescriptor",
        "sub_10132AE30",
        "CP25 decompilation shows this registration thunk passes the exact FFieldPathProperty type name, registration flags, metadata arguments and callback 0x1012DB9E4 to the shared registration path."
    ),
    (
        0x10137B0E8,
        "FArrayProperty_CreateRegistrationDescriptor",
        "sub_10137B0E8",
        "CP25 shows this callback is supplied by the FArrayProperty registration thunk. It allocates a 128-byte vtable-backed descriptor object and initializes its fields before returning. Exact C++ descriptor type/member names are not asserted."
    ),
    (
        0x101382050,
        "FObjectPropertyBase_CreateRegistrationDescriptor",
        "sub_101382050",
        "CP25 shows this callback is supplied by the FObjectPropertyBase registration thunk. It allocates a 120-byte vtable-backed descriptor object and initializes its fields before returning. Exact C++ descriptor type/member names are not asserted."
    ),
    (
        0x1012DB9E4,
        "FFieldPathProperty_CreateRegistrationDescriptor",
        "sub_1012DB9E4",
        "CP25 shows this callback is supplied by the FFieldPathProperty registration thunk. It allocates a 120-byte vtable-backed descriptor object and initializes its fields before returning. Exact C++ descriptor type/member names are not asserted."
    ),
)

TARGET_FUNCTIONS = (
    (0x1012DA2A8, "function_loading_FField_AddCppProperty_source_record"),
)

REPORT = [
    "SILVER PALACE REFLECTION REGISTRATION / DIAGNOSTIC RECORD TRACE — CP26",
    "=====================================================================",
    "Purpose: apply a guarded incremental naming delta for CP25-confirmed lookup and registration functions, and inspect the consumer of the FField::AddCppProperty source-record pointer.",
    "Only function names and function comments in this explicit delta may be changed. No instruction bytes, types, structures, app files, process memory or game memory are changed.",
    f"ExpectedImageBase=0x{EXPECTED_IMAGEBASE:X}",
]


def add(value=""):
    REPORT.append(str(value))


def clean(value, limit=1800):
    try:
        value = str(value).replace("\r", " ").replace("\n", " ")
    except Exception:
        value = "<?>"
    value = " ".join(value.split())
    if len(value) > limit:
        value = value[:limit] + "...<truncated>"
    return value


def safe_name(ea):
    try:
        return idc.get_name(int(ea)) or "<unnamed>"
    except Exception:
        return "<name-error>"


def function_info(ea):
    try:
        func = ida_funcs.get_func(int(ea))
    except Exception:
        func = None
    if func is None:
        return None
    start = int(func.start_ea)
    end = int(func.end_ea)
    return {
        "start": start,
        "end": end,
        "size": end - start,
        "name": idc.get_func_name(start) or safe_name(start),
    }


def generic_name(name):
    if not name:
        return True
    prefixes = ("sub_", "nullsub_", "loc_", "unk_", "byte_", "word_", "dword_", "qword_", "off_", "FUN_")
    return name.startswith(prefixes)


def write_function_comment(func, confidence, evidence):
    old = ida_funcs.get_func_cmt(func, 0) or ""
    block = "%s %s\nEvidence: %s" % (COMMENT_MARKER, confidence, evidence)
    if COMMENT_MARKER in old:
        old = old.split(COMMENT_MARKER, 1)[0].rstrip()
    new_comment = (old + "\n\n" + block).strip() if old else block
    return ida_funcs.set_func_cmt(func, new_comment, 0)


def apply_rename_delta():
    add("")
    add("A. GUARDED INCREMENTAL IDA FUNCTION-NAME / COMMENT DELTA")
    add("--------------------------------------------------------")
    counts = {
        "RENAMED": 0,
        "ALREADY_CORRECT": 0,
        "SKIP_NON_GENERIC_EXISTING_NAME": 0,
        "SKIP_NOT_FUNCTION": 0,
        "NAME_COLLISION_OR_ERROR": 0,
        "COMMENT_ERRORS": 0,
        "VERIFIED": 0,
    }
    seen_eas = set()
    seen_names = {}
    for ea, desired, expected_old, evidence in RENAMES:
        if ea in seen_eas:
            add(f"DUPLICATE_RENAME_EA ea=0x{ea:X} desired={desired}")
            continue
        seen_eas.add(ea)
        if desired in seen_names:
            add(f"DELTA_NAME_COLLISION desired={desired} ea1=0x{seen_names[desired]:X} ea2=0x{ea:X}")
            counts["NAME_COLLISION_OR_ERROR"] += 1
            continue
        seen_names[desired] = ea
        func = ida_funcs.get_func(ea)
        if func is None or int(func.start_ea) != ea:
            add(f"SKIP_NOT_FUNCTION ea=0x{ea:X} desired={desired}")
            counts["SKIP_NOT_FUNCTION"] += 1
            continue
        current = idc.get_name(ea) or ""
        if current == desired:
            status = "ALREADY_CORRECT"
            counts[status] += 1
        else:
            other_ea = idc.get_name_ea_simple(desired)
            if other_ea not in (idc.BADADDR, ea):
                add(f"NAME_COLLISION desired={desired} existing_ea=0x{other_ea:X} target_ea=0x{ea:X}")
                counts["NAME_COLLISION_OR_ERROR"] += 1
                continue
            if current == expected_old or generic_name(current):
                try:
                    ok = ida_name.set_name(ea, desired, ida_name.SN_CHECK)
                except Exception as exc:
                    ok = False
                    add(f"SET_NAME_EXCEPTION ea=0x{ea:X} error={clean(exc, 500)}")
                if ok and idc.get_name(ea) == desired:
                    status = "RENAMED"
                    counts[status] += 1
                else:
                    status = "NAME_COLLISION_OR_ERROR"
                    counts[status] += 1
            else:
                status = "SKIP_NON_GENERIC_EXISTING_NAME"
                counts[status] += 1
        if status in ("RENAMED", "ALREADY_CORRECT"):
            try:
                comment_ok = write_function_comment(func, "CONFIRMED", evidence)
                if not comment_ok:
                    counts["COMMENT_ERRORS"] += 1
                    add(f"COMMENT_WRITE_FAILED ea=0x{ea:X}")
            except Exception as exc:
                counts["COMMENT_ERRORS"] += 1
                add(f"COMMENT_EXCEPTION ea=0x{ea:X} error={clean(exc, 500)}")
        final_name = idc.get_name(ea) or "<unnamed>"
        final_comment = ida_funcs.get_func_cmt(func, 0) or ""
        verified = final_name == desired and COMMENT_MARKER in final_comment
        if verified:
            counts["VERIFIED"] += 1
        add(f"{status} ea=0x{ea:X} old={current!r} final={final_name!r} desired={desired!r} verified={verified}")
    add("RENAME_DELTA_COUNTS " + repr(counts))
    add(f"RENAME_DELTA_REQUESTED={len(RENAMES)}")
    add(f"RENAME_DELTA_VERIFIED={counts['VERIFIED']}")


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            chunk = stream.read(4 * 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def thin_macho_uuid(stream, offset):
    stream.seek(offset)
    header = stream.read(32)
    if len(header) != 32:
        return None, "SHORT_HEADER"
    if header[:4] == b"\xcf\xfa\xed\xfe":
        endian = "<"
    elif header[:4] == b"\xfe\xed\xfa\xcf":
        endian = ">"
    else:
        return None, "NOT_THIN_MACHO64"
    cputype = struct.unpack_from(endian + "I", header, 4)[0]
    ncmds = struct.unpack_from(endian + "I", header, 16)[0]
    cursor = offset + 32
    for _ in range(min(ncmds, 20000)):
        stream.seek(cursor)
        command_header = stream.read(8)
        if len(command_header) != 8:
            return None, "SHORT_LOAD_COMMAND"
        command, command_size = struct.unpack(endian + "II", command_header)
        if command_size < 8:
            return None, "INVALID_LOAD_COMMAND_SIZE"
        if command == 0x1B and command_size >= 24:
            stream.seek(cursor + 8)
            raw_uuid = stream.read(16)
            if len(raw_uuid) == 16:
                value = "-".join((
                    raw_uuid[0:4].hex(),
                    raw_uuid[4:6].hex(),
                    raw_uuid[6:8].hex(),
                    raw_uuid[8:10].hex(),
                    raw_uuid[10:16].hex(),
                )).upper()
                return value, f"CPU_TYPE_0x{cputype:X}"
        cursor += command_size
    return None, "LC_UUID_NOT_FOUND"


def macho_uuid(path):
    try:
        with path.open("rb") as stream:
            magic = stream.read(4)
            if magic in (b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xcf"):
                return thin_macho_uuid(stream, 0)
            if magic == b"\xca\xfe\xba\xbe":
                count_raw = stream.read(4)
                if len(count_raw) != 4:
                    return None, "SHORT_FAT_HEADER"
                count = struct.unpack(">I", count_raw)[0]
                arm_offsets = []
                for _ in range(min(count, 256)):
                    row = stream.read(20)
                    if len(row) != 20:
                        break
                    cputype, cpusubtype, offset, size, align = struct.unpack(">iiIII", row)
                    if cputype & 0xFFFFFFFF in (0x0100000C, 0x0200000C):
                        arm_offsets.append(offset)
                for offset in arm_offsets:
                    value, status = thin_macho_uuid(stream, offset)
                    if value:
                        return value, "FAT_ARM64_" + status
                return None, "ARM64_SLICE_LC_UUID_NOT_FOUND"
            return None, "UNSUPPORTED_MACHO_MAGIC_" + magic.hex()
    except Exception as exc:
        return None, f"ERROR:{type(exc).__name__}:{exc}"


def emit_input_identity():
    add("")
    add("B. IDA INPUT BINARY IDENTITY")
    add("----------------------------")
    try:
        input_path = Path(idc.get_input_file_path())
    except Exception as exc:
        add(f"INPUT_PATH_STATUS=ERROR:{type(exc).__name__}:{exc}")
        return
    add(f"IDA_DATABASE={clean(ida_nalt.get_root_filename(), 500)}")
    add(f"INPUT_FILE={input_path}")
    try:
        stat = input_path.stat()
        add(f"INPUT_FILE_SIZE={stat.st_size}")
        add(f"INPUT_FILE_MTIME_NS={stat.st_mtime_ns}")
        add(f"INPUT_SHA256={sha256_file(input_path)}")
        uuid, status = macho_uuid(input_path)
        add(f"INPUT_MACHO_UUID={uuid or '<unavailable>'}")
        add(f"INPUT_MACHO_UUID_STATUS={status}")
    except Exception as exc:
        add(f"INPUT_FILE_IDENTITY_ERROR={type(exc).__name__}:{exc}")
    info_path = input_path.parent / "Info.plist"
    if info_path.is_file():
        try:
            with info_path.open("rb") as stream:
                info = plistlib.load(stream)
            add(f"BUNDLE_INFO_PATH={info_path}")
            for key in ("CFBundleIdentifier", "CFBundleName", "CFBundleShortVersionString", "CFBundleVersion"):
                add(f"{key}={info.get(key)!r}")
            add("BUNDLE_INFO_STATUS=READ_ONLY_OK")
        except Exception as exc:
            add(f"BUNDLE_INFO_STATUS=ERROR:{type(exc).__name__}:{exc}")
    else:
        add(f"BUNDLE_INFO_STATUS=NOT_FOUND:{info_path}")


def read_string(ea):
    try:
        string_type = idc.get_str_type(ea)
    except Exception:
        string_type = -1
    try:
        raw = idc.get_strlit_contents(ea, -1, string_type) if string_type != -1 else None
    except Exception:
        raw = None
    if raw is None:
        return ""
    if isinstance(raw, str):
        return clean(raw, 300)
    if string_type == getattr(idc, "STRTYPE_C_16", -2):
        try:
            return clean(raw.decode("utf-16le", errors="replace"), 300)
        except Exception:
            pass
    return clean(raw.decode("utf-8", errors="replace"), 300)


def emit_data_anchor():
    add("")
    add("C. FField::AddCppProperty SOURCE-RECORD DATA WINDOW")
    add("--------------------------------------------------")
    segment = ida_segment.getseg(DATA_CELL)
    if segment is None:
        add(f"DATA_SEGMENT_STATUS=NOT_MAPPED ea=0x{DATA_CELL:X}")
        return
    start = max(int(segment.start_ea), (DATA_CELL - DATA_RADIUS) & ~7)
    end = min(int(segment.end_ea), (DATA_CELL + DATA_RADIUS + 8) & ~7)
    add(f"DATA_SEGMENT={ida_segment.get_segm_name(segment)!r} range=0x{int(segment.start_ea):X}-0x{int(segment.end_ea):X}")
    add(f"DATA_WINDOW=0x{start:X}-0x{end:X}")
    for cell in range(start, end, 8):
        if not ida_bytes.is_loaded(cell) or not ida_bytes.is_loaded(cell + 7):
            continue
        try:
            value = int(ida_bytes.get_qword(cell)) & 0xFFFFFFFFFFFFFFFF
        except Exception as exc:
            add(f"QWORD_READ_ERROR cell=0x{cell:X} error={type(exc).__name__}:{exc}")
            continue
        add(f"QWORD cell=0x{cell:X} value=0x{value:X} name={safe_name(value)!r} string={read_string(value)!r}")
        try:
            xrefs = list(idautils.XrefsTo(cell, 0))
        except Exception:
            xrefs = []
        for xref in xrefs[:20]:
            info = function_info(int(xref.frm))
            owner = f"function=0x{info['start']:X}:{info['name']}" if info else "function=<none>"
            add(f"  CELL_XREF from=0x{int(xref.frm):X} {owner} instruction={clean(idc.generate_disasm_line(int(xref.frm), 0), 400)}")
        try:
            target_xrefs = list(idautils.XrefsTo(value, 0)) if ida_bytes.is_loaded(value) else []
        except Exception:
            target_xrefs = []
        for xref in target_xrefs[:12]:
            info = function_info(int(xref.frm))
            owner = f"function=0x{info['start']:X}:{info['name']}" if info else "function=<none>"
            add(f"  VALUE_XREF from=0x{int(xref.frm):X} {owner} instruction={clean(idc.generate_disasm_line(int(xref.frm), 0), 400)}")
        if len(target_xrefs) > 12:
            add(f"  VALUE_XREFS_TRUNCATED shown=12 total={len(target_xrefs)}")
    try:
        refs = list(idautils.XrefsTo(DATA_CELL, 0))
    except Exception:
        refs = []
    add(f"ADD_CPP_PROPERTY_CELL_XREF_COUNT={len(refs)}")


def emit_function(label, ea):
    add("")
    add("=" * 104)
    add(f"TARGET_FUNCTION label={label!r} requested_ea=0x{ea:X}")
    info = function_info(ea)
    if info is None or info["start"] != ea:
        add("FUNCTION_NOT_DEFINED_AT_EXACT_ADDRESS")
        return
    add(f"FUNCTION=0x{info['start']:X}-0x{info['end']:X} size=0x{info['size']:X} name={info['name']!r}")
    try:
        add(f"FUNCTION_COMMENT={clean(ida_funcs.get_func_cmt(ida_funcs.get_func(ea), 0) or '', 3000)}")
    except Exception:
        add("FUNCTION_COMMENT=<unavailable>")
    try:
        callers = set()
        for ref in idautils.CodeRefsTo(ea, False):
            owner = function_info(ref)
            if owner:
                callers.add((owner["start"], int(ref), owner["name"]))
        add(f"DIRECT_CALLERS={len(callers)}")
        for caller, call_ea, name in sorted(callers)[:MAX_CALLERS]:
            add(f"  CALLER ea=0x{caller:X} callsite=0x{call_ea:X} name={name!r}")
    except Exception as exc:
        add(f"CALLER_ENUMERATION_ERROR={type(exc).__name__}:{exc}")
    direct_targets = {}
    instructions = 0
    add("DISASSEMBLY_BEGIN")
    try:
        for item in idautils.FuncItems(ea):
            line = idc.generate_disasm_line(item, 0) or ""
            add(f"  0x{int(item):X}: {clean(line, 500)}")
            mnemonic = (idc.print_insn_mnem(item) or "").upper()
            if mnemonic in ("BL", "BLR", "B", "BR") or mnemonic.startswith("BL"):
                for target in idautils.CodeRefsFrom(item, False):
                    target_info = function_info(target)
                    if target_info:
                        direct_targets[(target_info["start"], target_info["name"])] = int(item)
            instructions += 1
            if instructions >= MAX_INSTRUCTIONS:
                add(f"DISASSEMBLY_TRUNCATED={MAX_INSTRUCTIONS}")
                break
    except Exception as exc:
        add(f"DISASSEMBLY_ERROR={type(exc).__name__}:{exc}")
        add(traceback.format_exc())
    add(f"DISASSEMBLY_INSTRUCTIONS_SHOWN={instructions}")
    add(f"DIRECT_CALLEE_FUNCTIONS={len(direct_targets)}")
    for (target_ea, target_name), callsite in sorted(direct_targets.items()):
        add(f"  CALLEE ea=0x{target_ea:X} callsite=0x{callsite:X} name={target_name!r}")
    if ida_hexrays is None:
        add("DECOMPILER_STATUS=UNAVAILABLE")
    else:
        try:
            pseudocode = str(ida_hexrays.decompile(ea))
            if len(pseudocode) > MAX_PSEUDOCODE_CHARS:
                add(f"DECOMPILER_STATUS=OK_TRUNCATED total_chars={len(pseudocode)}")
                pseudocode = pseudocode[:MAX_PSEUDOCODE_CHARS]
            else:
                add("DECOMPILER_STATUS=OK")
            add("PSEUDOCODE_BEGIN")
            add(pseudocode)
            add("PSEUDOCODE_END")
        except Exception as exc:
            add(f"DECOMPILER_STATUS=ERROR:{type(exc).__name__}:{exc}")


def main():
    imagebase = int(ida_nalt.get_imagebase())
    add(f"ACTUAL_IMAGEBASE=0x{imagebase:X}")
    if imagebase != EXPECTED_IMAGEBASE:
        add("IMAGEBASE_CHECK=FAILED")
        add("No renames/comments applied and no address-based inspection performed.")
    else:
        add("IMAGEBASE_CHECK=PASS")
        apply_rename_delta()
        emit_input_identity()
        emit_data_anchor()
        for ea, label in TARGET_FUNCTIONS:
            emit_function(label, ea)
    add("")
    add("FINAL SAFETY / STATUS")
    add("---------------------")
    add(f"RENAME_DELTA_SIZE={len(RENAMES)}")
    add("IDB_CHANGES_LIMITED_TO_EXPLICIT_FUNCTION_NAME_COMMENT_DELTA=YES")
    add("BYTES_PATCHED=0")
    add("TYPE_INFO_CHANGED=NO")
    add("STRUCTURES_CHANGED=NO")
    add("PROCESS_ATTACHED=NO")
    add("LIVE_MEMORY_READ=NO")
    add("GAME_MEMORY_WRITTEN=NO")
    add("APP_BINARY_MODIFIED=NO")
    add("CORE_CAPTURED_OR_MODIFIED=NO")
    add("FPropertyLayoutValidated=NO")
    add("CP26_STATUS=READ_ONLY_DIAGNOSTIC_TRACE_WITH_GUARDED_IDB_NAME_COMMENT_DELTA")

    report = "\n".join(REPORT) + "\n"
    try:
        OUTPUT.write_text(report, encoding="utf-8")
        saved = "YES"
    except Exception as exc:
        saved = f"NO:{type(exc).__name__}:{exc}"
    try:
        subprocess.run(["/usr/bin/pbcopy"], input=report, text=True, check=True)
        clipboard = "YES"
    except Exception as exc:
        clipboard = f"NO:{type(exc).__name__}:{exc}"
    print(f"REPORT_PATH={OUTPUT}")
    print(f"REPORT_SAVED={saved}")
    print(f"CLIPBOARD_COPIED={clipboard}")
    print(f"REPORT_CHARS={len(report)}")
    print("CP26_SCRIPT_FINISHED=YES")


try:
    main()
except Exception as exc:
    add(f"FATAL_ERROR={type(exc).__name__}:{exc}")
    add(traceback.format_exc())
    report = "\n".join(REPORT) + "\n"
    try:
        OUTPUT.write_text(report, encoding="utf-8")
        print(f"REPORT_PATH={OUTPUT}")
        print("REPORT_SAVED=YES_AFTER_FATAL_ERROR")
    except Exception as write_exc:
        print(f"REPORT_SAVED=NO:{type(write_exc).__name__}:{write_exc}")
    try:
        subprocess.run(["/usr/bin/pbcopy"], input=report, text=True, check=True)
        print("CLIPBOARD_COPIED=YES_AFTER_FATAL_ERROR")
    except Exception:
        print("CLIPBOARD_COPIED=NO_AFTER_FATAL_ERROR")
    raise
