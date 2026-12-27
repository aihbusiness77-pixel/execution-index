# Reproduce M1 on one pool

This is a task, not a request for a favour.

The project asks for one thing more than anything else: an independent
implementation of its headline metric, written by somebody who did not
write it, whose output is diffed against ours. The internal second
implementation in `validation/independent_m1.py` does not count, because
it was written by the same author and therefore cannot catch a
misconception the author holds twice. It found two arithmetic defects,
which is a good argument for the exercise, but a bad reason to stop at
it.

Everything you need is in this repository, and nothing needs an account,
a paid service or a private key.

## The task in one paragraph

Take the swaps of one pool over one block range on Arbitrum One, compute
for each of them the execution shortfall against the price that pool's
previous swap left at, subtract the fee the pool charged, and publish the
distribution of what is left. The input file is in the repository, the
expected output is in the repository, and the rules are below. If your
numbers differ from the expected ones, that is a finding, and the project
wants it more than it wants agreement.

## The input

`data/repro/m1_task_usdc_weth.csv`, one row per swap, in chain order.

| Column | Meaning |
|---|---|
| `block_number` | The block the swap is in. |
| `log_index` | The index of the swap event inside the block. Together with the block number it orders the swaps. |
| `tx_hash` | The transaction. It is there so that a row can be found on a block explorer. |
| `pool_address` | The pool. Every row in this file is the same pool. |
| `token0`, `token1` | The pool's tokens, in the pool's own order. |
| `decimals0`, `decimals1` | The decimals of those tokens. |
| `amount0`, `amount1` | The swap amounts, as signed integers: the amount of token0 and token1 that entered and left the pool. A negative amount is the one that left. |
| `sqrt_price_x96` | The pool price after this swap, as the Uniswap V3 square root price. |
| `fee_ppm` | The pool fee in parts per million at this swap, read on chain at this block. |
| `price_token_in_usd` | The price of the token that came in, in US dollars, as recorded by the collector at collection time. It is only used for the notional floor. |

The amounts and the square root price are decimal strings. Read them as
arbitrary precision integers. A JSON or CSV parser that maps them to
double precision floats will lose the low digits and will not agree with
the expected output.

### The first row is a seed

The first row of the file has no reference price: it is the first swap of
this pool in the published series, and the price it left the pool at is
what the second row is measured against. It is not scored, and it is not
a loss. The production code skips the first swap of every pool for the
same reason.

## The definitions

Everything below is exact rational arithmetic. Do not use floating point
for the prices or for the shortfall; use it only for the notional, and
even there the rule is fixed.

### 1. The reference price

For a swap, the reference price is the price the pool's previous swap
left behind. The previous swap is the previous row of the file, because
the file is in chain order and covers one pool.

From the previous row's `sqrt_price_x96`:

```
reference = (sqrt_price_x96^2 * 10^decimals0) / (2^192 * 10^decimals1)
```

as a fraction of whole token1 per whole token0. `2^192` is
`6277101735386680763835789423207666416102355444464034512896`.
In JavaScript use `1n << 192n`; do not type the decimal expansion by hand.

This is exact for Uniswap V3 style pools, because the pool price only
changes when a swap touches it. The pool in this task is one of them.

### 2. The realized price

```
realized = (|amount1| * 10^decimals0) / (|amount0| * 10^decimals1)
```

again as a fraction of whole token1 per whole token0.

### 3. The execution shortfall

The shortfall is the relative distance between the realized price and the
reference price, in basis points, signed so that positive means the
trader received a worse outcome than the reference.

Let `ratio = realized / reference`, computed as one fraction over one
fraction. Then:

```
shortfall_bps = (ratio - 1) * 10_000
```

with the sign flipped when the trader paid token0 and received token1,
that is when `amount0 > 0`: the trader sold token0 and bought token1, so
a realized price below the reference is worse for them, and the raw
`ratio - 1` is negative in that case.

Keep the result as an exact fraction. The threshold counts below are made
on it.

### 4. The rounding

Round **once**, at the end, to four decimal places, with halves away from
zero. Nothing else is rounded before that point.

The production implementation does this by integer arithmetic on the
fraction, so the result does not depend on the order of the operations:

```
scaled = numerator * 10_000
if scaled >= 0: rounded = (2 * scaled + denominator) // (2 * denominator)
else:           rounded = -((2 * -scaled + denominator) // (2 * denominator))
value = rounded / 10_000
```

### 5. The gross and the excess

```
gross_bps  = shortfall_bps
fee_bps    = fee_ppm / 100
excess_bps = gross_bps - fee_bps
```

The gross shortfall contains the fee, because the Uniswap V3 `Swap` event
reports the input amount inclusive of the fee the pool retained. The
excess is what the published fee does not explain: the price impact, the
ordering, and any other effect. It is the headline signal.

### 6. The notional and the floor

```
notional_usd = (raw amount of the token that came in / 10^its decimals)
               * price_token_in_usd
```

A swap is in the headline set when `notional_usd >= 100`. The floor is
pre-registered and is applied to every pool and every venue alike.

The floor exists because below one hundred dollars the fee is rounded to
whole token units, and that rounding is a large fraction of the traded
amount. A swap that moves two units of an eight decimal token pays a fee
of one unit, which is a fifty percent effective fee rather than the
disclosed five basis points. That is a property of integer arithmetic and
not a property of execution quality, so it would contaminate the metric.
The unfiltered distribution is published beside the filtered one, so the
effect of the floor is visible.

In this task, no notional is within twenty cents of the floor, so no
implementation can disagree with another about which side of it a swap
falls on because of floating point.

### 7. The summary statistics

For a column of values, sort it ascending and take the value at index

```
ceil(fraction * n) - 1
```

for the median at `fraction = 0.50`, the p10 at `0.10`, the p90 at
`0.90` and the p99 at `0.99`. This is the nearest rank percentile. The
median is therefore the nearest rank median and **not** the mean of the
two middle values, and an implementation that uses the other median will
not match on an even count.

Report, for the gross column and for the excess column: `n`, `median`,
`p10`, `p90`, `p99`, `mean`, `min`, `max`, each rounded to four decimal
places.

### 8. The threshold shares

For each of the thresholds 1, 5, 10, 50 and 100 basis points, the share
of swaps whose excess is **strictly greater** than the threshold, as a
percentage of the set.

Count on the exact rational excess, not on the rounded value. A swap
whose exact excess is 1.00004 basis points is worse than one basis point
even though its published value of 1.0 is not. The production code found
three swaps in the published series that sit within half of the last
published digit of a threshold, which is why the rule is stated this way.

Report the shares for the headline set and for the unfiltered set.

## The expected output

Two files are in the repository:

- `data/repro/m1_expected_usdc_weth.csv`, one row per scored swap, with
  the direction, the gross shortfall, the excess shortfall, the notional
  and whether the swap is in the headline set.
- `data/repro/m1_expected_usdc_weth.json`, the summary: the gross and
  excess statistics for the headline set and for the unfiltered set, and
  the threshold shares for both.

The task is 2,740 rows: one seed and 2,739 scored swaps, of which 2,421
are in the headline set.

The expected values were produced by the production pipeline, and they
are the same numbers the pipeline produces for this pool over this range.

## How to report

The task is open as issue 1 in this repository,
[Independent M1 reimplementation](https://github.com/aihbusiness77-pixel/execution-index/issues/1).
Comment there, or open a pull request that adds your implementation and
a note with:

1. your per-swap output, in the same column format as the expected file,
   or the summary alone if you prefer;
2. a diff against the expected file, or the summary difference;
3. the language, the runtime and anything you had to decide that this
   document does not specify.

A pull request with a diff of zero is a useful result. A pull request
with a diff is a better one, and the project will treat a disagreement as
a defect in this document or in the implementation, not as a failure by
the contributor.

If you find a case where the two disagree, the smallest case is the most
valuable: the block number, the log index and the two numbers.

## What is out of scope

- M2, M3, M4 and M5. The size curve needs the notional, which this task
  has, but the trader's own bound needs the transaction calldata, and
  the venue classification needs the transaction destination. Both are
  separate tasks and both are open.
- The live series. The task is frozen: the block range is fixed and the
  expected output will not change.
- The USD price. The task uses the price the collector recorded, frozen in
  the input file. Refreshing prices is the collector's job.
- Finding the swaps yourself. The file is the input. If you would rather
  read the chain yourself, use the pool address and the block range with
  any public Arbitrum endpoint; the `eth_getLogs` call for the Uniswap V3
  `Swap` topic over that pool address is enough, and the project does it
  in `execution_index/collector.py`.

## The rules the project follows

- The method is pre-registered. `METHODOLOGY.md` was committed before the
  final numbers existed, with the commit hash recorded in the repository.
- Every published number is reproducible from the committed archive with
  one command and no network access.
- A change to a metric, a threshold or a filter is recorded in the
  change log in `METHODOLOGY.md`, with the reason and with what it moved.
- Numbers carry their unit and their window. A number without a window is
  not publishable.
- English only, and no emoji.
