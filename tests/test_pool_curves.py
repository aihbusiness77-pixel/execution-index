"""Tests for the measured size curves the Check page estimates from.

The page used to carry a constant product planning allowance. Measured
against the same swaps, that allowance overstated the cost of a 10,000 US
dollar swap in the deepest USDG pool by a factor of 1,841 against the
measured median gross shortfall of the very same swaps. A number like
that does not survive a judge who knows what a concentrated liquidity pool
does to a trade of that size. The audit of that figure is
`scripts/old_estimator_audit.py`.

The page now estimates from curves that are measured over the committed
archive with the method of the index. These tests check three things:
that the measurement reproduces the published headline, that the page
quotes the measurement and carries no modelled term beside it, and that
the page is explicit about which curve it used.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
SCRIPT = os.path.join(APP, "app.js")
PAGE = os.path.join(APP, "index.html")
CURVES = os.path.join(ROOT, "data", "derived", "pool_buckets.json")
BUILDER = os.path.join(ROOT, "scripts", "pool_buckets.py")

BUCKETS = ("100_1k", "1k_10k", "10k_100k", "over_100k")


def read_json(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def read_text(path: str) -> str:
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def page_measured() -> dict:
    """The measured curves the page carries, read back as JSON."""
    text = read_text(SCRIPT)
    match = re.search(
        r"const MEASURED = Object\.freeze\((\{.*?\n  \})\);", text, re.S
    )
    if match is None:
        raise AssertionError("the measured curves are missing from app.js")
    return json.loads(match.group(1))


class TestTheMeasurement(unittest.TestCase):
    """The curves are measured with the method of the index."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.curves = read_json(CURVES)
        cls.summary = read_json(os.path.join(ROOT, "data", "derived", "summary.json"))

    def test_the_market_buckets_are_the_published_m2_buckets(self) -> None:
        published = self.summary["M2"]["buckets"]
        for name in BUCKETS:
            self.assertIn(name, published, name)
            self.assertIn(name, self.curves["market"], name)
            measured = self.curves["market"][name]
            expected = published[name]
            self.assertEqual(measured["n"], expected["n"], name)
            self.assertAlmostEqual(
                measured["median_excess_bps"], expected["median_excess_bps"], places=4
            )
            self.assertAlmostEqual(
                measured["p90_excess_bps"], expected["p90_excess_bps"], places=4
            )
            self.assertAlmostEqual(
                measured["p99_excess_bps"], expected["p99_excess_bps"], places=4
            )
            self.assertAlmostEqual(
                measured["median_gross_bps"], expected["median_gross_bps"], places=4
            )

    def test_the_market_headline_is_the_published_m1_distribution(self) -> None:
        published = self.summary["M1"]["excess_beyond_disclosed_fee"]
        headline = self.curves["market_headline"]
        self.assertEqual(headline["n"], self.summary["M1"]["swaps_above_floor"])
        self.assertEqual(headline["n"], published["n"])
        for key in ("median", "p90", "p99"):
            self.assertAlmostEqual(
                headline[f"{key}_excess_bps"], published[key], places=4, msg=key
            )
        self.assertAlmostEqual(
            headline["median_gross_bps"],
            self.summary["M1"]["gross"]["median"],
            places=4,
        )

    def test_the_curves_are_pinned_to_the_published_windows(self) -> None:
        self.assertEqual(
            self.curves["publication_label"], self.summary["publication_label"]
        )
        self.assertEqual(
            self.curves["windows"], self.summary["dataset"]["window_names"]
        )

    def test_the_floor_is_the_published_floor(self) -> None:
        self.assertEqual(self.curves["floor_usd"], self.summary["M1"]["min_notional_usd"])
        self.assertEqual(self.curves["min_samples"], 30)

    def test_every_curve_carries_its_sample_count(self) -> None:
        for name, stats in self.curves["market"].items():
            self.assertGreater(stats["n"], 0, name)
        for address, entry in self.curves["pools"].items():
            self.assertGreater(entry["headline"]["n"], 0, address)
            for name, stats in entry["buckets"].items():
                self.assertGreater(stats["n"], 0, f"{address} {name}")

    def test_the_curves_reproduce_from_the_archive(self) -> None:
        # The file the page quotes has to be the file the archive produces,
        # so the test runs the script the way a reader would and compares.
        if not os.path.exists(CURVES):
            self.skipTest("the committed curves are not in this checkout")
        with tempfile.TemporaryDirectory(prefix="execution-index-curves-") as folder:
            rebuilt_path = os.path.join(folder, "pool_buckets.json")
            result = subprocess.run(
                [sys.executable, BUILDER, "--output", rebuilt_path],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr[-2000:])
            with open(rebuilt_path, "r", encoding="utf-8") as handle:
                rebuilt = json.load(handle)
        with open(CURVES, "r", encoding="utf-8") as handle:
            committed = json.load(handle)
        self.assertEqual(rebuilt, committed)


class TestThePage(unittest.TestCase):
    """The page quotes the measurement and says what it used."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.script = read_text(SCRIPT)
        cls.page = read_text(PAGE)
        cls.measured = page_measured()
        cls.curves = read_json(CURVES)

    def test_the_page_quotes_the_measured_curves(self) -> None:
        self.assertEqual(self.measured["minSamples"], self.curves["min_samples"])
        for name, stats in self.curves["market"].items():
            quoted = self.measured["market"][name]
            self.assertEqual(quoted["n"], stats["n"], name)
            for key in ("median", "p90", "p99"):
                self.assertAlmostEqual(
                    quoted[key], stats[f"{key}_excess_bps"], places=9, msg=f"{name} {key}"
                )
        headline = self.curves["market_headline"]
        quoted = self.measured["market"]["headline"]
        self.assertEqual(quoted["n"], headline["n"])
        for key in ("median", "p90", "p99"):
            self.assertAlmostEqual(
                quoted[key], headline[f"{key}_excess_bps"], places=9, msg=key
            )

    def test_the_page_quotes_every_pool_it_offers(self) -> None:
        offered = set(
            re.findall(r'id: "(0x[0-9a-f]{40})"', self.script)
        )
        quoted = set(self.measured["pools"])
        # Every pool with a measured curve is quoted, and every quoted pool
        # is a pool the page offers.
        self.assertTrue(quoted.issubset(offered))
        for address, entry in self.curves["pools"].items():
            if address.lower() not in {value.lower() for value in offered}:
                continue
            if not entry["buckets"]:
                continue
            self.assertIn(address.lower(), quoted, address)
            page_entry = self.measured["pools"][address.lower()]
            for name, stats in entry["buckets"].items():
                page_stats = page_entry["buckets"][name]
                self.assertEqual(page_stats["n"], stats["n"], f"{address} {name}")
                for key in ("median", "p90", "p99"):
                    self.assertAlmostEqual(
                        page_stats[key],
                        stats[f"{key}_excess_bps"],
                        places=9,
                        msg=f"{address} {name} {key}",
                    )

    def test_the_page_carries_no_modelled_impact_term(self) -> None:
        for text, name in ((self.script, "app.js"), (self.page, "index.html")):
            self.assertNotIn("constant-product", text.lower(), name)
            self.assertNotIn("constant product", text.lower(), name)
            self.assertNotIn("reserveUsd / 2", text, name)
        self.assertIn("no modelled price impact term", self.page.lower())

    def test_the_page_states_where_the_allowance_comes_from(self) -> None:
        self.assertIn("measured over the published archive", self.page)
        self.assertIn("market curve for the same size", self.page)
        self.assertIn("which curve it used", self.page)

    def test_the_page_uses_the_sample_threshold(self) -> None:
        self.assertIn("MEASURED.minSamples", self.script)
        self.assertIn("measured across the market, all sizes", self.script)

    def test_the_usdg_pools_carry_their_own_curves(self) -> None:
        usdg = [
            address
            for address in self.measured["pools"]
            if address
            in (
                "0x09328be718d89228a985471bb470988a34d0b162",
                "0xe41723a9fca1eac0f18728d4583510aa7377901b",
            )
        ]
        self.assertEqual(len(usdg), 2)
        for address in usdg:
            entry = self.measured["pools"][address]
            usable = [
                stats
                for stats in entry["buckets"].values()
                if stats["n"] >= self.measured["minSamples"]
            ]
            self.assertTrue(usable, f"{address} has no usable measured curve")

    def test_the_published_headline_is_the_fallback_curve(self) -> None:
        excess = read_json(os.path.join(ROOT, "data", "derived", "summary.json"))["M1"][
            "excess_beyond_disclosed_fee"
        ]
        quoted = self.measured["market"]["headline"]
        for key in ("median", "p90", "p99"):
            self.assertAlmostEqual(quoted[key], excess[key], places=9, msg=key)
        # The constant the page falls back on is the same published
        # headline, so the fallback cannot quote a different number.
        block = re.search(
            r"const PUBLISHED_EXCESS_BPS = Object\.freeze\(\{(.*?)\}\);", self.script, re.S
        )
        self.assertIsNotNone(block)
        for key in ("median", "p90", "p99"):
            match = re.search(rf"{key}:\s*([0-9.]+)", block.group(1))
            self.assertIsNotNone(match, key)
            self.assertAlmostEqual(
                float(match.group(1)), quoted[key], places=9, msg=key
            )


if __name__ == "__main__":
    unittest.main()
