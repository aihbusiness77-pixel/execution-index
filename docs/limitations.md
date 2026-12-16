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
state. In the series reported on 2026-12-15 every one of the 174,030 swaps
carries the fee that was in force at its own block, and none of them falls
back on a nearby reading.

**What the project does.** The fee approximation is bounded rather than
assumed away. The excess shortfall is recomputed with every moving pool
charging its lowest observed fee, and then with every moving pool charging
its highest observed fee. The median moves by at most 0.1893 basis points.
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
2026-12-15, 1.441 percent of swaps have a recoverable order type.

**Why it is not a decoder limitation.** The project implements interface
decoders for every public router on the network, including the Uniswap V3
routers in both their flat and struct forms, the Uniswap Universal Router,
the 1inch routers and the Uniswap V2 style routers. For functions without
a published interface, it locates the bound empirically, discovers the
position on a fixed prefix of the series and validates it on the disjoint
sample that follows it. The coverage figure still stands at 1.441 percent.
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
2026-12-15, 85.434 percent of swaps are attributed to a registered
destination and 14.56 percent are not. Four hundred and eleven distinct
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
construction: seven pools, of which 609 swaps above ten thousand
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
and it grows with the chain rather than with the schedule: about 17.9 MB a
day compressed at the measured rate, which is about 128.0 bytes a record
and about 49.9 bytes a block of chain. A repository that cannot be cloned
is not a public dataset, so the storage is bounded by a rule that was
fixed before the measurement rather than after it.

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
and the measurement of its effect are in `DECISIONS.md` D27 and D31.

**The measurement is published with every snapshot.** The archive size,
the bytes a record costs, the rate the chain runs at, the growth a day,
the day the archive passes the threshold and the projected size at the
submission deadline are all in the dataset coverage section of the
snapshot. A reader who wants to know whether the series is still
clonable does not have to take the project's word for it: the numbers are
there, and they move every day.

**What the calldata is worth.** Over the archive as it stands, removing
the calldata from every record changes no published section: M3 recovers
the same 1,257 trader's bounds either way, and the medians are
identical. That was not true when the rule was fixed: one window had
been collected with a sparse checkout that did not carry the empirical
profiles, so its bounds had never been stored with its records, and the
recoverable count fell from 389 to 58 without the calldata. The window
was collected again and the difference is gone. What the calldata still
buys is the ability to apply a better decoder to an old window later,
which is a real cost and is paid knowingly.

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
number would be silently rounded by any conforming parser that maps
numbers to doubles, and a hundred thousand dollars in eighteen decimals
is well past the point where a double keeps every digit. Every integer
amount in the raw records and in the derived rows is therefore stored as
a decimal string, and the price ratios are computed with integer
arithmetic rather than by dividing floats.

**The exception, and how it was closed.** The policy was stated before the
implementation caught up with it: the collector wrote the integer
amounts as JSON numbers, and the windows collected before the change was
made on December 15, 2026 still held them that way. A reader in a
language whose JSON parser uses doubles would have lost the last digits
of the amounts in those windows. The collector writes them as strings
from December 15, 2026 onwards, the golden fixtures were converted, and
the reader accepts both forms, so the archive is one series rather than
two.

On December 15, 2026 the early windows were converted as well, by
`scripts/normalize_archive_amounts.py`. The conversion is lossless and
it is checked rather than asserted: every record is read as an integer,
the rewritten record is read again, and the two are compared field by
field before the window is put in place. The published measurement did
not move: the row table of the publication is byte identical before and
after the conversion, digest
`cec71910d076a8ad194e435fb22ccc155420b4327ca7ccc7392d18a7db853bed`.
Every archived window now holds the same fields in the same form, and
the archive costs 2,244 bytes more than it did, which is 0.01 percent.

**Why the amounts are integers in the first place.** The `Swap` event
carries `uint256` amounts. A JSON number that a parser maps to a double
loses the last digits of a value such as 1000000000000000000000, and the
reader would then compute a price that was never on chain. Storing the
amount as a decimal string removes the parser from the question. The
amounts in the row table are derived from the raw records and are
published in the same way.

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

## 13. The contract on a testnet is an attestation, not a deployment

**What it prevents.** The published index is written to Arbitrum Sepolia
and to the Robinhood Chain testnet, both at zero cost. It is not written
to Arbitrum One, because a mainnet deployment costs money and the
project has none, and because a contract on a testnet cannot be read as a
claim about the mainnet.

**What it affects.** The strength of the on-chain claim. A testnet
attestation says that the publication was made deliberately, that the
numbers in the contract are the published ones, and that the publisher is
one key. It does not make the measurement mainnet-native, and it is not
offered as if it did.

**What the project does.** It says so in the same place as the addresses:
the `Check` page names the network next to every contract and links to
its explorer, the README states the addresses and the method in the same
table, and the contract itself carries the method line and the digest of
the snapshot, so a reader can check the chain against the paper instead of
trusting either. Both deployments were read back from the chain after they
were written, and the headline and 113 pool buckets were compared with the
published ones.

**The cost, stated plainly.** A contract is a frozen copy of a
publication. It cannot be updated without a new publication, and a reader
who wants the latest has to look for the highest publication number. That
is the intent rather than a defect: the index is dated, and the date is
part of the claim.

## 14. The literature review is not systematic, and the novelty claim is narrow

**What it prevents.** The project cannot claim that it is the first
research on any of this. The review in `paper/references.md` found
closer work than the project had claimed: a per-swap cost measurement on
two Ethereum DEX pools with a decomposition into benign and adversarial
components, a comparison of gas-adjusted execution across layer two
chains including Arbitrum, a multi-year measurement of MEV on Arbitrum,
a large scale study of Arbitrum's Timeboost, an eighteen month
measurement of high frequency swapping on Arbitrum, and a published daily
index of Uniswap activity across networks that includes Arbitrum.

**Then it found a competitor, and that changed the text again.** On
December 16, 2026 a second pass at the grey literature found ClearTrace,
a commercial execution-quality product that publishes an open dataset
with a DOI, a dated and hashed scorecard per edition and a written
methodology, covering Ethereum, Base, Arbitrum and Optimism. For the
Uniswap DEX baseline on Arbitrum it reports a median absolute per-fill
gap of 14.62 basis points over 562,227 trades, sliced by aggregator and by
originating frontend. That is a live, published, larger and better
resourced version of the same idea on the same chain. The project does
not claim the question is new, does not claim to be the first
continuously published execution quality index on Arbitrum, and does not
present itself as the better version of somebody else's company. What it
claims is narrower and is checkable: per-swap rows rather than medians,
the fee separated on every row, the reference price reconstructed from
the chain rather than taken from an oracle, a method fixed before the
numbers existed, and the unattributable majority included. `DECISIONS.md`
D37 and D39 record the three withdrawn claims.

**The number the competitor publishes is not comparable, and the project
says so instead of waving at it.** The two published numbers, 5.38 basis
points here and 14.62 there, look like a disagreement about the market.
They are mostly a disagreement about what to measure a swap against.
`scripts/reference_sensitivity.py` runs the same swaps, over the same
published windows, against the pool's own price as of the start of the
minute the swap fell in, which is the idea behind an oracle reference:
the median absolute gap moves from 5.4100 to 8.5929 basis points, a shift
of 3.1829, against a median excess shortfall of 0.4634. The measurement
convention is worth roughly seven times the quantity being measured. The
remaining differences are named: the size and depth of the two
universes, the absence of a notional floor here, the different windows,
and the fact that the competitor's oracle is a market-wide price rather
than the pool's own price. The project does not claim to have reproduced
the competitor's number, because its universe, its window and its oracle
are not published at the level a reproduction would need.

**What it affects.** The novelty claim, which was narrowed to what the
literature supports and then narrowed again when the competitor was found.
The claim that survives is not a claim of priority: it is a set of
properties that can be checked against the competitor's own published
material, namely per-swap rows rather than medians, the disclosed fee
separated from the rest of the cost on every row, the reference price
reconstructed from the chain rather than taken from an oracle, a method
fixed before the numbers existed, and the unattributable majority included
rather than dropped. Three weaker claims that appeared in earlier drafts
were withdrawn, including "the first continuously published execution
quality index on Arbitrum", and `DECISIONS.md` D37 and D39 record the
corrections.

**What the project does.** It publishes the review with its search method
and, more importantly, with what the search did not cover: no systematic
review protocol, no survey of grey literature such as conference talks,
blog posts, exchange dashboards or protocol research notes, and English
language records only. The grey literature was searched once, with six
queries, on December 16, 2026, and it found one competitor, which was
then read end to end. It was not searched exhaustively. The likelihood
that another overlapping product or dataset exists and was not reached is
higher than it was before that pass, and a reviewer who finds one has
the standing to say so. The project would rather publish that gap than
imply a completeness it cannot claim.

## 15. The pre-trade estimate is an allowance from one publication window

**What it prevents.** The `Check` page cannot tell a trader what a trade
will cost right now. The quoted price is the pool mid left behind by the
last Swap event observed in the published collection windows, and the
execution allowance is the measured excess shortfall of the swaps that pool
executed at that notional size, in that window. It is a planning
allowance, not a quote and not a forecast.

**What it affects.** Every number on the page. The allowance does not move
until the next publication, a pool's fee can move with its tick, and the
distribution the allowance comes from is the distribution of the past, not
of the trade in front of the trader.

**What the project does.** It says so on the page: the estimate is labelled
an estimate everywhere it appears, the pool and the size bucket that the
allowance was measured in are named next to it, the sample count is shown,
and the fallback is stated when a pool has too few measured swaps at a size
and the market curve for that size is used instead. There is no modelled
price impact term beside the measured one, because a modelled term next to
a measured one is the one place where the project could contradict itself:
the constant-product allowance that the page carried until December 16,
2026 overstated the cost of a 10,000 US dollar swap in the deepest USDG
pool by a factor of 1,841 against the measured median gross shortfall of
the same swaps, and it was removed rather than defended. The audit that
re-derives that figure from the old page is `scripts/old_estimator_audit.py`.
The curves are in `data/derived/pool_buckets.json`, they are pinned to the
published windows, and `scripts/verify_pool_curves.py` regenerates them.
