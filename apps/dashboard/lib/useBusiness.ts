'use client';

import { useEffect, useState } from 'react';
import { supabase } from './supabase';

export interface Business {
  id: string;
  name: string;
  vertical: string;
  default_lang: string;
  ramadan_mode: boolean;
  status: string;
  plan: string;
  google_review_url: string | null;
}

/** First business the signed-in user is a member of (RLS scopes the query). */
export function useBusiness() {
  const [business, setBusiness] = useState<Business | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    supabase()
      .from('businesses')
      .select('*')
      .limit(1)
      .maybeSingle()
      .then(({ data }) => {
        setBusiness(data);
        setLoading(false);
      });
  }, []);

  return { business, loading };
}
