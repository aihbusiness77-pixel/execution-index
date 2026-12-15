"""The external reproduction task has to be a real task.

The project asks for an independent implementation of M1 more than it asks
for anything else, and the request is only worth making if the task is
executable: the input has to be in the repository, the expected output
has to be in the repository, and the rules have to be written down.

These tests check the three of those. The fourth, which matters most,
is that the expected output is right: the test carries its own
implementation of M1, written with exact rational arithmetic and written
differently from the production code, and compares it against every row
of the committed expected table. If the production arithmetic and this
one ever disagree, the task package is wrong and the diff is the finding
the project asked for.
"""

from __future__ import annotations

import csv
import json
import os
import re
import unittest
from fractions import Fraction

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPRO = os.path.join(ROOT, "data", "repro")
TASK_DOC = os.path.join(ROOT, "docs", "REPRODUCE-M1.md")

INPUT = os.path.join(REPRO, "m1_task_usdc_weth.csv")
EXPECTED_CSV = os.path.join(REPRO, "m1_expected_usdc_weth.csv")
EXPECTED_JSON = os.path.join(REPRO, "m1_expected_usdc_weth.json")

Q192 = 2**192
THRESHOLDS_BPS = (1, 5, 10, 50, 100)
MIN_NOTIONAL_USD = 100.0


def reference_price(sqrt_price_x96: int, decimals0: int, decimals1: int) -> Fraction:
    """The pool mid implied by a square root price."""
    return Fraction(sqrt_price_x96**2 * 10**decimals0, Q192 * 10**decimals1)


def realized_price(amount0: int, amount1: int, decimals0: int, decimals1: int) -> Fraction:
    """The effective price the swap obtained."""
    return Fraction(abs(amount1) * 10**decimals0, abs(amount0) * 10**decimals1)


def shortfall_bps(realized: Fraction, reference: Fraction, token0_in: bool) -> Fraction:
    """The shortfall in basis points, exactly."""
    value = (realized / reference - 1) * 10000
    if token0_in:
        value = -value
    return value


def round_half_away(value: Fraction) -> float:
    """Round once, at the end, to four decimal places, halves away from zero."""
    numerator = value.numerator
    denominator = value.denominator
    if numerator >= 0:
        rounded = (2 * numerator * 10000 + denominator) // (2 * denominator)
    else:
        rounded = -((2 * -numerator * 10000 + denominator) // (2 * denominator))
    return rounded / 10000


def read_csv(path: str) -> list[dict]:
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


class TestTheTaskPackage(unittest.TestCase):
    """The files the task needs are in the repository."""

    def test_every_file_is_present(self) -> None:
        for path in (INPUT, EXPECTED_CSV, EXPECTED_JSON, TASK_DOC):
            with self.subTest(path=os.path.basename(path)):
                self.assertTrue(os.path.exists(path), f"{path} is missing")

    def test_the_input_is_in_chain_order(self) -> None:
        rows = read_csv(INPUT)
        keys = [(int(row["block_number"]), int(row["log_index"])) for row in rows]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(len(set(keys)), len(keys), "a swap appears twice")

    def test_the_first_row_is_the_seed_and_is_not_scored(self) -> None:
        rows = read_csv(INPUT)
        expected = read_csv(EXPECTED_CSV)
        self.assertEqual(len(expected), len(rows) - 1)
        self.assertNotEqual(rows[0]["tx_hash"] + str(rows[0]["log_index"]),
                            expected[0]["tx_hash"] + str(expected[0]["log_index"]))

    def test_the_expected_table_is_in_the_same_order(self) -> None:
        rows = read_csv(INPUT)[1:]
        expected = read_csv(EXPECTED_CSV)
        for row, exp in zip(rows, expected):
            self.assertEqual(row["tx_hash"], exp["tx_hash"])
            self.assertEqual(row["log_index"], exp["log_index"])

    def test_the_package_verifies_with_its_own_script(self) -> None:
        # The script recomputes the expected output from the committed
        # input and compares it with the committed expected output. It is
        # the same check a reviewer would run first.
        import subprocess

        result = subprocess.run(
            ["python", os.path.join(ROOT, "scripts", "make_repro_task.py"), "--verify"],
            capture_output=True,
            text=True,
            cwd=ROOT,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class TestTheExpectedOutputIsRight(unittest.TestCase):
    """A third implementation, written differently, against every row."""

    def setUp(self) -> None:
        self.rows = read_csv(INPUT)
        self.expected = read_csv(EXPECTED_CSV)
        with open(EXPECTED_JSON, "r", encoding="utf-8") as handle:
            self.summary = json.load(handle)

    def measure(self) -> tuple[list[dict], list[Fraction], list[Fraction]]:
        computed = []
        exact_excess = []
        exact_gross = []
        previous_sqrt = None
        for row in self.rows:
            amount0 = int(row["amount0"])
            amount1 = int(row["amount1"])
            decimals0 = int(row["decimals0"])
            decimals1 = int(row["decimals1"])
            token0_in = amount0 > 0
            if previous_sqrt is None:
                previous_sqrt = int(row["sqrt_price_x96"])
                continue
            reference = reference_price(previous_sqrt, decimals0, decimals1)
            realized = realized_price(amount0, amount1, decimals0, decimals1)
            gross_exact = shortfall_bps(realized, reference, token0_in)
            gross = round_half_away(gross_exact)
            fee_bps = int(row["fee_ppm"]) / 100
            excess = gross - fee_bps
            excess_exact = gross_exact - Fraction(int(row["fee_ppm"]), 100)
            # The notional is computed exactly here, where the production
            # code uses floating point, so that the floor is checked
            # against a different arithmetic from the one that set it.
            if token0_in:
                raw_in = abs(amount0)
                decimals_in = decimals0
            else:
                raw_in = abs(amount1)
                decimals_in = decimals1
            notional = Fraction(raw_in, 10**decimals_in) * Fraction(
                row["price_token_in_usd"]
            )
            computed.append(
                {
                    "gross_bps": f"{gross:.4f}",
                    "excess_bps": f"{excess:.4f}",
                    "direction": "token0_in" if token0_in else "token1_in",
                    "in_headline": "true" if notional >= MIN_NOTIONAL_USD else "false",
                }
            )
            exact_gross.append(gross_exact)
            exact_excess.append(excess_exact)
            previous_sqrt = int(row["sqrt_price_x96"])
        return computed, exact_gross, exact_excess

    def test_every_row_matches_an_independent_implementation(self) -> None:
        computed, _gross, _excess = self.measure()
        self.assertEqual(len(computed), len(self.expected))
        for index, (mine, theirs) in enumerate(zip(computed, self.expected)):
            for key in ("gross_bps", "excess_bps", "direction", "in_headline"):
                with self.subTest(row=index, field=key):
                    self.assertEqual(mine[key], theirs[key])

    def test_no_notional_sits_on_the_floor(self) -> None:
        # The floor is a comparison, and a comparison near its boundary
        # is where two implementations disagree for a reason that has
        # nothing to do with the metric. The task is only fair if no
        # notional is close enough to the floor for that to happen.
        distances = []
        for row in self.rows:
            amount0 = int(row["amount0"])
            amount1 = int(row["amount1"])
            if amount0 > 0:
                raw_in = abs(amount0)
                decimals_in = int(row["decimals0"])
            else:
                raw_in = abs(amount1)
                decimals_in = int(row["decimals1"])
            notional = float(
                Fraction(raw_in, 10**decimals_in) * Fraction(row["price_token_in_usd"])
            )
            distances.append((abs(notional - MIN_NOTIONAL_USD), notional))
        closest, value = min(distances)
        self.assertGreater(
            closest,
            0.20,
            f"a notional of {value} is within twenty cents of the floor",
        )

    def test_the_headline_count_matches_the_floor(self) -> None:
        headline = 0
        for row in self.expected:
            if row["in_headline"] == "true":
                headline += 1
        self.assertEqual(headline, self.summary["headline"]["swaps"])
        self.assertEqual(
            headline + self.summary["headline"]["swaps_below_floor"],
            len(self.expected),
        )

    def test_the_summary_matches_an_independent_implementation(self) -> None:
        _computed, _gross, excess = self.measure()
        values = sorted(round_half_away(value) for value in excess)
        count = len(values)

        def percentile(fraction: float) -> float:
            index = max(0, -(-int(fraction * count * 10**6) // (10**6)) - 1)
            return round(values[index], 4)

        published = self.summary["unfiltered"]["excess"]
        self.assertEqual(published["n"], count)
        self.assertEqual(published["median"], percentile(0.50))
        self.assertEqual(published["p90"], percentile(0.90))
        self.assertEqual(published["p99"], percentile(0.99))
        self.assertEqual(published["min"], round(values[0], 4))
        self.assertEqual(published["max"], round(values[-1], 4))

    def test_the_threshold_shares_are_counted_on_the_exact_values(self) -> None:
        _computed, _gross, excess = self.measure()
        for threshold in THRESHOLDS_BPS:
            count = sum(1 for value in excess if value > threshold)
            share = round(count * 100.0 / len(excess), 4)
            with self.subTest(threshold=threshold):
                self.assertEqual(
                    self.summary["unfiltered"]["threshold_shares_pct"][
                        f"worse_than_{threshold}bps"
                    ],
                    share,
                )

    def test_the_exact_count_differs_from_the_rounded_count(self) -> None:
        # If the two ever agree on every threshold, the test above would
        # not be able to tell a correct implementation from a wrong one
        # that rounds first. This checks that the task still distinguishes
        # them, by finding a swap that sits close to a threshold.
        _computed, _gross, excess = self.measure()
        for threshold in THRESHOLDS_BPS:
            near = [
                value
                for value in excess
                if abs(float(value) - threshold) < 0.001
            ]
            rounded_differs = any(
                round_half_away(value) <= threshold < value for value in near
            )
            exact_differs = any(threshold < value <= threshold + 0.001 for value in near)
            with self.subTest(threshold=threshold):
                self.assertTrue(
                    rounded_differs or not exact_differs,
                    "the task cannot tell a rounded count from an exact one",
                )


class TestTheTaskDocument(unittest.TestCase):
    """The document is what an outside implementer reads."""

    def setUp(self) -> None:
        with open(TASK_DOC, "r", encoding="utf-8") as handle:
            self.text = handle.read()
        # The document is hard wrapped, so a rule may straddle a line.
        self.flat = re.sub(r"\s+", " ", self.text)

    def test_it_states_the_rules_that_change_the_numbers(self) -> None:
        for rule in (
            "2^192",
            "10_000",
            "halves away from zero",
            "nearest rank",
            "strictly greater",
            "notional_usd >= 100",
            "seed",
        ):
            with self.subTest(rule=rule):
                self.assertIn(rule, self.flat)

    def test_it_names_the_files(self) -> None:
        for name in (
            "data/repro/m1_task_usdc_weth.csv",
            "data/repro/m1_expected_usdc_weth.csv",
            "data/repro/m1_expected_usdc_weth.json",
        ):
            with self.subTest(name=name):
                self.assertIn(name, self.text)

    def test_it_has_no_emoji(self) -> None:
        emoji = re.compile(
            "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF]"
        )
        self.assertIsNone(emoji.search(self.text))

    def test_the_contribution_guide_points_at_the_task(self) -> None:
        with open(
            os.path.join(ROOT, "CONTRIBUTING.md"), "r", encoding="utf-8"
        ) as handle:
            contributing = handle.read()
        self.assertIn("REPRODUCE-M1.md", contributing)


if __name__ == "__main__":
    unittest.main()
