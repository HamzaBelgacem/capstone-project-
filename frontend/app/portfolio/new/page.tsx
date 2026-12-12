'use client';

import { useState } from 'react';
import type { FormEvent } from 'react';
import { api } from '@/lib/api';
import type { Holding } from '@/lib/types';

const SAMPLE = JSON.stringify([
  { ticker: 'AAPL', weight: 0.4, sector: 'Technology' },
  { ticker: 'MSFT', weight: 0.3, sector: 'Technology' },
  { ticker: 'BND', weight: 0.3, sector: 'Fixed Income' }
], null, 2);

export default function NewPortfolioPage() {
  const [name, setName] = useState('Core TESTINI Portfolio');
  const [riskProfile, setRiskProfile] = useState(3);
  const [holdingsJson, setHoldingsJson] = useState(SAMPLE);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const holdings = JSON.parse(holdingsJson) as Holding[];
      const created = await api.createPortfolio({ name, risk_profile: riskProfile, holdings });
      window.location.href = `/portfolio/${created.id}`;
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create portfolio. Check holdings JSON and weights sum.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <h1 className="text-3xl font-bold">Portfolio Builder</h1>
      <form onSubmit={submit} className="card space-y-4">
        <label className="block text-sm font-medium">Portfolio name<input className="input mt-1" value={name} onChange={(e) => setName(e.target.value)} /></label>
        <label className="block text-sm font-medium">Risk profile: {riskProfile}<input className="mt-1 w-full" type="range" min={1} max={5} value={riskProfile} onChange={(e) => setRiskProfile(Number(e.target.value))} /></label>
        <label className="block text-sm font-medium">Holdings JSON<textarea className="input mt-1 min-h-64 font-mono text-sm" value={holdingsJson} onChange={(e) => setHoldingsJson(e.target.value)} /></label>
        {error && <p className="text-sm text-red-700">{error}</p>}
        <button className="btn" disabled={loading}>{loading ? 'Saving…' : 'Create portfolio'}</button>
      </form>
    </div>
  );
}
