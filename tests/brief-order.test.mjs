import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import test from "node:test";
import vm from "node:vm";

const html = readFileSync(new URL("../frontend/index.html", import.meta.url), "utf8");
const source = html.match(/<script>([\s\S]*?)<\/script>/)[1];

function metrics(asset, score) {
  return {
    level: "Low",
    score,
    concentration: {top_asset: asset, top_weight: 1, effective_assets: 1},
    dates: ["2026-11-17"],
    volatility: 0.1,
    max_drawdown: -0.1,
    reasons: [],
    price_series: {Portfolio: []},
    normalized_weights: {[asset]: 1},
    stress: {},
    sector_exposure: {},
    correlation_matrix: {columns: [asset], data: [[1]]},
  };
}

function dashboard() {
  const elements = new Map();
  const reports = [];
  const analyses = [];
  const document = {getElementById(id) {
    if (!elements.has(id)) elements.set(id, {innerHTML: "", style: {}});
    return elements.get(id);
  }};
  const app = vm.createContext({document, fetch(path, options) {
    return new Promise((resolve, reject) => {
      if (path === "/report") reports.push({resolve, reject, metrics: JSON.parse(options.body).metrics});
      if (path === "/risk") analyses.push({resolve, reject});
    });
  }});
  vm.runInContext(source, app);
  const setPortfolio = (asset, score) => {
    app.metrics = metrics(asset, score);
    vm.runInContext("state.riskData = metrics; renderDeterministicBrief()", app);
  };
  return {app, reports, analyses, setPortfolio, box: document.getElementById("aiReportContainer")};
}

const response = report => ({ok: true, json: async () => ({report})});

test("a late generated brief cannot replace the next portfolio's deterministic brief", async () => {
  const {app, reports, setPortfolio, box} = dashboard();
  setPortfolio("AAPL", 20);
  const pending = app.generateAiBrief();
  assert.equal(reports[0].metrics.concentration.top_asset, "AAPL");
  setPortfolio("GLD", 10);
  assert.match(box.innerHTML, /GLD/);
  reports[0].resolve(response("AAPL-only assessment"));
  await pending;
  assert.match(box.innerHTML, /GLD/);
  assert.doesNotMatch(box.innerHTML, /AAPL/);
});

for (const outcome of ["success", "HTTP error", "network error"]) {
  test(`an older ${outcome} preserves the newer generated brief`, async () => {
    const {app, reports, setPortfolio, box} = dashboard();
    setPortfolio("AAPL", 20);
    const older = app.generateAiBrief();
    const newer = app.generateAiBrief();
    reports[1].resolve(response("newest assessment"));
    await newer;
    if (outcome === "network error") reports[0].reject(new Error("offline"));
    else reports[0].resolve(outcome === "HTTP error" ? {ok: false} : response("older assessment"));
    await older;
    assert.match(box.innerHTML, /newest assessment/);
  });
}

test("failure of the current brief still restores the deterministic report", async () => {
  const {app, reports, setPortfolio, box} = dashboard();
  setPortfolio("GLD", 10);
  const current = app.generateAiBrief();
  reports[0].resolve({ok: false});
  await current;
  assert.match(box.innerHTML, /GLD/);
});

test("selecting a new portfolio invalidates an outstanding brief before the new risk result arrives", async () => {
  const {app, reports, setPortfolio, box} = dashboard();
  setPortfolio("AAPL", 20);
  const pending = app.generateAiBrief();
  app.analyzePortfolio({GLD: 1}, "Gold"); // The risk request stays pending.
  reports[0].resolve(response("AAPL-only assessment"));
  await pending;
  assert.doesNotMatch(box.innerHTML, /AAPL-only assessment/);
});

test("generating a brief waits for metrics from the selected analysis", async () => {
  const {app, reports, analyses, box, setPortfolio} = dashboard();
  setPortfolio("AAPL", 20);
  const selected = app.analyzePortfolio({GLD: 1}, "Gold");
  app.generateAiBrief();
  assert.equal(reports.length, 0);
  analyses.at(-1).resolve({ok: true, json: async () => metrics("GLD", 10)});
  await selected;
  const ready = app.generateAiBrief();
  assert.equal(reports[0].metrics.concentration.top_asset, "GLD");
  reports[0].resolve(response("new brief"));
  await ready;
  assert.match(box.innerHTML, /new brief/);
});

for (const outcome of ["HTTP error", "network error"]) {
  test(`a failed analysis (${outcome}) cannot submit the previous metrics`, async () => {
    const {app, reports, analyses, setPortfolio} = dashboard();
    setPortfolio("AAPL", 20);
    const selected = app.analyzePortfolio({GLD: 1}, "Gold");
    const request = analyses.at(-1);
    if (outcome === "HTTP error") request.resolve({ok: false, status: 503, json: async () => ({detail: "unavailable"})});
    else request.reject(new Error("offline"));
    await selected;
    app.generateAiBrief();
    assert.equal(reports.length, 0);
  });
}

for (const outcome of ["success", "failure"]) {
  test(`an older analysis ${outcome} leaves the new brief available`, async () => {
    const {app, reports, analyses, box} = dashboard();
    const first = app.analyzePortfolio({AAPL: 1}, "First");
    const older = analyses.at(-1);
    const last = app.analyzePortfolio({GLD: 1}, "Last");
    analyses.at(-1).resolve({ok: true, json: async () => metrics("GLD", 10)});
    await last;
    if (outcome === "success") older.resolve({ok: true, json: async () => metrics("AAPL", 20)});
    else older.reject(new Error("offline"));
    await first;
    assert.match(box.innerHTML, /GLD/);
    const ready = app.generateAiBrief();
    assert.equal(reports[0].metrics.concentration.top_asset, "GLD");
    reports[0].resolve(response("new brief"));
    await ready;
  });
}
