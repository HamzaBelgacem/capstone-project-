'use client';

import { useState } from 'react';
import type { FormEvent } from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';

export default function RegisterPage() {
  const [email, setEmail] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [password, setPassword] = useState('');
  const [riskLevel, setRiskLevel] = useState(3);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await api.register({ email, password, display_name: displayName || undefined, risk_level: riskLevel });
      window.location.href = '/dashboard';
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Registration failed');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto max-w-md card">
      <h1 className="mb-4 text-2xl font-bold">Register</h1>
      <form onSubmit={submit} className="space-y-4">
        <input className="input" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} />
        <input className="input" placeholder="Display name" value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
        <input className="input" placeholder="Password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
        <label className="block text-sm">Risk level: {riskLevel}<input className="w-full" type="range" min={1} max={5} value={riskLevel} onChange={(e) => setRiskLevel(Number(e.target.value))} /></label>
        {error && <p className="text-sm text-red-700">{error}</p>}
        <button className="btn w-full" disabled={loading}>{loading ? 'Creating account…' : 'Create account'}</button>
      </form>
      <p className="mt-4 text-sm">Already registered? <Link className="underline" href="/login">Login</Link></p>
    </div>
  );
}
