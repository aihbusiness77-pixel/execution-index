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

Every publication has a label. It is the date of the publication, and
when a day carries more than one publication, the date and the time of
the second one and of the ones after it: 2026-12-15, then
2026-12-15T091500Z. The label is the name of the snapshot files, the tag
of the release and the string the documents cite, so every publication
keeps its own row table and its own digest. Nothing is ever overwritten:
the script refuses to publish over a label that exists, and it refuses to
replace the asset of a release that exists.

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
sys.path.insert(0, ROOT)

from execution_index import dataset  # noqa: E402
from execution_index.snapshot import next_publication_label  # noqa: E402

# The release that carries the published row table.
RELEASE_PREFIX = "data-"

# The directory that holds the publications.
PUBLISHED = os.path.join(ROOT, "snapshots", "published")

# The archive, which is the database.
ARCHIVE = os.path.join(ROOT, "data", "archive")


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


def read_published(label: str) -> dict | None:
    """The publication with this label, if it exists."""
    path = os.path.join(PUBLISHED, f"{label}.json")
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def archive_window_names() -> list[str]:
    """Every window in the archive, oldest collection first."""
    return [
        dataset.window_stem(path)
        for path in dataset.window_paths(None, ARCHIVE)
    ]


def same_publication(before: dict, after: dict) -> bool:
    """Whether two payloads are the same publication.

    The generation time is the only thing that is allowed to differ: it
    says when the publication was computed, not what it says.
    """
    left = {key: value for key, value in before.items() if key != "generated_at"}
    right = {key: value for key, value in after.items() if key != "generated_at"}
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def released_digest(tag: str) -> str | None:
    """The digest of the row table a release carries, if it carries one."""
    result = subprocess.run(
        ["gh", "release", "view", tag, "--json", "assets"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return None
    try:
        assets = json.loads(result.stdout).get("assets", [])
    except json.JSONDecodeError:
        return None
    for asset in assets:
        if asset.get("name") == "swaps.csv.xz":
            return str(asset.get("digest") or "")
    return None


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
    parser.add_argument(
        "--date",
        required=True,
        help="the date of the publication",
    )
    parser.add_argument(
        "--label",
        default=None,
        help="the label of the publication, which is the name of its files "
        "and the tag of its release; by default the date, or the date and "
        "the time when the day already carries a publication",
    )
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

    # The label is decided before anything is written, so that the
    # snapshot, the summary, the release and the documents all name the
    # same publication.
    label = args.label or next_publication_label(PUBLISHED, args.date)
    existing = read_published(label)

    # The windows are resolved before anything is computed. The archive
    # keeps growing while a publication is being made, and a publication
    # that named a different set of windows than the one it was computed
    # from would not be reproducible.
    if args.windows == "all":
        windows = archive_window_names()
    elif args.windows:
        windows = [name.strip() for name in args.windows.split(",") if name.strip()]
    elif existing:
        # A publication that is being resumed keeps the windows it names.
        windows = list(existing.get("dataset", {}).get("window_names") or [])
    else:
        windows = windows_from_the_published_summary()

    compute = [
        sys.executable,
        "scripts/compute.py",
        "--publish",
        "--date",
        args.date,
        "--label",
        label,
    ]
    if windows:
        compute.extend(["--windows", ",".join(windows)])
    run(compute)

    rows_path = os.path.join(ROOT, "data", "derived", "swaps.csv.xz")
    summary_path = os.path.join(ROOT, "data", "derived", "summary.json")
    with open(summary_path, "r", encoding="utf-8") as handle:
        summary = json.load(handle)
    if summary.get("publication_label") != label:
        print(
            "the published summary does not carry the label of the "
            "publication, so nothing was uploaded",
            file=sys.stderr,
        )
        return 1
    if existing is not None and not same_publication(existing, summary):
        print(
            f"the publication {label} exists and says something else. A "
            "publication is immutable: choose another label, or let the "
            "script pick one.",
            file=sys.stderr,
        )
        return 1

    run([sys.executable, "scripts/figures.py"])
    run([sys.executable, "scripts/sync_app.py"])

    tag = f"{RELEASE_PREFIX}{label}"
    if not args.no_upload and os.path.exists(rows_path):
        notes = release_notes(label, summary)
        notes_path = os.path.join(
            os.environ.get("TEMP", "."), f"execution-index-release-{label}.md"
        )
        with open(notes_path, "w", encoding="utf-8") as handle:
            handle.write(notes)
        released = subprocess.run(
            ["gh", "release", "view", tag],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        if released.returncode == 0:
            # A release that already exists carries the row table of a
            # publication that was already made. Replacing the file would
            # break the promise that a published table is immutable, and
            # the reader who downloaded it would be left with a file that
            # no longer matches the digest in the snapshot. When the file
            # is the one this publication names, the release is already
            # the right one and nothing is done.
            digest = released_digest(tag)
            published_digest = str(summary.get("rows", {}).get("sha256") or "")
            if digest == f"sha256:{published_digest}":
                print(
                    f"the release {tag} already carries the row table of "
                    "this publication"
                )
            else:
                print(
                    f"the release {tag} already exists, so its row table is "
                    "left alone. A publication is immutable.",
                    file=sys.stderr,
                )
                return 1
        else:
            run(
                [
                    "gh",
                    "release",
                    "create",
                    tag,
                    "--title",
                    f"Execution Index row table, {label}",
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
                f"publish: the series as of {label}",
            ]
        )
        run(["git", "push", "origin", "main"])

    print()
    print(f"published {label}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
