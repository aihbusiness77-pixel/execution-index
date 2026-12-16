# Methodology

This document is the pre-registration. It defines the metrics and the thresholds before the final numbers exist. The commit hash of the pre-registration is recorded in `FINDINGS.md`. Any change to this document after that commit must be recorded in the change log at the bottom, with the reason.

## 1. Definitions

For a Uniswap V3 style swap executed on Arbitrum:

| Term | Definition |
|---|---|
| Realized effective price | The effective price actually obtained by the swap, computed from the Swap event amounts: `abs(amount1) / abs(amount0)`, adjusted for token decimals, expressed as token1 per token0. |
| Reference price | The pool mid price immediately before the swap. Reconstructed as the price implied by the previous Swap event in the same pool. Exact for Uniswap V3 because the pool price only changes on swaps. |
| Block start reference price | The same quantity, taken at the last Swap event before the current block for that pool. |
| Execution shortfall | The difference between the realized effective price and the reference price, expressed in basis points, signed so that positive means the trader received a worse outcome than the reference. |
| Ordering effect | The portion of the execution shortfall attributable to price movement caused by earlier swaps in the same block, computed as shortfall against block start reference minus shortfall against reference. |
| Impact | The residual: execution shortfall minus ordering effect. Contains own trade price impact and any residual effect. |
| Slippage limit hit | A swap whose realized output equals the `amountOutMinimum` (or `amountOut` in the reverse direction) specified in its calldata, meaning the trader received the minimum acceptable amount and was filled at the boundary of their tolerance. |

Fee handling: the Uniswap V3 Swap event reports amounts after the pool fee has been retained. The fee is therefore already excluded from the realized effective price, and all shortfall figures are net of the disclosed pool fee. Fees are not subtracted a second time. An earlier prototype subtracted the 5 bps pool fee again and produced negative shortfalls; that version is discarded.

## 2. Metric set

### M1: Execution shortfall distribution

Definition: for every swap in the tracked pool universe, the execution shortfall in basis points against the reference price.

Output: count, median, p10, p90, p99, mean, min, max, and the share of swaps worse than each threshold.

Pre-registered thresholds for reporting: 1 bps, 5 bps, 10 bps, 50 bps, 100 bps. All five are always reported. No threshold is chosen after seeing results.

### M2: Shortfall by trade size

Definition: M1 bucketed by notional value of the swap, buckets chosen as powers of ten in USD: under 100, 100 to 1,000, 1,000 to 10,000, 10,000 to 100,000, above 100,000.

Purpose: produces the price impact curve, which is the input to `Check`. This is the metric that turns the project from a report into a tool.

Correction, December 16, 2026: `Check` no longer carries a modelled price impact term. It estimates from the measured size curves, per pool and per bucket, so the phrase "price impact curve" is now a misnomer for what M2 feeds the tool. The method of M2 itself did not change. See `DECISIONS.md` D46 at the repository root.

### M3: Slippage limit hit rate

Definition: share of swaps that landed exactly on the trader's `amountOutMinimum`, and the distribution of realised shortfall for that subset.

Purpose: identifies the population that actually absorbs the loss, as opposed to the population that pays the average cost.

Limit: decoding `amountOutMinimum` requires calldata parsing per router, since router calldata layouts differ. Version one covers direct Uniswap V3 pool calls and the most common router selectors. Coverage is reported explicitly, never implied to be complete.

### M4: Ordering effect

Definition: as defined above. Reported as a distribution over all swaps, and as a separate distribution for swaps that were not the first swap of their pool in their block.

Purpose: provides the MEV component of the shortfall without claiming sandwich attribution.

Limit: without traces or archive state, the ordering effect cannot be attributed to a specific attacker transaction. It is a proxy for intra-block adverse selection, and the paper must say so. A sandwich pattern heuristic (opposite direction swaps of comparable size adjacent to the victim swap in the same block) may be reported as an explicitly labelled heuristic.

### M5: Per venue comparison

Definition: M1 grouped by the address the swap transaction called, mapped to a venue class: direct Uniswap V3 pool, Uniswap Universal Router, UniswapX, 1inch, 0x, Odos, CoW, Balancer, or other.

Purpose: answers the user question "where does my trade execute best", and produces the venue recommendation in `Check`.

Limit: venue classification is inferred from the transaction target address, not from a declared field. Unclassified share is reported.

## 3. Validation plan

1. **Independent market sanity.** Reconstructed reference prices are compared against an independent public price quote for the same pool and time window. Initial check: reconstructed USDC/WETH mid of 1472.09 against an independent quote near 1477.
2. **Structural invariants.**
   - Ordering effect is exactly zero for a swap that is the first swap of its pool in its block.
   - Impact is never negative beyond a small tolerance for a swap that does not cross ticks.
   - Reference price reconstructed from the previous event equals an `eth_call` to `slot0` on the same block for the same pool, within rounding, on a sample of at least 100 blocks.
3. **External labels.** Our outlier detector is scored against GeckoTerminal's `is_anomalous` flag on the same swaps. Precision and recall are reported, including where our detector disagrees.
4. **Golden fixtures.** At least three real blocks with a known expected output, committed under `data/fixtures/`, replayed by CI on every push.
5. **Cross-check.** An independent implementation of M1 by a second person or a second language, on at least one pool over one day, with the outputs diffed.

## 4. Known limitations (published, not optional)

| Limitation | Consequence |
|---|---|
| Public RPC has no archive state and no trace support | No counterfactual replay, no exact sandwich attribution, no historical quote reconstruction |
| Reference price assumes the pool price only changes on swaps | Ignores price changes from tick crossings not accompanied by a swap, which do not occur in Uniswap V3, and ignores any non swap price feed within the pool |
| No private order flow visibility | Off-chain venues and pre transaction order flow are invisible |
| USD notional uses a public price source | Notional bucketing is approximate for volatile assets |
| Venue inference is heuristic | A share of swaps cannot be attributed to a venue |
| Collection starts December 2026 | The dataset does not cover historical periods, so seasonal or regime effects are not visible |

## 5. Reproducibility contract

1. `scripts/reproduce.sh` from a fresh clone regenerates every number in the README and the paper.
2. Output is byte identical for identical input. No timestamps inside metric tables.
3. Raw records carry block number, transaction hash, log index and pool address.
4. Collection gaps are recorded in snapshots as missing windows, never silently skipped.
5. Every figure in the paper is generated by a script referenced by filename.

## 6. Change log after pre-registration

| Date | Change | Reason |
|---|---|---|
| 2026-12-16 | Initial pre-registration | Method and thresholds fixed before final numbers |
