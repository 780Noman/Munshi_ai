import type { Metadata } from 'next';
import './globals.css';
import Nav from '@/components/Nav';

const brand = process.env.NEXT_PUBLIC_BRAND_NAME ?? 'Munshi AI';

export const metadata: Metadata = {
  title: brand,
  description: 'WhatsApp AI receptionist for Pakistani service businesses',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <div className="flex min-h-screen">
          <Nav brand={brand} />
          <main className="flex-1 p-6 max-w-6xl">{children}</main>
        </div>
      </body>
    </html>
  );
}
