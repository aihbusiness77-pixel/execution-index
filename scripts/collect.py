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
from execution_index.pools import load_universe  # noqa: E402
from execution_index.rpc import BATCH_ENDPOINT, LOG_ENDPOINT, JsonRpc  # noqa: E402
from execution_index.venue import VenueRegistry  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pools", default="data/pools.json")
    parser.add_argument("--out", default="data/raw")
    parser.add_argument("--prices", default="data/prices.json")
    parser.add_argument("--venues", default="data/venues.json")
    parser.add_argument("--fee-schedule", default="data/fee_schedule.json")
    parser.add_argument("--blocks", type=int, default=20_000)
    parser.add_argument(
        "--sample-tx",
        type=int,
        default=0,
        help="transactions to sample; 0 means every distinct transaction",
    )
    parser.add_argument("--rpc", default=LOG_ENDPOINT)
    parser.add_argument("--tx-rpc", default=BATCH_ENDPOINT)
    parser.add_argument("--state", default="data/collector_state.json")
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

    # Always collect a fresh window that overlaps the previous run so that a
    # missed cycle does not create a permanent hole.
    from_block = max(0, latest - args.blocks)
    if last_block:
        from_block = min(from_block, max(0, last_block - 2_000))
    to_block = latest

    prices = refresh_prices(rpc, universe, args.prices)

    tx_rpc = JsonRpc(args.tx_rpc)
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
    )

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
