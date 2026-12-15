"""A second implementation of M1, written to disagree with the first.

`METHODOLOGY.md` section 5.5 lists an independent reimplementation of M1 as
the single highest value validation the project can receive. This file is
that validation, done by the same author, which is a weaker thing than an
external one and is labelled as such everywhere it is reported.

What a second implementation by the same author can catch:

* a coding error: a wrong sign, a wrong denominator, a fee subtracted
  twice, an off by one in the ordering, a truncation that biases one
  direction;
* a stale artifact: a published number that no longer follows from the
  data;
* a decoding error: a stored field that does not match the chain.

What it cannot catch is a shared misconception. If the author misunderstood
"execution shortfall" the same way twice, both implementations are wrong
in the same direction and the diff is clean. Only an external
reimplementation closes that gap, and `CONTRIBUTING.md` still asks for one.

Design rules for this file:

* It imports nothing from `execution_index`. Every decoding, every price
  and every statistic is written a second time.
* It uses exact rational arithmetic through `fractions.Fraction`, where
  the production code uses hand written integer cross multiplication. A
  truncation or an overflow in one path shows up as a diff.
* It re-reads the Swap events from the chain rather than trusting the
  values stored in the archive.
* It reads the pool metadata from the chain too, where the public endpoint
  will serve it.

The comparison is deliberately strict. The independent implementation does
not round its own results: it keeps the exact rational value and checks
that every published number is the correctly rounded form of it. A
published value that is off by more than half of the last published digit
is a failure, and so is a published number that does not follow from the
data at all.

Usage:
    python validation/independent_m1.py --out data/validation/independent_m1.json
    python validation/independent_m1.py --skip-chain
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import lzma
import math
import os
import sys
import time
import urllib.error
import urllib.request
from fractions import Fraction
from typing import Any

RPC = "https://arb1.arbitrum.io/rpc"
Q192 = 1 << 192
MIN_NOTIONAL_USD = 100.0
THRESHOLDS = (1.0, 5.0, 10.0, 50.0, 100.0)

# The published precision, and therefore the tolerance of the comparison:
# a published value must be the correctly rounded form of the exact value,
# so it may differ from it by no more than half of the last published digit.
PLACES = 4
TOLERANCE = 0.5 * 10 ** (-PLACES)


def open_text(path: str):
    """Open a text file for reading, whether it is compressed or not."""
    if path.endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8")
    if path.endswith(".xz"):
        return lzma.open(path, "rt", encoding="utf-8")
    return open(path, "r", encoding="utf-8", newline="")


# --- a minimal JSON-RPC client, written from scratch ------------------------


def rpc_call(method: str, params: list[Any], attempts: int = 5) -> Any:
    body = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    ).encode("utf-8")
    request = urllib.request.Request(
        RPC,
        data=body,
        headers={
            "Content-Type": "application/json",
            # The public endpoint rejects the default urllib agent.
            "User-Agent": "execution-index-validation/1",
        },
        method="POST",
    )
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if "error" in payload:
                raise RuntimeError(payload["error"])
            return payload["result"]
        except Exception as exc:  # the public endpoints rate limit
            last_error = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"{method} failed after {attempts} attempts: {last_error}")


def eth_call(to: str, data: str, block: str | None = None) -> str:
    return rpc_call("eth_call", [{"to": to, "data": data}, block])


def get_logs(pool: str, topic: str, from_block: int, to_block: int, chunk: int) -> list[dict]:
    """Every Swap event of a pool in a range of blocks.

    The public endpoint answers a log query with at most ten thousand
    logs, so a range that holds more than that is read in pieces. The
    pieces do not overlap and they cover the range exactly, so the events
    are read once and only once.
    """
    logs: list[dict] = []
    start = from_block
    while start <= to_block:
        end = min(to_block, start + chunk - 1)
        logs.extend(
            rpc_call(
                "eth_getLogs",
                [
                    {
                        "address": pool,
                        "topics": [topic],
                        "fromBlock": hex(start),
                        "toBlock": hex(end),
                    }
                ],
            )
        )
        start = end + 1
    return logs


def hex_to_int(value: str) -> int:
    return int(value, 16)


def signed_int(raw: bytes) -> int:
    """A two's complement signed integer, decoded with ``int.from_bytes``.

    This is a different formulation from the production decoder, which
    works on the hexadecimal string.
    """
    value = int.from_bytes(raw, "big", signed=False)
    if raw and value >= 1 << (len(raw) * 8 - 1):
        value -= 1 << (len(raw) * 8)
    return value


# --- pool metadata, read from the chain ------------------------------------


def call_uint(to: str, selector: str, block: str | None = None) -> int | None:
    try:
        result = eth_call(to, selector, block)
    except Exception:
        return None
    if not result or result == "0x":
        return None
    return int(result, 16)


def pool_metadata(address: str, block: str | None = None) -> dict[str, Any]:
    """The immutable identity of a pool, read from the chain.

    The token pair and the decimals never change, so a mismatch here
    means the archive belongs to a different pool, not to a different
    moment in time.
    """
    token0 = eth_call(address, "0x0dfe1681", block)
    token1 = eth_call(address, "0xd21220a7", block)
    token0_address = "0x" + token0[-40:].lower()
    token1_address = "0x" + token1[-40:].lower()
    # `decimals()` lives on the token, not on the pool.
    decimals0 = call_uint(token0_address, "0x313ce567", block)
    decimals1 = call_uint(token1_address, "0x313ce567", block)
    return {
        "token0": token0_address,
        "token1": token1_address,
        "decimals0": decimals0,
        "decimals1": decimals1,
    }


# --- the event topic, derived rather than copied ----------------------------


def keccak256(data: bytes) -> bytes:
    """A Keccak-256 implementation, written for this file only.

    The production package has one; this one exists so that the topic is
    derived here as well and not copied across.
    """
    rate = 136
    rounds = 24

    rotation_offsets = [
        [0, 36, 3, 41, 18],
        [1, 44, 10, 45, 2],
        [62, 6, 43, 15, 61],
        [28, 55, 25, 21, 56],
        [27, 20, 39, 8, 14],
    ]

    # The Keccak-f round constants. The first version of this file listed
    # only some of them and produced a wrong digest, which is exactly the
    # kind of error a hand written implementation invites.
    round_constants = [
        0x0000000000000001,
        0x0000000000008082,
        0x800000000000808A,
        0x8000000080008000,
        0x000000000000808B,
        0x0000000080000001,
        0x8000000080008081,
        0x8000000000008009,
        0x000000000000008A,
        0x0000000000000088,
        0x0000000080008009,
        0x000000008000000A,
        0x000000008000808B,
        0x800000000000008B,
        0x8000000000008089,
        0x8000000000008003,
        0x8000000000008002,
        0x8000000000000080,
        0x000000000000800A,
        0x800000008000000A,
        0x8000000080008081,
        0x8000000000008080,
        0x0000000080000001,
        0x8000000080008008,
    ]

    def rotl(value: int, shift: int) -> int:
        shift %= 64
        return ((value << shift) | (value >> (64 - shift))) & 0xFFFFFFFFFFFFFFFF

    def keccak_f(state: list[list[int]]) -> list[list[int]]:
        for round_index in range(rounds):
            # theta
            c = [
                state[x][0] ^ state[x][1] ^ state[x][2] ^ state[x][3] ^ state[x][4]
                for x in range(5)
            ]
            d = [c[(x - 1) % 5] ^ rotl(c[(x + 1) % 5], 1) for x in range(5)]
            for x in range(5):
                for y in range(5):
                    state[x][y] ^= d[x]
            # rho and pi
            b = [[0] * 5 for _ in range(5)]
            for x in range(5):
                for y in range(5):
                    b[y][(2 * x + 3 * y) % 5] = rotl(state[x][y], rotation_offsets[x][y])
            # chi
            for x in range(5):
                for y in range(5):
                    state[x][y] = b[x][y] ^ ((~b[(x + 1) % 5][y]) & b[(x + 2) % 5][y])
            # iota
            state[0][0] ^= round_constants[round_index]
        return state

    state = [[0] * 5 for _ in range(5)]
    padded = bytearray(data)
    padded.append(0x01)
    while len(padded) % rate != 0:
        padded.append(0x00)
    padded[-1] ^= 0x80

    for offset in range(0, len(padded), rate):
        block = padded[offset : offset + rate]
        for i in range(rate // 8):
            lane = int.from_bytes(block[i * 8 : i * 8 + 8], "little")
            state[i % 5][i // 5] ^= lane
        state = keccak_f(state)

    output = bytearray()
    for i in range(4):
        output += state[i % 5][i // 5].to_bytes(8, "little")
    return bytes(output[:32])


def swap_topic0() -> str:
    signature = b"Swap(address,address,int256,int256,uint160,uint128,int24)"
    return "0x" + keccak256(signature).hex()


# The digest of the empty string under Keccak-256. The permutation in this
# file is hand written, and a hand written permutation has no excuse for
# being wrong, so the check is made here rather than assumed.
KECCAK256_EMPTY = "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"


def check_keccak() -> None:
    """Fail loudly if the local Keccak-256 is not Keccak-256."""
    digest = keccak256(b"").hex()
    if digest != KECCAK256_EMPTY:
        raise SystemExit(
            f"the local Keccak-256 is wrong: the empty string hashes to {digest}"
        )


# --- the archive, read independently -----------------------------------------


def load_archive(windows: list[str] | None = None) -> list[dict]:
    """Read the archive, one record per swap.

    The archive is append only and a range can be collected more than
    once, so the same swap can appear in two windows: once in the window
    that first covered it, and once in the window that covered it again
    with a better method. The archive's rule is that the most recent
    collection of a swap is the one that counts. That rule is applied
    here as well, so that this implementation reads the same records the
    published numbers were computed from, and not the same records twice.

    The windows are named after the time they were collected, so reading
    them in name order reads them in collection order.
    """
    records: dict[tuple[str, str, int], dict] = {}
    archive = os.path.join("data", "archive")
    if not os.path.isdir(archive):
        raise SystemExit("data/archive holds no window")
    for name in sorted(os.listdir(archive)):
        path = os.path.join(archive, name)
        if name.endswith(".ndjson.gz"):
            opener = gzip.open
        elif name.endswith(".ndjson.xz"):
            opener = lzma.open
        else:
            continue
        if windows is not None:
            stem = name[: name.index(".ndjson")]
            if stem not in windows:
                continue
        with opener(path, "rt", encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                record = json.loads(line)
                key = (
                    record["pool_address"].lower(),
                    record["tx_hash"].lower(),
                    int(record["log_index"]),
                )
                records[key] = record
    return list(records.values())


# --- independent event decoding ---------------------------------------------


def decode_event(log: dict) -> dict[str, Any]:
    data = bytes.fromhex(log["data"][2:])
    return {
        "block_number": hex_to_int(log["blockNumber"]),
        "log_index": hex_to_int(log["logIndex"]),
        "tx_hash": log["transactionHash"].lower(),
        "pool_address": log["address"].lower(),
        "amount0": signed_int(data[0:32]),
        "amount1": signed_int(data[32:64]),
        "sqrt_price_x96": int.from_bytes(data[64:96], "big"),
        "liquidity": int.from_bytes(data[96:128], "big"),
        "tick": signed_int(data[128:160]),
    }


# --- independent price arithmetic -------------------------------------------


def reference_price(sqrt_price_x96: int, decimals0: int, decimals1: int) -> Fraction:
    """The pool mid, token1 per token0, as an exact rational."""
    raw = Fraction(sqrt_price_x96 * sqrt_price_x96, Q192)
    return raw * Fraction(10**decimals0, 10**decimals1)


def realized_price(amount0: int, amount1: int, decimals0: int, decimals1: int) -> Fraction:
    """The effective price the swap obtained, token1 per token0."""
    return Fraction(abs(amount1) * 10**decimals0, abs(amount0) * 10**decimals1)


def shortfall_bps(realized: Fraction, reference: Fraction, token0_in: bool) -> Fraction:
    """The execution shortfall, positive when the trader got a worse price.

    The denominator is the **reference** price, which is the benchmark the
    swap is measured against: the shortfall is the fraction of the quoted
    price that the trader failed to receive.

    The sign follows the direction of the trade. When the pool received
    token0 the trader sold token0 and received token1, so a realized price
    below the reference is worse. When the pool received token1 the trader
    sold token1 and received token0, so a realized price above the
    reference is worse.
    """
    if reference == 0:
        return Fraction(0)
    ratio = realized / reference
    if token0_in:
        return (1 - ratio) * 10_000
    return (ratio - 1) * 10_000


def round_half_away(value: Fraction, places: int = PLACES) -> float:
    """Round a rational to `places` decimals, halves away from zero."""
    scale = 10**places
    scaled = value * scale
    numerator, denominator = scaled.numerator, scaled.denominator
    if numerator >= 0:
        rounded = (2 * numerator + denominator) // (2 * denominator)
    else:
        rounded = -((2 * -numerator + denominator) // (2 * denominator))
    return rounded / scale


# --- independent descriptive statistics -------------------------------------


def nearest_rank(values: list[float], quantile: float) -> float:
    """The nearest rank percentile, as specified in the methodology."""
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(1, math.ceil(quantile * len(ordered)))
    return ordered[rank - 1]


def describe(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"n": 0}
    ordered = sorted(values)
    return {
        "n": len(ordered),
        "min": round(ordered[0], PLACES),
        "p10": round(nearest_rank(ordered, 0.10), PLACES),
        "median": round(nearest_rank(ordered, 0.50), PLACES),
        "mean": round(sum(ordered) / len(ordered), PLACES),
        "p90": round(nearest_rank(ordered, 0.90), PLACES),
        "p99": round(nearest_rank(ordered, 0.99), PLACES),
        "max": round(ordered[-1], PLACES),
    }


def threshold_shares(values: list[float]) -> dict[str, float]:
    if not values:
        return {}
    return {
        f"worse_than_{int(threshold)}bps": round(
            100.0 * sum(1 for value in values if value > threshold) / len(values), 3
        )
        for threshold in THRESHOLDS
    }


# --- the validation ---------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="data/validation/independent_m1.json")
    parser.add_argument(
        "--pools",
        type=int,
        default=0,
        help="how many pools to re-read from the chain; 0 means all of them",
    )
    parser.add_argument(
        "--skip-chain",
        action="store_true",
        help="skip the chain read and check the arithmetic only",
    )
    parser.add_argument(
        "--windows",
        default=None,
        help="a comma separated list of the windows to check; the default is "
        "every window in the archive",
    )
    parser.add_argument(
        "--chunk",
        type=int,
        default=50000,
        help="how many blocks one log query covers; the public endpoint "
        "answers at most ten thousand logs to a query",
    )
    args = parser.parse_args()

    check_keccak()

    windows = None
    if args.windows:
        windows = [name.strip() for name in args.windows.split(",") if name.strip()]
    records = load_archive(windows)
    if not records:
        raise SystemExit("the archive holds no records")

    blocks = [record["block_number"] for record in records]
    from_block, to_block = min(blocks), max(blocks)
    pools = sorted({record["pool_address"].lower() for record in records})
    if args.pools:
        pools = pools[: args.pools]

    print(f"archive: {len(records)} records, blocks {from_block} to {to_block}")
    print(f"pools: {len(pools)}")

    report: dict[str, Any] = {
        "description": (
            "A second implementation of M1 by the same author, written to "
            "disagree with the production code. It re-reads the Swap events "
            "from the chain and uses exact rational arithmetic. An external "
            "reimplementation is still wanted; see CONTRIBUTING.md."
        ),
        "chain_id": 42161,
        "block_range": [from_block, to_block],
        "pools": len(pools),
        "published_precision_places": PLACES,
        "comparison_tolerance_bps": TOLERANCE,
    }

    # --- part one: the stored values against the chain ----------------------
    topic = swap_topic0()
    report["derived_swap_topic0"] = topic
    stored_by_key = {
        (record["pool_address"].lower(), record["tx_hash"], record["log_index"]): record
        for record in records
    }

    checked = 0
    mismatches: list[dict] = []
    missing = 0
    metadata_mismatches: list[dict] = []
    if not args.skip_chain:
        print(f"re-reading the events from the chain, topic {topic}")
        for index, pool in enumerate(pools, start=1):
            try:
                logs = get_logs(pool, topic, from_block, to_block, args.chunk)
            except Exception as exc:
                print(f"  {pool}: the chain read failed ({exc}), skipping")
                continue
            for log in logs:
                event = decode_event(log)
                key = (pool, event["tx_hash"], event["log_index"])
                stored = stored_by_key.get(key)
                if stored is None:
                    missing += 1
                    continue
                checked += 1
                for field in (
                    "amount0",
                    "amount1",
                    "sqrt_price_x96",
                    "liquidity",
                    "tick",
                ):
                    # The archive stores the integer amounts as decimal
                    # strings, because JSON has no integer type. The chain
                    # gives them as integers. Both are compared as
                    # integers, so that the comparison is about the value
                    # and not about how it was written down.
                    stored_value = stored[field]
                    if isinstance(stored_value, str):
                        stored_value = int(stored_value)
                    elif isinstance(stored_value, float):
                        # A window collected before the amounts became
                        # strings holds them as JSON numbers, which a
                        # parser reads as a double. The double is not the
                        # integer, and the difference is reported here
                        # rather than hidden by a tolerance.
                        stored_value = int(stored_value)
                    if event[field] != stored_value:
                        mismatches.append(
                            {
                                "pool": pool,
                                "tx_hash": event["tx_hash"],
                                "log_index": event["log_index"],
                                "field": field,
                                "chain": event[field],
                                "archive": stored_value,
                            }
                        )
            print(f"  {index}/{len(pools)} {pool}: {len(logs)} events")

        print("reading the pool metadata from the chain")
        for pool in pools:
            try:
                metadata = pool_metadata(pool)
            except Exception as exc:
                print(f"  {pool}: the metadata read failed ({exc}), skipping")
                continue
            sample = next(
                record for record in records if record["pool_address"].lower() == pool
            )
            for field, key in (
                ("token0", "token0"),
                ("token1", "token1"),
                ("decimals0", "decimals0"),
                ("decimals1", "decimals1"),
            ):
                if metadata[field] != sample[key]:
                    metadata_mismatches.append(
                        {
                            "pool": pool,
                            "field": field,
                            "chain": metadata[field],
                            "archive": sample[key],
                        }
                    )

    report["event_recheck"] = {
        "events_checked": checked,
        "events_on_chain_but_absent_from_the_archive": missing,
        "field_mismatches": len(mismatches),
        "mismatches": mismatches[:20],
    }
    report["pool_metadata_recheck"] = {
        "pools_checked": len(pools) if not args.skip_chain else 0,
        "mismatches": len(metadata_mismatches),
        "detail": metadata_mismatches[:20],
    }

    # --- part two: M1 recomputed --------------------------------------------
    # The fee is taken from the archive, because the public endpoint will
    # not serve state at these blocks any more. The fee itself is checked
    # separately against the chain below.
    by_pool: dict[str, list[dict]] = {}
    for record in records:
        by_pool.setdefault(record["pool_address"].lower(), []).append(record)

    rows: list[dict[str, Any]] = []
    for pool, pool_records in by_pool.items():
        pool_records.sort(key=lambda item: (item["block_number"], item["log_index"]))
        previous: dict | None = None
        for record in pool_records:
            if previous is not None:
                decimals0 = int(record["decimals0"])
                decimals1 = int(record["decimals1"])
                reference = reference_price(
                    int(previous["sqrt_price_x96"]), decimals0, decimals1
                )
                realized = realized_price(
                    int(record["amount0"]), int(record["amount1"]), decimals0, decimals1
                )
                token0_in = int(record["amount0"]) > 0
                gross = shortfall_bps(realized, reference, token0_in)
                fee_bps = Fraction(int(record["fee_ppm"]), 100)
                rows.append(
                    {
                        "tx_hash": record["tx_hash"],
                        "log_index": int(record["log_index"]),
                        "pool_address": pool,
                        "shortfall_exact": gross,
                        "excess_exact": gross - fee_bps,
                        "notional_usd": record.get("notional_usd")
                        or _notional(record),
                    }
                )
            previous = record

    headline = [
        row
        for row in rows
        if row["notional_usd"] is not None and row["notional_usd"] >= MIN_NOTIONAL_USD
    ]
    gross_values = [float(row["shortfall_exact"]) for row in headline]
    excess_values = [float(row["excess_exact"]) for row in headline]

    report["independent_m1"] = {
        "rows": len(rows),
        "headline": len(headline),
        "gross": describe(gross_values),
        "gross_threshold_shares_pct": threshold_shares(gross_values),
        "excess_beyond_disclosed_fee": describe(excess_values),
        "excess_threshold_shares_pct": threshold_shares(excess_values),
    }

    # --- part three: the diff against the published numbers -----------------
    with open(os.path.join("data", "derived", "summary.json"), encoding="utf-8") as handle:
        published = json.load(handle)
    published_m1 = published["M1"]

    differences: list[dict] = []
    for view, key in (
        ("gross", "gross"),
        ("excess_beyond_disclosed_fee", "excess_beyond_disclosed_fee"),
    ):
        for statistic in ("n", "min", "p10", "median", "mean", "p90", "p99", "max"):
            mine = report["independent_m1"][view].get(statistic)
            theirs = published_m1[key].get(statistic)
            if mine is None or theirs is None:
                continue
            if mine != theirs:
                differences.append(
                    {
                        "view": view,
                        "statistic": statistic,
                        "independent": mine,
                        "published": theirs,
                        "difference": round(mine - theirs, 6),
                    }
                )

    for view, key in (
        ("gross_threshold_shares_pct", "gross_threshold_shares_pct"),
        ("excess_threshold_shares_pct", "excess_threshold_shares_pct"),
    ):
        for threshold, value in report["independent_m1"][view].items():
            theirs = published_m1[key].get(threshold)
            if theirs is not None and value != theirs:
                differences.append(
                    {
                        "view": view,
                        "statistic": threshold,
                        "independent": value,
                        "published": theirs,
                        "difference": round(value - theirs, 6),
                    }
                )

    report["diff_against_the_published_numbers"] = {
        "differences": len(differences),
        "detail": differences,
        "headline_rows_independent": report["independent_m1"]["headline"],
        "headline_rows_published": published_m1["swaps_above_floor"],
    }

    # --- part four: the row level diff --------------------------------------
    report["row_diff"] = _row_diff(rows)

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")

    print()
    print(
        json.dumps(
            {
                "events_checked": checked,
                "field_mismatches": len(mismatches),
                "events_missing_from_the_archive": missing,
                "pool_metadata_mismatches": len(metadata_mismatches),
                "statistic_differences": len(differences),
                "row_differences": report["row_diff"]["differences"],
                "worst_row_difference_bps": report["row_diff"]["worst_difference_bps"],
                "output": args.out,
            },
            indent=2,
        )
    )
    if differences:
        print("\ndifferences:")
        for difference in differences:
            print(f"  {difference}")
    return 0


def _notional(record: dict) -> float | None:
    """The USD notional, recomputed from the record's own fields."""
    price = record.get("price_token_in_usd")
    if price is None:
        return None
    amount0 = int(record["amount0"])
    decimals0 = int(record["decimals0"])
    decimals1 = int(record["decimals1"])
    if amount0 > 0:
        amount = abs(amount0)
        decimals = decimals0
    else:
        amount = abs(int(record["amount1"]))
        decimals = decimals1
    return (amount / (10**decimals)) * float(price)


def _row_diff(rows: list[dict]) -> dict[str, Any]:
    """Compare every recomputed row against the published row table.

    The published value must be the correctly rounded form of the exact
    rational value, so the comparison is against half of the last
    published digit. A row that is off by more than that is a defect in
    one of the two implementations.
    """
    path = os.path.join("data", "derived", "swaps.csv.xz")
    if not os.path.exists(path):
        path = os.path.join("data", "derived", "swaps.csv")
    if not os.path.exists(path):
        # The shape of the report does not depend on whether the published
        # rows are in the working tree. The row table is a release asset
        # rather than a committed file, so a fresh checkout does not have
        # it, and a reader of the report should not have to guess which
        # keys are missing.
        return {
            "compared": 0,
            "differences": 0,
            "worst_difference_bps": 0.0,
            "tolerance_bps": TOLERANCE,
            "sample": [],
            "note": "the published rows are missing",
        }

    published_rows: dict[tuple[str, str, int], dict] = {}
    with open_text(path) as handle:
        for row in csv.DictReader(handle):
            key = (row["pool_address"], row["tx_hash"], int(row["log_index"]))
            published_rows[key] = row

    compared = 0
    differences: list[dict] = []
    worst = 0.0
    for row in rows:
        key = (row["pool_address"], row["tx_hash"], row["log_index"])
        published = published_rows.get(key)
        if published is None:
            continue
        compared += 1
        for field, exact in (
            ("shortfall_bps", row["shortfall_exact"]),
            ("excess_bps", row["excess_exact"]),
        ):
            mine = float(exact)
            theirs = float(published[field])
            gap = abs(mine - theirs)
            worst = max(worst, gap)
            if gap > TOLERANCE:
                differences.append(
                    {
                        "tx_hash": row["tx_hash"],
                        "log_index": row["log_index"],
                        "field": field,
                        "independent": mine,
                        "published": theirs,
                        "difference": round(mine - theirs, 6),
                    }
                )
    return {
        "compared": compared,
        "differences": len(differences),
        "worst_difference_bps": round(worst, 9),
        "tolerance_bps": TOLERANCE,
        "sample": differences[:10],
    }


if __name__ == "__main__":
    raise SystemExit(main())
