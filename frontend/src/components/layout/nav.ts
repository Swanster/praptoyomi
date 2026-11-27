import { BookOpen, Compass, Home, Settings, type LucideIcon } from 'lucide-react';

export type NavItem = { href: string; label: string; icon: LucideIcon };

export const NAV_ITEMS: NavItem[] = [
  { href: '/', label: 'Home', icon: Home },
  { href: '/sources', label: 'Sources', icon: Compass },
  { href: '/browse', label: 'Browse', icon: BookOpen },
  { href: '/settings', label: 'Settings', icon: Settings },
];

export function isNavActive(pathname: string | null, href: string): boolean {
  if (!pathname) return false;
  if (href === '/') return pathname === '/';
  return pathname === href || pathname.startsWith(`${href}/`);
}
