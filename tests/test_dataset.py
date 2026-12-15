"""Tests for the dataset layer.

The dataset is the live directory plus the archive, and the archive is the
durable form: the repository is the database. These tests check that the
two are read as one dataset, that a window that exists in both is not
counted twice, and that a hole in the series is reported rather than
hidden.
"""

from __future__ import annotations

import gzip
import json
import lzma
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from execution_index import dataset, metrics

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARCHIVE = os.path.join(ROOT, "data", "archive")


def write_window(path: str, records: list[dict], metadata: dict | None = None) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, sort_keys=True) + "\n")
    if metadata is not None:
        with open(path[: -len(".ndjson")] + ".json", "w", encoding="utf-8") as handle:
            json.dump(metadata, handle)


def record(block: int, log_index: int = 0) -> dict:
    return {
        "block_number": block,
        "log_index": log_index,
        "tx_hash": f"0x{block:064x}",
        "pool_address": "0xpool",
        "token0": "0x0",
        "token1": "0x1",
        "decimals0": 18,
        "decimals1": 18,
        "amount0": -1,
        "amount1": 2,
        "sqrt_price_x96": 1,
        "liquidity": 1,
        "tick": 0,
        "fee_ppm": 500,
        "fee_source": "on_chain",
        "variable_fee": False,
        "pool_protocol": "uniswap_v3",
        "tx_to": "0xrouter",
        "tx_selector": "0xdeadbeef",
        "tx_input": None,
        "venue_class": "unlabeled_router",
        "venue_address": "0xrouter",
        "amount_out_min_raw": None,
        "amount_out_exact_raw": None,
        "min_output_source": None,
        "order_type": None,
        "limit_validated": None,
        "price_token_in_usd": 1.0,
    }


class TestDataset(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.mkdtemp(prefix="execution-index-dataset-")
        self.addCleanup(shutil.rmtree, self.directory, True)
        self.raw = os.path.join(self.directory, "raw")
        self.archive = os.path.join(self.directory, "archive")

    def test_a_gap_in_the_series_is_reported(self) -> None:
        write_window(
            os.path.join(self.raw, "swaps_20260101T000000Z.ndjson"),
            [record(100), record(200)],
            {"from_block": 100, "to_block": 200, "records": 2},
        )
        write_window(
            os.path.join(self.raw, "swaps_20260101T010000Z.ndjson"),
            [record(500), record(600)],
            {"from_block": 500, "to_block": 600, "records": 2},
        )
        coverage = dataset.coverage(self.raw, self.archive)
        self.assertEqual(coverage["windows"], 2)
        self.assertEqual(coverage["gap_blocks"], 299)
        self.assertEqual(len(coverage["gaps"]), 1)
        self.assertEqual(coverage["gaps"][0]["from_block"], 201)
        self.assertEqual(coverage["gaps"][0]["to_block"], 499)

    def test_overlapping_windows_have_no_gap(self) -> None:
        write_window(
            os.path.join(self.raw, "swaps_20260101T000000Z.ndjson"),
            [record(100), record(200)],
            {"from_block": 100, "to_block": 200, "records": 2},
        )
        write_window(
            os.path.join(self.raw, "swaps_20260101T010000Z.ndjson"),
            [record(150), record(250)],
            {"from_block": 150, "to_block": 250, "records": 2},
        )
        coverage = dataset.coverage(self.raw, self.archive)
        self.assertEqual(coverage["gap_blocks"], 0)
        self.assertEqual(coverage["covered_blocks"], 151)

    def test_a_window_in_both_places_is_one_window(self) -> None:
        window = os.path.join(self.raw, "swaps_20260101T000000Z.ndjson")
        write_window(window, [record(100)], {"from_block": 100, "to_block": 100, "records": 1})
        os.makedirs(self.archive, exist_ok=True)
        with open(window, "rb") as source:
            with gzip.open(
                os.path.join(self.archive, "swaps_20260101T000000Z.ndjson.gz"), "wb"
            ) as sink:
                shutil.copyfileobj(source, sink)

        coverage = dataset.coverage(self.raw, self.archive)
        self.assertEqual(coverage["windows"], 1)

        swaps = list(metrics.load_raw(self.raw, archive_directory=self.archive))
        self.assertEqual(len(swaps), 1)

    def test_the_archived_dataset_loads_without_the_live_directory(self) -> None:
        window = os.path.join(self.raw, "swaps_20260101T000000Z.ndjson")
        write_window(window, [record(100)], {"from_block": 100, "to_block": 100, "records": 1})
        os.makedirs(self.archive, exist_ok=True)
        with open(window, "rb") as source:
            with gzip.open(
                os.path.join(self.archive, "swaps_20260101T000000Z.ndjson.gz"), "wb"
            ) as sink:
                shutil.copyfileobj(source, sink)

        from_archive = list(metrics.load_raw(None, archive_directory=self.archive))
        from_live = list(metrics.load_raw(self.raw, archive_directory=None))
        self.assertEqual(len(from_archive), 1)
        self.assertEqual(len(from_live), 1)
        self.assertEqual(from_archive[0].tx_hash, from_live[0].tx_hash)

    def test_the_committed_archive_is_readable(self) -> None:
        records = list(dataset.iter_records(None, ARCHIVE))
        self.assertGreater(len(records), 1000)
        coverage = dataset.coverage(None, ARCHIVE)
        self.assertGreaterEqual(coverage["windows"], 1)
        self.assertEqual(coverage["gap_blocks"], 0)

    def test_the_cost_of_the_archive_is_measured(self) -> None:
        coverage = dataset.coverage(None, ARCHIVE, None, "2026-12-15")
        storage = coverage["storage"]
        self.assertGreater(storage["archive_bytes"], 0)
        self.assertGreater(storage["stored_records"], 0)
        self.assertGreater(storage["bytes_per_record"], 0)
        self.assertGreater(storage["bytes_per_block"], 0)
        self.assertGreater(storage["marginal_bytes_per_block"], 0)
        # The rate of the chain is measured, not assumed, and the
        # projection follows from it.
        self.assertGreater(storage["seconds_per_block"], 0)
        self.assertGreater(storage["blocks_per_day"], 0)
        self.assertGreater(storage["bytes_per_day"], 0)
        self.assertIsNotNone(storage["chain_rate_source"])

    def test_the_projection_is_anchored_on_the_date(self) -> None:
        early = dataset.coverage(None, ARCHIVE, None, "2026-12-15")["storage"]
        late = dataset.coverage(None, ARCHIVE, None, "2027-02-01")["storage"]
        self.assertEqual(early["archive_bytes"], late["archive_bytes"])
        self.assertEqual(early["bytes_per_day"], late["bytes_per_day"])
        self.assertGreater(early["days_to_deadline"], late["days_to_deadline"])
        self.assertGreater(
            early["projected_bytes_at_deadline"],
            late["projected_bytes_at_deadline"],
        )

    def test_the_rate_of_the_chain_is_measured_from_the_windows(self) -> None:
        # Two windows that record the head of the chain and its timestamp
        # measure the chain's rate between them, without a wall clock.
        write_window(
            os.path.join(self.raw, "swaps_20260101T000000Z.ndjson"),
            [record(100)],
            {
                "from_block": 100,
                "to_block": 100,
                "records": 1,
                "head_block": 1000,
                "head_timestamp": 1000,
            },
        )
        write_window(
            os.path.join(self.raw, "swaps_20260101T010000Z.ndjson"),
            [record(200)],
            {
                "from_block": 200,
                "to_block": 200,
                "records": 1,
                "head_block": 1600,
                "head_timestamp": 1060,
            },
        )
        storage = dataset.coverage(self.raw, self.archive, None, "2026-12-15")["storage"]
        # Six hundred blocks in sixty seconds is ten blocks a second.
        self.assertAlmostEqual(storage["blocks_per_day"], 864000.0, places=3)
        self.assertIn("the heads recorded in the windows", storage["chain_rate_source"])

    def test_an_xz_window_is_read(self) -> None:
        window = os.path.join(self.raw, "swaps_20260101T020000Z.ndjson")
        write_window(window, [record(300)], {"from_block": 300, "to_block": 300, "records": 1})
        os.makedirs(self.archive, exist_ok=True)
        with open(window, "rb") as source:
            with lzma.open(
                os.path.join(self.archive, "swaps_20260101T020000Z.ndjson.xz"), "wb"
            ) as sink:
                shutil.copyfileobj(source, sink)

        records = list(dataset.iter_records(None, self.archive))
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["block_number"], 300)

    def test_the_most_recent_collection_of_a_swap_wins(self) -> None:
        # The same block range collected twice. The later collection carries
        # the better fee, so it is the one that is used.
        first = record(100)
        first["fee_ppm"] = 500
        second = record(100)
        second["fee_ppm"] = 3000
        write_window(
            os.path.join(self.raw, "swaps_20260101T000000Z.ndjson"),
            [first],
            {"from_block": 100, "to_block": 100, "records": 1},
        )
        write_window(
            os.path.join(self.raw, "swaps_20260102T000000Z.ndjson"),
            [second],
            {"from_block": 100, "to_block": 100, "records": 1},
        )
        swaps = list(metrics.load_raw(self.raw))
        self.assertEqual(len(swaps), 1)
        self.assertEqual(swaps[0].fee_ppm, 3000)

    def test_a_window_collected_again_keeps_one_copy(self) -> None:
        write_window(
            os.path.join(self.raw, "swaps_20260101T000000Z.ndjson"),
            [record(100), record(200)],
            {"from_block": 100, "to_block": 200, "records": 2},
        )
        write_window(
            os.path.join(self.raw, "swaps_20260102T000000Z.ndjson"),
            [record(100), record(200)],
            {"from_block": 100, "to_block": 200, "records": 2},
        )
        swaps = list(metrics.load_raw(self.raw))
        self.assertEqual(len(swaps), 2)


class TestArchiveIndex(unittest.TestCase):
    """The index has to describe the windows that are actually there."""

    def setUp(self) -> None:
        self.directory = tempfile.mkdtemp(prefix="execution-index-index-")
        self.addCleanup(shutil.rmtree, self.directory, True)
        self.archive = os.path.join(self.directory, "archive")

    def test_the_index_lists_every_archived_window(self) -> None:
        os.makedirs(self.archive, exist_ok=True)
        for stamp in ("20260101T000000Z", "20260102T000000Z"):
            write_window(
                os.path.join(self.directory, f"swaps_{stamp}.ndjson"),
                [record(100)],
                {"from_block": 100, "to_block": 100, "records": 1},
            )
        result = subprocess.run(
            [
                sys.executable,
                os.path.join(ROOT, "scripts", "archive_raw.py"),
                "--raw",
                self.directory,
                "--archive",
                self.archive,
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

        with open(os.path.join(self.archive, "index.json"), encoding="utf-8") as handle:
            index = json.load(handle)
        self.assertEqual(len(index["windows"]), 2)
        for entry in index["windows"]:
            self.assertIn("from_block", entry)
            self.assertIn("to_block", entry)
            self.assertTrue(
                os.path.exists(
                    os.path.join(self.archive, entry["window"][: -len(".ndjson")] + ".ndjson.xz")
                ),
                "the index names a window that is not in the archive",
            )

    def test_the_index_update_keeps_the_windows_it_cannot_see(self) -> None:
        # The collection job has a sparse checkout: it sees the index and
        # the window it just wrote, and nothing else. The index must not
        # lose the windows that are already in the archive.
        os.makedirs(self.archive, exist_ok=True)
        with open(os.path.join(self.archive, "index.json"), "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "compressor": "xz",
                    "windows": [
                        {
                            "window": "swaps_20260101T000000Z.ndjson",
                            "file": "swaps_20260101T000000Z.ndjson.xz",
                            "from_block": 100,
                            "to_block": 200,
                        }
                    ],
                },
                handle,
            )
        write_window(
            os.path.join(self.directory, "swaps_20260102T000000Z.ndjson"),
            [record(300)],
            {"from_block": 300, "to_block": 300, "records": 1},
        )
        result = subprocess.run(
            [
                sys.executable,
                os.path.join(ROOT, "scripts", "archive_raw.py"),
                "--raw",
                self.directory,
                "--archive",
                self.archive,
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

        with open(os.path.join(self.archive, "index.json"), encoding="utf-8") as handle:
            index = json.load(handle)
        names = [entry["window"] for entry in index["windows"]]
        self.assertIn("swaps_20260101T000000Z.ndjson", names)
        self.assertIn("swaps_20260102T000000Z.ndjson", names)


if __name__ == "__main__":
    unittest.main()
