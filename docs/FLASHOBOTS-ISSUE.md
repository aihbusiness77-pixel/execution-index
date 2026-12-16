# The Flashbots collaboration issue

This file is the text of the issue opened in `flashbots/mev-research`. It
is kept in the repository so that the record of what was asked, and when,
is part of the project rather than a post that cannot be checked later.

The grant programme is paused, and the research process says that anyone
can contribute by opening or answering an issue in the repository. That
is the route this project takes: a research question, the artifact that
already answers part of it, and an invitation to work on the rest.

Posted on December 16, 2026 as
<https://github.com/flashbots/mev-research/issues/208>, from the account
that owns this repository. The text below is the text that was posted,
unchanged.

---

**Title**

Research question: how much of a retail swap's execution cost is the reference price rather than the execution?

**Body**

I am opening this as a research question rather than as a proposal, because the measurement exists and is public, and because the part that is missing is a question I do not think one person should settle alone.

## What exists

**Execution Index** is a continuously published, pre-registered, per-swap execution quality index on Arbitrum One. The current publication (`2026-12-15T095811Z`) covers 43 collection windows, 439,124 blocks with no gap, 174,030 swaps in 39 pools and 166,726 distinct transactions.

- Reference price: the mid immediately before the swap, reconstructed from the previous `Swap` event in the same pool. Exact for Uniswap v3, because a pool's price only changes when a swap touches it.
- Realized price: the `Swap` event amounts, as an exact integer ratio.
- Fee: read on chain at each swap's own block, so dynamic fee pools are handled per block.
- Everything in exact rational arithmetic, rounded once at the end.

The headline, over the 114,125 swaps at or above a 100 US dollar notional floor:

| Quantity | Value |
|---|---|
| Median gross shortfall (contains the fee) | 5.3804 bps |
| Median excess shortfall (beyond the disclosed fee) | 0.4634 bps |
| p90 and p99 excess shortfall | 1.7922 and 7.0071 bps |
| Share worse than 1 bps beyond the fee | 22.509% |
| Share with a recoverable trader's output bound | 1.441% |
| Share of swaps attributed to a named venue | 85.434% |

Repository: <https://github.com/aihbusiness77-pixel/execution-index>
Paper: <https://github.com/aihbusiness77-pixel/execution-index/blob/main/paper/index.md>
Per-swap rows: <https://github.com/aihbusiness77-pixel/execution-index/releases/tag/data-2026-12-15T095811Z> (one release asset, `swaps.csv.xz`, with its SHA-256 recorded in the published snapshot)
Live view: <https://aihbusiness77-pixel.github.io/execution-index/>

The method is pre-registered in the repository, with the thresholds, the filters and the fee treatment fixed before the final numbers existed. The whole thing is rebuilt offline from the committed archive by one command, with no paid service, no API key and no gas.

## The question

**How much of a reported execution cost is the choice of reference price rather than the execution?**

This is not hypothetical. The closest published competitor measures against a minute oracle and publishes the median of the absolute per-fill gap: 14.62 bps for the Uniswap DEX baseline on Arbitrum, over 562,227 trades. The same question asked of our own data, over the 89,380 headline swaps in Uniswap v3 pools, measured against the price the previous swap left behind, gives a median absolute gap of 5.4100 bps. Applying the oracle idea to the same swaps, over the same windows, with the same arithmetic, moves it to 8.5929 bps: a shift of 3.1829 bps, against a median excess shortfall of 0.4634 bps.

In other words, the convention is worth roughly seven times the quantity being measured. A paper that reports an execution cost without stating its reference price is reporting its own convention more than it is reporting the market. The script is public and the sensitivity is published:

<https://github.com/aihbusiness77-pixel/execution-index/blob/main/METHODOLOGY.md> (section 5.6)

The sub-questions I would like help with:

1. **What is the right reference price for a DEX swap?** The pool's own mid before the trade, a time weighted average, a cross-venue mid, the oracle price? Each answers a different question, and the choice changes the number by more than the number.
2. **How should the fee be treated when the integrator adds its own?** A quoted route carries a pool fee and sometimes an integrator fee, and only the first is on chain. The excess shortfall here removes the pool fee; an on-chain dataset that scores the integrator fee as execution cost cannot separate them.
3. **How should the trader's protection be measured when the flow is private?** 1.441% of the headline swaps have a recoverable output bound, because most Arbitrum flow routes through executors that publish nothing. Is there a better estimator than the bound itself?
4. **Is there a way to measure intra-block ordering without traces?** The ordering effect here is a proxy: the difference between the block-start reference and the previous-event reference, with no counterfactual replay, because public Arbitrum endpoints serve no archive state and no traces.

## What I am not claiming

I did not discover this question, and the repository says so in the same place as the numbers. The review in `paper/references.md` names the closest prior work, including a commercial product, ClearTrace, that publishes execution quality on Arbitrum as a dataset and a scorecard, with a larger sample and better attribution than this project. Three claims this project made were withdrawn after the review, and the novelty claim is now narrow: per-swap rows rather than medians, the fee separated from the rest of the cost on every row, the reference price reconstructed from the chain, the method fixed before the numbers, and the swaps nobody can attribute included.

The artifact is not a claim of priority. It is a measurement that can be checked, a dataset that can be re-measured, and a question I would rather answer with more than one person.

## What would help

- **An independent implementation of M1 by somebody else.** The task is written down as an executable specification, with the input, the expected output and every precision rule, so that a disagreement is a diff and not a debate: <https://github.com/aihbusiness77-pixel/execution-index/blob/main/docs/REPRODUCE-M1.md>. It is open as an issue in the project repository. A diff that is not zero is worth more than one that is zero.
- **A view on the reference price question**, above all on sub-question 1.
- **A criticism of the method**, particularly of the ordering proxy and of the way the trader's bound is decoded. The method is written down so that it can be attacked.

I am one person with a full-time job, building this in public. Everything above is reproducible offline by one command, and I am happy to be told that the measurement is wrong, with the block range that shows it.
