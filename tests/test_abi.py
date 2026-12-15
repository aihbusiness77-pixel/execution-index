"""Tests for the ABI encoder."""

from __future__ import annotations

import unittest

from execution_index import abi


class TestEncoding(unittest.TestCase):
    def test_a_static_value_is_one_word(self) -> None:
        encoded = abi.encode(["uint64"], [42])
        self.assertEqual(len(encoded), 32)
        self.assertEqual(int.from_bytes(encoded, "big"), 42)

    def test_an_address_is_left_padded(self) -> None:
        encoded = abi.encode(["address"], ["0x3535353535353535353535353535353535353535"])
        self.assertEqual(len(encoded), 32)
        self.assertEqual(encoded[:12], bytes(12))
        self.assertEqual(encoded[12:], bytes.fromhex("35" * 20))

    def test_a_string_is_padded_to_a_word(self) -> None:
        encoded = abi.encode(["string"], ["abc"])
        # The offset, the length, the bytes and the padding.
        self.assertEqual(len(encoded), 96)
        self.assertEqual(int.from_bytes(encoded[:32], "big"), 32)
        self.assertEqual(int.from_bytes(encoded[32:64], "big"), 3)
        self.assertEqual(encoded[64:67], b"abc")
        self.assertEqual(encoded[67:96], bytes(29))

    def test_an_array_carries_its_length(self) -> None:
        encoded = abi.encode(["uint64[]"], [[1, 2, 3]])
        self.assertEqual(len(encoded), 32 + 32 + 96)
        self.assertEqual(int.from_bytes(encoded[32:64], "big"), 3)

    def test_the_offsets_of_several_dynamic_values(self) -> None:
        encoded = abi.encode(["string", "uint64[]"], ["abc", [1]])
        # Two head words, then the tail: the string, then the array.
        self.assertEqual(int.from_bytes(encoded[:32], "big"), 64)
        self.assertEqual(int.from_bytes(encoded[32:64], "big"), 128)

    def test_a_value_that_does_not_fit_is_refused(self) -> None:
        with self.assertRaises(abi.AbiError):
            abi.encode(["uint8"], [256])
        with self.assertRaises(abi.AbiError):
            abi.encode(["uint64"], [-1])

    def test_an_unknown_type_is_refused(self) -> None:
        with self.assertRaises(abi.AbiError):
            abi.encode(["uint257"], [1])
        with self.assertRaises(abi.AbiError):
            abi.encode(["tuple"], [()])

    def test_a_reference_implementation_agrees_when_it_is_installed(self) -> None:
        try:
            from eth_abi import encode as reference
        except ImportError:
            self.skipTest("no reference implementation is installed")
        cases = [
            (["string", "string", "string", "string", "uint64"], ["a", "b" * 40, "c", "d", 7]),
            (["uint256", "uint64[]"], [1, [1, 2, 3]]),
            (
                ["uint256", "address[]", "uint32[]", "uint8[]", "uint64[]"],
                [1, ["0x" + "11" * 20], [500], [1], [1, 2, 3, 4, 5]],
            ),
            (["bool", "uint8", "uint64"], [True, 3, 99]),
        ]
        for types, values in cases:
            with self.subTest(types=types):
                self.assertEqual(abi.encode(types, values), reference(types, values))


class TestSelectors(unittest.TestCase):
    def test_the_selector_of_a_signature(self) -> None:
        # The selector of the canonical transfer function.
        self.assertEqual(
            abi.selector("transfer(address,uint256)").hex(), "a9059cbb"
        )

    def test_the_selector_of_the_check_function(self) -> None:
        self.assertEqual(
            abi.selector("check(uint256,address,uint256)").hex(), "f022a926"
        )


class TestDecoding(unittest.TestCase):
    def test_a_string_comes_back(self) -> None:
        encoded = abi.encode(["string"], ["execution index"])
        self.assertEqual(abi.decode_string(encoded), "execution index")

    def test_static_values_come_back(self) -> None:
        encoded = abi.encode(["uint64", "bool", "address"], [17, True, "0x" + "22" * 20])
        values = abi.decode_static(["uint64", "bool", "address"], encoded)
        self.assertEqual(values[0], 17)
        self.assertTrue(values[1])
        self.assertEqual(values[2], "0x" + "22" * 20)


if __name__ == "__main__":
    unittest.main()
