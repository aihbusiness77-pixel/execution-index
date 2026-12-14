# Findings

Evidence log. Every entry records what was measured, how, and what it changed. This file is the scientific record of the project and is referenced by the paper.

## F01: Prototype of the core method, December 13, 2026

### Setup

- Data source: Arbitrum One public RPC, `eth_getLogs` for Uniswap V3 Swap events.
- Pools: three of the deepest Uniswap V3 pools on Arbitrum, selected from the GeckoTerminal pool list by 24 hour volume.
  - USDC/WETH 0.05%: `0xc6962004f452be9203591991d15f6b388e09e8d0`
  - ARB/WETH 0.05%: `0xc6f780497a95e246eb9449f5e4770916dcd6396a`
  - USDC/WBTC 0.05%: `0x0e4831319a50228b9e450861297ab92dee15b44f`
- Window: 120,000 blocks, approximately 8.3 hours of Arbitrum time.
- Method: reference price reconstructed from the previous Swap event in the same pool; realized effective price from the Swap event amounts; shortfall in basis points, signed so positive means a worse outcome for the trader; fee excluded because the Swap event already reports amounts net of the pool fee.

### Results

| Pool | Swaps | Median | p10 | p90 | p99 | Mean | Max | Ordering effect max |
|---|---|---|---|---|---|---|---|---|
| USDC/WETH 0.05% | 4,020 | 0.05 bps | -4.95 | -4.95 | -4.94 | -4.95 | -3.04 | 0.13 bps |
| ARB/WETH 0.05% | 1,952 | 0.05 bps | -4.95 | -4.94 | -4.93 | -4.95 | -4.90 | 0.09 bps |
| USDC/WBTC 0.05% | 2,154 | 0.05 bps | -4.95 | -4.95 | -4.93 | -4.95 | -4.87 | 0.10 bps |

Interpretation note: the net of fee column above is the prototype's arithmetic, which subtracted the 5 bps pool fee a second time. The correct figures are the gross column of the first run: median 0.05 bps, p90 0.05 bps, p99 0.06 to 0.07 bps, maximum 1.96 bps on USDC/WETH and 0.10 to 0.13 bps on the other two pools. Decision D12 records the correction. The table above is retained unchanged as the raw prototype output, with the correction noted, rather than edited.

### Sanity checks that passed

1. Reconstructed reference price for USDC/WETH was 1472.09 USDC per WETH, against an independent public quote near 1477 for the same window.
2. Reconstructed reference price for USDC/WBTC was 47,701 USDC per WBTC, consistent with the prevailing BTC price.
3. Ordering effect was exactly zero for every swap that was the first swap of its pool in its block: 0 violations across all three pools.
4. Total measured swaps 8,126, with 8,126 shortfall records and no decode failures after the signed integer fix.

### What this changed

The initial thesis was that users on Arbitrum are losing meaningful value to MEV and need a protection tool. The data does not support that on deep pools: median execution shortfall is 0.05 bps, and the maximum observed is 1.96 bps. Claiming widespread loss would have failed a judge who asked for evidence.

The thesis was therefore rewritten in `DECISIONS.md` D09 and `README.md` section 2: execution quality is close to optimal on deep pools, the interesting question is where it is not, and the first public measurement of that distribution does not exist.

### Bugs found and fixed during the prototype

| Bug | Symptom | Fix |
|---|---|---|
| Unsigned parsing of int256 amounts | Amounts read as values near 2^256, producing nonsense shortfalls | Decode as two's complement signed integers |
| Double subtraction of the pool fee | Median shortfall reported as negative 4.95 bps | Swap event amounts are already net of fee; do not subtract again |
| Wrong denominator in the ratio | Ratio computed against the product of both reference denominators | Denominator is input amount times reference numerator |

## F02: Capability probe of the public endpoint, December 13, 2026

| Test | Result |
|---|---|
| `eth_getLogs` over 200 blocks, Swap topic, no address filter | 19 events |
| `eth_getLogs` over 2,000 blocks | 226 events |
| `eth_getLogs` over 20,000 block chunks, 120,000 block total | 4,021 events on one pool, no range error |
| `eth_getBalance` at block 100,000,000 | Error: historical state is not available |
| `debug_traceTransaction` on a recent transaction | Error: method does not exist or is not available |
| `eth_call` for `token0`, `token1`, `decimals` at latest | Works |
| Robinhood Chain testnet `eth_chainId` | 0xb626 (46630) |
| Robinhood Chain testnet `eth_blockNumber` | 0x9d1fb10, chain live |

Consequence: the metric must be built forward in time from public logs only. Recorded in D08 and `DATA.md` section 2.

## F03: Name and collision check, December 13, 2026

Recorded in D05. Outcome: `execution-index` is free on npm, PyPI, crates.io, GitHub (as an exact name), and ENS. No crypto or Web3 product uses the phrase as a brand. Semantic collision with the Ethereum execution layer term exists and is handled by the mandatory qualifier in D04.

## F04: Official prize structure, verified December 13, 2026

Buildathon, $100K, all USDG: General Category 1st/2nd/3rd at $30K/$15K/$10K; Promising Products 1st/2nd/3rd at $7K/$5K/$3K; Grants case by case, $30K. Founder House, $235K, in person in São Paulo: Champions $40K/$30K/$20K, Robinhood Chain Founder-in-Residence $30K, Robinhood Chain Innovation Award $25K, Promising Products $10K/$6K/$4K, Grants $70K. Total $335K.

Also verified: solo participation allowed, existing projects allowed, milestone based payouts, top three Buildathon teams earn a place at Founder House, and the Buildathon is fully online with workshops over Google Meet plus the Arbitrum Discord channel.

Consequence: D06 excludes the in person phase from scope.

## F05: Name and venue availability for Robinhood Chain

Testnet chain ID 46630, mainnet chain ID 4663 per third party documentation, official developer docs at `https://docs.robinhood.com/chain/`, faucet and RPC both live. Deployment target confirmed, cost zero.

## F07: First full collection with the final pipeline, December 14, 2026

### Setup

- 47 pool universe frozen in `data/pools.json` (40 head, 7 tail), selected by the rule in the file's own `criteria` block, including the candidate counts and the counts that were kept.
- Collection window: blocks 533061511 to 533081511, then extended to 533083420 by the pipeline run.
- Fee schedules built per pool from on-chain `fee()` reads at several points inside the window.
- Transaction calldata fetched for every distinct transaction and stored in the raw records.

### What this changed

| Finding | Consequence |
|---|---|
| Five pools changed their fee inside a single collection window | A static fee table would have misstated them. The per-block fee schedule is now mandatory, and the residual uncertainty is bounded and published in the fee sensitivity table. The median excess moves by at most 0.099 basis points under the extremes. |
| The dominant private executors carry most of the flow and publish no interface | The trader's own output bound is recoverable for 1.144 percent of swaps. This became the paper's central finding. |
| A successful Uniswap V3 trade can never violate its own bound, because the transaction reverts | The original M3, a count of limit hits, would always have been zero. M3 was redefined to measure the downside the order accepted and how much of that allowance was used. Recorded in D10 and in the change log of `METHODOLOGY.md`. |
| Five deadlines were classified as slippage bounds by the first version of the empirical profile search | A deadline is smaller than any token amount, so it satisfies the consistency test in every sample. A magnitude band was added to the search, and the positions are now discovered on one half of the window and validated on the disjoint other half. |
| The Universal Router decoder read `amountIn` as the minimum output | `ExactInputParams` carries the minimum at word three, after the path offset, the recipient and the input amount. Found by the test suite. Fixed, and the multi hop case is now refused rather than guessed. |
| The unlabelled venue share was computed over addresses rather than over swaps | It reported 1.535 percent where the correct figure is 10.924 percent. Fixed; the number of distinct unlabelled destinations is now reported separately. |
| The pool universe's `criteria` block named the candidate counts but not the counts that were kept | The file claimed 50 head pools and held 40. Both counts are now recorded in the file and in the script that writes it. |

### The superseded snapshot

A snapshot dated 2026-12-13 was produced by the earlier pipeline, before the per-block fee schedules, the venue registry and the M3 rewrite existed. Its p90 gross shortfall of 31.149 basis points against the current 6.049 is a change of method, not a change of market, and publishing the two side by side would invite the wrong reading. It was removed rather than presented. The first published snapshot is therefore the one produced by the final pipeline.

## F08: Pre-registration

The method, the reporting thresholds of 1, 5, 10, 50 and 100 basis points, the 100 US dollar notional floor, the fee treatment and the analysis procedures were committed before the first window was published.

| Item | Value |
|---|---|
| Pre-registration commit | `3f2c4ece89d6715291d175bf33bad16ede0cb2fc` |
| Tag | `pre-registration` |
| First published snapshot commit | `74638cd` |
| Method document | `METHODOLOGY.md` |

The commit that carries this hash is the commit that adds the hash, so the tag is the authoritative reference. A reader can verify the ordering with `git log --oneline` and `git show pre-registration`.

## F09: The second implementation of M1, December 14, 2026

### Setup

- A second implementation of M1 was written in `validation/independent_m1.py`, sharing no code with the production package.
- It derives the Swap event topic with its own Keccak-256 implementation, decodes the events with its own decoder, computes the prices with exact rational arithmetic through `fractions.Fraction`, and re-reads the events and the pool metadata from the chain.
- The comparison is strict: the independent implementation does not round its own results, so every published number is checked to be the correctly rounded form of the exact value.

### Results

| Check | Result |
|---|---|
| Swap events re-read from the chain | 4,835 events checked, 0 field mismatches, 0 missing from the archive |
| Pool metadata re-read from the chain | 39 pools checked, 0 mismatches |
| Published statistics against the independent statistics | 0 differences |
| Published rows against the independent rows | 4,796 rows compared, 0 differences |
| Worst row difference | 0.000049992 basis points, which is the rounding tolerance itself |

### The defect it found

The production implementation of the shortfall used a floor division, which truncated every value towards negative infinity before the sign was applied. The bias was at most 0.001 basis points and it was in the direction that makes execution look better than it is.

The effect on the published numbers:

| Figure | Before | After |
|---|---|---|
| Median gross shortfall | 5.296 | 5.2965 |
| p90 gross shortfall | 6.049 | 6.0497 |
| Share of swaps worse than 1 basis point | 98.556% | 98.586% |
| Median excess shortfall | 0.381 | 0.3813 |

One swap of 3,323 sat within a thousandth of a basis point of the one basis point threshold and was counted on the wrong side of it. Every other figure moved only in the fourth decimal place.

### What this changed

The arithmetic was corrected, the published numbers were recomputed from the same archive, the README, the paper, the snapshot and the Check page were updated to match, and the change was recorded in `METHODOLOGY.md` section 7 and in `DECISIONS.md` D17. No metric definition, threshold, filter or fee treatment changed, and the pre-registration tag is untouched.

The cross check now runs on every push: `tests/test_validation.py` executes the second implementation against the committed archive and fails if it disagrees with the published summary.

The limitation is stated everywhere the cross check appears: a second implementation by the same author catches coding errors, stale artifacts and decoding errors, but it cannot catch a misconception held twice. The request for an external reimplementation stays open.

Two bugs were found in the second implementation itself while it was being written, both of them in its hand written Keccak-256: the round constants were incomplete in the first version, and one constant was mistyped in the second. The module now checks itself against the known digest of the empty string before it runs, which is the check that would have caught both.

## F10: The paper's figures, December 14, 2026

### Setup

- Three figures were written for the paper and the README: the tail of the excess shortfall, the size curve, and the tail of the ordering effect.
- They are generated by `scripts/figures.py`, which reads the published row table and the published summary and writes plain SVG with no dependencies and no timestamps.
- The script refuses to draw anything if the row table and the summary disagree: the counts must add up, and the median, the p90 and the p99 of the row table must be the published values.
- The share axis is logarithmic. The pre-registered thresholds are two orders of magnitude apart, so a linear share axis would show one of them and hide the rest.

### Results

| Check | Result |
|---|---|
| Figures on disk against the generated figures | 3 of 3 byte identical |
| Published numbers printed on the figures | 3 of 3 match the summary |
| Figures carrying their window | 3 of 3 |
| Figures referenced by the paper | 3 of 3 |
| A summary that disagrees with the row table | The script refuses to draw |

### What this changed

The paper now has figures rather than only tables, and each figure states the window it describes. The check that the row table and the summary agree runs inside the figure script, so a stale or drifted summary cannot produce a chart that quietly contradicts the published numbers.

## F11: The collection architecture, December 15, 2026

### Setup

- The continuous collection was about to start, and the architecture as it stood would have published a series of disconnected snapshots rather than an index.
- Three defects were found by reading the workflows against the code rather than by running them.
- The evidence for each: the workflow steps, the code they call, and a live collection run of 3,000 blocks.

### The three defects

| Defect | What would have happened | Fix |
|---|---|---|
| The archive was written and the raw window deleted, and the metrics were computed over the live directory only | Every cycle would have published the metrics of its own window. The series would have been a sequence of single windows, and the daily snapshot would have covered ten minutes of the chain. | The dataset is now the live directory plus the archive, and the metrics are computed over both. The archive is the database. |
| The bound fields were written into the raw record by a separate rewrite step | The archive could not be written without the rewrite, and the rewrite would have changed the bytes of the evidence every time the decoder improved. | The bound is decoded when the dataset is read. The raw record is never rewritten, and an improvement to the decoder shows up as a diff of the derived rows on the same block range. |
| A single log request covered the whole window | The public endpoint rejects a query that matches more than about ten thousand logs, so a long window would have failed for every pool, and a cycle that was missed would have left a permanent hole in the series. | The requests are chunked into blocks of twenty thousand, and the pools are read a few at a time. |

### The evidence

| Check | Result |
|---|---|
| The chunked log request against an unchunked one, over 100,000 blocks | 6,599 logs both ways, identical |
| A live collection of 3,000 blocks | 731 records, 47 pools, every transaction decoded, about one minute |
| The archive step and the dataset coverage | One window, 3,001 blocks covered, no gap reported |
| The published numbers before and after the change | Identical, byte for byte, on the published window |

### What this changed

The snapshot now publishes a dataset coverage section: the number of windows, the first and the last block of the series, the blocks covered, and the blocks missed. A gap is a hole in the measurement and it is reported rather than skipped.

The collector state is committed with the archive. The collection runner is a fresh checkout every time, so without that state every window would have started from the head of the chain and left a gap behind it.

The change is recorded in `METHODOLOGY.md` section 7 and in `DECISIONS.md` D19 and D20. No metric definition, threshold, filter or fee treatment changed, and the published numbers for the published window are identical before and after.

## F12: Pending

| Item | Expected date |
|---|---|
| Official answers on multi category entry and prize eligibility | December 20, 2026 |
| First seven day continuous collection window | January 10, 2027 |
| First weekly snapshot | January 15, 2027 |
| Validation results against external labels | January 20, 2027 |
| Independent reimplementation of M1 by a second person | Open, the highest value contribution the project asks for |

