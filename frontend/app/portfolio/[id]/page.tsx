'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { api } from '@/lib/api';
import type { Portfolio } from '@/lib/types';
import { PortfolioAllocationChart, SectorExposureChart } from '@/components/Charts';
import { AnalysisRunner } from '@/components/AnalysisRunner';

export default function PortfolioDetailPage() {
  const params = useParams<{ id: string }>();
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getPortfolio(params.id).then(setPortfolio).catch((err) => setError(err.message));
  }, [params.id]);

  if (error) return <div className="card border-red-200 text-red-700">{error}</div>;
  if (!portfolio) return <div className="card">Loading portfolio…</div>;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div><h1 className="text-3xl font-bold">{portfolio.name}</h1><p className="text-gray-600">Risk profile {portfolio.risk_profile ?? 3} | {portfolio.holdings.length} holdings</p></div>
        <div className="flex gap-2 text-sm">
          <Link className="btn-secondary" href={`/portfolio/${portfolio.id}/risk`}>Risk</Link>
          <Link className="btn-secondary" href={`/portfolio/${portfolio.id}/recommendations`}>Recommendations</Link>
          <Link className="btn-secondary" href={`/portfolio/${portfolio.id}/forecasts`}>Forecasts</Link>
          <Link className="btn-secondary" href={`/portfolio/${portfolio.id}/sentiment`}>Sentiment</Link>
        </div>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card"><h2 className="mb-3 text-lg font-semibold">Allocation</h2><PortfolioAllocationChart holdings={portfolio.holdings} /></div>
        <div className="card"><h2 className="mb-3 text-lg font-semibold">Sector exposure</h2><SectorExposureChart holdings={portfolio.holdings} /></div>
      </div>
      <AnalysisRunner portfolio={portfolio} defaultTab="summary" />
    </div>
  );
}
