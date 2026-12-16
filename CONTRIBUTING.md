# Contributing

Execution Index is a measurement artifact. Contributions that make it more
reproducible, more honest or more precise are welcome. Contributions that
make it look better are not.

## The one rule

**Do not change a published number without changing the method that produced
it, and recording the change.**

The metric definitions, the thresholds and the filters live in
`METHODOLOGY.md` and are pre-registered. If you believe a definition is
wrong, open an issue and argue the case before changing the code. If the
definition changes, the change log at the bottom of `METHODOLOGY.md` gets a
row with the date, the change and the reason.

The same applies to the pool universe. `data/pools.json` is selected by a
documented rule and frozen. Changing the selection rule changes the
universe, and the change has to be visible.

## What helps

- **An independent implementation of M1** in another language or by another
  person, on one pool over one day, with the outputs diffed. This is the
  single highest value contribution available and it is listed as open in
  the methodology. The task is written down, with the input data, the
  expected output and every precision rule: see
  [`docs/REPRODUCE-M1.md`](docs/REPRODUCE-M1.md). Clone the repository and
  run it; nothing needs an account, a paid service or a private key. The
  task is open as [issue
  1](https://github.com/aihbusiness77-pixel/execution-index/issues/1), so
  a comment with the output and the diff is enough to contribute. The
  repository already contains a second implementation written by the same
  author, in `validation/independent_m1.py`; it caught a real arithmetic
  defect, and the test suite runs it on every push. It is labelled as an
  internal cross check everywhere it appears, because it cannot catch a
  misconception that the author holds twice. An external one can. A
  pull request whose diff is not zero is a better contribution than one
  whose diff is zero: a disagreement is a defect in this repository's
  method or arithmetic, and the smallest disagreement is worth more than
  the largest.
- **A venue identification** for an address that is currently labelled
  unidentified, with the evidence: verified contract source, deployment
  registry, or observed behaviour.
- **A router interface** that lets the trader's bound be decoded where the
  project currently only has an empirical profile.
- **A bug in the decoder**, with a block range or a transaction hash that
  demonstrates it.
- **A validation** against an independent source: a price quote, a
  benchmark, a second measurement.

## What does not help

- A different metric that looks more impressive.
- A threshold that produces a cleaner headline.
- A venue label asserted from memory. The registry records evidence for
  each label, and three malformed addresses in the first version of the
  registry are the reason.
- A change that makes the code shorter at the cost of making the reasoning
  invisible. Every unusual choice in this repository has a comment that
  explains why, and most of them have a section in `DECISIONS.md`.

## How to work

The package uses the Python standard library only, and supports Python 3.11.

```bash
python -m unittest discover -s tests -v
```

The test suite is offline. It replays golden fixtures captured from real
Arbitrum blocks, so a change that would alter a published number breaks a
test.

Before opening a pull request:

1. Run the test suite.
2. Run `bash scripts/reproduce.sh` and check that it reproduces every
   published number: the metrics from the archive, the golden fixtures,
   the external reproduction task, the reference price sensitivity, the USDG
   benchmark and the measured size curves the `Check` page estimates from.
3. Run `python scripts/pipeline.py --blocks 20000` and check that the
   snapshot it produces is consistent with the previous one.
4. If your change alters a metric, include the new snapshot and the diff in
   the pull request, and add the row to the change log in `METHODOLOGY.md`.
5. Keep the repository English only and free of emoji.

## Style

- Short sentences, one idea each.
- Numbers carry their unit and their window. A number without a window is
  not publishable.
- Tables over prose for anything numeric.
- No marketing adjectives in the results, and no promises about future
  results in the present tense.

## Reporting a security issue

This project holds no keys in the repository. The only key it uses is the
testnet publishing key, which lives in a file git ignores, holds testnet
funds and nothing else, and signs two testnet deployments. There is
nothing in the measurement itself to exploit. If you find a bug in the
measurement, open an issue, or open a pull request with a fix and a test.
