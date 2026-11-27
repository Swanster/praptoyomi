import './globals.css';
export const runtime = 'edge';
import type { Metadata, Viewport } from 'next';
import type { ReactNode } from 'react';
import { QueryProvider } from '@/components/providers/QueryProvider';
import { AuthBootstrap } from '@/components/providers/AuthBootstrap';
import { PwaRegister } from '@/components/providers/PwaRegister';

export const metadata: Metadata = {
  title: 'Komik',
  description: 'Self-hosted webtoon & manga reader',
  manifest: '/manifest.webmanifest',
  appleWebApp: {
    capable: true,
    statusBarStyle: 'black-translucent',
    title: 'Komik',
  },
  icons: {
    icon: [
      { url: '/icons/icon.svg', type: 'image/svg+xml' },
      { url: '/icons/icon-192.png', sizes: '192x192', type: 'image/png' },
      { url: '/icons/icon-512.png', sizes: '512x512', type: 'image/png' },
    ],
    apple: '/icons/apple-touch-icon.png',
  },
};

export const viewport: Viewport = {
  themeColor: [
    { media: '(prefers-color-scheme: dark)', color: '#0d0d10' },
    { media: '(prefers-color-scheme: light)', color: '#f6f4ef' },
  ],
  width: 'device-width',
  initialScale: 1,
  viewportFit: 'cover',
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="bg-bg text-fg antialiased">
        <QueryProvider>
          <AuthBootstrap />
          <PwaRegister />
          {children}
        </QueryProvider>
      </body>
    </html>
  );
}
