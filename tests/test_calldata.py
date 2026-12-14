import unittest

from execution_index import calldata
from execution_index.keccak import selector


TOKEN0 = "0x1111111111111111111111111111111111111111"
TOKEN1 = "0x2222222222222222222222222222222222222222"
OTHER_TOKEN0 = "0x3333333333333333333333333333333333333333"
OTHER_TOKEN1 = "0x4444444444444444444444444444444444444444"
RECIPIENT = "0x5555555555555555555555555555555555555555"


def encode_uint(value: int) -> str:
    return value.to_bytes(32, "big").hex()


def encode_address(address: str) -> str:
    return encode_uint(int(address, 16))


def encode_bytes(payload: bytes) -> str:
    encoded = len(payload).to_bytes(32, "big") + payload
    padding = (-len(payload)) % 32
    return (encoded + bytes(padding)).hex()


def encode_bytes_array(payloads: list[bytes]) -> str:
    encoded_payloads = [encode_bytes(payload) for payload in payloads]
    offset = 32 * len(payloads)
    offsets = []
    for encoded in encoded_payloads:
        offsets.append(offset)
        offset += len(encoded) // 2
    return (
        encode_uint(len(payloads))
        + "".join(encode_uint(value) for value in offsets)
        + "".join(encoded_payloads)
    )


def router02_calldata(amount_out_min: int) -> str:
    body = "".join(
        [
            encode_address(TOKEN0),
            encode_address(TOKEN1),
            encode_uint(500),
            encode_address(RECIPIENT),
            encode_uint(1_700_000_000),
            encode_uint(1_000_000),
            encode_uint(amount_out_min),
            encode_uint(0),
        ]
    )
    call_selector = selector(
        "exactInputSingle((address,address,uint24,address,uint256,uint256,uint256,uint160))"
    )
    return call_selector + body


def flat_router_calldata(amount_out_min: int) -> str:
    body = "".join(
        [
            encode_address(TOKEN0),
            encode_address(TOKEN1),
            encode_uint(500),
            encode_address(RECIPIENT),
            encode_uint(1_700_000_000),
            encode_uint(1_000_000),
            encode_uint(amount_out_min),
            encode_uint(0),
        ]
    )
    call_selector = selector(
        "exactInputSingle(address,address,uint24,address,uint256,uint256,uint256,uint160)"
    )
    return call_selector + body


def router02_without_deadline_calldata(amount_out_min: int) -> str:
    body = "".join(
        [
            encode_address(TOKEN0),
            encode_address(TOKEN1),
            encode_uint(500),
            encode_address(RECIPIENT),
            encode_uint(1_000_000),
            encode_uint(amount_out_min),
            encode_uint(0),
        ]
    )
    call_selector = selector(
        "exactInputSingle((address,address,uint24,address,uint256,uint256,uint160))"
    )
    return call_selector + body


def universal_router_calldata(amount_out_min: int) -> str:
    path = (
        bytes.fromhex(TOKEN0[2:])
        + bytes.fromhex(TOKEN1[2:])
        + (3000).to_bytes(3, "big")
    )
    path_tail = encode_bytes(path)
    exact_input_payload = (
        encode_uint(5 * 32)
        + encode_address(RECIPIENT)
        + encode_uint(1_000_000)
        + encode_uint(amount_out_min)
        + encode_uint(0)
        + path_tail
    )
    commands = encode_bytes(bytes([0x10]))
    inputs = encode_bytes_array([bytes.fromhex(exact_input_payload)])
    body = encode_uint(2 * 32) + encode_uint(4 * 32) + commands + inputs
    call_selector = selector("execute(bytes,bytes[])")
    return call_selector + body


class TestSelectorConstants(unittest.TestCase):
    def test_calldata_selectors_match_their_signatures(self) -> None:
        signatures = {
            "SELECTOR_V3_ROUTER_EXACT_INPUT_SINGLE": (
                "exactInputSingle(address,address,uint24,address,uint256,uint256,uint256,uint160)"
            ),
            "SELECTOR_V3_ROUTER02_EXACT_INPUT_SINGLE": (
                "exactInputSingle((address,address,uint24,address,uint256,uint256,uint256,uint160))"
            ),
            "SELECTOR_V3_ROUTER02_EXACT_INPUT_SINGLE_NO_DEADLINE": (
                "exactInputSingle((address,address,uint24,address,uint256,uint256,uint160))"
            ),
            "SELECTOR_V3_ROUTER_EXACT_OUTPUT_SINGLE": (
                "exactOutputSingle((address,address,uint24,address,uint256,uint256,uint256,uint160))"
            ),
            "SELECTOR_V3_ROUTER_EXACT_INPUT": (
                "exactInput(address[],address,uint256,uint256,uint256)"
            ),
            "SELECTOR_V3_ROUTER_EXACT_OUTPUT": (
                "exactOutput(address[],address,uint256,uint256,uint256)"
            ),
            "SELECTOR_UNIVERSAL_ROUTER_EXECUTE": "execute(bytes,bytes[])",
            "SELECTOR_UNIVERSAL_ROUTER_EXECUTE_DEADLINE": "execute(bytes,bytes[],uint256)",
            "SELECTOR_INCH_UNOSWAP": "unoswap(uint256,uint256,uint256,uint256)",
            "SELECTOR_INCH_SWAP": (
                "swap(address,(address,address,address,address,uint256,uint256,uint256),bytes,bytes)"
            ),
            "SELECTOR_V2_SWAP_EXACT_TOKENS_FOR_TOKENS": (
                "swapExactTokensForTokens(uint256,uint256,address[],address,uint256)"
            ),
            "SELECTOR_V2_SWAP_TOKENS_FOR_EXACT_TOKENS": (
                "swapTokensForExactTokens(uint256,uint256,address[],address,uint256)"
            ),
        }
        for constant_name, signature in signatures.items():
            with self.subTest(constant=constant_name):
                self.assertEqual(getattr(calldata, constant_name), selector(signature))


class TestV3RouterDecoding(unittest.TestCase):
    def test_router02_struct_form_recovers_the_minimum_output(self) -> None:
        amount_out_min = 987_654_321
        decoded = calldata.decode_limit(
            router02_calldata(amount_out_min), TOKEN0, TOKEN1
        )
        self.assertIsNotNone(decoded)
        self.assertEqual(decoded.amount_out_min_raw, amount_out_min)
        self.assertIn("router02", decoded.source.lower())

    def test_flat_router_form_is_recognised(self) -> None:
        amount_out_min = 123_456_789
        decoded = calldata.decode_limit(
            flat_router_calldata(amount_out_min), TOKEN0, TOKEN1
        )
        self.assertIsNotNone(decoded)
        self.assertEqual(decoded.amount_out_min_raw, amount_out_min)
        self.assertEqual(decoded.order_type, "exact_input")

    def test_router02_form_without_deadline_reads_minimum_from_word_five(self) -> None:
        amount_out_min = 555_000_000
        decoded = calldata.decode_limit(
            router02_without_deadline_calldata(amount_out_min), TOKEN0, TOKEN1
        )
        self.assertIsNotNone(decoded)
        self.assertEqual(decoded.amount_out_min_raw, amount_out_min)

    def test_tokens_that_do_not_match_the_pool_are_rejected(self) -> None:
        decoded = calldata.decode_limit(
            router02_calldata(100), OTHER_TOKEN0, OTHER_TOKEN1
        )
        self.assertIsNone(decoded)

    def test_unknown_selector_has_no_decoded_legs(self) -> None:
        decoded = calldata.decode_limit(
            "0xdeadbeef" + "00" * 32, TOKEN0, TOKEN1, profiles={}
        )
        # The singular decoder represents an unrecognised call by returning no
        # limit; equivalently, its list of decoded legs is empty.
        self.assertIsNone(decoded)


class TestUniversalRouterDecoding(unittest.TestCase):
    def test_exact_input_command_recovers_the_minimum_output(self) -> None:
        # The minimum is the fourth word of ExactInputParams. The third word
        # is amountIn. Reading the third word reports a bound that is many
        # orders of magnitude away from the one the trader set, which is the
        # kind of error that a coverage figure alone would hide.
        amount_out_min = 42_000_000_000
        decoded = calldata.decode_limit(
            universal_router_calldata(amount_out_min), TOKEN0, TOKEN1
        )
        self.assertIsNotNone(decoded)
        self.assertEqual(decoded.amount_out_min_raw, amount_out_min)
        self.assertIn("universal_router", decoded.source.lower())


class TestLimitValidation(unittest.TestCase):
    def test_sensible_bound_is_validated_against_the_realised_output(self) -> None:
        decoded = calldata.decode_limit(
            router02_calldata(90),
            TOKEN0,
            TOKEN1,
            realised_out=100,
        )
        self.assertIsNotNone(decoded)
        self.assertIs(decoded.validated, True)

    def test_bound_above_the_realised_output_is_not_validated(self) -> None:
        decoded = calldata.decode_limit(
            router02_calldata(110),
            TOKEN0,
            TOKEN1,
            realised_out=100,
        )
        self.assertIsNotNone(decoded)
        self.assertIs(decoded.validated, False)


if __name__ == "__main__":
    unittest.main()
