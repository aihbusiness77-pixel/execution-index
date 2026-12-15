"""How much testnet money does the wallet have?

The two deployments are free on their testnets, but the faucets that
give the wallet its money are web pages with a captcha or a login, so a
person has to claim it. This script reads the balance afterwards, on
both networks, so that the claim can be checked without guessing.

It reads the balance from the public endpoint of each network and it
sends nothing. The key never leaves the machine and is not needed for a
read.

Usage:
    python scripts/check_balance.py
    python scripts/check_balance.py --network arbitrum-sepolia
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NETWORKS = os.path.join(ROOT, "data", "networks.json")
WALLET = os.path.join(ROOT, ".secrets", "wallet.json")

# The public endpoints, so that the script does not depend on the
# configuration file being present.
DEFAULT_RPC = {
    "arbitrum-sepolia": "https://sepolia-rollup.arbitrum.io/rpc",
    "robinhood-testnet": "https://rpc.testnet.chain.robinhood.com",
}


def address_of(path: str) -> str | None:
    """The public address of the wallet, if the wallet file is there."""
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as handle:
            wallet = json.load(handle)
    except (OSError, ValueError):
        return None
    address = wallet.get("address")
    return str(address) if address else None


def balance(rpc_url: str, address: str) -> float:
    """The balance of the address, in ether."""
    payload = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "eth_getBalance",
            "params": [address, "latest"],
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        rpc_url,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.loads(response.read().decode("utf-8"))
    if "error" in result:
        raise RuntimeError(result["error"])
    return int(result["result"], 16) / 1e18


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--network",
        action="append",
        default=None,
        help="the network to read; the default is both of them",
    )
    parser.add_argument("--wallet", default=WALLET)
    args = parser.parse_args()

    address = address_of(args.wallet)
    if address is None:
        print(f"the wallet file {args.wallet} is not there")
        return 1

    networks = args.network or list(DEFAULT_RPC)
    for name in networks:
        url = DEFAULT_RPC.get(name)
        if url is None:
            try:
                with open(NETWORKS, "r", encoding="utf-8") as handle:
                    url = json.load(handle)[name]["rpc"]
            except (OSError, ValueError, KeyError):
                print(f"{name}: the endpoint is not known")
                continue
        try:
            amount = balance(url, address)
        except (urllib.error.URLError, OSError, ValueError, RuntimeError) as exc:
            print(f"{name}: the balance could not be read: {exc}")
            continue
        print(f"{name}: {amount:.6f} ETH  ({address})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
