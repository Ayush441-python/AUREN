// Original, AI-assisted regression reproducer; MIT license.
// Run from the repository root: node --test tests/test_rebalance_race.cjs
// Uses the real HTML function with a minimal DOM and deferred HTTP fixtures.
// Does not call an external API, connect a wallet, or submit an order.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const { test } = require('node:test');

const html = fs.readFileSync('frontend/index.html', 'utf8');
const start = html.indexOf('    let currentRebalancePlan = null;');
const end = html.indexOf('    async function applyRebalancedWeights()', start);
assert.ok(start >= 0 && end > start, 'find the exact original function');
const originalFunction = html.slice(start, end);

function fixture(portfolioValue) {
  const before = { score: 70, level: 'High', top_asset: 'NVDA',
    top_weight: 0.7, effective_assets: 1 / 0.58, volatility: 0.4 };
  const after = { score: 35, level: 'Medium', top_asset: 'NVDA',
    top_weight: 0.24, effective_assets: 1 / 0.212, volatility: 0.2 };
  const targets = { NVDA: 0.24, 'ETH-USD': 0.24, USDC: 0.24, GLD: 0.14, AAPL: 0.14 };
  const initial = { NVDA: 0.7, 'ETH-USD': 0.3 };
  const trades = Object.entries(targets).map(([ticker, target]) => {
    const current = initial[ticker] || 0;
    return { ticker, symbol: ticker, action: target < current ? 'SELL' : 'BUY',
      current_weight: current, target_weight: target,
      trade_usd: Math.round(Math.abs(target - current) * portfolioValue),
      contract_address: '0x' + '0'.repeat(40),
      o1_terminal_url: 'about:blank', o1_alpha_rank: null };
  });
  return { portfolio_value: portfolioValue, before, after, score_reduction: 35,
    target_weights: targets, trades,
    o1_order_bundle: { orders: trades.map(t => ({ ticker: t.ticker, amountUsd: t.trade_usd })) } };
}

function harness() {
  function element() {
    let markup = '';
    return {
      value: '',
      get innerHTML() { return markup; },
      set innerHTML(value) { markup = String(value); },
      get textContent() { return markup.replace(/<[^>]*>/g, ''); },
      set textContent(value) { markup = String(value); },
    };
  }
  const elements = Object.fromEntries([
    'o1PortfolioVal', 'bcModalInput', 'o1CompareCards', 'o1TradesTableBox', 'o1OrderJsonPre'
  ].map(id => [id, element()]));
  elements.bcModalInput.value = 'bc_auren';
  const pending = [];
  const context = vm.createContext({
    document: { getElementById: id => elements[id] },
    state: { weights: { NVDA: 70, 'ETH-USD': 30 } },
    fetch: (url, options) => new Promise((resolve, reject) => {
      assert.equal(url, '/rebalance');
      pending.push({ body: JSON.parse(options.body), resolve, reject });
    }),
  });
  vm.runInContext(originalFunction +
    '\nglobalThis.exposed = { run: runO1Rebalance, getPlan: () => currentRebalancePlan };', context);
  return {
    start(value) { elements.o1PortfolioVal.value = String(value); return context.exposed.run(); },
    complete(index, response) {
      const item = pending[index];
      item.resolve({ ok: true, status: 200,
        json: async () => response === undefined ? fixture(item.body.portfolio_value) : response });
    },
    fail(index) { pending[index].reject(new Error('fixture network failure')); },
    input: () => Number(elements.o1PortfolioVal.value),
    plan: () => context.exposed.getPlan(),
    displayedOrder: () => JSON.parse(elements.o1OrderJsonPre.textContent).orders[0].amountUsd,
    displayedTable: () => elements.o1TradesTableBox.innerHTML,
    comparisonMarkup: () => elements.o1CompareCards.innerHTML,
    rawOrder: () => elements.o1OrderJsonPre.textContent,
    errorText: () => elements.o1CompareCards.textContent,
  };
}

test('control: ordered responses keep the latest $200,000 sizing', async () => {
  const h = harness();
  const first = h.start(100000);
  h.complete(0);
  await first;
  const second = h.start(200000);
  h.complete(1);
  await second;
  assert.equal(h.input(), 200000);
  assert.equal(h.plan().portfolio_value, 200000);
  assert.equal(h.displayedOrder(), 92000);
});

test('regression: late $100,000 response must not overwrite current $200,000 sizing', async () => {
  const h = harness();
  const older = h.start(100000);
  const newer = h.start(200000);
  h.complete(1);
  await newer;
  assert.equal(h.displayedOrder(), 92000, 'newest response initially renders correctly');
  h.complete(0);
  await older;
  assert.equal(h.input(), 200000);
  assert.equal(h.plan().portfolio_value, 200000, 'keep the latest request result');
  assert.equal(h.displayedOrder(), 92000, 'keep the latest order JSON');
  assert.ok(h.displayedTable().includes((92000).toLocaleString()));
});

test('an obsolete failure cannot replace a newer successful result with an error', async () => {
  const h = harness();
  const older = h.start(100000);
  const newer = h.start(200000);
  h.complete(1);
  await newer;
  const markup = h.comparisonMarkup();
  assert.match(markup, /CURRENT RISK SCORE/);
  h.fail(0);
  await older;
  assert.equal(h.comparisonMarkup(), markup);
  assert.equal(h.plan().portfolio_value, 200000);
  assert.equal(h.displayedOrder(), 92000);
});

test('a new sizing request retires the old plan and displayed orders while pending', async () => {
  const h = harness();
  const first = h.start(100000);
  h.complete(0);
  await first;
  const second = h.start(200000);
  assert.equal(h.plan(), null);
  assert.equal(h.displayedTable(), '');
  assert.equal(h.rawOrder(), '');
  h.complete(1);
  await second;
  assert.equal(h.displayedOrder(), 92000);
});

test('latest failure leaves no old plan or order JSON available', async () => {
  const h = harness();
  const first = h.start(100000);
  h.complete(0);
  await first;
  const second = h.start(200000);
  h.fail(1);
  await second;
  assert.equal(h.plan(), null);
  assert.equal(h.displayedTable(), '');
  assert.equal(h.rawOrder(), '');
  assert.equal(h.errorText(), 'Failed to compute rebalance plan.');
});

test('a successful retry after a failed request can render a new plan', async () => {
  const h = harness();
  const first = h.start(100000);
  h.fail(0);
  await first;
  const second = h.start(200000);
  h.complete(1);
  await second;
  assert.equal(h.plan().portfolio_value, 200000);
  assert.equal(h.displayedOrder(), 92000);
});

test('a malformed latest response cannot leave a partially committed plan', async () => {
  const h = harness();
  const pending = h.start(200000);
  h.complete(0, { detail: 'fixture error response' });
  await pending;
  assert.equal(h.plan(), null);
  assert.equal(h.displayedTable(), '');
  assert.equal(h.rawOrder(), '');
  assert.equal(h.errorText(), 'Failed to compute rebalance plan.');
});
