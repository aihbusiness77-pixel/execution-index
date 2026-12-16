"""The reference sensitivity analysis has to stay true to its own numbers.

`scripts/reference_sensitivity.py` answers the question the closest
published competitor forces: how much of the headline execution shortfall
is the choice of reference price rather than the execution. It is dated,
pinned to the windows it was written against, and it is quoted in the
README and in section 5.9 of the paper.

These tests hold three things together:

- the script, run offline over the committed archive, reproduces the
  committed analysis exactly;
- the numbers the README and the paper quote are the numbers in the
  analysis, not numbers someone typed by hand;
- the published metric did not move: the analysis is an addition, not a
  change, and the headline the project reports is still the headline the
  publication carries.

The test runs the script as a subprocess, because that is how a reader
runs it. It needs no network, no packages and no gas.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "reference_sensitivity.py")
ANALYSIS = os.path.join(ROOT, "data", "derived", "reference_sensitivity.json")
SUMMARY = os.path.join(ROOT, "data", "derived", "summary.json")
PAPER = os.path.join(ROOT, "paper", "index.md")
README = os.path.join(ROOT, "README.md")
DECISIONS = os.path.join(ROOT, "DECISIONS.md")

# The set the paper and the README quote: the Uniswap v3 pools, at or
# above the notional floor, against the two constructions.
SET = "notional at least 100 USD, Uniswap v3 pools"
PREVIOUS = "previous swap in the same pool"
ORACLE = "the pool price at the start of a 240 block minute"


def read_json(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


class TestTheAnalysisReproduces(unittest.TestCase):
    """The script and its committed output are the same thing."""

    def test_the_script_reproduces_the_committed_analysis(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            output = os.path.join(folder, "reference_sensitivity.json")
            result = subprocess.run(
                [sys.executable, SCRIPT, "--output", output],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=1800,
            )
            self.assertEqual(result.returncode, 0, result.stderr[-2000:])
            regenerated = read_json(output)
        committed = read_json(ANALYSIS)
        self.assertEqual(
            regenerated,
            committed,
            "the analysis does not reproduce; the archive or the method changed",
        )

    def test_the_analysis_is_pinned_to_its_windows(self) -> None:
        document = read_json(ANALYSIS)
        self.assertEqual(document["publication_label"], "2026-12-15T095811Z")
        self.assertTrue(document["windows"], "the analysis is not pinned to windows")
        self.assertIn(
            "swaps_20261215T095103Z",
            document["windows"],
            "the last published window is not in the pin",
        )

    def test_the_analysis_names_its_approximation(self) -> None:
        document = read_json(ANALYSIS)
        approximation = document["minute_approximation"]
        self.assertEqual(approximation["bucket_sizes_in_blocks"], [120, 240, 360])
        self.assertIn("250 milliseconds", approximation["block_time_assumption"])


class TestTheDocumentsQuoteTheAnalysis(unittest.TestCase):
    """A number in a document is a number in the data."""

    def setUp(self) -> None:
        self.document = read_json(ANALYSIS)
        self.entry = self.document["sets"][SET]
        self.previous = self.entry[PREVIOUS]["median_absolute_bps"]
        self.oracle = self.entry[ORACLE]["median_absolute_bps"]

    def test_the_effect_is_larger_than_the_signal_it_measures(self) -> None:
        # The claim the paper makes: the convention is worth more than
        # the quantity being measured.
        excess = read_json(SUMMARY)["M1"]["excess_beyond_disclosed_fee"]["median"]
        self.assertGreater(
            self.oracle - self.previous,
            excess,
            "the shift in the reference no longer exceeds the excess shortfall",
        )

    def test_the_paper_quotes_the_numbers(self) -> None:
        paper = read(PAPER)
        for value in (self.previous, self.oracle, round(self.oracle - self.previous, 4)):
            with self.subTest(value=value):
                self.assertIn(f"{value:.4f}", paper)

    def test_the_readme_quotes_the_numbers(self) -> None:
        readme = read(README)
        for value in (self.previous, self.oracle, round(self.oracle - self.previous, 4)):
            with self.subTest(value=value):
                self.assertIn(f"{value:.4f}", readme)

    def test_the_decision_records_the_shift(self) -> None:
        decisions = read(DECISIONS)
        self.assertIn("D39", decisions)
        self.assertIn(f"{self.oracle - self.previous:.4f}", decisions)

    def test_the_effect_holds_for_every_minute_size(self) -> None:
        # The direction and the order of magnitude do not depend on how
        # a minute is approximated.
        excess = read_json(SUMMARY)["M1"]["excess_beyond_disclosed_fee"]["median"]
        for size in (120, 240, 360):
            with self.subTest(minute_blocks=size):
                key = f"the pool price at the start of a {size} block minute"
                oracle = self.entry[key]["median_absolute_bps"]
                self.assertGreater(oracle, self.previous)
                self.assertGreater(oracle - self.previous, excess)


class TestTheMetricDidNotMove(unittest.TestCase):
    """The finding was an addition to the paper, not a change to the data."""

    def test_the_headline_is_the_published_one(self) -> None:
        summary = read_json(SUMMARY)
        gross = summary["M1"]["gross"]
        excess = summary["M1"]["excess_beyond_disclosed_fee"]
        self.assertEqual(gross["median"], 5.3804)
        self.assertEqual(excess["median"], 0.4634)
        self.assertEqual(gross["n"], 114125)
        self.assertEqual(summary["coverage"]["swaps_below_floor"], 59905)

    def test_the_headline_set_of_the_analysis_is_the_headline_set(self) -> None:
        # The floor is part of the metric, so the analysis and the
        # publication must agree about which swaps count.
        summary = read_json(SUMMARY)
        document = read_json(ANALYSIS)
        self.assertEqual(
            document["sets"]["notional at least 100 USD"][PREVIOUS]["n"],
            summary["M1"]["gross"]["n"],
        )

    def test_the_analysis_covers_the_whole_archive(self) -> None:
        document = read_json(ANALYSIS)
        self.assertEqual(
            document["sets"]["every swap"][PREVIOUS]["n"],
            document["swaps_in_the_archive"] - document["pools"],
            "one swap per pool has no previous swap to be measured against",
        )


if __name__ == "__main__":
    unittest.main()
