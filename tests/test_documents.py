"""Tests that the published documents quote the published numbers.

The README and the paper are the judge's entry point. A number in them
that does not match the published snapshot is a credibility problem that
no other test would catch, because the documents are prose.

The documents name the snapshot their numbers come from, and the check is
against that snapshot. The series keeps growing, so a daily snapshot does
not move the numbers the documents quote; publishing a new set of numbers
is a deliberate act.

Each value below is read from the snapshot and then looked for in the
documents. The check is on the formatted value, so a document that quotes
the right number in a different unit fails.
"""

from __future__ import annotations

import csv
import json
import lzma
import os
import re
import unittest
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

README = os.path.join(ROOT, "README.md")
PAPER = os.path.join(ROOT, "paper", "index.md")
DECK = os.path.join(ROOT, "DECK.md")

# The published row table is a release asset rather than a committed file.
# It is here when the release has been downloaded, and the checks that
# need it are skipped when it is not.
ROW_TABLE = os.path.join(ROOT, "data", "derived", "swaps.csv.xz")

# The documents name the snapshot their numbers come from. The name is the
# label of the publication: the date, and the time when the day carries
# more than one publication.
SNIPPET = re.compile(
    r"The numbers in this document are from the\s+"
    r"\[(\d{4}-\d{2}-\d{2}(?:T\d{6}Z)?) published snapshot\]"
)


def read_text(path: str) -> str:
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


# Every document a judge reads, and every table in one of them may not
# carry the same row twice. A repeated row is an editing accident: it
# happened in the paper's threats table, where three rows were inserted
# twice in one edit, and it reads as a paper that has nothing better to
# say than itself.
TABLE_DOCUMENTS = (
    "README.md",
    "paper/index.md",
    "DECK.md",
    "METHODOLOGY.md",
    "docs/limitations.md",
    "docs/planning/RANK-KIT.md",
)


def table_rows(text: str) -> list[tuple[int, str]]:
    """Every row of every markdown table, with the line it is on.

    The header and the separator under it are not rows.
    """
    rows: list[tuple[int, str]] = []
    block: list[tuple[int, str]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|") and len(stripped) > 1:
            block.append((number, stripped))
            continue
        if block:
            rows.extend(block[2:] if len(block) > 1 else block)
            block = []
    if block:
        rows.extend(block[2:] if len(block) > 1 else block)
    return rows


def read_json(relative: str) -> dict:
    with open(os.path.join(ROOT, relative), "r", encoding="utf-8") as handle:
        return json.load(handle)


def quoted_snapshot() -> dict:
    """The snapshot that the documents quote."""
    match = SNIPPET.search(read_text(README))
    if match is None:
        raise AssertionError("the README does not name the snapshot its numbers come from")
    return read_json(os.path.join("snapshots", "published", f"{match.group(1)}.json"))


class TestTheFeeTierClaims(unittest.TestCase):
    """The fee tiers the documents describe are the published ones.

    The paper explains the headline median by the fee of the dominant
    pool tier, and it gives the share of the headline swaps that tier
    carries. A share that is off by a tenth of a point makes the
    explanation weaker than it looks, and the number was written by
    hand once, so it is checked against the row table.
    """

    FLOOR_USD = 100.0

    @classmethod
    def setUpClass(cls) -> None:
        if not os.path.exists(ROW_TABLE):
            raise unittest.SkipTest("the published row table is not in this checkout")
        with lzma.open(ROW_TABLE, "rt", encoding="utf-8", newline="") as handle:
            cls.rows = list(csv.DictReader(handle))
        cls.headline = [
            row
            for row in cls.rows
            if float(row["notional_usd"] or 0.0) >= cls.FLOOR_USD
        ]

    def share_of(self, fee_ppm: int) -> float:
        """The share of the headline swaps in the given fee tier."""
        count = sum(1 for row in self.headline if int(row["fee_ppm"]) == fee_ppm)
        return count / len(self.headline) * 100.0

    def test_the_dominant_tier_share_is_quoted(self) -> None:
        share = self.share_of(500)
        self.assertAlmostEqual(share, 74.41, places=2)
        for name in ("README.md", "paper/index.md"):
            with self.subTest(document=name):
                self.assertIn("74.41", read_text(os.path.join(ROOT, *name.split("/"))))

    def test_the_next_tier_share_is_quoted(self) -> None:
        share = self.share_of(3000)
        self.assertAlmostEqual(share, 3.54, places=2)
        self.assertIn("3.54", read_text(PAPER))

    def test_the_number_of_fee_values_is_quoted(self) -> None:
        # The paper says how many distinct fee values appear among the
        # headline swaps, and how many the dynamic pools took across the
        # series. Both are counted here, not trusted.
        headline_values = {int(row["fee_ppm"]) for row in self.headline}
        self.assertEqual(len(headline_values), 178)
        moving = {}
        for row in self.rows:
            pool = row["pool_address"]
            moving.setdefault(pool, set()).add(int(row["fee_ppm"]))
        changed = {pool for pool, fees in moving.items() if len(fees) > 1}
        self.assertEqual(len(changed), 6)
        moving_values = set()
        for row in self.rows:
            if row["pool_address"] in changed:
                moving_values.add(int(row["fee_ppm"]))
        self.assertEqual(len(moving_values), 185)
        paper = read_text(PAPER)
        self.assertIn("178 distinct fee values", paper)
        self.assertIn("185 distinct values", paper)

    def test_the_fee_columns_agree_with_the_headline(self) -> None:
        # The fee column of the row table and the fee the collector read
        # on chain are the same number in two forms: parts per million
        # and basis points.
        for row in self.headline[:2000]:
            with self.subTest(block=row["block_number"]):
                self.assertAlmostEqual(
                    float(row["fee_bps"]), int(row["fee_ppm"]) / 100.0, places=4
                )


class TestTheTablesAreWellFormed(unittest.TestCase):
    """A table may not carry the same row twice."""

    def test_no_document_repeats_a_table_row(self) -> None:
        for name in TABLE_DOCUMENTS:
            with self.subTest(document=name):
                text = read_text(os.path.join(ROOT, *name.split("/")))
                seen: dict[str, int] = {}
                for number, row in table_rows(text):
                    if row in seen:
                        self.fail(
                            f"{name} repeats a table row: line {number} is the same "
                            f"as line {seen[row]}"
                        )
                    seen[row] = number


class TestPublishedDocuments(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.readme = read_text(README)
        cls.paper = read_text(PAPER)
        cls.summary = quoted_snapshot()
        cls.m1 = cls.summary["M1"]
        cls.m2 = cls.summary["M2"]["buckets"]
        cls.m3 = cls.summary["M3"]
        cls.m4 = cls.summary["M4"]
        cls.m5 = cls.summary["M5"]
        cls.coverage = cls.summary["coverage"]

    def assertQuoted(self, value: object, documents: tuple[str, ...] = ()) -> None:
        """The formatted value must appear in the documents.

        The published aggregates carry four decimal places, so the
        documents are checked at four decimal places too. A document that
        quotes the right number in a different unit fails.
        """
        if isinstance(value, float):
            text = f"{value:.4f}".rstrip("0").rstrip(".")
        else:
            text = str(value)
        if isinstance(value, int):
            text = f"{value:,}"
        for document in documents or (self.readme, self.paper):
            self.assertIn(text, document, f"{text} is not quoted in the document")

    def row_numbers(self, document: str, label: str) -> list[float]:
        """The numbers of a markdown table row, given its first cell.

        The label is matched literally and the numbers are read from the
        rest of the row, so a table cell that quotes a value with the
        wrong unit fails.
        """
        for line in document.splitlines():
            if line.startswith(f"| {label} |"):
                body = line.split("|", 2)[2]
                return [
                    float(value.replace(",", ""))
                    for value in re.findall(r"(?<![A-Za-z0-9])-?\d[\d,]*\.?\d*", body)
                ]
        self.fail(f"the row {label} is missing from the document")
        return []

    def test_the_coverage_numbers_are_quoted(self) -> None:
        self.assertQuoted(self.coverage["swaps_measured"])
        self.assertQuoted(self.coverage["swaps_in_headline"])
        self.assertQuoted(self.coverage["swaps_below_floor"])
        self.assertQuoted(self.coverage["pools"])
        self.assertQuoted(self.coverage["distinct_transactions"])
        for source in self.coverage["fee_provenance"].values():
            self.assertQuoted(source)

    def test_the_m1_percentiles_are_quoted(self) -> None:
        for view in ("gross", "excess_beyond_disclosed_fee"):
            for key in ("median", "p90", "p99", "max"):
                self.assertQuoted(self.m1[view][key])

    def test_the_m1_threshold_shares_are_quoted(self) -> None:
        for view in ("gross_threshold_shares_pct", "excess_threshold_shares_pct"):
            for value in self.m1[view].values():
                self.assertQuoted(value)

    def test_the_unfiltered_distribution_is_quoted(self) -> None:
        unfiltered = self.m1["unfiltered_excess_beyond_disclosed_fee"]
        for key in ("median", "p90", "max"):
            self.assertQuoted(unfiltered[key])

    def test_the_m2_buckets_are_quoted(self) -> None:
        for bucket in self.m2.values():
            self.assertQuoted(bucket["n"])
            self.assertQuoted(bucket["median_excess_bps"])
            self.assertQuoted(bucket["p90_excess_bps"])
            self.assertQuoted(bucket["max_excess_bps"])

    def test_the_m3_numbers_are_quoted(self) -> None:
        self.assertQuoted(self.m3["coverage"]["coverage_pct"])
        self.assertQuoted(self.m3["coverage"]["swaps_with_recovered_order"])
        self.assertQuoted(self.m3["swaps_with_no_recoverable_bound"])
        self.assertQuoted(self.m3["unprotected_share_pct"])
        self.assertQuoted(self.m3["bounded_swaps"])
        self.assertQuoted(self.m3["bounded_share_of_recovered_pct"])
        self.assertQuoted(self.m3["headroom_exhausted_pct"])
        self.assertQuoted(self.m3["excess_shortfall_of_exhausted_bps"]["median"])

    def test_the_m4_numbers_are_quoted(self) -> None:
        self.assertQuoted(self.m4["overall"]["p90"])
        self.assertQuoted(self.m4["overall"]["p99"])
        self.assertQuoted(self.m4["overall"]["max"])
        self.assertQuoted(self.m4["adverse_share_above_5bps_pct"])
        self.assertQuoted(self.m4["excess_impact"]["median"])

    def test_the_m5_numbers_are_quoted(self) -> None:
        self.assertQuoted(self.m5["distinct_destinations"])
        self.assertQuoted(self.m5["coverage"]["classified_pct"])
        self.assertQuoted(self.m5["coverage"]["unlabeled_pct"])
        self.assertQuoted(self.m5["coverage"]["unlabeled_addresses"])

    def test_the_fee_sensitivity_is_quoted(self) -> None:
        sensitivity = self.summary.get("fee_sensitivity", {})
        if not sensitivity.get("pools_with_a_moving_fee"):
            self.skipTest("no pool moved its fee in this window")
        self.assertQuoted(sensitivity["pools_with_a_moving_fee"])
        for key in ("lowest", "highest"):
            self.assertQuoted(sensitivity["median_shift_bps"][key])

    def test_the_block_range_is_quoted(self) -> None:
        for value in (self.coverage["first_block"], self.coverage["last_block"]):
            self.assertIn(str(value), self.readme)
            self.assertIn(str(value), self.paper)

    def test_the_m2_rows_match_the_published_buckets(self) -> None:
        labels = {
            "under_100": "under 100 USD",
            "100_1k": "100 to 1,000 USD",
            "1k_10k": "1,000 to 10,000 USD",
            "10k_100k": "10,000 to 100,000 USD",
        }
        for name, label in labels.items():
            values = self.m2[name]
            for document in (self.readme, self.paper):
                row = self.row_numbers(document, label)
                self.assertEqual(row[0], float(values["n"]), label)
                self.assertEqual(row[1], values["median_excess_bps"], label)
                self.assertEqual(row[2], values["p90_excess_bps"], label)
                self.assertEqual(row[3], values["p99_excess_bps"], label)
                self.assertEqual(row[4], values["max_excess_bps"], label)

    def test_the_m3_rows_match_the_published_headroom(self) -> None:
        exhausted = self.m3["excess_shortfall_of_exhausted_bps"]
        for document in (self.readme, self.paper):
            row = self.row_numbers(document, "Excess shortfall of the exhausted swaps")
            self.assertEqual(row[0], exhausted["median"])
            self.assertEqual(row[1], exhausted["p90"])
            self.assertEqual(row[2], exhausted["p99"])

            row = self.row_numbers(document, "Headroom above the trader's bound")
            self.assertEqual(row[0], self.m3["headroom_bps"]["median"])
            self.assertEqual(row[1], self.m3["headroom_bps"]["p90"])
            self.assertEqual(row[2], self.m3["headroom_bps"]["p99"])

    def test_the_m4_rows_match_the_published_ordering_effect(self) -> None:
        overall = self.m4["overall"]
        impact = self.m4["excess_impact"]
        for document in (self.readme, self.paper):
            row = self.row_numbers(document, "Ordering effect")
            self.assertEqual(row[0], overall["median"])
            self.assertEqual(row[1], overall["p90"])
            self.assertEqual(row[2], overall["p99"])
            self.assertEqual(row[3], overall["max"])

            row = self.row_numbers(document, "Excess impact, excluding ordering")
            self.assertEqual(row[0], impact["median"])

    def test_the_venue_table_matches_the_published_venues(self) -> None:
        for name, values in self.m5["venues"].items():
            pattern = re.compile(
                re.escape(name)
                + r" \| ([\d,]+) \| ([\d.]+) \| ([\d.]+) \| ([\d.]+) \| ([\d.]+) \|"
            )
            match = pattern.search(self.paper)
            self.assertIsNotNone(match, f"the venue {name} is missing from the paper")
            self.assertEqual(match.group(1), f"{values['n']:,}")
            for group, key in zip(
                (2, 3, 4, 5),
                (
                    "median_gross_bps",
                    "median_excess_bps",
                    "p90_excess_bps",
                    "p99_excess_bps",
                ),
            ):
                self.assertEqual(
                    float(match.group(group)),
                    float(values[key]),
                    f"{name} {key}",
                )

    def test_the_documents_point_at_the_pre_registration(self) -> None:
        # Both documents must lead to the pre-registered method, because
        # the claim that the method was fixed in advance is only credible
        # if the method is easy to reach.
        self.assertIn("METHODOLOGY.md", self.readme)
        self.assertIn("METHODOLOGY.md", self.paper)

    def test_the_citation_file_points_at_files_that_exist(self) -> None:
        # A citation file is a promise to a reader: follow the link, find
        # the artifact. Every path it names has to be in the repository,
        # or the promise is broken.
        citation = read_text(os.path.join(ROOT, "CITATION.cff"))
        urls = re.findall(r'url:\s*"([^"]+)"', citation)
        self.assertTrue(urls, "the citation file names no url")
        prefix = "https://github.com/aihbusiness77-pixel/execution-index/"
        for url in urls:
            with self.subTest(url=url):
                if not url.startswith(prefix):
                    continue
                path = url[len(prefix) :]
                if path.startswith("blob/main/"):
                    path = path[len("blob/main/") :]
                elif path.startswith("tree/main/"):
                    path = path[len("tree/main/") :]
                else:
                    continue
                target = os.path.join(ROOT, *path.split("/"))
                self.assertTrue(
                    os.path.exists(target),
                    f"the citation file points at {path}, which is not in the repository",
                )

    def test_the_citation_file_names_the_current_publication(self) -> None:
        citation = read_text(os.path.join(ROOT, "CITATION.cff"))
        label = quoted_snapshot().get("publication_label")
        if not label:
            self.skipTest("the quoted snapshot does not carry a label")
        self.assertIn(label, citation, "the citation file does not name the current publication")

    def test_the_documents_name_the_same_snapshot(self) -> None:
        # The README and the paper must quote the same snapshot, or the
        # two documents are describing two different measurements.
        readme_match = SNIPPET.search(self.readme)
        paper_match = SNIPPET.search(self.paper)
        self.assertIsNotNone(readme_match, "the README does not name its snapshot")
        self.assertIsNotNone(paper_match, "the paper does not name its snapshot")
        self.assertEqual(readme_match.group(1), paper_match.group(1))

    def test_the_published_derivation_matches_the_quoted_snapshot(self) -> None:
        # The artefacts under data/derived are the published derivation
        # that the figures are drawn from. They must be the derivation of
        # the snapshot the documents quote.
        derived = read_json("data/derived/summary.json")
        published = dict(self.summary)
        derived.pop("generated_at", None)
        published.pop("generated_at", None)
        self.assertEqual(
            json.dumps(derived, sort_keys=True),
            json.dumps(published, sort_keys=True),
            "data/derived does not match the snapshot the documents quote",
        )

    def test_the_documents_state_the_limitations(self) -> None:
        for document in (self.readme, self.paper):
            self.assertIn("limitation", document.lower())
            self.assertIn("archive state", document.lower())

    def test_no_document_contradicts_the_published_coverage(self) -> None:
        # A percentage that is the complement of a published one has to
        # be the complement of the published one. A stale complement is
        # the easiest way for a document to say something false while
        # every number in it looks plausible, and it happened once: the
        # README said 98.03 percent of the headline swaps had no
        # recoverable bound while the publication said 1.441 percent
        # had one.
        #
        # The check is on the two places where the coverage is stated as
        # a property of the current publication: the known limitations
        # of the README and the threats to validity of the paper. The
        # historical prose elsewhere quotes the shares the method had
        # before a correction, and those are correct as history.
        coverage = self.m3["coverage"]["coverage_pct"]
        complement = 100.0 - coverage
        sections = {
            "README.md": self.readme.split("## 14. Known limitations", 1)[1],
            "paper/index.md": self.paper.split("# 6. Threats to validity", 1)[1].split(
                "# 7.", 1
            )[0],
        }
        for name, section in sections.items():
            with self.subTest(document=name):
                percentages = [
                    float(match)
                    for match in re.findall(r"(\d{1,3}(?:\.\d+)?)\s*%", section)
                ]
                for value in percentages:
                    if 95 <= value <= 99.9:
                        self.assertAlmostEqual(
                            value,
                            complement,
                            delta=0.05,
                            msg=(
                                f"{name} states {value} percent without a recoverable "
                                f"bound, but the publication says {coverage} percent "
                                "have one"
                            ),
                        )

    def test_the_documents_make_no_hype_claims(self) -> None:
        # A measurement artifact that uses superlatives about itself is
        # not a measurement artifact.
        banned = re.compile(
            r"\b(revolutionary|game[- ]changer|world[- ]class|best[- ]in[- ]class|"
            r"seamless|unbeatable|guaranteed|insanely|absolutely incredible)\b",
            re.IGNORECASE,
        )
        for name, document in (("README", self.readme), ("paper", self.paper)):
            match = banned.search(document)
            self.assertIsNone(match, f"{name} uses the phrase {match.group(0) if match else ''}")

    def test_the_documents_are_in_english_and_have_no_emoji(self) -> None:
        emoji = re.compile(
            "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF]"
        )
        for name, document in (("README", self.readme), ("paper", self.paper)):
            self.assertIsNone(emoji.search(document), f"{name} contains an emoji")


class TestDeck(unittest.TestCase):
    """The deck is a judge facing artifact, so it gets the same checks."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.deck = read_text(DECK)
        cls.summary = quoted_snapshot()
        cls.m1 = cls.summary["M1"]
        cls.m2 = cls.summary["M2"]["buckets"]
        cls.m3 = cls.summary["M3"]
        cls.m5 = cls.summary["M5"]
        cls.coverage = cls.summary["coverage"]

    def slides(self) -> list[str]:
        parts = re.split(r"^## Slide \d+\.", self.deck, flags=re.MULTILINE)[1:]
        return parts

    def test_the_deck_has_seven_slides(self) -> None:
        # The seventh slide is the USDG benchmark. It was added on
        # December 16, 2026, because the judging criteria give extra
        # consideration to USDG integration and the measurement was done
        # by then.
        self.assertEqual(len(self.slides()), 7)
        self.assertIn("The same token, two pools", self.deck)

    def test_every_bullet_is_at_most_six_words(self) -> None:
        for number, slide in enumerate(self.slides(), start=1):
            for line in slide.splitlines():
                if line.startswith("- "):
                    words = line[2:].split()
                    self.assertLessEqual(
                        len(words),
                        6,
                        f"slide {number} has a bullet of {len(words)} words: {line}",
                    )

    def test_the_deck_numbers_match_the_published_summary(self) -> None:
        def quoted(value: object) -> None:
            if isinstance(value, float):
                text = f"{value:.4f}".rstrip("0").rstrip(".")
            elif isinstance(value, int):
                text = f"{value:,}"
            else:
                text = str(value)
            self.assertIn(text, self.deck, f"{text} is not in the deck")

        quoted(self.coverage["swaps_measured"])
        quoted(self.coverage["swaps_in_headline"])
        quoted(self.coverage["pools"])
        # The block numbers are quoted without separators in the deck.
        self.assertIn(str(self.coverage["first_block"]), self.deck)
        self.assertIn(str(self.coverage["last_block"]), self.deck)
        for key in ("median", "p90", "p99"):
            quoted(self.m1["excess_beyond_disclosed_fee"][key])
        quoted(self.m1["excess_beyond_disclosed_fee"]["max"])
        quoted(self.m1["excess_threshold_shares_pct"]["worse_than_1bps"])
        quoted(self.m3["coverage"]["coverage_pct"])
        quoted(self.m3["headroom_exhausted_pct"])
        quoted(self.m2["100_1k"]["median_excess_bps"])
        quoted(self.m2["1k_10k"]["median_excess_bps"])
        quoted(self.m5["coverage"]["classified_pct"])

    def test_the_deck_points_at_the_pre_registration(self) -> None:
        self.assertIn("pre-registration", self.deck)
        self.assertIn("3f2c4ec", self.deck)

    def test_the_deck_has_no_emoji_and_no_hype(self) -> None:
        emoji = re.compile(
            "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF]"
        )
        self.assertIsNone(emoji.search(self.deck))
        banned = re.compile(
            r"\b(revolutionary|game[- ]changer|world[- ]class|best[- ]in[- ]class|"
            r"seamless|unbeatable|guaranteed|insanely|absolutely incredible)\b",
            re.IGNORECASE,
        )
        match = banned.search(self.deck)
        self.assertIsNone(match, f"the deck uses the phrase {match.group(0) if match else ''}")


if __name__ == "__main__":
    unittest.main()
