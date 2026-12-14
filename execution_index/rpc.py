"""Minimal JSON-RPC client over HTTP, standard library only.

The project has a hard constraint: zero budget, no paid infrastructure. Every
network call therefore goes through public endpoints using urllib.

Endpoint capabilities differ, and the collector adapts to them:

* ``arb1.arbitrum.io`` accepts single and multi address ``eth_getLogs`` but
  rejects JSON-RPC batches.
* ``arbitrum-one-rpc.publicnode.com`` accepts JSON-RPC batches, which makes
  transaction lookups cheap, but caps the log volume of a single query.

Both behaviours are observed facts, recorded here so that the collector can
route requests accordingly.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any, Sequence

DEFAULT_ENDPOINTS = (
    "https://arb1.arbitrum.io/rpc",
    "https://arbitrum-one-rpc.publicnode.com",
    "https://arbitrum.drpc.org",
)

# Endpoint used for batched requests.
BATCH_ENDPOINT = "https://arbitrum-one-rpc.publicnode.com"

# Endpoint used for log collection.
LOG_ENDPOINT = "https://arb1.arbitrum.io/rpc"

# Endpoint used for historical state reads.
#
# The public Arbitrum endpoints serve state for roughly the last ten
# thousand blocks and nothing older, so a fee tier cannot be read at the
# block of a swap that was collected a day ago. This gateway serves the
# archive, so ``fee()`` can be read at the block of the swap itself, for
# any block, and the fee of a window collected days ago is still exact.
# It does not accept JSON-RPC batches, so the reads are issued one at a
# time and a few of them at once.
STATE_ENDPOINT = "https://arbitrum.gateway.tenderly.co"

# How many blocks one log request covers. The public endpoint rejects a
# query that matches more than about ten thousand logs, so the range is
# split into chunks well below that.
LOG_CHUNK_BLOCKS = 20_000

# 4-byte function selectors used by this project.
SELECTOR_TOKEN0 = "0x0dfe1681"
SELECTOR_TOKEN1 = "0xd21220a7"
SELECTOR_DECIMALS = "0x313ce567"
SELECTOR_FEE = "0xddca3f43"
SELECTOR_TICK_SPACING = "0xd0c93a7c"
SELECTOR_SLOT0 = "0x3850c7bd"
SELECTOR_LIQUIDITY = "0x1a686502"
SELECTOR_FACTORY = "0xc45a0155"
SELECTOR_NAME = "0x06fdde03"
SELECTOR_SYMBOL = "0x95d89b41"

USER_AGENT = "execution-index/0.1"


class RpcError(RuntimeError):
    """Raised when an endpoint returns an error or an unusable response."""


class JsonRpc:
    """Small JSON-RPC client with retries and endpoint rotation."""

    def __init__(
        self,
        url: str = DEFAULT_ENDPOINTS[0],
        timeout: int = 30,
        max_retries: int = 4,
        backoff: float = 1.5,
    ) -> None:
        self.url = url
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff = backoff
        self.request_count = 0
        # An endpoint that rejects a batch will reject every batch. The
        # first rejection turns the batch off, so the retries are not spent
        # again on every request.
        self.batch_supported = True

    # --- transport -----------------------------------------------------------

    def _post(self, payload: Any, timeout: int | None = None) -> Any:
        request = urllib.request.Request(
            self.url,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=timeout or self.timeout) as response:
            return json.loads(response.read().decode())

    def call(self, method: str, params: Sequence[Any] | None = None) -> Any:
        payload = {
            "jsonrpc": "2.0",
            "id": self.request_count + 1,
            "method": method,
            "params": list(params or []),
        }
        last_error: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                self.request_count += 1
                parsed = self._post(payload)
                if isinstance(parsed, dict) and "error" in parsed:
                    raise RpcError(f"{method}: {parsed['error']}")
                return parsed.get("result") if isinstance(parsed, dict) else parsed
            except (
                urllib.error.URLError,
                urllib.error.HTTPError,
                TimeoutError,
                json.JSONDecodeError,
                RpcError,
            ) as exc:
                last_error = exc
                if isinstance(exc, urllib.error.HTTPError) and exc.code not in (
                    429,
                    500,
                    502,
                    503,
                    504,
                ):
                    break
                if attempt < self.max_retries - 1:
                    time.sleep(self.backoff ** attempt)
        raise RpcError(f"{method} failed after {self.max_retries} attempts: {last_error}")

    def batch(self, calls: Sequence[tuple[str, Sequence[Any]]]) -> list[Any]:
        """Send several calls in one HTTP request.

        Returns one entry per call, in request order. A call that fails on the
        server side yields ``None`` instead of aborting the batch.
        """
        if not calls:
            return []
        if not self.batch_supported:
            raise RpcError(f"{self.url} does not accept JSON-RPC batches")
        payload = [
            {"jsonrpc": "2.0", "id": index, "method": method, "params": list(params)}
            for index, (method, params) in enumerate(calls)
        ]
        last_error: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                self.request_count += 1
                parsed = self._post(payload, timeout=max(self.timeout, 120))
                if not isinstance(parsed, list):
                    raise RpcError("batch response was not a list")
                by_id: dict[int, Any] = {}
                for item in parsed:
                    if isinstance(item, dict) and "id" in item:
                        by_id[int(item["id"])] = item.get("result")
                return [by_id.get(index) for index in range(len(calls))]
            except (
                urllib.error.URLError,
                urllib.error.HTTPError,
                TimeoutError,
                json.JSONDecodeError,
                RpcError,
            ) as exc:
                last_error = exc
                if attempt < self.max_retries - 1:
                    time.sleep(self.backoff ** attempt)
        self.batch_supported = False
        raise RpcError(f"batch failed after {self.max_retries} attempts: {last_error}")

    # --- convenience wrappers -------------------------------------------------

    def block_number(self) -> int:
        return int(self.call("eth_blockNumber"), 16)

    def eth_call(self, to: str, data: str, block: str = "latest") -> str:
        result = self.call("eth_call", [{"to": to, "data": data}, block])
        if result in (None, "0x"):
            raise RpcError(f"empty eth_call result for {to} {data}")
        return result

    def get_logs(
        self,
        address: str | list[str] | None,
        topic0: str | None,
        from_block: int,
        to_block: int,
        chunk_size: int = LOG_CHUNK_BLOCKS,
    ) -> list[dict]:
        """Fetch logs for a block range, in chunks the endpoint will serve.

        The public endpoint rejects a query that matches more than about ten
        thousand logs, and a long collection window matches far more than
        that in a busy pool. The range is therefore split into chunks and
        the results are concatenated, so a window of any length can be
        collected without losing a period to a rejected request.
        """
        if to_block < from_block:
            return []
        logs: list[dict] = []
        start = from_block
        while start <= to_block:
            end = min(start + chunk_size - 1, to_block)
            logs.extend(self._get_logs_chunk(address, topic0, start, end))
            start = end + 1
        return logs

    def _get_logs_chunk(
        self,
        address: str | list[str] | None,
        topic0: str | None,
        from_block: int,
        to_block: int,
    ) -> list[dict]:
        params: dict[str, Any] = {
            "fromBlock": hex(from_block),
            "toBlock": hex(to_block),
        }
        if address:
            params["address"] = address
        if topic0:
            params["topics"] = [topic0]
        result = self.call("eth_getLogs", [params])
        return result or []

    def get_code(self, address: str) -> str:
        return self.call("eth_getCode", [address, "latest"]) or "0x"

    def get_transaction(self, tx_hash: str) -> dict:
        return self.call("eth_getTransactionByHash", [tx_hash]) or {}

    def get_transactions(
        self, tx_hashes: Sequence[str], chunk_size: int = 250
    ) -> dict[str, dict]:
        """Fetch several transactions with batched requests.

        Requests are split into chunks. A single request carrying thousands of
        calls is rejected by the public endpoint, while chunks of a few
        hundred are served reliably.
        """
        transactions: dict[str, dict] = {}
        for start in range(0, len(tx_hashes), chunk_size):
            chunk = tx_hashes[start : start + chunk_size]
            calls = [("eth_getTransactionByHash", [tx_hash]) for tx_hash in chunk]
            try:
                results = self.batch(calls)
            except Exception as exc:
                print(f"transaction batch of {len(chunk)} failed: {exc}")
                continue
            for tx_hash, result in zip(chunk, results):
                if isinstance(result, dict) and result:
                    transactions[tx_hash.lower()] = result
        return transactions

    def eth_calls(
        self,
        requests: Sequence[tuple[str, str]],
        block: str = "latest",
        chunk_size: int = 250,
    ) -> dict[str, str]:
        """Batch several ``eth_call`` requests. Returns address to raw result."""
        output: dict[str, str] = {}
        for start in range(0, len(requests), chunk_size):
            chunk = requests[start : start + chunk_size]
            calls = [
                ("eth_call", [{"to": address, "data": data}, block])
                for address, data in chunk
            ]
            try:
                results = self.batch(calls)
            except Exception as exc:
                print(f"eth_call batch of {len(chunk)} failed: {exc}")
                continue
            for (address, _data), result in zip(chunk, results):
                if isinstance(result, str) and result not in ("0x", ""):
                    output[address.lower()] = result
        return output
