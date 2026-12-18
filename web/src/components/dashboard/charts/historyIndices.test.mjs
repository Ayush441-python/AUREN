import assert from "node:assert/strict";
import test from "node:test";
import { historyIndices } from "./historyIndices.ts";

test("retains the peak, trough, recovery and final close in both charts", () => {
  const prices = Array(200).fill(100);
  prices[149] = 105;
  prices[151] = 60;
  prices[152] = 105;
  prices[199] = 110;
  const drawdowns = Array(200).fill(0);
  drawdowns[150] = 100 / 105 - 1;
  drawdowns[151] = 60 / 105 - 1;
  const indices = historyIndices(200, drawdowns);
  assert.deepEqual(indices.filter(i => i >= 149 && i <= 152), [149, 150, 151, 152]);
  assert.equal(prices[indices.at(-1)], 110);
  assert.equal(Math.min(...indices.map(i => drawdowns[i])), drawdowns[151]);
});

test("keeps a single-session loss at an odd index and its neighboring closes", () => {
  const drawdowns = Array(500).fill(0);
  drawdowns[151] = -0.4;
  const indices = historyIndices(500, drawdowns);
  assert.ok([0, 150, 151, 152, 499].every(i => indices.includes(i)));
  assert.deepEqual(indices, [...new Set(indices)].sort((a, b) => a - b));
});

test("empty, short and missing series need no special chart handling", () => {
  assert.deepEqual(historyIndices(0, []), []);
  assert.deepEqual(historyIndices(3, [0, -0.1, 0]), [0, 1, 2]);
  assert.equal(historyIndices(200, undefined).at(-1), 199);
});

test("a jagged series cannot add an unbounded number of extrema", () => {
  const drawdowns = Array.from({ length: 10000 }, (_, i) => i % 2 ? -0.1 : 0);
  assert.ok(historyIndices(drawdowns.length, drawdowns).length <= 105);
});
