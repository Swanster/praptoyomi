'use client';
import { useEffect, useState } from 'react';
import { getSetting, setSetting } from '@/lib/api.client';

export default function SettingsPage() {
  const [theme, setThemeState] = useState('dark');
  const [nsfw, setNsfwState] = useState(false);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [t, n] = await Promise.all([getSetting('theme'), getSetting('nsfw_enabled')]);
        if (!cancelled) {
          setThemeState(t ?? 'dark');
          setNsfwState(n === '1');
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load settings');
      }
    })();
    return () => { cancelled = true; };
  }, []);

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
    const next = theme === 'dark' ? 'light' : 'dark';
    return saveSetting('theme', next, () => setThemeState(next));
  }

  function handleNsfw() {
    const next = nsfw ? '0' : '1';
    return saveSetting('nsfw_enabled', next, () => setNsfwState(next === '1'));
  }

  return (
    <div className="p-6 space-y-6 max-w-md">
      {error && <p className="text-red-500 text-sm">{error}</p>}
      <section>
        <h2 className="text-lg font-semibold mb-2">Theme</h2>
        <form className="flex gap-2 text-sm" onSubmit={(e) => { e.preventDefault(); handleTheme(); }}>
          <button disabled={saving} className="px-3 py-1 rounded bg-zinc-800 disabled:opacity-50">
            Switch to {theme === 'dark' ? 'light' : 'dark'}
          </button>
        </form>
      </section>
      <section>
        <h2 className="text-lg font-semibold mb-2">NSFW sources</h2>
        <form className="flex gap-2 text-sm" onSubmit={(e) => { e.preventDefault(); handleNsfw(); }}>
          <button disabled={saving} className="px-3 py-1 rounded bg-zinc-800 disabled:opacity-50">
            {nsfw ? 'Hide NSFW sources' : 'Show NSFW sources'}
          </button>
        </form>
      </section>
    </div>
  );
}
