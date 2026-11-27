'use client';
import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { browseCatalog, installExtension, syncCatalog } from '@/lib/api.client';
import { useAuth } from '@/lib/auth';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import type { CatalogSource } from '@/lib/types';

export default function BrowsePage({ searchParams }: { searchParams: { q?: string; language?: string } }) {
  const router = useRouter();
  const { user } = useAuth();
  const isAdmin = Boolean(user?.is_admin);
  const [sources, setSources] = useState<CatalogSource[]>([]);
  const [q, setQ] = useState(searchParams.q ?? '');
  const [language, setLanguage] = useState(searchParams.language ?? '');
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState('');
  const [installingPkg, setInstallingPkg] = useState<string | null>(null);

  useEffect(() => {
    setQ(searchParams.q ?? '');
    setLanguage(searchParams.language ?? '');
  }, [searchParams.q, searchParams.language]);

  useEffect(() => {
    if (!isAdmin) {
      setLoading(false);
      return;
    }
    let cancelled = false;
    setError('');
    setLoading(true);
    (async () => {
      try {
        const data = await browseCatalog({ q: searchParams.q, language: searchParams.language });
        if (!cancelled) setSources(data);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load catalog');
          setSources([]);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [isAdmin, searchParams.q, searchParams.language]);

  function handleFilter(e: React.FormEvent) {
    e.preventDefault();
    const u = new URLSearchParams();
    if (q.trim()) u.set('q', q.trim());
    if (language.trim()) u.set('language', language.trim());
    const qs = u.toString();
    router.push(`/browse${qs ? `?${qs}` : ''}`);
  }

  async function handleSync() {
    setError('');
    setSyncing(true);
    try {
      await syncCatalog();
      setSources(await browseCatalog({ q: searchParams.q, language: searchParams.language }));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sync failed');
    } finally {
      setSyncing(false);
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

  if (!isAdmin) {
    return (
      <div className="max-w-4xl mx-auto p-4 md:p-6">
        <div className="rounded-xl border border-line bg-surface p-6 text-sm text-muted">
          Admin privileges are required to manage extensions.
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-4xl mx-auto p-4 md:p-6 space-y-5">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Browse Keiyoushi Catalog</h2>
          <p className="text-xs text-muted">Install extensions onto your Suwayomi server</p>
        </div>
        <Button variant="secondary" size="sm" onClick={handleSync} disabled={syncing}>
          {syncing ? 'Syncing…' : 'Sync catalog'}
        </Button>
      </div>

      {error && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-500">
          {error}
        </div>
      )}

      <form className="flex flex-col sm:flex-row gap-2" onSubmit={handleFilter}>
        <Input
          name="q"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search extension name…"
          className="h-9 flex-1"
        />
        <Input
          name="language"
          value={language}
          onChange={(e) => setLanguage(e.target.value)}
          placeholder="lang (en, id, ja)"
          className="h-9 sm:w-40"
        />
        <Button type="submit" variant="secondary" size="sm">
          Filter
        </Button>
      </form>

      {loading ? (
        <div className="space-y-2">
          {[0, 1, 2, 3, 4].map((i) => (
            <div key={i} className="h-16 rounded-xl border border-line bg-surface animate-pulse" />
          ))}
        </div>
      ) : sources.length === 0 ? (
        <div className="rounded-xl border border-dashed border-line bg-surface/50 p-6 text-sm text-muted">
          No installable sources (or catalog not synced yet).
        </div>
      ) : (
        <ul className="divide-y divide-line rounded-xl border border-line bg-surface overflow-hidden">
          {sources.map((s) => (
            <li key={`${s.package_name}-${s.id}`} className="flex items-center justify-between gap-3 px-4 py-3">
              <div className="min-w-0">
                <div className="font-medium text-sm truncate">{s.name}</div>
                <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] font-mono text-muted">
                  <span className="truncate">{s.package_name}</span>
                  <span>•</span>
                  <span className="uppercase">{s.language}</span>
                  {s.content_warning !== 'CONTENT_WARNING_NONE' && s.content_warning !== 'SAFE' && (
                    <>
                      <span>•</span>
                      <span>{s.content_warning.replace('CONTENT_WARNING_', '')}</span>
                    </>
                  )}
                </div>
              </div>
              <Button
                size="sm"
                variant="secondary"
                disabled={installingPkg !== null}
                onClick={() => handleInstall(s.package_name)}
              >
                {installingPkg === s.package_name ? 'Installing…' : 'Install'}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
