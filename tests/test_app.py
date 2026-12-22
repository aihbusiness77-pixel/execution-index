"""Tests for the Check page.

The page makes no runtime request, so the reference values it shows are
baked into its JavaScript. That is only acceptable if they match the
published artifacts exactly. These tests check that, and they fail when the
page and the data drift apart.

They also check the structure of the page: well formed HTML, a label for
every control, an identifier for every reference, and a working fallback
for a reader with JavaScript disabled.
"""

from __future__ import annotations

import gzip
import html.parser
import json
import lzma
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
PAGE = os.path.join(APP, "index.html")
SCRIPT = os.path.join(APP, "app.js")

VOID_ELEMENTS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}


def read_json(relative: str) -> dict:
    with open(os.path.join(ROOT, relative), "r", encoding="utf-8") as handle:
        return json.load(handle)


def read_text(path: str) -> str:
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


class StructureParser(html.parser.HTMLParser):
    """A small structural checker for the page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.errors: list[str] = []
        self.ids: set[str] = set()
        self.duplicate_ids: list[str] = []
        self.labels_for: list[str] = []
        self.control_ids: list[str] = []
        self.references: list[tuple[str, str]] = []
        self.has_noscript = False
        self.lang: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {key: (value or "") for key, value in attrs}
        if tag not in VOID_ELEMENTS:
            self.stack.append(tag)
        if tag == "html":
            self.lang = attributes.get("lang")
        element_id = attributes.get("id")
        if element_id:
            if element_id in self.ids:
                self.duplicate_ids.append(element_id)
            self.ids.add(element_id)
        if tag == "label":
            target = attributes.get("for")
            if target:
                self.labels_for.append(target)
        if tag in ("input", "select", "textarea"):
            control_id = attributes.get("id")
            if control_id:
                self.control_ids.append(control_id)
            if tag == "input":
                input_type = attributes.get("type", "text")
                if input_type not in ("hidden", "submit", "button", "reset"):
                    if not control_id:
                        self.errors.append(f"an input of type {input_type} has no id")
        if tag == "noscript":
            self.has_noscript = True
        for attribute in ("aria-describedby", "aria-labelledby"):
            value = attributes.get(attribute)
            if value:
                for token in value.split():
                    self.references.append((token, attribute))
        if attributes.get("href", "").startswith("#"):
            self.references.append((attributes["href"][1:], "href"))

    def handle_endtag(self, tag: str) -> None:
        if tag in VOID_ELEMENTS:
            return
        if not self.stack:
            self.errors.append(f"</{tag}> without a matching opening tag")
            return
        if self.stack[-1] != tag:
            self.errors.append(
                f"</{tag}> closes <{self.stack[-1]}>; the tags are not nested"
            )
            if tag in self.stack:
                while self.stack and self.stack[-1] != tag:
                    self.stack.pop()
                self.stack.pop()
            return
        self.stack.pop()


class TestPageStructure(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = read_text(PAGE)
        cls.parser = StructureParser()
        cls.parser.feed(cls.source)
        cls.parser.close()

    def test_the_html_is_well_formed(self) -> None:
        self.assertEqual(self.parser.errors, [])
        self.assertEqual(self.parser.stack, [], "the page has unclosed elements")

    def test_the_page_declares_a_language(self) -> None:
        # A screen reader needs to know how to pronounce the page.
        self.assertTrue(self.parser.lang)

    def test_every_identifier_is_unique(self) -> None:
        self.assertEqual(self.parser.duplicate_ids, [])

    def test_every_control_has_a_label(self) -> None:
        for control_id in self.parser.control_ids:
            self.assertIn(control_id, self.parser.labels_for)

    def test_every_internal_reference_resolves(self) -> None:
        for token, source_attribute in self.parser.references:
            self.assertIn(
                token,
                self.parser.ids,
                f"{source_attribute} points at the unknown id {token}",
            )

    def test_the_page_works_without_javascript(self) -> None:
        self.assertTrue(self.parser.has_noscript)
        # The reference distribution must be in the static markup, not
        # produced by the script.
        self.assertIn("Reference distribution", self.source)
        self.assertIn("How it is measured", self.source)

    def test_the_referenced_files_exist(self) -> None:
        for match in re.findall(r'(?:src|href)="([^"]+\.(?:js|css))"', self.source):
            self.assertTrue(os.path.exists(os.path.join(APP, match)), match)

    def test_the_outgoing_links_resolve(self) -> None:
        for match in re.findall(r'href="(\.\./[^"]+)"', self.source):
            target = os.path.normpath(os.path.join(APP, match))
            self.assertTrue(os.path.exists(target), target)


class TestPublishedValues(unittest.TestCase):
    """The values shown by the page must be the published values."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.script = read_text(SCRIPT)
        cls.page = read_text(PAGE)
        cls.summary = read_json("data/derived/summary.json")
        cls.universe = read_json("data/pools.json")
        cls.prices = read_json("data/prices.json")

    def test_the_excess_percentiles_match_the_summary(self) -> None:
        excess = self.summary["M1"]["excess_beyond_disclosed_fee"]
        block = re.search(
            r"const PUBLISHED_EXCESS_BPS = Object\.freeze\(\{(.*?)\}\);", self.script, re.S
        )
        self.assertIsNotNone(block, "the published excess profile is missing from app.js")
        for key in ("median", "p90", "p99"):
            match = re.search(rf"{key}:\s*([0-9.]+)", block.group(1))
            self.assertIsNotNone(match, f"the {key} is missing from app.js")
            self.assertAlmostEqual(
                float(match.group(1)), float(excess[key]), places=9, msg=key
            )

    def test_the_threshold_shares_match_the_summary(self) -> None:
        shares = self.summary["M1"]["excess_threshold_shares_pct"]
        for key in ("worse_than_1bps", "worse_than_5bps", "worse_than_10bps"):
            self.assertIn(f"{shares[key]}%", self.page)

    def test_the_page_states_the_coverage_limit(self) -> None:
        # The reason the view exists is the low coverage of the trader's
        # own bound. If that sentence disappears, the page has lost its
        # reason to exist.
        self.assertIn("minimum output", self.page)
        coverage = self.summary["M3"]["coverage"]
        self.assertIn(f"{coverage['coverage_pct']}%", self.page)

    def test_the_page_is_in_sync_with_the_published_artifacts(self) -> None:
        # The page is static, so its numbers are written into it by
        # scripts/sync_app.py. If the page and the published artifacts
        # drift apart, this check fails.
        result = subprocess.run(
            [sys.executable, os.path.join(ROOT, "scripts", "sync_app.py"), "--check"],
            capture_output=True,
            text=True,
            cwd=ROOT,
        )
        self.assertEqual(
            result.returncode,
            0,
            "the Check page is out of sync with the published artifacts:\n"
            + result.stdout
            + result.stderr,
        )

    def test_the_distribution_bar_segments_match_the_shares(self) -> None:
        shares = self.summary["M1"]["excess_threshold_shares_pct"]
        at_or_better = 100.0 - shares["worse_than_1bps"]
        between_one_and_five = shares["worse_than_1bps"] - shares["worse_than_5bps"]
        between_five_and_ten = shares["worse_than_5bps"] - shares["worse_than_10bps"]
        expected = [
            at_or_better,
            between_one_and_five,
            between_five_and_ten,
            shares["worse_than_10bps"],
        ]
        found = [
            float(value)
            for value in re.findall(
                r'dist-segment-[a-d]" style="width: ([0-9.]+)%', self.page
            )
        ]
        self.assertEqual(len(found), 4)
        for want, got in zip(expected, found):
            self.assertAlmostEqual(want, got, places=2)

    def test_the_pools_match_the_frozen_universe(self) -> None:
        pools_by_address = {
            pool["address"].lower(): pool for pool in self.universe["pools"]
        }
        entries = re.findall(
            r'id:\s*"(0x[0-9a-f]{40})",\s*token0:\s*"([A-Z]+)",\s*token1:\s*"([A-Z]+)",'
            r'\s*protocol:\s*"([^"]+)",\s*feePpm:\s*(\d+),\s*reserveUsd:\s*([0-9.]+),',
            self.script,
        )
        self.assertTrue(entries, "no pool entries were found in app.js")
        for address, token0, token1, protocol, fee_ppm, reserve in entries:
            pool = pools_by_address.get(address.lower())
            self.assertIsNotNone(pool, f"{address} is not in data/pools.json")
            self.assertEqual(int(fee_ppm), int(pool["fee_ppm"]), address)
            self.assertAlmostEqual(
                float(reserve), float(pool["reserve_in_usd"]), places=6, msg=address
            )
            self.assertEqual(pool["symbol0"], token0, address)
            self.assertEqual(pool["symbol1"], token1, address)

    def test_the_token_prices_match_the_price_file(self) -> None:
        price_map = self.prices.get("prices", self.prices)
        for symbol, price in re.findall(r"([A-Z]+):\s*([0-9.]+),", self.script):
            if symbol not in price_map:
                continue
            self.assertAlmostEqual(
                float(price), float(price_map[symbol]), places=9, msg=symbol
            )

    def test_the_quoted_mids_match_the_published_window(self) -> None:
        # The archive holds the committed raw windows. The live directory is
        # ignored by git, so the test reads the durable form. Only the
        # windows the published snapshot covers are read: the archive keeps
        # growing, and the page quotes the published window.
        archive = os.path.join(ROOT, "data", "archive")
        if not os.path.isdir(archive):
            self.fail("data/archive is missing; the published window is required")
        with open(
            os.path.join(ROOT, "data", "derived", "summary.json"), encoding="utf-8"
        ) as handle:
            published = json.load(handle)
        wanted = set(published.get("dataset", {}).get("window_names") or [])
        windows = [
            os.path.join(archive, name)
            for name in sorted(os.listdir(archive))
            if (name.endswith(".ndjson.gz") or name.endswith(".ndjson.xz"))
            and (not wanted or name[: name.index(".ndjson")] in wanted)
        ]
        self.assertTrue(windows, "the archive holds no window")

        last_sqrt: dict[str, tuple[int, int]] = {}
        for path in windows:
            opener = lzma.open if path.endswith(".xz") else gzip.open
            with opener(path, "rt", encoding="utf-8") as handle:
                for line in handle:
                    if not line.strip():
                        continue
                    record = json.loads(line)
                    address = record["pool_address"].lower()
                    block = int(record["block_number"])
                    previous = last_sqrt.get(address)
                    if previous is None or block > previous[0]:
                        last_sqrt[address] = (block, int(record["sqrt_price_x96"]))

        pools_by_address = {
            pool["address"].lower(): pool for pool in self.universe["pools"]
        }
        for address in re.findall(r'id:\s*"(0x[0-9a-f]{40})"', self.script):
            entry = last_sqrt.get(address.lower())
            self.assertIsNotNone(entry, f"{address} has no observed Swap event")
            block, sqrt_price_x96 = entry
            match = re.search(
                rf'id:\s*"{address}",.*?quote1Per0:\s*([0-9.]+),\s*quoteBlock:\s*(\d+)',
                self.script,
                re.S,
            )
            self.assertIsNotNone(match, f"{address} has no quote in app.js")
            quote = float(match.group(1))
            quote_block = int(match.group(2))
            self.assertEqual(quote_block, block, address)

            pool = pools_by_address[address.lower()]
            decimals0 = int(pool["decimals0"])
            decimals1 = int(pool["decimals1"])
            raw = (sqrt_price_x96 / (2**96)) ** 2
            adjusted = raw * (10**decimals0) / (10**decimals1)
            self.assertAlmostEqual(
                quote, adjusted, delta=abs(adjusted) * 0.001, msg=address
            )


class TestModelTransparency(unittest.TestCase):
    """The page must state what it does and must not overstate it."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.page = read_text(PAGE)
        cls.script = read_text(SCRIPT)

    def test_the_page_states_the_model(self) -> None:
        self.assertIn("Estimate model", self.page)
        self.assertIn("fee tier", self.page.lower())
        self.assertIn("measured execution allowance", self.page.lower())

    def test_the_page_says_that_no_term_is_modelled(self) -> None:
        # The model is measured only. The page has to say so explicitly,
        # because the page is the one place where a modelled number next
        # to a measured one could contradict the project.
        self.assertIn("no modelled price impact term", self.page.lower())
        self.assertNotIn("constant-product", self.page.lower())
        self.assertNotIn("constant product", self.page.lower())
        self.assertNotIn("10000 * trade", self.page.lower())
        self.assertNotIn("10000 * amount", self.page.lower())
        self.assertNotIn("size-dependent impact curve", self.page.lower())

    def test_the_fee_scope_is_quoted_in_parts_per_million(self) -> None:
        # The pools whose fee moves with the tick are quoted in exact
        # parts per million, because a percentage rounded to three
        # decimals would print the same number for two different fees.
        self.assertIn("formatFeePpm", self.script)
        self.assertIn("in this window", self.script)

    def test_the_page_marks_the_numbers_as_estimates(self) -> None:
        self.assertIn("Estimate only", self.page)
        self.assertIn("estimate", self.page.lower())

    def test_the_page_publishes_the_reproduction_commands(self) -> None:
        self.assertIn("scripts/pipeline.py", self.page)
        self.assertIn("scripts/compute.py", self.page)

    def test_the_page_makes_no_network_request(self) -> None:
        self.assertNotIn("fetch(", self.script)
        self.assertNotIn("XMLHttpRequest", self.script)
        self.assertNotIn("http://", self.script)
        self.assertNotIn("https://", self.script)

if __name__ == "__main__":
    unittest.main()


class TestThePoolComparison(unittest.TestCase):
    """The comparison of every pool of a pair, at a size, on the page."""

    def test_the_page_has_the_comparison(self) -> None:
        page = read_text(PAGE)
        self.assertIn('id="pool-compare"', page)
        self.assertIn('id="pool-compare-body"', page)
        self.assertIn('id="pool-compare-note"', page)

    def test_every_row_is_measured_with_the_same_rule(self) -> None:
        # The comparison must not invent a second estimator: it uses the
        # same reference, the same fallback and the same sample minimum as
        # the single pool estimate.
        script = read_text(SCRIPT)
        self.assertIn("function renderPoolComparison", script)
        self.assertIn("referenceFor(pool, bucketName)", script)
        self.assertIn("MEASURED.minSamples", script)

    def test_the_comparison_shows_the_sample_count(self) -> None:
        # A cheap number from three swaps is not a measurement, so the
        # count is on every row and its scope is in the tooltip.
        script = read_text(SCRIPT)
        self.assertIn("samples.title = row.scope", script)
