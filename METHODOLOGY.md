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
on at least one pool over one day, with the outputs diffed. Status: open.

A second implementation by the same author now exists, in
`validation/independent_m1.py`. It shares no code with the production
package: it derives the event topic with its own Keccak-256, decodes the
Swap events from its own decoder, computes the prices with exact rational
arithmetic where the production code uses hand written integer cross
multiplication, and reads the events back from the chain rather than
trusting the archive. Its result on the published window:

| Check | Result |
|---|---|
| Swap events re-read from the chain | 4,835 events, 0 field mismatches, 0 missing |
| Pool metadata re-read from the chain | 39 pools, 0 mismatches |
| Published statistics against the independent statistics | 0 differences |
| Published rows against the independent rows | 4,796 rows compared, 0 differences |

The published report is `data/validation/independent_m1.json`, and the test
suite runs the cross check on every push.

This is a weaker validation than an external one, and it is labelled that way
everywhere it appears. A second implementation by the same author catches
coding errors, stale artifacts and decoding errors. It cannot catch a
misconception that the author holds twice, because both implementations would
be wrong in the same direction and the diff would be clean. Only an external
reimplementation closes that gap, so the request for one stays open.

## 6. Known limitations, published not optional

| Limitation | Consequence |
|---|---|
| Public RPC has no archive state and no trace support | No counterfactual replay, no exact sandwich attribution, no historical quote reconstruction |
| Reference price assumes the pool price only changes on swaps | Ignores price changes not accompanied by a swap, which do not occur in Uniswap V3 |
| No private order flow visibility | Off-chain venues and pre transaction order flow are invisible |
| USD notional uses a public price source | Notional bucketing is approximate for volatile assets |
| Venue inference is inferred from the transaction target | A share of swaps cannot be attributed to a named venue |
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
