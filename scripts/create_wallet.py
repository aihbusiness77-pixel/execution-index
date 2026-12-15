"""Create the testnet wallet the index is published from.

The wallet holds testnet funds and nothing else. It is created here rather
than in a browser so that the deployment can be scripted end to end, and
the key never leaves the machine: it is written to a file that is ignored by
git, and the script refuses to overwrite an existing one.

Usage:
    python scripts/create_wallet.py
    python scripts/create_wallet.py --path .secrets/wallet.json
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from execution_index import tx  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_PATH = os.path.join(ROOT, ".secrets", "wallet.json")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", default=DEFAULT_PATH, help="where the wallet is written")
    parser.add_argument(
        "--force", action="store_true", help="write a new wallet even if one exists"
    )
    args = parser.parse_args()

    if os.path.exists(args.path) and not args.force:
        print(
            f"a wallet already exists at {args.path}. It is not overwritten. "
            "Use --force to replace it, and back the old one up first.",
            file=sys.stderr,
        )
        return 1

    while True:
        private_key = secrets.randbelow(tx.N - 1) + 1
        address = tx.private_to_address(private_key)
        if tx.checksum_address(address) == address:
            break

    os.makedirs(os.path.dirname(os.path.abspath(args.path)), exist_ok=True)
    payload = {
        "address": address,
        "private_key": f"0x{private_key:064x}",
        "purpose": "the publisher of the Execution Index on testnets",
        "warning": "testnet funds only. This file is ignored by git.",
    }
    with open(args.path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")

    print(
        json.dumps(
            {
                "path": os.path.relpath(args.path, ROOT),
                "address": address,
                "next": [
                    "fund the address with the testnet faucet of the network",
                    "run python scripts/deploy.py --network arbitrum-sepolia",
                ],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
