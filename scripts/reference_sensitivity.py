"""How much of the headline number is the reference price?

The closest published competitor to this project measures execution cost
against a minute oracle, and reports the median of the absolute per-fill
gap: 14.62 basis points for the Uniswap DEX baseline on Arbitrum. This
project measures against the price the previous swap in the same pool left
behind, and reports the median of the signed shortfall: 5.38 basis points.

The two are different quantities, and this script measures how much of the
difference the construction accounts for. It applies the oracle
construction to this project's own data, over the published windows, with
this project's own exact arithmetic:

    reference = previous swap in the same pool    (this project's method)
    reference = the pool price at the start of the minute the swap fell
                in, held still for the whole minute   (the oracle idea)

and reports both the signed median and the median of the absolute gap,
because the absolute gap is what the competitor publishes.

The answer matters for more than the comparison. The difference between
the two references is larger than the excess shortfall this project
measures, which is the strongest argument this project has for stating
its reference price explicitly and fixing it before the measurement.

The minute is approximated as a fixed number of blocks, which is Arbitrum
One's average block time. Three bucket sizes are reported, because the
point of the analysis is the direction and the size of the effect, and
both are stable across them.

The analysis is pinned to the windows it was first written against, so
that a later publication does not move it under the reader's feet.

The command needs Python 3.11 and nothing else: no packages, no API keys,
no paid services, no gas, and no network access.

    python scripts/reference_sensitivity.py
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from execution_index import dataset  # noqa: E402
from execution_index.decode import (  # noqa: E402
    pool_price_from_sqrt,
    realized_price,
    shortfall_bps,
)

# Arbitrum One produces a block about every 250 milliseconds, so 240 blocks
# is about a minute. The other two sizes are there to show that the result
# does not depend on the approximation.
BUCKET_SIZES = (120, 240, 360)

FLOOR_USD = 100.0

# Where the analysis is written, and where it is pinned.
OUTPUT = os.path.join(ROOT, "data", "derived", "reference_sensitivity.json")


def nearest_rank(values: list[float], fraction: float) -> float | None:
    """The value at index ceil(fraction * n) - 1 of the ascending values."""
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, math.ceil(fraction * len(ordered)) - 1)
    return ordered[index]


def describe(gaps: list[float]) -> dict:
    """The summary of one column of shortfalls."""
    absolute = [abs(gap) for gap in gaps]
    return {
        "n": len(gaps),
        "median_signed_bps": nearest_rank(gaps, 0.50),
        "p75_signed_bps": nearest_rank(gaps, 0.75),
        "p90_signed_bps": nearest_rank(gaps, 0.90),
        "median_absolute_bps": nearest_rank(absolute, 0.50),
    }


def load_pools(archive: str, windows: list[str] | None) -> dict[str, list[dict]]:
    """The published windows, grouped by pool and ordered by chain position."""
    pools: dict[str, list[dict]] = {}
    for record, _count in dataset.iter_ordered_records(None, archive, windows):
        pool = str(record["pool_address"]).lower()
        amount0 = int(record["amount0"])
        amount1 = int(record["amount1"])
        decimals0 = int(record["decimals0"])
        decimals1 = int(record["decimals1"])
        price_in = record.get("price_token_in_usd")
        if amount0 > 0:
            raw_in = abs(amount0)
            decimals_in = decimals0
        else:
            raw_in = abs(amount1)
            decimals_in = decimals1
        notional = None
        if price_in is not None:
            notional = (raw_in / (10 ** decimals_in)) * float(price_in)
        pools.setdefault(pool, []).append(
            {
                "block": int(record["block_number"]),
                "log": int(record["log_index"]),
                "sqrt": int(record["sqrt_price_x96"]),
                "decimals0": decimals0,
                "decimals1": decimals1,
                "amount0": amount0,
                "amount1": amount1,
                "direction": "token0_in" if amount0 > 0 else "token1_in",
                "notional_usd": notional,
                "protocol": str(record.get("pool_protocol", "unknown")),
            }
        )
    return pools


def pinned_windows(summary: dict) -> tuple[str | None, list[str] | None]:
    """The windows this analysis is frozen against.

    The first run pinned the analysis to the windows of the publication
    it was written for. Every later run uses that pin, so the numbers do
    not move when the collector publishes a new window: an analysis that
    moves under the reader's feet is not an analysis, it is a live number.

    A fresh checkout without the committed output falls back to the
    current publication's windows, and the first run then writes the pin.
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
        help="where to write the analysis; the default is the committed file",
    )
    args = parser.parse_args()

    parser_summary = os.path.join(ROOT, "data", "derived", "summary.json")
    parser_archive = os.path.join(ROOT, "data", "archive")
    output = args.output

    with open(parser_summary, "r", encoding="utf-8") as handle:
        published = json.load(handle)
    label, windows = pinned_windows(published)

    pools = load_pools(parser_archive, windows)
    swaps_total = sum(len(swaps) for swaps in pools.values())

    # The price each swap left behind, and the two references.
    for swaps in pools.values():
        swaps.sort(key=lambda swap: (swap["block"], swap["log"]))
        previous = None
        for swap in swaps:
            swap["after"] = pool_price_from_sqrt(
                swap["sqrt"], swap["decimals0"], swap["decimals1"]
            )
            swap["previous"] = previous
            previous = swap["after"]
        for size in BUCKET_SIZES:
            bucket = None
            frozen = None
            last = None
            for swap in swaps:
                current = swap["block"] // size
                if current != bucket:
                    bucket = current
                    frozen = last
                swap.setdefault("oracle", {})[size] = frozen
                last = swap["after"]

    sets = {
        "every swap": lambda swap: True,
        f"notional at least {FLOOR_USD:.0f} USD": lambda swap: (
            swap["notional_usd"] is not None and swap["notional_usd"] >= FLOOR_USD
        ),
        f"notional at least {FLOOR_USD:.0f} USD, Uniswap v3 pools": lambda swap: (
            swap["notional_usd"] is not None
            and swap["notional_usd"] >= FLOOR_USD
            and swap["protocol"] == "uniswap_v3"
        ),
        "every swap, Uniswap v3 pools": lambda swap: swap["protocol"] == "uniswap_v3",
    }

    results: dict[str, dict] = {}
    for name, keep in sets.items():
        previous_gaps: list[float] = []
        oracle_gaps: dict[int, list[float]] = {size: [] for size in BUCKET_SIZES}
        for swaps in pools.values():
            for swap in swaps:
                if not keep(swap):
                    continue
                realized = realized_price(
                    swap["amount0"],
                    swap["amount1"],
                    swap["decimals0"],
                    swap["decimals1"],
                )
                if swap["previous"] is not None:
                    previous_gaps.append(
                        shortfall_bps(realized, swap["previous"], swap["direction"])
                    )
                for size in BUCKET_SIZES:
                    oracle = swap["oracle"].get(size)
                    if oracle is None:
                        continue
                    oracle_gaps[size].append(
                        shortfall_bps(realized, oracle, swap["direction"])
                    )
        entry = {"previous swap in the same pool": describe(previous_gaps)}
        for size in BUCKET_SIZES:
            entry[f"the pool price at the start of a {size} block minute"] = describe(
                oracle_gaps[size]
            )
        results[name] = entry

    document = {
        "question": (
            "how much of the headline execution shortfall is the choice of "
            "reference price rather than the execution"
        ),
        "publication_label": label,
        "windows": windows,
        "pools": len(pools),
        "swaps_in_the_archive": swaps_total,
        "minute_approximation": {
            "block_time_assumption": "about 250 milliseconds on Arbitrum One",
            "bucket_sizes_in_blocks": list(BUCKET_SIZES),
            "note": (
                "the oracle used here is the pool's own price at the start of "
                "the minute, which is the most favourable version of a stale "
                "reference: it is the true price of that pair, where a "
                "market-wide time weighted oracle would also carry the "
                "dispersion of the wider market"
            ),
        },
        "sets": results,
    }

    with open(output, "w", encoding="utf-8") as handle:
        json.dump(document, handle, indent=2, sort_keys=True)
        handle.write("\n")

    print(f"publication: {label}")
    print(f"pools: {len(pools)}, swaps in the archive: {swaps_total}")
    for name, entry in results.items():
        print(f"\n{name}")
        for construction, values in entry.items():
            print(
                f"  {construction:46s} n={values['n']:>7d} "
                f"median signed {values['median_signed_bps']:>9.4f} "
                f"p75 {values['p75_signed_bps']:>9.4f} "
                f"median absolute {values['median_absolute_bps']:>9.4f}"
            )
    print(f"\nwrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
