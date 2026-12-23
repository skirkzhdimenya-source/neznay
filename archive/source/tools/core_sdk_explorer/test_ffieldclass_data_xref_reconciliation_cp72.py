#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import sys
import tempfile
import types
from pathlib import Path
from types import SimpleNamespace

SOURCE = Path(__file__).with_name("ffieldclass_data_xref_reconciliation_cp72.py")
MODULE_NAME = "cp72_probe_test_subject"

DATA_ROWS = (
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
F1 = 0x101182B5C
F1_END = 0x10118438C
F2 = 0x10118438C
F2_END = 0x1011845BC


class Segment:
    def __init__(self, start, end, name):
        self.start_ea = start
        self.end_ea = end
        self.name = name


class FakeFunction:
    def __init__(self, start, end):
        self.start_ea = start
        self.end_ea = end


class FakeXref:
    def __init__(self, frm, to, typ=1):
        self.frm = frm
        self.to = to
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
    state.setdefault("missing_xref_cells", set())
    state.setdefault("missing_segments", set())
    state.setdefault("memory", {})

    string_rows = sorted({(name, string_ea) for name, string_ea, _ in DATA_ROWS})
    xrefs_to = {}
    xrefs_from = {}
    for name, string_ea, cell_ea in DATA_ROWS:
        if cell_ea not in state["missing_xref_cells"]:
            xrefs_to.setdefault(string_ea, []).append(FakeXref(cell_ea, string_ea, 2))
        xrefs_from.setdefault(cell_ea, []).append(FakeXref(cell_ea, string_ea, 2))
        state["memory"].update({
            cell_ea + i: (string_ea >> (i * 8)) & 0xFF for i in range(8)
        })

    ida_bytes = types.ModuleType("ida_bytes")

    def get_bytes(ea, size):
        if state.get("read_fail"):
            return None
        return bytes(state["memory"].get(ea + i, 0) for i in range(size))

    ida_bytes.get_bytes = get_bytes
    modules["ida_bytes"] = ida_bytes

    ida_nalt = types.ModuleType("ida_nalt")
    ida_nalt.get_imagebase = lambda: state.get("imagebase", 0x100000000)
    modules["ida_nalt"] = ida_nalt

    ida_segment = types.ModuleType("ida_segment")

    def get_segm_by_ea(ea):
        if ea in state["missing_segments"]:
            return None
        for start, end, name in (
            (0x10A200000, 0x10A500000, "__cstring"),
            (0x10B7F7000, 0x10B7F8100, "__const"),
            (0x10CAF4000, 0x10CAF6000, "__const"),
            (F1, F1_END, "__text"),
            (F2, F2_END, "__text"),
        ):
            if start <= ea < end:
                return Segment(start, end, name)
        return None

    ida_segment.get_segm_by_ea = get_segm_by_ea
    ida_segment.get_segm_name = lambda seg: seg.name
    modules["ida_segment"] = ida_segment

    ida_funcs = types.ModuleType("ida_funcs")

    def get_func(ea):
        if F1 <= ea < F1_END:
            return FakeFunction(F1, F1_END)
        if F2 <= ea < F2_END:
            return FakeFunction(F2, F2_END)
        return None

    ida_funcs.get_func = get_func
    modules["ida_funcs"] = ida_funcs

    ida_ua = types.ModuleType("ida_ua")
    ida_ua.insn_t = FakeInstruction

    def decode_insn(insn, ea):
        if ea == state.get("decode_fail_at"):
            return 0
        if F1 <= ea < F1_END or F2 <= ea < F2_END:
            return 4
        return 0

    ida_ua.decode_insn = decode_insn
    modules["ida_ua"] = ida_ua

    idc = types.ModuleType("idc")
    idc.get_input_file_path = lambda: state.get("input_path", "/tmp/cp72_fake_input")

    names = {
        F1: "HYP_NameRegistry_Init",
        F2: "HYP_NameRegistry_FindOrAdd",
    }
    idc.get_name = lambda ea: names.get(ea, "")
    idc.get_func_name = lambda ea: names.get(ea, "")

    def mnem(ea):
        if ea == F1 + 0x40:
            return "BL"
        if ea == F1 + 0x44:
            return "BLR"
        if ea == F2 + 0x20:
            return "BL"
        if ea in (F1_END - 4, F2_END - 4):
            return "RET"
        return "MOV"

    def disasm(ea, flags=0):
        return {
            F1 + 0x40: "BL HYP_NameRegistry_FindOrAdd",
            F1 + 0x44: "BLR X8",
            F2 + 0x20: "BL sub_101185000",
        }.get(ea, mnem(ea) + " fixture")

    idc.print_insn_mnem = mnem
    idc.generate_disasm_line = disasm
    modules["idc"] = idc

    state["xrefs_to_map"] = xrefs_to
    state["xrefs_from_map"] = xrefs_from
    idautils = types.ModuleType("idautils")
    idautils.Strings = lambda: [FakeString(ea, name) for name, ea in string_rows]
    idautils.XrefsTo = lambda ea, flags=0: list(xrefs_to.get(ea, []))
    idautils.XrefsFrom = lambda ea, flags=0: list(xrefs_from.get(ea, []))

    def code_refs_from(ea, flow=False):
        if ea == F1 + 0x40:
            return [F2]
        if ea == F2 + 0x20:
            return []
        return []

    idautils.CodeRefsFrom = code_refs_from
    modules["idautils"] = idautils

    ida_hexrays = types.ModuleType("ida_hexrays")

    def decompile(ea):
        if state.get("decompile_error"):
            raise RuntimeError("mock decompiler error")
        return SimpleNamespace(get_pseudocode=lambda: [
            SimpleNamespace(line="int mock_registry_function(void) { return 1; }")
        ])

    ida_hexrays.decompile = decompile
    modules["ida_hexrays"] = ida_hexrays

    ida_lines = types.ModuleType("ida_lines")
    ida_lines.tag_remove = lambda value: value
    modules["ida_lines"] = ida_lines

    for name, mod in modules.items():
        sys.modules[name] = mod
    return modules


def load_probe():
    state = {}
    modules = build_modules(state)
    spec = importlib.util.spec_from_file_location(MODULE_NAME, SOURCE)
    module = importlib.util.module_from_spec(spec)
    sys.modules[MODULE_NAME] = module
    spec.loader.exec_module(module)
    state["probe"] = module
    return module, state, modules


def test_exact_input_contract_and_windows():
    module, state, modules = load_probe()
    ok, expected_strings = module.find_expected_strings()
    assert ok
    rows, issues = module.validate_data_xref_rows()
    assert not issues
    assert len(rows) == 15
    assert all(row["ok"] for row in rows)
    groups = module.build_window_groups(rows)
    assert len(groups) >= 3
    assert all(group["end"] > group["start"] for group in groups)

    synthetic = [
        {"cell_ea": 0x1000, "segment": {"name": "__const", "start": 0x1000, "end": 0x1100}},
        {"cell_ea": 0x1100, "segment": {"name": "__const", "start": 0x1100, "end": 0x1200}},
    ]
    assert len(module.build_window_groups(synthetic)) == 2

    by_ea = {ea: name for name, ea in expected_strings.items()}
    module.REPORT = []
    targets = module.inspect_window_groups(groups, by_ea)
    output = "\n".join(module.REPORT)
    assert "WINDOW_STATUS=READ_OK" in output
    assert "class=STRING:BoolProperty" in output
    assert "class=STRING:FloatProperty" in output
    assert len(targets) >= 1


def test_mismatched_xref_and_missing_segment():
    module, state, modules = load_probe()
    cell_ea = DATA_ROWS[0][2]
    string_ea = DATA_ROWS[0][1]
    state["missing_xref_cells"].add(cell_ea)
    state["xrefs_to_map"][string_ea] = [
        ref for ref in state["xrefs_to_map"].get(string_ea, [])
        if ref.frm != cell_ea
    ]
    _, issues = module.validate_data_xref_rows()
    assert len(issues) == 1
    assert issues[0][3] == "EXPECTED_SOURCE_XREF_MISSING"

    module, state, modules = load_probe()
    state["missing_segments"].add(DATA_ROWS[0][2])
    rows, _ = module.validate_data_xref_rows()
    groups = module.build_window_groups(rows)
    assert all(DATA_ROWS[0][2] not in g["cells"] for g in groups)


def test_failed_window_read_and_decode_states():
    module, state, modules = load_probe()
    rows, _ = module.validate_data_xref_rows()
    groups = module.build_window_groups(rows)
    state["read_fail"] = True
    module.REPORT = []
    module.inspect_window_groups(groups, {})
    assert "WINDOW_STATUS=READ_FAILED" in "\n".join(module.REPORT)

    state["read_fail"] = False
    state["decode_fail_at"] = F1 + 0x10
    module.REPORT = []
    result = module.decode_function(F1, F1_END, "TEST_INIT")
    assert result["status"] == "INCOMPLETE"
    assert result["decode_errors"] == 1

    state.pop("decode_fail_at")
    module.MAX_FUNCTION_INSTRUCTIONS = 2
    module.REPORT = []
    result = module.decode_function(F1, F1_END, "TEST_INIT")
    assert result["status"] == "INCOMPLETE"
    assert result["truncated"] is True


def test_callee_aggregation_and_pseudocode_errors():
    module, state, modules = load_probe()
    module.REPORT = []
    results, callees = module.inspect_name_registry_functions()
    assert len(results) == 2
    assert F2 in callees
    output = "\n".join(module.REPORT)
    assert "DIRECT_CALLEE_INVENTORY count=" in output
    assert "CALLEE ea=0x10118438C" in output
    assert "name=INDIRECT_OR_UNRESOLVED" in output

    module.HEXRAYS_AVAILABLE = False
    assert module.decompile_function(F1)[0] == "UNAVAILABLE"
    module.HEXRAYS_AVAILABLE = True
    state["decompile_error"] = True
    assert module.decompile_function(F1)[0].startswith("ERROR:")


def test_input_identity_abort_and_source_read_only():
    module, state, modules = load_probe()
    with tempfile.TemporaryDirectory(prefix="cp72_abort_") as tmp:
        path = Path(tmp) / "fake_input"
        path.write_bytes(b"not-the-binary")
        state["input_path"] = str(path)
        module.sha256_file = lambda _path: "wrong"
        module.OUTPUT = Path(tmp) / "report.txt"
        module.RECEIPT = Path(tmp) / "receipt.txt"
        module.copy_clipboard = lambda _text: "OK"
        module.archive_with_gh = lambda _path, data: {"status": "MOCK_OK"}
        module.main()
        report = module.OUTPUT.read_text(encoding="utf-8")
        assert "PROBE_ABORTED=INPUT_IDENTITY_MISMATCH" in report
        assert "IDB_MODIFIED=NO" in report

    source = SOURCE.read_text(encoding="utf-8")
    for needle in (
        "set_name(", "set_cmt(", "patch_bytes(", "set_type(",
        "add_struc(", "add_struc_member(", "set_member_tinfo(",
        "del_items(", "create_struct(", "ida_bytes.patch_",
    ):
        assert needle not in source, "IDB mutation API token: " + needle


def test_positive_main_and_report_finalization():
    module, state, modules = load_probe()
    with tempfile.TemporaryDirectory(prefix="cp72_positive_") as tmp:
        root = Path(tmp)
        input_path = root / "fake_binary"
        with input_path.open("wb") as handle:
            handle.truncate(module.EXPECTED_INPUT_SIZE)
        state["input_path"] = str(input_path)
        module.sha256_file = lambda _path: module.EXPECTED_INPUT_SHA256
        module.OUTPUT = root / "report.txt"
        module.RECEIPT = root / "receipt.txt"
        clipboard = []
        module.copy_clipboard = lambda value: (clipboard.append(value) or "OK")
        module.archive_with_gh = lambda path, data: {
            "status": "UPLOADED_AND_VERIFIED",
            "path": path,
            "blob": module.git_blob_sha(data),
            "bytes": len(data),
        }
        module.main()
        report = module.OUTPUT.read_text(encoding="utf-8")
        receipt = module.RECEIPT.read_text(encoding="utf-8")
        assert "INPUT_IDENTITY_MATCH=YES" in report
        assert "IMAGEBASE_MATCH=YES" in report
        assert "CP72_DATA_XREF_ROWS_VALIDATED=15" in report
        assert "CP72_DATA_XREF_CONTRACT_MATCH=YES" in report
        assert "DIRECT_CALLEE_FUNCTIONS=" in report
        assert "GETFIELDSIZE_IDENTIFIED=NO" in report
        assert "FPropertyLayoutValidated=NO" in report
        assert "IDB_MODIFIED=NO" in report
        assert "REPORT_BLOB=" in receipt
        assert clipboard[-1] == report


def main():
    test_exact_input_contract_and_windows()
    test_mismatched_xref_and_missing_segment()
    test_failed_window_read_and_decode_states()
    test_callee_aggregation_and_pseudocode_errors()
    test_input_identity_abort_and_source_read_only()
    test_positive_main_and_report_finalization()
    print("CP72_PREFLIGHT=PASS")
    print("CP72_PREFLIGHT_CASES=6")
    print("CP72_REAL_IDA_INTEGRATION=NOT_RUN")
    print("CP72_IDB_MODIFIED=NO")
    print("GETFIELDSIZE_IDENTIFIED=NO")
    print("FPropertyLayoutValidated=NO")


if __name__ == "__main__":
    main()
