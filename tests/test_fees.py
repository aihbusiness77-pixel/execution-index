import unittest

from execution_index.fees import FeeSchedule, FeeSegment, _probe_blocks


class TestFeeScheduleLookup(unittest.TestCase):
    def setUp(self) -> None:
        self.schedule = FeeSchedule(
            pool_address="0x1111111111111111111111111111111111111111",
            from_block=100,
            to_block=299,
            segments=(
                FeeSegment(
                    from_block=100,
                    to_block=199,
                    fee_ppm=500,
                    source="on_chain",
                    probed_at_block=100,
                ),
                FeeSegment(
                    from_block=200,
                    to_block=299,
                    fee_ppm=5_000,
                    source="on_chain_nearest",
                    probed_at_block=200,
                ),
            ),
            constant=False,
            frozen_fee_ppm=3_000,
        )

    def test_fee_at_returns_the_segment_fee_and_provenance(self) -> None:
        self.assertEqual(self.schedule.fee_at(100), (500, "on_chain"))
        self.assertEqual(self.schedule.fee_at(199), (500, "on_chain"))
        self.assertEqual(self.schedule.fee_at(200), (5_000, "on_chain_nearest"))
        self.assertEqual(self.schedule.fee_at(299), (5_000, "on_chain_nearest"))

    def test_fee_at_uses_the_nearest_segment_outside_the_schedule(self) -> None:
        self.assertEqual(self.schedule.fee_at(99), (500, "on_chain"))
        self.assertEqual(self.schedule.fee_at(300), (5_000, "on_chain_nearest"))

    def test_empty_segment_list_falls_back_to_the_frozen_fee(self) -> None:
        schedule = FeeSchedule(
            pool_address="0x2222222222222222222222222222222222222222",
            from_block=100,
            to_block=199,
            segments=(),
            constant=True,
            frozen_fee_ppm=3_000,
        )
        self.assertEqual(schedule.fee_at(150), (3_000, "frozen"))


class TestProbeBlocks(unittest.TestCase):
    def test_probe_blocks_are_sorted_unique_and_include_both_ends(self) -> None:
        cases = (
            _probe_blocks(100, 251, 50),
            _probe_blocks(100, 251, 50, count=3),
        )
        for blocks in cases:
            with self.subTest(blocks=blocks):
                self.assertEqual(blocks, sorted(blocks))
                self.assertEqual(len(blocks), len(set(blocks)))
                self.assertEqual(blocks[0], 100)
                self.assertEqual(blocks[-1], 251)


if __name__ == "__main__":
    unittest.main()
