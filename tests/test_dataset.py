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
import os
import shutil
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

        swaps = metrics.load_raw(self.raw, archive_directory=self.archive)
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

        from_archive = metrics.load_raw(None, archive_directory=self.archive)
        from_live = metrics.load_raw(self.raw, archive_directory=None)
        self.assertEqual(len(from_archive), 1)
        self.assertEqual(len(from_live), 1)
        self.assertEqual(from_archive[0].tx_hash, from_live[0].tx_hash)

    def test_the_committed_archive_is_readable(self) -> None:
        records = list(dataset.iter_records(None, ARCHIVE))
        self.assertGreater(len(records), 1000)
        coverage = dataset.coverage(None, ARCHIVE)
        self.assertGreaterEqual(coverage["windows"], 1)
        self.assertEqual(coverage["gap_blocks"], 0)


if __name__ == "__main__":
    unittest.main()
