# Rank Kit

Everything a judge sees, in one place. English only, no emoji, no unsupported claims.

## 1. Positioning sentence

> Execution Index is the first public, reproducible measurement of how swaps actually execute on Arbitrum, and a pre-trade check built on it.

## 2. Deck outline (six slides, no more)

| Slide | Title | Content |
|---|---|---|
| 1 | The gap | Arbitrum publishes throughput and gas. It does not publish execution quality. No free, reproducible method exists to measure it. |
| 2 | What we did | Collected N swaps across M pools over D days from public chain data. Reconstructed the price each swap faced. Measured the difference against the price it got. |
| 3 | The numbers | Three numbers only: median shortfall, the tail, and the worst venue. Units and windows on every number. |
| 4 | The method | Reference price reconstruction, fee handling, validation against an independent source, one command to reproduce. |
| 5 | Where it breaks | Size curve, slippage limit hits, venue comparison. This is the actionable part. |
| 6 | What happens next | Live weekly snapshot, open dataset, the tool, the roadmap, the milestones. |

Rules for the deck: no more than six words per bullet, no emoji, one number per line, every number annotated with its window.

## 3. Demo script (90 seconds, three clicks)

| Time | Action | Words on screen |
|---|---|---|
| 0:00 | Title frame | Execution Index. Quoted price versus realized price, measured. |
| 0:08 | Show the dataset header | N swaps, M pools, D days, public chain data, one command to reproduce. |
| 0:20 | Show the headline table | Median, p90, p99 and the tail, with units. |
| 0:35 | Open `Check` | Pool and amount entered. |
| 0:45 | Show reference versus realized | The price the pool was at, the price the swap got, the difference in bps. |
| 1:00 | Change the amount | The impact curve changes with size. This is the part people understand immediately. |
| 1:15 | Show a venue comparison | Execution cost differs by venue. The tool points to the cheapest one for this size. |
| 1:30 | Close | The weekly snapshot is public. The method is public. Run it yourself. |

No dead air. No narration that is not pointing at a number.

## 4. Judge Q&A bank

Twelve hostile questions, each with a short answer.

| Question | Answer |
|---|---|
| How do you know the reference price is right? | It is the price implied by the previous Swap event in the same pool. Uniswap V3 pool prices only change on swaps, so this is exact, not an estimate. We validate it against an independent market quote and against `slot0` on 100 blocks. |
| Your method needs archive state. How do you avoid it? | We do not need it. We collect forward in time and reconstruct the reference from the previous event. That is why the project has continuous collection since December. |
| Does this detect sandwiches? | It does not attribute sandwiches. It measures the ordering effect, which is the price movement caused by earlier swaps in the same block, and we label the sandwich pattern heuristic as a heuristic. We say this in the limitations section. |
| Is the 0.05 bps median just because these are tiny trades? | That is exactly why we publish the size curve. The distribution changes with size, and the tail pools are reported separately. |
| How do you avoid choosing a flattering threshold? | The method and thresholds were pre-registered and committed before the final numbers existed. The commit hash is in the repository, and all thresholds are always reported. |
| Is this not just a dashboard? | The dashboard is a view. The contribution is the measurement method and the public dataset, neither of which existed before. Any competitor can now reproduce our numbers, and the snapshot updates weekly without us. |
| What does this cost to run? | Nothing. Public chain data, a scheduled GitHub Actions job, a public repository. No paid RPC, no indexer, no server. |
| How is this different from Tenderly simulation? | Simulation tells you what your transaction would do. We measure what actually happened to other people's transactions, at market level, over time, and we give you the distribution rather than a single simulated outcome. |
| Who uses this? | Users deciding route and size, aggregators benchmarking their own execution, and the chain team measuring what retail users actually experience. The first two are the tool, the third is the dataset. |
| You are one person. Why should we believe this continues? | Because the collector, the metrics and the snapshot are automated and already running, and the paper and the dataset are public. The roadmap is written as dated milestones that can be checked without trusting me. |
| What is the roadmap after the hackathon? | Weekly public snapshots, venue coverage extension, the `Check` tool on Arbitrum One and Robinhood Chain, and the Flashbots research submission on the same dataset. |
| What would you do with the grant money? | Extend the pool universe to the tail and to other venues, add the venue recommendation to `Check`, and fund a second monitored pool set on Robinhood Chain. The spend is published with the snapshots. |

## 5. Sponsor fit slide

Content, in this order:

1. Deployed on Arbitrum Sepolia and Robinhood Chain testnet, both live, addresses in the README.
2. The dataset is a measurement of Arbitrum's own users, published weekly and open.
3. `Check` gives Arbitrum users a way to see execution cost before signing, and is usable by any wallet or aggregator as an open source component.
4. Roadmap with dated milestones, which is the currency of the milestone based payout structure.
5. USDG: the snapshot and the tool settle nothing today, but the deployment includes a USDG denominated reference path for the benchmark, so the integration is real and visible. If USDG liquidity on the target pools is insufficient at build time, this bullet is removed rather than faked.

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
| Product: paper and FRP submission | February 7, 2027 | Public draft, application confirmation |
| Go to market: four published snapshots and an open issue inviting external pools | February 20, 2027 | Snapshot archive, public issue |
| User growth: open the tool for external wallet and aggregator integrations | March 15, 2027 | Integration guide, first external usage |

## 8. Flashbots application alignment

Deliverable is the same body of work: a public blog post or arXiv paper plus a presentation, with a public repository.

| FRP | Fit | Condition |
|---|---|---|
| FRP-56, MEV Value Chains Across L2 Sequencing Designs | Our ordering effect and per venue results are exactly a value chain measurement on an L2 | Use if M4 and M5 produce venue level differences |
| FRP-43, Can Sandwich Attacks Benefit their Victims | Our limit hit and ordering data can test whether the victims of a sandwich pattern actually end up better off | Use if the sandwich pattern heuristic yields a testable population |

Terms: $10K on contracting, $5K on deliverable, rolling applications, no deadline, public output required.

## 9. Submission checklist

| Item | State |
|---|---|
| Project name and tagline match the kit |  |
| Deck, six slides, English, no emoji |  |
| Demo video, 90 seconds, uploaded |  |
| Live public URL for the snapshot |  |
| Repository public, with license |  |
| Reproduction command tested from a fresh clone |  |
| Both deployment addresses in the README |  |
| Dataset link and provenance |  |
| Paper or blog draft public |  |
| Roadmap with milestones |  |
| All five official FAQ questions answered in `DECISIONS.md` |  |
| Submitted |  |
