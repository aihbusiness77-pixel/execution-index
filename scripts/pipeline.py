"""Run the whole measurement pipeline end to end.

The order matters.

1. Collect. The raw swap records are read from the chain, the pool fees are
   sampled on chain, the transaction calldata is fetched and the prices are
   refreshed.
2. Build the calldata profiles. The position of the trader's output bound is
   located empirically on the first half of the dataset and checked on the
   second, disjoint half.
3. Compute. The metrics are computed over the whole dataset and a dated
   snapshot is written.
4. Draw. The paper's figures are regenerated from the published row table
   and the published summary.

The trader's output bound is not written into the raw record. It is decoded
when the dataset is read, so the archive is never rewritten when the decoder
improves, and the improvement shows up as a diff of the derived rows on the
same block range.

The same command reproduces the published numbers from the chain, with no
paid service and no private data.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(command: list[str]) -> None:
    print()
    print("$ " + " ".join(command))
    print()
    result = subprocess.run(command, cwd=ROOT)
    if result.returncode != 0:
        raise SystemExit(result.returncode)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--blocks",
        type=int,
        default=20_000,
        help="the largest collection window, in blocks",
    )
    parser.add_argument("--raw", default="data/raw")
    parser.add_argument("--archive", default="data/archive")
    parser.add_argument("--date", default=None)
    parser.add_argument(
        "--skip-collect",
        action="store_true",
        help="reuse the raw data already in the raw directory",
    )
    args = parser.parse_args()

    if not args.skip_collect:
        run(
            [
                sys.executable,
                "scripts/collect.py",
                "--blocks",
                str(args.blocks),
                "--out",
                args.raw,
            ]
        )

    run(
        [
            sys.executable,
            "scripts/build_calldata_profiles.py",
            "--raw",
            args.raw,
            "--archive",
            args.archive,
            "--split",
        ]
    )

    compute = [
        sys.executable,
        "scripts/compute.py",
        "--raw",
        args.raw,
        "--archive",
        args.archive,
    ]
    if args.date:
        compute.extend(["--date", args.date])
    run(compute)
    run([sys.executable, "scripts/figures.py"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
