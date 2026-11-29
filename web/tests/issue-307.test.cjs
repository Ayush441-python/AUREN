"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const {
  installDom,
  loadComponent,
  createStubs,
  mount,
} = require("./component-harness.cjs");

installDom();
const { Heatmap } = loadComponent(
  "components/dashboard/charts/Heatmap.tsx",
  createStubs()
);

function matrix(columns, data) {
  return { columns, data };
}

function detailText(host) {
  return host.querySelector('[aria-live="polite"]').textContent;
}

test("selected pair follows updated matrix values and classification", async () => {
  const view = await mount(Heatmap, {
    matrix: matrix(["AAPL", "NVDA"], [[1, 0.72], [0.72, 1]]),
  });

  try {
    assert.match(detailText(view.host), /r = 0\.72/);
    assert.match(detailText(view.host), /High co-movement/);

    await view.update({
      matrix: matrix(["AAPL", "NVDA"], [[1, -0.4], [-0.4, 1]]),
    });

    assert.match(detailText(view.host), /AAPL × NVDA/);
    assert.match(detailText(view.host), /r = -0\.40/);
    assert.match(detailText(view.host), /Below high co-movement threshold/);
  } finally {
    await view.cleanup();
  }
});

test("selected pair falls back when a ticker disappears", async () => {
  const view = await mount(Heatmap, {
    matrix: matrix(["AAPL", "NVDA"], [[1, 0.72], [0.72, 1]]),
  });

  try {
    await view.update({
      matrix: matrix(["MSFT", "TSLA"], [[1, -0.15], [-0.15, 1]]),
    });

    assert.match(detailText(view.host), /MSFT × TSLA/);
    assert.match(detailText(view.host), /r = -0\.15/);
    assert.doesNotMatch(detailText(view.host), /AAPL × NVDA/);
  } finally {
    await view.cleanup();
  }
});

test("single-asset matrix reads its diagonal cell", async () => {
  const view = await mount(Heatmap, {
    matrix: matrix(["AAPL", "NVDA"], [[1, 0.72], [0.72, 1]]),
  });

  try {
    await view.update({
      matrix: matrix(["NVDA"], [[0.42]]),
    });

    assert.match(detailText(view.host), /NVDA × NVDA/);
    assert.match(detailText(view.host), /r = 0\.42/);
    assert.match(detailText(view.host), /Below high co-movement threshold/);
  } finally {
    await view.cleanup();
  }
});
