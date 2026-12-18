#!/usr/bin/env node
/**
 * AUREN Portfolio Risk Monitor (Node.js / ESM — Zero Dependencies)
 *
 * External autonomous agent that consumes the live AUREN Risk API:
 *   - GET  /healthz
 *   - GET  /universe
 *   - POST /risk
 *   - POST /liquidity
 *   - POST /attest/encode
 *
 * Maintains persistent portfolio snapshots in monitor_state.json and
 * calculates risk-score drift (delta vs previous run) with Markdown output.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const DEFAULT_BASE_URL = 'https://auren-api-8yrq.onrender.com';

export const DEFAULT_WATCHLIST = {
  'Defensive Income': { JNJ: 30, PG: 25, KO: 25, WMT: 20 },
  'Balanced 60/40': { SPY: 60, TLT: 40 },
  'AI Momentum': { NVDA: 40, MSFT: 30, GOOGL: 15, AMZN: 15 },
  'Crypto Beta': { 'BTC-USD': 60, 'ETH-USD': 40 },
};

export function computeScoreDelta(previousScore, currentScore) {
  if (typeof previousScore !== 'number' || typeof currentScore !== 'number') {
    return null;
  }
  const diff = Number((currentScore - previousScore).toFixed(2));
  return diff >= 0 ? `+${diff}` : `${diff}`;
}

export function buildMarkdownReport(rows, healthStatus, liquiditySummary, attestationSummary) {
  const lines = [
    `# AUREN Portfolio Risk Monitor — API Status: ${healthStatus}`,
    '',
    '| Portfolio | Risk Score | Level | Ann. Volatility | Max Drawdown | Delta vs Prev |',
    '|---|---:|---|---:|---:|---:|',
  ];

  for (const row of rows) {
    lines.push(
      `| ${row.name} | ${row.score ?? 'n/a'} | ${row.level ?? 'n/a'} | ${row.volatility ?? 'n/a'} | ${row.maxDrawdown ?? 'n/a'} | ${row.delta ?? '—'} |`,
    );
  }

  lines.push('');
  lines.push(`- **Liquidity Exit ($2.5M @ 10% ADV):** ${liquiditySummary}`);
  lines.push(`- **ERC-8021 Attestation:** ${attestationSummary}`);
  return lines.join('\n');
}

export async function callAurenApi(baseUrl, endpoint, payload = null, fetchImpl = fetch) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 30_000);
  try {
    const res = await fetchImpl(`${baseUrl}${endpoint}`, {
      method: payload ? 'POST' : 'GET',
      headers: {
        'Content-Type': 'application/json',
        'User-Agent': 'OficinaWeb3-AurenNodeAgent/1.0',
      },
      body: payload ? JSON.stringify(payload) : undefined,
      signal: controller.signal,
    });
    if (!res.ok) {
      throw new Error(`HTTP ${res.status} on ${endpoint}`);
    }
    return await res.json();
  } finally {
    clearTimeout(timer);
  }
}

export async function runMonitor({
  baseUrl = DEFAULT_BASE_URL,
  stateFile = path.join(path.dirname(fileURLToPath(import.meta.url)), 'monitor_state.json'),
  watchlist = DEFAULT_WATCHLIST,
  fetchImpl = fetch,
} = {}) {
  const health = await callAurenApi(baseUrl, '/healthz', null, fetchImpl);
  const universe = await callAurenApi(baseUrl, '/universe', null, fetchImpl);

  let prevState = {};
  if (fs.existsSync(stateFile)) {
    try {
      prevState = JSON.parse(fs.readFileSync(stateFile, 'utf8'));
    } catch {
      prevState = {};
    }
  }

  const nextState = {};
  const rows = [];

  for (const [name, weights] of Object.entries(watchlist)) {
    const res = await callAurenApi(baseUrl, '/risk', { weights, period: '2y' }, fetchImpl);
    const score = res.risk_score ?? res.score ?? null;
    nextState[name] = score;
    rows.push({
      name,
      score,
      level: res.risk_level ?? res.level ?? 'Unknown',
      volatility: res.annualized_volatility ?? res.volatility ?? 'n/a',
      maxDrawdown: res.max_drawdown ?? 'n/a',
      delta: computeScoreDelta(prevState[name], score),
    });
  }

  const liquidity = await callAurenApi(
    baseUrl,
    '/liquidity',
    {
      weights: { NVDA: 40, MSFT: 30, AAPL: 30 },
      portfolio_value: 2_500_000,
      participation_rate: 0.1,
    },
    fetchImpl,
  );

  const attestation = await callAurenApi(
    baseUrl,
    '/attest/encode',
    {
      ticker: 'NVDA',
      score: 45,
      level: 'Medium',
      top_asset: 'NVDA',
      builder_code: 'oficina_web3_monitor',
    },
    fetchImpl,
  );

  fs.writeFileSync(stateFile, JSON.stringify(nextState, null, 2), 'utf8');

  const markdown = buildMarkdownReport(
    rows,
    health.status ?? 'ok',
    JSON.stringify(liquidity).slice(0, 180),
    JSON.stringify(attestation).slice(0, 180),
  );

  return {
    health,
    universeCount: Array.isArray(universe?.assets) ? universe.assets.length : Object.keys(universe ?? {}).length,
    rows,
    liquidity,
    attestation,
    markdown,
  };
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  const baseIdx = process.argv.indexOf('--base');
  const baseUrl = baseIdx !== -1 && process.argv[baseIdx + 1] ? process.argv[baseIdx + 1] : DEFAULT_BASE_URL;
  runMonitor({ baseUrl })
    .then((out) => {
      console.log(out.markdown);
    })
    .catch((err) => {
      console.error('[AUREN Agent Error]', err instanceof Error ? err.message : String(err));
      process.exit(1);
    });
}
