"""Check that the published M4 attribution reproduces.

The analysis in `data/derived/m4_attribution.json` is dated and
pinned to the windows it was written against. It is quoted in the README
and in section 5.11 of the paper, so a reader has to be able to rebuild it
and get the same numbers.

This script regenerates it into a temporary file, compares it with the
committed one, and fails if they differ. It needs the committed archive
and nothing else: no packages, no API keys, no network access and no gas.

    python scripts/verify_m4_attribution.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SCRIPT = os.path.join(ROOT, "scripts", "m4_attribution.py")
COMMITTED = os.path.join(ROOT, "data", "derived", "m4_attribution.json")


def main() -> int:
    if not os.path.exists(COMMITTED):
        print("the committed analysis is missing", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory(prefix="execution-index-m4-") as folder:
        output = os.path.join(folder, "m4_attribution.json")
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
        print("the M4 attribution does not reproduce", file=sys.stderr)
        for key in sorted(set(rebuilt) | set(committed)):
            if rebuilt.get(key) != committed.get(key):
                print(f"  differs: {key}", file=sys.stderr)
        return 1
    publication = committed.get("publication_label")
    print(f"the M4 attribution reproduces, publication {publication}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
