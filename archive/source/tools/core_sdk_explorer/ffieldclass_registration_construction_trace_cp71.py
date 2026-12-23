#!/usr/bin/env python3
from __future__ import print_function

import base64
import collections
import datetime
import hashlib
import json
import os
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
FIELDCLASS_ANCHOR_RUNTIME_VA = 0x10D6EBB50
CORE_RUNTIME_SLIDE = 0x4D0000
FIELDCLASS_ANCHOR = FIELDCLASS_ANCHOR_RUNTIME_VA - CORE_RUNTIME_SLIDE
FIELDCLASS_ANCHOR_RAW = bytes.fromhex(
    "0300000000000000400000000000000041800001000000000000000000000000"
)
FIELDCLASS_ANCHOR_NAME = "ByteProperty"
REPO = "skirkzhdimenya-source/neznay"
BRANCH = "main"
J_TXT_BLOB = "14e89f27bdb478bc3e0357b42366823d5b2cc785"

PROPERTY_CLASSES = (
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
EXTRA_STRINGS = (
    "FFieldClass", "FField::Construct", "FFieldClass::Construct",
    "GetAllFieldClasses", "GetNameToFieldClassMap", "GetFieldSize",
    "AddCppProperty",
)
STRING_TARGETS = set(PROPERTY_CLASSES) | set("F" + x for x in PROPERTY_CLASSES) | set(EXTRA_STRINGS)

MAX_STRING_ROWS = 160
MAX_XREFS_PER_STRING = 12
MAX_CANDIDATE_FUNCTIONS = 32
MAX_CALLEE_FUNCTIONS = 24
MAX_FUNCTION_INSTRUCTIONS = 180
MAX_PSEUDOCODE_FUNCTIONS = 16
MAX_PSEUDOCODE_CHARS = 8000
MAX_CONTEXT_BEFORE = 4
MAX_CONTEXT_AFTER = 8
MAX_ANCHOR_OBSERVATION_BYTES = 0x80
MAX_ANCHOR_FUNCTION_TARGETS = 8

PSEUDOCODE_FUNCTIONS = set()
CONTEXT_FUNCTIONS = set()

STAMP = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
OUTPUT = Path("/tmp/SilverPalace_FFieldClass_Registration_Construction_CP71_" + STAMP + ".txt")
RECEIPT = Path("/tmp/SilverPalace_FFieldClass_Registration_Construction_CP71_" + STAMP + "_Finalization.txt")
REPORT = [
    "SILVER PALACE FFIELDCLASS REGISTRATION / CONSTRUCTION TRACE — CP71",
    "Purpose: trace verified property-class name xrefs, FFieldClass descriptor references, construction/initializer callees and allocation call sites.",
    "This is a bounded static IDA probe; it does not scan core/SQLite or access a live process.",
    "No method names, FFieldClass member offsets, allocation sizes or GetFieldSize roles are promoted from names or source order alone.",
    "IDB_MUTATION=FORBIDDEN",
    "EXPECTED_IMAGEBASE=0x%X" % EXPECTED_IMAGEBASE,
    "EXPECTED_INPUT_SIZE=%d" % EXPECTED_INPUT_SIZE,
    "EXPECTED_INPUT_SHA256=%s" % EXPECTED_INPUT_SHA256,
    "FIELDCLASS_ANCHOR_RUNTIME_VA=0x%X" % FIELDCLASS_ANCHOR_RUNTIME_VA,
    "CORE_RUNTIME_SLIDE=0x%X" % CORE_RUNTIME_SLIDE,
    "FIELDCLASS_ANCHOR_IDA_EA=0x%X" % FIELDCLASS_ANCHOR,
    "FIELDCLASS_ANCHOR_NAME=%s" % FIELDCLASS_ANCHOR_NAME,
    "FIELDCLASS_ANCHOR_RAW_EXPECTED=%s" % FIELDCLASS_ANCHOR_RAW.hex(),
    "STRING_TARGET_COUNT=%d" % len(STRING_TARGETS),
    "MAX_CANDIDATE_FUNCTIONS=%d" % MAX_CANDIDATE_FUNCTIONS,
    "MAX_CALLEE_FUNCTIONS=%d" % MAX_CALLEE_FUNCTIONS,
    "MAX_FUNCTION_INSTRUCTIONS=%d" % MAX_FUNCTION_INSTRUCTIONS,
    "MAX_PSEUDOCODE_FUNCTIONS=%d" % MAX_PSEUDOCODE_FUNCTIONS,
    "MAX_PSEUDOCODE_CHARS=%d" % MAX_PSEUDOCODE_CHARS,
    "MAX_ANCHOR_OBSERVATION_BYTES=0x%X" % MAX_ANCHOR_OBSERVATION_BYTES,
    "MAX_ANCHOR_FUNCTION_TARGETS=%d" % MAX_ANCHOR_FUNCTION_TARGETS,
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


def safe_func_name(ea):
    try:
        return idc.get_func_name(int(ea)) or safe_name(ea)
    except Exception:
        return safe_name(ea)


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
        "name": safe_func_name(start),
    }


def xrefs_to(ea):
    try:
        return list(idautils.XrefsTo(int(ea), 0))
    except Exception:
        return []


def format_xref(xref):
    frm = int(xref.frm)
    info = function_info(frm)
    return {
        "from": frm,
        "type": int(getattr(xref, "type", -1)),
        "function": info,
        "disasm": idc.generate_disasm_line(frm, 0) or "<no-disassembly>",
    }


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


def decode_function(start):
    info = function_info(start)
    if info is None:
        return {"status": "NOT_FUNCTION", "info": None, "items": [], "calls": [], "decode_errors": 0}
    items = []
    calls = []
    decode_errors = 0
    ea = info["start"]
    count = 0
    while ea < info["end"] and count < MAX_FUNCTION_INSTRUCTIONS:
        try:
            insn = ida_ua.insn_t()
            size = int(ida_ua.decode_insn(insn, ea))
        except Exception:
            size = 0
        if size <= 0:
            decode_errors += 1
            items.append({"ea": ea, "size": 0, "mnem": "DECODE_ERROR",
                          "text": idc.generate_disasm_line(ea, 0) or "<decode-error>"})
            break
        mnem = idc.print_insn_mnem(ea) or "?"
        text = idc.generate_disasm_line(ea, 0) or "<no-disassembly>"
        item = {"ea": ea, "size": size, "mnem": mnem, "text": text}
        items.append(item)
        if mnem in ("BL", "BLR", "BLRAA", "BLRAB", "BLRAAZ", "BLRABZ"):
            try:
                targets = sorted(set(int(x) for x in idautils.CodeRefsFrom(ea, False)))
            except Exception:
                targets = []
            if targets:
                for target in targets:
                    calls.append({"site": ea, "target": target,
                                  "function": function_info(target),
                                  "name": safe_func_name(target)})
            else:
                calls.append({"site": ea, "target": None, "function": None,
                              "name": "INDIRECT_OR_UNRESOLVED"})
        ea += size
        count += 1
    truncated = ea < info["end"]
    return {
        "status": "COMPLETE" if not decode_errors and not truncated else "INCOMPLETE",
        "info": info,
        "items": items,
        "calls": calls,
        "decode_errors": decode_errors,
        "truncated": truncated,
        "decoded_items": len(items),
    }


def append_function_body(label, start, include_pseudo=True):
    result = decode_function(start)
    info = result.get("info")
    if info is None:
        add("FUNCTION_BODY label=%s requested=0x%X status=%s" % (label, start, result["status"]))
        return result
    add("")
    add("FUNCTION_BODY label=%s start=0x%X end=0x%X size=0x%X name=%r" % (
        label, info["start"], info["end"], info["size"], info["name"]))
    add("BODY_STATUS=%s decoded=%d decode_errors=%d truncated=%s" % (
        result["status"], result["decoded_items"], result["decode_errors"],
        "YES" if result.get("truncated") else "NO"))
    for n, item in enumerate(result["items"]):
        add("  INS[%04d] ea=0x%X size=%d mnem=%s text=%s" % (
            n, item["ea"], item["size"], item["mnem"], item["text"]))
    for call in result["calls"]:
        add("  CALL site=0x%X target=%s name=%s function=%s" % (
            call["site"],
            "UNKNOWN" if call["target"] is None else "0x%X" % call["target"],
            call["name"],
            "NONE" if call["function"] is None else
            "0x%X-0x%X" % (call["function"]["start"], call["function"]["end"])))
    if include_pseudo:
        if info["start"] in PSEUDOCODE_FUNCTIONS:
            add("DECOMPILER_STATUS=ALREADY_REPORTED")
        elif len(PSEUDOCODE_FUNCTIONS) >= MAX_PSEUDOCODE_FUNCTIONS:
            add("DECOMPILER_STATUS=SKIPPED_REPORT_CAP")
        else:
            PSEUDOCODE_FUNCTIONS.add(info["start"])
            status, pseudocode = decompile_function(info["start"])
            add("DECOMPILER_STATUS=%s chars=%d" % (status, len(pseudocode)))
            if pseudocode:
                for line in pseudocode.splitlines():
                    add("  C: " + line)
    return result


def append_site_context(ea):
    fn = function_info(ea)
    add("XREF_CONTEXT ea=0x%X disasm=%s function=%s" % (
        ea, idc.generate_disasm_line(ea, 0) or "<no-disassembly>",
        "NONE" if fn is None else "%s:0x%X-0x%X" % (fn["name"], fn["start"], fn["end"])))
    if fn is None:
        return
    if fn["start"] in CONTEXT_FUNCTIONS:
        return
    CONTEXT_FUNCTIONS.add(fn["start"])
    before = []
    cur = int(ea)
    for _ in range(MAX_CONTEXT_BEFORE):
        prev = int(idc.prev_head(cur, fn["start"]))
        if prev == cur or prev < fn["start"]:
            break
        before.append(prev)
        cur = prev
    before.reverse()
    after = []
    cur = int(ea)
    for _ in range(MAX_CONTEXT_AFTER):
        nxt = int(idc.next_head(cur, fn["end"]))
        if nxt == cur or nxt >= fn["end"]:
            break
        after.append(nxt)
        cur = nxt
    for addr in before + [int(ea)] + after:
        add("  CTX 0x%X %s" % (addr, idc.generate_disasm_line(addr, 0) or "<no-disassembly>"))


def find_property_class_strings():
    found = []
    errors = []
    try:
        iterator = idautils.Strings()
        for item in iterator:
            try:
                value = str(item)
                ea = int(item.ea)
            except Exception:
                continue
            if value in STRING_TARGETS:
                found.append({"ea": ea, "value": value})
    except Exception as exc:
        errors.append("%s:%s" % (type(exc).__name__, exc))
    found.sort(key=lambda x: (x["value"], x["ea"]))
    return found, errors


def collect_string_xrefs(strings):
    function_counts = collections.Counter()
    rows = []
    for item in strings[:MAX_STRING_ROWS]:
        refs = xrefs_to(item["ea"])
        add("")
        add("STRING ea=0x%X value=%r xrefs=%d" % (item["ea"], item["value"], len(refs)))
        for xref in refs[:MAX_XREFS_PER_STRING]:
            row = format_xref(xref)
            rows.append((item, row))
            info = row["function"]
            add("  STRING_XREF from=0x%X type=%d function=%s disasm=%s" % (
                row["from"], row["type"],
                "NONE" if info is None else "%s:0x%X-0x%X" % (
                    info["name"], info["start"], info["end"]),
                row["disasm"]))
            append_site_context(row["from"])
            if info is not None:
                function_counts[info["start"]] += 1
        if len(refs) > MAX_XREFS_PER_STRING:
            add("  STRING_XREFS_OMITTED=%d" % (len(refs) - MAX_XREFS_PER_STRING))
    ranked_functions = sorted(function_counts, key=lambda ea: (-function_counts[ea], ea))
    add("STRING_XREF_OWNER_FUNCTION_RANKING=%r" % [
        (safe_func_name(ea), "0x%X" % ea, function_counts[ea])
        for ea in ranked_functions[:MAX_CANDIDATE_FUNCTIONS]
    ])
    return rows, ranked_functions


def collect_named_functions():
    rows = []
    try:
        for ea, name in idautils.Names():
            lower = str(name).lower()
            if "ffieldclass" in lower or "getfieldsize" in lower or "getallfieldclasses" in lower:
                rows.append((int(ea), str(name)))
    except Exception as exc:
        add("NAME_ENUMERATION_ERROR=%s:%s" % (type(exc).__name__, exc))
    add("")
    add("EXISTING_IDA_NAMES_MATCHING_FFIELDCLASS_OR_GETFIELDSIZE=%d" % len(rows))
    for ea, name in rows[:240]:
        fn = function_info(ea)
        add("  IDA_NAME ea=0x%X name=%r function=%s" % (
            ea, name, "NONE" if fn is None else "0x%X-0x%X" % (fn["start"], fn["end"])))
    return rows


def collect_descriptor_xrefs():
    add("")
    add("FFIELDCLASS_DESCRIPTOR_ANCHOR")
    seg = seg_info(FIELDCLASS_ANCHOR)
    add("ANCHOR_RUNTIME_VA=0x%X" % FIELDCLASS_ANCHOR_RUNTIME_VA)
    add("ANCHOR_CORE_SLIDE=0x%X" % CORE_RUNTIME_SLIDE)
    add("ANCHOR_IDA_EA=0x%X" % FIELDCLASS_ANCHOR)
    add("ANCHOR_TRANSLATION=RUNTIME_VA_MINUS_CORE_SLIDE")
    add("ANCHOR_SEGMENT=%r" % seg)
    segment_covers = (
        seg is not None
        and seg["start"] <= FIELDCLASS_ANCHOR
        and FIELDCLASS_ANCHOR + len(FIELDCLASS_ANCHOR_RAW) <= seg["end"]
    )
    add("ANCHOR_SEGMENT_COVERS_DESCRIPTOR_0x20=%s" % (
        "YES" if segment_covers else "NO"
    ))
    raw = ida_bytes.get_bytes(FIELDCLASS_ANCHOR, len(FIELDCLASS_ANCHOR_RAW))
    if raw is None:
        add("ANCHOR_READ_STATUS=UNMAPPED")
        add("ANCHOR_RAW_ACTUAL=NONE")
        raw_match = False
    else:
        add("ANCHOR_READ_STATUS=OK")
        add("ANCHOR_RAW_ACTUAL=%s" % raw.hex())
        raw_match = raw == FIELDCLASS_ANCHOR_RAW
    add("ANCHOR_RAW_MATCH=%s" % ("YES" if raw_match else "NO"))
    if not segment_covers or not raw_match:
        add("ANCHOR_XREF_ENUMERATION=SKIPPED_UNVERIFIED_ANCHOR")
        return [], [], False
    refs = xrefs_to(FIELDCLASS_ANCHOR)
    add("ANCHOR_XREF_COUNT=%d" % len(refs))
    code_refs = []
    data_refs = []
    for xref in refs:
        row = format_xref(xref)
        info = row["function"]
        code = info is not None
        (code_refs if code else data_refs).append(row)
        add("  ANCHOR_XREF from=0x%X type=%d category=%s function=%s disasm=%s" % (
            row["from"], row["type"], "CODE" if code else "DATA",
            "NONE" if info is None else "%s:0x%X-0x%X" % (
                info["name"], info["start"], info["end"]),
            row["disasm"]))
        if info is not None:
            append_site_context(row["from"])
    add("ANCHOR_CODE_XREFS=%d ANCHOR_DATA_XREFS=%d" % (len(code_refs), len(data_refs)))
    return code_refs, data_refs, raw == FIELDCLASS_ANCHOR_RAW if raw is not None else False


def inspect_descriptor_object_window():
    seg = seg_info(FIELDCLASS_ANCHOR)
    if seg is None:
        add("ANCHOR_OBJECT_WINDOW_STATUS=NO_SEGMENT")
        return []
    available = max(0, seg["end"] - FIELDCLASS_ANCHOR)
    read_size = min(MAX_ANCHOR_OBSERVATION_BYTES, available)
    if read_size < 0x20:
        add("ANCHOR_OBJECT_WINDOW_STATUS=INSUFFICIENT_SEGMENT_BYTES")
        return []
    raw = ida_bytes.get_bytes(FIELDCLASS_ANCHOR, read_size)
    if raw is None:
        add("ANCHOR_OBJECT_WINDOW_STATUS=READ_FAILED")
        return []
    add("ANCHOR_OBJECT_WINDOW_STATUS=OK")
    add("ANCHOR_OBJECT_WINDOW_START=0x%X" % FIELDCLASS_ANCHOR)
    add("ANCHOR_OBJECT_WINDOW_BYTES_READ=0x%X" % len(raw))
    add("ANCHOR_OBJECT_WINDOW_CAP=0x%X" % MAX_ANCHOR_OBSERVATION_BYTES)
    add("ANCHOR_OBJECT_SIZE_INFERRED=NO")
    add("ANCHOR_OBJECT_WINDOW_RAW=%s" % raw.hex())
    function_targets = set()
    complete_qwords = len(raw) // 8
    for index in range(complete_qwords):
        offset = index * 8
        value = int.from_bytes(raw[offset:offset + 8], "little")
        target_seg = seg_info(value) if value else None
        target_fn = function_info(value) if value else None
        is_function_start = target_fn is not None and target_fn["start"] == value
        add("  ANCHOR_QWORD offset=+0x%02X value=0x%016X segment=%s function=%s function_start=%s" % (
            offset,
            value,
            "NONE" if target_seg is None else "%s:0x%X-0x%X" % (
                target_seg["name"], target_seg["start"], target_seg["end"]),
            "NONE" if target_fn is None else "%s:0x%X-0x%X" % (
                target_fn["name"], target_fn["start"], target_fn["end"]),
            "YES" if is_function_start else "NO"))
        if is_function_start:
            function_targets.add(value)
    ordered = sorted(function_targets)
    for ea in ordered[:MAX_ANCHOR_FUNCTION_TARGETS]:
        add("ANCHOR_FUNCTION_POINTER_TARGET ea=0x%X name=%s" % (ea, safe_func_name(ea)))
    if len(ordered) > MAX_ANCHOR_FUNCTION_TARGETS:
        add("ANCHOR_FUNCTION_POINTER_TARGETS_OMITTED=%d" % (
            len(ordered) - MAX_ANCHOR_FUNCTION_TARGETS))
    if len(raw) < MAX_ANCHOR_OBSERVATION_BYTES:
        add("ANCHOR_OBJECT_WINDOW_CLIPPED=YES")
    return ordered[:MAX_ANCHOR_FUNCTION_TARGETS]


def append_call_graph(candidate_starts):
    all_callees = {}
    body_results = {}
    add("")
    add("CANDIDATE_FUNCTION_BODIES")
    for start in candidate_starts[:MAX_CANDIDATE_FUNCTIONS]:
        result = append_function_body("STRING_XREF_OWNER", start, include_pseudo=True)
        body_results[start] = result
        for call in result.get("calls", []):
            target = call.get("target")
            if target is None:
                continue
            info = call.get("function")
            if info is not None:
                all_callees[info["start"]] = info
    if len(candidate_starts) > MAX_CANDIDATE_FUNCTIONS:
        add("CANDIDATE_FUNCTIONS_OMITTED=%d" % (len(candidate_starts) - MAX_CANDIDATE_FUNCTIONS))
    add("")
    add("DIRECT_CALLEE_INVENTORY count=%d" % len(all_callees))
    selected_callees = sorted(all_callees.items())[:MAX_CALLEE_FUNCTIONS]
    for start, info in selected_callees:
        add("CALLEE ea=0x%X end=0x%X size=0x%X name=%r" % (
            start, info["end"], info["size"], info["name"]))
        name = info["name"].lower()
        if any(key in name for key in ("new", "malloc", "alloc", "construct", "fieldclass", "property")):
            append_function_body("CALLEE_NAME_PATTERN", start, include_pseudo=True)
    if len(all_callees) > MAX_CALLEE_FUNCTIONS:
        add("DIRECT_CALLEE_FUNCTIONS_OMITTED=%d" % (len(all_callees) - MAX_CALLEE_FUNCTIONS))
    return body_results, all_callees


def inspect_descriptor_pointer_cells():
    cells = []
    for row in xrefs_to(FIELDCLASS_ANCHOR):
        frm = int(row.frm)
        if function_info(frm) is not None:
            continue
        seg = seg_info(frm)
        raw = ida_bytes.get_bytes(frm, 8)
        cells.append((frm, seg, raw))
    add("")
    add("DESCRIPTOR_POINTER_CELLS=%d" % len(cells))
    for ea, seg, raw in cells:
        add("  DESCRIPTOR_CELL ea=0x%X segment=%r raw=%s" % (
            ea, seg, "NONE" if raw is None else raw.hex()))
    return cells


def archive_with_gh(relative_path, data):
    gh = shutil.which("gh")
    if not gh:
        for candidate in ("/opt/homebrew/bin/gh", "/usr/local/bin/gh"):
            if Path(candidate).is_file():
                gh = candidate
                break
    if not gh:
        return {"status": "SKIPPED_GH_NOT_FOUND"}
    work = Path("/tmp") / ("cp71_archive_" + STAMP)
    work.mkdir(parents=True, exist_ok=True)

    def call(args, input_data=None):
        proc = subprocess.run([gh] + args, input=input_data, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT)
        output = proc.stdout.decode("utf-8", "replace")
        if proc.returncode:
            raise RuntimeError("gh command failed (%d): %s" % (proc.returncode, output[-1500:]))
        return output

    try:
        call(["auth", "status"])
        root = json.loads(call(["api", "repos/%s/contents?ref=%s" % (REPO, BRANCH)]))
        root_names = sorted(item.get("name", "") for item in root)
        if root_names != ["archive", "j.txt"]:
            raise RuntimeError("repository root invariant failed: %r" % root_names)
        j_item = json.loads(call(["api", "repos/%s/contents/j.txt?ref=%s" % (REPO, BRANCH)]))
        if j_item.get("sha") != J_TXT_BLOB:
            raise RuntimeError("j.txt blob invariant failed: %s" % j_item.get("sha"))
        endpoint = "repos/%s/contents/%s" % (REPO, relative_path)
        try:
            existing = call(["api", endpoint + "?ref=" + BRANCH])
            if existing:
                raise RuntimeError("refusing to overwrite existing archive path")
        except RuntimeError as exc:
            if "404" not in str(exc):
                raise
        payload = {
            "message": "Archive CP71 FFieldClass registration/construction probe output",
            "content": base64.b64encode(data).decode("ascii"),
            "branch": BRANCH,
        }
        payload_path = work / "payload.json"
        payload_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        uploaded = json.loads(call(["api", "-X", "PUT", endpoint, "--input", str(payload_path)]))
        blob = uploaded.get("content", {}).get("sha")
        expected_blob = git_blob_sha(data)
        if blob != expected_blob:
            raise RuntimeError("uploaded blob mismatch: %r != %s" % (blob, expected_blob))
        readback = json.loads(call(["api", endpoint + "?ref=" + BRANCH]))
        actual = base64.b64decode(readback.get("content", "").encode("ascii"))
        if actual != data or readback.get("sha") != expected_blob:
            raise RuntimeError("archive readback mismatch")
        root_after = json.loads(call(["api", "repos/%s/contents?ref=%s" % (REPO, BRANCH)]))
        if sorted(item.get("name", "") for item in root_after) != ["archive", "j.txt"]:
            raise RuntimeError("repository root invariant changed after upload")
        j_after = json.loads(call(["api", "repos/%s/contents/j.txt?ref=%s" % (REPO, BRANCH)]))
        if j_after.get("sha") != J_TXT_BLOB:
            raise RuntimeError("j.txt changed after upload")
        tree = json.loads(call(["api", "repos/%s/git/trees/%s?recursive=1" % (REPO, BRANCH)]))
        if tree.get("truncated"):
            raise RuntimeError("recursive tree is truncated")
        if not any(item.get("path") == relative_path for item in tree.get("tree", [])):
            raise RuntimeError("new report missing from recursive tree readback")
        return {
            "status": "UPLOADED_AND_VERIFIED",
            "path": relative_path,
            "blob": expected_blob,
            "bytes": len(data),
            "tree_entries": len(tree.get("tree", [])),
            "j_txt_blob": j_after.get("sha"),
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


def main():
    add("")
    add("A. INPUT IDENTITY")
    try:
        input_path = Path(idc.get_input_file_path())
        add("INPUT_FILE=%s" % input_path)
        add("INPUT_FILE_EXISTS=%s" % ("YES" if input_path.is_file() else "NO"))
        if input_path.is_file():
            size = input_path.stat().st_size
            digest = sha256_file(input_path)
            add("INPUT_FILE_SIZE=%d" % size)
            add("INPUT_SHA256=%s" % digest)
            add("INPUT_SIZE_MATCH=%s" % ("YES" if size == EXPECTED_INPUT_SIZE else "NO"))
            add("INPUT_SHA256_MATCH=%s" % ("YES" if digest == EXPECTED_INPUT_SHA256 else "NO"))
        else:
            size = -1
            digest = "UNAVAILABLE"
    except Exception as exc:
        input_path = None
        size = -1
        digest = "ERROR"
        add("INPUT_IDENTITY_ERROR=%s:%s" % (type(exc).__name__, exc))
    try:
        imagebase = int(ida_nalt.get_imagebase())
    except Exception as exc:
        imagebase = -1
        add("IMAGEBASE_ERROR=%s:%s" % (type(exc).__name__, exc))
    add("ACTUAL_IMAGEBASE=0x%X" % (imagebase if imagebase >= 0 else 0))
    image_ok = imagebase == EXPECTED_IMAGEBASE
    input_ok = size == EXPECTED_INPUT_SIZE and digest == EXPECTED_INPUT_SHA256
    add("IMAGEBASE_MATCH=%s" % ("YES" if image_ok else "NO"))
    add("INPUT_IDENTITY_MATCH=%s" % ("YES" if input_ok else "NO"))

    if not image_ok or not input_ok:
        add("")
        add("PROBE_ABORTED=INPUT_IDENTITY_MISMATCH")
        add("IDB_MODIFIED=NO")
        add("LIVE_PROCESS_ACCESS=NO CORE_READ=NO SQLITE_READ=NO DEBUGGER_USED=NO")
        finalize()
        return

    add("")
    add("B. VERIFIED FFieldClass DESCRIPTOR ANCHOR")
    code_refs, data_refs, anchor_ok = collect_descriptor_xrefs()
    add("ANCHOR_VALIDATION=%s" % ("PASS" if anchor_ok else "FAIL"))
    anchor_function_targets = []
    if not anchor_ok:
        add("ANCHOR_POINTER_XREF_FOLLOWING=SKIPPED_ANCHOR_VALIDATION_FAILED")
        add("ANCHOR_OBJECT_WINDOW_STATUS=SKIPPED_UNVERIFIED_ANCHOR")
    else:
        inspect_descriptor_pointer_cells()
        anchor_function_targets = inspect_descriptor_object_window()

    add("")
    add("C. PROPERTY CLASS NAME STRING INVENTORY")
    strings, errors = find_property_class_strings()
    add("STRING_ENUMERATION_ERRORS=%r" % errors)
    add("PROPERTY_CLASS_STRINGS_FOUND=%d" % len(strings))
    per_name = collections.Counter(item["value"] for item in strings)
    for name in sorted(STRING_TARGETS):
        add("STRING_POPULATION name=%r count=%d" % (name, per_name.get(name, 0)))
    rows, candidate_functions = collect_string_xrefs(strings)
    add("STRING_XREF_ROWS=%d" % len(rows))
    add("STRING_XREF_OWNER_FUNCTIONS=%d" % len(candidate_functions))
    combined_candidates = list(dict.fromkeys(anchor_function_targets + candidate_functions))
    add("ANCHOR_DIRECT_FUNCTION_POINTER_TARGETS=%d" % len(anchor_function_targets))
    add("ANALYSIS_CANDIDATE_FUNCTIONS=%d" % len(combined_candidates))

    add("")
    add("D. EXISTING IDA NAMES")
    named = collect_named_functions()

    add("")
    add("E. CANDIDATE FUNCTION / CALL GRAPH TRACE")
    body_results, callees = append_call_graph(combined_candidates)

    add("")
    add("F. BOUNDED FINDINGS SUMMARY")
    add("PROPERTY_CLASS_STRING_NAMES_FOUND=%d" % len(set(item["value"] for item in strings)))
    add("PROPERTY_CLASS_STRING_XREF_ROWS=%d" % len(rows))
    add("STRING_XREF_OWNER_FUNCTIONS=%d" % len(candidate_functions))
    add("DIRECT_CALLEE_FUNCTIONS=%d" % len(callees))
    add("ANCHOR_DIRECT_FUNCTION_POINTER_TARGETS=%d" % len(anchor_function_targets))
    add("ANALYSIS_CANDIDATE_FUNCTIONS=%d" % len(combined_candidates))
    add("FIELDCLASS_DESCRIPTOR_ANCHOR_XREFS=%d" % (len(code_refs) + len(data_refs)))
    add("FIELDCLASS_DESCRIPTOR_RAW_MATCH=%s" % ("YES" if anchor_ok else "NO"))
    add("FIELDCLASS_REGISTRY_IDENTIFIED=NO")
    add("FFIELD_CONSTRUCT_PATH_IDENTIFIED=NO")
    add("GETFIELDSIZE_IDENTIFIED=NO")
    add("FPropertyLayoutValidated=NO")
    add("STAGE_2=OPEN STAGE_3_UFUNCTION=BLOCKED")
    add("IDB_MODIFIED=NO")
    add("RENAMES=0 COMMENTS=0 PATCHES=0 TYPES=0 STRUCTURES=0")
    add("PROCESS_ATTACHED=NO LIVE_MEMORY_READ=NO GAME_MEMORY_WRITTEN=NO")
    add("CORE_READ=NO SQLITE_READ=NO DEBUGGER_USED=NO")
    add("CP71_STATUS=READ_ONLY_STATIC_CLASS_STRING_AND_DESCRIPTOR_XREF_TRACE_COMPLETE")
    finalize()


def finalize():
    if OUTPUT.exists():
        raise RuntimeError("Refusing to overwrite report: %s" % OUTPUT)
    add("")
    add("OUTPUT=%s" % OUTPUT)
    add("CLIPBOARD_STATUS=PENDING")
    pending_text = "\n".join(REPORT) + "\n"
    clipboard_status = copy_clipboard(pending_text)
    REPORT[-1] = "CLIPBOARD_STATUS=%s" % clipboard_status
    final_text = "\n".join(REPORT) + "\n"
    OUTPUT.write_text(final_text, encoding="utf-8")
    if clipboard_status == "OK":
        copy_clipboard(final_text)
    relative = "archive/reports/probes/" + OUTPUT.name
    report_bytes = final_text.encode("utf-8")
    report_blob = git_blob_sha(report_bytes)
    archive = archive_with_gh(relative, report_bytes)
    receipt_lines = [
        "SILVER PALACE CP71 FINALIZATION RECEIPT",
        "STATUS=%s" % archive.get("status", "UNKNOWN"),
        "REPORT=%s" % relative,
        "REPORT_BLOB=%s" % report_blob,
        "REPORT_BYTES=%d" % len(report_bytes),
        "CLIPBOARD_STATUS=%s" % clipboard_status,
        "IDB_MODIFIED=NO",
        "GETFIELDSIZE_IDENTIFIED=NO",
        "FPropertyLayoutValidated=NO",
    ]
    for key, value in archive.items():
        receipt_lines.append("%s=%s" % (key.upper(), value))
    receipt_text = "\n".join(receipt_lines) + "\n"
    if RECEIPT.exists():
        raise RuntimeError("Refusing to overwrite receipt: %s" % RECEIPT)
    RECEIPT.write_text(receipt_text, encoding="utf-8")
    receipt_archive = archive_with_gh(
        "archive/reports/probes/" + RECEIPT.name, receipt_text.encode("utf-8"))
    print("CP71_REPORT=%s" % OUTPUT)
    print("CP71_REPORT_GIT_BLOB=%s" % report_blob)
    print("CP71_REPORT_BYTES=%d" % len(report_bytes))
    print("CP71_CLIPBOARD_STATUS=%s" % clipboard_status)
    print("CP71_GITHUB_ARCHIVE=%s" % archive.get("status", "UNKNOWN"))
    print("CP71_RECEIPT=%s" % RECEIPT)
    print("CP71_RECEIPT_ARCHIVE=%s" % receipt_archive.get("status", "UNKNOWN"))
    print("CP71_STATUS=COMPLETE")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        error_lines = [
            "SILVER PALACE CP71 PROBE FAILURE",
            "ERROR=%s:%s" % (type(exc).__name__, exc),
            "TRACEBACK=%s" % traceback.format_exc(),
            "IDB_MODIFIED=NO",
            "CORE_READ=NO SQLITE_READ=NO LIVE_PROCESS_ACCESS=NO",
            "GETFIELDSIZE_IDENTIFIED=NO",
            "FPropertyLayoutValidated=NO",
        ]
        failure_text = "\n".join(error_lines) + "\n"
        failure_path = Path("/tmp/SilverPalace_FFieldClass_Registration_Construction_CP71_FAILURE_" + STAMP + ".txt")
        failure_path.write_text(failure_text, encoding="utf-8")
        copy_clipboard(failure_text)
        print(failure_text)
