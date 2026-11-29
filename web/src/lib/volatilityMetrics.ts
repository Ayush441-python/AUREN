/**
 * Mathematical utilities for volatility dynamics and second-order risk analysis.
 */

export function computeSimpleReturns(prices: number[]): number[] {
  if (!prices || prices.length < 2) return [];
  const returns: number[] = [];
  for (let i = 1; i < prices.length; i++) {
    const prev = prices[i - 1];
    if (prev === 0) continue;
    returns.push((prices[i] - prev) / prev);
  }
  return returns;
}

export function computeEwmaAnnualizedVolatility(
  returns: number[],
  lambda: number = 0.94,
  periodsPerYear: number = 252
): number | null {
  if (!returns || returns.length < 2) return null;
  const isFlat = returns.every((r) => r === 0);
  if (isFlat) return 0;

  // Initialize variance with empirical sample variance
  let mean = 0;
  for (const r of returns) mean += r;
  mean /= returns.length;

  let variance = 0;
  for (const r of returns) variance += (r - mean) ** 2;
  variance /= returns.length - 1 || 1;

  // RiskMetrics EWMA iteration: sigma_t^2 = lambda * sigma_{t-1}^2 + (1 - lambda) * r_{t-1}^2
  for (let i = 0; i < returns.length; i++) {
    variance = lambda * variance + (1 - lambda) * returns[i] ** 2;
  }

  return Math.sqrt(Math.max(0, variance) * periodsPerYear);
}

export function computeRealizedVolOfVol(
  returns: number[],
  window: number = 21,
  periodsPerYear: number = 252
): number | null {
  if (!returns || returns.length < window + 1) return null;
  const isFlat = returns.every((r) => r === 0);
  if (isFlat) return 0;

  const rollingVols: number[] = [];
  for (let i = window; i <= returns.length; i++) {
    const sub = returns.slice(i - window, i);
    let subMean = 0;
    for (const r of sub) subMean += r;
    subMean /= window;

    let subVar = 0;
    for (const r of sub) subVar += (r - subMean) ** 2;
    subVar /= window - 1;

    rollingVols.push(Math.sqrt(Math.max(0, subVar) * periodsPerYear));
  }

  if (rollingVols.length < 2) return 0;

  // Compute sample standard deviation of rolling volatilities
  let volMean = 0;
  for (const v of rollingVols) volMean += v;
  volMean /= rollingVols.length;

  let volVar = 0;
  for (const v of rollingVols) volVar += (v - volMean) ** 2;
  volVar /= rollingVols.length - 1;

  return Math.sqrt(Math.max(0, volVar));
}
