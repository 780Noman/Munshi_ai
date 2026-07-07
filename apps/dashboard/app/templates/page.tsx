'use client';

import { useEffect, useState } from 'react';
import { supabase } from '@/lib/supabase';
import { useBusiness } from '@/lib/useBusiness';

interface Template {
  id: string; name: string; category: string; lang: string;
  body: string; meta_status: string;
}

const statusColor: Record<string, string> = {
  approved: 'bg-green-100 text-green-800',
  pending: 'bg-amber-100 text-amber-800',
  rejected: 'bg-red-100 text-red-800',
  draft: 'bg-slate-100 text-slate-600',
};

export default function TemplatesPage() {
  const { business } = useBusiness();
  const [templates, setTemplates] = useState<Template[]>([]);

  useEffect(() => {
    if (!business) return;
    supabase().from('templates').select('id,name,category,lang,body,meta_status')
      .eq('business_id', business.id).order('name')
      .then(({ data }) => setTemplates((data as Template[]) ?? []));
  }, [business]);

  return (
    <div className="max-w-3xl">
      <h1 className="text-2xl font-bold">WhatsApp Templates</h1>
      <p className="mt-1 text-sm text-slate-500">
        Utility-first design: reminders/confirmations utility category mein — marketing se
        3–6x sasti. Meta approval status raat ko sync hota hai. Category approval par fix
        ho jati hai; discount/promo text = marketing (warna reject).
      </p>
      <table className="mt-4 w-full rounded-lg border border-slate-200 bg-white text-sm">
        <thead>
          <tr className="border-b text-left text-xs uppercase text-slate-500">
            <th className="p-3">Name</th><th className="p-3">Category</th>
            <th className="p-3">Lang</th><th className="p-3">Body</th><th className="p-3">Meta status</th>
          </tr>
        </thead>
        <tbody>
          {templates.map((t) => (
            <tr key={t.id} className="border-b align-top">
              <td className="p-3 font-mono">{t.name}</td>
              <td className="p-3">{t.category}</td>
              <td className="p-3">{t.lang}</td>
              <td className="p-3 text-slate-600">{t.body}</td>
              <td className="p-3">
                <span className={`rounded px-2 py-1 text-xs ${statusColor[t.meta_status] ?? ''}`}>
                  {t.meta_status}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
