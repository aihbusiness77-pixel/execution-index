"""Tests for the transaction signer.

The signer exists so that the published artifact can be put on a chain from
a machine with nothing installed. It is checked against published vectors,
and against a reference implementation when one happens to be installed.
"""

from __future__ import annotations

import unittest

from execution_index import tx
from execution_index.keccak import keccak256


class TestAddresses(unittest.TestCase):
    def test_the_address_of_a_published_key(self) -> None:
        # The key of the example account in the Ethereum documentation.
        key = int("46" * 32, 16)
        self.assertEqual(
            tx.private_to_address(key),
            "0x9d8A62f656a8d1615C1294fd71e9CFb3E4855A4F",
        )

    def test_the_checksum_follows_eip55(self) -> None:
        self.assertEqual(
            tx.checksum_address("0x5aaeb6053f3e94c9b9a09f33669435e7ef1beaed"),
            "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed",
        )
        self.assertEqual(
            tx.checksum_address("0xfb6916095ca1df60bb79ce92ce3ea74c37c5d359"),
            "0xfB6916095ca1df60bB79Ce92cE3Ea74c37c5d359",
        )

    def test_a_key_out_of_range_is_refused(self) -> None:
        with self.assertRaises(tx.SigningError):
            tx.public_key(0)
        with self.assertRaises(tx.SigningError):
            tx.public_key(tx.N)


class TestRlp(unittest.TestCase):
    def test_the_published_rlp_examples(self) -> None:
        self.assertEqual(tx.rlp_encode(b"dog"), bytes.fromhex("83646f67"))
        self.assertEqual(tx.rlp_encode(b""), bytes.fromhex("80"))
        self.assertEqual(tx.rlp_encode([]), bytes.fromhex("c0"))
        self.assertEqual(tx.rlp_encode(b"\x00"), bytes.fromhex("00"))
        self.assertEqual(tx.rlp_encode(15), bytes.fromhex("0f"))
        self.assertEqual(tx.rlp_encode(1024), bytes.fromhex("820400"))

    def test_a_long_string_carries_its_length(self) -> None:
        encoded = tx.rlp_encode(b"a" * 56)
        self.assertEqual(encoded[:2], bytes.fromhex("b838"))
        self.assertEqual(len(encoded), 58)


class TestSigning(unittest.TestCase):
    def test_the_published_eip155_example(self) -> None:
        # The example transaction of EIP-155, signed with the key of the
        # example account. The whole signed transaction is published, so
        # this checks the encoding, the nonce derivation and the curve at
        # once.
        key = int("46" * 32, 16)
        raw = tx.sign_transaction(
            key,
            chain_id=1,
            nonce=9,
            gas=21000,
            to="0x3535353535353535353535353535353535353535",
            data=b"",
            value=10**18,
            max_fee_per_gas=20 * 10**9,
            max_priority_fee_per_gas=0,
            transaction_type=0,
        )
        self.assertEqual(
            raw.hex(),
            "f86c098504a817c800825208943535353535353535353535353535353535353535880de0b6b3a7640000"
            "8025a028ef61340bd939bc2195fe537567866003e1a15d3c71ff63e1590620aa636276a067cbe9d8997f"
            "761aecb703304b3800ccf555c9f3dc64214b297fb1966a3b6d83",
        )

    def test_the_signature_is_deterministic(self) -> None:
        key = int("46" * 32, 16)
        digest = keccak256(b"execution index")
        first = tx.sign_digest(key, digest)
        second = tx.sign_digest(key, digest)
        self.assertEqual(first, second)

    def test_the_signature_is_in_the_low_form(self) -> None:
        key = int("46" * 32, 16)
        for index in range(8):
            digest = keccak256(bytes([index]))
            _, r, s = tx.sign_digest(key, digest)
            self.assertLessEqual(s, tx.N // 2)
            self.assertGreater(r, 0)

    def test_a_signature_recovers_the_signing_address(self) -> None:
        key = int("46" * 32, 16)
        address = tx.private_to_address(key)
        for index in range(4):
            digest = keccak256(bytes([index, 1, 2, 3]))
            recovery, r, s = tx.sign_digest(key, digest)
            self.assertEqual(tx.recover_address(digest, r, s, recovery), address)

    def test_a_reference_implementation_agrees_when_it_is_installed(self) -> None:
        try:
            from eth_account import Account
        except ImportError:
            self.skipTest("no reference implementation is installed")
        key = int("46" * 32, 16)
        unsigned = {
            "chainId": 42161,
            "nonce": 7,
            "maxFeePerGas": 1_000_000_000,
            "maxPriorityFeePerGas": 100_000_000,
            "gas": 21000,
            "to": "0x3535353535353535353535353535353535353535",
            "value": 10**18,
            "data": b"",
            "type": 2,
        }
        signed = Account.sign_transaction(unsigned, key.to_bytes(32, "big"))
        mine = tx.sign_transaction(
            key,
            chain_id=42161,
            nonce=7,
            gas=21000,
            to="0x3535353535353535353535353535353535353535",
            data=b"",
            value=10**18,
            max_fee_per_gas=1_000_000_000,
            max_priority_fee_per_gas=100_000_000,
        )
        self.assertEqual(signed.raw_transaction, mine)


if __name__ == "__main__":
    unittest.main()
