# AUREN Node.js Portfolio Risk Monitor (Zero-Dependency)

External Node.js (ESM) autonomous agent for the **AUREN Risk API** (`BOUNTY.md` — API Integration Bounty).

## Features
- Zero external npm dependencies (uses native Node.js 22 `fetch`, `fs`, and `node:test`).
- Covers all 5 public endpoints: `/healthz`, `/universe`, `/risk`, `/liquidity`, and `/attest/encode`.
- Persistent snapshot diffing in `monitor_state.json` to track risk-score drift across runs.

## Usage
```bash
node examples/auren-node-risk-agent/auren-risk-agent.mjs
```

## Run Tests
```bash
node --test examples/auren-node-risk-agent/auren-risk-agent.test.mjs
```
