# Rank Kit

Everything a judge sees, in one place. English only, no emoji, no unsupported claims.

## 1. Positioning sentence

> Execution Index is a continuously published, pre-registered, per-swap execution quality index on Arbitrum One, and a pre-trade check built on it.

The first mention in any document or spoken introduction carries the qualifier "execution quality index", so the sentence is spoken as:

> Execution Index is an execution quality index: a continuously published, pre-registered, per-swap execution quality index on Arbitrum One, and a pre-trade check built on it.

The word "first" is not in the sentence. The claim of priority was withdrawn on December 16, 2026 when the literature review found a commercial competitor that publishes execution quality on Arbitrum, and a judge who reads the review will see the withdrawal. The properties are what can be defended: the fee separated on every row, the reference price reconstructed from the chain, the method fixed before the numbers, the swaps nobody can attribute included, and the whole thing free and reproducible offline.

## 2. Deck outline (seven slides, no more)

| Slide | Title | Content |
|---|---|---|
| 1 | The gap | Arbitrum publishes throughput and gas, not execution quality. A commercial product already measures it on Arbitrum. What is missing is a free, per-swap, pre-registered index with the fee separated and the reference price reconstructed from the chain. |
| 2 | What we did | Collected 174,030 swaps across 39 pools in forty three collection windows from public chain data. Reconstructed the price each swap faced. Measured the difference against the price it got. |
| 3 | The numbers | Three numbers only: the median excess shortfall of 0.4634 bps, the tail at 128.4183 bps, and the fact that 22.509% of swaps pay more than a basis point beyond the published fee. Units and windows on every number. |
| 4 | The method | Reference price reconstruction, fee read on chain, validation against an independent source, one command to reproduce. |
| 5 | Where it breaks | The size curve, the trader's own protection, and the venue comparison. This is the actionable part. |
| 6 | The same token, two pools | USDG measured with the index's own method: 0.0038 bps in USDG/USDC against 4.5301 bps in USDG/ARB, a factor of 1,192 for the same stablecoin in the same window. The judging criteria give extra consideration for USDG integration, so this is a measured integration, not a mention. |
| 7 | What happens next | Live daily snapshot, open dataset, the tool, the roadmap, the milestones. |

Rules for the deck: no more than six words per bullet, no emoji, one number per line, every number annotated with its window.

The deck had six slides until December 16, 2026. The seventh was added
because the judging criteria name USDG and the measurement was done by
then, so it carries a slide rather than a bullet.

## 3. Demo script (90 seconds, three clicks)

| Time | Action | Words on screen |
|---|---|---|
| 0:00 | Title frame | Execution Index. Quoted price versus realized price, measured. |
| 0:08 | Show the dataset header | 174,030 swaps, 39 pools, forty three collection windows, public chain data, one command to reproduce. |
| 0:18 | Show the headline table | Median 0.4634 bps excess, p90 1.7922, p99 7.0071, and the tail, with units. |
| 0:30 | Show the USDG benchmark | The same stablecoin, two pools, a factor of 1,192 in the median excess shortfall. |
| 0:42 | Open `Check` | Token pair and amount entered. |
| 0:52 | Show reference versus realized | The price the pool was at, the price the swap got, the difference in bps. |
| 1:05 | Change the amount | The measured allowance changes with size, and the page says which pool and size bucket it used. |
| 1:18 | Show the protection finding | 1.441% of swaps have a recoverable trader's bound. The rest is private executors. |
| 1:30 | Close | The daily snapshot is public. The method is public. Run it yourself. |

No dead air. No narration that is not pointing at a number.

The full spoken script is in the root `README.md`, section 12. Rehearse
that one, not this table.

## 4. Judge Q&A bank

Nineteen hostile questions, each with a short answer.

| Question | Answer |
|---|---|---|
| How do you know the reference price is right? | It is the price implied by the previous Swap event in the same pool. Uniswap V3 pool prices only change on swaps, so this is exact, not an estimate. We validate it against an independent market quote: a reconstructed USDC/WETH mid of 1,472.09 against a public quote near 1,477. |
| Your method needs archive state. How do you avoid it? | We do not need it. We collect forward in time and reconstruct the reference from the previous event. That is why the project has continuous collection since December. |
| Does this detect sandwiches? | It does not attribute sandwiches. It measures the ordering effect, which is the price movement caused by earlier swaps in the same block, and we label it a proxy. Without traces it cannot be attributed to a specific attacker transaction, and the paper says so. |
| Is the 0.4634 bps median just because these are tiny trades? | That is exactly why we publish the size curve. Between one hundred and ten thousand dollars the median excess shortfall is 0.4531 and then 0.4983 basis points: the cost is flat in size. The tail is what carries the risk, at 128.4183 bps. |
| How do you avoid choosing a flattering threshold? | The method and thresholds were pre-registered and committed before the final numbers existed. The commit hash is `3f2c4ec`, it is tagged `pre-registration`, and all five thresholds are always reported. |
| Your headline is the fee. Is the measurement just reading the fee table? | No. The fee is read on chain per block, and six pools changed their fee inside the collection series, so a static table would have misstated them. The signal is the excess: gross minus the fee actually charged. |
| Why is the trader's bound only recoverable for 1.441% of swaps? Is that a decoder failure? | No. We decode every public router on the network by its interface, and for functions with no published interface we locate the bound empirically and validate it on a held-out sample. The coverage still stands at 1.441%. Most Arbitrum flow routes through private executors that publish nothing. That is a finding about the market, and it is the reason this project exists. |
| Is this not just a dashboard? | The dashboard is a view. The contribution is the measurement method and the public dataset, neither of which existed before. Any competitor can now reproduce our numbers, and the snapshot updates without us. |
| What does this cost to run? | Nothing. Public chain data, a scheduled GitHub Actions job, a public repository. No paid RPC, no indexer, no server, and no gas on Arbitrum One. The two testnet deployments cost a fraction of a cent in testnet ETH, and the measurement itself only reads the chain. |
| How is this different from Tenderly simulation? | Simulation tells you what your transaction would do. We measure what actually happened to other people's transactions, at market level, over time, and we give you the distribution rather than a single simulated outcome. |
| Who uses this? | Users deciding route and size, aggregators benchmarking their own execution, and the chain team measuring what retail users actually experience. The first two are the tool, the third is the dataset. |
| You are one person. Why should we believe this continues? | Because the collector, the metrics and the snapshot are automated and already running, and the paper and the dataset are public. The roadmap is written as dated milestones that can be checked without trusting me. |
| What is the roadmap after the hackathon? | Daily public snapshots, venue coverage extension, the `Check` tool on Arbitrum One and Robinhood Chain, and the measurement raised in the Flashbots research repository on the same dataset. |
| What would you do with the grant money? | Extend the pool universe to the tail and to other venues, add the venue recommendation to `Check`, and fund a second monitored pool set on Robinhood Chain. The spend is published with the snapshots. |
| Has somebody already measured this? | Yes, and we say so. Adams and colleagues measured what a DEX swap costs on two Ethereum pools, there is published work comparing execution across layer two chains and measuring MEV on Arbitrum over years, and there is a commercial product called ClearTrace that publishes execution quality on Arbitrum as a dataset with a DOI and a scorecard per edition. The review is in `paper/references.md`, with thirty-one references. We do not claim the question is new, and we name the competitor in the paper. What differs is checkable: per-swap rows rather than medians, the fee separated on every row, the reference price reconstructed from the chain instead of an oracle, the method fixed before the numbers, and the swaps nobody can attribute included. We also measured the difference between the two constructions rather than arguing about it: changing only the reference moves the median gap by more than the median excess shortfall the index reports. |
| How does `Check` estimate the cost? Is it a simulation or a made up curve? | Neither. It is the same measurement, read per pool and per notional size bucket: the pool's fee, plus the measured excess shortfall of the swaps that pool executed at that size, over the published archive. There is no modelled price impact term, because the size effect is inside the measurement. The page states which curve it used and how many swaps that curve holds. |
| The USDG benchmark is a sponsor slide. Is it a real integration? | It is a measurement with the same method, the same fee treatment and the same arithmetic as the headline, published in the README, the paper, the page and a slide of the deck, and reproducible with one command. The pools are found by the USDG token address rather than by name. Two pools, 834 headline USDG swaps, and a factor of 1,192 between them: 0.0038 basis points in USDG/USDC against 4.5301 in USDG/ARB. |
| Your own second implementation does not convince me, because you wrote both. | Correct, and we label it as an internal cross check everywhere it appears. So we wrote the task down: one pool, one block range, the input data, the expected output, and every precision rule, in `docs/REPRODUCE-M1.md`. A pull request with a diff is worth more to us than one without, and a test in the suite holds a third implementation written with exact rational arithmetic. |
| One window of one day on 47 pools is not a study. | It is a bootstrap, and the paper says so. What makes it more than a sample is that the collection is continuous and the method is fixed: the series is still running, every publication is pinned to the windows it was computed from, and the coverage section of every snapshot says which blocks were measured and which were missed. The series, not the first window, is the artifact. |

## 5. Sponsor fit slide

Content, in this order:

1. Deployed on Arbitrum Sepolia and Robinhood Chain testnet, both live, addresses in the README.
2. The dataset is a measurement of Arbitrum's own users, published weekly and open.
3. `Check` gives Arbitrum users a way to see execution cost before signing, and is usable by any wallet or aggregator as an open source component.
4. Roadmap with dated milestones, which is the currency of the milestone based payout structure.
5. USDG: we measure USDG execution with the same method, the same fee treatment and the same arithmetic as the headline, and we publish the result. Two USDG pools in the universe, 834 headline USDG swaps, and the two pools disagree by a factor of 1,192: a median excess shortfall of 0.0038 basis points in USDG/USDC against 4.5301 in USDG/ARB. `Check` prices USDG against the curve measured in its own pool. If USDG liquidity on the target pools is insufficient at build time, this bullet is removed rather than faked.

Bullet 1 is a claim about the state of the world, so it is used only if
the deployment has happened and the addresses are in the README. If the
wallet was not funded, the bullet is replaced by the tool and the dataset,
which are live now, and the slide does not mention a deployment that did
not happen. The rule for this kit is that a slide never states something
that is not true on the day it is shown.

## 6. Category map slide

| Category | Existing tools | What they cannot do |
|---|---|---|
| Simulation | Transaction simulators | They simulate intent, they do not measure market outcome |
| Protection | Private order flow routing, capital heavy sandwich bots | They are not public, not measurable, and require capital |
| Analytics | Volume, gas and TVL dashboards | No execution quality metric |
| **Execution Index** | This project | Publishes the missing metric and a pre-trade check built on it |

## 7. Milestones for the payout conversation

| Milestone | Date | Evidence |
|---|---|---|
| Technical: public dataset and method | January 25, 2027 | Repository with reproduction script |
| Technical: weekly snapshot automation | February 1, 2027 | Scheduled workflow, four consecutive snapshots |
| Product: `Check` on both testnets | February 7, 2027 | Live URLs, contract addresses |
| Product: paper and FRP material | February 7, 2027 | Public draft, and an issue opened in the Flashbots research repository |
| Go to market: four published snapshots and an open issue inviting external pools | February 20, 2027 | Snapshot archive, public issue |
| User growth: open the tool for external wallet and aggregator integrations | March 15, 2027 | Integration guide, first external usage |

## 8. Flashbots alignment

**The grant programme is paused.** The research repository states that grant
giving through FRP is paused and that the programme remains open to
collaboration. There is no application window and no prize to target. What
is open, and cheap, is an issue in `github.com/flashbots/mev-research` that
points at the public measurement. The deliverable, if the programme
reopens, is the same body of work: a public blog post or arXiv paper plus a
presentation, with a public repository.

| FRP | Fit | Condition |
|---|---|---|
| FRP-56, MEV Value Chains Across L2 Sequencing Designs | Partial. The project measures the retail trader line of the value chain on one chain, what retail flow pays beyond the disclosed fee, and the ordering effect inside a block. It does not measure block speed, sequencer revenue, arbitrage frequency or liquidity provider losses, so it cannot answer FRP-56's three research questions on its own | Contribute to the Arbitrum arm, rather than claiming the question |
| FRP-43, Can Sandwich Attacks Benefit their Victims | Weak. The project does not attribute sandwiches, and says so: without traces the ordering effect cannot be tied to a specific attacker transaction. What it has is the trader's own headroom, how much of the downside the order accepted and how much of it was used, at market level, over time, on a rollup | A candidate input for the victim-side analysis, not the analysis itself. Note that M3 is not a limit hit count: a successful Uniswap V3 trade can never violate its own bound, so the metric is the downside the order accepted and how much of it was used |

## 9. Submission checklist

| Item | State |
|---|---|
| Project name and tagline match the kit | Done |
| Deck, seven slides, English, no emoji | Done, `DECK.md`, with speaker notes and a test that checks its numbers against the summary |
| Demo video, 90 seconds, uploaded | Not started, script is in `README.md` section 12 |
| Live public URL for the snapshot | Done, `github.com/aihbusiness77-pixel/execution-index`, with a release per publication |
| Live public URL for the tool | Done, `https://aihbusiness77-pixel.github.io/execution-index/`, published from the repository by GitHub Pages |
| Repository public, with license | Done, pushed to `main`, MIT licensed, with `CITATION.cff` |
| Reproduction command tested from a fresh clone | Done, on December 15, 2026: a new clone and `python scripts/verify_published.py` reproduced the published numbers from the archive, offline |
| Both deployment addresses in the README | Done, 2026-12-16: `0xcC38F304c32c3A701E24Cb7adC76A4BD0fbdeB1D` on Arbitrum Sepolia and on the Robinhood Chain testnet, both read back and checked against the published numbers |
| Dataset link and provenance | Done, `data/` and `METHODOLOGY.md` section 3 |
| Paper or blog draft public | Draft written, `paper/index.md`, with three generated figures in `paper/figures/` |
| Prior work reviewed and the novelty claim narrowed | Done, `paper/references.md`, thirty-one references verified against their publishers, with the closest prior work named, the commercial competitor named, and three overclaims withdrawn |
| The independent implementation request is an executable task | Done, `docs/REPRODUCE-M1.md` with the input, the expected output and every precision rule, checked by a third implementation in the test suite |
| Figures generated by a script, numbers tested | Done, `scripts/figures.py`, and `tests/test_figures.py` checks them |
| Roadmap with milestones | Done, `docs/planning/TIMELINE.md` |
| All five official FAQ questions answered in `DECISIONS.md` | Five open, `HANDOFF.md` section H3, the text ready to send in `docs/planning/OFFICIAL-QUESTIONS.md` |
| USDG measured with the index's own method, not mentioned | Done, `data/derived/usdg_benchmark.json`, published in the README, the paper, the page and a slide of the deck, reproducible with one command |
| Submitted |  |
