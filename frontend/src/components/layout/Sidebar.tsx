'use client';
import Link from 'next/link';
import { BookOpen, Settings, Compass, Home, LogOut } from 'lucide-react';
import { useUiStore } from '@/stores/ui';
import { cn } from '@/lib/utils';
import { useAuth } from '@/lib/auth';
const nav = [
  { href: '/', label: 'Home', icon: Home },
  { href: '/sources', label: 'Sources', icon: Compass },
  { href: '/browse', label: 'Browse', icon: BookOpen },
  { href: '/settings', label: 'Settings', icon: Settings },
];
export function Sidebar() {
  const open = useUiStore((s) => s.sidebarOpen);
  const { logout, isAuthenticated } = useAuth();
  return (
    <aside className={cn('border-r border-zinc-800 h-screen sticky top-0 transition-all', open ? 'w-56' : 'w-14')}>
      <nav className="p-2 space-y-1">
        {nav.map(({ href, label, icon: Icon }) => (
          <Link key={href} href={href} className="flex items-center gap-2 p-2 rounded hover:bg-zinc-800">
            <Icon size={18} />{open && <span>{label}</span>}
          </Link>
        ))}
        {isAuthenticated && (
          <button onClick={logout} className="flex items-center gap-2 p-2 rounded hover:bg-zinc-800 w-full text-left">
            <LogOut size={18} />{open && <span>Logout</span>}
          </button>
        )}
      </nav>
    </aside>
  );
}
