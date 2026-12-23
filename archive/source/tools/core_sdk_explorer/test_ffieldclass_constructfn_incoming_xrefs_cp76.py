#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

SOURCE = Path(__file__).with_name("ffieldclass_constructfn_incoming_xrefs_cp76.py")
SPEC = importlib.util.spec_from_file_location("cp76_under_test", SOURCE)
cp76 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cp76)

REPORT_PATH = Path(
    os.environ.get(
        "CP76_CP75_REPORT",
        Path("/tmp") / Path(cp76.CP75_REPORT_PATH).name,
    )
)


class CP76Tests(unittest.TestCase):
    def setUp(self):
        self.old = {
            name: getattr(cp76, name)
            for name in (
                "idautils", "ida_bytes", "ida_idaapi", "idc",
                "function_info", "segment_info",
                "MAX_XREFS_PER_TARGET", "MAX_CONTEXT_FUNCTIONS",
            )
        }

    def tearDown(self):
        for name, value in self.old.items():
            setattr(cp76, name, value)

    def test_actual_cp75_report_matches_pins(self):
        rows, summary = cp76.parse_cp75_report(REPORT_PATH)
        self.assertEqual(len(rows), 31)
        self.assertEqual(summary["git_blob"], cp76.CP75_REPORT_GIT_BLOB)
        self.assertEqual(rows[0]["name"], "EnumProperty")
        self.assertTrue(all(row["ida_ea"] for row in rows))

    def test_cp75_report_hash_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            altered = Path(directory) / "cp75.txt"
            altered.write_bytes(REPORT_PATH.read_bytes() + b"\n")
            with self.assertRaises(RuntimeError):
                cp76.parse_cp75_report(altered)

    def test_xref_type_classification_preserves_unknown(self):
        self.assertEqual(cp76.classify_xref_type("Code_Near_Call"), "CODE")
        self.assertEqual(cp76.classify_xref_type("Data_Offset"), "DATA")
        self.assertEqual(cp76.classify_xref_type("Ordinary_Flow"), "UNKNOWN")

    def test_all_returned_xrefs_counted_even_when_output_is_capped(self):
        target = 0x1000
        refs = []
        for i in range(65):
            if i < 40:
                type_code = 1
            elif i < 64:
                type_code = 2
            else:
                type_code = 3
            refs.append(SimpleNamespace(
                frm=0x5000 + i * 0x10,
                to=target,
                type=type_code,
            ))

        class FakeIDAutils:
            @staticmethod
            def XrefsTo(ea, flags):
                self.assertEqual(ea, target)
                self.assertEqual(flags, 0)
                return refs

            @staticmethod
            def XrefTypeName(type_code):
                return {
                    1: "Code_Near_Call",
                    2: "Data_Offset",
                    3: "Ordinary_Flow",
                }[type_code]

        class FakeBytes:
            @staticmethod
            def get_bytes(ea, size):
                if ea == 0x5000 and size == 8:
                    return target.to_bytes(8, "little")
                if size == 8:
                    return bytes(8)
                return None

        class FakeIDC:
            @staticmethod
            def generate_disasm_line(ea, flags):
                return "DCQ target" if ea >= 0x5000 else "BL target"

            @staticmethod
            def prev_head(ea, lower):
                return ea - 4 if ea - 4 >= lower else ea

            @staticmethod
            def next_head(ea, upper):
                return ea + 4 if ea + 4 < upper else ea

        cp76.idautils = FakeIDAutils
        cp76.ida_bytes = FakeBytes
        cp76.idc = FakeIDC
        cp76.ida_idaapi = SimpleNamespace(BADADDR=0xFFFFFFFFFFFFFFFF)
        cp76.MAX_XREFS_PER_TARGET = 64
        cp76.MAX_CONTEXT_FUNCTIONS = 128
        cp76.EXPANDED_CONTEXT_FUNCTIONS.clear()

        def fake_function_info(ea):
            if ea == target:
                return {
                    "start": target, "end": target + 0x100,
                    "size": 0x100, "name": "sub_target",
                }
            if ea >= 0x5000:
                return {
                    "start": 0x5000, "end": 0x7000,
                    "size": 0x2000, "name": "sub_xref_owner",
                }
            return None

        cp76.function_info = fake_function_info
        cp76.segment_info = lambda ea: {
            "name": "__data", "start": 0x5000, "end": 0x10000,
            "perm": 3, "executable": False,
        }

        result = cp76.inspect_target_xrefs({
            "name": "EnumProperty",
            "runtime_va": target,
            "ida_ea": target,
            "cp75_function_name": "sub_target",
        })

        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["xrefs_returned"], 65)
        self.assertEqual(result["xrefs_emitted"], 64)
        self.assertEqual(result["xrefs_omitted"], 1)
        self.assertEqual(result["xrefs_code_returned"], 40)
        self.assertEqual(result["xrefs_data_returned"], 24)
        self.assertEqual(result["xrefs_unknown_returned"], 1)
        self.assertEqual(result["xrefs"][0]["source_qword"]["equals_target"], True)
        self.assertEqual(result["xrefs"][0]["source_qword"]["status"], "OK")
        self.assertEqual(
            result["xrefs"][0]["context_status"],
            "COMPLETE",
        )
        self.assertEqual(
            result["xrefs"][1]["context_status"],
            "ALREADY_CAPTURED_FOR_OWNER_FUNCTION",
        )

    def test_executable_source_does_not_read_pointer_qword(self):
        class FakeBytes:
            calls = 0

            @classmethod
            def get_bytes(cls, ea, size):
                cls.calls += 1
                return bytes(size)

        cp76.ida_bytes = FakeBytes
        result = cp76.inspect_source_qword(
            0x2000,
            {
                "name": "__text", "start": 0x1000,
                "end": 0x3000, "perm": 5, "executable": True,
            },
            0x1010,
        )
        self.assertEqual(result["status"], "NOT_APPLICABLE_EXECUTABLE_SOURCE")
        self.assertEqual(FakeBytes.calls, 0)

    def test_boundary_mismatch_aborts_before_xref_api(self):
        class FakeIDAutils:
            calls = 0

            @classmethod
            def XrefsTo(cls, ea, flags):
                cls.calls += 1
                return []

        cp76.idautils = FakeIDAutils
        cp76.function_info = lambda ea: {
            "start": ea - 4, "end": ea + 4, "size": 8, "name": "owner"
        }
        result = cp76.inspect_target_xrefs({
            "name": "EnumProperty",
            "runtime_va": 0x1010,
            "ida_ea": 0x1000,
            "cp75_function_name": "sub_1000",
        })
        self.assertEqual(result["status"], "TARGET_FUNCTION_BOUNDARY_MISMATCH")
        self.assertEqual(FakeIDAutils.calls, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
