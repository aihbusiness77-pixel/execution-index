# Timeline

All dates 2027 unless marked. Source of truth for the hackathon: official Arbitrum Open House pages. Today is December 16, 2026.

## Fixed external dates

| Date | Event | Source |
|---|---|---|
| Nov 2, 2026 | Buildathon registration opens | Official site |
| Feb 8, 2027 | Buildathon build window opens | Official site |
| Feb 28, 2027 | Buildathon build window closes | Official site |
| Mar 1, 2027 | Submission deadline and registration close | Official site |
| Mar 8, 2027 | Results announced | Official site |
| Rolling | Flashbots Fellowship applications | Flashbots grants terms, read December 15, 2026: grant giving through FRP is paused, applications are rolling |

## Internal milestones

| Date | Milestone | Exit criterion | Depends on | Status |
|---|---|---|---|---|
| Dec 14 | Pool universe fixed | 47 pools with documented inclusion criteria | GeckoTerminal public pool list | Done |
| Dec 14 | Collector writes raw NDJSON | Same window, identical bytes on re-run | P0.1 | Done |
| Dec 14 | Metrics M1 to M5 implemented | Matches hand-checked examples, covered by the offline test suite | P0.2 | Done |
| Dec 14 | **Pre-registration commit** | Methodology and thresholds committed before final numbers | P0.3 | Done, commit `3f2c4ec`, tag `pre-registration` |
| Dec 14 | First published snapshot | Snapshot, machine readable form, derived rows, archived window | P0.4 | Done |
| Dec 14 | README, paper, `Check` and the test suite | Every number in the prose matches the summary | P2.3, P2.5 | Done |
| Dec 14 | Second implementation of M1, used as a cross check | Zero differences against the published summary and the published rows | P1.2 | Done, it found a truncation defect in the shortfall arithmetic and later a rounding-before-comparison defect in the threshold shares |
| Dec 14 | Submission deck and paper figures | Every number on every slide and every figure matches the published summary | P2.3, P2.5 | Done, `DECK.md` and `paper/figures/`, both tested |
| Dec 15 | The dataset layer: the archive is the database, the gaps are published | The published numbers are unchanged and the series survives the collection cycle | P1.1 | Done |
| Dec 15 | GitHub repository created and pushed | The collector can run on a schedule | Founder action | **Done** |
| Dec 15 | The collection workflows run on the real chain | A window is collected, archived and committed by the workflow itself | P0.2, P1.1 | Done |
| Dec 15 | The series published as an index over everything collected | Five windows, 79,393 blocks, no gap, the diff between the publications published beside them | P1.5 | Done, label `2026-12-15` |
| Dec 15 | The series published again, over forty three windows | 439,124 blocks, no gap, a label with the time, an immutable row table per publication | P1.5 | Done, label `2026-12-15T095811Z`, release `data-2026-12-15T095811Z` |
| Dec 15 | The archive holds decimal strings everywhere | Every integer amount in every window is a string, the conversion is verified field by field, the published row table is byte identical before and after | P1.6 | Done, `DECISIONS.md` D32 |
| Dec 15 | The storage rule fixed in advance | The archive passes 500 MB, the calldata is dropped from the new windows, the row table moves to a release | P1.6 | Done, `DECISIONS.md` D27 to D29 |
| Dec 15 | The index published on chain | The contract is compiled, tested on a local chain and ready to deploy | P3.6 | Done, the deployment waited for testnet funds, which needed a browser; see the Dec 16 row |
| Dec 16 | Both testnet deployments live | The publication written on chain on both networks, read back and compared with the published numbers | P3.6 | Done, `0xcC38F304c32c3A701E24Cb7adC76A4BD0fbdeB1D` on Arbitrum Sepolia and on the Robinhood Chain testnet, `DECISIONS.md` D40 |
| Dec 16 | The literature review finds a commercial competitor | A second pass at the grey literature, the competitor named, and the construction measured rather than argued about | P2.5 | Done, `paper/references.md` R31, `DECISIONS.md` D39, `scripts/reference_sensitivity.py` |
| Dec 16 | The collaboration issue opened | The measurement is in front of the team that owns the question, and the text as posted is part of the repository | P3.5 | Done, issue 208 in `flashbots/mev-research`, `docs/FLASHOBOTS-ISSUE.md` |
| Dec 16 | USDG measured with the index's own method | The pools found by token address, the same fee treatment and arithmetic, the result published in the README, the paper, the page and a slide of the deck, and checked by a read-only script | P2.5 | Done, `data/derived/usdg_benchmark.json`, `DECISIONS.md` D45 |
| Dec 16 | The pre-trade estimate rebuilt on measured curves | The constant-product term removed, the pool and size bucket curves measured over the archive, the page stating which curve it used | P3.1 | Done, `data/derived/pool_buckets.json`, `DECISIONS.md` D46 |
| Dec 16 | The founder registered for the Buildathon | The entry is on the dashboard, as an individual, with the project name, the idea, the live tool and an Arbitrum One wallet address | Founder action | **Done** |
| Dec 16 | The project entry is created and public | The entry carries the name, the description, the progress note, the tech stack, the category and the GitHub link, and the page shows it as below the entry standard only because the demo video is missing | Founder action | **Done**, the demo video is H5 |
| Dec 16 | Every published number re-derived by an independent implementation | All 174 comparisons pass, including all 174,030 published rows, and the audit runs on every push | P1.2 | Done, `validation/independent_audit.py`, `DECISIONS.md` D47 |
| Dec 15 | The archive publishes what it costs | The size, the bytes a record costs, the rate of the chain and the day the threshold arrives are in every snapshot | P1.6 | Done, `DECISIONS.md` D31 |
| Dec 15 | The literature review | Thirty references, every one verified against its publisher or its arXiv record, with the search method and its gaps stated | P2.5 | Done, `paper/references.md`, and it narrowed the novelty claim and withdrew two of them; the Dec 16 row adds the thirty-first and the third |
| Dec 15 | The independent reimplementation request becomes a task | An input, an expected output, every precision rule written down, and a third implementation checking the package | P1.2 | Done: task written (`docs/REPRODUCE-M1.md`, `data/repro/`), and on December 26, 2026 an external implementer reproduced M1 in JavaScript (Node 26.13.0): 2,739 scored rows agree field by field, all summary statistics and threshold shares match. One doc defect fixed: `REPRODUCE-M1.md` printed `2^64` decimal for `2^192`; corrected to `2^192` exact (`1n << 192n`) |
| Dec 17 | Scheduled collector live | Ten minute cycle, first week uninterrupted | P0.2, GitHub Actions quota | Running, the chain dispatches itself and the schedule is the backstop |
| Dec 20 | Official rules questions answered | O1 to O4 and O6 closed in `DECISIONS.md` | Founder action | Open |
| Dec 21 | M3 validated against a second implementation | Precision and recall reported | P1.2 | Done on December 21, 2026: `validation/independent_m3.py` recounts all 29 published M3 values from the row table with its own code, 29 comparisons pass, and the decoder is explicitly out of its scope |
| Jan 5 | M4 attribution check | The ordering proxy is bounded against a traced sample | P1.3 | Done on December 21, 2026 from chain price data, since public endpoints serve no traces: the exact decomposition is checked as a rational for all 114,125 swaps with 0 errors, and the dropped interaction term is p99 0.0025 bps against an ordering p99 of 7.37, so the additive reading is justified. Pinned in `data/derived/m4_attribution.json` |
| Jan 10 | Seven days of continuous collection | No missing window larger than one cycle | P1.1 | Running, the chain has been alive since December 15 |
| Jan 15 | First full series publication of 2027 | Snapshot plus diff generated by CI | P1.5 | Open |
| Jan 20 | The archive size is published with every snapshot | The 500 MB threshold and the growth rate are visible to a reader | P1.6 | Done, the storage section is in every snapshot |
| Jan 20 | Venue registry expanded | Every large destination carries an evidence-backed label | P2.1 | In progress: the eight largest unlabelled destinations are measured and pinned in `data/derived/venue_candidates.json` (swaps, pools, selectors, code size), with no label added because no verifiable attribution source was reachable. Labels land with the next publication, since a label moves M5 |
| Jan 25 | README complete, paper draft complete | Every number maps to script and commit | P2.3, P2.5 | Open |
| Jan 25 | `reproduce.sh` verified from fresh clone | Byte identical output | P2.2 | Done on December 18, 2026: a shallow clone of the pushed repository ran the reproduction in WSL, 168 comparisons passed, and the only skipped group was the row-table comparison, which the run names because the row table is a release asset |
| Jan 26 | `Check` v1 usable | Three clicks to a result | P3.1 | Done, the page exists and its values are tested |
| Jan 26 | FRP decision locked | O5 closed | P3.5 | Done on December 16, 2026 in the form the programme allows: the collaboration issue is open, and the proposal text waits in `docs/planning/FRP.md` for the programme to reopen |
| Feb 1 | Demo script rehearsed twice | 90 seconds, no dead air | P3.2 | Open, the script is drafted in the README |
| Feb 5 | Q&A bank complete | 19 hostile questions answered from memory | P3.3 | Open, the bank has 19 questions in `RANK-KIT.md` and needs a rehearsal with a stranger |
| Feb 8 | Buildathon window opens | Workshops attended | P4.1 | Open |
| Feb 15 | Second and third snapshots published | Continuity visible | P4.2 | Open |
| Feb 18 | Paper v2 with workshop feedback | Public draft | P4.3 | Open |
| Feb 20 | Submission package complete | Deck, video, links, descriptions | P4.4 | Open |
| Feb 22 | Full rehearsal with a stranger | 3 minute presentation, then 10 minutes of questions | P4.4 | Open |
| **Feb 25** | **Submission submitted** | Confirmation received | P4.5 | Open |
| Feb 26 to Mar 1 | Buffer | Fixes only | P5 | Open |
| Mar 8 | Results | Outcome logged in `FINDINGS.md` | P6 | Open |

## Critical path

```
P0.1 pool universe -> P0.2 collector -> P0.3 M1/M2 -> P0.4 pre-registration
   -> P1.1 scheduled collection -> P1.2 M3 -> P1.3 M4 -> P1.4 M5
   -> P2.1 validation -> P2.3 paper -> P2.5 README
   -> P3.1 Check -> P3.2 demo -> P3.5 FRP -> P4.4 package -> submit Feb 25
```

The chain has no slack after January 25. If M3, M4 or M5 slip, the paper scope shrinks, not the submission date.

## The one blocking item

Everything before December 17 is done and committed. The scheduled
collector, the continuous series, the daily snapshots and the long-run
results all run as GitHub Actions in the public repository, which exists.
The one thing the project cannot do by itself is answer the official rules
questions in O1 to O4 and O6, which need a person with an account and a
voice.

The testnet wallet is funded and both deployments are live, so that task is
closed. The addresses are in `HANDOFF.md` and in the README, and
`python scripts/deploy.py --network <network> --verify-only` checks a
deployment against the published numbers without sending anything.

The published judging criteria answer the general deployment question: the
project has to be deployed on an Arbitrum chain, and the page names
Arbitrum Sepolia and Robinhood Chain among the examples. Both testnet
deployments qualify under it, so the open questions are the reserved
prizes and the entry point, not the deployment itself.

## Resource assumptions

| Assumption | Value | If wrong |
|---|---|---|
| Founder weekly hours | 10 to 15 | Below 8: cut M5 and the dual deployment, keep M1, M2, M3 |
| Arbitrum public RPC rate limit | Sufficient for a ten minute cycle with a 20,000 block chunk | Increase chunk size and lower frequency, or add a second public endpoint |
| GitHub Actions minutes | Free for a public repository | Run the collector locally and commit daily instead |
| CoinGecko or other paid APIs | Not used | Not applicable |

## Working rhythm

- Daily: check collector health, review new data, update `FINDINGS.md` if something surprising appears.
- Weekly: publish the series snapshot, update the paper figures, post one progress note in the Arbitrum Discord channel.
- Every Friday: re-read `RISKS.md` and confirm no trigger has fired.
