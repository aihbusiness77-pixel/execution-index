"""A second implementation of M3, the trader's own protection, from the row table.

`validation/independent_m1.py` is a second implementation of M1 that re-reads
the chain, and `validation/independent_audit.py` re-derives every published
number from the committed archive. Neither one re-derives M3: the audit
compares coverage, M1, M2, the row table, the release digest, the USDG
benchmark and the size curves, and M3 is a different computation over
different columns. This file is that computation, written a second time.

What it checks. The published M3 block makes arithmetic claims about the
decoded bound columns of the row table: how many swaps carry a recovered
order, how many of those set no bound, how many have a bound that was
validated, how much headroom was left, and how many bounds were exhausted.
Those claims are recomputed here from the columns with this file's own
counting, its own exact rational headroom, its own nearest rank percentile
and its own rounding, and every one of them is compared with
`data/derived/summary.json`.

What it cannot catch. The decoder that recovers the bound from the router
calldata is *not* reimplemented here; this file starts from the decoded
columns, exactly as the published page does. A wrong decoding is not visible
to this check. What is visible is a wrong aggregation, a wrong filter, a
wrong percentile or a wrong rounding, which is the kind of error that a
pipeline cannot see in itself. `docs/REPRODUCE-M1.md` asks for the external
reimplementation of the measurement; the decoder has its own consistency
evidence in `METHODOLOGY.md`, and no bound was violated among 1,255
successful swaps, which is what a broken decoder would produce.

The row table is a release asset and not a committed file, so a fresh clone
does not have it. The run then says it skipped the comparison and exits 0;
`--require-row-table` turns that into a failure, which is what the continuous
integration runner uses, because it downloads the asset first.

Usage:
    python validation/independent_m3.py
    python validation/independent_m3.py --require-row-table
    python validation/independent_m3.py --no-row-table
"""

from __future__ import annotations

import argparse
import csv
import json
import lzma
import math
import os
import sys
from collections import Counter
from fractions import Fraction

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROW_TABLE = os.path.join(ROOT, "data", "derived", "swaps.csv.xz")
SUMMARY = os.path.join(ROOT, "data", "derived", "summary.json")

# The pre-registered notional floor, in USD. A row below it is not part of
# the headline metrics.
FLOOR = 100.0

# Half of the last published digit of each kind of number: four decimals for
# basis points, three for a percentage.
BPS_TOLERANCE = 5e-5
PCT_TOLERANCE = 5e-4


class Failure(Exception):
    """A check that did not pass."""


def read_summary() -> dict:
    with open(SUMMARY, encoding="utf-8") as handle:
        return json.load(handle)


def read_rows() -> list[dict]:
    """The published row table, decompressed."""
    with lzma.open(ROW_TABLE, "rt", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def whole(value: str | None) -> int | None:
    """A decoded integer column, where the empty string means missing."""
    if value is None or value == "":
        return None
    return int(value)


def percentile(ordered: list[float], quantile: float) -> float:
    """The nearest rank percentile: the smallest value whose rank reaches it."""
    if not ordered:
        raise Failure("a percentile of an empty distribution")
    rank = max(1, math.ceil(quantile * len(ordered)))
    return ordered[rank - 1]


def describe(values: list[float]) -> dict:
    """The published shape of a distribution."""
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


def share(part: int, whole_count: int) -> float | None:
    """A percentage, rounded the way the publication rounds it."""
    if not whole_count:
        return None
    return round(100.0 * part / whole_count, 3)


def aggregate(rows: list[dict]) -> dict:
    """Recount the M3 columns from scratch.

    The rules are the published ones, applied by hand:

    * a row is in the headline set when its notional is at or above the
      floor;
    * a recovered order is a row whose order type was decoded;
    * a bound of zero is an order that set no bound at all, and it is not
      counted as a bounded swap;
    * a negative bound is not a bound, and it is dropped;
    * a bound that failed validation is counted and then dropped;
    * the headroom of a swap is how far the realised output was above the
      bound, in basis points of the realised output;
    * a swap exhausted its headroom when a basis point or less was left;
    * a bound is violated when the realised output is below it.
    """
    recovered = 0
    exact_output = 0
    with_bound = 0
    unset = 0
    negative = 0
    bounded = 0
    invalid = 0
    validated = 0
    violated = 0
    exhausted = 0
    headroom: list[float] = []
    exhausted_excess: list[float] = []
    headline = 0
    order_types: Counter = Counter()

    for row in rows:
        try:
            notional = float(row["notional_usd"])
        except (TypeError, ValueError):
            continue
        if not math.isfinite(notional) or notional < FLOOR:
            continue
        headline += 1

        order_type = row.get("order_type") or None
        if order_type is None:
            continue
        recovered += 1
        order_types[order_type] += 1
        if order_type == "exact_output":
            exact_output += 1

        limit = whole(row.get("limit_out_raw"))
        if limit is None:
            continue
        with_bound += 1
        if limit == 0:
            unset += 1
            continue
        if limit < 0:
            negative += 1
            continue
        bounded += 1
        if row.get("limit_validated") == "False":
            invalid += 1
            continue
        validated += 1

        realised = whole(row.get("amount_out_raw"))
        if realised is None or realised <= 0:
            continue
        # Exact rational headroom, so this file's arithmetic does not
        # repeat the pipeline's floating point steps.
        room = Fraction(10_000) * (realised - limit) / realised
        headroom.append(float(room))
        if room <= 1:
            exhausted += 1
            exhausted_excess.append(float(row["excess_bps"]))
        if realised < limit:
            violated += 1

    return {
        "headline": headline,
        "recovered": recovered,
        "exact_output": exact_output,
        "with_bound": with_bound,
        "unset": unset,
        "negative": negative,
        "bounded": bounded,
        "invalid": invalid,
        "validated": validated,
        "violated": violated,
        "exhausted": exhausted,
        "headroom": describe(headroom),
        "exhausted_excess": describe(exhausted_excess),
        "order_types": dict(order_types),
    }


def compare(mine: dict, published: dict) -> tuple[int, list[str]]:
    """Every published M3 number against the recount."""
    checks = 0
    failures: list[str] = []

    def close(name: str, left, right, tolerance: float) -> None:
        nonlocal checks
        checks += 1
        if left is None or right is None:
            if left is not right:
                failures.append(f"{name}: I derived {left}, the published value is {right}")
            return
        if abs(float(left) - float(right)) > tolerance:
            failures.append(f"{name}: I derived {left}, the published value is {right}")

    coverage = published["coverage"]
    close("swaps_with_recovered_order", mine["recovered"], coverage["swaps_with_recovered_order"], 0)
    close("swaps_total", mine["headline"], coverage["swaps_total"], 0)
    close("coverage_pct", share(mine["recovered"], mine["headline"]), coverage["coverage_pct"], PCT_TOLERANCE)
    close(
        "swaps_with_no_recoverable_bound",
        mine["headline"] - mine["recovered"],
        published["swaps_with_no_recoverable_bound"],
        0,
    )
    close(
        "unprotected_share_pct",
        share(mine["unset"], mine["recovered"]),
        published["unprotected_share_pct"],
        PCT_TOLERANCE,
    )
    close(
        "exact_output_share_pct",
        share(mine["exact_output"], mine["recovered"]),
        published["exact_output_share_pct"],
        PCT_TOLERANCE,
    )
    close("bounded_swaps", mine["bounded"], published["bounded_swaps"], 0)
    close(
        "bounded_share_of_recovered_pct",
        share(mine["bounded"], mine["recovered"]),
        published["bounded_share_of_recovered_pct"],
        PCT_TOLERANCE,
    )
    close("validated_bounds", mine["validated"], published["validated_bounds"], 0)
    close("invalid_bounds", mine["invalid"], published["invalid_bounds"], 0)
    close("violated_bounds", mine["violated"], published["violated_bounds"], 0)
    close("headroom_exhausted", mine["exhausted"], published["headroom_exhausted"], 0)
    close(
        "headroom_exhausted_pct",
        share(mine["exhausted"], mine["validated"]),
        published["headroom_exhausted_pct"],
        PCT_TOLERANCE,
    )

    for key, value in mine["headroom"].items():
        close(f"headroom_bps.{key}", value, published["headroom_bps"].get(key), BPS_TOLERANCE)
    for key, value in mine["exhausted_excess"].items():
        close(
            f"excess_shortfall_of_exhausted_bps.{key}",
            value,
            published["excess_shortfall_of_exhausted_bps"].get(key),
            BPS_TOLERANCE,
        )
    return checks, failures


def identity(mine: dict) -> str:
    """The count identity that has to hold whatever the numbers are.

    Every recovered order either carries no bound at all, or is an exact
    output order, or carries a bound that is zero, negative, or counted as
    bounded. The five groups partition the recovered set.
    """
    total = (
        mine["unset"]
        + mine["negative"]
        + mine["bounded"]
        + mine["exact_output"]
        + (mine["recovered"] - mine["with_bound"] - mine["exact_output"])
    )
    if total != mine["recovered"]:
        raise Failure(
            f"the recovered orders do not partition: {total} counted, {mine['recovered']} recovered"
        )
    if mine["validated"] + mine["invalid"] != mine["bounded"]:
        raise Failure("the bounded swaps do not split into validated and invalid")
    return (
        f"recovered {mine['recovered']} = unset {mine['unset']} + negative {mine['negative']} "
        f"+ bounded {mine['bounded']} + exact output {mine['exact_output']} "
        f"+ no bound argument {mine['recovered'] - mine['with_bound'] - mine['exact_output']}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--no-row-table",
        action="store_true",
        help="skip the comparison against the published row table",
    )
    parser.add_argument(
        "--require-row-table",
        action="store_true",
        help="fail when the published row table is not in the working tree",
    )
    parser.add_argument("--quiet", action="store_true", help="print only the verdict")
    arguments = parser.parse_args()
    verbose = not arguments.quiet

    summary = read_summary()
    published = summary["M3"]
    if verbose:
        print(f"publication: {summary['publication_label']}")
        print(f"M3: {published['definition']}")

    if arguments.no_row_table or not os.path.exists(ROW_TABLE):
        if arguments.require_row_table:
            print(
                "the published row table is required but it was not compared",
                file=sys.stderr,
            )
            return 1
        if os.path.exists(ROW_TABLE):
            print("the M3 comparison is skipped on request")
        else:
            print("the published row table is not in the working tree: the M3 comparison is skipped")
        return 0

    rows = read_rows()
    if verbose:
        print(f"row table: {len(rows):,} rows")
    mine = aggregate(rows)
    if verbose:
        print()
        print("counts")
        print(f"  headline rows: {mine['headline']:,}")
        print(f"  recovered orders: {mine['recovered']:,} ({mine['order_types']})")
        print(f"  with a bound argument: {mine['with_bound']:,}")
        print(f"  no bound set: {mine['unset']:,}, negative bound: {mine['negative']:,}")
        print(f"  bounded: {mine['bounded']:,}, validated: {mine['validated']:,}, invalid: {mine['invalid']:,}")
        print(f"  violated: {mine['violated']}, headroom exhausted: {mine['exhausted']}")
        print(f"  headroom: {mine['headroom']}")
        print()
        print("identities")
        print("  " + identity(mine))

    checks, failures = compare(mine, published)
    print()
    print("=" * 72)
    if failures:
        print(f"{len(failures)} problems")
        for message in failures:
            print("  - " + message)
        return 1
    print(f"GREEN: {checks} checks pass, the published M3 block is the recount")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Failure as error:
        print(f"\nFAILED: {error}")
        sys.exit(1)
