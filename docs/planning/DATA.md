# Data

## 1. Sources

| Source | Endpoint | Use | Cost | Status |
|---|---|---|---|---|
| Arbitrum One public RPC | `https://arb1.arbitrum.io/rpc` | `eth_getLogs` for Uniswap V3 Swap events, `eth_call` for pool metadata, `eth_blockNumber` | Free | Verified working |
| Arbitrum One public RPC, second endpoint | `https://arbitrum-one-rpc.publicnode.com` | JSON-RPC batches for the chain reads the first endpoint refuses | Free | Verified working |
| Arbitrum archive state gateway | `https://arbitrum.gateway.tenderly.co` | `eth_call` at old blocks, for the fee of a swap at its own block | Free, single reads only, batches fail | Verified working, 6,729 swaps read with archive state |
| GeckoTerminal public API | `https://api.geckoterminal.com/api/v2/networks/arbitrum/...` | Pool universe by volume, independent trade data, `is_anomalous` labels for validation | Free, rate limited | Verified working |
| Robinhood Chain testnet RPC | `https://rpc.testnet.chain.robinhood.com` | Deployment target, chain ID 46630 | Free | Verified working |
| Robinhood Chain faucet | `https://faucet.testnet.chain.robinhood.com/` | Test ETH for deployment | Free | Verified working |
| Robinhood Chain docs | `https://docs.robinhood.com/chain/` | Chain reference | Free | Verified working |
| Flashbots research repository | `https://github.com/flashbots/mev-research` | FRP definitions, reference method | Free | Local copy available |

Not used, by decision: paid RPC providers, paid indexers, Dune compute credits, CoinGecko paid tiers, any authentication-gated data source.

## 2. Capability constraints discovered during the spike

| Capability | Arbitrum public RPC result | Consequence |
|---|---|---|
| `eth_getLogs` | Works for recent ranges, confirmed up to 20,000 block chunks and 120,000 block totals | Swap collection is possible |
| Historical state (`eth_call` / `eth_getBalance` at old blocks) | Fails on the first endpoint: "historical state is not available" | No historical quote reconstruction from that endpoint |
| Historical state, second endpoint | The Tenderly archive gateway serves `eth_call` at old blocks, one read at a time | The fee of every swap can be read at its own block, which is what the archive state endpoint was needed for |
| `debug_traceTransaction` | Not available: "method does not exist/is not available" | No counterfactual replay, no exact sandwich attribution |
| `eth_call` at recent blocks | Works | Token metadata, decimals, `slot0` for validation |

Design consequence: the collector works forward in time from a known start,
in a rolling window that never needs old state. This turns an archive
dependency into an argument for continuous collection. The archive gateway
relaxes that constraint for the fee reads only, which is enough to remove
the nearest-block approximation from the published series.

## 3. Pool universe

Selection criteria, applied once and frozen:

1. Uniswap V3 style pools on Arbitrum One (Swap event signature `0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67`).
2. Ranked by 24 hour USD volume from the GeckoTerminal pool list.
3. Top 50 by volume, plus a deliberate tail sample: the 10 lowest volume pools above a minimum liquidity floor, to observe the regime where execution quality degrades.
4. Fee tier, token pair and pool address recorded in `data/pools.json`.

Inclusion criteria are part of the pre-registration. The universe is not re-selected after results are seen.

## 4. Collector design

| Aspect | Design |
|---|---|
| Trigger | GitHub Actions, every 10 minutes, UTC, with a self-dispatch chain as the reliable path and the cron as the backstop |
| Window | From the last collected block minus 200 blocks, overlapping the previous run to tolerate gaps, to the chain head, capped by `--blocks` so a catch-up window cannot overrun the runner. The cap is 50,000 blocks, which is well above the roughly 8,000 blocks that the chain advances in ten minutes, so a missed cycle is covered by the next one instead of becoming a hole |
| Windowing | A window with any pool unread is not written and not published, and the state does not advance |
| Re-collection | An explicit `--from-block` and `--to-block` collects a range again without moving the state |
| De-duplication | Key on (pool address, transaction hash, log index); where two windows cover the same swap, the later collection wins |
| Output | LZMA compressed NDJSON, one file per run, committed to `data/archive/`, with a derived index that is rebuildable from the archive |
| Fee reads | `fee()` at the swap's own block, from the archive state endpoint, single reads only |
| On failure | The run writes a marker file with the error; gaps are visible in the snapshot |
| Endpoint rotation | A list of public Arbitrum endpoints, rotated on rate limit errors |
| Storage growth estimate | Measured at about 17.9 MB a day compressed, about 128 bytes a record, dominated by the stored transaction calldata, which is about 35 percent of it |

No state, no database, no cache service. The repository is the database.

## 5. Record schema

Raw swap record, NDJSON, one object per line:

```
{
  "block_number": 533049055,
  "tx_hash": "0x...",
  "log_index": 3,
  "pool_address": "0xc696...",
  "pool_name": "USDC / WETH 0.05%",
  "pool_protocol": "uniswap_v3",
  "token0": "0x82af...",
  "token1": "0xaf88...",
  "decimals0": 18,
  "decimals1": 6,
  "amount0": "-115792089237316195423570985008687907853269984665640564039457564790876057765062",
  "amount1": "28395497",
  "sqrt_price_x96": "12345678901234567890",
  "liquidity": "123456789",
  "tick": -12345,
  "fee_ppm": 500,
  "fee_source": "on_chain",
  "variable_fee": false,
  "venue_class": "unlabeled_router",
  "venue_address": "0x...",
  "tx_to": "0x...",
  "tx_selector": "0x90d37470",
  "tx_input": "0x...",
  "amount_out_min_raw": null,
  "amount_out_exact_raw": null,
  "min_output_source": null,
  "order_type": null,
  "limit_validated": null,
  "price_token_in_usd": 1.0001765974,
  "price_fetched_at": null
}
```

The window metadata is written next to the window, in a file of the same
name with a `.json` suffix, and it carries the block range that was asked
for, the head of the chain at the moment the window was planned and the
timestamp of that head, the number of records and the endpoint that was
used. The head is what lets the archive measure the rate of the chain
instead of assuming it.

Amount fields are stored as decimal strings, never as JSON numbers,
because int256 values exceed double precision. The windows that were
collected before December 15, 2026 hold the amounts as numbers, and the
reader accepts both forms.

Derived record, one per swap, produced by `execution_index/metrics.py`:

```
{
  "block_number": 533049055,
  "tx_hash": "0x...",
  "pool_address": "0xc696...",
  "venue_class": "unlabeled_router",
  "direction": "token0_in",
  "notional_usd": 812.74,
  "shortfall_bps": 0.05,
  "ordering_bps": 0.0,
  "excess_impact_bps": 0.05,
  "size_bucket": "100_1k",
  "limit_out_raw": null,
  "limit_hit": null
}
```

## 6. Provenance and licensing

- Raw data is on-chain public data. The repository stores the derived
  datasets and the exact instructions to reproduce the raw set.
- The archive keeps every window, compressed, because the series is the
  evidence: a window is superseded by a later collection of the same
  blocks rather than rewritten, and the reader reports which collection
  each record came from.
- Every derived file carries a header with the block range, the collector
  version and the commit hash of the code that produced it.
- Public market data from GeckoTerminal is used only for validation and
  for USD notional, and is attributed in the README.

The archive growth is bounded by a rule that was fixed before the
measurement, not after it. At the measured rate of about 17.9 MB a day
compressed, the eleven weeks of the buildathon are about 1.4 GB, and the
transaction calldata is about 35 percent of it. The rule is in
`DECISIONS.md` D27: when the archive passes 500 MB, the transaction
calldata is dropped from the windows collected after that date, because the
decoded trader's bound is stored with every record and the calldata can be
fetched from the chain by transaction hash. The measurement behind the rule
is `scripts/check_calldata_pruning.py`, and it runs in CI. The archive's
size, the rate it grows at, the day it passes the threshold and the size it
is projected to reach on the submission deadline are published in the
dataset coverage section of every snapshot.

The published row table is not committed. It is one row per swap, about
350 bytes a row before compression and about 75 after, and the series grows
by about a hundred thousand rows a day, so committing it would add
roughly sixty megabytes to every publication and the history keeps every
version. It is attached to a release, one release per publication, and the
published snapshot carries its SHA-256 and its size. The rule is in
`DECISIONS.md` D28, and `scripts/publish.py` performs a publication end to
end.

## 7. Validation data sources

| Purpose | Source | Note |
|---|---|---|
| Reference price cross-check | GeckoTerminal pool price at the same timestamp | Already used in the spike |
| Outlier labels | GeckoTerminal `is_anomalous` on the same trades | Independent of our detector |
| Pool metadata | `eth_call` for `token0`, `token1`, `fee`, `tickSpacing` | On chain, authoritative |
| Known events | Public post mortems of Arbitrum sandwich incidents | Qualitative cross reference, cited in the paper |

## 8. Open data questions

| Question | Why it matters | Deadline |
|---|---|---|
| Does the public endpoint allow larger than 20,000 block log ranges? | Determines how much history we can backfill for the paper's first figures | Answered: the endpoint accepts 20,000 block chunks and rejects the matches above about ten thousand logs, so the requests are chunked |
| Is there a second public endpoint with archive access we can use for validation only? | Would let us cross check M1 against historical state | Answered: the Tenderly archive gateway serves old state, one read at a time. It is used for the fee reads. |
| Which router selectors map to which venue, and which ones carry `amountOutMin` in a decodable position? | Required for M3 coverage | Answered: the profiles are derived from a fixed prefix of the series and validated on the sample that follows it, the coverage is published with the discarded profiles, and the held-out check discards any profile that does not reach the same conclusion |
