'use client';

import { useEffect, useState } from 'react';
import { supabase } from '@/lib/supabase';
import { useBusiness } from '@/lib/useBusiness';

interface Conv {
  id: string;
  name: string | null;
  wa_phone: string;
  needs_human: boolean;
  paused_until: string | null;
  last_message: string | null;
}

interface Msg {
  id: string;
  direction: 'inbound' | 'outbound';
  body: string | null;
  category: string | null;
  in_window: boolean | null;
  created_at: string;
}

export default function Conversations() {
  const { business } = useBusiness();
  const [convs, setConvs] = useState<Conv[]>([]);
  const [selected, setSelected] = useState<Conv | null>(null);
  const [messages, setMessages] = useState<Msg[]>([]);
  const [draft, setDraft] = useState('');

  useEffect(() => {
    if (!business) return;
    fetch(`/api/munshi/businesses/${business.id}/conversations`)
      .then((r) => (r.ok ? r.json() : []))
      .then(setConvs)
      .catch(() => setConvs([]));
  }, [business]);

  useEffect(() => {
    if (!selected) return;
    supabase()
      .from('messages')
      .select('id,direction,body,category,in_window,created_at')
      .eq('conversation_id', selected.id)
      .order('created_at', { ascending: true })
      .limit(100)
      .then(({ data }) => setMessages((data as Msg[]) ?? []));
  }, [selected]);

  const reply = async () => {
    if (!business || !selected || !draft.trim()) return;
    // Manual reply pauses the bot for this customer (takeover, D5)
    await fetch(`/api/munshi/businesses/${business.id}/conversations/${selected.id}/reply`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ body: draft }),
    });
    setDraft('');
    setSelected({ ...selected });
  };

  return (
    <div className="flex gap-4">
      <div className="w-72 shrink-0 space-y-1">
        <h1 className="mb-2 text-2xl font-bold">Chats</h1>
        {convs.map((c) => (
          <button key={c.id} onClick={() => setSelected(c)}
                  className={`block w-full rounded p-2 text-left text-sm ${
                    selected?.id === c.id ? 'bg-brand text-white' : 'bg-white hover:bg-slate-100'}`}>
            <div className="font-medium">
              {c.needs_human && '🙋 '}
              {c.name ?? c.wa_phone}
            </div>
            <div className="truncate text-xs opacity-70">{c.last_message}</div>
          </button>
        ))}
      </div>
      <div className="flex-1">
        {selected ? (
          <div className="flex h-[80vh] flex-col rounded-lg border border-slate-200 bg-white">
            <div className="border-b p-3 text-sm">
              {selected.name ?? selected.wa_phone}
              {selected.paused_until && new Date(selected.paused_until) > new Date() && (
                <span className="ml-2 rounded bg-amber-100 px-2 py-0.5 text-xs text-amber-800">
                  bot paused (human takeover)
                </span>
              )}
            </div>
            <div className="flex-1 space-y-2 overflow-y-auto p-3">
              {messages.map((m) => (
                <div key={m.id}
                     className={`max-w-[70%] rounded-lg p-2 text-sm ${
                       m.direction === 'inbound' ? 'bg-slate-100' : 'ml-auto bg-cyan-100'}`}>
                  {m.body}
                  <div className="mt-1 text-[10px] text-slate-500">
                    {m.category ?? ''} {m.in_window ? '· free (in window)' : ''}
                  </div>
                </div>
              ))}
            </div>
            <div className="flex gap-2 border-t p-3">
              <input className="flex-1 rounded border p-2 text-sm" value={draft}
                     placeholder="Manual reply (pauses bot for this customer)…"
                     onChange={(e) => setDraft(e.target.value)}
                     onKeyDown={(e) => e.key === 'Enter' && reply()} />
              <button onClick={reply} className="rounded bg-brand px-4 text-white">Send</button>
            </div>
          </div>
        ) : (
          <p className="mt-10 text-slate-500">Select a conversation.</p>
        )}
      </div>
    </div>
  );
}
