'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';

const items = [
  ['/', 'Overview'],
  ['/calendar', 'Calendar'],
  ['/conversations', 'Conversations'],
  ['/customers', 'Customers'],
  ['/kb', 'Knowledge Base'],
  ['/templates', 'Templates'],
  ['/onboarding', 'Onboarding'],
  ['/billing', 'Billing'],
] as const;

export default function Nav({ brand }: { brand: string }) {
  const path = usePathname();
  return (
    <aside className="w-56 shrink-0 border-r border-slate-200 bg-white p-4">
      <div className="mb-6 text-lg font-bold text-brand">{brand}</div>
      <nav className="space-y-1">
        {items.map(([href, label]) => (
          <Link
            key={href}
            href={href}
            className={`block rounded px-3 py-2 text-sm ${
              path === href ? 'bg-brand text-white' : 'text-slate-700 hover:bg-slate-100'
            }`}
          >
            {label}
          </Link>
        ))}
      </nav>
      <p className="mt-8 text-xs text-slate-400">
        Daily use WhatsApp se hota hai — yeh dashboard optional hai. 😉
      </p>
    </aside>
  );
}
