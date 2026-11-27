'use client';
import { useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { popular, latest, search } from '@/lib/api.client';
import { MangaCard } from '@/components/manga/MangaCard';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { cn } from '@/lib/utils';
import type { Manga } from '@/lib/types';

export default function SourcePage({
  params,
  searchParams,
}: {
  params: { source_id: string };
  searchParams: { tab?: 'popular' | 'latest' | 'search'; q?: string; page?: string };
}) {
  const router = useRouter();
  const sid = decodeURIComponent(params.source_id);
  const tab = searchParams.tab ?? 'popular';
  const [mangas, setMangas] = useState<Manga[]>([]);
  const [query, setQuery] = useState(searchParams.q ?? '');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    setQuery(searchParams.q ?? '');
  }, [searchParams.q]);

  useEffect(() => {
    let cancelled = false;
    setError('');
    setLoading(true);
    (async () => {
      const page = Number(searchParams.page ?? '1');
      const searchQuery = searchParams.q?.trim() ?? '';
      try {
        const data =
          tab === 'search' && searchQuery
            ? await search(sid, searchQuery, page)
            : tab === 'latest'
              ? await latest(sid, page)
              : await popular(sid, page);
        if (!cancelled) setMangas(data.fetchSourceManga.mangas);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load manga list');
          setMangas([]);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [sid, tab, searchParams.q, searchParams.page]);

  function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = query.trim();
    if (!trimmed) {
      router.push(`/sources/${encodeURIComponent(sid)}?tab=popular`);
      return;
    }
    const u = new URLSearchParams({ tab: 'search', q: trimmed });
    router.push(`/sources/${encodeURIComponent(sid)}?${u.toString()}`);
  }

  return (
    <div className="max-w-6xl mx-auto p-4 md:p-6 space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center gap-3">
        <div className="inline-flex rounded-lg border border-line bg-surface p-1 self-start">
          {(['popular', 'latest'] as const).map((t) => (
            <Link
              key={t}
              href={`/sources/${encodeURIComponent(sid)}?tab=${t}`}
              className={cn(
                'px-3 py-1.5 rounded-md text-xs font-medium capitalize transition-colors',
                tab === t ? 'bg-elevated text-fg' : 'text-muted hover:text-fg'
              )}
            >
              {t}
            </Link>
          ))}
        </div>

        <form onSubmit={handleSearch} className="sm:ml-auto flex gap-2 w-full sm:w-auto">
          <Input
            name="q"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search manga…"
            className="h-9 sm:w-64"
          />
          <Button type="submit" variant="secondary" size="sm">
            Search
          </Button>
        </form>
      </div>

      {error && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-500">
          {error}
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3.5">
          {[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11].map((i) => (
            <div key={i} className="aspect-[2/3] rounded-lg border border-line bg-surface animate-pulse" />
          ))}
        </div>
      ) : mangas.length === 0 ? (
        <div className="rounded-xl border border-dashed border-line bg-surface/50 p-6 text-sm text-muted">
          No manga found.
        </div>
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3.5">
          {mangas.map((m) => (
            <MangaCard key={m.id} sourceId={sid} manga={m} />
          ))}
        </div>
      )}
    </div>
  );
}
