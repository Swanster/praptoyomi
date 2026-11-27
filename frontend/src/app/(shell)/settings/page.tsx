'use client';
import { useEffect, useState } from 'react';
import { getSetting, setSetting } from '@/lib/api.client';
import { useUiStore, type Theme } from '@/stores/ui';
import { Button } from '@/components/ui/button';

export default function SettingsPage() {
  const theme = useUiStore((s) => s.theme);
  const setTheme = useUiStore((s) => s.setTheme);
  const installPrompt = useUiStore((s) => s.installPrompt);
  const setInstallPrompt = useUiStore((s) => s.setInstallPrompt);

  const [nsfw, setNsfwState] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [t, n] = await Promise.all([getSetting('theme'), getSetting('nsfw_enabled')]);
        if (!cancelled) {
          if (t === 'light' || t === 'dark') setTheme(t as Theme);
          setNsfwState(n === '1');
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load settings');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [setTheme]);

  async function saveSetting(key: string, value: string, onSuccess: () => void) {
    setError('');
    setSaving(true);
    try {
      await setSetting(key, value);
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save setting');
    } finally {
      setSaving(false);
    }
  }

  function handleTheme() {
    const next: Theme = theme === 'dark' ? 'light' : 'dark';
    return saveSetting('theme', next, () => setTheme(next));
  }

  function handleNsfw() {
    const next = nsfw ? '0' : '1';
    return saveSetting('nsfw_enabled', next, () => setNsfwState(next === '1'));
  }

  async function handleInstallPwa() {
    if (!installPrompt) return;
    await installPrompt.prompt();
    const choice = await installPrompt.userChoice;
    if (choice.outcome === 'accepted') setInstallPrompt(null);
  }

  return (
    <div className="max-w-lg mx-auto p-4 md:p-6 space-y-4">
      <div>
        <h2 className="text-lg font-semibold">Settings</h2>
        <p className="text-xs text-muted">Display &amp; catalog preferences</p>
      </div>

      {error && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-500">
          {error}
        </div>
      )}

      <section className="rounded-xl border border-line bg-surface p-4 flex items-center justify-between gap-4">
        <div>
          <h3 className="text-sm font-medium">Appearance</h3>
          <p className="text-xs text-muted">
            Current theme: <span className="font-mono">{theme}</span>
          </p>
        </div>
        <Button
          variant="secondary"
          size="sm"
          disabled={loading || saving}
          onClick={handleTheme}
        >
          Switch to {theme === 'dark' ? 'light' : 'dark'}
        </Button>
      </section>

      <section className="rounded-xl border border-line bg-surface p-4 flex items-center justify-between gap-4">
        <div>
          <h3 className="text-sm font-medium">NSFW sources</h3>
          <p className="text-xs text-muted">Default visibility on the Sources list</p>
        </div>
        <Button
          variant="secondary"
          size="sm"
          disabled={loading || saving}
          onClick={handleNsfw}
        >
          {nsfw ? 'Hide NSFW' : 'Show NSFW'}
        </Button>
      </section>

      {installPrompt && (
        <section className="rounded-xl border border-line bg-surface p-4 flex items-center justify-between gap-4">
          <div>
            <h3 className="text-sm font-medium">Install Komik App</h3>
            <p className="text-xs text-muted">Add Komik to your home screen for fullscreen reading</p>
          </div>
          <Button size="sm" onClick={handleInstallPwa}>
            Install
          </Button>
        </section>
      )}
    </div>
  );
}
