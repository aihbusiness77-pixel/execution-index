"""The USDG benchmark has to be the same measurement as the headline.

The benchmark is written as its own script, because the published summary
carries the market as a whole and the question is about one pair. That
only works if the arithmetic is the arithmetic of the pipeline. These
tests check it three ways: the benchmark reproduces from the archive, the
measurement loop reproduces the published headline numbers when it is run
over every pool, and the documents quote the benchmark and not a
different number.
"""

from __future__ import annotations

import csv
import json
import lzma
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from execution_index import metrics  # noqa: E402
from execution_index.pools import load_universe  # noqa: E402

sys.path.insert(0, os.path.join(ROOT, "scripts"))

from usdg_benchmark import (  # noqa: E402
    FLOOR_USD,
    OUTPUT,
    USDG_TOKEN,
    measure,
    usdg_pools,
)

SUMMARY = os.path.join(ROOT, "data", "derived", "summary.json")
ROW_TABLE = os.path.join(ROOT, "data", "derived", "swaps.csv.xz")
SCRIPT = os.path.join(ROOT, "scripts", "usdg_benchmark.py")
README = os.path.join(ROOT, "README.md")
PAPER = os.path.join(ROOT, "paper", "index.md")


def read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


class TestTheUsdgBenchmark(unittest.TestCase):
    """The benchmark is a rule, a measurement and a committed file."""

    def test_the_pools_are_found_by_the_token(self) -> None:
        universe = load_universe(os.path.join(ROOT, "data", "pools.json"))
        pools = usdg_pools(universe)
        self.assertEqual(len(pools), 2)
        for pool in pools:
            with self.subTest(pool=pool["address"]):
                tokens = {
                    str(pool.get("token0", "")).lower(),
                    str(pool.get("token1", "")).lower(),
                }
                self.assertIn(USDG_TOKEN, tokens)
        # The rule finds the same pools as the names do, and the names are
        # not used to find them.
        names = {pool["name"] for pool in pools}
        self.assertEqual(
            names, {"USDG / USDC 0.001%", "USDG / ARB"}
        )

    def test_the_benchmark_reproduces_from_the_archive(self) -> None:
        if not os.path.exists(OUTPUT):
            self.skipTest("the committed benchmark is not in this checkout")
        with tempfile.TemporaryDirectory(prefix="execution-index-usdg-") as folder:
            rebuilt_path = os.path.join(folder, "usdg_benchmark.json")
            result = subprocess.run(
                [sys.executable, SCRIPT, "--output", rebuilt_path],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr[-2000:])
            with open(rebuilt_path, "r", encoding="utf-8") as handle:
                rebuilt = json.load(handle)
        with open(OUTPUT, "r", encoding="utf-8") as handle:
            committed = json.load(handle)
        self.assertEqual(rebuilt, committed)

    def test_the_benchmark_is_pinned_to_the_published_windows(self) -> None:
        if not os.path.exists(OUTPUT):
            self.skipTest("the committed benchmark is not in this checkout")
        with open(OUTPUT, "r", encoding="utf-8") as handle:
            committed = json.load(handle)
        with open(SUMMARY, "r", encoding="utf-8") as handle:
            summary = json.load(handle)
        self.assertEqual(
            committed["publication_label"], summary["publication_label"]
        )
        self.assertEqual(
            committed["windows"], summary["dataset"]["window_names"]
        )


class TestTheMeasurementIsTheSame(unittest.TestCase):
    """The script's own loop has to agree with the published pipeline."""

    def test_the_loop_reproduces_the_published_headline(self) -> None:
        # The benchmark measures one pair. The same loop, run over every
        # pool, has to reproduce the headline numbers the pipeline
        # published, or the pair is measured by a different rule.
        with open(SUMMARY, "r", encoding="utf-8") as handle:
            summary = json.load(handle)
        universe = load_universe(os.path.join(ROOT, "data", "pools.json"))
        fee_map = {pool["address"]: int(pool.get("fee_ppm", 0)) for pool in universe}
        windows = summary["dataset"]["window_names"]
        rows = measure(
            metrics.load_raw(
                None,
                fee_map=fee_map,
                archive_directory=os.path.join(ROOT, "data", "archive"),
                windows=windows,
            )
        )
        headline = [
            row
            for row in rows
            if row["notional_usd"] is not None and row["notional_usd"] >= FLOOR_USD
        ]
        self.assertEqual(len(headline), summary["M1"]["swaps_above_floor"])
        gross = [float(row["shortfall_bps"]) for row in headline]
        excess = [float(row["excess_bps"]) for row in headline]
        self.assertAlmostEqual(
            metrics.percentile(gross, 0.50),
            summary["M1"]["gross"]["median"],
            places=4,
        )
        self.assertAlmostEqual(
            metrics.percentile(excess, 0.50),
            summary["M1"]["excess_beyond_disclosed_fee"]["median"],
            places=4,
        )
        self.assertAlmostEqual(
            metrics.percentile(excess, 0.90),
            summary["M1"]["excess_beyond_disclosed_fee"]["p90"],
            places=4,
        )

    def test_the_benchmark_agrees_with_the_published_rows(self) -> None:
        # The published row table is the pipeline's own output. The
        # benchmark's numbers for the USDG pools have to agree with it.
        if not os.path.exists(ROW_TABLE):
            self.skipTest("the published row table is not in this checkout")
        if not os.path.exists(OUTPUT):
            self.skipTest("the committed benchmark is not in this checkout")
        with lzma.open(ROW_TABLE, "rt", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        with open(OUTPUT, "r", encoding="utf-8") as handle:
            benchmark = json.load(handle)
        addresses = {entry["address"] for entry in benchmark["pools"]}
        usdg = [
            row
            for row in rows
            if row["pool_address"].lower() in addresses
            and float(row["notional_usd"] or 0) >= FLOOR_USD
        ]
        self.assertEqual(len(usdg), benchmark["combined"]["headline"]["n"])
        excess = sorted(float(row["excess_bps"]) for row in usdg)
        gross = sorted(float(row["shortfall_bps"]) for row in usdg)
        self.assertAlmostEqual(
            metrics.percentile(excess, 0.50),
            benchmark["combined"]["headline"]["median_excess_bps"],
            places=4,
        )
        self.assertAlmostEqual(
            metrics.percentile(gross, 0.50),
            benchmark["combined"]["headline"]["median_gross_bps"],
            places=4,
        )


class TestTheDocumentsQuoteTheBenchmark(unittest.TestCase):
    """The numbers in the documents are the benchmark's numbers."""

    @classmethod
    def setUpClass(cls) -> None:
        if not os.path.exists(OUTPUT):
            raise unittest.SkipTest("the committed benchmark is not in this checkout")
        with open(OUTPUT, "r", encoding="utf-8") as handle:
            cls.benchmark = json.load(handle)

    def test_the_paper_quotes_the_usdg_numbers(self) -> None:
        paper = read(PAPER)
        combined = self.benchmark["combined"]["headline"]
        self.assertIn("USDG", paper)
        self.assertIn(f"{combined['n']:,}", paper)
        self.assertIn(f"{combined['median_excess_bps']:.4f}", paper)

    def test_the_readme_quotes_the_usdg_numbers(self) -> None:
        readme = read(README)
        combined = self.benchmark["combined"]["headline"]
        self.assertIn("USDG", readme)
        self.assertIn(f"{combined['n']:,}", readme)
        self.assertIn(f"{combined['median_excess_bps']:.4f}", readme)

    def test_the_cheapest_pool_is_a_usdg_pool(self) -> None:
        # The claim the documents make about the fee tier: the cheapest
        # pool in the universe is the USDG one.
        universe = load_universe(os.path.join(ROOT, "data", "pools.json"))
        cheapest = min(int(pool.get("fee_ppm", 0)) for pool in universe)
        addresses = {entry["address"] for entry in self.benchmark["pools"]}
        usdg_fees = [
            int(pool.get("fee_ppm", 0))
            for pool in universe
            if pool["address"].lower() in addresses
        ]
        self.assertEqual(min(usdg_fees), cheapest)

    def test_the_fee_statistics_are_taken_over_the_swaps(self) -> None:
        # The fee statistics describe what the pool charged, so they are
        # computed over the swaps and not over the distinct fee values.
        if not os.path.exists(ROW_TABLE):
            self.skipTest("the published row table is not in this checkout")
        with lzma.open(ROW_TABLE, "rt", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        for entry in self.benchmark["pools"]:
            address = entry["address"].lower()
            fees = sorted(
                int(row["fee_ppm"])
                for row in rows
                if row["pool_address"].lower() == address
                and float(row["notional_usd"] or 0) >= FLOOR_USD
            )
            with self.subTest(pool=entry["name"]):
                self.assertEqual(len(fees), entry["headline"]["n"])
                reported = entry["headline"]["fee_ppm"]
                self.assertEqual(reported["min"], fees[0])
                self.assertEqual(reported["max"], fees[-1])
                self.assertEqual(
                    reported["median"],
                    metrics.percentile(fees, 0.50),
                    "the median fee has to be the median over the swaps",
                )
                self.assertEqual(reported["distinct_values"], len(set(fees)))

    def test_the_page_quotes_the_benchmark(self) -> None:
        page = read(os.path.join(ROOT, "app", "index.html"))
        self.assertIn("USDG", page)
        for entry in self.benchmark["pools"]:
            with self.subTest(pool=entry["name"]):
                stats = entry["headline"]
                self.assertIn(f"{stats['n']:,}", page)
                self.assertIn(f"{stats['median_excess_bps']:.4f} bps", page)
                self.assertIn(f"{stats['p99_excess_bps']:.4f} bps", page)

    def test_the_page_quotes_the_fee_the_pool_charged(self) -> None:
        # Both pools move their fee, so a single tier would misstate them.
        # The page has to carry the range the pools actually charged.
        page = read(os.path.join(ROOT, "app", "index.html"))
        for entry in self.benchmark["pools"]:
            fees = entry["headline"]["fee_ppm"]
            with self.subTest(pool=entry["name"]):
                if fees["min"] == fees["max"]:
                    expected = f"{fees['min']:,} ppm"
                else:
                    expected = f"{fees['min']:,} to {fees['max']:,} ppm"
                self.assertIn(expected, page)
        self.assertIn("charged in the window", page)

    def test_the_deck_quotes_the_usdg_numbers(self) -> None:
        # The deck has a slide for USDG. It carries the measured numbers,
        # so it cannot drift away from the benchmark.
        deck = read(os.path.join(ROOT, "DECK.md"))
        for entry in self.benchmark["pools"]:
            stats = entry["headline"]
            with self.subTest(pool=entry["name"]):
                self.assertIn(f"{stats['median_excess_bps']:.4f}", deck)
        combined = self.benchmark["combined"]["headline"]
        self.assertIn(f"{combined['n']:,}", deck)


if __name__ == "__main__":
    unittest.main()
