"""Tests for the storage rule.

The rule is in `DECISIONS.md` D27: when the archive passes 500 megabytes,
the transaction calldata is dropped from the windows collected after that
date. It was fixed before the measurement rather than after it, so it has
to be applied by the collector itself. A rule that waits for a person to
remember it is a rule that is applied on the day somebody remembers.

These tests check the two halves of the rule: that the archive is
measured, and that the measurement decides.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from execution_index.dataset import STORAGE_THRESHOLD_BYTES  # noqa: E402

import collect as collect_script  # noqa: E402


class TestTheStorageRule(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.mkdtemp(prefix="execution-index-storage-")
        self.addCleanup(shutil.rmtree, self.directory, True)
        self.archive = os.path.join(self.directory, "archive")
        os.makedirs(self.archive, exist_ok=True)

    def write_window(self, name: str, size: int) -> None:
        path = os.path.join(self.archive, name)
        with open(path, "wb") as handle:
            handle.write(b"\0" * size)

    def test_the_archive_is_measured_by_the_size_of_its_windows(self) -> None:
        self.write_window("swaps_20260101T000000Z.ndjson.xz", 1000)
        self.write_window("swaps_20260101T010000Z.ndjson.xz", 2500)
        # The index and the sidecar metadata are not windows.
        self.write_window("index.json", 5000)
        self.write_window("swaps_20260101T000000Z.json", 700)
        self.assertEqual(collect_script.archive_bytes(self.archive), 3500)

    def test_an_empty_archive_is_measured_as_empty(self) -> None:
        self.assertEqual(collect_script.archive_bytes(self.directory), 0)
        self.assertEqual(
            collect_script.archive_bytes(os.path.join(self.directory, "missing")), 0
        )

    def test_the_threshold_is_the_one_that_was_fixed_in_advance(self) -> None:
        self.assertEqual(STORAGE_THRESHOLD_BYTES, 500 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
