'use client';

import { useEffect, useState } from 'react';
import { useParams } from 'next/navigation';
import { api } from '@/lib/api';
import type { Portfolio } from '@/lib/types';
import { AnalysisRunner } from '@/components/AnalysisRunner';

export default function RecommendationsPage() {
  const params = useParams<{ id: string }>();
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  useEffect(() => { api.getPortfolio(params.id).then(setPortfolio); }, [params.id]);
  if (!portfolio) return <div className="card">Loading…</div>;
  return <AnalysisRunner portfolio={portfolio} defaultTab="recommendations" />;
}
