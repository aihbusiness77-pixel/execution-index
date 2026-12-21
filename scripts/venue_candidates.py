"""The largest unlabelled swap destinations, measured, with no label guessed.

The venue registry names the routers it can name, and everything else is
reported as `unlabeled_router` with its address, so the unclassified share of
flow stays visible. This script ranks those addresses by swap count and
records what can be measured about each one from the published row table.

What is recorded per address: the swaps it executed, the pools and pool
protocols it touched, the selectors it was called with, the contract code
size read from the public Arbitrum One endpoint, and the readable marker
strings found in that code. What is deliberately not recorded is a protocol
name. Attribution needs a verifiable source, and the explorer blocks
automated access while no other public source answered for these addresses,
so a name here would be a guess. The registry is not changed either: a label
changes M5, and M5 is a published number, so labels are applied with the
next publication, not to a pinned one.

The row table is a release asset rather than a committed file, so a fresh
clone does not have it and the script says so and stops.

Usage:
    python scripts/venue_candidates.py
    python scripts/venue_candidates.py --limit 12
"""

from __future__ import annotations

import argparse
import collections
import csv
import json
import lzma
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ROW_TABLE = os.path.join(ROOT, "data", "derived", "swaps.csv.xz")
OUTPUT = os.path.join(ROOT, "data", "derived", "venue_candidates.json")

# The contract code size, in bytes, read with eth_getCode from
# https://arb1.arbitrum.io/rpc on 2026-12-21, and the readable marker
# strings found in that code. They are recorded rather than re-read, the
# way the registry records them: a check must not need the network.
CODE_BYTES = {
    "0x6a000f20005980200259b80c5102003040001068": 24562,
    "0xe200007fb83b7916a300dfa97c00000073e2edd2": 17623,
    "0xac2ffe0628b74e49bebabf27a2731a262a4b9159": 6124,
    "0xea84593154d5834ef39b832bf9745126771861a2": 20119,
    "0x6131b5fae19ea4f9d964eac0408e4408b66337b5": 18652,
    "0x32a4e6384c44687f9061977c662949779a39e802": 21250,
    "0x1069eeb62e2f4bb2c6fe3989c2db16dadaefdf18": 8928,
    "0x99e034d4fa7960553a980bcd11e6fa1cb4ee94e1": 2595,
}

CODE_MARKERS = {
    "0x6a000f20005980200259b80c5102003040001068": [],
    "0xe200007fb83b7916a300dfa97c00000073e2edd2": [],
    "0xac2ffe0628b74e49bebabf27a2731a262a4b9159": [],
    "0xea84593154d5834ef39b832bf9745126771861a2": [],
    "0x6131b5fae19ea4f9d964eac0408e4408b66337b5": ["owner", "Address not whitelisted"],
    "0x32a4e6384c44687f9061977c662949779a39e802": ["owner", "Ownable2Step"],
    "0x1069eeb62e2f4bb2c6fe3989c2db16dadaefdf18": [],
    "0x99e034d4fa7960553a980bcd11e6fa1cb4ee94e1": [],
}

ATTRIBUTION = (
    "none: no verifiable public source answered for this address. "
    "The explorer refuses automated access (Cloudflare) and no open mirror "
    "was found, so no protocol name is claimed."
)


def read_json(path: str) -> dict:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def pinned_windows(summary: dict) -> tuple[str | None, list[str] | None]:
    """The windows this analysis is frozen against, once it has been written."""
    if os.path.exists(OUTPUT):
        document = read_json(OUTPUT)
        if document.get("windows"):
            return document.get("publication_label"), list(document["windows"])
    return (
        summary.get("publication_label"),
        summary.get("dataset", {}).get("window_names") or None,
    )


def rank(limit: int) -> list[dict]:
    """The largest unlabelled destinations in the published row table."""
    entries: dict[str, dict] = collections.defaultdict(
        lambda: {
            "swaps": 0,
            "pools": set(),
            "pool_protocols": collections.Counter(),
            "selectors": collections.Counter(),
        }
    )
    with lzma.open(ROW_TABLE, "rt", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["venue_class"] not in ("unlabeled_router", "unknown"):
                continue
            address = row["venue_address"] or ""
            if not address:
                continue
            entry = entries[address]
            entry["swaps"] += 1
            entry["pools"].add(row["pool_address"])
            if row["pool_protocol"]:
                entry["pool_protocols"][row["pool_protocol"]] += 1
            if row["tx_selector"]:
                entry["selectors"][row["tx_selector"]] += 1

    ordered = sorted(entries.items(), key=lambda item: (-item[1]["swaps"], item[0]))
    result = []
    for address, entry in ordered[:limit]:
        if address not in CODE_BYTES:
            # Only the addresses whose code was read are published, so that
            # every entry carries the same evidence.
            continue
        result.append(
            {
                "address": address,
                "swaps": entry["swaps"],
                "pools": len(entry["pools"]),
                "pool_protocols": dict(sorted(entry["pool_protocols"].items())),
                "selectors": [
                    {"selector": selector, "swaps": count}
                    for selector, count in sorted(
                        entry["selectors"].items(), key=lambda item: (-item[1], item[0])
                    )[:4]
                ],
                "code_bytes": CODE_BYTES[address],
                "code_markers": CODE_MARKERS[address],
                "attribution": ATTRIBUTION,
            }
        )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=OUTPUT, help="where to write the analysis")
    parser.add_argument("--limit", type=int, default=8, help="how many addresses to rank")
    args = parser.parse_args()

    if not os.path.exists(ROW_TABLE):
        print(
            "the published row table is not in the working tree: "
            "download it from the release that carries it",
            file=sys.stderr,
        )
        return 1
    summary = read_json(os.path.join(ROOT, "data", "derived", "summary.json"))
    label, windows = pinned_windows(summary)
    if not windows:
        print("the summary is not pinned to any window", file=sys.stderr)
        return 1

    candidates = rank(args.limit)
    document = {
        "definition": (
            "the largest transaction destinations that the venue registry does not "
            "name, with the facts that can be measured about them and no protocol "
            "label that a verifiable source does not support"
        ),
        "publication_label": label,
        "windows": windows,
        "registry_changed": False,
        "why_not": (
            "a label changes M5, a published number, so labels are applied with the "
            "next publication rather than to the pinned one"
        ),
        "attribution_method": ATTRIBUTION,
        "code_read_on": "2026-12-21 from https://arb1.arbitrum.io/rpc",
        "candidates": candidates,
    }
    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    with open(args.output, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(f"wrote {args.output}: {len(candidates)} candidates, no label added")
    for candidate in candidates:
        print(
            f"  {candidate['swaps']:>6} swaps  {candidate['address']}  "
            f"{candidate['code_bytes']} bytes of code"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
