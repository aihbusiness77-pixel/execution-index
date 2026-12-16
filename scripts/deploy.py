"""Publish the index on a testnet.

The index is a measurement, and the contract carries it as a dated
publication: the numbers, the digest of the snapshot they came from, the
method in one line, and the pool table. A reader can check the contract
against the published snapshot without trusting this project, and the
history of the publications is kept on chain.

The deployment is scripted rather than clicked, because the project has no
build step and no dependencies: the transaction is signed by the standard
library, and the numbers are computed from the archive by the same code
that produced the publication.

Usage:
    python scripts/deploy.py --network arbitrum-sepolia --dry-run
    python scripts/deploy.py --network arbitrum-sepolia
    python scripts/deploy.py --network robinhood-testnet --dry-run
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import sys
import time
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from execution_index import abi, metrics, tx  # noqa: E402
from execution_index.pools import load_universe  # noqa: E402
from execution_index.rpc import JsonRpc, RpcError  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARCHIVE = os.path.join(ROOT, "data", "archive")
ARTIFACT = os.path.join(ROOT, "contracts", "build", "ExecutionIndex.json")
NETWORKS = os.path.join(ROOT, "data", "networks.json")
SUMMARY = os.path.join(ROOT, "data", "derived", "summary.json")
PUBLISHED = os.path.join(ROOT, "snapshots", "published")
DEPLOYMENTS = os.path.join(ROOT, "data", "deployments.json")
WALLET = os.path.join(ROOT, ".secrets", "wallet.json")

# The buckets, in the order the contract stores them.
BUCKETS = ("under_100", "100_1k", "1k_10k", "10k_100k", "over_100k")

# The method, in one line, as the contract carries it.
METHOD = (
    "Pre-swap mid from the previous Swap event in the same pool; exact "
    "rational arithmetic; rounded once at the end to 4 decimals; the fee "
    "read on chain at the swap's own block."
)

SCALE = 10_000


def scaled(value: float) -> int:
    """A published number, scaled by 1e4 and rounded half up."""
    return int(Decimal(str(value)).scaleb(4).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def load_json(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def file_digest(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load_wallet(path: str) -> tuple[int, str]:
    if not os.path.exists(path):
        raise SystemExit(
            f"no wallet at {path}. Create one with python scripts/create_wallet.py"
        )
    payload = load_json(path)
    private_key = int(str(payload["private_key"]), 16)
    return private_key, tx.checksum_address(payload["address"])


def published_date(summary: dict) -> str:
    """The label of the publication.

    It is the label rather than the date, because the contract carries
    the publication itself: a day may carry more than one publication,
    and each of them is a different set of numbers with a different
    digest.
    """
    label = str(summary.get("publication_label") or "")
    if label:
        return label
    generated = str(summary.get("generated_at", ""))
    if len(generated) >= 10:
        return generated[:10]
    raise SystemExit("the summary carries no publication label")


def publication_time(summary: dict) -> int:
    """The time of the publication, in Unix seconds."""
    generated = str(summary.get("generated_at", ""))
    try:
        moment = datetime.datetime.fromisoformat(generated.replace("Z", "+00:00"))
    except ValueError:
        raise SystemExit("the summary carries no usable generation time")
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=datetime.timezone.utc)
    return int(moment.timestamp())


def compute_tables(summary: dict) -> dict[str, Any]:
    """The numbers the contract carries, computed from the archive.

    The publication is pinned to the windows it was computed from, so the
    same windows are read here. The result is compared with the published
    summary before it is written, so the contract cannot carry a number
    that the publication does not.
    """
    windows = list(summary.get("dataset", {}).get("window_names") or [])
    universe = load_universe(os.path.join(ROOT, "data", "pools.json"))
    fee_map = {pool["address"]: int(pool.get("fee_ppm", 0)) for pool in universe}
    swaps = list(
        metrics.load_raw(
            None,
            fee_map=fee_map,
            archive_directory=ARCHIVE,
            windows=windows or None,
        )
    )
    result = metrics.compute(swaps)
    rows = result.get("_rows") or []

    # The headline, from the computed metrics, and the check against the
    # published ones.
    m1 = result["M1"]
    published_m1 = summary["M1"]
    for key in ("swaps_above_floor", "swaps_below_floor"):
        if int(m1[key]) != int(published_m1[key]):
            raise SystemExit(f"the computed {key} differs from the published one")
    for view in ("gross", "excess_beyond_disclosed_fee"):
        for statistic in ("median", "p90", "p99"):
            computed = m1[view][statistic]
            published = published_m1[view][statistic]
            if abs(float(computed) - float(published)) > 1e-9:
                raise SystemExit(
                    f"the computed {view} {statistic} differs from the published one"
                )

    headline = [
        int(m1["swaps_above_floor"]),
        int(m1["swaps_below_floor"]),
        scaled(m1["gross"]["median"]),
        scaled(m1["gross"]["p90"]),
        scaled(m1["gross"]["p99"]),
        scaled(m1["excess_beyond_disclosed_fee"]["median"]),
        scaled(m1["excess_beyond_disclosed_fee"]["p90"]),
        scaled(m1["excess_beyond_disclosed_fee"]["p99"]),
        scaled(summary["M3"]["coverage"]["coverage_pct"]),
        scaled(summary["M5"]["coverage"]["classified_pct"]),
        int(summary["coverage"]["pools"]),
        scaled(float(summary["M1"]["min_notional_usd"])),
    ]

    # The overall table: the published size buckets, unchanged.
    overall: list[int] = []
    for name in BUCKETS:
        bucket = result["M2"]["buckets"][name]
        overall.extend(
            [
                int(bucket["n"]),
                scaled(bucket["median_gross_bps"]),
                scaled(bucket["median_excess_bps"]),
                scaled(bucket["p90_excess_bps"]),
                scaled(bucket["p99_excess_bps"]),
            ]
        )

    # The pool table, computed from the same rows the publication used.
    per_pool: dict[str, dict[str, Any]] = {}
    for row in rows:
        pool = row["pool_address"].lower()
        entry = per_pool.setdefault(
            pool,
            {"buckets": {name: {"gross": [], "excess": []} for name in BUCKETS}, "fees": []},
        )
        bucket = entry["buckets"].get(row["size_bucket"])
        if bucket is None:
            continue
        bucket["gross"].append(float(row["shortfall_bps"]))
        bucket["excess"].append(float(row["excess_bps"]))
        entry["fees"].append(int(row["fee_ppm"]))

    pools: list[str] = []
    fees: list[int] = []
    variable: list[int] = []
    entries: list[int] = []
    for pool in sorted(per_pool):
        entry = per_pool[pool]
        pools.append(pool)
        fees.append(int(metrics.percentile(entry["fees"], 0.50)))
        variable.append(1 if len(set(entry["fees"])) > 1 else 0)
        for name in BUCKETS:
            bucket = entry["buckets"][name]
            if not bucket["excess"]:
                entries.extend([0, 0, 0, 0, 0])
                continue
            entries.extend(
                [
                    len(bucket["excess"]),
                    scaled(metrics.percentile(bucket["gross"], 0.50)),
                    scaled(metrics.percentile(bucket["excess"], 0.50)),
                    scaled(metrics.percentile(bucket["excess"], 0.90)),
                    scaled(metrics.percentile(bucket["excess"], 0.99)),
                ]
            )

    return {
        "headline": headline,
        "overall": overall,
        "pools": pools,
        "fees": fees,
        "variable": variable,
        "entries": entries,
        "swaps": len(rows),
    }


def contract_calls(
    tables: dict[str, Any],
    date: str,
    digest: str,
    source: str,
    published_at: int,
    batch_size: int = 4,
):
    """The calls that publish the index, in order.

    The pool table is written in batches: every pool and every bucket of
    it is one storage slot, and writing all of them in one transaction
    costs more gas than a block allows.
    """
    calls = []
    calls.append(
        (
            "beginPublication(string,string,string,string,uint64)",
            ["string", "string", "string", "string", "uint64"],
            [date, digest, source, METHOD, published_at],
        )
    )
    calls.append(("publishHeadline(uint256,uint64[])", ["uint256", "uint64[]"], [1, tables["headline"]]))
    calls.append(("publishOverall(uint256,uint64[])", ["uint256", "uint64[]"], [1, tables["overall"]]))

    pools = tables["pools"]
    for start in range(0, len(pools), batch_size):
        stop = min(start + batch_size, len(pools))
        entries: list[int] = []
        for index in range(start, stop):
            entries.extend(tables["entries"][index * 25 : (index + 1) * 25])
        calls.append(
            (
                "publishPools(uint256,address[],uint32[],uint8[],uint64[])",
                ["uint256", "address[]", "uint32[]", "uint8[]", "uint64[]"],
                [
                    1,
                    pools[start:stop],
                    tables["fees"][start:stop],
                    tables["variable"][start:stop],
                    entries,
                ],
            )
        )
    return calls


def encode_call(signature: str, types: list[str], values: list[Any]) -> bytes:
    return abi.encode_call(signature, types, values)


def wait_for_receipt(client: JsonRpc, transaction_hash: str, timeout: int = 300) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        receipt = client.call("eth_getTransactionReceipt", [transaction_hash])
        if receipt:
            return receipt
        time.sleep(2)
    raise SystemExit(f"the transaction {transaction_hash} was not mined in time")


def fee_schedule(client: JsonRpc) -> tuple[int, int]:
    """The fees to use, from the chain itself."""
    block = client.call("eth_getBlockByNumber", ["latest", False])
    base_fee = int(block.get("baseFeePerGas", "0x0"), 16)
    try:
        priority = int(client.call("eth_maxPriorityFeePerGas", []), 16)
    except RpcError:
        priority = 0
    return priority, base_fee * 2 + priority


def send(
    client: JsonRpc,
    private_key: int,
    chain_id: int,
    address: str,
    data: bytes,
    gas: int,
    nonce: int,
    priority: int,
    max_fee: int,
    value: int = 0,
) -> str:
    raw = tx.sign_transaction(
        private_key,
        chain_id=chain_id,
        nonce=nonce,
        gas=gas,
        to=address,
        data=data,
        value=value,
        max_fee_per_gas=max_fee,
        max_priority_fee_per_gas=priority,
    )
    sent = client.call("eth_sendRawTransaction", ["0x" + raw.hex()])
    return sent


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--network",
        default="arbitrum-sepolia",
        help="the network to publish on: arbitrum-sepolia or robinhood-testnet",
    )
    parser.add_argument("--wallet", default=WALLET, help="the wallet that signs")
    parser.add_argument("--date", default=None, help="the publication date")
    parser.add_argument(
        "--batch-size",
        type=int,
        default=4,
        help="how many pools are written per transaction",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="build the calls and print them, without sending anything",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="read the published contract back and check it, without writing",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="deploy again on a network that already has a deployment",
    )
    args = parser.parse_args()

    networks = load_json(NETWORKS)
    if args.network not in networks:
        raise SystemExit(f"unknown network: {args.network}")
    network = networks[args.network]

    summary = load_json(SUMMARY)
    date = args.date or published_date(summary)
    snapshot_path = os.path.join(PUBLISHED, f"{date}.json")
    if not os.path.exists(snapshot_path):
        raise SystemExit(f"there is no published snapshot for {date}")
    digest = file_digest(snapshot_path)
    source = (
        "github.com/aihbusiness77-pixel/execution-index/snapshots/published/"
        f"{date}.json"
    )
    published_at = publication_time(summary)

    tables = compute_tables(summary)

    if args.verify_only:
        return verify(args.network, network, tables, date, digest, source)

    private_key, address = load_wallet(args.wallet)

    if args.dry_run:
        print(
            json.dumps(
                {
                    "network": args.network,
                    "chain_id": network["chain_id"],
                    "publisher": address,
                    "publication": date,
                    "snapshot": os.path.relpath(snapshot_path, ROOT),
                    "snapshot_sha256": digest,
                    "headline": tables["headline"],
                    "overall": tables["overall"],
                    "pools": len(tables["pools"]),
                    "swaps": tables["swaps"],
                    "calls": [
                        {
                            "signature": signature,
                            "calldata_bytes": len(encode_call(signature, types, values)),
                        }
                        for signature, types, values in contract_calls(
                            tables,
                            date,
                            digest,
                            source,
                            published_at,
                            batch_size=args.batch_size,
                        )
                    ],
                },
                indent=2,
            )
        )
        return 0

    # A second deployment on the same network would leave the first
    # contract on chain with the first publication and would put a
    # different address in the record, so it needs a deliberate flag.
    existing = load_json(DEPLOYMENTS) if os.path.exists(DEPLOYMENTS) else {}
    if args.network in existing and not args.force:
        raise SystemExit(
            f"{args.network} is already deployed at {existing[args.network]['address']}. "
            "Read it back with --verify-only. Deploying again needs --force, and it "
            "leaves the old contract in place."
        )

    client = JsonRpc(network["rpc"])
    chain_id = int(client.call("eth_chainId", []), 16)
    if chain_id != int(network["chain_id"]):
        raise SystemExit(
            f"the endpoint reports chain {chain_id}, expected {network['chain_id']}"
        )
    balance = int(client.call("eth_getBalance", [address, "latest"]), 16)
    if balance == 0:
        raise SystemExit(
            f"the wallet {address} has no balance on {network['name']}. "
            f"Use the faucet at {network['faucet']}."
        )

    artifact = load_json(ARTIFACT)
    bytecode = bytes.fromhex(artifact["bytecode"][2:])
    constructor = abi.encode(["address"], [address])
    deploy_data = bytecode + constructor

    nonce = int(client.call("eth_getTransactionCount", [address, "pending"]), 16)
    priority, max_fee = fee_schedule(client)

    estimate = client.call(
        "eth_estimateGas", [{"from": address, "data": "0x" + deploy_data.hex()}]
    )
    gas = int(estimate, 16) * 12 // 10 + 50_000
    deployment_transaction = send(
        client,
        private_key,
        chain_id,
        None,
        deploy_data,
        gas,
        nonce,
        priority,
        max_fee,
    )
    receipt = wait_for_receipt(client, deployment_transaction)
    if receipt.get("status") != "0x1":
        raise SystemExit("the deployment failed")
    contract_address = receipt["contractAddress"]
    nonce += 1

    calls = contract_calls(
        tables, date, digest, source, published_at, batch_size=args.batch_size
    )
    transactions = []
    for signature, types, values in calls:
        data = encode_call(signature, types, values)
        estimate = client.call(
            "eth_estimateGas",
            [{"from": address, "to": contract_address, "data": "0x" + data.hex()}],
        )
        gas = int(estimate, 16) * 12 // 10 + 20_000
        transaction = send(
            client,
            private_key,
            chain_id,
            contract_address,
            data,
            gas,
            nonce,
            priority,
            max_fee,
        )
        receipt = wait_for_receipt(client, transaction)
        if receipt.get("status") != "0x1":
            raise SystemExit(f"the call {signature} failed")
        transactions.append({"signature": signature, "hash": transaction})
        nonce += 1

    record = {
        "network": args.network,
        "chain_id": chain_id,
        "name": network["name"],
        "explorer": network["explorer"],
        "address": tx.checksum_address(contract_address),
        "publisher": address,
        "publication": date,
        "snapshot": os.path.relpath(snapshot_path, ROOT).replace("\\", "/"),
        "snapshot_sha256": digest,
        "publication_id": 1,
        "deployment_transaction": deployment_transaction,
        "transactions": transactions,
        "pools": len(tables["pools"]),
        "swaps": tables["swaps"],
    }

    saved = {}
    if os.path.exists(DEPLOYMENTS):
        saved = load_json(DEPLOYMENTS)
    saved[args.network] = record
    os.makedirs(os.path.dirname(DEPLOYMENTS), exist_ok=True)
    with open(DEPLOYMENTS, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(saved, handle, indent=2, sort_keys=True)
        handle.write("\n")

    print(json.dumps(record, indent=2))
    return verify(args.network, network, tables, date, digest, source)


def verify(
    network_name: str,
    network: dict,
    tables: dict[str, Any],
    date: str,
    digest: str,
    source: str,
) -> int:
    """Read the contract back and check that it carries the published numbers."""
    deployments = load_json(DEPLOYMENTS) if os.path.exists(DEPLOYMENTS) else {}
    record = deployments.get(network_name)
    if not record:
        raise SystemExit(f"there is no deployment record for {network_name}")
    address = record["address"]
    client = JsonRpc(network["rpc"])

    def call(
        signature: str,
        input_types: list[str],
        input_values: list[Any],
        output_types: list[str],
    ) -> Any:
        """A view call: encode the arguments, decode the return value."""
        data = encode_call(signature, input_types, input_values)
        result = client.eth_call(address, "0x" + data.hex())
        payload = bytes.fromhex(result[2:])
        if output_types == ["string"]:
            return [abi.decode_string(payload)]
        return abi.decode_static(output_types, payload)

    # The publication to check is the latest one the contract holds.
    latest = call("latest()", [], [], ["uint256"])[0]
    if latest < 1:
        raise SystemExit(f"the contract holds {latest} publications, expected at least one")
    publication = latest

    publisher = call("publisher()", [], [], ["address"])[0].lower()
    if publisher != record["publisher"].lower():
        raise SystemExit(
            f"the contract belongs to {publisher}, not to {record['publisher']}"
        )

    stored_name = call("publicationName(uint256)", ["uint256"], [publication], ["string"])[0]
    stored_digest = call("publicationDigest(uint256)", ["uint256"], [publication], ["string"])[0]
    stored_source = call("publicationSource(uint256)", ["uint256"], [publication], ["string"])[0]
    stored_method = call("publicationMethod(uint256)", ["uint256"], [publication], ["string"])[0]
    if stored_name != date:
        raise SystemExit(f"the contract carries the publication {stored_name}")
    if stored_digest != digest:
        raise SystemExit(f"the contract carries the digest {stored_digest}")
    if stored_source != source:
        raise SystemExit(f"the contract carries the source {stored_source}")
    if stored_method != METHOD:
        raise SystemExit(f"the contract carries the method {stored_method}")

    headline = call("headline(uint256)", ["uint256"], [publication], ["uint64"] * 12)
    if list(headline) != list(tables["headline"]):
        raise SystemExit(
            f"the headline on chain differs from the published one: {headline} "
            f"against {tables['headline']}"
        )

    # The market buckets, which are what the tool falls back to.
    overall_checked = 0
    for bucket in range(5):
        expected = tables["overall"][bucket * 5 : bucket * 5 + 5]
        values = call(
            "overallBucket(uint256,uint8)",
            ["uint256", "uint8"],
            [publication, bucket],
            ["uint64"] * 5,
        )
        if list(values) != list(expected):
            raise SystemExit(
                f"the market bucket {bucket} differs on chain: {values} "
                f"against {expected}"
            )
        overall_checked += 1

    checked = 0
    for index, pool in enumerate(tables["pools"]):
        known = call(
            "knownPool(uint256,address)", ["uint256", "address"], [publication, pool], ["bool"]
        )[0]
        if not known:
            raise SystemExit(f"the contract does not know the pool {pool}")
        fee = call(
            "feePpm(uint256,address)", ["uint256", "address"], [publication, pool], ["uint32"]
        )[0]
        if fee != tables["fees"][index]:
            raise SystemExit(
                f"the fee of {pool} is {fee} on chain, {tables['fees'][index]} published"
            )
        variable = call(
            "variableFee(uint256,address)",
            ["uint256", "address"],
            [publication, pool],
            ["bool"],
        )[0]
        if variable != bool(tables["variable"][index]):
            raise SystemExit(f"the fee flag of {pool} differs on chain")
        for bucket in range(5):
            expected = tables["entries"][(index * 5 + bucket) * 5 : (index * 5 + bucket) * 5 + 5]
            if not expected[0]:
                continue
            notional = {
                0: 50 * SCALE,
                1: 500 * SCALE,
                2: 5_000 * SCALE,
                3: 50_000 * SCALE,
                4: 500_000 * SCALE,
            }[bucket]
            values = call(
                "check(uint256,address,uint256)",
                ["uint256", "address", "uint256"],
                [publication, pool, notional],
                ["bool", "uint8", "uint64", "uint64", "uint64", "uint64", "uint64"],
            )
            if not values[0]:
                raise SystemExit(f"the contract does not know the pool {pool}")
            if values[1] != bucket:
                raise SystemExit(f"the bucket of {pool} is {values[1]}, expected {bucket}")
            if list(values[2:]) != list(expected):
                raise SystemExit(
                    f"the bucket {bucket} of {pool} differs on chain: {values[2:]} "
                    f"against {expected}"
                )
            checked += 1

    # The answer the tool gives: the pool's own numbers when the bucket
    # has observations, and the market's numbers otherwise.
    pool = tables["pools"][0]
    notional = 500 * SCALE
    estimate = call(
        "estimate(uint256,address,uint256)",
        ["uint256", "address", "uint256"],
        [publication, pool, notional],
        ["uint64", "uint64", "uint64", "bool"],
    )
    if estimate[3] and estimate[2] == 0:
        raise SystemExit("the estimate claims the pool has observations and reports none")
    market = tables["overall"][1 * 5 : 1 * 5 + 5]
    if not estimate[3] and (
        estimate[0] != market[2] or estimate[1] != market[1] or estimate[2] != market[0]
    ):
        raise SystemExit(
            f"the fallback of the estimate differs from the market bucket: {estimate}"
        )

    print(
        json.dumps(
            {
                "network": network_name,
                "address": address,
                "publication": date,
                "snapshot_sha256": digest,
                "publications": latest,
                "publication_checked": publication,
                "publisher_matches": True,
                "headline_matches": True,
                "market_buckets_checked": overall_checked,
                "pool_buckets_checked": checked,
                "estimate_checked": True,
                "result": "the contract carries the published numbers",
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
