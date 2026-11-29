import test from "node:test";
import assert from "node:assert/strict";

import {
  assetVolatilityRows,
  formatAssetVolatility,
} from "../src/lib/assetVolatility.ts";

// The upstream expression from the issue, kept here so the test can show what changed.
function oldAssetVol(portfolioVol, ticker) {
  return portfolioVol * (0.8 + (ticker.charCodeAt(0) % 5) * 0.1);
}

test("the old formula ranked by ticker characters, not by risk", () => {
  // Same portfolio volatility, two tickers: 16% vs 22% purely from 'A' % 5 vs 'N' % 5.
  assert.equal(oldAssetVol(0.2, "AAPL").toFixed(2), "0.16");
  assert.equal(oldAssetVol(0.2, "NVDA").toFixed(2), "0.22");
});

test("a single-asset book reports that asset at the portfolio volatility", () => {
  const rows = assetVolatilityRows({ AAPL: 1 }, 0.2);
  assert.equal(rows.length, 1);
  assert.equal(rows[0].ticker, "AAPL");
  assert.equal(rows[0].volatility, 0.2);
  assert.equal(formatAssetVolatility(rows[0].volatility), "σ = 20.0%");
});

test("a single-asset book is not biased by the ticker name", () => {
  for (const ticker of ["AAPL", "NVDA", "MSFT", "ZZZZ", "0xABC"]) {
    const rows = assetVolatilityRows({ [ticker]: 1 }, 0.2);
    assert.equal(rows[0].volatility, 0.2, ticker);
  }
});

test("a mixed book reports no per-asset number instead of inventing one", () => {
  const rows = assetVolatilityRows({ AAPL: 0.5, NVDA: 0.5 }, 0.3);
  assert.equal(rows.length, 2);
  for (const row of rows) {
    assert.equal(row.volatility, null);
    assert.equal(formatAssetVolatility(row.volatility), "σ unavailable");
  }
});

test("mixed rows keep a stable order: weight first, then ticker", () => {
  const rows = assetVolatilityRows({ NVDA: 0.2, AAPL: 0.5, MSFT: 0.3 }, 0.3);
  assert.deepEqual(rows.map((r) => r.ticker), ["AAPL", "MSFT", "NVDA"]);
  const tied = assetVolatilityRows({ NVDA: 0.5, AAPL: 0.5 }, 0.3);
  assert.deepEqual(tied.map((r) => r.ticker), ["AAPL", "NVDA"]);
});

test("zero and negative weights are not ranked", () => {
  const rows = assetVolatilityRows({ AAPL: 1, MSFT: 0, XOM: -0.2 }, 0.2);
  assert.deepEqual(rows.map((r) => r.ticker), ["AAPL"]);
});

test("an unknown portfolio volatility cannot be laundered into a per-asset figure", () => {
  const rows = assetVolatilityRows({ AAPL: 1 }, null);
  assert.equal(rows[0].volatility, null);
  assert.equal(formatAssetVolatility(rows[0].volatility), "σ unavailable");
  const nan = assetVolatilityRows({ AAPL: 1 }, Number.NaN);
  assert.equal(nan[0].volatility, null);
});

test("empty or missing weights produce no rows", () => {
  assert.deepEqual(assetVolatilityRows({}, 0.2), []);
  assert.deepEqual(assetVolatilityRows(null, 0.2), []);
  assert.deepEqual(assetVolatilityRows(undefined, undefined), []);
});

test("formatting keeps one decimal and never shows a raw fraction", () => {
  assert.equal(formatAssetVolatility(0.511), "σ = 51.1%");
  assert.equal(formatAssetVolatility(0), "σ = 0.0%");
  assert.equal(formatAssetVolatility(Number.POSITIVE_INFINITY), "σ unavailable");
});
