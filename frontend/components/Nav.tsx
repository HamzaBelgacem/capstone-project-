'use client';

import Link from 'next/link';
import { api } from '@/lib/api';

export function Nav() {
  async function logout() {
    await api.logout().catch(() => undefined);
    window.location.href = '/login';
  }

  return (
    <header className="border-b bg-white">
      <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-4">
        <Link href="/" className="font-bold tracking-tight">TESTINI</Link>
        <nav className="flex gap-4 text-sm">
          <Link href="/dashboard">Dashboard</Link>
          <Link href="/portfolio/new">Portfolio Builder</Link>
          <Link href="/history">History</Link>
          <Link href="/methodology">Methodology</Link>
          <Link href="/disclaimer">Disclaimer</Link>
          <button onClick={logout} className="text-gray-600">Logout</button>
        </nav>
      </div>
    </header>
  );
}
