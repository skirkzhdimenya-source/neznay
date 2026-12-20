#!/usr/bin/env python3
import collections
import datetime
import subprocess
import traceback
from pathlib import Path

import ida_funcs
import ida_nalt
import ida_ua
import idautils
import idc

EXPECTED_IMAGEBASE = 0x100000000
OWNER_HEAD_OFFSETS = (0x50, 0x70, 0x78, 0x80, 0x88)
FIELD_LINK_OFFSETS = (0x48, 0x50, 0x58, 0x60)
MAX_PAIR_DISTANCE = 16
MAX_PAIR_SAMPLES = 80
MAX_SELF_LINK_SAMPLES = 80
MAX_FUNCTION_ROWS = 100
MAX_NAME_ROWS = 120
TIMESTAMP = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
OUTPUT = Path(f"/tmp/SilverPalace_FProperty_Native_Use_IDA_{TIMESTAMP}.txt")

LOAD_PREFIXES = ("LDR", "LDUR", "LDP", "LDAR", "LDAX", "LDXR", "LDTR", "LDAP")
STORE_PREFIXES = ("STR", "STUR", "STP", "STLR", "STLX", "STXR", "STTR")
NAME_NEEDLES = (
    "fproperty", "ffield", "ustruct", "uclass", "property", "field",
    "struct", "link", "foreach", "iterate", "findproperty",
)

REPORT = [
    "SILVER PALACE FPROPERTY NATIVE-USE IDA PROBE",
    "============================================",
    "Purpose: inspect real ARM64 memory-reference and pointer-iteration sites for CP22 candidate offsets.",
    "Only exact displacement memory operands are counted; register-index/phrase operands are not treated as exact offset evidence.",
    "Owner heads: +0x50 is the known ChildProperties control; +0x70/+0x78/+0x80/+0x88 remain unnamed candidates.",
    "FField links: +0x48/+0x50/+0x58/+0x60 remain unnamed candidates.",
    "Static IDA database only. No process attach, live-memory read, game write, byte patch or IDB modification.",
    f"ExpectedImageBase=0x{EXPECTED_IMAGEBASE:X}",
]


def add(line=""):
    REPORT.append(str(line))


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


def safe_reg_name(reg, width=8):
    if reg is None:
        return "?"
    try:
        return idc.get_reg_name(int(reg), int(width)) or f"reg_{int(reg)}"
    except Exception:
        return f"reg_{int(reg)}"


def is_load(mnemonic):
    upper = str(mnemonic).upper()
    return upper.startswith(LOAD_PREFIXES)


def is_store(mnemonic):
    upper = str(mnemonic).upper()
    return upper.startswith(STORE_PREFIXES)


def decode_memory_operands(ea):
    insn = ida_ua.insn_t()
    try:
        size = int(ida_ua.decode_insn(insn, ea))
    except Exception:
        return None
    if size <= 0:
        return None

    mnemonic = (idc.print_insn_mnem(ea) or "").upper()
    operands = []
    for index in range(8):
        try:
            op = insn.ops[index]
            op_type = int(op.type)
        except Exception:
            break
        if op_type == int(ida_ua.o_void):
            break
        if op_type == int(ida_ua.o_displ):
            try:
                displacement = int(op.addr)
                base_reg = int(op.reg)
                dtype = int(op.dtype)
                try:
                    width = int(ida_ua.get_dtype_size(dtype))
                except Exception:
                    width = 0
                operands.append({
                    "operand_index": index,
                    "offset": displacement,
                    "base_reg": base_reg,
                    "base_name": safe_reg_name(base_reg, 8),
                    "width": width,
                    "operand_text": idc.print_operand(ea, index) or "",
                })
            except Exception:
                continue

    destination_reg = None
    destination_name = "?"
    try:
        destination = insn.ops[0]
        if int(destination.type) == int(ida_ua.o_reg):
            destination_reg = int(destination.reg)
            try:
                dest_width = int(ida_ua.get_dtype_size(int(destination.dtype)))
            except Exception:
                dest_width = 8
            destination_name = safe_reg_name(destination_reg, max(1, dest_width))
    except Exception:
        pass

    return {
        "ea": int(ea),
        "size": size,
        "mnemonic": mnemonic,
        "disasm": safe_disasm(ea),
        "destination_reg": destination_reg,
        "destination_name": destination_name,
        "memory_operands": operands,
    }


def function_info(ea):
    function = ida_funcs.get_func(ea)
    if function is None:
        return None
    start = int(function.start_ea)
    end = int(function.end_ea)
    name = idc.get_func_name(start) or safe_name(start)
    return start, end, name


def function_instruction_records(function_ea):
    records = []
    seen = set()
    try:
        items = idautils.FuncItems(function_ea)
        for ea in items:
            ea = int(ea)
            if ea in seen:
                continue
            seen.add(ea)
            decoded = decode_memory_operands(ea)
            if decoded is not None:
                records.append(decoded)
    except Exception as exc:
        return [], f"{type(exc).__name__}:{exc}"
    records.sort(key=lambda row: row["ea"])
    return records, None


def emit_function_window(info, records, start_index, end_index, marker_eas):
    start, end, name = info
    left = max(0, start_index)
    right = min(len(records), end_index)
    add(f"  FUNCTION start=0x{start:X} end=0x{end:X} name={name}")
    for index in range(left, right):
        row = records[index]
        marker = "=>" if row["ea"] in marker_eas else "  "
        add(f"  {marker} 0x{row['ea']:X}: {row['disasm']}")


def run():
    imagebase = int(ida_nalt.get_imagebase())
    add(f"ActualImageBase=0x{imagebase:X}")
    if imagebase != EXPECTED_IMAGEBASE:
        raise RuntimeError(
            f"Unexpected image base: expected 0x{EXPECTED_IMAGEBASE:X}, got 0x{imagebase:X}; refusing full scan"
        )

    try:
        add(f"InputFile={idc.get_input_file_path()}")
    except Exception:
        add("InputFile=<unavailable>")

    function_starts = list(idautils.Functions())
    add(f"FunctionsEnumerated={len(function_starts)}")

    offset_counts = collections.Counter()
    offset_function_counts = collections.Counter()
    access_counts = collections.defaultdict(collections.Counter)
    function_rows = []
    pair_rows = []
    pair_counts = collections.Counter()
    pair_functions = collections.defaultdict(set)
    self_link_rows = []
    scan_errors = 0
    scanned_instructions = 0

    for function_index, function_ea in enumerate(function_starts, 1):
        if function_index == 1 or function_index % 5000 == 0:
            print(f"IDA_NATIVE_USE_PROGRESS functions={function_index}/{len(function_starts)}")
        info = function_info(function_ea)
        if info is None:
            continue
        records, error = function_instruction_records(function_ea)
        if error:
            scan_errors += 1
            add(f"FUNCTION_SCAN_ERROR ea=0x{int(function_ea):X} error={error}")
            continue
        scanned_instructions += len(records)
        local_hits = collections.Counter()
        local_offsets_seen = set()
        local_memory = []

        for index, row in enumerate(records):
            mnemonic = row["mnemonic"]
            reading = is_load(mnemonic)
            writing = is_store(mnemonic)
            for memory in row["memory_operands"]:
                offset = memory["offset"]
                if offset not in OWNER_HEAD_OFFSETS and offset not in FIELD_LINK_OFFSETS:
                    continue
                if not (reading or writing):
                    continue
                label = "OWNER_HEAD" if offset in OWNER_HEAD_OFFSETS else "FIELD_LINK"
                direction = "READ" if reading else "WRITE"
                key = (label, offset)
                local_hits[key] += 1
                local_offsets_seen.add(key)
                offset_counts[(label, offset, direction)] += 1
                access_counts[(label, offset)][direction] += 1
                local_memory.append((index, row, memory, label, direction))

                if label == "FIELD_LINK" and reading and row["destination_reg"] is not None:
                    if row["destination_reg"] == memory["base_reg"]:
                        if len(self_link_rows) < MAX_SELF_LINK_SAMPLES:
                            self_link_rows.append((info, records, index, row, memory))

        for key in local_offsets_seen:
            offset_function_counts[key] += 1

        owner_loads = [
            item for item in local_memory
            if item[3] == "OWNER_HEAD" and item[4] == "READ"
            and item[1]["destination_reg"] is not None
        ]
        field_loads = [
            item for item in local_memory
            if item[3] == "FIELD_LINK" and item[4] == "READ"
        ]
        local_pair_count = 0
        for owner_index, owner_row, owner_memory, owner_label, _direction in owner_loads:
            loaded_reg = owner_row["destination_reg"]
            for link_index, link_row, link_memory, link_label, _link_direction in field_loads:
                distance = link_index - owner_index
                if distance <= 0 or distance > MAX_PAIR_DISTANCE:
                    continue
                if link_memory["base_reg"] != loaded_reg:
                    continue
                local_pair_count += 1
                pair_counts[(owner_memory["offset"], link_memory["offset"])] += 1
                pair_functions[(owner_memory["offset"], link_memory["offset"])].add(info[0])
                pair_rows.append({
                    "info": info,
                    "records": records,
                    "owner_index": owner_index,
                    "link_index": link_index,
                    "owner_row": owner_row,
                    "link_row": link_row,
                    "owner_memory": owner_memory,
                    "link_memory": link_memory,
                })

        score = sum(local_hits.values()) + local_pair_count * 8
        if local_hits:
            function_rows.append({
                "info": info,
                "hits": local_hits,
                "score": score,
                "pair_count": local_pair_count,
                "records_count": len(records),
            })

    add("")
    add("OFFSET ACCESS COUNTS")
    for label, offsets in (("OWNER_HEAD", OWNER_HEAD_OFFSETS), ("FIELD_LINK", FIELD_LINK_OFFSETS)):
        for offset in offsets:
            counts = access_counts[(label, offset)]
            add(
                f"OFFSET_ACCESS label={label} offset=+0x{offset:X} "
                f"read={counts['READ']} write={counts['WRITE']} "
                f"functions={offset_function_counts[(label, offset)]}"
            )

    add("")
    add("TOP FUNCTIONS WITH EXACT OFFSET REFERENCES")
    function_rows.sort(key=lambda row: (row["score"], row["pair_count"], sum(row["hits"].values())), reverse=True)
    for row in function_rows[:MAX_FUNCTION_ROWS]:
        start, end, name = row["info"]
        hit_text = ",".join(
            f"{label}+0x{offset:X}:{count}"
            for (label, offset), count in sorted(row["hits"].items())
        )
        add(
            f"FUNCTION_SCORE start=0x{start:X} end=0x{end:X} name={name} "
            f"score={row['score']} pair_windows={row['pair_count']} hits=[{hit_text}]"
        )

    add("")
    add("DIRECT OWNER-HEAD TO FIELD-LINK REGISTER WINDOWS")
    add(
        f"PairWindowDefinition=owner load destination register equals later link-load base register; "
        f"distance<= {MAX_PAIR_DISTANCE} decoded instructions; this is a static candidate heuristic, not semantic proof"
    )
    add(f"DirectPairWindowCount={len(pair_rows)}")
    add("PAIR OFFSET MATRIX")
    for owner_offset in OWNER_HEAD_OFFSETS:
        for link_offset in FIELD_LINK_OFFSETS:
            key = (owner_offset, link_offset)
            add(
                f"PAIR_MATRIX owner_offset=+0x{owner_offset:X} link_offset=+0x{link_offset:X} "
                f"windows={pair_counts[key]} functions={len(pair_functions[key])}"
            )
    for pair in pair_rows[:MAX_PAIR_SAMPLES]:
        info = pair["info"]
        records = pair["records"]
        owner_row = pair["owner_row"]
        link_row = pair["link_row"]
        owner_offset = pair["owner_memory"]["offset"]
        link_offset = pair["link_memory"]["offset"]
        add(
            f"PAIR owner_offset=+0x{owner_offset:X} link_offset=+0x{link_offset:X} "
            f"owner_load=0x{owner_row['ea']:X} link_load=0x{link_row['ea']:X} "
            f"reg={owner_row['destination_name']} distance={pair['link_index']-pair['owner_index']}"
        )
        emit_function_window(
            info, records,
            pair["owner_index"] - 3,
            pair["link_index"] + 5,
            {owner_row["ea"], link_row["ea"]},
        )
    if len(pair_rows) > MAX_PAIR_SAMPLES:
        add(f"PAIR_WINDOWS_TRUNCATED shown={MAX_PAIR_SAMPLES} total={len(pair_rows)}")

    add("")
    add("SELF-BASED FFIELD LINK LOADS")
    add("These are exact load instructions whose destination register is also the memory base register.")
    add(f"SelfBasedLinkLoadCount={len(self_link_rows)}")
    for info, records, index, row, memory in self_link_rows:
        add(
            f"SELF_LINK offset=+0x{memory['offset']:X} ea=0x{row['ea']:X} "
            f"reg={row['destination_name']} instruction={row['disasm']}"
        )
        emit_function_window(info, records, index - 4, index + 5, {row["ea"]})
    if len(self_link_rows) >= MAX_SELF_LINK_SAMPLES:
        add(f"SELF_LINK_SAMPLES_CAPPED={MAX_SELF_LINK_SAMPLES}")

    add("")
    add("EXISTING IDA FUNCTION NAMES RELATED TO REFLECTION")
    related_names = []
    try:
        for ea, name in idautils.Names():
            lowered = str(name).lower()
            if not any(needle in lowered for needle in NAME_NEEDLES):
                continue
            info = function_info(int(ea))
            if info is None:
                continue
            related_names.append((int(ea), str(name), info))
    except Exception as exc:
        add(f"RELATED_NAME_ENUM_ERROR={type(exc).__name__}:{exc}")
    add(f"RelatedFunctionNameCount={len(related_names)}")
    for ea, name, info in related_names[:MAX_NAME_ROWS]:
        start, end, function_name = info
        add(f"RELATED_NAME ea=0x{ea:X} name={name} function_start=0x{start:X} function_name={function_name}")
    if len(related_names) > MAX_NAME_ROWS:
        add(f"RELATED_NAMES_TRUNCATED shown={MAX_NAME_ROWS} total={len(related_names)}")

    add("")
    add("SUMMARY")
    add(f"FunctionsEnumerated={len(function_starts)}")
    add(f"InstructionsDecoded={scanned_instructions}")
    add(f"FunctionScanErrors={scan_errors}")
    add(f"FunctionsWithCandidateOffsetReferences={len(function_rows)}")
    add(f"DirectOwnerToLinkRegisterWindows={len(pair_rows)}")
    add(f"SelfBasedFFieldLinkLoads={len(self_link_rows)}")
    add(f"ReportPath={OUTPUT}")
    add("IDB_MODIFIED=NO")
    add("FUNCTION_RENAMES=0")
    add("COMMENTS_ADDED=0")
    add("BYTES_PATCHED=0")
    add("TYPE_INFO_CHANGED=NO")
    add("PROCESS_ATTACHED=NO")
    add("LIVE_MEMORY_READ=NO")
    add("GAME_MEMORY_WRITTEN=NO")
    add("FPropertyLayoutValidated=NO")
    add("NATIVE_USE_STATUS=READ_ONLY_STATIC_IDA_SCAN_COMPLETE")


def main():
    try:
        run()
    except Exception as exc:
        add("NATIVE_USE_STATUS=FAILED")
        add(f"REASON={type(exc).__name__}: {exc}")
        add("TRACEBACK:")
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
    except Exception as exc:
        report_text += f"\nREPORT_WRITE_ERROR={type(exc).__name__}:{exc}\n"
    print(report_text, end="")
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


if __name__ == "__main__":
    main()
