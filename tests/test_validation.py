"""Tests for the independent reimplementation of M1.

`validation/independent_m1.py` is a second implementation of the headline
metric, written by the same author, that shares no code with the
production package. This test runs it against the committed archive and
against the published summary, so the cross check runs on every push
rather than only when somebody remembers to run it.

The cross check is pinned to the windows that the published snapshot
covers. The archive keeps growing, and a check over a different set of
windows would be a check of a different measurement.

An external reimplementation is still wanted; `CONTRIBUTING.md` says how
to contribute one.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "validation"))

import independent_m1 as validation  # noqa: E402

SUMMARY = os.path.join(ROOT, "data", "derived", "summary.json")


def published_windows() -> list[str]:
    """The windows the published snapshot covers."""
    with open(SUMMARY, "r", encoding="utf-8") as handle:
        summary = json.load(handle)
    return summary.get("dataset", {}).get("window_names") or []


def run_validation(output: str) -> dict:
    """Run the independent implementation over the published windows."""
    windows = published_windows()
    argv = sys.argv
    sys.argv = ["independent_m1.py", "--skip-chain", "--out", output]
    if windows:
        sys.argv.extend(["--windows", ",".join(windows)])
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            validation.main()
    finally:
        sys.argv = argv
    with open(output, "r", encoding="utf-8") as handle:
        return json.load(handle)


def published_rows_present() -> bool:
    """Whether the published row table is in the working tree.

    The row table is a release asset rather than a committed file, so a
    fresh checkout does not have it. The cross check of the statistics
    runs either way; the check of the rows runs when the table is there,
    and the CI downloads it from the release so that it runs there too.
    """
    for name in ("swaps.csv.xz", "swaps.csv"):
        if os.path.exists(os.path.join(ROOT, "data", "derived", name)):
            return True
    return False


class TestIndependentReimplementation(unittest.TestCase):
    def test_the_local_keccak_is_keccak(self) -> None:
        # The validation module derives the event topic with its own
        # Keccak-256 rather than importing the production one, so its
        # permutation has to be checked against a known digest.
        validation.check_keccak()

    def test_the_derived_topic_matches_the_known_topic(self) -> None:
        self.assertEqual(
            validation.swap_topic0(),
            "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67",
        )

    def test_the_independent_implementation_reproduces_the_published_numbers(self) -> None:
        with tempfile.TemporaryDirectory(prefix="execution-index-validation-") as directory:
            report = run_validation(os.path.join(directory, "independent_m1.json"))

        with open(SUMMARY, "r", encoding="utf-8") as handle:
            published = json.load(handle)

        self.assertEqual(
            report["diff_against_the_published_numbers"]["differences"],
            0,
            "the independent implementation disagrees with the published statistics",
        )
        self.assertEqual(
            report["row_diff"]["differences"],
            0,
            "the independent implementation disagrees with the published rows",
        )
        self.assertEqual(
            report["independent_m1"]["headline"],
            published["M1"]["swaps_above_floor"],
        )
        if not published_rows_present():
            self.skipTest("the published row table is not in the working tree")
        self.assertEqual(
            report["row_diff"]["compared"],
            published["M1"]["unfiltered_gross"]["n"],
        )

    def test_every_published_row_is_the_rounded_exact_value(self) -> None:
        # The published numbers are the correctly rounded form of the exact
        # rational values, so no published row may differ from the
        # independent implementation by more than half of the last
        # published digit.
        if not published_rows_present():
            self.skipTest("the published row table is not in the working tree")
        with tempfile.TemporaryDirectory(prefix="execution-index-validation-") as directory:
            report = run_validation(os.path.join(directory, "independent_m1.json"))

        self.assertLessEqual(
            report["row_diff"]["worst_difference_bps"],
            report["row_diff"]["tolerance_bps"],
        )


if __name__ == "__main__":
    unittest.main()
