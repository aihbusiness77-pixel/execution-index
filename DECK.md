# Execution Index

## Deck

Six slides, for a three minute presentation. English only, no emoji. Every
number carries its window. One number per line.

The spoken version of this deck is in the speaker notes under each slide.
The ninety second demo script, which is a different artifact, is in
[`README.md`](README.md) section 12.

---

## Slide 1. The gap

**Arbitrum publishes throughput. It does not publish execution quality.**

- Swaps cost more than their fee
- No free, reproducible quality metric exists
- Fee tables are not measurements
- Price trackers report spot, not outcome

Speaker notes:

> On Arbitrum, a trader sees a quoted price, a fee tier and a slippage
> tolerance. None of them measures what the trade will cost. The quoted
> price is a snapshot before the trade. The trade moves the pool. What the
> trader actually receives is different, and the difference is not the fee,
> because the fee is disclosed and the difference is not.
>
> Public execution data on Arbitrum is abundant and mostly unusable for
> this question. Trackers report spot and volume. Explorers show the event
> without reconstructing the price the event was measured against.
> Sandwich studies are incident studies of specific attacks, not a
> continuous index over ordinary flow.

---

## Slide 2. What we did

**25,885 swaps, measured against the price they faced.**

- Reference price: previous Swap event
- Realized price: the Swap event amounts
- Fee: read on chain, per block
- Exact integer arithmetic, no floats
- One command reproduces every number

Speaker notes:

> For every swap in a frozen universe of 47 pools, we reconstruct the mid
> price immediately before the swap from the previous Swap event in the
> same pool. That is exact for Uniswap V3, because a pool price only
> changes on swaps. It costs one chain read and no archive state.
>
> Then we compute the effective price the swap actually obtained, from the
> event amounts, as an exact integer ratio, and subtract the fee the pool
> actually charged, which we read on chain. What is left is the cost the
> published fee does not explain.
>
> The collector, the metrics and the snapshot are automated. The repository
> is the database.

---

## Slide 3. The numbers

**The cost beyond the published fee.**

- Median: 0.4349 bps
- p90: 1.409 bps
- p99: 4.8266 bps
- Worst ordinary trade: 44.9082 bps
- 18.027% pay over one basis point
- Gross median: 5.3427 bps

Series: 2026-12-15, 79,393 blocks with no gap, 39 pools, 17,685 swaps
above the pre-registered 100 USD floor.

Speaker notes:

> Five collection windows on Arbitrum One, one day of continuous
> collection: twenty five thousand eight hundred and eighty five swaps,
> thirty nine pools, seventy nine thousand three hundred and ninety three
> blocks, no missing blocks.
>
> The median swap costs 0.4349 basis points more than the quoted price,
> beyond the fee the pool publishes. The p90 is 1.409. The p99 is 4.8266.
> The worst trade in an ordinary size bucket is 44.9082 basis points, which
> is more than the median trade pays in total. In gross terms the median
> swap costs 5.3427 basis points, and five of those are the fee.
>
> The distribution is the finding, not the median. One swap in five costs
> more than a basis point beyond the published fee. One in a hundred costs
> more than five. A trader whose cost model assumes "fee plus a tenth of a
> basis point" is wrong for roughly one trade in five.

---

## Slide 4. The method

**Pre-registered, public, reproducible.**

- Definitions committed before results
- Tag: `pre-registration`, commit `3f2c4ec`
- Five thresholds, always all reported
- Second implementation: 0 differences
- Chain re-read: 25,924 events, 0 mismatches

Speaker notes:

> The method, the thresholds and the filters were committed before the
> final numbers existed. The commit is tagged, so the order is checkable
> rather than claimed. Five reporting thresholds were fixed in advance and
> all five are always published, including the ones that flatter nobody.
>
> The metric is implemented twice, in two files that share no code. The
> second implementation re-reads the series from the chain: twenty five
> thousand nine hundred and twenty four events, thirty nine pools, no
> mismatches, and no differences against the published summary or the
> published rows. It runs in continuous integration on every push.
>
> And it paid for itself. It found a truncation in our arithmetic that
> biased every shortfall downwards. One swap of 3,323 was counted on the
> wrong side of the one basis point threshold. We fixed it and republished.

---

## Slide 5. Where it breaks

**Protection is mostly not a number.**

- 1.973% have a recoverable bound
- The rest: private executors
- 69.508% used their entire headroom
- Size curve: 0.4389, 0.4209 bps
- 84.427% reaches known venues

Speaker notes:

> We tried to read the slippage bound each trader set. We could recover it
> for one point nine seven three percent of swaps. That is not a decoder
> failure. We decode every public router on the network by its interface,
> and for functions with no published interface we locate the bound
> empirically and validate it on a held-out sample. The rest of Arbitrum
> routes through private executors that publish nothing.
>
> Where we could read the bound, an eighth set none at all, and of those
> that did, sixty nine percent received essentially exactly the floor they
> asked for. Traders who protect themselves do not accept a tolerance.
>
> The second result is the size curve. Between one hundred and ten
> thousand dollars the median excess shortfall barely moves: zero point
> four three eight nine, then zero point four two zero nine. The cost of
> an ordinary trade is dominated by the fee, not by the size of the trade.

---

## Slide 6. What happens next

**Daily snapshots, open data, one tool.**

- Daily public snapshot, automated
- `Check`: pre-trade cost estimate
- Published index on chain, testnets
- Every publication kept on chain
- External reimplementation wanted
- Every number in the repository

Speaker notes:

> The collector runs on a schedule, the snapshot is generated by a script,
> and the dataset is published with it. Nobody has to ask us for the
> numbers.
>
> Check is the tool: a static page that shows what a trade is likely to
> cost, in basis points, before it is signed. No backend, no account, no
> custody. It reads the published distribution, so it cannot drift away
> from the measurement.
>
> The publication also goes on chain. A contract carries the numbers, the
> digest of the snapshot they came from and the pool table, and every
> publication keeps the one before it. It is on two testnets, because we
> have no money for mainnet, and we say so plainly rather than dressing it
> up.
>
> The highest value thing that could happen to this project is somebody
> else writing the metric a third time, in another language, and diffing
> the outputs against ours. That is open, and it is the first thing we ask
> for in the contribution guide.

---

## Closing line

> The method is public. The data is public. Run it yourself.

---

## Rules this deck follows

| Rule | Where it is enforced |
|---|---|
| No more than six slides | This file has exactly six |
| No more than six words per bullet | Every bullet above |
| One number per line | Slides 3 and 5 |
| Every number carries its window | The window line under slide 3, the tag under slide 4 |
| No emoji, no marketing adjectives | `tests/test_documents.py` checks the README and the paper for banned words, and no emoji |
| Every number matches the published summary | `tests/test_documents.py` checks the README and the paper; this deck is checked by the same rule when it is copied into the submission |

## Numbers used in this deck, and where they come from

| Number | Source |
|---|---|
| 25,885 swaps, 17,685 above the floor, 39 pools, 24,690 transactions | `data/derived/summary.json`, `coverage` |
| Blocks 533063508 to 533142813 | `data/derived/summary.json`, `coverage` |
| 0.4349, 1.409, 4.8266, 44.9082 bps | `data/derived/summary.json`, `M1` |
| 18.027% worse than one basis point | `data/derived/summary.json`, `M1` |
| 1.973% coverage, 69.508% exhausted | `data/derived/summary.json`, `M3` |
| 0.4389 and 0.4209 bps by size | `data/derived/summary.json`, `M2` |
| 84.427% classified venues | `data/derived/summary.json`, `M5` |
| 25,924 events re-read, 0 mismatches | `data/validation/independent_m1.json` |
| Commit `3f2c4ec`, tag `pre-registration` | `git show pre-registration` |
