"""Collection of raw swap records from public chain data.

The collector is deliberately simple and append only. It never deletes data,
it never rewrites history, and it records the block range it covered so that
any third party can rebuild the raw set from the public chain.

Each raw record is self contained. It carries the decoded swap event, the
pool metadata, the fee that was in force at the swap's own block, the USD
price used for sizing, the transaction destination, and the transaction
calldata. The calldata is kept because the trader's minimum output is only
recoverable from it, and keeping it makes the slippage metric verifiable
without a second collector run.
"""

from __future__ import annotations

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

from .calldata import decode_limit
from .decode import SWAP_TOPIC0, decode_swap_log
from .fees import FeeSchedule, build_schedules, save_schedules
from .rpc import DEFAULT_ENDPOINTS, JsonRpc
from .venue import VenueRegistry, default_registry

# How many pools are queried at the same time. The endpoint is public and
# free, so the collector stays polite rather than fast.
LOG_WORKERS = 4


def load_json(path: str, default: Any = None) -> Any:
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def save_json(path: str, payload: Any) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")


def refresh_prices(
    rpc: JsonRpc,
    universe: list[dict[str, Any]],
    path: str,
    max_age_hours: int = 24,
) -> dict[str, float]:
    """Refresh the USD price cache for the tokens in the universe."""
    from .pools import fetch_token_prices

    cache = load_json(path, {}) or {}
    fetched_at = cache.get("fetched_at")
    fresh = False
    if fetched_at:
        age = (
            datetime.now(timezone.utc) - datetime.fromisoformat(fetched_at)
        ).total_seconds() / 3600.0
        fresh = age < max_age_hours
    if not fresh:
        prices = fetch_token_prices(rpc, universe)
        if prices:
            cache = {
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "prices": prices,
            }
            save_json(path, cache)
    return {token.lower(): float(value) for token, value in (cache.get("prices") or {}).items()}


def collect(
    rpc: JsonRpc,
    universe: list[dict[str, Any]],
    from_block: int,
    to_block: int,
    out_directory: str,
    sample_transactions: int = 0,
    prices: dict[str, float] | None = None,
    registry: VenueRegistry | None = None,
    tx_rpc: JsonRpc | None = None,
    fee_schedule_path: str | None = None,
    state_rpc: JsonRpc | None = None,
    fee_probe_step: int = 500,
    head_block: int | None = None,
    head_timestamp: int | None = None,
    keep_calldata: bool = True,
) -> dict[str, Any]:
    """Collect swaps for the universe over a block range into an NDJSON file."""
    os.makedirs(out_directory, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = os.path.join(out_directory, f"swaps_{stamp}.ndjson")
    prices = prices or {}
    registry = registry or default_registry()

    print("sampling pool fees on chain")
    schedules = build_schedules(
        rpc=rpc,
        universe=universe,
        from_block=from_block,
        to_block=to_block,
        probe_step=fee_probe_step,
        state_rpc=state_rpc,
    )
    changed = [address for address, schedule in schedules.items() if not schedule.constant]
    if fee_schedule_path:
        save_schedules(fee_schedule_path, schedules)
    print(
        f"fee schedules built for {len(schedules)} pools, "
        f"{len(changed)} pools changed fee inside the window"
    )

    def fetch_logs(pool: dict[str, Any]) -> tuple[str, list[dict] | None]:
        address = pool["address"]
        try:
            return address, rpc.get_logs(address, SWAP_TOPIC0, from_block, to_block)
        except Exception as exc:
            print(f"logs failed for {pool.get('name', address)}: {exc}")
            return address, None

    # The pools are queried at the same time, a few at a time. The endpoint
    # is public and free, so the collector stays polite rather than fast,
    # but a long catch-up window has to finish inside the workflow timeout.
    print(f"reading the swap events of {len(universe)} pools")
    with ThreadPoolExecutor(max_workers=LOG_WORKERS) as executor:
        fetched = list(executor.map(fetch_logs, universe))

    records: list[dict[str, Any]] = []
    pools_failed: list[str] = []
    for pool, (address, logs) in zip(universe, fetched):
        if logs is None:
            pools_failed.append(address)
            continue
        schedule = schedules.get(address.lower())
        for log in logs:
            try:
                swap = decode_swap_log(
                    log,
                    pool["token0"],
                    pool["token1"],
                    int(pool["decimals0"]),
                    int(pool["decimals1"]),
                )
            except Exception as exc:
                print(f"decode failed in {address}: {exc}")
                continue
            fee_ppm, fee_source = (
                schedule.fee_at(swap.block_number)
                if schedule
                else (int(pool.get("fee_ppm", 0)), "frozen")
            )
            records.append(
                {
                    "block_number": swap.block_number,
                    "log_index": swap.log_index,
                    "tx_hash": swap.tx_hash,
                    "pool_address": swap.pool_address,
                    "pool_name": pool.get("name", ""),
                    "pool_protocol": pool.get("protocol", ""),
                    "token0": swap.token0,
                    "token1": swap.token1,
                    "decimals0": swap.decimals0,
                    "decimals1": swap.decimals1,
                    # The integer amounts are written as decimal strings.
                    # JSON has no integer type, and a parser that maps a
                    # number to a double loses the last digits of an
                    # amount of a hundred thousand dollars in eighteen
                    # decimals. A string is exact everywhere.
                    "amount0": str(swap.amount0),
                    "amount1": str(swap.amount1),
                    "fee_ppm": fee_ppm,
                    "fee_source": fee_source,
                    "variable_fee": bool(pool.get("variable_fee", False)),
                    "sqrt_price_x96": str(swap.sqrt_price_x96),
                    "liquidity": str(swap.liquidity),
                    "tick": swap.tick,
                    "tx_to": None,
                    "tx_selector": None,
                    "tx_input": None,
                    "venue_class": "unknown",
                    "venue_address": None,
                    "amount_out_min_raw": None,
                    "amount_out_exact_raw": None,
                    "min_output_source": None,
                    "order_type": None,
                    "limit_validated": None,
                    "price_token_in_usd": prices.get(swap.token_in),
                    "price_fetched_at": None,
                }
            )

    records.sort(key=lambda item: (item["block_number"], item["log_index"]))

    # Fetch the transactions that carried the swaps. This is what makes the
    # venue classification and the slippage limit coverage meaningful, so it
    # is done for every distinct transaction by default.
    unique_hashes: list[str] = []
    seen_hashes: set[str] = set()
    for record in records:
        if record["tx_hash"] not in seen_hashes:
            seen_hashes.add(record["tx_hash"])
            unique_hashes.append(record["tx_hash"])

    selected = unique_hashes
    if sample_transactions > 0 and len(unique_hashes) > sample_transactions:
        stride = max(1, len(unique_hashes) // sample_transactions)
        selected = unique_hashes[::stride][:sample_transactions]

    transactions: dict[str, dict] = {}
    if selected:
        fetcher = tx_rpc or rpc
        try:
            transactions = fetcher.get_transactions(selected)
        except Exception as exc:
            print(f"transaction fetch failed: {exc}")

    decoded = 0
    # How many measured swaps each transaction produced. A transaction that
    # moved several pools cannot be attributed a single slippage bound.
    swaps_per_transaction: dict[str, int] = {}
    for record in records:
        swaps_per_transaction[record["tx_hash"]] = (
            swaps_per_transaction.get(record["tx_hash"], 0) + 1
        )

    for record in records:
        transaction = transactions.get(record["tx_hash"])
        if not transaction:
            continue
        decoded += 1
        target = transaction.get("to")
        target = target.lower() if target else None
        calldata = transaction.get("input") or ""
        record["tx_to"] = target
        record["tx_selector"] = calldata[:10].lower() if calldata else None
        # The calldata is the largest part of a record. When the archive
        # has passed the pre-registered threshold, it is not stored, and
        # the decoded trader's bound that was read from it stays in the
        # record. The transaction hash stays too: it is the key that makes
        # a record verifiable, and it is how the calldata is fetched
        # again if a better decoder comes later.
        record["tx_input"] = calldata if keep_calldata else None
        venue_class, venue_address = registry.classify(target, record["pool_address"])
        record["venue_class"] = venue_class
        record["venue_address"] = venue_address
        realised_out = (
            abs(int(record["amount1"]))
            if int(record["amount0"]) > 0
            else abs(int(record["amount0"]))
        )
        limit = decode_limit(
            calldata,
            record["token0"],
            record["token1"],
            record["fee_ppm"],
            realised_out=realised_out,
            swaps_in_transaction=swaps_per_transaction.get(record["tx_hash"], 1),
        )
        if limit is not None:
            record["amount_out_min_raw"] = (
                str(limit.amount_out_min_raw)
                if limit.amount_out_min_raw is not None
                else None
            )
            record["amount_out_exact_raw"] = (
                str(limit.amount_out_exact_raw)
                if limit.amount_out_exact_raw is not None
                else None
            )
            record["min_output_source"] = limit.source
            record["order_type"] = limit.order_type
            record["limit_validated"] = limit.validated

    summary = {
        "file": os.path.basename(out_path),
        "from_block": from_block,
        "to_block": to_block,
        "blocks": to_block - from_block + 1,
        # The head of the chain at the moment the window was planned. The
        # window may stop short of it, because the window is bounded, and
        # the head is what says how fast the chain is running. Two
        # windows carry it, so the rate of the chain is measured by the
        # archive rather than assumed by it.
        "head_block": head_block,
        "head_timestamp": head_timestamp,
        # Whether the transaction calldata was stored. The storage rule
        # in DECISIONS.md D27 drops it from the windows collected after
        # the archive passes 500 megabytes, and the record says which
        # windows those are.
        "calldata_stored": bool(keep_calldata),
        "pools": len(universe),
        "pools_failed": pools_failed,
        "records": len(records),
        "transactions_requested": len(selected),
        "transactions_decoded": decoded,
        "pools_with_fee_change": len(changed),
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "endpoint": rpc.url,
        "state_endpoint": state_rpc.url if state_rpc else rpc.url,
    }

    # A window with a hole in it is not written. The missing pool would
    # leave a gap that no later window can fill, because the series only
    # moves forward. The cycle fails instead, the collector state is not
    # advanced, and the next cycle collects the same range again.
    if pools_failed:
        print(
            f"the window is incomplete, {len(pools_failed)} pools could not be "
            "read, so it is not written"
        )
        print(json.dumps(summary, indent=2))
        return summary

    with open(out_path, "w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, sort_keys=True) + "\n")

    # The window metadata is written next to the window itself. The archive
    # carries it along, so the block range that was asked for is part of the
    # published record and a gap in the series can be detected rather than
    # inferred from the records that happen to exist.
    metadata_path = out_path[: -len(".ndjson")] + ".json"
    with open(metadata_path, "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2, sort_keys=True)
        handle.write("\n")

    print(json.dumps(summary, indent=2))
    return summary


def rotate_endpoints(urls: list[str] | None = None) -> list[str]:
    return list(urls or DEFAULT_ENDPOINTS)
