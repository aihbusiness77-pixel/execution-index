# Flashbots research application

**Deadline: 7 February 2027.** The application is a human task: it needs an
account, a form and a decision. Everything below is the material, written
so that the application can be made in one sitting.

## Which programme

| Programme | What it is | Fit |
|---|---|---|
| FRP-56 (research) | A grant for research that produces a public artefact | The measurement is the artefact: a public, reproducible index of execution quality on Arbitrum |
| FRP-43 (research, policy or tooling) | A grant for tooling with a public result | The `Check` tool and the open dataset are tooling |

The same artefact serves both. The application should describe the
measurement first and the tool second, because the measurement is the part
that cannot be done by anyone else.

## What the project is

Execution Index is a public, reproducible measurement of how swaps
actually execute on Arbitrum One, and a pre-trade tool built on it. It
answers one question that the chain's own data does not answer: what did
the swap cost, against the price that was quoted?

The reference price is reconstructed from the previous Swap event in the
same pool, which is exact for a Uniswap V3 pool because the pool price
only changes on swaps. The realised price comes from the event amounts.
The difference is the shortfall, in basis points, computed with exact
integer arithmetic. The pool fee is read on chain at the block of the
swap itself, so the fee that moves is the fee that is charged. The
residual, the excess beyond the published fee, is the part that no fee
table explains.

The numbers, from the publication of 15 December 2026, over 174,030 swaps
in 39 pools and 439,124 blocks of Arbitrum One:

| Figure | Value |
|---|---|
| Median excess shortfall | 0.4634 bps |
| p90 | 1.7922 bps |
| p99 | 7.0071 bps |
| Share worse than one basis point beyond the published fee | 22.509% |
| Swaps with a recoverable trader's output bound | 1.441% |
| Swaps with no recoverable bound | 98.559% |
| Classified destinations | 85.434% |

The second finding is the one that matters for a policy audience: on
almost all of Arbitrum's swap flow, the trader's own protection is
invisible. The bound is decoded from every public router by its
interface, and for the functions with no published interface the argument
position is located empirically and validated on a held-out sample. What
is left is private execution, where nothing is published.

## Why it is worth funding

- The method is pre-registered. The definitions, the thresholds and the
  filters were committed before the final numbers existed, and the commit
  is tagged, so the order is checkable rather than claimed.
- The measurement is public data with a public method. The repository is
  the database: a fresh checkout rebuilds every published number.
- The metric is implemented twice, in two files that share no code, and
  the second implementation re-reads the events from the chain. The
  cross-check found two real arithmetic defects, and the numbers were
  republished after they were fixed.
- The series is continuous and dated. A daily snapshot is written, each
  one with a diff against the one before it, and a gap in the series is
  published as a gap rather than skipped.
- The cost is zero. No paid RPC, no indexer, no infrastructure. A public
  repository and a free runner.

## What the grant would pay for

The project has no budget and no paid dependencies, so the request is for
the things that cost money to a person rather than to a project:

| Use | What it buys |
|---|---|
| A hosted endpoint for the archive | The series is currently in a git repository. A reader who wants the whole dataset downloads it from a release; a hosted, queryable copy would make the index usable by other researchers without a clone |
| A second implementation by another author | The highest value contribution the project asks for. A third party reimplementing M1 on one pool over one day, in another language, would test the thing a second implementation by the same author cannot: a misconception held once rather than twice |
| Travel and workshop costs, if the programme covers them | The project is zero-budget and the author is a full-time employee with no travel budget |

## The links

| What | Where |
|---|---|
| The measurement, the method and the data | `github.com/aihbusiness77-pixel/execution-index` |
| The paper | `github.com/aihbusiness77-pixel/execution-index/tree/main/paper` |
| The pre-registration | the tag `pre-registration` in the same repository |
| The tool | the `app/` directory, a static page with no backend |

## The questions to answer in the form

1. What is the research question, and why does it matter?
2. What is the public artefact, and where can it be found?
3. How will the result be validated, and by whom?
4. What is the timeline, and what does the funding pay for?
5. Who is the author, and what is their track record?

The answers to 1, 2, 3 and 5 are in this document and in the repository.
Question 4 is the timeline below.

## The timeline

| Date | Milestone |
|---|---|
| 15 December 2026 | The first publication: the method, the pre-registration, the archive, the tool |
| 31 January 2027 | The first seven day continuous collection, published with its diff |
| 7 February 2027 | The application |
| 8 to 28 February 2027 | The Arbitrum Open House build window. The tool is deployed on Arbitrum Sepolia and on the Robinhood Chain testnet, and the daily snapshots continue |
| 25 February 2027 | The submission package: the paper, the deck, the dataset, the demo |
| 8 March 2027 | The results |
