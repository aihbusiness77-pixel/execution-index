"""Tests for the reproducibility contract.

`METHODOLOGY.md` section 4 promises that the output is byte identical for
identical input and that there are no timestamps inside the metric tables.
This test checks both against the archived raw windows, which are the
committed evidence.

The archive is the database: the metrics are recomputed from it alone,
with no network access and no live raw directory, because that is what a
reader who clones the repository has.

A published snapshot is pinned to the windows it was computed from. The
series keeps growing around it, so the check is against those windows and
not against the whole archive, which would be a different measurement.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import unittest

from execution_index import dataset, metrics
from execution_index.pools import load_universe
from execution_index.snapshot import write_snapshot

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARCHIVE = os.path.join(ROOT, "data", "archive")

# The documents name the snapshot their numbers come from. The name is the
# label of the publication: the date, and the time when the day carries
# more than one publication.
SNIPPET = re.compile(
    r"The numbers in this document are from the\s+"
    r"\[(\d{4}-\d{2}-\d{2}(?:T\d{6}Z)?) published snapshot\]"
)


def fee_map() -> dict[str, int]:
    return {
        pool["address"]: int(pool.get("fee_ppm", 0))
        for pool in load_universe(os.path.join(ROOT, "data", "pools.json"))
    }


def compute_from_the_archive(
    windows: list[str] | None = None, date: str | None = None
) -> dict:
    """The published result, recomputed from the committed archive."""
    swaps = metrics.load_raw(
        None, fee_map=fee_map(), archive_directory=ARCHIVE, windows=windows
    )
    result = metrics.compute(swaps)
    result["dataset"] = dataset.coverage(None, ARCHIVE, windows, date)
    return result


def published_label() -> str:
    """The label of the publication the documents quote.

    The label is the name of the snapshot files, the tag of the release and
    the string the documents cite. It is the date of the publication, and
    the time as well when the day carries more than one publication.
    """
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as handle:
        readme = handle.read()
    match = SNIPPET.search(readme)
    if match is None:
        raise AssertionError(
            "the README does not name the snapshot its numbers come from"
        )
    return match.group(1)


def published_snapshot() -> dict:
    """The snapshot that the documents quote."""
    path = os.path.join(ROOT, "snapshots", "published", f"{published_label()}.json")
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def published_calendar_date() -> str:
    """The calendar date of the publication, without the time.

    The label carries the time of a second publication on the same day.
    The storage projection is anchored on the calendar date, because a
    projection to the submission deadline is a projection from a day, not
    from a moment.
    """
    date = published_snapshot().get("dataset", {}).get("date")
    if not date:
        raise AssertionError("the published snapshot does not carry its date")
    return date


class TestReproducibilityContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.records = list(dataset.iter_records(None, ARCHIVE))
        cls.published = published_snapshot()

    def test_the_archive_holds_the_published_window(self) -> None:
        if not self.records:
            self.fail("data/archive holds no raw window; the contract cannot be checked")
        self.assertGreater(len(self.records), 1000)

    def test_the_published_snapshot_names_its_windows(self) -> None:
        names = self.published.get("dataset", {}).get("window_names")
        self.assertTrue(names, "the snapshot does not name the windows it covers")
        for name in names:
            self.assertTrue(
                any(
                    dataset.window_stem(path) == name
                    for path in dataset.window_paths(None, ARCHIVE)
                ),
                f"the window {name} is not in the archive",
            )

    def test_the_metrics_are_reproducible_from_the_archive(self) -> None:
        windows = self.published.get("dataset", {}).get("window_names")
        date = self.published.get("dataset", {}).get("date")
        result = compute_from_the_archive(windows, date)
        self.assertTrue(result["M1"]["swaps_above_floor"], "the archived window did not load")

        published = dict(self.published)

        # The envelope carries a generation time; the metrics must not.
        published.pop("generated_at", None)
        result.pop("generated_at", None)
        result.pop("_rows", None)
        # The row table is a release asset, and the published snapshot
        # carries its digest. The digest is checked against the file
        # itself below, not against a recomputation, because the table is
        # not committed to the repository.
        published.pop("rows", None)
        # The label is the name of the publication: the name of the files,
        # the tag of the release and the string the documents cite. It is
        # an envelope field, not a measurement.
        published.pop("publication_label", None)

        self.assertEqual(
            json.dumps(result, sort_keys=True),
            json.dumps(published, sort_keys=True),
            "the metrics computed from the archived window differ from the published ones",
        )

    def test_the_published_row_table_matches_its_digest(self) -> None:
        # The row table is not committed: it is attached to a release, so
        # that the repository does not grow by hundreds of megabytes with
        # every publication. The published snapshot carries its digest,
        # and a reader who downloads the file can check it.
        published = self.published.get("rows")
        if not published:
            self.skipTest("the publication carries no row table")
        path = os.path.join(ROOT, "data", "derived", published["file"])
        if not os.path.exists(path):
            self.skipTest("the row table is not in the working tree")
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
        self.assertEqual(
            digest.hexdigest(),
            published["sha256"],
            "the row table does not match the digest in the published snapshot",
        )
        self.assertEqual(os.path.getsize(path), published["bytes"])

    def test_the_metric_tables_carry_no_timestamp(self) -> None:
        with open(os.path.join(ROOT, "data", "derived", "summary.json"), encoding="utf-8") as handle:
            published = json.load(handle)
        for key, value in published.items():
            if key == "generated_at":
                continue
            self.assertNotIn(
                "generated_at",
                json.dumps(value),
                f"the {key} section carries a timestamp",
            )

    def test_the_snapshot_is_stable_across_runs(self) -> None:
        windows = self.published.get("dataset", {}).get("window_names")
        label = published_label()
        date = published_calendar_date()
        result = compute_from_the_archive(windows, date)

        first = tempfile.mkdtemp(prefix="execution-index-check-")
        second = tempfile.mkdtemp(prefix="execution-index-check-")
        try:
            for directory in (first, second):
                write_snapshot(result, directory, directory, label)
            with open(
                os.path.join(first, "published", f"{label}.md"), encoding="utf-8"
            ) as handle:
                first_markdown = handle.read()
            with open(
                os.path.join(second, "published", f"{label}.md"), encoding="utf-8"
            ) as handle:
                second_markdown = handle.read()
            self.assertEqual(first_markdown, second_markdown)
        finally:
            shutil.rmtree(first, ignore_errors=True)
            shutil.rmtree(second, ignore_errors=True)

    def test_the_published_snapshot_matches_the_recomputed_one(self) -> None:
        windows = self.published.get("dataset", {}).get("window_names")
        label = published_label()
        date = published_calendar_date()
        result = compute_from_the_archive(windows, date)

        output = tempfile.mkdtemp(prefix="execution-index-check-")
        try:
            write_snapshot(result, output, output, label)
            with open(
                os.path.join(output, "published", f"{label}.md"), encoding="utf-8"
            ) as handle:
                recomputed = handle.read()
            with open(
                os.path.join(ROOT, "snapshots", "published", f"{label}.md"),
                encoding="utf-8",
            ) as handle:
                published = handle.read()
            self.assertEqual(
                recomputed,
                published,
                "the published snapshot differs from the one recomputed from the archive",
            )
        finally:
            shutil.rmtree(output, ignore_errors=True)

    def test_the_dataset_coverage_is_reported(self) -> None:
        coverage = dataset.coverage(None, ARCHIVE)
        self.assertGreaterEqual(coverage["windows"], 1)
        self.assertIsNotNone(coverage["first_block"])
        self.assertIsNotNone(coverage["last_block"])
        self.assertEqual(
            coverage["gap_blocks"],
            0,
            "the published window has a gap in it",
        )


if __name__ == "__main__":
    unittest.main()
