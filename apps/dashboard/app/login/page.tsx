'use client';

import { useState } from 'react';
import { supabase } from '@/lib/supabase';

export default function Login() {
  const [email, setEmail] = useState('');
  const [sent, setSent] = useState(false);

  const send = async () => {
    await supabase().auth.signInWithOtp({ email });
    setSent(true);
  };

  return (
    <div className="mx-auto mt-24 max-w-sm rounded-lg border border-slate-200 bg-white p-6">
      <h1 className="text-xl font-bold">Sign in</h1>
      {sent ? (
        <p className="mt-4 text-sm text-slate-600">Magic link bheja gaya hai — email check karein.</p>
      ) : (
        <>
          <input
            className="mt-4 w-full rounded border border-slate-300 p-2"
            placeholder="you@business.pk"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <button onClick={send} className="mt-3 w-full rounded bg-brand py-2 text-white">
            Send magic link
          </button>
        </>
      )}
    </div>
  );
}
