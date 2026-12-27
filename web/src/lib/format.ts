/**
 * AUREN Institutional Formatting Utilities
 * Standardized for financial numbers, percentages, dates, and currency.
 * Always renders with tabular numbers ("tnum").
 */

export function formatPercent(val: number | undefined | null, decimals = 1): string {
  if (val === undefined || val === null || isNaN(val)) return "—";
  return `${(val * 100).toFixed(decimals)}%`;
}

export function formatSignedPercent(val: number | undefined | null, decimals = 1): string {
  if (val === undefined || val === null || isNaN(val)) return "—";
  const pct = val * 100;
  const sign = pct > 0 ? "+" : "";
  return `${sign}${pct.toFixed(decimals)}%`;
}

export function formatCurrency(val: number | undefined | null, decimals = 0): string {
  if (val === undefined || val === null || isNaN(val)) return "—";
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(val);
}

export function formatNumber(val: number | undefined | null, decimals = 2): string {
  if (val === undefined || val === null || isNaN(val)) return "—";
  return new Intl.NumberFormat("en-US", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(val);
}

export function formatDate(dateStr: string | undefined | null): string {
  if (!dateStr) return "—";
  try {
    const d = new Date(dateStr);
    return d.toLocaleDateString("en-US", {
      month: "short",
      day: "numeric",
      year: "numeric",
    });
  } catch {
    return dateStr;
  }
}

export function formatShortDate(dateStr: string | undefined | null): string {
  if (!dateStr) return "—";
  try {
    const d = new Date(dateStr);
    return d.toLocaleDateString("en-US", {
      month: "short",
      year: "2-digit",
    });
  } catch {
    return dateStr;
  }
}

export function formatAllocationShare(weight: number): string {
  if (!Number.isFinite(weight) || weight <= 0) return "0%";
  if (weight < 0.005) return "<1%";
  return `${Math.round(weight * 100)}%`;
}

export function buildPassportAllocations(
  normalizedWeights: Record<string, number> | undefined | null,
  maxSegments = 6
): [string, number][] {
  if (!normalizedWeights || maxSegments < 1) return [];

  const positive = Object.entries(normalizedWeights).filter(
    ([, weight]) => typeof weight === "number" && Number.isFinite(weight) && weight > 0
  );
  if (positive.length === 0) return [];

  const total = positive.reduce((sum, [, weight]) => sum + weight, 0);
  const scaled: [string, number][] =
    Math.abs(total - 1) > 1e-6
      ? positive.map(([ticker, weight]) => [ticker, weight / total])
      : positive;

  const sorted = [...scaled].sort((a, b) => b[1] - a[1]);
  if (sorted.length <= maxSegments) return sorted;

  if (maxSegments === 1) {
    return [["Other holdings", 1]];
  }

  const namedCount = maxSegments - 1;
  const named = sorted.slice(0, namedCount);
  const remaining = sorted.slice(namedCount).reduce((sum, [, weight]) => sum + weight, 0);
  return [...named, ["Other holdings", remaining]];
  }
