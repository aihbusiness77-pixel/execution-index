import unittest

from execution_index.keccak import event_topic, keccak256, selector


class TestKeccak(unittest.TestCase):
    def test_known_keccak256_digests(self) -> None:
        # These vectors distinguish Ethereum's Keccak padding from NIST SHA3.
        vectors = {
            b"": "0xc5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470",
            b"abc": "0x4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45",
            b"testing": "0x5f16f4c7f149ac4f9510d9cf8cf384038ad348b3bcdc01915f95de12df9d1b02",
        }
        for payload, expected in vectors.items():
            with self.subTest(payload=payload):
                self.assertEqual("0x" + keccak256(payload).hex(), expected)

    def test_known_function_selectors(self) -> None:
        # A selector error silently sends calls to the wrong contract, so the
        # canonical selectors are pinned independently of the project code.
        vectors = {
            "transfer(address,uint256)": "0xa9059cbb",
            "balanceOf(address)": "0x70a08231",
            "approve(address,uint256)": "0x095ea7b3",
            "decimals()": "0x313ce567",
            "token0()": "0x0dfe1681",
            "token1()": "0xd21220a7",
            "fee()": "0xddca3f43",
            "slot0()": "0x3850c7bd",
            "liquidity()": "0x1a686502",
            "tickSpacing()": "0xd0c93a7c",
            "factory()": "0xc45a0155",
            "getReserves()": "0x0902f1ac",
            "swap(address,bool,int256,uint160,bytes)": "0x128acb08",
        }
        for signature, expected in vectors.items():
            with self.subTest(signature=signature):
                self.assertEqual(selector(signature), expected)

    def test_uniswap_v3_swap_event_topic(self) -> None:
        # The topic is the primary filter used to retrieve Swap logs.
        self.assertEqual(
            event_topic("Swap(address,address,int256,int256,uint160,uint128,int24)"),
            "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67",
        )


if __name__ == "__main__":
    unittest.main()
