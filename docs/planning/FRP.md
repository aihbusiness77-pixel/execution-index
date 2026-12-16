# Flashbots research application

**The grant programme is paused.** The Flashbots research repository says
so on its front page: "Please note that grant giving through FRP is
currently paused, but we remain open to collaboration through the
program." The proposal template says the same: "FRP is currently paused,
so new submissions will not be processed."

This was read on December 15, 2026, from the source:

| Fact | Source |
|---|---|
| "grant giving through FRP is currently paused, but we remain open to collaboration through the program" | `https://github.com/flashbots/mev-research` (README) |
| "FRP is currently paused, so new submissions will not be processed" | `https://github.com/flashbots/mev-research/blob/main/FRP-template.md` |
| "No, grant fellows are accepted on a rolling basis" | `grants.md` |
| "The grant is a total of $15k sent in two instalments. The first instalment of $10k is sent upfront, the second instalment of $5k is sent once the deliverables have been completed." | `grants.md` |
| "We expect the research questions to evolve over time" and the deliverables are "a research blog post to the Flashbots forum or an academic paper posted to Arxiv" and "a presentation given at one of our community events" | `grants.md` |

## What this changes

Earlier drafts of this file carried a deadline of 7 February 2027 and
treated the $15,000 as money that could be applied for. Both were wrong:
there is no deadline, because applications are rolling, and there is no
grant to apply for, because the programme is paused. The earlier version
of this file was written from a second-hand note and was corrected on
December 15, 2026 against the source.

What survives the correction is worth keeping, because it is the same
work the Buildathon wants:

| What | Why it is still worth doing |
|---|---|
| A public paper with a method, a dataset and a cross check | It is the Buildathon submission, the blog post and the arXiv paper all at once |
| A presentation of that paper | The Buildathon demo video and the Flashbots community event are the same talk with a different room |
| An open issue or pull request in the Flashbots repository | The collaboration path is explicitly open, and it puts the measurement in front of the people who build sequencing |
| A second implementation by another author | This is the part the project actually wants, and it is worth more than the grant |

## The two candidate proposals, read in full

Both are in `FRPs/active/`, and both were read on December 15, 2026.

| Proposal | Team | Created | What it is | Honest fit |
|---|---|---|---|---|
| FRP-56, "MEV Value Chains Across L2 Sequencing Designs" | Ruizhe Jia (Stanford, lead), Shihao Yu (SMU) | 2026-01-16 | A theory and empirics study of how block speed and sequencing rules move surplus between sequencers, searchers, liquidity providers and retail traders. The natural experiment is Base's move from two second blocks to 200 millisecond Flashblocks, with Optimism as a control. Arbitrum appears as the chain moving to Timeboost, a hybrid design. | Partial. The project measures what retail flow pays beyond the disclosed fee on Arbitrum One, which is the retail-trader line of the value chain, and the ordering effect is one of the quantities in it. It does not measure block speed, sequencer revenue, arbitrage frequency or liquidity provider losses, so it cannot answer FRP-56's three research questions on its own. It is a contribution to the Arbitrum arm, not a proposal of its own. |
| FRP-43, "Can Sandwich Attacks Benefit Their Victims?" | @benber86 | 2024-03-28 | Detects sandwiches that appear to benefit the victim, builds a typology of the mechanisms, models the conditions under which a sandwich is profitable for its victim, and quantifies prevalence. | Weak. The project does not attribute sandwiches, and says so: without traces the ordering effect cannot be tied to a specific attacker transaction. What the project has that FRP-43 needs is a measurement of the trader's own headroom, that is, how much of the downside the order accepted and how much of it was used, at market level, over time, on a rollup. That is a candidate input for the victim-side analysis, not the analysis itself. |

The earlier draft called the fit "exactly a value chain measurement on an
L2". That was an overstatement and it is corrected here: the project
measures one part of one line of the value chain.

## What the collaboration path actually is

The programme is open to collaboration even while the grant is paused.
The process document defines the route:

> A contributor is anyone who is not an MEV Fellow but contributes
> meaningful artifacts to FRPs. Contributors can be either invited by
> respective MEV Fellows for particular FRPs throughout their lifecycle,
> or request to join an MEV Fellow to work on a particular FRP before its
> review. Opening or answering issues in this repository are ways to
> signal interest and demonstrate qualification as a contributor.

So the cheapest useful move is an issue in `flashbots/mev-research` that
points at the public measurement and asks whether it is useful for the
Arbitrum arm of FRP-56. It costs one issue, it needs no account beyond
GitHub, and it puts the dataset in front of the team that owns the
question. It is also the kind of move that the Buildathon judges can see.

**It was done on December 16, 2026.** The issue is
<https://github.com/flashbots/mev-research/issues/208>, and the text as
posted is committed in `docs/FLASHOBOTS-ISSUE.md`. It asks the reference
price question, gives the measurement that bears on it, lists the four
sub-questions that remain open, and states what the project does not
claim.

## The proposal, if the programme reopens

The template requires four things, and the project has all four ready.

| Section | What the template asks | State |
|---|---|---|
| Summary | About five hundred words: the hypothesis, the methodology, the limitations of the method, and the implications of the results | Ready in substance. The limitations are written in `docs/limitations.md` and the implications in `paper/index.md` section 6. |
| Background and Problem Statement | The motivation, the background, and the research questions, linked to the roadmap and to related issues | Ready in substance. The gap statement is `paper/index.md` section 2 and the three research questions are stated in `METHODOLOGY.md` section 1.1, each with the metric that answers it. |
| Plan and Deliverables | The approach, with time allocations and phases, and the artefacts | Ready. The phases are the collection, the metrics, the publication and the tool, with dates in `docs/planning/TIMELINE.md`. |
| References | The current literature and past work on the question | **Done.** `paper/references.md`, started December 15, 2026 and extended December 16, 2026: thirty-one references, every one read from its publisher, its arXiv record or its own published dataset on the date stated, with the search method and its gaps stated, and with the three claims the review forced the project to withdraw. |

The literature review was worth writing anyway, because the paper needed it
too, and a paper that positions itself against the existing work is
stronger than one that does not. It also changed the paper twice: the
review found closer prior work than the project had claimed, and the
second pass at the grey literature found a commercial competitor that
publishes execution quality on Arbitrum, so the novelty claim was
narrowed again and a third claim was withdrawn. The competitor is named
in the paper, and the project answered it with a measurement rather than
with adjectives: the same swaps against the same windows and the same
arithmetic, with only the reference price changed, which is now section
5.9 of the paper.

## The links

| What | Where |
|---|---|
| The measurement, the method and the data | `github.com/aihbusiness77-pixel/execution-index` |
| The paper | `github.com/aihbusiness77-pixel/execution-index/tree/main/paper` |
| The pre-registration | the tag `pre-registration` in the same repository |
| The tool | `https://aihbusiness77-pixel.github.io/execution-index/` |
| The Flashbots research repository | `github.com/flashbots/mev-research` |

## The timeline, corrected

| Date | Milestone |
|---|---|
| 15 December 2026 | The first publication: the method, the pre-registration, the archive, the tool |
| 31 January 2027 | The first seven day continuous collection, published with its diff |
| 25 February 2027 | The submission package: the paper, the deck, the dataset, the demo |
| 8 March 2027 | The results |
| Whenever the programme reopens | The proposal, with the literature review attached. There is no deadline and no application window to miss. |
