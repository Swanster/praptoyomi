'use client';
import { useEffect } from 'react';
import { useAuth } from '@/lib/auth';
import { getSetting } from '@/lib/api.client';
import { useUiStore, type Theme } from '@/stores/ui';

export function AuthBootstrap() {
  useEffect(() => {
    try {
      const saved = window.localStorage.getItem('komik-theme');
      if (saved === 'light' || saved === 'dark') {
        useUiStore.getState().setTheme(saved);
      }
    } catch {
      // ignore storage errors
    }

    (async () => {
      await useAuth.getState().checkSession();
      if (!useAuth.getState().isAuthenticated) return;
      try {
        const theme = await getSetting('theme');
        if (theme === 'light' || theme === 'dark') {
          useUiStore.getState().setTheme(theme as Theme);
        }
      } catch {
        // keep local theme if settings fetch fails
      }
    })();
  }, []);
  return null;
}
