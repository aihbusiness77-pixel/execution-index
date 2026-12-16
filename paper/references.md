# References and prior work

This is the literature review for **Execution Index**, the paper in
[`index.md`](index.md). It was started on December 15, 2026 and extended on
December 16, 2026, and it exists because two things are true at once: the Flashbots proposal template asks
for a review of the current literature, and a paper that positions itself
against the existing work is stronger than one that does not.

The review has one rule: every entry was read from the publisher, from the
arXiv record or from the entry's own published dataset on the date stated,
and nothing is cited from memory.
Where a fact is stated about a paper, it comes from that paper's abstract
or record. Preprints are marked as preprints, because most of the recent
work in this area is not peer reviewed and saying otherwise would be a
false claim.

## 1. How the search was run

| Step | What was done | Date |
|---|---|---|
| arXiv title search | `ti:"Uniswap"`, 30 results, relevance order | December 15, 2026 |
| arXiv abstract searches | `"maximal extractable value"`, `"sandwich attack" AND "decentralized"`, `"MEV" AND "rollup"`, `"Arbitrum" AND "decentralized exchange"`, `"slippage" AND "decentralized exchange"`, `"aggregator" AND "AMM" AND "routing"`, `"order flow" AND "DEX" AND "private"`, 8 to 12 results each | December 15, 2026 |
| arXiv identifier lookup | Every cited preprint was fetched by its identifier and its metadata was read again | December 15, 2026 |
| Crossref bibliographic search | Journal metadata for the finance references: Perold, Almgren and Chriss, Kyle, Frazzini, Israel and Moskowitz | December 15, 2026 |
| Protocol documentation | Uniswap v3 documentation, fees and protocol pages | December 15, 2026 |
| Grey literature search | Six web searches for published execution-quality products, dashboards and indices on Arbitrum, and a full read of the dataset, the methodology and the research pages of every candidate that appeared | December 16, 2026 |
| Competitor dataset read | The open dataset of R31 was read end to end: the dataset note, the metadata, the exported slippage table and the export timestamp | December 16, 2026 |

### What this search does not cover

Stating this is part of the review, because a review that hides its gaps
is not a review.

- No systematic review protocol was followed. There is no database of
  computer science papers, only arXiv and Crossref.
- The grey literature was searched once, with six queries, and one
  candidate was found and examined in full (R31). It was not searched
  exhaustively: conference talks, protocol research notes, exchange
  dashboards, grant reports, closed-source analytics products and
  paywalled research were not surveyed. The December 16, 2026 pass closed
  the largest part of the gap it was run to close, and it left the rest
  open. The likelihood that another overlapping product or dataset exists
  and was not reached is higher than it was before that pass.
- Only English language records were consulted.
- The finance literature was searched by bibliographic query rather than
  exhaustively, so the selection of four references reflects what the
  method of this project borrows, not a survey of the field.
- Papers published after December 16, 2026 are not in the review by
  construction.

## 2. Finance: implementation shortfall and transaction cost analysis

The measurement in this project is the implementation shortfall of an AMM
swap, computed with the discipline of the market microstructure
literature: a reference price, a signed shortfall, a decomposition into
components, and a published distribution rather than a summary statistic.

| ID | Reference | What it contributes here |
|---|---|---|
| R1 | Perold, A. F. (1988). "The implementation shortfall". *The Journal of Portfolio Management* 14(3), 4-9. <https://doi.org/10.3905/jpm.1988.409150> | The definition of implementation shortfall as the difference between the decision price and the realized price, and the argument that the shortfall should be decomposed rather than averaged. This is the direct ancestor of M1. |
| R2 | Almgren, R., and Chriss, N. (2001). "Optimal execution of portfolio transactions". *The Journal of Risk* 3(2), 5-39. <https://doi.org/10.21314/jor.2001.041> | The separation of a transaction cost into a temporary and a permanent component, and the treatment of execution as a cost curve rather than a price. This is the ancestor of M2, the size curve. |
| R3 | Kyle, A. S. (1985). "Continuous Auctions and Insider Trading". *Econometrica* 53(6), 1315. <https://doi.org/10.2307/1913210> | The market impact of a trade, and the reason a trade pays for the liquidity it consumes. The AMM case is the extreme version: the price curve is deterministic. |
| R4 | Frazzini, A., Israel, R., and Moskowitz, T. J. (2012). "Trading Costs of Asset Pricing Anomalies". SSRN working paper 2294498. <https://doi.org/10.2139/ssrn.2294498> | The practical point that an unmeasured cost of trading is a cost that can erase an apparent return. The same argument applies to a trader who cannot see what a swap cost. |

The transfer of these ideas to an AMM is not an analogy. A Uniswap V3
pool's price changes only when a swap touches it, which is the structural
property that makes the reference price reconstructible from the previous
swap event in the same pool. That property is stated and analysed in R5.

## 3. Automated market makers: price, liquidity and impact

| ID | Reference | Relevance |
|---|---|---|
| R5 | Angeris, G., Kao, H.-T., Chiang, R., Noyes, C., and Chitra, T. (2019). "An analysis of Uniswap markets". arXiv:1911.03380. <https://arxiv.org/abs/1911.03380> | Formal analysis of constant product markets and their tracking of a reference price. The structural basis for the reference price reconstruction in M1. |
| R6 | Fan, Z., Marmolejo-Cossío, F., Moroz, D. J., Neuder, M., Rao, R., and Parkes, D. C. (2021). "Strategic Liquidity Provision in Uniswap v3". arXiv:2106.12033. <https://arxiv.org/abs/2106.12033> | Concentrated liquidity and the resulting dependence of depth on the liquidity distribution around the price. |
| R7 | Heimbach, L., Schertenleib, E., and Wattenhofer, R. (2022). "Risks and Returns of Uniswap V3 Liquidity Providers". arXiv:2205.08904. <https://arxiv.org/abs/2205.08904> | The returns and risks of liquidity provision, and why the liquidity that serves a large trade is not the liquidity that is visible on a quote. |
| R8 | Heimbach, L., Schertenleib, E., and Wattenhofer, R. (2022). "Exploring Price Accuracy on Uniswap V3 in Times of Distress". arXiv:2208.09642. <https://arxiv.org/abs/2208.09642> | Price accuracy under stress, which is the regime where execution quality degrades and where a public baseline matters most. |
| R9 | Zhu, B. Z., Liu, D., Wan, X., Liao, G., Moallemi, C. C., and Bachu, B. (2024). "What Drives Liquidity on Decentralized Exchanges? Evidence from the Uniswap Protocol". arXiv:2410.19107. <https://arxiv.org/abs/2410.19107> | Market depth as a measurable quantity, and the decomposition of depth into total value locked and concentration. The closest thing to the depth term of M2. |
| R10 | Baude, B., Challet, D., and Muni Toke, I. (2026). "Optimal execution on Uniswap v2/v3 under transient price impact". arXiv:2601.03799. <https://arxiv.org/abs/2601.03799> | The optimal execution problem on an AMM, with transient impact derived from the pricing rule. The theoretical counterpart of the size curve and of the `Check` estimator. |

## 4. Measuring what a decentralized exchange trade actually costs

This is the section the project has to answer for, and the closest prior
work is close.

| ID | Reference | What it did | What it did not do |
|---|---|---|---|
| R11 | Berg, J. A., Fritsch, R., Heimbach, L., and Wattenhofer, R. (2022). "An Empirical Study of Market Inefficiencies in Uniswap and SushiSwap". arXiv:2203.07774. <https://arxiv.org/abs/2203.07774> | Reported that nearly 30 percent of analysed trades execute at an unfavourable rate, and that DEX price tracking degrades with volatility. | Did not publish a distribution of shortfalls with a separated fee component, did not run continuously, and did not cover an L2. |
| R12 | Adams, A., Chan, B. Y., Markovich, S., and Wan, X. (2023). "Don't Let MEV Slip: The Costs of Swapping on the Uniswap Protocol". arXiv:2309.13648. <https://arxiv.org/abs/2309.13648> | The closest prior work. Measured the costs of trading on a DEX for two Uniswap pools on Ethereum, using quoted prices from the Uniswap interface, decomposed slippage into benign and adversarial components, and introduced a reordering slippage measure that needs no quoted price and no mempool. Found that the composition of costs varies strongly with the trade, that gas dominates for small swaps and price impact for large ones, and that adversarial slippage is about 80 percent more likely on a memecoin than on a mature asset. | Two pools, one chain, a point in time, a reference price taken from a user interface rather than reconstructed from the chain, no separation of the disclosed fee from the rest of the cost, no published thresholds, no continuous publication, no pre-trade tool. |
| R13 | Adams, A. (2024). "Layer 2 be or Layer not 2 be: Scaling on Uniswap v3". arXiv:2403.09494. <https://arxiv.org/abs/2403.09494> | The closest prior work on execution cost on layer two chains, including Arbitrum. Found that most swaps achieve better gas-adjusted execution on cheaper, faster chains, that liquidity providers are more capital efficient there, and that two second block times may be too long for provider returns compared with first come, first served. | Measures execution cost adjusted for gas at the chain level. It does not reconstruct a per-swap reference price, does not publish a shortfall distribution over a frozen universe, and is not an index that a trader can read before signing. |
| R14 | Di Nosse, D. M., Gatta, F., Lillo, F., and Jaimungal, S. (2025). "Deviations from Tradition: Stylized Facts in the Era of DeFi". arXiv:2510.22834. <https://arxiv.org/abs/2510.22834> | Finds new statistical regularities in the distributions and cross-autocorrelations of prices, liquidity and order flow in concentrated liquidity AMMs, and associates some of them with the execution of orders in blocks. | A market structure study of stylized facts, not a per-swap cost measurement and not an index. |
| R15 | Wang, W.-T. (2026). "Routing Frictions and Executable Liquidity in Fragmented Markets". arXiv:2609.19013. <https://arxiv.org/abs/2609.19013> | Measures the gap between venues that are visible and economically reachable, using exact pre-trade venue states, transaction level routing costs and realised venue use, over thirteen thousand sampled transactions on Ethereum and Base. The closest prior work to the venue comparison in M5. | A study of the cost of reaching a venue, not a published comparison of realised execution across venues on one chain over time. |
| R16 | Zhavoronkov, I. (2026). "Multi-Path Routing in Decentralized Exchange Networks: Convex Allocation and an Improving-Path Certificate". arXiv:2607.22540. <https://arxiv.org/abs/2607.22540> | A graph theoretic formulation of routing across AMMs with gas aware path selection, evaluated on Ethereum. | An execution algorithm, not a measurement of what the execution cost. |

## 5. Maximal extractable value on layer two chains

| ID | Reference | Relevance |
|---|---|---|
| R17 | Bagourd, A., and Georges Francois, L. (2023). "Quantifying MEV On Layer 2 Networks". arXiv:2309.00629. <https://arxiv.org/abs/2309.00629> | An early quantification of MEV on layer two chains, with arbitrage rather than liquidation dominating the detected MEV. |
| R18 | Torres, C. F., Mamuti, A., Weintraub, B., Nita-Rotaru, C., and Shinde, S. (2024). "Rolling in the Shadows: Analyzing the Extraction of MEV Across Layer-2 Rollups". arXiv:2405.00138. <https://arxiv.org/abs/2405.00138> | Measures MEV prevalence, profit, cost, competition and response time across Ethereum, Arbitrum, Optimism and zkSync over nearly three years, and finds MEV widespread on rollups. The closest prior work on Arbitrum MEV at scale. |
| R19 | Solmaz, O., Heimbach, L., Vonlanthen, Y., and Wattenhofer, R. (2025). "Optimistic MEV in Ethereum Layer 2s: Why Blockspace Is Always in Demand". arXiv:2506.14768. <https://arxiv.org/abs/2506.14768> | Frames layer two MEV as a blockspace demand problem, which is the right frame for the ordering effect in M4. |
| R20 | Messias, J., and Torres, C. F. (2025). "The Express Lane to Spam and Centralization: An Empirical Analysis of Arbitrum's Timeboost". arXiv:2509.22143. <https://arxiv.org/abs/2509.22143> | The first large scale study of Arbitrum's Timeboost, covering 48.5 million express lane transactions and 494 thousand auctions, and finds express lane control highly centralized. The current state of Arbitrum ordering, and the reason the ordering effect is worth measuring continuously. |
| R21 | Chen, S., Chen, Y., Cai, J., and Liu, C. (2026). "Quantifying Observable High-Frequency Swapping on Arbitrum". arXiv:2609.14481. <https://arxiv.org/abs/2609.14481> | Introduces high frequency swapping and measures it on Arbitrum over eighteen months of full chain data with a reproducible pipeline. The most recent Arbitrum specific measurement work, and it is about the composition of flow rather than its cost. |
| R22 | Willetts, M., and Harrington, C. (2024). "Multiblock MEV opportunities & protections in dynamic AMMs". arXiv:2404.15489. <https://arxiv.org/abs/2404.15489> | Shows that inter-block weight changes in constant function markets can act like trades and open a multi-block attack vector, and analyses the protections against it. The closest work on the class of pools in this universe whose parameters move over time: fifteen of the forty seven pools have a variable fee. |
| R23 | Mazorra, B., and Della Penna, N. (2022). "Constant Function Market Making, Social Welfare and Maximal Extractable Value". arXiv:2211.07220. <https://arxiv.org/abs/2211.07220> | What a constant function market maker gives up when one agent proposes the block and blockspace is scarce, which is the theoretical boundary of the excess shortfall. |
| R24 | Obadia, A., Salles, A., Sankar, L., Chitra, T., Chellani, V., and Daian, P. (2021). "Unity is Strength: A Formalization of Cross-Domain Maximal Extractable Value". arXiv:2112.01472. <https://arxiv.org/abs/2112.01472> | A formalisation of MEV that separates the extraction from the harm, which is the same separation M4 and M5 make between ordering and cost. |
| R25 | Heimbach, L., Schertenleib, E., and Wattenhofer, R. (2023). "The Potential of Self-Regulation for Front-Running Prevention on DEXes". arXiv:2306.05756. <https://arxiv.org/abs/2306.05756> | Front running on DEXes and what market design can do about it, which is the policy question behind the ordering effect. |
| R26 | Canidio, A., and Fritsch, R. (2023). "Arbitrageurs' profits, LVR, and sandwich attacks: batch trading as an AMM design response". arXiv:2307.02074. <https://arxiv.org/abs/2307.02074> | Connects arbitrage profit, loss versus rebalancing and sandwich attacks, which is why the project does not read the ordering effect as sandwich loss. |

## 6. Data, tooling and protocol references

| ID | Reference | Relevance |
|---|---|---|
| R27 | Chemaya, N., Cong, L. W., Jorgensen, E., Liu, D., and Zhang, L. (2025). "A Dataset of Uniswap daily transaction indices by network". *Scientific Data* 12, article 40. <https://doi.org/10.1038/s41597-024-04042-0> | Fifty million transactions across Ethereum, Optimism, Arbitrum and Polygon turned into daily indices. The closest public dataset, and the closest thing to an index that existed before this project. Its unit is the day, not the swap, and its content is adoption and decentralization rather than execution cost. |
| R28 | Hansson, M. (2026). "dexamine: A Python package for Uniswap event data on Ethereum". arXiv:2609.10407. <https://arxiv.org/abs/2609.10407> | Parses Uniswap v2 and v3 events into observations with pool state, transaction order and gas, with recorded responses and an offline reproducible example. The closest public tooling, and the closest competitor to the collector in this repository, which is Ethereum only and has no metric layer. |
| R29 | Xu, J., Paruch, K., Cousaert, S., and Feng, Y. (2021). "SoK: Decentralized Exchanges (DEX) with Automated Market Maker (AMM) Protocols". arXiv:2103.12732. <https://arxiv.org/abs/2103.12732> | A systematic description of the DEX design space, including the fee and pricing mechanisms that the collector reads on chain. |
| R30 | Uniswap v3 documentation, fees and protocol, read on December 15, 2026. <https://docs.uniswap.org/concepts/protocol/fees> | The protocol definition of the fee tiers and of the fee mechanics that the collector reads from the pool on chain. |
| R31 | ClearTrace (2026). "ClearTrace: Open DEX Execution-Quality Dataset". Zenodo, dataset version 2026-12-01, read on December 16, 2026. <https://doi.org/10.5281/zenodo.21089929> | The closest published competitor, and the only one that publishes execution quality on Arbitrum as a product. It reports, for the Uniswap DEX baseline on Arbitrum, a median absolute per-fill gap of 14.62 bps over 562,227 trades, sliced by aggregator and by originating frontend, with a dated and hashed scorecard per edition, a written methodology, and a quote-gap decomposition into fee, MEV and residual. Its methodology page states that the comparison is implementation shortfall, the same term this project uses. | It publishes medians per venue, not per-swap rows. Its reference is a minute oracle, not a price reconstructed from the chain. Its on-chain slippage column drops the sign and, by its own note, scores integrator fees as execution cost; the fee/MEV/residual decomposition exists only in a forward-captured quote sampler and is unavailable on 35.8 percent of its rows. It is a commercial product on a paid data platform. |

## 7. What the gap actually is

Read together, the literature leaves a specific hole, and it is worth
stating it precisely rather than in the general form that "nobody has
measured this".

**What exists.** A single-swap cost measurement on two Ethereum pools
(R12). A chain level comparison of gas-adjusted execution on layer two
chains (R13). A public daily index of Uniswap activity across networks
(R27). Public event tooling for Ethereum (R28). MEV attribution studies
with archive access on Arbitrum and other rollups (R18, R20, R21). Market
structure statistics for concentrated liquidity AMMs (R14). And a
published product that measures execution quality on Arbitrum as a
business (R31), with medians per aggregator and per frontend.

**What does not exist, to the best of this review.** A continuously
published, per-swap execution cost distribution on a layer two chain over
a frozen, documented universe, with the fee separated from the rest of
the cost, the method pre-registered before the numbers, the reference
price reconstructed from the chain rather than taken from an oracle or a
user interface, and the result delivered to the person about to trade.

The distinction is not a claim that no one has ever looked at what a swap
costs. R12 has looked, and it did it carefully. R31 looks at it
continuously and publishes it. The distinction is in the properties that
make an index different from a measurement:

1. **It is published continuously, so it is a baseline rather than a
   snapshot.** An index that runs forever can answer a question a paper
   cannot: whether execution quality is changing.
2. **Its method is pre-registered, so the numbers cannot drift.** The
   thresholds and the fee treatment were committed before the final
   numbers existed, and the commit hash is in the repository. R31 freezes
   and hashes its snapshots and versions its methodology, which is the
   same discipline applied after the measurement rather than before it.
3. **Its reference price comes from the chain.** R12 needed a user
   interface to quote; R31 uses a minute oracle; this project reconstructs
   the pre-swap mid from the previous swap event in the same pool, which
   is exact for Uniswap V3 and needs no external service. Section 5.9 of
   the paper measures what the difference is worth: on this project's own
   data, changing only the reference moves the median absolute gap from
   5.4100 to 8.5929 basis points, which is seven times the median excess
   shortfall the project reports.
4. **It ends in the hands of the trader.** A published distribution that
   nobody can consult before signing is a record, not a tool. The `Check`
   page is the same artifact read by the person about to trade.
5. **It publishes the distribution, not only the middle.** R31's public
   artifact is a median per cell, with the row-level data behind a paid
   product. This project publishes every swap as a row, with the
   thresholds, the tails and the coverage, for free.

### The claims this review forces the project to give up

A review is only worth writing if it changes the text. Three claims did
not survive it.

- "The first public measurement of how swaps execute on Arbitrum" is not
  supportable in that form. R13 measures execution on layer two chains,
  and R18 measures MEV on Arbitrum over nearly three years.
- "The first continuously published execution quality index on Arbitrum"
  is not supportable either, after R31. It is published, it covers
  Arbitrum, and it is refreshed.
- "Execution quality is not measured on Arbitrum" is not supportable
  either. R14, R20, R21 and R31 all report measurements on Arbitrum.

What is left is narrower and still worth making: a continuously published,
pre-registered, per-swap execution quality index on Arbitrum One that
separates the fee the pool charged from the rest of the cost, reconstructs
the reference price from the chain, publishes the whole distribution
rather than a median, covers the swaps nobody can attribute, and is free
and reproducible offline. The claim is a set of properties rather than a
claim of priority, because the evidence does not support priority.

Every place in the repository that made the stronger claims has been
corrected, and `DECISIONS.md` D37 and D39 record the corrections.

## 8. Reading list for a second implementation

A reader who wants to reimplement the metric does not need this review;
they need the method. The method is `METHODOLOGY.md`, the fixtures are
`data/fixtures/swaps_arbitrum_one.json`, and the golden values are in
`tests/`. The references above are for the reader who wants to know why
the metric is defined the way it is. R12 is the paper to read first,
because it is the one that got closest to the question. R31 is the
publication to read first, because it is the one that is closest to the
artifact: it is a live, published, larger and commercially better
resourced version of the same idea on the same chain, and a reader who
understands why this project still exists will have read it.
