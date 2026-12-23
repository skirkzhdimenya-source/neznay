from __future__ import annotations

import collections
import importlib.util
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parents[4]
PROBE_PATH = HERE.with_name("ffieldclass_registration_callback_flow_cp77.py")

spec = importlib.util.spec_from_file_location("cp77_probe", PROBE_PATH)
probe = importlib.util.module_from_spec(spec)
assert spec is not None and spec.loader is not None
import sys
sys.modules[spec.name] = probe
spec.loader.exec_module(probe)


class CP77ActualProducerInputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cp75_path = ROOT / probe.CP75_REPORT_PATH
        cp76_path = ROOT / probe.CP76_REPORT_PATH

        cls.cp75_text, cls.cp75_meta = probe.read_pinned_report(
            cp75_path,
            probe.CP75_REPORT_BYTES,
            probe.CP75_REPORT_SHA256,
            probe.CP75_REPORT_GIT_BLOB,
            "CP75",
        )
        cls.cp76_text, cls.cp76_meta = probe.read_pinned_report(
            cp76_path,
            probe.CP76_REPORT_BYTES,
            probe.CP76_REPORT_SHA256,
            probe.CP76_REPORT_GIT_BLOB,
            "CP76",
        )
        cls.targets = probe.parse_cp75_targets(cls.cp75_text)
        cls.xrefs, cls.summary = probe.parse_cp76_report(cls.cp76_text, cls.targets)

    def test_exact_archived_reports_match_pinned_hashes(self):
        self.assertEqual(self.cp75_meta["git_blob"], probe.CP75_REPORT_GIT_BLOB)
        self.assertEqual(self.cp76_meta["git_blob"], probe.CP76_REPORT_GIT_BLOB)
        self.assertEqual(len(self.targets), 31)

    def test_actual_cp76_groups_are_25_12_2(self):
        groups = collections.Counter(row["group"] for row in self.xrefs)
        self.assertEqual(len(self.xrefs), 39)
        self.assertEqual(groups["REGISTRATION_TAIL"], 25)
        self.assertEqual(groups["STATIC_INIT"], 12)
        self.assertEqual(groups["DIRECT_CALL"], 2)
        self.assertEqual(self.summary["owner_functions"], 38)

    def test_executable_data_offset_rows_are_adrl_x5_not_data_cells(self):
        rows = [row for row in self.xrefs if row["category"] == "DATA"]
        self.assertEqual(len(rows), 37)
        for row in rows:
            self.assertTrue(row["source_segment"]["executable"])
            self.assertEqual(row["source_segment"]["name"], "__text")
            self.assertTrue(row["disasm"].upper().startswith("ADRL"))
            self.assertIn("X5", row["disasm"].upper())
            self.assertEqual(
                row["qword_status"],
                "NOT_APPLICABLE_EXECUTABLE_SOURCE",
            )

    def test_direct_calls_are_int64_and_set_from_common_owner(self):
        rows = [row for row in self.xrefs if row["group"] == "DIRECT_CALL"]
        self.assertEqual({row["target_name"] for row in rows}, {"Int64Property", "SetProperty"})
        self.assertEqual({row["owner"]["start"] for row in rows}, {0x101346B2C})
        self.assertTrue(all(row["type_name"] == "Code_Near_Call" for row in rows))

    def test_cp75_named_factory_targets_are_present(self):
        by_name = {row["name"]: row for row in self.targets}
        self.assertEqual(
            by_name["FieldPathProperty"]["function_name"],
            "FFieldPathProperty_CreateRegistrationDescriptor",
        )
        self.assertEqual(
            by_name["ArrayProperty"]["function_name"],
            "FArrayProperty_CreateRegistrationDescriptor",
        )

    def test_non_x5_executable_data_offset_is_not_misclassified(self):
        row = {
            "category": "DATA",
            "type_name": "Data_Offset",
            "source_segment": {"executable": True},
            "disasm": "ADRL X6, target",
            "context": [{"text": "B FProperty_RegisterTypeDescriptor"}],
        }
        self.assertEqual(
            probe.classify_report_xref(row),
            "OTHER_EXECUTABLE_DATA_XREF",
        )

    def test_tampered_archived_input_is_rejected(self):
        source = ROOT / probe.CP76_REPORT_PATH
        raw = source.read_bytes() + b"x"
        with tempfile.TemporaryDirectory() as directory:
            altered = Path(directory) / "tampered.txt"
            altered.write_bytes(raw)
            with self.assertRaises(RuntimeError):
                probe.read_pinned_report(
                    altered,
                    probe.CP76_REPORT_BYTES,
                    probe.CP76_REPORT_SHA256,
                    probe.CP76_REPORT_GIT_BLOB,
                    "CP76",
                )


if __name__ == "__main__":
    unittest.main()
