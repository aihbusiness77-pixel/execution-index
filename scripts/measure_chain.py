"""Measure Arbitrum One's block rate from the chain itself.

The storage projection needs to know how fast the chain produces blocks,
because the archive grows with the chain and not with the schedule. The
measurement is written to data/chain.json with the blocks it was taken
from, so it is dated, sourced and reproducible.

Usage:
    python scripts/measure_chain.py
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from execution_index.rpc import JsonRpc  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "chain.json")


def block_timestamp(rpc: JsonRpc, number: int) -> int:
    block = rpc.call("eth_getBlockByNumber", [hex(number), False])
    if not block or "timestamp" not in block:
        raise SystemExit(f"the endpoint did not return block {number}")
    return int(block["timestamp"], 16)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rpc", default="https://arb1.arbitrum.io/rpc")
    parser.add_argument("--from-block", type=int, required=True)
    parser.add_argument("--to-block", type=int, required=True)
    parser.add_argument("--out", default=OUT)
    args = parser.parse_args()

    rpc = JsonRpc(args.rpc)
    head = rpc.block_number()
    first_timestamp = block_timestamp(rpc, args.from_block)
    last_timestamp = block_timestamp(rpc, args.to_block)
    blocks = args.to_block - args.from_block
    seconds = last_timestamp - first_timestamp
    if blocks <= 0 or seconds <= 0:
        raise SystemExit("the two blocks do not describe a span of the chain")

    payload = {
        "chain": "Arbitrum One",
        "chain_id": 42161,
        "from_block": args.from_block,
        "to_block": args.to_block,
        "blocks": blocks,
        "seconds": seconds,
        "seconds_per_block": seconds / blocks,
        "blocks_per_day": blocks * 86400 / seconds,
        "head_at_measurement": head,
        "measured_from": "eth_getBlockByNumber on the public endpoint",
        "endpoint": args.rpc,
    }
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
