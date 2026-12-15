"""Compare the published summary with a recomputation from the archive.

The question this answers is narrow: after the archive was converted to
decimal strings, did the measurement move? It must not have. Only the
storage facts may differ, because the files are a different size.

Usage:
    python scripts/compare_published.py
"""

from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from execution_index import dataset, metrics  # noqa: E402
from execution_index.pools import load_universe  # noqa: E402

ARCHIVE = os.path.join(ROOT, "data", "archive")
SUMMARY = os.path.join(ROOT, "data", "derived", "summary.json")


def fee_map() -> dict[str, int]:
    return {
        pool["address"]: int(pool.get("fee_ppm", 0))
        for pool in load_universe(os.path.join(ROOT, "data", "pools.json"))
    }


def main() -> int:
    with open(SUMMARY, encoding="utf-8") as handle:
        published = json.load(handle)
    windows = published.get("dataset", {}).get("window_names") or []
    date = published.get("dataset", {}).get("date")

    swaps = metrics.load_raw(
        None, fee_map=fee_map(), archive_directory=ARCHIVE, windows=windows
    )
    result = metrics.compute(swaps)
    result["dataset"] = dataset.coverage(None, ARCHIVE, windows, date)

    left = {key: value for key, value in published.items() if key != "generated_at"}
    right = {key: value for key, value in result.items() if key != "generated_at"}
    right.pop("_rows", None)

    differences = []

    def walk(prefix: str, left_value, right_value) -> None:
        if isinstance(left_value, dict) and isinstance(right_value, dict):
            for key in sorted(set(left_value) | set(right_value)):
                walk(f"{prefix}.{key}", left_value.get(key), right_value.get(key))
            return
        if json.dumps(left_value, sort_keys=True) != json.dumps(
            right_value, sort_keys=True
        ):
            differences.append((prefix, left_value, right_value))

    walk("", left, right)
    print(f"differences: {len(differences)}")
    for prefix, before, after in differences:
        print(f"  {prefix}: {before} -> {after}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
