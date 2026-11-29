"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const {
  act,
  installDom,
  loadComponent,
  createStubs,
  mount,
  click,
} = require("./component-harness.cjs");

installDom();

const inspections = [];
const inspectWallet = (address) => {
  let resolve;
  const promise = new Promise((done) => {
    resolve = done;
  });
  inspections.push({ address, promise, resolve });
  return promise;
};

const { WalletConnectModal } = loadComponent(
  "components/modals/WalletConnectModal.tsx",
  createStubs({
    "@/lib/api": { inspectWallet },
  })
);

function makeProps(overrides = {}) {
  return {
    isOpen: true,
    onClose: () => {},
    isConnected: true,
    connectedAddress: "0x1111111111111111111111111111111111111111",
    onConnectBrowser: async () => null,
    onDisconnect: () => {},
    onSelectPortfolio: () => {},
    hasProvider: true,
    ...overrides,
  };
}

async function resolveInspection(call, response) {
  await act(async () => {
    call.resolve(response);
    await call.promise;
  });
}

async function startInspection(view) {
  inspections.length = 0;
  await click(view.host, "Sync holdings");
  assert.equal(inspections.length, 1);
  return inspections[0];
}

test("disconnect invalidates a pending holdings response", async () => {
  const selected = [];
  let closeCount = 0;
  let disconnectCount = 0;
  const props = makeProps({
    onClose: () => {
      closeCount += 1;
    },
    onDisconnect: () => {
      disconnectCount += 1;
    },
    onSelectPortfolio: (weights, label) => {
      selected.push({ weights, label });
    },
  });
  const view = await mount(WalletConnectModal, props);

  try {
    const call = await startInspection(view);
    await click(view.host, "Disconnect");
    await resolveInspection(call, { has_holdings: true, portfolio: { NVDA: 1 } });

    assert.equal(disconnectCount, 1);
    assert.equal(selected.length, 0);
    assert.equal(closeCount, 0);
    assert.equal(view.host.querySelector('[role="alert"]'), null);
  } finally {
    await view.cleanup();
  }
});

test("dialog dismissal invalidates a pending holdings response", async () => {
  const selected = [];
  let closeCount = 0;
  const props = makeProps({
    onClose: () => {
      closeCount += 1;
    },
    onSelectPortfolio: (weights, label) => {
      selected.push({ weights, label });
    },
  });
  const view = await mount(WalletConnectModal, props);

  try {
    const call = await startInspection(view);
    await click(view.host, "Close dialog");
    await resolveInspection(call, { has_holdings: true, portfolio: { NVDA: 1 } });

    assert.equal(selected.length, 0);
    assert.equal(closeCount, 1);
    assert.equal(view.host.querySelector('[role="alert"]'), null);
  } finally {
    await view.cleanup();
  }
});

test("reopening the dialog does not revive a dismissed inspection", async () => {
  const selected = [];
  let closeCount = 0;
  const props = makeProps({
    onClose: () => {
      closeCount += 1;
    },
    onSelectPortfolio: (weights, label) => {
      selected.push({ weights, label });
    },
  });
  const view = await mount(WalletConnectModal, props);

  try {
    const call = await startInspection(view);
    await click(view.host, "Close dialog");
    await view.update({ ...props, isOpen: false });
    await view.update({ ...props, isOpen: true });
    await resolveInspection(call, { has_holdings: true, portfolio: { NVDA: 1 } });

    assert.equal(selected.length, 0);
    assert.equal(closeCount, 1);
  } finally {
    await view.cleanup();
  }
});

test("a normal holdings response still selects the portfolio", async () => {
  const selected = [];
  let closeCount = 0;
  const props = makeProps({
    onClose: () => {
      closeCount += 1;
    },
    onSelectPortfolio: (weights, label) => {
      selected.push({ weights, label });
    },
  });
  const view = await mount(WalletConnectModal, props);

  try {
    const call = await startInspection(view);
    await resolveInspection(call, { has_holdings: true, portfolio: { NVDA: 1 } });

    assert.equal(selected.length, 1);
    assert.deepEqual(selected[0].weights, { NVDA: 1 });
    assert.equal(closeCount, 1);
  } finally {
    await view.cleanup();
  }
});
