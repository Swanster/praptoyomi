'use client';
import { create } from 'zustand';

export type Theme = 'dark' | 'light';

export type BeforeInstallPromptEvent = Event & {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>;
};

type UiState = {
  sidebarOpen: boolean;
  toggleSidebar: () => void;
  theme: Theme;
  setTheme: (t: Theme) => void;
  installPrompt: BeforeInstallPromptEvent | null;
  setInstallPrompt: (e: BeforeInstallPromptEvent | null) => void;
};

export function applyThemeToDom(theme: Theme) {
  if (typeof document !== 'undefined') {
    document.documentElement.classList.toggle('dark', theme === 'dark');
  }
  if (typeof window !== 'undefined') {
    try {
      window.localStorage.setItem('komik-theme', theme);
    } catch {
      // ignore storage quota / privacy mode errors
    }
  }
}

export const useUiStore = create<UiState>((set) => ({
  sidebarOpen: true,
  toggleSidebar: () => set((s) => ({ sidebarOpen: !s.sidebarOpen })),
  theme: 'dark',
  setTheme: (theme) => {
    applyThemeToDom(theme);
    set({ theme });
  },
  installPrompt: null,
  setInstallPrompt: (installPrompt) => set({ installPrompt }),
}));
