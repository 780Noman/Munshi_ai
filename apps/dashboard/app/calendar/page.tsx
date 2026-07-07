'use client';

import { useEffect, useState } from 'react';
import { useBusiness } from '@/lib/useBusiness';

interface Booking {
  id: string;
  starts_at: string;
  status: string;
  service_name: string;
  staff_name: string;
  customer_name: string | null;
  customer_phone: string;
}

const badge: Record<string, string> = {
  confirmed: 'bg-green-100 text-green-800',
  pending_deposit: 'bg-amber-100 text-amber-800',
  hold: 'bg-slate-100 text-slate-600',
  completed: 'bg-blue-100 text-blue-800',
  no_show: 'bg-red-100 text-red-800',
};

export default function CalendarPage() {
  const { business } = useBusiness();
  const [day, setDay] = useState(() => new Date().toISOString().slice(0, 10));
  const [bookings, setBookings] = useState<Booking[]>([]);

  useEffect(() => {
    if (!business) return;
    fetch(`/api/munshi/businesses/${business.id}/bookings?day=${day}`)
      .then((r) => (r.ok ? r.json() : []))
      .then(setBookings)
      .catch(() => setBookings([]));
  }, [business, day]);

  const act = async (id: string, action: 'confirm' | 'cancel' | 'deposit/verify') => {
    if (!business) return;
    await fetch(`/api/munshi/businesses/${business.id}/bookings/${id}/${action}`, { method: 'POST' });
    setDay((d) => d); // refetch
    const r = await fetch(`/api/munshi/businesses/${business.id}/bookings?day=${day}`);
    setBookings(r.ok ? await r.json() : []);
  };

  return (
    <div>
      <h1 className="text-2xl font-bold">Calendar</h1>
      <input type="date" value={day} onChange={(e) => setDay(e.target.value)}
             className="mt-4 rounded border p-2" />
      <div className="mt-4 space-y-2">
        {bookings.map((b) => (
          <div key={b.id} className="flex items-center gap-3 rounded-lg border border-slate-200 bg-white p-3">
            <div className="w-16 font-mono text-sm">
              {new Date(b.starts_at).toLocaleTimeString('en-PK', {
                hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Karachi',
              })}
            </div>
            <div className="flex-1">
              <div className="font-medium">{b.service_name} — {b.customer_name ?? b.customer_phone}</div>
              <div className="text-xs text-slate-500">{b.staff_name}</div>
            </div>
            <span className={`rounded px-2 py-1 text-xs ${badge[b.status] ?? ''}`}>{b.status}</span>
            {b.status === 'pending_deposit' && (
              <button onClick={() => act(b.id, 'deposit/verify')}
                      className="rounded bg-green-600 px-2 py-1 text-xs text-white">✅ Deposit</button>
            )}
            {(b.status === 'hold' || b.status === 'pending_deposit') && (
              <button onClick={() => act(b.id, 'confirm')}
                      className="rounded bg-brand px-2 py-1 text-xs text-white">Confirm</button>
            )}
            {b.status !== 'cancelled' && b.status !== 'completed' && (
              <button onClick={() => act(b.id, 'cancel')}
                      className="rounded bg-red-600 px-2 py-1 text-xs text-white">Cancel</button>
            )}
          </div>
        ))}
        {bookings.length === 0 && <p className="text-slate-500">No bookings for this day.</p>}
      </div>
    </div>
  );
}
