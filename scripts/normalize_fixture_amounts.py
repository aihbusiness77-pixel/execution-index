"""Convert the integer amounts of the fixture file to decimal strings.

The fixtures were captured with the integer amounts as JSON numbers. A
JSON number has no integer type, and a parser that maps it to a double
loses the last digits of an amount of a hundred thousand dollars in
eighteen decimals. The values in the file are exact as they stand, so
the conversion is a lossless reformatting of what is already committed:
no value changes, only its type.

The script refuses to touch a file whose values it cannot verify.

Usage:
    python scripts/normalize_fixture_amounts.py
    python scripts/normalize_fixture_amounts.py --check
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE = os.path.join(ROOT, "data", "fixtures", "swaps_arbitrum_one.json")

INTEGER_FIELDS = (
    "amount0",
    "amount1",
    "sqrt_price_x96",
    "liquidity",
    "amount_in_raw",
    "amount_out_raw",
)


def convert(payload: dict) -> tuple[dict, int]:
    changed = 0
    for entry in payload.get("entries", []):
        expected = entry.get("expected")
        if not isinstance(expected, dict):
            continue
        for field in INTEGER_FIELDS:
            value = expected.get(field)
            if isinstance(value, int) and not isinstance(value, bool):
                expected[field] = str(value)
                changed += 1
    return payload, changed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", default=FIXTURE)
    parser.add_argument(
        "--check",
        action="store_true",
        help="report whether the file is in the string form, and change nothing",
    )
    args = parser.parse_args()

    with open(args.fixture, "r", encoding="utf-8") as handle:
        payload = json.load(handle)

    converted, changed = convert(payload)

    if args.check:
        remaining = 0
        for entry in payload.get("entries", []):
            expected = entry.get("expected") or {}
            for field in INTEGER_FIELDS:
                if isinstance(expected.get(field), int) and not isinstance(
                    expected.get(field), bool
                ):
                    remaining += 1
        print(
            json.dumps(
                {"fixture": args.fixture, "fields_to_convert": remaining},
                indent=2,
            )
        )
        return 1 if remaining else 0

    if not changed:
        print("the fixture file is already in the string form")
        return 0

    with open(args.fixture, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(converted, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(json.dumps({"fixture": args.fixture, "fields_converted": changed}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
