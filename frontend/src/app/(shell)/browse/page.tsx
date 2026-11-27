'use client';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  browseCatalog,
  installExtension,
  listSources,
  syncCatalog,
  uninstallExtension,
} from '@/lib/api.client';
import { useAuth } from '@/lib/auth';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import type { CatalogSource, Source } from '@/lib/types';

type InstalledExt = {
  pkgName: string;
  name: string;
  versionName: string;
  langs: string[];
  isNsfw: boolean;
};

function groupInstalledExtensions(nodes: Source[]): InstalledExt[] {
  const map = new Map<string, InstalledExt>();
  for (const n of nodes) {
    const ext = n.extension;
    if (!ext?.isInstalled || !ext.pkgName) continue;
    const langFromId = n.id.includes(':') ? n.id.split(':').pop() || '' : '';
    const lang = (n.lang || langFromId).toLowerCase();
    const existing = map.get(ext.pkgName);
    if (existing) {
      if (lang && !existing.langs.includes(lang)) existing.langs.push(lang);
      if (n.isNsfw) existing.isNsfw = true;
    } else {
      map.set(ext.pkgName, {
        pkgName: ext.pkgName,
        name: ext.name || n.displayName || n.name,
        versionName: ext.versionName || '',
        langs: lang ? [lang] : [],
        isNsfw: Boolean(n.isNsfw),
      });
    }
  }
  return Array.from(map.values()).sort((a, b) => a.name.localeCompare(b.name));
}

export default function BrowsePage({ searchParams }: { searchParams: { q?: string; language?: string } }) {
  const router = useRouter();
  const { user } = useAuth();
  const isAdmin = Boolean(user?.is_admin);
  const [sources, setSources] = useState<CatalogSource[]>([]);
  const [installedExts, setInstalledExts] = useState<InstalledExt[]>([]);
  const [q, setQ] = useState(searchParams.q ?? '');
  const [language, setLanguage] = useState(searchParams.language ?? '');
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState('');
  const [busyPkg, setBusyPkg] = useState<string | null>(null);
  const [confirmUninstallPkg, setConfirmUninstallPkg] = useState<string | null>(null);

  useEffect(() => {
    setQ(searchParams.q ?? '');
    setLanguage(searchParams.language ?? '');
  }, [searchParams.q, searchParams.language]);

  const loadData = useCallback(async () => {
    const [catRes, instRes] = await Promise.allSettled([
      browseCatalog({ q: searchParams.q, language: searchParams.language }),
      listSources({ nsfw: true }),
    ]);
    if (catRes.status === 'fulfilled') {
      setSources(catRes.value);
    } else {
      setSources([]);
      setError(catRes.reason instanceof Error ? catRes.reason.message : 'Failed to load catalog');
    }
    if (instRes.status === 'fulfilled') {
      setInstalledExts(groupInstalledExtensions(instRes.value.sources?.nodes ?? []));
    }
  }, [searchParams.q, searchParams.language]);

  useEffect(() => {
    if (!isAdmin) {
      setLoading(false);
      return;
    }
    let cancelled = false;
    setError('');
    setLoading(true);
    loadData().finally(() => {
      if (!cancelled) setLoading(false);
    });
    return () => { cancelled = true; };
  }, [isAdmin, loadData]);

  const filteredInstalled = useMemo(() => {
    const qLower = (searchParams.q ?? '').trim().toLowerCase();
    const langSet = (searchParams.language ?? '')
      .split(',')
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean);
    return installedExts.filter((ext) => {
      if (qLower && !ext.name.toLowerCase().includes(qLower) && !ext.pkgName.toLowerCase().includes(qLower)) {
        return false;
      }
      if (langSet.length > 0 && !ext.langs.some((l) => langSet.includes(l))) {
        return false;
      }
      return true;
    });
  }, [installedExts, searchParams.q, searchParams.language]);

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
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sync failed');
    } finally {
      setSyncing(false);
    }
  }

  async function handleInstall(pkg: string) {
    setError('');
    setBusyPkg(pkg);
    setConfirmUninstallPkg(null);
    try {
      await installExtension(pkg);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Install failed');
    } finally {
      setBusyPkg(null);
    }
  }

  async function handleUninstall(pkg: string) {
    setError('');
    setBusyPkg(pkg);
    setConfirmUninstallPkg(null);
    try {
      await uninstallExtension(pkg);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Uninstall failed');
    } finally {
      setBusyPkg(null);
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
          <h2 className="text-lg font-semibold">Manage Extensions</h2>
          <p className="text-xs text-muted">Install or uninstall Keiyoushi extensions on your Suwayomi server</p>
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
      ) : (
        <div className="space-y-6">
          <section className="space-y-2.5">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-mono uppercase tracking-wider text-muted">
                Installed ({filteredInstalled.length})
              </h3>
            </div>
            {filteredInstalled.length === 0 ? (
              <div className="rounded-xl border border-dashed border-line bg-surface/50 p-4 text-xs text-muted">
                No installed extensions match your filter.
              </div>
            ) : (
              <ul className="divide-y divide-line rounded-xl border border-line bg-surface overflow-hidden">
                {filteredInstalled.map((ext) => (
                  <li key={ext.pkgName} className="flex items-center justify-between gap-3 px-4 py-3">
                    <div className="min-w-0">
                      <div className="font-medium text-sm truncate">{ext.name}</div>
                      <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] font-mono text-muted">
                        <span className="truncate">{ext.pkgName}</span>
                        {ext.versionName && (
                          <>
                            <span>•</span>
                            <span>v{ext.versionName}</span>
                          </>
                        )}
                        {ext.langs.length > 0 && (
                          <>
                            <span>•</span>
                            <span className="uppercase">{ext.langs.join(', ')}</span>
                          </>
                        )}
                        {ext.isNsfw && (
                          <>
                            <span>•</span>
                            <span>NSFW</span>
                          </>
                        )}
                      </div>
                    </div>

                    {confirmUninstallPkg === ext.pkgName ? (
                      <div className="flex items-center gap-2 shrink-0">
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={busyPkg !== null}
                          onClick={() => handleUninstall(ext.pkgName)}
                          className="border-red-500/40 text-red-500 hover:bg-red-500/10"
                        >
                          Confirm
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={busyPkg !== null}
                          onClick={() => setConfirmUninstallPkg(null)}
                        >
                          Cancel
                        </Button>
                      </div>
                    ) : (
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={busyPkg !== null}
                        onClick={() => setConfirmUninstallPkg(ext.pkgName)}
                      >
                        {busyPkg === ext.pkgName ? 'Uninstalling…' : 'Uninstall'}
                      </Button>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="space-y-2.5">
            <h3 className="text-xs font-mono uppercase tracking-wider text-muted">
              Available Catalog ({sources.length})
            </h3>
            {sources.length === 0 ? (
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
                      disabled={busyPkg !== null}
                      onClick={() => handleInstall(s.package_name)}
                    >
                      {busyPkg === s.package_name ? 'Installing…' : 'Install'}
                    </Button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
