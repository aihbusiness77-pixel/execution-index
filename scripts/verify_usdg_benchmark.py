"""Check that the published USDG benchmark reproduces.

The benchmark in `data/derived/usdg_benchmark.json` is dated and pinned to
the windows it was written against. It is quoted in the README, in section
5.10 of the paper and on the `Check` page, so a reader has to be able to
rebuild it and get the same numbers.

This script regenerates it into a temporary file, compares it with the
committed one, and fails if they differ. It needs the committed archive
and nothing else: no packages, no API keys, no network access and no gas.

    python scripts/verify_usdg_benchmark.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SCRIPT = os.path.join(ROOT, "scripts", "usdg_benchmark.py")
COMMITTED = os.path.join(ROOT, "data", "derived", "usdg_benchmark.json")


def main() -> int:
    if not os.path.exists(COMMITTED):
        print("the committed benchmark is missing", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory(prefix="execution-index-usdg-") as folder:
        output = os.path.join(folder, "usdg_benchmark.json")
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
        print("the USDG benchmark does not reproduce", file=sys.stderr)
        for key in sorted(set(rebuilt) | set(committed)):
            if rebuilt.get(key) != committed.get(key):
                print(f"  differs: {key}", file=sys.stderr)
        return 1
    publication = committed.get("publication_label")
    headline = committed.get("combined", {}).get("headline", {})
    print(
        "the USDG benchmark reproduces, publication "
        f"{publication}, {headline.get('n')} headline swaps, median excess "
        f"{headline.get('median_excess_bps')} bps"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
