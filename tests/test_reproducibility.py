"""Tests for the reproducibility contract.

`METHODOLOGY.md` section 4 promises that the output is byte identical for
identical input and that there are no timestamps inside the metric tables.
This test checks both against the archived raw window, which is the
committed evidence.

The archive is the database: the metrics are recomputed from it alone,
with no network access and no live raw directory, because that is what a
reader who clones the repository has.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest

from execution_index import dataset, metrics
from execution_index.pools import load_universe
from execution_index.snapshot import write_snapshot

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARCHIVE = os.path.join(ROOT, "data", "archive")


def fee_map() -> dict[str, int]:
    return {
        pool["address"]: int(pool.get("fee_ppm", 0))
        for pool in load_universe(os.path.join(ROOT, "data", "pools.json"))
    }


def compute_from_the_archive() -> dict:
    """The published result, recomputed from the committed archive."""
    swaps = metrics.load_raw(None, fee_map=fee_map(), archive_directory=ARCHIVE)
    result = metrics.compute(swaps)
    result["dataset"] = dataset.coverage(None, ARCHIVE)
    return result


class TestReproducibilityContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.records = list(dataset.iter_records(None, ARCHIVE))

    def test_the_archive_holds_the_published_window(self) -> None:
        if not self.records:
            self.fail("data/archive holds no raw window; the contract cannot be checked")
        self.assertGreater(len(self.records), 1000)

    def test_the_metrics_are_reproducible_from_the_archive(self) -> None:
        result = compute_from_the_archive()
        self.assertTrue(result["M1"]["swaps_above_floor"], "the archived window did not load")

        with open(os.path.join(ROOT, "data", "derived", "summary.json"), encoding="utf-8") as handle:
            published = json.load(handle)

        # The envelope carries a generation time; the metrics must not.
        published.pop("generated_at", None)
        result.pop("generated_at", None)
        result.pop("_rows", None)

        self.assertEqual(
            json.dumps(result, sort_keys=True),
            json.dumps(published, sort_keys=True),
            "the metrics computed from the archived window differ from the published ones",
        )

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
        result = compute_from_the_archive()

        first = tempfile.mkdtemp(prefix="execution-index-check-")
        second = tempfile.mkdtemp(prefix="execution-index-check-")
        try:
            for directory in (first, second):
                write_snapshot(result, directory, directory, "2026-12-14")
            with open(os.path.join(first, "2026-12-14.md"), encoding="utf-8") as handle:
                first_markdown = handle.read()
            with open(os.path.join(second, "2026-12-14.md"), encoding="utf-8") as handle:
                second_markdown = handle.read()
            self.assertEqual(first_markdown, second_markdown)
        finally:
            shutil.rmtree(first, ignore_errors=True)
            shutil.rmtree(second, ignore_errors=True)

    def test_the_published_snapshot_matches_the_recomputed_one(self) -> None:
        result = compute_from_the_archive()

        output = tempfile.mkdtemp(prefix="execution-index-check-")
        try:
            write_snapshot(result, output, output, "2026-12-14")
            with open(os.path.join(output, "2026-12-14.md"), encoding="utf-8") as handle:
                recomputed = handle.read()
            with open(os.path.join(ROOT, "snapshots", "2026-12-14.md"), encoding="utf-8") as handle:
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
