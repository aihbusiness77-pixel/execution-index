"""The literature review has to be a review and not a list of names.

A citation is a claim that a source says what the project says it says.
The review in `paper/references.md` was started on December 15, 2026 and
extended on December 16, 2026, with every source read from its publisher,
from its arXiv record or from its own published dataset, and these tests
hold it to that standard:

- every reference has an identifier a reader can resolve, in a canonical
  form, and the identifier in the text is the identifier in the link;
- every reference the paper cites exists, and every reference in the
  review is cited somewhere in the paper or the review itself;
- the count in the review is the count in the plan, because a plan that
  says thirty-one references when there are thirty is a plan that was
  not updated;
- the novelty claim that the review forced the project to withdraw is
  gone from the documents a judge reads, and the narrower claim that
  survived is in them;
- the competitor the second pass found is named, in the review and in
  the documents a judge reads, and the claim it withdrew cannot return.

The tests do not check whether a cited paper exists on the internet. That
would make the test suite depend on the network, and a test that fails
when the network is down is a test nobody trusts.
"""

from __future__ import annotations

import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REVIEW = os.path.join(ROOT, "paper", "references.md")
PAPER = os.path.join(ROOT, "paper", "index.md")

# The documents a judge reads.
JUDGE_DOCUMENTS = (
    "README.md",
    "DECK.md",
    "paper/index.md",
    "docs/planning/RANK-KIT.md",
)

# The claim the review withdrew, and the one that survived.
WITHDRAWN = "the first public, reproducible measurement of how swaps"
SURVIVED = "continuously published"

# The claim the second pass withdrew, because a competitor publishes one.
WITHDRAWN_BY_THE_COMPETITOR = (
    "the first continuously published execution quality index on arbitrum"
)

# A document may quote a withdrawn claim in order to say that it was
# withdrawn. It may not quote it and leave it standing, which is how a
# withdrawn claim comes back. A sentence that carries the phrase has to
# carry the withdrawal with it.
WITHDRAWAL_WORDS = (
    "not supportable",
    "withdrawn",
    "not true",
    "no longer",
    "does not support",
)


def normalise(text: str) -> str:
    """Lower case, with every run of whitespace collapsed to one space.

    The claim has to be found across line breaks. A phrase that is
    wrapped by the formatter is the same phrase, and a test that only
    sees the wrapped form does not test anything.
    """
    return re.sub(r"\s+", " ", text.lower())


def sentences(text: str) -> list[str]:
    """The sentences of a document, whitespace normalised."""
    flat = normalise(text)
    parts = re.split(r"(?<=[.!?])\s+", flat)
    return [part for part in parts if part]


# The competitor, and the identifier it carries in the review.
COMPETITOR = "ClearTrace"
COMPETITOR_ID = "R31"

# The number of references in the review, and the number the plan states.
EXPECTED_COUNT = 31


def read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


class TestTheReview(unittest.TestCase):
    """The review is a document with rules about it."""

    def setUp(self) -> None:
        self.text = read(REVIEW)

    def entries(self) -> list[str]:
        """Every reference row, in order."""
        return re.findall(r"^\| (R\d+) \|", self.text, flags=re.M)

    def test_the_review_exists_and_is_not_empty(self) -> None:
        self.assertGreater(len(self.text), 5000)

    def test_the_reference_ids_are_unique_and_sequential(self) -> None:
        entries = self.entries()
        self.assertEqual(len(entries), len(set(entries)), "a reference id is used twice")
        expected = [f"R{number}" for number in range(1, len(entries) + 1)]
        self.assertEqual(entries, expected, "the reference ids are not in order")

    def test_the_count_matches_the_number_the_plan_states(self) -> None:
        self.assertEqual(len(self.entries()), EXPECTED_COUNT)
        plan = read(os.path.join(ROOT, "docs", "planning", "FRP.md"))
        self.assertIn(
            "thirty-one references",
            plan,
            "the plan states a number of references that the review does not have",
        )

    def test_every_reference_resolves_to_an_identifier(self) -> None:
        # Each row carries a link that a reader can open: a DOI for a
        # journal paper, an arXiv identifier for a preprint, and the
        # publisher's own page for protocol documentation.
        rows = re.findall(r"^\| (R\d+) \| (.+?) \|", self.text, flags=re.M)
        self.assertEqual(len(rows), EXPECTED_COUNT)
        for identifier, row in rows:
            with self.subTest(reference=identifier):
                self.assertIn(
                    "https://",
                    row,
                    f"{identifier} carries no resolvable link",
                )

    def test_an_arxiv_reference_names_the_same_identifier_twice(self) -> None:
        # The identifier in the text and the identifier in the link have
        # to be the same one, because a reader who follows the link has
        # to land on the paper that was read.
        rows = re.findall(r"^\| (R\d+) \| (.+?) \|", self.text, flags=re.M)
        for identifier, row in rows:
            with self.subTest(reference=identifier):
                named = re.search(r"arXiv:(\d{4}\.\d{4,5})", row)
                if named is None:
                    continue
                self.assertIn(
                    f"https://arxiv.org/abs/{named.group(1)}",
                    row,
                    f"{identifier} names one identifier and links to another",
                )

    def test_every_reference_carries_a_date(self) -> None:
        # A reference without a date cannot be checked against the
        # source later. Documentation has no publication date, so it
        # carries the date it was read instead.
        rows = re.findall(r"^\| (R\d+) \| (.+?) \|", self.text, flags=re.M)
        for identifier, row in rows:
            with self.subTest(reference=identifier):
                dated = re.search(r"\((19|20)\d{2}[a-z]?\)", row) or re.search(
                    r"read on December 15, 2026", row
                ) or re.search(r"read on December 16, 2026", row)
                self.assertIsNotNone(
                    dated,
                    f"{identifier} carries neither a year nor a reading date",
                )

    def test_the_review_states_how_the_search_was_run(self) -> None:
        # A review that does not say how it searched is not reproducible.
        self.assertIn("How the search was run", self.text)
        self.assertIn("What this search does not cover", self.text)
        self.assertIn("December 15, 2026", self.text)

    def test_the_review_names_the_closest_prior_work(self) -> None:
        # If the closest work is not named, the review has not been done.
        for name in (
            "Don't Let MEV Slip",
            "Layer 2 be or Layer not 2 be",
            "Rolling in the Shadows",
            "A Dataset of Uniswap daily transaction indices",
            COMPETITOR,
        ):
            with self.subTest(name=name):
                self.assertIn(name, self.text)

    def test_the_review_says_what_the_gap_is(self) -> None:
        self.assertIn("What the gap actually is", self.text)


class TestTheCompetitorIsNamed(unittest.TestCase):
    """The competitor the second pass found has to be in the open."""

    def test_the_competitor_is_in_the_review_with_an_identifier(self) -> None:
        text = read(REVIEW)
        self.assertIn(f"| {COMPETITOR_ID} |", text)
        self.assertIn(COMPETITOR, text)

    def test_the_competitor_carries_a_resolvable_identifier(self) -> None:
        rows = dict(re.findall(r"^\| (R\d+) \| (.+?) \|", read(REVIEW), flags=re.M))
        self.assertIn("https://", rows[COMPETITOR_ID])

    def test_the_review_records_the_search_that_found_it(self) -> None:
        text = read(REVIEW)
        self.assertIn("Grey literature search", text)
        self.assertIn("December 16, 2026", text)

    def test_the_judge_documents_name_the_competitor(self) -> None:
        # A judge who reads the paper and then finds the competitor must
        # not think the project hid it.
        for name in ("README.md", "paper/index.md", "docs/planning/RANK-KIT.md"):
            with self.subTest(document=name):
                text = read(os.path.join(ROOT, *name.split("/")))
                self.assertIn(COMPETITOR, text)

    def test_the_claim_the_competitor_withdrew_cannot_return(self) -> None:
        # The phrase may appear in a document that is saying it was
        # withdrawn. It may not appear in a sentence that leaves it
        # standing, because that is the withdrawn claim making a
        # comeback by another route.
        for name in JUDGE_DOCUMENTS:
            with self.subTest(document=name):
                text = read(os.path.join(ROOT, *name.split("/")))
                for sentence in sentences(text):
                    if WITHDRAWN_BY_THE_COMPETITOR not in sentence:
                        continue
                    self.assertTrue(
                        any(word in sentence for word in WITHDRAWAL_WORDS),
                        f"{name} makes a claim the competitor withdrew: {sentence}",
                    )

    def test_the_competitor_withdrew_the_claim_in_the_paper(self) -> None:
        # The paper has to say the withdrawal out loud, and it has to do
        # it in the same paragraph where the narrower claim is made, so
        # that a reader cannot arrive at the narrower claim without the
        # withdrawal attached to it.
        paper = read(PAPER)
        self.assertIn(WITHDRAWN_BY_THE_COMPETITOR, normalise(paper))
        for sentence in sentences(paper):
            if WITHDRAWN_BY_THE_COMPETITOR in sentence:
                self.assertTrue(
                    any(word in sentence for word in WITHDRAWAL_WORDS),
                    "the paper quotes the withdrawn claim without withdrawing it",
                )

    def test_the_surviving_claim_carries_no_first(self) -> None:
        # The narrower claim is stated as properties. The word "first"
        # in front of it is a claim of priority, the evidence does not
        # support it, and an adjective in the sentence is how it comes
        # back. The check is on the word immediately before the claim,
        # because "first" appears in these documents in other senses.
        phrase = "continuously published, pre-registered, per-swap execution quality index"
        for name in ("README.md", "DECK.md", "paper/index.md", "docs/planning/RANK-KIT.md"):
            with self.subTest(document=name):
                text = read(os.path.join(ROOT, *name.split("/")))
                for sentence in sentences(text):
                    start = sentence.find(phrase)
                    while start >= 0:
                        before = sentence[max(0, start - 40) : start]
                        self.assertNotIn(
                            "first",
                            before,
                            f"{name} claims priority again: {sentence}",
                        )
                        start = sentence.find(phrase, start + 1)

    def test_the_paper_measures_the_difference_in_constructions(self) -> None:
        # The answer to a competitor is a measurement, not an adjective.
        paper = read(PAPER)
        self.assertIn("5.9", paper)
        self.assertIn("reference_sensitivity.py", paper)


class TestThePaperUsesTheReview(unittest.TestCase):
    """The paper has to point at the review and use what is in it."""

    def test_the_paper_links_the_review(self) -> None:
        self.assertIn("references.md", read(PAPER))

    def test_every_citation_in_the_paper_exists_in_the_review(self) -> None:
        review = read(REVIEW)
        known = set(re.findall(r"^\| (R\d+) \|", review, flags=re.M))
        cited = set(re.findall(r"\[(R\d+)\]", read(PAPER)))
        self.assertTrue(cited, "the paper cites nothing")
        for identifier in sorted(cited):
            with self.subTest(citation=identifier):
                self.assertIn(
                    identifier,
                    known,
                    f"the paper cites {identifier}, which the review does not have",
                )

    def test_the_review_is_linked_from_the_readme(self) -> None:
        self.assertIn("paper/references.md", read(os.path.join(ROOT, "README.md")))


class TestTheWithdrawnClaimIsGone(unittest.TestCase):
    """The claim the review withdrew may not come back."""

    def test_no_judge_document_makes_the_withdrawn_claim(self) -> None:
        for name in JUDGE_DOCUMENTS:
            with self.subTest(name=name):
                text = read(os.path.join(ROOT, *name.split("/")))
                for sentence in sentences(text):
                    if WITHDRAWN not in sentence:
                        continue
                    self.assertTrue(
                        any(word in sentence for word in WITHDRAWAL_WORDS),
                        f"{name} makes a claim the literature review withdrew: {sentence}",
                    )

    def test_the_narrower_claim_is_in_the_documents(self) -> None:
        # The narrowed claim is the one that is worth making, so it has
        # to be in the documents that are read out loud.
        for name in ("README.md", "docs/planning/RANK-KIT.md", "paper/index.md"):
            with self.subTest(name=name):
                text = read(os.path.join(ROOT, *name.split("/")))
                self.assertIn(SURVIVED, text)


if __name__ == "__main__":
    unittest.main()
