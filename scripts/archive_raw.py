"""Compress a collected raw window into the durable archive.

The live collector writes an NDJSON window every cycle. Those windows are
large, because each record carries the transaction calldata, and they are
rewritten constantly. The archive is the durable form: one gzip file per
window, append only, compressed by about twenty to one.

Usage:
    python scripts/archive_raw.py --raw data/raw --archive data/archive

The script is idempotent. A window that is already in the archive is left
alone, and the archive is never rewritten.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
import sys


def archive_window(path: str, archive_dir: str) -> dict:
    """Compress one NDJSON window into the archive."""
    name = os.path.basename(path)
    if not name.endswith(".ndjson"):
        raise ValueError(f"{path} is not an NDJSON window")
    stem = name[: -len(".ndjson")]
    target = os.path.join(archive_dir, f"{stem}.ndjson.gz")
    if os.path.exists(target):
        return {"window": name, "status": "already archived", "path": target}

    records = 0
    with open(path, "rb") as source, gzip.open(target, "wb", compresslevel=9) as sink:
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", default="data/raw")
    parser.add_argument("--archive", default="data/archive")
    parser.add_argument(
        "--remove",
        action="store_true",
        help="delete the raw window after it has been archived",
    )
    args = parser.parse_args()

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

    index_path = os.path.join(args.archive, "index.json")
    index = {"windows": []}
    if os.path.exists(index_path):
        with open(index_path, "r", encoding="utf-8") as handle:
            index = json.load(handle)
    known = {entry["window"] for entry in index.get("windows", [])}
    for result in results:
        if result["window"] in known:
            continue
        index["windows"].append(
            {
                key: value
                for key, value in result.items()
                if key not in ("status", "raw_removed")
            }
        )
    index["windows"].sort(key=lambda entry: entry["window"])
    with open(index_path, "w", encoding="utf-8") as handle:
        json.dump(index, handle, indent=2, sort_keys=True)
        handle.write("\n")

    print(
        json.dumps(
            {
                "archive": args.archive,
                "windows": len(index["windows"]),
                "bytes": sum(
                    os.path.getsize(os.path.join(args.archive, name))
                    for name in os.listdir(args.archive)
                    if name.endswith(".ndjson.gz")
                ),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
