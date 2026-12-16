# Risks

Each risk has an early warning signal, a mitigation, and a pivot. A pivot is a change of method, not a change of deadline.

## R1: Free RPC access is insufficient for the method

- Likelihood: low to medium, it was already hit in the spike and the method was redesigned around it.
- Signal: a spike in collection failures, or a range limit below 20,000 blocks.
- Mitigation: rotate public endpoints, increase chunk size, lower collection frequency, and reduce the pool universe to the top 30.
- Pivot: move M1 and M2 to a single-pool-per-day rotation, accepting lower coverage in exchange for uninterrupted continuity.

## R2: The metric turns out to be flat across the whole market

- Likelihood: medium. The deep pools are already clean, so the interesting signal must come from tail pools, large sizes, limit hits and venue differences.
- Signal: after P1, M1 shows a near zero spread on the tail sample too.
- Mitigation: M3 and M5 do not depend on price impact, so a flat M1 still leaves a publishable result.
- Pivot: reposition the paper from "where execution quality breaks" to "the first public baseline of execution quality on Arbitrum, and a method to detect its breakdown as it changes". This is a weaker but still legitimate contribution, and it fits the retail trader line of the FRP-56 angle of value chains across L2 sequencing designs.

## R3: Scope creep

- Likelihood: high, this is the most common failure mode.
- Signal: any fourth feature proposed, or any week where M5 starts before M3 is finished.
- Mitigation: three features only, sacrifice order defined in `PLAN.md` section 3, weekly scope check.
- Pivot: cut M5 and the dual deployment first.

## R4: Founder time runs out

- Likelihood: medium, solo founder with other employment.
- Signal: two consecutive weeks where the daily collection check was skipped.
- Mitigation: the collector is automated, the metrics are deterministic, the weekly snapshot is automated. The founder's critical path is validation, writing and the demo, not coding.
- Pivot: drop M4, keep M1, M2, M3, publish the dataset and the paper without the interactive tool, and reduce the pitch to a research presentation.

## R5: A judge asks a question we cannot answer

- Likelihood: high in the Q&A.
- Signal: any metric in the deck that the founder cannot explain from memory.
- Mitigation: Q&A bank built in P3.3, every slide number tied to a script and commit, rehearsal with a stranger on February 22.
- Pivot: answer with the method and the reproduction command, not with a number we have not verified.

## R6: The claim is read as accusing the ecosystem

- Likelihood: medium. "Arbitrum users are losing money" would be an adversarial frame.
- Mitigation: the published framing is measurement and transparency, never accusation. No vendor is named as harmful without evidence. The limitations section is published.
- Pivot: if a judge reads it as adversarial, reframe the first slide from "execution quality is broken somewhere" to "execution quality is now measurable, here is the method and the baseline".

## R7: The method is seen as a dashboard

- Likelihood: medium, this is the category map in `RANK-KIT.md`.
- Mitigation: the category map slide, plus the paper and the reproducible dataset as the primary artifacts, plus the claim that survives the literature review: not that the measurement is new, but that this index is continuously published, pre-registered, per-swap, fee-separated, and reconstructed from the chain.
- Pivot: lead with the paper and the dataset, present `Check` as a demonstration of the method rather than the product.

## R8: Pre-registration is challenged

- Likelihood: low, but it matters for credibility.
- Mitigation: the pre-registration commit is dated and public, the thresholds are fixed in advance, the full distribution is always published.
- Pivot: none needed. If challenged, the commit history is the answer.

## R9: Competition density

- Likelihood: high. The official site showed 260 plus registered users at the time of writing, and previous online editions had 127, 278 and 452 projects.
- Signal: project gallery size on HackQuest once the gallery fills.
- Mitigation: differentiation through a shipped measurement that cannot be faked, dual chain deployment, sponsor fit, and joining the workshops for direct feedback.
- Pivot: if the gallery exceeds roughly 400 projects, prioritise the grants path and the Promising Products track over the General Category.

## R10: Milestone based payout is delayed or reduced

- Likelihood: medium. A percentage is paid at announcement, the remainder on agreed milestones.
- Mitigation: the roadmap in the README is written as concrete, verifiable milestones with dates, and the dataset and method already provide the technical milestone.
- Pivot: none available. Accept it as part of the prize structure and price it into expectations.

## R11: A single person is judged as a structural weakness

- Likelihood: medium to high.
- Mitigation: present as a founder with a clear roadmap rather than a team. Show CI, tests, a paper and a dataset as the evidence of delivery capability. Show a post hackathon plan with named milestones.
- Pivot: none. This risk cannot be engineered away, only evidenced against.

## R12: Toolchain or data source policy changes

- Likelihood: low.
- Signal: a rate limit change or a policy change from GeckoTerminal or the public RPC.
- Mitigation: endpoint rotation, documented raw collection instructions so the dataset can be rebuilt from scratch, no exclusive dependence on one source.
- Pivot: fall back to public chain logs only and reduce the USD notional accuracy of the size buckets.

## R13: A judge points at a product that already does this

- Likelihood: high, and it already happened: the second pass at the grey literature found ClearTrace, which publishes execution quality on Arbitrum as a dataset and a scorecard, with a larger sample and better attribution than this project.
- Signal: a judge, a reviewer or a competitor mentions an existing execution quality product, or the number 14.62 basis points appears next to ours.
- Mitigation: name it in the paper rather than wait to be asked, and answer with a measurement rather than an adjective. `scripts/reference_sensitivity.py` runs the same swaps against the same windows with the same arithmetic and changes only the reference price, which moves the median by 3.1829 basis points against a median excess shortfall of 0.4634: the convention is worth more than the quantity being measured. The four differences that remain are checkable against the competitor's own published material: per-swap rows rather than medians, the fee separated on every row, the reference reconstructed from the chain, and the method fixed before the numbers existed.
- Pivot: if the judge treats the competitor as fatal, lead with the dataset and the method rather than the claim of priority: the artifact that survives is a per-swap, fee-separated, pre-registered distribution over a frozen universe, rebuilt offline by one command, with the reference price stated and its sensitivity published.

## Decision checkpoints

| Date | Check | Action if triggered |
|---|---|---|
| December 16, 2026 | P0 exit gate | Pivot R1 or R2 |
| January 10, 2027 | Seven days of continuous data | Pivot R4, cut scope |
| January 25, 2027 | README and paper complete | Cut M5, protect submission date |
| February 8, 2027 | Buildathon opens, gallery size known | Pivot R9, shift to grants and Promising Products |
| February 20, 2027 | Submission package complete | Pivot R3, protect February 25 |
