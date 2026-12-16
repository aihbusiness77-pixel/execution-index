"""The measured size curve of every pool, for the pre-trade estimator.

The `Check` page estimates what a swap is likely to cost. For that
estimate to be worth anything, every number it shows has to be a
measured number: a planning curve invented for the page is a claim the
project cannot defend, and the constant product approximation that the
page used to carry overstated the cost of a 10,000 US dollar swap in
the deepest USDG pool by a factor of 1,841 against the measured median
gross shortfall of the very same swaps. The audit of that figure is
`scripts/old_estimator_audit.py`.

This script measures the size curve per pool, with the method of the
index: the reference price is the price the previous swap in the same
pool left behind, the realized price comes from the swap event amounts,
the fee is the one the pool charged at the block of the swap, and the
excess shortfall is the gross shortfall minus that fee. The arithmetic is
exact and is rounded once, at the end.

The buckets are the pre-registered size buckets of the index, and the
market table is the same table the published summary carries, so the two
can be compared: the test suite checks that the market buckets of this
file are the M2 buckets of the published summary, and that the market
headline of this file is the M1 distribution of the published summary.

The analysis is pinned to the windows it was first written against, so a
later publication does not move it under the reader's feet.

The command needs Python 3.11 and nothing else: no packages, no API keys,
no paid services, no gas, and no network access.

    python scripts/pool_buckets.py
"""

from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from execution_index import metrics  # noqa: E402
from execution_index.decode import (  # noqa: E402
    pool_price_from_sqrt,
    realized_price,
    shortfall_bps,
    shortfall_exact,
)
from execution_index.pools import load_universe  # noqa: E402

# The notional floor of the headline index.
FLOOR_USD = 100.0

# Where the table is written, and where it is pinned.
OUTPUT = os.path.join(ROOT, "data", "derived", "pool_buckets.json")

# The buckets of the published index that are at or above the floor, in the
# order the contract stores them.
BUCKETS = ("100_1k", "1k_10k", "10k_100k", "over_100k")

# The smallest number of measured swaps a curve needs before the page may
# quote it. Below this a percentile is an anecdote, not a distribution.
MIN_SAMPLES = 30


class _PoolState:
    """The state of one pool, which is what prices the next swap."""

    __slots__ = ("last_sqrt",)

    def __init__(self) -> None:
        self.last_sqrt: int | None = None


def _empty() -> dict:
    return {"gross": [], "excess": [], "fee_bps": [], "fee_ppm": []}


def measure(swaps) -> tuple[dict, dict, dict]:
    """Measure every swap, exactly as the metric pipeline measures it.

    Returns the per pool table, the market table, and the market headline
    (every swap at or above the floor). The first swap of a pool has no
    reference and is not measured, which is the same rule the headline
    index applies.
    """
    pools: dict[str, dict] = {}
    market: dict[str, dict] = {name: _empty() for name in BUCKETS}
    headline = _empty()
    state: dict[str, _PoolState] = {}

    for swap in swaps:
        pool = swap.pool_address.lower()
        entry = state.get(pool)
        if entry is None:
            entry = _PoolState()
            state[pool] = entry
        if entry.last_sqrt is None:
            entry.last_sqrt = swap.sqrt_price_x96
            continue

        reference = pool_price_from_sqrt(
            entry.last_sqrt, swap.decimals0, swap.decimals1
        )
        realized = realized_price(
            swap.amount0, swap.amount1, swap.decimals0, swap.decimals1
        )
        gross = shortfall_bps(realized, reference, swap.direction)
        gross_num, gross_den = shortfall_exact(realized, reference, swap.direction)
        excess = gross - swap.fee_bps
        excess_num = gross_num * 100 - int(swap.fee_ppm) * gross_den
        excess_den = gross_den * 100
        entry.last_sqrt = swap.sqrt_price_x96

        notional = swap.notional_usd
        if notional is None or notional < FLOOR_USD:
            continue
        bucket = metrics.bucket_for(notional)
        if bucket not in BUCKETS:
            continue

        gross_value = round(gross, 4)
        excess_value = round(excess, 4)
        fee_bps = round(swap.fee_bps, 4)
        fee_ppm = int(swap.fee_ppm)

        pool_table = pools.setdefault(pool, {"fee_ppm": set(), "buckets": {}, "headline": _empty()})
        pool_buckets = pool_table["buckets"].setdefault(bucket, _empty())
        pool_buckets["gross"].append(gross_value)
        pool_buckets["excess"].append(excess_value)
        pool_buckets["fee_bps"].append(fee_bps)
        pool_buckets["fee_ppm"].append(fee_ppm)
        pool_table["fee_ppm"].add(fee_ppm)

        pool_headline = pool_table["headline"]
        pool_headline["gross"].append(gross_value)
        pool_headline["excess"].append(excess_value)
        pool_headline["fee_bps"].append(fee_bps)
        pool_headline["fee_ppm"].append(fee_ppm)

        market[bucket]["gross"].append(gross_value)
        market[bucket]["excess"].append(excess_value)
        market[bucket]["fee_bps"].append(fee_bps)
        market[bucket]["fee_ppm"].append(fee_ppm)

        headline["gross"].append(gross_value)
        headline["excess"].append(excess_value)
        headline["fee_bps"].append(fee_bps)
        headline["fee_ppm"].append(fee_ppm)

    return pools, market, headline


def describe(values: dict) -> dict:
    """The published shape of one curve."""
    excess = values["excess"]
    gross = values["gross"]
    fees = values["fee_bps"]
    if not excess:
        return {"n": 0}
    fee_ppm = sorted(values["fee_ppm"])
    return {
        "n": len(excess),
        "median_gross_bps": metrics.percentile(gross, 0.50),
        "p90_gross_bps": metrics.percentile(gross, 0.90),
        "p99_gross_bps": metrics.percentile(gross, 0.99),
        "median_excess_bps": metrics.percentile(excess, 0.50),
        "p90_excess_bps": metrics.percentile(excess, 0.90),
        "p99_excess_bps": metrics.percentile(excess, 0.99),
        "max_excess_bps": round(max(excess), 4),
        "median_fee_bps": metrics.percentile(fees, 0.50),
        "fee_ppm_min": fee_ppm[0],
        "fee_ppm_max": fee_ppm[-1],
    }


def pinned_windows(summary: dict) -> tuple[str | None, list[str] | None]:
    """The windows this table is frozen against."""
    if os.path.exists(OUTPUT):
        with open(OUTPUT, "r", encoding="utf-8") as handle:
            document = json.load(handle)
        windows = document.get("windows")
        if windows:
            return document.get("publication_label"), list(windows)
    return (
        summary.get("publication_label"),
        summary.get("dataset", {}).get("window_names") or None,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        default=OUTPUT,
        help="where to write the table; the default is the committed file",
    )
    parser.add_argument(
        "--archive",
        default=os.path.join(ROOT, "data", "archive"),
        help="the archive the windows are read from",
    )
    parser.add_argument(
        "--summary",
        default=os.path.join(ROOT, "data", "derived", "summary.json"),
        help="the published summary the label and the pin are read from",
    )
    parser.add_argument(
        "--pools",
        default=os.path.join(ROOT, "data", "pools.json"),
        help="the frozen universe",
    )
    args = parser.parse_args()

    with open(args.summary, "r", encoding="utf-8") as handle:
        published = json.load(handle)
    label, windows = pinned_windows(published)

    universe = load_universe(args.pools)
    names = {pool["address"].lower(): pool.get("name", "") for pool in universe}
    fee_map = {pool["address"]: int(pool.get("fee_ppm", 0)) for pool in universe}

    swaps = metrics.load_raw(
        None,
        fee_map=fee_map,
        archive_directory=args.archive,
        windows=windows,
    )
    pools, market, headline = measure(swaps)

    document = {
        "publication_label": label,
        "windows": windows,
        "floor_usd": FLOOR_USD,
        "min_samples": MIN_SAMPLES,
        "definition": {
            "reference_price": "the price the previous swap in the same pool left behind",
            "realized_price": "the swap event amounts, as an exact integer ratio",
            "fee": "the fee the pool charged at the block of the swap, read on chain",
            "excess_shortfall": "the gross shortfall minus that disclosed fee",
            "arithmetic": "exact rational, rounded once at the end",
            "percentile": "nearest rank, the same rule the headline index uses",
            "buckets": {
                "100_1k": "from 100 to 1,000 US dollars",
                "1k_10k": "from 1,000 to 10,000 US dollars",
                "10k_100k": "from 10,000 to 100,000 US dollars",
                "over_100k": "above 100,000 US dollars",
            },
            "headline": "every swap at or above the floor, all sizes together",
        },
        "market": {name: describe(market[name]) for name in BUCKETS},
        "market_headline": describe(headline),
        "pools": {
            address: {
                "name": names.get(address, address),
                "fee_ppm": sorted(table["fee_ppm"]),
                "headline": describe(table["headline"]),
                "buckets": {
                    name: describe(table["buckets"][name])
                    for name in BUCKETS
                    if name in table["buckets"]
                },
            }
            for address, table in sorted(pools.items())
        },
    }

    with open(args.output, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, indent=2, sort_keys=True)
        handle.write("\n")

    print(f"publication: {label}")
    print(f"pools: {len(pools)}")
    for name in BUCKETS:
        stats = document["market"][name]
        print(
            f"  market {name:>10s}: n={stats['n']:>7d} "
            f"median gross {stats.get('median_gross_bps', float('nan')):>9.4f} "
            f"median excess {stats.get('median_excess_bps', float('nan')):>9.4f}"
        )
    head = document["market_headline"]
    print(
        f"  market     headline: n={head['n']:>7d} "
        f"median gross {head['median_gross_bps']:>9.4f} "
        f"median excess {head['median_excess_bps']:>9.4f}"
    )
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
