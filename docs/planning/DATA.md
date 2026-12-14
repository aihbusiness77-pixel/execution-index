# Data

## 1. Sources

| Source | Endpoint | Use | Cost | Status |
|---|---|---|---|---|
| Arbitrum One public RPC | `https://arb1.arbitrum.io/rpc` | `eth_getLogs` for Uniswap V3 Swap events, `eth_call` for pool metadata, `eth_blockNumber` | Free | Verified working |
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
| Historical state (`eth_call` / `eth_getBalance` at old blocks) | Fails: "historical state is not available" | No historical quote reconstruction, no backfill of pool state |
| `debug_traceTransaction` | Not available: "method does not exist/is not available" | No counterfactual replay, no exact sandwich attribution |
| `eth_call` at recent blocks | Works | Token metadata, decimals, `slot0` for validation |

Design consequence: the collector works forward in time from a known start, in a rolling window that never needs old state. This turns an archive dependency into an argument for continuous collection.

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
| Trigger | GitHub Actions cron, every 10 minutes, UTC |
| Window | Last 20,000 blocks, overlapping the previous run by 2,000 blocks to tolerate gaps |
| De-duplication | Key on (pool address, transaction hash, log index) |
| Output | Append only NDJSON, one file per run, committed to `data/raw/` |
| On failure | The run writes a marker file with the error; gaps are visible in the snapshot |
| Endpoint rotation | A list of public Arbitrum endpoints, rotated on rate limit errors |
| Storage growth estimate | Approximately 8,000 swaps per 8 hours across 60 pools, projected under 40 MB per month of raw NDJSON, compressed in the repository |

No state, no database, no cache service. The repository is the database.

## 5. Record schema

Raw swap record, NDJSON, one object per line:

```
{
  "block_number": 533049055,
  "block_timestamp": 1765651200,
  "tx_hash": "0x...",
  "log_index": 3,
  "pool_address": "0xc696...",
  "token0": "0x82af...",
  "token1": "0xaf88...",
  "dec0": 18,
  "dec1": 6,
  "amount0_raw": "115792089237316195423570985008687907853269984665640564039457564790876057765062",
  "amount1_raw": "28395497",
  "sqrt_price_x96": "12345678901234567890",
  "liquidity": "123456789",
  "tick": -12345,
  "venue_class": "uniswap_v3_pool",
  "tx_to": "0xc696...",
  "amount_out_min_raw": null,
  "collected_at": "2026-12-14T03:10:00Z"
}
```

Derived record, one per swap, produced by `scripts/metrics.py`:

```
{
  "block_number": 533049055,
  "tx_hash": "0x...",
  "pool_address": "0xc696...",
  "venue_class": "uniswap_v3_pool",
  "direction": "token0_in",
  "notional_usd": 812.74,
  "reference_price": 1472.09,
  "realized_price": 1472.83,
  "shortfall_bps": 0.05,
  "ordering_bps": 0.0,
  "impact_bps": 0.05,
  "size_bucket": "100_1k",
  "limit_hit": false
}
```

Amount fields are stored as decimal strings, never as JSON numbers, because int256 values exceed double precision.

## 6. Provenance and licensing

- Raw data is on-chain public data. The repository stores derived datasets and the exact instructions to reproduce the raw set.
- To keep the repository light, raw logs are stored for a rolling window and the archive is referenced by block range and pool list, so any third party can rebuild it.
- Every derived file carries a header with the block range, the collector version and the commit hash of the code that produced it.
- Public market data from GeckoTerminal is used only for validation and for USD notional, and is attributed in the README.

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
| Does the public endpoint allow larger than 20,000 block log ranges? | Determines how much history we can backfill for the paper's first figures | December 18, 2026 |
| Is there a second public endpoint with archive access we can use for validation only? | Would let us cross check M1 against historical state | December 18, 2026 |
| Which router selectors map to which venue, and which ones carry `amountOutMin` in a decodable position? | Required for M3 coverage | December 21, 2026 |
