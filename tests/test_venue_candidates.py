"""Tests for the venue candidate analysis.

The analysis records the largest unlabelled swap destinations and the facts
that can be measured about them. Its point is what it refuses to do: it adds
no protocol label without a verifiable source, and it changes no registry.
These tests check that, and the internal consistency of the committed file.
"""

from __future__ import annotations

import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMMITTED = os.path.join(ROOT, "data", "derived", "venue_candidates.json")
REGISTRY = os.path.join(ROOT, "data", "venues.json")
SCRIPT = os.path.join(ROOT, "scripts", "venue_candidates.py")


def read_json(path: str) -> dict:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


class TestTheCandidates(unittest.TestCase):
    def setUp(self) -> None:
        self.document = read_json(COMMITTED)
        self.candidates = self.document["candidates"]

    def test_the_file_exists_and_names_its_publication(self) -> None:
        self.assertTrue(self.document["publication_label"])
        self.assertTrue(self.document["windows"])

    def test_ranking_is_by_swap_count_then_address(self) -> None:
        keys = [(-entry["swaps"], entry["address"]) for entry in self.candidates]
        self.assertEqual(keys, sorted(keys))

    def test_no_protocol_is_claimed_without_evidence(self) -> None:
        for entry in self.candidates:
            self.assertTrue(entry["attribution"].startswith("none"), entry["address"])
            self.assertNotIn("protocol", entry)

    def test_the_registry_is_not_changed_by_the_analysis(self) -> None:
        self.assertFalse(self.document["registry_changed"])

    def test_every_candidate_has_code_and_consistent_counts(self) -> None:
        for entry in self.candidates:
            self.assertGreater(entry["code_bytes"], 0, entry["address"])
            self.assertGreater(entry["swaps"], 0)
            self.assertLessEqual(sum(item["swaps"] for item in entry["selectors"]), entry["swaps"])
            self.assertLessEqual(entry["pools"], entry["swaps"])
            self.assertEqual(sum(entry["pool_protocols"].values()), entry["swaps"])

    def test_no_candidate_is_already_in_the_registry(self) -> None:
        """If one were, the ranking would be reading a labelled destination."""
        known = {venue["address"] for venue in read_json(REGISTRY)["venues"]}
        for entry in self.candidates:
            self.assertNotIn(entry["address"], known)

    def test_the_script_records_the_code_source(self) -> None:
        with open(SCRIPT, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("arb1.arbitrum.io/rpc", text)
        self.assertIn("2026-12-21", text)


if __name__ == "__main__":
    unittest.main()
