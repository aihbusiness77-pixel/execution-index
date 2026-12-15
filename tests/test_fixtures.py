import json
import unittest
from pathlib import Path

from execution_index.decode import SWAP_TOPIC0, decode_swap_log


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


def encode_signed_word(value: int) -> str:
    return (value & ((1 << 256) - 1)).to_bytes(32, "big").hex()


def encode_unsigned_word(value: int) -> str:
    return value.to_bytes(32, "big").hex()


class TestGoldenFixture(unittest.TestCase):
    def load_fixture(self) -> dict[str, object]:
        self.assertTrue(
            FIXTURE_PATH.is_file(),
            f"Required golden fixture is missing: {FIXTURE_PATH}",
        )
        with FIXTURE_PATH.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def test_fixture_is_present_and_non_empty(self) -> None:
        fixture = self.load_fixture()
        self.assertTrue(fixture, "the golden fixture is empty")
        self.assertTrue(fixture["entries"], "the golden fixture contains no entries")

    def test_fixture_topic_matches_the_decoder_constant(self) -> None:
        fixture = self.load_fixture()
        self.assertEqual(fixture["swap_topic0"], SWAP_TOPIC0)

    def test_every_fixture_entry_round_trips_through_the_decoder(self) -> None:
        fixture = self.load_fixture()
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

                encoded_data = (
                    encode_signed_word(decoded.amount0)
                    + encode_signed_word(decoded.amount1)
                    + encode_unsigned_word(decoded.sqrt_price_x96)
                    + encode_unsigned_word(decoded.liquidity)
                    + encode_signed_word(decoded.tick)
                )
                round_trip_log = dict(entry["log"])
                round_trip_log["data"] = "0x" + encoded_data
                round_tripped = decode_swap_log(
                    round_trip_log,
                    pool["token0"],
                    pool["token1"],
                    int(pool["decimals0"]),
                    int(pool["decimals1"]),
                )
                self.assertEqual(round_tripped, decoded)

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
                for field, actual in actual_fields.items():
                    with self.subTest(field=field):
                        # The integer amounts are stored as decimal
                        # strings, so they are compared as integers.
                        wanted = expected[field]
                        if field in INTEGER_FIELDS and isinstance(wanted, str):
                            wanted = int(wanted)
                        self.assertEqual(actual, wanted)


if __name__ == "__main__":
    unittest.main()
