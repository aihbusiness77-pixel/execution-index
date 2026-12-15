"""The numbers in the documents are the published numbers.

A measurement that is quoted in prose is a measurement that can go stale.
The published snapshot is the source of truth, and the documents that a
judge reads are checked against it: the current numbers have to be there,
and the numbers of the previous publication must not be.

The test is deliberately strict about the documents and deliberately
silent about the history. The snapshots, the diffs and the findings log
hold the numbers of every publication, including the old ones, and that is
what they are for.
"""

from __future__ import annotations

import json
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from execution_index.snapshot import publication_labels  # noqa: E402

# The documents a judge reads, and what they have to carry.
JUDGE_DOCUMENTS = (
    "README.md",
    "paper/index.md",
    "DECK.md",
)

# The numbers every judge facing document has to quote. The key is what
# the number is, the value is where it comes from in the summary.
CURRENT = {
    "swaps measured": lambda s: s["coverage"]["swaps_measured"],
    "headline swaps": lambda s: s["coverage"]["swaps_in_headline"],
    "pools": lambda s: s["coverage"]["pools"],
    "median gross shortfall": lambda s: s["M1"]["gross"]["median"],
    "median excess shortfall": lambda s: s["M1"]["excess_beyond_disclosed_fee"]["median"],
    "p90 excess shortfall": lambda s: s["M1"]["excess_beyond_disclosed_fee"]["p90"],
    "p99 excess shortfall": lambda s: s["M1"]["excess_beyond_disclosed_fee"]["p99"],
    "share worse than one basis point": lambda s: s["M1"][
        "excess_threshold_shares_pct"
    ]["worse_than_1bps"],
    "coverage of the trader's bound": lambda s: s["M3"]["coverage"]["coverage_pct"],
    "blocks covered": lambda s: s["dataset"]["covered_blocks"],
}


def load_json(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def variants(value, rounded: bool = False) -> list[str]:
    """The ways a number is written in prose.

    Prose rounds: a document may say 5.34 where the snapshot says 5.3427.
    The rounded forms are only used for the current numbers, because a
    rounded old number and a rounded new number can be the same string.
    """
    if isinstance(value, int):
        return [f"{value:,}", str(value)]
    text = str(value)
    out = [text]
    if "." in text:
        out.append(text.rstrip("0").rstrip("."))
    if rounded:
        number = float(text)
        for places in (1, 2):
            candidate = f"{number:.{places}f}"
            if candidate not in out:
                out.append(candidate)
            stripped = candidate.rstrip("0").rstrip(".")
            if stripped and stripped not in out:
                out.append(stripped)
    return out


class TestTheDocumentsQuoteThePublication(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.summary = load_json(os.path.join(ROOT, "data", "derived", "summary.json"))
        cls.documents = {}
        for name in JUDGE_DOCUMENTS:
            with open(os.path.join(ROOT, name), "r", encoding="utf-8") as handle:
                cls.documents[name] = handle.read()
        # The documents that quote the headline numbers.
        cls.quoting = ("README.md", "paper/index.md", "DECK.md")

    def test_every_document_quotes_the_current_numbers(self) -> None:
        for name in self.quoting:
            text = self.documents[name]
            for label, getter in CURRENT.items():
                value = getter(self.summary)
                with self.subTest(document=name, number=label):
                    self.assertTrue(
                        any(
                            candidate in text
                            for candidate in variants(value, rounded=True)
                        ),
                        f"{name} does not quote the {label} ({value})",
                    )

    def test_the_documents_do_not_quote_the_previous_publication(self) -> None:
        previous = self.previous_publication()
        if previous is None:
            self.skipTest("there is no previous publication to compare with")
        stale = {
            "the previous median gross shortfall": previous["M1"]["gross"]["median"],
            "the previous median excess shortfall": previous["M1"][
                "excess_beyond_disclosed_fee"
            ]["median"],
            "the previous coverage of the trader's bound": previous["M3"]["coverage"][
                "coverage_pct"
            ],
            "the previous swaps measured": previous["coverage"]["swaps_measured"],
        }
        current = {label: getter(self.summary) for label, getter in CURRENT.items()}
        current_text = " ".join(str(item) for item in current.values())
        for name in self.quoting:
            text = self.documents[name]
            for label, value in stale.items():
                candidates = [
                    candidate
                    for candidate in variants(value, rounded=True)
                    if candidate not in variants(current.get(label, value), rounded=True)
                    and candidate not in current_text
                ]
                with self.subTest(document=name, number=label):
                    self.assertFalse(
                        any(candidate in text for candidate in candidates),
                        f"{name} still quotes {label} ({value})",
                    )

    def previous_publication(self) -> dict | None:
        """The publication before the current one."""
        directory = os.path.join(ROOT, "snapshots", "published")
        labels = publication_labels(directory)
        if len(labels) < 2:
            return None
        return load_json(os.path.join(directory, f"{labels[-2]}.json"))

    def test_the_check_page_is_in_sync(self) -> None:
        # The page is written by a script, so it is checked by that script.
        import subprocess
        import sys

        result = subprocess.run(
            [sys.executable, os.path.join(ROOT, "scripts", "sync_app.py"), "--check"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        self.assertEqual(
            result.returncode,
            0,
            "the Check page is out of sync:\n" + result.stdout.decode("utf-8", "replace"),
        )

    def test_the_demo_script_quotes_the_published_numbers(self) -> None:
        readme = self.documents["README.md"]
        demo = readme.split("## 12. Demo script", 1)[1].split("## 13.", 1)[0]
        for label in ("median gross shortfall", "median excess shortfall"):
            value = CURRENT[label](self.summary)
            with self.subTest(number=label):
                self.assertTrue(
                    any(
                        candidate in demo
                        for candidate in variants(value, rounded=True)
                    ),
                    f"the demo script does not quote the {label} ({value})",
                )

    def test_the_conclusion_of_the_paper_quotes_the_published_numbers(self) -> None:
        paper = self.documents["paper/index.md"]
        conclusion = paper.split("# 8. Conclusion", 1)[1].split("# Appendix", 1)[0]
        for label in ("median gross shortfall", "median excess shortfall"):
            value = CURRENT[label](self.summary)
            with self.subTest(number=label):
                self.assertTrue(
                    any(
                        candidate in conclusion
                        for candidate in variants(value, rounded=True)
                    ),
                    f"the conclusion does not quote the {label} ({value})",
                )


if __name__ == "__main__":
    unittest.main()
