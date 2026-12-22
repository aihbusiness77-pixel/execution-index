"""Tests for the proof of measurement page.

The page exists so that a reader can check the publication without trusting
the project. These tests check that it stays that way: that it is exactly
what the generator produces from the published artifacts, that it loads
nothing from a third party, and that the digest it prints is the digest of
the snapshot that is on disk.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "app", "proof.html")
SCRIPT = os.path.join(ROOT, "scripts", "build_proof.py")
SUMMARY = os.path.join(ROOT, "data", "derived", "summary.json")
INDEX = os.path.join(ROOT, "app", "index.html")


def read(path: str) -> str:
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class TestTheProofPage(unittest.TestCase):
    def setUp(self) -> None:
        self.page = read(PAGE)
        with open(SUMMARY, encoding="utf-8") as handle:
            self.summary = json.load(handle)

    def test_the_page_is_exactly_what_the_generator_produces(self) -> None:
        """No hand edit survives: the committed page is regenerated and compared."""
        result = subprocess.run(
            [sys.executable, SCRIPT, "--check"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_the_page_loads_nothing_from_a_third_party(self) -> None:
        loaded = re.findall(r'(?:src|href)="(https?://[^"]+)"', self.page)
        for url in loaded:
            self.assertFalse(
                url.endswith((".js", ".css", ".png", ".svg", ".woff", ".woff2")),
                f"the page loads a third party resource: {url}",
            )
        self.assertNotIn("<script", self.page)

    def test_the_snapshot_digest_is_the_digest_on_disk(self) -> None:
        label = self.summary["publication_label"]
        path = os.path.join(ROOT, "snapshots", "published", label + ".json")
        with open(path, "rb") as handle:
            expected = hashlib.sha256(handle.read()).hexdigest()
        self.assertIn(expected, self.page)

    def test_the_page_names_its_publication(self) -> None:
        self.assertIn(self.summary["publication_label"], self.page)
        self.assertIn(f"{self.summary['coverage']['swaps_measured']:,}", self.page)

    def test_the_page_carries_the_commands_that_verify_it(self) -> None:
        self.assertIn("python scripts/verify_published.py", self.page)
        self.assertIn("bash scripts/reproduce.sh", self.page)

    def test_the_page_is_linked_from_the_tool(self) -> None:
        self.assertIn('href="proof.html"', read(INDEX))


if __name__ == "__main__":
    unittest.main()
