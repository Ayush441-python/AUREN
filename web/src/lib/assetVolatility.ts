/**
 * Per-asset volatility for the "Asset Volatility Ranking" panel.
 *
 * The panel used to derive each asset's volatility from the *first character of its ticker*:
 *
 *   data.volatility * (0.8 + (ticker.charCodeAt(0) % 5) * 0.1)
 *
 * which is not a risk measure at all — it made AAPL 16% and NVDA 22% in a synthetic 20% book,
 * purely because 'A' % 5 = 0 and 'N' % 5 = 3. It also silently re-scaled the portfolio's own
 * volatility, so the ranking could never disagree with itself.
 *
 * Per-asset numbers are only derivable from the API response when the portfolio has a single
 * holding: then the asset's volatility *is* the portfolio's. For a mixed book the response carries
 * no per-asset series, so the honest value is "unavailable" rather than an invented one.
 */

export interface AssetVolatilityRow {
  ticker: string;
  weight: number;
  /** Annualised volatility as a fraction (0.2 = 20%), or null when it cannot be derived. */
  volatility: number | null;
}

export function assetVolatilityRows(
  normalizedWeights: Record<string, number> | null | undefined,
  portfolioVolatility: number | null | undefined
): AssetVolatilityRow[] {
  const entries = Object.entries(normalizedWeights ?? {}).filter(
    ([, w]) => Number.isFinite(w) && w > 0
  );
  if (entries.length === 0) return [];

  const single = entries.length === 1;
  const vol =
    typeof portfolioVolatility === "number" && Number.isFinite(portfolioVolatility)
      ? portfolioVolatility
      : null;

  return entries
    .map(([ticker, weight]) => ({
      ticker,
      weight,
      // A one-asset book's asset volatility is the portfolio's by construction.
      volatility: single && vol !== null ? vol : null,
    }))
    .sort((a, b) => {
      // Rank by a real measure when one exists, otherwise keep a stable, weight-first order.
      if (a.volatility !== null && b.volatility !== null) {
        return b.volatility - a.volatility;
      }
      if (b.weight !== a.weight) return b.weight - a.weight;
      return a.ticker.localeCompare(b.ticker);
    });
}

/** Display value for a row: "σ = 20.0%" or "σ unavailable". */
export function formatAssetVolatility(volatility: number | null): string {
  if (volatility === null || !Number.isFinite(volatility)) return "σ unavailable";
  return `σ = ${(volatility * 100).toFixed(1)}%`;
}
