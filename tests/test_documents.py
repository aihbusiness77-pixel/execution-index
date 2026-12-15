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

import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

README = os.path.join(ROOT, "README.md")
PAPER = os.path.join(ROOT, "paper", "index.md")
DECK = os.path.join(ROOT, "DECK.md")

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


def read_json(relative: str) -> dict:
    with open(os.path.join(ROOT, relative), "r", encoding="utf-8") as handle:
        return json.load(handle)


def quoted_snapshot() -> dict:
    """The snapshot that the documents quote."""
    match = SNIPPET.search(read_text(README))
    if match is None:
        raise AssertionError("the README does not name the snapshot its numbers come from")
    return read_json(os.path.join("snapshots", "published", f"{match.group(1)}.json"))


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

    def test_the_deck_has_six_slides(self) -> None:
        self.assertEqual(len(self.slides()), 6)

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
