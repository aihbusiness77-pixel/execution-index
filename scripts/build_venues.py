"""Export the venue registry to ``data/venues.json``.

The registry lives in code so that the collector can start without a data
file, but the published form is data so that a reader can audit every
address, its label and the evidence behind that label without reading
Python. This script writes that published form.

The export is deterministic: the venues are sorted by address and the file
is written with sorted keys, so regenerating it produces the same bytes.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from execution_index.venue import default_registry  # noqa: E402

ADDRESS_LENGTH = 42
HEX_DIGITS = set("0123456789abcdef")


def audit(venues: list[dict]) -> list[str]:
    """Return a list of problems found in the registry.

    The first version of this registry contained three malformed addresses,
    one of which had forty one hexadecimal digits. A malformed address
    classifies nothing and does so silently, so the check is part of the
    export rather than a comment.
    """
    problems: list[str] = []
    seen: set[str] = set()
    for venue in venues:
        address = venue["address"]
        if not address.startswith("0x"):
            problems.append(f"{address}: missing the 0x prefix")
            continue
        body = address[2:]
        if len(body) != ADDRESS_LENGTH - 2:
            problems.append(
                f"{address}: {len(body)} hexadecimal digits, expected {ADDRESS_LENGTH - 2}"
            )
        elif not set(body.lower()) <= HEX_DIGITS:
            problems.append(f"{address}: contains a character that is not hexadecimal")
        if address in seen:
            problems.append(f"{address}: duplicated in the registry")
        seen.add(address)
        if not venue.get("verification"):
            problems.append(f"{address}: no verification note")
        if venue.get("code_bytes", 0) <= 0:
            problems.append(f"{address}: no contract code was recorded")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="data/venues.json")
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify that the published file matches the registry and exit",
    )
    args = parser.parse_args()

    registry = default_registry()
    payload = registry.to_dict()
    payload["description"] = (
        "Transaction destinations observed as swap routers on Arbitrum One. "
        "Every label carries the evidence that supports it: the contract code "
        "size read on chain and how the address was identified. Addresses that "
        "could not be attributed to a public protocol are kept under an "
        "explicit label rather than dropped."
    )

    problems = audit(payload["venues"])
    if problems:
        print("registry audit failed:", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        return 1

    serialised = json.dumps(payload, indent=2, sort_keys=True) + "\n"

    if args.check:
        if not os.path.exists(args.out):
            print(f"{args.out} is missing", file=sys.stderr)
            return 1
        with open(args.out, "r", encoding="utf-8") as handle:
            if handle.read() != serialised:
                print(f"{args.out} does not match the registry", file=sys.stderr)
                return 1
        print(f"{args.out} matches the registry, {len(payload['venues'])} venues")
        return 0

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as handle:
        handle.write(serialised)
    print(
        json.dumps(
            {
                "output": args.out,
                "venues": len(payload["venues"]),
                "named_protocols": len(
                    {
                        venue["protocol"]
                        for venue in payload["venues"]
                        if venue["protocol"] != "unknown"
                    }
                ),
                "unidentified": len(
                    [
                        venue
                        for venue in payload["venues"]
                        if venue["protocol"] == "unknown"
                    ]
                ),
                "audit": "passed",
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
