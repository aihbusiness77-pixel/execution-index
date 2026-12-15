"""Publish the current state of the series.

A publication is a deliberate act, and this is the command that performs
it. It does four things, in order:

1. Computes the metrics over the windows that are named, and writes the
   published snapshot and the published derivation: the summary, the row
   table and the diff against the previous publication.
2. Draws the figures from the published numbers.
3. Attaches the row table to a release. The table is not committed to the
   repository: it is about three hundred and fifty bytes a row and the
   series grows by about a hundred thousand rows a day, so committing it
   would add hundreds of megabytes to every publication. The release
   asset is immutable and its digest is published in the snapshot, so a
   reader can check the file they downloaded against the numbers they
   read.
4. Commits the published artefacts and pushes them.

Usage:
    python scripts/publish.py --date 2026-12-15
    python scripts/publish.py --date 2026-12-15 --windows a,b,c
    python scripts/publish.py --date 2026-12-15 --no-upload --no-push
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The release that carries the published row table.
RELEASE_PREFIX = "data-"


def run(command: list[str], capture: bool = False) -> subprocess.CompletedProcess:
    print()
    print("$ " + " ".join(command))
    print()
    result = subprocess.run(command, cwd=ROOT, capture_output=capture, text=True)
    if result.returncode != 0:
        if capture and result.stderr:
            print(result.stderr)
        if capture and result.stdout:
            print(result.stdout)
        raise SystemExit(result.returncode)
    return result


def windows_from_the_published_summary() -> list[str]:
    """The windows the last publication covered."""
    path = os.path.join(ROOT, "data", "derived", "summary.json")
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as handle:
        summary = json.load(handle)
    return list(summary.get("dataset", {}).get("window_names") or [])


def release_notes(date: str, summary: dict) -> str:
    dataset = summary.get("dataset", {})
    m1 = summary.get("M1", {})
    excess = m1.get("excess_beyond_disclosed_fee", {})
    return "\n".join(
        [
            f"Execution Index: the published row table for {date}.",
            "",
            "One row per swap, with the price the swap faced, the price it got,",
            "the shortfall in basis points, the fee that was charged and the",
            "trader's own output bound where it could be recovered.",
            "",
            f"- swaps: {dataset.get('swaps_measured', 0):,}",
            f"- blocks: {dataset.get('blocks_covered', 0):,}",
            f"- pools: {dataset.get('pools', 0)}",
            f"- median excess shortfall: {excess.get('median')} bps",
            "",
            "The file is LZMA compressed CSV. Read it with:",
            "",
            "    xz -dc swaps.csv.xz",
            "",
            "It is regenerated from the archive in the repository by:",
            "",
            f"    python scripts/publish.py --date {date}",
            "",
            "The digest of this file is published in the snapshot that",
            "describes it, in `snapshots/published/`.",
            "",
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", required=True, help="the date of the publication")
    parser.add_argument(
        "--windows",
        default=None,
        help="the windows to publish, comma separated; by default the whole "
        "collected series",
    )
    parser.add_argument(
        "--no-upload",
        action="store_true",
        help="do not attach the row table to a release",
    )
    parser.add_argument(
        "--no-push",
        action="store_true",
        help="do not commit and push the published artefacts",
    )
    parser.add_argument(
        "--no-check",
        action="store_true",
        help="do not check that the documents quote the published numbers",
    )
    args = parser.parse_args()

    windows = args.windows
    if windows is None:
        windows = ",".join(windows_from_the_published_summary())
    elif windows == "all":
        windows = None

    compute = [
        sys.executable,
        "scripts/compute.py",
        "--publish",
        "--date",
        args.date,
    ]
    if windows:
        compute.extend(["--windows", windows])
    run(compute)
    run([sys.executable, "scripts/figures.py"])
    run([sys.executable, "scripts/sync_app.py"])

    rows_path = os.path.join(ROOT, "data", "derived", "swaps.csv.xz")
    summary_path = os.path.join(ROOT, "data", "derived", "summary.json")
    with open(summary_path, "r", encoding="utf-8") as handle:
        summary = json.load(handle)

    tag = f"{RELEASE_PREFIX}{args.date}"
    if not args.no_upload and os.path.exists(rows_path):
        notes = release_notes(args.date, summary)
        notes_path = os.path.join(
            os.environ.get("TEMP", "."), f"execution-index-release-{args.date}.md"
        )
        with open(notes_path, "w", encoding="utf-8") as handle:
            handle.write(notes)
        existing = subprocess.run(
            ["gh", "release", "view", tag],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        if existing.returncode == 0:
            run(
                [
                    "gh",
                    "release",
                    "upload",
                    tag,
                    rows_path,
                    "--clobber",
                ]
            )
        else:
            run(
                [
                    "gh",
                    "release",
                    "create",
                    tag,
                    "--title",
                    f"Execution Index row table, {args.date}",
                    "--notes-file",
                    notes_path,
                    rows_path,
                ]
            )

    # The documents quote the published numbers in prose, and a publication
    # that moves them leaves the prose stale. The citation check finds the
    # stale claims before anything is committed, so the repository never
    # holds a publication that its own documents contradict.
    if not args.no_check:
        try:
            run(
                [
                    sys.executable,
                    "-m",
                    "unittest",
                    "discover",
                    "-s",
                    "tests",
                    "-p",
                    "test_citations.py",
                ],
                capture=True,
            )
        except SystemExit:
            print()
            print(
                "The documents quote the numbers of the previous publication.\n"
                "Update README.md, paper/index.md and DECK.md with the new\n"
                "numbers, then run this command again. Nothing was committed."
            )
            raise

    if not args.no_push:
        run(
            [
                "git",
                "add",
                "data/derived/summary.json",
                "snapshots/published",
                "paper/figures",
                "app/app.js",
                "app/index.html",
            ]
        )
        run(
            [
                "git",
                "commit",
                "-m",
                f"publish: the series as of {args.date}",
            ]
        )
        run(["git", "push", "origin", "main"])

    print()
    print(f"published {args.date}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
