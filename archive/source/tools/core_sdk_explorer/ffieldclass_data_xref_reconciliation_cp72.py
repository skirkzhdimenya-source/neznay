#!/usr/bin/env python3
from __future__ import print_function

import base64
import collections
import datetime
import hashlib
import json
import shutil
import subprocess
import traceback
from pathlib import Path

import ida_bytes
import ida_funcs
import ida_nalt
import ida_segment
import ida_ua
import idautils
import idc

try:
    import ida_hexrays
    HEXRAYS_AVAILABLE = True
except Exception:
    ida_hexrays = None
    HEXRAYS_AVAILABLE = False

try:
    import ida_lines
except Exception:
    ida_lines = None

EXPECTED_IMAGEBASE = 0x100000000
EXPECTED_INPUT_SIZE = 223521760
EXPECTED_INPUT_SHA256 = "978739a2a278519231263e78320b4c9e70a69badddc076209b7ad227b019119b"
REPO = "skirkzhdimenya-source/neznay"
BRANCH = "main"
J_TXT_BLOB = "14e89f27bdb478bc3e0357b42366823d5b2cc785"
CP71_REPORT_BLOB = "56021954741f1dca725d3dd02f0f3f3be86b65ad"

DATA_XREF_ROWS = (
    ("BoolProperty", 0x10A2448CC, 0x10CAF4768),
    ("ClassProperty", 0x10A4A04BE, 0x10CAF4A50),
    ("DoubleProperty", 0x10A244914, 0x10CAF4320),
    ("DoubleProperty", 0x10A244914, 0x10CAF4730),
    ("EnumProperty", 0x10A244A5E, 0x10CAF4850),
    ("FloatProperty", 0x10A2448D9, 0x10B7F79B8),
    ("FloatProperty", 0x10A2448D9, 0x10B7F7E30),
    ("FloatProperty", 0x10A2448D9, 0x10CAF40E0),
    ("FloatProperty", 0x10A2448D9, 0x10CAF46C0),
    ("Int64Property", 0x10A2449CA, 0x10CAF42E8),
    ("Int64Property", 0x10A2449CA, 0x10CAF46F8),
    ("IntProperty", 0x10A2448C0, 0x10CAF4688),
    ("IntProperty", 0x10A2448C0, 0x10CAF5678),
    ("NameProperty", 0x10A2448F6, 0x10CAF47A8),
    ("ObjectProperty", 0x10A2448E7, 0x10CAF4A98),
)

EXPECTED_FUNCTIONS = (
    ("HYP_NameRegistry_Init", 0x101182B5C, 0x10118438C),
    ("HYP_NameRegistry_FindOrAdd", 0x10118438C, 0x1011845BC),
)

WINDOW_BEFORE = 0x40
WINDOW_AFTER = 0x40
MAX_GROUP_BYTES = 0x3000
MAX_QWORDS_PER_GROUP = MAX_GROUP_BYTES // 8
MAX_XREFS_PER_CELL = 16
MAX_XREFS_PER_TARGET = 8
MAX_FUNCTION_INSTRUCTIONS = 2048
MAX_PSEUDOCODE_FUNCTIONS = 2
MAX_PSEUDOCODE_CHARS = 30000

STAMP = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
OUTPUT = Path("/tmp/SilverPalace_FFieldClass_Data_Xref_CP72_" + STAMP + ".txt")
RECEIPT = Path("/tmp/SilverPalace_FFieldClass_Data_Xref_CP72_" + STAMP + "_Finalization.txt")
REPORT = [
    "SILVER PALACE FFIELDCLASS STATIC PROPERTY-NAME DATA-XREF RECONCILIATION — CP72",
    "Purpose: inspect the 15 actual static data-xref cells saved in CP71 and test whether they form any evidenced descriptor/registration table.",
    "This probe does not reuse the failed CP71 ByteProperty FFieldClass anchor or attempt alternate slide arithmetic.",
    "No class names, member offsets, table membership, ConstructFn roles, allocation sizes or GetFieldSize roles are inferred from proximity alone.",
    "IDB_MUTATION=FORBIDDEN",
    "CP71_REPORT_GIT_BLOB=%s" % CP71_REPORT_BLOB,
    "EXPECTED_IMAGEBASE=0x%X" % EXPECTED_IMAGEBASE,
    "EXPECTED_INPUT_SIZE=%d" % EXPECTED_INPUT_SIZE,
    "EXPECTED_INPUT_SHA256=%s" % EXPECTED_INPUT_SHA256,
    "DATA_XREF_EXPECTED_ROWS=%d" % len(DATA_XREF_ROWS),
    "WINDOW_BEFORE=0x%X" % WINDOW_BEFORE,
    "WINDOW_AFTER=0x%X" % WINDOW_AFTER,
    "MAX_GROUP_BYTES=0x%X" % MAX_GROUP_BYTES,
    "MAX_FUNCTION_INSTRUCTIONS=%d" % MAX_FUNCTION_INSTRUCTIONS,
    "MAX_PSEUDOCODE_CHARS=%d" % MAX_PSEUDOCODE_CHARS,
]


def add(value=""):
    REPORT.append(str(value))


def git_blob_sha(data):
    header = b"blob " + str(len(data)).encode("ascii") + b"\0"
    return hashlib.sha1(header + data).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_name(ea):
    try:
        return idc.get_name(int(ea)) or "<unnamed>"
    except Exception:
        return "<name-error>"


def function_info(ea):
    try:
        fn = ida_funcs.get_func(int(ea))
    except Exception:
        fn = None
    if fn is None:
        return None
    start = int(fn.start_ea)
    end = int(fn.end_ea)
    return {
        "start": start,
        "end": end,
        "size": end - start,
        "name": idc.get_func_name(start) or safe_name(start),
    }


def seg_info(ea):
    try:
        seg = ida_segment.get_segm_by_ea(int(ea))
        if seg is None:
            return None
        return {
            "name": ida_segment.get_segm_name(seg),
            "start": int(seg.start_ea),
            "end": int(seg.end_ea),
        }
    except Exception:
        return None


def refs_to(ea):
    try:
        return list(idautils.XrefsTo(int(ea), 0))
    except Exception as exc:
        add("XREFS_TO_ERROR ea=0x%X error=%s:%s" % (ea, type(exc).__name__, exc))
        return []


def refs_from(ea):
    try:
        return list(idautils.XrefsFrom(int(ea), 0))
    except Exception as exc:
        add("XREFS_FROM_ERROR ea=0x%X error=%s:%s" % (ea, type(exc).__name__, exc))
        return []


def find_expected_strings():
    wanted = {name: ea for name, ea, _ in DATA_XREF_ROWS}
    found = {}
    try:
        for item in idautils.Strings():
            try:
                value = str(item)
                ea = int(item.ea)
            except Exception:
                continue
            if value in wanted:
                found.setdefault(value, []).append(ea)
    except Exception as exc:
        add("STRING_ENUMERATION_ERROR=%s:%s" % (type(exc).__name__, exc))
    add("EXPECTED_DISTINCT_STRINGS=%d" % len(wanted))
    add("FOUND_DISTINCT_STRINGS=%d" % len(found))
    string_ok = True
    for name in sorted(wanted):
        addresses = sorted(set(found.get(name, [])))
        expected = wanted[name]
        status = "MATCH" if expected in addresses else "MISSING_OR_WRONG_EA"
        if status != "MATCH":
            string_ok = False
        add("STRING_VERIFY name=%r expected_ea=0x%X found=%r status=%s" % (
            name, expected, ["0x%X" % x for x in addresses], status))
    return string_ok, wanted


def validate_data_xref_rows():
    validated = []
    issues = []
    add("")
    add("A. REVALIDATE EXACT CP71 DATA-XREF ROWS")
    for name, string_ea, cell_ea in DATA_XREF_ROWS:
        refs = refs_to(string_ea)
        exact = [x for x in refs if int(x.frm) == cell_ea]
        seg = seg_info(cell_ea)
        row_ok = bool(exact)
        if not row_ok:
            issues.append((name, string_ea, cell_ea, "EXPECTED_SOURCE_XREF_MISSING"))
        validated.append({
            "name": name,
            "string_ea": string_ea,
            "cell_ea": cell_ea,
            "refs": exact,
            "all_refs": refs,
            "segment": seg,
            "ok": row_ok,
        })
        add("DATA_XREF_VERIFY name=%r string_ea=0x%X cell_ea=0x%X total_xrefs=%d exact_match=%s segment=%r" % (
            name, string_ea, cell_ea, len(refs), "YES" if row_ok else "NO", seg))
        for ref in exact:
            add("  EXACT_XREF from=0x%X to=0x%X type=%d disasm=%s" % (
                int(ref.frm), int(ref.to), int(getattr(ref, "type", -1)),
                idc.generate_disasm_line(int(ref.frm), 0) or "<no-disassembly>"))
        if not row_ok:
            add("  DATA_XREF_ROW_STATUS=CONTRACT_MISMATCH")
    add("DATA_XREF_VALIDATED_ROWS=%d" % sum(1 for x in validated if x["ok"]))
    add("DATA_XREF_FAILED_ROWS=%d" % len(issues))
    add("DATA_XREF_CONTRACT_MATCH=%s" % ("YES" if not issues else "NO"))
    return validated, issues


def build_window_groups(rows):
    intervals = []
    for row in rows:
        seg = row["segment"]
        if seg is None:
            continue
        start = max(seg["start"], row["cell_ea"] - WINDOW_BEFORE)
        end = min(seg["end"], row["cell_ea"] + 8 + WINDOW_AFTER)
        if end <= start:
            continue
        intervals.append({
            "segment": seg["name"],
            "segment_start": seg["start"],
            "segment_end": seg["end"],
            "start": start,
            "end": end,
            "cells": [row["cell_ea"]],
        })
    intervals.sort(key=lambda x: (x["segment"], x["start"]))
    groups = []
    for interval in intervals:
        same_segment = (
            groups
            and groups[-1]["segment"] == interval["segment"]
            and groups[-1]["segment_start"] == interval["segment_start"]
            and groups[-1]["segment_end"] == interval["segment_end"]
        )
        if same_segment and interval["start"] <= groups[-1]["end"]:
            groups[-1]["end"] = max(groups[-1]["end"], interval["end"])
            groups[-1]["cells"].append(interval["cells"][0])
        else:
            groups.append(dict(interval))
    return groups


def classify_value(value, strings_by_ea):
    if value == 0:
        return "ZERO"
    if value in strings_by_ea:
        return "STRING:" + strings_by_ea[value]
    fn = function_info(value)
    if fn is not None:
        if fn["start"] == value:
            return "FUNCTION_START:" + fn["name"]
        return "IN_FUNCTION:%s+0x%X" % (fn["name"], value - fn["start"])
    seg = seg_info(value)
    if seg is not None:
        return "MAPPED_%s" % seg["name"]
    if value <= 0xFFFFFFFF:
        return "SCALAR_OR_TAG"
    return "UNMAPPED_POINTER_CANDIDATE"


def inspect_window_groups(groups, strings_by_ea):
    add("")
    add("B. MERGED BOUNDED DATA WINDOWS")
    add("WINDOW_GROUP_COUNT=%d" % len(groups))
    outgoing_count = 0
    qword_count = 0
    qword_targets = set()
    for index, group in enumerate(groups):
        start = group["start"]
        end = group["end"]
        size = end - start
        add("")
        add("WINDOW_GROUP index=%d segment=%s start=0x%X end=0x%X bytes=0x%X cells=%s" % (
            index, group["segment"], start, end, size,
            [("0x%X" % x) for x in sorted(set(group["cells"]))]))
        if size > MAX_GROUP_BYTES:
            add("WINDOW_STATUS=SKIPPED_GROUP_CAP")
            continue
        raw = ida_bytes.get_bytes(start, size)
        if raw is None or len(raw) != size:
            add("WINDOW_STATUS=READ_FAILED expected=0x%X actual=%s" % (
                size, "NONE" if raw is None else "0x%X" % len(raw)))
            continue
        add("WINDOW_STATUS=READ_OK")
        add("WINDOW_RAW_HEX=%s" % raw.hex())
        first = (start + 7) & ~7
        this_qwords = 0
        for ea in range(first, end - 7, 8):
            off = ea - start
            value = int.from_bytes(raw[off:off + 8], "little")
            category = classify_value(value, strings_by_ea)
            outgoing = refs_from(ea) if value else []
            qword_count += 1
            this_qwords += 1
            if outgoing:
                outgoing_count += len(outgoing)
            if value and seg_info(value) is not None:
                qword_targets.add(value)
            add("  DATA_QWORD ea=0x%X value=0x%016X class=%s outgoing_xrefs=%d" % (
                ea, value, category, len(outgoing)))
            for xref in outgoing[:MAX_XREFS_PER_CELL]:
                fn = function_info(int(xref.frm))
                add("    OUT_XREF from=0x%X to=0x%X type=%d owner=%s disasm=%s" % (
                    int(xref.frm), int(xref.to), int(getattr(xref, "type", -1)),
                    "NONE" if fn is None else "%s:0x%X-0x%X" % (
                        fn["name"], fn["start"], fn["end"]),
                    idc.generate_disasm_line(int(xref.frm), 0) or "<no-disassembly>"))
        add("WINDOW_QWORDS=%d" % this_qwords)
    add("TOTAL_DATA_QWORDS=%d" % qword_count)
    add("TOTAL_OUTGOING_XREFS=%d" % outgoing_count)
    add("MAPPED_QWORD_TARGET_UNIQUES=%d" % len(qword_targets))
    return qword_targets


def inspect_cell_incoming_xrefs(rows):
    add("")
    add("C. INCOMING REFERENCES TO DATA CELLS")
    unique = set()
    for row in rows:
        ea = row["cell_ea"]
        if ea in unique:
            continue
        unique.add(ea)
        refs = refs_to(ea)
        add("CELL_INCOMING_XREFS cell=0x%X count=%d" % (ea, len(refs)))
        for xref in refs[:MAX_XREFS_PER_CELL]:
            frm = int(xref.frm)
            fn = function_info(frm)
            add("  CELL_IN_XREF from=0x%X type=%d owner=%s segment=%r disasm=%s" % (
                frm, int(getattr(xref, "type", -1)),
                "NONE" if fn is None else "%s:0x%X-0x%X" % (
                    fn["name"], fn["start"], fn["end"]),
                seg_info(frm), idc.generate_disasm_line(frm, 0) or "<no-disassembly>"))


def decompile_function(start):
    if not HEXRAYS_AVAILABLE:
        return "UNAVAILABLE", ""
    try:
        cfunc = ida_hexrays.decompile(int(start))
        if cfunc is None:
            return "NO_PSEUDOCODE", ""
        rows = []
        for line in cfunc.get_pseudocode():
            value = line.line
            if ida_lines is not None:
                value = ida_lines.tag_remove(value)
            rows.append(value)
        text = "\n".join(rows)
        if len(text) > MAX_PSEUDOCODE_CHARS:
            return "TRUNCATED", text[:MAX_PSEUDOCODE_CHARS]
        return "OK", text
    except Exception as exc:
        return "ERROR:%s:%s" % (type(exc).__name__, exc), ""


def decode_function(start, expected_end, label):
    info = function_info(start)
    if info is None:
        add("FUNCTION label=%s start=0x%X status=NOT_FUNCTION" % (label, start))
        return {"info": None, "calls": [], "status": "NOT_FUNCTION"}
    boundary_match = info["end"] == expected_end
    add("")
    add("FUNCTION label=%s start=0x%X end=0x%X size=0x%X name=%r EXPECTED_END=0x%X BOUNDARY_MATCH=%s" % (
        label, info["start"], info["end"], info["size"], info["name"],
        expected_end, "YES" if boundary_match else "NO"))
    ea = info["start"]
    count = 0
    errors = 0
    calls = []
    while ea < info["end"] and count < MAX_FUNCTION_INSTRUCTIONS:
        try:
            insn = ida_ua.insn_t()
            size = int(ida_ua.decode_insn(insn, ea))
        except Exception:
            size = 0
        if size <= 0:
            errors += 1
            add("  DECODE_ERROR ea=0x%X" % ea)
            break
        mnem = idc.print_insn_mnem(ea) or "?"
        disasm = idc.generate_disasm_line(ea, 0) or "<no-disassembly>"
        add("  INS[%04d] ea=0x%X size=%d mnem=%s text=%s" % (
            count, ea, size, mnem, disasm))
        if mnem in ("BL", "BLR", "BLRAA", "BLRAB", "BLRAAZ", "BLRABZ"):
            try:
                targets = sorted(set(int(x) for x in idautils.CodeRefsFrom(ea, False)))
            except Exception:
                targets = []
            if targets:
                for target in targets:
                    target_fn = function_info(target)
                    call = {
                        "site": ea, "target": target,
                        "function": target_fn, "name": safe_name(target),
                        "indirect": mnem != "BL",
                    }
                    calls.append(call)
                    add("  CALL site=0x%X mnem=%s target=0x%X name=%s function=%s" % (
                        ea, mnem, target, call["name"],
                        "NONE" if target_fn is None else "0x%X-0x%X" % (
                            target_fn["start"], target_fn["end"])))
            else:
                calls.append({
                    "site": ea, "target": None, "function": None,
                    "name": "INDIRECT_OR_UNRESOLVED", "indirect": mnem != "BL",
                })
                add("  CALL site=0x%X mnem=%s target=UNKNOWN name=INDIRECT_OR_UNRESOLVED" % (
                    ea, mnem))
        ea += size
        count += 1
    truncated = ea < info["end"]
    status = "COMPLETE" if not errors and not truncated else "INCOMPLETE"
    add("FUNCTION_DECODE_STATUS=%s decoded=%d errors=%d truncated=%s" % (
        status, count, errors, "YES" if truncated else "NO"))
    pseudo_status, pseudo = decompile_function(start)
    add("FUNCTION_DECOMPILER_STATUS=%s chars=%d" % (pseudo_status, len(pseudo)))
    if pseudo:
        for line in pseudo.splitlines():
            add("  C: " + line)
    return {
        "info": info, "calls": calls, "status": status,
        "decode_errors": errors, "truncated": truncated,
        "boundary_match": boundary_match, "pseudocode_status": pseudo_status,
    }


def inspect_name_registry_functions():
    add("")
    add("D. CP71 NAME-REGISTRY FUNCTIONS — SEPARATE FROM FFieldClass")
    all_callees = {}
    function_results = []
    for label, start, end in EXPECTED_FUNCTIONS:
        result = decode_function(start, end, label)
        function_results.append(result)
        for call in result.get("calls", []):
            target = call.get("target")
            if target is None:
                continue
            info = call.get("function")
            if info is not None:
                all_callees[info["start"]] = info
    add("")
    add("DIRECT_CALLEE_INVENTORY count=%d" % len(all_callees))
    for start, info in sorted(all_callees.items()):
        add("  CALLEE ea=0x%X end=0x%X size=0x%X name=%r" % (
            start, info["end"], info["size"], info["name"]))
    return function_results, all_callees


def archive_with_gh(relative_path, data):
    gh = shutil.which("gh")
    if not gh:
        for candidate in ("/opt/homebrew/bin/gh", "/usr/local/bin/gh"):
            if Path(candidate).is_file():
                gh = candidate
                break
    if not gh:
        return {"status": "SKIPPED_GH_NOT_FOUND"}
    work = Path("/tmp") / ("cp72_archive_" + STAMP)
    work.mkdir(parents=True, exist_ok=True)

    def call(args):
        proc = subprocess.run([gh] + args, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT)
        output = proc.stdout.decode("utf-8", "replace")
        if proc.returncode:
            raise RuntimeError("gh command failed (%d): %s" % (proc.returncode, output[-1500:]))
        return output

    try:
        call(["auth", "status"])
        root = json.loads(call(["api", "repos/%s/contents?ref=%s" % (REPO, BRANCH)]))
        if sorted(item.get("name", "") for item in root) != ["archive", "j.txt"]:
            raise RuntimeError("repository root invariant failed")
        j_item = json.loads(call(["api", "repos/%s/contents/j.txt?ref=%s" % (REPO, BRANCH)]))
        if j_item.get("sha") != J_TXT_BLOB:
            raise RuntimeError("j.txt blob invariant failed")
        endpoint = "repos/%s/contents/%s" % (REPO, relative_path)
        try:
            existing = call(["api", endpoint + "?ref=" + BRANCH])
            if existing:
                raise RuntimeError("refusing to overwrite existing archive path")
        except RuntimeError as exc:
            if "404" not in str(exc):
                raise
        payload = {
            "message": "Archive CP72 static property-name data-xref reconciliation",
            "content": base64.b64encode(data).decode("ascii"),
            "branch": BRANCH,
        }
        payload_path = work / "payload.json"
        payload_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        uploaded = json.loads(call(["api", "-X", "PUT", endpoint, "--input", str(payload_path)]))
        expected_blob = git_blob_sha(data)
        if uploaded.get("content", {}).get("sha") != expected_blob:
            raise RuntimeError("uploaded report blob mismatch")
        readback = json.loads(call(["api", endpoint + "?ref=" + BRANCH]))
        actual = base64.b64decode(readback.get("content", "").encode("ascii"))
        if actual != data or readback.get("sha") != expected_blob:
            raise RuntimeError("report archive readback mismatch")
        root_after = json.loads(call(["api", "repos/%s/contents?ref=%s" % (REPO, BRANCH)]))
        if sorted(item.get("name", "") for item in root_after) != ["archive", "j.txt"]:
            raise RuntimeError("repository root changed")
        j_after = json.loads(call(["api", "repos/%s/contents/j.txt?ref=%s" % (REPO, BRANCH)]))
        if j_after.get("sha") != J_TXT_BLOB:
            raise RuntimeError("j.txt changed")
        tree = json.loads(call(["api", "repos/%s/git/trees/%s?recursive=1" % (REPO, BRANCH)]))
        if tree.get("truncated"):
            raise RuntimeError("recursive tree is truncated")
        if not any(item.get("path") == relative_path for item in tree.get("tree", [])):
            raise RuntimeError("report missing from recursive tree readback")
        return {
            "status": "UPLOADED_AND_VERIFIED",
            "path": relative_path,
            "blob": expected_blob,
            "bytes": len(data),
            "tree_entries": len(tree.get("tree", [])),
        }
    except Exception as exc:
        return {"status": "FAILED", "error": "%s:%s" % (type(exc).__name__, exc)}


def copy_clipboard(text):
    try:
        proc = subprocess.run(["pbcopy"], input=text.encode("utf-8"),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return "OK" if proc.returncode == 0 else "ERROR:%s" % proc.returncode
    except Exception as exc:
        return "ERROR:%s:%s" % (type(exc).__name__, exc)


def finalize():
    if OUTPUT.exists() or RECEIPT.exists():
        raise RuntimeError("refusing to overwrite CP72 report/receipt")
    add("")
    add("OUTPUT=%s" % OUTPUT)
    add("CLIPBOARD_STATUS=PENDING")
    pending = "\n".join(REPORT) + "\n"
    clipboard = copy_clipboard(pending)
    REPORT[-1] = "CLIPBOARD_STATUS=%s" % clipboard
    report_text = "\n".join(REPORT) + "\n"
    report_bytes = report_text.encode("utf-8")
    OUTPUT.write_bytes(report_bytes)
    if clipboard == "OK":
        copy_clipboard(report_text)
    rel = "archive/reports/probes/" + OUTPUT.name
    archived = archive_with_gh(rel, report_bytes)
    receipt_lines = [
        "SILVER PALACE CP72 FINALIZATION RECEIPT",
        "STATUS=%s" % archived.get("status", "UNKNOWN"),
        "REPORT=%s" % rel,
        "REPORT_BLOB=%s" % git_blob_sha(report_bytes),
        "REPORT_BYTES=%d" % len(report_bytes),
        "CLIPBOARD_STATUS=%s" % clipboard,
        "IDB_MODIFIED=NO",
        "GETFIELDSIZE_IDENTIFIED=NO",
        "FPropertyLayoutValidated=NO",
    ]
    for key, value in archived.items():
        receipt_lines.append("%s=%s" % (key.upper(), value))
    receipt_text = "\n".join(receipt_lines) + "\n"
    RECEIPT.write_text(receipt_text, encoding="utf-8")
    receipt_archive = archive_with_gh(
        "archive/reports/probes/" + RECEIPT.name, receipt_text.encode("utf-8"))
    print("CP72_REPORT=%s" % OUTPUT)
    print("CP72_REPORT_BLOB=%s" % git_blob_sha(report_bytes))
    print("CP72_REPORT_BYTES=%d" % len(report_bytes))
    print("CP72_CLIPBOARD_STATUS=%s" % clipboard)
    print("CP72_GITHUB_ARCHIVE=%s" % archived.get("status", "UNKNOWN"))
    print("CP72_RECEIPT=%s" % RECEIPT)
    print("CP72_RECEIPT_ARCHIVE=%s" % receipt_archive.get("status", "UNKNOWN"))
    print("CP72_STATUS=COMPLETE")


def main():
    add("")
    add("INPUT IDENTITY")
    try:
        input_path = Path(idc.get_input_file_path())
        size = input_path.stat().st_size if input_path.is_file() else -1
        digest = sha256_file(input_path) if size >= 0 else "UNAVAILABLE"
        add("INPUT_FILE=%s" % input_path)
        add("INPUT_FILE_EXISTS=%s" % ("YES" if size >= 0 else "NO"))
        add("INPUT_FILE_SIZE=%d" % size)
        add("INPUT_SHA256=%s" % digest)
    except Exception as exc:
        size = -1
        digest = "ERROR"
        add("INPUT_IDENTITY_ERROR=%s:%s" % (type(exc).__name__, exc))
    try:
        imagebase = int(ida_nalt.get_imagebase())
    except Exception as exc:
        imagebase = -1
        add("IMAGEBASE_ERROR=%s:%s" % (type(exc).__name__, exc))
    add("ACTUAL_IMAGEBASE=0x%X" % (imagebase if imagebase >= 0 else 0))
    identity_ok = size == EXPECTED_INPUT_SIZE and digest == EXPECTED_INPUT_SHA256
    image_ok = imagebase == EXPECTED_IMAGEBASE
    add("INPUT_IDENTITY_MATCH=%s" % ("YES" if identity_ok else "NO"))
    add("IMAGEBASE_MATCH=%s" % ("YES" if image_ok else "NO"))
    if not identity_ok or not image_ok:
        add("PROBE_ABORTED=INPUT_IDENTITY_MISMATCH")
        add("IDB_MODIFIED=NO CORE_READ=NO SQLITE_READ=NO LIVE_PROCESS_ACCESS=NO")
        add("GETFIELDSIZE_IDENTIFIED=NO FPropertyLayoutValidated=NO")
        finalize()
        return

    string_ok, expected_strings = find_expected_strings()
    rows, issues = validate_data_xref_rows()
    strings_by_ea = {ea: name for name, ea in expected_strings.items()}
    groups = build_window_groups(rows)
    qword_targets = inspect_window_groups(groups, strings_by_ea)
    inspect_cell_incoming_xrefs(rows)
    function_results, callees = inspect_name_registry_functions()

    add("")
    add("E. FINDINGS SUMMARY")
    add("CP71_DATA_XREF_ROWS_EXPECTED=%d" % len(DATA_XREF_ROWS))
    add("CP72_DATA_XREF_ROWS_VALIDATED=%d" % sum(1 for x in rows if x["ok"]))
    add("CP72_DATA_XREF_CONTRACT_MATCH=%s" % ("YES" if not issues else "NO"))
    add("CP72_STRING_EA_CONTRACT_MATCH=%s" % ("YES" if string_ok else "NO"))
    add("MERGED_DATA_WINDOW_GROUPS=%d" % len(groups))
    add("MAPPED_QWORD_TARGET_UNIQUES=%d" % len(qword_targets))
    add("NAME_REGISTRY_FUNCTIONS_INSPECTED=%d" % len(function_results))
    add("DIRECT_CALLEE_FUNCTIONS=%d" % len(callees))
    add("FIELDCLASS_REGISTRY_IDENTIFIED=NO")
    add("FFIELD_CONSTRUCT_PATH_IDENTIFIED=NO")
    add("CONSTRUCTFN_IDENTIFIED=NO")
    add("ALLOCATION_SIZE_IDENTIFIED=NO")
    add("GETFIELDSIZE_IDENTIFIED=NO")
    add("FPropertyLayoutValidated=NO")
    add("STAGE_2=OPEN STAGE_3_UFUNCTION=BLOCKED")
    add("IDB_MODIFIED=NO")
    add("RENAMES=0 COMMENTS=0 PATCHES=0 TYPES=0 STRUCTURES=0")
    add("PROCESS_ATTACHED=NO LIVE_MEMORY_READ=NO GAME_MEMORY_WRITTEN=NO")
    add("CORE_READ=NO SQLITE_READ=NO DEBUGGER_USED=NO")
    if string_ok and not issues:
        add("CP72_STATUS=READ_ONLY_STATIC_DATA_XREF_RECON_COMPLETE")
    else:
        add("CP72_STATUS=READ_ONLY_STATIC_DATA_XREF_RECON_WITH_CONTRACT_LIMITATIONS")
    finalize()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_lines = [
            "SILVER PALACE CP72 PROBE FAILURE",
            "ERROR=%s:%s" % (type(exc).__name__, exc),
            "TRACEBACK=%s" % traceback.format_exc(),
            "IDB_MODIFIED=NO CORE_READ=NO SQLITE_READ=NO LIVE_PROCESS_ACCESS=NO",
            "GETFIELDSIZE_IDENTIFIED=NO FPropertyLayoutValidated=NO",
        ]
        failure_text = "\n".join(error_lines) + "\n"
        failure_path = Path("/tmp/SilverPalace_FFieldClass_Data_Xref_CP72_FAILURE_" + STAMP + ".txt")
        failure_path.write_text(failure_text, encoding="utf-8")
        copy_clipboard(failure_text)
        print(failure_text)
