'use client';
import { Menu } from 'lucide-react';
import { useUiStore } from '@/stores/ui';
import { ThemeToggle } from './ThemeToggle';
export function Topbar() {
  const toggleSidebar = useUiStore((s) => s.toggleSidebar);
  return (
    <header className="h-12 border-b border-zinc-800 flex items-center px-3 gap-2 sticky top-0 bg-bg z-10">
      <button aria-label="Toggle sidebar" onClick={toggleSidebar} className="p-2 rounded hover:bg-zinc-800">
        <Menu size={18} />
      </button>
      <h1 className="font-semibold">Komik</h1>
      <div className="ml-auto"><ThemeToggle /></div>
    </header>
  );
}
