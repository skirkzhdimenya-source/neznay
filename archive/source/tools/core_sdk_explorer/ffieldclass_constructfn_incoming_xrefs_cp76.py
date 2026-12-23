#!/usr/bin/env python3
from __future__ import annotations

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
    import ida_idaapi
    import ida_nalt
    import ida_segment
    import idautils
    import idc
    IDA_API_AVAILABLE = True
except Exception:
    ida_bytes = None
    ida_funcs = None
    ida_idaapi = None
    ida_nalt = None
    ida_segment = None
    idautils = None
    idc = None
    IDA_API_AVAILABLE = False

REPO = "skirkzhdimenya-source/neznay"
BRANCH = "main"
J_TXT_BLOB = "14e89f27bdb478bc3e0357b42366823d5b2cc785"
CONTRACT_PATH = "archive/docs/CP76_FFIELDCLASS_CONSTRUCTFN_INCOMING_XREF_CONTRACT.md"
CONTRACT_BLOB = "dec73db694ac7b4e6d4f0098fa0cd1114063418b"

CP75_REPORT_PATH = (
    "archive/reports/probes/"
    "SilverPalace_FFieldClass_ConstructFn_IDA_Association_CP75_"
    "20261223_080201_63079.txt"
)
CP75_REPORT_BYTES = 175_983
CP75_REPORT_SHA256 = "7196c9b2812839a3a561945838170ebc75c7ee79bf4f0ecfe63be6bca2127514"
CP75_REPORT_GIT_BLOB = "c9c6328064827cb86fdf4b1417df4eb665301ede"
CP75_LOCAL_REPORT = Path("/tmp") / Path(CP75_REPORT_PATH).name

EXPECTED_INPUT_PATH = (
    "/Users/denisrazuvaev/Library/Containers/io.playcover.PlayCover/Applications/"
    "com.elementagames.silverpalace.apple.app/SilverPalaceClient"
)
EXPECTED_INPUT_SIZE = 223_521_760
EXPECTED_INPUT_SHA256 = "978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b"
EXPECTED_IMAGEBASE = 0x100000000
IDA_EXECUTE_PERMISSION = 0x4

MAX_XREFS_PER_TARGET = 64
MAX_CONTEXT_BEFORE = 4
MAX_CONTEXT_AFTER = 8
MAX_CONTEXT_FUNCTIONS = 128

TAG = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S") + f"_{os.getpid()}"
TMP = Path("/tmp")
OUTPUT = TMP / f"SilverPalace_FFieldClass_ConstructFn_Incoming_Xrefs_CP76_{TAG}.txt"
TERMINAL_LOG = TMP / f"SilverPalace_FFieldClass_ConstructFn_Incoming_Xrefs_CP76_Terminal_{TAG}.txt"
RECEIPT = TMP / f"SilverPalace_FFieldClass_ConstructFn_Incoming_Xrefs_CP76_Finalization_{TAG}.txt"

EVENTS: list[str] = []
EXPANDED_CONTEXT_FUNCTIONS: set[int] = set()


def emit(value: str = "") -> None:
    line = str(value)
    print(line, flush=True)
    EVENTS.append(line)


def git_blob_sha(data: bytes) -> str:
    return hashlib.sha1(
        b"blob " + str(len(data)).encode("ascii") + b"\0" + data
    ).hexdigest()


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


def parse_cp75_report(report_path: Path) -> tuple[list[dict], dict]:
    if not report_path.is_file():
        fail(f"Pinned CP75 report is missing: {report_path}")

    raw = report_path.read_bytes()
    if len(raw) != CP75_REPORT_BYTES:
        fail(f"CP75 report byte count mismatch: {len(raw)}")

    digest = sha256_bytes(raw)
    blob = git_blob_sha(raw)
    if digest != CP75_REPORT_SHA256:
        fail(f"CP75 report SHA-256 mismatch: {digest}")
    if blob != CP75_REPORT_GIT_BLOB:
        fail(f"CP75 report Git blob mismatch: {blob}")

    text = raw.decode("utf-8", "strict")
    lines = text.splitlines()
    required_summary = (
        "TARGETS_TOTAL=31",
        "TARGET_BYTE_MATCHED=31/31",
        "TARGET_EXECUTABLE_SEGMENT=31/31",
        "EXACT_FUNCTION_START=31",
        "INSIDE_EXISTING_FUNCTION=0",
        "NO_DEFINED_FUNCTION=0",
        "FUNCTION_DISASSEMBLY_COMPLETE=31",
        "FUNCTION_DISASSEMBLY_TRUNCATED=0",
        "CP75_STATUS=COMPLETE",
        "IDB_MODIFIED=NO",
    )
    for item in required_summary:
        if item not in lines:
            fail(f"CP75 required summary control is missing: {item}")

    header_re = re.compile(
        r"^TARGET class=(\S+) runtime_va=(0x[0-9A-Fa-f]+) ida_ea=(0x[0-9A-Fa-f]+)$"
    )
    rows = []
    for index, line in enumerate(lines):
        match = header_re.match(line)
        if not match:
            continue

        next_target = next(
            (
                j for j in range(index + 1, len(lines))
                if lines[j].startswith("TARGET class=")
                or lines[j] == "FINAL SUMMARY"
            ),
            len(lines),
        )
        block = lines[index + 1:next_target]

        def value(prefix: str) -> str | None:
            found = [x[len(prefix):] for x in block if x.startswith(prefix)]
            if len(found) != 1:
                return None
            return found[0]

        name = match.group(1)
        runtime_va = int(match.group(2), 16)
        ida_ea = int(match.group(3), 16)
        status = value("  TARGET_STATUS=")
        byte_match = value("  BYTE_MATCH=")
        function_status = value("  FUNCTION_STATUS=")
        function_start = value("  FUNCTION_START=")
        function_name = value("  FUNCTION_NAME=")

        if status != "BYTE_MATCH" or byte_match != "YES":
            fail(f"CP75 target is not a verified byte match: {name}")
        if function_status != "EXACT_FUNCTION_START":
            fail(f"CP75 target is not an exact function start: {name}")
        if function_start is None or int(function_start, 16) != ida_ea:
            fail(f"CP75 function-start EA mismatch: {name}")
        if not function_name:
            fail(f"CP75 function name is absent: {name}")

        rows.append({
            "name": name,
            "runtime_va": runtime_va,
            "ida_ea": ida_ea,
            "cp75_function_name": function_name,
        })

    if len(rows) != 31:
        fail(f"Expected 31 CP75 targets, parsed {len(rows)}")
    if len({x["name"] for x in rows}) != 31:
        fail("CP75 target class names are not unique")
    if len({x["ida_ea"] for x in rows}) != 31:
        fail("CP75 target IDA EAs are not unique")
    if len({x["runtime_va"] for x in rows}) != 31:
        fail("CP75 target runtime VAs are not unique")

    return rows, {
        "bytes": len(raw),
        "sha256": digest,
        "git_blob": blob,
        "path": CP75_REPORT_PATH,
    }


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
    if str(input_path) != EXPECTED_INPUT_PATH:
        fail(f"IDA input path mismatch: {input_path}")
    if size != EXPECTED_INPUT_SIZE:
        fail(f"IDA input size mismatch: {size}")
    if digest != EXPECTED_INPUT_SHA256:
        fail(f"IDA input SHA-256 mismatch: {digest}")
    if imagebase != EXPECTED_IMAGEBASE:
        fail(f"IDA imagebase mismatch: 0x{imagebase:X}")
    return result


def segment_info(ea: int) -> dict | None:
    try:
        seg = ida_segment.getseg(int(ea))
    except Exception:
        return None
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
        "executable": bool(perm & IDA_EXECUTE_PERMISSION),
    }


def function_info(ea: int) -> dict | None:
    try:
        fn = ida_funcs.get_func(int(ea))
    except Exception:
        fn = None
    if fn is None:
        return None
    start = int(fn.start_ea)
    end = int(fn.end_ea)
    if end <= start:
        return {
            "start": start,
            "end": end,
            "size": 0,
            "name": "<invalid-bounds>",
        }
    try:
        name = idc.get_func_name(start) or idc.get_name(start) or "<unnamed>"
    except Exception:
        name = "<name-unavailable>"
    return {
        "start": start,
        "end": end,
        "size": end - start,
        "name": name,
    }


def xref_type_name(type_code: int) -> str:
    try:
        name = idautils.XrefTypeName(int(type_code))
        if name:
            return str(name)
    except Exception:
        pass
    return f"UNKNOWN_TYPE_{int(type_code)}"


def classify_xref_type(type_name: str) -> str:
    if type_name.startswith("Code_"):
        return "CODE"
    if type_name.startswith("Data_"):
        return "DATA"
    return "UNKNOWN"


def source_context(frm: int, owner: dict) -> tuple[str, list[dict]]:
    start = owner["start"]
    end = owner["end"]
    badaddr = int(getattr(ida_idaapi, "BADADDR", 0xFFFFFFFFFFFFFFFF))

    before = []
    cursor = int(frm)
    for _ in range(MAX_CONTEXT_BEFORE):
        try:
            prev = int(idc.prev_head(cursor, start))
        except Exception:
            break
        if prev == cursor or prev == badaddr or prev < start or prev >= end:
            break
        before.append(prev)
        cursor = prev
    before.reverse()

    after = []
    cursor = int(frm)
    for _ in range(MAX_CONTEXT_AFTER):
        try:
            nxt = int(idc.next_head(cursor, end))
        except Exception:
            break
        if nxt == cursor or nxt == badaddr or nxt < start or nxt >= end:
            break
        after.append(nxt)
        cursor = nxt

    addresses = before + [int(frm)] + after
    items = []
    for ea in addresses:
        try:
            text = idc.generate_disasm_line(ea, 0) or "<no-disassembly>"
        except Exception as exc:
            text = f"<disassembly-error:{type(exc).__name__}>"
        items.append({"ea": ea, "text": text})
    return "COMPLETE", items


def inspect_source_qword(frm: int, seg: dict | None, target_ea: int) -> dict:
    if seg is None:
        return {"status": "NO_SOURCE_SEGMENT"}
    if seg["executable"]:
        return {"status": "NOT_APPLICABLE_EXECUTABLE_SOURCE"}
    if frm < seg["start"] or frm + 8 > seg["end"]:
        return {"status": "SOURCE_SEGMENT_DOES_NOT_COVER_8_BYTES"}

    try:
        raw = ida_bytes.get_bytes(int(frm), 8)
    except Exception as exc:
        return {"status": f"READ_ERROR:{type(exc).__name__}"}
    if raw is None:
        return {"status": "UNAVAILABLE"}
    raw = bytes(raw)
    if len(raw) != 8:
        return {"status": f"SHORT_READ:{len(raw)}"}

    value = int.from_bytes(raw, "little")
    return {
        "status": "OK",
        "raw": raw.hex(),
        "value": value,
        "equals_target": value == int(target_ea),
    }


def inspect_target_xrefs(row: dict) -> dict:
    target_ea = row["ida_ea"]
    current_fn = function_info(target_ea)
    if current_fn is None or current_fn["start"] != target_ea:
        return {
            "name": row["name"],
            "runtime_va": row["runtime_va"],
            "ida_ea": target_ea,
            "cp75_function_name": row["cp75_function_name"],
            "current_function": current_fn,
            "status": "TARGET_FUNCTION_BOUNDARY_MISMATCH",
            "xrefs_returned": 0,
            "xrefs_code_returned": 0,
            "xrefs_data_returned": 0,
            "xrefs_unknown_returned": 0,
            "xrefs": [],
            "error": None,
        }

    try:
        refs = list(idautils.XrefsTo(int(target_ea), 0))
    except Exception as exc:
        return {
            "name": row["name"],
            "runtime_va": row["runtime_va"],
            "ida_ea": target_ea,
            "cp75_function_name": row["cp75_function_name"],
            "current_function": current_fn,
            "status": "XREF_ENUMERATION_ERROR",
            "xrefs_returned": 0,
            "xrefs_code_returned": 0,
            "xrefs_data_returned": 0,
            "xrefs_unknown_returned": 0,
            "xrefs": [],
            "error": f"{type(exc).__name__}: {exc}",
        }

    refs.sort(key=lambda x: (
        int(getattr(x, "frm", 0)),
        int(getattr(x, "type", -1)),
        int(getattr(x, "to", target_ea)),
    ))
    all_categories = [
        classify_xref_type(xref_type_name(int(getattr(xref, "type", -1))))
        for xref in refs
    ]
    code_returned = sum(category == "CODE" for category in all_categories)
    data_returned = sum(category == "DATA" for category in all_categories)
    unknown_returned = sum(category == "UNKNOWN" for category in all_categories)
    emitted = []
    for xref in refs[:MAX_XREFS_PER_TARGET]:
        frm = int(xref.frm)
        to = int(getattr(xref, "to", target_ea))
        type_code = int(getattr(xref, "type", -1))
        type_name = xref_type_name(type_code)
        category = classify_xref_type(type_name)
        seg = segment_info(frm)
        owner = function_info(frm)
        try:
            disasm = idc.generate_disasm_line(frm, 0) or "<no-disassembly>"
        except Exception as exc:
            disasm = f"<disassembly-error:{type(exc).__name__}>"

        qword = inspect_source_qword(frm, seg, target_ea)
        if owner is None:
            context_status = "NO_OWNER_FUNCTION"
            context = []
        elif owner["start"] in EXPANDED_CONTEXT_FUNCTIONS:
            context_status = "ALREADY_CAPTURED_FOR_OWNER_FUNCTION"
            context = []
        elif len(EXPANDED_CONTEXT_FUNCTIONS) >= MAX_CONTEXT_FUNCTIONS:
            context_status = "SKIPPED_GLOBAL_CONTEXT_CAP"
            context = []
        else:
            EXPANDED_CONTEXT_FUNCTIONS.add(owner["start"])
            context_status, context = source_context(frm, owner)

        emitted.append({
            "from": frm,
            "to": to,
            "type_code": type_code,
            "type_name": type_name,
            "category": category,
            "segment": seg,
            "owner": owner,
            "disasm": disasm,
            "source_qword": qword,
            "context_status": context_status,
            "context": context,
        })

    return {
        "name": row["name"],
        "runtime_va": row["runtime_va"],
        "ida_ea": target_ea,
        "cp75_function_name": row["cp75_function_name"],
        "current_function": current_fn,
        "status": "OK",
        "xrefs_returned": len(refs),
        "xrefs_code_returned": code_returned,
        "xrefs_data_returned": data_returned,
        "xrefs_unknown_returned": unknown_returned,
        "xrefs_emitted": len(emitted),
        "xrefs_omitted": max(0, len(refs) - len(emitted)),
        "xrefs": emitted,
        "error": None,
    }


def append_target_report(lines: list[str], result: dict) -> None:
    current = result["current_function"]
    if current is None:
        current_text = "NONE"
    else:
        current_text = (
            f"name={current['name']} start=0x{current['start']:X} "
            f"end=0x{current['end']:X} size=0x{current['size']:X}"
        )
    lines.extend([
        "",
        f"TARGET class={result['name']} runtime_va=0x{result['runtime_va']:X} ida_ea=0x{result['ida_ea']:X}",
        f"  CP75_FUNCTION_NAME={result['cp75_function_name']}",
        f"  CURRENT_IDA_FUNCTION={current_text}",
        f"  TARGET_XREF_STATUS={result['status']}",
        f"  XREFS_RETURNED={result['xrefs_returned']}",
        f"  XREFS_CODE_RETURNED={result['xrefs_code_returned']}",
        f"  XREFS_DATA_RETURNED={result['xrefs_data_returned']}",
        f"  XREFS_UNKNOWN_RETURNED={result['xrefs_unknown_returned']}",
    ])
    if result["error"]:
        lines.append(f"  XREF_ERROR={result['error']}")
    if result["status"] != "OK":
        return

    lines.extend([
        f"  XREFS_EMITTED={result['xrefs_emitted']}",
        f"  XREFS_OMITTED={result['xrefs_omitted']}",
    ])
    for index, item in enumerate(result["xrefs"]):
        seg = item["segment"]
        if seg is None:
            seg_text = "NONE"
        else:
            seg_text = (
                f"name={seg['name']} start=0x{seg['start']:X} "
                f"end=0x{seg['end']:X} perm=0x{seg['perm']:X} "
                f"executable={'YES' if seg['executable'] else 'NO'}"
            )
        owner = item["owner"]
        if owner is None:
            owner_text = "NONE"
        else:
            owner_text = (
                f"name={owner['name']} start=0x{owner['start']:X} "
                f"end=0x{owner['end']:X} size=0x{owner['size']:X}"
            )

        lines.extend([
            f"  XREF[{index:02d}] from=0x{item['from']:X} to=0x{item['to']:X}",
            f"    XREF_TYPE_CODE={item['type_code']}",
            f"    XREF_TYPE_NAME={item['type_name']}",
            f"    XREF_CATEGORY={item['category']}",
            f"    SOURCE_SEGMENT={seg_text}",
            f"    SOURCE_FUNCTION={owner_text}",
            f"    SOURCE_DISASM={item['disasm']}",
            f"    SOURCE_QWORD_STATUS={item['source_qword']['status']}",
        ])
        qword = item["source_qword"]
        if qword["status"] == "OK":
            lines.extend([
                f"    SOURCE_QWORD_RAW={qword['raw']}",
                f"    SOURCE_QWORD_VALUE=0x{qword['value']:016X}",
                f"    RAW_QWORD_EQUALS_TARGET={'YES' if qword['equals_target'] else 'NO'}",
            ])
        lines.append(f"    CONTEXT_STATUS={item['context_status']}")
        for ctx in item["context"]:
            lines.append(f"    CTX ea=0x{ctx['ea']:X} text={ctx['text']}")


def copy_clipboard(text: str) -> str:
    try:
        process = subprocess.run(
            ["pbcopy"],
            input=text.encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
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

    work = TMP / f"cp76_archive_{TAG}"
    work.mkdir(parents=True, exist_ok=True)

    def call(args: list[str], check: bool = True) -> tuple[int, bytes, str]:
        process = subprocess.run(
            [gh] + args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        error = process.stderr.decode("utf-8", "replace")
        if check and process.returncode:
            raise RuntimeError(
                f"gh command failed ({process.returncode}): {error[-1200:]}"
            )
        return process.returncode, process.stdout, error

    try:
        rc, _, error = call(["auth", "status"], check=False)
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
        expected_blob = git_blob_sha(data)
        if exists_rc == 0:
            existing = json.loads(existing_raw)
            if existing.get("sha") != expected_blob:
                raise RuntimeError(f"Refusing to overwrite existing archive path: {relative_path}")
            _, readback, _ = call([
                "api", "-H", "Accept: application/vnd.github.raw",
                endpoint + "?ref=" + BRANCH,
            ])
            if readback != data:
                raise RuntimeError(f"Existing archive bytes differ: {relative_path}")
            status = "ALREADY_PRESENT_VERIFIED"
            blob = expected_blob
            commit = "ALREADY_PRESENT"
        else:
            if "404" not in exists_error:
                raise RuntimeError(f"Archive existence check failed: {exists_error[-1200:]}")
            payload = {
                "message": f"Archive Silver Palace CP76 {Path(relative_path).name}",
                "content": __import__("base64").b64encode(data).decode("ascii"),
                "branch": BRANCH,
            }
            payload_path = work / (Path(relative_path).name + ".json")
            payload_path.write_text(
                json.dumps(payload, separators=(",", ":")),
                encoding="utf-8",
            )
            _, uploaded_raw, _ = call([
                "api", "--method", "PUT", endpoint, "--input", str(payload_path)
            ])
            uploaded = json.loads(uploaded_raw)
            blob = uploaded.get("content", {}).get("sha")
            if blob != expected_blob:
                raise RuntimeError(f"Uploaded Git blob mismatch: {blob}")
            _, readback, _ = call([
                "api", "-H", "Accept: application/vnd.github.raw",
                endpoint + "?ref=" + BRANCH,
            ])
            if readback != data:
                raise RuntimeError(f"Byte-identical archive readback failed: {relative_path}")
            commit = uploaded.get("commit", {}).get("sha")
            status = "UPLOADED_AND_VERIFIED"

        _, tree_raw, _ = call([
            "api", f"repos/{REPO}/git/trees/{BRANCH}?recursive=1"
        ])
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


def finalize_archive(report_text: str, identity: dict, summary: dict, results: list[dict]) -> dict:
    for path in (OUTPUT, TERMINAL_LOG, RECEIPT):
        if path.exists():
            fail(f"Refusing to overwrite existing CP76 output: {path}")

    report_bytes = report_text.encode("utf-8")
    with OUTPUT.open("xb") as handle:
        handle.write(report_bytes)
    clipboard_status = copy_clipboard(report_text)

    EVENTS.extend([
        f"CP76_TAG={TAG}",
        f"CP76_REPORT={OUTPUT}",
        f"CP76_REPORT_BYTES={len(report_bytes)}",
        f"CP76_REPORT_SHA256={sha256_bytes(report_bytes)}",
        f"CP76_REPORT_GIT_BLOB={git_blob_sha(report_bytes)}",
        f"CLIPBOARD_STATUS={clipboard_status}",
    ])
    terminal_text = "\n".join(EVENTS) + "\n" + report_text
    TERMINAL_LOG.write_text(terminal_text, encoding="utf-8")

    report_archive = archive_with_gh(
        "archive/reports/probes/" + OUTPUT.name,
        report_bytes,
    )
    terminal_archive = archive_with_gh(
        "archive/reports/probes/" + TERMINAL_LOG.name,
        TERMINAL_LOG.read_bytes(),
    )

    xrefs_total = sum(r["xrefs_returned"] for r in results)
    code_total = sum(r["xrefs_code_returned"] for r in results)
    data_total = sum(r["xrefs_data_returned"] for r in results)
    unknown_total = sum(r["xrefs_unknown_returned"] for r in results)
    data_pointer_matches = sum(
        x["source_qword"].get("equals_target") is True
        for r in results for x in r["xrefs"]
    )
    status = "COMPLETE" if all(r["status"] == "OK" for r in results) else "PARTIAL"
    receipt_lines = [
        "SILVER PALACE CP76 FINALIZATION RECEIPT",
        f"CP76_TAG={TAG}",
        f"CP76_STATUS={status}",
        "IDA_READ_ONLY=YES",
        f"IDA_INPUT_PATH={identity['path']}",
        f"IDA_INPUT_SIZE={identity['size']}",
        f"IDA_INPUT_SHA256={identity['sha256']}",
        f"IDA_IMAGEBASE=0x{identity['imagebase']:X}",
        f"CP75_REPORT_BLOB={summary['git_blob']}",
        f"TARGETS_TOTAL={len(results)}",
        f"TARGETS_WITH_XREFS={sum(r['xrefs_returned'] > 0 for r in results)}",
        f"XREFS_TOTAL={xrefs_total}",
        f"CODE_XREFS={code_total}",
        f"DATA_XREFS={data_total}",
        f"UNKNOWN_XREFS={unknown_total}",
        f"TARGETS_WITH_DATA_POINTER_MATCH={sum(any(x['source_qword'].get('equals_target') is True for x in r['xrefs']) for r in results)}",
        "DATA_POINTER_MATCH_SCOPE=EMITTED_XREF_ROWS_ONLY; OMITTED_XREFS_NOT_QWORD_READ",
        f"DATA_POINTER_MATCH_ROWS={data_pointer_matches}",
        "IDB_MODIFIED=NO",
        "RENAMES=0 COMMENTS=0 PATCHES=0 TYPES=0 ENUMS=0 STRUCTURES=0 SEGMENTS=0 FLAGS=0 FUNCTIONS_CREATED=0 XREFS_CREATED=0 DATA_ITEMS_CREATED=0",
        "CORE_READ=NO SQLITE_READ=NO LIVE_PROCESS_ACCESS=NO DEBUGGER_USED=NO FRIDA_USED=NO GAME_MEMORY_WRITTEN=NO",
        "CONSTRUCTFN_IDENTIFIED=NO",
        "FPropertyLayoutValidated=NO",
        "STAGE_2=OPEN",
        "STAGE_3_UFUNCTION=BLOCKED",
        "REPORT_ARCHIVE=" + json.dumps(report_archive, sort_keys=True),
        "TERMINAL_LOG_ARCHIVE=" + json.dumps(terminal_archive, sort_keys=True),
    ]
    receipt_text = "\n".join(receipt_lines) + "\n"
    RECEIPT.write_text(receipt_text, encoding="utf-8")
    receipt_archive = archive_with_gh(
        "archive/reports/probes/" + RECEIPT.name,
        receipt_text.encode("utf-8"),
    )
    return {
        "report": report_archive,
        "terminal": terminal_archive,
        "receipt": receipt_archive,
        "status": status,
    }


def run_probe(report_path: Path = CP75_LOCAL_REPORT) -> tuple[str, dict, dict, list[dict]]:
    if not IDA_API_AVAILABLE:
        fail("IDA Python APIs are unavailable; run from the existing SilverPalaceClient IDA database")

    rows, cp75_summary = parse_cp75_report(report_path)
    identity = input_identity()

    EXPANDED_CONTEXT_FUNCTIONS.clear()
    results = [inspect_target_xrefs(row) for row in rows]

    xrefs_total = sum(r["xrefs_returned"] for r in results)
    targets_with_xrefs = sum(r["xrefs_returned"] > 0 for r in results)
    code_total = sum(r["xrefs_code_returned"] for r in results)
    data_total = sum(r["xrefs_data_returned"] for r in results)
    unknown_total = sum(r["xrefs_unknown_returned"] for r in results)
    data_pointer_matches = sum(
        x["source_qword"].get("equals_target") is True
        for r in results for x in r["xrefs"]
    )
    targets_with_data_match = sum(
        any(x["source_qword"].get("equals_target") is True for x in r["xrefs"])
        for r in results
    )
    enumeration_errors = sum(r["status"] != "OK" for r in results)
    status = "COMPLETE" if enumeration_errors == 0 else "PARTIAL"

    lines = [
        "SILVER PALACE FFIELDCLASS CONSTRUCTFN INCOMING XREF PROVENANCE — CP76",
        f"CP76_TAG={TAG}",
        f"CONTRACT_PATH={CONTRACT_PATH}",
        f"CONTRACT_BLOB={CONTRACT_BLOB}",
        f"CP75_REPORT_PATH={cp75_summary['path']}",
        f"CP75_REPORT_BYTES={cp75_summary['bytes']}",
        f"CP75_REPORT_SHA256={cp75_summary['sha256']}",
        f"CP75_REPORT_GIT_BLOB={cp75_summary['git_blob']}",
        f"IDA_INPUT_PATH={identity['path']}",
        f"IDA_INPUT_SIZE={identity['size']}",
        f"IDA_INPUT_SHA256={identity['sha256']}",
        f"IDA_IMAGEBASE=0x{identity['imagebase']:X}",
        "XREF_API=idautils.XrefsTo(ea, 0)",
        "XREF_TYPE_API=idautils.XrefTypeName(typecode)",
        f"MAX_XREFS_PER_TARGET={MAX_XREFS_PER_TARGET}",
        f"MAX_CONTEXT_BEFORE={MAX_CONTEXT_BEFORE}",
        f"MAX_CONTEXT_AFTER={MAX_CONTEXT_AFTER}",
        f"MAX_CONTEXT_FUNCTIONS={MAX_CONTEXT_FUNCTIONS}",
        f"TARGETS_TOTAL={len(results)}",
        "",
        "PER-TARGET INCOMING XREF OBSERVATIONS",
    ]
    for result in results:
        append_target_report(lines, result)

    lines.extend([
        "",
        "FINAL SUMMARY",
        f"TARGETS_WITH_XREFS={targets_with_xrefs}",
        f"XREFS_TOTAL={xrefs_total}",
        f"CODE_XREFS={code_total}",
        f"DATA_XREFS={data_total}",
        f"UNKNOWN_XREFS={unknown_total}",
        f"TARGETS_WITH_DATA_POINTER_MATCH={targets_with_data_match}",
        f"DATA_POINTER_MATCH_ROWS={data_pointer_matches}",
        "DATA_POINTER_MATCH_SCOPE=EMITTED_XREF_ROWS_ONLY; OMITTED_XREFS_NOT_QWORD_READ",
        f"EXPANDED_CONTEXT_FUNCTIONS={len(EXPANDED_CONTEXT_FUNCTIONS)}",
        f"TARGET_XREF_ENUMERATION_ERRORS={enumeration_errors}",
        f"CP76_STATUS={status}",
        "CONSTRUCTFN_IDENTIFIED=NO",
        "FPropertyLayoutValidated=NO",
        "GETFIELDSIZE_IDENTIFIED=NO",
        "STAGE_2=OPEN",
        "STAGE_3_UFUNCTION=BLOCKED",
        "IDA_ACCESSED=YES",
        "IDB_MODIFIED=NO",
        "RENAMES=0 COMMENTS=0 PATCHES=0 TYPES=0 ENUMS=0 STRUCTURES=0 SEGMENTS=0 FLAGS=0 FUNCTIONS_CREATED=0 XREFS_CREATED=0 DATA_ITEMS_CREATED=0",
        "CORE_READ=NO",
        "SQLITE_READ=NO",
        "LIVE_PROCESS_ACCESS=NO",
        "DEBUGGER_USED=NO",
        "FRIDA_USED=NO",
        "GAME_MEMORY_WRITTEN=NO",
    ])
    return "\n".join(lines) + "\n", identity, cp75_summary, results


def main() -> None:
    try:
        if not IDA_API_AVAILABLE:
            fail("IDA Python APIs are unavailable")
        report_text, identity, summary, results = run_probe()
        archive_status = finalize_archive(report_text, identity, summary, results)
        xrefs_total = sum(r["xrefs_returned"] for r in results)
        code_total = sum(r["xrefs_code_returned"] for r in results)
        data_total = sum(r["xrefs_data_returned"] for r in results)
        print(
            "CP76 completed: "
            f"status={archive_status['status']} "
            f"targets={len(results)} xrefs={xrefs_total} "
            f"code={code_total} data={data_total} "
            f"report={OUTPUT.name}"
        )
        print(
            "CP76 archive: "
            f"report={archive_status['report'].get('status')} "
            f"terminal={archive_status['terminal'].get('status')} "
            f"receipt={archive_status['receipt'].get('status')}"
        )
    except Exception as exc:
        failure = "\n".join([
            "SILVER PALACE CP76 PROBE FAILURE",
            f"CP76_TAG={TAG}",
            f"ERROR={type(exc).__name__}: {exc}",
            "TRACEBACK:",
            traceback.format_exc().rstrip(),
            "IDA_ACCESSED=YES" if IDA_API_AVAILABLE else "IDA_ACCESSED=NO",
            "IDB_MODIFIED=NO",
            "RENAMES=0 COMMENTS=0 PATCHES=0 TYPES=0 ENUMS=0 STRUCTURES=0 SEGMENTS=0 FLAGS=0 FUNCTIONS_CREATED=0 XREFS_CREATED=0 DATA_ITEMS_CREATED=0",
            "CORE_READ=NO SQLITE_READ=NO LIVE_PROCESS_ACCESS=NO DEBUGGER_USED=NO FRIDA_USED=NO GAME_MEMORY_WRITTEN=NO",
            "CONSTRUCTFN_IDENTIFIED=NO",
            "FPropertyLayoutValidated=NO",
            "STAGE_2=OPEN",
            "STAGE_3_UFUNCTION=BLOCKED",
        ]) + "\n"
        failure_path = TMP / f"SilverPalace_FFieldClass_ConstructFn_Incoming_Xrefs_CP76_FAILURE_{TAG}.txt"
        if not failure_path.exists():
            failure_path.write_text(failure, encoding="utf-8")
            copy_clipboard(failure)
        failure_bytes = failure_path.read_bytes()
        failure_archive = archive_with_gh(
            "archive/reports/probes/" + failure_path.name,
            failure_bytes,
        )
        failure_log = TMP / f"SilverPalace_FFieldClass_ConstructFn_Incoming_Xrefs_CP76_FAILURE_Terminal_{TAG}.txt"
        failure_log.write_text(failure + "\n", encoding="utf-8")
        log_archive = archive_with_gh(
            "archive/reports/probes/" + failure_log.name,
            failure_log.read_bytes(),
        )
        failure_receipt = TMP / f"SilverPalace_FFieldClass_ConstructFn_Incoming_Xrefs_CP76_FAILURE_Finalization_{TAG}.txt"
        receipt_text = "\n".join([
            "SILVER PALACE CP76 FAILURE FINALIZATION RECEIPT",
            f"CP76_TAG={TAG}",
            "CP76_STATUS=FAILED",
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
            receipt_text.encode("utf-8"),
        )
        print(
            f"CP76 failed: {type(exc).__name__}: {exc}; "
            f"failure_report={failure_path.name}; "
            f"archive={failure_archive.get('status')}; "
            f"log={log_archive.get('status')}; "
            f"receipt={receipt_archive.get('status')}"
        )


if __name__ == "__main__":
    main()
