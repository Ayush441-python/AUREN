import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import test from "node:test";
import vm from "node:vm";
import {PRESETS} from "../web/src/lib/presets.ts";

test("both dashboards submit the same seven Magnificent 7 holdings", () => {
  const name = "Magnificent 7 Tech Heavy";
  const weights = Object.fromEntries(PRESETS[name].holdings);
  assert.deepEqual(Object.keys(weights).sort(), ["AAPL", "AMZN", "GOOGL", "META", "MSFT", "NVDA", "TSLA"]);
  assert.ok(Object.values(weights).every((weight) => weight > 0));
  assert.equal(Object.values(weights).reduce((sum, weight) => sum + weight, 0), 100);

  const html = readFileSync(new URL("../frontend/index.html", import.meta.url), "utf8");
  const requests = [];
  const dashboard = vm.createContext({
    document: {getElementById: () => ({})},
    fetch(url, options) {
      requests.push({url, method: options.method, body: JSON.parse(options.body)});
      return new Promise(() => {}); // Capture the request before results render.
    },
  });
  for (const [, script] of html.matchAll(/<script>([\s\S]*?)<\/script>/g)) {
    vm.runInContext(script, dashboard);
  }
  requests.length = 0; // The classic dashboard loads its default preset on startup.
  dashboard.handlePresetDropdown(name);
  assert.deepEqual(requests, [{url: "/risk", method: "POST", body: {weights, period: "2y"}}]);
});
