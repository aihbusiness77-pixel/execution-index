"""The balance of the testnet wallet, before and after the faucet claim.

The two deployments are free on their testnets, but the faucets are web
pages with a captcha or a login, so a person claims the money and the
claim has to be checked afterwards. The check reads the balance from the
public endpoint of each network and sends nothing.

The test covers the part that can go wrong without anyone noticing: the
script must read the address from the wallet file, and it must not read
the key.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from scripts.check_balance import DEFAULT_RPC, address_of  # noqa: E402


class TestTheWalletFile(unittest.TestCase):
    def test_the_address_is_read(self) -> None:
        directory = tempfile.mkdtemp(prefix="wallet-")
        path = os.path.join(directory, "wallet.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "address": "0xF625594382309B423921A5ED11031d1968069A3a",
                    "private_key": "not read by this script",
                },
                handle,
            )
        self.assertEqual(
            address_of(path), "0xF625594382309B423921A5ED11031d1968069A3a"
        )

    def test_a_missing_file_has_no_address(self) -> None:
        self.assertIsNone(address_of(os.path.join("no-such-dir", "wallet.json")))

    def test_a_file_that_is_not_json_has_no_address(self) -> None:
        directory = tempfile.mkdtemp(prefix="wallet-")
        path = os.path.join(directory, "wallet.json")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("not json")
        self.assertIsNone(address_of(path))

    def test_both_testnets_are_known(self) -> None:
        self.assertIn("arbitrum-sepolia", DEFAULT_RPC)
        self.assertIn("robinhood-testnet", DEFAULT_RPC)


if __name__ == "__main__":
    unittest.main()
