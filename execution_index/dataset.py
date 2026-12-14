"""Reading the collected dataset.

The dataset lives in two places. The live directory holds the window the
collector is currently working on. The archive holds every window that has
already been collected, compressed, and it is the durable form: the
repository is the database, and a fresh checkout rebuilds every published
number from the archive alone.

The order is deterministic. The archive is read first, in file name order,
and the live directory second, so a record that exists in both is taken
from the archive and the result never depends on which window happened to
be copied where. The file names carry the collection timestamp, so the
archive order is chronological.

Nothing in this module interprets a record. It reads, it de-duplicates and
it orders. The metrics decide what a record means.
"""

from __future__ import annotations

import gzip
import json
import os
from typing import Any, Iterator

RAW_SUFFIX = ".ndjson"
ARCHIVE_SUFFIX = ".ndjson.gz"


def _paths(directory: str | None, suffix: str) -> list[str]:
    if not directory or not os.path.isdir(directory):
        return []
    return [
        os.path.join(directory, name)
        for name in sorted(os.listdir(directory))
        if name.endswith(suffix)
    ]


def window_paths(
    raw_directory: str | None = None, archive_directory: str | None = None
) -> list[tuple[str, bool]]:
    """Every window in the dataset, archive first, as (path, compressed)."""
    paths: list[tuple[str, bool]] = [
        (path, True) for path in _paths(archive_directory, ARCHIVE_SUFFIX)
    ]
    paths.extend((path, False) for path in _paths(raw_directory, RAW_SUFFIX))
    return paths


def iter_records(
    raw_directory: str | None = None, archive_directory: str | None = None
) -> Iterator[dict[str, Any]]:
    """Yield every record in the dataset, in file order."""
    for path, compressed in window_paths(raw_directory, archive_directory):
        opener = gzip.open if compressed else open
        with opener(path, "rt", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                yield json.loads(line)


def record_key(record: dict[str, Any]) -> tuple[str, str, int]:
    """The identity of a swap: one log of one transaction in one pool."""
    return (
        str(record["pool_address"]).lower(),
        str(record["tx_hash"]).lower(),
        int(record["log_index"]),
    )


def transaction_counts(
    raw_directory: str | None = None, archive_directory: str | None = None
) -> dict[str, int]:
    """How many swap events each transaction produced.

    A profile decoder is only allowed to attribute a bound to a pool when
    the transaction produced a single swap, so the count is needed before
    the calldata is decoded. It is counted in its own pass to keep the
    memory bounded: the records themselves are never held in memory.
    """
    counts: dict[str, int] = {}
    for record in iter_records(raw_directory, archive_directory):
        key = str(record["tx_hash"]).lower()
        counts[key] = counts.get(key, 0) + 1
    return counts


def window_stem(path: str) -> str:
    """The identity of a window, which is the same in the raw and the archive."""
    name = os.path.basename(path)
    if name.endswith(ARCHIVE_SUFFIX):
        return name[: -len(ARCHIVE_SUFFIX)]
    if name.endswith(RAW_SUFFIX):
        return name[: -len(RAW_SUFFIX)]
    return name


def window_ranges(
    raw_directory: str | None = None, archive_directory: str | None = None
) -> list[dict[str, Any]]:
    """The block range of every window, for gap detection.

    A collection gap is a hole in the series. It has to be reported rather
    than silently skipped, so the ranges are part of the published record.
    The window metadata is used when it is available, because it carries
    the range that was asked for rather than the range of the records that
    happened to exist.

    A window that exists both in the live directory and in the archive is
    one window, not two: the archive is the durable copy of the same
    collection.
    """
    ranges: dict[str, dict[str, Any]] = {}
    for path, compressed in window_paths(raw_directory, archive_directory):
        stem = window_stem(path)
        if stem in ranges:
            continue
        metadata = _metadata(path)
        if metadata is not None:
            ranges[stem] = {
                "window": os.path.basename(path),
                "archived": compressed,
                "from_block": metadata.get("from_block"),
                "to_block": metadata.get("to_block"),
                "records": metadata.get("records"),
                "requested": True,
            }
            continue
        first: int | None = None
        last: int | None = None
        records = 0
        opener = gzip.open if compressed else open
        with opener(path, "rt", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                record = json.loads(line)
                block = int(record["block_number"])
                records += 1
                if first is None or block < first:
                    first = block
                if last is None or block > last:
                    last = block
        ranges[stem] = {
            "window": os.path.basename(path),
            "archived": compressed,
            "from_block": first,
            "to_block": last,
            "records": records,
            "requested": False,
        }
    return [ranges[stem] for stem in sorted(ranges)]


def _metadata(path: str) -> dict[str, Any] | None:
    """The window metadata that travels with a window, if it is there."""
    if path.endswith(ARCHIVE_SUFFIX):
        candidate = path[: -len(ARCHIVE_SUFFIX)] + ".json"
    else:
        candidate = path[: -len(RAW_SUFFIX)] + ".json"
    if not os.path.exists(candidate):
        return None
    try:
        with open(candidate, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    return payload


def coverage(
    raw_directory: str | None = None, archive_directory: str | None = None
) -> dict[str, Any]:
    """What the dataset covers, and where it has holes.

    The windows are merged into the intervals they cover, and the holes
    between them are the gaps. A gap is not a rounding detail: it is a
    period of the chain that was not measured, and the reader has to be
    able to see it.
    """
    ranges = window_ranges(raw_directory, archive_directory)
    intervals = sorted(
        (int(entry["from_block"]), int(entry["to_block"]))
        for entry in ranges
        if entry["from_block"] is not None and entry["to_block"] is not None
    )
    merged: list[list[int]] = []
    for start, end in intervals:
        if merged and start <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])

    gaps = []
    for index in range(len(merged) - 1):
        gap_start = merged[index][1] + 1
        gap_end = merged[index + 1][0] - 1
        if gap_end >= gap_start:
            gaps.append(
                {
                    "from_block": gap_start,
                    "to_block": gap_end,
                    "blocks": gap_end - gap_start + 1,
                }
            )

    covered = sum(end - start + 1 for start, end in merged)
    span = 0
    if merged:
        span = merged[-1][1] - merged[0][0] + 1
    return {
        "windows": len(ranges),
        "archived_windows": sum(1 for entry in ranges if entry["archived"]),
        "first_block": merged[0][0] if merged else None,
        "last_block": merged[-1][1] if merged else None,
        "covered_blocks": covered,
        "span_blocks": span,
        "gaps": gaps,
        "gap_blocks": sum(gap["blocks"] for gap in gaps),
        "ranges": ranges,
    }
