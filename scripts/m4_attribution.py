"""How much of the ordering effect is really additive, measured exactly.

M4 reports the intra-block ordering effect: the part of a swap's cost that
comes from swaps that executed before it in the same block. It is computed
as a difference of two shortfalls,

    ordering = shortfall(realized, block start) - shortfall(realized, pre-swap mid)

which reads as if the cost split into "my own swap" plus "the swaps before
me". That reading is an approximation, because the two shortfalls are
multiplicative, not additive. Writing g for the swap's own shortfall against
the pre-swap mid and p for the price move from the block start to that mid,
both in the same signed units, the exact identity is

    shortfall(realized, block start) = g + p + g * p

The first term is the swap's own impact, the second is the ordering effect
on its own, and the third is the interaction: the ordering move applied on
top of the swap's own cost. The published proxy drops the interaction term.
This analysis measures it, exactly, for every headline swap.

Why it matters. If the interaction is small against the ordering effect, the
additive reading of M4 is justified and the proxy can be quoted as the
ordering cost. If it is not, then a swap that trades badly after a large
ordering move is charged to ordering twice, and the M4 number overstates
how much of the cost the earlier swaps caused.

The arithmetic is exact rationals from `execution_index.decode`, the same
primitives the pipeline uses, and the identity is checked exactly rather
than approximately: the residual of g + p + g*p against the block shortfall
is zero as a rational, and the file records that it is.

The output is pinned to the windows of the publication it was written
against, like the other dated analyses, so it does not move when the
collector publishes a new window.

Usage:
    python scripts/m4_attribution.py
    python scripts/m4_attribution.py --output data/derived/m4_attribution.json
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from fractions import Fraction

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from execution_index import dataset  # noqa: E402
from execution_index.decode import (  # noqa: E402
    pool_price_from_sqrt,
    realized_price,
    shortfall_bps,
    shortfall_exact,
)

OUTPUT = os.path.join(ROOT, "data", "derived", "m4_attribution.json")
SUMMARY = os.path.join(ROOT, "data", "derived", "summary.json")
ARCHIVE = os.path.join(ROOT, "data", "archive")

# The pre-registered notional floor, in USD.
FLOOR = 100.0


def exact_bps(realized: tuple[int, int], reference: tuple[int, int], direction: str) -> Fraction:
    """The shortfall in basis points as an exact rational."""
    numerator, denominator = shortfall_exact(realized, reference, direction)
    if denominator == 0:
        return Fraction(0)
    return Fraction(numerator, denominator)


def nearest_rank(values: list[float], fraction: float) -> float:
    if not values:
        raise ValueError("no values")
    ordered = sorted(values)
    return ordered[max(0, math.ceil(fraction * len(ordered)) - 1)]


def describe(values: list[float]) -> dict:
    if not values:
        return {"n": 0}
    ordered = sorted(values)
    return {
        "n": len(ordered),
        "median": round(nearest_rank(ordered, 0.50), 4),
        "p10": round(nearest_rank(ordered, 0.10), 4),
        "p90": round(nearest_rank(ordered, 0.90), 4),
        "p99": round(nearest_rank(ordered, 0.99), 4),
        "mean": round(sum(ordered) / len(ordered), 4),
        "min": round(ordered[0], 4),
        "max": round(ordered[-1], 4),
    }


def pinned_windows(summary: dict) -> tuple[str | None, list[str] | None]:
    """The windows this analysis is frozen against, once it has been written."""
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


def measure(windows: list[str] | None) -> dict:
    """Every headline swap, decomposed exactly.

    For each swap the three terms are computed independently: the own
    shortfall against the pre-swap mid, the pure ordering shortfall of
    that mid against the block-start price, and the interaction
    ``sign * own * ordering / 10_000``, which is the second-order product
    of the two relative moves written in basis point units. The identity
    ``block = own + ordering + interaction`` is then checked as an exact
    rational for every swap, so the decomposition is verified rather than
    defined by the check.
    """
    state: dict[str, dict] = {}
    swaps = 0
    first_in_block = 0
    identity_errors = 0
    own_values: list[float] = []
    pure_values: list[float] = []
    interaction_values: list[float] = []
    ordering_values: list[float] = []
    interaction_over_ordering: list[float] = []

    for record, _count in dataset.iter_ordered_records(None, ARCHIVE, windows):
        pool = str(record["pool_address"]).lower()
        block = int(record["block_number"])
        sqrt = int(record["sqrt_price_x96"])
        decimals0 = int(record["decimals0"])
        decimals1 = int(record["decimals1"])
        amount0 = int(record["amount0"])
        amount1 = int(record["amount1"])
        direction = "token0_in" if amount0 > 0 else "token1_in"

        price_in = record.get("price_token_in_usd")
        if amount0 > 0:
            raw_in, decimals_in = abs(amount0), decimals0
        else:
            raw_in, decimals_in = abs(amount1), decimals1
        notional = None
        if price_in is not None:
            notional = (raw_in / (10 ** decimals_in)) * float(price_in)

        pool_state = state.setdefault(pool, {"last": None, "block": None, "block_start": None})
        if pool_state["block"] != block:
            pool_state["block"] = block
            pool_state["block_start"] = pool_state["last"]
        pre = pool_state["last"]
        block_start = pool_state["block_start"]
        # The post-swap price becomes the next swap's pre-swap mid.
        pool_state["last"] = sqrt

        if pre is None or block_start is None or notional is None or notional < FLOOR:
            continue
        swaps += 1
        if block_start == pre:
            first_in_block += 1

        realized = realized_price(amount0, amount1, decimals0, decimals1)
        reference_pre = pool_price_from_sqrt(pre, decimals0, decimals1)
        reference_block = pool_price_from_sqrt(block_start, decimals0, decimals1)

        own = exact_bps(realized, reference_pre, direction)
        block_shortfall = exact_bps(realized, reference_block, direction)
        pure = exact_bps(reference_pre, reference_block, direction)
        sign = -1 if direction == "token0_in" else 1
        interaction = Fraction(sign) * own * pure / 10_000
        if block_shortfall != own + pure + interaction:
            identity_errors += 1

        own_values.append(float(own))
        pure_values.append(float(pure))
        interaction_values.append(float(interaction))
        # The published proxy: two rounded floats, subtracted.
        proxy = shortfall_bps(realized, reference_block, direction) - shortfall_bps(
            realized, reference_pre, direction
        )
        ordering_values.append(proxy)
        if proxy:
            interaction_over_ordering.append(abs(float(interaction)) / abs(proxy))

    magnitude = [abs(value) for value in interaction_values]
    count = len(magnitude)
    shares = {
        threshold: round(100.0 * sum(1 for value in magnitude if value > float(threshold)) / count, 3)
        for threshold in ("0.01", "0.1", "1.0")
    }
    return {
        "swaps": swaps,
        "first_in_block": first_in_block,
        "identity_errors": identity_errors,
        "own_bps": describe(own_values),
        "pure_ordering_bps": describe(pure_values),
        "interaction_bps": describe(interaction_values),
        "published_ordering_replayed_bps": describe(ordering_values),
        "interaction_over_ordering_abs": describe(interaction_over_ordering),
        "max_abs_interaction_bps": round(max(magnitude), 4),
        "share_of_swaps_with_abs_interaction_above_bps": shares,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=OUTPUT, help="where to write the analysis")
    args = parser.parse_args()

    with open(SUMMARY, "r", encoding="utf-8") as handle:
        summary = json.load(handle)
    label, windows = pinned_windows(summary)
    if not windows:
        raise SystemExit("the summary is not pinned to any window")

    result = measure(windows)
    interaction = result["interaction_bps"]
    pure = result["pure_ordering_bps"]
    published = summary.get("M4", {}).get("overall", {})

    document = {
        "definition": (
            "the exact decomposition of the intra-block ordering effect: "
            "block shortfall = own shortfall + pure ordering + interaction"
        ),
        "question": (
            "the published M4 ordering proxy is the difference of two shortfalls; "
            "how large is the interaction term it drops?"
        ),
        "publication_label": label,
        "windows": windows,
        "floor_usd": FLOOR,
        "swaps": result["swaps"],
        "first_in_block": result["first_in_block"],
        "identity_errors": result["identity_errors"],
        "own_bps": result["own_bps"],
        "pure_ordering_bps": pure,
        "interaction_bps": interaction,
        "published_ordering_replayed_bps": result["published_ordering_replayed_bps"],
        "summary_m4_overall": published,
        "interaction_over_ordering_abs": result["interaction_over_ordering_abs"],
        "max_abs_interaction_bps": result["max_abs_interaction_bps"],
        "share_of_swaps_with_abs_interaction_above_bps": result[
            "share_of_swaps_with_abs_interaction_above_bps"
        ],
        "conclusion": (
            f"the interaction term has median {interaction['median']:.4f} basis points "
            f"against a median pure ordering effect of {pure['median']:.4f}; "
            f"its 99th percentile is {interaction['p99']:.4f} and its largest magnitude "
            f"{result['max_abs_interaction_bps']:.4f}"
        ),
    }
    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    with open(args.output, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(f"wrote {args.output}")
    print(document["conclusion"])
    if result["identity_errors"]:
        print(f"{result['identity_errors']} swaps do not satisfy the identity", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
