# Decision Log

Status values: `LOCKED`, `OPEN`, `SUPERSEDED`.

---

## D01: Project name is `Execution Index`

- Status: LOCKED, December 13, 2026
- Rationale: the project is an artifact that can be cited, not a screen. "Execution Index" names the measurement itself and remains accurate if the product changes. Two words, no jargon, no hype.
- Alternatives rejected: `Execution Check` (cannot be cited, reads as a utility), `Preflight` (does not name the measurement), `Realized` (abstract, high collision), `Unfair` and `Fair` (claims we cannot defend), `Oracle` (technically wrong, we do not source price truth), `Quantum*` and `*AI` (hype).

## D02: Tagline is "Quoted price vs realized price, measured."

- Status: LOCKED
- Rationale: describes the metric in plain finance language, no adjectives, and works as a subtitle on every artifact.

## D03: Product view is named `Check`

- Status: LOCKED
- Rationale: one word, active, plain English, and distinct from the project name so the two layers do not compete.

## D04: The name must always be qualified as "execution quality index" on first mention

- Status: LOCKED
- Rationale: "execution index" already means transaction index within a block in Ethereum execution layer code (`execution_idx` in Block-STM, the Reth and go-ethereum terminology). Judges who write EVM code may parse it as an indexer for the execution layer. The qualifier removes the ambiguity in one sentence.

## D05: Name availability verified before freeze

- Status: LOCKED
- Evidence: npm `execution-index` and `executionindex` return 404; PyPI `execution-index` and `execution_index` return 404; crates.io `execution-index` returns 404; GitHub has six repositories matching `execution-index` but none with that exact name, and zero matching `executionindex`; ENS `executionindex.eth` and `execution-index.eth` are unclaimed. Phrase search found no crypto or Web3 product using "Execution Index" as a brand. Fallback if a collision appears: `Execution Benchmark`.

## D06: No travel. Founder House phase is out of scope

- Status: LOCKED, revisited on December 22, 2026
- Rationale: the team has zero budget and no travel availability. This removes the $235K in person pool and the two Robinhood Chain awards ($30K Founder-in-Residence, $25K Innovation Award), which are all inside the in person phase.
- Consequence: the target is the online Buildathon only: General Category ($30K/$15K/$10K), Promising Products ($7K/$5K/$3K) and the discretionary $30K grants pool.
- Revisit: the founder has said that travel is possible if it is fully covered. The decision therefore now depends on the answer to O4, whether the Founder House award covers travel, and O4 is the first question to send. If it does, the in person phase and its prizes are back in scope, and the entry is prepared for both phases. Until the answer arrives, the online buildathon stays the target.

## D07: Measure on Arbitrum mainnet, deploy on testnets

- Status: LOCKED
- Rationale: judges need credible numbers from real user swaps, and we cannot fund mainnet gas. Measuring on mainnet and deploying on testnets separates the two constraints with no cost.
- Deployments: Arbitrum Sepolia and Robinhood Chain testnet (chain ID 46630, RPC `https://rpc.testnet.chain.robinhood.com`, faucet `https://faucet.testnet.chain.robinhood.com/`). Both confirmed reachable at the time of writing.

## D08: Method relies on Swap event reconstruction, not traces and not archive state

- Status: LOCKED
- Evidence: the Arbitrum public RPC (`https://arb1.arbitrum.io/rpc`) returns "historical state is not available" for old blocks and "method debug_traceTransaction does not exist/is not available". `eth_getLogs` works for recent ranges.
- Consequence: counterfactual block replay is impossible on a free endpoint. The reference price for a swap is instead reconstructed from the previous Swap event in the same pool, which is exact because a Uniswap V3 pool price only changes on swaps. Measured sanity check: reconstructed mid price for USDC/WETH was 1472.09 USDC per WETH against an independent market quote near 1477.

## D09: The thesis is execution quality distribution, not "MEV is stealing user money"

- Status: LOCKED, December 13, 2026
- Rationale: the first prototype on the three deepest Arbitrum pools showed median execution shortfall of 0.05 bps and a maximum of 1.96 bps over 8,129 swaps. The claim "users are being ripped off" is not supported on deep pools and would not survive a judge asking for evidence. The honest and stronger claim is that execution quality has a distribution, and that the distribution breaks down in the tail, at large sizes, on slippage limit hits, and across venues. Nobody has published that distribution.
- Correction, December 16, 2026: the last sentence of the rationale is no longer true and is not carried forward. The literature review found prior measurements of execution quality on Arbitrum, and a commercial competitor that publishes a distribution of its own. The thesis survives, because it is a claim about the shape of the distribution rather than about priority, and the claim is now stated without "nobody has published it". See `DECISIONS.md` D37 and D39 at the repository root.
- Evidence: `FINDINGS.md`.

## D10: Metric set v2 is M1 to M5

- Status: LOCKED
- M1 execution shortfall versus pre-swap mid, net of the disclosed pool fee.
- M2 shortfall by trade size bucket, which produces the price impact curve used by `Check`.
- Correction, December 16, 2026: `Check` estimates from the measured size curves, per pool and per bucket, and no longer carries a modelled price impact term, so the phrase "price impact curve" is now a misnomer for what M2 feeds the tool. M2 itself did not change. See `DECISIONS.md` D46 at the repository root.
- M3 slippage limit hit rate, decoded from `amountOutMin` in calldata, with the realised loss in bps.
- M4 intra-block ordering effect, an adverse selection proxy, with its limitations stated.
- M5 per venue comparison across routers and direct pool routes.

## D11: Method and thresholds are pre-registered before final numbers exist

- Status: LOCKED
- Rationale: protects against cherry-picking accusations and is a credible research practice. The pre-registration commit hash is recorded in `FINDINGS.md`.

## D12: Fees are not double counted

- Status: LOCKED
- Evidence: the Uniswap V3 Swap event reports amounts after the pool fee has been retained, so the fee is already excluded from the realised effective price. An earlier prototype subtracted the 5 bps pool fee a second time and produced negative shortfalls. The metric definition states that the fee is excluded and why.

## D13: No loss-sign trickery and no threshold hunting

- Status: LOCKED
- Rationale: if the headline prevalence is small, the headline becomes magnitude in bps plus the absolute number of affected users plus the fact that the measurement is new. The full distribution is always published, including multiple thresholds. A judge with research literacy will detect a threshold chosen after seeing the data.

## D14: Collector runs on scheduled GitHub Actions, free tier only

- Status: LOCKED
- Rationale: public repositories get free Actions minutes. A ten minute schedule with overlap and de-duplication covers Arbitrum's block time at no cost, and the schedule is part of the public record of continuity.

## D15: Submission is targeted for February 25, 2027

- Status: LOCKED
- Rationale: seven days of buffer before the March 1 deadline. Late submission risks the documented habit of crashing on the final day.

## D16: Flashbots runs in parallel with the same artifact, as collaboration

- Status: the collaboration issue is OPEN, issue 208 in `flashbots/mev-research`, opened December 16, 2026. The proposal route stays closed while the programme is paused.
- Correction, December 15, 2026: grant giving through FRP is paused. The research repository says so on its front page, and the proposal template says "FRP is currently paused, so new submissions will not be processed." Earlier drafts of this decision carried a February 7 deadline and a $15,000 payout. There is no deadline to miss, because applications are rolling, and there is no grant to apply for, because the programme is paused.
- What is still open is the collaboration path: "we remain open to collaboration through the program", and the process document names opening an issue in the repository as a way to signal interest and demonstrate qualification. The move is one issue in `flashbots/mev-research`.
- What was done: the issue asks the reference price question, gives the measurement that bears on it, lists the four sub-questions that remain open, and states what the project does not claim. The text as posted is committed in `docs/FLASHOBOTS-ISSUE.md`.
- Candidates: FRP-56 (MEV Value Chains Across L2 Sequencing Designs) and FRP-43 (Can Sandwich Attacks Benefit their Victims?). The fit is partial in both cases and is written out honestly in `docs/planning/FRP.md`: the project measures the retail trader line of the value chain on one chain, not block speed or sequencer revenue, so it is a contribution to the Arbitrum arm of FRP-56 rather than an answer to its questions.
- Constraint that survives: the deliverable must be public (a blog post or an arXiv paper, plus a presentation). That is the Buildathon submission and the demo video, which were going to be written anyway.
- If the programme reopens: the proposal is three quarters ready, and the missing quarter is the literature review, which the paper needs too.

## D17: English only, no emoji, everywhere

- Status: LOCKED
- Rationale: explicit project standard, applied to repository, README, paper, UI, commit messages, snapshots, slides and demo script.

## D18: One project name serves both audiences

- Status: LOCKED
- Rationale: the product layer is `Check`, the artifact layer is `Execution Index`. The judge hears a simple action and sees a serious measurement, without the name having to carry both jobs.

---

## Open decisions still on the table

| ID | Question | Owner | Deadline |
|---|---|---|---|
| O1 | Can one project compete in both General Category and Promising Products, or only one category? | Founder, via the official FAQ and Discord | December 20, 2026 |
| O2 | Does one submission earn one prize, or can it collect General plus Promising Products plus a grant? | Founder, via the official FAQ | December 20, 2026 |
| O3 | Does the Buildathon require deployment on Arbitrum One specifically, or does Arbitrum Sepolia qualify? | Founder, via the rules page | December 20, 2026 |
| O4 | Are winners' travel costs to Founder House covered, and if so is the spot still worth taking? | Founder, via the FAQ | December 20, 2026 |
| O5 | Which Flashbots research proposal the measurement is contributed to, if any, and whether a proposal follows the issue when the programme reopens | Founder plus research review | January 20, 2027 |
