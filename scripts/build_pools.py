"""Build and freeze the pool universe.

Usage:
    python scripts/build_pools.py --out data/pools.json

The selection rule is documented in `docs/planning/METHODOLOGY.md` and in
`docs/planning/DATA.md`. Running this script produces the same universe for
the same input data, and the output file is committed so that the universe is
frozen before the results exist.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from execution_index.pools import build_universe  # noqa: E402
from execution_index.rpc import JsonRpc  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="data/pools.json")
    parser.add_argument("--rpc", default="https://arb1.arbitrum.io/rpc")
    parser.add_argument("--head", type=int, default=50)
    parser.add_argument("--tail", type=int, default=10)
    parser.add_argument("--pages", type=int, default=5)
    parser.add_argument(
        "--min-reserve-usd", type=float, default=50_000.0, help="floor for the tail group"
    )
    parser.add_argument("--cache", default="data/cache/geckoterminal_pools.json")
    args = parser.parse_args()

    rpc = JsonRpc(args.rpc)
    universe = build_universe(
        rpc,
        head_size=args.head,
        tail_size=args.tail,
        pages=args.pages,
        min_reserve_usd=args.min_reserve_usd,
        cache_path=args.cache,
    )
    if not universe:
        print("no pools selected", file=sys.stderr)
        return 1

    head_kept = sum(1 for pool in universe if pool["group"] == "head")
    tail_kept = sum(1 for pool in universe if pool["group"] == "tail")

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "geckoterminal public api, arbitrum network",
        "criteria": {
            # The candidate count and the kept count are both recorded. A
            # candidate whose on-chain metadata cannot be read, or whose
            # factory is not a concentrated liquidity factory, is dropped,
            # and a criteria string that only named the candidate count
            # would overstate the size of the universe.
            "head": (
                f"top {args.head} candidate pools by 24h usd volume; "
                f"{head_kept} had readable on-chain metadata and a concentrated "
                "liquidity factory, and were kept"
            ),
            "head_candidates": args.head,
            "head_kept": head_kept,
            "tail": (
                f"{args.tail} lowest volume candidate pools with reserve at or "
                f"above {args.min_reserve_usd} usd, excluding the head group; "
                f"{tail_kept} had readable on-chain metadata and a concentrated "
                "liquidity factory, and were kept"
            ),
            "tail_candidates": args.tail,
            "tail_kept": tail_kept,
            "pages_scanned": args.pages,
            "chain": "arbitrum one (chain id 42161)",
        },
        "pools": universe,
    }
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(f"wrote {len(universe)} pools to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
