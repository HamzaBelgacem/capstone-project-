'use client';

import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { HistoryRunSummary } from '@/lib/types';
import { RiskTrendChart } from '@/components/Charts';

export default function HistoryPage() {
  const [runs, setRuns] = useState<HistoryRunSummary[]>([]);
  const [runA, setRunA] = useState('');
  const [runB, setRunB] = useState('');
  const [comparison, setComparison] = useState<any>(null);
  const [selected, setSelected] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.historyRuns().then((res) => setRuns(res.items)).catch((err) => setError(err.message));
  }, []);

  async function compare() {
    if (!runA || !runB) return;
    setComparison(await api.compareRuns(runA, runB));
  }

  async function openRun(id: number) {
    setSelected(await api.historyRun(id));
  }

  return (
    <div className="space-y-6">
      <h1 className="text-3xl font-bold">Historical Analysis</h1>
      {error && <div className="card border-red-200 text-red-700">{error}</div>}
      <section className="card"><h2 className="mb-3 text-lg font-semibold">Risk score trend</h2><RiskTrendChart runs={runs} /></section>
      <section className="card">
        <h2 className="mb-3 text-lg font-semibold">Past runs</h2>
        <div className="space-y-2">
          {runs.map((run) => (
            <button key={run.id} onClick={() => openRun(run.id)} className="block w-full rounded-xl border p-4 text-left hover:bg-gray-50">
              <div className="flex justify-between"><strong>Run #{run.id} — {run.portfolio_name}</strong><span>{new Date(run.created_at).toLocaleString()}</span></div>
              <p className="text-sm text-gray-600">Risk: {run.composite_risk_score?.toFixed(1) ?? 'n/a'} | {run.portfolio_action} | BUY {run.recommendation_summary.BUY}, SELL {run.recommendation_summary.SELL}, HOLD {run.recommendation_summary.HOLD}</p>
            </button>
          ))}
        </div>
      </section>
      <section className="card">
        <h2 className="mb-3 text-lg font-semibold">Compare two runs</h2>
        <div className="flex gap-3">
          <select className="input" value={runA} onChange={(e) => setRunA(e.target.value)}><option value="">Run A</option>{runs.map((r) => <option key={r.id} value={r.id}>#{r.id} {r.portfolio_name}</option>)}</select>
          <select className="input" value={runB} onChange={(e) => setRunB(e.target.value)}><option value="">Run B</option>{runs.map((r) => <option key={r.id} value={r.id}>#{r.id} {r.portfolio_name}</option>)}</select>
          <button className="btn" onClick={compare}>Compare</button>
        </div>
        {comparison && (
          <table className="mt-4 min-w-full text-sm">
            <thead><tr><th className="text-left">Metric</th><th>Run A</th><th>Run B</th><th>Delta</th></tr></thead>
            <tbody>{comparison.deltas.map((d: any) => <tr key={d.metric} className="border-t"><td className="py-2">{d.metric}</td><td>{String(d.run_a ?? 'n/a')}</td><td>{String(d.run_b ?? 'n/a')}</td><td>{d.delta === null ? 'n/a' : d.delta.toFixed(4)}</td></tr>)}</tbody>
          </table>
        )}
      </section>
      {selected && (
        <section className="card">
          <h2 className="mb-3 text-lg font-semibold">Run #{selected.id} detail</h2>
          <pre className="max-h-96 overflow-auto rounded-xl bg-gray-950 p-4 text-xs text-gray-100">{JSON.stringify(selected, null, 2)}</pre>
        </section>
      )}
    </div>
  );
}
