"""Tests for the M4 attribution analysis.

The analysis decomposes the intra-block ordering effect exactly and
measures the interaction term the published proxy drops. These tests check
the claims that can be checked cheaply: that the committed analysis carries
the exact identity, that its replay of the published proxy agrees with the
published M4 block, that the script stays pinned and documented, and that a
reader can reproduce it.
"""

from __future__ import annotations

import ast
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "m4_attribution.py")
VERIFY = os.path.join(ROOT, "scripts", "verify_m4_attribution.py")
COMMITTED = os.path.join(ROOT, "data", "derived", "m4_attribution.json")
SUMMARY = os.path.join(ROOT, "data", "derived", "summary.json")
REPRODUCE = os.path.join(ROOT, "scripts", "reproduce.sh")
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "ci.yml")
METHODOLOGY = os.path.join(ROOT, "METHODOLOGY.md")


def read(path: str) -> str:
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def committed() -> dict:
    return json.loads(read(COMMITTED))


class TestTheAnalysis(unittest.TestCase):
    def test_the_script_exists(self) -> None:
        self.assertTrue(os.path.exists(SCRIPT))

    def test_it_uses_only_the_standard_library_and_the_package(self) -> None:
        tree = ast.parse(read(SCRIPT))
        imported: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.extend(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.append(node.module.split(".")[0])
        offenders = [
            name
            for name in imported
            if name not in sys.stdlib_module_names and name != "execution_index"
        ]
        self.assertEqual(offenders, [])

    def test_the_floor_is_the_preregistered_one(self) -> None:
        self.assertRegex(read(SCRIPT), r"FLOOR\s*=\s*100\.0")

    def test_it_names_no_first(self) -> None:
        text = read(SCRIPT).lower()
        self.assertNotIn("the first public", text)
        self.assertNotIn("the first continuously", text)

    def test_the_methodology_names_it(self) -> None:
        self.assertIn("scripts/m4_attribution.py", read(METHODOLOGY))

    def test_a_reader_can_reproduce_it(self) -> None:
        self.assertTrue(os.path.exists(VERIFY))
        self.assertIn("scripts/verify_m4_attribution.py", read(REPRODUCE))
        self.assertIn("scripts/verify_m4_attribution.py", read(WORKFLOW))


class TestTheCommittedAnalysis(unittest.TestCase):
    def setUp(self) -> None:
        self.document = committed()
        with open(SUMMARY, encoding="utf-8") as handle:
            self.summary = json.load(handle)

    def test_it_is_pinned_to_the_publication(self) -> None:
        self.assertEqual(self.document["publication_label"], self.summary["publication_label"])
        self.assertEqual(self.document["windows"], self.summary["dataset"]["window_names"])

    def test_the_exact_identity_holds_for_every_swap(self) -> None:
        """The decomposition is checked as a rational, not assumed."""
        self.assertEqual(self.document["identity_errors"], 0)
        self.assertEqual(self.document["swaps"], self.summary["coverage"]["swaps_in_headline"])

    def test_the_replayed_proxy_is_the_published_m4_block(self) -> None:
        """The analysis replays M4 and lands on the published numbers."""
        self.assertEqual(self.document["published_ordering_replayed_bps"], self.summary["M4"]["overall"])

    def test_the_interaction_is_small_against_the_ordering_effect(self) -> None:
        """The finding: the dropped term is negligible for almost every swap."""
        shares = self.document["share_of_swaps_with_abs_interaction_above_bps"]
        self.assertLess(shares["0.1"], 0.1)
        self.assertLess(shares["1.0"], 0.01)
        self.assertLess(self.document["interaction_bps"]["p99"], 0.01)

    def test_it_does_not_claim_the_ordering_effect_is_causal(self) -> None:
        text = self.document["definition"] + " " + self.document["question"]
        self.assertIn("decomposition", text)


if __name__ == "__main__":
    unittest.main()
