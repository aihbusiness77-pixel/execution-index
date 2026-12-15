"""Tests that the metric computation scales.

The series is collected every ten minutes and it grows without bound, so
the computation has to work on a series of any length. The test builds a
synthetic series of two hundred thousand swaps, reads it as a stream, and
checks two things: that the memory the computation needs stays inside a
budget that a free runner can afford, and that the numbers it produces
are the numbers the row based path produces.

The memory budget is the point of the test. The earlier implementation
held every swap and every derived row in memory, which cost several
kilobytes per swap and made a long series impossible to compute. The
streaming implementation holds a fixed set of columns instead.
"""

from __future__ import annotations

import time
import tracemalloc
import unittest

from execution_index.decode import Q96
from execution_index.metrics import Swap, compute

POOL_COUNT = 8
SWAPS_PER_BLOCK = 4


def synthetic_swaps(count: int):
    """A synthetic series of swaps, yielded in block order.

    Every pool trades in every block, so the reference price of a swap is
    the previous swap in the same pool and the ordering effect is
    exercised as well.
    """
    for index in range(count):
        pool = index % POOL_COUNT
        block_number = 1_000_000 + index // SWAPS_PER_BLOCK
        log_index = index % SWAPS_PER_BLOCK
        # The price drifts, so the reference price of a swap is not the
        # price of the block before it.
        drift = 1_000_000 + (index // 97) * 7
        amount_in = 5_000_000 + (index % 500) * 1_000_000
        yield Swap(
            block_number=block_number,
            log_index=log_index,
            tx_hash=f"0x{pool:040x}{block_number:016x}{log_index:04x}",
            pool_address=f"0x{pool:040x}",
            token0="0x" + "33" * 20,
            token1="0x" + "44" * 20,
            decimals0=6,
            decimals1=18,
            amount0=amount_in,
            amount1=-(amount_in * 1_000_000 + drift),
            sqrt_price_x96=Q96 + drift,
            liquidity=1_000_000,
            tick=0,
            fee_ppm=500,
            fee_source="on_chain",
            variable_fee=False,
            pool_protocol="uniswap_v3",
            venue_class="pool_direct" if index % 3 else "unlabeled_router",
            venue_address=f"0x{pool:040x}",
            tx_selector="0x12345678",
            price_token_in_usd=1.0,
        )


class TestScale(unittest.TestCase):
    COUNT = 50_000

    def test_a_long_series_is_computed_inside_a_memory_budget(self) -> None:
        tracemalloc.start()
        started = time.time()
        try:
            result = compute(synthetic_swaps(self.COUNT), collect_rows=False)
            _current, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        elapsed = time.time() - started

        self.assertEqual(result["coverage"]["swaps_measured"], self.COUNT - POOL_COUNT)

        # A thousand bytes per swap is a budget a free runner can afford
        # for a series of ten million swaps. The earlier implementation
        # needed several thousand bytes per swap, which is why the
        # computation was rewritten to stream.
        per_swap = peak / self.COUNT
        self.assertLess(
            per_swap,
            1024,
            f"the computation used {per_swap:.0f} bytes per swap",
        )
        self.assertLess(elapsed, 300, f"the computation took {elapsed:.0f} seconds")

    def test_the_streaming_path_and_the_row_based_path_agree(self) -> None:
        streamed = compute(synthetic_swaps(5_000), collect_rows=False)
        collected = compute(list(synthetic_swaps(5_000)))
        for key in ("M1", "M2", "M3", "M4", "M5", "coverage", "fee_sensitivity"):
            with self.subTest(section=key):
                self.assertEqual(streamed[key], collected[key])

    def test_the_rows_are_written_to_the_csv_while_the_series_is_read(self) -> None:
        import csv
        import os
        import tempfile

        directory = tempfile.mkdtemp(prefix="execution-index-scale-")
        path = os.path.join(directory, "swaps.csv")
        result = compute(
            synthetic_swaps(2_000), collect_rows=False, csv_path=path
        )
        with open(path, "r", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), result["coverage"]["swaps_measured"])
        # The first swap of every pool only establishes the reference
        # price, so the first measured row is the ninth swap.
        self.assertEqual(rows[0]["block_number"], "1000002")

    def test_the_row_table_can_be_written_compressed(self) -> None:
        import csv
        import os
        import tempfile

        from execution_index.dataset import open_text

        directory = tempfile.mkdtemp(prefix="execution-index-scale-")
        path = os.path.join(directory, "swaps.csv.xz")
        result = compute(
            synthetic_swaps(2_000), collect_rows=False, csv_path=path
        )
        with open_text(path) as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), result["coverage"]["swaps_measured"])
        self.assertEqual(rows[0]["block_number"], "1000002")

    def test_a_stream_out_of_block_order_is_refused(self) -> None:
        swaps = list(synthetic_swaps(100))
        swapped = swaps[50:]
        swapped.append(swaps[0])
        with self.assertRaises(ValueError):
            compute(iter(swapped), collect_rows=False)


if __name__ == "__main__":
    unittest.main()
