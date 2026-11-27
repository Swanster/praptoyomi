'use client';
import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { listSources, getSetting } from '@/lib/api.client';
import { useAuth } from '@/lib/auth';
import { SourceGrid } from '@/components/sources/SourceGrid';
import { Button } from '@/components/ui/button';
import type { Source } from '@/lib/types';

export default function SourcesPage({ searchParams }: { searchParams: { lang?: string; nsfw?: string } }) {
  const router = useRouter();
  const { user } = useAuth();
  const [sources, setSources] = useState<Source[]>([]);
  const [lang, setLang] = useState(searchParams.lang ?? '');
  const [nsfw, setNsfw] = useState(searchParams.nsfw === '1');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    setError('');
    setLoading(true);
    (async () => {
      try {
        const nextLang = searchParams.lang ?? '';
        const resolvedNsfw =
          searchParams.nsfw === '1' || searchParams.nsfw === '0'
            ? searchParams.nsfw === '1'
            : (await getSetting('nsfw_enabled')) === '1';
        if (cancelled) return;
        setLang(nextLang);
        setNsfw(resolvedNsfw);
        const data = await listSources({ lang: nextLang || undefined, nsfw: resolvedNsfw });
        if (!cancelled) setSources(data.sources.nodes);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load sources');
          setSources([]);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [searchParams.lang, searchParams.nsfw]);

  function handleApply(e: React.FormEvent) {
    e.preventDefault();
    const params = new URLSearchParams();
    if (lang) params.set('lang', lang);
    params.set('nsfw', nsfw ? '1' : '0');
    router.push(`/sources?${params.toString()}`);
  }

  return (
    <div className="max-w-6xl mx-auto p-4 md:p-6 space-y-5">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Installed Sources</h2>
          <p className="text-xs text-muted">Extensions ready on your Suwayomi server</p>
        </div>
        {user?.is_admin && (
          <Link
            href="/browse"
            className="text-xs font-medium px-3 py-2 rounded-lg border border-line bg-surface hover:border-muted/60 transition-colors shrink-0"
          >
            Install more
          </Link>
        )}
      </div>

      <form className="flex flex-wrap items-center gap-3 text-sm" onSubmit={handleApply}>
        <select
          name="lang"
          value={lang}
          onChange={(e) => setLang(e.target.value)}
          className="h-9 bg-surface border border-line text-fg px-3 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent"
        >
          <option value="">All languages</option>
          <option value="en">English</option>
          <option value="id">Indonesian</option>
          <option value="ja">Japanese</option>
        </select>
        <label className="flex items-center gap-2 h-9 px-3 rounded-lg border border-line bg-surface cursor-pointer select-none">
          <input
            type="checkbox"
            name="nsfw"
            value="1"
            checked={nsfw}
            onChange={(e) => setNsfw(e.target.checked)}
            className="accent-[var(--accent)]"
          />
          <span>NSFW</span>
        </label>
        <Button type="submit" variant="secondary" size="sm">
          Apply
        </Button>
      </form>

      {error && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-500">
          {error}
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="h-16 rounded-xl border border-line bg-surface animate-pulse" />
          ))}
        </div>
      ) : (
        <SourceGrid sources={sources} />
      )}
    </div>
  );
}
