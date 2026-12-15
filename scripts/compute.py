"""Compute the metrics and write the snapshot.

Usage:
    python scripts/compute.py --raw data/raw --archive data/archive --date 2026-12-14

Reads every raw record, computes M1 to M5, and writes
`snapshots/<date>.md` and `snapshots/<date>.json` with a diff against the
previous snapshot. That is the *series* snapshot: the automatic, dated
record of what the whole collection series measured.

With `--publish` the *published* snapshot is written instead, under
`snapshots/published/<date>.`, and the published derivation is rewritten:
`data/derived/summary.json` and `data/derived/swaps.csv.xz`. Those are the
artefacts the figures and the documents are built from, so they move only
when a publication is deliberate. The daily snapshot workflow runs without
it, and the series keeps growing around a published derivation that stays
exactly as it was.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from execution_index import dataset, metrics  # noqa: E402
from execution_index.pools import load_universe  # noqa: E402
from execution_index.snapshot import next_publication_label, write_snapshot  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", default="data/raw")
    parser.add_argument("--archive", default="data/archive")
    parser.add_argument("--derived", default="data/derived")
    parser.add_argument("--snapshots", default="snapshots")
    parser.add_argument("--pools", default="data/pools.json")
    parser.add_argument("--date", default=None)
    parser.add_argument(
        "--label",
        default=None,
        help="the label of the publication, which is the name of its files "
        "and the tag of its release; by default the date, or the date and "
        "the time when the day already carries a publication",
    )
    parser.add_argument(
        "--publish",
        action="store_true",
        help="rewrite the published derivation under data/derived as well",
    )
    parser.add_argument(
        "--windows",
        default=None,
        help="a comma separated list of the windows to compute over",
    )
    args = parser.parse_args()

    fee_map: dict[str, int] = {}
    try:
        for pool in load_universe(args.pools):
            fee_map[pool["address"]] = int(pool.get("fee_ppm", 0))
    except Exception:
        pass

    windows = None
    if args.windows:
        windows = [name.strip() for name in args.windows.split(",") if name.strip()]

    swaps = metrics.load_raw(
        args.raw,
        fee_map=fee_map,
        archive_directory=args.archive,
        windows=windows,
    )

    # The rows are written while the series is read, so a long series
    # never has to be held in memory. They are only kept when the
    # computation is over a small enough window for the older path to be
    # convenient, and they are only published when the snapshot is
    # published.
    rows_path = None
    if args.publish:
        os.makedirs(args.derived, exist_ok=True)
        rows_path = os.path.join(args.derived, "swaps.building.csv.xz")
    result = metrics.compute(swaps, collect_rows=False, csv_path=rows_path)
    if not result["coverage"]["swaps_measured"]:
        print("no raw records found", file=sys.stderr)
        return 1
    result["dataset"] = dataset.coverage(
        args.raw, args.archive, windows, args.date or datetime.date.today().isoformat()
    )

    label = args.label
    if label is None and args.publish:
        published_directory = os.path.join(args.snapshots, "published")
        label = next_publication_label(
            published_directory, result["dataset"].get("date", "")
        )

    paths = write_snapshot(
        result,
        args.snapshots,
        args.derived,
        args.date,
        publish=args.publish,
        label=label,
    )
    if rows_path and os.path.exists(rows_path):
        os.remove(rows_path)
    print(json.dumps(paths, indent=2))
    print(json.dumps(result["M1"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
