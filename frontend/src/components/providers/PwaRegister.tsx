'use client';
import { useEffect } from 'react';
import { useUiStore, type BeforeInstallPromptEvent } from '@/stores/ui';

export function PwaRegister() {
  const setInstallPrompt = useUiStore((s) => s.setInstallPrompt);

  useEffect(() => {
    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.register('/sw.js').catch(() => {});
    }
    const onPrompt = (e: Event) => {
      e.preventDefault();
      setInstallPrompt(e as BeforeInstallPromptEvent);
    };
    const onInstalled = () => setInstallPrompt(null);
    window.addEventListener('beforeinstallprompt', onPrompt);
    window.addEventListener('appinstalled', onInstalled);
    return () => {
      window.removeEventListener('beforeinstallprompt', onPrompt);
      window.removeEventListener('appinstalled', onInstalled);
    };
  }, [setInstallPrompt]);

  return null;
}
