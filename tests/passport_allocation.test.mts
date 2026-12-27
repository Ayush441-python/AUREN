import assert from "node:assert/strict";
import test from "node:test";
import {
  buildPassportAllocations,
  formatAllocationShare,
} from "../web/src/lib/format.ts";
import { BASE_STOCKS_DEMO_PRESET, PRESETS } from "../web/src/lib/presets.ts";

function holdingsToWeights(holdings: [string, number][]): Record<string, number> {
  const total = holdings.reduce((sum, [, value]) => sum + value, 0);
  return Object.fromEntries(holdings.map(([ticker, value]) => [ticker, value / total]));
}

test("Base Tokenized Stocks & RWA Demo retains all 6 holdings including USDC 10% and fills 1,080px", () => {
  const baseWeights = holdingsToWeights(BASE_STOCKS_DEMO_PRESET.holdings);
  const displayWeights = buildPassportAllocations(baseWeights, 6);
  assert.equal(displayWeights.length, 6);
  assert.deepEqual(
    displayWeights.map(([ticker]) => ticker),
    ["NVDA", "AAPL", "COIN", "ETH-USD", "BTC-USD", "USDC"]
  );

  for (const preset of Object.values(PRESETS)) {
    const allocated = buildPassportAllocations(holdingsToWeights(preset.holdings), 6);
    const total = allocated.reduce((sum, [, weight]) => sum + weight, 0);
    assert.ok(Math.abs(total - 1) < 1e-12, `preset ${preset.name} must sum to 100%`);
    assert.equal(allocated.length, preset.holdings.length);
  }

  const weightSum = displayWeights.reduce((sum, [, weight]) => sum + weight, 0);
  assert.ok(Math.abs(weightSum - 1) < 1e-12);

  const allocationLine = `💎 Allocation: ${displayWeights
    .map(([t, w]) => `${t} ${formatAllocationShare(w)}`)
    .join(" · ")}`;
  assert.ok(allocationLine.includes("USDC 10%"), allocationLine);
  assert.equal(
    allocationLine,
    "💎 Allocation: NVDA 30% · AAPL 20% · COIN 15% · ETH-USD 15% · BTC-USD 10% · USDC 10%"
  );

  const barW = 1080;
  let barX = 60;
  let totalPaintedWidth = 0;
  for (const [, weight] of displayWeights) {
    const segW = weight * barW;
    const painted = Math.max(0, Math.min(segW, 1140 - barX));
    totalPaintedWidth += painted;
    barX += segW;
  }
  assert.ok(Math.abs(totalPaintedWidth - 1080) < 1e-9);
  assert.ok(Math.abs(barX - 1140) < 1e-9);
});

test("portfolios larger than 6 holdings aggregate tail into Other holdings preserving 100% weight", () => {
  const weights = {
    NVDA: 0.24,
    AAPL: 0.20,
    MSFT: 0.16,
    "ETH-USD": 0.14,
    "BTC-USD": 0.10,
    COIN: 0.07,
    GLD: 0.05,
    USDC: 0.04,
  };

  const displayWeights = buildPassportAllocations(weights, 6);
  assert.equal(displayWeights.length, 6);
  assert.deepEqual(
    displayWeights.slice(0, 5).map(([ticker]) => ticker),
    ["NVDA", "AAPL", "MSFT", "ETH-USD", "BTC-USD"]
  );
  assert.equal(displayWeights[5][0], "Other holdings");
  assert.ok(Math.abs(displayWeights[5][1] - 0.16) < 1e-12);

  const sum = displayWeights.reduce((acc, [, w]) => acc + w, 0);
  assert.ok(Math.abs(sum - 1) < 1e-12);
});

test("adversarial boundary conditions: unnormalized inputs, zero/negative/NaN filtering, sub-1% share", () => {
  const unnormalized = buildPassportAllocations(
    {
      NVDA: 30,
      AAPL: 20,
      COIN: 15,
      "ETH-USD": 15,
      "BTC-USD": 10,
      USDC: 10,
      ZERO: 0,
      NEG: -5,
      BAD: Number.NaN,
      INF: Number.POSITIVE_INFINITY,
    },
    6
  );
  assert.equal(unnormalized.length, 6);
  assert.equal(unnormalized[5][0], "USDC");
  assert.ok(Math.abs(unnormalized[5][1] - 0.10) < 1e-12);

  assert.deepEqual(buildPassportAllocations({}, 6), []);
  assert.deepEqual(buildPassportAllocations(null, 6), []);
  assert.deepEqual(buildPassportAllocations({ NVDA: 0, AAPL: -1 }, 6), []);

  assert.equal(formatAllocationShare(0.004), "<1%");
  assert.equal(formatAllocationShare(0.005), "1%");
  assert.equal(formatAllocationShare(0.1), "10%");
  assert.equal(formatAllocationShare(0), "0%");
});
