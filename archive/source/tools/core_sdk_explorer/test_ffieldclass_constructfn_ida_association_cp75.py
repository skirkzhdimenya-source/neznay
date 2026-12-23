#!/usr/bin/env python3
from __future__ import annotations

import ast
import importlib.util
import os
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

SOURCE = Path(__file__).with_name("ffieldclass_constructfn_ida_association_cp75.py")
SPEC = importlib.util.spec_from_file_location("cp75_under_test", SOURCE)
cp75 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cp75)

def resolve_cp74_report_path() -> Path:
    override = os.environ.get("CP75_CP74_REPORT")
    if override:
        return Path(override).expanduser()

    test_file = Path(__file__).resolve()
    if len(test_file.parents) > 4:
        repository_report = test_file.parents[4] / cp75.CP74_REPORT_PATH
        if repository_report.is_file():
            return repository_report

    return Path("/tmp") / Path(cp75.CP74_REPORT_PATH).name


REPORT_PATH = resolve_cp74_report_path()


class FakeSegment:
    def __init__(self, start=0x1000, end=0x2000, perm=5):
        self.start_ea = start
        self.end_ea = end
        self.perm = perm


class FakeFunction:
    def __init__(self, start, end):
        self.start_ea = start
        self.end_ea = end


class FakeIDA:
    def __init__(self, expected_bytes, function_mode="exact", executable=True, byte_override=None):
        self.expected_bytes = expected_bytes
        self.function_mode = function_mode
        self.executable = executable
        self.byte_override = byte_override
        self.segment = FakeSegment(0x1000, 0x3000, 5 if executable else 3)
        self.calls = []
        self.bytes_calls = []
        self.disasm_calls = []

    def install(self):
        class SegmentAPI:
            SEGPERM_EXEC = 4
            def __init__(self, outer):
                self.outer = outer
            def getseg(self, ea):
                return self.outer.segment if self.outer.segment.start_ea <= ea < self.outer.segment.end_ea else None
            def get_segm_name(self, seg):
                return "__text"

        class BytesAPI:
            def __init__(self, outer):
                self.outer = outer
            def get_bytes(self, ea, size):
                self.outer.bytes_calls.append((ea, size))
                if self.outer.byte_override is not None:
                    return self.outer.byte_override
                if size == 0x10:
                    return self.outer.expected_bytes
                return None
            def get_full_flags(self, ea):
                return 1
            def is_code(self, flags):
                return True

        class FuncAPI:
            def __init__(self, outer):
                self.outer = outer
            def get_func(self, ea):
                if self.outer.function_mode == "none":
                    return None
                if self.outer.function_mode == "inside":
                    return FakeFunction(ea - 4, ea + 8)
                return FakeFunction(ea, ea + 8)

        class UAA:
            class insn_t:
                pass
            @staticmethod
            def decode_insn(insn, ea):
                return 4

        class IDAUtils:
            def __init__(self, outer):
                self.outer = outer
            def CodeRefsFrom(self, ea, flow):
                self.outer.calls.append((ea, flow))
                return [0x1800] if ea == 0x1400 else []

        class IDC:
            def __init__(self, outer):
                self.outer = outer
            def get_func_name(self, ea):
                return "sub_%X" % ea
            def get_name(self, ea):
                return ""
            def print_insn_mnem(self, ea):
                return "BL" if ea == 0x1400 else "RET"
            def generate_disasm_line(self, ea, flags):
                self.outer.disasm_calls.append(ea)
                return "BL sub_1800" if ea == 0x1400 else "RET"

        class Nalt:
            @staticmethod
            def get_imagebase():
                return cp75.EXPECTED_IMAGEBASE

        cp75.ida_segment = SegmentAPI(self)
        cp75.ida_bytes = BytesAPI(self)
        cp75.ida_funcs = FuncAPI(self)
        cp75.ida_ua = UAA
        cp75.idautils = IDAUtils(self)
        cp75.idc = IDC(self)
        cp75.ida_nalt = Nalt
        cp75.IDA_API_AVAILABLE = True


class CP75Tests(unittest.TestCase):
    def setUp(self):
        self.old = {
            name: getattr(cp75, name)
            for name in (
                "ida_segment", "ida_bytes", "ida_funcs", "ida_ua",
                "idautils", "idc", "ida_nalt", "IDA_API_AVAILABLE",
                "MAX_FUNCTION_INSTRUCTIONS",
            )
        }

    def tearDown(self):
        for name, value in self.old.items():
            setattr(cp75, name, value)

    def test_actual_archived_cp74_report_matches_pins(self):
        rows, summary = cp75.parse_cp74_report(REPORT_PATH)
        self.assertEqual(len(rows), 31)
        self.assertEqual(summary["git_blob"], cp75.CP74_REPORT_GIT_BLOB)
        self.assertEqual(len({row["ida_ea"] for row in rows}), 31)

    def test_candidate_translation_is_per_address(self):
        rows, _ = cp75.parse_cp74_report(REPORT_PATH)
        for row in rows:
            self.assertEqual(row["ida_ea"], row["runtime_va"] - 0x4D0000)
            self.assertEqual(row["expected_bytes"] and len(row["expected_bytes"]), 16)

    def test_report_hash_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            altered = Path(directory) / "cp74.txt"
            raw = REPORT_PATH.read_bytes()
            altered.write_bytes(raw + b"\n")
            with self.assertRaises(RuntimeError):
                cp75.parse_cp74_report(altered)

    def test_report_missing_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / "missing.txt"
            with self.assertRaises(RuntimeError):
                cp75.parse_cp74_report(missing)

    def test_exact_function_start_with_call_sites(self):
        expected = bytes.fromhex("ff8301d1fa6701a9f85f02a9f65703a9")
        fake = FakeIDA(expected, "exact")
        fake.install()
        row = {
            "name": "ArrayProperty",
            "runtime_va": 0x1017A6654,
            "ida_ea": 0x1400,
            "expected_bytes": expected,
        }
        result = cp75.inspect_target(row)
        self.assertEqual(result["status"], "BYTE_MATCH")
        self.assertTrue(result["byte_match"])
        self.assertEqual(result["function"]["status"], "EXACT_FUNCTION_START")
        self.assertEqual(result["function"]["info"]["start"], 0x1400)
        self.assertEqual(result["function"]["calls"][0]["target"], 0x1800)
        self.assertEqual(fake.bytes_calls, [(0x1400, 0x10)])
        self.assertEqual(fake.disasm_calls, [0x1400, 0x1404])

    def test_inside_existing_function_is_not_promoted_to_start(self):
        expected = bytes.fromhex("ff8301d1fa6701a9f85f02a9f65703a9")
        fake = FakeIDA(expected, "inside")
        fake.install()
        result = cp75.inspect_target({
            "name": "BoolProperty",
            "runtime_va": 0x1017A6654,
            "ida_ea": 0x1400,
            "expected_bytes": expected,
        })
        self.assertEqual(result["function"]["status"], "INSIDE_EXISTING_FUNCTION")
        self.assertEqual(result["function"]["info"]["start"], 0x13FC)

    def test_no_defined_function_is_reported_without_creation(self):
        expected = bytes.fromhex("ff8301d1fa6701a9f85f02a9f65703a9")
        fake = FakeIDA(expected, "none")
        fake.install()
        result = cp75.inspect_target({
            "name": "TextProperty",
            "runtime_va": 0x1017A6654,
            "ida_ea": 0x1400,
            "expected_bytes": expected,
        })
        self.assertEqual(result["function"]["status"], "NO_DEFINED_FUNCTION")
        self.assertEqual(fake.disasm_calls, [])

    def test_non_executable_segment_is_rejected_before_read(self):
        expected = bytes.fromhex("ff8301d1fa6701a9f85f02a9f65703a9")
        fake = FakeIDA(expected, "exact", executable=False)
        fake.install()
        result = cp75.inspect_target({
            "name": "ByteProperty",
            "runtime_va": 0x1017A6654,
            "ida_ea": 0x1400,
            "expected_bytes": expected,
        })
        self.assertEqual(result["status"], "IDA_SEGMENT_NOT_EXECUTABLE")
        self.assertEqual(fake.bytes_calls, [])

    def test_byte_mismatch_is_not_function_inspected(self):
        expected = bytes.fromhex("ff8301d1fa6701a9f85f02a9f65703a9")
        fake = FakeIDA(expected, "exact", byte_override=bytes(16))
        fake.install()
        result = cp75.inspect_target({
            "name": "ClassProperty",
            "runtime_va": 0x1017A6654,
            "ida_ea": 0x1400,
            "expected_bytes": expected,
        })
        self.assertEqual(result["status"], "BYTE_MISMATCH")
        self.assertIsNone(result["function"])

    def test_target_window_must_fit_ida_segment(self):
        expected = bytes.fromhex("ff8301d1fa6701a9f85f02a9f65703a9")
        fake = FakeIDA(expected, "exact")
        fake.segment.end_ea = 0x1408
        fake.install()
        result = cp75.inspect_target({
            "name": "ObjectProperty",
            "runtime_va": 0x1017A6654,
            "ida_ea": 0x1400,
            "expected_bytes": expected,
        })
        self.assertEqual(result["status"], "IDA_SEGMENT_DOES_NOT_COVER_16_BYTES")
        self.assertEqual(fake.bytes_calls, [])

    def test_function_disassembly_obeys_instruction_cap(self):
        expected = bytes.fromhex("ff8301d1fa6701a9f85f02a9f65703a9")
        fake = FakeIDA(expected, "exact")
        fake.install()
        cp75.MAX_FUNCTION_INSTRUCTIONS = 1
        result = cp75.inspect_target({
            "name": "ArrayProperty",
            "runtime_va": 0x1017A6654,
            "ida_ea": 0x1400,
            "expected_bytes": expected,
        })
        self.assertEqual(len(result["function"]["instructions"]), 1)
        self.assertTrue(result["function"]["truncated"])

    def test_forbidden_idb_mutation_apis_absent(self):
        tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
        imported = {
            alias.name.split(".", 1)[0]
            for node in ast.walk(tree)
            if isinstance(node, (ast.Import, ast.ImportFrom))
            for alias in node.names
        }
        self.assertFalse({"ida_name", "ida_typeinf", "ida_struct"}.intersection(imported))
        source = SOURCE.read_text(encoding="utf-8")
        for forbidden in (
            "ida_funcs.add_func", "ida_bytes.patch_bytes", "idc.set_name",
            "ida_name.set_name", "ida_segment.add_segm",
        ):
            self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
