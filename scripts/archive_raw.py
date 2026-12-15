"""Compress a collected raw window into the durable archive.

The live collector writes an NDJSON window every cycle. Those windows are
large, because each record carries the transaction calldata, and they are
rewritten constantly. The archive is the durable form: one compressed file
per window, append only.

The archive uses LZMA rather than gzip. On the collected data it is about
a third smaller, which matters because the archive grows by several
megabytes a day and the repository is the database.

Usage:
    python scripts/archive_raw.py --raw data/raw --archive data/archive

The script is idempotent. A window that is already in the archive is left
alone, and the archive is never rewritten.
"""

from __future__ import annotations

import argparse
import json
import lzma
import os
import shutil
import sys

# The compressor and its level. Level six is a good trade: it is close to
# the size of level nine and much faster.
COMPRESSOR = "xz"
PRESET = 6


def archive_window(path: str, archive_dir: str) -> dict:
    """Compress one NDJSON window into the archive."""
    name = os.path.basename(path)
    if not name.endswith(".ndjson"):
        raise ValueError(f"{path} is not an NDJSON window")
    stem = name[: -len(".ndjson")]
    target = os.path.join(archive_dir, f"{stem}.ndjson.xz")
    if os.path.exists(target):
        return {"window": name, "status": "already archived", "path": target}

    records = 0
    with open(path, "rb") as source, lzma.open(
        target, "wb", format=lzma.FORMAT_XZ, preset=PRESET
    ) as sink:
        for line in source:
            if line.strip():
                records += 1
            sink.write(line)

    # The window metadata travels with the window.
    metadata_source = os.path.join(os.path.dirname(path), f"{stem}.json")
    metadata_target = os.path.join(archive_dir, f"{stem}.json")
    if os.path.exists(metadata_source) and not os.path.exists(metadata_target):
        shutil.copyfile(metadata_source, metadata_target)

    return {
        "window": name,
        "status": "archived",
        "path": target,
        "records": records,
        "raw_bytes": os.path.getsize(path),
        "archived_bytes": os.path.getsize(target),
    }


def rebuild_index(archive_dir: str) -> dict:
    """Rebuild the index from the windows that are in the archive.

    The index is a description of the archive, not a separate record. It
    can always be rebuilt from the windows and their metadata, so a
    disagreement is a defect that is repaired rather than accumulated.

    This needs the whole archive, so it belongs to the snapshot job and
    not to the collection job, which only has the window it just wrote.
    """
    windows = []
    for name in sorted(os.listdir(archive_dir)):
        if not (name.endswith(".ndjson.xz") or name.endswith(".ndjson.gz")):
            continue
        stem = name[: name.index(".ndjson")]
        entry = {
            "window": stem + ".ndjson",
            "archived_bytes": os.path.getsize(os.path.join(archive_dir, name)),
            "file": name,
        }
        metadata_path = os.path.join(archive_dir, stem + ".json")
        if os.path.exists(metadata_path):
            with open(metadata_path, "r", encoding="utf-8") as handle:
                metadata = json.load(handle)
            for key in (
                "from_block",
                "to_block",
                "blocks",
                "pools",
                "records",
                "collected_at",
            ):
                if key in metadata:
                    entry[key] = metadata[key]
        windows.append(entry)
    return {"compressor": COMPRESSOR, "windows": windows}


def update_index(archive_dir: str, results: list[dict]) -> dict:
    """Add the windows that were just archived to the index.

    The index is updated rather than rebuilt, because the collection job
    has a sparse checkout and cannot see the windows that are already in
    the archive. The snapshot job rebuilds the whole index from the
    archive, so the index is authoritative after every snapshot.
    """
    index_path = os.path.join(archive_dir, "index.json")
    index = {"compressor": COMPRESSOR, "windows": []}
    if os.path.exists(index_path):
        with open(index_path, "r", encoding="utf-8") as handle:
            index = json.load(handle)
    windows = {
        entry["window"]: entry for entry in index.get("windows", [])
    }
    for result in results:
        if result.get("status") != "archived":
            continue
        stem = result["window"][: -len(".ndjson")]
        entry = {
            "window": result["window"],
            "archived_bytes": result.get("archived_bytes"),
            "file": os.path.basename(result.get("path", stem + ".ndjson.xz")),
        }
        metadata_path = os.path.join(archive_dir, stem + ".json")
        if os.path.exists(metadata_path):
            with open(metadata_path, "r", encoding="utf-8") as handle:
                metadata = json.load(handle)
            for key in (
                "from_block",
                "to_block",
                "blocks",
                "pools",
                "records",
                "collected_at",
            ):
                if key in metadata:
                    entry[key] = metadata[key]
        windows[result["window"]] = entry
    index["windows"] = [windows[name] for name in sorted(windows)]
    index["compressor"] = COMPRESSOR
    with open(index_path, "w", encoding="utf-8") as handle:
        json.dump(index, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return index


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", default="data/raw")
    parser.add_argument("--archive", default="data/archive")
    parser.add_argument(
        "--remove",
        action="store_true",
        help="delete the raw window after it has been archived",
    )
    parser.add_argument(
        "--reindex",
        action="store_true",
        help="rebuild the index from the archive and do nothing else",
    )
    parser.add_argument(
        "--no-index",
        action="store_true",
        help="do not write the archive index; the index is a description of "
        "the archive that grows with every window, and the collection job "
        "does not commit it, because rewriting it on every cycle would add "
        "a copy of it to the history every ten minutes",
    )
    args = parser.parse_args()

    if args.reindex:
        index = rebuild_index(args.archive)
        index_path = os.path.join(args.archive, "index.json")
        with open(index_path, "w", encoding="utf-8") as handle:
            json.dump(index, handle, indent=2, sort_keys=True)
            handle.write("\n")
        print(json.dumps({"archive": args.archive, "windows": len(index["windows"])}, indent=2))
        return 0

    if not os.path.isdir(args.raw):
        print(f"{args.raw} does not exist", file=sys.stderr)
        return 1
    os.makedirs(args.archive, exist_ok=True)

    results = []
    for name in sorted(os.listdir(args.raw)):
        if not name.endswith(".ndjson"):
            continue
        path = os.path.join(args.raw, name)
        result = archive_window(path, args.archive)
        results.append(result)
        if args.remove and result["status"] == "archived":
            os.remove(path)
            result["raw_removed"] = True
            metadata = path[: -len(".ndjson")] + ".json"
            if os.path.exists(metadata):
                os.remove(metadata)

    if args.no_index:
        windows = []
        for name in sorted(os.listdir(args.archive)):
            if name.endswith(".ndjson.xz") or name.endswith(".ndjson.gz"):
                windows.append(name)
        print(
            json.dumps(
                {
                    "archive": args.archive,
                    "windows": len(windows),
                    "index": "not written",
                },
                indent=2,
            )
        )
        return 0

    index = update_index(args.archive, results)
    print(
        json.dumps(
            {
                "archive": args.archive,
                "windows": len(index["windows"]),
                "bytes": sum(
                    os.path.getsize(os.path.join(args.archive, name))
                    for name in os.listdir(args.archive)
                    if name.endswith(".ndjson.xz") or name.endswith(".ndjson.gz")
                ),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
