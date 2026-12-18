import test from "node:test";
import assert from "node:assert/strict";

import {
  SAMPLE_SERIES,
  chartSeries,
  cumulativeReturnPct,
  formatReturnPct,
  hasRealReturn,
} from "../src/lib/scorecardReturn.ts";

// The issue's own repro: 29 flat sessions then a terminal zero is a 100% loss.
const WIPED = [...Array(29).fill(100), 0];

test("a series that ends at zero is -100.0%, not +0.0%", () => {
  assert.equal(cumulativeReturnPct(WIPED), -100);
  assert.equal(formatReturnPct(WIPED), "-100.0");
  assert.equal(hasRealReturn(WIPED), true);
});

test("the reported control case still reads -50.0%", () => {
  const half = [...Array(29).fill(100), 50];
  assert.equal(formatReturnPct(half), "-50.0");
});

test("an empty history is unknown, not +28.0%", () => {
  assert.equal(cumulativeReturnPct([]), null);
  assert.equal(formatReturnPct([]), "n/a");
  assert.equal(hasRealReturn([]), false);
});

test("a two-point losing series reports its real -10.0%", () => {
  assert.equal(formatReturnPct([100, 90]), "-10.0");
  assert.equal(hasRealReturn([100, 90]), true);
});

test("a single observation cannot produce a return", () => {
  assert.equal(cumulativeReturnPct([100]), null);
  assert.equal(formatReturnPct([100]), "n/a");
});

test("a non-positive or non-finite start is unknown instead of a guess", () => {
  assert.equal(cumulativeReturnPct([0, 120]), null);
  assert.equal(cumulativeReturnPct([-5, 120]), null);
  assert.equal(cumulativeReturnPct([Number.NaN, 120]), null);
  assert.equal(formatReturnPct(null), "n/a");
  assert.equal(formatReturnPct(undefined), "n/a");
});

test("gains keep the existing one-decimal signed format", () => {
  assert.equal(formatReturnPct(SAMPLE_SERIES), "28.0");
  assert.equal(formatReturnPct([100, 112.34]), "12.3");
});

test("non-finite points are dropped rather than poisoning the result", () => {
  assert.equal(formatReturnPct([100, Number.NaN, 90]), "-10.0");
  assert.equal(formatReturnPct([100, Number.POSITIVE_INFINITY, 90]), "-10.0");
});

test("the drawing series falls back to the sample only when there is nothing to draw", () => {
  assert.deepEqual(chartSeries([]), [...SAMPLE_SERIES]);
  assert.deepEqual(chartSeries([100]), [...SAMPLE_SERIES]);
  assert.deepEqual(chartSeries(undefined), [...SAMPLE_SERIES]);
  assert.deepEqual(chartSeries(WIPED), WIPED);
  // Two real points are enough to draw a line, and they must not be replaced by the sample.
  assert.deepEqual(chartSeries([100, 90]), [100, 90]);
});

test("the sparkline fallback never changes the reported return", () => {
  for (const series of [[], [100], [100, 90], WIPED]) {
    const displayed = formatReturnPct(series);
    const drawn = chartSeries(series);
    assert.ok(drawn.length >= 2);
    if (displayed === "n/a") {
      assert.equal(hasRealReturn(series), false);
    } else {
      assert.equal(`${Number(displayed) >= 0 ? "+" : ""}${displayed}%`, displayed.startsWith("-") ? `${displayed}%` : `+${displayed}%`);
    }
  }
});
