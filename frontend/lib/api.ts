import type { AnalyseResponse, Holding, HistoryRunSummary, Portfolio, User } from './types';

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || '';

type ApiOptions = RequestInit & { json?: unknown };

async function rawFetch<T>(path: string, options: ApiOptions = {}): Promise<{ res: Response; payload: T | any }> {
  const headers = new Headers(options.headers);
  if (options.json !== undefined) headers.set('Content-Type', 'application/json');

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
    credentials: 'include',
    body: options.json !== undefined ? JSON.stringify(options.json) : options.body,
  });
  const payload = await res.json().catch(() => ({}));
  return { res, payload };
}

export async function apiFetch<T>(path: string, options: ApiOptions = {}, retry = true): Promise<T> {
  let { res, payload } = await rawFetch<T>(path, options);

  if (res.status === 401 && retry && path !== '/api/auth/login' && path !== '/api/auth/register' && path !== '/api/auth/refresh') {
    const refresh = await rawFetch('/api/auth/refresh', { method: 'POST' });
    if (refresh.res.ok) {
      ({ res, payload } = await rawFetch<T>(path, options));
    }
  }

  if (res.status === 401) {
    if (typeof window !== 'undefined' && !window.location.pathname.startsWith('/login')) {
      window.location.href = '/login';
    }
    throw new Error('Authentication required');
  }

  if (!res.ok) {
    throw new Error(payload.detail || `API request failed with status ${res.status}`);
  }
  return payload as T;
}

export const api = {
  register: (payload: { email: string; password: string; display_name?: string; risk_level?: number }) =>
    apiFetch<{ ok: boolean; user: User }>('/api/auth/register', { method: 'POST', json: payload }),
  login: (payload: { email: string; password: string }) =>
    apiFetch<{ ok: boolean; user: User }>('/api/auth/login', { method: 'POST', json: payload }),
  logout: () => apiFetch<{ ok: boolean }>('/api/auth/logout', { method: 'POST' }),
  me: () => apiFetch<User>('/api/auth/me'),
  listPortfolios: () => apiFetch<{ items: Portfolio[] }>('/api/portfolio/all'),
  createPortfolio: (payload: { name: string; risk_profile?: number | null; holdings: Holding[] }) =>
    apiFetch<Portfolio>('/api/portfolio/create', { method: 'POST', json: payload }),
  getPortfolio: (id: string | number) => apiFetch<Portfolio>(`/api/portfolio/${id}`),
  updatePortfolio: (id: string | number, payload: Partial<{ name: string; risk_profile: number; holdings: Holding[] }>) =>
    apiFetch<Portfolio>(`/api/portfolio/${id}/update`, { method: 'PUT', json: payload }),
  deletePortfolio: (id: string | number) => apiFetch<{ ok: boolean }>(`/api/portfolio/${id}/delete`, { method: 'DELETE' }),
  analysePortfolio: (portfolio: Portfolio, benchmarkTicker = 'SPY') =>
    apiFetch<AnalyseResponse>('/api/analyse', {
      method: 'POST',
      json: {
        portfolio_id: portfolio.id,
        portfolio: portfolio.holdings.map((h) => ({ ticker: h.ticker, weight: h.weight, sector: h.sector })),
        user_question: 'Generate a risk-calibrated portfolio intelligence analysis.',
        user_risk_level: portfolio.risk_profile || 3,
        period_days: 365,
        benchmark_ticker: benchmarkTicker,
        save_to_database: true,
      },
    }),
  historyRuns: () => apiFetch<{ items: HistoryRunSummary[] }>('/api/history/runs'),
  historyRun: (id: string | number) => apiFetch<any>(`/api/history/runs/${id}`),
  compareRuns: (runA: string | number, runB: string | number) =>
    apiFetch<any>(`/api/history/compare?run_a=${runA}&run_b=${runB}`),
};
