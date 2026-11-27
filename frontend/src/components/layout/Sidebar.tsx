'use client';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { LogOut } from 'lucide-react';
import { useUiStore } from '@/stores/ui';
import { cn } from '@/lib/utils';
import { useAuth } from '@/lib/auth';
import { NAV_ITEMS, isNavActive } from './nav';

export function Sidebar() {
  const pathname = usePathname();
  const open = useUiStore((s) => s.sidebarOpen);
  const { logout, isAuthenticated, user } = useAuth();
  const navItems = NAV_ITEMS.filter((item) => item.href !== '/browse' || user?.is_admin);

  return (
    <aside
      className={cn(
        'hidden md:flex flex-col border-r border-line bg-surface h-screen sticky top-0 shrink-0 transition-[width] duration-200',
        open ? 'w-56' : 'w-16'
      )}
    >
      <div className="h-14 border-b border-line px-3 flex items-center gap-2.5">
        <span className="h-7 w-7 rounded-md bg-accent text-accent-fg font-bold text-sm flex items-center justify-center shrink-0">
          K
        </span>
        {open && <span className="font-semibold tracking-tight text-base">Komik</span>}
      </div>

      <nav className="p-2.5 space-y-1 flex-1">
        {navItems.map(({ href, label, icon: Icon }) => {
          const active = isNavActive(pathname, href);
          return (
            <Link
              key={href}
              href={href}
              title={open ? undefined : label}
              className={cn(
                'flex items-center gap-3 px-2.5 py-2.5 rounded-lg text-sm font-medium transition-colors',
                active
                  ? 'bg-elevated text-fg border-l-2 border-accent'
                  : 'text-muted hover:text-fg hover:bg-elevated/60',
                !open && 'justify-center px-0'
              )}
            >
              <Icon size={18} className={active ? 'text-accent shrink-0' : 'shrink-0'} />
              {open && <span>{label}</span>}
            </Link>
          );
        })}
      </nav>

      {isAuthenticated && (
        <div className="p-2.5 border-t border-line space-y-1">
          {open && user?.username && (
            <div className="px-2.5 py-1 text-xs text-muted truncate">
              Signed in as <span className="text-fg font-medium">{user.username}</span>
            </div>
          )}
          <button
            onClick={logout}
            title={open ? undefined : 'Logout'}
            className={cn(
              'flex items-center gap-3 px-2.5 py-2 rounded-lg text-sm text-muted hover:text-fg hover:bg-elevated w-full transition-colors',
              !open && 'justify-center px-0'
            )}
          >
            <LogOut size={18} className="shrink-0" />
            {open && <span>Logout</span>}
          </button>
        </div>
      )}
    </aside>
  );
}
