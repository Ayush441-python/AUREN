"use strict";

const fs = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");
const ts = require("typescript");

const sourceRoot = path.resolve(__dirname, "..", "src");
let React;
let createRoot;
let actImpl;

function setGlobal(name, value) {
  Object.defineProperty(globalThis, name, {
    configurable: true,
    writable: true,
    value,
  });
}

function installDom() {
  const dom = new JSDOM("<!doctype html><html><body></body></html>", {
    url: "http://localhost/",
    pretendToBeVisual: true,
  });
  setGlobal("window", dom.window);
  setGlobal("document", dom.window.document);
  setGlobal("navigator", dom.window.navigator);
  setGlobal("HTMLElement", dom.window.HTMLElement);
  setGlobal("HTMLInputElement", dom.window.HTMLInputElement);
  setGlobal("Element", dom.window.Element);
  setGlobal("Node", dom.window.Node);
  setGlobal("Event", dom.window.Event);
  setGlobal("MouseEvent", dom.window.MouseEvent);
  setGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  React = require("react");
  ({ createRoot } = require("react-dom/client"));
  actImpl = React.act || require("react-dom/test-utils").act;
  return dom;
}

function act(callback) {
  if (!actImpl) throw new Error("installDom must run before act");
  return actImpl(callback);
}

function formatNumber(value, decimals = 2) {
  if (value === undefined || value === null || Number.isNaN(value)) return "—";
  return new Intl.NumberFormat("en-US", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(value);
}

function formatPercent(value, decimals = 1) {
  if (value === undefined || value === null || Number.isNaN(value)) return "—";
  return `${(value * 100).toFixed(decimals)}%`;
}

function Button(props) {
  const { children, onClick, disabled, variant, className, ...rest } = props;
  return React.createElement(
    "button",
    { type: "button", onClick, disabled, className, ...rest },
    children
  );
}

function Dialog(props) {
  const { open, onClose, children, title, description, size } = props;
  if (!open) return null;
  return React.createElement(
    "div",
    { "data-dialog": title || "dialog", "data-size": size },
    React.createElement(
      "button",
      { type: "button", "aria-label": "Close dialog", onClick: onClose },
      "×"
    ),
    React.createElement("p", null, description),
    children
  );
}

function Panel(props) {
  const { children, className } = props;
  return React.createElement("div", { className }, children);
}

function PanelHeader(props) {
  const { eyebrow, title, action } = props;
  return React.createElement(
    "div",
    { "data-panel-header": title },
    React.createElement("span", null, eyebrow),
    action
  );
}

function Metric(props) {
  const { label, value, detail, tone } = props;
  return React.createElement(
    "div",
    { "data-metric": label, "data-tone": tone },
    React.createElement("span", null, value),
    React.createElement("span", null, detail)
  );
}

function RiskBadge() {
  return null;
}

function ScenarioBars() {
  return null;

}

function createStubs(overrides = {}) {
  const iconComponent = () => null;
  const icons = new Proxy({}, { get: () => iconComponent });
  const defaultStubs = {
    "@/lib/cn": {
      cn: (...values) => values.filter(Boolean).join(" "),
    },
    "@/lib/format": {
      formatNumber,
      formatPercent,
      formatSignedPercent: (value, decimals = 1) => {
        const scaled = value * 100;
        return `${scaled > 0 ? "+" : ""}${scaled.toFixed(decimals)}%`;
      },
      formatCurrency: (value) => `$${Number(value).toFixed(0)}`,
      formatDate: (value) => value || "—",
      formatShortDate: (value) => value || "—",
    },
    "@/lib/presets": {
      BASE_STOCKS_DEMO_PRESET: {
        name: "Base Stocks Demo",
        holdings: [["NVDA", 1]],
      },
    },
    "@/components/ui/Button": { Button },
    "@/components/ui/Dialog": { Dialog },
    "@/components/ui/Panel": { Panel, PanelHeader, Metric },
    "@/components/ui/RiskBadge": { RiskBadge },
    "@/components/dashboard/charts/ScenarioBars": { ScenarioBars },
    "lucide-react": icons,
  };
  return { ...defaultStubs, ...overrides };
}

function loadComponent(relativePath, stubs = {}) {
  const sourcePath = path.resolve(sourceRoot, relativePath);
  const source = fs.readFileSync(sourcePath, "utf8");
  const compiled = ts.transpileModule(source, {
    fileName: sourcePath,
    compilerOptions: {
      target: ts.ScriptTarget.ES2020,
      module: ts.ModuleKind.CommonJS,
      jsx: ts.JsxEmit.React,
      esModuleInterop: true,
      allowJs: true,
    },
  }).outputText;
  const loadedModule = { exports: {} };
  const localRequire = (specifier) => {
    if (Object.prototype.hasOwnProperty.call(stubs, specifier)) {
      return stubs[specifier];
    }
    if (specifier.startsWith("@/")) {
      throw new Error(`Missing component stub for ${specifier}`);
    }
    return require(specifier);
  };
  const wrapper = new Function("React", "require", "module", "exports", compiled);
  wrapper(React, localRequire, loadedModule, loadedModule.exports);
  return loadedModule.exports;
}

async function mount(Component, props) {
  const host = document.createElement("div");
  document.body.append(host);
  const root = createRoot(host);
  await act(async () => {
    root.render(React.createElement(Component, props));
  });
  return {
    host,
    async update(nextProps) {
      await act(async () => {
        root.render(React.createElement(Component, nextProps));
      });
    },
    async cleanup() {
      await act(async () => {
        root.unmount();
      });
      host.remove();
    },
  };
}

function findButton(host, label) {
  return [...host.querySelectorAll("button")].find((button) => {
    const text = button.textContent || "";
    const ariaLabel = button.getAttribute("aria-label") || "";
    return text.includes(label) || ariaLabel.includes(label);
  });
}

async function click(host, label) {
  const button = findButton(host, label);
  if (!button) throw new Error(`Button not found: ${label}`);
  await act(async () => {
    button.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
  });
}

async function setRangeValue(input, value) {
  const setter = Object.getOwnPropertyDescriptor(
    window.HTMLInputElement.prototype,
    "value"
  ).set;
  await act(async () => {
    setter.call(input, String(value));
    input.dispatchEvent(new window.Event("change", { bubbles: true }));
    input.dispatchEvent(new window.Event("input", { bubbles: true }));
  });
}

module.exports = {
  act,
  click,
  createStubs,
  findButton,
  installDom,
  loadComponent,
  mount,
  setRangeValue,
};
