# Decisions

Each decision records what was chosen, why, and what it costs. Decisions
that were reversed are recorded with the reason, because a reader who finds
the same obstacle will hit the same wall.

## D1. Measure Arbitrum One, not a testnet

The measurement is on Arbitrum One. The fee, the liquidity and the flow
that create execution quality exist only on the chain with real users.

Cost: the fee reads and the transaction lookups depend on public endpoint
behaviour. See D7.

## D2. Standard library only

The package uses the Python standard library and nothing else.

Reason: a measurement that needs a paid dependency to run is a measurement
fewer people will check, and the project has no budget. It also removes the
question of whether a third-party package could alter a published number.

Cost: Keccak-256 had to be implemented, which is about two hundred lines,
and is covered by published test vectors.

## D3. The pool universe is frozen by rule

`data/pools.json` is selected by 24 hour volume from a public source, with
a documented liquidity floor for the tail group, and then frozen. The
on-chain metadata of every pool is read directly: token addresses,
decimals, fee tier and factory.

Reason: a universe chosen after seeing the results is not a universe, it is
a filter.

Cost: the universe drifts as volumes change. It is refreshed on a schedule
and each version is kept.

## D4. The reference price comes from the previous Swap event

The mid price immediately before a swap is reconstructed from the
`sqrtPriceX96` of the previous Swap event in the same pool.

Reason: it is exact for Uniswap V3, because the pool price only changes on
swaps. It needs one chain read and no archive state.

Cost: the first swap of each pool in a window has no reference and is
excluded rather than compared against an unrelated price.

## D5. Fees are read on chain, per block, not from a table

The fee is read with `fee()` at several points inside every collection
window and charged per swap at the fee in force at that swap's own block.

Reason: Camelot, SushiSwap V3 and Ramses expose dynamic fees that move.
A static table silently misstates them. The first full collection run
found five pools that changed fee inside the window, which confirms the
problem is real rather than theoretical.

Cost: the historical read fails on public endpoints beyond roughly ten
thousand blocks of head, so the oldest part of a bootstrap window uses the
nearest available reading. The effect is bounded and published in the fee
sensitivity table.

## D6. The fee is never subtracted twice

The Uniswap V3 Swap event reports amounts after the pool fee has been
retained, so the fee is already inside the realized effective price.

Reason: an early prototype subtracted it again and produced negative
shortfalls. That version was discarded, not patched.

## D7. The collector reads only public endpoints

`arb1.arbitrum.io` serves logs. `arbitrum-one-rpc.publicnode.com` serves
JSON-RPC batches. The two have different limits: a batch of thousands of
transaction lookups is rejected, so lookups are chunked, and a log query
across many addresses is capped, so logs are fetched per pool.

Reason: no budget, no API keys, and nothing that stops working when a
free tier is withdrawn.

Cost: the collector is sensitive to endpoint behaviour, and the endpoint
capabilities are recorded in `execution_index/rpc.py` so that a change is
visible rather than mysterious.

## D8. Gross and excess are both published

Gross shortfall contains the fee. Excess shortfall is gross minus the fee
the pool actually charged.

Reason: a single number hides what it contains. The gross median on this
universe is almost exactly the 5 basis point fee of the dominant tier, and
that coincidence is only visible if both views are published.

## D9. The headline metrics apply a 100 US dollar notional floor

Below one hundred dollars the fee is rounded to whole token units and the
rounding is a large fraction of the traded amount. Two units of an eight
decimal token pay a one unit fee, which is a fifty percent effective fee
rather than the disclosed five basis points.

Reason: including those swaps measures integer rounding and calls it
execution quality.

Cost: 44% of the collected swaps are below the floor. They are kept in the
published rows and the unfiltered distribution is published beside the
filtered one, so the effect of the floor is visible.

The floor was fixed before the final numbers were published.

## D10. M3 measures the trader's protection, not a limit hit rate

The original design counted swaps that landed exactly on the trader's
minimum output.

Reason: that was wrong. A Uniswap V3 transaction reverts when the output
falls below the trader's own minimum, so a successful trade can never
violate its bound, and a hit count would always be zero. What is
observable is how much downside the order accepted and how much of that
allowance was used.

Cost: the metric is less quotable. It is also the first thing a reviewer
would have found wrong.

## D11. The trader's bound is located empirically where the interface is
not public

For functions without a published interface, every 32 byte word of the
calldata is tested against the output the swap actually produced. A
position is accepted only when it is consistent with the outcome in at
least 99% of its non zero samples, when the ratio of realized output to
candidate stays between 0.5 and 20, and when it clearly beats the runner
up.

Reason: most of the flow on Arbitrum One arrives through private
executors and limit order contracts. Their interfaces are not public, and
the bound is the most interesting thing about their orders.

The magnitude band matters more than it looks. Without it, a deadline
satisfies the consistency test in every sample, because a timestamp is
smaller than any token amount, and the first version of this analysis
classified five deadlines as slippage bounds.

Cost: the procedure is a measurement technique, not a proof. The positions
are therefore discovered on one half of the window and checked on the other,
disjoint half, and the held-out consistency rate is published.

## D12. Venues are data, and unknown venues stay in the registry

The venue registry lives in `execution_index/venue.py` and is published as
`data/venues.json`. Every entry records the code size read on chain and
the evidence for the label.

Reason: three malformed addresses were in the first version of the
registry, including one with forty one hexadecimal digits, and they would
have silently classified nothing. A registry that is data can be audited.

Addresses whose operator is not public are kept under an explicit label
rather than dropped, because their share of the flow is part of the result.
Addresses that are not in the registry at all are reported as
`unlabeled_router` with the address attached.

## D13. The collector is append only

Raw records are never deleted and never rewritten. A collection window
overlaps the previous one so that a missed cycle does not create a
permanent hole, and the metric loader de-duplicates on pool, transaction
and log index.

Reason: the repository is the database. A history that can be rewritten is
not evidence.

## D14. The measurement is separated from the tool

The index is the artifact. Check is a view over it.

Reason: a product that owns its data is a product that controls its
numbers. The tool reads the published distribution and holds no keys and
no funds.

## D15. No travel, no paid infrastructure

The founder does not travel and the project spends nothing.

Reason: the prize structure that is reachable without travel, the
General Category and the Promising Products track, is worth more than the
Founder House award that is not. And a zero budget project is reproducible
by anyone.

## D16. English only, no emoji, no marketing adjectives

Reason: the judges are reading a measurement artifact. Every sentence in
this repository is either a definition, a number with its window, or a
limitation.

## D17. The shortfall is rounded once, at the end

The implementation of the shortfall used a floor division, which truncated
every value towards negative infinity before the sign was applied. The
bias was small, at most 0.001 basis points, and it was in the direction that
makes execution look better than it is.

Reason: the defect was found by the second implementation in `validation/`,
which computes the same quantity with exact rational arithmetic. One swap of
3,323 sat within a thousandth of a basis point of the one basis point
threshold and was counted on the wrong side of it, which moved a published
share by three hundredths of a percentage point.

The fix is to compute the shortfall as an exact rational number and round it
once, at the end, to four decimal places, with halves away from zero. The
published aggregates and the published row table carry four decimal places,
and the prose quotes the same figures, so the reader sees one number rather
than a prose number and a table number.

Cost: every published figure moved in the fourth decimal place, and the
reader has to diff the snapshots to see it. That cost is smaller than the
cost of publishing a measurement that is biased in the flattering direction.

The definitions did not change. No threshold, no filter and no fee treatment
changed. The pre-registration commit and its tag are unchanged.

## D18. The second implementation is by the same author, and is labelled so

`validation/independent_m1.py` is a second implementation of M1 that shares
no code with the production package.

Reason: it is the only cross check available at zero cost, and it found a
real defect that the production test suite did not catch.

Cost: it cannot catch a misconception held twice. The report, the README and
the paper all say "by the same author" wherever the cross check is
mentioned, and the request for an external reimplementation stays open in
`CONTRIBUTING.md` and in `METHODOLOGY.md` section 5.5.

## D19. The archive is the database, and the raw record is never rewritten

The collected windows are compressed into `data/archive/` and committed. The
metrics, the snapshot and the figures are all rebuilt from the archive
alone.

Reason: the collection runner is a fresh checkout every time, so the only
state that survives between the cycles is what is committed. The first
version of the pipeline archived the raw window and deleted it, and the
next cycle computed the metrics over its own window only, which would have
published a series of disconnected snapshots rather than an index.

The same reason decides that the trader's output bound is decoded when the
dataset is read, rather than being written into the raw record. The raw
record keeps the transaction calldata, and the decoding is a function of
that calldata and of the current profiles. Decoding at load time means
the archive never has to be rewritten when the decoder improves, and the
improvement shows up as a diff of the derived rows on the same block range,
which is what the audit trail is for.

Cost: the dataset is read twice per computation, once to count the swaps
in each transaction and once to build the rows. The memory cost is bounded,
because the records are streamed rather than held.

The consequence that matters for the reader is that a gap in the series is
published. Every window records the block range that was asked for, the
snapshot lists the ranges that were covered and the blocks that were
missed, and a gap is never silently skipped.

## D20. The collection log requests are chunked and the pools are read in parallel

A single `eth_getLogs` request over a long window is rejected by the
public endpoint, because it matches more logs than the endpoint will
serve. The requests are therefore split into blocks of twenty thousand,
and a window of any length can be collected without losing a period to a
rejected request.

The pools are queried a few at a time. The endpoint is public and free, so
the collector stays polite rather than fast, but a catch-up window after a
missed cycle has to finish inside the workflow timeout.

Cost: a long catch-up window needs more requests, and the transaction
lookups are the slow part. A window that is too large to finish inside the
timeout is collected again by the next cycle, from the same state, so
nothing is lost and the series catches up over several cycles.

## D21. The fee tier is read through an endpoint that serves the archive

The public Arbitrum endpoints serve state for roughly the last ten thousand
blocks and nothing older, so `fee()` cannot be read at the block of a swap
that was collected more than a few minutes ago. The first published window
carries 898 swaps whose fee was the nearest available reading rather than
the fee at the swap's own block.

Reason: the fee of a pool with a dynamic tier can change, so an
approximation is an approximation, and the excess shortfall, which is the
cost beyond the disclosed fee, inherits the error. A second public
endpoint serves the archive, and the fee of every swap in a window
collected days ago is then read exactly, at the block of the swap itself.

Cost: the fee reads no longer use the batched endpoint, so they are one
request per pool, a few at a time. The window takes about a minute longer
to collect, which is the price of an exact fee.

## D22. The archive is compressed with LZMA, and the collection checkout is sparse

The archive grows by several megabytes a day, because every record carries
the transaction calldata. LZMA is about a third smaller than gzip on this
data, and both are in the standard library.

The collection workflow checks the repository out sparsely, with a partial
clone. The job only adds a window to the archive, so it does not need the
archive itself, and a full checkout every ten minutes would download the
whole archive over and over.

Cost: the collection job cannot read the archive, so it cannot check the
series for gaps. The snapshot job, which runs once a day, checks the whole
series and publishes the coverage.

## D23. The series is read as a stream and the metrics are computed from columns

The collection runs every ten minutes and the series grows without bound.
The first implementation of the metric computation held every swap and
every derived row in memory, which cost about 2.6 kilobytes per swap. At
the rate the series was growing, a series of ten million swaps would have
needed about 26 gigabytes, and the daily snapshot job runs on a free
runner with 7 gigabytes.

The reader now works in three parts.

*The dataset is read in block order.* The windows are swept in ascending
block order. Where two windows cover the same blocks, the later
collection wins, which is the same rule the de-duplication always used.
The records of a block are held while that block is read and released
afterwards, so the reader holds one collection window whatever the length
of the series.

*The metrics are accumulated in columns.* The values that the metrics need
are kept in compact arrays rather than in dictionaries, and the row table
is written while the series is read. The memory the computation needs is
about 140 bytes per swap, which is a series of ten million swaps in about
1.4 gigabytes.

*The numbers are unchanged.* Every section of the published summary is
byte identical before and after the change, and the test suite checks
that the streaming path and the row based path agree. The one visible
difference is the order of the rows in the published table, which follows
the chain rather than the pools. The tie break in the table of unlabelled
destinations was made a property of the data rather than of the order in
which the swaps were read, so it does not depend on the implementation.

Cost: the computation is a little slower, because every group of values
is sorted to find its percentiles, where the earlier implementation sorted
once and reused the result. The measurement is unchanged.

## D24. The bound profiles are derived from a fixed prefix of the series

The profiles that locate the trader's minimum output in the calldata of
routers with no published interface were derived from everything collected
so far. The series grows every ten minutes, so the profiles changed every
time it grew, which changed the way a trader's bound was decoded and
therefore the published M3 numbers. A published number that moves under
the reader's feet, because the method is applied to a moving sample, is
not a pre-registered measurement.

The discovery sample is now the first 12,000 transactions of the series in
block order, and the held-out sample is the next 12,000, disjoint from it
and adjacent to it. The prefix of the series does not change, so the
profiles do not change. The script reads the series as a stream, so its
memory does not grow with the length of the series either.

The method's own rule is now enforced in the code: a profile whose
held-out sample reaches a different conclusion, about a different word, is
discarded, and the discarded profiles are published beside the surviving
ones. Two candidates were discarded on the first run of the rule.

Cost: a profile for a selector that only appears much later in the series
will not be discovered, because the discovery sample is a prefix. That is
the price of a stable method, and it is paid knowingly.

## D25. A collection window can be collected again, and the later collection wins

The first window was collected before the endpoint that serves archive
state was used, so 898 of its 4,835 fees were the nearest available
reading rather than the fee at the swap's own block. The same block range
was collected again with the better endpoint. The archive keeps both
collections, because the archive is append only, and the dataset layer
resolves them by the rule that already existed: the later collection of a
swap is the one that counts.

This is not a rewrite of history. The window that was superseded stays in
the archive, the reader can see which collection a record came from, and
the published coverage reports the provenance of every fee. The collector
can now be asked for an explicit block range, and a window collected that
way does not move the state of the series.

Cost: the archive holds the same block range twice, about 600 kilobytes
for this window. The alternative, rewriting the archive, would break the
property that makes the archive the database.

## D26. The daily snapshot and the published snapshot are separate artifacts

The daily snapshot is the automatic, dated record of what the whole
collection series measured on that date. The published snapshot is the
deliberate publication that the figures, the documents and the Check page
quote. They were written to the same place, so a publication and a daily
snapshot on the same day would have destroyed one of them.

They now live in separate places: `snapshots/<date>` is the series
snapshot and `snapshots/published/<date>` is the publication, and the
derived artefacts under `data/derived` are rewritten only by a
publication. The daily workflow is unchanged in what it measures; it
writes the series snapshot and leaves the published derivation exactly as
it was.

The publication covers the whole collection series rather than the first
window, because the published artifact should be the index over
everything collected so far rather than over one early sample. The
published numbers therefore moved, every document that quotes them was
updated, and the diff between the two publications is published with them.

Cost: a reader now has two families of snapshot to choose from. The names
say which is which, and the publication says in its first paragraph that
it is the one the documents quote.

## D27. The storage rule is fixed in advance, with a threshold

The archive is the database and it grows with the chain, not with the
schedule: every swap in every covered block is one record, and the
measured rate is about 12.9 MB a day compressed, about 127 bytes a
record. At that rate the series reaches 500 MB in about five weeks and
one gigabyte in about eleven, which is the buildathon's length.

The archive is therefore given a rule now, rather than a decision later.
When the archive passes 500 MB, the transaction calldata is dropped from
the windows collected after that date. The threshold is fixed here, in
advance, so that the rule cannot be chosen to flatter a result.

What the rule does and does not change is measured rather than assumed.
The decoded trader's bound is already stored with every record, and the
calldata is about 35 percent of the compressed archive. The measurement
was made by copying the archive, removing the calldata from every record
of the copy and recomputing: M1, M2, M4, M5 and the fee sensitivity are
identical, and M3 changes, because the stored decoding of the windows
that were collected before the empirical profiles were rebuilt does not
carry the bounds those profiles locate.

So the rule is not applied to the windows that are already in the
archive. It applies to the windows collected after the threshold is
reached, and for those windows the stored decoding and the decoded
decoding agree, which is checked rather than assumed. The check is a
script: `python scripts/check_calldata_pruning.py` computes the metrics
twice over the same windows, once with the calldata and once with it
removed, and prints the sections that differ. It runs in continuous
integration.

The measurement also found a defect that the rule depends on. The
collection workflow checks the repository out sparsely, and the sparse
checkout did not include the file that holds the empirical profiles. The
collector therefore decoded the trader's bound without them, so the
bounds that the profiles locate were not stored with the records. The
published numbers were never affected, because the reader decodes the
bound again when it loads the dataset, but the stored fields and the
decoded fields disagreed. The checkout now includes the file, and a test
checks that every file the collector reads is in it.

The cost is real: after the threshold, a decoder that improves cannot be
applied to the old windows without fetching their calldata again. The
collector can fetch it, by block range, from the chain, and the
transaction hash of every record is in the archive. The cost is paid
knowingly, and it is smaller than the alternative, which is a repository
that cannot be cloned.

The rule is applied by the collector, not by a person. The collector
measures the archive before it collects, and when the measurement says the
threshold has been reached, the windows it writes from that point on do
not carry the calldata. Every window records whether it kept its calldata,
so a reader can see which windows the rule applies to. A rule that waits
for somebody to remember it is a rule that is applied on the day somebody
remembers.

The measurement behind this decision is a script, not a claim:
`python scripts/check_calldata_pruning.py` computes the metrics twice
over the same windows, once with the calldata and once with it removed,
and prints the sections that differ. It runs in continuous integration.

## D28. The row table is a release asset, not a committed file

The row table is one line per swap, with the price the swap faced, the
price it got, the shortfall, the fee and the trader's bound. It is about
350 bytes a row before compression and about 75 after, and the series
grows by about a hundred thousand rows a day. Committed, it would add
roughly sixty megabytes to every publication, and the history keeps every
version, so the repository would grow by hundreds of megabytes for a file
that the archive can rebuild in one command.

It is therefore attached to a release, one release per publication, and
the published snapshot carries its SHA-256 and its size. A reader who
downloads the file can check it against the snapshot, and a reader with
the repository can rebuild it exactly with
`python scripts/publish.py --date <date>`, which recomputes the metrics
from the archive, writes the row table, redraws the figures and attaches
the file.

The archive itself stays in the repository. It is the evidence, it is
append only, and it is what makes the claim that a fresh checkout
rebuilds every published number true.

## D29. The collection chain dispatches itself, and the schedule is the backstop

GitHub delays scheduled workflows when the platform is busy. The series
was measured with gaps of more than an hour between windows, and a gap is
a hole in the measurement: it is published as a gap, but a hole in the
evidence is a hole in the evidence.

Every collection run now dispatches the next one, at the next ten minute
boundary. A dispatch made with the repository token does create a new
run, which is the exception the platform documents, so the chain needs no
secret and no account. The schedule remains, on the half hour, as the
backstop that restarts a chain that has stopped. A failed run dispatches
the next one as well: the schedule was measured with delays of up to one
and a half hours, so a chain that stopped with a failure would leave a
hole in the series for that long, and a hole in the evidence is a hole in
the evidence. The failures are visible in the Actions tab, so a broken
chain is visible rather than silent.

The window bound was raised from 20,000 blocks to 50,000. The chain
advances about 8,000 blocks in ten minutes, so the bound now covers a
missed cycle and a backlog is caught up in a few windows instead of
thirteen.

Cost: the chain holds the shared write lock while it waits for the next
boundary, so the daily snapshot waits for it. That is at most ten
minutes, once a day.

## D30. The published index is also a contract on a testnet

The measurement is the artifact, and a measurement that exists only in one
repository can be argued with. The published index is therefore published
on chain as well: a contract that carries a dated publication with the
numbers, the digest of the snapshot they came from, the method in one
line, and the pool table. Every publication keeps the one before it, so
the history of the index is on chain and not only in the git history.

The contract does not compute anything. It stores what the collector
measured, it accepts a publication only from the publisher, and it answers
one question: what did a swap of this size in this pool cost, against the
price that was quoted. The answer is the median and the tail of the excess
shortfall, the part that no fee table explains.

The deployment is scripted rather than clicked, because the project has no
build step and no dependencies. The transaction is signed by the standard
library, with the deterministic nonce of RFC 6979, so the signature is
reproducible and can be checked against published vectors. The numbers are
computed from the archive by the same code that produced the publication,
and the contract is read back and compared with the published ones before
the deployment is recorded. A deployment that does not reproduce the
publication is not a deployment.

The contract is deployed on Arbitrum Sepolia and on the Robinhood Chain
testnet, both at zero cost, and the measurement itself stays on Arbitrum
One. The wallet that publishes it holds testnet funds and nothing else,
and its key never leaves the machine: it is written to a file that git
ignores.

Cost, stated plainly: a contract is a frozen copy of a publication. It
cannot be updated without a new publication, and a reader who wants the
latest has to look for the highest publication number. That is the point.
The index is dated, and the date is part of the claim.

## D31. The calldata stays until the threshold, and the archive says what it costs

D27 fixes the rule: when the archive passes 500 megabytes, the transaction
calldata is dropped from the windows collected after that date. D31 fixes
what happens before that, and it is the opposite of what is convenient:
the calldata stays.

The measurement is in the archive itself, and it is now published with
every snapshot. The archive holds about 125.6 bytes a record, the chain
runs at a measured 0.306 seconds a block, and the archive therefore grows
by about 9.8 megabytes a day for the published set of windows. At that
rate the published set reaches the 500 megabyte threshold in about
fifty-three days from the publication, and the whole archive, which is
already larger, reaches it sooner.

The question this decision answers is what the rule would cost if it were
applied early. It was measured, by computing the metrics twice over the
same windows, once with the calldata and once with it removed:

| What the calldata is worth | With it | Without it |
|---|---|---|
| Recoverable trader bounds (M3), published set | 305 | 305 |
| Recoverable trader bounds (M3), whole archive | 1,185 | 1,185 |
| M1, M2, M4, M5 and the fee sensitivity | unchanged | unchanged |

The bounds do not disappear from the measurement when the calldata is
removed: the reader uses the decoding that is stored with the record when
there is no calldata to decode. The measurement over the archive as it
stood before the first window was collected again showed the opposite:
389 recoverable bounds with the calldata and 58 without, because that one
window had been collected with a sparse checkout that did not carry the
empirical profiles, so the bounds those profiles locate had never been
stored with its records. The window was collected again, the later
collection won, and the difference is gone. The check that found it is
still in the test suite, because a window collected in the future with a
broken checkout would bring it back.

What the calldata still buys is the ability to ask a new question later.
A decoder that improves in February cannot be applied to a window whose
calldata was dropped in January, unless the calldata is fetched again
from the chain.

Fetching it again is possible, because every record carries its
transaction hash, and the collector can read a transaction by hash. It
is not free: it is one request per transaction, on a public endpoint, for
every window that was collected without its calldata.

So the rule stands as it was fixed, and the archive publishes the number
that will trigger it. The decision is not "the calldata is worth keeping
forever" and it is not "the calldata is worth nothing". It is: the
calldata is kept while it is cheap relative to the threshold, and the
point at which it stops being cheap is a number that a reader can check.

One more consequence, which is the reason the cost is published with
every snapshot rather than once in a decision log. A reader who wants to
know whether the series is still clonable can read the size of the
archive, the rate it grows at, and the day it will pass the threshold.
The answer is a measurement, and the measurement moves every day.

## D32. The integer amounts are written as decimal strings, from December 15, 2026

The project has said since the beginning that the integer amounts are
stored as decimal strings, because JSON has no integer type and a parser
that maps a number to a double loses the last digits of an amount of a
hundred thousand dollars in eighteen decimals. The policy was right and
the implementation was not: the collector wrote the amounts as JSON
numbers, and the windows collected before December 15, 2026 still hold
them that way.

The reader was never affected, because it converts to integers before it
computes anything, so no published number moves. What is affected is the
reader of the raw archive who is not using this project: a parser that
uses doubles will lose the last digits of the amounts in the early
windows.

So the collector writes them as strings from now on, the golden fixtures
were converted to the same form, and the reader accepts both, so the
archive is one series rather than two. The conversion of the fixtures is
lossless and was checked: the values did not change, only their type,
and the replay against the chain still passes.

The cost of doing it now rather than at the start is that the archive
holds two forms of the same field, and the reader has to know about both.
The cost of not doing it is that the archive cannot be read exactly by
half of the readers who might try, which is the thing the policy exists
to prevent.

That cost was paid on December 15, 2026 and then paid back.
`scripts/normalize_archive_amounts.py` converted the early windows, and
the conversion is checked rather than asserted: every record is read as
an integer, the rewritten record is read again, and the two are compared
field by field before the window is put in place. The published
measurement did not move by a single digit: the row table of the
publication is byte identical before and after, with the same SHA-256.

The archive is one series now, in one form, and the reader accepts
both forms anyway, because a reader who has an old checkout should not
be locked out of it.

## D33. The threshold shares are counted on the exact values, not on the published ones

A shortfall is published rounded once, to four decimal places, because a
published number should be a number a reader can check. The threshold
shares were derived from those rounded values, which means the
comparison against a threshold was made on a rounded number.

A swap whose exact excess is 1.00004 basis points is worse than one basis
point. Its published value is 1.0, and 1.0 is not worse than one basis
point. The published share therefore disagreed with the definition by
whatever the boundary swaps were worth, and it disagreed with the
independent implementation, which compares exact rational numbers and
rounds nothing before the comparison.

The share is now counted on the exact value: the rational number of basis
points is compared with the threshold as a rational number, and the count
is what the published share is built from. The published values still
round once, at the end, and the row table still carries the rounded
value, because that is what a reader compares against.

The change moves one published figure: the share of swaps worse than one
basis point, from 22.507 percent to 22.509 percent over 114,125 headline
swaps. Three swaps sit within half of the last published digit of the
threshold. No definition, threshold, filter or fee treatment changed, and
the change log in `METHODOLOGY.md` records it.

The lesson is worth keeping: rounding once at the end is a promise about
the output, and every comparison inside the computation has to be made
before that rounding, or the promise is broken in the place where it
matters most.

## D34. Every publication carries a label, and a published row table is immutable

The first publications were addressed by their date. The series grows
every ten minutes, and a second publication on the same day overwrote
the first one: the snapshot files, the release tag and the row table all
carried the same name, so a reader who downloaded the row table of the
morning and came back in the evening found a different file under the
same address, and the digest in the snapshot no longer matched it.

A publication that can be overwritten is not evidence. So a publication
is addressed by a label: the calendar date for the first publication of
a day, and the date with the time, `YYYY-MM-DDTHHMMSSZ`, for every
publication after it. The label is the name of the snapshot files, the
tag of the release that carries the row table, and the string that the
documents quote. It sorts lexicographically in the order the
publications were made, which is what lets the diff of a publication be
against the one before it.

The publication is pinned to the windows it was computed from. The
series keeps growing around it, so the publication names its windows and
the reader recomputes it from exactly those windows. A publication is
therefore reproducible while the archive moves.

And a publication is immutable. `scripts/publish.py` refuses to publish
over an existing label when the result would differ from what that label
already carries, and it refuses to replace a release asset unless its
digest is the one the publication records. The first publication of
December 15, 2026 keeps the file it was published with, and the second
publication of the same day is a second release with a second file.

The cost is a label that is longer than a date and a reader who has to
copy it rather than type it. The benefit is that every number the
project has ever published is addressable, and that the promise "run it
yourself" has a meaning that does not change under the reader's feet.

## D35. Exactly one link of the collection chain may dispatch the next run

The collector runs in a chain: every run dispatches the next one at the
next ten minute boundary, and a schedule is the backstop that restarts
the chain when it breaks. The chain forked. Every scheduled run also
dispatched a successor, every successor dispatched another one, and four
lines collected the same blocks at every boundary. One line collected the
window and the other three were cancelled by the concurrency group.

The series was not wrong. A window that is collected twice is
de-duplicated by the archive, and the later collection wins, so the
published numbers were the numbers of one series. The cost was elsewhere:
the minutes were spent four times over, the history carried duplicate
windows, and the storage rule was measured against an archive that grew
faster than the chain.

Cancelling the extra links by hand does not work, and that was the part
that was not obvious. The dispatch of a run happens at the end of a step
that waits for the ten minute boundary, and a cancelled run still
finishes the step it is in. The four cancelled links went on dispatching
their successors.

So the rule is in the run. The dispatch is claimed: the claim is a
counter in `data/dispatch.json`, and the claim is pushed to the branch.
A push is the compare and swap. Of two links that read the same counter
and write the same next value, exactly one push is accepted, because the
other one is not a fast forward; the link whose push was refused pulls,
reads the counter again, sees that another link has claimed the dispatch,
and does not dispatch. The chain collapses to one line by itself, and
the counter is published with every cycle, so the history of the chain is
in the repository rather than in the Actions tab.

The schedule is the backstop and not a second chain. It reads the
heartbeat of the chain first, which is the time of the last collection,
and it does nothing at all while the chain is alive. It fires every ten
minutes, off the minute, because GitHub delays scheduled workflows when
the platform is busy and the delay was measured at up to twenty minutes.

The cost is a file and a push in every cycle. The benefit is a series
that is collected once, by one link, and a history that says so.

## D36. The Flashbots grant programme is paused, so the route is collaboration

The plan carried a Flashbots application with a deadline of February 7,
2027 and a payout of $15,000, on the strength of a second-hand note. The
source was read directly on December 15, 2026. The repository says that
"grant giving through FRP is currently paused, but we remain open to
collaboration through the program", and the proposal template says that
"FRP is currently paused, so new submissions will not be processed".

So the deadline was invented and the money is not on offer. The route that
survives is the one the process document names: opening an issue in the
research repository is a way to signal interest and demonstrate
qualification as a contributor. One issue, one account, no form, and no
window to miss.

The fit was also overstated. The earlier line, "our ordering effect and
per venue results are exactly a value chain measurement on an L2", was
wrong: the project measures the retail trader line of the value chain on
one chain. It does not measure block speed, sequencer revenue, arbitrage
frequency or liquidity provider losses, so it cannot answer FRP-56's three
research questions on its own, and it does not attribute sandwiches, so it
cannot answer FRP-43's either. It is a contribution to the Arbitrum arm of
FRP-56, and it says so.

The rule that follows is the one the rest of the plan already follows for
the Buildathon prize table: every prize claim names its source and its
date, because a plausible second-hand figure is the easiest kind of number
to be wrong about. The full reading is in `docs/planning/FINDINGS.md` F19.

What is left of the route is worth keeping for a second reason: the
proposal template asks for a literature review, and the paper needs one
too. That is now the largest writing task the project has.

## D37. The novelty claim is narrowed to what the literature supports

The repository said the project was "the first public, reproducible
measurement of how swaps actually execute on Arbitrum". A literature
review written on December 15, 2026, with every source verified against
its publisher, does not support that sentence.

The closest work is close. Adams, Chan, Markovich and Wan measured the
cost of trading on a DEX for two Uniswap pools on Ethereum, decomposed
slippage into benign and adversarial components, and introduced a
reordering slippage measure that needs no quoted price and no mempool.
Austin Adams compared gas-adjusted execution across layer two chains,
including Arbitrum. Torres and colleagues measured MEV prevalence, profit
and competition across Ethereum, Arbitrum, Optimism and zkSync over nearly
three years. Messias and Torres measured Arbitrum's Timeboost over 48.5
million express lane transactions. Chen and colleagues measured
high-frequency swapping on Arbitrum over eighteen months. Chemaya and
colleagues published a daily index of Uniswap activity across networks
that includes Arbitrum. The paper's own first draft, before the review,
was one of the places that overclaimed.

The claim that survives is narrower and still worth making: the first
continuously published, pre-registered, per-swap execution quality index
on Arbitrum One, with the disclosed fee separated from the rest of the
cost, the reference price reconstructed from the chain, and the
distribution readable by the trader before the trade.

Four properties are what separate an index from a measurement, and the
review is what established that they are the right four: continuous
publication, pre-registration, a reference price that comes from the
chain rather than a user interface, and delivery to the person about to
trade.

The review is `paper/references.md`. It states how the search was run,
what it did not cover, and which two claims it forced the project to
give up. `DECISIONS.md` is the place where a claim changes, so the
correction is recorded here as well as there.

## D38. The request for an independent implementation becomes a task with an input and an expected output

The project has asked for an independent implementation of M1 since the
beginning, and it is the contribution it asks for most strongly. The
request was a request: a paragraph in `CONTRIBUTING.md` and a line in
`METHODOLOGY.md` section 5.5. Somebody outside the project could have
acted on it, but only by reading the whole methodology, choosing a pool
and a day, working out the precision rules from the production code, and
building their own expected values. In practice that is a request that
only a reader with a lot of patience acts on, and the project wanted the
contribution more than it wanted the credit for asking.

So the task is written down. `docs/REPRODUCE-M1.md` is the specification:
one pool over one block range on Arbitrum One, the input file in
`data/repro/`, the expected per-swap output, the expected summary, and
every rule that changes a number. The rules are the ones the production
code follows, and they are stated exactly: the reference price is the
price the previous swap in the same pool left behind, both prices are
exact rationals, the shortfall is rounded once at the end to four decimal
places with halves away from zero, the percentile is the nearest rank
percentile, and the threshold shares are counted on the exact values
rather than on the rounded ones.

Three properties make the package worth more than a document.

1. **The input is chain data and nothing else.** No calldata, no USD
   price history, no derived field, so an implementation cannot lean on
   any of this project's machinery.
2. **The expected values are the production values.** The task package
   was cross-checked against the production pipeline over the same pool
   and the same range, and the headline statistics agree exactly: 2,421
   swaps above the floor, a gross median of 5.2651 basis points and an
   excess median of 0.2651 basis points. A disagreement is therefore a
   disagreement about the production pipeline, which is the thing worth
   finding.
3. **The package carries a third implementation.** The test suite holds
   an independent implementation, written with exact rational arithmetic
   and written differently from the production code, and compares it
   against every row of the expected table. So the task is checked before
   it is handed to anybody.

One decision is worth naming: the task covers the metric as published,
including the pre-registered notional floor, and it publishes the
unfiltered distribution beside it. The input carries the token price the
collector recorded, frozen, so that the floor can be applied without a
price feed. No notional in the task is within twenty cents of the floor,
so no implementation can disagree with another about which side of it a
swap falls on because of floating point.

The standing rule, which came out of the Flashbots correction, applies
here too: a request that names what it wants is worth much more than a
request that names a wish.

## D39. A commercial competitor exists, the claim is narrowed again, and the reference price is measured rather than asserted

On December 16, 2026 the second pass at the grey literature found a
published product that measures execution quality on Arbitrum and sells it:
ClearTrace. It publishes an open dataset with a DOI, a dated and hashed
scorecard per edition, and a written methodology, and it reports, for the
Uniswap DEX baseline on Arbitrum, a median absolute per-fill gap of 14.62
basis points over 562,227 trades, sliced by aggregator and by originating
frontend. It covers Ethereum, Base, Arbitrum and Optimism.

The first review missed it, because it searched arXiv and Crossref and
declared the grey literature gap open. The gap was real, the search was
not enough, and the project said so in the limitations file before it
knew. That is the correct order of operations, and it does not make the
miss harmless.

**What the competitor is better at.** It is better at attribution. Its
four frontend attribution vectors are more developed than this project's
venue classification, its sample is larger, and it is resourced like a
business rather than like a project. The project says that plainly and
does not present itself as the better version of somebody else's company.

**What is different, and it is checkable.** Four things, each verifiable
against ClearTrace's own published material:

1. **Every swap is published, not a median.** The published artifact is
   the per-swap row table, with the tails and the coverage, for free.
   ClearTrace's public artifact is the median per cell.
2. **The fee is separated on every row.** ClearTrace's own dataset note
   says its on-chain column scores integrator fees as execution cost and
   cannot separate them, and its fee/MEV/residual decomposition exists
   only in a forward-captured quote sampler and is unavailable on 35.8
   percent of its rows. This project reads the fee on chain at each
   swap's own block and separates it from the rest of the cost on every
   swap it measures.
3. **The reference price comes from the chain.** ClearTrace uses a minute
   oracle; this project reconstructs the pre-swap mid from the previous
   swap event in the same pool, which is exact for Uniswap V3.
4. **The method was fixed before the numbers.** ClearTrace freezes and
   hashes its snapshots and versions its methodology, which is the same
   discipline applied after the measurement rather than before it. This
   project committed the definitions, the thresholds and the filters
   before the final numbers existed, and the commit hash is in the
   repository.

**The claim, restated.** The project does not claim to be the first
measurement of DEX execution cost on Arbitrum, and it does not claim to be
the first continuously published execution quality index on Arbitrum. It
claims a set of properties, each of which can be checked against the
competitor's own published material: a continuously published, pre-
registered, per-swap execution quality index on Arbitrum One that separates
the fee the pool charged from the rest of the cost, reconstructs the
reference price from the chain, publishes the whole distribution rather
than a median, covers the swaps nobody can attribute, and is free and
reproducible offline. The word "first" is not in the claim, because the
evidence does not support it.

**The new analysis, which is the part that earned the finding.** The
project did not answer a competitor with adjectives. It measured the
construction. `scripts/reference_sensitivity.py` runs the same swaps,
over the same published windows, with the same exact arithmetic, against
two references: the previous swap in the pool, and the pool's own price
as of the start of the minute the swap fell in, which is the idea behind
an oracle reference. On the Uniswap v3 pools above the notional floor,
the median absolute gap moves from 5.4100 to 8.5929 basis points, a shift
of 3.1829. The median excess shortfall the project exists to measure is
0.4634. The measurement convention is therefore worth roughly seven times
the quantity being measured.

That is the strongest argument this project has for stating its reference
price explicitly, fixing it before the measurement and publishing the
sensitivity: without it, the two published numbers, 5.38 and 14.62, look
like a disagreement about the market, and they are not. They are mostly a
disagreement about what to measure a swap against. Three named
differences remain between them, and the paper states them: the size and
depth of the two universes, the absence of a notional floor here, the
different windows, and the fact that ClearTrace's oracle is a market-wide
price rather than the pool's own price. The project does not claim to have
reproduced ClearTrace's number, because its universe, its window and its
oracle are not published at the level a reproduction would need, and the
paper says so in the same paragraph.

**What did not change.** No metric definition, threshold, filter or fee
treatment changed, and no published number moved. The publication
`2026-12-15T095811Z` is the same artifact with the same digest. This is
an addition to the paper and a correction to a claim.

`paper/references.md` carries the competitor as R31, with the search that
found it and the limits of that search. The paper's section 2 names it,
section 5.9 carries the measurement, and the threats to validity table
carries the row that says the number was not reproduced.

## D40. The publication is on chain on both testnets, and the deployment was read back

On December 16, 2026 the wallet was funded on both testnets and the
publication was written on chain on both.

| Network | Chain ID | Contract | Explorer |
|---|---|---|---|
| Arbitrum Sepolia | 421614 | `0xcC38F304c32c3A701E24Cb7adC76A4BD0fbdeB1D` | https://sepolia.arbiscan.io/address/0xcC38F304c32c3A701E24Cb7adC76A4BD0fbdeB1D |
| Robinhood Chain testnet | 46630 | `0xcC38F304c32c3A701E24Cb7adC76A4BD0fbdeB1D` | https://explorer.testnet.chain.robinhood.com/address/0xcC38F304c32c3A701E24Cb7adC76A4BD0fbdeB1D |

The address is the same on both chains, and that is not a copy and paste:
the contract address is derived from the publisher and the nonce, and the
publisher and the nonce are the same on the two chains. The publisher is
`0xF625594382309B423921A5ED11031d1968069A3a`, the wallet that holds testnet
funds and nothing else.

Each contract carries the publication `2026-12-15T095811Z`, the snapshot
digest `be4bac6588c524304b208781ee2715d9f24786326e716e88b9267c85dcd6a01b`,
the method in one line, the headline, the market buckets and the pool
table for 39 pools and 174,030 swaps.

**The deployment was read back, not assumed.** After the writes, the
script read the contract from the chain and compared it with the
publication: the twelve headline numbers agree, and 113 pool buckets
agree, on both networks. The command that does this is
`python scripts/deploy.py --network <network> --verify-only`, and it
sends nothing. The records are in `data/deployments.json`, and the `Check`
page reads them from there, so the page cannot name an address that does
not carry the publication.

**Two defects were found and fixed while doing it, both in the reading
path and neither in the contract or in the data.** The view helper passed
the output types where the input types belong, so every call in the
verification was mis-encoded; and the string getters were called with the
selector alone, without the publication identifier, so they read
publication zero and returned an empty string. Both would have reported a
deployment that was in fact correct. The lesson is the one the project
already states elsewhere: a deployment that is not read back is not a
deployment, and the read back has to compare the right values.

**What did not change.** The contract, the artifact, the method, the
thresholds and every published number are untouched. The deployment is an
attestation of the publication, on a testnet, and it is labelled that way
everywhere it appears.

## D41. A private key that reaches a chat is burned

Two private keys were pasted into the chat while checking which wallet a
faucet claim had reached. Both derive to wallets that hold nothing, on
both testnets, and neither was used. The wallet that holds the funds and
that signed the deployments never had its key leave the machine: it is
read from `.secrets/wallet.json`, which git ignores.

The rule this establishes is worth writing down, because it will come up
again: a key that reaches a chat, a ticket or a pull request is burned.
Create a new wallet, fund it from a faucet, deploy again and delete the
old one. `scripts/set_wallet.py` was written for the case where a key has
to move between wallets: it reads the key from the clipboard or from
standard input, writes it into the ignored file, derives the address with
the project's own code so the address is checked against the key rather
than typed by hand, and never prints the key.

## D42. The collaboration route is an issue, and it is open

The grant programme is paused, so D36 said the route is collaboration
through an issue rather than an application. On December 16, 2026 the
issue was opened: <https://github.com/flashbots/mev-research/issues/208>.

The decision is that the issue asks one question rather than presenting a
project: how much of a reported execution cost is the choice of reference
price rather than the execution. It gives the measurement that bears on
the question, the four sub-questions that remain open, and the artifact
that already answers part of them. It also states what the project does
not claim, including the commercial competitor found on the same day and
the three claims withdrawn because of it.

The text as posted is committed in `docs/FLASHOBOTS-ISSUE.md`, so that
what was asked is part of the project and not a post that cannot be
checked later. Nothing is owed by a person: the paper, the dataset and
the code are public and are linked from the issue.

## D43. A figure states the span of its measurement window, not the date it was drawn

The subtitle of every figure carried the generation timestamp of the
summary, truncated to a date. The measurement was identical either way,
but the bytes of the file were not, so a figure regenerated on a later
day failed the reproducibility check that the test suite runs, and that
check failed on December 16, 2026.

The rule this establishes is that a figure states the window it measures,
derived from the collection windows the measurement covers, and never the
moment the file was produced. The three figures now read "2026-12-14 to
2026-12-15" and no number printed on them changed. The finding is in
`docs/planning/FINDINGS.md` F23 and the change log is in `METHODOLOGY.md`.

## D44. A pinned analysis is checked by a script that writes nothing

The reference price sensitivity of D39 is dated and pinned to the windows it
was written against, so that a later publication cannot move it under the
reader's feet. A check that regenerates the file it verifies cannot fail:
it overwrites the artifact and compares the artifact with itself.

The rule this establishes is that a pinned analysis is verified by a
read-only script, `scripts/verify_reference_sensitivity.py`, which writes
the rebuilt analysis to a temporary directory and compares it with the
committed one, and `scripts/reproduce.sh` runs that check with the other
three: the published numbers from the archive, the golden fixtures and the
external reproduction task. The test suite checks the same thing, and
`CONTRIBUTING.md` names the one command a contributor has to run.

## D45. USDG is measured with the index's own method, not mentioned

The buildathon's judging criteria give extra consideration to projects that
integrate Paxos's USDG, and the prizes are paid in USDG. The project's
answer to that is not a mention of USDG in a slide. It is the same
measurement, run on the USDG pools of the frozen universe, with the same
reference price, the same fee treatment, the same exact arithmetic and the
same pre-registered buckets, published as a dated and pinned analysis.

The rule this establishes is that a sponsor's asset is treated like any
other token in the universe: selected by address rather than by name, and
measured rather than asserted. `scripts/usdg_benchmark.py` finds the pools
by the USDG token address on Arbitrum One,
`0x004b506865409877c9fa29bfb1eba929984b9bbc`, and writes
`data/derived/usdg_benchmark.json`; `scripts/verify_usdg_benchmark.py`
checks that the committed file reproduces; the README quotes it in section
7, the paper in section 5.10, and the `Check` page carries the measured
curve of each USDG pool.

The result is not a formality. The two USDG pools differ by a factor of
1,192 in the median excess shortfall, 0.0038 basis points in USDG/USDC
against 4.5301 in USDG/ARB, over 834 headline USDG swaps. The published
metric does not change: this is an additional analysis of the same
publication, pinned to the same windows.

## D46. The pre-trade estimate is measured, and a modelled impact term is removed

The `Check` page carried a constant-product size impact term next to the
measured excess percentile. Measured against the same swaps, that term
overstated the cost of a 10,000 US dollar swap in the deepest USDG pool by
a factor of 1,841 against the measured median gross shortfall, and by
12,812 against the measured median excess. The formula was live on the ten
pools the page listed: on USDC/USDT it put the cost of the same trade at
241.747 basis points against a measured median excess of 0.0653 basis
points, 3,702 times the measurement. A page that is wrong by that factor
is worse than no page, because the whole argument of the project is that
the numbers are measured. The audit that re-derives these figures from the
old page in the repository history is `scripts/old_estimator_audit.py`.

The rule this establishes is that the pre-trade estimate is built only from
measured quantities: the pool's fee, and the measured excess shortfall of
the swaps that pool executed at the selected notional size, over the
committed archive, with the method of the index. There is no modelled
impact term, because the size effect is inside the measurement: the
measurement buckets swaps by size. When a pool has fewer than 30 measured
swaps at a size, the market curve for the same size is used; when that is
too thin as well, the published market headline is used. The page states
which curve it used and how many swaps it holds, next to every number it
shows.

`scripts/pool_buckets.py` writes the curves to
`data/derived/pool_buckets.json`, `scripts/sync_app.py` writes them into
the page, and the test suite checks three things: that the market buckets of
the file are the published M2 buckets and that its headline is the published
M1 distribution, that the page quotes the file and carries no modelled term
beside it, and that the page says where the allowance comes from. The
finding is in `docs/planning/FINDINGS.md` F26.

## D47. Every published number is re-derived by an implementation that shares no code

The published numbers come out of one pipeline, and the test suite calls the
same functions the pipeline calls. A pipeline that is wrong is wrong
consistently, so that arrangement cannot see its own blind spot. The second
implementation of M1 narrows the blind spot over one pool and one block
range. It does not cover the published numbers as a whole, and it re-reads
the chain, so it cannot be run by a reader who only has the repository.

`validation/independent_audit.py` closes the second gap. It reads the
committed archive, re-derives every published number with its own price
reconstruction, its own rounding, its own percentile rule and its own
notional computation, and compares the result with every published artifact:
the coverage counts, the M1 distribution and its threshold shares, the M2
size buckets, the USDG benchmark, the measured size curves, and all 174,030
rows of the published row table, one row at a time. The prices and the
shortfalls are exact rationals where the production code uses hand written
integer cross multiplication.

The result on the current publication: 174 comparisons pass, the worst
difference in a published row is zero, the release asset matches its
published digest and size, and the run takes about half a minute. It is the
eighth step of `scripts/reproduce.sh` and a step of the continuous
integration workflow, which downloads the row table first because it is a
release asset rather than a committed file.

The rule this establishes is that no published number is accepted because
the pipeline that produced it agrees with itself. A number is published when
an independent re-derivation over the committed archive reproduces it. The
audit is not a method change: no metric definition, threshold, filter, fee
treatment or published number changed, and the publication
`2026-12-15T095811Z` is the same artifact with the same digest.

The caveat from D18 applies here too and is not hidden: both
implementations were written by the same author, so an error of
understanding would appear in both and the diff would be clean. The audit
catches a coding error, a stale artifact and a decoding error over the whole
archive. Only an external implementation closes the remaining gap, and
`docs/REPRODUCE-M1.md` still asks for one.

## D48. M3 gets its own independent recount, and the decoder is out of its scope

The rule from D47 is that no published number is accepted because the
pipeline that produced it agrees with itself. The full-archive audit covers
coverage, M1, M2, the row table, the release digest, the USDG benchmark and
the size curves. M3, the trader's own protection, is a different computation
over different columns, and it had no second implementation.

`validation/independent_m3.py` recounts the whole M3 block from the decoded
columns of the row table with its own counting, exact rational headroom
instead of floating point steps, its own nearest-rank percentile and its own
rounding. All 29 published values match, and the partition identity of the
1,645 recovered orders is checked as well. It is the ninth step of
`scripts/reproduce.sh` and it runs on every push.

What it deliberately does not do is reimplement the decoder that recovers
the bound from the router calldata. It starts from the decoded columns, as
the published page does, so a wrong decoding is invisible to it. What it
catches is a wrong aggregation, a wrong filter, a wrong percentile or a
wrong rounding. The decoder's consistency evidence is separate: no
successful swap violated its own bound, which a decoder that mixed up the
arguments would produce.

This is not a method change: no metric definition, threshold, filter, fee
treatment or published number changed, and the publication
`2026-12-15T095811Z` is the same artifact with the same digest.

## D49. The M4 ordering proxy is validated by an exact decomposition, not by traces

M4 reports the ordering effect as the difference of two shortfalls. The
original plan was to bound that proxy against a traced sample, and it cannot
be done: public Arbitrum endpoints serve no traces and no archive state, and
the budget is zero. The offline alternative is exact and stronger for the
question the proxy raises. The shortfalls are multiplicative, so the exact
identity is block = own + pure ordering + interaction, and the published
proxy drops the interaction.

`scripts/m4_attribution.py` computes the three terms independently in exact
rational arithmetic and checks the identity as a rational for every
headline swap: 0 errors over 114,125 swaps. The interaction term is
negligible, with a p99 of 0.0025 basis points against an ordering p99 of
7.37, and the replay of the proxy matches the published M4 block field for
field. The additive reading of M4 is therefore justified, and the analysis
is pinned and reproducible.

This is not a method change: no metric definition, threshold, filter, fee
treatment or published number changed, and the publication
`2026-12-15T095811Z` is the same artifact with the same digest.

## D50. External reimplementation of M1 succeeded on December 26, 2026, and the project stays volunteer-only

The highest-value gap was an independent implementation of M1 by a second
person, written without importing either Python implementation. On
December 26, 2026 it was done: a JavaScript (Node 26.13.0) implementation
reproduced M1 from the spec and the frozen CSV at `ba9296a` (the raw
archive snapshot corresponding to tag `data-2026-12-15T095811Z`).

Results:
- All 2,739 scored rows agree field by field with the Python pipeline,
  including USD notionals and floor flags.
- All summary statistics and threshold shares match (headline and
  unfiltered; gross and excess).
- One documentation defect found and fixed: `docs/REPRODUCE-M1.md` printed
  the decimal `2^64` (`18446744073709551616`) where the formula uses
  `2^192`. Corrected to `6277101735386680763835789423207666416102355444464034512896`
  (`1n << 192n`) with a warning not to type decimals by hand.
- The external set covers blocks 533,063,585–533,113,584 (one seed,
  headline swaps only); its headline medians are gross 5.3745 and excess
  0.2651 bps against the full publication's gross 5.3804 and excess 0.4634
  bps, consistent with a smaller, earlier sample over one pool range.

Budget answer: the project is volunteer-only with zero budget. There is no
budget of 5 USDC on Base for a separate Node checker, and none will be
accepted without a public decision recorded here first. The external
implementation was produced free of charge and remains the property of its
author; the project only records the match and the fixed documentation
defect.

This closes the gap in D47/D48 that only an external implementation could
close. No metric definition, threshold, filter, fee treatment or published
number changed, and the publication `2026-12-15T095811Z` is the same
artifact with the same digest.

## Open questions

| ID | Question | Owner | State on December 16, 2026 |
|---|---|---|---|
| O1 | May a project enter more than one category, and does that affect the ranking? | Needs an answer from the Buildathon organisers. | The official page says the two phases are independent and that a project may apply to the online buildathon, the in-person founder house, or both. Whether one buildathon entry may sit in two categories at once is still open. |
| O2 | Does one submission win one prize, or can it win several? | Needs an answer from the Buildathon organisers. | Open. The page lists a general category, a promising products category and a grants pool for the buildathon, and does not say whether they are exclusive. |
| O3 | Does a deployment on the Robinhood Chain testnet count for the prize reserved for a project building on Robinhood Chain, or does that prize need a mainnet deployment? | Needs an answer from the Buildathon organisers. | The published criteria answer the general deployment question: "Your project must be deployed on an Arbitrum chain to qualify. For example: Arbitrum Sepolia, Arbitrum One, Robinhood Chain, or others." The project is deployed on Arbitrum Sepolia and on the Robinhood Chain testnet. What is still open is the reserved prize, which is stated by chain rather than by network. |
| O4 | Are travel costs covered for the Founder House award? | Needs an answer from the Buildathon organisers. | Open. The page says nothing about travel, flights, hotels or accommodation. The founder house is $235,000 and it is in person, so this decides whether it is reachable at all. |
| O5 | Does the Flashbots Fellowship require the project to be deployed on mainnet? | Needs an answer from the Flashbots programme. | Open, and the question is now low priority: the research repository states that grant giving through FRP is paused, so there is no application to be eligible for. It was read on December 15, 2026 and recorded in `docs/planning/FRP.md`. The collaboration issue is open regardless, `DECISIONS.md` D42. |
| O6 | Does the deployment requirement mean the product's user-facing entry point, or is a published contract enough? | Needs an answer from the Buildathon organisers. | Open. The `Check` page is served from GitHub Pages and the publication contract is deployed on two testnets. Both are published and free, but the judges read "deployed on an Arbitrum chain" as a requirement on the contract, and it is worth confirming that a contract plus a static page satisfies it. |

The contact address for O1 to O4 and O6 is `openhouse@arbitrum.foundation`, and
the questions can also be asked in the Arbitrum Discord. The page and
what it settles is recorded in `docs/planning/FINDINGS.md` F18. The text
to send is written down in `docs/planning/OFFICIAL-QUESTIONS.md`, as an
email and as a five line version for the Discord, so that sending the
questions takes one copy and one paste.
