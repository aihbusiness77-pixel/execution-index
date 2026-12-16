"""Check that the published size curves reproduce.

The curves in `data/derived/pool_buckets.json` are what the `Check` page
estimates from. They are measured over the committed archive with the
method of the index, and they are pinned to the windows the published
snapshot covers.

This script regenerates them into a temporary file, compares them with the
committed one, and fails if they differ. It needs the committed archive
and nothing else: no packages, no API keys, no network access and no gas.

    python scripts/verify_pool_curves.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SCRIPT = os.path.join(ROOT, "scripts", "pool_buckets.py")
COMMITTED = os.path.join(ROOT, "data", "derived", "pool_buckets.json")


def main() -> int:
    if not os.path.exists(COMMITTED):
        print("the committed curves are missing", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory(prefix="execution-index-curves-") as folder:
        output = os.path.join(folder, "pool_buckets.json")
        result = subprocess.run(
            [sys.executable, SCRIPT, "--output", output],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            print(result.stderr[-2000:], file=sys.stderr)
            return 1
        with open(output, "r", encoding="utf-8") as handle:
            rebuilt = json.load(handle)
    with open(COMMITTED, "r", encoding="utf-8") as handle:
        committed = json.load(handle)
    if rebuilt != committed:
        print("the size curves do not reproduce", file=sys.stderr)
        for key in sorted(set(rebuilt) | set(committed)):
            if rebuilt.get(key) != committed.get(key):
                print(f"  differs: {key}", file=sys.stderr)
        return 1
    publication = committed.get("publication_label")
    headline = committed.get("market_headline", {})
    print(
        "the size curves reproduce, publication "
        f"{publication}, {len(committed.get('pools', {}))} pools, headline "
        f"{headline.get('n')} swaps, median excess "
        f"{headline.get('median_excess_bps')} bps"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
