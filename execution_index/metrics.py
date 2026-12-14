"""Metric computation.

Definitions live in ``docs/planning/METHODOLOGY.md`` and are pre-registered.
This module only implements them; it never chooses thresholds and never
changes a definition based on results.

Two shortfall views are produced for every swap:

* gross shortfall: the realized price against the pre-swap mid price. This
  contains the pool fee, because the Uniswap V3 Swap event reports the input
  amount inclusive of the fee that the pool retains.
* excess shortfall: gross shortfall minus the pool's disclosed fee tier. This
  is the cost that is not explained by the published fee, and it is the
  execution quality signal: price impact, intra-block ordering and any other
  adverse effect.

The fee tier is taken from the raw ``fee()`` value in parts per million and
is subtracted at full precision, so a 9 ppm tier contributes 0.09 basis
points rather than zero.
"""

from __future__ import annotations

import glob
import json
import math
import os
from dataclasses import dataclass
from typing import Any, Iterable

from . import dataset
from .decode import pool_price_from_sqrt, realized_price, shortfall_bps

# Pre-registered reporting thresholds, in basis points.
SHORTHAND_THRESHOLDS_BPS = (1, 5, 10, 50, 100)

# Pre-registered minimum notional for the headline metrics, in USD.
#
# Below one hundred US dollars the fee is rounded to whole token units, and
# the rounding is a large fraction of the traded amount. A swap that moves
# two units of an eight decimal token pays a fee of one unit, which is a
# fifty percent effective fee rather than the disclosed five basis points.
# That is a property of integer arithmetic, not of execution quality, so it
# would contaminate the metric.
#
# The floor is fixed before the final numbers are published and is applied
# identically to every pool and every venue. The unfiltered distribution is
# reported alongside it, so the effect of the floor is visible rather than
# hidden.
MIN_NOTIONAL_USD = 100.0

# Pre-registered notional buckets, in USD.
SIZE_BUCKETS = (
    ("under_100", 0.0, 100.0),
    ("100_1k", 100.0, 1_000.0),
    ("1k_10k", 1_000.0, 10_000.0),
    ("10k_100k", 10_000.0, 100_000.0),
    ("over_100k", 100_000.0, math.inf),
)


@dataclass
class Swap:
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
    fee_ppm: int = 0
    fee_source: str = "frozen"
    variable_fee: bool = False
    pool_protocol: str = ""
    tx_to: str | None = None
    tx_selector: str | None = None
    venue_class: str = "unknown"
    venue_address: str | None = None
    amount_out_min_raw: int | None = None
    amount_out_exact_raw: int | None = None
    min_output_source: str | None = None
    order_type: str | None = None
    limit_validated: bool | None = None
    price_token_in_usd: float | None = None

    @property
    def direction(self) -> str:
        return "token0_in" if self.amount0 > 0 else "token1_in"

    @property
    def token_in(self) -> str:
        return self.token0 if self.amount0 > 0 else self.token1

    @property
    def amount_in_raw(self) -> int:
        return abs(self.amount0) if self.amount0 > 0 else abs(self.amount1)

    @property
    def amount_out_raw(self) -> int:
        return abs(self.amount1) if self.amount0 > 0 else abs(self.amount0)

    @property
    def amount_in_human(self) -> float:
        decimals = self.decimals0 if self.amount0 > 0 else self.decimals1
        return self.amount_in_raw / (10 ** decimals)

    @property
    def fee_bps(self) -> float:
        """The fee tier in basis points.

        ``fee()`` returns parts per million, where 1e6 means 100 percent.
        One basis point is 1e-4 of the whole, so 100 parts per million is one
        basis point.
        """
        return self.fee_ppm / 100.0

    @property
    def notional_usd(self) -> float | None:
        if self.price_token_in_usd is None:
            return None
        return self.amount_in_human * self.price_token_in_usd


def load_raw(
    directory: str,
    fee_map: dict[str, int] | None = None,
    archive_directory: str | None = None,
    profiles: dict[str, Any] | None = None,
    windows: list[str] | None = None,
) -> list[Swap]:
    """Load every raw record from the dataset, de-duplicated.

    The dataset is the live directory plus the archive. The archive is the
    durable form and the repository is the database, so a fresh checkout
    that has the archive can rebuild every published number without
    asking the chain for anything.

    The ``windows`` argument restricts the load to the named windows. A
    published snapshot is pinned to the windows it was computed from, so
    it stays reproducible while the series keeps growing around it.

    The trader's output bound is decoded here rather than being stored in
    the raw record. The raw record keeps the transaction calldata, and the
    decoding is a function of that calldata and of the current profiles.
    Decoding at load time means the archive never has to be rewritten when
    the decoder improves, and the change shows up as a diff of the derived
    rows on the same block range, which is what the audit trail is for.
    """
    from .calldata import decode_limit, load_profiles

    fee_map = fee_map or {}
    if profiles is None:
        profiles = load_profiles()

    counts = dataset.transaction_counts(directory, archive_directory, windows)

    swaps: list[Swap] = []
    for record in dataset.latest_records(directory, archive_directory, windows):
        pool_address = record["pool_address"]
        fee_ppm = int(record.get("fee_ppm", fee_map.get(pool_address, 0)))

        amount_out_min_raw = record.get("amount_out_min_raw")
        amount_out_exact_raw = record.get("amount_out_exact_raw")
        min_output_source = record.get("min_output_source")
        order_type = record.get("order_type")
        limit_validated = record.get("limit_validated")

        calldata = record.get("tx_input")
        if calldata:
            amount0 = int(record["amount0"])
            amount1 = int(record["amount1"])
            realised = abs(amount1) if amount0 > 0 else abs(amount0)
            limit = decode_limit(
                calldata,
                record["token0"],
                record["token1"],
                fee_ppm,
                realised_out=realised,
                swaps_in_transaction=counts.get(str(record["tx_hash"]).lower(), 1),
                profiles=profiles,
            )
            if limit is not None:
                amount_out_min_raw = limit.amount_out_min_raw
                amount_out_exact_raw = limit.amount_out_exact_raw
                min_output_source = limit.source
                order_type = limit.order_type
                limit_validated = limit.validated

        swaps.append(
            Swap(
                block_number=int(record["block_number"]),
                log_index=int(record["log_index"]),
                tx_hash=record["tx_hash"],
                pool_address=pool_address,
                token0=record["token0"],
                token1=record["token1"],
                decimals0=int(record["decimals0"]),
                decimals1=int(record["decimals1"]),
                amount0=int(record["amount0"]),
                amount1=int(record["amount1"]),
                sqrt_price_x96=int(record["sqrt_price_x96"]),
                liquidity=int(record["liquidity"]),
                tick=int(record["tick"]),
                fee_ppm=fee_ppm,
                fee_source=record.get("fee_source", "frozen"),
                variable_fee=bool(record.get("variable_fee", False)),
                pool_protocol=record.get("pool_protocol", ""),
                tx_to=record.get("tx_to"),
                tx_selector=record.get("tx_selector"),
                venue_class=record.get("venue_class", "unknown"),
                venue_address=record.get("venue_address"),
                amount_out_min_raw=(
                    int(amount_out_min_raw) if amount_out_min_raw is not None else None
                ),
                amount_out_exact_raw=(
                    int(amount_out_exact_raw) if amount_out_exact_raw is not None else None
                ),
                min_output_source=min_output_source,
                order_type=order_type,
                limit_validated=limit_validated,
                price_token_in_usd=record.get("price_token_in_usd"),
            )
        )
    swaps.sort(key=lambda swap: (swap.block_number, swap.log_index))
    return swaps


def percentile(values: list[float], fraction: float) -> float:
    """Nearest-rank percentile on a sorted copy of the values."""
    if not values:
        return float("nan")
    ordered = sorted(values)
    index = max(0, math.ceil(fraction * len(ordered)) - 1)
    return ordered[index]


def describe(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"n": 0}
    ordered = sorted(values)
    return {
        "n": len(ordered),
        "median": round(percentile(ordered, 0.50), 4),
        "p10": round(percentile(ordered, 0.10), 4),
        "p90": round(percentile(ordered, 0.90), 4),
        "p99": round(percentile(ordered, 0.99), 4),
        "mean": round(sum(ordered) / len(ordered), 4),
        "min": round(ordered[0], 4),
        "max": round(ordered[-1], 4),
    }


def bucket_for(notional: float | None) -> str | None:
    if notional is None:
        return None
    for name, low, high in SIZE_BUCKETS:
        if low <= notional < high:
            return name
    return None


def threshold_shares(values: list[float]) -> dict[str, float]:
    if not values:
        return {}
    return {
        f"worse_than_{threshold}bps": round(
            100.0 * sum(1 for value in values if value > threshold) / len(values), 3
        )
        for threshold in SHORTHAND_THRESHOLDS_BPS
    }


def fee_sensitivity(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Bound the effect of the fees that could not be read on chain.

    For pools whose dynamic fee could not be read at the swap's own block,
    the nearest available reading was used. The effect of that choice is
    bounded here by recomputing the excess shortfall with every such pool
    at the lowest and at the highest fee it was observed to charge inside
    the window. The gap between the two results is the uncertainty that the
    approximation introduces.
    """
    ranges: dict[str, tuple[int, int]] = {}
    for row in rows:
        address = row["pool_address"]
        fee_ppm = int(row["fee_ppm"])
        low, high = ranges.get(address, (fee_ppm, fee_ppm))
        ranges[address] = (min(low, fee_ppm), max(high, fee_ppm))

    moving = {
        address: bounds for address, bounds in ranges.items() if bounds[0] != bounds[1]
    }
    if not moving:
        return {
            "pools_with_a_moving_fee": 0,
            "note": "no pool changed its fee inside the window",
        }

    low_values: list[float] = []
    high_values: list[float] = []
    for row in rows:
        address = row["pool_address"]
        bounds = moving.get(address)
        gross = row["shortfall_bps"]
        if bounds is None:
            low_values.append(row["excess_bps"])
            high_values.append(row["excess_bps"])
            continue
        low_values.append(gross - bounds[0] / 100.0)
        high_values.append(gross - bounds[1] / 100.0)

    base = [row["excess_bps"] for row in rows]
    return {
        "pools_with_a_moving_fee": len(moving),
        "fee_range_ppm": {
            address: list(bounds) for address, bounds in sorted(moving.items())
        },
        "observed": describe(base),
        "if_every_moving_pool_charged_its_lowest_fee": describe(low_values),
        "if_every_moving_pool_charged_its_highest_fee": describe(high_values),
        "median_shift_bps": {
            "lowest": round(
                percentile(low_values, 0.50) - percentile(base, 0.50), 4
            ),
            "highest": round(
                percentile(high_values, 0.50) - percentile(base, 0.50), 4
            ),
        },
    }


def compute(swaps: Iterable[Swap]) -> dict[str, Any]:
    """Compute M1 to M5 over a set of swaps."""
    swaps = list(swaps)
    by_pool: dict[str, list[Swap]] = {}
    for swap in swaps:
        by_pool.setdefault(swap.pool_address, []).append(swap)
    rows: list[dict[str, Any]] = []
    for pool_address, pool_swaps in by_pool.items():
        pool_swaps.sort(key=lambda item: (item.block_number, item.log_index))
        previous: Swap | None = None
        block_start: Swap | None = None
        previous_block: int | None = None
        for swap in pool_swaps:
            if previous_block is None or swap.block_number != previous_block:
                block_start = previous
                previous_block = swap.block_number
            if previous is not None:
                reference = pool_price_from_sqrt(
                    previous.sqrt_price_x96, swap.decimals0, swap.decimals1
                )
                realized = realized_price(
                    swap.amount0, swap.amount1, swap.decimals0, swap.decimals1
                )
                gross = shortfall_bps(realized, reference, swap.direction)
                if block_start is not None:
                    block_reference = pool_price_from_sqrt(
                        block_start.sqrt_price_x96, swap.decimals0, swap.decimals1
                    )
                    gross_vs_block = shortfall_bps(realized, block_reference, swap.direction)
                    ordering = gross_vs_block - gross
                else:
                    ordering = 0.0
                excess = gross - swap.fee_bps
                notional = swap.notional_usd
                rows.append(
                    {
                        "block_number": swap.block_number,
                        "log_index": swap.log_index,
                        "tx_hash": swap.tx_hash,
                        "pool_address": pool_address,
                        "pool_protocol": swap.pool_protocol,
                        "venue_class": swap.venue_class,
                        "venue_address": swap.venue_address,
                        "tx_selector": swap.tx_selector,
                        "direction": swap.direction,
                        "fee_ppm": swap.fee_ppm,
                        "fee_bps": swap.fee_bps,
                        "fee_source": swap.fee_source,
                        "variable_fee": swap.variable_fee,
                        "notional_usd": notional,
                        "size_bucket": bucket_for(notional),
                        "amount_in_raw": swap.amount_in_raw,
                        "amount_out_raw": swap.amount_out_raw,
                        "shortfall_bps": round(gross, 4),
                        "excess_bps": round(excess, 4),
                        "ordering_bps": round(ordering, 4),
                        "excess_impact_bps": round(excess - ordering, 4),
                        "limit_out_raw": swap.amount_out_min_raw,
                        "limit_out_exact_raw": swap.amount_out_exact_raw,
                        "order_type": swap.order_type,
                        "limit_validated": swap.limit_validated,
                        "limit_hit": (
                            None
                            if swap.amount_out_min_raw is None
                            else swap.amount_out_raw <= swap.amount_out_min_raw
                        ),
                        "price_token_in_usd": swap.price_token_in_usd,
                    }
                )
            previous = swap

    gross_values = [row["shortfall_bps"] for row in rows]
    excess_values = [row["excess_bps"] for row in rows]
    orderings = [row["ordering_bps"] for row in rows]
    impacts = [row["excess_impact_bps"] for row in rows]

    # The headline metrics use the pre-registered notional floor. Swaps below
    # the floor are kept in the published row table and are summarised
    # separately, so that the effect of the floor is visible.
    headline = [
        row
        for row in rows
        if row["notional_usd"] is not None and row["notional_usd"] >= MIN_NOTIONAL_USD
    ]
    below_floor = [
        row
        for row in rows
        if row["notional_usd"] is None or row["notional_usd"] < MIN_NOTIONAL_USD
    ]

    m1: dict[str, Any] = {
        "definition": "realized price against the pre-swap mid price",
        "gross_includes_pool_fee": True,
        "min_notional_usd": MIN_NOTIONAL_USD,
        "swaps_above_floor": len(headline),
        "swaps_below_floor": len(below_floor),
        "gross": describe([row["shortfall_bps"] for row in headline]),
        "gross_threshold_shares_pct": threshold_shares(
            [row["shortfall_bps"] for row in headline]
        ),
        "excess_beyond_disclosed_fee": describe([row["excess_bps"] for row in headline]),
        "excess_threshold_shares_pct": threshold_shares(
            [row["excess_bps"] for row in headline]
        ),
        "unfiltered_gross": describe(gross_values),
        "unfiltered_excess_beyond_disclosed_fee": describe(excess_values),
        "unfiltered_excess_threshold_shares_pct": threshold_shares(excess_values),
        "below_floor_excess": describe([row["excess_bps"] for row in below_floor]),
    }

    by_bucket: dict[str, Any] = {}
    for name, _low, _high in SIZE_BUCKETS:
        subset = [row["excess_bps"] for row in rows if row["size_bucket"] == name]
        gross_subset = [row["shortfall_bps"] for row in rows if row["size_bucket"] == name]
        if subset:
            by_bucket[name] = {
                "n": len(subset),
                "median_excess_bps": round(percentile(subset, 0.50), 4),
                "p90_excess_bps": round(percentile(subset, 0.90), 4),
                "p99_excess_bps": round(percentile(subset, 0.99), 4),
                "max_excess_bps": round(max(subset), 4),
                "median_gross_bps": round(percentile(gross_subset, 0.50), 4),
            }

    # --- M3: the trader's own protection -----------------------------------
    # A Uniswap V3 transaction reverts when the output falls below the
    # trader's minimum, so a successful trade can never violate its own
    # bound. Counting limit hits would therefore count nothing. What can be
    # measured is how much downside the trader's order accepted, and how
    # much of that allowance was actually used.
    decoded_order = [row for row in headline if row["order_type"] is not None]
    with_bound = [row for row in decoded_order if row["limit_out_raw"] is not None]
    unset_bound = [row for row in with_bound if row["limit_out_raw"] == 0]
    real_bound = [row for row in with_bound if row["limit_out_raw"] > 0]
    invalid_bounds = [row for row in real_bound if row["limit_validated"] is False]
    valid_bounds = [row for row in real_bound if row["limit_validated"] is not False]
    exact_output = [row for row in decoded_order if row["order_type"] == "exact_output"]

    headroom: list[float] = []
    exhausted = 0
    violated = 0
    for row in valid_bounds:
        floor = row["limit_out_raw"]
        realised = row["amount_out_raw"]
        if floor <= 0 or realised <= 0:
            continue
        room_bps = 10_000.0 * (realised - floor) / realised
        headroom.append(room_bps)
        if room_bps <= 1.0:
            exhausted += 1
        if realised < floor:
            violated += 1

    m3 = {
        "definition": "the trader's own output bound, recovered from router calldata",
        "coverage": {
            "swaps_with_recovered_order": len(decoded_order),
            "swaps_total": len(headline),
            "coverage_pct": round(100.0 * len(decoded_order) / len(headline), 3)
            if headline
            else 0.0,
        },
        "swaps_with_no_recoverable_bound": len(headline) - len(decoded_order),
        "unprotected_share_pct": round(100.0 * len(unset_bound) / len(decoded_order), 3)
        if decoded_order
        else None,
        "exact_output_share_pct": round(100.0 * len(exact_output) / len(decoded_order), 3)
        if decoded_order
        else None,
        "bounded_swaps": len(real_bound),
        "bounded_share_of_recovered_pct": round(
            100.0 * len(real_bound) / len(decoded_order), 3
        )
        if decoded_order
        else None,
        "validated_bounds": len(valid_bounds),
        "invalid_bounds": len(invalid_bounds),
        "violated_bounds": violated,
        "headroom_bps": describe(headroom),
        "headroom_exhausted": exhausted,
        "headroom_exhausted_pct": round(100.0 * exhausted / len(valid_bounds), 3)
        if valid_bounds
        else None,
        "excess_shortfall_of_exhausted_bps": describe(
            [row["excess_bps"] for row in valid_bounds if row["limit_out_raw"] and row["amount_out_raw"] and 10_000.0 * (row["amount_out_raw"] - row["limit_out_raw"]) / row["amount_out_raw"] <= 1.0]
        ),
    }

    by_venue: dict[str, Any] = {}
    for row in headline:
        by_venue.setdefault(row["venue_class"], []).append(row)

    # The unlabelled tail is reported address by address, because on Arbitrum
    # a large share of swaps arrive through executor contracts that are not
    # published routers. Lumping them into one row would hide the structure.
    unlabeled: dict[str, list[dict[str, Any]]] = {}
    for row in headline:
        if row["venue_class"] == "unlabeled_router":
            unlabeled.setdefault(row["venue_address"] or "(none)", []).append(row)

    m5 = {
        "definition": "execution shortfall grouped by transaction destination",
        "venues": {
            venue: {
                "n": len(items),
                "median_gross_bps": round(percentile([i["shortfall_bps"] for i in items], 0.50), 4),
                "median_excess_bps": round(percentile([i["excess_bps"] for i in items], 0.50), 4),
                "p90_excess_bps": round(percentile([i["excess_bps"] for i in items], 0.90), 4),
                "p99_excess_bps": round(percentile([i["excess_bps"] for i in items], 0.99), 4),
                "max_excess_bps": round(max(i["excess_bps"] for i in items), 4),
            }
            for venue, items in sorted(by_venue.items())
        },
        "distinct_destinations": len(
            {row["venue_address"] for row in headline if row["venue_address"]}
        ),
        "unlabeled_destinations": [
            {
                "address": address,
                "n": len(items),
                "selectors": sorted(
                    {item["tx_selector"] for item in items if item["tx_selector"]}
                )[:4],
                "median_excess_bps": round(
                    percentile([i["excess_bps"] for i in items], 0.50), 4
                ),
                "p90_excess_bps": round(percentile([i["excess_bps"] for i in items], 0.90), 4),
            }
            for address, items in sorted(
                unlabeled.items(), key=lambda item: -len(item[1])
            )[:25]
        ],
        "coverage": {
            "classified_pct": round(
                100.0
                * sum(
                    len(items)
                    for venue, items in by_venue.items()
                    if venue not in ("unlabeled_router", "unknown")
                )
                / len(headline),
                3,
            )
            if headline
            else 0.0,
            "known_venue_pct": round(
                100.0
                * sum(
                    len(items)
                    for venue, items in by_venue.items()
                    if venue not in ("unlabeled_router", "unknown", "pool_direct")
                )
                / len(headline),
                3,
            )
            if headline
            else 0.0,
            # The share of swaps that reached an unregistered destination.
            # The number of unlabelled addresses is a different quantity and
            # is reported separately: a hundred one off contracts and a
            # hundred swaps through a single contract are not the same
            # finding.
            "unlabeled_pct": round(
                100.0
                * sum(len(items) for items in unlabeled.values())
                / len(headline),
                3,
            )
            if headline
            else 0.0,
            "unlabeled_addresses": len(unlabeled),
            "unlabeled_destinations_shown": min(len(unlabeled), 25),
        },
    }

    headline_orderings = [row["ordering_bps"] for row in headline]
    headline_impacts = [row["excess_impact_bps"] for row in headline]
    blocks = [row["block_number"] for row in rows]
    return {
        "M1": m1,
        "M2": {
            "definition": "shortfall grouped by notional size bucket, excess beyond the disclosed fee",
            "buckets": by_bucket,
            "swaps_without_price": sum(1 for row in rows if row["notional_usd"] is None),
        },
        "M3": m3,
        "M4": {
            "definition": "share of the gross shortfall caused by earlier swaps in the same block",
            "overall": describe(headline_orderings),
            "adverse_share_above_5bps_pct": round(
                100.0 * sum(1 for value in headline_orderings if value > 5.0)
                / len(headline_orderings),
                3,
            )
            if headline_orderings
            else None,
            "excess_impact": describe(headline_impacts),
            "unfiltered_overall": describe(orderings),
            "unfiltered_excess_impact": describe(impacts),
        },
        "M5": m5,
        "coverage": {
            "swaps_measured": len(rows),
            "swaps_in_headline": len(headline),
            "swaps_below_floor": len(below_floor),
            "pools": len(by_pool),
            "first_block": min(blocks) if blocks else None,
            "last_block": max(blocks) if blocks else None,
            "distinct_transactions": len({row["tx_hash"] for row in rows}),
            "swaps_with_variable_fee": sum(1 for row in rows if row["variable_fee"]),
            "fee_provenance": {
                source: sum(1 for row in rows if row["fee_source"] == source)
                for source in sorted({row["fee_source"] for row in rows})
            },
            "pools_with_fee_read_on_chain": len(
                {row["pool_address"] for row in rows if row["fee_source"] == "on_chain"}
            ),
        },
        "fee_sensitivity": fee_sensitivity(rows),
        "_rows": rows,
    }
