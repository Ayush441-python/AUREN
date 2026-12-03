import test from "node:test";
import assert from "node:assert/strict";

import {
  DEFAULT_PORTFOLIO_VALUE,
  MIN_PORTFOLIO_VALUE,
  normalizePortfolioInput,
  parsePortfolioInput,
  toRequestPortfolioValue,
} from "./portfolioSizing.ts";

// Run with: node --experimental-strip-types --test src/lib/portfolioSizing.test.ts

test("typing 500 keeps intermediate edits and requests 500 once", () => {
  // The keystroke sequence from issue #553: "5", "50", "500".
  for (const raw of ["5", "50", "500"]) {
    assert.equal(parsePortfolioInput(raw), Number(raw));
  }
  assert.equal(toRequestPortfolioValue("5"), MIN_PORTFOLIO_VALUE);
  assert.equal(toRequestPortfolioValue("50"), MIN_PORTFOLIO_VALUE);
  assert.equal(toRequestPortfolioValue("500"), 500);
});

test("empty field does not issue a request", () => {
  assert.equal(parsePortfolioInput(""), null);
  assert.equal(parsePortfolioInput("   "), null);
  assert.equal(toRequestPortfolioValue(""), null);
});

test("separators and currency glyphs are tolerated", () => {
  assert.equal(parsePortfolioInput("1,250"), 1250);
  assert.equal(parsePortfolioInput("$2 000"), 2000);
  assert.equal(toRequestPortfolioValue("1,250"), 1250);
});

test("non-numeric input is treated as no request", () => {
  assert.equal(parsePortfolioInput("abc"), null);
  assert.equal(toRequestPortfolioValue("abc"), null);
});

test("blur normalizes: empty to default, below minimum snaps to 100", () => {
  assert.equal(normalizePortfolioInput(""), String(DEFAULT_PORTFOLIO_VALUE));
  assert.equal(normalizePortfolioInput("5"), String(MIN_PORTFOLIO_VALUE));
  assert.equal(normalizePortfolioInput("500"), "500");
  assert.equal(normalizePortfolioInput("1,250"), "1250");
});
