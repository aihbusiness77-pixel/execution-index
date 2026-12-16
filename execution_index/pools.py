"""Pool universe construction and on-chain pool metadata.

The pool universe is part of the pre-registration: it is selected once, by a
documented rule, and frozen. Freezing it before the results are known is what
makes the selection defensible.

Fee tiers are read on chain as the raw ``fee()`` value, which is expressed in
parts per million (1e6 is 100 percent). The value is kept at full precision
because a 9 parts per million tier is 0.09 basis points and integer
truncation would report it as zero.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

from .rpc import (
    SELECTOR_DECIMALS,
    SELECTOR_FACTORY,
    SELECTOR_FEE,
    SELECTOR_TICK_SPACING,
    SELECTOR_TOKEN0,
    SELECTOR_TOKEN1,
    JsonRpc,
)

GECKOTERMINAL_POOLS = "https://api.geckoterminal.com/api/v2/networks/arbitrum/pools"
GECKOTERMINAL_TOKEN = "https://api.geckoterminal.com/api/v2/networks/arbitrum/tokens/{}"
ADDRESS_PATTERN = re.compile(r"^0x[0-9a-f]{40}$")

# Uniswap V3 factory. Used to confirm that a pool is a genuine concentrated
# liquidity pool with a constant fee tier.
UNISWAP_V3_FACTORY = "0x1f98431c8ad98523631ae4a59f267346ea31f984"

# Factories that are known to use a variable fee tier. For those pools the
# fee has to be sampled at collection time rather than read once.
VARIABLE_FEE_FACTORIES = {
    "0x88a60ee77392577c355c0acb2a8d476d5a4ec03a": "camelot_v3",
    "0x0bfbcf9fa4f9c56b0f40a671ad40e0805a091865": "sushiswap_v3",
    "0x1af415a1eba07a4986a52b6f2e7de7003d82231e": "ramses_v3",
}

# Well known Arbitrum One token addresses, used to label tokens.
TOKEN_SYMBOLS = {
    "0xaf88d065e77c8cc2239327c5edb3a432268e5831": "USDC",
    "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8": "USDC.e",
    "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9": "USDT",
    "0x82af49447d8a07e3bd95bd0d56f35241523fbab1": "WETH",
    "0x2f2a2543b76a4166549f7aab2e75bef0aefc5b0f": "WBTC",
    "0x912ce59144191c1204e64559fe8253a0e49e6548": "ARB",
    "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf": "cbBTC",
    "0xda10009cbd5d07dd0cecc66161fc93d7c9000da1": "DAI",
    "0x5425890298aed601595a70ab815c96711a31bc65": "ARB",
    # USDG, the Global Dollar, issued by Paxos. The two pools that trade it
    # were labelled with an empty symbol until it was added here.
    "0x004b506865409877c9fa29bfb1eba929984b9bbc": "USDG",
}


@dataclass
class Pool:
    address: str
    name: str
    dex: str
    volume_usd_24h: float
    reserve_in_usd: float
    token0: str
    token1: str
    decimals0: int
    decimals1: int
    fee_ppm: int
    group: str
    selection_rank: int
    factory: str = ""
    protocol: str = "uniswap_v3"
    variable_fee: bool = False
    symbol0: str = ""
    symbol1: str = ""

    @property
    def fee_bps(self) -> float:
        """The fee tier in basis points, at full precision.

        ``fee()`` returns parts per million, where 1e6 means 100 percent.
        One basis point is 1e-4 of the whole, so 100 parts per million is one
        basis point.
        """
        return self.fee_ppm / 100.0

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["fee_bps"] = self.fee_bps
        return payload


def http_json(url: str, timeout: int = 30, retries: int = 6, min_interval: float = 0.0) -> Any:
    """GET a JSON document, with a retry loop that respects rate limits."""
    last: Exception | None = None
    for attempt in range(retries):
        request = urllib.request.Request(url, headers={"User-Agent": "execution-index/0.1"})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode())
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code == 429:
                wait = float(exc.headers.get("Retry-After") or 0) or (10.0 * (attempt + 1))
                time.sleep(wait)
                continue
            break
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last = exc
            if min_interval:
                time.sleep(min_interval)
            continue
    raise RuntimeError(f"failed to fetch {url}: {last}")


def fetch_pool_pages(
    pages: int = 5,
    cache_path: str | None = None,
    cache_max_age_hours: int = 12,
) -> tuple[list[dict[str, Any]], int]:
    """Fetch several pages of the Arbitrum pool list from GeckoTerminal.

    Pools whose identifier is a 32 byte pool id rather than a contract address
    (Uniswap V4 style deployments) are counted and skipped: they cannot be
    queried by address, and their event layout differs. The skipped count is
    reported so that the coverage gap stays visible.

    The raw pages are cached on disk so that rebuilding the universe does not
    depend on the public API being available.
    """
    cache: dict[str, Any] = {}
    cache_fresh = False
    if cache_path and os.path.exists(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as handle:
                cache = json.load(handle)
            age = (
                datetime.now(timezone.utc) - datetime.fromisoformat(cache["fetched_at"])
            ).total_seconds() / 3600.0
            cache_fresh = age < cache_max_age_hours and len(cache.get("pages", {})) >= pages
        except Exception:
            cache = {}
            cache_fresh = False

    pools: list[dict[str, Any]] = []
    skipped_non_contract = 0
    cached_pages: dict[str, Any] = dict(cache.get("pages", {})) if cache_fresh else {}
    for page in range(1, pages + 1):
        key = str(page)
        if key in cached_pages:
            payload = cached_pages[key]
        else:
            payload = http_json(f"{GECKOTERMINAL_POOLS}?page={page}", min_interval=4.0)
            cached_pages[key] = payload
            if cache_path:
                os.makedirs(os.path.dirname(cache_path) or ".", exist_ok=True)
                with open(cache_path, "w", encoding="utf-8") as handle:
                    json.dump(
                        {
                            "fetched_at": datetime.now(timezone.utc).isoformat(),
                            "source": GECKOTERMINAL_POOLS,
                            "pages": cached_pages,
                        },
                        handle,
                    )
            time.sleep(4.0)
        for item in payload.get("data", []):
            attributes = item.get("attributes", {})
            address = str(item.get("id", "")).split("_")[-1].lower()
            if not ADDRESS_PATTERN.match(address):
                skipped_non_contract += 1
                continue
            pools.append(
                {
                    "address": address.lower(),
                    "name": attributes.get("name", ""),
                    "dex": (attributes.get("dex") or {}).get("name", ""),
                    "volume_usd_24h": float((attributes.get("volume_usd") or {}).get("h24") or 0.0),
                    "reserve_in_usd": float(attributes.get("reserve_in_usd") or 0.0),
                }
            )
    if cache_path and cached_pages:
        os.makedirs(os.path.dirname(cache_path) or ".", exist_ok=True)
        with open(cache_path, "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                    "source": GECKOTERMINAL_POOLS,
                    "pages": cached_pages,
                },
                handle,
            )
    return pools, skipped_non_contract


def pool_metadata(rpc: JsonRpc, address: str) -> dict[str, Any]:
    """Read token addresses, decimals, fee tier and factory directly on chain."""
    token0 = "0x" + rpc.eth_call(address, SELECTOR_TOKEN0)[-40:]
    token1 = "0x" + rpc.eth_call(address, SELECTOR_TOKEN1)[-40:]
    decimals0 = int(rpc.eth_call(token0, SELECTOR_DECIMALS), 16)
    decimals1 = int(rpc.eth_call(token1, SELECTOR_DECIMALS), 16)
    fee_ppm = int(rpc.eth_call(address, SELECTOR_FEE), 16)
    try:
        factory = "0x" + rpc.eth_call(address, SELECTOR_FACTORY)[-40:]
    except Exception:
        factory = ""
    return {
        "token0": token0.lower(),
        "token1": token1.lower(),
        "decimals0": decimals0,
        "decimals1": decimals1,
        "fee_ppm": fee_ppm,
        "factory": factory.lower(),
    }


def build_universe(
    rpc: JsonRpc,
    head_size: int = 50,
    tail_size: int = 10,
    pages: int = 5,
    min_reserve_usd: float = 50_000.0,
    cache_path: str | None = None,
) -> list[dict[str, Any]]:
    """Select the pool universe.

    Head group: the ``head_size`` pools with the highest 24 hour volume.
    Tail group: the ``tail_size`` pools with the lowest volume among pools
    that still hold at least ``min_reserve_usd`` of liquidity, excluding any
    pool already in the head group. The tail group exists because execution
    quality is expected to degrade there, and a benchmark that only covers the
    head of the market is not a benchmark of the market.
    """
    candidates, skipped = fetch_pool_pages(pages=pages, cache_path=cache_path)
    print(
        f"pool candidates: {len(candidates)} contract pools, "
        f"{skipped} non contract identifiers skipped"
    )
    candidates.sort(key=lambda item: item["volume_usd_24h"], reverse=True)
    head = candidates[:head_size]
    head_addresses = {pool["address"] for pool in head}

    remaining = [
        pool
        for pool in candidates[head_size:]
        if pool["reserve_in_usd"] >= min_reserve_usd and pool["address"] not in head_addresses
    ]
    remaining.sort(key=lambda item: item["volume_usd_24h"])
    tail = remaining[:tail_size]

    universe: list[dict[str, Any]] = []
    for group, group_pools in (("head", head), ("tail", tail)):
        for rank, pool in enumerate(group_pools, start=1):
            try:
                metadata = pool_metadata(rpc, pool["address"])
            except Exception as exc:  # a pool that cannot be read is skipped and reported
                print(f"skip {pool['address']} {pool['name']}: {exc}")
                continue
            factory = metadata["factory"]
            variable_fee = factory in VARIABLE_FEE_FACTORIES
            protocol = (
                VARIABLE_FEE_FACTORIES.get(factory)
                if variable_fee
                else ("uniswap_v3" if factory == UNISWAP_V3_FACTORY else "v3_like")
            )
            universe.append(
                Pool(
                    address=pool["address"],
                    name=pool["name"],
                    dex=pool["dex"],
                    volume_usd_24h=pool["volume_usd_24h"],
                    reserve_in_usd=pool["reserve_in_usd"],
                    token0=metadata["token0"],
                    token1=metadata["token1"],
                    decimals0=metadata["decimals0"],
                    decimals1=metadata["decimals1"],
                    fee_ppm=metadata["fee_ppm"],
                    group=group,
                    selection_rank=rank,
                    factory=factory,
                    protocol=protocol,
                    variable_fee=variable_fee,
                    symbol0=TOKEN_SYMBOLS.get(metadata["token0"], ""),
                    symbol1=TOKEN_SYMBOLS.get(metadata["token1"], ""),
                ).to_dict()
            )
    return universe


def load_universe(path: str) -> list[dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    return payload["pools"]


def fetch_token_prices(rpc: JsonRpc, universe: list[dict[str, Any]]) -> dict[str, float]:
    """USD prices for the tokens in the universe, fetched from GeckoTerminal.

    The ``tokens/{address}`` endpoint carries ``price_usd``. The
    ``tokens/{address}/info`` endpoint does not, and using it silently
    produced an empty price map.
    """
    addresses: list[str] = []
    for pool in universe:
        for token in (pool["token0"], pool["token1"]):
            if token not in addresses:
                addresses.append(token)
    prices: dict[str, float] = {}
    for token in addresses:
        try:
            payload = http_json(GECKOTERMINAL_TOKEN.format(token))
            price = float(payload["data"]["attributes"].get("price_usd") or 0.0)
            if price > 0:
                prices[token.lower()] = price
        except Exception as exc:
            print(f"price unavailable for {token}: {exc}")
        time.sleep(0.25)
    return prices
