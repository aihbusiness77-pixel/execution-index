"""Build the calldata profiles that locate the slippage bound argument.

For every transaction the script reads the realised output from the swap
event and tests each 32 byte word of the calldata against it. A candidate
bound is plausible when it is positive, does not exceed the realised
output, and is not more than a factor of two below it.

Three numbers decide whether a position is a slippage bound:

``zero_pct``
    How often the position is zero. Traders that set no bound pass zero,
    so a high zero rate is expected for a genuine bound argument.

``plausible_among_non_zero_pct``
    How often the position is plausible when it is not zero. A genuine
    bound is almost always plausible, because the trader expected to
    receive close to the bound.

``exact_ratio_pct``
    How often the realised output equals the candidate exactly. A position
    that is always exactly equal to the realised output is not a bound at
    all. It is the amount the trader asked to receive, which means the
    order is an exact output order and its protection sits on the input
    side instead.

The output of the script is ``data/calldata_profiles.json``. Every profile
carries the evidence that produced it, so a reader can audit the claim.
"""

from __future__ import annotations

import collections
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from execution_index import dataset  # noqa: E402
from execution_index.calldata import (  # noqa: E402
    SELECTOR_INCH_SWAP,
    SELECTOR_INCH_UNOSWAP,
    SELECTOR_UNIVERSAL_ROUTER_EXECUTE,
    SELECTOR_UNIVERSAL_ROUTER_EXECUTE_DEADLINE,
    SELECTOR_V2_SWAP_EXACT_TOKENS_FOR_TOKENS,
    SELECTOR_V2_SWAP_TOKENS_FOR_EXACT_TOKENS,
    SELECTOR_V3_ROUTER02_EXACT_INPUT_SINGLE,
    SELECTOR_V3_ROUTER02_EXACT_INPUT_SINGLE_NO_DEADLINE,
    SELECTOR_V3_ROUTER_EXACT_INPUT,
    SELECTOR_V3_ROUTER_EXACT_INPUT_SINGLE,
    SELECTOR_V3_ROUTER_EXACT_OUTPUT,
    SELECTOR_V3_ROUTER_EXACT_OUTPUT_SINGLE,
)
from execution_index.rpc import JsonRpc  # noqa: E402

# Selectors whose function interface is known. The argument layout follows
# from the interface, so the empirical method is not applied to them.
ABI_HANDLED_SELECTORS = {
    SELECTOR_V3_ROUTER_EXACT_INPUT_SINGLE.lower(),
    SELECTOR_V3_ROUTER02_EXACT_INPUT_SINGLE.lower(),
    SELECTOR_V3_ROUTER02_EXACT_INPUT_SINGLE_NO_DEADLINE.lower(),
    SELECTOR_V3_ROUTER_EXACT_OUTPUT_SINGLE.lower(),
    SELECTOR_V3_ROUTER_EXACT_INPUT.lower(),
    SELECTOR_V3_ROUTER_EXACT_OUTPUT.lower(),
    SELECTOR_UNIVERSAL_ROUTER_EXECUTE.lower(),
    SELECTOR_UNIVERSAL_ROUTER_EXECUTE_DEADLINE.lower(),
    SELECTOR_INCH_UNOSWAP.lower(),
    SELECTOR_INCH_SWAP.lower(),
    SELECTOR_V2_SWAP_EXACT_TOKENS_FOR_TOKENS.lower(),
    SELECTOR_V2_SWAP_TOKENS_FOR_EXACT_TOKENS.lower(),
}

MAX_SHORTFALL_FACTOR = 2.0
MAX_WORD_INDEX = 40
MIN_SUPPORT = 5
MIN_TRANSACTIONS = 10
BATCH_ENDPOINT = "https://arbitrum-one-rpc.publicnode.com"

# A slippage bound is denominated in the output token, so the realised
# output divided by the bound stays within a narrow band. Values outside
# this band are deadlines, nonces or timestamps rather than bounds.
MIN_RATIO = 0.5
MAX_RATIO = 20.0


def plausible(minimum: int, realised: int) -> bool:
    if minimum <= 0 or realised <= 0:
        return False
    if minimum > realised:
        return False
    return realised <= minimum * MAX_SHORTFALL_FACTOR


def analyse(transactions: dict[str, dict], outputs: dict[str, int]) -> dict:
    zeros: dict[str, collections.Counter[int]] = collections.defaultdict(collections.Counter)
    non_zero: dict[str, collections.Counter[int]] = collections.defaultdict(collections.Counter)
    consistent: dict[str, collections.Counter[int]] = collections.defaultdict(collections.Counter)
    tight: dict[str, collections.Counter[int]] = collections.defaultdict(collections.Counter)
    ratios: dict[str, dict[int, list[float]]] = collections.defaultdict(lambda: collections.defaultdict(list))
    totals: collections.Counter[str] = collections.Counter()

    for tx_hash, transaction in transactions.items():
        realised = outputs.get(tx_hash)
        if not realised:
            continue
        calldata = transaction.get("input") or ""
        if len(calldata) < 10:
            continue
        selector = calldata[:10].lower()
        raw = calldata[10:]
        if raw.startswith("0x"):
            raw = raw[2:]
        if len(raw) % 2:
            raw = raw[:-1]
        data = bytes.fromhex(raw)
        word_count = min(len(data) // 32, MAX_WORD_INDEX + 1)
        totals[selector] += 1
        for index in range(word_count):
            value = int.from_bytes(data[index * 32 : (index + 1) * 32], "big")
            if value == 0:
                zeros[selector][index] += 1
                continue
            non_zero[selector][index] += 1
            # A successful trade can never deliver less than the trader's
            # own minimum, so the true bound satisfies this in every sample.
            if value <= realised:
                consistent[selector][index] += 1
                if realised <= value * MAX_SHORTFALL_FACTOR:
                    tight[selector][index] += 1
                ratios[selector][index].append(realised / value)

    report: dict[str, dict] = {}
    for selector, total in totals.items():
        if total < MIN_TRANSACTIONS:
            continue
        candidates = []
        for index, count in non_zero[selector].items():
            if count < MIN_SUPPORT:
                continue
            samples = ratios[selector][index]
            if not samples:
                continue
            median_ratio = statistics.median(samples)
            # A bound is denominated in the same token as the output, so it
            # has to be of the same order of magnitude. A deadline, a nonce
            # or a timestamp is smaller by many orders of magnitude and is
            # therefore excluded here.
            if not (MIN_RATIO <= median_ratio <= MAX_RATIO):
                continue
            rate = consistent[selector][index] / count
            candidates.append((rate, count, index, median_ratio))
        if not candidates:
            continue
        candidates.sort(reverse=True)
        best_rate, best_count, best_index, best_median = candidates[0]
        samples = ratios[selector][best_index]
        exact = sum(1 for value in samples if abs(value - 1.0) < 1e-9)
        runner_up_rate = candidates[1][0] if len(candidates) > 1 else 0.0
        report[selector] = {
            "transactions": total,
            "best_word_index": best_index,
            "non_zero_count": best_count,
            "zero_pct": round(100.0 * zeros[selector][best_index] / total, 2),
            "consistent_pct": round(100.0 * best_rate, 2),
            "tight_pct": round(100.0 * tight[selector][best_index] / best_count, 2),
            "exact_ratio_pct": round(100.0 * exact / len(samples), 2) if samples else 0.0,
            "median_realised_over_min": round(best_median, 4),
            "runner_up_word_index": candidates[1][2] if len(candidates) > 1 else None,
            "runner_up_pct": round(100.0 * runner_up_rate, 2),
        }
    return report


def classify(entry: dict) -> str:
    """Classify a located position as a bound, an exact amount, or neither.

    The position has to be consistent with the outcome in every sample, and
    it has to be clearly better than the runner up, otherwise the position
    is not identified and the function stays uncovered.
    """
    if entry["consistent_pct"] < 99.0:
        return "unresolved"
    if entry["runner_up_pct"] >= 95.0:
        return "ambiguous"
    if entry["exact_ratio_pct"] >= 99.0:
        return "exact_amount"
    return "minimum_output"


def take_sample(records, limit: int) -> dict:
    """The first ``limit`` transactions of a record stream.

    The sample is taken in block order and every record of a transaction
    is kept, so a transaction that swapped in more than one pool is not
    cut in half.

    A sample rather than the whole dataset is what makes the profiles
    stable. The series grows every ten minutes, and a profile derived
    from all of it would change as the series grows, which would change
    the way the trader's bound is decoded and therefore the published
    numbers. The first transactions of the series never change, so a
    sample taken from the start of the series is fixed for good.
    """
    outputs: dict[str, int] = {}
    hashes: list[str] = []
    seen: set[str] = set()
    blocks: list[int] = []
    block_of: dict[str, int] = {}
    calldata: dict[str, str] = {}
    for record, _swaps_in_transaction in records:
        tx_hash = str(record["tx_hash"]).lower()
        if tx_hash not in seen:
            if len(hashes) >= limit:
                break
            seen.add(tx_hash)
            hashes.append(tx_hash)
        amount0 = int(record["amount0"])
        amount1 = int(record["amount1"])
        outputs[tx_hash] = abs(amount1) if amount0 > 0 else abs(amount0)
        blocks.append(int(record["block_number"]))
        block_of[tx_hash] = int(record["block_number"])
        calldata_value = record.get("tx_input")
        if calldata_value:
            calldata[tx_hash] = calldata_value
    return {
        "outputs": outputs,
        "hashes": hashes,
        "blocks": blocks,
        "block_of": block_of,
        "calldata": calldata,
    }


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", default="data/raw")
    parser.add_argument("--archive", default="data/archive")
    parser.add_argument("--out", default="data/calldata_profiles.json")
    parser.add_argument("--cache", default="data/cache/calldata_cache.json")
    parser.add_argument(
        "--sample",
        type=int,
        default=12_000,
        help="the number of transactions the profiles are derived from",
    )
    parser.add_argument(
        "--validation-sample",
        type=int,
        default=12_000,
        help="the number of transactions the profiles are validated on",
    )
    parser.add_argument(
        "--split",
        action="store_true",
        help="derive the profiles on one sample and validate them on a "
        "second, disjoint sample",
    )
    args = parser.parse_args()

    records = dataset.iter_ordered_records(args.raw, args.archive)
    discovery = take_sample(records, args.sample)
    validation_sample = (
        take_sample(records, args.validation_sample) if args.split else None
    )
    if not discovery["hashes"]:
        print("no raw records found", file=sys.stderr)
        return 1

    outputs: dict[str, int] = dict(discovery["outputs"])
    hashes: list[str] = list(discovery["hashes"])
    blocks: list[int] = list(discovery["blocks"])
    block_of: dict[str, int] = dict(discovery["block_of"])
    calldata: dict[str, str] = dict(discovery["calldata"])

    first_block = min(blocks)
    last_block = max(blocks)
    discovery_blocks = set(blocks)
    validation_blocks: set[int] = set()
    if validation_sample is not None:
        validation_blocks = set(validation_sample["blocks"])
        outputs.update(validation_sample["outputs"])
        block_of.update(validation_sample["block_of"])
        calldata.update(validation_sample["calldata"])
        hashes = hashes + validation_sample["hashes"]

    # The raw records carry the transaction calldata, so the chain is only
    # asked for the transactions whose calldata the collector could not
    # fetch. The cache is keyed by transaction hash, so it survives the
    # collection cycles.
    cache_path = args.cache
    cache: dict = {}
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as handle:
                cache = json.load(handle)
        except Exception:
            cache = {}
    cached = cache.get("transactions", {}) if isinstance(cache, dict) else {}

    missing = [tx_hash for tx_hash in hashes if tx_hash not in calldata]
    fetched_from_cache = 0
    still_missing: list[str] = []
    for tx_hash in missing:
        entry = cached.get(tx_hash)
        if entry and entry.get("input"):
            calldata[tx_hash] = entry["input"]
            fetched_from_cache += 1
        else:
            still_missing.append(tx_hash)
    if still_missing:
        rpc = JsonRpc(BATCH_ENDPOINT)
        fetched = rpc.get_transactions(still_missing)
        for tx_hash, transaction in fetched.items():
            value = transaction.get("input")
            if value:
                calldata[tx_hash] = value
                cached[tx_hash] = {"to": transaction.get("to"), "input": value}
    if still_missing:
        os.makedirs(os.path.dirname(cache_path) or ".", exist_ok=True)
        with open(cache_path, "w", encoding="utf-8") as handle:
            json.dump({"transactions": cached}, handle)
    print(
        f"transactions: {len(hashes)}, with calldata: {len(calldata)}, "
        f"from the cache: {fetched_from_cache}, fetched from the chain: {len(still_missing)}"
    )

    transactions = {
        tx_hash: {"to": None, "input": calldata[tx_hash]}
        for tx_hash in hashes
        if tx_hash in calldata
    }

    def restrict(allowed: set[int]) -> tuple[dict[str, int], dict[str, dict]]:
        selected_outputs = {
            tx_hash: value
            for tx_hash, value in outputs.items()
            if block_of.get(tx_hash) in allowed
        }
        selected_transactions = {
            tx_hash: transaction
            for tx_hash, transaction in transactions.items()
            if tx_hash in selected_outputs
        }
        return selected_outputs, selected_transactions

    discovery_outputs, discovery_transactions = restrict(discovery_blocks)
    report = analyse(discovery_transactions, discovery_outputs)

    profiles = []
    for selector, entry in sorted(report.items(), key=lambda item: -item[1]["transactions"]):
        kind = classify(entry)
        if kind in ("unresolved", "ambiguous"):
            continue
        if selector in ABI_HANDLED_SELECTORS:
            # The function interface is known, so the argument layout is
            # known too. The empirical method is not needed and is not
            # allowed to override the interface.
            continue
        profiles.append(
            {
                "selector": selector,
                "kind": kind,
                "word_index": entry["best_word_index"],
                "evidence": entry,
            }
        )

    validation: dict[str, dict] = {}
    discarded: list[dict] = []
    if validation_blocks:
        validation_outputs, validation_transactions = restrict(validation_blocks)
        held_out = analyse(validation_transactions, validation_outputs)
        kept: list[dict] = []
        for profile in profiles:
            entry = held_out.get(profile["selector"])
            if entry is None:
                validation[profile["selector"]] = {
                    "transactions": 0,
                    "consistent_pct": None,
                    "note": "the function did not appear in the validation window",
                }
                discarded.append(
                    {
                        "selector": profile["selector"],
                        "reason": "the function did not appear in the held-out sample",
                    }
                )
                continue
            held_out_kind = classify(entry)
            validation[profile["selector"]] = {
                "transactions": entry["transactions"],
                "consistent_pct": entry["consistent_pct"],
                "tight_pct": entry["tight_pct"],
                "median_realised_over_min": entry["median_realised_over_min"],
                "zero_pct": entry["zero_pct"],
                "kind": held_out_kind,
            }
            # The method is pre-registered: a profile that does not hold on
            # the held-out half is discarded. The held-out half has to reach
            # the same conclusion about the position, and it has to reach it
            # on the same word.
            if held_out_kind != profile["kind"] or (
                entry["best_word_index"] != profile["word_index"]
            ):
                discarded.append(
                    {
                        "selector": profile["selector"],
                        "reason": (
                            f"the held-out sample reached {held_out_kind} at word "
                            f"{entry['best_word_index']}"
                        ),
                    }
                )
                continue
            kept.append(profile)
        profiles = kept

    payload = {
        "description": (
            "Empirical location of the slippage bound argument in router calldata, "
            "derived from Arbitrum One swap data."
        ),
        "chain_id": 42161,
        "source_dataset": {
            "raw_directory": args.raw,
            "archive_directory": args.archive,
            "from_block": first_block,
            "to_block": last_block,
            "records": len(blocks),
            "transactions": len(discovery["hashes"]),
            "sampling": (
                "the first transactions of the series in block order, so that "
                "the profiles do not change as the series grows"
            ),
            "sample_limit": args.sample,
        },
        "discovery": {
            "from_block": min(discovery_blocks) if discovery_blocks else None,
            "to_block": max(discovery_blocks) if discovery_blocks else None,
            "transactions": len(discovery_outputs),
        },
        "validation_window": {
            "from_block": min(validation_blocks) if validation_blocks else None,
            "to_block": max(validation_blocks) if validation_blocks else None,
            "transactions": len(validation_outputs),
            "results": validation,
            "discarded": discarded,
        },
        "method": {
            "consistency_rule": "a successful trade cannot deliver less than the trader's own minimum",
            "magnitude_band": f"{MIN_RATIO} <= realised / candidate <= {MAX_RATIO}",
            "tight_band": "realised <= 2 * candidate",
            "minimum_support": MIN_SUPPORT,
            "minimum_transactions": MIN_TRANSACTIONS,
            "exact_output_rule": "a position equal to the realised output in every sample is an exact amount",
        },
        "profiles": profiles,
    }
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")

    print(
        f"{'selector':12s} {'txs':>5s} {'word':>5s} {'kind':>16s} {'zero%':>7s} "
        f"{'consistent%':>12s} {'tight%':>7s} {'exact%':>7s}"
    )
    for profile in profiles:
        evidence = profile["evidence"]
        print(
            f"{profile['selector']:12s} {evidence['transactions']:5d} {profile['word_index']:5d} "
            f"{profile['kind']:>16s} {evidence['zero_pct']:6.2f}% "
            f"{evidence['consistent_pct']:11.2f}% {evidence['tight_pct']:6.2f}% "
            f"{evidence['exact_ratio_pct']:6.2f}%"
        )
    if validation:
        print("\nheld-out validation:")
        for selector, entry in validation.items():
            print(
                f"  {selector:12s} txs={entry['transactions']:5d} "
                f"consistent={entry['consistent_pct']}% tight={entry.get('tight_pct')}%"
            )
    print(f"\nwrote {args.out} with {len(profiles)} profiles")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
