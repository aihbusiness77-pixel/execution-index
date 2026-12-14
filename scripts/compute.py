"""Compute the metrics and write the snapshot.

Usage:
    python scripts/compute.py --raw data/raw --date 2026-12-14

Reads every raw record, computes M1 to M5, writes `data/derived/summary.json`,
`data/derived/swaps.csv` and `snapshots/<date>.md` with a diff against the
previous snapshot.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from execution_index import dataset, metrics  # noqa: E402
from execution_index.pools import load_universe  # noqa: E402
from execution_index.snapshot import write_snapshot  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", default="data/raw")
    parser.add_argument("--archive", default="data/archive")
    parser.add_argument("--derived", default="data/derived")
    parser.add_argument("--snapshots", default="snapshots")
    parser.add_argument("--pools", default="data/pools.json")
    parser.add_argument("--date", default=None)
    args = parser.parse_args()

    fee_map: dict[str, int] = {}
    try:
        for pool in load_universe(args.pools):
            fee_map[pool["address"]] = int(pool.get("fee_ppm", 0))
    except Exception:
        pass

    swaps = metrics.load_raw(args.raw, fee_map=fee_map, archive_directory=args.archive)
    if not swaps:
        print("no raw records found", file=sys.stderr)
        return 1
    result = metrics.compute(swaps)
    result["dataset"] = dataset.coverage(args.raw, args.archive)
    paths = write_snapshot(result, args.snapshots, args.derived, args.date)
    print(json.dumps(paths, indent=2))
    print(json.dumps(result["M1"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
