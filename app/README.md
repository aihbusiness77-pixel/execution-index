# Check

Check is the product view of Execution Index: a pre-trade estimator for
what a swap on Arbitrum One is likely to cost, in basis points, between the
quoted price and the realized price.

It is a single static page. There is no build step, no dependency, no
framework, no CDN link and no network request at runtime. The page holds
no keys, signs no transactions and asks for no funds.

## Running it locally

From the repository root:

```bash
python -m http.server 8000
```

Then open `http://localhost:8000/app/`.

The page also works when opened directly as a file, with `file://`.

## The published page

The page is published from the repository:

**https://aihbusiness77-pixel.github.io/execution-index/**

The publication is a GitHub Actions workflow, `.github/workflows/pages.yml`.
The artifact is this directory as it is: no build, no dependency, no
bundler and no runtime request. The workflow checks that the page still
carries the published numbers before it uploads it, so a page that has
drifted away from the data is not published.

## What each file does

| File | Purpose |
|---|---|
| `index.html` | The page. Semantic HTML, labelled form fields, the reference distribution, the method, and the reproduction commands. Everything except the live estimate is readable with JavaScript disabled. |
| `styles.css` | The visual system. A dark, neutral instrument palette with a visible focus state, a skip link, and reduced-motion support. No web fonts: the type stack is the system one, so the page makes no external request. |
| `app.js` | The estimate model and the form behaviour. Plain JavaScript, no framework, wrapped in an IIFE. |

## The estimate model

The model is deliberately small and is stated on the page itself. Every
number in it is measured.

```
gross shortfall estimate
    = the pool's fee
    + the measured excess shortfall of that pool at that notional size,
      at the selected percentile

expected headroom
    = slippage tolerance in basis points
    - gross shortfall estimate
```

- **The quoted price** is the selected pool's mid from the published raw
  window, at the block of the last observed Swap event in that pool. It is
  a static snapshot reference, not a live quote.
- **The fee** is what the pool charged in the measured swaps. For a pool
  whose fee is fixed that is the tier it publishes, from `data/pools.json`.
  For a pool whose fee moves with the tick it is the median fee the pool
  actually charged, because that is the fee the measured allowance is net
  of. Either way it is converted from parts per million to basis points by
  dividing by one hundred.
- **The measured allowance** is the median, p90 or p99 of the excess
  shortfall beyond that fee, for the swaps that pool executed at the
  selected notional size, measured over the committed archive with the
  method of the index. It comes from `data/derived/pool_buckets.json`.

There is no modelled price impact term. The size effect is inside the
measurement, because the measurement buckets swaps by size. When a pool has
fewer than 30 measured swaps at a size, the market curve for the same size
is used; when that is too thin as well, the published market headline is
used. The page says which curve it used and how many swaps it holds, next
to every number it shows.

The model is a planning allowance, not a causal decomposition, and it is
labelled as an estimate everywhere it appears.

## Where the numbers come from

The page makes no runtime request, so the reference values are baked into
`app.js`. Each one is checked against the repository's published
artifacts:

| Value | Source |
|---|---|
| Excess percentiles (median, p90, p99) | `data/derived/summary.json`, M1 `excess_beyond_disclosed_fee` |
| Threshold shares | `data/derived/summary.json`, M1 `excess_threshold_shares_pct` |
| Measured size curves, per pool and per bucket | `data/derived/pool_buckets.json`, written into the page by `scripts/sync_app.py` |
| The USDG benchmark table | `data/derived/usdg_benchmark.json`, written into the page by `scripts/sync_app.py` |
| Pool addresses, fee tiers, reserves, token pairs | `data/pools.json` |
| Pool mids | The last observed `sqrtPriceX96` per pool in the published collection windows |
| Token prices | `data/prices.json` |
| The on-chain deployments | `data/deployments.json`, written into the page by `scripts/sync_app.py` |

## What the page may link to

The page loads nothing from outside itself: every resource it needs is a
file in this directory, there is no font from a CDN, no analytics and no
`fetch`. The test suite holds that.

It does link out in two ways, and both are navigations rather than
requests. The first is to the repository itself, for the methodology, the
data, the snapshots and the source. The second is to the block explorer
of each on-chain deployment, so that the contract address on the page can
be checked by the reader with one click: an address nobody can open is not
evidence. The allowed explorer hosts are read from
`data/deployments.json`, so the exception cannot widen without the test
noticing.

## Validation

- Trade size below 100 USD is rejected, because that is the published
  notional floor.
- Empty and non-numeric inputs are rejected with an inline message and
  the field is marked `aria-invalid`.
- Token in and token out must differ, and the pair must have a built-in
  pool.
- The slippage tolerance cannot be negative.
- Every error message names the field and is announced through a
  `role="alert"` summary.

## Accessibility

- A skip link is the first focusable element.
- Every control has a real `<label>`.
- The visible focus ring is defined on `:focus-visible` and is not
  removed.
- The estimate result lives in an `aria-live="polite"` region.
- The distribution bar carries a text `aria-label` that states the four
  segment shares, so the shape is available without seeing the graphic.
- The output panel carries `aria-busy` while it updates.
- `prefers-reduced-motion` is respected.
- The colour palette keeps body text and the muted text above the
  contrast threshold on the page background.
