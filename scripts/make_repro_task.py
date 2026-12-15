"""Build the external reproduction task for the M1 metric.

The project asks for one thing more than anything else: an independent
implementation of M1, written by somebody else, whose output is diffed
against ours. `METHODOLOGY.md` section 5.5 and `CONTRIBUTING.md` both ask
for it, and so far the request was a request and not a task. A request
that carries no input data, no expected output and no precision rules is
a request that only a reader with a lot of patience can act on.

This script builds that task and freezes it in the repository:

    data/repro/m1_task_usdc_weth.csv        the input, the chain data only
    data/repro/m1_expected_usdc_weth.csv    the expected per-swap output
    data/repro/m1_expected_usdc_weth.json   the expected summary

The task is one pool over one block range on Arbitrum One. The input file
holds nothing but what the metric needs: the block, the log index, the
transaction hash, the pool and token addresses, the token decimals, the
swap amounts, the pool price, the fee, and the token price the collector
recorded, which the notional floor needs. There is no calldata, no venue
and no derived field, so an implementation cannot lean on any of the
project's own machinery.

The rules the implementation has to follow are in `docs/REPRODUCE-M1.md`,
and they are the rules the production code follows: exact rational
arithmetic, the reference price taken from the previous swap event in the
same pool, one rounding at the end, and the threshold shares counted on
the exact values rather than on the rounded ones.

Usage:

    python scripts/make_repro_task.py             build the package from the archive
    python scripts/make_repro_task.py --verify    recompute and compare, no archive read
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from execution_index import dataset, metrics  # noqa: E402
from execution_index.decode import (  # noqa: E402
    pool_price_from_sqrt,
    realized_price,
    shortfall_bps,
    shortfall_exact,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The task. One pool, one block range, one fee tier.
#
# The pool is the deepest pool in the frozen universe and its fee is
# fixed at 500 parts per million, so the task has no moving part beyond
# the measurement itself. The range starts at the first swap of that pool
# in the published series, which is why the first row of the input file
# has no reference price: it is the seed, exactly as the first swap of
# every pool is the seed in the production code.
TASK_NAME = "usdc_weth"
POOL_ADDRESS = "0xc6962004f452be9203591991d15f6b388e09e8d0"
FROM_BLOCK = 533063585
TO_BLOCK = 533113584

# The thresholds the shares are reported at. They are the pre-registered
# reporting thresholds, unchanged.
THRESHOLDS_BPS = (1, 5, 10, 50, 100)

INPUT_COLUMNS = (
    "block_number",
    "log_index",
    "tx_hash",
    "pool_address",
    "token0",
    "token1",
    "decimals0",
    "decimals1",
    "amount0",
    "amount1",
    "sqrt_price_x96",
    "fee_ppm",
    "price_token_in_usd",
)

EXPECTED_COLUMNS = (
    "block_number",
    "log_index",
    "tx_hash",
    "direction",
    "gross_bps",
    "excess_bps",
    "notional_usd",
    "in_headline",
)


def paths() -> dict[str, str]:
    directory = os.path.join(ROOT, "data", "repro")
    return {
        "input": os.path.join(directory, f"m1_task_{TASK_NAME}.csv"),
        "expected_csv": os.path.join(directory, f"m1_expected_{TASK_NAME}.csv"),
        "expected_json": os.path.join(directory, f"m1_expected_{TASK_NAME}.json"),
    }


def collect_from_archive() -> list[dict]:
    """Every swap of the task pool inside the task range, in chain order."""
    records = []
    for record, _count in dataset.iter_ordered_records(
        None, os.path.join(ROOT, "data", "archive")
    ):
        if str(record.get("pool_address", "")).lower() != POOL_ADDRESS:
            continue
        block = int(record["block_number"])
        if block < FROM_BLOCK or block > TO_BLOCK:
            continue
        records.append(
            {
                "block_number": block,
                "log_index": int(record["log_index"]),
                "tx_hash": str(record["tx_hash"]).lower(),
                "pool_address": str(record["pool_address"]).lower(),
                "token0": str(record["token0"]).lower(),
                "token1": str(record["token1"]).lower(),
                "decimals0": int(record["decimals0"]),
                "decimals1": int(record["decimals1"]),
                "amount0": str(int(record["amount0"])),
                "amount1": str(int(record["amount1"])),
                "sqrt_price_x96": str(int(record["sqrt_price_x96"])),
                "fee_ppm": int(record.get("fee_ppm", 0)),
                "price_token_in_usd": repr(record.get("price_token_in_usd")),
            }
        )
    return records


def read_input(path: str) -> list[dict]:
    records = []
    with open(path, "r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            records.append(
                {
                    "block_number": int(row["block_number"]),
                    "log_index": int(row["log_index"]),
                    "tx_hash": row["tx_hash"].lower(),
                    "pool_address": row["pool_address"].lower(),
                    "token0": row["token0"].lower(),
                    "token1": row["token1"].lower(),
                    "decimals0": int(row["decimals0"]),
                    "decimals1": int(row["decimals1"]),
                    "amount0": str(int(row["amount0"])),
                    "amount1": str(int(row["amount1"])),
                    "sqrt_price_x96": str(int(row["sqrt_price_x96"])),
                    "fee_ppm": int(row["fee_ppm"]),
                    "price_token_in_usd": repr(float(row["price_token_in_usd"])),
                }
            )
    return records


def measure(records: list[dict]) -> tuple[list[dict], dict]:
    """The M1 measurement over one pool, with the production arithmetic."""
    rows = []
    gross_values = []
    excess_values = []
    exact_excess = []
    headline_gross = []
    headline_excess = []
    headline_exact = []
    below_floor = 0
    last_sqrt = None
    for record in records:
        amount0 = int(record["amount0"])
        amount1 = int(record["amount1"])
        direction = "token0_in" if amount0 > 0 else "token1_in"
        if last_sqrt is None:
            # The seed: it has no reference price, so it is not scored.
            # The production code skips the first swap of a pool for the
            # same reason, and for the same reason it is not a loss.
            last_sqrt = int(record["sqrt_price_x96"])
            continue
        reference = pool_price_from_sqrt(
            last_sqrt, record["decimals0"], record["decimals1"]
        )
        realized = realized_price(
            amount0, amount1, record["decimals0"], record["decimals1"]
        )
        gross = shortfall_bps(realized, reference, direction)
        gross_num, gross_den = shortfall_exact(realized, reference, direction)
        fee_bps = record["fee_ppm"] / 100.0
        excess = gross - fee_bps
        excess_num = gross_num * 100 - record["fee_ppm"] * gross_den
        excess_den = gross_den * 100
        gross_values.append(gross)
        excess_values.append(excess)
        exact_excess.append((excess_num, excess_den))

        # The notional is the amount that came in, in whole tokens, times
        # the price the collector recorded for that token at collection
        # time. The floor is applied to it.
        if amount0 > 0:
            raw_in = abs(amount0)
            decimals = record["decimals0"]
        else:
            raw_in = abs(amount1)
            decimals = record["decimals1"]
        price = float(record["price_token_in_usd"])
        notional = (raw_in / (10 ** decimals)) * price
        in_headline = notional >= metrics.MIN_NOTIONAL_USD
        if in_headline:
            headline_gross.append(gross)
            headline_excess.append(excess)
            headline_exact.append((excess_num, excess_den))
        else:
            below_floor += 1

        rows.append(
            {
                "block_number": record["block_number"],
                "log_index": record["log_index"],
                "tx_hash": record["tx_hash"],
                "direction": direction,
                "gross_bps": f"{gross:.4f}",
                "excess_bps": f"{excess:.4f}",
                "notional_usd": repr(notional),
                "in_headline": "true" if in_headline else "false",
            }
        )
        last_sqrt = int(record["sqrt_price_x96"])

    summary = {
        "task": f"m1-{TASK_NAME}",
        "pool_address": POOL_ADDRESS,
        "from_block": FROM_BLOCK,
        "to_block": TO_BLOCK,
        "rows_in": len(records),
        "swaps_measured": len(rows),
        "fee_ppm": records[0]["fee_ppm"] if records else 0,
        "fee_bps": (records[0]["fee_ppm"] / 100.0) if records else 0.0,
        "min_notional_usd": metrics.MIN_NOTIONAL_USD,
        "unfiltered": {
            "swaps": len(rows),
            "gross": describe(gross_values),
            "excess": describe(excess_values),
            "threshold_shares_pct": threshold_shares(exact_excess),
        },
        "headline": {
            "swaps": len(headline_gross),
            "swaps_below_floor": below_floor,
            "gross": describe(headline_gross),
            "excess": describe(headline_excess),
            "threshold_shares_pct": threshold_shares(headline_exact),
        },
        "percentile_rule": "nearest rank, index = ceil(fraction * n) - 1",
        "rounding_rule": "one rounding at the end, to four decimal places, halves away from zero",
        "threshold_rule": "the shares are counted on the exact rational excess, not on the rounded value",
        "floor_rule": "notional_usd is the input amount in whole tokens times price_token_in_usd; the floor is notional_usd >= 100",
    }
    return rows, summary


def threshold_shares(exact_excess: list[tuple[int, int]]) -> dict:
    """The share of swaps worse than each threshold, on the exact values."""
    shares = {}
    for threshold in THRESHOLDS_BPS:
        count = 0
        for numerator, denominator in exact_excess:
            if numerator > threshold * denominator:
                count += 1
        shares[f"worse_than_{threshold}bps"] = (
            round(count * 100.0 / len(exact_excess), 4) if exact_excess else 0.0
        )
    return shares


def describe(values: list[float]) -> dict:
    """The summary of a column, with the production statistic definitions.

    The percentile rule is the production one: nearest rank, the value at
    index ``ceil(fraction * n) - 1`` of the ascending sorted values. The
    median is therefore the nearest rank median and not the mean of the
    two middle values, and an implementation that uses the other median
    will not match on an even count.
    """
    return metrics.describe(values)


def write_package(records: list[dict], rows: list[dict], summary: dict) -> None:
    os.makedirs(os.path.join(ROOT, "data", "repro"), exist_ok=True)
    target = paths()
    with open(target["input"], "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(INPUT_COLUMNS))
        writer.writeheader()
        for record in records:
            writer.writerow({key: record[key] for key in INPUT_COLUMNS})
    with open(target["expected_csv"], "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(EXPECTED_COLUMNS))
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    with open(target["expected_json"], "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2, sort_keys=True)
        handle.write("\n")


def verify() -> int:
    """Recompute the expected output from the committed input and compare."""
    target = paths()
    for key, path in target.items():
        if not os.path.exists(path):
            print(f"missing: {path}", file=sys.stderr)
            return 1
    records = read_input(target["input"])
    rows, summary = measure(records)
    problems = []

    with open(target["expected_csv"], "r", encoding="utf-8", newline="") as handle:
        expected_rows = list(csv.DictReader(handle))
    if len(expected_rows) != len(rows):
        problems.append(
            f"the expected table has {len(expected_rows)} rows, the measurement has {len(rows)}"
        )
    for index, (expected, computed) in enumerate(zip(expected_rows, rows)):
        for key in EXPECTED_COLUMNS:
            if str(expected[key]) != str(computed[key]):
                problems.append(f"row {index}: {key} is {expected[key]}, measured {computed[key]}")
                break

    with open(target["expected_json"], "r", encoding="utf-8") as handle:
        expected_summary = json.load(handle)
    if expected_summary != summary:
        for key in sorted(set(expected_summary) | set(summary)):
            if expected_summary.get(key) != summary.get(key):
                problems.append(
                    f"summary: {key} is {expected_summary.get(key)}, measured {summary.get(key)}"
                )

    if problems:
        for problem in problems[:20]:
            print(problem, file=sys.stderr)
        print(f"{len(problems)} differences", file=sys.stderr)
        return 1
    print(
        f"the task package is consistent: {summary['swaps_measured']} scored swaps, "
        f"gross median {summary['headline']['gross']['median']}, "
        f"excess median {summary['headline']['excess']['median']}"
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verify",
        action="store_true",
        help="recompute the expected output from the committed input and compare",
    )
    args = parser.parse_args()

    if args.verify:
        return verify()

    records = collect_from_archive()
    if not records:
        print("no records found in the archive for the task range", file=sys.stderr)
        return 1
    rows, summary = measure(records)
    write_package(records, rows, summary)
    print(
        f"wrote {len(records)} input rows and {len(rows)} expected rows for pool {POOL_ADDRESS}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
