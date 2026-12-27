import { expect, test, type Page } from "@playwright/test";
import { BASE_PORTFOLIO_ANALYSIS } from "../src/lib/mock";

async function openPreview(page: Page) {
  const requested: number[] = [];
  const profile = {
    score: 50,
    level: "Medium",
    volatility: 0.2,
    max_drawdown: -0.1,
    effective_assets: 2,
    top_asset: "NVDA",
    top_weight: 0.5,
  };

  await page.route("**/risk", (route) => route.fulfill({
    json: {
      ...BASE_PORTFOLIO_ANALYSIS,
      normalized_weights: { NVDA: 0.5, GLD: 0.5 },
    },
  }));
  await page.route("**/rebalance", async (route) => {
    const { portfolio_value: value, weights } = route.request().postDataJSON();
    expect(weights).toEqual({ NVDA: 0.5, GLD: 0.5 });
    requested.push(value);
    await route.fulfill({
      json: {
        network_id: 8453,
        portfolio_value: value,
        before: profile,
        after: { ...profile, score: 25, level: "Low" },
        score_reduction: 25,
        target_weights: { NVDA: 0.25, GLD: 0.5, USDC: 0.25 },
        trades: [{
          action: "SELL",
          ticker: "NVDA",
          symbol: "NVDA",
          current_weight: 0.5,
          target_weight: 0.25,
          trade_usd: value * 0.25,
          o1_terminal_url: "https://o1.exchange/",
        }],
        o1_order_bundle: {},
      },
    });
  });
  const riskReady = page.waitForResponse("**/risk");
  await page.goto("/dashboard", { waitUntil: "domcontentloaded" });
  await riskReady;
  await expect(page.getByText("Live Engine", { exact: true })).toBeAttached();
  await page.getByRole("button", { name: /o1 rebalance/i }).click();
  const dialog = page.getByRole("dialog");
  const field = dialog.getByRole("spinbutton");
  await expect(field).toHaveValue("100000");
  expect(requested).toContain(100000);
  requested.length = 0;
  return { dialog, field, requested };
}

test("typing 500 preserves every digit and quotes one $125 leg", async ({ page }) => {
  const { dialog, field, requested } = await openPreview(page);
  await field.press("ControlOrMeta+a");
  await field.pressSequentially("5");
  const digits = [await field.inputValue()];
  await field.pressSequentially("0");
  digits.push(await field.inputValue());
  await field.pressSequentially("0");
  digits.push(await field.inputValue());
  expect(digits).toEqual(["5", "50", "500"]);
  await expect.poll(() => requested).toEqual([500]);
  await expect(dialog.getByText(/\$125$/)).toBeVisible();
});

test("clearing stays empty; the $100 minimum only applies to quotes", async ({ page }) => {
  const { field, requested } = await openPreview(page);
  await field.fill("");
  await expect(field).toHaveValue("");
  await page.waitForTimeout(500);
  expect(requested).toEqual([]);
  await field.pressSequentially("50");
  await expect(field).toHaveValue("50");
  await expect.poll(() => requested).toEqual([100]);
});

test("non-finite drafts do not request quotes and decimal amounts survive", async ({ page }) => {
  const { field, requested } = await openPreview(page);
  await field.fill("1e309");
  await page.waitForTimeout(500);
  expect(requested).toEqual([]);
  await field.fill("500.5");
  await expect(field).toHaveValue("500.5");
  await expect.poll(() => requested).toEqual([500.5]);
});

test("closing cancels a pending quote", async ({ page }) => {
  const { dialog, field, requested } = await openPreview(page);
  await field.fill("500");
  await dialog.getByRole("button", { name: "Close dialog" }).click();
  await expect(dialog).not.toBeVisible();
  await page.waitForTimeout(500);
  expect(requested).toEqual([]);
});
