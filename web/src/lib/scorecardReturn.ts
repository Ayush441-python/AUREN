/**
 * Return and series helpers for the share scorecard.
 *
 * The scorecard used to compute its own return inline as
 * `((portfolioSeries[last] || 100 - portfolioSeries[0] || 100) / ...) * 100` with two fallbacks:
 * the "last" value fell back to 100 when it was falsy, and the whole series fell back to a
 * hardcoded eight-point sample whenever it had fewer than three points. Both turned missing or
 * terminal-zero history into a fabricated positive return:
 *
 *   series [100 x29, 0]   -> last value 0 is falsy -> treated as 100 -> "+0.0%" after a 100% loss
 *   series []             -> sample series      -> "+28.0%" with no observations at all
 *   series [100, 90]      -> sample series      -> "+28.0%" for a book that lost 10%
 *
 * The end of a series is a legitimate value, including 0, so `||` is the wrong operator. These
 * helpers keep the existing display contract (a decimal string with one place, the same fallback
 * sample used only for the chart shape) but report the real number and say when it is unknown.
 */

/** The placeholder series used for the sparkline when a real one is too short to draw. */
export const SAMPLE_SERIES: readonly number[] = [100, 104, 102, 109, 115, 112, 121, 128];

/**
 * Series used for drawing the sparkline. Falls back to SAMPLE_SERIES only when there is nothing
 * to draw (fewer than 2 real points).
 */
export function chartSeries(raw: readonly number[] | null | undefined): number[] {
  const s = Array.isArray(raw) ? raw.filter((v) => Number.isFinite(v)) : [];
  return s.length >= 2 ? s : [...SAMPLE_SERIES];
}

/**
 * Cumulative return in percent for a series, or null when it cannot be computed.
 * A non-finite or non-positive starting value makes the return undefined rather than a guess.
 * Zero is a valid ending value: a book that went to zero is -100%, not "unchanged".
 */
export function cumulativeReturnPct(raw: readonly number[] | null | undefined): number | null {
  const s = Array.isArray(raw) ? raw.filter((v) => Number.isFinite(v)) : [];
  if (s.length < 2) return null;
  const first = s[0];
  const last = s[s.length - 1];
  if (!Number.isFinite(first) || first <= 0) return null;
  return ((last - first) / first) * 100;
}

/**
 * Display string for a cumulative return: "+12.3", "-100.0", or "n/a" when unknown.
 * Kept as a string so the existing `+`/`-` styling and the share text keep working unchanged.
 */
export function formatReturnPct(raw: readonly number[] | null | undefined): string {
  const pct = cumulativeReturnPct(raw);
  if (pct === null) return "n/a";
  return pct.toFixed(1);
}

/** True when the series is long enough that the displayed return is a real observation. */
export function hasRealReturn(raw: readonly number[] | null | undefined): boolean {
  const s = Array.isArray(raw) ? raw.filter((v) => Number.isFinite(v)) : [];
  return cumulativeReturnPct(s) !== null;
}
