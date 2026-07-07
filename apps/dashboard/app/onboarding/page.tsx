'use client';

import { useState } from 'react';
import { supabase } from '@/lib/supabase';
import { PACKS } from '@/lib/verticalPacks';

/** Onboarding wizard (Phase 6): vertical pack seed (D9) → business + services
 * + KB → WhatsApp connect checklist → test conversation. */
export default function Onboarding() {
  const [step, setStep] = useState(0);
  const [name, setName] = useState('');
  const [vertical, setVertical] = useState<'salon' | 'clinic' | 'academy'>('salon');
  const [ownerPhone, setOwnerPhone] = useState('');
  const [phoneNumberId, setPhoneNumberId] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [bizId, setBizId] = useState('');

  const seed = async () => {
    setBusy(true);
    setError('');
    const sb = supabase();
    const { data: userData } = await sb.auth.getUser();
    const pack = PACKS.find((p) => p.vertical === vertical)!;
    const { data: biz, error: e1 } = await sb
      .from('businesses')
      .insert({
        name,
        vertical,
        owner_user_id: userData.user?.id,
        phone_number_id: phoneNumberId || null,
        default_lang: 'ur_roman',
      })
      .select()
      .single();
    if (e1 || !biz) {
      setError(e1?.message ?? 'failed');
      setBusy(false);
      return;
    }
    await sb.from('business_members').insert({
      business_id: biz.id,
      user_id: userData.user?.id,
      role: 'owner',
      wa_phone: ownerPhone,
    });
    await sb.from('services').insert(pack.services.map((s) => ({ ...s, business_id: biz.id })));
    await sb.from('kb_documents').insert(pack.kb.map((d) => ({ ...d, business_id: biz.id })));
    setBizId(biz.id);
    setBusy(false);
    setStep(3);
  };

  return (
    <div className="max-w-xl">
      <h1 className="text-2xl font-bold">Onboarding</h1>
      <ol className="mt-2 flex gap-2 text-xs text-slate-500">
        {['Business', 'Starter pack', 'Owner WhatsApp', 'Connect'].map((s, i) => (
          <li key={s} className={i === step ? 'font-bold text-brand' : ''}>{i + 1}. {s}</li>
        ))}
      </ol>

      {step === 0 && (
        <div className="mt-6 space-y-3">
          <input className="w-full rounded border p-2" placeholder="Business name (e.g. Glow Salon)"
                 value={name} onChange={(e) => setName(e.target.value)} />
          <button disabled={!name} onClick={() => setStep(1)}
                  className="rounded bg-brand px-4 py-2 text-white disabled:opacity-40">Next</button>
        </div>
      )}

      {step === 1 && (
        <div className="mt-6 space-y-3">
          {PACKS.map((p) => (
            <label key={p.vertical} className={`block cursor-pointer rounded-lg border p-4 ${
              vertical === p.vertical ? 'border-brand bg-cyan-50' : 'border-slate-200 bg-white'}`}>
              <input type="radio" className="mr-2" checked={vertical === p.vertical}
                     onChange={() => setVertical(p.vertical)} />
              <span className="font-semibold">{p.label}</span>
              <span className="ml-2 text-sm text-slate-500">
                {p.services.length} services + FAQ seeded — aap baad mein edit kar sakte hain.
              </span>
            </label>
          ))}
          <button onClick={() => setStep(2)} className="rounded bg-brand px-4 py-2 text-white">Next</button>
        </div>
      )}

      {step === 2 && (
        <div className="mt-6 space-y-3">
          <p className="text-sm text-slate-600">
            Owner WhatsApp number — isi number se aap bot ko commands denge
            (&quot;aj ki bookings&quot;, &quot;bot off 2h&quot;…).
          </p>
          <input className="w-full rounded border p-2" placeholder="+92 300 1234567"
                 value={ownerPhone} onChange={(e) => setOwnerPhone(e.target.value)} />
          <input className="w-full rounded border p-2"
                 placeholder="Meta phone_number_id (setup call par milta hai — optional abhi)"
                 value={phoneNumberId} onChange={(e) => setPhoneNumberId(e.target.value)} />
          <button disabled={busy || !ownerPhone} onClick={seed}
                  className="rounded bg-brand px-4 py-2 text-white disabled:opacity-40">
            {busy ? 'Seeding…' : 'Create business'}
          </button>
          {error && <p className="text-sm text-red-600">{error}</p>}
        </div>
      )}

      {step === 3 && (
        <div className="mt-6 space-y-3 rounded-lg border border-slate-200 bg-white p-4">
          <h2 className="font-semibold">WhatsApp connect checklist ✅</h2>
          <ul className="list-disc pl-5 text-sm text-slate-700">
            <li>Business created (id: <code>{bizId.slice(0, 8)}</code>) with starter pack.</li>
            <li>Setup call schedule karein — hum aap ka number Meta WABA par register karenge (MVP: manual onboarding).</li>
            <li>Webhook URL: <code>https://&lt;api-domain&gt;/webhooks/whatsapp</code></li>
            <li>Test message bhejein apne number par — bot reply karega.</li>
            <li>Owner number se &quot;aj ki bookings&quot; try karein.</li>
          </ul>
        </div>
      )}
    </div>
  );
}
