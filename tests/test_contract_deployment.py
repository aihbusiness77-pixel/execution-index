"""Deploy the contract on a local chain and check what it carries.

The test is skipped when no local chain implementation is installed, so
the project stays without dependencies. When one is installed, the
contract is deployed, the publication is written, and the contract is read
back: the numbers it carries are compared with the published ones.

The point is not to test the chain. It is to test the contract, the
encoding, and the publisher, before anything is put on a public network.
"""

from __future__ import annotations

import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from execution_index import abi  # noqa: E402

import deploy  # noqa: E402

ARTIFACT = os.path.join(ROOT, "contracts", "build", "ExecutionIndex.json")
SUMMARY = os.path.join(ROOT, "data", "derived", "summary.json")


def local_chain():
    """A local chain, or None when no implementation is installed."""
    try:
        from eth_tester import EthereumTester
        from eth_tester.backends.pyevm.main import PyEVMBackend
    except ImportError:
        return None
    return EthereumTester(PyEVMBackend())


class TestContractOnALocalChain(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tester = local_chain()
        if cls.tester is None:
            raise unittest.SkipTest("no local chain implementation is installed")
        cls.account = cls.tester.get_accounts()[0]

    def setUp(self) -> None:
        if self.tester is None:
            self.skipTest("no local chain implementation is installed")
        with open(ARTIFACT, "r", encoding="utf-8") as handle:
            self.artifact = json.load(handle)
        with open(SUMMARY, "r", encoding="utf-8") as handle:
            self.summary = json.load(handle)
        self.tables = deploy.compute_tables(self.summary)
        self.address = self.deploy()

    def deploy(self) -> str:
        bytecode = bytes.fromhex(self.artifact["bytecode"][2:])
        constructor = abi.encode(["address"], [self.account])
        transaction = self.tester.send_transaction(
            {
                "from": self.account,
                "data": "0x" + (bytecode + constructor).hex(),
                "gas": 8_000_000,
            }
        )
        receipt = self.tester.get_transaction_receipt(transaction)
        self.assertEqual(receipt["status"], 1, "the deployment failed")
        return receipt["contract_address"]

    def send(self, signature: str, types: list[str], values: list) -> str:
        data = deploy.encode_call(signature, types, values)
        transaction = self.tester.send_transaction(
            {
                "from": self.account,
                "to": self.address,
                "data": "0x" + data.hex(),
                "gas": 8_000_000,
            }
        )
        receipt = self.tester.get_transaction_receipt(transaction)
        self.assertEqual(receipt["status"], 1, f"the call {signature} failed")
        return transaction

    def read(self, signature: str, types: list[str], values: list, returns: list[str]) -> list:
        data = deploy.encode_call(signature, types, values)
        raw = self.tester.call(
            {"from": self.account, "to": self.address, "data": "0x" + data.hex()}
        )
        return abi.decode_static(returns, bytes.fromhex(raw[2:]))

    def publish(self) -> None:
        date = deploy.published_date(self.summary)
        digest = deploy.file_digest(
            os.path.join(ROOT, "snapshots", "published", f"{date}.json")
        )
        calls = deploy.contract_calls(
            self.tables,
            date,
            digest,
            "github.com/aihbusiness77-pixel/execution-index",
            deploy.publication_time(self.summary),
            batch_size=4,
        )
        for signature, types, values in calls:
            self.send(signature, types, values)

    def test_the_contract_is_deployed_and_answers(self) -> None:
        self.assertTrue(self.address.startswith("0x"))
        self.assertEqual(self.read("latest()", [], [], ["uint256"])[0], 0)

    def test_the_bucket_of_a_notional(self) -> None:
        cases = {
            50 * 10_000: 0,
            100 * 10_000: 1,
            999 * 10_000: 1,
            1_000 * 10_000: 2,
            9_999 * 10_000: 2,
            10_000 * 10_000: 3,
            99_999 * 10_000: 3,
            100_000 * 10_000: 4,
            5_000_000 * 10_000: 4,
        }
        for notional, expected in cases.items():
            with self.subTest(notional=notional):
                self.assertEqual(
                    self.read("bucketFor(uint256)", ["uint256"], [notional], ["uint8"])[0],
                    expected,
                )

    def test_the_publication_is_written_and_read_back(self) -> None:
        self.publish()
        self.assertEqual(self.read("latest()", [], [], ["uint256"])[0], 1)
        headline = self.read("headline(uint256)", ["uint256"], [1], ["uint64"] * 12)
        self.assertEqual(list(headline), list(self.tables["headline"]))

    def test_every_pool_bucket_is_written_and_read_back(self) -> None:
        self.publish()
        notionals = {
            0: 50 * 10_000,
            1: 500 * 10_000,
            2: 5_000 * 10_000,
            3: 50_000 * 10_000,
            4: 500_000 * 10_000,
        }
        checked = 0
        for index, pool in enumerate(self.tables["pools"]):
            for bucket in range(5):
                expected = self.tables["entries"][
                    (index * 5 + bucket) * 5 : (index * 5 + bucket) * 5 + 5
                ]
                if not expected[0]:
                    continue
                values = self.read(
                    "check(uint256,address,uint256)",
                    ["uint256", "address", "uint256"],
                    [1, pool, notionals[bucket]],
                    ["bool", "uint8", "uint64", "uint64", "uint64", "uint64", "uint64"],
                )
                self.assertTrue(values[0], f"the contract does not know {pool}")
                self.assertEqual(values[1], bucket)
                self.assertEqual(list(values[2:]), list(expected))
                checked += 1
        self.assertGreater(checked, 50, "too few buckets were checked")

    def test_the_estimate_falls_back_to_the_market(self) -> None:
        self.publish()
        # A pool that was not published falls back to the overall bucket.
        values = self.read(
            "estimate(uint256,address,uint256)",
            ["uint256", "address", "uint256"],
            [1, "0x" + "ab" * 20, 5_000 * 10_000],
            ["uint64", "uint64", "uint64", "bool"],
        )
        self.assertFalse(values[3], "the fallback was not reported")
        self.assertEqual(values[2], self.tables["overall"][2 * 5])

    def test_only_the_publisher_can_write(self) -> None:
        other = self.tester.get_accounts()[1]
        data = deploy.encode_call(
            "beginPublication(string,string,string,string,uint64)",
            ["string", "string", "string", "string", "uint64"],
            ["x", "y", "z", "m", 1],
        )
        with self.assertRaises(Exception):
            self.tester.send_transaction(
                {
                    "from": other,
                    "to": self.address,
                    "data": "0x" + data.hex(),
                    "gas": 200_000,
                }
            )
            receipt = self.tester.get_transaction_receipt(
                self.tester.get_transaction_count("latest")
            )


if __name__ == "__main__":
    unittest.main()
