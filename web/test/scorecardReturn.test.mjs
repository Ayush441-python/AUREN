import assert from "node:assert/strict";
import test from "node:test";

import {
  SAMPLE_SERIES,
  chartSeries,
  cumulativeReturnPct,
  formatReturnPct,
} from "../src/lib/scorecardReturn.ts";

// The issue's fixtures: 29 flat sessions then a terminal value.
const WIPED = [...Array(29).fill(100), 0];
const HALVED = [...Array(29).fill(100), 50];

test("a series that ends at zero reports a full -100.0% loss", () => {
  assert.equal(cumulativeReturnPct(WIPED), -100);
  assert.equal(formatReturnPct(WIPED), "-100.0");
});

test("the issue's -50.0% control keeps its real return", () => {
  assert.equal(formatReturnPct(HALVED), "-50.0");
});

test("a two-point series uses its real endpoints instead of the sample", () => {
  assert.equal(formatReturnPct([100, 90]), "-10.0");
});

test("an empty history is unavailable, not the sample's +28.0%", () => {
  assert.equal(cumulativeReturnPct([]), null);
  assert.equal(formatReturnPct([]), null);
  assert.equal(formatReturnPct(null), null);
  assert.equal(formatReturnPct(undefined), null);
});

test("a single observation cannot produce a cumulative return", () => {
  assert.equal(cumulativeReturnPct([100]), null);
  assert.equal(formatReturnPct([100]), null);
});

test("a non-positive or non-finite initial index is unavailable", () => {
  assert.equal(cumulativeReturnPct([0, 120]), null);
  assert.equal(cumulativeReturnPct([-100, 120]), null);
  assert.equal(cumulativeReturnPct([Number.NaN, 120]), null);
  assert.equal(cumulativeReturnPct([100, Number.POSITIVE_INFINITY]), null);
});

test("non-finite interior points do not poison real endpoints", () => {
  assert.equal(formatReturnPct([100, Number.NaN, 90]), "-10.0");
});

test("the drawing fallback is only used when nothing real can be plotted", () => {
  assert.deepEqual(chartSeries([]), [...SAMPLE_SERIES]);
  assert.deepEqual(chartSeries(undefined), [...SAMPLE_SERIES]);
  assert.deepEqual(chartSeries([100]), [...SAMPLE_SERIES]);
  assert.deepEqual(chartSeries([100, 90]), [100, 90]);
  assert.deepEqual(chartSeries(WIPED), WIPED);
});

test("the sample curve always has the same +28.0% shape it used to leak", () => {
  assert.equal(formatReturnPct(SAMPLE_SERIES), "28.0");
  assert.equal(formatReturnPct(chartSeries([])), "28.0");
});
