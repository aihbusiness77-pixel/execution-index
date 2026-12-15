"""Does the published measurement survive the loss of the transaction calldata?

The archive could stop storing the calldata if the decoded trader's bound
is already in the record. This checks that claim: it computes the metrics
over the same windows twice, once with the calldata and once with the
calldata removed, and compares the two results section by section.

The answer is published in `DECISIONS.md` D27: the metrics are identical
except M3, because the empirical profiles were located after some of the
windows were collected, so the stored decoding of those windows predates
them. The rule that follows from that measurement is in the same
decision.

Usage:
    python scripts/check_calldata_pruning.py
    python scripts/check_calldata_pruning.py --windows a,b,c
"""

from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from execution_index import dataset, metrics  # noqa: E402
from execution_index.pools import load_universe  # noqa: E402

ARCHIVE = os.path.join(ROOT, "data", "archive")

original = dataset.iter_window_records
strip = False


def maybe_stripped(path):
    for record in original(path):
        if strip:
            record.pop("tx_input", None)
        yield record


dataset.iter_window_records = maybe_stripped

universe = load_universe(os.path.join(ROOT, "data", "pools.json"))
fee_map = {pool["address"]: int(pool.get("fee_ppm", 0)) for pool in universe}


def compute(windows):
    swaps = list(
        metrics.load_raw(
            None, fee_map=fee_map, archive_directory=ARCHIVE, windows=windows
        )
    )
    result = metrics.compute(swaps)
    result["dataset"] = dataset.coverage(None, ARCHIVE, windows)
    return result


def published_windows() -> list[str]:
    path = os.path.join(ROOT, "data", "derived", "summary.json")
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as handle:
        summary = json.load(handle)
    return list(summary.get("dataset", {}).get("window_names") or [])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--windows",
        default=None,
        help="the windows to check, comma separated; by default the windows "
        "the published snapshot covers",
    )
    args = parser.parse_args()

    windows = None
    if args.windows == "all":
        windows = None
    elif args.windows:
        windows = [name.strip() for name in args.windows.split(",") if name.strip()]
    else:
        windows = published_windows() or None

    strip = False
    with_calldata = compute(windows)
    strip = True
    without_calldata = compute(windows)

    differences = []
    for key in sorted(set(with_calldata) | set(without_calldata)):
        if key in ("dataset", "generated_at"):
            continue
        if with_calldata.get(key) != without_calldata.get(key):
            differences.append(key)

    print(
        json.dumps(
            {
                "windows": windows or "all",
                "sections_compared": len(set(with_calldata) | set(without_calldata)) - 1,
                "sections_that_differ": differences,
                "m3_bounded_swaps_with_calldata": with_calldata["M3"]["bounded_swaps"],
                "m3_bounded_swaps_without_calldata": without_calldata["M3"]["bounded_swaps"],
                "m1_median_with": with_calldata["M1"]["excess_beyond_disclosed_fee"]["median"],
                "m1_median_without": without_calldata["M1"]["excess_beyond_disclosed_fee"]["median"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
