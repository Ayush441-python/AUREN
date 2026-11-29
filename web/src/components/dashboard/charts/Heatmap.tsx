"use client";

import { useState } from "react";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/cn";
import type { CorrelationMatrix } from "@/lib/types";

interface HeatmapProps {
  matrix: CorrelationMatrix;
}

interface PairSelection {
  row: string;
  column: string;
}

interface Selection extends PairSelection {
  value: number;
  high: boolean;
}

const highThreshold = 0.7;

function initialPair(matrix: CorrelationMatrix): PairSelection | null {
  if (!matrix.columns.length) return null;
  return {
    row: matrix.columns[0],
    column: matrix.columns[1] ?? matrix.columns[0],
  };
}

function resolveSelection(
  matrix: CorrelationMatrix,
  pair: PairSelection | null
): Selection | null {
  const columns = matrix.columns;
  if (!columns.length) return null;

  const validPair =
    pair && columns.includes(pair.row) && columns.includes(pair.column)
      ? pair
      : initialPair(matrix);
  const rowIndex = validPair ? columns.indexOf(validPair.row) : 0;
  const columnIndex = validPair ? columns.indexOf(validPair.column) : 0;
  const value = matrix.data[rowIndex]?.[columnIndex] ?? 0;

  return {
    row: columns[rowIndex],
    column: columns[columnIndex],
    value,
    high: rowIndex !== columnIndex && value > highThreshold,
  };
}

function cellAppearance(value: number, diagonal: boolean) {
  if (diagonal) {
    return {
      backgroundColor: "rgba(48,42,32,0.55)",
      borderColor: "rgba(48,42,32,0.9)",
      color: "#77736C",
    };
  }
  const intensity = Math.min(1, Math.abs(value));
  if (value > highThreshold) {
    return {
      backgroundColor: `rgba(248,113,113,${0.12 + intensity * 0.26})`,
      borderColor: "rgba(248,113,113,0.45)",
      color: "#FCA5A5",
    };
  }
  if (value >= 0.5) {
    return {
      backgroundColor: `rgba(212,175,55,${0.1 + intensity * 0.16})`,
      borderColor: "rgba(212,175,55,0.35)",
      color: "#EACB83",
    };
  }
  if (value <= -0.2) {
    return {
      backgroundColor: `rgba(52,211,153,${0.08 + intensity * 0.18})`,
      borderColor: "rgba(52,211,153,0.3)",
      color: "#6EE7B7",
    };
  }
  return {
    backgroundColor: "rgba(20,19,17,0.8)",
    borderColor: "rgba(48,42,32,0.75)",
    color: "#A39D90",
  };
}

export function Heatmap({ matrix }: HeatmapProps) {
  const columns = matrix.columns;
  const [pair, setPair] = useState<PairSelection | null>(() => initialPair(matrix));
  const selected = resolveSelection(matrix, pair);

  if (!columns.length) {
    return (
      <p className="border border-line bg-obsidian/60 px-4 py-3 text-xs text-muted">
        No correlation matrix was supplied for this portfolio.
      </p>
    );
  }

  return (
    <div className="space-y-4">
      <div className="auren-scrollbar-none overflow-x-auto">
        <table className="w-full min-w-[560px] border-collapse text-center">
          <caption className="sr-only">
            Pairwise Pearson correlation coefficients for portfolio assets
          </caption>
          <thead>
            <tr>
              <th
                scope="col"
                className="border-b border-line px-2 py-2 text-left font-mono text-[0.58rem] uppercase tracking-[0.16em] text-faint"
              >
                Asset
              </th>
              {columns.map((column) => (
                <th
                  key={column}
                  scope="col"
                  className="border-b border-line px-1 py-2 font-mono text-[0.6rem] uppercase tracking-[0.1em] text-muted"
                  title={column}
                >
                  {column}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {columns.map((row, rowIndex) => (
              <tr key={row}>
                <th
                  scope="row"
                  className="border-b border-line/60 px-2 py-1.5 text-left font-mono text-[0.62rem] uppercase tracking-[0.1em] text-muted"
                  title={row}
                >
                  {row}
                </th>
                {columns.map((column, columnIndex) => {
                  const value = matrix.data[rowIndex]?.[columnIndex] ?? 0;
                  const diagonal = rowIndex === columnIndex;
                  const high = !diagonal && value > highThreshold;
                  const active = selected?.row === row && selected.column === column;
                  return (
                    <td key={`${row}-${column}`} className="border-b border-line/40 p-1">
                      <button
                        type="button"
                        onFocus={() =>
                          setPair({ row, column })
                        }
                        onMouseEnter={() =>
                          setPair({ row, column })
                        }
                        onClick={() => setPair({ row, column })}
                        aria-label={`${row} and ${column}, Pearson correlation ${formatNumber(
                          value,
                          2
                        )}${high ? ", above 0.70 high co-movement threshold" : ""}${
                          diagonal ? ", same asset" : ""
                        }`}
                        className={cn(
                          "w-full min-w-[48px] border px-1 py-2 font-mono text-[0.68rem] tabular transition-all focus-visible:outline focus-visible:outline-2 focus-visible:outline-champagne",
                          active && "ring-1 ring-champagne/70",
                          high && "font-semibold"
                        )}
                        style={cellAppearance(value, diagonal)}
                      >
                        {formatNumber(value, 2)}
                      </button>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div
        aria-live="polite"
        className="flex flex-wrap items-center justify-between gap-3 border border-line bg-obsidian/60 px-4 py-3"
      >
        <div>
          <p className="font-mono text-[0.58rem] uppercase tracking-[0.18em] text-faint">
            Selected pair
          </p>
          <p className="mt-1 text-xs text-primary">
            {selected ? `${selected.row} × ${selected.column}` : "—"}
            <span className="ml-2 font-mono text-champagne tabular">
              r = {selected ? formatNumber(selected.value, 2) : "—"}
            </span>
          </p>
        </div>
        <p
          className={cn(
            "font-mono text-[0.62rem] uppercase tracking-[0.14em]",
            selected?.high ? "text-negative" : "text-muted"
          )}
        >
          {selected?.high ? "High co-movement, r > 0.70" : "Below high co-movement threshold"}
        </p>
      </div>

      <ul className="flex flex-wrap gap-x-5 gap-y-2 text-[0.62rem] text-muted">
        <li className="inline-flex items-center gap-2">
          <span aria-hidden="true" className="h-3 w-3 border border-positive/30 bg-positive/10" />
          Low or negative, ≤ 0.20
        </li>
        <li className="inline-flex items-center gap-2">
          <span aria-hidden="true" className="h-3 w-3 border border-line bg-elevated" />
          Moderate, 0.21–0.49
        </li>
        <li className="inline-flex items-center gap-2">
          <span aria-hidden="true" className="h-3 w-3 border border-gold/35 bg-gold/15" />
          Elevated, 0.50–0.70
        </li>
        <li className="inline-flex items-center gap-2">
          <span aria-hidden="true" className="h-3 w-3 border border-negative/45 bg-negative/25" />
          High, &gt; 0.70
        </li>
      </ul>
    </div>
  );
}
