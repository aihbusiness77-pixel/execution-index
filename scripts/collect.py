"""Collect raw swap records from public chain data.

Usage:
    python scripts/collect.py --blocks 20000

Output is append only NDJSON under `data/raw/`. The collector records the
block range so that the raw set can be rebuilt from the public chain by any
third party.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from execution_index.collector import collect, load_json, refresh_prices, save_json  # noqa: E402
from execution_index.dataset import STORAGE_THRESHOLD_BYTES  # noqa: E402
from execution_index.pools import load_universe  # noqa: E402
from execution_index.rpc import (  # noqa: E402
    BATCH_ENDPOINT,
    LOG_ENDPOINT,
    STATE_ENDPOINT,
    JsonRpc,
)
from execution_index.venue import VenueRegistry  # noqa: E402

# How many blocks of the previous window are read again. The overlap is
# small, and it means that a window that was interrupted at its last block
# is completed by the next one instead of leaving a hole.
OVERLAP_BLOCKS = 200

# The largest window one cycle may ask for. A window is bounded so that
# one cycle cannot request more than the endpoint will serve, and so that
# a backlog is caught up in several windows rather than one very large
# one that would not finish inside the workflow timeout.
#
# The chain advances about thirteen thousand blocks an hour, and the
# collection cycle is ten minutes, so a cycle normally covers about eight
# thousand blocks. The bound is set well above that, so that a cycle that
# is missed is covered by the next one instead of becoming a hole in the
# series.
MAX_WINDOW_BLOCKS = 50_000


def archive_bytes(directory: str) -> int:
    """The size of the archive, which is what the storage rule is about."""
    total = 0
    if not os.path.isdir(directory):
        return total
    for name in os.listdir(directory):
        if name.endswith(".ndjson.xz") or name.endswith(".ndjson.gz"):
            try:
                total += os.path.getsize(os.path.join(directory, name))
            except OSError:
                continue
    return total


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pools", default="data/pools.json")
    parser.add_argument("--out", default="data/raw")
    parser.add_argument("--prices", default="data/prices.json")
    parser.add_argument("--venues", default="data/venues.json")
    parser.add_argument("--fee-schedule", default="data/fee_schedule.json")
    parser.add_argument(
        "--blocks",
        type=int,
        default=MAX_WINDOW_BLOCKS,
        help="the largest collection window, in blocks; a shorter window is "
        "used when the chain has not advanced that far",
    )
    parser.add_argument(
        "--sample-tx",
        type=int,
        default=0,
        help="transactions to sample; 0 means every distinct transaction",
    )
    parser.add_argument("--rpc", default=LOG_ENDPOINT)
    parser.add_argument("--tx-rpc", default=BATCH_ENDPOINT)
    parser.add_argument("--state-rpc", default=STATE_ENDPOINT)
    parser.add_argument("--state", default="data/collector_state.json")
    parser.add_argument(
        "--from-block",
        type=int,
        default=None,
        help="the first block of the window; by default the window continues "
        "from the last collected block",
    )
    parser.add_argument(
        "--to-block",
        type=int,
        default=None,
        help="the last block of the window; by default the head of the chain",
    )
    parser.add_argument(
        "--no-state",
        action="store_true",
        help="do not write the collector state, for a window that is collected "
        "again over a range the series has already passed",
    )
    parser.add_argument(
        "--archive",
        default="data/archive",
        help="the archive the storage rule is measured against",
    )
    parser.add_argument(
        "--keep-calldata",
        action="store_true",
        help="keep the transaction calldata even when the archive has passed "
        "the pre-registered threshold; the rule is in DECISIONS.md D27",
    )
    args = parser.parse_args()

    universe = load_universe(args.pools)
    if not universe:
        print("pool universe is empty; run scripts/build_pools.py first", file=sys.stderr)
        return 1

    if os.path.exists(args.venues):
        registry = VenueRegistry.load(args.venues)
    else:
        from execution_index.venue import default_registry

        registry = default_registry()

    rpc = JsonRpc(args.rpc)
    latest = rpc.block_number()
    state = load_json(args.state, {}) or {}
    last_block = int(state.get("last_block", 0))

    # The window continues where the last one stopped, with a small overlap,
    # and it ends at the head of the chain. It is bounded, so that a backlog
    # is caught up over several cycles rather than in one window that would
    # not finish inside the workflow timeout. When the chain has not moved
    # far since the last cycle, the window is short and the archive grows
    # at the rate of the chain, not at the rate of the schedule.
    #
    # An explicit range is used when a window is collected again over a
    # range the series has already passed, which happens when the way the
    # window is collected improves. The archive keeps both collections and
    # the later one wins, so the improvement is visible in the record.
    if args.from_block is not None:
        from_block = max(0, args.from_block)
        to_block = (
            args.to_block if args.to_block is not None else min(latest, from_block + args.blocks - 1)
        )
    elif last_block:
        from_block = max(0, last_block - OVERLAP_BLOCKS)
        to_block = min(latest, from_block + args.blocks - 1)
    else:
        from_block = max(0, latest - args.blocks)
        to_block = latest

    if to_block <= from_block:
        print(
            f"nothing new to collect: the head is at {latest} and the last "
            f"window ended at {last_block}"
        )
        return 0

    prices = refresh_prices(rpc, universe, args.prices)

    tx_rpc = JsonRpc(args.tx_rpc)
    state_rpc = JsonRpc(args.state_rpc)

    # The storage rule. It was fixed in advance, in DECISIONS.md D27: when
    # the archive passes 500 megabytes, the transaction calldata is dropped
    # from the windows collected after that date. The decoded trader's
    # bound is stored with every record, and the calldata can be fetched
    # from the chain by transaction hash, so the measurement survives.
    # The rule is applied here, by the collector, rather than by a person,
    # so that it happens on the day the threshold is reached and not on
    # the day somebody remembers.
    archived = archive_bytes(args.archive)
    keep_calldata = args.keep_calldata or archived < STORAGE_THRESHOLD_BYTES
    if keep_calldata:
        print(
            f"the archive holds {archived:,} bytes, below the "
            f"{STORAGE_THRESHOLD_BYTES:,} byte threshold, so the transaction "
            "calldata is kept"
        )
    else:
        print(
            f"the archive holds {archived:,} bytes, at or above the "
            f"{STORAGE_THRESHOLD_BYTES:,} byte threshold, so the transaction "
            "calldata is dropped from this window onwards"
        )

    # The head of the chain and its timestamp. The window may stop short
    # of the head, because the window is bounded, so the head is recorded
    # separately: it is what lets the archive measure the rate of the
    # chain instead of assuming it.
    head_block = latest
    head_timestamp = None
    try:
        head = rpc.call("eth_getBlockByNumber", [hex(latest), False])
        if head and "timestamp" in head:
            head_timestamp = int(head["timestamp"], 16)
    except Exception as exc:
        print(f"the head block could not be read: {exc}")

    summary = collect(
        rpc=rpc,
        universe=universe,
        from_block=from_block,
        to_block=to_block,
        out_directory=args.out,
        sample_transactions=args.sample_tx,
        prices=prices,
        registry=registry,
        tx_rpc=tx_rpc,
        fee_schedule_path=args.fee_schedule,
        state_rpc=state_rpc,
        head_block=head_block,
        head_timestamp=head_timestamp,
        keep_calldata=keep_calldata,
    )

    # A window with a hole in it is not published. If a pool could not be
    # read, the cycle fails and the next one collects the same range again,
    # because the collector state was not advanced.
    failed = summary.get("pools_failed") or []
    if failed:
        print(
            "the window is incomplete, the pools below could not be read: "
            + ", ".join(failed),
            file=sys.stderr,
        )
        return 1

    if not args.no_state:
        save_json(
            args.state,
            {
                "last_block": to_block,
                "last_run": summary["collected_at"],
                "records": summary["records"],
                "endpoint": args.rpc,
            },
        )
    print(json.dumps({"state": args.state, "last_block": to_block}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
