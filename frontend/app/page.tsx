'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';
import type { Portfolio } from '@/lib/types';
import { PortfolioAllocationChart, SectorExposureChart } from '@/components/Charts';

export default function DashboardPage() {
  const [portfolios, setPortfolios] = useState<Portfolio[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.listPortfolios().then((res) => setPortfolios(res.items)).catch((err) => setError(err.message));
  }, []);

  const first = portfolios[0];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div><h1 className="text-3xl font-bold">Dashboard</h1><p className="text-gray-600">Saved portfolios, allocation exposure, and latest analysis entry point.</p></div>
        <Link className="btn" href="/portfolio/new">New portfolio</Link>
      </div>
      {error && <div className="card border-red-200 text-red-700">{error}</div>}
      {!first && !error && <div className="card">No portfolios yet. Create one from Portfolio Builder.</div>}
      {first && (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="card"><h2 className="mb-3 text-lg font-semibold">{first.name} allocation</h2><PortfolioAllocationChart holdings={first.holdings} /></div>
          <div className="card"><h2 className="mb-3 text-lg font-semibold">Sector exposure</h2><SectorExposureChart holdings={first.holdings} /></div>
          <div className="card lg:col-span-2"><h2 className="mb-3 text-lg font-semibold">Portfolios</h2>{portfolios.map((p) => <Link key={p.id} href={`/portfolio/${p.id}`} className="block rounded-lg border p-4 hover:bg-gray-50">{p.name} — {p.holdings.length} holdings</Link>)}</div>
        </div>
      )}
    </div>
  );
}
