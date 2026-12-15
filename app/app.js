"use strict";

/*
 * Check Estimate v1
 *
 * A deliberately small, transparent browser model. It does not fetch data,
 * sign a transaction, or connect to a wallet.
 *
 * Published values below are copied from:
 *   data/derived/summary.json  (generated 2026-12-15T17:31:46.219743+00:00)
 *   data/pools.json            (pool fees, addresses, and USD reserves)
 *   data/prices.json           (static token reference prices, fetched
 *                               2026-12-13T22:58:46.179039Z)
 *   the collection windows pinned in data/derived/summary.json
 *                               (last observed pool mid used for each
 *                               static quote)
 */

(function () {
  const MIN_TRADE_USD = 100;
  const SNAPSHOT_DATE = "2026-12-15T095811Z";
  const PRICE_DATE = "2026-12-13";

  const PUBLISHED_EXCESS_BPS = Object.freeze({
    median: 0.4634,
    p90: 1.7922,
    p99: 7.0071,
  });

  const PROFILES = Object.freeze({
    median: {
      label: "Median",
      bps: PUBLISHED_EXCESS_BPS.median,
      description: "the typical published swap",
    },
    p90: {
      label: "p90",
      bps: PUBLISHED_EXCESS_BPS.p90,
      description: "nine swaps in ten at or below this excess",
    },
    p99: {
      label: "p99",
      bps: PUBLISHED_EXCESS_BPS.p99,
      description: "one swap in 100 at or below this excess",
    },
  });

  // USD reference prices from data/prices.json. They are deliberately static:
  // this view must make no network request at runtime. They convert the USD
  // notional into token quantities; the quoted price itself comes from the
  // selected pool's snapshot mid.
  const TOKEN_PRICES_USD = Object.freeze({
    USDC: 0.9994360164,
    WETH: 1473.46,
    WBTC: 47788.3164309064,
    USDT: 0.9987617483,
    ARB: 0.09895111321,
  });

  const TOKEN_ORDER = Object.freeze(["USDC", "WETH", "WBTC", "USDT", "ARB"]);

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
  ]);

  const form = document.getElementById("check-form");
  const tokenInInput = document.getElementById("token-in");
  const tokenOutInput = document.getElementById("token-out");
  const tradeSizeInput = document.getElementById("trade-size");
  const toleranceInput = document.getElementById("slippage-tolerance");
  const poolSelect = document.getElementById("pool-select");
  const profileSelect = document.getElementById("profile-select");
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
  const impactValue = document.getElementById("impact-value");
  const profileValue = document.getElementById("profile-value");
  const headroomValue = document.getElementById("headroom-value");
  const estimatedCost = document.getElementById("estimated-cost");

  const numberFormatter = new Intl.NumberFormat("en-US");
  const bpsFormatter = new Intl.NumberFormat("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 3,
  });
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
      option.textContent = profile.label + " — " + formatBps(profile.bps) + " bps";
      profileSelect.appendChild(option);
    });
    profileSelect.value = "median";
  }

  function formatFeePercent(feePpm) {
    return (feePpm / 10000).toFixed(3) + "%";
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
    if (Math.abs(value) < 0.0005) {
      value = 0;
    }
    return bpsFormatter.format(value);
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

    const profile = PROFILES[profileSelect.value];
    if (!profile) {
      setFieldError(profileSelect, "Select a published reference profile.");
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
      profile: profile,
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
    impactValue.textContent = "Not available";
    profileValue.textContent = "Not available";
    headroomValue.textContent = "Not available";
    estimatedCost.textContent = "Estimated cost in USD is unavailable for this input.";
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
     * 2. The selected pool's fee tier contributes feePpm / 100 bps.
     * 3. Price impact uses a constant-product planning approximation. Half of
     *    the published total USD reserve is assigned to each side, giving an
     *    input-side reserve R. The price move is then 10,000 * trade / (R +
     *    trade) bps, which rises with trade size and approaches 10,000 bps.
     * 4. The chosen published excess percentile is added as a residual market
     *    execution allowance. Total gross shortfall is fee + impact + profile.
     *
     * The published excess profile already embeds impact observed in the
     * snapshot. Adding the explicit size term is an intentionally simple and
     * somewhat conservative planning model, not a calibrated causal
     * decomposition.
     */
    const feeBps = input.pool.feePpm / 100;
    const inputSideReserveUsd = input.pool.reserveUsd / 2;
    const impactBps =
      10000 * (input.tradeSize / (inputSideReserveUsd + input.tradeSize));
    const profileBps = input.profile.bps;
    const grossShortfallBps = feeBps + impactBps + profileBps;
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
    impactValue.textContent = formatBps(impactBps);
    profileValue.textContent = formatBps(profileBps);
    headroomValue.textContent = formatSignedBps(headroomBps);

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
      " · " +
      input.profile.label +
      " profile · static snapshot, not a live quote";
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
