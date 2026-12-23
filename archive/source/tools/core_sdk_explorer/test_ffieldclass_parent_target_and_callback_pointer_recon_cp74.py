#!/usr/bin/env python3
from __future__ import annotations

import ast
import importlib.util
import os
import struct
import unittest
from pathlib import Path
from types import SimpleNamespace

SOURCE = Path(__file__).with_name(
    "ffieldclass_parent_target_and_callback_pointer_recon_cp74.py"
)
SPEC = importlib.util.spec_from_file_location("cp74_under_test", SOURCE)
cp74 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cp74)


class FakeSegment:
    def __init__(self, executable=True):
        self.index = 9
        self.name = "<fake>"
        self.vmaddr = 0x1000
        self.vmsize = 0x5000
        self.fileoff = 0x200
        self.filesize = 0x4000
        self.maxprot = 7
        self.initprot = 5 if executable else 3

    @property
    def vm_end(self):
        return self.vmaddr + self.vmsize

    @property
    def file_vm_end(self):
        return self.vmaddr + self.filesize


class FakeRange:
    def __init__(self, segment):
        self.segment = segment


class FakeSpace:
    def __init__(self, executable=True):
        self.segment = FakeSegment(executable)
        self.range = FakeRange(self.segment)
        self.payloads = {}
        self.overrides = {}
        self.read_calls = []

    def classify(self, address):
        if address in self.overrides:
            return self.overrides[address], (
                [self.range, self.range] if self.overrides[address] == "AMBIGUOUS"
                else [self.range] if self.overrides[address] == "NOT_FILE_BACKED"
                else []
            )
        if self.segment.vmaddr <= address < self.segment.vm_end:
            return "FILE_BACKED", [self.range]
        return "UNMAPPED", []

    def read_exact(self, address, size):
        self.read_calls.append((address, size))
        data = self.payloads.get((address, size))
        if data is None:
            return None, SimpleNamespace(status="SHORT_READ")
        return data, SimpleNamespace(status="OK")


class FakeCP14:
    @staticmethod
    def read_exact(space, address, size):
        return space.read_exact(address, size)


class FakeCP15:
    def __init__(self, names=None):
        self.names = names or {}

    def decode_name(self, space, entry_id, blocks, current_block, current_cursor, cache):
        if entry_id not in cache:
            name = self.names.get(entry_id)
            cache[entry_id] = {
                "status": "OK" if name is not None else "NOT_FOUND",
                "name": name,
            }
        return cache[entry_id]

    @staticmethod
    def safe_name(decoded):
        return decoded.get("name") if decoded.get("status") == "OK" else None


class CP74Tests(unittest.TestCase):
    def test_exact_cp73_report_matrix_parses(self):
        rows = cp74.parse_cp73_report_text(cp74.build_mock_cp73_report())
        self.assertEqual(len(rows), 31)
        self.assertEqual(len({r["qwords"]["+0x20"] for r in rows}), 6)
        self.assertEqual(len({r["qwords"]["+0x30"] for r in rows}), 31)

    def test_actual_archived_cp73_report_matches_pinned_contract(self):
        configured = os.environ.get("CP74_CP73_REPORT")
        report_path = (
            Path(configured) if configured else
            Path(__file__).resolve().parents[4] / cp74.CP73_REPORT_PATH
        )
        rows, raw = cp74.validate_cp73_report(report_path)
        self.assertEqual(len(rows), 31)
        self.assertEqual(len(raw), cp74.CP73_REPORT_BYTES)

    def test_wrong_parent_target_rejected(self):
        text = cp74.build_mock_cp73_report().replace(
            "offset=+0x20 value=0x000000010D6EC090",
            "offset=+0x20 value=0x000000010D6EC091", 1,
        )
        with self.assertRaises(RuntimeError):
            cp74.parse_cp73_report_text(text)

    def test_wrong_code_target_rejected(self):
        text = cp74.build_mock_cp73_report().replace(
            "offset=+0x30 value=0x00000001017A6654",
            "offset=+0x30 value=0x00000001017A6658", 1,
        )
        with self.assertRaises(RuntimeError):
            cp74.parse_cp73_report_text(text)

    def test_missing_descriptor_rejected(self):
        text = cp74.build_mock_cp73_report()
        marker = "DESCRIPTOR name=TextProperty "
        text = text[:text.index(marker)]
        with self.assertRaises(RuntimeError):
            cp74.parse_cp73_report_text(text)

    def test_known_parent_target_name_decodes(self):
        space = FakeSpace()
        address = 0x2000
        space.payloads[(address, 0x20)] = struct.pack("<I", 7) + bytes(0x1C)
        cp15 = FakeCP15({7: "ObjectProperty"})
        result = cp74.inspect_parent_target(
            FakeCP14, cp15, space, address, "ObjectProperty", [], 0, 0, {}
        )
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["decoded_name"], "ObjectProperty")
        self.assertEqual(len(result["raw"]), 0x20)

    def test_known_parent_name_mismatch_is_not_accepted(self):
        space = FakeSpace()
        address = 0x2000
        space.payloads[(address, 0x20)] = struct.pack("<I", 7) + bytes(0x1C)
        result = cp74.inspect_parent_target(
            FakeCP14, FakeCP15({7: "WrongProperty"}), space,
            address, "ObjectProperty", [], 0, 0, {}
        )
        self.assertEqual(result["status"], "KNOWN_NAME_MISMATCH")

    def test_unmapped_parent_target_is_not_read(self):
        space = FakeSpace()
        address = 0x9000
        result = cp74.inspect_parent_target(
            FakeCP14, FakeCP15({7: "ObjectProperty"}), space,
            address, None, [], 0, 0, {}
        )
        self.assertEqual(result["status"], "MAP_UNMAPPED")
        self.assertEqual(space.read_calls, [])

    def test_parent_window_does_not_cross_file_backed_segment_end(self):
        space = FakeSpace()
        address = 0x4FF0
        result = cp74.inspect_parent_target(
            FakeCP14, FakeCP15({7: "ObjectProperty"}), space,
            address, None, [], 0, 0, {}
        )
        self.assertEqual(result["status"], "WINDOW_CROSSES_FILE_BACKED_SEGMENT_END")
        self.assertEqual(space.read_calls, [])

    def test_ambiguous_parent_target_is_not_read(self):
        space = FakeSpace()
        address = 0x2000
        space.overrides[address] = "AMBIGUOUS"
        result = cp74.inspect_parent_target(
            FakeCP14, FakeCP15({7: "ObjectProperty"}), space,
            address, None, [], 0, 0, {}
        )
        self.assertEqual(result["status"], "MAP_AMBIGUOUS")
        self.assertEqual(space.read_calls, [])

    def test_executable_code_target_records_raw_window(self):
        space = FakeSpace(executable=True)
        address = 0x2800
        raw = bytes(range(0x10))
        space.payloads[(address, 0x10)] = raw
        result = cp74.inspect_code_target(FakeCP14, space, address)
        self.assertEqual(result["status"], "OK")
        self.assertTrue(result["executable_protection"])
        self.assertEqual(result["raw"], raw)

    def test_non_executable_segment_is_reported_without_semantic_guess(self):
        space = FakeSpace(executable=False)
        address = 0x2800
        raw = bytes(range(0x10))
        space.payloads[(address, 0x10)] = raw
        result = cp74.inspect_code_target(FakeCP14, space, address)
        self.assertEqual(result["status"], "OK")
        self.assertFalse(result["executable_protection"])
        self.assertEqual(result["raw"], raw)

    def test_non_file_backed_code_target_is_not_read(self):
        space = FakeSpace()
        address = 0x2800
        space.overrides[address] = "NOT_FILE_BACKED"
        result = cp74.inspect_code_target(FakeCP14, space, address)
        self.assertEqual(result["status"], "MAP_NOT_FILE_BACKED")
        self.assertEqual(space.read_calls, [])

    def test_short_code_window_is_partial(self):
        space = FakeSpace()
        address = 0x2800
        result = cp74.inspect_code_target(FakeCP14, space, address)
        self.assertEqual(result["status"], "READ_SHORT_READ")
        self.assertIsNone(result["raw"])

    def test_forbidden_runtime_or_database_apis_absent(self):
        tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
        imported = {
            alias.name.split(".", 1)[0]
            for node in ast.walk(tree)
            if isinstance(node, (ast.Import, ast.ImportFrom))
            for alias in node.names
        }
        forbidden = {"frida", "lldb", "sqlite3", "idaapi", "idc", "pymem"}
        self.assertFalse(imported & forbidden)


if __name__ == "__main__":
    unittest.main(verbosity=2)
