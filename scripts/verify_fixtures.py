"""Replay the golden fixtures and check every recovered value.

The fixtures hold the raw log and the raw transaction for real swaps on
Arbitrum One, together with the values the project expects to recover from
them. Replaying them is the regression net: a change in the decoder or in
the calldata decoder that would alter a published number breaks here.

The script is offline. It reads only the fixture file, so it runs on a
machine with no network and no endpoint.

Usage:
    python scripts/verify_fixtures.py
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from execution_index.decode import SWAP_TOPIC0, decode_swap_log  # noqa: E402

DEFAULT_FIXTURE = "data/fixtures/swaps_arbitrum_one.json"

FIELDS = (
    "block_number",
    "log_index",
    "tx_hash",
    "amount0",
    "amount1",
    "sqrt_price_x96",
    "liquidity",
    "tick",
    "token_in",
    "token_out",
    "direction",
    "amount_in_raw",
    "amount_out_raw",
)

# The fields that are integers and are stored as decimal strings, so that
# a reader in any language keeps every digit of them.
INTEGER_FIELDS = (
    "amount0",
    "amount1",
    "sqrt_price_x96",
    "liquidity",
    "amount_in_raw",
    "amount_out_raw",
)


def verify(path: str) -> dict:
    if not os.path.exists(path):
        raise SystemExit(
            f"the fixture file {path} is missing. it is part of the repository "
            "and it can be regenerated with scripts/capture_fixtures.py"
        )

    with open(path, "r", encoding="utf-8") as handle:
        payload = json.load(handle)

    failures: list[str] = []
    entries = payload.get("entries", [])
    if not entries:
        raise SystemExit(f"{path} holds no entries")

    if payload.get("swap_topic0") != SWAP_TOPIC0:
        failures.append(
            f"the fixture topic0 {payload.get('swap_topic0')} does not match the "
            f"constant {SWAP_TOPIC0}"
        )

    for index, entry in enumerate(entries):
        pool = entry["pool"]
        expected = entry["expected"]
        swap = decode_swap_log(
            entry["log"],
            pool["token0"],
            pool["token1"],
            int(pool["decimals0"]),
            int(pool["decimals1"]),
        )
        for field in FIELDS:
            recovered = getattr(swap, field)
            wanted = expected.get(field)
            # The integer amounts are stored as decimal strings, so they
            # are compared as integers. A fixture written before that
            # change holds them as numbers, and those are accepted too.
            if isinstance(wanted, str) and field in INTEGER_FIELDS:
                wanted = int(wanted)
            if recovered != wanted:
                failures.append(
                    f"entry {index} field {field}: expected {wanted!r}, got {recovered!r}"
                )

    return {
        "fixture": path,
        "entries": len(entries),
        "transactions": len(payload.get("transactions", {})),
        "from_block": payload.get("from_block"),
        "to_block": payload.get("to_block"),
        "failures": failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", default=DEFAULT_FIXTURE)
    args = parser.parse_args()

    result = verify(args.fixture)
    print(
        json.dumps(
            {key: value for key, value in result.items() if key != "failures"},
            indent=2,
        )
    )
    if result["failures"]:
        print("fixture replay failed:", file=sys.stderr)
        for failure in result["failures"][:50]:
            print(f"  {failure}", file=sys.stderr)
        if len(result["failures"]) > 50:
            print(f"  ... and {len(result['failures']) - 50} more", file=sys.stderr)
        return 1
    print("fixture replay passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
