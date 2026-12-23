#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import importlib.util
import os
import struct
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

SOURCE = Path(__file__).with_name("ffieldclass_descriptor_tail_recon_cp73.py")


class FakeSegment:
    def __init__(self, index, vmaddr, vmsize, filesize, name="__DATA"):
        self.index = index
        self.name = name
        self.vmaddr = vmaddr
        self.vmsize = vmsize
        self.fileoff = vmaddr - 0x1000
        self.filesize = filesize


class FakeRange:
    def __init__(self, segment):
        self.segment = segment


class FakeSpace:
    def __init__(self, descriptors):
        addresses = [address for _, address in descriptors]
        start = min(addresses)
        end = max(addresses) + 0x100
        self.segment = FakeSegment(7, start, end - start, end - start)
        self.range = FakeRange(self.segment)
        self.memory = {}
        self.unmapped = set()
        self.ambiguous = set()
        self.read_requests = 0
        self.read_successes = 0
        self.read_failures = 0
        self.bytes_returned = 0
        self.name_by_id = {}
        self.short_reads = set()
        for index, (name, address) in enumerate(descriptors):
            control = None
            if name in {
                "ArrayProperty", "ByteProperty", "IntProperty",
                "ObjectProperty", "StructProperty",
            }:
                control = None
            prefix = bytearray(struct.pack("<II", 0x1000 + index, 0) + bytes(0x18))
            if name in {
                "ArrayProperty", "ByteProperty", "IntProperty",
                "ObjectProperty", "StructProperty",
            }:
                prefix = bytearray.fromhex({
                    "ArrayProperty": "4000000000000000000020000000000001802000000000000000000000000000",
                    "ByteProperty": "0300000000000000400000000000000041800001000000000000000000000000",
                    "IntProperty": "0a00000000000000800000000000000081800001000000000000000000000000",
                    "ObjectProperty": "2000000000000000000001000000000001800104000000000000000000000000",
                    "StructProperty": "4800000000000000000010000000000001801000000000000000000000000000",
                }[name])
            entry_id = struct.unpack_from("<I", prefix, 0)[0]
            self.name_by_id[entry_id] = name
            self.memory[address] = bytes(prefix)
            self.memory[address + 0x20] = struct.pack("<QQQQ", 0, 0x12345678, address, 0xFFFFFFFFFFFFFFFF)

    def covering_virtual(self, address):
        if address in self.unmapped:
            return []
        if not (self.segment.vmaddr <= address < self.segment.vmaddr + self.segment.vmsize):
            return []
        if address in self.ambiguous:
            other = FakeSegment(8, self.segment.vmaddr, self.segment.vmsize, self.segment.filesize, "__DATA2")
            return [self.range, FakeRange(other)]
        return [self.range]

    def classify(self, address):
        matches = self.covering_virtual(address)
        if len(matches) > 1:
            return "AMBIGUOUS", matches
        if not matches:
            return "UNMAPPED", []
        segment = matches[0].segment
        if address < segment.vmaddr + segment.filesize:
            return "FILE_BACKED", matches
        return "NOT_FILE_BACKED", matches


class FakeData:
    def close(self):
        pass


class FakeState:
    def __init__(self):
        self.space = None
        self.cp14 = None
        self.cp15 = None
        self.wrong_name = None
        self.unmapped = None
        self.ambiguous = None
        self.short_tail = None
        self.bad_control = None

    def install(self):
        stub14 = types.ModuleType("fake_cp14")
        stub14.REPORT = []
        stub14.read_exact = self.read_exact
        stub14.verify_registry_items = lambda space, groups, chunks: stub14.REPORT.append(
            "MOCK_REGISTRY_VALIDATION=PASS"
        )
        self.cp14 = stub14

        stub15 = types.ModuleType("ffield_full_chain_validation_probe")
        stub15.REPORT = []
        stub15.cp14 = stub14
        stub15.initialize_core = self.initialize_core
        stub15.decode_name = self.decode_name
        stub15.safe_name = lambda decoded: decoded.get("name")
        self.cp15 = stub15
        sys.modules["ffield_full_chain_validation_probe"] = stub15

        spec = importlib.util.spec_from_file_location("cp73_under_test", SOURCE)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def initialize_core(self):
        self.space = FakeSpace(module_descriptors())
        if self.unmapped:
            self.space.unmapped.add(self.unmapped)
        if self.ambiguous:
            self.space.ambiguous.add(self.ambiguous)
        if self.bad_control:
            address = self.bad_control
            old = bytearray(self.space.memory[address])
            old[-1] ^= 0x01
            self.space.memory[address] = bytes(old)
        self.cp14.REPORT = self.cp15.REPORT
        return (
            999, FakeData(), self.space, {}, {}, [], [1], 0, 0
        )

    def decode_name(self, space, entry_id, blocks, current_block, current_cursor, cache):
        if entry_id in cache:
            return cache[entry_id]
        name = self.space.name_by_id.get(entry_id)
        if self.wrong_name and name == self.wrong_name:
            name = "WRONG_NAME"
        result = {"status": "OK" if name else "NOT_FOUND", "name": name}
        cache[entry_id] = result
        return result

    def read_exact(self, space, address, size):
        space.read_requests += 1
        if address == self.short_tail:
            space.read_failures += 1
            return None, types.SimpleNamespace(status="SHORT_READ")
        data = space.memory.get(address)
        if data is None or len(data) != size:
            space.read_failures += 1
            return None, types.SimpleNamespace(status="UNMAPPED_OR_SHORT")
        space.read_successes += 1
        space.bytes_returned += len(data)
        return data, types.SimpleNamespace(status="OK")


def module_descriptors():
    return (
        ("EnumProperty", 0x10D6EA640), ("FieldPathProperty", 0x10D6EA6C0),
        ("ArrayProperty", 0x10D6EB750), ("BoolProperty", 0x10D6EBB10),
        ("ByteProperty", 0x10D6EBB50), ("ClassProperty", 0x10D6EBB90),
        ("DelegateProperty", 0x10D6EBBD0), ("InterfaceProperty", 0x10D6EBC10),
        ("LazyObjectProperty", 0x10D6EBC50), ("MapProperty", 0x10D6EBC90),
        ("MulticastInlineDelegateProperty", 0x10D6EBD10),
        ("MulticastSparseDelegateProperty", 0x10D6EBD50), ("NameProperty", 0x10D6EBD90),
        ("Int8Property", 0x10D6EBE10), ("Int16Property", 0x10D6EBE50),
        ("IntProperty", 0x10D6EBE90), ("Int64Property", 0x10D6EBED0),
        ("UInt16Property", 0x10D6EBF10), ("UInt32Property", 0x10D6EBF50),
        ("UInt64Property", 0x10D6EBF90), ("FloatProperty", 0x10D6EBFD0),
        ("DoubleProperty", 0x10D6EC010), ("ObjectProperty", 0x10D6EC090),
        ("OptionalProperty", 0x10D6EC0D0), ("SetProperty", 0x10D6EC110),
        ("SoftClassProperty", 0x10D6EC150), ("SoftObjectProperty", 0x10D6EC190),
        ("StructProperty", 0x10D6EC1D0), ("WeakObjectProperty", 0x10D6EC210),
        ("StrProperty", 0x10D6ECDF0), ("TextProperty", 0x10D6ECE30),
    )


class CP73Tests(unittest.TestCase):
    def load(self, state=None):
        state = state or FakeState()
        return state.install(), state

    def run_probe(self, state=None):
        module, state = self.load(state)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "report.txt"
            with mock.patch.object(module.os, "close", lambda fd: None):
                report, clipboard = module.run(output, clipboard=False)
            self.assertEqual(clipboard, "SKIPPED")
            self.assertTrue(output.is_file())
            self.assertEqual(output.read_text(encoding="utf-8"), report)
            return module, state, report

    def test_exact_input_matrix_and_controls(self):
        module, _ = self.load()
        module.validate_descriptor_matrix()
        self.assertEqual(len(module.DESCRIPTORS), 31)
        self.assertEqual(len(module.RAW_PREFIX_CONTROLS), 5)
        altered = list(module.DESCRIPTORS)
        altered[0] = (altered[0][0], altered[0][1] + 8)
        with self.assertRaises(RuntimeError):
            module.validate_descriptor_matrix(tuple(altered))
        with self.assertRaises(RuntimeError):
            module.validate_descriptor_matrix(module.DESCRIPTORS[:-1])

    def test_window_clips_at_next_descriptor(self):
        module, state = self.load()
        segment = FakeSegment(1, 0x1000, 0x1000, 0x1000)
        state.space = FakeSpace((("A", 0x1100), ("B", 0x1140)))
        state.space.segment = segment
        state.space.range = FakeRange(segment)
        window = module.calculate_window(
            state.space, 0x1100, segment, (("A", 0x1100), ("B", 0x1140))
        )
        self.assertEqual(window["tail_size"], 0x20)
        self.assertEqual(window["window_end"], 0x1140)
        self.assertIn("NEXT_KNOWN_DESCRIPTOR_SAME_SEGMENT", window["stop_reason"])

    def test_window_clips_at_segment_end(self):
        module, state = self.load()
        segment = FakeSegment(1, 0x1000, 0x1000, 0x124)
        state.space = FakeSpace((("A", 0x1100),))
        state.space.segment = segment
        state.space.range = FakeRange(segment)
        window = module.calculate_window(state.space, 0x1100, segment, (("A", 0x1100),))
        self.assertEqual(window["tail_size"], 4)
        self.assertEqual(window["window_end"], 0x1124)
        self.assertEqual(window["stop_reason"], "SEGMENT_FILE_BACKED_END")

    def test_qword_classification_preserves_null_and_unmapped(self):
        module, state = self.load()
        state.initialize_core()
        self.assertEqual(module.classify_qword(state.space, 0), "NULL")
        self.assertEqual(module.classify_qword(state.space, 0x12345678), "UNMAPPED")

    def test_mock_full_run_completes_31_descriptors(self):
        module, state, report = self.run_probe()
        self.assertIn("CP73_STATUS=COMPLETE", report)
        self.assertIn("DESCRIPTORS_COMPLETE=31", report)
        self.assertIn("RAW_QWORD descriptor=ByteProperty", report)
        self.assertIn("address_space_classification_if_pointer=UNMAPPED", report)
        self.assertIn("FIELDCLASS_REGISTRY_IDENTIFIED=NO", report)
        self.assertEqual(state.space.read_failures, 0)

    def test_unmapped_descriptor_is_partial(self):
        address = module_descriptors()[3][1]
        state = FakeState()
        state.unmapped = address
        _, _, report = self.run_probe(state)
        self.assertIn("CP73_STATUS=PARTIAL", report)
        self.assertIn("DESCRIPTORS_WITH_LIMITATIONS=1", report)

    def test_ambiguous_descriptor_is_partial(self):
        address = module_descriptors()[4][1]
        state = FakeState()
        state.ambiguous = address
        _, _, report = self.run_probe(state)
        self.assertIn("CP73_STATUS=PARTIAL", report)
        self.assertIn("segment_status=AMBIGUOUS", report)

    def test_wrong_decoded_name_is_partial(self):
        state = FakeState()
        state.wrong_name = "FloatProperty"
        _, _, report = self.run_probe(state)
        self.assertIn("CP73_STATUS=PARTIAL", report)
        self.assertIn("DECODED_NAME='WRONG_NAME'", report)

    def test_raw_prefix_mismatch_is_partial(self):
        address = dict((name, va) for name, va in module_descriptors())["ByteProperty"]
        state = FakeState()
        state.bad_control = address
        _, _, report = self.run_probe(state)
        self.assertIn("CP73_STATUS=PARTIAL", report)
        self.assertIn("RAW_PREFIX_CONTROL=REQUIRED", report)
        self.assertIn("match=NO", report)

    def test_short_tail_read_is_partial(self):
        address = dict((name, va) for name, va in module_descriptors())["ArrayProperty"]
        state = FakeState()
        state.short_tail = address + 0x20
        _, _, report = self.run_probe(state)
        self.assertIn("CP73_STATUS=PARTIAL", report)
        self.assertIn("TAIL_READ_STATUS=SHORT_READ", report)

    def test_report_is_never_overwritten(self):
        module, _ = self.load()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "existing.txt"
            output.write_text("keep", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                with mock.patch.object(module.os, "close", lambda fd: None):
                    module.run(output, clipboard=False)
            self.assertEqual(output.read_text(encoding="utf-8"), "keep")

    def test_forbidden_runtime_imports_absent(self):
        source = SOURCE.read_text(encoding="utf-8")
        for token in ("import idaapi", "import idc", "import frida", "import lldb", "import sqlite3"):
            self.assertNotIn(token, source)
        self.assertNotIn("PTRACE_ATTACH", source)
        self.assertNotIn("process_vm_readv", source)


    def load_runner_module(self, directory, payload):
        runner_path = os.environ.get("CP73_RUNNER_LOCAL_PATH")
        if not runner_path:
            self.skipTest("Runner path not supplied by CP73 runner preflight")
        spec = importlib.util.spec_from_file_location("cp73_runner_under_test", runner_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        target = Path(directory) / "SilverPalace_UObject_Registry_20261220.jsonl.gz"
        module.REGISTRY_LOCAL_PATH = target
        module.REGISTRY_EXPECTED_BYTES = len(payload)
        module.REGISTRY_EXPECTED_SHA256 = hashlib.sha256(payload).hexdigest()
        git_header = b"blob " + str(len(payload)).encode("ascii") + b"\0"
        module.REGISTRY_ARCHIVE_BLOB = hashlib.sha1(git_header + payload).hexdigest()
        return module, target

    def test_runner_file_hashes_and_existing_registry(self):
        payload = b"exact-registry-fixture\n"
        with tempfile.TemporaryDirectory() as directory:
            runner, target = self.load_runner_module(directory, payload)
            target.write_bytes(payload)
            size, sha, blob = runner.file_hashes(target)
            self.assertEqual(size, len(payload))
            self.assertEqual(sha, runner.REGISTRY_EXPECTED_SHA256)
            self.assertEqual(blob, runner.REGISTRY_ARCHIVE_BLOB)
            result = runner.ensure_registry_dataset()
            self.assertEqual(Path(result["path"]), target)
            self.assertEqual(target.read_bytes(), payload)

    def test_runner_downloads_and_atomically_stages_exact_registry(self):
        payload = b"archived-registry-bytes\n"
        with tempfile.TemporaryDirectory() as directory:
            runner, target = self.load_runner_module(directory, payload)
            captured = {}

            def fake_download(label, args, check=False, env=None):
                captured["label"] = label
                captured["url"] = args[-3]
                Path(args[-1]).write_bytes(payload)
                return 0, ""

            with mock.patch.object(runner, "run_capture", side_effect=fake_download):
                result = runner.ensure_registry_dataset()
            self.assertEqual(result["git_blob"], runner.REGISTRY_ARCHIVE_BLOB)
            self.assertEqual(target.read_bytes(), payload)
            self.assertIn(runner.REGISTRY_ARCHIVE_COMMIT, captured["url"])
            self.assertIn(runner.REGISTRY_ARCHIVE_PATH, captured["url"])
            self.assertEqual(captured["label"], "DOWNLOAD_REGISTRY_DATASET")
            self.assertEqual(list(Path(directory).glob("*.partial")), [])

    def test_runner_refuses_to_overwrite_mismatched_existing_registry(self):
        payload = b"expected-registry\n"
        wrong = b"preserve-existing-local-file\n"
        with tempfile.TemporaryDirectory() as directory:
            runner, target = self.load_runner_module(directory, payload)
            target.write_bytes(wrong)
            with self.assertRaises(RuntimeError):
                runner.ensure_registry_dataset()
            self.assertEqual(target.read_bytes(), wrong)

    def test_runner_rejects_bad_download_and_cleans_temporary_file(self):
        payload = b"expected-registry\n"
        bad_payload = b"wrong-archive-payload\n"
        with tempfile.TemporaryDirectory() as directory:
            runner, target = self.load_runner_module(directory, payload)

            def fake_download(label, args, check=False, env=None):
                Path(args[-1]).write_bytes(bad_payload)
                return 0, ""

            with mock.patch.object(runner, "run_capture", side_effect=fake_download):
                with self.assertRaises(RuntimeError):
                    runner.ensure_registry_dataset()
            self.assertFalse(target.exists())
            self.assertEqual(list(Path(directory).glob("*.partial")), [])

    def test_runner_refuses_target_race_without_overwrite(self):
        payload = b"expected-registry\n"
        race_payload = b"concurrent-file-preserved\n"
        with tempfile.TemporaryDirectory() as directory:
            runner, target = self.load_runner_module(directory, payload)

            def fake_download(label, args, check=False, env=None):
                Path(args[-1]).write_bytes(payload)
                target.write_bytes(race_payload)
                return 0, ""

            with mock.patch.object(runner, "run_capture", side_effect=fake_download):
                with self.assertRaises(RuntimeError):
                    runner.ensure_registry_dataset()
            self.assertEqual(target.read_bytes(), race_payload)
            self.assertEqual(list(Path(directory).glob("*.partial")), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
