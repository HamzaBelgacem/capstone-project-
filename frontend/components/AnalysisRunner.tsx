'use client';

import { useState } from 'react';
import { api } from '@/lib/api';
import type { AnalyseResponse, Portfolio } from '@/lib/types';
import { BeforeAfterAllocationChart, CorrelationHeatmap, EfficientFrontierChart, RiskContributionChart } from './Charts';

export function AnalysisRunner({ portfolio, defaultTab = 'summary' }: { portfolio: Portfolio; defaultTab?: 'summary' | 'risk' | 'recommendations' | 'forecasts' | 'sentiment' }) {
  const [analysis, setAnalysis] = useState<AnalyseResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run() {
    setLoading(true);
    setError(null);
    try {
      setAnalysis(await api.analysePortfolio(portfolio));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Analysis failed');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="card flex items-center justify-between">
        <div>
          <h2 className="text-xl font-semibold">Run intelligence analysis</h2>
          <p className="text-sm text-gray-600">Real market data → forecasting → risk scoring → optimizer → deterministic recommendation rules → LLM explanation.</p>
        </div>
        <button className="btn" onClick={run} disabled={loading}>{loading ? 'Running…' : 'Run analysis'}</button>
      </div>

      {error && <div className="card border-red-200 text-red-700">{error}</div>}

      {analysis && (
        <div className="space-y-6">
          {(defaultTab === 'summary' || defaultTab === 'risk') && (
            <section className="card">
              <h3 className="mb-3 text-lg font-semibold">Risk Analysis</h3>
              <div className="grid gap-4 md:grid-cols-4">
                <Metric label="Composite risk" value={`${analysis.risk.composite_risk_score.toFixed(1)}/100`} />
                <Metric label="Volatility" value={`${(analysis.risk.annualised_volatility * 100).toFixed(2)}%`} />
                <Metric label="Sharpe" value={analysis.risk.sharpe_ratio.toFixed(2)} />
                <Metric label="VaR 95" value={`${(analysis.risk.value_at_risk_95 * 100).toFixed(2)}%`} />
              </div>
              <div className="mt-6 grid gap-6 lg:grid-cols-2">
                <CorrelationHeatmap matrix={analysis.risk.correlation_matrix} />
                <RiskContributionChart optimizer={analysis.optimizer} />
              </div>
            </section>
          )}

          {(defaultTab === 'summary' || defaultTab === 'recommendations') && (
            <section className="card">
              <h3 className="mb-3 text-lg font-semibold">Recommendations</h3>
              <p className="mb-4 text-sm text-gray-700">{analysis.overall_rationale}</p>
              <div className="grid gap-3">
                {analysis.recommendations.map((rec) => (
                  <div key={rec.ticker} className="rounded-xl border p-4">
                    <div className="flex justify-between"><strong>{rec.ticker} — {rec.action}</strong><span>{rec.confidence}</span></div>
                    <p className="text-sm text-gray-700">{rec.rationale}</p>
                    <p className="text-xs text-gray-500">Target: {(rec.target_weight * 100).toFixed(2)}% | Delta: {(rec.suggested_weight_delta * 100).toFixed(2)}%</p>
                  </div>
                ))}
              </div>
              <div className="mt-6"><BeforeAfterAllocationChart optimizer={analysis.optimizer} /></div>
            </section>
          )}

          {(defaultTab === 'summary' || defaultTab === 'forecasts') && (
            <section className="card">
              <h3 className="mb-3 text-lg font-semibold">Forecasts</h3>
              <table className="min-w-full text-sm">
                <thead><tr><th className="text-left">Ticker</th><th>30d return</th><th>30d vol</th><th>Confidence</th><th>Model</th></tr></thead>
                <tbody>{analysis.forecasts.map((f) => (
                  <tr key={f.ticker} className="border-t"><td className="py-2">{f.ticker}</td><td>{(f.expected_return_30d * 100).toFixed(2)}%</td><td>{(f.expected_volatility_30d * 100).toFixed(2)}%</td><td>{(f.model_confidence * 100).toFixed(0)}%</td><td>{f.model_name}</td></tr>
                ))}</tbody>
              </table>
              <div className="mt-6"><EfficientFrontierChart optimizer={analysis.optimizer} /></div>
            </section>
          )}

          {(defaultTab === 'summary' || defaultTab === 'sentiment') && (
            <section className="card">
              <h3 className="mb-3 text-lg font-semibold">Sentiment</h3>
              <div className="grid gap-3">
                {analysis.sentiment.map((s) => (
                  <div key={s.ticker} className="rounded-xl border p-4">
                    <strong>{s.ticker} — {s.sentiment_label}</strong>
                    <p className="text-sm">Score: {s.sentiment_score.toFixed(2)} | Source: {s.source}</p>
                    <p className="text-sm text-gray-700">{s.main_reason}</p>
                  </div>
                ))}
              </div>
            </section>
          )}

          {analysis.llm_explanation && <section className="card"><h3 className="font-semibold">LLM explanation</h3><p className="whitespace-pre-line text-sm text-gray-700">{analysis.llm_explanation}</p></section>}
          {analysis.audit.warnings.length > 0 && <section className="card"><h3 className="font-semibold">Warnings</h3><ul className="list-disc pl-5 text-sm">{analysis.audit.warnings.map((w) => <li key={w}>{w}</li>)}</ul></section>}
        </div>
      )}
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return <div className="rounded-xl border p-4"><p className="text-xs uppercase text-gray-500">{label}</p><p className="text-xl font-semibold">{value}</p></div>;
}
