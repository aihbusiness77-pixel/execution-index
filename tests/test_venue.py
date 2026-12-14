import re
import unittest

from execution_index.venue import VERIFIED_VENUES, default_registry


class TestVenueClassification(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = default_registry()

    def test_destination_equal_to_pool_is_a_direct_pool_swap(self) -> None:
        pool_address = "0x1111111111111111111111111111111111111111"
        self.assertEqual(
            self.registry.classify(pool_address, pool_address),
            ("pool_direct", pool_address),
        )

    def test_missing_destination_is_unknown(self) -> None:
        self.assertEqual(self.registry.classify(None), ("unknown", None))

    def test_registered_destination_uses_the_venue_slug(self) -> None:
        venue = VERIFIED_VENUES[0]
        self.assertEqual(
            self.registry.classify(venue.address),
            (venue.venue_class, venue.address.lower()),
        )

    def test_unregistered_destination_retains_its_address(self) -> None:
        address = "0xababababababababababababababababababababab"
        self.assertEqual(
            self.registry.classify(address),
            ("unlabeled_router", address),
        )


class TestVenueRegistryIntegrity(unittest.TestCase):
    def test_every_verified_venue_is_a_valid_unique_address(self) -> None:
        addresses = [venue.address.lower() for venue in VERIFIED_VENUES]
        for address in addresses:
            with self.subTest(address=address):
                self.assertRegex(address, re.compile(r"^0x[0-9a-f]{40}$"))
        self.assertEqual(len(addresses), len(set(addresses)))


if __name__ == "__main__":
    unittest.main()
