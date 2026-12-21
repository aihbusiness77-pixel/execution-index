"""Tests for the independent M3 cross check.

M3 is the trader's own protection. The published block is arithmetic over
the decoded bound columns of the row table, and `validation/independent_m3.py`
recounts it with its own code. These tests check the claims that can be
checked cheaply: that the file stays independent, that it is wired into the
reproduction entry point and the continuous integration runner, that its
aggregation follows the published rules on a table with known answers, and
that it fails when the published block and the recount disagree.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "validation", "independent_m3.py")
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "ci.yml")
REPRODUCE = os.path.join(ROOT, "scripts", "reproduce.sh")
METHODOLOGY = os.path.join(ROOT, "METHODOLOGY.md")


def read(path: str) -> str:
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def load_module():
    spec = importlib.util.spec_from_file_location("independent_m3", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def row(notional: float, order_type: str = "", limit: str = "", realised: int = 1000,
        validated: str = "", excess: str = "0.5") -> dict:
    return {
        "notional_usd": str(notional),
        "order_type": order_type,
        "limit_out_raw": limit,
        "amount_out_raw": str(realised),
        "limit_validated": validated,
        "excess_bps": excess,
    }


class TestTheFile(unittest.TestCase):
    def test_the_cross_check_exists(self) -> None:
        self.assertTrue(os.path.exists(SCRIPT))

    def test_it_imports_nothing_from_the_package(self) -> None:
        tree = ast.parse(read(SCRIPT))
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

    def test_it_uses_only_the_standard_library(self) -> None:
        tree = ast.parse(read(SCRIPT))
        imported: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.extend(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.append(node.module.split(".")[0])
        offenders = [name for name in imported if name not in sys.stdlib_module_names]
        self.assertEqual(offenders, [])

    def test_it_states_what_it_cannot_catch(self) -> None:
        """The decoder is not reimplemented here, and the file says so."""
        text = read(SCRIPT)
        self.assertIn("decoder", text)
        self.assertIn("cannot catch", text)

    def test_it_names_no_first(self) -> None:
        text = read(SCRIPT).lower()
        self.assertNotIn("the first public", text)
        self.assertNotIn("the first continuously", text)

    def test_the_methodology_names_it(self) -> None:
        self.assertIn("validation/independent_m3.py", read(METHODOLOGY))

    def test_the_continuous_integration_runs_it(self) -> None:
        workflow = read(WORKFLOW)
        self.assertIn("validation/independent_m3.py", workflow)
        self.assertIn("--require-row-table", workflow)

    def test_the_reproduction_entry_point_runs_it(self) -> None:
        reproduce = read(REPRODUCE)
        self.assertIn("validation/independent_m3.py", reproduce)
        self.assertIn("9/10", reproduce)


class TestTheRules(unittest.TestCase):
    """The aggregation follows the published rules, on a table with known answers."""

    def setUp(self) -> None:
        self.module = load_module()

    def test_the_counts(self) -> None:
        rows = [
            # Below the floor: not in the headline set at all.
            row(50.0, "exact_input", "900", 1000, "True"),
            # No order type: not recovered.
            row(200.0),
            # A bound of zero: unset, and not a bounded swap.
            row(200.0, "exact_input", "0", 1000, "True"),
            # A negative bound: dropped.
            row(200.0, "exact_input", "-5", 1000, "True"),
            # A validated bound with headroom: 10000*(1000-990)/1000 = 100 bps.
            row(200.0, "exact_input", "990", 1000, "True"),
            # An invalid bound: counted as invalid, not as validated.
            row(200.0, "exact_input", "500", 1000, "False"),
            # An exhausted bound: room = 10000*(1000-999.5)/1000, but the
            # column is an integer, so a realised output equal to the bound.
            row(200.0, "exact_input", "1000", 1000, "True"),
            # An exact output order: no bound argument.
            row(200.0, "exact_output", "", 1000),
        ]
        mine = self.module.aggregate(rows)
        self.assertEqual(mine["headline"], 7)
        self.assertEqual(mine["recovered"], 6)
        self.assertEqual(mine["exact_output"], 1)
        self.assertEqual(mine["unset"], 1)
        self.assertEqual(mine["negative"], 1)
        self.assertEqual(mine["bounded"], 3)
        self.assertEqual(mine["invalid"], 1)
        self.assertEqual(mine["validated"], 2)
        self.assertEqual(mine["violated"], 0)
        self.assertEqual(mine["exhausted"], 1)
        self.assertEqual(mine["headroom"]["n"], 2)
        self.assertEqual(mine["headroom"]["max"], 100.0)

    def test_a_realised_output_below_the_bound_is_a_violation(self) -> None:
        # A successful swap cannot normally violate its bound; the count
        # exists so that a decoder that produced one would be visible.
        mine = self.module.aggregate([row(200.0, "exact_input", "1005", 1000, "True")])
        self.assertEqual(mine["violated"], 1)

    def test_the_identity_holds_and_a_broken_partition_is_refused(self) -> None:
        mine = self.module.aggregate([row(200.0, "exact_input", "990", 1000, "True")])
        self.assertIn("recovered 1", self.module.identity(mine))
        mine["bounded"] += 1
        with self.assertRaises(self.module.Failure):
            self.module.identity(mine)


class TestTheComparison(unittest.TestCase):
    def setUp(self) -> None:
        self.module = load_module()
        self.mine = {
            "headline": 10,
            "recovered": 4,
            "exact_output": 1,
            "with_bound": 3,
            "unset": 1,
            "negative": 0,
            "bounded": 2,
            "invalid": 0,
            "validated": 2,
            "violated": 0,
            "exhausted": 1,
            "headroom": {"n": 2, "median": 0.5, "p10": 0.0, "p90": 1.0, "p99": 1.0,
                         "mean": 0.5, "min": 0.0, "max": 1.0},
            "exhausted_excess": {"n": 1, "median": 0.5, "p10": 0.5, "p90": 0.5, "p99": 0.5,
                                 "mean": 0.5, "min": 0.5, "max": 0.5},
            "order_types": {"exact_input": 3, "exact_output": 1},
        }

    def published(self) -> dict:
        return {
            "coverage": {"swaps_with_recovered_order": 4, "swaps_total": 10, "coverage_pct": 40.0},
            "swaps_with_no_recoverable_bound": 6,
            "unprotected_share_pct": 25.0,
            "exact_output_share_pct": 25.0,
            "bounded_swaps": 2,
            "bounded_share_of_recovered_pct": 50.0,
            "validated_bounds": 2,
            "invalid_bounds": 0,
            "violated_bounds": 0,
            "headroom_bps": {"n": 2, "median": 0.5, "p10": 0.0, "p90": 1.0, "p99": 1.0,
                             "mean": 0.5, "min": 0.0, "max": 1.0},
            "headroom_exhausted": 1,
            "headroom_exhausted_pct": 50.0,
            "excess_shortfall_of_exhausted_bps": {"n": 1, "median": 0.5, "p10": 0.5,
                                                  "p90": 0.5, "p99": 0.5, "mean": 0.5,
                                                  "min": 0.5, "max": 0.5},
        }

    def test_a_matching_block_passes(self) -> None:
        checks, failures = self.module.compare(self.mine, self.published())
        self.assertEqual(failures, [])
        self.assertGreater(checks, 20)

    def test_a_changed_count_fails(self) -> None:
        published = self.published()
        published["headroom_exhausted"] = 2
        _checks, failures = self.module.compare(self.mine, published)
        self.assertTrue(any("headroom_exhausted" in message for message in failures))

    def test_a_changed_distribution_fails(self) -> None:
        published = self.published()
        published["headroom_bps"]["median"] = 0.6
        _checks, failures = self.module.compare(self.mine, published)
        self.assertTrue(any("headroom_bps.median" in message for message in failures))

    def test_a_changed_percentage_fails(self) -> None:
        published = self.published()
        published["coverage"]["coverage_pct"] = 41.0
        _checks, failures = self.module.compare(self.mine, published)
        self.assertTrue(any("coverage_pct" in message for message in failures))


if __name__ == "__main__":
    unittest.main()
