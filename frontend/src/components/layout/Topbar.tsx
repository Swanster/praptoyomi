'use client';
import Link from 'next/link';
import { LogOut, Menu } from 'lucide-react';
import { useUiStore } from '@/stores/ui';
import { useAuth } from '@/lib/auth';
import { ThemeToggle } from './ThemeToggle';

export function Topbar() {
  const toggleSidebar = useUiStore((s) => s.toggleSidebar);
  const { logout, isAuthenticated } = useAuth();

  return (
    <header className="h-14 border-b border-line flex items-center px-3 md:px-5 gap-2 sticky top-0 bg-bg/90 backdrop-blur z-20">
      <button
        aria-label="Toggle sidebar"
        onClick={toggleSidebar}
        className="hidden md:inline-flex h-10 w-10 items-center justify-center rounded-lg text-muted hover:text-fg hover:bg-elevated transition-colors"
      >
        <Menu size={18} />
      </button>
      <Link href="/" className="md:hidden flex items-center gap-2 font-semibold tracking-tight">
        <span className="h-7 w-7 rounded-md bg-accent text-accent-fg font-bold text-sm flex items-center justify-center">
          K
        </span>
        <span>Komik</span>
      </Link>
      <div className="ml-auto flex items-center gap-1">
        <ThemeToggle />
        {isAuthenticated && (
          <button
            aria-label="Logout"
            onClick={logout}
            className="md:hidden h-10 w-10 inline-flex items-center justify-center rounded-lg text-muted hover:text-fg hover:bg-elevated transition-colors"
          >
            <LogOut size={18} />
          </button>
        )}
      </div>
    </header>
  );
}
