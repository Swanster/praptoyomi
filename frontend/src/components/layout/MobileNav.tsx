'use client';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { cn } from '@/lib/utils';
import { useAuth } from '@/lib/auth';
import { NAV_ITEMS, isNavActive } from './nav';

export function MobileNav() {
  const pathname = usePathname();
  const { user } = useAuth();
  const navItems = NAV_ITEMS.filter((item) => item.href !== '/browse' || user?.is_admin);
  return (
    <nav
      aria-label="Primary mobile navigation"
      className="md:hidden fixed bottom-0 inset-x-0 z-30 border-t border-line bg-surface/95 backdrop-blur pb-[env(safe-area-inset-bottom)]"
    >
      <div className={cn('grid', navItems.length === 3 ? 'grid-cols-3' : 'grid-cols-4')}>
        {navItems.map(({ href, label, icon: Icon }) => {
          const active = isNavActive(pathname, href);
          return (
            <Link
              key={href}
              href={href}
              className={cn(
                'flex flex-col items-center justify-center gap-1 min-h-[56px] text-[11px] font-medium transition-colors',
                active ? 'text-accent' : 'text-muted hover:text-fg'
              )}
            >
              <Icon size={20} strokeWidth={active ? 2.25 : 1.75} />
              <span>{label}</span>
            </Link>
          );
        })}
      </div>
    </nav>
  );
}
