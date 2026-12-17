// AI-assisted regression tests for the real classic frontend report function.
// Run: node --test tests/test_ai_report_text.cjs
// Minimal DOM test doubles distinguish markup insertion from text insertion.
// No LLM, external API, wallet, or transaction is used.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const { test } = require('node:test');

const html = fs.readFileSync('frontend/index.html', 'utf8');
const start = html.indexOf('    async function generateAiBrief() {');
const end = html.indexOf('    function renderB20Registry()', start);
assert.ok(start >= 0 && end > start, 'find the production report function');
const source = html.slice(start, end);

function element() {
  let markup = '';
  let text = null;
  let children = [];
  const escape = value => value.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
  return {
    style: {},
    get innerHTML() {
      return text !== null ? escape(text) : children.length ? children.map(c => `<div>${c.innerHTML}</div>`).join('') : markup;
    },
    set innerHTML(value) { markup = String(value); text = null; children = []; },
    get textContent() {
      return text !== null ? text : children.length ? children.map(c => c.textContent).join('') : markup.replace(/<[^>]*>/g, '');
    },
    set textContent(value) { text = String(value); markup = ''; children = []; },
    replaceChildren(...values) { children = values; text = null; markup = ''; },
  };
}

function harness(response) {
  const box = element();
  let fallbacks = 0;
  const metrics = { score: 35, level: 'Medium' };
  const context = vm.createContext({
    document: {
      getElementById(id) { assert.equal(id, 'aiReportContainer'); return box; },
      createElement(name) { assert.equal(name, 'div'); return element(); },
    },
    state: { riskData: metrics },
    fetch: async (url, options) => {
      assert.equal(url, '/report');
      assert.equal(options.method, 'POST');
      assert.deepEqual(JSON.parse(options.body), { metrics });
      return typeof response === 'function' ? response() : response;
    },
    renderDeterministicBrief() { fallbacks++; box.textContent = 'deterministic fallback'; },
  });
  vm.runInContext(source + '\nglobalThis.runReport = generateAiBrief;', context);
  return { run: () => context.runReport(), box, fallbacks: () => fallbacks };
}

for (const [name, report] of [
  ['angle-bracket placeholders remain visible', 'Check <allocation> before applying <rebalance>.'],
  ['HTML-looking report content remains inert text', '<img src="x" onerror="void 0"><b>Risk review</b>'],
  ['entities and Unicode remain literal', 'A & B; &lt;cash&gt; — 風險分析'],
  ['plain text and line breaks remain intact', 'Composite risk: Medium\n\nSecond paragraph.'],
]) {
  test(name, async () => {
    const h = harness({ ok: true, json: async () => ({ report }) });
    await h.run();
    assert.equal(h.fallbacks(), 0);
    assert.equal(h.box.textContent, report);
    if (report.includes('<')) assert.ok(!h.box.innerHTML.includes(report), 'report must not become HTML markup');
  });
}

for (const [name, response] of [
  ['HTTP error retains deterministic fallback', { ok: false }],
  ['network failure retains deterministic fallback', () => { throw new Error('offline fixture'); }],
  ['invalid JSON retains deterministic fallback', { ok: true, json: async () => { throw new Error('invalid JSON fixture'); } }],
]) {
  test(name, async () => {
    const h = harness(response);
    await h.run();
    assert.equal(h.fallbacks(), 1);
    assert.equal(h.box.textContent, 'deterministic fallback');
  });
}
