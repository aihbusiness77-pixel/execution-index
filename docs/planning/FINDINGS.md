# Findings

Evidence log. Every entry records what was measured, how, and what it changed. This file is the scientific record of the project and is referenced by the paper.

## F01: Prototype of the core method, December 13, 2026

### Setup

- Data source: Arbitrum One public RPC, `eth_getLogs` for Uniswap V3 Swap events.
- Pools: three of the deepest Uniswap V3 pools on Arbitrum, selected from the GeckoTerminal pool list by 24 hour volume.
  - USDC/WETH 0.05%: `0xc6962004f452be9203591991d15f6b388e09e8d0`
  - ARB/WETH 0.05%: `0xc6f780497a95e246eb9449f5e4770916dcd6396a`
  - USDC/WBTC 0.05%: `0x0e4831319a50228b9e450861297ab92dee15b44f`
- Window: 120,000 blocks, approximately 8.3 hours of Arbitrum time.
- Method: reference price reconstructed from the previous Swap event in the same pool; realized effective price from the Swap event amounts; shortfall in basis points, signed so positive means a worse outcome for the trader; fee excluded because the Swap event already reports amounts net of the pool fee.

### Results

| Pool | Swaps | Median | p10 | p90 | p99 | Mean | Max | Ordering effect max |
|---|---|---|---|---|---|---|---|---|
| USDC/WETH 0.05% | 4,020 | 0.05 bps | -4.95 | -4.95 | -4.94 | -4.95 | -3.04 | 0.13 bps |
| ARB/WETH 0.05% | 1,952 | 0.05 bps | -4.95 | -4.94 | -4.93 | -4.95 | -4.90 | 0.09 bps |
| USDC/WBTC 0.05% | 2,154 | 0.05 bps | -4.95 | -4.95 | -4.93 | -4.95 | -4.87 | 0.10 bps |

Interpretation note: the net of fee column above is the prototype's arithmetic, which subtracted the 5 bps pool fee a second time. The correct figures are the gross column of the first run: median 0.05 bps, p90 0.05 bps, p99 0.06 to 0.07 bps, maximum 1.96 bps on USDC/WETH and 0.10 to 0.13 bps on the other two pools. Decision D12 records the correction. The table above is retained unchanged as the raw prototype output, with the correction noted, rather than edited.

### Sanity checks that passed

1. Reconstructed reference price for USDC/WETH was 1472.09 USDC per WETH, against an independent public quote near 1477 for the same window.
2. Reconstructed reference price for USDC/WBTC was 47,701 USDC per WBTC, consistent with the prevailing BTC price.
3. Ordering effect was exactly zero for every swap that was the first swap of its pool in its block: 0 violations across all three pools.
4. Total measured swaps 8,126, with 8,126 shortfall records and no decode failures after the signed integer fix.

### What this changed

The initial thesis was that users on Arbitrum are losing meaningful value to MEV and need a protection tool. The data does not support that on deep pools: median execution shortfall is 0.05 bps, and the maximum observed is 1.96 bps. Claiming widespread loss would have failed a judge who asked for evidence.

The thesis was therefore rewritten in `DECISIONS.md` D09 and `README.md` section 2: execution quality is close to optimal on deep pools, the interesting question is where it is not, and the first public measurement of that distribution does not exist.

### Bugs found and fixed during the prototype

| Bug | Symptom | Fix |
|---|---|---|
| Unsigned parsing of int256 amounts | Amounts read as values near 2^256, producing nonsense shortfalls | Decode as two's complement signed integers |
| Double subtraction of the pool fee | Median shortfall reported as negative 4.95 bps | Swap event amounts are already net of fee; do not subtract again |
| Wrong denominator in the ratio | Ratio computed against the product of both reference denominators | Denominator is input amount times reference numerator |

## F02: Capability probe of the public endpoint, December 13, 2026

| Test | Result |
|---|---|
| `eth_getLogs` over 200 blocks, Swap topic, no address filter | 19 events |
| `eth_getLogs` over 2,000 blocks | 226 events |
| `eth_getLogs` over 20,000 block chunks, 120,000 block total | 4,021 events on one pool, no range error |
| `eth_getBalance` at block 100,000,000 | Error: historical state is not available |
| `debug_traceTransaction` on a recent transaction | Error: method does not exist or is not available |
| `eth_call` for `token0`, `token1`, `decimals` at latest | Works |
| Robinhood Chain testnet `eth_chainId` | 0xb626 (46630) |
| Robinhood Chain testnet `eth_blockNumber` | 0x9d1fb10, chain live |

Consequence: the metric must be built forward in time from public logs only. Recorded in D08 and `DATA.md` section 2.

## F03: Name and collision check, December 13, 2026

Recorded in D05. Outcome: `execution-index` is free on npm, PyPI, crates.io, GitHub (as an exact name), and ENS. No crypto or Web3 product uses the phrase as a brand. Semantic collision with the Ethereum execution layer term exists and is handled by the mandatory qualifier in D04.

## F04: Official prize structure, verified December 13, 2026

Buildathon, $100K, all USDG: General Category 1st/2nd/3rd at $30K/$15K/$10K; Promising Products 1st/2nd/3rd at $7K/$5K/$3K; Grants case by case, $30K. Founder House, $235K, in person in São Paulo: Champions $40K/$30K/$20K, Robinhood Chain Founder-in-Residence $30K, Robinhood Chain Innovation Award $25K, Promising Products $10K/$6K/$4K, Grants $70K. Total $335K.

Also verified: solo participation allowed, existing projects allowed, milestone based payouts, top three Buildathon teams earn a place at Founder House, and the Buildathon is fully online with workshops over Google Meet plus the Arbitrum Discord channel.

Consequence: D06 excludes the in person phase from scope.

## F05: Name and venue availability for Robinhood Chain

Testnet chain ID 46630, mainnet chain ID 4663 per third party documentation, official developer docs at `https://docs.robinhood.com/chain/`, faucet and RPC both live. Deployment target confirmed, cost zero.

## F07: First full collection with the final pipeline, December 14, 2026

### Setup

- 47 pool universe frozen in `data/pools.json` (40 head, 7 tail), selected by the rule in the file's own `criteria` block, including the candidate counts and the counts that were kept.
- Collection window: blocks 533061511 to 533081511, then extended to 533083420 by the pipeline run.
- Fee schedules built per pool from on-chain `fee()` reads at several points inside the window.
- Transaction calldata fetched for every distinct transaction and stored in the raw records.

### What this changed

| Finding | Consequence |
|---|---|
| Five pools changed their fee inside a single collection window | A static fee table would have misstated them. The per-block fee schedule is now mandatory, and the residual uncertainty is bounded and published in the fee sensitivity table. The median excess moves by at most 0.099 basis points under the extremes. |
| The dominant private executors carry most of the flow and publish no interface | The trader's own output bound is recoverable for 1.144 percent of swaps, as the first publication measured it. The series published on 2026-12-15 recovers it for 1.973 percent, and the publication of the whole series recovers it for 1.441 percent. This became the paper's central finding. |
| A successful Uniswap V3 trade can never violate its own bound, because the transaction reverts | The original M3, a count of limit hits, would always have been zero. M3 was redefined to measure the downside the order accepted and how much of that allowance was used. Recorded in D10 and in the change log of `METHODOLOGY.md`. |
| Five deadlines were classified as slippage bounds by the first version of the empirical profile search | A deadline is smaller than any token amount, so it satisfies the consistency test in every sample. A magnitude band was added to the search, and the positions are now discovered on one half of the window and validated on the disjoint other half. |
| The Universal Router decoder read `amountIn` as the minimum output | `ExactInputParams` carries the minimum at word three, after the path offset, the recipient and the input amount. Found by the test suite. Fixed, and the multi hop case is now refused rather than guessed. |
| The unlabelled venue share was computed over addresses rather than over swaps | It reported 1.535 percent where the correct figure is 10.924 percent. Fixed; the number of distinct unlabelled destinations is now reported separately. |
| The pool universe's `criteria` block named the candidate counts but not the counts that were kept | The file claimed 50 head pools and held 40. Both counts are now recorded in the file and in the script that writes it. |

### The superseded snapshot

A snapshot dated 2026-12-13 was produced by the earlier pipeline, before the per-block fee schedules, the venue registry and the M3 rewrite existed. Its p90 gross shortfall of 31.149 basis points against the current 6.049 is a change of method, not a change of market, and publishing the two side by side would invite the wrong reading. It was removed rather than presented. The first published snapshot is therefore the one produced by the final pipeline.

## F08: Pre-registration

The method, the reporting thresholds of 1, 5, 10, 50 and 100 basis points, the 100 US dollar notional floor, the fee treatment and the analysis procedures were committed before the first window was published.

| Item | Value |
|---|---|
| Pre-registration commit | `3f2c4ece89d6715291d175bf33bad16ede0cb2fc` |
| Tag | `pre-registration` |
| First published snapshot commit | `74638cd` |
| Method document | `METHODOLOGY.md` |

The commit that carries this hash is the commit that adds the hash, so the tag is the authoritative reference. A reader can verify the ordering with `git log --oneline` and `git show pre-registration`.

## F09: The second implementation of M1, December 14, 2026

### Setup

- A second implementation of M1 was written in `validation/independent_m1.py`, sharing no code with the production package.
- It derives the Swap event topic with its own Keccak-256 implementation, decodes the events with its own decoder, computes the prices with exact rational arithmetic through `fractions.Fraction`, and re-reads the events and the pool metadata from the chain.
- The comparison is strict: the independent implementation does not round its own results, so every published number is checked to be the correctly rounded form of the exact value.

### Results

| Check | Result |
|---|---|
| Swap events re-read from the chain | 4,835 events checked, 0 field mismatches, 0 missing from the archive |
| Pool metadata re-read from the chain | 39 pools checked, 0 mismatches |
| Published statistics against the independent statistics | 0 differences |
| Published rows against the independent rows | 4,796 rows compared, 0 differences |
| Worst row difference | 0.000049992 basis points, which is the rounding tolerance itself |

These are the numbers of the first publication, and they are kept as they
were measured. The same cross check was re-run over the whole collected
series before the publication of 2026-12-15: 25,924 events re-read from the
chain, 0 field mismatches, 0 statistic differences, 0 row differences. The
report is `data/validation/independent_m1.json`.

### The defect it found

The production implementation of the shortfall used a floor division, which truncated every value towards negative infinity before the sign was applied. The bias was at most 0.001 basis points and it was in the direction that makes execution look better than it is.

The effect on the published numbers:

| Figure | Before | After |
|---|---|---|
| Median gross shortfall | 5.296 | 5.2965 |
| p90 gross shortfall | 6.049 | 6.0497 |
| Share of swaps worse than 1 basis point | 98.556% | 98.586% |
| Median excess shortfall | 0.381 | 0.3813 |

One swap of 3,323 sat within a thousandth of a basis point of the one basis point threshold and was counted on the wrong side of it. Every other figure moved only in the fourth decimal place.

### What this changed

The arithmetic was corrected, the published numbers were recomputed from the same archive, the README, the paper, the snapshot and the Check page were updated to match, and the change was recorded in `METHODOLOGY.md` section 7 and in `DECISIONS.md` D17. No metric definition, threshold, filter or fee treatment changed, and the pre-registration tag is untouched.

The cross check now runs on every push: `tests/test_validation.py` executes the second implementation against the committed archive and fails if it disagrees with the published summary.

The limitation is stated everywhere the cross check appears: a second implementation by the same author catches coding errors, stale artifacts and decoding errors, but it cannot catch a misconception held twice. The request for an external reimplementation stays open.

Two bugs were found in the second implementation itself while it was being written, both of them in its hand written Keccak-256: the round constants were incomplete in the first version, and one constant was mistyped in the second. The module now checks itself against the known digest of the empty string before it runs, which is the check that would have caught both.

## F10: The paper's figures, December 14, 2026

### Setup

- Three figures were written for the paper and the README: the tail of the excess shortfall, the size curve, and the tail of the ordering effect.
- They are generated by `scripts/figures.py`, which reads the published row table and the published summary and writes plain SVG with no dependencies and no timestamps.
- The script refuses to draw anything if the row table and the summary disagree: the counts must add up, and the median, the p90 and the p99 of the row table must be the published values.
- The share axis is logarithmic. The pre-registered thresholds are two orders of magnitude apart, so a linear share axis would show one of them and hide the rest.

### Results

| Check | Result |
|---|---|
| Figures on disk against the generated figures | 3 of 3 byte identical |
| Published numbers printed on the figures | 3 of 3 match the summary |
| Figures carrying their window | 3 of 3 |
| Figures referenced by the paper | 3 of 3 |
| A summary that disagrees with the row table | The script refuses to draw |

### What this changed

The paper now has figures rather than only tables, and each figure states the window it describes. The check that the row table and the summary agree runs inside the figure script, so a stale or drifted summary cannot produce a chart that quietly contradicts the published numbers.

## F11: The collection architecture, December 15, 2026

### Setup

- The continuous collection was about to start, and the architecture as it stood would have published a series of disconnected snapshots rather than an index.
- Three defects were found by reading the workflows against the code rather than by running them.
- The evidence for each: the workflow steps, the code they call, and a live collection run of 3,000 blocks.

### The three defects

| Defect | What would have happened | Fix |
|---|---|---|
| The archive was written and the raw window deleted, and the metrics were computed over the live directory only | Every cycle would have published the metrics of its own window. The series would have been a sequence of single windows, and the daily snapshot would have covered ten minutes of the chain. | The dataset is now the live directory plus the archive, and the metrics are computed over both. The archive is the database. |
| The bound fields were written into the raw record by a separate rewrite step | The archive could not be written without the rewrite, and the rewrite would have changed the bytes of the evidence every time the decoder improved. | The bound is decoded when the dataset is read. The raw record is never rewritten, and an improvement to the decoder shows up as a diff of the derived rows on the same block range. |
| A single log request covered the whole window | The public endpoint rejects a query that matches more than about ten thousand logs, so a long window would have failed for every pool, and a cycle that was missed would have left a permanent hole in the series. | The requests are chunked into blocks of twenty thousand, and the pools are read a few at a time. |

### The evidence

| Check | Result |
|---|---|
| The chunked log request against an unchunked one, over 100,000 blocks | 6,599 logs both ways, identical |
| A live collection of 3,000 blocks | 731 records, 47 pools, every transaction decoded, about one minute |
| The archive step and the dataset coverage | One window, 3,001 blocks covered, no gap reported |
| The published numbers before and after the change | Identical, byte for byte, on the published window |

### What this changed

The snapshot now publishes a dataset coverage section: the number of windows, the first and the last block of the series, the blocks covered, and the blocks missed. A gap is a hole in the measurement and it is reported rather than skipped.

The collector state is committed with the archive. The collection runner is a fresh checkout every time, so without that state every window would have started from the head of the chain and left a gap behind it.

The change is recorded in `METHODOLOGY.md` section 7 and in `DECISIONS.md` D19 and D20. No metric definition, threshold, filter or fee treatment changed, and the published numbers for the published window are identical before and after.

## F12: The series became a measurement rather than a pile of windows, December 15, 2026

### Setup

- The first publication covered one collection window. The project was
  about to collect every ten minutes for eight weeks, and the artefacts
  had to survive that.
- Eight defects were found by reading the code and the workflows against
  what the series would do to them, and by running the collector against
  the live chain.
- The evidence for each: the code, the workflow, and a measurement.

### The defects

| Defect | What would have happened | Fix |
|---|---|---|
| The public Arbitrum endpoints do not serve state older than about ten thousand blocks, so the fee of an old swap could not be read at its own block | 898 of the 4,796 swaps in the first window carried the fee of the nearest readable block, marked `on_chain_nearest`. The fee was an approximation for one swap in five. | A second public endpoint, the Tenderly gateway, serves full archive state. The collector reads the fee at the swap's own block from it, and the fee provenance is published: the series published on 2026-12-15 has 25,885 swaps and 0 nearest readings. |
| The collector could only ever collect "the last N blocks", so a range could not be collected again with a better method | The 898 approximated fees would have stayed in the archive forever, because the archive is append only. | The collector takes an explicit `--from-block` and `--to-block`, and a window collected that way does not move the state of the series. The first window was collected again over the same range; both collections are in the archive and the later one wins. |
| A window in which one pool could not be read was still written and published | A hole would have been presented as a measurement. The gap would have been invisible because the reader only saw the pools that answered. | A window with any pool unread is not written and not published, and the state does not advance. The next cycle starts from the same place. |
| The archive was written uncompressed, and the live raw window was deleted after archiving | The repository would have grown by tens of megabytes a day, and the daily job would have hit the repository size limit long before the buildathon ended. | The archive is LZMA compressed NDJSON, about 122 to 131 bytes a record, and the reader accepts both `.gz` and `.xz`. The raw window is no longer deleted after archiving; the archive and the live directory are one series. |
| The archive was fetched into the checkout in full on every cycle | The checkout would have grown with the archive and the cycle would have got slower every day. | The archive is fetched with a partial clone and a sparse checkout of the archive directory only. The proof is in the workflow log: a checkout of a five window archive fetched 3.9 megabytes, not the whole history. |
| The metric computation held every swap and every derived row in memory, at about 2.6 kilobytes a swap | A series of ten million swaps would have needed about 26 gigabytes, and the daily job runs on a free runner with 7. | The reader is a stream: it holds one collection window, accumulates the metrics in columns, and writes the row table while it reads. The published sections are byte identical before and after. |
| The bound profiles were derived from everything collected so far, so they changed every time the series grew | The way a trader's bound was decoded changed under the reader's feet, and the published M3 numbers depended on when the reader looked. That is a live method, not a pre-registered one. | The profiles are derived from the first 12,000 transactions of the series in block order and checked against the next 12,000, a prefix that does not change as the series grows. A profile that does not hold on the held-out sample is discarded, and the discarded profiles are published beside the surviving ones. |
| The daily snapshot and the publication were written to the same place | A daily snapshot and a publication on the same day would have destroyed one of them, and the numbers the documents quote would have moved without a decision. | The two families are separate: `snapshots/<date>` is the automatic series snapshot and `snapshots/published/<date>` is the deliberate publication. Only the publication moves `data/derived`. |

### The evidence

| Check | Result |
|---|---|
| The fee of the first window read again from archive state | 4,835 of 4,835 swaps carry the fee of their own block, 0 nearest readings |
| The identities of the swaps before and after the re-collection | 4,835 of 4,835 identical |
| The metrics before and after the streaming refactor | Every published section identical, 0 row field differences |
| A window with an unreadable pool | Not written, not published, the state does not advance |
| The archive after five windows | 3,885,936 bytes, 0 gaps in the coverage |
| The archive checkout in the collection workflow | Sparse checkout of the archive directory only |
| The bound profiles on the held-out sample | 3 survive, 2 discarded, the discarded ones published |
| The independent implementation over the whole series | 25,924 events re-read from the chain, 0 field mismatches, 0 statistic differences, 0 row differences |
| The published numbers after the republication | 25,885 swaps, 17,685 above the floor, 39 pools, 79,393 blocks, 0 missing |
| The archive index rebuilt from the archive itself | Identical to the index the collector wrote |

### What this changed

The published artifact is now the index over everything collected so far,
not the metrics of one window. The publication of 2026-12-15 covers five
windows and 79,393 blocks, and the diff between the two publications is
published beside them, because the numbers moved and the move has to be
visible rather than silent.

The method changes are recorded in `METHODOLOGY.md` section 7 and in
`DECISIONS.md` D24, D25 and D26. The profile change moved the published
numbers and was republished; the streaming refactor and the compression
did not move a single published number, and that is stated as it is
measured.

## F13: The repository has to stay clonable, December 15, 2026

### Setup

- The archive grows with the chain, not with the schedule: about 12.9 MB a
  day compressed, about 127 bytes a record, and the buildathon is eleven
  weeks away.
- The archive index was being rewritten and committed on every collection
  cycle, and the row table was committed on every publication.
- The schedule was measured with gaps of more than an hour between
  windows.

### The defects

| Defect | What would have happened | Fix |
|---|---|---|
| The archive index was rewritten and committed every ten minutes | The index grows with the archive, so every commit added a copy of it to the history, and the history keeps every copy: about eleven gigabytes over the buildathon for a file that describes the archive | The collection job does not write the index at all. The daily snapshot job rebuilds it from the archive and commits it once a day. |
| The row table was committed on every publication | The table is about 350 bytes a row and grows by about a hundred thousand rows a day. Committed, it would add roughly sixty megabytes to every publication, and the history keeps every version | The table is compressed and attached to a release, one release per publication, and the published snapshot carries its SHA-256 and its size. It is rebuilt from the archive by one command |
| The schedule alone was the trigger | GitHub delays scheduled workflows when the platform is busy. The series was measured with gaps of more than an hour, and a gap is a hole in the evidence | Every collection run dispatches the next one at the next ten minute boundary. The schedule stays as the backstop, on the half hour, and restarts a chain that has stopped |
| The window bound was 20,000 blocks | The chain advances about 8,000 blocks in ten minutes, so a cycle that was missed needed three cycles to close the gap, and the series was left open for a long time | The bound is 50,000 blocks, so a missed cycle is covered by the next one and a backlog is caught up in a few windows |
| The sparse checkout of the collection workflow did not include the file that holds the empirical profiles | The collector decoded the trader's output bound without the profiles, so the bounds the profiles locate were not stored with the records. The published numbers were never affected, because the reader decodes the bound again when it loads the dataset, but the stored fields and the decoded fields disagreed, and the storage rule could not have been applied to those windows | The file is in the checkout, and a test checks that every file the collector reads is in it |

### The evidence

| Check | Result |
|---|---|
| The archive growth, measured over six windows | 4,061,824 bytes for 99,191 unique blocks, 40.9 bytes a block, 12.9 MB a day at the chain's rate |
| The archive with the calldata removed | 83.3 bytes a record instead of 126.6, a saving of 35 percent |
| The archive without the calldata and without the transaction hash | 46.9 bytes a record, and the hash is the key that makes a record verifiable, so it stays |
| The published numbers with the calldata removed from every record | M1, M2, M4, M5 and the fee sensitivity identical; M3 changes, because the stored decoding of the windows collected before the profiles were rebuilt does not carry the bounds those profiles locate |
| The same measurement over the window collected after the fix | The stored decoding and the decoded decoding agree, so the rule is safe for the windows collected from now on |
| The row table, compressed | 1,931,048 bytes for 25,885 rows, 74.6 bytes a row, against 9,057,194 uncompressed |
| A dispatch made with the repository token | Creates a new run, which is the exception the platform documents |

### What this changed

The storage rule was fixed in advance and published in `DECISIONS.md` D27:
when the archive passes 500 megabytes, the transaction calldata is dropped
from the windows collected after that date, because the decoded trader's
bound is stored with every record and the calldata can be fetched from the
chain by transaction hash. The threshold was chosen before the measurement
and not after it, and the measurement of what the rule would do to M3 is
published with it.

The change is recorded in `METHODOLOGY.md` section 7 and in
`docs/limitations.md` section 9. No metric definition, threshold, filter or
fee treatment changed, and no published number moved.

One consequence is still open. The windows that were collected before the
sparse checkout was fixed keep a stored decoding that does not carry the
bounds the empirical profiles locate. The published numbers are unaffected,
because the reader decodes the bound again when it loads the dataset, but
the archive is not self-describing for those windows. The collector can
collect a range again over the same blocks, and the later collection wins,
so the repair is a maintenance run rather than a rewrite.

## F14: The published index is also a contract, December 15, 2026

### Setup

- A measurement that exists only in one repository can be argued with, and
  the argument is always about whether the numbers were produced honestly.
- The contract was written to carry a dated publication: the numbers, the
  SHA-256 of the snapshot they came from, the method in one line, and the
  pool table, with every publication kept.
- The deployment had to work with no budget, no build step and no
  dependencies, so the transaction is signed by the standard library and
  the ABI is encoded by the standard library.

### What was built

| Piece | Where | What it does |
|---|---|---|
| The contract | `contracts/ExecutionIndex.sol` | Stores a publication, keeps the history, answers `check(pool, notional)` and `estimate(pool, notional)` |
| The compiled artifact | `contracts/build/ExecutionIndex.json` | The ABI and the bytecode, compiled with solc 0.8.24, committed and recompared in CI |
| The signer | `execution_index/tx.py` | secp256k1 and RFC 6979, RLP, EIP-1559 and legacy transactions, in the standard library |
| The ABI encoder | `execution_index/abi.py` | The subset of encoding and decoding the deployment needs, in the standard library |
| The deployment | `scripts/deploy.py` | Computes the tables from the archive, deploys, publishes, reads back, compares, records |

### The evidence

| Check | Result |
|---|---|
| The contract compiles with solc 0.8.24, evmVersion paris, optimizer 200 | Bytecode 8,410 bytes, SHA-256 `4a425b148a31ea06c22a6c17bcc32662ea5339bc04281a5697c46603eed82e97` |
| The signer against the published EIP-155 vector | Byte for byte identical |
| The signer against a reference implementation | Byte for byte identical |
| The ABI encoder against a reference implementation | Identical encoding and decoding |
| The contract on a local chain | Deployed, the publication written, every pool bucket read back and compared with the published ones |
| The fallback of the estimate | Falls back to the market figure when the pool has no bucket |
| A write from another address | Rejected |
| The published numbers against the contract | Identical, or the deployment is not recorded |

### What this changed

The index is now something a reader can check against a chain rather than
against the project that made it. The deployment is one command per
network, it is free on both testnets, and it refuses to record a
deployment that does not carry the published numbers.

What is still missing is not code: both faucets need a browser and a
person, so the wallet has to be funded before the contract can be
deployed. The address is in `docs/planning/HANDOFF.md` and the key is in
a file that git ignores.

## F15: The archive says what it costs, December 15, 2026

### Setup

- The storage rule in D27 has a trigger, and a trigger that is not
  measured is a guess. The archive grows with the chain, and the chain's
  rate was an assumption rather than a measurement.
- The snapshot was supposed to publish the size of the archive and the
  rate it grows at. It published the size and nothing else.

### The defects

| Defect | What would have happened | Fix |
|---|---|---|
| The rate of the chain was assumed | The projection would have been a number nobody could check | The rate is measured from the chain, with `scripts/measure_chain.py`, and the measurement is committed in `data/chain.json` |
| The rate was derived from the window names and the last block of each window | The windows are capped at 50,000 blocks, so the last block of a capped window is the cap and not the head of the chain. The rate came out at twenty blocks a second, which is five times the real one | The collector records the head of the chain and its timestamp in every window, so the rate is measured by the archive itself. The committed measurement is the fallback for the windows collected before that field existed |
| The projection needed a "now" | The published derivation would have stopped being reproducible from the archive, because a recomputation a day later would give a different answer | The projection is anchored on the date of the snapshot and on the chain's rate, so it is a function of the archive alone |
| The records carry no block timestamp | The chain's clock could not be read from the records | The clock is read from the heads the windows record, and from the chain itself |

### The evidence

| Check | Result |
|---|---|
| The rate of the chain, measured over 79,392 blocks | 0.306 seconds a block, 282,097 blocks a day |
| The cost of the archive, published set | 3,885,936 bytes, 30,929 records, 125.6 bytes a record |
| The cost of the archive, whole archive | 16,004,764 bytes, 127,325 records, 125.7 bytes a record |
| The marginal cost, what a new window costs | 34.8 bytes a block for the published set, 40.7 for the whole archive |
| The growth at the measured rate | 9.8 MB a day for the published set, 11.5 MB a day for the whole archive |
| The day the published set passes the 500 MB threshold | 53 days from the publication |
| The projected size at the submission deadline | 750 MB for the published set, 889 MB for the whole archive |
| The metrics with the calldata removed, whole archive | 0 of 8 sections differ, 1,185 recoverable bounds either way |

### What this changed

The snapshot now publishes what the archive costs and what it will cost,
and the numbers are measured rather than assumed. The published
derivation was re-rendered to carry the section; its numbers did not move,
and the row table kept its digest.

The pruning measurement also changed, and the change is in the record
rather than hidden. When the rule was fixed, the recoverable bounds fell
from 389 to 58 without the calldata, because one window had been
collected with a sparse checkout that did not carry the empirical
profiles. That window was collected again, the later collection won, and
the difference is gone: over the whole archive, no published section
changes when the calldata is removed. The rule stands as it was fixed,
and the check that found the problem stays in the test suite.

## F16: The second publication of a day, and the arithmetic it caught, December 15, 2026

### Setup

- The series had grown to forty three collection windows and 439,124
  blocks, and the project needed a publication over the whole of it.
- The first two publications of the day shared a name, a release tag and
  a row table, so the second one could overwrite the first.
- The cross check over the whole series had found one statistic that
  disagreed with the independent implementation.

### The defects

| Defect | What would have happened | Fix |
|---|---|---|
| A publication was addressed by its date | A second publication on the same day overwrote the first one's snapshot, release tag and row table. A reader who downloaded the file in the morning found a different file under the same address in the evening, and the digest in the snapshot no longer matched it. | Every publication carries a label: the date, and the time when the day carries more than one publication. The label is the file name, the release tag and the string the documents quote. A publication refuses to overwrite a label that already carries a different publication, and a release asset is only replaced when its digest is the one the publication records. |
| The threshold shares were counted on the published, rounded values | A swap whose exact excess is 1.00004 basis points is worse than one basis point, and its published value of 1.0 is not. The published share disagreed with the definition, and with the independent implementation, which compares exact rational numbers and rounds nothing before the comparison. | The comparison is made on the exact rational value, which is the value the definition talks about. The published value still rounds once, at the end. The share of swaps worse than one basis point moves from 22.507 percent to 22.509 percent over 114,125 headline swaps: three swaps sit within half of the last published digit of the threshold. |

### The evidence

| Check | Result |
|---|---|
| The cross check over the whole series, before the fix | 174,069 events re-read from the chain, 0 field mismatches, 0 missing, 0 pool metadata mismatches, 0 row differences, 1 statistic difference |
| The cross check over the whole series, after the fix | 0 statistic differences |
| The publication that carries the fix | Label `2026-12-15T095811Z`, 43 windows, 439,124 blocks, 0 gaps, 174,030 swaps, 114,125 above the floor |
| The publication of the morning, after the label rule | Label `2026-12-15`, still published, still carrying the file it was published with |
| The row table of each publication | A different file, a different digest and a different release tag |
| The archive converted to decimal strings | 164,231 of 182,381 records rewritten, every one verified field by field, the published row table byte identical before and after, the archive 2,244 bytes larger |

### What this changed

The method change is recorded in `METHODOLOGY.md` section 7 and in
`DECISIONS.md` D33, and the label and immutability rule is recorded in
`DECISIONS.md` D34. No metric definition, threshold, filter or fee
treatment changed, and the second implementation is what found the
arithmetic defect. That is the argument for keeping a cross check that
reads the chain rather than the archive: it is the only part of the
project that can disagree with the production code about something that
is not a coding error.

## F17: The check read the wrong row table, and the chain forked, December 15, 2026

### Setup

- The publication of `2026-12-15T095811Z` was committed, and the release
  `data-2026-12-15T095811Z` was created with the row table of that
  publication attached to it.
- The first CI run of the publication failed with three failures: the
  digest of the row table, the independent implementation against the
  published rows, and the exact value of every published row.
- The collection chain had been running for hours with four runs starting
  at every ten minute boundary. One collected the window and the other
  three were cancelled by the concurrency group.

### The defects

| Defect | What would have happened | Fix |
|---|---|---|
| The CI downloaded the row table of the calendar date, not of the publication | A day can carry more than one publication, and each one has its own immutable row table, so `data-2026-12-15` was not the file that carries the published rows. The CI compared the publication against a row table that belonged to an earlier publication of the same day, and three checks failed for a reason that had nothing to do with the publication. A reader who did the same would have concluded that the numbers do not reproduce. | The workflow reads the publication label from the published summary and downloads `data-<label>`. The calendar date is the fallback for a summary written before the labels existed. |
| Every scheduled run dispatched a successor, and every successor did the same | The chain forked. Four lines ran at every boundary, two of them collected the same window, and the series carried duplicate windows that the archive de-duplicated. The minutes were spent four times over and the history was noisy. | The backstop asks whether the chain is alive before it does anything. The collector writes the time of its last run into the state file every cycle, and that file is committed with the window, so the time of the last collection is the heartbeat of the chain. A scheduled run whose heartbeat is fresh does nothing at all. |
| A collection that was cancelled still dispatched a successor | A collection is cancelled when another line of the chain holds the write lock. The cancelled line dispatched a successor anyway, and the successor dispatched another one, so the fork grew even after the backstop was fixed. | The link that collects dispatches the successor. The link that was cancelled waits for it. |
| The extra lines could not be killed by cancelling them | The dispatch of a run happens at the end of a step that waits for the ten minute boundary, and a cancelled run still finishes the step it is in. The four extra links went on dispatching their successors after they were cancelled, so cancelling them by hand only removed their collections, not their links. | The dispatch is claimed. The claim is a counter in `data/dispatch.json` and the claim is pushed, so of two links that read the same counter exactly one push is accepted: the other one is not a fast forward. The link whose push was refused pulls, reads the counter again, sees that another link claimed it, and does not dispatch. The chain collapses to one line by itself, and the counter is published with every cycle, so the history of the chain is in the repository. |

### The evidence

| Check | Result |
|---|---|
| The CI run of the publication before the fix | 3 failures: the row table digest, 13 row differences against the independent implementation, and a row off by 2.27 basis points |
| The row table the CI had actually downloaded | The one of the publication `2026-12-15`, five windows, 1,931,048 bytes, digest `563090b5...` |
| The row table of the publication | 43 windows, 13,065,348 bytes, digest `cec71910...`, byte identical to the file in the release |
| The CI run after the fix | Success |
| The chain after the fix | One link, one window every ten minutes, the other links cancelled by the concurrency group without dispatching |
| The backstop while the chain is alive | The heartbeat job runs, the collection and the dispatch do not |
| The backstop when the chain has stopped | It collects a window and dispatches a successor, which restarts the chain |
| Two links competing for the dispatch | The first push is accepted, the second is refused, the second link reads the counter and does not dispatch: one dispatch out of two |
| The chain after the claim | One link, one window every ten minutes |
| The published numbers after all of this | Unchanged: 174,030 swaps, 114,125 above the floor, the row table digest unchanged |

### What this changed

Neither defect touched the measurement. The published numbers are the
same numbers, the row table is the same file, and the archive still
covers the same blocks. What changed is the machinery around the
measurement: the check now reads the file that belongs to the
publication it checks, and the chain is a chain again.

The rule for the chain is in `docs/planning/HANDOFF.md` and in the
workflow itself, and a test reads the workflow and checks it, because a
fork is invisible in the numbers and obvious in the history.

## F18: The official page, read on December 15, 2026

The page `https://openhouse.arbitrum.io/` was read directly, because
three of the five open questions depend on what it says and the questions
have been open since the project started.

| Fact | Where it says it | What it settles |
|---|---|---|
| "ONE PROGRAM, TWO INDEPENDENT PHASES. APPLY FOR THE ONLINE BUILDATHON, THE IN-PERSON FOUNDER HOUSE IN SÃO PAULO, OR BOTH." | The opening section | O1, in part: the two phases are independent and a project may apply to either or to both. Whether a buildathon entry may sit in two categories at once is still open. |
| "Yes. Existing projects are welcome, and teams with a working product or prototype are especially encouraged to apply for Founder House São Paulo in collaboration with Robinhood Chain. The Buildathon is open to both existing projects and teams that are still validating an idea or building towards an MVP." | The FAQ, "Can I bring an existing project?" | The measurement already existing before the window opens is not a disqualification. The project is not a "new idea" and does not have to pretend to be. |
| "Yes. The Buildathon is a fully online, three-week program open to participants globally." | The FAQ, "Is the Buildathon fully online?" | There is no travel requirement for the $100,000 buildathon, which is the path the project can actually reach. |
| Buildathon prizes: General Category $30K / $15K / $10K, Promising Products $7K / $5K / $3K, Grants $30K | The prize table | The target is unchanged: the General category is the largest prize in the phase the project can enter. |
| Founder House prizes: Champions $40K / $30K / $20K, Robinhood Chain Founder-in-Residence $30K, Robinhood Chain Innovation Award $25K, Promising Products $10K / $6K / $4K, Grants $70K | The prize table | The Founder House is $235,000 and it is in person, so it stays out of reach without an answer on travel. |
| "A percentage of each prize is awarded when winners are announced; the remainder is distributed as teams complete milestones (technical development, product roadmap, go-to-market, user growth) agreed with the Arbitrum ecosystem team." | The prize section | The cash is staged, so the ranking argument is about the percentage that is paid on announcement. |
| "BUILDATHON WINNERS GET A CONFIRMED SPOT" | The buildathon section | A buildathon win is a route into the Founder House, which raises the value of the online phase even for someone who cannot travel. |
| Registration is a HackQuest account: "Continue with Google", or an email and a password | The registration page | The registration needs a person and an account. The link is `https://arbitrum-saopaulo.hackquest.io/?redirect=%2Fbuildathon%2F39c0c303-d485-4d36-ada0-356b988f0618%2Fregister`. |
| The contact address is `openhouse@arbitrum.foundation` | The footer, twice | O1 to O4 can be asked by email, which is more likely than a Discord message to produce a written answer that can be quoted. |
| Nothing on the page mentions travel, flights, hotels or accommodation for the Founder House | The whole page | O4 is not answered by the page. It has to be asked. |

The page also confirms the dates that the project has been working to:
the buildathon runs from February 8 to February 28, 2027, the
registration is open, and the Founder House applications are "to be
announced".

The next thing to do is the one thing the page cannot do: the
registration, the two faucet claims and the four questions.

## F19: The Flashbots grant programme is paused, December 15, 2026

The plan carried a Flashbots application with a deadline of February 7,
2027 and a payout of $15,000, on the strength of a second-hand note. The
source was read directly on December 15, 2026, and the plan was wrong on
both counts.

| Fact | Where it says it | What it settles |
|---|---|---|
| "Please note that grant giving through FRP is currently paused, but we remain open to collaboration through the program." | `https://github.com/flashbots/mev-research` (README) | There is no grant to apply for. The collaboration path stays open. |
| "Please note that FRP is currently paused, so new submissions will not be processed. Follow this template for new research proposals..." | `https://github.com/flashbots/mev-research/blob/main/FRP-template.md` | The template is still published, and still usable when the programme reopens, but a pull request today would not be processed. |
| "No, grant fellows are accepted on a rolling basis" | `grants.md` | There is no deadline to miss. The February 7 date in the plan was invented, not inherited. |
| "The grant is a total of $15k sent in two instalments. The first instalment of $10k is sent upfront, the second instalment of $5k is sent once the deliverables have been completed." | `grants.md` | The $10K and $5K figures were right about the historical terms, and wrong about the present: the programme is paused. |
| "A contributor is anyone who is not an MEV Fellow but contributes meaningful artifacts to FRPs... Opening or answering issues in this repository are ways to signal interest and demonstrate qualification as a contributor." | `process.md` | The cheap, open route: an issue in the repository. It costs one issue and no form. |
| `FRPs/active/` holds FRP-43 (Can Sandwich Attacks Benefit their Victims, @benber86, 2024-03-28) and FRP-56 (MEV Value Chains Across L2 Sequencing Designs, Ruizhe Jia and Shihao Yu, 2026-01-16) | The repository tree | Both were read in full. Neither is a match: FRP-56 asks about block speed and sequencing rules and the natural experiment on Base, FRP-43 asks about victim-benefit sandwiches and their attribution. |

Two corrections follow, and they are recorded in `docs/planning/FRP.md`,
`docs/planning/DECISIONS.md` D16 and `docs/planning/HANDOFF.md` H6.

1. The Flashbots route stops being a money target and becomes a
   collaboration move: one issue in the research repository that points at
   the public measurement and asks whether it is useful for the Arbitrum
   arm of FRP-56.
2. The earlier fit claim, "our ordering effect and per venue results are
   exactly a value chain measurement on an L2", was an overstatement. The
   project measures the retail trader line of the value chain on one
   chain. It does not measure block speed, sequencer revenue, arbitrage
   frequency or liquidity provider losses, so it cannot answer FRP-56's
   questions on its own.

The lesson for the rest of the plan is the one the Buildathon rules make
expensive: every prize claim in the documents has to name its source and
its date, because a plausible second-hand figure is the easiest kind of
number to be wrong about. The Buildathon prize table was already read
from the official page, and it is quoted in F18.

What remains worth doing is unchanged and is worth doing anyway: the
public paper, the public dataset, the presentation, and a second
implementation by another author. The proposal template also asks for a
literature review, which the project does not have yet and which the paper
needs too. That is now the single largest writing task left.

## F20: The literature review found closer prior work than the project had claimed, December 15, 2026

The review was written because the Flashbots proposal template asks for
one and because the paper needed it. Every source was read from its
publisher or from its arXiv record on that day; the search method and its
gaps are in `paper/references.md`.

| What was found | Reference | What it changes |
|---|---|---|
| A per-swap cost measurement on a DEX, with slippage decomposed into benign and adversarial components and a reordering slippage measure that needs no quoted price and no mempool | Adams, Chan, Markovich and Wan, "Don't Let MEV Slip", arXiv:2309.13648 | The closest prior work. It measured two Ethereum pools against a reference price taken from the Uniswap interface, at a point in time, without separating the disclosed fee. The project does not claim the question is new. |
| A comparison of gas-adjusted execution across layer two chains, including Arbitrum | Austin Adams, "Layer 2 be or Layer not 2 be", arXiv:2403.09494 | The claim "the first measurement of how swaps execute on Arbitrum" is not supportable. The defensible claim is narrower: continuously published, pre-registered, per-swap. |
| MEV prevalence, profit, cost and competition across Ethereum, Arbitrum, Optimism and zkSync over nearly three years | Torres, Mamuti, Weintraub, Nita-Rotaru and Shinde, "Rolling in the Shadows", arXiv:2405.00138 | "Execution quality is not measured on Arbitrum" is not supportable either. |
| A large scale study of Arbitrum's Timeboost, 48.5 million express lane transactions | Messias and Torres, arXiv:2509.22143 | The ordering effect of M4 is worth measuring continuously against a known state of Arbitrum ordering. |
| Eighteen months of Arbitrum high frequency swapping, with a reproducible pipeline | Chen, Chen, Cai and Liu, arXiv:2609.14481 | The most recent Arbitrum specific measurement work; it is about the composition of flow, not its cost. |
| A published daily index of Uniswap activity across networks, including Arbitrum | Chemaya, Cong, Jorgensen, Liu and Zhang, *Scientific Data* 12, 40 (2025) | The closest public index. Its unit is the day and its content is adoption, not execution cost. |
| A public package that parses Uniswap events with pool state, transaction order and gas | Hansson, "dexamine", arXiv:2609.10407 | The closest public tooling, and the closest competitor to the collector here, which is Ethereum only and has no metric layer. |

Two claims were withdrawn. The first is "the first public, reproducible
measurement of how swaps actually execute on Arbitrum", which appeared in
the README, the paper, the rank kit and the planning documents. The second
is the implication that execution quality is not measured on Arbitrum at
all, which the paper's own first draft carried. A third was withdrawn the
next day, when the grey literature search found a commercial competitor
that publishes execution quality on Arbitrum; F22 records it. The
narrowed claim, which survives, is a set of properties rather than a
claim of priority: a continuously published, pre-registered, per-swap
execution quality index on Arbitrum One, with the disclosed fee separated
from the rest of the cost, the reference price reconstructed from the
chain, the whole distribution published rather than a median, the swaps
nobody can attribute included, and the whole thing free and reproducible
offline. The word "first" is not in it.

The four properties that separate an index from a measurement came out of
this review rather than out of the plan: continuous publication,
pre-registration, a reference price from the chain rather than a user
interface, and delivery to the person about to trade.

`DECISIONS.md` D37 records the correction and D39 the second one,
`docs/limitations.md` section
14 states the limits of the review, and `tests/test_references.py` holds
the review to its rules: every reference resolves, every identifier in
the text matches the identifier in the link, every citation in the paper
exists, and the withdrawn claim cannot return to a document a judge
reads.

## F21: The request for an independent implementation became a task, December 15, 2026

The project has asked for an independent implementation of M1 more
strongly than for anything else. The request was a paragraph, and a
paragraph is not something an outsider can act on without reading the
whole methodology and building their own expected values.

The task is now written down: `docs/REPRODUCE-M1.md`, with the input in
`data/repro/m1_task_usdc_weth.csv`, the expected per-swap output in
`data/repro/m1_expected_usdc_weth.csv`, and the expected summary in
`data/repro/m1_expected_usdc_weth.json`.

| Property | Value |
|---|---|
| Pool | USDC / WETH 0.05 percent, `0xc6962004f452be9203591991d15f6b388e09e8d0`, the deepest pool in the frozen universe, with a fixed fee of 500 parts per million |
| Range | Blocks 533063585 to 533113584 on Arbitrum One, about 3.5 hours |
| Rows | 2,740 in the input: one seed and 2,739 scored swaps |
| Headline set | 2,421 swaps, the other 318 below the 100 US dollar floor |
| Gross median | 5.2651 basis points, headline set |
| Excess median | 0.2651 basis points, headline set |
| Gross, excess, p10, p90, p99, mean, min, max | Published in the summary file for the headline set and for the unfiltered set |
| Threshold shares | 1, 5, 10, 50 and 100 basis points, counted on the exact values, for both sets |
| Rules stated | Exact rational arithmetic, the reference price from the previous swap event, one rounding at the end with halves away from zero, the nearest rank percentile, the floor, and the strict comparison against a threshold |
| Check | The expected values were cross-checked against the production pipeline over the same pool and the same range, and the statistics agree exactly |
| Third implementation | The test suite holds an independent implementation, written with exact rational arithmetic and written differently from the production code, and compares it against every row of the expected table |

Two decisions inside the task are worth recording. The input carries the
token price the collector recorded, frozen in the file, because the floor
is part of the published metric and a task that left it out would be a
task for a different metric. And no notional in the task is within
twenty cents of the floor, so no implementation can disagree with
another about which side of it a swap falls on because of floating point:
the closest is 99.77374893999999, which is below.

`DECISIONS.md` D38 records the decision, `METHODOLOGY.md` section 5.5
points at the task, and `CONTRIBUTING.md` leads with it.

## F22: A commercial competitor publishes execution quality on Arbitrum, December 16, 2026

The first literature review searched arXiv and Crossref and declared the
grey literature a gap. On December 16, 2026 that gap was searched, with
six queries, and it was not a gap: there is a published product doing
this on Arbitrum, and it is closer to the project than anything in the
review.

| Property | What was found |
|---|---|
| Name | ClearTrace, "the neutral referee for DEX execution quality" |
| Coverage | Ethereum, Base, Arbitrum and Optimism |
| Dataset | Open, with a DOI (Zenodo 10.5281/zenodo.21089929), also on Kaggle and Hugging Face, CC BY 4.0, mirrored at `github.com/RantumBits/cleartrace-dex-execution-quality` |
| Edition | Frozen, dated and hashed per edition, with published corrections, snapshot stamped 2026-12-01 |
| Size | 5,156,739 or more trades |
| Its Arbitrum number | Uniswap DEX baseline, median absolute per-fill gap 14.62 basis points over 562,227 trades |
| Its reference | A minute oracle |
| Its direction | Absolute gap, sign discarded; its own note records that the median absolute gap is close to the p75 of the signed gap |
| Its fee | Its dataset note says the on-chain column scores integrator fees as execution cost and cannot separate them; the quote decomposition into fee, MEV and residual runs on a forward-captured quote sampler and is unavailable on 35.8 percent of its rows |
| Its attribution | Four frontend attribution vectors, per aggregator and per originating frontend, which is better developed than this project's venue classification |
| Its framing | Implementation shortfall, the same term in the finance lineage of Perold |
| Its access | A commercial product on a paid data platform, with a free data mirror; a web application exists, not shown to be a retail pre-trade estimator |

**What the project does with it.** It does not argue with adjectives and it
does not claim the question is new. It names the competitor, in the
review as R31, in the paper's section 2 and in the table beside it, and
it withdraws a third claim: "the first continuously published execution
quality index on Arbitrum" is not supportable after R31. The claim that
survives is the narrow one, with four properties that can be checked
against the competitor's own published material: every swap is published
as a row, the fee is separated on every row, the reference price is
reconstructed from the chain, and the method was fixed before the
numbers existed.

**What the finding produced that is not a claim.** `scripts/reference_
sensitivity.py`, a dated analysis pinned to the published windows, which
measures the same swaps against the pool's own price as of the start of
the minute the swap fell in, which is the idea behind an oracle
reference. On the Uniswap v3 pools above the notional floor, the median
absolute gap moves from 5.4100 to 8.5929 basis points, a shift of 3.1829,
against a median excess shortfall of 0.4634: the convention is worth
roughly seven times the quantity being measured. So the two published
numbers, 5.38 and 14.62, are mostly a disagreement about what to measure a
swap against rather than about the market. The remaining differences are
named: the size and depth of the two universes, the absence of a notional
floor here, the different windows, and a market-wide oracle against the
pool's own price. The project does not claim to have reproduced the
competitor's number, because its universe, its window and its oracle are
not published at the detail a reproduction needs, and the paper says so in
the same paragraph.

**What did not change.** No metric definition, threshold, filter or fee
treatment changed and no published number moved. The publication
`2026-12-15T095811Z` is the same artifact with the same digest. This is
an addition to the paper and a correction to a claim.

`DECISIONS.md` D39 records the correction, `paper/references.md` carries
the source and the search that found it, `paper/index.md` section 5.9
carries the measurement, and `docs/limitations.md` section 14 states what
the review still does not cover.

## F23: The figures were not reproducible, and the test suite said so, December 16, 2026

The reproducibility contract says that every figure in the paper is
generated by a script and that the output is byte identical for identical
input. The test suite checks it by rebuilding the published row table
from the archive and regenerating the figures, which is what a reader
does. On December 16, 2026 that check failed, for the first time since
the figures were published.

The cause was one line. The subtitle of every figure carried the
generation timestamp of the summary, truncated to a date, so a figure
regenerated on a later day produced different bytes for exactly the same
measurement. The measurements were identical; only the subtitle moved,
from "window 2026-12-15" to "window 2026-12-16".

The label now states the span of the measurement window, derived from
the collection windows the measurement covers: 2026-12-14 to 2026-12-15.
The three figures were regenerated, and every number printed on them is
unchanged.

| What | Before | After |
|---|---|---|
| The window in the subtitle | the date the summary was generated | the span of the collection windows |
| Regenerating the figures on another day | different bytes, same measurement | identical bytes |
| The numbers on the figures | unchanged | unchanged |

The general lesson is the one the project keeps learning: a claim about
reproducibility that is never checked is a claim, and the check has to
run the way a reader runs it, not the way the author does. This one was
checked, and it failed.

## F24: The collaboration issue is open, December 16, 2026

The grant programme is paused, so the route is the one the process document
names: an issue in `flashbots/mev-research`. Issue 208 is open,
<https://github.com/flashbots/mev-research/issues/208>, and the text that
was posted is committed in `docs/FLASHOBOTS-ISSUE.md` so that the record
of what was asked is part of the project.

**What the issue says.** It asks one question: how much of a reported
execution cost is the choice of reference price rather than the
execution? It gives the measurement that bears on it, the four
sub-questions that remain open, and the artifact that already answers
part of them. It also states plainly what the project does not claim,
including the competitor found on December 16, 2026, and the three claims
withdrawn because of it.

**Why an issue and not a proposal.** The template says new submissions will
not be processed. The process document says that opening an issue is a way
to signal interest and to demonstrate qualification as a contributor, and
that is the only route the programme actually offers while it is paused.

**What it costs.** Nothing but the issue itself: one account, one post, no
form, no deadline to miss, and no claim that depends on the answer.

| What | State |
|---|---|
| The issue | Open, December 16, 2026, number 208 |
| The text as posted | `docs/FLASHOBOTS-ISSUE.md` |
| The proposal, if the programme reopens | `docs/planning/FRP.md` |
| A reply from the team | Open, no deadline |

## F25: The published rules answer the deployment question, December 16, 2026

The official buildathon page was read on December 16, 2026, and the
judging criteria answer one of the open questions on their own.

| Item | What the page says |
|---|---|
| Deployment requirement | "Your project must be deployed on an Arbitrum chain to qualify. For example: Arbitrum Sepolia, Arbitrum One, Robinhood Chain, or others." |
| Judging criteria | Smart contract quality, product-market fit, innovation, real problem solving, and extra consideration for projects that integrate Paxos's USDG |
| Reserved prizes | At least one of the three prizes for a project building on Robinhood Chain, and one of the three for a project building on Arbitrum |
| Schedule | Registration November 2, 2026 to March 1, 2027, 04:59; submissions February 8 to March 1, 2027, 04:59; rewards announced March 8, 2027, 19:00 |
| Participation | 308+ participants; the top three teams each get a confirmed in-person Founder House spot |
| Total prizes | $335,000: $100,000 for the buildathon and $235,000 for the Founder House |

**What it settles.** The two testnet deployments qualify under the
published requirement, because the page names Arbitrum Sepolia and
Robinhood Chain as examples. The old question 3, which asked whether
Sepolia counts, asked something the criteria had already answered, and it
was replaced by two sharper ones in `DECISIONS.md` O3 and O6: whether the
prize reserved for Robinhood Chain accepts a testnet deployment, and
whether the deployment requirement covers the product's entry point as well
as the contract.

**What it changes in the plan.** The deployment is no longer the open risk
it was on December 15, and the USDG integration stops being a slide bullet
and becomes a measurement, `DECISIONS.md` D45.

## F26: The pre-trade page carried a modelled term that was wrong by three orders of magnitude, December 16, 2026

The `Check` page estimated the cost of a trade as the pool's fee, plus a
constant-product size impact term, plus a published excess percentile. The
impact term was a planning approximation, and it was never checked against
the measurement it sat next to.

**What the check found.** In the deepest USDG pool, the USDG/USDC pool of
Camelot V3 with a 1.01 million US dollar reserve and a fee of 9 to 12
parts per million, the old formula put the cost of a 10,000 US dollar
trade at 193.4626 basis points: 193.3726 basis points of constant-product
"price impact" against 0.09 of fee. The page added the selected percentile
on top of that, so its default number for the trade was 193.93 basis points
and its p99 number was 200.47.

The measured counterpart is the same pool at the same size: 144 swaps at or
above 10,000 US dollars, with a median gross shortfall of 0.1051 basis
points and a median excess shortfall of 0.0151. The modelled estimate was
**1,841 times the measured median gross** and **12,812 times the measured
median excess**; the impact term on its own was 12,806 times the measured
excess.

**What the page could actually show.** The old page did not list the USDG
pools at all: its pool table held ten pools and none of them traded USDG,
so the 193 figure is a reconstruction of what the old formula produced for
that pool, not a number a reader of the page could have seen. The defect
itself was live on the pools the page did list. On USDC/USDT the same
formula put the cost of a 10,000 US dollar trade at 241.747 basis points,
against a measured median excess of 0.0653 basis points over 38 swaps of
the same pool and the same size: 3,702 times the measured excess, and 227
times the measured median gross. On WBTC/USDT it put 92.813 basis points
against a measured median gross of 9.6277.

**Why it matters more than a bug.** The whole argument of the project is
that the numbers are measured. A page that adds a modelled term to a
measured one is the one place where a judge can catch the project
contradicting itself, and it would have been caught in the first minute of
a demo.

**What was done.** The impact term was removed and the estimate was rebuilt
from measured curves only: the pool's fee, plus the measured excess
shortfall of the swaps that pool executed at the selected notional size,
over the committed archive, with the method of the index. When a pool has
fewer than 30 measured swaps at a size, the market curve for the same size
is used, and the published market headline is the last fallback. The page
states which curve it used and how many swaps it holds. The rule is
`DECISIONS.md` D46, the measurement is `scripts/pool_buckets.py`, and the
file is `data/derived/pool_buckets.json`.

**The check that would have caught it.** The market buckets of the new
file are the published M2 buckets and its headline is the published M1
distribution, so the measurement loop is the index's own; the test suite
compares the file with the publication and the page with the file, and it
fails if the page carries a modelled term that is not measured.

**The audit that keeps the numbers honest.** `scripts/old_estimator_audit.py`
re-derives every figure of this section from the old page in the repository
history, at commit `92451dc`, and from the committed curves. It writes
`data/derived/old_estimator_audit.json`, and the test suite fails if that
file does not match the audit, or if this section stops quoting it. The
audit is the reason the section can say "1,841" rather than a rounded
figure: the earlier wording compared 193.47 against a measured 0.11, which
is the gross shortfall read to two decimals, and 193.47 divided by 0.11 is
1,759, not 1,840. The factor of 1,841 is 193.4626 against the measured
0.1051.

## F27: The cash is USDG, and it is staged, December 16, 2026

The page `https://openhouse.arbitrum.io/` was read again on December 16,
2026, to answer one practical question: where the prize money lands.

| Fact | Where it says it | What it settles |
|---|---|---|
| "$335K ACROSS BOTH PHASES, ALL USDG" | The headline of the prize section | The prize is not a bank transfer. It is USDG, the Paxos Global Dollar, on Arbitrum One, to a wallet address. That is why the registration form asks for an Arbitrum One wallet address, and it is why the project measures USDG with its own method: the token the prize is paid in is the token the index is judged on. |
| "A percentage of each prize is awarded when winners are announced; the remainder is distributed as teams complete milestones (technical development, product roadmap, go-to-market, user growth) agreed with the Arbitrum ecosystem team." | The prize section | The money arrives in instalments over months, not in one transfer. The address in the registration form has to stay usable for the whole of that period, which is a custody question and not a formatting one. |
| "Please share your Arbitrum One wallet address with us." | The registration form, "About You" | The address is part of the registration itself. It is read once, at registration, and it is the address the organisers will use. |

Two practical consequences, neither of which the project can decide for
the founder:

1. Receiving USDG needs no gas. Moving it does. The address that is put in
   the form has to be funded with a little ETH on Arbitrum One before the
   prize can be moved, or it has to be an address that is already funded.
2. The project's own publisher wallet, `0xF625594382309B423921A5ED11031d1968069A3a`,
   can receive the payment, and it is the address that published the
   contract on both testnets. Its key exists in exactly one file on one
   machine, `.secrets/wallet.json`, which is ignored by git and is not
   backed up anywhere else. An instalment plan that runs for months should
   not depend on one file on one disk.

The wallet the project created is a testnet publisher. It has never sent a
transaction on Arbitrum One: its balance is 0 wei and its nonce is 0 as of
December 16, 2026. It is a valid address for the form, and it is the
address whose deployment history the paper can point at, but it is not
necessarily the best address for the money.

## F28: The founder is registered, December 16, 2026

The registration that blocked everything else is done. The dashboard at
`https://arbitrum-saopaulo.hackquest.io/dashboard` shows the entry as
registered for the Arbitrum Open House São Paulo Online Buildathon, and
the buildathon card shows the three remaining items of its own to-do
list: join the community, join the workshops, and the registration
itself, which is now closed out.

| Item | What it is | Where |
|---|---|---|
| The entry | Registered as an individual | The dashboard |
| The idea | The Execution Index, described in the registration | The "About You" form |
| The website | `https://aihbusiness77-pixel.github.io/execution-index/` | The "About You" form |
| The wallet | `0xF625594382309B423921A5ED11031d1968069A3a`, the project's publisher address | The "About You" form |
| The project entry | Created from the dashboard with one field, the project name | The dashboard |
| The community | The Telegram group the buildathon page links | The buildathon page, "To Do" |
| The questions | The Discord, or the email address below | `openhouse@arbitrum.foundation` |

Two facts about the registration are worth keeping on the record.

The first is that the wallet address in the form is the address that
published the contract on both testnets, so a judge who reads the
registration can follow the trail to the deployment. It is also the
address whose key sits in exactly one file on one machine,
`.secrets/wallet.json`, which is ignored by git and is not backed up
anywhere else. The prize is paid in instalments over months, so that is
a custody risk worth closing before March, not after.

The second is that the registration asks for an Arbitrum One wallet
address, and the prize is paid in USDG on Arbitrum One. The two facts
together are why the project measures USDG with its own method: the token
the prize is paid in is the token the index is judged on.

**The project entry, created the same day.** The entry exists and is
public at `https://arbitrum-saopaulo.hackquest.io/projects/Execution-Index`.
It carries the name, the one line intro, the full description, the progress
note, the tech stack (Python, Solidity, Web3), the DeFi category, the team
leader and the GitHub link, and the page shows it as "Below Entry Standard"
because the demo video is not uploaded yet. The video is the founder's
task, the script is in `README.md` section 12, and it is the last human
step that the entry itself asks for.

One field on that form is deliberately not filled: the wallet connection.
Connecting a wallet means signing with a key on a third party site, and the
address is already in the registration form, so the entry does not need it
connected twice. The address is the publisher address of the deployed
contract in any case, and it is recorded in `data/deployments.json`.

## F29: Every published number survives an independent re-derivation, December 16, 2026

The audit asked whether the published numbers are right or only
self-consistent. The answer is now on the record, and it took one bug in the
audit itself to get there.

**The bug, first, because it is the kind that eats a night.** The first
version of the audit computed the mean shortfall by summing exact rational
numbers. Every swap has a different denominator, so the running sum carries
the least common multiple of all of them; the integers grow without bound
and the run slows down until it stops. It burned an hour of CPU on 174,030
swaps and produced nothing. The mean is computed over the rounded values,
which is what the published mean is, and the exact values are kept for the
threshold counts, where a comparison is made and rounding first would
change the answer. With that fixed, the same audit runs in twenty-five
seconds. The trap is written down in the file, because the next person to
write an exact-rational audit will meet it.

**What the audit is.** `validation/independent_audit.py` reads the
committed archive and re-derives every published number with code that
shares nothing with the production package: its own price reconstruction,
its own rounding, its own percentile rule, its own bucket boundaries and
its own notional computation. It then compares the result with every
published artifact, and with all 174,030 rows of the published row table,
one row at a time.

| Check | Result |
|---|---|
| Swaps re-measured from the committed archive | 174,030 measured, 174,030 published |
| Coverage | 39 pools, 166,726 distinct transactions, 114,125 headline swaps, 59,905 below the floor |
| M1, gross and excess, with the threshold shares | Every published figure matches |
| M2, the five size buckets | Every published figure matches |
| The published row table, row by row | 174,030 rows compared, 0 differences, the worst gap 0.00e+00 bps |
| The release asset | 13,065,348 bytes, SHA-256 `cec71910d076a8ad194e435fb22ccc155420b4327ca7ccc7392d18a7db853bed` |
| The USDG benchmark, both pools, both selections | Every published figure matches |
| The size curves: the market headline, the market buckets, the 38 pool curves | Every published figure matches |
| Comparisons in one run | 174, all pass |

The five checks that failed on the first run were the audit's own key
names, not the data: it had compared a field called `median` with a field
called `median_excess_bps`. Every substantive comparison had already passed
at that point, including the one that matters most, all 174,030 published
rows matching with a worst gap of zero.

**What it does not do.** Both implementations were written by the same
author, so an error of understanding would appear in both and the diff
would be clean. This catches a coding error, a stale artifact and a decoding
error over the whole archive. It does not close the gap that only an
external implementation closes, and the request for one stays open. It is
labelled that way in the README, the methodology and the file itself.

**Where it runs.** It is the eighth step of `scripts/reproduce.sh` and a
step of the continuous integration workflow, which downloads the published
row table first because that table is a release asset rather than a
committed file. A reader with only a clone gets everything except the row
by row comparison, and the run says which part it skipped.

**The rule this establishes.** No published number is accepted because the
pipeline that produced it agrees with itself. A number is published when an
independent re-derivation over the committed archive reproduces it. That is
`DECISIONS.md` D47.

## F30: A chart said something false, and it was found by reading it, December 18, 2026

The first figure of the paper carried a sentence that was wrong.

> No swap reached the 50 bps or the 100 bps threshold

The published table says the opposite. Of the 114,125 headline swaps,
**13 are worse than 50 basis points beyond the fee and 3 are worse than
100**, which is 0.011 percent and 0.003 percent. The worst one is
53,380.7357 basis points beyond the fee. The sentence was not an
estimate that drifted; it was a hand written claim, and it had been true
for an earlier publication and stopped being true when the series grew.

The prose was never wrong: the README, the paper and the published
snapshot all carried 0.011 percent and 0.003 percent. Only the chart
carried the sentence, which is exactly why nobody caught it, because the
numbers beside it were right.

**The fix.** Both chart claims that were written by hand are now computed:
the tail statement is read from the published threshold shares, and the
median ordering effect on the third figure is read from the published
summary. The third figure's median was typed in as "0.0 bps" and happens
to be right today; it is computed now as well, because a number typed by
hand is a number that goes stale without anybody noticing.

**The guard.** `tests/test_figures.py` now parses `scripts/figures.py` and
refuses a literal string that carries a digit into any chart label. The
rule is in the test's docstring with this defect as the reason, so the
next person who wants to type a number onto a chart finds out why they
should not.

**What it says about the rest.** Every other number on the three charts
was already computed from the row table and the summary, and the test
suite already checked that the figures on disk are byte for byte what the
script produces. The defect was not a broken pipeline; it was a sentence.
That is the kind of thing only reading the artifact finds, which is the
argument for reading the artifact.

## F31: Pending

| Item | Expected date |
|---|---|
| Official answers on multi category entry and prize eligibility | December 20, 2026, the questions are written and ready to send in `docs/planning/OFFICIAL-QUESTIONS.md` |
| First seven day continuous collection window | January 10, 2027 |
| First weekly snapshot | January 15, 2027 |
| Validation results against external labels | January 20, 2027 |
| Independent reimplementation of M1 by a second person | Done on December 26, 2026 by an external implementer in JavaScript (Node 26.13.0): 2,739 scored rows agree field by field with the spec and frozen CSV at ba9296a; all summary statistics and threshold shares match. One documentation defect found and fixed: `docs/REPRODUCE-M1.md` printed `2^64` decimal for `2^192`; the formula itself uses `2^192`, corrected to `6277101735386680763835789423207666416102355444464034512896` (`1n << 192n`) |
| A second look at the grey literature the first search did not cover | Done on December 16, 2026: it found a commercial competitor, F22. One more pass remains open before the submission |

