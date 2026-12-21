"""Tests for the independent full-archive audit.

The audit is a claim about the project: that every published number can be
re-derived from the committed archive by an implementation that shares no
code with the production package. These tests check the claim that can be
checked cheaply, without running the whole audit, which takes about half a
minute and runs in the continuous integration workflow instead.
"""

from __future__ import annotations

import ast
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUDIT = os.path.join(ROOT, "validation", "independent_audit.py")
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "ci.yml")
REPRODUCE = os.path.join(ROOT, "scripts", "reproduce.sh")
METHODOLOGY = os.path.join(ROOT, "METHODOLOGY.md")


def read(path: str) -> str:
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class TestTheIndependentAudit(unittest.TestCase):
    def test_the_audit_exists(self) -> None:
        self.assertTrue(os.path.exists(AUDIT))

    def test_the_audit_imports_nothing_from_the_package(self) -> None:
        """The point of the file is that it shares no code with the pipeline."""
        tree = ast.parse(read(AUDIT))
        imported: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.extend(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imported.append(node.module.split(".")[0])
                elif node.level:
                    imported.append(".")
        self.assertNotIn("execution_index", imported)
        self.assertNotIn(".", imported)

    def test_the_audit_uses_only_the_standard_library(self) -> None:
        import sys

        tree = ast.parse(read(AUDIT))
        imported: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.extend(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.append(node.module.split(".")[0])
        allowed = set(sys.stdlib_module_names)
        offenders = [name for name in imported if name not in allowed]
        self.assertEqual(offenders, [])

    def test_the_audit_is_run_by_the_continuous_integration(self) -> None:
        workflow = read(WORKFLOW)
        self.assertIn("validation/independent_audit.py", workflow)
        self.assertIn("--require-row-table", workflow)

    def test_the_audit_is_part_of_the_reproduction_entry_point(self) -> None:
        reproduce = read(REPRODUCE)
        self.assertIn("validation/independent_audit.py", reproduce)
        self.assertIn("8/10", reproduce)

    def test_the_audit_states_what_it_cannot_catch(self) -> None:
        """A cross check that shares an author cannot close the misconception gap."""
        text = read(AUDIT)
        self.assertIn("shared misconception", text)
        self.assertIn("docs/REPRODUCE-M1.md", text)

    def test_the_audit_names_the_trap_it_hit(self) -> None:
        """The Fraction sum is a real trap, and it is recorded rather than hidden."""
        text = read(AUDIT)
        self.assertIn("Fraction", text)
        self.assertIn("least common multiple", text)

    def test_the_audit_does_not_claim_a_first(self) -> None:
        text = read(AUDIT).lower()
        self.assertNotIn("the first public", text)
        self.assertNotIn("the first continuously", text)

    def test_the_methodology_names_the_audit(self) -> None:
        methodology = read(METHODOLOGY)
        self.assertIn("validation/independent_audit.py", methodology)

    def test_the_audit_checks_every_published_artifact(self) -> None:
        """The files it compares against are the published artifacts."""
        text = read(AUDIT)
        for artifact in (
            '"data", "derived", "summary.json"',
            '"data", "derived", "swaps.csv.xz"',
            '"data", "derived", "usdg_benchmark.json"',
            '"data", "derived", "pool_buckets.json"',
            '"data", "pools.json"',
        ):
            self.assertIn(artifact, text)


class TestTheAuditNumbers(unittest.TestCase):
    """The constants the audit uses are the pre-registered ones."""

    def setUp(self) -> None:
        self.source = read(AUDIT)

    def test_the_floor_is_the_preregistered_one(self) -> None:
        self.assertRegex(self.source, r"FLOOR\s*=\s*100\.0")

    def test_the_thresholds_are_the_preregistered_ones(self) -> None:
        self.assertRegex(self.source, r"THRESHOLDS\s*=\s*\(1,\s*5,\s*10,\s*50,\s*100\)")

    def test_the_buckets_are_the_preregistered_ones(self) -> None:
        for name in ("under_100", "100_1k", "1k_10k", "10k_100k", "over_100k"):
            self.assertIn(f'"{name}"', self.source)

    def test_the_rounding_is_halves_away_from_zero(self) -> None:
        self.assertIn("halves away from zero", self.source)

    def test_the_percentile_rule_is_the_nearest_rank(self) -> None:
        self.assertIn("nearest rank", self.source)


if __name__ == "__main__":
    unittest.main()
