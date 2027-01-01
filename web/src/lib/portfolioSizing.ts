/**
 * Helpers for the o1 Rebalance "Portfolio Sizing ($ USD)" field.
 *
 * The field is a free-editing text box: intermediate states such as "5", "50"
 * or "" are legitimate while the user is typing. Clamping to the $100 minimum
 * belongs to the moment a rebalance quote is requested, not to every keystroke
 * (see issue #553 — clamping per keystroke turned "500" into "10,000").
 */

export const MIN_PORTFOLIO_VALUE = 100;
export const DEFAULT_PORTFOLIO_VALUE = 100000;

/**
 * Parse the raw field text into a number.
 * Returns null when the field is empty or not a finite number, which callers
 * treat as "no new quote yet" rather than as "reset to the default".
 */
export function parsePortfolioInput(raw: string): number | null {
  const cleaned = raw.replace(/[,\s$]/g, "");
  if (cleaned === "") return null;
  const parsed = Number(cleaned);
  if (!Number.isFinite(parsed)) return null;
  return parsed;
}

/**
 * The value that actually goes into `POST /rebalance`.
 * The $100 minimum is applied here — at request time — and nowhere else.
 */
export function toRequestPortfolioValue(raw: string): number | null {
  const parsed = parsePortfolioInput(raw);
  if (parsed === null) return null;
  return Math.max(MIN_PORTFOLIO_VALUE, parsed);
}

/**
 * Normalize the visible field text after editing ends (blur / Enter).
 * Empty text restores the default, anything under the minimum snaps up.
 */
export function normalizePortfolioInput(raw: string): string {
  const parsed = parsePortfolioInput(raw);
  if (parsed === null) return String(DEFAULT_PORTFOLIO_VALUE);
  if (parsed < MIN_PORTFOLIO_VALUE) return String(MIN_PORTFOLIO_VALUE);
  return String(parsed);
}
