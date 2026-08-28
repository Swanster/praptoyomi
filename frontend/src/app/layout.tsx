import './globals.css';
import type { ReactNode } from 'react';
export const metadata = { title: 'Komik', description: 'Web comic reader' };
export default function RootLayout({ children }: { children: ReactNode }) {
  return (<html lang="en" className="dark"><body>{children}</body></html>);
}
