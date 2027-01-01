import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import test from "node:test";
import vm from "node:vm";

const html = readFileSync(new URL("../frontend/index.html", import.meta.url), "utf8");
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];

function openBuilder() {
  const requests = [];
  const input = {
    value: "",
    message: "",
    reported: false,
    setCustomValidity(message) { this.message = message; },
    reportValidity() { this.reported = true; },
  };
  const classes = new Set(["open"]);
  const modal = {classList: {remove: name => classes.delete(name)}};
  const context = vm.createContext({
    document: {
      getElementById(id) {
        if (id === "customWeightsInput") return input;
        if (id === "builderModal") return modal;
        return {};
      },
    },
    async fetch(url, options) {
      assert.equal(url, "/risk");
      requests.push(JSON.parse(options.body).weights);
      throw new Error("Offline test ends at the request boundary");
    },
  });
  vm.runInContext(script, context);
  requests.length = 0; // Ignore the dashboard's initial preset.
  return {input, isOpen: () => classes.has("open"), requests, submit: () => context.applyCustomWeights()};
}

for (const [value, entry] of [
  ["AAPL:60, GLD:40%", 2],
  ["AAPL:60, GLD", 2],
  ["GLD:40:5, AAPL:60", 1],
  ["AAPL:60, :40", 2],
  ["AAPL:60, GLD: ", 2],
  ["AAPL:60, GLD:-2", 2],
  ["AAPL:60, GLD:1e999", 2],
  ["", 1],
]) {
  test(`rejects the entire allocation for ${JSON.stringify(value)}`, async () => {
    const {input, isOpen, requests, submit} = openBuilder();
    input.value = value;
    await submit();
    assert.deepEqual(requests, []);
    assert.ok(isOpen());
    assert.equal(input.value, value);
    assert.ok(input.reported);
    assert.match(input.message, new RegExp(`entry ${entry}\\b`, "i"));
  });
}

test("a corrected allocation submits both holdings once and closes the builder", async () => {
  const {input, isOpen, requests, submit} = openBuilder();
  input.value = "aapl:0.6, GLD:bad";
  await submit();
  input.value = " aapl : 0.6, GLD:0.4 ";
  await submit();
  assert.deepEqual(requests, [{AAPL: 0.6, GLD: 0.4}]);
  assert.equal(input.message, "");
  assert.ok(!isOpen());
});

test("accepts whole-number weights", async () => {
  const {input, requests, submit} = openBuilder();
  input.value = "AAPL:60, GLD:40";
  await submit();
  assert.deepEqual(requests, [{AAPL: 60, GLD: 40}]);
});
