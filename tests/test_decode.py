import json
import unittest
from fractions import Fraction
from pathlib import Path

from execution_index.decode import (
    Q96,
    Q192,
    decode_swap_log,
    pool_price_from_sqrt,
    realized_price,
    shortfall_bps,
    to_signed_int,
)


FIXTURE_PATH = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "swaps_arbitrum_one.json"

# The fields that are integers and are stored as decimal strings, so that
# a reader in any language keeps every digit of them.
INTEGER_FIELDS = (
    "amount0",
    "amount1",
    "sqrt_price_x96",
    "liquidity",
    "amount_in_raw",
    "amount_out_raw",
)


class TestSignedIntegerDecoding(unittest.TestCase):
    def test_to_signed_int_decodes_twos_complement_values(self) -> None:
        self.assertEqual(to_signed_int("0x" + "ff" * 32), -1)
        self.assertEqual(to_signed_int("0x" + "80" + "00" * 31), -(1 << 255))
        self.assertEqual(to_signed_int("0x" + "00" * 31 + "01"), 1)
        self.assertEqual(to_signed_int("0x" + "00" * 30 + "2a"), 42)


class TestSwapLogDecoding(unittest.TestCase):
    def test_golden_fixture_entries_match_every_expected_field(self) -> None:
        with FIXTURE_PATH.open("r", encoding="utf-8") as handle:
            fixture = json.load(handle)

        self.assertTrue(fixture["entries"], "the golden fixture contains no swap entries")
        for index, entry in enumerate(fixture["entries"]):
            with self.subTest(entry=index, tx_hash=entry["expected"]["tx_hash"]):
                pool = entry["pool"]
                expected = entry["expected"]
                decoded = decode_swap_log(
                    entry["log"],
                    pool["token0"],
                    pool["token1"],
                    int(pool["decimals0"]),
                    int(pool["decimals1"]),
                )
                actual_fields = {
                    "block_number": decoded.block_number,
                    "log_index": decoded.log_index,
                    "tx_hash": decoded.tx_hash,
                    "amount0": decoded.amount0,
                    "amount1": decoded.amount1,
                    "sqrt_price_x96": decoded.sqrt_price_x96,
                    "liquidity": decoded.liquidity,
                    "tick": decoded.tick,
                    "token_in": decoded.token_in,
                    "token_out": decoded.token_out,
                    "direction": decoded.direction,
                    "amount_in_raw": decoded.amount_in_raw,
                    "amount_out_raw": decoded.amount_out_raw,
                }
                self.assertEqual(decoded.pool_address, pool["address"].lower())
                for field, actual in actual_fields.items():
                    with self.subTest(field=field):
                        # The integer amounts are stored as decimal
                        # strings, so they are compared as integers.
                        wanted = expected[field]
                        if field in INTEGER_FIELDS and isinstance(wanted, str):
                            wanted = int(wanted)
                        self.assertEqual(actual, wanted)


class TestPriceArithmetic(unittest.TestCase):
    def test_pool_price_is_returned_as_an_exact_integer_ratio(self) -> None:
        sqrt_price_x96 = 2 * Q96
        expected = (sqrt_price_x96 * sqrt_price_x96 * 10**18, Q192 * 10**6)
        actual = pool_price_from_sqrt(sqrt_price_x96, 18, 6)
        self.assertEqual(actual, expected)
        self.assertEqual(Fraction(*actual), Fraction(4 * 10**12))

    def test_realized_price_is_returned_as_an_exact_integer_ratio(self) -> None:
        expected = (2_000_000_000_000_000_000 * 10**6, 1_000_000 * 10**18)
        actual = realized_price(-1_000_000, 2_000_000_000_000_000_000, 6, 18)
        self.assertEqual(actual, expected)
        self.assertEqual(Fraction(*actual), Fraction(2))

    def test_shortfall_is_zero_at_the_reference_and_symmetric_by_direction(self) -> None:
        reference = (100, 1)
        self.assertEqual(shortfall_bps((100, 1), reference, "token0_in"), 0.0)
        self.assertEqual(shortfall_bps((100, 1), reference, "token1_in"), 0.0)

        # A token0 buyer receives fewer token1 units when the ratio falls.
        self.assertAlmostEqual(
            shortfall_bps((99, 1), reference, "token0_in"), 100.0, places=3
        )
        # A token1 seller receives fewer token0 units when the ratio rises.
        self.assertAlmostEqual(
            shortfall_bps((101, 1), reference, "token1_in"), 100.0, places=3
        )
        self.assertAlmostEqual(
            shortfall_bps((101, 1), reference, "token0_in"), -100.0, places=3
        )
        self.assertAlmostEqual(
            shortfall_bps((99, 1), reference, "token1_in"), -100.0, places=3
        )


if __name__ == "__main__":
    unittest.main()
