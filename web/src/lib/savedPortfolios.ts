export interface SavedPortfolio {
  id: string;
  name: string;
  description: string;
  created: string;
  riskScore: number;
  assets: number;
  weights: Record<string, number>;
}

export const SAVED_PORTFOLIOS: SavedPortfolio[] = [
  {
    id: "p-balanced-01",
    name: "Global Balanced 60/40",
    description: "Equities, aggregate treasuries, gold hedge",
    created: "2026-11-20",
    riskScore: 42,
    assets: 6,
    weights: {
      SPY: 0.35,
      QQQ: 0.25,
      TLT: 0.15,
      IEF: 0.10,
      GLD: 0.10,
      USDC: 0.05,
    },
  },
  {
    id: "p-tech-tilt",
    name: "AI & Semiconductor Overweight",
    description: "High growth momentum factor allocation",
    created: "2026-11-24",
    riskScore: 78,
    assets: 8,
    weights: {
      NVDA: 0.30,
      AMD: 0.15,
      AVGO: 0.15,
      MSFT: 0.10,
      AAPL: 0.10,
      GOOGL: 0.10,
      TSLA: 0.05,
      ETH-USD: 0.05,
    },
  },
  {
    id: "p-all-weather",
    name: "Bridgewater Style All-Weather",
    description: "Risk parity across macroeconomic environments",
    created: "2026-11-15",
    riskScore: 28,
    assets: 9,
    weights: {
      SPY: 0.30,
      TLT: 0.20,
      IEF: 0.15,
      GLD: 0.10,
      QQQ: 0.10,
      USDC: 0.05,
      "BTC-USD": 0.04,
      "ETH-USD": 0.03,
      COST: 0.03,
    },
  },
];

export function resolveSavedPortfolio(id?: string | null): SavedPortfolio | undefined {
  if (!id) return undefined;
  return SAVED_PORTFOLIOS.find((p) => p.id === id);
}
