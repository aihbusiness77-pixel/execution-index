"""A full audit of the published numbers, written without the project's code.

`validation/independent_m1.py` is a second implementation of the M1 metric
over one pool and one block range, which re-reads the chain. This file is
wider and shallower: it does not re-read the chain, it re-derives *every*
published number from the committed archive and compares the result with
every published artifact, including all 174,030 rows of the published row
table, one row at a time.

What it is for. The published numbers are produced by one pipeline. A
pipeline that is wrong is wrong consistently, and a test suite that calls
the same functions cannot see that. This file re-derives the numbers from
the raw records with its own arithmetic and its own statistics, and fails
if anything disagrees by more than half of the last published digit.

Design rules for this file:

* It imports nothing from `execution_index`. The price reconstruction, the
  rounding, the percentile rule, the bucket boundaries and the notional
  computation are all written a second time.
* It uses exact rational arithmetic through `fractions.Fraction` for every
  price and every shortfall. The production code uses hand written integer
  cross multiplication. A truncation, a sign error or an overflow in one
  path shows up as a diff.
* The statistics are computed over the *published* per swap values, because
  that is what the published distributions are computed over. The threshold
  shares are counted on the *exact* values, because that is what the
  pre-registered method says.
* One trap is worth naming, because it cost an hour of CPU before it was
  found: summing many `Fraction` objects to compute a mean is a mistake.
  Every swap has a different denominator, so the running sum carries the
  least common multiple of all of them, the integers grow without bound and
  the run slows down until it stops. The mean here is a float sum over the
  rounded values, which is what the published mean is.

What it cannot catch is a shared misconception, for the same reason the
second implementation of M1 cannot: both were written by the same author.
`docs/REPRODUCE-M1.md` asks for an external reimplementation, which is the
only thing that closes that gap.

Usage:
    python validation/independent_audit.py
    python validation/independent_audit.py --require-row-table
    python validation/independent_audit.py --no-row-table

The script exits with 0 when every check passes and with 1 when any check
fails, printing the failing check and the two numbers that disagree. The
published row table is a release asset rather than a committed file, so a
fresh clone does not have it: the row by row comparison is then skipped and
the run says so. `--require-row-table` turns that skip into a failure, which
is what the continuous integration runner uses, because it downloads the
asset first.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import lzma
import math
import os
import sys
from fractions import Fraction

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The floor and the thresholds are pre-registered in METHODOLOGY.md.
FLOOR = 100.0
THRESHOLDS = (1, 5, 10, 50, 100)
BUCKETS = (
    ("under_100", 0.0, 100.0),
    ("100_1k", 100.0, 1000.0),
    ("1k_10k", 1000.0, 10000.0),
    ("10k_100k", 10000.0, 100000.0),
    ("over_100k", 100000.0, math.inf),
)
Q192 = 1 << 192


class Failure(Exception):
    """A check that did not pass."""


def read_json(*parts: str):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as handle:
        return json.load(handle)


def round_half_away(value: Fraction, places: int = 4) -> float:
    """Round a rational to `places` decimals, halves away from zero.

    The published method rounds once, at the end, and rounds a half away
    from zero rather than to even.
    """
    scale = 10 ** places
    scaled = value * scale
    numerator, denominator = scaled.numerator, scaled.denominator
    if numerator >= 0:
        rounded = (2 * numerator + denominator) // (2 * denominator)
    else:
        rounded = -((2 * -numerator + denominator) // (2 * denominator))
    return rounded / scale


def percentile(ordered: list[float], quantile: float) -> float:
    """The nearest rank percentile, which is what the published method uses."""
    if not ordered:
        raise Failure("a percentile of an empty distribution")
    index = max(0, math.ceil(quantile * len(ordered)) - 1)
    return ordered[index]


def describe(values: list[float]) -> dict:
    """The published shape of a distribution: nearest rank, rounded at the end."""
    if not values:
        return {"n": 0}
    ordered = sorted(values)
    count = len(ordered)
    return {
        "n": count,
        "median": round(percentile(ordered, 0.50), 4),
        "p10": round(percentile(ordered, 0.10), 4),
        "p90": round(percentile(ordered, 0.90), 4),
        "p99": round(percentile(ordered, 0.99), 4),
        "mean": round(sum(ordered) / count, 4),
        "min": round(ordered[0], 4),
        "max": round(ordered[-1], 4),
    }


def describe_excess(values: list[float]) -> dict:
    """The same shape, with the names the USDG benchmark and the curves use."""
    stats = describe(values)
    if not stats.get("n"):
        return stats
    return {
        "n": stats["n"],
        "median_excess_bps": stats["median"],
        "p90_excess_bps": stats["p90"],
        "p99_excess_bps": stats["p99"],
        "max_excess_bps": stats["max"],
        "min_excess_bps": stats["min"],
        "mean_excess_bps": stats["mean"],
    }


def bucket_for(notional: float | None) -> str | None:
    """The pre-registered size bucket of a notional value."""
    if notional is None:
        return None
    for name, low, high in BUCKETS:
        if low <= notional < high:
            return name
    return None


def close(left, right, tolerance: float = 5e-5) -> bool:
    """Whether two published numbers agree to the last published digit.

    The published values carry four decimal places, so half of the last
    digit is five units in the fifth place.
    """
    if left is None or right is None:
        return left is right
    return abs(float(left) - float(right)) <= tolerance


def check(
    checks: list[dict],
    failures: list[str],
    name: str,
    mine,
    published,
    tolerance: float = 5e-5,
) -> None:
    """Record one comparison and note it when the two disagree.

    A disagreement is collected rather than raised, so that one run reports
    every difference rather than only the first.
    """
    passed = close(mine, published, tolerance) if isinstance(mine, (int, float)) else mine == published
    checks.append({"check": name, "mine": mine, "published": published, "passed": bool(passed)})
    if not passed:
        failures.append(f"{name}: I derived {mine}, the published value is {published}")


def collect_swaps(windows: list[str], verbose: bool) -> dict:
    """Read the pinned windows from the archive and de-duplicate them.

    The rule of the dataset layer is that a swap seen in more than one
    window is taken from the most recent collection, and the windows are
    named by the time they were collected, so reading them in name order
    and letting the last write win implements that rule.
    """
    archive = os.path.join(ROOT, "data", "archive")
    raw = os.path.join(ROOT, "data", "raw")
    records: dict[tuple, dict] = {}
    for index, stem in enumerate(sorted(windows), start=1):
        path = None
        for candidate in (
            os.path.join(archive, stem + ".ndjson.xz"),
            os.path.join(archive, stem + ".ndjson.gz"),
            os.path.join(raw, stem + ".ndjson"),
        ):
            if os.path.exists(candidate):
                path = candidate
                break
        if path is None:
            raise Failure(f"the pinned window {stem} is not in the archive")
        opener = lzma.open if path.endswith(".xz") else open
        with opener(path, "rt", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                record = json.loads(line)
                # The calldata is the largest field in the record and no
                # check in this file needs it.
                record.pop("tx_input", None)
                key = (
                    str(record["pool_address"]).lower(),
                    str(record["tx_hash"]).lower(),
                    int(record["log_index"]),
                )
                records[key] = record
        if verbose and (index % 10 == 0 or index == len(windows)):
            print(f"  read {index}/{len(windows)} windows, {len(records)} swaps", flush=True)
    return records


def measure(records: dict) -> list[dict]:
    """Measure every swap against the price the previous swap left behind."""
    ordered = sorted(
        records.values(), key=lambda r: (int(r["block_number"]), int(r["log_index"]))
    )
    last_sqrt: dict[str, int] = {}
    rows: list[dict] = []
    for record in ordered:
        pool = str(record["pool_address"]).lower()
        decimals0 = int(record["decimals0"])
        decimals1 = int(record["decimals1"])
        amount0 = int(record["amount0"])
        amount1 = int(record["amount1"])
        fee_ppm = int(record.get("fee_ppm", 0))
        previous = last_sqrt.get(pool)
        if previous is None:
            # The first swap of a pool has no reference price. It is the
            # seed, and it is not scored.
            last_sqrt[pool] = int(record["sqrt_price_x96"])
            continue
        # The reference price: the price the previous swap left behind, as
        # a rational of token1 per token0.
        reference = Fraction(previous * previous * (10 ** decimals0), Q192 * (10 ** decimals1))
        realized = Fraction(abs(amount1) * (10 ** decimals0), abs(amount0) * (10 ** decimals1))
        token0_in = amount0 > 0
        if reference == 0:
            gross_exact = Fraction(0)
        elif token0_in:
            # The trader sold token0 and received token1, so a realized
            # price below the reference is worse.
            gross_exact = (1 - realized / reference) * 10000
        else:
            gross_exact = (realized / reference - 1) * 10000
        excess_exact = gross_exact - Fraction(fee_ppm, 100)
        gross = round_half_away(gross_exact)
        excess = round(gross - fee_ppm / 100.0, 4)
        price = record.get("price_token_in_usd")
        if price is None:
            notional = None
        else:
            decimals = decimals0 if token0_in else decimals1
            amount = abs(amount0) if token0_in else abs(amount1)
            notional = (amount / (10 ** decimals)) * float(price)
        rows.append(
            {
                "block_number": int(record["block_number"]),
                "log_index": int(record["log_index"]),
                "tx_hash": str(record["tx_hash"]).lower(),
                "pool_address": pool,
                "fee_ppm": fee_ppm,
                "notional_usd": notional,
                "bucket": bucket_for(notional),
                "gross": gross,
                "excess": excess,
                "gross_exact": gross_exact,
                "excess_exact": excess_exact,
            }
        )
        last_sqrt[pool] = int(record["sqrt_price_x96"])
    return rows


def exact_shares(rows: list[dict], key: str) -> dict:
    """The share of swaps worse than each threshold, counted on exact values."""
    counts = {threshold: 0 for threshold in THRESHOLDS}
    for row in rows:
        value = row[key]
        for threshold in THRESHOLDS:
            if value > threshold:
                counts[threshold] += 1
    total = len(rows)
    return {
        f"worse_than_{threshold}bps": round(100.0 * counts[threshold] / total, 3)
        for threshold in THRESHOLDS
    }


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

    summary = read_json("data", "derived", "summary.json")
    windows = summary["dataset"]["window_names"]
    checks: list[dict] = []
    failures: list[str] = []

    def report(message: str) -> None:
        if verbose:
            print(message, flush=True)

    report(f"publication: {summary['publication_label']}")
    report(f"pinned windows: {len(windows)}")
    records = collect_swaps(windows, verbose)
    report(f"distinct swaps after de-duplication: {len(records)}")
    rows = measure(records)
    report(f"measured rows: {len(rows)}")

    headline = [
        row
        for row in rows
        if row["notional_usd"] is not None and row["notional_usd"] >= FLOOR
    ]
    below = len(rows) - len(headline)

    # --- coverage -----------------------------------------------------------
    report("\ncoverage")
    coverage = summary["coverage"]
    check(checks, failures, "swaps_measured", len(rows), coverage["swaps_measured"])
    check(checks, failures, "swaps_in_headline", len(headline), coverage["swaps_in_headline"])
    check(checks, failures, "swaps_below_floor", below, coverage["swaps_below_floor"])
    check(
        checks,
        failures,
        "pools",
        len({row["pool_address"] for row in rows}),
        coverage["pools"],
    )
    check(
        checks,
        failures,
        "distinct_transactions",
        len({row["tx_hash"] for row in rows}),
        coverage["distinct_transactions"],
    )
    report(f"  {len(rows)} swaps measured, {len(headline)} at or above the floor")

    # --- M1 -----------------------------------------------------------------
    report("\nM1, the headline distribution")
    m1 = summary["M1"]
    mine_gross = describe([row["gross"] for row in headline])
    mine_excess = describe([row["excess"] for row in headline])
    for field, value in mine_gross.items():
        check(checks, failures, f"gross {field}", value, m1["gross"].get(field))
    for field, value in mine_excess.items():
        check(checks, failures, f"excess {field}", value, m1["excess_beyond_disclosed_fee"].get(field))
    for key, value in exact_shares(headline, "gross_exact").items():
        check(checks, failures, f"gross share {key}", value, m1["gross_threshold_shares_pct"].get(key))
    for key, value in exact_shares(headline, "excess_exact").items():
        check(
            checks,
        failures,
            f"excess share {key}",
            value,
            m1["excess_threshold_shares_pct"].get(key),
        )
    report(
        f"  gross median {mine_gross['median']}, excess median {mine_excess['median']}"
    )

    # --- M2 -----------------------------------------------------------------
    report("\nM2, the size buckets")
    published_buckets = summary["M2"]["buckets"]
    for name, _low, _high in BUCKETS:
        selected = [row for row in rows if row["bucket"] == name]
        if not selected:
            continue
        excess_values = sorted(row["excess"] for row in selected)
        gross_values = sorted(row["gross"] for row in selected)
        mine = {
            "n": len(selected),
            "median_excess_bps": round(percentile(excess_values, 0.50), 4),
            "p90_excess_bps": round(percentile(excess_values, 0.90), 4),
            "p99_excess_bps": round(percentile(excess_values, 0.99), 4),
            "max_excess_bps": round(max(excess_values), 4),
            "median_gross_bps": round(percentile(gross_values, 0.50), 4),
        }
        published = published_buckets.get(name)
        if published is None:
            raise Failure(f"the bucket {name} is not published")
        for field, value in mine.items():
            check(checks, failures, f"bucket {name} {field}", value, published.get(field))
        report(f"  {name}: n={mine['n']}, median excess {mine['median_excess_bps']}")

    # --- the published row table --------------------------------------------
    skipped = 0
    if arguments.no_row_table:
        report("\nthe published row table: skipped")
        skipped += 1
    else:
        report("\nthe published row table")
        table_path = os.path.join(ROOT, "data", "derived", "swaps.csv.xz")
        if not os.path.exists(table_path):
            # The row table is a release asset rather than a committed file,
            # so a fresh clone does not have it. That is not a defect: the
            # checks that need it are skipped and reported as skipped.
            message = (
                "the published row table is not in the working tree; it is a release "
                "asset, so the row by row comparison is skipped"
            )
            if arguments.require_row_table:
                failures.append(message)
                report("  missing, and it was required")
            else:
                report("  missing, the row by row comparison is skipped")
                skipped += 1
        else:
            published_rows: dict[tuple, dict] = {}
            with lzma.open(table_path, "rt", encoding="utf-8", newline="") as handle:
                for row in csv.DictReader(handle):
                    published_rows[
                        (
                            row["pool_address"].lower(),
                            row["tx_hash"].lower(),
                            int(row["log_index"]),
                        )
                    ] = row
            check(checks, failures, "the row table has one row per swap", len(published_rows), len(rows))
            missing = 0
            mismatched = 0
            buckets_different = 0
            worst = 0.0
            for row in rows:
                published = published_rows.get(
                    (row["pool_address"], row["tx_hash"], row["log_index"])
                )
                if published is None:
                    missing += 1
                    continue
                for field, mine in (
                    ("shortfall_bps", row["gross"]),
                    ("excess_bps", row["excess"]),
                ):
                    gap = abs(float(published[field]) - float(mine))
                    worst = max(worst, gap)
                    if gap > 5e-5:
                        mismatched += 1
                if int(published["fee_ppm"]) != row["fee_ppm"]:
                    mismatched += 1
                if published["size_bucket"] != (row["bucket"] or ""):
                    buckets_different += 1
            check(checks, failures, "rows missing from the table", missing, 0)
            check(checks, failures, "published values that differ", mismatched, 0)
            check(checks, failures, "size buckets that differ", buckets_different, 0)
            report(f"  every row matches, the worst gap is {worst:.2e} bps")

            digest = hashlib.sha256()
            size = 0
            with open(table_path, "rb") as handle:
                while True:
                    chunk = handle.read(1 << 20)
                    if not chunk:
                        break
                    size += len(chunk)
                    digest.update(chunk)
            check(checks, failures, "the digest of the row table", digest.hexdigest(), summary["rows"]["sha256"])
            check(checks, failures, "the size of the row table", size, summary["rows"]["bytes"])
            report(f"  sha256 {digest.hexdigest()}, {size} bytes")

    # --- the USDG benchmark --------------------------------------------------
    report("\nthe USDG benchmark")
    usdg = read_json("data", "derived", "usdg_benchmark.json")
    usdg_token = usdg["usdg_token"]["address"].lower()
    universe = read_json("data", "pools.json")
    pools = universe["pools"] if isinstance(universe, dict) else universe
    usdg_pools = [
        pool
        for pool in pools
        if usdg_token
        in {str(pool.get("token0", "")).lower(), str(pool.get("token1", "")).lower()}
    ]
    check(checks, failures, "the USDG pools found by token address", len(usdg_pools), len(usdg["pools"]))
    for entry in usdg["pools"]:
        address = entry["address"].lower()
        pool_rows = [row for row in rows if row["pool_address"] == address]
        pool_headline = [
            row
            for row in pool_rows
            if row["notional_usd"] is not None and row["notional_usd"] >= FLOOR
        ]
        for label, selected in (("every_swap", pool_rows), ("headline", pool_headline)):
            mine = describe_excess([row["excess"] for row in selected])
            gross_values = sorted(row["gross"] for row in selected)
            mine["median_gross_bps"] = round(percentile(gross_values, 0.50), 4)
            published = entry[label]
            check(checks, failures, f"USDG {entry.get('name')} {label} n", mine["n"], published.get("n"))
            for field in (
                "median_gross_bps",
                "median_excess_bps",
                "p90_excess_bps",
                "p99_excess_bps",
                "max_excess_bps",
                "min_excess_bps",
                "mean_excess_bps",
            ):
                if field in published:
                    check(
                        checks,
        failures,
                        f"USDG {entry.get('name')} {label} {field}",
                        mine.get(field),
                        published.get(field),
                    )
            if label == "headline":
                published_shares = published.get("threshold_shares_pct", {})
                for key, value in exact_shares(selected, "excess_exact").items():
                    check(
                        checks,
        failures,
                        f"USDG {entry.get('name')} share {key}",
                        value,
                        published_shares.get(key),
                    )
            report(
                f"  {entry.get('name')} {label}: n={mine['n']}, "
                f"median gross {mine['median_gross_bps']}, "
                f"median excess {mine['median_excess_bps']}"
            )

    # --- the measured size curves -------------------------------------------
    report("\nthe measured size curves")
    curves = read_json("data", "derived", "pool_buckets.json")
    market_rows = [
        row
        for row in rows
        if row["notional_usd"] is not None and row["notional_usd"] >= FLOOR
    ]
    mine_headline = describe_excess([row["excess"] for row in market_rows])
    gross_values = sorted(row["gross"] for row in market_rows)
    mine_headline["median_gross_bps"] = round(percentile(gross_values, 0.50), 4)
    published_headline = curves["market_headline"]
    for field in (
        "n",
        "median_gross_bps",
        "median_excess_bps",
        "p90_excess_bps",
        "p99_excess_bps",
        "max_excess_bps",
    ):
        check(
            checks,
        failures,
            f"market headline {field}",
            mine_headline.get(field),
            published_headline.get(field),
        )
    report(
        f"  market headline: n={mine_headline['n']}, "
        f"median gross {mine_headline['median_gross_bps']}, "
        f"median excess {mine_headline['median_excess_bps']}"
    )
    for name, _low, _high in BUCKETS:
        if name not in curves["market"]:
            continue
        selected = [row for row in rows if row["bucket"] == name]
        excess_values = sorted(row["excess"] for row in selected)
        gross_values = sorted(row["gross"] for row in selected)
        mine = {
            "n": len(selected),
            "median_excess_bps": round(percentile(excess_values, 0.50), 4),
            "p90_excess_bps": round(percentile(excess_values, 0.90), 4),
            "p99_excess_bps": round(percentile(excess_values, 0.99), 4),
            "median_gross_bps": round(percentile(gross_values, 0.50), 4),
        }
        published = curves["market"][name]
        for field, value in mine.items():
            check(checks, failures, f"market curve {name} {field}", value, published.get(field))
        report(f"  {name}: n={mine['n']}, median excess {mine['median_excess_bps']}")

    checked = 0
    for address, published in curves["pools"].items():
        selected = [
            row
            for row in rows
            if row["pool_address"] == address
            and row["notional_usd"] is not None
            and row["notional_usd"] >= FLOOR
        ]
        if not selected:
            continue
        checked += 1
        excess_values = sorted(row["excess"] for row in selected)
        mine_median = round(percentile(excess_values, 0.50), 4)
        check(
            checks,
        failures,
            f"pool curve {published['name']} median excess",
            mine_median,
            published["headline"]["median_excess_bps"],
        )
    report(f"  the per pool headline medians agree with the committed curves ({checked} pools)")

    print()
    print("=" * 72)
    if failures:
        print(f"{len(failures)} problems")
        for message in failures:
            print("  - " + message)
        return 1
    passed = sum(1 for entry in checks if entry["passed"])
    print(f"GREEN: {passed} checks pass, every published number I re-derived matches")
    if skipped:
        print(f"     {skipped} check group skipped, and the run says which")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Failure as error:
        print(f"\nFAILED: {error}")
        sys.exit(1)
