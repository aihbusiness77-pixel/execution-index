"""Re-decode the slippage bound fields of an existing raw dataset.

This is an audit tool, not a step of the pipeline. The measurement decodes
the trader's output bound when the dataset is read, so the raw record is
never rewritten and the archive stays exactly as it was collected. An
improvement to the decoder therefore shows up as a diff of the derived
rows on the same block range, which is what the audit trail is for.

The script is kept because it is useful for checking a single window by
hand: it rewrites the bound fields of one raw file and reports what it
found. It must not be run over the archive, because the archive is the
evidence.

Only the calldata derived fields are rewritten. The swap events, the pool
metadata, the fees and the prices are left exactly as they were collected.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from execution_index.calldata import decode_limit, load_profiles  # noqa: E402

FIELDS = (
    "amount_out_min_raw",
    "amount_out_exact_raw",
    "min_output_source",
    "order_type",
    "limit_validated",
)


def redecode(path: str, in_place: bool = True) -> dict[str, int]:
    profiles = load_profiles()
    counts = {
        "records": 0,
        "with_order_type": 0,
        "with_bound": 0,
        "with_exact_output": 0,
        "invalid_bounds": 0,
    }
    swaps_per_transaction: dict[str, int] = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line)
            swaps_per_transaction[record["tx_hash"]] = (
                swaps_per_transaction.get(record["tx_hash"], 0) + 1
            )

    updated: list[dict] = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line)
            counts["records"] += 1
            for field in FIELDS:
                record[field] = None
            calldata = record.get("tx_input")
            if calldata:
                realised = (
                    abs(int(record["amount1"]))
                    if int(record["amount0"]) > 0
                    else abs(int(record["amount0"]))
                )
                limit = decode_limit(
                    calldata,
                    record["token0"],
                    record["token1"],
                    int(record.get("fee_ppm", 0)),
                    realised_out=realised,
                    swaps_in_transaction=swaps_per_transaction.get(record["tx_hash"], 1),
                    profiles=profiles,
                )
                if limit is not None:
                    record["amount_out_min_raw"] = limit.amount_out_min_raw
                    record["amount_out_exact_raw"] = limit.amount_out_exact_raw
                    record["min_output_source"] = limit.source
                    record["order_type"] = limit.order_type
                    record["limit_validated"] = limit.validated
                    counts["with_order_type"] += 1
                    if limit.amount_out_min_raw is not None:
                        counts["with_bound"] += 1
                        if limit.validated is False:
                            counts["invalid_bounds"] += 1
                    if limit.order_type == "exact_output":
                        counts["with_exact_output"] += 1
            updated.append(record)

    if in_place:
        target = path
    else:
        stem, extension = os.path.splitext(path)
        target = f"{stem}.redecoded{extension}"
    with open(target, "w", encoding="utf-8") as handle:
        for record in updated:
            handle.write(json.dumps(record, sort_keys=True) + "\n")

    counts["output"] = target
    print(json.dumps(counts, indent=2))
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", default="data/raw")
    parser.add_argument("--file", default=None, help="a single file; default is the newest")
    parser.add_argument("--copy", action="store_true", help="write a new file instead")
    args = parser.parse_args()

    if args.file:
        path = args.file
    else:
        files = sorted(
            os.path.join(args.raw, name)
            for name in os.listdir(args.raw)
            if name.endswith(".ndjson")
        )
        if not files:
            print("no raw files found", file=sys.stderr)
            return 1
        path = files[-1]

    print("re-decoding", path)
    redecode(path, in_place=not args.copy)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
