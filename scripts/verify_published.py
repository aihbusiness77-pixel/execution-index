"""Check the published numbers against the numbers recomputed from the archive.

The archive is the database. This script rebuilds the metrics from it,
offline, with no network access, and compares them with the published
summary and the published snapshot. If the two differ, the repository is
not reproducing its own numbers, and that is a defect.

Usage:
    python scripts/verify_published.py
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from execution_index import dataset, metrics  # noqa: E402
from execution_index.pools import load_universe  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The envelope carries a generation time and the label of the publication.
# The metric tables do not. The row table is a release asset rather than a
# committed file, so its digest is checked against the file when the file
# is in the working tree and is otherwise left alone.
ENVELOPE_KEYS = ("generated_at", "rows", "publication_label")


def load_json(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", default=os.path.join(ROOT, "data", "archive"))
    parser.add_argument("--summary", default=os.path.join(ROOT, "data", "derived", "summary.json"))
    parser.add_argument("--pools", default=os.path.join(ROOT, "data", "pools.json"))
    args = parser.parse_args()

    fee_map = {
        pool["address"]: int(pool.get("fee_ppm", 0))
        for pool in load_universe(args.pools)
    }

    published = load_json(args.summary)

    # The published derivation is pinned to the windows it was computed
    # from. The archive keeps growing around it, so the check is against
    # those windows and not against the whole archive, which would be a
    # different measurement.
    windows = published.get("dataset", {}).get("window_names") or None

    swaps = metrics.load_raw(
        None, fee_map=fee_map, archive_directory=args.archive, windows=windows
    )
    result = metrics.compute(swaps, collect_rows=False)
    if not result["coverage"]["swaps_measured"]:
        print(f"the archive at {args.archive} holds no records", file=sys.stderr)
        return 1
    result["dataset"] = dataset.coverage(
        None,
        args.archive,
        windows,
        published.get("dataset", {}).get("date"),
    )

    for key in ENVELOPE_KEYS:
        published.pop(key, None)
        result.pop(key, None)
    result.pop("_rows", None)

    # The row table is not committed: it is attached to a release. When it
    # is in the working tree, its digest is checked against the digest the
    # published snapshot carries.
    rows = load_json(args.summary).get("rows")
    rows_path = os.path.join(ROOT, "data", "derived", rows["file"]) if rows else None
    rows_checked = "the row table is not in the working tree"
    if rows and rows_path and os.path.exists(rows_path):
        import hashlib

        digest = hashlib.sha256()
        with open(rows_path, "rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
        if digest.hexdigest() != rows["sha256"]:
            print(
                "the row table does not match the digest in the published summary",
                file=sys.stderr,
            )
            return 1
        rows_checked = "the row table matches the digest in the published summary"

    differences = []
    for section in sorted(set(published) | set(result)):
        before = published.get(section)
        after = result.get(section)
        if json.dumps(before, sort_keys=True) != json.dumps(after, sort_keys=True):
            differences.append(section)

    print(
        json.dumps(
            {
                "records_in_the_archive": result["coverage"]["swaps_measured"],
                "windows_checked": published.get("dataset", {}).get("window_names"),
                "sections_compared": len(published),
                "sections_that_differ": differences,
                "row_table": rows_checked,
            },
            indent=2,
        )
    )
    if differences:
        print(
            "the published numbers differ from the numbers recomputed from the archive: "
            + ", ".join(differences),
            file=sys.stderr,
        )
        return 1
    print("the published numbers are reproduced from the archive")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
