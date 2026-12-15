"""Reading the collected dataset.

The dataset lives in two places. The live directory holds the window the
collector is currently working on. The archive holds every window that has
already been collected, compressed, and it is the durable form: the
repository is the database, and a fresh checkout rebuilds every published
number from the archive alone.

The windows are ordered by the collection timestamp that their file name
carries, so the order is chronological and deterministic. When the same
swap appears in more than one window, the most recent collection of it is
the one that is kept. That happens in two ordinary ways: consecutive
windows overlap slightly, so that a cycle that was interrupted at its last
block is completed by the next one, and a window may be collected again
when the way it was collected improves.

Nothing in this module interprets a record. It reads, it de-duplicates and
it orders. The metrics decide what a record means.
"""

from __future__ import annotations

import gzip
import json
import lzma
import os
from bisect import bisect_right
from typing import Any, Iterator

RAW_SUFFIX = ".ndjson"
ARCHIVE_SUFFIXES = (".ndjson.gz", ".ndjson.xz")

# How many identities are kept while de-duplicating. The set is pruned
# after every window, so the limit only decides how often that happens.
PRUNE_LIMIT = 50_000


def _paths(directory: str | None, suffixes: tuple[str, ...]) -> list[str]:
    if not directory or not os.path.isdir(directory):
        return []
    return [
        os.path.join(directory, name)
        for name in sorted(os.listdir(directory))
        if name.endswith(suffixes)
    ]


def window_stem(path: str) -> str:
    """The identity of a window, which is the same in the raw and the archive."""
    name = os.path.basename(path)
    for suffix in (RAW_SUFFIX,) + ARCHIVE_SUFFIXES:
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def is_compressed(path: str) -> bool:
    return path.endswith(ARCHIVE_SUFFIXES)


def open_text(path: str):
    """Open a text file for reading, whether it is compressed or not."""
    if path.endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8")
    if path.endswith(".xz"):
        return lzma.open(path, "rt", encoding="utf-8")
    return open(path, "r", encoding="utf-8")


def open_window(path: str):
    """Open a window for reading, whether it is compressed or not."""
    return open_text(path)


def window_paths(
    raw_directory: str | None = None,
    archive_directory: str | None = None,
    windows: list[str] | None = None,
) -> list[str]:
    """Every window in the dataset, oldest collection first.

    A window that exists both in the live directory and in the archive is
    one window, and the archived copy is the one that is read: the archive
    is the durable form.

    The ``windows`` argument restricts the result to the named windows.
    A snapshot is pinned to the windows it was computed from, so it can
    be reproduced exactly while the series keeps growing around it.
    """
    chosen: dict[str, str] = {}
    for path in _paths(archive_directory, ARCHIVE_SUFFIXES):
        chosen[window_stem(path)] = path
    for path in _paths(raw_directory, (RAW_SUFFIX,)):
        chosen.setdefault(window_stem(path), path)
    if windows is not None:
        wanted = set(windows)
        chosen = {stem: path for stem, path in chosen.items() if stem in wanted}
    return [chosen[stem] for stem in sorted(chosen)]


def window_metadata(path: str) -> dict[str, Any] | None:
    """The window metadata that travels with a window, if it is there."""
    candidate = os.path.join(
        os.path.dirname(path), window_stem(path) + ".json"
    )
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


def iter_window_records(path: str) -> Iterator[dict[str, Any]]:
    """The records of one window, in block order."""
    with open_window(path) as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            yield json.loads(line)


def iter_records(
    raw_directory: str | None = None, archive_directory: str | None = None
) -> Iterator[dict[str, Any]]:
    """Yield every record in the dataset, in file order."""
    for path in window_paths(raw_directory, archive_directory):
        yield from iter_window_records(path)


def record_key(record: dict[str, Any]) -> tuple[str, str, int]:
    """The identity of a swap: one log of one transaction in one pool."""
    return (
        str(record["pool_address"]).lower(),
        str(record["tx_hash"]).lower(),
        int(record["log_index"]),
    )


def latest_records(
    raw_directory: str | None = None,
    archive_directory: str | None = None,
    windows: list[str] | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield every swap once, taking the most recent collection of it.

    The windows are walked from the newest collection to the oldest, and a
    swap that has already been seen is skipped. The set of identities is
    pruned after every window, because an older window cannot contain a
    swap from a block that is above its own range, and the memory the
    de-duplication needs is therefore bounded by the size of a window
    rather than by the size of the series.
    """
    paths = window_paths(raw_directory, archive_directory, windows)
    ranges: list[tuple[int, int]] = []
    for path in paths:
        metadata = window_metadata(path)
        if metadata is None:
            ranges.append((-1, -1))
        else:
            ranges.append(
                (
                    int(metadata.get("from_block", -1)),
                    int(metadata.get("to_block", -1)),
                )
            )

    seen: dict[tuple[str, str, int], int] = {}
    for index in range(len(paths) - 1, -1, -1):
        older_max = -1
        for _from_block, to_block in ranges[:index]:
            older_max = max(older_max, to_block)
        for record in iter_window_records(paths[index]):
            key = record_key(record)
            if key in seen:
                continue
            seen[key] = int(record["block_number"])
            yield record
        if len(seen) > PRUNE_LIMIT:
            seen = {
                identity: block
                for identity, block in seen.items()
                if block <= older_max
            }


def transaction_counts(
    raw_directory: str | None = None,
    archive_directory: str | None = None,
    windows: list[str] | None = None,
) -> dict[str, int]:
    """How many swap events each transaction produced.

    A profile decoder is only allowed to attribute a bound to a pool when
    the transaction produced a single swap, so the count is needed before
    the calldata is decoded. It is counted in its own pass to keep the
    memory bounded: the records themselves are never held in memory.
    """
    counts: dict[str, int] = {}
    for record in latest_records(raw_directory, archive_directory, windows):
        key = str(record["tx_hash"]).lower()
        counts[key] = counts.get(key, 0) + 1
    return counts


def window_span(path: str) -> tuple[int, int]:
    """The block range a window covers.

    The window metadata is used when it is available, because it carries
    the range that was asked for rather than the range of the records that
    happened to exist. A window without metadata is read once to find its
    first and last block.
    """
    metadata = window_metadata(path)
    if metadata is not None:
        try:
            return int(metadata["from_block"]), int(metadata["to_block"])
        except (KeyError, TypeError, ValueError):
            pass
    first: int | None = None
    last: int | None = None
    for record in iter_window_records(path):
        block = int(record["block_number"])
        if first is None or block < first:
            first = block
        if last is None or block > last:
            last = block
    if first is None:
        return (0, -1)
    return (first, last)


def plan_segments(
    paths: list[str] | None = None,
    raw_directory: str | None = None,
    archive_directory: str | None = None,
    windows: list[str] | None = None,
) -> list[tuple[int, int, tuple[int, ...]]]:
    """Split the block space into segments that the same windows cover.

    A segment is a block interval over which the set of windows that
    contain those blocks does not change. The windows are listed oldest
    first, so the later collection of a swap is the one that is used.
    """
    if paths is None:
        paths = window_paths(raw_directory, archive_directory, windows)
    spans = [window_span(path) for path in paths]

    events: dict[int, list[tuple[int, int]]] = {}
    for index, (low, high) in enumerate(spans):
        if high < low:
            continue
        events.setdefault(low, []).append((index, 1))
        events.setdefault(high + 1, []).append((index, -1))

    active: set[int] = set()
    boundaries = sorted(events)
    segments: list[tuple[int, int, tuple[int, ...]]] = []
    for position, boundary in enumerate(boundaries):
        for index, delta in events[boundary]:
            if delta > 0:
                active.add(index)
            else:
                active.discard(index)
        if position + 1 >= len(boundaries):
            continue
        end = boundaries[position + 1] - 1
        if boundary > end or not active:
            continue
        members = tuple(sorted(active))
        if segments and segments[-1][1] + 1 == boundary and segments[-1][2] == members:
            segments[-1] = (segments[-1][0], end, members)
        else:
            segments.append((boundary, end, members))
    return segments


def iter_ordered_records(
    raw_directory: str | None = None,
    archive_directory: str | None = None,
    windows: list[str] | None = None,
) -> Iterator[tuple[dict[str, Any], int]]:
    """Yield every swap once, in block order, with its transaction count.

    The records are yielded in ascending block and log order, which is the
    order the metrics need: the reference price of a swap is the previous
    swap in the same pool, and the transactions of a block are contiguous.

    Only one window at a time is held in memory, so the memory the reader
    needs is bounded by the size of a collection window rather than by the
    size of the series. The transaction count is the number of swap events
    the transaction produced, which the calldata decoder needs before it
    can decide whether a bound may be attributed to a pool.
    """
    paths = window_paths(raw_directory, archive_directory, windows)
    segments = plan_segments(paths=paths)

    cache: dict[int, list[dict[str, Any]]] = {}
    order: list[int] = []

    def records_for(index: int) -> list[dict[str, Any]]:
        if index not in cache:
            cache[index] = sorted(
                iter_window_records(paths[index]),
                key=lambda record: (int(record["block_number"]), int(record["log_index"])),
            )
            order.append(index)
            # Two windows are enough: the window that is being read and
            # the one before it, which still owns the blocks where the two
            # of them overlap. A larger cache would hold more records for
            # no gain.
            while len(order) > 2:
                stale = order.pop(0)
                cache.pop(stale, None)
        return cache[index]

    for start, end, members in segments:
        merged: dict[tuple[str, str, int], dict[str, Any]] = {}
        for index in reversed(members):
            for record in records_for(index):
                block = int(record["block_number"])
                if block < start or block > end:
                    continue
                key = record_key(record)
                if key in merged:
                    continue
                merged[key] = record

        counts: dict[str, int] = {}
        for record in merged.values():
            tx = str(record["tx_hash"]).lower()
            counts[tx] = counts.get(tx, 0) + 1

        for record in sorted(
            merged.values(),
            key=lambda item: (int(item["block_number"]), int(item["log_index"])),
        ):
            yield record, counts.get(str(record["tx_hash"]).lower(), 1)

        # The blocks of this segment have been read, so the records that
        # the cached windows hold for them are not needed again. Dropping
        # them keeps the reader's memory at the size of the window that is
        # being read rather than at the size of the series.
        for index in list(cache):
            cut = bisect_right(
                cache[index], end, key=lambda record: int(record["block_number"])
            )
            if cut:
                cache[index] = cache[index][cut:]
                if not cache[index]:
                    cache.pop(index, None)
                    if index in order:
                        order.remove(index)


def window_ranges(
    raw_directory: str | None = None,
    archive_directory: str | None = None,
    windows: list[str] | None = None,
) -> list[dict[str, Any]]:
    """The block range of every window, for gap detection.

    A collection gap is a hole in the series. It has to be reported rather
    than silently skipped, so the ranges are part of the published record.
    The window metadata is used when it is available, because it carries
    the range that was asked for rather than the range of the records that
    happened to exist.
    """
    ranges: list[dict[str, Any]] = []
    for path in window_paths(raw_directory, archive_directory, windows):
        metadata = window_metadata(path)
        if metadata is not None:
            ranges.append(
                {
                    "window": os.path.basename(path),
                    "archived": is_compressed(path),
                    "from_block": metadata.get("from_block"),
                    "to_block": metadata.get("to_block"),
                    "records": metadata.get("records"),
                    "bytes": os.path.getsize(path),
                    "requested": True,
                }
            )
            continue
        first: int | None = None
        last: int | None = None
        records = 0
        for record in iter_window_records(path):
            block = int(record["block_number"])
            records += 1
            if first is None or block < first:
                first = block
            if last is None or block > last:
                last = block
        ranges.append(
            {
                "window": os.path.basename(path),
                "archived": is_compressed(path),
                "from_block": first,
                "to_block": last,
                "records": records,
                "bytes": os.path.getsize(path),
                "requested": False,
            }
        )
    return ranges


def coverage(
    raw_directory: str | None = None,
    archive_directory: str | None = None,
    windows: list[str] | None = None,
) -> dict[str, Any]:
    """What the dataset covers, and where it has holes.

    The windows are merged into the intervals they cover, and the holes
    between them are the gaps. A gap is not a rounding detail: it is a
    period of the chain that was not measured, and the reader has to be
    able to see it.
    """
    ranges = window_ranges(raw_directory, archive_directory, windows)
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
        # The windows the snapshot was computed from. A snapshot is pinned
        # to them, so it stays reproducible while the series grows.
        "window_names": [window_stem(entry["window"]) for entry in ranges],
        # The size of the archive, because the archive is the database and
        # a database that cannot be cloned is not a public dataset. The
        # growth is the measured rate of the chain, not of the schedule.
        # It is the size of the windows the snapshot covers, so that it
        # stays a property of the pinned measurement.
        "archive_bytes": sum(int(entry.get("bytes") or 0) for entry in ranges),
    }
