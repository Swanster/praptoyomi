import './globals.css';
export const runtime = 'edge';
import type { ReactNode } from 'react';
import { QueryProvider } from '@/components/providers/QueryProvider';
import { AuthBootstrap } from '@/components/providers/AuthBootstrap';
export const metadata = { title: 'Komik', description: 'Web comic reader' };
export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body><QueryProvider><AuthBootstrap />{children}</QueryProvider></body>
    </html>
  );
}
