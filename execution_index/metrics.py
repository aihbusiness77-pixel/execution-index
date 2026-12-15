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

import bisect
import glob
import json
import lzma
import math
import os
from array import array
from dataclasses import dataclass, field
from typing import Any, Iterable, Iterator

from . import dataset
from .decode import (
    pool_price_from_sqrt,
    realized_price,
    shortfall_bps,
    shortfall_exact,
)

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
) -> Iterator[Swap]:
    """Stream every raw record from the dataset, de-duplicated.

    The dataset is the live directory plus the archive. The archive is the
    durable form and the repository is the database, so a fresh checkout
    that has the archive can rebuild every published number without
    asking the chain for anything.

    The ``windows`` argument restricts the load to the named windows. A
    published snapshot is pinned to the windows it was computed from, so
    it stays reproducible while the series keeps growing around it.

    The records are yielded in ascending block and log order, one at a
    time. Nothing but the window that is being read is held in memory, so
    the reader works on a series of any length. The metric computation
    needs that order: the reference price of a swap is the previous swap
    in the same pool, and the transactions of a block are contiguous.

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

    for record, swaps_in_transaction in dataset.iter_ordered_records(
        directory, archive_directory, windows
    ):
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
                swaps_in_transaction=swaps_in_transaction,
                profiles=profiles,
            )
            if limit is not None:
                amount_out_min_raw = limit.amount_out_min_raw
                amount_out_exact_raw = limit.amount_out_exact_raw
                min_output_source = limit.source
                order_type = limit.order_type
                limit_validated = limit.validated

        yield swap_from_record(
            record,
            swaps_in_transaction=swaps_in_transaction,
            fee_map=fee_map,
            profiles=profiles,
        )


def swap_from_record(
    record: dict[str, Any],
    swaps_in_transaction: int = 1,
    fee_map: dict[str, int] | None = None,
    profiles: dict[str, Any] | None = None,
) -> Swap:
    """One raw record, read as a swap.

    The integer amounts are read as integers. The collector writes them
    as decimal strings, because a JSON number has no integer type and a
    parser that maps it to a double loses the last digits of a large
    amount, and the windows that were collected before that change hold
    them as numbers. Both are read here, so the archive is one series.
    """
    from .calldata import decode_limit, load_profiles

    fee_map = fee_map or {}
    if profiles is None:
        profiles = load_profiles()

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
            swaps_in_transaction=swaps_in_transaction,
            profiles=profiles,
        )
        if limit is not None:
            amount_out_min_raw = limit.amount_out_min_raw
            amount_out_exact_raw = limit.amount_out_exact_raw
            min_output_source = limit.source
            order_type = limit.order_type
            limit_validated = limit.validated

    return Swap(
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


def percentile(values: list[float], fraction: float) -> float:
    """Nearest-rank percentile on a sorted copy of the values."""
    if not values:
        return float("nan")
    ordered = sorted(values)
    index = max(0, math.ceil(fraction * len(ordered)) - 1)
    return ordered[index]


def percentile_ordered(ordered: list[float], fraction: float) -> float:
    """Nearest-rank percentile of a collection that is already sorted."""
    if not ordered:
        return float("nan")
    index = max(0, math.ceil(fraction * len(ordered)) - 1)
    return ordered[index]


def describe_ordered(ordered: list[float]) -> dict[str, Any]:
    """The summary statistics of a collection that is already sorted."""
    if not ordered:
        return {"n": 0}
    count = len(ordered)
    return {
        "n": count,
        "median": round(percentile_ordered(ordered, 0.50), 4),
        "p10": round(percentile_ordered(ordered, 0.10), 4),
        "p90": round(percentile_ordered(ordered, 0.90), 4),
        "p99": round(percentile_ordered(ordered, 0.99), 4),
        "mean": round(sum(ordered) / count, 4),
        "min": round(ordered[0], 4),
        "max": round(ordered[-1], 4),
    }


def describe(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"n": 0}
    return describe_ordered(sorted(values))


def describe_column(values: array) -> dict[str, Any]:
    """The summary statistics of a column that is held in compact storage.

    The column is sorted once, in the same way and in the same order as the
    list based version, so the two produce identical numbers.
    """
    if not len(values):
        return {"n": 0}
    return describe_ordered(sorted(values))


def bucket_for(notional: float | None) -> str | None:
    if notional is None:
        return None
    for name, low, high in SIZE_BUCKETS:
        if low <= notional < high:
            return name
    return None


def threshold_shares_ordered(ordered: list[float]) -> dict[str, float]:
    """The share of values worse than each threshold, for a sorted list."""
    if not ordered:
        return {}
    count = len(ordered)
    return {
        f"worse_than_{threshold}bps": round(
            100.0 * (count - bisect.bisect_right(ordered, threshold)) / count, 3
        )
        for threshold in SHORTHAND_THRESHOLDS_BPS
    }


def threshold_shares(values: list[float]) -> dict[str, float]:
    if not values:
        return {}
    return threshold_shares_ordered(sorted(values))


def threshold_shares_column(values: array) -> dict[str, float]:
    if not len(values):
        return {}
    return threshold_shares_ordered(sorted(values))


def _exact_shares(
    counts: dict[int, int], total: int, fallback: dict[str, float]
) -> dict[str, float]:
    """The threshold shares from exact counts.

    The counts are the number of swaps whose exact value is above each
    threshold. When there are no exact counts, the shares that were
    computed from the published values are kept. Every threshold is
    reported, including the ones that no swap reached.
    """
    if not counts or not total:
        return fallback
    return {
        f"worse_than_{threshold}bps": round(100.0 * counts.get(threshold, 0) / total, 3)
        for threshold in SHORTHAND_THRESHOLDS_BPS
    }


def describe_and_shares_column(
    values: array,
) -> tuple[dict[str, Any], dict[str, float]]:
    """The summary statistics and the threshold shares of one column.

    The column is sorted once, so the two results come from the same
    ordering and the sorted copy is released as soon as they are built.
    """
    if not len(values):
        return ({"n": 0}, {})
    ordered = sorted(values)
    return (describe_ordered(ordered), threshold_shares_ordered(ordered))


def describe_with_count_above(
    values: array, threshold: float
) -> tuple[dict[str, Any], int]:
    """The summary statistics of a column and the count above a threshold."""
    if not len(values):
        return ({"n": 0}, 0)
    ordered = sorted(values)
    count = len(ordered) - bisect.bisect_right(ordered, threshold)
    return (describe_ordered(ordered), count)



def fee_sensitivity_columns(
    pool_ids: array,
    fee_ppm: array,
    gross: array,
    excess: array,
    ranges: dict[int, tuple[int, int]],
    addresses: list[str],
) -> dict[str, Any]:
    """Bound the effect of the fees that could not be read on chain.

    For pools whose dynamic fee could not be read at the swap's own block,
    the nearest available reading was used. The effect of that choice is
    bounded here by recomputing the excess shortfall with every such pool
    at the lowest and at the highest fee it was observed to charge inside
    the window. The gap between the two results is the uncertainty that the
    approximation introduces.
    """
    moving = {
        pool_id: bounds for pool_id, bounds in ranges.items() if bounds[0] != bounds[1]
    }
    if not moving:
        return {
            "pools_with_a_moving_fee": 0,
            "note": "no pool changed its fee inside the window",
        }

    low_values = array("d")
    high_values = array("d")
    for index in range(len(pool_ids)):
        bounds = moving.get(pool_ids[index])
        if bounds is None:
            low_values.append(excess[index])
            high_values.append(excess[index])
            continue
        low_values.append(gross[index] - bounds[0] / 100.0)
        high_values.append(gross[index] - bounds[1] / 100.0)

    base = sorted(excess)
    low = sorted(low_values)
    high = sorted(high_values)
    return {
        "pools_with_a_moving_fee": len(moving),
        "fee_range_ppm": {
            addresses[pool_id]: list(ranges[pool_id]) for pool_id in sorted(moving)
        },
        "observed": describe_ordered(base),
        "if_every_moving_pool_charged_its_lowest_fee": describe_ordered(low),
        "if_every_moving_pool_charged_its_highest_fee": describe_ordered(high),
        "median_shift_bps": {
            "lowest": round(
                percentile_ordered(low, 0.50) - percentile_ordered(base, 0.50), 4
            ),
            "highest": round(
                percentile_ordered(high, 0.50) - percentile_ordered(base, 0.50), 4
            ),
        },
    }


def fee_sensitivity(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Bound the effect of the fees that could not be read on chain.

    This is the row based entry point. It builds the same columns that the
    streaming computation carries and then calls the column based
    implementation, so there is only one definition of the bound.
    """
    pool_ids = array("i")
    fees = array("i")
    gross = array("d")
    excess = array("d")
    addresses: list[str] = []
    ids: dict[str, int] = {}
    for row in rows:
        address = row["pool_address"]
        pool_id = ids.get(address)
        if pool_id is None:
            pool_id = len(addresses)
            ids[address] = pool_id
            addresses.append(address)
        pool_ids.append(pool_id)
        fees.append(int(row["fee_ppm"]))
        gross.append(float(row["shortfall_bps"]))
        excess.append(float(row["excess_bps"]))

    ranges: dict[int, tuple[int, int]] = {}
    for index, pool_id in enumerate(pool_ids):
        fee = fees[index]
        low, high = ranges.get(pool_id, (fee, fee))
        ranges[pool_id] = (min(low, fee), max(high, fee))
    return fee_sensitivity_columns(pool_ids, fees, gross, excess, ranges, addresses)


# The columns of the published row table, in the order they are written.
ROW_COLUMNS = (
    "block_number",
    "log_index",
    "tx_hash",
    "pool_address",
    "pool_protocol",
    "venue_class",
    "venue_address",
    "tx_selector",
    "direction",
    "fee_ppm",
    "fee_bps",
    "fee_source",
    "variable_fee",
    "notional_usd",
    "size_bucket",
    "amount_in_raw",
    "amount_out_raw",
    "shortfall_bps",
    "excess_bps",
    "ordering_bps",
    "excess_impact_bps",
    "limit_out_raw",
    "limit_out_exact_raw",
    "order_type",
    "limit_validated",
    "limit_hit",
    "price_token_in_usd",
)


@dataclass
class _PoolState:
    """The state of one pool, which is what prices the next swap.

    The reference price of a swap is the previous swap in the same pool,
    and the ordering effect is measured against the last swap before the
    current block. Two numbers per pool are therefore enough to price the
    whole series, no matter how long it is.
    """

    block: int = -1
    last_sqrt: int = 0
    block_start_sqrt: int | None = None
    has_last: bool = False


class _Accumulator:
    """Every aggregate the metrics need, accumulated as the stream goes by.

    The values are held in compact columns rather than in dictionaries, so
    the memory the computation needs is proportional to the number of
    columns and not to the size of the series.
    """

    def __init__(self) -> None:
        self.all_gross = array("d")
        self.all_excess = array("d")
        self.all_ordering = array("d")
        self.all_impact = array("d")
        self.head_gross = array("d")
        self.head_excess = array("d")
        self.head_ordering = array("d")
        self.head_impact = array("d")
        self.below_excess = array("d")
        self.bucket_excess = {name: array("d") for name, _low, _high in SIZE_BUCKETS}
        self.bucket_gross = {name: array("d") for name, _low, _high in SIZE_BUCKETS}
        self.venue_gross: dict[str, array] = {}
        self.venue_excess: dict[str, array] = {}
        self.address_excess: dict[str, array] = {}
        self.address_selectors: dict[str, set[str]] = {}
        self.headroom = array("d")
        self.exhausted_excess = array("d")
        self.fee_ppm = array("i")
        self.pool_id = array("i")
        self.pool_ids: dict[str, int] = {}
        self.pool_addresses: list[str] = []
        # The rank at which each pool was first seen in the series. It is
        # the tie break for the unlabelled destinations, so that the order
        # of that list is a property of the data and not of the order in
        # which the swaps were read.
        self.pool_rank: dict[str, int] = {}
        self.address_first: dict[str, tuple[int, int, int]] = {}
        self.pool_fee_range: dict[int, tuple[int, int]] = {}
        self.row_count = 0
        self.head_count = 0
        self.below_count = 0
        self.swaps_without_price = 0
        self.pools_seen = 0
        self.first_block: int | None = None
        self.last_block: int | None = None
        self.transaction_runs = 0
        self.last_tx: str | None = None
        self.variable_fee_count = 0
        self.fee_source_counts: dict[str, int] = {}
        self.on_chain_pools: set[str] = set()
        self.distinct_addresses: set[str] = set()
        self.m3_recovered = 0
        self.m3_exact_output = 0
        self.m3_with_bound = 0
        self.m3_unset = 0
        self.m3_real = 0
        self.m3_invalid = 0
        self.m3_valid = 0
        self.m3_exhausted = 0
        self.m3_violated = 0
        # The threshold counts are kept exactly, as integers, rather than
        # derived from the published values. A swap whose exact excess is
        # 1.00004 basis points is worse than one basis point, even though
        # the published value of 1.0 is not. The share is computed from
        # these counts, so the published share is the share of the exact
        # measurement and not the share of the rounded one.
        self.exact_counts: dict[str, dict[int, int]] = {
            "head_gross": {},
            "head_excess": {},
            "all_gross": {},
            "all_excess": {},
        }

    def add(self, row: dict[str, Any]) -> None:
        """Fold one measured swap into the aggregates."""
        gross = row["shortfall_bps"]
        excess = row["excess_bps"]
        ordering = row["ordering_bps"]
        impact = row["excess_impact_bps"]
        pool = row["pool_address"]
        fee = int(row["fee_ppm"])

        # The exact rational values of the gross and the excess shortfall,
        # when the row carries them. They are used for the threshold
        # counts, which are a comparison and not a rounding.
        exact_gross = row.get("_exact_gross")
        exact_excess = row.get("_exact_excess")
        if exact_gross is not None:
            for threshold in SHORTHAND_THRESHOLDS_BPS:
                if exact_gross[0] > threshold * exact_gross[1]:
                    self.exact_counts["all_gross"][threshold] = (
                        self.exact_counts["all_gross"].get(threshold, 0) + 1
                    )
        if exact_excess is not None:
            for threshold in SHORTHAND_THRESHOLDS_BPS:
                if exact_excess[0] > threshold * exact_excess[1]:
                    self.exact_counts["all_excess"][threshold] = (
                        self.exact_counts["all_excess"].get(threshold, 0) + 1
                    )

        self.all_gross.append(gross)
        self.all_excess.append(excess)
        self.all_ordering.append(ordering)
        self.all_impact.append(impact)
        self.fee_ppm.append(fee)

        pool_id = self.pool_ids.get(pool)
        if pool_id is None:
            pool_id = len(self.pool_addresses)
            self.pool_ids[pool] = pool_id
            self.pool_addresses.append(pool)
        self.pool_id.append(pool_id)
        low, high = self.pool_fee_range.get(pool_id, (fee, fee))
        self.pool_fee_range[pool_id] = (min(low, fee), max(high, fee))

        self.row_count += 1
        block = row["block_number"]
        if self.first_block is None or block < self.first_block:
            self.first_block = block
        if self.last_block is None or block > self.last_block:
            self.last_block = block
        # The logs of a transaction are contiguous inside its block, so the
        # number of runs of the same transaction hash is the number of
        # distinct transactions, without holding the hashes in memory.
        tx = row["tx_hash"]
        if tx != self.last_tx:
            self.transaction_runs += 1
            self.last_tx = tx
        if row["variable_fee"]:
            self.variable_fee_count += 1
        source = row["fee_source"]
        self.fee_source_counts[source] = self.fee_source_counts.get(source, 0) + 1
        if source == "on_chain":
            self.on_chain_pools.add(pool)

        bucket = row["size_bucket"]
        if bucket is not None:
            self.bucket_excess[bucket].append(excess)
            self.bucket_gross[bucket].append(gross)
        else:
            self.swaps_without_price += 1

        notional = row["notional_usd"]
        if notional is None or notional < MIN_NOTIONAL_USD:
            self.below_excess.append(excess)
            self.below_count += 1
            return

        self.head_gross.append(gross)
        self.head_excess.append(excess)
        self.head_ordering.append(ordering)
        self.head_impact.append(impact)
        self.head_count += 1

        if exact_gross is not None:
            for threshold in SHORTHAND_THRESHOLDS_BPS:
                if exact_gross[0] > threshold * exact_gross[1]:
                    self.exact_counts["head_gross"][threshold] = (
                        self.exact_counts["head_gross"].get(threshold, 0) + 1
                    )
        if exact_excess is not None:
            for threshold in SHORTHAND_THRESHOLDS_BPS:
                if exact_excess[0] > threshold * exact_excess[1]:
                    self.exact_counts["head_excess"][threshold] = (
                        self.exact_counts["head_excess"].get(threshold, 0) + 1
                    )

        venue = row["venue_class"]
        self.venue_gross.setdefault(venue, array("d")).append(gross)
        self.venue_excess.setdefault(venue, array("d")).append(excess)
        address = row["venue_address"]
        if address:
            self.distinct_addresses.add(address)
        if venue == "unlabeled_router":
            key = address or "(none)"
            self.address_excess.setdefault(key, array("d")).append(excess)
            selector = row["tx_selector"]
            if selector:
                self.address_selectors.setdefault(key, set()).add(selector)
            marker = (self.pool_rank[pool], row["block_number"], row["log_index"])
            first = self.address_first.get(key)
            if first is None or marker < first:
                self.address_first[key] = marker

        order_type = row["order_type"]
        if order_type is None:
            return
        self.m3_recovered += 1
        if order_type == "exact_output":
            self.m3_exact_output += 1
        limit = row["limit_out_raw"]
        if limit is None:
            return
        self.m3_with_bound += 1
        if limit == 0:
            self.m3_unset += 1
            return
        if limit < 0:
            return
        self.m3_real += 1
        if row["limit_validated"] is False:
            self.m3_invalid += 1
            return
        self.m3_valid += 1
        realised = row["amount_out_raw"]
        if realised <= 0:
            return
        room = 10_000.0 * (realised - limit) / realised
        self.headroom.append(room)
        if room <= 1.0:
            self.m3_exhausted += 1
            self.exhausted_excess.append(excess)
        if realised < limit:
            self.m3_violated += 1


def _assemble(acc: _Accumulator, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Turn the accumulated columns into the published metrics."""
    head_gross_stats, head_gross_shares = describe_and_shares_column(acc.head_gross)
    head_excess_stats, head_excess_shares = describe_and_shares_column(acc.head_excess)
    all_excess_stats, all_excess_shares = describe_and_shares_column(acc.all_excess)
    head_ordering_stats, adverse_count = describe_with_count_above(acc.head_ordering, 5.0)

    # The threshold shares are computed from the exact counts when they are
    # there, and from the published values otherwise. The two agree except
    # for the swaps whose exact value sits within half of the last
    # published digit of a threshold, which is what the exact count is for.
    head_gross_shares = _exact_shares(
        acc.exact_counts["head_gross"], acc.head_count, head_gross_shares
    )
    head_excess_shares = _exact_shares(
        acc.exact_counts["head_excess"], acc.head_count, head_excess_shares
    )
    all_excess_shares = _exact_shares(
        acc.exact_counts["all_excess"], acc.row_count, all_excess_shares
    )

    m1: dict[str, Any] = {
        "definition": "realized price against the pre-swap mid price",
        "gross_includes_pool_fee": True,
        "min_notional_usd": MIN_NOTIONAL_USD,
        "swaps_above_floor": acc.head_count,
        "swaps_below_floor": acc.below_count,
        "gross": head_gross_stats,
        "gross_threshold_shares_pct": head_gross_shares,
        "excess_beyond_disclosed_fee": head_excess_stats,
        "excess_threshold_shares_pct": head_excess_shares,
        "unfiltered_gross": describe_column(acc.all_gross),
        "unfiltered_excess_beyond_disclosed_fee": all_excess_stats,
        "unfiltered_excess_threshold_shares_pct": all_excess_shares,
        "below_floor_excess": describe_column(acc.below_excess),
    }

    by_bucket: dict[str, Any] = {}
    for name, _low, _high in SIZE_BUCKETS:
        excess_values = acc.bucket_excess[name]
        if not len(excess_values):
            continue
        ordered_excess = sorted(excess_values)
        ordered_gross = sorted(acc.bucket_gross[name])
        by_bucket[name] = {
            "n": len(excess_values),
            "median_excess_bps": round(percentile_ordered(ordered_excess, 0.50), 4),
            "p90_excess_bps": round(percentile_ordered(ordered_excess, 0.90), 4),
            "p99_excess_bps": round(percentile_ordered(ordered_excess, 0.99), 4),
            "max_excess_bps": round(ordered_excess[-1], 4),
            "median_gross_bps": round(percentile_ordered(ordered_gross, 0.50), 4),
        }

    # --- M3: the trader's own protection -----------------------------------
    # A Uniswap V3 transaction reverts when the output falls below the
    # trader's minimum, so a successful trade can never violate its own
    # bound. Counting limit hits would therefore count nothing. What can be
    # measured is how much downside the trader's order accepted, and how
    # much of that allowance was actually used.
    m3 = {
        "definition": "the trader's own output bound, recovered from router calldata",
        "coverage": {
            "swaps_with_recovered_order": acc.m3_recovered,
            "swaps_total": acc.head_count,
            "coverage_pct": round(100.0 * acc.m3_recovered / acc.head_count, 3)
            if acc.head_count
            else 0.0,
        },
        "swaps_with_no_recoverable_bound": acc.head_count - acc.m3_recovered,
        "unprotected_share_pct": round(100.0 * acc.m3_unset / acc.m3_recovered, 3)
        if acc.m3_recovered
        else None,
        "exact_output_share_pct": round(100.0 * acc.m3_exact_output / acc.m3_recovered, 3)
        if acc.m3_recovered
        else None,
        "bounded_swaps": acc.m3_real,
        "bounded_share_of_recovered_pct": round(
            100.0 * acc.m3_real / acc.m3_recovered, 3
        )
        if acc.m3_recovered
        else None,
        "validated_bounds": acc.m3_valid,
        "invalid_bounds": acc.m3_invalid,
        "violated_bounds": acc.m3_violated,
        "headroom_bps": describe_column(acc.headroom),
        "headroom_exhausted": acc.m3_exhausted,
        "headroom_exhausted_pct": round(100.0 * acc.m3_exhausted / acc.m3_valid, 3)
        if acc.m3_valid
        else None,
        "excess_shortfall_of_exhausted_bps": describe_column(acc.exhausted_excess),
    }

    venues: dict[str, Any] = {}
    for venue in sorted(acc.venue_gross):
        ordered_gross = sorted(acc.venue_gross[venue])
        ordered_excess = sorted(acc.venue_excess[venue])
        venues[venue] = {
            "n": len(ordered_excess),
            "median_gross_bps": round(percentile_ordered(ordered_gross, 0.50), 4),
            "median_excess_bps": round(percentile_ordered(ordered_excess, 0.50), 4),
            "p90_excess_bps": round(percentile_ordered(ordered_excess, 0.90), 4),
            "p99_excess_bps": round(percentile_ordered(ordered_excess, 0.99), 4),
            "max_excess_bps": round(ordered_excess[-1], 4),
        }

    # The unlabelled tail is reported address by address, because on Arbitrum
    # a large share of swaps arrive through executor contracts that are not
    # published routers. Lumping them into one row would hide the structure.
    unlabeled: list[dict[str, Any]] = []
    for address, values in acc.address_excess.items():
        ordered = sorted(values)
        unlabeled.append(
            {
                "address": address,
                "n": len(values),
                "selectors": sorted(acc.address_selectors.get(address, set()))[:4],
                "median_excess_bps": round(percentile_ordered(ordered, 0.50), 4),
                "p90_excess_bps": round(percentile_ordered(ordered, 0.90), 4),
            }
        )
    unlabeled.sort(
        key=lambda item: (
            -item["n"],
            acc.address_first.get(item["address"], (0, 0, 0)),
        )
    )
    unlabeled = unlabeled[:25]

    classified = sum(
        len(values)
        for venue, values in acc.venue_excess.items()
        if venue not in ("unlabeled_router", "unknown")
    )
    known = sum(
        len(values)
        for venue, values in acc.venue_excess.items()
        if venue not in ("unlabeled_router", "unknown", "pool_direct")
    )
    unlabeled_count = sum(len(values) for values in acc.address_excess.values())

    m5 = {
        "definition": "execution shortfall grouped by transaction destination",
        "venues": venues,
        "distinct_destinations": len(acc.distinct_addresses),
        "unlabeled_destinations": unlabeled,
        "coverage": {
            "classified_pct": round(100.0 * classified / acc.head_count, 3)
            if acc.head_count
            else 0.0,
            "known_venue_pct": round(100.0 * known / acc.head_count, 3)
            if acc.head_count
            else 0.0,
            # The share of swaps that reached an unregistered destination.
            # The number of unlabelled addresses is a different quantity and
            # is reported separately: a hundred one off contracts and a
            # hundred swaps through a single contract are not the same
            # finding.
            "unlabeled_pct": round(100.0 * unlabeled_count / acc.head_count, 3)
            if acc.head_count
            else 0.0,
            "unlabeled_addresses": len(acc.address_excess),
            "unlabeled_destinations_shown": min(len(acc.address_excess), 25),
        },
    }

    m4 = {
        "definition": "share of the gross shortfall caused by earlier swaps in the same block",
        "overall": head_ordering_stats,
        "adverse_share_above_5bps_pct": round(
            100.0 * adverse_count / acc.head_count, 3
        )
        if acc.head_count
        else None,
        "excess_impact": describe_column(acc.head_impact),
        "unfiltered_overall": describe_column(acc.all_ordering),
        "unfiltered_excess_impact": describe_column(acc.all_impact),
    }

    return {
        "M1": m1,
        "M2": {
            "definition": "shortfall grouped by notional size bucket, excess beyond the disclosed fee",
            "buckets": by_bucket,
            "swaps_without_price": acc.swaps_without_price,
        },
        "M3": m3,
        "M4": m4,
        "M5": m5,
        "coverage": {
            "swaps_measured": acc.row_count,
            "swaps_in_headline": acc.head_count,
            "swaps_below_floor": acc.below_count,
            "pools": acc.pools_seen,
            "first_block": acc.first_block,
            "last_block": acc.last_block,
            "distinct_transactions": acc.transaction_runs,
            "swaps_with_variable_fee": acc.variable_fee_count,
            "fee_provenance": {
                source: acc.fee_source_counts[source]
                for source in sorted(acc.fee_source_counts)
            },
            "pools_with_fee_read_on_chain": len(acc.on_chain_pools),
        },
        "fee_sensitivity": fee_sensitivity_columns(
            acc.pool_id,
            acc.fee_ppm,
            acc.all_gross,
            acc.all_excess,
            acc.pool_fee_range,
            acc.pool_addresses,
        ),
        "_rows": rows,
    }


def compute(
    swaps: Iterable[Swap],
    collect_rows: bool = True,
    csv_path: str | None = None,
) -> dict[str, Any]:
    """Compute M1 to M5 over a set of swaps.

    The swaps are read once, in block order, and every aggregate is
    accumulated as the stream goes by. The rows are written to the CSV as
    they are produced, so the memory the computation needs is proportional
    to the number of columns rather than to the number of swaps.

    A list of swaps is sorted before it is read. An iterator is expected
    to yield the swaps in ascending block and log order, which is what
    ``load_raw`` does, and the order is checked while the stream is read.
    """
    if isinstance(swaps, (list, tuple)):
        swaps = sorted(swaps, key=lambda swap: (swap.block_number, swap.log_index))

    acc = _Accumulator()
    rows: list[dict[str, Any]] = []
    handle = None
    if csv_path:
        os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
        # The row table is compressed when the name says so. The series
        # grows by about a hundred thousand rows a day, and an
        # uncompressed table would add hundreds of megabytes to every
        # publication.
        if ".xz" in os.path.basename(csv_path):
            handle = lzma.open(csv_path, "wt", encoding="utf-8", newline="")
        else:
            handle = open(csv_path, "w", encoding="utf-8", newline="")
        handle.write(",".join(ROW_COLUMNS) + "\n")

    pool_state: dict[str, _PoolState] = {}
    previous_block = -1
    previous_log = -1
    try:
        for swap in swaps:
            if swap.block_number < previous_block or (
                swap.block_number == previous_block and swap.log_index < previous_log
            ):
                raise ValueError("the swaps must be read in block order")
            previous_block = swap.block_number
            previous_log = swap.log_index

            state = pool_state.get(swap.pool_address)
            if state is None:
                state = _PoolState()
                pool_state[swap.pool_address] = state
                acc.pools_seen += 1
                acc.pool_rank[swap.pool_address] = acc.pools_seen - 1
            if state.block != swap.block_number:
                state.block_start_sqrt = state.last_sqrt if state.has_last else None
                state.block = swap.block_number
            if not state.has_last:
                state.last_sqrt = swap.sqrt_price_x96
                state.has_last = True
                continue

            reference = pool_price_from_sqrt(
                state.last_sqrt, swap.decimals0, swap.decimals1
            )
            realized = realized_price(
                swap.amount0, swap.amount1, swap.decimals0, swap.decimals1
            )
            gross = shortfall_bps(realized, reference, swap.direction)
            # The exact value of the gross shortfall, as a rational number
            # of basis points. It is kept for the threshold counts, which
            # compare the measurement with a threshold and do not round
            # it first.
            gross_num, gross_den = shortfall_exact(
                realized, reference, swap.direction
            )
            if state.block_start_sqrt is not None:
                block_reference = pool_price_from_sqrt(
                    state.block_start_sqrt, swap.decimals0, swap.decimals1
                )
                gross_vs_block = shortfall_bps(
                    realized, block_reference, swap.direction
                )
                ordering = gross_vs_block - gross
            else:
                ordering = 0.0
            excess = gross - swap.fee_bps
            # The exact value of the excess: the gross shortfall minus the
            # disclosed fee, which is fee_ppm parts per million.
            excess_num = gross_num * 100 - int(swap.fee_ppm) * gross_den
            excess_den = gross_den * 100
            notional = swap.notional_usd
            row = {
                "block_number": swap.block_number,
                "log_index": swap.log_index,
                "tx_hash": swap.tx_hash,
                "pool_address": swap.pool_address,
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
            # The exact values are carried beside the row, not in it: they
            # are not published, and they are not written to the row table.
            row["_exact_gross"] = (gross_num, gross_den)
            row["_exact_excess"] = (excess_num, excess_den)
            if handle is not None:
                handle.write(
                    ",".join(
                        "" if row.get(column) is None else str(row.get(column))
                        for column in ROW_COLUMNS
                    )
                    + "\n"
                )
            if collect_rows:
                rows.append(row)
            acc.add(row)
            state.last_sqrt = swap.sqrt_price_x96
    finally:
        if handle is not None:
            handle.close()

    result = _assemble(acc, rows)
    if csv_path:
        result["_rows_path"] = csv_path
    return result
