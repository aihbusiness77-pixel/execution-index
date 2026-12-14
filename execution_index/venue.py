"""Venue classification.

A swap transaction calls either a pool directly or a router. The router
address is inferred from the transaction destination, and the destination
registry lives in ``data/venues.json`` so that the labels are data, not
code, and can be audited and corrected without touching the collector.

Every entry in the registry carries the evidence that supports it: the
contract code size observed on Arbitrum One and the note describing how the
address was identified. An address that is not in the registry is not
guessed at. It is reported as ``unlabeled_router`` together with its
address, so the unclassified share of flow stays visible instead of being
hidden inside a generic bucket.

On Arbitrum One the flow is dominated by a small number of high volume
routers plus a long tail of one off executor contracts. The registry
therefore records named venues, and the metric reports the tail separately.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from typing import Any, Iterable


@dataclass(frozen=True)
class Venue:
    """One registered transaction destination."""

    address: str
    label: str
    protocol: str
    kind: str
    code_bytes: int = 0
    verification: str = ""

    @property
    def venue_class(self) -> str:
        """The slug used in the published metric tables."""
        return self.label.lower().replace(" ", "_").replace("-", "_")


class VenueRegistry:
    """A mapping from contract address to venue metadata."""

    def __init__(self, venues: Iterable[Venue] = ()) -> None:
        self._venues: dict[str, Venue] = {}
        for venue in venues:
            self._venues[venue.address.lower()] = venue

    def __len__(self) -> int:
        return len(self._venues)

    def __contains__(self, address: str) -> bool:
        return address.lower() in self._venues

    @property
    def venues(self) -> list[Venue]:
        return [self._venues[address] for address in sorted(self._venues)]

    def get(self, address: str | None) -> Venue | None:
        if not address:
            return None
        return self._venues.get(address.lower())

    def classify(self, to: str | None, pool_address: str | None = None) -> tuple[str, str | None]:
        """Return the venue class and the venue address for a transaction.

        ``pool_direct`` means the transaction called the pool itself.
        ``unlabeled_router`` means the destination is a contract that is not
        in the registry. The address is returned so that the flow can be
        grouped by address and the tail can be published.
        """
        if not to:
            return "unknown", None
        address = to.lower()
        if pool_address and address == pool_address.lower():
            return "pool_direct", address
        venue = self._venues.get(address)
        if venue:
            return venue.venue_class, address
        return "unlabeled_router", address

    # --- persistence ---------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        return {
            "network": "arbitrum-one",
            "chain_id": 42161,
            "venues": [asdict(venue) for venue in self.venues],
        }

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2, sort_keys=True)
            handle.write("\n")

    @classmethod
    def load(cls, path: str) -> "VenueRegistry":
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        venues = [Venue(**entry) for entry in payload.get("venues", [])]
        return cls(venues)


# Venues verified on Arbitrum One. The code size was read with eth_getCode
# and the identity was established from verified contract sources, from
# protocol deployment registries, or, where the operator is not public, from
# the behaviour of the contract itself. The last column says which of the
# three it was.
#
# Addresses that could not be attributed to a public protocol are kept in
# the registry under an explicit label rather than dropped. Their share of
# flow is part of the result.
VERIFIED_VENUES = (
    Venue(
        address="0x68b3465833fb72a70ecdf485e0e4c7bd8665fc45",
        label="Uniswap V3 SwapRouter02",
        protocol="uniswap",
        kind="router",
        code_bytes=24497,
        verification="verified contract source: SwapRouter02.sol",
    ),
    Venue(
        address="0xe592427a0aece92de3edee1f18e0157c05861564",
        label="Uniswap V3 SwapRouter",
        protocol="uniswap",
        kind="router",
        code_bytes=12070,
        verification="verified contract source: SwapRouter.sol",
    ),
    Venue(
        address="0xa51afafe0263b40edaef0df8781ea9aa03e381a3",
        label="Uniswap Universal Router",
        protocol="uniswap",
        kind="router",
        code_bytes=19499,
        verification="verified contract source: UniversalRouter.sol",
    ),
    Venue(
        address="0x2d01411773c8c24805306e89a41f7855c3c4fe65",
        label="Uniswap Universal Router deployment",
        protocol="uniswap",
        kind="router",
        code_bytes=24380,
        verification="bytecode contains the UniversalRouter marker",
    ),
    Venue(
        address="0x0f23ed5abfdd5c9dd73e9441ac6d78c9cb46fcb8",
        label="Uniswap Universal Router deployment",
        protocol="uniswap",
        kind="router",
        code_bytes=20468,
        verification="candidate: code present, marker not confirmed",
    ),
    Venue(
        address="0x111111125421ca6dc452d289314280a0f8842a65",
        label="1inch Aggregation Router V6",
        protocol="1inch",
        kind="aggregator",
        code_bytes=24294,
        verification="verified contract source: AggregationRouterV6.sol",
    ),
    Venue(
        address="0x1111111254eeb25477b68fb85ed929f73a960582",
        label="1inch Aggregation Router V5",
        protocol="1inch",
        kind="aggregator",
        code_bytes=22484,
        verification="verified contract source: AggregationRouterV5.sol",
    ),
    Venue(
        address="0x4752ba5dbc23f44d87826276bf6fd6b1c372ad24",
        label="Uniswap V2 Router02",
        protocol="uniswap",
        kind="router",
        code_bytes=17891,
        verification="verified contract source: UniswapV2Router02.sol",
    ),
    Venue(
        address="0xdef171fe48cf0115b1d80b88dc8eab59176fee57",
        label="ParaSwap Augustus Swapper",
        protocol="paraswap",
        kind="aggregator",
        code_bytes=9942,
        verification="verified contract source: AugustusSwapper.sol",
    ),
    Venue(
        address="0x9008d19f58aabd9ed0d60971565aa8510560ab41",
        label="CoW Protocol Settlement",
        protocol="cow_protocol",
        kind="settlement",
        code_bytes=16165,
        verification="verified contract source: GPv2Settlement.sol",
    ),
    Venue(
        address="0xc873fecbd354f5a56e00e710b90ef4201db2448d",
        label="Camelot Router",
        protocol="camelot",
        kind="router",
        code_bytes=14739,
        verification="verified contract source: CamelotRouter.sol",
    ),
    Venue(
        address="0x1b02da8cb0d097eb8d57a175b88c7d8b47997506",
        label="SushiSwap V2 Router",
        protocol="sushiswap",
        kind="router",
        code_bytes=17762,
        verification="verified contract source: UniswapV2Router02.sol",
    ),
    Venue(
        address="0x4cd00e387622c35bddb9b4c962c136462338bc31",
        label="Relay Depository",
        protocol="relay",
        kind="settlement",
        code_bytes=8628,
        verification="verified contract source: RelayDepository.sol",
    ),
    Venue(
        address="0x07964f135f276412b3182a3b2407b8dd45000000",
        label="Transit Swap Router V5",
        protocol="transit_finance",
        kind="router",
        code_bytes=24122,
        verification="verified contract source: TransitSwapRouterV5.sol",
    ),
    Venue(
        address="0xe511c986d053f519e555643d791bc150f1f88ad4",
        label="Revert Finance V3 Utils",
        protocol="revert_finance",
        kind="utility",
        code_bytes=20067,
        verification="verified contract source: V3Utils.sol",
    ),
    Venue(
        address="0x30443bdce585ac349f84dc089a46599b5bf21d36",
        label="Turbo Wallet",
        protocol="unknown",
        kind="utility",
        code_bytes=12455,
        verification="verified contract source: TurboWallet.sol, operator unknown",
    ),
    Venue(
        address="0x278d858f05b94576c1e6f73285886876ff6ef8d2",
        label="Unidentified Swap Proxy",
        protocol="unknown",
        kind="proxy",
        code_bytes=687,
        verification="verified contract source: OwnedProxy.sol, implementation not verified",
    ),
    Venue(
        address="0x93c30e6e09f698cfea99b09b5166ed90cfaedd17",
        label="Unidentified Direct Execution Contract",
        protocol="unknown",
        kind="executor",
        code_bytes=23506,
        verification="code present, direct swap execution confirmed, operator unknown",
    ),
    Venue(
        address="0xb3b30fc8caea8147a4e843646e50d93b01740485",
        label="Unidentified Private Swap Router",
        protocol="unknown",
        kind="router",
        code_bytes=16570,
        verification="code present, trader whitelist confirmed, operator unknown",
    ),
    Venue(
        address="0x00000000d4cee3e89907a84df07aea423a6dcade",
        label="Unidentified Pool Manager Executor",
        protocol="unknown",
        kind="executor",
        code_bytes=7981,
        verification="code present, routes through V3 pools and the V4 pool manager",
    ),
    Venue(
        address="0x96daa0b8a5499ea9323421ed0cda06b345caab73",
        label="Unidentified Uniswap V3 Adapter",
        protocol="unknown",
        kind="router",
        code_bytes=7792,
        verification="bytecode contains a UniswapV3 marker, operator unknown",
    ),
    Venue(
        address="0x4ede629216256eace56b32c620261da2360313d9",
        label="Unidentified Uniswap V3 Adapter",
        protocol="unknown",
        kind="router",
        code_bytes=4197,
        verification="code present, calls a Uniswap V3 router, operator unknown",
    ),
    Venue(
        address="0x1c04808ee9d755f7b3b2d7fe7933f4aec8d8ee0e",
        label="Unidentified Arbitrage Executor",
        protocol="unknown",
        kind="executor",
        code_bytes=11409,
        verification="code present, emits Arb and routes through three venues",
    ),
)


def default_registry() -> VenueRegistry:
    """Return the registry built from the verified on-chain venues."""
    return VenueRegistry(VERIFIED_VENUES)


def verify_venues(rpc: Any, candidates: list[str] | None = None) -> set[str]:
    """Return the subset of candidate addresses that contain contract code."""
    verified: set[str] = set()
    for address in candidates or [venue.address for venue in VERIFIED_VENUES]:
        try:
            code = rpc.get_code(address)
        except Exception:
            continue
        if code and code != "0x":
            verified.add(address.lower())
    return verified
