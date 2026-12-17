"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const {
  click,
  createStubs,
  installDom,
  loadComponent,
  mount,
  setRangeValue,
} = require("./component-harness.cjs");

installDom();

const { StressView } = loadComponent(
  "components/views/StressView.tsx",
  createStubs()
);

function analysis(weights) {
  return {
    score: 42,
    level: "Medium",
    normalized_weights: weights,
    stress: {},
    concentration: {
      top_asset: Object.keys(weights)[0],
      top_weight: Math.max(...Object.values(weights)),
      top3_weight: 1,
      hhi: 0.3,
      effective_assets: 2,
    },
    volatility: 0.2,
    max_drawdown: -0.1,
    sector_exposure: {},
    correlated_pairs: [],
    dates: [],
    price_series: {},
    drawdown_series: [],
    reasons: [],
    hits: [],
    worst_historical_periods: { worst_day: 0, worst_month: 0 },
    disclaimer: "test data",
  };
}

function rangeValue(host, ticker) {
  return Number(host.querySelector(`#stress-${ticker}`).value);
}

async function recalculate(view) {
  await click(view.host, "Recalculation");
}

test("fractional weights are shown and submitted unchanged", async () => {
  let submitted;
  const view = await mount(StressView, {
    data: analysis({ NVDA: 0.004, MSFT: 0.996 }),
    onSimulate: (weights) => {
      submitted = weights;
    },
  });

  try {
    assert.equal(rangeValue(view.host, "NVDA"), 0.4);
    assert.equal(rangeValue(view.host, "MSFT"), 99.6);
    assert.match(view.host.textContent, /0\.4%/);
    assert.match(view.host.textContent, /99\.6%/);

    await recalculate(view);

    assert.ok(Math.abs(submitted.NVDA - 0.004) < 1e-9);
    assert.ok(Math.abs(submitted.MSFT - 0.996) < 1e-9);
  } finally {
    await view.cleanup();
  }
});

test("two-decimal labels match the underlying weights", async () => {
  const view = await mount(StressView, {
    data: analysis({ NVDA: 0.3333, MSFT: 0.3333, AAPL: 0.3334 }),
  });

  try {
    assert.equal(rangeValue(view.host, "NVDA"), 33.33);
    assert.equal(rangeValue(view.host, "MSFT"), 33.33);
    assert.equal(rangeValue(view.host, "AAPL"), 33.34);
    assert.match(view.host.textContent, /33\.33%/);
    assert.match(view.host.textContent, /33\.34%/);
  } finally {
    await view.cleanup();
  }
});

test("mixed integer and fractional weights are preserved", async () => {
  let submitted;
  const view = await mount(StressView, {
    data: analysis({ NVDA: 0.404, MSFT: 0.296, AAPL: 0.3 }),
    onSimulate: (weights) => {
      submitted = weights;
    },
  });

  try {
    assert.equal(rangeValue(view.host, "NVDA"), 40.4);
    assert.equal(rangeValue(view.host, "MSFT"), 29.6);
    assert.equal(rangeValue(view.host, "AAPL"), 30);

    await recalculate(view);

    assert.ok(Math.abs(submitted.NVDA - 0.404) < 1e-9);
    assert.ok(Math.abs(submitted.MSFT - 0.296) < 1e-9);
    assert.ok(Math.abs(submitted.AAPL - 0.3) < 1e-9);
  } finally {
    await view.cleanup();
  }
});

test("integer percentages still render and submit as before", async () => {
  let submitted;
  const view = await mount(StressView, {
    data: analysis({ NVDA: 0.4, MSFT: 0.3, AAPL: 0.3 }),
    onSimulate: (weights) => {
      submitted = weights;
    },
  });

  try {
    assert.equal(rangeValue(view.host, "NVDA"), 40);
    assert.equal(rangeValue(view.host, "MSFT"), 30);
    assert.equal(rangeValue(view.host, "AAPL"), 30);

    await recalculate(view);

    assert.deepEqual(submitted, { NVDA: 0.4, MSFT: 0.3, AAPL: 0.3 });
  } finally {
    await view.cleanup();
  }
});

test("fractional slider edits are reflected in labels and submissions", async () => {
  let submitted;
  const view = await mount(StressView, {
    data: analysis({ NVDA: 0.4, MSFT: 0.6 }),
    onSimulate: (weights) => {
      submitted = weights;
    },
  });

  try {
    await setRangeValue(view.host.querySelector("#stress-NVDA"), 40.25);
    await setRangeValue(view.host.querySelector("#stress-MSFT"), 59.75);

    assert.equal(rangeValue(view.host, "NVDA"), 40.25);
    assert.equal(rangeValue(view.host, "MSFT"), 59.75);
    assert.match(view.host.textContent, /40\.25%/);
    assert.match(view.host.textContent, /59\.75%/);

    await recalculate(view);

    assert.ok(Math.abs(submitted.NVDA - 0.4025) < 1e-9);
    assert.ok(Math.abs(submitted.MSFT - 0.5975) < 1e-9);
  } finally {
    await view.cleanup();
  }
});
