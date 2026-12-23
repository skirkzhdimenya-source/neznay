#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import traceback
from pathlib import Path

try:
    import ida_bytes
    import ida_funcs
    import ida_nalt
    import ida_segment
    import ida_ua
    import idautils
    import idc
    IDA_API_AVAILABLE = True
except Exception:
    ida_bytes = None
    ida_funcs = None
    ida_nalt = None
    ida_segment = None
    ida_ua = None
    idautils = None
    idc = None
    IDA_API_AVAILABLE = False

REPO = "skirkzhdimenya-source/neznay"
BRANCH = "main"
J_TXT_BLOB = "14e89f27bdb478bc3e0357b42366823d5b2cc785"
CONTRACT_PATH = "archive/docs/CP75_IDA_CONSTRUCTFN_TARGET_ASSOCIATION_CONTRACT.md"
CONTRACT_BLOB = "769615f661f0a562b6ced93fc4d4dd16645b0d11"

CP74_REPORT_PATH = "archive/reports/probes/SilverPalace_FFieldClass_Parent_Target_Callback_CP74_20261223_072435_54913.txt"
CP74_REPORT_COMMIT = "646e7fe5d3624638b3f196177851e044e538e5c8"
CP74_REPORT_BYTES = 17_985
CP74_REPORT_SHA256 = "f5b119b2c3512042ef2914bd75ae7bd6c50d3604a4c9e7cfc6fa5ce823cb4cf4"
CP74_REPORT_GIT_BLOB = "af0991118b72746588bfc4f0b77c88f443dd64d5"
CP74_STALE_CONTRACT_BLOB = "ba04a90b83f0b78ac47cf08e86dfc482ca06e1c1"
CP74_CORRECT_CONTRACT_BLOB = "a85619911d603bb6c337801fe7dbc30562c2c671"
CP74_LOCAL_REPORT = Path("/tmp/SilverPalace_FFieldClass_Parent_Target_Callback_CP74_20261223_072435_54913.txt")

EXPECTED_IMAGEBASE = 0x100000000
EXPECTED_INPUT_SIZE = 223_521_760
EXPECTED_INPUT_SHA256 = "978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b"
EXPECTED_INPUT_PATH = (
    "/Users/denisrazuvaev/Library/Containers/io.playcover.PlayCover/Applications/"
    "com.elementagames.silverpalace.apple.app/SilverPalaceClient"
)
EXPECTED_CORE_SLIDE = 0x4D0000
EXPECTED_CORE_CODE_SEGMENT_START = 0x1004D0000
EXPECTED_CORE_CODE_SEGMENT_SIZE = 0xB580000
IDA_EXECUTE_PERMISSION = 0x4

MAX_FUNCTION_INSTRUCTIONS = 160
MAX_FUNCTION_BYTES = 0x600
MAX_CALL_REFS_PER_SITE = 8
CALL_MNEMONICS = {
    "BL", "BLR", "BLRAA", "BLRAB", "BLRAAZ", "BLRABZ",
}

EXPECTED_CLASSES = (
    "ArrayProperty", "BoolProperty", "ByteProperty", "ClassProperty",
    "DelegateProperty", "DoubleProperty", "EnumProperty", "FieldPathProperty",
    "FloatProperty", "Int16Property", "Int64Property", "Int8Property",
    "IntProperty", "InterfaceProperty", "LazyObjectProperty", "MapProperty",
    "MulticastInlineDelegateProperty", "MulticastSparseDelegateProperty",
    "NameProperty", "ObjectProperty", "OptionalProperty", "SetProperty",
    "SoftClassProperty", "SoftObjectProperty", "StrProperty", "StructProperty",
    "TextProperty", "UInt16Property", "UInt32Property", "UInt64Property",
    "WeakObjectProperty",
)

TAG = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S") + f"_{os.getpid()}"
TMP = Path("/tmp")
OUTPUT = TMP / f"SilverPalace_FFieldClass_ConstructFn_IDA_Association_CP75_{TAG}.txt"
TERMINAL_LOG = TMP / f"SilverPalace_FFieldClass_ConstructFn_IDA_Association_CP75_Terminal_{TAG}.txt"
RECEIPT = TMP / f"SilverPalace_FFieldClass_ConstructFn_IDA_Association_CP75_Finalization_{TAG}.txt"
REPORT: list[str] = []
EVENTS: list[str] = []


def emit(value: str = "") -> None:
    line = str(value)
    print(line, flush=True)
    EVENTS.append(line)


def git_blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fail(message: str) -> None:
    raise RuntimeError(message)


def parse_cp74_report(report_path: Path) -> tuple[list[dict], dict]:
    if not report_path.is_file():
        fail(f"Pinned CP74 report is missing: {report_path}")
    raw = report_path.read_bytes()
    if len(raw) != CP74_REPORT_BYTES:
        fail(f"CP74 report byte count mismatch: {len(raw)}")
    digest = sha256_bytes(raw)
    blob = git_blob_sha(raw)
    if digest != CP74_REPORT_SHA256:
        fail(f"CP74 report SHA-256 mismatch: {digest}")
    if blob != CP74_REPORT_GIT_BLOB:
        fail(f"CP74 report Git blob mismatch: {blob}")
    text = raw.decode("utf-8", "strict")
    lines = text.splitlines()
    if "CP74_STATUS=COMPLETE" not in lines:
        fail("CP74 actual report is not COMPLETE")
    if f"CONTRACT_BLOB={CP74_STALE_CONTRACT_BLOB}" not in lines:
        fail("CP74 metadata provenance differs from the documented stale-blob condition")
    slide_match = re.search(r"^ComputedSlide=(0x[0-9A-Fa-f]+)$", text, re.MULTILINE)
    if not slide_match or int(slide_match.group(1), 16) != EXPECTED_CORE_SLIDE:
        fail("CP74 computed image slide is missing or changed")
    vm_match = re.search(
        r"^CODE_TARGET source=.*?\n  TARGET_STATUS=OK\n"
        r"  SEGMENT=index=0 name=.*? vm=(0x[0-9A-Fa-f]+) "
        r"vmsize=(0x[0-9A-Fa-f]+).*?initprot=(0x[0-9A-Fa-f]+)\n"
        r"  VM_PROT_EXECUTE=YES",
        text, re.MULTILINE,
    )
    if not vm_match:
        fail("CP74 executable core-segment control not found")
    if int(vm_match.group(1), 16) != EXPECTED_CORE_CODE_SEGMENT_START:
        fail("CP74 code-segment VM start mismatch")
    if int(vm_match.group(2), 16) != EXPECTED_CORE_CODE_SEGMENT_SIZE:
        fail("CP74 code-segment VM size mismatch")
    if int(vm_match.group(3), 16) != 0x5:
        fail("CP74 executable core-segment initprot mismatch")

    header_re = re.compile(
        r"^CODE_TARGET source=(\S+) source_va=(0x[0-9A-Fa-f]+) "
        r"offset=\+0x30 target_va=(0x[0-9A-Fa-f]+)$"
    )
    rows = []
    for index, line in enumerate(lines):
        match = header_re.match(line)
        if not match:
            continue
        chunk = lines[index + 1:index + 6]
        status = next((x.strip() for x in chunk if x.strip().startswith("TARGET_STATUS=")), None)
        segment = next((x.strip() for x in chunk if x.strip().startswith("SEGMENT=")), None)
        execute = next((x.strip() for x in chunk if x.strip().startswith("VM_PROT_EXECUTE=")), None)
        raw_line = next((x.strip() for x in chunk if x.strip().startswith("RAW_FIRST_0x10=")), None)
        if status != "TARGET_STATUS=OK" or execute != "VM_PROT_EXECUTE=YES":
            fail(f"CP74 target status changed for {match.group(1)}")
        if segment is None or "index=0" not in segment or "initprot=0x5" not in segment:
            fail(f"CP74 segment identity changed for {match.group(1)}")
        if raw_line is None:
            fail(f"CP74 raw byte window missing for {match.group(1)}")
        raw_hex = raw_line.split("=", 1)[1]
        try:
            expected_bytes = bytes.fromhex(raw_hex)
        except ValueError as exc:
            fail(f"Invalid CP74 target bytes for {match.group(1)}: {exc}")
        if len(expected_bytes) != 0x10:
            fail(f"CP74 target window must be 16 bytes: {match.group(1)}")
        runtime_va = int(match.group(3), 16)
        ida_ea = runtime_va - EXPECTED_CORE_SLIDE
        if not (EXPECTED_CORE_CODE_SEGMENT_START <= runtime_va <
                EXPECTED_CORE_CODE_SEGMENT_START + EXPECTED_CORE_CODE_SEGMENT_SIZE):
            fail(f"CP74 runtime target outside the known executable core segment: {match.group(1)}")
        if not (EXPECTED_IMAGEBASE <= ida_ea <
                EXPECTED_IMAGEBASE + EXPECTED_CORE_CODE_SEGMENT_SIZE):
            fail(f"Translated candidate EA outside expected image segment: {match.group(1)}")
        rows.append({
            "name": match.group(1),
            "descriptor_va": int(match.group(2), 16),
            "runtime_va": runtime_va,
            "ida_ea": ida_ea,
            "expected_bytes": expected_bytes,
            "segment_line": segment,
        })
    if len(rows) != 31:
        fail(f"Expected 31 CP74 code targets, got {len(rows)}")
    if tuple(sorted(row["name"] for row in rows)) != tuple(sorted(EXPECTED_CLASSES)):
        fail("CP74 code-target class-name set mismatch")
    if len({row["runtime_va"] for row in rows}) != 31:
        fail("CP74 runtime code targets are not unique")
    if len({row["ida_ea"] for row in rows}) != 31:
        fail("Candidate IDA EAs are not unique")
    summary = {
        "bytes": len(raw),
        "sha256": digest,
        "git_blob": blob,
        "slide": EXPECTED_CORE_SLIDE,
        "stale_contract_blob": CP74_STALE_CONTRACT_BLOB,
        "correct_contract_blob": CP74_CORRECT_CONTRACT_BLOB,
    }
    return rows, summary


def input_identity() -> dict:
    try:
        input_path = Path(idc.get_input_file_path()).resolve()
    except Exception as exc:
        fail(f"IDA input path unavailable: {type(exc).__name__}: {exc}")
    if not input_path.is_file():
        fail(f"IDA input file is missing: {input_path}")
    size = input_path.stat().st_size
    digest = sha256_file(input_path)
    try:
        imagebase = int(ida_nalt.get_imagebase())
    except Exception as exc:
        fail(f"IDA imagebase unavailable: {type(exc).__name__}: {exc}")
    result = {
        "path": str(input_path),
        "size": size,
        "sha256": digest,
        "imagebase": imagebase,
    }
    if str(input_path) != str(Path(EXPECTED_INPUT_PATH)):
        fail(f"IDA input path mismatch: {input_path}")
    if size != EXPECTED_INPUT_SIZE:
        fail(f"IDA input size mismatch: {size}")
    if digest != EXPECTED_INPUT_SHA256:
        fail(f"IDA input SHA-256 mismatch: {digest}")
    if imagebase != EXPECTED_IMAGEBASE:
        fail(f"IDA imagebase mismatch: 0x{imagebase:X}")
    return result


def segment_info(ea: int, size: int) -> dict | None:
    seg = ida_segment.get_segm_by_ea(ea)
    if seg is None:
        return None
    start = int(seg.start_ea)
    end = int(seg.end_ea)
    perm = int(getattr(seg, "perm", 0))
    return {
        "name": ida_segment.get_segm_name(seg),
        "start": start,
        "end": end,
        "perm": perm,
        "covers_window": start <= ea and ea + size <= end,
        "executable": bool(perm & IDA_EXECUTE_PERMISSION),
    }


def function_info(ea: int) -> dict | None:
    fn = ida_funcs.get_func(int(ea))
    if fn is None:
        return None
    start = int(fn.start_ea)
    end = int(fn.end_ea)
    if end <= start:
        return {"start": start, "end": end, "size": 0, "name": "<invalid-bounds>"}
    try:
        name = idc.get_func_name(start) or idc.get_name(start) or "<unnamed>"
    except Exception:
        name = "<name-unavailable>"
    return {"start": start, "end": end, "size": end - start, "name": name}


def inspect_function(ea: int) -> dict:
    info = function_info(ea)
    if info is None:
        return {
            "status": "NO_DEFINED_FUNCTION",
            "info": None,
            "instructions": [],
            "calls": [],
            "decode_errors": 0,
            "truncated": False,
        }
    if info["size"] <= 0:
        return {
            "status": "INVALID_FUNCTION_BOUNDS",
            "info": info,
            "instructions": [],
            "calls": [],
            "decode_errors": 1,
            "truncated": False,
        }
    status = "EXACT_FUNCTION_START" if info["start"] == ea else "INSIDE_EXISTING_FUNCTION"
    cursor = info["start"]
    byte_end = min(info["end"], info["start"] + MAX_FUNCTION_BYTES)
    instructions = []
    calls = []
    decode_errors = 0
    while cursor < byte_end and len(instructions) < MAX_FUNCTION_INSTRUCTIONS:
        try:
            insn = ida_ua.insn_t()
            size = int(ida_ua.decode_insn(insn, cursor))
        except Exception:
            size = 0
        if size <= 0 or cursor + size > byte_end:
            decode_errors += 1
            instructions.append({
                "ea": cursor, "size": 0, "mnemonic": "DECODE_ERROR",
                "text": idc.generate_disasm_line(cursor, 0) or "<decode-error>",
            })
            break
        mnemonic = (idc.print_insn_mnem(cursor) or "?").upper()
        text = idc.generate_disasm_line(cursor, 0) or "<no-disassembly>"
        instructions.append({
            "ea": cursor, "size": size, "mnemonic": mnemonic, "text": text,
        })
        if mnemonic in CALL_MNEMONICS:
            try:
                refs = sorted(set(int(x) for x in idautils.CodeRefsFrom(cursor, False)))
            except Exception:
                refs = []
            if refs:
                for target in refs[:MAX_CALL_REFS_PER_SITE]:
                    calls.append({
                        "site": cursor,
                        "mnemonic": mnemonic,
                        "target": target,
                        "target_function": function_info(target),
                    })
            else:
                calls.append({
                    "site": cursor,
                    "mnemonic": mnemonic,
                    "target": None,
                    "target_function": None,
                })
        cursor += size
    truncated = cursor < info["end"]
    return {
        "status": status,
        "info": info,
        "instructions": instructions,
        "calls": calls,
        "decode_errors": decode_errors,
        "truncated": truncated,
        "byte_cap_reached": info["start"] + MAX_FUNCTION_BYTES < info["end"],
        "instruction_cap_reached": len(instructions) >= MAX_FUNCTION_INSTRUCTIONS,
    }


def inspect_target(row: dict) -> dict:
    ea = row["ida_ea"]
    result = {
        "name": row["name"],
        "runtime_va": row["runtime_va"],
        "ida_ea": ea,
        "expected_bytes": row["expected_bytes"],
        "segment": None,
        "raw_bytes": None,
        "byte_match": False,
        "code_flag": None,
        "function": None,
    }
    seg = segment_info(ea, 0x10)
    result["segment"] = seg
    if seg is None:
        result["status"] = "NO_IDA_SEGMENT"
        return result
    if not seg["covers_window"]:
        result["status"] = "IDA_SEGMENT_DOES_NOT_COVER_16_BYTES"
        return result
    if not seg["executable"]:
        result["status"] = "IDA_SEGMENT_NOT_EXECUTABLE"
        return result
    try:
        raw = ida_bytes.get_bytes(ea, 0x10)
    except Exception as exc:
        result["status"] = "IDA_READ_ERROR:" + type(exc).__name__
        return result
    if raw is None or len(raw) != 0x10:
        result["status"] = "IDA_SHORT_READ"
        return result
    result["raw_bytes"] = bytes(raw)
    result["byte_match"] = result["raw_bytes"] == row["expected_bytes"]
    try:
        flags = ida_bytes.get_full_flags(ea)
        result["code_flag"] = bool(ida_bytes.is_code(flags))
    except Exception:
        result["code_flag"] = None
    if not result["byte_match"]:
        result["status"] = "BYTE_MISMATCH"
        return result
    result["function"] = inspect_function(ea)
    result["status"] = "BYTE_MATCH"
    return result


def append_target_report(lines: list[str], result: dict) -> None:
    seg = result["segment"]
    if seg is None:
        seg_text = "NONE"
    else:
        seg_text = (
            f"name={seg['name']} start=0x{seg['start']:X} end=0x{seg['end']:X} "
            f"perm=0x{seg['perm']:X} executable={'YES' if seg['executable'] else 'NO'} "
            f"covers_16_bytes={'YES' if seg['covers_window'] else 'NO'}"
        )
    lines.extend([
        "",
        f"TARGET class={result['name']} runtime_va=0x{result['runtime_va']:X} ida_ea=0x{result['ida_ea']:X}",
        f"  TARGET_STATUS={result['status']}",
        f"  IDA_SEGMENT={seg_text}",
        f"  EXPECTED_BYTES={result['expected_bytes'].hex()}",
        f"  IDA_BYTES={result['raw_bytes'].hex() if result['raw_bytes'] is not None else 'UNREAD'}",
        f"  BYTE_MATCH={'YES' if result['byte_match'] else 'NO'}",
        f"  IDA_CODE_FLAG={'YES' if result['code_flag'] is True else 'NO' if result['code_flag'] is False else 'UNKNOWN'}",
    ])
    fn = result["function"]
    if fn is None:
        lines.append("  FUNCTION_STATUS=NOT_INSPECTED")
        return
    info = fn["info"]
    if info is None:
        lines.append(f"  FUNCTION_STATUS={fn['status']}")
        return
    lines.extend([
        f"  FUNCTION_STATUS={fn['status']}",
        f"  FUNCTION_START=0x{info['start']:X}",
        f"  FUNCTION_END=0x{info['end']:X}",
        f"  FUNCTION_SIZE=0x{info['size']:X}",
        f"  FUNCTION_NAME={info['name']}",
        f"  FUNCTION_DECODED_INSTRUCTIONS={len(fn['instructions'])}",
        f"  FUNCTION_DECODE_ERRORS={fn['decode_errors']}",
        f"  FUNCTION_TRUNCATED={'YES' if fn['truncated'] else 'NO'}",
    ])
    for item in fn["instructions"]:
        lines.append(
            f"  INS ea=0x{item['ea']:X} size={item['size']} "
            f"mnemonic={item['mnemonic']} text={item['text']}"
        )
    for call in fn["calls"]:
        if call["target"] is None:
            lines.append(
                f"  CALL site=0x{call['site']:X} mnemonic={call['mnemonic']} "
                "target=INDIRECT_OR_UNRESOLVED"
            )
        else:
            callee = call["target_function"]
            callee_text = (
                f"0x{callee['start']:X}:{callee['name']}"
                if callee else "NO_DEFINED_FUNCTION"
            )
            lines.append(
                f"  CALL site=0x{call['site']:X} mnemonic={call['mnemonic']} "
                f"target=0x{call['target']:X} function={callee_text}"
            )


def copy_clipboard(text: str) -> str:
    try:
        process = subprocess.run(
            ["pbcopy"], input=text.encode("utf-8"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
        )
        return "OK" if process.returncode == 0 else f"ERROR_EXIT_{process.returncode}"
    except Exception as exc:
        return f"ERROR_{type(exc).__name__}"


def archive_with_gh(relative_path: str, data: bytes) -> dict:
    gh = shutil.which("gh")
    if not gh:
        for candidate in ("/opt/homebrew/bin/gh", "/usr/local/bin/gh"):
            if Path(candidate).is_file():
                gh = candidate
                break
    if not gh:
        return {"status": "SKIPPED_GH_NOT_FOUND"}

    work = Path("/tmp") / f"cp75_archive_{TAG}"
    work.mkdir(parents=True, exist_ok=True)

    def call(args: list[str], check: bool = True) -> tuple[int, bytes, str]:
        process = subprocess.run(
            [gh] + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        output = process.stdout
        error = process.stderr.decode("utf-8", "replace")
        if check and process.returncode:
            raise RuntimeError(f"gh command failed ({process.returncode}): {error[-1200:]}")
        return process.returncode, output, error

    try:
        rc, _, error = call(["auth", "status"])
        if rc:
            raise RuntimeError("GitHub CLI authentication unavailable: " + error[-1200:])
        _, root_raw, _ = call(["api", f"repos/{REPO}/contents?ref={BRANCH}"])
        root = json.loads(root_raw)
        root_names = sorted(item.get("name", "") for item in root)
        if root_names != ["archive", "j.txt"]:
            raise RuntimeError(f"Repository root invariant failed: {root_names}")
        _, j_raw, _ = call(["api", f"repos/{REPO}/contents/j.txt?ref={BRANCH}"])
        j_item = json.loads(j_raw)
        if j_item.get("sha") != J_TXT_BLOB:
            raise RuntimeError(f"j.txt blob invariant failed: {j_item.get('sha')}")

        endpoint = f"repos/{REPO}/contents/{relative_path}"
        exists_rc, existing_raw, exists_error = call(
            ["api", endpoint + "?ref=" + BRANCH], check=False
        )
        if exists_rc == 0:
            existing = json.loads(existing_raw)
            if existing.get("sha") != git_blob_sha(data):
                raise RuntimeError(f"Refusing to overwrite existing archive path: {relative_path}")
            _, readback, _ = call([
                "api", "-H", "Accept: application/vnd.github.raw",
                endpoint + "?ref=" + BRANCH,
            ])
            if readback != data:
                raise RuntimeError(f"Existing archive bytes differ: {relative_path}")
            status = "ALREADY_PRESENT_VERIFIED"
            blob = git_blob_sha(data)
            commit = "ALREADY_PRESENT"
        else:
            if "404" not in exists_error:
                raise RuntimeError(f"Archive existence check failed: {exists_error[-1200:]}")
            payload = {
                "message": f"Archive Silver Palace CP75 {Path(relative_path).name}",
                "content": __import__("base64").b64encode(data).decode("ascii"),
                "branch": BRANCH,
            }
            payload_path = work / (Path(relative_path).name + ".json")
            payload_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
            _, uploaded_raw, _ = call([
                "api", "--method", "PUT", endpoint, "--input", str(payload_path)
            ])
            uploaded = json.loads(uploaded_raw)
            blob = uploaded.get("content", {}).get("sha")
            if blob != git_blob_sha(data):
                raise RuntimeError(f"Uploaded Git blob mismatch: {blob}")
            _, readback, _ = call([
                "api", "-H", "Accept: application/vnd.github.raw",
                endpoint + "?ref=" + BRANCH,
            ])
            if readback != data:
                raise RuntimeError(f"Byte-identical archive readback failed: {relative_path}")
            commit = uploaded.get("commit", {}).get("sha")
            status = "UPLOADED_AND_VERIFIED"

        _, tree_raw, _ = call(["api", f"repos/{REPO}/git/trees/{BRANCH}?recursive=1"])
        tree = json.loads(tree_raw)
        if tree.get("truncated") is not False:
            raise RuntimeError("Repository recursive tree is truncated or missing flag")
        if not any(item.get("path") == relative_path for item in tree.get("tree", [])):
            raise RuntimeError(f"Archived path absent from recursive tree: {relative_path}")
        _, root_after_raw, _ = call(["api", f"repos/{REPO}/contents?ref={BRANCH}"])
        root_after = sorted(item.get("name", "") for item in json.loads(root_after_raw))
        _, j_after_raw, _ = call(["api", f"repos/{REPO}/contents/j.txt?ref={BRANCH}"])
        j_after = json.loads(j_after_raw)
        if root_after != ["archive", "j.txt"] or j_after.get("sha") != J_TXT_BLOB:
            raise RuntimeError("Repository root or j.txt invariant changed")
        return {
            "status": status,
            "path": relative_path,
            "commit": commit,
            "blob": blob,
            "bytes": len(data),
            "sha256": sha256_bytes(data),
            "tree_entries": len(tree.get("tree", [])),
            "j_txt_blob": j_after.get("sha"),
        }
    except Exception as exc:
        return {"status": "FAILED", "error": f"{type(exc).__name__}: {exc}"}


def finalize_archive(report_text: str, identity: dict, summary: dict, results: list[dict]) -> None:
    if OUTPUT.exists() or TERMINAL_LOG.exists() or RECEIPT.exists():
        fail("Refusing to overwrite an existing CP75 output/log/receipt")
    report_bytes = report_text.encode("utf-8")
    with OUTPUT.open("xb") as handle:
        handle.write(report_bytes)
    clipboard_status = copy_clipboard(report_text)

    EVENTS.extend([
        f"CP75_TAG={TAG}",
        f"CP75_REPORT={OUTPUT}",
        f"CP75_REPORT_BYTES={len(report_bytes)}",
        f"CP75_REPORT_SHA256={sha256_bytes(report_bytes)}",
        f"CP75_REPORT_GIT_BLOB={git_blob_sha(report_bytes)}",
        f"CLIPBOARD_STATUS={clipboard_status}",
    ])
    terminal_text = "\n".join(EVENTS) + "\n" + report_text
    TERMINAL_LOG.write_text(terminal_text, encoding="utf-8")

    report_archive = archive_with_gh("archive/reports/probes/" + OUTPUT.name, report_bytes)
    log_bytes = TERMINAL_LOG.read_bytes()
    log_archive = archive_with_gh("archive/reports/probes/" + TERMINAL_LOG.name, log_bytes)

    receipt_lines = [
        "SILVER PALACE CP75 FINALIZATION RECEIPT",
        f"CP75_TAG={TAG}",
        "IDA_READ_ONLY=YES",
        f"IDA_INPUT_PATH={identity['path']}",
        f"IDA_INPUT_SIZE={identity['size']}",
        f"IDA_INPUT_SHA256={identity['sha256']}",
        f"IDA_IMAGEBASE=0x{identity['imagebase']:X}",
        f"CP74_REPORT_BLOB={summary['git_blob']}",
        f"TARGETS_TOTAL={len(results)}",
        f"TARGETS_BYTE_MATCHED={sum(r['byte_match'] for r in results)}",
        f"TARGETS_EXACT_FUNCTION_START={sum(r['function'] and r['function']['status']=='EXACT_FUNCTION_START' for r in results)}",
        f"TARGETS_INSIDE_FUNCTION={sum(r['function'] and r['function']['status']=='INSIDE_EXISTING_FUNCTION' for r in results)}",
        f"TARGETS_NO_FUNCTION={sum(r['function'] and r['function']['status']=='NO_DEFINED_FUNCTION' for r in results)}",
        "IDB_MODIFIED=NO",
        "RENAMES=0 COMMENTS=0 PATCHES=0 TYPES=0 STRUCTURES=0 SEGMENTS=0 FLAGS=0 FUNCTIONS_CREATED=0",
        "CORE_READ=NO SQLITE_READ=NO LIVE_PROCESS_ACCESS=NO DEBUGGER_USED=NO GAME_MEMORY_WRITTEN=NO",
        "CONSTRUCTFN_IDENTIFIED=NO",
        "FPropertyLayoutValidated=NO",
        "STAGE_2=OPEN",
        "STAGE_3_UFUNCTION=BLOCKED",
        "REPORT_ARCHIVE=" + json.dumps(report_archive, sort_keys=True),
        "TERMINAL_LOG_ARCHIVE=" + json.dumps(log_archive, sort_keys=True),
    ]
    receipt_text = "\n".join(receipt_lines) + "\n"
    RECEIPT.write_text(receipt_text, encoding="utf-8")
    receipt_archive = archive_with_gh(
        "archive/reports/probes/" + RECEIPT.name, receipt_text.encode("utf-8")
    )
    print(f"CP75_REPORT_LOCAL={OUTPUT}")
    print(f"CP75_REPORT_SHA256={sha256_bytes(report_bytes)}")
    print(f"CP75_REPORT_GIT_BLOB={git_blob_sha(report_bytes)}")
    print(f"CP75_TERMINAL_LOG_LOCAL={TERMINAL_LOG}")
    print(f"CP75_RECEIPT_LOCAL={RECEIPT}")
    print(f"CP75_REPORT_ARCHIVE={report_archive.get('status')}")
    print(f"CP75_TERMINAL_LOG_ARCHIVE={log_archive.get('status')}")
    print(f"CP75_RECEIPT_ARCHIVE={receipt_archive.get('status')}")


def run_probe(report_path: Path = CP74_LOCAL_REPORT) -> tuple[str, dict, dict, list[dict]]:
    if not IDA_API_AVAILABLE:
        fail("IDA Python APIs are unavailable; run this script from the existing IDA database")
    rows, cp74_summary = parse_cp74_report(report_path)
    identity = input_identity()

    results = [inspect_target(row) for row in rows]
    byte_matches = sum(result["byte_match"] for result in results)
    executable_matches = sum(
        bool(result["segment"] and result["segment"]["executable"] and result["segment"]["covers_window"])
        for result in results
    )
    exact_functions = sum(
        bool(result["function"] and result["function"]["status"] == "EXACT_FUNCTION_START")
        for result in results
    )
    inside_functions = sum(
        bool(result["function"] and result["function"]["status"] == "INSIDE_EXISTING_FUNCTION")
        for result in results
    )
    no_functions = sum(
        bool(result["function"] and result["function"]["status"] == "NO_DEFINED_FUNCTION")
        for result in results
    )
    complete_disasm = sum(
        bool(result["function"] and result["function"]["info"] and
             not result["function"]["decode_errors"] and not result["function"]["truncated"])
        for result in results
    )
    truncated_disasm = sum(
        bool(result["function"] and result["function"]["truncated"])
        for result in results
    )

    lines = [
        "SILVER PALACE FFIELDCLASS CONSTRUCTFN IDA ASSOCIATION — CP75",
        f"CP75_TAG={TAG}",
        f"CONTRACT_PATH={CONTRACT_PATH}",
        f"CONTRACT_BLOB={CONTRACT_BLOB}",
        f"CP74_REPORT_PATH={CP74_REPORT_PATH}",
        f"CP74_REPORT_COMMIT={CP74_REPORT_COMMIT}",
        f"CP74_REPORT_BYTES={cp74_summary['bytes']}",
        f"CP74_REPORT_SHA256={cp74_summary['sha256']}",
        f"CP74_REPORT_GIT_BLOB={cp74_summary['git_blob']}",
        f"CP74_REPORTED_CONTRACT_BLOB={cp74_summary['stale_contract_blob']}",
        f"CP74_CORRECT_CONTRACT_BLOB={cp74_summary['correct_contract_blob']}",
        "CP74_PROVENANCE_NOTE=STALE_CONTRACT_BLOB_ONLY; EXECUTED_SOURCE_DIFFERS_FROM_CORRECTED_SOURCE_BY_THIS_LITERAL_ONLY",
        f"IDA_INPUT_PATH={identity['path']}",
        f"IDA_INPUT_SIZE={identity['size']}",
        f"IDA_INPUT_SHA256={identity['sha256']}",
        f"IDA_IMAGEBASE=0x{identity['imagebase']:X}",
        f"CORE_RUNTIME_SLIDE=0x{EXPECTED_CORE_SLIDE:X}",
        f"CORE_EXECUTABLE_SEGMENT_VM=0x{EXPECTED_CORE_CODE_SEGMENT_START:X}",
        f"CORE_EXECUTABLE_SEGMENT_SIZE=0x{EXPECTED_CORE_CODE_SEGMENT_SIZE:X}",
        f"CANDIDATE_EA_FORMULA=runtime_va-0x{EXPECTED_CORE_SLIDE:X}",
        f"TARGETS_TOTAL={len(results)}",
        "IDA_INPUT_IDENTITY=PASS",
        "",
        "PER-TARGET READ-ONLY IDA OBSERVATIONS",
    ]
    for result in results:
        append_target_report(lines, result)
    lines.extend([
        "",
        "FINAL SUMMARY",
        f"TARGET_TRANSLATION_MATCHED={sum(r['status'] == 'BYTE_MATCH' for r in results)}/{len(results)}",
        f"TARGET_BYTE_MATCHED={byte_matches}/{len(results)}",
        f"TARGET_EXECUTABLE_SEGMENT={executable_matches}/{len(results)}",
        f"EXACT_FUNCTION_START={exact_functions}",
        f"INSIDE_EXISTING_FUNCTION={inside_functions}",
        f"NO_DEFINED_FUNCTION={no_functions}",
        f"FUNCTION_DISASSEMBLY_COMPLETE={complete_disasm}",
        f"FUNCTION_DISASSEMBLY_TRUNCATED={truncated_disasm}",
        f"CP75_STATUS={'COMPLETE' if len(results)==31 and byte_matches==31 else 'PARTIAL'}",
        "CONSTRUCTFN_IDENTIFIED=NO",
        "FPropertyLayoutValidated=NO",
        "STAGE_2=OPEN",
        "STAGE_3_UFUNCTION=BLOCKED",
        "IDA_ACCESSED=YES",
        "IDB_MODIFIED=NO",
        "RENAMES=0 COMMENTS=0 PATCHES=0 TYPES=0 STRUCTURES=0 SEGMENTS=0 FLAGS=0 FUNCTIONS_CREATED=0",
        "CORE_READ=NO",
        "SQLITE_READ=NO",
        "LIVE_PROCESS_ACCESS=NO",
        "DEBUGGER_USED=NO",
        "GAME_MEMORY_WRITTEN=NO",
    ])
    return "\n".join(lines) + "\n", identity, cp74_summary, results


def self_test() -> None:
    if EXPECTED_CORE_SLIDE != 0x4D0000:
        fail("Unexpected slide constant")
    if len(EXPECTED_CLASSES) != 31 or len(set(EXPECTED_CLASSES)) != 31:
        fail("Expected 31 unique descriptor classes")
    if CP74_REPORT_BYTES != 17_985 or len(CP74_REPORT_SHA256) != 64:
        fail("CP74 report byte/hash controls invalid")
    if len(CP74_REPORT_GIT_BLOB) != 40 or len(CONTRACT_BLOB) != 40:
        fail("CP75 Git blob constants invalid")
    sample = 0x1017A6654
    if sample - EXPECTED_CORE_SLIDE != 0x1012D6654:
        fail("Candidate EA translation self-test failed")
    if len(bytes.fromhex("ff8301d1fa6701a9f85f02a9f65703a9")) != 16:
        fail("16-byte target-window control failed")
    print("CP75_SELF_TEST=PASS")
    print("CP75_SELF_TEST_CASES=5")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cp74-report", type=Path, default=CP74_LOCAL_REPORT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        self_test()
        return 0
    try:
        REPORT[:] = []
        report_text, identity, summary, results = run_probe(args.cp74_report)
        finalize_archive(report_text, identity, summary, results)
        print(report_text, end="")
        return 0
    except Exception as exc:
        failure = "\n".join([
            "SILVER PALACE CP75 PROBE FAILURE",
            f"CP75_TAG={TAG}",
            f"ERROR={type(exc).__name__}: {exc}",
            "TRACEBACK:",
            traceback.format_exc().rstrip(),
            "IDA_ACCESSED=YES" if IDA_API_AVAILABLE else "IDA_ACCESSED=NO",
            "IDB_MODIFIED=NO",
            "RENAMES=0 COMMENTS=0 PATCHES=0 TYPES=0 STRUCTURES=0 SEGMENTS=0 FLAGS=0 FUNCTIONS_CREATED=0",
            "CORE_READ=NO SQLITE_READ=NO LIVE_PROCESS_ACCESS=NO DEBUGGER_USED=NO GAME_MEMORY_WRITTEN=NO",
            "CONSTRUCTFN_IDENTIFIED=NO",
            "FPropertyLayoutValidated=NO",
            "STAGE_2=OPEN",
            "STAGE_3_UFUNCTION=BLOCKED",
        ]) + "\n"
        failure_path = TMP / f"SilverPalace_FFieldClass_ConstructFn_IDA_Association_CP75_FAILURE_{TAG}.txt"
        if not failure_path.exists():
            failure_path.write_text(failure, encoding="utf-8")
            copy_clipboard(failure)
        failure_bytes = failure_path.read_bytes()
        failure_log = TMP / f"SilverPalace_FFieldClass_ConstructFn_IDA_Association_CP75_FAILURE_Terminal_{TAG}.txt"
        failure_log.write_text(failure + "\n", encoding="utf-8")
        failure_archive = archive_with_gh(
            "archive/reports/probes/" + failure_path.name, failure_bytes
        )
        log_archive = archive_with_gh(
            "archive/reports/probes/" + failure_log.name, failure_log.read_bytes()
        )
        failure_receipt = TMP / f"SilverPalace_FFieldClass_ConstructFn_IDA_Association_CP75_FAILURE_Finalization_{TAG}.txt"
        receipt_text = "\n".join([
            "SILVER PALACE CP75 FAILURE FINALIZATION RECEIPT",
            f"CP75_TAG={TAG}",
            "IDB_MODIFIED=NO",
            f"FAILURE_REPORT_ARCHIVE={json.dumps(failure_archive, sort_keys=True)}",
            f"FAILURE_LOG_ARCHIVE={json.dumps(log_archive, sort_keys=True)}",
            "CONSTRUCTFN_IDENTIFIED=NO",
            "FPropertyLayoutValidated=NO",
            "STAGE_2=OPEN",
            "STAGE_3_UFUNCTION=BLOCKED",
        ]) + "\n"
        failure_receipt.write_text(receipt_text, encoding="utf-8")
        receipt_archive = archive_with_gh(
            "archive/reports/probes/" + failure_receipt.name,
            receipt_text.encode("utf-8")
        )
        print(f"FAILURE_REPORT_ARCHIVE={failure_archive.get('status')}", file=sys.stderr)
        print(f"FAILURE_LOG_ARCHIVE={log_archive.get('status')}", file=sys.stderr)
        print(f"FAILURE_RECEIPT_ARCHIVE={receipt_archive.get('status')}", file=sys.stderr)
        print(failure, file=sys.stderr)
        print(f"FAILURE_REPORT_LOCAL={failure_path}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
