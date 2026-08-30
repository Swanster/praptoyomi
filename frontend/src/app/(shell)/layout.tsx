'use client';
import type { ReactNode } from 'react';
export const runtime = 'edge';
import { Sidebar } from '@/components/layout/Sidebar';
import { Topbar } from '@/components/layout/Topbar';
import { useAuth } from '@/lib/auth';
import { redirect } from 'next/navigation';
export default function ShellLayout({ children }: { children: ReactNode }) {
  const { isAuthenticated, loading } = useAuth();
  if (!loading && !isAuthenticated) {
    redirect('/login');
  }
  return (
    <div className="flex min-h-screen">
      <Sidebar />
      <div className="flex-1 flex flex-col min-w-0">
        <Topbar />
        <main className="flex-1 min-w-0">{children}</main>
      </div>
    </div>
  );
}
