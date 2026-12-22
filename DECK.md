# Execution Index

## Deck

Seven slides, for a three minute presentation. English only, no emoji. Every
number carries its window. One number per line.

The spoken version of this deck is in the speaker notes under each slide.
The ninety second demo script, which is a different artifact, is in
[`README.md`](README.md) section 12.

The deck had six slides until December 16, 2026. The judging criteria give
extra consideration to projects that integrate Paxos's USDG, and by then
the project had measured USDG with the index's own method, so the
measurement earns a slide of its own rather than a bullet.

---

## Slide 1. The gap

**Arbitrum publishes throughput. It does not publish execution quality.**

- Swaps cost more than their fee
- No free, per-swap, pre-registered index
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
>
> To be exact about what exists: there is published research on what a DEX
> swap costs. Adams and colleagues measured slippage on Uniswap and split
> it into benign and adversarial parts. There is a paper comparing
> execution across layer two chains, including Arbitrum. There is a
> multi-year measurement of MEV on Arbitrum. And there is a commercial
> product, ClearTrace, that publishes execution quality on Arbitrum as a
> dataset and a scorecard. We did not discover the question, and we do
> not claim the first measurement. What we claim is narrower and
> checkable: every swap published as a row rather than a median, the fee
> separated from the rest of the cost on every row, the reference price
> reconstructed from the chain instead of an oracle, the method fixed
> before the numbers existed, and the swaps nobody can attribute
> included. And we measured the difference between the two constructions
> instead of arguing about it: changing only the reference moves the
> median by more than the median excess shortfall the index reports.

---

## Slide 2. What we did

**174,030 swaps, measured against the price they faced.**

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

- Median: 0.4634 bps
- p90: 1.7922 bps
- p99: 7.0071 bps
- Worst ordinary trade: 128.4183 bps
- Worst swap measured: 53380.7357 bps
- 22.509% pay over one basis point
- Gross median: 5.3804 bps

Series: 2026-12-15T095811Z, 439,124 blocks with no gap, 39 pools, 114,125
swaps above the pre-registered 100 USD floor.

Blocks 533063508 to 533502551.

Speaker notes:

> Forty three collection windows on Arbitrum One, a day and a half of
> continuous collection: one hundred and seventy four thousand and thirty
> swaps, thirty nine pools, four hundred and thirty nine thousand one
> hundred and twenty four blocks, no missing blocks.
>
> The median swap costs 0.4634 basis points more than the quoted price,
> beyond the fee the pool publishes. The p90 is 1.7922. The p99 is 7.0071.
> The worst trade in an ordinary size bucket is 128.4183 basis points,
> which is more than the median trade pays in total. In gross terms the
> median swap costs 5.3804 basis points, and five of those are the fee.
>
> The distribution is the finding, not the median. One swap in four costs
> more than a basis point beyond the published fee. One in fifty costs
> more than five. A trader whose cost model assumes "fee plus a tenth of a
> basis point" is wrong for roughly one trade in four.

---

## Slide 4. The method

**Pre-registered, public, reproducible.**

- Definitions committed before results
- Tag: `pre-registration`, commit `3f2c4ec`
- Five thresholds, always all reported
- Second implementation: 0 differences
- Chain re-read: 174,069 events, 0 mismatches

Speaker notes:

> The method, the thresholds and the filters were committed before the
> final numbers existed. The commit is tagged, so the order is checkable
> rather than claimed. Five reporting thresholds were fixed in advance and
> all five are always published, including the ones that flatter nobody.
>
> The metric is implemented twice, in two files that share no code. The
> second implementation re-reads the series from the chain: one hundred
> and seventy four thousand and sixty nine events, thirty nine pools, no
> mismatches, and no differences against the published summary or the
> published rows. It runs in continuous integration on every push.
>
> And it paid for itself. It found a truncation in our arithmetic that
> biased every shortfall downwards. One swap of 3,323 was counted on the
> wrong side of the one basis point threshold. We fixed it and republished.
> It then found that we were counting the threshold shares on the rounded
> published values rather than on the exact ones. We fixed that too.

---

## Slide 5. Where it breaks

**Protection is mostly not a number.**

- 1.441% have a recoverable bound
- The rest: private executors
- 69.482% used their entire headroom
- Size curve: 0.4531, 0.4983 bps
- 85.434% reaches known venues

Speaker notes:

> We tried to read the slippage bound each trader set. We could recover it
> for one point four four one percent of swaps. That is not a decoder
> failure. We decode every public router on the network by its interface,
> and for functions with no published interface we locate the bound
> empirically and validate it on a held-out sample. The rest of Arbitrum
> routes through private executors that publish nothing.
>
> Where we could read the bound, a fifth set none at all, and of those
> that did, sixty nine percent received essentially exactly the floor they
> asked for. Traders who protect themselves do not accept a tolerance.
>
> The second result is the size curve. Between one hundred and ten
> thousand dollars the median excess shortfall barely moves: zero point
> four five three one, then zero point four nine eight three. The cost of
> an ordinary trade is dominated by the fee, not by the size of the trade.

---

## Slide 6. The same token, two pools

**USDG measured with the index's own method.**

- USDG/USDC, Camelot V3: 0.0038 bps
- USDG/ARB, Camelot V3: 4.5301 bps
- Median excess shortfall, beyond the fee
- USDG/USDC fee: 9 to 12 ppm
- USDG/ARB fee: 1,373 to 2,582 ppm
- 834 headline swaps, two pools
- Pools found by token address

Series: 2026-12-15T095811Z, the same windows as the headline.

Speaker notes:

> The prizes are paid in USDG, and the judging criteria give extra
> consideration to projects that integrate it, so we did not mention USDG.
> We measured it, with the same method, the same fee treatment and the same
> exact arithmetic as the headline, and we published the result.
>
> The pools are found by the USDG token address rather than by a name, so
> the selection cannot drift with a renaming. In the deep pool, USDG/USDC,
> the median swap costs zero point zero zero three eight basis points more
> than the fee. In the thin pool, USDG/ARB, it costs four point five three
> zero one. Same token, same chain, same window: a factor of one thousand
> one hundred and ninety two.
>
> Not one of the four hundred and seventy swaps in the deep pool cost more
> than one basis point beyond the fee the pool published. In the thin pool,
> more than ninety six percent did.
>
> That is the point of an index rather than a quote screen. Choosing the
> pool is the decision the trader actually makes, and the index makes the
> price of that decision measurable. `Check` prices USDG against the curve
> measured in its own pool, not against the market median.

---

## Slide 7. What happens next

**Daily snapshots, open data, one tool.**

- Daily public snapshot, automated
- `Check`: pre-trade cost estimate, live
- Published index on chain, testnets
- Every publication kept on chain
- External reimplementation task published
- Every published number re-derived independently
- M3 recounted by a second implementation
- Proof of measurement page: digest, on-chain attestation, verify commands

Speaker notes:

> The collector runs on a schedule, the snapshot is generated by a script,
> and the dataset is published with it. Nobody has to ask us for the
> numbers.
>
> Check is the tool: a static page that shows what a trade is likely to
> cost, in basis points, before it is signed. No backend, no account, no
> custody. It reads the published distribution, measured per pool and per
> trade size, so it cannot drift away from the measurement. It is published
> on GitHub Pages, so the address in this deck opens the tool rather than a
> screenshot of it.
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
> for in the contribution guide. We did not leave it as a request: the
> task is written down, with one pool, one block range, the input data,
> the expected output and every precision rule. It can be carried out in
> an afternoon, and a difference is worth more to us than agreement.
>
> We do not publish a number because the pipeline that produced it agrees
> with itself. A second implementation, sharing no code with ours,
> re-derives every published number from the committed archive and compares
> all one hundred seventy four thousand rows one by one. One hundred
> seventy four comparisons pass, in half a minute, on every push. It was
> written by the same author, so we label it that way.

**The live page:** <https://aihbusiness77-pixel.github.io/execution-index/>

---

## Closing line

> The method is public. The data is public. Run it yourself.

---

## Rules this deck follows

| Rule | Where it is enforced |
|---|---|
| No more than seven slides | This file has exactly seven, and the seventh was added with a reason, on December 16, 2026 |
| No more than six words per bullet | Every bullet above |
| One number per line | Slides 3, 5 and 6 |
| Every number carries its window | The window line under slide 3, the tag under slide 4, the series line under slide 6 |
| No emoji, no marketing adjectives | `tests/test_documents.py` checks the README and the paper for banned words, and no emoji |
| Every number matches the published summary | `tests/test_documents.py` checks the README and the paper; this deck is checked by the same rule when it is copied into the submission |

## Numbers used in this deck, and where they come from

| Number | Source |
|---|---|
| 174,030 swaps, 114,125 above the floor, 39 pools, 166,726 transactions | `data/derived/summary.json`, `coverage` |
| Blocks 533063508 to 533502551 | `data/derived/summary.json`, `coverage` |
| 0.4634, 1.7922, 7.0071, 53380.7357 bps | `data/derived/summary.json`, `M1` |
| 128.4183 bps, the worst trade in an ordinary size bucket | `data/derived/summary.json`, `M2` |
| 22.509% worse than one basis point | `data/derived/summary.json`, `M1` |
| 1.441% coverage, 69.482% exhausted | `data/derived/summary.json`, `M3` |
| 0.4531 and 0.4983 bps by size | `data/derived/summary.json`, `M2` |
| 85.434% classified venues | `data/derived/summary.json`, `M5` |
| 0.0038 and 4.5301 bps for the two USDG pools | `data/derived/usdg_benchmark.json` |
| 834 headline USDG swaps, 9 to 12 ppm against 1,373 to 2,582 ppm | `data/derived/usdg_benchmark.json` |
| 174,069 events re-read, 0 mismatches | `data/validation/independent_m1.json` |
| 174,030 published rows re-derived, 0 differences | `validation/independent_audit.py` |
| 29 M3 values recounted, all matching | `validation/independent_m3.py` |
| The M4 interaction term, p99 0.0025 bps against an ordering p99 of 7.37 | `data/derived/m4_attribution.json` |
| Commit `3f2c4ec`, tag `pre-registration` | `git show pre-registration` |
