'use client';

import { useEffect, useState } from 'react';
import { supabase } from '@/lib/supabase';
import { useBusiness } from '@/lib/useBusiness';

interface Customer {
  id: string; wa_phone: string; name: string | null; lang_pref: string | null;
  tags: string[]; notes: string | null; opted_out: boolean; last_seen_at: string | null;
}

export default function CustomersPage() {
  const { business } = useBusiness();
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [q, setQ] = useState('');

  useEffect(() => {
    if (!business) return;
    supabase().from('customers').select('*').eq('business_id', business.id)
      .order('last_seen_at', { ascending: false, nullsFirst: false }).limit(200)
      .then(({ data }) => setCustomers((data as Customer[]) ?? []));
  }, [business]);

  const filtered = customers.filter(
    (c) => !q || c.wa_phone.includes(q) || (c.name ?? '').toLowerCase().includes(q.toLowerCase()),
  );

  return (
    <div className="max-w-3xl">
      <h1 className="text-2xl font-bold">Customers</h1>
      <input className="mt-4 w-full rounded border p-2" placeholder="Search name / phone…"
             value={q} onChange={(e) => setQ(e.target.value)} />
      <div className="mt-4 space-y-2">
        {filtered.map((c) => (
          <div key={c.id} className="flex items-center gap-3 rounded-lg border border-slate-200 bg-white p-3 text-sm">
            <div className="flex-1">
              <div className="font-medium">{c.name ?? '—'} <span className="text-slate-500">{c.wa_phone}</span></div>
              <div className="text-xs text-slate-500">
                {c.lang_pref ?? ''} {c.tags.map((t) => `#${t}`).join(' ')} {c.notes ?? ''}
              </div>
            </div>
            {c.opted_out && <span className="rounded bg-red-100 px-2 py-1 text-xs text-red-800">opted out</span>}
          </div>
        ))}
      </div>
    </div>
  );
}
