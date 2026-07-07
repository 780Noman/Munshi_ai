'use client';

import { useEffect, useState } from 'react';
import { useBusiness } from '@/lib/useBusiness';

interface Analytics {
  upcoming_bookings: number;
  completed_bookings: number;
  no_show_rate: number;
  revenue_secured_paisa: number;
  wa_fees_spent_paisa: number;
  wa_fees_saved_paisa: number;
  wa_free_sends: number;
}

const rs = (paisa: number) => `Rs ${(paisa / 100).toLocaleString()}`;

export default function Overview() {
  const { business, loading } = useBusiness();
  const [stats, setStats] = useState<Analytics | null>(null);

  useEffect(() => {
    if (!business) return;
    fetch(`/api/munshi/businesses/${business.id}/analytics`)
      .then((r) => (r.ok ? r.json() : null))
      .then(setStats)
      .catch(() => setStats(null));
  }, [business]);

  if (loading) return <p>Loading…</p>;
  if (!business)
    return (
      <div>
        <h1 className="text-2xl font-bold">Welcome 👋</h1>
        <p className="mt-2 text-slate-600">
          Sign in and complete <a href="/onboarding" className="text-brand underline">onboarding</a> to
          connect your WhatsApp number.
        </p>
      </div>
    );

  const cards: [string, string][] = stats
    ? [
        ['Upcoming bookings', String(stats.upcoming_bookings)],
        ['Completed', String(stats.completed_bookings)],
        ['No-show rate', `${Math.round(stats.no_show_rate * 100)}%`],
        ['Revenue secured (deposits)', rs(stats.revenue_secured_paisa)],
        ['WhatsApp fees spent', rs(stats.wa_fees_spent_paisa)],
        ['WhatsApp fees SAVED 💚', rs(stats.wa_fees_saved_paisa)],
      ]
    : [];

  return (
    <div>
      <h1 className="text-2xl font-bold">{business.name}</h1>
      <p className="text-sm text-slate-500">
        {business.vertical} · plan: {business.plan} · status: {business.status}
      </p>
      <div className="mt-6 grid grid-cols-2 gap-4 md:grid-cols-3">
        {cards.map(([label, value]) => (
          <div key={label} className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="text-xs uppercase text-slate-500">{label}</div>
            <div className="mt-1 text-2xl font-semibold">{value}</div>
          </div>
        ))}
        {!stats && <p className="text-slate-500">Analytics API not reachable.</p>}
      </div>
      <p className="mt-6 text-sm text-slate-500">
        “Fees saved” = in-window free messages that a naive tool would have billed as
        marketing templates — hamara cost guard unhein free bhejta hai.
      </p>
    </div>
  );
}
