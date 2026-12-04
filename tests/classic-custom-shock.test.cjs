const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const html = readFileSync(path.join(__dirname, "../frontend/index.html"), "utf8");
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];

function shockImpact(exposure, tech, crypto) {
  const fields = new Map();
  function getElementById(id) {
    if (!fields.has(id)) fields.set(id, {});
    return fields.get(id);
  }
  getElementById("slTech").value = tech;
  getElementById("slCrypto").value = crypto;
  getElementById("stressPortVal").value = 10000;
  const context = vm.createContext({
    document: { getElementById },
    fetch: () => new Promise(() => {}), // Keep the startup preset from replacing the test portfolio.
    exposure,
  });
  vm.runInContext(script, context);
  vm.runInContext("state.riskData = { sector_exposure: exposure }; updateCustomStress()", context);
  return getElementById("customShockImpact").textContent;
}

test("only the Big Tech half of an AAPL and CRM portfolio takes the tech shock", () => {
  assert.equal(shockImpact({ "Big Tech": 0.5, "Software & Cybersecurity": 0.5 }, -20, 0),
    "-10.0% (-$1,000)");
});

test("semiconductors and crypto keep their independent sensitivities", () => {
  const exposure = { "AI & Semiconductors": 0.25, Crypto: 0.25, "Software & Cybersecurity": 0.5 };
  assert.equal(shockImpact(exposure, 20, -40), "-5.0% (-$500)");
  assert.equal(shockImpact(exposure, 0, 20), "5.0% (+$500)");
});
