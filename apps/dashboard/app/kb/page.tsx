'use client';

import { useEffect, useState } from 'react';
import { supabase } from '@/lib/supabase';
import { useBusiness } from '@/lib/useBusiness';

interface Doc { id: string; title: string; content: string; lang: string }

export default function KBPage() {
  const { business } = useBusiness();
  const [docs, setDocs] = useState<Doc[]>([]);
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');

  const load = () => {
    if (!business) return;
    supabase().from('kb_documents').select('id,title,content,lang')
      .eq('business_id', business.id).order('title')
      .then(({ data }) => setDocs((data as Doc[]) ?? []));
  };
  useEffect(load, [business]);

  const add = async () => {
    if (!business || !title || !content) return;
    // embedding is (re)computed lazily by the agent's KB search job
    await supabase().from('kb_documents').insert({
      business_id: business.id, title, content, lang: 'en',
    });
    setTitle(''); setContent(''); load();
  };

  const remove = async (id: string) => {
    await supabase().from('kb_documents').delete().eq('id', id);
    load();
  };

  return (
    <div className="max-w-2xl">
      <h1 className="text-2xl font-bold">Knowledge Base</h1>
      <p className="mt-1 text-sm text-slate-500">
        Bot sirf isi knowledge se sawalon ke jawab deta hai — jitna behtar KB, utna kam escalation.
      </p>
      <div className="mt-4 space-y-2 rounded-lg border border-slate-200 bg-white p-4">
        <input className="w-full rounded border p-2" placeholder="Title (e.g. Parking)"
               value={title} onChange={(e) => setTitle(e.target.value)} />
        <textarea className="w-full rounded border p-2" rows={3} placeholder="Content…"
                  value={content} onChange={(e) => setContent(e.target.value)} />
        <button onClick={add} className="rounded bg-brand px-4 py-2 text-white">Add</button>
      </div>
      <div className="mt-4 space-y-2">
        {docs.map((d) => (
          <div key={d.id} className="rounded-lg border border-slate-200 bg-white p-3">
            <div className="flex justify-between">
              <span className="font-medium">{d.title}</span>
              <button onClick={() => remove(d.id)} className="text-xs text-red-600">delete</button>
            </div>
            <p className="mt-1 text-sm text-slate-600">{d.content}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
