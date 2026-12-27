# Methodology

This document is the pre-registration. It fixes the metric definitions, the
thresholds, the filters and the analysis procedures before the final numbers
exist. The commit hash of the pre-registration is recorded in
`docs/planning/FINDINGS.md`.

Any change to this document after that commit must be recorded in the change
log at the bottom, with the reason. The change log is not a formality. A
metric that moves after the results are known is a metric that was chosen to
move.

## 1. Scope of measurement

Arbitrum One, chain id 42161. Concentrated liquidity pools that emit the
Uniswap V3 style `Swap` event:

```
Swap(address,address,int256,int256,uint160,uint128,int24)
```

The tracked universe is frozen in `data/pools.json` and is selected by a
documented rule, not by its results. See `data/pools.json` for the inclusion
criteria, the selection timestamp and the on-chain metadata of every pool.

### 1.1 The questions this measurement answers

The metric set exists to answer three questions. They are stated here so
that a proposal, a paper or a collaborator can point at them without
reading the whole document.

| ID | Question | Answered by |
|---|---|---|
| RQ1 | What does a swap on Arbitrum One actually cost, beyond the fee the pool publishes, and how is that cost distributed across the flow? | M1, with the size curve of M2 |
| RQ2 | How much of the downside a trader accepts is visible to anyone other than the trader? | M3 |
| RQ3 | How much of the cost comes from the order of transactions inside a block, and does it differ across venues and trade sizes? | M4 and M5 |

The three questions were fixed with the metric set at the pre-registration
commit. This section restates them; it adds no definition, no threshold,
no filter and no published number, and it is recorded in the change log
below.

## 2. Definitions

For a Uniswap V3 style swap executed on Arbitrum:

| Term | Definition |
|---|---|
| Realized effective price | The effective price actually obtained by the swap, computed from the Swap event amounts, `abs(amount1) / abs(amount0)` adjusted for token decimals, expressed as token1 per token0. Computed with integer arithmetic as an exact rational, never as a float division of the raw values. |
| Reference price | The pool mid price immediately before the swap. Reconstructed as the price implied by the previous Swap event in the same pool. Exact for Uniswap V3, because the pool price only changes on swaps. |
| Block start reference price | The same quantity, taken at the last Swap event before the current block for that pool. |
| Execution shortfall | The difference between the realized effective price and the reference price, in basis points, signed so that positive means the trader received a worse outcome than the reference. |
| Gross shortfall | Execution shortfall against the reference price. It contains the pool fee. |
| Excess shortfall | Gross shortfall minus the pool's disclosed fee tier. It is the part of the cost that the published fee does not explain: price impact, adverse selection and any other effect. This is the headline execution quality signal. |
| Ordering effect | The portion of the execution shortfall attributable to price movement caused by earlier swaps in the same block, computed as shortfall against the block start reference minus shortfall against the previous event reference. |
| Impact | The residual: excess shortfall minus ordering effect. Contains own trade price impact and any residual effect. |
| Trader's output bound | The minimum output the trader asked for, carried in the router call as `amountOutMin`, `amountOutMinimum` or `minReturn`. |
| Headroom | The distance between the trader's output bound and the output the swap actually produced, expressed in basis points of the realized output. |
| Exact output order | An order that names the amount it wants to receive. It has no output bound; its protection is a maximum input. |

### 2.1 Fee handling

The Uniswap V3 Swap event reports amounts after the pool fee has been
retained, so the fee is already inside the realized effective price and is
never subtracted a second time. An earlier prototype subtracted the fee
again and produced negative shortfalls. That version is discarded.

The fee used to separate gross from excess shortfall is the fee the pool
actually charged, not a table. The fee is read on chain with `fee()` at
several points inside each collection window, and every swap is charged the
fee that was in force at its own block. The fee is expressed in parts per
million and is converted to basis points by dividing by one hundred, so a
nine parts per million tier contributes 0.09 basis points rather than zero.

Some protocols, including Camelot, SushiSwap V3 and Ramses, expose a
dynamic fee that can change inside a window. The collector records a fee
schedule per pool and flags every pool whose fee moved. Where the public
endpoint does not serve state old enough to read the fee at the swap's own
block, the nearest available reading is used and the segment is marked
`on_chain_nearest`. The effect of that approximation is bounded in section
5.4.

### 2.2 The notional floor

The headline metrics apply a minimum notional of **100 US dollars**.

The reason is arithmetic, not judgement. Below one hundred dollars the fee
is rounded to whole token units, and the rounding is a large fraction of the
traded amount. A swap that moves two units of an eight decimal token pays a
fee of one unit, which is a fifty percent effective fee rather than the
disclosed five basis points. Including such swaps measures integer rounding
and calls it execution quality.

The floor is applied identically to every pool and every venue. The
unfiltered distribution is published alongside the filtered one in every
snapshot, so the effect of the floor is visible rather than hidden.

## 3. Metric set

### M1: Execution shortfall distribution

Definition: for every swap in the tracked universe, the gross and the excess
shortfall in basis points against the reference price.

Output: count, median, p10, p90, p99, mean, min, max, and the share of swaps
worse than each threshold, for both the gross and the excess view, plus the
same distribution without the notional floor.

Pre-registered reporting thresholds: **1, 5, 10, 50 and 100 basis points**.
All five are always reported. No threshold is chosen after seeing results.

### M2: Shortfall by trade size

Definition: M1 bucketed by notional value in US dollars. Buckets: under 100,
100 to 1,000, 1,000 to 10,000, 10,000 to 100,000, above 100,000.

Purpose: produces the size curve, which is the input to `Check`. This is the
metric that turns the project from a report into a tool.

### M3: The trader's own protection

Definition: what can be recovered about the trader's output bound, and how
much downside that bound accepted.

A Uniswap V3 transaction reverts when the output falls below the trader's
own minimum. A successful trade therefore cannot violate its own bound, and
a count of "limit hits" would count nothing. The metric reports what is
actually observable:

1. **Coverage.** The share of swaps for which the order type and the bound
   could be recovered from the transaction calldata.
2. **Unprotected share.** The share of recovered orders that left the bound
   at zero, which means the trader accepted any outcome.
3. **Exact output share.** The share of recovered orders that named an exact
   output. Their protection sits on the input side, not the output side.
4. **Headroom.** The distribution, in basis points of the realized output, of
   the distance between the trader's bound and the output they received.
5. **Headroom exhausted.** The share of bounded swaps that received
   essentially the floor they set.
6. **Violated bounds.** The count of swaps that received less than their own
   bound, which would be impossible on a Uniswap V3 pool and therefore
   indicates a venue with different semantics.

Recovery uses two methods.

**Interface decoders**, where the function signature is known. The argument
layout follows from the signature. The Uniswap V3 router functions are the
important case: `exactInputSingle` carries the minimum at word six when
the call includes a deadline and at word five when it does not.

**Profile decoders**, where the function is not public. For those, the
position of the bound was located empirically. Every 32 byte word of the
calldata is tested against the output the swap actually produced. A
successful trade can never deliver less than the trader's own minimum, so
the true bound satisfies `candidate <= realized` in every sample. A position
is accepted only when it satisfies that constraint in at least 99 percent of
its non zero samples, when the ratio of realized output to candidate stays
between 0.5 and 20, which excludes deadlines, nonces and timestamps, and
when it is clearly better than the runner up.

The positions are discovered on the first half of the collected window and
checked on the second, disjoint half. The result of that check, the held-out
consistency rate, is published in `data/calldata_profiles.json` and in every
snapshot. A profile that does not hold on the held-out half is discarded.

Limit: coverage is reported explicitly and is never implied to be complete.
On Arbitrum One the majority of swap flow reaches the chain through private
executors and limit order contracts whose interfaces are not published, and
the bound is not recoverable for those. That is a finding, not an excuse.
The interface decoders are used only when the decoded call trades the pair
of the pool in question, and a profile decoder is used only when the
transaction produced a single swap, because otherwise the bound cannot be
attributed to one pool with confidence.

### M4: Ordering effect

Definition: as in section 2. Reported as a distribution over all swaps, and
separately as the share of swaps whose adverse ordering exceeded five basis
points.

Purpose: provides the adverse selection component of the shortfall without
claiming sandwich attribution.

Limit: without traces or archive state, the ordering effect cannot be
attributed to a specific attacker transaction. It is a proxy for intra-block
adverse selection, and the paper says so.

### M5: Per venue comparison

Definition: M1 grouped by the address the swap transaction called, mapped
through the venue registry in `execution_index/venue.py` and published as
`data/venues.json`.

Every registry entry records the contract code size read on chain and the
evidence for the label: a verified contract source, a protocol deployment
registry, or, where the operator is not public, the observed behaviour of
the contract. An address that cannot be attributed to a public protocol is
kept in the registry under an explicit label rather than dropped. Addresses
that are not in the registry are reported as `unlabeled_router` together
with the address, so the unclassified share of flow stays visible instead
of disappearing into a generic bucket.

Limit: venue classification is inferred from the transaction target address,
not from a declared field.

## 4. Reproducibility contract

1. `scripts/reproduce.sh` from a fresh clone regenerates every number in the
   README and the paper.
2. Output is byte identical for identical input. No timestamps inside metric
   tables.
3. Raw records carry the block number, transaction hash, log index and pool
   address, and the transaction calldata, so the calldata decoding can be
   redone without asking the chain again.
4. Collection gaps are recorded in snapshots as missing windows, never
   silently skipped.
5. Every figure in the paper is generated by a script referenced by
   filename.
6. The archive under `data/archive` is the database. The metrics, the
   snapshot and the figures are all rebuilt from the archive alone, with no
   network access, so a reader who clones the repository can reproduce the
   published numbers without asking the chain for anything.
7. The raw record is never rewritten. The trader's output bound is decoded
   when the dataset is read, so an improvement to the decoder changes the
   derived rows on the same block range and is visible as a diff, and the
   archive stays exactly as it was collected.
8. Every window records the block range that was asked for, and the
   snapshot publishes the ranges that were covered and the blocks that were
   missed. A window that could not be read completely is not published at
   all: the collection cycle fails, the collector state is not advanced,
   and the next cycle collects the same range again.
9. Every swap's fee tier is read on chain at the block of the swap itself.
   The archive state endpoint serves the history, so a window that was
   collected days ago is priced exactly rather than approximately.
10. A published snapshot is pinned to the windows it was computed from. The
    series keeps growing around it, so the check is against those windows
    and not against the whole archive, which would be a different
    measurement. The daily snapshot does not move the published derivation
    under `data/derived`, the figures, or the numbers the documents quote.
    Publishing a new set of numbers is a deliberate act.

## 5. Validation plan and results

### 5.1 Independent market sanity

The reconstructed reference price is compared against an independent public
quote for the same pair. Result: a reconstructed USDC/WETH mid of 1472.09
against an independent quote near 1477.

### 5.2 Structural invariants

- The ordering effect is exactly zero for a swap that is the first swap of
  its pool in its block.
- The excess shortfall equals the gross shortfall minus the pool fee, by
  construction.
- The first swap of each pool in a window has no reference and is excluded
  from the metrics rather than compared against an unrelated price.

### 5.3 Golden fixtures

Real blocks are captured into `data/fixtures/` with the raw log, the raw
transaction and the expected decoded values, and are replayed by CI on every
push. The test suite checks the decoder, the calldata decoder, the metric
implementation and the venue registry.

### 5.4 Fee sensitivity

For every pool whose fee moved inside the window, the excess shortfall is
recomputed with that pool charging its lowest observed fee and with it
charging its highest observed fee. The gap between the two results is the
uncertainty the fee approximation introduces, and it is published in every
snapshot.

### 5.5 Cross check

An independent implementation of M1 by a second person or a second language,
on at least one pool over one day, with the outputs diffed. Status: done on
December 26, 2026 by an external implementer in JavaScript (Node 26.13.0):
2,739 scored rows agree field by field with the spec and frozen CSV at
`ba9296a`; all summary statistics and threshold shares match (headline and
unfiltered; gross and excess). The task remains written down so that a
second independent implementation can be carried out rather than merely
requested. `docs/REPRODUCE-M1.md` states the metric as an executable
specification, and the repository holds the input, the expected output and
the rules: one pool, one block range, 2,740 rows of chain data, and the
expected per-swap and summary values. The package is built by
`scripts/make_repro_task.py` and checked by
`scripts/make_repro_task.py --verify`, which recomputes the expected
output from the committed input and compares it with the committed
expected output. A test carries a third implementation, written with
exact rational arithmetic and written differently from the production
code, and compares it against every row of the expected table.

The expected values are the values the production pipeline produces for
the same pool over the same range, so a disagreement is a disagreement
about the production pipeline.

A second implementation by the same author now exists, in
`validation/independent_m1.py`. It shares no code with the production
package: it derives the event topic with its own Keccak-256, decodes the
Swap events from its own decoder, computes the prices with exact rational
arithmetic where the production code uses hand written integer cross
multiplication, and reads the events back from the chain rather than
trusting the archive. Its result on the published series:

| Check | Result |
|---|---|
| Swap events re-read from the chain | 174,069 events, 0 field mismatches, 0 missing |
| Pool metadata re-read from the chain | 39 pools, 0 mismatches |
| Published statistics against the independent statistics | 0 differences |
| Published rows against the independent rows | 174,069 rows compared, 0 differences |

The published report is `data/validation/independent_m1.json`, and the test
suite runs the cross check on every push.

This is a weaker validation than an external one, and it is labelled that way
everywhere it appears. A second implementation by the same author catches
coding errors, stale artifacts and decoding errors. It cannot catch a
misconception that the author holds twice, because both implementations would
be wrong in the same direction and the diff would be clean. The external
reimplementation closed that gap on December 26, 2026; the result is
recorded in `docs/planning/FINDINGS.md` (F32) and decided in `DECISIONS.md`
(D50), including the one documentation defect it found and the project's
volunteer-only budget answer.

### 5.6 Reference price sensitivity

The metric is a difference between two prices, so the choice of the
reference price is part of the metric. The project fixes the reference
before the measurement, states it in every output, and publishes what
another choice would do to the same data.

`scripts/reference_sensitivity.py` runs the same swaps, over the same
published windows, with the same exact arithmetic, against two
constructions:

| Construction | What the reference is |
|---|---|
| The project's method | the price the previous swap in the same pool left behind |
| The oracle idea | the pool's own price as of the start of the minute the swap fell in, held still for the minute |

A minute is approximated as a fixed number of blocks, 120, 240 and 360,
which are about 30, 60 and 90 seconds on Arbitrum One. The three sizes
are reported so that the result does not depend on the approximation. The
oracle used here is the pool's own price, which is the most favourable
version of a stale reference available: it is the true price of that
pair, where a market-wide time weighted price would also carry the
dispersion of the wider market.

On the Uniswap v3 pools at or above the 100 US dollar floor:

| Reference | Swaps | Median signed | Median absolute |
|---|---|---|---|
| The previous swap in the same pool | 89,380 | 5.4100 | 5.4100 |
| The pool price at the start of a 120 block minute | 89,363 | 7.3583 | 7.6856 |
| The pool price at the start of a 240 block minute | 89,341 | 7.9255 | 8.5929 |
| The pool price at the start of a 360 block minute | 89,336 | 8.3225 | 9.3534 |

The choice of reference moves the median absolute gap by 3.1829 basis
points, against a median excess shortfall of 0.4634: the convention is
worth roughly seven times the quantity being measured. The analysis is
dated and pinned to the windows it was written against, it is written to
`data/derived/reference_sensitivity.json`, and the test suite regenerates
it and compares it, so the numbers quoted in the paper cannot drift away
from the data.

This is an addition to the method, not a change to it. No metric
definition, threshold, filter or fee treatment changed, and no published
number moved. The analysis exists because the closest published
competitor measures against an oracle and publishes the median of the
absolute gap, and a reader is entitled to know how much of the difference
between two published numbers is the construction rather than the market.
`DECISIONS.md` D39 records the decision.

### 5.7 The USDG benchmark

The buildathon prizes are paid in USDG, and a token the project claims to
measure has to be measured by the same rule as every other token. The USDG
pools are therefore selected by the USDG token address on Arbitrum One,
`0x004b506865409877c9fa29bfb1eba929984b9bbc`, rather than by a name in a
list, so the selection cannot drift with a renaming.

`scripts/usdg_benchmark.py` runs the same reference price, the same fee
treatment, the same exact arithmetic and the same pre-registered buckets
over the published windows, on those pools only:

| Pool | Fee tier in the window | Headline swaps | Median gross | Median excess | p90 excess | p99 excess |
|---|---|---|---|---|---|---|
| USDG / USDC, Camelot V3 | 9 to 12 ppm | 470 | 0.0938 bps | 0.0038 bps | 0.0326 | 0.1627 |
| USDG / ARB, Camelot V3 | 1,373 to 2,582 ppm | 364 | 20.2130 bps | 4.5301 bps | 12.5086 | 27.0898 |
| Both pools | | 834 | 0.1211 bps | 0.0251 bps | 7.4259 | 19.605 |

The two pools differ by a factor of 1,192 in the median excess shortfall,
for the same stablecoin, on the same chain, in the same window. Not one of
the 470 swaps in the deep pool cost more than one basis point beyond the
fee the pool published; in the thin pool 96.154% did.

The analysis is dated and pinned to the windows it was written against, it
is written to `data/derived/usdg_benchmark.json`, and
`scripts/verify_usdg_benchmark.py` regenerates it and compares it, so the
numbers quoted in the README, the paper, the page and the deck cannot
drift away from the data.

This is an addition to the method, not a change to it. No metric
definition, threshold, filter or fee treatment changed, and no published
number moved. `DECISIONS.md` D45 records the decision.

### 5.8 The measured size curves the pre-trade estimate uses

The `Check` page estimates the cost of a trade. An estimate that carries a
modelled term beside a measured one is not an estimate the project can
defend, so the page uses measured curves only.

`scripts/pool_buckets.py` measures, for every pool and every pre-registered
size bucket, the same excess shortfall the headline index measures, over
the published windows. Its market buckets are the published M2 buckets and
its market headline is the published M1 distribution, which is how the
measurement loop is checked against the pipeline. The page uses the curve
of the selected pool at the selected size when that curve holds at least 30
measured swaps, the market curve for the same size otherwise, and the
published market headline as the last fallback. It states which curve it
used and how many swaps that curve holds.

The analysis is pinned to the published windows and written to
`data/derived/pool_buckets.json`;
`scripts/verify_pool_curves.py` regenerates it and compares it.

This is an addition to the method, not a change to it. No metric
definition, threshold, filter or fee treatment changed, and no published
number moved. `DECISIONS.md` D46 records the decision.

### 5.9 The full-archive independent audit

The published numbers come out of one pipeline. A pipeline that is wrong is
wrong consistently, and a test suite that calls the same functions cannot
see it. `validation/independent_audit.py` re-derives every published number
from the committed archive with an implementation that shares no code with
the production package: the price reconstruction, the rounding, the
percentile rule, the bucket boundaries and the notional computation are
written a second time, and the prices and the shortfalls are exact
rationals where the production code uses hand written integer cross
multiplication.

| Check | Result |
|---|---|
| Swaps re-measured from the committed archive | 174,030, against 174,030 published |
| Coverage | 39 pools, 166,726 distinct transactions, 114,125 headline swaps, 59,905 below the floor |
| M1, gross and excess, with the threshold shares | Every published figure matches |
| M2, the five size buckets | Every published figure matches |
| The published row table, row by row | 174,030 rows compared, 0 differences, the worst gap 0.00e+00 basis points |
| The release asset | 13,065,348 bytes, SHA-256 `cec71910d076a8ad194e435fb22ccc155420b4327ca7ccc7392d18a7db853bed` |
| The USDG benchmark, both pools, both selections | Every published figure matches |
| The measured size curves, the market headline, the market buckets and the 38 pool curves | Every published figure matches |

174 comparisons pass. The run takes about half a minute and it is part of
`scripts/reproduce.sh`, and the continuous integration runner runs it on
every push.

The published row table is a release asset rather than a committed file, so
a fresh clone does not have it. The audit then skips the row by row
comparison, says that it skipped it, and checks everything else; the
continuous integration runner downloads the asset first and requires it.

The same caveat as in section 5.5 applies, and it applies for the same
reason: both implementations were written by the same author, so an
error of understanding would appear in both and the diff would be clean.
This audit catches a coding error, a stale artifact and a decoding error
over the whole archive rather than over one pool. It does not close the gap
that only an external implementation closes, and the request for one stays
open.

### 5.10 The M3 cross check

M3 is the trader's own protection, and its published block is arithmetic
over the decoded bound columns of the row table: how many swaps carry a
recovered order, how many of those set no bound, how many bounds were
validated or invalid, how much headroom was left, and how many bounds were
exhausted. `validation/independent_m3.py` recounts all of it with its own
code: its own counting, exact rational headroom instead of the pipeline's
floating point steps, its own nearest-rank percentile and its own rounding,
and it compares the result with the published M3 block field by field.

| Check | Result |
|---|---|
| Recovered orders | 1,645 of 114,125 headline swaps, 1.441% coverage |
| Exact output orders | 42, 2.553% of the recovered |
| No bound set | 346, 21.033% of the recovered |
| Bounded swaps | 1,257, of which 1,255 validated and 2 invalid |
| Violated bounds | 0 |
| Headroom exhausted | 872, 69.482% of the validated |
| The headroom distribution | n, median, p10, p90, p99, mean, min and max all match |
| The excess shortfall of the exhausted swaps | n, median, p10, p90, p99, mean, min and max all match |

29 comparisons pass. The count identity is checked as well: the recovered
orders partition into the unset bounds, the negative bounds, the bounded
swaps, the exact-output orders and the orders with no bound argument, and
the bounded swaps split into validated and invalid.

What it cannot catch is the decoder that recovers the bound from the router
calldata: this check starts from the decoded columns, as the published page
does. It catches a wrong aggregation, a wrong filter, a wrong percentile or
a wrong rounding, and it does not catch a wrong decoding. The decoder's own
evidence is elsewhere: no successful swap violated its own bound, which is
what a decoder that mixed up the arguments would produce.

### 5.11 The M4 attribution

M4 reports the intra-block ordering effect as the difference of two
shortfalls, the block-start shortfall minus the pre-swap shortfall. That
difference reads as if the cost were additive, but the shortfalls are
multiplicative. With `g` the swap's own shortfall and `p` the price move from
the block start to the pre-swap mid, both signed in basis point units, the
exact identity is

    block shortfall = g + p + g * p / 10,000

with the sign of the direction on the product. The published proxy drops the
third term. `scripts/m4_attribution.py` computes all three terms
independently in exact rational arithmetic and checks the identity as a
rational for every swap.

| Check | Result |
|---|---|
| Headline swaps decomposed | 114,125 |
| The exact identity | 0 errors, the residual is zero as a rational |
| The replayed proxy against the published M4 block | Every field matches: n, median, p10, p90, p99, mean, min, max |
| Swaps first in their block | 93,660, so the ordering effect is zero by construction for them |
| The interaction term, p99 | 0.0025 basis points |
| The interaction term, largest magnitude | 47,842.32 basis points, in the extreme tail where both factors are extreme |
| Swaps with an interaction above 0.1 basis points | 0.029% |
| Swaps with an interaction above 1 basis point | 0.001% |
| The interaction as a share of the ordering proxy, median | 0.05%, p99 0.32% |

The reading is that the additive interpretation of M4 is justified: the
dropped term is negligible for almost every swap, and the handful of extreme
values come from swaps where both the own shortfall and the ordering move
are already extreme. The published M4 number does not move, and the
analysis is pinned to the windows of its publication like the others.

## 6. Known limitations, published not optional

| Limitation | Consequence |
|---|---|
| Public RPC has no archive state and no trace support | No counterfactual replay, no exact sandwich attribution, no historical quote reconstruction |
| Reference price assumes the pool price only changes on swaps | Ignores price changes not accompanied by a swap, which do not occur in Uniswap V3. Section 5.6 measures what a different reference would do to the headline number |
| No private order flow visibility | Off-chain venues and pre transaction order flow are invisible |
| USD notional uses a public price source | Notional bucketing is approximate for volatile assets |
| Venue inference is inferred from the transaction target | A share of swaps cannot be attributed to a named venue |
| The pre-trade estimate uses the curves of one publication window | The allowance does not move until the next publication, and the quoted price is a snapshot mid rather than a live quote. Section 5.8 states the fallback rule |
| Most Arbitrum swap flow uses unpublished private executors | The trader's own bound is not recoverable for the majority of swaps, which bounds the reach of M3 |
| Collection starts in December 2026 | The dataset does not cover historical periods, so seasonal or regime effects are not visible |

## 7. Change log after pre-registration

| Date | Change | Reason |
|---|---|---|
| 2026-12-14 | Initial pre-registration | Method, thresholds, filters and the notional floor fixed before the final numbers exist |
| 2026-12-14 | M3 redefined from a count of limit hits to the trader's own protection | A Uniswap V3 transaction reverts when the output falls below the trader's own minimum, so a successful trade can never violate its own bound and a hit count would always have been zero. The earlier draft of this definition is kept in `docs/planning/METHODOLOGY.md` |
| 2026-12-14 | The shortfall is rounded once, at the end, instead of being truncated to three decimal places before it was used | A floor division truncated every shortfall downwards by up to 0.001 basis points, and it pushed one swap of 3,323 across the one basis point threshold. The defect was found by the second implementation in `validation/`, and it is a defect in the arithmetic, not in the definition: no metric definition, threshold, filter or fee treatment changed |
| 2026-12-15 | The reproducibility contract was extended: the archive is the database, the raw record is never rewritten, and the gaps in the collection series are computed and published | The continuous collection was about to start, and the architecture as it stood would have published a snapshot of the last window only, would have lost the series every cycle, and would have had to rewrite the archive whenever the decoder improved. The contract is strengthened, not relaxed: the metrics, the thresholds and the filters are untouched, and the published numbers for the published window are identical before and after the change |
| 2026-12-15 | The fee tier is read through an endpoint that serves the archive, and the archive is compressed with LZMA | The public endpoints serve state for only the last few thousand blocks, so the fee of a window collected a day ago could only be approximated. The fee is now read at the block of the swap itself, for every swap. The compression change moves no bytes of data: the records are identical before and after, and the published numbers for the published window are identical |
| 2026-12-15 | The metrics are computed by a streaming reader instead of one that holds the whole series in memory | The series is collected every ten minutes and it grows without bound. The earlier implementation held every swap and every derived row in memory, which cost about 2.6 kilobytes per swap and made a series of ten million swaps impossible to compute on a free runner. The reader now holds one collection window and a fixed set of columns. No metric definition, threshold, filter, fee treatment or published number changed: every section of the published summary is byte identical before and after, and the order of the rows in the published table follows the chain instead of the pools, which is a display order and not a measurement |
| 2026-12-15 | The position of the trader's bound is discovered on a fixed prefix of the series and validated on the sample that follows it, and a profile that does not hold on that sample is discarded | The profiles were previously derived from the whole dataset, so they changed every time the series grew, which changed the way a trader's bound was decoded and therefore the published numbers. The sample is now the first transactions of the series in block order, which never change. Two profiles were added and two were discarded; the published numbers moved and were republished |
| 2026-12-15 | The first collection window was collected again with the endpoint that serves archive state, and the publication covers the whole collection series rather than the first window | The first window carried 898 fee readings taken at the nearest available block. The same block range was collected again with every fee read at the swap's own block, and the archive keeps both collections with the later one winning, so the improvement is visible in the record. Publishing the series rather than one window is a choice about what the published artifact is: the index over everything collected so far, not over one early sample |
| 2026-12-15 | The published row table is compressed and attached to a release, and the published snapshot carries its digest | The series grows by about a hundred thousand rows a day. Committed, the row table would add roughly sixty megabytes to every publication and the history would keep every version. The table is rebuilt from the archive by one command, and the digest in the snapshot lets a reader check the file they downloaded. The archive itself stays in the repository, and no metric definition, threshold, filter, fee treatment or published number changed |
| 2026-12-15 | The collection run dispatches the next one, the schedule becomes a backstop, and the window bound is raised to 50,000 blocks | GitHub delays scheduled workflows when the platform is busy, and the series was measured with gaps of more than an hour. The window bound is set well above the roughly 8,000 blocks that the chain advances in ten minutes, so that a cycle that is missed is covered by the next one. This changes when the measurement is taken, not what it measures: the gaps that the earlier schedule left are published as gaps, and the bound closes them |
| 2026-12-15 | The threshold shares are counted on the exact values rather than on the published values | The published value of a shortfall is rounded once, to four decimal places, and the threshold shares were derived from those rounded values. A swap whose exact excess is 1.00004 basis points is worse than one basis point, and its published value of 1.0 is not. The comparison is now made on the exact rational value, which is what the definition says, and the published share is the share of the exact measurement. The change moves the share of swaps worse than one basis point from 22.507 percent to 22.509 percent over 114,125 headline swaps, because three swaps sit within half of the last published digit of the threshold. No definition, threshold, filter or fee treatment changed |
| 2026-12-15 | The archived windows collected before December 15 were converted so that every integer amount is a decimal string | The collector wrote the amounts as JSON numbers until the policy in D32 was implemented, so the early windows held two forms of the same field and a reader whose parser maps numbers to doubles would lose the last digits of the amounts in them. The conversion is lossless and it is checked rather than asserted: every record is read as an integer, the rewritten record is read again, and the two are compared field by field before the window is put in place. The published measurement did not move: the row table of the publication is byte identical before and after, with the same SHA-256, and the archive costs 2,244 bytes more, which is 0.01 percent. No definition, threshold, filter, fee treatment or published number changed |
| 2026-12-15 | Section 1.1 states the three research questions the metric set answers | The questions were already fixed with the metric set at the pre-registration commit and are implied by the paper's opening, but they were never written down in one place. A collaborator, a proposal or a judge should not have to infer them from five metric definitions. The section restates them and points at the metric that answers each one. No definition, threshold, filter, fee treatment or published number changed, and the pre-registration commit and its tag are unchanged |
| 2026-12-16 | Section 5.6 publishes the reference price sensitivity, as a dated analysis pinned to the published windows | The closest published competitor measures against a minute oracle and publishes the median of the absolute per-fill gap, and a reader is entitled to know how much of the difference between two published numbers is the construction rather than the market. The same swaps, over the same windows, with the same arithmetic, were measured against the pool's own price at the start of the minute: the median absolute gap moves from 5.4100 to 8.5929 basis points, against a median excess shortfall of 0.4634. The analysis is an addition and it is pinned, so a later publication cannot move it. No metric definition, threshold, filter, fee treatment or published number changed: the publication `2026-12-15T095811Z` is the same artifact with the same digest |
| 2026-12-16 | The figures state the span of the measurement window instead of the date the file was generated | The subtitle of every figure carried the generation timestamp of the summary, so a figure regenerated on a later day produced different bytes for exactly the same measurement, which is the opposite of what the reproducibility contract says. The label is now derived from the collection windows the measurement covers, and it reads 2026-12-14 to 2026-12-15. The three figures were regenerated and every number printed on them is unchanged |
| 2026-12-16 | Section 5.7 publishes the USDG benchmark, as a dated analysis pinned to the published windows | The buildathon prizes are paid in USDG and the judging criteria give extra consideration to projects that integrate it, and a token that the project claims to measure has to be measured by the same rule as every other token. The pools are found by the USDG token address rather than by name, and the same reference price, fee treatment, exact arithmetic and pre-registered buckets are used: 834 headline USDG swaps, with a median excess shortfall of 0.0038 basis points in USDG/USDC against 4.5301 in USDG/ARB. The analysis is an addition and it is pinned. No metric definition, threshold, filter, fee treatment or published number changed: the publication `2026-12-15T095811Z` is the same artifact with the same digest |
| 2026-12-16 | The pre-trade estimate is rebuilt on measured curves, and the constant product size impact term is removed | The page estimated the cost of a trade as the fee, plus a constant-product planning allowance, plus a published excess percentile, and the allowance was never checked against the measurement it sat next to. In the deepest USDG pool it overstated the cost of a 10,000 US dollar trade by a factor of 1,841 against the measured median gross shortfall of the same swaps, and 12,812 against the measured median excess; the same formula was live on the ten pools the page listed, where it put the cost of that trade in USDC/USDT at 241.747 basis points against a measured median excess of 0.0653. The estimate now uses the pool's fee and the measured excess shortfall of that pool at that notional size, over the committed archive, with the fallbacks and the sample counts stated on the page. No metric definition, threshold, filter, fee treatment or published number changed: the publication `2026-12-15T095811Z` is the same artifact with the same digest, and the market buckets of the new file are the published M2 buckets while its headline is the published M1 distribution. The audit of the removed term is `scripts/old_estimator_audit.py` |
| 2026-12-16 | The tail statement on the first figure is computed from the published shares, and the median ordering effect on the third figure is read from the published summary | The first figure said that no swap reached the fifty or the hundred basis point threshold. It was a hand written sentence and it was wrong: thirteen headline swaps were worse than fifty basis points and three were worse than a hundred. The chart now states the published shares, 0.011 percent and 0.003 percent, and the median ordering effect on the third figure is read from the summary instead of being typed in. A number typed by hand into a chart is a number that goes stale without anybody noticing, and the test suite now refuses one. No metric definition, threshold, filter, fee treatment or published number changed: the publication `2026-12-15T095811Z` is the same artifact with the same digest |
| 2026-12-16 | Section 5.9 publishes the full-archive independent audit, as a validation that runs on every push | Every published number comes out of one pipeline, and a pipeline that is wrong is wrong consistently. `validation/independent_audit.py` re-derives all of them from the committed archive with code that shares nothing with the production package, and compares all 174,030 published rows one by one: 174 comparisons pass and the worst difference in a row is zero. This is a validation and not a change to the method. No metric definition, threshold, filter, fee treatment or published number changed: the publication `2026-12-15T095811Z` is the same artifact with the same digest |
| 2026-12-21 | Section 5.10 publishes the M3 cross check, as a validation that runs on every push | M3 was the one published block the independent audit did not cover. `validation/independent_m3.py` recounts it from the decoded columns of the row table with its own counting, exact rational headroom, nearest-rank percentile and rounding, and all 29 published values match, including the partition identity of the 1,645 recovered orders. It does not reimplement the decoder, and it says so. This is a validation and not a change to the method. No metric definition, threshold, filter, fee treatment or published number changed: the publication `2026-12-15T095811Z` is the same artifact with the same digest |
| 2026-12-21 | Section 5.11 publishes the M4 attribution, as a dated analysis pinned to the published windows | M4 reports the ordering effect as the difference of two shortfalls, which reads as additive while the shortfalls are multiplicative. The exact decomposition into own shortfall, pure ordering and interaction is computed for all 114,125 headline swaps, the identity is checked as a rational with 0 errors, and the interaction term is negligible: p99 of 0.0025 basis points against an ordering p99 of 7.37. The replay of the proxy matches the published M4 block field for field, so the analysis also confirms what M4 says. The analysis is an addition and it is pinned. No metric definition, threshold, filter, fee treatment or published number changed: the publication `2026-12-15T095811Z` is the same artifact with the same digest |

The second row is recorded because it happened before this commit, not
after it. The draft in `docs/planning/METHODOLOGY.md` defined M3 as a count
of swaps that landed on the trader's minimum. That definition was wrong,
and it was corrected while the prototype was still being built, before any
window was published. It is recorded here rather than quietly dropped
because a reader comparing the two documents should be able to see what
changed and why.

The third row is recorded for the same reason. The definitions did not
move. The arithmetic that implements them was corrected, the published
numbers were recomputed from the same archive with the corrected
arithmetic, and the figures in the README, the paper, the snapshot and the
Check page were updated to match. The largest published change is the share
of swaps worse than one basis point, which moves from 98.556 percent to
98.586 percent because one swap of 3,323 sat within a thousandth of a basis
point of the threshold. Every other published figure moves only in the
fourth decimal place. The pre-registration commit and its tag are unchanged,
and the reader can verify the size of the change by diffing the snapshot
before and after it.

The fourth row changes the plumbing, not the measurement. The published
window of 4,835 records produces byte identical metric tables before and
after the change, which the test suite checks on every push. What changed
is that the dataset can now be read as a series: the archive is the
durable copy, the live window is merged with it, the bound is decoded when
the dataset is read rather than written into the raw record, and the
snapshot publishes the block ranges that were covered and the blocks that
were missed.

The fifth row changes where the data comes from, not what is measured. The
fee of every swap is now read on chain at the block of the swap itself,
rather than at the nearest block the endpoint would serve. The published
window of 4,835 records was collected before that change, and its fee
provenance is still what it was: 3,898 swaps with the fee read on chain
and 898 with the nearest available reading. The windows collected after
the change have every fee read on chain, and the published coverage
reports the provenance of every window, so the reader can see which is
which. The archive was compressed with LZMA at the same time; the records
are byte identical after decompression, and the published numbers for the
published window are identical before and after.

The sixth row changes how the measurement is carried out, not what is
measured. The series is collected every ten minutes, and it was growing
faster than the computation could hold: the earlier implementation kept
every swap and every derived row in memory, which cost about 2.6
kilobytes per swap, so a series of ten million swaps would have needed
about 26 gigabytes and the daily snapshot job would have failed. The
reader now holds one collection window and a fixed set of columns, and
the rows are written to the published table while the series is read. The
published window of 4,835 records produces byte identical metric tables
before and after, which the test suite checks on every push, and
`scripts/verify_published.py` rebuilds the published summary from the
archive and compares it section by section. The one visible difference is
the order of the rows in the published table, which now follows the chain
rather than the pools. No metric definition, threshold, filter, fee
treatment or published number changed.

The seventh row does change the published numbers, and they were
republished rather than quietly patched. The bound profiles used to be
derived from everything collected so far, so each new window could change
the way a trader's bound was decoded. That is a live method, not a
pre-registered one, and it made the published M3 numbers depend on when
the reader looked. The profiles are now derived from the first 12,000
transactions of the series in block order and checked against the next
12,000, a prefix that does not change as the series grows. Three profiles
survive that check: `0x755f317c` at word five, `0x69f5bb69` at word three
and `0xa026383e` at word six. Two candidates were discarded, one because
the held-out sample reached a different conclusion and one because the
function did not appear in it at all, and the discarded profiles are
published beside the surviving ones in `data/calldata_profiles.json`. M3
coverage moves from 1.144 percent to 1.973 percent over that publication.
No definition, threshold or filter changed; what changed is how much of the
bound is recoverable, and the number now does not move under the reader's
feet. The current publication covers the whole series and its headline
coverage is 1.441 percent, which is the figure the README, the paper, the
deck and the page carry; the two numbers are different populations, and
the diff between the publications is published beside them.

The eighth row changes what the published artifact covers. The first
window was collected again over the same block range with the endpoint
that serves archive state, so every fee in it is read at the block of the
swap itself rather than at the nearest available block. The archive keeps
both collections, the later one wins, and the reader can see which
collection a record came from. The publication then covers the whole
collection series rather than the first window, because the published
artifact should be the index over everything collected so far. The
published numbers therefore moved, the README, the paper, the deck, the
figures and the Check page were updated to match, and the diff between the
two publications is published with them. The independent implementation
re-read all 25,924 events from the chain and reproduced the published
statistics and the published rows with no differences.

The ninth row changes where the artefacts live, and the tenth changes
when the measurement is taken. Neither changes what is measured, and
neither moved a published number. The row table is compressed and
attached to a release, because the series grows by about a hundred
thousand rows a day and committing the table would add hundreds of
megabytes to the repository's history for a file that the archive rebuilds
in one command. The published snapshot carries the digest and the size of
the table, so the file a reader downloads can be checked against the
numbers they read.

The collection now dispatches its own next run and the schedule is the
backstop, because GitHub delays scheduled workflows when the platform is
busy and the series was measured with gaps of more than an hour. The
window bound was raised to 50,000 blocks, which is well above the roughly
8,000 blocks that the chain advances in ten minutes, so that a cycle that
is missed is covered by the next one instead of becoming a hole in the
series. The gaps that the earlier schedule left are published as gaps in
the coverage section of every snapshot; the new schedule closes them.

The storage rule that comes with this was fixed in advance and is
recorded in `DECISIONS.md` D27: when the archive passes 500 megabytes,
the transaction calldata is dropped from the windows collected after that
date, because the decoded trader's bound is already stored with every
record and the calldata can be fetched from the chain by transaction hash.
The rule is a threshold decided before the measurement, not a choice made
after seeing a result.

The last row is about the comparison rather than the measurement. A
shortfall is published rounded to four decimal places, and the threshold
shares were derived from those rounded values. That is a rounding applied
before a comparison, and it puts a few swaps on the wrong side of a
threshold: a swap whose exact excess is 1.00004 basis points is worse than
one basis point, and its published value of 1.0 is not. The comparison is
now made on the exact rational value, which is the value the definition
talks about, and the published share is the share of the exact
measurement. Over the 114,125 headline swaps of the current publication,
three swaps sit within half of the last published digit of the one basis
point threshold, and the share moves from 22.507 percent to 22.509
percent. The second implementation in `validation/`, which compares with
exact rational arithmetic and no rounding at all, found the difference,
and the published number now agrees with it. Nothing else moved: no
definition, no threshold, no filter, no fee treatment, and no other
published figure.
