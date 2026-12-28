<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="media/brand/execution-index-lockup-dark.png">
    <img src="media/brand/execution-index-lockup-light.png" alt="Execution Index" width="560">
  </picture>
</p>

# Execution Index

**Quoted price vs realized price, measured.**

Execution Index is an execution quality index for Arbitrum: a public,
reproducible measurement of what a swap actually costs, beyond the fee the
pool publishes. It measures the distribution, not a marketing number, and it
publishes the method before the results.

The product view is called **Check**: a pre-trade tool that shows what a
given trade is likely to cost, in basis points, before it is signed.

Repository: <https://github.com/aihbusiness77-pixel/execution-index>
Dataset: [`data/archive/`](data/archive) · Method: [`METHODOLOGY.md`](METHODOLOGY.md)
· Latest snapshot: [`snapshots/`](snapshots) · Paper: [`paper/index.md`](paper/index.md)

## For a judge, in one minute

1. **Try the tool**: <https://aihbusiness77-pixel.github.io/execution-index/>.
   Pick `USDG → USDC`, a trade size of 10,000, and the median profile, then
   run the estimate. Change the size or the percentile and watch the numbers
   move, or try `USDC → WETH`, where two pools of the same pair are compared
   side by side. Then pick `USDG → ARB` and see the same token cost far more
   in a thin pool. No account, no key, no gas.
2. **Check a claim**: <https://aihbusiness77-pixel.github.io/execution-index/proof.html>
   carries the digest of the publication, the address of the contract that
   attests it on chain, and the two commands that re-derive it.
3. **Reproduce it**:
   ```bash
   git clone https://github.com/aihbusiness77-pixel/execution-index.git
   cd execution-index
   bash scripts/reproduce.sh
   ```
   Python 3.11, no packages, no API key, no network access.

The rest of this file is the evidence for the claims above, in the order they
were established.

---

## 1. Problem

A swap trader on Arbitrum sees a quoted price, a fee tier, and a slippage
setting. None of those is a measurement of what the trade will cost.

The quoted price is a snapshot of a pool's mid before the trade. The trade
itself moves that pool. Between the quote and the fill, other swaps in the
same block may have moved the price. The trader receives an effective price
that is different from the quote, and the difference is not attributable to
the fee, because the fee is disclosed and the difference is not.

The consequences are practical. A trader cannot tell whether a 30 basis
point move was their own size, the market, or a sandwich. A protocol team
cannot tell whether its router is routing well. A market maker cannot tell
whether its quotes are competitive with the pools it hedges against.

## 2. Gap

Public execution data on Arbitrum is abundant and mostly unusable for this
question:

- **Price trackers** report the spot price and the volume. They do not
  report what individual executions cost.
- **Pool explorers** show the Swap event. They do not reconstruct the
  reference price that the swap was measured against.
- **Aggregator APIs** quote a route. They do not publish the realised
  outcome of the routes they quote.
- **Sandwich studies** exist, but they are event studies of specific
  incidents, not a continuous index over ordinary flow.

Published research is close on some of this. Adams and colleagues measured
what trading on a DEX costs, decomposed slippage into benign and
adversarial components, and compared gas-adjusted execution across layer
two chains; a public daily index of Uniswap activity covers Arbitrum as
well.

And there is a closer prior work than the literature: ClearTrace, a
commercial execution-quality product, publishes medians per aggregator
and per frontend on Ethereum, Base, Arbitrum and Optimism, with a DOI, a
dated and hashed scorecard per edition and a written methodology. It is
good work, it covers Arbitrum, and this project does not claim the
question is new. The review in [`paper/references.md`](paper/references.md)
states what each of them measured and what they did not, including the
four things that separate this project from that product: every swap is
published as a row rather than a median, the fee the pool charged is
separated from the rest of the cost on every row, the reference price is
reconstructed from the chain rather than taken from an oracle, and the
method was fixed before the numbers existed.

What is missing is the boring middle: a continuously published, public,
reproducible measurement of ordinary swap execution over a defined
universe, with the fee separated from the rest of the cost, the method
fixed in advance, and the result readable by the person about to trade.

## 3. Contribution

Execution Index contributes four things.

**A measurement.** An execution quality index over a frozen pool universe on
Arbitrum One, covering several thousand swaps per collection window and
growing continuously, with five metrics: the shortfall distribution, the
size curve, the trader's own protection, the intra-block ordering effect,
and the venue comparison.

**A method that is pre-registered.** Definitions, thresholds, filters and
the fee treatment are fixed in `METHODOLOGY.md` and committed before the
final numbers exist, with the commit hash recorded in the repository.

**Data with provenance.** Every raw record carries the block number, the
transaction hash, the log index, the pool address and the transaction
calldata. Anyone can rebuild the dataset from a public Arbitrum endpoint
with no paid service and no private data.

**A tool.** Check turns the published size curve into a pre-trade estimate,
with no backend, no account and no custody.

## 4. Method

For each swap in the tracked universe:

1. **Reference price.** The mid price immediately before the swap, taken from
   the `sqrtPriceX96` of the previous Swap event in the same pool. This is
   exact for Uniswap V3, because the pool price only changes on swaps. It
   costs one chain read and no archive state.
2. **Realized effective price.** The price the swap actually obtained, from
   the Swap event amounts, computed as an exact integer ratio.
3. **Gross shortfall.** The difference between the two, in basis points.
   It contains the pool fee.
4. **Excess shortfall.** Gross shortfall minus the fee the pool actually
   charged. This is the headline signal: the cost the published fee does
   not explain.
5. **Fee.** Read on chain with `fee()` at several points inside every
   collection window, charged per swap at the fee in force at that swap's
   own block. Dynamic fee protocols are handled per block, and every pool
   whose fee moved inside the window is flagged.
6. **Ordering effect.** The shortfall measured against the last swap before
   the current block, minus the shortfall against the previous event. This
   separates intra-block adverse selection from the trade's own impact.
7. **Trader's bound.** The minimum output the trader asked for, recovered
   from the transaction calldata, and checked for consistency against the
   output the swap actually produced.

The full definitions, the thresholds and the change log are in
[`METHODOLOGY.md`](METHODOLOGY.md).

### The reference price is worth more than the metric

The choice of reference price decides the headline number, and the project
measures that rather than asserting it. Running the same swaps against the
pool's own price as of the start of the minute they happened in, which is
the idea behind an oracle reference, instead of against the previous swap
in the pool, on the Uniswap v3 pools at or above the 100 US dollar floor:

| Reference | Median gross | Median absolute gap |
|---|---|---|
| The previous swap in the same pool | 5.4100 bps | 5.4100 bps |
| The pool price at the start of a 240 block minute | 7.9255 bps | 8.5929 bps |

Holding the data fixed and changing only the reference moves the number by
3.1829 basis points. The median excess shortfall the project exists to
measure is 0.4634 basis points. The convention is worth about seven times
the quantity being measured, which is the argument for stating the
reference, fixing it before the measurement and publishing the
sensitivity. The command is `python scripts/reference_sensitivity.py`, it
needs no network access, and it is pinned to the published windows.

## 5. Data and provenance

| Item | Value |
|---|---|
| Network | Arbitrum One, chain id 42161 |
| Pool universe | 47 pools, frozen in `data/pools.json` |
| Protocols covered | Uniswap V3, Camelot, SushiSwap V3, Ramses |
| Selection rule | Top 40 by 24 hour volume, plus 7 low volume pools above a liquidity floor |
| Raw format | NDJSON, one file per collection window, compressed with LZMA, append only |
| Raw record fields | block, transaction hash, log index, pool, token amounts, decimals, fee, fee provenance, sqrt price, tick, transaction destination, transaction calldata, venue class, trader bound, USD price |
| Integer amounts | Stored as decimal strings, never as JSON numbers. The windows collected before December 15, 2026 hold them as numbers, and the reader accepts both |
| Collection | Public JSON-RPC only, no paid indexer, no API key |
| Fixtures | Real blocks in `data/fixtures/`, replayed by CI on every push |

Every number in this repository can be regenerated from a public Arbitrum
endpoint. The collector is append only: it never deletes and never rewrites
history, and it records the block range it covered.

### Where the data lives

| Artefact | Where it is | Why |
|---|---|---|
| The raw archive, one compressed window per collection cycle | `data/archive/`, in the repository | The repository is the database. A fresh checkout rebuilds every published number from it. |
| The archive index | `data/archive/index.json` | A description of the archive: one line per window, with its block range, record count and size. It is rebuilt from the archive by the daily snapshot job. |
| The published numbers | `data/derived/summary.json` and `snapshots/published/` | The snapshot is the citable artefact, and it is pinned to the windows it was computed from. |
| The row table, one row per swap | Attached to the release [`data-2026-12-15T095811Z`](https://github.com/aihbusiness77-pixel/execution-index/releases/tag/data-2026-12-15T095811Z), as `swaps.csv.xz` | It is about 75 bytes a row compressed and the series grows by about a hundred thousand rows a day, so committing it would add hundreds of megabytes to every publication. It is regenerated from the archive by one command, and the published snapshot carries its SHA-256, so a reader can check the file they downloaded against the numbers they read. Every publication has its own release, and a release is never overwritten. |

The archive grows at about 17.9 MB a day at the current rate. The rule for
what happens when it gets large was fixed in advance and is published in
[`DECISIONS.md`](DECISIONS.md): if the archive passes 500 MB, the
transaction calldata is dropped from the windows collected after that
date, because the decoded trader's bound is already stored with every
record and the calldata can be fetched from the chain by transaction hash.
Nothing else about the record changes, and the rule is not a choice made
after seeing a result.

## 6. Metrics and definitions

Full definitions and the pre-registration are in
[`METHODOLOGY.md`](METHODOLOGY.md).

| Metric | Question it answers | Pre-registered thresholds |
|---|---|---|
| M1 | What did the swap cost, against the price that was quoted? | 1, 5, 10, 50, 100 bps |
| M2 | How does the cost grow with the size of the trade? | Buckets: 100, 1k, 10k, 100k USD |
| M3 | How much downside did the trader's own order accept? | Coverage, unprotected share, headroom |
| M4 | How much of the cost came from other swaps in the same block? | Share above 5 bps |
| M5 | Does the route matter, and which venues are opaque? | Full distribution by venue |

The thresholds were fixed before the final numbers existed and are never
chosen after seeing results. All five are always reported.

## 7. Results

The numbers in this document are from the
[2026-12-15T095811Z published snapshot](snapshots/published/2026-12-15T095811Z.md). It is the whole collection
series so far: 43 windows, 439,124 blocks of Arbitrum One, and no missing
blocks. The collection runs on a schedule and a dated snapshot is written
every day, so newer ones are in [`snapshots/`](snapshots); each carries a
diff against the one before it, and the coverage section of each one says
which blocks were measured and which were missed. Publishing is a
deliberate act: the published derivation under `data/derived` stays pinned
to the windows it was computed from while the series grows around it.

Every publication has a label, which is the date of the publication and,
when one day carries more than one publication, the time of the second and
of the ones after it. The label is the name of the snapshot, the tag of
the release that carries the row table, and the string this document
quotes, so every publication keeps its own row table and its own digest.

Snapshot date 2026-12-15. Blocks 533063508 to 533502551 on Arbitrum One.
Full snapshot: [`snapshots/published/2026-12-15T095811Z.md`](snapshots/published/2026-12-15T095811Z.md).
Machine readable: [`snapshots/published/2026-12-15T095811Z.json`](snapshots/published/2026-12-15T095811Z.json).
The diff against the publication before it:
[`2026-12-15T095811Z.diff.md`](snapshots/published/2026-12-15T095811Z.diff.md).

### Coverage

| Field | Value |
|---|---|
| Swaps collected | 174,030 |
| Swaps in headline metrics, notional at or above 100 USD | 114,125 |
| Swaps below the notional floor | 59,905 |
| Pools with swaps in the window | 39 |
| Distinct transactions | 166,726 |
| Fee read on chain at the swap's own block | 174,030 swaps |
| Fee taken from the nearest available reading | 0 swaps |
| Blocks covered by the series | 439,124 |
| Missing blocks | 0 |

Every fee in the published window is read on chain at the block of the
swap itself. There is no nearest-reading approximation left in the
headline, and the fee sensitivity table below is a bound on the pools
whose fee moves inside the window rather than on an unread fee.

### M1: execution shortfall

| View | n | median | p90 | p99 | max |
|---|---|---|---|---|---|
| Gross, including the pool fee | 114,125 | 5.3804 bps | 6.6602 | 32.988 | 53385.7357 |
| Excess beyond the disclosed fee | 114,125 | 0.4634 bps | 1.7922 | 7.0071 | 53380.7357 |

| Threshold | Gross worse than | Excess worse than |
|---|---|---|
| 1 bps | 99.588% | 22.509% |
| 5 bps | 85.741% | 1.942% |
| 10 bps | 4.818% | 0.469% |
| 50 bps | 0.084% | 0.011% |
| 100 bps | 0.004% | 0.003% |

Without the notional floor the excess median is 0.5665 bps and the p90 is
2.6016 bps, with a maximum of 460710178.8361 bps caused by dust swaps whose fee
is rounded to whole token units. The floor removes them from the headline
numbers and the unfiltered distribution is published beside it.

The median gross shortfall of 5.3804 bps is almost exactly the 5 bps fee of
the dominant pool tier, which carries 74.41% of the headline swaps. Once
that fee is removed, the median excess is 0.4634 bps. The distribution is
the finding, not the median: one swap in four costs more than one basis
point beyond the published fee, and one in fifty costs more than five.

![The share of swaps whose excess shortfall is worse than a given number of basis points, for the 114,125 headline swaps, on a logarithmic share axis. The pre-registered thresholds are marked on the curve.](paper/figures/figure_1_excess_shortfall_distribution.svg)

*Figure 1. The tail of the cost, beyond the disclosed fee. The share axis is
logarithmic, because the pre-registered thresholds are two orders of
magnitude apart. Generated by `scripts/figures.py` from the published row
table.*

### M2: shortfall by notional size

| Bucket | Swaps | Median excess bps | p90 excess bps | p99 excess bps | Max excess bps |
|---|---|---|---|---|---|
| under 100 USD | 59,905 | 0.9291 | 3.1298 | 6.3728 | 460710178.8361 |
| 100 to 1,000 USD | 94,953 | 0.4531 | 1.8212 | 7.1053 | 128.4183 |
| 1,000 to 10,000 USD | 18,563 | 0.4983 | 1.5841 | 4.9627 | 69.7511 |
| 10,000 to 100,000 USD | 593 | 0.8038 | 5.1368 | 12.3621 | 23.2659 |
| over 100,000 USD | 16 | 0.0716 | 3427.746 | 53380.7357 | 53380.7357 |

The size curve is flatter than the market expects. Between one hundred and
ten thousand dollars the median excess shortfall barely moves, which means
the cost of an ordinary trade on Arbitrum is dominated by the fee and by
residual effects rather than by the trade's own size. The tail is what
carries the risk: the maximum excess shortfall in the 100 to 1,000 dollar
bucket is 128.4183 bps, which is more than the median trade pays in total.

![The median, p90 and p99 excess shortfall in basis points for three notional size buckets.](paper/figures/figure_2_excess_shortfall_by_size.svg)

*Figure 2. The size curve. The median is flat across the buckets that hold
ordinary trades; the tail is not. Generated by `scripts/figures.py` from the
published summary.*

### M3: the trader's own protection

| Field | Value |
|---|---|
| Swaps with a recoverable order type | 1,645 of 114,125, 1.441% |
| Swaps with no recoverable bound | 112,480 |
| Of the recovered orders, the share that left the bound unset | 21.033% |
| Of the recovered orders, the share that named an exact output | 2.553% |
| Bounded swaps | 1,257, 76.413% of recovered orders |
| Bounds inconsistent with the realized output | 2 |
| Bounds violated by the outcome | 0 |
| Headroom above the trader's bound | median 0.001 bps, p90 29.7325, p99 495.9634 |
| Swaps that used all of their headroom | 872 of 1,255, 69.482% |
| Excess shortfall of the exhausted swaps | median 0.9012 bps, p90 3.2463, p99 9.5828 |

Two results, and the second is the more useful one.

First, a successful Uniswap V3 trade can never violate its own bound,
because the transaction reverts if the output falls below it. A count of
"slippage limit hits" would therefore always be zero. What is measurable is
how much downside the order accepted.

Second, and this is the finding: **the trader's own bound is not
recoverable for 98.6% of swaps on Arbitrum One.** The flow is dominated by
private executors, limit order contracts and adapters whose interfaces are
not published. Of the orders whose bound can be recovered, a fifth left it
unset, meaning they accepted any outcome. Of those that did set it, 69%
received essentially the floor they asked for: the headroom above the
trader's own minimum had a median of 0.001 basis points. Traders who
protect themselves on Arbitrum One do not accept a tolerance. They name a
minimum at almost exactly the price they expect, and they get it.

Almost no recovered order named an exact output amount, so the protection
on this network sits on the output side, in the form of a minimum, rather
than on the input side.

### M4: intra-block ordering effect

| Field | Value |
|---|---|
| Ordering effect | median 0.000 bps, p90 0.8159, p99 7.3623, max 115.8147 |
| Share of swaps with adverse ordering above 5 bps | 1.75% |
| Excess impact, excluding ordering | median 0.3922 bps |

Intra-block ordering is a small part of the total on this universe. It is
not zero and it is not harmless, but the median swap is not competing with
another swap in its own block.

![The share of swaps whose adverse intra-block ordering effect is worse than a given number of basis points, for the 114,125 headline swaps, on a logarithmic share axis.](paper/figures/figure_3_ordering_effect.svg)

*Figure 3. The tail of the ordering effect. The ordering effect is a proxy
for intra-block adverse selection, not an attribution. Generated by
`scripts/figures.py` from the published row table.*

### M5: execution by venue

| Field | Value |
|---|---|
| Distinct transaction destinations | 428 |
| Share attributed to a registered venue | 85.434% |
| Share attributed to an unregistered destination | 14.56% |
| Distinct unregistered destinations | 411 |

The shape of the routing layer is the finding here, not the performance of
any single venue. The flow is dominated by contracts whose operators are
not public: an unidentified direct execution contract carries 50,721 swaps,
an unidentified swap proxy 21,042, and an unidentified Uniswap V3 adapter
7,084. The named public routers carry very little of this window's flow:
Uniswap V3 SwapRouter02 appears 519 times and the Universal Router 111.

Every entry in the registry carries its contract code size read on chain
and the evidence for its label: a verified contract source, a protocol
deployment registry, or, where the operator is not public, the observed
behaviour of the contract. Addresses that could not be attributed to a
public protocol are kept in the registry under an explicit label rather
than dropped, because their share of the flow is part of the result.
Addresses that are not in the registry at all are reported as
`unlabeled_router` with the address attached, and the largest of them are
tabulated in the snapshot.

### Fee sensitivity

Six pools changed their fee inside the window. Recomputing the excess
shortfall with every moving pool charging its lowest observed fee, and then
with every moving pool charging its highest observed fee, moves the median
excess shortfall by +0.1311 and -0.1893 basis points. The fee movement does
not materially affect the headline numbers.

### The USDG benchmark

USDG is Paxos's Global Dollar, and it is the unit the buildathon prizes are
paid in. The same measurement, run on the two USDG pools of the frozen
universe, shows what the same stablecoin costs in two different venues.

The pools are found by the USDG token address on Arbitrum One
(`0x004b506865409877c9fa29bfb1eba929984b9bbc`), not by a name in a list, so
the selection cannot drift with a renaming. In the published windows USDG
traded 1,672 times; 834 of those swaps are at or above the 100 US dollar
notional floor, which is 0.731% of the 114,125 headline swaps.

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

That is the point of the benchmark. Choosing the pool is the decision the
trader actually makes, and the index makes the price of that decision
measurable instead of leaving it to a quote screen. The numbers come from
`data/derived/usdg_benchmark.json`, measured with the same method, the same
fee treatment and the same arithmetic as the headline index, and pinned to
the published collection windows so a later publication cannot move them
under the reader's feet.

```bash
python scripts/usdg_benchmark.py            # rebuild the benchmark
python scripts/verify_usdg_benchmark.py     # check the committed file reproduces
```

### Validation

The metric is implemented twice, in `validation/independent_m1.py`. The second
implementation shares no code with the production package: it derives the
event topic with its own Keccak-256, decodes the Swap events with its own
decoder, computes the prices with exact rational arithmetic where the
production code uses hand written integer cross multiplication, and reads
the events back from the chain rather than trusting the archive.

| Check | Result |
|---|---|
| Swap events re-read from the chain | 174,069 events, 0 field mismatches, 0 missing |
| Pool metadata re-read from the chain | 39 pools, 0 mismatches |
| Published statistics against the independent statistics | 0 differences |
| Published rows against the independent rows | 174,069 rows, 0 differences |

The cross check earned its place, twice. It found a floor division that
truncated every shortfall downwards by up to 0.001 basis points, before the
sign was applied, and that pushed one swap of 3,323 across the one basis
point threshold. The share of swaps worse than one basis point moved from
98.556% to 98.586% when the arithmetic was corrected. It later found that
the threshold shares were counted on the published, rounded values rather
than on the exact ones, so that a swap whose exact excess was 1.00004 basis
points sat on the wrong side of the threshold; the share now moves from
22.507% to 22.509%. No definition, threshold, filter or fee treatment
changed in either case; the change log in
[`METHODOLOGY.md`](METHODOLOGY.md) section 7 records both.

The second implementation was written by the same author, and it is labelled
that way everywhere. It catches coding errors, stale artifacts and decoding
errors. It cannot catch a misconception held twice. An external
reimplementation is still the most valuable contribution the project asks
for, and [`CONTRIBUTING.md`](CONTRIBUTING.md) says how to do it.

A second validation covers the whole archive rather than one pool.
`validation/independent_audit.py` re-derives every published number from
the committed archive with its own arithmetic and its own statistics, and
compares the result with every published artifact, including all 174,030
rows of the published row table, one row at a time.

| Check | Result |
|---|---|
| Swaps re-measured from the committed archive | 174,030, against 174,030 published |
| M1 with the threshold shares, M2, the USDG benchmark, the size curves | Every published figure matches |
| The published row table, row by row | 174,030 rows, 0 differences, the worst gap 0.00e+00 bps |
| The release asset | 13,065,348 bytes, the published SHA-256 |
| Comparisons in one run | 174, all pass |

It runs in about half a minute, as the eighth step of
`scripts/reproduce.sh` and on every push in the continuous integration
runner. The same caveat applies: the author wrote both, so it catches a
coding error, a stale artifact and a decoding error, and it does not catch
a misconception held twice.

M3 gets the same treatment in `validation/independent_m3.py`. It recounts
the trader's protection block from the decoded columns of the row table
with its own counting, its own exact rational headroom and its own
percentile rule, and compares all 29 published values. It does not
reimplement the decoder that recovers the bound from the calldata, and it
says so: a wrong decoding is invisible to it. What it catches is a wrong
aggregation, a wrong filter or a wrong rounding.

## 8. Reproduction

```bash
git clone https://github.com/aihbusiness77-pixel/execution-index.git
cd execution-index
bash scripts/reproduce.sh
```

That rebuilds every published number from the committed archive, offline,
and checks it against the published summary. It needs Python 3.11 and
nothing else: no packages, no API keys, no paid services, no gas. It runs
ten checks, two of which re-derive published numbers with implementations
that share no code with the production package.

To do the same against the live chain, collecting a fresh window as well:

```bash
bash scripts/reproduce.sh --collect 20000
```

The pipeline collects from a public Arbitrum endpoint, locates the trader's
bound arguments, computes the metrics over the whole series, draws the
figures and writes a dated snapshot.

The archive under `data/archive` is the database. The metrics, the snapshot
and the figures are all rebuilt from it, so a reader who clones the
repository reproduces the published numbers without asking the chain for
anything. A fresh collection measures a different, later part of the chain,
so it is not expected to match the published snapshot.

To run the test suite and replay the fixtures:

```bash
python -m unittest discover -s tests -v
```

The suite is offline. It replays golden fixtures captured from real
Arbitrum blocks, checks every number quoted in this README and in the paper
against the published summary, checks that the values shown by the Check
page are the published values rather than stale copies, and checks that the
figures on disk are exactly what the figure script produces.

To reproduce the reference price sensitivity, the dated analysis that says
how much of the headline number is the choice of reference rather than the
execution:

```bash
python scripts/reference_sensitivity.py
```

It runs over the committed archive, offline, against the windows it was
pinned to, and writes `data/derived/reference_sensitivity.json`. The test
suite regenerates it and compares it, so the numbers quoted above and in
section 5.9 of the paper cannot drift away from the data. To check it
without writing anything:

```bash
python scripts/verify_reference_sensitivity.py
```

The one command above, `bash scripts/reproduce.sh`, runs that check with
the rest: the published numbers from the archive, the golden fixtures, the
external reproduction task, the sensitivity analysis, the USDG benchmark and
the measured size curves the `Check` page estimates from. Both of the last
two have the same shape: they are rebuilt into a temporary directory and
compared with the committed file, so a check that overwrites the artifact
it verifies cannot pass.

```bash
python scripts/verify_usdg_benchmark.py
python scripts/verify_pool_curves.py
```

### Reproduce the metric yourself

The project asks for one contribution more than any other: an
implementation of M1 written by somebody else, whose output is diffed
against ours. That request is now a task with an input, an expected
output and every precision rule written down:

```bash
python scripts/make_repro_task.py --verify
```

The task is one pool over one block range on Arbitrum One: 2,740 rows of
chain data in `data/repro/`, the expected per-swap output, and the
expected summary. The specification is
[`docs/REPRODUCE-M1.md`](docs/REPRODUCE-M1.md), and the task is open as
[issue 1](https://github.com/aihbusiness77-pixel/execution-index/issues/1).
A pull request whose diff is not zero is worth more than one whose diff
is zero: a disagreement is a defect in this repository's method or
arithmetic, and the smallest one is worth more than the largest.

## 9. Architecture

```
execution_index/
  rpc.py         JSON-RPC client, retries, endpoint rotation, batched calls
  keccak.py      Keccak-256, so selectors are derived and never guessed
  decode.py      Swap event decoding, prices and shortfall arithmetic
  calldata.py    Router calldata decoding, ABI and empirical profiles
  fees.py        Per-collection fee schedules from on-chain reads
  pools.py       Pool universe construction and on-chain pool metadata
  venue.py       Venue registry with the evidence for each label
  metrics.py     M1 to M5, the thresholds and the filters
  dataset.py     The collected dataset: the live window plus the archive
  collector.py   Raw NDJSON collection
  snapshot.py    Dated snapshot, machine readable output and diffs
scripts/         collect, compute, profiles, re-decode, fixtures, figures, pipeline,
                 the external reproduction task, the reference price sensitivity
                 and the scripted testnet deployment
tests/           the offline test suite, including the golden fixtures
validation/      a second implementation of M1, used as a cross check, and a
                 full-archive audit that re-derives every published number
app/             Check, a static page with no backend
data/            frozen universe, raw records, derived tables, fixtures,
                 the frozen external reproduction task and the deployment record
snapshots/       dated published snapshots
paper/           the paper source, its generated figures and its references
contracts/       the published contract, its source and the committed artifact
```

Design constraints that shaped it:

- **Standard library only.** A measurement that needs a paid dependency to
  run is a measurement fewer people will check.
- **Derive, never guess.** Every function selector is computed with the
  project's own Keccak-256 implementation and asserted in the test suite.
- **Unknown means unknown.** An address that cannot be identified is
  reported as unidentified. A limit that cannot be decoded is reported as
  uncovered. The coverage figure is the headline, not a footnote.
- **Append only.** The collector never deletes and never rewrites history.
  The archive is append only, and the raw record is never rewritten: the
  trader's bound is decoded when the dataset is read, so an improvement to
  the decoder changes the derived rows on the same block range instead of
  changing the evidence.

## 10. The collection cycle

Two workflows run, and neither needs a secret.

| Workflow | When | What it does |
|---|---|---|
| Collect | every 10 minutes, and again on demand | Reads a fresh window from the public endpoint, archives it, commits it, and dispatches the next run |
| Snapshot | every day at 05:17 UTC | Rebuilds the profiles, recomputes the metrics over the whole series, redraws the figures, publishes a dated snapshot |

The schedule alone was not enough. GitHub delays scheduled workflows when
the platform is busy, and the series was measured with gaps of more than an
hour between windows. So every collection run now dispatches the next one,
and the schedule is the backstop that restarts the chain if it breaks. A
dispatch made with the repository token does create a new run, which is
the exception the platform documents.

The collector state is committed with the archive. The collection runner is
a fresh checkout every time, so without that state every window would
start from the head of the chain and leave a gap behind it. The windows
overlap on purpose: a cycle that was missed is collected again rather than
skipped, and a window that could not be read completely is not published at
all. The bound of 50,000 blocks per cycle is set well above the roughly
8,000 blocks that the chain advances in ten minutes, so that a cycle that
is missed is covered by the next one instead of becoming a hole.

Every window records the block range that was asked for. The snapshot
publishes the ranges that were covered and the blocks that were missed, so
a gap in the series is visible rather than implied.

Every swap's fee tier is read on chain at the block of the swap itself.
The public Arbitrum endpoints serve state for only the last few thousand
blocks, so the fee reads go through an endpoint that serves the archive.
The consequence is that the fee of a window collected days ago is still
exact, including for the pools whose fee tier moves.

The archive is compressed with LZMA rather than gzip. On the collected data
it is about a third smaller, and the archive grows by several megabytes a
day.

Every snapshot publishes what the archive costs and what it will cost: the
bytes it holds, the records it holds, the bytes a block of chain costs, the
rate the chain runs at, the day the archive passes the pre-registered
threshold and the projected size at the submission deadline. The rate is
measured from the chain, and the collector records the head of the chain
and its timestamp in every window, so the archive measures the rate on its
own.

The archive has a storage rule that was fixed before the measurement rather
than after it: when the archive passes 500 megabytes, the transaction
calldata is dropped from the windows collected after that date. The decoded
trader's bound is already stored with every record, and the calldata can be
fetched from the chain by transaction hash, so the measurement survives. The
collector applies the rule itself, on the day the threshold is reached, and
each window records whether it kept its calldata.

The archive index is not committed by every collection cycle. It describes
the archive and it grows with every window, so rewriting it every ten
minutes would add a copy of it to the history every ten minutes. The daily
snapshot job rebuilds it from the archive and commits it once a day.

The snapshot is the citable artifact. Each dated snapshot carries the
metric tables, the block range, the coverage and the limitations, and each
one carries a diff against the previous snapshot.

A published snapshot is pinned to the windows it was computed from. The
numbers in the README, the paper, the deck and the figures are the numbers
of one pinned snapshot, and they do not move when the next window arrives.
The daily snapshots accumulate in [`snapshots/`](snapshots), each one
computed over the whole series, each one with a diff against the one
before it. Publishing a new set of numbers is a deliberate act, and the
test suite checks that the documents, the figures and the published
derivation all agree with the snapshot they name.

## 11. Product: Check

Check is a single static page. It takes a token pair, a trade size and a
slippage tolerance, and returns the expected execution shortfall in basis
points, decomposed into the fee component, the measured execution allowance
beyond that fee, and the expected headroom.

**Live:** <https://aihbusiness77-pixel.github.io/execution-index/>

It has no backend, no account, no wallet connection and no custody. Its
model is stated on the page itself, and every number in it is measured:

- the quoted price is the pool mid left behind by the last Swap event
  observed for that pool in the published collection windows;
- the fee is the tier the pool publishes, or, for the pools whose fee moves
  with the tick, the median fee the pool charged in the measured swaps, which
  is the fee the measured allowance is net of;
- the execution allowance beyond the fee is the chosen percentile of the
  excess shortfall of the swaps that pool executed at that notional size,
  measured over the committed archive with the method of the index.

There is no modelled price impact term. The size effect is inside the
measurement, because the measurement buckets swaps by size. When a pool has
too few measured swaps at a size to carry a percentile, the market curve for
the same size is used, and when that is too thin as well, the published
market headline is used. The page says which curve it used, and the sample
count, next to every number it shows.

The curves live in `data/derived/pool_buckets.json` and are written into the
page by `scripts/sync_app.py`, so the page cannot drift away from the
measurement. The test suite checks that the measurement reproduces the
published M1 and M2 numbers, that the page quotes the measurement, and that
the page carries no modelled term beside it.

The page is published from the repository by GitHub Pages, with no build
step and no dependency: the artifact is the `app` directory as it is. The
same directory runs from a clone with `python -m http.server 8000`, and the
page makes no request at runtime.

It exists because M3 showed that a trader cannot rely on their own bound
being visible anywhere. If the market's execution quality is not published,
it is not available to the person about to trade.

### The same index, on chain

The measurement is the artifact, and a measurement that exists only in one
repository can be argued with. The published index is therefore published on
chain as well.

| Item | Value |
|---|---|
| Contract | `contracts/ExecutionIndex.sol`, compiled with solc 0.8.24, artifact committed |
| What it carries | The headline, the five size buckets across the market, the five size buckets of every pool, the digest of the published snapshot, the method in one line |
| What it answers | `check(pool, notional)` and `estimate(pool, notional)`: the median and the tail of the excess shortfall for a trade of that size in that pool |
| What it does not do | It computes nothing. It stores what the collector measured, and only the publisher can write |
| Where it lives | Arbitrum Sepolia and the Robinhood Chain testnet, both at zero cost. The measurement stays on Arbitrum One: a testnet contract is an attestation of the publication, not a mainnet deployment |
| Status | Deployed on both testnets on December 16, 2026, and read back from the chain: the headline and 113 pool buckets were compared with the published ones and they agree |
| Contract address | `0xcC38F304c32c3A701E24Cb7adC76A4BD0fbdeB1D` on both networks, which is the same address because it is derived from the publisher and the nonce |
| Publication | `2026-12-15T095811Z`, the snapshot digest `be4bac6588c524304b208781ee2715d9f24786326e716e88b9267c85dcd6a01b`, 39 pools and 174,030 swaps |
| Explorer | [Arbitrum Sepolia](https://sepolia.arbiscan.io/address/0xcC38F304c32c3A701E24Cb7adC76A4BD0fbdeB1D), [Robinhood Chain](https://explorer.testnet.chain.robinhood.com/address/0xcC38F304c32c3A701E24Cb7adC76A4BD0fbdeB1D) |

The deployment is scripted rather than clicked, because the project has no
build step and no dependencies. The numbers are computed from the archive by
the same code that produced the publication, the transaction is signed by the
standard library, and the contract is read back and compared with the
published ones before the deployment is recorded. A deployment that does not
reproduce the publication is not a deployment.

```bash
python scripts/create_wallet.py                     # once, writes .secrets/wallet.json
python scripts/deploy.py --network arbitrum-sepolia # once the wallet has testnet funds
python scripts/deploy.py --network arbitrum-sepolia --verify-only
```

When a deployment happens, the address, the network and the explorer link
are recorded in `data/deployments.json`, and the `Check` page shows them
from that file, so the page cannot name an address that does not carry the publication. Both deployments are recorded there now, and `python scripts/deploy.py --network <network> --verify-only` reads the contract back and checks it against the published numbers without sending anything.

The contract is exercised on a local chain in the test suite: it is
deployed, the publication is written, every pool bucket is read back and
compared with the published ones, and the fallback of the estimate is
checked. The signer and the ABI encoder are checked against published
vectors, and against a reference implementation when one is installed.

## 12. Demo script

Ninety seconds. Every number in it is the published one, and the published
one is checked against the archive by the test suite.

> On Arbitrum, a trader sees a quoted price and a fee. Neither is a
> measurement of what the trade will cost. Execution Index measures it.
>
> Here is the published series on Arbitrum One: 439,124 blocks, 174,030
> swaps in 39 pools, no gap in the coverage. The median swap costs 5.38
> basis points gross, almost exactly the fee, because the dominant pool
> tier charges 5 basis points. Remove the fee the pool publishes and the
> median swap costs 0.46 basis points more than the quoted price. More
> than one swap in five costs more than a basis point beyond that fee.
>
> Now the part that surprised us. We tried to read the slippage bound each
> trader set. We could recover it for 1.44% of swaps; the rest routes
> through private executors that publish no interface. Of the trades we
> can read, 21% set no bound at all, and of those that did, not one
> received less than they asked for.
>
> So on Arbitrum, protection is mostly not a number. It is a private
> executor. We publish the distribution instead, every window, from public
> data, reproducible with one command.
>
> And USDG, the token the prizes are paid in. We measure it with the same
> method. Its deep pool, USDG/USDC, costs 0.0038 basis points beyond the
> fee. Its thin pool, USDG/ARB, costs 4.53. Same token, same chain, same
> window: a factor of 1,192. Choosing the pool is the decision, and now it
> is measurable.
>
> That is the input to Check. Before you sign, you can see what your trade
> is likely to cost.

## 13. Roadmap and milestones

| Milestone | Status |
|---|---|
| Frozen pool universe and collector | Done |
| Metric implementation with pre-registered definitions | Done |
| Fee schedules read on chain, per block | Done |
| Trader bound recovery with held-out validation | Done |
| Golden fixtures and test suite | Done |
| The Check page, with its values checked against the published data | Done |
| The submission deck and the paper's figures | Done, `DECK.md` and `paper/figures/`, both tested |
| The dataset layer: the archive is the database, the gaps are published | Done |
| Continuous scheduled collection | Running, every ten minutes, dispatching itself, with the schedule as the backstop |
| Long series across regimes | Running: the series grows every cycle, and each publication covers the whole series |
| A second implementation of M1, used as a cross check | Done, in `validation/`, and it runs on every push |
| A full-archive audit that re-derives every published number with no shared code | Done, in `validation/independent_audit.py`, 174 comparisons, and it runs on every push |
| An external reimplementation of M1 | Open |
| The paper | Written, at `paper/index.md`, with three generated figures |
| The index published on chain | Done: deployed on Arbitrum Sepolia and on the Robinhood Chain testnet, both read back and checked against the published numbers, with the addresses in section 11 and in `data/deployments.json` |
| The collaboration question to an external research team | Done: the issue is open in `flashbots/mev-research` as number 208, and the text as posted is committed in `docs/FLASHOBOTS-ISSUE.md` |

## 14. Known limitations

Published in full in [`METHODOLOGY.md`](METHODOLOGY.md) section 6. The ones
that matter most:

- **No archive state and no traces on public endpoints.** The ordering
  effect is a proxy for intra-block adverse selection. It cannot be
  attributed to a specific attacker transaction.
- **The trader's own bound is mostly not recoverable.** 98.56% of the
  headline swaps in this publication route through unpublished private
  executors: 1,645 of 114,125 have a recoverable order type.
- **Venue labels are inferred from the transaction target.** A share of
  swaps cannot be attributed to a named venue.
- **The dataset starts in December 2026.** No historical periods, so
  seasonal and regime effects are not visible.
- **One pool universe, selected by volume.** It is not the whole market, and
  the low volume tail is deliberately small.
- **USD notional uses a public price source.** Bucketing is approximate for
  volatile assets.
- **The pre-trade estimate is an allowance from one publication window.** The
  quoted price is a snapshot mid and the allowance is the measured excess
  shortfall of that pool at that size in that window. It is a planning
  allowance, not a live quote.

## 15. Submission checklist

| Item | Where |
|---|---|
| One sentence description | Section 1 |
| What it does | Section 3 |
| How it works | Section 4 and `METHODOLOGY.md` |
| Data and provenance | Section 5 and `data/` |
| Numbers, with windows and units | Section 7 and `snapshots/` |
| One command reproduction | Section 8 |
| The collection cycle | Section 10 |
| Live tool | `app/` |
| Presentation deck, seven slides | `DECK.md` |
| Demo script | Section 12 |
| USDG benchmark, measured with the same method | Section 7 and `data/derived/usdg_benchmark.json` |
| Limitations | Section 14 and `METHODOLOGY.md` section 6 |
| License | `LICENSE` |
| How to cite | `CITATION.cff` |
| How to contribute | `CONTRIBUTING.md` |

---

Execution Index is a measurement artifact. The repository holds no keys,
the published page signs no transactions and asks for no funds, and the
only key that exists anywhere in this project is the testnet publishing
key, which lives outside the repository in a file git ignores, holds
testnet funds and nothing else, and signs two testnet deployments. If it
is wrong, it is wrong in public, which is the point.
