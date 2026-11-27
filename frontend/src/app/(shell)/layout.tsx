'use client';
import { useEffect, type ReactNode } from 'react';
import { usePathname, useRouter } from 'next/navigation';
export const runtime = 'edge';
import { Sidebar } from '@/components/layout/Sidebar';
import { Topbar } from '@/components/layout/Topbar';
import { MobileNav } from '@/components/layout/MobileNav';
import { useAuth } from '@/lib/auth';

export default function ShellLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const { isAuthenticated, loading } = useAuth();
  const isReader = pathname?.startsWith('/read/') ?? false;

  useEffect(() => {
    if (!loading && !isAuthenticated) router.replace('/login');
  }, [loading, isAuthenticated, router]);

  if (loading || !isAuthenticated) {
    return (
      <div className="flex flex-col items-center justify-center min-h-screen gap-3 bg-bg text-fg">
        <div className="h-9 w-9 rounded-lg bg-accent text-accent-fg font-bold text-base flex items-center justify-center animate-pulse">
          K
        </div>
        <div className="text-xs text-muted font-mono tracking-wide">Loading Komik…</div>
      </div>
    );
  }

  if (isReader) {
    return <main className="min-h-screen bg-bg">{children}</main>;
  }

  return (
    <div className="flex min-h-screen bg-bg text-fg">
      <Sidebar />
      <div className="flex-1 flex flex-col min-w-0">
        <Topbar />
        <main className="flex-1 min-w-0 pb-20 md:pb-6">{children}</main>
      </div>
      <MobileNav />
    </div>
  );
}
