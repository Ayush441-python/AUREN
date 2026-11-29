/**
 * Cumulative-return helpers for the downloadable risk passport.
 *
 * The scorecard must report the series it was given. A terminal zero is a real
 * -100%, and a history without two usable observations is unknown rather than a
 * sample curve that happens to rise 28%.
 */

export const SAMPLE_SERIES: readonly number[] = [100, 104, 102, 109, 115, 112, 121, 128];

function finitePoints(raw: readonly number[] | null | undefined): number[] {
  return Array.isArray(raw) ? raw.filter((value) => Number.isFinite(value)) : [];
}

/**
 * Percentage change between the first and last finite observation, or null when
 * there are fewer than two observations or the initial index is not positive.
 */
export function cumulativeReturnPct(
  raw: readonly number[] | null | undefined
): number | null {
  const series = finitePoints(raw);
  if (series.length < 2) return null;

  const first = series[0];
  const last = series[series.length - 1];
  if (first <= 0) return null;

  const pct = ((last - first) / first) * 100;
  return Number.isFinite(pct) ? pct : null;
}

/**
 * One-decimal display value ("-100.0", "12.3"), or null when the return is not
 * available. Kept separate from formatting so call sites can style the
 * unavailable state instead of rendering a fabricated number.
 */
export function formatReturnPct(
  raw: readonly number[] | null | undefined
): string | null {
  const pct = cumulativeReturnPct(raw);
  return pct === null ? null : pct.toFixed(1);
}

/**
 * Points for the performance sparkline. The sample is only a drawing fallback
 * for histories too short to plot; it never feeds the reported return.
 */
export function chartSeries(
  raw: readonly number[] | null | undefined
): readonly number[] {
  const series = finitePoints(raw);
  return series.length >= 2 ? series : SAMPLE_SERIES;
}
