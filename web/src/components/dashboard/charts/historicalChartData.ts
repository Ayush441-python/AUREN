export type HistoricalChartPoint = {
  date: string;
  Portfolio: number | null;
  Drawdown: number | null;
} & Record<string, string | number | null>;

export interface HistoricalChartData {
  points: HistoricalChartPoint[];
  sourceCount: number;
}

/**
 * Downsample long histories for chart performance while preserving the number
 * of source observations separately from the number of points actually drawn.
 */
export function buildHistoricalChartData(
  dates: string[] | undefined,
  priceSeries: Record<string, number[]> | undefined,
  drawdownSeries: number[] | undefined,
): HistoricalChartData {
  if (!dates?.length || !priceSeries?.Portfolio?.length) {
    return { points: [], sourceCount: dates?.length ?? 0 };
  }

  const step = Math.max(1, Math.floor(dates.length / 100));
  const points: HistoricalChartPoint[] = [];
  for (let index = 0; index < dates.length; index += step) {
    const point: HistoricalChartPoint = {
      date: dates[index],
      Portfolio: priceSeries.Portfolio[index] ?? null,
      Drawdown: drawdownSeries?.[index] != null ? drawdownSeries[index] * 100 : null,
    };
    Object.keys(priceSeries).forEach((ticker) => {
      if (ticker !== "Portfolio") {
        point[ticker] = priceSeries[ticker]?.[index] ?? null;
      }
    });
    points.push(point);
  }

  return { points, sourceCount: dates.length };
}
