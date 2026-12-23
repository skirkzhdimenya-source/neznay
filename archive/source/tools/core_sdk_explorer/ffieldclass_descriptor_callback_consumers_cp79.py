#!/usr/bin/env python3
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

try:
    import ida_funcs
    import ida_idaapi
    import ida_nalt
    import ida_segment
    import idautils
    import idc
    IDA_API_AVAILABLE = True
except Exception:
    ida_funcs = None
    ida_idaapi = None
    ida_nalt = None
    ida_segment = None
    idautils = None
    idc = None
    IDA_API_AVAILABLE = False

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

REPO = "skirkzhdimenya-source/neznay"
BRANCH = "main"
J_TXT_BLOB = "14e89f27bdb478bc3e0357b42366823d5b2cc785"

CONTRACT_PATH = "archive/docs/CP79_REGISTRATION_DESCRIPTOR_CALLBACK_CONSUMPTION_CONTRACT.md"
CONTRACT_BLOB = "0f50c56c0576ee65630b07ce172d0caa535cb003"

CP78_REPORT_PATH = (
    "archive/reports/probes/"
    "SilverPalace_FFieldClass_Register_Descriptor_Consumption_CP78_"
    "20261223_091657_63079.txt"
)
CP78_REPORT_BYTES = 29643
CP78_REPORT_GIT_BLOB = "d0db07eb2b4f04eae493aa9461813462450b3acc"
CP78_REPORT_LOCAL = Path("/tmp") / Path(CP78_REPORT_PATH).name
CP78_PRODUCER_BLOB = "1d79025e278474d8aa92231e76ac949eb910c899"

EXPECTED_INPUT_PATH = (
    "/Users/denisrazuvaev/Library/Containers/io.playcover.PlayCover/Applications/"
    "com.elementagames.silverpalace.apple.app/SilverPalaceClient"
)
EXPECTED_INPUT_SIZE = 223521760
EXPECTED_INPUT_SHA256 = "978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b"
EXPECTED_IMAGEBASE = 0x100000000

GLOBAL_NAMES = (
    "qword_10D21A500",
    "qword_10D21A508",
    "qword_10D21A840",
)
GLOBAL_ANCHOR_SITES = {
    "qword_10D21A500": 0x1012D977C,
    "qword_10D21A508": 0x1012D975C,
    "qword_10D21A840": 0x1012D97B0,
}
MAX_XREFS_PER_GLOBAL = 1024
MAX_UNIQUE_FUNCTIONS = 128
MAX_FUNCTION_INSTRUCTIONS = 4096
MAX_PSEUDOCODE_LINES = 1200

TAG = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S") + f"_{os.getpid()}"
TMP = Path("/tmp")
OUTPUT = TMP / f"SilverPalace_FFieldClass_Descriptor_Callback_Consumers_CP79_{TAG}.txt"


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
    return hashlib.sha1(
        b"blob " + str(len(data)).encode("ascii") + b"\0" + data
    ).hexdigest()


def find_gh() -> str | None:
    found = shutil.which("gh")
    if found:
        return found
    for candidate in ("/opt/homebrew/bin/gh", "/usr/local/bin/gh"):
        if Path(candidate).is_file():
            return candidate
    return None


def read_cp78_report() -> tuple[str, dict]:
    source = str(CP78_REPORT_LOCAL)
    if CP78_REPORT_LOCAL.is_file():
        raw = CP78_REPORT_LOCAL.read_bytes()
    else:
        gh = find_gh()
        if not gh:
            fail("CP78 report is absent from /tmp and GitHub CLI is unavailable")
        process = subprocess.run(
            [
                gh, "api", "-H", "Accept: application/vnd.github.raw",
                f"repos/{REPO}/contents/{CP78_REPORT_PATH}?ref={BRANCH}",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        if process.returncode:
            error = process.stderr.decode("utf-8", "replace")[-1000:]
            fail(f"CP78 report fetch failed: {error}")
        raw = process.stdout
        source = f"github:{CP78_REPORT_PATH}@{BRANCH}"

    if len(raw) != CP78_REPORT_BYTES:
        fail(f"CP78 report byte-count mismatch: {len(raw)}")
    blob = git_blob_sha(raw)
    if blob != CP78_REPORT_GIT_BLOB:
        fail(f"CP78 report Git-blob mismatch: {blob}")
    try:
        text = raw.decode("utf-8", "strict")
    except UnicodeDecodeError as exc:
        fail(f"CP78 report is not strict UTF-8: {exc}")

    return text, {
        "source": source,
        "bytes": len(raw),
        "sha256": sha256_bytes(raw),
        "git_blob": blob,
    }


def one_value(lines: list[str], prefix: str) -> str:
    values = [line[len(prefix):] for line in lines if line.startswith(prefix)]
    if len(values) != 1:
        fail(f"Expected exactly one {prefix!r}; found {len(values)}")
    return values[0]


def validate_cp78(text: str) -> dict:
    lines = text.splitlines()
    required = (
        "CP78_STATUS=COMPLETE",
        "TRANSFER_TARGETS_FROM_CP77=7",
        "DIRECT_CALL_TARGETS_FROM_CP77=2",
        "FUNCTIONS_INSPECTED=9",
        "DIRECT_CALL_SITES_VERIFIED=2",
        "IDB_MODIFIED=NO",
        "RENAMES=0 COMMENTS=0 PATCHES=0 TYPES=0 ENUMS=0 STRUCTURES=0 SEGMENTS=0 FLAGS=0 FUNCTIONS_CREATED=0 XREFS_CREATED=0 DATA_ITEMS_CREATED=0",
        "CONSTRUCTFN_IDENTIFIED=NO",
        "FPropertyLayoutValidated=NO",
        "STAGE_2=OPEN",
        "STAGE_3_UFUNCTION=BLOCKED",
    )
    for item in required:
        if item not in lines:
            fail(f"CP78 required summary item missing: {item}")

    if not any(
        "STR             X5, [X0,#0x30]" in line
        for line in lines
    ):
        fail("CP78 live disassembly does not contain the X5 -> [X0+0x30] store")
    if not any(
        "*(_QWORD *)(a1 + 48) = a6;" in line
        for line in lines
    ):
        fail("CP78 pseudocode does not contain the matching a1+48 = a6 store")

    return {
        "input_path": one_value(lines, "IDA_INPUT_PATH="),
        "input_size": int(one_value(lines, "IDA_INPUT_SIZE=")),
        "input_sha256": one_value(lines, "IDA_INPUT_SHA256="),
        "imagebase": int(one_value(lines, "IDA_IMAGEBASE="), 16),
    }


def input_identity() -> dict:
    path = Path(ida_nalt.get_input_file_path())
    if not path.is_file():
        fail(f"IDA input path is not a readable file: {path}")

    real_path = os.path.realpath(str(path))
    size = path.stat().st_size
    digest = sha256_file(path)
    imagebase = int(ida_nalt.get_imagebase())

    if real_path != os.path.realpath(EXPECTED_INPUT_PATH):
        fail(f"IDA input path mismatch: {real_path}")
    if size != EXPECTED_INPUT_SIZE or digest != EXPECTED_INPUT_SHA256:
        fail(f"IDA input file identity mismatch: size={size} sha256={digest}")
    if imagebase != EXPECTED_IMAGEBASE:
        fail(f"IDA imagebase mismatch: 0x{imagebase:X}")

    return {
        "path": real_path,
        "size": size,
        "sha256": digest,
        "imagebase": imagebase,
    }


def segment_info(ea: int) -> dict | None:
    segment = ida_segment.getseg(int(ea))
    if segment is None:
        return None
    permissions = int(segment.perm)
    return {
        "name": idc.get_segm_name(int(ea)) or "UNKNOWN",
        "start": int(segment.start_ea),
        "end": int(segment.end_ea),
        "permissions": permissions,
        "executable": bool(permissions & 0x4),
    }


def resolve_global(name: str) -> dict:
    ea = int(idc.get_name_ea_simple(name))
    badaddr = int(getattr(ida_idaapi, "BADADDR", 0xFFFFFFFFFFFFFFFF))
    if ea == badaddr or ea < 0:
        fail(f"Required IDA name is not resolved: {name}")
    actual_name = idc.get_name(ea) or ""
    if actual_name != name:
        fail(f"IDA name resolution mismatch: requested={name} actual={actual_name}")

    anchor_site = GLOBAL_ANCHOR_SITES[name]
    anchor_mnemonic = (idc.print_insn_mnem(anchor_site) or "").upper()
    if anchor_mnemonic != "ADRL":
        fail(f"CP78 anchor mnemonic mismatch for {name}: {anchor_mnemonic}")
    anchor_target = int(idc.get_operand_value(anchor_site, 1))
    if anchor_target != ea:
        fail(
            f"CP78 anchor target mismatch for {name}: "
            f"site=0x{anchor_site:X} target=0x{anchor_target:X} expected=0x{ea:X}"
        )

    return {
        "name": name,
        "ea": ea,
        "anchor_site": anchor_site,
        "segment": segment_info(ea),
    }


def function_info(ea: int) -> dict | None:
    try:
        func = ida_funcs.get_func(int(ea))
    except Exception:
        func = None
    if func is None:
        return None

    start = int(func.start_ea)
    end = int(func.end_ea)
    if end <= start:
        return None

    try:
        name = idc.get_func_name(start) or idc.get_name(start) or "UNKNOWN"
    except Exception:
        name = "NAME_UNAVAILABLE"

    return {
        "start": start,
        "end": end,
        "size": end - start,
        "name": name,
        "segment": segment_info(start),
    }


def collect_xrefs(global_info: dict) -> tuple[list[dict], bool]:
    ea = global_info["ea"]
    try:
        refs = list(idautils.XrefsTo(ea, 0))
    except Exception as exc:
        fail(f"XrefsTo failed for {global_info['name']}: {type(exc).__name__}: {exc}")

    truncated = len(refs) > MAX_XREFS_PER_GLOBAL
    rows = []
    for ref in refs[:MAX_XREFS_PER_GLOBAL]:
        source = int(getattr(ref, "frm", -1))
        target = int(getattr(ref, "to", ea))
        xref_type = int(getattr(ref, "type", -1))
        try:
            type_name = str(idautils.XrefTypeName(xref_type))
        except Exception:
            type_name = "UNKNOWN"

        owner = function_info(source)
        try:
            mnemonic = idc.print_insn_mnem(source) or ""
        except Exception:
            mnemonic = ""
        try:
            disasm = idc.generate_disasm_line(source, 0) or ""
        except Exception:
            disasm = ""

        rows.append({
            "source": source,
            "target": target,
            "xref_type": xref_type,
            "xref_type_name": type_name,
            "mnemonic": mnemonic,
            "disasm": disasm,
            "source_segment": segment_info(source),
            "owner": owner,
        })

    rows.sort(key=lambda x: (x["source"], x["xref_type"], x["target"]))
    return rows, truncated


def instruction_rows(func: object) -> tuple[list[dict], str, int]:
    rows = []
    try:
        all_items = [
            int(ea) for ea in idautils.FuncItems(int(func.start_ea))
            if int(func.start_ea) <= int(ea) < int(func.end_ea)
        ]
    except Exception as exc:
        return [], f"ENUMERATION_ERROR:{type(exc).__name__}:{exc}", 0

    truncated = len(all_items) > MAX_FUNCTION_INSTRUCTIONS
    for ea in all_items[:MAX_FUNCTION_INSTRUCTIONS]:
        try:
            mnemonic = idc.print_insn_mnem(ea) or "UNKNOWN"
            disasm = idc.generate_disasm_line(ea, 0) or ""
            size = int(idc.get_item_size(ea) or 0)
            rows.append({
                "ea": ea,
                "mnemonic": mnemonic,
                "disasm": disasm,
                "size": size,
            })
        except Exception as exc:
            rows.append({
                "ea": ea,
                "mnemonic": "DECODE_ERROR",
                "disasm": f"<{type(exc).__name__}: {exc}>",
                "size": 0,
            })

    errors = sum(
        item["mnemonic"] == "DECODE_ERROR" or item["size"] <= 0
        for item in rows
    )
    if errors:
        status = "DECODE_ERRORS"
    elif truncated:
        status = "TRUNCATED_INSTRUCTION_LIMIT"
    elif not rows:
        status = "EMPTY_FUNCTION"
    else:
        status = "OK"
    return rows, status, len(all_items)


def decompile_function(ea: int) -> tuple[list[str], str]:
    if ida_hexrays is None:
        return [], "HEX_RAYS_UNAVAILABLE"
    try:
        if hasattr(ida_hexrays, "init_hexrays_plugin"):
            try:
                ida_hexrays.init_hexrays_plugin()
            except Exception:
                pass
        cfunc = ida_hexrays.decompile(int(ea))
        if cfunc is None:
            return [], "DECOMPILE_RETURNED_NONE"

        rows = str(cfunc).splitlines()
        status = "OK"
        if len(rows) > MAX_PSEUDOCODE_LINES:
            rows = rows[:MAX_PSEUDOCODE_LINES]
            status = "TRUNCATED_PSEUDOCODE_LIMIT"
        return rows, status
    except Exception as exc:
        return [], f"ERROR_{type(exc).__name__}:{exc}"


OFFSET_30_RE = re.compile(
    r"\[[^\]]+,\s*#(?:0X)?(?:30|48)\s*(?:\]|,)",
    re.IGNORECASE,
)


def function_findings(rows: list[dict]) -> dict:
    offset_30 = [
        row for row in rows
        if OFFSET_30_RE.search(row["disasm"])
    ]
    indirect = [
        row for row in rows
        if row["mnemonic"].upper() in ("BR", "BLR")
    ]
    return {
        "offset_30": offset_30,
        "indirect": indirect,
        "both_cooccur": bool(offset_30 and indirect),
    }


def format_global(lines: list[str], global_info: dict,
                  refs: list[dict], truncated: bool) -> None:
    segment = global_info["segment"]
    if segment is None:
        segment_text = "NONE"
    else:
        segment_text = (
            f"{segment['name']} start=0x{segment['start']:X} "
            f"end=0x{segment['end']:X} perm=0x{segment['permissions']:X} "
            f"executable={'YES' if segment['executable'] else 'NO'}"
        )

    lines.extend([
        "",
        f"GLOBAL name={global_info['name']} ea=0x{global_info['ea']:X} "
        f"anchor_site=0x{global_info['anchor_site']:X}",
        f"  SEGMENT={segment_text}",
        f"  XREFS_RETURNED={len(refs)}",
        f"  XREFS_TRUNCATED={'YES' if truncated else 'NO'}",
    ])

    for row in refs:
        owner = row["owner"]
        if owner is None:
            owner_text = "NONE"
        else:
            owner_text = (
                f"{owner['name']} start=0x{owner['start']:X} "
                f"end=0x{owner['end']:X}"
            )
        source_seg = row["source_segment"]
        source_seg_name = "NONE" if source_seg is None else source_seg["name"]
        lines.append(
            f"  XREF source=0x{row['source']:X} target=0x{row['target']:X} "
            f"type={row['xref_type_name']} type_code={row['xref_type']} "
            f"mnemonic={row['mnemonic']} segment={source_seg_name} "
            f"owner={owner_text}"
        )
        lines.append(f"    DISASM={row['disasm'] or '<no-disassembly>'}")


def format_function(lines: list[str], start: int,
                    info: dict, refs_for_function: list[dict]) -> dict:
    func = ida_funcs.get_func(start)
    rows, disasm_status, total_items = instruction_rows(func)
    pseudocode, decompile_status = decompile_function(start)
    findings = function_findings(rows)

    lines.extend([
        "",
        f"FUNCTION name={info['name']} start=0x{info['start']:X} "
        f"end=0x{info['end']:X} size=0x{info['size']:X}",
        f"  SEGMENT={info['segment']['name'] if info['segment'] else 'NONE'}",
        f"  DISASSEMBLY_STATUS={disasm_status}",
        f"  INSTRUCTIONS_TOTAL={total_items}",
        f"  INSTRUCTIONS_EMITTED={len(rows)}",
        f"  DECOMPILATION_STATUS={decompile_status}",
        f"  GLOBAL_XREFS_IN_FUNCTION={len(refs_for_function)}",
        f"  OFFSET_0X30_MEMORY_OPERANDS={len(findings['offset_30'])}",
        f"  INDIRECT_BR_OR_BLR={len(findings['indirect'])}",
        f"  OFFSET_0X30_AND_INDIRECT_BRANCH_CO_OCCUR={'YES' if findings['both_cooccur'] else 'NO'}",
        "  COMPLETE_DISASSEMBLY_BEGIN",
    ])

    for row in rows:
        lines.append(
            f"  INS ea=0x{row['ea']:X} size=0x{row['size']:X} "
            f"mnemonic={row['mnemonic']} text={row['disasm']}"
        )
    lines.append("  COMPLETE_DISASSEMBLY_END")

    for row in findings["offset_30"]:
        lines.append(
            f"  OFFSET_0X30 ea=0x{row['ea']:X} text={row['disasm']}"
        )
    for row in findings["indirect"]:
        lines.append(
            f"  INDIRECT ea=0x{row['ea']:X} text={row['disasm']}"
        )

    if pseudocode:
        lines.append("  PSEUDOCODE_BEGIN")
        lines.extend("  " + item for item in pseudocode)
        lines.append("  PSEUDOCODE_END")

    return {
        "disassembly_status": disasm_status,
        "decompilation_status": decompile_status,
        "total_instructions": total_items,
        "emitted_instructions": len(rows),
        "offset_30": len(findings["offset_30"]),
        "indirect": len(findings["indirect"]),
        "both_cooccur": findings["both_cooccur"],
    }


def run_probe() -> tuple[str, dict]:
    if not IDA_API_AVAILABLE:
        fail("IDA Python APIs are unavailable; run from the existing SilverPalaceClient IDA database")

    cp78_text, cp78_meta = read_cp78_report()
    parsed_input = validate_cp78(cp78_text)
    identity = input_identity()

    if os.path.realpath(parsed_input["input_path"]) != identity["path"]:
        fail("IDA input path differs from CP78 report")
    if parsed_input["input_size"] != identity["size"]:
        fail("IDA input size differs from CP78 report")
    if parsed_input["input_sha256"] != identity["sha256"]:
        fail("IDA input SHA-256 differs from CP78 report")
    if parsed_input["imagebase"] != identity["imagebase"]:
        fail("IDA imagebase differs from CP78 report")

    globals_info = [resolve_global(name) for name in GLOBAL_NAMES]
    refs_by_global = {}
    global_truncation = {}
    all_function_refs = {}

    for global_info in globals_info:
        if global_info["segment"] is None:
            fail(f"Required registry global has no segment: {global_info['name']}")
        refs, truncated = collect_xrefs(global_info)
        if not refs:
            fail(f"Expected at least one xref to CP78-confirmed global {global_info['name']}")
        if not any(row["source"] == global_info["anchor_site"] for row in refs):
            fail(
                f"CP78 anchor xref missing for {global_info['name']} "
                f"at 0x{global_info['anchor_site']:X}"
            )
        refs_by_global[global_info["name"]] = refs
        global_truncation[global_info["name"]] = truncated

        for row in refs:
            owner = row["owner"]
            if owner is None:
                continue
            start = owner["start"]
            entry = all_function_refs.setdefault(start, {
                "info": owner,
                "refs": [],
            })
            entry["refs"].append({
                "global": global_info["name"],
                "source": row["source"],
                "type": row["xref_type_name"],
                "disasm": row["disasm"],
            })

    sorted_starts = sorted(all_function_refs)
    functions_truncated = len(sorted_starts) > MAX_UNIQUE_FUNCTIONS
    selected_starts = sorted_starts[:MAX_UNIQUE_FUNCTIONS]

    function_results = {}

    lines = [
        "SILVER PALACE FFIELDCLASS DESCRIPTOR CALLBACK CONSUMERS — CP79",
        f"CP79_TAG={TAG}",
        f"CONTRACT_PATH={CONTRACT_PATH}",
        f"CONTRACT_BLOB={CONTRACT_BLOB}",
        f"CP78_REPORT_PATH={CP78_REPORT_PATH}",
        f"CP78_REPORT_SOURCE={cp78_meta['source']}",
        f"CP78_REPORT_BYTES={cp78_meta['bytes']}",
        f"CP78_REPORT_SHA256={cp78_meta['sha256']}",
        f"CP78_REPORT_GIT_BLOB={cp78_meta['git_blob']}",
        f"CP78_PRODUCER_SOURCE_BLOB={CP78_PRODUCER_BLOB}",
        f"IDA_INPUT_PATH={identity['path']}",
        f"IDA_INPUT_SIZE={identity['size']}",
        f"IDA_INPUT_SHA256={identity['sha256']}",
        f"IDA_IMAGEBASE=0x{identity['imagebase']:X}",
        "IDA_READ_ONLY=YES",
        "",
        "A. REGISTRY GLOBALS AND THEIR XREFS",
    ]

    for global_info in globals_info:
        format_global(
            lines,
            global_info,
            refs_by_global[global_info["name"]],
            global_truncation[global_info["name"]],
        )

    lines.extend([
        "",
        "B. UNIQUE XREF-OWNER FUNCTION BODIES",
        f"UNIQUE_OWNER_FUNCTIONS={len(all_function_refs)}",
        f"OWNER_FUNCTIONS_INSPECTED={len(selected_starts)}",
        f"OWNER_FUNCTION_LIST_TRUNCATED={'YES' if functions_truncated else 'NO'}",
    ])

    total_offset_30 = 0
    total_indirect = 0
    cooccur_functions = 0
    incomplete_functions = 0

    for start in selected_starts:
        entry = all_function_refs[start]
        info = entry["info"]
        refs = entry["refs"]
        stats = format_function(lines, start, info, refs)
        function_results[start] = stats
        total_offset_30 += stats["offset_30"]
        total_indirect += stats["indirect"]
        cooccur_functions += int(stats["both_cooccur"])
        if stats["disassembly_status"] != "OK":
            incomplete_functions += 1

    xref_total = sum(len(items) for items in refs_by_global.values())
    xref_truncated = any(global_truncation.values())
    status = "COMPLETE"
    if xref_truncated or functions_truncated or incomplete_functions:
        status = "PARTIAL"

    lines.extend([
        "",
        "FINAL SUMMARY",
        f"CP79_STATUS={status}",
        f"GLOBALS_INSPECTED={len(globals_info)}",
        f"GLOBAL_XREFS_TOTAL={xref_total}",
        f"UNIQUE_OWNER_FUNCTIONS={len(all_function_refs)}",
        f"OWNER_FUNCTIONS_INSPECTED={len(selected_starts)}",
        f"OWNER_FUNCTIONS_WITH_DECODE_ERRORS_OR_TRUNCATION={incomplete_functions}",
        f"OFFSET_0X30_MEMORY_OPERANDS={total_offset_30}",
        f"INDIRECT_BR_OR_BLR={total_indirect}",
        f"FUNCTIONS_WITH_BOTH_PATTERNS={cooccur_functions}",
        "DATA_FLOW_FROM_OFFSET_0X30_TO_INDIRECT_BRANCH=NOT_ESTABLISHED_BY_THIS_INVENTORY",
        "IDB_MODIFIED=NO",
        "RENAMES=0 COMMENTS=0 PATCHES=0 TYPES=0 ENUMS=0 STRUCTURES=0 SEGMENTS=0 FLAGS=0 FUNCTIONS_CREATED=0 XREFS_CREATED=0 DATA_ITEMS_CREATED=0",
        "CORE_READ=NO SQLITE_READ=NO LIVE_PROCESS_ACCESS=NO DEBUGGER_USED=NO FRIDA_USED=NO GAME_MEMORY_WRITTEN=NO",
        "CONSTRUCTFN_IDENTIFIED=NO",
        "FPropertyLayoutValidated=NO",
        "STAGE_2=OPEN",
        "STAGE_3_UFUNCTION=BLOCKED",
    ])

    report = "\n".join(lines) + "\n"
    stats = {
        "status": status,
        "globals": len(globals_info),
        "xrefs": xref_total,
        "functions": len(selected_starts),
        "offset_30": total_offset_30,
        "indirect": total_indirect,
        "cooccur": cooccur_functions,
    }
    return report, stats


def gh_call(gh: str, args: list[str], input_data: bytes | None = None,
            check: bool = True) -> tuple[int, bytes, str]:
    process = subprocess.run(
        [gh] + args,
        input=input_data,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    stdout = process.stdout
    stderr = process.stderr.decode("utf-8", "replace")
    if check and process.returncode:
        fail(f"gh command failed ({process.returncode}): {stderr[-1200:]}")
    return process.returncode, stdout, stderr


def archive_report(data: bytes) -> dict:
    gh = find_gh()
    if not gh:
        return {"status": "SKIPPED_GH_NOT_FOUND"}

    try:
        rc, _, error = gh_call(gh, ["auth", "status"], check=False)
        if rc:
            fail("GitHub CLI authentication unavailable: " + error[-1200:])

        _, root_raw, _ = gh_call(gh, ["api", f"repos/{REPO}/contents?ref={BRANCH}"])
        root = json.loads(root_raw)
        root_snapshot = {
            "names": sorted(item.get("name", "") for item in root),
            "file_blobs": sorted(
                (item.get("name", ""), item.get("sha", ""))
                for item in root if item.get("type") == "file"
            ),
        }

        _, j_raw, _ = gh_call(gh, ["api", f"repos/{REPO}/contents/j.txt?ref={BRANCH}"])
        j_item = json.loads(j_raw)
        if j_item.get("sha") != J_TXT_BLOB:
            fail(f"j.txt blob changed: {j_item.get('sha')}")

        relative_path = "archive/reports/probes/" + OUTPUT.name
        endpoint = f"repos/{REPO}/contents/{relative_path}"
        exists_rc, existing_raw, exists_error = gh_call(
            gh, ["api", endpoint + "?ref=" + BRANCH], check=False
        )
        expected_blob = git_blob_sha(data)

        if exists_rc == 0:
            existing = json.loads(existing_raw)
            if existing.get("sha") != expected_blob:
                fail("Refusing to overwrite an existing CP79 report path")
            _, readback, _ = gh_call(gh, [
                "api", "-H", "Accept: application/vnd.github.raw",
                endpoint + "?ref=" + BRANCH,
            ])
            if readback != data:
                fail("Existing CP79 archive bytes differ")
            archive_status = "ALREADY_PRESENT_VERIFIED"
            commit = "ALREADY_PRESENT"
            blob = expected_blob
        else:
            if "404" not in exists_error:
                fail("CP79 archive existence check failed: " + exists_error[-1200:])
            payload = {
                "message": f"Archive Silver Palace CP79 {OUTPUT.name}",
                "content": base64.b64encode(data).decode("ascii"),
                "branch": BRANCH,
            }
            _, uploaded_raw, _ = gh_call(
                gh,
                ["api", "--method", "PUT", endpoint, "--input", "-"],
                input_data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
            )
            uploaded = json.loads(uploaded_raw)
            blob = uploaded.get("content", {}).get("sha")
            if blob != expected_blob:
                fail(f"CP79 uploaded Git blob mismatch: {blob}")
            _, readback, _ = gh_call(gh, [
                "api", "-H", "Accept: application/vnd.github.raw",
                endpoint + "?ref=" + BRANCH,
            ])
            if readback != data:
                fail("CP79 byte-identical archive readback failed")
            commit = uploaded.get("commit", {}).get("sha")
            archive_status = "UPLOADED_AND_VERIFIED"

        _, tree_raw, _ = gh_call(
            gh, ["api", f"repos/{REPO}/git/trees/{BRANCH}?recursive=1"]
        )
        tree = json.loads(tree_raw)
        if tree.get("truncated") is not False:
            fail("Repository recursive tree is truncated or missing flag")
        if not any(item.get("path") == relative_path for item in tree.get("tree", [])):
            fail("CP79 report is absent from recursive tree")

        _, root_after_raw, _ = gh_call(
            gh, ["api", f"repos/{REPO}/contents?ref={BRANCH}"]
        )
        root_after_items = json.loads(root_after_raw)
        root_after_names = sorted(item.get("name", "") for item in root_after_items)
        root_after_file_blobs = sorted(
            (item.get("name", ""), item.get("sha", ""))
            for item in root_after_items if item.get("type") == "file"
        )
        _, j_after_raw, _ = gh_call(
            gh, ["api", f"repos/{REPO}/contents/j.txt?ref={BRANCH}"]
        )
        j_after = json.loads(j_after_raw)
        if root_after_names != root_snapshot["names"]:
            fail("Repository root entry names changed during CP79 archive")
        if root_after_file_blobs != root_snapshot["file_blobs"]:
            fail("A root-level file blob changed during CP79 archive")
        if j_after.get("sha") != J_TXT_BLOB:
            fail("j.txt blob changed during CP79 archive")

        return {
            "status": archive_status,
            "path": relative_path,
            "commit": commit,
            "blob": blob,
            "bytes": len(data),
            "sha256": sha256_bytes(data),
            "tree_entries": len(tree.get("tree", [])),
            "root_entries_unchanged": "YES",
            "j_txt_blob": j_after.get("sha"),
        }
    except Exception as exc:
        return {"status": "FAILED", "error": f"{type(exc).__name__}: {exc}"}


def copy_clipboard(data: str) -> str:
    try:
        process = subprocess.run(
            ["pbcopy"],
            input=data.encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        return "OK" if process.returncode == 0 else f"ERROR_EXIT_{process.returncode}"
    except Exception as exc:
        return f"ERROR_{type(exc).__name__}"


def finalize(report_text: str) -> dict:
    if OUTPUT.exists():
        fail(f"Refusing to overwrite existing CP79 output: {OUTPUT}")
    data = report_text.encode("utf-8")
    with OUTPUT.open("xb") as handle:
        handle.write(data)
    clipboard = copy_clipboard(report_text)
    archive = archive_report(data)
    return {"archive": archive, "clipboard": clipboard}


def failure_report(exc: Exception) -> str:
    return "\n".join([
        "SILVER PALACE FFIELDCLASS DESCRIPTOR CALLBACK CONSUMERS — CP79 FAILURE",
        f"CP79_TAG={TAG}",
        f"CONTRACT_PATH={CONTRACT_PATH}",
        f"CONTRACT_BLOB={CONTRACT_BLOB}",
        f"CP78_REPORT_PATH={CP78_REPORT_PATH}",
        f"FAILURE={type(exc).__name__}: {exc}",
        "IDA_READ_ONLY=YES",
        "CONSTRUCTFN_IDENTIFIED=NO",
        "FPropertyLayoutValidated=NO",
        "STAGE_2=OPEN",
        "STAGE_3_UFUNCTION=BLOCKED",
        "",
    ])


def main() -> None:
    try:
        report, stats = run_probe()
        final = finalize(report)
        print(
            f"CP79 completed: status={stats['status']} "
            f"globals={stats['globals']} xrefs={stats['xrefs']} "
            f"functions={stats['functions']} offset30={stats['offset_30']} "
            f"indirect={stats['indirect']} cooccur={stats['cooccur']} "
            f"report={OUTPUT.name} archive={final['archive'].get('status')}",
            flush=True,
        )
    except Exception as exc:
        try:
            final = finalize(failure_report(exc))
            archive_status = final["archive"].get("status", "UNKNOWN")
        except Exception as final_exc:
            archive_status = f"FINALIZATION_ERROR_{type(final_exc).__name__}"
        print(
            f"CP79 failed: {type(exc).__name__}: {exc}; report={archive_status}",
            flush=True,
        )


if __name__ == "__main__":
    main()
