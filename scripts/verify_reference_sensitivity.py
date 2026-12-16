"""Check that the published reference price sensitivity reproduces.

The analysis in `data/derived/reference_sensitivity.json` is dated and
pinned to the windows it was written against. It is quoted in the README
and in section 5.9 of the paper, so a reader has to be able to rebuild it
and get the same numbers.

This script regenerates it into a temporary file, compares it with the
committed one, and fails if they differ. It needs the committed archive
and nothing else: no packages, no API keys, no network access and no gas.

    python scripts/verify_reference_sensitivity.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SCRIPT = os.path.join(ROOT, "scripts", "reference_sensitivity.py")
COMMITTED = os.path.join(ROOT, "data", "derived", "reference_sensitivity.json")


def main() -> int:
    if not os.path.exists(COMMITTED):
        print("the committed analysis is missing", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory(prefix="execution-index-sensitivity-") as folder:
        output = os.path.join(folder, "reference_sensitivity.json")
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
        print("the reference price sensitivity does not reproduce", file=sys.stderr)
        for key in sorted(set(rebuilt) | set(committed)):
            if rebuilt.get(key) != committed.get(key):
                print(f"  differs: {key}", file=sys.stderr)
        return 1
    publication = committed.get("publication_label")
    print(f"the reference price sensitivity reproduces, publication {publication}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
