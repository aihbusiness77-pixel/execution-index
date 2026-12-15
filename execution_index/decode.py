"""Decoding of Uniswap V3 Swap events and of router calldata.

All arithmetic uses integers. Prices are represented as scaled rationals
(``price_num / price_den``) so that no precision is lost to floating point.

The function selectors below were derived with the repository's own Keccak-256
implementation and are covered by the test suite. Every selector is a router
function, not a pool function: the minimum output that a trader asked for is
an argument of the router call, not of the pool call.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .keccak import event_topic, selector

# keccak256("Swap(address,address,int256,int256,uint160,uint128,int24)")
SWAP_TOPIC0 = event_topic("Swap(address,address,int256,int256,uint160,uint128,int24)")

Q96 = 1 << 96
Q192 = 1 << 192

# --- Router function selectors -------------------------------------------------
# Uniswap V3 SwapRouter (v1), flat argument list.
SELECTOR_V3_ROUTER_EXACT_INPUT_SINGLE = selector(
    "exactInputSingle(address,address,uint24,address,uint256,uint256,uint256,uint160)"
)
# Uniswap V3 SwapRouter02, struct argument list.
SELECTOR_V3_ROUTER02_EXACT_INPUT_SINGLE = selector(
    "exactInputSingle((address,address,uint24,address,uint256,uint256,uint256,uint160))"
)
# Uniswap Universal Router.
SELECTOR_UNIVERSAL_ROUTER_EXECUTE = selector("execute(bytes,bytes[])")
# Uniswap V3 pool level swap, used by direct pool calls.
SELECTOR_POOL_SWAP = selector("swap(address,bool,int256,uint160,bytes)")

# The minimum output of a single hop swap is the seventh 32 byte word of the
# flat Uniswap V3 exactInputSingle argument list:
#   tokenIn, tokenOut, fee, recipient, deadline, amountIn, amountOutMin,
#   sqrtPriceLimitX96
MIN_OUTPUT_WORD_INDEX = 6


def to_signed_int(hex_data: str) -> int:
    """Decode a two's complement signed integer from a 32 byte hex word."""
    raw = hex_data[2:] if hex_data.startswith("0x") else hex_data
    raw = raw.rjust(64, "0")
    value = int(raw, 16)
    bits = len(raw) * 4
    if bits and (value >> (bits - 1)) & 1:
        value -= 1 << bits
    return value


def word(data_hex: str, index: int) -> int:
    """Return the index-th 32 byte word of a hex data blob as an unsigned int."""
    raw = data_hex[2:] if data_hex.startswith("0x") else data_hex
    chunk = raw[index * 64 : (index + 1) * 64]
    if len(chunk) < 64:
        chunk = chunk.rjust(64, "0")
    return int(chunk, 16)


def address_word(data_hex: str, index: int) -> str:
    """Return the index-th 32 byte word of a hex blob as a lower case address."""
    raw = data_hex[2:] if data_hex.startswith("0x") else data_hex
    chunk = raw[index * 64 : (index + 1) * 64]
    if len(chunk) < 64:
        return "0x" + "0" * 40
    return "0x" + chunk[24:64].lower()


@dataclass(frozen=True)
class SwapEvent:
    block_number: int
    log_index: int
    tx_hash: str
    pool_address: str
    token0: str
    token1: str
    decimals0: int
    decimals1: int
    amount0: int
    amount1: int
    sqrt_price_x96: int
    liquidity: int
    tick: int

    @property
    def direction(self) -> str:
        """``token0_in`` when the pool received token0, otherwise ``token1_in``."""
        return "token0_in" if self.amount0 > 0 else "token1_in"

    @property
    def amount_in_raw(self) -> int:
        return abs(self.amount0) if self.amount0 > 0 else abs(self.amount1)

    @property
    def amount_out_raw(self) -> int:
        return abs(self.amount1) if self.amount0 > 0 else abs(self.amount0)

    @property
    def token_in(self) -> str:
        return self.token0 if self.amount0 > 0 else self.token1

    @property
    def token_out(self) -> str:
        return self.token1 if self.amount0 > 0 else self.token0


def decode_swap_log(
    log: dict[str, Any],
    token0: str,
    token1: str,
    decimals0: int,
    decimals1: int,
) -> SwapEvent:
    """Decode one Swap log into a :class:`SwapEvent`."""
    data = log["data"]
    return SwapEvent(
        block_number=int(log["blockNumber"], 16),
        log_index=int(log["logIndex"], 16),
        tx_hash=log["transactionHash"].lower(),
        pool_address=log["address"].lower(),
        token0=token0.lower(),
        token1=token1.lower(),
        decimals0=decimals0,
        decimals1=decimals1,
        amount0=to_signed_int(data[2:66]),
        amount1=to_signed_int(data[66:130]),
        sqrt_price_x96=int(data[130:194], 16),
        liquidity=int(data[194:258], 16),
        tick=to_signed_int(data[258:322]),
    )


def pool_price_from_sqrt(sqrt_price_x96: int, decimals0: int, decimals1: int) -> tuple[int, int]:
    """Convert a sqrt price into a human price of token1 per token0.

    Returns the price as an integer numerator and denominator so that all
    downstream comparisons stay exact.
    """
    numerator = sqrt_price_x96 * sqrt_price_x96 * (10 ** decimals0)
    denominator = Q192 * (10 ** decimals1)
    return numerator, denominator


def realized_price(amount0: int, amount1: int, decimals0: int, decimals1: int) -> tuple[int, int]:
    """Effective price actually obtained by a swap, token1 per token0."""
    a0 = abs(amount0)
    a1 = abs(amount1)
    numerator = a1 * (10 ** decimals0)
    denominator = a0 * (10 ** decimals1)
    return numerator, denominator


def shortfall_exact(
    realized: tuple[int, int], reference: tuple[int, int], direction: str
) -> tuple[int, int]:
    """The execution shortfall in basis points, as an exact rational.

    Returns the numerator and the denominator of the shortfall, so that a
    comparison against a threshold is made on the exact value rather than
    on a rounded one. A swap whose exact excess is 1.00004 basis points
    is worse than one basis point, even though the published value of
    1.0 is not.
    """
    r_num, r_den = realized
    f_num, f_den = reference
    if r_den == 0 or f_num == 0:
        return (0, 1)
    # ratio = (r_num / r_den) / (f_num / f_den); num / den is ratio - 1.
    num = r_num * f_den - f_num * r_den
    den = f_num * r_den
    if den == 0:
        return (0, 1)
    if direction == "token0_in":
        # The trader sold token0 and received token1, so a realized price
        # below the reference is worse.
        num = -num
    # The shortfall in basis points is num / den * 10_000.
    return (num * 10_000, den)


def shortfall_bps(
    realized: tuple[int, int], reference: tuple[int, int], direction: str
) -> float:
    """Execution shortfall in basis points against a reference price.

    Positive means the trader received a worse outcome than the reference.
    ``direction`` is ``token0_in`` or ``token1_in`` and flips the sign because
    the trader buys one side of the pair and sells the other.

    The arithmetic is exact. Both prices are ratios of integers, so the
    shortfall is a rational number of basis points. It is rounded exactly
    once, at the end, to four decimal places, with halves away from zero.

    The previous version truncated with floor division before applying the
    sign, which biased every shortfall downwards by up to 0.001 basis points
    and pushed one swap across the one basis point threshold. The defect was
    found by the independent reimplementation in `validation/`, and the
    method change log in `METHODOLOGY.md` records the fix.
    """
    num, den = shortfall_exact(realized, reference, direction)
    if den == 0:
        return 0.0
    # value_bps = num / den, rounded to four decimal places.
    scaled = num * 10_000
    if scaled >= 0:
        rounded = (2 * scaled + den) // (2 * den)
    else:
        rounded = -((2 * -scaled + den) // (2 * den))
    return rounded / 10_000


@dataclass(frozen=True)
class MinOutput:
    """A trader supplied minimum output, decoded from router calldata."""

    amount_out_min_raw: int
    token_out: str
    token_in: str
    source: str

    @property
    def is_zero(self) -> bool:
        """A zero minimum means the trader set no slippage bound at all."""
        return self.amount_out_min_raw == 0


def decode_min_output(tx_input: str, pool_token0: str, pool_token1: str) -> MinOutput | None:
    """Extract the trader's minimum output from a router call.

    The decoding itself lives in :mod:`execution_index.calldata`, which
    supports every router call shape whose layout is unambiguous. This
    wrapper keeps the older return shape for callers that only need the
    value and the token it refers to.
    """
    from .calldata import decode_min_output as _decode

    result = _decode(tx_input, pool_token0, pool_token1)
    if result is None:
        return None
    amount_out_min_raw, source = result
    token_in = pool_token0.lower()
    token_out = pool_token1.lower()
    return MinOutput(
        amount_out_min_raw=amount_out_min_raw,
        token_out=token_out,
        token_in=token_in,
        source=source,
    )
