# Limitations

Every limitation here is a property of the method or of the environment,
not of the data. Each one states what it prevents and what the project does
about it. The point of this document is that a reader should be able to
predict which of the published numbers a limitation could affect.

The pre-registration in `METHODOLOGY.md` section 6 carries the short
version. This document is the long one.

## 1. Public endpoints have no archive state and no traces

**What it prevents.** The measurement cannot reconstruct the pool state at
an arbitrary historical block, cannot replay a transaction against a
counterfactual state, and cannot attribute an intra-block price movement to
a specific transaction.

**What it affects.** M4, the ordering effect, is a proxy for intra-block
adverse selection rather than an attribution. A swap that follows a large
adversarial swap in its block looks exactly like a swap that follows a
large ordinary swap. The paper says so, and the metric is named for what
it measures rather than for what it is suspected of.

It also affects the fee reads. The collector reads `fee()` on chain at
several points inside each window, from an endpoint that serves archive
state. In the series reported on 2026-12-15 every one of the 25,885 swaps
carries the fee that was in force at its own block, and none of them falls
back on a nearby reading.

**What the project does.** The fee approximation is bounded rather than
assumed away. The excess shortfall is recomputed with every moving pool
charging its lowest observed fee, and then with every moving pool charging
its highest observed fee. The median moves by at most 0.1777 basis points.
The bound is published in every snapshot.

## 2. The reference price assumes the pool price only changes on swaps

**What it prevents.** The reconstruction would be wrong for a pool whose
price can move without a swap.

**What it affects.** Nothing in the tracked universe. The Uniswap V3 style
`Swap` event is emitted on every price change, and the universe contains
only pools that emit it. The reconstruction is exact, not approximate.

**The boundary case.** The first swap of each pool in a collection window
has no previous swap to reference. It is excluded from the metrics rather
than compared against an unrelated price. This is why the headline count
is smaller than the collected count.

## 3. The trader's own bound is mostly not recoverable

**What it prevents.** M3 cannot say what protection the great majority of
traders set, because the information is not public.

**What it affects.** The reach of M3, entirely. In the series reported on
2026-12-15, 1.973 percent of swaps have a recoverable order type.

**Why it is not a decoder limitation.** The project implements interface
decoders for every public router on the network, including the Uniswap V3
routers in both their flat and struct forms, the Uniswap Universal Router,
the 1inch routers and the Uniswap V2 style routers. For functions without
a published interface, it locates the bound empirically, discovers the
position on a fixed prefix of the series and validates it on the disjoint
sample that follows it. The coverage figure still stands at 1.973 percent.
The absence of the bound is a property of the market.

**What the project does.** It publishes the coverage figure as the headline
of M3 rather than as a footnote, and it reports the unlabelled share of
flow in the same way.

## 4. The profile decoder is a measurement technique, not a proof

**What it prevents.** The decoder cannot certify that a located argument
position is the trader's minimum output. It can only show that the
position behaves like one across a sample.

**How it is controlled.** Three conditions must hold at once: the
candidate is consistent with the outcome in at least 99 percent of its non
zero samples; the ratio of realized output to candidate stays between 0.5
and 20, which excludes deadlines, nonces and timestamps; and the position
clearly beats the runner up. The positions are then discovered on a fixed
prefix of the series and checked on the disjoint sample that follows it,
and the held-out consistency rate is published in
`data/calldata_profiles.json`. A profile that does not hold on the
held-out sample is discarded, and the discarded profiles are published
beside the surviving ones.

**The mistake this control prevented.** An earlier version of the analysis
omitted the magnitude band and classified five deadlines as slippage
bounds, because a timestamp is smaller than any token amount and therefore
satisfies the consistency test in every sample. The control is in the code
because the mistake was made.

**What the project does.** It applies a profile only to transactions that
produced a single swap, and it does not decode the Universal Router's multi
hop paths, where the minimum applies to the output of the whole path and
cannot be attributed to one pool.

## 5. Venue classification is inferred from the transaction target

**What it prevents.** A swap cannot be attributed to a venue when the
destination is not a published router, and a destination that forwards to
another router hides the venue that actually executed.

**What it affects.** M5's named rows. In the series reported on
2026-12-15, 84.427 percent of swaps are attributed to a registered
destination and 15.573 percent are not. One hundred and thirty distinct
unregistered destinations are observed; the twenty five largest are
published by address in every snapshot, with the function selectors they
carry.

**What the project does.** It keeps addresses whose operator is not public
in the registry under an explicit label rather than dropping them, because
their share of the flow is part of the result. Every registry entry records
the contract code size read on chain and the evidence for the label.

## 6. USD notional uses a public price source

**What it prevents.** Size buckets are approximate for volatile assets, and
a token with no quote cannot be bucketed at all.

**What it affects.** M2's bucketing. In the series reported on 2026-12-15,
no swap was excluded for lack of a price. That number is published in
every snapshot, so the gap is visible when it appears.

**What the project does.** It refreshes prices at collection time and
records the price used in each raw record.

## 7. The universe is 47 pools selected by volume

**What it prevents.** The index is not a measurement of all of Arbitrum. It
is a measurement of a stated, frozen set of concentrated liquidity pools.

**What it affects.** Every number. The selection rule is published in
`data/pools.json`, including the candidate counts and the counts that were
kept, and the universe is frozen so that a later change in volume cannot be
mistaken for a change in execution quality.

**The deliberate omission.** The tail group exists because execution
quality is expected to degrade there, and a benchmark that only covers the
head of the market is not a benchmark of the market. It is small by
construction: seven pools, of which thirteen swaps above ten thousand
dollars were observed in the reported window.

## 8. One window, starting in December 2026

**What it prevents.** The project cannot show seasonal effects, regime
effects, or the behaviour of the market under stress.

**What it affects.** The generalisation of every result. The window
reported in the paper is a bootstrap that establishes the method and the
first numbers.

**What the project does.** The collector runs on a schedule and the
snapshots accumulate. The purpose of the continuous series is to make the
later windows comparable to this one.

## 9. The repository is the database, and the database grows

**What it prevents.** The archive holds every swap in every covered block,
and it grows with the chain rather than with the schedule: about 12.9 MB a
day compressed at the measured rate. A repository that cannot be cloned is
not a public dataset, so the storage is bounded by a rule that was fixed
before the measurement rather than after it.

**What it affects.** The published row table is attached to a release
rather than committed, because the series grows by about a hundred
thousand rows a day. The published snapshot carries the digest and the
size of the table, so the file a reader downloads can be checked against
the numbers the snapshot states. The archive itself stays in the
repository.

**The rule.** When the archive passes 500 megabytes, the transaction
calldata is dropped from the windows collected after that date. The
decoded trader's bound is already stored with every record, and the
calldata can be fetched from the chain by transaction hash, so the
measurement survives. The cost is that an improved decoder cannot be
applied to those windows without fetching their calldata again. The rule
and the measurement of its effect are in `DECISIONS.md` D27.

## 10. The fee is never subtracted twice, but the gross view is not a counterfactual

**What it prevents.** The gross shortfall is not "the cost without the
fee". It is the total cost against the reference price. The excess
shortfall is not a pure price impact measure either: it contains price
impact, adverse selection, rounding and any other effect, less the fee.

**What it affects.** The interpretation of both views. The decomposition
in this project is gross, excess, ordering and the residual impact, and the
residual is not further decomposed because the remaining components cannot
be separated without traces.

**What the project does.** It publishes the components separately and does
not name them more precisely than they are.

## 11. Amounts are stored as decimal strings, and the arithmetic is exact

**What it prevents.** Nothing, but it is worth stating because it is a
deliberate cost.

**The cost.** JSON has no integer type. A `uint256` written as a JSON
number would be silently rounded by any conforming parser. Every integer
amount in the raw records and in the derived rows is therefore stored as a
decimal string, and the price ratios are computed with integer arithmetic
rather than by dividing floats.

## 12. The project has one author and no independent reimplementation

**What it prevents.** The results have not been checked by a second
implementation.

**What it affects.** Confidence in the metric implementation, not in the
raw data. The raw data is a direct read of the chain and carries enough
information to be checked independently.

**What the project does.** It publishes golden fixtures captured from real
blocks with their raw logs and raw transactions, so that a second
implementation can be diffed against it without re-deriving the fixture
format. An independent reimplementation of M1 on one pool over one day is
the highest value contribution the project asks for, and it is listed as
open in `METHODOLOGY.md` and in `CONTRIBUTING.md`.
