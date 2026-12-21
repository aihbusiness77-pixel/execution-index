---
title: "Execution Index: measuring swap execution quality on Arbitrum"
author: "Execution Index contributors"
date: "2026-12-15"
abstract: >-
  Execution Index is a public, reproducible measurement of swap execution
  quality on Arbitrum One. For every swap in a frozen pool universe, it
  reconstructs the reference price from the previous Swap event in the same
  pool, computes the realized effective price from the Swap event amounts,
  and reports the distribution of the difference. The fee the pool actually
  charged is read on chain at the swap's own block, so the cost that the
  published fee does not explain can be separated from the cost it does. In
  a series of 174,030 swaps spanning 439,124 blocks, the median gross execution
  shortfall is 5.3804 basis points, which is almost exactly the 5 basis point
  fee of the dominant pool tier; the median excess beyond that fee is 0.4634
  basis points, but 22.509 percent of swaps pay more than one basis point
  beyond the fee and 1.942 percent pay more than five. The paper also reports
  a result about protection rather than cost: the trader's own minimum output
  is recoverable for only 1.441 percent of swaps on Arbitrum One, because most
  flow arrives through private executors whose interfaces are not published.
  The metric definitions, thresholds and filters are pre-registered.
---

# 1. Introduction

A swap trader on Arbitrum sees three numbers before signing: a quoted
price, a fee tier, and a slippage tolerance. None of them is a measurement
of what the trade will cost.

The quoted price is a snapshot of a pool's mid before the trade. The trade
itself moves that pool. Between the quote and the fill, other swaps in the
same block may have moved the price further. The trader receives an
effective price that differs from the quote, and the difference is not
attributable to the fee, because the fee is disclosed and the difference is
not.

This creates three practical gaps.

1. **A trader cannot decompose the cost.** A 30 basis point move might be
   the trade's own size, the market, or a sandwich. The quoted price does
   not say, and neither does the block explorer.
2. **A protocol team cannot check its own routing.** Aggregators quote
   routes but do not publish the realized outcome of the routes they quote.
3. **A market maker cannot check its hedges.** It knows the pool's mid, not
   what the flow through that pool actually paid.

The measurement that would fill these gaps is well defined but, to our
knowledge, not published continuously for ordinary flow in the form
described here. Existing public data is abundant and mostly unusable for
this question: price trackers report spot and volume, pool explorers show
the raw event, aggregator APIs quote routes, and sandwich studies are event
studies of specific incidents rather than an index over ordinary flow. The
closest published work is reviewed in [`references.md`](references.md),
which also records the three claims this paper withdrew after that review.

This paper presents **Execution Index**, a continuous, public,
reproducible measurement of ordinary swap execution over a defined universe
on Arbitrum One. The contribution has four parts.

- **A measurement.** Five metrics over every swap in a frozen pool
  universe: the shortfall distribution (M1), the size curve (M2), the
  trader's own protection (M3), the intra-block ordering effect (M4), and
  the venue comparison (M5).
- **A method fixed in advance.** Definitions, thresholds, filters and the
  fee treatment are pre-registered in `METHODOLOGY.md`, committed before the
  final numbers existed, with the commit hash recorded in the repository.
- **Data with provenance.** Every raw record carries the block number, the
  transaction hash, the log index, the pool address and the transaction
  calldata. The dataset is rebuildable from a public Arbitrum endpoint with
  no paid service and no private data.
- **A tool.** `Check` turns the published size curve into a pre-trade
  estimate, with no backend, no account, no wallet connection and no
  custody. It is published on GitHub Pages from the repository:
  <https://aihbusiness77-pixel.github.io/execution-index/>

The paper reports one window in detail. The window is a bootstrap: the
collector has been running since December 2026, and the purpose of this
paper is to establish the method and the first numbers rather than to claim
a long series.

# 2. Position of this work

The full review, with every source verified against its publisher, is
[`references.md`](references.md). This section states the position.

**Transaction cost analysis in finance** supplies the discipline rather
than the setting. Implementation shortfall [R1] is the difference between
the price a decision was taken at and the price the execution obtained,
and the argument of that literature is that it should be decomposed and
distributed rather than averaged. Almgren and Chriss [R2] separate the
cost into a temporary and a permanent component, and Kyle [R3] gives the
market impact of a trade. Execution Index applies this to an AMM swap,
where the impact curve is deterministic rather than estimated, and where
the reference price is reconstructible because a pool's price only changes
when a swap touches it [R5].

**Automated market maker research** explains the shape of the cost but not
its distribution. The liquidity and price accuracy literature [R6], [R7],
[R8], [R9] explains why the depth that serves a large trade is not the
depth that appears on a quote, and the optimal execution work [R10]
derives the impact curve for an AMM. None of it publishes what ordinary
flow actually paid, per swap, on a rollup.

**Decentralized exchange cost measurement** is the closest prior work, and
it is close. Berg and colleagues found that nearly 30 percent of analysed
trades execute at an unfavourable rate [R11]. Adams and colleagues
measured the cost of trading on a DEX for two Uniswap pools on Ethereum,
using quoted prices from the Uniswap interface, decomposed slippage into
benign and adversarial components, and introduced a reordering slippage
measure that needs no quoted price and no mempool [R12]. Austin Adams then
compared gas-adjusted execution on layer two chains, including Arbitrum
[R13]. These are careful measurements and the present work does not claim
to have discovered the question.

**The closest published competitor is a product, not a paper.** ClearTrace
[R31] publishes an open execution-quality dataset covering Ethereum, Base,
Arbitrum and Optimism, with a DOI, a dated and hashed scorecard per
edition, and a written methodology that says what it does and does not
measure. It reports, for the Uniswap DEX baseline on Arbitrum, a median
absolute per-fill gap of 14.62 basis points over 562,227 trades, sliced by
aggregator and by originating frontend. It is better than this paper at
attribution: its frontend attribution vectors are more developed than this
project's venue classification, and its sample is larger. It is not a
footnote, and this paper does not pretend otherwise. The differences that
matter are specific, and each of them can be checked by a reader against
ClearTrace's own published material:

| | ClearTrace [R31] | This paper |
|---|---|---|
| Published unit | the median, per aggregator and chain | every swap, with its row, in a release asset |
| Reference price | a minute oracle | the price the previous swap in the same pool left behind |
| Direction | absolute gap, sign discarded | signed; every swap in this series is worse than the pre-swap mid |
| Fee | cannot be separated in the on-chain column, by its own note; the quote decomposition is unavailable on 35.8 percent of its rows | separated on every swap, from the fee read on chain per block |
| Coverage | attributed venues only | every swap in the universe, including the 14.56 percent whose venue cannot be identified and the 98.6 percent whose trader's bound cannot be recovered |
| Method timing | methodology versions, frozen and hashed snapshots, dated corrections | pre-registered before the numbers, with the thresholds fixed in advance and a change log |
| Access | a paid product on a paid data platform, with a free data mirror | free, open, reproducible offline from the repository |

**The gap is the difference between a measurement and an index.** R12
measures two pools, on one chain, at a point in time, against a reference
price taken from a user interface, without separating the disclosed fee
from the rest of the cost. R13 compares execution across chains at the
chain level. R27 publishes a daily index of Uniswap activity across
networks, with the day as its unit and adoption as its content. R31
publishes medians per venue on four chains, against an oracle, with the
fee not separable in the column that covers Arbitrum. What is not
published, to the best of this review, is a continuously published,
per-swap execution quality distribution on a layer two chain over a
frozen, documented universe, with the fee separated from the rest of the
cost on every row, the method pre-registered before the numbers, the
reference price reconstructed from the chain, and the distribution
delivered to the person about to trade.

**Three claims have now been withdrawn.** "The first public measurement of
how swaps execute on Arbitrum" is not supportable: R13 measures execution
on layer two chains and R18 measures MEV on Arbitrum over nearly three
years. "The first continuously published execution quality index on
Arbitrum" is not supportable either, after R31. The defensible claim is
narrower and still worth making: a continuously published, pre-registered,
per-swap execution quality index on Arbitrum One that separates the fee
the pool charged from the rest of the cost, reconstructs the reference
price from the chain, publishes the whole distribution rather than a
median, and covers the swaps nobody can attribute. It is a claim about
properties, each of which can be checked, rather than about priority,
which the evidence does not support. `DECISIONS.md` D37 and D39 record the
corrections.

# 3. Data

## 3.1 Network and pool universe

The measurement is on Arbitrum One, chain id 42161. The tracked universe
is 47 concentrated liquidity pools that emit the Uniswap V3 style `Swap`
event, frozen in `data/pools.json` and selected by a documented rule
before any metric was computed.

| Property | Value |
|---|---|
| Selection rule | Top 40 by 24 hour USD volume, plus 7 low volume pools with a reserve at or above 50,000 USD, excluding the head group |
| Protocols | Uniswap V3 (32), SushiSwap V3 (8), Camelot V3 (6), Ramses V3 (1) |
| Fee tiers in parts per million | 3000 (19 pools), 500 (15), 100 (6), 9, 288, 325, 390, 405, 1373, 10000 (1 each) |
| Pools with a variable fee | 15 |
| Universe frozen at | 2026-12-13T22:53:30Z |

Token addresses, token decimals, the fee tier and the factory of every pool
are read from the chain rather than taken from the selection source. The
universe is deliberately not "all of Arbitrum": it is a reproducible,
frozen set with a stated rule, so that a later change in volume cannot be
mistaken for a change in execution quality.

## 3.2 Collection

Swaps are collected by reading `eth_getLogs` for the `Swap` topic over
single pool address ranges, with the range split into chunks that the
public endpoint accepts. Each collection window is a file of NDJSON records,
one per swap, carrying:

- the block number, transaction hash and log index;
- the pool address, protocol, token addresses and token decimals;
- the raw `amount0`, `amount1`, `sqrtPriceX96`, `liquidity` and `tick`;
- the fee in parts per million, with the provenance of that fee;
- the transaction destination and the transaction calldata;
- the venue class and, where it could be recovered, the trader's output
  bound.

Integer amounts are stored as decimal strings, never as JSON numbers,
because JSON numbers are IEEE doubles and would silently lose the low
digits of a `uint256`. The windows collected before December 15, 2026
hold them as numbers, and the reader accepts both forms; the arithmetic
was exact either way, because the reader converts to integers before it
computes anything.

The collector is append only. It never deletes and never rewrites history,
and each window overlaps the previous one so that a missed cycle does not
create a permanent hole. The repository is the database.

## 3.3 The series reported here

The numbers in this document are from the
[2026-12-15T095811Z published snapshot](../snapshots/published/2026-12-15T095811Z.md). It is the whole collection
series so far: 43 windows, 439,124 blocks of Arbitrum One, and no missing
blocks. The collection runs on a schedule and a dated snapshot is written
every day, so newer ones are in [`snapshots/`](../snapshots); each carries a
diff against the one before it, and the coverage section of each one says
which blocks were measured and which were missed. Publishing is a
deliberate act: the published derivation under `data/derived` stays pinned
to the windows it was computed from while the series grows around it.

Every publication has a label, which is the date of the publication and,
when one day carries more than one publication, the time of the second and
of the ones after it. The label names the snapshot, the release that
carries the row table and the row table's digest, so each publication is
addressable and none of them can be overwritten.

| Field | Value |
|---|---|
| Block range | 533063508 to 533502551 on Arbitrum One |
| Blocks covered by the series | 439,124 |
| Missing blocks | 0 |
| Swaps collected | 174,030 |
| Swaps in headline metrics, notional at or above 100 USD | 114,125 |
| Swaps below the notional floor | 59,905 |
| Pools with at least one swap in the window | 39 |
| Distinct transactions | 166,726 |
| Fee read on chain at the swap's own block | 174,030 swaps |
| Fee taken from the nearest available reading | 0 swaps |

## 3.4 A note on public endpoint capabilities

The measurement is built entirely on free public endpoints, with no API
key and no paid indexer. The capabilities of those endpoints shape the
method in ways that are worth stating, because they are the reason several
design choices exist:

- `eth_getLogs` works for single pool address ranges up to about twenty
  thousand blocks, and the result is capped at ten thousand logs per query.
  Logs are therefore fetched per pool and per chunk.
- JSON-RPC batches work on one endpoint and fail on another, and a batch of
  several thousand transaction lookups is rejected. Lookups are chunked.
- Archive state is not served beyond roughly ten thousand blocks of head.
  The oldest part of a bootstrap window cannot be re-read.
- Transaction traces are not served at all.

Each of these constraints is recorded in `execution_index/rpc.py` and in
`DECISIONS.md`, so that a change in endpoint behaviour is visible rather
than mysterious.

# 4. Method

## 4.1 Reference price

The reference price for a swap is the pool mid price immediately before the
swap. Execution Index reconstructs it from the `sqrtPriceX96` of the
**previous Swap event in the same pool**.

This is exact for Uniswap V3. The pool's price changes only when a swap
occurs, and every swap emits an event carrying the price after that swap.
Therefore the price after the previous swap is the price before the current
swap, provided the previous swap is observed. The reconstruction costs one
chain read, requires no archive state, and introduces no interpolation.

The price is computed as an exact integer ratio, `sqrtPriceX96` squared
scaled by the decimal adjustment, and never as a float division of the raw
values.

The first swap of each pool in a window has no reference. It is excluded
from the metrics rather than compared against an unrelated price.

## 4.2 Realized effective price and shortfall

The realized effective price is the price the swap actually obtained,
computed from the Swap event amounts as the exact rational
`abs(amount1) / abs(amount0)` with the decimal adjustment, expressed as
token1 per token0.

The execution shortfall is the signed difference between the realized
effective price and the reference price, in basis points, signed so that
positive means the trader received a worse outcome than the reference.

Two views are reported for every swap and for every aggregate.

**Gross shortfall** is the shortfall against the reference price. It
contains the pool fee, because the Swap event reports the input amount
inclusive of the fee the pool retains.

**Excess shortfall** is the gross shortfall minus the fee the pool actually
charged. It is the part of the cost that the published fee does not
explain: price impact, adverse selection and any other effect. This is the
headline execution quality signal.

An earlier prototype of this work subtracted the fee a second time and
produced negative shortfalls. The reason is the Uniswap V3 accounting: the
fee is retained by the pool and the event reports post-fee amounts, so the
fee is already inside the realized effective price. That prototype was
discarded, not patched.

## 4.3 Fees read on chain

The fee used to separate gross from excess is the fee the pool actually
charged, not a table. The collector reads `fee()` on chain at several
points inside each collection window and charges every swap the fee that
was in force at its own block.

This matters. Camelot, SushiSwap V3 and Ramses expose dynamic fees that
move inside a window. In the series reported here, **six pools changed
their fee** while the windows were being collected.

The fee is read from an endpoint that serves archive state, so every swap
in the published series carries the fee that was in force at its own block
and none of them falls back on a nearby reading. The effect of a fee that
moves is bounded rather than assumed away. Section 5.7 recomputes the
excess shortfall with every moving pool charging its lowest observed fee,
and then with every moving pool charging its highest observed fee.

The fee is expressed in parts per million and converted to basis points by
dividing by one hundred, so a nine parts per million tier contributes 0.09
basis points rather than being rounded to zero.

## 4.4 The notional floor

The headline metrics apply a minimum notional of **100 US dollars**.

The reason is arithmetic rather than judgement. Below one hundred dollars
the fee is rounded to whole token units, and that rounding is a large
fraction of the traded amount. A swap that moves two units of an eight
decimal token pays a fee of one unit, which is a fifty percent effective
fee rather than the disclosed five basis points. Including such swaps
measures integer rounding and calls it execution quality.

The floor is applied identically to every pool and every venue, it was
fixed before the final numbers were published, and the unfiltered
distribution is published beside the filtered one in every snapshot. The
effect of the floor is visible rather than hidden.

## 4.5 Metrics

The full definitions are in `METHODOLOGY.md`. In brief:

| Metric | Definition |
|---|---|
| **M1** | The distribution of gross and excess shortfall in basis points against the reference price, with the share of swaps worse than each of the pre-registered thresholds 1, 5, 10, 50 and 100 basis points. |
| **M2** | M1 bucketed by notional value in US dollars: under 100, 100 to 1,000, 1,000 to 10,000, 10,000 to 100,000, above 100,000. |
| **M3** | What can be recovered about the trader's own output bound, and how much downside that bound accepted. |
| **M4** | The shortfall measured against the last swap before the current block, minus the shortfall against the previous event. A proxy for intra-block adverse selection. |
| **M5** | M1 grouped by the address the swap transaction called, mapped through a registry in which every label carries its evidence. |

The reporting thresholds were fixed in advance and all five are always
reported. No threshold is chosen after seeing results.

## 4.6 Recovering the trader's own bound

M3 is described in full because it required the most care and because it
produced the paper's most surprising result.

The first design of M3 counted swaps that landed exactly on the trader's
minimum output. That design is wrong, and it is wrong for a structural
reason: **a Uniswap V3 transaction reverts when the output falls below the
trader's own minimum**. A successful trade therefore cannot violate its
own bound, and a count of "limit hits" would always be zero. What is
actually observable is how much downside the order accepted and how much of
that allowance was used.

Two decoding methods are used.

**Interface decoders**, where the function signature is known. The argument
layout follows from the signature. The Uniswap V3 router functions are the
important case: `exactInputSingle` carries the minimum at word six when
the call includes a deadline and at word five when it does not. The
Universal Router's `ExactInputParams` carries it at word three, after the
path offset, the recipient and the input amount.

**Profile decoders**, where the function is not public. For those, the
position of the bound was located empirically. Every 32 byte word of the
calldata is tested against the output the swap actually produced:

1. A successful trade can never deliver less than the trader's own
   minimum, so the true bound satisfies `candidate <= realized` in every
   sample. A position is accepted only when it satisfies that constraint in
   at least 99 percent of its non zero samples.
2. A bound is denominated in the output token, so the ratio of realized
   output to candidate stays between 0.5 and 20. This step is not
   cosmetic. Without it, a deadline satisfies the consistency test in every
   sample, because a timestamp is smaller than any token amount, and an
   earlier version of this analysis classified five deadlines as slippage
   bounds.
3. The position must clearly beat the runner up.

The positions are discovered on a fixed prefix of the series and checked on
the next, disjoint block of transactions. A profile that does not hold on
the held-out half is discarded: the held-out half has to reach the same
conclusion, about the same word, on the same selector. The prefix is fixed
so that the profiles cannot change as the series grows, which would
otherwise change the way a trader's bound is decoded and therefore the
published numbers. In the series reported here, three profiles survive:
`0x755f317c` at word five, `0x69f5bb69` at word three and `0xa026383e` at
word six, each consistent in 100 percent of its held-out transactions.

A profile decoder is applied only to transactions that produced a single
swap, because otherwise the bound cannot be attributed to one pool with
confidence. Likewise, the Universal Router's multi hop paths are not
decoded: there, the minimum applies to the output of the whole path and
cannot be attributed to a single pool.

# 5. Results

## 5.1 M1: the cost of ordinary execution

| View | n | median | p90 | p99 | max | min |
|---|---|---|---|---|---|---|
| Gross, including the pool fee | 114,125 | 5.3804 | 6.6602 | 32.988 | 53385.7357 | 0.0901 |
| Excess beyond the disclosed fee | 114,125 | 0.4634 | 1.7922 | 7.0071 | 53380.7357 | -10.3244 |

All values in basis points.

| Threshold | Gross worse than | Excess worse than |
|---|---|---|
| 1 bps | 99.588% | 22.509% |
| 5 bps | 85.741% | 1.942% |
| 10 bps | 4.818% | 0.469% |
| 50 bps | 0.084% | 0.011% |
| 100 bps | 0.004% | 0.003% |

Without the notional floor, over all 174,030 collected swaps, the gross
median is 5.4066 basis points and the excess median is 0.5665 basis points,
with a p90 of 2.6016 and a maximum of 460710178.8361. The maximum is caused by
dust swaps whose fee is rounded to whole token units. The excluded swaps
alone have an excess median of 0.9291, a p90 of 3.1298 and a p99 of 6.3728.

The median gross shortfall of 5.3804 basis points is almost exactly the
5 basis point fee of the dominant pool tier. That tier carries 74.41
percent of the headline swaps; the next largest, the 30 basis point tier,
carries 3.54 percent. Six of the pools in this publication priced
dynamically, and their fees took 185 distinct values across the series;
178 distinct fee values appear among the headline swaps. Once the fee is
removed, the median excess is 0.4634 basis points. That coincidence is the
reason both views are published: a single number would have hidden the
entire decomposition.

The distribution, rather than the median, carries the finding. One swap in
four costs more than one basis point beyond the published fee. One in
fifty costs more than five. A trader whose cost model assumes "fee plus
a tenth of a basis point" is wrong for roughly one trade in four.

![Figure 1. The share of swaps whose excess shortfall is worse than a given number of basis points, for the 114,125 swaps at or above the 100 US dollar notional floor, on a logarithmic share axis. The three pre-registered thresholds that fall inside the range are marked on the curve.](figures/figure_1_excess_shortfall_distribution.svg)

*Figure 1. The tail of the cost, beyond the disclosed fee. The share axis is
logarithmic, because the pre-registered thresholds are two orders of
magnitude apart and a linear share axis would show one of them and hide the
rest. The curve is the cumulative distribution of the 114,125 headline swaps;
3.6 percent of them received a better outcome than the quoted price after the
disclosed fee and sit below zero, so they do not appear on this axis.
Generated by `scripts/figures.py` from `data/derived/swaps.csv.xz`.*

## 5.2 M2: the size curve

| Bucket | Swaps | Median excess | p90 excess | p99 excess | Max excess | Median gross |
|---|---|---|---|---|---|---|
| under 100 USD | 59,905 | 0.9291 | 3.1298 | 6.3728 | 460710178.8361 | 5.642 |
| 100 to 1,000 USD | 94,953 | 0.4531 | 1.8212 | 7.1053 | 128.4183 | 5.367 |
| 1,000 to 10,000 USD | 18,563 | 0.4983 | 1.5841 | 4.9627 | 69.7511 | 5.4661 |
| 10,000 to 100,000 USD | 593 | 0.8038 | 5.1368 | 12.3621 | 23.2659 | 5.7952 |
| over 100,000 USD | 16 | 0.0716 | 3427.746 | 53380.7357 | 53380.7357 | 0.1616 |

All values in basis points.

The size curve is flatter than the market expects. Between one hundred and
ten thousand dollars the median excess shortfall barely moves: 0.4531
basis points and then 0.4983. The cost of an ordinary trade on Arbitrum is
dominated by the fee and by residual effects, not by the trade's own size.

The tail is what carries the risk. The maximum excess shortfall in the 100
to 1,000 dollar bucket is 128.4183 basis points, which is more than the
median trade pays in total. A trader who is exposed to the tail is exposed
to something an order of magnitude worse than the typical experience, and
the typical experience will not warn them.

The under-100 bucket is reported but is not part of the headline metrics,
for the arithmetic reason given in section 4.4.

![Figure 2. The median, p90 and p99 excess shortfall in basis points for three notional size buckets: 100 to 1,000 US dollars, 1,000 to 10,000 US dollars and 10,000 to 100,000 US dollars.](figures/figure_2_excess_shortfall_by_size.svg)

*Figure 2. The size curve. The median excess shortfall is flat across the
three buckets that contain ordinary trades, while the tail is not: the p99
falls from 7.1053 basis points in the smallest bucket to 4.9627 in the
middle one, and the largest excess shortfall among the headline swaps,
128.4183 basis points, sits in the smallest bucket. Generated by
`scripts/figures.py` from `data/derived/summary.json`.*

## 5.3 M3: the trader's own protection is mostly not visible

| Field | Value |
|---|---|
| Swaps with a recoverable order type | 1,645 of 114,125, 1.441% |
| Swaps with no recoverable bound | 112,480 |
| Of the recovered orders, the share that left the bound unset | 21.033% |
| Of the recovered orders, the share that named an exact output | 2.553% |
| Bounded swaps | 1,257, 76.413% of recovered orders |
| Bounds inconsistent with the realized output | 2 |
| Bounds violated by the outcome | 0 |
| Headroom above the trader's bound | median 0.001 bps, p90 29.7325, p99 495.9634, max 1495.6357 |
| Swaps that used all of their headroom | 872 of 1,255, 69.482% |
| Excess shortfall of the exhausted swaps | median 0.9012 bps, p90 3.2463, p99 9.5828 |

Two results, and the second is the more useful one.

First, as established in section 4.6, a successful Uniswap V3 trade can
never violate its own bound, because the transaction reverts if the output
falls below it. A count of slippage limit hits would therefore always be
zero, and the metric was redefined to measure what is observable.

Second, and this is the finding: **the trader's own bound is not
recoverable for 98.6 percent of swaps on Arbitrum One.** The flow is
dominated by private executors, limit order contracts and adapters whose
interfaces are not published. This is not a limitation of the decoder. The
decoder was given the interface decoders for every public router on the
network and an empirical procedure for the rest, and the coverage figure
still stands at 1.441 percent. The absence of the bound is a property of
the market, not of the method.

Among the orders that can be read, a fifth left the bound unset, meaning
they accepted any outcome. Of the orders that did set a bound, 69 percent
received essentially exactly the floor they asked for, with a median
headroom of 0.001 basis points. Traders who protect themselves do not
accept a tolerance: they name a minimum at almost exactly the price they
expect, and they receive it. Almost no recovered order named an exact
output amount, so on this network the protection sits on the output side,
in the form of a minimum, rather than on the input side.

The consequence for the reader is concrete. On Arbitrum One, a trader
cannot verify from public data that their own protection was in force,
because for 98.6 percent of swaps there is no public record of what
protection was requested. A market-wide published distribution is not a
luxury in that setting; it is the only public measurement available.

## 5.4 M4: intra-block ordering

| Field | Value |
|---|---|
| Ordering effect | median 0.000 bps, p90 0.8159, p99 7.3623, max 115.8147, min -56803.9497 |
| Share of swaps with adverse ordering above 5 bps | 1.75% |
| Excess impact, excluding ordering | median 0.3922 bps, p90 1.7346, p99 7.8487, max 110184.6854 |

Intra-block ordering is a small part of the total on this universe. It is
not zero and it is not harmless, but the median swap is not competing with
another swap in its own block, and the share of swaps with adverse ordering
above five basis points is under two percent.

This metric is a proxy, and the paper does not claim otherwise. Without
transaction traces, the ordering effect cannot be attributed to a
specific transaction, and a swap that follows a large adversarial swap in
its block looks identical to a swap that follows a large ordinary swap.

![Figure 3. The share of swaps whose adverse intra-block ordering effect is worse than a given number of basis points, for the 114,125 headline swaps, on a logarithmic share axis.](figures/figure_3_ordering_effect.svg)

*Figure 3. The tail of the ordering effect. The share of the headline swaps
that faced any adverse ordering effect at all is published in the row table,
and 1.75 percent faced one above five basis points, which is the threshold
reported in the table above. Generated by `scripts/figures.py` from
`data/derived/swaps.csv.xz`.*

## 5.5 M5: execution by venue, and the opacity of the routing layer

| Field | Value |
|---|---|
| Distinct transaction destinations | 428 |
| Share attributed to a registered venue | 85.434% |
| Share attributed to an unregistered destination | 14.56% |
| Distinct unregistered destinations | 411 |

| Venue class | Swaps | Median gross | Median excess | p90 excess | p99 excess |
|---|---|---|---|---|---|
| unidentified_direct_execution_contract | 50,721 | 5.3662 | 0.4195 | 1.4468 | 4.2191 |
| unidentified_swap_proxy | 21,042 | 5.4525 | 0.6166 | 1.8216 | 5.1139 |
| unlabeled_router | 16,617 | 5.4136 | 0.5283 | 3.4818 | 13.1437 |
| unidentified_private_swap_router | 10,850 | 5.5627 | 0.5812 | 2.1246 | 6.2564 |
| unidentified_uniswap_v3_adapter | 7,084 | 5.2586 | 0.2605 | 1.4228 | 5.4645 |
| unidentified_pool_manager_executor | 5,172 | 5.3408 | 0.388 | 1.1925 | 5.2812 |
| uniswap_universal_router_deployment | 1,550 | 5.2336 | 0.2841 | 2.2843 | 7.9711 |
| uniswap_v3_swaprouter02 | 519 | 5.6534 | 0.6534 | 1.1527 | 17.1693 |
| uniswap_v3_swaprouter | 185 | 5.8613 | 0.8613 | 28.8405 | 29.5243 |
| uniswap_universal_router | 111 | 6.2466 | 1.2466 | 7.6508 | 12.7296 |
| cow_protocol_settlement | 101 | 5.1794 | 0.2354 | 1.8699 | 5.3188 |
| 1inch_aggregation_router_v6 | 82 | 5.6324 | 0.9039 | 7.527 | 128.4183 |
| unidentified_arbitrage_executor | 47 | 5.5032 | 0.7926 | 4.6252 | 6.1111 |
| transit_swap_router_v5 | 32 | 5.6075 | 0.7388 | 3.8117 | 10.0406 |
| unknown | 6 | 5.0435 | 0.0435 | 0.0578 | 0.0578 |
| 1inch_aggregation_router_v5 | 3 | 7.6635 | 2.6635 | 2.9141 | 2.9141 |
| revert_finance_v3_utils | 3 | 5.0644 | 0.0644 | 2.704 | 2.704 |

The registry is published as `data/venues.json`. Every entry records the
contract code size read on chain and the evidence for the label: a
verified contract source, a protocol deployment registry, or, where the
operator is not public, the observed behaviour of the contract. Addresses
that cannot be attributed to a public protocol are kept in the registry
under an explicit label rather than dropped, because their share of the
flow is part of the result. Addresses not in the registry at all are
reported as `unlabeled_router` with the address attached and a table of the
largest of them is published in every snapshot.

The headline here is the shape of the routing layer rather than the
performance of any single venue. The flow is dominated by contracts whose
operators are not public. The named public routers carry a small share of
the swaps in this series, and the largest single contributor is an
unidentified direct execution contract with 50,721 swaps.

The one hundred and eighty five Uniswap V3 router swaps, whose median gross
shortfall is 5.9 basis points, are worth one sentence of caution rather
than an interpretation. A hundred and eighty five observations cannot
support a venue comparison, and the metric reports them because
suppressing a small sample would be a form of threshold hunting in the
opposite direction.

## 5.6 Distribution rather than a single number

The snapshot publishes the full distribution: the count, the minimum, the
p10, the median, the mean, the p90, the p99, the maximum, the share worse
than each pre-registered threshold, and the same distribution without the
notional floor. The machine readable form is
`snapshots/published/2026-12-15T095811Z.json` and the row level table is
`data/derived/swaps.csv.xz`, one row per swap. The row table is compressed
because the series grows by about a hundred thousand rows a day;
`xz -dc data/derived/swaps.csv.xz` reads it as plain CSV. The published
copy is attached to the release
[`data-2026-12-15T095811Z`](https://github.com/aihbusiness77-pixel/execution-index/releases/tag/data-2026-12-15T095811Z),
and the snapshot carries its SHA-256, so the file a reader downloads can
be checked against the numbers above. It is rebuilt from the archive by
`python scripts/publish.py --date 2026-12-15`.

This is a deliberate choice. An execution quality index that reports a
single number has chosen, implicitly, to hide the tail, and the tail is
where the money is lost.

## 5.7 Fee sensitivity

Six pools changed their fee inside the series. The effect of a fee that
moves is bounded by recomputing the excess shortfall under two extremes.

| Scenario | Median excess bps | p90 excess bps | p99 excess bps |
|---|---|---|---|
| As measured | 0.5665 | 2.6016 | 6.7362 |
| Every moving pool at its lowest observed fee | 0.6976 | 2.9413 | 7.7346 |
| Every moving pool at its highest observed fee | 0.3772 | 2.3108 | 5.7881 |

The median moves by +0.1311 and -0.1893 basis points. The fee movement
does not materially affect the headline numbers.

## 5.8 Validation

**Independent market sanity.** The reconstructed reference price for the
USDC/WETH pool was compared against an independent public quote: 1,472.09
against approximately 1,477.

**Structural invariants.** The ordering effect is exactly zero for a swap
that is the first swap of its pool in its block. The excess shortfall
equals the gross shortfall minus the pool fee, by construction. The first
swap of each pool in a window has no reference and is excluded rather than
compared against an unrelated price.

**Golden fixtures.** Forty real swaps from real Arbitrum One blocks, with
their raw logs, their raw transactions and their expected decoded values,
are captured in `data/fixtures/` and replayed by continuous integration on
every push.

**A second implementation of M1.** The headline metric is implemented twice.
The second implementation, in `validation/independent_m1.py`, shares no code
with the production package: it derives the event topic with its own
Keccak-256, decodes the Swap events with its own decoder, computes the
prices with exact rational arithmetic where the production code uses hand
written integer cross multiplication, and reads the events back from the
chain rather than trusting the archive. It does not round its own results,
so every published number is checked to be the correctly rounded form of the
exact value.

| Check | Result |
|---|---|
| Swap events re-read from the chain | 174,069 events, 0 field mismatches, 0 missing |
| Pool metadata re-read from the chain | 39 pools, 0 mismatches |
| Published statistics against the independent statistics | 0 differences |
| Published rows against the independent rows | 174,069 rows compared, 0 differences |

The cross check earned its place, twice. It found a floor division in the
production implementation that truncated every shortfall downwards by up to
0.001 basis points before the sign was applied, which pushed one swap of
3,323 across the one basis point threshold: the published share of swaps
worse than one basis point moved from 98.556 percent to 98.586 percent when
the arithmetic was corrected. It later found that the threshold shares were
counted on the published, rounded values rather than on the exact ones, so
that a swap whose exact excess was 1.00004 basis points was on the wrong
side of the threshold; the share now moves from 22.507 percent to 22.509
percent. No metric definition, threshold, filter or fee treatment changed in
either case, and both changes are recorded in the method's change log. The
cross check now runs on every push.

This second implementation was written by the same author, and the paper
says so rather than implying otherwise. It catches coding errors, stale
artifacts and decoding errors. It cannot catch a misconception that the
author holds twice, because both implementations would then be wrong in the
same direction and the diff would be clean.

**A full-archive audit.** The cross check above covers one pool and one
block range, and it reads the chain rather than the archive. A second
validation covers the published numbers as a whole, offline:
`validation/independent_audit.py` re-derives every published number from
the committed archive with its own price reconstruction, its own rounding,
its own percentile rule, its own bucket boundaries and its own notional
computation, and compares the result with every published artifact,
including all 174,030 rows of the published row table, one row at a time.

| Check | Result |
|---|---|
| Swaps re-measured from the committed archive | 174,030, against 174,030 published |
| M1 with its threshold shares, M2, the USDG benchmark, the size curves | Every published figure matches |
| The published row table, row by row | 174,030 rows compared, 0 differences, the worst gap 0.00e+00 bps |
| The release asset | 13,065,348 bytes, the published SHA-256 |
| Comparisons in one run | 174, all pass |

The audit takes about half a minute and runs on every push. The same
caveat applies: the author wrote both, so it catches a coding error, a
stale artifact and a decoding error over the whole archive, and it does not
catch a misconception held twice. The difference from the cross check above
is its coverage, not its independence.

**M3, recounted.** The audit above does not cover M3, the trader's own
protection, which is a different computation over different columns.
`validation/independent_m3.py` recounts the whole block from the decoded
columns of the row table with its own counting, exact rational headroom,
nearest-rank percentile and rounding: all 29 published values match,
including the partition of the 1,645 recovered orders. It does not
reimplement the decoder that recovers the bound from the calldata, and it
says so; a wrong decoding is invisible to it, and what it catches is a
wrong aggregation, filter, percentile or rounding.

**The ordering proxy, decomposed.** M4's ordering effect is a difference
of two shortfalls, which reads as additive although the shortfalls are
multiplicative. The exact decomposition is own shortfall plus pure ordering
plus an interaction term, and the published proxy drops the interaction.
`scripts/m4_attribution.py` computes the three terms in exact rational
arithmetic for all 114,125 headline swaps: the identity holds with 0
errors, the interaction is negligible (p99 0.0025 basis points against an
ordering p99 of 7.37), and the replayed proxy matches the published M4
block field for field. The additive reading of M4 is therefore justified.

**Independent reimplementation.** Status: open. A second implementation of
M1, by a second person or in a second language, on at least one pool over
one day, with the outputs diffed, is the single highest value contribution
the project is asking for. It is listed as open in the methodology and in
the contribution guide.

## 5.9 The reference price is worth more than the metric

The closest published competitor measures against a minute oracle and
publishes the median of the absolute per-fill gap [R31]. This paper
measures against the price the previous swap in the same pool left behind
and publishes the median of the signed shortfall. Two different
constructions, two different numbers, and a reader is entitled to ask
which one is the execution cost.

The question is answerable on this project's own data. The same swaps,
the same pools, the same blocks and the same exact arithmetic were
measured against two references: the previous swap in the pool, and the
pool's own price as of the start of the minute the swap fell in, held
still for the whole minute, which is the idea behind an oracle
reference. The command is `python scripts/reference_sensitivity.py`, it
needs no network access, and it is pinned to the published windows.

| Set | Reference | Swaps | Median signed | Median absolute |
|---|---|---|---|---|
| Uniswap v3, notional at least 100 USD | previous swap in the pool | 89,380 | 5.4100 | 5.4100 |
| Uniswap v3, notional at least 100 USD | the pool price at the start of a 120 block minute | 89,363 | 7.3583 | 7.6856 |
| Uniswap v3, notional at least 100 USD | the pool price at the start of a 240 block minute | 89,341 | 7.9255 | 8.5929 |
| Uniswap v3, notional at least 100 USD | the pool price at the start of a 360 block minute | 89,336 | 8.3225 | 9.3534 |
| every swap, Uniswap v3 pools | previous swap in the pool | 134,943 | 5.4381 | 5.4381 |
| every swap, Uniswap v3 pools | the pool price at the start of a 240 block minute | 134,877 | 8.4598 | 9.5277 |

Two results follow, and they are the point of the section.

**The choice of reference moves the headline number more than the metric
does.** Holding the data fixed and changing only the reference moves the
median absolute gap from 5.4100 to 8.5929 basis points, a shift of 3.1829
basis points. The median excess shortfall that this paper reports, the
signal it exists to measure after the fee is removed, is 0.4634 basis
points. The measurement convention is therefore worth roughly seven times
the quantity being measured. A paper that reports an execution cost
without stating its reference price is reporting its own convention more
than it is reporting the market. This project states its reference,
reconstructs it from the chain, fixes it before the measurement and
publishes the sensitivity, which is why the number can be compared with
any other number at all.

**The gap to the published competitor is mostly convention, and the rest
is named.** ClearTrace reports 14.62 basis points for the Uniswap DEX
baseline on Arbitrum [R31]. Applying their idea of the reference to this
project's own data, over this project's own pools, moves the median
absolute gap from 5.4100 to 8.5929 basis points, which accounts for about
a third of the difference between the two published numbers. Three named
differences remain, and the project does not hide behind them: their
universe is much larger, 562,227 trades against 89,380 here, and it
includes the long tail of Uniswap pools and the trades below this
project's 100 US dollar floor, which is where the tail of the distribution
lives; their window is a different seven-day period; and their oracle is
a market-wide time weighted price rather than the pool's own price, which
carries the dispersion of the wider market as well. The oracle used in
this table is the most favourable version of a stale reference available,
because it is the true price of that pair, so 8.5929 is a lower bound for
what their construction would produce on this universe.

The project does not claim to have reproduced ClearTrace's number. It
cannot: their universe, their window and their oracle are not published
at the level of detail a reproduction would need. What it does claim is
that the two numbers are not comparable by construction, that the largest
single difference between them is the reference price, and that the
remaining differences are named rather than waved at.

## 5.10 The USDG benchmark

USDG is Paxos's Global Dollar. It is the unit the buildathon prizes are
paid in, and it is the stablecoin a user of this index is most likely to
trade against a dollar. The same measurement, run on the two USDG pools of
the frozen universe, shows what the same stablecoin costs in two different
venues.

The pools are selected by the USDG token address on Arbitrum One,
`0x004b506865409877c9fa29bfb1eba929984b9bbc`, rather than by a name in a
list, so the selection cannot drift with a renaming. In the published
windows USDG traded 1,672 times; 834 of those swaps are at or above the 100
US dollar notional floor, which is 0.731% of the 114,125 headline swaps.

| Pool | Fee tier in the window | Headline swaps | Median gross | Median excess | p90 excess | p99 excess | Max excess |
|---|---|---|---|---|---|---|---|
| USDG / USDC, Camelot V3 | 9 to 12 ppm | 470 | 0.0938 bps | 0.0038 bps | 0.0326 | 0.1627 | 0.2356 |
| USDG / ARB, Camelot V3 | 1,373 to 2,582 ppm | 364 | 20.2130 bps | 4.5301 bps | 12.5086 | 27.0898 | 44.9082 |
| Both pools | | 834 | 0.1211 bps | 0.0251 bps | 7.4259 | 19.605 | 44.9082 |

The two pools differ by three orders of magnitude in the median excess
shortfall: 0.0038 basis points in the deep pool against 4.5301 in the thin
one, a factor of 1,192 for the same stablecoin. Not one of the 470 swaps in
the deep pool cost more than one basis point beyond the fee the pool
published. In the thin pool 96.154% of the swaps cost more than one basis
point beyond the fee, 42.308% cost more than five, and 15.385% cost more
than ten.

Two things follow. First, the venue is the decision, and the index makes
the price of that decision measurable: the same asset, the same chain, the
same window, a factor of 1,192 in the median cost of the same trade.
Second, the aggregate hides it. The combined median excess of 0.0251 basis
points across the 834 headline USDG swaps describes a stablecoin that is
nearly free, and that number belongs to a set in which 56.4% of the swaps
came from the deep pool and 43.6% from the thin one.

The benchmark is a dated, pinned analysis, not a change to the published
metric. It is computed by `scripts/usdg_benchmark.py`, checked by
`scripts/verify_usdg_benchmark.py`, and stored in
`data/derived/usdg_benchmark.json`. It uses the same reference price, the
same fee treatment, the same exact arithmetic and the same pre-registered
buckets as the headline, so its numbers are comparable with the ones above
by construction.

# 6. Threats to validity

| Threat | Consequence and handling |
|---|---|
| Public endpoints have no archive state and no traces | No counterfactual replay, no exact sandwich attribution, no historical quote reconstruction. M4 is a proxy and is labelled as one. |
| The literature review is not systematic | The review in `references.md` searched arXiv and Crossref, and a second pass searched grey literature, which found a closer prior work: a commercial execution-quality product that covers Arbitrum [R31]. The novelty claim is narrowed to what the review supports, and `DECISIONS.md` D37 and D39 record the three claims it withdrew. Conference talks, protocol research notes and dashboards not reached by either search may still contain overlapping work. |
| A published competitor measures a different quantity on the same chain | The two are not comparable by construction, and section 5.9 measures how much of the difference is the reference price rather than the market. The competitor's number is not reproduced, because its universe, window and oracle are not published in the detail a reproduction needs, and the paper says so. |
| The reference price assumes the pool price only changes on swaps | Holds for Uniswap V3 style pools, which is what the universe contains. It would not hold for a pool with a different price mechanism. Section 5.9 quantifies what a different reference would do to the headline number. |
| The fee could not be read on chain for 898 swaps | The effect is bounded in section 5.7 and moves the median by at most 0.099 basis points. Every fee in the published window is now read on chain at the swap's own block, so this row describes the first window rather than the published one. |
| The trader's own bound is unrecoverable for 98.56 percent of swaps | Bounds the reach of M3. The coverage figure is the headline of M3, not a footnote. |
| Venue inference uses the transaction target | A share of swaps cannot be attributed to a named venue. The unlabelled share is published. |
| The universe is 47 pools selected by volume | It is not the whole market, and the low volume tail is deliberately small. The selection rule is published and the universe is frozen. |
| USD notional uses a public price source | Notional bucketing is approximate for volatile assets. The price is refreshed at collection time. |
| One window, starting in December 2026 | No historical periods, so seasonal and regime effects are not visible. This is a bootstrap result. |
| Profile decoders are a measurement technique, not a proof | Positions are discovered on one half of the window and validated on the disjoint other half, and the held-out consistency rate is published. |
| The on-chain publication is on testnets | It is an attestation that the publication was made deliberately, not a mainnet deployment. The measurement is on Arbitrum One and the attestation names the network it is on. |

# 7. Reproducibility

Every number in this paper can be regenerated from a public Arbitrum
endpoint.

```bash
git clone https://github.com/aihbusiness77-pixel/execution-index.git
cd execution-index
bash scripts/reproduce.sh --collect 20000
```

The package uses the Python standard library and nothing else. There are no
API keys, no paid services and no gas. The implementation includes its own
Keccak-256 so that every function selector is derived rather than copied,
and the selectors are asserted against their signatures in the test suite.

```bash
python -m unittest discover -s tests -v
```

The reproducibility contract is stated in `METHODOLOGY.md` section 4: byte
identical output for identical input, no timestamps inside metric tables,
raw records that carry enough to re-derive the derived data offline, and
every figure in the paper generated by a script referenced by filename.

The archive under `data/archive` is the database. The metrics, the snapshot
and the figures are all rebuilt from the archive alone, with no network
access, so a reader who clones the repository reproduces the published
numbers without asking the chain for anything:

```bash
bash scripts/reproduce.sh
```

The raw record is never rewritten. The trader's own output bound is decoded
when the dataset is read, rather than being written into the record, so an
improvement to the decoder changes the derived rows on the same block range
and is visible as a diff. The archive stays exactly as it was collected.

Every collection window records the block range that was asked for, and
every snapshot publishes the ranges that were covered and the blocks that
were missed. A gap in the series is a hole in the measurement, and it is
reported rather than skipped.

The three figures in this paper are generated by `scripts/figures.py`, which
reads the published row table and the published summary and refuses to draw
anything if the two disagree. It writes plain SVG with no dependencies and
no timestamps, so the files in `paper/figures/` are byte identical to what
the script produces, and the test suite checks that.

## 7.1 The independent reimplementation task

Reproducibility that only the author can demonstrate is not much of a
reproducibility claim. The project therefore asks for an implementation
of M1 written by somebody else, and the request is written down as a
task rather than left as an invitation.

`docs/REPRODUCE-M1.md` is the specification: one pool over one block
range on Arbitrum One, the input file in `data/repro/`, the expected
per-swap output and the expected summary, and every rule that changes a
number, including the exact rational arithmetic, the single rounding at
the end, the nearest rank percentile and the counting of the threshold
shares on the exact values rather than on the rounded ones. The expected
values are the values the production pipeline produces for that pool over
that range.

A test in the suite carries a third implementation, written with exact
rational arithmetic and written differently from the production code, and
compares it against every row of the expected table. A disagreement is
treated as a defect in this paper's method, not as a failure by whoever
reports it.

The task is open as issue 1 in the project's repository, so the
contribution has a place to arrive.

## 7.2 The publication on chain

A measurement that exists only in one repository can be argued with, and the
argument is always about whether the numbers were produced honestly. The
published index is therefore published on chain as well: a contract carries
a dated publication with the headline, the size buckets of the market, the
size buckets of every pool, the SHA-256 of the snapshot the numbers came
from, and the method in one line. Every publication keeps the one before it.

The contract computes nothing. It stores what the collector measured, it
accepts a publication only from the publisher, and it answers one question:
what did a swap of this size in this pool cost, against the price that was
quoted. The deployment is scripted rather than clicked, the numbers are
computed from the archive by the same code that produced the publication,
and the contract is read back and compared with the published ones before
the deployment is recorded.

The deployments are on Arbitrum Sepolia and on the Robinhood Chain testnet,
both at zero cost, both at the address
`0xcC38F304c32c3A701E24Cb7adC76A4BD0fbdeB1D`, which is the same address on
the two chains because it is derived from the publisher and the nonce. Each
deployment carries the publication `2026-12-15T095811Z`, the snapshot digest
`be4bac6588c524304b208781ee2715d9f24786326e716e88b9267c85dcd6a01b`, 39
pools and 174,030 swaps, and each was read back from the chain after it was
written: the headline and 113 pool buckets were compared with the published
ones and they agree. This is a testnet attestation and not a mainnet
deployment, and the paper does not claim otherwise: the measurement is on
Arbitrum One, the attestation is the claim that a publication was made
deliberately and that the numbers in it are the published ones.

# 8. Conclusion

On Arbitrum One, the median swap on a liquid concentrated liquidity pool
costs 5.38 basis points, of which 5 basis points is the fee the pool
publishes. The remaining 0.46 basis points is the median, but the
distribution is the story: 22.5% of swaps pay more than a basis point
beyond the fee, and the tail reaches 128 basis points in ordinary trade
sizes.

Two findings are, in our judgement, the more transferable ones. The first
is that intra-block ordering is a minor component on this universe, which
is good news for ordinary traders and a useful calibration against the
market's general fear of sandwiching. The second is that the trader's own
protection is, on this network, mostly not a number anyone outside the
trader can see: it is a private executor. A public measurement of realized
execution quality is therefore not a complement to what traders already
know. On Arbitrum One, it is a large part of what they can know.

The claim is narrow on purpose. The review in
[`references.md`](references.md) found prior work that measured swap costs
on Ethereum, compared execution across layer two chains, and measured MEV
on Arbitrum over years. What this work adds is not the existence of the
question. It is a continuously published, pre-registered, per-swap index
over a frozen universe on Arbitrum One, with the disclosed fee separated
from the rest of the cost, the reference price reconstructed from the
chain, and the distribution handed to the trader before the trade.

# Appendix A. Metric definitions in brief

Full definitions, thresholds, filters and the change log are in
`METHODOLOGY.md`.

| Quantity | Definition |
|---|---|
| Realized effective price | `abs(amount1) / abs(amount0)` from the Swap event, decimal adjusted, as an exact integer ratio, token1 per token0. |
| Reference price | The price implied by the previous Swap event in the same pool, from `sqrtPriceX96`. Exact for Uniswap V3. |
| Execution shortfall | Signed difference between the realized effective price and the reference price, in basis points, positive when the trader received a worse outcome. |
| Gross shortfall | Execution shortfall against the reference price. Contains the pool fee. |
| Excess shortfall | Gross shortfall minus the fee the pool actually charged. The headline signal. |
| Ordering effect | Shortfall against the block start reference, minus shortfall against the previous event reference. |
| Impact | Excess shortfall minus ordering effect. Contains own trade price impact and any residual effect. |
| Trader's output bound | The minimum output the trader asked for, carried in the router call as `amountOutMin`, `amountOutMinimum` or `minReturn`. |
| Headroom | The distance between the trader's output bound and the output the swap produced, in basis points of the realized output. |
| Notional floor | 100 US dollars, applied identically to every pool and venue, fixed before the final numbers were published. |
| Reporting thresholds | 1, 5, 10, 50 and 100 basis points, fixed before the final numbers were published, all always reported. |

# References

The full reference list, with the search that produced it and the limits
of that search, is in [`references.md`](references.md). Every source in it
was read from its publisher, from its arXiv record or from its own
published dataset on the date stated in that file, December 15, 2026 for
the first thirty and December 16, 2026 for the thirty-first. The
references are numbered `R1` to `R31` there, and this paper cites them by
that number.
