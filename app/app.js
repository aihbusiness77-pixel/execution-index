"use strict";

/*
 * Check Estimate v2
 *
 * A deliberately small, transparent browser model. It does not fetch data,
 * sign a transaction, or connect to a wallet.
 *
 * Every number it shows is a measured number:
 *
 *   - the quoted price is the pool mid left behind by the last Swap event
 *     observed for that pool in the published collection windows;
 *   - the fee is the tier the pool publishes;
 *   - the execution allowance beyond that fee is the measured distribution
 *     of excess shortfall for the selected pool and notional size bucket,
 *     computed with the method of the index over the committed archive.
 *
 * There is no modelled price impact term. The size effect is inside the
 * measurement, because the measurement buckets swaps by size.
 *
 * Published values below are copied from:
 *   data/derived/summary.json      (generated 2026-12-15T17:31:46.219743+00:00)
 *   data/derived/pool_buckets.json (the measured size curve of every pool)
 *   data/derived/usdg_benchmark.json (the measured USDG benchmark)
 *   data/pools.json                (pool fees, addresses, and USD reserves)
 *   data/prices.json               (static token reference prices, fetched
 *                                   2026-12-13T22:58:46.179039Z)
 *   the collection windows pinned in data/derived/summary.json
 *                               (last observed pool mid used for each
 *                               static quote)
 *
 * The measured curves are written in by scripts/sync_app.py, so the page
 * cannot drift away from the archive it quotes.
 */

(function () {
  const MIN_TRADE_USD = 100;
  const SNAPSHOT_DATE = "2026-12-15T095811Z";
  const PRICE_DATE = "2026-12-13";
  const HEADLINE_SWAPS = 114125;

  const PUBLISHED_EXCESS_BPS = Object.freeze({
    median: 0.4634,
    p90: 1.7922,
    p99: 7.0071,
  });

  /*
   * The pre-registered size buckets of the index, in US dollars. The
   * boundaries are the same ones the measurement uses: a bucket holds the
   * swaps from its low bound up to, but not including, its high bound.
   */
  const SIZE_BUCKETS = Object.freeze([
    { name: "100_1k", low: 100, high: 1000, label: "$100 to $1,000" },
    { name: "1k_10k", low: 1000, high: 10000, label: "$1,000 to $10,000" },
    { name: "10k_100k", low: 10000, high: 100000, label: "$10,000 to $100,000" },
    { name: "over_100k", low: 100000, high: Infinity, label: "above $100,000" },
  ]);

  const PROFILES = Object.freeze({
    median: {
      label: "Median",
      description: "the typical measured swap",
    },
    p90: {
      label: "p90",
      description: "nine swaps in ten at or below this excess",
    },
    p99: {
      label: "p99",
      description: "one swap in 100 at or below this excess",
    },
  });

  // USD reference prices from data/prices.json. They are deliberately static:
  // this view must make no network request at runtime. They convert the USD
  // notional into token quantities; the quoted price itself comes from the
  // selected pool's snapshot mid.
  const TOKEN_PRICES_USD = Object.freeze({
    USDC: 0.9994360164,
    USDG: 1.0000984597,
    WETH: 1473.46,
    WBTC: 47788.3164309064,
    USDT: 0.9987617483,
    ARB: 0.09895111321,
  });

  const TOKEN_ORDER = Object.freeze([
    "USDC",
    "USDG",
    "WETH",
    "WBTC",
    "USDT",
    "ARB",
  ]);

  /*
   * A small built-in table of common Arbitrum One pools.
   *
   * Addresses, fee tiers, protocols, and total USD reserves come from
   * data/pools.json. quote1Per0 is the pool mid after the last Swap event
   * observed for that pool in the published collection windows, expressed as token1
   * per token0. quoteBlock records the block from which that quote came.
   */
  const POOLS = Object.freeze([
    {
      id: "0xc6962004f452be9203591991d15f6b388e09e8d0",
      token0: "WETH",
      token1: "USDC",
      protocol: "Uniswap V3",
      feePpm: 500,
      reserveUsd: 18420668.957,
      quote1Per0: 1371.1601113975616,
      quoteBlock: 533502429,
    },
    {
      id: "0x2f5e87c9312fa29aed5c179e456625d79015299c",
      token0: "WBTC",
      token1: "WETH",
      protocol: "Uniswap V3",
      feePpm: 500,
      reserveUsd: 14058498.8371,
      quote1Per0: 32.65345027830829,
      quoteBlock: 533502540,
    },
    {
      id: "0x0e4831319a50228b9e450861297ab92dee15b44f",
      token0: "WBTC",
      token1: "USDC",
      protocol: "Uniswap V3",
      feePpm: 500,
      reserveUsd: 3489872.0929,
      quote1Per0: 44780.995784758336,
      quoteBlock: 533502514,
    },
    {
      id: "0x5969efdde3cf5c0d9a88ae51e47d721096a97203",
      token0: "WBTC",
      token1: "USDT",
      protocol: "Uniswap V3",
      feePpm: 500,
      reserveUsd: 2257562.137,
      quote1Per0: 44818.211463957065,
      quoteBlock: 533502429,
    },
    {
      id: "0xc6f780497a95e246eb9449f5e4770916dcd6396a",
      token0: "WETH",
      token1: "ARB",
      protocol: "Uniswap V3",
      feePpm: 500,
      reserveUsd: 1488369.5706,
      quote1Per0: 13909.603716947066,
      quoteBlock: 533502389,
    },
    {
      id: "0x641c00a822e8b671738d32a431a4fb6074e5c79d",
      token0: "WETH",
      token1: "USDT",
      protocol: "Uniswap V3",
      feePpm: 500,
      reserveUsd: 3494673.3032,
      quote1Per0: 1372.1635565148417,
      quoteBlock: 533502498,
    },
    {
      id: "0xbe3ad6a5669dc0b8b12febc03608860c31e2eef6",
      token0: "USDC",
      token1: "USDT",
      protocol: "Uniswap V3",
      feePpm: 100,
      reserveUsd: 810748.0423,
      quote1Per0: 1.0007566428417356,
      quoteBlock: 533502499,
    },
    {
      id: "0xc473e2aee3441bf9240be85eb122abb059a3b57c",
      token0: "WETH",
      token1: "USDC",
      protocol: "Uniswap V3",
      feePpm: 3000,
      reserveUsd: 2501192.69,
      quote1Per0: 1371.421328567512,
      quoteBlock: 533495112,
    },
    {
      id: "0x6985cb98ce393fce8d6272127f39013f61e36166",
      token0: "WBTC",
      token1: "USDC",
      protocol: "Uniswap V3",
      feePpm: 3000,
      reserveUsd: 277985.1402,
      quote1Per0: 44754.79619435223,
      quoteBlock: 533501659,
    },
    {
      id: "0x97bca422ec0ee4851f2110ea743c1cd0a14835a1",
      token0: "ARB",
      token1: "USDT",
      protocol: "Uniswap V3",
      feePpm: 3000,
      reserveUsd: 59916.9592,
      quote1Per0: 0.0986893132391054,
      quoteBlock: 533500072,
    },
    /*
     * The two USDG pools. USDG is Paxos's Global Dollar, and it is the unit
     * the buildathon prizes are paid in. Both carry their own measured
     * curve below, because the market curve is the wrong number for them:
     * the USDG/USDC pool is the cheapest tier in the universe and the
     * USDG/ARB pool is one of the most expensive.
     */
    {
      id: "0x09328be718d89228a985471bb470988a34d0b162",
      token0: "USDG",
      token1: "USDC",
      protocol: "Camelot V3",
      feePpm: 9,
      reserveUsd: 1014272.7592,
      quote1Per0: 1.0001479434299831,
      quoteBlock: 533500419,
    },
    {
      id: "0xe41723a9fca1eac0f18728d4583510aa7377901b",
      token0: "USDG",
      token1: "ARB",
      protocol: "Camelot V3",
      feePpm: 1373,
      reserveUsd: 13553.621,
      quote1Per0: 10.153512939939969,
      quoteBlock: 533501690,
    },
  ]);

  /*
   * BEGIN MEASURED CURVES
   * Written by scripts/sync_app.py from data/derived/pool_buckets.json.
   * Do not edit by hand: the next sync overwrites this block.
   */
  const MEASURED = Object.freeze({
    "minSamples": 30,
    "market": {
      "100_1k": { "n": 94953, "median": 0.4531, "p90": 1.8212, "p99": 7.1053 },
      "10k_100k": { "n": 593, "median": 0.8038, "p90": 5.1368, "p99": 12.3621 },
      "1k_10k": { "n": 18563, "median": 0.4983, "p90": 1.5841, "p99": 4.9627 },
      "headline": { "n": 114125, "median": 0.4634, "p90": 1.7922, "p99": 7.0071 },
      "over_100k": { "n": 16, "median": 0.0716, "p90": 3427.746, "p99": 53380.7357 }
    },
    "pools": {
      "0x09328be718d89228a985471bb470988a34d0b162": {
        "feePpm": [9, 12],
        "feeBps": 0.09,
        "buckets": {
          "100_1k": { "n": 108, "median": 0.0002, "p90": 0.0009, "p99": 0.0018 },
          "10k_100k": { "n": 144, "median": 0.0151, "p90": 0.0457, "p99": 0.1059 },
          "1k_10k": { "n": 208, "median": 0.0035, "p90": 0.01, "p99": 0.1862 },
          "over_100k": { "n": 10, "median": 0.0595, "p90": 0.0882, "p99": 0.2356 }
        }
      },
      "0x0e4831319a50228b9e450861297ab92dee15b44f": {
        "feePpm": [500, 500],
        "feeBps": 5.0,
        "buckets": {
          "100_1k": { "n": 14251, "median": 0.3818, "p90": 0.6071, "p99": 0.8739 },
          "10k_100k": { "n": 2, "median": 9.4126, "p90": 21.7919, "p99": 21.7919 },
          "1k_10k": { "n": 1955, "median": 1.027, "p90": 2.1034, "p99": 4.4424 }
        }
      },
      "0x2f5e87c9312fa29aed5c179e456625d79015299c": {
        "feePpm": [500, 500],
        "feeBps": 5.0,
        "buckets": {
          "100_1k": { "n": 1561, "median": 0.0389, "p90": 0.0672, "p99": 0.0773 },
          "10k_100k": { "n": 283, "median": 0.9619, "p90": 2.1673, "p99": 5.1044 },
          "1k_10k": { "n": 5260, "median": 0.1955, "p90": 0.4769, "p99": 0.6765 },
          "over_100k": { "n": 1, "median": 8.6907, "p90": 8.6907, "p99": 8.6907 }
        }
      },
      "0x5969efdde3cf5c0d9a88ae51e47d721096a97203": {
        "feePpm": [500, 500],
        "feeBps": 5.0,
        "buckets": {
          "100_1k": { "n": 9856, "median": 0.5349, "p90": 1.1191, "p99": 2.0173 },
          "10k_100k": { "n": 1, "median": 4.6277, "p90": 4.6277, "p99": 4.6277 },
          "1k_10k": { "n": 1217, "median": 0.458, "p90": 2.3337, "p99": 5.353 }
        }
      },
      "0x641c00a822e8b671738d32a431a4fb6074e5c79d": {
        "feePpm": [500, 500],
        "feeBps": 5.0,
        "buckets": {
          "100_1k": { "n": 6755, "median": 0.9087, "p90": 1.7485, "p99": 5.0112 },
          "1k_10k": { "n": 31, "median": 8.6257, "p90": 18.899, "p99": 30.3934 }
        }
      },
      "0x6985cb98ce393fce8d6272127f39013f61e36166": {
        "feePpm": [3000, 3000],
        "feeBps": 30.0,
        "buckets": {
          "100_1k": { "n": 753, "median": 1.0588, "p90": 2.9133, "p99": 5.4031 }
        }
      },
      "0xbe3ad6a5669dc0b8b12febc03608860c31e2eef6": {
        "feePpm": [100, 100],
        "feeBps": 1.0,
        "buckets": {
          "100_1k": { "n": 176, "median": 0.001, "p90": 0.0035, "p99": 0.0114 },
          "10k_100k": { "n": 38, "median": 0.0653, "p90": 0.264, "p99": 2.5035 },
          "1k_10k": { "n": 123, "median": 0.0089, "p90": 0.0281, "p99": 0.1688 },
          "over_100k": { "n": 3, "median": 0.3116, "p90": 2.111, "p99": 2.111 }
        }
      },
      "0xc473e2aee3441bf9240be85eb122abb059a3b57c": {
        "feePpm": [3000, 3000],
        "feeBps": 30.0,
        "buckets": {
          "100_1k": { "n": 1167, "median": 0.8984, "p90": 1.9515, "p99": 4.6362 },
          "1k_10k": { "n": 10, "median": 7.2356, "p90": 12.0342, "p99": 16.4537 }
        }
      },
      "0xc6962004f452be9203591991d15f6b388e09e8d0": {
        "feePpm": [500, 500],
        "feeBps": 5.0,
        "buckets": {
          "100_1k": { "n": 17614, "median": 0.2394, "p90": 0.3371, "p99": 0.4433 },
          "10k_100k": { "n": 85, "median": 6.2879, "p90": 9.9121, "p99": 23.2659 },
          "1k_10k": { "n": 6874, "median": 0.6832, "p90": 1.2605, "p99": 3.2051 },
          "over_100k": { "n": 2, "median": 3427.746, "p90": 53380.7357, "p99": 53380.7357 }
        }
      },
      "0xc6f780497a95e246eb9449f5e4770916dcd6396a": {
        "feePpm": [500, 500],
        "feeBps": 5.0,
        "buckets": {
          "100_1k": { "n": 15283, "median": 0.4821, "p90": 1.0639, "p99": 1.6472 },
          "1k_10k": { "n": 540, "median": 2.301, "p90": 3.7778, "p99": 8.0448 }
        }
      },
      "0xe41723a9fca1eac0f18728d4583510aa7377901b": {
        "feePpm": [1373, 2582],
        "feeBps": 15.24,
        "buckets": {
          "100_1k": { "n": 363, "median": 4.5301, "p90": 12.491, "p99": 26.2317 },
          "1k_10k": { "n": 1, "median": 44.3816, "p90": 44.3816, "p99": 44.3816 }
        }
      }
    }
  });
  /*
   * END MEASURED CURVES
   */

  const form = document.getElementById("check-form");
  const tokenInInput = document.getElementById("token-in");
  const tokenOutInput = document.getElementById("token-out");
  const tradeSizeInput = document.getElementById("trade-size");
  const toleranceInput = document.getElementById("slippage-tolerance");
  const poolSelect = document.getElementById("pool-select");
  const profileSelect = document.getElementById("profile-select");
  const profileHint = document.getElementById("profile-select-hint");
  const estimateButton = document.getElementById("estimate-button");
  const resetButton = document.getElementById("reset-button");
  const formError = document.getElementById("form-error");

  const estimateState = document.getElementById("estimate-state");
  const estimateVerdict = document.getElementById("estimate-verdict");
  const estimateContext = document.getElementById("estimate-context");
  const quotedPriceValue = document.getElementById("quoted-price-value");
  const quotedPriceUnit = document.getElementById("quoted-price-unit");
  const realizedPriceValue = document.getElementById("realized-price-value");
  const realizedPriceUnit = document.getElementById("realized-price-unit");
  const outputQuantities = document.getElementById("output-quantities");
  const shortfallValue = document.getElementById("shortfall-value");
  const feeValue = document.getElementById("fee-value");
  const feeScope = document.getElementById("fee-scope");
  const executionValue = document.getElementById("execution-value");
  const executionScope = document.getElementById("execution-scope");
  const headroomValue = document.getElementById("headroom-value");
  const estimatedCost = document.getElementById("estimated-cost");
  const poolCompare = document.getElementById("pool-compare");
  const poolCompareNote = document.getElementById("pool-compare-note");
  const poolCompareBody = document.getElementById("pool-compare-body");

  const numberFormatter = new Intl.NumberFormat("en-US");
  const usdCostFormatter = new Intl.NumberFormat("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

  function populateTokenSelect(select, selectedValue) {
    select.replaceChildren();
    TOKEN_ORDER.forEach(function (symbol) {
      const option = document.createElement("option");
      option.value = symbol;
      option.textContent = symbol;
      option.selected = symbol === selectedValue;
      select.appendChild(option);
    });
  }

  function poolsForPair(tokenIn, tokenOut) {
    return POOLS.filter(function (pool) {
      return (
        (pool.token0 === tokenIn && pool.token1 === tokenOut) ||
        (pool.token0 === tokenOut && pool.token1 === tokenIn)
      );
    });
  }

  function availableOutputTokens(tokenIn) {
    return TOKEN_ORDER.filter(function (symbol) {
      return symbol !== tokenIn && poolsForPair(tokenIn, symbol).length > 0;
    });
  }

  function updateTokenOutOptions(preferredValue) {
    const options = availableOutputTokens(tokenInInput.value);
    tokenOutInput.replaceChildren();

    options.forEach(function (symbol) {
      const option = document.createElement("option");
      option.value = symbol;
      option.textContent = symbol;
      tokenOutInput.appendChild(option);
    });

    if (options.indexOf(preferredValue) !== -1) {
      tokenOutInput.value = preferredValue;
    } else if (options.length > 0) {
      tokenOutInput.selectedIndex = 0;
    }
  }

  function populateProfileSelect() {
    profileSelect.replaceChildren();
    Object.keys(PROFILES).forEach(function (key) {
      const profile = PROFILES[key];
      const option = document.createElement("option");
      option.value = key;
      option.textContent = profile.label;
      option.title = profile.description;
      profileSelect.appendChild(option);
    });
    profileSelect.value = "median";
  }

  /*
   * The size bucket of a trade, with the boundaries the measurement uses:
   * a bucket holds the swaps from its low bound up to, but not including,
   * its high bound.
   */
  function bucketForTrade(tradeSize) {
    for (let index = 0; index < SIZE_BUCKETS.length; index += 1) {
      const bucket = SIZE_BUCKETS[index];
      if (tradeSize >= bucket.low && tradeSize < bucket.high) {
        return bucket;
      }
    }
    return SIZE_BUCKETS[0];
  }

  /*
   * The fee component of the estimate.
   *
   * For a pool with a fixed fee this is the tier the pool publishes. For
   * a pool whose fee moves with the tick it is the median fee the pool
   * actually charged in the measured swaps, because that is the fee the
   * measured allowance is net of. The published tier stays visible in the
   * pool list either way.
   */
  function feeComponentFor(pool) {
    const curves = pool ? MEASURED.pools[pool.id] : null;
    if (curves && curves.feeBps !== undefined && curves.feeBps !== null) {
      const low = curves.feePpm[0];
      const high = curves.feePpm[1];
      const range =
        low === high
          ? formatFeePpm(low) + " in this window"
          : formatFeePpm(low) + " to " + formatFeePpm(high) + " in this window";
      return {
        bps: curves.feeBps,
        scope:
          "the median fee this pool charged in the measured swaps (" +
          range +
          ")",
      };
    }
    return {
      bps: pool.feePpm / 100,
      scope: "the fee tier the pool publishes",
    };
  }

  /*
   * The measured reference for a pool and a trade size.
   *
   * The first choice is the pool's own measured curve at that size. When
   * the pool has too few measured swaps at that size to carry a
   * percentile, the market curve for the same size is used. When the
   * market curve is too thin as well, the market curve for all sizes is
   * used, which is the published headline distribution.
   *
   * All three are measured over the same archive with the same method,
   * and the page says which one it used.
   */
  function referenceFor(pool, bucketName) {
    const poolCurves = pool ? MEASURED.pools[pool.id] : null;
    if (poolCurves) {
      const curve = poolCurves.buckets[bucketName];
      if (curve && curve.n >= MEASURED.minSamples) {
        return {
          values: curve,
          scope: "measured in this pool at this size",
          n: curve.n,
        };
      }
    }
    const marketCurve = MEASURED.market[bucketName];
    if (marketCurve && marketCurve.n >= MEASURED.minSamples) {
      return {
        values: marketCurve,
        scope: "measured across the market at this size",
        n: marketCurve.n,
      };
    }
    const headline = MEASURED.market.headline || {
      n: HEADLINE_SWAPS,
      median: PUBLISHED_EXCESS_BPS.median,
      p90: PUBLISHED_EXCESS_BPS.p90,
      p99: PUBLISHED_EXCESS_BPS.p99,
    };
    return {
      values: headline,
      scope: "measured across the market, all sizes",
      n: headline.n,
    };
  }

  function updateProfileHint(reference) {
    if (!profileHint) {
      return;
    }
    profileHint.textContent =
      "Measured excess beyond the disclosed fee, " +
      reference.scope +
      ", " +
      numberFormatter.format(reference.n) +
      " swaps: median " +
      formatBps(reference.values.median) +
      " bps, p90 " +
      formatBps(reference.values.p90) +
      " bps, p99 " +
      formatBps(reference.values.p99) +
      " bps.";
  }

  /*
   * The pools of this pair, at this size, side by side.
   *
   * Every pool is estimated with the same rule as the selected one: its
   * fee plus the chosen percentile of its measured excess, the pool's own
   * curve when it has enough swaps at this size and the market curve
   * otherwise. The rows are ordered by the total, so the cheapest pool is
   * first, and the sample count is shown on every row because a cheap
   * number from three swaps is not a measurement.
   */
  function renderPoolComparison(input, bucketName) {
    if (!poolCompare) {
      return;
    }
    const matching = poolsForPair(input.tokenIn, input.tokenOut);
    if (matching.length < 2) {
      poolCompare.hidden = true;
      poolCompareBody.replaceChildren();
      return;
    }
    const rows = matching.map(function (pool) {
      const fee = feeComponentFor(pool);
      const reference = referenceFor(pool, bucketName);
      const allowance = reference.values[input.profileKey];
      return {
        pool: pool,
        fee: fee.bps,
        allowance: allowance,
        total: fee.bps + allowance,
        n: reference.n,
        scope: reference.scope,
      };
    });
    rows.sort(function (left, right) {
      return left.total - right.total || left.pool.id.localeCompare(right.pool.id);
    });
    poolCompareBody.replaceChildren();
    rows.forEach(function (row, index) {
      const tr = document.createElement("tr");
      if (index === 0) {
        tr.className = "pool-compare-best";
      }
      const name = document.createElement("td");
      name.textContent = row.pool.protocol + " " + formatFeePercent(row.pool.feePpm);
      const fee = document.createElement("td");
      fee.textContent = formatBps(row.fee);
      const allowance = document.createElement("td");
      allowance.textContent = formatBps(row.allowance);
      const total = document.createElement("td");
      total.textContent = formatBps(row.total);
      const samples = document.createElement("td");
      samples.textContent = numberFormatter.format(row.n);
      samples.title = row.scope;
      tr.append(name, fee, allowance, total, samples);
      poolCompareBody.appendChild(tr);
    });
    poolCompareNote.textContent =
      "At $" +
      numberFormatter.format(input.tradeSize) +
      " with the " +
      PROFILES[input.profileKey].label.toLowerCase() +
      " profile, measured over the published archive. A pool with fewer than " +
      MEASURED.minSamples +
      " swaps at this size falls back to the market curve; the swaps column says which curve carried the number.";
    poolCompare.hidden = false;
  }

  function formatFeePercent(feePpm) {
    return (feePpm / 10000).toFixed(3) + "%";
  }

  function formatFeePpm(feePpm) {
    return numberFormatter.format(feePpm) + " ppm";
  }

  function formatCompactUsd(value) {
    if (value >= 1000000) {
      return "$" + (value / 1000000).toFixed(2) + "m";
    }
    if (value >= 1000) {
      return "$" + (value / 1000).toFixed(2) + "k";
    }
    return "$" + value.toFixed(0);
  }

  function updatePoolOptions() {
    const tokenIn = tokenInInput.value;
    const tokenOut = tokenOutInput.value;
    const previousValue = poolSelect.value;
    const matchingPools = poolsForPair(tokenIn, tokenOut);

    poolSelect.replaceChildren();

    if (matchingPools.length === 0) {
      const option = document.createElement("option");
      option.value = "";
      option.textContent = "No matching built-in pool";
      option.disabled = true;
      option.selected = true;
      poolSelect.appendChild(option);
      return;
    }

    matchingPools.forEach(function (pool) {
      const option = document.createElement("option");
      option.value = pool.id;
      option.textContent =
        pool.protocol +
        " · " +
        pool.token0 +
        "/" +
        pool.token1 +
        " · " +
        formatFeePercent(pool.feePpm) +
        " fee · " +
        formatCompactUsd(pool.reserveUsd) +
        " reserve";
      poolSelect.appendChild(option);
    });

    if (matchingPools.some(function (pool) { return pool.id === previousValue; })) {
      poolSelect.value = previousValue;
    } else {
      poolSelect.selectedIndex = 0;
    }
  }

  function formatBps(value) {
    const absolute = Math.abs(value);
    if (absolute < 1e-9) {
      return "0.00";
    }
    /*
     * The measured numbers run from 0.0002 basis points, in the deepest
     * stablecoin pool, to tens of basis points. A fixed number of
     * decimals would print the first of those as zero, so the number of
     * decimals follows the size of the value.
     */
    let maximumFractionDigits = 3;
    if (absolute < 0.01) {
      maximumFractionDigits = 6;
    } else if (absolute < 0.1) {
      maximumFractionDigits = 4;
    }
    return new Intl.NumberFormat("en-US", {
      minimumFractionDigits: 2,
      maximumFractionDigits: maximumFractionDigits,
    }).format(value);
  }

  function formatSignedBps(value) {
    const absolute = formatBps(Math.abs(value));
    if (value > 0.0005) {
      return "+" + absolute;
    }
    if (value < -0.0005) {
      return "−" + absolute;
    }
    return absolute;
  }

  function formatPrice(value) {
    let maximumFractionDigits = 6;
    if (value >= 1000) {
      maximumFractionDigits = 4;
    } else if (value < 0.01) {
      maximumFractionDigits = 10;
    } else if (value < 1) {
      maximumFractionDigits = 8;
    }
    return new Intl.NumberFormat("en-US", {
      minimumFractionDigits: 2,
      maximumFractionDigits: maximumFractionDigits,
    }).format(value);
  }

  function formatTokenAmount(value) {
    return new Intl.NumberFormat("en-US", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 8,
    }).format(value);
  }

  function quotedPriceForPool(pool, tokenIn, tokenOut) {
    if (pool.token0 === tokenIn && pool.token1 === tokenOut) {
      return pool.quote1Per0;
    }
    if (pool.token1 === tokenIn && pool.token0 === tokenOut) {
      return 1 / pool.quote1Per0;
    }
    return null;
  }

  function setFieldError(field, message) {
    const error = document.getElementById(field.id + "-error");
    field.setAttribute("aria-invalid", "true");
    if (error) {
      error.textContent = message;
      error.hidden = false;
    }
  }

  function clearErrors() {
    const fields = [
      tokenInInput,
      tokenOutInput,
      tradeSizeInput,
      toleranceInput,
      poolSelect,
      profileSelect,
    ];
    fields.forEach(function (field) {
      field.removeAttribute("aria-invalid");
      const error = document.getElementById(field.id + "-error");
      if (error) {
        error.textContent = "";
        error.hidden = true;
      }
    });
    formError.textContent = "";
    formError.hidden = true;
  }

  function parseDecimal(rawValue) {
    const value = rawValue.trim();
    if (value === "") {
      return null;
    }
    if (!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(value)) {
      return NaN;
    }
    const number = Number(value);
    return Number.isFinite(number) ? number : NaN;
  }

  function validate() {
    const errors = [];
    const tokenIn = tokenInInput.value;
    const tokenOut = tokenOutInput.value;

    if (!tokenIn) {
      setFieldError(tokenInInput, "Select a token to swap in.");
      errors.push(tokenInInput);
    }
    if (!tokenOut) {
      setFieldError(tokenOutInput, "Select a token to receive.");
      errors.push(tokenOutInput);
    }
    if (tokenIn && tokenOut && tokenIn === tokenOut) {
      setFieldError(tokenInInput, "Token in and token out must be different.");
      setFieldError(tokenOutInput, "Token in and token out must be different.");
      errors.push(tokenInInput, tokenOutInput);
    }

    const matchingPools = poolsForPair(tokenIn, tokenOut);
    const selectedPool = POOLS.find(function (pool) {
      return pool.id === poolSelect.value;
    });
    if (
      !selectedPool ||
      !matchingPools.some(function (pool) { return pool.id === selectedPool.id; })
    ) {
      setFieldError(poolSelect, "Select a built-in pool for this token pair.");
      errors.push(poolSelect);
    }

    const tradeSize = parseDecimal(tradeSizeInput.value);
    if (tradeSize === null) {
      setFieldError(tradeSizeInput, "Trade size is required.");
      errors.push(tradeSizeInput);
    } else if (Number.isNaN(tradeSize)) {
      setFieldError(
        tradeSizeInput,
        "Enter trade size as a number, for example 10000 or 2500.50."
      );
      errors.push(tradeSizeInput);
    } else if (tradeSize < MIN_TRADE_USD) {
      setFieldError(
        tradeSizeInput,
        "Trade size must be at least $100, the published notional floor."
      );
      errors.push(tradeSizeInput);
    }

    const tolerancePercent = parseDecimal(toleranceInput.value);
    if (tolerancePercent === null) {
      setFieldError(toleranceInput, "Slippage tolerance is required.");
      errors.push(toleranceInput);
    } else if (Number.isNaN(tolerancePercent)) {
      setFieldError(
        toleranceInput,
        "Enter slippage tolerance as a number, for example 0.50."
      );
      errors.push(toleranceInput);
    } else if (tolerancePercent < 0) {
      setFieldError(
        toleranceInput,
        "Slippage tolerance cannot be negative; enter 0 for no tolerance."
      );
      errors.push(toleranceInput);
    }

    const profileKey = profileSelect.value;
    if (!Object.prototype.hasOwnProperty.call(PROFILES, profileKey)) {
      setFieldError(profileSelect, "Select a measured percentile.");
      errors.push(profileSelect);
    }

    if (errors.length > 0) {
      formError.textContent = "Correct the highlighted field(s) before running the estimate.";
      formError.hidden = false;
      errors[0].focus();
      return null;
    }

    return {
      tokenIn: tokenIn,
      tokenOut: tokenOut,
      tradeSize: tradeSize,
      tolerancePercent: tolerancePercent,
      pool: selectedPool,
      profileKey: profileKey,
    };
  }

  function clearOutput() {
    quotedPriceValue.textContent = "Not available";
    quotedPriceUnit.textContent = "Static snapshot quote";
    realizedPriceValue.textContent = "Not available";
    realizedPriceUnit.textContent = "Output token per input token";
    outputQuantities.textContent = "Estimated input and output quantities are unavailable for this input.";
    shortfallValue.textContent = "Not available";
    feeValue.textContent = "Not available";
    executionValue.textContent = "Not available";
    headroomValue.textContent = "Not available";
    estimatedCost.textContent = "Estimated cost in USD is unavailable for this input.";
    if (poolCompare) {
      poolCompare.hidden = true;
      poolCompareBody.replaceChildren();
    }
  }

  function calculate() {
    clearErrors();
    const input = validate();

    if (!input) {
      estimateState.dataset.level = "error";
      estimateVerdict.textContent = "Estimate unavailable.";
      estimateContext.textContent = "Correct the inline validation message to calculate the estimate.";
      clearOutput();
      return;
    }

    /*
     * Model:
     * 1. The quoted price is the selected pool's static snapshot mid. It is a
     *    reference from the published collection windows, not a live quote.
     * 2. The selected pool's fee tier contributes feePpm / 100 bps. That is
     *    the fee the pool publishes and the trader pays.
     * 3. The execution allowance beyond that fee is measured, not modelled:
     *    it is the chosen percentile of the excess shortfall of the swaps
     *    this pool executed at this notional size, over the published
     *    archive, with the method of the index. If the pool has too few
     *    measured swaps at that size, the market curve for the same size is
     *    used instead, and the page says which curve it used.
     * 4. Total gross shortfall is fee + measured allowance.
     *
     * There is no price impact term to add: the size effect is inside the
     * measurement, because the measurement buckets swaps by size.
     */
    const bucket = bucketForTrade(input.tradeSize);
    const reference = referenceFor(input.pool, bucket.name);
    const fee = feeComponentFor(input.pool);
    const feeBps = fee.bps;
    const allowanceBps = reference.values[input.profileKey];
    const grossShortfallBps = feeBps + allowanceBps;
    const toleranceBps = input.tolerancePercent * 100;
    const headroomBps = toleranceBps - grossShortfallBps;
    const quotedPrice = quotedPriceForPool(
      input.pool,
      input.tokenIn,
      input.tokenOut
    );

    if (!quotedPrice || grossShortfallBps >= 10000) {
      setFieldError(
        tradeSizeInput,
        "This trade is outside the documented estimate range."
      );
      formError.textContent = "Correct the highlighted field(s) before running the estimate.";
      formError.hidden = false;
      tradeSizeInput.focus();
      estimateState.dataset.level = "error";
      estimateVerdict.textContent = "Estimate unavailable.";
      estimateContext.textContent = "The selected trade is too large for the documented model range.";
      clearOutput();
      return;
    }

    const realizedPrice = quotedPrice * (1 - grossShortfallBps / 10000);
    const inputPriceUsd = TOKEN_PRICES_USD[input.tokenIn];
    const estimatedInputAmount = input.tradeSize / inputPriceUsd;
    const quotedOutputAmount = estimatedInputAmount * quotedPrice;
    const realizedOutputAmount =
      quotedOutputAmount * (1 - grossShortfallBps / 10000);
    const estimatedCostUsd = input.tradeSize * (grossShortfallBps / 10000);

    quotedPriceValue.textContent = formatPrice(quotedPrice);
    quotedPriceUnit.textContent =
      input.tokenOut +
      " per " +
      input.tokenIn +
      " · pool mid at block " +
      numberFormatter.format(input.pool.quoteBlock);
    realizedPriceValue.textContent = formatPrice(realizedPrice);
    realizedPriceUnit.textContent =
      input.tokenOut + " per " + input.tokenIn + " · estimate";

    outputQuantities.textContent =
      "Estimated " +
      formatTokenAmount(estimatedInputAmount) +
      " " +
      input.tokenIn +
      " → " +
      formatTokenAmount(quotedOutputAmount) +
      " " +
      input.tokenOut +
      " quoted → " +
      formatTokenAmount(realizedOutputAmount) +
      " " +
      input.tokenOut +
      " realized estimate";

    shortfallValue.textContent = formatBps(grossShortfallBps);
    feeValue.textContent = formatBps(feeBps);
    executionValue.textContent = formatBps(allowanceBps);
    headroomValue.textContent = formatSignedBps(headroomBps);
    updateProfileHint(reference);
    if (executionScope) {
      executionScope.textContent =
        reference.scope + ", " + numberFormatter.format(reference.n) + " swaps";
    }
    if (feeScope) {
      feeScope.textContent = fee.scope;
    }

    estimatedCost.textContent =
      "Estimated execution cost: $" +
      usdCostFormatter.format(estimatedCostUsd) +
      " on $" +
      numberFormatter.format(input.tradeSize) +
      " (" +
      (grossShortfallBps / 100).toFixed(4) +
      "%).";

    if (headroomBps >= 0) {
      estimateState.dataset.level = "ok";
      estimateVerdict.textContent =
        "Within selected tolerance by " + formatBps(headroomBps) + " bps.";
    } else {
      estimateState.dataset.level = "risk";
      estimateVerdict.textContent =
        "Expected shortfall exceeds tolerance by " +
        formatBps(Math.abs(headroomBps)) +
        " bps.";
    }

    estimateContext.textContent =
      input.tokenIn +
      " → " +
      input.tokenOut +
      " · " +
      input.pool.protocol +
      " " +
      formatFeePercent(input.pool.feePpm) +
      " fee · $" +
      numberFormatter.format(input.tradeSize) +
      " (" +
      bucket.label +
      ") · " +
      PROFILES[input.profileKey].label +
      " allowance (" +
      reference.scope +
      ") · static snapshot, not a live quote";

    renderPoolComparison(input, bucket.name);
  }

  function reset() {
    tokenInInput.value = "USDC";
    tokenOutInput.value = "WETH";
    tradeSizeInput.value = "10000";
    toleranceInput.value = "0.50";
    profileSelect.value = "median";
    updateTokenOutOptions("WETH");
    updatePoolOptions();
    calculate();
    tradeSizeInput.focus();
  }

  populateTokenSelect(tokenInInput, "USDC");
  populateTokenSelect(tokenOutInput, "WETH");
  populateProfileSelect();
  updateTokenOutOptions("WETH");
  updatePoolOptions();
  estimateButton.disabled = false;

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    calculate();
  });

  tokenInInput.addEventListener("change", function () {
    updateTokenOutOptions(tokenOutInput.value);
    updatePoolOptions();
    calculate();
  });

  tokenOutInput.addEventListener("change", function () {
    updatePoolOptions();
    calculate();
  });

  poolSelect.addEventListener("change", calculate);
  profileSelect.addEventListener("change", calculate);
  tradeSizeInput.addEventListener("input", calculate);
  toleranceInput.addEventListener("input", calculate);
  resetButton.addEventListener("click", reset);

  calculate();
})();
