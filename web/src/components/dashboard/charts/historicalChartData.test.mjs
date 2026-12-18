import assert from "node:assert/strict";
import { test } from "node:test";
import { buildHistoricalChartData } from "./historicalChartData.ts";

function history(length) {
  return {
    dates: Array.from({ length }, (_, index) => `2025-01-${index + 1}`),
    priceSeries: {
      Portfolio: Array(length).fill(100),
      AAA: Array(length).fill(100),
    },
    drawdownSeries: Array(length).fill(0),
  };
}

test("reports source observations independently from sampled chart points", () => {
  for (const [length, plotted] of [
    [199, 199],
    [200, 100],
    [201, 101],
  ]) {
    const source = history(length);
    const result = buildHistoricalChartData(
      source.dates,
      source.priceSeries,
      source.drawdownSeries,
    );

    assert.equal(result.sourceCount, length);
    assert.equal(result.points.length, plotted);
  }
});
