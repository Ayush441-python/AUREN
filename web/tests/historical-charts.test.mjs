import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { runInThisContext } from "node:vm";
import { createElement, Fragment } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";

const require = createRequire(import.meta.url);

function renderHistory(analysis) {
  const chartData = {};
  // Render the real component with React; replace only the browser-sized charts
  // so their input data can also be checked without a DOM or market data.
  const charts = Object.fromEntries(
    [
      "Area", "AreaChart", "CartesianGrid", "Line", "LineChart",
      "ResponsiveContainer", "Tooltip", "XAxis", "YAxis",
    ].map((name) => [name, ({ children, data }) => {
      if (name === "LineChart" || name === "AreaChart") chartData[name] = data;
      return createElement(Fragment, null, children);
    }]),
  );

  function loadSource(relativePath) {
    const filename = fileURLToPath(new URL(relativePath, import.meta.url));
    const { outputText } = ts.transpileModule(readFileSync(filename, "utf8"), {
      fileName: filename,
      compilerOptions: {
        module: ts.ModuleKind.CommonJS,
        jsx: ts.JsxEmit.ReactJSX,
        esModuleInterop: true,
      },
    });
    const compiled = { exports: {} };
    const load = (name) => {
      if (name === "recharts") return charts;
      if (name === "@/lib/format") return loadSource("../src/lib/format.ts");
      if (name === "@/lib/cn") return loadSource("../src/lib/cn.ts");
      if (name === "@/components/ui/States") {
        return loadSource("../src/components/ui/States.tsx");
      }
      return require(name);
    };
    runInThisContext(`(function(require, module, exports) {${outputText}\n})`, {
      filename,
    })(load, compiled, compiled.exports);
    return compiled.exports;
  }

  const { HistoricalCharts } = loadSource(
    "../src/components/dashboard/charts/HistoricalCharts.tsx",
  );
  return {
    markup: renderToStaticMarkup(createElement(HistoricalCharts, { analysis })),
    chartData,
  };
}

function history(count) {
  return {
    dates: Array.from({ length: count }, (_, index) =>
      new Date(Date.UTC(2025, 0, index + 1)).toISOString().slice(0, 10),
    ),
    normalized_weights: { AAA: 1 },
    price_series: {
      Portfolio: Array(count).fill(100),
      AAA: Array(count).fill(100),
    },
    drawdown_series: Array(count).fill(0),
    max_drawdown: 0,
  };
}

for (const [observations, plottedPoints] of [
  [1, 1], [99, 99], [100, 100], [199, 199], [200, 100], [201, 101],
  [299, 150], [300, 100], [301, 101], [1000, 100],
]) {
  test(`${observations} source dates report ${observations} observations with ${plottedPoints} plotted points`, () => {
    const analysis = history(observations);
    const { markup, chartData } = renderHistory(analysis);

    assert.match(markup, new RegExp(`\\b${observations} observations\\b`));
    assert.equal(chartData.LineChart.length, plottedPoints);
    assert.deepEqual(chartData.AreaChart, chartData.LineChart);
    assert.deepEqual(chartData.LineChart[0], {
      date: analysis.dates[0], Portfolio: 100, Drawdown: 0, AAA: 100,
    });
  });
}

test("empty history shows the existing empty state without an observation badge", () => {
  const { markup, chartData } = renderHistory(history(0));
  assert.match(markup, /No historical series/);
  assert.doesNotMatch(markup, /observations/);
  assert.deepEqual(chartData, {});
});

test("dates without portfolio prices still show the empty state", () => {
  const analysis = history(200);
  analysis.price_series.Portfolio = [];
  const { markup, chartData } = renderHistory(analysis);
  assert.match(markup, /No historical series/);
  assert.doesNotMatch(markup, /observations/);
  assert.deepEqual(chartData, {});
});
