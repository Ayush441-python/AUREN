import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import {
  buildMarkdownReport,
  computeScoreDelta,
  runMonitor,
} from './auren-risk-agent.mjs';

test('computeScoreDelta formats positive, negative and null deltas accurately', () => {
  assert.equal(computeScoreDelta(40, 45), '+5');
  assert.equal(computeScoreDelta(50, 42), '-8');
  assert.equal(computeScoreDelta(50, 50), '+0');
  assert.equal(computeScoreDelta(undefined, 50), null);
});

test('runMonitor exercises all 5 AUREN endpoints and persists snapshot diffing', async () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'auren-agent-test-'));
  const stateFile = path.join(tmpDir, 'monitor_state.json');

  let riskCallCount = 0;
  const mockFetch = async (url) => {
    const endpoint = new URL(url).pathname;
    if (endpoint === '/healthz') {
      return { ok: true, json: async () => ({ status: 'healthy' }) };
    }
    if (endpoint === '/universe') {
      return { ok: true, json: async () => ({ assets: ['NVDA', 'SPY', 'BTC-USD'] }) };
    }
    if (endpoint === '/risk') {
      riskCallCount++;
      const score = riskCallCount <= 2 ? 40 : 45;
      return {
        ok: true,
        json: async () => ({
          risk_score: score,
          risk_level: 'Medium',
          annualized_volatility: '18.2%',
          max_drawdown: '-14.1%',
        }),
      };
    }
    if (endpoint === '/liquidity') {
      return { ok: true, json: async () => ({ max_days_to_exit: 0.12 }) };
    }
    if (endpoint === '/attest/encode') {
      return { ok: true, json: async () => ({ payload: 'AUREN_AUDIT_V1|score=45', chain_id: 8453 }) };
    }
    return { ok: false, status: 404, json: async () => ({}) };
  };

  try {
    const watchlist = {
      'Balanced 60/40': { SPY: 60, TLT: 40 },
      'Crypto Beta': { 'BTC-USD': 60, 'ETH-USD': 40 },
    };

    const run1 = await runMonitor({ baseUrl: 'https://mock.auren.local', stateFile, watchlist, fetchImpl: mockFetch });
    assert.equal(run1.health.status, 'healthy');
    assert.equal(run1.rows.length, 2);
    assert.equal(run1.rows[0].delta, null);
    assert.ok(fs.existsSync(stateFile));

    const run2 = await runMonitor({ baseUrl: 'https://mock.auren.local', stateFile, watchlist, fetchImpl: mockFetch });
    assert.equal(run2.rows[0].delta, '+5');
    assert.match(run2.markdown, /AUREN Portfolio Risk Monitor/);
    assert.match(run2.markdown, /Balanced 60\/40/);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test('buildMarkdownReport renders valid markdown table', () => {
  const md = buildMarkdownReport(
    [{ name: 'Test', score: 30, level: 'Low', volatility: '12%', maxDrawdown: '-5%', delta: '+2' }],
    'healthy',
    '{"max_days":0}',
    '{"chain_id":8453}',
  );
  assert.match(md, /\| Test \| 30 \| Low \| 12% \| -5% \| \+2 \|/);
});
