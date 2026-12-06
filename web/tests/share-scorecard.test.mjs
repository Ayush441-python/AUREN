import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";

// TypeScript is already a web devDependency. Stub React hooks and the canvas so
// the complete production TSX can be exercised offline with Node's test runner.
const require = createRequire(import.meta.url);
const ts = require("typescript");
function compile(url, imports = {}) {
  const result = ts.transpileModule(readFileSync(url, "utf8"), {
    fileName: url.pathname,
    reportDiagnostics: true,
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2017 },
  });
  assert.deepEqual(result.diagnostics, [], "TSX syntax diagnostics");
  return (document) => {
    const module = { exports: {} };
    new Function("require", "module", "exports", "document", result.outputText)(
      (name) => {
        assert.ok(name in imports, `Unexpected dependency: ${name}`);
        return imports[name];
      }, module, module.exports, document,
    );
    return module.exports;
  };
}
const jsx = (type, props) => ({ type, props });
const loadComponent = compile(new URL("../src/components/modals/ShareScorecardModal.tsx", import.meta.url), {
  react: {
    useMemo: (fn) => fn(),
    useState: (initial) => [initial === "maxxing" ? "challenge" : initial, () => {}],
  },
  "react/jsx-runtime": { jsx, jsxs: jsx, Fragment: "Fragment" },
  "lucide-react": new Proxy({}, { get: (_, key) => key }),
  "@/lib/format": compile(new URL("../src/lib/format.ts", import.meta.url))(),
  "@/components/ui/Button": { Button: "Button" },
  "@/components/ui/Dialog": { Dialog: "Dialog" },
});
function nodes(tree) {
  if (tree === null || tree === undefined || typeof tree === "boolean") return [];
  if (Array.isArray(tree)) return tree.flatMap(nodes);
  if (typeof tree !== "object") return [tree];
  return [tree, ...nodes(tree.props?.children)];
}
function text(tree) {
  return nodes(tree).filter((node) => typeof node !== "object").join("");
}
function renderHistory(series) {
  const labels = [], points = [];
  let downloaded = false;
  const ctx = new Proxy({
    createLinearGradient: () => ({ addColorStop() {} }),
    createRadialGradient: () => ({ addColorStop() {} }),
    fillText: (label) => labels.push(label),
    moveTo: (...point) => points.push(point),
    lineTo: (...point) => points.push(point),
    measureText: () => ({ width: 10 }),
  }, { get: (target, key) => target[key] ?? (() => {}) });
  const document = {
    createElement: (tag) => tag === "canvas"
      ? { getContext: () => ctx, toDataURL: () => "data:image/png;base64," }
      : { click() { downloaded = true; } },
  };
  const data = {
    price_series: series === undefined ? {} : { Portfolio: series },
    dates: [], score: 50, level: "Medium", normalized_weights: { TEST: 1 },
    concentration: { top_asset: "TEST", top_weight: 1, effective_assets: 1 },
    sector_exposure: {}, volatility: 0, max_drawdown: 0,
  };
  const { ShareScorecardModal } = loadComponent(document);
  const tree = ShareScorecardModal({ isOpen: true, onClose() {}, data, portfolioName: "Regression fixture" });
  const descendants = nodes(tree).filter((node) => typeof node === "object");
  const shareText = text(descendants.find((node) => node.type === "pre"));
  const button = descendants.find((node) => node.type === "Button" && text(node).includes("Download Custom"));
  assert.ok(button, "Download button is available");
  button.props.onClick();
  assert.ok(downloaded, "PNG download was triggered against the canvas stub");
  return { preview: text(tree), shareText, labels, points };
}

for (const [name, series, expected] of [
  ["total loss", [...Array(29).fill(100), 0], "-100.0"],
  ["partial loss control", [...Array(29).fill(100), 50], "-50.0"],
  ["two real observations", [100, 90], "-10.0"],
  ["two-point total loss", [100, 0], "-100.0"],
  ["positive return", [100, 128], "28.0"],
  ["flat series", [100, 100], "0.0"],
]) {
  test(name, () => {
    const result = renderHistory(series);
    const label = `${Number(expected) >= 0 ? "+" : ""}${expected}%`;
    assert.ok(result.preview.includes(`Medium Risk · ${label} 2Y`), result.preview);
    assert.ok(result.shareText.includes(`2Y Return: ${label}`), result.shareText);
    assert.ok(result.labels.includes(`${label} CUMULATIVE`), JSON.stringify(result.labels));
    assert.ok(result.points.every((point) => point.every(Number.isFinite)));
    assert.equal(result.points.filter(([x, y]) => x >= 80 && x <= 760 && y >= 270 && y <= 362).length, series.length);
  });
}

for (const [name, series] of [
  ["missing", undefined], ["empty", []], ["one observation", [100]],
  ["zero starting index", [0, 90]], ["negative starting index", [-100, 90]],
  ["NaN endpoint", [100, NaN]], ["infinite endpoint", [100, Infinity]],
  ["nonfinite first index", [Infinity, 100]], ["invalid interior point", [100, NaN, 90]],
  ["overflowing return", [Number.MIN_VALUE, Number.MAX_VALUE]],
]) {
  test(`${name} history is unavailable`, () => {
    const result = renderHistory(series);
    assert.ok(result.preview.includes("Medium Risk · N/A 2Y"), result.preview);
    assert.ok(result.shareText.includes("2Y Return: N/A"), result.shareText);
    assert.ok(result.labels.includes("N/A CUMULATIVE"), JSON.stringify(result.labels));
    assert.ok(result.labels.includes("Performance history unavailable"));
    assert.ok(result.points.every((point) => point.every(Number.isFinite)));
    // Background grid endpoints are outside the performance plotting area.
    assert.ok(result.points.every(([x, y]) => x === 0 || x === 1200 || y === 0 || y === 630));
  });
}
