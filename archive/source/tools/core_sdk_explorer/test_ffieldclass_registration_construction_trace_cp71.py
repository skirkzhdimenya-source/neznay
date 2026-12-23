#!/usr/bin/env python3
from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import types
from pathlib import Path
from types import SimpleNamespace

SOURCE = Path(__file__).with_name("ffieldclass_registration_construction_trace_cp71.py")
MODULE_NAME = "cp71_probe_test_subject"

F1 = 0x101010000
F2 = 0x101010100
CALLEE = 0x101010200
DATA_CELL = 0x10D500000
STRING_BASE = 0x100200000

FUNCTIONS = {
    F1: (F1, F1 + 12, "sub_101010000"),
    F2: (F2, F2 + 8, "sub_101010100"),
    CALLEE: (CALLEE, CALLEE + 8, "sub_101010200"),
}
INSTRUCTIONS = {
    F1: ("BL", "BL sub_101010200"),
    F1 + 4: ("MOV", "MOV X0, X1"),
    F1 + 8: ("RET", "RET"),
    F2: ("BLR", "BLR X8"),
    F2 + 4: ("RET", "RET"),
    CALLEE: ("MOV", "MOV X0, X2"),
    CALLEE + 4: ("RET", "RET"),
}
STRING_ROWS = [
    (STRING_BASE, "ByteProperty"),
    (STRING_BASE + 0x100, "FByteProperty"),
    (STRING_BASE + 0x200, "GetFieldSize"),
    (STRING_BASE + 0x300, "FFieldClass"),
    (STRING_BASE + 0x400, "GetAllFieldClasses"),
]


class Segment:
    def __init__(self, start, end, name="__DATA"):
        self.start_ea = start
        self.end_ea = end
        self.name = name


class FakeFunction:
    def __init__(self, start, end):
        self.start_ea = start
        self.end_ea = end


class FakeXref:
    def __init__(self, frm, typ=1):
        self.frm = frm
        self.type = typ


class FakeString:
    def __init__(self, ea, value):
        self.ea = ea
        self.value = value

    def __str__(self):
        return self.value


class FakeInstruction:
    pass


def build_modules(state):
    modules = {}

    ida_bytes = types.ModuleType("ida_bytes")

    def get_bytes(ea, size):
        if ea == state["probe"].FIELDCLASS_ANCHOR:
            if state.get("anchor_missing"):
                return None
            if state.get("anchor_mismatch"):
                return b"\x00" * size
            raw = bytearray(state["probe"].FIELDCLASS_ANCHOR_RAW + b"\x00" * max(0, size - 0x20))
            target = state.get("anchor_tail_target")
            if target and size >= 0x48:
                raw[0x40:0x48] = int(target).to_bytes(8, "little")
            return bytes(raw[:size])
        if ea == DATA_CELL:
            return state["probe"].FIELDCLASS_ANCHOR.to_bytes(8, "little")[:size]
        return b"\x00" * size

    ida_bytes.get_bytes = get_bytes
    modules["ida_bytes"] = ida_bytes

    ida_nalt = types.ModuleType("ida_nalt")
    ida_nalt.get_imagebase = lambda: state.get("imagebase", 0x100000000)
    modules["ida_nalt"] = ida_nalt

    ida_segment = types.ModuleType("ida_segment")

    def get_segm_by_ea(ea):
        if state.get("segment_missing"):
            return None
        if ea in (state["probe"].FIELDCLASS_ANCHOR, DATA_CELL):
            return Segment(0x10D000000, 0x10D600000, "__DATA")
        if STRING_BASE <= ea < STRING_BASE + 0x1000:
            return Segment(STRING_BASE, STRING_BASE + 0x1000, "__cstring")
        if any(start <= ea < end for start, end, _ in FUNCTIONS.values()):
            return Segment(F1, CALLEE + 0x1000, "__text")
        return None

    ida_segment.get_segm_by_ea = get_segm_by_ea
    ida_segment.get_segm_name = lambda seg: seg.name
    modules["ida_segment"] = ida_segment

    ida_funcs = types.ModuleType("ida_funcs")

    def get_func(ea):
        for start, end, _ in FUNCTIONS.values():
            if start <= ea < end:
                return FakeFunction(start, end)
        big = state.get("big_function")
        if big and big[0] <= ea < big[1]:
            return FakeFunction(big[0], big[1])
        return None

    ida_funcs.get_func = get_func
    modules["ida_funcs"] = ida_funcs

    ida_ua = types.ModuleType("ida_ua")
    ida_ua.insn_t = FakeInstruction

    def decode_insn(insn, ea):
        if ea == state.get("decode_fail_at"):
            return 0
        if any(start <= ea < end for start, end, _ in FUNCTIONS.values()):
            return 4
        big = state.get("big_function")
        if big and big[0] <= ea < big[1]:
            return 4
        return 0

    ida_ua.decode_insn = decode_insn
    modules["ida_ua"] = ida_ua

    idc = types.ModuleType("idc")
    idc.get_input_file_path = lambda: state.get("input_path", "/tmp/cp71-fake-input")
    idc.get_name = lambda ea: next((name for start, _, name in FUNCTIONS.values()
                                    if start == ea), "")
    idc.get_func_name = idc.get_name

    def generate_disasm_line(ea, flags=0):
        if ea in INSTRUCTIONS:
            return INSTRUCTIONS[ea][1]
        if ea == DATA_CELL:
            return "DCQ 0x%X" % state["probe"].FIELDCLASS_ANCHOR
        return "DATA_OR_INSN_0x%X" % ea

    idc.generate_disasm_line = generate_disasm_line
    idc.print_insn_mnem = lambda ea: INSTRUCTIONS.get(ea, ("MOV", ""))[0]

    def prev_head(ea, min_ea=0):
        nxt = ea - 4
        return nxt if nxt >= min_ea else ea

    def next_head(ea, max_ea=0xFFFFFFFFFFFFFFFF):
        nxt = ea + 4
        return nxt if nxt < max_ea else ea

    idc.prev_head = prev_head
    idc.next_head = next_head
    modules["idc"] = idc

    idautils = types.ModuleType("idautils")
    idautils.Strings = lambda: [FakeString(ea, value) for ea, value in STRING_ROWS]

    xref_map = {
        state["probe"].FIELDCLASS_ANCHOR: [FakeXref(F1 + 4, 1), FakeXref(DATA_CELL, 2)],
        STRING_BASE: [FakeXref(F1, 1)],
        STRING_BASE + 0x100: [FakeXref(F2, 1)],
        STRING_BASE + 0x200: [FakeXref(F1 + 4, 1)],
        STRING_BASE + 0x300: [FakeXref(CALLEE, 1)],
        STRING_BASE + 0x400: [FakeXref(F1 + 8, 1)],
    }
    idautils.XrefsTo = lambda ea, flags=0: list(xref_map.get(ea, []))
    idautils.CodeRefsFrom = lambda ea, flow=False: [CALLEE] if ea == F1 else []
    idautils.Names = lambda: [
        (F1, "sub_101010000"),
        (F2, "sub_101010100"),
        (CALLEE, "sub_101010200"),
    ]
    modules["idautils"] = idautils

    ida_hexrays = types.ModuleType("ida_hexrays")

    def decompile(ea):
        if state.get("decompile_error"):
            raise RuntimeError("mock Hex-Rays failure")
        text = state.get("pseudocode", "int mock_function(void) { return 1; }")
        return SimpleNamespace(get_pseudocode=lambda: [SimpleNamespace(line=line)
                                                       for line in text.splitlines()])

    ida_hexrays.decompile = decompile
    modules["ida_hexrays"] = ida_hexrays

    ida_lines = types.ModuleType("ida_lines")
    ida_lines.tag_remove = lambda value: value
    modules["ida_lines"] = ida_lines

    for name, module in modules.items():
        sys.modules[name] = module
    return modules


def load_probe():
    state = {
        "probe": SimpleNamespace(
            FIELDCLASS_ANCHOR=0x10D21BB50,
            FIELDCLASS_ANCHOR_RAW=bytes.fromhex(
                "0300000000000000400000000000000041800001000000000000000000000000"
            ),
        )
    }
    modules = build_modules(state)
    spec = importlib.util.spec_from_file_location(MODULE_NAME, SOURCE)
    module = importlib.util.module_from_spec(spec)
    sys.modules[MODULE_NAME] = module
    spec.loader.exec_module(module)
    state["probe"] = module
    return module, state, modules


def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def test_source_contract_and_positive_run():
    module, state, modules = load_probe()
    assert module.FIELDCLASS_ANCHOR_RUNTIME_VA == 0x10D6EBB50
    assert module.CORE_RUNTIME_SLIDE == 0x4D0000
    assert module.FIELDCLASS_ANCHOR == 0x10D21BB50
    assert module.FIELDCLASS_ANCHOR_RAW.hex() == (
        "0300000000000000400000000000000041800001000000000000000000000000"
    )

    state["anchor_tail_target"] = CALLEE
    with tempfile.TemporaryDirectory(prefix="cp71_test_") as tmp:
        tmp_path = Path(tmp)
        input_path = tmp_path / "fake_silverpalaceclient"
        with input_path.open("wb") as handle:
            handle.truncate(module.EXPECTED_INPUT_SIZE)
        state["input_path"] = str(input_path)
        module.sha256_file = lambda _path: module.EXPECTED_INPUT_SHA256
        module.OUTPUT = tmp_path / "report.txt"
        module.RECEIPT = tmp_path / "receipt.txt"
        captured = []
        module.copy_clipboard = lambda text: (captured.append(text) or "OK")
        module.archive_with_gh = lambda path, data: {
            "status": "UPLOADED_AND_VERIFIED",
            "path": path,
            "blob": git_blob(data),
            "bytes": len(data),
        }
        module.main()

        report = module.OUTPUT.read_text(encoding="utf-8")
        assert "ACTUAL_IMAGEBASE=0x100000000" in report
        assert "INPUT_IDENTITY_MATCH=YES" in report
        assert "ANCHOR_IDA_EA=0x10D21BB50" in report
        assert "ANCHOR_SEGMENT_COVERS_DESCRIPTOR_0x20=YES" in report
        assert "ANCHOR_RAW_MATCH=YES" in report
        assert "ANCHOR_OBJECT_WINDOW_BYTES_READ=0x80" in report
        assert "ANCHOR_OBJECT_SIZE_INFERRED=NO" in report
        assert "ANCHOR_FUNCTION_POINTER_TARGET ea=0x101010200" in report
        assert "ANCHOR_CODE_XREFS=1 ANCHOR_DATA_XREFS=1" in report
        assert "name=INDIRECT_OR_UNRESOLVED" in report
        assert "DIRECT_CALLEE_INVENTORY count=1" in report
        assert "CALLEE ea=0x101010200" in report
        assert "PROPERTY_CLASS_STRINGS_FOUND=" in report
        assert "GETFIELDSIZE_IDENTIFIED=NO" in report
        assert "FPropertyLayoutValidated=NO" in report
        assert "STAGE_2=OPEN STAGE_3_UFUNCTION=BLOCKED" in report
        assert "IDB_MODIFIED=NO" in report
        assert "FIELDC LASS" not in report
        assert captured[-1] == report
        assert module.RECEIPT.is_file()
        assert "REPORT_BLOB=" + git_blob(report.encode("utf-8")) in module.RECEIPT.read_text()


def test_anchor_missing_and_mismatch():
    module, state, modules = load_probe()

    module.REPORT = []
    state["segment_missing"] = True
    _, code_refs, ok = module.collect_descriptor_xrefs()
    assert not ok
    assert code_refs == []
    assert "ANCHOR_SEGMENT_COVERS_DESCRIPTOR_0x20=NO" in "\n".join(module.REPORT)
    assert "ANCHOR_XREF_ENUMERATION=SKIPPED_UNVERIFIED_ANCHOR" in "\n".join(module.REPORT)

    module.REPORT = []
    state["segment_missing"] = False
    state["anchor_missing"] = True
    _, _, ok = module.collect_descriptor_xrefs()
    assert not ok
    assert "ANCHOR_READ_STATUS=UNMAPPED" in "\n".join(module.REPORT)

    module.REPORT = []
    state["anchor_missing"] = False
    state["anchor_mismatch"] = True
    _, _, ok = module.collect_descriptor_xrefs()
    assert not ok
    assert "ANCHOR_RAW_MATCH=NO" in "\n".join(module.REPORT)


def test_decode_and_decompiler_failure_states():
    module, state, modules = load_probe()
    complete = module.decode_function(F1)
    assert complete["status"] == "COMPLETE"
    assert complete["decoded_items"] == 3
    assert complete["info"]["start"] == F1
    assert complete["info"]["end"] == F1 + 12

    state["decode_fail_at"] = F1 + 4
    failed = module.decode_function(F1)
    assert failed["status"] == "INCOMPLETE"
    assert failed["decode_errors"] == 1
    state.pop("decode_fail_at")

    module.MAX_FUNCTION_INSTRUCTIONS = 2
    truncated = module.decode_function(F1)
    assert truncated["status"] == "INCOMPLETE"
    assert truncated["truncated"] is True
    module.MAX_FUNCTION_INSTRUCTIONS = 180

    module.HEXRAYS_AVAILABLE = False
    assert module.decompile_function(F1)[0] == "UNAVAILABLE"
    module.HEXRAYS_AVAILABLE = True

    state["decompile_error"] = True
    assert module.decompile_function(F1)[0].startswith("ERROR:")
    state.pop("decompile_error")

    state["pseudocode"] = "x" * (module.MAX_PSEUDOCODE_CHARS + 1)
    status, pseudo = module.decompile_function(F1)
    assert status == "TRUNCATED"
    assert len(pseudo) == module.MAX_PSEUDOCODE_CHARS


def test_input_identity_abort():
    module, state, modules = load_probe()
    with tempfile.TemporaryDirectory(prefix="cp71_abort_") as tmp:
        tmp_path = Path(tmp)
        input_path = tmp_path / "fake_input"
        with input_path.open("wb") as handle:
            handle.truncate(module.EXPECTED_INPUT_SIZE)
        state["input_path"] = str(input_path)
        module.sha256_file = lambda _path: "bad-sha"
        module.OUTPUT = tmp_path / "report.txt"
        module.RECEIPT = tmp_path / "receipt.txt"
        module.copy_clipboard = lambda _text: "OK"
        module.archive_with_gh = lambda _path, data: {
            "status": "UPLOADED_AND_VERIFIED", "blob": git_blob(data), "bytes": len(data)
        }
        module.main()
        report = module.OUTPUT.read_text(encoding="utf-8")
        assert "PROBE_ABORTED=INPUT_IDENTITY_MISMATCH" in report
        assert "IDB_MODIFIED=NO" in report


def test_archive_helper_positive_and_invariants():
    module, state, modules = load_probe()
    uploaded = {}
    root_bad = {"value": False}
    j_bad = {"value": False}
    orig_run = subprocess.run
    orig_which = module.shutil.which

    def fake_run(args, input=None, stdout=None, stderr=None):
        command = args[1:]
        if command[:2] == ["auth", "status"]:
            return SimpleNamespace(returncode=0, stdout=b"logged in")
        if command[:1] == ["api"]:
            endpoint = command[-1] if command[-1] not in ("--input",) else ""
            if command[1:2] == ["-X"]:
                endpoint = command[3]
                payload_path = command[5]
                payload = json.loads(Path(payload_path).read_text())
                relative = endpoint.split("/contents/", 1)[1]
                data = base64.b64decode(payload["content"])
                blob = git_blob(data)
                uploaded[relative] = (blob, data)
                return SimpleNamespace(returncode=0, stdout=json.dumps({
                    "content": {"sha": blob}
                }).encode())

            if endpoint.endswith("/contents?ref=main"):
                if root_bad["value"]:
                    body = [{"name": "archive"}, {"name": "j.txt"}, {"name": "unexpected"}]
                else:
                    body = [{"name": "archive"}, {"name": "j.txt"}]
                return SimpleNamespace(returncode=0, stdout=json.dumps(body).encode())

            if endpoint.endswith("/contents/j.txt?ref=main"):
                sha = "bad" if j_bad["value"] else module.J_TXT_BLOB
                return SimpleNamespace(returncode=0, stdout=json.dumps({"sha": sha}).encode())

            if endpoint.endswith("/git/trees/main?recursive=1"):
                body = {"truncated": False, "tree": [{"path": p} for p in uploaded]}
                return SimpleNamespace(returncode=0, stdout=json.dumps(body).encode())

            relative = endpoint.split("/contents/", 1)[1].split("?ref=", 1)[0]
            if relative in uploaded:
                blob, data = uploaded[relative]
                body = {"sha": blob, "content": base64.b64encode(data).decode()}
                return SimpleNamespace(returncode=0, stdout=json.dumps(body).encode())
            return SimpleNamespace(returncode=1, stdout=b"HTTP 404: Not Found")

        return SimpleNamespace(returncode=2, stdout=b"unsupported fake command")

    module.shutil.which = lambda name: "/fake/gh" if name == "gh" else None
    subprocess.run = fake_run
    try:
        data = b"small report fixture\n"
        path = "archive/reports/probes/cp71_test.txt"
        result = module.archive_with_gh(path, data)
        assert result["status"] == "UPLOADED_AND_VERIFIED"
        assert uploaded[path][1] == data

        root_bad["value"] = True
        result = module.archive_with_gh("archive/reports/probes/cp71_bad_root.txt", data)
        assert result["status"] == "FAILED"
        assert "root invariant" in result["error"]
        root_bad["value"] = False

        j_bad["value"] = True
        result = module.archive_with_gh("archive/reports/probes/cp71_bad_j.txt", data)
        assert result["status"] == "FAILED"
        assert "j.txt blob invariant" in result["error"]
    finally:
        subprocess.run = orig_run
        module.shutil.which = orig_which


def test_no_mutating_ida_api_calls_in_source():
    source = SOURCE.read_text(encoding="utf-8")
    forbidden = (
        "set_name(", "set_cmt(", "patch_bytes(", "set_type(",
        "add_struc(", "add_struc_member(", "set_member_tinfo(",
        "del_items(", "create_struct(", "ida_bytes.patch_",
    )
    for needle in forbidden:
        assert needle not in source, "forbidden IDB mutation token found: " + needle


def main():
    test_source_contract_and_positive_run()
    test_anchor_missing_and_mismatch()
    test_decode_and_decompiler_failure_states()
    test_input_identity_abort()
    test_archive_helper_positive_and_invariants()
    test_no_mutating_ida_api_calls_in_source()
    print("CP71_PREFLIGHT=PASS")
    print("CP71_PREFLIGHT_CASES=6")
    print("CP71_REAL_IDA_INTEGRATION=NOT_RUN")
    print("CP71_IDB_MODIFIED=NO")
    print("GETFIELDSIZE_IDENTIFIED=NO")
    print("FPropertyLayoutValidated=NO")


if __name__ == "__main__":
    main()
