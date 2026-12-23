#!/usr/bin/env python3
from __future__ import annotations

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
    import ida_nalt
    import ida_segment
    import idautils
    import idc
    IDA_API_AVAILABLE = True
except Exception:
    ida_funcs = None
    ida_nalt = None
    ida_segment = None
    idautils = None
    idc = None
    IDA_API_AVAILABLE = False

try:
    import ida_hexrays
except Exception:
    ida_hexrays = None

# CP78 input contract, established from the actual CP77 producer and archived run:
# report bytes=183554; Git blob=c628dec75007983065035ddc8c4024a05e53d310.
# CP77 producer source blob=a1d40c03b3be29549e2be86638d2eff880a65bc5.
# Read only CP77 sections B/C/D and its COMPLETE summary. Do not read CP75/CP76,
# core, SQLite, or live process. Inspect only CP77-recorded transfer destinations,
# the two CP77-recorded direct-call targets, and those direct-call source windows.
# No target role is inferred from a symbol name; all bodies and raw instructions
# are reported for later review.

REPO = "skirkzhdimenya-source/neznay"
BRANCH = "main"
J_TXT_BLOB = "14e89f27bdb478bc3e0357b42366823d5b2cc785"

CP77_REPORT_PATH = (
    "archive/reports/probes/"
    "SilverPalace_FFieldClass_Registration_Callback_Flow_CP77_"
    "20261223_090620_63079.txt"
)
CP77_REPORT_BYTES = 183554
CP77_REPORT_GIT_BLOB = "c628dec75007983065035ddc8c4024a05e53d310"
CP77_REPORT_LOCAL = Path("/tmp") / Path(CP77_REPORT_PATH).name
CP77_PRODUCER_BLOB = "a1d40c03b3be29549e2be86638d2eff880a65bc5"

EXPECTED_INPUT_PATH = (
    "/Users/denisrazuvaev/Library/Containers/io.playcover.PlayCover/Applications/"
    "com.elementagames.silverpalace.apple.app/SilverPalaceClient"
)
EXPECTED_INPUT_SIZE = 223521760
EXPECTED_INPUT_SHA256 = "978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b"
EXPECTED_IMAGEBASE = 0x100000000

MAX_FUNCTION_INSTRUCTIONS = 4096
MAX_PSEUDOCODE_LINES = 500
CALLSITE_CONTEXT_INSTRUCTIONS = 12

TAG = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S") + f"_{os.getpid()}"
TMP = Path("/tmp")
OUTPUT = TMP / f"SilverPalace_FFieldClass_Register_Descriptor_Consumption_CP78_{TAG}.txt"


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
    header = b"blob " + str(len(data)).encode("ascii") + b"\0"
    return hashlib.sha1(header + data).hexdigest()


def find_gh() -> str | None:
    found = shutil.which("gh")
    if found:
        return found
    for candidate in ("/opt/homebrew/bin/gh", "/usr/local/bin/gh"):
        if Path(candidate).is_file():
            return candidate
    return None


def read_cp77_report() -> tuple[str, dict]:
    source = str(CP77_REPORT_LOCAL)
    if CP77_REPORT_LOCAL.is_file():
        raw = CP77_REPORT_LOCAL.read_bytes()
    else:
        gh = find_gh()
        if not gh:
            fail("CP77 report is absent from /tmp and GitHub CLI is unavailable")
        process = subprocess.run(
            [
                gh, "api", "-H", "Accept: application/vnd.github.raw",
                f"repos/{REPO}/contents/{CP77_REPORT_PATH}?ref={BRANCH}",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        if process.returncode:
            error = process.stderr.decode("utf-8", "replace")[-1000:]
            fail(f"CP77 report fetch failed: {error}")
        raw = process.stdout
        source = f"github:{CP77_REPORT_PATH}@{BRANCH}"

    if len(raw) != CP77_REPORT_BYTES:
        fail(f"CP77 report byte-count mismatch: {len(raw)}")
    blob = git_blob_sha(raw)
    if blob != CP77_REPORT_GIT_BLOB:
        fail(f"CP77 report Git-blob mismatch: {blob}")
    try:
        text = raw.decode("utf-8", "strict")
    except UnicodeDecodeError as exc:
        fail(f"CP77 report is not strict UTF-8: {exc}")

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


def parse_cp77(text: str) -> dict:
    lines = text.splitlines()
    required = (
        "CP77_STATUS=COMPLETE",
        "CP76_REPORT_HASH_MATCH=YES",
        "CP75_REPORT_HASH_MATCH=YES",
        "IDA_INPUT_IDENTITY_MATCH=YES",
        "TARGETS_TOTAL=31",
        "XREFS_TOTAL=39",
        "XREFS_ADRL_X5=37",
        "XREFS_REGISTRATION_TAIL=25",
        "XREFS_STATIC_INIT=12",
        "XREFS_DIRECT_CALL=2",
        "OWNER_FUNCTIONS_TOTAL=38",
        "OWNER_FUNCTION_ERRORS_OR_TRUNCATIONS=0",
        "DIRECT_TRANSFER_ROWS_TOTAL=85",
        "DIRECT_TRANSFER_TARGETS_UNIQUE=7",
        "TRANSFER_TARGETS_EXECUTABLE_SEGMENT=7",
        "TRANSFER_TARGETS_EXACT_FUNCTION_START=7",
        "TRANSFER_TARGETS_INSIDE_FUNCTION=0",
        "TRANSFER_TARGETS_WITHOUT_FUNCTION=0",
        "IDB_MODIFIED=NO",
    )
    for item in required:
        if item not in lines:
            fail(f"CP77 required summary item missing: {item}")

    input_path = one_value(lines, "IDA_INPUT_PATH=")
    input_size = int(one_value(lines, "IDA_INPUT_SIZE="))
    input_sha = one_value(lines, "IDA_INPUT_SHA256=")
    imagebase = int(one_value(lines, "IDA_IMAGEBASE="), 16)

    xref_re = re.compile(
        r"^XREF target_class=(\S+) target_ea=(0x[0-9A-Fa-f]+) "
        r"from=(0x[0-9A-Fa-f]+) type=(\S+) group=(\S+)$"
    )
    owner_re = re.compile(
        r"^\s+LIVE_OWNER=(\S+) start=(0x[0-9A-Fa-f]+) end=(0x[0-9A-Fa-f]+)$"
    )
    direct_calls = []
    for index, line in enumerate(lines):
        match = xref_re.match(line)
        if not match or match.group(5) != "DIRECT_CALL":
            continue
        block_end = next(
            (j for j in range(index + 1, len(lines))
             if lines[j].startswith("XREF target_class=")
             or lines[j] == "C. COMPLETE XREF-OWNER FUNCTION BODIES"),
            len(lines),
        )
        block = lines[index + 1:block_end]
        owner_match = next((owner_re.match(x) for x in block if owner_re.match(x)), None)
        if not owner_match:
            fail(f"CP77 direct-call owner missing for {match.group(1)}")
        direct_calls.append({
            "class": match.group(1),
            "target": int(match.group(2), 16),
            "site": int(match.group(3), 16),
            "xref_type": match.group(4),
            "owner_name": owner_match.group(1),
            "owner_start": int(owner_match.group(2), 16),
            "owner_end": int(owner_match.group(3), 16),
        })

    if len(direct_calls) != 2:
        fail(f"Expected two CP77 direct-call rows, parsed {len(direct_calls)}")
    if {x["class"] for x in direct_calls} != {"Int64Property", "SetProperty"}:
        fail("CP77 direct-call classes differ from the observed Int64Property/SetProperty pair")
    if len({x["target"] for x in direct_calls}) != 2:
        fail("CP77 direct-call target EAs are not unique")
    if {x["xref_type"] for x in direct_calls} != {"Code_Near_Call"}:
        fail("CP77 direct-call xref types are not both Code_Near_Call")

    transfer_re = re.compile(
        r"^TRANSFER xref_class=(\S+) xref_from=(0x[0-9A-Fa-f]+) "
        r"owner=(0x[0-9A-Fa-f]+) site=(0x[0-9A-Fa-f]+) "
        r"mnemonic=(\S+) target=(0x[0-9A-Fa-f]+) relation=(\S+)$"
    )
    target_function_re = re.compile(
        r"^\s+TARGET_FUNCTION=(.*?) start=(0x[0-9A-Fa-f]+) "
        r"end=(0x[0-9A-Fa-f]+) relation=(\S+)$"
    )
    transfer_targets = {}
    transfer_rows = []
    for index, line in enumerate(lines):
        match = transfer_re.match(line)
        if not match:
            continue
        target_ea = int(match.group(6), 16)
        fn_match = None
        for candidate in lines[index + 1:index + 4]:
            fn_match = target_function_re.match(candidate)
            if fn_match:
                break
        if not fn_match:
            fail(f"CP77 target function metadata missing for 0x{target_ea:X}")
        if fn_match.group(4) != "EXACT_FUNCTION_START":
            fail(f"CP77 target is not an exact function start: 0x{target_ea:X}")
        info = {
            "ea": target_ea,
            "name": fn_match.group(1),
            "start": int(fn_match.group(2), 16),
            "end": int(fn_match.group(3), 16),
        }
        prior = transfer_targets.get(target_ea)
        if prior and prior != info:
            fail(f"Conflicting CP77 metadata for transfer target 0x{target_ea:X}")
        transfer_targets[target_ea] = info
        transfer_rows.append({
            "class": match.group(1),
            "xref_from": int(match.group(2), 16),
            "owner": int(match.group(3), 16),
            "site": int(match.group(4), 16),
            "mnemonic": match.group(5),
            "target": target_ea,
            "relation": match.group(7),
        })

    if len(transfer_rows) != 85 or len(transfer_targets) != 7:
        fail(
            f"CP77 transfer inventory mismatch: rows={len(transfer_rows)} "
            f"unique_targets={len(transfer_targets)}"
        )

    return {
        "input_path": input_path,
        "input_size": input_size,
        "input_sha256": input_sha,
        "imagebase": imagebase,
        "direct_calls": direct_calls,
        "transfer_targets": transfer_targets,
        "transfer_rows": transfer_rows,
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


def function_info(ea: int) -> dict | None:
    func = ida_funcs.get_func(ea)
    if func is None:
        return None
    start = int(func.start_ea)
    end = int(func.end_ea)
    segment = ida_segment.getseg(start)
    segment_name = idc.get_segm_name(start) or "UNKNOWN"
    permissions = int(segment.perm) if segment is not None else -1
    try:
        prototype = idc.get_type(start) or "UNKNOWN"
    except Exception:
        prototype = "UNAVAILABLE"
    return {
        "start": start,
        "end": end,
        "name": idc.get_func_name(start) or idc.get_name(start) or "UNKNOWN",
        "segment": segment_name,
        "segment_permissions": permissions,
        "prototype": prototype,
    }


def instruction_rows(func: object) -> tuple[list[dict], str]:
    rows = []
    status = "OK"
    try:
        for ea in idautils.FuncItems(int(func.start_ea)):
            ea = int(ea)
            if ea < int(func.start_ea) or ea >= int(func.end_ea):
                continue
            mnemonic = idc.print_insn_mnem(ea) or "UNKNOWN"
            disasm = idc.generate_disasm_line(ea, 0) or ""
            size = int(idc.get_item_size(ea) or 0)
            rows.append({
                "ea": ea,
                "size": size,
                "mnemonic": mnemonic,
                "text": disasm,
            })
            if len(rows) >= MAX_FUNCTION_INSTRUCTIONS:
                status = "TRUNCATED_INSTRUCTION_LIMIT"
                break
    except Exception as exc:
        status = f"ERROR_{type(exc).__name__}:{exc}"
    if not rows and status == "OK":
        status = "EMPTY_FUNCTION"
    return rows, status


def decompile_function(ea: int) -> tuple[list[str], str]:
    if ida_hexrays is None:
        return [], "HEX_RAYS_UNAVAILABLE"
    try:
        if hasattr(ida_hexrays, "init_hexrays_plugin"):
            try:
                ida_hexrays.init_hexrays_plugin()
            except Exception:
                pass
        cfunc = ida_hexrays.decompile(ea)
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


def format_function(lines: list[str], role: str, expected: dict, live: dict) -> bool:
    func = ida_funcs.get_func(live["start"])
    rows, disasm_status = instruction_rows(func)
    pseudocode, decompile_status = decompile_function(live["start"])

    lines.extend([
        "",
        f"FUNCTION role={role} expected_name={expected.get('name', 'DIRECT_CALL_TARGET')} "
        f"ea=0x{live['start']:X}",
        f"  LIVE_NAME={live['name']}",
        f"  BOUNDS=0x{live['start']:X}-0x{live['end']:X}",
        f"  SEGMENT={live['segment']} PERMISSIONS=0x{live['segment_permissions'] & 0xFFFFFFFF:X}",
        f"  PROTOTYPE={live['prototype']}",
        f"  DISASSEMBLY_STATUS={disasm_status}",
        f"  INSTRUCTIONS={len(rows)}",
    ])

    for row in rows:
        lines.append(
            f"  INS ea=0x{row['ea']:X} size=0x{row['size']:X} "
            f"mnemonic={row['mnemonic']} text={row['text']}"
        )

    x5_rows = [
        row for row in rows
        if re.search(r"(?<![A-Z0-9_])[XW]5(?![A-Z0-9_])", row["text"].upper())
    ]
    indirect_rows = [
        row for row in rows
        if row["mnemonic"].upper() in ("BR", "BLR")
    ]
    lines.append(f"  X5_W5_INSTRUCTIONS={len(x5_rows)}")
    for row in x5_rows:
        lines.append(f"  X5_W5 ea=0x{row['ea']:X} text={row['text']}")
    lines.append(f"  INDIRECT_BRANCHES={len(indirect_rows)}")
    for row in indirect_rows:
        lines.append(f"  INDIRECT ea=0x{row['ea']:X} text={row['text']}")

    lines.append(f"  DECOMPILATION_STATUS={decompile_status}")
    if pseudocode:
        lines.append("  PSEUDOCODE_BEGIN")
        lines.extend("  " + row for row in pseudocode)
        lines.append("  PSEUDOCODE_END")

    complete = disasm_status == "OK"
    return complete


def format_callsite(lines: list[str], row: dict) -> bool:
    owner = ida_funcs.get_func(row["owner_start"])
    if owner is None:
        fail(f"Direct-call owner function missing at 0x{row['site']:X}")
    if int(owner.start_ea) != row["owner_start"] or int(owner.end_ea) != row["owner_end"]:
        fail(f"Direct-call owner boundary mismatch at 0x{row['site']:X}")

    mnemonic = (idc.print_insn_mnem(row["site"]) or "").upper()
    disasm = idc.generate_disasm_line(row["site"], 0) or ""
    operand_target = int(idc.get_operand_value(row["site"], 0))
    if mnemonic != "BL" or operand_target != row["target"]:
        fail(
            f"Direct-call site mismatch at 0x{row['site']:X}: "
            f"{mnemonic} {disasm}; operand=0x{operand_target:X}; "
            f"expected=0x{row['target']:X}"
        )

    rows, status = instruction_rows(owner)
    if status != "OK":
        fail(f"Direct-call owner disassembly incomplete at 0x{row['site']:X}")
    index = next((i for i, item in enumerate(rows) if item["ea"] == row["site"]), None)
    if index is None:
        fail(f"Direct-call site absent from owner disassembly: 0x{row['site']:X}")

    before = max(0, index - CALLSITE_CONTEXT_INSTRUCTIONS)
    after = min(len(rows), index + CALLSITE_CONTEXT_INSTRUCTIONS + 1)
    lines.extend([
        "",
        f"CALLSITE class={row['class']} target=0x{row['target']:X} "
        f"site=0x{row['site']:X} owner={row['owner_name']} "
        f"owner_start=0x{row['owner_start']:X} owner_end=0x{row['owner_end']:X}",
        f"  LIVE_INSTRUCTION={disasm}",
        "  CONTEXT_BEGIN",
    ])
    for item in rows[before:after]:
        marker = "  <== CALL" if item["ea"] == row["site"] else ""
        lines.append(
            f"  INS ea=0x{item['ea']:X} size=0x{item['size']:X} "
            f"mnemonic={item['mnemonic']} text={item['text']}{marker}"
        )
    lines.append("  CONTEXT_END")
    return True


def build_report(report_meta: dict, parsed: dict, identity: dict,
                 functions: list[tuple[str, dict, dict]]) -> tuple[str, dict]:
    lines = [
        "SILVER PALACE FFIELDCLASS REGISTER-DESCRIPTOR CONSUMPTION — CP78",
        f"CP78_TAG={TAG}",
        f"CP77_REPORT_PATH={CP77_REPORT_PATH}",
        f"CP77_REPORT_SOURCE={report_meta['source']}",
        f"CP77_REPORT_BYTES={report_meta['bytes']}",
        f"CP77_REPORT_SHA256={report_meta['sha256']}",
        f"CP77_REPORT_GIT_BLOB={report_meta['git_blob']}",
        f"CP77_PRODUCER_SOURCE_BLOB={CP77_PRODUCER_BLOB}",
        f"IDA_INPUT_PATH={identity['path']}",
        f"IDA_INPUT_SIZE={identity['size']}",
        f"IDA_INPUT_SHA256={identity['sha256']}",
        f"IDA_IMAGEBASE=0x{identity['imagebase']:X}",
        "IDA_READ_ONLY=YES",
        "",
        "A. CP77-RECORDED TRANSFER DESTINATIONS",
        f"TRANSFER_TARGETS_FROM_CP77={len(parsed['transfer_targets'])}",
    ]
    for ea, item in sorted(parsed["transfer_targets"].items()):
        lines.append(
            f"TARGET ea=0x{ea:X} name={item['name']} "
            f"cp77_bounds=0x{item['start']:X}-0x{item['end']:X}"
        )

    lines.extend([
        "",
        "B. CP77-RECORDED DIRECT-CALL TARGETS",
        f"DIRECT_CALL_TARGETS_FROM_CP77={len(parsed['direct_calls'])}",
    ])
    for row in parsed["direct_calls"]:
        lines.append(
            f"DIRECT_CALL_TARGET class={row['class']} target=0x{row['target']:X} "
            f"site=0x{row['site']:X} xref_type={row['xref_type']}"
        )

    lines.extend(["", "C. LIVE DIRECT-CALL SOURCE WINDOWS"])
    for row in parsed["direct_calls"]:
        format_callsite(lines, row)

    lines.extend(["", "D. LIVE TARGET FUNCTION BODIES"])
    complete = True
    for role, expected, live in functions:
        complete = format_function(lines, role, expected, live) and complete

    lines.extend([
        "",
        "FINAL SUMMARY",
        "CP78_STATUS=" + ("COMPLETE" if complete else "PARTIAL"),
        f"TRANSFER_TARGETS_FROM_CP77={len(parsed['transfer_targets'])}",
        f"DIRECT_CALL_TARGETS_FROM_CP77={len(parsed['direct_calls'])}",
        f"FUNCTIONS_INSPECTED={len(functions)}",
        f"DIRECT_CALL_SITES_VERIFIED={len(parsed['direct_calls'])}",
        "IDB_MODIFIED=NO",
        "RENAMES=0 COMMENTS=0 PATCHES=0 TYPES=0 ENUMS=0 STRUCTURES=0 SEGMENTS=0 FLAGS=0 FUNCTIONS_CREATED=0 XREFS_CREATED=0 DATA_ITEMS_CREATED=0",
        "CORE_READ=NO SQLITE_READ=NO LIVE_PROCESS_ACCESS=NO DEBUGGER_USED=NO FRIDA_USED=NO GAME_MEMORY_WRITTEN=NO",
        "CONSTRUCTFN_IDENTIFIED=NO",
        "FPropertyLayoutValidated=NO",
        "STAGE_2=OPEN",
        "STAGE_3_UFUNCTION=BLOCKED",
    ])
    return "\n".join(lines) + "\n", {
        "status": "COMPLETE" if complete else "PARTIAL",
        "transfer_targets": len(parsed["transfer_targets"]),
        "direct_call_targets": len(parsed["direct_calls"]),
        "functions": len(functions),
    }


def run_probe() -> tuple[str, dict]:
    if not IDA_API_AVAILABLE:
        fail("IDA Python APIs are unavailable; run from the existing SilverPalaceClient IDA database")

    cp77_text, report_meta = read_cp77_report()
    parsed = parse_cp77(cp77_text)
    identity = input_identity()

    if os.path.realpath(parsed["input_path"]) != identity["path"]:
        fail("IDA input path differs from the CP77 report")
    if parsed["input_size"] != identity["size"]:
        fail("IDA input size differs from the CP77 report")
    if parsed["input_sha256"] != identity["sha256"]:
        fail("IDA input SHA-256 differs from the CP77 report")
    if parsed["imagebase"] != identity["imagebase"]:
        fail("IDA imagebase differs from the CP77 report")

    selected = {}
    for ea, expected in parsed["transfer_targets"].items():
        selected[ea] = {
            "expected": expected,
            "roles": ["CP77_DIRECT_TRANSFER_TARGET"],
        }
    for row in parsed["direct_calls"]:
        selected.setdefault(row["target"], {
            "expected": {"name": row["class"], "start": row["target"]},
            "roles": [],
        })
        selected[row["target"]]["roles"].append("CP77_DIRECT_CALL_TARGET:" + row["class"])

    functions = []
    for ea, item in sorted(selected.items()):
        live = function_info(ea)
        if live is None:
            fail(f"No IDA function at CP77-recorded target 0x{ea:X}")
        expected_start = item["expected"].get("start", ea)
        if live["start"] != expected_start:
            fail(
                f"Function-start mismatch at 0x{ea:X}: "
                f"live=0x{live['start']:X} expected=0x{expected_start:X}"
            )
        if "end" in item["expected"] and live["end"] != item["expected"]["end"]:
            fail(
                f"Function-end mismatch at 0x{ea:X}: "
                f"live=0x{live['end']:X} expected=0x{item['expected']['end']:X}"
            )
        role = ",".join(item["roles"])
        functions.append((role, item["expected"], live))

    report, stats = build_report(report_meta, parsed, identity, functions)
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
                fail("Refusing to overwrite an existing CP78 report path")
            _, readback, _ = gh_call(gh, [
                "api", "-H", "Accept: application/vnd.github.raw",
                endpoint + "?ref=" + BRANCH,
            ])
            if readback != data:
                fail("Existing CP78 archive bytes differ")
            status = "ALREADY_PRESENT_VERIFIED"
            commit = "ALREADY_PRESENT"
            blob = expected_blob
        else:
            if "404" not in exists_error:
                fail("CP78 archive existence check failed: " + exists_error[-1200:])
            payload = {
                "message": f"Archive Silver Palace CP78 {OUTPUT.name}",
                "content": __import__("base64").b64encode(data).decode("ascii"),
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
                fail(f"CP78 uploaded Git blob mismatch: {blob}")
            _, readback, _ = gh_call(gh, [
                "api", "-H", "Accept: application/vnd.github.raw",
                endpoint + "?ref=" + BRANCH,
            ])
            if readback != data:
                fail("CP78 byte-identical archive readback failed")
            commit = uploaded.get("commit", {}).get("sha")
            status = "UPLOADED_AND_VERIFIED"

        _, tree_raw, _ = gh_call(
            gh, ["api", f"repos/{REPO}/git/trees/{BRANCH}?recursive=1"]
        )
        tree = json.loads(tree_raw)
        if tree.get("truncated") is not False:
            fail("Repository recursive tree is truncated or missing flag")
        if not any(item.get("path") == relative_path for item in tree.get("tree", [])):
            fail("CP78 report is absent from recursive tree")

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
            fail("Repository root entry names changed during CP78 archive")
        if root_after_file_blobs != root_snapshot["file_blobs"]:
            fail("A root-level file blob changed during CP78 archive")
        if j_after.get("sha") != J_TXT_BLOB:
            fail("j.txt blob changed during CP78 archive")

        return {
            "status": status,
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
        fail(f"Refusing to overwrite existing CP78 output: {OUTPUT}")
    data = report_text.encode("utf-8")
    with OUTPUT.open("xb") as handle:
        handle.write(data)
    clipboard = copy_clipboard(report_text)
    archive = archive_report(data)
    return {"archive": archive, "clipboard": clipboard}


def failure_report(exc: Exception) -> str:
    return "\n".join([
        "SILVER PALACE FFIELDCLASS REGISTER-DESCRIPTOR CONSUMPTION — CP78 FAILURE",
        f"CP78_TAG={TAG}",
        f"CP77_REPORT_PATH={CP77_REPORT_PATH}",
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
            f"CP78 completed: status={stats['status']} "
            f"transfer_targets={stats['transfer_targets']} "
            f"direct_call_targets={stats['direct_call_targets']} "
            f"functions={stats['functions']} "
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
            f"CP78 failed: {type(exc).__name__}: {exc}; "
            f"report={archive_status}",
            flush=True,
        )


if __name__ == "__main__":
    main()
