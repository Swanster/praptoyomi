'use client';
import { useEffect, useState } from 'react';
import { Moon, Sun } from 'lucide-react';
import { useUiStore } from '@/stores/ui';
import { useAuth } from '@/lib/auth';
import { setSetting } from '@/lib/api.client';

export function ThemeToggle() {
  const theme = useUiStore((s) => s.theme);
  const setTheme = useUiStore((s) => s.setTheme);
  const isAuthenticated = useAuth((s) => s.isAuthenticated);
  const [mounted, setMounted] = useState(false);

  useEffect(() => setMounted(true), []);
  if (!mounted) return null;

  function toggle() {
    const next = theme === 'dark' ? 'light' : 'dark';
    setTheme(next);
    if (isAuthenticated) {
      setSetting('theme', next).catch(() => {});
    }
  }

  return (
    <button
      aria-label="Toggle theme"
      onClick={toggle}
      className="h-10 w-10 inline-flex items-center justify-center rounded-lg text-muted hover:text-fg hover:bg-elevated transition-colors"
    >
      {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
    </button>
  );
}
