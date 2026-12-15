import unittest

from execution_index.decode import Q96
from execution_index.metrics import (
    MIN_NOTIONAL_USD,
    Swap,
    bucket_for,
    compute,
    describe,
    fee_sensitivity,
    percentile,
    swap_from_record,
    threshold_shares,
)


POOL_A = "0x1111111111111111111111111111111111111111"
POOL_B = "0x2222222222222222222222222222222222222222"
TOKEN0 = "0x3333333333333333333333333333333333333333"
TOKEN1 = "0x4444444444444444444444444444444444444444"


def make_swap(
    pool_address: str,
    block_number: int,
    log_index: int,
    amount_in_raw: int,
    fee_ppm: int,
    **overrides: object,
) -> Swap:
    values: dict[str, object] = {
        "block_number": block_number,
        "log_index": log_index,
        "tx_hash": f"0x{pool_address[2:]}{block_number:016x}{log_index:04x}",
        "pool_address": pool_address,
        "token0": TOKEN0,
        "token1": TOKEN1,
        "decimals0": 6,
        "decimals1": 18,
        "amount0": amount_in_raw,
        "amount1": -(amount_in_raw * 1_000_000),
        "sqrt_price_x96": Q96,
        "liquidity": 1_000_000,
        "tick": 0,
        "fee_ppm": fee_ppm,
        "fee_source": "on_chain",
        "pool_protocol": "uniswap_v3",
        "venue_class": "pool_direct",
        "venue_address": pool_address,
        "price_token_in_usd": 1.0,
    }
    values.update(overrides)
    return Swap(**values)


class TestDescriptiveMetrics(unittest.TestCase):
    def test_percentile_uses_nearest_rank(self) -> None:
        self.assertEqual(percentile([1, 2, 3, 4], 0.5), 2)
        self.assertEqual(percentile([1, 2, 3, 4], 1.0), 4)

    def test_describe_reports_the_documented_keys_and_sample_count(self) -> None:
        result = describe([3.0, 1.0, 2.0])
        self.assertEqual(
            set(result),
            {"n", "median", "p10", "p90", "p99", "mean", "min", "max"},
        )
        self.assertEqual(result["n"], 3)
        self.assertEqual(result["median"], 2.0)

    def test_bucket_for_uses_the_documented_boundaries(self) -> None:
        cases = {
            0.0: "under_100",
            99.999: "under_100",
            100.0: "100_1k",
            999.999: "100_1k",
            1_000.0: "1k_10k",
            9_999.999: "1k_10k",
            10_000.0: "10k_100k",
            99_999.999: "10k_100k",
            100_000.0: "over_100k",
            1_000_000.0: "over_100k",
        }
        for notional, expected in cases.items():
            with self.subTest(notional=notional):
                self.assertEqual(bucket_for(notional), expected)
        self.assertIsNone(bucket_for(None))

    def test_threshold_shares_are_strictly_greater_than_each_threshold(self) -> None:
        values = [0.0, 1.0, 5.0, 10.0, 50.0, 100.0]
        self.assertEqual(
            threshold_shares(values),
            {
                "worse_than_1bps": 66.667,
                "worse_than_5bps": 50.0,
                "worse_than_10bps": 33.333,
                "worse_than_50bps": 16.667,
                "worse_than_100bps": 0.0,
            },
        )


class TestCompute(unittest.TestCase):
    def setUp(self) -> None:
        # The first swap in each pool establishes the reference price, so each
        # pool has a small and a large swap to exercise the notional floor.
        pool_a_baseline = make_swap(POOL_A, 9, 0, 40_000_000, 500)
        pool_b_baseline = make_swap(POOL_B, 9, 0, 40_000_000, 3_000)
        pool_a_small = make_swap(POOL_A, 10, 1, 50_000_000, 500)
        pool_b_small = make_swap(POOL_B, 11, 1, 60_000_000, 3_000)
        pool_a_large = make_swap(
            POOL_A,
            20,
            2,
            200_000_000,
            500,
            amount_out_min_raw=0,
            order_type="exact_input",
            limit_validated=True,
        )
        pool_b_large = make_swap(POOL_B, 21, 2, 300_000_000, 3_000)
        self.result = compute(
            [
                pool_a_baseline,
                pool_b_baseline,
                pool_a_small,
                pool_b_small,
                pool_a_large,
                pool_b_large,
            ]
        )

    def test_rows_follow_block_order(self) -> None:
        # The rows are produced while the series is read, so they follow
        # the order of the chain rather than the order of the pools.
        rows = self.result["_rows"]
        self.assertEqual(
            [(row["block_number"], row["log_index"]) for row in rows],
            [(10, 1), (11, 1), (20, 2), (21, 2)],
        )

    def test_excess_shortfall_is_gross_shortfall_minus_the_pool_fee(self) -> None:
        for row in self.result["_rows"]:
            with self.subTest(pool=row["pool_address"], log_index=row["log_index"]):
                self.assertAlmostEqual(
                    row["excess_bps"],
                    row["shortfall_bps"] - row["fee_bps"],
                    places=4,
                )

    def test_notional_floor_applies_to_headline_but_not_unfiltered_metrics(self) -> None:
        self.assertEqual(MIN_NOTIONAL_USD, 100.0)
        self.assertEqual(self.result["M1"]["gross"]["n"], 2)
        self.assertEqual(self.result["M1"]["unfiltered_gross"]["n"], 4)
        self.assertEqual(self.result["M1"]["below_floor_excess"]["n"], 2)
        self.assertEqual(self.result["coverage"]["swaps_measured"], 4)
        self.assertEqual(self.result["coverage"]["swaps_in_headline"], 2)
        self.assertEqual(self.result["coverage"]["swaps_below_floor"], 2)

    def test_m3_reports_the_unprotected_share_for_a_zero_bound(self) -> None:
        m3 = self.result["M3"]
        self.assertEqual(m3["coverage"]["swaps_with_recovered_order"], 1)
        self.assertEqual(m3["coverage"]["swaps_total"], 2)
        self.assertEqual(m3["unprotected_share_pct"], 100.0)


class TestAmountRepresentation(unittest.TestCase):
    """The integer amounts are read as integers, in either representation.

    The collector writes them as decimal strings, because a JSON number
    has no integer type and a parser that maps it to a double loses the
    last digits of a large amount. The windows that were collected before
    that change hold them as numbers, and the reader accepts both, so the
    archive is one series rather than two.
    """

    def record(self, amount: object) -> dict:
        return {
            "block_number": 100,
            "log_index": 0,
            "tx_hash": "0x" + "11" * 32,
            "pool_address": POOL_A,
            "token0": TOKEN0,
            "token1": TOKEN1,
            "decimals0": 6,
            "decimals1": 18,
            "amount0": amount,
            "amount1": -1_000_000_000_000_000_000_000_000,
            "sqrt_price_x96": str(Q96),
            "liquidity": "1000000000000000000000000",
            "tick": 0,
            "fee_ppm": 500,
            "fee_source": "on_chain",
            "variable_fee": False,
            "pool_protocol": "uniswap_v3",
            "venue_class": "pool_direct",
            "venue_address": POOL_A,
            "tx_to": None,
            "tx_selector": None,
            "tx_input": None,
            "amount_out_min_raw": None,
            "amount_out_exact_raw": None,
            "min_output_source": None,
            "order_type": None,
            "limit_validated": None,
            "price_token_in_usd": 1.0,
            "price_fetched_at": None,
        }

    def test_the_two_representations_read_the_same(self) -> None:
        amount = 1_234_567_890_123_456_789_012_345
        as_number = swap_from_record(self.record(amount))
        as_string = swap_from_record(self.record(str(amount)))
        self.assertEqual(as_number.amount0, amount)
        self.assertEqual(as_string.amount0, amount)
        self.assertEqual(as_number.amount1, as_string.amount1)
        self.assertEqual(as_number.sqrt_price_x96, as_string.sqrt_price_x96)
        self.assertEqual(as_number.liquidity, as_string.liquidity)


class TestExactThresholdCounts(unittest.TestCase):
    """The threshold shares are counted on the exact values.

    A published shortfall is rounded once, to four decimal places. A swap
    whose exact excess is 1.00004 basis points is worse than one basis
    point, and its published value of 1.0 is not. The comparison is
    therefore made on the exact rational value, which is what the
    definition says.
    """

    def build(self) -> dict:
        # The first swap sets the reference price of the pool. The second
        # is 1.00004 basis points worse than it, with no fee, so the
        # excess is the gross.
        baseline = make_swap(POOL_A, 9, 0, 10**18, 0)
        amount_in = 10**18
        # The realized price is amount_out * 10^6 / (amount_in * 10^18),
        # and the reference price of a pool at sqrt = Q96 is 10^-12.
        amount_out = 999_899_996_000_000_000
        boundary = make_swap(
            POOL_A,
            10,
            1,
            amount_in,
            0,
            amount1=-amount_out,
            price_token_in_usd=1000.0,
        )
        return compute([baseline, boundary])

    def test_the_published_value_rounds_to_the_threshold(self) -> None:
        result = self.build()
        row = result["_rows"][0]
        self.assertEqual(row["excess_bps"], 1.0)

    def test_the_exact_value_is_above_the_threshold_and_is_counted(self) -> None:
        result = self.build()
        shares = result["M1"]["excess_threshold_shares_pct"]
        self.assertEqual(shares["worse_than_1bps"], 100.0)
        self.assertEqual(shares["worse_than_5bps"], 0.0)

    def test_the_unfiltered_share_is_counted_the_same_way(self) -> None:
        result = self.build()
        shares = result["M1"]["unfiltered_excess_threshold_shares_pct"]
        self.assertEqual(shares["worse_than_1bps"], 100.0)


class TestFeeSensitivity(unittest.TestCase):
    def test_moving_fee_pool_changes_the_scenario_medians(self) -> None:
        rows = [
            {
                "pool_address": POOL_A,
                "fee_ppm": 500,
                "shortfall_bps": 100.0,
                "excess_bps": 95.0,
            },
            {
                "pool_address": POOL_A,
                "fee_ppm": 5_000,
                "shortfall_bps": 100.0,
                "excess_bps": 50.0,
            },
            {
                "pool_address": POOL_B,
                "fee_ppm": 3_000,
                "shortfall_bps": 50.0,
                "excess_bps": 20.0,
            },
        ]
        result = fee_sensitivity(rows)
        self.assertEqual(result["pools_with_a_moving_fee"], 1)
        self.assertEqual(result["fee_range_ppm"], {POOL_A: [500, 5_000]})
        low_median = result["if_every_moving_pool_charged_its_lowest_fee"]["median"]
        high_median = result["if_every_moving_pool_charged_its_highest_fee"]["median"]
        self.assertNotEqual(low_median, high_median)
        self.assertNotEqual(
            result["median_shift_bps"]["lowest"],
            result["median_shift_bps"]["highest"],
        )


if __name__ == "__main__":
    unittest.main()
