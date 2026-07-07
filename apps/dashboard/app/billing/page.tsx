'use client';

import { useEffect, useState } from 'react';
import { supabase } from '@/lib/supabase';
import { useBusiness } from '@/lib/useBusiness';

interface Sub { plan: string; status: string; current_period_end: string | null }

const PLANS = [
  ['Starter', 'Rs 6,000/mo', '1 staff calendar · bot + reminders · manual deposits'],
  ['Growth', 'Rs 12,000/mo', '5 staff · payment links · waitlist · review/rebook · analytics'],
  ['Clinic Pro', 'Rs 20,000/mo', 'Unlimited staff · multi-branch · priority support'],
] as const;

export default function BillingPage() {
  const { business } = useBusiness();
  const [sub, setSub] = useState<Sub | null>(null);

  useEffect(() => {
    if (!business) return;
    supabase().from('subscriptions').select('plan,status,current_period_end')
      .eq('business_id', business.id).maybeSingle()
      .then(({ data }) => setSub(data as Sub | null));
  }, [business]);

  return (
    <div className="max-w-2xl">
      <h1 className="text-2xl font-bold">Billing</h1>
      {sub && (
        <p className="mt-2 text-sm text-slate-600">
          Current: <b>{sub.plan}</b> ({sub.status})
          {sub.current_period_end && ` · renews ${new Date(sub.current_period_end).toLocaleDateString()}`}
        </p>
      )}
      <div className="mt-6 grid gap-4 md:grid-cols-3">
        {PLANS.map(([name, price, desc]) => (
          <div key={name} className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="font-semibold">{name}</div>
            <div className="text-xl font-bold text-brand">{price}</div>
            <p className="mt-2 text-xs text-slate-600">{desc}</p>
          </div>
        ))}
      </div>
      <p className="mt-6 text-sm text-slate-500">
        Billing filhal manual invoicing se hoti hai (PK reality) — plan change ke liye humein
        WhatsApp karein. Meta per-message costs at-cost pass-through hote hain aur analytics
        mein transparently dikhte hain.
      </p>
    </div>
  );
}
