"""What does it cost to trade USDG on Arbitrum One?

USDG is Paxos's dollar stablecoin, and it is the unit the buildathon
prizes are paid in. It is also a pair that traders use: the deepest USDG
pool on Arbitrum One is the Camelot V3 USDG/USDC pool at 9 parts per
million, the cheapest fee tier in the frozen universe.

This script measures the execution quality of the USDG pairs with the same
method as the headline index: the reference price is the price the previous
swap in the same pool left behind, the realized price comes from the swap
event amounts, the fee is the one the pool charged at the block of the
swap, and the excess shortfall is the gross shortfall minus that fee. The
arithmetic is exact and is rounded once, at the end.

The pools are found by the token, not by name: every pool in the frozen
universe whose token0 or token1 is the USDG contract on Arbitrum One.
That is a rule, not a selection, and it is checked by the test suite.

The measurement is written here rather than taken from the published
summary, because the summary carries the market as a whole and this is a
question about one pair. The arithmetic is the arithmetic of
`execution_index.metrics`, line for line, and the test suite checks the
two against each other on the published rows.

The analysis is pinned to the windows it was first written against, so a
later publication does not move it under the reader's feet.

The command needs Python 3.11 and nothing else: no packages, no API keys,
no paid services, no gas, and no network access.

    python scripts/usdg_benchmark.py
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

# The USDG contract on Arbitrum One.
USDG_TOKEN = "0x004b506865409877c9fa29bfb1eba929984b9bbc"

# The same notional floor as the headline index.
FLOOR_USD = 100.0

# Where the benchmark is written, and where it is pinned.
OUTPUT = os.path.join(ROOT, "data", "derived", "usdg_benchmark.json")


def usdg_pools(universe: list[dict]) -> list[dict]:
    """The pools of the universe that trade USDG.

    The rule is the token address: a pool qualifies when USDG is one of
    its two tokens. The name of the pool is carried along for the reader,
    not used to decide anything.
    """
    found = []
    for pool in universe:
        tokens = {
            str(pool.get("token0", "")).lower(),
            str(pool.get("token1", "")).lower(),
        }
        if USDG_TOKEN in tokens:
            found.append(pool)
    return sorted(found, key=lambda pool: pool["address"])


def measure(swaps) -> list[dict]:
    """Measure every swap, exactly as the metric pipeline measures it.

    The reference price is the price the previous swap in the same pool
    left behind. The first swap of a pool has no reference and is not
    measured, which is the same rule the headline index applies.
    """
    rows: list[dict] = []
    state: dict[str, dict] = {}
    for swap in swaps:
        pool = swap.pool_address.lower()
        entry = state.get(pool)
        if entry is None:
            entry = {"last_sqrt": None, "block": -1}
            state[pool] = entry
        if entry["last_sqrt"] is None:
            entry["last_sqrt"] = swap.sqrt_price_x96
            continue

        reference = pool_price_from_sqrt(
            entry["last_sqrt"], swap.decimals0, swap.decimals1
        )
        realized = realized_price(
            swap.amount0, swap.amount1, swap.decimals0, swap.decimals1
        )
        gross = shortfall_bps(realized, reference, swap.direction)
        gross_num, gross_den = shortfall_exact(realized, reference, swap.direction)
        excess = gross - swap.fee_bps
        excess_num = gross_num * 100 - int(swap.fee_ppm) * gross_den
        excess_den = gross_den * 100

        rows.append(
            {
                "block_number": swap.block_number,
                "log_index": swap.log_index,
                "pool_address": pool,
                "fee_ppm": int(swap.fee_ppm),
                "notional_usd": swap.notional_usd,
                "shortfall_bps": round(gross, 4),
                "excess_bps": round(excess, 4),
                "_exact_gross": (gross_num, gross_den),
                "_exact_excess": (excess_num, excess_den),
            }
        )
        entry["last_sqrt"] = swap.sqrt_price_x96
    return rows


def exact_shares(rows: list[dict], key: str) -> dict[str, float]:
    """The share of swaps worse than each threshold, on the exact values.

    The count is made on the exact rational value, the same way the
    headline shares are counted, so a swap that is worse than a threshold
    by less than the last published digit is still counted.
    """
    counts: dict[int, int] = {}
    for row in rows:
        value = row.get(key)
        if value is None:
            continue
        num, den = value
        for threshold in metrics.SHORTHAND_THRESHOLDS_BPS:
            if num > threshold * den:
                counts[threshold] = counts.get(threshold, 0) + 1
    total = len(rows)
    if not total:
        return {}
    return {
        f"worse_than_{threshold}bps": round(100.0 * counts.get(threshold, 0) / total, 3)
        for threshold in metrics.SHORTHAND_THRESHOLDS_BPS
    }


def describe_rows(rows: list[dict]) -> dict:
    """The summary of one set of measured swaps."""
    if not rows:
        return {"n": 0}
    gross = [float(row["shortfall_bps"]) for row in rows]
    excess = [float(row["excess_bps"]) for row in rows]
    # The fee statistics are taken over the swaps themselves, not over the
    # distinct fee values: a pool that charges 9 or 12 parts per million
    # does not charge 12 to half of its swaps.
    fees = sorted(int(row["fee_ppm"]) for row in rows)
    distinct = sorted(set(fees))
    return {
        "n": len(rows),
        "median_gross_bps": metrics.percentile(gross, 0.50),
        "median_excess_bps": metrics.percentile(excess, 0.50),
        "p90_excess_bps": metrics.percentile(excess, 0.90),
        "p99_excess_bps": metrics.percentile(excess, 0.99),
        "max_excess_bps": round(max(excess), 4),
        "min_excess_bps": round(min(excess), 4),
        "mean_excess_bps": round(sum(excess) / len(excess), 4),
        "fee_ppm": {
            "min": distinct[0],
            "median": metrics.percentile(fees, 0.50),
            "max": distinct[-1],
            "distinct_values": len(distinct),
        },
        "threshold_shares_pct": exact_shares(rows, "_exact_excess"),
    }


def pinned_windows(summary: dict) -> tuple[str | None, list[str] | None]:
    """The windows this benchmark is frozen against.

    The first run pinned it to the windows of the publication it was
    written for. Every later run uses that pin, so the numbers do not move
    when the collector publishes a new window.
    """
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
        help="where to write the benchmark; the default is the committed file",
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
    pools = usdg_pools(universe)
    addresses = {pool["address"].lower() for pool in pools}
    if not addresses:
        print("no USDG pool in the frozen universe", file=sys.stderr)
        return 1

    fee_map = {pool["address"]: int(pool.get("fee_ppm", 0)) for pool in universe}
    swaps = (
        swap
        for swap in metrics.load_raw(
            None,
            fee_map=fee_map,
            archive_directory=args.archive,
            windows=windows,
        )
        if swap.pool_address.lower() in addresses
    )
    rows = measure(swaps)

    headline = [
        row
        for row in rows
        if row["notional_usd"] is not None and row["notional_usd"] >= FLOOR_USD
    ]
    below = len(rows) - len(headline)

    entries = []
    for pool in pools:
        address = pool["address"].lower()
        pool_rows = [row for row in rows if row["pool_address"] == address]
        pool_headline = [
            row
            for row in pool_rows
            if row["notional_usd"] is not None and row["notional_usd"] >= FLOOR_USD
        ]
        entries.append(
            {
                "address": address,
                "name": pool.get("name"),
                "protocol": pool.get("protocol"),
                "pair": [
                    symbol
                    for symbol in (pool.get("symbol0"), pool.get("symbol1"))
                    if symbol
                ],
                "variable_fee": bool(pool.get("variable_fee")),
                "reserve_in_usd": pool.get("reserve_in_usd"),
                "volume_usd_24h": pool.get("volume_usd_24h"),
                "every_swap": describe_rows(pool_rows),
                "headline": describe_rows(pool_headline),
            }
        )

    index_headline = int(published.get("M1", {}).get("swaps_above_floor") or 0)
    document = {
        "question": "what does it cost to trade USDG on Arbitrum One",
        "publication_label": label,
        "windows": windows,
        "usdg_token": {
            "address": USDG_TOKEN,
            "chain": "Arbitrum One",
            "symbol": "USDG",
            "issuer": "Paxos",
        },
        "definition": {
            "reference_price": "the price the previous swap in the same pool left behind",
            "realized_price": "the swap event amounts, as an exact integer ratio",
            "fee": "the fee the pool charged at the block of the swap, read on chain",
            "excess_shortfall": "the gross shortfall minus that disclosed fee",
            "floor_usd": FLOOR_USD,
            "arithmetic": "exact rational, rounded once at the end",
            "threshold_shares": "counted on the exact values, as in the headline",
        },
        "pools": entries,
        "combined": {
            "every_swap": describe_rows(rows),
            "headline": describe_rows(headline),
        },
        "share_of_the_headline_index": {
            "headline_swaps_in_the_index": index_headline,
            "usdg_headline_swaps": len(headline),
            "usdg_share_pct": round(100.0 * len(headline) / max(1, index_headline), 3),
            "usdg_swaps_below_the_floor": below,
        },
    }

    with open(args.output, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, indent=2, sort_keys=True)
        handle.write("\n")

    print(f"publication: {label}")
    print(f"USDG pools in the universe: {len(pools)}")
    for entry in entries:
        stats = entry["headline"]
        print(
            f"  {entry['name'] or entry['address']}: n={stats.get('n', 0):>5d} "
            f"median gross {stats.get('median_gross_bps', float('nan')):>8.4f} "
            f"median excess {stats.get('median_excess_bps', float('nan')):>8.4f} "
            f"p90 {stats.get('p90_excess_bps', float('nan')):>8.4f} "
            f"p99 {stats.get('p99_excess_bps', float('nan')):>8.4f}"
        )
    combined = document["combined"]["headline"]
    print(
        f"  combined: n={combined.get('n', 0):>5d} "
        f"median gross {combined.get('median_gross_bps', float('nan')):>8.4f} "
        f"median excess {combined.get('median_excess_bps', float('nan')):>8.4f}"
    )
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
