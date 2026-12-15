"""Tests for the publication labels.

A publication is addressed by a label: the date of the publication, and
the time when one day carries more than one publication. The label is the
name of the snapshot files, the tag of the release that carries the row
table, and the string the documents cite.

The rule it exists to enforce is immutability. A publication is a
measurement that somebody may have downloaded, quoted or diffed, so its
row table must never change under it, and a second publication on the
same day must be a second publication rather than an overwrite of the
first.

These tests check the label itself and the machinery that derives it.
"""

from __future__ import annotations

import datetime
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from execution_index.snapshot import (  # noqa: E402
    PUBLICATION_LABEL,
    next_publication_label,
    publication_key,
    publication_labels,
)

PUBLISHED = os.path.join(ROOT, "snapshots", "published")


class TestTheLabel(unittest.TestCase):
    def test_a_date_is_a_label(self) -> None:
        self.assertEqual(publication_key("2026-12-15"), ("2026-12-15", ""))

    def test_a_date_and_a_time_is_a_label(self) -> None:
        self.assertEqual(
            publication_key("2026-12-15T091500Z"), ("2026-12-15", "091500")
        )

    def test_something_that_is_not_a_label_is_refused(self) -> None:
        for label in ("", "2026-12-15T0915Z", "15-12-2026", "2026-12-15T091500"):
            with self.subTest(label=label):
                self.assertIsNone(PUBLICATION_LABEL.match(label))
                with self.assertRaises(ValueError):
                    publication_key(label)

    def test_the_publications_come_out_in_the_order_they_were_made(self) -> None:
        labels = [
            "2026-12-16",
            "2026-12-15T091500Z",
            "2026-12-14",
            "2026-12-15",
            "2026-12-15T120000Z",
        ]
        ordered = sorted(labels, key=publication_key)
        self.assertEqual(
            ordered,
            [
                "2026-12-14",
                "2026-12-15",
                "2026-12-15T091500Z",
                "2026-12-15T120000Z",
                "2026-12-16",
            ],
        )


class TestTheNextLabel(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.mkdtemp(prefix="execution-index-labels-")
        self.addCleanup(shutil.rmtree, self.directory, True)

    def write(self, label: str) -> None:
        with open(os.path.join(self.directory, f"{label}.json"), "w", encoding="utf-8") as handle:
            json.dump({"publication_label": label}, handle)

    def test_the_first_publication_of_a_day_carries_the_date(self) -> None:
        self.assertEqual(
            next_publication_label(self.directory, "2026-12-15"), "2026-12-15"
        )

    def test_the_second_publication_of_a_day_carries_the_time(self) -> None:
        self.write("2026-12-15")
        moment = datetime.datetime(2026, 12, 15, 9, 15, 0, tzinfo=datetime.timezone.utc)
        self.assertEqual(
            next_publication_label(self.directory, "2026-12-15", moment),
            "2026-12-15T091500Z",
        )

    def test_two_publications_in_the_same_second_do_not_collide(self) -> None:
        self.write("2026-12-15")
        self.write("2026-12-15T091500Z")
        moment = datetime.datetime(2026, 12, 15, 9, 15, 0, tzinfo=datetime.timezone.utc)
        self.assertEqual(
            next_publication_label(self.directory, "2026-12-15", moment),
            "2026-12-15T091501Z",
        )

    def test_a_day_that_has_a_publication_is_not_reused(self) -> None:
        self.write("2026-12-15")
        moment = datetime.datetime(2026, 12, 15, 23, 59, 59, tzinfo=datetime.timezone.utc)
        label = next_publication_label(self.directory, "2026-12-15", moment)
        self.assertNotEqual(label, "2026-12-15")
        self.assertEqual(publication_key(label)[0], "2026-12-15")


class TestThePublishedFamily(unittest.TestCase):
    def test_every_publication_carries_its_label(self) -> None:
        labels = publication_labels(PUBLISHED)
        self.assertTrue(labels, "there is no published snapshot")
        for label in labels:
            path = os.path.join(PUBLISHED, f"{label}.json")
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            if "publication_label" in payload:
                self.assertEqual(
                    payload["publication_label"],
                    label,
                    f"the snapshot {label} carries another label",
                )

    def test_the_published_summary_names_the_publication_it_belongs_to(self) -> None:
        summary_path = os.path.join(ROOT, "data", "derived", "summary.json")
        with open(summary_path, "r", encoding="utf-8") as handle:
            summary = json.load(handle)
        label = summary.get("publication_label")
        if label is None:
            self.skipTest("the published summary predates the labels")
        self.assertIn(label, publication_labels(PUBLISHED))
        self.assertTrue(
            os.path.exists(os.path.join(PUBLISHED, f"{label}.md")),
            "the published snapshot of the label is missing",
        )

    def test_every_publication_has_its_own_diff(self) -> None:
        labels = publication_labels(PUBLISHED)
        for label in labels[1:]:
            self.assertTrue(
                os.path.exists(os.path.join(PUBLISHED, f"{label}.diff.md")),
                f"the publication {label} has no diff against the one before it",
            )


if __name__ == "__main__":
    unittest.main()
