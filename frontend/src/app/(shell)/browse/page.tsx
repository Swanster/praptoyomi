'use client';
import { useEffect, useState } from 'react';
import { browseCatalog, installExtension, syncCatalog } from '@/lib/api.client';
import type { CatalogSource } from '@/lib/types';

export default function BrowsePage({ searchParams }: { searchParams: { q?: string; language?: string } }) {
  const [sources, setSources] = useState<CatalogSource[]>([]);
  const [error, setError] = useState('');
  const [installingPkg, setInstallingPkg] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setError('');
    (async () => {
      try {
        const data = await browseCatalog({ q: searchParams.q, language: searchParams.language });
        if (!cancelled) setSources(data);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load catalog');
          setSources([]);
        }
      }
    })();
    return () => { cancelled = true; };
  }, [searchParams.q, searchParams.language]);

  async function handleSync() {
    setError('');
    try {
      await syncCatalog();
      setSources(await browseCatalog({ q: searchParams.q, language: searchParams.language }));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sync failed');
    }
  }

  async function handleInstall(pkg: string) {
    setError('');
    setInstallingPkg(pkg);
    try {
      await installExtension(pkg);
      setSources(await browseCatalog({ q: searchParams.q, language: searchParams.language }));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Install failed');
    } finally {
      setInstallingPkg(null);
    }
  }

  return (
    <div className="p-6 space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">Browse Keiyoushi Catalog</h2>
        <button className="px-3 py-1 rounded bg-zinc-800 text-sm" onClick={handleSync}>Sync catalog</button>
      </div>
      {error && <p className="text-red-500 text-sm">{error}</p>}
      <form className="flex gap-2 text-sm" action="/browse">
        <input name="q" defaultValue={searchParams.q ?? ''} placeholder="Search…"
               className="bg-zinc-900 border border-zinc-800 px-2 py-1 rounded" />
        <input name="language" defaultValue={searchParams.language ?? ''} placeholder="lang (en,id,...)"
               className="bg-zinc-900 border border-zinc-800 px-2 py-1 rounded" />
        <button className="px-2 py-1 rounded bg-zinc-800">Filter</button>
      </form>
      {sources.length === 0 ? (
        <p className="text-zinc-500 text-sm">No installable sources (or catalog not synced yet).</p>
      ) : (
        <ul className="divide-y divide-zinc-800">
          {sources.map((s) => (
            <li key={`${s.package_name}-${s.id}`} className="flex items-center justify-between py-2">
              <div>
                <div className="font-medium">{s.name}</div>
                <div className="text-xs text-zinc-500">{s.package_name} • {s.language} • {s.content_warning}</div>
              </div>
              <button
                className="px-2 py-1 rounded bg-zinc-800 text-sm disabled:opacity-50"
                disabled={installingPkg === s.package_name}
                onClick={() => handleInstall(s.package_name)}
              >
                {installingPkg === s.package_name ? 'Installing…' : 'Install'}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
