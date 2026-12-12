'use client';

import type { HistoryRunSummary, Holding, Optimizer, Risk } from '@/lib/types';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

export function PortfolioAllocationChart({ holdings }: { holdings: Holding[] }) {
  const data = holdings.map((h) => ({ name: h.ticker, value: Math.round(h.weight * 10000) / 100 }));
  return (
    <ResponsiveContainer width="100%" height={280}>
      <PieChart>
        <Pie data={data} dataKey="value" nameKey="name" outerRadius={95} label />
        <Tooltip />
        <Legend />
      </PieChart>
    </ResponsiveContainer>
  );
}

export function SectorExposureChart({ holdings }: { holdings: Holding[] }) {
  const grouped = holdings.reduce<Record<string, number>>((acc, h) => {
    acc[h.sector] = (acc[h.sector] || 0) + h.weight * 100;
    return acc;
  }, {});
  const data = Object.entries(grouped).map(([sector, weight]) => ({ sector, weight: Math.round(weight * 100) / 100 }));
  return (
    <ResponsiveContainer width="100%" height={280}>
      <BarChart data={data}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis dataKey="sector" />
        <YAxis />
        <Tooltip />
        <Bar dataKey="weight" name="Weight %" />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function RiskTrendChart({ runs }: { runs: HistoryRunSummary[] }) {
  const data = [...runs]
    .reverse()
    .filter((r) => r.composite_risk_score !== null)
    .map((r) => ({ date: new Date(r.created_at).toLocaleDateString(), risk: r.composite_risk_score }));
  return (
    <ResponsiveContainer width="100%" height={280}>
      <LineChart data={data}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis dataKey="date" />
        <YAxis domain={[0, 100]} />
        <Tooltip />
        <Line type="monotone" dataKey="risk" name="Risk score" />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function BeforeAfterAllocationChart({ optimizer }: { optimizer: Optimizer }) {
  const tickers = Object.keys(optimizer.current_weights);
  const data = tickers.map((ticker) => ({
    ticker,
    current: Math.round((optimizer.current_weights[ticker] || 0) * 10000) / 100,
    target: Math.round((optimizer.optimal_weights[ticker] || 0) * 10000) / 100,
  }));
  return (
    <ResponsiveContainer width="100%" height={280}>
      <BarChart data={data}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis dataKey="ticker" />
        <YAxis />
        <Tooltip />
        <Legend />
        <Bar dataKey="current" name="Current %" />
        <Bar dataKey="target" name="Target %" />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function CorrelationHeatmap({ matrix }: { matrix: Risk['correlation_matrix'] }) {
  const tickers = Object.keys(matrix || {});
  return (
    <div className="overflow-auto">
      <table className="min-w-full border text-xs">
        <thead>
          <tr>
            <th className="border p-2"></th>
            {tickers.map((ticker) => <th className="border p-2" key={ticker}>{ticker}</th>)}
          </tr>
        </thead>
        <tbody>
          {tickers.map((row) => (
            <tr key={row}>
              <th className="border p-2 text-left">{row}</th>
              {tickers.map((col) => {
                const value = matrix[row]?.[col] ?? 0;
                const opacity = Math.min(0.9, Math.abs(value));
                return (
                  <td key={col} className="border p-2 text-center" style={{ background: `rgba(17,24,39,${opacity * 0.15})` }}>
                    {value.toFixed(2)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function RiskContributionChart({ optimizer }: { optimizer: Optimizer }) {
  const data = Object.entries(optimizer.optimal_weights).map(([ticker, weight]) => ({ ticker, weight: Math.round(weight * 10000) / 100 }));
  return (
    <ResponsiveContainer width="100%" height={280}>
      <BarChart data={data}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis dataKey="ticker" />
        <YAxis />
        <Tooltip />
        <Bar dataKey="weight" name="Target risk/allocation proxy %" />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function EfficientFrontierChart({ optimizer }: { optimizer: Optimizer }) {
  const data = Object.entries(optimizer.alternatives)
    .filter(([name]) => !name.includes('weights'))
    .map(([method, weights]) => ({ method, assets: Object.keys(weights).length, concentration: Object.values(weights).reduce((s, w) => s + w * w, 0) }));
  return (
    <ResponsiveContainer width="100%" height={280}>
      <BarChart data={data}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis dataKey="method" />
        <YAxis />
        <Tooltip />
        <Bar dataKey="concentration" name="Concentration proxy" />
      </BarChart>
    </ResponsiveContainer>
  );
}
