'use client';
import { useEffect, useState } from 'react';
import { popular, latest, search } from '@/lib/api.client';
import { MangaCard } from '@/components/manga/MangaCard';
import Link from 'next/link';
import type { Manga } from '@/lib/types';

export default function SourcePage({ params, searchParams }: {
  params: { source_id: string };
  searchParams: { tab?: 'popular'|'latest'|'search'; q?: string; page?: string };
}) {
  const [mangas, setMangas] = useState<Manga[]>([]);
  useEffect(() => {
    let cancelled = false;
    (async () => {
      const sid = decodeURIComponent(params.source_id);
      const tab = searchParams.tab ?? 'popular';
      const page = Number(searchParams.page ?? '1');
      try {
        let data: any;
        if (tab === 'search') data = await search(sid, searchParams.q ?? '', page);
        else if (tab === 'latest') data = await latest(sid, page);
        else data = await popular(sid, page);
        if (!cancelled) setMangas(data.fetchSourceManga.mangas);
      } catch {
        if (!cancelled) setMangas([]);
      }
    })();
    return () => { cancelled = true; };
  }, [params.source_id, searchParams]);
  const sid = decodeURIComponent(params.source_id);
  return (
    <div className="p-6 space-y-4">
      <div className="flex items-center gap-3 text-sm">
        <Link href={`/sources/${encodeURIComponent(sid)}?tab=popular`} className={searchParams.tab === 'popular' ? 'underline' : ''}>Popular</Link>
        <Link href={`/sources/${encodeURIComponent(sid)}?tab=latest`} className={searchParams.tab === 'latest' ? 'underline' : ''}>Latest</Link>
        <form action={`/sources/${encodeURIComponent(sid)}`} className="ml-auto flex gap-1">
          <input type="hidden" name="tab" value="search" />
          <input name="q" defaultValue={searchParams.q ?? ''} placeholder="Search…"
                 className="bg-zinc-900 border border-zinc-800 px-2 py-1 rounded" />
          <button className="px-2 py-1 rounded bg-zinc-800">Go</button>
        </form>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3">
        {mangas.map((m) => <MangaCard key={m.id} sourceId={sid} manga={m} />)}
      </div>
    </div>
  );
}
